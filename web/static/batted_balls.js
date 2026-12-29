/* Batted-ball card on the player page (#145). Fills #batted-balls from /api/player/<pid>/batted-balls: a headline (what kind of contact,
 * how good it is, and a verdict on luck), the contact ribbon (ground balls, line drives, fly balls and popups against the league's) and
 * the luck gauge (what his contact produced against what it should have, against the league's players). The exact figures are only in a
 * collapsed "Show the numbers" disclosure; the figures answer the pointer only (a tooltip on hover, nothing on touch or keys) and each
 * is a role="img" with a text summary. The card stays hidden until the first reply has something to show, and a season change patches
 * this card only, so the rest of the page, the scroll position and the open panels stay as they are.
 * Everything is built with textContent and setAttribute; no server value is interpolated into markup or into this file, and the
 * endpoint comes from the card's data-endpoint attribute.
 */
(function () {
  'use strict';

  var SVG_NS = 'http://www.w3.org/2000/svg';
  var KINDS = ['gb', 'ld', 'fb', 'pu'];
  var root = document.getElementById('batted-balls');
  if (!root) { return; }
  var endpoint = root.getAttribute('data-endpoint');
  var ui = {
    title: root.querySelector('#bbc-title'),
    season: root.querySelector('[data-bbc="season"]'),
    n: root.querySelector('[data-bbc="n"]'),
    body: root.querySelector('[data-bbc="body"]'),
    status: root.querySelector('[data-bbc="status"]')
  };
  var state = { data: null, seq: 0, open: false, tip: null };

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

  /* ---------------------------------------------------------------- the headline */
  function headline(d) {
    var h = make('p', 'bbc-head');
    h.appendChild(make('span', 'bbc-type', d.headline.type));
    if (d.headline.quality) {
      var q = make('span', 'bbc-q', d.headline.quality);
      q.style.setProperty('--tone', String(d.headline.tone));
      h.appendChild(q);
    }
    if (d.luck && d.luck.kind) { h.appendChild(make('span', 'bbc-chip ' + d.luck.kind, d.luck.word)); }
    return h;
  }

  /* ---------------------------------------------------------------- the contact ribbon */
  function ribbon(d) {
    var W = 300, svg = svgEl('svg', { viewBox: '0 0 300 64', preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true' });
    var x = 0, cum = 0, shares = d.mix.shares, lg = d.mix.league;
    KINDS.forEach(function (k, i) {
      var w = shares[k] / 100 * W;
      var r = svgEl('rect', { x: x.toFixed(1), y: 14, width: Math.max(w - 1, 0).toFixed(1), height: 26, 'class': 'bbc-seg k-' + k, 'data-tip': d.mix.tips[k] });
      if (d.mix.tint[k] === null || d.mix.tint[k] === undefined) { r.setAttribute('class', 'bbc-seg plain k-' + k); } else { r.style.setProperty('--t', String(d.mix.tint[k])); }
      svg.appendChild(r);
      if (w >= 24) {
        var t = svgEl('text', { x: (x + w / 2).toFixed(1), y: 31, 'text-anchor': 'middle', 'class': 'bbc-seglab' });
        t.textContent = d.mix.names[k];
        svg.appendChild(t);
      }
      x += w;
      cum += lg[k] / 100 * W;
      if (i < KINDS.length - 1) { svg.appendChild(svgEl('path', { d: 'M' + cum.toFixed(1) + ' 42l-4 7h8z', 'class': 'bbc-lgtri' })); }
    });
    if (d.mix.barrel) {
      var bw = Math.max(d.mix.barrel.value / 100 * W, 3);
      var bx = (shares.gb + shares.ld) / 100 * W - bw / 2;
      svg.appendChild(svgEl('rect', { x: bx.toFixed(1), y: 10, width: bw.toFixed(1), height: 34, rx: 1.5, 'class': 'bbc-barrel', 'data-tip': d.mix.barrel.tip }));
    }
    return svg;
  }

  /* ---------------------------------------------------------------- the luck gauge */
  function gauge(d) {
    var L = d.luck, span = L.span, svg = svgEl('svg', { viewBox: '0 0 300 74', preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true' });
    function xOf(v) { return 150 + Math.max(-1, Math.min(1, v / span)) * 142; }
    var top = Math.max.apply(null, L.hist.concat([1])), bw = 284 / L.hist.length;
    L.hist.forEach(function (n, i) {
      var h = 30 * n / top;
      svg.appendChild(svgEl('rect', { x: (8 + i * bw).toFixed(1), y: (46 - h).toFixed(1), width: (bw - 1).toFixed(1), height: h.toFixed(1), 'class': 'bbc-bar' }));
    });
    var z0 = xOf(-L.band), z1 = xOf(L.band);
    svg.appendChild(svgEl('rect', { x: 8, y: 46, width: 284, height: 6, rx: 3, 'class': 'bbc-track' }));
    svg.appendChild(svgEl('path', { d: 'M8 49H' + xOf(0).toFixed(1), 'class': 'bbc-zone-l' }));
    svg.appendChild(svgEl('path', { d: 'M' + xOf(0).toFixed(1) + ' 49H292', 'class': 'bbc-zone-r' }));
    svg.appendChild(svgEl('rect', { x: z0.toFixed(1), y: 46, width: (z1 - z0).toFixed(1), height: 6, 'class': 'bbc-even' }));
    var kind = L.kind || 'even', cx = xOf(L.score);
    svg.appendChild(svgEl('line', { x1: xOf(0).toFixed(1), y1: 49, x2: cx.toFixed(1), y2: 49, 'class': 'bbc-link ' + kind }));
    svg.appendChild(svgEl('circle', { cx: xOf(0).toFixed(1), cy: 49, r: 7, 'class': 'bbc-ring', 'data-tip': 'What his contact should have produced: ' + L.expected.toFixed(3) }));
    svg.appendChild(svgEl('circle', { cx: cx.toFixed(1), cy: 49, r: 6.5, 'class': 'bbc-dot ' + kind, 'data-tip': L.tip }));
    var a = svgEl('text', { x: 8, y: 70 }); a.textContent = 'unlucky'; svg.appendChild(a);
    var b = svgEl('text', { x: 292, y: 70, 'text-anchor': 'end' }); b.textContent = 'lucky'; svg.appendChild(b);
    return svg;
  }

  function figure(svg, label) {
    var f = make('figure', 'bbc-fig');
    f.setAttribute('role', 'img');
    f.setAttribute('aria-label', label);
    f.appendChild(svg);
    return f;
  }

  /* ---------------------------------------------------------------- the numbers, behind a disclosure */
  function numbers(d) {
    var det = make('details', 'bbc-nums');
    det.open = state.open;
    det.appendChild(make('summary', null, 'Show the numbers'));
    det.addEventListener('toggle', function () { state.open = det.open; });
    var dl = make('dl', 'bbc-dl');
    d.numbers.forEach(function (n) {
      var dt = make('dt', null, n.label);
      dt.setAttribute('title', n.tip);
      var dd = make('dd', null, n.value);
      if (n.league) { dd.appendChild(make('small', null, 'league ' + n.league)); }
      if (n.note) { dd.appendChild(make('small', null, n.note)); }
      dl.appendChild(dt);
      dl.appendChild(dd);
    });
    det.appendChild(dl);
    return det;
  }

  /* ---------------------------------------------------------------- the tooltip: pointer only */
  function hookTip() {
    var tip = make('div', 'bbc-tip');
    tip.hidden = true;
    tip.setAttribute('aria-hidden', 'true');
    root.appendChild(tip);
    state.tip = tip;
    function target(node) {
      while (node && node !== root) { if (node.getAttribute && node.getAttribute('data-tip')) { return node; } node = node.parentNode; }
      return null;
    }
    ui.body.addEventListener('pointermove', function (event) {
      if (event.pointerType === 'touch') { return; }          /* hover only: a touch neither shows nor pins anything */
      var t = target(event.target);
      if (!t) { tip.hidden = true; return; }
      tip.textContent = t.getAttribute('data-tip');
      tip.hidden = false;
      var r = root.getBoundingClientRect(), tw = tip.offsetWidth;
      var left = event.clientX - r.left + 12;
      tip.style.left = Math.max(0, left + tw > r.width ? r.width - tw - 4 : left) + 'px';
      tip.style.top = (event.clientY - r.top + 14) + 'px';
    });
    ui.body.addEventListener('pointerleave', function () { tip.hidden = true; });
  }

  /* ---------------------------------------------------------------- the card */
  function seasonMenu(d) {
    var sel = ui.season;
    var same = sel.options.length === d.seasons.length && d.seasons.every(function (y, i) { return sel.options[i].value === String(y); });
    if (!same) {
      clear(sel);
      d.seasons.forEach(function (y) { var o = make('option', null, String(y)); o.value = String(y); sel.appendChild(o); });
    }
    sel.value = String(d.season);
    sel.hidden = d.seasons.length < 2;
  }

  function render(d) {
    state.data = d;
    if (!d || !d.show) { root.hidden = true; return; }
    root.hidden = false;
    ui.title.textContent = d.title;
    ui.n.textContent = d.bip + ' batted balls' + (d.side === 'pitcher' ? ' allowed' : '');
    seasonMenu(d);
    clear(ui.body);
    if (d.state === 'sofar') {
      ui.body.appendChild(make('p', 'bbc-sofar', d.bip + ' batted balls so far. Figures show from ' + d.min + '.'));
      return;
    }
    ui.body.appendChild(headline(d));
    ui.body.appendChild(figure(ribbon(d), d.summary));
    if (d.luck) { ui.body.appendChild(figure(gauge(d), d.luck.tip + ' ' + d.luck.word + '.')); }
    ui.body.appendChild(make('p', 'bbc-legend', d.luck
      ? 'Triangles: the league. Gold: barrels. Red is better, blue is worse. Ring: what the contact deserved. Dot: what it produced. Grey bars: the league\u2019s players.'
      : 'Triangles: the league.' + (d.mix.barrel ? ' Gold: barrels.' : '')));
    ui.body.appendChild(numbers(d));
  }

  function setStatus(text, season) {
    clear(ui.status);
    ui.status.hidden = !text;
    if (!text) { return; }
    ui.status.appendChild(document.createTextNode(text));
    var b = make('button', 'bbc-retry', 'Try again');
    b.type = 'button';
    b.addEventListener('click', function () { load(season); });
    ui.status.appendChild(b);
    b.focus();
  }

  function load(season) {
    var mine = ++state.seq;
    root.setAttribute('aria-busy', 'true');
    setStatus('');
    fetch(endpoint + (season ? '?season=' + encodeURIComponent(season) : ''), { headers: { Accept: 'application/json' } })
      .then(function (r) { if (!r.ok) { throw new Error('HTTP ' + r.status); } return r.json(); })
      .then(function (d) { if (mine === state.seq) { render(d); } })
      .catch(function () {
        if (mine !== state.seq) { return; }
        if (!state.data || !state.data.show) { root.hidden = true; return; }       /* a first load that fails shows nothing, quietly */
        ui.season.value = String(state.data.season);
        setStatus('Could not load ' + season + '. The card still shows ' + state.data.season + '.', season);
      })
      .then(function () { if (mine === state.seq) { root.removeAttribute('aria-busy'); } });
  }

  ui.season.addEventListener('change', function () { load(ui.season.value); });
  hookTip();
  load(null);
})();
