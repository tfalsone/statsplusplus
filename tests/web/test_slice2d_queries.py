"""Tests for Issue #142 Slice 2d: N+1 & duplicate query fixes (AC-6, AC-7)."""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
from typing import Any
import pytest

from statsplusplus.data import db as _db
from statsplusplus.web.app import create_app
from statsplusplus.web.cache import get_league_cache


def _seed_slice2d_league(root: Path, slug: str = "s2d") -> Path:
    ld, cfg = root / slug, root / slug / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "league_settings.json").write_text(json.dumps({
        "league": "Slice2D League", "statsplus_slug": "s2d", "ratings_scale": "20-80",
        "minimum_salary": 720000, "default_team_id": 1,
        "team_names": {"1": "Alpha"}, "team_abbr": {"1": "ALP"},
        "divisions": {"East": [1]},
        "leagues": [{"name": "L", "short": "L", "color": "#50b4ff", "divisions": {"East": [1]}}],
        "minor_leagues": [
            {"lid": 2, "name": "AAA", "level": 2, "batting_avg": {"obp": 0.320, "slg": 0.400}, "pitching_avg": {"era": 4.00}},
            {"lid": 3, "name": "AA", "level": 3, "batting_avg": {"obp": 0.315, "slg": 0.395}, "pitching_avg": {"era": 4.10}},
        ],
        "pos_map": {"1": "P", "2": "C", "3": "1B", "4": "2B", "5": "3B", "6": "SS", "7": "LF", "8": "CF", "9": "RF", "10": "DH"},
        "role_map": {"11": "SP", "12": "RP", "13": "CL"},
        "level_map": {"1": "MLB", "2": "AAA", "3": "AA"},
    }))
    (cfg / "state.json").write_text(json.dumps({"game_date": "2034-07-01", "year": 2034, "my_team_id": 1, "offseason_mode": False}))
    (cfg / "league_averages.json").write_text(json.dumps({
        "year": 2034, "dollar_per_war": 8_000_000,
        "batting": {"avg": 0.26, "obp": 0.33, "slg": 0.42, "ops": 0.75, "bb_pct": 8.5, "k_pct": 21.0},
        "pitching": {"era": 4.0, "fip": 4.0, "k_pct": 22.0, "bb_pct": 8.0},
    }))
    _db.init_schema(ld)
    with closing(_db.get_connection(ld)) as c:
        c.execute("INSERT INTO teams (team_id, name, level, parent_team_id) VALUES (1, 'Alpha', '1', 0)")
        c.execute("INSERT INTO teams (team_id, name, level, parent_team_id) VALUES (11, 'Alpha AAA', '2', 1)")
        c.execute("INSERT INTO teams (team_id, name, level, parent_team_id) VALUES (21, 'Alpha AA', '3', 1)")
        # MLB baseline population for threshold calibration + /team/1 coverage
        for i in range(6):
            pid = 100 + i
            role = 11 if i >= 4 else 0
            pos = 1 if role else (2 + i)
            c.execute("INSERT INTO players (player_id, name, age, team_id, parent_team_id, organization_id, level, pos, role) "
                      "VALUES (?, ?, ?, 1, 0, 1, '1', ?, ?)", (pid, f"MLB {pid}", 25 + i, pos, role))
            c.execute("INSERT INTO ratings (player_id, snapshot_date, ovr, pot, composite_score, league_id, cntct, gap, pow, eye, stf, mov, ctrl, cf) "
                      "VALUES (?, '2034-07-01', ?, ?, ?, 1, 55, 55, 55, 55, 55, 55, 55, 55)", (pid, 50 + i * 2, 60, 50 + i * 2))
            c.execute("INSERT INTO contracts (player_id, team_id, contract_team_id, is_major, season_year, years, current_year, salary_0) "
                      "VALUES (?, 1, 1, 1, 2034, 1, 0, 720000)", (pid,))
            c.execute("INSERT INTO player_evaluation (player_id, eval_date, name, bucket, age, level, team_id, parent_team_id, composite, ceiling, fv, fv_str, peak_war, surplus) "
                      "VALUES (?, '2034-07-01', ?, ?, ?, 'MLB', 1, 0, 55, 60, 50, '50', 2.0, 5000000)",
                      (pid, f"MLB {pid}", "SP" if role else "CF", 25 + i))
            c.execute("INSERT INTO player_value_path (player_id, eval_date, year_index, season, age, war, war_rate, salary, value, surplus) "
                      "VALUES (?, '2034-07-01', 0, 2034, ?, 2.0, 2.2, 720000, 16000000, 15280000)", (pid, 25 + i))
            if not role:
                c.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, league_id, pa, ab, h, d, t, hr, bb, k, g, war) "
                          "VALUES (?, 2034, 1, 1, NULL, 200, 180, 50, 10, 1, 8, 20, 40, 50, 1.5)", (pid,))
                c.execute("INSERT INTO fielding_stats (player_id, year, team_id, position, g) VALUES (?, 2034, 1, ?, 50)", (pid, pos))
            else:
                c.execute("INSERT INTO pitching_stats (player_id, year, team_id, split_id, league_id, ip, outs, g, gs, era, k, bb, ha, er, r, war) "
                          "VALUES (?, 2034, 1, 1, NULL, 60.0, 180, 10, 10, 3.60, 60, 15, 50, 24, 25, 1.8)", (pid,))
        # Minor leaguers (AAA level 2): ready hitter, overmatched hitter, ready pitcher, too-early hitter
        milb_specs = [
            (201, "Ready Bat", 25, 11, "2", 6, 0, 65, 70, 150, 130, 52, 12, 2, 14, 20, None, None),
            (202, "Struggle Bat", 26, 11, "2", 3, 0, 30, 40, 150, 140, 24, 3, 0, 1, 8, None, None),
            (203, "Ready Arm", 24, 11, "2", 1, 11, 62, 68, None, None, None, None, None, None, None, 50.0, 11),
            (204, "Small Sample", 21, 11, "2", 8, 0, 48, 55, 20, 18, 6, 1, 0, 0, 2, None, None),
            (205, "AA Mid", 22, 21, "3", 4, 0, 42, 52, 120, 108, 30, 6, 0, 3, 12, None, None),
        ]
        for pid, name, age, tid, lvl, pos, role, ovr, pot, pa, ab, h, d, t, hr, bb, ip, er in milb_specs:
            c.execute("INSERT INTO players (player_id, name, age, team_id, parent_team_id, organization_id, level, pos, role) "
                      "VALUES (?, ?, ?, ?, 1, 1, ?, ?, ?)", (pid, name, age, tid, lvl, pos, role))
            c.execute("INSERT INTO ratings (player_id, snapshot_date, ovr, pot, composite_score, league_id, cntct, gap, pow, eye, stf, mov, ctrl) "
                      "VALUES (?, '2034-07-01', ?, ?, ?, ?, 50, 50, 50, 50, 55, 55, 55)", (pid, ovr, pot, ovr, int(lvl)))
            if pa is not None:
                c.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, league_id, pa, ab, h, d, t, hr, bb, hbp, sf, k, g, war) "
                          "VALUES (?, 2034, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 25, 40, 0.5)", (pid, tid, int(lvl), pa, ab, h, d, t, hr, bb))
            if ip is not None:
                c.execute("INSERT INTO pitching_stats (player_id, year, team_id, split_id, league_id, ip, outs, g, gs, era, er) "
                          "VALUES (?, 2034, ?, 1, ?, ?, ?, 10, 10, ?, ?)", (pid, tid, int(lvl), ip, int(ip * 3), round(er * 9 / ip, 2), er))
        c.commit()
    return ld


