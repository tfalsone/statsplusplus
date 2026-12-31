"""Lazy /league Draft cutover, deferred localStorage, modals, #140 fix & axe tests (#142 slice 3e-2)."""
from __future__ import annotations
import json, os, re, sys, threading, time
from pathlib import Path
import pytest
_ROOT = Path(__file__).resolve().parents[2]; sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import build_fixture, remove_fixture  # noqa: E402
_CSS, _TPL, _JS, _BASE = _ROOT / "web/static/league_tabs.css", _ROOT / "web/templates/league.html", _ROOT / "web/static/league_draft.js", _ROOT / "tests/ui_axe_baseline.json"
_EMPTY = {"draft_pool": {"state": "no_data", "players": [], "picks": [], "year": 2033}, "draft_depth": {}, "num_teams": 6}
_POP = {"draft_pool": {"state": "uploaded", "year": 2033, "picks": [{"pid": 901, "tid": 1, "round": 1, "pick": 1, "name": "Ace Prospect", "pos": "SS"}], "players": [
    {"pid": 901, "rank": 1, "pos": "SS", "bucket": "SS", "name": "Ace Prospect", "age": 19, "type": "HS", "ovr": 35, "pot": 70, "fv": 60, "fv_str": "60", "surplus": 32_000_000, "raw_surplus": 48_000_000, "acc": "H", "bats": "R", "throws": "R", "we": "H", "lead": "N", "int": "H", "bust_pct": 18, "fv_if_works": 70, "upside": "Medium", "outcome": {"dist": True, "thresholds": {"Contributor": 0.82, "Regular": 0.62, "Star": 0.30}}, "adp": {"exp_round": 1, "label": "Value"}, "tools": {"con": [35, 65], "gap": [35, 60], "pow": [30, 60], "eye": [35, 55], "spd": 65}},
    {"pid": 902, "rank": 2, "pos": "SP", "bucket": "SP", "name": "Fireball Arm", "age": 21, "type": "College", "ovr": 40, "pot": 65, "fv": 55, "fv_str": "55", "surplus": 24_000_000, "raw_surplus": 38_000_000, "acc": "M", "bats": "R", "throws": "R", "we": "N", "lead": "N", "int": "N", "bust_pct": 35, "fv_if_works": 65, "upside": "High", "outcome": {"thresholds": {"Contributor": 0.65, "Regular": 0.45, "Star": 0.20}}, "adp": {"exp_round": 1, "label": ""}, "tools": {"stf": [40, 65], "mov": [40, 60], "ctrl": [35, 55], "vel": "96-98", "stm": 60, "pitches": {"FB": 65, "SL": 60, "CH": 50}, "num_pitches": 3}},
    {"pid": 903, "rank": 3, "pos": "CF", "bucket": "CF", "name": "Longshot Bat", "age": 18, "type": "HS", "ovr": 20, "pot": 60, "fv": 50, "fv_str": "50", "surplus": 14_000_000, "raw_surplus": 29_000_000, "acc": "L", "bats": "L", "throws": "L", "we": "L", "lead": "N", "int": "N", "bust_pct": 62, "fv_if_works": 65, "upside": "Very High", "outcome": {"dist": True, "thresholds": {"Contributor": 0.38, "Regular": 0.22, "Star": 0.12}}, "adp": {"exp_round": 2, "label": "Sleeper"}, "tools": {"con": [25, 55], "gap": [25, 55], "pow": [25, 65], "eye": [20, 45], "spd": 70}},
]}, "draft_depth": {"C": {"mlb": 2_000_000, "farm": 1_000_000, "total": 3_000_000, "ratio": 0.4}, "SS": {"mlb": 15_000_000, "farm": 8_000_000, "total": 23_000_000, "ratio": 1.4}, "SP": {"mlb": 8_000_000, "farm": 4_000_000, "total": 12_000_000, "ratio": 0.9}}, "num_teams": 6}
_DS_RESP = {"ok": True, "settings": {"version": 1, "active_preset": "balanced", "round_groups": [{"start": 1, "end": None, "settings": {k: 0.5 for k in ("balance", "need", "acc_penalty", "survival", "personality", "arsenal", "contact_floor", "balance_strength")}}]}, "presets": {"balanced": {"balance": 0.5, "need": 0.5}}}
_DETAIL = {"pid": 902, "name": "Fireball Arm", "pos": "SP", "bucket": "SP", "team": "—", "team_name": "", "level": "Amateur", "age": 21, "ovr": 40, "pot": 65, "fv": 55, "fv_str": "55", "eta": "—", "surplus": 24_000_000, "tools": [{"name": "Stf", "cur": 40, "fut": 65}], "defense": []}
def test_draft_cutover_static_and_baseline_clean() -> None:
    src, js, css, known = _TPL.read_text(encoding="utf-8"), _JS.read_text(encoding="utf-8"), _CSS.read_text(encoding="utf-8"), json.loads(_BASE.read_text(encoding="utf-8"))["known_issues"]
    assert "insertAdjacentHTML" not in src and "insertAdjacentHTML" not in js and "{{ draft_pool" not in src and "{{ pres." not in src and "{{" not in js and "{%" not in js and "draftAutoFetched" not in src and "draftAutoFetched" not in js
    assert '<script src="/static/league_draft.js"></script>' in src and src.index("/static/league_tabs.js") < src.index("/static/league_draft_helpers.js") < src.index("/static/league_prospects.js") < src.index("/static/league_draft.js")
    assert "LeagueTabs.register('draft'" not in src and all(t in src for t in ('data-lazy-tab="draft"', 'id="draft-panel-status" data-lt-body', 'id="draft-panel-body"'))
    assert all(t in js for t in ("LeagueTabs.register('draft'", "LeagueDraftHelpers.renderDraftRowsBatched", "LeagueDraftHelpers.bindDraftTbodyDelegation", "LeagueDraftHelpers.renderDraftToolbarAndNeeds"))
    tab_end = src.index('id="draft-settings-modal"'); assert 'id="tab-draft"' in src[:tab_end] and src.index('id="tab-draft"') < src.rindex("</div>", 0, tab_end)
    for mid, tid in (("draft-settings-modal", "draft-settings-title"), ("draft-sim-modal", "draft-sim-title"), ("upload-pool-modal", "upload-pool-title")): assert re.search(rf'<div id="{mid}"[^>]*role="dialog"[^>]*aria-modal="true"[^>]*aria-labelledby="{tid}"[^>]*>.*?<h3 id="{tid}">.*?<button type="button" class="ds-modal-close" aria-label="Close ', src, re.S)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"/\*.*?\*/", "", css, flags=re.S)) and "/league [desktop] pageerror:fdc6affa" not in known and "/league [narrow] pageerror:fdc6affa" not in known
