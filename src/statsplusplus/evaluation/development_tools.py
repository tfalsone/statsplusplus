"""Pitcher development by tool: joint player-year samples, correlations and the per-league blend (pure; no I/O).

Step 2 of ``.kiro/specs/pitcher-evaluation/``. A pitcher's stuff, movement tool and control develop together: the same
player-year carries a growth and a potential revision for each tool, and the three correlate. The measurement keeps whole
rows, ``(g_S, r_S, g_M, r_M, g_C, r_C)`` (annual shares of each tool's own gap), so a distribution built later draws a
row, not three independent numbers (decision P3).

* ``select_rows``      n equal-weight rows standing for a weighted pool of real player-years (means, spreads and
                       correlations of the pool kept)
* ``joint_sample``     the rows kept for one season and age band
* ``mix_joint``        weighted mixture of samples (seasons, league and prior) back to n equal-weight rows
* ``correlations``     growth and revision correlations between the three tools over a set of rows
* ``pitcher_tool_rates``  the rates a league runs on: per-tool blend (Phase 2 rule, ``w = S / (S + S0)``) plus the blended
                          joint sample of each age band, for the league's own movement tool (HRA or the movement rating)
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Optional, Sequence

from statsplusplus.evaluation.development import blend_league, season_break_flags, season_rates_from_json, source_league
from statsplusplus.models.development import AgeSpread, LeagueRates, PitcherToolRates, PooledAge

Row = tuple[float, ...]
# Row layout: growth shares sit at the even positions, revisions at the odd ones.
GROWTH = (0, 2, 4)
REVISION = (1, 3, 5)
PAIRS = (("stuff-movement", 0, 1), ("stuff-control", 0, 2), ("movement-control", 1, 2))
ROUND = 4
SWAP_PASSES = 3
SWAP_CANDIDATES = 24          # candidate rows tried per stratum and pass (evenly spaced when a stratum holds more)
STRATUM_WINDOW = 200          # rows searched either side of a stratum's middle row for candidates


def band_label(lo: int, hi: int) -> str:
    return f"{lo}-{hi}"


def band_of(age: int, bands: Sequence[tuple[int, int]]) -> Optional[str]:
    for lo, hi in bands:
        if lo <= age <= hi:
            return band_label(lo, hi)
    return None


def _key(row: Row) -> tuple[float, Row]:
    return (row[0] + row[2] + row[4], row)


class _Moments:
    """Weighted mean, sd and correlations of a pool of rows: the target the kept sample must reproduce."""

    def __init__(self, pool: Sequence[tuple[float, Row]]) -> None:
        total = sum(w for w, _ in pool)
        k = len(pool[0][1])
        self.k = k
        self.mean = [sum(w * r[i] for w, r in pool) / total for i in range(k)]
        var = [sum(w * (r[i] - self.mean[i]) ** 2 for w, r in pool) / total for i in range(k)]
        self.sd = [math.sqrt(v) if v > 1e-18 else 1e-9 for v in var]
        self.corr = {(i, j): sum(w * (r[i] - self.mean[i]) * (r[j] - self.mean[j]) for w, r in pool) / total / (self.sd[i] * self.sd[j])
                     for i in range(k) for j in range(i + 1, k)}


def _loss(m: _Moments, n: int, s1: Sequence[float], s2: Sequence[float], sx: Mapping[tuple[int, int], float]) -> float:
    """Distance of a sample's mean, sd and correlations (from sums over ``n`` rows) from the target."""
    out = 0.0
    sds: list[float] = []
    means: list[float] = []
    for i in range(m.k):
        mu = s1[i] / n
        sd = math.sqrt(max(1e-18, s2[i] / n - mu * mu))
        means.append(mu)
        sds.append(sd)
        out += ((mu - m.mean[i]) / m.sd[i]) ** 2 + (sd / m.sd[i] - 1.0) ** 2
    for (i, j), target in m.corr.items():
        c = (sx[(i, j)] / n - means[i] * means[j]) / (sds[i] * sds[j])
        out += (c - target) ** 2
    return out


