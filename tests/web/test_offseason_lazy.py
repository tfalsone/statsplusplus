"""Tests for /offseason in-place lazy phase switching (#142 slice 4c-2)."""
from __future__ import annotations

import json, os, re, shutil, subprocess, sys, threading
from pathlib import Path
import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import build_fixture, remove_fixture  # noqa: E402

_JS, _TPL, _NODE = _ROOT / "web/static/offseason_tabs.js", _ROOT / "web/templates/offseason.html", shutil.which("node")


def test_offseason_lazy_assets_and_markup() -> None:
    """AC-6 & AC-8: External offseason_tabs.js, live region, stepper attrs, no old inline stepper."""
    js, tpl = _JS.read_text(encoding="utf-8"), _TPL.read_text(encoding="utf-8")
    for tok in ("LeagueTabs", "renderSkeleton", "renderError", "AbortController", "/api/set-offseason-phase", "/api/offseason/phase/", "OffseasonPanels"):
        assert tok in js
    if _NODE: assert subprocess.run([_NODE, "--check", str(_JS)], capture_output=True, text=True).returncode == 0
    for tok in ('/static/league_tabs.css', '/static/league_tabs.js" defer', '/static/offseason_tabs.js" defer',
                "live_region('offseason-live-status')", 'id="offseason-phase-hint"', 'data-phase-label="{{ ph.label }}"',
                'aria-pressed=', 'window.OffseasonPanels', 'dataset.offseasonBound'):
        assert tok in tpl, f"Missing {tok!r}"
    assert "fetch('/api/set-offseason-phase'" not in tpl
    assert not re.search(r'<button(?![^>]*\btype="button")[^>]*class="phase-(?:step|clear)', tpl)


def _seed_offseason_data(league_dir: Path) -> None:
    from statsplusplus.data.db import get_connection
    with get_connection(league_dir) as conn:
        for pid, name, pos, bkt, age in ((399, "Frank First", 3, "1B", 29), (398, "Sam Short", 6, "SS", 25)):
            conn.execute("INSERT OR REPLACE INTO players (player_id,name,age,team_id,parent_team_id,level,pos,role,free_agent) VALUES (?,?,?,0,0,'1',?,0,1)", (pid, name, age, pos))
            conn.execute("INSERT OR REPLACE INTO ratings (player_id,snapshot_date,ovr,pot,composite_score,ceiling_score,league_id,bats,throws) VALUES (?,'2033-07-01',55,55,55,55,1,'R','R')", (pid,))
            conn.execute("INSERT OR REPLACE INTO batting_stats (player_id,year,team_id,split_id,pa,ab,h,hr,rbi,bb,k,avg,obp,slg,war) VALUES (?,2033,0,1,500,450,135,20,75,45,90,0.300,0.365,0.520,3.0)", (pid,))
            conn.execute("INSERT OR REPLACE INTO player_evaluation (player_id,eval_date,name,bucket,age,composite,ceiling,fv,fv_str,fv_continuous,surplus,surplus_yr1,level,team_id,parent_team_id,stat_confidence,peak_war,stat_war,tool_war,years_control) VALUES (?,'2033-07-01',?,?,?,58,58,50,'50',50.0,0,0,'MLB',0,0,0.9,3.0,3.0,3.0,1)", (pid, name, bkt, age))
        for pid, name, lvl, lvl_name in ((397, "Ray Ready", "2", "AAA"), (396, "Dan Distant", "5", "A")):
            conn.execute("INSERT OR REPLACE INTO players (player_id,name,age,team_id,parent_team_id,level,pos,role,free_agent,years_protected_from_rule_5,pro_service_years,is_on_secondary) VALUES (?,?,23,2,2,?,6,0,0,4,4,0)", (pid, name, lvl))
            conn.execute("INSERT OR REPLACE INTO ratings (player_id,snapshot_date,ovr,pot,composite_score,ceiling_score,league_id,bats,throws) VALUES (?,'2033-07-01',45,55,48,55,1,'R','R')", (pid,))
            conn.execute("INSERT OR REPLACE INTO player_evaluation (player_id,eval_date,name,bucket,age,composite,ceiling,fv,fv_str,fv_continuous,surplus,surplus_yr1,level,team_id,parent_team_id,stat_confidence,peak_war,stat_war,tool_war,years_control) VALUES (?,'2033-07-01',?,'SS',23,48,55,50,'50',50.0,1.0,0.2,?,2,2,0.5,2.0,1.5,2.2,6)", (pid, name, lvl_name))
        conn.commit()
    conn.close()


def _wait_held(page, bucket: list) -> None:
    for _ in range(100):
        if bucket: return
        page.wait_for_timeout(10)
    raise AssertionError("expected intercepted request")


