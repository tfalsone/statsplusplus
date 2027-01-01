"""Unit tests for _player_advanced.html partial & cached /api/player-percentile-history/<pid> (#142 slice 4b-2)."""
from __future__ import annotations

import json, re, sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import MLB_HITTER_ID, MLB_SP_ID, PROSPECT_ID, TEAM_ID, YEAR, build_fixture, remove_fixture  # noqa: E402

_PARTIAL = _ROOT / "web/templates/_player_advanced.html"


def _seed_advanced_history(league_dir: Path) -> None:
    """Add multi-year MLB (incl. negative WAR & fractional IP), AAA MiLB, L/R splits, and MLB fielding."""
    from statsplusplus.data.db import get_connection
    cfg_path = league_dir / "config" / "league_settings.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")); cfg["minor_leagues"] = [{"lid": 200, "name": "AAA Test", "level": 2}]
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    conn = get_connection(league_dir)
    conn.executemany(
        "INSERT OR REPLACE INTO batting_stats (player_id, year, team_id, split_id, pa, ab, h, d, t, hr, r, rbi, bb, k, sb, g, avg, obp, slg, war, league_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 10, 1, 8, 30, 32, 22, 55, 4, 75, ?, 0.330, 0.430, ?, ?)", [
            (MLB_HITTER_ID, YEAR - 1, TEAM_ID, 1, 380, 340, 82, 82 / 340, -0.6, None), (200, YEAR - 1, 2, 1, 390, 355, 96, 96 / 355, 1.8, None),
            (MLB_HITTER_ID, YEAR - 2, TEAM_ID, 1, 220, 195, 62, 62 / 195, 1.2, 200), (200, YEAR - 2, 2, 1, 240, 215, 58, 58 / 215, 0.9, 200),
            (MLB_HITTER_ID, YEAR, TEAM_ID, 2, 130, 115, 38, 38 / 115, 0.0, None), (200, YEAR, 2, 2, 140, 125, 31, 31 / 125, 0.0, None),
            (MLB_HITTER_ID, YEAR, TEAM_ID, 3, 270, 245, 66, 66 / 245, 0.0, None), (200, YEAR, 2, 3, 240, 225, 60, 60 / 225, 0.0, None),
        ])
    conn.executemany(
        "INSERT OR REPLACE INTO pitching_stats (player_id, year, team_id, split_id, ip, outs, g, gs, era, k, bb, ha, er, r, war) "
        "VALUES (?, ?, ?, 1, ?, ?, 10, 2, 3.60, 14, 4, 11, 5, 5, 0.3)",
        [(MLB_SP_ID, YEAR - 1, TEAM_ID, 12.333, 37), (201, YEAR - 1, 2, 160.0, 480)])
    conn.executemany(
        "INSERT OR REPLACE INTO fielding_stats (player_id, year, team_id, position, g, gs, ip, tc, a, po, e, dp, zr, arm) "
        "VALUES (?, ?, ?, 8, 95, 95, 840.0, 240, 6, 232, 2, 1, ?, ?)",
        [(MLB_HITTER_ID, YEAR, TEAM_ID, 6.4, 2.1), (200, YEAR, 2, -1.5, -0.8)])
    conn.commit(); conn.close()


@pytest.mark.real_web
def test_player_percentile_history_json_and_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_pah_json")
    _seed_advanced_history(build_fixture("_pah_json", with_ovr=True))
    try:
        from statsplusplus.web.app import create_app

        app = create_app(); app.config["TESTING"] = True
        cache = app.extensions["league_cache"]
        with app.test_client() as client:
            r_def, r_exp = client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}"), client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=json")
            assert r_def.status_code == 200 and r_exp.status_code == 200
            d_def = r_def.get_json()
            assert d_def == r_exp.get_json() and d_def["sample_label"] == "PA" and YEAR in d_def["years"] and d_def["stats"]
            r_miss = client.get("/api/player-percentile-history/999999")
            assert r_miss.status_code == 404 and r_miss.get_json() == {"error": "not found"}
            r_nd = client.get(f"/api/player-percentile-history/{PROSPECT_ID}")
            assert r_nd.status_code == 404 and r_nd.get_json() == {"error": "no data"}
            for bad in ("xml", "", "HTML"):
                r_bad = client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format={bad}")
                assert r_bad.status_code == 400 and r_bad.get_json() == {"error": "invalid format"}
            before_keys = set(cache._leagues.get("_pah_json", ()))
            for bad_sp in ("999", "abc", "", "0"):
                r_sp = client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?split={bad_sp}")
                assert r_sp.status_code == 400 and r_sp.get_json() == {"error": "invalid split"}
            assert set(cache._leagues.get("_pah_json", ())) == before_keys
    finally:
        remove_fixture("_pah_json")


