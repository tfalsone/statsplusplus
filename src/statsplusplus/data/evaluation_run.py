"""The evaluation run: FV pass + value pass for a set of players (Phase R, step R3).

``evaluation.service.evaluate`` is the public entry point; this module is its
implementation and the only code that turns player inputs into ``PlayerEvaluation``
objects. ``fv_calc`` calls it for every player and stores the results.

Two passes, as the batch has always run them:

1. FV pass: grade every rookie-eligible player from an outcome distribution (hitters:
   the stall-mass + Beta model; pitchers: the development paths through the pitcher run
   spine).
2. Value pass: per player, control years and salary schedule, then
   ``compute_player_value`` (or the expectation over the outcome distribution for
   hitter and pitcher prospects) into surplus and a per-year value path.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from statsplusplus.config.league_config import LeagueConfig
from statsplusplus.data.season_clock import SeasonClock, load_clock
from statsplusplus.data.player_inputs import (
    LEVEL_INT_LABEL, is_draft_amateur, load_player_inputs,
)
from statsplusplus.models.evaluation import EvaluationContext
from statsplusplus.models.player_evaluation import Overrides, PlayerEvaluation, YearValue
from statsplusplus.models.player_inputs import PlayerInputs

logger = logging.getLogger(__name__)
_ERROR_LOG_LIMIT = 10   # per-player value-pass failures logged with a traceback (the rest are counted)


@dataclass
class EvalEnv:
    """League-wide inputs every evaluation shares. Built once, reused across calls."""

    cfg: LeagueConfig
    game_date: str
    role_map: dict[str, str]
    use_custom_scores: bool
    bat_hist: Any
    pit_hist: Any
    two_way: set[int]
    dev_pace_map: dict[int, tuple[float, float]]
    draft_pool: frozenset[int] = frozenset()   # uploaded draft pool: unsigned members are amateurs, not free agents
    # (pitcher run spine, path tables per start age), built on the first pitcher prospect graded; None until then.
    pitcher_model: Optional[tuple[Any, Any]] = None
    pitcher_model_missing: bool = False        # the league has no calibrated pitcher_run_space: pitchers get no FV
    # (pitcher run spine or None, per-tool blended rates) for established pitchers (step 7), loaded on first use.
    pitcher_established: Optional[tuple[Any, Any]] = None
    # The league's pitcher arbitration fit (step 7 review; ``data.arb_fit``), built on first use; (fit or None,).
    pitcher_arb: Optional[tuple[Any]] = None
    # The league's hitter arbitration fit (``data.arb_fit.hitter_arb_fit``), built on first use; (fit or None,).
    hitter_arb: Optional[tuple[Any]] = None
    # Hitter development path tables (prototype, STATUS 3dd Step 3), built on the first hitter prospect graded.
    hitter_paths: Optional[Any] = None
    # Where the league is in its season (``data.season_clock``): the share of the current season still to play, and
    # whether the path of an established player starts at the next season. None = no pro-rating, no shift.
    clock: Optional[SeasonClock] = None
    # The projection views (``evaluation.outcome_detail``) of the prospects graded in the FV pass, by player id; stored
    # with the outcome view (finalization §6z).
    outcome_details: dict[int, dict[str, Any]] = field(default_factory=dict)
    # Per-year path progress of each path table, shared by the players on the table (``outcome_detail.year_progress``).
    progress_cache: dict[Any, Any] = field(default_factory=dict)
    # The league's pitch row mixtures (``development_pitches.row_sets``), built on first use (display only).
    pitch_sets: Optional[dict[str, Any]] = None
    # Players who are not prospects but still develop (``_display_pass``): their projection view is stored for the page's
    # tool rails, fan chart and bell; no FV, no distribution columns, no value-path input. pid -> outcome distribution.
    display_dists: dict[int, Any] = field(default_factory=dict)


def hitter_paths_for(ctx: EvaluationContext, env: EvalEnv) -> Any:
    """The league's hitter path tables (``service.hitter_path_tables``), built once per run."""
    if env.hitter_paths is None:
        from statsplusplus.evaluation.service import hitter_path_tables
        env.hitter_paths = hitter_path_tables(ctx)
    return env.hitter_paths


def load_dev_pace_map(conn: Any) -> dict[int, tuple[float, float]]:
    """Load dev_speed (z, confidence_weight) for the development-pace projection (P3)."""
    dev_pace_map: dict[int, tuple[float, float]] = {}
    try:
        conf_w = {"High": 1.0, "Medium": 0.6, "Low": 0.3}
        for r in conn.execute("SELECT player_id, z, confidence FROM dev_speed WHERE available=1"):
            if r[1] is not None:
                dev_pace_map[r[0]] = (r[1], conf_w.get(r[2], 0.3))
    except Exception as e:
        logger.warning("dev_speed unreadable (development pace stays neutral): %s", e)
        dev_pace_map = {}
    return dev_pace_map


def build_env(conn: Any, ctx: EvaluationContext) -> EvalEnv:
    """Load the league-wide inputs of an evaluation run."""
    from statsplusplus.data.stat_history import load_stat_history

    league_dir = Path(ctx.league_dir)
    cfg = LeagueConfig(base_dir=league_dir)
    with open(league_dir / "config" / "state.json") as f:
        game_date = json.load(f)["game_date"]
    use_custom_scores = True
    settings_path = league_dir / "config" / "league_settings.json"
    if settings_path.exists():
        try:
            with open(settings_path) as f:
                use_custom_scores = json.load(f).get("use_custom_scores", True)
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("league_settings.json unreadable (use_custom_scores stays on): %s", e)
    bat_hist, pit_hist, two_way = load_stat_history(
        conn, game_date, dh_rule=cfg.settings.get("dh_rule", "Universal DH"))

    dev_pace_map = load_dev_pace_map(conn)

    # The uploaded draft pool names the amateurs even where the game's draft_eligible flag is unset.
    draft_pool: frozenset[int] = frozenset()
    pool_path = league_dir / "config" / "draft_pool.json"
    if pool_path.exists():
        try:
            draft_pool = frozenset(int(i) for i in json.loads(pool_path.read_text()).get("player_ids", []))
        except (json.JSONDecodeError, OSError, ValueError, TypeError, AttributeError) as e:
            logger.warning("draft_pool.json unreadable (the draft pool is ignored): %s", e)

    return EvalEnv(
        clock=load_clock(conn, game_date, cfg.year),
        draft_pool=draft_pool,
        cfg=cfg, game_date=game_date, role_map={str(k): v for k, v in cfg.role_map.items()},
        use_custom_scores=use_custom_scores, bat_hist=bat_hist, pit_hist=pit_hist, two_way=two_way,
        dev_pace_map=dev_pace_map,
    )


