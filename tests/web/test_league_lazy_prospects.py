"""Lazy Prospects tab API, caching, markup, Playwright & axe tests (#142 slice 3c)."""
from __future__ import annotations

import json, os, re, sys, threading
from pathlib import Path
import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import build_fixture, remove_fixture  # noqa: E402

_CSS, _TPL, _JS = _ROOT / "web/static/league_tabs.css", _ROOT / "web/templates/league.html", _ROOT / "web/static/league_prospects.js"
_CHIP = {"run": "45-55", "most_likely": "50", "fv": 55, "upside": 65, "fv_x": 0.5, "upside_x": 0.7, "segments": [{"kind": "bust", "pct": 18, "zero": False}, {"kind": "run", "pct": 52, "zero": False}]}
_ROWS = [
    {"rank": 1, "pid": 103, "name": '<img src=x onerror="1">Bob Prospect', "age": 21, "team": "TST", "tid": 1, "team_name": "Test Team", "fv": 55, "fv_str": "55", "bucket": "CF", "level": "AA", "pos_order": 8, "surplus": 32_500_000, "eta": 2033, "height": "6'1\"", "bats": "S", "throws": "R", "composite_score": 48, "ceiling_score": 62, "bust_pct": 18.0, "fv_if_works": 65.0, "fv_continuous": 55.2, "upside": "High", "dev": {"icon": "⚡", "css_class": "rising", "label": "Rising", "confidence": "High", "z": 1.4, "dim": False}, "chip": _CHIP},
    {"rank": 2, "pid": 203, "name": "Rival Kid", "age": 19, "team": "RIV", "tid": 2, "team_name": "<b>Rival</b> Club", "fv": 45, "fv_str": "45+", "bucket": "SS", "level": "A", "pos_order": 6, "surplus": 8_000_000, "eta": 2036, "height": "6'10\"", "bats": "L", "throws": "R", "composite_score": 38, "ceiling_score": 55, "bust_pct": 42.0, "fv_if_works": 55.0, "fv_continuous": 47.0, "upside": "Low", "dev": {"icon": "⚠", "css_class": "stalled", "label": "Stalled", "confidence": "Low", "z": -1.1, "dim": True}, "chip": _CHIP},
    {"rank": 3, "pid": 204, "name": "Unrefreshed Arm", "age": 22, "team": "TST", "tid": 1, "team_name": "Test Team", "fv": 40, "fv_str": "40", "bucket": "SP", "level": "AAA", "pos_order": 11, "surplus": 2_000_000, "eta": 2034, "height": "5'11\"", "bats": "R", "throws": "L", "composite_score": 0, "ceiling_score": 50, "bust_pct": None, "fv_if_works": None, "fv_continuous": 40.0, "upside": None, "dev": None, "chip": None},
]
_RICH = {"year": 2033, "top100": _ROWS, "all_prospects": _ROWS}

@pytest.mark.real_web
def test_league_get_skips_prospects_and_shell_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_pr_spy"); build_fixture("_pr_spy", with_ovr=True)
    try:
        import queries; from statsplusplus.web.app import create_app
        calls, o1, o2 = [0, 0], queries.get_top_prospects, queries.get_all_prospects
        monkeypatch.setattr(queries, "get_top_prospects", lambda *a, **kw: (calls.__setitem__(0, calls[0] + 1), o1(*a, **kw))[1])
        monkeypatch.setattr(queries, "get_all_prospects", lambda *a, **kw: (calls.__setitem__(1, calls[1] + 1), o2(*a, **kw))[1])
        app = create_app(); app.config["TESTING"] = True
        with app.test_client() as client: resp = client.get("/league")
        assert resp.status_code == 200 and calls == [0, 0]; html = resp.get_data(as_text=True)
    finally: remove_fixture("_pr_spy")
    panel = re.search(r'<div[^>]*id="tab-prospects"[^>]*data-lazy-tab="prospects"[^>]*>(.*?)\n</div>', html, re.S)
    assert panel is not None and all(tok in panel.group(1) for tok in ('id="prospects-status" data-lt-body', 'prospect-layout', 'lt-hidden', 'class="lt-scroll"', 'data-csv-text', 'class="lt-pos-legend"', 'id="select-team" aria-label=', 'id="select-position" aria-label=', 'id="top100-team-filter" aria-label=', 'aria-label="Find a player"', 'id="panel-close" aria-label='))
    src, css, js = _TPL.read_text(encoding="utf-8"), _CSS.read_text(encoding="utf-8"), _JS.read_text(encoding="utf-8")
    assert "prospects|tojson" not in src and "all_prospects|tojson" not in src and "const CURRENT_YEAR = {{ summary.year }}" not in src
    assert '<script src="/static/league_prospects.js"></script>' in src and "LeagueTabs.register('prospects'" not in src
    assert "LeagueTabs.register('prospects'" in js and "{{" not in js and "fmtSurplus(" not in js and "spFmtDraft(" in js
    assert all(f"root.{fn} = {fn}" in js for fn in ("renderPanel", "chipHTML", "upside5", "fvBadge", "lvlBadge"))
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"/\*.*?\*/", "", css, flags=re.S))

