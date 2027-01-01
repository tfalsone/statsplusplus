"""Tests for offseason phase-only SSR gating & GET /api/offseason/phase/<phase> (#142 slice 4c-1)."""
from __future__ import annotations

import json, sqlite3, sys
from pathlib import Path
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(_ROOT / "web"), str(_ROOT / "tests")]
from _fixture_league import build_fixture, remove_fixture  # noqa: E402

_EXPECTED: dict[str, set[str]] = {
    "": {"season_review", "arbitration", "options", "market", "finance", "extensions", "rule5"},
    "season_review": {"season_review"},
    "arbitration": {"arbitration"},
    "options": {"options", "extensions"},
    "free_agency": {"market", "finance", "extensions"},
    "rule5": {"rule5"},
    "spring": {"load_spring_plan", "spring"},
}
_MARKERS: dict[str, str] = {
    "season_review": '<h2 class="sr-title">',
    "arbitration": "<h2>Arbitration",
    "options": "<h2>Contract Options",
    "free_agency": "<h2>Free Agency",
    "extensions": "<h2>Extension Candidates",
    "rule5": "<h2>Rule 5",
}


def _spy_loaders(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    import api_routes, offseason_queries as osq

    specs = [
        (osq, "get_season_review", "season_review"), (osq, "get_arbitration", "arbitration"),
        (osq, "get_option_decisions", "options"), (osq, "get_market_board", "market"),
        (api_routes, "finance_payload", "finance"), (osq, "get_extension_candidates", "extensions"),
        (osq, "get_rule5", "rule5"), (osq, "load_spring_plan", "load_spring_plan"),
        (osq, "get_spring_projection", "spring"),
    ]
    counts = {k: 0 for _, _, k in specs}
    for mod, attr, key in specs:
        orig = getattr(mod, attr)
        monkeypatch.setattr(mod, attr, lambda *a, _f=orig, _k=key, **kw: (counts.__setitem__(_k, counts[_k] + 1), _f(*a, **kw))[1])
    return counts


def _set_phase(league_dir: Path, phase: str) -> None:
    sp = league_dir / "config" / "state.json"
    st = json.loads(sp.read_text(encoding="utf-8"))
    st.update(offseason_mode=True, offseason_phase=phase)
    sp.write_text(json.dumps(st, indent=2) + "\n", encoding="utf-8")


def _seed_fa(league_dir: Path) -> None:
    from statsplusplus.data.db import get_connection

    with get_connection(league_dir) as conn:
        conn.execute("INSERT OR REPLACE INTO players (player_id,name,age,team_id,parent_team_id,level,pos,role,free_agent) VALUES (399,'Frank FA',29,0,0,'1',3,0,1)")
        conn.execute("INSERT OR REPLACE INTO ratings (player_id,snapshot_date,ovr,pot,composite_score,ceiling_score,league_id,bats,throws) VALUES (399,'2033-07-01',55,55,55,55,1,'R','R')")
        conn.execute("INSERT OR REPLACE INTO batting_stats (player_id,year,team_id,split_id,pa,ab,h,hr,rbi,bb,k,avg,obp,slg,war) VALUES (399,2033,0,1,500,450,135,20,75,45,90,0.300,0.365,0.520,3.0)")
        conn.execute("INSERT OR REPLACE INTO player_evaluation (player_id,eval_date,name,bucket,age,composite,ceiling,fv,fv_str,fv_continuous,surplus,surplus_yr1,level,team_id,parent_team_id,stat_confidence,peak_war,stat_war,tool_war,years_control) VALUES (399,'2033-07-01','Frank FA','1B',29,58,58,50,'50',50.0,0,0,'MLB',0,0,0.9,3.0,3.0,3.0,1)")
        conn.commit()
    conn.close()


def _div_inner(html: str, div_id: str) -> str:
    tag = f'<div id="{div_id}">'
    start = html.index(tag) + len(tag)
    depth, pos = 1, start
    while depth and pos < len(html):
        o, c = html.find("<div", pos), html.find("</div>", pos)
        if o != -1 and o < c: depth, pos = depth + 1, o + 4
        else: depth, pos = depth - 1, c + 6
    return html[start:pos - 6]


def _assert_panels(html: str, phase: str) -> None:
    for key, marker in _MARKERS.items():
        want = (phase == "") or (key == phase) or (key == "extensions" and phase in ("options", "free_agency"))
        assert (marker in html) is want, f"phase={phase!r}, panel={key}"


@pytest.mark.real_web
@pytest.mark.parametrize("phase", ["", "season_review", "arbitration", "options", "free_agency", "rule5", "spring"])
def test_offseason_ssr_gates_loaders_by_phase(phase: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    slug = "_os_ssr_gate"
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", slug)
    build_fixture(slug, with_ovr=True)
    try:
        from statsplusplus.config.league_context import get_league_dir
        from statsplusplus.web.app import create_app

        _set_phase(get_league_dir(slug), phase)
        counts = _spy_loaders(monkeypatch)
        app = create_app(init_db=False); app.config["TESTING"] = True
        with app.test_client() as client: resp = client.get("/offseason")

        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        expected = _EXPECTED[phase]
        assert {k for k, n in counts.items() if n > 0} == expected and all(counts[k] == 1 for k in expected), counts
        phase_body = _div_inner(html, "offseason-phase-body")
        assert "<h2>Trades</h2>" in html and "<h2>Trades</h2>" not in phase_body and 'id="spring"' not in phase_body
        if phase == "spring":
            assert ('id="spring"' in html or "Spring Training</h2>" in html) and all(m not in html for m in _MARKERS.values())
        else:
            assert 'id="spring"' not in html
            _assert_panels(phase_body, phase)
    finally:
        remove_fixture(slug)


@pytest.mark.real_web
def test_offseason_cold_query_budget_phase_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """AC-5: cold GET /offseason (phase == '') stays <= 140 SQL queries (spring gated out)."""
    slug = "_os_qcount"
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", slug)
    build_fixture(slug, with_ovr=True)
    trace, orig_connect = {"active": False, "count": 0}, sqlite3.connect

    class _TracedConn(sqlite3.Connection):
        def __init__(self, *a: Any, **kw: Any) -> None:
            super().__init__(*a, **kw); self.set_trace_callback(self._on_sql)
        @staticmethod
        def _on_sql(_sql: str) -> None:
            if trace["active"]: trace["count"] += 1

    def _traced(*a: Any, **kw: Any) -> sqlite3.Connection:
        kw.setdefault("factory", _TracedConn)
        conn = orig_connect(*a, **kw)
        if not isinstance(conn, _TracedConn): conn.set_trace_callback(_TracedConn._on_sql)
        return conn

    try:
        from statsplusplus.config.league_context import get_league_dir
        from statsplusplus.web.app import create_app

        _set_phase(get_league_dir(slug), "")
        monkeypatch.setattr(sqlite3, "connect", _traced)
        app = create_app(init_db=False); app.config["TESTING"] = True
        with app.test_client() as client:
            trace["count"], trace["active"] = 0, True
            try: resp = client.get("/offseason")
            finally: trace["active"] = False
        assert resp.status_code == 200 and trace["count"] <= 140, f"cold queries={trace['count']}"
    finally:
        remove_fixture(slug)


@pytest.mark.real_web
def test_api_offseason_phase_fragments_validation_and_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    slug_a, slug_b = "_os_api_a", "_os_api_b"
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", slug_a)
    build_fixture(slug_a, with_ovr=True); build_fixture(slug_b, with_ovr=False)
    try:
        from statsplusplus.config.league_context import get_league_dir
        from statsplusplus.web.app import create_app

        _seed_fa(get_league_dir(slug_a)); _seed_fa(get_league_dir(slug_b))
        counts = _spy_loaders(monkeypatch)
        app = create_app(init_db=False); app.config["TESTING"] = True

        with app.test_client() as client:
            for bad, err in (("spring", "spring requires full page load"), ("SPRING", "spring requires full page load"),
                             ("bogus", "unknown phase"), ("playoffs", "unknown phase"), ("%20", "unknown phase")):
                counts.update({k: 0 for k in counts})
                r = client.get(f"/api/offseason/phase/{bad}")
                assert r.status_code == 400 and r.get_json() == {"error": err} and all(n == 0 for n in counts.values())

            for url_phase, mapped in (("all", ""), ("ALL", ""), ("season_review", "season_review"),
                                      ("arbitration", "arbitration"), ("options", "options"),
                                      ("free_agency", "free_agency"), ("rule5", "rule5")):
                app.extensions["league_cache"].invalidate_league(slug_a)
                counts.update({k: 0 for k in counts})
                r = client.get(f"/api/offseason/phase/{url_phase}")
                assert r.status_code == 200 and r.mimetype == "text/html" and "charset=utf-8" in r.content_type.lower()
                html = r.get_data(as_text=True)
                assert {k for k, n in counts.items() if n > 0} == _EXPECTED[mapped], counts
                assert "<html" not in html and "phase-stepper" not in html and "<h2>Trades</h2>" not in html and 'id="spring"' not in html
                _assert_panels(html, mapped)

            app.extensions["league_cache"].invalidate_league(slug_a); counts.update({k: 0 for k in counts})
            r1, r2 = client.get("/api/offseason/phase/free_agency"), client.get("/api/offseason/phase/free_agency")
            assert r1.status_code == 200 and r2.status_code == 200 and r1.get_data(as_text=True) == r2.get_data(as_text=True)
            assert counts["market"] == 1 and counts["finance"] == 1 and counts["extensions"] == 1

            assert client.post("/api/finance-settings", json={"settings": {"fa_budget": 12_345_000}}).status_code == 200
            counts.update({k: 0 for k in counts})
            r3 = client.get("/api/offseason/phase/free_agency")
            assert r3.status_code == 200 and counts["market"] == 1 and counts["finance"] == 1 and 'data-fa-budget="12345000' in r3.get_data(as_text=True)

            with client.session_transaction() as sess: sess["active_league"] = slug_b
            counts.update({k: 0 for k in counts})
            rb = client.get("/api/offseason/phase/free_agency")
            assert rb.status_code == 200 and counts["finance"] == 1 and 'data-fa-budget="12345000' not in rb.get_data(as_text=True)

            app.extensions.pop("league_cache", None); counts.update({k: 0 for k in counts})
            assert client.get("/api/offseason/phase/arbitration").status_code == 200 and counts["arbitration"] == 1
    finally:
        remove_fixture(slug_a); remove_fixture(slug_b)
