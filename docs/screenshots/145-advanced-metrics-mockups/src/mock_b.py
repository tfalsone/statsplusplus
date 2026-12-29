"""Slice B mockups: the Advanced tab with the batted-ball metrics and three places for the season control.

Real data: the snapshot copy on :5058 (league.html as served) with the new metrics read from batted_ball_season. The real sample has
ONE season, so 2033 here is a STAND-IN: the first half of the 2034 sample relabelled 2033 (adv_prep.py). Mockups only: the page is
served unmodified and rewritten in the browser (route interception); nothing is wired in the app.
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

DB = "/tmp/mock145b/advsnap/emlb/league.db"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:5058"
MIN_BIP = 50

conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row

HIT = [("Avg exit velo", "ev", 1), ("Hard-hit %", "hard", 1), ("Sweet-spot %", "sweet", 1), ("Barrel %", "barrel", 1),
       ("xwOBA on contact", "xw", 3), ("wOBA \u2212 xwOBA gap", "gap", 3), ("Ground-ball %", "gb", 1), ("Fly-ball %", "fb", 1),
       ("Sprint speed", "sprint", 1)]
PIT = [("Avg exit velo allowed", "ev", 1), ("Hard-hit % allowed", "hard", 1), ("Sweet-spot % allowed", "sweet", 1),
       ("Barrel % allowed", "barrel", 1), ("xwOBA on contact allowed", "xw", 3), ("Ground-ball % allowed", "gb", 1),
       ("Fly-ball % allowed", "fb", 1)]
DIR_H = {"Avg exit velo": "high", "Hard-hit %": "high", "Sweet-spot %": "high", "Barrel %": "high", "xwOBA on contact": "high",
         "wOBA \u2212 xwOBA gap": "neutral", "Ground-ball %": "neutral", "Fly-ball %": "neutral", "Sprint speed": "high"}
DIR_P = {"Avg exit velo allowed": "low", "Hard-hit % allowed": "low", "Sweet-spot % allowed": "low", "Barrel % allowed": "low",
         "xwOBA on contact allowed": "low", "Ground-ball % allowed": "high", "Fly-ball % allowed": "neutral"}


def values(r):
    bip = r["bip"]
    if not bip or bip < MIN_BIP:
        return {}
    xw = r["sum_xwoba"] / bip if r["sum_xwoba"] is not None else None
    return {"ev": r["sum_ev"] / bip, "hard": 100 * r["hard_n"] / bip, "sweet": 100 * r["sweet_n"] / bip,
            "barrel": 100 * r["barrel_n"] / bip if r["barrel_n"] is not None else None, "xw": xw,
            "gap": (r["sum_woba"] - r["sum_xwoba"]) / bip if r["sum_woba"] is not None and r["sum_xwoba"] is not None else None,
            "gb": 100 * r["gb_n"] / bip, "fb": 100 * r["fb_n"] / bip,
            "sprint": r["sprint_sum"] / r["sprint_n"] if r["sprint_n"] else None, "bip": bip}


def season(sc, year):
    """The Advanced payload for one season: the page's own points with the batted-ball metrics read from the aggregate."""
    lg = dict(conn.execute("SELECT * FROM batted_ball_league_season WHERE year = ?", (year,)).fetchone())
    out = {"hitters": [], "pitchers": []}
    for key, side, spec in (("hitters", "batter", HIT), ("pitchers", "pitcher", PIT)):
        for d in sc[key]:
            d = dict(d)
            r = conn.execute("SELECT * FROM batted_ball_season WHERE year = ? AND player_id = ? AND side = ?", (year, d["pid"], side)).fetchone()
            v = values(r) if r else {}
            for label, k, nd in spec:
                d[label] = round(v[k], nd) if v.get(k) is not None else None
            d["bip"] = v.get("bip")
            out[key].append(d)
    avg = {"Avg exit velo": lg["lg_ev"], "Hard-hit %": 100 * lg["lg_hard"], "Sweet-spot %": 100 * lg["lg_sweet"], "Barrel %": 100 * lg["lg_barrel"],
           "xwOBA on contact": lg["lg_xwoba_con"], "wOBA \u2212 xwOBA gap": lg["lg_woba_con"] - lg["lg_xwoba_con"], "Ground-ball %": 100 * lg["lg_gb"],
           "Fly-ball %": 100 * lg["lg_fb"], "Sprint speed": lg["lg_sprint"]}
    avg.update({k + " allowed": v for k, v in avg.items() if k not in ("Sprint speed", "wOBA \u2212 xwOBA gap")})
    out["lgavg"] = {k: round(v, 3) for k, v in avg.items()}
    out["cut"] = lg["hard_ev_cut"]
    return out