@pytest.mark.real_web
def test_api_league_prospects_cache_isolation_and_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_pr_ovr")
    build_fixture("_pr_ovr", with_ovr=True); build_fixture("_pr_noovr", with_ovr=False)
    try:
        import queries; from statsplusplus.web.app import create_app
        calls, o1, o2 = [0, 0], queries.get_top_prospects, queries.get_all_prospects
        def _s1(*a, **kw):
            calls[0] += 1; rows = o1(*a, **kw)
            if os.environ.get("_PTAG") and rows: rows[0]["name"] = os.environ["_PTAG"]
            return rows
        monkeypatch.setattr(queries, "get_top_prospects", _s1)
        monkeypatch.setattr(queries, "get_all_prospects", lambda *a, **kw: (calls.__setitem__(1, calls[1] + 1), o2(*a, **kw))[1])
        app = create_app(); app.config["TESTING"] = True; cache = app.extensions["league_cache"]
        with app.test_client() as client:
            monkeypatch.setenv("_PTAG", "PR-ALPHA")
            r1, r2 = client.get("/api/league/prospects"), client.get("/api/league/prospects")
            assert r1.status_code == 200 and r2.status_code == 200 and calls == [1, 1]
            d1 = r1.get_json(); assert d1 == r2.get_json() and set(d1) == {"top100", "all_prospects", "year"} and d1["top100"][0]["name"] == "PR-ALPHA"
            with app.test_request_context("/api/league/prospects"): assert d1["year"] == queries.get_summary()["year"]
            sig = cache.league_signature("_pr_ovr", tmp_path / "_pr_ovr")
            mut = cache.get_or_set_league("_pr_ovr", sig, "league_prospects", lambda: {}, copy_value=True); mut["top100"][0]["name"] = "MUTATED"
            assert client.get("/api/league/prospects").get_json()["top100"][0]["name"] == "PR-ALPHA" and calls == [1, 1]
            with client.session_transaction() as sess: sess["active_league"] = "_pr_noovr"
            monkeypatch.setenv("_PTAG", "PR-BETA")
            r_no = client.get("/api/league/prospects"); assert r_no.status_code == 200 and calls == [2, 2] and r_no.get_json()["top100"][0]["name"] == "PR-BETA"
            with client.session_transaction() as sess: sess["active_league"] = "_pr_ovr"
            assert client.get("/api/league/prospects").get_json()["top100"][0]["name"] == "PR-ALPHA" and calls == [2, 2]
            app.extensions.pop("league_cache", None)
            assert client.get("/api/league/prospects").status_code == 200 and calls == [3, 3]
    finally: remove_fixture("_pr_ovr"); remove_fixture("_pr_noovr")

@pytest.fixture(scope="module")
def _live_pw(tmp_path_factory: pytest.TempPathFactory):
    sync_api = pytest.importorskip("playwright.sync_api")
    from werkzeug.serving import make_server; from statsplusplus.web.app import create_app
    prev = (os.environ.get("STATSPP_DATA_DIR"), os.environ.get("STATSPP_LEAGUE"))
    os.environ["STATSPP_DATA_DIR"], os.environ["STATSPP_LEAGUE"] = str(tmp_path_factory.mktemp("pr_pw")), "_pr_pw"
    build_fixture("_pr_pw", with_ovr=True); app = create_app(); app.config["TESTING"] = True
    srv = make_server("127.0.0.1", 0, app, threaded=True); th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        with sync_api.sync_playwright() as pw:
            try: browser = pw.chromium.launch()
            except Exception as exc: pytest.skip(f"Chromium unavailable: {exc}")
            yield browser, f"http://127.0.0.1:{srv.server_port}"; browser.close()
    finally:
        srv.shutdown(); th.join(5); remove_fixture("_pr_pw")
        for k, v in zip(("STATSPP_DATA_DIR", "STATSPP_LEAGUE"), prev): os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

