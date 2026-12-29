"""Screenshots of the real pitcher Recent form panel on a COPY of a league (never live data).

    1. Copy a league database with ingested at-bats into a temp data dir (sqlite backup, not a file copy of a live WAL).
    2. Start the app on it:  STATSPP_DATA_DIR=<tmp> STATSPP_LEAGUE=<slug> python serve.py <port>
    3. python shoot.py http://127.0.0.1:<port> OUT_DIR STARTER_PID RELIEVER_PID SHORT_PID

Two widths. "desktop" is a 1240 px window and the capture is the panel and its open menu. "forced-374-column" is NOT the page at
a phone width: the page itself is wider than a 390 px window (about 844 px, on every route; known issue #141), so these shots
force the panel into a 374 px column (plus 8 px each side, a 390 px capture, asserted from the PNG header) to show how the
panel itself lays out on a phone. They do not show that the real page fits a phone, because it does not.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE, OUT = sys.argv[1], Path(sys.argv[2])
STARTER, RELIEVER, SHORT = int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
OUT.mkdir(parents=True, exist_ok=True)
COLUMN = "forced-374-column"


def doc_box(pg, loc):
    b = loc.bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    return {"x": b["x"] + sx, "y": b["y"] + sy, "width": b["width"], "height": b["height"]}


def shot(pg, name, narrow, menu=False):
    box = doc_box(pg, pg.locator("#recent-form"))
    y1 = box["y"] + box["height"]
    if menu:
        m = doc_box(pg, pg.locator("[data-rf=menu]"))
        y1 = max(y1, m["y"] + m["height"])
    pad = 8
    x, w = (max(0, box["x"] - pad), 390) if narrow else (max(0, box["x"] - pad), box["width"] + 2 * pad)
    pg.screenshot(path=str(OUT / f"{name}.png"), full_page=True,
                  clip={"x": x, "y": max(0, box["y"] - pad), "width": w, "height": y1 - box["y"] + 2 * pad})
    width = int.from_bytes((OUT / f"{name}.png").read_bytes()[16:20], "big")
    if narrow:
        assert width == 390, (name, width)


def hover(pg, fraction=0.6):
    pg.evaluate("document.querySelector('#recent-form [data-rf=chart]').scrollIntoView({block: 'center', inline: 'center'})")
    pg.wait_for_timeout(250)
    b = pg.locator("#recent-form [data-rf=chart] svg").bounding_box()
    x = min(b["x"] + b["width"] * fraction, pg.evaluate("innerWidth") - 40)
    pg.mouse.move(x - 30, b["y"] + b["height"] / 2)
    pg.mouse.move(x, b["y"] + b["height"] / 2, steps=5)
    pg.wait_for_timeout(100)


with sync_playwright() as p:
    br = p.chromium.launch()
    for label, width in (("desktop", 1240), (COLUMN, 390)):
        for who, pid in (("starter", STARTER), ("reliever", RELIEVER), ("short-series", SHORT)):
            ctx = br.new_context(viewport={"width": width, "height": 1000})
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
            pg.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
            pg.wait_for_timeout(300)
            narrow = label == COLUMN
            if narrow:
                pg.add_style_tag(content="#recent-form { width: 374px; box-sizing: border-box; }")
            pg.locator("#recent-form").scroll_into_view_if_needed()
            pg.wait_for_timeout(250)
            shot(pg, f"{who}-default-{label}", narrow)
            hover(pg)
            assert pg.locator("#recent-form .rf-tip").is_visible()
            shot(pg, f"{who}-hover-{label}", narrow)
            pg.mouse.move(2, 2)
            pg.click("[data-rf=win-btn]")
            pg.wait_for_timeout(150)
            shot(pg, f"{who}-window-menu-{label}", narrow, menu=True)
            pg.keyboard.press("Escape")
            if who != "short-series":
                pg.click("[data-rf=stat-btn]")
                pg.wait_for_timeout(150)
                shot(pg, f"{who}-stat-menu-{label}", narrow, menu=True)
                pg.keyboard.press("Escape")
                pg.click("[data-rf=stat-btn]")
                pg.click("[data-stat=fip]")
                pg.wait_for_selector("#recent-form .rf-sum")
                pg.wait_for_timeout(250)
                shot(pg, f"{who}-fip-{label}", narrow)
                hover(pg, 0.4)
                shot(pg, f"{who}-fip-hover-{label}", narrow)
            print(who, label, "errors:", errs)
            ctx.close()
    br.close()
