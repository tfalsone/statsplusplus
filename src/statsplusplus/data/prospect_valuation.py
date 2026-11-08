"""Hitter-prospect surplus as an expectation over the shared outcome distribution.

One entry point used by the batch pipeline (``fv_calc``) and by every on-the-fly
caller (player page surplus breakdown, ``scripts/trade_calculator.py``), so the
displayed and stored surplus come from the same function and the same inputs.

The distribution is the one the FV grade reads (``evaluation.outcome_dist``):
floor = pure tool grade, ceiling = the evaluated ceiling, the league's
``OUTCOME_PRIOR`` and gap-closure table. Each point is priced by
``compute_player_value`` with the prospect development / certainty / option
multipliers neutralized (``compute_prospect_expected_value``).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Optional

from statsplusplus.evaluation.constants import ModelWeights, load_model_weights
from statsplusplus.evaluation.facet_runs import dev_pace_from_z
from statsplusplus.evaluation.outcome_dist import outcome_distribution
from statsplusplus.evaluation.player_value import (
    compute_prospect_expected_value,
    stat_confidence,
)
from statsplusplus.evaluation.surplus import fv_from_peak_war, peak_war_from_fv
from statsplusplus.models.outcome import OutcomeContext, OutcomeDist

# player_evaluation.level label -> outcome-prior level key (fv_calc grades
# rookie-eligible MLB players at the AAA norm).
_LEVEL_KEY = {
    "mlb": "aaa", "aaa": "aaa", "aa": "aa", "a": "a", "a-short": "a-short",
    "rookie": "usl", "international": "intl", "draft": "draft", "college": "draft", "hs": "draft",
}
_DEV_CONF_W = {"High": 1.0, "Medium": 0.6, "Low": 0.3}


def outcome_context(league_dir: Path, weights: Optional[ModelWeights] = None) -> Optional[OutcomeContext]:
    """League inputs of the hitter outcome distribution, or None without run-space calibration."""
    try:
        rs = json.loads((Path(league_dir) / "config" / "tool_weights.json").read_text()).get("run_space") or {}
    except (OSError, json.JSONDecodeError):
        return None
    mapping, anchor = rs.get("comp_mapping"), rs.get("anchor")
    if not mapping or not anchor:
        return None
    w = weights if weights is not None else load_model_weights(Path(league_dir))
    raw = w.get("gap_closure_hitter")
    closure = {int(k): float(v) for k, v in raw.items()} if isinstance(raw, dict) else None
    return OutcomeContext(prior=w.outcome_prior, comp_mapping=mapping, run_anchor=anchor,
                          gap_closure=closure, war_floor=anchor.get("sat_bot"))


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
) -> OutcomeDist:
    """The hitter outcome distribution with the same inputs the FV grade uses."""
    return outcome_distribution(
        float(tool_only), float(ceiling), float(age), level_key(level), bucket,
        stat_confidence(career_pa, career_ip), ctx.prior, ctx.comp_mapping,
        ctx.run_anchor, ctx.gap_closure)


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


def expected_prospect_value(dist: OutcomeDist, ctx: OutcomeContext, penalty: float = 0.0,
                            **kwargs: Any) -> dict[str, Any]:
    """``compute_prospect_expected_value`` with the league's WAR floor.

    ``penalty`` (documented FV penalty points) shifts every point down by its WAR
    equivalent so the surplus reflects the same penalty as the FV grade.
    """
    shift = penalty_war(dist, penalty, kwargs["bucket"], ctx.war_floor)
    return compute_prospect_expected_value(dist, war_floor=ctx.war_floor, war_shift=shift, **kwargs)


def ratings_penalty(acc: Any, contact_l: Any, contact_r: Any, scale: str) -> float:
    """Documented hitter FV penalty points from stored ratings (as ``calc_fv_from_dict``)."""
    from statsplusplus.config.ratings import norm_floor
    from statsplusplus.evaluation.fv import fv_penalty
    return fv_penalty(str(acc or "N"), False, norm_floor(contact_l or 0, scale), norm_floor(contact_r or 0, scale))


def _stored_hitter_inputs(
    conn: sqlite3.Connection,
    league_dir: Path,
    player_id: int,
    weights: Optional[ModelWeights],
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
    w = weights if weights is not None else load_model_weights(Path(league_dir))
    ctx = outcome_context(league_dir, w)
    if ctx is None:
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
    # pe.ceiling is the evaluated (PAC-adjusted) ceiling, floored at the composite;
    # fv_calc prices the FV's own distribution, whose ceiling skips that floor.
    # The two differ only when a stat-blended composite exceeds the PAC ceiling.
    dist = prospect_dist(ctx, r["tool_only_score"], pe["ceiling"],
                         pe["age"], pe["level"], pe["bucket"], pa, ip)
    return {"pe": pe, "r": r, "ctx": ctx, "w": w, "pa": pa, "ip": ip, "dist": dist}


def stored_hitter_dist(
    conn: sqlite3.Connection,
    league_dir: Path,
    player_id: int,
    weights: Optional[ModelWeights] = None,
) -> Optional[OutcomeDist]:
    """The stored hitter prospect's outcome distribution (what FV and surplus read), or None."""
    inp = _stored_hitter_inputs(conn, league_dir, player_id, weights)
    return inp["dist"] if inp else None


