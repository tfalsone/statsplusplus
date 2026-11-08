"""League-wide FV and surplus calculation pipeline.

Prospects (non-MLB, age ≤ 24): FV → prospect_fv table
MLB players: surplus value → player_surplus table

This module orchestrates the batch evaluation of all players in a league.
It reads ratings from the DB, calls the evaluation functions from the package,
and writes results back.

Usage:
    python3 -m statsplusplus.data.fv_calc
    python3 scripts/fv_calc.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

# Level mappings
LEVEL_INT_KEY = {0: "draft", 2: "aaa", 3: "aa", 4: "a", 5: "a-short", 6: "usl", 8: "intl", 10: "draft", 11: "draft"}
LEVEL_INT_LABEL = {0: "Draft", 1: "MLB", 2: "AAA", 3: "AA", 4: "A", 5: "A-Short", 6: "Rookie", 8: "International", 10: "College", 11: "HS"}


def _is_draft_amateur(p: dict) -> bool:
    """True if this player is a draft-eligible amateur rather than an
    open-market free agent.

    In the pre-draft window OOTP presents the amateur draft pool with the exact
    same unsigned flags as a free agent (``free_agent=1``, ``team_id=0``,
    ``level=0``), so those alone cannot tell them apart. Two signals do, and
    both must hold:

      - ``draft_eligible = 1`` — the game flags the player as draft-eligible; and
      - ``pro_service_years`` is a real value (not blank/NULL) — the game is
        tracking his professional service, i.e. he is a current amateur. A
        retired/old free agent that still carries ``draft_eligible`` in a
        post-draft league has BLANK service and is correctly excluded.

    Validated across eMLB + PPL (pre-draft) and vMLB (post-draft): recalls the
    full draft-eligible class in the pre-draft leagues and admits none of the
    post-draft veteran-FA cohort.
    """
    if not p.get("draft_eligible"):
        return False
    psy = p.get("pro_service_years")
    return psy is not None and not (isinstance(psy, str) and psy.strip() == "")

RATINGS_SQL = """
    SELECT r.player_id AS ID,
           p.name AS Name, p.age AS Age, p.team_id, p.parent_team_id, p.organization_id, p.level, p.pos, p.role,
           p.free_agent AS free_agent,
           p.draft_eligible AS draft_eligible,
           p.pro_service_years AS pro_service_years,
           r.ovr AS Ovr, r.pot AS Pot,
           r.composite_score, r.ceiling_score, r.secondary_composite, r.tool_only_score AS ToolOnly,
           r.cntct AS Cntct, r.gap AS Gap, r.pow AS Pow, r.eye AS Eye, r.ks AS Ks,
           r.speed AS Speed, r.steal AS Steal,
           r.stf AS Stf, r.mov AS Mov, r.ctrl AS Ctrl, r.ctrl_r AS Ctrl_R, r.ctrl_l AS Ctrl_L,
           r.fst AS Fst, r.snk AS Snk, r.crv AS Crv, r.sld AS Sld, r.chg AS Chg,
           r.splt AS Splt, r.cutt AS Cutt, r.cir_chg AS CirChg, r.scr AS Scr,
           r.frk AS Frk, r.kncrv AS Kncrv, r.knbl AS Knbl, r.stm AS Stm, r.vel AS Vel,
           r.pot_stf AS PotStf, r.pot_mov AS PotMov, r.pot_ctrl AS PotCtrl,
           r.pot_fst AS PotFst, r.pot_snk AS PotSnk, r.pot_crv AS PotCrv,
           r.pot_sld AS PotSld, r.pot_chg AS PotChg, r.pot_splt AS PotSplt,
           r.pot_cutt AS PotCutt, r.pot_cir_chg AS PotCirChg, r.pot_scr AS PotScr,
           r.pot_frk AS PotFrk, r.pot_kncrv AS PotKncrv, r.pot_knbl AS PotKnbl,
           r.pot_cntct AS PotCntct, r.pot_gap AS PotGap, r.pot_pow AS PotPow,
           r.pot_eye AS PotEye, r.pot_ks AS PotKs,
           r.c AS C, r.ss AS SS, r.second_b AS "2B", r.third_b AS "3B",
           r.first_b AS "1B", r.lf AS LF, r.cf AS CF, r.rf AS RF,
           r.pot_c AS PotC, r.pot_ss AS PotSS, r.pot_second_b AS Pot2B,
           r.pot_third_b AS Pot3B, r.pot_first_b AS Pot1B,
           r.pot_lf AS PotLF, r.pot_cf AS PotCF, r.pot_rf AS PotRF,
           r.ofa AS OFA, r.ifa AS IFA, r.c_arm AS CArm, r.c_blk AS CBlk, r.c_frm AS CFrm,
           r.ifr AS IFR, r.ofr AS OFR, r.ife AS IFE, r.ofe AS OFE, r.tdp AS TDP,
           r.height AS Height,
           r.cntct_l AS Cntct_L, r.cntct_r AS Cntct_R,
           r.stf_l AS Stf_L, r.stf_r AS Stf_R,
           r.int_ AS Int, r.wrk_ethic AS WrkEthic, r.greed AS Greed,
           r.loy AS Loy, r.lead AS Lead, r.acc AS Acc,
           r.league_id AS LeagueId,
           r.offensive_grade, r.baserunning_value, r.defensive_value,
           r.durability_score, r.offensive_ceiling, r.true_ceiling
    FROM ratings r
    JOIN players p ON r.player_id = p.player_id
    WHERE r.snapshot_date = (
        SELECT MAX(r2.snapshot_date) FROM ratings r2 WHERE r2.player_id = r.player_id
    )
