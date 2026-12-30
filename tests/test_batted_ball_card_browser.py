"""tests/test_batted_ball_card_browser.py: what the player page's batted-ball card does in a real browser (#145, card 2 of 3).

Drives the real app (an on-disk fixture league with three seasons of aggregates, a loopback server on a free port) with Playwright. Playwright is
not a project dependency: the module is skipped where it, or its Chromium, is not installed (CI's test jobs). Player 100 is a hitter and 101 a
pitcher with plenty of batted balls, 200 has fewer than 50, 102 has no aggregate rows (so no card).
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

from statsplusplus.data import batted_ball_profile as bbp  # noqa: E402
from test_advanced_batted_ball import W, rows_for, seed_earlier_stats, seed_pa  # noqa: E402

pytestmark = pytest.mark.real_web

SLUG = "_bbc_browser"
ROUTE = "**/api/player/*/batted-balls*"


@pytest.fixture(scope="module")
def base_url():
    from werkzeug.serving import make_server

    from _fixture_league import build_fixture, remove_fixture
    from statsplusplus.data import batted_ball_aggregate as bba
    from statsplusplus.data.db import get_connection
    league = build_fixture(SLUG, with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    for year, n, seed in ((2033, 4000, 1), (2032, 4000, 2), (2031, 400, 3)):
        seed_pa(league, rows_for(year, n, seed))
    conn = get_connection(league)
    bba.refresh(conn, league)
    conn.close()
    seed_earlier_stats(league)
    db = sqlite3.connect(league / "league.db")
    db.execute("UPDATE batted_ball_season SET bip = 30 WHERE player_id = 200 AND side = 'batter'")      # under the minimum
    db.execute("DELETE FROM batted_ball_season WHERE player_id = 102")                                    # no rows: no card
    db.execute("UPDATE pitching_stats SET w = 0, l = 0, sv = 0, hld = 0, bs = 0, qs = 0")                 # the shared fixture's pitching lines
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
def ctx(browser):
    c = browser.new_context(viewport={"width": 1300, "height": 1000})
    yield c
    c.close()


def open_page(ctx, base_url, pid):
    pg = ctx.new_page()
    pg.errors = []
    # the draft tab's own script (renderMyPicks) fails on a fixture league with no draft pool, with or without this card
    pg.on("pageerror", lambda e: pg.errors.append(str(e)) if "renderMyPicks" not in str(getattr(e, "stack", "")) else None)
    pg.goto(f"{base_url}/player/{pid}", wait_until="domcontentloaded")
    return pg


def card(pg):
    pg.wait_for_selector("#batted-balls:not([hidden]) .bbc-head")
    return pg.locator("#batted-balls")


def test_a_hitters_card_has_the_headline_the_ribbon_and_the_gauge_and_no_numbers_up_front(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    assert c.locator("#bbc-title").text_content() == "Batted balls"
    head = c.locator(".bbc-head").inner_text()
    assert any(p in head for p in bbp.PHRASES["type"]["batter"].values())
    figures = c.locator("figure[role=img]")
    assert figures.count() == 3 and all(figures.nth(i).get_attribute("aria-label") for i in range(3))
    assert "exit velocity and launch angle" in figures.nth(0).get_attribute("aria-label")
    assert "hitter" in figures.nth(1).get_attribute("aria-label")
    assert c.locator("details.bbc-nums").get_attribute("open") is None and not c.locator(".bbc-dl").is_visible()
    assert pg.errors == []


def test_show_the_numbers_opens_from_the_keyboard_and_holds_the_exact_figures_in_plain_labels(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    c.locator("summary").focus()
    pg.keyboard.press("Enter")
    assert c.locator("details.bbc-nums").get_attribute("open") is not None
    text = c.locator(".bbc-dl").inner_text()
    assert "How hard he hits it" in text and "mph" in text and "Sprint speed" in text and "should have produced" in text
    assert c.locator(".bbc-dl dt").first.get_attribute("title")                    # the standard name is the tooltip
    pg.keyboard.press("Enter")
    assert c.locator("details.bbc-nums").get_attribute("open") is None


def test_the_season_menu_changes_the_card_in_place_and_keeps_the_disclosure_open(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    sel = c.locator("[data-bbc=season]")
    assert sel.is_visible() and sel.get_attribute("aria-label") == "Season" and sel.locator("option").all_inner_texts() == ["2033", "2032", "2031"]
    c.locator("summary").click()
    sel.focus()
    pg.keyboard.press("ArrowDown")                                                # a keyboard choice fires change
    pg.wait_for_function("() => document.querySelector('#batted-balls [data-bbc=season]').value === '2032' && !document.getElementById('batted-balls').hasAttribute('aria-busy')")
    assert c.locator("figure[role=img]").count() == 3
    assert c.locator("details.bbc-nums").get_attribute("open") is not None
    assert pg.evaluate("document.activeElement.getAttribute('data-bbc')") == "season"
    assert pg.errors == []


def test_a_season_whose_contact_model_failed_has_no_gauge_no_league_shading_and_no_quality_phrase(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    c.locator("[data-bbc=season]").select_option("2031")
    pg.wait_for_function("() => document.querySelectorAll('#batted-balls figure[role=img]').length === 2")
    assert not any(p in c.locator(".bbc-head").inner_text() for p in bbp.PHRASES["quality"]["batter"].values())
    assert c.locator("svg rect.bbc-wash").count() == 0 and c.locator("svg path.bbc-lgcore").count() == 0 and c.locator("svg .bbc-bub").count() > 0
    assert "Shading" not in c.locator(".bbc-legend").inner_text()
    c.locator("summary").click()
    text = c.locator(".bbc-dl").inner_text()
    assert "Barrels" in text, "barrels are a class of ball and need no contact model"
    assert "should have" not in text and "How hard he hits it" in text


def test_a_pitchers_card_is_the_balls_he_allowed(ctx, base_url):
    pg = open_page(ctx, base_url, 101)
    c = card(pg)
    assert c.locator("#bbc-title").text_content() == "Batted balls allowed" and "allowed" in c.locator(".bbc-n").inner_text()
    assert any(p in c.locator(".bbc-head").inner_text() for p in bbp.PHRASES["type"]["pitcher"].values())
    c.locator("summary").click()
    assert "Sprint speed" not in c.locator(".bbc-dl").inner_text()


def test_under_fifty_batted_balls_shows_only_the_count(ctx, base_url):
    pg = open_page(ctx, base_url, 200)
    pg.wait_for_selector("#batted-balls:not([hidden]) .bbc-sofar")
    c = pg.locator("#batted-balls")
    assert c.locator(".bbc-sofar").inner_text() == "30 batted balls so far. Figures show from 50."
    assert c.locator("figure").count() == 0 and c.locator("details").count() == 0 and c.locator(".bbc-head").count() == 0


def test_a_player_with_no_rows_has_no_card_and_no_error(ctx, base_url):
    pg = open_page(ctx, base_url, 102)
    pg.wait_for_timeout(500)
    assert pg.locator("#batted-balls").count() == 0 and pg.errors == []


def test_hovering_a_figure_shows_a_tooltip_with_the_numbers_and_leaving_hides_it(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    seg = c.locator("svg rect.bbc-seg").first
    seg.scroll_into_view_if_needed()
    box = seg.bounding_box()
    pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    tip = c.locator(".bbc-tip")
    assert tip.is_visible() and "of his batted balls (league" in tip.inner_text() and tip.get_attribute("aria-hidden") == "true"
    pg.mouse.move(5, 5)
    assert not tip.is_visible()
    marker = c.locator("svg circle.bbc-dot")
    mb = marker.bounding_box()
    pg.mouse.move(mb["x"] + mb["width"] / 2, mb["y"] + mb["height"] / 2)
    assert "should have produced" in tip.inner_text()


def test_a_failed_season_change_keeps_the_card_says_so_and_try_again_works(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pg.route(ROUTE, lambda route: route.fulfill(status=500, body="{}"))
    c.locator("[data-bbc=season]").select_option("2032")
    pg.wait_for_selector("#batted-balls .bbc-retry")
    assert "Could not load 2032" in c.locator(".bbc-status").inner_text() and c.locator("[data-bbc=season]").input_value() == "2033"
    assert c.locator(".bbc-head").count() == 1
    assert pg.evaluate("document.activeElement.className") == "bbc-retry"
    pg.unroute(ROUTE)
    pg.keyboard.press("Enter")
    pg.wait_for_function("() => document.querySelector('#batted-balls [data-bbc=season]').value === '2032' && document.querySelector('#batted-balls .bbc-status').hidden")
    pg.errors.clear()                                                              # the failed request logs one console line, not a page error


def test_a_first_load_that_fails_leaves_the_card_hidden_without_an_error_message(ctx, base_url):
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)) if "renderMyPicks" not in str(getattr(e, "stack", "")) else None)
    pg.route(ROUTE, lambda route: route.fulfill(status=500, body="{}"))
    pg.goto(f"{base_url}/player/100", wait_until="load")
    pg.wait_for_timeout(500)
    assert pg.locator("#batted-balls").is_hidden() and pg.locator("#batted-balls .bbc-status").is_hidden() and pg.errors == []


def test_the_card_reads_at_least_10_px_and_does_not_overflow_its_panel(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    r = pg.evaluate("""() => { const root = document.getElementById('batted-balls'), svgs = [...root.querySelectorAll('svg')];
      const sizes = svgs.flatMap(s => { const k = s.getBoundingClientRect().width / s.viewBox.baseVal.width;
        return [...s.querySelectorAll('text')].map(t => parseFloat(getComputedStyle(t).fontSize) * k); });
      const px = [...root.querySelectorAll('.bbc-head, .bbc-legend, .bbc-nums summary, .bbc-n')].map(e => parseFloat(getComputedStyle(e).fontSize));
      return {smallest: Math.min(...sizes, ...px), overflow: root.scrollWidth - root.clientWidth}; }""")
    assert r["smallest"] >= 10 and r["overflow"] <= 1, r


def _wash(pg):
    return pg.evaluate("""() => { const r = [...document.querySelectorAll('#batted-balls svg rect.bbc-wash')];
      return r.map(e => [parseFloat(e.style.getPropertyValue('--t')), e.getAttribute('x'), e.getAttribute('y')]); }""")


def test_the_fingerprint_has_a_tooltip_per_cell_the_words_and_one_legend(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    fp = c.locator("figure.bbc-fp")
    assert fp.locator("svg text").evaluate_all("els => els.map(e => e.textContent)") == ["in the air", "on the ground", "harder \u2192"]
    assert fp.locator("svg path.bbc-core").count() == 1 and fp.locator("svg path.bbc-lgcore").count() == 1
    cell = fp.locator("svg rect.bbc-cell").nth(3)
    cell.scroll_into_view_if_needed()
    box = cell.bounding_box()
    pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    tip = c.locator(".bbc-tip")
    assert tip.is_visible() and "mph" in tip.inner_text() and "degrees" in tip.inner_text() and "League" in tip.inner_text()
    assert c.locator(".bbc-legend").count() == 1 and "Map: red is better contact, blue is worse" in c.locator(".bbc-legend").inner_text()
    tips = fp.locator("svg rect.bbc-cell").evaluate_all("els => els.map(e => e.getAttribute('data-tip'))")
    assert any(t.startswith("115+ mph,") for t in tips) and not any(t.startswith("115 to 120") for t in tips)
    assert pg.errors == []


def test_a_pitchers_fingerprint_flips_the_shading_and_says_so_in_the_legend(ctx, base_url):
    hit = open_page(ctx, base_url, 100)
    card(hit)
    pit = open_page(ctx, base_url, 101)
    c = card(pit)
    h, p = _wash(hit), _wash(pit)
    assert h and p
    assert max(t for t, _, _ in h) == 1 and min(t for t, _, _ in h) == 0           # the best cell is red (1) for a hitter
    assert max(t for t, _, _ in p) == 1 and min(t for t, _, _ in p) == 0
    top_h = [(x, y) for t, x, y in h if t == 1][0]
    assert [t for t, x, y in p if (x, y) == top_h][0] == 0                         # the same region is blue (0) for a pitcher
    assert "red is the contact a pitcher wants, blue is the contact he does not want" in c.locator(".bbc-legend").inner_text()


def test_the_whole_card_stays_within_480_px_on_a_desktop_and_stacks_when_narrow(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    assert pg.viewport_size["width"] >= 1000
    assert c.bounding_box()["height"] <= 480, c.bounding_box()
    box = c.locator("figure.bbc-fp").bounding_box(), c.locator(".bbc-col").bounding_box()
    assert box[0]["x"] + box[0]["width"] <= box[1]["x"] + 1                        # side by side
    pg.set_viewport_size({"width": 390, "height": 800})
    pg.wait_for_timeout(200)
    m = pg.evaluate("""() => { const root = document.getElementById('batted-balls'), b = e => e.getBoundingClientRect();
      const fp = b(root.querySelector('figure.bbc-fp')), col = b(root.querySelector('.bbc-col'));
      return {body: b(root.querySelector('[data-bbc=body]')).width, fpBottom: fp.bottom, colTop: col.top, overflow: root.scrollWidth - root.clientWidth}; }""")
    assert m["body"] < 520 and m["fpBottom"] <= m["colTop"] + 1 and m["overflow"] <= 1, m        # at 390 px: stacked, nothing wider than the card


def test_the_disclosure_holds_the_middle_half_of_his_balls(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    c.locator("summary").click()
    text = c.locator(".bbc-dl").inner_text()
    assert "Middle half of his balls on the map" in text and "mph" in text and "degrees" in text


# --- review round 1: a grey-centred red and blue scale, neutral results gap, barrels on their own row, focus, tooltips, legend, live region


def _rgb(pg, js):
    return pg.evaluate("""(sel) => { const out = []; for (const e of document.querySelectorAll(sel)) {
        const s = getComputedStyle(e); const c = (e instanceof SVGElement ? s.fill : s.color);
        const ctx = document.createElement('canvas').getContext('2d'); ctx.fillStyle = c; ctx.fillRect(0, 0, 1, 1);
        const d = ctx.getImageData(0, 0, 1, 1).data; out.push({t: parseFloat(s.getPropertyValue('--t')), rgb: [d[0], d[1], d[2]], cls: e.getAttribute('class')}); }
      return out; }""", js)


def test_the_ribbon_and_the_quality_phrase_are_grey_at_average_red_when_better_and_blue_when_worse_never_green(ctx, base_url):
    for pid in (100, 101):
        pg = open_page(ctx, base_url, pid)
        card(pg)
        segs = _rgb(pg, "#batted-balls svg rect.bbc-seg")
        assert segs
        for s in segs:
            r, g, b = s["rgb"]
            assert not (g > r + 8 and g > b + 8), s                                 # no green, olive or teal anywhere on the sweep
            if s["t"] == s["t"] and s["t"] >= 0.6:
                assert r > b + 20 and r > g + 10, s
            elif s["t"] == s["t"] and s["t"] <= 0.4:
                assert b > r + 20 and b > g, s
        q = _rgb(pg, "#batted-balls .bbc-q")
        for s in q:
            r, g, b = s["rgb"]
            assert not (g > r + 8 and g > b + 8), s
        mid = pg.evaluate("""() => { const e = document.createElementNS('http://www.w3.org/2000/svg', 'rect'); e.setAttribute('class', 'bbc-seg');
            e.style.setProperty('--t', '0.5'); document.querySelector('#batted-balls svg').appendChild(e); const c = getComputedStyle(e).fill; e.remove();
            const x = document.createElement('canvas').getContext('2d'); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data].slice(0, 3); }""")
        assert max(mid) - min(mid) <= 24, mid                                           # average is grey


def test_results_against_contact_is_not_coloured_as_good_or_bad_and_the_gauge_labels_contact_quality_and_results(ctx, base_url):
    pg = open_page(ctx, base_url, 101)
    assert card(pg).locator("svg.bbc-gauge").count() == 0 and card(pg).locator(".bbc-chip").count() == 0      # a pitcher has no verdict and no gauge
    for pid in (100,):
        pg = open_page(ctx, base_url, pid)
        c = card(pg)
        for sel in ("#batted-balls .bbc-chip", "#batted-balls svg circle.bbc-dot", "#batted-balls svg line.bbc-link"):
            for s in _rgb(pg, sel):
                r, g, b = s["rgb"]
                assert max(r, g, b) - min(r, g, b) <= 30, (sel, s)                     # a neutral tone, whatever the verdict
        words = c.locator("svg text").evaluate_all("els => els.map(e => e.textContent)")
        assert "contact quality" in words and "results" in words and "behind" in words and "ahead" in words
        assert not [w for w in words if "luck" in w.lower()]


def test_barrels_are_a_strip_on_their_own_row_under_the_ribbon_and_cover_no_label(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    # every box in one evaluation, so a panel above that finishes loading in between cannot move the page under the measurement
    m = pg.evaluate("""() => { const svg = document.querySelector('#batted-balls svg rect.bbc-barrel').ownerSVGElement;
      const box = e => { const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height}; };
      return {strip: box(svg.querySelector('rect.bbc-barrel')), segs: [...svg.querySelectorAll('rect.bbc-seg')].map(box),
              texts: [...svg.querySelectorAll('text')].map(box)}; }""")
    strip = m["strip"]
    assert strip["y"] >= max(s["y"] + s["h"] for s in m["segs"]) - 0.5
    assert abs(strip["x"] - m["segs"][0]["x"]) < 0.5                                # on the ribbon's own scale, from its left edge
    for t in m["texts"]:
        if t["y"] + t["h"] <= strip["y"] or t["y"] >= strip["y"] + strip["h"]:
            continue
        assert strip["x"] >= t["x"] + t["w"] or strip["x"] + strip["w"] <= t["x"], "the strip covers a label"
    assert "barrels" in c.locator("svg text").evaluate_all("els => els.map(e => e.textContent)")


def test_after_try_again_succeeds_the_focus_is_back_on_the_season_menu(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pg.route(ROUTE, lambda route: route.fulfill(status=500, body="{}"))
    c.locator("[data-bbc=season]").select_option("2032")
    pg.wait_for_selector("#batted-balls .bbc-retry")
    pg.unroute(ROUTE)
    pg.keyboard.press("Enter")
    pg.wait_for_function("() => document.querySelector('#batted-balls [data-bbc=season]').value === '2032' && document.querySelector('#batted-balls .bbc-status').hidden")
    assert pg.evaluate("document.activeElement.getAttribute('data-bbc')") == "season"
    pg.errors.clear()


def test_the_gauge_tooltips_say_his_contact_for_a_hitter_and_the_contact_he_allows_for_a_pitcher(ctx, base_url):
    for pid, words in ((100, "his contact"),):
        pg = open_page(ctx, base_url, pid)
        c = card(pg)
        for sel in ("svg circle.bbc-ring", "svg circle.bbc-dot"):
            m = c.locator(sel)
            m.scroll_into_view_if_needed()
            b = m.bounding_box()
            pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
            assert words in c.locator(".bbc-tip").inner_text(), (pid, sel)


def test_the_legend_is_one_short_sentence_per_figure(ctx, base_url):
    for pid in (100, 101):
        pg = open_page(ctx, base_url, pid)
        c = card(pg)
        text = c.locator(".bbc-legend").inner_text()
        sentences = [s for s in text.split(". ") if s.strip()]
        assert len(sentences) == (3 if pid == 100 else 2) and sentences[0].startswith("Map:") and len(sentences[0]) <= 165, sentences      # the pitcher wording asked for is 161
        assert all(len(s) <= 110 for s in sentences[1:]), sentences


def test_a_new_season_is_announced_politely(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    live = c.locator("[data-bbc=live]")
    assert live.get_attribute("aria-live") == "polite" and live.text_content() == ""
    c.locator("[data-bbc=season]").select_option("2032")
    pg.wait_for_function("() => document.querySelector('[data-bbc=live]').textContent === 'Showing 2032.'")


def test_below_520_px_of_card_width_the_map_sits_above_the_ribbon_and_gauge(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)

    def at(width):
        pg.evaluate("(w) => { document.getElementById('batted-balls').style.width = w + 'px'; }", width)
        pg.wait_for_timeout(100)
        body = pg.evaluate("document.querySelector('#batted-balls [data-bbc=body]').getBoundingClientRect().width")
        return body, c.locator("figure.bbc-fp").bounding_box(), c.locator(".bbc-col").bounding_box()

    body, fp, col = at(540)
    assert body < 520 and fp["y"] + fp["height"] <= col["y"] + 1, (body, fp, col)        # stacked: the map on top
    body, fp, col = at(600)
    assert body >= 520 and fp["x"] + fp["width"] <= col["x"] + 1, (body, fp, col)        # side by side


def test_a_typical_hitters_map_shows_both_red_and_blue_and_no_green(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    cells = _rgb(pg, "#batted-balls svg rect.bbc-wash")
    assert cells
    red = [s for s in cells if s["rgb"][0] > s["rgb"][2] + 25]
    blue = [s for s in cells if s["rgb"][2] > s["rgb"][0] + 25]
    assert len(red) >= 5 and len(blue) >= 5, (len(red), len(blue))
    assert not [s for s in cells if s["rgb"][1] > s["rgb"][0] + 8 and s["rgb"][1] > s["rgb"][2] + 8]


# --- review round 2: contrast, barrels at the low end, the legend's words, the gauge tooltip, the even band


def _with_payload(pg, change):
    """Serve the card's real payload through ``change`` (a function of the parsed JSON)."""
    import json as _json

    def handle(route):
        r = route.fetch()
        d = r.json()
        change(d)
        route.fulfill(status=200, content_type="application/json", body=_json.dumps(d))
    pg.route(ROUTE, handle)


