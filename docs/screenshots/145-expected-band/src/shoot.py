"""Screenshots of the real Recent form panel with the ratings band, on a COPY of a league (never live data).

    1. Copy a league database with ingested at-bats into a scratch data dir (sqlite backup, not a file copy of a live WAL).
    2. Start the app on it:  STATSPP_DATA_DIR=<scratch> STATSPP_LEAGUE=<slug> python serve.py <port>
    3. python shoot.py http://127.0.0.1:<port> <league.db copy> OUT_DIR

The band is the production one: the app fits the league's own players and the reply carries it. Players are picked by the data,
from the reply itself: the hitter (and pitcher) whose last 100 plate appearances (batters faced) are closest to the middle of
his band, furthest above it and furthest below it, with pages that render.

Widths: ``desktop`` is a 1240 px window; ``forced-374-column`` forces the panel into a 374 px column (a 390 px capture; NOT the
page at a phone width); ``real-390`` is the real page in a 390 px window, which overflows (it is about 828 px wide on every
route, known issue #141): the capture is the panel as laid out there.
"""
import json
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE, DB, OUT = sys.argv[1], sys.argv[2], Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)


def get_json(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.load(r)
    except urllib.error.URLError:
        return None


def page_ok(pid):
    try:
        return urllib.request.urlopen(f"{BASE}/player/{pid}", timeout=60).status == 200
    except urllib.error.URLError:
        return False


def candidates(col, minimum):
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = conn.execute(f"SELECT {col}, COUNT(*) FROM plate_appearances WHERE game_type = 0 GROUP BY {col} HAVING COUNT(*) >= ? "
                        "ORDER BY COUNT(*) DESC", (minimum,)).fetchall()
    return [(r[0], None) for r in rows]


def pick(col, minimum, stat):
    """{'inline', 'above', 'below'} -> (player id, z) by where the last 100 sit in the band, z = (now - expected) / half."""
    scored = []
    for pid, _ in candidates(col, minimum)[:260]:
        j = get_json(f"{BASE}/api/player/{pid}/recent-form?window=100&stat={stat}")
        e = (j or {}).get("expected") or {}
        if j and j.get("enough") and e.get("shown") and j.get("current") is not None:
            scored.append(((j["current"] - e["value"]) / ((e["high"] - e["low"]) / 2), pid))
    scored.sort()
    out = {}
    for label, cand in (("inline", sorted(scored, key=lambda s: abs(s[0]))), ("above", sorted((s for s in scored if s[0] > 1.3), key=lambda s: abs(s[0] - 1.8))),
                        ("below", sorted((s for s in scored if s[0] < -1.3), key=lambda s: abs(s[0] + 1.8)))):
        for z, pid in cand:
            if page_ok(pid):
                out[label] = (pid, round(z, 2))
                break
    return out


def doc_box(pg, loc):
    b = loc.bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    return {"x": b["x"] + sx, "y": b["y"] + sy, "width": b["width"], "height": b["height"]}


def shot(pg, name, narrow):
    box = doc_box(pg, pg.locator("#recent-form"))
    pad = 8
    x, w = (max(0, box["x"] - pad), 390) if narrow else (max(0, box["x"] - pad), box["width"] + 2 * pad)
    pg.screenshot(path=str(OUT / f"{name}.png"), full_page=True,
                  clip={"x": x, "y": max(0, box["y"] - pad), "width": w, "height": box["height"] + 2 * pad})
    if narrow:
        assert int.from_bytes((OUT / f"{name}.png").read_bytes()[16:20], "big") == 390


def hover(pg, fraction=0.6):
    pg.evaluate("document.querySelector('#recent-form [data-rf=chart]').scrollIntoView({block: 'center', inline: 'center'})")
    pg.wait_for_timeout(250)
    b = pg.locator("#recent-form [data-rf=chart] svg").bounding_box()
    x = min(b["x"] + b["width"] * fraction, pg.evaluate("innerWidth") - 40)
    pg.mouse.move(x - 30, b["y"] + b["height"] / 2)
    pg.mouse.move(x, b["y"] + b["height"] / 2, steps=5)
    pg.wait_for_timeout(100)


def run(br, name, pid, stat, hidden_stat=False):
    for label, width in (("desktop", 1240), ("forced-374-column", 390), ("real-390", 390)):
        ctx = br.new_context(viewport={"width": width, "height": 1000})
        ctx.add_init_script(f"localStorage.setItem('statspp.recentForm', JSON.stringify({{window: 100, stat: '{stat}'}}))")
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
        pg.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
        pg.wait_for_timeout(300)
        narrow = label == "forced-374-column"
        if narrow:
            pg.add_style_tag(content="#recent-form { width: 374px; box-sizing: border-box; }")
        pg.locator("#recent-form").scroll_into_view_if_needed()
        pg.wait_for_timeout(250)
        has_band = pg.locator("#recent-form .rf-band").count() > 0
        assert has_band != hidden_stat, (name, has_band)
        shot(pg, f"{name}-{label}", narrow)
        if label == "desktop" and has_band:
            hover(pg)
            shot(pg, f"{name}-hover-{label}", narrow)
            pg.mouse.move(2, 2)
            pg.click("[data-rf=band-toggle]")
            pg.wait_for_timeout(150)
            shot(pg, f"{name}-hidden-{label}", narrow)
        print(name, label, "band" if has_band else "no band", "errors:", errs)
        ctx.close()


H = pick("batter_id", 520, "woba")
P = pick("pitcher_id", 450, "k_pct")
HIDDEN = candidates("pitcher_id", 450)
HIDDEN_PID = next(pid for pid, _ in HIDDEN if page_ok(pid))
(OUT / "picked.json").write_text(json.dumps({"hitters": {k: z for k, (_, z) in H.items()}, "pitchers": {k: z for k, (_, z) in P.items()}}, indent=1))   # where the last 100 sit in the band: no ids, no names
print({k: z for k, (_, z) in H.items()}, {k: z for k, (_, z) in P.items()})
with sync_playwright() as p:
    br = p.chromium.launch()
    for k, (pid, z) in H.items():
        run(br, f"hitter-{k}", pid, "woba")
    for k, (pid, z) in P.items():
        run(br, f"pitcher-{k}", pid, "k_pct")
    run(br, "pitcher-woba-against-no-band", HIDDEN_PID, "woba", hidden_stat=True)
    br.close()
