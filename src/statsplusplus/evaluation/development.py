"""Pure pieces of the development-rate measurement (no I/O, no DB, no config).

``statsplusplus.data.development_rates`` loads ratings history and builds
:class:`~statsplusplus.models.development.DevObs` rows; everything that turns those rows
into rates lives here so it can be tested on synthetic data:

* ``rates_by_age``        trimmed means, quantiles, the growth / revision pairing, per age
* ``effective_closure``   chain the per-age rates into the share of the gap closed by an age
* ``estimate_noise``      scouting-noise mean correction by gap band and the spread floor (R-I1)
* ``bootstrap_ranges``    by-player bootstrap confidence ranges on every rate (R-I5)
* ``reversal_table``      year-to-year behaviour of potential changes (design section 2.7, D4)

Design: ``.kiro/specs/evaluation-model-finalization/design.md`` section 4.1.
"""

from __future__ import annotations

import math
import random
import statistics as st
from collections import defaultdict
from dataclasses import dataclass, replace
from typing import Mapping, Sequence

from statsplusplus.models.development import (
    AgeRates, ClosureRange, DevObs, JointBin, MeasureSpec, NoiseModel, ReversalRow,
)

QUANTILES: tuple[tuple[str, float], ...] = (
    ("p05", 0.05), ("p10", 0.10), ("p25", 0.25), ("p50", 0.50), ("p75", 0.75), ("p90", 0.90), ("p95", 0.95),
)
NO_PROGRESS_SHARE = 0.02      # growth share at or below this counts as "no progress"
FAST_GROWTH_SHARE = 0.20      # joint-pairing bins: stall <= .02 < slow <= .20 < fast
BIG_MOVE_SHARE = 0.25         # a potential change of this share of the gap is a "big" cut or raise
BOOT_RANGE = (0.05, 0.95)     # bootstrap interval reported on every rate


def quantile(sorted_vals: Sequence[float], f: float) -> float:
    """Lower-index sample quantile (the convention of the Session 117 research scripts)."""
    return sorted_vals[int(f * (len(sorted_vals) - 1))]


def gap_band(gap: float, edges: Sequence[float]) -> int:
    """Index of the first band whose upper edge exceeds ``gap`` (last band is open)."""
    for i, e in enumerate(edges):
        if gap < e:
            return i
    return len(edges)


# ---------------------------------------------------------------------------
# Scouting noise (R-I1)
# ---------------------------------------------------------------------------

def estimate_noise(rows: Sequence[tuple[float, float, float]], edges: Sequence[float],
                   pairs: Sequence[str] = (), min_n: int = 100) -> NoiseModel:
    """Mean change by gap band over pairs with ~zero development.

    ``rows`` are ``(gap, change_in_current, change_in_potential)`` for players over adjacent
    snapshot pairs in which development is ~zero, so any mean change is scouting noise
    correcting itself (a player scouted too low at the start "grows"). The correction is a
    share of the gap per observation, not per year: noise resamples once per observation.
    A band with fewer than ``min_n`` rows uses the pooled share. The sd of the per-row share
    is the noise floor on the spread of annual changes.
    """
    nb = len(edges) + 1
    sum_gap = [0.0] * nb
    sum_c = [0.0] * nb
    sum_p = [0.0] * nb
    cnt = [0] * nb
    gs: list[float] = []
    ps: list[float] = []
    for gap, dc, dp in rows:
        if gap <= 0:
            continue
        b = gap_band(gap, edges)
        sum_gap[b] += gap
        sum_c[b] += dc
        sum_p[b] += dp
        cnt[b] += 1
        gs.append(dc / gap)
        ps.append(dp / gap)
    tot_gap = sum(sum_gap)
    if not gs or tot_gap <= 0:
        return NoiseModel.none()
    pool_c, pool_p = sum(sum_c) / tot_gap, sum(sum_p) / tot_gap
    gshare = tuple(sum_c[b] / sum_gap[b] if cnt[b] >= min_n else pool_c for b in range(nb))
    pshare = tuple(sum_p[b] / sum_gap[b] if cnt[b] >= min_n else pool_p for b in range(nb))
    return NoiseModel(tuple(edges), gshare, pshare, tuple(cnt),
                      st.pstdev(gs) if len(gs) > 1 else 0.0, st.pstdev(ps) if len(ps) > 1 else 0.0,
                      tuple(pairs))


