/* MOCKUP (#145): three radial versions of the batted-ball card's map, swapped in for the grid fingerprint by serve_radial.py.
 * Exit velocity is the radius (0 at the centre, 120 mph at the rim), launch angle the angle (up is in the air, 0 points away from the
 * batter, down is into the ground), the batter at the centre on the left, as on Baseball Savant's chart.
 *   R1  Savant-faithful: one dot per ball coloured by what it became, over the league's damage zones (one teal, stronger = more damage).
 *   R2  density: his balls binned on the contact model's own cells (5 mph by 6 degrees), shaded by his share against the league's.
 *   R3  hybrid: the damage zones, small see-through outcome dots, the densest half of his balls, the league's middle exit velocity.
 * The zones mean the same for a pitcher (the contact that does the most damage), so nothing flips colour; his chart is the balls he
 * allowed. ES5, textContent and setAttribute only, like the production script. */
(function () {
  'use strict';
  var V = (document.cookie.match(/(?:^|; )bbv=(R[123])/) || [])[1] || 'R1';
  var W = 250, H = 262, CX = 30, CY = 131, R = 122, MAXV = 120;
  var OUT = { s: 'single', d: 'double', t: 'triple', h: 'home run', o: 'out', f: 'sacrifice fly' };
  var ORDER = ['o', 'f', 's', 'd', 't', 'h'];          /* outs first, so the hits sit on top */

  function pt(v, a) { var r = R * Math.min(v, MAXV) / MAXV, t = a * Math.PI / 180; return [CX + r * Math.cos(t), CY - r * Math.sin(t)]; }
  function P(p) { return p[0].toFixed(1) + ' ' + p[1].toFixed(1); }
  function lo(e) { return e <= 8 ? 0 : 5 * e; }               /* the model's lowest bin holds every ball under 45 mph */
  function hi(e) { return Math.min(5 * e + 5, MAXV); }
  function a0(j) { return Math.max(6 * j, -90); }
  function a1(j) { return Math.min(6 * j + 6, 90); }
  function cellPath(e, j) {
    var r0 = lo(e), r1 = hi(e), b0 = a0(j), b1 = a1(j), rr1 = R * r1 / MAXV, rr0 = R * r0 / MAXV;
    var s = 'M' + P(pt(r0, b0)) + 'L' + P(pt(r1, b0)) + 'A' + rr1.toFixed(1) + ' ' + rr1.toFixed(1) + ' 0 0 0 ' + P(pt(r1, b1));
    s += r0 > 0 ? 'L' + P(pt(r0, b1)) + 'A' + rr0.toFixed(1) + ' ' + rr0.toFixed(1) + ' 0 0 1 ' + P(pt(r0, b0)) + 'Z' : 'L' + P(pt(0, 0)) + 'Z';
    return s;
  }
  function outline(cells) {                                   /* the outer edge of a set of polar cells */
    var has = {}, d = [];
    cells.forEach(function (c) { has[c[0] + ',' + c[1]] = true; });
    cells.forEach(function (c) {
      var e = c[0], j = c[1], r0 = lo(e), r1 = hi(e), b0 = a0(j), b1 = a1(j), rr1 = R * r1 / MAXV, rr0 = R * r0 / MAXV;
      if (!has[e + ',' + (j - 1)]) { d.push('M' + P(pt(r0, b0)) + 'L' + P(pt(r1, b0))); }
      if (!has[e + ',' + (j + 1)]) { d.push('M' + P(pt(r0, b1)) + 'L' + P(pt(r1, b1))); }
      if (!has[(e + 1) + ',' + j]) { d.push('M' + P(pt(r1, b0)) + 'A' + rr1.toFixed(1) + ' ' + rr1.toFixed(1) + ' 0 0 0 ' + P(pt(r1, b1))); }
      if (r0 > 0 && !has[(e - 1) + ',' + j]) { d.push('M' + P(pt(r0, b0)) + 'A' + rr0.toFixed(1) + ' ' + rr0.toFixed(1) + ' 0 0 0 ' + P(pt(r0, b1))); }
    });
    return d.join('');
  }
  function range(e, j) {
    var ev = e <= 8 ? 'under 45 mph' : (e >= 23 ? '115+ mph' : (5 * e) + ' to ' + (5 * e + 5) + ' mph');
    return ev + ', ' + a0(j) + ' to ' + a1(j) + ' degrees';
  }
  function pct(x) { return (100 * x).toFixed(1) + '%'; }

  /* the league's damage on a 0-1 scale: 0 at or below the league's average ball, 1 at the top twentieth of zones, so only contact
     that does more than an average ball's damage is shaded, and the strongest teal is where the damage is */
  function damage(zones) {
    var n = 0, sum = 0, t = {};
    zones.forEach(function (z) { n += z[2]; sum += z[2] * z[3]; });
    var mean = sum / n, vs = zones.map(function (z) { return z[3]; }).sort(function (a, b) { return a - b; });
    var top = vs[Math.floor(0.95 * (vs.length - 1))];
    zones.forEach(function (z) { t[z[0] + ',' + z[1]] = Math.max(0, Math.min(1, (z[3] - mean) / Math.max(top - mean, 1))); });
    return t;
  }

  function frame(svgEl, svg) {
    svg.appendChild(svgEl('path', { d: 'M' + CX + ' ' + (CY - R) + 'A' + R + ' ' + R + ' 0 0 1 ' + CX + ' ' + (CY + R) + 'Z', 'class': 'rad-disc' }));
  }
  function guides(svgEl, svg, d) {
    [0, 45].forEach(function (a) { svg.appendChild(svgEl('line', { x1: CX, y1: CY, x2: pt(MAXV, a)[0].toFixed(1), y2: pt(MAXV, a)[1].toFixed(1), 'class': 'rad-guide' })); });
    svg.appendChild(svgEl('path', { d: 'M' + (CX - 7) + ' ' + (CY - 5) + 'h5l2 5-2 5h-5z', 'class': 'rad-plate' }));      /* home plate: the batter */
    var w = [['in the air', CX + 4, CY - R + 4, 'start'], ['on the ground', CX + 4, CY + R - 1, 'start'], ['120 mph', pt(MAXV, 0)[0] + 3, CY + 3, 'start']];
    w.forEach(function (x) { var t = svgEl('text', { x: x[1].toFixed(1), y: x[2].toFixed(1), 'text-anchor': x[3], 'class': 'rad-word' }); t.textContent = x[0]; svg.appendChild(t); });
  }
  function zonesLayer(svgEl, svg, d, withTips) {
    var Z = d.radial, t = damage(Z.zones), pit = d.side === 'pitcher';
    Z.zones.forEach(function (z) {
      var p = svgEl('path', { d: cellPath(z[0], z[1]), 'class': 'rad-zone' });
      p.style.setProperty('--d', t[z[0] + ',' + z[1]].toFixed(3));
      if (withTips) { p.setAttribute('data-tip', range(z[0], z[1]) + ': ' + pct(z[2] / Z.lg_total) + ' of the league\u2019s balls, worth ' + (z[3] / 1000).toFixed(3) + ' wOBA each' + (pit ? ' to the hitter.' : '.')); }
      svg.appendChild(p);
    });
  }
  function dots(svgEl, svg, d, small) {
    var n = d.radial.balls.length, r = small ? 2.1 : (n <= 200 ? 3 : 2.2), pit = d.side === 'pitcher';
    var by = d.radial.balls.slice().sort(function (a, b) { return ORDER.indexOf(a[2]) - ORDER.indexOf(b[2]); });
    by.forEach(function (b) {
      var p = pt(b[0], b[1]);
      svg.appendChild(svgEl('circle', { cx: p[0].toFixed(1), cy: p[1].toFixed(1), r: r, 'class': 'rad-dot o-' + b[2] + (small || n > 200 ? ' many' : ''),
        'data-tip': OUT[b[2]].charAt(0).toUpperCase() + OUT[b[2]].slice(1) + (pit ? ' allowed' : '') + ': ' + b[0].toFixed(0) + ' mph at ' + b[1] + ' degrees, ' + b[3] + '.' }));
    });
  }
  function outcomeKey(svgEl, svg, d) {
    var y = 14, have = d.radial.tally;
    ['s', 'd', 't', 'h', 'o', 'f'].forEach(function (k) {
      if (!have[k]) { return; }
      svg.appendChild(svgEl('circle', { cx: 178, cy: y - 3.5, r: 3.5, 'class': 'rad-dot o-' + k }));
      var t = svgEl('text', { x: 185, y: y, 'class': 'rad-key' }); t.textContent = OUT[k] === 'sacrifice fly' ? 'sac fly' : OUT[k]; svg.appendChild(t);
      y += 13;
    });
  }

  function drawR2(svgEl, svg, d) {
    var Z = d.radial, lg = {}, mine = {}, nb = Z.balls.length;
    Z.zones.forEach(function (z) { lg[z[0] + ',' + z[1]] = z[2]; });
    Z.his_bins.forEach(function (c) { mine[c[0] + ',' + c[1]] = c[2]; });
    var cells = Z.league ? Z.zones.map(function (z) { return [z[0], z[1]]; }) : Z.his_bins.map(function (c) { return [c[0], c[1]]; });
    var top = Math.max.apply(null, Z.his_bins.map(function (c) { return c[2]; }).concat([1]));
    cells.forEach(function (c) {
      var k = c[0] + ',' + c[1], n = mine[k] || 0, p = svgEl('path', { d: cellPath(c[0], c[1]), 'class': 'rad-cell' }), tip = range(c[0], c[1]) + ': ';
      if (Z.league) {
        var ratio = (n / nb) / (lg[k] / Z.lg_total);
        if (n) { p.setAttribute('class', 'rad-cell ' + (ratio >= 1 ? 'more' : 'less')); p.style.setProperty('--m', Math.min(1, Math.abs(Math.log(ratio)) / Math.log(4)).toFixed(3)); }
        tip += n + (n === 1 ? ' of his balls' : ' of his balls').replace('his', d.side === 'pitcher' ? 'the' : 'his') + ' (' + pct(n / nb) + '); the league puts ' + pct(lg[k] / Z.lg_total) + ' here.';
      } else {
        p.setAttribute('class', 'rad-cell more');
        p.style.setProperty('--m', (n / top).toFixed(3));
        tip += n + ' balls (' + pct(n / nb) + ').';
      }
      p.setAttribute('data-tip', tip);
      svg.appendChild(p);
    });
    if (Z.lg_core.length) { svg.appendChild(svgEl('path', { d: outline(Z.lg_core), 'class': 'rad-lgcore' })); }
  }

  function key2(svgEl, svg, d) {
    if (!d.radial.league) { return; }
    var labels = [['less', 'rad-cell less', 1], ['as much', 'rad-cell', 0], ['more', 'rad-cell more', 1]];
    labels.forEach(function (l, i) {
      var r = svgEl('rect', { x: 176, y: 8 + 14 * i, width: 9, height: 9, 'class': l[1] });
      r.style.setProperty('--m', String(l[2]));
      svg.appendChild(r);
      var t = svgEl('text', { x: 189, y: 16 + 14 * i, 'class': 'rad-key' }); t.textContent = l[0] + (i === 2 ? ' than' : ''); svg.appendChild(t);
    });
    var t2 = svgEl('text', { x: 189, y: 16 + 14 * 3, 'class': 'rad-key' }); t2.textContent = 'the league'; svg.appendChild(t2);
  }

  window.BBRadial = {
    variant: V,
    has: function (d) { return !!(d.radial && d.radial.balls.length); },
    draw: function (d, svgEl) {
      var svg = svgEl('svg', { viewBox: '0 0 ' + W + ' ' + H, preserveAspectRatio: 'xMidYMid meet', 'aria-hidden': 'true', 'class': 'rad rad-' + V });
      var Z = d.radial;
      frame(svgEl, svg);
      if (V === 'R2') { drawR2(svgEl, svg, d); } else if (Z.league) { zonesLayer(svgEl, svg, d, true); }
      if (Z.barrel.length) { svg.appendChild(svgEl('path', { d: outline(Z.barrel), 'class': 'rad-brl' })); }
      guides(svgEl, svg, d);
      if (V === 'R3') {
        if (Z.lg_median) {
          var rr = R * Z.lg_median / MAXV;
          svg.appendChild(svgEl('path', { d: 'M' + CX + ' ' + (CY - rr).toFixed(1) + 'A' + rr.toFixed(1) + ' ' + rr.toFixed(1) + ' 0 0 1 ' + CX + ' ' + (CY + rr).toFixed(1),
            'class': 'rad-ring', 'data-tip': 'The league\u2019s middle exit velocity: ' + Z.lg_median.toFixed(0) + ' mph (' + (d.side === 'pitcher' ? 'his' : 'his') + ' ' + Z.his_median.toFixed(0) + ' mph).' }));
        }
        dots(svgEl, svg, d, true);
        if (Z.his_core.length) { svg.appendChild(svgEl('path', { d: outline(Z.his_core), 'class': 'rad-core' })); }
      } else if (V === 'R1') {
        dots(svgEl, svg, d, false);
      }
      if (V === 'R2') { key2(svgEl, svg, d); } else { outcomeKey(svgEl, svg, d); }
      if (Z.borrowed) { var b = svgEl('text', { x: W - 2, y: H - 2, 'text-anchor': 'end', 'class': 'rad-key' }); b.textContent = 'layout-only: ' + Z.borrowed + ' balls'; svg.appendChild(b); }
      return svg;
    },
    summary: function (d) {
      var Z = d.radial, pit = d.side === 'pitcher', n = Z.balls.length, t = Z.tally, names = { s: 'singles', d: 'doubles', t: 'triples', h: 'home runs', o: 'outs', f: 'sacrifice flies' };
      var parts = ['s', 'd', 't', 'h', 'o', 'f'].filter(function (k) { return t[k]; }).map(function (k) { return t[k] + ' ' + names[k]; });
      var s = 'Where ' + n + ' balls ' + (pit ? 'he allowed' : 'he hit') + ' landed, by exit velocity and launch angle: ' + parts.join(', ') + '.';
      if (Z.league && Z.lg_median) { s += ' Middle exit velocity ' + Z.his_median.toFixed(0) + ' mph, the league\u2019s ' + Z.lg_median.toFixed(0) + '.'; }
      return s;
    },
    legend: function (d) {
      var Z = d.radial, gold = Z.barrel.length ? ', gold barrels' : '';
      if (V === 'R2') {
        return Z.league ? 'Map: teal where ' + (d.side === 'pitcher' ? 'his balls allowed land' : 'he hits') + ' more often than the league, grey less, dashed the league\u2019s densest half' + gold + '.'
                        : 'Map: stronger teal where most of his balls land.';
      }
      var zones = Z.league ? ', stronger teal is the contact that does the most damage' : '';
      if (V === 'R3') { return 'Map: dots by result' + zones + ', solid line his densest half, the arc the league\u2019s middle exit velocity' + gold + '.'; }
      return 'Map: one dot per ball, coloured by result' + zones + gold + '.';
    }
  };
})();
