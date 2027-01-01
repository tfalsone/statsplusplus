"""Unit tests for #142 Slice 4b-1: isolated LeagueTabs.create(opts) & data-lt-manual guard."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

_JS = Path(__file__).resolve().parents[2] / "web/static/league_tabs.js"
_NODE = shutil.which("node")

_HARNESS = r"""
const fs = require('fs'), vm = require('vm'), ok = (c, m) => { if (!c) throw new Error(m); };
const cl = (init = []) => { const s = new Set(init); return { add: x => s.add(x), remove: (...a) => a.forEach(x => s.delete(x)), contains: x => s.has(x), toggle: (x, f) => (f ? s.add(x) : s.delete(x)) }; };
function mkEnv(hash = '', slug = 'emlb') {
  const winEv = {}, docEv = {}, byId = {}, tablists = [];
  const el = (id, attrs = {}, text = '', classes = []) => {
    const evs = {}, a = { ...attrs }; let html = '';
    const n = { id, textContent: text, dataset: {}, classList: cl(classes), _retry: null, _tabs: [],
      get innerHTML() { return html; }, set innerHTML(v) { html = String(v); n._retry = html.includes('lt-retry') ? el(id + '-r') : null; },
      get tabIndex() { return Number(a.tabindex ?? 0); }, set tabIndex(v) { a.tabindex = String(v); },
      getAttribute: k => (k in a ? a[k] : null), setAttribute: (k, v) => { a[k] = String(v); }, hasAttribute: k => k in a,
      focus() { doc.activeElement = n; }, addEventListener: (e, f) => (evs[e] = evs[e] || []).push(f),
      removeEventListener: (e, f) => { if (evs[e]) evs[e] = evs[e].filter(x => x !== f); },
      emit: (e, evt = {}) => { evt.preventDefault = () => {}; (evs[e] || []).slice().forEach(f => f(evt)); },
      querySelector: s => s === '.lt-retry' ? n._retry : s === '[data-lt-body]' ? n._body : null,
      querySelectorAll: s => s.includes('role="tab"') ? n._tabs : [] };
    if (id) byId[id] = n; return n;
  };
  const doc = { activeElement: null, getElementById: id => byId[id] || null,
    addEventListener: (e, f) => (docEv[e] = docEv[e] || []).push(f), dispatchEvent: e => (docEv[e] || []).slice().forEach(f => f()),
    querySelector: sel => sel.startsWith('#') ? (byId[sel.slice(1)] || null)
      : tablists.find(tl => (!sel.includes('.lt-tablist') || tl.classList.contains('lt-tablist')) && (!sel.includes(':not([data-lt-manual])') || !tl.hasAttribute('data-lt-manual'))) || null };
  const addTablist = (id, keys, manual = false) => {
    const tl = el(id, manual ? { role: 'tablist', 'data-lt-manual': '' } : { role: 'tablist' }, '', ['lt-tablist']);
    const tabs = keys.map((k, i) => Object.assign(el(`${id}-t-${k}`, { role: 'tab', 'aria-controls': `${id}-p-${k}`, 'aria-selected': i ? 'false' : 'true', tabindex: i ? '-1' : '0' }, k), { dataset: { tab: k } }));
    const panels = keys.map(k => Object.assign(el(`${id}-p-${k}`, { role: 'tabpanel', tabindex: '0' }), { _body: el(`${id}-b-${k}`) }));
    tl._tabs = tabs; tablists.push(tl); return { tl, tabs, panels };
  };
  const live = el('lt-live-status', { role: 'status', 'aria-live': 'polite' }), boot = el('league-bootstrap', { type: 'application/json' }, JSON.stringify({ active_league_slug: slug }));
  const win = { document: doc, location: { hash }, history: { replaceState: (_s, _t, u) => { win.location.hash = u; } },
    addEventListener: (e, f) => (winEv[e] = winEv[e] || []).push(f), removeEventListener: (e, f) => { if (winEv[e]) winEv[e] = winEv[e].filter(x => x !== f); },
    dispatchEvent: e => (winEv[e] || []).slice().forEach(f => f()), listenerCount: e => (winEv[e] || []).length, AbortController, Promise, setTimeout, JSON, console };
  win.window = win; return { win, doc, el, addTablist, live, boot };
}
const loadLT = (w, p) => vm.runInNewContext(fs.readFileSync(p, 'utf8'), w), tick = () => new Promise(r => setTimeout(r, 0));
"""


def _run_node(body: str) -> None:
    assert _NODE is not None
    res = subprocess.run([_NODE, "-e", _HARNESS + "\n" + body], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr + res.stdout


@pytest.mark.skipif(_NODE is None, reason="node not installed")
def test_league_tabs_create_isolation_and_options() -> None:
    _run_node(f"""
