"""Real-page screenshots of the wired Advanced tab (placement C), desktop and 390 px wide, from a preview server on a SNAPSHOT copy of
league data (never live data).

Usage: PREVIEW_URL=http://127.0.0.1:<port> python shots.py <output dir>

The 390 px shots are of the REAL, unmodified page at a 390 px viewport (cropped to 390 px wide). The page itself is wider than the
viewport on every route (a known, separate issue recorded in tests/ui_axe_baseline.json); the Advanced panel is 342 px wide and fits.
The sample has one real season of plate appearances. Its earlier season is a LAYOUT-ONLY STAND-IN: the first half of the real season
relabelled in the snapshot copy.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PREVIEW_URL", "http://127.0.0.1:5059")
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
LOG = {}
HARD = "Hard-hit % (league's top quarter)"
HARD_ALLOWED = "Hard-hit % allowed (league's top quarter)"
GAP = "Luck gap (wOBA \u2212 xwOBA)"


def open_advanced(pg):
    pg.goto(f"{BASE}/league#advanced", wait_until="domcontentloaded")
    pg.wait_for_selector("#adv-chart", state="attached")
    pg.evaluate("[...document.querySelectorAll('[id=t-advanced]')].forEach(e => e.click())")
    pg.wait_for_selector("#adv-chart", state="visible")
    pg.wait_for_timeout(500)


def pick(pg, x, y=None):
    pg.select_option("#adv-x", x)
    if y:
        if pg.is_visible("#adv-add"):
            pg.click("#adv-add")
        pg.select_option("#adv-y", y)
    pg.wait_for_timeout(300)


def shot(pg, name, narrow):
    el = pg.locator("#tab-advanced .panel")
    path = OUT / f"{name}-{'narrow' if narrow else 'desktop'}.png"
    box = el.bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    clip = {"x": max(0, box["x"] + sx - 8), "y": max(0, box["y"] + sy - 8), "width": 390 if narrow else min(1240, box["width"] + 16),
            "height": box["height"] + 16}
    if narrow:
        clip["x"] = 0
    pg.screenshot(path=str(path), full_page=True, clip=clip)
    w = int.from_bytes(path.read_bytes()[16:20], "big")
    assert not narrow or w == 390, (name, w)
    return w


def settle(pg, season):
    pg.wait_for_function(f"document.getElementById('advs-year').textContent === '{season}' && !document.getElementById('adv-season-bar').hasAttribute('aria-busy')")
    pg.wait_for_timeout(300)


def step_to(pg, season):
    pg.click("#advs-prev" if season == "2033" else "#advs-next")
    settle(pg, season)


with sync_playwright() as p:
    b = p.chromium.launch()
    for narrow in (False, True):
        ctx = b.new_context(viewport={"width": 390 if narrow else 1240, "height": 1100})
        pg = ctx.new_page()
        errs, bad = [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("response", lambda r: bad.append((r.status, r.url)) if r.status >= 400 else None)
        open_advanced(pg)
        tag = "narrow" if narrow else "desktop"
        LOG[tag] = {"documentScrollWidth": pg.evaluate("document.documentElement.scrollWidth"),
                    "panelWidth": pg.evaluate("document.querySelector('#tab-advanced .panel').getBoundingClientRect().width"),
                    "panelOverflow": pg.evaluate("(() => { const e = document.querySelector('#tab-advanced .panel'); return e.scrollWidth - e.clientWidth; })()")}
        pick(pg, HARD)
        shot(pg, "1-default-2034-hard-hit", narrow)
        step_to(pg, "2033")
        shot(pg, "2-earlier-season-2033-standin-hard-hit", narrow)
        pick(pg, "Avg exit velo", "OPS")
        shot(pg, "3-scatter-exit-velo-vs-ops-2033-standin", narrow)
        step_to(pg, "2034")
        pick(pg, "Barrel %", GAP)
        shot(pg, "4-scatter-barrel-vs-luck-gap-2034", narrow)
        pg.click("#adv-rm")
        pg.evaluate("document.getElementById('adv-pit').click()")
        pg.wait_for_timeout(300)
        pick(pg, HARD_ALLOWED)
        shot(pg, "5-pitchers-hard-hit-allowed-2034", narrow)
        LOG[tag]["pitcher_slider_label"] = pg.inner_text("#adv-thlabel")
        pg.evaluate("document.getElementById('adv-bat').click()")
        pg.wait_for_timeout(300)
        pick(pg, "xwOBA on contact")
        shot(pg, "6-hitters-xwoba-ticks-2034", narrow)
        # keyboard focus on the stepper: Tab order, so the ring is a real :focus-visible
        pg.focus("#advs-next")
        pg.keyboard.press("Shift+Tab")
        LOG[tag]["focused"] = pg.evaluate("document.activeElement.id")
        shot(pg, "7-keyboard-focus-on-stepper", narrow)
        # error state: the next season request fails
        pg.route("**/api/league/advanced?season=2033", lambda route: route.fulfill(status=500, body="{}"))
        pg.click("#advs-prev")
        pg.wait_for_selector(".advs-retry")
        LOG[tag]["focus_after_failure"] = pg.evaluate("document.activeElement.className")
        shot(pg, "8-failed-request-keeps-2034-with-try-again", narrow)
        pg.unroute("**/api/league/advanced?season=2033")
        pg.keyboard.press("Enter")
        settle(pg, "2033")
        LOG[tag]["focus_after_retry"] = pg.evaluate("document.activeElement.id")
        shot(pg, "9-after-try-again-2033-standin", narrow)
        LOG[tag]["errors"] = errs
        LOG[tag]["bad_responses"] = [x for x in bad if x[0] != 500]
        ctx.close()
    b.close()
hashes = {}
for f in sorted(OUT.glob("*.png")):
    hashes.setdefault(hashlib.sha1(f.read_bytes()).hexdigest(), []).append(f.name)
LOG["duplicate_images"] = [v for v in hashes.values() if len(v) > 1]
print(json.dumps(LOG, indent=1))
