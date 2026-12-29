"""tests/test_rolling_stats.py — the pure rolling-window stat module (#145 slice 3).

Every expected value is computed by hand in the test from the raw result codes, never by calling the module.
"""

import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest

from statsplusplus import rolling_stats as rs
from statsplusplus.data import atbats_ingest as ab
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data.db import get_connection, init_schema

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
LEAGUE = rs.LeagueWoba(weights=W, lg_woba=0.320, woba_scale=1.25)

K, BB, GO, AO, S, D, T, HR, HBP, ODD = 1, 2, 4, 5, 6, 7, 8, 9, 10, 11


def make_rows(codes, sacs=()):
    """PA rows in chronological order: four PAs a game, 80 a day."""
    sacs = set(sacs)
    return [{"pa_id": i + 1, "date": f"2034-04-{1 + i // 80:02d}", "time": 1905, "game_id": 1000 + i // 4,
             "inning": i % 4 + 1, "outs": 0, "result": c, "sac": 1 if i in sacs else 0}
            for i, c in enumerate(codes)]


def hand_woba(codes):
    """wOBA of a run of PAs with no sacrifices and no result 11: the denominator is every PA."""
    n = Counter(codes)
    num = 0.7 * n[BB] + 0.75 * n[HBP] + 0.9 * n[S] + 1.25 * n[D] + 1.6 * n[T] + 2.0 * n[HR]
    return num / len(codes)


# 220 PAs from a repeating 11-PA pattern shifted by a slow drift so the 25 / 100 / 200 windows differ
PATTERN = [K, BB, GO, AO, S, D, HR, GO, HBP, S, K]
CODES_220 = [PATTERN[i % 11] if i < 120 else [GO, K, AO, S, GO, BB, HR, K, D, GO, AO][i % 11] for i in range(220)]


def test_result_code_table_is_pinned():
    """The codes are inferred from a sample (docs/client_reference.md); one table, changed in one place."""
    t = rs.RESULT_CODES
    assert set(t) == {1, 2, 4, 5, 6, 7, 8, 9, 10, 11}
    assert t[K]["k"] and t[BB]["bb"] and t[HBP]["hbp"]
    assert (t[S]["tb"], t[D]["tb"], t[T]["tb"], t[HR]["tb"]) == (1, 2, 3, 4)
    assert all(t[c]["hit"] for c in (S, D, T, HR)) and not any(t[c]["hit"] for c in (K, BB, GO, AO, HBP, ODD))
    assert not t[ODD]["ab"] and not t[BB]["ab"] and not t[HBP]["ab"] and t[K]["ab"] and t[GO]["ab"]


def test_100_pa_value_is_the_hand_computed_woba_of_the_last_100():
    r = rs.rolling_stat(make_rows(CODES_220), 100, "woba", weights=LEAGUE)
    assert r.enough and r.n == 220 and r.unit == "PA"
    assert r.current == pytest.approx(hand_woba(CODES_220[-100:]))


def test_changing_the_window_changes_the_value():
    rows = make_rows(CODES_220)
    v25 = rs.rolling_stat(rows, 25, "woba", weights=LEAGUE).current
    v100 = rs.rolling_stat(rows, 100, "woba", weights=LEAGUE).current
    v200 = rs.rolling_stat(rows, 200, "woba", weights=LEAGUE).current
    assert v25 == pytest.approx(hand_woba(CODES_220[-25:]))
    assert v200 == pytest.approx(hand_woba(CODES_220[-200:]))
    assert len({round(v25, 6), round(v100, 6), round(v200, 6)}) == 3


def test_60_pa_shows_the_count_and_no_trend():
    r = rs.rolling_stat(make_rows(CODES_220[:60]), 100, "woba", weights=LEAGUE)
    assert not r.enough and r.n == 60 and r.label == "60 PA"
    assert r.current is None and r.points == ()
    assert r.season == pytest.approx(hand_woba(CODES_220[:60]))      # the season value is still known


def test_no_plate_appearances():
    r = rs.rolling_stat([], 100, "woba", weights=LEAGUE)
    assert r.n == 0 and not r.enough and r.points == () and r.season is None