CONTRAST = """() => {
  function rgb(c) { const x = document.createElement('canvas').getContext('2d'); x.fillStyle = '#000'; x.fillStyle = c; x.fillRect(0, 0, 1, 1);
    const d = x.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; }
  function lum(c) { return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2]); }
  function ch(v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }
  function ratio(a, b) { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
  function over(top, base) { const a = top[3]; return [0, 1, 2].map(i => top[i] * a + base[i] * (1 - a)); }
  const root = document.getElementById('batted-balls'), panel = rgb(getComputedStyle(root).backgroundColor);
  const out = [];
  const labs = [...root.querySelectorAll('svg text.bbc-seglab')], segs = [...root.querySelectorAll('svg rect.bbc-seg')];
  labs.forEach(t => {
    const tb = t.getBBox(), cx = tb.x + tb.width / 2;
    const seg = segs.find(r => { const b = r.getBBox(); return cx >= b.x && cx <= b.x + b.width; });
    out.push({what: t.textContent, ratio: ratio(rgb(getComputedStyle(t).fill), over(rgb(getComputedStyle(seg).fill), panel)), t: seg.style.getPropertyValue('--t')});
  });
  root.querySelectorAll('.bbc-q, .bbc-n, .bbc-legend, .bbc-nums summary, .bbc-dl dt, .bbc-dl dd, .bbc-dl dd small, svg text:not(.bbc-seglab)').forEach(e => {
    out.push({what: 'text', cls: e.getAttribute('class') || e.tagName, ratio: ratio(rgb(getComputedStyle(e).color === 'rgba(0, 0, 0, 0)' || e instanceof SVGElement
      ? getComputedStyle(e).fill : getComputedStyle(e).color), panel)});
  });
  const chip = root.querySelector('.bbc-chip');
  if (chip) { out.push({what: 'chip', ratio: ratio(rgb(getComputedStyle(chip).color), over(rgb(getComputedStyle(chip).backgroundColor), panel))}); }
  return out; }"""


