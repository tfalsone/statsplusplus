/* Batched Draft DOM & toolbar/needs helpers (#142 slice 3e-1). Zero inline Jinja, :root tokens only. */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  root.LeagueDraftHelpers = api;
  if (typeof module === 'object' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis, function (root) {
  'use strict';
  var IGNORE_TAGS = { A: 1, INPUT: 1, BUTTON: 1, LABEL: 1 };
  var delegated = new WeakMap();
  var env = function () { return typeof window !== 'undefined' ? window : root; };

  function escapeHtml(v) {
    var lt = env().LeagueTabs;
    if (lt && typeof lt.escapeHtml === 'function') return lt.escapeHtml(v);
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function fmtSurplusUnit(v) {
    var g = env();
    if (typeof g.spFmtUnit === 'function') return g.spFmtUnit(v);
    if (v == null) return '—';
    if ((g.MONEY_UNIT || 'M') === 'K') {
      return Math.abs(v) < 1e4 ? '$' + Math.round(v).toLocaleString('en-US')
        : '$' + (v / 1e3).toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + 'K';
    }
    return '$' + (Math.round(v / 1e5) / 10) + 'M';
  }

  function renderDraftRowsBatched(tbody, htmlParts) {
    if (!tbody) return 0;
    var list = Array.isArray(htmlParts) ? htmlParts : [];
    tbody.innerHTML = list.join('');
    return list.length;
  }

  function readPid(el) {
    var raw = el && el.dataset ? el.dataset.pid : (el && typeof el.getAttribute === 'function' ? el.getAttribute('data-pid') : undefined);
    var n = parseInt(raw, 10);
    return isNaN(n) ? raw : n;
  }

  function matchTarget(target, sel, cls) {
    if (!target) return null;
    if (typeof target.closest === 'function') return target.closest(sel);
    return target.classList && target.classList.contains(cls) ? target : null;
  }

  function isIgnoredClick(target, tbody) {
    if (!target || IGNORE_TAGS[String(target.tagName || '').toUpperCase()]) return true;
    var hit = typeof target.closest === 'function' ? target.closest('a, input, button, label') : null;
    return Boolean(hit && (typeof tbody.contains !== 'function' || tbody.contains(hit)));
  }

  function bindDraftTbodyDelegation(tbody, handlers) {
    if (!tbody || typeof tbody.addEventListener !== 'function') return false;
    var bound = delegated.has(tbody);
    delegated.set(tbody, handlers || {});
    if (bound) return true;
    tbody.addEventListener('change', function (e) {
      var cb = matchTarget(e && e.target, '.dd-cmp-cb', 'dd-cmp-cb');
      if (!cb || (typeof tbody.contains === 'function' && !tbody.contains(cb))) return;
      if (typeof e.stopPropagation === 'function') e.stopPropagation();
      var h = delegated.get(tbody) || {};
      if (typeof h.onCompareToggle === 'function') h.onCompareToggle(readPid(cb), Boolean(cb.checked), cb, e);
    });
    tbody.addEventListener('click', function (e) {
      var target = e && e.target;
      if (isIgnoredClick(target, tbody)) return;
      var row = matchTarget(target, '.draft-row', 'draft-row');
      if (!row || (typeof tbody.contains === 'function' && !tbody.contains(row))) return;
      var h = delegated.get(tbody) || {};
      if (typeof h.onRowSelect === 'function') h.onRowSelect(readPid(row), row, e);
    });
    return true;
  }

  function renderDraftToolbarAndNeeds(container, dpState, count, picksCount, depth) {
    var state = String(dpState || 'no_data');
    if (state === 'no_data') {
      var emptyHtml = '<div class="lt-empty" data-draft-state="no_data"><p>No draft pool available. Upload a draft-eligible player export from OOTP to enable rankings, simulation, and auto-draft list generation.</p><button type="button" class="btn lt-cta" onclick="openUploadPoolModal()">📁 Upload Draft Pool</button></div>';
      if (container) container.innerHTML = emptyHtml;
      return emptyHtml;
    }
    var nCount = Math.max(0, parseInt(count, 10) || 0), nPicks = Math.max(0, parseInt(picksCount, 10) || 0);
    var depthObj = depth && typeof depth === 'object' ? depth : {};
    var needs = [
      '<button type="button" class="draft-pos-btn active" data-pos="" onclick="setDraftPosFilter(this, \'\')">All</button>',
      '<button type="button" class="draft-pos-btn" data-pos="hit" onclick="setDraftPosFilter(this, \'hit\')">Hitters</button>',
      '<button type="button" class="draft-pos-btn" data-pos="pit" onclick="setDraftPosFilter(this, \'pit\')">Pitchers</button>',
      '<span class="draft-needs-sep">|</span>'
    ];
    Object.keys(depthObj).forEach(function (pos) {
      var d = depthObj[pos] || {}, ratio = Number(d.ratio) || 0;
      var cls = ratio >= 1.2 ? 'needs-ok' : (ratio >= 0.6 ? 'needs-thin' : 'needs-gap');
      var tip = pos + ': MLB ' + fmtSurplusUnit(d.mlb) + ' · Farm ' + fmtSurplusUnit(d.farm)
        + ' · Total ' + fmtSurplusUnit(d.total) + ' (' + Math.round(ratio * 100) + '% of league avg)';
      needs.push('<button type="button" class="draft-pos-btn draft-needs-btn ' + cls + '" data-pos="' + escapeHtml(pos)
        + '" onclick="setDraftPosFilter(this, this.dataset.pos)" title="' + escapeHtml(tip) + '">' + escapeHtml(pos) + '</button>');
    });
    needs.push('<button type="button" class="split-btn" id="draft-hide-picked-btn" onclick="toggleHideDrafted()" style="margin-left:8px">Hide Drafted</button>');

    var statusHtml = state === 'live_pool' ? nCount + ' prospects · Live Pool'
      : state === 'active' ? nPicks + ' picks'
      : state === 'pre_draft' ? nCount + ' picks · <span style="color:var(--text);font-weight:600" title="Upload a draft pool export from OOTP for accurate rankings and auto-draft list generation">Approximate</span>'
      : nCount + ' prospects';
    var isLive = state === 'uploaded' || state === 'live_pool' || state === 'active';
    var controls = ['<span class="draft-status" id="draft-status">' + statusHtml + '</span>'];
    if (isLive) {
      controls.push(
        '<button type="button" class="btn" onclick="updateDraftPicks(this)">⟳ Update Picks</button>',
        '<button type="button" class="btn" onclick="clearDraftPicks()" title="Clear cached picked players from this browser">✕ Clear Picks</button>',
        '<button type="button" class="btn" onclick="openDraftSimModal()" title="Simulate draft based on your pick position">🎲 Sim</button>',
        '<button type="button" class="btn" onclick="openDraftListSettings()" title="Review settings and generate auto-draft list">📋 Auto-Draft List</button>'
      );
    } else {
      controls.push(
        '<button type="button" class="btn" aria-disabled="true" style="opacity:0.5" title="Requires uploaded draft pool" onclick="alert(\'Simulation requires an uploaded draft pool.\\n\\nUpload an OOTP draft-eligible player export via the 📁 Upload Pool button.\')">🎲 Sim</button>',
        '<button type="button" class="btn" aria-disabled="true" style="opacity:0.5" title="Requires uploaded draft pool" onclick="alert(\'Auto-draft list requires an uploaded draft pool.\\n\\nThe current board is an approximation from amateur-level players in the database. Upload an OOTP draft-eligible player export via the 📁 Upload Pool button for accurate list generation.\')">📋 Auto-Draft List</button>'
      );
    }
    controls.push(
      '<button type="button" class="btn" onclick="exportTableCSV(\'draft-table\', \'draft_board.csv\')" title="Export current view as CSV">⬇ CSV</button>',
      '<button type="button" class="btn" onclick="openUploadPoolModal()">📁 Upload Pool</button>'
    );

    var needsHtml = needs.join(''), controlsHtml = controls.join('');
    var fullHtml = '<div class="draft-needs-bar">' + needsHtml + '</div><div class="draft-controls-right">' + controlsHtml + '</div>';
    if (container) {
      var nSlot = typeof container.querySelector === 'function' ? container.querySelector('.draft-needs-bar') : null;
      var rSlot = typeof container.querySelector === 'function' ? container.querySelector('.draft-controls-right') : null;
      if (nSlot && rSlot) { nSlot.innerHTML = needsHtml; rSlot.innerHTML = controlsHtml; }
      else container.innerHTML = fullHtml;
    }
    return fullHtml;
  }

  return { renderDraftRowsBatched: renderDraftRowsBatched, bindDraftTbodyDelegation: bindDraftTbodyDelegation, renderDraftToolbarAndNeeds: renderDraftToolbarAndNeeds };
});
