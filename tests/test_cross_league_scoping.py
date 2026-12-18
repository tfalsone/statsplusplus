"""Tests for cross-league (multi-top-league) scoping — Session 90.

A co-resident, non-primary top-level league (e.g. NPB in PPL — level=1,
player_league_id != primary) must NOT contaminate "our MLB": calibration,
positional medians, org-needs, and the mlb_* views. "MLB" = the primary league.

Covers:
  - primary_league_predicate(): no-op when None, correct clause+params otherwise.
  - mlb_* views exclude non-primary players' top-level stats when a primary is
    set (league_meta), and are a no-op when it isn't (backward compat).
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from statsplusplus.data.db import primary_league_predicate, init_schema


# ---------------------------------------------------------------------------
# primary_league_predicate
# ---------------------------------------------------------------------------

def test_predicate_noop_when_no_primary():
    clause, params = primary_league_predicate(None)
    assert clause == "1=1" and params == []


def test_predicate_scopes_when_primary_set():
    clause, params = primary_league_predicate(200)
    assert "player_league_id = ?" in clause
    assert "player_league_id = 0" in clause  # unsigned free-agent sentinel kept
    assert "IS NULL" not in clause           # NULL excluded once primary_league_id is set
    assert params == [200]


def test_predicate_custom_alias():
    clause, _ = primary_league_predicate(200, alias="pl")
    assert "pl.player_league_id" in clause


# ---------------------------------------------------------------------------
# mlb_* view scoping (via league_meta)
# ---------------------------------------------------------------------------

def _seed(tmp_path):
    """Minimal DB: 2 primary players, 1 NPB, 1 NULL-league; each with a
    top-level (league_id NULL) batting row."""
    ld = tmp_path
    (ld / "config").mkdir(parents=True, exist_ok=True)
    init_schema(ld)  # creates tables + league_meta + primary-scoped views
    conn = sqlite3.connect(ld / "league.db")
    conn.execute("INSERT INTO players (player_id, name, level, player_league_id) VALUES (1,'Prim A','1',200)")
    conn.execute("INSERT INTO players (player_id, name, level, player_league_id) VALUES (2,'Prim B','1',200)")
    conn.execute("INSERT INTO players (player_id, name, level, player_league_id) VALUES (3,'NPB',  '1',228)")
    conn.execute("INSERT INTO players (player_id, name, level, player_league_id) VALUES (4,'NullLg','1',NULL)")
    for pid in (1, 2, 3, 4):
        conn.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, league_id) "
                     "VALUES (?, 2034, 1, 1, NULL)", (pid,))
    conn.commit()
    return conn


def test_mlb_view_noop_without_primary(tmp_path):
    """No primary_league_id set → view includes all top-level stats (backward
    compat for single-top-league DBs)."""
    conn = _seed(tmp_path)
    # league_meta empty
    n = conn.execute("SELECT COUNT(*) FROM mlb_batting_stats").fetchone()[0]
    assert n == 4


def test_mlb_view_excludes_non_primary_when_set(tmp_path):
    """With primary=200, the NPB (228) player's top-level stats are excluded;
    primary and NULL-league players are kept."""
    conn = _seed(tmp_path)
    conn.execute("INSERT INTO league_meta (id, primary_league_id) VALUES (1, 200)")
    conn.commit()
    pids = {r[0] for r in conn.execute("SELECT player_id FROM mlb_batting_stats")}
    assert pids == {1, 2, 4}  # NPB (3) excluded; NULL-league (4) kept


# ---------------------------------------------------------------------------
# A veteran assigned to an affiliate keeps his MLB history (Phase 4 item 5)
# ---------------------------------------------------------------------------

AFFILIATE_AAA = 154


def _seed_assignments(tmp_path, with_settings: bool = True):
    """Primary 200 with an affiliate 154 (AAA). Gorski-shaped: current league = the affiliate, MLB stat rows
    (league_id NULL) from his years in the primary league plus an AAA row. NPB-shaped: current league = another
    top-level league (228), top-level stat rows of his own. Each has batting, pitching and fielding rows."""
    ld = tmp_path
    (ld / "config").mkdir(parents=True, exist_ok=True)
    if with_settings:
        (ld / "config" / "league_settings.json").write_text(
            '{"minor_leagues": [{"lid": %d, "name": "AAA", "level": 2, "abbr": "IL"}]}' % AFFILIATE_AAA)
    init_schema(ld)
    conn = sqlite3.connect(ld / "league.db")
    for pid, name, lid in ((1, "Regular", 200), (2, "Gorski", AFFILIATE_AAA), (3, "NPB", 228), (4, "Unsigned", 0)):
        conn.execute("INSERT INTO players (player_id, name, level, player_league_id) VALUES (?,?,?,?)",
                     (pid, name, "1" if pid != 2 else "2", lid))
        conn.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, league_id) VALUES (?, 2033, 1, 1, NULL)", (pid,))
        conn.execute("INSERT INTO pitching_stats (player_id, year, team_id, split_id, league_id) VALUES (?, 2033, 1, 1, NULL)", (pid,))
        conn.execute("INSERT INTO fielding_stats (player_id, year, team_id, position, league_id) VALUES (?, 2033, 1, 4, NULL)", (pid,))
    # his minor-league rows carry the affiliate's league id and are never MLB rows
    conn.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, league_id) VALUES (2, 2035, 9, 1, ?)", (AFFILIATE_AAA,))
    conn.execute("INSERT INTO league_meta (id, primary_league_id) VALUES (1, 200)")
    conn.commit()
    return conn


def _views(conn):
    return {v: {r[0] for r in conn.execute(f"SELECT player_id FROM {v}")}
            for v in ("mlb_batting_stats", "mlb_pitching_stats", "mlb_fielding_stats")}


def test_a_veteran_optioned_to_an_affiliate_keeps_his_mlb_rows(tmp_path):
    """Gorski-shaped: current league = the primary's own affiliate. His MLB rows stay in all three views, his minor-league
    row stays out; the NPB-shaped player (another top-level league) is still excluded; free agents are kept."""
    conn = _seed_assignments(tmp_path)
    for view, pids in _views(conn).items():
        assert pids == {1, 2, 4}, view            # Regular, Gorski, Unsigned; NPB (3) out
    assert conn.execute("SELECT COUNT(*) FROM mlb_batting_stats WHERE player_id = 2").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM batting_stats WHERE player_id = 2").fetchone()[0] == 2


def test_the_backfill_ignores_stat_rows_so_a_co_resident_foreign_league_is_not_an_affiliate(tmp_path):
    """R3#9: stat rows of a co-resident top-level league (a foreign league id) must not become affiliates."""
    ld = tmp_path
    (ld / "config").mkdir(parents=True, exist_ok=True)
    init_schema(ld)
    conn = sqlite3.connect(ld / "league.db")
    conn.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, league_id) VALUES (7, 2033, 9, 1, ?)", (AFFILIATE_AAA,))
    conn.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, league_id) VALUES (8, 2033, 10, 1, 228)")
    conn.commit()
    conn.close()
    (ld / "config" / "league_settings.json").write_text(json.dumps({"minor_leagues": [{"lid": AFFILIATE_AAA}]}))
    init_schema(ld)                                 # fills the empty table from the settings only
    conn = sqlite3.connect(ld / "league.db")
    assert {r[0] for r in conn.execute("SELECT league_id FROM affiliate_leagues")} == {AFFILIATE_AAA}
    init_schema(ld)                                 # a second run leaves it alone
    assert conn.execute("SELECT COUNT(*) FROM affiliate_leagues").fetchone()[0] == 1


def test_the_affiliates_are_backfilled_from_the_settings_file(tmp_path):
    conn = _seed_assignments(tmp_path, with_settings=True)
    assert {r[0] for r in conn.execute("SELECT league_id FROM affiliate_leagues")} == {AFFILIATE_AAA}


def test_without_a_primary_nothing_is_scoped_at_all(tmp_path):
    conn = _seed_assignments(tmp_path)
    conn.execute("DELETE FROM league_meta")
    conn.commit()
    for view, pids in _views(conn).items():
        assert pids == {1, 2, 3, 4}, view


def test_a_foreign_league_id_that_is_not_an_affiliate_stays_out(tmp_path):
    """The whitelist is the primary's affiliates only: a player assigned to any other league id (an NPB farm club, say)
    is excluded as before."""
    conn = _seed_assignments(tmp_path)
    conn.execute("INSERT INTO players (player_id, name, level, player_league_id) VALUES (5, 'NPB farm', '2', 229)")
    conn.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, league_id) VALUES (5, 2033, 1, 1, NULL)")
    conn.commit()
    assert 5 not in _views(conn)["mlb_batting_stats"]
