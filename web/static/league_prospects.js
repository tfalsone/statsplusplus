/* Prospects tab & side panel controller (#142 slice 3f-1). Extracted verbatim from league.html. */
(function (root) {
  'use strict';
  const PROSPECT_MY_ABBR = (LeagueTabs.getBootstrap && LeagueTabs.getBootstrap().my_abbr != null)
    ? LeagueTabs.getBootstrap().my_abbr
    : (typeof MY_ABBR !== 'undefined' ? MY_ABBR : '');

/* ── Prospects ── */
let TOP100 = [], ALL_PROSPECTS = [], TEAM_NAMES = {};
let CURRENT_YEAR = LeagueTabs.getBootstrap().year || new Date().getFullYear();
const POS_ORDER = ['C','1B','2B','3B','SS','OF','SP','RP'];
const OF_BUCKETS = new Set(['CF','LF','RF','OF','COF']);
const prospectLayout = document.getElementById('prospect-layout');
const selTeam = document.getElementById('select-team');
const selPos = document.getElementById('select-position');
const top100Btn = document.querySelector('[data-mode="top100"]');
const top100Filter = document.getElementById('top100-team-filter');
const top100FilterWrap = document.getElementById('top100-filter');
const prospectSearch = document.getElementById('prospect-search');
let currentMode = 'top100';

const COLS = {
  top100:   ['#','Player','Position','Team','Level','ETA','Age','Ht','B/T','FV','Upside','Risk','Bust','Range','Dev','Comp','Surplus'],
  team:     ['#','Player','Position','Level','ETA','Age','Ht','B/T','FV','Upside','Risk','Bust','Range','Dev','Comp','Surplus'],
  position: ['#','Player','Team','Level','ETA','Age','Ht','B/T','FV','Upside','Risk','Bust','Range','Dev','Comp','Surplus'],
};
const LEFT_COLS = new Set(['Player','Position','Team','Level','Risk','Range']);
const COL_SORT = {'#':' data-sort="num" data-sort-best="low"',Player:' data-sort="str"',Position:' data-sort="str"',Team:' data-sort="str"',Level:' data-sort="num"',ETA:' data-sort="num" data-sort-best="low"',Age:' data-sort="num" data-sort-best="low"',Ht:' data-sort="num"','B/T':' data-sort="str"',FV:' data-sort="num"',Upside:' data-sort="num"',Risk:' data-sort="num" data-sort-best="low"',Bust:' data-sort="num" data-sort-best="low"',Dev:' data-sort="num"',Comp:' data-sort="num"',Surplus:' data-sort="num"'};
const RISK_ORDER = {Low:1, Medium:2, High:3, 'Very High':4, Extreme:5}, parseHt = h => { const m = /^(\d+)'(\d+)/.exec(h || ''); return m ? (+m[1]) * 12 + (+m[2]) : -1; };
const COL_TIPS = {
  'FV': 'Future Value — the expected big-league role grade (the mean of his outcome distribution)',
  'Upside': 'Upside — 1 in 10 chance he reaches this grade or better (never below his FV); on FV\'s 5-point grade',
  'Range': 'His outcomes by grade: Bust red, the grades holding half or more of his outcomes bright, the rest dim; ◆ FV, gold tick Upside',
  'Risk': 'Risk label — how far Upside sits above FV: Low under 3, Medium 3-6, High 6-10, Very High 10-14, Extreme 14+',
  'Bust': 'Chance he never becomes a big-league part-timer (peaks below an FV 40 role)',
  'Dev': 'Development pace vs same-position/age peers (⚡ rising · ⚠ stalled · ↗ on pace). Dimmed = low confidence.',
  'Comp': 'Composite — tool-weighted current ability on the 20-80 scale',
  'Surplus': 'Projected on-field value minus salary over remaining team control',
  'ETA': 'Estimated year of MLB debut based on age and level',
};

function renderHead() {
  const table = document.getElementById('prospect-table');
  document.getElementById('prospect-thead').innerHTML = '<tr>' +
    COLS[currentMode].map(c => {
      const tip = COL_TIPS[c] ? ` title="${LeagueTabs.escapeHtml(COL_TIPS[c])}"` : '';
      return `<th${LEFT_COLS.has(c) ? ' class="left"' : ''}${COL_SORT[c] || ''}${tip}>${c}</th>`;
    }).join('') + '</tr>';
  if (typeof initSort === 'function') initSort(table);
}

function renderProspects(list, maxRows, singleTeam) {
  const esc = LeagueTabs.escapeHtml, mode = currentMode;
  const rows = maxRows ? list.slice(0, maxRows) : list;
  const tbody = document.getElementById('prospect-tbody');
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="${COLS[mode].length}" class="lt-pos-empty">No matching prospects</td></tr>`;
    return;
  }
  const useOrigRank = mode === 'top100';
  const maxSurplus = Math.max(...rows.map(p => p.surplus || 0), MONEY_UNIT === 'M' ? 1e6 : 1e3);
  tbody.innerHTML = rows.map((p, i) => {
    const hl = (!singleTeam && p.team === PROSPECT_MY_ABBR) ? ' class="highlight"' : '';
    const rank = useOrigRank && p.rank ? p.rank : i + 1;
    const dots = levelDots(p.level);
    const etaCls = (p.eta == CURRENT_YEAR) ? ' eta-now' : (p.eta >= CURRENT_YEAR + 2) ? ' eta-far' : '';
    const surpPct = Math.max(0, Math.round((p.surplus || 0) / maxSurplus * 60));
    const hasDist = p.bust_pct != null, lvlRank = Object.hasOwn(LEVEL_DOTS, p.level) ? LEVEL_DOTS[p.level] : 0;
    const riskOrd = Object.hasOwn(RISK_ORDER, p.upside) ? RISK_ORDER[p.upside] : 99;
    let c = `<td>${rank}</td>`;
    c += `<td class="left"><a class="player-link" href="/player/${encodeURIComponent(p.pid)}">${esc(p.name)}</a></td>`;
    if (mode !== 'position') c += `<td class="left">${esc(p.bucket)}</td>`;
    if (mode !== 'team') c += `<td class="left"><a class="team-link" href="/team/${encodeURIComponent(p.tid)}">${esc(p.team_name || p.team)}</a></td>`;
    c += `<td class="level-cell" data-sort-value="${lvlRank}">${lvlBadge(p.level)}<span class="level-dots">${dots}</span></td>`;
    c += `<td class="lt-num${etaCls}" data-sort-value="${p.eta != null ? p.eta : 9999}">${esc(p.eta ?? '—')}</td>`;
    c += `<td class="lt-num" data-sort-value="${p.age != null ? p.age : 999}">${esc(p.age ?? '—')}</td>`;
    c += `<td class="ht-cell lt-num" data-sort-value="${parseHt(p.height)}">${esc(p.height || '—')}</td><td>${esc(p.bats || '')}/${esc(p.throws || '')}</td>`;
    c += `<td class="lt-num" data-sort-value="${p.fv != null ? p.fv : -1}">${fvBadge(p.fv, p.fv_str)}</td>`;
    c += `<td class="lt-num text-dim" data-sort-value="${hasDist && p.fv_if_works != null ? p.fv_if_works : -1}">${hasDist && p.fv_if_works != null ? esc(upside5(p)) : '—'}</td>`;
    c += `<td class="left text-dim" data-sort-value="${riskOrd}">${esc(p.upside || '—')}</td>`;
    c += hasDist ? `<td class="lt-num text-dim" data-sort-value="${p.bust_pct}">${Math.round(p.bust_pct)}%</td>` : `<td class="lt-num text-dim" data-sort-value="101" title="Run a refresh to compute odds">—</td>`;
    c += `<td class="left">${chipHTML(p.chip)}</td>`;
    c += `<td class="lt-num" data-sort-value="${p.dev && p.dev.z != null ? p.dev.z : -999}">${devCell(p.dev)}</td>`;
    c += `<td class="lt-num" data-sort-value="${p.composite_score != null ? p.composite_score : -1}">${p.composite_score != null ? esc(p.composite_score) : '—'}</td>`;
    c += `<td class="surplus-cell lt-num" data-sort-value="${p.surplus != null ? p.surplus : -999999999}"><span class="surplus-track"><span class="surplus-bar" style="width:${surpPct}%"></span><span class="surplus-val">${esc(spFmtUnit(p.surplus))}</span></span></td>`;
    return `<tr${hl}>${c}</tr>`;
  }).join('');
}

const LEVEL_DOTS = {MLB:5, AAA:4, AA:3, A:2, 'A-Short':2, Rookie:1, USL:1, DSL:1, Intl:1};
function levelDots(level) {
  const filled = LEVEL_DOTS[level] || 1;
  let s = '';
  for (let i = 0; i < 5; i++) s += `<span class="dot${i < filled ? ' dot-filled' : ''}"></span>`;
  return s;
}

function devCell(dev) {
  if (!dev) return '<span class="text-dim">—</span>';
  const esc = LeagueTabs.escapeHtml, lbl = esc(dev.label), conf = esc(dev.confidence);
  const cls = `dev-${esc(dev.css_class)}${dev.dim ? ' lt-pos-dev-low' : ''}`;
  return `<span class="${cls}" role="img" title="${lbl} (${conf} confidence)" aria-label="${lbl}, ${conf} confidence">${esc(dev.icon)}</span>`;
}

function fvClass(fv) {
  if (fv >= 65) return 'fv-elite';
  if (fv >= 55) return 'fv-plus';
  if (fv >= 50) return 'fv-avg';
  return 'fv-fringe';
}

// Upside on FV's 5-point rounding: the stored chip's value (the server rounds as FV is), else the nearest grade.
function upside5(p) {
  if (p.chip && p.chip.upside != null) return p.chip.upside;
  return p.fv_if_works != null ? Math.round(p.fv_if_works / 5) * 5 : '—';
}

// Chip C (finalization §5m): seven grade cells on one axis (Bust red, the half-or-more run bright, the rest dim), the
// FV diamond and the Upside tick, with the run label; from the stored outcome view.
function chipHTML(c) {
  if (!c || !c.segments || !c.segments.length) return '<span class="text-dim">—</span>';
  const esc = LeagueTabs.escapeHtml, bustPct = esc(c.segments[0].pct);
  const segs = c.segments.map(s => `<span class="chipc-seg chipc-${esc(s.kind)}${s.zero ? ' chipc-zero' : ''}"></span>`).join('');
  const mlLine = c.most_likely ? `Most likely grade: ${esc(c.most_likely)}&#10;` : '';
  const tip = `Half or more of his outcomes: ${esc(c.run)}&#10;${mlLine}` +
    `FV ${esc(c.fv)}: His expected grade, counting the chance he doesn't make it&#10;` +
    `Upside ${esc(c.upside)}: 1 in 10 chance he reaches this grade or better&#10;Bust: ${bustPct}%`;
  const aria = `Outcome range ${esc(c.run)}, FV ${esc(c.fv)}, Upside ${esc(c.upside)}, Bust ${bustPct}%`;
  return `<span class="chipc" role="img" aria-label="${aria}" title="${tip}"><span class="chipc-bar">${segs}` +
    `<span class="chipc-fv" style="left:${(c.fv_x * 100).toFixed(1)}%">&#9670;</span>` +
    `<span class="chipc-up" style="left:${(c.upside_x * 100).toFixed(1)}%"></span></span>` +
    `<span class="chipc-label">${esc(c.run)}</span></span>`;
}

function fvBadge(fv, fvStr) {
  const cls = fv >= 65 ? 'fv-badge-gold' : fv >= 55 ? 'fv-badge-blue' : fv >= 50 ? 'fv-badge-green' : 'fv-badge-gray';
  return `<span class="fv-badge ${cls}">${LeagueTabs.escapeHtml(fvStr)}</span>`;
}

function lvlBadge(level) {
  const cls = level === 'MLB' ? 'lvl-mlb' : level === 'AAA' ? 'lvl-aaa' : level === 'AA' ? 'lvl-aa' : (level === 'A' || level === 'A-Short') ? 'lvl-a' : 'lvl-low';
  return `<span class="lvl-badge ${cls}">${LeagueTabs.escapeHtml(level)}</span>`;
}

function clearActive() {
  top100Btn.classList.remove('active');
  selTeam.classList.remove('active');
  selPos.classList.remove('active');
}

function populateProspectControls() {
  const teamSet = new Set(); TEAM_NAMES = {};
  [...ALL_PROSPECTS, ...TOP100].forEach(p => { if (p.team) teamSet.add(p.team); if (p.team && p.team_name) TEAM_NAMES[p.team] = p.team_name; });
  selTeam.innerHTML = '<option value="" disabled selected>Top 30 by Team</option>';
  top100Filter.innerHTML = '<option value="">All Teams</option>';
  selPos.innerHTML = '<option value="" disabled selected>Top 10 by Position</option>';
  [...teamSet].sort().forEach(t => { const lb = TEAM_NAMES[t] || t; selTeam.add(new Option(lb, t)); top100Filter.add(new Option(lb, t)); });
  POS_ORDER.forEach(p => selPos.add(new Option(p, p)));
}

// Top 100 click
top100Btn.addEventListener('click', () => {
  currentMode = 'top100';
  clearActive();
  top100Btn.classList.add('active');
  selTeam.selectedIndex = 0;
  selPos.selectedIndex = 0;
  top100FilterWrap.style.display = '';
  top100Filter.value = '';
  prospectSearch.value = '';
  renderHead();
  renderProspects(TOP100, 100);
});

// Team select
selTeam.addEventListener('change', () => {
  currentMode = 'team';
  clearActive();
  selTeam.classList.add('active');
  selPos.selectedIndex = 0;
  top100FilterWrap.style.display = 'none';
  renderHead();
  renderProspects(ALL_PROSPECTS.filter(p => p.team === selTeam.value), 30, true);
});

// Position select
selPos.addEventListener('change', () => {
  currentMode = 'position';
  clearActive();
  selPos.classList.add('active');
  selTeam.selectedIndex = 0;
  top100FilterWrap.style.display = 'none';
  renderHead();
  const val = selPos.value;
  const match = val === 'OF' ? p => OF_BUCKETS.has(p.bucket) : p => p.bucket === val;
  renderProspects(ALL_PROSPECTS.filter(match), 10);
});

// Top 100 team filter
top100Filter.addEventListener('change', applyTop100Filters);
prospectSearch.addEventListener('input', applyTop100Filters);

function applyTop100Filters() {
  const team = top100Filter.value;
  const query = prospectSearch.value.toLowerCase().trim();
  let list = TOP100;
  if (team) list = list.filter(p => p.team === team);
  if (query) list = list.filter(p => (p.name || '').toLowerCase().includes(query));
  document.querySelectorAll('#prospect-thead th').forEach(h => h.classList.remove('sort-asc', 'sort-desc'));
  renderProspects(list, 100, !!team);
}

/* ── Prospect Side Panel ── */
const panel = document.getElementById('prospect-panel');
const panelContent = document.getElementById('panel-content');
let activePid = null;

LeagueTabs.register('prospects', {
  label: 'Prospects', container: '#prospects-status', skeleton: { rows: 8, toolbar: true },
  load(ctx) {
    prospectLayout.classList.add('lt-hidden'); panel.style.display = 'none'; activePid = null;
    return fetch('/api/league/prospects', { signal: ctx.signal }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
  },
  render(data, ctx) {
    TOP100 = (data && data.top100) || []; ALL_PROSPECTS = (data && data.all_prospects) || [];
    if (data && data.year != null) CURRENT_YEAR = data.year;
    if (!TOP100.length && !ALL_PROSPECTS.length) { prospectLayout.classList.add('lt-hidden'); ctx.container.innerHTML = '<div class="lt-empty"><p>No prospects available yet. Run Refresh from the top bar once player ratings are loaded, or check your league setup in Settings.</p><a class="lt-cta" href="/settings">Open Settings</a></div>'; return; }
    ctx.container.innerHTML = ''; populateProspectControls(); currentMode = 'top100'; clearActive(); top100Btn.classList.add('active');
    top100FilterWrap.style.display = ''; prospectSearch.value = ''; prospectLayout.classList.remove('lt-hidden');
    renderHead(); renderProspects(TOP100, 100);
  },
});

document.getElementById('panel-close').addEventListener('click', () => {
  panel.style.display = 'none';
  activePid = null;
  document.querySelectorAll('#prospect-tbody tr.row-active').forEach(r => r.classList.remove('row-active'));
});

document.getElementById('prospect-tbody').addEventListener('click', (e) => {
  const link = e.target.closest('a.player-link');
  if (!link) return;
  e.preventDefault();
  const href = link.getAttribute('href');
  const pid = parseInt(href.split('/').pop());
  if (pid === activePid) return;
  activePid = pid;
  document.querySelectorAll('#prospect-tbody tr.row-active').forEach(r => r.classList.remove('row-active'));
  link.closest('tr').classList.add('row-active');
  panelContent.innerHTML = '<div class="panel-loading">Loading...</div>';
  panel.style.display = '';
  fetch(`/api/prospect/${pid}`)
    .then(r => r.json())
    .then(d => { if (d.pid === activePid) panelContent.innerHTML = renderPanel(d); })
    .catch(() => { panelContent.innerHTML = '<div class="panel-loading">Error loading data</div>'; });
});

function gradeBar(cur, fut) {
  if (!cur) return '—';
  const pot = (fut && fut > cur) ? fut : cur;
  const curPct = cur > 20 ? Math.round((cur - 20) / 60 * 100) : 5;
  const potPct = pot > 20 ? Math.round((pot - 20) / 60 * 100) : 5;
  const label = pot > cur ? `${cur}/${pot}` : `${cur}`;
  return `<span class="grade" data-g="${cur}"><span class="grade-label-chip" data-g="${cur}">${label}</span><span class="grade-track"><span class="grade-pot" data-g="${pot}" style="width:${potPct}%"></span><span class="grade-cur" data-g="${cur}" style="width:${curPct}%"></span></span></span>`;
}

function renderPanel(d) {
  let html = `<div class="panel-header">
    <div class="panel-name"><a class="player-link" href="/player/${d.pid}">${d.name}</a></div>
    <div class="panel-meta">${d.bucket} · ${d.team_name || d.team} · Age ${d.age}</div>
    <div class="panel-meta">${d.height || ''} · ${d.bats}/${d.throws} · ${d.level}</div>
  </div>`;

  html += `<div class="panel-grades">
    <div class="panel-grade-row">
      <span class="panel-grade-label">Comp</span><span class="panel-grade-val">${d.composite_score || d.ovr || '—'}</span>
      <span class="panel-grade-label">Ceil</span><span class="panel-grade-val">${d.true_ceiling || d.ceiling_score || d.pot || '—'}</span>
    </div>
    <div class="panel-grade-row">
      <span class="panel-grade-label">FV</span><span class="panel-grade-val ${fvClass(d.fv)}">${d.fv_str}</span>
      <span class="panel-grade-label">ETA</span><span class="panel-grade-val">${d.eta}</span>
    </div>
    <div class="panel-grade-row">
      <span class="panel-grade-label">Surplus</span><span class="panel-grade-val">${spFmtDraft(d.surplus)}</span>
    </div>
    <div class="panel-grade-row">
      <span class="panel-grade-label">Upper-tail value</span><span class="panel-grade-val text-dim">${spFmtDraft(d.raw_surplus)}</span>
    </div>
  </div>`;

  if (d.tools && d.tools.length) {
    html += '<div class="panel-tools"><div class="panel-section-title">Tools</div>';
    html += '<table class="grade-table panel-grade-table"><tbody>';
    d.tools.forEach(t => {
      html += `<tr${t.sub ? ' class="grade-sub"' : ''}><td>${t.name}</td><td>${gradeBar(t.cur, t.fut)}</td></tr>`;
    });
    html += '</tbody></table></div>';
  }

  if (d.pitches && d.pitches.length) {
    html += '<div class="panel-tools"><div class="panel-section-title">Pitches' +
      (d.velocity ? ` <span class="panel-vel">${d.velocity}</span>` : '') + '</div>';
    html += '<table class="grade-table panel-grade-table"><tbody>';
    d.pitches.forEach(p => {
      html += `<tr><td>${p.name}</td><td>${gradeBar(p.cur, p.pot)}</td></tr>`;
    });
    html += '</tbody></table></div>';
  }

  if (d.defense && d.defense.length) {
    html += '<div class="panel-tools"><div class="panel-section-title">Defense</div>';
    html += '<table class="grade-table panel-grade-table"><tbody>';
    d.defense.forEach(df => {
      html += `<tr><td>${df.pos}</td><td>${gradeBar(df.cur, df.fut)}</td></tr>`;
    });
    html += '</tbody></table>';
    if (d.def_tools && d.def_tools.length) {
      html += '<table class="grade-table panel-grade-table" style="margin-top:4px"><tbody>';
      d.def_tools.forEach(dt => {
        html += `<tr><td>${dt.name}</td><td>${gradeBar(dt.val)}</td></tr>`;
      });
      html += '</tbody></table>';
    }
    html += '</div>';
  }

  if (d.summary) {
    html += `<div class="panel-summary"><div class="panel-section-title">Scouting Report</div>
      <p>${d.summary}</p></div>`;
  }

  return html;
}

  root.renderPanel = renderPanel;
  root.chipHTML = chipHTML;
  root.upside5 = upside5;
  root.fvBadge = fvBadge;
  root.lvlBadge = lvlBadge;
})(typeof window !== 'undefined' ? window : globalThis);