SWEEP = [round(0.05 * i, 2) for i in range(21)] + [None]                        # the whole tint scale, then the untinted slates


@pytest.mark.parametrize("tint", SWEEP)
def test_every_label_and_text_on_the_card_reads_at_4_5_to_1_or_better_across_the_whole_tint_scale(ctx, base_url, tint):
    """The label colour checked is the one the card's script picked, against its own segment's computed colour; the headline
    phrase sweeps with it (tone = tint), and the chip, legend, count and disclosure text are checked against the panel."""
    pg = ctx.new_page()
    pg.errors = []

    def change(d):
        if d.get("mix"):
            for k in ("gb", "ld", "fb", "pu"):
                d["mix"]["tint"][k] = tint
            d["mix"]["shares"] = {"gb": 30.0, "ld": 25.0, "fb": 25.0, "pu": 20.0}       # every kind wide enough for its label
            if tint is not None and d["headline"].get("quality"):
                d["headline"]["tone"] = round(tint * 100)
    _with_payload(pg, change)
    pg.goto(f"{base_url}/player/100", wait_until="domcontentloaded")
    c = card(pg)
    c.locator("summary").click()
    pairs = pg.evaluate(CONTRAST)
    labels = [p for p in pairs if p["what"] not in ("chip", "text")]
    assert len(labels) == 4 and any(p["what"] == "chip" for p in pairs) and len([p for p in pairs if p["what"] == "text"]) >= 6
    assert all(p["ratio"] >= 4.5 for p in pairs), [p for p in pairs if p["ratio"] < 4.5]


