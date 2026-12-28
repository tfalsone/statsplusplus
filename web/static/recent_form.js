/* Recent form panel on the player page (#145). Fills #recent-form from /api/player/<pid>/recent-form.
 *
 * Updates in place: a click on a chip fetches the new numbers and patches this panel only, so the rest of the page, the
 * scroll position and every open panel stay as they are. The chosen window and stat are remembered in localStorage.
 * No server value is interpolated into this file; the endpoint comes from the panel's data-endpoint attribute.
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'statspp.recentForm';
  var DEFAULTS = { window: 100, stat: 'woba' };
  var WINDOWS = [25, 50, 100, 200];
  var SVG_NS = 'http://www.w3.org/2000/svg';

  var root = document.getElementById('recent-form');
  if (!root) { return; }
  var endpoint = root.getAttribute('data-endpoint');
  var ui = {
    win: root.querySelector('[data-rf="window"]'),
    info: root.querySelector('[data-rf="info"]'),
    windows: root.querySelector('[data-rf="windows"]'),
    stats: root.querySelector('[data-rf="stats"]'),
    body: root.querySelector('[data-rf="body"]'),
    note: root.querySelector('[data-rf="note"]')
  };
  var state = { window: DEFAULTS.window, stat: DEFAULTS.stat, noteOpen: false, seq: 0, statKeys: '', data: null };

  function readSaved() {
    try {
      var saved = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || 'null');
      if (saved && WINDOWS.indexOf(saved.window) !== -1 && typeof saved.stat === 'string') {
        return { window: saved.window, stat: saved.stat };
      }
    } catch (e) { /* private mode or bad JSON: use the defaults */ }
    return { window: DEFAULTS.window, stat: DEFAULTS.stat };
  }

  function save() {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ window: state.window, stat: state.stat }));
    } catch (e) { /* storage unavailable: the choice just is not remembered */ }
  }

  function make(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  function fmt(data, value) {
    if (value === null || value === undefined) { return '\u2013'; }
    if (data.format === 'pct') { return value.toFixed(1) + '%'; }
    return value.toFixed(3).replace(/^0\./, '.');
  }

  /* How the recent value reads against the league: plain words, direction taken from the player's side. */
  function verdict(data) {
    if (data.current === null || data.league === null) { return null; }
    var tolerance = data.format === 'pct' ? 0.5 : 0.005;
    var diff = data.current - data.league;
    if (Math.abs(diff) < tolerance) { return { cls: '', word: 'about the league average' }; }
    var better = (diff > 0) === data.higher_is_better;
    return better ? { cls: 'rf-good', word: 'better than the league average' }
                  : { cls: 'rf-bad', word: 'worse than the league average' };
  }

  function svgEl(name, attrs) {
    var node = document.createElementNS(SVG_NS, name);
    Object.keys(attrs).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    return node;
  }

  function sparkline(data, cls) {
    var pts = data.points;
    var w = Math.max(220, ui.body.clientWidth || 320), h = 56, top = 6, bottom = 6, side = 4;   /* drawn at its own size, so the end dot stays round */
    var values = pts.map(function (p) { return p.v; });
    [data.league, data.season_value].forEach(function (v) { if (v !== null) { values.push(v); } });
    var lo = Math.min.apply(null, values), hi = Math.max.apply(null, values);
    var pad = (hi - lo) * 0.12 || 0.01;
    lo -= pad; hi += pad;
    function x(i) { return side + (w - 2 * side) * i / Math.max(1, pts.length - 1); }
    function y(v) { return top + (h - top - bottom) * (1 - (v - lo) / (hi - lo)); }
    var svg = svgEl('svg', { viewBox: '0 0 ' + w + ' ' + h, width: String(w), height: String(h), role: 'img',
                             'class': 'rf-spark' });
    var first = pts[0], last = pts[pts.length - 1];
    svg.setAttribute('aria-label', 'Trend over the season: from ' + fmt(data, first.v) + ' to ' + fmt(data, last.v));
    if (data.league !== null) {
      svg.appendChild(svgEl('line', { x1: side, x2: w - side, y1: y(data.league), y2: y(data.league), 'class': 'rf-league-line' }));
    }
    var path = pts.map(function (p, i) { return (i ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(p.v).toFixed(1); }).join('');
    svg.appendChild(svgEl('path', { d: path, 'class': 'rf-line' }));
    svg.appendChild(svgEl('circle', { cx: x(pts.length - 1), cy: y(last.v), r: 3.5, 'class': 'rf-dot ' + cls }));
    return svg;
  }

  function cell(label, value, extra) {
    var c = make('div', 'rf-cell');
    c.appendChild(make('div', 'rf-k', label));
    c.appendChild(make('div', 'rf-v rf-num' + (extra ? ' ' + extra : ''), value));
    return c;
  }

  function chip(label, attr, value, title) {
    var b = make('button', 'rf-chip', label);
    b.type = 'button';
    b.setAttribute(attr, String(value));
    if (title) { b.title = title; }
    return b;
  }

  function buildWindowChips(data) {
    ui.windows.textContent = '';
    data.windows.forEach(function (w) { ui.windows.appendChild(chip(String(w), 'data-window', w)); });
  }

  function buildStatChips(data) {
    ui.stats.textContent = '';
    data.stats.forEach(function (s) { ui.stats.appendChild(chip(s.label, 'data-stat', s.key, s.tip)); });
    state.statKeys = data.stats.map(function (s) { return s.key; }).join(',');
  }

  function markChips(data) {
    Array.prototype.forEach.call(ui.windows.children, function (b) {
      b.setAttribute('aria-pressed', String(Number(b.getAttribute('data-window')) === data.window));
    });
    Array.prototype.forEach.call(ui.stats.children, function (b) {
      b.setAttribute('aria-pressed', String(b.getAttribute('data-stat') === data.stat));
    });
  }

  function renderBody(data) {
    var frag = document.createDocumentFragment();
    var score = make('div', 'rf-score');
    if (!data.enough) {
      frag.appendChild(make('p', 'rf-state', data.label + ' so far this season. The last ' + data.window + ' ' +
                            data.unit + ' view starts at ' + data.window + '.'));
      score.appendChild(cell('Season', fmt(data, data.season_value)));
      score.appendChild(cell('League', fmt(data, data.league), 'rf-dim'));
      frag.appendChild(score);
    } else {
      var v = verdict(data);
      var cls = v ? v.cls : '';
      score.appendChild(cell('Recent', fmt(data, data.current), cls + ' rf-now'));
      score.appendChild(cell('Season', fmt(data, data.season_value)));
      score.appendChild(cell('League', fmt(data, data.league), 'rf-dim'));
      frag.appendChild(score);
      if (v) { frag.appendChild(make('p', 'rf-verdict ' + cls, v.word)); }
      if (data.points.length) {
        frag.appendChild(sparkline(data, cls));
        if (data.league !== null) { frag.appendChild(make('p', 'rf-legend', 'Dashed line: league average.')); }
      }
    }
    ui.body.textContent = '';
    ui.body.appendChild(frag);
  }

  function renderNote(data) {
    var s = data.stats.filter(function (x) { return x.key === data.stat; })[0];
    ui.note.textContent = s ? s.tip : '';
    ui.note.hidden = !state.noteOpen;
    ui.info.setAttribute('aria-expanded', String(state.noteOpen));
  }

  function render(data) {
    state.data = data;
    ui.win.textContent = 'last ' + data.window + ' ' + data.unit;
    var keys = data.stats.map(function (s) { return s.key; }).join(',');
    if (!ui.windows.children.length) { buildWindowChips(data); }
    if (keys !== state.statKeys) { buildStatChips(data); }
    markChips(data);
    renderBody(data);
    renderNote(data);
  }

  function showMessage(text, withRetry) {
    ui.body.textContent = '';
    var p = make('p', 'rf-state', text);
    p.setAttribute('role', 'alert');
    if (withRetry) {
      var retry = make('button', 'rf-retry', 'Try again');
      retry.type = 'button';
      retry.addEventListener('click', function () { load(state.window, state.stat, true); });
      p.appendChild(retry);
    }
    ui.body.appendChild(p);
  }

  /* Fetch the numbers for a window and stat and patch the panel. Only the newest request may draw. */
  function load(windowSize, stat, allowReset) {
    var seq = ++state.seq;
    root.setAttribute('aria-busy', 'true');
    if (!state.data) { showMessage('Loading\u2026', false); root.hidden = false; }
    var url = endpoint + '?window=' + encodeURIComponent(windowSize) + '&stat=' + encodeURIComponent(stat);
    window.fetch(url, { headers: { Accept: 'application/json' } }).then(function (resp) {
      if (seq !== state.seq) { return null; }
      if (resp.status === 400 && allowReset) {                  /* a remembered stat this league no longer offers */
        state.window = DEFAULTS.window; state.stat = DEFAULTS.stat;
        return load(DEFAULTS.window, DEFAULTS.stat, false);
      }
      if (!resp.ok) { throw new Error('status ' + resp.status); }
      return resp.json().then(function (data) {
        if (seq !== state.seq) { return; }
        root.removeAttribute('aria-busy');
        if (!data.available) { root.hidden = true; return; }
        state.window = data.window; state.stat = data.stat;
        save();
        root.hidden = false;
        render(data);
      });
    }).catch(function () {
      if (seq !== state.seq) { return; }
      root.removeAttribute('aria-busy');
      root.hidden = false;
      showMessage('Recent form could not be loaded. ', true);
    });
  }

  root.addEventListener('click', function (event) {
    var target = event.target.closest('button');
    if (!target || !root.contains(target)) { return; }
    if (target === ui.info) {
      state.noteOpen = !state.noteOpen;
      if (state.data) { renderNote(state.data); }
      return;
    }
    if (target.hasAttribute('data-window')) { load(Number(target.getAttribute('data-window')), state.stat, false); }
    else if (target.hasAttribute('data-stat')) { load(state.window, target.getAttribute('data-stat'), false); }
  });

  var resizeTimer = null;
  window.addEventListener('resize', function () {                /* redraw the trend line at the new width */
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(function () { if (state.data && state.data.points.length) { renderBody(state.data); } }, 150);
  });

  var saved = readSaved();
  state.window = saved.window; state.stat = saved.stat;
  load(state.window, state.stat, true);
})();
