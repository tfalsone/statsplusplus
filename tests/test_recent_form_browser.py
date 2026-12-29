"""tests/test_recent_form_browser.py: what the Recent form panel does in a real browser (#145 slice 5, v2 title and menus).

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
SHORTY = 200                       # 12 plate appearances: fewer than the smallest window
ONE_SHORT, JUST_ENOUGH = 301, 302  # pitchers with 54 and 55 batters faced: the 25 window opens at 25 + 30
SAVED = "statspp.recentForm"
ROUTE = "**/api/player/*/recent-form*"
PHRASES = ("Well above the league", "Above the league", "About the league average", "Below the league", "Well below the league")


@pytest.fixture(scope="module")
def base_url():
    from werkzeug.serving import make_server

    from _fixture_league import build_fixture, remove_fixture
    league = build_fixture(SLUG, with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    from statsplusplus.data.db import get_connection
    conn = get_connection(league)
    for pid in (ONE_SHORT, JUST_ENOUGH):
        conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (?,?,?,?,?,?,?)",
                     (pid, f"P{pid}", 27, 1, "1", 1, 11))
    # the league's pitching lines (1,350 innings, ERA 6.00): the base of FIP's constant
    conn.execute("INSERT INTO pitching_stats (player_id, year, team_id, split_id, outs, er, hra, bb, hp, k) "
                 "VALUES (900, 2034, 1, 1, 4050, 900, 150, 450, 75, 1350)")
    conn.commit()
    conn.close()
    seed(league, player_rows(220) + player_rows(60, start_id=2000, batter=HITTER, pitcher=RELIEVER)
         + player_rows(12, start_id=3000, batter=SHORTY, pitcher=RELIEVER)
         + player_rows(54, start_id=4000, batter=HITTER, pitcher=ONE_SHORT)
         + player_rows(55, start_id=5000, batter=HITTER, pitcher=JUST_ENOUGH)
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


# A reader who has chosen 100 and wOBA before: most tests start there. The script runs on every load but only fills an empty slot.
REMEMBER_100 = "if (!localStorage.getItem('statspp.recentForm')) localStorage.setItem('statspp.recentForm', JSON.stringify({window: 100, stat: 'woba'}))"


@pytest.fixture
def page(browser):
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    ctx.add_init_script(REMEMBER_100)
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    yield pg
    ctx.close()


@pytest.fixture
def fresh_page(browser):
    """A first visit: nothing remembered, so the panel asks for the player's own default window."""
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


def title(page):
    return " ".join(page.inner_text("#rf-title").split())


def wait_title(page, text):
    page.wait_for_function("t => document.querySelector('#rf-title').innerText.split(/\\s+/).join(' ') === t", arg=text)


def settled(page):
    page.wait_for_function("!document.querySelector('#recent-form').hasAttribute('aria-busy')")


def focused(page):
    return page.evaluate("document.activeElement.getAttribute('data-rf') || document.activeElement.className")


def pick_window(page, w):
    page.click("#recent-form [data-rf=win-btn]")
    page.click(f"#recent-form [data-rf=menu] [data-window='{w}']")


def pick_stat(page, key):
    page.click("#recent-form [data-rf=stat-btn]")
    page.click(f"#recent-form [data-rf=menu] [data-stat='{key}']")


def open_panel(page, base_url, pid=HITTER):
    page.goto(f"{base_url}/player/{pid}", wait_until="domcontentloaded")
    page.wait_for_selector("#recent-form:not([hidden]) .rf-sum")


def hover_chart(page, fraction=0.5):
    box = page.locator("#recent-form [data-rf=chart]").bounding_box()
    page.mouse.move(box["x"] + box["width"] * fraction, box["y"] + box["height"] / 2)
    return box


def tip_text(page):
    return " | ".join(page.inner_text("#recent-form .rf-tip").split("\n"))


# --- the panel's life: hidden until it has something, errors, races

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
    page.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
    assert page.is_visible("#recent-form [data-rf=info]")


def test_a_first_failure_shows_the_error_with_try_again_and_the_retry_works(page, base_url):
    page.route(ROUTE, lambda route: route.fulfill(status=500, body="boom"))
    page.goto(f"{base_url}/player/{HITTER}", wait_until="domcontentloaded")
    page.wait_for_selector("#recent-form:not([hidden]) .rf-retry")
    assert "could not be loaded" in page.inner_text("#recent-form [data-rf=body]")
    assert page.is_hidden("#recent-form [data-rf=info]") and page.locator("#recent-form [data-rf=win-btn]").count() == 0
    page.unroute(ROUTE)
    with page.expect_request(re.compile(r"recent-form\?window=100&stat=woba")):
        page.click("#recent-form .rf-retry")
    page.wait_for_selector("#recent-form [data-rf=chart]")
    assert page.is_visible("#recent-form [data-rf=info]") and page.locator("#recent-form .rf-retry").count() == 0
    assert focused(page) == "win-btn"                                         # focus lands on the title's first control


def test_a_failed_retry_does_not_leave_a_focus_move_for_a_later_success(page, base_url):
    """#166: the Try again focus belongs to that request only; a later request that succeeds leaves focus alone."""
    open_panel(page, base_url)
    page.route(ROUTE, lambda route: route.fulfill(status=500, body="boom"))
    pick_window(page, 200)
    page.wait_for_selector("#recent-form .rf-retry")
    page.click("#recent-form .rf-retry")                                      # fails again
    page.wait_for_selector("#recent-form .rf-retry")
    page.unroute(ROUTE)
    page.focus("#recent-form [data-rf=info]")
    pick_stat(page, "k_pct")                                                  # a plain pick that succeeds
    wait_title(page, "100 PAs Rolling K%")
    settled(page)
    assert focused(page) == "stat-btn"                                        # not pulled to the window control


def test_nothing_to_show_keeps_the_panel_hidden_and_quiet(page, base_url):
    page.route(ROUTE, lambda route: route.fulfill(status=200, content_type="application/json", body='{"available": false}'))
    page.goto(f"{base_url}/player/{HITTER}", wait_until="domcontentloaded")
    page.wait_for_timeout(600)
    assert page.is_hidden("#recent-form") and page.locator("#recent-form .rf-retry").count() == 0 and not page.errors


def test_two_quick_picks_keep_both_choices_and_move_the_title_at_once(page, base_url):
    open_panel(page, base_url)
    held = hold(page)
    pick_window(page, 200)
    pick_stat(page, "k_pct")
    assert title(page) == "200 PAs Rolling K%"                                # nothing answered yet, the title already shows both
    assert len(held) == 2
    assert "window=200" in held[0][0] and "stat=woba" in held[0][0]
    assert "window=200" in held[1][0] and "stat=k_pct" in held[1][0]          # the second request keeps the 200
    for _, route in held:
        route.continue_()
    settled(page)
    assert title(page) == "200 PAs Rolling K%"
    assert json.loads(page.evaluate("localStorage.getItem('statspp.recentForm')")) == {"window": 200, "stat": "k_pct"}


def test_an_older_reply_arriving_last_does_not_overwrite_the_newer_choice(page, base_url):
    open_panel(page, base_url)
    held = hold(page)
    pick_window(page, 25)
    pick_window(page, 50)
    assert len(held) == 2
    held[1][1].continue_()                                                    # the newer reply first
    settled(page)
    held[0][1].continue_()                                                    # then the stale one
    page.wait_for_timeout(600)
    assert title(page) == "50 PAs Rolling wOBA"
    assert page.inner_text("#recent-form [data-rf=win-btn]") == "50"


