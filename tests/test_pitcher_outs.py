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
    # two pitchers, 2,025 + 2,025 outs (1,350 innings), 450 + 450 earned runs: ERA 9 x 900 / 1,350 = 6.00; 75 + 75 home runs,
    # 225 + 225 walks, 37 + 38 hit batters (75 in all), 675 + 675 strikeouts: raw FIP = (13 x 150 + 3 x 525 - 2 x 1,350) / 1,350
    # = 825 / 1,350
    d, conn = league(tmp_path, [(2034, 1, 2025, 450, 75, 225, 37, 675), (2034, 1, 2025, 450, 75, 225, 38, 675),
                                (2034, 2, 100, 40, 5, 5, 5, 5), (2033, 1, 3000, 10, 1, 1, 1, 1)])   # another split and another season
    fc = po.league_fip_constant(conn, 2034)
    assert fc is not None
    assert fc.lg_era == pytest.approx(6.0)
    assert fc.constant == pytest.approx(6.0 - 825 / 1350)


def test_a_league_with_no_stored_pitching_lines_has_no_constant(tmp_path):
    d, conn = league(tmp_path, [(2033, 1, 4050, 900, 150, 450, 75, 1350)])
    assert po.league_fip_constant(conn, 2034) is None


@pytest.mark.parametrize("outs, offered", [(po.MIN_LEAGUE_OUTS - 1, False), (po.MIN_LEAGUE_OUTS, True)])
def test_a_league_with_too_little_pitching_has_no_constant_until_it_has_the_minimum(tmp_path, outs, offered):
    """A week of a season is too thin a base for a league constant: FIP is hidden until the league has 3,000 outs (1,000 innings)."""
    d, conn = league(tmp_path, [(2034, 1, outs, 600, 100, 300, 50, 900)])
    assert (po.league_fip_constant(conn, 2034) is not None) is offered
    assert po.MIN_LEAGUE_OUTS == 3000


def test_a_league_whose_lines_have_no_outs_has_no_constant(tmp_path):
    d, conn = league(tmp_path, [(2034, 1, 0, 0, 0, 0, 0, 0)])
    assert po.league_fip_constant(conn, 2034) is None


def test_the_constant_uses_stored_outs_so_the_leagues_derived_fip_matches_its_era_only_approximately(tmp_path):
    """The constant is set so the league's FIP over its STORED innings equals its ERA exactly. A pitcher's innings are derived
    from the outs between plate appearances, about half a percent below the stored ones, so a league-average pitcher's FIP is
    close to, not exactly, the league ERA. Here the derived outs are 0.55% low: raw FIP rises by that share."""
    d, conn = league(tmp_path, [(2034, 1, 4050, 900, 150, 450, 75, 1350)])
    fc = po.league_fip_constant(conn, 2034)
    stored = (13 * 150 + 3 * 525 - 2 * 1350) / (4050 / 3)
    derived = (13 * 150 + 3 * 525 - 2 * 1350) / (4050 * 0.9945 / 3)
    assert fc.lg_era == pytest.approx(6.0) and fc.constant + stored == pytest.approx(6.0)
    assert fc.constant + derived - 6.0 == pytest.approx(stored * 0.0055 / 0.9945, rel=1e-6) and 0 < fc.constant + derived - 6.0 < 0.01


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


# --- what the derivation cannot tell (documented in the module docstring and docs/client_reference.md)


def test_a_dropped_third_strike_counts_the_out_on_the_last_out_type_play_of_the_group_not_on_the_strikeout():
    """Strike three, but the batter reaches (a wild pitch): the result is still a strikeout, which is out-type, and the next
    PA has the same outs before it. The outs between this group and the next go to the group's LAST out-type PA."""
    rows = [pa(1, 7, 1, 10, 0, K_), pa(2, 7, 1, 10, 0, GO), pa(3, 7, 1, 10, 1, K_), pa(4, 7, 1, 10, 2, K_), pa(5, 7, 2, 20, 0, K_)]
    made = po.outs_by_pa(rows)
    assert (made[1], made[2], made[3], made[4]) == (0, 1, 1, 1)             # the group's one out is on the ground out, not the strikeout
    assert sum(made[i] for i in (1, 2, 3, 4)) == 3                          # the half-inning still has its three outs


def test_an_out_made_by_a_runner_after_a_pitching_change_goes_to_the_last_play_of_the_group_whoever_was_pitching():
    """Pitcher A walks a batter (PA 1) and is replaced; B gives up a single (PA 2) at the same outs. The next PA has one more
    out, made on the bases. The data cannot say on whom, so it goes to the last PA of the group: B's."""
    rows = [pa(1, 7, 1, 10, 0, K_), pa(2, 7, 1, 10, 1, BB), pa(3, 7, 1, 10, 1, S), pa(4, 7, 1, 10, 2, K_), pa(5, 7, 2, 20, 0, K_)]
    made = po.outs_by_pa(rows)
    assert (made[2], made[3]) == (0, 1)


def test_the_last_inning_closes_the_top_half_at_three_outs_and_leaves_a_walk_off_bottom_half_as_it_was_seen():
    rows = [pa(1, 7, 9, 10, 0, K_), pa(2, 7, 9, 10, 1, K_), pa(3, 7, 9, 10, 2, GO),             # the top of the 9th: three outs
            pa(4, 7, 9, 20, 0, K_), pa(5, 7, 9, 20, 1, HR)]                                      # the bottom: a walk-off home run
    made = po.outs_by_pa(rows)
    assert [made[i] for i in (1, 2, 3)] == [1, 1, 1]
    assert [made[i] for i in (4, 5)] == [1, 0]


def test_an_earlier_innings_bottom_half_is_closed_at_three_even_though_it_ended_on_a_walk():
    rows = [pa(1, 7, 8, 20, 0, K_), pa(2, 7, 8, 20, 1, K_), pa(3, 7, 8, 20, 2, BB), pa(4, 7, 9, 10, 0, K_)]
    assert po.outs_by_pa(rows)[3] == 1


def test_load_outs_reads_regular_season_games_only(tmp_path):
    d, conn = league(tmp_path, [])

    def api(i, game_type, outs, result, inning=1, team=10):
        return {"id": i, "player_id": 500 + i, "pitcher_id": 600, "team_id": team, "game_id": 77, "date": "2034-04-01", "time": 1905,
                "game_type": game_type, "inning": inning, "outs": outs, "result": result, "sac": 0, "hit_loc": 0, "hit_xy": 0,
                "exit_velo": 0.0, "launch_angle": 0, "sprint_speed": 0}

    regular = [api(1, 0, 0, K_), api(2, 0, 1, K_), api(3, 0, 2, K_), api(4, 0, 0, K_, inning=2, team=20),
               api(5, 0, 1, K_, inning=2, team=20), api(6, 0, 2, K_, inning=2, team=20)]
    spring = [api(7, 2, 0, K_), api(8, 2, 1, GO)]                                    # the same game id in a spring game: not read
    ab.upsert_plate_appearances(conn, regular + spring)
    conn.commit()
    made = po.load_outs(conn, [77], 2034)
    assert set(made) == {1, 2, 3, 4, 5, 6} and all(v == 1 for v in made.values())
    assert po.load_outs(conn, [77], 2033) == {}                                      # and the season is part of the question
