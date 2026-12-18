"""Regression tests for P1 core bugs (#15, #16, #17, #24).

- #15: Pending contract_extensions merged into ContractTerms & evaluation surplus/control.
- #16: Experimental development validation & refresh-lock guard on ratings_scale recalc.
- #17: model_epoch boundaries respected across dev_speed and snapshot_deltas.
- #24: Pitcher true_ceiling equals composite_score on pitch-only gaps with zero core-tool gap.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from unittest.mock import patch

import pytest

from _fixture_league import build_fixture, remove_fixture


# ---------------------------------------------------------------------------
# #15 — contract_extensions merged into player_inputs & unified evaluation
# ---------------------------------------------------------------------------


def _make_contract_db(tmp_path: Path, with_ext_table: bool = True) -> sqlite3.Connection:
    conn = sqlite3.connect(tmp_path / "ext.db")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE mlb_batting_stats (player_id INTEGER, split_id INTEGER, ab INTEGER, bb INTEGER, hbp INTEGER, sf INTEGER);
        CREATE TABLE mlb_pitching_stats (player_id INTEGER, split_id INTEGER, ip REAL);
        CREATE TABLE contracts (
            player_id INTEGER PRIMARY KEY, years INTEGER, current_year INTEGER,
            salary_0 INTEGER, salary_1 INTEGER, salary_2 INTEGER, salary_3 INTEGER,
            salary_4 INTEGER, salary_5 INTEGER, salary_6 INTEGER, salary_7 INTEGER,
            salary_8 INTEGER, salary_9 INTEGER, salary_10 INTEGER, salary_11 INTEGER,
            salary_12 INTEGER, salary_13 INTEGER, salary_14 INTEGER,
            last_year_team_option INTEGER DEFAULT 0,
            last_year_player_option INTEGER DEFAULT 0,
            last_year_vesting_option INTEGER DEFAULT 0,
            last_year_option_buyout INTEGER DEFAULT 0,
            next_last_year_team_option INTEGER DEFAULT 0,
            next_last_year_player_option INTEGER DEFAULT 0,
            next_last_year_vesting_option INTEGER DEFAULT 0,
            next_last_year_option_buyout INTEGER DEFAULT 0
        );
    """)
    if with_ext_table:
        conn.execute("""
            CREATE TABLE contract_extensions (
                player_id INTEGER PRIMARY KEY, team_id INTEGER,
                years INTEGER, current_year INTEGER,
                salary_0 INTEGER, salary_1 INTEGER, salary_2 INTEGER, salary_3 INTEGER,
                salary_4 INTEGER, salary_5 INTEGER, salary_6 INTEGER, salary_7 INTEGER,
                salary_8 INTEGER, salary_9 INTEGER, salary_10 INTEGER, salary_11 INTEGER,
                salary_12 INTEGER, salary_13 INTEGER, salary_14 INTEGER,
                no_trade INTEGER DEFAULT 0,
                last_year_team_option INTEGER DEFAULT 0,
                last_year_player_option INTEGER DEFAULT 0
            )
        """)
    # Player 1: 1-year contract + 5-year extension with final team option
    conn.execute(
        "INSERT INTO contracts (player_id, years, current_year, salary_0) VALUES (1, 1, 0, 750000)"
    )
    # Player 2: 2-year contract, no extension
    conn.execute(
        "INSERT INTO contracts (player_id, years, current_year, salary_0, salary_1) VALUES (2, 2, 0, 5000000, 6000000)"
    )
    # Player 3: 10-year contract + 8-year extension (>15 combined years)
    conn.execute(
        "INSERT INTO contracts (player_id, years, current_year, "
        + ", ".join(f"salary_{i}" for i in range(10))
        + ") VALUES (3, 10, 2, "
        + ", ".join(str((i + 1) * 1_000_000) for i in range(10))
        + ")"
    )
    # Player 4: 1-year contract with team option + 1-year extension with player option
    conn.execute(
        "INSERT INTO contracts (player_id, years, current_year, salary_0, last_year_team_option, last_year_option_buyout) "
        "VALUES (4, 1, 0, 4000000, 1, 500000)"
    )
    if with_ext_table:
        conn.execute(
            "INSERT INTO contract_extensions "
            "(player_id, team_id, years, current_year, salary_0, salary_1, salary_2, salary_3, salary_4, "
            "last_year_team_option, last_year_player_option) "
            "VALUES (1, 1, 5, 0, 10000000, 11000000, 12000000, 13000000, 14000000, 1, 0)"
        )
        conn.execute(
            "INSERT INTO contract_extensions "
            "(player_id, team_id, years, current_year, "
            + ", ".join(f"salary_{i}" for i in range(8))
            + ") VALUES (3, 1, 8, 0, "
            + ", ".join(str((i + 11) * 1_000_000) for i in range(8))
            + ")"
        )
        conn.execute(
            "INSERT INTO contract_extensions "
            "(player_id, team_id, years, current_year, salary_0, last_year_player_option) "
            "VALUES (4, 1, 1, 0, 8000000, 1)"
        )
        # Player 5: extension-only row (no current contracts row)
        conn.execute(
            "INSERT INTO contract_extensions "
            "(player_id, team_id, years, current_year, salary_0, salary_1, last_year_team_option) "
            "VALUES (5, 1, 2, 0, 6000000, 7000000, 1)"
        )
    conn.commit()
    return conn


