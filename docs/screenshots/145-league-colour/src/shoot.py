"""Before/after screenshots of the Recent form line and verdict on a COPY of a league (never live data).

    1. Copy a league database with ingested at-bats into a temp data dir (sqlite backup).
    2. Serve the code under test on it:  STATSPP_DATA_DIR=<tmp> STATSPP_LEAGUE=<slug> python serve.py <port>
    3. python shoot.py http://127.0.0.1:<port> OUT_DIR LABEL HITTER_PID PITCHER_PID

LABEL is "before" (the colour rule of the previous release: against his own season) or "after" (against the league).
The players are a hitter and a pitcher who are clearly better than the league average in every one of their 100-window
points and still have stretches the old rule paints blue. Captures are the panel, in a 1240 px window.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE, OUT, LABEL = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
HITTER, PITCHER = int(sys.argv[4]), int(sys.argv[5])
OUT.mkdir(parents=True, exist_ok=True)


def doc_box(pg, loc):
    b = loc.bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    return {"x": b["x"] + sx, "y": b["y"] + sy, "width": b["width"], "height": b["height"]}


def shot(pg, name):
    box = doc_box(pg, pg.locator("#recent-form"))
    pad = 8
    pg.screenshot(path=str(OUT / f"{name}.png"), full_page=True,
                  clip={"x": max(0, box["x"] - pad), "y": max(0, box["y"] - pad), "width": box["width"] + 2 * pad, "height": box["height"] + 2 * pad})


with sync_playwright() as p:
    br = p.chromium.launch()
    for who, pid in (("hitter", HITTER), ("pitcher", PITCHER)):
        ctx = br.new_context(viewport={"width": 1240, "height": 1000})
        ctx.add_init_script("localStorage.setItem('statspp.recentForm', JSON.stringify({window: 100, stat: 'woba'}))")
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
        pg.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
        pg.locator("#recent-form").scroll_into_view_if_needed()
        pg.wait_for_timeout(300)
        shot(pg, f"{who}-{LABEL}")
        print(who, LABEL, "errors:", errs)
        ctx.close()
    br.close()
