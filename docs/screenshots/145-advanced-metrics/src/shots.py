"""Real-page screenshots of the wired Advanced tab (placement C), desktop and exactly 390 px, from the preview server on a SNAPSHOT copy.

The sample league has one real season of plate appearances (2034). Its 2033 batted-ball season is a LAYOUT-ONLY STAND-IN: the
first half of 2034 relabelled 2033 in the snapshot copy (the snapshot's own 2033 stat line is real but belongs to different balls).
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5059"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
LOG = {}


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
    pg.screenshot(path=str(path), full_page=True, clip=clip)
    w = int.from_bytes(path.read_bytes()[16:20], "big")
    assert not narrow or w == 390, (name, w)
    return w


def step_to(pg, season):
    pg.click("#advs-prev" if season == "2033" else "#advs-next")
    pg.wait_for_function(f"document.getElementById('advs-year').textContent === '{season}' && !document.getElementById('adv-season-bar').hasAttribute('aria-busy')")
    pg.wait_for_timeout(300)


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
        LOG[tag] = {"docScrollWidth": pg.evaluate("document.documentElement.scrollWidth")}
        if narrow:                                    # the page itself is wider than 390 at this width (known, not new): clip the panel
            pg.add_style_tag(content="#tab-advanced .panel { width: 374px; box-sizing: border-box; } #adv-wrap { max-width: 100% }")
            pg.wait_for_timeout(200)
        pick(pg, "Hard-hit %")
        shot(pg, "1-default-2034-hard-hit", narrow)
        step_to(pg, "2033")
        shot(pg, "2-season-2033-standin-hard-hit", narrow)
        pick(pg, "Avg exit velo", "OPS")
        shot(pg, "3-scatter-exit-velo-vs-ops-2033-standin", narrow)
        step_to(pg, "2034")
        pick(pg, "Barrel %", "wOBA \u2212 xwOBA gap")
        shot(pg, "4-scatter-barrel-vs-gap-2034", narrow)
        pg.click("#adv-rm")
        pg.evaluate("document.getElementById('adv-pit').click()")
        pg.wait_for_timeout(300)
        pick(pg, "Hard-hit % allowed")
        shot(pg, "5-pitchers-hard-hit-allowed-2034", narrow)
        pick(pg, "Ground-ball % allowed")
        LOG[tag]["pitcher_slider_label"] = pg.inner_text("#adv-thlabel")
        pg.evaluate("document.getElementById('adv-bat').click()")
        pg.wait_for_timeout(300)
        pick(pg, "xwOBA on contact")
        shot(pg, "6-hitters-xwoba-ticks-2034", narrow)
        # keyboard focus on the stepper
        pg.focus("#advs-prev")
        shot(pg, "7-focus-on-stepper", narrow)
        # error state: the next season request fails
        pg.route("**/api/league/advanced?season=2033", lambda route: route.fulfill(status=500, body="{}"))
        pg.click("#advs-prev")
        pg.wait_for_selector(".advs-retry")
        shot(pg, "8-error-keeps-2034-with-try-again", narrow)
        pg.unroute("**/api/league/advanced?season=2033")
        pg.click(".advs-retry")
        pg.wait_for_function("document.getElementById('advs-year').textContent === '2033'")
        LOG[tag]["after_retry_year"] = pg.inner_text("#advs-year")
        LOG[tag]["errors"] = errs
        LOG[tag]["bad_responses"] = [x for x in bad if x[0] != 500]
        ctx.close()
    b.close()
print(json.dumps(LOG, indent=1))
