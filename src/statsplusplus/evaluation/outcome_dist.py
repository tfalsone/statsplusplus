"""Shared peak-WAR outcome distribution of a hitter prospect. Pure: no I/O, no DB.

Hitter-prospect FV is the ladder grade of the distribution's floored mean (plus the documented accuracy / platoon
penalties); the If it works / Bust % / Star % columns, the surplus points and the odds display come from the same object.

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

from typing import Any, Mapping, Optional

from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT, OUTCOME_PRIOR
from statsplusplus.evaluation.facet_runs import composite_to_runs, runs_to_war, saturate_war
from statsplusplus.models.outcome import EmpiricalOutcomeDist


def score_to_war(
    score: float,
    bucket: str,
    comp_mapping: Mapping[str, Any],
    run_anchor: Mapping[str, float],
) -> float:
    """Composite-scale score -> peak WAR via the run-space spine (hitters)."""
    runs = composite_to_runs(float(score), dict(comp_mapping), bucket)
    return saturate_war(runs_to_war(runs, dict(run_anchor)), dict(run_anchor))


def hitter_path_outcome(
    floor_score: float,
    ceiling_score: float,
    bucket: str,
    table: Any,
    params: Optional[Mapping[str, Any]],
    comp_mapping: Mapping[str, Any],
    run_anchor: Mapping[str, float],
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
    if ceiling_score - floor_score <= float(p["gap_point_mass"]) or w1 <= w0:
        return EmpiricalOutcomeDist(w0, w0, (w0,), (1.0,), *ladder)
    values = sorted(w0 + pr[0] * (w1 - w0) for pr in table.progress)
    n = len(values)
    return EmpiricalOutcomeDist(w0, w1, tuple(values), tuple([1.0 / n] * n), *ladder)


def hitter_outcome(
    floor_score: float,
    ceiling_score: float,
    age: float,
    bucket: str,
    paths: Mapping[int, Any],
    params: Optional[Mapping[str, Any]],
    comp_mapping: Mapping[str, Any],
    run_anchor: Mapping[str, float],
) -> EmpiricalOutcomeDist:
    """The hitter outcome distribution every caller builds (FV grade, surplus, odds display, validation report): the
    league's path tables (``service.hitter_path_tables``) at the player's age and starting composite gap."""
    from statsplusplus.evaluation.pitcher_dist import table_for
    gap = max(0.0, float(ceiling_score) - float(floor_score))
    return hitter_path_outcome(float(floor_score), float(ceiling_score), bucket, table_for(paths, int(age), (gap,)),
                               params, comp_mapping, run_anchor)