def _wire_errs(page, errors: list[str]) -> None:
    page.on("pageerror", lambda e: None if ("Cannot set properties of null (setting 'innerHTML')" in str(e) and "renderMyPicks" in (getattr(e, "stack", "") or str(e))) else errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "status of 500" not in m.text else None)

@pytest.mark.real_web
def test_browser_prospects_lazy_retry_sort_modes_dedup_empty_and_narrow(_live_pw) -> None:
    browser, base = _live_pw
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}); page, calls, errors = ctx.new_page(), [], []; _wire_errs(page, errors)
    page.route("**/api/league/prospects", lambda r: (calls.append(1), r.fulfill(status=500, body="err") if len(calls) == 1 else r.fulfill(status=200, content_type="application/json", body=json.dumps(_RICH if len(calls) in (2, 3) else {"top100": [], "all_prospects": [], "year": 2033}))))
    page.goto(f"{base}/league", wait_until="load"); assert len(calls) == 0 and "lt-hidden" in (page.get_attribute("#prospect-layout", "class") or "")
    page.click("#t-prospects"); page.wait_for_selector('#prospects-status .lt-error[role="alert"] .lt-retry'); assert "lt-hidden" in (page.get_attribute("#prospect-layout", "class") or "")
    page.click("#prospects-status .lt-retry"); page.wait_for_selector("#prospect-tbody tr"); assert page.evaluate("document.activeElement.id") == "tab-prospects" and len(calls) == 2
    assert "lt-hidden" not in (page.get_attribute("#prospect-layout", "class") or "") and page.locator("#prospect-tbody img, #prospect-tbody b").count() == 0
    tb_txt = page.inner_text("#prospect-tbody"); assert '<img src=x onerror="1">Bob Prospect' in tb_txt and "<b>Rival</b> Club" in tb_txt
    assert page.evaluate("getComputedStyle(document.querySelector('#prospect-tbody td.lt-num[data-sort-value]')).textAlign") == "right" and page.evaluate("document.querySelectorAll('#prospect-tbody tr:first-child td[data-sort-value]').length") == 11
    dev_aria = page.get_attribute("#prospect-tbody .dev-rising", "aria-label") or ""
    assert page.get_attribute("#prospect-tbody .dev-rising", "role") == "img" and "SD" not in dev_aria and "confidence" in dev_aria and "Outcome range" in (page.get_attribute("#prospect-tbody .chipc", "aria-label") or "") and page.inner_text("#prospect-tbody tr:nth-child(3) td:nth-child(16)").strip() == "0"
    csv_text = page.evaluate("(() => { let out=''; const OB=Blob, OU=URL.createObjectURL; window.Blob=function(p){out=p.join('');return {};}; URL.createObjectURL=()=>'javascript:void(0)'; try { exportTableCSV('prospect-table','p.csv'); } finally { window.Blob=OB; URL.createObjectURL=OU; } return out; })()")
    assert all(tok in csv_text for tok in ('"AA"', '"45+"', '"$32.5M"', '"—"')) and not any(bad in csv_text for bad in ('"9999"', '"-999"', '"101"', '"-1"'))
    page.click("#tab-prospects .lt-pos-legend summary"); assert page.get_attribute("#tab-prospects .lt-pos-legend", "open") is not None
    page.click('#prospect-thead th:has-text("Ht")'); page.click('#prospect-thead th:has-text("Ht")'); assert page.inner_text("#prospect-tbody tr:first-child td:nth-child(2)").strip() == "Rival Kid"
    page.click('#prospect-thead th:has-text("Risk")'); assert page.inner_text("#prospect-tbody tr:first-child td:nth-child(2)").strip() == "Rival Kid"
    page.fill("#prospect-search", "zzzz-nomatch"); assert page.locator("#prospect-tbody td[colspan]").count() == 1 and page.locator("#prospect-thead th.sort-asc, #prospect-thead th.sort-desc").count() == 0
    page.click('#prospect-thead th:has-text("FV")'); page.fill("#prospect-search", ""); page.select_option("#select-team", "TST"); assert page.locator("#prospect-tbody tr").count() == 2
    page.click('#prospect-thead th:has-text("Comp")'); assert page.inner_text("#prospect-tbody tr:first-child td:nth-child(2)").strip() == "Unrefreshed Arm"
    page.select_option("#select-position", "OF"); assert page.locator("#prospect-tbody tr").count() == 1
    page.click('[data-mode="top100"]'); page.click("#t-overview"); page.click("#t-prospects"); assert len(calls) == 2
    counts_before = page.evaluate("['select-team','top100-team-filter','select-position'].map(id => document.getElementById(id).options.length)")
    page.evaluate("LeagueTabs.reload('prospects')"); page.wait_for_selector("#prospect-tbody tr"); assert len(calls) == 3 and page.evaluate("['select-team','top100-team-filter','select-position'].map(id => document.getElementById(id).options.length)") == counts_before
    page.evaluate("LeagueTabs.reload('prospects')"); page.wait_for_selector('#prospects-status .lt-empty a.lt-cta[href="/settings"]')
    assert "lt-hidden" in (page.get_attribute("#prospect-layout", "class") or "") and "populate rankings" not in page.inner_text("#prospects-status")
    ctx_n = browser.new_context(viewport={"width": 390, "height": 844}); pn = ctx_n.new_page(); _wire_errs(pn, errors)
    pn.route("**/api/league/prospects", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(_RICH)))
    pn.goto(f"{base}/league#prospects", wait_until="load"); pn.wait_for_selector("#prospect-tbody tr")
    assert pn.evaluate("['main','.lt-tablist-wrap','#tab-prospects','#prospect-layout','#tab-prospects .lt-scroll'].every(s => document.querySelector(s).getBoundingClientRect().width <= 390)") and not errors
    ctx_n.close(); ctx.close()

