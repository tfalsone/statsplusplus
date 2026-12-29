"""Real-data mockups of the player page's batted-ball profile (#145): four visual concepts and one compact baseline, hitter and pitcher,
desktop and 390 px, plus the states. Nothing is wired in the app.

The real player page is served by a preview server on a SNAPSHOT copy of a league (never live data); this script reads the same
snapshot (mock_data.py), builds each concept's SVG (visuals.py) and injects it into the page in the browser, so the real styles, the
real percentile panel and the real neighbouring panels are what the screenshots show. Numbers appear only in the hover tooltips
(shown in the "hover-" shots) and in the text summary for screen readers.

Usage: PREVIEW_URL=http://127.0.0.1:<port> SNAPSHOT_DB=<snapshot league.db> python mock.py <output dir>
Optional: HITTER=<player id> PITCHER=<player id> EMPTY=<player id with no aggregate rows> NOGATE_HITTER=<a hitter with 50+ balls in the stand-in seasons>
The two earlier seasons are LAYOUT-ONLY stand-ins (see prep_snapshot.py): one is the real season's first half relabelled, the other is
that with the contact-model figures removed, as the builder leaves a season whose gate failed. The stand-in season without raw rows
borrows the other stand-in's balls for its picture.
"""
import html
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import mock_data as md
import visuals as vz

BASE = os.environ.get("PREVIEW_URL", "http://127.0.0.1:5059")
DB = os.environ["SNAPSHOT_DB"]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
HERE = Path(__file__).resolve().parent
LEAGUE_DIR = Path(DB).resolve().parent
HITTER, PITCHER, EMPTY, NOGATE_HITTER = (int(os.environ.get(k, d)) for k, d in (("HITTER", 232), ("PITCHER", 48899), ("EMPTY", 2), ("NOGATE_HITTER", 36935)))
conn = md.connect(DB)
NEWEST = max(r[0] for r in conn.execute("SELECT year FROM batted_ball_league_season"))
STAND_IN, NO_GATE = NEWEST - 1, NEWEST - 2
RAW_YEAR = {NO_GATE: STAND_IN}            # the second stand-in has no raw rows: its picture borrows the first one's balls
CSS = (HERE / "bbp.css").read_text()


def esc(s):
    return html.escape(s, quote=True)


# ------------------------------------------------------------------ words
def headline(p, pit):
    """Two phrases: the kind of contact, and how good it is (from the expected-wOBA rank; None without a contact model)."""
    mix = p["mix"]
    kind = max(("gb", "ld", "fb"), key=lambda k: mix[k])
    typ = {"gb": "Ground-ball", "ld": "Line-drive", "fb": "Fly-ball"}[kind] + (" pitcher" if pit else " hitter")
    xw = next((m for m in p["metrics"] if m["key"] == "xw"), None)
    if xw is None or xw["rank"] is None:
        return typ, None, 215
    r = xw["rank"]
    if pit:
        qual = "Limits hard contact" if r >= 67 else ("Gives up hard contact" if r < 34 else "Average contact allowed")
    else:
        qual = "Strong contact" if r >= 67 else ("Weak contact" if r < 34 else "Average contact")
    return typ, qual, round(240 - r * 2.4)


def summary(p, pit, extra=""):
    typ, qual, _ = headline(p, pit)
    bits = [f"{typ}{', ' + qual.lower() if qual else ''}. {p['bip']} batted balls{' allowed' if pit else ''} in {p['year']}."]
    for m in p["metrics"]:
        if m["key"] in ("ev", "hard", "barrel", "xw"):
            lg = f", league {m['league']:.{m['dec']}f}{m['suffix']}" if m["league"] is not None else f", the league's hardest quarter starts at {p['cut']:.0f} mph"
            bits.append(f"{m['label']} {m['value']:.{m['dec']}f}{m['suffix']}{lg}.")
    bits.append("Mix: " + ", ".join(f"{n} {p['mix'][k]:.0f}%" for k, n in vz.CLASSES) + ".")
    if p["luck"]:
        lk = p["luck"]
        bits.append(f"{'Allowed' if pit else 'Produced'} {lk['produced']:.3f} on contact; the contact should have {'allowed' if pit else 'produced'} {lk['expected']:.3f}.")
    return " ".join(bits) + extra


