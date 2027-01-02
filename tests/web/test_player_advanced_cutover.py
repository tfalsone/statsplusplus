"""Unit & Playwright tests for /player Advanced tab lazy cutover (#142 slice 4b-3)."""
from __future__ import annotations
import re, shutil, subprocess, sys, threading
from pathlib import Path
import pytest

_ROOT = Path(__file__).resolve().parents[2]; sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests"), str(_ROOT / "tests/web")]
from _fixture_league import MLB_HITTER_ID, MLB_SP_ID, PROSPECT_ID, YEAR, build_fixture, remove_fixture  # noqa: E402
from test_player_advanced_api import _seed_advanced_history  # noqa: E402
_JS, _NODE = _ROOT / "web/static/player_tabs.js", shutil.which("node")

def _seed_extras(ld: Path) -> None:
    from statsplusplus.data.db import get_connection
    c = get_connection(ld)
    c.execute("UPDATE pitching_stats SET w=1, l=1, sv=0 WHERE w IS NULL"); c.execute("INSERT OR REPLACE INTO league_meta (id, primary_league_id) VALUES (1, 100)")
    c.execute("INSERT OR REPLACE INTO batted_ball_league_season (year, pa, bip, hard_ev_cut, hard_share, sweet_lo, sweet_hi, gb_max, ld_max, fb_max, gate_passed, source_sig, built_at) VALUES (?, 5000, 3500, 95.0, 0.25, 8, 32, 10, 25, 50, 1, 't', '2033-06-01')", (YEAR,))
    c.execute("INSERT OR REPLACE INTO batted_ball_season (year, player_id, side, pa, bip, sum_ev, max_ev, hard_n, sweet_n, barrel_n, gb_n, ld_n, fb_n, pu_n, sum_xwoba, sum_woba) VALUES (?, ?, 'batter', 400, 120, 10800.0, 112.0, 48, 42, 12, 48, 28, 36, 8, 42.0, 40.8)", (YEAR, MLB_HITTER_ID))
    c.execute("INSERT INTO players (player_id, name, age, team_id, parent_team_id, organization_id, level, pos, role, free_agent, player_league_id) VALUES (901, 'Field Only', 26, 1, 1, 1, 1, 8, 0, 0, 100), (902, 'Stale Rating', 25, 1, 1, 1, 1, 8, 0, 0, 100), (903, 'Foreign Only', 25, 1, 1, 1, 1, 8, 0, 0, 999)")
    c.execute("INSERT INTO ratings (player_id, snapshot_date, ovr, pot, ofr, ofe, ofa) VALUES (901, (SELECT MAX(snapshot_date) FROM ratings), 50, 50, 60, 55, 55), (902, '2020-01-01', 50, 50, 50, 50, 50), (903, (SELECT MAX(snapshot_date) FROM ratings), 50, 50, 50, 50, 50)")
    c.execute("INSERT INTO fielding_stats (player_id, year, team_id, position, g, gs, ip, tc, a, po, e, dp, zr, arm) VALUES (901, ?, 1, 8, 20, 20, 170.0, 50, 2, 48, 0, 0, 1.5, 0.5)", (YEAR,)); c.executemany("INSERT INTO batting_stats (player_id, year, team_id, split_id, pa, ab, h, d, t, hr, r, rbi, bb, k, sb, g, avg, obp, slg, war) VALUES (?, ?, 1, 1, 100, 90, 25, 5, 0, 3, 10, 12, 8, 20, 1, 25, 0.278, 0.340, 0.433, 0.5)", [(902, YEAR), (903, YEAR)]); c.commit(); c.close()

