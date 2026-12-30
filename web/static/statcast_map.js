/* The Statcast tab's map (#145): a half disc of every batted ball, drawn for batted_balls.js (which loads after this file and calls
 * StatcastMap.mount). Exit velocity is the radius (0 at the centre, 120 mph at the rim), launch angle the angle (up is in the air), the
 * batter at the centre on the left, as on Baseball Savant. Behind the dots the plane is painted in six classes (Barrel, Solid contact,
 * Flares and burners, Topped, Under, Weak) from the regions the route sends (one table on the server, `ball_classes.py`); this file never
 * classifies a ball. Each ball is a dot coloured by what it became. Over 700 balls the route sends counts per contact-model bin instead of
 * dots, and the page shades each bin by how many of the selected results landed there.
 * Under the map: a key of the results he has (buttons, aria-pressed: all start selected, pressing one deselects it and its dots grey out
 * and drop their tooltip, pressing it again selects it, "Show all" appears once any is off), and a key of the six classes with his share
 * of balls as a bar and the league's share as a tick. Only the dots, bins, bars and key change on a press; nothing is rebuilt.
 * ES5, textContent and setAttribute only; no server value reaches markup. */
(function () {
  'use strict';
  var CX = 30, CY = 131, R = 122, MAXV = 120, VB = '22 -16 182 292';
  var NAMES = { s: 'single', d: 'double', t: 'triple', h: 'home run', o: 'out', f: 'sacrifice fly' };
  var PLURAL = { s: 'singles', d: 'doubles', t: 'triples', h: 'home runs', o: 'outs', f: 'sacrifice flies' };
  var ORDER = ['s', 'd', 't', 'h', 'o', 'f'];          /* the key's order, and the order of a cell's counts */
  var DRAW = ['o', 'f', 's', 'd', 't', 'h'];           /* outs first, so the hits sit on top */
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  function pt(v, a) { var r = R * Math.min(v, MAXV) / MAXV, t = a * Math.PI / 180; return [CX + r * Math.cos(t), CY - r * Math.sin(t)]; }
  function P(p) { return p[0].toFixed(1) + ' ' + p[1].toFixed(1); }
  function wedge(e0, e1, a0, a1) {
    var r0 = R * Math.min(e0, MAXV) / MAXV, r1 = R * Math.min(e1, MAXV) / MAXV;
    var s = 'M' + P(pt(e0, a0)) + 'L' + P(pt(e1, a0)) + 'A' + r1.toFixed(1) + ' ' + r1.toFixed(1) + ' 0 0 0 ' + P(pt(e1, a1));
    return s + (e0 > 0 ? 'L' + P(pt(e0, a1)) + 'A' + r0.toFixed(1) + ' ' + r0.toFixed(1) + ' 0 0 1 ' + P(pt(e0, a0)) + 'Z' : 'L' + P(pt(0, 0)) + 'Z');
  }
  function pct(x) { return (100 * x).toFixed(x < 0.1 ? 1 : 0) + '%'; }
  function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function day(mmdd) { return mmdd > 0 ? MONTHS[Math.floor(mmdd / 100) - 1] + ' ' + (mmdd % 100) : ''; }
  function binLo(e) { return e <= 8 ? 0 : 5 * e; }       /* the model's lowest bin holds every ball under 45 mph */
  function binHi(e) { return Math.min(5 * e + 5, MAXV); }

  function regions(svgEl, svg, S) {
    var paths = S.classes.map(function () { return []; });
    S.regions.forEach(function (col) {
      var e0 = col[0], e1 = e0 + S.ev_step, runs = col[1];
      runs.forEach(function (run, i) { paths[run[1]].push(wedge(e0, e1, run[0], i + 1 < runs.length ? runs[i + 1][0] : 90)); });
    });
    S.classes.forEach(function (c, k) {
      svg.appendChild(svgEl('path', { d: paths[k].join(''), 'class': 'sc-region sc-c' + k, 'data-tip': c.name + ': ' + c.desc + '.' }));
    });
  }

  function words(svgEl, svg) {
    svg.appendChild(svgEl('line', { x1: CX, y1: CY, x2: pt(MAXV, 0)[0].toFixed(1), y2: pt(MAXV, 0)[1].toFixed(1), 'class': 'sc-guide' }));
    svg.appendChild(svgEl('path', { d: 'M' + (CX - 7) + ' ' + (CY - 5) + 'h5l2 5-2 5h-5z', 'class': 'sc-plate' }));     /* home plate: the batter */
    [['in the air', CX, -4, 'start'], ['on the ground', CX, CY + R + 14, 'start'], ['120 mph', pt(MAXV, 0)[0] + 4, CY + 3, 'start']].forEach(function (w) {
      var t = svgEl('text', { x: w[1].toFixed(1), y: w[2].toFixed(1), 'text-anchor': w[3], 'class': 'sc-word' });
      t.textContent = w[0];
      svg.appendChild(t);
    });
  }

  window.StatcastMap = {
    has: function (d) { return !!(d.statcast && (d.statcast.balls || d.statcast.cells)); },

    summary: function (d) {
      var S = d.statcast, pit = d.side === 'pitcher';
      var n = 0; ORDER.forEach(function (k) { n += S.tally[k] || 0; });
      var parts = ORDER.filter(function (k) { return S.tally[k]; }).map(function (k) { return S.tally[k] + ' ' + PLURAL[k]; });
      var cls = S.classes.filter(function (c) { return c.share >= 0.01; }).map(function (c) { return pct(c.share) + ' ' + c.name.toLowerCase(); });
      return 'Where ' + n + ' balls ' + (pit ? 'he allowed' : 'he hit') + ' landed, by exit velocity and launch angle: ' + parts.join(', ') +
        '. By kind of contact: ' + cls.join(', ') + '.';
    },

    /* the figure (the map alone) and, for the page to place in the column beside it, `.okey` (the result key) and `.ckey` (the class key) */
    mount: function (d, make, svgEl) {
      var S = d.statcast, pit = d.side === 'pitcher', dots = !!S.balls, items = [];
      var n = 0; ORDER.forEach(function (k) { n += S.tally[k] || 0; });
      var wrap = make('div', 'sc-wrap');
      var svg = svgEl('svg', { viewBox: VB, preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true', 'class': 'sc-map' });
      regions(svgEl, svg, S);
      words(svgEl, svg);
      var sel = {}, maxCell = 1;
      if (dots) {
        var r = n <= 200 ? 3 : (n <= 400 ? 2.4 : 2);
        S.balls.slice().sort(function (a, b) { return DRAW.indexOf(a[2]) - DRAW.indexOf(b[2]); }).forEach(function (b) {
          var p = pt(b[0], b[1]);
          var tip = cap(NAMES[b[2]]) + (pit ? ' allowed' : '') + ': ' + b[0] + ' mph at ' + b[1] + ' degrees' + (b[3] > 0 ? ', ' + day(b[3]) : '') + '. ' + S.classes[b[4]].name + '.';
          var c = svgEl('circle', { cx: p[0].toFixed(1), cy: p[1].toFixed(1), r: b[2] === 'o' ? r * 0.85 : r, 'class': 'sc-dot o-' + b[2] + (n > 200 ? ' many' : ''), 'data-tip': tip });
          svg.appendChild(c);
          items.push({ o: b[2], el: c, tip: tip });
        });
      } else {
        S.cells.forEach(function (c) {
          var el = svgEl('path', { d: wedge(binLo(c[0]), binHi(c[0]), Math.max(6 * c[1], -90), Math.min(6 * c[1] + 6, 90)), 'class': 'sc-cell' });
          svg.appendChild(el);
          items.push({ cell: c, el: el });
        });
      }
      var fig = make('figure', 'bbc-fig sc-fig');
      fig.setAttribute('role', 'img');
      fig.setAttribute('aria-label', window.StatcastMap.summary(d));
      fig.appendChild(svg);
      wrap.appendChild(fig);

      var okey = make('div', 'sc-okeybox'), keyBox = make('div', 'sc-okey'), btns = {};
      keyBox.setAttribute('role', 'group');
      keyBox.setAttribute('aria-label', 'Show or hide each result');
      var live = make('p', 'sc-live');
      live.setAttribute('role', 'status');
      live.setAttribute('aria-live', 'polite');
      var all = make('button', 'sc-chip sc-all', 'Show all');
      all.type = 'button';
      all.hidden = true;

      function cellCount(c) { var t = 0; ORDER.forEach(function (k, i) { if (sel[k]) { t += c[2 + i]; } }); return t; }
      function apply() {
        var off = 0, shown = 0;
        ORDER.forEach(function (k) { if (btns[k]) { btns[k].setAttribute('aria-pressed', sel[k] ? 'true' : 'false'); if (!sel[k]) { off += 1; } } });
        if (dots) {
          items.forEach(function (x) {
            var on = sel[x.o];
            x.el.setAttribute('class', x.el.getAttribute('class').replace(/ off\b/, '') + (on ? '' : ' off'));
            if (on) { x.el.setAttribute('data-tip', x.tip); shown += 1; } else { x.el.removeAttribute('data-tip'); }
          });
        } else {
          maxCell = 1;
          items.forEach(function (x) { maxCell = Math.max(maxCell, cellCount(x.cell)); });
          items.forEach(function (x) {
            var k = cellCount(x.cell);
            shown += k;
            x.el.style.setProperty('fill-opacity', k ? (0.12 + 0.7 * Math.sqrt(k / maxCell)).toFixed(2) : '0');
            if (k) {
              var parts = ORDER.filter(function (o, i) { return sel[o] && x.cell[2 + i]; }).map(function (o) { return x.cell[2 + ORDER.indexOf(o)] + ' ' + PLURAL[o]; });
              x.el.setAttribute('data-tip', 'In this stretch of exit velocity and angle: ' + parts.join(', ') + '.');
            } else { x.el.removeAttribute('data-tip'); }
          });
        }
        all.hidden = off === 0;
        live.textContent = off === 0 ? '' : 'Showing ' + shown + ' of ' + n + ' balls.';
      }
      ORDER.forEach(function (k) {
        if (!S.tally[k]) { return; }
        sel[k] = true;
        var b = make('button', 'sc-chip');
        b.type = 'button';
        b.setAttribute('aria-pressed', 'true');
        b.setAttribute('data-o', k);
        var sw = svgEl('svg', { viewBox: '0 0 10 10', width: 10, height: 10, 'aria-hidden': 'true', 'class': 'sc-sw' });
        sw.appendChild(svgEl('circle', { cx: 5, cy: 5, r: 4, 'class': 'o-' + k }));
        b.appendChild(sw);
        b.appendChild(make('span', 'sc-chip-name', k === 'f' ? 'sac fly' : NAMES[k]));
        b.appendChild(make('span', 'sc-chip-n', String(S.tally[k])));
        b.title = S.tally[k] + ' ' + PLURAL[k] + (pit ? ' allowed' : '') + '. Press to hide or show them.';
        b.addEventListener('click', function () { sel[k] = !sel[k]; apply(); });
        btns[k] = b;
        keyBox.appendChild(b);
      });
      all.addEventListener('click', function () {
        ORDER.forEach(function (k) { if (btns[k]) { sel[k] = true; } });
        var first = keyBox.querySelector('.sc-chip[data-o]');
        if (first && document.activeElement === all) { first.focus(); }       /* the button being pressed is about to be hidden: keep the focus in the key */
        apply();
      });
      keyBox.appendChild(all);
      okey.appendChild(keyBox);
      okey.appendChild(live);
      wrap.okey = okey;

      /* the class key: his share as a bar, a tick at the league's, one scale for all six */
      var top = 0.1;
      S.classes.forEach(function (c) { top = Math.max(top, c.share, c.lg || 0); });
      top = Math.ceil(top * 10) / 10;
      var ck = make('ul', 'sc-ckey');
      ck.setAttribute('aria-label', 'What the background colours mean, his share of balls in each and the league\u2019s');
      S.classes.forEach(function (c, k) {
        var li = make('li', 'sc-ci');
        var sw = make('span', 'sc-cs sc-c' + k);
        sw.setAttribute('aria-hidden', 'true');
        var bar = make('span', 'sc-bar');
        bar.setAttribute('aria-hidden', 'true');
        var fill = make('span', 'sc-fill sc-c' + k);
        fill.style.width = (100 * c.share / top).toFixed(1) + '%';
        bar.appendChild(fill);
        if (c.lg !== null && c.lg !== undefined) {
          var tick = make('span', 'sc-lgtick');
          tick.style.left = (100 * c.lg / top).toFixed(1) + '%';
          bar.appendChild(tick);
        }
        li.appendChild(sw);
        li.appendChild(make('span', 'sc-cn', c.name));
        li.appendChild(bar);
        li.appendChild(make('span', 'sc-cv', pct(c.share)));
        if (c.lg !== null && c.lg !== undefined) { li.appendChild(make('span', 'bbc-sr', 'league ' + pct(c.lg))); }
        li.setAttribute('data-tip', c.name + ': ' + c.desc + '. ' + pct(c.share) + ' of ' + (pit ? 'the balls he allowed' : 'his balls') +
          (c.lg !== null && c.lg !== undefined ? ', the league ' + pct(c.lg) + '.' : '.'));
        ck.appendChild(li);
      });
      wrap.ckey = ck;
      apply();
      return wrap;
    }
  };
})();

/* the tab bar scrolls inside itself when it is wider than the page: once, on load, bring the current tab (Statcast) to the middle of the bar, without moving the page */
(function () {
  'use strict';
  var bar = document.querySelector('.tab-bar-scroll'), cur = bar && bar.querySelector('.tab.active');
  if (!bar || !cur) { return; }
  if (bar.scrollWidth <= bar.clientWidth) { return; }          /* nothing to scroll: it all fits */
  var b = bar.getBoundingClientRect(), t = cur.getBoundingClientRect();
  bar.scrollLeft += (t.left - b.left) - (bar.clientWidth - t.width) / 2;          /* once, from where the tab is now: centred where it can be, never reset by a resize */
}());
