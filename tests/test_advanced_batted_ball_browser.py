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

from test_advanced_batted_ball import HARD, W, rows_for, seed_earlier_stats, seed_pa  # noqa: E402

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
    seed_earlier_stats(league)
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


def active(page):
    return page.evaluate("document.activeElement && (document.activeElement.id || document.activeElement.className)")


def aria_disabled(page, sel):
    return page.get_attribute(sel, "aria-disabled") == "true"


def test_the_stepper_starts_on_the_newest_season_and_cannot_go_later(page):
    assert year(page) == "2033"
    assert aria_disabled(page, "#advs-next") and not aria_disabled(page, "#advs-prev")
    assert page.get_attribute("#advs-next", "disabled") is None                       # aria-disabled, never disabled: focus is kept
    assert page.is_hidden("#advs-note")                                               # the newest season: nothing to explain


def test_the_as_of_now_note_shows_only_for_an_earlier_season(page):
    page.click("#advs-prev")
    settled(page, 2032)
    assert page.is_visible("#advs-note") and "Ratings, Comp and Surplus are as of now." in page.inner_text("#advs-note")
    assert "since" not in page.inner_text("#adv-season-bar")
    page.click("#advs-next")
    settled(page, 2033)
    assert page.is_hidden("#advs-note")


def test_a_batted_ball_metric_switches_the_slider_to_batted_balls_at_50(page):
    assert "PA" in page.inner_text("#adv-thlabel")
    page.select_option("#adv-x", HARD)
    assert page.inner_text("#adv-thlabel").lower() == "min 50 batted balls"
    assert page.get_attribute("#adv-thresh", "min") == "10" and page.get_attribute("#adv-thresh", "max") == "200"
    page.select_option("#adv-x", "OPS")
    assert "pa" in page.inner_text("#adv-thlabel").lower()


def test_stepping_earlier_updates_the_chart_in_place_and_keeps_the_choices(page):
    page.select_option("#adv-x", "Avg exit velo")
    page.evaluate("document.querySelector('.adv-poschip[data-pos=SS]').click()")       # switch SS off: a filter that must survive
    page.click("#advs-prev")
    settled(page, 2032)
    assert page.input_value("#adv-x") == "Avg exit velo"
    assert not page.evaluate("document.querySelector('.adv-poschip[data-pos=SS]').classList.contains('on')")
    assert not aria_disabled(page, "#advs-next")


def test_a_season_with_no_stat_line_lists_only_batted_ball_metrics_and_says_so(page):
    page.click("#advs-prev")
    settled(page, 2032)
    groups = page.eval_on_selector_all("#adv-x optgroup", "g => g.map(x => x.label)")
    assert groups == ["Batted ball"]                                                  # no Stats and no Ratings: they would be an empty chart
    assert page.input_value("#adv-x") in ("Avg exit velo", HARD)
    assert "No stat line for 2032" in page.inner_text("#advs-info")
    assert page.locator("#adv-chart circle.advdot").count() > 0


def test_a_season_whose_model_failed_offers_no_expected_wOBA_metrics(page):
    page.click("#advs-prev")
    settled(page, 2032)
    page.click("#advs-prev")
    settled(page, 2031)
    options = page.eval_on_selector_all("#adv-x optgroup[label='Batted ball'] option", "o => o.map(x => x.value)")
    assert HARD in options and "Barrel %" not in options and "xwOBA on contact" not in options
    assert aria_disabled(page, "#advs-prev")
    assert page.input_value("#adv-x") != ""                                           # 2031 has stat lines: the stat menu is back
    assert page.eval_on_selector_all("#adv-x optgroup", "g => g.map(x => x.label)")[0] == "Stats"


def test_the_season_now_shown_is_spoken(page):
    page.click("#advs-prev")
    settled(page, 2032)
    assert page.inner_text("#advs-live") == "Showing 2032 batted-ball season"
    assert page.get_attribute("#advs-year", "aria-live") is None                      # the bare year is not the announcement


def test_focus_stays_on_the_pressed_button_while_loading_and_after(page):
    held = []
    page.route(ROUTE, lambda route: held.append(route))
    page.focus("#advs-prev")
    page.keyboard.press("Enter")
    page.wait_for_function("document.getElementById('adv-season-bar').hasAttribute('aria-busy')")
    assert active(page) == "advs-prev" and aria_disabled(page, "#advs-prev") and aria_disabled(page, "#advs-next")
    page.keyboard.press("Enter")                                                      # a second press while busy is ignored
    page.wait_for_timeout(100)
    assert len(held) == 1
    held[0].continue_()
    settled(page, 2032)
    page.unroute(ROUTE)
    assert active(page) == "advs-prev"


