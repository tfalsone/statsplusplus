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
import random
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
    """Summed growth shares of every rating (the strata order), then the row."""
    tot = row[0]
    for v in row[2::2]:     # a left fold, not ``sum``: Python 3.12's compensated ``sum`` rounds differently and reorders ties
        tot += v
    return (tot, row)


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
    if n < 3 or max(a) == min(a) or max(b) == min(b):     # a constant column: undefined on every Python (before 3.12
        return float("nan")                                 # sum() rounding leaves a tiny spread and r comes out ~1)
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa > 0 and sb > 0 else float("nan")


def correlations(rows: Sequence[Row]) -> tuple[dict[str, float], dict[str, float]]:
    """Growth and revision correlations between the ratings of the rows (pitchers: stuff, movement and control; NaN when
    undefined). Rows of one rating (hitters' bat unit) have no pair: both are empty."""
    k = len(rows[0]) // 2 if rows else 0
    pairs = PAIRS if k == 3 else tuple((f"{i}-{j}", i, j) for i in range(k) for j in range(i + 1, k))
    g = {name: _pearson([r[2 * i] for r in rows], [r[2 * j] for r in rows]) for name, i, j in pairs}
    v = {name: _pearson([r[2 * i + 1] for r in rows], [r[2 * j + 1] for r in rows]) for name, i, j in pairs}
    return g, v


# ---------------------------------------------------------------------------
# Empirical marginals and the mapping of the joint rows onto them (rates version 7)
# ---------------------------------------------------------------------------

MARGINAL_N = 128                 # values stored per marginal (equal weight each)
REPAIR_MISS = 0.05               # re-pair the values only when a drawn Pearson correlation misses its target by more


def weighted_marginal(points: Sequence[tuple[float, float]], n: int = MARGINAL_N) -> tuple[float, ...]:
    """``n`` evenly spaced values of a weighted sample: the value at cumulative weight ``(i + 0.5) / n`` for each ``i``.

    ``points`` are ``(value, weight)``. With weights proportional to each observation's gap, the values average the
    gap-weighted mean (to the resolution of ``n``). Deterministic; ties keep their order.
    """
    pts = sorted(((v, w) for v, w in points if w > 0), key=lambda t: t[0])
    if not pts:
        return ()
    total = sum(w for _, w in pts)
    out: list[float] = []
    cum, j = 0.0, 0
    for i in range(n):
        target = (i + 0.5) / n * total
        while j < len(pts) - 1 and cum + pts[j][1] < target:
            cum += pts[j][1]
            j += 1
        out.append(round(pts[j][0], ROUND))
    return tuple(out)


def mix_marginals(parts: Sequence[tuple[float, Sequence[float]]], n: int = MARGINAL_N) -> tuple[float, ...]:
    """The weighted mixture of equal-weight marginals (``(weight, values)``), as ``n`` evenly spaced values."""
    pts: list[tuple[float, float]] = []
    for w, vals in parts:
        if w > 0 and vals:
            pts += [(v, w / len(vals)) for v in vals]
    return weighted_marginal(pts, n)


def rank_u(values: Sequence[float]) -> list[float]:
    """Cumulative probability of each value's rank within the sample (ties share the average rank)."""
    n = len(values)
    order = sorted(range(n), key=lambda i: values[i])
    u = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        p = ((i + j) / 2.0 + 0.5) / n
        for t in range(i, j + 1):
            u[order[t]] = p
        i = j + 1
    return u


def rank_order_strict(values: Sequence[float], seed: int = 0) -> list[int]:
    """Row indices in ascending order of ``values``, ties broken in a fixed pseudo-random order that differs by ``seed``
    (one per coordinate), so breaking a tie block (the large "no change" mass) adds no correlation between coordinates."""
    rng = random.Random(9_973 + seed)
    jitter = [rng.random() for _ in values]
    return sorted(range(len(values)), key=lambda i: (values[i], jitter[i]))


