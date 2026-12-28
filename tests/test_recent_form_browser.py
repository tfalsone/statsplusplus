"""tests/test_recent_form_browser.py: what the Recent form panel does in a real browser (#145 slice 5).

Drives the real app (on-disk fixture league, a loopback server on a free port) with Playwright. Playwright is not a
project dependency: the module is skipped where it, or its Chromium, is not installed (CI's test jobs). Requests to the
panel's route are held and released by the test, so the order of clicks and replies is exact.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_recent_form import HITTER, PITCHER, PROSPECT, W, background, player_rows, seed  # noqa: E402

pytestmark = pytest.mark.real_web

SLUG = "_rf_browser"
RELIEVER = 102
ROUTE = "**/api/player/*/recent-form*"


@pytest.fixture(scope="module")
def base_url():
    from werkzeug.serving import make_server

    from _fixture_league import build_fixture, remove_fixture
    league = build_fixture(SLUG, with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    seed(league, player_rows(220) + player_rows(60, start_id=2000, batter=HITTER, pitcher=RELIEVER)
         + background(6000, 31))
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
def page(browser):
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    yield pg
    ctx.close()


def hold(page):
    """Hold every request to the panel's route; returns the list of (url, route) the test releases itself."""
    held = []
    page.route(ROUTE, lambda route: held.append((route.request.url, route)))
    return held


def pressed(page, attr, value):
    return page.get_attribute(f"#recent-form [{attr}='{value}']", "aria-pressed")


def open_panel(page, base_url, pid=HITTER):
    page.goto(f"{base_url}/player/{pid}", wait_until="domcontentloaded")
    page.wait_for_selector("#recent-form:not([hidden]) .rf-cell")


def test_the_panel_stays_hidden_until_the_first_reply_arrives(page, base_url):
    held = hold(page)
    page.goto(f"{base_url}/player/{HITTER}", wait_until="domcontentloaded")
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "the panel asked for its data"
    assert page.is_hidden("#recent-form") and page.is_hidden("#recent-form [data-rf=info]")
    held[0][1].continue_()
    page.wait_for_selector("#recent-form:not([hidden]) .rf-cell")
    assert page.is_visible("#recent-form [data-rf=info]")


def test_a_first_failure_leaves_the_panel_hidden(page, base_url):
    page.route(ROUTE, lambda route: route.fulfill(status=500, body="boom"))
    page.goto(f"{base_url}/player/{HITTER}", wait_until="domcontentloaded")
    page.wait_for_timeout(800)
    assert page.is_hidden("#recent-form")


def test_two_quick_clicks_keep_both_choices_and_flip_the_chips_at_once(page, base_url):
    open_panel(page, base_url)
    held = hold(page)
    page.click("#recent-form [data-window='200']")
    page.click("#recent-form [data-stat=k_pct]")
    # nothing has been answered yet, and both chips already show the choice
    assert pressed(page, "data-window", 200) == "true" and pressed(page, "data-stat", "k_pct") == "true"
    assert pressed(page, "data-window", 100) == "false" and pressed(page, "data-stat", "woba") == "false"
    assert len(held) == 2
    assert "window=200" in held[0][0] and "stat=woba" in held[0][0]
    assert "window=200" in held[1][0] and "stat=k_pct" in held[1][0]          # the second request keeps the 200
    for _, route in held:
        route.continue_()
    page.wait_for_function("document.querySelector('#recent-form [data-rf=window]').textContent === 'last 200 PA'")
    page.wait_for_function("!document.querySelector('#recent-form').hasAttribute('aria-busy')")
    assert pressed(page, "data-window", 200) == "true" and pressed(page, "data-stat", "k_pct") == "true"
    assert json.loads(page.evaluate("localStorage.getItem('statspp.recentForm')")) == {"window": 200, "stat": "k_pct"}


def test_an_older_reply_arriving_last_does_not_overwrite_the_newer_choice(page, base_url):
    open_panel(page, base_url)
    held = hold(page)
    page.click("#recent-form [data-window='25']")
    page.click("#recent-form [data-window='50']")
    assert len(held) == 2
    held[1][1].continue_()                                                    # the newer reply first
    page.wait_for_function("document.querySelector('#recent-form [data-rf=window]').textContent === 'last 50 PA'")
    held[0][1].continue_()                                                    # then the stale one
    page.wait_for_timeout(600)
    assert page.inner_text("#recent-form [data-rf=window]") == "last 50 PA"
    assert pressed(page, "data-window", 50) == "true" and pressed(page, "data-window", 25) == "false"


def test_a_failed_click_rolls_the_chips_back_and_try_again_asks_for_the_failed_choice(page, base_url):
    open_panel(page, base_url)
    asked = []
    page.route(ROUTE, lambda route: (asked.append(route.request.url), route.fulfill(status=500, body="boom"))[1])
    page.click("#recent-form [data-window='200']")
    page.wait_for_selector("#recent-form .rf-retry")
    assert pressed(page, "data-window", 100) == "true" and pressed(page, "data-window", 200) == "false"   # rolled back
    page.unroute(ROUTE)
    page.click("#recent-form .rf-retry")
    page.wait_for_function("document.querySelector('#recent-form [data-rf=window]').textContent === 'last 200 PA'")
    assert pressed(page, "data-window", 200) == "true"
    assert "window=200" in asked[0]
    assert page.locator("#recent-form .rf-retry").count() == 0 and page.locator("#recent-form .rf-now").count() == 1


