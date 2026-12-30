"""Mockups (#145, no wiring): folding the Statcast essentials into an EXISTING panel of the player page's Overview tab, with the Statcast teaser
panel removed. Real page and real payload: the script opens the real player page from serve.py on a SNAPSHOT copy of league data (never live data),
hides the teaser, fetches the real /api/player/<pid>/batted-balls payload and builds each option's markup into the existing panel in the browser
(textContent only). Nothing in the app is changed.

Usage: PREVIEW_URL=http://127.0.0.1:<port> HITTER=<id> PITCHER=<id> SMALL_HITTER=<id under 50 balls> SMALL_PITCHER=<id under 50 balls> NO_ROWS=<id> \
       python mockups.py <out dir>

Options (each at 1240 px and the real 390 px viewport; the page is wider than 390 px on every page, issue #141, so the narrow shots are of the panel):
  A  words in the "<year> Stats" panel: one line under the stats table.
  B  words and a one-line class bar at the top of the "Percentile Rankings" panel (recommended).
  C  words and a small map of his balls at the top of the "Percentile Rankings" panel.
"""
import json
import re
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ["PREVIEW_URL"]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
E = {k: os.environ[k] for k in ("HITTER", "PITCHER", "SMALL_HITTER", "SMALL_PITCHER", "NO_ROWS")}
LOG: dict = {"errors": []}

CSS = """
.mk-contact { margin: 10px 0 0; padding: 8px 0 0; border-top: 1px solid var(--border); }
.mk-contact.mk-top { margin: 0 0 12px; padding: 0 0 10px; border-top: 0; border-bottom: 1px solid var(--border); }
.mk-contact .bbc-head { margin: 0 0 6px; font-size: 14px; }
.mk-contact.mk-A .bbc-head { margin: 0; }
.mk-contact .mk-row { display: flex; align-items: center; gap: 10px 14px; flex-wrap: wrap; }
.mk-contact .mk-grow { flex: 1 1 200px; min-width: 0; }
.mk-contact .mk-link { color: var(--green); font-size: 12px; white-space: nowrap; }
.mk-contact .mk-bar { display: flex; gap: 1px; height: 10px; border-radius: 2px; overflow: hidden; }
.mk-contact .mk-bar span { display: block; height: 100%; }
.mk-contact .mk-cap { margin: 4px 0 0; font-size: 11px; color: var(--text-dim); }
.mk-contact .mk-thumb { flex: 0 0 auto; width: 84px; }
.mk-contact .mk-thumb svg { display: block; width: 100%; height: auto; }
.mk-contact .mk-thumb svg text { display: none; }
.mk-contact.mk-C .bbc-head { margin-bottom: 4px; }
"""

BUILD = """async ({opt, pid}) => {
  const css = document.createElement('style'); css.textContent = __CSS__; document.head.appendChild(css);
  for (const href of ['/static/statcast.css', '/static/batted_balls.css']) {
    if (!document.querySelector('link[href="' + href + '"]')) { const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = href; document.head.appendChild(l); }
  }
  const t = document.getElementById('sc-teaser'); if (t) { t.hidden = true; }                 /* the Statcast panel is gone from the Overview */
  const d = await (await fetch('/api/player/' + pid + '/batted-balls')).json();
  if (!d.show || d.state !== 'ok') { return {built: false, why: d.show ? d.state : 'no data'}; }
  const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const NS = 'http://www.w3.org/2000/svg';
  const svgEl = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs || {}) e.setAttribute(k, String(attrs[k])); return e; };
  const panels = [...document.querySelectorAll('#tab-overview .panel')];
  const byTitle = re => panels.find(p => p.querySelector('h2') && re.test(p.querySelector('h2').textContent.trim()));
  const wrap = make('div', 'bbc mk-contact mk-' + opt + (opt === 'A' ? '' : ' mk-top'));
  const head = make('p', 'bbc-head');
  head.appendChild(make('span', 'bbc-type', d.headline.type));
  if (d.headline.quality) { const q = make('span', 'bbc-q', d.headline.quality); q.style.setProperty('--t', String(d.headline.tone / 100)); head.appendChild(q); }
  if (d.results && d.results.kind) { head.appendChild(make('span', 'bbc-chip ' + d.results.kind, d.results.word)); }
  const link = make('a', 'mk-link', 'See Statcast'); link.href = '/player/' + pid + '/statcast';
  const pit = d.side === 'pitcher';
  const classBar = () => {
    const bar = make('div', 'mk-bar'); bar.setAttribute('role', 'img');
    bar.setAttribute('aria-label', d.statcast.classes.map(c => c.name + ' ' + Math.round(100 * c.share) + '%').join(', '));
    d.statcast.classes.forEach((c, i) => { const s = make('span'); s.style.width = (100 * c.share) + '%'; s.style.background = 'var(--sc-c' + i + ')';
      s.title = c.name + ': ' + (100 * c.share).toFixed(1) + '% of ' + (pit ? 'the balls he allowed' : 'his balls') + (c.lg != null ? ' (league ' + (100 * c.lg).toFixed(1) + '%)' : ''); bar.appendChild(s); });
    return bar;
  };
  if (opt === 'A') {
    const row = make('div', 'mk-row'); const g = make('div', 'mk-grow'); g.appendChild(head); row.appendChild(g); row.appendChild(link); wrap.appendChild(row);
    const p = byTitle(/Stats/); p.appendChild(wrap);
  } else if (opt === 'B') {
    const row = make('div', 'mk-row'); const g = make('div', 'mk-grow');
    g.appendChild(head); g.appendChild(classBar());
    g.appendChild(make('p', 'mk-cap', 'His balls by kind of contact; barrels are the red.'));
    row.appendChild(g); row.appendChild(link); wrap.appendChild(row);
    const p = byTitle(/^Percentile Rankings/); p.querySelector('h2').after(wrap);
  } else {
    const row = make('div', 'mk-row'); const g = make('div', 'mk-grow');
    g.appendChild(head); g.appendChild(link);
    const mp = window.StatcastMap.mount(d, make, svgEl); const th = make('div', 'mk-thumb'); th.setAttribute('aria-hidden', 'true');
    th.appendChild(mp.querySelector('svg'));
    row.appendChild(th); row.appendChild(g); wrap.appendChild(row);
    const p = byTitle(/^Percentile Rankings/); p.querySelector('h2').after(wrap);
  }
  return {built: true, panel: (opt === 'A' ? 'Stats' : 'Percentile Rankings')};
}""".replace("__CSS__", json.dumps(CSS))


