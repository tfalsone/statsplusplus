/* Recent form panel on the player page (#145). Fills #recent-form from /api/player/<pid>/recent-form.
 *
 * Updates in place: a click on a chip marks it at once, fetches the numbers for the whole choice and patches this panel
 * only, so the rest of the page, the scroll position and every open panel stay as they are. The window and stat are
 * remembered in localStorage. The panel stays hidden until the first reply has something to show.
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
  /* sel: what the chips show (the choice, as soon as it is clicked). confirmed: the last choice a reply came back for.
     data: the reply on screen, or null when the body shows an error. */
  var state = { sel: null, confirmed: null, failed: null, data: null, seq: 0, noteOpen: false, statKeys: '', refocus: false };

  function readSaved() {
    try {
      var saved = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || 'null');
      if (saved && WINDOWS.indexOf(saved.window) !== -1 && typeof saved.stat === 'string') {
        return { window: saved.window, stat: saved.stat };
      }
    } catch (e) { /* private mode or bad JSON: use the defaults */ }
    return { window: DEFAULTS.window, stat: DEFAULTS.stat };
  }

  function save(choice) {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ window: choice.window, stat: choice.stat }));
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

  /* hot and cold are judged by the server against his own season; the class only paints what it said */
  function formClass(data) {
    return data.form === 'hot' ? 'rf-good' : data.form === 'cold' ? 'rf-bad' : '';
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
    var svg = svgEl('svg', { viewBox: '0 0 ' + w + ' ' + h, width: String(w), height: String(h), role: 'img', 'class': 'rf-spark' });
    var first = pts[0], last = pts[pts.length - 1];
    svg.setAttribute('aria-label', 'Trend over the season: from ' + fmt(data, first.v) + ' to ' + fmt(data, last.v) +
                     (data.league !== null ? '. The dashed line is the league average.' : ''));
    if (data.league !== null) {
      svg.appendChild(svgEl('line', { x1: side, x2: w - side, y1: y(data.league), y2: y(data.league), 'class': 'rf-league-line' }));
    }
    var path = pts.map(function (p, i) { return (i ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(p.v).toFixed(1); }).join('');
    svg.appendChild(svgEl('path', { d: path, 'class': 'rf-line' }));
    svg.appendChild(svgEl('circle', { cx: x(pts.length - 1), cy: y(last.v), r: 3.5, 'class': 'rf-dot ' + cls }));
    return svg;
  }

  function cell(label, value, extra, title) {
    var c = make('div', 'rf-cell' + (extra && extra.cell ? ' ' + extra.cell : ''));
    if (title) { c.title = title; }
    c.appendChild(make('div', 'rf-k', label));
    c.appendChild(make('div', 'rf-v rf-num' + (extra && extra.value ? ' ' + extra.value : ''), value));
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
    data.windows.forEach(function (w) {
      var b = chip(String(w), 'data-window', w);
      b.setAttribute('aria-label', 'Last ' + w + ' ' + data.unit);
      ui.windows.appendChild(b);
    });
  }

  function buildStatChips(data) {
    ui.stats.textContent = '';
    data.stats.forEach(function (s) { ui.stats.appendChild(chip(s.label, 'data-stat', s.key, s.tip)); });
    state.statKeys = data.stats.map(function (s) { return s.key; }).join(',');
  }

  function markChips(choice) {
    Array.prototype.forEach.call(ui.windows.children, function (b) {
      b.setAttribute('aria-pressed', String(Number(b.getAttribute('data-window')) === choice.window));
    });
    Array.prototype.forEach.call(ui.stats.children, function (b) {
      b.setAttribute('aria-pressed', String(b.getAttribute('data-stat') === choice.stat));
    });
  }

  function renderBody(data) {
    var frag = document.createDocumentFragment();
    var score = make('div', 'rf-score');
    var league = data.league !== null ? cell('League', fmt(data, data.league), { cell: 'rf-league', value: 'rf-dim' }, data.league_label) : null;
    if (!data.enough) {
      frag.appendChild(make('p', 'rf-state', data.label + ' so far. Trend needs ' + data.window + '.'));
      score.appendChild(cell('Season', fmt(data, data.season_value)));
      if (league) { score.appendChild(league); }
      frag.appendChild(score);
    } else {
      var cls = formClass(data);
      score.appendChild(cell('Recent', fmt(data, data.current), { value: cls + ' rf-now' }));
      score.appendChild(cell('Season', fmt(data, data.season_value)));
      if (league) { score.appendChild(league); }
      frag.appendChild(score);
      if (data.form_text) {
        var verdict = make('p', 'rf-verdict' + (cls ? ' ' + cls : ''), data.form_text);
        verdict.title = data.form_note;
        frag.appendChild(verdict);
      }
      if (data.points.length) { frag.appendChild(sparkline(data, cls)); }
    }
    ui.body.textContent = '';
    ui.body.appendChild(frag);
  }

  function renderNote(data) {
    var s = data.stats.filter(function (x) { return x.key === data.stat; })[0];
    ui.note.textContent = (s ? s.tip : '') + ' ' + data.form_note;
    ui.note.hidden = !state.noteOpen;
    ui.info.setAttribute('aria-expanded', String(state.noteOpen));
  }

  function render(data) {
    state.data = data;
    ui.win.textContent = 'last ' + data.window + ' ' + data.unit;
    ui.win.title = data.unit + ' = ' + data.unit_name;
    var keys = data.stats.map(function (s) { return s.key; }).join(',');
    if (!ui.windows.children.length) { buildWindowChips(data); }
    if (keys !== state.statKeys) { buildStatChips(data); }
    markChips(state.sel);
    renderBody(data);
    renderNote(data);
    ui.info.hidden = false;
    if (state.refocus) {                                        /* the Try again button is gone: put focus on the choice */
      state.refocus = false;
      var chosen = ui.windows.querySelector('[aria-pressed="true"]');
      if (chosen) { chosen.focus(); }
    }
  }

  function showError() {
    state.data = null;
    ui.body.textContent = '';
    var p = make('p', 'rf-state', 'Recent form could not be loaded. ');
    var retry = make('button', 'rf-retry', 'Try again');
    retry.type = 'button';
    p.appendChild(retry);
    ui.body.appendChild(p);
  }

  /* Ask for a whole choice (window and stat). Only the newest request may draw. A failure rolls the chips back to the
     last choice that worked and keeps the failed one for Try again. */
  function load(want, allowReset) {
    var seq = ++state.seq;
    if (!root.hidden) { root.setAttribute('aria-busy', 'true'); }
    var url = endpoint + '?window=' + encodeURIComponent(want.window) + '&stat=' + encodeURIComponent(want.stat);
    window.fetch(url, { headers: { Accept: 'application/json' } }).then(function (resp) {
      if (seq !== state.seq) { return null; }
      if (resp.status === 400 && allowReset) {                  /* a remembered stat this league no longer offers */
        state.sel = { window: DEFAULTS.window, stat: DEFAULTS.stat };
        return load(state.sel, false);
      }
      if (!resp.ok) { throw new Error('status ' + resp.status); }
      return resp.json().then(function (data) {
        if (seq !== state.seq) { return; }
        root.removeAttribute('aria-busy');
        if (!data.available) { root.hidden = true; return; }
        state.confirmed = { window: data.window, stat: data.stat };
        state.sel = state.confirmed;
        state.failed = null;
        save(state.confirmed);
        render(data);
        root.hidden = false;
      });
    }).catch(function () {
      if (seq !== state.seq) { return; }
      root.removeAttribute('aria-busy');
      state.failed = want;                                      /* a failure is shown, with Try again, even on the first load */
      if (state.confirmed) {
        state.sel = state.confirmed;
        markChips(state.sel);
      }
      root.hidden = false;
      showError();
    });
  }

  function choose(change) {
    state.sel = { window: change.window || state.sel.window, stat: change.stat || state.sel.stat };
    markChips(state.sel);
    load(state.sel, false);
  }

  root.addEventListener('click', function (event) {
    var target = event.target.closest('button');
    if (!target || !root.contains(target)) { return; }
    if (target === ui.info) {
      state.noteOpen = !state.noteOpen;
      if (state.data) { renderNote(state.data); }
      return;
    }
    if (target.classList.contains('rf-retry')) {
      var again = state.failed || state.sel;
      state.sel = again;
      markChips(again);
      state.refocus = true;
      load(again, false);
    } else if (target.hasAttribute('data-window')) {
      choose({ window: Number(target.getAttribute('data-window')) });
    } else if (target.hasAttribute('data-stat')) {
      choose({ stat: target.getAttribute('data-stat') });
    }
  });

  var resizeTimer = null;
  window.addEventListener('resize', function () {                /* redraw the trend line at the new width */
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(function () { if (state.data && state.data.points.length) { renderBody(state.data); } }, 150);
  });

  state.sel = readSaved();
  load(state.sel, true);
})();
