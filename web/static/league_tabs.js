/* Shared lazy-tab APG controller factory, cache & skeleton/error renderer (#142 slices 3a-1, 4b-1). */
(function (root) {
  'use strict';
  const DEFAULT_ERR = 'The request timed out or returned an error. Your other tabs are still available.';
  const escapeHtml = v => String(v == null ? '' : v)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const getBootstrap = () => {
    const el = document.getElementById('league-bootstrap');
    try { return (el && JSON.parse(el.textContent || '{}')) || {}; } catch (_) { return {}; }
  };
  const defaultLeagueSlug = () => String(getBootstrap().active_league_slug || 'default');
  const focusPanel = p => { if (p && typeof p.focus === 'function') { if (!p.hasAttribute('tabindex')) p.setAttribute('tabindex', '-1'); p.focus(); } };

  function renderSkeleton(opts) {
    const rows = Math.max(1, Math.min(20, (opts && opts.rows) || 6));
    const tb = (opts && opts.toolbar === false) ? '' : '<div class="lt-skel-toolbar"><div class="lt-skel-bar lt-skel-pill"></div>'
      + '<div class="lt-skel-bar lt-skel-pill lt-skel-pill-wide"></div><div class="lt-skel-bar lt-skel-pill lt-skel-pill-wide"></div></div>';
    return '<div class="lt-skel" aria-hidden="true">' + tb + '<div class="lt-skel-rows">'
      + ('<div class="lt-skel-row">' + '<div class="lt-skel-bar"></div>'.repeat(8) + '</div>').repeat(rows) + '</div></div>';
  }
  function renderError(container, opts) {
    if (!container) return;
    const label = (opts && opts.label) || 'section', msg = (opts && opts.message) || DEFAULT_ERR;
    container.innerHTML = '<div class="lt-error" role="alert"><div><strong>Could not load ' + escapeHtml(label)
      + '.</strong><span>' + escapeHtml(msg) + '</span></div><button type="button" class="lt-cta lt-retry">Retry</button></div>';
    const btn = container.querySelector('.lt-retry');
    if (btn && opts && typeof opts.onRetry === 'function') {
      btn.addEventListener('click', () => { focusPanel(opts.panel || container); opts.onRetry(); });
    }
  }
  function resolveContainer(spec, panel) {
    if (!spec || !spec.container) return (panel && panel.querySelector('[data-lt-body]')) || panel;
    if (typeof spec.container === 'function') return spec.container(panel);
    if (typeof spec.container === 'string') return document.getElementById(spec.container.replace(/^#/, '')) || (panel && panel.querySelector(spec.container));
    return spec.container;
  }
  function defaultLoad(spec, ctx) {
    const url = typeof spec.url === 'function' ? spec.url(ctx) : spec.url;
    return url ? fetch(url, { signal: ctx.signal }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }) : Promise.resolve(undefined);
  }
  function create(options) {
    const cfg = options || {}, syncHashEnabled = cfg.syncHash !== false;
    const liveId = cfg.liveRegionId === undefined ? 'lt-live-status' : cfg.liveRegionId;
    const registry = new Map(), cache = new Map(), inFlight = new Map();
    let tabEntries = [], tabByKey = new Map(), tabListeners = [], boundList = null, activeKey = null, initialized = false, hashBound = false;

    const getLeagueSlug = () => typeof cfg.leagueSlug === 'function' ? String(cfg.leagueSlug() || 'default')
      : (typeof cfg.leagueSlug === 'string' && cfg.leagueSlug ? cfg.leagueSlug : defaultLeagueSlug());
    const announce = msg => { if (!liveId) return; const el = document.getElementById(liveId); if (el) { el.textContent = ''; el.textContent = String(msg || ''); } };
    const fallbackKey = () => {
      const fb = typeof cfg.fallbackTab === 'function' ? cfg.fallbackTab() : cfg.fallbackTab;
      if (typeof fb === 'string' && fb && tabByKey.has(fb.toLowerCase())) return fb.toLowerCase();
      return tabByKey.has('overview') ? 'overview' : (tabEntries[0] ? tabEntries[0].key : null);
    };
    const resolveInitialKey = () => {
      const k = typeof cfg.initialTab === 'string' ? cfg.initialTab.toLowerCase() : '';
      return (k && tabByKey.has(k)) ? k : fallbackKey();
    };
    const resolveTablist = container => {
      if (cfg.tablist) return typeof cfg.tablist === 'string' ? (container || document).querySelector(cfg.tablist) : cfg.tablist;
      if (container && typeof container.getAttribute === 'function' && container.getAttribute('role') === 'tablist') return container;
      if (container && typeof container.querySelector === 'function') return container.querySelector('[role="tablist"]');
      return container || document.querySelector('[role="tablist"]');
    };
    const abortOtherInFlight = keepKey => {
      const keep = getLeagueSlug() + ':' + keepKey;
      inFlight.forEach((e, cKey) => { if (cKey === keep) return; e.controller.abort(); if (e.panel) e.panel.setAttribute('aria-busy', 'false'); inFlight.delete(cKey); });
    };
    function ensureLoaded(key, opts) {
      const spec = registry.get(key), entry = tabByKey.get(key);
      if (!spec || !entry) return Promise.resolve();
      const slug = getLeagueSlug(), cKey = slug + ':' + key, panel = entry.panel;
      const container = resolveContainer(spec, panel), label = spec.label || entry.tab.textContent.trim() || key;
      const ctx = { key, panel, container, leagueSlug: slug };
      if (opts && opts.force) { const prev = inFlight.get(cKey); if (prev) { prev.controller.abort(); inFlight.delete(cKey); } cache.delete(cKey); }
      if (cache.has(cKey)) { if (typeof spec.onShow === 'function') spec.onShow(cache.get(cKey), ctx); return Promise.resolve(cache.get(cKey)); }
      if (inFlight.has(cKey)) return inFlight.get(cKey).promise;
      const controller = new AbortController();
      ctx.signal = controller.signal;
      if (panel) panel.setAttribute('aria-busy', 'true');
      if (spec.skeleton !== false && container) container.innerHTML = renderSkeleton(typeof spec.skeleton === 'object' ? spec.skeleton : null);
      if (spec.announce !== false) announce('Loading ' + label + '…');
      let req;
      try { req = Promise.resolve(typeof spec.load === 'function' ? spec.load(ctx) : defaultLoad(spec, ctx)); }
      catch (syncErr) { req = Promise.reject(syncErr); }
      const isCurrent = () => { const cur = inFlight.get(cKey); return !!(cur && cur.controller === controller); };
      const promise = req.then(data => {
        if (controller.signal.aborted || !isCurrent()) return undefined;
        if (typeof spec.render === 'function') spec.render(data, ctx);
        inFlight.delete(cKey);
        if (spec.cache !== false) cache.set(cKey, data);
        if (panel) panel.setAttribute('aria-busy', 'false');
        if (activeKey === key) { if (spec.announce !== false) announce(label + ' loaded.'); if (opts && opts.fromRetry) focusPanel(panel); }
        return data;
      }).catch(err => {
        if (controller.signal.aborted || !isCurrent()) return undefined;
        inFlight.delete(cKey);
        if (panel) panel.setAttribute('aria-busy', 'false');
        if (err && err.name === 'AbortError') return undefined;
        renderError(container, { label, message: spec.errorMessage || DEFAULT_ERR, panel, onRetry: () => reload(key, true) });
        if (activeKey === key && spec.announce !== false) announce('Failed to load ' + label + '.');
        return undefined;
      });
      inFlight.set(cKey, { controller, promise, panel });
      return promise;
    }
    function activate(key, opts) {
      const norm = key != null ? String(key).toLowerCase() : '';
      const target = tabByKey.has(norm) ? norm : fallbackKey();
      if (!target) return Promise.resolve();
      const prevKey = activeKey; activeKey = target;
      const entry = tabByKey.get(target);
      tabEntries.forEach(e => {
        const sel = e.key === target;
        e.tab.setAttribute('aria-selected', sel ? 'true' : 'false');
        e.tab.tabIndex = sel ? 0 : -1;
        e.tab.classList.toggle('active', sel);
        if (sel && typeof e.tab.scrollIntoView === 'function') e.tab.scrollIntoView({ block: 'nearest', inline: 'center' });
        if (e.panel) e.panel.classList.toggle('active', sel);
      });
      abortOtherInFlight(target);
      if (syncHashEnabled && (!opts || opts.syncHash !== false)) {
        try { if (root.history && root.history.replaceState && root.location.hash !== '#' + target) root.history.replaceState(null, '', '#' + target); } catch (_) {}
      }
      if (typeof cfg.onActivate === 'function') cfg.onActivate(target, { key: target, prevKey, tab: entry && entry.tab, panel: entry && entry.panel, leagueSlug: getLeagueSlug() });
      return ensureLoaded(target, opts);
    }
    const reload = (key, fromRetry) => ensureLoaded(key ? String(key).toLowerCase() : activeKey, { force: true, fromRetry: !!fromRetry });
    const moveFocus = idx => { tabEntries.forEach((e, i) => { e.tab.tabIndex = i === idx ? 0 : -1; }); if (tabEntries[idx]) tabEntries[idx].tab.focus(); };
    const rawHash = () => (root.location && root.location.hash ? root.location.hash.slice(1) : '').toLowerCase();
    const activateFromHash = () => { const r = rawHash(); activate(tabByKey.has(r) ? r : fallbackKey(), { syncHash: Boolean(r && !tabByKey.has(r)) }); };
    function init(container) {
      if (initialized) return false;
      const list = resolveTablist(container);
      if (!list || (list.dataset && list.dataset.ltBound)) return false;
      if (list.dataset) list.dataset.ltBound = '1';
      boundList = list; tabEntries = []; tabByKey = new Map(); tabListeners = [];
      Array.from(list.querySelectorAll('[role="tab"]')).forEach(tab => {
        const key = (tab.dataset.tab || tab.dataset.key || '').toLowerCase();
        if (!key) return;
        const i = tabEntries.length;
        const entry = { key, tab, panel: document.getElementById(tab.getAttribute('aria-controls') || ('tab-' + key)) };
        tabEntries.push(entry); tabByKey.set(key, entry);
        const onClick = () => activate(key, { syncHash: true });
        const onKeydown = ev => {
          const len = tabEntries.length;
          const next = ev.key === 'ArrowRight' ? (i + 1) % len : ev.key === 'ArrowLeft' ? (i - 1 + len) % len
            : ev.key === 'Home' ? 0 : ev.key === 'End' ? len - 1 : null;
          if (next !== null) { ev.preventDefault(); moveFocus(next); }
          else if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); activate(key, { syncHash: true }); }
        };
        tab.addEventListener('click', onClick); tab.addEventListener('keydown', onKeydown);
        tabListeners.push({ tab, onClick, onKeydown });
      });
      initialized = true;
      if (syncHashEnabled) {
        if (!hashBound && typeof root.addEventListener === 'function') { hashBound = true; root.addEventListener('hashchange', activateFromHash); }
        const r = rawHash();
        if (r && tabByKey.has(r)) activate(r, { syncHash: false });
        else if (r) activate(fallbackKey(), { syncHash: true });
        else activate(resolveInitialKey(), { syncHash: false });
      } else { activate(resolveInitialKey(), { syncHash: false }); }
      return true;
    }
    function register(key, handlers) {
      const k = String(key || '').toLowerCase();
      registry.set(k, handlers || {});
      if (initialized && activeKey === k) ensureLoaded(k);
    }
    const clearCache = () => { inFlight.forEach(e => { e.controller.abort(); if (e.panel) e.panel.setAttribute('aria-busy', 'false'); }); inFlight.clear(); cache.clear(); };
    function destroy() {
      if (hashBound && typeof root.removeEventListener === 'function') root.removeEventListener('hashchange', activateFromHash);
      hashBound = false;
      tabListeners.forEach(({ tab, onClick, onKeydown }) => { if (typeof tab.removeEventListener === 'function') { tab.removeEventListener('click', onClick); tab.removeEventListener('keydown', onKeydown); } });
      tabListeners = []; clearCache();
      if (boundList && boundList.dataset) delete boundList.dataset.ltBound;
      boundList = null; tabEntries = []; tabByKey = new Map(); activeKey = null; initialized = false;
    }
    return { init, register, activate, reload, clearCache, destroy, getActiveKey: () => activeKey, renderSkeleton, renderError, announce, escapeHtml };
  }
  const OVR_TIERS = [[80,'#6fa8ff'],[70,'#2fc4d8'],[60,'#2ecc71'],[55,'#7daf24'],[50,'#b7b020'],[45,'#d4ac0d'],[40,'#f1c40f'],[35,'#f39c12'],[30,'#f08c2e'],[25,'#f28540'],[20,'#f68279']];
  const RANKINGS_EMPTY = '<div class="lt-empty"><p>No positional rankings available yet. Run a league refresh once player ratings and prospects are loaded to populate rankings.</p><a class="lt-cta" href="/settings">Open Settings</a></div>';
  function applyOvrColors(rootEl) {
    if (!rootEl || !rootEl.querySelectorAll) return;
    rootEl.querySelectorAll('.ovr-color').forEach(el => { const g = parseInt(el.dataset.g, 10); for (let i = 0; i < OVR_TIERS.length; i++) if (g >= OVR_TIERS[i][0]) { el.style.color = OVR_TIERS[i][1]; break; } });
  }
  function mountRankings(data, ctx) {
    if (!ctx || !ctx.container) return;
    if (!data || !data.group_count || !data.html) { ctx.container.innerHTML = RANKINGS_EMPTY; return; }
    ctx.container.innerHTML = data.html; applyOvrColors(ctx.container);
    const btns = Array.from(ctx.container.querySelectorAll('.pos-subtab')), groups = Array.from(ctx.container.querySelectorAll('.pos-group'));
    btns.forEach(btn => btn.addEventListener('click', () => {
      const id = 'pos-' + btn.dataset.posKey; groups.forEach(g => g.classList.toggle('active', g.id === id));
      btns.forEach(b => { const on = b === btn; b.classList.toggle('active', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); });
    }));
    if (typeof root.initSort === 'function') ctx.container.querySelectorAll('table.sortable').forEach(t => root.initSort(t));
  }
  const d = create();
  root.LeagueTabs = { create, init: d.init, register: d.register, activate: d.activate, reload: d.reload, renderSkeleton, renderError, announce: d.announce, escapeHtml, getBootstrap, clearCache: d.clearCache, applyOvrColors, mountRankings };
  if (typeof document !== 'undefined' && document.addEventListener) {
    document.addEventListener('DOMContentLoaded', () => { const l = document.querySelector('.lt-tablist[role="tablist"]:not([data-lt-manual])'); if (l) d.init(l); });
  }
})(typeof window !== 'undefined' ? window : globalThis);
