"""In-season pro-rating of an established player's value path (finalization §6i).

Year 0 of a player already in the majors is the season in progress: only its unplayed share counts (value,
salary, surplus, WAR shown). After the regular season the path starts at the next season with every control
year kept. A prospect whose path starts later is unchanged.
"""

from __future__ import annotations

import sqlite3

import pytest

from statsplusplus.data.evaluation_run import contract_option_years
from statsplusplus.data.season_clock import SeasonClock, load_clock
from statsplusplus.evaluation.player_value import compute_player_value

DPW = 8_000_000
MIN_SAL = 800_000


def _vet(**kw):
    args = dict(fv_continuous=0.0, bucket="SS", age=29, level="MLB", composite=60, ceiling=60,
                career_pa=3000, stat_war=4.0, years_control=4,
                salaries=[10_000_000, 11_000_000, 12_000_000, 13_000_000], dpw=DPW, min_sal=MIN_SAL)
    args.update(kw)
    return compute_player_value(**args)


def test_mid_season_year0_is_weighted_by_the_remaining_share():
    full, part = _vet(), _vet(year0_share=1 / 6)
    f0, p0 = full["path"][0], part["path"][0]
    for k in ("war", "market_value", "salary"):
        assert p0[k] == pytest.approx(f0[k] / 6, rel=1e-9)
    assert p0["war_rate"] == f0["war_rate"]                      # the talent rate is the full-season one
    assert [y["market_value"] for y in part["path"][1:]] == [y["market_value"] for y in full["path"][1:]]
    assert [y["salary"] for y in part["path"][1:]] == [y["salary"] for y in full["path"][1:]]
    assert part["surplus"] < full["surplus"]
    assert part["years_control"] == full["years_control"] == 4   # no control year lost
    assert part["surplus_yr1"] == part["breakdown"][0]["surplus"]


def test_path_years_sum_to_the_stored_total():
    for share in (1.0, 0.4, 0.0):
        r = _vet(year0_share=share)
        assert abs(sum(y["surplus"] for y in r["path"]) - r["surplus"]) <= 1.0


def test_spring_is_unchanged():
    assert _vet(year0_share=1.0) == _vet()


def test_season_over_starts_the_path_at_next_season_with_every_year():
    base = _vet()
    nxt = _vet(season_shift=1)
    assert len(nxt["path"]) == len(base["path"]) == 4
    assert nxt["path"][0]["player_age"] == base["path"][0]["player_age"] + 1
    assert nxt["years_to_mlb"] == 1.0
    # the shifted year 0 is a full season (no share), and the time discount is not charged for the shift
    nxt2 = _vet(season_shift=1, year0_share=0.1)
    assert nxt2["path"][0] == nxt["path"][0]
    assert nxt["path"][0]["salary"] == 10_000_000
    assert nxt["path"][0]["market_value"] > 0


def test_rental_is_pro_rated_once():
    one = dict(years_control=1, salaries=[10_000_000])
    full, part = _vet(**one), _vet(year0_share=0.25, **one)
    assert part["path"][0]["surplus"] == pytest.approx(full["path"][0]["surplus"] * 0.25, abs=1)
    assert part["surplus"] == pytest.approx(full["surplus"] * 0.25, abs=1)


def test_prospect_whose_path_starts_later_is_unchanged():
    kw = dict(fv_continuous=50.0, level="AA", age=21, composite=45, ceiling=60, career_pa=0, stat_war=None,
              years_control=6, salaries=None)
    base = _vet(**kw)
    assert _vet(season_shift=1, year0_share=0.2, **kw) == base


def test_option_years_start_after_the_finished_season():
    class C:
        current_year, years = 1, 4
        last_year_team_option, last_year_player_option, last_year_vesting_option = 1, 0, 0
        last_year_option_buyout = 500_000
        next_last_year_team_option = next_last_year_player_option = next_last_year_vesting_option = 0
        next_last_year_option_buyout = 0
    kinds, _ = contract_option_years(C, 2, 1)       # seasons index 2 and 3: the last is the team option
    assert kinds == [None, "team"]


# --- the clock --------------------------------------------------------------------------------------------

def _league(played_this_year: int, post: bool = False, year=2034, prior_games=10, this_start="03-30"):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE games (game_id INTEGER PRIMARY KEY, home_team INT, away_team INT, date TEXT, "
                 "game_type INT, played INT)")
    gid = 0

    def add(date, n, gtype=0):
        nonlocal gid
        for _ in range(n):
            gid += 1
            conn.execute("INSERT INTO games VALUES (?,?,?,?,?,1)", (gid, 1, 2, date, gtype))
    add(f"{year - 1}-06-01", prior_games)                    # teams 1 and 2 each play prior_games
    if played_this_year:
        add(f"{year}-{this_start}", played_this_year)
    if post:
        add(f"{year}-10-05", 3, 3)
    conn.row_factory = sqlite3.Row
    return conn


def test_clock_mid_season_fraction():
    conn = _league(played_this_year=7)
    c = load_clock(conn, "2034-03-31", 2034)
    assert c.phase == "Regular Season" and not c.over and c.shift == 0 and c.scheduled == 10
    assert c.remaining(1) == pytest.approx(0.3)
    assert c.remaining(999) == pytest.approx(0.3)             # a team with no games: the league median


def test_clock_spring_is_full_value_and_unknown_length_is_not_pro_rated():
    spring = load_clock(_league(0), "2034-03-15", 2034)
    assert spring.phase == "Spring Training" and spring.remaining(1) == 1.0 and spring.shift == 0 and not spring.over
    first_year = load_clock(_league(7, prior_games=0), "2034-03-31", 2034)
    assert first_year.scheduled is None and first_year.remaining(1) == 1.0


def test_clock_offseason_starts_next_season():
    c = load_clock(_league(10, post=True), "2034-12-05", 2034)
    assert c.phase == "Offseason" and c.over and c.shift == 1 and c.remaining(1) == 1.0
    jan = load_clock(_league(0, year=2035), "2035-01-10", 2035)       # a new year, no games yet: path starts in that year
    assert jan.phase == "Offseason" and jan.over and jan.shift == 0


def test_clock_season_complete_before_the_playoffs_are_recorded():
    c = load_clock(_league(10), "2034-03-31", 2034)
    assert c.over and c.shift == 1 and c.remaining(1) == 1.0
