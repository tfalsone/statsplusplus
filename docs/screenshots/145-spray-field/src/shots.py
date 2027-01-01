"""Real-page screenshots of the zone field card (#145), from serve.py's synthetic fixture league.

Usage: PREVIEW_URL=http://127.0.0.1:<port> python shots.py <out dir>

Desktop shots (1240 px) are cropped to the card; the 390 px shots are the real page at a 390 px viewport. Prints the widths and any page or console errors as JSON.
"""
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ["PREVIEW_URL"]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
LOG: dict = {"errors": []}
PLAYERS = (("hitter-right-handed", 100), ("hitter-left-handed", 103), ("hitter-early-season-25-balls", 200), ("pitcher", 101))


def open_page(br, pid, narrow):
    ctx = br.new_context(viewport={"width": 390 if narrow else 1240, "height": 1100})
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: LOG["errors"].append("pageerror: " + str(e)) if "renderMyPicks" not in str(getattr(e, "stack", "")) else None)
    pg.on("console", lambda m: LOG["errors"].append("console: " + m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    pg.goto(f"{BASE}/player/{pid}/statcast", wait_until="domcontentloaded")
    pg.wait_for_selector("#zone-field:not([hidden]) svg.zf-svg", timeout=20000)
    pg.wait_for_timeout(400)
    return ctx, pg


def shot(pg, name, narrow, sel="#zone-field"):
    path = OUT / f"{name}-{'narrow' if narrow else 'desktop'}.png"
    if narrow:
        pg.evaluate(f"document.querySelector('{sel}').scrollIntoView({{block: 'start'}})")
        pg.wait_for_timeout(120)
        pg.screenshot(path=str(path))
        return
    box = pg.locator(sel).bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    pg.screenshot(path=str(path), full_page=True, clip={"x": max(0, box["x"] + sx - 8), "y": max(0, box["y"] + sy - 8), "width": box["width"] + 16, "height": box["height"] + 16})


def widths(pg, key):
    LOG[key] = pg.evaluate("""() => { const c = document.getElementById('zone-field'); return {scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth, cardOverflow: c.scrollWidth - c.clientWidth, cardHeight: Math.round(c.getBoundingClientRect().height)}; }""")


with sync_playwright() as p:
    br = p.chromium.launch()
    for narrow in (False, True):
        tag = "narrow" if narrow else "desktop"
        for who, pid in PLAYERS:
            ctx, pg = open_page(br, pid, narrow)
            widths(pg, f"{who}-{tag}")
            shot(pg, f"1-field-{who}", narrow)
            if who == "hitter-early-season-25-balls":
                shot(pg, "6-early-season-card-vs-all-keeps-its-floor", narrow, "#batted-balls")
                pg.locator("#batted-balls .bbc-hb[data-hand=R]").click()
                pg.wait_for_selector("#batted-balls svg.sc-map")
                pg.wait_for_timeout(400)
                shot(pg, "7-early-season-card-vs-RHP-draws-what-it-has", narrow, "#batted-balls")
            if who == "hitter-right-handed":
                pg.locator("#batted-balls .bbc-hb[data-hand=L]").click()
                pg.wait_for_selector("#zone-field .zf-col[data-hand=R].zf-dim")
                pg.wait_for_timeout(500)
                shot(pg, "2-toggle-vs-LHP-dims-the-other-field", narrow)
                if not narrow:
                    shot(pg, "3-toggle-vs-LHP-batted-ball-card", narrow, "#batted-balls")
                    pg.locator("#batted-balls .bbc-hb[data-hand=all]").click()
                    pg.wait_for_function("() => document.querySelectorAll('#zone-field .zf-col.zf-dim').length === 0")
                    cells = pg.locator("#zone-field .zf-cell.zf-more")
                    cells.nth(min(3, cells.count() - 1)).hover(force=True)
                    pg.wait_for_timeout(200)
                    shot(pg, "4-hover-a-cell", narrow)
                    pg.screenshot(path=str(OUT / "5-whole-page-hitter-desktop.png"), full_page=True)
            ctx.close()
    br.close()
(OUT / "_measurements.json").write_text(json.dumps(LOG, indent=1))
print(json.dumps(LOG, indent=1))
