/* Draft tab, board, comparison, simulator & settings controller (#142 slice 3f-2). Extracted verbatim from league.html. */
/* ── Draft Tab ── */
var draftPicks = {};
var draftDetailCache = {};
var currentDraftView = 'all';
var draftSortState = null;  // {key: 'rank'|'age'|'ovr'|'pot'|'fv'|'surplus'|'exp_round', dir: 1|-1}
var _DB = LeagueTabs.getBootstrap(), _DP = _DB.pres || {}, DRAFT_POOL = [], LEAGUE_SLUG = _DB.active_league_slug || 'default', DRAFT_YEAR = null, DRAFT_PICKS_KEY = null, DRAFT_PICKS_LEGACY_KEY = 'draft_picks_' + LEAGUE_SLUG;
function saveDraftPicks() { if (!DRAFT_PICKS_KEY) return; try { localStorage.setItem(DRAFT_PICKS_KEY, JSON.stringify(Object.values(draftPicks))); } catch(e) {} }
function _hydrateDraftPicksStorage(year, picks) {
  DRAFT_YEAR = year != null ? year : null; DRAFT_PICKS_KEY = 'draft_picks_' + LEAGUE_SLUG + '_' + (DRAFT_YEAR || 'x');
  try { localStorage.removeItem(DRAFT_PICKS_LEGACY_KEY); } catch(e) {}
  try { JSON.parse(localStorage.getItem(DRAFT_PICKS_KEY) || '[]').forEach(function(p) { if (p && p.pid != null) draftPicks[p.pid] = p; }); } catch(e) {}
  (picks || []).forEach(function(p) { if (p && p.pid != null) draftPicks[p.pid] = p; }); saveDraftPicks();
}

function fmtSurplus(val) { return spFmtDraft(val); }

function gradeClr(v) {
  if (v >= 70) return 'dg-elite';
  if (v >= 60) return 'dg-plus';
  if (v >= 50) return 'dg-avg';
  if (v >= 40) return 'dg-below';
  return 'dg-poor';
}

function adpLabel(label) {
  if (!label) return '';
  var cls = label === 'Sleeper' || label === 'Value' ? 'pos' : 'neg';
  return '<span class="' + cls + '" style="font-size:11px;font-weight:600">' + label + '</span>';
}
function gtd(v) { return '<td class="' + gradeClr(v) + '">' + v + '</td>'; }
function charClr(v) {
  if (!v) return '';
  var u = v.toUpperCase();
  if (u === 'VH' || u === 'EH') return 'dg-elite';
  if (u === 'H') return 'dg-plus';
  if (u === 'N' || u === 'NORMAL') return '';
  if (u === 'L') return 'dg-below';
  if (u === 'VL' || u === 'EL' || u === 'F') return 'dg-poor';
  return '';
}
function charClrGreed(v) {
  if (!v) return '';
  var u = v.toUpperCase();
  if (u === 'VL' || u === 'EL') return 'dg-elite';
  if (u === 'L') return 'dg-plus';
  if (u === 'N' || u === 'NORMAL') return '';
  if (u === 'H') return 'dg-below';
  if (u === 'VH' || u === 'EH') return 'dg-poor';
  return '';
}
function ctd(v, isGreed) { var c = isGreed ? charClrGreed(v) : charClr(v); return '<td' + (c ? ' class="' + c + '"' : '') + '>' + (v||'-') + '</td>'; }
function fvPill(v) { var n = parseInt(v); return '<span class="draft-pill dp-fv ' + gradeClr(n) + '">' + v + '</span>'; }
function charPill(v, isGreed) { var c = isGreed ? charClrGreed(v) : charClr(v); return '<span class="draft-pill dp-char ' + c + '">' + (v||'-') + '</span>'; }
function lvlPill(v) { return '<span class="draft-pill dp-lvl">' + v + '</span>'; }
function profilePill(oc, p) {
  if (!oc || !oc.thresholds) return '';
  var c = Math.round((oc.thresholds.Contributor||0)*100);
  var r = Math.round((oc.thresholds.Regular||0)*100);
  var a = Math.round((oc.thresholds.Star||0)*100);
  var bust = 100 - c;
  // Realization: how developed are their tools relative to ceiling?
  var realization = (p && p.ovr && p.pot && p.pot > 0) ? p.ovr / p.pot : 0.5;
  var P = _DP, proven = realization >= P.PROFILE_PROVEN_REALIZATION, cMin = oc.dist ? P.PROFILE_REGULAR_PCT : P.PROFILE_LEGACY_CONTRIBUTOR_PCT, cVal = oc.dist ? r : c, lotMin = oc.dist ? P.PROFILE_LOTTERY_PCT : P.PROFILE_LEGACY_LOTTERY_PCT, label, cls;
  if (proven && cVal >= cMin && a >= P.PROFILE_STAR_PCT) { label = 'Safe Star'; cls = 'dp-prof-star'; }
  else if (!proven && a >= P.PROFILE_STAR_PCT && bust >= P.PROFILE_BOOM_BUST_PCT) { label = 'Boom/Bust'; cls = 'dp-prof-boom'; }
  else if (a >= P.PROFILE_STAR_PCT) { label = proven ? 'Upside+' : 'Projectn'; cls = 'dp-prof-up'; }
  else if (cVal >= cMin) { label = proven ? 'Safe' : 'Likely'; cls = 'dp-prof-safe'; }
  else if (bust >= lotMin) { label = 'Lottery'; cls = 'dp-prof-lot'; }
  else if (oc.dist ? a >= P.PROFILE_UPSIDE_STAR_PCT : (c >= P.PROFILE_LEGACY_STEADY_PCT && a >= P.PROFILE_LEGACY_UPSIDE_STAR_PCT)) { label = 'Upside'; cls = 'dp-prof-up'; }
  else if (oc.dist || c >= P.PROFILE_LEGACY_STEADY_PCT) { label = 'Steady'; cls = 'dp-prof-steady'; }
  else { label = 'Lottery'; cls = 'dp-prof-lot'; }
  return '<span class="draft-pill ' + cls + '">' + label + '</span>';
}
function bustPct(oc, p) {
  if (!oc || !oc.thresholds) return (p && p.outcome_note) ? '<span title="' + p.outcome_note + '">-</span>' : '-';
  return (100 - Math.round((oc.thresholds.Contributor||0)*100)) + '%';
}

function openUploadPoolModal() {
  document.getElementById('upload-pool-modal').classList.remove('hidden');
}

function closeUploadPoolModal() {
  document.getElementById('upload-pool-modal').classList.add('hidden');
}

function uploadDraftPool(input) {
  if (!input.files.length) return;
  var fd = new FormData();
  fd.append('file', input.files[0]);
  fetch('/api/draft-pool-upload', {method: 'POST', body: fd})
    .then(function(r) { return r.json(); }).then(function(d) {
      input.value = '';
      if (d.ok) {
        // A freshly uploaded pool defines a new draft — clear any stored picks
        // (namespaced and legacy) so nothing carries over from a prior draft.
        try {
          if (DRAFT_PICKS_KEY) localStorage.removeItem(DRAFT_PICKS_KEY);
          if (typeof DRAFT_PICKS_LEGACY_KEY !== 'undefined') localStorage.removeItem(DRAFT_PICKS_LEGACY_KEY);
        } catch(e) {}
        alert('Uploaded ' + d.total + ' players. Reloading…'); location.reload();
      }
      else { alert('Upload failed: ' + d.error); }
    }).catch(function() { alert('Upload failed'); });
}

function runDraftSim(pick, rounds) {
  if (!pick || !rounds) {
    // Fallback: open the sim modal if called without args (e.g., from re-run button)
    openDraftSimModal();
    return;
  }
  var panel = document.getElementById('draft-sim-panel');
  var results = document.getElementById('draft-sim-results');
  results.innerHTML = '<p class="text-dim">Running simulation…</p>';
  panel.style.display = 'block';

  fetch('/api/draft-sim', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({pick: parseInt(pick), rounds: parseInt(rounds), seed: Math.floor(Math.random() * 10000)})
  }).then(function(r) { return r.json(); }).then(function(d) {
    if (d.error) { results.innerHTML = '<p class="text-dim">Error: ' + d.error + '</p>'; return; }
    var html = '';
    if (d.needs && d.needs.length) {
      html += '<div style="font-size:11px;color:var(--text-dim);margin-bottom:8px">Needs: ' + d.needs.join(', ') + '</div>';
    }
    html += '<table style="width:100%;font-size:12px"><thead><tr><th>Rd</th><th>#</th><th class="left">Name</th><th>Pos</th><th>FV</th><th>Ceil</th></tr></thead><tbody>';
    d.picks.forEach(function(p) {
      html += '<tr><td>' + p.round + '</td><td>' + p.overall + '</td>';
      html += '<td class="left"><a class="player-link" href="/player/' + p.pid + '">' + p.name + '</a></td>';
      html += '<td>' + p.pos + '</td><td>' + p.fv_str + '</td><td>' + p.ceiling + '</td></tr>';
    });
    html += '</tbody></table>';
    html += '<div style="margin-top:8px;font-size:11px;color:var(--text-dim)">Total surplus: ' +
      fmtSurplus(d.picks.reduce(function(s, p) { return s + p.surplus; }, 0)) + '</div>';
    html += '<button class="btn btn-sm" style="margin-top:6px" onclick="runDraftSim()">Re-run</button>';
    results.innerHTML = html;
  }).catch(function() { results.innerHTML = '<p class="text-dim">Simulation failed</p>'; });
}

