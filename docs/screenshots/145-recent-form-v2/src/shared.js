/* Recent form v2 mockup: plain SVG + JS, no libraries. DATA comes from the real route (data/recent_form.py) on a snapshot copy. */
const MODE = document.body.dataset.mode;          /* menu | select | combo */
const GROUPS = [['Results', ['woba', 'ops']], ['Contact quality', ['xwoba']], ['Discipline', ['k_pct', 'bb_pct']]];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const SVGNS = 'http://www.w3.org/2000/svg';
let uid = 0;

function h(tag, attrs, kids) {
  const e = document.createElement(tag);
  Object.keys(attrs || {}).forEach(k => { if (k === 'text') e.textContent = attrs[k]; else if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]); });
  (kids || []).forEach(c => e.appendChild(c));
  return e;
}
function s(tag, attrs) {
  const e = document.createElementNS(SVGNS, tag);
  Object.keys(attrs || {}).forEach(k => { if (k === 'text') e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]); });
  return e;
}
const fmt = (j, v) => v == null ? '\u2013' : j.format === 'pct' ? v.toFixed(1) + '%' : (v < 1 ? v.toFixed(3).replace(/^0/, '') : v.toFixed(3));
const ms = d => { const p = d.split('-').map(Number); return Date.UTC(p[0], p[1] - 1, p[2]); };
const dord = d => { const p = d.split('-').map(Number), n = p[2], sf = (n % 10 === 1 && n !== 11) ? 'st' : (n % 10 === 2 && n !== 12) ? 'nd' : (n % 10 === 3 && n !== 13) ? 'rd' : 'th'; return MONTHS[p[1] - 1] + ' ' + n + sf; };
const XLAB = document.body.dataset.xlabels !== '0';
const dlong = d => { const p = d.split('-').map(Number); return MONTHS[p[1] - 1] + ' ' + p[2] + ', ' + p[0]; };

function niceTicks(lo, hi, pct) {
  const raw = (hi - lo) / 4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 5, 10].map(m => m * mag).find(x => x >= raw - 1e-12);
  const out = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(6));
  return { ticks: out, step };
}
function tickLabel(j, v, step) {
  if (j.format === 'pct') return step >= 1 ? v.toFixed(0) + '%' : v.toFixed(1) + '%';
  return fmt(j, v);
}
function verdictWord(j) { return j.form === 'hot' ? 'Running hot' : j.form === 'cold' ? 'Running cold' : j.form === 'steady' ? 'Steady' : j.form_text; }
function formClass(j) { return j.form === 'hot' ? 'rf-good' : j.form === 'cold' ? 'rf-bad' : ''; }

class Panel {
  constructor(el) {
    this.el = el; this.id = ++uid; this.key = el.dataset.case;
    this.D = DATA[this.key]; this.w = 100; this.stat = el.dataset.stat || 'woba';
    this.state = el.dataset.state || 'ok'; this.noteOpen = el.dataset.note === '1'; this.pop = null;
    this.build();
    this.draw();
    if (el.dataset.state !== 'loading') this.ro = new ResizeObserver(() => this.drawChart());
  }
  get j() { return this.D.series[this.w + ':' + this.stat]; }
  label(k) { return this.D.stats.find(x => x.key === k).label; }

