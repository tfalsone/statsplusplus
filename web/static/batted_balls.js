/* Batted-ball card on the player page (#145). Fills #batted-balls from /api/player/<pid>/batted-balls: a headline (what kind of contact,
 * how good it is, and a verdict on how his results compare with it), the contact ribbon (ground balls, line drives, fly balls and popups against the league's) and
 * the results gauge (what his contact produced against what it should have, against the league's hitters; none for a pitcher). The exact figures are only in a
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
    status: root.querySelector('[data-bbc="status"]'),
    live: root.querySelector('[data-bbc="live"]')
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

  /* WCAG relative luminance of a CSS colour as the browser computes it (a 1-pixel canvas reads any colour syntax, color-mix too) */
  var probe = document.createElement('canvas').getContext('2d');
  function luminance(css) {
    probe.clearRect(0, 0, 1, 1);
    probe.fillStyle = '#000';
    probe.fillStyle = css;
    probe.fillRect(0, 0, 1, 1);
    var d = probe.getImageData(0, 0, 1, 1).data;
    function ch(v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }
    return 0.2126 * ch(d[0]) + 0.7152 * ch(d[1]) + 0.0722 * ch(d[2]);
  }

  /* each ribbon label takes white or black, whichever has the higher contrast on its segment's computed colour. The two cross at a
     luminance of about 0.18, where both are about 4.58:1, so the better of the two is never under 4.5:1 (a near-black such as #111
     is not enough: it leaves a band of reds near 4.3:1). The browser test sweeps the whole tint scale to hold this. */
  function pickLabels(scope) {
    var labs = scope.querySelectorAll('text.bbc-seglab');
    for (var i = 0; i < labs.length; i += 1) {
      var seg = scope.querySelector('rect.bbc-seg.k-' + labs[i].getAttribute('data-k'));
      var L = luminance(getComputedStyle(seg).fill);
      var onWhite = 1.05 / (L + 0.05), onDark = (L + 0.05) / 0.05;                     /* black has a luminance of 0 */
      labs[i].setAttribute('class', onDark > onWhite ? 'bbc-seglab dark' : 'bbc-seglab');
    }
  }

  /* ---------------------------------------------------------------- the headline */
  function headline(d) {
    var h = make('p', 'bbc-head');
    h.appendChild(make('span', 'bbc-type', d.headline.type));
    if (d.headline.quality) {
      var q = make('span', 'bbc-q', d.headline.quality);
      q.style.setProperty('--t', String(d.headline.tone / 100));
      h.appendChild(q);
    }
    if (d.results && d.results.kind) { h.appendChild(make('span', 'bbc-chip ' + d.results.kind, d.results.word)); }
    return h;
  }

  /* ---------------------------------------------------------------- the contact ribbon */
  function ribbon(d) {
    var W = 300, svg = svgEl('svg', { viewBox: '0 0 300 ' + (d.mix.barrel ? 70 : 52), preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true' });
    var x = 0, cum = 0, shares = d.mix.shares, lg = d.mix.league;
    KINDS.forEach(function (k, i) {
      var w = shares[k] / 100 * W;
      var r = svgEl('rect', { x: x.toFixed(1), y: 14, width: Math.max(w - 1, 0).toFixed(1), height: 26, 'class': 'bbc-seg k-' + k, 'data-tip': d.mix.tips[k] });
      if (d.mix.tint[k] === null || d.mix.tint[k] === undefined) { r.setAttribute('class', 'bbc-seg plain k-' + k); } else { r.style.setProperty('--t', String(d.mix.tint[k])); }
      svg.appendChild(r);
      if (w >= 24) {
        var t = svgEl('text', { x: (x + w / 2).toFixed(1), y: 31, 'text-anchor': 'middle', 'class': 'bbc-seglab', 'data-k': k });
        t.textContent = d.mix.names[k];
        svg.appendChild(t);
      }
      x += w;
      cum += lg[k] / 100 * W;
      if (i < KINDS.length - 1) { svg.appendChild(svgEl('path', { d: 'M' + cum.toFixed(1) + ' 42l-4 7h8z', 'class': 'bbc-lgtri' })); }
    });
    if (d.mix.barrel) {   /* its own row under the ribbon, on the ribbon's scale from its left edge, so it never covers a label */
      var v = d.mix.barrel.value, bw = v / 100 * W, lx = d.mix.barrel.league / 100 * W;
      if (v >= 1) {                     /* under 1% a bar would be a sliver: say it instead */
        svg.appendChild(svgEl('rect', { x: 0, y: 56, width: bw.toFixed(1), height: 6, rx: 1.5, 'class': 'bbc-barrel', 'data-tip': d.mix.barrel.tip }));
      }
      svg.appendChild(svgEl('line', { x1: lx.toFixed(1), y1: 53, x2: lx.toFixed(1), y2: 65, 'class': 'bbc-brltick', 'data-tip': d.mix.barrel.tip }));
      var lab = svgEl('text', { x: (Math.max(v >= 1 ? bw : 0, lx) + 6).toFixed(1), y: 63 });
      lab.textContent = v <= 0 ? 'no barrels' : (v < 1 ? 'barrels under 1%' : 'barrels');
      svg.appendChild(lab);
    }
    return svg;
  }

  /* ---------------------------------------------------------------- the results-against-contact gauge */
  function gauge(d) {
    var L = d.results, span = L.span, pit = d.side === 'pitcher', svg = svgEl('svg', { viewBox: '0 0 300 86', preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true', 'class': 'bbc-gauge' });
    function xOf(v) { return 150 + Math.max(-1, Math.min(1, v / span)) * 142; }
    var top = Math.max.apply(null, L.hist.concat([1])), bw = 284 / L.hist.length;
    var Y = 61;                         /* the track's centre: the "produced" label above the bars, "deserved" under the ring */
    L.hist.forEach(function (n, i) {
      var h = 30 * n / top;
      svg.appendChild(svgEl('rect', { x: (8 + i * bw).toFixed(1), y: (Y - 3 - h).toFixed(1), width: (bw - 1).toFixed(1), height: h.toFixed(1), 'class': 'bbc-bar' }));
    });
    var z0 = xOf(-L.band), z1 = xOf(L.band);
    svg.appendChild(svgEl('rect', { x: 8, y: Y - 3, width: 284, height: 6, rx: 3, 'class': 'bbc-track' }));
    svg.appendChild(svgEl('rect', { x: z0.toFixed(1), y: Y - 3, width: (z1 - z0).toFixed(1), height: 6, 'class': 'bbc-even' }));
    var kind = L.kind || 'even', cx = xOf(L.score), c0 = xOf(0);
    var whose = pit ? 'the contact he allows' : 'his contact';
    svg.appendChild(svgEl('line', { x1: c0.toFixed(1), y1: Y, x2: cx.toFixed(1), y2: Y, 'class': 'bbc-link ' + kind }));
    svg.appendChild(svgEl('circle', { cx: c0.toFixed(1), cy: Y, r: 7, 'class': 'bbc-ring',
      'data-tip': 'Contact quality: what ' + whose + ' should have ' + (pit ? 'allowed' : 'produced') + ', ' + L.expected.toFixed(3) + '.' }));
    svg.appendChild(svgEl('circle', { cx: cx.toFixed(1), cy: Y, r: 6.5, 'class': 'bbc-dot ' + kind, 'data-tip': L.tip }));
    var px = Math.max(26, Math.min(274, cx));
    svg.appendChild(svgEl('line', { x1: cx.toFixed(1), y1: 15, x2: cx.toFixed(1), y2: Y - 8, 'class': 'bbc-lead' }));
    var pl = svgEl('text', { x: px.toFixed(1), y: 11, 'text-anchor': 'middle' }); pl.textContent = 'results'; svg.appendChild(pl);
    var dl = svgEl('text', { x: c0.toFixed(1), y: Y + 19, 'text-anchor': 'middle' }); dl.textContent = 'contact quality'; svg.appendChild(dl);
    var a = svgEl('text', { x: 8, y: Y + 19 }); a.textContent = 'behind'; svg.appendChild(a);
    var b = svgEl('text', { x: 292, y: Y + 19, 'text-anchor': 'end' }); b.textContent = 'ahead'; svg.appendChild(b);
    return svg;
  }

  /* ---------------------------------------------------------------- the contact fingerprint */
  /* Exit velocity (across, harder to the right) by launch angle (up, in the air at the top) on the contact model's own bins, inside the
   * window the route sends (balls outside it are counted in the disclosure, not drawn). The wash is the league's value per ball in each
   * cell on the card's grey-centred scale: grey at the league's own value per ball, red above it and blue below (a pitcher's flipped, as
   * the ribbon's), each side stretched to its end so both hues show. His balls are bubbles; the solid line holds the densest half of
   * them, the dashed one the densest half of the league's (one rule for both), and gold marks the barrel zone. No numeric axes. */
  var FW = 300, FH = 196, FX = 18, FY = 4, FPW = 276, FPH = 168;

  function outline(cells, g, cw, ch) {
    var has = {}, parts = [];
    cells.forEach(function (c) { has[c[0] + ',' + c[1]] = true; });
    cells.forEach(function (c) {
      var x = FX + (c[0] - g.e0) * cw, y = FY + (g.j1 - c[1]) * ch;
      if (!has[(c[0] - 1) + ',' + c[1]]) { parts.push('M' + x.toFixed(1) + ' ' + y.toFixed(1) + 'v' + ch.toFixed(1)); }
      if (!has[(c[0] + 1) + ',' + c[1]]) { parts.push('M' + (x + cw).toFixed(1) + ' ' + y.toFixed(1) + 'v' + ch.toFixed(1)); }
      if (!has[c[0] + ',' + (c[1] + 1)]) { parts.push('M' + x.toFixed(1) + ' ' + y.toFixed(1) + 'h' + cw.toFixed(1)); }
      if (!has[c[0] + ',' + (c[1] - 1)]) { parts.push('M' + x.toFixed(1) + ' ' + (y + ch).toFixed(1) + 'h' + cw.toFixed(1)); }
    });
    return parts.join('');
  }

  function cellTip(d, c, g) {
    var pit = d.side === 'pitcher', F = d.fingerprint;
    var ev = c[0] === g.e1 ? (5 * c[0]) + '+ mph' : (5 * c[0]) + ' to ' + (5 * c[0] + 5) + ' mph';      /* the model's top bin is open */
    var head = ev + ', ' + (6 * c[1]) + ' to ' + (6 * c[1] + 6) + ' degrees: ';
    var mine = pit ? c[2] + (c[2] === 1 ? ' ball allowed' : ' balls allowed') : c[2] + ' of his balls';
    mine += ' (' + (100 * c[2] / d.bip).toFixed(1) + '%)';
    if (!F.league) { return head + mine; }
    var lg = F.lg_total ? (100 * c[3] / F.lg_total).toFixed(1) + '% of the league\u2019s balls' : '';
    if (!c[3]) { return head + mine + '. League: too few league balls here.'; }        /* under FP_MIN_LEAGUE_CELL, so no value either */
    return head + mine + '. League: ' + lg + ', worth ' + (c[4] / 1000).toFixed(3) + ' wOBA per ball.';
  }

  function fingerprint(d) {
    var F = d.fingerprint, g = F.grid, pit = d.side === 'pitcher';
    var cw = FPW / (g.e1 - g.e0 + 1), ch = FPH / (g.j1 - g.j0 + 1);
    var svg = svgEl('svg', { viewBox: '0 0 ' + FW + ' ' + FH, preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true' });
    function yOf(a) { return FY + (g.j1 + 1 - a / 6) * ch; }
    svg.appendChild(svgEl('rect', { x: FX, y: yOf(32).toFixed(1), width: FPW, height: (yOf(8) - yOf(32)).toFixed(1), 'class': 'bbc-sweet' }));
    var top = 1;
    function washT(v) {                 /* 0.5 at the league's value per ball; each side stretched to its own end, eased so mid values show */
      var t = v >= F.v_mid ? 0.5 + 0.5 * Math.pow((v - F.v_mid) / Math.max(F.v_hi - F.v_mid, 1), 0.6)
                           : 0.5 - 0.5 * Math.pow((F.v_mid - v) / Math.max(F.v_mid - F.v_lo, 1), 0.6);
      return pit ? 1 - t : t;
    }
    F.cells.forEach(function (c) { if (c[2] > top) { top = c[2]; } });
    if (F.league) {
      F.cells.forEach(function (c) {
        if (!c[3]) { return; }
        var t = washT(c[4]);
        var r = svgEl('rect', { x: (FX + (c[0] - g.e0) * cw).toFixed(1), y: (FY + (g.j1 - c[1]) * ch).toFixed(1), width: cw.toFixed(1), height: ch.toFixed(1), 'class': 'bbc-wash' });
        r.style.setProperty('--t', t.toFixed(3));
        svg.appendChild(r);
      });
    }
    var xc = FX + (F.cut / 5 - g.e0) * cw;
    svg.appendChild(svgEl('line', { x1: xc.toFixed(1), y1: FY, x2: xc.toFixed(1), y2: FY + FPH, 'class': 'bbc-cut' }));
    F.cells.forEach(function (c) {
      if (!c[2]) { return; }
      svg.appendChild(svgEl('circle', { cx: (FX + (c[0] - g.e0 + 0.5) * cw).toFixed(1), cy: (FY + (g.j1 - c[1] + 0.5) * ch).toFixed(1),
        r: (1.5 + 7.5 * Math.sqrt(c[2] / top)).toFixed(1), 'class': 'bbc-bub' }));
    });
    if (F.lg_core.length) { svg.appendChild(svgEl('path', { d: outline(F.lg_core, g, cw, ch), 'class': 'bbc-lgcore' })); }
    if (F.barrel.length) { svg.appendChild(svgEl('path', { d: outline(F.barrel, g, cw, ch), 'class': 'bbc-brl' })); }
    svg.appendChild(svgEl('path', { d: outline(F.his_core, g, cw, ch), 'class': 'bbc-core' }));
    F.cells.forEach(function (c) {
      svg.appendChild(svgEl('rect', { x: (FX + (c[0] - g.e0) * cw).toFixed(1), y: (FY + (g.j1 - c[1]) * ch).toFixed(1), width: cw.toFixed(1), height: ch.toFixed(1),
        'class': 'bbc-cell', 'data-tip': cellTip(d, c, g) }));
    });
    var w1 = svgEl('text', { x: FX - 6, y: FY, 'text-anchor': 'end', transform: 'rotate(-90 ' + (FX - 6) + ' ' + FY + ')' }); w1.textContent = 'in the air'; svg.appendChild(w1);
    var w2 = svgEl('text', { x: FX - 6, y: FY + FPH, transform: 'rotate(-90 ' + (FX - 6) + ' ' + (FY + FPH) + ')' }); w2.textContent = 'on the ground'; svg.appendChild(w2);
    var w3 = svgEl('text', { x: FX + FPW, y: FH - 6, 'text-anchor': 'end' }); w3.textContent = 'harder \u2192'; svg.appendChild(w3);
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
      /* over the gauge the tip goes under the whole gauge, so it covers none of its words ("results" above the track, "behind",
         "contact quality" and "ahead" under it); elsewhere it follows the pointer */
      var g = t.ownerSVGElement && t.ownerSVGElement.getAttribute('class') === 'bbc-gauge' ? t.ownerSVGElement.getBoundingClientRect() : null;
      tip.style.top = (g ? g.bottom - r.top + 6 : event.clientY - r.top + 14) + 'px';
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
    root.classList.remove('bbc-wait');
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
    var grid = make('div', 'bbc-figs'), col = make('div', 'bbc-col'), pit = d.side === 'pitcher';
    var hasFp = d.fingerprint && d.fingerprint.cells.length;
    if (hasFp) {
      var ff = figure(fingerprint(d), 'Where the balls land, by exit velocity and launch angle. ' + (d.fingerprint.his_core.length ? 'The solid line holds the densest half of ' + (pit ? 'the balls he allowed' : 'his balls') + '.' : ''));
      ff.className += ' bbc-fp';
      grid.appendChild(ff);
    }
    col.appendChild(figure(ribbon(d), d.summary));
    if (d.results) { col.appendChild(figure(gauge(d), d.results.tip + ' ' + d.results.word + '.')); }
    grid.appendChild(col);
    if (!hasFp) { grid.className += ' single'; }
    ui.body.appendChild(grid);
    ui.body.appendChild(make('p', 'bbc-legend', legend(d)));
    ui.body.appendChild(numbers(d));
    pickLabels(ui.body);                /* after the ribbon is in the page, so its segments have computed colours */
  }

  /* one short sentence per figure */
  function legend(d) {
    var pit = d.side === 'pitcher', tinted = KINDS.some(function (k) { return d.mix.tint[k] !== null && d.mix.tint[k] !== undefined; });
    var F = d.fingerprint, parts = [];
    if (F && F.cells.length) {
      var m = !F.league ? 'Map: the solid line holds his densest half'
        : (pit ? 'Map: red is the contact a pitcher wants, blue is the contact he does not want; solid line the densest half, dashed the league\u2019s'
               : 'Map: red is better contact, blue is worse; solid line his densest half, dashed the league\u2019s');
      parts.push(m + (F.barrel.length ? ', gold barrels.' : '.'));
    }
    var gold = d.mix.barrel ? ', gold barrels (tick: the league)' : '';
    parts.push((tinted
      ? 'Ribbon: ' + (pit ? 'red means softer hits allowed, blue harder' : 'red is better, blue worse') + ', triangles the league'
      : 'Ribbon: triangles mark the league\u2019s mix') + gold + '.');
    if (d.results) { parts.push('Gauge: grey bars are the league\u2019s ' + (pit ? 'pitchers' : 'hitters') + '.'); }
    return parts.join(' ');
  }

  function setStatus(text, season) {
    clear(ui.status);
    ui.status.hidden = !text;
    if (!text) { return; }
    ui.status.appendChild(document.createTextNode(text));
    var b = make('button', 'bbc-retry', 'Try again');
    b.type = 'button';
    b.addEventListener('click', function () { load(season, true); });
    ui.status.appendChild(b);
    b.focus();
  }

  function load(season, retried) {
    var mine = ++state.seq;
    if (!state.data) {                  /* the first load (a cold league model takes about a second): keep the card's space so the
                                           panels below do not jump when it arrives; an empty or failed reply gives it back */
      root.hidden = false;
      root.classList.add('bbc-wait');
    }
    root.setAttribute('aria-busy', 'true');
    setStatus('');
    fetch(endpoint + (season ? '?season=' + encodeURIComponent(season) : ''), { headers: { Accept: 'application/json' } })
      .then(function (r) { if (!r.ok) { throw new Error('HTTP ' + r.status); } return r.json(); })
      .then(function (d) {
        if (mine !== state.seq) { return; }
        render(d);
        if (season && ui.live) { ui.live.textContent = 'Showing ' + d.season + '.'; }      /* a change the user made, said once, politely */
        if (retried) { ui.season.focus(); }                                                  /* Try again is gone: back to the menu */
      })
      .catch(function () {
        if (mine !== state.seq) { return; }
        if (!state.data || !state.data.show) { root.classList.remove('bbc-wait'); root.hidden = true; return; }   /* a failed first load: nothing, quietly */
        ui.season.value = String(state.data.season);
        setStatus('Could not load ' + season + '. The card still shows ' + state.data.season + '.', season);
      })
      .then(function () { if (mine === state.seq) { root.removeAttribute('aria-busy'); } });
  }

  ui.season.addEventListener('change', function () { load(ui.season.value); });
  hookTip();
  load(null);
})();