def test_trend_has_one_point_per_pa_from_the_first_full_window():
    rows = make_rows(CODES_220)
    r = rs.rolling_stat(rows, 100, "woba", weights=LEAGUE)
    assert len(r.points) == 220 - 100 + 1
    first, last = r.points[0], r.points[-1]
    assert first.pa == 100 and first.value == pytest.approx(hand_woba(CODES_220[:100]))
    assert last.pa == 220 and last.value == pytest.approx(r.current)
    assert last.date == rows[-1]["date"]
    mid = r.points[40]
    assert mid.pa == 140 and mid.value == pytest.approx(hand_woba(CODES_220[40:140]))


def test_rate_stats_from_a_ten_pa_window():
    codes = [K, K, BB, S, D, HR, GO, AO, HBP, GO]
    rows = make_rows(codes, sacs={7, 9})       # the air out (SF) and the last ground out (SH) are sacrifices
    # AB = 10 PA - 1 BB - 1 HBP - 2 sacrifices = 6; H = 3; TB = 1 + 2 + 4 = 7; SF = 1 (the sacrifice air out)
    expect = {"avg": 3 / 6, "slg": 7 / 6, "obp": (3 + 1 + 1) / (6 + 1 + 1 + 1),
              "k_pct": 2 / 10, "bb_pct": 1 / 10}
    expect["ops"] = expect["obp"] + expect["slg"]
    expect["woba"] = (0.7 + 0.75 + 0.9 + 1.25 + 2.0) / (6 + 1 + 1 + 1)
    for stat, want in expect.items():
        assert rs.rolling_stat(rows, 10, stat, weights=LEAGUE).current == pytest.approx(want), stat


def test_the_odd_result_is_a_pa_but_not_an_at_bat_or_in_woba():
    rows = make_rows([S, ODD, K, GO])
    assert rs.rolling_stat(rows, 4, "avg").current == pytest.approx(1 / 3)
    assert rs.rolling_stat(rows, 4, "k_pct").current == pytest.approx(1 / 4)
    assert rs.rolling_stat(rows, 4, "woba", weights=LEAGUE).current == pytest.approx(0.9 / 3)


def test_a_window_with_no_at_bats_has_no_average():
    rows = make_rows([BB, BB, HBP, BB])
    assert rs.rolling_stat(rows, 4, "avg").current is None
    assert rs.rolling_stat(rows, 4, "bb_pct").current == pytest.approx(0.75)


def test_unknown_result_codes_count_as_a_pa_only():
    rows = make_rows([S, 99, K, GO])
    assert rs.rolling_stat(rows, 4, "k_pct").current == pytest.approx(1 / 4)
    assert rs.rolling_stat(rows, 4, "avg").current == pytest.approx(1 / 3)


def test_woba_needs_the_league_weights_but_other_stats_do_not():
    rows = make_rows(CODES_220)
    with pytest.raises(ValueError):
        rs.rolling_stat(rows, 100, "woba")
    assert rs.rolling_stat(rows, 100, "k_pct").current is not None


def test_the_league_reference_is_the_calibrated_league_woba_only_for_woba():
    rows = make_rows(CODES_220)
    assert rs.rolling_stat(rows, 100, "woba", weights=LEAGUE).league == 0.320
    assert rs.rolling_stat(rows, 100, "ops", weights=LEAGUE).league is None
    heavier = rs.LeagueWoba(weights={**W, "hr": 3.0}, lg_woba=0.3, woba_scale=1.2)
    assert rs.rolling_stat(rows, 100, "woba", weights=heavier).current > rs.rolling_stat(rows, 100, "woba", weights=LEAGUE).current


def test_pitchers_are_counted_in_batters_faced():
    r = rs.rolling_stat(make_rows(CODES_220[:60]), 25, "k_pct", side="pitcher")
    assert r.unit == "BF" and r.enough
    short = rs.rolling_stat(make_rows(CODES_220[:10]), 25, "k_pct", side="pitcher")
    assert short.label == "10 BF" and not short.enough
    assert r.current == pytest.approx(sum(1 for c in CODES_220[35:60] if c == K) / 25)