def select_rows(pool: Sequence[tuple[float, Row]], n: int) -> tuple[Row, ...]:
    """``n`` equal-weight rows standing for a weighted pool of real player-years (deterministic).

    The pool is ordered by the summed growth shares and cut into ``n`` strata of equal weight; one row per stratum is
    kept. The starting pick is the stratum's middle row; a few passes then swap each pick for the row of the same stratum
    that brings the sample's means, standard deviations and all pairwise correlations closest to the pool's. Rank sampling
    alone distorts the correlations between the tools (by up to .2 at n = 128); the swaps hold them within about .03.
    """
    items = [(w, tuple(r)) for w, r in pool if w > 0]
    if not items:
        return ()
    items.sort(key=lambda t: _key(t[1]))
    total = sum(w for w, _ in items)
    cum: list[float] = []
    acc = 0.0
    for w, _ in items:
        acc += w
        cum.append(acc / total)
    size = len(items)
    cands: list[list[int]] = []
    pick: list[int] = []
    j = 0
    for i in range(n):
        mid = (i + 0.5) / n
        while j < size - 1 and cum[j] < mid:
            j += 1
        pick.append(j)
        lo_b, hi_b = i / n, (i + 1) / n
        idx = [t for t in range(max(0, j - STRATUM_WINDOW), min(size, j + STRATUM_WINDOW))
               if (cum[t - 1] if t else 0.0) < hi_b and cum[t] > lo_b]
        cands.append(idx or [j])
    m = _Moments(items)
    k = m.k
    keys = list(m.corr)
    s1 = [0.0] * k
    s2 = [0.0] * k
    sx = {key: 0.0 for key in keys}
    for p in pick:
        r = items[p][1]
        for i in range(k):
            s1[i] += r[i]
            s2[i] += r[i] * r[i]
        for key in keys:
            sx[key] += r[key[0]] * r[key[1]]
    for _ in range(SWAP_PASSES):
        changed = False
        for si in range(n):
            options = cands[si]
            if len(options) > SWAP_CANDIDATES:
                step = len(options) / SWAP_CANDIDATES
                options = [options[int(t * step)] for t in range(SWAP_CANDIDATES)]
            cur = pick[si]
            r0 = items[cur][1]
            for i in range(k):
                s1[i] -= r0[i]
                s2[i] -= r0[i] * r0[i]
            for key in keys:
                sx[key] -= r0[key[0]] * r0[key[1]]
            best, best_loss = cur, float("inf")
            for c in (options if cur in options else options + [cur]):
                r = items[c][1]
                t1 = [s1[i] + r[i] for i in range(k)]
                t2 = [s2[i] + r[i] * r[i] for i in range(k)]
                tx = {key: sx[key] + r[key[0]] * r[key[1]] for key in keys}
                lv = _loss(m, n, t1, t2, tx)
                if lv < best_loss - 1e-15:
                    best, best_loss = c, lv
            r1 = items[best][1]
            for i in range(k):
                s1[i] += r1[i]
                s2[i] += r1[i] * r1[i]
            for key in keys:
                sx[key] += r1[key[0]] * r1[key[1]]
            if best != cur:
                pick[si] = best
                changed = True
        if not changed:
            break
    return tuple(tuple(round(v, ROUND) for v in items[p][1]) for p in pick)


def joint_sample(rows: Sequence[Row], n: int) -> tuple[Row, ...]:
    """At most ``n`` rows standing for ``rows`` (all rows when there are no more than ``n``; else ``select_rows``)."""
    if len(rows) <= n:
        return tuple(tuple(round(v, ROUND) for v in r) for r in sorted(rows, key=_key))
    return select_rows([(1.0, tuple(r)) for r in rows], n)


def mix_joint(parts: Sequence[tuple[float, Sequence[Row]]], n: int) -> tuple[Row, ...]:
    """``n`` equal-weight rows from a weighted mixture of samples (``select_rows`` over the weighted pool).

    Each part is ``(weight, rows)``; its rows share the weight equally, so a part with weight 0.7 supplies about 70 % of
    the rows and the mixture keeps its means, spreads and correlations. Deterministic.
    """
    pool: list[tuple[float, Row]] = []
    for w, rows in parts:
        if w > 0 and rows:
            pool += [(w / len(rows), tuple(r)) for r in rows]
    return select_rows(pool, n) if pool else ()


def _pearson(a: Sequence[float], b: Sequence[float]) -> float:
    n = len(a)
    if n < 3:
        return float("nan")
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa > 0 and sb > 0 else float("nan")


def correlations(rows: Sequence[Row]) -> tuple[dict[str, float], dict[str, float]]:
    """Growth and revision correlations between stuff, movement and control (NaN when undefined)."""
    g = {name: _pearson([r[GROWTH[i]] for r in rows], [r[GROWTH[j]] for r in rows]) for name, i, j in PAIRS}
    v = {name: _pearson([r[REVISION[i]] for r in rows], [r[REVISION[j]] for r in rows]) for name, i, j in PAIRS}
    return g, v


