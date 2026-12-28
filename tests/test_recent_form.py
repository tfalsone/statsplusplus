"""tests/test_recent_form.py: the data behind the player page's Recent form panel (#145 slice 5).

The data layer runs on a temp league directory; the route on the real app against an on-disk fixture league in the
pytest data dir. Expected numbers are worked out by hand from the rows the test writes.
"""

from __future__ import annotations

import json
import os
import random
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from statsplusplus.data import atbats_ingest as ab
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data import recent_form as rf
from statsplusplus.data.db import get_connection, init_schema

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
K_, BB, GO, AO, S, D, T, HR, HBP = 1, 2, 4, 5, 6, 7, 8, 9, 10
HITTER, PITCHER, PROSPECT, SLUG = 100, 101, 103, "_rf_route"


def api_row(pa_id, date, result, ev=0.0, la=0, batter=HITTER, pitcher=PITCHER, game=None, sac=0, game_type=0):
    return {"id": pa_id, "player_id": batter, "pitcher_id": pitcher, "team_id": 1, "game_id": game or pa_id,
            "date": date, "time": 1905, "game_type": game_type, "inning": 1, "outs": 0, "result": result, "sac": sac,
            "hit_loc": 0, "hit_xy": 255, "exit_velo": ev, "launch_angle": la, "sprint_speed": 28 if ev else 0}


def player_rows(n, start_id=1, batter=HITTER, pitcher=PITCHER):
    """n PAs on consecutive days: a repeating strikeout, walk, single, ground out, home run, fly out pattern."""
    pattern = [(K_, 0.0, 0), (BB, 0.0, 0), (S, 92.0, 12), (GO, 70.0, -10), (HR, 104.0, 28), (AO, 85.0, 30)]
    return [api_row(start_id + i, f"2034-{4 + i // 28:02d}-{1 + i % 28:02d}", *pattern[i % 6], batter=batter, pitcher=pitcher)
            for i in range(n)]


