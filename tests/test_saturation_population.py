"""The saturation anchors are fitted on the documented population: full-time seasons over the calibration years."""
from __future__ import annotations

import sqlite3

import pytest

from statsplusplus.data.calibrate import _full_time_hitter_wars
from statsplusplus.data.pitcher_spine_data import full_time_pitcher_wars
from statsplusplus.evaluation import pitcher_runs as pr
from tests._pitcher_fixture import league


def _hitters() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE players (player_id INTEGER, role INTEGER)")
    c.execute("CREATE TABLE mlb_batting_stats (player_id INTEGER, year INTEGER, split_id INTEGER, pa INTEGER, war REAL)")
    c.executemany("INSERT INTO players VALUES (?, ?)", [(1, 0), (2, 0), (3, 0), (4, 11)])
    rows = [
        (1, 2034, 1, 300, 2.0), (1, 2034, 1, 250, 1.5),       # traded: two stints, 550 PA, 3.5 WAR in one season
        (2, 2034, 1, 499, 4.0),                                # not full time
        (2, 2033, 1, 600, 5.0),
        (3, 2030, 1, 650, 6.0),                                # outside the calibration window
        (3, 2032, 2, 650, 9.0),                                # a split row (split_id 2) is not a season
        (4, 2034, 1, 600, 3.0),                                # a pitcher
    ]
    c.executemany("INSERT INTO mlb_batting_stats VALUES (?, ?, ?, ?, ?)", rows)
    return c


def test_hitter_population_is_full_time_seasons_with_stints_summed_in_the_window() -> None:
    # WAR per 600 PA, the anchor sample's basis (STATUS §3bb): 3.5 WAR in 550 PA -> 3.82; 5.0 in 600 -> 5.0 (was [3.5, 5.0]).
    assert sorted(_full_time_hitter_wars(_hitters(), 2035)) == pytest.approx([3.5 * 600 / 550, 5.0])


def test_pitcher_population_is_full_time_role_seasons_from_stats_alone() -> None:
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE mlb_pitching_stats (player_id INTEGER, year INTEGER, split_id INTEGER, outs INTEGER, "
              "war REAL, ra9war REAL, g INTEGER, gs INTEGER)")
    c.executemany("INSERT INTO mlb_pitching_stats VALUES (?, ?, 1, ?, ?, ?, ?, ?)", [
        (1, 2034, 3 * 180, 3.0, 5.0, 30, 30),     # starter, 180 IP: blended 4.0
        (2, 2034, 3 * 90, 2.0, 2.0, 20, 20),      # a starter under 100 IP: out
        (3, 2034, 3 * 60, 1.0, 2.0, 60, 0),       # reliever, 60 IP: blended 1.5
        (4, 2034, 3 * 30, 1.0, 1.0, 40, 0),       # reliever under 40 IP: out
        (5, 2030, 3 * 180, 3.0, 3.0, 30, 30),     # outside the years
    ])
    assert full_time_pitcher_wars(c, 2032, 2034) == {"SP": [4.0], "RP": [1.5]}


def test_fit_saturation_takes_the_top_from_the_given_population_and_keeps_the_rest() -> None:
    seasons = league(n=250, years=(2034,))
    wars = {"SP": [float(i) / 10 for i in range(100)], "RP": [float(i) / 40 for i in range(100)]}
    own, sat = pr.fit_saturation(seasons), pr.fit_saturation(seasons, wars)
    assert sat["SP"].sat_top == pytest.approx(9.8, abs=0.11) and sat["RP"].sat_top == pytest.approx(2.45, abs=0.05)
    for role in ("SP", "RP"):
        assert (sat[role].sat_bot, sat[role].sat_mid, sat[role].sat_bot_shrunk) == (own[role].sat_bot, own[role].sat_mid, own[role].sat_bot_shrunk)
        assert sat[role].n == own[role].n
