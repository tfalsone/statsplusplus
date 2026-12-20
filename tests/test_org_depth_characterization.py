"""Characterization of get_draft_org_depth and its free-agent need-flag consumer (#41 slice 1).

Pins today's behavior from a fixed player_evaluation fixture (the player_surplus and
prospect_fv views read it): per-position mlb/farm/total/ratio for one team, the
league-average normalization by num_teams, and ``_team_need_positions`` (ratio < 1.0).
Expected values below are hand-computed from the fixture rows, not read from the code.
"""

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "web"))

import offseason_queries
import team_queries
from statsplusplus.data.db import SCHEMA

ED = "2030-01-01"
NUM_TEAMS = 4

# (player_id, bucket, team_id, surplus) -- MLB rows (level 'MLB' => player_surplus view)
MLB_ROWS = [
    (1, "SS", 1, 10), (2, "SS", 1, 5), (3, "C", 1, 8), (4, "SP", 1, 20), (5, "COF", 1, 4),
    (6, "SS", 1, -3),   # negative surplus: excluded
    (7, "1B", 1, 0),    # zero surplus: excluded
    (8, "SS", 2, 30), (9, "3B", 2, 12), (10, "RP", 2, 6), (11, "COF", 2, 7), (12, "CF", 2, 4),
    (13, "C", 3, 4), (14, "1B", 3, 10),
    (15, "SP", 4, 8),
]
# (player_id, bucket, org_id, level, surplus, age, stat_confidence) -- minor-league prospects
FARM_ROWS = [
    (101, "SS", 1, "AA", 15, 21, 0.1), (102, "3B", 1, "A", 9, 20, 0.1), (103, "COF", 1, "AAA", 6, 22, 0.1),
    (104, "SS", 2, "AA", 5, 21, 0.1), (105, "SP", 2, "A", 10, 20, 0.1), (106, "3B", 3, "AA", 3, 22, 0.1),
    (107, "SS", 1, "AA", -4, 21, 0.1),    # negative prospect surplus: excluded
]


def _ins_eval(conn, pid, bucket, level, team, parent, surplus, age, conf, fv):
    conn.execute(
        "INSERT INTO player_evaluation (player_id, eval_date, name, bucket, age, level, team_id, "
        "parent_team_id, surplus, stat_confidence, fv) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (pid, ED, f"P{pid}", bucket, age, level, team, parent, surplus, conf, fv))


@pytest.fixture()
def depth_db(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    for pid, bucket, tid, surplus in MLB_ROWS:
        _ins_eval(conn, pid, bucket, "MLB", tid, 0, surplus, 28, 1.0, 50)
        conn.execute("INSERT INTO players (player_id, name, age, team_id, level) VALUES (?,?,?,?,'1')",
                     (pid, f"P{pid}", 28, tid))
    for pid, bucket, org, level, surplus, age, conf in FARM_ROWS:
        _ins_eval(conn, pid, bucket, level, org * 10, org, surplus, age, conf, 45)
        conn.execute("INSERT INTO players (player_id, name, age, team_id, parent_team_id, level) "
                     "VALUES (?,?,?,?,?,?)", (pid, f"P{pid}", age, org * 10, org, level))
    # An MLB-level player in prospect_fv is excluded from the farm sum (p.level = '1'),
    # as is a prospect past the view's age cap.
    _ins_eval(conn, 201, "RP", "MLB", 4, 0, 2, 24, 0.1, 50)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level) VALUES (201,'P201',24,4,'1')")
    _ins_eval(conn, 202, "SS", "AA", 10, 1, 100, 30, 0.1, 50)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, parent_team_id, level) "
                 "VALUES (202,'P202',30,10,1,'AA')")
    conn.commit()
    monkeypatch.setattr(team_queries, "get_db", lambda: conn)
    monkeypatch.setattr(team_queries, "mlb_team_ids", lambda: list(range(1, NUM_TEAMS + 1)))
    yield conn
    conn.close()


