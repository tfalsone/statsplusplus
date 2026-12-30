"""Build the MOCKUP script: a copy of web/static/recent_form.js with the "expected from his ratings" drawing patched in.

usage: make_mock_js.py <out.js>

Mockup only. The production file is read, never changed. Each patch is an exact-text anchor and the build fails when an anchor
is missing (the production file moved on), so a stale mockup cannot be made by accident. The three treatments are chosen at
run time by ``window.__EXP = {variant: 'E1'|'E2'|'E3', sentence: bool, off: bool}``; the server reply carries
``data.expected = {value, half, shown, steps?}`` (added by shoot.py in the browser's network layer, not by the app).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
src = (ROOT / "web/static/recent_form.js").read_text()

HELPERS = r"""
  /* ---------- MOCKUP: expected from his ratings ---------- */
  function expCfg() { return window.__EXP || { variant: 'E1' }; }
  function expectedOf(data) {
    var e = data.expected;
    if (!e || !e.shown || !data.enough || data.window < 50) { return null; }    /* under 50 there is no verdict either */
    return e;
  }
  function expRange(data, ex) { return fmt(data, ex.value - ex.half) + '\u2013' + fmt(data, ex.value + ex.half); }
  function expPlace(ex, data, c) {
    /* where the right-edge label sits: at the line, moved clear of the league label when they are close */
    var ye = c.y(ex.value), ly = data.league !== null ? c.y(data.league) : null;
    if (ly !== null && Math.abs(ye - ly) < 24) { return ye < ly ? ly - 26 : ly + 34; }
    return ye + 3;
  }
  function expStatus(data, ex) {
    var z = (data.current - ex.value) / ex.half, better = data.higher_is_better ? z : -z;
    return better > 1 ? 'ahead of his ratings' : better < -1 ? 'behind his ratings' : 'in line with his ratings';
  }
  function drawExpected(svg, data, ex, c) {
    var cfg = expCfg(), v = cfg.variant, T = c.T, B = c.T + c.ph, Rr = c.W - c.R, y = c.y;
    var yt = Math.max(T, y(ex.value + ex.half)), yb = Math.min(B, y(ex.value - ex.half)), ye = y(ex.value);
    var g = svgEl('g', { 'class': 'rf-exp' });
    var tone = { fill: 'var(--text-dim)' };
    function band() {
      if (ex.steps && ex.steps.length > 1 && data.x === 'date') {
        var d = '', i, s, xs, top = [], bot = [], t0 = Date.parse(c.pts[0].d), t1 = Date.parse(c.pts[c.pts.length - 1].d);
        var xd = function (iso) { return Math.min(Rr, Math.max(c.L, c.L + (Rr - c.L) * (Date.parse(iso) - t0) / Math.max(1, t1 - t0))); };
        for (i = 0; i < ex.steps.length; i += 1) {
          s = ex.steps[i]; xs = i === 0 ? c.L : xd(s.d);
          top.push([xs, Math.max(T, y(s.v + ex.half))]); bot.push([xs, Math.min(B, y(s.v - ex.half))]);
          var nx = i + 1 < ex.steps.length ? xd(ex.steps[i + 1].d) : Rr;
          top.push([nx, Math.max(T, y(s.v + ex.half))]); bot.push([nx, Math.min(B, y(s.v - ex.half))]);
        }
        d = 'M' + top.map(function (p) { return p[0].toFixed(1) + ' ' + p[1].toFixed(1); }).join(' L') + ' L' +
          bot.reverse().map(function (p) { return p[0].toFixed(1) + ' ' + p[1].toFixed(1); }).join(' L') + ' Z';
        var bp = svgEl('path', { d: d, 'class': 'rf-exp-band' });
        g.appendChild(bp);
        var cl = ex.steps.map(function (s2, k) {
          var a = k === 0 ? c.L : xd(s2.d), b = k + 1 < ex.steps.length ? xd(ex.steps[k + 1].d) : Rr;
          return (k === 0 ? 'M' : 'L') + a.toFixed(1) + ' ' + y(s2.v).toFixed(1) + ' L' + b.toFixed(1) + ' ' + y(s2.v).toFixed(1);
        }).join(' ');
        if (v === 'E1') { g.appendChild(svgEl('path', { d: cl, 'class': 'rf-exp-centre' })); }
      } else {
        g.appendChild(svgEl('rect', { x: c.L, y: yt, width: Rr - c.L, height: Math.max(1, yb - yt), 'class': 'rf-exp-band' }));
        if (v === 'E1') { g.appendChild(svgEl('line', { x1: c.L, x2: Rr, y1: ye, y2: ye, 'class': 'rf-exp-centre' })); }
      }
      if (v === 'E1') {
        var lab = svgEl('text', { 'class': 'rf-exp-lab', x: c.W - c.R + 7, y: expPlace(ex, data, c) });
        lab.textContent = 'Ratings';
        g.appendChild(lab);
      }
    }
    if (v === 'E1' || v === 'E2') { band(); }
    if (v === 'E2') {
      /* the cue: a short bar just outside the band for every stretch of the line that is out of it */
      var run = null, runs = [];
      c.pts.forEach(function (p) {
        var side = p.v === null ? 0 : p.v > ex.value + ex.half ? 1 : p.v < ex.value - ex.half ? -1 : 0;
        if (side !== 0 && run && run.side === side) { run.b = c.x(p); }
        else if (side !== 0) { run = { side: side, a: c.x(p), b: c.x(p) }; runs.push(run); }
        else { run = null; }
      });
      runs.forEach(function (r) {
        var yy = r.side > 0 ? yt - 3.5 : yb + 3.5;
        if (yy < T - 3 || yy > B + 3) { return; }
        g.appendChild(svgEl('line', { x1: r.a - 2, x2: r.b + 2, y1: yy, y2: yy, 'class': 'rf-exp-cue' }));
      });
    }
    if (v === 'E3') {
      var xw = Rr - 6, lab3 = svgEl('text', { 'class': 'rf-exp-lab', x: c.W - c.R + 7, y: expPlace(ex, data, c) });
      g.appendChild(svgEl('line', { x1: c.L, x2: Rr, y1: ye, y2: ye, 'class': 'rf-exp-dots' }));
      g.appendChild(svgEl('line', { x1: xw, x2: xw, y1: yt, y2: yb, 'class': 'rf-exp-whisker' }));
      g.appendChild(svgEl('line', { x1: xw - 4, x2: xw + 4, y1: yt, y2: yt, 'class': 'rf-exp-whisker' }));
      g.appendChild(svgEl('line', { x1: xw - 4, x2: xw + 4, y1: yb, y2: yb, 'class': 'rf-exp-whisker' }));
      g.appendChild(svgEl('line', { x1: xw - 6, x2: xw + 6, y1: ye, y2: ye, 'class': 'rf-exp-whisker rf-exp-mid' }));
      lab3.textContent = 'Ratings';
      g.appendChild(lab3);
    }
    svg.appendChild(g);
  }
  function expLegend(data, ex) {
    var p = make('p', 'rf-explain');
    var v = expCfg().variant;
    var sw = make('span', 'rf-sw rf-sw-' + v);
    sw.setAttribute('aria-hidden', 'true');
    p.appendChild(sw);
    p.appendChild(make('span', 'rf-explain-t', v === 'E3' ? 'Bar: where players with his ratings usually land.' : 'Shaded: where players with his ratings usually land.'));
    var b = make('button', 'rf-exp-toggle', 'Hide');
    b.type = 'button';
    b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', function () {
      var off = root.classList.toggle('rf-exp-off');
      b.textContent = off ? 'Show' : 'Hide';
      b.setAttribute('aria-pressed', String(off));
    });
    p.appendChild(b);
    return p;
  }