def test_input_order_does_not_matter():
    rows = make_rows(CODES_220)
    shuffled = rows[:]
    random.Random(7).shuffle(shuffled)
    r = rs.rolling_stat(shuffled, 100, "woba", weights=LEAGUE)
    assert r.current == pytest.approx(hand_woba(CODES_220[-100:]))          # an independent value, not a self-comparison
    assert r == rs.rolling_stat(rows, 100, "woba", weights=LEAGUE)


def test_order_is_date_time_game_inning_outs_then_id():
    # ids deliberately run against the game order: the API id is not chronological
    a = {"pa_id": 9, "date": "2034-04-01", "time": 1305, "game_id": 5, "inning": 1, "outs": 0, "result": K, "sac": 0}
    b = {"pa_id": 1, "date": "2034-04-01", "time": 1905, "game_id": 4, "inning": 1, "outs": 0, "result": S, "sac": 0}
    c = {"pa_id": 5, "date": "2034-04-02", "time": 1305, "game_id": 3, "inning": 1, "outs": 0, "result": BB, "sac": 0}
    d = {"pa_id": 2, "date": "2034-04-02", "time": 1305, "game_id": 3, "inning": 2, "outs": 1, "result": D, "sac": 0}
    e = {"pa_id": 3, "date": "2034-04-02", "time": 1305, "game_id": 3, "inning": 2, "outs": 2, "result": T, "sac": 0}
    assert [r["pa_id"] for r in rs.ordered([e, d, c, b, a])] == [9, 1, 5, 2, 3]


def test_known_tie_a_batter_twice_in_one_inning_falls_back_to_the_id():
    """Same game, inning and outs: only the id separates the two PAs, and it is not guaranteed chronological."""
    x = {"pa_id": 7, "date": "2034-04-01", "time": 1905, "game_id": 4, "inning": 3, "outs": 2, "result": K, "sac": 0}
    y = {"pa_id": 6, "date": "2034-04-01", "time": 1905, "game_id": 4, "inning": 3, "outs": 2, "result": S, "sac": 0}
    assert [r["pa_id"] for r in rs.ordered([x, y])] == [6, 7]


def test_bad_inputs_are_rejected():
    rows = make_rows(CODES_220[:30])
    for window in (0, -5):
        with pytest.raises(ValueError):
            rs.rolling_stat(rows, window, "avg")
    with pytest.raises(ValueError):
        rs.rolling_stat(rows, 25, "xwoba")
    with pytest.raises(ValueError):
        rs.rolling_stat(rows, 25, "avg", side="umpire")
    assert rs.WINDOWS == (25, 50, 100, 200) and "woba" in rs.STATS


@pytest.fixture
def league_dir(tmp_path):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    return d


def api_row(pa_id, batter, pitcher, team, date, result, game=1, inning=1, outs=0, sac=0, game_type=0):
    return {"id": pa_id, "player_id": batter, "pitcher_id": pitcher, "team_id": team, "game_id": game, "date": date,
            "time": 1905, "game_type": game_type, "inning": inning, "outs": outs, "result": result, "sac": sac,
            "hit_loc": 0, "hit_xy": 255, "exit_velo": 0.0, "launch_angle": 0, "sprint_speed": 0}


def seed(league_dir, rows):
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, rows)
    conn.commit()
    conn.close()


def test_reader_returns_one_series_for_a_traded_player_in_order(league_dir):
    seed(league_dir, [
        api_row(3, 50, 900, 11, "2034-05-02", HR, game=30),      # after the trade, a different team
        api_row(1, 50, 901, 10, "2034-04-01", S, game=10),
        api_row(2, 50, 902, 10, "2034-04-02", K, game=20),
        api_row(4, 51, 900, 12, "2034-04-01", BB, game=10),      # another player
    ])
    conn = get_connection(league_dir)
    changes = conn.total_changes
    series = reader.load_series(conn, 50)
    assert conn.total_changes == changes                      # read-only
    conn.close()
    rows = series.rows
    assert [r["pa_id"] for r in rows] == [1, 2, 3]
    assert {r["team_id"] for r in rows} == {10, 11}