# ------------------------------------------------------------------ card shells
def season_select(p):
    opts = "".join(f'<option value="{y}"{" selected" if y == p["year"] else ""}>{y}</option>' for y in p["seasons"])
    return f'<select class="pctile-year-select" title="Season" aria-label="Season">{opts}</select>'


def shell(title, p, pit, body, cls):
    n = f'<span class="bbp-n">{p["bip"]} batted balls{" allowed" if pit else ""}</span>'
    return f'<section class="panel bbp {cls}"><h2>{title}{season_select(p)}{n}</h2>{body}</section>'


def so_far(p):
    return f'<p class="bbp-sofar">{p["bip"]} batted balls so far. Figures show from {md.MIN_BATTED_BALLS}.</p>'


def head1(p, pit, with_luck=None):
    typ, qual, qh = headline(p, pit)
    q = f'<span class="q" style="--qh:{qh}">{qual}</span>' if qual else ""
    v = ""
    if with_luck:
        kind, word = with_luck
        v = f'<span class="v {kind}">{"🍀 " if kind == "lucky" else ("▽ " if kind == "unlucky" else "")}{word}</span>'
    return f'<p class="bbp-head1"><span>{typ}</span>{q}{v}</p>'


def fig(svg, label):
    return f'<figure class="bbp-fig" role="img" aria-label="{esc(label)}">{svg}</figure>'


def fp_data(pid, side, p):
    fpd = md.fingerprint(conn, LEAGUE_DIR, pid, side, p["year"], RAW_YEAR.get(p["year"]))
    if not p["gate"]:
        fpd["cells"] = None            # no contact model that season: no wash, no league outline, no barrel zone
        fpd["model"] = None
        fpd.pop("class_mine", None)
        fpd.pop("class_league", None)
    return fpd


# ------------------------------------------------------------------ concepts
def c1_fingerprint(pid, side, p):
    pit = side == "pitcher"
    if not p["enough"]:
        return shell("Batted balls allowed" if pit else "Batted balls", p, pit, so_far(p), "bbp-c1")
    fpd = fp_data(pid, side, p)
    svg = vz.fingerprint(fpd, p, pit)
    legend = ('<p class="bbp-legend">Solid: where half of his contact lands. Dashed: the league. Gold: barrels.</p>' if not pit else
              '<p class="bbp-legend">Solid: where half of the contact he allows lands. Dashed: the league. Gold: barrels.</p>')
    if not p["gate"]:
        legend = '<p class="bbp-legend">Solid: where half of his contact lands. Quality shading needs the league\'s contact model, which that season lacked.</p>'
    body = head1(p, pit) + fig(svg, summary(p, pit)) + legend
    return shell("Batted balls allowed" if pit else "Batted balls", p, pit, body, "bbp-c1")


def c2_ribbon(pid, side, p):
    pit = side == "pitcher"
    if not p["enough"]:
        return shell("Batted balls allowed" if pit else "Batted balls", p, pit, so_far(p), "bbp-c2")
    fpd = fp_data(pid, side, p)
    svg = vz.ribbon(p, fpd, pit)
    typ, qual, qh = headline(p, pit)
    legend = ('<p class="bbp-legend">Triangles: the league. Gold: barrels. Red is better, blue is worse.</p>' if p["gate"]
              else '<p class="bbp-legend">Triangles: the league. Colour needs the league\'s contact model, which that season lacked.</p>')
    body = head1(p, pit) + fig(svg, summary(p, pit)) + legend
    return shell("Batted balls allowed" if pit else "Batted balls", p, pit, body, "bbp-c2")


def luck_part(p, pit):
    if not p["luck"]:
        return None
    svg, kind = vz.gauge(p, md.luck_scores(conn, p["side"], p["year"]), pit)
    return svg, kind


