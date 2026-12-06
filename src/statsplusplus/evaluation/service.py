"""Evaluation facade: the single entry point for web and CLI (Phase R, step R3).

``evaluate`` runs the model for a set of players and returns typed
``PlayerEvaluation`` objects (FV grade, outcome odds, surplus, per-year value path).
Inputs are loaded internally through ``data.player_inputs``; nothing else builds
them. The batch (``fv_calc``) calls it for every player and stores the result;
what-if callers pass ``Overrides`` and the result is not stored.

This module is the I/O edge of the otherwise pure ``evaluation`` package: it takes
a database connection and delegates to ``data.evaluation_run``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Optional, cast

from statsplusplus.models.evaluation import EvaluationContext
from statsplusplus.models.player_evaluation import Overrides, PlayerEvaluation, YearValue

__all__ = ["evaluate", "build_env", "Overrides", "PlayerEvaluation", "YearValue"]


def build_env(conn: Any, ctx: EvaluationContext) -> Any:
    """League-wide inputs shared by every ``evaluate`` call; pass it back via ``env=`` when looping."""
    from statsplusplus.data.evaluation_run import build_env as _build_env
    return _build_env(conn, ctx)


def evaluate(
    conn: Any,
    player_ids: Optional[Iterable[int]],
    ctx: EvaluationContext,
    overrides: Optional[Overrides] = None,
    *,
    env: Any = None,
) -> dict[int, PlayerEvaluation]:
    """Evaluate players, keyed by player id.

    Args:
        conn: League database connection.
        player_ids: Players to evaluate; None evaluates every rated player in the
            league's organizations (the batch).
        ctx: League evaluation context (``load_evaluation_context``).
        overrides: What-if inputs for the value pass; None reproduces the stored evaluation.
        env: Optional ``build_env`` result, to avoid reloading league-wide inputs per call.

    Players the model cannot value (foreign leagues, no ratings) are absent from the result.
    """
    from statsplusplus.data.evaluation_run import evaluate_players
    return evaluate_players(conn, ctx, player_ids, overrides, env)


# ---------------------------------------------------------------------------
# Batch (the only writer of the stored evaluation)
# ---------------------------------------------------------------------------

def run_batch(league_dir: Path) -> None:
    """Re-evaluate every player of a league and store the result (``fv_calc.run``)."""
    from statsplusplus.data.fv_calc import run
    run(league_dir)


# ---------------------------------------------------------------------------
# Contract projection: service time, team control, arbitration salaries
# ---------------------------------------------------------------------------

def service_time(conn: Any, player_id: int) -> Any:
    """The player's MLB service time (``arb.ServiceTime``)."""
    from statsplusplus.evaluation.arb import service_time as _st
    return _st(conn, player_id)


def team_control(conn: Any, ctx: EvaluationContext, player_id: int, age: int, salary: int,
                 bucket: Optional[str] = None) -> tuple[Optional[int], Optional[list[None]], int]:
    """(remaining control years, salary schedule, pre-arb years left) for a one-year contract."""
    from statsplusplus.evaluation.arb import estimate_control
    return estimate_control(conn, player_id, age, salary, min_sal=ctx.league_minimum,
                            perpetual_arb=ctx.perpetual_arb, bucket=bucket)


def arb_salary(ctx: EvaluationContext, composite: Any, bucket: str, arb_year: int, prior_salary: int) -> int:
    """Projected arbitration salary (standard arbitration)."""
    from statsplusplus.evaluation.arb import arb_salary as _arb
    return _arb(composite, bucket, arb_year, prior_salary, ctx.league_minimum)


def arb_salary_perpetual(ctx: EvaluationContext, age: int, war: float, career_war: float = 0.0,
                         model: Optional[dict[str, Any]] = None) -> int:
    """Projected salary under perpetual arbitration."""
    from statsplusplus.evaluation.arb import arb_salary_perpetual as _perp
    return _perp(age, war, ctx.dollars_per_war, ctx.league_minimum, career_war=career_war, model=model)