def test_a_failed_pick_rolls_the_title_back_and_try_again_asks_for_the_failed_choice(page, base_url):
    open_panel(page, base_url)
    asked = []
    page.route(ROUTE, lambda route: (asked.append(route.request.url), route.fulfill(status=500, body="boom"))[1])
    pick_window(page, 200)
    page.wait_for_selector("#recent-form .rf-retry")
    assert title(page) == "100 PAs Rolling wOBA"                              # rolled back
    page.unroute(ROUTE)
    page.click("#recent-form .rf-retry")
    wait_title(page, "200 PAs Rolling wOBA")
    settled(page)                                                             # the title moves at once; the reply comes after
    assert "window=200" in asked[0]
    assert page.locator("#recent-form .rf-retry").count() == 0 and page.locator("#recent-form [data-rf=chart]").count() == 1
    assert focused(page) == "win-btn"


def test_two_quick_picks_where_the_second_fails_return_to_the_last_confirmed_choice_and_retry_the_pair(page, base_url):
    open_panel(page, base_url)                                                # confirmed: 100 and wOBA
    held = hold(page)
    pick_window(page, 200)
    pick_stat(page, "k_pct")
    assert len(held) == 2
    held[0][1].continue_()                                                    # the first reply comes back, and is stale
    page.wait_for_timeout(300)
    assert title(page) == "200 PAs Rolling K%"
    held[1][1].fulfill(status=500, body="boom")                               # the newest request fails
    page.wait_for_selector("#recent-form .rf-retry")
    assert title(page) == "100 PAs Rolling wOBA"
    page.unroute(ROUTE)
    with page.expect_request(re.compile(r"recent-form\?window=200&stat=k_pct")):
        page.click("#recent-form .rf-retry")
    settled(page)
    wait_title(page, "200 PAs Rolling K%")
    assert page.locator("#recent-form .rf-retry").count() == 0


def test_the_menus_still_open_while_the_body_shows_an_error(page, base_url):
    open_panel(page, base_url)
    page.route(ROUTE, lambda route: route.fulfill(status=500, body="boom"))
    pick_window(page, 50)
    page.wait_for_selector("#recent-form .rf-retry")
    page.click("#recent-form [data-rf=stat-btn]")
    assert page.is_visible("#recent-form [data-rf=menu]")


def test_the_error_is_announced_once_by_the_live_region_and_not_also_as_an_alert(page, base_url):
    open_panel(page, base_url)
    page.route(ROUTE, lambda route: route.fulfill(status=500, body="boom"))
    pick_window(page, 50)
    page.wait_for_selector("#recent-form .rf-retry")
    assert page.locator("#recent-form [role=alert]").count() == 0
    assert page.get_attribute("#recent-form [data-rf=body]", "aria-live") == "polite"


def test_a_pick_updates_in_place_and_keeps_scroll_focus_and_the_rest_of_the_page(page, base_url):
    open_panel(page, base_url)
    page.evaluate("window.scrollTo(0, 200); document.querySelector('.panel-stack').dataset.marker = 'kept'; window.__nav = 0;"
                  "window.addEventListener('beforeunload', () => window.__nav++)")
    y = page.evaluate("window.scrollY")
    pick_window(page, 50)
    wait_title(page, "50 PAs Rolling wOBA")
    assert page.evaluate("window.scrollY") == y
    assert page.evaluate("document.querySelector('.panel-stack').dataset.marker") == "kept"
    assert page.evaluate("window.__nav") == 0
    assert focused(page) == "win-btn"


def test_the_choice_is_remembered_and_asked_for_again_on_the_next_visit(page, base_url):
    open_panel(page, base_url)
    pick_stat(page, "bb_pct")
    settled(page)
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
    assert any("window=100" in u and "stat=bb_pct" in u for u in asked)
    assert title(page) == "100 PAs Rolling BB%"


def test_a_first_visit_asks_for_the_last_100_pa_of_woba(page, base_url):
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    open_panel(page, base_url)
    assert asked and "window=100" in asked[0] and "stat=woba" in asked[0]
    assert title(page) == "100 PAs Rolling wOBA"


# --- the title and its menus

def test_the_standard_names_are_the_names_everywhere_and_the_old_plain_names_are_gone(page, base_url):
    open_panel(page, base_url)
    page.click("#recent-form [data-rf=stat-btn]")
    text = page.inner_text("#recent-form")
    assert "wOBA" in text and "xwOBA" in text
    assert "Contact quality" not in text and "Rolling Results" not in text
    assert page.get_attribute("#recent-form [data-stat=xwoba]", "title").startswith("The same, but each ball in play")


def test_the_y_axis_is_named_by_the_stat(page, base_url):
    open_panel(page, base_url)
    assert page.locator("#recent-form [data-rf=chart] svg text.rf-axtitle").text_content() == "wOBA"
    pick_stat(page, "k_pct")
    wait_title(page, "100 PAs Rolling K%")
    settled(page)
    assert page.locator("#recent-form [data-rf=chart] svg text.rf-axtitle").text_content() == "K%"
    assert page.locator("#recent-form [data-rf=chart] svg text.rf-axtitle").count() == 1


def test_the_question_mark_opens_the_stats_tooltip_and_the_rule_of_thumb_note(page, base_url):
    open_panel(page, base_url)
    assert page.is_hidden("#rf-note") and "rule of thumb" not in page.inner_text("#recent-form")
    page.click("#recent-form [data-rf=info]")
    note = page.inner_text("#rf-note")
    assert page.get_attribute("#recent-form [data-rf=info]", "aria-expanded") == "true"
    assert "How much each trip to the plate was worth" in note and "only a rule of thumb" in note and "statistical" not in note


def test_the_stat_menu_has_a_card_per_stat_with_a_value_a_trend_and_a_plain_line_under_the_name(page, base_url):
    open_panel(page, base_url)
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    page.click("#recent-form [data-rf=stat-btn]")
    menu = "#recent-form [data-rf=menu]"
    assert page.get_attribute(menu, "role") == "menu"
    heads = page.locator(f"{menu} .rf-grp").all_inner_texts()
    assert [h.upper() for h in heads] == ["RESULTS", "EXPECTED", "DISCIPLINE"]
    assert page.locator(f"{menu} [role=group]").count() == 3
    for key in ("woba", "xwoba", "k_pct", "bb_pct", "ops"):
        card = f"{menu} [data-stat='{key}']"
        assert page.get_attribute(card, "role") == "menuitemradio"
        assert page.locator(f"{card} .rf-c-desc").inner_text().strip().endswith(("is better.",))
        assert re.match(r"^(\d?\.\d{3}|\d+\.\d%)$", page.locator(f"{card} .rf-c-val").inner_text())
        assert page.locator(f"{card} svg path").count() == 1                  # its own small trend
    assert page.get_attribute(f"{menu} [data-stat=woba]", "aria-checked") == "true"
    assert page.locator(f"{menu} [aria-checked=true]").count() == 1
    assert asked == []                                                        # the cards came with the panel's data: no request


def test_the_window_menu_is_a_strip_of_the_four_windows(page, base_url):
    open_panel(page, base_url)
    page.click("#recent-form [data-rf=win-btn]")
    menu = "#recent-form [data-rf=menu]"
    assert page.locator(f"{menu} [data-window]").all_inner_texts() == ["25", "50", "100", "200"]
    assert page.get_attribute(f"{menu} [data-window='100']", "aria-checked") == "true"
    assert page.get_attribute(f"{menu} [data-window='25']", "aria-label") == "25 plate appearances"
    assert page.get_attribute("#recent-form [data-rf=win-btn]", "aria-expanded") == "true"


