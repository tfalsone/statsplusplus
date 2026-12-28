"""tests/test_rolling_xwoba.py: the contact-quality stat and the league reference of #145 slice 5.

Expected values are worked out by hand from result codes and weights.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest

from statsplusplus import rolling_stats as rs

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
LEAGUE = rs.LeagueWoba(weights=W, lg_woba=0.320, woba_scale=1.25)
K, BB, GO, AO, S, D, T, HR, HBP = 1, 2, 4, 5, 6, 7, 8, 9, 10


def rows(spec):
    """spec: (result, exit_velo, launch_angle, sac) per PA, in order."""
    return [{"pa_id": i + 1, "date": f"2034-04-{1 + i // 10:02d}", "time": 1905, "game_id": 1 + i // 4,
             "inning": i % 4 + 1, "outs": 0, "result": r, "sac": sac, "exit_velo": ev, "launch_angle": la}
            for i, (r, ev, la, sac) in enumerate(spec)]


def expected_of(row):
    """A stand-in for the fitted model: 0.5 for every batted ball."""
    if row["sac"] and row["result"] == GO:                  # a sacrifice hit is a bunt, not a batted ball
        return None
    if row["result"] in (GO, AO, S, D, T, HR) and row["exit_velo"] and row["launch_angle"] is not None:
        return 0.5
    return None


def test_a_batted_ball_counts_at_its_predicted_value_and_the_rest_at_what_happened():
    # 2 home runs (predicted 0.5 each), 1 walk (0.7), 1 strikeout (0), 1 ground out (predicted 0.5)
    r = rows([(HR, 105.0, 28, 0), (HR, 100.0, 30, 0), (BB, 0.0, 0, 0), (K, 0.0, 0, 0), (GO, 70.0, -10, 0)])
    out = rs.rolling_stat(r, 5, "xwoba", weights=LEAGUE, expected=expected_of)
    assert out.current == pytest.approx((0.5 + 0.5 + 0.7 + 0 + 0.5) / 5)
    assert out.season == pytest.approx(out.current)


def test_a_batted_ball_with_no_velocity_counts_at_its_actual_value():
    r = rows([(HR, None, None, 0), (GO, 70.0, -10, 0)])
    out = rs.rolling_stat(r, 2, "xwoba", weights=LEAGUE, expected=expected_of)
    assert out.current == pytest.approx((2.0 + 0.5) / 2)


def test_the_denominator_is_the_one_wOBA_uses():
    # one sacrifice fly (flagged air out) stays in the denominator; one sacrifice hit (flagged ground out) leaves it
    r = rows([(AO, 90.0, 20, 1), (GO, 40.0, -50, 1), (S, 95.0, 12, 0)])
    x = rs.rolling_stat(r, 3, "xwoba", weights=LEAGUE, expected=expected_of)
    w = rs.rolling_stat(r, 3, "woba", weights=LEAGUE)
    assert x.current == pytest.approx((0.5 + 0.5) / 2)              # air out + single; the bunt is not counted
    assert w.current == pytest.approx(0.9 / 2)


def test_xwoba_needs_weights_and_a_model():
    r = rows([(S, 95.0, 12, 0)])
    with pytest.raises(ValueError):
        rs.rolling_stat(r, 1, "xwoba", weights=LEAGUE)
    with pytest.raises(ValueError):
        rs.rolling_stat(r, 1, "xwoba", expected=expected_of)


def test_a_player_series_has_no_calibrated_league_value_for_contact_quality():
    r = rows([(S, 95.0, 12, 0)] * 3)
    assert rs.rolling_stat(r, 1, "woba", weights=LEAGUE).league == 0.320       # the calibration's last full season
    assert rs.rolling_stat(r, 1, "xwoba", weights=LEAGUE, expected=expected_of).league is None


def test_xwoba_has_the_direction_and_the_note_of_woba():
    r = rows([(S, 95.0, 12, 0)] * 3)
    hit = rs.rolling_stat(r, 1, "xwoba", weights=LEAGUE, expected=expected_of)
    pit = rs.rolling_stat(r, 1, "xwoba", weights=LEAGUE, expected=expected_of, side="pitcher")
    assert hit.higher_is_better is True and pit.higher_is_better is False and pit.unit == "BF"
    assert "intentional" in rs.NOTES["xwoba"].lower()
    assert "xwoba" in rs.ALL_STATS and "xwoba" not in rs.STATS


def test_xwoba_trend_has_one_point_per_pa_from_the_first_full_window():
    r = rows([(S, 95.0, 12, 0)] * 6)
    out = rs.rolling_stat(r, 4, "xwoba", weights=LEAGUE, expected=expected_of)
    assert [p.pa for p in out.points] == [4, 5, 6] and all(p.value == pytest.approx(0.5) for p in out.points)


def test_a_short_series_has_a_count_and_no_value_for_xwoba_too():
    out = rs.rolling_stat(rows([(S, 95.0, 12, 0)] * 3), 25, "xwoba", weights=LEAGUE, expected=expected_of)
    assert out.enough is False and out.label == "3 PA" and out.current is None and out.points == ()


# --- the league reference, from the league's own result mix


def test_league_stat_is_the_stat_of_the_whole_mix():
    # (result, sacrifice flag, count): 60 singles, 30 strikeouts, 10 walks
    mix = [(S, 0, 60), (K, 0, 30), (BB, 0, 10)]
    assert rs.league_stat(mix, "woba", weights=LEAGUE) == pytest.approx((0.9 * 60 + 0.7 * 10) / 100)
    assert rs.league_stat(mix, "k_pct") == pytest.approx(0.30)
    assert rs.league_stat(mix, "bb_pct") == pytest.approx(0.10)
    # avg: 60 hits in 90 at-bats; obp: 70 on base in 100; slg: 60 bases in 90
    assert rs.league_stat(mix, "ops") == pytest.approx(70 / 100 + 60 / 90)


def test_the_league_reference_of_contact_quality_swaps_the_balls_in_play_for_their_modelled_value():
    # 60 singles (0.9 each, 54.0) and 10 walks (7.0) and 30 strikeouts; the model gives the 60 balls 0.5 each (30.0)
    mix = [(S, 0, 60), (K, 0, 30), (BB, 0, 10)]
    got = rs.league_stat(mix, "xwoba", weights=LEAGUE, batted=(30.0, 54.0))      # (modelled sum, actual sum)
    assert got == pytest.approx((54.0 + 7.0 - 54.0 + 30.0) / 100)
    assert got != pytest.approx(rs.league_stat(mix, "woba", weights=LEAGUE))
    assert rs.league_stat(mix, "xwoba", weights=LEAGUE) is None                   # no model: no value, not wOBA by another name


def test_league_stat_counts_a_flagged_air_out_as_a_sacrifice_fly():
    mix = [(S, 0, 10), (AO, 1, 10)]                       # the sacrifice flies stay in the denominator
    assert rs.league_stat(mix, "woba", weights=LEAGUE) == pytest.approx(0.9 * 10 / 20)


def test_league_stat_needs_weights_for_woba_and_is_none_for_an_empty_mix():
    assert rs.league_stat([(S, 0, 5)], "woba") is None
    assert rs.league_stat([], "k_pct") is None
