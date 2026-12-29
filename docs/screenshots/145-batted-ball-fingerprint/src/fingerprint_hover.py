import sys
from playwright.sync_api import sync_playwright
out = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.launch()
    for who, pid in (("hitter", 232), ("pitcher", 48899)):
        pg = b.new_page(viewport={"width": 1240, "height": 1000})
        pg.goto(f"http://127.0.0.1:5063/player/{pid}", wait_until="domcontentloaded")
        pg.wait_for_selector("#batted-balls:not([hidden]) .bbc-head")
        cells = pg.locator("#batted-balls svg rect.bbc-cell")
        best = pg.evaluate("""() => { const a=[...document.querySelectorAll('#batted-balls svg rect.bbc-cell')]; let bi=0, bn=-1;
          a.forEach((e,i)=>{ const n=parseInt(e.getAttribute('data-tip').split(': ')[1]); if(n>bn){bn=n;bi=i;} }); return bi; }""")
        box = cells.nth(best).bounding_box()
        pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        pg.wait_for_timeout(150)
        bb = pg.locator("#batted-balls").bounding_box(); pg.screenshot(path=f"{out}/2-{who}-hover-fingerprint-desktop.png", clip={"x": bb["x"], "y": bb["y"], "width": bb["width"], "height": bb["height"] + 60})
        print(who, pg.locator(".bbc-tip").inner_text())
    b.close()
