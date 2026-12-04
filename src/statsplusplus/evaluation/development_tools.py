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
# Mapping the joint rows onto the blended per-tool marginals
# ---------------------------------------------------------------------------

KNOT_LEVELS = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
KNOT_NAMES = ("p05", "p10", "p25", "p50", "p75", "p90", "p95")
SHIFT_CLAMP = 1.5               # a mean-shifted coordinate stays within +-this share of the gap


def quantile_at(knots: Sequence[float], u: float) -> float:
    """The value at cumulative probability ``u`` of a distribution known at ``KNOT_LEVELS``.

    Linear between knots; outside the first and last knot the adjacent segment's slope is extended to ``u = 0`` and
    ``u = 1`` (one more segment width at most), so the tails beyond P05 / P95 are not cut off.
    """
    lv = KNOT_LEVELS
    if u <= lv[0]:
        slope = (knots[1] - knots[0]) / (lv[1] - lv[0])
        return knots[0] - slope * (lv[0] - max(0.0, u))
    if u >= lv[-1]:
        slope = (knots[-1] - knots[-2]) / (lv[-1] - lv[-2])
        return knots[-1] + slope * (min(1.0, u) - lv[-1])
    for i in range(len(lv) - 1):
        if u <= lv[i + 1]:
            return knots[i] + (knots[i + 1] - knots[i]) * (u - lv[i]) / (lv[i + 1] - lv[i])
    return knots[-1]


GAMMA_LO, GAMMA_HI = 0.05, 20.0


def quantile_at_shaped(knots: Sequence[float], u: float, gamma: float) -> float:
    """``quantile_at`` with the stretch between two knots bent by ``t ** gamma`` (``t`` the position in the stretch).

    Every knot value is kept, so the stored quantiles are matched exactly; ``gamma > 1`` keeps a stretch near its lower
    knot for longer (lowers the mean), ``gamma < 1`` near its upper knot (raises it). ``gamma = 1`` is ``quantile_at``.
    """
    lv = KNOT_LEVELS
    if u <= lv[0] or u >= lv[-1]:
        return quantile_at(knots, u)
    for i in range(len(lv) - 1):
        if u <= lv[i + 1]:
            t = (u - lv[i]) / (lv[i + 1] - lv[i])
            bend: float = t ** gamma
            return knots[i] + (knots[i + 1] - knots[i]) * bend
    return knots[-1]


def mean_matching_gamma(knots: Sequence[float], us: Sequence[float], target: float) -> tuple[float, float]:
    """The ``gamma`` whose shaped quantiles at ``us`` average ``target`` (bisection on log gamma, bounded), and the
    remaining difference (0 when the target is reachable; else the best bound's miss)."""
    def mean(g: float) -> float:
        return sum(quantile_at_shaped(knots, u, g) for u in us) / len(us)
    lo, hi = math.log(GAMMA_LO), math.log(GAMMA_HI)
    m_lo, m_hi = mean(GAMMA_LO), mean(GAMMA_HI)          # mean is non-increasing in gamma
    if target >= m_lo:
        return GAMMA_LO, m_lo - target
    if target <= m_hi:
        return GAMMA_HI, m_hi - target
    for _ in range(40):
        mid = (lo + hi) / 2
        if mean(math.exp(mid)) > target:
            lo = mid
        else:
            hi = mid
    g = math.exp((lo + hi) / 2)
    return g, mean(g) - target


def band_knots(rates: LeagueRates, lo: int, hi: int, key: str) -> Optional[tuple[float, ...]]:
    """Quantiles of ``growth`` / ``revision`` over the ages of a band: the equal-weight mean of the ages' quantile values."""
    attr = "growth_q" if key == "growth" else "revision_q"
    qs = [getattr(rates.ages[a], attr) for a in range(lo, hi + 1) if a in rates.ages]
    qs = [q for q in qs if all(n in q for n in KNOT_NAMES)]
    if not qs:
        return None
    return tuple(sum(q[n] for q in qs) / len(qs) for n in KNOT_NAMES)


def band_mean(rates: LeagueRates, lo: int, hi: int, key: str) -> Optional[float]:
    vals: list[float] = [float(getattr(rates.ages[a], key)) for a in range(lo, hi + 1) if a in rates.ages]
    return sum(vals) / len(vals) if vals else None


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


def rank_u_strict(values: Sequence[float], seed: int = 0) -> list[float]:
    """Rank positions ``(rank + 0.5) / n`` with ties broken in a fixed pseudo-random order, so the positions are uniform.

    Used to re-read a band's rows at an age's own quantiles: average ranks would give a tie block (the large "no change"
    mass of young players) one shared position and shift the age's quantiles; strict ranks spread the block over its
    whole span, and a flat stretch of the age's quantiles (several knots at "no change") maps it back to a tie. The tie
    order differs by ``seed`` (one per coordinate), so breaking ties adds no correlation between coordinates.
    """
    rng = random.Random(9_973 + seed)
    jitter = [rng.random() for _ in values]
    order = sorted(range(len(values)), key=lambda i: (values[i], jitter[i]))
    u = [0.0] * len(values)
    for pos, i in enumerate(order):
        u[i] = (pos + 0.5) / len(values)
    return u