def evaluate_players(
    conn: Any,
    ctx: EvaluationContext,
    player_ids: Optional[Iterable[int]] = None,
    overrides: Optional[Overrides] = None,
    env: Optional[EvalEnv] = None,
    market: Optional[dict[str, Any]] = None,
) -> dict[int, PlayerEvaluation]:
    """Evaluate ``player_ids`` (None = every rated player in the league's organizations).

    ``market`` (the batch only: every player, no overrides) asks for the league's market $/WAR from this run's own
    projections: the market contracts are evaluated first, the rate is their current-year salary over their expected
    year-0 WAR, and everyone is then priced at it. The rate and its note are returned in ``market``
    (``dollar_per_war``, ``dollar_per_war_note``); when no market contract has a projection the context's rate is kept
    and ``market`` stays empty."""
    env = env or build_env(conn, ctx)
    ids = None if player_ids is None else list(player_ids)
    inputs = load_player_inputs(conn, env.role_map, ids, with_history=True,
                                use_custom_scores=env.use_custom_scores, ratings_scale=ctx.ratings_scale)
    if ids is None:
        # Filter to our league's organizations
        tids = env.cfg.mlb_team_ids
        if tids:
            inputs = [i for i in inputs if in_league_organizations(i.row, tids)]
    if ids is None:
        fallback = sum(1 for i in inputs if i.role_source in ("position", "default"))
        if fallback:
            logger.warning("pitcher role: %d pitchers without MLB usage or a role label took the listed-position "
                           "fallback", fallback)
    fv_lookup, dists, adjusted_ceilings = _fv_pass(conn, ctx, env, inputs)
    if ids is None and overrides is None:
        _display_pass(ctx, env, inputs, fv_lookup)
    if market is not None and ids is None and overrides is None:
        ctx = _market_priced(conn, ctx, env, inputs, fv_lookup, dists, adjusted_ceilings, market)
    return _value_pass(conn, ctx, env, inputs, fv_lookup, dists, adjusted_ceilings, overrides)


def in_league_organizations(row: Any, tids: Any) -> bool:
    """Whether the batch evaluates this player: on one of the league's organizations (``tids``: the MLB team ids) as
    his team, parent or organization, unsigned (team 0), or a minor leaguer with no parent club. ``row`` maps
    ``team_id``, ``parent_team_id``, ``organization_id`` and ``level``. With no ``tids`` every player counts."""
    if not tids:
        return True
    return bool(row["team_id"] in tids or row["parent_team_id"] in tids or row["organization_id"] in tids
                or row["team_id"] == 0 or (row["parent_team_id"] == 0 and str(row["level"] or "") != "1"))


def _market_priced(conn: Any, ctx: EvaluationContext, env: EvalEnv, inputs: list[PlayerInputs],
                   fv_lookup: dict[int, tuple[Any, ...]], dists: dict[int, tuple[Any, ...]],
                   adjusted_ceilings: dict[int, int], market: dict[str, Any]) -> EvaluationContext:
    """``ctx`` priced at the market rate of this run (finalization §6k); ``ctx`` itself when there is none.

    A player's projected WAR does not depend on the rate (known contract salaries; arbitration salaries only follow it),
    so the market contracts are valued once at the context's rate to read their year-0 WAR."""
    from dataclasses import replace
    from statsplusplus.data.market_contracts import market_contracts, salary_threshold
    from statsplusplus.evaluation.surplus import market_dollars_per_war

    skip = 1 if env.clock is not None and env.clock.over else 0
    salaries = market_contracts(conn, ctx.league_minimum, skip)
    subset = [i for i in inputs if i.player_id in salaries]
    wars: dict[int, float] = {}
    if subset:
        _value_pass(conn, ctx, env, subset, fv_lookup, dists, adjusted_ceilings, None, wars)
    found = market_dollars_per_war(salaries, wars)
    if found is None:
        logger.warning("market $/WAR: no market contract has a projection; keeping $%s per WAR", f"{ctx.dollars_per_war:,}")
        return ctx
    rate, n, sal, war = found
    market["dollar_per_war"] = rate
    market["dollar_per_war_note"] = (
        f"Market rate: {n} MLB contracts (first-year salary >= ${salary_threshold(ctx.league_minimum):,}), "
        f"current-year salary ${sal:,} / the model's expected full-season WAR {war:.1f}. "
        f"Recalculated on every evaluation run.")
    logger.info("market $/WAR: $%s (%d contracts, salary $%s / expected WAR %.1f); was $%s", f"{rate:,}", n, f"{sal:,}", war,
                f"{ctx.dollars_per_war:,}")
    return replace(ctx, dollars_per_war=rate)


# ---------------------------------------------------------------------------
# FV pass
# ---------------------------------------------------------------------------

