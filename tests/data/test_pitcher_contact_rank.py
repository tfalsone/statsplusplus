"""tests/data/test_pitcher_contact_rank.py: batted-ball percentile rows for the pitcher panel (#145).

A small fixture league with known per-pitcher sums, so every expected percentile is worked out by hand:
the share of cohort peers strictly below the value (after a lower-is-better value is negated), over cohort size minus one.
Starters are pitchers 1 to 6 (role 11), relievers 11 to 16 (role 12 and 13). All have 100 batted balls unless a test says otherwise.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_ROOT / "src"))

from statsplusplus.data import pitcher_contact_rank as pcr  # noqa: E402
from statsplusplus.data import plate_appearance_reader as reader  # noqa: E402
from statsplusplus.data.db import get_connection, init_schema  # noqa: E402

YEAR = 2034
STARTERS, RELIEVERS = [1, 2, 3, 4, 5, 6], [11, 12, 13, 14, 15, 16]
# mean exit velocity, hard-hit balls (of 100), barrels (of 100), xwOBA on contact, strikeouts, walks, batters faced
SP = {1: (85, 20, 2, .300, 200, 40, 800), 2: (86, 20, 4, .310, 190, 50, 800), 3: (87, 25, 6, .320, 180, 60, 800),
      4: (88, 25, 8, .330, 170, 70, 800), 5: (89, 30, 10, .340, 160, 80, 800), 6: (90, 35, 12, .350, 150, 90, 800)}
RP = {11: (84, 22, 1, .290, 90, 20, 300), 12: (85, 24, 3, .300, 80, 25, 300), 13: (86, 26, 5, .310, 70, 30, 300),
      14: (87, 28, 7, .320, 60, 35, 300), 15: (88, 30, 9, .330, 50, 40, 300), 16: (89, 32, 11, .340, 40, 45, 300)}


@pytest.fixture(autouse=True)
def _fresh_cache():
    pcr.clear_cache()
    yield
    pcr.clear_cache()


def _pa(conn, pa_id, pitcher, ev, la):
    conn.execute("INSERT INTO plate_appearances (pa_id, year, date, game_id, game_type, batter_id, pitcher_id, result, sac, exit_velo, launch_angle) "
                 "VALUES (?, ?, '2034-05-01', 1, 0, 900, ?, 6, 0, ?, ?)", (pa_id, YEAR, pitcher, ev, la))


def build(tmp_path, gate=True, bip=None, roles=None):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    conn = get_connection(d)
    bip = bip or {}
    n = 0
    for pid, (ev, hard, barrels, xw, k, bb, bf) in {**SP, **RP}.items():
        b = bip.get(pid, 100)
        role = (roles or {}).get(pid, 11 if pid in SP else 12 if pid % 2 else 13)
        conn.execute("INSERT INTO players (player_id, role) VALUES (?, ?)", (pid, role))
        conn.execute("INSERT INTO batted_ball_season (year, player_id, side, pa, bip, sum_ev, hard_n, sweet_n, barrel_n, gb_n, ld_n, fb_n, pu_n, sum_xwoba) "
                     "VALUES (?, ?, 'pitcher', ?, ?, ?, ?, 0, NULL, 0, 0, 0, 0, ?)", (YEAR, pid, b + 20, b, ev * b, hard * b / 100, xw * b if gate else None))
        conn.execute("INSERT INTO pitching_stats (player_id, year, split_id, league_id, k, bb, bf) VALUES (?, ?, 1, NULL, ?, ?, ?)", (pid, YEAR, k, bb, bf))
        for i in range(b):                                   # barrels are the Statcast tab's class, counted from the raw balls
            n += 1
            _pa(conn, n, pid, 100.0 if i < barrels else 70.0, 28 if i < barrels else 5)
    conn.execute("INSERT INTO batted_ball_league_season (year, pa, bip, hard_ev_cut, hard_share, sweet_lo, sweet_hi, gb_max, ld_max, fb_max, "
                 "gate_passed, source_sig, built_at) VALUES (?, 1, 1, 95, .25, 8, 32, 10, 25, 50, ?, 's', 't')", (YEAR, int(gate)))
    conn.commit()
    return conn


def by_label(rows):
    return {r["label"]: r for r in rows}


def test_starter_percentiles_by_hand_and_the_cohort_note(tmp_path):
    rows = by_label(pcr.rank_rows(build(tmp_path), 3, YEAR))
    assert [r["label"] for r in rows.values()] == ["Exit velo allowed", "Hard-hit % allowed", "Barrels allowed", "xwOBA on contact allowed", "K-BB%"]
    # lower is better: starter 3 (87 mph) has 88, 89 and 90 mph behind him: 3 of 5 peers worse -> 60
    assert rows["Exit velo allowed"]["pctile"] == 60
    # hard-hit counts 20 20 25 25 30 35: starter 3 (25) is tied with 4, so only 30 and 35 are worse -> 2/5
    assert rows["Hard-hit % allowed"]["pctile"] == 40
    assert rows["Barrels allowed"]["pctile"] == 60                 # 2 4 6 8 10 12 barrels
    assert rows["xwOBA on contact allowed"]["pctile"] == 60
    assert rows["Hard-hit % allowed"]["value"] == pytest.approx(25.0)
    assert rows["xwOBA on contact allowed"]["value"] == pytest.approx(.320)
    assert {r["group"] for r in rows.values()} == {"vs starters"}


def test_higher_is_better_for_k_minus_bb(tmp_path):
    conn = build(tmp_path)
    # K-BB% = 100 (K - BB) / BF: 20, 17.5, 15, 12.5, 10, 7.5 -> starter 1 leads, starter 6 trails
    assert by_label(pcr.rank_rows(conn, 1, YEAR))["K-BB%"]["pctile"] == 100
    assert by_label(pcr.rank_rows(conn, 6, YEAR))["K-BB%"]["pctile"] == 0
    assert by_label(pcr.rank_rows(conn, 4, YEAR))["K-BB%"]["value"] == pytest.approx(12.5)
    assert by_label(pcr.rank_rows(conn, 1, YEAR))["Exit velo allowed"]["pctile"] == 100      # lowest exit velocity is best
    assert by_label(pcr.rank_rows(conn, 6, YEAR))["Exit velo allowed"]["pctile"] == 0


def test_tied_values_share_the_rank_of_the_bottom_of_the_tie(tmp_path):
    rows = pcr.rank_rows(build(tmp_path), 1, YEAR)
    assert by_label(rows)["Hard-hit % allowed"]["pctile"] == 80                  # 1 and 2 tie at 20 and have four worse behind them
    assert by_label(pcr.rank_rows(build_again(tmp_path), 2, YEAR))["Hard-hit % allowed"]["pctile"] == 80


def build_again(tmp_path):
    return get_connection(tmp_path / "lg")


def test_relievers_are_ranked_against_relievers_only(tmp_path):
    conn = build(tmp_path)
    r = by_label(pcr.rank_rows(conn, 14, YEAR))
    assert {x["group"] for x in r.values()} == {"vs relievers"}
    # relievers 84..89 mph: 87 has 88 and 89 behind him -> 2/5. Against all twelve he would not land on 40.
    assert r["Exit velo allowed"]["pctile"] == 40
    assert r["K-BB%"]["pctile"] == 40                                           # 20.0 15.0 13.3 ... by hand: 11 12 13 14 15 16 -> 14 has 15, 16 behind
    assert pcr.rank_rows(conn, 14, YEAR)[0]["cohort_size"] == 6


def test_barrels_are_the_class_based_barrel_from_the_raw_balls(tmp_path):
    conn = build(tmp_path)
    assert reader.pitcher_barrel_counts(conn, YEAR)[3] == (6, 100)
    assert by_label(pcr.rank_rows(conn, 3, YEAR))["Barrels allowed"]["value"] == pytest.approx(6.0)


def test_a_failed_contact_model_drops_barrels_and_xwoba_only(tmp_path):
    rows = by_label(pcr.rank_rows(build(tmp_path, gate=False), 3, YEAR))
    assert list(rows) == ["Exit velo allowed", "Hard-hit % allowed", "K-BB%"]


def test_a_season_the_aggregate_does_not_hold_gives_no_rows(tmp_path):
    assert pcr.rank_rows(build(tmp_path), 3, YEAR - 1) == []


def test_no_aggregate_tables_gives_no_rows_and_no_error(tmp_path):
    conn = build(tmp_path)
    conn.execute("DROP TABLE batted_ball_league_season")
    assert pcr.rank_rows(conn, 3, YEAR) == []


def test_a_pitcher_under_fifty_batted_balls_gets_no_rows_and_is_not_a_peer(tmp_path):
    conn = build(tmp_path, bip={3: 49})
    assert pcr.rank_rows(conn, 3, YEAR) == []
    # starter 3 is out of the cohort: five peers left, so starter 1 (85 mph) is best of five -> 100, starter 6 -> 0
    assert by_label(pcr.rank_rows(conn, 1, YEAR))["Exit velo allowed"]["pctile"] == 100
    assert pcr.rank_rows(conn, 1, YEAR)[0]["cohort_size"] == 5
    assert by_label(pcr.rank_rows(conn, 4, YEAR))["Exit velo allowed"]["pctile"] == 50       # 5, 6 behind of 4 peers -> 2/4


def test_exactly_fifty_batted_balls_is_enough(tmp_path):
    assert pcr.rank_rows(build(tmp_path, bip={3: 50}), 3, YEAR)


def test_a_player_with_no_row_or_no_pitcher_role_gets_no_rows(tmp_path):
    conn = build(tmp_path)
    assert pcr.rank_rows(conn, 999, YEAR) == []
    conn.execute("UPDATE players SET role = 0 WHERE player_id = 3")
    pcr.clear_cache()
    assert pcr.rank_rows(conn, 3, YEAR) == []


def test_a_cohort_smaller_than_the_minimum_is_left_out(tmp_path):
    conn = build(tmp_path, bip={2: 10, 3: 10})                       # four starters left: below MIN_COHORT (5)
    assert pcr.MIN_COHORT == 5
    assert pcr.rank_rows(conn, 1, YEAR) == []
    assert pcr.rank_rows(conn, 11, YEAR)                              # the relievers are unaffected


def test_a_cohort_of_one_is_left_out(tmp_path):
    conn = build(tmp_path, bip={2: 0, 3: 0, 4: 0, 5: 0, 6: 0})
    assert pcr.rank_rows(conn, 1, YEAR) == []


def test_no_pitching_line_drops_only_k_minus_bb(tmp_path):
    conn = build(tmp_path)
    conn.execute("DELETE FROM pitching_stats WHERE player_id = 3")
    pcr.clear_cache()
    assert "K-BB%" not in by_label(pcr.rank_rows(conn, 3, YEAR))


def test_the_number_of_queries_does_not_grow_with_the_pool(tmp_path):
    conn = build(tmp_path)
    seen = []
    conn.set_trace_callback(seen.append)
    pcr.rank_rows(conn, 3, YEAR)
    small = len(seen)
    for pid in range(100, 160):                                        # sixty more starters
        conn.execute("INSERT INTO players (player_id, role) VALUES (?, 11)", (pid,))
        conn.execute("INSERT INTO batted_ball_season (year, player_id, side, pa, bip, sum_ev, hard_n, sweet_n, gb_n, ld_n, fb_n, pu_n, sum_xwoba) "
                     "VALUES (?, ?, 'pitcher', 90, 70, 6000, 10, 0, 0, 0, 0, 0, 20)", (YEAR, pid))
    pcr.clear_cache()
    seen.clear()
    pcr.rank_rows(conn, 3, YEAR)
    assert len(seen) == small


def test_the_pool_is_cached_between_calls(tmp_path):
    conn = build(tmp_path)
    conn.close()
    conn = get_connection(tmp_path / "lg")                             # an on-disk database, so it is cached
    pcr.rank_rows(conn, 3, YEAR)
    seen = []
    conn.set_trace_callback(seen.append)
    pcr.rank_rows(conn, 4, YEAR)
    assert [s for s in seen if "batted_ball_season" in s or "plate_appearances" in s] == []