  /* ---------- title: "<N> PA Rolling <Statistic>" ---------- */
  build() {
    const el = this.el; el.textContent = '';
    this.title = h('span', { 'class': 'rf-title', id: 'rf-t' + this.id });
    this.winCtl = this.makeCtl('window'); this.statCtl = this.makeCtl('stat');
    this.unitEl = h('span', { 'class': 'rf-fixed', text: (this.D.unit === 'PA' ? 'PAs' : 'BF') + ' Rolling' });
    this.title.append(this.winCtl, this.unitEl, this.statCtl);
    this.info = h('button', { type: 'button', 'class': 'rf-info', 'aria-expanded': 'false', 'aria-controls': 'rf-n' + this.id, 'aria-label': 'What does this mean?', text: '?' });
    this.info.onclick = () => { this.noteOpen = !this.noteOpen; this.drawNote(); };
    const hd = h('h2', {}, [this.title, this.info]);
    this.body = h('div', { 'aria-live': 'polite' });
    this.note = h('p', { 'class': 'rf-note', id: 'rf-n' + this.id });
    el.append(hd, this.body, this.note);
    if (MODE === 'combo') this.buildCombo();
    document.addEventListener('pointerdown', ev => { if (this.pop && !this.pop.contains(ev.target) && !this.title.contains(ev.target)) this.closePop(false); });
  }
  makeCtl(kind) {
    const isW = kind === 'window';
    if (MODE === 'select') {
      const sel = h('select', { 'class': 'rf-sel' + (isW ? ' rf-n' : ''), 'aria-label': isW ? 'Rolling window (' + this.D.unit_name + ')' : 'Statistic' });
      if (isW) { [25, 50, 100, 200].forEach(w => sel.appendChild(h('option', { value: w, text: String(w) }))); }
      else GROUPS.forEach(g => {
        const ks = g[1].filter(k => this.D.stats.some(x => x.key === k)); if (!ks.length) return;
        const og = h('optgroup', { label: g[0] });
        ks.forEach(k => og.appendChild(h('option', { value: k, text: this.label(k), title: this.D.stats.find(x => x.key === k).tip })));
        sel.appendChild(og);
      });
      sel.value = isW ? this.w : this.stat;
      sel.onchange = () => this.choose(kind, isW ? +sel.value : sel.value);
      return sel;
    }
    const b = h('button', { type: 'button', 'class': 'rf-val' + (isW ? ' rf-n' : ''), 'aria-expanded': 'false', 'aria-haspopup': MODE === 'combo' ? 'dialog' : 'menu',
      'aria-label': (isW ? 'Window: ' : 'Statistic: ') + '', 'data-kind': kind });
    b.onclick = () => this.togglePop(kind, b);
    return b;
  }
  syncCtl() {
    if (MODE === 'select') {
      this.winCtl.value = this.w; this.statCtl.value = this.stat;
      [this.winCtl, this.statCtl].forEach(sel => { /* size to the shown text so it reads inline */
        const t = sel.options[sel.selectedIndex].text, c = syncCtl.cv || (syncCtl.cv = document.createElement('canvas').getContext('2d'));
        c.font = getComputedStyle(sel).font; sel.style.width = Math.ceil(c.measureText(t).width) + 20 + 'px';
      });
      return;
    }
    this.winCtl.textContent = String(this.w);
    this.winCtl.setAttribute('aria-label', 'Window: ' + this.w + ' ' + this.D.unit_name + '. Change');
    this.statCtl.textContent = this.label(this.stat);
    this.statCtl.setAttribute('aria-label', 'Statistic: ' + this.label(this.stat) + '. Change');
    this.statCtl.title = this.D.stats.find(x => x.key === this.stat).tip;
    this.winCtl.title = this.D.unit + ' = ' + this.D.unit_name;
  }
  choose(kind, v) {
    if (kind === 'window') this.w = v; else this.stat = v;
    this.syncCtl(); this.draw(true);
  }

