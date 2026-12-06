"""A league with no complete season matched to a ratings snapshot (every first refresh) gets the pooled pitcher spine, so
its pitchers are graded and established pitchers are projected (release blocker: single-snapshot leagues had no pitcher FV).

Pure checks on synthetic pitcher-seasons, then a synthetic single-snapshot fixture league run through the spine fallback
and ``fv_calc``: hitters and pitchers both graded, nothing raises."""
from __future__ import annotations

import json
import math
import os
import random
import sqlite3
import sys
from pathlib import Path

import pytest

from statsplusplus.evaluation import pitcher_runs as pr
from statsplusplus.evaluation.constants import PITCHER_BETA_PRIOR, PITCHER_POOLED_SLOPES, PITCHER_SAT_POOLED
from tests._pitcher_fixture import league, season

ROOT = Path(__file__).resolve().parent.parent
SYNTH = "pooled_spine_synthetic"


def test_the_pooled_spine_uses_pooled_slopes_and_the_league_level() -> None:
    rows = league(n=250, years=(2034,))
    space = pr.fit_pitcher_run_space(rows, movement_tool="hra", has_pbabip=True, pooled=True)
    assert space is not None and space.pooled
    assert {t.feature: t.coef for t in space.rates["K"].terms} == PITCHER_POOLED_SLOPES["K"]
    assert {t.feature: t.coef for t in space.rates["HR"].terms} == PITCHER_POOLED_SLOPES["HR_hra"]
    assert space.beta == PITCHER_BETA_PRIOR
    # innings volume comes from the league's own stats (the synthetic starters pitch about 150, the prior says 165)
    assert space.ip["SP"].n > 20 and abs(space.ip["SP"].mean_ip - 150.0) < 3.0
    assert space.sat["SP"].source == "prior" and space.sat["SP"].sat_top == PITCHER_SAT_POOLED["SP"]["sat_top"]
    # the level is the league's own: the mean predicted K rate equals the observed one
    bf = sum(s.bf for s in rows)
    obs = sum(s.k for s in rows) / bf
    pred = sum(pr.predict_rate(space.rates["K"], pr.tools_of(s)) * s.bf for s in rows) / bf
    assert pred == pytest.approx(obs, abs=1e-9)
    # the WAR map is centred on the league: the IP-weighted mean war per 9 is reproduced
    q = [s for s in rows if s.ip >= 20.0]
    mean_war9 = sum(9.0 * s.war for s in q) / sum(s.ip for s in q)
    got = sum(pr.war9(space, pr.tools_of(s), s.sp) * s.ip for s in q) / sum(s.ip for s in q)
    assert got == pytest.approx(mean_war9, abs=1e-6)


def test_the_pooled_spine_ranks_by_the_tools_and_round_trips() -> None:
    space = pr.fit_pitcher_run_space(league(n=250, years=(2034,)), movement_tool="movement", has_pbabip=False, pooled=True)
    assert space is not None
    good = {"stuff": 65.0, "movement": 60.0, "control": 60.0, "pbabip": None}
    bad = {"stuff": 40.0, "movement": 40.0, "control": 40.0, "pbabip": None}
    assert pr.peak_war(space, good, True, 55.0) > pr.peak_war(space, bad, True, 55.0)
    assert {t.feature: t.coef for t in space.rates["HR"].terms} == PITCHER_POOLED_SLOPES["HR_movement"]
    assert not space.rates["BABIP"].terms                     # no PBABIP rating: the BABIP term is the league mean
    back = pr.space_from_json(pr.space_to_json(space))
    assert back is not None and back.pooled


def test_a_calibrated_spine_is_not_flagged() -> None:
    space = pr.fit_pitcher_run_space(league(), movement_tool="hra", has_pbabip=True)
    assert space is not None and not space.pooled


# ---------------------------------------------------------------------------
# A synthetic single-snapshot league
# ---------------------------------------------------------------------------

