"""Screenshots and the band's share of the plot for the Recent form panel's fixed y axis (#145), on a COPY of a league.

    1. Copy a league database with ingested at-bats into a scratch data dir (sqlite backup, not a file copy of a live WAL).
    2. Start two throwaway servers on it (STATSPP_DATA_DIR and STATSPP_LEAGUE set): ``python serve.py PORT_A`` (the shipped band,
       BAND_Z 1.0) and ``python serve.py PORT_B 0.674`` (the MOCKUP of a narrower band; not in the product).
    3. python shoot.py http://127.0.0.1:PORT_A http://127.0.0.1:PORT_B <league.db copy> OUT_DIR

Players are picked by the data, by plate appearances (batters faced), among those offered every banded window (50, 100, 200)
whose replies carry a band and whose pages render: three hitters (wOBA) and two starting pitchers (K%, a strong stat, and wOBA
against, a weak one). For each, the band's height as a share of the plot is measured at 200, 100 and 50 with the y axis as it
was before (each window fitted to itself: the reply's ``axis`` removed in the browser) and with the fixed axis, at BAND_Z 1.0
and 0.674. Captures: hitter 1 and pitcher 1 at 200/100/50, fixed axis, both BAND_Z, desktop (1240 px) and real-390 (the real
page in a 390 px window, which overflows to about 828 px: known issue #141; the capture is the panel as laid out there), and
hitter 1 before (auto axis, desktop). ``measure.json`` holds the numbers only (no ids, no names).
"""
import json
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE_A, BASE_B, DB, OUT = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
OUT.mkdir(parents=True, exist_ok=True)
WINDOWS = (200, 100, 50)


def get_json(url):
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            return json.load(r)
    except urllib.error.URLError:
        return None


def page_ok(pid):
    try:
        return urllib.request.urlopen(f"{BASE_A}/player/{pid}", timeout=60).status == 200
    except urllib.error.URLError:
        return False


def banded_everywhere(pid, stats):
    for stat in stats:
        for w in WINDOWS:
            j = get_json(f"{BASE_A}/api/player/{pid}/recent-form?window={w}&stat={stat}")
            if not j or not j.get("enough") or not (j.get("expected") or {}).get("shown") or not j.get("axis") \
                    or j["axis"].get("windows") != [50, 100, 200]:
                return False
    return True


def pick(sql, stats, count):
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = [r[0] for r in conn.execute(sql)]
    conn.close()
    out = []
    for pid in rows:
        if page_ok(pid) and banded_everywhere(pid, stats):
            out.append(pid)
            if len(out) == count:
                break
    return out


def no_axis(route):
    resp = route.fetch()
    data = resp.json()
    data["axis"] = None                            # the chart fits itself to each window, as before the fixed axis
    route.fulfill(response=resp, json=data)


def open_panel(br, base, pid, stat, window, width, before=False):
    ctx = br.new_context(viewport={"width": width, "height": 1000})
    ctx.add_init_script(f"localStorage.setItem('statspp.recentForm', JSON.stringify({{window: {window}, stat: '{stat}'}}))")
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    if before:
        pg.route("**/api/player/*/recent-form*", no_axis)
    pg.goto(f"{base}/player/{pid}", wait_until="domcontentloaded")
    pg.wait_for_selector("#recent-form:not([hidden]) .rf-band")
    pg.wait_for_timeout(300)
    pg.locator("#recent-form").scroll_into_view_if_needed()
    pg.wait_for_timeout(200)
    title = pg.text_content("#recent-form [data-rf=win-btn]").strip()
    assert title.startswith(str(window)), (window, title)
    return ctx, pg, errs


def share(pg):
    """The band's drawn height over the plot's height (the y axis line), both in pixels."""
    return pg.evaluate("""() => { const f = document.querySelector('#recent-form .rf-band-fill').getBoundingClientRect(),
        a = document.querySelector('#recent-form .rf-axis').getBoundingClientRect(); return f.height / a.height; }""")


def shot(pg, name):
    b = pg.locator("#recent-form").bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    pad = 8
    pg.screenshot(path=str(OUT / f"{name}.png"), full_page=True,
                  clip={"x": max(0, b["x"] + sx - pad), "y": max(0, b["y"] + sy - pad), "width": b["width"] + 2 * pad,
                        "height": b["height"] + 2 * pad})


HITTERS = pick("SELECT batter_id FROM plate_appearances WHERE game_type = 0 GROUP BY batter_id HAVING COUNT(*) >= 450 "
               "ORDER BY COUNT(*) DESC", ("woba",), 3)
STARTERS = pick("SELECT pitcher_id FROM plate_appearances WHERE game_type = 0 GROUP BY pitcher_id "
                "HAVING COUNT(*) >= 450 AND COUNT(*) * 1.0 / COUNT(DISTINCT game_id) >= 15 ORDER BY COUNT(*) DESC", ("k_pct", "woba"), 2)
CASES = [(f"hitter-{i + 1}", pid, "woba") for i, pid in enumerate(HITTERS)] + \
        [(f"pitcher-{i + 1}-{tag}", pid, stat) for i, pid in enumerate(STARTERS) for stat, tag in (("k_pct", "k-pct"), ("woba", "woba-against"))]
SHOOT = {"hitter-1", "pitcher-1-k-pct", "pitcher-1-woba-against"}

table = []
with sync_playwright() as p:
    br = p.chromium.launch()
    for name, pid, stat in CASES:
        row = {"case": name, "stat": stat}
        for label, base, before in (("before_z1", BASE_A, True), ("fixed_z1", BASE_A, False), ("before_z0674", BASE_B, True),
                                    ("fixed_z0674", BASE_B, False)):
            vals = []
            for w in WINDOWS:
                ctx, pg, errs = open_panel(br, base, pid, stat, w, 1240, before)
                vals.append(round(share(pg), 2))
                weak = pg.locator("#recent-form .rf-band-weak").count() > 0
                if name in SHOOT and not before:
                    tag = "shipped-z1" if base == BASE_A else "MOCKUP-z0674"
                    shot(pg, f"{name}-{tag}-w{w}-desktop")
                    ctx390, pg390, errs390 = open_panel(br, base, pid, stat, w, 390)
                    shot(pg390, f"{name}-{tag}-w{w}-real-390")
                    assert errs390 == [], errs390
                    ctx390.close()
                if name == "hitter-1" and before and base == BASE_A:
                    shot(pg, f"{name}-before-auto-axis-w{w}-desktop")
                assert errs == [], errs
                ctx.close()
            row[label] = vals
            row["weak"] = weak
        table.append(row)
        print(row)
    br.close()
(OUT / "measure.json").write_text(json.dumps(table, indent=1))