@pytest.mark.real_web
def test_ac6_promotion_readiness_caches_calibration_and_preserves_badges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import promotion_readiness as pr
    import team_queries as tq

    ld = _seed_slice2d_league(tmp_path)
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STATSPP_LEAGUE", ld.name)

    # Reference outputs via backwards-compatible 3-arg calls outside Flask context
    with closing(_db.get_connection(ld)) as conn:
        ref = {
            pid: (pr.compute_promotion_readiness(pid, conn, ld), pr.compute_demotion_risk(pid, conn, ld))
            for pid in (201, 202, 203, 204, 205)
        }
    assert ref[201][0] is not None and ref[201][0]["tier"] == "ready"
    assert ref[202][1] is not None and ref[202][1]["tier"] == "overmatched"
    assert ref[203][0] is not None and ref[203][0]["tier"] == "ready"
    assert ref[204][0] is not None and ref[204][0]["tier"] == "too_early"

    cal_calls = [0]
    orig_cal = pr._calibrate_thresholds

    def _spy_cal(conn: Any) -> dict[Any, Any]:
        cal_calls[0] += 1
        return orig_cal(conn)

    monkeypatch.setattr(pr, "_calibrate_thresholds", _spy_cal)
    app = create_app(init_db=False)
    app.config["TESTING"] = True

    with app.test_client() as client:
        r1 = client.get("/team/1/minors")
        assert r1.status_code == 200
        assert cal_calls[0] == 1
        r2 = client.get("/team/1/minors")
        assert r2.status_code == 200
        assert cal_calls[0] == 1  # cached in LeagueCache across requests
        html = r2.get_data(as_text=True)
        assert "promo-ready" in html and "promo-overmatched" in html

        # Verify exact non-null promo/demotion badge parity inside request context
        with app.test_request_context("/team/1/minors"):
            app.preprocess_request()
            roster = tq.get_org_minor_league_roster(1)
            by_pid = {p["pid"]: p for p in roster["hitters"] + roster["pitchers"]}
            for pid, (exp_promo, exp_demo) in ref.items():
                assert by_pid[pid]["promo"] == exp_promo
                assert by_pid[pid]["demotion"] == exp_demo

        # Invalidation forces recalibration
        cache = get_league_cache(app)
        assert cache is not None
        cache.invalidate_league(ld.name)
        assert client.get("/team/1/minors").status_code == 200
        assert cal_calls[0] == 2

    # Explicit thresholds + preloaded role skip calibration and role SQL
    sqls: list[str] = []
    with closing(_db.get_connection(ld)) as conn:
        conn.set_trace_callback(sqls.append)
        cal_before = cal_calls[0]
        p_ctx = pr.prepare_readiness_context(ld)
        p_ctx["players"] = {201: {"level": "2", "age": 25, "ovr": 65, "pot": 70, "role": 0}}
        res = pr.compute_promotion_readiness(201, conn, ld, thresholds=orig_cal(conn), ctx=p_ctx)
        assert res == ref[201][0]
        assert cal_calls[0] == cal_before
        assert not any("SELECT role FROM players" in s for s in sqls)
