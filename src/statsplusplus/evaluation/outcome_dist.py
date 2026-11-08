"""Shared peak-WAR outcome distribution (hitters, v1). Pure: no I/O, no DB.

Hitter-prospect FV is the ladder grade of ``mean_war`` (plus the documented
accuracy / platoon penalties), and the If-it-works / Bust % / Star % columns come
from the same object. Surplus does not read it yet (Phase 4b).

Model: peak WAR = floor_war + F * (ceiling_war - floor_war).
  * floor   = WAR of the pure tool grade (``tool_only_score``), the owned ability.
  * ceiling = WAR of the true ceiling. Both scores map to WAR through the
    run-space spine (``composite_to_runs`` -> ``runs_to_war`` -> ``saturate_war``).
  * F = 0 with probability ``p_bust`` (the player stalls at the floor); otherwise
    F ~ Beta(mean = the league's gap-closure rate for the age, concentration kappa).

``p_bust`` is a PROVISIONAL prior (``OUTCOME_PRIOR``): level base, plus a slope per
year relative to the level's norm age, clamped, scaled by min(1, score gap / 15)
and faded by (1 - stat_confidence) since observed MLB-level performance replaces
the development question.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT, OUTCOME_PRIOR
from statsplusplus.evaluation.facet_runs import composite_to_runs, runs_to_war, saturate_war
from statsplusplus.evaluation.fv import GAP_CLOSURE_HITTER_DEFAULT, _interp_table
from statsplusplus.models.outcome import OutcomeDist
from statsplusplus.utils.positions import LEVEL_NORM_AGE

_LEVEL_ALIASES = {
    "international": "intl", "college": "draft", "hs": "draft",
    "a-short": "a-short", "a short": "a-short",
}


def _level_key(level: str) -> str:
    key = level.strip().lower()
    return _LEVEL_ALIASES.get(key, key)


def score_to_war(
    score: float,
    bucket: str,
    comp_mapping: Mapping[str, Any],
    run_anchor: Mapping[str, float],
) -> float:
    """Composite-scale score -> peak WAR via the run-space spine (hitters)."""
    runs = composite_to_runs(float(score), dict(comp_mapping), bucket)
    return saturate_war(runs_to_war(runs, dict(run_anchor)), dict(run_anchor))


def closure_cap_for_age(age: float, caps: Optional[Mapping[str, Any]]) -> float:
    """Measured upper bound on the gap-closure mean (``OUTCOME_PRIOR['closure_cap_by_age']``).

    1.0 (no cap) at or below the youngest key minus one year; linear between keys;
    the oldest key's value beyond it. Ages <= 22 are never capped with the shipped keys.
    """
    if not caps:
        return 1.0
    pts = sorted((float(k), float(v)) for k, v in caps.items())
    a0 = pts[0][0] - 1.0
    if age <= a0:
        return 1.0
    pts = [(a0, 1.0)] + pts
    if age >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= age <= x1:
            return y0 + (age - x0) / (x1 - x0) * (y1 - y0)
    return 1.0


def bust_probability(
    gap: float,
    age: float,
    level: str,
    stat_confidence: float,
    params: Optional[Mapping[str, Any]] = None,
) -> float:
    """Provisional P(stall at the floor) for a hitter with a score ``gap``."""
    p = params if params is not None else OUTCOME_PRIOR
    key = _level_key(level)
    base = float(p["bust_base"].get(key, p["bust_base_default"]))
    norm_age = LEVEL_NORM_AGE.get(key, 22)
    aged = base + float(p["bust_age_slope"]) * (age - norm_age)
    aged = max(0.0, min(float(p["bust_max"]), aged))
    sc = max(0.0, min(1.0, stat_confidence))
    return aged * min(1.0, max(0.0, gap) / float(p["bust_gap_full"])) * (1.0 - sc)


def outcome_distribution(
    floor_score: float,
    ceiling_score: float,
    age: float,
    level: str,
    bucket: str,
    stat_confidence: float,
    params: Optional[Mapping[str, Any]],
    comp_mapping: Mapping[str, Any],
    run_anchor: Mapping[str, float],
    gap_closure_table: Optional[Mapping[int, float]] = None,
) -> OutcomeDist:
    """Build the peak-WAR distribution for a hitter.

    Args:
        floor_score: Pure tool grade (``tool_only_score``), composite scale.
        ceiling_score: True ceiling, composite scale.
        age, level: Current age and level (display name or key).
        bucket: Positional bucket; SP / RP are not supported in v1.
        stat_confidence: 0..1; fades the bust mass.
        params: ``OUTCOME_PRIOR``-shaped dict (``ModelWeights.outcome_prior``);
            None uses the module default.
        comp_mapping, run_anchor: League run-space calibration
            (``tool_weights.json`` ``run_space``).
        gap_closure_table: League ``gap_closure_hitter`` {age: rate}; None uses
            ``GAP_CLOSURE_HITTER_DEFAULT``.

    Raises:
        ValueError: for pitcher buckets.
    """
    if bucket in ("SP", "RP"):
        raise ValueError(
            f"outcome_distribution does not support pitchers yet (bucket={bucket!r}); "
            "hitters only in v1"
        )
    p = params if params is not None else OUTCOME_PRIOR
    w0 = score_to_war(floor_score, bucket, comp_mapping, run_anchor)
    w1 = score_to_war(ceiling_score, bucket, comp_mapping, run_anchor)
    gap = ceiling_score - floor_score
    ladder = (
        FV_TO_PEAK_WAR_DEFAULT[40], FV_TO_PEAK_WAR_DEFAULT[50], FV_TO_PEAK_WAR_DEFAULT[60]
    )
    if gap <= float(p["gap_point_mass"]) or w1 <= w0:
        return OutcomeDist(w0, w0, 0.0, 0.5, float(p["kappa"]), *ladder)
    table = dict(gap_closure_table) if gap_closure_table else GAP_CLOSURE_HITTER_DEFAULT
    mean = min(_interp_table(table, age), closure_cap_for_age(age, p.get("closure_cap_by_age")))
    mean = max(float(p["closure_floor"]), min(float(p["closure_cap"]), mean))
    pb = bust_probability(gap, age, level, stat_confidence, p)
    return OutcomeDist(w0, w1, pb, mean, float(p["kappa"]), *ladder)
