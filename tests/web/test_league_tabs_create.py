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
      matches: sel => (sel.startsWith('#') ? id === sel.slice(1) : sel.includes('[role="tablist"]') && a.role === 'tablist'),
      focus() { doc.activeElement = n; }, addEventListener: (e, f) => (evs[e] = evs[e] || []).push(f),
      emit: (e, evt = {}) => { evt.preventDefault = () => {}; (evs[e] || []).slice().forEach(f => f(evt)); },
      querySelector: s => s === '.lt-retry' ? n._retry : s === '[data-lt-body]' ? n._body : null,
      querySelectorAll: s => s.includes('role="tab"') ? n._tabs : [] };
    if (id) byId[id] = n; return n;
  };
  const doc = { activeElement: null, getElementById: id => byId[id] || null,
    addEventListener: (e, f) => (docEv[e] = docEv[e] || []).push(f), dispatchEvent: e => (docEv[e] || []).slice().forEach(f => f()),
    querySelector: sel => sel.startsWith('#') ? (byId[sel.slice(1)] || null)
      : (sel.includes('[role="tablist"]') ? (tablists.find(tl => tl.getAttribute('role') === 'tablist'
        && (!sel.includes('.lt-tablist') || tl.classList.contains('lt-tablist'))
        && (!sel.includes(':not([data-lt-manual])') || !tl.hasAttribute('data-lt-manual'))) || null) : null) };
  const addTablist = (id, keys, manual = false) => {
    const tl = el(id, manual ? { role: 'tablist', 'data-lt-manual': '' } : { role: 'tablist' }, '', ['lt-tablist']);
    const tabs = keys.map((k, i) => Object.assign(el(`${id}-t-${k}`, { role: 'tab', 'aria-controls': `${id}-p-${k}`, 'aria-selected': i ? 'false' : 'true', tabindex: i ? '-1' : '0' }, k), { dataset: { tab: k } }));
    const panels = keys.map(k => Object.assign(el(`${id}-p-${k}`, { role: 'tabpanel', tabindex: '0' }), { _body: el(`${id}-b-${k}`) }));
    tl._tabs = tabs; tablists.push(tl); return { tl, tabs, panels };
  };
  const live = el('lt-live-status', { role: 'status', 'aria-live': 'polite' }), boot = el('league-bootstrap', { type: 'application/json' }, JSON.stringify({ active_league_slug: slug }));
  const win = { document: doc, location: { hash }, history: { replaceState: (_s, _t, u) => { win.location.hash = u; } },
    addEventListener: (e, f) => (winEv[e] = winEv[e] || []).push(f), dispatchEvent: e => (winEv[e] || []).slice().forEach(f => f()),
    listenerCount: e => (winEv[e] || []).length, AbortController, Promise, setTimeout, JSON, console };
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
  const expGlobal = ['create','init','register','activate','reload','renderSkeleton','renderError','announce','escapeHtml','getBootstrap','clearCache','applyOvrColors','mountRankings'];
  const expInst = ['init','register','activate','reload','clearCache','renderSkeleton','renderError','announce','escapeHtml'];
  ok(expGlobal.every(m => typeof LT[m] === 'function') && Object.keys(LT).length === expGlobal.length, 'exact global surface');
  let dynFallback = 'beta', dynSlug = 'shared', bResolve, bSignal;
  const calls = {{ aAlpha: 0, bAlpha: 0, bGamma: 0, cFirst: 0 }};
  const instA = LT.create({{ tablist: '#tl-a', fallbackTab: () => dynFallback, leagueSlug: () => dynSlug, liveRegionId: 'custom-live', syncHash: false }});
  ok(expInst.every(m => typeof instA[m] === 'function') && Object.keys(instA).length === expInst.length, 'exact instance surface');
  const instB = LT.create({{ tablist: b.tl, fallbackTab: 'gamma', leagueSlug: 'shared', liveRegionId: null, syncHash: false }});
  const instC = LT.create({{ tablist: c.tl, liveRegionId: false, syncHash: false }});
  instA.register('alpha', {{ load: async ctx => ({{ n: ++calls.aAlpha, s: ctx.leagueSlug }}), render: (d, ctx) => {{ ctx.container.innerHTML = 'A:' + d.n + ':' + d.s; }} }});
  instB.register('alpha', {{ load: async ctx => ({{ n: ++calls.bAlpha, s: ctx.leagueSlug }}), render: (d, ctx) => {{ ctx.container.innerHTML = 'B:' + d.n + ':' + d.s; }} }});
  instB.register('gamma', {{ load: ctx => {{ calls.bGamma++; bSignal = ctx.signal; return new Promise(r => {{ bResolve = r; }}); }}, render: (d, ctx) => {{ ctx.container.innerHTML = 'G:' + d; }} }});
  instC.register('first', {{ load: async ctx => ({{ n: ++calls.cFirst, s: ctx.leagueSlug }}), render: (d, ctx) => {{ ctx.container.innerHTML = 'C:' + d.s; }} }});
  ok(instA.init(a.tl) === true && instA.init() === false && instB.init() === true && instC.init() === true, 'init guards + selector matches container');
  await tick();
  ok(a.tabs[2].getAttribute('aria-selected') === 'true' && b.tabs[1].getAttribute('aria-selected') === 'true' && calls.bGamma === 1, 'fn & string fallbackTab');
  ok(c.tabs[0].getAttribute('aria-selected') === 'true' && c.panels[0]._body.innerHTML === 'C:boot-slug', 'default fallbackTab + bootstrap leagueSlug');
  instB.announce('no'); instC.announce('no'); ok(env.live.textContent === '' && customLive.textContent === '', 'liveRegionId null/false no-op');

  // Same-slug + same-key cache isolation & cross-instance abortOtherInFlight isolation
  await instA.activate('alpha'); await tick();
  ok(calls.aAlpha === 1 && a.panels[1]._body.innerHTML === 'A:1:shared' && customLive.textContent === 'alpha loaded.' && env.live.textContent === '', 'A alpha loaded + custom liveRegionId');
  await instA.activate('beta'); await instA.activate('nonexistent');
  ok(a.tabs[2].getAttribute('aria-selected') === 'true' && !bSignal.aborted && b.panels[1].getAttribute('aria-busy') === 'true', 'A tab switches do not abort B inFlight');
  dynFallback = 'overview'; await instA.activate('nonexistent'); ok(a.tabs[0].getAttribute('aria-selected') === 'true', 'dynamic fn fallbackTab');
  instA.clearCache(); ok(!bSignal.aborted && b.panels[1].getAttribute('aria-busy') === 'true', 'A clearCache leaves B inFlight intact');
  bResolve('ok'); await tick(); ok(b.panels[1]._body.innerHTML === 'G:ok' && b.panels[1].getAttribute('aria-busy') === 'false', 'B resolves cleanly');
  await instB.activate('alpha'); await tick(); ok(calls.bAlpha === 1 && b.panels[0]._body.innerHTML === 'B:1:shared', 'B same-slug same-key cache isolated from A');
  instA.clearCache(); await instB.activate('alpha'); await tick(); ok(calls.bAlpha === 1, 'A clearCache does not evict B same-slug cache');
  await instA.activate('alpha'); await tick(); ok(calls.aAlpha === 2, 'A reloaded after clearCache');
  dynSlug = 'slug-2'; await instA.activate('alpha'); await tick(); ok(calls.aAlpha === 3 && a.panels[1]._body.innerHTML === 'A:3:slug-2', 'fn leagueSlug change invalidates cache');
}})().catch(e => {{ console.error(e); process.exit(1); }});
""")


@pytest.mark.skipif(_NODE is None, reason="node not installed")
def test_league_tabs_sync_hash_manual_guard_and_coexistence() -> None:
    _run_node(f"""