def stored_outcome_display(
    conn: sqlite3.Connection,
    league_dir: Path,
    player_id: int,
    weights: Optional[ModelWeights] = None,
) -> Optional[dict[str, Any]]:
    """Display payload (``hitter_outcome_probs``) for a stored hitter prospect, else None.

    None means the caller keeps its legacy path: pitchers, leagues or rows without
    the Phase 4 columns (not refreshed since the upgrade).
    """
    from statsplusplus.evaluation.outcomes import hitter_outcome_probs
    inp = _stored_hitter_inputs(conn, league_dir, player_id, weights)
    return hitter_outcome_probs(inp["dist"], inp["pe"]["bucket"]) if inp else None


def outcome_display_from_ratings(
    league_dir: Path,
    tool_only: Optional[float],
    ceiling: Optional[float],
    age: float,
    level: str,
    bucket: str,
    career_pa: int = 0,
    career_ip: float = 0.0,
) -> Optional[dict[str, Any]]:
    """Display payload for a hitter with no stored evaluation (on-the-fly callers), else None."""
    from statsplusplus.evaluation.outcomes import hitter_outcome_probs
    if bucket in ("SP", "RP") or tool_only is None or ceiling is None:
        return None
    ctx = outcome_context(league_dir)
    if ctx is None:
        return None
    dist = prospect_dist(ctx, tool_only, max(float(ceiling), float(tool_only)),
                         age, level, bucket, career_pa, career_ip)
    return hitter_outcome_probs(dist, bucket)


def stored_hitter_prospect_value(
    conn: sqlite3.Connection,
    league_dir: Path,
    player_id: int,
    weights: Optional[ModelWeights] = None,
    dpw: Optional[int] = None,
    min_sal: Optional[int] = None,
    perpetual_arb: bool = False,
    salaries: Optional[list[int]] = None,
) -> Optional[dict[str, Any]]:
    """Recompute a hitter prospect's expected-value surplus from the stored evaluation.

    Rebuilds the ``compute_player_value`` inputs exactly as ``fv_calc`` assembles them
    for a hitter prospect (latest ``player_evaluation`` row, ratings grades, career
    MLB PA/IP, ``dev_speed``). Returns None when the player has no stored hitter
    outcome distribution (pitchers, established players, no run-space calibration).
    """
    from statsplusplus.config.league_config import dollars_per_war, league_minimum

    inp = _stored_hitter_inputs(conn, league_dir, player_id, weights)
    if inp is None:
        return None
    pe, r, ctx, w, pa, ip, dist = (inp[k] for k in ("pe", "r", "ctx", "w", "pa", "ip", "dist"))
    ds = conn.execute("SELECT z, confidence FROM dev_speed WHERE player_id=? AND available=1",
                      (player_id,)).fetchone()
    from statsplusplus.config.league_config import LeagueConfig
    scale = LeagueConfig(base_dir=Path(league_dir)).ratings_scale
    return expected_prospect_value(
        dist, ctx, penalty=ratings_penalty(r["acc"], r["cntct_l"], r["cntct_r"], scale),
        bucket=pe["bucket"], age=pe["age"], level=pe["level"],
        composite=pe["composite"], ceiling=pe["ceiling"],
        career_pa=pa, career_ip=ip, stat_war=pe["stat_war"],
        years_control=pe["years_control"] or 6, salaries=salaries,
        dpw=dpw if dpw is not None else dollars_per_war(Path(league_dir)),
        min_sal=min_sal if min_sal is not None else league_minimum(Path(league_dir)),
        perpetual_arb=perpetual_arb, weights=w,
        facet_runs=facet_runs_from_grades(r["offensive_grade"], r["baserunning_value"], r["defensive_value"]),
        dev_pace=dev_pace_for(ds["z"], ds["confidence"]) if ds else 1.0,
    )