def _stub_inputs(pids: tuple[int, ...]):
    from types import SimpleNamespace

    return [SimpleNamespace(player_id=pid, career_ab=0, career_pa=0, career_ip=0.0, contract=None) for pid in pids]


def test_player_inputs_merges_contract_extensions(tmp_path):
    from statsplusplus.data.player_inputs import _fill_history

    conn = _make_contract_db(tmp_path, with_ext_table=True)
    try:
        items = _stub_inputs((1, 2, 3, 4, 5))
        _fill_history(conn, items, only=None)
        by_id = {p.player_id: p for p in items}

        # Player 1: 1-yr deal + 5-yr extension -> 6 years, full salaries, final team option
        c1 = by_id[1].contract
        assert c1 is not None
        assert c1.years == 6
        assert c1.current_year == 0
        assert c1.salaries == (750_000, 10_000_000, 11_000_000, 12_000_000, 13_000_000, 14_000_000)
        assert c1.last_year_team_option is True
        assert c1.last_year_player_option is False

        # Player 2: no extension -> unchanged
        c2 = by_id[2].contract
        assert c2 is not None
        assert c2.years == 2
        assert c2.salaries[:2] == (5_000_000, 6_000_000)

        # Player 3: 10-yr contract + 8-yr extension -> 18 combined years
        c3 = by_id[3].contract
        assert c3 is not None
        assert c3.years == 18
        assert c3.current_year == 2
        assert len(c3.salaries) == 18
        assert c3.salaries[0] == 1_000_000 and c3.salaries[17] == 18_000_000

        # Player 4: 1-yr contract (team option) + 1-yr extension (player option)
        c4 = by_id[4].contract
        assert c4 is not None
        assert c4.years == 2
        assert c4.salaries == (4_000_000, 8_000_000)
        assert c4.last_year_player_option is True
        assert c4.next_last_year_team_option is True
        assert c4.next_last_year_option_buyout == 500_000

        # Player 5: extension-only row (no current contracts row)
        c5 = by_id[5].contract
        assert c5 is not None
        assert c5.years == 2
        assert c5.current_year == 0
        assert c5.salaries == (6_000_000, 7_000_000)
        assert c5.last_year_team_option is True

        # Chunked `only=` path produces identical merged contracts
        subset = _stub_inputs((1, 3, 5))
        _fill_history(conn, subset, only=(1, 3, 5))
        assert subset[0].contract == c1
        assert subset[1].contract == c3
        assert subset[2].contract == c5
    finally:
        conn.close()