def test_reader_defaults_to_the_players_latest_season_and_can_pick_one(league_dir):
    seed(league_dir, [api_row(1, 50, 900, 10, "2033-09-01", S), api_row(2, 50, 900, 10, "2034-04-01", K),
                      api_row(3, 50, 900, 10, "2034-04-02", BB, game=2)])
    conn = get_connection(league_dir)
    assert [r["pa_id"] for r in reader.load_series(conn, 50).rows] == [2, 3]
    assert [r["pa_id"] for r in reader.load_series(conn, 50, year=2033).rows] == [1]
    assert reader.load_series(conn, 999).rows == ()
    conn.close()


def test_reader_loads_a_pitchers_batters_faced(league_dir):
    seed(league_dir, [api_row(1, 50, 900, 10, "2034-04-01", K), api_row(2, 51, 900, 10, "2034-04-01", S, game=2),
                      api_row(3, 50, 901, 10, "2034-04-01", BB, game=3)])
    conn = get_connection(league_dir)
    series = reader.load_series(conn, 900, side="pitcher")
    conn.close()
    assert [r["pa_id"] for r in series.rows] == [1, 2]
    r = rs.rolling_stat(series, 2, "k_pct")                  # the side travels with the series
    assert r.unit == "BF" and r.current == 0.5


def test_league_weights_come_from_the_calibration(league_dir):
    (league_dir / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.2547, "lg_woba": 0.3214, "woba_weights": W}}))
    got = reader.load_league_woba(league_dir)
    assert got == rs.LeagueWoba(weights=W, lg_woba=0.3214, woba_scale=1.2547)
    assert got.lg_woba_is_fallback is False


def test_league_weights_are_none_without_a_calibration(league_dir):
    assert reader.load_league_woba(league_dir) is None
    (league_dir / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"lg_woba": 0.32}}))
    assert reader.load_league_woba(league_dir) is None      # no weights: wOBA cannot be computed


def test_a_fallback_league_woba_is_flagged_and_not_shown_as_a_reference(league_dir):
    """Calibration writes 0.320 when it had no season of team stats; that is not the league's wOBA."""
    (league_dir / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.32, "woba_weights": W}}))
    got = reader.load_league_woba(league_dir)
    assert got.lg_woba_is_fallback is True and got.lg_woba is None
    assert rs.rolling_stat(make_rows(CODES_220), 100, "woba", weights=got).league is None


def test_the_woba_scale_is_optional():
    """It is carried for the later run-value conversion; rolling_stat never uses it."""
    bare = rs.LeagueWoba(weights=W, lg_woba=0.32)
    assert bare.woba_scale is None
    assert rs.rolling_stat(make_rows(CODES_220), 100, "woba", weights=bare).current is not None


def test_the_league_reference_is_labelled_as_the_last_full_season():
    assert "last full season" in rs.LEAGUE_REFERENCE_LABEL


# --- game types (F1)


def test_reader_keeps_regular_season_only(league_dir):
    """Spring training (2), the all-star game (4) and the showcase game (8) are not part of a season's line."""
    seed(league_dir, [api_row(1, 50, 900, 10, "2034-02-25", HR, game=1, game_type=2),
                      api_row(2, 50, 900, 10, "2034-04-01", S, game=2, game_type=0),
                      api_row(3, 50, 900, 10, "2034-07-11", HR, game=3, game_type=4),
                      api_row(4, 50, 900, 10, "2034-07-09", HR, game=4, game_type=8),
                      api_row(5, 50, 900, 10, "2034-04-02", K, game=5, game_type=0)])
    conn = get_connection(league_dir)
    rows = reader.load_series(conn, 50).rows
    conn.close()
    assert [r["pa_id"] for r in rows] == [2, 5]
    assert all(r["game_type"] == reader.REGULAR_SEASON for r in rows)
    assert rs.rolling_stat(rows, 2, "k_pct").current == 0.5


