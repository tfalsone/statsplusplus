/* Recent form panel on the player page (#145). Fills #recent-form from /api/player/<pid>/recent-form.
 *
 * The title is the control: "<N> PAs Rolling <stat>", where clicking the number or the stat name opens a small menu
 * (a strip of windows; cards that preview each stat). A choice marks the title at once, fetches the numbers for the
 * whole choice and patches this panel only, so the rest of the page, the scroll position and every open panel stay as
 * they are. The window and stat are remembered in localStorage. The panel stays hidden until the first reply has
 * something to show. The chart answers the pointer only: hovering gives a guide, a dot on the nearest point and a tooltip.
 * No server value is interpolated into this file; the endpoint comes from the panel's data-endpoint attribute.
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'statspp.recentForm';
  var DEFAULTS = { stat: 'woba' };                          /* no default window here: the server picks the one that suits this player */
  var MIN_DAYS = 30;                                         /* a window is offered from this many game days (the server decides; this is only the wording) */
  var MARKERS_BELOW = 40;                                    /* fewer game-day points than this are drawn with a dot each */
  var WINDOWS = [25, 50, 100, 200];
  var SVG_NS = 'http://www.w3.org/2000/svg';
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  var root = document.getElementById('recent-form');
  if (!root) { return; }
  var endpoint = root.getAttribute('data-endpoint');
  var ui = {
    title: root.querySelector('#rf-title'),
    info: root.querySelector('[data-rf="info"]'),
    body: root.querySelector('[data-rf="body"]'),
    note: root.querySelector('[data-rf="note"]')
  };
  var ctl = { win: null, unit: null, stat: null };           /* the title's parts, built on the first reply */
  /* sel: what the title shows (the choice, as soon as it is made). confirmed: the last choice a reply came back for.
     data: the last good reply (the menus read it, also while the body shows an error). menu: the open menu, if any. */
  var state = { sel: null, confirmed: null, failed: null, failedRemember: false, pending: {}, data: null, seq: 0, noteOpen: false, menu: null,
                bandHidden: false };

  /* What the reader chose before: a window and a stat, either of which may be absent (a stat picked on a first visit
     remembers no window, so the player's own default still applies). */
  function readRaw() {
    try {
      var saved = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || 'null');
      if (saved) {
        return {
          window: WINDOWS.indexOf(saved.window) !== -1 ? saved.window : null,
          stat: typeof saved.stat === 'string' ? saved.stat : null,
          band: saved.band === 'hide' || saved.band === 'show' ? saved.band : null     /* only a choice the reader made */
        };
      }
    } catch (e) { /* private mode or bad JSON: nothing remembered */ }
    return { window: null, stat: null, band: null };
  }

  state.bandHidden = readRaw().band === 'hide';              /* the band is on unless this reader hid it */

  function readSaved() {
    var raw = readRaw();
    return raw.window === null && raw.stat === null ? null : { window: raw.window, stat: raw.stat || DEFAULTS.stat };
  }

  /* Remember one choice: part is {window: n} or {stat: key}. The other field is left exactly as stored. */
  function save(part) {
    var raw = readRaw(), out;
    if (part.window !== undefined) { raw.window = part.window; }
    if (part.stat !== undefined) { raw.stat = part.stat; }
    if (part.band !== undefined) { raw.band = part.band; }
    out = { window: raw.window, stat: raw.stat };
    if (raw.band !== null) { out.band = raw.band; }                /* absent until the reader picks Hide or Show: the default is never stored */
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(out));
    } catch (e) { /* storage unavailable: the choice just is not remembered */ }
  }

  function make(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  function svgEl(name, attrs) {
    var node = document.createElementNS(SVG_NS, name);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    return node;
  }

  function fmtValue(format, value) {
    if (value === null || value === undefined) { return '\u2013'; }
    if (format === 'pct') { return value.toFixed(1) + '%'; }
    if (format === 'era') { return value.toFixed(2); }          /* runs per 9 innings (FIP): two decimals, like an earned run average */
    return value < 1 ? value.toFixed(3).replace(/^0\./, '.') : value.toFixed(3);
  }

  function fmt(data, value) { return fmtValue(data.format, value); }

  function ordinal(n) {
    var tens = n % 100;
    if (tens >= 11 && tens <= 13) { return n + 'th'; }
    return n + ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th');
  }

  function dateText(iso) {                                   /* "Sep 15th"; the date is read as written, in no time zone */
    var p = iso.split('-').map(Number);
    return MONTHS[p[1] - 1] + ' ' + ordinal(p[2]);
  }

  function dateShort(iso) {                                  /* "Aug 13" */
    var p = iso.split('-').map(Number);
    return MONTHS[p[1] - 1] + ' ' + p[2];
  }

  function statOf(data, key) {
    return data.stats.filter(function (x) { return x.key === key; })[0];
  }

  /* where he stands is judged by the server against the LEAGUE average of the stat (not his own season); the class only paints
     what it said: red (rf-hot, the percentile rankings' good end) for better than the league, blue (rf-cold) for worse */
  function standingClass(data) {
    var s = data.standing;
    return s === 'better' || s === 'well_better' ? 'rf-hot' : s === 'worse' || s === 'well_worse' ? 'rf-cold' : '';
  }

  function verdictWord(data) {
    return data.standing_text || '';
  }

  /* ---------- the title: "<N> PAs Rolling <stat>" ---------- */

  function makeControl(kind) {
    var b = make('button', 'rf-val' + (kind === 'window' ? ' rf-n' : ''));
    b.type = 'button';
    b.setAttribute('data-rf', kind === 'window' ? 'win-btn' : 'stat-btn');
    b.setAttribute('aria-haspopup', 'menu');
    b.setAttribute('aria-expanded', 'false');
    b.addEventListener('click', function () { toggleMenu(kind, b); });
    b.addEventListener('keydown', function (event) {
      if (event.key === 'ArrowDown' && !state.menu) { event.preventDefault(); toggleMenu(kind, b); }
    });
    return b;
  }

  function buildTitle(data) {
    ui.title.textContent = '';
    ctl.win = makeControl('window');
    ctl.unit = make('span', 'rf-fixed', (data.unit === 'PA' ? 'PAs' : 'BF') + ' Rolling');
    ctl.unit.title = (data.unit === 'PA' ? 'PAs' : 'BF') + ' = ' + data.unit_name;
    ctl.stat = makeControl('stat');
    ui.title.appendChild(ctl.win);
    ui.title.appendChild(ctl.unit);
    ui.title.appendChild(ctl.stat);
  }

  function markTitle(data, choice) {
    var key = choice.stat || data.stat;                          /* a choice with no stat yet shows the one on screen */
    var s = statOf(data, key);
    ctl.win.textContent = String(choice.window);
    ctl.win.setAttribute('aria-label', choice.window + ' ' + data.unit_name + '. Change the window');
    ctl.stat.textContent = s ? s.label : key;
    ctl.stat.setAttribute('aria-label', (s ? s.label : key) + '. Change the statistic');
    ctl.stat.title = s ? s.tip : '';
  }

  /* ---------- the menus: a strip of windows, cards for the stats ---------- */

  function closeMenu(refocus) {
    var m = state.menu;
    if (!m) { return; }
    state.menu = null;
    m.el.remove();
    m.opener.setAttribute('aria-expanded', 'false');
    if (refocus) { m.opener.focus(); }
  }

  function toggleMenu(kind, opener) {
    var open = state.menu;
    if (open && open.opener === opener) { closeMenu(true); return; }
    closeMenu(false);
    if (!state.data) { return; }
    var el = kind === 'window' ? windowMenu(state.data) : statMenu(state.data);
    state.menu = { el: el, opener: opener, kind: kind };
    opener.setAttribute('aria-expanded', 'true');
    if (kind === 'window') {                                    /* a few words wide: it takes its own row under the title and pushes the rest down */
      ui.title.parentNode.after(el);
    } else {                                                    /* the cards hang over the panel */
      root.appendChild(el);
      var pr = root.getBoundingClientRect(), br = opener.getBoundingClientRect();
      el.style.left = Math.max(8, Math.min(br.left - pr.left, pr.width - el.offsetWidth - 8)) + 'px';
      el.style.top = (br.bottom - pr.top + 4) + 'px';
    }
    var first = el.querySelector('[aria-checked="true"]') || el.querySelector('[role="menuitemradio"]');
    if (first) { first.focus(); }
  }

  function item(cls, attr, value, checked, onPick) {
    var b = make('button', cls);
    b.type = 'button';
    b.setAttribute('role', 'menuitemradio');
    b.setAttribute('aria-checked', String(checked));
    b.tabIndex = checked ? 0 : -1;
    b.setAttribute(attr, String(value));
    b.addEventListener('click', onPick);
    return b;
  }

  function windowMenu(data) {
    var el = make('div', 'rf-menu rf-menu-window');
    el.setAttribute('data-rf', 'menu');
    el.setAttribute('role', 'menu');
    el.setAttribute('aria-label', 'Window, in ' + data.unit_name);
    var strip = make('div', 'rf-strip');
    var off = [];
    data.windows.forEach(function (w) {
      var b = item('rf-seg', 'data-window', w.n, w.n === state.sel.window, function () { if (w.available) { pick({ window: w.n }); } });
      b.textContent = String(w.n);
      b.setAttribute('aria-label', w.n + ' ' + data.unit_name + (w.available ? '' : ', not available: ' + w.reason));
      if (!w.available) {                                       /* offered but not selectable: it would not give a trend */
        b.setAttribute('aria-disabled', 'true');
        b.title = w.reason;
        off.push(w);
      }
      strip.appendChild(b);
    });
    el.appendChild(strip);
    if (off.length) {                                           /* one short line, and the reason of the greyed window under the pointer or focus */
      var generic = data.window_hint || 'Greyed out: under ' + MIN_DAYS + ' game days.';
      var why = make('div', 'rf-sub', generic);
      why.id = 'rf-why';
      why.setAttribute('aria-hidden', 'true');                  /* each greyed window already says why in its own label */
      var show = function (event) {
        var n = Number(event.target.getAttribute && event.target.getAttribute('data-window'));
        var w = off.filter(function (x) { return x.n === n; })[0];
        why.textContent = w ? w.n + ': ' + w.reason : generic;
      };
      strip.addEventListener('mouseover', show);
      strip.addEventListener('focusin', show);
      strip.addEventListener('mouseleave', function () { why.textContent = generic; });
      el.appendChild(why);
    }
    return wire(el);
  }

  function spark(points) {
    var w = 84, h = 24, svg = svgEl('svg', { viewBox: '0 0 ' + w + ' ' + h, width: String(w), height: String(h), 'aria-hidden': 'true', 'class': 'rf-cardspark' });
    if (points.length < 2) { return svg; }
    var lo = Math.min.apply(null, points), hi = Math.max.apply(null, points), span = (hi - lo) || 1;
    var d = points.map(function (v, i) {
      return (i ? 'L' : 'M') + (2 + (w - 4) * i / (points.length - 1)).toFixed(1) + ' ' + (3 + (h - 6) * (1 - (v - lo) / span)).toFixed(1);
    }).join('');
    svg.appendChild(svgEl('path', { d: d, 'class': 'rf-line' }));
    svg.appendChild(svgEl('circle', { cx: w - 2, cy: 3 + (h - 6) * (1 - (points[points.length - 1] - lo) / span), r: 2.2, 'class': 'rf-dot' }));
    return svg;
  }

  function statMenu(data) {
    var el = make('div', 'rf-menu rf-menu-stat');
    el.setAttribute('data-rf', 'menu');
    el.setAttribute('role', 'menu');
    el.setAttribute('aria-label', 'Statistic');
    var groups = [];
    data.stats.forEach(function (s) { if (groups.indexOf(s.group) === -1) { groups.push(s.group); } });
    groups.forEach(function (name, gi) {
      var g = make('div', 'rf-group');
      g.setAttribute('role', 'group');
      var head = make('div', 'rf-grp', name);
      head.id = 'rf-g' + gi;
      g.setAttribute('aria-labelledby', head.id);
      g.appendChild(head);
      data.stats.filter(function (s) { return s.group === name; }).forEach(function (s) {
        var card = data.cards.filter(function (c) { return c.key === s.key; })[0];
        var b = item('rf-card', 'data-stat', s.key, s.key === state.sel.stat, function () { pick({ stat: s.key }); });
        var value = card ? fmtValue(card.format, card.value) : '\u2013';
        b.setAttribute('aria-label', s.label + ', ' + value + '. ' + s.desc);
        b.title = s.tip;
        b.appendChild(make('span', 'rf-c-name', s.label));
        b.appendChild(make('span', 'rf-c-desc', s.desc));
        var right = make('span', 'rf-c-right');
        right.appendChild(make('span', 'rf-c-val rf-num', value));
        right.appendChild(spark(card ? card.points : []));
        b.appendChild(right);
        g.appendChild(b);
      });
      el.appendChild(g);
    });
    return wire(el);
  }

  /* arrows move between the choices, Enter or Space picks (the button's own click), Esc closes and gives focus back */
  function wire(el) {
    el.addEventListener('keydown', function (event) {
      var items = Array.prototype.slice.call(el.querySelectorAll('[role="menuitemradio"]'));
      var i = items.indexOf(document.activeElement);
      function go(n) {
        event.preventDefault();
        items.forEach(function (x) { x.tabIndex = -1; });
        items[n].tabIndex = 0;
        items[n].focus();
      }
      var k = event.key;
      if (k === 'ArrowDown' || k === 'ArrowRight') { go((i + 1) % items.length); }
      else if (k === 'ArrowUp' || k === 'ArrowLeft') { go((i - 1 + items.length) % items.length); }
      else if (k === 'Home') { go(0); }
      else if (k === 'End') { go(items.length - 1); }
      else if (k === 'Escape') { event.preventDefault(); closeMenu(true); }
      else if (k === 'Tab') { closeMenu(true); }          /* focus goes back to the control, and the Tab carries on from there to the next one */
    });
    return el;
  }

  /* a reply that lands while a menu is open rebuilds its cards from the new data in place: the menu stays where it is
     and focus stays on the same choice (it never drops to the page) */
  function refreshMenu() {
    var m = state.menu;
    if (!m) { return; }
    var had = m.el.contains(document.activeElement), keep = null;
    if (had) { keep = document.activeElement.getAttribute('data-window') || document.activeElement.getAttribute('data-stat'); }
    var el = m.kind === 'window' ? windowMenu(state.data) : statMenu(state.data);
    el.style.left = m.el.style.left;
    el.style.top = m.el.style.top;
    m.el.replaceWith(el);
    m.el = el;
    if (!had) { return; }
    var items = Array.prototype.slice.call(el.querySelectorAll('[role="menuitemradio"]'));
    var same = items.filter(function (x) {
      return (x.getAttribute('data-window') || x.getAttribute('data-stat')) === keep;
    })[0];
    (same || items[0]).tabIndex = 0;
    (same || items[0]).focus();
  }

  document.addEventListener('pointerdown', function (event) {
    var m = state.menu;
    if (m && !m.el.contains(event.target) && !m.opener.contains(event.target)) { closeMenu(false); }
  });

  /* ---------- the chart: y axis, dashed gridlines, league line, colour by value, hover ---------- */

  function niceTicks(lo, hi) {
    var raw = (hi - lo) / 4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var step = [1, 2, 5, 10].map(function (m) { return m * mag; }).filter(function (x) { return x >= raw - 1e-12; })[0];
    var ticks = [];
    for (var v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) { ticks.push(+v.toFixed(6)); }
    return { ticks: ticks, step: step };
  }

  function tickText(data, v, step) {
    if (data.format === 'pct') { return step >= 1 ? v.toFixed(0) + '%' : v.toFixed(1) + '%'; }
    return fmt(data, v);
  }

  /* The line is coloured by the same rule, and from the same reference, as the verdict: each stretch against the LEAGUE
     average (data.league, the dashed line, which is the grey centre of the scale; never his own season), with the same
     "about the same" band (data.band, scaled by the window) and the same direction (data.higher_is_better, so a lower K%
     for a batter, and a lower wOBA against a pitcher, is the better end). Within the band it stays grey; past it, it moves
     toward red (.rf-hot's hue, the percentile rankings' good end) when better than the league and blue (.rf-cold's, their
     bad end) when worse: visible as soon as it passes the band, full colour at twice the band. So a player who is above
     the league all season never shows blue. With no verdict (a window under 50, no league average) the whole line is grey:
     no claim is made. Colour never carries a number: the tooltip and the summary line do. */
  var HOT = 'var(--rf-hot-line)';
  var COLD = 'var(--rf-cold-line)';

  /* nothing inside the band; the moment a stretch passes it the colour is already visible (40%), full at twice the band */
  function ramp(signed, band) {
    return signed <= band ? 0 : Math.min(1, 0.4 + 0.6 * (signed - band) / band);
  }

  function gradient(data, lo, hi, top, bottom) {
    var judged = data.standing !== null && data.league !== null && data.band, dir = data.higher_is_better ? 1 : -1;
    var g = svgEl('linearGradient', { id: 'rf-grad', gradientUnits: 'userSpaceOnUse', x1: 0, x2: 0, y1: top, y2: bottom });
    for (var k = 0; k <= 12; k += 1) {
      var v = hi - (hi - lo) * k / 12, signed = judged ? dir * (v - data.league) : 0;
      var better = judged ? ramp(signed, data.band) : 0, worse = judged ? ramp(-signed, data.band) : 0;
      var tone = better > 0 ? HOT : COLD, amount = better > 0 ? better : worse;
      var stop = svgEl('stop', { offset: String(k / 12), 'stop-color': 'currentColor' });
      stop.style.stopColor = 'color-mix(in srgb, ' + tone + ' ' + Math.round(amount * 100) + '%, var(--text-dim))';
      g.appendChild(stop);
    }
    return g;
  }

  function chartLabel(data) {
    var s = statOf(data, data.stat), pts = data.points, first = pts[0], last = pts[pts.length - 1];
    var text = s.label + ' over the last ' + data.window + ' ' + data.unit_name + ', from ' + fmt(data, first.v) + ' to ' + fmt(data, last.v) +
      '. Now ' + fmt(data, data.current) + ', season ' + fmt(data, data.season_value);
    if (data.league !== null) { text += ', league average ' + fmt(data, data.league); }
    text += '.' + (data.standing_text ? ' ' + data.standing_text + '.' : '');
    var ex = bandOn(data);
    if (ex && !state.bandHidden) { text += ' ' + bandText(data, ex); }
    return text;
  }

  /* ---------- the ratings band (#145): where players with his ratings usually land ---------- */

  /* The reply's band, or null when there is none to draw: not shown (a short window, a stat or a league whose ratings explain
     too little, no ratings) or without numbers. The server decides; nothing here re-derives it. */
  function bandOf(data) {
    var e = data.expected;
    if (!e || e.shown !== true || typeof e.value !== 'number' || typeof e.low !== 'number' || typeof e.high !== 'number') { return null; }
    return e;
  }

  /* A weak band (the ratings explain little of this stat: the server's `weak`) is drawn all the same, lighter, and says so in
     its label, its hover line, the figure's text and the note. */
  function isWeak(ex) { return ex.weak === true; }

  function bandText(data, ex) {
    return 'His ratings expect about ' + fmt(data, ex.value) + ', usually between ' + fmt(data, ex.low) + ' and ' + fmt(data, ex.high) +
      (isWeak(ex) ? '; ratings explain little of this stat.' : '.');
  }

  /* No band for a stat that could have one: one quiet line under the chart. Nothing for the reasons the panel already shows (a
     short window, too few plate appearances) or that pass (a fit still being built). The reason is said once to each reader:
     a mouse reader gets it as the visible sentence's hover title, on a span hidden from screen readers; a screen reader reads
     the sentence and the reason from one visually hidden span (a title would otherwise be read again as a description). */
  var QUIET_REASONS = { short_window: true, short_series: true, building: true };

  function noBandLine(data) {
    var e = data.expected;
    if (!e || e.shown === true || !e.reason || QUIET_REASONS[e.reason]) { return null; }
    /* a player with no stored ratings is his own case, not the league's */
    var text = e.reason === 'no_ratings' ? 'No ratings band for this player.' : 'No ratings band for this stat in this league.';
    var row = make('p', 'rf-noband'), seen = make('span', 'rf-noband-t', text);
    row.setAttribute('data-rf', 'noband');
    seen.setAttribute('aria-hidden', 'true');
    if (e.reason_text) { seen.title = e.reason_text; }
    row.appendChild(seen);
    row.appendChild(make('span', 'rf-sr', e.reason_text ? text + ' ' + e.reason_text : text));
    return row;
  }

  function bandRange(data, ex) { return fmt(data, ex.low) + '\u2013' + fmt(data, ex.high); }

  /* The band shows only when the reply has one and the reader has not hidden it. A hidden band takes nothing with it into the
     chart: the y range, the figure's text and the hover line are the plain chart's. */
  function bandOn(data) { return state.bandHidden ? null : bandOf(data); }

  /* The right-edge labels. "Ratings" stays on its own line, at its centre line (kept inside the plot); the "Lg avg" block (two
     lines: the name and the value) is what moves when the two lines are close, below or above the "Ratings" label, inside the
     plot, with a short leader to its dashed line. Returns the baselines: ``band`` and ``lg`` (the league block's first line, or
     null without a league value). */
  function labelPlacement(ye, ly, top, bottom, lines) {
    var extra = lines === 2 ? 10 : 0;                          /* a weak band's label is two lines: "Ratings", "(weak)" under it */
    var band = Math.min(bottom - 3 - extra, Math.max(top + 9, ye + 3));
    if (ly === null) { return { band: band, lg: null }; }
    var wanted = ly - 1, tries = [wanted, ly >= ye ? band + 15 + extra : band - 24, ly >= ye ? band - 24 : band + 15 + extra], i, lg;
    function clash(y) { return y + 13 > band - 10 && y - 9 < band + 3 + extra; }
    for (i = 0; i < tries.length; i += 1) {
      lg = Math.min(bottom - 13, Math.max(top + 9, tries[i]));
      if (!clash(lg)) { break; }
    }
    return { band: band, lg: lg };
  }

  function drawBand(svg, ex, g) {
    var top = Math.max(g.T, g.y(ex.high)), bottom = Math.min(g.T + g.ph, g.y(ex.low)), ye = g.y(ex.value);
    var band = svgEl('g', { 'class': isWeak(ex) ? 'rf-band rf-band-weak' : 'rf-band', 'aria-hidden': 'true' });
    band.appendChild(svgEl('rect', { 'class': 'rf-band-fill', x: g.L, y: top, width: g.W - g.R - g.L, height: Math.max(1, bottom - top) }));
    if (g.y(ex.high) >= g.T) { band.appendChild(svgEl('line', { 'class': 'rf-band-edge', x1: g.L, x2: g.W - g.R, y1: top, y2: top })); }
    if (g.y(ex.low) <= g.T + g.ph) { band.appendChild(svgEl('line', { 'class': 'rf-band-edge', x1: g.L, x2: g.W - g.R, y1: bottom, y2: bottom })); }
    band.appendChild(svgEl('line', { 'class': 'rf-band-centre', x1: g.L, x2: g.W - g.R, y1: ye, y2: ye }));
    var label = svgEl('text', { 'class': 'rf-band-lab', x: g.W - g.R + 7, y: g.labelY });
    label.textContent = 'Ratings';
    band.appendChild(label);
    if (isWeak(ex)) {                                          /* "Ratings (weak)", on two lines to fit the right margin */
      var weak = svgEl('text', { 'class': 'rf-band-lab', x: g.W - g.R + 7, y: g.labelY + 10 });
      weak.textContent = '(weak)';
      band.appendChild(weak);
    }
    svg.appendChild(band);
  }

  /* the one line under the chart: what the shaded band is, and the reader's Hide or Show */
  function bandLegend(data) {
    var row = make('p', 'rf-explain'), text = make('span', 'rf-explain-t', 'Shaded: where players with his ratings usually land.');
    var swatch = make('span', isWeak(bandOf(data)) ? 'rf-sw rf-sw-weak' : 'rf-sw');
    swatch.setAttribute('aria-hidden', 'true');
    var btn = make('button', 'rf-band-toggle', state.bandHidden ? 'Show' : 'Hide');
    btn.type = 'button';
    btn.setAttribute('data-rf', 'band-toggle');
    btn.setAttribute('aria-label', (state.bandHidden ? 'Show' : 'Hide') + ' the ratings band');
    btn.addEventListener('click', function () {
      state.bandHidden = !state.bandHidden;
      save({ band: state.bandHidden ? 'hide' : 'show' });
      applyBand(data);
    });
    row.appendChild(swatch);
    row.appendChild(text);
    row.appendChild(btn);
    return row;
  }

  /* Hide or Show patches only the chart and the legend row: the chart is drawn again (the y range follows the band: the centre
     line is in the range only while it is shown), in a fresh element in the same place; the title, the summary and the button
     (which keeps focus) stay. */
  function applyBand(data) {
    root.classList.toggle('rf-band-off', state.bandHidden);
    var btn = root.querySelector('[data-rf="band-toggle"]'), old = root.querySelector('[data-rf="chart"]');
    if (btn) {
      btn.textContent = state.bandHidden ? 'Show' : 'Hide';
      btn.setAttribute('aria-label', (state.bandHidden ? 'Show' : 'Hide') + ' the ratings band');
    }
    if (old) {
      var fresh = chart(data);
      old.replaceWith(fresh);
      drawChart(fresh, data);
    }
  }

  /* One y range per player and stat (#145): the reply's `axis` holds the 50, 100 and 200 windows' lines, the league value and
     their bands, so switching between them does not rescale the chart and the band visibly widens as the window shrinks. A
     hidden band takes its part away (`axis.plain`, the lines and the league value only). A window the range was not made from
     (25, or one he is not offered) uses it when its own values fit inside, else fits itself. Null: fit to this window. */
  function fixedRange(data, vals) {
    var a = data.axis;
    if (!a || typeof a.lo !== 'number' || !a.plain) { return null; }
    var r = state.bandHidden ? a.plain : { lo: a.lo, hi: a.hi };
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    if ((a.windows || []).indexOf(data.window) >= 0) { return { lo: Math.min(r.lo, lo), hi: Math.max(r.hi, hi) }; }
    return lo >= r.lo && hi <= r.hi ? r : null;
  }

  function chart(data) {
    var box = make('div', 'rf-chart');
    box.setAttribute('role', 'img');
    box.setAttribute('aria-label', chartLabel(data));
    box.setAttribute('data-rf', 'chart');
    return box;
  }

  function drawChart(box, data) {
    var pts = data.points, name = statOf(data, data.stat).label;
    var W = Math.max(260, Math.floor(box.clientWidth || ui.body.clientWidth || 320)), narrow = W < 460, H = narrow ? 170 : 210;
    var L = narrow ? 50 : 58, R = narrow ? 50 : 54, T = 8, B = 8, pw = W - L - R, ph = H - T - B;
    /* a point can have no value (a FIP window with too few outs): the line has a gap there and nothing is drawn or hovered */
    var vals = pts.map(function (p) { return p.v; }).filter(function (v) { return v !== null; });
    if (data.league !== null) { vals.push(data.league); }
    var ex = bandOn(data);
    if (ex) { vals.push(ex.value); }                           /* the centre line is always in view; the band is cut at the plot's edge */
    var range = fixedRange(data, vals);
    var lo = range ? range.lo : Math.min.apply(null, vals), hi = range ? range.hi : Math.max.apply(null, vals), pad = (hi - lo) * 0.1 || 0.01;
    lo -= pad; hi += pad;
    var nt = niceTicks(lo, hi);
    function y(v) { return T + ph * (1 - (v - lo) / (hi - lo)); }
    /* A hitter's points are one per game day, placed by date. A pitcher's are one per batter faced, placed by the count of
       batters faced: a starter's 20-plus batters share one date, which a date axis would draw as a vertical stalk. */
    var byCount = data.x === 'bf', pos = function (p) { return byCount ? p.pa : Date.parse(p.d); };
    var t0 = pos(pts[0]), t1 = pos(pts[pts.length - 1]), span = Math.max(1, t1 - t0);
    function x(p) { return L + pw * (pos(p) - t0) / span; }
    var svg = svgEl('svg', { viewBox: '0 0 ' + W + ' ' + H, width: String(W), height: String(H), 'aria-hidden': 'true' });
    var defs = svgEl('defs');
    defs.appendChild(gradient(data, lo, hi, T, T + ph));
    svg.appendChild(defs);
    var ly = data.league !== null ? y(data.league) : null;
    var places = labelPlacement(ex ? y(ex.value) : (ly === null ? 0 : ly), ly, T, T + ph, ex && isWeak(ex) ? 2 : 1);       /* the league label moves only for the band's */
    if (ex) { drawBand(svg, ex, { y: y, L: L, W: W, R: R, T: T, ph: ph, labelY: places.band }); }   /* under the grid and the line */
    nt.ticks.forEach(function (v) {
      svg.appendChild(svgEl('line', { 'class': 'rf-grid', x1: L, x2: W - R, y1: y(v), y2: y(v) }));
      var t = svgEl('text', { x: L - 9, y: y(v) + 3.5, 'text-anchor': 'end' });
      t.textContent = tickText(data, v, nt.step);
      svg.appendChild(t);
    });
    svg.appendChild(svgEl('path', { 'class': 'rf-axis', d: 'M' + (L - 4) + ' ' + T + ' H' + L + ' V' + (T + ph) + ' H' + (L - 4) }));
    var title = svgEl('text', { 'class': 'rf-axtitle', transform: 'translate(8 ' + (T + ph / 2) + ') rotate(-90)', 'text-anchor': 'middle' });
    title.textContent = name;
    svg.appendChild(title);
    if (data.league !== null) {
      var lgY = ex ? places.lg : ly - 1;
      svg.appendChild(svgEl('line', { 'class': 'rf-league-line', x1: L, x2: W - R + 4, y1: ly, y2: ly }));
      if (Math.abs(lgY - (ly - 1)) > 3) {                      /* the label moved off its line for the band's: a short leader joins them */
        svg.appendChild(svgEl('line', { 'class': 'rf-lg-leader', x1: W - R + 5, x2: W - R + 5, y1: ly, y2: lgY - 4 }));
      }
      var a = svgEl('text', { 'class': 'rf-lglab', x: W - R + 7, y: lgY }), b = svgEl('text', { 'class': 'rf-lglab', x: W - R + 7, y: lgY + 10 });
      a.textContent = 'Lg avg';
      b.textContent = fmt(data, data.league);
      svg.appendChild(a);
      svg.appendChild(b);
    }
    var line = '', pen = 'M';                                    /* a new stretch starts after every point with no value */
    pts.forEach(function (p) {
      if (p.v === null) { pen = 'M'; return; }
      line += pen + x(p).toFixed(1) + ' ' + y(p.v).toFixed(1);
      pen = 'L';
    });
    svg.appendChild(svgEl('path', { 'class': 'rf-trend', stroke: 'url(#rf-grad)', d: line }));
    if (pts.length < MARKERS_BELOW) {                           /* a short series is drawn point by point, so no one reads it as more */
      pts.forEach(function (p) { if (p.v !== null) { svg.appendChild(svgEl('circle', { cx: x(p), cy: y(p.v), r: 2.6, 'class': 'rf-mark' })); } });
    }
    var lp = pts[pts.length - 1];
    if (lp.v !== null) { svg.appendChild(svgEl('circle', { cx: x(lp), cy: y(lp.v), r: 3.5, 'class': 'rf-dot' })); }
    var guide = svgEl('line', { 'class': 'rf-guide', y1: T, y2: T + ph, visibility: 'hidden' });
    var dot = svgEl('circle', { 'class': 'rf-hdot', r: 4.5, visibility: 'hidden' });
    svg.appendChild(guide);
    svg.appendChild(dot);
    var tip = make('div', 'rf-tip');
    tip.hidden = true;
    tip.setAttribute('aria-hidden', 'true');
    box.textContent = '';
    box.appendChild(svg);
    box.appendChild(tip);

    function show(i) {
      var p = pts[i], px = x(p);
      guide.setAttribute('x1', px); guide.setAttribute('x2', px); guide.setAttribute('visibility', 'visible');
      dot.setAttribute('cx', px); dot.setAttribute('cy', y(p.v)); dot.setAttribute('visibility', 'visible');
      tip.textContent = '';
      tip.hidden = false;
      tip.appendChild(make('div', 'rf-t-m', name + ': ' + fmt(data, p.v)));
      /* a hitter's point is "Last PA: Aug 13th"; a pitcher's window ends on a batter in some outing: "Through Aug 13" */
      tip.appendChild(make('div', 'rf-t-m', data.unit === 'BF' ? 'Through ' + dateShort(p.d) : 'Last ' + data.unit + ': ' + dateText(p.d)));
      tip.appendChild(make('div', 'rf-t-d', data.unit + ' ' + Math.max(1, p.pa - data.window + 1) + '\u2013' + p.pa));
      if (ex && !state.bandHidden) {
        tip.appendChild(make('div', 'rf-t-d rf-t-x', 'Expected from his ratings: ' + fmt(data, ex.value) + ' (usual range ' + bandRange(data, ex) + ')'));
        if (isWeak(ex) && ex.weak_note) { tip.appendChild(make('div', 'rf-t-d rf-t-x', ex.weak_note)); }   /* the server's sentence, one copy */
      }
      var tw = tip.offsetWidth, th = tip.offsetHeight, py = y(p.v);
      tip.style.left = Math.max(0, px + 12 + tw > W ? px - 12 - tw : px + 12) + 'px';
      /* out of the way of the point it describes: a point in the upper half gets the tooltip along the bottom of the plot, one in
         the lower half along the top (the taller hover line would otherwise sit on the line near its latest points) */
      tip.style.top = (py < T + ph / 2 ? Math.max(6, H - th - 6) : 6) + 'px';
    }
    function hide() {
      guide.setAttribute('visibility', 'hidden');
      dot.setAttribute('visibility', 'hidden');
      tip.hidden = true;
    }
    box.addEventListener('pointermove', function (event) {
      if (event.pointerType === 'touch') { return; }          /* hover only: a touch neither shows nor pins anything */
      var r = svg.getBoundingClientRect(), px = (event.clientX - r.left) * (W / r.width), best = 0, bd = Infinity;
      pts.forEach(function (p, i) { var d = Math.abs(x(p) - px); if (p.v !== null && d <= bd) { bd = d; best = i; } });   /* a tie goes to the later point */
      if (bd === Infinity) { return; }
      show(best);
    });
    box.addEventListener('pointerleave', hide);
  }

  /* ---------- the body: one quiet summary line, the chart ---------- */

  function dim(text) { return make('span', 'rf-dim', text); }

  function summary(data) {
    var p = make('p', 'rf-sum');
    if (!data.enough) {
      p.appendChild(make('b', 'rf-num', fmt(data, data.season_value)));
      p.appendChild(dim('season'));
      if (data.league !== null) {
        p.appendChild(dim('\u00b7'));
        p.appendChild(dim('Lg avg'));
        p.appendChild(make('span', 'rf-num', fmt(data, data.league)));
      }
      return p;
    }
    var cls = standingClass(data);
    p.appendChild(make('b', 'rf-num ' + cls, fmt(data, data.current)));
    p.appendChild(dim('now'));
    p.appendChild(dim('\u00b7'));
    p.appendChild(make('span', 'rf-num', fmt(data, data.season_value)));
    p.appendChild(dim('season'));
    if (verdictWord(data)) {
      p.appendChild(dim('\u00b7'));
      var v = make('span', 'rf-verdict ' + cls, verdictWord(data));
      v.title = data.standing_text + ' ' + data.standing_note;
      p.appendChild(v);
    }
    return p;
  }

  /* how many points have a value (a FIP window with too few outs has none) */
  function valued(data) {
    return data.points.filter(function (p) { return p.v !== null; }).length;
  }

  function renderBody(data) {
    var frag = document.createDocumentFragment();
    frag.appendChild(summary(data));
    var box = null;
    if (!data.enough) {
      frag.appendChild(make('p', 'rf-state', data.label + ' so far. Trend needs ' + data.window + '.'));
    } else if (valued(data) > 0) {
      box = chart(data);
      frag.appendChild(box);
      if (bandOf(data)) { frag.appendChild(bandLegend(data)); }
      var quiet = noBandLine(data);
      if (quiet) { frag.appendChild(quiet); }
    } else {                                                    /* every point in this window lacks a value: say so, draw nothing */
      frag.appendChild(make('p', 'rf-state', data.stat === 'fip' ? 'Too few outs for FIP in this window' : 'Nothing to show for this window.'));
    }
    ui.body.textContent = '';
    ui.body.appendChild(frag);
    if (box) { drawChart(box, data); }
    root.classList.toggle('rf-band-off', state.bandHidden);
  }

  function renderNote(data) {
    var s = statOf(data, data.stat);
    var ex = bandOf(data);
    ui.note.textContent = (s ? s.tip : '') + ' ' + data.standing_note + (ex && ex.note ? ' ' + ex.note : '');
    ui.note.hidden = !state.noteOpen;
    ui.info.setAttribute('aria-expanded', String(state.noteOpen));
  }

  function render(data, refocus) {
    var first = !ctl.win;
    state.data = data;
    if (first) { buildTitle(data); }
    markTitle(data, state.sel);
    renderBody(data);
    renderNote(data);
    ui.info.hidden = false;
    refreshMenu();
    if (refocus) { ctl.win.focus(); }                         /* the Try again button is gone: put focus on the title */
  }

  function showError() {
    ui.body.textContent = '';
    var p = make('p', 'rf-state', 'Recent form could not be loaded. ');
    var retry = make('button', 'rf-retry', 'Try again');
    retry.type = 'button';
    p.appendChild(retry);
    ui.body.appendChild(p);
  }

  /* Ask for a whole choice (window and stat). Only the newest request may draw. A failure rolls the title back to the
     last choice that worked and keeps the failed one for Try again. `refocus` belongs to this one request: it is the
     Try again click's, and goes when the request does, whether it answers or fails. */
  function load(want, allowReset, refocus, remember) {
    var seq = ++state.seq;
    if (!root.hidden) { root.setAttribute('aria-busy', 'true'); }
    var query = [];                                             /* no stat means the server's own default for this player */
    if (want.window !== null) { query.push('window=' + encodeURIComponent(want.window)); }
    if (want.stat) { query.push('stat=' + encodeURIComponent(want.stat)); }
    var url = endpoint + '?' + query.join('&');
    window.fetch(url, { headers: { Accept: 'application/json' } }).then(function (resp) {
      if (seq !== state.seq) { return null; }
      if (resp.status === 400 && allowReset) {                  /* a remembered stat this league no longer offers */
        state.sel = { window: want.window, stat: null };          /* keep the window and ask for no stat: the server picks its own default; the memory is not touched (remember is false) */
        return load(state.sel, false, refocus, false);
      }
      if (!resp.ok) { throw new Error('status ' + resp.status); }
      return resp.json().then(function (data) {
        if (seq !== state.seq) { return; }
        root.removeAttribute('aria-busy');
        if (!data.available) { root.hidden = true; return; }
        if ((!data.enough || valued(data) < 2) && data.window !== data.default_window) {  /* a remembered window that gives no line (too few plate appearances, one game day, or no point with a value): show his own default, and keep what was remembered */
          state.sel = { window: data.default_window, stat: data.stat };
          return load(state.sel, false, refocus, false);
        }
        state.confirmed = { window: data.window, stat: data.stat };
        state.sel = state.confirmed;
        state.failed = null;
        if (remember) {                                         /* only what the reader chose is remembered: every field picked since the last reply, as the reply confirmed it */
          var part = {};
          if (state.pending.window !== undefined) { part.window = data.window; }
          if (state.pending.stat !== undefined) { part.stat = data.stat; }
          save(part);
          state.pending = {};
        }
        root.hidden = false;                                    /* shown first, so the chart is drawn at the panel's width */
        render(data, refocus);
      });
    }).catch(function () {
      if (seq !== state.seq) { return; }
      root.removeAttribute('aria-busy');
      state.failed = want;
      state.failedRemember = !!remember;                        /* a failure is shown, with Try again, even on the first load */
      if (state.confirmed && state.data) {                        /* the title goes back to what is still on screen */
        state.sel = state.confirmed;
        markTitle(state.data, state.sel);
      }
      root.hidden = false;
      showError();
    });
  }

  function pick(change) {
    state.sel = { window: change.window || state.sel.window, stat: change.stat || state.sel.stat };
    if (state.data) { markTitle(state.data, state.sel); }
    closeMenu(true);
    if (change.window) { state.pending.window = true; }
    if (change.stat) { state.pending.stat = true; }
    load(state.sel, false, false, true);
  }

  root.addEventListener('click', function (event) {
    var target = event.target.closest('button');
    if (!target || !root.contains(target)) { return; }
    if (target === ui.info) {
      state.noteOpen = !state.noteOpen;
      if (state.data) { renderNote(state.data); }
    } else if (target.classList.contains('rf-retry')) {
      var again = state.failed || state.sel;
      state.sel = again;
      if (state.data) { markTitle(state.data, again); }
      load(again, false, true, state.failedRemember);
    }
  });

  var resizeTimer = null;
  window.addEventListener('resize', function () {                /* redraw the chart at the new width */
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(function () {
      var box = ui.body.querySelector('[data-rf="chart"]');
      if (state.data && box) { drawChart(box, state.data); }
    }, 150);
  });

  state.sel = readSaved() || { window: null, stat: DEFAULTS.stat };
  load(state.sel, true, false, false);
})();
