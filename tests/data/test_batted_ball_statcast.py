"""tests/data/test_batted_ball_statcast.py: the Statcast page's data (#145): each ball's class, the tally, the league's class shares,
the dot cap and its density fallback, and barrels counted as the Barrel class. Temp SQLite databases only."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from statsplusplus import ball_classes as bc
from statsplusplus import contact_quality as cq
from statsplusplus.data import batted_ball_profile as bbp
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data.db import get_connection
from tests.data.test_batted_ball_profile import HITTER, PITCHER, built, league, rows, seed  # noqa: F401  (fixtures and the fixture rows)

pytestmark = pytest.mark.real_web


def ball(ev, la, res=4, sac=0, date="2034-08-13"):
    return (ev, la, res, sac, date)


def test_each_ball_carries_whole_numbers_its_result_letter_a_mmdd_date_and_its_class_index():
    out = bbp.statcast([ball(100.4, 28.0, 9), ball(55.6, -40, 4), ball(90.2, 25, 6, date="2034-04-02"), ball(80, 30, 5, sac=1)], None)
    assert out["balls"] == [[100, 28, "h", 813, 0], [56, -40, "o", 813, 5], [90, 25, "s", 402, 2], [80, 30, "f", 813, 2]]
    assert out["cells"] is None and out["tally"] == {"h": 1, "o": 1, "s": 1, "f": 1}
    assert [c["key"] for c in out["classes"]] == list(bc.KEYS) and sum(c["n"] for c in out["classes"]) == 4
    assert out["classes"][0]["share"] == 0.25 and out["classes"][0]["lg"] is None


def test_a_flagged_air_out_is_a_sacrifice_fly_and_any_other_out_is_an_out():
    assert bbp.outcome_of(5, 1) == "f" and bbp.outcome_of(5, 0) == "o" and bbp.outcome_of(4, 1) == "o"
    assert [bbp.outcome_of(c, 0) for c in (6, 7, 8, 9)] == ["s", "d", "t", "h"]


def test_the_leagues_shares_are_rounded_and_sit_beside_his():
    out = bbp.statcast([ball(100, 28, 9)] * 3 + [ball(50, 0)], [0.1, 0.2, 0.3, 0.2, 0.1, 0.1])
    assert [c["lg"] for c in out["classes"]] == [0.1, 0.2, 0.3, 0.2, 0.1, 0.1]
    assert out["classes"][0]["share"] == 0.75 and out["classes"][5]["share"] == 0.25


def test_up_to_the_cap_every_ball_is_a_dot_and_over_it_the_balls_come_as_counts_per_bin_and_result():
    at_cap = [ball(90 + i % 5, 20, 6) for i in range(bbp.MAX_DOTS)]
    out = bbp.statcast(at_cap, None)
    assert len(out["balls"]) == bbp.MAX_DOTS and out["cells"] is None
    over = at_cap + [ball(100, 28, 9)]
    out = bbp.statcast(over, None)
    assert out["balls"] is None and out["dots_cap"] == bbp.MAX_DOTS
    assert sum(sum(c[2:]) for c in out["cells"]) == len(over)           # nothing is lost
    cell = next(c for c in out["cells"] if c[2 + bbp.OUTCOMES.index("h")] == 1)
    assert cell[2 + bbp.OUTCOMES.index("s")] == 0 and out["tally"] == {"s": bbp.MAX_DOTS, "h": 1}


def test_the_region_table_is_in_the_reply_and_is_the_class_tables(built):
    conn, league = built
    out = bbp.profile(conn, HITTER, "batter")["statcast"]
    assert out["regions"] == bc.region_columns() and out["ev_step"] == bc.EV_STEP
    assert 1000 < len(json.dumps(out["regions"])) < 2000                # measured 1,625 bytes: a constant table sent in every reply


def test_a_profile_has_his_balls_his_classes_and_the_leagues_class_shares(built):
    conn, league = built
    reader.clear_contact_cache()
    d = bbp.profile(conn, HITTER, "batter")
    sc = d["statcast"]
    mine = [r for r in rows(2034) if r["batter_id"] == HITTER and r["launch_angle"] is not None]
    assert len(sc["balls"]) == d["bip"] == len(mine)
    assert sorted(b[4] for b in sc["balls"]) == sorted(bc.class_index(r["exit_velo"], r["launch_angle"]) for r in mine)
    # the league's shares, counted here from every batted ball of the season by the class table, not read from the code under test
    league_rows = [r for r in rows(2034) if cq.is_batted(r)]
    expect = [sum(bc.class_index(r["exit_velo"], r["launch_angle"]) == i for r in league_rows) / len(league_rows) for i in range(6)]
    assert [c["lg"] for c in sc["classes"]] == [round(x, 4) for x in expect]
    assert sum(sc["tally"].values()) == len(mine)


def test_barrels_in_the_numbers_are_the_barrel_class_counted_from_the_raw_balls(built):
    conn, league = built
    d = bbp.profile(conn, HITTER, "batter")
    mine = [r for r in rows(2034) if r["batter_id"] == HITTER and cq.is_batted(r)]
    every = [r for r in rows(2034) if cq.is_batted(r)]
    his = 100 * sum(bc.classify(r["exit_velo"], r["launch_angle"]) == "barrel" for r in mine) / len(mine)
    lg = 100 * sum(bc.classify(r["exit_velo"], r["launch_angle"]) == "barrel" for r in every) / len(every)
    assert 0 < his < 100 and 0 < lg < 100
    row = next(n for n in d["numbers"] if n["label"] == "Barrels")
    assert row["value"] == f"{his:.1f}%" and row["league"] == f"{lg:.1f}%"
    barrel = d["statcast"]["classes"][0]          # the class key's Barrel row carries the same share and the league's, so no second barrel figure is sent
    assert barrel["key"] == "barrel" and 100 * barrel["share"] == pytest.approx(his, abs=0.05) and 100 * barrel["lg"] == pytest.approx(lg, abs=0.05)
    assert "mix" not in d


def test_a_pitchers_statcast_is_the_balls_he_allowed_and_has_no_verdict(built):
    conn, league = built
    d = bbp.profile(conn, PITCHER, "pitcher")
    assert d["statcast"] is not None and d["results"] is None
    assert len(d["statcast"]["balls"]) == d["bip"]


def test_a_season_with_aggregates_but_no_plate_appearances_has_no_map_and_no_barrel(built):
    conn, league = built
    conn.execute("DELETE FROM plate_appearances WHERE year = 2033")
    conn.commit()
    reader.clear_contact_cache()
    d = bbp.profile(conn, HITTER, "batter", 2033)
    assert d["state"] == "ok" and d["statcast"] is None and "mix" not in d
    assert "Barrels" not in [n["label"] for n in d["numbers"]]


def _pa(i, ev, la, result, *, sac=0, year=2040, game_type=0, batter=1, pitcher=11):
    return {"pa_id": 900_000 + i, "year": year, "date": f"{year}-06-01", "time": 1905, "game_id": 1, "game_type": game_type, "batter_id": batter,
            "pitcher_id": pitcher, "team_id": 1, "inning": 1, "outs": 0, "result": result, "sac": sac, "hit_loc": 0, "hit_xy": 0,
            "exit_velo": ev, "launch_angle": la, "sprint_speed": 27}


def test_the_league_class_shares_are_counted_by_hand_from_regular_season_batted_balls_only(league):
    rs, i = [], 0

    def add(n, *a, **k):
        nonlocal i
        for _ in range(n):
            i += 1
            rs.append(_pa(i, *a, batter=1 + i % 3, pitcher=11 + i % 2, **k))
    # the 22 balls that count: 3 barrels, 2 solid, 6 flares (4 singles and 2 sacrifice flies), 6 topped, 3 under, 2 weak
    add(3, 100.0, 28, 9)
    add(2, 97.0, 28, 6)
    add(4, 85.0, 25, 6)
    add(2, 85.0, 25, 5, sac=1)              # a flagged air out is a sacrifice fly: a batted ball
    add(6, 80.0, -20, 4)
    add(3, 90.0, 60, 5)
    add(2, 50.0, 10, 4)
    # what must not count, each of which would be a barrel (or change a share) if it did
    add(10, 100.0, 28, 9, game_type=2)      # spring training
    add(4, 100.0, 28, 9, game_type=4)       # the all-star game
    add(5, 100.0, 28, 9, year=2039)         # another season
    add(2, 100.0, 28, 2)                    # a walk that carries an exit velocity
    add(3, 100.0, 28, 4, sac=1)             # a sacrifice hit (a bunt)
    add(2, 0.0, 0, 1)                       # a strikeout: no batted ball
    add(1, None, None, 9)                   # a home run with no stored velocity or angle
    seed(league, rs)
    conn = get_connection(league)
    reader.clear_contact_cache()
    counts = reader.league_class_counts(conn, 2040)
    assert counts == (3, 2, 6, 6, 3, 2) and sum(counts) == 22, counts            # the raw denominator: a ball counted twice would show here
    got = reader.league_class_shares(conn, 2040)
    assert got == pytest.approx([3 / 22, 2 / 22, 6 / 22, 6 / 22, 3 / 22, 2 / 22], abs=1e-12) and isinstance(got, tuple) and isinstance(counts, tuple)
    assert sum(got) == pytest.approx(1.0)
    assert reader.league_class_shares(conn, 2038) is None and reader.league_class_counts(conn, 2038) is None      # a season with no balls
    # each ball is counted once, whether he is read as a hitter or as a pitcher: the denominator is balls, not balls times two sides
    assert reader.league_class_counts(conn, 2039) == (5, 0, 0, 0, 0, 0)
    assert reader.league_class_shares(conn, 2039) == pytest.approx([1.0, 0, 0, 0, 0, 0])
    conn.close()


def test_the_league_class_shares_are_kept_for_the_ttl_and_cleared_with_the_cache(league):
    seed(league, [_pa(1, 100.0, 28, 9), _pa(2, 50.0, 10, 4)])
    conn = get_connection(league)
    reader.clear_contact_cache()
    first = reader.league_class_shares(conn, 2040)
    assert first == pytest.approx([0.5, 0, 0, 0, 0, 0.5])
    conn.execute("DELETE FROM plate_appearances")
    conn.commit()
    assert reader.league_class_shares(conn, 2040) == first                # kept inside the ttl
    reader.clear_contact_cache()
    assert reader.league_class_shares(conn, 2040) is None
    conn.close()


def test_a_missing_or_unparseable_date_is_no_date_and_not_an_error():
    out = bbp.statcast([ball(100, 28, 9, date=None), ball(100, 28, 9, date="soon"), ball(100, 28, 9, date="2034-08-13")], None)
    assert [b[3] for b in out["balls"]] == [0, 0, 813]
    assert bbp._mmdd(None) == 0 and bbp._mmdd("") == 0 and bbp._mmdd("2034-4-2x") == 0


def test_a_reply_for_a_season_over_the_cap_stays_small(league):
    data = rows(2034, n=2400, hitter_share=2)                           # 1,200 balls for the hitter
    seed(league, data)
    from statsplusplus.data import batted_ball_aggregate as bba
    conn = get_connection(league)
    bba.refresh(conn, league)
    d = bbp.profile(conn, HITTER, "batter")
    assert d["statcast"]["balls"] is None and d["statcast"]["cells"]
    assert len(json.dumps(d["statcast"])) < 16000
    conn.close()
