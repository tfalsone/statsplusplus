"""Regression tests for P1 quick-win bug sweep (#19, #20, #21).

- #19: fv_calc computes dev_speed before evaluation so dev_pace never lags by one run.
- #20: calibrate.py PAP_SCALE and COMPOSITE_TO_WAR read the latest stored snapshot
       when run on a new game date before evaluation_engine/fv_calc run.
- #21: web/team_queries.get_contracts filters 1-year MLB deals against the active
       league's minimum salary rather than hardcoded DEFAULT_MINIMUM_SALARY.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "web"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fixture_league import build_fixture, remove_fixture
from statsplusplus.data import calibrate as cal_mod
from statsplusplus.data import evaluation_engine, fv_calc
from statsplusplus.data.db import get_connection


# ---------------------------------------------------------------------------
# #21: get_contracts uses active league minimum salary
# ---------------------------------------------------------------------------


def _make_contracts_db(salaries: list[tuple[int, str, int, int]]) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE players (player_id INT PRIMARY KEY, name TEXT, team_id INT, parent_team_id INT, organization_id INT, level TEXT)"
    )
    conn.execute(
        """CREATE TABLE contracts (
            player_id INT PRIMARY KEY, contract_team_id INT, years INT, current_year INT,
            salary_0 INT, salary_1 INT, salary_2 INT, salary_3 INT, salary_4 INT,
            salary_5 INT, salary_6 INT, salary_7 INT, salary_8 INT, salary_9 INT,
            salary_10 INT, salary_11 INT, salary_12 INT, salary_13 INT, salary_14 INT,
            no_trade INT, last_year_team_option INT, last_year_player_option INT, is_major INT
        )"""
    )
    conn.execute("CREATE TABLE player_surplus (player_id INT, eval_date TEXT, surplus REAL)")
    for pid, name, sal0, yrs in salaries:
        conn.execute(
            "INSERT INTO players VALUES (?, ?, 1, 1, 1, '1')",
            (pid, name),
        )
        sals = [sal0 if i < yrs else 0 for i in range(15)]
        conn.execute(
            "INSERT INTO contracts VALUES (?,?,?,?, ?,?,?,?,?, ?,?,?,?,?, ?,?,?,?,?, 0,0,0,1)",
            (pid, 1, yrs, 0, *sals),
        )
    conn.commit()
    return conn


def test_get_contracts_respects_league_minimum_salary(monkeypatch):
    import team_queries as tq

    conn = _make_contracts_db([
        (1, "Min Guy", 50_000, 1),
        (2, "Mid 1yr", 200_000, 1),
        (3, "Sub-1M 1yr", 900_000, 1),
        (4, "Multi Yr", 50_000, 3),
    ])
    monkeypatch.setattr(tq, "get_db", lambda: conn)
    monkeypatch.setattr(tq, "_get_eval_date", lambda: "2034-06-01")

    # Low-minimum league ($50K, PPL-style): $200K 1-yr deal MUST appear; $50K 1-yr hidden.
    monkeypatch.setattr(tq, "get_eval_ctx", lambda: SimpleNamespace(league_minimum=50_000))
    display_low, total_low = tq.get_contracts(1)
    assert [c["pid"] for c in display_low] == [3, 2, 4]
    assert total_low == 1_200_000

    # High-minimum league ($1M): $900K 1-yr deal MUST be hidden; multi-yr still shown.
    monkeypatch.setattr(tq, "get_eval_ctx", lambda: SimpleNamespace(league_minimum=1_000_000))
    display_high, _ = tq.get_contracts(1)
    assert [c["pid"] for c in display_high] == [4]
    conn.close()


# ---------------------------------------------------------------------------
# #19: fv_calc computes dev_speed BEFORE evaluation (zero one-run lag)
# ---------------------------------------------------------------------------


def test_fv_calc_computes_dev_speed_before_evaluate(monkeypatch):
    slug = "_p1_dev_speed_order"
    ld = build_fixture(slug, with_ovr=True)
    try:
        monkeypatch.setenv("STATSPP_LEAGUE", slug)
        conn = get_connection(ld)
        # Clone 24 age-21 prospects so dev_speed meets MIN_GROUP_N=20 with 3 snapshots >= 150d.
        p_cols = [r[1] for r in conn.execute("PRAGMA table_info(players)")]
        r_cols = [r[1] for r in conn.execute("PRAGMA table_info(ratings)")]
        base_pid = conn.execute("SELECT player_id FROM players WHERE age <= 24 LIMIT 1").fetchone()[0]
        for i in range(24):
            pid = 8000 + i
            for tbl, cols in (("players", p_cols), ("ratings", r_cols)):
                sel = ", ".join("?" if c == "player_id" else c for c in cols)
                conn.execute(
                    f"INSERT INTO {tbl} ({','.join(cols)}) SELECT {sel} FROM {tbl} WHERE player_id=?",
                    (pid, base_pid),
                )
            conn.execute("UPDATE players SET name=?, age=21 WHERE player_id=?", (f"Prosp {i}", pid))
        conn.commit()
        conn.close()

        evaluation_engine.run(league_dir=ld)
        conn = get_connection(ld)
        cur_rows = conn.execute(
            "SELECT player_id, snapshot_date, ovr, pot, composite_score, ceiling_score, "
            "offensive_grade, defensive_value FROM ratings WHERE composite_score IS NOT NULL"
        ).fetchall()
        for idx, r in enumerate(cur_rows):
            pid, sdate, ovr, pot, comp, ceil, off, dfv = r
            delta = (idx % 7) + 3
            for snap_d, step in (("2032-09-01", delta), ("2033-02-01", delta // 2), (sdate, 0)):
                c_val = max(30, comp - step)
                o_val = max(30, (off or comp) - step)
                conn.execute(
                    "INSERT OR REPLACE INTO ratings_history "
                    "(player_id, snapshot_date, ovr, pot, composite_score, ceiling_score, offensive_grade, defensive_value) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (pid, snap_d, ovr, pot, c_val, ceil, o_val, dfv),
                )
        # Ensure dev_speed starts completely empty (simulating first pass after history update).
        conn.execute("DELETE FROM dev_speed")
        conn.commit()
        conn.close()

        # Spy on evaluate() to verify env.dev_pace_map is populated on pass 1!
        from statsplusplus.evaluation import service as svc
        orig_eval = svc.evaluate
        seen_pace_sizes: list[int] = []

        def spy_eval(c, pids, ctx, env=None, market=None):
            seen_pace_sizes.append(len(env.dev_pace_map) if env else 0)
            return orig_eval(c, pids, ctx, env=env, market=market)

        monkeypatch.setattr(svc, "evaluate", spy_eval)

        fv_calc.run(league_dir=ld)
        conn = get_connection(ld)
        pass1_ev = conn.execute(
            "SELECT player_id, fv_continuous, surplus, peak_war FROM player_evaluation ORDER BY player_id"
        ).fetchall()
        pass1_path = conn.execute(
            "SELECT player_id, year_index, war, surplus FROM player_value_path ORDER BY player_id, year_index"
        ).fetchall()
        dev_count = conn.execute("SELECT COUNT(*) FROM dev_speed WHERE available=1").fetchone()[0]
        conn.close()

        assert dev_count > 0, "fixture should produce reportable dev_speed rows"
        assert seen_pace_sizes == [dev_count], "pass 1 evaluate() must receive current-run dev_pace_map"

        # Pass 2 must be identical on both player_evaluation and player_value_path (zero one-run lag).
        fv_calc.run(league_dir=ld)
        conn = get_connection(ld)
        pass2_ev = conn.execute(
            "SELECT player_id, fv_continuous, surplus, peak_war FROM player_evaluation ORDER BY player_id"
        ).fetchall()
        pass2_path = conn.execute(
            "SELECT player_id, year_index, war, surplus FROM player_value_path ORDER BY player_id, year_index"
        ).fetchall()
        conn.close()
        assert [tuple(r) for r in pass2_ev] == [tuple(r) for r in pass1_ev]
        assert [tuple(r) for r in pass2_path] == [tuple(r) for r in pass1_path]

        # Atomicity guard: if evaluate() returns empty on a DB with stored evaluations,
        # dev_speed must roll back rather than committing a mismatched eval_date.
        state_path = ld / "config" / "state.json"
        st = json.loads(state_path.read_text())
        old_date = st["game_date"]
        st["game_date"] = "2033-08-01"
        state_path.write_text(json.dumps(st))
        monkeypatch.setattr(svc, "evaluate", lambda *a, **k: {})
        fv_calc.run(league_dir=ld)
        conn = get_connection(ld)
        dev_dates = {r[0] for r in conn.execute("SELECT DISTINCT eval_date FROM dev_speed").fetchall()}
        ev_dates = {r[0] for r in conn.execute("SELECT DISTINCT eval_date FROM player_evaluation").fetchall()}
        conn.close()
        assert dev_dates == {old_date}
        assert ev_dates == {old_date}
    finally:
        remove_fixture(slug)


# ---------------------------------------------------------------------------
# #20: calibrate.py PAP_SCALE, COMPOSITE_TO_WAR fallback, and _league_cfg cache
# ---------------------------------------------------------------------------


def test_calibrate_composite_and_pap_use_latest_stored_rows_on_new_game_date(monkeypatch):
    slug = "_p1_calibrate_pass1"
    ld = build_fixture(slug, with_ovr=True)
    try:
        monkeypatch.setenv("STATSPP_LEAGUE", slug)
        # Seed enough MLB hitters with batting stats & stored surplus so both
        # COMPOSITE_TO_WAR (MIN_REGRESSION_N) and PAP_SCALE (>=30 rows) fit.
        conn = get_connection(ld)
        p_cols = [r[1] for r in conn.execute("PRAGMA table_info(players)")]
        r_cols = [r[1] for r in conn.execute("PRAGMA table_info(ratings)")]
        c_cols = [r[1] for r in conn.execute("PRAGMA table_info(contracts)")]
        base_snap = conn.execute("SELECT MAX(snapshot_date) FROM ratings").fetchone()[0]
        for i in range(45):
            pid = 9000 + i
            for tbl, cols in (("players", p_cols), ("ratings", r_cols), ("contracts", c_cols)):
                sel = ", ".join("?" if col == "player_id" else col for col in cols)
                conn.execute(
                    f"INSERT INTO {tbl} ({','.join(cols)}) SELECT {sel} FROM {tbl} WHERE player_id=100",
                    (pid,),
                )
            conn.execute("UPDATE players SET name=? WHERE player_id=?", (f"Cal {i}", pid))
            conn.execute(
                "UPDATE ratings SET cntct=?, pow=?, eye=? WHERE player_id=?",
                (40 + (i % 35), 40 + ((i * 2) % 35), 45 + (i % 25), pid),
            )
            conn.execute(
                "INSERT INTO batting_stats (player_id, year, team_id, split_id, g, pa, ab, war) "
                "VALUES (?, 2032, 1, 1, 145, 580, 520, ?)",
                (pid, 1.0 + 0.12 * i),
            )
        # Seed ratings_history rows for base_snap so evaluation_engine populates them.
        conn.execute(
            "INSERT OR REPLACE INTO ratings_history (player_id, snapshot_date, ovr, pot) "
            "SELECT player_id, snapshot_date, ovr, pot FROM ratings WHERE snapshot_date=?",
            (base_snap,),
        )
        conn.commit()
        conn.close()

        # Baseline completed run on 2033-07-01
        cal_mod.calibrate()
        evaluation_engine.run(league_dir=ld)
        fv_calc.run(league_dir=ld)
        cal_mod.calibrate()
        w0 = json.loads((ld / "config" / "model_weights.json").read_text())
        assert w0["PAP_SCALE"] != 25_000_000

        # Simulate a fresh pull on a NEW game_date (2033-07-15):
        # insert unscored ratings rows (composite_score=NULL) for 2033-07-15 while
        # ratings_history retains scored base_snap rows and player_surplus retains 2033-07-01.
        state_path = ld / "config" / "state.json"
        st = json.loads(state_path.read_text())
        st["game_date"] = "2033-07-15"
        state_path.write_text(json.dumps(st))
        conn = get_connection(ld)
        conn.execute(
            "INSERT INTO ratings (player_id, snapshot_date, ovr, pot, cntct, gap, pow, eye, ks, speed, "
            "c, ss, second_b, third_b, first_b, lf, cf, rf, "
            "pot_c, pot_ss, pot_second_b, pot_third_b, pot_first_b, pot_lf, pot_cf, pot_rf, stm) "
            "SELECT player_id, '2033-07-15', ovr, pot, cntct, gap, pow, eye, ks, speed, "
            "c, ss, second_b, third_b, first_b, lf, cf, rf, "
            "pot_c, pot_ss, pot_second_b, pot_third_b, pot_first_b, pot_lf, pot_cf, pot_rf, stm "
            "FROM ratings WHERE snapshot_date=?",
            (base_snap,),
        )
        conn.commit()
        unscored_check = conn.execute(
            "SELECT COUNT(*) FROM latest_ratings WHERE composite_score IS NOT NULL"
        ).fetchone()[0]
        hist_scored = conn.execute(
            "SELECT COUNT(*) FROM ratings_history WHERE snapshot_date=? AND composite_score IS NOT NULL",
            (base_snap,),
        ).fetchone()[0]
        conn.close()
        assert unscored_check == 0, "latest_ratings must be unscored to exercise ratings_history fallback"
        assert hist_scored >= 45

        # Pass 1 calibrate on the new date BEFORE evaluation_engine/fv_calc run:
        cal_mod.calibrate()
        w1 = json.loads((ld / "config" / "model_weights.json").read_text())
        assert w1.get("COMPOSITE_TO_WAR"), "COMPOSITE_TO_WAR must fall back to latest scored ratings_history"
        assert w1["PAP_SCALE"] == w0["PAP_SCALE"], "PAP_SCALE must read latest stored eval_date instead of $25M fallback"

        # Now run evaluation_engine + fv_calc + calibrate: COMPOSITE_TO_WAR matches pass 1 bit-for-bit,
        # and a subsequent pass on the same date is fully idempotent.
        evaluation_engine.run(league_dir=ld)
        fv_calc.run(league_dir=ld)
        cal_mod.calibrate()
        w2 = json.loads((ld / "config" / "model_weights.json").read_text())
        assert w1["COMPOSITE_TO_WAR"] == w2["COMPOSITE_TO_WAR"]
        cal_mod.calibrate()
        w3 = json.loads((ld / "config" / "model_weights.json").read_text())
        assert w2["PAP_SCALE"] == w3["PAP_SCALE"]
        assert w2["COMPOSITE_TO_WAR"] == w3["COMPOSITE_TO_WAR"]
    finally:
        remove_fixture(slug)


def test_calibrate_league_cfg_cache_isolates_leagues(monkeypatch):
    slug_a, slug_b = "_p1_cal_cfg_a", "_p1_cal_cfg_b"
    ld_a = build_fixture(slug_a, with_ovr=True)
    ld_b = build_fixture(slug_b, with_ovr=True)
    try:
        for ld, min_sal, perp in ((ld_a, 100_000, False), (ld_b, 950_000, True)):
            sp = ld / "config" / "league_settings.json"
            s = json.loads(sp.read_text())
            s["minimum_salary"] = min_sal
            s["perpetual_arb"] = perp
            sp.write_text(json.dumps(s))

        monkeypatch.setenv("STATSPP_LEAGUE", slug_a)
        cfg_a = cal_mod._league_cfg()
        assert cfg_a.minimum_salary == 100_000 and cfg_a.perpetual_arb is False

        monkeypatch.setenv("STATSPP_LEAGUE", slug_b)
        cfg_b = cal_mod._league_cfg()
        assert cfg_b.minimum_salary == 950_000 and cfg_b.perpetual_arb is True
    finally:
        remove_fixture(slug_a)
        remove_fixture(slug_b)