def test_player_inputs_missing_extensions_table_degrades_cleanly(tmp_path):
    from statsplusplus.data.player_inputs import _fill_history

    conn = _make_contract_db(tmp_path, with_ext_table=False)
    try:
        items = _stub_inputs((1,))
        _fill_history(conn, items, only=None)
        assert items[0].contract is not None
        assert items[0].contract.years == 1
    finally:
        conn.close()


def test_fv_calc_uses_contract_extension_in_evaluation_and_value_path():
    """End-to-end: 1-yr deal + 5-yr extension produces 6-yr contract control,
    full salary path, and final-year team option pricing in player_evaluation & player_value_path.
    """
    from statsplusplus.data import fv_calc

    slug = "_p1_core_ext"
    league_dir = build_fixture(slug, True)
    try:
        conn = sqlite3.connect(league_dir / "league.db")
        conn.row_factory = sqlite3.Row
        # Pick two established MLB hitters with >= 130 career AB and contracts
        row = conn.execute(
            "SELECT p.player_id FROM players p "
            "JOIN batting_stats b ON b.player_id = p.player_id AND b.split_id = 1 "
            "JOIN contracts c ON c.player_id = p.player_id "
            "WHERE p.level = '1' AND p.pos NOT IN ('1', 'P', 'SP', 'RP') "
            "GROUP BY p.player_id HAVING SUM(b.ab) >= 130 LIMIT 2"
        ).fetchall()
        assert len(row) >= 2
        pid_ext = row[0]["player_id"]
        pid_plain = row[1]["player_id"]

        # Give pid_ext a 1-year minimum contract first, then snapshot baseline for
        # pid_plain so adding pid_ext's pending extension is the sole diff between runs.
        conn.execute(
            "UPDATE contracts SET years=1, current_year=0, salary_0=750000, "
            "last_year_team_option=0, last_year_player_option=0 WHERE player_id=?",
            (pid_ext,),
        )
        conn.commit()
        fv_calc.run(league_dir=league_dir)
        plain_before = dict(conn.execute(
            "SELECT years_control, ctrl_type, surplus FROM player_evaluation WHERE player_id=?",
            (pid_plain,),
        ).fetchone())

        # Now add a 5-year extension with an expensive final-year team option (no buyout)
        conn.execute(
            "INSERT OR REPLACE INTO contract_extensions "
            "(player_id, team_id, years, current_year, salary_0, salary_1, salary_2, salary_3, salary_4, "
            "no_trade, last_year_team_option, last_year_player_option) "
            "VALUES (?, 1, 5, 0, 10000000, 11000000, 12000000, 13000000, 80000000, 0, 1, 0)",
            (pid_ext,),
        )
        conn.commit()

        fv_calc.run(league_dir=league_dir)

        ev = dict(conn.execute(
            "SELECT years_control, ctrl_type FROM player_evaluation WHERE player_id=?",
            (pid_ext,),
        ).fetchone())
        assert ev["ctrl_type"] == "contract"
        assert ev["years_control"] == 6

        path = [dict(r) for r in conn.execute(
            "SELECT year_index, salary, value, surplus FROM player_value_path "
            "WHERE player_id=? ORDER BY year_index",
            (pid_ext,),
        ).fetchall()]
        assert len(path) == 6
        assert [round(r["salary"]) for r in path[:5]] == [
            750_000, 10_000_000, 11_000_000, 12_000_000, 13_000_000,
        ]
        # Year 6 is an $80M team option with $0 buyout -> team declines it, so surplus is floored at 0
        # (vs ~-$60M+ if the team option flag from contract_extensions were ignored).
        assert path[5]["surplus"] >= -1.0

        # Plain player without extension is completely unchanged
        plain_after = dict(conn.execute(
            "SELECT years_control, ctrl_type, surplus FROM player_evaluation WHERE player_id=?",
            (pid_plain,),
        ).fetchone())
        assert plain_after == plain_before
        conn.close()
    finally:
        remove_fixture(slug)


# ---------------------------------------------------------------------------
# #16 — Experimental development validation & refresh-lock guarded recalc
# ---------------------------------------------------------------------------