def _fv_pass(
    conn: Any, ctx: EvaluationContext, env: EvalEnv, inputs: list[PlayerInputs],
) -> tuple[dict[int, tuple[Any, ...]], dict[int, tuple[Any, ...]], dict[int, int]]:
    """Grade rookie-eligible players. Returns (fv lookup, outcome dists, graded ceilings)."""
    from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
    from statsplusplus.evaluation.player_value import stat_confidence as stat_conf

    scale = ctx.ratings_scale
    fv_lookup: dict[int, tuple[Any, ...]] = {}
    dists: dict[int, tuple[Any, ...]] = {}              # pid -> (hitter EmpiricalOutcomeDist, FV penalty points)
    adjusted_ceilings: dict[int, int] = {}    # pid -> the ceiling the FV was graded with (``Pot``)

    for inp in inputs:
        p = inp.to_dict()
        pid = inp.player_id
        level = p["level"]
        bucket = inp.bucket

        # Skip foreign/independent league players
        if str(level) in ("7", "8"):
            continue

        # Free agents are not prospects. A free agent (team_id=0, free_agent=1)
        # is an unsigned player on the open market, not a farm-system prospect,
        # so he gets no prospect FV grade. (A genuinely young FA prospect still
        # surfaces on the open-market board, which computes its own projection.)
        # Without this, veteran FAs with no career stats in this DB fell into the
        # minor-leaguer branch below and were graded as prospects.
        #
        # EXCEPTION: draft-eligible amateurs. In the pre-draft window OOTP moves
        # the amateur draft pool onto level 0 and flags them unsigned
        # (free_agent=1, team_id=0) — identical to open-market FAs. They ARE
        # prospects (the draft board needs their FV), so a draft amateur is
        # exempt from this skip and falls through to the level-0 "Draft" branch.
        # See is_draft_amateur for how an amateur is told from a veteran FA.
        if (p.get("free_agent") and (p.get("team_id") or 0) == 0
                and not (is_draft_amateur(p) or pid in env.draft_pool)):
            continue

        if int(level) == 1:
            # Rookie-eligible: compute FV if low service time
            if inp.career_ab < 130 and inp.career_ip < 50:
                level_label = "MLB"
            else:
                continue
        else:
            # Minor leaguer — compute FV if below rookie threshold
            if inp.career_ab >= 130 or inp.career_ip >= 50:
                continue
            if not inp.level_key:
                continue
            level_label = LEVEL_INT_LABEL.get(int(level), str(level))

        if inp.is_pitcher:
            pdist = _pitcher_prospect_dist(ctx, env, inp)
            if pdist is None:
                continue                      # no calibrated pitcher spine, or ratings missing: no FV grade
            p["_pitcher_dist"] = pdist
        else:
            from statsplusplus.evaluation.outcome_dist import residual_scale
            p["_hitter_paths"] = hitter_paths_for(ctx, env)
            p["_residual_scale"] = residual_scale(inp.career_pa, inp.career_ip, bucket)
        adjusted_ceilings[pid] = int(p.get("Pot") or 0)
        p["_stat_confidence"] = stat_conf(inp.career_pa, inp.career_ip)
        fv_base, fv_risk = calc_fv(p, scale=scale, ctx=ctx)
        if p.get("_outcome_dist") is not None:
            dists[pid] = (p["_outcome_dist"], float(p.get("_fv_penalty") or 0.0))
            detail = _outcome_detail(ctx, env, inp, p, p["_outcome_dist"])
            if detail is not None:
                env.outcome_details[pid] = detail
        fv_continuous = p.get("_fv_continuous", fv_base)
        fv_lookup[pid] = (pid, fv_base, str(fv_base), fv_continuous, level_label, bucket, fv_risk)
    return fv_lookup, dists, adjusted_ceilings


def _display_pass(ctx: EvaluationContext, env: EvalEnv, inputs: list[PlayerInputs],
                  fv_lookup: dict[int, tuple[Any, ...]]) -> None:
    """Projection views for players who are not prospects but still have tools to develop (finalization §6z5, display only).

    Any player who got no FV in the pass above (a rookie-ineligible player in a development age with a scouted potential
    above today's tools) gets the distribution his tools and age imply, and the stored detail the page's tool rails, fan
    chart and bell read. He gets no FV, no distribution columns and no value-path input: ``env.display_dists`` only feeds
    his stored outcome view."""
    from statsplusplus.evaluation.outcome_dist import hitter_outcome, residual_scale
    rs = ctx.run_space or {}
    mapping, anchor = rs.get("comp_mapping"), rs.get("anchor")
    hitter_ok = bool(mapping and anchor and ("slope" in mapping or mapping.get("comp_sd", 0) > 0))
    for inp in inputs:
        pid = inp.player_id
        if pid in fv_lookup or pid in env.outcome_details:
            continue
        p = inp.to_dict()
        if str(p["level"]) in ("7", "8") or (p.get("free_agent") and (p.get("team_id") or 0) == 0):
            continue
        try:
            if inp.is_pitcher:
                dist = _pitcher_prospect_dist(ctx, env, inp)
                if dist is None or env.pitcher_model is None or int(inp.age) > max(env.pitcher_model[1]):
                    continue
            else:
                if not hitter_ok or mapping is None or anchor is None:
                    continue
                paths = hitter_paths_for(ctx, env)
                if int(inp.age) > max(paths):
                    continue
                tool = p.get("ToolOnly")
                floor = float(tool if tool is not None else (p.get("Ovr") or 0))
                pot = float(p.get("Pot") or 0)
                if pot <= floor:
                    continue
                rscale = residual_scale(inp.career_pa, inp.career_ip, inp.bucket)
                params = ctx.weights.outcome_prior if ctx.weights is not None else None
                dist = hitter_outcome(floor, pot, float(inp.age), inp.bucket, paths, params, mapping, anchor, rscale)
                p["_hitter_paths"], p["_residual_scale"] = paths, rscale
            detail = _outcome_detail(ctx, env, inp, p, dist)
        except Exception:
            logger.warning("display projection failed for player %s", pid, exc_info=True)
            continue
        if detail is not None:
            env.display_dists[pid] = dist
            env.outcome_details[pid] = detail


def _outcome_detail(ctx: EvaluationContext, env: EvalEnv, inp: PlayerInputs, p: dict[str, Any], dist: Any) -> Any:
    """The projection views of a graded prospect's distribution (``evaluation.outcome_detail``), built from the inputs
    its FV grade used; None when the league has no calibration for it or the replay does not reproduce the distribution."""
    from statsplusplus.evaluation import hitter_tool_split as hts
    from statsplusplus.evaluation import outcome_detail as od
    from statsplusplus.evaluation import pitcher_tool_split as pts
    from statsplusplus.evaluation.constants import OUTCOME_RESIDUAL_SD
    try:
        if not inp.is_pitcher:
            rs = ctx.run_space or {}
            mapping, anchor = rs.get("comp_mapping"), rs.get("anchor")
            if not mapping or not anchor or not p.get("_hitter_paths"):
                return None
            tool = p.get("ToolOnly")
            floor = float(tool if tool is not None else (p.get("Ovr") or 0))
            sd = float(OUTCOME_RESIDUAL_SD["hitter"]) * float(p.get("_residual_scale", 1.0))
            return od.hitter_detail(dist, floor, float(p.get("Pot") or 0), float(p["Age"]), inp.bucket,
                                    p["_hitter_paths"], mapping, anchor, sd, cache=env.progress_cache,
                                    tools=_hitter_tools(ctx, inp), split=hts.split_of(ctx.development_rates),
                                    step=hts.rating_step(ctx.ratings_scale))
        from statsplusplus.evaluation import pitcher_dist as pdist
        from statsplusplus.evaluation.outcome_dist import residual_scale
        if env.pitcher_model is None:
            return None
        space, tables = env.pitcher_model
        x = pitcher_dist_inputs(inp, space.movement_tool, ctx.ratings_scale)
        if x is None:
            return None
        gaps = [max(0.0, float(x["pot"][t]) - float(x["cur"][t])) for t in pdist.TOOLS]
        d = od.pitcher_detail(
            space, pdist.table_for(tables, x["age"], gaps), sp=x["sp"], stamina=x["stamina"], cur=x["cur"], pot=x["pot"],
            pbabip=x["pbabip"], residual_scale=residual_scale(inp.career_pa, inp.career_ip, "SP" if x["sp"] else "RP"),
            now_comp=float(p.get("Ovr") or 0), pot_comp=float(p.get("Pot") or 0), age=x["age"], dist=dist,
            cache=env.progress_cache, split=pts.split_of(ctx.development_rates), step=hts.rating_step(ctx.ratings_scale))
        if d is None:
            return None
        return dict(d, movement_tool=space.movement_tool, pitches=_pitch_marks(ctx, env, inp))
    except Exception:
        logger.warning("outcome detail failed for player %s", inp.player_id, exc_info=True)
        return None


