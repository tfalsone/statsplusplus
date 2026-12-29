"""Write the standalone mockup pages and screenshot them (desktop 1240 px, phone exactly 390 px). Mockups only.

    /home/thomas/projects/statsplusplus/.venv/bin/python render.py PAYLOAD_DIR OUT_DIR

Each page loads the app's own style.css, the panel markup of web/templates/_recent_form.html, a stubbed window.fetch that
answers from the embedded payloads, and either production's web/static/recent_form.js ("before") or the prototype copy in
proto/ (options a, b, c). The pages live in OUT_DIR/mockups/ and open straight from disk.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PAY, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
HERE = Path(__file__).resolve().parent
PAGES = OUT / "mockups"
PAGES.mkdir(parents=True, exist_ok=True)
STYLE = "../../../../web/static/style.css"
PLAYERS = {48899: "starter", 19333: "reliever", 622: "reliever-short"}
OPTIONS = {"before": "production today", "a": "a: one point per batter faced, x is batters faced",
           "b": "b: one point per appearance, x is the date", "c": "c: per batter faced, appearance ticks"}

TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="{style}">
<link rel="stylesheet" href="{css}">
<style>body {{ padding: 8px; }} .wrap {{ max-width: 760px; margin: 0 auto; }} .cap {{ color: var(--text-dim); font-size: 11px; margin: 0 0 6px; }}</style>
</head><body><div class="wrap">
<p class="cap">MOCKUP, not the app: {caption}</p>
<section class="panel rf" id="recent-form" aria-labelledby="rf-title" data-endpoint="/api/mock" hidden>
  <h2><span class="rf-title" id="rf-title">Recent form</span>
    <button type="button" class="rf-info" data-rf="info" hidden aria-expanded="false" aria-controls="rf-note" aria-label="What does this mean?">?</button></h2>
  <div data-rf="body" aria-live="polite"></div>
  <p class="rf-note" id="rf-note" data-rf="note" hidden></p>
</section></div>
<script>
var PAYLOADS = {payloads};
window.fetch = function (url) {{
  var q = new URL(url, 'http://x').searchParams, w = q.get('window'), s = q.get('stat') || 'woba';
  var d = w === null ? PAYLOADS['default'] : PAYLOADS[w + ':' + s];
  if (w === null && s !== 'woba') {{ d = PAYLOADS[PAYLOADS['default'].default_window + ':' + s]; }}
  var ok = !!d && d.available !== false;
  return Promise.resolve({{ ok: ok || !d, status: d ? 200 : 400, json: function () {{ return Promise.resolve(d || {{ available: false }}); }} }});
}};
</script>
<script src="{js}"></script>
</body></html>
"""


def write_pages():
    for pid, who in PLAYERS.items():
        for opt, caption in OPTIONS.items():
            payloads = json.loads((PAY / f"payload_{pid}_{opt}.json").read_text())
            js, css = ("../../../../web/static/recent_form.js", "../../../../web/static/recent_form.css") if opt == "before" \
                else ("../src/proto/recent_form.js", "../src/proto/recent_form.css")
            html = TEMPLATE.format(title=f"{who} {opt}", style=STYLE, css=css, js=js, caption=f"{who}, option {caption}",
                                   payloads=json.dumps(payloads))
            (PAGES / f"{who}-{opt}.html").write_text(html)


def box(pg, loc):
    b = loc.bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    return {"x": b["x"] + sx, "y": b["y"] + sy, "width": b["width"], "height": b["height"]}


def shot(pg, path, narrow, menu=False):
    b = box(pg, pg.locator("#recent-form"))
    y0, y1 = b["y"], b["y"] + b["height"]
    if menu:
        m = box(pg, pg.locator("[data-rf=menu]"))
        y1 = max(y1, m["y"] + m["height"])
    pad = 8
    clip = ({"x": 0, "y": max(0, y0 - pad), "width": 390, "height": y1 - y0 + 2 * pad} if narrow else
            {"x": b["x"] - pad, "y": max(0, y0 - pad), "width": b["width"] + 2 * pad, "height": y1 - y0 + 2 * pad})
    pg.screenshot(path=str(path), full_page=True, clip=clip)
    width = int.from_bytes(path.read_bytes()[16:20], "big")
    if narrow:
        assert width == 390, (path.name, width)


def hover(pg, fraction):
    pg.evaluate("document.querySelector('#recent-form [data-rf=chart]').scrollIntoView({block: 'center'})")
    b = pg.locator("#recent-form [data-rf=chart] svg").bounding_box()
    x = b["x"] + b["width"] * fraction
    pg.mouse.move(x - 20, b["y"] + b["height"] / 2)
    pg.mouse.move(x, b["y"] + b["height"] / 2, steps=5)
    pg.wait_for_timeout(100)


def main():
    write_pages()
    shots = OUT
    errs = []
    plan = []                                   # (who, option, states)
    for opt in OPTIONS:
        plan.append(("starter", opt, ("default", "hover", "window-menu")))
        plan.append(("reliever", opt, ("default", "hover")))
    plan.append(("starter", "a", ("stat-menu", "fip-hover")))
    plan.append(("reliever", "a", ("stat-menu",)))
    plan.append(("reliever-short", "a", ("default", "hover")))
    plan.append(("starter", "c", ("fip-hover",)))
    with sync_playwright() as p:
        br = p.chromium.launch()
        for label, width in (("desktop", 1240), ("narrow", 390)):
            for who, opt, states in plan:
                for st in states:
                    ctx = br.new_context(viewport={"width": width, "height": 900})     # a fresh context: nothing remembered
                    pg = ctx.new_page()
                    pg.on("pageerror", lambda e: errs.append(str(e)))
                    pg.goto(f"file://{PAGES}/{who}-{opt}.html")
                    pg.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
                    pg.wait_for_timeout(150)
                    name = shots / f"{who}-{opt}-{st}-{label}.png"
                    narrow = label == "narrow"
                    if st.startswith("fip"):
                        pg.click("[data-rf=stat-btn]")
                        pg.click("[data-stat=fip]")
                        pg.wait_for_selector("#recent-form .rf-sum")
                        pg.wait_for_timeout(100)
                    if st in ("hover", "fip-hover"):
                        hover(pg, 0.55)
                        assert pg.locator("#recent-form .rf-tip").is_visible()
                        shot(pg, name, narrow)
                    elif st == "window-menu":
                        pg.click("[data-rf=win-btn]")
                        pg.wait_for_timeout(100)
                        shot(pg, name, narrow, menu=True)
                    elif st == "stat-menu":
                        pg.click("[data-rf=stat-btn]")
                        pg.wait_for_timeout(100)
                        shot(pg, name, narrow, menu=True)
                    else:
                        shot(pg, name, narrow)
                    ctx.close()
        br.close()
    print("errors:", errs)


main()