@pytest.mark.parametrize("value,expect_bar,word", [(0.0, False, "no barrels"), (0.6, False, "barrels under 1%"), (6.0, True, "barrels")])
def test_a_barrel_rate_of_zero_or_under_one_percent_is_said_not_drawn_as_a_sliver(ctx, base_url, value, expect_bar, word):
    pg = ctx.new_page()
    pg.errors = []

    def change(d):
        if d.get("mix") and d["mix"].get("barrel"):
            d["mix"]["barrel"]["value"] = value
    _with_payload(pg, change)
    pg.goto(f"{base_url}/player/100", wait_until="domcontentloaded")
    c = card(pg)
    assert (c.locator("svg rect.bbc-barrel").count() == 1) is expect_bar
    assert word in c.locator("svg text").evaluate_all("els => els.map(e => e.textContent)")
    assert c.locator("svg line.bbc-brltick").count() == 1                            # the league's tick is always there


def test_the_legend_says_red_is_better_and_what_the_barrel_strip_and_its_tick_are(ctx, base_url):
    for pid in (100, 101):
        pg = open_page(ctx, base_url, pid)
        c = card(pg)
        ribbon = [x for x in c.locator(".bbc-legend").inner_text().split(". ") if x.startswith("Ribbon:")][0]
        assert "red barrels (tick: the league)" in ribbon and ";" not in ribbon and len(ribbon) <= 110, ribbon
        assert ("softer hits allowed" in ribbon) is (pid == 101) and "for a pitcher" not in ribbon