def payroll_adjusted_performance(ctx: EvaluationContext, war: Optional[float], salary: float,
                                 team_games: Optional[int]) -> Optional[float]:
    """Payroll-adjusted performance score (1-10, 5 = break-even) at the league's $/WAR."""
    from statsplusplus.evaluation.surplus import calc_pap
    return calc_pap(war, salary, team_games, ctx.dollars_per_war)


# ---------------------------------------------------------------------------
# Outcome odds and point prices (display)
# ---------------------------------------------------------------------------

def outcome_display(conn: Any, ctx: EvaluationContext, player_id: int, *, fv: Any, age: Any, level: Any,
                    bucket: Any, ovr: Any = None, pot: Any = None, def_rating: Any = None,
                    offensive_grade: Any = None, offensive_ceiling: Any = None, defensive_value: Any = None,
                    durability_score: Any = None) -> Optional[dict[str, Any]]:
    """Outcome odds for display from the stored evaluation (``stored_outcome_display``): the hitter distribution
    rebuilt from its stored inputs, the pitcher distribution read from ``player_outcome_points``; None (no panel)
    otherwise. The legacy career-outcome engine is retired (pitcher evaluation step 8): a league evaluated before the
    upgrade shows no outcome panel until its next refresh. The remaining arguments are accepted for the callers'
    signature and ignored."""
    from statsplusplus.data.prospect_valuation import stored_outcome_display
    return stored_outcome_display(conn, ctx, player_id)


def price_fv_point(ctx: EvaluationContext, fv: float, *, bucket: str, age: Any, level: str, composite: Any,
                   ceiling: Any) -> dict[str, Any]:
    """Value of one outcome point (an FV), prospect development / certainty / option multipliers off.

    The "If it works" value of the draft board; the same engine as the batch (``compute_player_value``).
    """
    from statsplusplus.evaluation.player_value import compute_player_value
    return compute_player_value(
        fv_continuous=float(fv), bucket=bucket, age=age, level=level, composite=composite, ceiling=ceiling,
        dpw=ctx.dollars_per_war, min_sal=ctx.league_minimum, weights=ctx.weights, neutralize_prospect_risk=True,
        development_rates=development_ages(ctx, "pitcher" if bucket in ("SP", "RP") else "hitter"))


def aging_multiplier(ctx: EvaluationContext, age: float, bucket: str) -> float:
    """Whole-player aging multiplier on peak WAR at ``age``."""
    from statsplusplus.evaluation.war import aging_mult
    return aging_mult(age, bucket, ctx.weights)


# ---------------------------------------------------------------------------
# Roster what-ifs (spring): slot facet runs and team projection
# ---------------------------------------------------------------------------

def slot_facet_runs(ctx: EvaluationContext, raw: Any, eligible: list[str], slot_def_bucket: Any, *,
                    age: Optional[float], readiness: float, pa: float, lg_woba: Any = None) -> Optional[dict[str, Any]]:
    """Current-age facet runs per eligible slot (``evaluation.slot_facets``); None without run-space calibration."""
    from statsplusplus.evaluation.slot_facets import slot_facet_runs as _sfr
    rs = ctx.run_space or {}
    rs = dict(rs) if rs.get("woba_scale") and rs.get("anchor") else {}
    return _sfr(raw, eligible, slot_def_bucket, rs or None, lg_woba, ctx.weights, age, readiness, pa)


def projection_calibration(conn: Any, pyth_exp: float = 1.83) -> Any:
    """Per-league team-projection constants from team-season history (``ProjectionCalibration``)."""
    from statsplusplus.data.calibrate import derive_projection_calibration
    return derive_projection_calibration(conn, pyth_exp)


def project_team(contribs: Any, calib: Any) -> Any:
    """Team record / run differential from player contributions (``team_projection.project_team``)."""
    from statsplusplus.evaluation.team_projection import project_team as _pt
    return _pt(contribs, calib)


def player_contribution(*args: Any, **kwargs: Any) -> Any:
    """A ``team_projection.PlayerContribution`` (the input row of ``project_team``)."""
    from statsplusplus.evaluation.team_projection import PlayerContribution
    return PlayerContribution(*args, **kwargs)


