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
        batter = HITTERS[i % 2] if i % 3 else 1000 + i % 30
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
    assert "Hard-hit %" not in data["direction"]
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
    assert p["Hard-hit %"] == pytest.approx(100 * sum(r["exit_velo"] >= cut for r in mine) / n, abs=0.06)
    assert p["Sweet-spot %"] == pytest.approx(100 * sum(8 <= r["launch_angle"] <= 32 for r in mine) / n, abs=0.06)
    assert p["Ground-ball %"] == pytest.approx(100 * sum(r["launch_angle"] < 10 for r in mine) / n, abs=0.06)
    assert p["Fly-ball %"] == pytest.approx(100 * sum(25 <= r["launch_angle"] < 50 for r in mine) / n, abs=0.06)
    assert p["Sprint speed"] == pytest.approx(sum(r["sprint_speed"] for r in mine) / n, abs=0.06)
    assert p["Barrel %"] is not None and p["xwOBA on contact"] is not None
    # the gap is what the balls scored minus what the model expected, over the same balls
    actual = sum({GO: 0.0, S: W["b1"], HR: W["hr"]}[r["result"]] for r in mine) / n
    assert p["wOBA \u2212 xwOBA gap"] == pytest.approx(actual - p["xwOBA on contact"], abs=0.002)


def test_a_pitchers_allowed_metrics_count_the_balls_he_allowed(client_a, raw):
    data = advanced(client_a)
    mine = batted(raw[2033], pitcher_id=101)
    cut = league_cut(client_a, 2033)[0]
    p = point(data, "pitchers", 101)
    assert p["bip"] == len(mine)
    assert p["Avg exit velo allowed"] == pytest.approx(sum(r["exit_velo"] for r in mine) / len(mine), abs=0.06)
    assert p["Hard-hit % allowed"] == pytest.approx(100 * sum(r["exit_velo"] >= cut for r in mine) / len(mine), abs=0.06)
    assert p["Ground-ball % allowed"] == pytest.approx(100 * sum(r["launch_angle"] < 10 for r in mine) / len(mine), abs=0.06)
    assert p["xwOBA on contact allowed"] is not None


def test_pitchers_get_only_the_four_allowed_metrics_and_hitters_the_nine(client_a):
    data = advanced(client_a)
    assert data["pitcher_bb"] == ["Avg exit velo allowed", "Hard-hit % allowed", "Ground-ball % allowed", "xwOBA on contact allowed"]
    assert data["hitter_bb"] == ["Avg exit velo", "Hard-hit %", "Sweet-spot %", "Barrel %", "xwOBA on contact", "wOBA \u2212 xwOBA gap",
                                 "Ground-ball %", "Fly-ball %", "Sprint speed"]
    assert not any("Sprint" in k or "Barrel" in k for k in data["pitcher_bb"])


# --- directions, ticks, league lines


def test_directions_follow_the_owners_rules(client_a):
    d = advanced(client_a)["direction"]
    for k in ("Avg exit velo", "Hard-hit %", "Sweet-spot %", "Barrel %", "xwOBA on contact", "Sprint speed"):
        assert d[k] == "high", k
    for k in ("wOBA \u2212 xwOBA gap", "Ground-ball %", "Fly-ball %"):
        assert d[k] == "neutral", k
    assert d["Avg exit velo allowed"] == d["Hard-hit % allowed"] == d["xwOBA on contact allowed"] == "low"
    assert d["Ground-ball % allowed"] == "high"


def test_percentages_and_mph_read_in_one_decimal_and_xwoba_in_three(client_a):
    dec = advanced(client_a)["decimals"]
    for k in ("Avg exit velo", "Hard-hit %", "Sweet-spot %", "Barrel %", "Ground-ball %", "Fly-ball %", "Sprint speed", "BB%", "K%", "HR/FB%"):
        assert dec[k] == 1, k
    assert dec["xwOBA on contact"] == 3 and dec["wOBA \u2212 xwOBA gap"] == 3


def test_there_is_no_league_line_for_hard_hit_and_the_others_come_from_the_season(client_a):
    data = advanced(client_a)
    assert "Hard-hit %" not in data["lgavg"] and "Hard-hit % allowed" not in data["lgavg"]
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
    assert "25%" in data["descriptions"]["Hard-hit %"]                    # says why there is no league line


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
    assert "wOBA \u2212 xwOBA gap" not in data["hitter_bb"] and "xwOBA on contact allowed" not in data["pitcher_bb"]
    assert "Avg exit velo" in data["hitter_bb"] and "Hard-hit %" in data["hitter_bb"]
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
    assert m and " hidden" not in m.group(1) and "/api/league/advanced" in m.group(1)
    assert "Batted-ball data since 2031." in html and "Ratings, Comp and Surplus are as of now." in html
    island = re.search(r'<script type="application/json" id="advs-seasons">(.*?)</script>', html, re.S)
    assert json.loads(island.group(1)) == {"seasons": [2033, 2032, 2031], "season": 2033}
    assert 'aria-label="Earlier season"' in html and 'aria-label="Later season"' in html


def test_the_page_embeds_the_new_metrics_for_the_default_season(client_a):
    html = client_a.get("/league").get_data(as_text=True)
    m = re.search(r"const SC = (\{.*?\});\n", html, re.S)
    sc = json.loads(m.group(1))
    assert sc["bb"]["season"] == 2033 and sc["hitter_bb"][0] == "Avg exit velo"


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
