"""Lazy Positional Rankings API, caching, markup, Playwright & axe tests (#142 slice 3b)."""
from __future__ import annotations

import json, os, re, sys, threading
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import build_fixture, remove_fixture  # noqa: E402

_CSS, _TPL, _PARTIAL = _ROOT / "web/static/league_tabs.css", _ROOT / "web/templates/league.html", _ROOT / "web/templates/_league_rankings.html"
_CHIP = {"run": "45-55", "most_likely": "50", "fv": 55, "upside": 65, "fv_x": 0.5, "upside_x": 0.7, "segments": [{"kind": "bust", "pct": 18, "zero": False}, {"kind": "run", "pct": 52, "zero": False}]}
_RICH = [
    ("CF", {"label": "Center Field", "mlb": [
        {"pid": 100, "name": "Joe Hitter", "age": 27, "team": "TST", "is_fa": False, "composite": 60, "vs_avg": 5, "off": 62, "def": 55, "ceiling": 64, "rank": 1},
        {"pid": 200, "name": "Rival Bat", "age": 29, "team": "RIV", "is_fa": False, "composite": 50, "vs_avg": -5, "off": 48, "def": 52, "ceiling": 54, "rank": 2},
        {"pid": 300, "name": "Free Agent", "age": 24, "team": "FA", "is_fa": True, "composite": 55, "vs_avg": 0, "off": None, "def": None, "ceiling": None, "rank": 3},
    ], "prospects": [
        {"pid": 103, "name": "Bob Prospect", "age": 21, "team": "TST", "fv": 55, "fv_str": "55", "bust_pct": 18.0, "fv_if_works": 65.0, "upside": "High", "ceiling": 62, "surplus": 32_000_000, "dev": {"icon": "⚡", "css_class": "rising", "label": "Rising", "confidence": "High", "z": 1.4, "dim": False}, "rank": 1, "chip": _CHIP},
        {"pid": 203, "name": "Rival Kid", "age": 19, "team": "RIV", "fv": 45, "fv_str": "45+", "bust_pct": 42.0, "fv_if_works": 55.0, "upside": "Medium", "ceiling": 55, "surplus": 8_000_000, "dev": {"icon": "⚠", "css_class": "stalled", "label": "Stalled", "confidence": "Low", "z": -1.1, "dim": True}, "rank": 2, "chip": _CHIP},
        {"pid": 204, "name": "Unrefreshed Kid", "age": 20, "team": "TST", "fv": 40, "fv_str": "40", "bust_pct": None, "fv_if_works": None, "upside": None, "ceiling": 50, "surplus": 2_000_000, "dev": {"icon": "↗", "css_class": "onpace", "label": "On pace", "confidence": "High", "z": 0.1, "dim": False}, "rank": 3, "chip": None},
    ]}),
    ("SP", {"label": "Starting Pitcher", "mlb": [], "prospects": []}),
]


@pytest.mark.real_web
def test_league_get_skips_positional_rankings_and_shell_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_rk_spy"); build_fixture("_rk_spy", with_ovr=True)
    try:
        import queries; from statsplusplus.web.app import create_app
        calls, orig = [0], queries.get_positional_rankings
        monkeypatch.setattr(queries, "get_positional_rankings", lambda: (calls.__setitem__(0, calls[0] + 1), orig())[1])
        app = create_app(); app.config["TESTING"] = True
        with app.test_client() as client: resp = client.get("/league")
        assert resp.status_code == 200 and calls[0] == 0; html = resp.get_data(as_text=True)
    finally: remove_fixture("_rk_spy")
    panel = re.search(r'<div[^>]*id="tab-rankings"[^>]*data-lazy-tab="rankings"[^>]*>(.*?)\n</div>', html, re.S)
    assert panel is not None and '<div id="rankings-content" data-lt-body></div>' in panel.group(1) and "<style" not in panel.group(1) and "pos-subtab" not in panel.group(1)
    src, css = _TPL.read_text(encoding="utf-8"), _CSS.read_text(encoding="utf-8")
    assert "showPosGroup" not in src and "LeagueTabs.register('rankings'" in src and "<style" not in _PARTIAL.read_text(encoding="utf-8")
    assert ".lt-pos-grid" in css and ".lt-pos-subtab:focus-visible" in css and "max-width: 960px" in css
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"/\*.*?\*/", "", css, flags=re.S))


