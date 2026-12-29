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
    HITTER, JUST_ENOUGH, ONE_SHORT, PITCHER, ROUTE, _payload, base_url, browser, hover_chart, open_panel, page, tip_text, title)

pytestmark = pytest.mark.real_web


def _starter_reply(*, x="bf", n=60):
    """n points, one per batter faced, 24 to a start, one start every five days: 24 points share each date."""
    values = [round(0.30 + 0.002 * (i % 9), 4) for i in range(n)]
    reply = _payload(values=values, form="steady", text="Steady", unit="BF")
    reply["points"] = [{"pa": 100 + i, "d": f"2034-05-{1 + 5 * (i // 24):02d}", "v": v} for i, v in enumerate(values)]
    if x is not None:
        reply["x"] = x
    reply["window_hint"] = "Greyed out: a window opens 30 batters after its size."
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
    the server's default stat (wOBA) in the window they chose, and the memory is left exactly as it was."""
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    ctx.add_init_script("if (!localStorage.getItem('statspp.recentForm')) localStorage.setItem('statspp.recentForm', "
                        f"JSON.stringify({{window: 50, stat: '{gone}'}}))")
    pg = ctx.new_page()
    asked = []
    pg.on("request", lambda r: asked.append(r.url) if "recent-form" in r.url else None)
    pg.route(ROUTE, lambda route: route.fulfill(status=400, content_type="application/json", body="{}")
             if "stat=" + gone in route.request.url else route.continue_())
    open_panel(pg, base_url, PITCHER)
    assert [u.split("?", 1)[1] for u in asked] == [f"window=50&stat={gone}", "window=50"]    # then no stat: the server picks its own default
    assert title(pg) == "50 BF Rolling wOBA"
    assert json.loads(pg.evaluate("localStorage.getItem('statspp.recentForm')")) == {"window": 50, "stat": gone}
    ctx.close()


def test_the_hint_under_a_greyed_window_is_the_one_the_reply_carries(page, base_url):
    reply = _starter_reply()
    reply["windows"][3] = {"n": 200, "available": False, "points": 0, "reason": "needs 10 more BF"}
    _show(page, base_url, reply)
    page.click("#recent-form [data-rf=win-btn]")
    assert page.inner_text("#rf-why") == "Greyed out: a window opens 30 batters after its size."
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


# --- review round 1 (#183 minors and #184)


def test_hovering_a_greyed_window_moves_nothing_in_the_strip(page, base_url):
    """The line under the strip changes with the window under the pointer. It must not widen or move the menu: the windows
    under the cursor stay exactly where they were (a greyed 200 and an offered 100, a real pitcher with 220 batters faced)."""
    open_panel(page, base_url, PITCHER)
    page.click("#recent-form [data-rf=win-btn]")

    def geometry():
        return page.evaluate("""() => ({
            segs: [...document.querySelectorAll('#recent-form [data-rf=menu] .rf-seg')].map(e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }),
            menu: (() => { const r = document.querySelector('#recent-form [data-rf=menu]').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })(),
            why: document.querySelector('#rf-why').textContent })""")

    before = geometry()
    page.hover("#recent-form [data-window='200']", force=True)
    on_greyed = geometry()
    page.hover("#recent-form [data-window='100']")
    on_offered = geometry()
    assert on_greyed["why"] != before["why"] and on_offered["why"] == before["why"]       # the line really did change
    for g in (on_greyed, on_offered):
        assert g["segs"] == before["segs"] and g["menu"][0] == before["menu"][0] and g["menu"][2] == before["menu"][2]


def test_a_pitcher_one_batter_short_of_a_window_has_it_greyed_and_one_with_enough_has_it_open(page, base_url):
    for pid, offered, reason in ((ONE_SHORT, False, "needs 1 more BF"), (JUST_ENOUGH, True, None)):       # 54 and 55 batters faced: 25 + 29, 25 + 30
        open_panel(page, base_url, pid)
        page.click("#recent-form [data-rf=win-btn]")
        seg = "#recent-form [data-rf=menu] [data-window='25']"
        assert (page.get_attribute(seg, "aria-disabled") is None) is offered
        assert page.get_attribute(seg, "title") == reason
        page.keyboard.press("Escape")


def test_a_fip_window_with_too_few_outs_is_a_gap_in_the_line_and_has_no_value(page, base_url):
    reply = _payload(stat="fip", label="FIP", fmt="era", hib=False, earlier=4.2, band=0.8, unit="BF", league=4.42,
                     values=[4.0 + 0.05 * (i % 5) for i in range(30)], form=None, text="Too few outs in this window to work out FIP")
    reply["x"] = "bf"
    for i in range(20, 30):                                                          # the last ten windows hold too few outs
        reply["points"][i]["v"] = None
    reply["current"] = None
    reply["cards"] = [{"key": "fip", "value": None, "format": "era", "points": []}]
    _show(page, base_url, reply)
    d = page.get_attribute("#recent-form .rf-trend", "d")
    assert d.count("M") == 1 and d.count("L") == 19                                  # the 20 windows with a value, ending where the gap starts
    assert page.locator("#recent-form [data-rf=chart] circle.rf-dot").count() == 0   # no "now" dot: now has no value
    summary = " ".join(page.inner_text("#recent-form .rf-sum").split())
    assert summary.startswith("\u2013 now") and "Too few outs in this window to work out FIP" in summary
    box = hover_chart(page, 0.999)                                                   # on the gap: nothing is shown for a point with no value
    assert "FIP: 4." in tip_text(page)                                               # the nearest window that has one
    page.click("#recent-form [data-rf=stat-btn]")
    assert page.inner_text("#recent-form [data-rf=menu] .rf-c-val") == "\u2013"


def test_a_gap_in_the_middle_of_the_line_breaks_it_in_two(page, base_url):
    values = [4.0 + 0.05 * (i % 5) for i in range(30)]
    reply = _payload(stat="fip", label="FIP", fmt="era", hib=False, earlier=4.2, band=0.8, unit="BF", league=4.42,
                     values=values, form="steady", text="Steady")
    reply["x"] = "bf"
    for i in (10, 11, 12):
        reply["points"][i]["v"] = None
    _show(page, base_url, reply)
    d = page.get_attribute("#recent-form .rf-trend", "d")
    assert d.count("M") == 2 and d.count("L") == 25
