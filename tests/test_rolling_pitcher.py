"""tests/test_rolling_pitcher.py: the pitcher-only rolling stats, K-BB% and FIP (#145). Expected values are worked out by hand."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from statsplusplus import rolling_stats as rs

K, BB, GO, AO, S, HR, HBP = 1, 2, 4, 5, 6, 9, 10


def rows(codes, outs=None):
    """Pitcher rows in order; ``outs`` is the outs made on each (default: one on a strikeout, ground out or air out)."""
    made = outs if outs is not None else [1 if c in (K, GO, AO) else 0 for c in codes]
    return [{"pa_id": i + 1, "date": f"2034-04-{1 + i // 4:02d}", "time": 1905, "game_id": 100 + i // 4, "inning": 1, "outs": 0,
             "result": c, "sac": 0, "outs_made": o} for i, (c, o) in enumerate(zip(codes, made))]


def test_k_minus_bb_is_strikeouts_minus_walks_over_batters_faced():
    codes = [K, K, BB, GO, AO, K, BB, S]                                   # 3 strikeouts, 2 walks, 8 batters faced
    r = rs.rolling_stat(rows(codes), 8, "k_minus_bb", side="pitcher")
    assert r.current == pytest.approx((3 - 2) / 8) and r.season == pytest.approx(0.125)
    last4 = rs.rolling_stat(rows(codes), 4, "k_minus_bb", side="pitcher")  # AO, K, BB, S: 1 - 1
    assert last4.current == pytest.approx(0.0)
    windows = rs.rolling_stat(rows(codes), 6, "k_minus_bb", side="pitcher").points      # K K BB GO AO K, K BB GO AO K BB, BB GO AO K BB S
    assert [round(p.value, 4) for p in windows] == [round(2 / 6, 4), 0.0, round(-1 / 6, 4)]


def test_a_pitcher_is_better_with_a_higher_k_minus_bb_and_a_lower_fip():
    assert rs.higher_is_better("k_minus_bb", "pitcher") is True and rs.higher_is_better("k_minus_bb", "batter") is False
    assert rs.higher_is_better("fip", "pitcher") is False


def test_fip_is_thirteen_home_runs_three_walks_and_hit_batters_minus_two_strikeouts_per_inning_plus_the_constant():
    # 16 batters: 7 strikeouts, 1 walk, 1 hit batter, 1 home run, a single, 3 ground outs and 2 air outs; 12 outs: 4 innings
    codes = [K, K, K, BB, HBP, HR, GO, AO, S, K, K, K, K, GO, GO, AO]
    assert sum(1 for c in codes if c in (K, GO, AO)) == 12
    r = rs.rolling_stat(rows(codes), 16, "fip", side="pitcher", fip_constant=3.2)
    assert r.current == pytest.approx((13 * 1 + 3 * 2 - 2 * 7) / 4 + 3.2) == pytest.approx(4.45)
    assert r.points[0].value == r.current                                         # one window: the whole series
    short = rs.rolling_stat(rows(codes), 8, "fip", side="pitcher", fip_constant=3.2)    # K K K BB HBP HR GO AO: 5 outs: too few
    assert short.points[0].value is None


def test_the_innings_come_from_the_outs_made_not_from_the_results():
    codes = [GO, K, HR, GO] + [K] * 10                                            # 11 strikeouts, a home run, and the rest
    double_play = rs.rolling_stat(rows(codes, outs=[2, 1, 0, 1] + [1] * 10), 14, "fip", side="pitcher", fip_constant=0.0)
    plain = rs.rolling_stat(rows(codes, outs=[1, 1, 0, 1] + [1] * 10), 14, "fip", side="pitcher", fip_constant=0.0)
    assert double_play.current == pytest.approx((13 - 2 * 11) / (14 / 3)) and plain.current == pytest.approx((13 - 2 * 11) / (13 / 3))


def test_fip_with_no_outs_in_the_window_has_no_value():
    r = rs.rolling_stat(rows([BB, S, HR], outs=[0, 0, 0]), 3, "fip", side="pitcher", fip_constant=3.0)
    assert r.current is None


def test_fip_needs_the_constant():
    with pytest.raises(ValueError, match="constant"):
        rs.rolling_stat(rows([K, K, K]), 3, "fip", side="pitcher")


def test_the_league_value_of_k_minus_bb_counts_the_same_way_and_fip_is_left_to_the_caller():
    mix = [(K, 0, 30), (BB, 0, 10), (GO, 0, 60)]
    assert rs.league_stat(mix, "k_minus_bb") == pytest.approx((30 - 10) / 100)
    assert rs.league_stat(mix, "fip") is None


# --- a window with too few outs has no FIP (it would swing wildly or go negative)


def test_a_window_holding_fewer_than_twelve_outs_has_no_fip():
    """Two home runs and eight walks around eight strikeouts: 8 outs. Worked out, (13 x 2 + 3 x 8 - 2 x 8) / (8 / 3) = 12.75 runs
    per 9 plus the constant, a number nobody should read. One out short of 12 is still None; 12 is a value."""
    bad = [HR, HR] + [BB] * 8 + [K] * 8                                      # 18 batters, 8 outs
    assert rs.MIN_FIP_OUTS == 12
    r = rs.rolling_stat(rows(bad), 18, "fip", side="pitcher", fip_constant=3.0)
    assert r.current is None and r.season is None
    eleven = [HR, HR] + [BB] * 8 + [K] * 11
    assert rs.rolling_stat(rows(eleven), 21, "fip", side="pitcher", fip_constant=3.0).current is None
    twelve = [HR, HR] + [BB] * 8 + [K] * 12                                  # 12 outs: (26 + 24 - 24) / 4 + 3
    assert rs.rolling_stat(rows(twelve), 22, "fip", side="pitcher", fip_constant=3.0).current == pytest.approx(26 / 4 + 3.0)


def test_the_rolling_line_has_a_gap_where_the_window_is_too_thin_and_values_after_it():
    codes = [BB] * 15 + [K] * 20                                             # outs in a 15-batter window ending at batter hi: max(0, hi - 15)
    pts = rs.rolling_stat(rows(codes), 15, "fip", side="pitcher", fip_constant=3.0).points
    assert [p.pa for p in pts if p.value is None] == list(range(15, 27))      # 12 windows with 0 to 11 outs
    assert pts[12].pa == 27 and pts[12].value is not None
    assert pts[-1].pa == 35 and pts[-1].value == pytest.approx(-2 * 15 / 5 + 3.0)      # 15 strikeouts, 15 outs, 5 innings


def test_a_normal_window_keeps_its_value():
    codes = [K, K, K, GO, AO, S, K, K, GO, BB, K, K, HR, GO, AO, K]          # 16 batters: 12 strikeouts and ground or air outs... counted below
    made = [1 if c in (K, GO, AO) else 0 for c in codes]
    assert sum(made) == 13 >= rs.MIN_FIP_OUTS
    k, hr, bb = codes.count(K), codes.count(HR), codes.count(BB)
    r = rs.rolling_stat(rows(codes), 16, "fip", side="pitcher", fip_constant=3.0)
    assert r.current == pytest.approx((13 * hr + 3 * bb - 2 * k) / (13 / 3) + 3.0)


def test_the_missing_constant_is_an_error_of_its_own_not_an_assertion():
    with pytest.raises(ValueError, match="constant"):
        rs._value("fip", {"hr": 1, "bb": 0, "hbp": 0, "k": 0, "outs": 30}, None, None)
