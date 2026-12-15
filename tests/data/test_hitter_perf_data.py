"""The hitters' MiLB panel line: OPS above the level, residualized on the ratings' projected wOBA (display only)."""

from __future__ import annotations

import sqlite3

import pytest

from statsplusplus.data.hitter_perf_data import hitter_performance_population


def _db(rows, woba, mlb_pa=None):
    c = sqlite3.connect(":memory:")
    c.execute("""CREATE TABLE batting_stats (player_id INT, year INT, split_id INT, league_id INT, pa INT, ab INT, h INT,
                 d INT, t INT, hr INT, bb INT, hbp INT, sf INT)""")
    c.execute("CREATE TABLE latest_ratings (player_id INT, proj_woba REAL)")
    for r in rows:
        c.execute("INSERT INTO batting_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", r)
    for pid, w in woba.items():
        c.execute("INSERT INTO latest_ratings VALUES (?,?)", (pid, w))
    for pid, pa in (mlb_pa or {}).items():
        c.execute("INSERT INTO batting_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (pid, 2034, 1, None, pa, pa, 0, 0, 0, 0, 0, 0, 0))
    return c


def test_residual_is_ops_above_the_level_net_of_the_ratings():
    # Three AA hitters (league 10) whose OPS rises with their projected wOBA, plus one who beats his ratings.
    line = lambda pid, h, lid=10, pa=400: (pid, 2034, 1, lid, pa, pa - 40, h, 20, 2, 10, 35, 3, 2)  # noqa: E731
    rows = [line(1, 90), line(2, 100), line(3, 110), line(4, 130),
            line(5, 120, lid=99),                 # a league with no level: skipped
            line(6, 140, pa=100),                 # under the PA floor: skipped
            line(7, 140)]                         # past the MLB sample cap: skipped
    woba = {1: .290, 2: .310, 3: .330, 4: .310, 5: .300, 6: .300, 7: .320}
    pop = hitter_performance_population(_db(rows, woba, {7: 200}), 2034, {10: 3})
    assert set(pop) == {1, 2, 3, 4}
    assert pop[4].resid > 0.05 > max(pop[1].resid, pop[2].resid, pop[3].resid)
    assert pop[4].level == 3 and pop[4].pa == 400
    assert sum(o.resid for o in pop.values()) == pytest.approx(0.0, abs=1e-9)


def test_level_played_most_is_the_line():
    rows = [(1, 2034, 1, 10, 200, 180, 50, 10, 1, 5, 15, 2, 1), (1, 2034, 1, 20, 300, 270, 80, 15, 2, 9, 25, 2, 2),
            (2, 2034, 1, 20, 300, 270, 70, 15, 2, 9, 25, 2, 2), (3, 2034, 1, 20, 300, 270, 60, 15, 2, 9, 25, 2, 2)]
    pop = hitter_performance_population(_db(rows, {1: .300, 2: .300, 3: .290}), 2034, {10: 3, 20: 2})
    assert pop[1].league_id == 20 and pop[1].level == 2
