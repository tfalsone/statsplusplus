"""Unit & modularity tests for #142 Slice 3a-1 shared lazy-tab assets and sort.js guard."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import jinja2
import pytest

_ROOT = Path(__file__).resolve().parents[2]
_CSS, _JS = _ROOT / "web/static/league_tabs.css", _ROOT / "web/static/league_tabs.js"
_SORT_JS, _STYLE_CSS = _ROOT / "web/static/sort.js", _ROOT / "web/static/style.css"
_TPL = _ROOT / "web/templates/_league_tab_states.html"
_NODE = shutil.which("node")


def _run_node(code: str) -> None:
    assert _NODE is not None
    res = subprocess.run([_NODE, "-e", code], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr + res.stdout


def test_league_tabs_css_tokens_scoping_and_a11y() -> None:
    clean = re.sub(r"/\*.*?\*/", "", _CSS.read_text(encoding="utf-8"), flags=re.S)
    assert not re.search(r"@layer\b", clean), "Unlayered * in style.css overrides @layer rules"
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(", clean, re.I)
    root_block = re.search(r":root\s*\{([^}]*)\}", _STYLE_CSS.read_text(encoding="utf-8"), flags=re.S)
    assert root_block is not None
    allowed = set(re.findall(r"--[a-z0-9-]+(?=\s*:)", root_block.group(1)))
    used = set(re.findall(r"var\((--[a-z0-9-]+)\)", clean))
    assert used and used.issubset(allowed), f"Undefined tokens: {used - allowed}"
    no_kf = re.sub(r"@keyframes\s+[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", clean, flags=re.S)
    for m in re.finditer(r"([^{}]+)\{", re.sub(r"@media[^{]+\{", "", no_kf)):
        for sel in (s.strip() for s in m.group(1).split(",") if s.strip()):
            assert sel.startswith(".lt-"), f"Unprefixed CSS selector: {sel!r}"
    assert re.search(r"prefers-reduced-motion\s*:\s*reduce[^{]*\{[^}]*animation\s*:\s*none", clean, re.S)
    pf = re.search(r"\.lt-panel:focus-visible\s*\{([^}]*)\}", clean)
    assert pf and "var(--green)" in pf.group(1) and "var(--border)" not in pf.group(1)
    assert re.search(r"\.lt-error\s*\{[^}]*border-left\s*:[^;]*var\(--red\)", clean, re.S)
    for m in re.finditer(r"\.lt-error[^{]*\{([^}]*)\}", clean):
        assert not re.search(r"(?<![a-z-])color\s*:\s*var\(--(?:red|accent)\)", m.group(1))


def test_league_tab_states_macros() -> None:
    src = re.sub(r"\{#.*?#\}", "", _TPL.read_text(encoding="utf-8"), flags=re.S)
    assert not re.search(r"<script\b|#[0-9a-fA-F]{3,8}\b", src, re.I)
    mod = jinja2.Environment(loader=jinja2.FileSystemLoader(str(_ROOT / "web/templates")), undefined=jinja2.StrictUndefined, autoescape=True).get_template("_league_tab_states.html").module
    live, skel = str(mod.live_region()), str(mod.skeleton(rows=4, toolbar=True))
    assert 'id="lt-live-status"' in live and 'role="status"' in live and 'aria-live="polite"' in live
    assert 'class="lt-skel"' in skel and 'aria-hidden="true"' in skel and skel.count('lt-skel-row"') == 4
    assert "lt-skel-toolbar" in skel and "lt-skel-toolbar" not in str(mod.skeleton(rows=2, toolbar=False))
    empty, err = str(mod.empty_state("No pool.", "Upload Pool", "btn-up")), str(mod.error_state("Prospects"))
    assert "lt-empty" in empty and 'id="btn-up"' in empty and "Upload Pool" in empty
    assert 'role="alert"' in err and "lt-retry" in err and "Could not load Prospects." in err


@pytest.mark.skipif(_NODE is None, reason="node not installed")
@pytest.mark.parametrize("path", [_JS, _SORT_JS])
def test_js_syntax_valid(path: Path) -> None:
    assert _NODE is not None
    res = subprocess.run([_NODE, "--check", str(path)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


@pytest.mark.skipif(_NODE is None, reason="node not installed")
def test_sort_js_colspan_and_empty_guard() -> None:
    _run_node(f"""
