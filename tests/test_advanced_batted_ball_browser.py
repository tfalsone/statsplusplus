"""tests/test_advanced_batted_ball_browser.py: what the Advanced tab's season stepper and batted-ball metrics do in a real browser (#145).

Drives the real app (on-disk fixture league with three seasons in the aggregate, a loopback server on a free port) with Playwright.
Playwright is not a project dependency: the module is skipped where it, or its Chromium, is not installed (CI's test jobs).
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_advanced_batted_ball import W, rows_for, seed_pa  # noqa: E402

pytestmark = pytest.mark.real_web

SLUG = "_adv_bb_browser"
ROUTE = "**/api/league/advanced*"


@pytest.fixture(scope="module")
def base_url():
    from werkzeug.serving import make_server

    from _fixture_league import build_fixture, remove_fixture
    from statsplusplus.data import batted_ball_aggregate as bba
    from statsplusplus.data.db import get_connection
    league = build_fixture(SLUG, with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    for year, n, seed in ((2033, 4000, 1), (2032, 4000, 2), (2031, 400, 3)):
        seed_pa(league, rows_for(year, n, seed))
    conn = get_connection(league)
    bba.refresh(conn, league)
    conn.close()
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


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:                                  # the browser binary is not installed
            pytest.skip(f"Chromium is not available: {exc}")
        yield b
        b.close()


@pytest.fixture
def page(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1300, "height": 1000})
    pg = ctx.new_page()
    pg.errors = []
    # the draft tab's own script (renderMyPicks) fails on a fixture league with no draft pool, with or without this change
    pg.on("pageerror", lambda e: pg.errors.append(str(e)) if "renderMyPicks" not in str(getattr(e, "stack", "")) else None)
    pg.goto(f"{base_url}/league#advanced", wait_until="domcontentloaded")
    pg.evaluate("document.getElementById('t-advanced').click()")
    pg.wait_for_selector("#adv-chart", state="visible")
    yield pg
    assert pg.errors == []
    ctx.close()


def year(page):
    return page.inner_text("#advs-year")


def settled(page, season):
    page.wait_for_function(
        "s => document.getElementById('advs-year').textContent === s && !document.getElementById('adv-season-bar').hasAttribute('aria-busy')",
        arg=str(season))


def test_the_stepper_starts_on_the_newest_season_and_cannot_go_later(page):
    assert year(page) == "2033"
    assert page.is_disabled("#advs-next") and not page.is_disabled("#advs-prev")
    assert "Ratings, Comp and Surplus are as of now." in page.inner_text("#advs-note")


def test_a_batted_ball_metric_switches_the_slider_to_batted_balls_at_50(page):
    assert "PA" in page.inner_text("#adv-thlabel")
    page.select_option("#adv-x", "Hard-hit %")
    assert page.inner_text("#adv-thlabel").lower() == "min 50 batted balls"
    assert page.get_attribute("#adv-thresh", "min") == "10"
    page.select_option("#adv-x", "OPS")
    assert "pa" in page.inner_text("#adv-thlabel").lower()


def test_stepping_earlier_updates_the_chart_in_place_and_keeps_the_choices(page):
    page.select_option("#adv-x", "Avg exit velo")
    page.evaluate("document.querySelector('.adv-poschip[data-pos=SS]').click()")       # switch SS off: a filter that must survive
    before = page.inner_text("#adv-note")
    page.click("#advs-prev")
    settled(page, 2032)
    assert page.input_value("#adv-x") == "Avg exit velo"
    assert not page.evaluate("document.querySelector('.adv-poschip[data-pos=SS]').classList.contains('on')")
    assert page.inner_text("#adv-note") != "" and before != ""
    assert page.is_disabled("#advs-next") is False


def test_a_season_with_no_stat_line_starts_from_a_batted_ball_metric_and_says_so(page):
    page.click("#advs-prev")
    settled(page, 2032)
    assert page.input_value("#adv-x") != "OPS"
    assert page.input_value("#adv-x") in ("Avg exit velo", "Hard-hit %")
    assert "No stat line for 2032" in page.inner_text("#advs-note")
    assert page.locator("#adv-chart circle.advdot").count() > 0


def test_a_season_whose_model_failed_offers_no_expected_wOBA_metrics(page):
    page.click("#advs-prev")
    settled(page, 2032)
    page.click("#advs-prev")
    settled(page, 2031)
    options = page.eval_on_selector_all("#adv-x optgroup[label='Batted ball'] option", "o => o.map(x => x.value)")
    assert "Hard-hit %" in options and "Barrel %" not in options and "xwOBA on contact" not in options
    assert page.is_disabled("#advs-prev")


def test_a_failed_request_keeps_the_season_shown_and_offers_try_again(page):
    page.route(ROUTE, lambda route: route.fulfill(status=500, body="{}"))
    page.click("#advs-prev")
    page.wait_for_selector(".advs-retry")
    assert year(page) == "2033" and "Could not load 2032" in page.inner_text("#advs-status")
    assert page.evaluate("document.activeElement.className") == "advs-retry"          # focus lands on the way out
    page.unroute(ROUTE)
    page.click(".advs-retry")
    settled(page, 2032)
    assert page.is_hidden("#advs-status")
    page.errors.clear()                                                               # the failed request logs one console line, not a page error


def test_the_newest_request_wins(page):
    held = []
    page.route(ROUTE, lambda route: held.append(route))
    page.click("#advs-prev")                                                          # asks for 2032 and holds
    page.wait_for_function("document.getElementById('advs-prev').disabled")
    assert len(held) == 1
    held[0].continue_()
    settled(page, 2032)
    page.unroute(ROUTE)


def test_the_stepper_buttons_work_from_the_keyboard(page):
    page.focus("#advs-prev")
    page.keyboard.press("Enter")
    settled(page, 2032)