"""


def patch(text: str, anchor: str, new: str, count: int = 1) -> str:
    assert text.count(anchor) == count, f"anchor not found {text.count(anchor)}x: {anchor[:70]!r}"
    return text.replace(anchor, new)


s = src
s = patch(s, "  function chart(data) {\n", HELPERS + "\n  function chart(data) {\n")
s = patch(s, "    if (data.league !== null) { vals.push(data.league); }\n    var lo = Math.min",
          "    if (data.league !== null) { vals.push(data.league); }\n    var ex = expectedOf(data);\n    if (ex) { vals.push(ex.value); }\n    var lo = Math.min")
s = patch(s, "    var line = '', pen = 'M';",
          "    if (ex && !expCfg().off) { drawExpected(svg, data, ex, { x: x, y: y, L: L, W: W, R: R, T: T, ph: ph, pts: pts }); }\n    var line = '', pen = 'M';")
s = patch(s, "      tip.appendChild(make('div', 'rf-t-d', data.unit + ' ' + Math.max(1, p.pa - data.window + 1) + '\\u2013' + p.pa));\n",
          "      tip.appendChild(make('div', 'rf-t-d', data.unit + ' ' + Math.max(1, p.pa - data.window + 1) + '\\u2013' + p.pa));\n"
          "      if (ex && !root.classList.contains('rf-exp-off')) { tip.appendChild(make('div', 'rf-t-d', 'Expected from his ratings: ' + fmt(data, ex.value) + ' (usual range ' + expRange(data, ex) + ')')); }\n")
s = patch(s, "      frag.appendChild(box);\n",
          "      frag.appendChild(box);\n      if (expectedOf(data) && !expCfg().off) { frag.appendChild(expLegend(data, expectedOf(data))); }\n")
s = patch(s, "      p.appendChild(v);\n    }\n    return p;\n  }\n\n  /* how many points",
          "      p.appendChild(v);\n    }\n    var xe = expectedOf(data);\n"
          "    if (xe && expCfg().sentence) { p.appendChild(dim('\\u00b7')); p.appendChild(make('span', 'rf-exp-say', expStatus(data, xe))); }\n"
          "    return p;\n  }\n\n  /* how many points")
Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
Path(sys.argv[1]).write_text("/* MOCKUP ONLY: production recent_form.js with the expected-from-ratings drawing patched in (make_mock_js.py). Not shipped. */\n" + s)
print("ok", len(s))