function generateUploadList() {
  var panel = document.getElementById('draft-list-panel');
  var results = document.getElementById('draft-list-results');
  results.innerHTML = '<p class="text-dim">Generating list…</p>';
  panel.style.display = 'block';

  // Exclude already-drafted players
  var exclude = Object.keys(draftPicks).map(Number).filter(Boolean);

  // List size from the settings modal input (default 500, StatsPlus max 3000).
  var sizeInput = document.getElementById('ds-list-size');
  var topN = sizeInput ? parseInt(sizeInput.value, 10) : 500;
  if (!topN || topN < 1) topN = 500;
  if (topN > 3000) topN = 3000;

  fetch('/api/draft-upload-list', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({top: topN, exclude: exclude})
  }).then(function(r) { return r.json(); }).then(function(d) {
    if (!d.ok) { results.innerHTML = '<p class="text-dim">Error: ' + d.error + '</p>'; return; }
    var html = '<div style="font-size:12px;margin-bottom:8px"><strong>' + d.count + ' players</strong> written to auto-draft file</div>';
    html += '<table style="width:100%;font-size:12px"><thead><tr><th>#</th><th class="left">Name</th><th>Pos</th><th>FV</th><th>ExpRd</th></tr></thead><tbody>';
    d.preview.forEach(function(p) {
      html += '<tr><td>' + p.rank + '</td>';
      html += '<td class="left"><a class="player-link" href="/player/' + p.pid + '">' + p.name + '</a></td>';
      html += '<td>' + p.pos + '</td><td>' + p.fv_str + '</td>';
      html += '<td>Rd' + (p.exp_round || '?') + '</td></tr>';
    });
    html += '</tbody></table>';
    html += '<div style="margin-top:6px;font-size:11px;color:var(--text-dim)">' + d.path + '</div>';
    html += '<button class="btn btn-sm" style="margin-top:6px" onclick="openFileLocation(\'' + d.path.replace(/\\/g, '\\\\') + '\')">📂 Open Folder</button>';
    results.innerHTML = html;
  }).catch(function() { results.innerHTML = '<p class="text-dim">Generation failed</p>'; });
}

function openFileLocation(path) {
  fetch('/api/open-file-location', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({path: path})
  }).then(function(r) { return r.json(); }).then(function(d) {
    if (!d.ok) alert('Could not open folder: ' + (d.error || 'unknown error'));
  }).catch(function() {
    // Fallback: copy path to clipboard
    navigator.clipboard.writeText(path).then(function() {
      alert('Could not open folder. Path copied to clipboard:\n' + path);
    }).catch(function() {
      alert('Could not open folder. File is at:\n' + path);
    });
  });
}

/* ── Draft Settings Modal ── */
var _dsSettings = null;  // current settings state
var _dsPresets = null;   // preset definitions from API

var DS_SLIDER_CONFIG = [
  {key: 'balance', label: 'Pitcher/Hitter Mix', left: 'More Bats', right: 'More Arms',
   values: ['Heavy Bats', 'More Bats', 'Balanced', 'More Arms', 'Heavy Arms'],
   tooltip: 'Sets the target ratio of pitchers to hitters in your draft class. The board will give a slight boost to the underrepresented group as picks are made to stay near your target. Center = roughly even split.'},
  {key: 'need', label: 'Organizational Need', left: 'Best Available', right: 'Fill Gaps',
   values: ['BPA Only', 'Slight', 'Moderate', 'Strong', 'Fill Gaps'],
   tooltip: 'Controls whether the board factors in your team\u2019s positional depth when ranking players. Higher = boost players at positions where your organization is thin. Lower = ignore depth and rank purely on talent.'}
];

var DS_ADVANCED_CONFIG = [
  {key: 'acc_penalty', label: 'Scouting Accuracy', left: 'Penalize', right: 'Ignore',
   values: ['Heavy Penalty', 'Penalize', 'Default', 'Light', 'Ignore'],
   tooltip: 'Controls how much the board penalizes players with low scouting accuracy (Acc=L or VL). Penalize = significantly downgrade players whose grades are uncertain. Ignore = treat all players the same regardless of scouting confidence.'},
  {key: 'survival', label: 'Survival Strategy', left: 'Grab Early', right: 'Let Them Fall',
   values: ['Very Conservative', 'Grab Early', 'Default', 'Patient', 'Very Patient'],
   tooltip: 'Controls how aggressively the board defers players it thinks will survive to a later pick. Grab Early = take your top-ranked player immediately. Let Them Fall = defer players that other GMs undervalue, gambling they\u2019ll still be available later.'},
  {key: 'personality', label: 'Personality Weight', left: 'Ignore', right: 'Emphasize',
   values: ['Ignore', 'Low', 'Default', 'High', 'Max'],
   tooltip: 'Controls how much Work Ethic, Intelligence, and Leadership ratings influence rankings. Higher = strongly favor high-character players and penalize low-character ones. Ignore = personality has no effect on draft order.'},
  {key: 'arsenal', label: 'Arsenal Penalty', left: 'Ignore', right: 'Emphasize',
   values: ['Ignore', 'Low', 'Default', 'High', 'Max'],
   tooltip: 'Controls how much pitchers are penalized for thin arsenals (underdeveloped 3rd pitch for their age) or rewarded for elite arsenal depth. Ignore = arsenal quality doesn\u2019t affect rankings.'},
  {key: 'contact_floor', label: 'Contact Floor', left: 'Ignore', right: 'Emphasize',
   values: ['Ignore', 'Low', 'Default', 'High', 'Max'],
   tooltip: 'Controls the penalty for power-over-contact hitters who lack plate discipline. Emphasize = heavily penalize all-or-nothing power bats with low contact ceilings. Ignore = let the raw tools speak for themselves.'},
  {key: 'balance_strength', label: 'Balance Enforcement', left: 'Off', right: 'Strong',
   values: ['Off', 'Light', 'Default', 'Strong', 'Very Strong'],
   tooltip: 'Controls how aggressively the board enforces the pitcher/hitter target ratio. Off = no balance correction applied. Strong = large score bonuses to keep the draft class on-target.'}
];

var _dsMode = 'list'; // 'list' or 'settings'

function openDraftSettings(mode) {
  _dsMode = mode || 'settings';
  var modal = document.getElementById('draft-settings-modal');
  modal.classList.remove('hidden');
  // Show/hide mode-specific footer buttons
  document.getElementById('ds-btn-save').style.display = _dsMode === 'settings' ? '' : 'none';
  document.getElementById('ds-btn-save-close').style.display = _dsMode === 'settings' ? '' : 'none';
  document.getElementById('ds-btn-generate').style.display = _dsMode === 'list' ? '' : 'none';
  var _sizeWrap = document.getElementById('ds-list-size-wrap');
  if (_sizeWrap) _sizeWrap.style.display = _dsMode === 'list' ? 'inline-flex' : 'none';
  // Load current settings from API
  fetch('/api/draft-settings').then(function(r) { return r.json(); }).then(function(d) {
    if (!d.ok) return;
    _dsSettings = d.settings;
    _dsPresets = d.presets;
    renderDraftSettingsGroups();
    updateDraftPresetButtons();
  });
}

function openDraftListSettings() {
  openDraftSettings('list');
}

function saveAndGenerateList() {
  // Save settings then generate the list
  fetch('/api/draft-settings', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({settings: _dsSettings})
  }).then(function(r) { return r.json(); }).then(function(d) {
    if (!d.ok) { alert('Error saving settings: ' + (d.error || 'Unknown')); return; }
    closeDraftSettings();
    generateUploadList();
  }).catch(function() { alert('Failed to save settings'); });
}

function openDraftSimModal() {
  // Load settings first so the collapsible section is up to date
  fetch('/api/draft-settings').then(function(r) { return r.json(); }).then(function(d) {
    if (d.ok) {
      _dsSettings = d.settings;
      _dsPresets = d.presets;
      renderSimSettingsGroups();
      updateSimPresetButtons();
    }
  });
  document.getElementById('draft-sim-modal').classList.remove('hidden');
}

function closeDraftSimModal() {
  document.getElementById('draft-sim-modal').classList.add('hidden');
}

function renderSimSettingsGroups() {
  var container = document.getElementById('sim-ds-groups');
  if (!container) return;
  var groups = _dsSettings.round_groups;
  var html = '';
  for (var i = 0; i < groups.length; i++) {
    html += renderDraftGroupCard(i, groups[i], groups.length);
  }
  container.innerHTML = html;
}