# ---------------------------------------------------------------------------
# Ratings analysis (player page panels)
# ---------------------------------------------------------------------------

def player_inputs(conn: Any, role_map: Any, player_ids: Any = None, **kwargs: Any) -> Any:
    """Typed evaluation inputs (``data.player_inputs.load_player_inputs``): bucket, level key, scores."""
    from statsplusplus.data.player_inputs import load_player_inputs
    return load_player_inputs(conn, role_map, player_ids, **kwargs)


def development_rates(ctx: EvaluationContext, kind: str) -> Any:
    """The league's development rates (``LeagueRates``): the common prior blended with its own seasons.

    ``kind`` is ``hitter`` or ``pitcher``. Computed from ``ctx.development_rates`` and the current prior,
    so a prior update applies at once. A league with no learned seasons runs on the prior alone.
    """
    from statsplusplus.evaluation.constants import (
        DEVELOPMENT_BLEND_S0, DEVELOPMENT_BREAK_SDS, DEVELOPMENT_MIN_PLAYERS, DEVELOPMENT_PRIOR,
    )
    from statsplusplus.evaluation.development import league_rates
    return league_rates(ctx.development_rates, kind, DEVELOPMENT_PRIOR, s0=DEVELOPMENT_BLEND_S0,
                        min_players=DEVELOPMENT_MIN_PLAYERS, break_sds=DEVELOPMENT_BREAK_SDS)


def pitcher_tool_rates(ctx: EvaluationContext) -> Any:
    """The pitcher rates a league runs on by tool (stuff, movement, control) plus the blended joint samples
    (``PitcherToolRates``): the common prior by tool blended with the league's own seasons, as ``development_rates``.

    The movement tool is the league's ``pitcher_run_space.movement_tool`` (``hra`` where the league has the HRA rating,
    else the movement rating); without a calibrated spine it is ``hra`` when the stored rates carry learned HRA seasons,
    else ``movement``. The prior supplies the matching definition, so a league without HRA never runs on HRA rates.
    """
    from statsplusplus.evaluation.constants import (
        DEVELOPMENT_BLEND_S0, DEVELOPMENT_BREAK_SDS, DEVELOPMENT_MIN_PLAYERS, PITCHER_JOINT_BANDS, PITCHER_JOINT_MIN_OBS,
        PITCHER_JOINT_N,
    )
    from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR
    from statsplusplus.evaluation.development_tools import pitcher_tool_rates as _rates
    p = _pitcher_reader_params()
    return _rates(ctx.development_rates, PITCHER_TOOL_PRIOR, _pitcher_movement_tool(ctx), bands=PITCHER_JOINT_BANDS,
                  s0=p["s0"], min_players=p["min_players"], break_sds=p["break_sds"], joint_n=p["joint_n"],
                  joint_min_obs=p["joint_min_obs"])


def pitcher_tool_ages(ctx: EvaluationContext) -> dict[str, Any]:
    """The league's blended per-age rates of each pitcher tool (``{"stuff" | "movement" | "control": {age: BlendedAge}}``,
    movement = the league's movement tool); cheap, no joint rows. Established pitchers' development reads it (step 7)."""
    from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR
    from statsplusplus.evaluation.development_tools import pitcher_tool_ages as _ages
    p = _pitcher_reader_params()
    tools = _ages(ctx.development_rates, PITCHER_TOOL_PRIOR, _pitcher_movement_tool(ctx), s0=p["s0"],
                  min_players=p["min_players"], break_sds=p["break_sds"])
    return {slot: r.ages for slot, r in tools.items()}


def _pitcher_movement_tool(ctx: EvaluationContext) -> str:
    space = (ctx.tool_weights or {}).get("pitcher_run_space") or {}
    tool = space.get("movement_tool")
    if tool not in ("hra", "movement"):
        hra = (((ctx.development_rates or {}).get("pitchers") or {}).get("tools") or {}).get("hra") or {}
        tool = "hra" if hra.get("status") == "learned" else "movement"
    return str(tool)


