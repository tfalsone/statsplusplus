"""Hitter-prospect surplus as an expectation over the shared outcome distribution.

One entry point used by the batch pipeline (``fv_calc``) and by every on-the-fly
caller (player page surplus breakdown, ``scripts/trade_calculator.py``), so the
displayed and stored surplus come from the same function and the same inputs.

The distribution is the one the FV grade reads (``evaluation.outcome_dist``):
floor = pure tool grade, ceiling = the evaluated ceiling, the league's
development paths (``service.hitter_path_tables``). Each point is priced by
``compute_player_value`` with the prospect development / certainty / option
multipliers neutralized (``compute_prospect_expected_value``).
"""

from __future__ import annotations

import sqlite3
from typing import Any, Optional

from statsplusplus.evaluation.facet_runs import dev_pace_from_z
from statsplusplus.evaluation.outcome_dist import hitter_outcome
from statsplusplus.evaluation.player_value import compute_prospect_expected_value
from statsplusplus.evaluation.surplus import fv_from_peak_war, peak_war_from_fv
from statsplusplus.models.evaluation import EvaluationContext
from statsplusplus.models.outcome import EmpiricalOutcomeDist, OutcomeContext, OutcomeDist

# player_evaluation.level label -> outcome-prior level key (fv_calc grades
# rookie-eligible MLB players at the AAA norm).
_LEVEL_KEY = {
    "mlb": "aaa", "aaa": "aaa", "aa": "aa", "a": "a", "a-short": "a-short",
    "rookie": "usl", "international": "intl", "draft": "draft", "college": "draft", "hs": "draft",
}
_DEV_CONF_W = {"High": 1.0, "Medium": 0.6, "Low": 0.3}


def outcome_context(ctx: EvaluationContext) -> Optional[OutcomeContext]:
    """League inputs of the hitter outcome distribution, or None without run-space calibration."""
    rs = ctx.run_space or {}
    mapping, anchor = rs.get("comp_mapping"), rs.get("anchor")
    if not mapping or not anchor:
        return None
    from statsplusplus.evaluation.service import hitter_path_tables
    return OutcomeContext(prior=ctx.weights.outcome_prior, comp_mapping=mapping, run_anchor=anchor,
                          hitter_paths=hitter_path_tables(ctx), war_floor=anchor.get("sat_bot"))


def level_key(level: str) -> str:
    """Outcome-prior level key for a ``player_evaluation`` level label."""
    return _LEVEL_KEY.get(str(level).strip().lower(), str(level).strip().lower())


def prospect_dist(
    ctx: OutcomeContext,
    tool_only: float,
    ceiling: float,
    age: float,
    level: str,
    bucket: str,
    career_pa: int,
    career_ip: float,
) -> EmpiricalOutcomeDist:
    """The hitter outcome distribution with the same inputs the FV grade uses (``outcome_dist.hitter_outcome`` on the
    league's development paths). ``level`` and the career sample are accepted for the callers' signature: the paths carry
    the stall (a path that ends at or below the floor), so no separate bust mass is drawn."""
    from statsplusplus.evaluation.outcome_dist import residual_scale
    return hitter_outcome(float(tool_only), float(ceiling), float(age), bucket, ctx.hitter_paths, ctx.prior,
                          ctx.comp_mapping, ctx.run_anchor, residual_scale(career_pa, career_ip, bucket))


def facet_runs_from_grades(offensive_grade: Any, baserunning_value: Any,
                           defensive_value: Any) -> Optional[dict[str, float]]:
    """Approximate facet run shares for per-facet aging (hitters); None without a bat grade."""
    if offensive_grade is None:
        return None
    return {
        "bat_runs": (float(offensive_grade) - 50.0) * 1.5,
        "baserunning_runs": ((float(baserunning_value) - 50.0) * 0.3) if baserunning_value is not None else 0.0,
        "fielding_runs": ((float(defensive_value) - 50.0) * 0.6) if defensive_value is not None else 0.0,
    }


def dev_pace_for(z: Optional[float], confidence_label: Optional[str]) -> float:
    """Development-pace multiplier from a ``dev_speed`` row (1.0 when unavailable)."""
    if z is None:
        return 1.0
    return dev_pace_from_z(z, _DEV_CONF_W.get(confidence_label or "", 0.3))


