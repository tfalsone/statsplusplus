"""Recent form v3 smoothing mockups: four panels per hitter (now, curve, light data smoothing, adaptive points) from real route
payloads on the snapshot copy. Mockups only: nothing here is wired into the app. Writes /tmp/mock145b/v3/*.html and prints the numbers."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, "/home/thomas/projects/statsplusplus-wt-145rb/src")
from statsplusplus.data import recent_form as rf

SNAP = Path("/tmp/mock145b/prodsnap/emlb")
OUT = Path("/tmp/mock145b/v3")
OUT.mkdir(exist_ok=True)
conn = sqlite3.connect(f"file:{SNAP / 'league.db'}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
PLAYERS = {"long": 232, "short": 45025}          # Ronald Acuna Jr. (200 PA in the sample) and a 124 PA hitter (25 points at 100)
CSS = (Path("/home/thomas/projects/statsplusplus-wt-145rb/web/static/recent_form.css")).read_text()

data = {}
for name, pid in PLAYERS.items():
    per = {}
    for w in (25, 50, 100, 200):
        j = rf.recent_form(conn, SNAP, pid, window=w, stat="woba")
        per[str(w)] = {k: j[k] for k in ("n", "enough", "current", "season_value", "league", "form", "form_text", "earlier", "band",
                                          "higher_is_better", "points", "label", "unit", "unit_name", "window")}
    data[name] = per
    j = per["100"]
    v = [p["v"] for p in j["points"]]
    step = sum(abs(b - a) for a, b in zip(v, v[1:])) / (len(v) - 1)
    ma = [sum(v[max(0, i - 2): i + 3]) / len(v[max(0, i - 2): i + 3]) for i in range(len(v))]
    step_ma = sum(abs(b - a) for a, b in zip(ma, ma[1:])) / (len(ma) - 1)
    peak_raw, peak_ma = v.index(max(v)), ma.index(max(ma))
    print(f"{name} pid {pid}: PA {j['n']}, points at 100 = {len(v)}; mean step raw {step:.4f} -> 5-pt average {step_ma:.4f} "
          f"({100 * (1 - step_ma / step):.0f}% smoother); peak {max(v):.3f} -> {max(ma):.3f} ({max(v) - max(ma):+.3f}); "
          f"peak position moves {peak_ma - peak_raw:+d} points; NOW exact {v[-1]:.3f} vs drawn end {ma[-1]:.3f} ({ma[-1] - v[-1]:+.3f}); "
          f"min {min(v):.3f} -> {min(ma):.3f}")
    for w in (25, 50, 100, 200):
        print(f"   window {w}: {len(per[str(w)]['points'])} points")

JS = r"""
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const ord = n => n + ((n % 100 >= 11 && n % 100 <= 13) ? 'th' : ({1:'st',2:'nd',3:'rd'}[n % 10] || 'th'));
const dtxt = d => { const p = d.split('-').map(Number); return MON[p[1]-1] + ' ' + ord(p[2]); };
const fmt = v => v.toFixed(3).replace(/^0/, '');
const QUEUE = [];
const SVGNS = 'http://www.w3.org/2000/svg';
const el = (n, a) => { const e = document.createElementNS(SVGNS, n); for (const k in a) e.setAttribute(k, a[k]); return e; };
function ma5(v) { return v.map((_, i) => { const s = v.slice(Math.max(0, i - 2), i + 3); return s.reduce((a, b) => a + b, 0) / s.length; }); }
/* Fritsch-Carlson monotone cubic through every point: it never overshoots a real value */
function monotone(xs, ys) {
  const n = xs.length, d = [], m = [];
  for (let i = 0; i < n - 1; i++) d.push((ys[i + 1] - ys[i]) / ((xs[i + 1] - xs[i]) || 1e-9));
  m[0] = d[0]; m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (d[i] === 0) { m[i] = 0; m[i + 1] = 0; continue; }
    const a = m[i] / d[i], b = m[i + 1] / d[i], s = a * a + b * b;
    if (s > 9) { const t = 3 / Math.sqrt(s); m[i] = t * a * d[i]; m[i + 1] = t * b * d[i]; }
  }
  let p = 'M' + xs[0].toFixed(1) + ' ' + ys[0].toFixed(1);
  for (let i = 0; i < n - 1; i++) {
    const h = xs[i + 1] - xs[i];
    p += 'C' + (xs[i] + h / 3).toFixed(1) + ' ' + (ys[i] + m[i] * h / 3).toFixed(1) + ' ' + (xs[i + 1] - h / 3).toFixed(1) + ' ' + (ys[i + 1] - m[i + 1] * h / 3).toFixed(1) + ' ' + xs[i + 1].toFixed(1) + ' ' + ys[i + 1].toFixed(1);
  }
  return p;
}
const RAMP = (s, b) => s <= b ? 0 : Math.min(1, 0.4 + 0.6 * (s - b) / b);
function chart(host, j, mode, w) {
  const all = j.points, pts = mode === 'daily' ? all.filter((p, i) => i === all.length - 1 || all[i + 1].d !== p.d) : all, W = host.clientWidth, H = 210, L = 58, R = 54, T = 8, B = 8, pw = W - L - R, ph = H - T - B;
  const raw = pts.map(p => p.v), drawn = mode === 'smooth' ? ma5(raw) : raw;
  const vals = raw.concat(drawn, [j.league]);
  let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * 0.1; lo -= pad; hi += pad;
  const y = v => T + ph * (1 - (v - lo) / (hi - lo));
  const t0 = Date.parse(pts[0].d), t1 = Date.parse(pts[pts.length - 1].d), span = Math.max(1, t1 - t0);
  const xs = pts.map(p => L + pw * (Date.parse(p.d) - t0) / span);
  const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H });
  const defs = el('defs'), g = el('linearGradient', { id: 'g' + host.id, gradientUnits: 'userSpaceOnUse', x1: 0, x2: 0, y1: T, y2: T + ph });
  for (let k = 0; k <= 12; k++) {
    const v = hi - (hi - lo) * k / 12, s = (j.higher_is_better ? 1 : -1) * (v - j.earlier);
    const better = j.form ? RAMP(s, j.band) : 0, worse = j.form ? RAMP(-s, j.band) : 0;
    const st = el('stop', { offset: k / 12 }); st.style.stopColor = `color-mix(in srgb, ${better > 0 ? 'var(--rf-hot-line)' : 'var(--rf-cold-line)'} ${Math.round((better > 0 ? better : worse) * 100)}%, var(--text-dim))`;
    g.appendChild(st);
  }
  defs.appendChild(g); svg.appendChild(defs);
  const step = hi - lo > 0.3 ? 0.1 : 0.05;
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
    svg.appendChild(el('line', { 'class': 'rf-grid', x1: L, x2: W - R, y1: y(v), y2: y(v) }));
    const t = el('text', { x: L - 9, y: y(v) + 3.5, 'text-anchor': 'end' }); t.textContent = fmt(v); svg.appendChild(t);
  }
  svg.appendChild(el('path', { 'class': 'rf-axis', d: `M${L - 4} ${T} H${L} V${T + ph} H${L - 4}` }));
  svg.appendChild(el('line', { 'class': 'rf-league-line', x1: L, x2: W - R + 4, y1: y(j.league), y2: y(j.league) }));
  const ll = el('text', { 'class': 'rf-lglab', x: W - R + 7, y: y(j.league) - 1 }); ll.textContent = 'Lg avg'; svg.appendChild(ll);
  const lv = el('text', { 'class': 'rf-lglab', x: W - R + 7, y: y(j.league) + 10 }); lv.textContent = fmt(j.league); svg.appendChild(lv);
  const poly = (ys) => ys.map((v, i) => (i ? 'L' : 'M') + xs[i].toFixed(1) + ' ' + y(v).toFixed(1)).join('');
  if (mode === 'smooth') svg.appendChild(el('path', { 'class': 'rf-trend', d: poly(raw), stroke: 'var(--text-dim)', 'stroke-opacity': 0.35, 'stroke-width': 1 }));
  const path = mode === 'curve' ? monotone(xs, drawn.map(y)) : poly(drawn);
  svg.appendChild(el('path', { 'class': 'rf-trend', d: path, stroke: `url(#g${host.id})` }));
  if (mode === 'adaptive' && pts.length < 40) pts.forEach((p, i) => svg.appendChild(el('circle', { cx: xs[i], cy: y(raw[i]), r: 2.6, fill: 'var(--surface)', stroke: 'var(--text-dim)', 'stroke-width': 1.4 })));
  svg.appendChild(el('circle', { cx: xs[xs.length - 1], cy: y(raw[raw.length - 1]), r: 3.5, 'class': 'rf-dot' }));      /* NOW is always the exact value */
  const tip = document.createElement('div'); tip.className = 'rf-tip'; tip.hidden = true;
  host.textContent = ''; host.appendChild(svg); host.appendChild(tip); host.classList.add('rf-chart');
  host._show = (i) => { const p = pts[i];
    tip.hidden = false; tip.innerHTML = `<div class="rf-t-m">wOBA: ${fmt(raw[i])}</div><div class="rf-t-m">Last PA: ${dtxt(p.d)}</div><div class="rf-t-d">PA ${Math.max(1, p.pa - w + 1)}\u2013${p.pa}</div>`;
    const gd = el('line', { 'class': 'rf-guide', x1: xs[i], x2: xs[i], y1: T, y2: T + ph }); const dot = el('circle', { 'class': 'rf-hdot', cx: xs[i], cy: y(raw[i]), r: 4.5 });
    svg.querySelectorAll('.rf-guide,.rf-hdot').forEach(e => e.remove()); svg.appendChild(gd); svg.appendChild(dot);
    tip.style.left = (xs[i] + 12 + tip.offsetWidth > W ? xs[i] - 12 - tip.offsetWidth : xs[i] + 12) + 'px'; };
  host.onpointermove = ev => { const r = svg.getBoundingClientRect(), px = (ev.clientX - r.left) * (W / r.width); let b = 0, bd = 1e9;
    xs.forEach((x, i) => { const d = Math.abs(x - px); if (d <= bd) { bd = d; b = i; } }); host._show(b); };
}
function panel(root, key, mode, w, caption, strip) {
  const j = DATA[key][String(w)], box = document.createElement('div');
  const verdict = j.form === 'hot' ? 'Running hot' : j.form === 'cold' ? 'Running cold' : j.form === 'steady' ? 'Steady' : j.form_text;
  const cls = j.form === 'hot' ? 'rf-hot' : j.form === 'cold' ? 'rf-cold' : '';
  box.innerHTML = `<p class="cap">${caption}</p><section class="panel rf"><h2><span class="rf-title"><button class="rf-val rf-n" type="button">${w}</button><span class="rf-fixed">PAs Rolling</span><button class="rf-val" type="button">wOBA</button></span></h2>` +
    (strip || '') + `<p class="rf-sum"><b class="rf-num ${cls}">${fmt(j.current)}</b><span class="rf-dim">now</span><span class="rf-dim">\u00b7</span><span class="rf-num">${fmt(j.season_value)}</span><span class="rf-dim">season</span><span class="rf-dim">\u00b7</span><span class="rf-verdict ${cls}">${verdict}</span></p><div id="c${root.children.length}${key}${mode}" class="rf-chart"></div></section>`;
  root.appendChild(box);
  QUEUE.push([box.querySelector('.rf-chart'), j, mode, w]);
}
"""

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Recent form v3 smoothing mockups: %(name)s</title>
<style>:root{--bg:#1a1a2e;--surface:#16213e;--border:#0f3460;--text:#e0e0e0;--text-dim:#8a8a9a;--accent:#e94560;--highlight:#0f3460;--green:#4ecca3;--red:#e94560}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:13px/1.5 "SF Mono",Consolas,Monaco,monospace}.panel{background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:12px}
.stage{display:grid;grid-template-columns:repeat(auto-fit,minmax(%(minw)spx,1fr));gap:16px;padding:%(pad)spx;max-width:1300px;margin:0 auto}.cap{font-size:11px;color:var(--text-dim);margin:0 0 4px;min-height:34px}
.rf-strip-off{display:flex;justify-content:center;margin:0 0 6px}.rf-strip-off span{padding:3px 12px;border:1px solid var(--border);color:var(--text)}.rf-strip-off span.off{color:var(--text-dim);text-decoration:line-through;opacity:.6}.rf-strip-off span.on{background:var(--highlight);font-weight:700;box-shadow:inset 0 -2px 0 var(--green)}
%(css)s</style></head><body><main class="stage" id="stage"></main><script>const DATA = %(data)s;%(js)s
%(run)s</script></body></html>"""