def test_the_gauge_tooltip_covers_none_of_the_gauges_words(ctx, base_url):
    for pid in (100,):
        pg = open_page(ctx, base_url, pid)
        c = card(pg)
        for sel in ("svg circle.bbc-ring", "svg circle.bbc-dot"):
            m = c.locator(sel)
            m.scroll_into_view_if_needed()
            b = m.bounding_box()
            pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
            boxes = pg.evaluate("""() => { const r = e => { const b = e.getBoundingClientRect(); return {x: b.x, y: b.y, w: b.width, h: b.height}; };
              const g = document.querySelector('#batted-balls svg.bbc-gauge');
              return {tip: r(document.querySelector('#batted-balls .bbc-tip')),
                      words: [...g.querySelectorAll('text')].map(t => Object.assign(r(t), {word: t.textContent}))}; }""")
            tip = boxes["tip"]
            assert {w["word"] for w in boxes["words"]} >= {"results", "contact quality", "behind", "ahead"}
            for w in boxes["words"]:
                apart = tip["x"] + tip["w"] <= w["x"] or w["x"] + w["w"] <= tip["x"] or tip["y"] + tip["h"] <= w["y"] or w["y"] + w["h"] <= tip["y"]
                assert apart, (pid, sel, w["word"], tip, w)


