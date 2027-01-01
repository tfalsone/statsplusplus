"""Tests for global nav progress bar, pending state & guarded prefetch (#142 slice 4a)."""
from __future__ import annotations

import json, os, re, shutil, subprocess, sys, threading
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import build_fixture, remove_fixture  # noqa: E402

_CSS, _JS = _ROOT / "web/static/nav_progress.css", _ROOT / "web/static/nav_progress.js"
_STYLE, _BASE, _NODE = _ROOT / "web/static/style.css", _ROOT / "web/templates/base.html", shutil.which("node")


def test_nav_progress_assets_hygiene_and_base_markup() -> None:
    """AC-3 & AC-8: Scoped .np-* CSS using :root tokens only, z-index 980, reduced-motion, valid JS."""
    css = re.sub(r"/\*.*?\*/", "", _CSS.read_text(encoding="utf-8"), flags=re.S)
    assert not re.search(r"@layer\b|#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(", css, re.I)
    root = re.search(r":root\s*\{([^}]*)\}", _STYLE.read_text(encoding="utf-8"), flags=re.S)
    assert root is not None
    allowed = set(re.findall(r"--[a-z0-9-]+(?=\s*:)", root.group(1)))
    used = set(re.findall(r"var\((--[a-z0-9-]+)\)", css))
    assert used and used.issubset(allowed), f"Undefined tokens: {used - allowed}"
    no_kf = re.sub(r"@keyframes\s+[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css, flags=re.S)
    for m in re.finditer(r"([^{}]+)\{", re.sub(r"@media[^{]+\{", "", no_kf)):
        for sel in (s.strip() for s in m.group(1).split(",") if s.strip()):
            assert sel.startswith(".np-"), f"Unprefixed CSS selector: {sel!r}"
    assert re.search(r"z-index\s*:\s*980\b", css)
    rm_m = re.search(r"@media\s*\(prefers-reduced-motion\s*:\s*reduce\)\s*\{(.*)\}\s*$", css, re.S)
    assert rm_m and rm_m.group(1).count("animation: none") >= 2
    base = _BASE.read_text(encoding="utf-8")
    for tok in ('href="/static/nav_progress.css"', 'src="/static/nav_progress.js" defer', 'id="np-bar"', 'aria-hidden="true"'):
        assert tok in base
    assert re.search(r'id="np-live-status"[^>]*role="status"[^>]*aria-live="polite"', base)
    assert re.search(r'<script type="application/json" id="np-bootstrap">', base)
    if _NODE:
        res = subprocess.run([_NODE, "--check", str(_JS)], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr


@pytest.fixture(scope="module")
def _live_pw(tmp_path_factory: pytest.TempPathFactory):
    sync_api = pytest.importorskip("playwright.sync_api")
    from werkzeug.serving import make_server
    from statsplusplus.web.app import create_app

    prev = (os.environ.get("STATSPP_DATA_DIR"), os.environ.get("STATSPP_LEAGUE"))
    data_dir = tmp_path_factory.mktemp("np_pw")
    os.environ["STATSPP_DATA_DIR"], os.environ["STATSPP_LEAGUE"] = str(data_dir), "_np_a"
    build_fixture("_np_a", with_ovr=True)
    build_fixture("_np_b", with_ovr=True)
    cfg_b = data_dir / "_np_b" / "config" / "league_settings.json"
    cfg_b.write_text(json.dumps({**json.loads(cfg_b.read_text()), "league": "Bravo League"}))
    app = create_app(); app.config["TESTING"] = True
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        with sync_api.sync_playwright() as pw:
            try: browser = pw.chromium.launch()
            except Exception as exc: pytest.skip(f"Chromium unavailable: {exc}")
            yield browser, f"http://127.0.0.1:{srv.server_port}"; browser.close()
    finally:
        srv.shutdown(); th.join(5); remove_fixture("_np_a"); remove_fixture("_np_b")
        for k, v in zip(("STATSPP_DATA_DIR", "STATSPP_LEAGUE"), prev):
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


@pytest.mark.real_web
def test_nav_progress_click_exclusions_layout_and_reset(_live_pw) -> None:
    """AC-1: Sync bar/pending/live-status, 0px sibling shift, exclusions & lifecycle reset."""
    browser, base = _live_pw
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page(); page.clock.install(); page.goto(f"{base}/league", wait_until="load")
    assert json.loads(page.text_content("#np-bootstrap") or "{}").get("active_league_slug") == "_np_a"
    res = page.evaluate("""() => {
      const box = document.createElement('div');
      box.innerHTML = '<a id="t-ok" href="/settings">Settings</a><a id="t-prev" href="/settings">P</a>'
        + '<a id="t-cur" href="/league">Cur</a><a id="t-blank" href="/settings" target="_blank">B</a>'
        + '<a id="t-dl" href="/settings" download>D</a><a id="t-hash" href="#top">H</a>'
        + '<a id="t-ext" href="https://example.com/x">E</a><a id="t-sw" href="/switch-league/_np_b">S</a>'
        + '<a id="t-ref" href="/refresh">R</a><a id="t-api" href="/api/game-date">A</a><a id="t-onb" href="/onboard">O</a>';
      document.body.appendChild(box);
      const bar = document.getElementById('np-bar'), live = document.getElementById('np-live-status');
      const active = () => bar.classList.contains('np-active');
      const stopNav = e => e.preventDefault();
      window.addEventListener('click', stopNav);
      const prevEl = document.getElementById('t-prev');
      prevEl.addEventListener('click', e => e.preventDefault());
      prevEl.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));
      const excl = { prevented: active() };
      for (const id of ['t-cur','t-blank','t-dl','t-hash','t-ext','t-sw','t-ref','t-api','t-onb']) {
        document.getElementById(id).dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));
        excl[id] = active();
      }
      const ok = document.getElementById('t-ok');
      for (const [k, o] of [['mid',{button:1}],['ctrl',{ctrlKey:true}],['meta',{metaKey:true}],['shift',{shiftKey:true}],['alt',{altKey:true}]]) {
        ok.dispatchEvent(new MouseEvent('click', Object.assign({bubbles: true, cancelable: true, button: 0}, o)));
        excl[k] = active();
      }
      window.removeEventListener('click', stopNav);
      const navLink = document.querySelector('header nav a[href="/settings"]');
      const sib = navLink.nextElementSibling, leftBefore = sib.getBoundingClientRect().left;
      let snap = null;
      window.addEventListener('click', e => {
        snap = { active: active(), pending: navLink.classList.contains('np-pending'), live: live.textContent, shift: Math.abs(sib.getBoundingClientRect().left - leftBefore) };
        e.preventDefault();
      }, { once: true });
      navLink.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));
      return { excl, snap };
    }""")
    assert not any(res["excl"].values()), f"Excluded click triggered bar: {res['excl']}"
    assert res["snap"] == {"active": True, "pending": True, "live": "Loading Settings\u2026", "shift": 0}
    for ev in ("new PageTransitionEvent('pageshow', {persisted: true})", "new PageTransitionEvent('pagehide')", "new Event('load')"):
        page.evaluate(f"window.dispatchEvent({ev})")
        assert page.evaluate("!document.getElementById('np-bar').classList.contains('np-active') && !document.querySelector('header nav a[href=\"/settings\"]').classList.contains('np-pending')")
        assert page.text_content("#np-live-status") == ""
        page.evaluate("(() => { window.addEventListener('click', e => e.preventDefault(), {once: true}); document.querySelector('header nav a[href=\"/settings\"]').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0})); })()")
    chk = "document.getElementById('np-bar').classList.contains('np-active') && document.querySelector('header nav a[href=\"/settings\"]').classList.contains('np-pending')"
    assert page.evaluate(chk)
    page.clock.fast_forward(10500)
    assert page.evaluate(f"!document.getElementById('np-bar').classList.contains('np-active') && !document.querySelector('header nav a[href=\"/settings\"]').classList.contains('np-pending')")
    ctx.close()


@pytest.mark.real_web
def test_nav_prefetch_wire_dedup_switch_and_reduced_motion(_live_pw) -> None:
    """AC-2 & AC-3: Real wire prefetch, in-flight dedup, live league switch, guards & reduced motion."""
    browser, base = _live_pw
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    page.add_init_script("""(function(){window.__cacheModes=[];const f=window.fetch.bind(window);
      window.fetch=function(u,i){if(i&&i.headers&&i.headers['X-SPP-Prefetch']==='1')window.__cacheModes.push({c:i.cache,cr:i.credentials,p:i.priority});return f(u,i);};})();""")
    wire, held, cl_held = [], [], []
    def _intercept(route):
        if route.request.headers.get("x-spp-prefetch") == "1":
            wire.append(route.request.url)
            if route.request.url.endswith("/settings") and not held: held.append(route); return
            if route.request.url.endswith("/changelog"): cl_held.append(route); return
            route.fulfill(status=200, content_type="text/html", body="ok"); return
        route.continue_()
    page.route(f"{base}/**", _intercept)
    page.goto(f"{base}/league", wait_until="load")
    page.hover('header nav a[href="/settings"]'); page.wait_for_timeout(120)
    assert len(held) == 1 and len(wire) == 1
    page.focus('header nav a[href="/settings"]'); page.wait_for_timeout(30)
    assert len(wire) == 1, "in-flight prefetch must deduplicate"
    held[0].fulfill(status=200, content_type="text/html", body="ok"); page.wait_for_timeout(30)
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.focus('header nav a[href="/settings"]'); page.wait_for_timeout(30)
    assert len(wire) == 1 and page.evaluate("window.__cacheModes")[0] == {"c": "no-store", "cr": "same-origin", "p": "low"}
    page.focus('footer a[href="/changelog"]'); page.wait_for_timeout(30)
    assert len(cl_held) == 1
    page.evaluate("(() => { const sr = document.getElementById('search-results'); sr.innerHTML = '<a id=\"sr-p\" href=\"/player/100\">P</a>'; document.getElementById('sr-p').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, button: 0})); })()")
    page.wait_for_timeout(30); assert any(u.endswith("/player/100") for u in wire)
    before = len(wire)
    page.evaluate("""() => {
      const w = document.createElement('span');
      w.innerHTML = '<a class="ex" href="/switch-league/_np_b">S</a><a class="ex" href="/refresh">R</a><a class="ex" href="/api/game-date">A</a><a class="ex" href="/onboard">O</a>'
        + '<a class="ex" href="/team/1" target="_blank">B</a><a class="ex" href="/team/1" download>D</a><a class="ex" href="#sec">H</a><a class="ex" href="https://example.com/z">E</a><a id="ex-mod" href="/team/1">M</a>';
      document.querySelector('header nav').appendChild(w);
      w.querySelectorAll('a.ex').forEach(a => a.dispatchEvent(new FocusEvent('focusin', {bubbles: true})));
      const m = document.getElementById('ex-mod');
      m.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, button: 0, metaKey: true}));
      m.dispatchEvent(new PointerEvent('pointerenter', {bubbles: false, ctrlKey: true}));
      m.addEventListener('pointerdown', e => e.preventDefault(), {once: true});
      m.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, cancelable: true, button: 0}));
    }""")
    page.wait_for_timeout(90); assert len(wire) == before
    # In-page switch click (preventDefault on window bubble) clears warmed keys & guards stale in-flight myGen === gen.
    page.evaluate("(() => { window.addEventListener('click', e => e.preventDefault(), {once: true}); document.querySelector('a.ex[href=\"/switch-league/_np_b\"]').dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0})); })()")
    page.focus('header nav a[href="/settings"]'); page.focus('footer a[href="/changelog"]'); page.wait_for_timeout(30)
    assert len([u for u in wire if u.endswith("/settings")]) == 2 and len(cl_held) == 2
    cl_held[0].fulfill(status=200, content_type="text/html", body="ok"); page.wait_for_timeout(30)
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.focus('footer a[href="/changelog"]'); page.wait_for_timeout(30)
    assert len(cl_held) == 2, "stale pre-switch finally must not clear new inFlight guard"
    cl_held[1].fulfill(status=200, content_type="text/html", body="ok")
    # saveData suppresses prefetch; then restore and run real /switch-league/_np_b navigation.
    before_sd = len(wire)
    page.evaluate("(() => { Object.defineProperty(navigator, 'connection', {value: {saveData: true}, configurable: true}); const a = document.createElement('a'); a.href = '/team/1/minors'; document.querySelector('header nav').appendChild(a); a.dispatchEvent(new FocusEvent('focusin', {bubbles: true})); })()")
    page.wait_for_timeout(50); assert len(wire) == before_sd
    page.evaluate("Object.defineProperty(navigator, 'connection', {value: {saveData: false}, configurable: true})")
    with page.expect_navigation(wait_until="load"):
        page.click('header nav .nav-dropdown-btn'); page.click('header nav a[href="/switch-league/_np_b"]')
    assert "Bravo League" in page.title() and json.loads(page.text_content("#np-bootstrap") or "{}").get("active_league_slug") == "_np_b"
    ctx.close()

    # AC-3: prefers-reduced-motion: reduce disables bar & dot animations while bar stays visible.
    rm_ctx = browser.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
    rm_page = rm_ctx.new_page(); rm_page.goto(f"{base}/league", wait_until="load")
    st = rm_page.evaluate("""() => {
      const a = document.querySelector('header nav a[href="/settings"]');
      window.addEventListener('click', e => e.preventDefault(), {once: true});
      a.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, button: 0}));
      return { op: getComputedStyle(document.getElementById('np-bar')).opacity,
               bar: getComputedStyle(document.querySelector('#np-bar .np-bar-inner')).animationName,
               dot: getComputedStyle(a, '::after').animationName };
    }""")
    assert st == {"op": "1", "bar": "none", "dot": "none"}
    rm_ctx.close()
