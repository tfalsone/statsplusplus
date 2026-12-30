"""Real-page screenshots of the Statcast tab (#145), from serve.py on a SNAPSHOT copy of league data.

Usage: PREVIEW_URL=http://127.0.0.1:<port> HITTER=<id> BIG_HITTER=<id> SMALL_HITTER=<id> PITCHER=<id> DENSE_PITCHER=<id> NO_ROWS=<id> python shots.py <out dir>

HITTER and PITCHER have a few hundred balls (a dot each), BIG_HITTER over 500, SMALL_HITTER under 100, DENSE_PITCHER over 700 balls (drawn as counts
per bin), NO_ROWS has no batted-ball rows (no Statcast tab). Desktop shots are cropped to the card (or the page); the 390 px shots are the REAL page at
a 390 px viewport, not clipped or restyled. The page is wider than the viewport at that width because of its header (issue #141), which is on every
page; the tab bar scrolls inside itself and the card fits inside its own column. Prints the page, card and tab-bar widths and any page or console errors as JSON.
"""
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ["PREVIEW_URL"]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
E = {k: os.environ[k] for k in ("HITTER", "BIG_HITTER", "SMALL_HITTER", "PITCHER", "DENSE_PITCHER", "NO_ROWS")}
LOG: dict = {"errors": []}


def new_page(br, narrow):
    ctx = br.new_context(viewport={"width": 390 if narrow else 1240, "height": 1100})
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: LOG["errors"].append("pageerror: " + str(e)))
    pg.on("console", lambda m: LOG["errors"].append("console: " + m.text) if m.type == "error" else None)
    return ctx, pg


def open_card(pg, pid):
    pg.goto(f"{BASE}/player/{pid}/statcast", wait_until="domcontentloaded")
    pg.wait_for_selector("#batted-balls svg.sc-map", timeout=20000)
    pg.wait_for_timeout(500)


def press(pg, names):
    for n in names:
        pg.locator(f'#batted-balls .sc-chip[data-o="{n}"]').click()
    pg.wait_for_timeout(150)


def shot(pg, name, narrow, tag):
    path = OUT / f"{name}-{'narrow' if narrow else 'desktop'}.png"
    if narrow:
        pg.evaluate("document.getElementById('batted-balls').scrollIntoView({block: 'start'})")
        pg.wait_for_timeout(120)
        pg.screenshot(path=str(path))
        return
    box = pg.locator("#batted-balls").bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    pg.screenshot(path=str(path), full_page=True, clip={"x": max(0, box["x"] + sx - 8), "y": max(0, box["y"] + sy - 8), "width": box["width"] + 16, "height": box["height"] + 16})


def widths(pg, key):
    LOG[key] = pg.evaluate("""() => { const c = document.getElementById('batted-balls'); return {scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth, cardOverflow: c.scrollWidth - c.clientWidth, cardHeight: Math.round(c.getBoundingClientRect().height),
      tabBar: (() => { const b = document.querySelector('.tab-bar-scroll'); return {clientWidth: b.clientWidth, scrollWidth: b.scrollWidth, scrollLeft: Math.round(b.scrollLeft)}; })()}; }""")


with sync_playwright() as p:
    br = p.chromium.launch()
    for narrow in (False, True):
        tag = "narrow" if narrow else "desktop"
        ctx, pg = new_page(br, narrow)
        for who, pid in (("hitter", E["HITTER"]), ("pitcher", E["PITCHER"]), ("hitter-over-500-balls", E["BIG_HITTER"]), ("hitter-under-100-balls", E["SMALL_HITTER"]),
                         ("pitcher-over-700-balls-as-bins", E["DENSE_PITCHER"])):
            open_card(pg, pid)
            widths(pg, f"{who}-{tag}")
            shot(pg, f"1-statcast-{who}", narrow, tag)
            if not narrow and who == "hitter":
                pg.screenshot(path=str(OUT / "2-statcast-whole-page-hitter-desktop.png"), full_page=True)
        # the key's states
        open_card(pg, E["HITTER"])
        press(pg, ["o"])
        shot(pg, "3-key-outs-hidden", narrow, tag)
        press(pg, ["s", "d", "t"])
        shot(pg, "4-key-only-home-runs", narrow, tag)
        pg.locator("#batted-balls .sc-all").click()
        pg.wait_for_timeout(100)
        shot(pg, "5-key-show-all", narrow, tag)
        open_card(pg, E["DENSE_PITCHER"])
        press(pg, ["o"])
        shot(pg, "6-bins-outs-hidden", narrow, tag)
        if not narrow:
            open_card(pg, E["HITTER"])
            dot = pg.locator("#batted-balls svg.sc-map circle.sc-dot.o-h").nth(2)
            b = dot.bounding_box()
            pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
            pg.wait_for_timeout(250)
            shot(pg, "7-hover-dot", narrow, tag)
            row = pg.locator("#batted-balls .sc-ckey li").first.bounding_box()
            pg.mouse.move(row["x"] + 40, row["y"] + row["height"] / 2)
            pg.wait_for_timeout(250)
            shot(pg, "8-hover-class-key", narrow, tag)
            open_card(pg, E["HITTER"])
            pg.locator("#batted-balls summary").click()
            pg.wait_for_timeout(200)
            shot(pg, "9-numbers-open", narrow, tag)
        ctx.close()
        # the player page after the move, and a player with no rows
        ctx, pg = new_page(br, narrow)
        for who, pid in (("hitter", E["HITTER"]), ("pitcher", E["PITCHER"])):
            pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
            pg.wait_for_selector("#sc-teaser:not([hidden])", timeout=20000)
            pg.wait_for_timeout(1200)
            LOG[f"player-page-{who}-{tag}"] = pg.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
            pg.evaluate("document.getElementById('sc-teaser').scrollIntoView({block: 'center'})")
            pg.wait_for_timeout(150)
            pg.screenshot(path=str(OUT / f"10-player-page-{who}-teaser-{tag}.png"))
        pg.goto(f"{BASE}/player/{E['NO_ROWS']}", wait_until="domcontentloaded")
        pg.wait_for_timeout(1500)
        LOG[f"no-rows-has-tab-{tag}"] = pg.locator(".tab-bar a.tab", has_text="Statcast").count()
        LOG[f"no-rows-has-teaser-{tag}"] = pg.locator("#sc-teaser:not([hidden])").count()
        ctx.close()
    br.close()
LOG["errors"] = sorted(set(LOG["errors"]))
print(json.dumps(LOG, indent=1))
