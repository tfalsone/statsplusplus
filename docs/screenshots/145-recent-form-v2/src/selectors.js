  /* ---------- title: "<N> PAs Rolling <Statistic>"; both values are controls in every style ---------- */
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
    document.addEventListener('pointerdown', ev => {
      if (this.pop && !this.pop.contains(ev.target) && !this.title.contains(ev.target)) this.closePop(false);
    });
  }
  makeCtl(kind) {
    const isW = kind === 'window';
    const b = h('button', { type: 'button', 'class': 'rf-val' + (isW ? ' rf-n' : ''), 'aria-expanded': 'false',
      'aria-haspopup': MODE === 'chips' ? 'dialog' : MODE === 'sentence' ? 'listbox' : 'true', 'data-kind': kind });
    b.onclick = () => this.togglePop(kind, b);
    return b;
  }
  syncCtl() {
    this.winCtl.textContent = String(this.w);
    this.winCtl.setAttribute('aria-label', 'Window: ' + this.w + ' ' + this.D.unit_name + '. Change');
    this.statCtl.textContent = this.label(this.stat);
    this.statCtl.setAttribute('aria-label', 'Statistic: ' + this.label(this.stat) + '. Change');
    this.statCtl.title = this.D.stats.find(x => x.key === this.stat).tip;
    this.winCtl.title = this.D.unit + ' = ' + this.D.unit_name;
  }
  choose(kind, v) {
    if (kind === 'window') this.w = v; else { this.stat = v; if (this.cmp === v) this.cmp = null; }
    this.syncCtl(); this.draw(true);
  }
  keys() { return this.D.stats.map(x => x.key); }
  groups() { return GROUPS.map(g => [g[0], g[1].filter(k => this.keys().includes(k))]).filter(g => g[1].length); }
  desc(k) {
    const j = this.D.series[this.w + ':' + k], pas = this.D.unit === 'PA' ? 'plate appearances' : 'batters faced';
    const base = { woba: 'How much each trip to the plate was worth, counting what happened.',
      xwoba: 'The same, but each ball in play is valued by how hard and at what angle it was hit.',
      ops: 'Getting on base plus power.', k_pct: 'Strikeouts per ' + (this.D.unit === 'PA' ? 'plate appearance' : 'batter faced') + '.',
      bb_pct: 'Walks per ' + (this.D.unit === 'PA' ? 'plate appearance' : 'batter faced') + '.' }[k];
    return base + (j ? (j.higher_is_better ? ' Higher is better.' : ' Lower is better.') : '');
  }
  valueOf(k) { const j = this.D.series[this.w + ':' + k]; return j ? fmt(j, j.enough ? j.current : j.season_value) : '\u2013'; }

  togglePop(kind, btn) {
    if (MODE === 'sentence') return this.openCombo(kind, btn);
    if (this.pop && this.opener === btn) return this.closePop(true);
    this.closePop(false);
    const sheet = MODE === 'chips' && this.el.clientWidth < 480;
    const pop = h('div', { 'class': 'rf-pop rf-m-' + MODE + (sheet ? ' rf-sheet' : ''), 'data-kind': kind });
    this.pop = pop; this.opener = btn; this.popKind = kind; this.sub = null;
    this.fill(pop, kind);
    if (sheet) { this.backdrop = h('div', { 'class': 'rf-backdrop' }); this.backdrop.onclick = () => this.closePop(true); document.body.append(this.backdrop); document.body.append(pop); }
    else this.el.appendChild(pop);
    btn.setAttribute('aria-expanded', 'true');
    if (!sheet) {
      const pr = this.el.getBoundingClientRect(), br = btn.getBoundingClientRect();
      pop.style.left = Math.max(8, Math.min(br.left - pr.left, pr.width - pop.offsetWidth - 8)) + 'px';
      pop.style.top = (br.bottom - pr.top + 4) + 'px';
    }
    this.focusFirst(pop, kind);
  }
  focusFirst(pop, kind) {
    const t = pop.querySelector('[data-focus' + (MODE === 'chips' ? '=' + kind : '') + ']') || pop.querySelector('[aria-checked=true],[aria-pressed=true]') || pop.querySelector('button,input');
    if (t) t.focus();
  }
  closePop(refocus) {
    if (!this.pop) return;
    const op = this.opener; this.pop.remove(); if (this.backdrop) { this.backdrop.remove(); this.backdrop = null; }
    this.winCtl.setAttribute('aria-expanded', 'false'); this.statCtl.setAttribute('aria-expanded', 'false');
    this.pop = null; if (refocus && op && op.isConnected) op.focus();
  }
  /* roving focus helper: arrows move across `items`, Home/End jump, Esc closes */
  rove(pop, sel) {
    pop.onkeydown = ev => {
      const items = [...pop.querySelectorAll(sel)], i = items.indexOf(document.activeElement);
      const go = n => { ev.preventDefault(); items.forEach(x => x.tabIndex = -1); items[n].tabIndex = 0; items[n].focus(); };
      if (i >= 0 && (ev.key === 'ArrowDown' || ev.key === 'ArrowRight')) go((i + 1) % items.length);
      else if (i >= 0 && (ev.key === 'ArrowUp' || ev.key === 'ArrowLeft')) go((i - 1 + items.length) % items.length);
      else if (ev.key === 'Home') go(0); else if (ev.key === 'End') go(items.length - 1);
      else if (ev.key === 'Escape') { ev.preventDefault(); if (this.sub) { this.sub = null; this.fill(pop, this.popKind); this.focusFirst(pop, this.popKind); } else this.closePop(true); }
      else if (ev.key === 'Tab' && MODE !== 'chips') this.closePop(false);
      else if (ev.key === 'Tab') { const f = [...pop.querySelectorAll('button,input')]; if (!f.length) return;
        if (ev.shiftKey && document.activeElement === f[0]) { ev.preventDefault(); f[f.length - 1].focus(); } else if (!ev.shiftKey && document.activeElement === f[f.length - 1]) { ev.preventDefault(); f[0].focus(); } }
    };
  }
  fill(pop, kind) {
    pop.textContent = '';
    ({ cards: this.fillCards, slider: this.fillSlider, chips: this.fillChips, compare: this.fillCompare }[MODE]).call(this, pop, kind);
  }
  /* a plain checked-list menu, shared by the slider and compare styles */
  menuList(pop, kind, extra) {
    const isW = kind === 'window'; pop.setAttribute('role', 'menu'); pop.setAttribute('aria-label', isW ? 'Rolling window' : 'Statistic');
    const add = (val, text, tip) => {
      const on = isW ? val === this.w : val === this.stat;
      const it = h('button', { type: 'button', 'class': 'rf-item', role: 'menuitemradio', 'aria-checked': String(on), tabindex: on ? '0' : '-1', title: tip || null, text });
      it.onclick = () => { this.choose(kind, val); this.closePop(true); }; pop.appendChild(it);
    };
    if (isW) [25, 50, 100, 200].forEach(w => add(w, w + ' ' + (this.D.unit === 'PA' ? 'PAs' : 'BF')));
    else this.groups().forEach(g => { pop.appendChild(h('div', { 'class': 'rf-grp', role: 'presentation', text: g[0] })); g[1].forEach(k => add(k, this.label(k), this.D.stats.find(x => x.key === k).tip)); });
    if (extra) extra();
    this.rove(pop, '.rf-item');
  }

  /* 1. rich cards: window = segmented strip, stat = cards that preview their own series */
  fillCards(pop, kind) {
    const isW = kind === 'window';
    if (isW) {
      pop.setAttribute('role', 'radiogroup'); pop.setAttribute('aria-label', 'Rolling window');
      const strip = h('div', { 'class': 'rf-strip' });
      [25, 50, 100, 200].forEach(w => { const on = w === this.w;
        const b = h('button', { type: 'button', role: 'radio', 'aria-checked': String(on), tabindex: on ? '0' : '-1', text: String(w) });
        b.onclick = () => { this.choose('window', w); this.closePop(true); }; strip.appendChild(b); });
      pop.append(strip, h('div', { 'class': 'rf-sub', text: this.D.unit_name + ' counted' }));
      this.rove(pop, '.rf-strip button'); return;
    }
    pop.setAttribute('role', 'radiogroup'); pop.setAttribute('aria-label', 'Statistic');
    this.groups().forEach(g => {
      pop.appendChild(h('div', { 'class': 'rf-grp', role: 'presentation', text: g[0] }));
      const grid = h('div', { 'class': 'rf-cards' });
      g[1].forEach(k => { const on = k === this.stat, j = this.D.series[this.w + ':' + k];
        const c = h('button', { type: 'button', 'class': 'rf-card', role: 'radio', 'aria-checked': String(on), tabindex: on ? '0' : '-1', title: this.D.stats.find(x => x.key === k).tip });
        c.append(h('span', { 'class': 'c-n', text: this.label(k) }), h('span', { 'class': 'c-v', text: this.valueOf(k) }), this.spark(j));
        c.onclick = () => { this.choose('stat', k); this.closePop(true); }; grid.appendChild(c); });
      pop.appendChild(grid);
    });
    this.rove(pop, '.rf-card');
  }
  spark(j) {
    const svg = s('svg', { viewBox: '0 0 96 26', width: 96, height: 26, 'aria-hidden': 'true' });
    if (!j || !j.points.length) return svg;
    const v = j.points.map(p => p.v), lo = Math.min(...v), hi = Math.max(...v) || 1, r = (hi - lo) || 1;
    svg.append(s('path', { d: v.map((x, i) => (i ? 'L' : 'M') + (2 + 92 * i / Math.max(1, v.length - 1)).toFixed(1) + ' ' + (3 + 20 * (1 - (x - lo) / r)).toFixed(1)).join(''), fill: 'none', stroke: 'var(--text)', 'stroke-width': 1.5 }));
    svg.append(s('circle', { cx: 94, cy: 3 + 20 * (1 - (v[v.length - 1] - lo) / r), r: 2.2, fill: 'var(--text)' }));
    return svg;
  }

  /* 2. slider for the window (live preview), grouped list for the stat */
  fillSlider(pop, kind) {
    if (kind !== 'window') return this.menuList(pop, kind);
    const W = [25, 50, 100, 200];
    pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', 'Rolling window');
    const out = h('div', { 'class': 'rf-readout', 'aria-live': 'polite' });
    const inp = h('input', { type: 'range', min: '0', max: '3', step: '1', value: String(W.indexOf(this.w)), 'aria-label': 'Window in ' + this.D.unit_name, 'data-focus': '' });
    const upd = () => { const w = W[+inp.value]; out.textContent = w + ' ' + this.D.unit_name; inp.setAttribute('aria-valuetext', w + ' ' + this.D.unit_name); inp.style.setProperty('--p', (+inp.value / 3 * 100) + '%'); };
    inp.oninput = () => { upd(); this.choose('window', W[+inp.value]); };
    const marks = h('div', { 'class': 'rf-marks' }); W.forEach((w, i) => marks.appendChild(h('span', { style: 'left:' + (i / 3 * 100) + '%', text: String(w) })));
    pop.append(out, h('div', { 'class': 'rf-track' }, [inp, marks]), h('div', { 'class': 'rf-sub', text: 'Drag to watch the line change' }));
    upd();
    pop.onkeydown = ev => { if (ev.key === 'Escape' || ev.key === 'Enter') { ev.preventDefault(); this.closePop(true); } };
  }

  /* 4. chip cloud: one sheet (bottom sheet on a phone) with window pills and stat pills */
  fillChips(pop, kind) {
    pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-modal', MODE === 'chips' && this.backdrop ? 'true' : 'false'); pop.setAttribute('aria-label', 'Rolling window and statistic');
    const hint = h('p', { 'class': 'rf-hintline', 'aria-live': 'polite', text: this.desc(this.stat) });
    const pill = (text, on, fn, hintText, focusKind) => { const b = h('button', { type: 'button', 'class': 'rf-pill', 'aria-pressed': String(on), text, 'data-focus': focusKind || null });
      b.onclick = fn; if (hintText) { b.onmouseenter = b.onfocus = () => { hint.textContent = hintText; }; } return b; };
    const rowW = h('div', { 'class': 'rf-pills', role: 'group', 'aria-label': 'Window' });
    [25, 50, 100, 200].forEach(w => rowW.appendChild(pill(w + ' ' + (this.D.unit === 'PA' ? 'PAs' : 'BF'), w === this.w, () => { this.choose('window', w); this.fill(pop, kind); pop.querySelector('[aria-pressed=true]').focus(); }, null, w === this.w ? 'window' : null)));
    pop.append(h('div', { 'class': 'rf-grp', text: 'Window' }), rowW);
    this.groups().forEach(g => { const row = h('div', { 'class': 'rf-pills', role: 'group', 'aria-label': g[0] });
      g[1].forEach(k => row.appendChild(pill(this.label(k), k === this.stat, () => { this.choose('stat', k); this.fill(pop, kind); pop.querySelector('[data-kind-s][aria-pressed=true]').focus(); }, this.desc(k), k === this.stat ? 'stat' : null)));
      row.querySelectorAll('.rf-pill').forEach(b => b.setAttribute('data-kind-s', ''));
      pop.append(h('div', { 'class': 'rf-grp', text: g[0] }), row); });
    const done = h('button', { type: 'button', 'class': 'rf-done', text: 'Done' }); done.onclick = () => this.closePop(true);
    pop.append(hint, done);
    pop.querySelectorAll('.rf-pill:not([data-kind-s])').forEach(b => b.removeAttribute('data-kind-s'));
    this.rove(pop, 'button');
    pop.onkeydown = (orig => ev => { if (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight' || ev.key === 'ArrowUp' || ev.key === 'ArrowDown') return; orig(ev); })(pop.onkeydown);
  }

  /* 5. compare flavour: the stat list plus an optional "Compare with..." row */
  partners() { const j = this.D.series[this.w + ':' + this.stat]; const fam = k => k === 'woba' || k === 'xwoba' ? 'w' : k === 'k_pct' || k === 'bb_pct' ? 'p' : 'o';
    return this.keys().filter(k => k !== this.stat && fam(k) === fam(this.stat) && fam(k) !== 'o' && this.D.series[this.w + ':' + k] && this.D.series[this.w + ':' + k].enough); }
  fillCompare(pop, kind) {
    if (kind === 'window') return this.menuList(pop, kind);
    if (this.sub === 'compare') {
      pop.setAttribute('role', 'menu'); pop.setAttribute('aria-label', 'Compare ' + this.label(this.stat) + ' with');
      const back = h('button', { type: 'button', 'class': 'rf-item', role: 'menuitem', text: '\u2039 Compare ' + this.label(this.stat) + ' with', tabindex: '-1' });
      back.onclick = () => { this.sub = null; this.fill(pop, kind); this.focusFirst(pop, kind); };
      pop.appendChild(back);
      const none = h('button', { type: 'button', 'class': 'rf-item', role: 'menuitemradio', 'aria-checked': String(!this.cmp), tabindex: this.cmp ? '-1' : '0', text: 'Nothing' });
      none.onclick = () => { this.cmp = null; this.draw(); this.closePop(true); }; pop.appendChild(none);
      this.partners().forEach(k => { const it = h('button', { type: 'button', 'class': 'rf-item', role: 'menuitemradio', 'aria-checked': String(this.cmp === k), tabindex: this.cmp === k ? '0' : '-1', text: this.label(k) });
        it.onclick = () => { this.cmp = k; this.draw(); this.closePop(true); }; pop.appendChild(it); });
      this.rove(pop, '.rf-item'); return;
    }
    this.menuList(pop, kind, () => {
      if (!this.partners().length) return;
      pop.appendChild(h('div', { 'class': 'rf-grp', role: 'presentation', text: 'Optional' }));
      const c = h('button', { type: 'button', 'class': 'rf-item rf-cmpitem', role: 'menuitem', 'aria-haspopup': 'menu', tabindex: '-1', text: this.cmp ? 'Comparing with ' + this.label(this.cmp) + '\u2026' : 'Compare with\u2026' });
      c.onclick = () => { this.sub = 'compare'; this.fill(pop, kind); this.focusFirst(pop, kind); }; pop.appendChild(c);
    });
  }

  /* 3. sentence picker: the clicked token becomes a type-ahead combobox */
  openCombo(kind, btn) {
    if (this.combo) this.closeCombo(false);
    const isW = kind === 'window', unitTxt = this.D.unit === 'PA' ? 'PAs' : 'BF';
    const opts = isW ? [25, 50, 100, 200].map(w => ({ v: w, name: w + ' ' + unitTxt, alias: [String(w)],
      d: { 25: 'Quick read; bounces around.', 50: 'A short run.', 100: 'Balanced (the usual).', 200: 'Slow to move, steadiest.' }[w] }))
      : this.keys().map(k => ({ v: k, name: this.label(k), d: this.desc(k), alias: { woba: ['results', 'woba'], xwoba: ['contact quality', 'xwoba', 'expected'], ops: ['ops'], k_pct: ['k', 'k%', 'strikeouts'], bb_pct: ['bb', 'bb%', 'walks'] }[k] }));
    const id = 'cb' + this.id + kind;
    const inp = h('input', { type: 'text', 'class': 'rf-combo' + (isW ? ' rf-n' : ''), role: 'combobox', 'aria-expanded': 'true', 'aria-controls': id, 'aria-autocomplete': 'list', 'aria-label': isW ? 'Window, type a number' : 'Statistic, type to search', autocomplete: 'off', spellcheck: 'false', value: '', placeholder: isW ? String(this.w) : this.label(this.stat) });
    inp.style.width = Math.max(isW ? 4 : 11, (isW ? String(this.w) : this.label(this.stat)).length + 2) + 'ch';
    const list = h('div', { 'class': 'rf-pop rf-m-sentence', role: 'listbox', id, 'aria-label': isW ? 'Windows' : 'Statistics' });
    const cur = isW ? this.w : this.stat; let act = 0, shown = [];
    const render = () => { const q = inp.value.trim().toLowerCase();
      shown = opts.filter(o => !q || o.alias.some(a => a.startsWith(q)) || o.name.toLowerCase().includes(q));
      if (act >= shown.length) act = 0; list.textContent = '';
      if (!shown.length) list.appendChild(h('div', { 'class': 'rf-none', text: 'No match' }));
      shown.forEach((o, i) => { const it = h('div', { 'class': 'rf-opt', role: 'option', id: id + i, 'aria-selected': String(i === act) }, [h('span', { 'class': 'o-n', text: o.name + (o.v === cur ? '  \u2713' : '') }), h('span', { 'class': 'o-d', text: o.d })]);
        it.onpointerdown = ev => { ev.preventDefault(); commit(o); }; list.appendChild(it); });
      inp.setAttribute('aria-activedescendant', shown.length ? id + act : ''); };
    const commit = o => { this.closeCombo(true); this.choose(kind, o.v); };
    inp.oninput = () => { act = 0; render(); };
    inp.onkeydown = ev => { const k = ev.key;
      if (k === 'ArrowDown') { ev.preventDefault(); act = (act + 1) % Math.max(1, shown.length); render(); }
      else if (k === 'ArrowUp') { ev.preventDefault(); act = (act - 1 + shown.length) % Math.max(1, shown.length); render(); }
      else if (k === 'Enter') { ev.preventDefault(); if (shown[act]) commit(shown[act]); }
      else if (k === 'Escape') { ev.preventDefault(); this.closeCombo(true); } };
    inp.onblur = () => setTimeout(() => { if (this.combo && this.combo.inp === inp) this.closeCombo(false); }, 120);
    btn.hidden = true; btn.after(inp); this.title.append(list);
    const tr = this.title.getBoundingClientRect(), ir = inp.getBoundingClientRect();
    list.style.left = Math.max(0, Math.min(ir.left - tr.left, this.el.clientWidth - 300)) + 'px'; list.style.top = (ir.bottom - tr.top + 4) + 'px';
    this.combo = { inp, list, btn }; this.pop = list; render(); inp.focus();
  }
  closeCombo(refocus) {
    const c = this.combo; if (!c) return; this.combo = null; this.pop = null;
    c.list.remove(); c.inp.remove(); c.btn.hidden = false; if (refocus) c.btn.focus();
  }