def test_a_veteran_early_in_the_season_gets_an_empty_current_series_not_last_seasons(league_dir):
    """2033 regular season stored, 2034 has only spring training so far: the current season is 2034, which is empty."""
    seed(league_dir, [api_row(1, 50, 900, 10, "2034-02-25", HR, game_type=2),
                      api_row(2, 50, 900, 10, "2033-09-01", S, game=2, game_type=0)])
    conn = get_connection(league_dir)
    current = reader.load_series(conn, 50)
    assert current.rows == () and current.year == 2034
    last = reader.load_series(conn, 50, year=2033)
    assert [r["pa_id"] for r in last.rows] == [2] and last.year == 2033
    nobody = reader.load_series(conn, 51)
    conn.close()
    assert nobody.rows == () and nobody.year is None


def test_a_player_whose_latest_rows_are_the_all_star_game_still_has_that_season_current(league_dir):
    seed(league_dir, [api_row(1, 50, 900, 10, "2034-07-11", HR, game_type=4),
                      api_row(2, 50, 900, 10, "2033-09-01", S, game=2, game_type=0)])
    conn = get_connection(league_dir)
    series = reader.load_series(conn, 50)
    conn.close()
    assert series.year == 2034 and series.rows == ()


def test_the_reader_refuses_an_unknown_side(league_dir):
    conn = get_connection(league_dir)
    with pytest.raises(ValueError):
        reader.load_series(conn, 50, side="umpire")
    conn.close()


# --- the sacrifice flag (F2)


def test_the_sacrifice_flag_removes_an_at_bat_only_from_an_out():
    """In the sample the flag appears on results 2, 4 and 5 only; a flagged walk stays a walk, a flagged hit a hit."""
    rows = make_rows([S, BB, K, GO, AO], sacs={0, 1, 2, 3, 4})
    r = {s: rs.rolling_stat(rows, 5, s).current for s in ("avg", "bb_pct", "k_pct")}
    # at-bats: the single (hit), the strikeout (flag ignored); the two flagged outs are not at-bats
    assert r["avg"] == pytest.approx(1 / 2)
    assert r["bb_pct"] == pytest.approx(1 / 5) and r["k_pct"] == pytest.approx(1 / 5)
    # the flagged air out is a sacrifice fly: it stays in the OBP denominator, the flagged ground out leaves it
    assert rs.rolling_stat(rows, 5, "obp").current == pytest.approx((1 + 1) / (2 + 1 + 0 + 1))


# --- one source for the side, direction, notes (F6, F3)


def test_the_side_comes_from_the_series_and_a_conflict_is_refused():
    rows = tuple(make_rows(CODES_220[:30]))
    series = rs.PaSeries(side="pitcher", rows=rows)
    assert rs.rolling_stat(series, 25, "k_pct").unit == "BF"
    assert rs.rolling_stat(series, 25, "k_pct", side="pitcher").unit == "BF"
    with pytest.raises(ValueError):
        rs.rolling_stat(series, 25, "k_pct", side="batter")
    assert rs.rolling_stat(list(rows), 25, "k_pct").unit == "PA"            # a plain list is a batter's by default


def test_direction_flag_follows_the_side():
    rows = make_rows(CODES_220)
    hitter = {s: rs.rolling_stat(rows, 50, s, weights=LEAGUE).higher_is_better for s in rs.STATS}
    assert hitter == {"woba": True, "ops": True, "avg": True, "obp": True, "slg": True, "bb_pct": True, "k_pct": False,
                      "k_minus_bb": False}
    pitcher = {s: rs.rolling_stat(rows, 50, s, weights=LEAGUE, side="pitcher").higher_is_better for s in rs.STATS}
    assert pitcher == {s: not v for s, v in hitter.items()}


def test_walk_based_stats_carry_the_intentional_walk_note():
    for stat in ("woba", "obp", "ops", "bb_pct"):
        assert "intentional" in rs.NOTES[stat].lower()
    assert "avg" not in rs.NOTES and "slg" not in rs.NOTES
