"""Shell wiring, APG tabs, Waivers retry & Trade error/abort tests (#142 slice 3a-2)."""
from __future__ import annotations

import json, os, re, shutil, subprocess, sys, threading
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import build_fixture, remove_fixture  # noqa: E402

_TPL, _JS, _NODE = _ROOT / "web/templates/league.html", _ROOT / "web/static/league_tabs.js", shutil.which("node")
_TAB_KEYS = ("overview", "standings", "prospects", "rankings", "advanced", "waivers", "trade", "draft")
_PRES_KEYS = ("BUST_FLAG_PCT", "BUST_FLAG_MIN_FV", "PROFILE_PROVEN_REALIZATION", "PROFILE_STAR_PCT", "PROFILE_UPSIDE_STAR_PCT", "PROFILE_REGULAR_PCT", "PROFILE_BOOM_BUST_PCT", "PROFILE_LOTTERY_PCT", "PROFILE_LEGACY_CONTRIBUTOR_PCT", "PROFILE_LEGACY_LOTTERY_PCT", "PROFILE_LEGACY_STEADY_PCT", "PROFILE_LEGACY_UPSIDE_STAR_PCT")
_W_PLAYERS = [
    {"player_id": 101, "name": '<img src=x onerror="1">Zed', "pos": "SS", "age": 29, "team_abbr": "AAA", "was_dfa": True, "injured": True, "bust_pct": 18, "composite": 55, "ceiling": 55, "fv": 50, "salary": 2_000_000, "service": "3.010", "days_left": 2},
    {"player_id": 102, "name": "Ace Alpha", "pos": "SP", "age": 23, "team_abbr": "BBB", "composite": 60, "ceiling": 65, "fv": 55, "salary": 800_000, "service": "0.100", "days_left": 0},
]