def test_the_menus_work_from_the_keyboard_and_return_focus(page, base_url):
    open_panel(page, base_url)
    page.focus("#recent-form [data-rf=win-btn]")
    page.keyboard.press("Enter")
    assert page.is_visible("#recent-form [data-rf=menu]") and page.evaluate("document.activeElement.dataset.window") == "100"
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.dataset.window") == "200"
    page.keyboard.press("Home")
    assert page.evaluate("document.activeElement.dataset.window") == "25"
    page.keyboard.press("Escape")
    assert page.locator("#recent-form [data-rf=menu]").count() == 0 and focused(page) == "win-btn"
    assert page.get_attribute("#recent-form [data-rf=win-btn]", "aria-expanded") == "false"
    page.keyboard.press("ArrowDown")                                          # the arrow opens it too
    page.keyboard.press("End")
    page.keyboard.press("Enter")                                              # picks 200
    wait_title(page, "200 PAs Rolling wOBA")
    assert page.locator("#recent-form [data-rf=menu]").count() == 0 and focused(page) == "win-btn"
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")                                              # on the stat control now
    assert page.evaluate("document.activeElement.dataset.stat") == "woba"
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Space")
    wait_title(page, "200 PAs Rolling OPS")                                   # the menu runs in group order: wOBA, OPS, xwOBA, ..
    assert focused(page) == "stat-btn"


def test_tab_from_a_menu_closes_it_and_moves_on_to_the_next_control(page, base_url):
    open_panel(page, base_url)
    page.focus("#recent-form [data-rf=win-btn]")
    page.keyboard.press("Enter")
    assert page.locator("#recent-form [data-rf=menu]").count() == 1
    page.keyboard.press("Tab")
    assert page.locator("#recent-form [data-rf=menu]").count() == 0 and focused(page) == "stat-btn"     # the next control
    page.keyboard.press("Enter")
    page.keyboard.press("Tab")
    assert page.locator("#recent-form [data-rf=menu]").count() == 0 and focused(page) == "info"          # and on to the next
    page.focus("#recent-form [data-rf=stat-btn]")
    page.keyboard.press("Enter")
    page.keyboard.press("Shift+Tab")
    assert page.locator("#recent-form [data-rf=menu]").count() == 0 and focused(page) == "win-btn"       # backwards, too


def test_tab_and_a_click_elsewhere_close_a_menu(page, base_url):
    open_panel(page, base_url)
    page.click("#recent-form [data-rf=stat-btn]")
    page.keyboard.press("Tab")
    assert page.locator("#recent-form [data-rf=menu]").count() == 0
    page.click("#recent-form [data-rf=win-btn]")
    assert page.is_visible("#recent-form [data-rf=menu]")
    page.mouse.click(5, 5)
    assert page.locator("#recent-form [data-rf=menu]").count() == 0
    page.click("#recent-form [data-rf=win-btn]")
    page.click("#recent-form [data-rf=stat-btn]")                             # the other control swaps the menu
    assert page.locator("#recent-form [data-rf=menu]").count() == 1 and page.is_visible("#recent-form [data-stat=ops]")


def test_fewer_plate_appearances_than_the_smallest_window_says_how_many_and_draws_no_trend(page, base_url):
    open_panel(page, base_url, SHORTY)
    body = page.inner_text("#recent-form [data-rf=body]")
    assert "12 PA so far. Trend needs 25." in body
    assert page.locator("#recent-form [data-rf=chart]").count() == 0
    assert title(page) == "25 PAs Rolling wOBA"                               # the smallest window: nothing smaller to fall back to


def test_the_summary_line_judges_him_against_the_league_and_colours_only_a_real_difference(page, base_url):
    open_panel(page, base_url)
    seen = {}
    for w in (25, 50, 100, 200):
        pick_window(page, w)
        wait_title(page, f"{w} PAs Rolling wOBA")
        settled(page)
        seen[w] = (page.inner_text("#recent-form .rf-verdict"), page.get_attribute("#recent-form .rf-verdict", "class"),
                   page.get_attribute("#recent-form .rf-verdict", "title"))
    assert seen[25][0] == "Too few to compare with the league" and seen[25][1].split() == ["rf-verdict"]      # never coloured under 50
    for w in (50, 100, 200):
        text, cls, tip = seen[w]
        assert text in PHRASES
        assert "league average, not with his own season" in tip and "only a rule of thumb" in tip
        want = {"Well above the league": "rf-hot", "Above the league": "rf-hot", "About the league average": "",
                "Below the league": "rf-cold", "Well below the league": "rf-cold"}[text]
        assert cls.split() == (["rf-verdict"] + ([want] if want else []))


def test_the_summary_line_carries_the_numbers_and_the_chart_has_a_text_alternative(page, base_url):
    open_panel(page, base_url)
    line = " ".join(page.inner_text("#recent-form .rf-sum").split())
    assert re.match(r"^\.\d{3} now · \.\d{3} season · (Well above the league|Above the league|About the league average|Below the league|Well below the league)$", line), line
    chart = page.locator("#recent-form [data-rf=chart]")
    label = chart.get_attribute("aria-label")
    assert chart.get_attribute("role") == "img" and chart.get_attribute("tabindex") is None
    assert re.search(r"wOBA over the last 100 plate appearances, from \.\d{3} to \.\d{3}\. Now \.\d{3}, season \.\d{3}, league average \.\d{3}\.", label), label
    assert page.get_attribute("#recent-form [data-rf=chart] svg", "aria-hidden") == "true"


# --- the chart answers the pointer only

def test_hovering_the_chart_shows_a_guide_a_dot_and_a_tooltip_with_the_date_and_the_plate_appearances(page, base_url):
    open_panel(page, base_url)
    assert page.is_hidden("#recent-form .rf-tip")
    hover_chart(page, 0.5)
    assert page.is_visible("#recent-form .rf-tip")
    assert re.match(r"^wOBA: \.\d{3} \| Last PA: [A-Z][a-z]{2} \d{1,2}(st|nd|rd|th) \| PA \d+–\d+$", tip_text(page)), tip_text(page)
    assert page.locator("#recent-form .rf-guide").get_attribute("visibility") == "visible"
    assert page.locator("#recent-form .rf-hdot").get_attribute("visibility") == "visible"
    first = tip_text(page)
    hover_chart(page, 0.2)
    assert tip_text(page) != first                                            # it follows the pointer
    page.mouse.move(2, 2)
    assert page.is_hidden("#recent-form .rf-tip") and page.locator("#recent-form .rf-guide").get_attribute("visibility") == "hidden"


def test_the_tooltip_range_is_the_window_ending_on_the_nearest_point(page, base_url):
    open_panel(page, base_url)
    pick_window(page, 25)
    wait_title(page, "25 PAs Rolling wOBA")
    settled(page)
    hover_chart(page, 0.9)
    lo, hi = map(int, re.search(r"PA (\d+)–(\d+)", tip_text(page)).groups())
    assert hi - lo + 1 == 25


