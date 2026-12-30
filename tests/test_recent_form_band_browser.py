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


KEEP = object()


def with_band(pg, block=None, axis=KEEP, **override):
    """Give every reply of the panel's route a hand-set ``expected`` block (the real reply otherwise); ``axis`` replaces the
    reply's one y range (None: no range, the chart fits itself to the window as it did before #145's fixed axis)."""
    def handler(route):
        resp = route.fetch()
        data = resp.json()
        data["expected"] = block if block is not None else dict(BAND, **override)
        if axis is not KEEP:
            data["axis"] = axis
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


def no_band(reason, text=None):
    return {"shown": False, "reason": reason, "value": None, "low": None, "high": None, "note": None, "weak": False,
            "weak_note": None, "reason_text": text}


def test_no_band_and_no_legend_when_the_reply_has_none_to_draw(page, base_url):
    for block in (no_band("poor_coverage", "Why."), no_band("short_window", "Short.")):
        with_band(page, block)
        open_panel(page, base_url)
        assert page.locator("#recent-form .rf-band, #recent-form .rf-explain").count() == 0
    assert page.errors == []


# --- no band for this stat in this league: one quiet line with the reason in its tooltip

@pytest.mark.parametrize("reason", ["poor_coverage", "no_contact_model", "no_fip", "missing_ratings", "no_fit", "not_offered"])
def test_a_hidden_band_says_so_in_one_quiet_line_with_the_reason_in_its_tooltip(page, base_url, reason):
    with_band(page, no_band(reason, "The reason in a sentence."))
    open_panel(page, base_url)
    line = page.locator("#recent-form [data-rf=noband]")
    assert line.count() == 1
    assert page.text_content("#recent-form .rf-noband").startswith("No ratings band for this stat in this league.")
    assert page.get_attribute("#recent-form .rf-noband-t", "title") == "The reason in a sentence."
    assert page.get_attribute("#recent-form .rf-noband-t", "aria-hidden") == "true"      # the title copy is not read out
    assert page.get_attribute("#recent-form .rf-noband", "title") is None
    # a screen reader hears the sentence and the reason once, from the one hidden span
    assert page.text_content("#recent-form .rf-noband .rf-sr") == "No ratings band for this stat in this league. The reason in a sentence."
    assert page.evaluate("""() => { const sr = document.querySelector('#recent-form .rf-noband .rf-sr').getBoundingClientRect();
        return sr.width <= 1 && sr.height <= 1; }""")
    assert page.is_visible("#recent-form .rf-noband") and page.locator("#recent-form .rf-band").count() == 0
    panel = rgb(style(page, "#recent-form", "backgroundColor"))
    assert contrast(rgb(style(page, "#recent-form .rf-noband", "color")), panel) >= 4.5
    assert page.errors == []


def test_a_player_without_ratings_is_told_it_is_his_case_not_the_leagues(page, base_url):
    with_band(page, no_band("no_ratings", "No ratings stored for this player."))
    open_panel(page, base_url)
    assert page.text_content("#recent-form .rf-noband").startswith("No ratings band for this player.")
    assert page.get_attribute("#recent-form .rf-noband-t", "title") == "No ratings stored for this player."


@pytest.mark.parametrize("reason", ["short_window", "short_series", "building"])
def test_no_quiet_line_for_a_short_window_too_few_plate_appearances_or_a_fit_being_built(page, base_url, reason):
    with_band(page, no_band(reason, "Text."))
    open_panel(page, base_url)
    assert page.locator("#recent-form [data-rf=noband]").count() == 0


