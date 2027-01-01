/* Batted-ball card on the Statcast tab (#145). Fills #batted-balls from /api/player/<pid>/batted-balls: a headline (what kind of contact,
 * how good it is, and a verdict on how his results compare with it), the Statcast map with its keys (statcast_map.js) and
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
  var root = document.getElementById('batted-balls');
  if (!root) { return; }
  var endpoint = root.getAttribute('data-endpoint');
  var ui = {
    title: root.querySelector('#bbc-title'),
    season: root.querySelector('[data-bbc="season"]'),
    hand: root.querySelector('[data-bbc="hand"]'),
    n: root.querySelector('[data-bbc="n"]'),
    body: root.querySelector('[data-bbc="body"]'),
    status: root.querySelector('[data-bbc="status"]'),
    live: root.querySelector('[data-bbc="live"]')
  };
  var state = { data: null, seq: 0, open: false, tip: null, hand: 'all' };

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
      q.style.setProperty('--t', String(d.headline.tone / 100));
      h.appendChild(q);
    }
    if (d.results && d.results.kind) { h.appendChild(make('span', 'bbc-chip ' + d.results.kind, d.results.word)); }
    return h;
  }

  /* ---------------------------------------------------------------- the results-against-contact gauge */
  function gauge(d) {
    var L = d.results, span = L.span, svg = svgEl('svg', { viewBox: '0 0 300 86', preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true', 'class': 'bbc-gauge' });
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
    svg.appendChild(svgEl('line', { x1: c0.toFixed(1), y1: Y, x2: cx.toFixed(1), y2: Y, 'class': 'bbc-link ' + kind }));
    svg.appendChild(svgEl('circle', { cx: c0.toFixed(1), cy: Y, r: 7, 'class': 'bbc-ring',
      'data-tip': 'Contact quality: what his contact should have produced, ' + L.expected.toFixed(3) + '.' }));
    svg.appendChild(svgEl('circle', { cx: cx.toFixed(1), cy: Y, r: 6.5, 'class': 'bbc-dot ' + kind, 'data-tip': L.tip }));
    var px = Math.max(26, Math.min(274, cx));
    svg.appendChild(svgEl('line', { x1: cx.toFixed(1), y1: 15, x2: cx.toFixed(1), y2: Y - 8, 'class': 'bbc-lead' }));
    var pl = svgEl('text', { x: px.toFixed(1), y: 11, 'text-anchor': 'middle' }); pl.textContent = 'results'; svg.appendChild(pl);
    var dl = svgEl('text', { x: c0.toFixed(1), y: Y + 19, 'text-anchor': 'middle' }); dl.textContent = 'contact quality'; svg.appendChild(dl);
    var a = svgEl('text', { x: 8, y: Y + 19 }); a.textContent = 'behind'; svg.appendChild(a);
    var b = svgEl('text', { x: 292, y: Y + 19, 'text-anchor': 'end' }); b.textContent = 'ahead'; svg.appendChild(b);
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
      var dt = make('dt', null, n.label + (n.all_only ? ' (all balls)' : ''));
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

  /* The opposing-hand toggle, right of the season menu: vs all, or only the balls against left-handers or right-handers (for a pitcher, left- or
     right-handed batters). It asks the route again with ?hand= and the zone field below dims the hand it is not showing. */
  var HAND_WORDS = { batter: { all: 'vs all', L: 'vs LHP', R: 'vs RHP' }, pitcher: { all: 'vs all', L: 'vs LHB', R: 'vs RHB' } };

  /* The buttons are built once per side (hitter or pitcher) and then only their pressed state changes, so the button a keyboard user
     pressed keeps the focus through every reply. */
  function handToggle(d) {
    var words = HAND_WORDS[d.side === 'pitcher' ? 'pitcher' : 'batter'];
    if (ui.hand.getAttribute('data-side') !== d.side) {
      clear(ui.hand);
      ['all', 'L', 'R'].forEach(function (h) {
        var b = make('button', 'bbc-hb', words[h]);
        b.type = 'button';
        b.setAttribute('data-hand', h);
        b.addEventListener('click', function () {
          if (state.hand === h) { return; }
          state.hand = h;
          pressed(h);
          load(ui.season.value || null, false, 'hand');
        });
        ui.hand.appendChild(b);
      });
      ui.hand.setAttribute('data-side', d.side);
    }
    pressed(state.hand);
    ui.hand.hidden = false;
  }

  function pressed(hand) {
    Array.prototype.forEach.call(ui.hand.querySelectorAll('.bbc-hb'), function (b) {
      b.setAttribute('aria-pressed', b.getAttribute('data-hand') === hand ? 'true' : 'false');
    });
  }

  function handWord(d, hand) { return HAND_WORDS[d.side === 'pitcher' ? 'pitcher' : 'batter'][hand || 'all']; }

  /* the zone field card (zone_field.js) draws from the same reply */
  function announce(d) { document.dispatchEvent(new CustomEvent('statcast:data', { detail: { data: d } })); }

  /* The card is the whole Statcast tab, so when it has nothing to show it says so in one plain line (and a failed first load offers Try again)
     instead of leaving an empty page. */
  function say(text) {
    root.classList.remove('bbc-wait');
    root.hidden = false;
    ui.title.textContent = 'Statcast';
    ui.n.textContent = '';
    ui.season.hidden = true;
    ui.hand.hidden = true;
    clear(ui.body);
    if (text) { ui.body.appendChild(make('p', 'bbc-sofar', text)); }
  }

  function render(d) {
    state.data = d;
    root.classList.remove('bbc-wait');
    if (!d || !d.show) { say('No Statcast data for this player yet.'); announce(d); return; }
    root.hidden = false;
    ui.title.textContent = d.title;
    /* the count is the one the map and the key show: a hand view says how many of the season's balls are against that hand */
    var allowed = d.side === 'pitcher' ? ' allowed' : '';
    ui.n.textContent = d.hand && d.hand !== 'all' && d.hand_bip !== undefined
      ? d.hand_bip + ' of ' + d.bip + ' batted balls' + allowed + ' ' + handWord(d, d.hand)
      : d.bip + ' batted balls' + allowed;
    seasonMenu(d);
    handToggle(d);
    announce(d);
    clear(ui.body);
    if (d.state === 'sofar') {
      ui.body.appendChild(make('p', 'bbc-sofar', d.bip + ' batted balls so far. Figures show from ' + d.min + '.'));
      return;
    }
    if (d.hand && d.hand !== 'all' && d.hand_bip === 0) {             /* a matchup with no balls: one line, no season headline or gauge beside it */
      ui.body.appendChild(make('p', 'bbc-sofar', 'No batted balls in this matchup yet.'));
      return;
    }
    if (d.headline) { ui.body.appendChild(headline(d)); }            /* a hand view of a season under the card's floor has no headline yet */
    if (d.hand && d.hand !== 'all') { ui.body.appendChild(make('p', 'bbc-handnote', handNote(d))); }
    var grid = make('div', 'bbc-figs'), col = make('div', 'bbc-col');
    var hasMap = !!(window.StatcastMap && window.StatcastMap.has(d));
    if (hasMap) {                       /* the six-class map (statcast_map.js); beside it, one column: the gauge, the class key, the result key, the legend, the numbers */
      var mp = window.StatcastMap.mount(d, make, svgEl);
      mp.className += ' bbc-fp';
      grid.appendChild(mp);
    }
    if (d.results) { col.appendChild(figure(gauge(d), d.results.tip + ' ' + d.results.word + '.')); }
    if (hasMap) { col.appendChild(grid.firstChild.ckey); col.appendChild(grid.firstChild.okey); }
    var words = legend(d);
    if (words) { col.appendChild(make('p', 'bbc-legend', words)); }      /* a season with no balls of his own to map and no gauge has no figure to explain */
    if (d.numbers.length) { col.appendChild(numbers(d)); }
    else { col.appendChild(make('p', 'bbc-sofar', 'No batted balls in this matchup yet.')); }
    grid.appendChild(col);
    if (!hasMap) { grid.className += ' single'; }
    ui.body.appendChild(grid);
  }

  /* what a hand view leaves on all his balls, said once (the headline and the figures that come from the season's totals have no hand split) */
  function handNote(d) {
    var who = d.side === 'pitcher' ? (d.hand === 'L' ? 'left-handed batters' : 'right-handed batters') : (d.hand === 'L' ? 'left-handers' : 'right-handers');
    var first = 'Map and figures: the balls against ' + who + ', set beside the league at the same matchup.';
    var kept = d.all_only_fields || [];                  /* what the reply says is still on all his balls */
    if (!kept.length) { return first; }
    var parts = [];
    if (kept.indexOf('headline') >= 0) { parts.push('the headline'); }
    if (kept.indexOf('results') >= 0) { parts.push('the results verdict'); }
    if (kept.some(function (k) { return k !== 'headline' && k !== 'results'; })) { parts.push('the figures marked "all balls"'); }
    var list = parts.length > 1 ? parts.slice(0, -1).join(', ') + ' and ' + parts[parts.length - 1] : parts[0];
    return first + ' ' + list.charAt(0).toUpperCase() + list.slice(1) + ' come' + (parts.length > 1 || parts[0].indexOf('figures') >= 0 ? '' : 's') + ' from the whole season.';
  }

  /* one short sentence per figure; the colour language is said once here */
  function legend(d) {
    var parts = [];
    if (window.StatcastMap && window.StatcastMap.has(d)) {
      parts.push('Map: the colours are kinds of contact, not good or bad; bars are the share of balls, ticks the league\u2019s' + (d.statcast.cells ? '; darker means more balls.' : '.'));
    }
    if (d.results) { parts.push('Gauge: grey bars are the league\u2019s hitters.'); }
    if (d.ev_unit === 'kmh') { parts.push('Exit velocity converted from km/h.'); }      /* the league's export is metric; every figure here is in mph */
    return parts.join(' ');
  }

  function setStatus(text, retry) {
    clear(ui.status);
    ui.status.hidden = !text;
    if (!text) { return; }
    ui.status.appendChild(document.createTextNode(text));
    var b = make('button', 'bbc-retry', 'Try again');
    b.type = 'button';
    b.addEventListener('click', retry);
    ui.status.appendChild(b);
    b.focus();
  }

  /* what: 'hand' when the toggle asked (the reply is announced as the matchup, a failure is worded as one); otherwise a season change */
  function load(season, retried, what) {
    var mine = ++state.seq;
    if (!state.data) {                  /* the first load (a cold league model takes about a second): keep the card's space so the
                                           panels below do not jump when it arrives; an empty or failed reply gives it back */
      root.hidden = false;
      root.classList.add('bbc-wait');
    }
    root.setAttribute('aria-busy', 'true');
    setStatus('');
    var qs = [];
    if (season) { qs.push('season=' + encodeURIComponent(season)); }
    if (state.hand !== 'all') { qs.push('hand=' + state.hand); }
    fetch(endpoint + (qs.length ? '?' + qs.join('&') : ''), { headers: { Accept: 'application/json' } })
      .then(function (r) { if (!r.ok) { throw new Error('HTTP ' + r.status); } return r.json(); })
      .then(function (d) {
        if (mine !== state.seq) { return; }
        render(d);
        if (ui.live && what === 'hand') {                                   /* the count already names a matchup; vs all says so once */
          ui.live.textContent = 'Showing ' + (d.hand && d.hand !== 'all' ? '' : 'vs all, ') + ui.n.textContent + '.';
        }
        else if (season && ui.live) { ui.live.textContent = 'Showing ' + d.season + '.'; }      /* a change the user made, said once, politely */
        if (retried) {                                                                          /* Try again is gone: back to the control that asked */
          var back = what === 'hand' ? ui.hand.querySelector('.bbc-hb[aria-pressed="true"]') : null;
          (back || (ui.season.hidden ? ui.body : ui.season)).focus();
        }
      })
      .catch(function () {
        if (mine !== state.seq) { return; }
        if (!state.data || !state.data.show) {                        /* a failed first load: say so, and retry */
          say('');
          setStatus('Could not load the Statcast data.', function () { load(null, true); });
          return;
        }
        var asked = state.hand;
        ui.season.value = String(state.data.season);
        state.hand = state.data.hand || 'all';                                  /* the toggle goes back to what the card still shows */
        handToggle(state.data);
        if (what === 'hand') {
          setStatus('Could not load this matchup. The card still shows ' + handWord(state.data, state.hand) + '.', function () {
            state.hand = asked;
            pressed(asked);
            load(ui.season.value || null, true, 'hand');
          });
        } else {
          setStatus('Could not load ' + season + '. The card still shows ' + state.data.season + '.', function () { load(season, true); });
        }
      })
      .then(function () { if (mine === state.seq) { root.removeAttribute('aria-busy'); } });
  }

  ui.season.addEventListener('change', function () { load(ui.season.value); });
  ui.body.setAttribute('tabindex', '-1');         /* focus lands here after a retry of the first load, when there is no season menu */
  hookTip();
  load(null);
})();