_HITTER_ROW_KEYS = (("contact", "Cntct", "PotCntct"), ("gap", "Gap", "PotGap"), ("power", "Pow", "PotPow"),
                    ("eye", "Eye", "PotEye"), ("avoidk", "Ks", "PotKs"))


def _hitter_tools(ctx: EvaluationContext, inp: PlayerInputs) -> dict[str, tuple[float, float]]:
    """A hitter's five bat tools (today, scouted potential) on the 20-80 scale, for the per-tool development view."""
    from statsplusplus.config.ratings import norm_continuous
    out: dict[str, tuple[float, float]] = {}
    for name, ck, pk in _HITTER_ROW_KEYS:
        c, p = inp.row.get(ck), inp.row.get(pk)
        if c is None or p is None:
            continue
        nc, np_ = norm_continuous(c, ctx.ratings_scale), norm_continuous(p, ctx.ratings_scale)
        if nc is not None and np_ is not None:
            out[name] = (float(nc), float(max(nc, np_)))
    return out


_PITCH_ROW_KEYS = (("fst", "Fst", "PotFst"), ("snk", "Snk", "PotSnk"), ("sld", "Sld", "PotSld"), ("crv", "Crv", "PotCrv"),
                   ("chg", "Chg", "PotChg"), ("splt", "Splt", "PotSplt"), ("cutt", "Cutt", "PotCutt"),
                   ("cir_chg", "CirChg", "PotCirChg"), ("scr", "Scr", "PotScr"), ("frk", "Frk", "PotFrk"),
                   ("kncrv", "Kncrv", "PotKncrv"), ("knbl", "Knbl", "PotKnbl"))


def _pitch_marks(ctx: EvaluationContext, env: EvalEnv, inp: PlayerInputs) -> dict[str, Any]:
    """The pitcher's pitch development marks for the stored detail (``outcome_detail.pitch_detail``): display only."""
    from statsplusplus.config.ratings import norm_continuous
    from statsplusplus.evaluation import outcome_detail as od
    from statsplusplus.evaluation.development_pitches import row_sets
    if env.pitch_sets is None:
        env.pitch_sets = row_sets(ctx.development_rates)
    pitches: dict[str, tuple[float, float]] = {}
    for col, ck, pk in _PITCH_ROW_KEYS:
        c, p = inp.row.get(ck), inp.row.get(pk)
        if c is None or p is None:
            continue
        nc, np_ = norm_continuous(c, ctx.ratings_scale), norm_continuous(p, ctx.ratings_scale)
        if nc is not None and np_ is not None:
            pitches[col] = (float(nc), float(np_))
    return od.pitch_detail(pitches, int(inp.age), env.pitch_sets, env.progress_cache)


def chain_score_war(ctx: EvaluationContext, bucket: str) -> Optional[Callable[[float], float]]:
    """A hitter's score -> WAR on the league's anchor chain at ``bucket`` (``outcome_dist.score_to_war``: the mapping FV
    and the outcome points use), or None without the run-space calibration (the value path then keeps the default
    OVR -> WAR table). Finalization STATUS 3ww, item 1."""
    rs = ctx.run_space or {}
    cm, anchor = rs.get("comp_mapping"), rs.get("anchor")
    if not cm or not anchor:
        return None
    from statsplusplus.evaluation.outcome_dist import score_to_war

    def f(score: float) -> float:
        return float(score_to_war(float(score), bucket, cm, anchor))
    return f


def pitcher_dist_inputs(inp: PlayerInputs, movement_tool: str, scale: str) -> Optional[dict[str, Any]]:
    """The 20-80 inputs of a pitcher's outcome distribution (``pitcher_dist.pitcher_outcome``), or None when a rating of
    the spine is missing. ``movement_tool`` is the league's (``hra`` where the league rates HRA, else ``movement``)."""
    from statsplusplus.config.ratings import norm_continuous
    r = inp.row

    def n(v: Any) -> Optional[float]:
        return norm_continuous(v, scale) if v is not None else None

    mv, pmv = (inp.hra, inp.pot_hra) if movement_tool == "hra" else (r.get("Mov"), r.get("PotMov"))
    cur = {"stuff": n(r.get("Stf")), "movement": n(mv), "control": n(r.get("Ctrl"))}
    pot = {"stuff": n(r.get("PotStf")), "movement": n(pmv), "control": n(r.get("PotCtrl"))}
    if any(v is None for v in (*cur.values(), *pot.values())):
        return None
    return {"age": int(inp.age), "sp": inp.bucket == "SP", "stamina": n(inp.stamina), "cur": cur, "pot": pot,
            "pbabip": n(inp.pbabip)}


def pitcher_arb_fit_for(conn: Any, ctx: EvaluationContext, env: EvalEnv) -> Any:
    """The league's pitcher arbitration fit (``data.arb_fit.pitcher_arb_fit``), built once per run; None in a
    perpetual-arbitration league."""
    if env.pitcher_arb is None:
        from statsplusplus.data.arb_fit import pitcher_arb_fit
        env.pitcher_arb = (pitcher_arb_fit(conn, env.pit_hist, env.two_way, float(ctx.league_minimum),
                                           bool(ctx.perpetual_arb)),)
    return env.pitcher_arb[0]