def background(n, seed, signal=True, first_id=10_000):
    """The rest of the league: n batted balls from other players, results following exit velocity and angle."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        ev, la = round(rng.uniform(40, 115), 1), rng.randint(-60, 70)
        if signal:
            p_hr = 0.6 if (ev > 98 and 18 < la < 36) else 0.02
            p_hit = 0.55 if (ev > 82 and 4 < la < 22) else 0.12
            u = rng.random()
            res = HR if u < p_hr else S if u < p_hr + p_hit else GO
        else:
            res = rng.choice([GO, GO, GO, S, HR])
        out.append(api_row(first_id + i, f"2034-{4 + i * 100 // n // 30:02d}-{1 + (i * 100 // n) % 28:02d}", res, ev, la,
                           batter=500 + i % 40, pitcher=600 + i % 30, game=first_id + i))
    return out


def make_league(tmp_path, *, weights=True):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    conn = get_connection(d)
    for pid, role in ((HITTER, 0), (PITCHER, 11), (PROSPECT, 0)):
        conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (?,?,?,?,?,?,?)",
                     (pid, f"P{pid}", 27, 1, "1", 8 if role == 0 else 1, role))
    conn.commit()
    conn.close()
    if weights:
        (d / "config" / "tool_weights.json").write_text(json.dumps(
            {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    return d


def seed(league_dir, rows):
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, rows)
    conn.commit()
    conn.close()


@pytest.fixture(autouse=True)
def _fresh_cache():
    reader.clear_contact_cache()
    yield
    reader.clear_contact_cache()


def run(league_dir, pid=HITTER, **kw):
    conn = get_connection(league_dir)
    try:
        return rf.recent_form(conn, league_dir, pid, **kw)
    finally:
        conn.close()


def hand_woba(codes, sacs=()):
    n = len(codes)
    num = sum({BB: W["ubb"], S: W["b1"], D: W["b2"], T: W["b3"], HR: W["hr"], HBP: W["hbp"]}.get(c, 0.0) for c in codes)
    return num / n


# --- hidden states


def test_a_player_with_no_plate_appearances_has_no_panel(tmp_path):
    d = make_league(tmp_path)
    seed(d, background(300, 1))
    assert run(d, PROSPECT) == {"available": False}


def test_a_league_that_never_ingested_has_no_panel(tmp_path):
    d = make_league(tmp_path)
    assert run(d, HITTER) == {"available": False}


def test_an_unknown_player_has_no_panel(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(40))
    assert run(d, 424242) == {"available": False}


def test_a_player_with_only_spring_training_in_the_season_has_no_panel(tmp_path):
    d = make_league(tmp_path)
    seed(d, [api_row(i + 1, "2034-03-01", S, 90.0, 10, game_type=2) for i in range(30)])
    assert run(d, HITTER) == {"available": False}


def test_the_page_gate_is_an_indexed_lookup(tmp_path):
    d = make_league(tmp_path)
    conn = get_connection(d)
    assert reader.has_plate_appearances(conn, HITTER, "batter") is False             # the table exists but is empty
    conn.close()
    seed(d, player_rows(3))
    conn = get_connection(d)
    assert reader.has_plate_appearances(conn, HITTER, "batter") is True
    assert reader.has_plate_appearances(conn, HITTER, "pitcher") is False
    assert reader.has_plate_appearances(conn, PITCHER, "pitcher") is True
    with pytest.raises(ValueError):
        reader.has_plate_appearances(conn, HITTER, "umpire")
    conn.close()


# --- a hitter with a full window


def test_a_hitter_gets_the_last_100_pa_against_his_season_and_the_league(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(130)
    seed(d, mine + background(6000, 2))
    out = run(d)
    codes = [r["result"] for r in mine]
    assert out["available"] is True and out["role"] == "batter" and out["unit"] == "PA" and out["n"] == 130
    assert out["window"] == 100 and out["stat"] == "woba" and out["enough"] is True
    assert out["current"] == pytest.approx(hand_woba(codes[-100:]))
    assert out["season_value"] == pytest.approx(hand_woba(codes))
    bg = [r["result"] for r in background(6000, 2)]
    assert out["league"] == pytest.approx(hand_woba(codes + bg))
    assert out["higher_is_better"] is True and out["format"] == "rate"
    assert out["windows"] == [25, 50, 100, 200] and out["season"] == 2034
    assert len(out["points"]) == 31 and out["points"][-1]["v"] == pytest.approx(out["current"])
    assert out["points"][0]["pa"] == 100 and out["points"][-1]["pa"] == 130


def test_every_chip_the_league_can_show_is_listed_with_its_plain_name(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 3))
    out = run(d)
    assert [(s["key"], s["label"]) for s in out["stats"]] == [
        ("woba", "Results"), ("xwoba", "Contact quality"), ("k_pct", "K%"), ("bb_pct", "BB%"), ("ops", "OPS")]
    assert all(s["tip"] for s in out["stats"])                    # the standard name lives in the tooltip
    assert "wOBA" in out["stats"][0]["tip"] and "xwOBA" in out["stats"][1]["tip"]
    assert "intentional" in out["stats"][0]["tip"].lower()        # the walk caveat is a tooltip, not panel text


def test_a_rate_in_percent_is_formatted_as_a_percent(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(120)
    seed(d, mine + background(6000, 4))
    out = run(d, window=25, stat="k_pct")
    last = [r["result"] for r in mine][-25:]
    assert out["format"] == "pct" and out["current"] == pytest.approx(100 * last.count(K_) / 25)
    assert out["higher_is_better"] is False


def test_the_window_and_the_stat_can_be_asked_for(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(130)
    seed(d, mine + background(6000, 5))
    out = run(d, window=50, stat="bb_pct")
    assert out["window"] == 50 and out["stat"] == "bb_pct"
    assert out["current"] == pytest.approx(100 * [r["result"] for r in mine][-50:].count(BB) / 50)


def test_a_window_or_stat_that_is_not_offered_is_refused(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 6))
    for kw in ({"window": 30}, {"stat": "avg"}, {"stat": "nonsense"}):
        with pytest.raises(ValueError):
            run(d, **kw)


# --- fewer PAs than the window


def test_a_short_series_shows_the_count_and_no_trend(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(60) + background(6000, 7))
    out = run(d)
    assert out["available"] is True and out["enough"] is False
    assert out["label"] == "60 PA" and out["n"] == 60
    assert out["current"] is None and out["points"] == []
    assert out["season_value"] is not None and out["league"] is not None       # the season and league still show


# --- contact quality only when the league's gate passed


def test_contact_quality_is_offered_only_when_the_gate_passed(tmp_path):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 8, signal=False))
    out = run(d)
    assert [s["key"] for s in out["stats"]] == ["woba", "k_pct", "bb_pct", "ops"]
    with pytest.raises(ValueError):
        run(d, stat="xwoba")


def test_contact_quality_counts_each_batted_ball_at_the_modelled_value(tmp_path):
    d = make_league(tmp_path)
    mine = player_rows(130)
    seed(d, mine + background(6000, 9))
    got = run(d, stat="xwoba")
    plain = run(d, stat="woba")
    assert got["stat"] == "xwoba" and got["current"] is not None
    assert got["current"] != pytest.approx(plain["current"])             # the modelled values differ from the results
    assert got["league"] == pytest.approx(plain["league"])               # and the league reference is the league's wOBA


def test_without_a_calibration_there_is_no_results_or_contact_chip(tmp_path):
    d = make_league(tmp_path, weights=False)
    seed(d, player_rows(130) + background(6000, 10))
    out = run(d)
    assert [s["key"] for s in out["stats"]] == ["k_pct", "bb_pct", "ops"] and out["stat"] == "ops"
    with pytest.raises(ValueError):
        run(d, stat="woba")


# --- pitchers: batters faced, the other direction


def test_a_pitcher_reads_the_batters_he_faced_and_the_other_direction(tmp_path):
    d = make_league(tmp_path)
    faced = player_rows(130)                                  # HITTER batting against PITCHER
    seed(d, faced + background(6000, 11))
    out = run(d, PITCHER, stat="k_pct", window=100)
    assert out["role"] == "pitcher" and out["unit"] == "BF" and out["n"] == 130 and out["label"] == "130 BF"
    assert out["higher_is_better"] is True                    # a pitcher wants more strikeouts
    assert out["current"] == pytest.approx(100 * [r["result"] for r in faced][-100:].count(K_) / 100)
    assert run(d, PITCHER, stat="woba")["higher_is_better"] is False
    assert run(d, PITCHER, stat="bb_pct")["higher_is_better"] is False


# --- a page view does not re-aggregate


def test_a_second_request_inside_the_ttl_does_not_read_the_league_again(tmp_path, monkeypatch):
    d = make_league(tmp_path)
    seed(d, player_rows(130) + background(6000, 12))
    calls = {"balls": 0, "mix": 0}
    real_balls = reader.load_batted_balls
    monkeypatch.setattr(reader, "load_batted_balls",
                        lambda *a, **k: (calls.__setitem__("balls", calls["balls"] + 1), real_balls(*a, **k))[1])
    clock = [1000.0]
    monkeypatch.setattr(reader, "_now", lambda: clock[0])
    conn = get_connection(d)
    first = rf.recent_form(conn, d, HITTER, stat="xwoba")
    seen = []
    conn.set_trace_callback(lambda sql: seen.append(sql))
    clock[0] += 10
    again = rf.recent_form(conn, d, HITTER, window=50, stat="k_pct")
    conn.close()
    assert calls["balls"] == 1 and first["available"] and again["available"]
    assert not [s for s in seen if "GROUP BY" in s.upper()]               # no league aggregate inside the TTL
    assert not [s for s in seen if "FROM plate_appearances WHERE year" in s and "exit_velo" in s]   # no fingerprint


# --- the route


@pytest.fixture(scope="module")
def route_client():
    from _fixture_league import build_fixture, remove_fixture
    league = build_fixture(SLUG, with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    seed(league, player_rows(130) + background(6000, 13))
    prev = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = SLUG
    from statsplusplus.web.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    try:
        with app.test_client() as c:
            yield c
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(SLUG)


@pytest.mark.real_web
def test_the_route_returns_the_panel_data_with_the_default_window_and_stat(route_client):
    r = route_client.get(f"/api/player/{HITTER}/recent-form")
    assert r.status_code == 200 and r.is_json
    j = r.get_json()
    assert j["available"] is True and j["window"] == 100 and j["stat"] == "woba" and j["unit"] == "PA"


@pytest.mark.real_web
def test_the_route_takes_a_window_and_a_stat(route_client):
    j = route_client.get(f"/api/player/{HITTER}/recent-form?window=25&stat=k_pct").get_json()
    assert j["window"] == 25 and j["stat"] == "k_pct" and len(j["points"]) == 106


@pytest.mark.real_web
def test_the_route_reads_a_pitcher_as_batters_faced(route_client):
    j = route_client.get(f"/api/player/{PITCHER}/recent-form").get_json()
    assert j["role"] == "pitcher" and j["unit"] == "BF"


@pytest.mark.real_web
def test_the_route_refuses_what_is_not_offered(route_client):
    assert route_client.get(f"/api/player/{HITTER}/recent-form?window=30").status_code == 400
    assert route_client.get(f"/api/player/{HITTER}/recent-form?stat=avg").status_code == 400
    assert route_client.get(f"/api/player/{HITTER}/recent-form?window=abc").status_code == 400


@pytest.mark.real_web
def test_the_route_says_nothing_to_show_for_a_player_with_no_plate_appearances(route_client):
    r = route_client.get(f"/api/player/{PROSPECT}/recent-form")
    assert r.status_code == 200 and r.get_json() == {"available": False}
    assert route_client.get("/api/player/999999/recent-form").get_json() == {"available": False}
