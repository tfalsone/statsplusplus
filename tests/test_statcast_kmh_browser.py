"""tests/test_statcast_kmh_browser.py: the Statcast tab of a league whose export is in km/h, in a real browser (#145).

The fixture league has the batted-ball card's balls with every exit velocity multiplied by 1.609344 (stored raw, as such an export
arrives). The card must read in mph, say once that it converted, and keep every dot inside the map. Set ``STATSPP_SHOTS_DIR`` to
also save screenshots (desktop and a 390 px panel). Playwright is not a project dependency: skipped where it is not installed.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_advanced_batted_ball import W, rows_for, seed_earlier_stats, seed_pa  # noqa: E402
from test_batted_ball_card_browser import browser, card, ctx, open_page  # noqa: E402,F401  (fixtures and helpers)

pytestmark = pytest.mark.real_web

SLUG = "_bbc_kmh_browser"
K = 1.609344


@pytest.fixture(scope="module")
def base_url():
    from werkzeug.serving import make_server

    from _fixture_league import build_fixture, remove_fixture
    from statsplusplus.data import batted_ball_aggregate as bba
    from statsplusplus.data import plate_appearance_reader as reader
    from statsplusplus.data.db import get_connection
    league = build_fixture(SLUG, with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    for year, n, seed in ((2033, 4000, 1), (2032, 4000, 2), (2031, 400, 3)):
        seed_pa(league, [{**r, "exit_velo": r["exit_velo"] * K} for r in rows_for(year, n, seed)])
    conn = get_connection(league)
    assert reader.league_ev_unit(conn) == "kmh"
    bba.refresh(conn, league)
    conn.close()
    seed_earlier_stats(league)
    db = sqlite3.connect(league / "league.db")
    db.execute("UPDATE pitching_stats SET w = 0, l = 0, sv = 0, hld = 0, bs = 0, qs = 0")
    db.commit()
    db.close()
    prev = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = SLUG
    from statsplusplus.web.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(5)
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(SLUG)


def test_the_card_reads_in_mph_and_says_once_that_it_converted(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pg.wait_for_selector("#batted-balls svg.sc-map")
    assert c.locator(".bbc-legend").inner_text().count("Exit velocity converted from km/h.") == 1
    api = ctx.request.get(f"{base_url}/api/player/100/batted-balls?season=2031").json()
    assert api["ev_unit"] == "kmh" and api["statcast"]["balls"] and max(b[0] for b in api["statcast"]["balls"]) < 130
    c.locator("summary").focus()
    pg.keyboard.press("Enter")
    value = c.locator(".bbc-dl dd").first.inner_text()
    assert "mph" in value and float(value.split(" mph")[0]) < 130
    assert pg.errors == []


def test_no_dot_is_outside_the_map_and_the_map_rim_reads_120_mph(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pg.locator("#batted-balls [data-bbc=season]").select_option("2031")
    pg.wait_for_function("() => document.querySelector('#batted-balls [data-bbc=season]').value === '2031' && !document.getElementById('batted-balls').hasAttribute('aria-busy')")
    pg.wait_for_selector("#batted-balls svg.sc-map circle.sc-dot")
    outside = pg.evaluate("""() => { const svg = document.querySelector('#batted-balls svg.sc-map');
      const box = svg.getBoundingClientRect(); return [...svg.querySelectorAll('circle.sc-dot')].filter(d => { const r = d.getBoundingClientRect();
      return r.right > box.right + 1 || r.left < box.left - 1 || r.top < box.top - 1 || r.bottom > box.bottom + 1; }).length; }""")
    assert outside == 0 and "120 mph" in c.locator("svg.sc-map").text_content()
    shots = os.environ.get("STATSPP_SHOTS_DIR")
    if shots:
        c.screenshot(path=str(Path(shots) / "statcast-kmh-desktop.png"))
        pg.set_viewport_size({"width": 390, "height": 900})
        pg.wait_for_timeout(300)
        c.screenshot(path=str(Path(shots) / "statcast-kmh-390.png"))
    assert pg.errors == []