def hitter_arb_fit_for(conn: Any, ctx: EvaluationContext, env: EvalEnv) -> Any:
    """The league's hitter arbitration fit (``data.arb_fit.hitter_arb_fit``), built once per run; None in a
    perpetual-arbitration league."""
    if env.hitter_arb is None:
        from statsplusplus.data.arb_fit import hitter_arb_fit
        env.hitter_arb = (hitter_arb_fit(conn, env.bat_hist, env.pit_hist, env.two_way, float(ctx.league_minimum),
                                         bool(ctx.perpetual_arb)),)
    return env.hitter_arb[0]


def established_war_path(ctx: EvaluationContext, env: EvalEnv, inp: PlayerInputs, age: int, bucket: str) -> Any:
    """An established pitcher's spine WAR path (``pitcher_runs.war_path``: current ratings, role ``bucket``, per-tool
    development from ``age``), or None without a calibrated spine or with a spine rating missing (he then keeps the
    composite projection). The spine and the per-tool rates are loaded once per run (no path tables)."""
    from statsplusplus.evaluation.pitcher_runs import war_path
    from statsplusplus.evaluation.service import pitcher_run_space, pitcher_tool_ages
    if env.pitcher_established is None:
        space = pitcher_run_space(ctx)
        env.pitcher_established = (space, pitcher_tool_ages(ctx) if space is not None else {})
    space, tool_ages = env.pitcher_established
    if space is None:
        return None
    x = pitcher_dist_inputs(inp, space.movement_tool, ctx.ratings_scale)
    if x is None:
        return None
    return war_path(space, cur=x["cur"], pot=x["pot"], pbabip=x["pbabip"], sp=bucket == "SP", stamina=x["stamina"],
                    age=age, tool_ages=tool_ages)


def contract_option_years(c: Any, n: int, offset: int = 0) -> tuple[list[Optional[str]], list[int]]:
    """Option kind ("team" / "player" / "vesting", else None) and team-option buyout for each of the next ``n`` seasons of
    a contract. ``current_year`` is the 0-based index of this season; the last season is index ``years - 1`` and the
    one before it ``years - 2`` (the two option slots the ``contracts`` table stores). ``offset`` starts ``offset`` seasons
    after ``current_year`` (1 once the regular season is over and ``current_year`` still indexes the finished season)."""
    kinds: list[Optional[str]] = []
    buyouts: list[int] = []
    for i in range(n):
        k = c.current_year + offset + i
        kind: Optional[str] = None
        buyout = 0
        for slot, (team, player, vesting, bo) in (
            (c.years - 1, (c.last_year_team_option, c.last_year_player_option, c.last_year_vesting_option,
                           c.last_year_option_buyout)),
            (c.years - 2, (c.next_last_year_team_option, c.next_last_year_player_option,
                           c.next_last_year_vesting_option, c.next_last_year_option_buyout)),
        ):
            if k == slot and (team or player or vesting):
                kind = "team" if team else "player" if player else "vesting"
                buyout = int(bo or 0)
                break
        kinds.append(kind)
        buyouts.append(buyout)
    return kinds, buyouts


def _pitcher_prospect_dist(ctx: EvaluationContext, env: EvalEnv, inp: PlayerInputs,
                           age: Optional[int] = None, bucket: Optional[str] = None) -> Any:
    """A pitcher prospect's peak-WAR distribution on the league's spine and path tables (built once per run), or None.

    ``age`` / ``bucket`` replace the stored age and role for a what-if (the value pass's overrides)."""
    from statsplusplus.evaluation import pitcher_dist as pdist
    from statsplusplus.evaluation.service import pitcher_path_tables, pitcher_run_space
    if env.pitcher_model is None:
        if env.pitcher_model_missing:
            return None
        space = pitcher_run_space(ctx)
        if space is None:
            env.pitcher_model_missing = True
            logger.warning("no calibrated pitcher_run_space: pitcher prospects get no FV until the next calibrate")
            return None
        env.pitcher_model = (space, pitcher_path_tables(ctx))
    space, tables = env.pitcher_model
    x = pitcher_dist_inputs(inp, space.movement_tool, ctx.ratings_scale)
    if x is None:
        return None
    if age is not None:
        x["age"] = int(age)
    if bucket is not None:
        x["sp"] = bucket == "SP"
    gaps = [max(0.0, float(x["pot"][t]) - float(x["cur"][t])) for t in pdist.TOOLS]
    from statsplusplus.evaluation.outcome_dist import residual_scale
    rscale = residual_scale(inp.career_pa, inp.career_ip, "SP" if x["sp"] else "RP")
    return pdist.pitcher_outcome(space, pdist.table_for(tables, x["age"], gaps), sp=x["sp"], stamina=x["stamina"],
                                 cur=x["cur"], pot=x["pot"], pbabip=x["pbabip"], bottom="shrunk", residual_scale=rscale)


# ---------------------------------------------------------------------------
# Value pass
# ---------------------------------------------------------------------------