const fs = require('fs'), vm = require('vm');
const cl = () => {{ const s = new Set(); return {{ add: x => s.add(x), remove: (...a) => a.forEach(x => s.delete(x)), contains: x => s.has(x) }}; }};
const mk = (tag, t='', attrs={{}}, kids=[]) => {{
  const el = {{ tag, _t: t, dataset: {{}}, style: {{}}, classList: cl(), children: [], parentNode: null,
    get textContent() {{ return this._t; }}, set textContent(v) {{ this._t = String(v); }},
    get colSpan() {{ return Number(attrs.colspan || 1); }}, getAttribute: k => attrs[k] ?? null,
    appendChild(c) {{ c.parentNode = this; const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); this.children.push(c); return c; }},
    querySelectorAll: s => s === 'tr' ? el.children : s === 'th' ? (el.ths || []) : [],
    querySelector: s => s === 'tbody' ? el.tbody : s === 'thead th' ? (el.ths || [])[0] : null,
    closest: s => s === 'table' ? el.table : null }};
  kids.forEach(c => el.appendChild(c)); return el;
}};
const ctx = {{ document: {{ addEventListener() {{}} }}, console }};
vm.runInNewContext(fs.readFileSync({str(_SORT_JS)!r}, 'utf8'), ctx);
const mkTbl = rows => {{
  const t = mk('table'), tr = mk('tr'), ths = [['#','num'],['Name','text'],['FV','num']].map(([l,d]) => Object.assign(mk('th', l), {{ dataset: {{ sort: d }}, table: t }}));
  ths.forEach(h => tr.appendChild(h)); t.ths = ths; t.tbody = mk('tbody', '', {{}}, rows); return {{ t, ths }};
}};
ctx.sortTable(mkTbl([]).ths[2]);
const spanTd = mk('td', 'No prospects found', {{ colspan: '12' }}), sp = mkTbl([mk('tr', '', {{}}, [spanTd])]);
ctx.sortTable(sp.ths[2]); ctx.sortTable(sp.ths[0]);
if (spanTd.textContent !== 'No prospects found') throw new Error('Colspan text clobbered');
const rA = mk('tr', '', {{}}, [mk('td', '1'), mk('td', 'Alpha'), Object.assign(mk('td', '55'), {{ dataset: {{ sortValue: '55' }} }})]);
const rB = mk('tr', '', {{}}, [mk('td', '2'), mk('td', 'Bravo'), Object.assign(mk('td', '65'), {{ dataset: {{ sortValue: '65' }} }})]);
const nm = mkTbl([rA, rB]);
ctx.sortTable(nm.ths[2]); if (nm.t.tbody.children[0] !== rA || rA.children[0].textContent !== '2') throw new Error('Asc failed');
ctx.sortTable(nm.ths[2]); if (nm.t.tbody.children[0] !== rB || rB.children[0].textContent !== '1') throw new Error('Desc failed');
""")


@pytest.mark.skipif(_NODE is None, reason="node not installed")
def test_league_tabs_js_controller_behavior() -> None:
    _run_node(f"""