def c3_gauge(pid, side, p):
    pit = side == "pitcher"
    title = "Luck on contact" if not pit else "Luck on contact allowed"
    if not p["enough"]:
        return shell(title, p, pit, so_far(p), "bbp-c3")
    lp = luck_part(p, pit)
    if lp is None:
        return shell(title, p, pit, f'<p class="bbp-quiet">Not available for {p["year"]}: the league did not have enough data that season to judge it.</p>', "bbp-c3")
    svg, kind = lp
    word = vz.verdict_word(kind)
    lk = p["luck"]
    sr = (f"{word}. {'Allowed' if pit else 'Produced'} {lk['produced']:.3f} on contact; the contact {'he allowed ' if pit else ''}should have "
          f"{'allowed' if pit else 'produced'} {lk['expected']:.3f}.")
    body = (f'<p class="bbp-gauge-head"><span class="v-{kind}">{word}</span></p>' + fig(svg, sr)
            + '<p class="bbp-legend">Grey bars: how the league\'s players run. Hover the marker for the numbers.</p>')
    return shell(title, p, pit, body, "bbp-c3")


def c4_merged(pid, side, p):
    pit = side == "pitcher"
    title = "Batted balls allowed" if pit else "Batted balls"
    if not p["enough"]:
        return shell(title, p, pit, so_far(p), "bbp-c4")
    fpd = fp_data(pid, side, p)
    lp = luck_part(p, pit)
    hl = head1(p, pit, (lp[1], vz.verdict_word(lp[1])) if lp else None)
    body = '<div class="bbp-merged">' + hl + fig(vz.fingerprint(fpd, p, pit), summary(p, pit))
    if lp:
        body += fig(lp[0], summary(p, pit))
    else:
        body += f'<p class="bbp-quiet">Luck on contact is not available for {p["year"]}: the league did not have enough data that season to judge it.</p>'
    if not p["gate"]:
        body += '<p class="bbp-legend">Solid: where half of ' + ("the contact he allows" if pit else "his contact") + ' lands. Shading, the league\'s outline and barrels need the league\'s contact model, which that season lacked.</p>'
    else:
        body += ('<p class="bbp-legend">Solid: his contact. Dashed: the league. Gold: barrels. Grey bars: how the league runs on luck.</p>'
                 if not pit else '<p class="bbp-legend">Solid: the contact he allows. Dashed: the league. Gold: barrels. Grey bars: how the league runs on luck.</p>')
    return shell(title, p, pit, body + "</div>", "bbp-c4")


# the baseline: a few rows in the percentile rankings panel
def baseline_rows(p, pit):
    head = f'<div class="bbp-subhead">Batted balls{" allowed" if pit else ""}</div>'
    if not p["enough"]:
        return head + f'<div class="pctile-row"><span class="bbp-sofar">{p["bip"]} batted balls so far. Rankings start at {md.MIN_BATTED_BALLS}.</span></div>'
    rows = ""
    lk = p["luck"]
    for m in p["metrics"]:
        if m["key"] not in ("ev", "hard", "barrel", "xw", "gb") or m["rank"] is None:
            continue
        cls, text = ("", "")
        if m["key"] == "xw" and lk and lk["shown"]:
            cls, text = ("tag-lucky", "🍀 Lucky") if lk["lucky"] else ("tag-unlucky", "▽ Unlucky")
        rows += (f'<div class="pctile-row"><span class="pctile-label">{m["label"]}</span>'
                 f'<span class="pctile-val">{m["value"]:.{m["dec"]}f}{m["suffix"] if m["suffix"] != " mph" else ""}</span>'
                 f'<span class="pctile-track"><span class="pctile-fill" style="width:{m["rank"]}%; --pctile:{m["rank"]}"></span>'
                 f'<span class="pctile-dot" style="left:{m["rank"]}%; --pctile:{m["rank"]}"></span></span>'
                 f'<span class="pctile-num" style="--pctile:{m["rank"]}">{m["rank"]}</span><span class="pctile-tag {cls}">{text}</span></div>')
    return head + rows


def baseline_panel(pid, side, p):
    pit = side == "pitcher"
    return ('<section class="panel bbp bbp-rows"><h2>Percentile Rankings' + season_select(p) + '</h2><div class="pctile-grid bbp-rows">'
            + baseline_rows(p, pit) + "</div></section>")


