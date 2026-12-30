"""Real-page screenshots of the three radial mockups (#145), from serve_radial.py on a SNAPSHOT copy of league data.

Usage: PREVIEW_URL=http://127.0.0.1:<port> HITTER=<id> BIG_HITTER=<id> PITCHER=<id> NO_ROWS=<id> NOGATE_HITTER=<id> \
       SOFAR_SEASON=<a season the hitter has under 50 balls> NOGATE_SEASON=<a season whose contact model failed> python radial_shots.py <out dir>

Desktop shots are cropped to the card; the 390 px shots are the REAL page at a 390 px viewport, not clipped or restyled. The player page
does not stack its columns at that width and is wider than the viewport (issue #141), so they show what the viewport reaches after
scrolling to the card, not a card that fits. Prints the card's height and any page errors as JSON.
"""
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ["PREVIEW_URL"]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
E = {k: os.environ[k] for k in ("HITTER", "BIG_HITTER", "PITCHER", "NO_ROWS", "NOGATE_HITTER", "SOFAR_SEASON", "NOGATE_SEASON")}
LOG = {}


def open_player(pg, pid, season=None):
    pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
    pg.wait_for_function("() => { const c = document.getElementById('batted-balls'); return !c || (!c.classList.contains('bbc-wait') && !c.hasAttribute('aria-busy')); }",
                         timeout=20000)
    pg.wait_for_timeout(900)
    if season:
        pg.locator("#batted-balls [data-bbc=season]").select_option(str(season))
        pg.wait_for_function("() => !document.getElementById('batted-balls').hasAttribute('aria-busy')")
        pg.wait_for_timeout(400)


def shot(pg, name, narrow, extra=0, scroll=True):
    el = pg.locator("#batted-balls")
    path = OUT / f"{name}-{'narrow' if narrow else 'desktop'}.png"
    if el.count() == 0:
        pg.evaluate("window.scrollTo(0, 500)")
        pg.screenshot(path=str(path))
        return
    if scroll:
        pg.evaluate("document.getElementById('batted-balls').scrollIntoView({block: 'start'})")
        pg.wait_for_timeout(150)
    if narrow:
        pg.screenshot(path=str(path))
        return
    box = el.bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    pg.screenshot(path=str(path), full_page=True, clip={"x": max(0, box["x"] + sx - 8), "y": max(0, box["y"] + sy - 8),
                                                        "width": box["width"] + 16, "height": box["height"] + 16 + extra})


def hover_busiest(pg, variant):
    sel = "#batted-balls svg.rad rect, #batted-balls svg.rad path.rad-cell.more" if variant == "R2" else "#batted-balls svg.rad circle.o-h, #batted-balls svg.rad circle.o-s"
    pg.evaluate("document.getElementById('batted-balls').scrollIntoView({block: 'start'})")
    pg.wait_for_timeout(150)
    loc = pg.locator(sel)
    b = loc.nth(min(2, loc.count() - 1)).bounding_box()
    pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    pg.wait_for_timeout(250)


with sync_playwright() as p:
    br = p.chromium.launch()
    for variant in ("R1", "R2", "R3"):
        for narrow in (False, True):
            ctx = br.new_context(viewport={"width": 390 if narrow else 1240, "height": 1200})
            ctx.add_cookies([{"name": "bbv", "value": variant, "url": BASE}])
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)) if "renderMyPicks" not in str(getattr(e, "stack", "")) else None)
            tag = f"{variant}-{'narrow' if narrow else 'desktop'}"
            for who, pid in (("hitter", E["HITTER"]), ("hitter-many-balls", E["BIG_HITTER"]), ("pitcher", E["PITCHER"])):
                open_player(pg, pid)
                shot(pg, f"{variant}-1-{who}", narrow)
                LOG[f"{tag}-{who}"] = round(pg.locator("#batted-balls").bounding_box()["height"])
            if not narrow:
                open_player(pg, E["HITTER"])
                hover_busiest(pg, variant)
                shot(pg, f"{variant}-2-hitter-hover", narrow, extra=60, scroll=False)
                open_player(pg, E["PITCHER"])
                hover_busiest(pg, variant)
                shot(pg, f"{variant}-2-pitcher-hover", narrow, extra=60, scroll=False)
                open_player(pg, E["HITTER"])
                pg.locator("#batted-balls summary").click()
                pg.wait_for_timeout(200)
                shot(pg, f"{variant}-3-hitter-numbers-open", narrow)
                open_player(pg, E["HITTER"], E["SOFAR_SEASON"])
                shot(pg, f"{variant}-4-hitter-below-fifty", narrow)
                open_player(pg, E["NOGATE_HITTER"], E["NOGATE_SEASON"])
                shot(pg, f"{variant}-5-hitter-gate-failed", narrow)
                open_player(pg, E["NO_ROWS"])
                shot(pg, f"{variant}-6-no-rows", narrow)
            LOG[f"{tag}-errors"] = errors
            ctx.close()
    br.close()
print(json.dumps(LOG, indent=1))