@pytest.mark.real_web
def test_get_player_include_pctile_history_query_budget_and_ssr_markup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if _NODE: assert subprocess.run([_NODE, "--check", str(_JS)], capture_output=True, text=True).returncode == 0
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_p4b3_u"); ld = build_fixture("_p4b3_u", with_ovr=True); _seed_advanced_history(ld); _seed_extras(ld)
    try:
        import player_queries; from statsplusplus.data import db as _db; from statsplusplus.web.app import create_app
        calls, qcnt, orig_conn = {"h": 0, "a": 0, "f": 0}, [0], _db.get_connection
        oh, oa, of = player_queries.get_percentile_history, player_queries.get_percentile_history_all_levels, player_queries.get_fielding_percentile_history
        monkeypatch.setattr(player_queries, "get_percentile_history", lambda *a, **kw: (calls.__setitem__("h", calls["h"] + 1), oh(*a, **kw))[1]); monkeypatch.setattr(player_queries, "get_percentile_history_all_levels", lambda *a, **kw: (calls.__setitem__("a", calls["a"] + 1), oa(*a, **kw))[1]); monkeypatch.setattr(player_queries, "get_fielding_percentile_history", lambda *a, **kw: (calls.__setitem__("f", calls["f"] + 1), of(*a, **kw))[1])
        monkeypatch.setattr(_db, "get_connection", lambda *a, **kw: (c := orig_conn(*a, **kw), c.set_trace_callback(lambda _s: qcnt.__setitem__(0, qcnt[0] + 1)))[0]); app = create_app(); app.config["TESTING"] = True
        with app.test_request_context():
            pf = player_queries.get_player(MLB_HITTER_ID, include_pctile_history=False)
            assert pf["has_pctile_history"] is True and pf["pctile_history"] is None and pf["pctile_history_all"] is None and pf["fld_pctile_history"] is None
            assert player_queries.get_player(MLB_SP_ID, include_pctile_history=False)["has_pctile_history"] is True and player_queries.get_player(PROSPECT_ID, include_pctile_history=False)["has_pctile_history"] is False
            assert player_queries.get_player(901, include_pctile_history=False)["has_pctile_history"] is True and player_queries.get_player(902, include_pctile_history=False)["has_pctile_history"] is False and player_queries.get_player(903, include_pctile_history=False)["has_pctile_history"] is False and calls == {"h": 0, "a": 0, "f": 0}
            qcnt[0] = 0; p_full = player_queries.get_player(MLB_HITTER_ID); q_eager = qcnt[0]; assert p_full["has_pctile_history"] is True and p_full["pctile_history_all"] and calls == {"h": 1, "a": 1, "f": 1}
        calls.update(h=0, a=0, f=0); qcnt[0] = 0
        with app.test_client() as client:
            html = client.get(f"/player/{MLB_HITTER_ID}").get_data(as_text=True); q_ssr = qcnt[0]
            assert calls == {"h": 0, "a": 0, "f": 0} and 0 < q_ssr < q_eager and q_ssr <= 103 and "Batting Percentiles by Season" not in html
            assert '<div class="tab-content lt-panel" id="tab-advanced" role="tabpanel" aria-labelledby="t-advanced" tabindex="-1"><div data-lt-body></div></div>' in html and 'id="lt-live-status"' in html and 'data-lt-manual="1"' in html and "player_tabs.js" in html
            tl = re.search(r'<div[^>]*role="tablist"[^>]*>(.*?)</div>', html, re.S); assert tl and 'data-tab="advanced"' in tl.group(1) and "Statcast" not in tl.group(1) and re.search(rf'<a\s+class="tab"\s+href="/player/{MLB_HITTER_ID}/statcast">Statcast</a>', html)
            sh = client.get(f"/player/{MLB_HITTER_ID}/statcast").get_data(as_text=True); stb = re.search(r'<div class="tab-bar[^>]*>(.*?)</div>', sh, re.S)
            assert stb and 'role="tab' not in stb.group(1) and 'Player sections' not in sh and 'aria-current="page"' in stb.group(1) and f'/player/{MLB_HITTER_ID}?tab=advanced' in sh and 'data-tab="advanced"' not in client.get(f"/player/{PROSPECT_ID}").get_data(as_text=True)
    finally: remove_fixture("_p4b3_u")