def test_a_click_on_the_chart_pins_nothing(page, base_url):
    open_panel(page, base_url)
    box = hover_chart(page, 0.5)
    page.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] / 2)
    page.mouse.move(2, 2)
    assert page.is_hidden("#recent-form .rf-tip")
    assert page.locator("#recent-form .rf-guide").get_attribute("visibility") == "hidden"


def test_the_chart_takes_no_focus_and_no_keys(page, base_url):
    open_panel(page, base_url)
    chart = page.locator("#recent-form [data-rf=chart]")
    assert chart.get_attribute("tabindex") is None and chart.get_attribute("aria-valuenow") is None
    page.focus("#recent-form [data-rf=stat-btn]")
    page.keyboard.press("Tab")                                                # to the info button: the chart is skipped
    assert focused(page) == "info"
    hover_chart(page, 0.5)
    before = tip_text(page)
    for key in ("ArrowRight", "ArrowLeft", "Home", "End"):
        page.keyboard.press(key)
        assert tip_text(page) == before                                       # no key moves the point
    page.keyboard.press("Escape")
    assert page.is_visible("#recent-form .rf-tip")                            # and Esc has nothing to hide


def test_there_is_no_hint_line_and_no_month_labels_on_the_chart(page, base_url):
    open_panel(page, base_url)
    text = page.inner_text("#recent-form")
    assert "Hover, tap" not in text and "Esc hides" not in text and "←" not in text
    labels = page.eval_on_selector_all("#recent-form [data-rf=chart] svg text", "els => els.map(e => e.textContent)")
    assert labels and not [t for t in labels if re.match(r"^[A-Z][a-z]{2}( \d+)?$", t) and t != "Lg avg"], labels


def test_a_touch_neither_shows_nor_pins_a_tooltip(browser, base_url):
    ctx = browser.new_context(viewport={"width": 390, "height": 900}, has_touch=True)
    ctx.add_init_script(REMEMBER_100)
    pg = ctx.new_page()
    pg.goto(f"{base_url}/player/{HITTER}", wait_until="domcontentloaded")
    pg.wait_for_selector("#recent-form:not([hidden]) [data-rf=chart]")
    box = pg.locator("#recent-form [data-rf=chart]").bounding_box()
    pg.touchscreen.tap(box["x"] + box["width"] * 0.5, box["y"] + box["height"] / 2)
    pg.wait_for_timeout(150)
    assert pg.is_hidden("#recent-form .rf-tip")
    fit = pg.evaluate("(() => [document.querySelector('#recent-form [data-rf=chart] svg').getBoundingClientRect().width, "
                      "document.querySelector('#recent-form').getBoundingClientRect().width])()")
    assert fit[0] <= fit[1], fit                                              # the chart fits its panel
    ctx.close()


# --- contrast, size, units

def _rgb(css):
    """0..1 channels of a computed colour in either rgb(...) or color(srgb ...) form."""
    nums = [float(x) for x in re.findall(r"-?\d*\.\d+|-?\d+", css)]
    if css.startswith("color("):
        return nums[:3]
    return [v / 255 for v in nums[:3]]


def _contrast(a, b):
    def lum(rgb):
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    hi, lo = sorted([lum(_rgb(a)), lum(_rgb(b))], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_the_colour_parser_reads_both_forms_chromium_gives():
    assert _rgb("rgb(255, 0, 51)") == pytest.approx([1.0, 0.0, 0.2])
    assert _rgb("color(srgb 0.9 0.48 0.55)") == pytest.approx([0.9, 0.48, 0.55])
    assert _contrast("rgb(255, 255, 255)", "rgb(0, 0, 0)") == pytest.approx(21.0)


def test_the_controls_are_big_enough_labelled_and_readable(page, base_url):
    open_panel(page, base_url)
    boxes = [page.locator(sel).bounding_box() for sel in
             ("#recent-form [data-rf=info]", "#recent-form [data-rf=win-btn]", "#recent-form [data-rf=stat-btn]")]
    assert all(b["width"] >= 24 and b["height"] >= 24 for b in boxes), boxes
    assert page.get_attribute("#recent-form [data-rf=win-btn]", "aria-label") == "100 plate appearances. Change the window"
    assert page.get_attribute("#recent-form [data-rf=stat-btn]", "aria-label") == "wOBA. Change the statistic"
    assert page.get_attribute("#recent-form [data-rf=win-btn]", "aria-haspopup") == "menu"
    page.click("#recent-form [data-rf=stat-btn]")
    cards = [page.locator(f"#recent-form [data-stat='{k}']").bounding_box() for k in ("woba", "xwoba", "k_pct", "bb_pct", "ops")]
    assert all(b["height"] >= 44 and b["width"] >= 150 for b in cards), cards
    page.keyboard.press("Escape")
    page.click("#recent-form [data-rf=win-btn]")
    segs = [page.locator(f"#recent-form [data-window='{w}']").bounding_box() for w in (25, 50, 100, 200)]
    assert all(b["width"] >= 44 and b["height"] >= 36 for b in segs), segs
    colours = page.evaluate("""() => {
        const panel = getComputedStyle(document.querySelector('#recent-form')).backgroundColor;
        const probe = (cls, style) => { const s = document.createElement('span'); if (cls) s.className = cls; if (style) s.style.color = style;
            document.querySelector('#recent-form').appendChild(s); const c = getComputedStyle(s).color; s.remove(); return c; };
        const hotText = probe('rf-hot'), coldText = probe('rf-cold'), hotLine = probe('', 'var(--rf-hot-line)'), coldLine = probe('', 'var(--rf-cold-line)');
        const seg = getComputedStyle(document.querySelector('#recent-form [data-window="25"]'));
        const info = getComputedStyle(document.querySelector('#recent-form [data-rf=info]'));
        const dim = getComputedStyle(document.querySelector('#recent-form .rf-sum .rf-dim'));
        return {panel, hotText, coldText, hotLine, coldLine, infoBorder: info.borderTopColor, dim: dim.color,
                segText: seg.color, segBg: seg.backgroundColor};
    }""")
    assert _contrast(colours["hotText"], colours["panel"]) >= 5.0, colours             # the small verdict, red (hot): 4.5 needed, with a margin
    assert _contrast(colours["coldText"], colours["panel"]) >= 5.0, colours            # and blue (cold): 5.2 at 73% lightness, was 4.52 at 70%
    assert _contrast(colours["hotLine"], colours["panel"]) >= 3.0, colours             # the line's two ends (WCAG 1.4.11)
    assert _contrast(colours["coldLine"], colours["panel"]) >= 3.0, colours
    assert _contrast(colours["infoBorder"], colours["panel"]) >= 3.0, colours          # a control's edge (WCAG 1.4.11)
    assert _contrast(colours["dim"], colours["panel"]) >= 4.5, colours                 # the quiet summary text
    assert _contrast(colours["segText"], colours["segBg"]) >= 4.5, colours


def test_a_player_with_no_plate_appearances_has_no_panel_at_all(page, base_url):
    page.goto(f"{base_url}/player/{PROSPECT}", wait_until="domcontentloaded")
    page.wait_for_timeout(500)
    assert page.locator("#recent-form").count() == 0 and not page.errors


def test_a_pitcher_reads_batters_faced(page, base_url):
    open_panel(page, base_url, PITCHER)
    assert title(page) == "100 BF Rolling wOBA against"
    page.click("#recent-form [data-rf=win-btn]")
    assert page.get_attribute("#recent-form [data-window='50']", "aria-label") == "50 batters faced"
    assert not page.errors
    hover_chart(page, 0.5)
    assert re.search(r"Through [A-Z][a-z]{2} \d{1,2}( |$)", tip_text(page)) and re.search(r"BF \d+–\d+", tip_text(page))


def test_the_unit_in_the_title_explains_itself_in_a_tooltip(page, base_url):
    open_panel(page, base_url)
    assert page.get_attribute("#recent-form .rf-fixed", "title") == "PAs = plate appearances"
    open_panel(page, base_url, PITCHER)
    assert page.get_attribute("#recent-form .rf-fixed", "title") == "BF = batters faced"


# --- review round 1: colour meaning, a reply under an open menu, shared dates, narrow menus, small-text contrast

def _payload(*, stat="woba", label="wOBA", fmt="rate", hib=True, earlier=0.320, band=0.030, values, form, text,
             unit="PA", league=0.320, windows=None, default_window=100):
    """A hand-made reply for the route, so the line's colours are checked against known numbers and not a fixture's luck."""
    window = 100
    pts = [{"pa": window + i, "d": f"2034-05-{1 + i // 2:02d}", "v": v} for i, v in enumerate(values)]
    return {"available": True, "role": "batter" if unit == "PA" else "pitcher", "unit": unit,
            "unit_name": "plate appearances" if unit == "PA" else "batters faced", "season": 2034, "n": 300, "label": "300 PA",
            "enough": True, "window": window, "default_window": default_window, "stat": stat,
            "windows": windows or [{"n": n, "available": True, "points": len(values), "reason": None} for n in (25, 50, 100, 200)],
            "stats": [{"key": stat, "label": label, "group": "Results", "desc": "A stat. Higher is better.", "tip": "A stat."}],
            "cards": [{"key": stat, "value": values[-1], "format": fmt, "points": []}], "format": fmt, "current": values[-1],
            "season_value": earlier, "standing": form, "standing_text": text, "standing_note": "A rule of thumb.", "league": league,
            "league_label": "League average", "league_basis": "x", "higher_is_better": hib,
            "band": band if form else None, "points": pts}


def _line_colours(page, base_url, payload):
    """(stops top to bottom, the three reference colours, the verdict's class) of the line drawn for a given reply."""
    page.route(ROUTE, lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(payload)))
    page.goto(f"{base_url}/player/{HITTER}", wait_until="domcontentloaded")
    page.wait_for_selector("#recent-form:not([hidden]) [data-rf=chart]")
    return page.evaluate("""() => {
        const root = document.querySelector('#recent-form');
        const colour = (cls, style) => { const s = document.createElement('span'); if (cls) s.className = cls; if (style) s.style.color = style;
            root.appendChild(s); const c = getComputedStyle(s).color; s.remove(); return c; };
        return {stops: [...document.querySelectorAll('#rf-grad stop')].map(s => getComputedStyle(s).stopColor),
                hot: colour('', 'var(--rf-hot-line)'), cold: colour('', 'var(--rf-cold-line)'), grey: colour('', 'var(--text-dim)'),
                hot_text: colour('rf-hot'), cold_text: colour('rf-cold'),
                now: getComputedStyle(document.querySelector('#recent-form .rf-sum b')).color,
                verdict: (document.querySelector('#recent-form .rf-verdict') || {className: ''}).className};
    }""")


