"""Pure pieces of the development-rate measurement (no I/O, no DB, no config).

``statsplusplus.data.development_rates`` loads ratings history and builds
:class:`~statsplusplus.models.development.DevObs` rows; everything that turns those rows
into rates lives here so it can be tested on synthetic data:

* ``rates_by_age``        trimmed means, quantiles, the growth / revision pairing, per age
* ``effective_closure``   chain the per-age rates into the share of the gap closed by an age
* ``estimate_noise``      scouting-noise mean correction by gap band and the spread floor (R-I1)
* ``bootstrap_ranges``    by-player bootstrap confidence ranges on every rate (R-I5)
* ``reversal_table``      year-to-year behaviour of potential changes (design section 2.7, D4)
* ``pool_seasons`` / ``between_season_spread`` / ``blend_league`` / ``league_rates``
                          the common prior, its between-season spread and the per-league blend (Phase 2)
* ``quantile_coverage``   V1 / V2 checks: do predicted quantiles cover realized changes

Design: ``.kiro/specs/evaluation-model-finalization/design.md`` section 4.1.
"""

from __future__ import annotations

import logging
import math
import random
import statistics as st
from collections import defaultdict
from dataclasses import dataclass, replace
from typing import Any, Mapping, Optional, Protocol, Sequence

from statsplusplus.evaluation.constants import DEVELOPMENT_END_GROWTH, DEVELOPMENT_LAST_AGE
from statsplusplus.models.development import (
    AgeRates, AgeSpread, BlendedAge, ClosureRange, DevObs, JointBin, LeagueRates, MeasureSpec, NoiseModel,
    PooledAge, Regime, ReversalRow, SeasonAgeRates,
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


# ---------------------------------------------------------------------------
# Common prior and per-league blend (Phase 2, design section 4.2)
# ---------------------------------------------------------------------------

def season_age_rates(obs: Sequence[DevObs], spec: MeasureSpec, noise: NoiseModel | None = None) -> dict[int, SeasonAgeRates]:
    """Per-age rates of one season's observations (the cycles that hold the season, pooled)."""
    return {a: SeasonAgeRates(a, r.n_obs, r.n_players, r.growth, r.revision, r.growth_q, r.revision_q)
            for a, r in rates_by_age(obs, spec, noise).items()}


def _mean(v: Sequence[float]) -> float:
    return sum(v) / len(v)


def pool_seasons(seasons: Sequence[Mapping[int, SeasonAgeRates]]) -> dict[int, PooledAge]:
    """Pool seasons into one set of per-age rates, every season weighted equally.

    A season is the unit of evidence (a league's seasons differ more than its players do), so a season
    with 5,000 observations counts the same as one with 500. An age missing from a season is skipped for
    that season. Quantiles are the equal-weight mean of the seasons' quantile values, which approximates
    the quantiles of the mixture.
    """
    out: dict[int, PooledAge] = {}
    for a in sorted({a for s in seasons for a in s}):
        rows = [s[a] for s in seasons if a in s]
        out[a] = PooledAge(
            a, _mean([r.growth for r in rows]), _mean([r.revision for r in rows]),
            {k: _mean([r.growth_q[k] for r in rows]) for k in rows[0].growth_q},
            {k: _mean([r.revision_q[k] for r in rows]) for k in rows[0].revision_q},
            len(rows), sum(r.n_obs for r in rows), sum(r.n_players for r in rows))
    return out


def between_season_spread(leagues: Sequence[Sequence[Mapping[int, SeasonAgeRates]]],
                          bands: Sequence[tuple[int, int]]) -> tuple[AgeSpread, ...]:
    """Between-season sd of the yearly mean rates, pooled over the ages of each band and over leagues.

    Each league with ``k`` seasons contributes ``k - 1`` degrees of freedom per age (sum of squared
    deviations from the league's own mean at that age). A league with one season contributes nothing,
    and a band with no degrees of freedom reports sd 0 with ``dof = 0`` (no estimate).
    """
    out = []
    for lo, hi in bands:
        ssg = ssr = 0.0
        dof = 0
        for league in leagues:
            for a in range(lo, hi + 1):
                rows = [s[a] for s in league if a in s]
                if len(rows) < 2:
                    continue
                mg, mr = _mean([r.growth for r in rows]), _mean([r.revision for r in rows])
                ssg += sum((r.growth - mg) ** 2 for r in rows)
                ssr += sum((r.revision - mr) ** 2 for r in rows)
                dof += len(rows) - 1
        out.append(AgeSpread(f"{lo}-{hi}", math.sqrt(ssg / dof) if dof else 0.0,
                             math.sqrt(ssr / dof) if dof else 0.0, dof))
    return tuple(out)


def blend_league(prior: Mapping[int, PooledAge], league: Sequence[Mapping[int, SeasonAgeRates]],
                 s0: float, min_players: int) -> tuple[dict[int, BlendedAge], float]:
    """Blend the prior with a league's own seasons: ``w = S / (S + s0)``, ``S = len(league)``.

    An age where the league's own evidence is below ``min_players`` distinct players uses the prior.
    Returns the per-age rates and ``w`` (0 when the league has no usable season).
    """
    s = len(league)
    w = s / (s + s0) if s > 0 else 0.0
    own = pool_seasons(league)
    out: dict[int, BlendedAge] = {}
    for a in sorted(set(prior) | set(own)):
        p, o = prior.get(a), own.get(a)
        if o is not None and o.n_players >= min_players and w > 0:
            if p is None:
                out[a] = BlendedAge(a, o.growth, o.revision, dict(o.growth_q), dict(o.revision_q), "blend", 1.0, o.n_players)
                continue
            out[a] = BlendedAge(
                a, w * o.growth + (1 - w) * p.growth, w * o.revision + (1 - w) * p.revision,
                {k: w * o.growth_q[k] + (1 - w) * p.growth_q[k] for k in p.growth_q},
                {k: w * o.revision_q[k] + (1 - w) * p.revision_q[k] for k in p.revision_q},
                "blend", w, o.n_players)
        elif p is not None:
            out[a] = BlendedAge(a, p.growth, p.revision, dict(p.growth_q), dict(p.revision_q), "prior", 0.0,
                                o.n_players if o is not None else 0)
    return out, w


def season_break_flags(league: Sequence[tuple[int, Mapping[int, SeasonAgeRates]]], prior: Mapping[int, PooledAge],
                       spread: Sequence[AgeSpread], sds: float) -> tuple[str, ...]:
    """Flag (report only) a newest season whose band-mean growth differs from its reference by more
    than ``sds`` between-season sds: a season break (the commissioner changed a setting, or the engine
    did). The reference is the league's earlier seasons, or the prior when the league has one season.
    Only the newest season is judged, so one outlier does not flag the seasons it is compared with. A
    band with no spread estimate (``dof = 0``) is not judged."""
    if not league:
        return ()
    ordered = sorted(league, key=lambda t: t[0])
    label, rates = ordered[-1]
    earlier = [r for _, r in ordered[:-1]]
    ref = pool_seasons(earlier) if earlier else prior
    ref_name = "the league's earlier seasons" if earlier else "the prior"
    flags: list[str] = []
    for sp in spread:
        lo, hi = (int(x) for x in sp.band.split("-"))
        diffs = [rates[a].growth - ref[a].growth for a in range(lo, hi + 1) if a in rates and a in ref]
        if not diffs or sp.dof == 0 or sp.growth_sd <= 0:
            continue
        d = _mean(diffs)
        if abs(d) > sds * sp.growth_sd:
            flags.append(f"season {label}: ages {sp.band} growth {d:+.3f} per year vs {ref_name} "
                         f"(more than {sds:g} between-season sds of {sp.growth_sd:.3f})")
    return tuple(flags)


def season_rates_from_json(raw: Mapping[str, Any]) -> list[tuple[int, dict[int, SeasonAgeRates]]]:
    """``(season, ages)`` for each stored season of one player type's JSON (``TypeRates`` as a dict)."""
    out = []
    try:
        for srow in raw.get("seasons") or []:
            ages = {int(a): SeasonAgeRates(**d) for a, d in (srow.get("ages") or {}).items()}
            out.append((int(srow["season"]), ages))
    except (TypeError, KeyError, ValueError) as e:
        # A stored file from another rates version: run on the prior only until the next measurement rewrites it.
        logging.getLogger(__name__).warning("stored development rates do not match this version (%s): using the prior only", e)
        return []
    return out


def prior_from_constant(prior: Mapping[str, Any], kind: str, exclude: Optional[str] = None
                        ) -> tuple[dict[int, PooledAge], tuple[AgeSpread, ...]]:
    """Typed per-age rates and spread of ``DEVELOPMENT_PRIOR[kind]`` (kind ``hitters`` or ``pitchers``).

    ``exclude`` names a source league (``sources[i]["league"]``): its rates come from the prior built without
    that league's seasons (``leave_one_out``). The spread is always the full prior's: it measures how much
    seasons differ, which does not depend on which league is being predicted.
    """
    node = prior["leave_one_out"][exclude][kind] if exclude else prior[kind]
    ages = {int(a): PooledAge(int(a), **d) for a, d in node["ages"].items()}
    spread = tuple(AgeSpread(band, d["growth_sd"], d["revision_sd"], d["dof"]) for band, d in prior[kind]["spread"].items())
    return ages, spread


def source_league(stored: Mapping[str, Any], prior: Mapping[str, Any]) -> Optional[str]:
    """The prior's source league whose seasons this league's stored cycles contain, or None.

    A source league learns against the prior built without its own seasons (leave-one-out), so its own
    data is not counted twice. Matching is by the exact cycle dates the prior was built from, so it needs
    no league name and survives a league adding later seasons.
    """
    have = {(c["start"], c["end"]) for c in stored.get("cycles") or []}
    for src in prior["sources"]:
        want = {tuple(c.split(" -> ")) for cs in src["cycles"].values() for c in cs}
        if want and want <= have:
            return str(src["league"])
    return None


def league_rates(raw: Optional[Mapping[str, Any]], kind: str, prior: Mapping[str, Any], *,
                 s0: float, min_players: int, break_sds: float, leave_one_out: bool = True) -> LeagueRates:
    """The rates a league runs on, from its stored ``development_rates.json`` (or None) and the prior.

    ``kind`` is ``hitter`` or ``pitcher``. A league with no stored file, no learned rates (R-E3) or no
    seasons runs on the full prior alone, with a note saying why. A source league of the prior (vMLB, PPL)
    blends against the prior built without its own seasons; eMLB and any other league use the full prior.
    ``leave_one_out=False`` gives the pre-LOO behavior (for the report's before / after).
    """
    key = "hitters" if kind == "hitter" else "pitchers"
    tr = (raw or {}).get(key) or {}
    seasons = season_rates_from_json(tr) if tr.get("status") == "learned" else []
    ver = int(prior["version"])
    src = source_league(tr, prior) if seasons and leave_one_out else None
    pages, spread = prior_from_constant(prior, key, src)
    if not seasons:
        why = tr.get("status_reason") or ("no development_rates.json" if raw is None else f"status {tr.get('status', 'missing')}")
        ages, w = blend_league(pages, [], s0, min_players)
        return LeagueRates(kind, "prior_only", 0, w, ver, ages, spread, (), (f"no learned seasons ({why}); runs on the prior",))
    ages, w = blend_league(pages, [r for _, r in seasons], s0, min_players)
    flags = season_break_flags(seasons, pages, spread, break_sds)
    notes = (f"source league of the prior: blended against the prior built without its own seasons ({src})",) if src else ()
    return LeagueRates(kind, "blended", len(seasons), w, ver, ages, spread, flags, notes)


# ---------------------------------------------------------------------------
# Coverage of predicted quantiles (V1 / V2, design section 4.5)
# ---------------------------------------------------------------------------

class RateLike(Protocol):
    """The fields a per-age rate set exposes (``PooledAge`` and ``BlendedAge`` both do)."""

    growth: float
    revision: float
    growth_q: dict[str, float]
    revision_q: dict[str, float]


COVERAGE_LEVELS: tuple[tuple[str, float], ...] = (("p10", 0.10), ("p50", 0.50), ("p90", 0.90))
COVERAGE_TIE = 0.005   # shares within this of the predicted quantile tie (the "no change" mass sits at about -0.002)


def interval_miss(lo: float, hi: float, nominal: float) -> float:
    """Distance of the nominal level from the realized coverage interval ``[lo, hi]`` (0 inside it)."""
    return max(0.0, lo - nominal, nominal - hi)


def quantile_coverage(obs: Sequence[DevObs], rates: Mapping[int, RateLike], bands: Sequence[tuple[int, int]],
                      spec: MeasureSpec) -> dict[str, dict[str, Any]]:
    """Do the predicted quantiles cover the realized per-observation shares?

    For each age band (and ``all``): the realized coverage of the predicted P10 / P50 / P90 of each
    observation's age, as an interval ``[lo, hi]``: ``lo`` is the share of observations strictly below
    the predicted quantile and ``hi`` the share at or below it, with shares within ``COVERAGE_TIE`` of the
    quantile counted only in ``hi``. A large share of young players sit exactly at "no change" (and older
    players at "no cut"), so a quantile that falls inside that mass has a coverage range, not a point:
    the nominal level is met when it lies inside ``[lo, hi]`` (see ``interval_miss``). Also the number of
    observations and the gap-weighted difference between the predicted and realized trimmed mean
    rate (mean over the band's ages weighted by observations). Ages with no prediction are skipped.
    """
    out: dict[str, dict[str, Any]] = {}
    realized = rates_by_age(obs, spec)
    for label, lo, hi in [(f"{lo}-{hi}", lo, hi) for lo, hi in bands] + [("all", min(r.age for r in obs) if obs else 0, max(r.age for r in obs) if obs else 0)]:
        sel = [x for x in obs if lo <= x.age <= hi and x.age in rates and x.gap > 0]
        if not sel:
            continue
        row: dict[str, Any] = {"n": len(sel)}
        for metric in ("growth", "revision"):
            def share(x: DevObs) -> float:
                v = x.grow if metric == "growth" else x.cut
                return v / x.gap / x.years
            for name, _ in COVERAGE_LEVELS:
                below = at_or_below = 0
                for x in sel:
                    q = (rates[x.age].growth_q if metric == "growth" else rates[x.age].revision_q)[name]
                    d = share(x) - q
                    below += d < -COVERAGE_TIE
                    at_or_below += d <= COVERAGE_TIE
                row[f"{metric}_{name}"] = (below / len(sel), at_or_below / len(sel))
            ages = [a for a in realized if lo <= a <= hi and a in rates]
            tot = sum(realized[a].n_obs for a in ages)
            row[f"{metric}_mean_diff"] = (
                sum(realized[a].n_obs * ((rates[a].growth - realized[a].growth) if metric == "growth"
                                         else (rates[a].revision - realized[a].revision)) for a in ages) / tot
                if tot else None)
        out[label] = row
    return out


# ---------------------------------------------------------------------------
# Regime (experimental development settings, D1 safeguard / D2)
# ---------------------------------------------------------------------------

def resolve_regime(prev: Optional[Mapping[str, Any]], settings: Mapping[str, Any], game_date: Optional[str]) -> Regime:
    """The regime after reading the league's current experimental settings.

    ``prev`` is the stored ``regime`` (or None). Only a change from one filled-in set to a different
    one restarts the learned history (``since = game_date``). First entry, clearing, or an unchanged
    set keeps the stored ``since``: without a recorded earlier value there is nothing to say changed.
    """
    cur = {k: v for k, v in settings.items() if v not in (None, "")}
    old = dict((prev or {}).get("settings") or {})
    since = (prev or {}).get("since")
    if old and cur and old != cur:
        since = game_date
    return Regime(cur, since)


def settings_warnings(settings: Mapping[str, Any], source_settings: Optional[Mapping[str, Any]]) -> tuple[str, ...]:
    """Divergence warning for entered settings against the prior's source leagues (flag only).

    The source leagues' settings are unknown unless the prior records them; then nothing can be compared,
    and the warning says so instead of staying silent.
    """
    if not settings:
        return ()
    if not source_settings:
        return ("experimental development settings are entered, but the common prior's source leagues' "
                "settings are unknown: no divergence can be checked, and the settings are used only "
                "as regime markers",)
    diff = {k: (v, source_settings.get(k)) for k, v in settings.items() if source_settings.get(k) not in (None, v)}
    if diff:
        return ("league development settings differ from the prior's source leagues "
                + ", ".join(f"{k} {a!r} vs {b!r}" for k, (a, b) in sorted(diff.items()))
                + ": the prior may fit this league less well (not adjusted)",)
    return ()


# ---------------------------------------------------------------------------
# One development source (Phase 3): closure, progress and the end of development from the league rates
# ---------------------------------------------------------------------------

class GrowthRates(Protocol):
    """Per-age growth and potential revision (``BlendedAge`` and ``PooledAge`` both fit)."""

    @property
    def growth(self) -> float: ...

    @property
    def revision(self) -> float: ...


def closure_by_age(ages: Mapping[int, GrowthRates], last_age: int = DEVELOPMENT_LAST_AGE) -> dict[int, float]:
    """Effective share of the gap closed by the end of ``last_age``, per start age (stall and cuts included)."""
    g = {a: r.growth for a, r in ages.items()}
    c = {a: r.revision for a, r in ages.items()}
    return {a: effective_closure(g, c, a, last_age, True) for a in sorted(ages)}


def closure_at(table: Mapping[int, float], age: float) -> float:
    """Closure for a (fractional) age: the youngest value below the table, 0 from the age after the last
    measured one (development is over), linear in between."""
    if not table:
        return 0.0
    lo_age, hi_age = min(table), max(table)
    if age <= lo_age:
        return table[lo_age]
    if age >= hi_age + 1:
        return 0.0
    lo = int(age)
    frac = age - lo
    return table.get(lo, table[lo_age]) * (1 - frac) + table.get(lo + 1, 0.0) * frac


def closure_between(ages: Mapping[int, GrowthRates], start_age: float, to_age: float) -> float:
    """Expected share of the gap at ``start_age`` closed by ``to_age`` (ages before ``to_age`` develop),
    stall and cuts included. Fractional ``to_age`` interpolates linearly; ``to_age <= start_age`` is 0."""
    if to_age <= start_age:
        return 0.0
    g = {a: r.growth for a, r in ages.items()}
    c = {a: r.revision for a, r in ages.items()}
    a0 = int(start_age)
    hi = int(to_age)
    base = effective_closure(g, c, a0, hi - 1, True) if hi > a0 else 0.0
    frac = to_age - hi
    if frac <= 0:
        return base
    return base + frac * (effective_closure(g, c, a0, hi, True) - base)


def development_end_age(ages: Mapping[int, GrowthRates], threshold: float = DEVELOPMENT_END_GROWTH,
                        last_age: int = DEVELOPMENT_LAST_AGE) -> int:
    """First age from which growth stays below ``threshold`` (share of gap per year) through ``last_age``;
    ``last_age + 1`` when the type is still growing at the last measured age."""
    end = last_age + 1
    for a in sorted(ages, reverse=True):
        if a > last_age:
            continue
        if ages[a].growth >= threshold:
            break
        end = a
    return end


def development_ages(raw: Optional[Mapping[str, Any]], kind: str) -> dict[int, BlendedAge]:
    """The league's blended per-age rates for ``hitter`` / ``pitcher`` (prior alone without learned seasons)."""
    from statsplusplus.evaluation.constants import (
        DEVELOPMENT_BLEND_S0, DEVELOPMENT_BREAK_SDS, DEVELOPMENT_MIN_PLAYERS, DEVELOPMENT_PRIOR,
    )
    return league_rates(raw, kind, DEVELOPMENT_PRIOR, s0=DEVELOPMENT_BLEND_S0, min_players=DEVELOPMENT_MIN_PLAYERS,
                        break_sds=DEVELOPMENT_BREAK_SDS).ages


def development_closure(raw: Optional[Mapping[str, Any]], kind: str) -> dict[int, float]:
    """The league's effective closure table (``closure_by_age`` of its blended rates)."""
    return closure_by_age(development_ages(raw, kind))
