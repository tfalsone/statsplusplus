"""Lazy Advanced Scatter tab API, caching, markup, Playwright & axe tests (#142 slice 3d)."""
from __future__ import annotations

import json, os, re, sys, threading
from pathlib import Path
import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import build_fixture, remove_fixture  # noqa: E402

_CSS, _TPL, _JS = _ROOT / "web/static/league_tabs.css", _ROOT / "web/templates/league.html", _ROOT / "web/static/league_advanced.js"
_BASE = {"hitter_stats": ["OPS", "HR"], "pitcher_stats": ["ERA", "K/9"], "hitter_ratings": ["Contact"], "pitcher_ratings": ["Stuff"], "hitter_pos": ["CF", "SS"], "pitcher_pos": ["SP", "RP"], "direction": {"OPS": "high", "HR": "high", "ERA": "low", "K/9": "high"}, "lgavg": {"OPS": 0.75, "ERA": 4.0}, "pa_qual": 50, "ip_qual": 20, "pa_floor": 10, "ip_floor": 5, "decimals": {"OPS": 3, "ERA": 2}, "descriptions": {"OPS": "On-base plus slugging."}, "stats_season": 2033}
_HIT = [{"pid": 100, "name": "Ace Hitter", "team": "TST", "pos": "CF", "mine": 1, "pt": 120, "OPS": 0.89, "HR": 22, "Contact": 65}]
_PIT = [{"pid": 101, "name": "Ace Pitcher", "team": "TST", "pos": "SP", "mine": 1, "pt": 60.0, "ERA": 2.95, "K/9": 10.4, "Stuff": 70}]
_BOTH, _NO_HIT, _NO_PIT, _EMPTY = {**_BASE, "hitters": _HIT, "pitchers": _PIT}, {**_BASE, "hitters": [], "pitchers": _PIT}, {**_BASE, "hitters": _HIT, "pitchers": []}, {**_BASE, "hitters": [], "pitchers": []}

@pytest.mark.real_web
def test_league_get_skips_scatter_and_shell_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_sc_spy"); build_fixture("_sc_spy", with_ovr=True)
    try:
        import queries; from statsplusplus.web.app import create_app
        calls, orig = [0], queries.get_scatter_data
        monkeypatch.setattr(queries, "get_scatter_data", lambda *a, **kw: (calls.__setitem__(0, calls[0] + 1), orig(*a, **kw))[1])
        app = create_app(); app.config["TESTING"] = True
        with app.test_client() as client: resp = client.get("/league")
        assert resp.status_code == 200 and calls == [0]; html = resp.get_data(as_text=True)
    finally: remove_fixture("_sc_spy")
    panel = re.search(r'<div[^>]*id="tab-advanced"[^>]*data-lazy-tab="advanced"[^>]*>(.*?)<script src="/static/league_advanced\.js"></script>', html, re.S)
    assert panel is not None and "<style" not in panel.group(1) and all(tok in panel.group(1) for tok in ('id="advanced-status" data-lt-body', 'id="advanced-content" class="lt-hidden"', '<h2>Advanced Stats</h2>', '<button type="button" id="adv-bat"', 'aria-pressed="true"', '<button type="button" id="adv-pit"', 'aria-pressed="false"', '<label for="adv-x"', '<label for="adv-y"', '<button type="button" class="btn btn-sm" id="adv-add"', '<button type="button" class="btn btn-sm" id="adv-rm"', '<button type="button" class="adv-poschip lt-adv-chip"'))
    src, css, js = _TPL.read_text(encoding="utf-8"), _CSS.read_text(encoding="utf-8"), _JS.read_text(encoding="utf-8")
    assert "scatter|tojson" not in src and '<script src="/static/league_advanced.js"></script>' in src and "LeagueTabs.register('advanced'" not in src and "<style>.adv-poschip" not in src
    assert "LeagueTabs.register('advanced'" in js and "{{" not in js and "window.AdvChart" in js and "window.advSide" in js and "window.advPosAll" in js
    assert all(tok in css for tok in (".lt-panel .adv-poschip", ".lt-panel .adv-poschip.on", ".lt-panel .advdot", ".lt-panel .adv-selwrap"))
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"/\*.*?\*/", "", css, flags=re.S))