def _hue(css):
    import colorsys
    r, g, b = _rgb(css)
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


def _same_hue(a, b):
    d = abs(_hue(a) - _hue(b)) % 360
    return min(d, 360 - d) < 8


def _near(a, b):
    return _rgb(a) == pytest.approx(_rgb(b), abs=0.02)


def _spread(centre, band):
    """Twelve values from 3 bands below the league to 3 above it: the line passes every colour."""
    return [round(centre - 3 * band + i * (6 * band) / 11, 4) for i in range(12)]


def test_a_hitter_better_than_the_league_has_a_red_top_a_blue_bottom_and_a_grey_centre_on_the_league_line(page, base_url):
    values = _spread(0.320, 0.030)                                              # ends at its highest: better, for a hitter
    got = _line_colours(page, base_url, _payload(values=values, form="better", text="Above the league"))
    assert _near(got["stops"][0], got["hot"]) and _near(got["stops"][-1], got["cold"]), got      # exactly the hot and cold line tokens
    assert _near(got["stops"][6], got["grey"]), got                                              # at the league value: grey
    assert got["verdict"].split() == ["rf-verdict", "rf-hot"]                                   # and the verdict agrees with the line's end
    assert _same_hue(got["stops"][0], got["hot_text"]) and _same_hue(got["stops"][-1], got["cold_text"]), got  # the same hues in the sentence
    assert _near(got["now"], got["hot_text"]), got                                               # the recent value is the red


def test_a_pitcher_worse_than_the_league_ends_toward_blue_and_the_verdict_is_blue_too(page, base_url):
    values = _spread(0.320, 0.030)                                              # ends at its highest: worse, for a pitcher
    got = _line_colours(page, base_url, _payload(values=values, hib=False, unit="BF", form="worse", text="Worse than the league"))
    assert _near(got["stops"][0], got["cold"]), got                              # the high end (his last value, worse for a pitcher) is blue
    assert _near(got["stops"][-1], got["hot"]), got                            # the low end is red, the better end: lower is better for him
    assert _near(got["now"], got["cold_text"]), got                             # and the recent value in the summary line is the blue
    assert got["verdict"].split() == ["rf-verdict", "rf-cold"]


def test_a_pitcher_better_than_the_league_ends_red_with_a_red_verdict(page, base_url):
    values = list(reversed(_spread(0.320, 0.030)))                              # ends at its lowest: better, for a pitcher
    got = _line_colours(page, base_url, _payload(values=values, hib=False, unit="BF", form="better", text="Better than the league"))
    assert _near(got["stops"][-1], got["hot"]) and _near(got["stops"][0], got["cold"]), got
    assert got["verdict"].split() == ["rf-verdict", "rf-hot"]


def test_a_batters_strikeout_rate_flips_the_direction_a_lower_rate_is_red(page, base_url):
    values = list(reversed(_spread(22.0, 4.0)))                                 # K%: falls to its lowest, which is better
    got = _line_colours(page, base_url, _payload(stat="k_pct", label="K%", fmt="pct", hib=False, band=4.0, values=values,
                                                 form="better", text="Better than the league", league=22.0))
    assert _near(got["stops"][-1], got["hot"]) and _near(got["stops"][0], got["cold"]), got
    assert got["verdict"].split() == ["rf-verdict", "rf-hot"]


def test_about_the_league_stays_grey_the_whole_way(page, base_url):
    values = _spread(0.320, 0.005)                                              # never more than half a band from the league
    got = _line_colours(page, base_url, _payload(values=values, form="about", text="About the league average"))
    assert all(_near(s, got["grey"]) for s in got["stops"]), got
    assert got["verdict"].split() == ["rf-verdict"]


def test_with_no_verdict_the_line_makes_no_claim_and_is_grey(page, base_url):
    values = _spread(0.320, 0.030)
    got = _line_colours(page, base_url, _payload(values=values, form=None, text="Too few to compare with the league"))
    assert all(_near(s, got["grey"]) for s in got["stops"]), got