def map_rows(rows: Sequence[Row], marginals: Sequence[tuple[Optional[Sequence[float]], Optional[Sequence[float]]]],
             means: Sequence[tuple[Optional[float], Optional[float]]]) -> tuple[tuple[Row, ...], int]:
    """Replace each coordinate with the blended per-tool quantile at its rank within ``rows``.

    ``marginals[t]`` is the (growth, revision) quantile knots of tool ``t`` (None when the tool has none stored). The
    rank within the sample is kept (so the rank correlations between tools survive), the marginal becomes the blended one
    exactly. A coordinate without knots is shifted by the difference between its blended mean and the sample mean and
    clamped to +-``SHIFT_CLAMP`` (the number of such coordinates is returned). Finally growth is limited to ``1 + revision``,
    so the current rating can never pass the potential after the year's revision.
    """
    if not rows:
        return (), 0
    n = len(rows)
    cols: list[list[float]] = []
    fallbacks = 0
    for c in range(len(rows[0])):
        t, is_rev = divmod(c, 2)
        vals = [r[c] for r in rows]
        knots = marginals[t][1 if is_rev else 0]
        if knots is not None:
            cols.append([quantile_at(knots, u) for u in rank_u(vals)])
            continue
        fallbacks += 1
        target = means[t][1 if is_rev else 0]
        shift = 0.0 if target is None else target - sum(vals) / n
        cols.append([max(-SHIFT_CLAMP, min(SHIFT_CLAMP, v + shift)) for v in vals])
    out: list[Row] = []
    for i in range(n):
        row = [cols[c][i] for c in range(len(cols))]
        for t in range(len(row) // 2):
            row[2 * t] = min(row[2 * t], 1.0 + row[2 * t + 1])
        out.append(tuple(round(v, ROUND) for v in row))
    return tuple(out), fallbacks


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


def pitcher_tool_rates(raw: Optional[Mapping[str, Any]], prior: Mapping[str, Any], movement_tool: str, *,
                       bands: Sequence[tuple[int, int]], s0: float, min_players: int, break_sds: float,
                       joint_n: int, joint_min_obs: int, leave_out: Optional[str] = None) -> PitcherToolRates:
    """The league's pitcher rates by tool and its joint samples, from the stored ``development_rates.json`` and the prior.

    ``movement_tool`` is ``hra`` or ``movement`` (the league's ``pitcher_run_space`` choice); the prior supplies the
    matching definition. A league without learned pitcher seasons, or without the chosen rating's own seasons, runs on the
    prior for that part, with a note. A source league of the prior blends against the prior built without its own seasons
    (``leave_out`` names it explicitly, for the validation).

    The blended joint rows are then mapped onto the blended per-tool marginals (``map_rows``): each coordinate takes the
    blended quantile at its rank within the band, so the rows' marginals equal the stored rates and the rank structure
    between the tools is the measured one. ``joint_raw`` keeps the rows before the mapping.
    """
    node = (raw or {}).get("pitchers") or {}
    learned = node.get("status") == "learned"
    src = leave_out if leave_out is not None else (source_league(node, prior) if learned else None)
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
    joint_raw: dict[str, tuple[Row, ...]] = {}
    joint_u: dict[str, tuple[Row, ...]] = {}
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
    slots = ("stuff", "movement", "control")
    for lo, hi in bands:
        label = band_label(lo, hi)
        if label not in joint:
            continue
        joint_raw[label] = joint[label]
        marg = [(band_knots(tools[t], lo, hi, "growth"), band_knots(tools[t], lo, hi, "revision")) for t in slots]
        mus = [(band_mean(tools[t], lo, hi, "growth"), band_mean(tools[t], lo, hi, "revision")) for t in slots]
        mapped, fallbacks[label] = map_rows(joint_raw[label], marg, mus)
        joint[label] = restore_dependence(mapped, joint_raw[label])
        cols_u = [rank_u_strict([r[c] for r in joint[label]], seed=c) for c in range(len(joint[label][0]))]
        joint_u[label] = tuple(tuple(col[i] for col in cols_u) for i in range(len(joint[label])))
    status = "blended" if any(t.status == "blended" for t in tools.values()) else "prior_only"
    return PitcherToolRates(movement_tool, status, tools, joint, source, tuple(notes), joint_raw, fallbacks, joint_u)