@pytest.mark.real_web
def test_player_percentile_history_html_sections_splits_and_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_pah_html")
    ld = build_fixture("_pah_html", with_ovr=True); _seed_advanced_history(ld)
    try:
        from statsplusplus.data.db import get_connection
        from statsplusplus.web.app import create_app

        app = create_app(); app.config["TESTING"] = True
        with app.test_client() as client:
            r_h = client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html")
            assert r_h.status_code == 200 and r_h.content_type == "text/html; charset=utf-8"
            html = r_h.get_data(as_text=True)
            for tok in (
                "Batting Percentiles by Season", 'class="ph-toggle" onclick="togglePctileDisplay(this)">Show Percentiles</span>',
                f'<button class="split-btn active" onclick="loadPctileHistory({MLB_HITTER_ID}, 1, this)">Overall</button>',
                f'<button class="split-btn" onclick="loadPctileHistory({MLB_HITTER_ID}, 2, this)">vs L</button>',
                f'<button class="split-btn" onclick="loadPctileHistory({MLB_HITTER_ID}, 3, this)">vs R</button>',
                'class="ph-war-mini"', 'class="ph-war-pos"', 'class="ph-war-neg"', "AAA", "MLB",
                'class="ph-career-row"', "percentile (avg)", "Fielding Percentiles by Season", ">CF</h3>", "FPCT", "ZR", "Arm",
            ):
                assert tok in html, f"missing {tok!r}"

            r_l = client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html&split=2")
            html_l = r_l.get_data(as_text=True)
            assert r_l.status_code == 200 and r_l.content_type == "text/html; charset=utf-8"
            assert f'<button class="split-btn active" onclick="loadPctileHistory({MLB_HITTER_ID}, 2, this)">vs L</button>' in html_l
            assert f'<button class="split-btn" onclick="loadPctileHistory({MLB_HITTER_ID}, 1, this)">Overall</button>' in html_l
            assert '<td class="ph-sample">130</td>' in html_l and "AAA" not in html_l and "ph-war-mini" not in html_l

            r_r = client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html&split=3")
            html_r = r_r.get_data(as_text=True)
            assert r_r.status_code == 200 and '<td class="ph-sample">270</td>' in html_r
            assert f'<button class="split-btn active" onclick="loadPctileHistory({MLB_HITTER_ID}, 3, this)">vs R</button>' in html_r

            r_p = client.get(f"/api/player-percentile-history/{MLB_SP_ID}?format=html")
            html_p = r_p.get_data(as_text=True)
            assert r_p.status_code == 200 and "Pitching Percentiles by Season" in html_p and ">IP</th>" in html_p
            assert '<td class="ph-sample">12.1</td>' in html_p and '<td class="ph-sample">12.3</td>' not in html_p
            assert '<td class="ph-sample">180.0</td>' in html_p and "Fielding Percentiles by Season" not in html_p

            r_empty = client.get(f"/api/player-percentile-history/{PROSPECT_ID}?format=html")
            html_e = r_empty.get_data(as_text=True)
            assert r_empty.status_code == 200 and r_empty.content_type == "text/html; charset=utf-8"
            assert 'class="lt-empty"' in html_e and "No percentile history available for this player yet." in html_e and "pctile-history-table" not in html_e

            # Empty non-default split with truthy fielding history must keep split switcher + .lt-empty
            conn = get_connection(ld)
            conn.execute("DELETE FROM batting_stats WHERE player_id=? AND split_id=2", (MLB_HITTER_ID,))
            conn.commit(); conn.close()
            app.extensions["league_cache"].invalidate_league("_pah_html")
            r_es = client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html&split=2")
            html_es = r_es.get_data(as_text=True)
            assert r_es.status_code == 200 and 'class="ph-split-btns"' in html_es and 'class="lt-empty"' in html_es
            assert f'<button class="split-btn active" onclick="loadPctileHistory({MLB_HITTER_ID}, 2, this)">vs L</button>' in html_es
            assert f'<button class="split-btn" onclick="loadPctileHistory({MLB_HITTER_ID}, 1, this)">Overall</button>' in html_es
            assert "Fielding Percentiles by Season" in html_es
            assert client.get("/api/player-percentile-history/999999?format=html").status_code == 404
    finally:
        remove_fixture("_pah_html")


