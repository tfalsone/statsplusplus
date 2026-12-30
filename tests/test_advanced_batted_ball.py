"""tests/test_advanced_batted_ball.py: the Advanced tab's batted-ball metrics and season choice (#145 slice 7, part B).

The real app against on-disk fixture leagues (Flask test client). Fixture league A has three seasons in the aggregate: 2033 (the
fixture's stat year), 2032 (no stat line in the stat tables) and 2031 (too thin for the contact model, so no expected-wOBA
columns). Fixture league B has plate appearances nowhere and no aggregate. What the browser does with the script is in
tests/test_advanced_batted_ball_browser.py (Playwright, skipped where it is not installed).
"""

from __future__ import annotations

import json
import os
import random
import re
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

pytestmark = pytest.mark.real_web          # the real app against an on-disk fixture league (see tests/conftest.py)

from batted_ball_queries import GAP, HARD, HARD_ALLOWED  # noqa: E402

SLUG_A, SLUG_B = "_adv_bb_a", "_adv_bb_b"
STATIC = _ROOT / "web" / "static"
W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
GO, S, HR = 4, 6, 9
HITTERS, PITCHERS = (100, 200), (101, 102, 201)


def rows_for(year: int, n: int, seed: int) -> list[dict]:
    """n batted balls whose result follows exit velocity and launch angle, spread over the fixture's players and some others."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        ev, la = round(rng.uniform(40, 115), 1), rng.randint(-60, 70)
        p_hr = 0.6 if (ev > 98 and 18 < la < 36) else 0.02
        p_hit = 0.55 if (ev > 82 and 4 < la < 22) else 0.12
        u = rng.random()
        res = HR if u < p_hr else S if u < p_hr + p_hit else GO
        # 103 is a minor leaguer (no stat line, position SS), 101 a pitcher who bats, 1000+ are not in the players table
        batter = 103 if i % 30 == 0 else 101 if i % 31 == 0 else HITTERS[i % 2] if i % 3 else 1000 + i % 30
        pitcher = PITCHERS[i % 3] if i % 4 else 2000 + i % 12
        out.append({"pa_id": year * 10_000 + i, "year": year, "date": f"{year}-{4 + i * 5 // n:02d}-{1 + i % 27:02d}", "time": 1905,
                    "game_id": 1, "game_type": 0, "batter_id": batter, "pitcher_id": pitcher, "team_id": 1, "inning": 1, "outs": 0,
                    "result": res, "sac": 0, "hit_loc": 0, "hit_xy": 0, "exit_velo": ev, "launch_angle": la,
                    "sprint_speed": 24 + i % 9})
    return out


def seed_pa(league: Path, rows: list[dict]) -> None:
    from statsplusplus.data.db import get_connection
    conn = get_connection(league)
    for r in rows:
        conn.execute(f"INSERT INTO plate_appearances ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
    conn.commit()
    conn.close()


def app_for(slug: str):
    prev = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = slug
    from statsplusplus.web.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    return app, prev


def restore(prev) -> None:
    if prev is None:
        os.environ.pop("STATSPP_LEAGUE", None)
    else:
        os.environ["STATSPP_LEAGUE"] = prev


@pytest.fixture(scope="module")
def raw():
    """The seeded rows by season, for recomputing what the page shows."""
    return {2033: rows_for(2033, 4000, 1), 2032: rows_for(2032, 4000, 2), 2031: rows_for(2031, 400, 3)}


def seed_sql(league: Path, table: str, rows: list[dict]) -> None:
    from statsplusplus.data.db import get_connection
    conn = get_connection(league)
    for r in rows:
        conn.execute(f"INSERT OR REPLACE INTO {table} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
    conn.commit()
    conn.close()


# 2031: hitter 100 was traded (two stints), 200 and the minor leaguer 103 have one; pitcher 101 was traded, 201 has one.
BAT_2031 = [
    dict(player_id=100, team_id=1, pa=300, ab=270, h=80, d=15, t=1, hr=10, bb=25, k=60, sb=5, war=1.5, hbp=3, sf=2, cs=0, rbi=0, g=100),
    dict(player_id=100, team_id=2, pa=150, ab=135, h=30, d=6, t=0, hr=4, bb=12, k=30, sb=2, war=0.5, hbp=1, sf=1, cs=0, rbi=0, g=50),
    dict(player_id=200, team_id=2, pa=380, ab=350, h=91, d=18, t=1, hr=12, bb=25, k=80, sb=3, war=1.2, hbp=2, sf=3, cs=0, rbi=0, g=100),
    dict(player_id=103, team_id=1, pa=200, ab=180, h=45, d=8, t=1, hr=5, bb=15, k=40, sb=4, war=0.4, hbp=2, sf=1, cs=0, rbi=0, g=60),
]
PIT_2031 = [
    dict(player_id=101, team_id=1, ip=100.0, outs=300, g=20, gs=20, er=40, k=100, bb=30, ha=90, hra=10, fb=150, war=2.0, r=45, w=0, l=0, sv=0, hld=0, bs=0, qs=0),
    dict(player_id=101, team_id=2, ip=50.0, outs=150, g=10, gs=10, er=20, k=50, bb=15, ha=45, hra=6, fb=80, war=1.0, r=22, w=0, l=0, sv=0, hld=0, bs=0, qs=0),
    dict(player_id=201, team_id=2, ip=180.0, outs=540, g=30, gs=30, er=70, k=150, bb=50, ha=160, hra=20, fb=250, war=3.0, r=75, w=0, l=0, sv=0, hld=0, bs=0, qs=0),
]


def seed_earlier_stats(league: Path, year: int = 2031) -> None:
    seed_sql(league, "batting_stats", [dict(r, year=year, split_id=1) for r in BAT_2031])
    seed_sql(league, "pitching_stats", [dict(r, year=year, split_id=1) for r in PIT_2031])
    seed_sql(league, "team_pitching_stats", [dict(team_id=t, year=year, split_id=1, name=f"T{t}", ip=1440.0, era=4.0) for t in (1, 2)])


@pytest.fixture(scope="module")
def client_a(raw):
    from _fixture_league import build_fixture, remove_fixture
    from statsplusplus.data import batted_ball_aggregate as bba
    from statsplusplus.data.db import get_connection
    league = build_fixture(SLUG_A, with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    for rows in raw.values():
        seed_pa(league, rows)
    conn = get_connection(league)
    assert bba.refresh(conn, league) == [2031, 2032, 2033]
    conn.close()
    seed_earlier_stats(league)
    app, prev = app_for(SLUG_A)
    try:
        yield app.test_client()
    finally:
        restore(prev)
        remove_fixture(SLUG_A)


@pytest.fixture
def client_b():
    from _fixture_league import build_fixture, remove_fixture
    build_fixture(SLUG_B, with_ovr=True)
    app, prev = app_for(SLUG_B)
    try:
        yield app.test_client()
    finally:
        restore(prev)
        remove_fixture(SLUG_B)


def advanced(client, season=None):
    url = "/api/league/advanced" + ("" if season is None else f"?season={season}")
    r = client.get(url)
    assert r.status_code == 200, r.data
    return r.get_json()


def point(data, key, pid):
    return next(d for d in data[key] if d["pid"] == pid)


def batted(rows, **where):
    return [r for r in rows if r["result"] in (GO, S, HR) and all(r[k] == v for k, v in where.items())]


def league_cut(client, year):
    from web_league_context import get_db  # noqa: F401  (the app's own connection is used below)
    import sqlite3
    from statsplusplus.config.league_context import get_data_dir
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")
    try:
        return conn.execute("SELECT hard_ev_cut, gate_passed FROM batted_ball_league_season WHERE year = ?", (year,)).fetchone()
    finally:
        conn.close()


# --- a league with no aggregate looks as it did


def test_a_league_without_aggregates_has_no_batted_ball_metrics_and_no_season_choice(client_b):
    data = advanced(client_b)
    assert "bb" not in data and "hitter_bb" not in data and "pitcher_bb" not in data
    assert HARD not in data["direction"]
    html = client_b.get("/league").get_data(as_text=True)
    assert 'id="adv-season-bar"' in html and re.search(r'id="adv-season-bar"[^>]*\shidden', html)
    assert "advs-seasons" not in html


def test_an_unknown_season_is_refused_and_a_bad_one_is_a_400(client_a):
    assert client_a.get("/api/league/advanced?season=1999").status_code == 404
    assert client_a.get("/api/league/advanced?season=abc").status_code == 400


def test_a_league_without_aggregates_refuses_a_season(client_b):
    assert client_b.get("/api/league/advanced?season=2033").status_code == 404


# --- the metrics, recomputed from the raw rows


def test_the_default_season_is_the_newest_in_the_aggregate_and_the_stats_follow_it(client_a):
    data = advanced(client_a)
    assert data["bb"]["seasons"] == [2033, 2032, 2031] and data["bb"]["season"] == 2033
    assert data["stats_season"] == 2033 and point(data, "hitters", 100)["OPS"] is not None
    assert data["bb"]["bip_default"] == 50


def test_a_hitters_metrics_match_his_raw_batted_balls(client_a, raw):
    data = advanced(client_a)
    mine = batted(raw[2033], batter_id=100)
    cut = league_cut(client_a, 2033)[0]
    p = point(data, "hitters", 100)
    n = len(mine)
    assert p["bip"] == n
    assert p["Avg exit velo"] == pytest.approx(sum(r["exit_velo"] for r in mine) / n, abs=0.06)
    assert p[HARD] == pytest.approx(100 * sum(r["exit_velo"] >= cut for r in mine) / n, abs=0.06)
    assert p["Sweet-spot %"] == pytest.approx(100 * sum(8 <= r["launch_angle"] <= 32 for r in mine) / n, abs=0.06)
    assert p["Ground-ball %"] == pytest.approx(100 * sum(r["launch_angle"] < 10 for r in mine) / n, abs=0.06)
    assert p["Fly-ball %"] == pytest.approx(100 * sum(25 <= r["launch_angle"] < 50 for r in mine) / n, abs=0.06)
    assert p["Sprint speed"] == pytest.approx(sum(r["sprint_speed"] for r in mine) / n, abs=0.06)
    assert p["Barrel %"] is not None and p["xwOBA on contact"] is not None
    # the gap is what the balls scored minus what the model expected, over the same balls
    actual = sum({GO: 0.0, S: W["b1"], HR: W["hr"]}[r["result"]] for r in mine) / n
    assert p[GAP] == pytest.approx(actual - p["xwOBA on contact"], abs=0.002)


def test_a_pitchers_allowed_metrics_count_the_balls_he_allowed(client_a, raw):
    data = advanced(client_a)
    mine = batted(raw[2033], pitcher_id=101)
    cut = league_cut(client_a, 2033)[0]
    p = point(data, "pitchers", 101)
    assert p["bip"] == len(mine)
    assert p["Avg exit velo allowed"] == pytest.approx(sum(r["exit_velo"] for r in mine) / len(mine), abs=0.06)
    assert p[HARD_ALLOWED] == pytest.approx(100 * sum(r["exit_velo"] >= cut for r in mine) / len(mine), abs=0.06)
    assert p["Ground-ball % allowed"] == pytest.approx(100 * sum(r["launch_angle"] < 10 for r in mine) / len(mine), abs=0.06)
    assert p["xwOBA on contact allowed"] is not None


def test_pitchers_get_only_the_four_allowed_metrics_and_hitters_the_nine(client_a):
    data = advanced(client_a)
    assert data["pitcher_bb"] == ["Avg exit velo allowed", HARD_ALLOWED, "Ground-ball % allowed", "xwOBA on contact allowed"]
    assert data["hitter_bb"] == ["Avg exit velo", HARD, "Sweet-spot %", "Barrel %", "xwOBA on contact", GAP,
                                 "Ground-ball %", "Fly-ball %", "Sprint speed"]
    assert not any("Sprint" in k or "Barrel" in k for k in data["pitcher_bb"])


# --- directions, ticks, league lines


def test_directions_follow_the_owners_rules(client_a):
    d = advanced(client_a)["direction"]
    for k in ("Avg exit velo", HARD, "Sweet-spot %", "Barrel %", "xwOBA on contact", "Sprint speed"):
        assert d[k] == "high", k
    for k in (GAP, "Ground-ball %", "Fly-ball %"):
        assert d[k] == "neutral", k
    assert d["Avg exit velo allowed"] == d[HARD_ALLOWED] == d["xwOBA on contact allowed"] == "low"
    assert d["Ground-ball % allowed"] == "high"


def test_percentages_and_mph_read_in_one_decimal_and_xwoba_in_three(client_a):
    dec = advanced(client_a)["decimals"]
    for k in ("Avg exit velo", HARD, "Sweet-spot %", "Barrel %", "Ground-ball %", "Fly-ball %", "Sprint speed", "BB%", "K%", "HR/FB%"):
        assert dec[k] == 1, k
    assert dec["xwOBA on contact"] == 3 and dec[GAP] == 3


def test_there_is_no_league_line_for_hard_hit_and_the_others_come_from_the_season(client_a):
    data = advanced(client_a)
    assert HARD not in data["lgavg"] and HARD_ALLOWED not in data["lgavg"]
    import sqlite3
    from statsplusplus.config.league_context import get_data_dir
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")
    lg_ev, lg_gb = conn.execute("SELECT lg_ev, lg_gb FROM batted_ball_league_season WHERE year = 2033").fetchone()
    conn.close()
    assert data["lgavg"]["Avg exit velo"] == pytest.approx(lg_ev, abs=0.001)
    assert data["lgavg"]["Ground-ball %"] == pytest.approx(100 * lg_gb, abs=0.001)
    assert data["lgavg"]["Avg exit velo allowed"] == data["lgavg"]["Avg exit velo"]
    assert data["lgavg"]["OPS"] == 0.75                                   # today's season keeps its existing league line


def test_every_new_metric_has_a_plain_description(client_a):
    data = advanced(client_a)
    for k in data["hitter_bb"] + data["pitcher_bb"]:
        assert len(data["descriptions"][k]) > 20, k
    assert "25%" in data["descriptions"][HARD]                    # says why there is no league line


# --- seasons


def test_a_season_with_no_stat_line_shows_batted_ball_metrics_only_and_no_existing_league_line(client_a, raw):
    data = advanced(client_a, 2032)
    assert data["bb"]["season"] == 2032 and data["stats_season"] is None
    p = point(data, "hitters", 100)
    assert p["pt"] is None and "OPS" not in p and p["bip"] == len(batted(raw[2032], batter_id=100))
    assert "OPS" not in data["lgavg"] and "Avg exit velo" in data["lgavg"]
    assert point(data, "pitchers", 101)["Avg exit velo allowed"] is not None


def test_a_season_whose_contact_model_failed_has_no_expected_wOBA_barrel_or_gap(client_a):
    data = advanced(client_a, 2031)
    assert data["bb"]["gate_passed"] is False
    assert "Barrel %" not in data["hitter_bb"] and "xwOBA on contact" not in data["hitter_bb"]
    assert GAP not in data["hitter_bb"] and "xwOBA on contact allowed" not in data["pitcher_bb"]
    assert "Avg exit velo" in data["hitter_bb"] and HARD in data["hitter_bb"]
    p = point(data, "hitters", 100)
    assert "Barrel %" not in p and p["Avg exit velo"] is not None
    assert "xwOBA on contact" not in data["lgavg"]


def test_the_cut_and_the_metrics_differ_by_season(client_a):
    a, b = advanced(client_a, 2033), advanced(client_a, 2032)
    assert point(a, "hitters", 100)["Avg exit velo"] != point(b, "hitters", 100)["Avg exit velo"]
    assert a["bb"]["season"] == 2033 and b["bb"]["season"] == 2032


# --- the page


def test_the_season_bar_shows_with_two_seasons_and_carries_the_note_and_the_data(client_a):
    html = client_a.get("/league").get_data(as_text=True)
    m = re.search(r'<div class="advs" id="adv-season-bar"([^>]*)>', html)
    assert m and " hidden" in m.group(1) and "/api/league/advanced" in m.group(1)
    assert re.search(r'<p class="advs-note" id="advs-note" hidden>Ratings, Comp and Surplus are as of now\.</p>', html)
    assert "since" not in html[html.index('id="adv-season-bar"'):html.index('advanced_season.js')]
    assert "advs-seasons" not in html
    assert 'aria-label="Earlier season"' in html and 'aria-label="Later season"' in html
    assert 'id="advs-live"' in html and 'role="status"' in html and "/static/advanced_season.js" in html
    sc = client_a.get("/api/league/scatter").get_json()
    assert sc["bb"]["seasons"] == [2033, 2032, 2031] and sc["bb"]["season"] == 2033


def test_the_page_embeds_the_new_metrics_for_the_default_season(client_a):
    html = client_a.get("/league").get_data(as_text=True)
    assert '"hitter_bb"' not in html
    sc = client_a.get("/api/league/scatter").get_json()
    assert sc["bb"]["season"] == 2033 and sc["hitter_bb"][0] == "Avg exit velo"


# --- an earlier season: its own stat lines, stints, qualifiers and no league line for the existing stats


def ops(rows):
    ab, h = sum(r["ab"] for r in rows), sum(r["h"] for r in rows)
    d, t, hr = (sum(r[k] for r in rows) for k in ("d", "t", "hr"))
    pa, bb, hbp = (sum(r[k] for r in rows) for k in ("pa", "bb", "hbp"))
    tb = (h - d - t - hr) + 2 * d + 3 * t + 4 * hr
    return round((h + bb + hbp) / pa + tb / ab, 3)


def test_an_earlier_season_with_stat_lines_sums_stints_and_uses_that_years_qualifiers(client_a):
    data = advanced(client_a, 2031)
    assert data["stats_season"] == 2031 and data["bb"]["season"] == 2031
    mine = [r for r in BAT_2031 if r["player_id"] == 100]
    traded = point(data, "hitters", 100)
    assert traded["pt"] == 450 and traded["OPS"] == ops(mine) and traded["HR"] == 14      # two stints, one line, rates from the sums
    assert traded["AVG"] == round(110 / 405, 3)
    assert point(data, "hitters", 200)["OPS"] == ops([r for r in BAT_2031 if r["player_id"] == 200])
    # team_g = 1440 / 9 = 160: qualifiers come from THAT year's team pitching rows
    assert (data["pa_qual"], data["ip_qual"], data["pa_floor"], data["ip_floor"]) == (496, 160, 80, 32)
    p101 = point(data, "pitchers", 101)
    assert p101["IP"] == 150.0 and p101["ERA"] == round(60 * 9 / 150, 2) and p101["K/9"] == round(9 * 150 / 150, 1)
    assert point(data, "pitchers", 201)["IP"] == 180.0
    assert {d["pid"] for d in data["pitchers"] if d["pt"] is not None} == {101, 201}        # 102 has no 2031 line
    assert "OPS" not in data["lgavg"] and "ERA" not in data["lgavg"]                       # the league file is today's
    assert point(data, "hitters", 100)["Comp"] is not None                                  # Comp is as of now


def test_an_earlier_season_is_not_limited_to_todays_roster(client_a):
    default, earlier = advanced(client_a), advanced(client_a, 2031)
    assert "OPS" not in point(default, "hitters", 103)                 # a minor leaguer today: no line in the default (level 1) view
    assert point(earlier, "hitters", 103)["OPS"] == ops([r for r in BAT_2031 if r["player_id"] == 103])
    assert default["lgavg"]["OPS"] == 0.75                              # today's season keeps its roster filter and league line


# --- the aggregate lags the stat tables: the default season stays on the newest stat year


@pytest.fixture
def client_lag(raw):
    from _fixture_league import build_fixture, remove_fixture
    from statsplusplus.data import batted_ball_aggregate as bba
    from statsplusplus.data.db import get_connection
    slug = "_adv_bb_lag"
    league = build_fixture(slug, with_ovr=True)                      # stat year 2033 ...
    (league / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    seed_pa(league, raw[2032])                                       # ... the aggregate only reaches 2032
    conn = get_connection(league)
    bba.refresh(conn, league)
    conn.close()
    app, prev = app_for(slug)
    try:
        yield app.test_client(), league
    finally:
        restore(prev)
        remove_fixture(slug)


def test_the_default_season_follows_the_newest_stat_year_when_the_aggregate_lags(client_lag):
    client, _league = client_lag
    data = advanced(client)
    assert data["stats_season"] == 2033 and data["bb"]["season"] == 2033
    assert data["bb"]["seasons"] == [2033, 2032] and data["bb"]["has_data"] is False
    assert data["hitter_bb"] == [] and data["pitcher_bb"] == []         # no batted-ball metric is offered for a season with no rows
    assert point(data, "hitters", 100)["OPS"] == ops([dict(ab=360, h=104, d=22, t=2, hr=18, pa=400, bb=35, hbp=0)])
    assert data["lgavg"]["OPS"] == 0.75                                 # the existing metrics are exactly as without aggregates
    assert {d["pid"] for d in data["hitters"]} == {100, 200} and all("bip" not in d for d in data["hitters"])
    earlier = advanced(client, 2032)
    assert earlier["bb"]["has_data"] is True and earlier["bb"]["season"] == 2032 and earlier["stats_season"] is None


def test_a_season_newer_than_the_aggregate_is_accepted_and_one_beyond_it_is_not(client_lag):
    client, _league = client_lag
    assert client.get("/api/league/advanced?season=2033").status_code == 200
    assert client.get("/api/league/advanced?season=2034").status_code == 404


# --- one query per side, the same numbers


def test_the_payload_equals_the_per_player_totals(client_a):
    import sqlite3
    from statsplusplus.config.league_context import get_data_dir
    from statsplusplus.data import batted_ball_aggregate as bba
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")
    try:
        bulk = bba.season_totals_by_player(conn, "batter", [2033], 10)
        for pid, t in bulk.items():
            assert t == bba.season_totals(conn, pid, "batter", [2033])
    finally:
        conn.close()
    data = advanced(client_a)
    for pid in (100, 200):
        assert point(data, "hitters", pid)["bip"] == bulk[pid]["bip"]
        assert point(data, "hitters", pid)["Avg exit velo"] == round(bulk[pid]["sum_ev"] / bulk[pid]["bip"], 1)


# --- who gets a dot


def test_a_player_with_batted_balls_but_no_stat_line_is_added_with_his_position_and_the_unplaceable_are_not(client_a):
    data = advanced(client_a)
    minor = point(data, "hitters", 103)
    assert minor["pos"] == "SS" and minor["pt"] is None and minor["bip"] >= 10 and minor["Avg exit velo"] is not None
    ids = {d["pid"] for d in data["hitters"]}
    assert 101 not in ids                                               # a pitcher (position P) who bats: the position filter would hide him
    assert not any(i >= 1000 for i in ids)                              # ids that are not in the players table
    assert all(d["pos"] in data["hitter_pos"] for d in data["hitters"])
    assert all(d["pos"] in data["pitcher_pos"] for d in data["pitchers"])


# --- the slider's limits and the plain labels


def test_the_slider_limits_come_from_the_payload(client_a):
    bb = advanced(client_a)["bb"]
    assert (bb["bip_floor"], bb["bip_default"], bb["bip_max"], bb["bip_step"]) == (10, 50, 200, 5)
    assert all(d["bip"] >= bb["bip_floor"] for d in advanced(client_a)["hitters"] if "bip" in d)


def test_the_labels_say_what_they_are(client_a):
    data = advanced(client_a)
    assert HARD == "Hard-hit % (league's top quarter)" and HARD_ALLOWED == "Hard-hit % allowed (league's top quarter)"
    assert GAP == "Results gap (wOBA \u2212 xwOBA)"
    assert "ahead of his contact" in data["descriptions"][GAP] and "should have produced" in data["descriptions"][GAP]
    assert "lucky" not in data["descriptions"][GAP].lower()
    assert "should have produced" in data["descriptions"]["xwOBA on contact"]
    assert "should have produced" in data["descriptions"]["xwOBA on contact allowed"]
    assert data["zero_axes"] == [GAP]


# --- the rules every new UI file follows


def test_the_new_ui_files_use_no_inline_script_scoped_styles_and_tokens_only():
    partial = (_ROOT / "web" / "templates" / "_advanced_season.html").read_text()
    for body in re.findall(r"<script(?![^>]*\bsrc=)(?![^>]*application/json)[^>]*>(.*?)</script>", partial, re.S):
        assert not body.strip(), "inline executable script in the partial"
    assert "style=" not in partial
    css = (STATIC / "advanced_season.css").read_text()
    selectors = re.findall(r"([^{}/]+)\{", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
    for sel in selectors:
        for part in sel.split(","):
            assert part.strip().startswith(".advs"), part
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
    js = (STATIC / "advanced_season.js").read_text()
    assert "{{" not in js and "innerHTML" not in js
