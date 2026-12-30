"""Real-page screenshots of the Overview's one Statcast line (#145), from serve.py (../../145-statcast-tab/src/serve.py) on a SNAPSHOT copy of league
data. Never live data.

Usage: PREVIEW_URL=http://127.0.0.1:<port> HITTER=<id> PITCHER=<id> SMALL_HITTER=<id under 50 balls> SMALL_PITCHER=<id under 50 balls> NO_ROWS=<id> python shots.py <out dir>

For each of a hitter and a pitcher: the season's Stats panel (with the line) and the whole Overview at 1240 px, and the panel at the real 390 px
viewport (the page is wider than 390 px on every page of the app, issue #141, so the panel is about 466 px wide there and does not overflow itself).
Then the empty states: a hitter and a pitcher under 50 batted balls and a player with no Statcast rows (no line, no gap, the panel as it was), and a
failed reply (the line is removed after it was shown held). Prints the measurements and any page or console errors as JSON.
"""
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ["PREVIEW_URL"]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
E = {k: os.environ[k] for k in ("HITTER", "PITCHER", "SMALL_HITTER", "SMALL_PITCHER", "NO_ROWS")}
LOG: dict = {"errors": []}
PANEL = "#tab-overview .panel:has(.snapshot-table)"


def new_page(br, narrow):
    ctx = br.new_context(viewport={"width": 390 if narrow else 1240, "height": 1000})
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: LOG["errors"].append("pageerror: " + str(e)))
    pg.on("console", lambda m: LOG["errors"].append("console: " + m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    return ctx, pg


def measure(pg):
    return pg.evaluate("""() => { const p = document.querySelector('#tab-overview .panel:has(.snapshot-table)'), l = document.getElementById('sc-line'), r = e => e.getBoundingClientRect();
      const pct = [...document.querySelectorAll('h2')].find(h => h.textContent.includes('Percentile Rankings'));
      return {panelHeight: Math.round(r(p).height), panelWidth: Math.round(r(p).width), panelOverflow: p.scrollWidth - p.clientWidth,
              lineHeight: l ? Math.round(r(l).height) : null, lineVisible: l ? getComputedStyle(l).visibility : null,
              lineText: l ? l.innerText.replace(/\\s+/g, ' ').trim() : null, lineAria: l ? l.querySelector('a').getAttribute('aria-label') : null,
              percentileTop: pct ? Math.round(r(pct).top + scrollY) : null, pageHeight: document.documentElement.scrollHeight,
              teaser: document.querySelectorAll('#sc-teaser, .sc-teaser').length}; }""")


def open_overview(pg, pid, wait_line=True):
    pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
    pg.wait_for_selector(PANEL, timeout=20000)
    if wait_line:
        pg.wait_for_selector("#sc-line:not(.sc-wait)", timeout=20000)
    else:
        pg.wait_for_timeout(2500)
    pg.wait_for_timeout(1200)


with sync_playwright() as p:
    br = p.chromium.launch()
    for narrow in (False, True):
        tag = "narrow" if narrow else "desktop"
        for who, pid in (("hitter", E["HITTER"]), ("pitcher", E["PITCHER"])):
            ctx, pg = new_page(br, narrow)
            open_overview(pg, pid)
            LOG[f"{who}-{tag}"] = measure(pg)
            pg.locator(PANEL).first.screenshot(path=str(OUT / f"1-{who}-stats-panel-{tag}.png"))
            if not narrow:
                pg.screenshot(path=str(OUT / f"2-{who}-whole-overview-{tag}.png"), full_page=True)
            ctx.close()
        for who, pid in (("under-50-hitter", E["SMALL_HITTER"]), ("under-50-pitcher", E["SMALL_PITCHER"]), ("no-statcast-data", E["NO_ROWS"])):
            ctx, pg = new_page(br, narrow)
            open_overview(pg, pid, wait_line=False)
            LOG[f"{who}-{tag}"] = {**measure(pg), "statcastTab": pg.locator(".tab-bar a.tab", has_text="Statcast").count()}
            pg.locator(PANEL).first.screenshot(path=str(OUT / f"3-{who}-stats-panel-{tag}.png"))
            ctx.close()
        # a failed reply: the line was held, then removed with no gap
        ctx, pg = new_page(br, narrow)
        held = []
        pg.route("**/api/player/*/batted-balls?brief=1*", lambda route: held.append(route))
        pg.goto(f"{BASE}/player/{E['HITTER']}", wait_until="domcontentloaded")
        pg.wait_for_selector("#sc-line.sc-wait", state="attached", timeout=20000)
        pg.wait_for_timeout(2500)
        before = measure(pg)
        held[0].fulfill(status=500, body="{}")
        pg.wait_for_selector("#sc-line", state="detached")
        pg.wait_for_timeout(300)
        LOG[f"failed-reply-{tag}"] = {"whileHeld": before, "afterRemoval": measure(pg)}
        pg.locator(PANEL).first.screenshot(path=str(OUT / f"4-failed-reply-removed-stats-panel-{tag}.png"))
        ctx.close()
    br.close()
LOG["errors"] = sorted(set(LOG["errors"]))
print(json.dumps(LOG, indent=1))
