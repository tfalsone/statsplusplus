"""calc_pap characterization and the low-dollar scale in payroll_adjusted_performance (#67).

calc_pap stays pure with its $25M default. The wrapper passes a scale proportional to dollars-per-WAR only in a
thousands-denominated league (league minimum < $100K, the ``money_unit`` test); a millions league is unchanged.
"""

from __future__ import annotations

from dataclasses import replace
from math import tanh

import pytest

from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.evaluation.service import payroll_adjusted_performance
from statsplusplus.evaluation.surplus import calc_pap
from tests._fixture_league import build_fixture, remove_fixture

SLUG = "pap_scale_test"


@pytest.fixture(scope="module")
def base_ctx():
    league_dir = build_fixture(SLUG, with_ovr=False)
    try:
        yield load_evaluation_context(league_dir)
    finally:
        remove_fixture(SLUG)


def _expected(war, salary, games, dpw, scale):
    return round(5 + 5 * tanh((war * 162 / games * dpw - salary) / scale), 2)


@pytest.mark.parametrize("dpw,salary", [(9_000_000, 3_000_000), (7_600_000, 3_000_000), (20_000, 30_000)])
def test_calc_pap_default_scale_is_25m(dpw, salary):
    assert calc_pap(2.0, salary, 162, dpw) == _expected(2.0, salary, 162, dpw, 25_000_000)


def test_calc_pap_hard_coded_worked_example():
    # 3.0 WAR over 81 of 162 games annualizes to 6.0 WAR; at $9M/WAR that is $54M, less a $4M salary = $50M surplus.
    # PAP = 5 + 5 * tanh(50M / 25M) = 5 + 5 * tanh(2) = 5 + 5 * 0.96402758 = 9.82.
    assert calc_pap(3.0, 4_000_000, 81, 9_000_000) == 9.82


def test_thousands_league_hard_coded_worked_example(base_ctx):
    # 6.0 annualized WAR at 20,000/WAR = 120,000, less a 30,000 salary = 90,000 surplus.
    # Scale = 25M * (20,000 / 9M) = 55,555.56; 90,000 / 55,555.56 = 1.62; tanh(1.62) = 0.92467.
    # PAP = 5 + 5 * 0.92467 = 9.62.
    ctx = replace(base_ctx, dollars_per_war=20_000, league_minimum=500)
    assert payroll_adjusted_performance(ctx, 3.0, 30_000, 81) == 9.62


def test_calc_pap_collapses_at_low_dpw_with_default_scale():
    # The reported symptom: at $20K/WAR the default $25M scale pins PAP near 5.
    assert 4.9 <= calc_pap(6.0, 30_000, 162, 20_000) <= 5.1
    assert 4.9 <= calc_pap(-2.0, 30_000, 162, 20_000) <= 5.1


def test_calc_pap_none_inputs():
    assert calc_pap(None, 1, 162, 9_000_000) is None
    assert calc_pap(1.0, 1, 4, 9_000_000) is None


@pytest.mark.parametrize("dpw,minimum", [(9_000_000, 750_000), (7_600_000, 500_000), (12_000_000, 100_000)])
def test_millions_league_is_identical_to_calc_pap(base_ctx, dpw, minimum):
    ctx = replace(base_ctx, dollars_per_war=dpw, league_minimum=minimum)
    for war, salary, games in [(0.0, 700_000, 100), (2.5, 4_000_000, 162), (-1.5, 9_000_000, 80), (7.0, 700_000, 162)]:
        assert payroll_adjusted_performance(ctx, war, salary, games) == calc_pap(war, salary, games, dpw)


def test_thousands_league_spreads_pap(base_ctx):
    ctx = replace(base_ctx, dollars_per_war=20_000, league_minimum=500)
    scale = 25_000_000 * (20_000 / 9_000_000)
    for war, salary, games in [(6.0, 30_000, 162), (-2.0, 30_000, 162), (2.0, 20_000, 120)]:
        assert payroll_adjusted_performance(ctx, war, salary, games) == _expected(war, salary, games, 20_000, scale)
    assert payroll_adjusted_performance(ctx, 6.0, 30_000, 162) > 6.5
    assert payroll_adjusted_performance(ctx, -2.0, 30_000, 162) < 3.5
    assert payroll_adjusted_performance(ctx, None, 30_000, 162) is None


@pytest.mark.parametrize("dpw", [0, -5])
def test_thousands_league_missing_dpw_keeps_default(base_ctx, dpw):
    ctx = replace(base_ctx, dollars_per_war=dpw, league_minimum=500)
    assert payroll_adjusted_performance(ctx, 2.0, 30_000, 162) == calc_pap(2.0, 30_000, 162, dpw)
