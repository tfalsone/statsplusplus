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

from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, cast

from statsplusplus.models.evaluation import EvaluationContext
from statsplusplus.models.player_evaluation import Overrides, PlayerEvaluation, YearValue

__all__ = ["evaluate", "build_env", "Overrides", "PlayerEvaluation", "YearValue"]


def build_env(conn: Any, ctx: EvaluationContext) -> Any:
    """League-wide inputs shared by every ``evaluate`` call; pass it back via ``env=`` when looping."""
    from statsplusplus.data.evaluation_run import build_env as _build_env
    return _build_env(conn, ctx)


def evaluated_by_the_batch(row: Any, mlb_team_ids: Any) -> bool:
    """Whether the batch evaluates this player (``data.evaluation_run.in_league_organizations``; foreign and
    independent leagues, levels 7 and 8, are skipped too). ``row`` maps ``team_id``, ``parent_team_id``,
    ``organization_id`` and ``level``. The player page values an unstored player on the fly only when this holds."""
    from statsplusplus.data.evaluation_run import in_league_organizations
    return str(row["level"] or "") not in ("7", "8") and in_league_organizations(row, mlb_team_ids)


def evaluate(
    conn: Any,
    player_ids: Optional[Iterable[int]],
    ctx: EvaluationContext,
    overrides: Optional[Overrides] = None,
    *,
    env: Any = None,
    market: Optional[dict[str, Any]] = None,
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
    return evaluate_players(conn, ctx, player_ids, overrides, env, market)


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
    from statsplusplus.data.service_time import service_time as _st
    return _st(conn, player_id)


def team_control(conn: Any, ctx: EvaluationContext, player_id: int, age: int, salary: int,
                 bucket: Optional[str] = None) -> tuple[Optional[int], Optional[list[None]], int]:
    """(remaining control years, salary schedule, pre-arb years left) for a one-year contract."""
    from statsplusplus.data.service_time import estimate_control
    return estimate_control(conn, player_id, age, salary, min_sal=ctx.league_minimum,
                            perpetual_arb=ctx.perpetual_arb, bucket=bucket)


def projected_arb_salary(conn: Any, ctx: EvaluationContext, player_id: int, arb_year: int, prior_salary: int) -> int:
    """The one projection of a player's arbitration salary, for every page and tool that prices an arbitration year
    (arbitration board, payroll, roster availability).

    Standard arbitration: the league's fitted salary (``arb_fit`` table: ``ln(salary / minimum)`` on the stored peak
    WAR times the hitters' usage factor and the arbitration year, hitters and pitchers fitted separately), never below ``prior_salary``. A league
    without a stored fit (an evaluation from before the fit) keeps the composite curve (``arb.arb_salary``).
    Perpetual arbitration (``ctx.perpetual_arb``): the calibrated perpetual model on WAR, age and career WAR.
    A player without a stored evaluation keeps ``prior_salary``.
    """
    from statsplusplus.data import evaluation_store as store
    from statsplusplus.evaluation.arb import arb_salary as _arb, arb_salary_perpetual as _perp
    # The stored evaluation is read once per player per context too (STATUS 3zz; see career WAR below).
    ekey = f"evaluation:{player_id}"
    if ekey not in ctx.memo:
        ctx.memo[ekey] = store.get_evaluation(conn, player_id)
    ev = ctx.memo[ekey]
    if ev is None:
        return int(prior_salary)
    min_sal = ctx.league_minimum
    if ctx.perpetual_arb:
        from statsplusplus.data.arb_fit import career_war
        war = ev.stat_war if ev.stat_war is not None else ev.peak_war
        # Career WAR is read once per player per context (a team page projects each player's arbitration years from
        # the payroll and the org overview: hundreds of calls; finalization STATUS 3zz).
        key = f"career_war:{player_id}"
        cw = ctx.memo.get(key)
        if cw is None:
            cw = ctx.memo[key] = career_war(conn, player_id)
        return _perp(ev.age, war or 0, ctx.dollars_per_war, min_sal, career_war=cw,
                     model=cast("Optional[dict[str, Any]]", ctx.weights.get("ARB_SALARY_MODEL")))
    fit = store.get_arb_fit(conn, "pitcher" if ev.bucket in ("SP", "RP") else "hitter")
    if fit is None:
        return int(_arb(ev.composite or 50, ev.bucket, arb_year, prior_salary, min_sal))
    from statsplusplus.evaluation.player_value import usage_factor
    war = ev.peak_war * usage_factor(ctx.weights, ev.bucket)       # the fit is trained on record WAR, which includes lost time
    return int(max(fit.salary(war, arb_year, min_sal, ev.bucket), int(prior_salary), int(min_sal)))


def payroll_adjusted_performance(ctx: EvaluationContext, war: Optional[float], salary: float,
                                 team_games: Optional[int]) -> Optional[float]:
    """Payroll-adjusted performance score (1-10, 5 = break-even) at the league's $/WAR.

    ``calc_pap`` squashes surplus with a $25M scale, tuned for a millions league. In a thousands-denominated league
    (minimum below $100K, the ``money_unit`` test) surplus is orders of magnitude smaller and every score would sit
    near 5, so the scale shrinks in proportion to $/WAR there. A millions league keeps the default (unchanged).
    """
    from statsplusplus.evaluation.surplus import PAP_BASELINE_DPW, PAP_DEFAULT_SCALE, calc_pap
    from statsplusplus.utils.formatting import MONEY_UNIT_K, money_unit
    dpw = ctx.dollars_per_war
    if money_unit(ctx.league_minimum) == MONEY_UNIT_K and dpw and dpw > 0:
        return calc_pap(war, salary, team_games, dpw, pap_scale=PAP_DEFAULT_SCALE * (dpw / PAP_BASELINE_DPW))
    return calc_pap(war, salary, team_games, dpw)


# ---------------------------------------------------------------------------
# Outcome odds and point prices (display)
# ---------------------------------------------------------------------------

def outcome_display(conn: Any, ctx: EvaluationContext, player_id: int, *, fv: Any, age: Any, level: Any,
                    bucket: Any, ovr: Any = None, pot: Any = None, def_rating: Any = None,
                    offensive_grade: Any = None, offensive_ceiling: Any = None, defensive_value: Any = None,
                    durability_score: Any = None, view: Any = None,
                    view_loaded: bool = False) -> Optional[dict[str, Any]]:
    """Outcome odds for display from the stored evaluation (``stored_outcome_display``): the Career Outcome panel
    payload stored with the player's outcome view (``player_outcome_view``, finalization §5m; no distribution is
    rebuilt at page time), plus the position-average marker; None (no panel) otherwise. A league evaluated before the
    view existed shows the refresh note until its next refresh. The remaining arguments are accepted for the callers'
    signature and ignored."""
    from statsplusplus.data.prospect_valuation import stored_outcome_display
    return stored_outcome_display(conn, ctx, player_id, view=view, view_loaded=view_loaded)


def odds_refresh_note(conn: Any, player_id: int, *, view: Any = None,
                      view_loaded: bool = False) -> Optional[str]:
    """"Run a refresh to compute odds" where a prospect graded from a distribution has no stored outcome view, else
    None (``prospect_valuation.odds_refresh_note``)."""
    from statsplusplus.data.prospect_valuation import odds_refresh_note as _note
    return _note(conn, player_id, view=view, view_loaded=view_loaded)


def outcome_chart(view: Any, fv_continuous: float) -> dict[str, Any]:
    """The player page's FV outcome chart from a stored view (``outcome_view.chart``)."""
    from statsplusplus.evaluation.outcome_view import chart
    return chart(view, fv_continuous)


def current_grade_chart(peak_war: float) -> dict[str, Any]:
    """An established player's one-bar "current grade" chart (``outcome_view.current_grade_chart``)."""
    from statsplusplus.evaluation.outcome_view import current_grade_chart as _chart
    return _chart(peak_war)


def outcome_chip(view: Any, fv_continuous: float, fv_grade: int) -> dict[str, Any]:
    """The list chip (chip C) from a stored view (``outcome_view.chip``)."""
    from statsplusplus.evaluation.outcome_view import chip
    return chip(view, fv_continuous, fv_grade)


def grade5(value: float) -> int:
    """A continuous grade on the 5-point scale, rounded as FV is (``outcome_view.grade5``)."""
    from statsplusplus.evaluation.outcome_view import grade5 as _g
    return _g(value)


def model_epoch() -> int:
    """The code's model epoch (``constants.MODEL_EPOCH``): the stamp a history entry written now carries."""
    from statsplusplus.evaluation.constants import MODEL_EPOCH
    return MODEL_EPOCH


def history_entry_epoch(entry: Mapping[str, Any]) -> int:
    """Model epoch of a stored history entry or note (0 when unstamped; ``evaluation.history``)."""
    from statsplusplus.evaluation.history import entry_epoch
    return entry_epoch(entry)


def history_same_epoch(entries: Iterable[Mapping[str, Any]], epoch: int) -> list[Mapping[str, Any]]:
    """The history entries written under ``epoch`` (the only ones a delta may compare)."""
    from statsplusplus.evaluation.history import same_epoch
    return same_epoch(list(entries), epoch)


def model_change_note(prior_epoch: int, epoch: int) -> str:
    """"model change (epoch a -> b)": printed instead of a move across an epoch boundary."""
    from statsplusplus.evaluation.history import model_change_note as _note
    return _note(prior_epoch, epoch)


def price_fv_point(ctx: EvaluationContext, fv: float, *, bucket: str, age: Any, level: str, composite: Any,
                   ceiling: Any, conn: Any = None) -> dict[str, Any]:
    """Value of one outcome point (an FV), prospect development / certainty / option multipliers off.

    The Upper-tail value of the draft board (the price of the stored fv_if_works grade); the same engine as the batch
    (``compute_player_value``), with the batch's league inputs: the perpetual-arbitration model, the stored arbitration
    fit (read from ``conn``; without one the composite curve) and the hitters' anchor chain.
    """
    from statsplusplus.evaluation.player_value import compute_player_value
    rs = ctx.run_space or {}
    floor_war = None
    if bucket not in ("SP", "RP") and rs.get("comp_mapping") and rs.get("anchor") and composite is not None:
        from statsplusplus.evaluation.outcome_dist import score_to_war
        floor_war = score_to_war(float(composite), bucket, rs["comp_mapping"], rs["anchor"])
    is_pitcher = bucket in ("SP", "RP")
    arb_fit = None
    if conn is not None and not ctx.perpetual_arb:
        from statsplusplus.data import evaluation_store as store
        arb_fit = store.get_arb_fit(conn, "pitcher" if is_pitcher else "hitter")
    score_war = None
    if not is_pitcher:
        from statsplusplus.data.evaluation_run import chain_score_war
        score_war = chain_score_war(ctx, bucket)
    return compute_player_value(
        fv_continuous=float(fv), bucket=bucket, age=age, level=level, composite=composite, ceiling=ceiling,
        dpw=ctx.dollars_per_war, min_sal=ctx.league_minimum, weights=ctx.weights, neutralize_prospect_risk=True,
        perpetual_arb=ctx.perpetual_arb, perp_model=(cast("Optional[dict[str, Any]]", ctx.weights.get("ARB_SALARY_MODEL"))
                    if ctx.perpetual_arb else None),
        arb_fit=arb_fit, score_war=score_war,
        development_rates=development_ages(ctx, "pitcher" if is_pitcher else "hitter"),
        war_floor=(rs.get("anchor") or {}).get("sat_bot"), floor_war=floor_war)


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


def hitter_row_rates(ctx: EvaluationContext, leave_out: Optional[str] = None, own: bool = True) -> Any:
    """The hitters' per-year rows a league runs on (``PitcherToolRates`` of the one rating ``bat``): the hitter row prior
    blended with the league's own measured rows, on the pitchers' reader (``development_tools.rating_rates``). ``own=False``
    reads the prior alone (``leave_out`` names a source league to drop; the held-out coverage test)."""
    return _hitter_row_rates_from(ctx.development_rates, leave_out=leave_out, own=own)


def _hitter_row_rates_from(raw: Optional[Mapping[str, Any]], *, leave_out: Optional[str] = None, own: bool = True) -> Any:
    from statsplusplus.evaluation.constants import HITTER_ROW_TOOL
    from statsplusplus.evaluation.development_prior_hitters import HITTER_ROW_PRIOR
    from statsplusplus.evaluation.development_tools import rating_rates
    p = _pitcher_reader_params()
    node = ((raw or {}).get("hitters") or {}) if own else {}
    return rating_rates(node, HITTER_ROW_PRIOR, ((HITTER_ROW_TOOL, HITTER_ROW_TOOL),), HITTER_ROW_TOOL, "hitter",
                        bands=p["bands"], s0=p["s0"], min_players=p["min_players"], break_sds=p["break_sds"],
                        joint_n=p["joint_n"], joint_min_obs=p["joint_min_obs"], leave_out=leave_out)


def hitter_path_tables(ctx: EvaluationContext) -> Any:
    """The hitters' development path table of every start age (``{age: PathTable}``, one rating), built from
    ``hitter_row_rates`` by the shared path builder (``pitcher_dist.tables_from_rows``). Built once per context
    (``ctx.memo``), so a page that shows many prospects builds it once."""
    tables = ctx.memo.get("hitter_paths")
    if tables is None:
        tables = ctx.memo["hitter_paths"] = hitter_path_tables_with_shifts(ctx)[0]
    return tables


def hitter_path_tables_with_shifts(ctx: EvaluationContext, rates: Any = None) -> tuple[Any, dict[int, tuple[float, float]]]:
    """``hitter_path_tables`` and the (growth, revision) shift applied per age."""
    return hitter_tables_from(ctx.development_rates, rates)


def hitter_tables_from(raw: Optional[Mapping[str, Any]], rates: Any = None) -> tuple[Any, dict[int, tuple[float, float]]]:
    """The hitter path tables of a stored ``development_rates.json`` (None: the common prior alone) and the (growth,
    revision) shift applied per age.

    Yearly mean floor (finalization STATUS 3hh / 3yy): each age's rows are shifted so that year's mean growth and mean
    revision are at least the closure chain's floored values (``pitcher_dist.mean_floor_rows``, mirroring
    ``development.effective_closure`` on the league's blended rates, ``development_ages``); there is no per-path floor, so a
    single path may end below the current rating (pitchers keep the per-path floor: a measured difference between the two
    types within one engine). One rule at every age. With stored gap cells (arm G) the rows are drawn by age band x gap
    tercile."""
    from statsplusplus.evaluation.development import development_ages
    from statsplusplus.evaluation.pitcher_dist import mean_floor_rows, rows_by_age_of, tables_from_rows
    rows_raw = rows_by_age_of(rates if rates is not None else _hitter_row_rates_from(raw))
    ages = development_ages(raw, "hitter")
    rows, shifts = mean_floor_rows(rows_raw, {a: r.growth for a, r in ages.items()},
                                   {a: r.revision for a, r in ages.items()})
    arm = _gap_cells(raw, "hitter")
    if arm is not None:
        from statsplusplus.evaluation.pitcher_dist import gap_revision_tables
        return gap_revision_tables(rows, arm, path_floor=False, shifts=shifts), shifts
    return tables_from_rows(rows, path_floor=False), shifts


@lru_cache(maxsize=1)
def default_hitter_path_tables() -> Any:
    """The hitter path tables of the common prior alone (no league rates, no cells): the tables a caller without a league
    context grades on (``fv.calc_fv_with_dist`` without ``hitter_paths``). A constant of the code, built once."""
    return hitter_tables_from(None)[0]


def _gap_revision_arm(ctx: EvaluationContext, kind: str) -> Optional[dict[str, Any]]:
    return _gap_cells(ctx.development_rates, kind)


def _gap_cells(raw: Optional[Mapping[str, Any]], kind: str) -> Optional[dict[str, Any]]:
    """The league's stored gap cells of ``kind`` (arm G: ``development_rates.json`` "gap_revision", written by the
    validation step through ``data.gap_cells``), else None (the age-only rows are drawn)."""
    node = ((raw or {}).get("gap_revision") or {}).get(kind)
    return node if isinstance(node, dict) and node.get("cells") else None


def pitcher_run_space(ctx: EvaluationContext) -> Any:
    """The league's calibrated pitcher run spine (``PitcherRunSpace``), or None before its first calibration."""
    from statsplusplus.evaluation.pitcher_runs import space_from_json
    return space_from_json((ctx.tool_weights or {}).get("pitcher_run_space"))


def pitcher_path_tables(ctx: EvaluationContext) -> Any:
    """The development path table of every start age (``{age: PathTable}``) for the league's pitchers (build once per league).

    Reads the cached mapped rows of ``development_rates.json`` when their fingerprint matches the league's current
    inputs (the rows change only when the rates file, the prior or the movement tool change); otherwise maps them now.
    """
    from statsplusplus.evaluation.pitcher_dist import gap_revision_tables, path_tables, rows_by_age_of
    rates = pitcher_drawn_rates(ctx)
    arm = _gap_revision_arm(ctx, "pitcher")
    if arm is not None:
        return gap_revision_tables(rows_by_age_of(rates), arm)
    return path_tables(rates)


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
    from statsplusplus.evaluation.pitcher_dist import TOOLS
    gaps = [max(0.0, float(pot[t]) - float(cur[t])) for t in TOOLS]
    return _outcome(space, table_for(tables, age, gaps), sp=sp, stamina=stamina, cur=cur, pot=pot, pbabip=pbabip,
                    bottom=bottom)


def pitcher_outcome_probs(dist: Any, bucket: str, ctx: Optional[EvaluationContext] = None) -> dict[str, Any]:
    """Outcome odds of a pitcher prospect (``pitcher_outcome``'s distribution): the hitters' payload and definitions."""
    from statsplusplus.evaluation.outcomes import pitcher_outcome_probs as _probs
    return _probs(dist, bucket, position_average_war(ctx, bucket) if ctx is not None else None)


def hitter_outcome_probs(dist: Any, bucket: str, ctx: Optional[EvaluationContext] = None) -> dict[str, Any]:
    """Outcome odds of a hitter prospect from the shared outcome distribution."""
    from statsplusplus.evaluation.outcomes import hitter_outcome_probs as _probs
    return _probs(dist, bucket, position_average_war(ctx, bucket) if ctx is not None else None)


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


def milb_performance(conn: Any, ctx: EvaluationContext, player_id: int, *, is_pitcher: bool) -> Optional[dict[str, Any]]:
    """The player page's MiLB panel: his prior-season line at the level he played most against what his ratings
    predict, or None without a qualifying line. Pitchers: FIP (``pitcher_performance``, runs per 9); hitters: OPS
    (``hitter_performance``, OPS points). One level, one season, so no level discount table; display only.

    (Pitcher evaluation step 8 review: the old panel weighted seasons by ``MILB_LEVEL_DISCOUNTS``, a key no code
    writes, so it never showed; the performance-adjusted ceiling and stat risk modifier read the same key, were inert
    and are removed.)"""
    from statsplusplus.config.league_config import LeagueConfig
    from statsplusplus.data.pitcher_perf_data import perf_season
    po: Any = pitcher_performance(conn, ctx, player_id) if is_pitcher else hitter_performance(conn, ctx, player_id)
    if po is None:
        return None
    level_names = {2: "AAA", 3: "AA", 4: "A", 5: "Short-A", 6: "Rookie"}
    try:
        season: Optional[int] = perf_season(conn, int(LeagueConfig(base_dir=Path(ctx.league_dir)).year))
    except Exception:
        season = None
    return {
        "metric": "FIP" if is_pitcher else "OPS",
        "resid": round(float(po.resid), 2 if is_pitcher else 3),
        "sample": round(po.ip if is_pitcher else po.pa),
        "sample_unit": "IP" if is_pitcher else "PA",
        "level": po.level,
        "level_name": level_names.get(po.level, f"Lv{po.level}"),
        "season": season,
    }


def hitter_performance(conn: Any, ctx: EvaluationContext, player_id: int) -> Any:
    """A hitter's prior-season ``HitterPerfObs`` (OPS above his level's environment, and the residual on his ratings'
    projected wOBA, fitted over the league's population), or None without a qualifying line."""
    import sqlite3
    from statsplusplus.config.league_config import LeagueConfig
    from statsplusplus.data.hitter_perf_data import hitter_performance_population
    from statsplusplus.data.pitcher_perf_data import levels_of, perf_season
    cfg = LeagueConfig(base_dir=Path(ctx.league_dir))
    try:
        pop = hitter_performance_population(conn, perf_season(conn, int(cfg.year)), levels_of(cfg.settings))
    except sqlite3.Error:
        return None
    return pop.get(int(player_id))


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
    try:
        pop = performance_population(conn, perf_season(conn, int(cfg.year)), levels_of(cfg.settings), space,
                                     current_ratings(conn, space.movement_tool, ctx.ratings_scale))
    except sqlite3.Error:
        return None
    return pop.get(int(player_id))


def chain_war_of_score(ctx: EvaluationContext, score: Any, bucket: str) -> Optional[float]:
    """A hitter's peak WAR for a 20-80 composite score on the league's run-space chain (the WAR FV and the outcome
    distribution read: ``outcome_dist.score_to_war``); None for pitchers or a league without run-space calibration."""
    rs = ctx.run_space or {}
    if bucket in ("SP", "RP") or score is None or not rs.get("comp_mapping") or not rs.get("anchor"):
        return None
    from statsplusplus.evaluation.outcome_dist import score_to_war
    return score_to_war(float(score), bucket, rs["comp_mapping"], rs["anchor"])


def position_average_war(ctx: EvaluationContext, bucket: str) -> Optional[float]:
    """The outcome panel's position-average marker: the chain WAR of an average (52) player at the position. Hitters: the
    run-space chain at composite 52; pitchers: the pitcher run spine at 52 stuff / movement / control (no PBABIP, no
    stamina term). None without the league's calibration."""
    if bucket not in ("SP", "RP"):
        return chain_war_of_score(ctx, 52, bucket)
    space = pitcher_run_space(ctx)
    if space is None:
        return None
    from statsplusplus.evaluation.development_paths import build_path_table
    from statsplusplus.evaluation.pitcher_dist import TOOLS, pitcher_outcome
    tools = {t: 52.0 for t in TOOLS}
    table = build_path_table({}, 27, 26, k=3, n_paths=1)
    return float(pitcher_outcome(space, table, sp=bucket == "SP", stamina=None, cur=tools, pot=tools, pbabip=None).floor_war)


def comp_war(ctx: EvaluationContext, ev: PlayerEvaluation) -> float:
    """An MLB comp's ratings WAR on the chain: hitters the run-space chain at his composite; pitchers his stored tool
    WAR (the run spine at his current ratings)."""
    w = chain_war_of_score(ctx, ev.composite, ev.bucket)
    return float(w if w is not None else (ev.tool_war or 0.0))


def scenario_surplus(base: float, mult: float) -> int:
    """A trade scenario's surplus: the multiplier scales the positive part only; a liability is the same in every scenario."""
    from statsplusplus.evaluation.surplus import scenario_surplus as _s
    return _s(base, mult)


# ---------------------------------------------------------------------------
# Player-page projection displays (finalization §6z): built from the stored outcome view's ``detail`` only
# ---------------------------------------------------------------------------

def peer_bell(pool: Any, now: float, *, bucket: str, detail: Optional[Mapping[str, Any]] = None,
              potential: Optional[float] = None, war_pool: Optional[Any] = None) -> Optional[dict[str, Any]]:
    """The positional bell (``player_views.peer_bell``); the peak marks only with a stored view. A pitcher's view
    (no WAR-to-composite chain) passes ``war_pool``, the peak WAR of the pool's pitchers: his shares are then counted
    in WAR and drawn at the composite of the same share."""
    from statsplusplus.evaluation.player_views import peer_bell as _bell, war_marks
    peak = detail.get("peak_comp") if detail else None
    marks = war_marks(detail) if peak and detail and detail.get("kind") == "pitcher" and war_pool else None
    return _bell(pool, now, bucket=bucket, peak=peak, potential=potential if peak else None,
                 war_pool=war_pool if marks else None, marks_war=marks)


def tool_projections(detail: Optional[Mapping[str, Any]], tools: Mapping[str, Any]) -> dict[str, Any]:
    """The Ratings panel's tool rails (``player_views.tool_projections``)."""
    from statsplusplus.evaluation.player_views import tool_projections as _t
    return _t(detail, tools)


def no_development_rails(tools: Any) -> dict[str, Any]:
    """The rails of a player whose tools are all at potential and who has no stored projection
    (``player_views.no_development_rails``)."""
    from statsplusplus.evaluation.player_views import no_development_rails as _n
    return _n(tools)


def fan_chart(history: Any, *, age: float, now: float, bucket: str, pos_avg: Optional[float],
              detail: Optional[Mapping[str, Any]] = None, potential: Optional[float] = None,
              aging: Any = None) -> Optional[dict[str, Any]]:
    """The Development tab's fan chart (``player_views.fan_chart``)."""
    from statsplusplus.evaluation.player_views import fan_chart as _f
    return _f(history, age=age, now=now, bucket=bucket, pos_avg=pos_avg, detail=detail, potential=potential, aging=aging)


def outlook_panel(view: Any, fv_continuous: float, fv_grade: Optional[int] = None) -> dict[str, Any]:
    """The Outlook tab's one panel of a prospect from his stored view (``player_views.outlook_panel``). The key reads
    the stored FV grade and Upside on FV's 5-point rounding, as the header does; the marks sit at the continuous values."""
    from statsplusplus.evaluation.outcome_view import chart, grade5, grade_position
    from statsplusplus.evaluation.player_views import outlook_panel as _o
    detail = view.detail
    pot_x = grade_position(float(detail["pot_grade"])) if detail and detail.get("pot_grade") is not None else None
    ch = dict(chart(view, fv_continuous), upside=grade5(view.upside))
    if fv_grade is not None:
        ch["fv"] = int(fv_grade)
    return _o(ch, view.probs, (view.panel or {}).get("likely_range") or [], detail, pot_x)


def aging_composites(ctx: EvaluationContext, path: Any, bucket: str) -> list[tuple[float, float]]:
    """His stored value path's talent WAR by age as composite points for the fan chart: hitters on the model's own chain
    (``outcome_dist.war_to_score``); pitchers at the composite scale's points per WAR (no pitcher WAR -> composite
    chain exists). The chart shifts the line to start at his composite."""
    rs = ctx.run_space or {}
    cm, anchor = rs.get("comp_mapping"), rs.get("anchor")
    rows = [(float(y.age), float(y.war_rate if y.war_rate is not None else y.war)) for y in path if y.age is not None]
    if not rows:
        return []
    if bucket not in ("SP", "RP") and cm and anchor:
        from statsplusplus.evaluation.outcome_dist import war_to_score
        return [(a, war_to_score(w, bucket, cm, anchor)) for a, w in rows]
    ppw = float((cm or {}).get("pts_per_war", 4.0))
    return [(a, 50.0 + ppw * w) for a, w in rows]


def comp_markers(picks: Any) -> Optional[dict[str, Any]]:
    """The Outlook comps on a WAR-a-season scale (``player_views.comp_markers``)."""
    from statsplusplus.evaluation.player_views import comp_markers as _c
    return _c(picks)


def display_defensive_value(row: Mapping[str, Any], bucket: Optional[str], scale: str) -> Optional[int]:
    """The Components panel's Defense grade for a hitter whose stored ``defensive_value`` is NULL (finalization §6z).

    The engine buckets the defense grade by the listed position, and ``DEFENSIVE_WEIGHTS`` has no 1B row, so a listed
    first baseman stores none. Display only (the stored value feeds the per-facet aging weights and is left alone): the
    engine's formula at the evaluation ``bucket``; where that bucket has no weights either (1B, DH: the run-space fielding
    model gives them no spread) the game's own 1B positional rating. None without a rating."""
    from statsplusplus.config.ratings import norm_continuous
    from statsplusplus.data.evaluation_engine import _extract_defense_tools, _get_def_weights_for_bucket
    from statsplusplus.evaluation.composite import compute_defensive_value
    if not bucket or bucket in ("SP", "RP"):
        return None

    def n(v: Any) -> Optional[float]:
        return norm_continuous(v, scale) if v is not None else None
    weights = _get_def_weights_for_bucket(bucket)
    if weights:
        return compute_defensive_value(_extract_defense_tools(dict(row), n), weights)
    first_b = n(row.get("first_b"))
    return None if first_b is None else max(20, min(80, round(first_b)))