def test_the_dots_tooltip_names_the_standing_only_outside_the_even_band(ctx, base_url):
    tips = {}
    for pid in (100, 101):
        for season in ("2033", "2032"):
            d = ctx.request.get(f"{base_url}/api/player/{pid}/batted-balls?season={season}").json()
            if d.get("results"):
                tips[(pid, season)] = (d["results"]["kind"], d["results"]["tip"])
    even = [t for k, t in tips.values() if k == "even"]
    outside = [t for k, t in tips.values() if k != "even"]
    assert even and outside, tips
    assert all("further" not in t.lower() for t in even) and all("further " in t.lower() and " than " in t.lower() for t in outside)
    assert set(even).isdisjoint(outside)
    # and the card puts exactly that string on the dot
    (pid, season), (kind, tip) = next(iter(tips.items()))
    pg = open_page(ctx, base_url, pid)
    c = card(pg)
    if season != "2033":
        c.locator("[data-bbc=season]").select_option(season)
        pg.wait_for_function("(s) => document.querySelector('#batted-balls [data-bbc=season]').value === s", arg=season)
        pg.wait_for_function("() => !document.getElementById('batted-balls').hasAttribute('aria-busy')")
    assert c.locator("svg circle.bbc-dot").get_attribute("data-tip") == tip