@pytest.mark.real_web
def test_league_get_zero_lazy_calls_and_slow_http_ttfb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_dr_spy"); build_fixture("_dr_spy", with_ovr=True)
    try:
        import queries; from statsplusplus.client import statsplus as sp_client; from statsplusplus.config.league_context import set_statsplus_token; from statsplusplus.web.app import create_app
        set_statsplus_token("tok-spy", tmp_path / "_dr_spy"); counts = {k: 0 for k in ("get_draft", "get_draft_pool_http", "get_draft_pool", "get_draft_org_depth", "get_top_prospects", "get_all_prospects", "get_positional_rankings", "get_scatter_data")}
        monkeypatch.setattr(sp_client, "get_draft", lambda *a, **kw: (counts.__setitem__("get_draft", counts["get_draft"] + 1), time.sleep(0.25), [])[2])
        monkeypatch.setattr(sp_client, "get_draft_pool", lambda *a, **kw: (counts.__setitem__("get_draft_pool_http", counts["get_draft_pool_http"] + 1), time.sleep(0.25), [])[2])
        for attr in ("get_draft_pool", "get_draft_org_depth", "get_top_prospects", "get_all_prospects", "get_positional_rankings", "get_scatter_data"): orig = getattr(queries, attr); monkeypatch.setattr(queries, attr, lambda *a, _o=orig, _k=attr, **kw: (counts.__setitem__(_k, counts[_k] + 1), _o(*a, **kw))[1])
        app = create_app(); app.config["TESTING"] = True
        with app.test_client() as client:
            t0 = time.perf_counter(); resp = client.get("/league"); t_lg = time.perf_counter() - t0; assert resp.status_code == 200 and all(v == 0 for v in counts.values()), counts
            t1 = time.perf_counter(); r_dr = client.get("/api/league/draft"); t_dr = time.perf_counter() - t1; assert r_dr.status_code == 200 and counts["get_draft"] == 1 and counts["get_draft_pool_http"] == 1 and t_lg <= 0.30 * (t_lg + t_dr)
    finally: remove_fixture("_dr_spy")
