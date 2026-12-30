"""Tests for Issue #142 Slice 2e: eval_date scoping in web/queries.py & web/team_queries.py (AC-8)."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import pytest

from statsplusplus.data import db as _db, evaluation_store as store
from statsplusplus.models.player_evaluation import ProspectRow
from statsplusplus.web.app import create_app

_DETAIL = json.dumps({"w0": 1.0, "w1": 4.0, "qs": [0.1, 0.25, 0.5, 0.75, 0.9], "peak_war": [1.2, 1.8, 2.5, 3.2, 3.8]})


def _seed_league(root: Path, slug: str, with_evals: bool = True, with_dev_speed: bool = True) -> Path:
    ld, cfg = root / slug, root / slug / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    for name, obj in [
        ("league_settings.json", {
            "league": "S2E", "statsplus_slug": slug, "ratings_scale": "20-80",
            "minimum_salary": 720000, "default_team_id": 1, "team_names": {"1": "Alpha"}, "team_abbr": {"1": "ALP"},
            "divisions": {"East": [1]}, "leagues": [{"name": "L", "short": "L", "color": "#50b4ff", "divisions": {"East": [1]}}],
            "minor_leagues": [{"lid": 2, "name": "AAA", "level": 2, "batting_avg": {"obp": 0.32, "slg": 0.40}, "pitching_avg": {"era": 4.0}}],
            "pos_map": {str(i): p for i, p in enumerate(["P", "C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH"], 1)},
            "role_map": {"11": "SP", "12": "RP", "13": "CL"}, "level_map": {"1": "MLB", "2": "AAA"},
        }),
        ("state.json", {"game_date": "2034-07-01", "year": 2034, "my_team_id": 1, "offseason_mode": False}),
        ("league_averages.json", {
            "year": 2034, "dollar_per_war": 8_000_000,
            "batting": {"avg": 0.26, "obp": 0.33, "slg": 0.42, "ops": 0.75, "bb_pct": 8.5, "k_pct": 21.0},
            "pitching": {"era": 4.0, "fip": 4.0, "k_pct": 22.0, "bb_pct": 8.0},
        }),
    ]:
        (cfg / name).write_text(json.dumps(obj))
    _db.init_schema(ld)
    with closing(_db.get_connection(ld)) as c:
        if not with_dev_speed:
            c.execute("DROP TABLE IF EXISTS dev_speed")
        c.executemany("INSERT INTO teams (team_id,name,level,parent_team_id) VALUES (?,?,?,?)", [(1, "Alpha", "1", 0), (11, "Alpha AAA", "2", 1)])
        c.executemany(
            "INSERT INTO players (player_id,name,age,team_id,parent_team_id,organization_id,level,pos,role,is_on_waivers,days_on_waivers,days_on_waivers_left) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
                (100, "Hit Star", 27, 1, 0, 1, "1", 8, 0, 0, 0, 0),
                (101, "Ace Arm", 28, 1, 0, 1, "1", 1, 11, 0, 0, 0),
                (102, "Grad Comp", 24, 1, 0, 1, "1", 6, 0, 0, 0, 0),
                (103, "Moved Vet", 28, 1, 0, 1, "1", 6, 0, 0, 0, 0),
                (104, "Twin Shortstop", 29, 1, 0, 1, "1", 6, 0, 0, 0, 0),
                (201, "Kid Prospect", 21, 11, 1, 1, "2", 6, 0, 0, 0, 0),
                (202, "Waiver Kid", 22, 11, 1, 1, "2", 8, 0, 1, 2, 1),
            ])
        c.executemany(
            "INSERT INTO ratings (player_id,snapshot_date,ovr,pot,composite_score,true_ceiling,ceiling_score,league_id,"
            "cntct,gap,pow,eye,ks,speed,pot_cntct,pot_gap,pot_pow,pot_eye,pot_ks,stf,mov,ctrl,stm,pot_stf,pot_mov,pot_ctrl,ss,cf) "
            "VALUES (?,'2034-07-01',?,?,?,?,?,?,55,55,55,55,55,55,60,60,60,60,60,55,55,55,55,60,60,60,60,60)", [
                (100, 62, 65, 65, 65, 65, 1), (101, 65, 68, 68, 68, 68, 1), (102, 55, 58, 55, 58, 58, 1),
                (103, 55, 56, 55, 56, 56, 1), (104, 56, 57, 56, 57, 57, 1), (201, 50, 65, 55, 65, 65, 2), (202, 48, 60, 52, 60, 60, 2),
            ])
        c.execute("INSERT INTO team_pitching_stats (team_id,year,split_id,ip) VALUES (1,2034,1,540.0)")
        c.execute("INSERT INTO batting_stats (player_id,year,team_id,split_id,league_id,pa,ab,h,d,t,hr,bb,hbp,sf,k,sb,g,war) VALUES (100,2034,1,1,NULL,100,90,30,6,1,20,10,0,0,15,5,25,2.0)")
        c.execute("INSERT INTO pitching_stats (player_id,year,team_id,split_id,league_id,ip,outs,g,gs,era,k,bb,ha,hra,fb,er,r,war) VALUES (101,2034,1,1,NULL,60.0,180,10,10,3.6,50,15,40,5,50,24,25,1.5)")
        if with_evals:
            c.executemany(
                "INSERT INTO player_evaluation (player_id,eval_date,name,bucket,age,level,team_id,parent_team_id,"
                "composite,ceiling,fv,fv_str,fv_continuous,stat_confidence,peak_war,surplus) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
                    # Older eval_date: 2034-04-01
                    (100, "2034-04-01", "Hit Star", "CF", 27, "MLB", 1, 0, 40, 45, None, None, None, 0.9, 1.0, 1_000_000),
                    (101, "2034-04-01", "Ace Arm", "SP", 28, "MLB", 1, 0, 42, 48, None, None, None, 0.9, 1.2, 2_000_000),
                    (102, "2034-04-01", "Grad Comp", "SS", 24, "MLB", 1, 0, 50, 58, 55, "55", 55.0, 0.2, 2.5, 8_000_000),
                    (103, "2034-04-01", "Moved Vet", "SS", 28, "MLB", 1, 0, 55, 56, None, None, None, 0.9, 2.5, 4_000_000),
                    (104, "2034-04-01", "Twin Shortstop", "SS", 29, "MLB", 1, 0, 50, 52, None, None, None, 0.9, 2.0, 3_000_000),
                    (201, "2034-04-01", "Kid Prospect", "SS", 21, "AAA", 11, 1, 45, 60, 45, "45", 45.0, 0.1, 2.0, 5_000_000),
                    (202, "2034-04-01", "Waiver Kid", "CF", 22, "AAA", 11, 1, 42, 55, 40, "40", 40.0, 0.1, 1.5, 1_000_000),
                    # Latest eval_date: 2034-07-01
                    (100, "2034-07-01", "Hit Star", "CF", 27, "MLB", 1, 0, 65, 65, None, None, None, 0.9, 3.0, 12_000_000),
                    (101, "2034-07-01", "Ace Arm", "SP", 28, "MLB", 1, 0, 68, 68, None, None, None, 0.9, 3.5, 15_000_000),
                    (102, "2034-07-01", "Grad Comp", "SS", 24, "MLB", 1, 0, 55, 58, None, None, None, 0.8, 2.6, 10_000_000),
                    (103, "2034-07-01", "Moved Vet", "1B", 28, "MLB", 1, 0, 55, 56, None, None, None, 0.9, 2.5, 4_000_000),
                    (104, "2034-07-01", "Twin Shortstop", "SS", 29, "MLB", 1, 0, 56, 57, None, None, None, 0.9, 2.5, 9_000_000),
                    (201, "2034-07-01", "Kid Prospect", "SS", 21, "AAA", 11, 1, 55, 65, 60, "60", 60.0, 0.1, 3.0, 25_000_000),
                    (202, "2034-07-01", "Waiver Kid", "CF", 22, "AAA", 11, 1, 52, 60, 55, "55", 55.0, 0.1, 2.5, 15_000_000),
                ])
            c.execute(
                "INSERT INTO player_outcome_view (player_id,eval_date,p_bust,p40,p45,p50,p55,p60,p65,"
                "run_first,run_last,run_share,most_likely,p25_war,p75_war,p90_war,upside,panel,detail) "
                "VALUES (201,'2034-07-01',0.1,0.1,0.2,0.2,0.2,0.1,0.1,2,5,0.8,4,1.8,3.2,3.8,60.0,'{}',?)", (_DETAIL,),
            )
        c.commit()
    return ld


def _make_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slug: str, **kw):
    ld = _seed_league(tmp_path, slug=slug, **kw)
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STATSPP_LEAGUE", ld.name)
    app = create_app(init_db=False)
    app.config["TESTING"] = True
    return app, ld


@pytest.mark.real_web
def test_multi_eval_date_no_duplicates_and_latest_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import queries as qmod, team_queries as tq

    app, _ = _make_app(tmp_path, monkeypatch, "multi_dev", with_evals=True, with_dev_speed=True)
    comp_ids: list[int] = []
    orig_get_evals = store.get_evaluations
    monkeypatch.setattr(store, "get_evaluations", lambda c, ids, ed=None: (comp_ids.extend(ids) or orig_get_evals(c, ids, ed)))

    with app.test_request_context("/"):
        app.preprocess_request()
        for rows in (tq.get_minor_league_roster(11)["hitters"], tq.get_org_minor_league_roster(1)["hitters"], tq.get_minor_league_notables(11)):
            assert [p["pid"] for p in rows].count(201) == 1
            p201 = next(p for p in rows if p["pid"] == 201)
            assert p201["fv"] == 60 and p201["surplus"] == 25_000_000

        scatter = qmod.get_scatter_data()
        assert [p["pid"] for p in scatter["hitters"]] == [100] and scatter["hitters"][0]["pt"] == 100 and scatter["hitters"][0]["HR"] == 20
        assert scatter["hitters"][0]["Comp"] == 65 and scatter["hitters"][0]["Surplus"] == 12.0
        assert [p["pid"] for p in scatter["pitchers"]] == [101] and scatter["pitchers"][0]["IP"] == 60.0 and scatter["pitchers"][0]["Comp"] == 68

        s_kid, s_vet = qmod.search_players("Kid Prospect"), qmod.search_players("Moved Vet")
        assert len(s_kid) == 1 and s_kid[0]["fv"] == 60 and len(s_vet) == 1 and s_vet[0]["pos"] == "1B"

        waivers = qmod.get_waiver_wire()
        assert [w["player_id"] for w in waivers] == [202] and waivers[0]["fv"] == 55 and waivers[0]["surplus"] == 15_000_000

        assert qmod.get_prospect_comps(201) is not None and sorted(comp_ids) == [102, 104] and len(comp_ids) == len(set(comp_ids))

        ss_p = dict(qmod.get_positional_rankings())["SS"]["prospects"]
        assert [p["pid"] for p in ss_p] == [201] and ss_p[0]["fv"] == 60 and ss_p[0]["surplus"] == 25_000_000

    app_nd, _ = _make_app(tmp_path, monkeypatch, "multi_nodev", with_evals=True, with_dev_speed=False)
    with app_nd.test_request_context("/"):
        app_nd.preprocess_request()
        ss_nd = dict(qmod.get_positional_rankings())["SS"]["prospects"]
        assert [p["pid"] for p in ss_nd] == [201] and ss_nd[0]["fv"] == 60 and ss_nd[0]["surplus"] == 25_000_000


@pytest.mark.real_web
def test_eval_date_none_degrades_cleanly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import queries as qmod, team_queries as tq

    app, ld = _make_app(tmp_path, monkeypatch, "no_evals", with_evals=False)
    with app.test_request_context("/"):
        app.preprocess_request()
        for rows in (tq.get_minor_league_roster(11)["hitters"], tq.get_org_minor_league_roster(1)["hitters"], tq.get_minor_league_notables(11)):
            assert {p["pid"] for p in rows} == {201, 202} and all(p["fv"] is None for p in rows)

        scatter = qmod.get_scatter_data()
        assert len(scatter["hitters"]) == 1 and scatter["hitters"][0]["Comp"] is None and scatter["hitters"][0]["Surplus"] is None
        assert len(scatter["pitchers"]) == 1 and scatter["pitchers"][0]["Comp"] is None
        assert len(qmod.search_players("Kid Prospect")) == 1 and qmod.search_players("Kid Prospect")[0]["fv"] is None
        assert len(qmod.get_waiver_wire()) == 1 and qmod.get_waiver_wire()[0]["fv"] is None
        assert qmod.get_prospect_comps(201) is None
        ranks = dict(qmod.get_positional_rankings())
        assert all(g["prospects"] == [] for g in ranks.values()) and any(p["pid"] == 100 for p in ranks["CF"]["mlb"])

    # get_prospect_comps: (a) ps_ed is None -> returns None; (b) pf_ed is None -> does not spuriously exclude MLB comps
    with closing(_db.get_connection(ld)) as c:
        c.execute(
            "INSERT INTO player_evaluation (player_id,eval_date,name,bucket,age,level,team_id,parent_team_id,"
            "composite,ceiling,fv,fv_str,fv_continuous,stat_confidence,peak_war,surplus) "
            "VALUES (201,'2034-07-01','Kid Prospect','SS',21,'AAA',11,1,55,65,60,'60',60.0,0.1,3.0,25000000)"
        )
        c.execute(
            "INSERT INTO player_outcome_view (player_id,eval_date,p_bust,p40,p45,p50,p55,p60,p65,"
            "run_first,run_last,run_share,most_likely,p25_war,p75_war,p90_war,upside,panel,detail) "
            "VALUES (201,'2034-07-01',0.1,0.1,0.2,0.2,0.2,0.1,0.1,2,5,0.8,4,1.8,3.2,3.8,60.0,'{}',?)", (_DETAIL,),
        )
        c.commit()
    with app.test_request_context("/"):
        app.preprocess_request()
        assert qmod.get_prospect_comps(201) is None

    with closing(_db.get_connection(ld)) as c:
        c.execute("DELETE FROM player_evaluation")
        c.execute(
            "INSERT INTO player_evaluation (player_id,eval_date,name,bucket,age,level,team_id,parent_team_id,"
            "composite,ceiling,fv,fv_str,fv_continuous,stat_confidence,peak_war,surplus) "
            "VALUES (104,'2034-07-01','Twin Shortstop','SS',29,'MLB',1,0,56,57,NULL,NULL,NULL,0.9,2.5,9000000)"
        )
        c.commit()
    fake_prow = ProspectRow(201, "2034-07-01", 60, "60", "AAA", "SS", 25_000_000.0, "Low", 60.0, 65.0, 10.0, 20.0)
    monkeypatch.setattr(store, "get_prospect", lambda c, pid, ed=None: fake_prow)
    seen_ids: list[int] = []
    orig_get_evals = store.get_evaluations
    monkeypatch.setattr(store, "get_evaluations", lambda c, ids, ed=None: (seen_ids.extend(ids) or orig_get_evals(c, ids, ed)))
    with app.test_request_context("/"):
        app.preprocess_request()
        assert qmod.get_prospect_comps(201) is not None and seen_ids == [104]