# --- review round 2 (card 3): thin league cells, the space kept while the card loads


def test_a_cell_where_the_league_has_too_few_balls_says_so(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    tips = c.locator("figure.bbc-fp svg rect.bbc-cell").evaluate_all("els => els.map(e => e.getAttribute('data-tip'))")
    thin = [t for t in tips if "too few league balls here" in t]
    assert thin and not [t for t in tips if "0.0% of the league" in t]


def test_the_card_keeps_its_space_while_it_loads_and_gives_it_back_when_there_is_nothing(ctx, base_url):
    import time
    pg = ctx.new_page()
    pg.errors = []
    seen = {}

    def slow(route):
        time.sleep(0.8)
        route.continue_()
    pg.route(ROUTE, slow)
    pg.goto(f"{base_url}/player/100", wait_until="domcontentloaded")
    pg.wait_for_selector("#batted-balls.bbc-wait")
    seen["waiting"] = pg.evaluate("document.getElementById('batted-balls').getBoundingClientRect().height")
    card(pg)
    assert seen["waiting"] >= 300 and pg.locator("#batted-balls.bbc-wait").count() == 0
    pg2 = ctx.new_page()
    pg2.route(ROUTE, lambda route: route.fulfill(status=200, content_type="application/json", body='{"show": false}'))
    pg2.goto(f"{base_url}/player/100", wait_until="domcontentloaded")
    pg2.wait_for_function("() => document.getElementById('batted-balls').hidden && !document.getElementById('batted-balls').classList.contains('bbc-wait')")