@pytest.fixture(scope="module")
def _live_pw(tmp_path_factory: pytest.TempPathFactory):
    sync_api = pytest.importorskip("playwright.sync_api"); from werkzeug.serving import make_server; from statsplusplus.web.app import create_app
    prev = (os.environ.get("STATSPP_DATA_DIR"), os.environ.get("STATSPP_LEAGUE")); os.environ["STATSPP_DATA_DIR"], os.environ["STATSPP_LEAGUE"] = str(tmp_path_factory.mktemp("dr_pw")), "_dr_pw"
    build_fixture("_dr_pw", with_ovr=True); app = create_app(); app.config["TESTING"] = True; srv = make_server("127.0.0.1", 0, app, threaded=True); th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        with sync_api.sync_playwright() as pw:
            try: browser = pw.chromium.launch()
            except Exception as exc: pytest.skip(f"Chromium unavailable: {exc}")
            yield browser, f"http://127.0.0.1:{srv.server_port}"; browser.close()
    finally: srv.shutdown(); th.join(5); remove_fixture("_dr_pw"); [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in zip(("STATSPP_DATA_DIR", "STATSPP_LEAGUE"), prev)]
def _wire_errs(p, errs: list[str]) -> None: p.on("pageerror", lambda e: errs.append(str(e))); p.on("console", lambda m: errs.append(m.text) if m.type == "error" and "status of 500" not in m.text else None)
@pytest.mark.real_web
def test_browser_draft_lazy_empty_populated_modals_and_narrow(_live_pw) -> None:
    browser, base = _live_pw; ctx = browser.new_context(viewport={"width": 1280, "height": 800}); page, calls, errors = ctx.new_page(), [], []; _wire_errs(page, errors)
    page.add_init_script("window.__lsWrites = []; const _s = Storage.prototype.setItem; Storage.prototype.setItem = function(k, v) { window.__lsWrites.push([k, v]); return _s.call(this, k, v); };")
    seq = [_EMPTY, None, _POP]; page.route("**/api/league/draft", lambda r: (calls.append(1), r.fulfill(status=500, body="err") if seq[min(len(calls) - 1, 2)] is None else r.fulfill(status=200, content_type="application/json", body=json.dumps(seq[min(len(calls) - 1, 2)]))))
    page.route("**/api/draft-settings", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(_DS_RESP))); page.route("**/api/prospect/*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(_DETAIL))); page.goto(f"{base}/league", wait_until="load")
    assert len(calls) == 0 and page.evaluate("window.__lsWrites") == [] and "lt-hidden" in (page.get_attribute("#draft-panel-body", "class") or "") and not page.evaluate("document.getElementById('tab-draft').contains(document.getElementById('draft-settings-modal'))")
    page.focus("#t-overview"); page.keyboard.press("End"); page.keyboard.press("ArrowLeft"); page.keyboard.press("ArrowRight"); assert page.evaluate("document.activeElement.id") == "t-draft" and len(calls) == 0
    page.keyboard.press("Enter"); page.wait_for_selector("#draft-panel-status .lt-empty button.lt-cta")
    assert len(calls) == 1 and "lt-hidden" in (page.get_attribute("#draft-panel-body", "class") or "") and page.locator("#draft-panel-body .draft-board-controls").count() == 1 and page.evaluate("window.__lsWrites") == [] and (page.text_content("#draft-panel-status .lt-empty button.lt-cta") or "").strip() == "Upload Draft Pool"
    page.focus("#draft-panel-status .lt-empty button.lt-cta"); page.keyboard.press("Enter"); assert "hidden" not in (page.get_attribute("#upload-pool-modal", "class") or "")
    page.keyboard.press("Shift+Tab"); assert page.evaluate("document.getElementById('upload-pool-modal').contains(document.activeElement)"); page.keyboard.press("Tab"); assert page.evaluate("document.activeElement.classList.contains('ds-modal-close') && document.getElementById('upload-pool-modal').contains(document.activeElement)")
    page.keyboard.press("Escape"); assert "hidden" in (page.get_attribute("#upload-pool-modal", "class") or "") and page.evaluate("document.activeElement.closest('#draft-panel-status .lt-empty') !== null")
    page.evaluate("LeagueTabs.reload('draft')"); page.wait_for_selector('#draft-panel-status .lt-error[role="alert"] .lt-retry'); assert "lt-hidden" in (page.get_attribute("#draft-panel-body", "class") or "")
    page.click("#draft-panel-status .lt-retry"); page.wait_for_selector("#draft-tbody tr.draft-row")
    assert page.evaluate("document.activeElement.id") == "tab-draft" and len(calls) == 3 and "lt-hidden" not in (page.get_attribute("#draft-panel-body", "class") or "") and page.locator("#draft-tbody tr.draft-row").count() == 3 and "Ace Prospect" in (page.text_content("#my-picks-list") or "") and page.evaluate("DRAFT_PICKS_KEY") == "draft_picks__dr_pw_2033" and any(k == "draft_picks__dr_pw_2033" for k, _ in page.evaluate("window.__lsWrites"))
    page.locator('#draft-tbody input.dd-cmp-cb[data-pid="901"]').check(); assert page.is_visible("#dd-clear-btn")
    page.focus('#draft-tbody tr.draft-row[data-pid="902"]'); page.keyboard.press("Enter"); page.wait_for_selector('#draft-tbody tr.draft-row.selected[data-pid="902"]'); page.wait_for_selector("#draft-detail-content", state="visible")
    page.fill("#draft-search", "Fireball"); assert page.locator("#draft-tbody tr.draft-row").count() == 1; page.fill("#draft-search", ""); assert page.locator("#draft-tbody tr.draft-row").count() == 3
    for btn_sel, mid in (('.draft-controls-right button[onclick*="openDraftListSettings"]', "draft-settings-modal"), ('.draft-controls-right button[onclick*="openDraftSimModal"]', "draft-sim-modal")):
        page.focus(btn_sel); page.keyboard.press("Enter"); assert "hidden" not in (page.get_attribute(f"#{mid}", "class") or ""); page.keyboard.press("Shift+Tab"); assert page.evaluate(f"document.getElementById({mid!r}).contains(document.activeElement)")
        page.keyboard.press("Escape"); assert "hidden" in (page.get_attribute(f"#{mid}", "class") or "") and page.evaluate(f"document.activeElement === document.querySelector({btn_sel!r})")
    page.click("#t-overview"); page.click("#t-draft"); assert len(calls) == 3 and not errors
    ctx_n = browser.new_context(viewport={"width": 390, "height": 844}); pn = ctx_n.new_page(); _wire_errs(pn, errors); pn.route("**/api/league/draft", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(_POP)))
    pn.goto(f"{base}/league#draft", wait_until="load"); pn.wait_for_selector("#draft-tbody tr.draft-row"); assert pn.evaluate("['main','.lt-tablist-wrap','#tab-draft','#draft-panel-body','.draft-board-controls'].every(s => document.querySelector(s).getBoundingClientRect().width <= 390)") and not errors; ctx_n.close(); ctx.close()