def _pitcher_reader_params() -> dict[str, Any]:
    from statsplusplus.evaluation.constants import (
        DEVELOPMENT_BLEND_S0, DEVELOPMENT_BREAK_SDS, DEVELOPMENT_MIN_PLAYERS, PITCHER_JOINT_BANDS, PITCHER_JOINT_MIN_OBS,
        PITCHER_JOINT_N,
    )
    return {"s0": DEVELOPMENT_BLEND_S0, "min_players": DEVELOPMENT_MIN_PLAYERS, "break_sds": DEVELOPMENT_BREAK_SDS,
            "joint_n": PITCHER_JOINT_N, "joint_min_obs": PITCHER_JOINT_MIN_OBS, "bands": PITCHER_JOINT_BANDS}


def pitcher_rows_fingerprint(ctx: EvaluationContext) -> str:
    """Fingerprint of the league's mapped pitcher rows (``development_tools.rows_fingerprint``)."""
    from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR
    from statsplusplus.evaluation.development_tools import rows_fingerprint
    return rows_fingerprint((ctx.development_rates or {}).get("pitchers"), PITCHER_TOOL_PRIOR, _pitcher_movement_tool(ctx),
                            _pitcher_reader_params())


def pitcher_rows_cache(ctx: EvaluationContext) -> dict[str, Any]:
    """The JSON-ready cached copy of the league's mapped pitcher rows (written into ``development_rates.json`` by the
    validation step, so ``fv_calc`` does not rebuild them)."""
    from statsplusplus.evaluation.development_tools import rows_cache
    return rows_cache(pitcher_tool_rates(ctx), pitcher_rows_fingerprint(ctx))


def pitcher_run_space(ctx: EvaluationContext) -> Any:
    """The league's calibrated pitcher run spine (``PitcherRunSpace``), or None before its first calibration."""
    from statsplusplus.evaluation.pitcher_runs import space_from_json
    return space_from_json((ctx.tool_weights or {}).get("pitcher_run_space"))


def pitcher_path_tables(ctx: EvaluationContext) -> Any:
    """The development path table of every start age (``{age: PathTable}``) for the league's pitchers (build once per league).

    Reads the cached mapped rows of ``development_rates.json`` when their fingerprint matches the league's current
    inputs (the rows change only when the rates file, the prior or the movement tool change); otherwise maps them now.
    """
    from statsplusplus.evaluation.pitcher_dist import path_tables
    return path_tables(pitcher_drawn_rates(ctx))


def pitcher_drawn_rates(ctx: EvaluationContext) -> Any:
    """The rows the league's pitcher paths draw (``PitcherToolRates``): the cached copy when its fingerprint matches."""
    from statsplusplus.evaluation.development_tools import rates_from_cache
    cache = (ctx.development_rates or {}).get("pitcher_rows")
    if isinstance(cache, dict) and cache.get("fingerprint") == pitcher_rows_fingerprint(ctx):
        return rates_from_cache(cache)
    return pitcher_tool_rates(ctx)


def pitcher_perf_beta(ctx: EvaluationContext) -> Any:
    """The league's performance-modifier coefficients (``pitcher_perf.PerfBeta``): its measured seasons
    (``development_rates.json``, rates version 9) blended with the pooled prior; the prior alone without them.
    Report only while the modifier is held (pitcher evaluation step 6 review): no evaluation reads it."""
    from statsplusplus.evaluation.constants import DEVELOPMENT_BLEND_S0
    from statsplusplus.evaluation.pitcher_perf import blend_beta
    node = (ctx.development_rates or {}).get("pitchers") or {}
    return blend_beta(list(node.get("performance") or []), DEVELOPMENT_BLEND_S0)


