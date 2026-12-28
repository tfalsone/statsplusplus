"""Tests for PR I: DB open_connection auto-close, zero row_factory=None mutations,
JSON/HTML 500 error handlers, DPW post-season skip alignment, player_league_id backfill,
and additive /players + /gamehistory schema columns.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path

import pytest

from _fixture_league import build_fixture, remove_fixture
from statsplusplus.data import db, refresh

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 1. db.open_connection auto-close & transaction commit/rollback
# ---------------------------------------------------------------------------


def test_open_connection_commits_and_closes_on_exit_and_rolls_back_on_error(tmp_path):
    db.init_schema(tmp_path)

    with db.open_connection(tmp_path) as conn:
        conn.execute("INSERT INTO teams (team_id, name, level) VALUES (1, 'Mets', '1')")
    # Connection must be closed on clean exit
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")

    # Verify committed row persisted
    with db.open_connection(tmp_path) as conn2:
        row = conn2.execute("SELECT name FROM teams WHERE team_id=1").fetchone()
        assert row["name"] == "Mets"

    # Exception triggers rollback AND closes connection
    with pytest.raises(RuntimeError, match="boom"):
        with db.open_connection(tmp_path) as conn3:
            conn3.execute("INSERT INTO teams (team_id, name, level) VALUES (2, 'RolledBack', '1')")
            raise RuntimeError("boom")
    with pytest.raises(sqlite3.ProgrammingError):
        conn3.execute("SELECT 1")

    with db.open_connection(tmp_path) as conn4:
        assert conn4.execute("SELECT name FROM teams WHERE team_id=2").fetchone() is None


def test_no_row_factory_none_mutations_in_src_or_web():
    offenders: list[str] = []
    for base in (ROOT / "src", ROOT / "web"):
        for path in base.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if "row_factory = None" in line:
                    offenders.append(f"{path.relative_to(ROOT)}:{lineno}: {line.strip()}")
    assert offenders == []


# ---------------------------------------------------------------------------
# 2. Flask 500 error handler: JSON for /api/* vs HTML for browser routes
# ---------------------------------------------------------------------------


@pytest.mark.real_web
def test_flask_500_handler_returns_json_for_api_and_html_for_browser_routes(monkeypatch):
    web_dir = str(ROOT / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)

    slug = "_err500_test"
    build_fixture(slug, True)
    prev = os.environ.get("STATSPP_LEAGUE")
    try:
        os.environ["STATSPP_LEAGUE"] = slug
        import app as web_app

        def _boom_api():
            raise RuntimeError("api failure")

        def _boom_refresh():
            raise RuntimeError("refresh failure")

        def _boom_page():
            raise RuntimeError("page failure")

        # Swap existing view_functions (never call app.route() after Flask 3's first request).
        monkeypatch.setitem(web_app.app.view_functions, "api.api_log", _boom_api)
        monkeypatch.setitem(web_app.app.view_functions, "api.refresh_status", _boom_refresh)
        monkeypatch.setitem(web_app.app.view_functions, "pages.changelog", _boom_page)

        prev_debug = web_app.app.debug
        prev_testing = web_app.app.testing
        prev_prop = web_app.app.config.get("PROPAGATE_EXCEPTIONS")
        try:
            # 1. Production mode (debug=False, testing=False, PROPAGATE_EXCEPTIONS=None)
            web_app.app.debug = False
            web_app.app.testing = False
            web_app.app.config["PROPAGATE_EXCEPTIONS"] = None
            client_web = web_app.app.test_client()

            r_api = client_web.get("/api/log")
            assert r_api.status_code == 500
            assert r_api.is_json
            assert r_api.get_json() == {"ok": False, "error": "Internal server error"}

            r_ref = client_web.get("/refresh/status")
            assert r_ref.status_code == 500
            assert r_ref.is_json
            assert r_ref.get_json() == {"ok": False, "error": "Internal server error"}

            r_page = client_web.get("/changelog")
            assert r_page.status_code == 500
            assert "text/html" in r_page.content_type
            body = r_page.get_data(as_text=True)
            assert "Something went wrong (500)" in body
            assert "page failure" not in body  # never leak internal exception text

            # HTTPExceptions pass through untouched (e.g. 404 stays 404)
            r_404 = client_web.get("/this-route-does-not-exist-404")
            assert r_404.status_code == 404

            # 2. Testing mode (testing=True, PROPAGATE_EXCEPTIONS=None) must re-raise
            web_app.app.testing = True
            with pytest.raises(RuntimeError, match="api failure"):
                client_web.get("/api/log")
        finally:
            web_app.app.debug = prev_debug
            web_app.app.testing = prev_testing
            web_app.app.config["PROPAGATE_EXCEPTIONS"] = prev_prop
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)


# ---------------------------------------------------------------------------
# 3. Additive /players and /gamehistory schema columns + backward-compat upsert
# ---------------------------------------------------------------------------


def test_additive_players_and_games_columns_migrate_and_upsert(tmp_path):
    db.init_schema(tmp_path)
    with db.open_connection(tmp_path) as conn:
        # Upsert both a current-format row and a legacy-format row (missing new cols)
        refresh._upsert_players(conn, [
            {
                "ID": 10, "First Name": "Ada", "Last Name": "Lovelace", "Age": 22,
                "Team ID": 1, "Parent Team ID": 1, "Organization ID": 1, "League ID": 100,
                "Level": "1", "Pos": 6, "Role": 0,
                "college": "Stanford", "hsc_status": 2, "nick_name": "Ace",
                "birth_city": "London", "birth_state": "LDN", "birth_nation": "UK",
                "second_nation_id": 44, "last_team_id": 9,
            },
            {
                "ID": 11, "First Name": "Legacy", "Last Name": "Player", "Age": 28,
                "Team ID": 2, "Parent Team ID": 2, "Organization ID": 2, "League ID": 100,
                "Level": "1", "Pos": 3, "Role": 0,
            },
        ])
        refresh._upsert_games(conn, [
            {
                "game_id": 5001, "home_team": 1, "away_team": 2, "date": "2033-05-01",
                "runs0": 3, "runs1": 5, "game_type": 0, "played": 1,
                "winning_pitcher": 201, "losing_pitcher": 202, "save_pitcher": 203,
                "winning_pitcher_name": "W Pitcher", "losing_pitcher_name": "L Pitcher",
                "save_pitcher_name": "S Pitcher", "starter0_name": "Away SP",
                "starter1_name": "Home SP", "cg0": 0, "cg1": 1,
            },
            {
                "game_id": 5002, "home_team": 2, "away_team": 1, "date": "2033-05-02",
                "runs0": 1, "runs1": 2, "game_type": 0, "played": 1,
                "winning_pitcher": 204, "losing_pitcher": 205, "save_pitcher": 0,
            },
        ])

    with db.open_connection(tmp_path) as conn:
        p10 = conn.execute("SELECT * FROM players WHERE player_id=10").fetchone()
        assert p10["college"] == "Stanford"
        assert p10["hsc_status"] == 2
        assert p10["nick_name"] == "Ace"
        assert p10["birth_city"] == "London"
        assert p10["birth_state"] == "LDN"
        assert p10["birth_nation"] == "UK"
        assert p10["second_nation_id"] == 44
        assert p10["last_team_id"] == 9

        p11 = conn.execute("SELECT * FROM players WHERE player_id=11").fetchone()
        assert p11["college"] is None and p11["last_team_id"] is None

        g1 = conn.execute("SELECT * FROM games WHERE game_id=5001").fetchone()
        assert g1["winning_pitcher_name"] == "W Pitcher"
        assert g1["starter1_name"] == "Home SP"
        assert g1["cg0"] == 0 and g1["cg1"] == 1

        g2 = conn.execute("SELECT * FROM games WHERE game_id=5002").fetchone()
        assert g2["winning_pitcher_name"] is None and g2["cg0"] is None


# ---------------------------------------------------------------------------
# 4. player_league_id backfill from /lgdata + tightened primary_league_predicate
# ---------------------------------------------------------------------------


def test_backfill_player_league_id_and_primary_predicate(tmp_path):
    db.init_schema(tmp_path)
    with db.open_connection(tmp_path) as conn:
        conn.executemany(
            "INSERT INTO players (player_id, name, level, team_id, parent_team_id, player_league_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1, "Primary Null", "1", 10, 0, None),
                (2, "NPB Null", "1", 20, 0, None),
                (3, "FA Null", "1", 0, 0, None),
                (4, "Already Set", "1", 10, 0, 100),
            ],
        )
        n = refresh._backfill_player_league_id(
            conn,
            {"teams": [{"team_id": 10, "league_id": 100}, {"team_id": 20, "league_id": 228}]},
        )
        assert n == 3

        # Zero active team-rostered level-1 players have NULL player_league_id
        nulls = conn.execute(
            "SELECT COUNT(*) FROM players WHERE level='1' AND team_id > 0 AND player_league_id IS NULL"
        ).fetchone()[0]
        assert nulls == 0

        # Tightened predicate keeps primary (100) + unsigned FA (0) and excludes NPB (228)
        clause, params = db.primary_league_predicate(100)
        kept = {
            r[0] for r in conn.execute(f"SELECT p.player_id FROM players p WHERE {clause}", params).fetchall()
        }
        assert kept == {1, 3, 4}

        # Single-league (primary_league_id=None) keeps everyone
        c_none, p_none = db.primary_league_predicate(None)
        kept_none = {
            r[0] for r in conn.execute(f"SELECT p.player_id FROM players p WHERE {c_none}", p_none).fetchall()
        }
        assert kept_none == {1, 2, 3, 4}


# ---------------------------------------------------------------------------
# 5. _refresh_dollar_per_war aligns skip=1 after regular season ends (R3#13)
# ---------------------------------------------------------------------------


def test_refresh_dollar_per_war_aligns_post_season_skip(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir(parents=True)
    (tmp_path / "config" / "league_settings.json").write_text(json.dumps({"minimum_salary": 720_000}))
    (tmp_path / "config" / "league_averages.json").write_text(json.dumps({"dollar_per_war": 8_000_000}))
    (tmp_path / "config" / "state.json").write_text(json.dumps({"game_date": "2033-11-15", "year": 2033}))
    db.init_schema(tmp_path)

    with db.open_connection(tmp_path) as conn:
        # Regular season is over: all scheduled regular-season games (game_type=0) played
        conn.execute(
            "INSERT INTO games (game_id, home_team, away_team, date, runs0, runs1, game_type, played) "
            "VALUES (1, 1, 2, '2033-09-28', 3, 2, 0, 1)"
        )
        # Veteran player age 30, 2-year deal at current_year=0: salary_0=$10M (finished), salary_1=$20M (next year!)
        conn.execute("INSERT INTO players (player_id, name, age, level) VALUES (100, 'Vet', 30, '1')")
        conn.execute(
            "INSERT INTO contracts (player_id, team_id, is_major, years, current_year, salary_0, salary_1) "
            "VALUES (100, 1, 1, 2, 0, 10000000, 20000000)"
        )
        conn.execute(
            "INSERT INTO batting_stats (player_id, year, team_id, split_id, league_id, war) "
            "VALUES (100, 2032, 1, 1, NULL, 2.0)"
        )

    monkeypatch.setattr(refresh, "get_league_dir", lambda: tmp_path)
    # Post-season date (2033-11-15) -> clock.over is True -> skip=1 -> uses salary_1 ($20M) / 2.0 WAR = $10M/WAR!
    refresh._refresh_dollar_per_war(2033, game_date="2033-11-15")
    avg = json.loads((tmp_path / "config" / "league_averages.json").read_text())
    assert avg["dollar_per_war"] == 10_000_000