@pytest.mark.real_web
def test_browser_axe_draft_desktop_and_narrow(_live_pw) -> None:
    axe_path = os.environ.get("UI_CHECK_AXE_JS")
    if not axe_path or not Path(axe_path).is_file(): pytest.skip("axe-core unavailable (set UI_CHECK_AXE_JS)")
    axe_js, (browser, base) = Path(axe_path).read_text(encoding="utf-8"), _live_pw
    for vp in ({"width": 1280, "height": 800}, {"width": 390, "height": 844}):
        ctx = browser.new_context(viewport=vp); pg, step, held, errs = ctx.new_page(), [0], [], []; _wire_errs(pg, errs); pg.route("**/api/draft-settings", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(_DS_RESP)))
        pg.route("**/api/league/draft", lambda r: (step.__setitem__(0, step[0] + 1), held.append(r) if step[0] == 1 else (r.fulfill(status=500, body="err") if step[0] == 2 else r.fulfill(status=200, content_type="application/json", body=json.dumps(_EMPTY)))))
        pg.goto(f"{base}/league#draft", wait_until="load")
        def _axe(sel: str, root: str = "#tab-draft") -> None: pg.evaluate(axe_js); vs = pg.evaluate(f"axe.run(document.querySelector({root!r}), {{runOnly: {{type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}}}})")["violations"]; assert not [v["id"] for v in vs if v.get("impact") in ("critical", "serious")], f"axe {vp} {sel}: {vs}"
        pg.wait_for_selector("#draft-panel-status .lt-skel"); _axe(".lt-skel"); held[0].fulfill(status=200, content_type="application/json", body=json.dumps(_POP)); pg.wait_for_selector("#draft-tbody tr.draft-row"); _axe("#draft-tbody")
        for mid, fn in (("#draft-sim-modal", "openDraftSimModal()"), ("#upload-pool-modal", "openUploadPoolModal()")): pg.evaluate(fn); _axe(mid, mid); pg.keyboard.press("Escape")
        for sel in ("#draft-panel-status .lt-error", "#draft-panel-status .lt-empty"): pg.evaluate("LeagueTabs.reload('draft')"); pg.wait_for_selector(sel); _axe(sel)
        assert not errs; ctx.close()