def noise_adjusted_growth(grow: float, gap: float, noise: NoiseModel) -> float:
    """Remove the band's mean scouting-noise correction from an observed change in current."""
    if not noise.growth_share:
        return grow
    return grow - noise.growth_share[gap_band(gap, noise.edges)] * gap


def shrink_spread(q: Mapping[str, float], observed_sd: float, noise_sd: float) -> dict[str, float]:
    """Remove the noise floor from the spread of ``q``: deviations from the median scale by
    sqrt(1 - noise_var / observed_var) (variances subtract when noise is independent)."""
    if observed_sd <= 0 or noise_sd <= 0 or "p50" not in q:
        return dict(q)
    k = math.sqrt(max(0.0, 1.0 - (noise_sd / observed_sd) ** 2))
    mid = q["p50"]
    return {name: mid + (v - mid) * k for name, v in q.items()}


# ---------------------------------------------------------------------------
# Rates
# ---------------------------------------------------------------------------

def _share(x: DevObs, value: float, spec: MeasureSpec) -> float:
    s = value / x.gap
    return s / x.years if spec.annualize_quantiles else s


def _trimmed(shares: Sequence[float], frac: float) -> set[int]:
    """Indices of the top ``frac`` of gainers (by growth share), floor-rounded."""
    k = int(len(shares) * frac)
    if k <= 0:
        return set()
    order = sorted(range(len(shares)), key=lambda i: shares[i])
    return set(order[len(order) - k:])


def _qdict(sorted_vals: Sequence[float]) -> dict[str, float]:
    return {n: quantile(sorted_vals, f) for n, f in QUANTILES}


def _joint(grow_sh: Sequence[float], rev_sh: Sequence[float]) -> tuple[JointBin, ...]:
    bins: dict[str, list[float]] = {"stall": [], "slow": [], "fast": []}
    for g, r in zip(grow_sh, rev_sh):
        bins["stall" if g <= NO_PROGRESS_SHARE else "slow" if g <= FAST_GROWTH_SHARE else "fast"].append(r)
    out = []
    for label in ("stall", "slow", "fast"):
        v = sorted(bins[label])
        if v:
            out.append(JointBin(label, len(v) / len(grow_sh), sum(v) / len(v),
                                {"p10": quantile(v, .10), "p50": quantile(v, .50), "p90": quantile(v, .90)}))
        else:
            out.append(JointBin(label, 0.0, 0.0, {}))
    return tuple(out)


def rates_by_age(obs: Sequence[DevObs], spec: MeasureSpec, noise: NoiseModel | None = None) -> dict[int, AgeRates]:
    """Per-age development rates. Means are gap-weighted ratios over the observations left after
    the top-``spec.trim_top`` gainers are dropped; quantiles and the pairing use every observation."""
    by_age: dict[int, list[DevObs]] = defaultdict(list)
    for x in obs:
        if spec.min_age <= x.age <= spec.max_age and x.gap > 0:
            by_age[x.age].append(x)
    out: dict[int, AgeRates] = {}
    for a in range(spec.min_age, spec.max_age + 1):
        r = by_age.get(a, [])
        if len(r) < spec.min_n:
            continue
        gsh = [_share(x, x.grow, spec) for x in r]
        rsh = [_share(x, x.cut, spec) for x in r]
        trim = _trimmed(gsh, spec.trim_top)
        kept = [x for i, x in enumerate(r) if i not in trim]
        gap_sum = sum(x.gap for x in kept)
        growth = sum(x.grow / x.years for x in kept) / gap_sum
        revision = sum(x.cut / x.years for x in kept) / gap_sum
        gq, rq = _qdict(sorted(gsh)), _qdict(sorted(rsh))
        floor_q = gq
        if noise is not None and noise.growth_sd > 0 and len(gsh) > 1:
            floor_q = shrink_spread(gq, st.pstdev(gsh), noise.growth_sd)
        out[a] = AgeRates(
            age=a, n_obs=len(r), n_players=len({x.pid for x in r}), n_released=sum(x.released for x in r),
            n_trimmed=len(trim), growth=growth, revision=revision,
            growth_lo=None, growth_hi=None, revision_lo=None, revision_hi=None,
            growth_q=gq, revision_q=rq, growth_q_floor=floor_q,
            no_prog=sum(s <= NO_PROGRESS_SHARE for s in gsh) / len(gsh),
            cut25=sum(x.cut / x.gap <= -BIG_MOVE_SHARE for x in r) / len(r),
            raise25=sum(x.cut / x.gap >= BIG_MOVE_SHARE for x in r) / len(r),
            joint=_joint(gsh, rsh))
    return out