def test_with_no_league_average_there_is_no_colour_and_no_sentence_just_the_numbers(page, base_url):
    values = _spread(0.320, 0.030)
    reply = _payload(values=values, form=None, text=None, league=None)
    reply["league_label"] = reply["league_basis"] = None
    got = _line_colours(page, base_url, reply)
    assert all(_near(s, got["grey"]) for s in got["stops"]), got
    assert page.locator("#recent-form .rf-verdict").count() == 0 and page.locator("#recent-form .rf-league-line").count() == 0
    assert page.locator("#recent-form .rf-sum .rf-hot, #recent-form .rf-sum .rf-cold").count() == 0


def _stop_ys(page):
    """For each gradient stop, its height in the chart, and the height of the league line: the line's colour at a height."""
    return page.evaluate("""() => {
        const g = document.querySelector('#rf-grad'), y1 = +g.getAttribute('y1'), y2 = +g.getAttribute('y2');
        const ys = [...g.querySelectorAll('stop')].map(s => y1 + (y2 - y1) * +s.getAttribute('offset'));
        return {ys, league: +document.querySelector('#recent-form .rf-league-line').getAttribute('y1')};
    }""")


def _blueish(css):
    r, g, b = _rgb(css)
    return b - r > 0.16            # the grey is about 0.06 bluer than red; the blue token is 0.56


def test_a_player_above_the_league_all_season_never_shows_blue_on_his_line_even_when_he_is_below_his_own_season(page, base_url):
    """The owner's case: a very good hitter whose line sags from .520 to .380 against a league of .320. The old rule compared
    each stretch with his own season (.460) and painted the sag blue; against the league it is red the whole way."""
    values = [round(0.520 - i * (0.140 / 11), 4) for i in range(12)]            # .520 down to .380, every point above .320 + .03
    reply = _payload(values=values, form="better", text="Above the league", earlier=0.460)         # his season value, which is not the reference
    got = _line_colours(page, base_url, reply)
    geo = _stop_ys(page)
    above = [s for s, y in zip(got["stops"], geo["ys"]) if y <= geo["league"] + 0.5]                 # every height at or above the league line
    below = [s for s, y in zip(got["stops"], geo["ys"]) if y > geo["league"] + 0.5]
    assert above and not any(_blueish(s) for s in above), (above, geo)
    assert below                                                                  # (the scale below the league is where his line never goes)
    assert got["verdict"].split() == ["rf-verdict", "rf-hot"]


def test_the_seasons_value_never_colours_anything_and_the_league_alone_moves_the_line(page, base_url):
    values = _spread(0.320, 0.030)
    one = _line_colours(page, base_url, _payload(values=values, form="better", text="Above the league", earlier=0.250))
    season_cls = page.evaluate("[...document.querySelectorAll('#recent-form .rf-sum span.rf-num')].map(e => e.className)")
    page.unroute(ROUTE)
    two = _line_colours(page, base_url, _payload(values=values, form="better", text="Above the league", earlier=0.400))
    assert [_rgb(a) for a in one["stops"]] == [_rgb(b) for b in two["stops"]]       # the season value is not a reference
    assert all("rf-hot" not in c and "rf-cold" not in c for c in season_cls), season_cls
    page.unroute(ROUTE)
    low = _line_colours(page, base_url, _payload(values=values, form="better", text="Above the league", league=0.300))
    page.unroute(ROUTE)
    high = _line_colours(page, base_url, _payload(values=values, form="better", text="Above the league", league=0.340))
    assert [_rgb(a) for a in low["stops"]] != [_rgb(b) for b in high["stops"]]      # the league is the centre of the colour scale
    assert page.locator("#recent-form .rf-league-line").count() == 1


def test_a_reply_that_lands_while_a_menu_is_open_keeps_the_menu_and_the_focus(page, base_url):
    open_panel(page, base_url)
    held = hold(page)
    pick_window(page, 50)                                                         # the request is in flight; the menu closed
    page.click("#recent-form [data-rf=stat-btn]")
    page.focus("#recent-form [data-rf=menu] [data-stat='k_pct']")
    before = page.inner_text("#recent-form [data-rf=menu] [data-stat='woba'] .rf-c-val")
    held[0][1].continue_()
    settled(page)
    assert page.locator("#recent-form [data-rf=menu]").count() == 1               # still open
    assert page.evaluate("document.activeElement.getAttribute('data-stat')") == "k_pct"   # on the same card, not the page
    assert page.evaluate("document.activeElement !== document.body")
    after = page.inner_text("#recent-form [data-rf=menu] [data-stat='woba'] .rf-c-val")
    assert after != before                                                        # the cards now show the 50-PA values
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement.getAttribute('data-stat')") == "bb_pct"   # and it still works from there


def test_an_error_that_lands_while_a_menu_is_open_leaves_it_open(page, base_url):
    open_panel(page, base_url)
    held = hold(page)
    pick_window(page, 50)
    page.click("#recent-form [data-rf=stat-btn]")
    page.focus("#recent-form [data-rf=menu] [data-stat='ops']")
    held[0][1].fulfill(status=500, body="boom")
    page.wait_for_selector("#recent-form .rf-retry")
    assert page.locator("#recent-form [data-rf=menu]").count() == 1
    assert page.evaluate("document.activeElement.getAttribute('data-stat')") == "ops"


def test_the_chart_has_one_point_per_game_day_and_the_last_one_can_be_reached(page, base_url):
    open_panel(page, base_url)
    got = page.evaluate("fetch(document.querySelector('#recent-form').dataset.endpoint + '?window=100&stat=woba')"
                        ".then(r => r.json()).then(j => ({d: j.points.map(p => p.d), n: j.n, last: j.points[j.points.length - 1].pa}))")
    assert len(set(got["d"])) == len(got["d"]), "two points on one date: the stalks are back"
    assert got["last"] == got["n"]                                                   # the last game day ends on his last plate appearance
    box = page.locator("#recent-form [data-rf=chart] svg").bounding_box()
    page.mouse.move(box["x"] + box["width"] - 2, box["y"] + box["height"] / 2)      # at the far end, past the last point
    lo, hi = map(int, re.search(r"PA (\d+)–(\d+)", tip_text(page)).groups())
    assert hi == got["n"] and lo == got["n"] - 99                                    # the last day, with its exact range


def _fits(inner, outer):
    return inner["x"] >= outer["x"] - 0.5 and inner["x"] + inner["width"] <= outer["x"] + outer["width"] + 0.5


def test_both_menus_and_the_title_fit_inside_the_panel_at_390_and_in_a_358_column(browser, base_url):
    for squeeze in (None, 358):
        ctx = browser.new_context(viewport={"width": 390, "height": 900})
        ctx.add_init_script(REMEMBER_100)
        pg = ctx.new_page()
        pg.goto(f"{base_url}/player/{HITTER}", wait_until="domcontentloaded")
        pg.wait_for_selector("#recent-form:not([hidden]) [data-rf=chart]")
        if squeeze:
            pg.add_style_tag(content=f"#recent-form {{ width: {squeeze}px; box-sizing: border-box; }}")
            pg.wait_for_timeout(300)
        for btn in ("win-btn", "stat-btn"):
            pg.click(f"#recent-form [data-rf={btn}]")
            panel, menu = pg.locator("#recent-form").bounding_box(), pg.locator("#recent-form [data-rf=menu]").bounding_box()
            assert _fits(menu, panel), (squeeze, btn, menu, panel)                 # the menu does not run off the panel (read together: the click scrolls)
            pg.keyboard.press("Escape")
        fit = pg.evaluate("""() => { const h = document.querySelector('#recent-form h2'), t = document.querySelector('#rf-title');
            return {h: h.getBoundingClientRect().width, hs: h.scrollWidth, tw: t.getBoundingClientRect().width, ts: t.scrollWidth,
                    text: t.innerText.split(/\\s+/).join(' ')}; }""")
        assert fit["hs"] <= fit["h"] + 1 and fit["ts"] <= fit["tw"] + 1, (squeeze, fit)      # the title is not clipped
        assert fit["text"] == "100 PAs Rolling wOBA"
        ctx.close()