@pytest.mark.real_web
def test_league_shell_assets_bootstrap_apg_and_hygiene(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_lt_shell")
    build_fixture("_lt_shell", with_ovr=True)
    try:
        from statsplusplus.web.app import create_app
        app = create_app(); app.config["TESTING"] = True
        with app.test_client() as client:
            resp = client.get("/league")
        assert resp.status_code == 200; html = resp.get_data(as_text=True)
    finally:
        remove_fixture("_lt_shell")
    assert '<link rel="stylesheet" href="/static/league_tabs.css">' in html
    main_html = html[html.index("<main>"):html.index("</main>")]
    js_pos = main_html.find('<script src="/static/league_tabs.js"></script>')
    first_inline = re.search(r"<script(?![^>]*\bsrc=)(?![^>]*\btype\s*=\s*['\"]application/json['\"])[^>]*>", main_html)
    assert js_pos > 0 and first_inline is not None and js_pos < first_inline.start()
    boot_m = re.search(r'<script type="application/json" id="league-bootstrap">(.*?)</script>', html, re.S)
    assert boot_m is not None; boot = json.loads(boot_m.group(1))
    assert boot["active_league_slug"] == "_lt_shell" and isinstance(boot["my_team_id"], int) and isinstance(boot["my_abbr"], str)
    assert isinstance(boot["year"], int) and isinstance(boot["num_teams"], int) and boot["num_teams"] > 0 and all(k in boot["pres"] for k in _PRES_KEYS)
    assert re.search(r'<div[^>]*id="lt-live-status"[^>]*role="status"[^>]*aria-live="polite"', html)
    assert 'class="lt-tablist-wrap"' in html and re.search(r'class="lt-tablist"[^>]*role="tablist"[^>]*aria-label="League views"', html)
    for k in _TAB_KEYS:
        sel, ti = ("true", "0") if k == "overview" else ("false", "-1")
        tab_m, pan_m = re.search(rf'<button[^>]*id="t-{k}"[^>]*>', html), re.search(rf'<div[^>]*id="tab-{k}"[^>]*>', html)
        assert tab_m and 'role="tab"' in tab_m.group(0) and f'aria-controls="tab-{k}"' in tab_m.group(0) and f'aria-selected="{sel}"' in tab_m.group(0) and f'tabindex="{ti}"' in tab_m.group(0)
        assert pan_m and 'role="tabpanel"' in pan_m.group(0) and f'aria-labelledby="t-{k}"' in pan_m.group(0) and 'tabindex="-1"' in pan_m.group(0)
    src = _TPL.read_text(encoding="utf-8")
    assert "#ff6b6b" not in src and ".tab-bar .tab" not in src and "🏥" not in src
    assert all(tok in src for tok in ("LeagueTabs.register('waivers'", "LeagueTabs.register('trade'", "LeagueTabs.escapeHtml", "LeagueTabs.renderError"))


@pytest.mark.skipif(_NODE is None, reason="node not installed")
def test_clear_cache_resets_aria_busy() -> None:
    assert _NODE is not None
    code = (
        f"const fs=require('fs'),vm=require('vm'),cl=()=>({{toggle(){{}},add(){{}},remove(){{}}}}),attrs={{}},body={{innerHTML:''}};"
        "const panel={id:'tab-w',classList:cl(),setAttribute:(k,v)=>(attrs[k]=String(v)),getAttribute:k=>attrs[k]||null,querySelector:()=>body};"
        "const tab={dataset:{tab:'w'},textContent:'Waivers',classList:cl(),tabIndex:0,getAttribute:k=>k==='aria-controls'?'tab-w':null,setAttribute(){},addEventListener(){}};"
        "const doc={getElementById:id=>id==='tab-w'?panel:null,querySelector:()=>({dataset:{},querySelectorAll:()=>[tab]}),addEventListener(){}};"
        "const win={document:doc,location:{hash:''},history:{replaceState(){}},addEventListener(){},AbortController,Promise};win.window=win;"
        f"vm.runInNewContext(fs.readFileSync({str(_JS)!r},'utf8'),win);win.LeagueTabs.register('w',{{load:()=>new Promise(()=>{{}})}});win.LeagueTabs.init(doc);"
        "if(attrs['aria-busy']!=='true')throw new Error('busy');win.LeagueTabs.clearCache();if(attrs['aria-busy']!=='false')throw new Error('clear');"
    )
    res = subprocess.run([_NODE, "-e", code], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr + res.stdout


@pytest.fixture(scope="module")
def _live_pw(tmp_path_factory: pytest.TempPathFactory):
    sync_api = pytest.importorskip("playwright.sync_api")
    from werkzeug.serving import make_server
    from statsplusplus.web.app import create_app
    prev = (os.environ.get("STATSPP_DATA_DIR"), os.environ.get("STATSPP_LEAGUE"))
    os.environ["STATSPP_DATA_DIR"], os.environ["STATSPP_LEAGUE"] = str(tmp_path_factory.mktemp("lt_pw")), "_lt_pw"
    build_fixture("_lt_pw", with_ovr=True)
    app = create_app(); app.config["TESTING"] = True
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        with sync_api.sync_playwright() as pw:
            try: browser = pw.chromium.launch()
            except Exception as exc: pytest.skip(f"Chromium unavailable: {exc}")
            yield browser, f"http://127.0.0.1:{srv.server_port}"; browser.close()
    finally:
        srv.shutdown(); th.join(5); remove_fixture("_lt_pw")
        for k, v in zip(("STATSPP_DATA_DIR", "STATSPP_LEAGUE"), prev):
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def _poll(page, bucket: list) -> None:
    for _ in range(50):
        if bucket: return
        page.wait_for_timeout(50)
    raise AssertionError("held request was not intercepted")


@pytest.mark.real_web
def test_browser_apg_hash_waivers_and_trade_flows(_live_pw) -> None:
    browser, base = _live_pw
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page, w_calls, o_calls, held_a, held_b = ctx.new_page(), [], [], [], []
    page.route("**/api/waiver-wire", lambda r: (w_calls.append(1), r.fulfill(status=500, body="err") if len(w_calls) == 1 else r.fulfill(status=200, content_type="application/json", body=json.dumps({"players": _W_PLAYERS}))))
    page.goto(f"{base}/league#bogus", wait_until="load")
    assert page.evaluate("location.hash") == "#overview" and page.get_attribute("#t-overview", "aria-selected") == "true"
    page.focus("#t-overview"); page.keyboard.press("End")
    assert page.evaluate("document.activeElement.id") == "t-draft" and page.get_attribute("#t-overview", "aria-selected") == "true"
    page.keyboard.press("Home")
    for _ in range(5): page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.id") == "t-waivers" and len(w_calls) == 0
    page.keyboard.press("Enter"); page.wait_for_selector('#waiver-wire-content .lt-error[role="alert"] .lt-retry')
    assert page.evaluate("location.hash") == "#waivers" and page.text_content("#waiver-count") == ""
    page.click("#waiver-wire-content .lt-retry"); page.wait_for_selector("#waiver-wire-content table.sortable tbody tr")
    assert page.evaluate("document.activeElement.id") == "tab-waivers" and page.locator("#waiver-wire-content img").count() == 0
    tbody_txt = page.inner_text("#waiver-wire-content tbody")
    assert '<img src=x onerror="1">Zed' in tbody_txt and "DFA · IL · 18% bust" in tbody_txt
    assert page.evaluate("getComputedStyle(document.querySelector('#waiver-wire-content td.lt-num')).textAlign") == "right"
    page.click('#waiver-wire-content th:has-text("Age")')
    assert page.inner_text("#waiver-wire-content tbody tr:first-child td:nth-child(3)").strip() == "23"
    page.route("**/api/org-players/*", lambda r: (o_calls.append(r.request.url), held_a.append(r) if len(o_calls) == 1 else (r.fulfill(status=500, content_type="application/json", body='{"error":"boom"}') if len(o_calls) == 2 else (held_b.append(r) if len(o_calls) == 4 else r.continue_()))))
    page.click("#t-trade"); page.wait_for_selector("#roster-a .lt-skel"); _poll(page, held_a)
    page.click("#t-overview"); assert page.get_attribute("#tab-trade", "aria-busy") == "false"
    page.click("#t-trade"); page.wait_for_selector('#roster-a .lt-error[role="alert"] .lt-retry')
    assert page.text_content("#lt-live-status") == "Failed to load organization roster."
    page.click("#roster-a .lt-retry"); page.wait_for_selector("#roster-a .trade-table"); assert page.get_attribute("#roster-a", "aria-busy") == "false"
    opts_b = page.eval_on_selector_all("#org-b option", "els => els.map(o => o.value).filter(Boolean)")
    page.select_option("#org-b", opts_b[0]); page.wait_for_selector("#roster-b .lt-skel"); _poll(page, held_b)
    page.select_option("#org-b", ""); assert page.get_attribute("#roster-b", "aria-busy") == "false" and page.inner_html("#roster-b") == ""
    page.select_option("#org-a", ""); assert page.inner_html("#roster-a") == "" and page.is_hidden("#controls-a")
    ctx_rm = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    p2, held = ctx_rm.new_page(), []
    p2.route("**/api/waiver-wire", lambda r: held.append(r))
    p2.goto(f"{base}/league#waivers", wait_until="load"); p2.wait_for_selector("#waiver-wire-content .lt-skel")
    assert p2.get_attribute("#tab-waivers", "aria-busy") == "true" and p2.text_content("#waiver-count") == "(Loading…)"
    assert p2.evaluate("getComputedStyle(document.querySelector('#waiver-wire-content .lt-skel-bar')).animationName") == "none"
    _poll(p2, held); held[0].fulfill(status=200, content_type="application/json", body='{"players":[]}')
    p2.wait_for_selector("#waiver-wire-content .lt-empty")
    assert p2.evaluate("['main','.lt-tablist-wrap','#tab-waivers .panel'].every(s => document.querySelector(s).getBoundingClientRect().width <= 390)")
    ctx_rm.close(); ctx.close()


@pytest.mark.real_web
def test_browser_axe_lazy_states(_live_pw) -> None:
    axe_path = os.environ.get("UI_CHECK_AXE_JS")
    if not axe_path or not Path(axe_path).is_file():
        pytest.skip("axe-core unavailable (set UI_CHECK_AXE_JS)")
    axe_js, (browser, base) = Path(axe_path).read_text(encoding="utf-8"), _live_pw
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    pg, w_step, o_step, held_w = ctx.new_page(), [0], [0], []
    def check(*sels: str) -> None:
        pg.evaluate(axe_js)
        for sel in sels:
            vs = pg.evaluate(f"axe.run(document.querySelector({sel!r}), {{runOnly: {{type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}}}})")["violations"]
            assert not [v["id"] for v in vs if v.get("impact") in ("critical", "serious")], f"axe on {sel}: {vs}"
    pg.route("**/api/waiver-wire", lambda r: (w_step.__setitem__(0, w_step[0] + 1), held_w.append(r) if w_step[0] == 1 else r.fulfill(status=200, content_type="application/json", body=json.dumps({"players": _W_PLAYERS if w_step[0] == 2 else []}))))
    pg.route("**/api/org-players/*", lambda r: (o_step.__setitem__(0, o_step[0] + 1), r.fulfill(status=500, content_type="application/json", body='{"error":"e"}') if o_step[0] == 1 else r.continue_()))
    pg.goto(f"{base}/league#waivers", wait_until="load"); pg.wait_for_selector("#waiver-wire-content .lt-skel"); _poll(pg, held_w); check(".lt-tablist-wrap", "#tab-waivers")
    held_w[0].fulfill(status=500, body="err"); pg.wait_for_selector("#waiver-wire-content .lt-error"); check(".lt-tablist-wrap", "#tab-waivers")
    pg.click("#waiver-wire-content .lt-retry"); pg.wait_for_selector("#waiver-wire-content table.sortable tbody tr"); check(".lt-tablist-wrap", "#tab-waivers")
    pg.evaluate("LeagueTabs.reload('waivers')"); pg.wait_for_selector("#waiver-wire-content .lt-empty"); check("#tab-waivers")
    pg.click("#t-trade"); pg.wait_for_selector("#roster-a .lt-error"); check(".lt-tablist-wrap", "#tab-trade")
    pg.click("#roster-a .lt-retry"); pg.wait_for_selector("#roster-a .trade-table"); check(".lt-tablist-wrap", "#tab-trade")
    ctx.close()