function updateSimPresetButtons() {
  var btns = document.querySelectorAll('.sim-preset-btn');
  btns.forEach(function(b) {
    b.classList.toggle('active', b.dataset.preset === (_dsSettings.active_preset || 'balanced'));
  });
}

function saveAndRunSim() {
  var pick = parseInt(document.getElementById('sim-pick-input').value);
  var rounds = parseInt(document.getElementById('sim-rounds-input').value);
  if (!pick || pick < 1) { alert('Please enter a valid pick position.'); return; }
  if (!rounds || rounds < 1) { alert('Please enter a valid number of rounds.'); return; }
  // Save settings (in case user changed them in the collapsible), then run sim
  fetch('/api/draft-settings', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({settings: _dsSettings})
  }).then(function(r) { return r.json(); }).then(function(d) {
    if (!d.ok) { alert('Error saving settings: ' + (d.error || 'Unknown')); return; }
    closeDraftSimModal();
    runDraftSim(pick, rounds);
  }).catch(function() { alert('Failed to save settings'); });
}

function closeDraftSettings() {
  document.getElementById('draft-settings-modal').classList.add('hidden');
}

// Close on backdrop click
document.addEventListener('click', function(e) {
  var modal = document.getElementById('draft-settings-modal');
  if (e.target === modal) closeDraftSettings();
  var simModal = document.getElementById('draft-sim-modal');
  if (e.target === simModal) closeDraftSimModal();
  var uploadModal = document.getElementById('upload-pool-modal');
  if (e.target === uploadModal) closeUploadPoolModal();
});
(function() {
  var trig = {}, cfg = [['draft-settings-modal', 'openDraftSettings', 'closeDraftSettings'], ['draft-sim-modal', 'openDraftSimModal', 'closeDraftSimModal'], ['upload-pool-modal', 'openUploadPoolModal', 'closeUploadPoolModal']];
  var vis = function(m) { return Array.from(m.querySelectorAll('button,a[href],input,select,textarea,[tabindex]:not([tabindex="-1"])')).filter(function(el) { return !el.disabled && el.offsetParent !== null; }); };
  cfg.forEach(function(c) { var o = window[c[1]], cl = window[c[2]]; window[c[1]] = function() { var m = document.getElementById(c[0]); if (m && m.classList.contains('hidden')) trig[c[0]] = document.activeElement; o.apply(this, arguments); var f = m && vis(m)[0]; if (f) f.focus(); }; window[c[2]] = function() { cl.apply(this, arguments); var t = trig[c[0]]; delete trig[c[0]]; if (t && t.isConnected && t.focus) t.focus(); }; });
  document.addEventListener('keydown', function(e) { var open = cfg.find(function(c) { var m = document.getElementById(c[0]); return m && !m.classList.contains('hidden'); }); if (!open) return; if (e.key === 'Escape') { e.preventDefault(); window[open[2]](); return; } if (e.key === 'Tab') { var m = document.getElementById(open[0]), els = vis(m); if (!els.length) return; var a = els[0], b = els[els.length - 1]; if (e.shiftKey && (document.activeElement === a || !m.contains(document.activeElement))) { e.preventDefault(); b.focus(); } else if (!e.shiftKey && (document.activeElement === b || !m.contains(document.activeElement))) { e.preventDefault(); a.focus(); } } });
})();

function renderDraftSettingsGroups() {
  var container = document.getElementById('ds-groups');
  var groups = _dsSettings.round_groups;
  var html = '';
  for (var i = 0; i < groups.length; i++) {
    html += renderDraftGroupCard(i, groups[i], groups.length);
  }
  container.innerHTML = html;
}

function renderDraftGroupCard(idx, group, totalGroups) {
  var isLast = (idx === totalGroups - 1);
  var roundLabel = '';
  if (isLast) {
    roundLabel = '<label>Rounds</label> ' +
      '<input type="number" class="ds-round-input" min="1" max="30" value="' + group.start + '" ' +
      'onchange="updateGroupBounds(' + idx + ', this.value, null)"> +';
  } else {
    roundLabel = '<label>Rounds</label> ' +
      '<input type="number" class="ds-round-input" min="1" max="30" value="' + group.start + '" ' +
      'onchange="updateGroupBounds(' + idx + ', this.value, null)"> ' +
      '<label>to</label> ' +
      '<input type="number" class="ds-round-input" min="1" max="30" value="' + group.end + '" ' +
      'onchange="updateGroupBounds(' + idx + ', null, this.value)">';
  }

  var removeBtn = totalGroups > 1
    ? '<button class="ds-group-remove" onclick="removeDraftRoundGroup(' + idx + ')" title="Remove this group">✕</button>'
    : '';

  var slidersHtml = '';
  for (var s = 0; s < DS_SLIDER_CONFIG.length; s++) {
    var cfg = DS_SLIDER_CONFIG[s];
    var val = group.settings[cfg.key];
    var stepIdx = Math.round((val || 0.5) * 4);  // 0-4
    var valueLabel = cfg.values[stepIdx] || '';
    slidersHtml += '<div class="ds-slider-row">' +
      '<div class="ds-slider-header">' +
        '<span class="ds-slider-label">' + cfg.label + '</span>' +
        '<span class="ds-slider-info" title="' + cfg.tooltip + '">?</span>' +
      '</div>' +
      '<div class="ds-slider-track">' +
        '<span class="ds-slider-end">' + cfg.left + '</span>' +
        '<input type="range" class="ds-slider" min="0" max="4" step="1" value="' + stepIdx + '" ' +
          'data-group="' + idx + '" data-key="' + cfg.key + '" ' +
          'oninput="onDraftSliderChange(this)">' +
        '<span class="ds-slider-end">' + cfg.right + '</span>' +
      '</div>' +
      '<div class="ds-slider-value" id="ds-val-' + idx + '-' + cfg.key + '">' + valueLabel + '</div>' +
    '</div>';
  }

  // Advanced sliders (collapsed by default)
  var advancedHtml = '';
  for (var s = 0; s < DS_ADVANCED_CONFIG.length; s++) {
    var cfg = DS_ADVANCED_CONFIG[s];
    var val = group.settings[cfg.key];
    var stepIdx = Math.round((val === undefined ? 0.5 : val) * 4);
    var valueLabel = cfg.values[stepIdx] || '';
    advancedHtml += '<div class="ds-slider-row">' +
      '<div class="ds-slider-header">' +
        '<span class="ds-slider-label">' + cfg.label + '</span>' +
        '<span class="ds-slider-info" title="' + cfg.tooltip + '">?</span>' +
      '</div>' +
      '<div class="ds-slider-track">' +
        '<span class="ds-slider-end">' + cfg.left + '</span>' +
        '<input type="range" class="ds-slider" min="0" max="4" step="1" value="' + stepIdx + '" ' +
          'data-group="' + idx + '" data-key="' + cfg.key + '" ' +
          'oninput="onDraftSliderChange(this)">' +
        '<span class="ds-slider-end">' + cfg.right + '</span>' +
      '</div>' +
      '<div class="ds-slider-value" id="ds-val-' + idx + '-' + cfg.key + '">' + valueLabel + '</div>' +
    '</div>';
  }

  return '<div class="ds-group" data-group-idx="' + idx + '">' +
    '<div class="ds-group-header">' +
      '<div class="ds-group-title">' + roundLabel + '</div>' +
      removeBtn +
    '</div>' +
    '<div class="ds-sliders">' + slidersHtml + '</div>' +
    '<div class="ds-advanced-toggle" onclick="toggleAdvancedSliders(' + idx + ')">' +
      '<span class="ds-advanced-arrow" id="ds-adv-arrow-' + idx + '">▶</span> Advanced Settings</div>' +
    '<div class="ds-advanced-sliders" id="ds-advanced-' + idx + '" style="display:none">' + advancedHtml + '</div>' +
  '</div>';
}

function onDraftSliderChange(el) {
  var groupIdx = parseInt(el.dataset.group);
  var key = el.dataset.key;
  var stepIdx = parseInt(el.value);
  var normalized = stepIdx * 0.25;  // 0, 0.25, 0.5, 0.75, 1.0

  _dsSettings.round_groups[groupIdx].settings[key] = normalized;
  _dsSettings.active_preset = null;
  updateDraftPresetButtons();

  // Update value label — search both core and advanced configs
  var cfg = DS_SLIDER_CONFIG.find(function(c) { return c.key === key; })
         || DS_ADVANCED_CONFIG.find(function(c) { return c.key === key; });
  var label = cfg ? cfg.values[stepIdx] : '';
  var valEl = document.getElementById('ds-val-' + groupIdx + '-' + key);
  if (valEl) valEl.textContent = label;
}

function toggleAdvancedSliders(idx) {
  var panel = document.getElementById('ds-advanced-' + idx);
  var arrow = document.getElementById('ds-adv-arrow-' + idx);
  if (panel.style.display === 'none') {
    panel.style.display = '';
    arrow.textContent = '▼';
  } else {
    panel.style.display = 'none';
    arrow.textContent = '▶';
  }
}