def page(br, narrow):
    ctx = br.new_context(viewport={"width": 390 if narrow else 1240, "height": 1000})
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: LOG["errors"].append("pageerror: " + str(e)))
    pg.on("console", lambda m: LOG["errors"].append("console: " + m.text) if m.type == "error" else None)
    return ctx, pg


def open_player(pg, pid, opt=None):
    pg.goto(f"{BASE}/player/{pid}", wait_until="domcontentloaded")
    pg.wait_for_selector("#tab-overview .panel", timeout=20000)
    pg.wait_for_timeout(1500)
    if pg.locator("#sc-teaser").count():
        pg.wait_for_function("() => { const t = document.getElementById('sc-teaser'); return !t || t.hidden || !t.classList.contains('sc-wait'); }", timeout=20000)
    res = {"built": False}
    if opt:
        if pg.evaluate("!!window.StatcastMap") is False:
            pg.add_script_tag(url="/static/statcast_map.js")
        res = pg.evaluate(BUILD, {"opt": opt, "pid": pid})
        pg.wait_for_timeout(300)
    return res


def shot_panel(pg, name, regex):
    loc = pg.locator("#tab-overview .panel").filter(has=pg.locator("h2", has_text=re.compile(regex))).first
    loc.scroll_into_view_if_needed()
    loc.screenshot(path=str(OUT / f"{name}.png"))
    return pg.evaluate("""(re) => { const p = [...document.querySelectorAll('#tab-overview .panel')].find(e => e.querySelector('h2') && new RegExp(re).test(e.querySelector('h2').textContent.trim()));
      const r = p.getBoundingClientRect(); return {panelHeight: Math.round(r.height), panelWidth: Math.round(r.width), overflow: p.scrollWidth - p.clientWidth,
        teaserHidden: !document.getElementById('sc-teaser') || document.getElementById('sc-teaser').hidden}; }""", regex)


with sync_playwright() as p:
    br = p.chromium.launch()
    for narrow in (False, True):
        tag = "narrow" if narrow else "desktop"
        for who, pid in (("hitter", E["HITTER"]), ("pitcher", E["PITCHER"])):
            # today: the teaser panel
            ctx, pg = page(br, narrow)
            open_player(pg, pid)
            LOG[f"today-{who}-{tag}"] = {"teaser": pg.locator("#sc-teaser:not([hidden])").count(), "pageHeight": pg.evaluate("document.documentElement.scrollHeight")}
            if not narrow:
                pg.screenshot(path=str(OUT / f"0-today-{who}-overview-{tag}.png"), full_page=True)
            ctx.close()
            for opt, panel_re in (("A", "Stats"), ("B", "^Percentile Rankings"), ("C", "^Percentile Rankings")):
                ctx, pg = page(br, narrow)
                res = open_player(pg, pid, opt)
                LOG[f"{opt}-{who}-{tag}"] = {**res, **shot_panel(pg, f"{opt}-{who}-panel-{tag}", panel_re), "pageHeight": pg.evaluate("document.documentElement.scrollHeight")}
                if not narrow and who == "hitter":
                    pg.screenshot(path=str(OUT / f"{opt}-hitter-whole-overview-desktop.png"), full_page=True)
                ctx.close()
        # states, for the recommended option (B): under 50 balls, and a player with no rows at all
        for who, pid in (("under-50-hitter", E["SMALL_HITTER"]), ("under-50-pitcher", E["SMALL_PITCHER"]), ("no-statcast-data", E["NO_ROWS"])):
            ctx, pg = page(br, narrow)
            res = open_player(pg, pid, "B")
            LOG[f"B-{who}-{tag}"] = {**res, **shot_panel(pg, f"B-{who}-panel-{tag}", "^Percentile Rankings")}
            ctx.close()
    br.close()
LOG["errors"] = sorted(set(LOG["errors"]))
print(json.dumps(LOG, indent=1))