# ---- the page rewrite: new stats in the dropdown ("Batted ball" group), directions, league averages, window.__SC for the season switch
def rewrite(html, seasons, years):
    m = re.search(r"const SC = (\{.*?\});\n", html, re.S)
    sc = json.loads(m.group(1))
    s = {y: season(sc, y) for y in years}
    latest = s[years[0]]
    sc["hitters"], sc["pitchers"] = latest["hitters"], latest["pitchers"]
    sc["hitter_bb"] = [x[0] for x in HIT]
    sc["pitcher_bb"] = [x[0] for x in PIT]
    sc["direction"].update(DIR_H); sc["direction"].update(DIR_P)
    sc["lgavg"].update(latest["lgavg"])
    html = html.replace(m.group(0), "const SC = window.__SC = " + json.dumps(sc) + ";\nwindow.__SEASONS = " + json.dumps(
        {str(y): {"hitters": s[y]["hitters"], "pitchers": s[y]["pitchers"], "lgavg": s[y]["lgavg"]} for y in years}) + ";\n", 1)
    old = "      sel.appendChild(gS);\n"
    assert old in html
    html = html.replace(old, old + """      const bbl=(side==='bat'?SC.hitter_bb:SC.pitcher_bb);
      if(bbl&&bbl.length){ const gB=document.createElement('optgroup'); gB.label='Batted ball';
        bbl.forEach(s=>{ const o=new Option(s,s); gB.appendChild(o); }); sel.appendChild(gB); }
""", 1)
    return html


SEASON_UI = {
    # A: a select next to the Hitters/Pitchers switch
    "a": ("select beside Hitters / Pitchers",
          """<span style="display:inline-flex; align-items:center; gap:6px; color:var(--text-dim)">Season <select id="adv-season">%s</select></span>"""),
    # B: a chip row like Positions
    "b": ("chip row under the controls", None),
    # C: a stepper above the chart, with the over-time note
    "c": ("stepper above the chart", None),
}


def inject(page, variant, years):
    opts = "".join(f'<option value="{y}">{y}</option>' for y in years)
    js = r"""
    (args) => {
      const [variant, years] = args;
      const apply = (y) => {
        const S = window.__SEASONS[String(y)]; Object.assign(window.__SC, {hitters: S.hitters, pitchers: S.pitchers});
        Object.assign(window.__SC.lgavg, S.lgavg);
        document.getElementById('adv-x').dispatchEvent(new Event('change'));
        document.querySelectorAll('[data-season]').forEach(e => e.classList.toggle('on', e.dataset.season === String(y)));
        const sel = document.getElementById('adv-season'); if (sel) sel.value = String(y);
        const cap = document.getElementById('adv-seasoncap'); if (cap) cap.textContent = y;
      };
      window.__applySeason = apply;
      const panel = document.querySelector('#tab-advanced .panel');
      const row1 = panel.children[1];
      const dim = 'color:var(--text-dim)';
      if (variant === 'a') {
        const sp = document.createElement('span'); sp.style.cssText = 'display:inline-flex;align-items:center;gap:6px;' + dim;
        sp.innerHTML = 'Season <select id="adv-season">' + years.map(y => `<option>${y}</option>`).join('') + '</select>';
        row1.insertBefore(sp, row1.children[1]); sp.querySelector('select').onchange = e => apply(e.target.value);
      } else if (variant === 'b') {
        const r = document.createElement('div'); r.style.cssText = 'display:flex;gap:5px;align-items:center;flex-wrap:wrap;margin-bottom:10px;font-size:12px';
        r.innerHTML = '<span style="' + dim + '">Season:</span>' + years.map(y => `<span class="adv-poschip" data-season="${y}">${y}</span>`).join('') +
          '<span style="' + dim + '">\u00b7 batted-ball data since ' + years[years.length - 1] + '</span>';
        panel.insertBefore(r, document.getElementById('adv-posrow'));
        r.querySelectorAll('[data-season]').forEach(e => e.onclick = () => apply(e.dataset.season));
      } else if (variant === 'c') {
        const h = document.createElement('div'); h.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:13px;margin:0 0 4px;max-width:1100px';
        const i = years.map(String);
        h.innerHTML = '<span style="' + dim + ';font-size:12px">Batted-ball data since ' + years[years.length - 1] + '. Ratings, Comp and Surplus are as of now.</span>' +
          '<span style="display:inline-flex;align-items:center;gap:4px"><button class="btn btn-sm" id="adv-prev" aria-label="Earlier season">\u25c0</button>' +
          '<b id="adv-seasoncap" style="min-width:3.2em;text-align:center">' + years[0] + '</b><button class="btn btn-sm" id="adv-next" aria-label="Later season">\u25b6</button></span>';
        document.getElementById('adv-wrap').before(h);
        const cur = () => i.indexOf(document.getElementById('adv-seasoncap').textContent);
        document.getElementById('adv-prev').onclick = () => { const k = cur(); if (k < i.length - 1) apply(i[k + 1]); };
        document.getElementById('adv-next').onclick = () => { const k = cur(); if (k > 0) apply(i[k - 1]); };
      }
      if (variant === 'a' || variant === 'b') document.querySelectorAll('[data-season]').forEach(e => e.classList.toggle('on', e.dataset.season === String(years[0])));
    }
    """
    page.evaluate(js, [variant, [str(y) for y in years]])