@pytest.mark.real_web
def test_api_league_rankings_cache_isolation_fallback_and_markup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_rk_ovr")
    build_fixture("_rk_ovr", with_ovr=True); build_fixture("_rk_noovr", with_ovr=False)
    try:
        import queries
        from flask import render_template
        from statsplusplus.web.app import create_app
        calls = 0; orig = queries.get_positional_rankings
        def _spy():
            nonlocal calls; calls += 1
            rows = orig()
            if os.environ.get("_TAG"): rows[0][1]["label"] = os.environ["_TAG"]
            return rows
        monkeypatch.setattr(queries, "get_positional_rankings", _spy)
        app = create_app(); app.config["TESTING"] = True
        with app.test_client() as client:
            monkeypatch.setenv("_TAG", "LG-ALPHA")
            r1, r2 = client.get("/api/league/rankings"), client.get("/api/league/rankings")
            assert r1.status_code == 200 and r2.status_code == 200 and calls == 1
            d1 = r1.get_json(); assert d1 == r2.get_json() and d1["group_count"] > 0 and "LG-ALPHA" in d1["html"]
            with client.session_transaction() as sess: sess["active_league"] = "_rk_noovr"
            monkeypatch.setenv("_TAG", "LG-BETA")
            r_noovr = client.get("/api/league/rankings")
            assert r_noovr.status_code == 200 and calls == 2 and "LG-BETA" in r_noovr.get_json()["html"] and "LG-ALPHA" not in r_noovr.get_json()["html"]
            with client.session_transaction() as sess: sess["active_league"] = "_rk_ovr"
            assert "LG-ALPHA" in client.get("/api/league/rankings").get_json()["html"] and calls == 2
            app.extensions.pop("league_cache", None)  # graceful uncached fallback
            assert client.get("/api/league/rankings").status_code == 200 and calls == 3
        with app.test_request_context("/api/league/rankings"):
            empty_html = render_template("_league_rankings.html", pos_rankings=[], my_abbr="TST")
        html = d1["html"]
    finally:
        remove_fixture("_rk_ovr"); remove_fixture("_rk_noovr")
    assert 'class="lt-empty"' in empty_html and 'href="/settings"' in empty_html
    assert "<style" not in html and 'colspan="10"' not in html and 'colspan="12"' in html
    assert all(tok in html for tok in ('class="pos-subtab lt-pos-subtab active"', 'aria-controls="pos-', 'aria-pressed="true"', 'aria-pressed="false"', 'class="lt-pos-legend"', 'class="lt-pos-grid"', 'class="lt-scroll"', 'data-sort="num" data-sort-best="low"', 'class="lt-num" data-sort-value='))


@pytest.fixture(scope="module")
def _live_pw(tmp_path_factory: pytest.TempPathFactory):
    sync_api = pytest.importorskip("playwright.sync_api")
    from werkzeug.serving import make_server
    from statsplusplus.web.app import create_app
    prev = (os.environ.get("STATSPP_DATA_DIR"), os.environ.get("STATSPP_LEAGUE"))
    os.environ["STATSPP_DATA_DIR"], os.environ["STATSPP_LEAGUE"] = str(tmp_path_factory.mktemp("rk_pw")), "_rk_pw"
    build_fixture("_rk_pw", with_ovr=True)
    app = create_app(); app.config["TESTING"] = True
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        with sync_api.sync_playwright() as pw:
            try: browser = pw.chromium.launch()
            except Exception as exc: pytest.skip(f"Chromium unavailable: {exc}")
            yield browser, f"http://127.0.0.1:{srv.server_port}", app; browser.close()
    finally:
        srv.shutdown(); th.join(5); remove_fixture("_rk_pw")
        for k, v in zip(("STATSPP_DATA_DIR", "STATSPP_LEAGUE"), prev):
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def _track_err(errors: list[str]):
    return lambda e: None if ("Cannot set properties of null (setting 'innerHTML')" in str(e) and "renderMyPicks" in (getattr(e, "stack", "") or str(e))) else errors.append(str(e))


