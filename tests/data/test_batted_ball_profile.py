"""tests/data/test_batted_ball_profile.py: the data behind the player page's batted-ball card (#145, card slice 1).

Temp SQLite databases only. A league built from the same signal-bearing rows as the aggregate's tests (results follow exit velocity and
launch angle, so the contact model's gate passes), and small hand-worked ones for the words and bands.
"""

from __future__ import annotations

import json
import math
import random
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from statsplusplus import contact_quality as cq
from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data import batted_ball_profile as bbp
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data.db import get_connection, init_schema

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
GO, S, HR = 4, 6, 9
HITTER, PITCHER = 1, 101


@pytest.fixture
def league(tmp_path):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    (d / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    return d


def rows(year=2034, n=3000, seed=3, hitter_share=5):
    """n batted balls with results that follow exit velocity and angle; batter 1 owns one ball in ``hitter_share``, pitcher 101 one in five."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        ev, la = round(rng.uniform(40, 115), 1), rng.randint(-60, 70)
        p_hr = 0.6 if (ev > 98 and 18 < la < 36) else 0.02
        p_hit = 0.55 if (ev > 82 and 4 < la < 22) else 0.12
        u = rng.random()
        res = HR if u < p_hr else S if u < p_hr + p_hit else GO
        out.append({"pa_id": year * 10_000 + i, "year": year, "date": f"{year}-{4 + i * 5 // n:02d}-{1 + i % 27:02d}", "time": 1905, "game_id": 1,
                    "game_type": 0, "batter_id": HITTER if i % hitter_share == 0 else 2 + i % 30, "pitcher_id": PITCHER if i % 5 == 0 else 102 + i % 12,
                    "team_id": 1, "inning": 1, "outs": 0, "result": res, "sac": 0, "hit_loc": 0, "hit_xy": 0, "exit_velo": ev, "launch_angle": la,
                    "sprint_speed": 24 + i % 9})
    return out


def seed(league_dir, data):
    conn = get_connection(league_dir)
    for r in data:
        conn.execute(f"INSERT INTO plate_appearances ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
    conn.commit()
    conn.close()


@pytest.fixture
def built(league):
    seed(league, rows(2034) + rows(2033, seed=4))
    conn = get_connection(league)
    assert bba.refresh(conn, league) == [2033, 2034]
    yield conn, league
    conn.close()


# --- the cached contact model carries the league's value per kind of ball (no database column)


def test_the_cached_model_knows_the_leagues_value_per_launch_class(built):
    conn, league = built
    woba = reader.load_league_woba(league)
    reader.clear_contact_cache()
    lc = reader.league_contact_model(conn, woba, 2034)
    assert lc.usable and set(lc.class_values) == {"gb", "ld", "fb", "pu"}
    balls = [r for r in reader.load_batted_balls(conn, 2034) if cq.is_batted(r)]
    for k in lc.class_values:
        mine = [lc.model.predict(r["exit_velo"], r["launch_angle"]) for r in balls if bba.launch_class(r["launch_angle"]) == k]
        assert lc.class_values[k] == pytest.approx(sum(mine) / len(mine))


def test_a_league_whose_gate_failed_has_no_class_values(league):
    seed(league, rows(2034, n=400))
    conn = get_connection(league)
    reader.clear_contact_cache()
    lc = reader.league_contact_model(conn, reader.load_league_woba(league), 2034)
    assert lc is not None and not lc.usable and lc.class_values is None
    conn.close()


# --- the words: one table, league-relative bands


def test_the_vocabulary_table_has_every_phrase_the_card_can_say():
    assert bbp.PHRASES["type"]["batter"] == {"gb": "Ground-ball hitter", "ld": "Line-drive hitter", "fb": "Fly-ball hitter", "even": "Balanced hitter"}
    assert bbp.PHRASES["type"]["pitcher"] == {"gb": "Ground-ball pitcher", "fb": "Fly-ball pitcher", "even": "Balanced pitcher"}
    assert bbp.PHRASES["quality"]["batter"] == {"good": "Strong contact", "even": "Average contact", "bad": "Weak contact"}
    assert bbp.PHRASES["quality"]["pitcher"] == {"good": "Limits hard contact", "even": "Average contact allowed", "bad": "Gives up hard contact"}
    assert bbp.PHRASES["luck"] == {"lucky": "Running lucky", "unlucky": "Running unlucky", "even": "About even"}


LG_MIX = {"gb": 42.0, "ld": 20.0, "fb": 29.0, "pu": 9.0}


@pytest.mark.parametrize("mix,side,expect", [
    ({"gb": 48.0, "ld": 20.0, "fb": 24.0, "pu": 8.0}, "batter", "gb"),           # six points over the league on the ground
    ({"gb": 41.0, "ld": 20.0, "fb": 35.0, "pu": 4.0}, "batter", "fb"),
    ({"gb": 38.0, "ld": 26.0, "fb": 27.0, "pu": 9.0}, "batter", "ld"),           # a hitter can be a line-drive hitter
    ({"gb": 44.0, "ld": 22.0, "fb": 26.0, "pu": 8.0}, "batter", "even"),          # nothing five points over the league's share
    ({"gb": 38.0, "ld": 27.0, "fb": 27.0, "pu": 8.0}, "pitcher", "even"),         # a pitcher is never labelled for line drives
    ({"gb": 48.0, "ld": 20.0, "fb": 24.0, "pu": 8.0}, "pitcher", "gb"),
])
def test_the_type_is_the_kind_of_ball_he_hits_more_than_the_league_by_five_points(mix, side, expect):
    assert bbp.type_key(mix, LG_MIX, side) == expect


def test_the_type_takes_the_largest_excess_when_two_clear_the_band():
    assert bbp.type_key({"gb": 48.0, "ld": 28.0, "fb": 20.0, "pu": 4.0}, LG_MIX, "batter") == "ld"


@pytest.mark.parametrize("xw,side,expect", [(0.420, "batter", "good"), (0.340, "batter", "bad"), (0.390, "batter", "even"),
                                              (0.348, "pitcher", "good"), (0.410, "pitcher", "bad"), (0.379, "pitcher", "even")])
def test_the_quality_is_his_expected_value_against_the_leagues_by_three_hundredths(xw, side, expect):
    assert bbp.quality_key(xw, 0.379, side) == expect


def test_the_luck_band_narrows_with_the_batted_balls_and_there_is_no_verdict_below_the_minimum():
    assert bbp.luck_band(100) == pytest.approx(bbp.LUCK_SD_PER_BALL / 10)
    assert bbp.luck_band(400) < bbp.luck_band(100) < bbp.luck_band(50)
    assert bbp.luck_key(0.070, 100, "batter") == "lucky" and bbp.luck_key(-0.070, 100, "batter") == "unlucky"
    assert bbp.luck_key(0.040, 400, "batter") == "lucky"           # the same gap is a verdict over more balls
    assert bbp.luck_key(0.040, 100, "batter") == "even"
    assert bbp.luck_key(0.200, 49, "batter") is None               # below the minimum: nothing to say


def test_a_pitcher_who_allowed_less_than_his_contact_deserved_is_running_lucky():
    assert bbp.luck_key(-0.080, 200, "pitcher") == "lucky" and bbp.luck_key(0.080, 200, "pitcher") == "unlucky"


# --- the payload


def test_no_aggregate_tables_or_no_rows_is_an_empty_payload_and_no_warning(league, caplog):
    conn = get_connection(league)
    conn.execute("DROP TABLE batted_ball_season")
    with caplog.at_level("DEBUG"):
        assert bbp.profile(conn, league, HITTER, "batter") == {"show": False}
    conn.close()
    conn = get_connection(league)
    init_schema(league)
    assert bbp.profile(conn, league, HITTER, "batter") == {"show": False}          # tables, but no rows
    assert not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR")]
    conn.close()


def test_a_player_with_fewer_than_fifty_batted_balls_gets_a_so_far_state_and_no_figures(built):
    conn, league = built
    seed_pid = 77
    conn.execute("INSERT INTO batted_ball_season (year, player_id, side, pa, bip, sum_ev, hard_n, sweet_n, gb_n, ld_n, fb_n, pu_n) "
                 "VALUES (2034, ?, 'batter', 60, 49, 4000.0, 10, 20, 20, 10, 15, 4)", (seed_pid,))
    conn.commit()
    out = bbp.profile(conn, league, seed_pid, "batter")
    assert out["show"] and out["state"] == "sofar" and out["bip"] == 49 and out["min"] == 50
    assert set(out) <= {"show", "state", "side", "season", "seasons", "bip", "min", "title", "gate"}


def test_a_hitters_payload_matches_his_balls_and_the_league(built):
    conn, league = built
    out = bbp.profile(conn, league, HITTER, "batter")
    mine = [r for r in rows(2034) if r["batter_id"] == HITTER and cq.is_batted(r)]
    n = len(mine)
    assert out["state"] == "ok" and out["season"] == 2034 and out["seasons"] == [2034, 2033] and out["bip"] == n and out["title"] == "Batted balls"
    lg = dict(conn.execute("SELECT * FROM batted_ball_league_season WHERE year = 2034").fetchone())
    gb = 100 * sum(r["launch_angle"] < 10 for r in mine) / n
    assert out["mix"]["shares"]["gb"] == pytest.approx(gb, abs=0.06)
    assert out["mix"]["league"]["gb"] == pytest.approx(100 * lg["lg_gb"], abs=0.06)
    assert out["headline"]["type"] in bbp.PHRASES["type"]["batter"].values() and out["headline"]["quality"] in bbp.PHRASES["quality"]["batter"].values()
    xw, woba = out["luck"]["expected"], out["luck"]["produced"]
    assert out["luck"]["gap"] == pytest.approx(woba - xw, abs=0.0006)
    assert out["luck"]["word"] in bbp.PHRASES["luck"].values() and len(out["luck"]["hist"]) == bbp.HIST_BINS
    assert sum(out["luck"]["hist"]) > 0
    labels = [n_["label"] for n_ in out["numbers"]]
    assert "How hard he hits it" in labels and "Sprint speed" in labels
    assert out["gate"] is True and out["mix"]["barrel"]["value"] >= 0 and out["summary"]


def test_a_pitchers_payload_is_the_balls_he_allowed_and_has_no_sprint_speed(built):
    conn, league = built
    out = bbp.profile(conn, league, PITCHER, "pitcher")
    assert out["title"] == "Batted balls allowed" and out["side"] == "pitcher"
    assert out["headline"]["type"] in bbp.PHRASES["type"]["pitcher"].values()
    assert "Sprint speed" not in [n["label"] for n in out["numbers"]]
    assert out["luck"]["kind"] in ("lucky", "unlucky", "even")


def test_the_ribbon_tint_is_his_value_per_kind_against_the_leagues_and_flips_for_a_pitcher(built):
    conn, league = built
    h, p = bbp.profile(conn, league, HITTER, "batter"), bbp.profile(conn, league, PITCHER, "pitcher")
    woba = reader.load_league_woba(league)
    lc = reader.league_contact_model(conn, woba, 2034)
    balls = [r for r in rows(2034) if r["batter_id"] == HITTER and cq.is_batted(r)]
    for k, t in h["mix"]["tint"].items():
        mine = [lc.model.predict(r["exit_velo"], r["launch_angle"]) for r in balls if bba.launch_class(r["launch_angle"]) == k]
        if len(mine) < bbp.MIN_CLASS_BALLS:
            assert t is None
        else:
            d = sum(mine) / len(mine) - lc.class_values[k]
            assert t == pytest.approx(0.5 + max(-1, min(1, d / bbp.TINT_SPAN)) * 0.5, abs=0.002)
    assert all(t is None or 0 <= t <= 1 for t in p["mix"]["tint"].values())


def test_a_season_whose_gate_failed_leaves_out_every_expected_figure(league):
    seed(league, rows(2034, n=600, hitter_share=3))
    conn = get_connection(league)
    bba.refresh(conn, league)
    out = bbp.profile(conn, league, HITTER, "batter")
    assert out["state"] == "ok" and out["gate"] is False and out["luck"] is None
    assert out["headline"]["quality"] is None and out["mix"]["barrel"] is None and set(out["mix"]["tint"].values()) == {None}
    assert not [n for n in out["numbers"] if "should have" in n["label"] or n["label"] == "Barrels"]
    conn.close()


def test_the_season_asked_for_is_used_and_an_unknown_one_is_empty(built):
    conn, league = built
    assert bbp.profile(conn, league, HITTER, "batter", 2033)["season"] == 2033
    assert bbp.profile(conn, league, HITTER, "batter", 1999) == {"show": False}


def test_the_payload_is_small(built):
    conn, league = built
    out = bbp.profile(conn, league, HITTER, "batter")
    assert len(json.dumps({k: v for k, v in out.items() if k != "fingerprint"})) < 4000          # the card without the map


def test_the_hard_hit_figure_carries_the_cut_as_a_note_and_no_league_figure(built):
    conn, league = built
    item = next(n for n in bbp.profile(conn, league, HITTER, "batter")["numbers"] if n["label"] == "Balls in the league's hardest quarter")
    assert item["note"].endswith("+ mph") and "league" not in item


def test_where_his_luck_sits_is_said_in_one_plain_sentence_either_way():
    scores = [-0.05, 0.0, 0.05]
    assert bbp.standing(0.05, scores, False) == " Luckier than 67% of the league's hitters."
    assert bbp.standing(-0.05, scores, True) == " Unluckier than 67% of the league's pitchers."
    assert bbp.standing(0.0, [], False) == ""


# --- the contact fingerprint: his balls binned on the contact model's own grid, the league's cells, and where half of the contact lands


def _his_bins(season_rows, pid, side="batter"):
    col = "batter_id" if side == "batter" else "pitcher_id"
    out = {}
    for r in season_rows:
        if r[col] == pid and cq.is_batted(r):
            e = int(min(max(r["exit_velo"], 50), 114.999) // 5)
            j = int(min(max(r["launch_angle"], -30), 65.999) // 6)
            out[(e, j)] = out.get((e, j), 0) + 1
    return out


def test_core_is_the_fewest_cells_that_hold_half_of_the_balls():
    counts = {(1, 1): 10.0, (2, 1): 6.0, (3, 1): 3.0, (4, 1): 1.0}
    assert bbp.core(counts, 0.5) == {(1, 1)}
    assert bbp.core(counts, 0.7) == {(1, 1), (2, 1)}
    assert bbp.core({}, 0.5) == set()


def test_smoothing_spreads_a_cell_over_its_neighbours_and_keeps_the_total():
    sm = bbp.smooth({(5, 0): 9.0})
    assert len(sm) == 9 and all(v == pytest.approx(1.0) for v in sm.values())
    assert sum(bbp.smooth({(5, 0): 4.0, (6, 1): 5.0}).values()) == pytest.approx(9.0)


def test_his_binned_balls_equal_a_recount_and_the_league_cells_are_the_models(built):
    conn, league = built
    fp = bbp.profile(conn, league, HITTER, "batter")["fingerprint"]
    mine = _his_bins(rows(2034), HITTER)
    got = {(c[0], c[1]): c[2] for c in fp["cells"] if c[2]}
    assert got == mine and sum(got.values()) == bbp.profile(conn, league, HITTER, "batter")["bip"]
    lc = reader.league_contact_model(conn, reader.load_league_woba(league), 2034)
    for e, j, _his, n, v in fp["cells"]:
        if n:
            assert n == lc.model.cells[(e, j)][0] and v == pytest.approx(round(1000 * lc.model._value((e, j))), abs=1)
    assert fp["grid"] == {"e0": 10, "e1": 23, "j0": -5, "j1": 10} and fp["cut"] == pytest.approx(
        conn.execute("SELECT hard_ev_cut FROM batted_ball_league_season WHERE year = 2034").fetchone()[0])


def test_his_core_holds_at_least_half_of_his_balls_and_the_leagues_is_where_the_league_lands(built):
    conn, league = built
    out = bbp.profile(conn, league, HITTER, "batter")
    fp = out["fingerprint"]
    mine = _his_bins(rows(2034), HITTER)
    in_core = sum(n for b, n in mine.items() if list(b) in fp["his_core"])
    assert in_core >= 0.5 * out["bip"] * 0.8                 # the core is chosen on smoothed counts, so it holds about half of the raw ones
    lg_counts = {(c[0], c[1]): c[3] for c in fp["cells"] if c[3]}
    assert sum(n for b, n in lg_counts.items() if list(b) in fp["lg_core"]) >= 0.4 * sum(lg_counts.values())
    assert all(10 <= e < 23 and -5 <= j <= 10 for e, j in fp["his_core"] + fp["lg_core"])


def test_the_barrel_zone_is_the_cells_at_or_above_the_barrel_cut(built):
    conn, league = built
    fp = bbp.profile(conn, league, HITTER, "batter")["fingerprint"]
    cut = conn.execute("SELECT barrel_value_cut FROM batted_ball_league_season WHERE year = 2034").fetchone()[0]
    lc = reader.league_contact_model(conn, reader.load_league_woba(league), 2034)
    expect = sorted([e, j] for (e, j), (n, _t) in lc.model.cells.items()
                    if n >= bbp.FP_MIN_LEAGUE_CELL and 10 <= e < 23 and -5 <= j <= 10 and lc.model._value((e, j)) >= cut)
    assert fp["barrel"] == expect and expect


def test_a_season_whose_gate_failed_has_his_balls_and_no_league_figures(league):
    seed(league, rows(2034, n=600, hitter_share=3))
    conn = get_connection(league)
    bba.refresh(conn, league)
    fp = bbp.profile(conn, league, HITTER, "batter")["fingerprint"]
    assert fp["league"] is False and fp["lg_core"] == [] and fp["barrel"] == [] and fp["his_core"]
    assert all(c[3] == 0 and c[4] == 0 for c in fp["cells"]) and "v_lo" not in fp
    conn.close()


def test_under_fifty_balls_has_no_fingerprint(built):
    conn, league = built
    conn.execute("INSERT INTO batted_ball_season (year, player_id, side, pa, bip, sum_ev, hard_n, sweet_n, gb_n, ld_n, fb_n, pu_n) "
                 "VALUES (2034, 78, 'batter', 60, 49, 4000.0, 10, 20, 20, 10, 15, 4)")
    conn.commit()
    assert "fingerprint" not in bbp.profile(conn, league, 78, "batter")


def test_the_numbers_give_the_middle_half_on_each_axis_for_him_and_for_the_league(built):
    conn, league = built
    out = bbp.profile(conn, league, HITTER, "batter")
    item = next(n for n in out["numbers"] if n["label"] == "Middle half of his balls")
    fp = out["fingerprint"]
    assert item["value"] == fp["his_mid"] and item["league"] == fp["lg_mid"] and "mph" in item["league"]
    ev = [c for c in fp["cells"] if c[2]]
    lo, hi = (int(x) for x in item["value"].split(" mph")[0].split(" to "))
    inside = sum(c[2] for c in ev if lo <= 5 * c[0] and 5 * c[0] + 5 <= hi)
    assert inside >= 0.5 * sum(c[2] for c in ev)                                  # at least half of his balls are inside the exit velocity range
    p = bbp.profile(conn, league, PITCHER, "pitcher")
    assert "Middle half of the balls allowed" in [n["label"] for n in p["numbers"]]


def test_the_middle_half_is_the_bin_edges_around_the_quartiles():
    assert bbp._middle({}) == ""
    assert bbp._middle({(12, 0): 10.0}) == "60 to 65 mph, 0 to 6 degrees"
    assert bbp._middle({(10, 0): 1.0, (12, 1): 2.0, (15, 3): 1.0}) == "50 to 65 mph, 0 to 12 degrees"


def test_the_payload_with_the_fingerprint_stays_under_nine_kilobytes(built):
    conn, league = built
    for pid, side in ((HITTER, "batter"), (PITCHER, "pitcher")):
        assert len(json.dumps(bbp.profile(conn, league, pid, side), separators=(",", ":"))) < 9000