  /* ---------- option 1: popover menu under the clicked value ---------- */
  togglePop(kind, btn) {
    if (MODE === 'combo') return this.toggleCombo(kind, btn);
    if (this.pop && this.pop.dataset.kind === kind) return this.closePop(true);
    this.closePop(false);
    const isW = kind === 'window';
    const pop = h('div', { 'class': 'rf-pop', role: 'menu', 'data-kind': kind, 'aria-label': isW ? 'Rolling window' : 'Statistic' });
    const add = (parent, val, text, tip) => {
      const on = isW ? val === this.w : val === this.stat;
      const it = h('button', { type: 'button', 'class': 'rf-item', role: 'menuitemradio', 'aria-checked': String(on), tabindex: on ? '0' : '-1', title: tip || null, text });
      it.onclick = () => { this.choose(kind, val); this.closePop(true); };
      parent.appendChild(it);
    };
    if (isW) [25, 50, 100, 200].forEach(w => add(pop, w, w + ' ' + this.D.unit));
    else GROUPS.forEach((g, gi) => {
      const ks = g[1].filter(k => this.D.stats.some(x => x.key === k)); if (!ks.length) return;
      const gid = 'rf-g' + this.id + gi;
      pop.appendChild(h('div', { 'class': 'rf-grp', id: gid, role: 'presentation', text: g[0] }));
      ks.forEach(k => add(pop, k, this.label(k), this.D.stats.find(x => x.key === k).tip));
    });
    this.placePop(pop, btn);
    pop.onkeydown = ev => {
      const items = [...pop.querySelectorAll('.rf-item')], i = items.indexOf(document.activeElement);
      const go = n => { ev.preventDefault(); items.forEach(x => x.tabIndex = -1); items[n].tabIndex = 0; items[n].focus(); };
      if (ev.key === 'ArrowDown') go((i + 1) % items.length);
      else if (ev.key === 'ArrowUp') go((i - 1 + items.length) % items.length);
      else if (ev.key === 'Home') go(0);
      else if (ev.key === 'End') go(items.length - 1);
      else if (ev.key === 'Escape') { ev.preventDefault(); this.closePop(true); }
      else if (ev.key === 'Tab') this.closePop(false);
    };
    (pop.querySelector('[aria-checked=true]') || pop.querySelector('.rf-item')).focus();
  }
  placePop(pop, btn) {
    this.el.appendChild(pop); this.pop = pop; this.opener = btn;
    btn.setAttribute('aria-expanded', 'true');
    const pr = this.el.getBoundingClientRect(), br = btn.getBoundingClientRect();
    let left = br.left - pr.left; const maxL = pr.width - pop.offsetWidth - 8;
    pop.style.left = Math.max(8, Math.min(left, maxL)) + 'px';
    pop.style.top = (br.bottom - pr.top + 4) + 'px';
  }
  closePop(refocus) {
    if (!this.pop) return;
    const op = this.opener;
    if (MODE === 'combo') this.pop.hidden = true; else this.pop.remove();
    [this.winCtl, this.statCtl].forEach(b => b.setAttribute && b.setAttribute('aria-expanded', 'false'));
    this.pop = null; if (refocus && op) op.focus();
  }