function updateGroupBounds(idx, newStart, newEnd) {
  var groups = _dsSettings.round_groups;
  var group = groups[idx];

  if (newStart !== null) {
    var s = Math.max(1, parseInt(newStart) || 1);
    group.start = s;
    // Adjust previous group's end if overlapping
    if (idx > 0 && groups[idx - 1].end !== null && groups[idx - 1].end >= s) {
      groups[idx - 1].end = s - 1;
    }
  }
  if (newEnd !== null) {
    var e = Math.max(group.start, parseInt(newEnd) || group.start);
    group.end = e;
    // Adjust next group's start if overlapping
    if (idx < groups.length - 1 && groups[idx + 1].start <= e) {
      groups[idx + 1].start = e + 1;
    }
  }
  _dsSettings.active_preset = null;
  renderDraftSettingsGroups();
  updateDraftPresetButtons();
}

function _defaultSliderSettings() {
  return {upside: 0.5, risk_tolerance: 0.5, balance: 0.5, need: 0.5,
          acc_penalty: 0.5, survival: 0.5,
          personality: 0.5, arsenal: 0.5, contact_floor: 0.5, balance_strength: 0.5};
}

function addDraftRoundGroup() {
  var groups = _dsSettings.round_groups;
  var lastGroup = groups[groups.length - 1];
  // Split the last (catch-all) group
  var splitAt = lastGroup.start + 2;  // Give the new group at least 3 rounds
  var newGroup = {
    start: splitAt,
    end: null,
    settings: _defaultSliderSettings()
  };
  // Existing last group becomes bounded
  lastGroup.end = splitAt - 1;
  groups.push(newGroup);
  _dsSettings.active_preset = null;
  renderDraftSettingsGroups();
  updateDraftPresetButtons();
}

function removeDraftRoundGroup(idx) {
  var groups = _dsSettings.round_groups;
  if (groups.length <= 1) return;

  groups.splice(idx, 1);
  // Ensure last group is catch-all
  groups[groups.length - 1].end = null;
  // Fix gaps: ensure consecutive groups connect
  for (var i = 1; i < groups.length; i++) {
    if (groups[i].start <= groups[i-1].end) {
      groups[i].start = (groups[i-1].end || groups[i-1].start) + 1;
    }
  }
  _dsSettings.active_preset = null;
  renderDraftSettingsGroups();
  updateDraftPresetButtons();
}

function applyDraftPreset(name) {
  if (!_dsPresets || !_dsPresets[name]) return;
  var preset = _dsPresets[name];
  // Apply all slider keys from preset to all groups
  var groups = _dsSettings.round_groups;
  for (var i = 0; i < groups.length; i++) {
    var s = _defaultSliderSettings();
    for (var k in preset) { if (preset.hasOwnProperty(k)) s[k] = preset[k]; }
    groups[i].settings = s;
  }
  _dsSettings.active_preset = name;
  renderDraftSettingsGroups();
  updateDraftPresetButtons();
}

function updateDraftPresetButtons() {
  var active = _dsSettings.active_preset;
  document.querySelectorAll('.ds-preset-btn').forEach(function(btn) {
    btn.classList.toggle('active', btn.dataset.preset === active);
  });
}

function saveDraftSettings(closeAfter) {
  fetch('/api/draft-settings', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({settings: _dsSettings})
  }).then(function(r) { return r.json(); }).then(function(d) {
    if (d.ok) {
      if (closeAfter) closeDraftSettings();
    } else {
      alert('Error saving settings: ' + (d.error || 'Unknown error'));
    }
  }).catch(function() {
    alert('Failed to save settings');
  });
}

function resetDraftSettings() {
  // Reset to default settings (all sliders at midpoint, need slightly lower for early rounds)
  var s1 = _defaultSliderSettings();
  s1.need = 0.25;
  var s2 = _defaultSliderSettings();
  _dsSettings = {
    version: 1,
    round_groups: [
      {start: 1, end: 3, settings: s1},
      {start: 4, end: null, settings: s2}
    ],
    active_preset: 'balanced'
  };
  renderDraftSettingsGroups();
  updateDraftPresetButtons();
}

function copyDraftSettings() {
  var select = document.getElementById('ds-copy-from');
  var fromLeague = select.value;
  if (!fromLeague) { alert('Select a league to copy from'); return; }
  if (!confirm('Copy settings from ' + fromLeague + '? This will overwrite your current settings.')) return;

  fetch('/api/draft-settings/copy', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({from_league: fromLeague})
  }).then(function(r) { return r.json(); }).then(function(d) {
    if (d.ok && d.settings) {
      _dsSettings = d.settings;
      renderDraftSettingsGroups();
      updateDraftPresetButtons();
    } else {
      alert('Error: ' + (d.error || 'Copy failed'));
    }
  }).catch(function() {
    alert('Failed to copy settings');
  });
}

function toggleHideDrafted() {
  document.getElementById('draft-hide-picked-btn').classList.toggle('active');
  applyDraftFilters();
}

function toggleToolFilters() {
  var panel = document.getElementById('draft-tool-filters');
  panel.style.display = panel.style.display === 'none' ? '' : 'none';
  document.getElementById('draft-tool-filter-btn').classList.toggle('active');
}

function clearToolFilters() {
  ['dtf-con','dtf-pow','dtf-eye','dtf-spd','dtf-stf','dtf-mov','dtf-ctrl','dtf-pot','dtf-fv'].forEach(function(id) {
    document.getElementById(id).value = '';
  });
  applyDraftFilters();
}

// Position bucket mapping for needs panel filter
var BUCKET_POS = {
  'C': ['C'], '1B': ['1B'], '2B': ['2B'], '3B': ['3B'], 'SS': ['SS'],
  'LF/RF': ['LF', 'RF', 'COF', 'OF'], 'CF': ['CF'],
  'SP': ['SP'], 'RP': ['RP', 'CL'],
};
var currentPosFilter = '';  // '' = All, 'hit' = Hitters, 'pit' = Pitchers, or specific pos key

function setDraftPosFilter(btn, pos) {
  document.querySelectorAll('.draft-pos-btn').forEach(function(b) { b.classList.remove('active'); });
  btn.classList.add('active');
  currentPosFilter = pos;
  // Sync view for column headers: hit/pit/specific pos
  var view = 'all';
  if (pos === 'hit') view = 'hit';
  else if (pos === 'pit' || pos === 'SP' || pos === 'RP') view = 'pit';
  else if (pos && BUCKET_POS[pos] && !['SP','RP'].includes(pos)) view = 'hit';
  renderDraftBoard(view);
}

function renderDraftBoard(view) {
  currentDraftView = view;
  draftSortState = null;  // reset sort when view changes
  var thead = document.getElementById('draft-thead');
  if (!thead) return;
  document.querySelectorAll('.draft-board-controls .draft-needs-bar .draft-pos-btn').forEach(function(b) { b.classList.toggle('active', b.dataset.pos === currentPosFilter); });
  var base = '<th class="dd-cmp-th" title="Compare" aria-label="Compare">⚖</th><th data-sort="num">Rk</th><th data-sort="str">Pos</th><th data-sort="str" class="left">Name</th>' +
    '<th data-sort="num">Age</th><th data-sort="str">Lvl</th><th data-sort="num">Ovr</th><th data-sort="num">Pot</th><th data-sort="str">FV</th><th data-sort="num" title="Risk-adjusted surplus value over 6 years of team control. Hover cells for raw (undiscounted) value.">$Val</th><th data-sort="str">Acc</th>';
  if (view === 'hit') {
    thead.innerHTML = '<tr>' + base +
      '<th data-sort="str">Bat</th><th data-sort="str">Thr</th>' +
      '<th data-sort="num" class="col-sep">Con</th><th data-sort="num">Gap</th><th data-sort="num">Pow</th>' +
      '<th data-sort="num">Eye</th><th data-sort="num">Spd</th>' +
      '<th data-sort="num" class="col-sep">C</th><th data-sort="num">1B</th><th data-sort="num">2B</th><th data-sort="num">3B</th>' +
      '<th data-sort="num">SS</th><th data-sort="num">LF</th><th data-sort="num">CF</th><th data-sort="num">RF</th>' +
      '<th data-sort="num" class="col-sep">IFR</th><th data-sort="num">IFA</th><th data-sort="num">OFR</th><th data-sort="num">OFA</th>' +
      '<th data-sort="num">CBlk</th><th data-sort="num">CFrm</th>' +
      '<th data-sort="str" class="col-sep">W/E</th><th data-sort="str">Lead</th><th data-sort="str">Int</th></tr>';
  } else if (view === 'pit') {
    thead.innerHTML = '<tr>' + base +
      '<th data-sort="str">Thr</th>' +
      '<th data-sort="num" class="col-sep">Stf</th><th data-sort="num">Mov</th><th data-sort="num">Ctrl</th>' +
      '<th data-sort="str">Vel</th><th data-sort="num">Stm</th>' +
      '<th data-sort="num" class="col-sep">FB</th><th data-sort="num">SI</th><th data-sort="num">CB</th>' +
      '<th data-sort="num">SL</th><th data-sort="num">CH</th><th data-sort="num">CUT</th>' +
      '<th data-sort="num">SPL</th><th data-sort="num">FRK</th><th data-sort="num">CC</th>' +
      '<th data-sort="num">SCR</th><th data-sort="num">KC</th><th data-sort="num">KN</th><th data-sort="num">#P</th>' +
      '<th data-sort="str" class="col-sep">W/E</th><th data-sort="str">Lead</th><th data-sort="str">Int</th></tr>';
  } else {
    thead.innerHTML = '<tr>' + base + '<th data-sort="str">Bat</th><th data-sort="str">Thr</th><th data-sort="num" class="col-sep" title="P(Contributor): peaks at an FV 40+ role (0.5+ WAR)">C%</th><th data-sort="num" title="P(Regular): peaks at an FV 50+ role (2.0+ WAR)">R%</th><th data-sort="num" title="P(Star): peaks at an FV 60+ role (about 4.2+ WAR). -- = none of his outcomes reaches the star line (FV 60).">Star%</th><th data-sort="num" title="Bust: peaks below an FV 40 role (under 0.5 WAR)">Bust%</th><th data-sort="num" title="Upside: 1 in 10 chance he reaches this grade or better (never below his FV), on FV&#39;s 5-point grade, with the risk label (how far Upside sits above FV: Low under 3, Medium 3-6, High 6-10, Very High 10-14, Extreme 14+)">Upside</th><th data-sort="str" title="His outcomes by grade: Bust red, the grades holding half or more of his outcomes bright, the rest dim; the diamond is FV, the gold tick Upside">Range</th><th data-sort="str">Profile</th><th data-sort="num" class="col-sep" title="Expected draft round based on POT rank">ExpRd</th><th data-sort="str" title="Value gap vs other GMs">ADP</th></tr>';
  }
  applyDraftFilters();
  initDraftSort();
}

