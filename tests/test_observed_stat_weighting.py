"""§7n: observed-stat blend merges stints per season and weights by volume."""
import sqlite3

import pytest

from statsplusplus.data.evaluation_engine import (
    _observed_career_facets,
    _compute_stat_signal,
)
from statsplusplus.evaluation.composite import compute_composite_mlb

WW = {"ubb": 0.69, "hbp": 0.72, "b1": 0.88, "b2": 1.25, "b3": 1.58, "hr": 2.0}
RS = {"woba_weights": WW, "lg_woba": 0.320, "woba_scale": 1.28}


def _db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE batting_stats (player_id INTEGER, year INTEGER, team_id INTEGER,
            split_id INTEGER, league_id INTEGER, pa INTEGER, ubr REAL, ab INTEGER,
            h INTEGER, d INTEGER, t INTEGER, hr INTEGER, bb INTEGER, ibb INTEGER,
            hbp INTEGER, sf INTEGER);
        CREATE VIEW mlb_batting_stats AS SELECT * FROM batting_stats WHERE league_id IS NULL;
        CREATE TABLE fielding_stats (player_id INTEGER, year INTEGER, position INTEGER,
            team_id INTEGER, zr REAL, ip REAL);
        CREATE TABLE pitching_stats (player_id INTEGER, year INTEGER, team_id INTEGER,
            split_id INTEGER, league_id INTEGER, ip REAL, gs INTEGER,
            er INTEGER, outs INTEGER, k INTEGER, bb INTEGER, hra INTEGER, hp INTEGER);
    """)
    return conn


def _bat(conn, pid, year, team, pa, h, hr=0, ubr=0.0):
    ab = pa
    conn.execute("INSERT INTO batting_stats VALUES (?,?,?,1,NULL,?,?,?,?,0,0,?,0,0,0,0)",
                 (pid, year, team, pa, ubr, ab, h, hr))


def _wraa(h, ab):
    wo = WW["b1"] * h / ab
    return ((wo - 0.320) / 1.28) * 600.0


def test_stints_merge_into_one_season():
    conn = _db()
    _bat(conn, 1, 2033, 10, 300, 90)
    _bat(conn, 1, 2033, 11, 300, 90)
    merged = _observed_career_facets(conn, 1, RS)
    conn2 = _db()
    _bat(conn2, 1, 2033, 10, 600, 180)
    single = _observed_career_facets(conn2, 1, RS)
    assert merged["bat_runs"] == pytest.approx(single["bat_runs"])
    assert merged["bat_pa"] == 600


def test_split_season_qualifies_when_summed():
    conn = _db()
    _bat(conn, 1, 2033, 10, 60, 18)
    _bat(conn, 1, 2033, 11, 60, 18)
    assert _observed_career_facets(conn, 1, RS) is not None


def test_pa_weighting_across_seasons():
    conn = _db()
    _bat(conn, 1, 2034, 10, 600, 180)   # good season, most recent
    _bat(conn, 1, 2033, 10, 200, 40)    # poor season, same recency weight
    got = _observed_career_facets(conn, 1, RS)["bat_runs"]
    expect = (3 * 600 * _wraa(180, 600) + 3 * 200 * _wraa(40, 200)) / (3 * 800)
    assert got == pytest.approx(expect)


def test_small_stint_does_not_outweigh_full_season():
    """Showalter shape: a 100-PA stint after a full season."""
    conn = _db()
    _bat(conn, 1, 2033, 10, 650, 195)
    _bat(conn, 1, 2034, 10, 50, 5)
    _bat(conn, 1, 2034, 11, 50, 5)
    got = _observed_career_facets(conn, 1, RS)["bat_runs"]
    full, small = _wraa(195, 650), _wraa(10, 100)
    assert abs(got - full) < abs(got - small)
    assert got > (full + small) / 2


def test_fielding_merges_positions_and_stints_and_weights_ip():
    conn = _db()
    _bat(conn, 1, 2034, 10, 600, 180)
    conn.execute("INSERT INTO fielding_stats VALUES (1,2034,6,10,4.0,300)")
    conn.execute("INSERT INTO fielding_stats VALUES (1,2034,4,11,2.0,300)")  # same season
    conn.execute("INSERT INTO fielding_stats VALUES (1,2033,6,10,-6.0,100)")
    got = _observed_career_facets(conn, 1, RS)
    assert got["fld_ip"] == 700
    # season 2034 merged: zr 6.0 over 600 IP (weight 3x600); 2033: -6.0 over 100 IP (3x100)
    assert got["fld_runs"] == pytest.approx((3 * 600 * 6.0 + 3 * 100 * -6.0) / (3 * 700))


def test_no_fielding_rows():
    conn = _db()
    _bat(conn, 1, 2034, 10, 600, 180)
    got = _observed_career_facets(conn, 1, RS)
    assert got["fld_runs"] is None and got["fld_ip"] == 0.0


def test_pitcher_volumes_collected_and_weighted():
    seasons = [{"year": 2034, "era": 2.0, "ip": 25.0},
               {"year": 2033, "era": 5.0, "ip": 180.0}]
    vols: list[float] = []
    vals = _compute_stat_signal(seasons, True, 0.32, 0.42, 4.5, volumes_out=vols)
    assert vols == [25.0, 180.0]
    unweighted = compute_composite_mlb(50, vals, is_pitcher=True)
    weighted = compute_composite_mlb(50, vals, is_pitcher=True, volumes=vols)
    # the 180-IP poor season dominates once weighted by innings
    assert weighted <= unweighted


def test_pitcher_small_season_does_not_outweigh_full_season():
    vals = [75.0, 40.0]  # 25-IP great year (recent), 200-IP poor year
    weighted = compute_composite_mlb(50, vals, is_pitcher=True, volumes=[25.0, 200.0])
    unweighted = compute_composite_mlb(50, vals, is_pitcher=True)
    assert weighted < unweighted


def test_pitcher_no_volumes_unchanged():
    vals = [60.0, 55.0, 50.0]
    assert compute_composite_mlb(45, vals, is_pitcher=True) == \
        compute_composite_mlb(45, vals, is_pitcher=True, volumes=None)
