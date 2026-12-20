"""Depth-chart playing-time allocation (issue #28).

Pure-function tests on ``assign_diamond_positions`` and ``allocate_playing_time``
with hand-built inputs. The characterization block locks current behaviour; the
regression blocks pin the edge-case fixes.
"""
from __future__ import annotations

import pytest

from statsplusplus.projections import allocate_playing_time, assign_diamond_positions

# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def mk(pid, war, weight=1.0, **kw):
    d = {"player_id": pid, "name": f"P{pid}", "war_proj": war,
         "level_discount": 1.0, "pos_weight": weight}
    d.update(kw)
    return d


def roster():
    """Catcher platoon, a lone 1B, a utility man (pid 10) backing 2B/3B/SS,
    a star SS, and a DH-primary bat (pid 9) with a bench DH."""
    return {
        "C": [mk(1, 3.0), mk(2, 0.8)],
        "1B": [mk(3, 2.0)],
        "2B": [mk(4, 2.5), mk(10, 1.2, 0.34), mk(5, 0.5)],
        "3B": [mk(6, 2.0), mk(10, 1.2, 0.33)],
        "SS": [mk(7, 4.0), mk(10, 1.2, 0.33), mk(8, 0.4)],
        "DH": [mk(9, 2.5, 0.7), mk(11, 0.9, 0.9)],
    }


def pa_by_player(result):
    tot: dict = {}
    for entries in result.values():
        for p in entries:
            tot[p["player_id"]] = tot.get(p["player_id"], 0) + p["pa"]
    return tot


# --------------------------------------------------------------------------
# characterization: allocate_playing_time
# --------------------------------------------------------------------------

def test_allocate_per_player_pa_characterization():
    res = allocate_playing_time(roster())
    got = {pos: [(p["player_id"], p["pa"]) for p in v] for pos, v in res.items()}
    assert got == {
        "C": [(1, 499), (2, 189)],
        "1B": [(3, 620)],
        "2B": [(4, 629), (10, 43), (5, 18)],
        "3B": [(6, 620), (10, 69)],
        "SS": [(7, 654), (10, 26), (8, 9)],
        "LF": [], "CF": [], "RF": [],
        "DH": [(9, 660), (11, 29)],
    }


def test_allocate_position_sums_characterization():
    res = allocate_playing_time(roster())
    sums = {pos: sum(p["pa"] for p in v) for pos, v in res.items()}
    assert sums == {"C": 688, "1B": 620, "2B": 690, "3B": 689, "SS": 689,
                    "LF": 0, "CF": 0, "RF": 0, "DH": 689}


def test_allocate_utility_player_total_characterization():
    # utility man is a backup at three positions; his PA add up across them
    assert pa_by_player(allocate_playing_time(roster()))[10] == 43 + 69 + 26


def test_allocate_multi_position_starter_is_scaled_to_cap_characterization():
    # Star listed at three slots as the top-WAR player: scaled to ~one full season.
    pbp = {"2B": [mk(1, 4.0, 0.34), mk(2, 0.5)],
           "3B": [mk(1, 4.0, 0.33), mk(3, 0.5)],
           "SS": [mk(1, 4.0, 0.33), mk(4, 0.5)]}
    res = allocate_playing_time(pbp)
    star = sum(p["pa"] for v in res.values() for p in v if p["player_id"] == 1)
    assert star == pytest.approx(654, abs=2)
    # the starter is still ranked first at each slot
    assert all(res[pos][0]["player_id"] == 1 for pos in ("2B", "3B", "SS"))


def test_allocate_dh_primary_cap_characterization():
    res = allocate_playing_time({"DH": [mk(9, 6.0)]})
    assert res["DH"][0]["pa"] <= round(6200 / 9 * 0.98)


# --------------------------------------------------------------------------
# characterization: assign_diamond_positions
# --------------------------------------------------------------------------

def _as_dict(result):
    return {pos: w for pos, w in result}


def test_assign_ratings_fallback_without_fielding_data():
    out = _as_dict(assign_diamond_positions({"role": 0, "ss": 55, "second_b": 55}))
    assert out == pytest.approx({"SS": 0.5, "2B": 0.5})


def test_assign_weights_by_fielding_games():
    out = _as_dict(assign_diamond_positions({"role": 0}, {6: 100, 4: 20}, 130))
    assert out == pytest.approx({"SS": 100 / 120, "2B": 20 / 120})


def test_assign_dh_primary_player_with_field_time():
    out = _as_dict(assign_diamond_positions({"role": 0}, {3: 20}, 150))
    assert out["DH"] == pytest.approx(130 / 150)
    assert out["1B"] == pytest.approx(20 / 150)


def test_assign_single_position_bench_top_up_unchanged():
    # owner policy: 10% top-up of viable positions for a one-position bench player
    out = _as_dict(assign_diamond_positions(
        {"role": 0, "ss": 55, "second_b": 55}, {6: 10}, 10))
    assert out == pytest.approx({"SS": 10 / 11, "2B": 1 / 11})


def test_assign_pitchers_have_no_diamond_positions():
    assert assign_diamond_positions({"role": 11}) == []


# --------------------------------------------------------------------------
# edge case 1: every observed position is under the 3-game threshold
# --------------------------------------------------------------------------

_UTILITY = {"role": 0, "ss": 55, "second_b": 55, "third_b": 50, "first_b": 50,
            "lf": 50, "rf": 50}


def test_utility_man_with_2_2_2_games_is_weighted_by_observed_games():
    out = _as_dict(assign_diamond_positions(_UTILITY, {6: 2, 4: 2, 5: 2}, 6))
    assert out == pytest.approx({"SS": 1 / 3, "2B": 1 / 3, "3B": 1 / 3})


def test_sub_threshold_games_are_weighted_unevenly_by_games():
    out = _as_dict(assign_diamond_positions(_UTILITY, {6: 2, 4: 1}, 3))
    assert out == pytest.approx({"SS": 2 / 3, "2B": 1 / 3})


def test_dh_primary_remainder_follows_observed_sub_threshold_games():
    out = _as_dict(assign_diamond_positions(_UTILITY, {6: 2, 4: 2, 5: 1}, 40))
    assert out["DH"] == pytest.approx(35 / 40)
    assert out["SS"] == pytest.approx(0.125 * 2 / 5)
    assert out["2B"] == pytest.approx(0.125 * 2 / 5)
    assert out["3B"] == pytest.approx(0.125 * 1 / 5)
    assert set(out) == {"DH", "SS", "2B", "3B"}


def test_no_fielding_data_still_uses_ratings_fallback():
    out = _as_dict(assign_diamond_positions({"role": 0, "ss": 55, "second_b": 55}, {}, 0))
    assert out == pytest.approx({"SS": 0.5, "2B": 0.5})


def test_three_game_threshold_still_drops_thin_positions_when_others_qualify():
    out = _as_dict(assign_diamond_positions({"role": 0}, {6: 50, 4: 2}, 52))
    assert out == pytest.approx({"SS": 1.0})
