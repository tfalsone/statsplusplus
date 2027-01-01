"""axe-core sweep of the Statcast tab WITH the zone field drawn (serve.py's fixture league has locations; ui_check.py's has none), at desktop and 390 px.

Usage: PREVIEW_URL=http://127.0.0.1:<port> AXE_JS=<path to axe.min.js> python axe.py   Prints the critical and serious violations of the field card and the toggle.
"""
import json
import os

from playwright.sync_api import sync_playwright

BASE, AXE = os.environ["PREVIEW_URL"], open(os.environ["AXE_JS"]).read()
out = {}
with sync_playwright() as p:
    br = p.chromium.launch()
    for width in (1240, 390):
        for pid in (100, 101, 200):
            pg = br.new_page(viewport={"width": width, "height": 1000})
            pg.goto(f"{BASE}/player/{pid}/statcast", wait_until="domcontentloaded")
            pg.wait_for_selector("#zone-field:not([hidden]) svg.zf-svg")
            pg.locator("#batted-balls .bbc-hb[data-hand=L]").click()
            pg.wait_for_selector("#zone-field .zf-col[data-hand=R].zf-dim")
            pg.add_script_tag(content=AXE)
            res = pg.evaluate("""async () => { const r = await axe.run(['#zone-field', '#batted-balls .bbc-hand'], {runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa']});
              return r.violations.filter(v => ['critical', 'serious'].includes(v.impact)).map(v => ({id: v.id, impact: v.impact, nodes: v.nodes.map(n => n.target.join(' ')).slice(0, 4)})); }""")
            out[f"{pid}@{width}"] = res
            pg.close()
    br.close()
print(json.dumps(out, indent=1))