def test_a_shown_band_has_no_quiet_line(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    assert page.locator("#recent-form [data-rf=noband]").count() == 0


# --- a weak band: drawn all the same, lighter, dashed, and labelled

WEAK = dict(BAND, weak=True, weak_note="Ratings explain little of this stat, so the usual range is wide.",
            note="Band note. Ratings explain little of this stat, so the usual range is wide.")


def test_a_weak_band_is_lighter_with_dashed_edges_and_a_ratings_weak_label(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    strong_fill = float(style(page, "#recent-form .rf-band-fill", "fillOpacity"))
    assert style(page, "#recent-form .rf-band-edge", "strokeDasharray") in ("none", "")
    with_band(page, WEAK)
    open_panel(page, base_url)
    assert page.locator("#recent-form .rf-band.rf-band-weak").count() == 1
    assert float(style(page, "#recent-form .rf-band-fill", "fillOpacity")) < strong_fill
    assert style(page, "#recent-form .rf-band-edge", "strokeDasharray") not in ("none", "")
    assert page.evaluate("[...document.querySelectorAll('#recent-form .rf-band-lab')].map(t => t.textContent)") == ["Ratings", "(weak)"]
    assert page.locator("#recent-form .rf-sw.rf-sw-weak").count() == 1
    panel = rgb(style(page, "#recent-form", "backgroundColor"))
    assert contrast(rgb(style(page, "#recent-form .rf-band-edge", "stroke")), panel) >= 3.0
    for i in (0, 1):
        assert contrast(rgb(page.evaluate(f"getComputedStyle(document.querySelectorAll('#recent-form .rf-band-lab')[{i}]).fill")), panel) >= 4.5
    assert page.errors == []


def test_a_weak_band_says_so_to_a_screen_reader_in_the_hover_line_and_in_the_note(page, base_url):
    with_band(page, WEAK)
    open_panel(page, base_url)
    label = page.get_attribute("#recent-form [data-rf=chart]", "aria-label")
    assert "His ratings expect about .320, usually between .280 and .360; ratings explain little of this stat." in label
    hover_chart(page, 0.5)
    assert "Ratings explain little of this stat, so the usual range is wide." in page.inner_text("#recent-form .rf-tip")
    page.click("#recent-form [data-rf=info]")
    assert "Ratings explain little of this stat" in page.inner_text("#recent-form [data-rf=note]")


def test_hide_and_show_take_a_weak_band_its_swatch_and_its_hover_sentence_away_and_back(page, base_url):
    with_band(page, WEAK)
    open_panel(page, base_url)
    toggle = "#recent-form [data-rf=band-toggle]"
    assert page.inner_text(toggle) == "Hide" and page.get_attribute(toggle, "aria-label") == "Hide the ratings band"
    page.click(toggle)
    assert page.locator("#recent-form .rf-band-weak").count() == 0
    assert not page.is_visible("#recent-form .rf-sw-weak")
    assert page.inner_text(toggle) == "Show" and page.get_attribute(toggle, "aria-label") == "Show the ratings band"
    assert "explain little" not in page.get_attribute("#recent-form [data-rf=chart]", "aria-label")
    hover_chart(page, 0.5)
    assert "explain little" not in page.inner_text("#recent-form .rf-tip")
    page.mouse.move(2, 2)
    page.click(toggle)
    assert page.locator("#recent-form .rf-band-weak").count() == 1 and page.is_visible("#recent-form .rf-sw-weak")
    assert page.inner_text(toggle) == "Hide"
    hover_chart(page, 0.5)
    assert "Ratings explain little of this stat, so the usual range is wide." in page.inner_text("#recent-form .rf-tip")
    assert page.errors == []


def test_the_weak_hover_sentence_is_the_servers_own_and_absent_without_it(page, base_url):
    with_band(page, dict(WEAK, weak_note="A sentence from the server."))
    open_panel(page, base_url)
    hover_chart(page, 0.5)
    assert "A sentence from the server." in page.inner_text("#recent-form .rf-tip")
    with_band(page, dict(WEAK, weak_note=None))
    open_panel(page, base_url)
    hover_chart(page, 0.5)
    assert "explain little" not in page.inner_text("#recent-form .rf-tip")      # no copy of the text in the page's own script


def test_a_strong_band_does_not_say_weak_anywhere(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    assert "explain little" not in page.get_attribute("#recent-form [data-rf=chart]", "aria-label")
    assert page.locator("#recent-form .rf-band-weak").count() == 0
    hover_chart(page, 0.5)
    assert "explain little" not in page.inner_text("#recent-form .rf-tip")


@pytest.mark.parametrize("offset", [0.0, 0.004, -0.004, 0.012, -0.012, 0.1, -0.1])
def test_a_weak_bands_two_line_label_stays_clear_of_the_league_label_inside_the_plot(page, base_url, offset):
    open_panel(page, base_url)
    league = float("0" + page.text_content("#recent-form .rf-lglab >> nth=1"))
    with_band(page, dict(WEAK, value=league + offset, low=league + offset - 0.03, high=league + offset + 0.03))
    open_panel(page, base_url)
    boxes = page.evaluate("""() => { const q = s => [...document.querySelectorAll(s)].map(e => { const b = e.getBoundingClientRect();
        return {l: b.left, t: b.top, r: b.right, b: b.bottom}; }); return {lab: q('#recent-form .rf-band-lab'), lg: q('#recent-form .rf-lglab'),
        axis: q('#recent-form .rf-axis')[0]}; }""")
    for lab in boxes["lab"]:
        assert boxes["axis"]["t"] - 1 <= lab["t"] and lab["b"] <= boxes["axis"]["b"] + 1
        for lg in boxes["lg"]:
            assert not overlaps(lg, lab), (offset, lg, lab)
    for lg in boxes["lg"]:
        assert boxes["axis"]["t"] - 1 <= lg["t"] and lg["b"] <= boxes["axis"]["b"] + 1


@pytest.mark.parametrize("value", [0.62, 0.05])
def test_a_weak_bands_label_at_the_edge_of_the_data_stays_inside_the_plot(page, base_url, value):
    with_band(page, dict(WEAK, value=value, low=value - 0.02, high=value + 0.02))
    open_panel(page, base_url)
    boxes = page.evaluate("""() => { const q = s => [...document.querySelectorAll(s)].map(e => { const b = e.getBoundingClientRect();
        return {t: b.top, b: b.bottom}; }); return {lab: q('#recent-form .rf-band-lab'), axis: q('#recent-form .rf-axis')[0]}; }""")
    assert all(boxes["axis"]["t"] - 1 <= lab["t"] and lab["b"] <= boxes["axis"]["b"] + 1 for lab in boxes["lab"])


def test_the_real_route_in_a_league_too_small_to_fit_shows_the_whole_panel_without_a_band(page, base_url):
    open_panel(page, base_url)
    assert page.locator("#recent-form .rf-band, #recent-form .rf-explain").count() == 0
    assert page.locator("#recent-form [data-rf=chart] svg").count() == 1 and page.errors == []


def test_the_centre_line_is_always_in_view_and_the_band_is_cut_at_the_plot_edge(page, base_url):
    with_band(page, axis=None, value=0.62, low=0.58, high=0.66)      # far above anything this hitter did; no fixed range
    open_panel(page, base_url)
    c = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect(), f = r('.rf-band-fill'),
        m = r('.rf-band-centre'), p = r('[data-rf=chart] svg'); return {top: f.top, bottom: f.bottom, mid: m.top, svgTop: p.top, svgBottom: p.bottom}; }""")
    assert c["svgTop"] <= c["mid"] <= c["svgBottom"] and c["svgTop"] <= c["top"] and c["bottom"] <= c["svgBottom"]
    assert page.locator("#recent-form .rf-band-edge").count() == 1      # the lower edge is in view; the upper one is off the plot


def label_boxes(page):
    return page.evaluate("""() => { const q = s => [...document.querySelectorAll(s)].map(e => e.getBoundingClientRect()),
        r = x => ({l: x.left, t: x.top, r: x.right, b: x.bottom}), lab = q('#recent-form .rf-band-lab')[0],
        lg = q('#recent-form .rf-lglab'), line = q('#recent-form .rf-band-centre')[0], axis = q('#recent-form .rf-axis')[0],
        svg = q('#recent-form [data-rf=chart] svg')[0];
        return {lab: r(lab), lg: lg.map(r), line: r(line), axis: r(axis), svg: r(svg)}; }""")


def overlaps(a, b):
    return a["l"] < b["r"] and b["l"] < a["r"] and a["t"] < b["b"] and b["t"] < a["b"]


@pytest.mark.parametrize("offset", [0.0, 0.004, -0.004, 0.012, -0.012, 0.1, -0.1])
def test_the_ratings_label_stays_on_its_line_and_the_league_label_moves_clear_inside_the_plot(page, base_url, offset):
    open_panel(page, base_url)
    league = float("0" + page.text_content("#recent-form .rf-lglab >> nth=1"))           # the league's value, read off the chart
    with_band(page, value=league + offset, low=league + offset - 0.03, high=league + offset + 0.03)
    open_panel(page, base_url)
    b = label_boxes(page)
    mid = (b["lab"]["t"] + b["lab"]["b"]) / 2
    assert abs(mid - b["line"]["t"]) <= 9                                  # "Ratings" labels its own centre line, on its own line
    for lg in b["lg"]:
        assert not overlaps(lg, b["lab"]), (offset, lg, b["lab"])         # the league label is what moves
        assert b["axis"]["t"] - 1 <= lg["t"] and lg["b"] <= b["axis"]["b"] + 1      # and stays inside the plot
    assert b["axis"]["t"] - 1 <= b["lab"]["t"] and b["lab"]["b"] <= b["axis"]["b"] + 1
    assert b["lab"]["r"] <= b["svg"]["r"] and all(lg["r"] <= b["svg"]["r"] for lg in b["lg"])


@pytest.mark.parametrize("value", [0.62, 0.05])
def test_a_centre_line_at_the_edge_of_the_data_keeps_both_labels_inside_the_plot(page, base_url, value):
    with_band(page, value=value, low=value - 0.02, high=value + 0.02)
    open_panel(page, base_url)
    b = label_boxes(page)
    assert b["axis"]["t"] - 1 <= b["lab"]["t"] and b["lab"]["b"] <= b["axis"]["b"] + 1
    assert all(b["axis"]["t"] - 1 <= lg["t"] and lg["b"] <= b["axis"]["b"] + 1 and not overlaps(lg, b["lab"]) for lg in b["lg"])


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


def test_hide_patches_only_the_chart_the_panel_keeps_its_title_summary_button_and_focus(page, base_url):
    with_band(page)
    open_panel(page, base_url)
    title, summary = page.inner_text("#rf-title"), page.inner_text("#recent-form .rf-sum")
    page.evaluate("document.querySelector('#recent-form .rf-sum').dataset.same = '1'")
    page.focus("#recent-form [data-rf=band-toggle]")
    page.keyboard.press("Enter")
    assert page.inner_text("#rf-title") == title and page.inner_text("#recent-form .rf-sum") == summary
    assert page.evaluate("document.querySelector('#recent-form .rf-sum').dataset.same") == "1"             # the summary is not rebuilt
    assert page.evaluate("document.activeElement.getAttribute('data-rf')") == "band-toggle"                # focus stays on the button
    assert page.locator("#recent-form [data-rf=chart]").count() == 1 and page.locator("#recent-form [data-rf=chart] svg").count() == 1


def ticks(page):
    """The y axis labels of the chart, top to bottom."""
    return page.evaluate("[...document.querySelectorAll('#recent-form [data-rf=chart] svg text:not([class])')]"
                         ".map(t => t.textContent + '@' + Math.round(parseFloat(t.getAttribute('y'))))")       # the label and where it sits


def test_a_hidden_band_leaves_the_y_range_the_plain_charts_and_a_shown_one_includes_its_centre_line(page, base_url):
    open_panel(page, base_url)
    plain = ticks(page)
    page.unroute_all()
    with_band(page, value=1.0, low=0.96, high=1.04)                     # a centre far above anything this hitter did
    open_panel(page, base_url)
    shown = ticks(page)
    assert shown != plain and max(float("0" + t.split("@")[0]) for t in shown) >= 1.0      # the centre line is in view while it is shown
    page.click("#recent-form [data-rf=band-toggle]")
    assert ticks(page) == plain                                          # hidden: the plain chart's range, rescaled on the toggle
    page.click("#recent-form [data-rf=band-toggle]")
    assert ticks(page) == shown
    page.click("#recent-form [data-rf=band-toggle]")                    # hidden and remembered: a new load draws the plain range
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
    assert ticks(page) == plain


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


# --- the hover line stays a short box, at the first and last points, for a hitter and a pitcher

def tip_and_dot(page):
    return page.evaluate("""() => { const r = e => { const b = e.getBoundingClientRect(); return {l: b.left, t: b.top, r: b.right, b: b.bottom, w: b.width}; };
        return {tip: r(document.querySelector('#recent-form .rf-tip')), dot: r(document.querySelector('#recent-form .rf-hdot')),
                box: r(document.querySelector('#recent-form [data-rf=chart]'))}; }""")


def check_tip(page, fraction):
    hover_chart(page, fraction)
    page.wait_for_selector("#recent-form .rf-tip", state="visible")
    b = tip_and_dot(page)
    t, d, box = b["tip"], b["dot"], b["box"]
    assert t["w"] <= 280, b                                               # the Expected line wraps instead of widening the box
    assert box["l"] - 1 <= t["l"] and t["r"] <= box["r"] + 1, b          # inside the chart, at the first and last points too
    assert t["r"] <= d["l"] or t["l"] >= d["r"] or t["b"] <= d["t"] or t["t"] >= d["b"], b


@pytest.mark.parametrize("fraction", [0.0, 0.02, 0.98, 0.995])
def test_the_hover_line_is_narrow_and_inside_the_chart_at_the_first_and_last_points_of_a_hitter(page, base_url, fraction):
    with_band(page)
    open_panel(page, base_url)
    check_tip(page, fraction)


@pytest.mark.parametrize("fraction", [0.0, 0.02, 0.5, 0.98, 0.995])
def test_the_hover_line_is_narrow_and_inside_the_chart_at_the_first_and_last_points_of_a_pitcher(browser, base_url, fraction):
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    ctx.add_init_script("localStorage.setItem('statspp.recentForm', JSON.stringify({window: 50, stat: 'k_pct'}))")
    pg = ctx.new_page()
    with_band(pg, value=22.0, low=17.5, high=26.5)
    open_panel(pg, base_url, PITCHER)
    check_tip(pg, fraction)
    ctx.close()


# --- one y range per player and stat (#145): switching windows does not rescale the chart

def y_axis(pg):
    """The y axis as drawn: each tick's label and its height in the plot, and where the league's dashed line sits."""
    return pg.evaluate("""() => { const svg = document.querySelector('#recent-form [data-rf=chart] svg');
        const t = [...svg.querySelectorAll(':scope > text:not(.rf-axtitle):not(.rf-lglab)')].map(e => e.textContent + '@' + e.getAttribute('y'));
        const lg = svg.querySelector('.rf-league-line'); return t.concat(lg ? ['lg@' + lg.getAttribute('y1')] : []); }""")


def band_px(pg):
    return pg.evaluate("document.querySelector('#recent-form .rf-band-fill').getBoundingClientRect().height")


def open_at(browser, base_url, window, handler):
    ctx = browser.new_context(viewport={"width": 1400, "height": 1000})
    ctx.add_init_script(f"localStorage.setItem('{SAVED}', JSON.stringify({{window: {window}, stat: 'woba'}}))")
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.route(ROUTE, handler)
    open_panel(pg, base_url)
    return ctx, pg


def stub(bands, axis):
    """Each reply gets the band for its own window from ``bands`` and the one range ``axis``."""
    def handler(route):
        resp = route.fetch()
        data = resp.json()
        lo, hi = bands[data["window"]] if data["window"] in bands else (None, None)
        data["expected"] = (dict(BAND, value=(lo + hi) / 2, low=lo, high=hi) if lo is not None else
                            {"shown": False, "reason": "short_window", "value": None, "low": None, "high": None, "note": None,
                             "weak": False, "weak_note": None, "reason_text": "Short."})
        data["axis"] = axis
        route.fulfill(response=resp, json=data)
    return handler


BANDS = {200: (0.300, 0.340), 100: (0.292, 0.348), 50: (0.280, 0.360)}
WIDE = {"lo": 0.0, "hi": 0.9, "plain": {"lo": 0.05, "hi": 0.8}, "windows": [50, 100, 200]}


def test_switching_banded_windows_keeps_one_y_range_and_the_band_widens(browser, base_url):
    seen = {}
    for w in (200, 100, 50):
        ctx, pg = open_at(browser, base_url, w, stub(BANDS, WIDE))
        if pg.evaluate("document.querySelector('#recent-form [data-rf=chart]') !== null") and \
                pg.text_content("#recent-form [data-rf=win-btn]").strip().startswith(str(w)):
            seen[w] = (y_axis(pg), band_px(pg))
        assert pg.errors == []
        ctx.close()
    assert len(seen) >= 2, seen                                       # the fixture hitter draws at least two banded windows
    assert len({tuple(t) for t, _ in seen.values()}) == 1             # one y range: the same ticks on every window
    order = [seen[w][1] for w in (200, 100, 50) if w in seen]
    assert order == sorted(order) and order[0] < order[-1]           # and the band is visibly wider as the window shrinks


def test_a_hidden_band_leaves_the_plain_range_the_same_as_a_reply_with_no_band(browser, base_url):
    narrow = {"lo": 0.0, "hi": 0.9, "plain": {"lo": 0.1, "hi": 0.6}, "windows": [50, 100, 200]}
    ctx, pg = open_at(browser, base_url, 100, stub(BANDS, narrow))
    shown = y_axis(pg)
    pg.click("#recent-form [data-rf=band-toggle]")
    hidden = y_axis(pg)
    ctx.close()
    ctx, pg = open_at(browser, base_url, 100, stub({}, dict(narrow, lo=0.1, hi=0.6)))       # no band at all, the same lines
    plain = y_axis(pg)
    ctx.close()
    assert hidden == plain and hidden != shown                         # the band's part of the range goes with the band


def test_a_window_the_range_was_not_made_from_uses_it_when_it_fits_and_fits_itself_when_not(browser, base_url):
    only = dict(WIDE, windows=[200])                                   # as if 100 were not offered to him
    ctx, pg = open_at(browser, base_url, 100, stub(BANDS, only))
    fitted_inside = y_axis(pg)
    ctx.close()
    ctx, pg = open_at(browser, base_url, 100, stub(BANDS, WIDE))
    banded = y_axis(pg)
    ctx.close()
    assert fitted_inside == banded                                     # its line fits inside the range: the same ticks
    tight = {"lo": 0.30, "hi": 0.31, "plain": {"lo": 0.30, "hi": 0.31}, "windows": [200]}
    ctx, pg = open_at(browser, base_url, 100, stub(BANDS, tight))
    own = y_axis(pg)
    ctx.close()
    ctx, pg = open_at(browser, base_url, 100, stub(BANDS, None))
    auto = y_axis(pg)
    ctx.close()
    assert own == auto                                                 # it does not fit: the window fits itself
