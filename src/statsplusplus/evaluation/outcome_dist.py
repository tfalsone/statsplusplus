"""Shared peak-WAR outcome distribution (hitters, v1). Pure: no I/O, no DB.

Hitter-prospect FV is the ladder grade of ``mean_war`` (plus the documented
accuracy / platoon penalties), and the If-it-works / Bust % / Star % columns come
from the same object. Surplus does not read it yet (Phase 4b).

Model: peak WAR = floor_war + F * (ceiling_war - floor_war).
  * floor   = WAR of the pure tool grade (``tool_only_score``), the owned ability.
  * ceiling = WAR of the true ceiling. Both scores map to WAR through the
    run-space spine (``composite_to_runs`` -> ``runs_to_war`` -> ``saturate_war``).
  * F = 0 with probability ``p_bust`` (the player stalls at the floor); otherwise
    F ~ Beta(mean m, concentration kappa), where m = closure / (1 - p_bust) and ``closure`` is the
    league's measured effective closure by 27 for the age (stall included), so E[F] = closure.

``p_bust`` is a PROVISIONAL prior (``OUTCOME_PRIOR``): level base, plus a slope per
year relative to the level's norm age, clamped, scaled by min(1, score gap / 15)
and faded by (1 - stat_confidence) since observed MLB-level performance replaces
the development question.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT, OUTCOME_PRIOR
from statsplusplus.evaluation.facet_runs import composite_to_runs, runs_to_war, saturate_war
from statsplusplus.evaluation.development import closure_at, development_closure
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
    closure_table: Optional[Mapping[int, float]] = None,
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
        closure_table: The league's effective closure by 27 per start age, stall and potential
            cuts included (``development.closure_by_age`` of the league rates); None uses the
            common prior's hitter table.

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
    table = dict(closure_table) if closure_table else development_closure(None, "hitter")
    pb = bust_probability(gap, age, level, stat_confidence, p)
    # The measured closure already contains the stall, so the Beta (the non-stall branch) carries
    # closure / (1 - p_bust): the distribution's expected share equals the measured one.
    mean = closure_at(table, age) / max(1e-9, 1.0 - pb)
    mean = max(float(p["closure_floor"]), min(float(p["closure_cap"]), mean))
    return OutcomeDist(w0, w1, pb, mean, float(p["kappa"]), *ladder)
