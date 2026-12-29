"""tests/test_pitcher_outs.py: the outs and the league constant behind a pitcher's FIP (#145).

The expected numbers are worked out by hand from the rows each test writes.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))

from statsplusplus.data import atbats_ingest as ab
from statsplusplus.data import pitcher_outs as po
from statsplusplus.data.db import get_connection, init_schema

K_, BB, GO, AO, S, HR = 1, 2, 4, 5, 6, 9


def pa(pa_id, game, inning, team, outs, result):
    return {"pa_id": pa_id, "game_id": game, "inning": inning, "team_id": team, "outs": outs, "result": result}


def test_a_clean_half_inning_gives_each_out_to_the_batter_who_made_it():
    rows = [pa(1, 7, 1, 10, 0, K_), pa(2, 7, 1, 10, 1, S), pa(3, 7, 1, 10, 1, AO), pa(4, 7, 1, 10, 2, GO),
            pa(5, 7, 2, 10, 0, BB)]                                        # inning 2: the game's last, and it ends on a walk
    made = po.outs_by_pa(rows)
    assert [made[i] for i in (1, 2, 3, 4)] == [1, 0, 1, 1]                 # three outs in the half
    assert made[5] == 0                                                    # nothing known after a last-inning walk


def test_a_double_play_counts_two_outs_on_the_batter_who_grounded_into_it():
    # single, ground-ball double play (batter and runner), then a strikeout for the third out
    rows = [pa(1, 7, 1, 10, 0, S), pa(2, 7, 1, 10, 0, GO), pa(3, 7, 1, 10, 2, K_), pa(4, 7, 2, 20, 0, K_)]
    made = po.outs_by_pa(rows)
    assert (made[1], made[2], made[3]) == (0, 2, 1)


def test_a_runner_caught_stealing_is_an_out_on_the_plate_appearance_he_was_running_in():
    # strikeout, walk, the runner is caught (outs go 1 to 2 with no PA), then a fly out for the third
    rows = [pa(1, 7, 1, 10, 0, K_), pa(2, 7, 1, 10, 1, BB), pa(3, 7, 1, 10, 2, AO), pa(4, 7, 2, 20, 0, K_)]
    made = po.outs_by_pa(rows)
    assert (made[1], made[2], made[3]) == (1, 1, 1)


def test_a_batter_who_reaches_on_a_fielders_choice_is_not_an_out():
    # ground ball, the lead runner is out at second (outs 0 to 1) and the batter is safe; then a strikeout, a fly out, a ground out
    rows = [pa(1, 7, 1, 10, 0, GO), pa(2, 7, 1, 10, 1, K_), pa(3, 7, 1, 10, 2, AO), pa(4, 7, 2, 20, 0, K_)]
    made = po.outs_by_pa(rows)
    assert sum(made[i] for i in (1, 2, 3)) == 3 and made[1] == 1           # the out is credited to the PA it happened on


def test_the_last_group_of_an_earlier_inning_is_closed_at_three_outs_even_without_an_out_result():
    rows = [pa(1, 7, 1, 10, 0, K_), pa(2, 7, 1, 10, 1, K_), pa(3, 7, 1, 10, 2, BB), pa(4, 7, 2, 20, 0, K_)]
    made = po.outs_by_pa(rows)
    assert made[3] == 1                                                    # a walk, then the third out away from the plate


def test_a_walk_off_in_the_last_inning_is_not_given_the_outs_it_never_made():
    # the game's last half: strikeout, then a home run ends it with one out
    rows = [pa(1, 7, 1, 10, 0, K_), pa(2, 7, 1, 10, 1, K_), pa(3, 7, 1, 10, 2, GO),
            pa(4, 7, 2, 20, 0, K_), pa(5, 7, 2, 20, 1, HR)]
    made = po.outs_by_pa(rows)
    assert (made[4], made[5]) == (1, 0)                                    # the last PA is not an out: 1 out, game over


def test_the_known_miss_a_third_out_made_by_a_runner_in_the_games_last_inning_is_not_counted():
    # last inning, walk then the runner is thrown out for the third out with no PA after: the data cannot say the game went on
    rows = [pa(1, 7, 1, 10, 0, K_), pa(2, 7, 1, 10, 1, K_), pa(3, 7, 1, 10, 2, BB)]
    made = po.outs_by_pa(rows)
    assert made[3] == 0 and sum(made.values()) == 2


def test_two_games_are_kept_apart():
    rows = [pa(1, 7, 1, 10, 0, K_), pa(2, 7, 1, 10, 1, K_), pa(3, 7, 1, 10, 2, K_),
            pa(4, 8, 1, 10, 0, K_), pa(5, 8, 1, 10, 1, K_), pa(6, 8, 1, 10, 2, K_)]
    made = po.outs_by_pa(rows)
    assert [made[i] for i in range(1, 7)] == [1] * 6


# --- the league constant


def league(tmp_path, lines):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    conn = get_connection(d)
    for pid, (year, split, outs, er, hra, bb, hp, k) in enumerate(lines, start=1):
        conn.execute("INSERT INTO pitching_stats (player_id, year, team_id, split_id, outs, er, hra, bb, hp, k) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?)", (pid, year, 1, split, outs, er, hra, bb, hp, k))
    conn.commit()
    return d, conn


@pytest.fixture(autouse=True)
def _fresh():
    po.clear_cache()
    yield
    po.clear_cache()


def test_the_constant_is_the_leagues_era_minus_its_raw_fip(tmp_path):
    # two pitchers, 270 + 270 outs (180 innings), 60 + 60 earned runs: ERA 6.00; 10 + 10 home runs, 30 + 30 walks,
    # 5 + 5 hit batters, 90 + 90 strikeouts: raw FIP = (13 x 20 + 3 x 70 - 2 x 180) / 180 = 110 / 180
    d, conn = league(tmp_path, [(2034, 1, 270, 60, 10, 30, 5, 90), (2034, 1, 270, 60, 10, 30, 5, 90),
                                (2034, 2, 100, 40, 5, 5, 5, 5), (2033, 1, 300, 10, 1, 1, 1, 1)])   # another split and another season
    fc = po.league_fip_constant(conn, 2034)
    assert fc is not None
    assert fc.lg_era == pytest.approx(6.0)
    assert fc.constant == pytest.approx(6.0 - 110 / 180)


def test_a_league_with_no_stored_pitching_lines_has_no_constant(tmp_path):
    d, conn = league(tmp_path, [(2033, 1, 270, 60, 10, 30, 5, 90)])
    assert po.league_fip_constant(conn, 2034) is None


def test_a_league_whose_lines_have_no_outs_has_no_constant(tmp_path):
    d, conn = league(tmp_path, [(2034, 1, 0, 0, 0, 0, 0, 0)])
    assert po.league_fip_constant(conn, 2034) is None


def test_load_outs_reads_whole_games_from_the_table(tmp_path):
    d, conn = league(tmp_path, [])
    api = []
    for i, (inn, team, outs, res) in enumerate([(1, 10, 0, K_), (1, 10, 1, K_), (1, 10, 2, K_), (2, 20, 0, K_), (2, 20, 1, K_), (2, 20, 2, K_)], start=1):
        api.append({"id": i, "player_id": 500 + i, "pitcher_id": 600, "team_id": team, "game_id": 77, "date": "2034-04-01", "time": 1905,
                    "game_type": 0, "inning": inn, "outs": outs, "result": res, "sac": 0, "hit_loc": 0, "hit_xy": 0,
                    "exit_velo": 0.0, "launch_angle": 0, "sprint_speed": 0})
    ab.upsert_plate_appearances(conn, api)
    conn.commit()
    assert po.load_outs(conn, [77, 77], 2034) == {i: 1 for i in range(1, 7)}
    assert po.load_outs(conn, [], 2034) == {}
