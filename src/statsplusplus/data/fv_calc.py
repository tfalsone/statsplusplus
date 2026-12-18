"""League-wide FV and surplus calculation pipeline.

Prospects (non-MLB, age ≤ 24): FV → prospect_fv table
MLB players: surplus value → player_surplus table

This module orchestrates the batch evaluation of all players in a league.
It reads ratings from the DB, calls the evaluation functions from the package,
and writes results back.

Usage:
    python3 -m statsplusplus.data.fv_calc
"""

from __future__ import annotations

import logging
from pathlib import Path

from statsplusplus.utils.fileio import atomic_write_text

logger = logging.getLogger(__name__)


def run(league_dir: Path | None = None) -> None:
    """Run the full FV/surplus calculation pipeline.

    Evaluates every player through ``evaluation.service.evaluate`` and stores the
    results (``player_evaluation``, ``player_value_path``, ``dev_speed``).

    Args:
        league_dir: Path to the league data directory. If None, resolves
            from the active league in app_config.json.
    """
    from dataclasses import replace
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data.db import get_connection as _get_conn, init_schema as _init_schema
    from statsplusplus.data.evaluation_run import in_league_organizations, load_dev_pace_map
    from statsplusplus.data.player_inputs import load_player_inputs
    from statsplusplus.evaluation.service import build_env, evaluate
    if league_dir is None:
        from statsplusplus.config.league_context import get_league_dir
        league_dir = get_league_dir()

    conn = _get_conn(league_dir)
    _init_schema(league_dir)
    ctx = load_evaluation_context(league_dir)
    env = build_env(conn, ctx)

    # Compute current-run dev_speed BEFORE evaluation inside an explicit outer
    # transaction so development-pace projections (P3) read this refresh's
    # ratings_history immediately (#19) while keeping dev_speed and
    # player_evaluation atomic: if evaluate() raises or returns empty on a DB
    # with stored evaluations, dev_speed rolls back instead of committing early.
    pre_inputs = load_player_inputs(
        conn, env.role_map, None, with_history=False,
        use_custom_scores=env.use_custom_scores, ratings_scale=ctx.ratings_scale,
    )
    tids = env.cfg.mlb_team_ids
    pre_inputs = [
        i for i in pre_inputs
        if i.level is not None and str(i.level) not in ("7", "8")
        and (not tids or in_league_organizations(i.row, tids))
    ]
    market: dict = {}
    try:
        if not conn.in_transaction:
            conn.execute("BEGIN")
        if pre_inputs:
            _run_dev_speed_savepoint(conn, env.game_date, {i.player_id: (i.bucket, i.age) for i in pre_inputs})
            env = replace(env, dev_pace_map=load_dev_pace_map(conn))

        evaluations = evaluate(conn, None, ctx, env=env, market=market)
        if not evaluations and conn.execute("SELECT COUNT(*) FROM player_evaluation").fetchone()[0]:
            logger.error("fv_calc produced no evaluations for a league that has stored ones: the stored rows are kept")
            conn.rollback()
            return
        _store_market_rate(league_dir, market)
        _store_evaluations(conn, evaluations, env.game_date)
        _store_arb_fits(conn, ctx, env)
        _create_legacy_views(conn, env.game_date)
        conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()

    n_prospects = sum(1 for e in evaluations.values() if e.fv is not None)
    print(f"fv_calc: {n_prospects} prospects evaluated — eval_date {env.game_date}")


def _store_market_rate(league_dir, market: dict) -> None:
    """Write the run's market $/WAR and its note to ``config/league_averages.json`` (the one place every reader takes it
    from). Nothing is written when the run found no market contracts with a projection (the seed stays)."""
    import json
    if "dollar_per_war" not in market:
        return
    path = league_dir / "config" / "league_averages.json"
    averages = json.loads(path.read_text()) if path.exists() else {}
    averages["dollar_per_war"] = int(market["dollar_per_war"])
    averages["dollar_per_war_note"] = market["dollar_per_war_note"]
    atomic_write_text(path, json.dumps(averages, indent=2))