// Column-key map for draft table sort (by header text)
var DRAFT_SORT_MAP = {
  'Rk': 'rank', 'Pos': 'pos', 'Name': 'name', 'Age': 'age', 'Lvl': 'type',
  'Ovr': 'ovr', 'Pot': 'pot', 'FV': 'fv', '$Val': 'surplus', 'Acc': 'acc',
  'ExpRd': 'exp_round',
  'C%': 'contrib_pct', 'R%': 'regular_pct', 'Star%': 'allstar_pct', 'Bust%': 'bust_pct', 'Upside': 'upper_tail'
};

function _draftSortVal(p, key) {
  switch(key) {
    case 'rank': return p.rank;
    case 'age': return p.age;
    case 'ovr': return p.ovr;
    case 'pot': return p.pot;
    case 'fv': return p.fv;
    case 'surplus': return p.surplus || 0;
    case 'exp_round': return (p.adp && p.adp.exp_round) || 99;
    case 'contrib_pct': return p.outcome && p.outcome.thresholds ? (p.outcome.thresholds.Contributor || 0) : 0;
    case 'regular_pct': return p.outcome && p.outcome.thresholds ? (p.outcome.thresholds.Regular || 0) : 0;
    case 'allstar_pct': return p.outcome && p.outcome.thresholds ? (p.outcome.thresholds.Star || 0) : 0;
    case 'bust_pct': return p.outcome && p.outcome.thresholds ? (1 - (p.outcome.thresholds.Contributor || 0)) : 1;
    case 'upper_tail': return p.fv_if_works != null ? p.fv_if_works : 0;
    default: return 0;
  }
}

function initDraftSort() {
  var table = document.getElementById('draft-table');
  if (!table) return;
  table.querySelectorAll('th[data-sort]').forEach(function(th) {
    th.style.cursor = 'pointer';
    // Remove old listeners by cloning
    var newTh = th.cloneNode(true);
    th.parentNode.replaceChild(newTh, th);
    newTh.addEventListener('click', function() {
      var text = this.textContent.trim();
      var key = DRAFT_SORT_MAP[text];
      if (!key) {
        // Fall back to generic DOM sort for tool columns (Con, Pow, etc.)
        sortTable(this);
        return;
      }
      // Toggle direction: if same key, flip; if new key, start ascending
      var newDir;
      if (draftSortState && draftSortState.key === key) {
        newDir = -draftSortState.dir;
      } else {
        newDir = 1;
      }
      draftSortState = {key: key, dir: newDir};
      // Update visual indicators
      table.querySelectorAll('th').forEach(function(h) { h.classList.remove('sort-asc', 'sort-desc'); });
      this.classList.add(newDir === 1 ? 'sort-asc' : 'sort-desc');
      applyDraftFilters();
    });
  });
}

