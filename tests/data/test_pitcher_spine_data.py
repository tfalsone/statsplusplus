"""Loader of MLB pitcher-seasons for the run spine (data/pitcher_spine_data.py) on a tiny synthetic league DB."""
from __future__ import annotations

import sqlite3

from statsplusplus.data.pitcher_spine_data import load_pitcher_seasons, snapshots_by_season
from statsplusplus.evaluation.pitcher_runs import fit_pitcher_run_space

RATING_COLS = ["stf", "mov", "ctrl", "fst", "snk", "crv", "sld", "chg", "splt", "cutt", "cir_chg", "scr", "frk", "kncrv", "knbl"]


def _db(with_hra: bool = True) -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE players (player_id INTEGER PRIMARY KEY, role INTEGER, date_of_birth TEXT)")
    cols = ", ".join(f"{k} INTEGER" for k in RATING_COLS + ["pot_" + k for k in RATING_COLS])
    c.execute(f"CREATE TABLE ratings_history (player_id INTEGER, snapshot_date TEXT, hra INTEGER, pbabip INTEGER, stm INTEGER, {cols})")
    c.execute("CREATE TABLE games (date TEXT, game_type INTEGER, played INTEGER)")
    c.execute("""CREATE TABLE mlb_pitching_stats (player_id INTEGER, year INTEGER, split_id INTEGER, ip REAL, bf INTEGER, k INTEGER,
                 bb INTEGER, hp INTEGER, hra INTEGER, ha INTEGER, ab INTEGER, sf INTEGER, r INTEGER, g INTEGER, gs INTEGER,
                 war REAL, ra9war REAL)""")
    for y, snap in ((2033, "2033-10-04"), (2034, "2034-10-07")):
        c.executemany("INSERT INTO games VALUES (?, 0, 1)", [(f"{y}-0{4 + i % 5}-{10 + i % 15}",) for i in range(2400)])
        c.execute("INSERT INTO games VALUES (?, 0, 1)", (f"{y}-10-02",))
        for pid in range(1, 81):
            sp = pid % 3 == 0
            c.execute("INSERT OR IGNORE INTO players VALUES (?, ?, '2005-01-01')", (pid, 11 if sp else 12))
            stf = 40 + pid % 30
            vals = [stf, stf, 45 + pid % 20] + [0] * (len(RATING_COLS) - 3)
            c.execute(f"INSERT INTO ratings_history VALUES (?, ?, ?, ?, ?, {', '.join('?' * (2 * len(RATING_COLS)))})",
                      (pid, snap, (50 + pid % 15) if with_hra else 0, 55, 60 if sp else 40, *vals, *vals))
            ip = 160.0 if sp else 60.0
            c.execute("INSERT INTO mlb_pitching_stats VALUES (?, ?, 1, ?, ?, 150, 50, 5, 20, 450, 600, 3, 70, ?, ?, 2.0, 3.0)",
                      (pid, y, ip, int(ip * 4.3), 30 if sp else 50, 30 if sp else 0))
    c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl) VALUES (1, '2034-03-17', 50, 50, 50)")
    return c


def test_snapshots_follow_the_last_game() -> None:
    assert snapshots_by_season(_db(), "20-80") == {2033: "2033-10-04", 2034: "2034-10-07"}


def test_loader_builds_pitcher_seasons_and_detects_the_ratings() -> None:
    d = load_pitcher_seasons(_db(), "20-80")
    assert d is not None
    assert d.movement_tool == "hra" and d.has_pbabip
    assert len(d.seasons) == 160 and {s.season for s in d.seasons} == {2033, 2034}
    s = next(x for x in d.seasons if x.pid == 3 and x.season == 2033)
    assert s.sp and s.gs == 30 and s.stamina == 60.0 and s.pbabip == 55.0
    assert s.war == 2.5 and s.bip == 600 - 150 - 20 + 3
    assert fit_pitcher_run_space(d.seasons, movement_tool=d.movement_tool, has_pbabip=d.has_pbabip) is not None


def test_a_league_without_hra_uses_the_movement_rating() -> None:
    d = load_pitcher_seasons(_db(with_hra=False), "20-80")
    assert d is not None and d.movement_tool == "movement"
    s = next(x for x in d.seasons if x.pid == 1)
    assert s.movement == 40 + 1 % 30


def test_no_matching_snapshot_gives_none() -> None:
    c = _db()
    c.execute("DELETE FROM ratings_history WHERE snapshot_date IN ('2033-10-04', '2034-10-07')")
    assert load_pitcher_seasons(c, "20-80") is None