const fs = require('fs'), vm = require('vm'), ok = (c, m) => {{ if (!c) throw new Error(m); }};
const cl = () => {{ const s = new Set(); return {{ add: x => s.add(x), remove: x => s.delete(x), contains: x => s.has(x), toggle: (x, f) => (f ? s.add(x) : s.delete(x)) }}; }};
function mkEnv(hash, slug='emlb', fetchFn) {{
  const winEv = {{}}, byId = {{}}, keys = ['overview','standings','prospects','rankings','waivers','draft'];
  const doc = {{ activeElement: null, getElementById: id => byId[id] || null, addEventListener() {{}}, querySelector: s => s.includes('tablist') ? tablist : null }};
  const el = (id, attrs={{}}, text='') => {{
    const evs = {{}}, a = {{ ...attrs }}; let html = '';
    const n = {{ id, textContent: text, dataset: {{}}, classList: cl(), _retry: null,
      get innerHTML() {{ return html; }}, set innerHTML(v) {{ html = String(v); n._retry = html.includes('lt-retry') ? el(id + '-r') : null; }},
      get tabIndex() {{ return Number(a.tabindex ?? 0); }}, set tabIndex(v) {{ a.tabindex = String(v); }},
      getAttribute: k => a[k] ?? null, setAttribute: (k, v) => {{ a[k] = String(v); }}, hasAttribute: k => k in a,
      focus() {{ doc.activeElement = n; }}, addEventListener: (e, f) => (evs[e] = evs[e] || []).push(f),
      emit: (e, evt={{}}) => {{ evt.preventDefault = () => {{}}; (evs[e] || []).forEach(f => f(evt)); }},
      querySelector: s => s === '.lt-retry' ? n._retry : s === '[data-lt-body]' ? n._body : null, querySelectorAll: s => s.includes('role="tab"') ? rawTabs : [] }};
    if (id) byId[id] = n; return n;
  }};
  const tablist = el('bar', {{ role: 'tablist' }}), live = el('lt-live-status', {{ role: 'status', 'aria-live': 'polite' }});
  const tabs = keys.map((k, i) => Object.assign(el('t-' + k, {{ role: 'tab', 'aria-controls': 'tab-' + k, 'aria-selected': i ? 'false' : 'true', tabindex: i ? '-1' : '0' }}, k[0].toUpperCase() + k.slice(1)), {{ dataset: {{ tab: k }} }}));
  const rawTabs = [el('t-keyless', {{ role: 'tab' }}), ...tabs];
  const panels = keys.map(k => Object.assign(el('tab-' + k, {{ role: 'tabpanel', tabindex: '0' }}), {{ _body: el('b-' + k) }}));
  const boot = el('league-bootstrap', {{ type: 'application/json' }}, JSON.stringify({{ active_league_slug: slug }}));
  const win = {{ document: doc, location: {{ hash }}, history: {{ replaceState: (_s, _t, u) => {{ win.location.hash = u; }} }},
    addEventListener: (e, f) => (winEv[e] = winEv[e] || []).push(f), dispatchEvent: e => (winEv[e] || []).forEach(f => f()),
    fetch: fetchFn, AbortController, Promise, setTimeout, JSON, console }};
  win.window = win; vm.runInNewContext(fs.readFileSync({str(_JS)!r}, 'utf8'), win);
  return {{ win, doc, tabs, panels, live, boot }};
}}
(async () => {{
  const tick = () => new Promise(r => setTimeout(r, 0));
  let wFail = true, pThrow = true, calls = {{ p: 0, r: 0, w: 0, d: 0 }}, dRej = [], rRes;
  const env = mkEnv('#bogus', 'emlb', async () => {{ calls.w++; return wFail ? {{ ok: false, status: 500 }} : {{ ok: true, json: async () => ({{ v: 'W' }}) }}; }});
  const LT = env.win.LeagueTabs;
  ok(LT.escapeHtml('<a href="x">&\\'</a>') === '&lt;a href=&quot;x&quot;&gt;&amp;&#39;&lt;/a&gt;', 'escapeHtml');
  LT.register('prospects', {{ label: 'Prospects', load: async () => ({{ n: ++calls.p }}), render: (d, c) => {{ if (pThrow) {{ pThrow = false; throw new Error('render'); }} c.container.innerHTML = 'P:' + d.n; }} }});
  LT.register('rankings', {{ label: 'Rankings', load: () => {{ calls.r++; return new Promise(r => {{ rRes = r; }}); }}, render: (d, c) => {{ c.container.innerHTML = 'R:' + d.ok; }} }});
  LT.register('draft', {{ label: 'Draft', load: ({{ signal }}) => {{ calls.d++; return new Promise((_r, rej) => {{ dRej.push({{ signal, rej }}); }}); }}, render: (_, c) => {{ c.container.innerHTML = 'D'; }} }});
  LT.register('waivers', {{ label: 'Waivers', url: '/api/waiver-wire', render: (d, c) => {{ c.container.innerHTML = d.v; }} }});
  ok(LT.init() === true && LT.init() === false, 'repeat init guard');
  ok(env.tabs[0].getAttribute('aria-selected') === 'true' && env.win.location.hash === '#overview', 'invalid hash normalized');
  env.tabs[0].emit('keydown', {{ key: 'ArrowLeft' }}); ok(env.doc.activeElement === env.tabs[5] && calls.d === 0, 'ArrowLeft manual + keyless idx');
  env.tabs[5].emit('keydown', {{ key: 'Home' }}); env.tabs[0].emit('keydown', {{ key: 'End' }}); ok(env.doc.activeElement === env.tabs[5] && calls.d === 0, 'Home/End manual');
  env.tabs[0].emit('keydown', {{ key: 'ArrowRight' }}); env.tabs[1].emit('keydown', {{ key: 'ArrowRight' }}); ok(env.doc.activeElement === env.tabs[2] && calls.p === 0, 'ArrowRight manual');
  env.tabs[2].emit('keydown', {{ key: ' ' }}); await tick();
  ok(env.panels[2].getAttribute('aria-busy') === 'false' && env.panels[2]._body.innerHTML.includes('lt-error'), 'render throw shows error + skips cache');
  env.tabs[2].emit('keydown', {{ key: 'Enter' }});
  ok(env.panels[2].getAttribute('aria-busy') === 'true' && env.panels[2]._body.innerHTML.includes('lt-skel') && env.live.textContent === 'Loading Prospects…' && env.win.location.hash === '#prospects', 'Enter loading');
  await tick(); ok(env.panels[2].getAttribute('aria-busy') === 'false' && env.panels[2]._body.innerHTML === 'P:2' && env.live.textContent === 'Prospects loaded.', 'Enter loaded');
  LT.activate('overview'); LT.activate('prospects'); await tick(); ok(calls.p === 2, 'cache hit');
  env.boot.textContent = JSON.stringify({{ active_league_slug: 'other' }}); LT.activate('prospects'); await tick(); ok(calls.p === 3, 'per-league cache');
  LT.activate('rankings'); LT.activate('rankings'); ok(calls.r === 1, 'in-flight dedup');
  rRes({{ ok: 1 }}); await tick(); ok(env.panels[3]._body.innerHTML === 'R:1', 'rankings');
  LT.activate('draft'); LT.activate('standings'); LT.activate('draft');
  ok(dRej[0].signal.aborted && calls.d === 2 && env.panels[5].getAttribute('aria-busy') === 'true', 'A->B->A starts new flight');
  dRej[0].rej(new Error('late abort')); await tick();
  ok(env.panels[5].getAttribute('aria-busy') === 'true' && !env.panels[5]._body.innerHTML.includes('lt-error'), 'aborted flight preserves new aria-busy');
  LT.activate('waivers'); await tick(); ok(env.panels[4]._body.innerHTML.includes('role="alert"') && env.live.textContent === 'Failed to load Waivers.', 'error UI');
  wFail = false; env.panels[4]._body._retry.emit('click'); ok(env.doc.activeElement === env.panels[4], 'retry focus recovery');
  await tick(); ok(env.panels[4]._body.innerHTML === 'W' && calls.w === 2, 'retry recover');
  env.win.location.hash = '#standings'; env.win.dispatchEvent('hashchange'); ok(env.tabs[1].getAttribute('aria-selected') === 'true', 'hashchange');
  const dl = mkEnv('#prospects'); let dlCalls = 0; dl.win.LeagueTabs.init(); dl.win.LeagueTabs.register('prospects', {{ load: async () => ++dlCalls }});
  await tick(); ok(dl.tabs[2].getAttribute('aria-selected') === 'true' && dlCalls === 1, 'deep link');
}})().catch(e => {{ console.error(e); process.exit(1); }});
""")