function applyDraftFilters() {
  var tbody = document.getElementById('draft-tbody');
  if (!tbody) return;
  var search = (document.getElementById('draft-search').value || '').toLowerCase();
  var hideBtn = document.getElementById('draft-hide-picked-btn'), hidePicked = !!(hideBtn && hideBtn.classList.contains('active'));
  var levelFilter = document.getElementById('draft-level-filter').value;
  var view = currentDraftView;
  var posFilter = currentPosFilter;

  // Tool filter values (potential ratings)
  var tfCon = parseInt(document.getElementById('dtf-con').value) || 0;
  var tfPow = parseInt(document.getElementById('dtf-pow').value) || 0;
  var tfEye = parseInt(document.getElementById('dtf-eye').value) || 0;
  var tfSpd = parseInt(document.getElementById('dtf-spd').value) || 0;
  var tfStf = parseInt(document.getElementById('dtf-stf').value) || 0;
  var tfMov = parseInt(document.getElementById('dtf-mov').value) || 0;
  var tfCtrl = parseInt(document.getElementById('dtf-ctrl').value) || 0;
  var tfPot = parseInt(document.getElementById('dtf-pot').value) || 0;
  var tfFv = parseInt(document.getElementById('dtf-fv').value) || 0;

  var filtered = DRAFT_POOL.filter(function(p) {
    var isPit = p.pos === 'SP' || p.pos === 'RP' || p.pos === 'CL';
    if (view === 'hit' && isPit) return false;
    if (view === 'pit' && !isPit) return false;
    if (search && p.name.toLowerCase().indexOf(search) < 0) return false;
    if (hidePicked && draftPicks[p.pid]) return false;
    if (levelFilter && p.type.toLowerCase() !== levelFilter) return false;
    // Specific position filter from needs panel — use bucket (projected position)
    if (posFilter && BUCKET_POS[posFilter]) {
      if (BUCKET_POS[posFilter].indexOf(p.bucket) < 0) return false;
    }
    // Tool threshold filters (use potential ratings [1] for hitters/pitchers)
    if (tfPot && p.pot < tfPot) return false;
    if (tfFv && p.fv < tfFv) return false;
    var t = p.tools;
    if (t) {
      if (!isPit) {
        if (tfCon && (!t.con || t.con[1] < tfCon)) return false;
        if (tfPow && (!t.pow || t.pow[1] < tfPow)) return false;
        if (tfEye && (!t.eye || t.eye[1] < tfEye)) return false;
        if (tfSpd && t.spd < tfSpd) return false;
      } else {
        if (tfStf && (!t.stf || t.stf[1] < tfStf)) return false;
        if (tfMov && (!t.mov || t.mov[1] < tfMov)) return false;
        if (tfCtrl && (!t.ctrl || t.ctrl[1] < tfCtrl)) return false;
      }
    }
    return true;
  });

  // Apply sort if active
  if (draftSortState) {
    var sk = draftSortState.key;
    var sd = draftSortState.dir;
    filtered.sort(function(a, b) {
      if (sk === 'name') return sd * a.name.localeCompare(b.name);
      if (sk === 'pos') return sd * (a.pos || '').localeCompare(b.pos || '');
      if (sk === 'type') return sd * (a.type || '').localeCompare(b.type || '');
      if (sk === 'acc') return sd * (a.acc || '').localeCompare(b.acc || '');
      if (sk === 'allstar_pct') {   // "--" (ceiling below the star line) sorts below every number
        var ca = a.outcome && a.outcome.star_capped, cb = b.outcome && b.outcome.star_capped;
        if (ca !== cb) return ca ? 1 : -1;
      }
      return (_draftSortVal(a, sk) - _draftSortVal(b, sk)) * sd;
    });
  }

  var rowsHtml = [];
  filtered.forEach(function(p) {
    var picked = draftPicks[p.pid];
    var isMine = picked && picked.tid === MY_TEAM_ID;
    var cls = 'draft-row' + (picked ? ' draft-picked' : '') + (isMine ? ' draft-mine' : '');
    var isPit = p.pos === 'SP' || p.pos === 'RP' || p.pos === 'CL';
    var posNote = p.pos_note ? ' <span class="draft-pos-note" title="Defense suggests ' + p.pos_note + '">→' + p.pos_note + '</span>' : '';
    var tr = '<tr class="' + cls + '" tabindex="0" data-pid="' + p.pid + '" data-rank="' + p.rank + '" data-fv="' + p.fv_str + '">';
    var cmpChecked = compareSlots.indexOf(p.pid) >= 0;
    var cmpDisabled = !cmpChecked && compareSlots.length >= 2;
    tr += '<td class="dd-cmp-td"><input type="checkbox" class="dd-cmp-cb" aria-label="Compare ' + LeagueTabs.escapeHtml(p.name) + '" data-pid="' + p.pid + '"' + (cmpChecked ? ' checked' : '') + (cmpDisabled ? ' disabled' : '') + '></td>';
    tr += '<td>' + p.rank + '</td>';
    tr += '<td>' + p.pos + posNote + '</td>';
    var flags = '';
    if (p.acc === 'L') flags += ' <span class="draft-flag draft-flag-acc" title="Low accuracy — development uncertain">⚠</span>';
    if (p.bust_pct != null) {
      if (p.bust_pct >= _DP.BUST_FLAG_PCT && p.fv >= _DP.BUST_FLAG_MIN_FV) flags += ' <span class="draft-flag draft-flag-risk" title="Bust risk: ' + Math.round(p.bust_pct) + '% chance he never becomes a big-league part-timer (flag: ' + _DP.BUST_FLAG_PCT + '%+ on a prospect graded FV ' + _DP.BUST_FLAG_MIN_FV + ' or better)">☠</span>';
    }
    tr += '<td class="left"><a class="player-link" href="/player/' + p.pid + '">' + p.name + '</a>' + flags + '</td>';
    tr += '<td>' + p.age + '</td><td>' + lvlPill(p.type) + '</td>';
    tr += gtd(p.ovr) + gtd(p.pot) + '<td>' + fvPill(p.fv_str) + '</td>';
    tr += '<td class="text-dim" style="font-size:12px" data-sort-value="' + (p.surplus || 0) + '" title="Adj: ' + fmtSurplus(p.surplus) + ' · Upside: ' + fmtSurplus(p.raw_surplus) + '">' + fmtSurplus(p.surplus) + '</td>';
    tr += '<td>' + charPill(p.acc) + '</td>';
    if (view === 'hit' && !isPit) {
      var t = p.tools;
      var d = p.defense || {};
      var fl = p.field || {};
      tr += '<td>' + (p.bats||'') + '</td><td>' + (p.throws||'') + '</td>';
      tr += '<td class="col-sep ' + gradeClr(t.con[1]) + '">' + t.con[1] + '</td>';
      tr += gtd(t.gap[1]) + gtd(t.pow[1]) + gtd(t.eye[1]) + gtd(t.spd);
      ['C','1B','2B','3B','SS','LF','CF','RF'].forEach(function(pos) {
        var v = d[pos];
        tr += v ? '<td class="' + (pos==='C' ? 'col-sep ' : '') + gradeClr(v) + '">' + v + '</td>' : '<td' + (pos==='C' ? ' class="col-sep"' : '') + '>-</td>';
      });
      // Fielding ratings
      ['ifr','ifa','ofr','ofa','cblk','cfrm'].forEach(function(k, i) {
        var v = fl[k];
        tr += v && v > 20 ? '<td class="' + (i===0 ? 'col-sep ' : '') + gradeClr(v) + '">' + v + '</td>' : '<td' + (i===0 ? ' class="col-sep"' : '') + '>-</td>';
      });
      tr += '<td class="col-sep">' + charPill(p.we) + '</td><td>' + charPill(p.lead) + '</td><td>' + charPill(p.int) + '</td>';
    } else if (view === 'pit' && isPit) {
      var t = p.tools;
      var pt = t.pitches || {};
      tr += '<td>' + (p.throws||'') + '</td>';
      tr += '<td class="col-sep ' + gradeClr(t.stf[1]) + '">' + t.stf[1] + '</td>';
      tr += gtd(t.mov[1]) + gtd(t.ctrl[1]);
      tr += '<td>' + (t.vel || '-') + '</td>' + gtd(t.stm);
      ['FB','SI','CB','SL','CH','CUT','SPL','FRK','CC','SCR','KC','KN'].forEach(function(pn) {
        var v = pt[pn];
        tr += v ? '<td class="' + (pn==='FB' ? 'col-sep ' : '') + gradeClr(v) + '">' + v + '</td>' : '<td' + (pn==='FB' ? ' class="col-sep"' : '') + '>-</td>';
      });
      tr += '<td>' + t.num_pitches + '</td>';
      tr += '<td class="col-sep">' + charPill(p.we) + '</td><td>' + charPill(p.lead) + '</td><td>' + charPill(p.int) + '</td>';
    } else {
      // All view - B/T + outcome probabilities + ADP
      tr += '<td>' + (p.bats||'') + '</td><td>' + (p.throws||'') + '</td>';
      var oc = p.outcome && p.outcome.thresholds || {};
      tr += '<td class="col-sep">' + (oc.Contributor ? Math.round(oc.Contributor*100) + '%' : '-') + '</td>';
      tr += '<td>' + (oc.Regular ? Math.round(oc.Regular*100) + '%' : '-') + '</td>';
      var starCapped = p.outcome && p.outcome.star_capped;
      tr += '<td' + (starCapped ? ' title="-- = none of his outcomes reaches the star line (FV 60)."' : '') + '>' + (starCapped ? '--' : (oc.Star ? Math.round(oc.Star*100) + '%' : '-')) + '</td>';
      tr += '<td>' + bustPct(p.outcome, p) + '</td>';
      tr += (p.fv_if_works != null)
        ? '<td data-sort-value="' + p.fv_if_works + '" title="Upside ' + upside5(p) + ': 1 in 10 chance he reaches this grade or better' + (p.upside ? ' · ' + p.upside + ' risk' : '') + '">' + upside5(p) + (p.upside ? ' <span class="text-dim" style="font-size:10px">' + p.upside + '</span>' : '') + '</td>'
        : '<td>-</td>';
      tr += '<td>' + chipHTML(p.chip) + '</td>';
      tr += '<td>' + profilePill(p.outcome, p) + '</td>';
      var adp = p.adp || {};
      tr += '<td class="col-sep" data-sort-value="' + (adp.exp_round || 99) + '">' + (adp.exp_round ? 'Rd' + adp.exp_round : '-') + '</td>';
      tr += '<td>' + adpLabel(adp.label) + '</td>';
    }
    tr += '</tr>';
    rowsHtml.push(tr);
  });

  LeagueDraftHelpers.renderDraftRowsBatched(tbody, rowsHtml);
  var onRowSelect = function(pid, row) { if (compareSlots.length > 0) { compareSlots = []; document.querySelectorAll('.dd-cmp-cb').forEach(function(cb) { cb.checked = false; cb.disabled = false; }); var clr = document.getElementById('dd-clear-btn'); if (clr) clr.style.display = 'none'; } tbody.querySelectorAll('.draft-row').forEach(function(r) { r.classList.remove('selected'); }); row.classList.add('selected'); showDraftDetail(pid); };
  LeagueDraftHelpers.bindDraftTbodyDelegation(tbody, {
    onCompareToggle: function(pid, checked) { if (checked) { if (compareSlots.length < 2 && compareSlots.indexOf(pid) < 0) compareSlots.push(pid); } else { compareSlots = compareSlots.filter(function(p) { return p !== pid; }); } updateCompareState(); },
    onRowSelect: onRowSelect,
  });
  if (!tbody.dataset.ltKb) { tbody.dataset.ltKb = '1'; tbody.addEventListener('keydown', function(e) { if ((e.key === 'Enter' || e.key === ' ') && !/^(A|INPUT|BUTTON)$/.test(e.target.tagName)) { var r = e.target.closest('.draft-row'); if (r) { e.preventDefault(); onRowSelect(parseInt(r.dataset.pid, 10), r); } } }); }
}

var compareSlots = [];

function updateCompareState() {
  // Disable unchecked boxes when 2 are selected
  document.querySelectorAll('.dd-cmp-cb').forEach(function(cb) {
    var pid = parseInt(cb.dataset.pid);
    if (compareSlots.indexOf(pid) < 0) {
      cb.disabled = compareSlots.length >= 2;
    }
  });
  // Show clear button
  document.getElementById('dd-clear-btn').style.display = compareSlots.length > 0 ? '' : 'none';
  // Render
  if (compareSlots.length === 2) {
    showCompare(compareSlots[0], compareSlots[1]);
  } else if (compareSlots.length === 1) {
    showDraftDetail(compareSlots[0]);
  } else {
    var content = document.getElementById('draft-detail-content');
    var placeholder = document.getElementById('draft-detail-placeholder');
    content.style.display = 'none';
    placeholder.style.display = '';
  }
}

function clearCompare() {
  compareSlots = [];
  document.querySelectorAll('.dd-cmp-cb').forEach(function(cb) {
    cb.checked = false;
    cb.disabled = false;
  });
  updateCompareState();
}