def effective_closure(growth: Mapping[int, float], revision: Mapping[int, float], start_age: int,
                      last_age: int, cuts: bool) -> float:
    """Share of a start-age player's gap closed by the end of ``last_age``, stall included.

    Each year closes ``growth * gap`` of the remaining gap; with ``cuts`` the remaining gap
    also shrinks by the yearly potential cut (a lowered ceiling leaves less to close).
    Ages without a measured rate are skipped.
    """
    gap, total = 1.0, 0.0
    for a in range(start_age, last_age + 1):
        if a not in growth:
            continue
        g = max(0.0, growth[a]) * gap
        total += g
        gap = max(0.0, gap - g - (max(0.0, -revision.get(a, 0.0)) * gap if cuts else 0.0))
    return total


def closure_table(rates: Mapping[int, AgeRates], last_age: int) -> list[ClosureRange]:
    g = {a: r.growth for a, r in rates.items()}
    c = {a: r.revision for a, r in rates.items()}
    return [ClosureRange(a, effective_closure(g, c, a, last_age, True), None, None,
                         effective_closure(g, c, a, last_age, False), None, None)
            for a in sorted(rates)]


# ---------------------------------------------------------------------------
# Bootstrap by player (R-I5)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BootRanges:
    """5th / 95th percentile of every rate over player-level resamples."""

    growth: dict[int, tuple[float, float]]
    revision: dict[int, tuple[float, float]]
    closure_cuts: dict[int, tuple[float, float]]
    closure_growth: dict[int, tuple[float, float]]
    n_boot: int


def _pct(v: list[float]) -> tuple[float, float]:
    s = sorted(v)
    return quantile(s, BOOT_RANGE[0]), quantile(s, BOOT_RANGE[1])


