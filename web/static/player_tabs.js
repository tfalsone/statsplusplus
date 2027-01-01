/* Player page APG tabs & lazy Advanced-tab loader (#142 slice 4b-3). */
(function (root) {
  'use strict';
  function boot() {
    const list = document.querySelector('[role="tablist"][data-lt-manual][data-advanced-url]');
    if (!list || !root.LeagueTabs) return;
    const advUrl = list.dataset.advancedUrl || '', pid0 = list.dataset.playerId || '';
    const ctrl = root.LeagueTabs.create({ tablist: list, fallbackTab: 'overview', liveRegionId: 'lt-live-status', syncHash: true, leagueSlug: list.dataset.leagueSlug || 'default' });
    const fetchHtml = (url, signal) => fetch(url, { signal, credentials: 'same-origin' }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.text(); });
    const buildUrl = (pid, splitId) => { const base = pid && String(pid) !== String(pid0) ? '/api/player-percentile-history/' + encodeURIComponent(String(pid)) : advUrl; return base + (base.indexOf('?') < 0 ? '?' : '&') + 'format=html' + (splitId && Number(splitId) !== 1 ? '&split=' + encodeURIComponent(String(splitId)) : ''); };
    let showPct = false, splitAbort = null;
    const origToggle = root.togglePctileDisplay;
    if (typeof origToggle === 'function') root.togglePctileDisplay = btn => { origToggle(btn); showPct = !!(btn && btn.textContent === 'Show Values'); };
    const syncSplitUi = (body, restoreFocus) => {
      body.querySelectorAll('.split-btn').forEach(b => b.setAttribute('aria-pressed', b.classList.contains('active') ? 'true' : 'false'));
      const nt = body.querySelector('.ph-toggle'); if (showPct && nt && body.querySelector('.pctile-history-table') && typeof origToggle === 'function') origToggle(nt);
      if (restoreFocus) { const activeBtn = body.querySelector('.split-btn.active'); if (activeBtn) activeBtn.focus(); }
    };
    const cancelSplit = () => { if (!splitAbort) return; splitAbort.abort(); splitAbort = null; const p = document.getElementById('tab-advanced'), b = (p && p.querySelector('[data-lt-body]')) || p; if (p) p.setAttribute('aria-busy', 'false'); if (b) b.style.opacity = ''; };
    ctrl.register('advanced', { label: 'Advanced', skeleton: { rows: 5, toolbar: false }, load: ctx => fetchHtml(buildUrl(pid0, 1), ctx.signal), render: (html, ctx) => { if (ctx.container) { ctx.container.innerHTML = html; syncSplitUi(ctx.container, false); } } });
    ctrl.init(list);
    const tabs = Array.from(list.querySelectorAll('[role="tab"]')), findTab = name => tabs.find(t => (t.dataset.tab || '').toLowerCase() === String(name || '').toLowerCase());
    const want = new URLSearchParams(root.location.search).get('tab'), wantBtn = want && !root.location.hash ? findTab(want) : null;
    if (wantBtn) ctrl.activate(wantBtn.dataset.tab, { syncHash: false });
    const maybeCancel = ev => { const t = ev.target && ev.target.closest && ev.target.closest('[role="tab"]'); if (t && (ev.type === 'click' || ev.key === 'Enter' || ev.key === ' ') && (t.dataset.tab || '').toLowerCase() !== 'advanced') cancelSplit(); };
    list.addEventListener('click', maybeCancel, true); list.addEventListener('keydown', maybeCancel, true);
    root.addEventListener('hashchange', () => { if ((root.location.hash || '').slice(1).toLowerCase() !== 'advanced') cancelSplit(); });
    root.openPlayerTab = name => { const btn = findTab(name); if (!btn) return; if ((btn.dataset.tab || '').toLowerCase() !== 'advanced') cancelSplit(); ctrl.activate(btn.dataset.tab, { syncHash: true }); root.scrollTo({ top: btn.getBoundingClientRect().top + root.scrollY - 60 }); };
    root.loadPctileHistory = (pid, splitId, btn) => {
      const panel = document.getElementById('tab-advanced'), body = (panel && panel.querySelector('[data-lt-body]')) || panel; if (!body) return;
      const hadFocus = !!(btn && (document.activeElement === btn || (panel && panel.contains(document.activeElement))));
      cancelSplit(); const ac = new AbortController(); splitAbort = ac;
      if (btn && btn.closest('.ph-split-btns')) btn.closest('.ph-split-btns').querySelectorAll('.split-btn').forEach(b => { const on = b === btn; b.classList.toggle('active', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); });
      panel.setAttribute('aria-busy', 'true'); body.style.opacity = '0.6';
      fetchHtml(buildUrl(pid, splitId), ac.signal).then(html => {
        if (ac.signal.aborted || splitAbort !== ac) return;
        splitAbort = null; body.innerHTML = html; body.style.opacity = ''; panel.setAttribute('aria-busy', 'false'); syncSplitUi(body, hadFocus); ctrl.announce('Advanced percentiles updated.');
      }).catch(err => {
        if (ac.signal.aborted || splitAbort !== ac) return;
        splitAbort = null; body.style.opacity = ''; panel.setAttribute('aria-busy', 'false'); if (err && err.name === 'AbortError') return;
        root.LeagueTabs.renderError(body, { label: 'Advanced', panel, onRetry: () => root.loadPctileHistory(pid, splitId, null) }); ctrl.announce('Failed to load Advanced.');
      });
    };
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})(window);