@pytest.mark.real_web
def test_browser_axe_prospects_desktop_and_narrow(_live_pw) -> None:
    axe_path = os.environ.get("UI_CHECK_AXE_JS")
    if not axe_path or not Path(axe_path).is_file(): pytest.skip("axe-core unavailable (set UI_CHECK_AXE_JS)")
    axe_js, (browser, base) = Path(axe_path).read_text(encoding="utf-8"), _live_pw
    for vp in ({"width": 1280, "height": 800}, {"width": 390, "height": 844}):
        ctx = browser.new_context(viewport=vp); pg, step, held, errs = ctx.new_page(), [0], [], []
        _wire_errs(pg, errs)
        def _mk(s, h): return lambda r: (s.__setitem__(0, s[0] + 1), h.append(r) if s[0] == 1 else (r.fulfill(status=500, body="err") if s[0] == 2 else r.fulfill(status=200, content_type="application/json", body='{"top100":[],"all_prospects":[],"year":2033}')))
        pg.route("**/api/league/prospects", _mk(step, held)); pg.goto(f"{base}/league#prospects", wait_until="load")
        def _axe(sel: str) -> None:
            pg.evaluate(axe_js)
            vs = pg.evaluate("axe.run(document.querySelector('#tab-prospects'), {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})")["violations"]
            assert not [v["id"] for v in vs if v.get("impact") in ("critical", "serious")], f"axe {vp} {sel}: {vs}"
        pg.wait_for_selector("#prospects-status .lt-skel"); _axe(".lt-skel")
        held[0].fulfill(status=200, content_type="application/json", body=json.dumps(_RICH))
        pg.wait_for_selector("#prospect-tbody tr"); pg.click("#tab-prospects .lt-pos-legend summary"); _axe("#prospect-table")
        for sel in ("#prospects-status .lt-error", "#prospects-status .lt-empty"):
            pg.evaluate("LeagueTabs.reload('prospects')"); pg.wait_for_selector(sel); _axe(sel)
        assert not errs; ctx.close()