@pytest.fixture(scope="module")
def _live_pw(tmp_path_factory: pytest.TempPathFactory):
    sync_api = pytest.importorskip("playwright.sync_api")
    from werkzeug.serving import make_server
    from statsplusplus.config.league_context import get_league_dir
    from statsplusplus.web.app import create_app

    prev = (os.environ.get("STATSPP_DATA_DIR"), os.environ.get("STATSPP_LEAGUE"))
    os.environ["STATSPP_DATA_DIR"], os.environ["STATSPP_LEAGUE"] = str(tmp_path_factory.mktemp("os_lazy_pw")), "_os_lz"
    build_fixture("_os_lz", with_ovr=True)
    lg_dir = get_league_dir("_os_lz"); _seed_offseason_data(lg_dir)
    sp = lg_dir / "config" / "state.json"
    sp.write_text(json.dumps({**json.loads(sp.read_text(encoding="utf-8")), "offseason_mode": True, "offseason_phase": ""}, indent=2) + "\n", encoding="utf-8")
    app = create_app(init_db=False); app.config["TESTING"] = True
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        with sync_api.sync_playwright() as pw:
            try: browser = pw.chromium.launch()
            except Exception as exc: pytest.skip(f"Chromium unavailable: {exc}")
            yield browser, f"http://127.0.0.1:{srv.server_port}", sp; browser.close()
    finally:
        srv.shutdown(); th.join(5); remove_fixture("_os_lz")
        for k, v in zip(("STATSPP_DATA_DIR", "STATSPP_LEAGUE"), prev):
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


@pytest.mark.real_web
def test_offseason_lazy_switch_rebind_and_rapid_clicks(_live_pw) -> None:
    """AC-6: POST->GET order, no reload, focus kept, Trades untouched, FA/Rule5 rebind, GET abort & POST serialize."""
    browser, base, state_path = _live_pw
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page(); events: list[str] = []
    page.on("request", lambda r: events.append(f"{r.method} {r.url.split(base)[-1]}") if "/api/" in r.url else None)
    page.goto(f"{base}/offseason", wait_until="load")
    page.evaluate("window.__osMarker = 'alive'; document.querySelectorAll('#offseason-page > .panel h2').forEach(h => { if (h.textContent.trim() === 'Trades') h.parentElement.dataset.tradesPin = '1'; });")

    events.clear()
    fa_btn = page.locator('.phase-step[data-phase="free_agency"]'); fa_btn.focus(); fa_btn.click()
    page.wait_for_selector("#fa-table")
    page.wait_for_function("document.getElementById('offseason-phase-body').getAttribute('aria-busy') === 'false'")
    assert events[:2] == ["POST /api/set-offseason-phase", "GET /api/offseason/phase/free_agency"]
    assert page.evaluate("window.__osMarker") == "alive" and page.locator('[data-trades-pin="1"]').count() == 1
    assert page.evaluate("document.activeElement === document.querySelector('.phase-step[data-phase=\"free_agency\"]')")
    assert fa_btn.get_attribute("aria-pressed") == "true" and "current" in (fa_btn.get_attribute("class") or "")
    assert "done" in (page.locator('.phase-step[data-phase="arbitration"]').get_attribute("class") or "")
    assert "Free Agency" in (page.text_content("#offseason-phase-hint") or "") and "Free Agency" in (page.text_content("#offseason-live-status") or "")

    page.select_option("#fa-pos", "1B")
    assert page.evaluate("Array.from(document.querySelectorAll('#fa-table tbody tr.fa-row')).filter(r => r.style.display !== 'none').length") == 1
    page.select_option("#fa-pos", ""); page.evaluate("window.OffseasonPanels.bind(document.getElementById('offseason-phase-body'))")
    page.locator("#fa-table .fa-add-btn").first.click(); assert page.text_content("#fa-cart-count") == "(1)"
    assert page.locator("#fa-budget-editor").get_attribute("hidden") is not None
    page.locator("#fa-budget-edit").click(); assert page.locator("#fa-budget-editor").get_attribute("hidden") is None
    page.locator('#fa-table th[data-sort="num"]').first.click()
    assert page.locator("#fa-table th.sort-asc, #fa-table th.sort-desc").count() == 1

    events.clear()
    page.locator('.phase-step[data-phase="rule5"]').click(); page.wait_for_selector("#r5-pool")
    assert events[:2] == ["POST /api/set-offseason-phase", "GET /api/offseason/phase/rule5"] and page.evaluate("window.__osMarker") == "alive"
    assert page.text_content("#r5-pool-count") == "1"
    page.select_option("#r5-ready-filter", "all"); assert page.text_content("#r5-pool-count") == "2"

    # Rapid GET abort: hold arbitration GET in flight, click All, then try fulfilling stale GET
    held: list = []
    page.route("**/api/offseason/phase/arbitration", lambda rt: held.append(rt))
    page.locator('.phase-step[data-phase="arbitration"]').click(); _wait_held(page, held)
    page.locator(".phase-clear").click(); page.wait_for_selector("h2.sr-title")
    page.wait_for_function("document.getElementById('offseason-phase-body').getAttribute('aria-busy') === 'false'")
    try: held[0].fulfill(status=200, content_type="text/html", body='<div id="stale-arb"><h2>Arbitration</h2></div>')
    except Exception: pass
    page.wait_for_timeout(40); page.unroute("**/api/offseason/phase/arbitration")
    assert page.locator("#stale-arb").count() == 0 and page.locator("h2.sr-title").count() == 1
    assert page.locator(".phase-clear").get_attribute("aria-pressed") == "true" and page.locator("#fa-table").count() == 1

    # Serialized/coalesced POST: hold first POST, rapidly click options -> rule5; zero overlap, final phase persisted
    held_post, post_phases = [], []
    def _on_post(rt):
        post_phases.append((rt.request.post_data_json or {}).get("phase"))
        held_post.append(rt) if len(post_phases) == 1 else rt.continue_()
    page.route("**/api/set-offseason-phase", _on_post)
    page.locator('.phase-step[data-phase="season_review"]').click(); _wait_held(page, held_post)
    page.locator('.phase-step[data-phase="options"]').click(); page.locator('.phase-step[data-phase="rule5"]').click()
    page.wait_for_timeout(40); assert post_phases == ["season_review"], f"Concurrent POST: {post_phases}"
    held_post[0].continue_(); page.wait_for_selector("#r5-pool")
    page.wait_for_function("document.getElementById('offseason-phase-body').getAttribute('aria-busy') === 'false'")
    page.unroute("**/api/set-offseason-phase")
    assert post_phases == ["season_review", "rule5"] and json.loads(state_path.read_text(encoding="utf-8"))["offseason_phase"] == "rule5"
    ctx.close()


