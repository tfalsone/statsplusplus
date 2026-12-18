"""Shared peak-WAR outcome distribution of a hitter prospect. Pure: no I/O, no DB.

Hitter-prospect FV is the ladder grade of the distribution's floored mean (minus the documented weak-platoon
penalty); the Upper tail / Bust % / Star % columns, the surplus points and the odds display come from the same object.

Model: peak WAR = floor_war + F * (ceiling_war - floor_war), one point per development path.
  * floor   = WAR of the pure tool grade (``tool_only_score``), the owned ability.
  * ceiling = WAR of the true ceiling. Both scores map to WAR through the run-space spine
    (``composite_to_runs`` -> ``runs_to_war`` -> ``saturate_war``).
  * F = the path's progress of the bat unit (``development_paths``): the league's measured per-year rows (the bat unit on
    the pitchers' row machinery, the yearly mean floor of the closure chain, and since arm G the age band x gap tercile
    cells), years independent, to the last development age. A path may end below the floor (F < 0); there is no separate
    stall mass: a bust is a path that ends near or below the floor (finalization STATUS 3dd-3yy).
"""

from __future__ import annotations

import math
from functools import lru_cache
from statistics import NormalDist
from typing import Any, Callable, Mapping, Optional, Sequence

from statsplusplus.evaluation.constants import (FV_TO_PEAK_WAR_DEFAULT, OUTCOME_PRIOR, OUTCOME_RESIDUAL_BIN,
                                                OUTCOME_RESIDUAL_K, OUTCOME_RESIDUAL_SD)
from statsplusplus.evaluation.facet_runs import composite_to_runs, runs_to_war, saturate_war
from statsplusplus.models.outcome import EmpiricalOutcomeDist


@lru_cache(maxsize=4)
def residual_offsets(k: int = OUTCOME_RESIDUAL_K) -> tuple[float, ...]:
    """``k`` equal-weight mid-quantiles of the standard normal, rescaled to variance exactly 1 (deterministic)."""
    z = [NormalDist().inv_cdf((i + 0.5) / k) for i in range(k)]
    s = math.sqrt(sum(x * x for x in z) / k)
    return tuple(x / s for x in z)


def convolve_residual(raw: Sequence[float], sd: float, bend: Callable[[float], float]
                      ) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """The talent residual (finalization STATUS 5f): every outcome ``raw`` (unbent WAR, equal weights) carries the
    ``residual_offsets`` at ``sd``, then the WAR bend. Raw values are first merged into bins of ``OUTCOME_RESIDUAL_BIN`` x sd
    at their weighted mean (the mean is exact; the variance changes by under bin^2 / 12 x sd^2). Returns ascending values and
    their weights. ``sd`` <= 0: the bent raw values, equal weights (the distribution without the residual)."""
    if sd <= 0.0:
        vals = sorted(bend(r) for r in raw)
        return tuple(vals), tuple([1.0 / len(vals)] * len(vals))
    width = OUTCOME_RESIDUAL_BIN * sd
    bins: dict[int, list[float]] = {}
    floor, get = math.floor, bins.get
    for r in raw:
        key = floor(r / width)
        b = get(key)
        if b is None:
            bins[key] = [1.0, 0.0 + r]
        else:
            b[0] += 1.0
            b[1] += r
    n, offs = float(len(raw)), residual_offsets()
    k = float(len(offs))
    sdz = [sd * z for z in offs]
    many = getattr(bend, "many", None)
    pairs = []
    for c, s in bins.values():
        mean, w = s / c, c / (n * k)
        if many is not None:
            pairs.extend([(v, w) for v in many([mean + d for d in sdz])])
        else:
            pairs.extend([(bend(mean + d), w) for d in sdz])
    pairs.sort()
    return tuple(v for v, _ in pairs), tuple(w for _, w in pairs)


def unsaturate_war(war: float, anchor: Mapping[str, float]) -> float:
    """Inverse of ``facet_runs.saturate_war`` (identity without the caps). Inside the caps by construction; clamped there."""
    top, bot, mid = anchor.get("sat_top"), anchor.get("sat_bot"), anchor.get("sat_mid")
    if top is None or bot is None or mid is None:
        return war
    span = max(0.1, top - mid) if war >= mid else max(0.1, mid - bot)
    x = max(-1.0 + 1e-12, min(1.0 - 1e-12, (war - mid) / span))
    return mid + span * math.atanh(x)


def unsaturator(anchor: Mapping[str, float]) -> Callable[[float], float]:
    """``unsaturate_war`` for one anchor as a closure (identical arithmetic; hoists the anchor lookups out of the per-path loop)."""
    top, bot, mid = anchor.get("sat_top"), anchor.get("sat_bot"), anchor.get("sat_mid")
    if top is None or bot is None or mid is None:
        return lambda war: war
    up, down = max(0.1, top - mid), max(0.1, mid - bot)
    lo, hi = -1.0 + 1e-12, 1.0 - 1e-12
    atanh = math.atanh

    def f(war: float) -> float:
        span = up if war >= mid else down
        x = max(lo, min(hi, (war - mid) / span))
        return mid + span * atanh(x)
    return f


def saturator(anchor: Mapping[str, float]) -> Callable[[float], float]:
    """``facet_runs.saturate_war`` for one anchor as a closure (identical arithmetic; no per-call copy of the anchor)."""
    if all(anchor.get(k) is not None for k in ("sat_bot", "sat_mid", "sat_top")):
        from statsplusplus.evaluation.facet_runs import WarSaturator
        return WarSaturator(anchor)
    a = dict(anchor)
    return lambda x: saturate_war(x, a)