def pitcher_outcome(ctx: EvaluationContext, tables: Any, *, age: int, sp: bool, stamina: Optional[float], cur: Any, pot: Any,
                    pbabip: Optional[float], bottom: str = "shrunk") -> Any:
    """Peak-WAR distribution of a pitcher prospect (``EmpiricalOutcomeDist``) on the league's spine and path tables.

    ``bottom`` picks the bottom saturation anchor: the shrunk one (default) or the league's own (``"league"``).
    """
    from statsplusplus.evaluation.pitcher_dist import pitcher_outcome as _outcome, table_for
    space = pitcher_run_space(ctx)
    if space is None:
        raise ValueError("the league has no calibrated pitcher_run_space")
    return _outcome(space, table_for(tables, age), sp=sp, stamina=stamina, cur=cur, pot=pot, pbabip=pbabip, bottom=bottom)


def pitcher_outcome_probs(dist: Any, bucket: str) -> dict[str, Any]:
    """Outcome odds of a pitcher prospect (``pitcher_outcome``'s distribution): the hitters' payload and definitions."""
    from statsplusplus.evaluation.outcomes import pitcher_outcome_probs as _probs
    return _probs(dist, bucket)


def hitter_outcome_probs(dist: Any, bucket: str) -> dict[str, Any]:
    """Outcome odds of a hitter prospect from the shared outcome distribution."""
    from statsplusplus.evaluation.outcomes import hitter_outcome_probs as _probs
    return _probs(dist, bucket)


def development_ages(ctx: EvaluationContext, kind: str) -> Any:
    """The league's blended per-age growth / revision (``{age: BlendedAge}``) for ``hitter`` / ``pitcher``:
    the one development source for FV, player projection and the depth chart."""
    from statsplusplus.evaluation.development import development_ages as _da
    return _da(ctx.development_rates, kind)


def divergence(score: int, reference: Optional[int], components: Optional[dict[str, Any]] = None) -> Optional[dict[str, Any]]:
    """Divergence between the model's score and the game's rating (``detect_divergence``)."""
    from statsplusplus.data.evaluation_engine import detect_divergence
    out: Optional[dict[str, Any]] = detect_divergence(score, reference, components=components)
    return out


def tool_profile(tools: dict[str, Any], composite: int, is_pitcher: bool,
                 arsenal: Optional[dict[str, Any]] = None) -> tuple[str, list[str], list[str]]:
    """(archetype, carrying tools, red-flag tools) of a tool profile."""
    from statsplusplus.data.evaluation_engine import (
        classify_archetype, identify_carrying_tools, identify_red_flag_tools,
    )
    if is_pitcher:
        archetype = classify_archetype(tools, composite, is_pitcher=True, arsenal=arsenal)
    else:
        archetype = classify_archetype(tools, composite, is_pitcher=False)
    return archetype, identify_carrying_tools(tools, composite), identify_red_flag_tools(tools, composite)


def combined_value(primary: int, secondary: int) -> int:
    """Two-way player combined value."""
    from statsplusplus.evaluation.composite import compute_combined_value
    return compute_combined_value(primary, secondary)


def snapshot_deltas(current: dict[str, Any], previous: dict[str, Any]) -> dict[str, Any]:
    """Tool-level deltas and flags between two rating snapshots."""
    from statsplusplus.data.evaluation_engine import compute_snapshot_deltas
    out: dict[str, Any] = compute_snapshot_deltas(current, previous)
    return out