(async () => {{
  // 1. data-lt-manual skips DOMContentLoaded auto-init and unset-tablist init(); explicit create({{ tablist }}) binds cleanly
  const env1 = mkEnv('#beta'), m1 = env1.addTablist('tl-manual', ['alpha', 'beta'], true);
  loadLT(env1.win, {str(_JS)!r}); env1.doc.dispatchEvent('DOMContentLoaded');
  ok(!m1.tl.dataset.ltBound && env1.win.listenerCount('hashchange') === 0 && env1.win.LeagueTabs.init() === false, 'data-lt-manual skipped by auto-init & default init');
  const noHash = env1.win.LeagueTabs.create({{ tablist: '#tl-manual', syncHash: false }});
  ok(noHash.init() === true && m1.tl.dataset.ltBound === '1' && m1.tabs[0].getAttribute('aria-selected') === 'true' && env1.win.location.hash === '#beta' && env1.win.listenerCount('hashchange') === 0, 'manual bind + syncHash:false');
  m1.tabs[1].emit('click'); ok(m1.tabs[1].getAttribute('aria-selected') === 'true' && env1.win.location.hash === '#beta', 'syncHash:false click keeps hash');
  env1.win.location.hash = '#alpha'; env1.win.dispatchEvent('hashchange'); ok(m1.tabs[1].getAttribute('aria-selected') === 'true', 'syncHash:false ignores hashchange');

  // 2. syncHash: true honors deep link, click updates hash, hashchange switches tab
  const env2 = mkEnv('#beta'), m2 = env2.addTablist('tl-h', ['alpha', 'beta'], true);
  loadLT(env2.win, {str(_JS)!r});
  const withHash = env2.win.LeagueTabs.create({{ tablist: m2.tl, syncHash: true }});
  ok(withHash.init() === true && m2.tabs[1].getAttribute('aria-selected') === 'true' && env2.win.listenerCount('hashchange') === 1, 'syncHash:true deep links');
  m2.tabs[0].emit('click'); ok(m2.tabs[0].getAttribute('aria-selected') === 'true' && env2.win.location.hash === '#alpha', 'syncHash:true click syncs hash');
  env2.win.location.hash = '#beta'; env2.win.dispatchEvent('hashchange'); ok(m2.tabs[1].getAttribute('aria-selected') === 'true', 'syncHash:true hashchange switches');

  // 3. Mixed page: global singleton auto-binds non-manual tablist while create() coexists on manual tablist
  const env3 = mkEnv(''), mf = env3.addTablist('tl-first-manual', ['overview', 'extra'], true), au = env3.addTablist('tl-second-auto', ['overview', 'standings'], false);
  loadLT(env3.win, {str(_JS)!r}); const LT = env3.win.LeagueTabs; let gCalls = 0, mCalls = 0;
  LT.register('overview', {{ load: async () => ++gCalls, render: (d, c) => {{ c.container.innerHTML = 'G:' + d; }} }});
  env3.doc.dispatchEvent('DOMContentLoaded'); await tick();
  ok(!mf.tl.dataset.ltBound && au.tl.dataset.ltBound === '1' && au.panels[0]._body.innerHTML === 'G:1', 'auto-init binds only non-manual to singleton');
  const mInst = LT.create({{ tablist: '#tl-first-manual', syncHash: false, liveRegionId: null }});
  mInst.register('overview', {{ load: async () => ++mCalls, render: (d, c) => {{ c.container.innerHTML = 'M:' + d; }} }});
  ok(mInst.init() === true && mf.tl.dataset.ltBound === '1', 'manual create() coexists with singleton'); await tick();
  ok(mf.panels[0]._body.innerHTML === 'M:1' && au.panels[0]._body.innerHTML === 'G:1' && gCalls === 1 && mCalls === 1, 'singleton + create() registries/caches isolated');
}})().catch(e => {{ console.error(e); process.exit(1); }});
""")
