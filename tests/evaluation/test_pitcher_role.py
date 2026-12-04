"""Pitcher evaluation role (evaluation/pitcher_role.py) and its use in the inputs loader (pitcher evaluation step 4)."""
from __future__ import annotations

import sqlite3

from statsplusplus.evaluation.pitcher_role import arsenal_role, pitcher_role, usage_role


def test_usage_needs_the_innings_minimum_and_splits_at_half_starts() -> None:
    assert usage_role(30, 15, 90.0) == "SP" and usage_role(30, 14, 90.0) == "RP"
    assert usage_role(10, 10, 19.9) is None and usage_role(0, 0, 25.0) is None


def test_usage_beats_the_label_and_the_label_beats_the_arsenal() -> None:
    three = (60.0, 55.0, 45.0)
    assert pitcher_role("starter", "RP", three) == "RP"
    assert pitcher_role("reliever", "SP", ()) == "SP"
    assert pitcher_role("reliever", None, three) == "RP" and pitcher_role("closer", None, three) == "RP"
    assert pitcher_role("starter", None, ()) == "SP"


def test_arsenal_fallback_counts_pitches_at_potential_45() -> None:
    assert arsenal_role((45.0, 50.0, 70.0)) == "SP"
    assert arsenal_role((44.9, 50.0, 70.0, None)) == "RP"
    assert pitcher_role("position_player", None, (60.0, 60.0, 60.0)) == "SP"
    assert pitcher_role(None, None, (60.0, 60.0)) == "RP"


def test_stamina_is_never_used() -> None:
    # the shared assign_bucket sent low-stamina labelled starters to RP; pitcher_role ignores stamina entirely
    assert pitcher_role("starter", None, ()) == "SP"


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