def _store_arb_fits(conn, ctx, env) -> None:
    """Replace ``arb_fit`` with the run's pitcher and hitter arbitration fits (none in a perpetual-arbitration league)."""
    from statsplusplus.data.evaluation_run import hitter_arb_fit_for, pitcher_arb_fit_for
    conn.execute("""CREATE TABLE IF NOT EXISTS arb_fit (
        kind TEXT PRIMARY KEY, eval_date TEXT, a REAL, b REAL, c REAL, n INTEGER, w REAL, smear_sp REAL, smear_rp REAL)""")
    conn.execute("DELETE FROM arb_fit")
    for kind, fit in (("pitcher", pitcher_arb_fit_for(conn, ctx, env)), ("hitter", hitter_arb_fit_for(conn, ctx, env))):
        if fit is not None:
            conn.execute("INSERT INTO arb_fit VALUES (?,?,?,?,?,?,?,?,?)",
                         (kind, env.game_date, fit.a, fit.b, fit.c, fit.n, fit.w, fit.smear_sp, fit.smear_rp))
    conn.commit()


# Column order of each stored row (``PlayerEvaluation.to_row`` + model_epoch, ``path_rows``, ``outcome_row``,
# ``outcome_view_row``); the inserts name them.
_EVAL_COLS = ("player_id", "eval_date", "name", "bucket", "age", "level", "team_id", "parent_team_id",
              "composite", "ceiling", "fv", "fv_str", "fv_continuous", "risk",
              "tool_war", "stat_war", "stat_confidence", "peak_war", "surplus", "surplus_yr1",
              "years_control", "ctrl_type", "fv_if_works", "bust_pct", "star_pct", "model_epoch")
_PATH_COLS = ("player_id", "eval_date", "year_index", "season", "age", "war", "salary", "value", "surplus",
              "war_rate")
_POINTS_COLS = ("player_id", "eval_date", "floor_war", "ceiling_war", "points")
_VIEW_COLS = ("player_id", "eval_date", "model_epoch", "p_bust", "p40", "p45", "p50", "p55", "p60", "p65",
              "run_first", "run_last", "run_share", "most_likely", "p25_war", "p75_war", "p90_war", "upside", "panel",
              "detail")


def _insert_sql(table: str, cols: tuple[str, ...]) -> str:
    return f"INSERT OR REPLACE INTO {table} ({', '.join(cols)}) VALUES ({','.join('?' * len(cols))})"


def _run_dev_speed_savepoint(conn, game_date: str, bucket_map: dict) -> None:
    """Run ``_compute_dev_speed_pass`` inside a SAVEPOINT so a failure leaves prior rows intact."""
    conn.execute("SAVEPOINT dev_speed_pass")
    try:
        _compute_dev_speed_pass(conn, game_date, bucket_map)
    except Exception as e:
        conn.execute("ROLLBACK TO dev_speed_pass")
        logger.warning(f"dev-speed pass failed (non-fatal, dev_speed left as it was): {e}")
    finally:
        conn.execute("RELEASE dev_speed_pass")


