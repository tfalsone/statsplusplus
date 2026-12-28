"""Scoring helpers of scripts/depth_chart_pa_accuracy.py (issue #28, slice 1: harness, no behavior change)."""
from __future__ import annotations

import depth_chart_pa_accuracy as h


def entry(pid, pa):
    return {"player_id": pid, "pa": pa}


def test_primary_position_prefers_most_played_fielding_spot():
    assert h.primary_position({4: 90, 6: 40}, 130) == "2B"


def test_primary_position_is_dh_when_non_fielding_games_lead():
    assert h.primary_position({3: 20}, 150) == "DH"


def test_primary_position_none_without_games():
    assert h.primary_position({}, 0) is None


def test_score_counts_within_100_and_slot_matches():
    result = {"SS": [entry(1, 600), entry(2, 50)], "2B": [entry(3, 600)], "DH": [entry(1, 0), entry(4, 300)]}
    actual = {1: 640, 2: 200, 3: 350, 4: 310}
    primary = {1: "SS", 2: "SS", 3: "2B", 4: "DH"}
    s = h.score_team_season(result, actual, primary)
    # player 1 (600 vs 640) and 4 (300 vs 310) are within 100; 2 (50 vs 200) and 3 (600 vs 350) are not
    assert (s["hitters"], s["within"]) == (4, 2)
    # starters: SS=1, 2B=3, DH=4 (the 0-PA first DH entry does not start); all match their primary slot
    assert (s["starters"], s["slot_hits"]) == (3, 3)


def test_multi_slot_starter_matches_only_his_primary_slot():
    result = {"2B": [entry(1, 300)], "SS": [entry(1, 300)]}
    s = h.score_team_season(result, {1: 600}, {1: "SS"})
    assert (s["starters"], s["slot_hits"]) == (2, 1)


def test_hitters_below_min_pa_on_both_sides_are_ignored():
    s = h.score_team_season({"C": [entry(1, 10)]}, {1: 20, 2: 10}, {})
    assert s["hitters"] == 0
