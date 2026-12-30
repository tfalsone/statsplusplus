"""Tests for Issue #142 Slice 2d: N+1 & duplicate query fixes (AC-6, AC-7)."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import pytest

from statsplusplus.data import db as _db, evaluation_store as store
from statsplusplus.web.app import create_app
from statsplusplus.web.cache import get_league_cache


def _seed_league(root: Path, slug: str = "s2d") -> Path:
    ld, cfg = root / slug, root / slug / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    for n, obj in [
        ("league_settings.json", {"league": "S2D", "statsplus_slug": "s2d", "ratings_scale": "20-80", "minimum_salary": 720000, "default_team_id": 1, "team_names": {"1": "Alpha"}, "team_abbr": {"1": "ALP"}, "divisions": {"East": [1]}, "leagues": [{"name": "L", "short": "L", "color": "#50b4ff", "divisions": {"East": [1]}}], "minor_leagues": [{"lid": 2, "name": "AAA", "level": 2, "batting_avg": {"obp": 0.32, "slg": 0.40}, "pitching_avg": {"era": 4.0}}, {"lid": 3, "name": "AA", "level": 3, "batting_avg": {"obp": 0.315, "slg": 0.395}, "pitching_avg": {"era": 4.1}}], "pos_map": {str(i): p for i, p in enumerate(["P", "C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH"], 1)}, "role_map": {"11": "SP", "12": "RP", "13": "CL"}, "level_map": {"1": "MLB", "2": "AAA", "3": "AA"}}),
        ("state.json", {"game_date": "2034-07-01", "year": 2034, "my_team_id": 1, "offseason_mode": False}),
        ("league_averages.json", {"year": 2034, "dollar_per_war": 8_000_000, "batting": {"avg": 0.26, "obp": 0.33, "slg": 0.42, "ops": 0.75, "bb_pct": 8.5, "k_pct": 21.0}, "pitching": {"era": 4.0, "fip": 4.0, "k_pct": 22.0, "bb_pct": 8.0}}),
        ("draft_pool.json", {"player_ids": [301, 302]}),
    ]: (cfg / n).write_text(json.dumps(obj))
    _db.init_schema(ld)
    with closing(_db.get_connection(ld)) as c:
        c.executemany("INSERT INTO teams (team_id,name,level,parent_team_id) VALUES (?,?,?,?)", [(1, "Alpha", "1", 0), (11, "AAA", "2", 1), (21, "AA", "3", 1)])
        c.executemany("INSERT INTO players (player_id,name,age,team_id,parent_team_id,organization_id,level,pos,role) VALUES (?,?,?,?,?,?,?,?,?)", [(100, "M100", 26, 1, 0, 1, "1", 8, 0), (101, "M101", 28, 1, 0, 1, "1", 1, 11), (201, "P201", 25, 11, 1, 1, "2", 6, 0), (202, "P202", 26, 11, 1, 1, "2", 3, 0), (203, "P203", 24, 11, 1, 1, "2", 1, 11), (204, "P204", 21, 11, 1, 1, "2", 8, 0), (205, "P205", 22, 21, 1, 1, "3", 4, 0), (301, "D301", 20, 0, 0, 0, "10", 6, 0), (302, "D302", 20, 0, 0, 0, "10", 6, 0)])
        c.executemany("INSERT INTO ratings (player_id,snapshot_date,ovr,pot,composite_score,league_id,cntct,gap,pow,eye,stf,mov,ctrl,cf,ss) VALUES (?,'2034-07-01',?,?,?,?,50,50,50,50,55,55,55,55,55)", [(100, 52, 60, 52, 1), (101, 56, 62, 56, 1), (201, 65, 70, 65, 2), (202, 30, 40, 30, 2), (203, 62, 68, 62, 2), (204, 48, 55, 48, 2), (205, 42, 52, 42, 3), (301, 35, 60, 40, 10), (302, 35, 60, 40, 10)])
        c.executemany("INSERT INTO contracts (player_id,team_id,contract_team_id,is_major,season_year,years,current_year,salary_0) VALUES (?,1,1,1,2034,1,0,720000)", [(100,), (101,)])
        c.executemany("INSERT INTO player_evaluation (player_id,eval_date,name,bucket,age,level,team_id,parent_team_id,composite,ceiling,fv,fv_str,fv_continuous,peak_war,surplus) VALUES (?,'2034-07-01',?,?,?,?,?,?,?,60,50,'50',50.0,2.2,6000000)", [(100, "M100", "CF", 26, "MLB", 1, 0, 52), (101, "M101", "SP", 28, "MLB", 1, 0, 56), (301, "D301", "SS", 20, "College", 0, 0, 40), (302, "D302", "SS", 20, "College", 0, 0, 40)])
        c.executemany("INSERT INTO player_value_path (player_id,eval_date,year_index,season,age,war,war_rate,salary,value,surplus) VALUES (?,'2034-07-01',0,2034,?,2.0,2.2,720000,16000000,15280000)", [(100, 26), (101, 28)])
        c.executemany("INSERT INTO batting_stats (player_id,year,team_id,split_id,league_id,pa,ab,h,d,t,hr,bb,hbp,sf,k,g,war) VALUES (?,2034,?,1,?,?,?,?,?,?,?,?,0,0,25,40,1.0)", [(100, 1, None, 200, 180, 50, 10, 1, 8, 20), (201, 11, 2, 150, 130, 52, 12, 2, 14, 20), (202, 11, 2, 150, 140, 24, 3, 0, 1, 8), (204, 11, 2, 20, 18, 6, 1, 0, 0, 2), (205, 21, 3, 120, 108, 30, 6, 0, 3, 12)])
        c.execute("INSERT INTO fielding_stats (player_id,year,team_id,position,g) VALUES (100,2034,1,8,50)")
        c.executemany("INSERT INTO pitching_stats (player_id,year,team_id,split_id,league_id,ip,outs,g,gs,era,k,bb,ha,er,r,war) VALUES (?,2034,?,1,?,?,?,10,10,?,50,15,40,?,25,1.5)", [(101, 1, None, 60.0, 180, 3.6, 24), (203, 11, 2, 50.0, 150, 1.98, 11)])
        c.execute("INSERT INTO player_outcome_view (player_id,eval_date,p_bust,p40,p45,p50,p55,p60,p65,run_first,run_last,run_share,most_likely,p25_war,p75_war,p90_war,upside,panel) VALUES (301,'2034-07-01',0.2,0.2,0.2,0.2,0.1,0.05,0.05,1,4,0.7,3,1.0,3.0,4.5,55.0,?)", (json.dumps({"bucket": "SS", "bust": 20, "thresholds": {"40+": 80}, "likely_range": [1.0, 3.0]}),))
        c.commit()
    return ld


@pytest.mark.real_web
def test_slice2d_ac6_and_ac7(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import promotion_readiness as pr, queries as qmod, team_queries as tq
    from statsplusplus.client import statsplus as sp_client
    from web_league_context import get_db

    ld = _seed_league(tmp_path)
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path)); monkeypatch.setenv("STATSPP_LEAGUE", ld.name)
    monkeypatch.setattr(sp_client, "get_draft", lambda *a, **k: []); monkeypatch.setattr(sp_client, "get_draft_pool", lambda *a, **k: [])
    with closing(_db.get_connection(ld)) as conn:
        ref = {p: (pr.compute_promotion_readiness(p, conn, ld), pr.compute_demotion_risk(p, conn, ld)) for p in (201, 202, 203, 204, 205)}
        cols, v_sqls = store.outcome_view_cols(conn), []
        conn.set_trace_callback(v_sqls.append); v = store.get_outcome_view(conn, 301, cols=cols)
        assert v is not None and v.most_likely == 3 and not any("PRAGMA table_info(player_outcome_view)" in s for s in v_sqls)
    assert ref[201][0]["tier"] == "ready" and ref[202][1]["tier"] == "overmatched" and ref[203][0]["tier"] == "ready" and ref[204][0]["tier"] == "too_early"

    cnt = {"cal": 0, "single": 0, "pay": 0, "ranks": 0, "conn": 0, "aff": 0}; path_pids: list[int] = []; pragmas: list[str] = []
    def _spy(obj, attr, key):
        orig = getattr(obj, attr); monkeypatch.setattr(obj, attr, lambda *a, **k: (cnt.__setitem__(key, cnt[key] + 1) or orig(*a, **k))); return orig
    o_cal, o_conn = _spy(pr, "_calibrate_thresholds", "cal"), _spy(_db, "get_connection", "conn")
    _spy(store, "get_outcome_view", "single"); _spy(tq, "_compute_payroll_summary", "pay"); _spy(tq, "_compute_league_pos_rankings", "ranks"); _spy(qmod, "get_affiliates", "aff")
    o_path = store.get_path; monkeypatch.setattr(store, "get_path", lambda c, pid, ed=None: (path_pids.append(pid) or o_path(c, pid, ed)))

    app = create_app(init_db=False); app.config["TESTING"] = True
    with app.test_client() as client:
        assert client.get("/team/1").status_code == 200 and cnt["pay"] == 1 and cnt["ranks"] == 1 and path_pids and len(path_pids) == len(set(path_pids))
        assert client.get("/team/1/minors").status_code == 200 and cnt["cal"] == 1 and cnt["aff"] == 2
        r2 = client.get("/team/1/minors"); html = r2.get_data(as_text=True)
        assert r2.status_code == 200 and cnt["cal"] == 1 and "promo-ready" in html and "promo-overmatched" in html and 'data-level="2"' in html and 'data-level="3"' in html
        with app.test_request_context("/team/1/minors"):
            app.preprocess_request(); by_pid = {p["pid"]: p for p in sum(tq.get_org_minor_league_roster(1).values(), [])}
            assert all(by_pid[p]["promo"] == ep and by_pid[p]["demotion"] == ed for p, (ep, ed) in ref.items())
        get_league_cache(app).invalidate_league(ld.name)  # type: ignore[union-attr]
        assert client.get("/team/1/minors").status_code == 200 and cnt["cal"] == 2
    with app.test_request_context("/draft"):
        app.preprocess_request(); get_db()._conn.set_trace_callback(lambda s: pragmas.append(s) if "PRAGMA table_info(player_outcome_view)" in s else None)
        d_by_pid = {p["pid"]: p for p in qmod.get_draft_pool()["players"]}
    assert d_by_pid[301]["outcome"]["dist"] is True and d_by_pid[301].get("outcome_note") is None and "outcome" not in d_by_pid[302] and d_by_pid[302]["outcome_note"] == "Run a refresh to compute odds" and cnt["single"] == 0 and not pragmas
    with app.test_request_context("/team/1"):
        app.preprocess_request(); get_db(); c0 = cnt["conn"]; tq.get_payroll_summary(1); assert cnt["conn"] == c0
    sqls: list[str] = []
    with closing(o_conn(ld)) as conn:
        conn.set_trace_callback(sqls.append); c0 = cnt["cal"]; p_ctx = pr.prepare_readiness_context(ld); p_ctx["players"] = {201: {"level": "2", "age": 25, "ovr": 65, "pot": 70, "role": 0}}
        assert pr.compute_promotion_readiness(201, conn, ld, thresholds=o_cal(conn), ctx=p_ctx) == ref[201][0] and cnt["cal"] == c0 and not any("SELECT role FROM players" in s for s in sqls)
