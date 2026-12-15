"""Coverage of the stored evaluation (Phase R, step R4, decision A1).

Every player a page or CLI tool can show (rated, in the league's organizations or unsigned,
not a foreign / independent-league player) has a stored ``player_evaluation`` row, so nothing
needs an on-the-fly FV, odds or surplus. Foreign-league players are deliberately not evaluated.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from statsplusplus.data import fv_calc
from statsplusplus.data.db import get_connection
from tests._fixture_league import TEAM_ID, build_fixture, remove_fixture

SLUG = "evaluation_coverage_test"
VET, FA, POOL_AMATEUR, FLAGGED_AMATEUR, FOREIGN, OUTSIDE = 7101, 7102, 7103, 7104, 7105, 7106
# Decision A1 note (Session 119): these are NOT evaluated, by design.
EXCLUDED = {FOREIGN: "foreign / independent league (level 7, 8)", OUTSIDE: "outside the league's organizations"}


def _add(conn, pid, name, age, level, team_id, parent_team_id, free_agent=0, **extra):
    conn.execute(
        "INSERT OR REPLACE INTO players (player_id, name, age, team_id, parent_team_id, level, pos, role, free_agent, "
        "draft_eligible, pro_service_years) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (pid, name, age, team_id, parent_team_id, level, 6, 0, free_agent,
         extra.get("draft_eligible", 0), extra.get("pro_service_years")))
    conn.execute(
        "INSERT OR REPLACE INTO ratings (player_id, snapshot_date, ovr, pot, composite_score, ceiling_score, true_ceiling, "
        "tool_only_score, league_id, cntct, gap, pow, eye, ks, speed, steal, pot_cntct, pot_gap, pot_pow, pot_eye, pot_ks, "
        "ss, second_b, third_b, first_b, c, lf, cf, rf, pot_ss, pot_second_b, pot_third_b, pot_first_b, pot_c, pot_lf, pot_cf, pot_rf, "
        "acc, wrk_ethic, height, bats, throws) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (pid, "2033-07-01", 48, 55, 48, 55, 55, 48, 1, 50, 50, 50, 50, 50, 50, 50, 55, 55, 55, 55, 50,
         55, 45, 45, 40, 20, 40, 40, 40, 58, 45, 45, 40, 20, 40, 40, 40, "A", "N", 183, "R", "R"))


@pytest.fixture(scope="module")
def league():
    league_dir = build_fixture(SLUG, with_ovr=True)
    conn = get_connection(league_dir)
    _add(conn, VET, "Minor Vet", 31, "3", TEAM_ID, TEAM_ID)                       # AA veteran past the prospect age
    _add(conn, FA, "Open Market", 29, "0", 0, 0, free_agent=1)                     # unsigned veteran
    _add(conn, POOL_AMATEUR, "Pool Amateur", 19, "0", 0, 0, free_agent=1)         # uploaded pool, flag unset (PPL case)
    _add(conn, FLAGGED_AMATEUR, "Flagged Amateur", 19, "0", 0, 0, free_agent=1,
         draft_eligible=1, pro_service_years=0)
    _add(conn, FOREIGN, "Foreign League", 25, "7", 9999, 9999)                     # foreign / independent league
    _add(conn, OUTSIDE, "Other League", 25, "3", 9998, 9998)                       # a team outside the league's orgs
    conn.commit()
    conn.close()
    (league_dir / "config" / "draft_pool.json").write_text(json.dumps({"player_ids": [POOL_AMATEUR, FLAGGED_AMATEUR]}))
    fv_calc.run(league_dir)
    conn = get_connection(league_dir)
    try:
        yield conn
    finally:
        conn.close()
        remove_fixture(SLUG)


def _row(conn, pid):
    return conn.execute("SELECT * FROM player_evaluation WHERE player_id=?", (pid,)).fetchone()


def test_every_displayable_player_has_a_stored_row(league):
    conn = league
    rated = {r[0] for r in conn.execute("SELECT p.player_id FROM players p JOIN ratings r USING(player_id)")}
    stored = {r[0] for r in conn.execute("SELECT player_id FROM player_evaluation")}
    # Every rated player is stored except the named exclusions.
    assert rated - set(EXCLUDED) <= stored, sorted(rated - set(EXCLUDED) - stored)


@pytest.mark.parametrize("pid", list(EXCLUDED), ids=list(EXCLUDED.values()))
def test_excluded_players_are_not_evaluated(league, pid):
    assert _row(league, pid) is None


def test_minor_league_veteran_is_stored_with_a_value_path(league):
    row = _row(league, VET)
    assert row is not None and row["years_control"] > 0
    assert league.execute("SELECT COUNT(*) FROM player_value_path WHERE player_id=?", (VET,)).fetchone()[0] > 0


def test_free_agent_is_stored_without_control(league):
    row = _row(league, FA)
    assert row["ctrl_type"] == "fa" and row["years_control"] == 0 and row["fv"] is None


@pytest.mark.parametrize("pid", [POOL_AMATEUR, FLAGGED_AMATEUR])
def test_draft_pool_amateurs_get_an_fv_and_control(league, pid):
    row = _row(league, pid)
    assert row["fv"] is not None and row["ctrl_type"] == "pre-arb" and row["years_control"] == 6