@pytest.mark.real_web
def test_offseason_lazy_error_retry_spring_and_reduced_motion(_live_pw) -> None:
    """AC-6 & AC-3: GET/POST error + Retry, Spring full nav & exit cleanup, narrow + reduced motion."""
    browser, base, _ = _live_pw
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page(); page.goto(f"{base}/offseason", wait_until="load")

    fail_get = {"on": True}
    page.route("**/api/offseason/phase/arbitration", lambda rt: rt.fulfill(status=500, body="boom") if fail_get["on"] else rt.continue_())
    page.locator('.phase-step[data-phase="arbitration"]').click(); page.wait_for_selector('#offseason-phase-body .lt-error[role="alert"]')
    assert page.locator("#offseason-phase-body").get_attribute("aria-busy") == "false" and "Failed" in (page.text_content("#offseason-live-status") or "")
    assert page.locator('.phase-step[data-phase="arbitration"]').get_attribute("aria-pressed") == "true"
    fail_get["on"] = False; page.locator("#offseason-phase-body .lt-retry").click()
    page.wait_for_selector("#offseason-phase-body h2:has-text('Arbitration')"); assert page.evaluate("document.activeElement !== document.body")
    page.unroute("**/api/offseason/phase/arbitration")

    fail_post = {"on": True}
    page.route("**/api/set-offseason-phase", lambda rt: rt.fulfill(status=500, content_type="application/json", body='{"ok":false,"error":"err"}') if fail_post["on"] else rt.continue_())
    page.locator('.phase-step[data-phase="options"]').click(); page.wait_for_selector('#offseason-phase-body .lt-error[role="alert"]')
    assert page.locator('.phase-step[data-phase="options"]').get_attribute("aria-pressed") == "true"
    fail_post["on"] = False; page.locator("#offseason-phase-body .lt-retry").click()
    page.wait_for_selector("#offseason-phase-body h2:has-text('Contract Options')"); page.unroute("**/api/set-offseason-phase")

    with page.expect_navigation(wait_until="load"): page.locator('.phase-step[data-phase="spring"]').click()
    assert page.locator("#spring, [data-offseason-spring]").count() >= 1
    page.evaluate("window.__fromSpring = 'yes'")
    page.locator('.phase-step[data-phase="free_agency"]').click(); page.wait_for_selector("#fa-table")
    assert page.evaluate("window.__fromSpring") == "yes" and page.locator("#spring:visible, [data-offseason-spring]:visible").count() == 0
    ctx.close()

    rm_ctx = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    rm_page = rm_ctx.new_page(); rm_page.goto(f"{base}/offseason", wait_until="load")
    held_rm: list = []
    rm_page.route("**/api/offseason/phase/rule5", lambda rt: held_rm.append(rt))
    rm_page.locator('.phase-step[data-phase="rule5"]').click(); rm_page.wait_for_selector("#offseason-phase-body .lt-skel-bar")
    assert rm_page.evaluate("getComputedStyle(document.querySelector('#offseason-phase-body .lt-skel-bar')).animationName") == "none"
    for rt in held_rm:
        try: rt.abort()
        except Exception: pass
    rm_page.unroute("**/api/offseason/phase/rule5"); rm_ctx.close()
