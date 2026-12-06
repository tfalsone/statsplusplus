"""Depth-chart pitcher innings (pitcher evaluation step 7 review, D)."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

from statsplusplus.projections import DEFAULT_TEAM_IP, allocate_pitcher_time

ROOT = Path(__file__).resolve().parents[1]


def _arms(n: int, role: str) -> list[dict]:
    return [{"player_id": i, "name": f"{role}{i}", "war_proj": 2.0 - 0.1 * i, "level_discount": 1.0} for i in range(n)]


def test_league_staff_innings_replace_the_generic_split():
    sp, rp = allocate_pitcher_time(_arms(5, "S"), _arms(8, "R"), staff_ip=(1000.0, 340.0))
    assert sum(p["ip"] for p in sp) == pytest.approx(1000.0, abs=1.0)
    assert sum(p["ip"] for p in rp) == pytest.approx(340.0, abs=1.0)
    sp0, rp0 = allocate_pitcher_time(_arms(5, "S"), _arms(8, "R"))
    assert sum(p["ip"] for p in rp0) == pytest.approx(DEFAULT_TEAM_IP * 0.38, abs=1.0)


def test_staff_innings_come_from_complete_seasons_of_the_league():
    sys.path.insert(0, str(ROOT / "web"))
    from team_queries import _depth_chart_staff_ip  # type: ignore
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE pitching_stats (player_id INT, year INT, team_id INT, split_id INT, league_id INT, outs INT, "
              "g INT, gs INT)")
    rows = []
    for y in (2033, 2034):
        for t in range(4):
            for i in range(5):                                       # five starters, 200 IP each
                rows.append((t * 100 + i, y, t, 1, None, 600, 32, 32))
            for i in range(10):                                      # ten relievers, 60 .. 15 IP
                rows.append((t * 100 + 50 + i, y, t, 1, None, (60 - 5 * i) * 3, 50, 0))
    rows.append((999, 2035, 0, 1, None, 300, 5, 5))                  # a partial season: not complete
    c.executemany("INSERT INTO pitching_stats VALUES (?,?,?,?,?,?,?,?)", rows)
    sp, rp = _depth_chart_staff_ip(c, "test-league")
    assert sp == pytest.approx(1000.0) and rp == pytest.approx(sum(60 - 5 * i for i in range(8)))
