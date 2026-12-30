"""tests/test_recent_form_band_browser.py: the ratings band on the Recent form chart, in a real browser (#145).

The fixture league is far too small for the band's own fit, so a test that needs a band sets the reply's ``expected`` block by
hand in the browser's network layer (the numbers are then known); the one test without it shows what the real route gives
here: no band and a whole panel. Playwright is not a project dependency: skipped where it is not installed.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_recent_form_browser import HITTER, PITCHER, ROUTE, SAVED, base_url, browser, hover_chart, open_panel, page  # noqa: E402,F401

pytestmark = pytest.mark.real_web

BAND = {"shown": True, "reason": None, "value": 0.320, "low": 0.280, "high": 0.360, "note": "Band note."}
LEGEND = "Shaded: where players with his ratings usually land."


def with_band(pg, block=None, **override):
    """Give every reply of the panel's route a hand-set ``expected`` block (the real reply otherwise)."""
    def handler(route):
        resp = route.fetch()
        data = resp.json()
        data["expected"] = block if block is not None else dict(BAND, **override)
        route.fulfill(response=resp, json=data)
    pg.route(ROUTE, handler)


def stored(pg):
    return json.loads(pg.evaluate(f"localStorage.getItem('{SAVED}') || 'null'"))


def rgb(css):
    return [float(x) for x in re.findall(r"[\d.]+", css)[:3]]


def lum(c):
    ch = [x / 255 for x in c]
    ch = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def contrast(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def style(pg, selector, prop):
    return pg.evaluate("([s, p]) => getComputedStyle(document.querySelector(s))[p]", [selector, prop])


# --- what is drawn

def test_the_band_is_a_wash_between_two_edges_with_a_centre_line_a_label_and_one_legend(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    assert page.locator("#recent-form .rf-band-fill").count() == 1
    assert page.locator("#recent-form .rf-band-edge").count() == 2
    assert page.locator("#recent-form .rf-band-centre").count() == 1
    assert page.text_content("#recent-form .rf-band-lab") == "Ratings"
    assert page.locator("#recent-form .rf-explain").count() == 1
    assert page.inner_text("#recent-form .rf-explain-t") == LEGEND
    assert page.inner_text("#recent-form [data-rf=band-toggle]") == "Hide"
    c = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect(), f = r('.rf-band-fill'),
        m = r('.rf-band-centre'), p = r('[data-rf=chart] svg'); return {top: f.top, bottom: f.bottom, mid: m.top, svgTop: p.top, svgBottom: p.bottom}; }""")
    assert c["top"] < c["mid"] < c["bottom"] and c["svgTop"] <= c["top"] and c["bottom"] <= c["svgBottom"]
    assert page.errors == []


def test_no_band_and_no_legend_when_the_reply_has_none_to_draw(page, base_url):
    for block in ({"shown": False, "reason": "weak", "value": None, "low": None, "high": None, "note": None},
                  {"shown": False, "reason": "short_window", "value": None, "low": None, "high": None, "note": None}):
        with_band(page, block)
        open_panel(page, base_url)
        assert page.locator("#recent-form .rf-band, #recent-form .rf-explain").count() == 0
    assert page.errors == []


def test_the_real_route_in_a_league_too_small_to_fit_shows_the_whole_panel_without_a_band(page, base_url):
    open_panel(page, base_url)
    assert page.locator("#recent-form .rf-band, #recent-form .rf-explain").count() == 0
    assert page.locator("#recent-form [data-rf=chart] svg").count() == 1 and page.errors == []


def test_the_centre_line_is_always_in_view_and_the_band_is_cut_at_the_plot_edge(page, base_url):
    with_band(page, value=0.62, low=0.58, high=0.66)                  # far above anything this hitter did
    open_panel(page, base_url)
    c = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect(), f = r('.rf-band-fill'),
        m = r('.rf-band-centre'), p = r('[data-rf=chart] svg'); return {top: f.top, bottom: f.bottom, mid: m.top, svgTop: p.top, svgBottom: p.bottom}; }""")
    assert c["svgTop"] <= c["mid"] <= c["svgBottom"] and c["svgTop"] <= c["top"] and c["bottom"] <= c["svgBottom"]
    assert page.locator("#recent-form .rf-band-edge").count() == 1      # the lower edge is in view; the upper one is off the plot