def open_advanced(pg, html_rewriter, narrow):
    pg.route("**/league", lambda route: route.fulfill(status=200, content_type="text/html", body=html_rewriter(route.fetch().text())))
    pg.goto(f"{BASE}/league", wait_until="domcontentloaded")
    pg.wait_for_timeout(300)
    pg.evaluate("window.location.hash = '#advanced'")
    pg.wait_for_selector("#tab-advanced.active, #tab-advanced:not([hidden])", state="attached")
    pg.evaluate("[...document.querySelectorAll('[id=t-advanced], [data-tab=advanced], button[aria-controls=tab-advanced]')].forEach(e => e.click())")
    pg.wait_for_selector("#adv-chart", state="visible")
    pg.wait_for_timeout(400)
    if narrow:
        pg.add_style_tag(content="#tab-advanced .panel { width: 374px; box-sizing: border-box; } #adv-wrap { max-width: 100% }")
        pg.wait_for_timeout(200)


def pick(pg, x, y=None):
    pg.select_option("#adv-x", x)
    if y:
        if pg.is_visible("#adv-add"):
            pg.click("#adv-add")
        pg.select_option("#adv-y", y)
    pg.wait_for_timeout(250)


def shot(pg, name, narrow):
    el = pg.locator("#tab-advanced .panel")
    path = OUT / f"{name}-{'narrow' if narrow else 'desktop'}.png"
    box = el.bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    clip = {"x": max(0, box["x"] + sx - 8), "y": max(0, box["y"] + sy - 8), "width": 390 if narrow else box["width"] + 16, "height": box["height"] + 16}
    pg.screenshot(path=str(path), full_page=True, clip=clip)
    w = int.from_bytes(path.read_bytes()[16:20], "big")
    assert not narrow or w == 390, (name, w)
    return w


if __name__ == "__main__":
    years = [2034, 2033]
    widths = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        for narrow in (False, True):
            for variant in ("a", "b", "c"):
                ctx = b.new_context(viewport={"width": 390 if narrow else 1240, "height": 1100})
                pg = ctx.new_page()
                errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                open_advanced(pg, lambda h: rewrite(h, None, years), narrow)
                inject(pg, variant, years)
                pick(pg, "Hard-hit %")
                widths[f"season-{variant}-1d-hard-hit"] = shot(pg, f"season-{variant}-1d-hard-hit", narrow)
                if variant == "a":                                              # the new metrics in a 2D scatter, and a pitcher view
                    pick(pg, "Avg exit velo", "OPS")
                    shot(pg, "scatter-ev-vs-ops", narrow)
                    pick(pg, "Barrel %", "wOBA \u2212 xwOBA gap")
                    shot(pg, "scatter-barrel-vs-gap", narrow)
                    pg.evaluate("document.getElementById('adv-pit').click()")
                    pg.wait_for_timeout(300)
                    pick(pg, "Hard-hit % allowed")
                    shot(pg, "pitcher-hard-hit-allowed", narrow)
                if variant in ("b", "c"):                                       # and the other season selected
                    pg.evaluate("window.__applySeason('2033')")
                    pg.wait_for_timeout(300)
                    shot(pg, f"season-{variant}-1d-hard-hit-2033-standin", narrow)
                print("narrow" if narrow else "desktop", variant, "errors", errs)
                ctx.close()
        b.close()
    print(widths)