(async () => {{
  const env = mkEnv('', 'boot-slug'), customLive = env.el('custom-live', {{ role: 'status', 'aria-live': 'polite' }});
  const a = env.addTablist('tl-a', ['overview', 'alpha', 'beta'], true);
  const b = env.addTablist('tl-b', ['alpha', 'gamma'], true), c = env.addTablist('tl-c', ['first', 'second'], true);
  loadLT(env.win, {str(_JS)!r}); const LT = env.win.LeagueTabs;
  for (const m of ['create','init','register','activate','reload','renderSkeleton','renderError','announce','escapeHtml','getBootstrap','clearCache','applyOvrColors','mountRankings'])
    ok(typeof LT[m] === 'function', 'global missing ' + m);
  let dynFallback = 'beta', dynSlug = 'slug-1', bResolve, bSignal;
  const seenA = [], calls = {{ aAlpha: 0, bAlpha: 0, bGamma: 0, cFirst: 0 }};
  const instA = LT.create({{ tablist: '#tl-a', fallbackTab: () => dynFallback, leagueSlug: () => dynSlug, liveRegionId: 'custom-live', syncHash: false, initialTab: 'alpha',
    onActivate: (k, ctx) => seenA.push({{ k, prev: ctx.prevKey, slug: ctx.leagueSlug }}) }});
  for (const m of ['init','register','activate','reload','clearCache','destroy','getActiveKey','renderSkeleton','renderError','announce','escapeHtml'])
    ok(typeof instA[m] === 'function', 'instance missing ' + m);
  const instB = LT.create({{ tablist: b.tl, fallbackTab: 'gamma', leagueSlug: 'static-b', liveRegionId: null, syncHash: false }});
  const instC = LT.create({{ tablist: c.tl, liveRegionId: false, syncHash: false }});
  instA.register('alpha', {{ load: async ctx => ({{ n: ++calls.aAlpha, s: ctx.leagueSlug }}), render: (d, ctx) => {{ ctx.container.innerHTML = 'A:' + d.n + ':' + d.s; }} }});
  instB.register('alpha', {{ load: async ctx => ({{ n: ++calls.bAlpha, s: ctx.leagueSlug }}), render: (d, ctx) => {{ ctx.container.innerHTML = 'B:' + d.n + ':' + d.s; }} }});
  instB.register('gamma', {{ load: ctx => {{ calls.bGamma++; bSignal = ctx.signal; return new Promise(r => {{ bResolve = r; }}); }}, render: (d, ctx) => {{ ctx.container.innerHTML = 'G:' + d; }} }});
  instC.register('first', {{ load: async ctx => ({{ n: ++calls.cFirst, s: ctx.leagueSlug }}), render: (d, ctx) => {{ ctx.container.innerHTML = 'C:' + d.s; }} }});
  ok(instA.init() === true && instA.init() === false && instB.init() === true && instC.init() === true, 'init guards');
  await tick();
  ok(instA.getActiveKey() === 'alpha' && seenA[0].k === 'alpha' && seenA[0].slug === 'slug-1', 'initialTab + onActivate');
  ok(a.panels[1]._body.innerHTML === 'A:1:slug-1' && customLive.textContent === 'alpha loaded.' && env.live.textContent === '', 'custom liveRegionId');
  ok(instB.getActiveKey() === 'gamma' && calls.bGamma === 1 && b.panels[1].getAttribute('aria-busy') === 'true', 'B string fallbackTab');
  ok(instC.getActiveKey() === 'first' && c.panels[0]._body.innerHTML === 'C:boot-slug', 'C default fallbackTab + bootstrap leagueSlug');
  instB.announce('no'); instC.announce('no'); ok(env.live.textContent === '' && customLive.textContent === 'alpha loaded.', 'liveRegionId null/false no-op');
  await instA.activate('nonexistent'); ok(instA.getActiveKey() === 'beta' && seenA[1].k === 'beta' && seenA[1].prev === 'alpha', 'fn fallbackTab + prevKey');
  dynFallback = 'overview'; await instA.activate('nonexistent'); ok(instA.getActiveKey() === 'overview', 'dynamic fn fallbackTab');
  instA.clearCache(); ok(!bSignal.aborted && b.panels[1].getAttribute('aria-busy') === 'true' && instB.getActiveKey() === 'gamma', 'A clearCache leaves B inFlight intact');
  bResolve('ok'); await tick(); ok(b.panels[1]._body.innerHTML === 'G:ok' && b.panels[1].getAttribute('aria-busy') === 'false', 'B resolves cleanly');
  await instA.activate('alpha'); await tick(); ok(calls.aAlpha === 2 && a.panels[1]._body.innerHTML === 'A:2:slug-1', 'A reloaded after clearCache');
  dynSlug = 'slug-2'; await instA.activate('alpha'); await tick(); ok(calls.aAlpha === 3 && a.panels[1]._body.innerHTML === 'A:3:slug-2', 'fn leagueSlug invalidates cache');
  await instB.activate('alpha'); await tick(); ok(calls.bAlpha === 1 && b.panels[0]._body.innerHTML === 'B:1:static-b', 'B static leagueSlug');
  await instB.activate('gamma'); await tick(); ok(calls.bGamma === 1, 'B cache untouched by A.clearCache');
}})().catch(e => {{ console.error(e); process.exit(1); }});
""")


@pytest.mark.skipif(_NODE is None, reason="node not installed")
def test_league_tabs_sync_hash_manual_guard_and_destroy() -> None:
    _run_node(f"""
