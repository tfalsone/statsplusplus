import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    for name in ("long", "short"):
        for label, width in (("desktop", 1240), ("narrow", 390)):
            pg = b.new_page(viewport={"width": width, "height": 900})
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(f"file:///tmp/mock145b/v3/{name}-{label}.html")
            pg.wait_for_timeout(400)
            path = OUT / f"{'acuna' if name == 'long' else 'short-series'}-{label}.png"
            pg.screenshot(path=str(path), full_page=True)
            w = int.from_bytes(path.read_bytes()[16:20], "big")
            print(path.name, "width", w, "errors", errs)
            if label == "desktop":                       # a hover on the smoothed panel: the tooltip stays exact
                host = pg.locator(".panel .rf-chart").nth(2)
                bb = host.bounding_box()
                pg.mouse.move(bb["x"] + bb["width"] * 0.4, bb["y"] + 100)
                pg.mouse.move(bb["x"] + bb["width"] * 0.45, bb["y"] + 100, steps=4)
                pg.wait_for_timeout(100)
                hp = OUT / f"{'acuna' if name == 'long' else 'short-series'}-smoothing-hover-desktop.png"
                pg.screenshot(path=str(hp), full_page=True)
            pg.close()
    b.close()