def penalty_war(dist: OutcomeDist, penalty: float, bucket: str, war_floor: Optional[float]) -> float:
    """WAR equivalent of an FV penalty at the distribution mean.

    ``mean_war - peak_war_from_fv(fv_from_peak_war(mean_war) - penalty)``; 0 for no penalty.
    """
    if penalty <= 0:
        return 0.0
    base = fv_from_peak_war(dist.mean_war, bucket, None, war_floor=war_floor)
    return dist.mean_war - peak_war_from_fv(base - penalty, bucket, None, war_floor=war_floor)


def expected_prospect_value(dist: OutcomeDist, ctx: Optional[OutcomeContext], penalty: float = 0.0,
                            **kwargs: Any) -> dict[str, Any]:
    """``compute_prospect_expected_value`` with the league's WAR floor.

    ``penalty`` (documented FV penalty points) shifts every point down by its WAR
    equivalent so the surplus reflects the same penalty as the FV grade. ``ctx`` may be None for a pitcher (a league
    without the hitters' run-space calibration: no WAR floor).
    """
    if kwargs["bucket"] in ("SP", "RP"):
        # Pitchers (step 5): every point priced at its own WAR, on the one absolute ladder.
        from statsplusplus.evaluation.fv import ABSOLUTE_LADDER_BUCKET
        floor = ctx.war_floor if ctx is not None else None
        return compute_prospect_expected_value(
            dist, war_floor=floor, war_shift=pitcher_penalty_war(dist, penalty, floor),
            price_point_war=True, ladder_bucket=ABSOLUTE_LADDER_BUCKET, **kwargs)
    assert ctx is not None, "a hitter's outcome distribution needs the run-space calibration"
    shift = penalty_war(dist, penalty, kwargs["bucket"], ctx.war_floor)
    return compute_prospect_expected_value(dist, war_floor=ctx.war_floor, war_shift=shift, **kwargs)


def pitcher_penalty_war(dist: Any, penalty: float, war_floor: Optional[float]) -> float:
    """WAR equivalent of a pitcher's FV penalty at the distribution mean, on the absolute ladder.

    As ``penalty_war`` and never negative (a penalty never raises a point). The sub-40 ladder is monotone at any floor, so
    no clamp is needed (the pitcher FV-20 clamp is retired). Priced at the plain mean, so surplus does not move with the
    floored-mean FV definition.
    """
    if penalty <= 0:
        return 0.0
    from statsplusplus.evaluation.fv import ABSOLUTE_LADDER_BUCKET
    mean = float(dist.mean_war)
    base = fv_from_peak_war(mean, ABSOLUTE_LADDER_BUCKET, None, war_floor=war_floor)
    return max(0.0, mean - peak_war_from_fv(base - penalty, ABSOLUTE_LADDER_BUCKET, None, war_floor=war_floor))


def ratings_penalty(contact_l: Any, contact_r: Any, scale: str) -> float:
    """Documented hitter FV penalty points (the weak-platoon split) from stored ratings (as ``calc_fv_from_dict``)."""
    from statsplusplus.config.ratings import norm_floor
    from statsplusplus.evaluation.fv import fv_penalty
    return fv_penalty(False, norm_floor(contact_l or 0, scale), norm_floor(contact_r or 0, scale))


def _stored_hitter_inputs(
    conn: sqlite3.Connection,
    ctx: EvaluationContext,
    player_id: int,
) -> Optional[dict[str, Any]]:
    """Stored-evaluation inputs of a hitter prospect's outcome distribution.

    Returns the ``pe`` / ``r`` rows, league context, career PA/IP and the
    distribution, or None for pitchers, established players and leagues without
    run-space calibration. Shared by the surplus recompute and the display adapter.
    """
    try:
        pe = conn.execute(
            "SELECT * FROM player_evaluation WHERE player_id=? ORDER BY eval_date DESC LIMIT 1",
            (player_id,)).fetchone()
    except sqlite3.OperationalError:   # league DB without the evaluation table yet
        return None
    if (pe is None or "fv_if_works" not in pe.keys() or pe["fv_if_works"] is None
            or pe["bucket"] in ("SP", "RP")):
        return None
    w = ctx.weights
    octx = outcome_context(ctx)
    if octx is None:
        return None
    r = conn.execute(
        "SELECT tool_only_score, offensive_grade, baserunning_value, defensive_value, "
        "acc, cntct_l, cntct_r FROM latest_ratings WHERE player_id=?", (player_id,)).fetchone()
    if r is None or r["tool_only_score"] is None:
        return None
    pa = int(conn.execute(
        "SELECT COALESCE(SUM(ab + COALESCE(bb,0) + COALESCE(hbp,0) + COALESCE(sf,0)), 0) "
        "FROM mlb_batting_stats WHERE player_id=? AND split_id=1", (player_id,)).fetchone()[0] or 0)
    ip = float(conn.execute(
        "SELECT COALESCE(SUM(ip), 0) FROM mlb_pitching_stats WHERE player_id=? AND split_id=1",
        (player_id,)).fetchone()[0] or 0.0)
    # pe.ceiling is the evaluated ceiling, floored at the composite;
    # fv_calc prices the FV's own distribution, whose ceiling skips that floor.
    # The two differ only when a stat-blended composite exceeds the ceiling.
    dist = prospect_dist(octx, r["tool_only_score"], pe["ceiling"],
                         pe["age"], pe["level"], pe["bucket"], pa, ip)
    return {"pe": pe, "r": r, "ctx": octx, "w": w, "pa": pa, "ip": ip, "dist": dist}


