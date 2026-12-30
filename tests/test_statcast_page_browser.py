"""tests/test_statcast_page_browser.py: what the Statcast tab does in a real browser (#145 Statcast slice 2).

The same fixture league and loopback server as the card's browser tests (player 100 a hitter, 101 a pitcher; 2033 has over 700 balls for each, so
it is drawn as counts per bin, and 2031 has fewer, so it is drawn as a dot per ball). Playwright is not a project dependency: skipped where it,
or its Chromium, is not installed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_batted_ball_card_browser import base_url, browser, card, ctx, open_page  # noqa: E402,F401  (fixtures and helpers)

pytestmark = pytest.mark.real_web

OUTCOMES = ("s", "d", "t", "h", "o", "f")


def payload(ctx, base_url, pid, season):
    return ctx.request.get(f"{base_url}/api/player/{pid}/batted-balls?season={season}").json()


def pick_season(pg, season):
    pg.locator("#batted-balls [data-bbc=season]").select_option(str(season))
    pg.wait_for_function("(s) => document.querySelector('#batted-balls [data-bbc=season]').value === s && !document.getElementById('batted-balls').hasAttribute('aria-busy')", arg=str(season))
    pg.wait_for_selector("#batted-balls svg.sc-map")


def chip(pg, o):
    return pg.locator(f'#batted-balls .sc-chip[data-o="{o}"]')


def off_dots(pg):
    return pg.locator("#batted-balls svg.sc-map circle.sc-dot.off").count()


def test_a_season_under_the_cap_is_a_dot_per_ball_and_over_it_counts_per_bin(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    big = payload(ctx, base_url, 100, 2033)["statcast"]
    assert big["balls"] is None and big["cells"]
    assert pg.locator("#batted-balls svg.sc-map circle.sc-dot").count() == 0 and pg.locator("#batted-balls svg.sc-map path.sc-cell").count() == len(big["cells"])
    pick_season(pg, 2031)
    small = payload(ctx, base_url, 100, 2031)["statcast"]
    assert pg.locator("#batted-balls svg.sc-map circle.sc-dot").count() == len(small["balls"]) and pg.locator("#batted-balls svg.sc-map path.sc-cell").count() == 0
    assert pg.errors == []


def test_the_map_is_six_class_regions_a_figure_with_a_text_summary_and_the_three_words_outside_the_disc(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    fig = c.locator("figure.sc-fig")
    assert fig.get_attribute("role") == "img" and "kind of contact" in fig.get_attribute("aria-label") and "exit velocity and launch angle" in fig.get_attribute("aria-label")
    assert c.locator("svg.sc-map .sc-region").count() == 6
    names = c.locator("svg.sc-map .sc-region").evaluate_all("els => els.map(e => e.getAttribute('data-tip'))")
    assert [n.split(":")[0] for n in names] == ["Barrel", "Solid contact", "Flares and burners", "Topped", "Under", "Weak"]
    m = pg.evaluate("""() => { const svg = document.querySelector('#batted-balls svg.sc-map');
      const regions = [...svg.querySelectorAll('.sc-region')].map(e => e.getBoundingClientRect());
      const union = {l: Math.min(...regions.map(r => r.left)), r: Math.max(...regions.map(r => r.right)), t: Math.min(...regions.map(r => r.top)), b: Math.max(...regions.map(r => r.bottom))};
      return {union, words: [...svg.querySelectorAll('text')].map(t => { const r = t.getBoundingClientRect(); return {w: t.textContent, l: r.left, r: r.right, t: r.top, b: r.bottom}; })}; }""")
    assert [w["w"] for w in m["words"]] == ["in the air", "on the ground", "120 mph"]
    u = m["union"]
    for w in m["words"]:
        assert w["b"] <= u["t"] + 0.5 or w["t"] >= u["b"] - 0.5 or w["l"] >= u["r"] - 0.5, (w, u)        # no word over a class colour


def test_the_key_lists_the_results_he_has_all_pressed_with_counts_and_no_show_all_yet(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pick_season(pg, 2031)
    tally = payload(ctx, base_url, 100, 2031)["statcast"]["tally"]
    chips = c.locator(".sc-okey .sc-chip[data-o]")
    assert [chips.nth(i).get_attribute("data-o") for i in range(chips.count())] == [o for o in OUTCOMES if o in tally]
    for i in range(chips.count()):
        k = chips.nth(i)
        assert k.get_attribute("aria-pressed") == "true" and k.evaluate("e => e.tagName") == "BUTTON"
        assert k.locator(".sc-chip-n").text_content() == str(tally[k.get_attribute("data-o")])
    assert c.locator(".sc-all").is_hidden() and off_dots(pg) == 0


def test_pressing_a_result_greys_its_dots_and_pressing_it_again_brings_them_back(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pick_season(pg, 2031)
    tally = payload(ctx, base_url, 100, 2031)["statcast"]["tally"]
    chip(pg, "o").click()
    assert chip(pg, "o").get_attribute("aria-pressed") == "false" and off_dots(pg) == tally["o"]
    off = pg.locator("#batted-balls svg.sc-map circle.sc-dot.off")
    assert off.evaluate_all("els => els.every(e => !e.hasAttribute('data-tip'))")                  # a greyed dot has no tooltip
    assert pg.locator("#batted-balls svg.sc-map circle.sc-dot:not(.off)[data-tip]").count() == sum(tally.values()) - tally["o"]
    assert c.locator(".sc-all").is_visible() and "Showing" in c.locator(".sc-live").text_content()
    chip(pg, "o").click()
    assert chip(pg, "o").get_attribute("aria-pressed") == "true" and off_dots(pg) == 0 and c.locator(".sc-all").is_hidden() and c.locator(".sc-live").text_content() == ""


def test_with_only_one_result_selected_only_its_dots_are_drawn_and_show_all_reselects_everything(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pick_season(pg, 2031)
    tally = payload(ctx, base_url, 100, 2031)["statcast"]["tally"]
    keep = "h" if "h" in tally else "s"
    for o in tally:
        if o != keep:
            chip(pg, o).click()
    assert pg.locator("#batted-balls svg.sc-map circle.sc-dot:not(.off)").count() == tally[keep]
    assert c.locator(".sc-live").text_content() == f"Showing {tally[keep]} of {sum(tally.values())} balls."
    c.locator(".sc-all").click()
    assert off_dots(pg) == 0 and all(chip(pg, o).get_attribute("aria-pressed") == "true" for o in tally) and c.locator(".sc-all").is_hidden()


def test_the_key_works_from_the_keyboard_with_space_and_enter(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    pick_season(pg, 2031)
    chip(pg, "o").focus()
    pg.keyboard.press("Space")
    assert chip(pg, "o").get_attribute("aria-pressed") == "false"
    pg.keyboard.press("Enter")
    assert chip(pg, "o").get_attribute("aria-pressed") == "true"
    pg.keyboard.press("Tab")
    assert pg.evaluate("!!document.activeElement.closest('#batted-balls')"), "Tab moves on inside the card"


def test_over_the_cap_a_press_shades_the_bins_by_the_selected_results_only(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    sc = payload(ctx, base_url, 100, 2033)["statcast"]
    total = sum(sc["tally"].values())

    def shade():
        return pg.evaluate("() => [...document.querySelectorAll('#batted-balls svg.sc-map path.sc-cell')].map(e => parseFloat(e.style.fillOpacity || 0))")
    before = shade()
    assert len(before) == len(sc["cells"]) and max(before) > 0.5
    chip(pg, "o").click()
    after = shade()
    assert after != before and c.locator(".sc-live").text_content() == f"Showing {total - sc['tally']['o']} of {total} balls."
    empty = [i for i, cell in enumerate(sc["cells"]) if sum(cell[2:6]) + cell[7] == 0]      # bins that held only outs have nothing to show now
    assert empty and all(after[i] == 0 for i in empty)
    tip = pg.locator("#batted-balls svg.sc-map path.sc-cell[data-tip]").first.get_attribute("data-tip")
    assert "outs" not in tip
    assert pg.errors == []


def test_a_dots_tooltip_has_the_result_exit_velocity_angle_date_and_class(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pick_season(pg, 2031)
    dot = c.locator("svg.sc-map circle.sc-dot.o-s").first
    dot.scroll_into_view_if_needed()
    b = dot.bounding_box()
    pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    tip = c.locator(".bbc-tip")
    pg.wait_for_function("() => !document.querySelector('#batted-balls .bbc-tip').hidden")
    text = tip.inner_text()
    assert text.startswith("Single:") and " mph at " in text and " degrees, " in text and any(m in text for m in ("Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct"))
    assert any(n in text for n in ("Barrel.", "Solid contact.", "Flares and burners.", "Topped.", "Under.", "Weak."))


def test_a_pitchers_dots_say_allowed_and_he_has_no_gauge_and_no_chip(ctx, base_url):
    pg = open_page(ctx, base_url, 101)
    c = card(pg)
    pick_season(pg, 2031)
    dot = c.locator("svg.sc-map circle.sc-dot.o-s").first
    dot.scroll_into_view_if_needed()
    b = dot.bounding_box()
    pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    pg.wait_for_function("() => !document.querySelector('#batted-balls .bbc-tip').hidden")
    assert c.locator(".bbc-tip").inner_text().startswith("Single allowed:")
    assert c.locator("svg.bbc-gauge").count() == 0 and c.locator(".bbc-chip").count() == 0
    assert "lucky" not in c.inner_text().lower() and c.locator(".sc-ckey li").count() == 6


def test_the_class_key_has_his_share_as_a_bar_and_a_tick_at_the_leagues_on_one_scale(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    classes = payload(ctx, base_url, 100, 2033)["statcast"]["classes"]
    rows = c.locator(".sc-ckey li")
    assert rows.count() == 6
    for i, cl in enumerate(classes):
        r = rows.nth(i)
        assert r.locator(".sc-cn").text_content() == cl["name"] and r.locator(".sc-lgtick").count() == 1
        fill = float(r.locator(".sc-fill").evaluate("e => e.style.width").rstrip("%"))
        tick = float(r.locator(".sc-lgtick").evaluate("e => e.style.left").rstrip("%"))
        if cl["share"] > 0:
            assert tick / fill == pytest.approx(cl["lg"] / cl["share"], rel=0.02)
        assert max(fill, tick) <= 100.01
        assert r.get_attribute("data-tip") and cl["name"] in r.get_attribute("data-tip") and "league" in r.get_attribute("data-tip")


def test_a_new_season_remounts_in_place_and_every_result_is_selected_again(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pick_season(pg, 2031)
    chip(pg, "o").click()
    pg.evaluate("window.__stay = 1")
    pick_season(pg, 2032)
    assert pg.evaluate("window.__stay") == 1 and pg.url.endswith("/player/100/statcast")
    assert all(c.locator(".sc-okey .sc-chip[data-o]").nth(i).get_attribute("aria-pressed") == "true" for i in range(c.locator(".sc-okey .sc-chip[data-o]").count()))
    assert c.locator(".sc-all").is_hidden()


def test_the_text_of_the_new_parts_is_4_5_to_1_or_better_on_what_it_sits_on(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    chip(pg, "o").click()
    pg.wait_for_selector("#batted-balls .sc-all:not([hidden])")
    worst = pg.evaluate("""() => {
      const parse = s => { const m = s.match(/(rgba?|color)\\((?:srgb )?([^)]+)\\)/); const p = m[2].split(/[ ,/]+/).map(parseFloat); const k = m[1] === 'color' ? 255 : 1;
        return {r: p[0] * k, g: p[1] * k, b: p[2] * k, a: p.length > 3 ? p[3] : 1}; };
      const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
      const bg = el => { for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c.a > 0.99) return c; } return {r: 26, g: 26, b: 46, a: 1}; };
      const out = [];
      for (const e of document.querySelectorAll('#batted-balls .sc-chip, #batted-balls .sc-cn, #batted-balls .sc-cv, #batted-balls .sc-live, #batted-balls .sc-chip-n, #batted-balls .sc-chip-name')) {
        const f = parse(getComputedStyle(e).color), b = bg(e), l1 = lum(f), l2 = lum(b);
        out.push({cls: e.className, ratio: (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05), pressed: e.getAttribute('aria-pressed')});
      }
      return out; }""")
    assert worst and all(w["ratio"] >= 4.5 for w in worst), [w for w in worst if w["ratio"] < 4.5]


def test_at_390_px_the_card_stacks_inside_itself_and_the_tab_bar_scrolls_inside_itself_with_statcast_in_view(ctx, base_url):
    pg = open_page(ctx, base_url, 100, width=390)
    c = card(pg)
    pg.wait_for_timeout(300)
    m = pg.evaluate("""() => { const root = document.getElementById('batted-balls'), r = e => e.getBoundingClientRect();
      const bar = document.querySelector('.tab-bar-scroll'), cur = bar.querySelector('.tab.active'), rb = r(root), rbar = r(bar), rc = r(cur);
      const inside = [...root.querySelectorAll('svg.sc-map, .sc-okey, .sc-ckey, .bbc-fig')].every(e => r(e).right <= rb.right + 1 && r(e).left >= rb.left - 1);
      return {cardOverflow: root.scrollWidth - root.clientWidth, inside, barOverflowX: getComputedStyle(bar).overflowX, barClient: bar.clientWidth, barScroll: bar.scrollWidth,
              barScrollLeft: bar.scrollLeft, vw: window.innerWidth, curInView: rc.left >= rbar.left - 1 && rc.right <= rbar.right + 1,
              curCentre: (rc.left + rc.right) / 2, barCentre: (rbar.left + rbar.right) / 2, curLabel: cur.textContent}; }""")
    assert m["cardOverflow"] <= 1 and m["inside"] and m["barOverflowX"] == "auto", m
    assert m["barClient"] <= m["vw"], m                              # the bar is no wider than the window ...
    assert m["barScroll"] > m["barClient"], m                        # ... and its tabs overflow it, so it scrolls inside itself
    assert m["curLabel"] == "Statcast" and m["curInView"] and m["barScrollLeft"] > 0, m      # the current tab was scrolled into view in the bar
    assert abs(m["curCentre"] - m["barCentre"]) <= 2, m                                       # and centred in it (it can be: tabs are on both sides)
    pg.evaluate("document.querySelector('.tab-bar-scroll').scrollLeft = 3")                   # a resize does not undo what the user does with the bar
    pg.set_viewport_size({"width": 400, "height": 800})
    pg.wait_for_timeout(300)
    assert pg.evaluate("document.querySelector('.tab-bar-scroll').scrollLeft") == 3
    assert pg.errors == []


def test_a_tab_has_a_focus_ring_inside_the_bar_so_the_bars_scrolling_does_not_clip_it(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    pg.locator(".tab-bar-scroll a.tab", has_text="Overview").focus()
    pg.keyboard.press("Tab")
    st = pg.evaluate("() => { const e = document.activeElement, s = getComputedStyle(e); return {tab: e.classList.contains('tab'), offset: s.outlineOffset, width: s.outlineWidth, style: s.outlineStyle}; }")
    assert st["tab"] and st["offset"] == "-2px" and st["style"] == "solid" and st["width"] == "2px", st


def test_the_result_key_keeps_the_focus_when_show_all_hides_itself(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pick_season(pg, 2031)
    chip(pg, "o").click()
    c.locator(".sc-all").focus()
    pg.keyboard.press("Enter")
    assert c.locator(".sc-all").is_hidden()
    first = pg.evaluate("document.querySelector('#batted-balls .sc-chip[data-o]').getAttribute('data-o')")
    active = pg.evaluate("() => { const e = document.activeElement; return {tag: e.tagName, chip: e.classList.contains('sc-chip'), inKey: !!e.closest('.sc-okey'), o: e.getAttribute('data-o')}; }")
    assert active == {"tag": "BUTTON", "chip": True, "inKey": True, "o": first}, (active, first)          # the FIRST result button, not the body
    pg.keyboard.press("Space")                                                        # and it is still operable from there
    assert pg.locator('#batted-balls .sc-chip[aria-pressed="false"]').count() == 1


def test_the_class_key_has_the_leagues_share_in_text_for_a_screen_reader(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    classes = payload(ctx, base_url, 100, 2033)["statcast"]["classes"]
    rows = c.locator(".sc-ckey li")
    for i, cl in enumerate(classes):
        sr = rows.nth(i).locator(".bbc-sr")
        assert sr.count() == 1 and sr.text_content().startswith("league ")
        want = f"{100 * cl['lg']:.1f}%" if cl["lg"] < 0.1 else f"{int(100 * cl['lg'] + 0.5)}%"       # the script rounds half up
        assert sr.text_content() == "league " + want
        box = sr.bounding_box()
        assert box is None or (box["width"] <= 1.5 and box["height"] <= 1.5)          # visually hidden


def test_a_hidden_show_all_is_not_displayed_whatever_the_order_of_the_stylesheets(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    assert pg.evaluate("getComputedStyle(document.querySelector('#batted-balls .sc-all')).display") == "none"


def test_the_teaser_holds_its_height_so_percentile_rankings_does_not_jump_and_the_tab_and_teaser_agree(ctx, base_url):
    pg = ctx.new_page()
    held: list = []
    pg.route("**/api/player/100/batted-balls*", lambda route: held.append(route))          # the reply is held until the test lets it go
    pg.goto(f"{base_url}/player/100", wait_until="domcontentloaded")
    pg.wait_for_selector("#sc-teaser.sc-wait", state="attached")
    pg.wait_for_selector("#recent-form:not([hidden]) svg", state="attached")          # the other panels have settled: only the teaser is pending
    pg.wait_for_timeout(300)
    h0 = pg.evaluate("document.getElementById('sc-teaser').getBoundingClientRect().height")
    top0 = pg.evaluate("[...document.querySelectorAll('h2')].find(h => h.textContent.includes('Percentile Rankings')).getBoundingClientRect().top + window.scrollY")
    assert h0 >= 40, h0
    pg.wait_for_function("() => true")
    assert held, "the teaser asked for its reply"
    held[0].continue_()
    pg.wait_for_selector("#sc-teaser:not(.sc-wait)")
    top1 = pg.evaluate("[...document.querySelectorAll('h2')].find(h => h.textContent.includes('Percentile Rankings')).getBoundingClientRect().top + window.scrollY")
    assert abs(top1 - top0) <= 4, (top0, top1)
    # a player under 50 batted balls has the tab (the gate is any batted-ball row) and the teaser says so, not nothing
    pg2 = ctx.new_page()
    pg2.goto(f"{base_url}/player/200", wait_until="domcontentloaded")
    pg2.wait_for_selector("#sc-teaser:not(.sc-wait):not([hidden])")
    assert "Too few batted balls" in pg2.locator("#sc-teaser").inner_text() and pg2.locator(".tab-bar a.tab", has_text="Statcast").count() == 1
    # a failed reply gives the height back (nothing is shown, the tab is one click away)
    pg3 = ctx.new_page()
    pg3.route("**/api/player/100/batted-balls*", lambda route: route.fulfill(status=500, body="{}"))
    pg3.goto(f"{base_url}/player/100", wait_until="domcontentloaded")
    pg3.wait_for_selector("#sc-teaser[hidden]", state="attached")
    assert pg3.locator("#sc-teaser").is_hidden() and pg3.locator(".tab-bar a.tab", has_text="Statcast").count() == 1


def test_a_missing_date_leaves_the_date_out_of_the_tooltip(ctx, base_url):
    pg = ctx.new_page()
    pg.errors = []

    def nodate(route):
        import json as _json
        resp = route.fetch()
        d = _json.loads(resp.body())
        if d.get("statcast") and d["statcast"].get("balls"):
            for b in d["statcast"]["balls"]:
                b[3] = 0
        route.fulfill(response=resp, body=_json.dumps(d))
    pg.route("**/api/player/100/batted-balls?season=2031", nodate)
    pg.goto(f"{base_url}/player/100/statcast", wait_until="domcontentloaded")
    pg.wait_for_selector("#batted-balls svg.sc-map")
    pick_season(pg, 2031)
    tips = pg.locator("#batted-balls svg.sc-map circle.sc-dot").evaluate_all("els => els.map(e => e.getAttribute('data-tip'))")
    assert tips and all(" degrees." in t and "undefined" not in t and "NaN" not in t for t in tips)


def test_the_player_page_keeps_recent_form_and_a_teaser_that_opens_the_statcast_tab(ctx, base_url):
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)) if "renderMyPicks" not in str(getattr(e, "stack", "")) else None)
    pg.goto(f"{base_url}/player/100", wait_until="domcontentloaded")
    pg.wait_for_selector("#sc-teaser:not([hidden])")
    t = pg.locator("#sc-teaser")
    assert any(p in t.inner_text() for p in ("hitter", "Hitter")) and "batted balls" in t.inner_text()
    assert pg.locator("#batted-balls").count() == 0 and pg.locator("#recent-form").count() == 1
    assert pg.locator(".tab-bar a.tab", has_text="Statcast").count() == 1
    t.locator("a").click()
    pg.wait_for_url("**/player/100/statcast")
    card(pg)
    assert pg.locator(".tab-bar a.tab.active").text_content() == "Statcast"
    pg.locator(".tab-bar a.tab", has_text="Overview").click()
    pg.wait_for_url("**/player/100?tab=overview")
    assert pg.locator(".tab-bar button.tab.active").text_content() == "Overview"
    assert pg.errors == []


def test_a_tab_link_from_the_statcast_page_opens_that_tab_on_the_player_page(ctx, base_url):
    pg = ctx.new_page()
    pg.goto(f"{base_url}/player/100?tab=stats", wait_until="domcontentloaded")
    pg.wait_for_selector(".tab-bar button.tab.active")
    assert pg.locator(".tab-bar button.tab.active").get_attribute("data-tab") == "stats"
    pg.goto(f"{base_url}/player/100?tab=nonsense%22%5D", wait_until="domcontentloaded")
    assert pg.locator(".tab-bar button.tab.active").get_attribute("data-tab") == "overview"


def test_the_bins_view_says_darker_means_more_balls_and_the_dots_view_does_not(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    assert "darker means more balls" in c.locator(".bbc-legend").inner_text()          # 2033 is over the cap: bins
    pick_season(pg, 2031)
    assert "darker" not in c.locator(".bbc-legend").inner_text()                       # 2031: a dot per ball


def test_every_dot_has_its_dark_outline_so_a_white_home_run_on_topped_is_read(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    c = card(pg)
    pick_season(pg, 2031)
    st = c.locator("svg.sc-map circle.sc-dot.o-h").first.evaluate("e => { const s = getComputedStyle(e); return {stroke: s.stroke, width: parseFloat(s.strokeWidth), fill: s.fill}; }")
    ink = pg.evaluate("getComputedStyle(document.querySelector('#batted-balls')).getPropertyValue('--sc-ink').trim()")
    assert ink == "#0b1020" and st["width"] >= 0.5 and "11, 16, 32" in st["stroke"].replace("rgb(", "").replace(")", "") and st["fill"] == "rgb(255, 255, 255)", st
