"""tests/test_recent_form_pitcher_browser.py: the chart of a pitcher's Recent form in a real browser (#145, pitcher axis).

A pitcher's points are placed by the count of batters faced, a hitter's by date. Replies are made up so the geometry is
checked against known numbers. Skipped where Playwright or Chromium is not installed (see test_recent_form_browser.py).
"""

from __future__ import annotations

import json
import re

import pytest

pytest.importorskip("playwright.sync_api")

from test_recent_form_browser import (  # noqa: E402,F401  (fixtures are used by name)
    HITTER, PITCHER, ROUTE, _payload, base_url, browser, hover_chart, open_panel, page, tip_text, title)

pytestmark = pytest.mark.real_web


def _starter_reply(*, x="bf", n=60):
    """n points, one per batter faced, 24 to a start, one start every five days: 24 points share each date."""
    values = [round(0.30 + 0.002 * (i % 9), 4) for i in range(n)]
    reply = _payload(values=values, form="steady", text="Steady", unit="BF")
    reply["points"] = [{"pa": 100 + i, "d": f"2034-05-{1 + 5 * (i // 24):02d}", "v": v} for i, v in enumerate(values)]
    if x is not None:
        reply["x"] = x
    reply["window_hint"] = "Greyed out: needs 30 more batters faced than its size."
    return reply


def _show(page, base_url, reply, pid=PITCHER):
    page.route(ROUTE, lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(reply)))
    open_panel(page, base_url, pid)


def _xs(page):
    d = page.get_attribute("#recent-form .rf-trend", "d")
    return [float(m) for m in re.findall(r"[ML]([-\d.]+) ", d)]


def test_a_pitchers_points_are_spread_by_batters_faced_even_when_a_start_shares_one_date(page, base_url):
    _show(page, base_url, _starter_reply())
    xs = _xs(page)
    assert len(xs) == 60 and all(b > a for a, b in zip(xs, xs[1:]))                  # no two share a position: no stalk
    steps = [round(b - a, 1) for a, b in zip(xs, xs[1:])]
    assert max(steps) - min(steps) <= 0.2                                             # one batter faced is one step, whatever the date


def test_a_reply_without_an_axis_is_placed_by_date_as_before(page, base_url):
    _show(page, base_url, _starter_reply(x=None), pid=HITTER)
    xs = _xs(page)
    assert len(xs) == 60 and len(set(xs)) == 3                                        # 24 points on a date share one x: the stalk a hitter's days avoid


def test_the_tooltip_of_a_pitcher_gives_the_date_of_the_last_batter_and_the_batters_faced_range(page, base_url):
    _show(page, base_url, _starter_reply())
    hover_chart(page, 0.999)
    assert tip_text(page) == "wOBA: .310 | Last BF: May 11th | BF 60\u2013159"       # the last point: the 100 batters faced ending on the 159th


@pytest.mark.parametrize("gone", ["gb_pct", "ops"])
def test_a_remembered_stat_the_pitcher_is_not_offered_falls_back_and_keeps_both_memories(browser, base_url, gone):
    """A reader who chose a window and a stat on a hitter's page: the pitcher's menu may not have that stat. The panel shows
    his stat (wOBA) in the window they chose, and the memory is left exactly as it was."""
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    ctx.add_init_script("if (!localStorage.getItem('statspp.recentForm')) localStorage.setItem('statspp.recentForm', "
                        f"JSON.stringify({{window: 50, stat: '{gone}'}}))")
    pg = ctx.new_page()
    asked = []
    pg.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    pg.route(ROUTE, lambda route: route.fulfill(status=400, content_type="application/json", body="{}")
             if "stat=" + gone in route.request.url else route.continue_())
    open_panel(pg, base_url, PITCHER)
    assert [re.search(r"window=(\d+)&stat=(\w+)", u).groups() for u in asked] == [("50", gone), ("50", "woba")]
    assert title(pg) == "50 BF Rolling wOBA against"
    assert json.loads(pg.evaluate("localStorage.getItem('statspp.recentForm')")) == {"window": 50, "stat": gone}
    ctx.close()


def test_the_hint_under_a_greyed_window_is_the_one_the_reply_carries(page, base_url):
    reply = _starter_reply()
    reply["windows"][3] = {"n": 200, "available": False, "points": 0, "reason": "needs 10 more BF"}
    _show(page, base_url, reply)
    page.click("#recent-form [data-rf=win-btn]")
    assert page.inner_text("#rf-why") == "Greyed out: needs 30 more batters faced than its size."
    assert title(page) == "100 BF Rolling wOBA"