def _store_evaluations(conn, evaluations: dict, game_date: str) -> None:
    """Replace ``player_evaluation`` and ``player_value_path`` with ``evaluations``. Every row is
    stamped with ``MODEL_EPOCH``."""
    from statsplusplus.evaluation.constants import MODEL_EPOCH
    conn.execute("""CREATE TABLE IF NOT EXISTS player_evaluation (
        player_id INTEGER, eval_date TEXT, name TEXT, bucket TEXT,
        age INTEGER, level TEXT, team_id INTEGER, parent_team_id INTEGER,
        composite INTEGER, ceiling INTEGER,
        fv INTEGER, fv_str TEXT, fv_continuous REAL, risk TEXT,
        tool_war REAL, stat_war REAL, stat_confidence REAL, peak_war REAL,
        surplus INTEGER, surplus_yr1 INTEGER, years_control INTEGER, ctrl_type TEXT,
        fv_if_works REAL, bust_pct REAL, star_pct REAL, model_epoch INTEGER,
        PRIMARY KEY (player_id, eval_date))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS player_outcome_points (
        player_id INTEGER, eval_date TEXT, floor_war REAL, ceiling_war REAL, points TEXT,
        PRIMARY KEY (player_id, eval_date))""")
    if not evaluations and conn.execute("SELECT COUNT(*) FROM player_evaluation").fetchone()[0]:
        logger.error("fv_calc produced no evaluations for a league that has stored ones: the stored rows are kept")
        return
    conn.execute("DELETE FROM player_evaluation")
    conn.execute("DELETE FROM player_value_path")
    conn.execute("""CREATE TABLE IF NOT EXISTS player_outcome_view (
        player_id INTEGER, eval_date TEXT, model_epoch INTEGER,
        p_bust REAL, p40 REAL, p45 REAL, p50 REAL, p55 REAL, p60 REAL, p65 REAL,
        run_first INTEGER, run_last INTEGER, run_share REAL, most_likely INTEGER,
        p25_war REAL, p75_war REAL, p90_war REAL, upside REAL, panel TEXT, detail TEXT,
        PRIMARY KEY (player_id, eval_date))""")
    if "detail" not in {r[1] for r in conn.execute("PRAGMA table_info(player_outcome_view)")}:
        conn.execute("ALTER TABLE player_outcome_view ADD COLUMN detail TEXT")   # §6z (db.init_schema migrates too)
    conn.execute("DELETE FROM player_outcome_points")
    conn.execute("DELETE FROM player_outcome_view")
    if evaluations:
        # Named columns (main f38bd0c): a DB that another version extended with extra columns stays writable; the
        # columns this version adds to an older DB come from db.init_schema's migrations.
        for table, cols, rows in (
            ("player_evaluation", _EVAL_COLS, [e.to_row() + (MODEL_EPOCH,) for e in evaluations.values()]),
            ("player_value_path", _PATH_COLS, [row for e in evaluations.values() for row in e.path_rows()]),
            ("player_outcome_points", _POINTS_COLS,
             [r for r in (e.outcome_row() for e in evaluations.values()) if r is not None]),
            ("player_outcome_view", _VIEW_COLS,
             [r for r in (e.outcome_view_row(MODEL_EPOCH) for e in evaluations.values()) if r is not None]),
        ):
            conn.executemany(_insert_sql(table, cols), rows)

    conn.commit()


def _create_legacy_views(conn, game_date: str) -> None:
    """Create prospect_fv and player_surplus as views on player_evaluation.

    These views provide backward compatibility with all existing web queries
    and CLI tools that reference the legacy table names and column names.
    Their column lists must match the definitions in ``db.SCHEMA`` (``init_schema``
    recreates them there); ``tests/test_fv_calc_views.py`` checks it.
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
               fv_if_works, bust_pct, star_pct, peak_war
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


def _compute_dev_speed_pass(conn, game_date: str, bucket_map: dict) -> None:
    """Compute + store the development-speed metric for all players.

    Loads longitudinal ratings_history, builds a per (bucket, age-band) baseline
    from the full population, computes each player's trailing-window dev-speed,
    and writes the `dev_speed` table. Buckets come from bucket_map (canonical
    assign_bucket / pitcher_role from PlayerInputs, computed before evaluate()).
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

    hist_cols = {r[1] for r in conn.execute("PRAGMA table_info(ratings_history)").fetchall()}
    has_epoch = "model_epoch" in hist_cols
    epoch_expr = "COALESCE(h.model_epoch, 0) AS model_epoch" if has_epoch else "0 AS model_epoch"
    rows = conn.execute(f"""
        SELECT h.player_id, h.snapshot_date, h.composite_score, h.ceiling_score,
               h.ovr, h.pot, h.offensive_grade, h.defensive_value, p.age,
               {epoch_expr}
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
             "offensive_grade": r["offensive_grade"], "defensive_value": r["defensive_value"],
             "model_epoch": r["model_epoch"]}
        by_player[r["player_id"]].append(d)
        age_of[r["player_id"]] = r["age"]

    # Gate each player's dev_speed history to their latest snapshot's model_epoch
    # so model-basis changes are never scored as player development/regression (#17).
    if has_epoch:
        from statsplusplus.evaluation.history import entry_epoch, same_epoch
        for pid, snaps in by_player.items():
            cur_epoch = entry_epoch(snaps[-1])
            by_player[pid] = same_epoch(snaps, cur_epoch)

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