@pytest.mark.real_web
def test_browser_rankings_lazy_retry_subtabs_sort_empty_and_narrow(_live_pw) -> None:
    browser, base, app = _live_pw
    with app.test_request_context("/api/league/rankings"):
        from flask import render_template
        rich_html = render_template("_league_rankings.html", pos_rankings=_RICH, my_abbr="TST")
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page, calls, errors = ctx.new_page(), [], []
    page.on("pageerror", _track_err(errors))
    page.route("**/api/league/rankings", lambda r: (calls.append(1), r.fulfill(status=500, body="err") if len(calls) == 1 else r.fulfill(status=200, content_type="application/json", body=json.dumps({"html": rich_html, "group_count": 2}) if len(calls) == 2 else '{"html":"","group_count":0}')))
    page.goto(f"{base}/league", wait_until="load")
    assert len(calls) == 0
    page.click("#t-rankings"); page.wait_for_selector('#rankings-content .lt-error[role="alert"] .lt-retry')
    page.click("#rankings-content .lt-retry"); page.wait_for_selector("#rankings-content .lt-pos-subtab")
    assert page.evaluate("document.activeElement.id") == "tab-rankings" and len(calls) == 2
    page.click("#t-overview"); page.click("#t-rankings"); assert len(calls) == 2
    assert page.evaluate("getComputedStyle(document.querySelector('#pos-CF td.lt-num[data-sort-value]')).textAlign") == "right"
    assert page.evaluate("getComputedStyle(document.querySelector('#pos-CF .ovr-color')).color") != "rgb(224, 224, 224)"
    page.click("#rankings-content .lt-pos-legend summary"); assert page.get_attribute("#rankings-content .lt-pos-legend", "open") is not None
    page.click('#pos-CF table:first-of-type th:has-text("Comp")')
    assert page.inner_text("#pos-CF table:first-of-type tbody tr:first-child td:nth-child(2)").strip() == "Rival Bat"
    page.click('#pos-CF .lt-pos-col:nth-child(2) th:has-text("Bust")')
    assert page.inner_text("#pos-CF .lt-pos-col:nth-child(2) tbody tr:first-child td:nth-child(2)").strip() == "Bob Prospect"
    page.click('.lt-pos-subtab[data-pos-key="SP"]')
    assert page.get_attribute('.lt-pos-subtab[data-pos-key="SP"]', "aria-pressed") == "true" and page.get_attribute('.lt-pos-subtab[data-pos-key="CF"]', "aria-pressed") == "false"
    assert "active" in (page.get_attribute("#pos-SP", "class") or "")
    page.click('#pos-SP .lt-pos-col:nth-child(2) th:has-text("FV")')
    page.evaluate("LeagueTabs.reload('rankings')"); page.wait_for_selector('#rankings-content .lt-empty a.lt-cta[href="/settings"]')
    ctx_n = browser.new_context(viewport={"width": 390, "height": 844}); pn = ctx_n.new_page()
    pn.on("pageerror", _track_err(errors))
    pn.goto(f"{base}/league#rankings", wait_until="load"); pn.wait_for_selector("#rankings-content .lt-pos-grid")
    assert pn.evaluate("['main','.lt-tablist-wrap','#tab-rankings','#rankings-content .lt-pos-grid','#rankings-content .lt-scroll'].every(s => document.querySelector(s).getBoundingClientRect().width <= 390)")
    assert pn.evaluate("getComputedStyle(document.querySelector('#rankings-content .lt-pos-grid')).gridTemplateColumns.split(' ').length") == 1
    pn.click('#rankings-content .lt-pos-subtab[data-pos-key="SP"]')
    assert pn.get_attribute('#rankings-content .lt-pos-subtab[data-pos-key="SP"]', "aria-pressed") == "true" and "active" in (pn.get_attribute("#pos-SP", "class") or "")
    assert not errors; ctx_n.close(); ctx.close()


@pytest.mark.real_web
def test_browser_axe_rankings_desktop_and_narrow(_live_pw) -> None:
    axe_path = os.environ.get("UI_CHECK_AXE_JS")
    if not axe_path or not Path(axe_path).is_file(): pytest.skip("axe-core unavailable (set UI_CHECK_AXE_JS)")
    axe_js, (browser, base, app) = Path(axe_path).read_text(encoding="utf-8"), _live_pw
    with app.test_request_context("/api/league/rankings"):
        from flask import render_template
        rich_html = render_template("_league_rankings.html", pos_rankings=_RICH, my_abbr="TST")
    for vp in ({"width": 1280, "height": 800}, {"width": 390, "height": 844}):
        ctx = browser.new_context(viewport=vp); pg, step, held, errs = ctx.new_page(), [0], [], []
        pg.on("pageerror", _track_err(errs))
        def _mk(s, h): return lambda r: (s.__setitem__(0, s[0] + 1), h.append(r) if s[0] == 1 else (r.fulfill(status=500, body="err") if s[0] == 2 else r.fulfill(status=200, content_type="application/json", body='{"html":"","group_count":0}')))
        pg.route("**/api/league/rankings", _mk(step, held))
        pg.goto(f"{base}/league#rankings", wait_until="load")
        def _axe(sel: str) -> None:
            pg.evaluate(axe_js)
            vs = pg.evaluate("axe.run(document.querySelector('#tab-rankings'), {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})")["violations"]
            assert not [v["id"] for v in vs if v.get("impact") in ("critical", "serious")], f"axe {vp} {sel}: {vs}"
        pg.wait_for_selector("#rankings-content .lt-skel"); _axe(".lt-skel")
        held[0].fulfill(status=200, content_type="application/json", body=json.dumps({"html": rich_html, "group_count": 2}))
        pg.wait_for_selector("#rankings-content .lt-pos-table"); pg.click("#rankings-content .lt-pos-legend summary"); _axe(".lt-pos-table")
        for sel in ("#rankings-content .lt-error", "#rankings-content .lt-empty"):
            pg.evaluate("LeagueTabs.reload('rankings')"); pg.wait_for_selector(sel); _axe(sel)
        assert not errs; ctx.close()
