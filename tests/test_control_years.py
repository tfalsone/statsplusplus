"""The batch's control period and salary schedule (finalization STATUS §5x, bug A).

``evaluation_run`` set ctrl_type / years_control but never passed ``pre_arb_years``, so ``compute_player_value`` kept
its default of 3 minimum-salary years: an arbitration-eligible player (or the no-contract arbitration default) was
charged the league minimum every year, a pre-arb player with 1-2 service years got 3 minimum years, and a 1-year
arbitration deal above the minimum read as a 1-year contract, dropping his remaining arbitration years. Pre-arb years
left now follow service time (``arb.pre_arb_years_left``, the rule ``estimate_control`` uses).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fixture_league import build_fixture, remove_fixture  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data.db import get_connection  # noqa: E402
from statsplusplus.evaluation.arb import pre_arb_years_left  # noqa: E402
from statsplusplus.evaluation.constants import SERVICE_DAYS_PER_YEAR  # noqa: E402
from statsplusplus.data.season_clock import PHASE_OFF, SeasonClock  # noqa: E402
from statsplusplus.evaluation.service import build_env, evaluate  # noqa: E402

SLUG = "_control_years_test"
PID = 100                    # Joe Hitter: MLB CF, 360 career AB (the contract branch)
MIN_SAL = 720_000            # the fixture league's minimum


@pytest.fixture()
def league():
    ld = build_fixture(SLUG, with_ovr=True)
    try:
        yield ld
    finally:
        remove_fixture(SLUG)


def _evaluate(ld, *, service_years, contract=None):
    """Joe Hitter with ``service_years`` completed MLB service and ``contract`` = (years, salary_0) or None."""
    conn = get_connection(ld)
    conn.execute("UPDATE players SET mlb_service_days=? WHERE player_id=?",
                 (service_years * SERVICE_DAYS_PER_YEAR + 10, PID))
    conn.execute("DELETE FROM contracts WHERE player_id=?", (PID,))
    if contract is not None:
        years, salary = contract
        conn.execute("INSERT INTO contracts (player_id, team_id, contract_team_id, is_major, season_year, years, "
                     "current_year, salary_0) VALUES (?, 1, 1, 1, 2033, ?, 0, ?)", (PID, years, salary))
    conn.commit()
    ev = evaluate(conn, [PID], load_evaluation_context(ld))[PID]
    conn.close()
    return ev, [round(y.salary) for y in ev.path]


def test_pre_arb_years_left_follows_service():
    assert [pre_arb_years_left(s) for s in range(7)] == [3, 2, 1, 0, 0, 0, 0]


def test_arbitration_eligible_player_is_charged_arbitration_from_year_0(league):
    ev, sal = _evaluate(league, service_years=4, contract=(1, MIN_SAL))
    assert ev.ctrl_type == "arb" and ev.years_control == 2
    assert len(sal) == 2 and all(s > MIN_SAL for s in sal), sal


def test_no_contract_arbitration_default_is_charged_arbitration(league):
    ev, sal = _evaluate(league, service_years=4, contract=None)
    assert ev.ctrl_type == "arb" and ev.years_control == 3
    assert all(s > MIN_SAL for s in sal), sal


def test_service_1_pre_arb_has_two_minimum_years_then_arbitration(league):
    ev, sal = _evaluate(league, service_years=1, contract=(1, MIN_SAL))
    assert ev.ctrl_type == "pre-arb" and ev.years_control == 5
    assert sal[:2] == [MIN_SAL, MIN_SAL] and all(s > MIN_SAL for s in sal[2:]), sal


def test_one_year_arbitration_deal_keeps_its_salary_then_arbitration_years(league):
    ev, sal = _evaluate(league, service_years=4, contract=(1, 4_000_000))
    assert ev.ctrl_type == "arb" and ev.years_control == 2           # was "contract", 1 year
    assert sal[0] == 4_000_000 and sal[1] >= 4_000_000, sal           # an arbitration raise, never a cut


def test_above_minimum_deal_under_3_service_is_not_renewed_at_the_minimum(league):
    """Service 1 on a 1-year deal above the minimum: 5 control years, the known salary, then arbitration years that
    never fall back to the minimum or below the known salary."""
    ev, sal = _evaluate(league, service_years=1, contract=(1, 1_700_000))
    assert ev.ctrl_type == "arb" and ev.years_control == 5
    assert sal[0] == 1_700_000 and all(s >= 1_700_000 for s in sal[1:]), sal


def test_arbitration_years_are_indexed_by_service(league):
    """§5y: path year y of a player already in arbitration is arbitration year (service - 3) + y + 1 on the fitted
    curve (it prices on peak WAR, which service does not change): service 4's year 0 is service 3's year 1."""
    _, s3 = _evaluate(league, service_years=3, contract=(1, MIN_SAL))
    _, s4 = _evaluate(league, service_years=4, contract=(1, MIN_SAL))
    _, s5 = _evaluate(league, service_years=5, contract=(1, MIN_SAL))
    assert len(s3) == 3 and len(s4) == 2 and len(s5) == 1
    assert s3[0] < s3[1] < s3[2]                                     # service 3 starts at arbitration year 1
    assert s4 == s3[1:] and s5 == s3[2:], (s3, s4, s5)


def test_one_year_arbitration_deal_later_years_follow_service(league):
    """Case (3) with service 4: year 0 the known salary, year 1 arbitration year 3 (floored at the prior)."""
    _, s3 = _evaluate(league, service_years=3, contract=(1, MIN_SAL))
    _, sal = _evaluate(league, service_years=4, contract=(1, 1_000_000))
    assert sal == [1_000_000, max(s3[2], 1_000_000)], (sal, s3)


def test_service_6_one_year_deal_stays_a_one_year_contract(league):
    ev, sal = _evaluate(league, service_years=6, contract=(1, 4_000_000))
    assert ev.ctrl_type == "contract" and ev.years_control == 1 and sal == [4_000_000]



def _evaluate_multiyear(ld, *, service_years, salaries, current_year, years=None, season_over=False):
    """Joe Hitter on a multi-year deal: ``salaries`` per signed year, ``current_year`` 0-indexed into them.
    ``season_over`` evaluates after the regular season (the contract's ``current_year`` still indexes the finished one)."""
    conn = get_connection(ld)
    conn.execute("UPDATE players SET mlb_service_days=? WHERE player_id=?",
                 (service_years * SERVICE_DAYS_PER_YEAR + 10, PID))
    conn.execute("DELETE FROM contracts WHERE player_id=?", (PID,))
    cols = ", ".join(f"salary_{i}" for i in range(len(salaries)))
    marks = ", ".join("?" for _ in salaries)
    conn.execute("INSERT INTO contracts (player_id, team_id, contract_team_id, is_major, season_year, years, "
                 f"current_year, {cols}) VALUES (?, 1, 1, 1, 2033, ?, ?, {marks})",
                 (PID, years or len(salaries), current_year, *salaries))
    conn.commit()
    ctx = load_evaluation_context(ld)
    env = build_env(conn, ctx)
    if season_over:
        env.clock = SeasonClock(phase=PHASE_OFF, year=2033, over=True, shift=0, scheduled=None)
    ev = evaluate(conn, [PID], ctx, env=env)[PID]
    conn.close()
    return ev, [round(y.salary) for y in ev.path]


def test_final_year_of_multiyear_deal_uses_current_year_salary(league):
    """The last signed year of a 3-year deal is priced at that year's salary, not the first year's."""
    ev, sal = _evaluate_multiyear(league, service_years=5, salaries=(800_000, 5_700_000, 16_200_000), current_year=2)
    assert ev.ctrl_type == "arb"
    assert sal[0] == 16_200_000, sal


def test_multiyear_deal_not_misread_as_minimum_deal(league):
    """A final year above the minimum after a minimum first year is an arbitration-year deal at his known salary.
    Service 2 tells the two readings apart: read as a minimum deal he is "pre-arb" with a fitted year-0 salary."""
    ev, sal = _evaluate_multiyear(league, service_years=2, salaries=(MIN_SAL, 5_000_000, 5_000_000), current_year=2)
    assert ev.ctrl_type == "arb", ev.ctrl_type
    assert sal[0] == 5_000_000, sal


def test_final_year_after_the_season_uses_the_next_signed_year(league):
    """After the regular season ``current_year`` still indexes the finished year, so the year to price is the next one."""
    ev, sal = _evaluate_multiyear(league, service_years=5, salaries=(800_000, 5_700_000, 16_200_000), current_year=1,
                                  season_over=True)
    assert ev.ctrl_type == "arb"
    assert sal[0] == 16_200_000, sal


def test_final_year_with_six_service_years_is_a_contract_at_that_salary(league):
    """Six completed years, last year of a deal that began at the minimum: control is the one contract year."""
    ev, sal = _evaluate_multiyear(league, service_years=6, salaries=(MIN_SAL, 5_700_000, 16_200_000), current_year=2)
    assert ev.ctrl_type == "contract" and ev.years_control == 1
    assert sal == [16_200_000], sal


def test_expired_contract_row_is_read_as_a_minimum_deal(league):
    """A stored row whose ``current_year`` is past its last signed year has no year to price: he follows his
    service time like a one-year minimum deal, not his first-year salary."""
    stale_ev, stale = _evaluate_multiyear(league, service_years=4, salaries=(5_000_000, 5_000_000, 5_000_000),
                                          current_year=3, years=3)
    min_ev, minimum = _evaluate(league, service_years=4, contract=(1, MIN_SAL))
    assert (stale_ev.ctrl_type, stale_ev.years_control) == (min_ev.ctrl_type, min_ev.years_control)
    assert stale == minimum and stale[0] != 5_000_000, (stale, minimum)