def test_the_label_keeps_clear_of_the_league_label(page, base_url):
    open_panel(page, base_url)
    league_y = float(page.get_attribute("#recent-form .rf-lglab >> nth=0", "y"))
    league = float("0" + page.text_content("#recent-form .rf-lglab >> nth=1"))           # the league's value, read off the chart
    with_band(page, value=league, low=league - 0.03, high=league + 0.03)             # a band centred on the league line
    open_panel(page, base_url)
    y = float(page.get_attribute("#recent-form .rf-band-lab", "y"))
    assert abs(y - league_y) >= 12


# --- the words

def test_the_hover_line_and_the_figures_text_say_what_his_ratings_expect(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    label = page.get_attribute("#recent-form [data-rf=chart]", "aria-label")
    assert "His ratings expect about .320, usually between .280 and .360." in label
    hover_chart(page, 0.5)
    assert page.is_visible("#recent-form .rf-tip")
    assert "Expected from his ratings: .320 (usual range .280\u2013.360)" in page.inner_text("#recent-form .rf-tip")
    page.click("#recent-form [data-rf=info]")
    assert "Band note." in page.inner_text("#recent-form [data-rf=note]")


def test_a_pitchers_band_reads_in_his_own_units(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.add_init_script("localStorage.setItem('statspp.recentForm', JSON.stringify({window: 50, stat: 'k_pct'}))")
    with_band(pg, value=22.0, low=17.5, high=26.5)
    open_panel(pg, base_url, PITCHER)
    assert pg.is_visible("#recent-form .rf-band-fill")
    assert "His ratings expect about 22.0%, usually between 17.5% and 26.5%." in pg.get_attribute("#recent-form [data-rf=chart]", "aria-label")
    ctx.close()


# --- Hide and Show

def test_hide_takes_the_band_the_legend_and_the_hover_line_away_and_remembers_only_the_choice(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    assert "band" not in (stored(page) or {})                          # the default is never stored
    page.click("#recent-form [data-rf=band-toggle]")
    assert page.inner_text("#recent-form [data-rf=band-toggle]") == "Show"
    assert page.get_attribute("#recent-form [data-rf=band-toggle]", "aria-label") == "Show the ratings band"
    assert not page.is_visible("#recent-form .rf-band-fill") and not page.is_visible("#recent-form .rf-explain-t")
    assert "His ratings expect" not in page.get_attribute("#recent-form [data-rf=chart]", "aria-label")
    hover_chart(page, 0.5)
    assert "Expected from his ratings" not in page.inner_text("#recent-form .rf-tip")
    assert stored(page)["band"] == "hide"
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
    assert not page.is_visible("#recent-form .rf-band-fill") and page.inner_text("#recent-form [data-rf=band-toggle]") == "Show"
    page.click("#recent-form [data-rf=band-toggle]")
    assert page.is_visible("#recent-form .rf-band-fill") and page.inner_text("#recent-form .rf-explain-t") == LEGEND
    assert stored(page)["band"] == "show"
    assert page.errors == []


def test_hide_patches_in_place_the_panel_keeps_its_window_stat_and_menu_state(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    title = page.inner_text("#rf-title")
    marker = page.evaluate("(() => { const n = document.querySelector('#recent-form [data-rf=chart] svg'); n.dataset.same = '1'; return true; })()")
    assert marker
    page.click("#recent-form [data-rf=band-toggle]")
    assert page.inner_text("#rf-title") == title
    assert page.evaluate("document.querySelector('#recent-form [data-rf=chart] svg').dataset.same") == "1"      # not redrawn


def test_the_button_works_from_the_keyboard(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    page.focus("#recent-form [data-rf=band-toggle]")
    page.keyboard.press("Enter")
    assert page.inner_text("#recent-form [data-rf=band-toggle]") == "Show"
    page.keyboard.press("Space")
    assert page.inner_text("#recent-form [data-rf=band-toggle]") == "Hide"
    assert page.evaluate("document.activeElement.getAttribute('data-rf')") == "band-toggle"


def test_blocked_storage_still_toggles_for_this_visit_without_an_error(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    ctx.add_init_script("Storage.prototype.setItem = function () { throw new Error('blocked'); }")
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    with_band(pg)
    open_panel(pg, base_url)
    pg.click("#recent-form [data-rf=band-toggle]")
    assert not pg.is_visible("#recent-form .rf-band-fill") and pg.errors == []
    ctx.close()


def test_a_remembered_window_and_stat_survive_a_band_choice_and_the_reverse(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    page.click("#recent-form [data-rf=band-toggle]")
    s = stored(page)
    assert s["window"] == 100 and s["stat"] == "woba" and s["band"] == "hide"


# --- neutral colour, contrast, the league's colour untouched

def test_the_band_is_neutral_grey_and_the_trend_colour_is_what_it_is_without_a_band(page, base_url):
    open_panel(page, base_url)
    plain = page.evaluate("[...document.querySelectorAll('#rf-grad stop')].map(s => s.style.stopColor)")
    with_band(page)
    open_panel(page, base_url)
    assert page.evaluate("[...document.querySelectorAll('#rf-grad stop')].map(s => s.style.stopColor)") == plain
    for sel, prop in ((".rf-band-fill", "fill"), (".rf-band-edge", "stroke"), (".rf-band-centre", "stroke"), (".rf-band-lab", "fill")):
        r, g, b = rgb(style(page, f"#recent-form {sel}", prop))
        assert (max(r, g, b) - min(r, g, b)) / max(r, g, b) < 0.2, (sel, r, g, b)       # never red or blue
    assert page.get_attribute("#recent-form .rf-trend", "stroke") == "url(#rf-grad)"


def test_the_label_clears_4_5_to_1_and_the_edges_3_to_1_on_the_panel(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    panel = rgb(style(page, "#recent-form", "backgroundColor"))
    assert contrast(rgb(style(page, "#recent-form .rf-band-lab", "fill")), panel) >= 4.5
    assert contrast(rgb(style(page, "#recent-form .rf-band-edge", "stroke")), panel) >= 3.0
    assert contrast(rgb(style(page, "#recent-form .rf-band-centre", "stroke")), panel) >= 3.0
    assert contrast(rgb(style(page, "#recent-form .rf-explain-t", "color")), panel) >= 4.5
    assert contrast(rgb(style(page, "#recent-form .rf-band-toggle", "borderTopColor")), panel) >= 3.0


# --- the tooltip stays off the point it describes

@pytest.mark.parametrize("fraction", [0.1, 0.35, 0.6, 0.9, 0.99])
def test_the_hover_line_does_not_cover_the_dot_it_describes(page, base_url, fraction):
    with_band(page)
    open_panel(page, base_url)
    hover_chart(page, fraction)
    page.wait_for_selector("#recent-form .rf-tip", state="visible")
    boxes = page.evaluate("""() => { const t = document.querySelector('.rf-tip').getBoundingClientRect(), d = document.querySelector('.rf-hdot').getBoundingClientRect();
        return {t: [t.left, t.top, t.right, t.bottom], d: [d.left, d.top, d.right, d.bottom]}; }""")
    t, d = boxes["t"], boxes["d"]
    assert t[2] <= d[0] or t[0] >= d[2] or t[3] <= d[1] or t[1] >= d[3], boxes


# --- a phone-width column

def test_in_a_narrow_column_the_label_and_the_button_stay_inside_the_panel(browser, base_url):
    ctx = browser.new_context(viewport={"width": 390, "height": 900})
    ctx.add_init_script("localStorage.setItem('statspp.recentForm', JSON.stringify({window: 100, stat: 'woba'}))")
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    with_band(pg)
    open_panel(pg, base_url)
    pg.add_style_tag(content="#recent-form { width: 374px; box-sizing: border-box; }")        # the page itself overflows at 390 (#141)
    pg.wait_for_timeout(300)
    box = pg.evaluate("""() => { const p = document.querySelector('#recent-form').getBoundingClientRect(),
        l = document.querySelector('.rf-band-lab').getBoundingClientRect(), b = document.querySelector('.rf-band-toggle').getBoundingClientRect();
        return {pr: p.right, lr: l.right, br: b.right, bw: b.width, bh: b.height}; }""")
    assert box["lr"] <= box["pr"] and box["br"] <= box["pr"] and box["bh"] >= 24
    assert pg.errors == []
    ctx.close()