def _add_pitchers(league_dir: Path, n: int = 90) -> list[int]:
    """``n`` MLB pitchers with one current ratings row and one season of stats, plus a pitcher prospect (ids 500+)."""
    from statsplusplus.data.db import get_connection
    conn = get_connection(league_dir)
    rng = random.Random(3)
    ids = []
    for i in range(n):
        pid = 500 + i
        s = season(rng, pid, 2033, pbabip=False)
        role = 11 if s.sp else 13
        conn.execute("INSERT OR REPLACE INTO players (player_id, name, age, team_id, parent_team_id, level, pos, role) "
                     "VALUES (?,?,?,?,?,?,?,?)", (pid, f"Arm {i}", 27, 1, 0, "1", 1, role))
        conn.execute(
            "INSERT OR REPLACE INTO ratings (player_id, snapshot_date, ovr, pot, composite_score, ceiling_score, tool_only_score, "
            "league_id, stf, mov, ctrl, stm, pot_stf, pot_mov, pot_ctrl, acc, wrk_ethic, height, bats, throws) "
            "VALUES (?,?,?,?,?,?,?,1,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, "2033-04-01", 55, 60, 55, 60, 55, s.stuff, s.movement, s.control, s.stamina,
             s.stuff + 3, s.movement + 3, s.control + 3, "A", "N", 185, "R", "R"))
        conn.execute(
            "INSERT OR REPLACE INTO pitching_stats (player_id, year, team_id, split_id, ip, outs, bf, g, gs, k, bb, hp, hra, ha, ab, sf, r, "
            "war, ra9war) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, 2033, 1, 1, s.ip, round(s.ip * 3), round(s.bf), s.g, s.gs, s.k, s.bb, s.hbp, s.hr, s.hits, s.ab, 0, s.runs,
             s.war, s.war))
        ids.append(pid)
    conn.execute("INSERT OR REPLACE INTO players (player_id, name, age, team_id, parent_team_id, level, pos, role) "
                 "VALUES (700, 'Arm Prospect', 20, 1, 1, '3', 1, 11)")
    conn.execute(
        "INSERT OR REPLACE INTO ratings (player_id, snapshot_date, ovr, pot, composite_score, ceiling_score, tool_only_score, "
        "league_id, stf, mov, ctrl, stm, pot_stf, pot_mov, pot_ctrl, acc, wrk_ethic, height, bats, throws) "
        "VALUES (700,'2033-04-01',45,62,45,62,45,1,45,45,45,55,66,62,60,'A','N',185,'R','R')")
    conn.commit()
    conn.close()
    return ids


@pytest.fixture(scope="module")
def single_snapshot_league():
    from tests._fixture_league import build_fixture, remove_fixture
    prev = os.environ.get("STATSPP_LEAGUE")
    league_dir = build_fixture(SYNTH, with_ovr=True)
    sys.path[:0] = [str(ROOT / "web"), str(ROOT / "scripts")]
    try:
        settings_path = league_dir / "config" / "league_settings.json"
        settings = json.loads(settings_path.read_text())
        settings["role_map"] = {"0": "position_player", "11": "starter", "12": "starter", "13": "reliever"}
        settings["pos_map"] = {"1": "P", "2": "C", "3": "1B", "4": "2B", "5": "3B", "6": "SS", "7": "LF", "8": "CF", "9": "RF", "10": "DH"}
        settings_path.write_text(json.dumps(settings))
        _add_pitchers(league_dir)
        yield league_dir
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(SYNTH)


def test_a_single_snapshot_league_gets_the_pooled_spine_and_grades_its_pitchers(single_snapshot_league, monkeypatch) -> None:
    from statsplusplus.data import calibrate, fv_calc
    from statsplusplus.data.db import get_connection
    league_dir = single_snapshot_league
    conn = get_connection(league_dir)
    assert conn.execute("SELECT COUNT(DISTINCT snapshot_date) FROM ratings").fetchone()[0] == 1
    monkeypatch.setattr(calibrate, "_ratings_scale", lambda: "20-80")
    raw = calibrate._calibrate_pitcher_run_space(conn)
    conn.close()
    assert raw is not None and raw["pooled"] is True
    tw_path = league_dir / "config" / "tool_weights.json"
    tw = json.loads(tw_path.read_text()) if tw_path.exists() else {}
    tw["pitcher_run_space"] = raw
    tw_path.write_text(json.dumps(tw))
    fv_calc.run(league_dir)
    c = sqlite3.connect(league_dir / "league.db")
    rows = {r[0]: r for r in c.execute("SELECT player_id, bucket, fv, peak_war, surplus FROM player_evaluation")}
    c.close()
    prospect, hitter_prospect = rows[700], rows[103]
    assert prospect[1] in ("SP", "RP") and prospect[2] is not None, "the pitcher prospect is graded"
    assert hitter_prospect[2] is not None, "the hitter prospect is graded"
    arms = [rows[i] for i in range(500, 590)]
    assert all(a[3] is not None and math.isfinite(a[3]) for a in arms), "established pitchers are projected"
    assert max(a[3] for a in arms) > min(a[3] for a in arms)