# ---------------------------------------------------------------------------
# The rates a league runs on
# ---------------------------------------------------------------------------

def _prior_tool(prior: Mapping[str, Any], tool: str, exclude: Optional[str]) -> tuple[dict[int, PooledAge], tuple[AgeSpread, ...]]:
    node = prior["leave_one_out"][exclude]["tools"][tool] if exclude else prior["tools"][tool]
    ages = {int(a): PooledAge(int(a), **d) for a, d in node["ages"].items()}
    spread = tuple(AgeSpread(b, d["growth_sd"], d["revision_sd"], d["dof"]) for b, d in prior["tools"][tool]["spread"].items())
    return ages, spread


def _prior_joint(prior: Mapping[str, Any], movement_tool: str, band: str, exclude: Optional[str]) -> Optional[Mapping[str, Any]]:
    node = prior["leave_one_out"][exclude]["joint"] if exclude else prior["joint"]
    out = (node.get(movement_tool) or {}).get(band)
    return out if isinstance(out, Mapping) else None


def pitcher_tool_rates(raw: Optional[Mapping[str, Any]], prior: Mapping[str, Any], movement_tool: str, *,
                       bands: Sequence[tuple[int, int]], s0: float, min_players: int, break_sds: float,
                       joint_n: int, joint_min_obs: int) -> PitcherToolRates:
    """The league's pitcher rates by tool and its joint samples, from the stored ``development_rates.json`` and the prior.

    ``movement_tool`` is ``hra`` or ``movement`` (the league's ``pitcher_run_space`` choice); the prior supplies the
    matching definition. A league without learned pitcher seasons, or without the chosen rating's own seasons, runs on the
    prior for that part, with a note. A source league of the prior blends against the prior built without its own seasons.
    """
    node = (raw or {}).get("pitchers") or {}
    learned = node.get("status") == "learned"
    src = source_league(node, prior) if learned else None
    notes: list[str] = []
    if src:
        notes.append(f"source league of the prior: blended against the prior built without its own seasons ({src})")
    ver = int(prior["version"])
    tools: dict[str, LeagueRates] = {}
    for slot, tool in (("stuff", "stuff"), ("movement", movement_tool), ("control", "control")):
        tnode = (node.get("tools") or {}).get(tool) or {}
        seasons = season_rates_from_json(tnode) if learned and tnode.get("status") == "learned" else []
        pages, spread = _prior_tool(prior, tool, src)
        if not seasons:
            ages, w = blend_league(pages, [], s0, min_players)
            why = "the league has no learned pitcher seasons" if not learned else f"no measured {tool} seasons"
            tools[slot] = LeagueRates("pitcher", "prior_only", 0, w, ver, ages, spread, (), (f"{why}; runs on the prior",))
            continue
        ages, w = blend_league(pages, [r for _, r in seasons], s0, min_players)
        flags = season_break_flags(seasons, pages, spread, break_sds)
        tools[slot] = LeagueRates("pitcher", "blended", len(seasons), w, ver, ages, spread, flags, ())

    joint: dict[str, tuple[Row, ...]] = {}
    source: dict[str, str] = {}
    own = {j["band"]: j for j in (node.get("joint") or []) if j.get("movement_tool") == movement_tool} if learned else {}
    for lo, hi in bands:
        label = band_label(lo, hi)
        pri = _prior_joint(prior, movement_tool, label, src)
        pri_pts = [tuple(float(v) for v in r) for r in pri["points"]] if pri else []
        mine = own.get(label)
        seasons_pts = [(int(s["season"]), [tuple(float(v) for v in r) for r in s["points"]]) for s in (mine or {}).get("seasons", ())
                       if s.get("points")]
        usable = mine is not None and int(mine["n_obs"]) >= joint_min_obs and bool(seasons_pts)
        if usable:
            s = len(seasons_pts)
            w = s / (s + s0)
            parts: list[tuple[float, Sequence[Row]]] = [(w / s, pts) for _, pts in seasons_pts]
            if pri_pts:
                parts.append((1.0 - w, pri_pts))
            joint[label] = mix_joint(parts, joint_n)
            source[label] = "blend" if pri_pts else "league"
        elif pri_pts:
            joint[label] = mix_joint([(1.0, pri_pts)], joint_n)
            source[label] = "prior"
        else:
            notes.append(f"no joint sample for ages {label}")
    status = "blended" if any(t.status == "blended" for t in tools.values()) else "prior_only"
    return PitcherToolRates(movement_tool, status, tools, joint, source, tuple(notes))