  /* ---------- option 3: one popover, two columns ---------- */
  buildCombo() {
    const pop = h('div', { 'class': 'rf-pop rf-pop2', role: 'dialog', 'aria-label': 'Rolling window and statistic', hidden: '' });
    const fw = h('fieldset', {}, [h('legend', { text: 'Window' })]);
    [25, 50, 100, 200].forEach(w => fw.appendChild(h('label', {}, [h('input', { type: 'radio', name: 'w' + this.id, value: w }), h('span', { text: w + ' ' + this.D.unit })])));
    const fs = h('fieldset', {}, [h('legend', { text: 'Statistic' })]);
    GROUPS.forEach(g => {
      const ks = g[1].filter(k => this.D.stats.some(x => x.key === k)); if (!ks.length) return;
      fs.appendChild(h('div', { 'class': 'rf-sub', text: g[0] }));
      ks.forEach(k => fs.appendChild(h('label', { title: this.D.stats.find(x => x.key === k).tip }, [h('input', { type: 'radio', name: 's' + this.id, value: k }), h('span', { text: this.label(k) })])));
    });
    const done = h('button', { type: 'button', 'class': 'rf-done', text: 'Done' });
    done.onclick = () => this.closePop(true);
    pop.append(fw, fs, done);
    pop.addEventListener('change', ev => { const t = ev.target; this.choose(t.name[0] === 'w' ? 'window' : 'stat', t.name[0] === 'w' ? +t.value : t.value); });
    pop.onkeydown = ev => { if (ev.key === 'Escape') { ev.preventDefault(); this.closePop(true); } };
    pop.addEventListener('focusout', ev => { if (this.pop && ev.relatedTarget && !pop.contains(ev.relatedTarget) && !this.title.contains(ev.relatedTarget)) this.closePop(false); });
    this.el.appendChild(pop); this.combo = pop;
  }
  toggleCombo(kind, btn) {
    if (this.pop && this.opener === btn) return this.closePop(true);
    const pop = this.combo; pop.hidden = false; this.pop = pop;
    pop.querySelectorAll('input').forEach(i => { i.checked = i.name[0] === 'w' ? +i.value === this.w : i.value === this.stat; });
    this.opener = btn; this.winCtl.setAttribute('aria-expanded', 'true'); this.statCtl.setAttribute('aria-expanded', 'true');
    const pr = this.el.getBoundingClientRect(), br = btn.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(br.left - pr.left, pr.width - pop.offsetWidth - 8)) + 'px';
    pop.style.top = (br.bottom - pr.top + 4) + 'px';
    pop.querySelector('input:checked' + (kind === 'window' ? '[name^=w]' : '[name^=s]')).focus();
  }

  /* ---------- body ---------- */
  draw(inPlace) {
    this.syncCtl(); this.drawBody(); this.drawNote();
    if (this.ro && !this.roOn) { this.ro.observe(this.body); this.roOn = true; }
  }
  drawNote() {
    const j = this.j, st = this.D.stats.find(x => x.key === this.stat);
    this.note.textContent = st.tip + ' ' + j.form_note; this.note.hidden = !this.noteOpen;
    this.info.setAttribute('aria-expanded', String(this.noteOpen));
  }
  drawBody() {
    const j = this.j, b = this.body; b.textContent = ''; this.chartBox = null;
    if (this.state === 'loading') { this.el.setAttribute('aria-busy', 'true'); b.append(h('div', { 'class': 'rf-skel' })); return; }
    this.el.removeAttribute('aria-busy');
    if (this.state === 'error') {
      const p = h('p', { 'class': 'rf-state', role: 'alert', text: 'Recent form could not be loaded.' });
      const r = h('button', { type: 'button', 'class': 'rf-retry', text: 'Try again' });
      r.onclick = () => { this.state = 'loading'; this.drawBody(); setTimeout(() => { this.state = 'ok'; this.drawBody(); this.drawChart(); r.isConnected || this.title.querySelector('button, select').focus(); }, 700); };
      p.appendChild(r); b.appendChild(p); return;
    }
    const lg = j.league != null ? [h('span', { text: 'Lg avg ' }), h('span', { 'class': 'rf-num', text: fmt(j, j.league) })] : [];
    if (!j.enough) {
      b.append(h('p', { 'class': 'rf-sum' }, [h('b', { text: fmt(j, j.season_value) }), h('span', { text: 'season' }), ...(lg.length ? [h('span', { 'class': 'rf-dim', text: '\u00b7' }), ...lg] : [])]));
      b.append(h('p', { 'class': 'rf-state', text: j.label + ' so far. A trend needs ' + this.w + '; try a shorter window.' }));
      return;
    }
    const cls = formClass(j);
    const sum = h('p', { 'class': 'rf-sum' }, [h('b', { 'class': cls, text: fmt(j, j.current) }), h('span', { 'class': 'rf-dim', text: 'now' }),
      h('span', { 'class': 'rf-dim', text: '\u00b7' }), h('span', { 'class': 'rf-num', text: fmt(j, j.season_value) }), h('span', { 'class': 'rf-dim', text: 'season' }),
      h('span', { 'class': 'rf-dim', text: '\u00b7' }), h('span', { 'class': cls, title: (j.form_text || '') + ' ' + j.form_note, text: verdictWord(j) })]);
    b.append(sum);
    this.chartBox = h('div', { 'class': 'rf-chart', tabindex: '0', role: 'slider', 'aria-orientation': 'horizontal' });
    b.append(this.chartBox);
    b.append(h('p', { 'class': 'rf-hint', text: 'Hover, tap, or use \u2190 \u2192 to read a point. Esc hides it.' }));
    this.drawChart();
  }

  /* ---------- chart ---------- */
  drawChart() {
    const box = this.chartBox; if (!box || this.state !== 'ok') return;
    const j = this.j, pts = j.points; if (!pts.length) return;
    const W = Math.max(260, Math.floor(box.clientWidth || this.body.clientWidth)), narrow = W < 460, H = narrow ? 190 : 230;
    const L = narrow ? 50 : 58, R = narrow ? 50 : 54, T = 8, B = XLAB ? 24 : 8, pw = W - L - R, ph = H - T - B;
    const vals = pts.map(p => p.v).concat(j.league != null ? [j.league] : []);
    let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * 0.1 || 0.01; lo -= pad; hi += pad;
    const nt = niceTicks(lo, hi); const y = v => T + ph * (1 - (v - lo) / (hi - lo));
    const t0 = ms(pts[0].d), t1 = ms(pts[pts.length - 1].d), span = Math.max(1, t1 - t0);
    const x = p => L + pw * (ms(p.d) - t0) / span;
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, 'aria-hidden': 'true' });
    nt.ticks.forEach(v => { svg.append(s('line', { 'class': 'rf-grid', x1: L, x2: W - R, y1: y(v), y2: y(v) }), s('text', { x: L - 9, y: y(v) + 3.5, 'text-anchor': 'end', text: tickLabel(j, v, nt.step) })); });
    svg.append(s('path', { 'class': 'rf-axis', d: `M${L - 4} ${T} H${L} V${T + ph} H${L - 4}` }));        /* thin bracket-style axis */
    svg.append(s('text', { 'class': 'rf-axtitle', transform: `translate(8 ${T + ph / 2}) rotate(-90)`, 'text-anchor': 'middle', text: this.label(this.stat) }));
    /* line colour: warm red for better-than-league (for the player), fading to grey toward and below the league level; direction follows the stat */
    const ref = j.league != null ? j.league : j.season_value, dir = j.higher_is_better ? 1 : -1, grad = s('linearGradient', { id: 'g' + this.id + 'x', gradientUnits: 'userSpaceOnUse', x1: 0, x2: 0, y1: T, y2: T + ph });
    for (let k = 0; k <= 12; k++) { const v = hi - (hi - lo) * k / 12, g = Math.max(0, Math.min(1, dir * (v - ref) / ((hi - lo) * 0.45))), m = Math.round(g * 100);
      grad.append(s('stop', { offset: k / 12, 'stop-color': `color-mix(in srgb, #ee5a67 ${m}%, #9a9aae)` })); }
    svg.append(s('defs')); svg.lastChild.append(grad);
    /* x axis: month starts, thinned so labels never collide */
    const d0 = new Date(t0), ticks = []; let cur = Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth() + 1, 1);
    while (cur <= t1) { ticks.push(cur); const c = new Date(cur); cur = Date.UTC(c.getUTCFullYear(), c.getUTCMonth() + 1, 1); }
    let last = -99;
    if (ticks.length < 2) ticks.unshift(t0);
    if (XLAB) ticks.forEach(t => { const px = L + pw * (t - t0) / span; if (px - last < 52 || px > W - R - 14) return; last = px; const d = new Date(t);
      svg.append(s('text', { x: px, y: H - 6, 'text-anchor': 'middle', text: MONTHS[d.getUTCMonth()] + ' ' + d.getUTCDate() })); });
    if (j.league != null) {
      const ly = y(j.league);
      svg.append(s('line', { 'class': 'rf-lg', x1: L, x2: W - R + 4, y1: ly, y2: ly }),
        s('text', { 'class': 'rf-lglab', x: W - R + 7, y: ly - 1, text: 'Lg avg' }), s('text', { 'class': 'rf-lglab', x: W - R + 7, y: ly + 10, text: fmt(j, j.league) }));
    }
    svg.append(s('path', { 'class': 'rf-line', stroke: `url(#g${this.id}x)`, d: pts.map((p, i) => (i ? 'L' : 'M') + x(p).toFixed(1) + ' ' + y(p.v).toFixed(1)).join('') }));
    const lp = pts[pts.length - 1], cls = formClass(j);
    svg.append(s('circle', { cx: x(lp), cy: y(lp.v), r: 3.5, fill: 'var(--text)' }));
    const guide = s('line', { 'class': 'rf-guide', y1: T, y2: T + ph, visibility: 'hidden' }), hd = s('circle', { 'class': 'rf-hdot', r: 4.5, visibility: 'hidden' });
    svg.append(guide, hd);
    const tip = h('div', { 'class': 'rf-tip', hidden: '', 'aria-hidden': 'true' });
    box.textContent = ''; box.append(svg, tip);
    const name = this.label(this.stat), unit = this.D.unit;
    box.setAttribute('aria-label', name + ' over the last ' + this.w + ' ' + unit + ', by date. Left and right arrow keys move between points; Escape hides the readout.');
    box.setAttribute('aria-valuemin', '0'); box.setAttribute('aria-valuemax', String(pts.length - 1));
    const text = p => `${dlong(p.d)}: ${name} ${fmt(j, p.v)}, ${unit} ${Math.max(1, p.pa - this.w + 1)} to ${p.pa}`;
    let idx = this.idx != null && this.idx < pts.length ? this.idx : pts.length - 1, shown = false, pinned = false;
    box.setAttribute('aria-valuenow', String(idx)); box.setAttribute('aria-valuetext', text(pts[idx]));
    const show = i => {
      idx = Math.max(0, Math.min(pts.length - 1, i)); this.idx = idx; const p = pts[idx], px = x(p);
      guide.setAttribute('x1', px); guide.setAttribute('x2', px); guide.setAttribute('visibility', 'visible');
      hd.setAttribute('cx', px); hd.setAttribute('cy', y(p.v)); hd.setAttribute('visibility', 'visible');
      tip.hidden = false; tip.textContent = '';
      tip.append(h('div', { 'class': 't-m', text: name + ': ' + fmt(j, p.v) }), h('div', { 'class': 't-m', text: 'Last ' + (unit === 'PA' ? 'PA' : 'BF') + ': ' + dord(p.d) }), h('div', { 'class': 't-d', text: unit + ' ' + Math.max(1, p.pa - this.w + 1) + '\u2013' + p.pa }));
      const tw = tip.offsetWidth; tip.style.left = Math.max(0, px + 12 + tw > W ? px - 12 - tw : px + 12) + 'px';
      box.setAttribute('aria-valuenow', String(idx)); box.setAttribute('aria-valuetext', text(p)); shown = true;
    };
    const hide = () => { guide.setAttribute('visibility', 'hidden'); hd.setAttribute('visibility', 'hidden'); tip.hidden = true; shown = false; pinned = false; };
    const nearest = ev => { const r = svg.getBoundingClientRect(), px = (ev.clientX - r.left) * (W / r.width); let b = 0, bd = 1e9;
      pts.forEach((p, i) => { const d = Math.abs(x(p) - px); if (d < bd) { bd = d; b = i; } }); return b; };
    let down = false;
    box.onpointermove = ev => { if (ev.pointerType === 'mouse' ? !pinned : down) show(nearest(ev)); };
    box.onpointerleave = ev => { if (ev.pointerType === 'mouse' && !pinned) hide(); };
    box.onpointerdown = ev => { down = true; const i = nearest(ev); if (pinned && i === idx && ev.pointerType !== 'mouse') { hide(); return; } show(i); pinned = true; };
    box.onpointerup = box.onpointercancel = () => { down = false; };
    box.onkeydown = ev => {
      const k = ev.key;
      if (k === 'ArrowLeft' || k === 'ArrowDown') { ev.preventDefault(); show((shown ? idx : pts.length) - 1); }
      else if (k === 'ArrowRight' || k === 'ArrowUp') { ev.preventDefault(); show(shown ? idx + 1 : pts.length - 1); }
      else if (k === 'Home') { ev.preventDefault(); show(0); } else if (k === 'End') { ev.preventDefault(); show(pts.length - 1); }
      else if (k === 'Escape') { hide(); }
    };
    box.onfocus = () => { if (box.matches(':focus-visible')) show(idx); };
    box.onblur = () => { if (!pinned) hide(); };
    document.addEventListener('pointerdown', ev => { if (!box.contains(ev.target) && shown) hide(); }, { once: false });
    if (this.el.dataset.hover && !this.hoverDone) { this.hoverDone = true; show(Math.round((pts.length - 1) * +this.el.dataset.hover)); pinned = true; }
  }
}
function syncCtl() {}
document.querySelectorAll('[data-case]').forEach(el => { new Panel(el); });