function showCompare(pidA, pidB) {
  var content = document.getElementById('draft-detail-content');
  var placeholder = document.getElementById('draft-detail-placeholder');

  function fetchDetail(pid) {
    if (draftDetailRaw[pid]) return Promise.resolve(draftDetailRaw[pid]);
    return fetch('/api/draft-detail/' + pid).then(function(r) { return r.json(); }).then(function(d) {
      draftDetailRaw[pid] = d;
      return d;
    });
  }

  function renderOne(d) {
    function gc(v) { return v ? gradeClr(v) : ''; }
    function cv(v) { return v ? '<td class="' + gc(v) + '">' + v + '</td>' : '<td>-</td>'; }

    var h = '<div class="dd-header">' + d.pos + ' <strong>' + d.name + '</strong> (' + d.age + ') ' +
      'B/T ' + (d.bats||'?') + '/' + (d.throws||'?') +
      ' Ovr <span class="' + gc(d.ovr) + '">' + d.ovr + '</span>' +
      ' Pot <span class="' + gc(d.pot) + '">' + d.pot + '</span>' +
      ' Acc <span class= + charClr(d.acc) + >' + (d.acc||'?') + '</span>' +
      (d.inj && d.inj !== 'Normal' ? ' Inj ' + d.inj : '') +
      ' <a href="/player/' + d.pid + '" class="ext-link">↗</a></div>';

    h += '<div class="dd-grids">';
    var t = d.tools;
    h += '<table class="dd-grid"><thead><tr><td></td>';
    t.labels.forEach(function(l) { h += '<th>' + l + '</th>'; });
    h += '</tr></thead><tbody><tr><td class="dd-rl">Pot</td>';
    t.pot.forEach(function(v) { h += cv(v); });
    h += '</tr><tr><td class="dd-rl">Cur</td>';
    t.cur.forEach(function(v) { h += cv(v); });
    h += '</tr></tbody></table>';

    if (d.is_pitcher) {
      if (d.pitches && d.pitches.length) {
        h += '<table class="dd-grid"><thead><tr><td>Pitches</td><th>Cur</th><th>Pot</th></tr></thead><tbody>';
        d.pitches.forEach(function(p) {
          h += '<tr><td class="dd-rl">' + p.name + '</td>' + cv(p.cur) + cv(p.pot) + '</tr>';
        });
        h += '</tbody></table>';
      }
      h += '<table class="dd-grid"><thead><tr><th colspan="2">Misc</th></tr></thead><tbody>';
      if (d.misc.vel) h += '<tr><td class="dd-rl">Velo</td><td>' + d.misc.vel + '</td></tr>';
      h += '<tr><td class="dd-rl">Stam</td>' + cv(d.misc.stm) + '</tr>';
      h += '<tr><td class="dd-rl">Hold</td>' + cv(d.misc.hold) + '</tr>';
      h += '</tbody></table>';
      h += '<table class="dd-grid"><thead><tr><th colspan="2">Character</th></tr></thead><tbody>';
      h += '<tr><td class="dd-rl">W/E</td>' + ctd(d.we) + '</tr>';
      h += '<tr><td class="dd-rl">Leader</td>' + ctd(d.lead) + '</tr>';
      h += '<tr><td class="dd-rl">Loyalty</td>' + ctd(d.loy) + '</tr>';
      h += '<tr><td class="dd-rl">Greed</td>' + ctd(d.greed, true) + '</tr>';
      h += '<tr><td class="dd-rl">Intel</td>' + ctd(d.int) + '</tr>';
      h += '</tbody></table>';
    } else {
      var rn = d.running;
      h += '<table class="dd-grid"><thead><tr><th colspan="2">Run/Bunt</th></tr></thead><tbody>';
      for (var i = 0; i < rn.labels.length; i++) {
        h += '<tr><td class="dd-rl">' + rn.labels[i] + '</td>' + cv(rn.vals[i]) + '</tr>';
      }
      h += '</tbody></table>';
      var fl = d.fielding;
      h += '<table class="dd-grid"><thead><tr><td>Field</td>';
      fl.cols.forEach(function(c) { h += '<th>' + c + '</th>'; });
      h += '</tr></thead><tbody>';
      h += '<tr><td class="dd-rl">Range</td>'; fl.range.forEach(function(v) { h += cv(v); }); h += '</tr>';
      h += '<tr><td class="dd-rl">Error</td>'; fl.error.forEach(function(v) { h += cv(v); }); h += '</tr>';
      h += '<tr><td class="dd-rl">Arm</td>'; fl.arm.forEach(function(v) { h += cv(v); }); h += '</tr>';
      if (fl.tdp) h += '<tr><td class="dd-rl">TDP</td><td></td>' + cv(fl.tdp) + '<td></td></tr>';
      if (fl.c_blk) h += '<tr><td class="dd-rl">C Blk</td>' + cv(fl.c_blk) + '<td></td><td></td></tr>';
      if (fl.c_frm) h += '<tr><td class="dd-rl">C Frm</td>' + cv(fl.c_frm) + '<td></td><td></td></tr>';
      h += '</tbody></table>';
      var pos = d.positions;
      if (pos && Object.keys(pos).length) {
        var pk = Object.keys(pos);
        h += '<table class="dd-grid"><thead><tr><td>Pos</td>';
        pk.forEach(function(p) { h += '<th>' + p + '</th>'; });
        h += '</tr></thead><tbody><tr><td class="dd-rl">Cur</td>';
        pk.forEach(function(p) { h += cv(pos[p][0]); });
        h += '</tr><tr><td class="dd-rl">Pot</td>';
        pk.forEach(function(p) { h += cv(pos[p][1]); });
        h += '</tr></tbody></table>';
      }
      h += '<table class="dd-grid"><thead><tr><th colspan="2">Character</th></tr></thead><tbody>';
      h += '<tr><td class="dd-rl">W/E</td>' + ctd(d.we) + '</tr>';
      h += '<tr><td class="dd-rl">Leader</td>' + ctd(d.lead) + '</tr>';
      h += '<tr><td class="dd-rl">Loyalty</td>' + ctd(d.loy) + '</tr>';
      h += '<tr><td class="dd-rl">Greed</td>' + ctd(d.greed, true) + '</tr>';
      h += '<tr><td class="dd-rl">Intel</td>' + ctd(d.int) + '</tr>';
      h += '</tbody></table>';
    }
    h += '</div>';
    return h;
  }

  Promise.all([fetchDetail(pidA), fetchDetail(pidB)]).then(function(results) {
    var dA = results[0], dB = results[1];

    // Bar fills 20-80 scale → 0-100% width
    function barPct(v) { return v ? Math.min(100, Math.max(0, (v - 20) / 60 * 100)) : 0; }

    function barRow(label, a, b) {
      var pA = barPct(a), pB = barPct(b);
      var cA = a ? gradeClr(a) : '', cB = b ? gradeClr(b) : '';
      var winA = a && b && a > b, winB = a && b && b > a;
      var dimA = winB ? ' dd-bar-dim' : '', dimB = winA ? ' dd-bar-dim' : '';
      var delta = (a && b && a !== b) ? Math.abs(a - b) : 0;
      var numA = a || '—';
      var numB = b || '—';
      var delta = (a && b && a !== b) ? Math.abs(a - b) : 0;
      var dBadgeA = (winA && delta) ? '<span class="dd-bar-delta-tip">+' + delta + '</span>' : '';
      var dBadgeB = (winB && delta) ? '<span class="dd-bar-delta-tip dd-bar-delta-r">+' + delta + '</span>' : '';
      return '<tr class="dd-bar-row">' +
        '<td class="dd-bar-left">' +
          '<div class="dd-bar-wrap dd-bar-wrap-l">' +
            '<span class="dd-bar-num ' + cA + (winA ? ' dd-bar-win' : '') + '">' + (a||'—') + '</span>' +
            '<div class="dd-bar-track">' +
              '<div class="dd-bar-fill dd-bar-fill-l ' + cA + dimA + '" style="width:' + pA + '%"></div>' +
              dBadgeA +
            '</div>' +
          '</div>' +
        '</td>' +
        '<td class="dd-bar-label">' + label + '</td>' +
        '<td class="dd-bar-right">' +
          '<div class="dd-bar-wrap dd-bar-wrap-r">' +
            '<span class="dd-bar-num ' + cB + (winB ? ' dd-bar-win' : '') + '">' + (b||'—') + '</span>' +
            '<div class="dd-bar-track">' +
              '<div class="dd-bar-fill dd-bar-fill-r ' + cB + dimB + '" style="width:' + pB + '%"></div>' +
              dBadgeB +
            '</div>' +
          '</div>' +
        '</td>' +
      '</tr>';
    }

    function charRow(label, a, b, isGreed) {
      var cA = isGreed ? charClrGreed(a) : charClr(a);
      var cB = isGreed ? charClrGreed(b) : charClr(b);
      return '<tr class="dd-bar-row">' +
        '<td class="dd-bar-left" style="text-align:right"><span class="dd-bar-char ' + cA + '">' + (a||'—') + '</span></td>' +
        '<td class="dd-bar-label">' + label + '</td>' +
        '<td class="dd-bar-right" style="text-align:left"><span class="dd-bar-char ' + cB + '">' + (b||'—') + '</span></td>' +
      '</tr>';
    }

    function section(title, rows) {
      if (!rows.length) return '';
      return '<tr class="dd-bar-section"><td colspan="3">' + title + '</td></tr>' + rows.join('');
    }

    var h = '<div class="dd-compare-bars">';
    h += '<table class="dd-bar-table">';

    // Header row with player names
    h += '<thead><tr>' +
      '<th class="dd-bar-left dd-bar-name"><a href="/player/' + dA.pid + '" class="player-link">' + dA.pos + ' ' + dA.name + '</a> <span class="text-dim">(' + dA.age + ')</span></th>' +
      '<th class="dd-bar-label"></th>' +
      '<th class="dd-bar-right dd-bar-name"><a href="/player/' + dB.pid + '" class="player-link">' + dB.pos + ' ' + dB.name + '</a> <span class="text-dim">(' + dB.age + ')</span></th>' +
      '</tr></thead>';

    h += '<tbody>';

    // Ovr / Pot summary
    h += section('Overview', [
      barRow('Ovr', dA.ovr, dB.ovr),
      barRow('Pot', dA.pot, dB.pot),
    ]);

    // Tools (Pot)
    var tA = dA.tools, tB = dB.tools;
    var toolRows = tA.labels.map(function(label, i) {
      return barRow(label, tA.pot[i], tB.pot[i]);
    });
    h += section('Tools (Pot)', toolRows);

    // Pitches
    if (dA.is_pitcher && dB.is_pitcher) {
      var pitchMap = {};
      (dA.pitches || []).forEach(function(p) { pitchMap[p.name] = [p.pot, null]; });
      (dB.pitches || []).forEach(function(p) {
        if (pitchMap[p.name]) pitchMap[p.name][1] = p.pot;
        else pitchMap[p.name] = [null, p.pot];
      });
      var pitchRowsArr = Object.keys(pitchMap).map(function(name) {
        return barRow(name, pitchMap[name][0], pitchMap[name][1]);
      });
      h += section('Pitches (Pot)', pitchRowsArr);
    }

    // Defense positions (hitters)
    if (!dA.is_pitcher && !dB.is_pitcher) {
      var allPos = {};
      [dA.positions, dB.positions].forEach(function(pos, si) {
        Object.keys(pos || {}).forEach(function(p) {
          if (!allPos[p]) allPos[p] = [null, null];
          allPos[p][si] = pos[p][1];
        });
      });
      var posRowsArr = Object.keys(allPos).map(function(p) {
        return barRow(p, allPos[p][0], allPos[p][1]);
      });
      h += section('Defense (Pot)', posRowsArr);
    }

    // Character
    h += section('Character', [
      charRow('W/E', dA.we, dB.we, false),
      charRow('Leader', dA.lead, dB.lead, false),
      charRow('Greed', dA.greed, dB.greed, true),
      charRow('Intel', dA.int, dB.int, false),
      charRow('Acc', dA.acc, dB.acc, false),
    ]);

    h += '</tbody></table></div>';
    placeholder.style.display = 'none';
    content.style.display = 'block';
    content.innerHTML = h;
  });
}