def stored_outcome_display(
    conn: sqlite3.Connection,
    ctx: EvaluationContext,
    player_id: int,
) -> Optional[dict[str, Any]]:
    """Display payload (``hitter_outcome_probs`` / ``pitcher_outcome_probs``) for a stored prospect, else None.

    Hitters rebuild their distribution from the stored inputs (cheap). Pitchers read the stored distribution
    (``player_outcome_points``; pitcher evaluation step 8): never a live build, because the pitcher rates reader and path
    tables cost seconds per league. Bust and Star come from the stored percentages, so they match the stored grade exactly.
    None (no panel) for established players and for leagues or rows from before the upgrade.
    """
    from statsplusplus.evaluation.outcomes import hitter_outcome_probs
    from statsplusplus.evaluation.service import position_average_war
    pit = _stored_pitcher_display(conn, player_id, ctx)
    if pit is not None:
        return pit
    inp = _stored_hitter_inputs(conn, ctx, player_id)
    if not inp:
        return None
    bucket = inp["pe"]["bucket"]
    return hitter_outcome_probs(inp["dist"], bucket, position_average_war(ctx, bucket))


ODDS_REFRESH_NOTE = "Run a refresh to compute odds"


def odds_refresh_note(conn: sqlite3.Connection, player_id: int) -> Optional[str]:
    """``ODDS_REFRESH_NOTE`` for a graded pitcher prospect with no stored distribution (a league evaluated before pitcher
    evaluation step 8, when the odds came from the retired legacy engine), else None."""
    from statsplusplus.data.evaluation_store import get_outcome_points
    try:
        pe = conn.execute(
            "SELECT bucket, fv FROM player_evaluation WHERE player_id=? ORDER BY eval_date DESC LIMIT 1",
            (player_id,)).fetchone()
    except sqlite3.OperationalError:
        return None
    if pe is None or pe[0] not in ("SP", "RP") or pe[1] is None:
        return None
    return ODDS_REFRESH_NOTE if get_outcome_points(conn, player_id) is None else None


def _stored_pitcher_display(conn: sqlite3.Connection, player_id: int,
                            ctx: Optional[EvaluationContext] = None) -> Optional[dict[str, Any]]:
    from statsplusplus.data.evaluation_store import get_outcome_points
    from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT as L
    from statsplusplus.evaluation.outcomes import pitcher_outcome_probs
    from statsplusplus.models.outcome import EmpiricalOutcomeDist
    try:
        pe = conn.execute(
            "SELECT bucket, bust_pct, star_pct FROM player_evaluation WHERE player_id=? ORDER BY eval_date DESC LIMIT 1",
            (player_id,)).fetchone()
    except sqlite3.OperationalError:
        return None
    if pe is None or pe[0] not in ("SP", "RP") or pe[1] is None:
        return None
    pts = get_outcome_points(conn, player_id)
    if pts is None:
        return None
    floor, ceiling, q = pts
    vals = tuple(sorted(q))
    dist = EmpiricalOutcomeDist(floor, ceiling, vals, tuple([1.0 / len(vals)] * len(vals)), L[40], L[50], L[60])
    from statsplusplus.evaluation.service import position_average_war
    out = pitcher_outcome_probs(dist, pe[0], position_average_war(ctx, pe[0]) if ctx is not None else None)
    out["bust"] = round(float(pe[1]) / 100.0, 3)
    out["thresholds"]["Contributor"] = round(1.0 - float(pe[1]) / 100.0, 3)
    if pe[2] is not None:
        out["thresholds"]["Star"] = round(float(pe[2]) / 100.0, 3)
    return out
