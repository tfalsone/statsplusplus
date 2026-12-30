"""Screenshots of the three "expected from his ratings" treatments on the REAL Recent form panel, on a COPY of a league.

usage: shoot.py <base_url> <snapshot_dir> <out_dir>

    1. snapshot.py copies a league DB (sqlite backup, source read-only) to <snapshot_dir>; the app is served on a copy of that
       (STATSPP_DATA_DIR + STATSPP_LEAGUE, see the README), never on live data.
    2. This script drives Chromium. The browser's network layer (a Playwright route) does two things the production app does not:
       it serves ../mock/recent_form_expected.js in place of /static/recent_form.js, and it adds ``expected`` to each recent-form
       reply from expected_payload.py. Nothing in the app is changed.

The window is fixed at 100 plate appearances (batters faced) so the three treatments compare like with like. Players are picked
by the data: for a stat, the player whose last 100 are closest to his expected value (in line), furthest above, furthest below.
Widths: ``desktop`` 1240 px; ``forced-374-column`` the panel forced into a 374 px column (390 px capture); ``real-390`` the real
page in a 390 px window, which overflows (~844 px wide on every route, known issue #141): the capture is the panel as laid out.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from expected_payload import GATE_R2, PANEL, build  # noqa: E402
from xlib import FIELDS, League, stat_value, totals  # noqa: E402

BASE, SNAP, OUT = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)
MOCK_JS = (Path(__file__).resolve().parents[1] / "mock" / "recent_form_expected.js").read_text()
W = 100

lg = League(SNAP)
models = build(lg)
from statsplusplus.data import pitcher_outs  # noqa: E402

fipc = pitcher_outs.league_fip_constant(lg.conn, lg.year)
tot = lg.conn.execute("SELECT sum(bf), sum(outs) FROM mlb_pitching_stats WHERE year=? AND split_id=1", (lg.year,)).fetchone()
BF_PER_IP = 3.0 * tot[0] / tot[1]
FIP_C = fipc.constant if fipc else 0.0


def to_panel(side: str, pk: str, mine: str, value: float, spread: bool = False) -> float:
    if pk == "fip":
        return value * BF_PER_IP + (0 if spread else FIP_C)
    return value * 100 if mine in ("k", "bb", "kbb") else value


def expected_for(side: str, pk: str, pid: int, window: int):
    m = models[side][0].get(pk)
    if m is None:
        return None
    try:
        e, h = m.half(pid, window)
    except KeyError:
        return None
    mine = PANEL[side][pk]
    val = to_panel(side, pk, mine, e)
    half = to_panel(side, pk, mine, h, spread=True)
    return {"value": val, "half": half, "shown": m.r2 >= GATE_R2, "r2": m.r2}


_HIST: dict = {}


def steps_for(side: str, pk: str, pid: int):
    m = models[side][0][pk]
    if m.feats not in _HIST:
        _HIST[m.feats] = lg.ratings(m.feats)
    hist = _HIST[m.feats][pid]
    dates = sorted({d for t in m.feats for d, _ in hist[t]})
    out = []
    lo = lg.conn.execute("SELECT date(?, '-40 day')", (lg.first_date,)).fetchone()[0]
    from xlib import predict
    for d in dates:
        if d < lo:
            continue
        vals = [dict(hist[t]).get(d) for t in m.feats]
        if None in vals:
            continue
        mm = m.cv[m.fold[pid]] if pid in m.fold else m.full
        out.append({"d": max(d, lg.first_date), "v": to_panel(side, pk, PANEL[side][pk], predict(mm["beta"], vals))})
    return out


def final_state(side: str, pk: str, pid: int):
    """(current value, expected, half) over the last W of his rows, in panel units."""
    rows = models[side][1][pid]
    if len(rows) < W + 60:
        return None
    mine = PANEL[side][pk]
    cur = stat_value(mine, totals(rows, len(rows) - W, len(rows)))
    ex = expected_for(side, pk, pid, W)
    if cur is None or ex is None:
        return None
    return to_panel(side, pk, mine, cur), ex


def page_ok(pid: int) -> bool:
    """The page itself must render (a player the page cannot render is skipped, not a mockup subject)."""
    import urllib.error
    import urllib.request
    try:
        return urllib.request.urlopen(f"{BASE}/player/{pid}", timeout=30).status == 200
    except urllib.error.URLError:
        return False


def pick(side: str, pk: str, minn: int):
    """name -> player id: in line (closest to the expected value), above (z just past 1.2), below (z just past -1.2)."""
    cands = []
    for pid in models[side][0][pk].ids:
        if len(models[side][1][pid]) < minn:
            continue
        r = final_state(side, pk, pid)
        if r:
            cur, ex = r
            cands.append(((cur - ex["value"]) / ex["half"], pid))
    cands.sort()
    inline = next(c for c in sorted(cands, key=lambda c: abs(c[0])) if page_ok(c[1]))
    above = next(c for c in sorted((c for c in cands if c[0] > 1.4), key=lambda c: c[0]) if page_ok(c[1]))
    below = next(c for c in sorted((c for c in cands if c[0] < -1.4), key=lambda c: -c[0]) if page_ok(c[1]))
    return {"inline": inline[1], "above": above[1], "below": below[1]}, dict((p, z) for z, p in (inline, above, below))


names = {r["player_id"]: r["name"] for r in lg.conn.execute("SELECT player_id, name FROM players")}
H_PICK, H_Z = pick("batter", "woba", 520)
P_PICK, P_Z = pick("pitcher", "k_pct", 450)
HIDDEN_PID = pick("pitcher", "woba", 450)[0]["inline"]            # a stat the league's gate hides: any pitcher will do
# the player whose ratings moved most during the season, for the "band follows the ratings" variation (K%, hitters)
STEP_PID = None
best = 0.0
for pid in models["batter"][0]["k_pct"].ids:
    if len(models["batter"][1][pid]) < 520:
        continue
    st = steps_for("batter", "k_pct", pid)
    if len(st) >= 4 and abs(st[-1]["v"] - st[0]["v"]) > best and page_ok(pid):
        best, STEP_PID = abs(st[-1]["v"] - st[0]["v"]), pid
print("picked", {"hitters": {k: (v, names[v], round(H_Z[v], 2)) for k, v in H_PICK.items()},
                 "pitchers": {k: (v, names[v], round(P_Z[v], 2)) for k, v in P_PICK.items()},
                 "hidden": (HIDDEN_PID, names[HIDDEN_PID]), "steps": (STEP_PID, names[STEP_PID], round(best, 2))})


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


def hover(pg, fraction=0.6):
    pg.evaluate("document.querySelector('#recent-form [data-rf=chart]').scrollIntoView({block: 'center', inline: 'center'})")
    pg.wait_for_timeout(200)
    b = pg.locator("#recent-form [data-rf=chart] svg").bounding_box()
    x = min(b["x"] + b["width"] * fraction, pg.evaluate("innerWidth") - 40)
    pg.mouse.move(x - 30, b["y"] + b["height"] / 2)
    pg.mouse.move(x, b["y"] + b["height"] / 2, steps=5)
    pg.wait_for_timeout(100)


CSS = """
.rf .rf-exp-band { fill: var(--text-dim); fill-opacity: .17; stroke: none; }
.rf .rf-exp-centre { stroke: var(--text-dim); stroke-opacity: .8; stroke-width: 1; fill: none; }
.rf .rf-exp-dots { stroke: var(--text-dim); stroke-opacity: .55; stroke-width: 1.2; stroke-dasharray: 1 3; stroke-linecap: round; }
.rf .rf-exp-whisker { stroke: var(--text-dim); stroke-opacity: .9; stroke-width: 1.5; }
.rf .rf-exp-mid { stroke-width: 2.5; }
.rf .rf-exp-cue { stroke: var(--text-dim); stroke-opacity: .7; stroke-width: 3; stroke-linecap: round; }
.rf .rf-chart text.rf-exp-lab { fill: var(--text-dim); font-style: italic; }
.rf .rf-explain { display: flex; align-items: center; gap: 8px; margin: 4px 0 0; font-size: 11px; color: var(--text-dim); }
.rf .rf-sw { display: inline-block; width: 22px; height: 10px; border-radius: 2px; background: color-mix(in srgb, var(--text-dim) 17%, transparent); border-top: 1px solid var(--text-dim); border-bottom: 1px solid var(--text-dim); box-sizing: border-box; }
.rf .rf-sw-E3 { width: 10px; height: 12px; background: none; border: 0; border-left: 2px solid var(--text-dim); }
.rf .rf-sw-E2 { border: 0; }
.rf .rf-exp-toggle { font: inherit; font-size: 11px; margin-left: auto; min-height: 24px; padding: 2px 8px; cursor: pointer; color: var(--text-dim); background: var(--bg); border: 1px solid var(--text-dim); border-radius: 4px; }
.rf .rf-exp-say { color: var(--text); }
.rf.rf-exp-off .rf-exp { display: none; }
"""


def open_page(br, width, pid, stat, cfg, steps_pid=None, narrow=False):
    ctx = br.new_context(viewport={"width": width, "height": 1000})
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script("localStorage.setItem('statspp.recentForm', JSON.stringify({window: %d, stat: '%s'}));"
                       "window.__EXP = %s;" % (W, stat, json.dumps(cfg)))
    pg.route("**/static/recent_form.js*", lambda r: r.fulfill(status=200, content_type="application/javascript", body=MOCK_JS))

    def api(route):
        import traceback
        try:
            _api(route)
        except Exception:                               # a failing handler would only show as a timeout
            traceback.print_exc()
            route.continue_()

    def _api(route):
        resp = route.fetch()
        data = resp.json()
        url = route.request.url
        side = data.get("role")
        if data.get("available") and side:
            ex = expected_for(side, data["stat"], pid, data["window"])
            if ex and steps_pid == pid and side == "batter":
                ex["steps"] = steps_for(side, data["stat"], pid)
            data["expected"] = ex
        route.fulfill(response=resp, json=data)
    pg.route("**/api/player/*/recent-form*", api)
    pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
    pg.on("console", lambda m: print("console", m.type, m.text[:160]) if m.type == "error" else None)
    try:
        pg.wait_for_selector("#recent-form:not([hidden]) .rf-sum", timeout=15000)
    except Exception:
        print("TIMEOUT", pid, stat, errs, pg.evaluate("document.querySelector('#recent-form') && document.querySelector('#recent-form').outerHTML.slice(0, 400)"))
        raise
    pg.add_style_tag(content=CSS)
    if narrow:
        pg.add_style_tag(content="#recent-form { width: 374px; box-sizing: border-box; }")
    pg.locator("#recent-form").scroll_into_view_if_needed()
    pg.wait_for_timeout(350)
    return ctx, pg, errs


with sync_playwright() as p:
    br = p.chromium.launch()
    jobs = []
    for variant in ("E1", "E2", "E3"):
        for state, pid in H_PICK.items():
            jobs.append((f"hitter-{state}-{variant}", pid, "woba", {"variant": variant}, None))
        for state, pid in P_PICK.items():
            jobs.append((f"pitcher-{state}-{variant}", pid, "k_pct", {"variant": variant}, None))
        jobs.append((f"pitcher-hidden-{variant}", HIDDEN_PID, "woba", {"variant": variant}, None))
    # the optional sentence, the off switch, the ratings-changed variation
    for state, pid in H_PICK.items():
        jobs.append((f"hitter-{state}-E1-sentence", pid, "woba", {"variant": "E1", "sentence": True}, None))
    jobs.append(("hitter-inline-E1-off", H_PICK["inline"], "woba", {"variant": "E1", "off": True}, None))
    jobs.append(("hitter-ratings-changed-E1", STEP_PID, "k_pct", {"variant": "E1"}, STEP_PID))
    jobs.append(("hitter-ratings-changed-flat-E1", STEP_PID, "k_pct", {"variant": "E1"}, None))
    for name, pid, stat, cfg, steps in jobs:
        for label, width, narrow in (("desktop", 1240, False), ("forced-374-column", 390, True)):
            if label != "desktop" and "sentence" in name:
                continue
            ctx, pg, errs = open_page(br, width, pid, stat, cfg, steps, narrow)
            shot(pg, f"{name}-{label}", narrow)
            if variant_hover := (name.endswith("-E1") and label == "desktop"):
                hover(pg)
                shot(pg, f"{name}-hover-{label}", narrow)
            if errs:
                print(name, label, "ERRORS", errs)
            ctx.close()
    # the real page in a 390 px window (it overflows: #141)
    for state in ("above",):
        ctx, pg, errs = open_page(br, 390, H_PICK[state], "woba", {"variant": "E1"})
        shot(pg, f"hitter-{state}-E1-real-390", False)
        print("real-390 page width", pg.evaluate("document.documentElement.scrollWidth"), errs)
        ctx.close()
    br.close()
(OUT / "picked.json").write_text(json.dumps({
    "hitters": {k: {"player_id": v, "name": names[v], "z": H_Z[v]} for k, v in H_PICK.items()},
    "pitchers": {k: {"player_id": v, "name": names[v], "z": P_Z[v]} for k, v in P_PICK.items()},
    "hidden": {"player_id": HIDDEN_PID, "name": names[HIDDEN_PID]},
    "ratings_changed": {"player_id": STEP_PID, "name": names[STEP_PID]}}, indent=1))
