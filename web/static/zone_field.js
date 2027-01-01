/* The zone field on the Statcast tab (#145): where a hitter hits the ball, or where the balls against a pitcher go, as a fan seen from behind
 * home plate, one field per opposing hand side by side. It draws the `field` block of /api/player/<pid>/batted-balls, which batted_balls.js
 * announces with a `statcast:data` event after every reply (the reply carries the field for both hands whatever hand the tab's toggle shows;
 * the toggle only dims the other field).
 *
 * The fan: six lateral outfield blocks by four depth rings (ordered, equal in size, never feet), a thin cell on each foul line, an outer ring of
 * eight home-run wedges beyond the fence, four infield lanes and a thin ring on each side for balls through the infield. A cell is red
 * where more of his balls went than the league's at the same matchup, blue where fewer, unfilled near the league; the server has already faded
 * the share toward the league's when there are few balls, so `tone` (-1..1) is all this file needs. Colour here means more or fewer, not better
 * or worse, and the legend says so. Numbers are in the hover tooltip (pointer only), in a text summary and in a visually hidden table.
 * Everything is built with textContent and setAttribute; no server value is interpolated into markup.
 */
(function () {
  'use strict';

  var SVG_NS = 'http://www.w3.org/2000/svg';
  var root = document.getElementById('zone-field');
  if (!root) { return; }
  var body = root.querySelector('[data-zf="body"]');
  var title = root.querySelector('[data-zf="title"]');
  var state = { tip: null };

  /* geometry, in the 320 x 254 drawing: home plate at the bottom centre, angles in degrees with 135 the left foul line and 45 the right */
  var HX = 160, HY = 226;
  var R_LANE = [46, 76], R_SIDE = [78, 92], R_OF0 = 96, R_RING = 22, R_FENCE = 184, R_HR = [188, 206];
  var BLOCK_ANGLES = [[131, 114], [114, 99.4], [99.4, 90], [90, 80.6], [80.6, 66], [66, 49]];
  var LANES = [['3B', 135, 112.5], ['SS', 112.5, 90], ['2B', 90, 67.5], ['1B', 67.5, 45]];
  var SIDES = { L: [135, 90], R: [90, 45] };
  var LINES = { L: [135, 131], R: [49, 45] };
  var THIRDS = [[135, 99.4], [99.4, 80.6], [80.6, 45]];
  var BLOCK_NAMES = ['left-line block', 'left-centre block', 'centre-left block', 'centre-right block', 'right-centre block', 'right-line block'];
  var LANE_WORDS = ['left lane', 'left-centre lane', 'right-centre lane', 'right lane'];          /* positions on the drawing, not fielders */

  function make(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) { e.className = cls; }
    if (text !== undefined && text !== null) { e.textContent = text; }
    return e;
  }
  function svgEl(tag, attrs) {
    var e = document.createElementNS(SVG_NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, String(attrs[k])); });
    return e;
  }
  function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }
  function P(r, a) { return [HX + r * Math.cos(a * Math.PI / 180), HY - r * Math.sin(a * Math.PI / 180)]; }
  function f1(v) { return v.toFixed(1); }
  /* an annular sector between radii r0 and r1 from angle a0 down to a1 (a0 > a1: left to right) */
  function ann(r0, r1, a0, a1) {
    var p0 = P(r1, a0), p1 = P(r1, a1), p2 = P(r0, a1), p3 = P(r0, a0);
    return 'M' + f1(p0[0]) + ',' + f1(p0[1]) + ' A' + r1 + ',' + r1 + ' 0 0 1 ' + f1(p1[0]) + ',' + f1(p1[1]) +
      ' L' + f1(p2[0]) + ',' + f1(p2[1]) + ' A' + r0 + ',' + r0 + ' 0 0 0 ' + f1(p3[0]) + ',' + f1(p3[1]) + ' Z';
  }
  function pct(x) { return Math.round(x * 100) + '%'; }
  function points(d) {
    var p = Math.round(d * 100);
    return p === 0 ? 'level with the league' : (p > 0 ? '+' : '\u2212') + Math.abs(p) + ' points';
  }

  /* ---------------------------------------------------------------- what each cell says */
  var WHAT = { of: 'outfield balls', line: 'outfield balls', wedge: 'home runs', lane: 'infield balls', side: 'infield balls' };
  function describe(key) {
    var p = key.split(':');
    if (p[0] === 'of') { return BLOCK_NAMES[+p[1]].charAt(0).toUpperCase() + BLOCK_NAMES[+p[1]].slice(1) + ', ring ' + p[2] + ' of 4 (each ring is deeper than the one inside it)'; }
    if (p[0] === 'line') { return 'Down the ' + (p[1] === 'L' ? 'left' : 'right') + '-field line'; }
    if (p[0] === 'wedge') { return 'Home-run wedge ' + (+p[1] + 1) + ' of 8 from the left-field line, beyond the fence'; }
    if (p[0] === 'lane') {
      var i = LANES.map(function (l) { return l[0]; }).indexOf(p[1]);
      return 'Infield, ' + LANE_WORDS[i] + ' (' + (i + 1) + ' of 4 from the left)';
    }
    return 'Through the infield, ' + (p[1] === 'L' ? 'left' : 'right') + ' half';
  }
  function tip(key, c, who) {
    return describe(key) + ': ' + c.n + ' of ' + c.den + ' ' + WHAT[key.split(':')[0]] + ' (' + pct(c.share) + '). League ' + who + ': ' +
      pct(c.league) + ' (' + points(c.share - c.league) + ').';
  }

  /* ---------------------------------------------------------------- one field */
  function cell(g, d, key, c, who) {
    var path = svgEl('path', { d: d, 'class': 'zf-cell' });
    if (c.tone !== 0) {
      path.setAttribute('class', 'zf-cell ' + (c.tone > 0 ? 'zf-more' : 'zf-fewer'));
      path.style.setProperty('--a', (0.42 + 0.52 * Math.min(1, Math.abs(c.tone))).toFixed(2));
    }
    path.setAttribute('data-tip', tip(key, c, who));
    g.appendChild(path);
  }

  function fieldSvg(f, who, label) {
    var svg = svgEl('svg', { viewBox: '0 0 320 254', 'class': 'zf-svg', role: 'img', 'aria-label': label });
    var xl = P(R_FENCE, 135), xr = P(R_FENCE, 45);
    svg.appendChild(svgEl('path', { 'class': 'zf-grass', d: 'M' + HX + ',' + HY + ' L' + f1(xl[0]) + ',' + f1(xl[1]) + ' A' + R_FENCE + ',' + R_FENCE + ' 0 0 1 ' + f1(xr[0]) + ',' + f1(xr[1]) + ' Z' }));
    svg.appendChild(svgEl('path', { 'class': 'zf-dirt', d: ann(0.1, R_SIDE[1] + 3, 135, 45) }));
    svg.appendChild(svgEl('path', { 'class': 'zf-dirt zf-in', d: ann(0.1, R_SIDE[1] - 1, 135, 45) }));
    var cells = f.cells, g;
    g = svgEl('g', { 'class': 'zf-hr' });
    for (var w = 0; w < 8; w++) {
      var a0 = 135 - 11.25 * w;
      cell(g, ann(R_HR[0], R_HR[1], a0, a0 - 11.25), 'wedge:' + w, cells['wedge:' + w], who);
    }
    svg.appendChild(g);
    g = svgEl('g', { 'class': 'zf-of' });
    BLOCK_ANGLES.forEach(function (a, b) {
      for (var s = 1; s <= 4; s++) {
        var r0 = R_OF0 + R_RING * (s - 1), key = 'of:' + b + ':' + s;
        cell(g, ann(r0, r0 + R_RING, a[0], a[1]), key, cells[key], who);
      }
    });
    ['L', 'R'].forEach(function (k) { cell(g, ann(R_OF0, R_FENCE, LINES[k][0], LINES[k][1]), 'line:' + k, cells['line:' + k], who); });
    svg.appendChild(g);
    g = svgEl('g', { 'class': 'zf-if' });
    LANES.forEach(function (l) { cell(g, ann(R_LANE[0], R_LANE[1], l[1], l[2]), 'lane:' + l[0], cells['lane:' + l[0]], who); });
    ['L', 'R'].forEach(function (k) { cell(g, ann(R_SIDE[0], R_SIDE[1], SIDES[k][0], SIDES[k][1]), 'side:' + k, cells['side:' + k], who); });
    svg.appendChild(g);
    /* the diamond, the fence and the foul lines, and home plate: the flat edge faces the pitcher, the point the catcher */
    var b1 = P(52, 45), b2 = P(73.5, 90), b3 = P(52, 135);
    svg.appendChild(svgEl('path', { 'class': 'zf-bp', d: 'M' + HX + ',' + HY + ' L' + f1(b1[0]) + ',' + f1(b1[1]) + ' L' + f1(b2[0]) + ',' + f1(b2[1]) + ' L' + f1(b3[0]) + ',' + f1(b3[1]) + ' Z' }));
    svg.appendChild(svgEl('path', { 'class': 'zf-fence', d: 'M' + f1(xl[0]) + ',' + f1(xl[1]) + ' A' + R_FENCE + ',' + R_FENCE + ' 0 0 1 ' + f1(xr[0]) + ',' + f1(xr[1]) +
      ' M' + HX + ',' + HY + ' L' + f1(xl[0]) + ',' + f1(xl[1]) + ' M' + HX + ',' + HY + ' L' + f1(xr[0]) + ',' + f1(xr[1]) }));
    svg.appendChild(svgEl('path', { 'class': 'zf-hp', d: 'M' + (HX - 5) + ',' + (HY - 6) + ' L' + (HX + 5) + ',' + (HY - 6) + ' L' + (HX + 5) + ',' + (HY - 1) + ' L' + HX + ',' + (HY + 4) + ' L' + (HX - 5) + ',' + (HY - 1) + ' Z' }));
    THIRDS.forEach(function (t, i) {
      var r = R_HR[1] + 5, pa = P(r, t[0] - 1.2), pb = P(r, t[1] + 1.2), pt = P(r + 8, (t[0] + t[1]) / 2);
      svg.appendChild(svgEl('path', { 'class': 'zf-brk', d: 'M' + f1(pa[0]) + ',' + f1(pa[1]) + ' A' + r + ',' + r + ' 0 0 1 ' + f1(pb[0]) + ',' + f1(pb[1]) }));
      var t1 = svgEl('text', { 'class': 'zf-third', x: f1(pt[0]), y: f1(pt[1] + 3) });
      t1.textContent = f.thirds[i];
      svg.appendChild(t1);
    });
    return svg;
  }

  /* the text alternative: his most common cells of each group, and a table of every cell for a screen reader */
  function summary(f, who) {
    var groups = { of: [], inf: [], hr: [] };
    Object.keys(f.cells).forEach(function (k) {
      var c = f.cells[k];
      if (c.n > 0) { groups[{ of: 'of', line: 'of', wedge: 'hr', lane: 'inf', side: 'inf' }[k.split(':')[0]]].push([k, c]); }
    });
    var parts = [];
    [['of', 'outfield'], ['inf', 'infield'], ['hr', 'home runs']].forEach(function (g) {
      var top = groups[g[0]].sort(function (a, b) { return b[1].n - a[1].n; }).slice(0, 2);
      if (top.length) { parts.push('most ' + g[1] + ': ' + top.map(function (t) { return describe(t[0]).split(' (')[0] + ' ' + pct(t[1].share); }).join(', ')); }
    });
    return f.title + ': ' + f.n + ' batted balls' + (parts.length ? '; ' + parts.join('; ') : '') + '. Red is more than the league ' + who + ', blue is fewer.';
  }

  function table(f, who) {
    var wrap = make('div', 'zf-sr'), t = make('table');
    wrap.appendChild(t);
    var cap = make('caption', null, f.title + ': every zone, his share and the league\u2019s at the same matchup');
    t.appendChild(cap);
    var head = make('tr');
    ['Zone', 'Balls', 'Out of', 'Share', 'League share'].forEach(function (h) { var th = make('th', null, h); th.setAttribute('scope', 'col'); head.appendChild(th); });
    t.appendChild(head);
    Object.keys(f.cells).forEach(function (k) {
      var c = f.cells[k], tr = make('tr');
      var th = make('th', null, describe(k).split(' (')[0]);
      th.setAttribute('scope', 'row');
      tr.appendChild(th);
      [c.n, c.den, pct(c.share), pct(c.league)].forEach(function (v) { tr.appendChild(make('td', null, String(v))); });
      t.appendChild(tr);
    });
    return wrap;
  }

  function whoLabel(kind, f, own) {
    if (kind === 'pitcher') { return (own ? own + ' ' : '') + 'pitchers against ' + (f.hand === 'L' ? 'left' : 'right') + '-handed batters'; }
    return (f.side === 'L' ? 'left' : f.side === 'R' ? 'right' : '') + (f.side ? '-handed ' : '') + 'batters against ' + (f.hand === 'L' ? 'left' : 'right') + '-handers';
  }

  /* ---------------------------------------------------------------- the card */
  function legend() {
    var l = make('div', 'zf-legend');
    var key = make('span', 'zf-key');
    [['zf-sw-fewer', 'fewer than the league'], ['zf-sw-more', 'more than the league']].forEach(function (k) {
      var item = make('span', 'zf-keyi');
      item.appendChild(make('span', 'zf-swatch ' + k[0]));
      item.appendChild(document.createTextNode(' ' + k[1]));
      key.appendChild(item);
    });
    l.appendChild(key);
    l.appendChild(make('p', 'zf-note', 'Red and blue mean more or fewer of his balls here than the league at the same matchup, not better or worse. Each ring is deeper than the one inside it: an order, not feet. The outer band beyond the fence is home runs.'));
    return l;
  }

  function render(d) {
    var f = d && d.show ? d.field : null;
    if (!f) { root.hidden = true; clear(body); return; }
    root.hidden = false;
    title.textContent = f.kind === 'pitcher' ? 'Where the balls against him go' : 'Where he hits it';
    clear(body);
    var pair = make('div', 'zf-pair');
    f.fields.forEach(function (fl) {
      var col = make('div', 'zf-col');
      col.setAttribute('data-hand', fl.hand);
      var who = whoLabel(f.kind, fl, null);
      var fig = make('figure', 'zf-fig');
      fig.appendChild(fieldSvg(fl, who, summary(fl, who)));
      col.appendChild(fig);
      var lab = make('div', 'zf-lab');
      lab.appendChild(make('b', null, fl.title));
      lab.appendChild(make('span', 'zf-n', fl.n ? fl.n + ' batted balls' : 'No batted balls in this matchup yet'));       /* an empty field still draws, neutral */
      col.appendChild(lab);
      col.appendChild(table(fl, who));
      pair.appendChild(col);
    });
    body.appendChild(pair);
    body.appendChild(legend());
    dim(d.hand);
  }

  /* the tab's toggle dims the field it is not showing ('all' shows both) */
  function dim(hand) {
    Array.prototype.forEach.call(body.querySelectorAll('.zf-col'), function (c) {
      var off = hand === 'L' || hand === 'R' ? c.getAttribute('data-hand') !== hand : false;
      c.classList.toggle('zf-dim', off);
      var sr = c.querySelector('.zf-sr');                 /* a dimmed field's table is not read out: the toggle chose the other matchup */
      if (sr) { if (off) { sr.setAttribute('aria-hidden', 'true'); } else { sr.removeAttribute('aria-hidden'); } }
    });
  }

  /* ---------------------------------------------------------------- the tooltip: pointer only */
  function hookTip() {
    var t = make('div', 'zf-tip');
    t.hidden = true;
    t.setAttribute('aria-hidden', 'true');
    root.appendChild(t);
    state.tip = t;
    body.addEventListener('pointermove', function (event) {
      if (event.pointerType === 'touch') { return; }
      var n = event.target;
      while (n && n !== body && !(n.getAttribute && n.getAttribute('data-tip'))) { n = n.parentNode; }
      if (!n || n === body) { t.hidden = true; return; }
      t.textContent = n.getAttribute('data-tip');
      t.hidden = false;
      var r = root.getBoundingClientRect(), tw = t.offsetWidth;
      var left = event.clientX - r.left + 12;
      t.style.left = Math.max(0, left + tw > r.width ? r.width - tw - 4 : left) + 'px';
      t.style.top = (event.clientY - r.top + 14) + 'px';
    });
    body.addEventListener('pointerleave', function () { t.hidden = true; });
  }

  document.addEventListener('statcast:data', function (event) { render(event.detail && event.detail.data); });
  hookTip();
})();