RUNS = {
    "long": """
const strip = (on, off) => '<div class="rf-strip-off">' + [25,50,100,200].map(w => '<span class="' + (w === on ? 'on' : off.includes(w) ? 'off' : '') + '">' + w + '</span>').join('') + '</div>';
panel(stage, 'long', 'plain', 50, 'Before: Ronald Acuna Jr., 200 PA, the 50 window as it is today (151 points thinned to 140, straight segments).');
panel(stage, 'long', 'curve', 50, '(a) Curve smoothing only: monotone cubic through the exact points. No data change.');
panel(stage, 'long', 'smooth', 50, '(b) Light smoothing of the drawn line: 5-point centred average, the raw line faint underneath. Tooltip stays exact.');
panel(stage, 'long', 'daily', 50, '(d) found while measuring: one point per game day (the window ending on that day\\'s last plate appearance). The vertical stalks in the other panels are several plate appearances on one date sharing one x.');
panel(stage, 'long', 'adaptive', 100, '(c) Adaptive: the 100 window (101 points) is the longest that gives 30 or more; 200 is greyed out (one point). No thinning below 140 points.', strip(100, [200]));
""",
    "short": """
const strip = (on, off) => '<div class="rf-strip-off">' + [25,50,100,200].map(w => '<span class="' + (w === on ? 'on' : off.includes(w) ? 'off' : '') + '">' + w + '</span>').join('') + '</div>';
panel(stage, 'short', 'plain', 100, 'Before: 124 PA at the 100 window is 25 points, drawn as a jagged line.');
panel(stage, 'short', 'curve', 100, '(a) Curve smoothing only: monotone cubic through the 25 exact points.');
panel(stage, 'short', 'smooth', 100, '(b) Light smoothing of the drawn line (5-point average over 25 points), raw faint underneath.');
panel(stage, 'short', 'daily', 100, '(d) one point per game day at the 100 window: no vertical stalks.');
panel(stage, 'short', 'adaptive', 50, '(c) Adaptive: the window menu greys out 100 and 200 (a window needs at least 30 points: 129 PA for 100), the default becomes the longest window that gives 30 or more points (50, 75 points), and a series under 40 points would show markers.', strip(50, [100, 200]));
panel(stage, 'short', 'adaptive', 100, '(c, if the user insists on 100) the same 25 points with markers, so nobody reads the line as more than 25 numbers.', strip(100, [200]));
""",
}

for name in PLAYERS:
    for label, minw, pad in (("desktop", 560, 16), ("narrow", 374, 8)):
        html = PAGE % {"name": name, "minw": minw, "pad": pad, "css": CSS, "data": json.dumps(data), "js": JS, "run": "const stage = document.getElementById('stage');" + RUNS[name] + "\nQUEUE.forEach(q => chart(...q));"}
        (OUT / f"{name}-{label}.html").write_text(html)
print("written")