def milb_performance(conn: Any, ctx: EvaluationContext, player_id: int, *, is_pitcher: bool, age: Optional[int],
                     tool_only: float, raw_ceiling: float) -> Optional[dict[str, Any]]:
    """Scout-vs-performance context from the player's MiLB seasons (player page panel), or None.

    Level-discounted MiLB production on the 20-80 scale against the tool grade, the
    performance-adjusted ceiling and stat risk modifier it implies, and promotion readiness.
    """
    from statsplusplus.data.evaluation_engine import _load_milb_averages, _load_milb_stat_seasons
    from statsplusplus.evaluation.fv import compute_performance_adjusted_ceiling, compute_stat_risk_modifier
    ma = _load_milb_averages(Path(ctx.league_dir))
    if not ma:
        return None
    seasons = _load_milb_stat_seasons(conn, player_id, is_pitcher, ma)
    if not seasons:
        return None
    w = ctx.weights
    disc_map = cast(dict[str, Any], w.get("MILB_LEVEL_DISCOUNTS", {}))
    norm_ages = cast(dict[str, Any], w.get("MILB_NORM_AGES", {}))
    disc_key = "pitcher" if is_pitcher else "hitter"
    ws = 0.0
    tw = 0.0
    best_level: Optional[int] = None
    best_ops = None
    for ms in seasons[:3]:
        lv = str(ms.get("level", 0))
        d = float(disc_map.get(disc_key, {}).get(lv, 0.0))
        if d <= 0:
            continue
        pa = ms.get("pa", 0) if not is_pitcher else ms.get("ip", 0) * 4.3
        wt = pa * d
        ws += ms["stat_2080"] * wt
        tw += wt
        if best_level is None:
            best_level = int(lv)
            best_ops = ms.get("ops_plus", ms.get("era_minus_inv"))
    if tw <= 0:
        return None
    stat_2080 = ws / tw
    eff_pa = tw
    p_age = age or 22
    norm_age = int(norm_ages.get(str(best_level), 23))
    pac = compute_performance_adjusted_ceiling(raw_ceiling, stat_2080, p_age, norm_age, eff_pa, tool_only)
    risk_mod = compute_stat_risk_modifier(stat_2080, p_age, norm_age, eff_pa, tool_only)
    promo_ready = (
        p_age <= norm_age
        and stat_2080 >= 55     # above-average production at level
        and eff_pa >= 50
        and (tool_only or 0) >= 45  # tools support next level
    )
    level_names = {2: "AAA", 3: "AA", 4: "A", 6: "Rookie"}
    fip_resid = None
    if is_pitcher:
        # PAC and the stat risk modifier do not apply to pitchers (pitcher evaluation step 6): no ceiling adjustment is
        # shown. The panel shows his prior-season FIP against what his ratings predict instead (the performance
        # modifier's residual, which is measured but held: it moves nothing).
        pac, risk_mod = int(raw_ceiling), 0.0
        po = pitcher_performance(conn, ctx, player_id)
        fip_resid = round(po.resid, 2) if po is not None else None
    return {
        "stat_2080": round(stat_2080, 1),
        "tool_only": tool_only,
        "delta": round(stat_2080 - tool_only, 1),
        "pac": pac,
        "raw_ceiling": raw_ceiling,
        "pac_delta": pac - raw_ceiling,
        "risk_modifier": round(risk_mod, 3),
        "fip_resid": fip_resid,
        "effective_pa": round(eff_pa),
        "level": best_level,
        "level_name": level_names.get(best_level, f"Lv{best_level}") if best_level is not None else f"Lv{best_level}",
        "age_vs_level": norm_age - p_age,  # positive = young for level
        "promo_ready": promo_ready,
        "ops_plus": round(best_ops) if best_ops else None,
    }


def pitcher_performance(conn: Any, ctx: EvaluationContext, player_id: int) -> Any:
    """A pitcher's prior-season ``PerfObs`` (FIP better than his level's environment, and the residual on what the spine
    predicts from his current ratings, fitted over the league's population), or None without a qualifying line."""
    import sqlite3
    from statsplusplus.config.league_config import LeagueConfig
    from statsplusplus.data.pitcher_perf_data import current_ratings, levels_of, perf_season, performance_population
    space = pitcher_run_space(ctx)
    if space is None:
        return None
    cfg = LeagueConfig(base_dir=Path(ctx.league_dir))
    prev = conn.row_factory
    conn.row_factory = None
    try:
        pop = performance_population(conn, perf_season(conn, int(cfg.year)), levels_of(cfg.settings), space,
                                     current_ratings(conn, space.movement_tool, ctx.ratings_scale))
    except sqlite3.Error:
        return None
    finally:
        conn.row_factory = prev
    return pop.get(int(player_id))


def war_from_score(score: Any, bucket: str, weights: Any = None) -> float:
    """Ratings-implied peak WAR for a 20-80 score (``war.peak_war_from_score``)."""
    from statsplusplus.evaluation.war import peak_war_from_score
    return peak_war_from_score(score, bucket, weights)
