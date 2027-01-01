"""tests/test_zone_field_browser.py: the zone field card and the hand toggle in a real browser (#145).

The Statcast page's fixture league (player 100 a hitter, 101 a pitcher) with locations added to its balls and hands to its players. Skipped where
Playwright or Chromium is not installed."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_batted_ball_card_browser import SLUG, base_url, browser, card, ctx, open_page  # noqa: E402,F401  (fixtures and helpers)

pytestmark = pytest.mark.real_web

CODES = (46, 63, 67, 98, 99, 29, 31, 28, 12, 35, 1, 5, 87, 55, 76, 22, 47, 60, 100, 15)


@pytest.fixture(scope="module", autouse=True)
def located(base_url):
    from statsplusplus.config.league_context import get_data_dir
    from statsplusplus.data import plate_appearance_reader as reader
    from statsplusplus.data import zone_reader as zr
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG / "league.db")
    conn.execute("DELETE FROM ratings WHERE player_id IN (100, 101, 102, 200, 201)")
    for pid, bats, throws in ((100, "R", "R"), (200, "L", "R"), (101, "R", "R"), (102, "R", "L"), (201, "R", "R")):
        conn.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (?, '2033-01-01', ?, ?)", (pid, bats, throws))
    conn.execute(f"UPDATE plate_appearances SET hit_loc = CASE pa_id % {len(CODES)} " + " ".join(f"WHEN {i} THEN {c}" for i, c in enumerate(CODES)) + " END")
    conn.commit()
    conn.close()
    reader.clear_contact_cache()
    zr.clear_cache()


def field(pg):
    pg.wait_for_selector("#zone-field:not([hidden]) svg.zf-svg")
    return pg.locator("#zone-field")


def test_a_hitter_has_two_fields_of_forty_cells_and_the_legend_says_more_or_fewer(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    f = field(pg)
    assert f.locator("h2").text_content() == "Where he hits it"
    assert f.locator("svg.zf-svg").count() == 2 and f.locator("svg.zf-svg").first.locator("path.zf-cell").count() == 40
    assert f.locator(".zf-lab b").all_inner_texts() == ["vs LHP", "vs RHP"]
    assert f.locator("svg.zf-svg").first.locator("text").evaluate_all("els => els.map(e => e.textContent)") == ["Pull", "Center", "Oppo"]
    text = f.inner_text().lower()
    assert "more or fewer" in text and "not better or worse" in text
    for gone in ("unplaced", "confidence", "too few", "pop-up", "shallow"):
        assert gone not in text
    assert f.locator("svg.zf-svg").first.get_attribute("aria-label").startswith("vs LHP:")
    assert f.locator(".zf-sr table").count() == 2 and f.locator(".zf-sr table").first.locator("tr").count() == 41
    assert pg.errors == []


def test_a_pitcher_has_left_center_right_and_the_batter_sides(ctx, base_url):
    pg = open_page(ctx, base_url, 101)
    f = field(pg)
    assert f.locator("h2").text_content() == "Where the balls against him go"
    assert f.locator(".zf-lab b").all_inner_texts() == ["vs LHB", "vs RHB"]
    assert f.locator("svg.zf-svg").first.locator("text").evaluate_all("els => els.map(e => e.textContent)") == ["Left", "Center", "Right"]


def test_a_cell_colour_is_red_for_more_and_blue_for_fewer_and_the_hover_shows_the_real_counts(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    field(pg)
    more = pg.locator("#zone-field .zf-cell.zf-more").first
    fewer = pg.locator("#zone-field .zf-cell.zf-fewer").first
    r1 = more.evaluate("e => getComputedStyle(e).fill")
    r2 = fewer.evaluate("e => getComputedStyle(e).fill")
    nums = lambda s: [float(x) for x in __import__("re").findall(r"[\d.]+", s)[:3]]  # noqa: E731
    a, b = nums(r1), nums(r2)
    assert a[0] > a[2] and b[2] > b[0], (r1, r2)
    more.hover(force=True)
    tip = pg.locator("#zone-field .zf-tip")
    pg.wait_for_function("() => !document.querySelector('#zone-field .zf-tip').hidden")
    t = tip.inner_text()
    assert " of " in t and "League" in t and "points" in t or "level with the league" in t


def test_the_toggle_asks_for_a_hand_dims_the_other_field_and_filters_the_map(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    field(pg)
    seen = []
    pg.on("request", lambda r: seen.append(r.url) if "batted-balls" in r.url else None)
    assert pg.locator("#batted-balls .bbc-hb").all_inner_texts() == ["vs all", "vs LHP", "vs RHP"]
    assert pg.locator("#batted-balls .bbc-hb[aria-pressed=true]").inner_text() == "vs all"
    assert pg.locator("#zone-field .zf-col.zf-dim").count() == 0, "vs all shows both"
    pg.locator("#batted-balls .bbc-hb[data-hand=L]").click()
    pg.wait_for_selector("#zone-field .zf-col[data-hand=R].zf-dim")
    assert pg.locator("#zone-field .zf-col[data-hand=L].zf-dim").count() == 0
    assert any("hand=L" in u for u in seen)
    assert pg.locator("#batted-balls .bbc-hb[aria-pressed=true]").inner_text() == "vs LHP"
    assert "vs LHP" not in pg.locator("#batted-balls .bbc-handnote").inner_text() and "league at the same matchup" in pg.locator("#batted-balls .bbc-handnote").inner_text()
    pg.locator("#batted-balls .bbc-hb[data-hand=all]").click()
    pg.wait_for_function("() => document.querySelectorAll('#zone-field .zf-col.zf-dim').length === 0")
    assert pg.errors == []


def test_the_plate_points_at_the_catcher(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    field(pg)
    box = pg.evaluate("""() => { const p = document.querySelector('#zone-field .zf-hp'); const s = p.ownerSVGElement;
      const pts = p.getAttribute('d').match(/-?[\\d.]+,-?[\\d.]+/g).map(x => x.split(',').map(Number)); return pts; }""")
    ys = [p[1] for p in box]
    assert max(ys) == box[3][1], "the apex (the fourth vertex) is the lowest point on the page: it faces the catcher"
    assert box[0][1] == box[1][1] < box[3][1]


@pytest.mark.parametrize("width", (1300, 390))
def test_no_overflow_and_the_fields_stack_when_narrow(ctx, base_url, width):
    pg = open_page(ctx, base_url, 100, width=width)
    field(pg)
    # the page itself is wider than a 390 px window on every page (the header, issue #141); the card must fit its own column
    assert pg.evaluate("() => { const c = document.getElementById('zone-field'); return c.scrollWidth <= c.clientWidth + 1 && c.getBoundingClientRect().right <= document.documentElement.clientWidth + 1; }")
    tops = pg.locator("#zone-field .zf-col").evaluate_all("els => els.map(e => e.getBoundingClientRect().top)")
    assert (tops[0] == tops[1]) == (width > 620)
    if width == 390:
        r = pg.locator("#zone-field").bounding_box()
        assert r["width"] <= 390
    assert pg.errors == []


def test_a_player_with_few_balls_still_draws_both_fields(ctx, base_url):
    pg = open_page(ctx, base_url, 200)
    f = field(pg)
    assert f.locator("svg.zf-svg").count() == 2 and f.locator("svg.zf-svg").first.locator("path.zf-cell").count() == 40