def test_the_small_text_is_readable_on_every_background_it_sits_on(page, base_url):
    open_panel(page, base_url)
    hover_chart(page, 0.5)
    colours = page.evaluate("""() => {
        const out = {};
        const css = (el) => getComputedStyle(el);
        const bg = (el) => { while (el) { const c = css(el).backgroundColor; if (c !== 'rgba(0, 0, 0, 0)') return c; el = el.parentElement; } };
        const pair = (name, el) => { out[name] = [css(el).color, bg(el), css(el).fontSize]; };
        pair('tooltip-small', document.querySelector('#recent-form .rf-tip .rf-t-d'));
        pair('summary', document.querySelector('#recent-form .rf-sum .rf-dim'));
        pair('axis-tick', document.querySelector('#recent-form [data-rf=chart] svg text'));
        return out;
    }""")
    page.mouse.move(2, 2)
    page.click("#recent-form [data-rf=stat-btn]")
    more = page.evaluate("""() => {
        const out = {};
        const css = (el) => getComputedStyle(el);
        const bg = (el) => { while (el) { const c = css(el).backgroundColor; if (c !== 'rgba(0, 0, 0, 0)') return c; el = el.parentElement; } };
        const pair = (name, el) => { out[name] = [css(el).color, bg(el), css(el).fontSize]; };
        pair('card-desc', document.querySelector('#recent-form [data-stat=ops] .rf-c-desc'));
        pair('card-desc-chosen', document.querySelector('#recent-form [data-stat=woba] .rf-c-desc'));
        pair('card-name-chosen', document.querySelector('#recent-form [data-stat=woba] .rf-c-name'));
        pair('group-heading', document.querySelector('#recent-form .rf-grp'));
        return out;
    }""")
    colours.update(more)
    assert len(colours) == 7
    for name, (fg, back, size) in colours.items():
        want = 4.5 if float(size.replace("px", "")) < 18.66 else 3.0
        assert _contrast(fg, back) >= want, (name, fg, back, size, _contrast(fg, back))


def test_hot_is_red_and_cold_is_blue_as_in_the_percentile_rankings(page, base_url):
    got = _line_colours(page, base_url, _payload(values=_spread(0.320, 0.030), form="better", text="Above the league"))
    assert _hue(got["hot"]) < 10 or _hue(got["hot"]) > 350, got                      # red: hue 0, the percentile bars' 100th
    assert 230 < _hue(got["cold"]) < 250, got                                        # blue: hue 240, their 0th percentile
    assert _hue(got["hot_text"]) < 10 and 230 < _hue(got["cold_text"]) < 250, got


# --- adaptive windows and markers (#145: one point per game day, windows offered only when they give a trend)

def _remembered(browser, window):
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    ctx.add_init_script("if (!localStorage.getItem('statspp.recentForm')) localStorage.setItem('statspp.recentForm', "
                        f"JSON.stringify({{window: {window}, stat: 'woba'}}))")
    return ctx


def _saved(page):
    return json.loads(page.evaluate("localStorage.getItem('statspp.recentForm') || 'null'"))


def test_a_first_visit_asks_for_no_window_and_gets_the_players_own_default_without_remembering_it(fresh_page, base_url):
    asked = []
    fresh_page.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    open_panel(fresh_page, base_url)
    assert asked and "window=" not in asked[0] and "stat=woba" in asked[0]
    assert title(fresh_page) == "200 PAs Rolling wOBA"                               # a 280 PA hitter: 200 gives 40 game days
    assert _saved(fresh_page) is None                                                # a default is not a choice
    open_panel(fresh_page, base_url, PITCHER)
    assert title(fresh_page) == "100 BF Rolling wOBA against"                        # 220 BF: 200 needs 230, so 100 is the longest offered
    assert _saved(fresh_page) is None


def test_a_window_that_gives_too_few_points_is_shown_disabled_with_its_reason(page, base_url):
    open_panel(page, base_url, PITCHER)
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    page.click("#recent-form [data-rf=win-btn]")
    off = "#recent-form [data-rf=menu] [data-window='200']"
    assert page.get_attribute(off, "aria-disabled") == "true"
    assert page.get_attribute(off, "title") == "needs 10 more BF"                      # 220 batters faced: 200 needs 230
    assert page.get_attribute(off, "aria-describedby") is None and page.get_attribute("#rf-why", "aria-hidden") == "true"   # said once
    assert "needs 10 more BF" in page.get_attribute(off, "aria-label")
    assert page.inner_text("#rf-why") == "Greyed out: a window opens 30 batters after its size."
    page.hover(off, force=True)                                                       # the pointer or focus shows that window's reason
    assert page.inner_text("#rf-why") == "200: needs 10 more BF"
    page.hover("#recent-form [data-window='100']")
    assert page.inner_text("#rf-why") == "Greyed out: a window opens 30 batters after its size."
    for w in (25, 50, 100):
        assert page.get_attribute(f"#recent-form [data-rf=menu] [data-window='{w}']", "aria-disabled") is None
    page.click(off, force=True)                                                       # it cannot be chosen
    page.focus(off)
    page.keyboard.press("Enter")
    page.keyboard.press("Space")
    assert page.locator("#recent-form [data-rf=menu]").count() == 1 and title(page) == "100 BF Rolling wOBA against"
    assert asked == []                                                                # and nothing was asked for


def test_a_remembered_window_that_is_disabled_but_still_gives_a_series_is_shown_and_not_overwritten(browser, base_url):
    ctx = _remembered(browser, 200)
    pg = ctx.new_page()
    open_panel(pg, base_url, PITCHER)
    assert title(pg) == "200 BF Rolling wOBA against"                                 # 220 BF: 200 gives a series, of 21 points
    assert pg.locator("#recent-form .rf-mark").count() == 21                         # drawn point by point
    assert _saved(pg) == {"window": 200, "stat": "woba"}
    pg.click("#recent-form [data-rf=win-btn]")
    assert pg.get_attribute("#recent-form [data-window='200']", "aria-disabled") == "true"
    assert pg.get_attribute("#recent-form [data-window='200']", "aria-checked") == "true"   # shown as the current one, still not selectable
    ctx.close()


def test_a_remembered_window_he_has_too_few_plate_appearances_for_falls_back_without_touching_the_memory(browser, base_url):
    ctx = _remembered(browser, 100)
    pg = ctx.new_page()
    asked = []
    pg.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    open_panel(pg, base_url, RELIEVER)                                                # 72 batters faced: a 100 window gives no series
    assert [re.search(r"window=(\d+)", u).group(1) for u in asked] == ["100", "25"]  # asked for his, then his own default
    assert title(pg) == "25 BF Rolling wOBA against"
    assert _saved(pg) == {"window": 100, "stat": "woba"}                              # the remembered 100 is still remembered
    ctx.close()