var draftDetailRaw = {};

function showDraftDetail(pid) {
  var content = document.getElementById('draft-detail-content');
  var placeholder = document.getElementById('draft-detail-placeholder');
  if (draftDetailCache[pid]) {
    placeholder.style.display = 'none'; content.style.display = 'block';
    content.innerHTML = draftDetailCache[pid]; return;
  }
  fetch('/api/prospect/' + pid).then(function(resp) {
    if (resp.ok) return resp.json();
    // Amateur draft prospects aren't in prospect_fv — fall back to draft-detail
    return fetch('/api/draft-detail/' + pid).then(function(r) { return r.json(); }).then(function(d) {
      if (!d || d.error) return null;
      // Adapt draft-detail shape to renderPanel shape
      var t = d.tools;
      d.tools = t.labels.map(function(name, i) { return {name: name, cur: t.cur[i], fut: t.pot[i]}; });
      if (d.positions) {
        d.defense = Object.keys(d.positions).map(function(pos) {
          return {pos: pos, cur: d.positions[pos][0], fut: d.positions[pos][1]};
        });
      }
      d.bucket = d.pos;
      d.team = '—'; d.team_name = ''; d.level = 'Amateur';
      d.fv = null; d.fv_str = '—'; d.eta = '—'; d.surplus = 0;
      // Fill FV from DRAFT_POOL if available
      var pp = DRAFT_POOL.find(function(p) { return p.pid === pid; });
      if (pp) { d.fv = pp.fv; d.fv_str = pp.fv_str; d.surplus = pp.surplus; }
      return d;
    });
  }).then(function(d) {
    if (!d) { placeholder.style.display = ''; content.style.display = 'none'; return; }
    var rendered = renderPanel(d);
    draftDetailCache[pid] = rendered;
    placeholder.style.display = 'none'; content.style.display = 'block';
    content.innerHTML = rendered;
  });
}

function renderMyPicks(allPicks) {
  var el = document.getElementById('my-picks-list');
  if (!el) return;
  var myPicks = (allPicks || []).filter(function(p) { return p.tid === MY_TEAM_ID; });
  if (!myPicks.length) { el.innerHTML = '<p class="text-dim">No picks yet</p>'; return; }
  var poolMap = {};
  DRAFT_POOL.forEach(function(p) { poolMap[p.pid] = p; });
  el.innerHTML = myPicks.map(function(p) {
    var pp = poolMap[p.pid];
    var rank = pp ? pp.rank : '?';
    var fv = pp ? pp.fv_str : '?';
    return '<div class="my-pick-row"><span class="my-pick-rd">R' + p.round + '.' + p.pick + '</span> ' +
      '<a class="player-link" href="/player/' + p.pid + '">' + p.name + '</a> ' +
      '<span class="text-dim">' + p.pos + ' · #' + rank + ' · FV ' + fv + '</span></div>';
  }).join('');
}

function clearDraftPicks() {
  draftPicks = {};
  if (DRAFT_PICKS_KEY) { try { localStorage.removeItem(DRAFT_PICKS_KEY); } catch(e) {} }
  renderMyPicks([]);
  var statusEl = document.getElementById('draft-status');
  if (statusEl) statusEl.textContent = '0 picks (cleared)';
  applyDraftFilters();
}

function updateDraftPicks(btn) {
  if (!btn) btn = document.querySelector('[onclick*="updateDraftPicks"]');
  if (!btn) return;
  btn.disabled = true; btn.textContent = 'Updating…';
  fetch('/api/draft-picks').then(function(r) { return r.json(); }).then(function(data) {
    var statusEl = document.getElementById('draft-status');
    if (data.stale) {
      if (statusEl) statusEl.textContent = 'Prior draft complete · 0 active picks';
      btn.disabled = false; btn.textContent = '⟳ Update Picks';
      return;
    }
    var newCount = 0;
    (data.picks || []).forEach(function(p) {
      if (!draftPicks[p.pid]) newCount++;
      draftPicks[p.pid] = p;
    });
    saveDraftPicks();
    renderMyPicks(Object.values(draftPicks));
    if (statusEl) statusEl.textContent =
      (data.picks || []).length + ' picks' + (newCount ? ' · ' + newCount + ' new' : '');
    btn.disabled = false; btn.textContent = '⟳ Update Picks';
    applyDraftFilters();
  }).catch(function() { btn.disabled = false; btn.textContent = '⟳ Update Picks'; });
}

LeagueTabs.register('draft', {
  label: 'Draft', container: '#draft-panel-status', skeleton: { rows: 8, toolbar: true },
  load(ctx) { var b = document.getElementById('draft-panel-body'); if (b) b.classList.add('lt-hidden'); return fetch('/api/league/draft', { signal: ctx.signal }).then(function(r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }); },
  render(data, ctx) {
    var b = document.getElementById('draft-panel-body'), pool = (data && data.draft_pool) || {}, players = Array.isArray(pool.players) ? pool.players : [], picks = Array.isArray(pool.picks) ? pool.picks : [];
    DRAFT_POOL = players; draftPicks = {}; compareSlots = []; draftDetailCache = {}; currentPosFilter = '';
    if (!players.length) { if (b) b.classList.add('lt-hidden'); ctx.container.innerHTML = LeagueDraftHelpers.renderDraftToolbarAndNeeds(null, 'no_data', 0, 0, {}).replace('📁 ', ''); return; }
    ctx.container.innerHTML = ''; _hydrateDraftPicksStorage(pool.year, picks);
    LeagueDraftHelpers.renderDraftToolbarAndNeeds(b ? b.querySelector('.draft-board-controls') : null, pool.state || 'uploaded', players.length, picks.length, (data && data.draft_depth) || {});
    if (b) b.classList.remove('lt-hidden'); renderMyPicks(Object.values(draftPicks)); renderDraftBoard('all');
  },
});