def assign_by_rank(rows: Sequence[Row], marginals: Sequence[Optional[Sequence[float]]]) -> tuple[tuple[Row, ...], int]:
    """Give each coordinate of ``rows`` the values of its marginal in the rows' rank order (ties broken per coordinate).

    ``marginals[c]`` holds as many values as there are rows (or None: that coordinate keeps its values; the count of such
    coordinates is returned). The rank correlations of the rows are kept exactly; each coordinate's values become the
    marginal's exactly. Finally growth is limited to ``1 + revision`` (the current rating cannot pass the revised potential).
    """
    if not rows:
        return (), 0
    n = len(rows)
    cols = [[r[c] for r in rows] for c in range(len(rows[0]))]
    missing = 0
    for c, marg in enumerate(marginals):
        if marg is None or len(marg) != n:
            missing += 1
            continue
        vals = sorted(marg)
        new = [0.0] * n
        for pos, i in enumerate(rank_order_strict(cols[c], seed=c)):
            new[i] = vals[pos]
        cols[c] = new
    out: list[Row] = []
    for i in range(n):
        row = [cols[c][i] for c in range(len(cols))]
        for t in range(len(row) // 2):
            row[2 * t] = min(row[2 * t], 1.0 + row[2 * t + 1])
        out.append(tuple(round(v, ROUND) for v in row))
    return tuple(out), missing


REPAIR_PASSES = 6
REPAIR_TRIES = 16               # partner rows tried per row, column and pass
_OFFSETS = (1, 2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101, 103, 107, 109, 113, 127)


def _corr_matrix(cols: Sequence[Sequence[float]]) -> dict[tuple[int, int], float]:
    k = len(cols)
    return {(i, j): _pearson(cols[i], cols[j]) for i in range(k) for j in range(i + 1, k)}


def restore_dependence(rows: Sequence[Row], target: Sequence[Row], passes: int = REPAIR_PASSES) -> tuple[Row, ...]:
    """Re-pair the values of ``rows`` so their Pearson and rank correlations match those of ``target`` (deterministic).

    Mapping the coordinates onto new marginals keeps each coordinate's ranks, but the Pearson correlation between two
    coordinates moves with the marginals' shape (by up to +.17 in a band). Each coordinate's set of values is kept (the
    marginals stay exactly as mapped); values are swapped between rows, a few passes, whenever a swap brings the 15 Pearson
    and the 15 rank correlations of the six coordinates closer to the target's. Growth is finally limited to ``1 + revision``.
    """
    n = len(rows)
    if n < 3 or not target:
        return tuple(rows)
    k = len(rows[0])
    x = [[r[c] for r in rows] for c in range(k)]
    u = [rank_u(col) for col in x]
    tp = _corr_matrix([[r[c] for r in target] for c in range(k)])
    ts = _corr_matrix([rank_u([r[c] for r in target]) for c in range(k)])
    keys = list(tp)

    def stats(cols: Sequence[Sequence[float]]) -> tuple[list[float], list[float]]:
        mu = [sum(c) / n for c in cols]
        sd = [math.sqrt(max(1e-18, sum(v * v for v in c) / n - m * m)) for c, m in zip(cols, mu)]
        return mu, sd

    mx, sx = stats(x)
    mu_, su = stats(u)
    cross_x = {key: sum(x[key[0]][i] * x[key[1]][i] for i in range(n)) for key in keys}
    cross_u = {key: sum(u[key[0]][i] * u[key[1]][i] for i in range(n)) for key in keys}

    def pair_loss(key: tuple[int, int], cx: float, cu: float) -> float:
        i, j = key
        px = (cx / n - mx[i] * mx[j]) / (sx[i] * sx[j])
        pu = (cu / n - mu_[i] * mu_[j]) / (su[i] * su[j])
        return (px - tp[key]) ** 2 + (pu - ts[key]) ** 2

    by_col: dict[int, list[tuple[int, int]]] = {c: [key for key in keys if c in key] for c in range(k)}
    for _ in range(passes):
        moved = False
        for c in range(k):
            for i in range(n):
                best_j, best_gain = -1, 1e-6
                for off in _OFFSETS[:REPAIR_TRIES]:
                    j = (i + off) % n
                    if j == i:
                        continue
                    gain = 0.0
                    for key in by_col[c]:
                        d = key[1] if key[0] == c else key[0]
                        dx = (x[c][j] - x[c][i]) * (x[d][i] - x[d][j])
                        du = (u[c][j] - u[c][i]) * (u[d][i] - u[d][j])
                        gain += pair_loss(key, cross_x[key], cross_u[key]) - pair_loss(key, cross_x[key] + dx, cross_u[key] + du)
                    if gain > best_gain:
                        best_j, best_gain = j, gain
                if best_j >= 0:
                    j = best_j
                    for key in by_col[c]:
                        d = key[1] if key[0] == c else key[0]
                        cross_x[key] += (x[c][j] - x[c][i]) * (x[d][i] - x[d][j])
                        cross_u[key] += (u[c][j] - u[c][i]) * (u[d][i] - u[d][j])
                    x[c][i], x[c][j] = x[c][j], x[c][i]
                    u[c][i], u[c][j] = u[c][j], u[c][i]
                    moved = True
        if not moved:
            break
    out: list[Row] = []
    for i in range(n):
        row = [x[c][i] for c in range(k)]
        for t in range(k // 2):
            row[2 * t] = min(row[2 * t], 1.0 + row[2 * t + 1])
        out.append(tuple(round(v, ROUND) for v in row))
    return tuple(out)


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


def pitcher_slots(movement_tool: str) -> tuple[tuple[str, str], ...]:
    """(slot, rating) of the pitchers' three tools; ``movement`` is the league's movement tool."""
    return (("stuff", "stuff"), ("movement", movement_tool), ("control", "control"))


def pitcher_tool_ages(raw: Optional[Mapping[str, Any]], prior: Mapping[str, Any], movement_tool: str, *, s0: float,
                      min_players: int, break_sds: float, leave_out: Optional[str] = None) -> dict[str, LeagueRates]:
    """The league's blended per-age rates of each tool (``stuff``, ``movement`` = the league's movement tool,
    ``control``): the per-tool part of ``pitcher_tool_rates`` without the joint rows (cheap; established pitchers'
    development reads it, pitcher evaluation step 7)."""
    return rating_ages((raw or {}).get("pitchers") or {}, prior, pitcher_slots(movement_tool), "pitcher", s0=s0,
                       min_players=min_players, break_sds=break_sds, leave_out=leave_out)


def rating_ages(node: Mapping[str, Any], prior: Mapping[str, Any], slots: Sequence[tuple[str, str]], kind: str, *,
                s0: float, min_players: int, break_sds: float, leave_out: Optional[str] = None) -> dict[str, LeagueRates]:
    """Blended per-age rates of each rating of one player type's stored node (``pitchers`` or ``hitters``)."""
    learned = node.get("status") == "learned"
    src = leave_out if leave_out is not None else (source_league(node, prior) if learned else None)
    ver = int(prior["version"])
    tools: dict[str, LeagueRates] = {}
    for slot, tool in slots:
        tnode = (node.get("tools") or {}).get(tool) or {}
        seasons = season_rates_from_json(tnode) if learned and tnode.get("status") == "learned" else []
        pages, spread = _prior_tool(prior, tool, src)
        if not seasons:
            ages, w = blend_league(pages, [], s0, min_players)
            why = f"the league has no learned {kind} seasons" if not learned else f"no measured {tool} seasons"
            tools[slot] = LeagueRates(kind, "prior_only", 0, w, ver, ages, spread, (), (f"{why}; runs on the prior",))
            continue
        ages, w = blend_league(pages, [r for _, r in seasons], s0, min_players)
        flags = season_break_flags(seasons, pages, spread, break_sds)
        tools[slot] = LeagueRates(kind, "blended", len(seasons), w, ver, ages, spread, flags, ())
    return tools


def pitcher_tool_rates(raw: Optional[Mapping[str, Any]], prior: Mapping[str, Any], movement_tool: str, *,
                       bands: Sequence[tuple[int, int]], s0: float, min_players: int, break_sds: float,
                       joint_n: int, joint_min_obs: int, leave_out: Optional[str] = None) -> PitcherToolRates:
    """The league's pitcher rates by tool and its joint samples, from the stored ``development_rates.json`` and the prior.

    ``movement_tool`` is ``hra`` or ``movement`` (the league's ``pitcher_run_space`` choice); the prior supplies the
    matching definition. A league without learned pitcher seasons, or without the chosen rating's own seasons, runs on the
    prior for that part, with a note. A source league of the prior blends against the prior built without its own seasons
    (``leave_out`` names it explicitly, for the validation).

    The blended joint rows then take the blended empirical marginals (``assign_by_rank``): each coordinate's values are the
    band's 128 marginal values (league seasons and prior mixed by ``w``), assigned in the rows' rank order, so the drawn
    marginals are the stored ones and the rank correlations between the tools are the real rows'. Values are re-paired
    (``restore_dependence``) only where a Pearson correlation then misses the real rows' by more than ``REPAIR_MISS``.
    ``joint_raw`` keeps the rows before the mapping. Rates version 8: ``joint_age[a]`` is the same band's rows given age
    ``a``'s own blended marginals (each league season's and the prior's marginal at that age, the band's where the age had
    too few players); paths draw ``joint_age``.
    """
    return rating_rates((raw or {}).get("pitchers") or {}, prior, pitcher_slots(movement_tool), movement_tool, "pitcher",
                        bands=bands, s0=s0, min_players=min_players, break_sds=break_sds, joint_n=joint_n,
                        joint_min_obs=joint_min_obs, leave_out=leave_out)


def rating_rates(node: Mapping[str, Any], prior: Mapping[str, Any], slots: Sequence[tuple[str, str]], joint_key: str,
                 kind: str, *, bands: Sequence[tuple[int, int]], s0: float, min_players: int, break_sds: float,
                 joint_n: int, joint_min_obs: int, leave_out: Optional[str] = None) -> PitcherToolRates:
    """``pitcher_tool_rates`` for any player type's stored node: the ratings ``slots`` (``(slot, rating)``) and the joint
    samples stored under ``joint_key`` (pitchers: the movement tool; hitters: ``bat``), blended with ``prior``."""
    movement_tool = joint_key
    learned = node.get("status") == "learned"
    src = leave_out if leave_out is not None else (source_league(node, prior) if learned else None)
    notes: list[str] = []
    if src:
        notes.append(f"source league of the prior: blended against the prior built without its own seasons ({src})")
    tools = rating_ages(node, prior, slots, kind, s0=s0, min_players=min_players, break_sds=break_sds, leave_out=leave_out)

    joint: dict[str, tuple[Row, ...]] = {}
    joint_raw: dict[str, tuple[Row, ...]] = {}
    marginals: dict[str, tuple[tuple[float, ...], ...]] = {}
    repaired: dict[str, bool] = {}
    fallbacks: dict[str, int] = {}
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
    for lo, hi in bands:
        label = band_label(lo, hi)
        if label not in joint:
            continue
        joint_raw[label] = joint[label]
        margs: list[Optional[tuple[float, ...]]] = []
        for slot, tool in slots:
            for key in ("growth", "revision"):
                margs.append(_blended_marginal(node if learned else {}, prior, tool, label, key, src, tools[slot].w, len(joint[label])))
        marginals[label] = tuple(m or () for m in margs)
        joint[label], fallbacks[label], repaired[label] = _map_rows(joint_raw[label], margs)
    joint_age: dict[int, tuple[Row, ...]] = {}
    marginals_age: dict[int, tuple[tuple[float, ...], ...]] = {}
    repaired_age: dict[int, bool] = {}
    age_source: dict[int, str] = {}
    for lo, hi in bands:
        label = band_label(lo, hi)
        if label not in joint_raw:
            continue
        for a in range(lo, hi + 1):
            margs_a: list[Optional[tuple[float, ...]]] = []
            own_age = False
            for slot, tool in slots:
                for key in ("growth", "revision"):
                    m, used = _blended_marginal_age(node if learned else {}, prior, tool, label, a, key, src, tools[slot].w,
                                                    len(joint_raw[label]))
                    margs_a.append(m)
                    own_age = own_age or used
            age_source[a] = "age" if own_age else "band"
            if not own_age:                 # every coordinate fell back to the band: the band's rows serve the age
                joint_age[a], marginals_age[a], repaired_age[a] = joint[label], marginals[label], repaired[label]
                continue
            marginals_age[a] = tuple(m or () for m in margs_a)
            joint_age[a], _, repaired_age[a] = _map_rows(joint_raw[label], margs_a)
    status = "blended" if any(t.status == "blended" for t in tools.values()) else "prior_only"
    return PitcherToolRates(movement_tool, status, tools, joint, source, tuple(notes), joint_raw, fallbacks, marginals, repaired,
                            joint_age, marginals_age, repaired_age, age_source)


def _map_rows(raw: Sequence[Row], margs: Sequence[Optional[Sequence[float]]]) -> tuple[tuple[Row, ...], int, bool]:
    """``raw`` given ``margs`` by rank (``assign_by_rank``), re-paired only where a Pearson correlation then misses the real
    rows' by more than ``REPAIR_MISS``. Returns the rows, the coordinates left unmapped and whether they were re-paired."""
    mapped, missing = assign_by_rank(raw, margs)
    tp, _ = correlations(raw)
    mp, _ = correlations(mapped)
    tr, mr = _rev_corr(raw), _rev_corr(mapped)
    # NaN (a constant coordinate: no correlation) is left out: ``max`` with a NaN depends on the order.
    gaps = [abs(mp[k] - tp[k]) for k in tp] + [abs(mr[k] - tr[k]) for k in tr]
    miss = max([g for g in gaps if not math.isnan(g)], default=0.0)
    rep = miss > REPAIR_MISS
    return (restore_dependence(mapped, raw) if rep else mapped), missing, rep


def _rev_corr(rows: Sequence[Row]) -> dict[str, float]:
    return correlations(rows)[1]


def _marginal_node(container: Mapping[str, Any], tool: str) -> Mapping[str, Any]:
    out = ((container.get("marginals") or {}).get(tool)) or {}
    return out if isinstance(out, Mapping) else {}


def _blended_marginal(node: Mapping[str, Any], prior: Mapping[str, Any], tool: str, band: str, key: str,
                      exclude: Optional[str], w: float, n: int) -> Optional[tuple[float, ...]]:
    """The league's marginal of one tool, coordinate and band: its seasons (weight ``w`` shared equally) mixed with the prior
    (weight ``1 - w``; the leave-one-out prior for a source league). None when neither has values."""
    parts: list[tuple[float, Sequence[float]]] = []
    tnode = (node.get("tools") or {}).get(tool) or {}
    own = [m[key] for m in (tnode.get("marginals") or []) if m.get("band") == band and m.get("age") is None and m.get(key)]
    if own and w > 0:
        parts += [(w / len(own), v) for v in own]
    pnode = prior["leave_one_out"][exclude] if exclude else prior
    pv = (_marginal_node(pnode, tool).get(band) or {}).get(key)
    if pv:
        parts.append((1.0 - w if own and w > 0 else 1.0, pv))
    return mix_marginals(parts, n) if parts else None


def _blended_marginal_age(node: Mapping[str, Any], prior: Mapping[str, Any], tool: str, band: str, age: int, key: str,
                          exclude: Optional[str], w: float, n: int) -> tuple[Optional[tuple[float, ...]], bool]:
    """``_blended_marginal`` for one age (rates version 8): each league season contributes its marginal at ``age`` where it
    has one (enough players), else its band's; the prior its ``age`` entry, else its band's. Also returns whether any part
    was age-specific."""
    parts: list[tuple[float, Sequence[float]]] = []
    used = False
    tnode = (node.get("tools") or {}).get(tool) or {}
    by_season: dict[int, dict[Optional[int], Sequence[float]]] = {}
    for m in tnode.get("marginals") or []:
        if m.get("band") == band and m.get(key):
            by_season.setdefault(int(m.get("season", 0)), {})[m.get("age")] = m[key]
    own: list[Sequence[float]] = []
    for s in sorted(by_season):
        entry = by_season[s]
        if age in entry:
            own.append(entry[age])
            used = True
        elif None in entry:
            own.append(entry[None])
    if own and w > 0:
        parts += [(w / len(own), v) for v in own]
    pnode = _marginal_node(prior["leave_one_out"][exclude] if exclude else prior, tool)
    pa = (pnode.get(str(age)) or {}).get(key)
    pv = pa or (pnode.get(band) or {}).get(key)
    if pv:
        used = used or bool(pa)
        parts.append((1.0 - w if own and w > 0 else 1.0, pv))
    return (mix_marginals(parts, n) if parts else None), used


# ---------------------------------------------------------------------------
# Cache of the mapped rows (pitcher evaluation step 5)
# ---------------------------------------------------------------------------

def rows_fingerprint(pitchers_node: Optional[Mapping[str, Any]], prior: Mapping[str, Any], movement_tool: str,
                     params: Mapping[str, Any]) -> str:
    """Identity of everything the mapped joint rows depend on: the stored pitcher rates, the prior, the movement tool,
    the reader settings and the mapping constants. A cached copy of the rows is valid only under the same fingerprint."""
    import hashlib
    h = hashlib.sha1()
    node = {k: v for k, v in (pitchers_node or {}).items() if k not in ("hitter_tools", "pitcher_tools")}   # display-only splits (§6z7, §7f)
    # The row-selection and re-pairing settings are part of the identity: changing one must rebuild the cached rows.
    algo = (SWAP_PASSES, SWAP_CANDIDATES, STRATUM_WINDOW, REPAIR_PASSES, REPAIR_TRIES, _OFFSETS)
    for part in (node, prior, movement_tool, sorted(params.items()), (MARGINAL_N, REPAIR_MISS, ROUND), algo):
        h.update(repr(part).encode())
        h.update(b"|")
    return h.hexdigest()


def rows_cache(rates: PitcherToolRates, fingerprint: str) -> dict[str, Any]:
    """JSON-ready copy of the rows paths draw (``joint`` per band, ``joint_age`` per age) with their fingerprint."""
    return {"fingerprint": fingerprint, "movement_tool": rates.movement_tool, "status": rates.status,
            "joint": {b: [list(r) for r in rows] for b, rows in rates.joint.items()},
            "joint_age": {str(a): [list(r) for r in rows] for a, rows in rates.joint_age.items()}}


def rates_from_cache(cache: Mapping[str, Any]) -> PitcherToolRates:
    """The rows-only ``PitcherToolRates`` of a cached copy (what ``pitcher_dist.path_tables`` reads; no per-tool rates)."""
    joint = {str(b): tuple(tuple(float(v) for v in r) for r in rows) for b, rows in (cache.get("joint") or {}).items()}
    joint_age = {int(a): tuple(tuple(float(v) for v in r) for r in rows) for a, rows in (cache.get("joint_age") or {}).items()}
    return PitcherToolRates(str(cache.get("movement_tool")), str(cache.get("status")), {}, joint, {}, (),
                            joint_age=joint_age)
