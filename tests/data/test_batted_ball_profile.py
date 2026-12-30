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



# --- review round 1: exact edges, the histogram, a pitcher's standing, NULL league values, the cache and the season lookup

HAND_YEAR = 2040


def hand_league(league_dir, players, side="batter", gate=1, sig="sig-1", **lg_over):
    """A league season written straight into the aggregate tables: ``players`` is [(pid, bip, xwoba, woba)], every ball the same."""
    conn = get_connection(league_dir)
    lg = {"year": HAND_YEAR, "pa": 9000, "bip": 7000, "hard_ev_cut": 97.0, "hard_share": 0.25, "sweet_lo": 8, "sweet_hi": 32, "gb_max": 10,
          "ld_max": 25, "fb_max": 50, "barrel_value_cut": 1.0 if gate else None, "barrel_share": 0.08 if gate else None, "gate_passed": gate,
          "lg_ev": 88.0, "lg_hard": 0.25, "lg_sweet": 0.35, "lg_barrel": 0.08 if gate else None, "lg_gb": 0.42, "lg_ld": 0.20, "lg_fb": 0.29,
          "lg_pu": 0.09, "lg_xwoba_con": 0.380 if gate else None, "lg_woba_con": 0.380, "lg_sprint": 27.0, "source_sig": sig, "built_at": "now"}
    lg.update(lg_over)
    conn.execute("DELETE FROM batted_ball_league_season WHERE year = ?", (HAND_YEAR,))
    conn.execute(f"INSERT INTO batted_ball_league_season ({', '.join(lg)}) VALUES ({', '.join('?' * len(lg))})", tuple(lg.values()))
    for pid, bip, xw, woba in players:
        gb, ld, fb = round(0.42 * bip), round(0.20 * bip), round(0.29 * bip)
        r = {"year": HAND_YEAR, "player_id": pid, "side": side, "pa": bip + 20, "bip": bip, "sum_ev": 88.0 * bip, "hard_n": bip // 4,
             "sweet_n": bip // 3, "barrel_n": bip // 12 if gate else None, "gb_n": gb, "ld_n": ld, "fb_n": fb, "pu_n": bip - gb - ld - fb,
             "sum_xwoba": xw * bip if gate else None, "sum_woba": woba * bip, "sprint_n": bip, "sprint_sum": 27.0 * bip}
        conn.execute(f"INSERT OR REPLACE INTO batted_ball_season ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
    conn.commit()
    return conn


def test_fifty_batted_balls_is_enough_and_forty_nine_is_so_far(league):
    conn = hand_league(league, [(1, 50, 0.38, 0.38), (2, 49, 0.38, 0.38)])
    assert bbp.profile(conn, league, 1, "batter")["state"] == "ok"
    assert bbp.profile(conn, league, 2, "batter")["state"] == "sofar"
    conn.close()


def test_exactly_five_points_over_the_league_is_a_type_and_a_tie_goes_to_the_earlier_kind():
    lg = {"gb": 42.0, "ld": 20.0, "fb": 29.0, "pu": 9.0}
    assert bbp.type_key({"gb": 47.0, "ld": 20.0, "fb": 24.0, "pu": 9.0}, lg, "batter") == "gb"         # 47 - 42 is exactly the band
    assert bbp.type_key({"gb": 35.3, "ld": 20.0, "fb": 24.1, "pu": 9.0}, {**lg, "gb": 30.3}, "batter") == "gb"   # 35.3 - 30.3 is 4.99999...
    assert bbp.type_key({"gb": 46.9, "ld": 20.0, "fb": 24.1, "pu": 9.0}, lg, "batter") == "even"
    assert bbp.type_key({"gb": 48.0, "ld": 26.0, "fb": 17.0, "pu": 9.0}, lg, "batter") == "gb"         # gb and ld both six over: gb first


def test_exactly_three_hundredths_is_a_quality_verdict_either_way():
    assert bbp.quality_key(0.379 + 0.030, 0.379, "batter") == "good"
    assert bbp.quality_key(0.344, 0.314, "batter") == "good"                  # 0.344 - 0.314 is a hair under 0.030 in floats
    assert bbp.quality_key(0.314, 0.344, "pitcher") == "good"
    assert bbp.quality_key(0.379 - 0.030, 0.379, "batter") == "bad"
    assert bbp.quality_key(0.379 - 0.030, 0.379, "pitcher") == "good"
    assert bbp.quality_key(0.379 + 0.029, 0.379, "batter") == "even"


def test_a_gap_exactly_on_the_band_edge_is_a_verdict():
    band = bbp.LUCK_SD_PER_BALL / math.sqrt(100)                   # 0.058, a float a hair under it
    assert bbp.luck_key(0.058, 100, "batter") == "lucky" and bbp.luck_key(-0.058, 100, "batter") == "unlucky"
    assert bbp.luck_key(round(band, 3), 100, "batter") == "lucky"
    assert bbp.luck_key(0.057, 100, "batter") == "even"
    assert bbp.luck_key(-0.058, 100, "pitcher") == "lucky"
    assert bbp.luck_key(0.344 - 0.286, 100, "batter") == "lucky"              # a gap of 0.058 worked out in floats (0.05799...)


def test_the_histogram_bars_are_exact_and_scores_past_the_span_are_counted_as_overflow():
    w = 2 * bbp.HIST_SPAN / bbp.HIST_BINS
    centre = [-bbp.HIST_SPAN + (i + 0.5) * w for i in range(bbp.HIST_BINS)]
    scores = [centre[0], centre[0], centre[5], centre[12], centre[23], -0.5, 0.5, 0.2]
    bars, overflow = bbp.histogram(scores)
    expect = [0] * bbp.HIST_BINS
    expect[0], expect[5], expect[12], expect[23] = 3, 1, 1, 3              # past the span is drawn in the end bar
    assert bars == expect and overflow == {"low": 1, "high": 2}
    assert bbp.histogram([]) == ([0] * bbp.HIST_BINS, {"low": 0, "high": 0})


def test_the_league_histogram_pools_the_players_with_fifty_or_more_balls(league):
    w = 2 * bbp.HIST_SPAN / bbp.HIST_BINS
    gap = lambda i: -bbp.HIST_SPAN + (i + 0.5) * w                       # noqa: E731
    conn = hand_league(league, [(1, 100, 0.380, 0.380 + gap(12)), (2, 100, 0.380, 0.380 + gap(3)), (3, 100, 0.380, 0.380 + gap(3)),
                                (4, 100, 0.380, 0.380 + 0.30), (5, 49, 0.380, 0.380 + gap(20))])        # 5 is under fifty: not pooled
    bbp.clear_histogram_cache()
    bars, scores, overflow = bbp.league_luck(conn, "batter", HAND_YEAR, "sig-1")
    expect = [0] * bbp.HIST_BINS
    expect[3], expect[12], expect[23] = 2, 1, 1
    assert bars == expect and len(scores) == 4 and overflow == {"low": 0, "high": 1}
    conn.close()


def test_a_pitchers_score_is_flipped_and_his_standing_is_among_pitchers(league):
    # four pitchers who allowed less than their contact deserved by 0.06, 0.02, 0.00 and -0.04: lucky scores 0.06, 0.02, 0, -0.04
    conn = hand_league(league, [(11, 200, 0.380, 0.320), (12, 200, 0.380, 0.360), (13, 200, 0.380, 0.380), (14, 200, 0.380, 0.420)],
                       side="pitcher")
    bbp.clear_histogram_cache()
    out = bbp.profile(conn, league, 11, "pitcher")
    luck = out["luck"]
    assert luck["gap"] == pytest.approx(-0.060, abs=1e-9) and luck["score"] == pytest.approx(0.060, abs=1e-9)
    assert luck["kind"] == "lucky" and luck["word"] == "Running lucky"
    assert luck["tip"].endswith(" Luckier than 75% of the league's pitchers.")
    even = bbp.profile(conn, league, 14, "pitcher")["luck"]          # -0.04 at 200 balls is inside the band (0.041): no standing sentence
    assert even["kind"] == "even" and "luckier" not in even["tip"].lower()
    assert "the contact he allows should have allowed" in luck["tip"]
    assert luck["overflow"] == {"low": 0, "high": 0}
    conn.close()


def test_the_league_histogram_is_read_once_per_league_season_and_side_until_the_season_is_rebuilt(league, monkeypatch):
    conn = hand_league(league, [(1, 100, 0.38, 0.40), (2, 100, 0.38, 0.36)])
    bbp.clear_histogram_cache()
    calls = []
    real = bba.season_totals_by_player
    monkeypatch.setattr(bba, "season_totals_by_player", lambda *a, **k: calls.append(a) or real(*a, **k))
    bbp.profile(conn, league, 1, "batter")
    bbp.profile(conn, league, 2, "batter")
    assert len(calls) == 1
    conn.close()
    conn = hand_league(league, [(1, 100, 0.38, 0.40), (2, 100, 0.38, 0.36)], sig="sig-2")       # a rebuilt season: read again
    bbp.profile(conn, league, 1, "batter")
    assert len(calls) == 2
    conn.close()


def test_null_league_values_leave_the_league_figure_blank_and_never_raise(league):
    conn = hand_league(league, [(1, 100, 0.38, 0.40)], lg_ev=None, lg_sweet=None, lg_sprint=None, lg_gb=None, lg_ld=None, lg_fb=None,
                       lg_pu=None, lg_barrel=None, lg_xwoba_con=None, lg_woba_con=None)
    out = bbp.profile(conn, league, 1, "batter")
    assert out["state"] == "ok" and out["headline"]["type"] == "Balanced hitter"
    by = {n["label"]: n for n in out["numbers"]}
    assert by["How hard he hits it"]["league"] == "" and by["Balls at the best angle"]["league"] == "" and by["Sprint speed"]["league"] == ""
    assert by["Ground balls"]["league"] == "" and out["mix"]["league"]["gb"] is None and "league" not in out["mix"]["tips"]["gb"]
    assert out["mix"]["barrel"] is None and out["headline"]["quality"] is None
    assert by["What the contact should have produced"]["league"] == "" and by["What it produced"]["league"] == ""
    json.dumps(out)
    conn.close()


def test_the_tint_is_the_gap_per_ball_over_the_span_from_hand_numbers():
    assert bbp.tint(0.400, 0.340, "batter") == 0.75             # 0.06 better per ball, half of TINT_SPAN: three quarters of the way to red
    assert bbp.tint(0.400, 0.340, "pitcher") == 0.25            # the same balls allowed are worse for a pitcher
    assert bbp.tint(0.340, 0.340, "batter") == 0.5
    assert bbp.tint(0.700, 0.340, "batter") == 1.0 and bbp.tint(0.000, 0.340, "batter") == 0.0      # clamped


def test_the_seasons_of_a_player_are_primary_key_lookups_not_a_table_scan(built):
    conn, _ = built
    plan = " ".join(str(r[-1]) for r in conn.execute("EXPLAIN QUERY PLAN " + bbp.HAS_SEASON_SQL, (2034, HITTER, "batter")))
    assert "SEARCH" in plan and "SCAN" not in plan, plan
    assert bbp.seasons_of(conn, HITTER, "batter") == [2034, 2033] and bbp.seasons_of(conn, 99999, "batter") == []


def test_the_payload_size_is_pinned_to_the_measured_size(built):
    conn, league = built
    out = bbp.profile(conn, league, HITTER, "batter")
    size = len(json.dumps({k: v for k, v in out.items() if k != "fingerprint"}))
    assert 2400 <= size <= 3200, size                            # the card without the map: about 2.7 KB on this fixture


def test_the_hard_hit_figure_carries_the_cut_as_a_note_and_no_league_figure(built):
    conn, league = built
    item = next(n for n in bbp.profile(conn, league, HITTER, "batter")["numbers"] if n["label"] == "Balls in the league's hardest quarter")
    assert item["note"].endswith("+ mph") and "league" not in item


def test_where_his_luck_sits_is_said_in_one_plain_sentence_either_way():
    scores = [-0.05, 0.0, 0.05]
    assert bbp.standing(0.05, scores, False) == " Luckier than 67% of the league's hitters."
    assert bbp.standing(-0.05, scores, True) == " Unluckier than 67% of the league's pitchers."
    assert bbp.standing(0.0, [], False) == ""


# --- the contact fingerprint: his balls on the contact model's own bins inside the map's window, the league's cells, the densest halves

IN_WINDOW = lambda e, j: bbp.E0 <= e <= bbp.E1 and bbp.J0 <= j <= bbp.J1          # noqa: E731


def _his_bins(season_rows, pid, side="batter"):
    """His balls on the model's own bins (cq.bin_of, not a copied clamp): (the bins inside the map's window, the balls off the map)."""
    col = "batter_id" if side == "batter" else "pitcher_id"
    out, off = {}, 0
    for r in season_rows:
        if r[col] == pid and cq.is_batted(r):
            b = cq.bin_of(r["exit_velo"], r["launch_angle"])
            if IN_WINDOW(*b):
                out[b] = out.get(b, 0) + 1
            else:
                off += 1
    return out, off


def test_the_core_is_the_densest_cells_that_hold_half_of_the_raw_balls():
    counts = {(1, 1): 10.0, (2, 1): 6.0, (3, 1): 3.0, (4, 1): 1.0}
    # densities (3 by 3 blur): (2,1) 19/9, (1,1) 16/9, (3,1) 10/9, (4,1) 4/9; the raw balls are added in that order until half are held
    assert bbp.core(counts, 0.5) == {(2, 1), (1, 1)}
    assert bbp.core(counts, 0.2) == {(2, 1)}
    assert bbp.core({}, 0.5) == set()


def test_smoothing_spreads_a_cell_over_its_neighbours_and_keeps_the_total():
    sm = bbp.smooth({(5, 0): 9.0})
    assert len(sm) == 9 and all(v == pytest.approx(1.0) for v in sm.values())
    assert sum(bbp.smooth({(5, 0): 4.0, (6, 1): 5.0}).values()) == pytest.approx(9.0)


def test_his_balls_are_the_models_bins_and_the_ones_outside_the_window_are_off_the_map_not_clamped(built):
    conn, league = built
    out = bbp.profile(conn, league, HITTER, "batter")
    fp = out["fingerprint"]
    mine, off = _his_bins(rows(2034), HITTER)
    got = {(c[0], c[1]): c[2] for c in fp["cells"] if c[2]}
    assert got == mine and off > 0 and fp["off_map"] == off and sum(got.values()) + off == out["bip"]
    assert all(IN_WINDOW(c[0], c[1]) for c in fp["cells"])
    lc = reader.league_contact_model(conn, reader.load_league_woba(league), 2034)
    for e, j, _his, n, v in fp["cells"]:
        if n:
            assert n == lc.model.bin_counts()[(e, j)] and v == pytest.approx(round(1000 * lc.model.bin_value((e, j))), abs=1)
    assert fp["grid"] == {"e0": 10, "e1": 23, "j0": -5, "j1": 10} and fp["cut"] == pytest.approx(
        conn.execute("SELECT hard_ev_cut FROM batted_ball_league_season WHERE year = 2034").fetchone()[0])
    item = next(n for n in out["numbers"] if n["label"] == "Balls off the map")
    assert item["value"] == f"{off}" and "under 50 mph" in item["tip"]


def test_both_outlines_hold_half_of_their_raw_balls_by_the_same_rule(built):
    conn, league = built
    for pid, side in ((HITTER, "batter"), (PITCHER, "pitcher")):
        fp = bbp.profile(conn, league, pid, side)["fingerprint"]
        for idx, key in ((2, "his_core"), (3, "lg_core")):
            raw = {(c[0], c[1]): c[idx] for c in fp["cells"] if c[idx]}
            total, held = sum(raw.values()), sum(n for b, n in raw.items() if list(b) in fp[key])
            assert 0.5 * total <= held < 0.5 * total + max(raw.values()), (side, key, held, total)
            assert [list(b) for b in sorted(bbp.core({b: float(n) for b, n in raw.items()}))] == fp[key]


def test_the_wash_is_centred_on_the_leagues_value_per_ball(built):
    conn, league = built
    fp = bbp.profile(conn, league, HITTER, "batter")["fingerprint"]
    lc = reader.league_contact_model(conn, reader.load_league_woba(league), 2034)
    n = sum(lc.model.bin_counts().values())
    mean = sum(c * lc.model.bin_value(b) for b, c in lc.model.bin_counts().items()) / n
    assert fp["v_mid"] == round(1000 * mean) and fp["v_lo"] < fp["v_mid"] < fp["v_hi"]


def test_the_barrel_zone_is_the_cells_at_or_above_the_barrel_cut(built):
    conn, league = built
    fp = bbp.profile(conn, league, HITTER, "batter")["fingerprint"]
    cut = conn.execute("SELECT barrel_value_cut FROM batted_ball_league_season WHERE year = 2034").fetchone()[0]
    lc = reader.league_contact_model(conn, reader.load_league_woba(league), 2034)
    expect = sorted([e, j] for (e, j), n in lc.model.bin_counts().items()
                    if n >= bbp.FP_MIN_LEAGUE_CELL and IN_WINDOW(e, j) and lc.model.bin_value((e, j)) >= cut)
    assert fp["barrel"] == expect and expect


def test_a_season_whose_gate_failed_has_his_balls_and_no_league_figures(league):
    seed(league, rows(2034, n=600, hitter_share=3))
    conn = get_connection(league)
    bba.refresh(conn, league)
    fp = bbp.profile(conn, league, HITTER, "batter")["fingerprint"]
    assert fp["league"] is False and fp["lg_core"] == [] and fp["barrel"] == [] and fp["his_core"]
    assert all(c[3] == 0 and c[4] == 0 for c in fp["cells"]) and "v_lo" not in fp and "v_mid" not in fp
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
    item = next(n for n in out["numbers"] if n["label"] == "Middle half of his balls on the map")
    fp = out["fingerprint"]
    assert item["value"] == fp["his_mid"] and item["league"] == fp["lg_mid"] and "mph" in item["league"]
    ev = [c for c in fp["cells"] if c[2]]
    lo, hi = (int(x) for x in item["value"].split(" mph")[0].split(" to "))
    inside = sum(c[2] for c in ev if lo <= 5 * c[0] and 5 * c[0] + 5 <= hi)
    assert inside >= 0.5 * sum(c[2] for c in ev)                                  # at least half of his balls are inside the exit velocity range
    p = bbp.profile(conn, league, PITCHER, "pitcher")
    assert "Middle half of the balls allowed on the map" in [n["label"] for n in p["numbers"]]


def test_the_middle_half_is_the_bin_edges_around_the_quartiles_and_the_top_bin_is_open():
    assert bbp._middle({}) == ""
    assert bbp._middle({(12, 0): 10.0}) == "60 to 65 mph, 0 to 6 degrees"
    assert bbp._middle({(10, 0): 1.0, (12, 1): 2.0, (15, 3): 1.0}) == "50 to 65 mph, 0 to 12 degrees"
    assert bbp._middle({(23, 2): 3.0}) == "115+ mph, 12 to 18 degrees"


def test_the_payload_with_the_fingerprint_is_pinned_to_the_measured_size(built):
    conn, league = built
    sizes = [len(json.dumps(bbp.profile(conn, league, pid, side))) for pid, side in ((HITTER, "batter"), (PITCHER, "pitcher"))]
    assert all(8700 <= n <= 10600 for n in sizes), sizes           # measured 9,649 and 9,653 bytes on this fixture (its balls spread evenly over the map)


def test_outside_the_band_an_unlucky_hitter_is_told_how_unlucky_and_inside_it_nothing_is_said(league):
    conn = hand_league(league, [(1, 400, 0.380, 0.330), (2, 400, 0.380, 0.370), (3, 400, 0.380, 0.400), (4, 400, 0.380, 0.420)])
    bbp.clear_histogram_cache()
    out = bbp.profile(conn, league, 1, "batter")["luck"]
    assert out["kind"] == "unlucky" and out["tip"].endswith(" Unluckier than 75% of the league's hitters.")
    assert "his contact should have produced" in out["tip"]
    assert "luckier" not in bbp.profile(conn, league, 2, "batter")["luck"]["tip"].lower()        # -0.010 at 400 balls (band 0.029)
    conn.close()


def test_hard_ev_cut_and_sum_ev_cannot_be_null_so_figures_need_no_guard_for_them(league):
    conn = get_connection(league)
    notnull = {r[1]: r[3] for r in conn.execute("PRAGMA table_info(batted_ball_league_season)")}
    assert notnull["hard_ev_cut"] == 1
    assert {r[1]: r[3] for r in conn.execute("PRAGMA table_info(batted_ball_season)")}["sum_ev"] == 1
    conn.close()


def test_a_score_exactly_on_the_span_is_inside_it_and_only_beyond_it_is_overflow():
    bars, overflow = bbp.histogram([bbp.HIST_SPAN, -bbp.HIST_SPAN])
    assert overflow == {"low": 0, "high": 0} and bars[0] == 1 and bars[-1] == 1
    assert bbp.histogram([bbp.HIST_SPAN + 1e-9, -bbp.HIST_SPAN - 1e-9])[1] == {"low": 1, "high": 1}


def test_the_luck_cache_is_emptied_when_it_reaches_64_entries(league):
    conn = hand_league(league, [(1, 100, 0.38, 0.40)])
    bbp.clear_histogram_cache()
    for i in range(bbp._LUCK_CACHE_MAX):
        bbp.league_luck(conn, "batter", HAND_YEAR, f"sig-{i}")
    assert len(bbp._LUCK_CACHE) == bbp._LUCK_CACHE_MAX
    bbp.league_luck(conn, "batter", HAND_YEAR, "one-more")
    assert len(bbp._LUCK_CACHE) == 1 and any(k[-1] == "one-more" for k in bbp._LUCK_CACHE)
    conn.close()


def test_the_contact_model_exposes_its_bins_and_their_values():
    m = cq.ContactModel(league_mean=0.42, n=5, cells={(18, 2): (4, 2.0), (10, -1): (1, 0.1)})
    assert m.bin_counts() == {(18, 2): 4, (10, -1): 1}
    assert m.bin_value((18, 2)) == m._value((18, 2))