def test_team1_mlb_farm_total_ratio(depth_db):
    out = team_queries.get_draft_org_depth(1)
    assert list(out) == ["C", "1B", "2B", "3B", "SS", "LF/RF", "CF", "SP", "RP"]
    # League average per position = (league MLB + league farm positive surplus) / 4.
    # SS (45+20)/4=16.25  C 12/4=3  1B 10/4=2.5  3B (12+12)/4=6  LF/RF (11+6)/4=4.25
    # SP (28+10)/4=9.5  RP (6+2)/4=2  CF 4/4=1.0  2B 0
    expected = {
        "C": (8, 0, 8, 2.67),
        "1B": (0, 0, 0, 0.0),
        "2B": (0, 0, 0, 0.0),        # league avg 0 and total 0 -> 0.0
        "3B": (0, 9, 9, 1.5),
        "SS": (15, 15, 30, 1.85),
        "LF/RF": (4, 6, 10, 2.35),   # COF collapses into LF/RF
        "CF": (0, 0, 0, 0.0),
        "SP": (20, 0, 20, 2.11),
        "RP": (0, 0, 0, 0.0),
    }
    assert {p: (d["mlb"], d["farm"], d["total"], d["ratio"]) for p, d in out.items()} == expected


def test_other_team_ratios_use_same_league_average(depth_db):
    out = team_queries.get_draft_org_depth(2)
    # team 2: SS 30+5=35/16.25, 3B 12/6, RP 6/2, LF/RF 7/4.25, CF 4/1.0, SP 10/9.5
    assert {p: d["ratio"] for p, d in out.items()} == {
        "C": 0.0, "1B": 0.0, "2B": 0.0, "3B": 2.0, "SS": 2.15,
        "LF/RF": 1.65, "CF": 4.0, "SP": 1.05, "RP": 3.0}
    assert (out["SS"]["mlb"], out["SS"]["farm"]) == (30, 5)


def test_normalization_scales_with_num_teams(depth_db, monkeypatch):
    base = team_queries.get_draft_org_depth(1)["SS"]["ratio"]
    monkeypatch.setattr(team_queries, "mlb_team_ids", lambda: list(range(1, 9)))
    # Doubling num_teams halves the league average, so the ratio doubles (65/8=8.125; 30/8.125=3.69).
    out = team_queries.get_draft_org_depth(1)
    assert base == 1.85
    assert out["SS"]["ratio"] == 3.69
    assert (out["SS"]["mlb"], out["SS"]["farm"], out["SS"]["total"]) == (15, 15, 30)


def test_empty_team_num_teams_falls_back_to_16(depth_db, monkeypatch):
    monkeypatch.setattr(team_queries, "mlb_team_ids", lambda: [])
    # avg SS = 65/16 = 4.0625; team 1 total 30 -> 7.38
    assert team_queries.get_draft_org_depth(1)["SS"]["ratio"] == 7.38


def test_mlb_level_prospect_counts_only_on_mlb_side(depth_db):
    # Player 201 is in the prospect_fv view (young, low stat_confidence) but level '1': MLB side only.
    out = team_queries.get_draft_org_depth(4)
    assert (out["RP"]["mlb"], out["RP"]["farm"]) == (2, 0)


def test_team_without_rows_is_all_zero(depth_db):
    out = team_queries.get_draft_org_depth(99)
    assert all(d == {"mlb": 0, "farm": 0, "total": 0, "ratio": 0.0} for d in out.values())


def test_need_flag_consumer_flags_ratio_below_one(depth_db):
    # Team 1 ratios < 1.0: 1B, 2B, CF, RP (all 0.0). 3B at 1.5 is not a need.
    assert offseason_queries._team_need_positions(1) == {"1B", "2B", "CF", "RP"}
    # Team 2: SP at 1.05 is not a need (>= 1.0); C, 1B, 2B are.
    assert offseason_queries._team_need_positions(2) == {"C", "1B", "2B"}
