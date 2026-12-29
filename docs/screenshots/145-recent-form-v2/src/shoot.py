"""Screenshots + behaviour checks for the Recent form v2 mockups. Run with the repo venv python."""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1])
NAMES = ["1", "2", "3", "4", "5", "1-noxlabels"]
OPEN = {  # which control opens the "open state" shot, and any follow-up
    "1": "stat", "2": "window", "3": "stat", "4": "stat", "5": "stat", "1-noxlabels": "window",
}


def panel_box(pg):
    return pg.locator("section.panel").first


with sync_playwright() as p:
    b = p.chromium.launch()
    for n in NAMES:
        for label, width in (("desktop", 1240), ("narrow", 390)):
            pg = b.new_page(viewport={"width": width, "height": 900}, has_touch=(label == "narrow"))
            errs = []
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(f"file://{OUT}/option-{n}.html")
            pg.wait_for_timeout(300)
            pg.screenshot(path=str(OUT / f"option-{n}-{label}.png"), full_page=True)
            overflow = pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
            # open state on the first (hitter) panel
            first = pg.locator("section.panel").first
            kind = OPEN[n]
            first.locator(f"[data-kind={kind}]").click()
            if n == "3":
                pg.keyboard.type("k")
            if n == "2":
                pg.keyboard.press("ArrowLeft")
            pg.wait_for_timeout(200)
            pg.screenshot(path=str(OUT / f"option-{n}-open-{label}.png"), full_page=True)
            if n in ("4", "1", "5"):                       # second open shot: the other control
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(100)
                other = "window" if kind == "stat" else "stat"
                first.locator(f"[data-kind={other}]").click()
                if n == "5":
                    pg.keyboard.press("Escape")
                    first.locator("[data-kind=stat]").click()
                    pg.locator(".rf-cmpitem").first.click()
                pg.wait_for_timeout(200)
                pg.screenshot(path=str(OUT / f"option-{n}-open2-{label}.png"), full_page=True)
            print(n, label, "errors:", errs, "h-overflow:", overflow)
            pg.close()

    # Behaviour checks (desktop): hover tooltip, keyboard, Esc, menu focus return
    pg = b.new_page(viewport={"width": 1240, "height": 900})
    pg.goto(f"file://{OUT}/option-1.html")
    pg.wait_for_timeout(300)
    chart = pg.locator(".rf-chart").nth(1)          # pitcher chart, nothing pinned
    box = chart.bounding_box()
    pg.mouse.move(box["x"] + box["width"] * 0.5, box["y"] + 60)
    tip = chart.locator(".rf-tip")
    print("hover tip visible:", tip.is_visible(), "|", tip.inner_text().replace("\n", " / "))
    pg.mouse.move(5, 5)
    print("tip hidden after leave:", not tip.is_visible())
    chart.focus()
    pg.keyboard.press("Tab"); pg.keyboard.press("Shift+Tab")
    pg.keyboard.press("ArrowLeft")
    print("keyboard tip:", tip.inner_text().replace("\n", " / "), "| valuetext:", chart.get_attribute("aria-valuetext"))
    pg.keyboard.press("Escape")
    print("Esc hides:", not tip.is_visible())
    # menu: open with keyboard, choose, focus returns to the control
    ctl = pg.locator("section.panel").nth(1).locator("[data-kind=stat]")
    ctl.focus(); pg.keyboard.press("Enter")
    print("menu open:", pg.locator(".rf-pop").count() == 1, "focus in menu:", pg.evaluate("document.activeElement.className"))
    pg.keyboard.press("ArrowDown"); pg.keyboard.press("Enter")
    print("after choose, focus back on:", pg.evaluate("document.activeElement.dataset.kind"), "| title:", pg.locator("section.panel").nth(1).locator("h2").inner_text().replace("\n", " "))
    # sentence picker
    pg.goto(f"file://{OUT}/option-3.html"); pg.wait_for_timeout(300)
    c = pg.locator("section.panel").nth(1).locator("[data-kind=stat]")
    c.click(); pg.keyboard.type("bb"); pg.keyboard.press("Enter")
    print("sentence 'bb' ->", pg.locator("section.panel").nth(1).locator("h2").inner_text().replace("\n", " "))
    # touch tap pins
    ctx = b.new_context(viewport={"width": 390, "height": 800}, has_touch=True)
    tp = ctx.new_page(); tp.goto(f"file://{OUT}/option-1.html"); tp.wait_for_timeout(300)
    ch = tp.locator(".rf-chart").nth(1); bx = ch.bounding_box()
    tp.touchscreen.tap(bx["x"] + bx["width"] * 0.4, bx["y"] + 60); tp.wait_for_timeout(150)
    print("tap shows tip:", ch.locator(".rf-tip").is_visible())
    tp.touchscreen.tap(20, 20); tp.wait_for_timeout(150)
    print("tap outside hides:", not ch.locator(".rf-tip").is_visible())
    b.close()