def _value_pass(
    conn: Any,
    ctx: EvaluationContext,
    env: EvalEnv,
    inputs: list[PlayerInputs],
    fv_lookup: dict[int, tuple[Any, ...]],
    dists: dict[int, tuple[Any, ...]],
    adjusted_ceilings: dict[int, int],
    overrides: Optional[Overrides],
    year0_out: Optional[dict[int, float]] = None,
) -> dict[int, PlayerEvaluation]:
    from statsplusplus.data.prospect_valuation import (
        expected_prospect_value, facet_runs_from_grades, outcome_context,
    )
    from statsplusplus.evaluation.player_value import compute_player_value
    from statsplusplus.evaluation.surplus import fv_from_peak_war
    from statsplusplus.evaluation.development import development_ages
    from statsplusplus.evaluation.war import stat_peak_war
    from statsplusplus.evaluation.arb import arb_year_offset, pre_arb_years_left
    from statsplusplus.evaluation.constants import ARB_ELIGIBILITY_SERVICE_YEARS, FREE_AGENCY_SERVICE_YEARS

    weights = ctx.weights
    dpw = ctx.dollars_per_war
    min_sal = ctx.league_minimum
    perpetual_arb = ctx.perpetual_arb
    # Perpetual arbitration (§5x, bug B): the league's calibrated model and each player's career WAR to date, the
    # inputs the player page and arbitration board use (service.projected_arb_salary); the batch had passed
    # neither, so every arbitration year priced at the minimum.
    perp_model = weights.get("ARB_SALARY_MODEL") if perpetual_arb else None
    if perpetual_arb:
        from statsplusplus.data.arb_fit import career_war_by_player
        career_wars = career_war_by_player(conn)
    else:
        career_wars = {}
    out_ctx = outcome_context(ctx)
    dev_ages = {k: development_ages(ctx.development_rates, k) for k in ("hitter", "pitcher")}   # one development source
    war_floor = out_ctx.war_floor if out_ctx is not None else None
    base_year = env.cfg.year
    ov = overrides or Overrides()
    clock = env.clock
    # Once the regular season is over the finished season counts for nothing: a contract's ``current_year`` still
    # indexes it, so the signed years start one later (``contract_skip``); service time already includes it.
    contract_skip = 1 if clock is not None and clock.over else 0
    season_shift = clock.shift if clock is not None else 0

    results: dict[int, PlayerEvaluation] = {}
    errors = 0

    for inp in inputs:
        p = inp.row
        pid = inp.player_id
        age = inp.age
        level = p["level"]

        if level is None or str(level) in ("7", "8"):
            continue

        # Current-ability / ceiling scores (custom composite, or the raw OOTP columns)
        composite = inp.composite
        ceiling = inp.ceiling

        # Use the ceiling the FV was graded with when available (from the prospect pipeline)
        if adjusted_ceilings and pid in adjusted_ceilings:
            ceiling = adjusted_ceilings[pid]

        # Ceiling can never be below the composite — the composite reflects
        # realized/current ability (incl. observed stat blend), which is always a
        # valid floor for the peak. The tool-projected ceiling is computed
        # without the observed-stat blend, so an over-performer's blended
        # composite can exceed them; floor here as the final guarantee.
        if composite and ceiling and ceiling < composite:
            ceiling = composite

        if not composite or not ceiling:
            continue

        bucket = inp.bucket

        # Level string
        level_int = int(level)
        level_str = LEVEL_INT_LABEL.get(level_int, "MLB") if level_int != 1 else "MLB"

        # FV data
        pf = fv_lookup.get(pid)
        if pf:
            fv = pf[1]
            fv_str = pf[2]
            fv_continuous = pf[3] or float(pf[1])
            # The stored risk label is retired (finalization §5c): displays read Bust %, the Upper tail and the
            # upside label (``presentation.upside_risk``). The column stays, NULL for new rows.
            risk = None
            # Use prospect_fv's bucket (which may differ from raw assignment)
            bucket = pf[5] or bucket
        else:
            # Established player without prospect FV — no FV grade needed.
            # Surplus is driven by stat_war at high stat_confidence.
            fv_continuous = 0.0
            fv = None
            fv_str = None
            risk = None

        # Career stats
        pa = inp.career_pa
        ip = inp.career_ip

        # Stat peak WAR
        sw = stat_peak_war(pid, bucket, env.bat_hist, env.pit_hist, two_way=env.two_way)

        # Estimate control period
        ab = inp.career_ab
        ip_career = inp.career_ip
        c = inp.contract
        arb_first_salary: Optional[int] = None    # a 1-year arbitration deal's known salary (year 0)
        if (p.get("free_agent") and (p.get("team_id") or 0) == 0
                and not (is_draft_amateur(p) or pid in env.draft_pool)):
            # Free agent: unsigned, zero years of team control. A controlled-asset
            # surplus projection is meaningless for an FA (you can't acquire the
            # control years), so he gets no surplus here. The open-market board
            # (get_market_board) computes its own value-based cost estimate.
            #
            # Draft-eligible amateurs are EXEMPT: once drafted and signed they
            # come with a full pre-arb/arb control period, so their surplus is
            # real and is exactly what makes a draft pick valuable. They fall
            # through to the pre-arb branch below (ab/ip are 0 for an amateur).
            years_ctrl = 0
            ctrl_type = "fa"
            pre_arb = 0
        elif ab < 130 and ip_career < 50:
            years_ctrl = 6
            ctrl_type = "pre-arb"
            pre_arb = pre_arb_years_left(0)              # 3 of the 6 at the minimum, then arbitration
        else:
            # Check contract. Pre-arb seasons left at the minimum follow the player's service (arb.pre_arb_years_left,
            # the rule estimate_control uses); arbitration years are priced by the arbitration model (§5x: the default
            # of compute_player_value, 3 minimum years, priced arbitration-eligible players at the minimum).
            pre_arb = 0
            if c and c.years:
                contract_years_left = max(1, c.years - c.current_year - contract_skip)
                # The salary of the year being evaluated: ``current_year`` indexes the signed years (0-based), so the
                # first year of a multi-year deal is not this year's pay once he is further in.
                nxt = c.current_year + contract_skip
                if nxt < min(c.years, len(c.salaries)):
                    contract_salary = c.salaries[nxt] or 0
                else:
                    # No signed year is left (the finished season was the last, or the stored row is stale): his
                    # contract is up, so he follows his service time like a one-year minimum deal. A blank salary
                    # also reads as the minimum (``or 0``), as the schedule loop below does (``or min_sal``).
                    contract_salary = 0
                if contract_years_left == 1:
                    from statsplusplus.data.service_time import service_time as _svc
                    svc_years = _svc(conn, pid).completed_years
                if contract_years_left == 1 and contract_salary <= min_sal * 1.1:
                    # A 1-year deal at the minimum: pre-arb or arbitration control by service time.
                    if svc_years < ARB_ELIGIBILITY_SERVICE_YEARS:
                        years_ctrl = max(1, FREE_AGENCY_SERVICE_YEARS - svc_years)
                        ctrl_type = "pre-arb"
                        pre_arb = pre_arb_years_left(svc_years)
                    elif svc_years < FREE_AGENCY_SERVICE_YEARS:
                        years_ctrl = max(1, FREE_AGENCY_SERVICE_YEARS - svc_years)
                        ctrl_type = "arb"
                        pre_arb = arb_year_offset(svc_years)    # year 0 = his actual arbitration year (§5y)
                    else:
                        # Contract up after the finished season and six years of service: a free agent, no control.
                        years_ctrl = 0 if contract_skip and c.current_year + contract_skip >= c.years else 1
                        ctrl_type = "contract"
                elif contract_years_left == 1 and svc_years < FREE_AGENCY_SERVICE_YEARS:
                    # A 1-year deal above the minimum before free agency (an arbitration year): its known salary
                    # this year, then his remaining arbitration years priced by the arbitration model, indexed by
                    # his service (§5y); never back at the minimum (a player already paid above it is not renewed
                    # at it), and on the fitted curve each later year is floored at the prior.
                    years_ctrl = max(1, FREE_AGENCY_SERVICE_YEARS - svc_years)
                    ctrl_type = "arb"
                    pre_arb = min(0, arb_year_offset(svc_years))
                    arb_first_salary = contract_salary
                else:
                    years_ctrl = contract_years_left
                    ctrl_type = "contract"
            else:
                years_ctrl = 3  # Default arb-eligible
                ctrl_type = "arb"

        # Get salary schedule from contract if available
        salaries: Optional[list[Optional[int]]] = None
        year_kinds: Optional[list[Optional[str]]] = None
        option_buyouts: Optional[list[int]] = None
        if arb_first_salary is not None:
            salaries = [arb_first_salary] + [None] * (years_ctrl - 1)
        if ctrl_type == "contract" and c is not None:
            sals: list[Optional[int]] = []
            for i in range(c.current_year + contract_skip, c.years):
                if i < len(c.salaries):
                    sals.append(c.salaries[i] or min_sal)
            if len(sals) >= years_ctrl:
                salaries = sals[:years_ctrl]
                year_kinds, option_buyouts = contract_option_years(c, years_ctrl, contract_skip)

        # Per-facet aging weights (spec: per-facet-aging-projection, P1). Derive
        # approximate facet run-shares from the stored grade-space components
        # (offensive_grade / baserunning_value / defensive_value, 20-80). Exact
        # run values aren't needed — only relative shares to weight the three
        # facet aging curves. Grade 50 ≈ league-average ≈ 0 marginal runs; the
        # spread above/below scales the contribution. Hitters only.
        facet_runs = None
        if bucket not in ("SP", "RP"):
            facet_runs = facet_runs_from_grades(
                p.get("offensive_grade"), p.get("baserunning_value"), p.get("defensive_value"))

        # Development pace (P3): map the player's current-run dev_speed z (computed
        # before evaluate in fv_calc) to a clamped growth-rate modifier. Bat-driven
        # development only; TIMING, not ceiling.
        dev_pace = 1.0
        if bucket not in ("SP", "RP") and pid in env.dev_pace_map:
            from statsplusplus.evaluation.facet_runs import dev_pace_from_z
            z, conf = env.dev_pace_map[pid]
            dev_pace = dev_pace_from_z(z, conf)

        dist, fv_pen = dists.get(pid, (None, 0.0))

        # What-if overrides (value pass only)
        if ov.composite is not None:
            composite = ov.composite
        if ov.ceiling is not None:
            ceiling = ov.ceiling
        if ov.age is not None:
            age = ov.age
        if ov.level is not None:
            level_str = ov.level
        if ov.bucket is not None:
            bucket = ov.bucket
        if ov.years_control is not None:
            years_ctrl = ov.years_control
        if ov.salaries is not None:
            salaries = list(ov.salaries) or None
            year_kinds = option_buyouts = None     # a what-if schedule is not the stored contract: every year guaranteed
        if ov.salary_retention and salaries:
            salaries = [max(0, int(s * (1 - ov.salary_retention))) if s is not None else None for s in salaries]
        if ov.stat_war is not None:
            sw = ov.stat_war
        if ov.career_pa is not None:
            pa = ov.career_pa
        if ov.career_ip is not None:
            ip = ov.career_ip
        if ov.established:
            fv_continuous, level_str, facet_runs, dev_pace, dist = 0.0, "MLB", None, 1.0, None
        if ov.fv_continuous is not None:
            fv_continuous, dist = float(ov.fv_continuous), None
        elif dist is not None and out_ctx is not None and bucket not in ("SP", "RP") and not inp.is_pitcher and (
                ov.age is not None or ov.level is not None or ov.bucket is not None):
            # The distribution follows an age / level / bucket what-if (same inputs as the FV grade).
            from statsplusplus.data.prospect_valuation import prospect_dist
            tool_only = p.get("ToolOnly")
            if tool_only is not None:
                dist = prospect_dist(out_ctx, tool_only, ceiling, age, level_str, bucket, pa, ip)
        elif dist is not None and inp.is_pitcher and bucket in ("SP", "RP") and (
                ov.age is not None or ov.bucket is not None):
            # A pitcher's distribution follows an age / role what-if (the depth chart re-prices a starter as a
            # reliever): rebuilt on the role's path table, so a reliever is priced at reliever WAR.
            dist = _pitcher_prospect_dist(ctx, env, inp, age=age, bucket=bucket) or dist

        # Established pitchers (pitcher evaluation step 7): spine WAR at the current ratings and per-tool development
        # instead of the composite -> WAR table. A composite what-if keeps the composite projection it asks for.
        pitcher_war = None
        if inp.is_pitcher and dist is None and bucket in ("SP", "RP") and ov.composite is None:
            pitcher_war = established_war_path(ctx, env, inp, int(age), bucket)

        try:
            cpv_kw: dict[str, Any] = dict(
                fv_continuous=fv_continuous,
                bucket=bucket,
                age=age,
                level=level_str,
                composite=composite,
                ceiling=ceiling,
                career_pa=pa,
                career_ip=ip,
                stat_war=sw,
                years_control=years_ctrl,
                salaries=salaries,
                year_kinds=year_kinds,
                option_buyouts=option_buyouts,
                pre_arb_years=pre_arb,
                season_shift=season_shift,
                year0_share=clock.remaining(p.get("team_id")) if clock is not None else 1.0,
                dpw=dpw,
                min_sal=min_sal,
                perpetual_arb=perpetual_arb,
                perp_model=perp_model,
                career_war_start=career_wars.get(pid, 0.0),
                weights=weights,
                facet_runs=facet_runs,
                dev_pace=dev_pace,
                development_rates=dev_ages["pitcher" if bucket in ("SP", "RP") else "hitter"],
            )
            if bucket not in ("SP", "RP"):
                # Item 1 (finalization STATUS 3ww): hitters' tool WAR on the anchor chain at the current tool ratings.
                _sw = chain_score_war(ctx, bucket)
                if _sw is not None:
                    cpv_kw["score_war"] = _sw
                    _to = inp.row.get("ToolOnly")
                    cpv_kw["tool_score"] = float(_to) if _to is not None else None
            cpv_kw["arb_fit"] = (pitcher_arb_fit_for(conn, ctx, env) if bucket in ("SP", "RP")
                                 else hitter_arb_fit_for(conn, ctx, env))
            # Prospects with an outcome distribution (hitters: outcome-distribution Phase 4b; pitchers: pitcher
            # evaluation step 5): surplus = expectation over the distribution's points, prospect dev / certainty /
            # option multipliers neutralized. Established players keep the legacy stack.
            # A pitcher prospect is priced from his distribution without the hitters' run-space calibration too (no
            # league WAR floor then): no FV -> WAR ladder for pitchers (step 8).
            if dist is not None and (out_ctx is not None or inp.is_pitcher) and (bucket in ("SP", "RP")) == inp.is_pitcher:
                result = expected_prospect_value(dist, out_ctx, penalty=fv_pen, **cpv_kw)
            else:
                result = compute_player_value(pitcher_war=pitcher_war, war_floor=war_floor, **cpv_kw)
        except Exception:
            errors += 1
            if errors <= _ERROR_LOG_LIMIT:
                logger.warning("value pass failed for player %s (no evaluation stored)", pid, exc_info=True)
            continue

        if year0_out is not None and result.get("year0_full_war") is not None:
            year0_out[pid] = float(result["year0_full_war"])
        first_season = int(base_year + (result.get("years_to_mlb") or 0))   # as the player page shows the ETA (a major leaguer after the season: the next one)
        results[pid] = PlayerEvaluation(
            player_id=pid, eval_date=env.game_date, name=p["Name"], bucket=bucket, age=age,
            level=level_str, team_id=p.get("team_id"), parent_team_id=p.get("parent_team_id"),
            composite=composite, ceiling=ceiling,
            fv=fv, fv_str=fv_str, fv_continuous=fv_continuous, risk=risk,
            tool_war=result["tool_war"], stat_war=result.get("stat_war"),
            stat_confidence=result["stat_confidence"], peak_war=result["peak_war"],
            surplus=result["surplus"], surplus_yr1=result["surplus_yr1"],
            years_control=years_ctrl, ctrl_type=ctrl_type,
            **_dist_cols(dist, bucket, war_floor, fv_from_peak_war, fv_continuous),
            outcome_points=_outcome_points(dist) if inp.is_pitcher and overrides is None else None,   # stored only
            outcome_view=_outcome_view(dist if dist is not None else env.display_dists.get(pid), bucket, war_floor,
                                       fv_from_peak_war, fv_continuous if dist is not None else None,
                                       env.outcome_details.get(pid))
            if overrides is None else None,
            path=[YearValue(year_index=i, season=first_season + i, age=row["player_age"], war=row["war"],
                            salary=row["salary"], value=row["market_value"], surplus=row["surplus"],
                            war_rate=row["war_rate"])
                  for i, row in enumerate(result.get("path", []))],
        )

    if errors:
        logger.warning("unified eval: %d players got no evaluation (value pass raised); first %d logged above",
                       errors, min(errors, _ERROR_LOG_LIMIT))
    logger.info(f"unified eval: {len(results)} players evaluated, {errors} errors")
    return results


