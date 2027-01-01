/* Player page APG tabs & lazy Advanced-tab loader (#142 slice 4b-3). */
(function (root) {
  'use strict';
  function boot() {
    const list = document.querySelector('[role="tablist"][data-lt-manual][data-advanced-url]');
    if (!list || !root.LeagueTabs) return;
    const advUrl = list.dataset.advancedUrl || '', pid0 = list.dataset.playerId || '';
    const ctrl = root.LeagueTabs.create({ tablist: list, fallbackTab: 'overview', liveRegionId: 'lt-live-status', syncHash: true, leagueSlug: list.dataset.leagueSlug || 'default' });
    const fetchHtml = (url, signal) => fetch(url, { signal, credentials: 'same-origin' }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.text(); });
    const buildUrl = (pid, splitId) => {
      const base = pid && String(pid) !== String(pid0) ? '/api/player-percentile-history/' + encodeURIComponent(String(pid)) : advUrl;
      return base + (base.indexOf('?') < 0 ? '?' : '&') + 'format=html' + (splitId && Number(splitId) !== 1 ? '&split=' + encodeURIComponent(String(splitId)) : '');
    };
    ctrl.register('advanced', { label: 'Advanced', skeleton: { rows: 5, toolbar: false }, load: ctx => fetchHtml(buildUrl(pid0, 1), ctx.signal), render: (html, ctx) => { if (ctx.container) ctx.container.innerHTML = html; } });
    ctrl.init(list);
    const tabs = Array.from(list.querySelectorAll('[role="tab"]'));
    const findTab = name => tabs.find(t => (t.dataset.tab || '').toLowerCase() === String(name || '').toLowerCase());
    const want = new URLSearchParams(root.location.search).get('tab');
    if (want && !root.location.hash && findTab(want)) ctrl.activate(want, { syncHash: false });
    root.openPlayerTab = name => { const btn = findTab(name); if (btn) { ctrl.activate(btn.dataset.tab, { syncHash: true }); root.scrollTo({ top: btn.getBoundingClientRect().top + root.scrollY - 60 }); } };
    let splitAbort = null;
    root.loadPctileHistory = (pid, splitId, btn) => {
      const panel = document.getElementById('tab-advanced'), body = (panel && panel.querySelector('[data-lt-body]')) || panel;
      if (!body) return;
      if (splitAbort) splitAbort.abort();
      const ac = new AbortController(); splitAbort = ac;
      const tgl = panel.querySelector('.ph-toggle'), showPct = !!(tgl && tgl.textContent === 'Show Values');
      if (btn && btn.closest('.ph-split-btns')) btn.closest('.ph-split-btns').querySelectorAll('.split-btn').forEach(b => b.classList.toggle('active', b === btn));
      panel.setAttribute('aria-busy', 'true'); body.style.opacity = '0.6';
      fetchHtml(buildUrl(pid, splitId), ac.signal).then(html => {
        if (ac.signal.aborted || splitAbort !== ac) return;
        splitAbort = null; body.innerHTML = html; body.style.opacity = ''; panel.setAttribute('aria-busy', 'false');
        const nt = body.querySelector('.ph-toggle');
        if (showPct && nt && body.querySelector('.pctile-history-table') && typeof root.togglePctileDisplay === 'function') root.togglePctileDisplay(nt);
        ctrl.announce('Advanced percentiles updated.');
      }).catch(err => {
        if (ac.signal.aborted || splitAbort !== ac) return;
        splitAbort = null; body.style.opacity = ''; panel.setAttribute('aria-busy', 'false');
        if (err && err.name === 'AbortError') return;
        root.LeagueTabs.renderError(body, { label: 'Advanced', panel, onRetry: () => root.loadPctileHistory(pid, splitId, null) }); ctrl.announce('Failed to load Advanced.');
      });
    };
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})(window);
