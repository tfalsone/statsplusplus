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
from statsplusplus.data import batted_ball_profile as bbp
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data.db import get_connection
from tests.data.test_batted_ball_profile import HITTER, PITCHER, built, league, rows, seed  # noqa: F401  (fixtures and the fixture rows)

pytestmark = pytest.mark.real_web


def ball(ev, la, res=4, sac=0, date="2034-08-13"):
    return (ev, la, res, sac, date)


def test_each_ball_carries_whole_numbers_its_result_letter_a_mmdd_date_and_its_class_index():
    out = bbp.statcast([ball(100.4, 28.0, 9), ball(55.6, -40, 4), ball(90.2, 25, 6, date="2034-04-02"), ball(80, 30, 5, sac=1)], None, False)
    assert out["balls"] == [[100, 28, "h", 813, 0], [56, -40, "o", 813, 5], [90, 25, "s", 402, 2], [80, 30, "f", 813, 2]]
    assert out["cells"] is None and out["tally"] == {"h": 1, "o": 1, "s": 1, "f": 1}
    assert [c["key"] for c in out["classes"]] == list(bc.KEYS) and sum(c["n"] for c in out["classes"]) == 4
    assert out["classes"][0]["share"] == 0.25 and out["classes"][0]["lg"] is None


def test_a_flagged_air_out_is_a_sacrifice_fly_and_any_other_out_is_an_out():
    assert bbp.outcome_of(5, 1) == "f" and bbp.outcome_of(5, 0) == "o" and bbp.outcome_of(4, 1) == "o"
    assert [bbp.outcome_of(c, 0) for c in (6, 7, 8, 9)] == ["s", "d", "t", "h"]


def test_the_leagues_shares_are_rounded_and_sit_beside_his():
    out = bbp.statcast([ball(100, 28, 9)] * 3 + [ball(50, 0)], [0.1, 0.2, 0.3, 0.2, 0.1, 0.1], False)
    assert [c["lg"] for c in out["classes"]] == [0.1, 0.2, 0.3, 0.2, 0.1, 0.1]
    assert out["classes"][0]["share"] == 0.75 and out["classes"][5]["share"] == 0.25


def test_up_to_the_cap_every_ball_is_a_dot_and_over_it_the_balls_come_as_counts_per_bin_and_result():
    at_cap = [ball(90 + i % 5, 20, 6) for i in range(bbp.MAX_DOTS)]
    out = bbp.statcast(at_cap, None, False)
    assert len(out["balls"]) == bbp.MAX_DOTS and out["cells"] is None
    over = at_cap + [ball(100, 28, 9)]
    out = bbp.statcast(over, None, False)
    assert out["balls"] is None and out["dots_cap"] == bbp.MAX_DOTS
    assert sum(sum(c[2:]) for c in out["cells"]) == len(over)           # nothing is lost
    cell = next(c for c in out["cells"] if c[2 + bbp.OUTCOMES.index("h")] == 1)
    assert cell[2 + bbp.OUTCOMES.index("s")] == 0 and out["tally"] == {"s": bbp.MAX_DOTS, "h": 1}


def test_the_region_table_is_in_the_reply_and_is_the_class_tables(built):
    conn, league = built
    out = bbp.profile(conn, league, HITTER, "batter")["statcast"]
    assert out["regions"] == bc.region_columns() and out["ev_step"] == bc.EV_STEP
    assert len(json.dumps(out["regions"])) < 6000                       # sent once per reply, small


def test_a_profile_has_his_balls_his_classes_and_the_leagues_class_shares(built):
    conn, league = built
    reader.clear_contact_cache()
    d = bbp.profile(conn, league, HITTER, "batter")
    sc = d["statcast"]
    mine = [r for r in rows(2034) if r["batter_id"] == HITTER and r["launch_angle"] is not None]
    assert len(sc["balls"]) == d["bip"] == len(mine)
    assert sorted(b[4] for b in sc["balls"]) == sorted(bc.class_index(r["exit_velo"], r["launch_angle"]) for r in mine)
    lg = reader.league_class_shares(conn, 2034)
    assert lg is not None and abs(sum(lg) - 1.0) < 1e-9
    assert [c["lg"] for c in sc["classes"]] == [round(x, 4) for x in lg]
    assert sum(sc["tally"].values()) == len(mine)


def test_barrels_on_the_ribbon_and_in_the_numbers_are_the_barrel_class(built):
    conn, league = built
    d = bbp.profile(conn, league, HITTER, "batter")
    barrel_share = d["statcast"]["classes"][0]["share"] * 100
    assert d["mix"]["barrel"]["value"] == pytest.approx(barrel_share, abs=0.05)
    lg = reader.league_class_shares(conn, 2034)[0] * 100
    assert d["mix"]["barrel"]["league"] == pytest.approx(lg, abs=0.05)
    row = next(n for n in d["numbers"] if n["label"] == "Barrels")
    assert row["value"] == f"{d['mix']['barrel']['value']:.1f}%"


def test_a_pitchers_statcast_is_the_balls_he_allowed_and_has_no_verdict(built):
    conn, league = built
    d = bbp.profile(conn, league, PITCHER, "pitcher")
    assert d["statcast"] is not None and d["results"] is None
    assert len(d["statcast"]["balls"]) == d["bip"]


def test_a_season_with_aggregates_but_no_plate_appearances_has_no_map_and_no_barrel(built):
    conn, league = built
    conn.execute("DELETE FROM plate_appearances WHERE year = 2033")
    conn.commit()
    reader.clear_contact_cache()
    d = bbp.profile(conn, league, HITTER, "batter", 2033)
    assert d["state"] == "ok" and d["statcast"] is None and d["mix"]["barrel"] is None
    assert "Barrels" not in [n["label"] for n in d["numbers"]]


def test_the_league_class_shares_are_none_without_balls_and_cached_per_file(built, monkeypatch):
    conn, league = built
    assert reader.league_class_shares(conn, 1999) is None
    reader.clear_contact_cache()
    a = reader.league_class_shares(conn, 2034)
    conn.execute("DELETE FROM plate_appearances WHERE year = 2034")
    conn.commit()
    assert reader.league_class_shares(conn, 2034) == a                   # still the cached shares inside the ttl
    reader.clear_contact_cache()
    assert reader.league_class_shares(conn, 2034) is None
    get_connection(league).close()


def test_a_reply_for_a_season_over_the_cap_stays_small(league):
    data = rows(2034, n=2400, hitter_share=2)                           # 1,200 balls for the hitter
    seed(league, data)
    from statsplusplus.data import batted_ball_aggregate as bba
    conn = get_connection(league)
    bba.refresh(conn, league)
    d = bbp.profile(conn, league, HITTER, "batter")
    assert d["statcast"]["balls"] is None and d["statcast"]["cells"]
    assert len(json.dumps(d["statcast"])) < 16000
    conn.close()