def test_a_click_updates_in_place_and_keeps_scroll_focus_and_the_rest_of_the_page(page, base_url):
    open_panel(page, base_url)
    page.evaluate("window.scrollTo(0, 200); document.querySelector('.panel-stack').dataset.marker = 'kept'; window.__nav = 0;"
                  "window.addEventListener('beforeunload', () => window.__nav++)")
    y = page.evaluate("window.scrollY")
    page.click("#recent-form [data-window='50']")
    page.wait_for_function("document.querySelector('#recent-form [data-rf=window]').textContent === 'last 50 PA'")
    assert page.evaluate("window.scrollY") == y
    assert page.evaluate("document.querySelector('.panel-stack').dataset.marker") == "kept"
    assert page.evaluate("window.__nav") == 0
    assert page.evaluate("document.activeElement.getAttribute('data-window')") == "50"


def test_the_choice_is_remembered_and_asked_for_again_on_the_next_visit(page, base_url):
    open_panel(page, base_url)
    page.click("#recent-form [data-stat=bb_pct]")
    page.wait_for_function("!document.querySelector('#recent-form').hasAttribute('aria-busy')")
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#recent-form:not([hidden]) .rf-cell")
    assert any("window=100" in u and "stat=bb_pct" in u for u in asked)
    assert pressed(page, "data-stat", "bb_pct") == "true"


def test_a_first_visit_asks_for_the_last_100_pa_of_results(page, base_url):
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    open_panel(page, base_url)
    assert asked and "window=100" in asked[0] and "stat=woba" in asked[0]
    assert page.inner_text("#recent-form [data-rf=window]") == "last 100 PA"


def test_no_standard_names_show_until_the_question_mark_is_opened(page, base_url):
    open_panel(page, base_url)
    text = page.inner_text("#recent-form")
    assert not re.search(r"wOBA|xwOBA|intentional", text)
    assert page.is_hidden("#rf-note")
    page.click("#recent-form [data-rf=info]")
    assert page.is_visible("#rf-note") and "wOBA" in page.inner_text("#rf-note")
    assert page.get_attribute("#recent-form [data-rf=info]", "aria-expanded") == "true"
    assert "xwOBA" in page.get_attribute("#recent-form [data-stat=xwoba]", "title")


def test_a_short_series_says_how_many_and_when_the_trend_starts(page, base_url):
    open_panel(page, base_url, RELIEVER)
    body = page.inner_text("#recent-form [data-rf=body]")
    assert "60 BF so far. Trend needs 100." in body
    assert page.locator("#recent-form .rf-spark").count() == 0
    assert "dashed" not in body.lower()                                       # no legend line: the window is stated once


def test_the_sentence_judges_him_against_his_own_season_and_colours_only_a_real_move(page, base_url):
    open_panel(page, base_url)
    seen = {}
    for w in (25, 50, 100, 200):
        page.click(f"#recent-form [data-window='{w}']")
        page.wait_for_function(f"document.querySelector('#recent-form [data-rf=window]').textContent === 'last {w} PA'")
        page.wait_for_function("!document.querySelector('#recent-form').hasAttribute('aria-busy')")
        seen[w] = (page.inner_text("#recent-form .rf-verdict"), page.get_attribute("#recent-form .rf-verdict", "class"))
    assert seen[25] == ("Too few to call hot or cold", "rf-verdict")             # never coloured under 50
    for w in (50, 100, 200):
        text, cls = seen[w]
        assert "compared with his season" in text and "league" not in text
        want = {"Running hot": "rf-good", "Running cold": "rf-bad", "Steady": ""}[" ".join(text.split()[:2]) if text.startswith("Running") else "Steady"]
        assert cls.split() == (["rf-verdict"] + ([want] if want else []))


def test_the_controls_are_big_enough_labelled_and_the_red_is_readable(page, base_url):
    open_panel(page, base_url)
    info = page.locator("#recent-form [data-rf=info]").bounding_box()
    assert info["width"] >= 24 and info["height"] >= 24
    assert page.get_attribute("#recent-form [data-window='25']", "aria-label") == "Last 25 PA"
    assert page.get_attribute("#recent-form [data-window='200']", "aria-label") == "Last 200 PA"
    colours = page.evaluate("""() => {
        const v = document.querySelector('#recent-form .rf-verdict'); v.className = 'rf-verdict rf-bad';
        const panel = getComputedStyle(document.querySelector('#recent-form')).backgroundColor;
        return [getComputedStyle(v).color, panel];
    }""")

    def lum(rgb):
        c = [int(x) / 255 for x in re.findall(r"\d+", rgb)[:3]]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    hi, lo = sorted([lum(colours[0]), lum(colours[1])], reverse=True)
    assert (hi + 0.05) / (lo + 0.05) >= 4.5, colours


def test_a_player_with_no_plate_appearances_has_no_panel_at_all(page, base_url):
    page.goto(f"{base_url}/player/{PROSPECT}", wait_until="domcontentloaded")
    page.wait_for_timeout(500)
    assert page.locator("#recent-form").count() == 0 and not page.errors


def test_a_pitcher_reads_batters_faced(page, base_url):
    open_panel(page, base_url, PITCHER)
    assert page.inner_text("#recent-form [data-rf=window]") == "last 100 BF"
    assert page.get_attribute("#recent-form [data-window='50']", "aria-label") == "Last 50 BF"
    assert not page.errors
