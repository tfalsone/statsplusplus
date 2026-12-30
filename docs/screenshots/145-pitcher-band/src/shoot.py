"""Screenshots of the real Recent form panel with a pitcher's ratings band, on a COPY of a league (never live data).

    1. Copy a league database with ingested at-bats into a scratch data dir (sqlite backup, not a file copy of a live WAL).
    2. Start the app on it:  STATSPP_DATA_DIR=<scratch> STATSPP_LEAGUE=<slug> python ../../145-expected-band/src/serve.py <port>
    3. python shoot.py http://127.0.0.1:<port> <league.db copy> OUT_DIR

The bands are the production ones: the app fits the league's own pitchers and the reply carries them. Pitchers are picked by
the data: the starter (most batters faced per game, at least 15) and the reliever (at most 6 per game) with the most batters
faced whose pages render and whose K% and wOBA-against replies both carry a band. K% is a strong stat (a plain band), wOBA
against a weak one (lighter, dashed, "Ratings (weak)").

``hidden-with-reason`` is the one capture whose band block is set by hand in the browser's network layer: on this league every
pitcher stat holds its coverage, so no real reply hides one. It carries the server's own reason sentence for ``poor_coverage``.

Widths: ``desktop`` is a 1240 px window; ``real-390`` is the real page in a 390 px window, which overflows (it is about 828 px
wide on every route, known issue #141): the capture is the panel as laid out there.
"""
import json
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.data.expected_form import REASONS  # noqa: E402

BASE, DB, OUT = sys.argv[1], sys.argv[2], Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)


def get_json(url):
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            return json.load(r)
    except urllib.error.URLError:
        return None


def page_ok(pid):
    try:
        return urllib.request.urlopen(f"{BASE}/player/{pid}", timeout=60).status == 200
    except urllib.error.URLError:
        return False


def by_role():
    """(starters, relievers): pitcher ids by batters faced, most first."""
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = conn.execute("SELECT pitcher_id, COUNT(*), COUNT(DISTINCT game_id) FROM plate_appearances WHERE game_type = 0 "
                        "GROUP BY pitcher_id HAVING COUNT(*) >= 200 ORDER BY COUNT(*) DESC").fetchall()
    conn.close()
    return [r[0] for r in rows if r[1] / r[2] >= 15], [r[0] for r in rows if r[1] / r[2] <= 6]


def banded(pid):
    for stat in ("k_pct", "woba"):
        j = get_json(f"{BASE}/api/player/{pid}/recent-form?window=100&stat={stat}")
        if not j or not j.get("enough") or not (j.get("expected") or {}).get("shown"):
            return None
    return pid


def first(pids):
    return next(pid for pid in pids if page_ok(pid) and banded(pid))


def doc_box(pg, loc):
    b = loc.bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    return {"x": b["x"] + sx, "y": b["y"] + sy, "width": b["width"], "height": b["height"]}


def shot(pg, name):
    box = doc_box(pg, pg.locator("#recent-form"))
    pad = 8
    pg.screenshot(path=str(OUT / f"{name}.png"), full_page=True,
                  clip={"x": max(0, box["x"] - pad), "y": max(0, box["y"] - pad), "width": box["width"] + 2 * pad, "height": box["height"] + 2 * pad})


def hover(pg, fraction=0.6):
    pg.evaluate("document.querySelector('#recent-form [data-rf=chart]').scrollIntoView({block: 'center', inline: 'center'})")
    pg.wait_for_timeout(250)
    b = pg.locator("#recent-form [data-rf=chart] svg").bounding_box()
    x = min(b["x"] + b["width"] * fraction, pg.evaluate("innerWidth") - 40)
    pg.mouse.move(x - 30, b["y"] + b["height"] / 2)
    pg.mouse.move(x, b["y"] + b["height"] / 2, steps=5)
    pg.wait_for_timeout(100)


def hide_band(route):
    resp = route.fetch()
    data = resp.json()
    data["expected"] = {"shown": False, "reason": "poor_coverage", "reason_text": REASONS["poor_coverage"], "value": None, "low": None,
                        "high": None, "note": None, "weak": False, "weak_note": None}
    route.fulfill(response=resp, json=data)


def run(br, name, pid, stat, stub=False):
    for label, width in (("desktop", 1240), ("real-390", 390)):
        ctx = br.new_context(viewport={"width": width, "height": 1000})
        ctx.add_init_script(f"localStorage.setItem('statspp.recentForm', JSON.stringify({{window: 100, stat: '{stat}'}}))")
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        if stub:
            pg.route("**/api/player/*/recent-form*", hide_band)
        pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
        pg.wait_for_selector("#recent-form:not([hidden]) .rf-sum")
        pg.wait_for_timeout(300)
        pg.locator("#recent-form").scroll_into_view_if_needed()
        pg.wait_for_timeout(250)
        has_band = pg.locator("#recent-form .rf-band").count() > 0
        weak = pg.locator("#recent-form .rf-band-weak").count() > 0
        quiet = pg.locator("#recent-form [data-rf=noband]").count() > 0
        assert has_band != stub and quiet == stub, (name, has_band, quiet)
        assert weak == name.endswith("-weak"), (name, "weak" if weak else "not weak")     # a -weak capture must be a weak band, a -strong one must not
        shot(pg, f"{name}-{label}")
        if label == "desktop" and has_band:
            hover(pg)
            shot(pg, f"{name}-hover-{label}")
        print(name, label, "band" if has_band else "no band", "weak" if weak else "", "quiet line" if quiet else "", "errors:", errs)
        assert errs == [], errs
        ctx.close()


starters, relievers = by_role()
SP, RP = first(starters), first(relievers)
with sync_playwright() as p:
    br = p.chromium.launch()
    for role, pid in (("starter", SP), ("reliever", RP)):
        run(br, f"{role}-k-pct-strong", pid, "k_pct")
        run(br, f"{role}-woba-against-weak", pid, "woba")
    run(br, "starter-hidden-with-reason", SP, "k_pct", stub=True)
    br.close()