def test_validate_experimental_development_unit():
    import sys

    web_dir = str(Path(__file__).resolve().parent.parent / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)
    from settings_routes import _validate_experimental_development
    from statsplusplus.evaluation.constants import EXPERIMENTAL_DEVELOPMENT_KEYS

    cleaned, err = _validate_experimental_development(
        {"aging_speed": " Fast ", "batter_development_speed": "1.25", "pitcher_development_speed": ""},
        EXPERIMENTAL_DEVELOPMENT_KEYS,
    )
    assert err is None
    assert cleaned == {"aging_speed": "Fast", "batter_development_speed": "1.25"}

    # Oversized value rejected
    _, err_long = _validate_experimental_development(
        {"aging_speed": "A" * 65}, EXPERIMENTAL_DEVELOPMENT_KEYS
    )
    assert err_long is not None and "64" in err_long

    # Markup / control characters rejected
    for bad in ("<script>alert(1)</script>", "1.0\n2.0", "fast;drop", '{"a":1}'):
        _, err_bad = _validate_experimental_development(
            {"aging_speed": bad}, EXPERIMENTAL_DEVELOPMENT_KEYS
        )
        assert err_bad is not None, f"expected rejection for {bad!r}"


def test_trigger_scale_recalculation_acquires_and_releases_refresh_lock(tmp_path):
    import sys

    web_dir = str(Path(__file__).resolve().parent.parent / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)
    import settings_routes
    from statsplusplus.data.refresh import acquire_refresh_lock, release_refresh_lock

    # Case 1: Lock already held -> skipped cleanly without invoking run_batch
    ok, _ = acquire_refresh_lock(tmp_path)
    assert ok
    try:
        called = []
        with patch("statsplusplus.evaluation.service.run_batch", side_effect=lambda d: called.append(d)):
            started, msg = settings_routes._trigger_scale_recalculation(tmp_path, "20-80")
        assert not started
        assert "skipped" in msg.lower()
        assert called == []
        assert (tmp_path / ".refresh.lock").exists()
    finally:
        release_refresh_lock(tmp_path)

    # Case 2: Free lock -> acquires lock, runs run_batch, releases lock even on exception
    done = threading.Event()
    saw_lock_during_run = []

    def _boom(d):
        saw_lock_during_run.append((d / ".refresh.lock").exists())
        try:
            raise RuntimeError("boom")
        finally:
            done.set()

    with patch("statsplusplus.evaluation.service.run_batch", side_effect=_boom):
        started, _ = settings_routes._trigger_scale_recalculation(tmp_path, "1-100")
        assert started
        assert done.wait(timeout=5)

    # Give the finally block a moment to unlink the lock file
    for _ in range(50):
        if not (tmp_path / ".refresh.lock").exists():
            break
        threading.Event().wait(0.02)
    assert saw_lock_during_run == [True]
    assert not (tmp_path / ".refresh.lock").exists()


@pytest.mark.real_web
def test_settings_rejects_bad_experimental_dev_and_guards_scale_recalc():
    """Web route tests: invalid experimental_development returns 400 without saving;
    scale change under active refresh lock returns 409 without launching run_batch.
    """
    import os
    import sys

    from statsplusplus.data.refresh import acquire_refresh_lock, release_refresh_lock

    slug = "_p1_core_web"
    league_dir = build_fixture(slug, True)
    web_dir = str(Path(__file__).resolve().parent.parent / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)

    prev_league = os.environ.get("STATSPP_LEAGUE")
    try:
        os.environ["STATSPP_LEAGUE"] = slug
        import app as web_app

        web_app.app.config["TESTING"] = True
        client = web_app.app.test_client()

        settings_path = league_dir / "config" / "league_settings.json"
        before = json.loads(settings_path.read_text())

        # Invalid experimental_development: rejected with 400 and config untouched
        r_bad = client.post(
            "/settings",
            data={"action": "save_experimental_development", "aging_speed": "<script>x</script>"},
        )
        assert r_bad.status_code == 400
        assert "invalid characters" in r_bad.get_data(as_text=True).lower()
        assert json.loads(settings_path.read_text()) == before

        # Oversized experimental_development: rejected with 400 and config untouched
        r_long = client.post(
            "/settings",
            data={"action": "save_experimental_development", "aging_speed": "x" * 100},
        )
        assert r_long.status_code == 400
        assert json.loads(settings_path.read_text()) == before

        # Scale change while refresh lock is held -> 409 and run_batch NOT called
        ok, _ = acquire_refresh_lock(league_dir)
        assert ok
        called = []
        try:
            with patch("statsplusplus.evaluation.service.run_batch", side_effect=lambda d: called.append(d)):
                r_lock = client.post(
                    "/settings",
                    data={
                        "action": "save_identity",
                        "league_name": before.get("league", "Fixture"),
                        "ratings_scale": "1-100",
                    },
                )
            assert r_lock.status_code == 409
            assert "skipped" in r_lock.get_data(as_text=True).lower()
            assert called == []
        finally:
            release_refresh_lock(league_dir)
    finally:
        if prev_league is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev_league
        remove_fixture(slug)