@pytest.mark.real_web
def test_player_advanced_lazy_tabs_keyboard_splits_retry_and_narrow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sync_api = pytest.importorskip("playwright.sync_api"); from werkzeug.serving import make_server; from statsplusplus.web.app import create_app
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_p4b3_pw"); ld = build_fixture("_p4b3_pw", with_ovr=True); _seed_advanced_history(ld); _seed_extras(ld)
    app = create_app(); app.config["TESTING"] = True; srv = make_server("127.0.0.1", 0, app, threaded=True); th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        with sync_api.sync_playwright() as pw:
            try: browser = pw.chromium.launch()
            except Exception as exc: pytest.skip(f"Chromium unavailable: {exc}")
            base, ctx = f"http://127.0.0.1:{srv.server_port}", browser.new_context(viewport={"width": 1280, "height": 800}); pg, reqs, errs = ctx.new_page(), [], []
            pg.on("request", lambda r: reqs.append(r.url) if "/api/player-percentile-history/" in r.url else None); pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(f"{base}/player/{MLB_HITTER_ID}", wait_until="load"); assert not reqs and pg.locator("#tab-advanced [data-lt-body]").inner_html().strip() == "" and pg.evaluate("() => { const a = document.querySelector('.tab-bar a.tab'); return a && !a.closest('[role=\"tablist\"]') && !a.hasAttribute('role'); }")
            pg.locator("#t-advanced").click(); pg.wait_for_selector("#tab-advanced .pctile-history-table"); adv_txt = pg.locator("#tab-advanced").text_content() or ""
            assert any("format=html" in u for u in reqs) and all(t in adv_txt for t in ("Batting Percentiles by Season", "AAA", "MLB", "Career", "Fielding Percentiles by Season", "CF")) and pg.locator("#tab-advanced .ph-war-mini").count() == 1 and "loaded" in (pg.text_content("#lt-live-status") or "").lower()
            pg.locator("#tab-advanced .ph-toggle").click(); vs_l = pg.locator("#tab-advanced .split-btn", has_text="vs L"); vs_l.focus(); vs_l.click(); pg.wait_for_selector("#tab-advanced[aria-busy='false'] .split-btn.active:has-text('vs L')")
            assert pg.locator("#tab-advanced .ph-toggle").text_content() == "Show Values" and "130" in (pg.locator("#tab-advanced").text_content() or "") and pg.locator("#tab-advanced .split-btn.active").get_attribute("aria-pressed") == "true" and pg.evaluate("document.activeElement && document.activeElement.textContent.trim()") == "vs L"
            pg.locator("#tab-advanced .split-btn", has_text="Overall").click(); pg.wait_for_selector("#tab-advanced[aria-busy='false'] .ph-war-mini"); assert pg.evaluate("() => { window.openPlayerTab('stats'); return document.querySelector('#t-stats').getAttribute('aria-selected'); }") == "true"
            pg.locator("#t-overview").click(); pg.locator("#t-overview").focus(); pg.keyboard.press("ArrowRight"); assert pg.evaluate("document.activeElement.id") == "t-stats" and pg.locator("#t-overview").get_attribute("aria-selected") == "true"; pg.keyboard.press("Enter"); assert pg.locator("#t-stats").get_attribute("aria-selected") == "true" and pg.locator("#tab-stats.active").count() == 1
            p2, hits = ctx.new_page(), [0]; p2.route("**/api/player-percentile-history/*", lambda r: (hits.__setitem__(0, hits[0] + 1), r.fulfill(status=500, body="err") if hits[0] in (1, 3) else r.continue_())); p2.goto(f"{base}/player/{MLB_HITTER_ID}", wait_until="load"); p2.locator("#t-advanced").click(); p2.wait_for_selector("#tab-advanced .lt-error[role='alert'] .lt-retry"); p2.locator("#tab-advanced .lt-retry").click(); p2.wait_for_selector("#tab-advanced .pctile-history-table"); assert p2.evaluate("document.activeElement && document.activeElement.id") == "tab-advanced"
            p2.locator("#tab-advanced .ph-toggle").click(); p2.locator("#tab-advanced .split-btn", has_text="vs L").click(); p2.wait_for_selector("#tab-advanced .lt-error .lt-retry"); p2.locator("#tab-advanced .lt-retry").click(); p2.wait_for_selector("#tab-advanced[aria-busy='false'] .split-btn.active:has-text('vs L')"); assert p2.evaluate("document.activeElement && document.activeElement.classList.contains('split-btn') && document.activeElement.classList.contains('active')")
            p3 = ctx.new_page(); p3.goto(f"{base}/player/{MLB_HITTER_ID}?tab=advanced", wait_until="load"); p3.wait_for_selector("#tab-advanced .pctile-history-table"); pn = browser.new_context(viewport={"width": 390, "height": 844}).new_page(); pn.goto(f"{base}/player/{MLB_HITTER_ID}", wait_until="load"); ov_sw = pn.evaluate("document.documentElement.scrollWidth"); pn.locator("#t-advanced").click(); pn.wait_for_selector("#tab-advanced .pctile-history-table")
            assert p2.locator("#tab-advanced .ph-toggle").text_content() == "Show Values" and p3.locator("#t-advanced").get_attribute("aria-selected") == "true" and pn.evaluate("document.documentElement.scrollWidth") <= ov_sw + 1 and not errs; browser.close()
    finally: srv.shutdown(); th.join(5); remove_fixture("_p4b3_pw")
