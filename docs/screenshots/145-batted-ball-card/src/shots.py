"""Real-page screenshots of the player page's batted-ball card (#145), from a preview server on a SNAPSHOT copy of league data (never live data).

Usage: PREVIEW_URL=http://127.0.0.1:<port> python shots.py <output dir>
Optional: HITTER=<player id> PITCHER=<player id> NO_ROWS=<player id with no aggregate rows> NOGATE_HITTER=<a hitter with 50+ balls in the stand-in seasons>

The desktop shots are cropped to the card (and, for placement, to the page's right column). The 390 px shots are of the REAL page at a
390 px viewport, NOT clipped or restyled: the player page's two overview columns do not stack at that width and the page is wider than the
viewport (issue #141), so the card is reached by scrolling the page sideways. The shot is the viewport after scrolling the card into view, and
whatever the page shows around it is in the picture. The card itself is not what overflows; its panel is as wide as its column.

The sample holds one real season of plate appearances. The earlier seasons are LAYOUT-ONLY stand-ins in the snapshot copy: one is the real
season's first half relabelled, the other is that with the contact-model figures removed (see prep_snapshot.py).
"""
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PREVIEW_URL", "http://127.0.0.1:5063")
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
HITTER, PITCHER, NO_ROWS, NOGATE_HITTER = (int(os.environ.get(k, d)) for k, d in (("HITTER", 232), ("PITCHER", 48899), ("NO_ROWS", 2), ("NOGATE_HITTER", 36935)))
LOG = {}


def open_player(pg, pid, wait_card=True):
    pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
    if wait_card:
        pg.wait_for_selector("#batted-balls:not([hidden]) .bbc-head, #batted-balls:not([hidden]) .bbc-sofar")
    pg.wait_for_timeout(1200)


def shot_card(pg, name, narrow, below=0):
    el = pg.locator("#batted-balls")
    el.scroll_into_view_if_needed()
    pg.wait_for_timeout(150)
    path = OUT / f"{name}-{'narrow' if narrow else 'desktop'}.png"
    if narrow:                                   # the real viewport, as the page lays itself out at 390 px
        pg.screenshot(path=str(path))
    else:
        box = el.bounding_box()
        sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
        pg.screenshot(path=str(path), full_page=True, clip={"x": max(0, box["x"] + sx - 8), "y": max(0, box["y"] + sy - 8),
                                                            "width": box["width"] + 16, "height": box["height"] + 16 + below})


def choose(pg, season):
    pg.locator("#batted-balls select.bbc-season").select_option(str(season))
    pg.wait_for_function("() => !document.getElementById('batted-balls').hasAttribute('aria-busy')")
    pg.wait_for_timeout(300)


def hover(pg, sel):
    b = pg.locator(sel).first.bounding_box()
    pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    pg.wait_for_timeout(250)


with sync_playwright() as p:
    b = p.chromium.launch()
    for narrow in (False, True):
        tag = "narrow" if narrow else "desktop"
        vp = {"width": 390 if narrow else 1240, "height": 1200}
        ctx = b.new_context(viewport=vp)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        for who, pid in (("hitter", HITTER), ("pitcher", PITCHER)):
            open_player(pg, pid)
            if who == "hitter":
                card = pg.locator("#batted-balls").bounding_box()
                LOG[tag] = {"documentScrollWidth": pg.evaluate("document.documentElement.scrollWidth"), "viewport": vp["width"],
                            "cardWidth": round(card["width"]), "cardHeight": round(card["height"])}
            shot_card(pg, f"1-{who}-default", narrow)
            pg.mouse.move(5, 5)
            hover(pg, "#batted-balls svg rect.bbc-seg")
            shot_card(pg, f"2-{who}-hover-ribbon", narrow, below=60)
            pg.mouse.move(5, 5)
            hover(pg, "#batted-balls svg circle.bbc-dot")
            shot_card(pg, f"3-{who}-hover-gauge", narrow, below=90)
            pg.mouse.move(5, 5)
            pg.locator("#batted-balls summary").click()
            shot_card(pg, f"4-{who}-numbers-open", narrow)
        # states, from the hitter's own season menu
        open_player(pg, HITTER)
        choose(pg, 2033)
        shot_card(pg, "5-hitter-below-fifty-balls", narrow)
        open_player(pg, NOGATE_HITTER)
        choose(pg, 2032)
        shot_card(pg, "6-hitter-season-without-contact-model", narrow)
        # the page around the card, desktop only: where it sits
        if not narrow:
            open_player(pg, HITTER)
            col = pg.locator("#tab-overview .columns .panel-stack").nth(1)
            bb = col.bounding_box()
            sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
            pg.screenshot(path=str(OUT / "7-placement-desktop.png"), full_page=True,
                          clip={"x": bb["x"] + sx, "y": bb["y"] + sy, "width": bb["width"], "height": min(bb["height"], 1900)})
        # a player with no aggregate rows: no card, no error
        pg.goto(f"{BASE}/player/{NO_ROWS}", wait_until="domcontentloaded")
        pg.wait_for_timeout(1000)
        LOG[tag]["no_rows_card_present"] = pg.locator("#batted-balls").count() > 0
        pg.screenshot(path=str(OUT / f"8-no-rows-{tag}.png"))
        LOG[tag]["errors"] = errs
        ctx.close()
    b.close()
print(json.dumps(LOG, indent=1))