@pytest.mark.real_web
def test_api_league_scatter_cache_isolation_and_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_sc_ovr")
    build_fixture("_sc_ovr", with_ovr=True); build_fixture("_sc_noovr", with_ovr=False)
    try:
        import queries; from statsplusplus.web.app import create_app
        calls, orig, built = [0], queries.get_scatter_data, []
        def _spy(*a, **kw):
            calls[0] += 1; d = orig(*a, **kw)
            if os.environ.get("_STAG") and d.get("hitters"): d["hitters"][0]["name"] = os.environ["_STAG"]
            built.append(d); return d
        monkeypatch.setattr(queries, "get_scatter_data", _spy)
        app = create_app(); app.config["TESTING"] = True; cache = app.extensions["league_cache"]
        with app.test_client() as client:
            monkeypatch.setenv("_STAG", "SC-ALPHA")
            r1 = client.get("/api/league/scatter"); built[0]["hitters"][0]["name"] = "MUTATED-SRC"
            r2 = client.get("/api/league/scatter")
            assert r1.status_code == 200 and r2.status_code == 200 and calls == [1]
            d1 = r1.get_json(); assert d1 == r2.get_json() and d1["hitters"][0]["name"] == "SC-ALPHA" and {"hitters", "pitchers", "hitter_stats", "pitcher_stats"}.issubset(d1)
            sig = cache.league_signature("_sc_ovr", tmp_path / "_sc_ovr")
            mut = cache.get_or_set_league("_sc_ovr", sig, "league_scatter", lambda: {}, copy_value=True); mut["hitters"][0]["name"] = "MUTATED"
            assert client.get("/api/league/scatter").get_json()["hitters"][0]["name"] == "SC-ALPHA" and calls == [1]
            with client.session_transaction() as sess: sess["active_league"] = "_sc_noovr"
            monkeypatch.setenv("_STAG", "SC-BETA")
            r_no = client.get("/api/league/scatter"); assert r_no.status_code == 200 and calls == [2] and r_no.get_json()["hitters"][0]["name"] == "SC-BETA"
            with client.session_transaction() as sess: sess["active_league"] = "_sc_ovr"
            assert client.get("/api/league/scatter").get_json()["hitters"][0]["name"] == "SC-ALPHA" and calls == [2]
            app.extensions.pop("league_cache", None)
            assert client.get("/api/league/scatter").status_code == 200 and calls == [3]
    finally: remove_fixture("_sc_ovr"); remove_fixture("_sc_noovr")

@pytest.fixture(scope="module")
def _live_pw(tmp_path_factory: pytest.TempPathFactory):
    sync_api = pytest.importorskip("playwright.sync_api")
    from werkzeug.serving import make_server; from statsplusplus.web.app import create_app
    prev = (os.environ.get("STATSPP_DATA_DIR"), os.environ.get("STATSPP_LEAGUE"))
    os.environ["STATSPP_DATA_DIR"], os.environ["STATSPP_LEAGUE"] = str(tmp_path_factory.mktemp("sc_pw")), "_sc_pw"
    build_fixture("_sc_pw", with_ovr=True); app = create_app(); app.config["TESTING"] = True
    srv = make_server("127.0.0.1", 0, app, threaded=True); th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        with sync_api.sync_playwright() as pw:
            try: browser = pw.chromium.launch()
            except Exception as exc: pytest.skip(f"Chromium unavailable: {exc}")
            yield browser, f"http://127.0.0.1:{srv.server_port}"; browser.close()
    finally:
        srv.shutdown(); th.join(5); remove_fixture("_sc_pw")
        for k, v in zip(("STATSPP_DATA_DIR", "STATSPP_LEAGUE"), prev): os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

def _wire_errs(page, errors: list[str]) -> None:
    page.on("pageerror", lambda e: None if ("Cannot set properties of null (setting 'innerHTML')" in str(e) and "renderMyPicks" in (getattr(e, "stack", "") or str(e))) else errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "status of 500" not in m.text else None)