def test_fip_reads_like_an_earned_run_average_with_two_decimals_everywhere(page, base_url):
    reply = _payload(stat="fip", label="FIP", fmt="era", hib=False, earlier=4.2, band=0.8, unit="BF", league=4.42,
                     values=[4.0 + 0.05 * (i % 9) for i in range(60)], form="steady", text="Steady")
    reply["x"] = "bf"
    reply["season_value"] = 4.31
    reply["cards"] = [{"key": "fip", "value": 4.2, "format": "era", "points": []}]
    _show(page, base_url, reply)
    summary = " ".join(page.inner_text("#recent-form .rf-sum").split())
    assert summary.startswith("4.25 now") and "4.31 season" in summary                  # the last point, 4.25, and the season
    ticks = page.eval_on_selector_all("#recent-form [data-rf=chart] text", "els => els.map(e => e.textContent)")
    assert any(re.fullmatch(r"\d\.\d{2}", t) for t in ticks)                       # the y axis ticks and the league label: 4.42
    assert "4.42" in ticks
    page.click("#recent-form [data-rf=stat-btn]")
    assert page.inner_text("#recent-form [data-rf=menu] .rf-c-val") == "4.20"
    hover_chart(page, 0.5)
    assert re.fullmatch(r"FIP: \d\.\d{2} \| Last BF: .* \| BF \d+–\d+", tip_text(page))


def test_a_pitchers_panel_names_the_stat_against_him_and_its_menu_has_the_six_cards(page, base_url):
    open_panel(page, base_url, PITCHER)
    assert title(page) == "100 BF Rolling wOBA against"
    assert page.text_content("#recent-form .rf-axtitle") == "wOBA against"
    hover_chart(page, 0.5)
    assert tip_text(page).startswith("wOBA against: ")
    page.click("#recent-form [data-rf=stat-btn]")
    cards = page.eval_on_selector_all("#recent-form [data-rf=menu] .rf-card .rf-c-name", "els => els.map(e => e.textContent)")
    assert cards == ["wOBA against", "xwOBA against", "K-BB%", "K%", "BB%"]           # no FIP: this league has no pitching lines
    groups = page.eval_on_selector_all("#recent-form [data-rf=menu] .rf-grp", "els => els.map(e => e.textContent)")
    assert groups == ["Results", "Expected", "Strikeouts and walks"]
    assert "Lower is better." in page.inner_text("#recent-form [data-rf=menu] .rf-card .rf-c-desc")
    assert "ops" not in page.inner_html("#recent-form [data-rf=menu]").lower()


def test_the_unit_is_spelled_out_in_the_tooltips_of_a_pitchers_title(page, base_url):
    open_panel(page, base_url, PITCHER)
    assert page.get_attribute("#recent-form .rf-fixed", "title") == "BF = batters faced"
    assert "batters faced" in page.get_attribute("#recent-form [data-rf=win-btn]", "aria-label")


def test_a_pitchers_longest_title_and_its_menus_fit_a_phone_exactly_390_px_wide(browser, base_url):
    ctx = browser.new_context(viewport={"width": 390, "height": 900})
    ctx.add_init_script("localStorage.setItem('statspp.recentForm', JSON.stringify({window: 200, stat: 'xwoba'}))")
    pg = ctx.new_page()
    open_panel(pg, base_url, PITCHER)
    assert title(pg) == "200 BF Rolling xwOBA against"
    fit = pg.evaluate("""() => { const h = document.querySelector('#recent-form h2'), t = document.querySelector('#rf-title');
        return {h: h.getBoundingClientRect().width, hs: h.scrollWidth, tw: t.getBoundingClientRect().width, ts: t.scrollWidth}; }""")
    assert fit["hs"] <= fit["h"] + 1 and fit["ts"] <= fit["tw"] + 1, fit                   # the title wraps, it is not clipped
    for btn in ("win-btn", "stat-btn"):
        pg.click(f"#recent-form [data-rf={btn}]")
        panel = pg.locator("#recent-form").bounding_box()
        menu = pg.locator("#recent-form [data-rf=menu]").bounding_box()
        assert menu["x"] >= panel["x"] - 0.5 and menu["x"] + menu["width"] <= panel["x"] + panel["width"] + 0.5, (btn, menu, panel)
        pg.keyboard.press("Escape")
    png = pg.screenshot(clip={"x": 0, "y": 0, "width": 390, "height": 300})
    assert int.from_bytes(png[16:20], "big") == 390                                      # the capture is exactly the phone's width
    ctx.close()