def _outcome_view(dist: Any, bucket: str, war_floor: Any, fv_from_peak_war: Any,
                  fv_continuous: Optional[float], detail: Optional[dict[str, Any]] = None) -> Any:
    """The stored FV-chart / chip / Career Outcome panel view of a distribution (``evaluation.outcome_view``), else None.
    Upside is the same value as the stored ``fv_if_works`` (``_dist_cols``)."""
    if dist is None:
        return None
    from statsplusplus.evaluation.outcome_view import outcome_view
    from statsplusplus.evaluation.outcomes import hitter_outcome_probs
    upside = _dist_cols(dist, bucket, war_floor, fv_from_peak_war, fv_continuous)["fv_if_works"]
    assert upside is not None
    if detail is not None:
        # The ladder grade his scouted potentials add up to (the WAR of full closure), on the ladder FV reads.
        from statsplusplus.evaluation.fv import ABSOLUTE_LADDER_BUCKET
        ladder = ABSOLUTE_LADDER_BUCKET if bucket in ("SP", "RP") else bucket
        detail = dict(detail, pot_grade=round(float(fv_from_peak_war(detail["w1"], ladder, None, war_floor=war_floor)), 2))
    return outcome_view(dist, upside, hitter_outcome_probs(dist, bucket), detail)