"""


def run(league_dir: Path | None = None) -> None:
    """Run the full FV/surplus calculation pipeline.

    Args:
        league_dir: Path to the league data directory. If None, resolves
            from the active league in app_config.json.
    """
    # Lazy imports to allow both package and legacy invocation
    import os
    _base = Path(__file__).resolve().parent.parent.parent.parent
    if str(_base / "scripts") not in sys.path:
        sys.path.insert(0, str(_base / "scripts"))

    from statsplusplus.data.db import get_connection as _get_conn, init_schema as _init_schema
    from statsplusplus.config.league_config import LeagueConfig
    from statsplusplus.utils.positions import assign_bucket, LEVEL_NORM_AGE
    from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
    from statsplusplus.config.league_config import dollars_per_war as _dpw_fn, league_minimum as _lm_fn
    from statsplusplus.evaluation.war import peak_war_from_score as peak_war_from_ovr, aging_mult
    from statsplusplus.evaluation.war import load_stat_history as _lsh_fn
    if league_dir is None:
        from statsplusplus.config.league_context import get_league_dir
        league_dir = get_league_dir()
    def load_stat_history(conn, game_date):
        return _lsh_fn(conn, game_date, dh_rule=cfg.settings.get("dh_rule", "Universal DH"))
    dollars_per_war = lambda: _dpw_fn(league_dir)
    league_minimum = lambda: _lm_fn(league_dir)
    from statsplusplus.evaluation.composite import compute_combined_value
    from statsplusplus.evaluation.fv import (
        compute_performance_adjusted_ceiling,
        compute_stat_risk_modifier,
    )
    from statsplusplus.data.milb import load_milb_averages, load_milb_stat_seasons

    conn = _get_conn(league_dir)
    _init_schema(league_dir)

    cfg = LeagueConfig(base_dir=league_dir)
    _scale = cfg.ratings_scale

    state_path = league_dir / "config" / "state.json"
    with open(state_path) as f:
        game_date = json.load(f)["game_date"]
    role_map = {str(k): v for k, v in cfg.role_map.items()}

    # Check use_custom_scores flag
    settings_path = league_dir / "config" / "league_settings.json"
    use_custom_scores = True
    if settings_path.exists():
        try:
            with open(settings_path) as f:
                settings = json.load(f)
            use_custom_scores = settings.get("use_custom_scores", True)
        except (json.JSONDecodeError, OSError):
            pass

    # Pre-load stat history for player value computation
    bat_hist, pit_hist, two_way = load_stat_history(conn, game_date)

    # Career service for rookie eligibility (130 AB / 50 IP)
    _career_ab = dict(conn.execute(
        "SELECT player_id, SUM(ab) FROM mlb_batting_stats WHERE split_id=1 GROUP BY player_id"
    ).fetchall())
    _career_ip = dict(conn.execute(
        "SELECT player_id, SUM(ip) FROM mlb_pitching_stats WHERE split_id=1 GROUP BY player_id"
    ).fetchall())

    _career_pa_fv = dict(conn.execute(
        "SELECT player_id, SUM(ab + COALESCE(bb,0) + COALESCE(hbp,0) + COALESCE(sf,0)) "
        "FROM mlb_batting_stats WHERE split_id=1 GROUP BY player_id"
    ).fetchall())

    # Load MiLB stat context
    _milb_averages = load_milb_averages(league_dir)
    _milb_discounts: dict = {}
    _milb_norm_ages: dict = {}
    _mw_path = league_dir / "config" / "model_weights.json"
    if _mw_path.exists():
        try:
            _mw_data = json.loads(_mw_path.read_text())
            _milb_discounts = _mw_data.get("MILB_LEVEL_DISCOUNTS", {})
            _milb_norm_ages = _mw_data.get("MILB_NORM_AGES", {})
        except (json.JSONDecodeError, OSError):
            pass

    rows = conn.execute(RATINGS_SQL).fetchall()

    # Filter to our league's organizations
    _our_tids = cfg.mlb_team_ids
    if _our_tids:
        rows = [r for r in rows if r["team_id"] in _our_tids
                or r["parent_team_id"] in _our_tids
                or r["organization_id"] in _our_tids
                or r["team_id"] == 0
                or (r["parent_team_id"] == 0 and str(r["level"] or "") != "1")]

    # Load COMPOSITE_TO_WAR tables
    _comp_war_tables: dict = {}
    if _mw_path.exists():
        with open(_mw_path) as _f:
            _mw = json.load(_f)
        _comp_war_tables = _mw.get("COMPOSITE_TO_WAR", _mw.get("OVR_TO_WAR", {}))

    from statsplusplus.evaluation.player_value import stat_confidence as _stat_conf
    prospect_rows: list[tuple] = []
    _dists: dict[int, tuple] = {}      # pid -> (hitter OutcomeDist, FV penalty points)
    _adjusted_ceilings: dict[int, int] = {}  # pid → PAC-adjusted ceiling

    for rat in rows:
        p = dict(rat)
        pid = p["ID"]
        age = p["Age"]
        level = p["level"]

        if use_custom_scores:
            if p.get("secondary_composite") is not None:
                primary = p.get("composite_score") or p.get("Ovr") or 0
                secondary = p.get("secondary_composite") or 0
                combined = compute_combined_value(primary, secondary)
                p["Ovr"] = combined
            else:
                p["Ovr"] = p.get("composite_score") or p.get("Ovr") or 0
            p["Pot"] = p.get("true_ceiling") or p.get("ceiling_score") or p.get("Pot") or 0
            if p.get("defensive_value") is not None:
                p["_defensive_value"] = p["defensive_value"]
            if p.get("offensive_grade") is not None:
                p["_offensive_grade"] = p["offensive_grade"]
            if p.get("offensive_ceiling") is not None:
                p["_offensive_ceiling"] = p["offensive_ceiling"]
        else:
            p["Ovr"] = p.get("Ovr") or 0
            p["Pot"] = p.get("Pot") or 0

        # Skip malformed ratings
        ovr_raw = p.get("Ovr", 0)
        if not isinstance(ovr_raw, (int, float)):
            try:
                p["Ovr"] = int(ovr_raw)
            except (ValueError, TypeError):
                continue

        role_str = role_map.get(str(p.get("role") or 0), "position_player")
        p["_role"] = role_str
        p["Pos"] = str(p.get("pos") or "")
        p["_is_pitcher"] = (p["Pos"] == "P" or role_str in ("starter", "reliever", "closer"))
        bucket = assign_bucket(p)
        p["_bucket"] = bucket
        p["_mlb_median"] = 50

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
        # See _is_draft_amateur for how an amateur is told from a veteran FA.
        if (p.get("free_agent") and (p.get("team_id") or 0) == 0
                and not _is_draft_amateur(p)):
            continue

        if int(level) == 1:
            # Rookie-eligible: compute FV grade
            # Rookie-eligible: compute FV if low service time
            if _career_ab.get(pid, 0) < 130 and _career_ip.get(pid, 0) < 50:
                p["_norm_age"] = LEVEL_NORM_AGE["aaa"]
                p["_level"] = "aaa"
                _apply_milb_context(p, conn, pid, _milb_averages, _milb_discounts, _milb_norm_ages, load_milb_stat_seasons)
                _adjusted_ceilings[pid] = int(p.get("Pot") or 0)
                p["_stat_confidence"] = _stat_conf(int(_career_pa_fv.get(pid) or 0), float(_career_ip.get(pid) or 0.0))
                fv_base, fv_risk = calc_fv(p, scale=_scale, league_dir=league_dir)
                if p.get("_outcome_dist") is not None:
                    _dists[pid] = (p["_outcome_dist"], float(p.get("_fv_penalty") or 0.0))
                fv_str = str(fv_base)
                if bucket == "RP":
                    p["_bucket"] = "SP"
                    raw_fv, _ = calc_fv(p, scale=_scale, league_dir=league_dir)
                    p["_bucket"] = bucket
                else:
                    raw_fv = fv_base
                fv_continuous = p.get("_fv_continuous", raw_fv)
                prospect_rows.append((
                    pid, game_date, fv_base, fv_str,
                    "MLB", bucket, 0, fv_risk, fv_continuous
                ))
        else:
            # Minor leaguer — compute FV if below rookie threshold
            if _career_ab.get(pid, 0) >= 130 or _career_ip.get(pid, 0) >= 50:
                continue
            level_key = LEVEL_INT_KEY.get(int(level))
            if not level_key:
                continue
            p["_norm_age"] = LEVEL_NORM_AGE[level_key]
            p["_level"] = level_key
            _apply_milb_context(p, conn, pid, _milb_averages, _milb_discounts, _milb_norm_ages, load_milb_stat_seasons)
            _adjusted_ceilings[pid] = int(p.get("Pot") or 0)
            p["_stat_confidence"] = _stat_conf(int(_career_pa_fv.get(pid) or 0), float(_career_ip.get(pid) or 0.0))
            fv_base, fv_risk = calc_fv(p, scale=_scale, league_dir=league_dir)
            if p.get("_outcome_dist") is not None:
                _dists[pid] = (p["_outcome_dist"], float(p.get("_fv_penalty") or 0.0))
            fv_str = str(fv_base)
            level_label = LEVEL_INT_LABEL.get(int(level), str(level))
            if bucket == "RP":
                p["_bucket"] = "SP"
                raw_fv, _ = calc_fv(p, scale=_scale, league_dir=league_dir)
                p["_bucket"] = bucket
            else:
                raw_fv = fv_base
            fv_continuous = p.get("_fv_continuous", raw_fv)
            prospect_rows.append((
                pid, game_date, fv_base, fv_str,
                level_label, bucket, 0, fv_risk, fv_continuous
            ))

    # Build FV lookup dict in memory (used by player value computation)
    # Format matches what _compute_and_store_player_values expects:
    # {pid: (player_id, fv, fv_str, fv_continuous, level, bucket, risk)}
    _fv_lookup: dict[int, tuple] = {}
    for row in prospect_rows:
        pid_r, _, fv_r, fv_str_r, level_r, bucket_r, _, risk_r, fv_cont_r = row
        _fv_lookup[pid_r] = (pid_r, fv_r, fv_str_r, fv_cont_r, level_r, bucket_r, risk_r)

    # Ensure legacy table schemas are up to date (for DBs from prior versions)
    # On first run after upgrade, these will be tables; _create_legacy_views
    # will DROP them and replace with views.
    try:
        _pf_cols = {r[1] for r in conn.execute("PRAGMA table_info(prospect_fv)").fetchall()}
        if _pf_cols:  # It's a table, not a view — add columns if missing
            if "risk" not in _pf_cols:
                conn.execute("ALTER TABLE prospect_fv ADD COLUMN risk TEXT")
            if "fv_continuous" not in _pf_cols:
                conn.execute("ALTER TABLE prospect_fv ADD COLUMN fv_continuous REAL")
    except Exception:
        pass

    # --- Compute player values (surplus) for all rated players ---
    _compute_and_store_player_values(
        conn, rows, game_date, role_map, use_custom_scores,
        _career_ab, _career_ip, bat_hist, pit_hist, two_way,
        cfg, league_dir, _adjusted_ceilings, _fv_lookup, _dists,
    )

    # --- Populate legacy tables from player_evaluation ---
    _create_legacy_views(conn, game_date)

    conn.commit()
    conn.close()

    print(f"fv_calc: {len(prospect_rows)} prospects evaluated — eval_date {game_date}")


def _apply_milb_context(
    p: dict,
    conn,
    pid: int,
    milb_averages: dict,
    milb_discounts: dict,
    milb_norm_ages: dict,
    load_fn,
) -> None:
    """Apply MiLB stat context (PAC and risk modifier) to a player dict in-place."""
    from statsplusplus.evaluation.fv import (
        compute_performance_adjusted_ceiling,
        compute_stat_risk_modifier,
    )

    if not milb_averages:
        return
    milb_s = load_fn(conn, pid, p["_is_pitcher"], milb_averages)
    if not milb_s:
        return

    disc_key = "pitcher" if p["_is_pitcher"] else "hitter"
    weighted_sum = 0.0
    total_w = 0.0
    for ms in milb_s[:3]:
        lv = str(ms.get("level", 0))
        disc = float(milb_discounts.get(disc_key, {}).get(lv, 0.0))
        if disc <= 0:
            continue
        pa = ms.get("pa", 0) if not p["_is_pitcher"] else ms.get("ip", 0) * 4.3
        w = pa * disc
        weighted_sum += ms["stat_2080"] * w
        total_w += w

    if total_w > 0:
        stat_2080 = weighted_sum / total_w
        eff_pa = total_w
        level_str = str(int(p.get("level", 2)))
        norm_age_lv = int(milb_norm_ages.get(level_str, p["_norm_age"]))
        tool_only = p.get("composite_score") or p.get("Ovr") or 0

        p["Pot"] = compute_performance_adjusted_ceiling(
            p["Pot"], stat_2080, p["Age"], norm_age_lv, eff_pa, tool_only
        )
        p["_stat_risk_modifier"] = compute_stat_risk_modifier(
            stat_2080, p["Age"], norm_age_lv, eff_pa, tool_only
        )


def _check_fv_tier_discrepancy(p: dict, fv_base: int, fv_risk: str) -> None:
    """Log a warning when the component-based defensive bonus produces an FV
    grade differing from the old defensive_score() path by more than one FV
    tier (5 FV points). Only runs when ``_defensive_value`` was used."""
    if p.get("_defensive_value") is None:
        return
    from statsplusplus.evaluation.fv import calc_fv_from_dict as calc_fv
    p_old = dict(p)
    del p_old["_defensive_value"]
    fv_old, _ = calc_fv(p_old)

    if abs(fv_base - fv_old) > 5:
        logger.warning(
            "FV tier discrepancy for player %s: component-based=%d, "
            "raw-tool-based=%d (defensive_value=%s)",
            p.get("ID", "?"), fv_base, fv_old, p["_defensive_value"],
        )


def _create_legacy_views(conn, game_date: str) -> None:
    """Create prospect_fv and player_surplus as views on player_evaluation.

    These views provide backward compatibility with all existing web queries
    and CLI tools that reference the legacy table names and column names.
    """
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM player_evaluation WHERE eval_date=?", (game_date,)
        ).fetchone()[0]
        if count == 0:
            return
    except Exception:
        return

    # Drop old views or tables (handles both upgrade and re-run scenarios)
    # SQLite requires matching DROP type, so check what exists first.
    for name in ("prospect_fv", "player_surplus"):
        obj_type = conn.execute(
            "SELECT type FROM sqlite_master WHERE name=?", (name,)
        ).fetchone()
        if obj_type:
            conn.execute(f"DROP {obj_type[0].upper()} IF EXISTS {name}")

    conn.execute("""
        CREATE VIEW prospect_fv AS
        SELECT player_id, eval_date, fv, fv_str, level, bucket,
               surplus AS prospect_surplus, risk, fv_continuous,
               fv_if_works, bust_pct, star_pct
        FROM player_evaluation
        WHERE stat_confidence < 0.5
        AND fv IS NOT NULL
        AND age <= 25
    """)

    conn.execute("""
        CREATE VIEW player_surplus AS
        SELECT player_id, eval_date, name, bucket, age,
               composite AS ovr, fv, fv_str, surplus, surplus_yr1,
               level, team_id, parent_team_id
        FROM player_evaluation
        WHERE level = 'MLB'
    """)

    pf_count = conn.execute("SELECT COUNT(*) FROM prospect_fv").fetchone()[0]
    ps_count = conn.execute("SELECT COUNT(*) FROM player_surplus").fetchone()[0]
    logger.info(f"legacy views: {pf_count} prospect_fv, {ps_count} player_surplus")


def _compute_and_store_player_values(
    conn,
    rows: list,
    game_date: str,
    role_map: dict,
    use_custom_scores: bool,
    career_ab: dict,
    career_ip: dict,
    bat_hist: dict,
    pit_hist: dict,
    two_way: set,
    cfg,
    league_dir,
    adjusted_ceilings: dict[int, int] | None = None,
    prospect_fv_data: dict[int, tuple] | None = None,
    outcome_dists: dict | None = None,
) -> None:
    """Compute surplus values for all rated players and store in player_evaluation.

    Iterates all players with ratings, computes their trade surplus value using
    the player_value model, and writes results to the player_evaluation table.

    Args:
        prospect_fv_data: Pre-computed FV grades from the FV loop, keyed by player_id.
            Format: {pid: (pid, fv, fv_str, fv_continuous, level, bucket, risk)}
    """
    from statsplusplus.evaluation.player_value import compute_player_value
    from statsplusplus.evaluation.surplus import fv_from_peak_war
    from statsplusplus.data.prospect_valuation import (
        expected_prospect_value, facet_runs_from_grades, outcome_context,
    )
    from statsplusplus.evaluation.war import stat_peak_war
    from statsplusplus.evaluation.constants import load_model_weights
    from statsplusplus.config.league_config import dollars_per_war, league_minimum

    # Prior-run dev_speed z/confidence for the development-pace projection (P3).
    _dev_pace_map: dict = {}
    try:
        _conf_w = {"High": 1.0, "Medium": 0.6, "Low": 0.3}
        for _r in conn.execute("SELECT player_id, z, confidence FROM dev_speed WHERE available=1"):
            if _r[1] is not None:
                _dev_pace_map[_r[0]] = (_r[1], _conf_w.get(_r[2], 0.3))
    except Exception:
        _dev_pace_map = {}
    from statsplusplus.utils.positions import assign_bucket
    from pathlib import Path

    try:
        weights = load_model_weights(league_dir)
        dpw = dollars_per_war(league_dir)
        min_sal = league_minimum(league_dir)
        perpetual_arb = cfg.perpetual_arb
    except Exception as e:
        logger.warning(f"unified eval: failed to load config: {e}")
        return

    # Load career PA (AB + BB + HBP + SF)
    career_pa: dict[int, int] = {}
    try:
        for r in conn.execute(
            "SELECT player_id, SUM(ab + COALESCE(bb,0) + COALESCE(hbp,0) + COALESCE(sf,0)) "
            "FROM mlb_batting_stats WHERE split_id=1 GROUP BY player_id"
        ).fetchall():
            career_pa[r[0]] = int(r[1] or 0)
    except Exception:
        pass

    # Career IP (already available from outer scope but recompute for IP specifically)
    career_ip_totals: dict[int, float] = {}
    try:
        for r in conn.execute(
            "SELECT player_id, SUM(ip) FROM mlb_pitching_stats WHERE split_id=1 GROUP BY player_id"
        ).fetchall():
            career_ip_totals[r[0]] = float(r[1] or 0)
    except Exception:
        pass

    _out_ctx = outcome_context(Path(league_dir), weights)
    _war_floor = _out_ctx.war_floor if _out_ctx is not None else None

    # Use provided FV lookup (or empty dict if not available)
    if prospect_fv_data is None:
        prospect_fv_data = {}

    # Ensure table exists
    conn.execute("""CREATE TABLE IF NOT EXISTS player_evaluation (
        player_id INTEGER, eval_date TEXT, name TEXT, bucket TEXT,
        age INTEGER, level TEXT, team_id INTEGER, parent_team_id INTEGER,
        composite INTEGER, ceiling INTEGER,
        fv INTEGER, fv_str TEXT, fv_continuous REAL, risk TEXT,
        tool_war REAL, stat_war REAL, stat_confidence REAL, peak_war REAL,
        surplus INTEGER, surplus_yr1 INTEGER, years_control INTEGER, ctrl_type TEXT,
        fv_if_works REAL, bust_pct REAL, star_pct REAL,
        PRIMARY KEY (player_id, eval_date))""")
    conn.execute("DELETE FROM player_evaluation")

    eval_rows: list[tuple] = []
    _dev_bucket: dict[int, tuple] = {}   # pid -> (bucket, age) for the dev-speed pass
    errors = 0

    for rat in rows:
        p = dict(rat)
        pid = p["ID"]
        age = p["Age"]
        level = p["level"]

        if level is None or str(level) in ("7", "8"):
            continue

        # Resolve composite/ceiling
        if use_custom_scores:
            composite = p.get("composite_score") or p.get("Ovr") or 0
            ceiling = p.get("true_ceiling") or p.get("ceiling_score") or p.get("Pot") or 0
        else:
            composite = p.get("Ovr") or 0
            ceiling = p.get("Pot") or 0

        # Use PAC-adjusted ceiling when available (from the prospect pipeline)
        if adjusted_ceilings and pid in adjusted_ceilings:
            ceiling = adjusted_ceilings[pid]

        # Ceiling can never be below the composite — the composite reflects
        # realized/current ability (incl. observed stat blend), which is always a
        # valid floor for the peak. PAC and the tool-projected ceiling are both
        # computed without the observed-stat blend, so an over-performer's blended
        # composite can exceed them; floor here as the final guarantee.
        if composite and ceiling and ceiling < composite:
            ceiling = composite

        if not composite or not ceiling:
            continue

        # Determine bucket
        role_str = role_map.get(str(p.get("role") or 0), "position_player")
        p["_role"] = role_str
        p["Pos"] = str(p.get("pos") or "")
        p["_is_pitcher"] = (p["Pos"] == "P" or role_str in ("starter", "reliever", "closer"))
        bucket = assign_bucket(p)

        # Level string
        level_int = int(level)
        level_str = LEVEL_INT_LABEL.get(level_int, "MLB") if level_int != 1 else "MLB"

        # FV data
        pf = prospect_fv_data.get(pid)
        if pf:
            fv = pf[1]
            fv_str = pf[2]
            fv_continuous = pf[3] or float(pf[1])
            risk = pf[6]
            # Use prospect_fv's bucket (which may differ from raw assignment)
            bucket = pf[5] or bucket
            # RP FV cap: fv_continuous for RPs may be the uncapped SP-based value
            # (fv_calc computes SP-based FV for surplus interpolation). Cap it here
            # to prevent RPs from appearing with inflated FV in rankings.
            # Real baseball caps RP prospect FV at 50 (elite closer ceiling).
            if bucket == "RP":
                fv_continuous = min(fv_continuous, 50.0)
                fv = min(fv, 50)
                fv_str = str(fv)
        else:
            # Established player without prospect FV — no FV grade needed.
            # Surplus is driven by stat_war at high stat_confidence.
            fv_continuous = 0.0
            fv = None
            fv_str = None
            risk = None

        # Career stats
        pa = career_pa.get(pid, 0)
        ip = career_ip_totals.get(pid, 0.0)

        # Stat peak WAR
        sw = stat_peak_war(pid, bucket, bat_hist, pit_hist, two_way=two_way)

        # Estimate control period
        ab = career_ab.get(pid, 0) or 0
        ip_career = career_ip.get(pid, 0) or 0
        if (p.get("free_agent") and (p.get("team_id") or 0) == 0
                and not _is_draft_amateur(p)):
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
        elif ab < 130 and ip_career < 50:
            years_ctrl = 6
            ctrl_type = "pre-arb"
        else:
            # Check contract
            c_row = conn.execute(
                "SELECT years, current_year, salary_0 FROM contracts WHERE player_id=?", (pid,)
            ).fetchone()
            if c_row and c_row[0]:
                contract_years_left = max(1, c_row[0] - (c_row[1] or 0))
                contract_salary = c_row[2] or 0
                # If it's a 1-year deal at min salary, player is likely pre-arb
                # Use service time to estimate true control
                if contract_years_left == 1 and contract_salary <= min_sal * 1.1:
                    from statsplusplus.evaluation.arb import service_time as _svc
                    svc_years = _svc(conn, pid).completed_years
                    if svc_years < 3:
                        years_ctrl = max(1, 6 - svc_years)
                        ctrl_type = "pre-arb"
                    elif svc_years < 6:
                        years_ctrl = max(1, 6 - svc_years)
                        ctrl_type = "arb"
                    else:
                        years_ctrl = 1
                        ctrl_type = "contract"
                else:
                    years_ctrl = contract_years_left
                    ctrl_type = "contract"
            else:
                years_ctrl = 3  # Default arb-eligible
                ctrl_type = "arb"

        # Get salary schedule from contract if available
        salaries = None
        if ctrl_type == "contract":
            c_full = conn.execute("SELECT * FROM contracts WHERE player_id=?", (pid,)).fetchone()
            if c_full:
                sals = []
                start = c_full["current_year"] or 0
                for i in range(start, c_full["years"]):
                    key = f"salary_{i}"
                    if key in c_full.keys():
                        sals.append(c_full[key] or min_sal)
                if len(sals) >= years_ctrl:
                    salaries = sals[:years_ctrl]

        # Per-facet aging weights (spec: per-facet-aging-projection, P1). Derive
        # approximate facet run-shares from the stored grade-space components
        # (offensive_grade / baserunning_value / defensive_value, 20-80). Exact
        # run values aren't needed — only relative shares to weight the three
        # facet aging curves. Grade 50 ≈ league-average ≈ 0 marginal runs; the
        # spread above/below scales the contribution. Hitters only.
        _facet_runs = None
        if bucket not in ("SP", "RP"):
            _facet_runs = facet_runs_from_grades(
                p.get("offensive_grade"), p.get("baserunning_value"), p.get("defensive_value"))

        # Development pace (P3): map the player's prior dev_speed z to a clamped
        # growth-rate modifier. Bat-driven development only; TIMING, not ceiling.
        _dev_pace = 1.0
        if bucket not in ("SP", "RP") and pid in _dev_pace_map:
            from statsplusplus.evaluation.facet_runs import dev_pace_from_z
            _z, _conf = _dev_pace_map[pid]
            _dev_pace = dev_pace_from_z(_z, _conf)

        dist, fv_pen = (outcome_dists or {}).get(pid, (None, 0.0))
        try:
            _cpv_kw: dict = dict(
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
                dpw=dpw,
                min_sal=min_sal,
                perpetual_arb=perpetual_arb,
                weights=weights,
                facet_runs=_facet_runs,
                dev_pace=_dev_pace,
            )
            # Hitters with an outcome distribution (outcome-distribution Phase 4b):
            # surplus = expectation over the distribution's points, prospect
            # dev / certainty / option multipliers neutralized. Everyone else
            # (pitchers, established players) keeps the legacy stack.
            if dist is not None and bucket not in ("SP", "RP") and _out_ctx is not None:
                result = expected_prospect_value(dist, _out_ctx, penalty=fv_pen, **_cpv_kw)
            else:
                result = compute_player_value(**_cpv_kw)
        except Exception:
            errors += 1
            continue

        eval_rows.append((
            pid, game_date, p["Name"], bucket, age, level_str,
            p.get("team_id"), p.get("parent_team_id"),
            composite, ceiling,
            fv, fv_str, fv_continuous, risk,
            result["tool_war"], result.get("stat_war"),
            result["stat_confidence"], result["peak_war"],
            result["surplus"], result["surplus_yr1"],
            years_ctrl, ctrl_type,
            *_dist_cols(dist, bucket, _war_floor, fv_from_peak_war),
        ))
        _dev_bucket[pid] = (bucket, age)

    if eval_rows:
        conn.executemany(
            "INSERT OR REPLACE INTO player_evaluation VALUES "
            "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            eval_rows,
        )

    logger.info(f"unified eval: {len(eval_rows)} players written, {errors} errors")

    try:
        _compute_dev_speed_pass(conn, game_date, _dev_bucket)
    except Exception as e:
        logger.warning(f"dev-speed pass failed (non-fatal): {e}")

    conn.commit()


def _dist_cols(dist, bucket, war_floor, fv_from_peak_war) -> tuple:
    """(fv_if_works, bust_pct, star_pct) for a hitter prospect, else NULLs.

    fv_if_works is the continuous ladder FV of the non-bust median; bust_pct and
    star_pct are percentages (0-100) of the same distribution.
    """
    if dist is None or bucket in ("SP", "RP"):
        return (None, None, None)
    return (
        round(fv_from_peak_war(dist.nonbust_median_war, bucket, None, war_floor=war_floor), 2),
        round(100.0 * dist.bust_prob, 1),
        round(100.0 * dist.star_prob, 1),
    )


def _compute_dev_speed_pass(conn, game_date: str, bucket_map: dict) -> None:
    """Compute + store the development-speed metric for all players.

    Loads longitudinal ratings_history, builds a per (bucket, age-band) baseline
    from the full population, computes each player's trailing-window dev-speed,
    and writes the `dev_speed` table. Buckets come from bucket_map (canonical
    assign_bucket, computed in the main loop). See dev_speed.py + the spec.
    """
    from collections import defaultdict
    from statsplusplus.evaluation import dev_speed as ds

    # trailing-window cutoff (string compare on YYYY-MM-DD)
    latest = conn.execute(
        "SELECT MAX(snapshot_date) FROM ratings_history WHERE composite_score IS NOT NULL"
    ).fetchone()[0]
    if not latest:
        logger.info("dev-speed: no ratings_history — skipped")
        return
    ly, lm, _ = map(int, latest.split("-"))
    sy, sm = ly - (ds.WINDOW_MONTHS // 12), lm - (ds.WINDOW_MONTHS % 12)
    if sm <= 0:
        sm += 12; sy -= 1
    cutoff = f"{sy:04d}-{sm:02d}-01"

    rows = conn.execute("""
        SELECT h.player_id, h.snapshot_date, h.composite_score, h.ceiling_score,
               h.ovr, h.pot, h.offensive_grade, h.defensive_value, p.age
        FROM ratings_history h JOIN players p ON p.player_id = h.player_id
        WHERE h.composite_score IS NOT NULL AND h.composite_score > 0
        ORDER BY h.player_id, h.snapshot_date
    """).fetchall()
    by_player: dict[int, list] = defaultdict(list)
    age_of: dict[int, int] = {}
    for r in rows:
        d = {"snapshot_date": r["snapshot_date"], "composite_score": r["composite_score"],
             "ceiling_score": r["ceiling_score"],
             "ovr": r["ovr"], "pot": r["pot"],
             "offensive_grade": r["offensive_grade"], "defensive_value": r["defensive_value"]}
        by_player[r["player_id"]].append(d)
        age_of[r["player_id"]] = r["age"]

    # acc + recent playing time (last 2 game-years)
    acc_of = dict(conn.execute("SELECT player_id, acc FROM latest_ratings").fetchall())
    yr = conn.execute("SELECT MAX(year) FROM batting_stats").fetchone()[0] or 0
    pa_of = dict(conn.execute(
        "SELECT player_id, SUM(pa) FROM batting_stats WHERE split_id=1 AND year>=? GROUP BY player_id",
        (yr - 1,)).fetchall())
    ip_of = dict(conn.execute(
        "SELECT player_id, SUM(outs)/3.0 FROM pitching_stats WHERE split_id=1 AND year>=? GROUP BY player_id",
        (yr - 1,)).fetchall())

    # Build the window per player + records for the baseline.
    windows: dict[int, list] = {}
    records = []
    for pid, snaps in by_player.items():
        win = [s for s in snaps if s["snapshot_date"] >= cutoff]
        if len(win) < ds.MIN_SNAPSHOTS:
            win = snaps
        if len(win) < ds.MIN_SNAPSHOTS:
            continue
        bucket = bucket_map.get(pid, (None,))[0]
        if bucket is None:
            continue
        age = age_of[pid]
        windows[pid] = win
        first, last = win[0], win[-1]
        yrs = ds._years_between(first["snapshot_date"], last["snapshot_date"])
        if yrs * 365.25 < ds.MIN_WINDOW_DAYS:
            continue
        d_comp = (last["composite_score"] - first["composite_score"]) / yrs
        d_off, _, _ = ds.component_delta(win, "offensive_grade")
        records.append({"age": age, "bucket": bucket, "band": ds.age_band(age),
                        "annual_comp": d_comp, "annual_off": d_off})

    baseline = ds.build_baseline(records)

    out_rows = []
    for pid, win in windows.items():
        bucket, age = bucket_map[pid]
        is_pit = bucket in ("SP", "RP")
        pt = (ip_of.get(pid, 0) if is_pit else pa_of.get(pid, 0)) or 0
        res = ds.compute_dev_speed(
            bucket=bucket, age=age, window=win, baseline=baseline,
            acc=acc_of.get(pid), playing_time=pt)
        if res is None:
            continue
        out_rows.append((
            pid, game_date, 1 if res["available"] else 0, res["z"], res["signal"],
            res["label"], res["css_class"], res["note"], res["gap"], res["d_ovr"],
            res["d_pot"], res["confidence"], res["annual_move"], res["peer_mean"],
            res["peer_sd"], res["peer_n"], res["comp_first"], res["comp_last"],
            res["off_first"], res["off_last"], res["def_first"], res["def_last"],
            res["window_years"], res["n_snaps"],
        ))

    conn.execute("DELETE FROM dev_speed")
    if out_rows:
        conn.executemany(
            "INSERT OR REPLACE INTO dev_speed VALUES "
            "(" + ",".join("?" * 24) + ")", out_rows)
    n_avail = sum(1 for r in out_rows if r[2] == 1)
    logger.info(f"dev-speed: {len(out_rows)} computed, {n_avail} reportable, "
                f"{sum(len(v) for v in baseline.values())} baseline cells")


def main() -> None:
    """CLI entry point."""
    run()


if __name__ == "__main__":
    main()