# ---------------------------------------------------------------------------
# #17 — model_epoch boundaries in dev_speed and snapshot_deltas
# ---------------------------------------------------------------------------


def test_dev_speed_excludes_prior_model_epoch_snapshots(tmp_path):
    from statsplusplus.data.fv_calc import _compute_dev_speed_pass

    conn = sqlite3.connect(tmp_path / "epoch.db")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE players (player_id INTEGER PRIMARY KEY, age INTEGER);
        CREATE TABLE latest_ratings (player_id INTEGER PRIMARY KEY, acc TEXT);
        CREATE TABLE batting_stats (player_id INTEGER, year INTEGER, split_id INTEGER, pa INTEGER);
        CREATE TABLE pitching_stats (player_id INTEGER, year INTEGER, split_id INTEGER, outs INTEGER);
        CREATE TABLE ratings_history (
            player_id INTEGER, snapshot_date TEXT,
            composite_score INTEGER, ceiling_score INTEGER,
            ovr INTEGER, pot INTEGER,
            offensive_grade INTEGER, defensive_value INTEGER,
            model_epoch INTEGER
        );
        CREATE TABLE dev_speed (
            player_id INTEGER PRIMARY KEY, eval_date TEXT, available INTEGER,
            z REAL, signal REAL, label TEXT, css_class TEXT, note TEXT,
            gap REAL, d_ovr REAL, d_pot REAL, confidence REAL, annual_move REAL,
            peer_mean REAL, peer_sd REAL, peer_n INTEGER,
            comp_first REAL, comp_last REAL, off_first REAL, off_last REAL,
            def_first REAL, def_last REAL, window_years REAL, n_snaps INTEGER
        );
    """)
    # Player 1: 2 epoch-0 rows + 1 epoch-1 row (+25 jump across epoch boundary) -> MUST be excluded
    # Player 2: 1 epoch-0 row (comp 25) + 3 epoch-1 rows (comp 50 -> 51 -> 52 over 6 months) -> epoch-1 only
    # Players 3..7: peer pool in epoch 1 (3 snapshots each)
    bucket_map = {}
    for pid in range(1, 8):
        conn.execute("INSERT INTO players VALUES (?, 21)", (pid,))
        conn.execute("INSERT INTO latest_ratings VALUES (?, 'H')", (pid,))
        conn.execute("INSERT INTO batting_stats VALUES (?, 2033, 1, 300)", (pid,))
        bucket_map[pid] = ("SS", 21)

    # Player 1: 2 epoch-0 rows + 1 epoch-1 row (+25 jump across epoch boundary) -> MUST be excluded
    conn.execute("INSERT INTO ratings_history VALUES (1, '2032-10-01', 40, 55, 40, 55, 40, 50, 0)")
    conn.execute("INSERT INTO ratings_history VALUES (1, '2033-01-01', 40, 55, 40, 55, 40, 50, 0)")
    conn.execute("INSERT INTO ratings_history VALUES (1, '2033-07-01', 65, 70, 40, 55, 65, 50, 1)")

    # Player 2: old epoch-0 outlier (25) + clean epoch-1 trio (50 -> 51 -> 52 over 6 months)
    conn.execute("INSERT INTO ratings_history VALUES (2, '2032-10-01', 25, 50, 35, 55, 25, 50, 0)")
    conn.execute("INSERT INTO ratings_history VALUES (2, '2033-01-01', 50, 60, 45, 60, 50, 50, 1)")
    conn.execute("INSERT INTO ratings_history VALUES (2, '2033-04-01', 51, 60, 45, 60, 51, 50, 1)")
    conn.execute("INSERT INTO ratings_history VALUES (2, '2033-07-01', 52, 60, 46, 60, 52, 50, 1)")

    # Peers 3..7: epoch 1 (3 snapshots each)
    for pid, (c0, c1, c2) in [
        (3, (48, 49, 50)), (4, (49, 50, 51)), (5, (50, 50, 51)), (6, (47, 49, 50)), (7, (51, 51, 52))
    ]:
        conn.execute("INSERT INTO ratings_history VALUES (?, '2033-01-01', ?, 60, 45, 60, ?, 50, 1)", (pid, c0, c0))
        conn.execute("INSERT INTO ratings_history VALUES (?, '2033-04-01', ?, 60, 45, 60, ?, 50, 1)", (pid, c1, c1))
        conn.execute("INSERT INTO ratings_history VALUES (?, '2033-07-01', ?, 60, 46, 60, ?, 50, 1)", (pid, c2, c2))
    conn.commit()

    _compute_dev_speed_pass(conn, "2033-07-01", bucket_map)

    rows = {r["player_id"]: dict(r) for r in conn.execute("SELECT * FROM dev_speed").fetchall()}
    # Player 1 has only 1 snapshot in their current epoch -> must NOT emit a dev_speed row
    assert 1 not in rows
    # Player 2 must ignore the epoch-0 (25) snapshot and measure only 50 -> 52 (n_snaps=3)
    assert 2 in rows
    assert rows[2]["n_snaps"] == 3
    assert rows[2]["comp_first"] == 50.0
    assert rows[2]["comp_last"] == 52.0
    conn.close()


def test_snapshot_deltas_suppresses_cross_epoch_model_scores():
    from statsplusplus.data.evaluation_engine import compute_snapshot_deltas

    prev = {
        "player_id": 1, "snapshot_date": "2033-01-01", "model_epoch": 0,
        "composite_score": 45, "ceiling_score": 55,
        "offensive_grade": 45, "baserunning_value": 50, "defensive_value": 50,
        "cntct": 50, "pow": 55,
    }
    cur = {
        "player_id": 1, "snapshot_date": "2033-02-01", "model_epoch": 1,
        "composite_score": 60, "ceiling_score": 45,
        "offensive_grade": 60, "baserunning_value": 55, "defensive_value": 45,
        "cntct": 55, "pow": 55,
    }
    d = compute_snapshot_deltas(cur, prev)
    assert d["model_change"] == (0, 1)
    assert d["composite_delta"] == 0
    assert d["ceiling_delta"] == 0
    assert d["offensive_delta"] == 0
    assert d["baserunning_delta"] == 0
    assert d["defensive_delta"] == 0
    assert d["is_riser"] is False
    assert d["reduced_ceiling"] is False
    assert d["top_component_change"] == ""
    # Real game-rating tool deltas still flow through
    assert d["tool_deltas"]["cntct"] == 5


# ---------------------------------------------------------------------------
# #24 — Pitcher true_ceiling == composite_score on pitch-only gaps
# ---------------------------------------------------------------------------


def test_pitcher_true_ceiling_equals_composite_on_pitch_only_gap():
    """A pure pitcher at full potential on core tools (stf/mov/ctrl/pbabip/hra) with a
    large pitch-only gap crossing 45/65/70 thresholds must have true_ceiling == composite_score.
    """
    from _fixture_league import MLB_SP_ID
    from statsplusplus.data import evaluation_engine
    from statsplusplus.evaluation.ceiling import compute_true_ceiling

    slug = "_p1_core_pitch_gap"
    league_dir = build_fixture(slug, True)
    try:
        conn = sqlite3.connect(league_dir / "league.db")
        conn.row_factory = sqlite3.Row
        p_row = conn.execute(
            "SELECT p.player_id, p.pos, r.snapshot_date FROM players p "
            "JOIN latest_ratings r ON r.player_id = p.player_id "
            "WHERE p.player_id = ?",
            (MLB_SP_ID,),
        ).fetchone()
        assert p_row is not None and str(p_row["pos"]) in ("1", "P", "SP", "RP")
        pid = p_row["player_id"]
        snap = p_row["snapshot_date"]

        # Remove MLB pitching stats so stat blending cannot mask any tool-vs-ceiling gap,
        # and lower hitting tools so this exercises the pure is_pitcher branch (not two_way).
        conn.execute("DELETE FROM pitching_stats WHERE player_id = ?", (pid,))
        conn.execute(
            "UPDATE ratings SET "
            "cntct=20, pot_cntct=20, gap=20, pot_gap=20, pow=20, pot_pow=20, "
            "eye=20, pot_eye=20, ks=20, pot_ks=20, "
            "stf=55, pot_stf=55, mov=55, pot_mov=55, ctrl=55, pot_ctrl=55, "
            "pbabip=55, pot_pbabip=55, hra=55, pot_hra=55, stm=60, "
            "fst=40, pot_fst=75, sld=40, pot_sld=70, chg=35, pot_chg=65, crv=40, pot_crv=55, "
            "snk=0, pot_snk=0, splt=0, pot_splt=0, cutt=0, pot_cutt=0, "
            "cir_chg=0, pot_cir_chg=0, scr=0, pot_scr=0, frk=0, pot_frk=0, "
            "kncrv=0, pot_kncrv=0, knbl=0, pot_knbl=0 "
            "WHERE player_id=? AND snapshot_date=?",
            (pid, snap),
        )
        conn.commit()
        conn.close()

        evaluation_engine.run(league_dir=league_dir)

        conn = sqlite3.connect(league_dir / "league.db")
        conn.row_factory = sqlite3.Row
        res = dict(conn.execute(
            "SELECT composite_score, tool_only_score, ceiling_score, true_ceiling FROM ratings "
            "WHERE player_id=? AND snapshot_date=?",
            (pid, snap),
        ).fetchone())
        conn.close()

        assert res["composite_score"] is not None
        assert res["composite_score"] == res["tool_only_score"]
        assert res["ceiling_score"] == res["composite_score"]
        assert res["true_ceiling"] == res["composite_score"]

        # Guard non-vacuousness: using the real SP weights (which include "arsenal"),
        # current arsenal reproduces composite_score while potential arsenals crossing
        # the 45/65/70 pitch thresholds inflate true_ceiling above composite_score.
        core = {"stuff": 55.0, "movement": 55.0, "control": 55.0, "pbabip": 55.0, "hra": 55.0}
        weights = evaluation_engine.DEFAULT_TOOL_WEIGHTS["pitcher"]["SP"]
        assert "arsenal" in weights and weights["arsenal"] > 0
        same = compute_true_ceiling(
            core, weights, res["composite_score"],
            is_pitcher=True,
            arsenal={"fst": 40.0, "sld": 40.0, "chg": 35.0, "crv": 40.0},
            stamina=60.0, role="SP",
        )
        assert same == res["composite_score"]
        inflated_65 = compute_true_ceiling(
            core, weights, res["composite_score"],
            is_pitcher=True,
            arsenal={"fst": 65.0, "sld": 40.0, "chg": 35.0, "crv": 40.0},
            stamina=60.0, role="SP",
        )
        assert inflated_65 > res["composite_score"]
        inflated_70 = compute_true_ceiling(
            core, weights, res["composite_score"],
            is_pitcher=True,
            arsenal={"fst": 75.0, "sld": 70.0, "chg": 65.0, "crv": 55.0},
            stamina=60.0, role="SP",
        )
        assert inflated_70 > inflated_65
    finally:
        remove_fixture(slug)