(async () => {{
  const env1 = mkEnv('#beta'), m1 = env1.addTablist('tl-manual', ['alpha', 'beta'], true);
  loadLT(env1.win, {str(_JS)!r}); env1.doc.dispatchEvent('DOMContentLoaded');
  ok(!m1.tl.dataset.ltBound && env1.win.listenerCount('hashchange') === 0, 'data-lt-manual skipped by auto-init');
  const noHash = env1.win.LeagueTabs.create({{ tablist: '#tl-manual', syncHash: false }});
  ok(noHash.init() === true && m1.tl.dataset.ltBound === '1' && noHash.getActiveKey() === 'alpha' && env1.win.location.hash === '#beta' && env1.win.listenerCount('hashchange') === 0, 'manual bind + syncHash:false');
  m1.tabs[1].emit('click'); ok(noHash.getActiveKey() === 'beta' && env1.win.location.hash === '#beta', 'syncHash:false click keeps hash');
  env1.win.location.hash = '#alpha'; env1.win.dispatchEvent('hashchange'); ok(noHash.getActiveKey() === 'beta', 'syncHash:false ignores hashchange');
  noHash.destroy(); ok(m1.tl.dataset.ltBound === undefined && noHash.getActiveKey() === null, 'destroy clears ltBound & activeKey');
  let dSig, dReject, actCount = 0; env1.win.location.hash = '#beta';
  const withHash = env1.win.LeagueTabs.create({{ tablist: m1.tl, syncHash: true, initialTab: 'alpha', onActivate: () => {{ actCount++; }} }});
  withHash.register('beta', {{ load: ({{ signal }}) => {{ dSig = signal; return new Promise((_r, rej) => {{ dReject = rej; }}); }}, render: (_, ctx) => {{ ctx.container.innerHTML = 'BAD'; }} }});
  ok(withHash.init() === true && withHash.getActiveKey() === 'beta' && env1.win.listenerCount('hashchange') === 1, 'syncHash:true hash wins over initialTab');
  m1.tabs[0].emit('click'); ok(withHash.getActiveKey() === 'alpha' && env1.win.location.hash === '#alpha' && dSig.aborted, 'syncHash:true click syncs hash');
  env1.win.location.hash = '#beta'; env1.win.dispatchEvent('hashchange');
  ok(withHash.getActiveKey() === 'beta' && m1.panels[1].getAttribute('aria-busy') === 'true' && !dSig.aborted, 'syncHash:true hashchange starts flight');
  withHash.destroy(); withHash.destroy();
  ok(dSig.aborted && m1.panels[1].getAttribute('aria-busy') === 'false' && env1.win.listenerCount('hashchange') === 0 && m1.tl.dataset.ltBound === undefined, 'destroy aborts & detaches');
  dReject(new Error('late')); await tick(); ok(!m1.panels[1]._body.innerHTML.includes('lt-error'), 'late reject ignored after destroy');
  const beforeActs = actCount; env1.win.location.hash = '#alpha'; env1.win.dispatchEvent('hashchange'); m1.tabs[0].emit('click');
  ok(actCount === beforeActs && withHash.getActiveKey() === null, 'detached listeners stay silent');
  const rebound = env1.win.LeagueTabs.create({{ tablist: m1.tl, syncHash: false, initialTab: 'beta' }});
  ok(rebound.init() === true && rebound.getActiveKey() === 'beta' && m1.tl.dataset.ltBound === '1', 're-bind after destroy'); rebound.destroy();
  const env2 = mkEnv(''), mf = env2.addTablist('tl-first-manual', ['m1', 'm2'], true), as = env2.addTablist('tl-second-auto', ['overview', 'standings'], false);
  loadLT(env2.win, {str(_JS)!r}); env2.doc.dispatchEvent('DOMContentLoaded');
  ok(!mf.tl.dataset.ltBound && as.tl.dataset.ltBound === '1' && as.tabs[0].getAttribute('aria-selected') === 'true', 'mixed page auto-binds only non-manual');
}})().catch(e => {{ console.error(e); process.exit(1); }});
""")