@pytest.mark.real_web
def test_browser_scatter_lazy_retry_cache_empty_sides_and_narrow(_live_pw) -> None:
    browser, base = _live_pw
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}); page, calls, errors = ctx.new_page(), [], []; _wire_errs(page, errors)
    seq = [None, _BOTH, _NO_HIT, _NO_PIT, {**_EMPTY, "bb": {"seasons": [2033, 2032], "season": 2033, "has_data": False, "keys": [], "bip_floor": 10, "bip_default": 50, "bip_max": 200, "bip_step": 5}}]
    page.route("**/api/league/scatter", lambda r: (calls.append(1), r.fulfill(status=500, body="err") if seq[min(len(calls) - 1, 4)] is None else r.fulfill(status=200, content_type="application/json", body=json.dumps(seq[min(len(calls) - 1, 4)]))))
    page.route("**/api/league/advanced*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({**_BOTH, "bb": {"seasons": [2033, 2032], "season": 2032, "has_data": True, "keys": [], "bip_floor": 10, "bip_default": 50, "bip_max": 200, "bip_step": 5}})))
    page.goto(f"{base}/league", wait_until="load"); assert len(calls) == 0 and "lt-hidden" in (page.get_attribute("#advanced-content", "class") or "")
    page.click("#t-advanced"); page.wait_for_selector('#advanced-status .lt-error[role="alert"] .lt-retry'); assert "lt-hidden" in (page.get_attribute("#advanced-content", "class") or "")
    page.click("#advanced-status .lt-retry"); page.wait_for_selector("#adv-chart circle.advdot")
    assert page.evaluate("document.activeElement.id") == "tab-advanced" and len(calls) == 2 and "lt-hidden" not in (page.get_attribute("#advanced-content", "class") or "")
    assert page.get_attribute("#adv-wrap", "tabindex") is None and page.get_attribute("#adv-wrap", "role") is None
    page.focus("#adv-pit"); page.keyboard.press("Enter"); assert page.get_attribute("#adv-pit", "aria-pressed") == "true" and page.get_attribute("#adv-bat", "aria-pressed") == "false"
    page.click("#t-overview"); page.click("#t-advanced"); assert len(calls) == 2 and page.locator("#adv-chart circle.advdot").count() == 1
    page.evaluate("LeagueTabs.reload('advanced')"); page.wait_for_function("document.getElementById('adv-note').textContent.includes('No qualifying hitters')")
    page.click("#adv-add"); assert page.locator("#adv-chart circle.advdot").count() == 0; page.click("#adv-pit"); assert page.locator("#adv-chart circle.advdot").count() == 1
    page.evaluate("LeagueTabs.reload('advanced')"); page.wait_for_selector("#adv-chart circle.advdot")
    page.click("#adv-pit"); page.wait_for_function("document.getElementById('adv-note').textContent.includes('No qualifying pitchers')"); assert page.locator("#adv-chart circle.advdot").count() == 0
    page.evaluate("LeagueTabs.reload('advanced')"); page.wait_for_selector('#advanced-status .lt-empty a.lt-cta[href="/settings"]')
    assert "lt-hidden" in (page.get_attribute("#advanced-content", "class") or "") and page.is_visible("#adv-season-bar")
    page.click("#advs-prev"); page.wait_for_selector("#adv-chart circle.advdot"); assert "lt-hidden" not in (page.get_attribute("#advanced-content", "class") or "")
    ctx_n = browser.new_context(viewport={"width": 390, "height": 844}); pn = ctx_n.new_page(); _wire_errs(pn, errors)
    pn.route("**/api/league/scatter", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(_BOTH)))
    pn.goto(f"{base}/league#advanced", wait_until="load"); pn.wait_for_selector("#adv-chart circle.advdot")
    assert pn.get_attribute("#adv-wrap", "tabindex") == "0" and pn.get_attribute("#adv-wrap", "role") == "region" and pn.get_attribute("#adv-wrap", "aria-label") == "Advanced stats chart"
    assert pn.evaluate("['main','.lt-tablist-wrap','#tab-advanced','#tab-advanced .panel'].every(s => document.querySelector(s).getBoundingClientRect().width <= 390)") and not errors
    ctx_n.close(); ctx.close()

@pytest.mark.real_web
def test_browser_axe_scatter_desktop_and_narrow(_live_pw) -> None:
    axe_path = os.environ.get("UI_CHECK_AXE_JS")
    if not axe_path or not Path(axe_path).is_file(): pytest.skip("axe-core unavailable (set UI_CHECK_AXE_JS)")
    axe_js, (browser, base) = Path(axe_path).read_text(encoding="utf-8"), _live_pw
    for vp in ({"width": 1280, "height": 800}, {"width": 390, "height": 844}):
        ctx = browser.new_context(viewport=vp); pg, step, held, errs = ctx.new_page(), [0], [], []
        _wire_errs(pg, errs)
        def _mk(s, h): return lambda r: (s.__setitem__(0, s[0] + 1), h.append(r) if s[0] == 1 else (r.fulfill(status=500, body="err") if s[0] == 2 else r.fulfill(status=200, content_type="application/json", body=json.dumps(_EMPTY))))
        pg.route("**/api/league/scatter", _mk(step, held)); pg.goto(f"{base}/league#advanced", wait_until="load")
        def _axe(sel: str) -> None:
            pg.evaluate(axe_js)
            vs = pg.evaluate("axe.run(document.querySelector('#tab-advanced'), {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})")["violations"]
            assert not [v["id"] for v in vs if v.get("impact") in ("critical", "serious")], f"axe {vp} {sel}: {vs}"
        pg.wait_for_selector("#advanced-status .lt-skel"); _axe(".lt-skel")
        held[0].fulfill(status=200, content_type="application/json", body=json.dumps(_BOTH))
        pg.wait_for_selector("#adv-chart circle.advdot"); _axe("#adv-chart")
        for sel in ("#advanced-status .lt-error", "#advanced-status .lt-empty"):
            pg.evaluate("LeagueTabs.reload('advanced')"); pg.wait_for_selector(sel); _axe(sel)
        assert not errs; ctx.close()