@pytest.mark.real_web
def test_player_percentile_history_cache_hit_keys_invalidation_and_deepcopy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", "_pah_c1")
    ld1, ld2 = build_fixture("_pah_c1", with_ovr=True), build_fixture("_pah_c2", with_ovr=True)
    _seed_advanced_history(ld1); _seed_advanced_history(ld2)
    try:
        import percentiles
        from statsplusplus.web.app import create_app

        counts, last_hist = {"hist": 0, "all": 0, "fld": 0}, [None]
        orig_h, orig_a, orig_f = percentiles.get_percentile_history, percentiles.get_percentile_history_all_levels, percentiles.get_fielding_percentile_history
        def _spy_h(*a, **kw):
            counts["hist"] += 1; last_hist[0] = orig_h(*a, **kw); return last_hist[0]
        monkeypatch.setattr(percentiles, "get_percentile_history", _spy_h)
        monkeypatch.setattr(percentiles, "get_percentile_history_all_levels", lambda *a, **kw: (counts.__setitem__("all", counts["all"] + 1), orig_a(*a, **kw))[1])
        monkeypatch.setattr(percentiles, "get_fielding_percentile_history", lambda *a, **kw: (counts.__setitem__("fld", counts["fld"] + 1), orig_f(*a, **kw))[1])

        app = create_app(); app.config["TESTING"] = True
        cache = app.extensions["league_cache"]
        with app.test_client() as client:
            j1 = client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}").get_json()
            assert j1 == client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=json").get_json() and counts == {"hist": 1, "all": 0, "fld": 0}
            orig_label = last_hist[0]["stats"][0]["label"]; last_hist[0]["stats"][0]["label"] = "MUTATED"
            sig1 = cache.league_signature("_pah_c1", ld1)
            cache.get_or_set_league("_pah_c1", sig1, ("player_pctile_history", MLB_HITTER_ID, 1, "json"), lambda: {}, copy_value=True)["stats"][0]["label"] = "MUTATED2"
            assert client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}").get_json()["stats"][0]["label"] == orig_label and counts["hist"] == 1

            h1 = client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html").get_data(as_text=True)
            assert h1 == client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html").get_data(as_text=True) and counts == {"hist": 2, "all": 1, "fld": 1}
            assert client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html&split=2").status_code == 200
            assert client.get(f"/api/player-percentile-history/{MLB_SP_ID}?format=html").status_code == 200 and counts["hist"] == 4 and counts["all"] == 2
            with client.session_transaction() as sess: sess["active_league"] = "_pah_c2"
            assert client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html").status_code == 200 and counts["hist"] == 5 and counts["all"] == 3
            with client.session_transaction() as sess: sess["active_league"] = "_pah_c1"
            cache.invalidate_league("_pah_c1")
            assert client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html").status_code == 200 and counts["hist"] == 6 and counts["all"] == 4
            app.extensions.pop("league_cache", None)
            assert client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}").status_code == 200
            assert client.get(f"/api/player-percentile-history/{MLB_HITTER_ID}?format=html").status_code == 200 and counts["hist"] == 8
    finally:
        remove_fixture("_pah_c1"); remove_fixture("_pah_c2")


def test_player_advanced_partial_has_no_script_or_style_blocks() -> None:
    src = _PARTIAL.read_text(encoding="utf-8")
    assert not re.search(r"<script\b", src, re.I) and not re.search(r"<style\b", src, re.I)