def _outcome_points(dist: Any) -> Optional[tuple[float, float, tuple[float, ...]]]:
    """A pitcher prospect's stored outcome distribution: floor, ceiling and ``OUTCOME_POINTS_N`` mid-quantiles."""
    if dist is None:
        return None
    from statsplusplus.evaluation.constants import OUTCOME_POINTS_N
    n = OUTCOME_POINTS_N
    return (float(dist.floor_war), float(dist.ceiling_war), tuple(float(dist.quantile((k + 0.5) / n)) for k in range(n)))


def _dist_cols(dist: Any, bucket: str, war_floor: Any, fv_from_peak_war: Any,
               fv_continuous: Optional[float] = None) -> dict[str, Optional[float]]:
    """(fv_if_works, bust_pct, star_pct) for a prospect graded from an outcome distribution, else NULLs.

    fv_if_works is the Upper tail (R-C3, closed in finalization STATUS 3uu): the continuous ladder FV of the distribution's
    ``FV_IF_WORKS_QUANTILE`` (P90) peak WAR, floored at the player's ``fv_continuous``, so it never reads below FV. One
    definition for hitters and pitchers; pitchers read the one absolute ladder. The upside risk label is computed from it
    for display only (``presentation.upside_risk``). bust_pct and star_pct are percentages (0-100) of the same distribution.
    """
    if dist is None:
        return {"fv_if_works": None, "bust_pct": None, "star_pct": None}
    from statsplusplus.evaluation.constants import FV_IF_WORKS_QUANTILE
    from statsplusplus.evaluation.fv import ABSOLUTE_LADDER_BUCKET
    ladder = ABSOLUTE_LADDER_BUCKET if bucket in ("SP", "RP") else bucket
    iiw = fv_from_peak_war(dist.quantile(FV_IF_WORKS_QUANTILE), ladder, None, war_floor=war_floor)
    if fv_continuous is not None:
        iiw = max(iiw, float(fv_continuous))
    return {
        "fv_if_works": round(iiw, 2),
        "bust_pct": round(100.0 * dist.bust_prob, 1),
        "star_pct": round(100.0 * dist.star_prob, 1),
    }