CONCEPTS = {"c1-fingerprint": c1_fingerprint, "c2-ribbon": c2_ribbon, "c3-luck-gauge": c3_gauge, "c4-merged-card": c4_merged}

# ------------------------------------------------------------------ page helpers
TIP_JS = """() => {
  if (window.__bbpTip) return; const tip = document.createElement('div'); tip.className = 'bbp-tip'; tip.hidden = true; document.body.appendChild(tip);
  document.addEventListener('mousemove', e => { const t = e.target.closest && e.target.closest('[data-tip]');
    if (!t) { tip.hidden = true; return; } tip.textContent = t.dataset.tip; tip.hidden = false;
    const w = tip.offsetWidth; const x = Math.min(e.pageX + 12, document.documentElement.scrollWidth - w - 8);
    tip.style.left = Math.max(8, x) + 'px'; tip.style.top = (e.pageY + 14) + 'px'; });
  window.__bbpTip = tip; }"""


NARROW_CSS = ".bbp, .bbp-sheet { max-width: 342px; }"      # see the note on narrow shots in the README


def open_player(pg, pid, need_panel=True, narrow=False):
    pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
    if need_panel:
        pg.wait_for_selector("#pctile-main", state="attached")
    pg.wait_for_timeout(1500)
    pg.add_style_tag(content=CSS + (NARROW_CSS if narrow else ""))
    pg.evaluate(TIP_JS)


def inject_card(pg, h):
    pg.evaluate("h => { const a = document.querySelector('#recent-form') || document.querySelector('#pctile-main').closest('.panel'); a.insertAdjacentHTML('afterend', h); }", h)
    pg.wait_for_timeout(200)


def inject_rows(pg, h):
    pg.evaluate("h => { const g = document.querySelector('#pctile-main .split-overall .pctile-grid'); g.classList.add('bbp-rows'); g.insertAdjacentHTML('beforeend', h); }", h)
    pg.wait_for_timeout(200)


def shot(pg, sel, name, narrow, extra_below=0):
    el = pg.locator(sel).first
    el.scroll_into_view_if_needed()
    box = el.bounding_box()
    sx, sy = pg.evaluate("[window.scrollX, window.scrollY]")
    clip = {"x": max(0, box["x"] + sx - 8), "y": max(0, box["y"] + sy - 8), "width": 390 if narrow else box["width"] + 16,
            "height": min(box["height"] + 16 + extra_below, 1900)}
    path = OUT / f"{name}-{'narrow' if narrow else 'desktop'}.png"
    pg.screenshot(path=str(path), full_page=True, clip=clip)
    w = int.from_bytes(path.read_bytes()[16:20], "big")
    assert not narrow or w == 390, (name, w)


def hover(pg, sel_js):
    c = pg.evaluate(sel_js)
    pg.mouse.move(c[0], c[1])
    pg.wait_for_timeout(250)


HOVER = {
    "c1-fingerprint": "() => { let best = null, n = -1; document.querySelectorAll('.bbp-fp .tip').forEach(r => { const m = (r.dataset.tip.match(/: (\\d+) of/) || [0, 0]); "
                      "if (+m[1] > n) { n = +m[1]; best = r; } }); const b = best.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }",
    "c2-ribbon": "() => { const r = [...document.querySelectorAll('.bbp-rb .tip')].find(x => x.dataset.tip.startsWith('Fly')); const b = r.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }",
    "c3-luck-gauge": "() => { const r = document.querySelector('.bbp-gg circle.tip'); const b = r.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }",
    "c4-merged-card": "() => { let best = null, n = -1; document.querySelectorAll('.bbp-fp .tip').forEach(r => { const m = (r.dataset.tip.match(/: (\\d+) of/) || [0, 0]); "
                      "if (+m[1] > n) { n = +m[1]; best = r; } }); const b = best.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }",
}


