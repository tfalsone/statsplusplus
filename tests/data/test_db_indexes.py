"""Tests for SQLite secondary indexes, gated ANALYZE, read pragmas, and query plans."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from statsplusplus.data import db

EXPECTED_INDEXES: set[str] = {
    "idx_players_team_level", "idx_players_level", "idx_players_org_expr", "idx_players_league_pid",
    "idx_players_secondary", "idx_players_waivers", "idx_teams_parent_team_id",
    "idx_ratings_snapshot_date", "idx_ratings_history_date", "idx_pe_eval_date_team_level",
    "idx_pe_eval_date_fv", "idx_value_path_eval_date_pid", "idx_batting_year_split_league_team",
    "idx_pitching_year_split_league_team", "idx_fielding_year_pos_team", "idx_fielding_team_year_pos",
    "idx_team_batting_year_split", "idx_team_pitching_year_split",
    "idx_games_home_played_date", "idx_games_away_played_date",
    "ux_plate_appearances_season_pa", "ix_plate_appearances_batter", "ix_plate_appearances_pitcher",
    "ix_plate_appearances_game", "ix_batted_ball_season_player",
}

QUERY_PLAN_CASES: list[tuple[str, str, tuple[Any, ...], tuple[str, ...]]] = [
    ("latest_ratings_full", "SELECT * FROM latest_ratings", (), ("idx_ratings_snapshot_date",)),
    ("latest_ratings_pid", "SELECT * FROM latest_ratings WHERE player_id = ?", (42,), ("idx_ratings_snapshot_date",)),
    ("mlb_batting", "SELECT * FROM mlb_batting_stats WHERE year = ? AND split_id = ? AND team_id = ?", (2033, 1, 5), ("idx_batting_year_split_league_team", "idx_players_league_pid")),
    ("mlb_pitching", "SELECT * FROM mlb_pitching_stats WHERE year = ? AND split_id = ? AND team_id = ?", (2033, 1, 5), ("idx_pitching_year_split_league_team", "idx_players_league_pid")),
    ("mlb_fielding", "SELECT * FROM mlb_fielding_stats WHERE year = ? AND position = ?", (2033, 6), ("idx_fielding_year_pos_team", "idx_players_league_pid")),
    ("raw_fielding", "SELECT * FROM fielding_stats WHERE team_id = ? AND year = ?", (5, 2033), ("idx_fielding_team_year_pos",)),
    ("players_team_level", "SELECT player_id FROM players WHERE team_id = ? AND level = ?", (5, "1"), ("idx_players_team_level",)),
    ("players_level", "SELECT player_id FROM players WHERE level = ?", ("3",), ("idx_players_level",)),
    ("players_org", f"SELECT p.player_id FROM players p WHERE {db.ORG_ID_SQL} = ?", (5,), ("idx_players_org_expr",)),
    ("players_secondary", "SELECT player_id FROM players WHERE is_on_secondary = 1", (), ("idx_players_secondary",)),
    ("players_waivers", "SELECT * FROM players WHERE is_on_waivers = 1", (), ("idx_players_waivers",)),
    ("pe_eval_team", "SELECT player_id FROM player_evaluation WHERE eval_date = ? AND team_id = ?", ("2033-07-01", 5), ("idx_pe_eval_date_team_level",)),
    ("prospect_fv", "SELECT player_id FROM prospect_fv WHERE eval_date = ? AND fv >= ?", ("2033-07-01", 55), ("idx_pe_eval_date_fv",)),
    ("value_path", "SELECT player_id FROM player_value_path WHERE eval_date = ?", ("2033-07-01",), ("idx_value_path_eval_date_pid",)),
    ("ratings_history", "SELECT player_id FROM ratings_history WHERE snapshot_date = ?", ("2033-06-01",), ("idx_ratings_history_date",)),
    ("team_bat", "SELECT * FROM team_batting_stats WHERE year = ? AND split_id = ?", (2033, 1), ("idx_team_batting_year_split",)),
    ("team_pit", "SELECT * FROM team_pitching_stats WHERE year = ? AND split_id = ?", (2033, 1), ("idx_team_pitching_year_split",)),
    ("teams_parent", "SELECT team_id FROM teams WHERE parent_team_id = ?", (5,), ("idx_teams_parent_team_id",)),
    ("games_or", "SELECT game_id FROM games WHERE (home_team = ? OR away_team = ?) AND played = 1 ORDER BY date DESC, game_id DESC", (5, 5), ("idx_games_home_played_date", "idx_games_away_played_date")),
]


def _user_indexes(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL")}


def _has_stat1(conn: sqlite3.Connection) -> bool:
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_stat1'").fetchone()
    return exists is not None and conn.execute("SELECT 1 FROM sqlite_stat1 LIMIT 1").fetchone() is not None


def test_init_schema_creates_expected_indexes_idempotently(tmp_path: Path) -> None:
    assert "CREATE INDEX" not in db.SCHEMA.upper()
    assert len(db.SECONDARY_INDEXES) == 25
    league_dir = tmp_path / "lg"
    db.init_schema(league_dir)
    db.init_schema(league_dir)
    with db.open_connection(league_dir) as conn:
        assert _user_indexes(conn) == EXPECTED_INDEXES
        assert db._create_indexes(conn) is False


def test_legacy_db_upgrade_creates_indexes_and_preserves_rows(tmp_path: Path) -> None:
    league_dir = tmp_path / "legacy"
    league_dir.mkdir()
    conn = sqlite3.connect(str(league_dir / "league.db"))
    conn.executescript(
        "CREATE TABLE players (player_id INTEGER PRIMARY KEY, name TEXT, age INTEGER, team_id INTEGER, "
        "parent_team_id INTEGER, level TEXT, pos INTEGER, role INTEGER);"
        "CREATE TABLE batting_stats (player_id INTEGER, year INTEGER, team_id INTEGER, split_id INTEGER, "
        "ab INTEGER, PRIMARY KEY (player_id, year, split_id, team_id));"
        "CREATE TABLE pitching_stats (player_id INTEGER, year INTEGER, team_id INTEGER, split_id INTEGER, "
        "ip REAL, PRIMARY KEY (player_id, year, split_id, team_id));"
        "CREATE TABLE fielding_stats (player_id INTEGER, year INTEGER, team_id INTEGER, position INTEGER, "
        "g INTEGER, PRIMARY KEY (player_id, year, team_id, position));"
        "INSERT INTO players VALUES (10, 'Legacy Kid', 22, 5, 5, '1', 6, 0);"
        "INSERT INTO batting_stats VALUES (10, 2033, 5, 1, 400);"
        "INSERT INTO pitching_stats VALUES (11, 2033, 5, 1, 120.0);"
        "INSERT INTO fielding_stats VALUES (10, 2033, 5, 6, 100);"
    )
    conn.close()

    db.init_schema(league_dir)
    with db.open_connection(league_dir) as conn:
        assert _user_indexes(conn) == EXPECTED_INDEXES
        assert _has_stat1(conn)
        assert conn.execute("SELECT name, team_id FROM players WHERE player_id = 10").fetchone()[:] == ("Legacy Kid", 5)
        assert conn.execute("SELECT ab, league_id FROM batting_stats WHERE player_id = 10").fetchone()[:] == (400, None)
        assert conn.execute("SELECT ip, league_id FROM pitching_stats WHERE player_id = 11").fetchone()[:] == (120.0, None)
        assert conn.execute("SELECT g, league_id FROM fielding_stats WHERE player_id = 10").fetchone()[:] == (100, None)


def test_org_id_sql_export_and_index_ddl(tmp_path: Path) -> None:
    assert db.ORG_ID_SQL == "COALESCE(NULLIF(p.organization_id,0), NULLIF(p.parent_team_id,0), p.team_id)"
    league_dir = tmp_path / "lg"
    db.init_schema(league_dir)
    with db.open_connection(league_dir) as conn:
        ddl = conn.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name='idx_players_org_expr'").fetchone()[0]
    assert "COALESCE(NULLIF(organization_id,0), NULLIF(parent_team_id,0), team_id)" in ddl


def test_analyze_gating(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    league_dir = tmp_path / "lg"
    db.init_schema(league_dir)
    with db.open_connection(league_dir) as conn:
        assert conn.execute("SELECT 1 FROM sqlite_master WHERE name='sqlite_stat1'").fetchone() is None
        conn.execute("INSERT INTO players (player_id, name, team_id, level) VALUES (1, 'A', 5, '1')")

    db.init_schema(league_dir)
    with db.open_connection(league_dir) as conn:
        assert _has_stat1(conn)

    traced: list[str] = []
    real_get = db.get_connection

    def _traced_get(ld: Path | None = None) -> sqlite3.Connection:
        c = real_get(ld)
        c.set_trace_callback(traced.append)
        return c

    monkeypatch.setattr(db, "get_connection", _traced_get)
    db.init_schema(league_dir)
    assert not any(s.strip().upper() == "ANALYZE" for s in traced)

    with real_get(league_dir) as conn:
        conn.execute("DELETE FROM sqlite_stat1")
    conn.close()
    traced.clear()
    db.init_schema(league_dir)
    assert any(s.strip().upper() == "ANALYZE" for s in traced)

    with real_get(league_dir) as conn:
        conn.execute("DROP INDEX idx_teams_parent_team_id")
        assert _has_stat1(conn)
    conn.close()

    traced.clear()
    db.init_schema(league_dir)
    assert any(s.strip().upper() == "ANALYZE" for s in traced)
    with real_get(league_dir) as conn:
        assert "idx_teams_parent_team_id" in _user_indexes(conn) and _has_stat1(conn)
    conn.close()


def test_connection_pragmas_and_no_optimize(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executed: list[str] = []
    real_connect = sqlite3.connect

    class _SpyConn(sqlite3.Connection):
        def execute(self, sql: str, *args: Any, **kwargs: Any) -> sqlite3.Cursor:
            executed.append(sql)
            return super().execute(sql, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: real_connect(*a, factory=_SpyConn, **kw))
    with db.open_connection(tmp_path / "lg") as conn:
        assert conn.execute("PRAGMA temp_store").fetchone()[0] == 2
        assert conn.execute("PRAGMA cache_size").fetchone()[0] == -2000
    assert not any("optimize" in s.lower() for s in executed)


def test_init_schema_collision_closes_connection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    league_dir = tmp_path / "collide"
    league_dir.mkdir()
    conn = sqlite3.connect(str(league_dir / "league.db"))
    conn.execute("CREATE TABLE idx_teams_parent_team_id (x INTEGER)")
    conn.close()

    opened: list[sqlite3.Connection] = []
    real_get = db.get_connection
    monkeypatch.setattr(db, "get_connection", lambda ld=None: (opened.append(c := real_get(ld)) or c))

    with pytest.raises(sqlite3.OperationalError):
        db.init_schema(league_dir)
    assert len(opened) == 1
    with pytest.raises(sqlite3.ProgrammingError):
        opened[0].execute("SELECT 1")


def _norm_rows(sql: str, rows: list[sqlite3.Row]) -> list[tuple[Any, ...]]:
    tuples = [tuple(r) for r in rows]
    return tuples if "ORDER BY" in sql.upper() else sorted(tuples)


@pytest.fixture(scope="module")
def indexed_fixture_db(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, list[tuple[Any, ...]]]]:
    league_dir = tmp_path_factory.mktemp("plan_lg")
    with db.open_connection(league_dir) as conn:
        conn.executescript(db.SCHEMA)
        db._migrate_players(conn)
        db._migrate_stats_league_id(conn)
        conn.execute("INSERT INTO league_meta (id, primary_league_id) VALUES (1, 100)")
        conn.execute("INSERT INTO affiliate_leagues (league_id) VALUES (200)")
        conn.executemany(
            "INSERT INTO teams (team_id, name, level, parent_team_id, league) VALUES (?, ?, ?, ?, ?)",
            [(t, f"T{t}", "1" if t <= 32 else "2", t if t <= 32 else ((t - 33) % 32) + 1, "MLB") for t in range(1, 161)],
        )
        levels, lids = ("1", "2", "3", "4", "5", "6"), (100, 100, 200, 300, 0)
        conn.executemany(
            "INSERT INTO players (player_id, name, age, team_id, parent_team_id, organization_id, "
            "player_league_id, level, pos, role, is_on_secondary, is_on_waivers) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            [(i, f"P{i}", 18 + (i % 18), (i % 32) + 1, (i % 32) + 1, (i % 32) + 1,
              lids[i % 5], levels[i % 6], (i % 9) + 1, 0, int(i % 4 == 0), int(i <= 10)) for i in range(1, 5001)],
        )
        conn.executemany("INSERT INTO ratings (player_id, snapshot_date, ovr, pot) VALUES (?, '2033-07-01', 50, 55)", [(i,) for i in range(1, 5001)])
        conn.executemany("INSERT INTO ratings_history (player_id, snapshot_date, ovr, pot) VALUES (?, ?, 50, 55)",
                         [(i, f"2033-{m:02d}-01") for m in range(1, 13) for i in range(1, 2001)])
        conn.executemany(
            "INSERT INTO player_evaluation (player_id, eval_date, age, level, team_id, fv, stat_confidence) VALUES (?, '2033-07-01', ?, ?, ?, ?, ?)",
            [(i, 21 if i % 2 == 0 else 28, "2" if i % 2 == 0 else "1", (i % 32) + 1, 60 if i % 20 == 0 else 40, 0.2 if i % 2 == 0 else 0.8) for i in range(1, 5001)],
        )
        conn.executemany("INSERT INTO player_value_path (player_id, eval_date, year_index, season, war) VALUES (?, '2033-07-01', 0, 2033, 1.5)", [(i,) for i in range(1, 5001)])
        conn.executemany("INSERT INTO batting_stats (player_id, year, team_id, split_id, ab, league_id) VALUES (?, ?, ?, ?, 100, ?)",
                         [(i, y, (i % 32) + 1, s, None if i % 5 else 200) for i in range(1, 1501) for y in range(2029, 2034) for s in (1, 2, 3)])
        conn.executemany("INSERT INTO pitching_stats (player_id, year, team_id, split_id, ip, league_id) VALUES (?, ?, ?, ?, 50.0, ?)",
                         [(i, y, (i % 32) + 1, s, None if i % 5 else 200) for i in range(1501, 3001) for y in range(2029, 2034) for s in (1, 2, 3)])
        conn.executemany("INSERT INTO fielding_stats (player_id, year, team_id, position, g, league_id) VALUES (?, ?, ?, ?, 50, ?)",
                         [(i, y, (i % 32) + 1, (i % 8) + 2, None if i % 5 else 200) for i in range(1, 1501) for y in range(2029, 2034)])
        conn.executemany("INSERT INTO team_batting_stats (team_id, year, split_id, pa) VALUES (?, ?, ?, 6000)",
                         [(t, y, s) for t in range(1, 33) for y in range(2029, 2034) for s in (1, 2, 3)])
        conn.executemany("INSERT INTO team_pitching_stats (team_id, year, split_id, ip) VALUES (?, ?, ?, 1440.0)",
                         [(t, y, s) for t in range(1, 33) for y in range(2029, 2034) for s in (1, 2, 3)])
        conn.executemany("INSERT INTO games (game_id, home_team, away_team, date, played) VALUES (?, ?, ?, ?, ?)",
                         [(g, (g % 32) + 1, ((g + 7) % 32) + 1, f"2033-{(g % 6) + 4:02d}-{(g % 28) + 1:02d}", int(g % 10 != 0)) for g in range(1, 20001)])
        baseline = {name: _norm_rows(sql, conn.execute(sql, params).fetchall()) for name, sql, params, _ in QUERY_PLAN_CASES}
        assert db._create_indexes(conn) is True
        db._maybe_analyze(conn, True)
    return league_dir, baseline


@pytest.mark.parametrize(("name", "sql", "params", "expected_tokens"), QUERY_PLAN_CASES, ids=[c[0] for c in QUERY_PLAN_CASES])
def test_query_plan_and_equivalence(
    indexed_fixture_db: tuple[Path, dict[str, list[tuple[Any, ...]]]],
    name: str, sql: str, params: tuple[Any, ...], expected_tokens: tuple[str, ...],
) -> None:
    league_dir, baseline = indexed_fixture_db
    with db.open_connection(league_dir) as conn:
        details = [r["detail"] for r in conn.execute(f"EXPLAIN QUERY PLAN {sql}", params).fetchall()]
        plan = "\n".join(details)
        for token in expected_tokens:
            assert token in plan, f"{name}: missing {token!r} in plan:\n{plan}"
        if name == "latest_ratings_full":
            assert "SCAN ratings" in details, f"{name}: expected bare outer table scan in {details!r}"
        actual = _norm_rows(sql, conn.execute(sql, params).fetchall())
    assert actual == baseline[name], f"{name}: query output changed after indexing"
