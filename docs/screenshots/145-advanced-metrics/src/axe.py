"""axe-core WCAG AA run on the Advanced tab of the preview server (stepper visible), desktop and narrow; only the new bar is reported in detail."""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

AXE = Path("/tmp/axe145/package/axe.min.js").read_text()
out = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for w in (1240, 390):
        pg = b.new_page(viewport={"width": w, "height": 1000})
        pg.goto("http://127.0.0.1:5059/league#advanced", wait_until="load")
        pg.evaluate("document.getElementById('t-advanced').click()")
        pg.wait_for_selector("#adv-chart", state="visible")
        pg.select_option("#adv-x", "Hard-hit %")
        pg.add_script_tag(content=AXE)
        res = pg.evaluate("axe.run('#tab-advanced', {runOnly: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']})")
        out[w] = {"all": [(v["id"], v["impact"], len(v["nodes"])) for v in res["violations"]],
                  "in_season_bar": [(v["id"], v["impact"], [n["target"] for n in v["nodes"] if "advs" in json.dumps(n["target"])]) for v in res["violations"]
                                    if any("advs" in json.dumps(n["target"]) for n in v["nodes"])]}
    b.close()
print(json.dumps(out, indent=1))