def sheet(pg, parts):
    pg.evaluate("""parts => {
      const col = document.querySelectorAll('#tab-overview .columns .panel-stack')[1];
      const box = document.createElement('div'); box.id = 'bbp-sheet'; box.className = 'bbp-sheet';
      parts.forEach(([label, h]) => { const c = document.createElement('p'); c.className = 'bbp-state'; c.textContent = label; box.appendChild(c);
        const w = document.createElement('div'); w.innerHTML = h; box.appendChild(w.firstElementChild || w); });
      col.prepend(box); }""", parts)
    pg.wait_for_timeout(250)
    return "#bbp-sheet"


def run():
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for narrow in (False, True):
            vp = {"width": 390 if narrow else 1240, "height": 1300}
            for name, build in {"b0-baseline-rows": baseline_panel, **CONCEPTS}.items():
                for who, pid, side in (("hitter", HITTER, "batter"), ("pitcher", PITCHER, "pitcher")):
                    ctx = b.new_context(viewport=vp)
                    pg = ctx.new_page()
                    errors = []
                    pg.on("pageerror", lambda e: errors.append(str(e)))
                    open_player(pg, pid, narrow=narrow)
                    p = md.profile(conn, pid, side, NEWEST)
                    if name == "b0-baseline-rows":
                        inject_rows(pg, baseline_rows(p, side == "pitcher"))
                        shot(pg, ".panel:has(#pctile-main)", f"{name}-{who}", narrow)
                    else:
                        inject_card(pg, build(pid, side, p))
                        shot(pg, ".bbp", f"{name}-{who}", narrow)
                        if who == "hitter":                                 # the numbers on hover
                            hover(pg, HOVER[name])
                            shot(pg, ".bbp", f"hover-{name}", narrow, extra_below=90)
                            if name in ("c4-merged-card",) and not narrow:
                                pg.mouse.move(5, 5)
                                shot(pg, "#tab-overview .columns .panel-stack >> nth=1", f"placement-{name}", False)
                    if name == "b0-baseline-rows" and who == "hitter" and not narrow:
                        shot(pg, "#tab-overview .columns .panel-stack >> nth=1", f"placement-{name}", False)
                    assert not errors, errors
                    ctx.close()
                # the states, stacked: below the minimum (a stand-in season), and a season with no contact model, hitter and pitcher
                ctx = b.new_context(viewport=vp)
                pg = ctx.new_page()
                open_player(pg, HITTER, narrow=narrow)
                below = md.profile(conn, HITTER, "batter", STAND_IN)
                nog_h, nog_p = md.profile(conn, NOGATE_HITTER, "batter", NO_GATE), md.profile(conn, PITCHER, "pitcher", NO_GATE)
                if name == "b0-baseline-rows":
                    wrap = lambda pid, side, p: ('<section class="panel bbp bbp-rows"><h2>Percentile Rankings' + season_select(p) + '</h2><div class="pctile-grid bbp-rows">'  # noqa: E731
                                                 + baseline_rows(p, side == "pitcher") + "</div></section>")
                else:
                    wrap = build
                parts = [(f"Below the minimum: {below['bip']} batted balls (a stand-in season)", wrap(HITTER, "batter", below)),
                         (f"A season with no contact model, hitter ({NO_GATE}, a stand-in season)", wrap(NOGATE_HITTER, "batter", nog_h)),
                         (f"A season with no contact model, pitcher ({NO_GATE}, a stand-in season)", wrap(PITCHER, "pitcher", nog_p))]
                shot(pg, sheet(pg, parts), f"states-{name}", narrow)
                ctx.close()
            # nothing to show: a player with no aggregate rows (and, the same, a league with no aggregates) gets no block and no error
            ctx = b.new_context(viewport=vp)
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            open_player(pg, EMPTY, need_panel=False, narrow=narrow)
            shot(pg, "#tab-overview .columns .panel-stack >> nth=1", "hidden-no-rows", narrow)
            assert not errs, errs
            ctx.close()
        b.close()


if __name__ == "__main__":
    run()
    print(sorted(p.name for p in OUT.glob("*.png")))
    h = md.profile(conn, HITTER, "batter", NEWEST)
    f = md.fingerprint(conn, LEAGUE_DIR, HITTER, "batter", NEWEST)
    print("cost: his balls", round(f["ms_player"], 2), "ms; league model", round(f["ms_model"], 1), "ms (cold or cached); his balls", len(f["balls"]))