def bootstrap_ranges(obs: Sequence[DevObs], spec: MeasureSpec, n_boot: int, seed: int = 20260101) -> BootRanges:
    """Resample players with replacement and recompute the trimmed-mean rates and closures.

    The trimmed set is fixed from the full sample (cheap, and the 99th-percentile cut moves
    little under resampling). Deterministic for a given seed.
    """
    # Which observations the full-sample means trim, by age.
    pool: dict[int, list[DevObs]] = defaultdict(list)
    for x in obs:
        if spec.min_age <= x.age <= spec.max_age and x.gap > 0:
            pool[x.age].append(x)
    trim_ids: set[int] = set()
    for r in pool.values():
        if len(r) >= spec.min_n:
            for i in _trimmed([_share(x, x.grow, spec) for x in r], spec.trim_top):
                trim_ids.add(id(r[i]))
    # Per player: age -> [n_obs, gap, grow/yr, cut/yr] of kept observations.
    per_player: dict[int, dict[int, list[float]]] = defaultdict(dict)
    for a, r in pool.items():
        for x in r:
            row = per_player[x.pid].setdefault(a, [0.0, 0.0, 0.0, 0.0])
            row[0] += 1
            if id(x) not in trim_ids:
                row[1] += x.gap
                row[2] += x.grow / x.years
                row[3] += x.cut / x.years
    players = list(per_player.values())
    rng = random.Random(seed)
    ages = range(spec.min_age, spec.max_age + 1)
    g_draws: dict[int, list[float]] = defaultdict(list)
    r_draws: dict[int, list[float]] = defaultdict(list)
    cc_draws: dict[int, list[float]] = defaultdict(list)
    cg_draws: dict[int, list[float]] = defaultdict(list)
    for _ in range(n_boot):
        acc = {a: [0.0, 0.0, 0.0, 0.0] for a in ages}
        for p in rng.choices(players, k=len(players)):
            for a, row in p.items():
                t = acc[a]
                t[0] += row[0]
                t[1] += row[1]
                t[2] += row[2]
                t[3] += row[3]
        growth = {a: t[2] / t[1] for a, t in acc.items() if t[0] >= spec.min_n and t[1] > 0}
        revision = {a: t[3] / t[1] for a, t in acc.items() if t[0] >= spec.min_n and t[1] > 0}
        for a in growth:
            g_draws[a].append(growth[a])
            r_draws[a].append(revision[a])
            cc_draws[a].append(effective_closure(growth, revision, a, spec.closure_last_age, True))
            cg_draws[a].append(effective_closure(growth, revision, a, spec.closure_last_age, False))
    return BootRanges({a: _pct(v) for a, v in g_draws.items()}, {a: _pct(v) for a, v in r_draws.items()},
                      {a: _pct(v) for a, v in cc_draws.items()}, {a: _pct(v) for a, v in cg_draws.items()}, n_boot)


def with_ranges(rates: Mapping[int, AgeRates], closure: Sequence[ClosureRange],
                boot: BootRanges) -> tuple[dict[int, AgeRates], list[ClosureRange]]:
    """Attach bootstrap ranges to the age rates and closure rows."""
    ages: dict[int, AgeRates] = {}
    for a, r in rates.items():
        g, v = boot.growth.get(a), boot.revision.get(a)
        ages[a] = replace(r, growth_lo=g[0] if g else None, growth_hi=g[1] if g else None,
                          revision_lo=v[0] if v else None, revision_hi=v[1] if v else None)
    rows = []
    for c in closure:
        cc, cg = boot.closure_cuts.get(c.start_age), boot.closure_growth.get(c.start_age)
        rows.append(ClosureRange(c.start_age, c.with_cuts, cc[0] if cc else None, cc[1] if cc else None,
                                 c.growth_only, cg[0] if cg else None, cg[1] if cg else None))
    return ages, rows


# ---------------------------------------------------------------------------
# Year-to-year reversal of potential changes (D4 diagnostic)
# ---------------------------------------------------------------------------

REVERSAL_BANDS: tuple[tuple[str, float, float], ...] = (
    ("cut >= 25%", -math.inf, -0.25), ("cut 10-25%", -0.25, -0.10),
    ("flat", -0.10, 0.10), ("raised >= 10%", 0.10, math.inf),
)


def reversal_table(rows: Sequence[tuple[float, float, float, float, float]]) -> tuple[list[ReversalRow], float]:
    """Window-2 behaviour by window-1 potential change.

    ``rows`` are ``(gap, window1_potential_change, window2_potential_change, window2_growth,
    window2_years)``, all changes relative to the MLB-regular frame. Bands are the window-1
    potential change as a share of the starting gap. Returns the band rows and the all-player
    window-2 potential change per year as a share of the gap (the baseline).
    """
    def ratio(sel: Sequence[tuple[float, float, float, float, float]], i: int) -> float:
        g = sum(r[0] for r in sel)
        return sum(r[i] / r[4] for r in sel) / g if g > 0 else 0.0

    out: list[ReversalRow] = []
    for label, lo, hi in REVERSAL_BANDS:
        sel = [r for r in rows if r[0] > 0 and lo <= r[1] / r[0] < hi]
        if not sel:
            continue
        out.append(ReversalRow(label, len(sel), sum(r[1] / r[0] for r in sel) / len(sel),
                               ratio(sel, 2), ratio(sel, 3)))
    base = [r for r in rows if r[0] > 0]
    return out, ratio(base, 2) if base else 0.0
