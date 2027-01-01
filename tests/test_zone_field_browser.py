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
    assert " of " in t and "League" in t and ("points" in t or "level with the league" in t)
    assert not any(w in t for w in ("shortstop", "third-base", "second-base", "first-base")), "no fielder words"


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


# --- review round 1


def settled(pg, hand):
    pg.wait_for_function("(h) => document.querySelector('#batted-balls .bbc-hb[data-hand=' + h + ']').getAttribute('aria-pressed') === 'true'"
                         " && !document.getElementById('batted-balls').hasAttribute('aria-busy')", arg=hand)


def test_the_keyboard_can_work_the_toggle_and_the_focus_stays_on_the_button(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    field(pg)
    pg.locator("#batted-balls .bbc-hb[data-hand=all]").focus()
    pg.keyboard.press("Tab")
    assert pg.evaluate("document.activeElement.getAttribute('data-hand')") == "L"
    pg.keyboard.press("Enter")
    settled(pg, "L")
    pg.wait_for_selector("#zone-field .zf-col[data-hand=R].zf-dim")
    assert pg.evaluate("document.activeElement.getAttribute('data-hand')") == "L", "focus stays on the button that was pressed"
    pg.keyboard.press("Tab")
    pg.keyboard.press("Space")
    settled(pg, "R")
    assert pg.evaluate("document.activeElement.getAttribute('data-hand')") == "R"
    live = pg.locator("#batted-balls [data-bbc=live]").inner_text()
    assert live == "Showing " + pg.locator("#batted-balls .bbc-n").inner_text() + "." and live.count("vs RHP") == 1, "announced once, the matchup named once"
    assert pg.locator("#batted-balls h2").inner_text().strip().split("\n")[0].lower() == "batted balls", "the heading is the title, not the toggle"
    assert pg.locator("#batted-balls h2 .bbc-hb").count() == 0
    assert pg.locator("#batted-balls .bbc-n").inner_text().endswith("batted balls vs RHP")
    assert pg.errors == []


def test_rapid_toggling_ends_on_the_last_choice_and_a_late_reply_is_ignored(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    field(pg)
    held = []

    def hold_left(route):
        if "hand=L" in route.request.url:
            held.append(route)                 # kept unanswered: the test lets it through after R's reply has been drawn
        else:
            route.continue_()
    pg.route("**/api/player/*/batted-balls*", hold_left)
    pg.locator("#batted-balls .bbc-hb[data-hand=L]").click()
    pg.locator("#batted-balls .bbc-hb[data-hand=R]").click()
    settled(pg, "R")
    pg.wait_for_selector("#zone-field .zf-col[data-hand=L].zf-dim")
    assert len(held) == 1, "the first click's request is still waiting"
    with pg.expect_response(lambda r: "hand=L" in r.url):
        held[0].continue_()                    # the first click's reply arrives LAST
    pg.wait_for_timeout(400)
    assert pg.locator("#batted-balls .bbc-hb[aria-pressed=true]").inner_text() == "vs RHP"
    assert "right-handers" in pg.locator("#batted-balls .bbc-handnote").inner_text()
    assert pg.locator("#zone-field .zf-col[data-hand=L].zf-dim").count() == 1 and pg.locator("#zone-field .zf-col[data-hand=R].zf-dim").count() == 0
    assert pg.locator("#batted-balls .bbc-n").inner_text().endswith("vs RHP")


def test_a_failed_matchup_says_so_keeps_the_card_and_try_again_asks_for_it(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    field(pg)
    fail = {"on": True}
    pg.route("**/api/player/*/batted-balls*", lambda route: route.fulfill(status=500, body="no") if fail["on"] and "hand=L" in route.request.url else route.continue_())
    pg.locator("#batted-balls .bbc-hb[data-hand=L]").click()
    pg.wait_for_selector("#batted-balls [data-bbc=status]:not([hidden])")
    assert pg.locator("#batted-balls [data-bbc=status]").inner_text().startswith("Could not load this matchup. The card still shows vs all.")
    assert pg.evaluate("document.activeElement.classList.contains('bbc-retry')"), "focus moves to Try again"
    assert pg.locator("#batted-balls .bbc-hb[aria-pressed=true]").inner_text() == "vs all" and pg.locator("#batted-balls svg.sc-map").count() == 1
    fail["on"] = False
    pg.locator("#batted-balls .bbc-retry").click()
    settled(pg, "L")
    assert pg.locator("#batted-balls [data-bbc=status]").is_hidden() and pg.evaluate("document.activeElement.getAttribute('data-hand')") == "L"


def test_a_left_handed_hitter_has_oppo_on_the_left_and_pull_on_the_right(ctx, base_url):
    pg = open_page(ctx, base_url, 200)
    f = field(pg)
    for svg in f.locator("svg.zf-svg").all():
        assert svg.locator("text").evaluate_all("els => els.map(e => e.textContent)") == ["Oppo", "Center", "Pull"]


def test_a_field_with_no_balls_says_so_in_one_line_and_still_draws(ctx, base_url):
    import json as _json
    pg = ctx.new_page()                                # the route is in place before the page asks for its data

    def empty_left(route):
        resp = route.fetch()
        d = resp.json()
        f = d["field"]["fields"][0]
        f["n"] = f["balls"] = 0
        for c in f["cells"].values():
            c.update(n=0, den=0, share=0.0, shown=c["league"], tone=0.0)
        route.fulfill(response=resp, body=_json.dumps(d), content_type="application/json")
    pg.route("**/api/player/*/batted-balls*", empty_left)
    pg.goto(f"{base_url}/player/100/statcast", wait_until="domcontentloaded")
    field(pg)
    labels = pg.locator("#zone-field .zf-n").all_inner_texts()
    assert labels[0] == "No batted balls in this matchup yet" and labels[1].endswith("batted balls")
    assert pg.locator("#zone-field .zf-col[data-hand=L] path.zf-cell").count() == 40
    assert pg.locator("#zone-field .zf-col[data-hand=L] path.zf-cell.zf-more, #zone-field .zf-col[data-hand=L] path.zf-cell.zf-fewer").count() == 0


# --- re-review round


def test_a_season_change_keeps_the_hand_and_the_focus_on_the_season_menu(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    field(pg)
    pg.locator("#batted-balls .bbc-hb[data-hand=R]").click()
    settled(pg, "R")
    seen = []
    pg.on("request", lambda r: seen.append(r.url) if "batted-balls" in r.url else None)
    pg.locator("#batted-balls [data-bbc=season]").focus()             # a keyboard user on the season menu
    pg.locator("#batted-balls [data-bbc=season]").select_option("2032")
    pg.wait_for_function("() => !document.getElementById('batted-balls').hasAttribute('aria-busy') && document.querySelector('#batted-balls [data-bbc=season]').value === '2032'")
    pg.wait_for_timeout(200)
    assert any("season=2032" in u and "hand=R" in u for u in seen), "the season is asked for with the hand still chosen"
    assert pg.evaluate("document.activeElement.getAttribute('data-bbc')") == "season"
    assert pg.locator("#batted-balls .bbc-hb[aria-pressed=true]").inner_text() == "vs RHP" and pg.locator("#batted-balls .bbc-n").inner_text().endswith("vs RHP")


def test_the_dimmed_fields_table_is_not_read_out(ctx, base_url):
    pg = open_page(ctx, base_url, 100)
    card(pg)
    field(pg)
    assert pg.locator("#zone-field .zf-sr[aria-hidden=true]").count() == 0
    pg.locator("#batted-balls .bbc-hb[data-hand=L]").click()
    pg.wait_for_selector("#zone-field .zf-col[data-hand=R].zf-dim")
    assert pg.locator("#zone-field .zf-col[data-hand=R] .zf-sr").get_attribute("aria-hidden") == "true"
    assert pg.locator("#zone-field .zf-col[data-hand=L] .zf-sr").get_attribute("aria-hidden") is None
    pg.locator("#batted-balls .bbc-hb[data-hand=all]").click()
    pg.wait_for_function("() => document.querySelectorAll('#zone-field .zf-col.zf-dim').length === 0")
    assert pg.locator("#zone-field .zf-sr[aria-hidden=true]").count() == 0


def test_a_matchup_with_no_balls_shows_one_line_and_no_season_headline_or_gauge(ctx, base_url):
    pg = open_page(ctx, base_url, 100)                 # his vs LHP reply is made empty below, the way the route sends a matchup with no balls
    card(pg)

    def empty_hand(route):
        if "hand=L" not in route.request.url:
            route.continue_()
            return
        resp = route.fetch()
        d = resp.json()
        d.update(hand_bip=0, numbers=[], statcast=None)      # what the route sends for a matchup with no balls; headline and results stay (season-level)
        import json as _json
        route.fulfill(response=resp, body=_json.dumps(d), content_type="application/json")
    pg.route("**/api/player/*/batted-balls*", empty_hand)
    assert pg.locator("#batted-balls .bbc-head").count() == 1, "vs all keeps its headline"
    pg.locator("#batted-balls .bbc-hb[data-hand=L]").click()
    settled(pg, "L")
    body = pg.locator("#batted-balls [data-bbc=body]")
    assert body.inner_text().strip() == "No batted balls in this matchup yet."
    assert body.locator(".bbc-head, .bbc-gauge, .bbc-handnote, details").count() == 0
    pg.locator("#batted-balls .bbc-hb[data-hand=all]").click()
    settled(pg, "all")
    assert pg.locator("#batted-balls .bbc-head").count() == 1 and pg.locator("#batted-balls svg.bbc-gauge").count() == 1