def test_a_choice_the_reader_makes_is_remembered_and_a_default_is_not(fresh_page, base_url):
    open_panel(fresh_page, base_url)
    assert _saved(fresh_page) is None
    pick_window(fresh_page, 50)
    wait_title(fresh_page, "50 PAs Rolling wOBA")
    settled(fresh_page)
    assert _saved(fresh_page) == {"window": 50, "stat": None}                         # the window only: the stat was not chosen
    fresh_page.reload(wait_until="domcontentloaded")
    fresh_page.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
    assert title(fresh_page) == "50 PAs Rolling wOBA"


def test_markers_show_below_forty_points_and_not_above(browser, page, base_url):
    open_panel(page, base_url)                                                        # 100 PA window of a 280 PA hitter: dozens of days
    points = page.evaluate("fetch(document.querySelector('#recent-form').dataset.endpoint + '?window=100&stat=woba')"
                           ".then(r => r.json()).then(j => j.points.length)")
    assert points >= 40 and page.locator("#recent-form .rf-mark").count() == 0
    open_panel(page, base_url, RELIEVER)                                              # 72 batters faced, 25 window: 48 points, one per batter
    assert page.locator("#recent-form .rf-mark").count() == 0
    ctx = _remembered(browser, 200)
    short = ctx.new_page()
    open_panel(short, base_url, PITCHER)                                              # 220 batters faced, 200 window: a short series, 21 points
    n = short.locator("#recent-form .rf-mark").count()
    assert n == 21 and n == short.evaluate("fetch(document.querySelector('#recent-form').dataset.endpoint + '?window=200&stat=woba')"
                                           ".then(r => r.json()).then(j => j.points.length)")
    assert short.locator("#recent-form [data-rf=chart] circle.rf-dot").count() == 1   # and the exact NOW dot is still the one filled dot
    ctx.close()


# --- review round 1 (#177): what is remembered, thresholds, a short remembered window, the strip in the flow

def test_picking_a_stat_after_a_default_window_remembers_only_the_stat(fresh_page, base_url):
    open_panel(fresh_page, base_url)
    assert title(fresh_page) == "200 PAs Rolling wOBA"                                # the default, not a choice
    pick_stat(fresh_page, "k_pct")
    wait_title(fresh_page, "200 PAs Rolling K%")
    settled(fresh_page)
    assert _saved(fresh_page) == {"window": None, "stat": "k_pct"}                    # 200 was never chosen
    fresh_page.reload(wait_until="domcontentloaded")
    fresh_page.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
    assert title(fresh_page) == "200 PAs Rolling K%"                                  # the default window still applies, with the stat chosen


def test_picking_a_stat_after_a_fallback_keeps_the_remembered_window(browser, base_url):
    ctx = _remembered(browser, 100)
    pg = ctx.new_page()
    open_panel(pg, base_url, RELIEVER)                                                # 72 BF: his 100 falls back to 25 for this visit
    assert title(pg) == "25 BF Rolling wOBA against"
    pick_stat(pg, "bb_pct")
    wait_title(pg, "25 BF Rolling BB%")
    settled(pg)
    assert _saved(pg) == {"window": 100, "stat": "bb_pct"}                            # the 100 is still his, only the stat changed
    ctx.close()


def test_picking_a_window_after_a_default_stat_remembers_only_the_window(fresh_page, base_url):
    open_panel(fresh_page, base_url)
    pick_window(fresh_page, 100)
    wait_title(fresh_page, "100 PAs Rolling wOBA")
    settled(fresh_page)
    assert _saved(fresh_page) == {"window": 100, "stat": None}                        # wOBA was a default, not a choice


def _stub(page, base_url, payload, then=None):
    """Answer the panel's route with a made-up reply (and a second one for a request with window=25, when given)."""
    def handle(route):
        body = then if (then is not None and "window=25" in route.request.url) else payload
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))
    page.route(ROUTE, handle)
    page.goto(f"{base_url}/player/{HITTER}", wait_until="domcontentloaded")
    page.wait_for_selector("#recent-form:not([hidden]) .rf-sum")


def _days(n):
    """A stub series of n game days, one point a day."""
    return [round(0.30 + 0.002 * (i % 7), 4) for i in range(n)]


def _with_dates(payload):
    for i, pt in enumerate(payload["points"]):
        pt["d"] = f"2034-{5 + i // 28:02d}-{1 + i % 28:02d}"
    return payload


@pytest.mark.parametrize("k, marks", [(39, 39), (40, 0)])
def test_markers_are_drawn_for_39_game_days_and_not_for_40(page, base_url, k, marks):
    payload = _with_dates(_payload(values=_days(k), form="about", text="About the league average"))
    _stub(page, base_url, payload)
    assert page.locator("#recent-form .rf-mark").count() == marks
    assert page.locator("#recent-form [data-rf=chart] circle.rf-dot").count() == 1


def test_the_strip_shows_a_window_with_29_game_days_disabled_and_30_enabled(page, base_url):
    windows = [{"n": 25, "available": True, "points": 30, "reason": None}, {"n": 50, "available": False, "points": 29, "reason": "needs about 1 more PA"},
               {"n": 100, "available": True, "points": 40, "reason": None}, {"n": 200, "available": False, "points": 0, "reason": "150 PA so far"}]
    _stub(page, base_url, _with_dates(_payload(values=_days(45), form="about", text="About the league average", windows=windows)))
    page.click("#recent-form [data-rf=win-btn]")                                      # the real windows shape opens a real menu
    flags = page.eval_on_selector_all("#recent-form [data-rf=menu] [data-window]", "els => els.map(e => [e.dataset.window, e.getAttribute('aria-disabled')])")
    assert flags == [["25", None], ["50", "true"], ["100", None], ["200", "true"]]
    assert page.get_attribute("#recent-form [data-window='50']", "title") == "needs about 1 more PA"


def test_a_remembered_window_with_a_single_game_day_falls_back_and_stays_remembered(page, base_url):
    one = _with_dates(_payload(values=[0.31], form=None, text="Too few to compare with the league", default_window=25))
    one["window"] = 100
    good = _with_dates(_payload(values=_days(45), form="about", text="About the league average", default_window=25))
    good["window"] = 25
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    _stub(page, base_url, one, then=good)
    assert [re.search(r"window=(\d+)", u).group(1) for u in asked] == ["100", "25"]   # one game day draws no line: his default instead
    assert title(page) == "25 PAs Rolling wOBA" and page.locator("#recent-form [data-rf=chart]").count() == 1
    assert _saved(page) == {"window": 100, "stat": "woba"}


def test_the_window_strip_opens_in_the_flow_and_hides_neither_the_summary_nor_the_chart(browser, base_url):
    ctx = _remembered(browser, 50)
    pg = ctx.new_page()
    open_panel(pg, base_url, RELIEVER)                                                # every window greyed: the tallest strip there is
    pg.click("#recent-form [data-rf=win-btn]")
    menu, summary, chart = (pg.locator(s).bounding_box() for s in ("#recent-form [data-rf=menu]", "#recent-form .rf-sum", "#recent-form [data-rf=chart]"))
    assert menu["y"] + menu["height"] <= summary["y"] + 0.5 and menu["y"] + menu["height"] <= chart["y"] + 0.5     # nothing is underneath it
    strip = pg.locator("#recent-form [data-rf=menu] .rf-strip").bounding_box()
    segs = pg.eval_on_selector_all("#recent-form [data-rf=menu] .rf-seg", "els => els.map(e => e.getBoundingClientRect().right)")
    assert abs(segs[-1] - (strip["x"] + strip["width"])) < 2                          # the four windows fill the strip: no empty cell
    ctx.close()
