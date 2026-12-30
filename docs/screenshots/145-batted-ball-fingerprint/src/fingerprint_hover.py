"""The two fingerprint hover shots (#145, card 3): the busiest cell of a hitter's and a pitcher's map, with its tooltip.

Usage: PREVIEW_URL=http://127.0.0.1:<port> HITTER=<player id> PITCHER=<player id> python fingerprint_hover.py <output dir>
The preview server must serve a SNAPSHOT copy of league data (see ../../145-batted-ball-card/src/serve_preview.py), never live data.
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PREVIEW_URL")
if not BASE or len(sys.argv) != 2:
    sys.exit(__doc__)
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
PLAYERS = [(who, int(os.environ[key])) for who, key in (("hitter", "HITTER"), ("pitcher", "PITCHER")) if os.environ.get(key)]
if not PLAYERS:
    sys.exit("set HITTER and/or PITCHER to a player id")

BUSIEST = """() => { const a = [...document.querySelectorAll('#batted-balls svg rect.bbc-cell')]; let bi = 0, bn = -1;
  a.forEach((e, i) => { const n = parseInt(e.getAttribute('data-tip').split(': ')[1]); if (n > bn) { bn = n; bi = i; } }); return bi; }"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    for who, pid in PLAYERS:
        pg = browser.new_page(viewport={"width": 1240, "height": 1000})
        pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
        pg.wait_for_selector("#batted-balls:not([hidden]) .bbc-head")
        pg.evaluate("document.getElementById('batted-balls').scrollIntoView({block: 'start'})")
        cell = pg.locator("#batted-balls svg rect.bbc-cell").nth(pg.evaluate(BUSIEST))
        box = cell.bounding_box()
        pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        pg.wait_for_timeout(150)
        bb = pg.locator("#batted-balls").bounding_box()            # viewport coordinates, the card scrolled into view
        pg.screenshot(path=str(OUT / f"2-{who}-hover-fingerprint-desktop.png"),
                      clip={"x": bb["x"], "y": bb["y"], "width": bb["width"], "height": min(bb["height"] + 40, 1000 - bb["y"])})
        print(who, pg.locator(".bbc-tip").inner_text())
    browser.close()