def test_at_the_end_of_the_list_focus_moves_to_the_other_button(page):
    page.focus("#advs-prev")
    page.keyboard.press("Enter")
    settled(page, 2032)
    page.keyboard.press("Enter")
    settled(page, 2031)
    assert aria_disabled(page, "#advs-prev") and active(page) == "advs-next"


def test_a_failed_request_keeps_the_season_shown_and_hands_focus_to_try_again_and_back(page):
    page.route(ROUTE, lambda route: route.fulfill(status=500, body="{}"))
    page.focus("#advs-prev")
    page.keyboard.press("Enter")
    page.wait_for_selector(".advs-retry")
    assert year(page) == "2033" and "Could not load 2032" in page.inner_text("#advs-status")
    assert active(page) == "advs-retry"
    page.unroute(ROUTE)
    page.keyboard.press("Enter")                                                      # Try again
    settled(page, 2032)
    assert page.is_hidden("#advs-status")
    assert active(page) == "advs-prev"                                                # back on the stepper, not on <body>
    page.errors.clear()                                                               # the failed request logs one console line, not a page error


def test_the_stepper_buttons_work_from_the_keyboard(page):
    page.focus("#advs-prev")
    page.keyboard.press("Enter")
    settled(page, 2032)


# --- narrow widths: type stays readable and nothing spills out of the panel


READABLE = """() => {
  const svg = document.getElementById('adv-chart'), vb = svg.viewBox.baseVal;
  const scale = svg.getBoundingClientRect().width / vb.width;
  const sizes = [...svg.querySelectorAll('text')].map(t => parseFloat(getComputedStyle(t).fontSize) * scale);
  const bar = [...document.querySelectorAll('#adv-season-bar button, #adv-season-bar b, #adv-season-bar p')].map(e => parseFloat(getComputedStyle(e).fontSize));
  return {scale, smallestChart: Math.min(...sizes), smallestBar: Math.min(...bar), texts: sizes.length,
          panelOverflow: document.querySelector('#tab-advanced .panel').scrollWidth - document.querySelector('#tab-advanced .panel').clientWidth,
          wrapOverflowX: getComputedStyle(document.getElementById('adv-wrap')).overflowX, svgWidth: svg.getBoundingClientRect().width,
          wrapWidth: document.getElementById('adv-wrap').clientWidth};
}"""


def test_at_390_px_chart_and_stepper_text_is_at_least_10_px_and_the_panel_does_not_overflow(browser, base_url):
    ctx = browser.new_context(viewport={"width": 390, "height": 1200})
    pg = ctx.new_page()
    pg.goto(f"{base_url}/league#advanced", wait_until="domcontentloaded")
    pg.evaluate("document.getElementById('t-advanced').click()")
    pg.wait_for_selector("#adv-chart", state="visible")
    pg.select_option("#adv-x", HARD)
    r = pg.evaluate(READABLE)
    assert r["texts"] > 5 and r["smallestChart"] >= 10 and r["smallestBar"] >= 10 and r["panelOverflow"] <= 1, r
    ctx.close()


def test_in_a_panel_narrower_than_the_chart_the_chart_scrolls_inside_its_box_at_full_size(browser, base_url):
    """The page is 844 px wide at 390 (every route, existing). Make the panel itself 374 px, as a fixed page would, and check the chart."""
    ctx = browser.new_context(viewport={"width": 390, "height": 1200})
    pg = ctx.new_page()
    pg.goto(f"{base_url}/league#advanced", wait_until="domcontentloaded")
    pg.evaluate("document.getElementById('t-advanced').click()")
    pg.wait_for_selector("#adv-chart", state="visible")
    pg.add_style_tag(content="#tab-advanced .panel { width: 374px; box-sizing: border-box; max-width: 374px; }")
    pg.select_option("#adv-x", HARD)
    pg.wait_for_function("document.getElementById('adv-wrap').clientWidth < 360")
    pg.select_option("#adv-x", "Avg exit velo")                                         # a redraw at the narrow width
    r = pg.evaluate(READABLE)
    assert r["wrapOverflowX"] == "auto" and r["svgWidth"] >= 700 and r["wrapWidth"] < 360, r
    assert r["smallestChart"] >= 10 and r["smallestBar"] >= 10 and r["panelOverflow"] <= 1, r
    ctx.close()
