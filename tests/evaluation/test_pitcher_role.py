"""Pitcher evaluation role (evaluation/pitcher_role.py) and its use in the inputs loader (pitcher evaluation step 4)."""
from __future__ import annotations

import sqlite3

from statsplusplus.evaluation.pitcher_role import pitcher_role, pitcher_role_source, usage_role


def test_usage_needs_the_innings_minimum_and_splits_at_half_starts() -> None:
    assert usage_role(30, 15, 90.0) == "SP" and usage_role(30, 14, 90.0) == "RP"
    assert usage_role(10, 10, 19.9) is None and usage_role(0, 0, 25.0) is None


def test_usage_beats_the_label_and_the_label_beats_the_position() -> None:
    assert pitcher_role("starter", "RP", 1, 11) == "RP"
    assert pitcher_role("reliever", "SP", 1, 12) == "SP"
    assert pitcher_role("reliever", None, 1, 11) == "RP" and pitcher_role("closer", None, 1, 13) == "RP"
    assert pitcher_role("starter", None, 1, 12) == "SP"


def test_without_usage_or_label_the_listed_position_decides_else_sp() -> None:
    assert pitcher_role_source("position_player", None, 1, 11) == ("SP", "position")
    assert pitcher_role_source(None, None, "P", 0) == ("RP", "position")
    assert pitcher_role_source(None, None, 1, None) == ("RP", "position")
    assert pitcher_role_source(None, None, 10, 0) == ("SP", "default")
    assert pitcher_role_source("starter", None, 1, 11) == ("SP", "label")
    assert pitcher_role_source("starter", "RP", 1, 11) == ("RP", "usage")


def test_neither_stamina_nor_the_arsenal_is_an_input() -> None:
    # the shared assign_bucket sent low-stamina labelled starters to RP; the step 4 review also dropped the arsenal rule
    import inspect
    params = inspect.signature(pitcher_role).parameters
    assert set(params) == {"label", "usage", "position", "role_code"}


def test_loader_usage_reads_the_latest_season_then_the_prior() -> None:
    from statsplusplus.data.player_inputs import load_pitcher_usage
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE mlb_pitching_stats (player_id INT, year INT, split_id INT, g INT, gs INT, ip REAL)")
    c.executemany("INSERT INTO mlb_pitching_stats VALUES (?,?,?,?,?,?)", [
        (1, 2034, 1, 30, 30, 180.0),                          # starter last season
        (2, 2034, 1, 20, 20, 100.0), (2, 2035, 1, 25, 0, 30.0),  # moved to the pen this season (current decides)
        (3, 2035, 1, 4, 4, 15.0), (3, 2034, 1, 50, 0, 60.0),     # too few innings now: the prior season decides
        (4, 2033, 1, 30, 30, 180.0),                          # two seasons back: no usage
        (5, 2035, 2, 30, 30, 180.0),                          # not the overall split
    ])
    assert load_pitcher_usage(c) == {1: "SP", 2: "RP", 3: "RP"}
    assert load_pitcher_usage(c, [2, 4]) == {2: "RP"}