def score_to_war(
    score: float,
    bucket: str,
    comp_mapping: Mapping[str, Any],
    run_anchor: Mapping[str, float],
) -> float:
    """Composite-scale score -> peak WAR via the run-space spine (hitters)."""
    runs = composite_to_runs(float(score), dict(comp_mapping), bucket)
    return saturate_war(runs_to_war(runs, dict(run_anchor)), dict(run_anchor))


def war_to_score(war: float, bucket: str, comp_mapping: Mapping[str, Any], run_anchor: Mapping[str, float]) -> float:
    """Peak WAR -> composite-scale score, unrounded: the inverse of ``score_to_war`` along the model's own chain (the
    body of ``facet_runs.runs_to_composite`` for the hybrid map, without its final rounding). Rounded, it equals
    ``runs_to_composite`` of the same runs."""
    from statsplusplus.utils.positions import POSITIONAL_WAR_ADJUSTMENTS
    m, a = comp_mapping, run_anchor
    runs = unsaturate_war(war, a) * a["runs_per_win"] - a["replacement_runs"]
    tc, ppw, slope, gc = m["target_center"], m["pts_per_war"], m["slope"], m["global_center"]
    adj = POSITIONAL_WAR_ADJUSTMENTS.get(bucket, 0.0)
    comp = tc + adj * ppw + (runs - adj * (ppw / slope) - gc) * slope
    knee, cap = m.get("top_knee", 70.0), m.get("cap", 80.0)
    if comp > knee:
        span = cap - knee
        comp = knee + span * math.tanh((comp - knee) / span)
    return float(max(m.get("floor", 20.0), min(cap, comp)))


def hitter_path_outcome(
    floor_score: float,
    ceiling_score: float,
    bucket: str,
    table: Any,
    params: Optional[Mapping[str, Any]],
    comp_mapping: Mapping[str, Any],
    run_anchor: Mapping[str, float],
    residual_scale: float = 1.0,
) -> EmpiricalOutcomeDist:
    """Hitter peak-WAR distribution from one development path table (the player's start age and gap band).

    peak WAR = floor_war + F * (ceiling_war - floor_war), one point per path, F = the path's progress of the bat unit
    (bounded above at 1, not below). A gap at or below ``gap_point_mass`` (or no WAR above the floor) is a point mass at
    the floor.
    """
    if bucket in ("SP", "RP"):
        raise ValueError("hitter_path_outcome is for hitters")
    p = params if params is not None else OUTCOME_PRIOR
    w0 = score_to_war(floor_score, bucket, comp_mapping, run_anchor)
    w1 = score_to_war(ceiling_score, bucket, comp_mapping, run_anchor)
    ladder = (FV_TO_PEAK_WAR_DEFAULT[40], FV_TO_PEAK_WAR_DEFAULT[50], FV_TO_PEAK_WAR_DEFAULT[60])
    # The talent residual is a rate (WAR per 600 PA, STATUS 5i). The chain's peak WAR is on the same 600-PA basis, so the
    # rate applies as is; the value path scales every year by its playing time. ``residual_scale`` = 1 - the stat-WAR weight.
    sd = float(OUTCOME_RESIDUAL_SD["hitter"]) * float(residual_scale)
    point = ceiling_score - floor_score <= float(p["gap_point_mass"]) or w1 <= w0
    if sd <= 0.0:
        if point:
            return EmpiricalOutcomeDist(w0, w0, (w0,), (1.0,), *ladder)
        values = sorted(w0 + pr[0] * (w1 - w0) for pr in table.progress)
        n = len(values)
        return EmpiricalOutcomeDist(w0, w1, tuple(values), tuple([1.0 / n] * n), *ladder)
    # The talent residual (STATUS 5f) is added in unbent WAR: each path's bent WAR is unbent, offset, and bent again.
    bent = [w0] if point else [w0 + pr[0] * (w1 - w0) for pr in table.progress]
    unsat = unsaturator(run_anchor)
    vals, wts = convolve_residual([unsat(v) for v in bent], sd, saturator(run_anchor))
    return EmpiricalOutcomeDist(w0, w0 if point else w1, vals, wts, *ladder)


def hitter_outcome(
    floor_score: float,
    ceiling_score: float,
    age: float,
    bucket: str,
    paths: Mapping[int, Any],
    params: Optional[Mapping[str, Any]],
    comp_mapping: Mapping[str, Any],
    run_anchor: Mapping[str, float],
    residual_scale: float = 1.0,
) -> EmpiricalOutcomeDist:
    """The hitter outcome distribution every caller builds (FV grade, surplus, odds display, validation report): the
    league's path tables (``service.hitter_path_tables``) at the player's age and starting composite gap."""
    from statsplusplus.evaluation.pitcher_dist import table_for
    gap = max(0.0, float(ceiling_score) - float(floor_score))
    return hitter_path_outcome(float(floor_score), float(ceiling_score), bucket, table_for(paths, int(age), (gap,)),
                               params, comp_mapping, run_anchor, residual_scale)


def residual_scale(career_pa: float, career_ip: float, bucket: str) -> float:
    """1 - the stat-WAR weight the projection already gives the player's MLB record (``player_value.stat_war_weight``);
    1.0 with no record. The talent residual is measured against the tool-only chain; the projection keeps only the
    (1 - weight) tool-only share, so only that share carries the tool-only error (STATUS 5i)."""
    from statsplusplus.evaluation.constants import STAT_WAR_WEIGHT_CAP, STAT_WAR_WEIGHT_CAP_RP
    from statsplusplus.evaluation.player_value import stat_war_weight
    cap = STAT_WAR_WEIGHT_CAP_RP if bucket == "RP" else STAT_WAR_WEIGHT_CAP
    return 1.0 - stat_war_weight(int(career_pa or 0), float(career_ip or 0.0), cap=cap)
