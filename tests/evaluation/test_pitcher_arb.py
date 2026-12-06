"""Pitcher arbitration salaries from the league's contracts (pitcher evaluation step 7 review, C)."""
from __future__ import annotations

import math

import pytest

from statsplusplus.data.arb_fit import fit_league
from statsplusplus.models.arb import ArbFit


def test_fit_recovers_the_coefficients():
    sample = [(w / 4, y, 0.5 + 0.4 * (w / 4) + 0.3 * (y - 1)) for w in range(-2, 12) for y in (1, 2, 3)]
    a, b, c = fit_league(sample)
    assert (a, b, c) == pytest.approx((0.5, 0.4, 0.3), abs=1e-9)


def test_salary_is_floored_at_the_minimum_and_rises_with_war_and_year():
    f = ArbFit(0.7, 0.38, 0.41, 100, 0.7)
    assert f.salary(-5.0, 1, 700_000) == 700_000
    assert f.salary(2.0, 1, 700_000) == round(700_000 * math.exp(0.7 + 0.76))
    assert f.salary(2.0, 2, 700_000) > f.salary(2.0, 1, 700_000) > f.salary(1.0, 1, 700_000)


def test_starters_and_relievers_get_the_same_arbitration_salary_at_equal_war():
    from statsplusplus.evaluation.player_value import compute_player_value
    f = ArbFit(0.7, 0.38, 0.41, 100, 0.7)
    kw = dict(fv_continuous=0.0, age=27, level="MLB", composite=55, ceiling=55, career_ip=400.0, dpw=8_000_000,
              min_sal=700_000, years_control=3, pre_arb_years=0, point_war=1.5, neutralize_prospect_risk=True)
    sp = compute_player_value(bucket="SP", arb_fit=f, **kw)
    rp = compute_player_value(bucket="RP", arb_fit=f, **kw)
    assert [r["salary"] for r in sp["breakdown"]] == [r["salary"] for r in rp["breakdown"]]
    assert [r["salary"] for r in sp["breakdown"]] == [f.salary(1.5, y, 700_000) for y in (1, 2, 3)]
    # without the fit the reliever curve pays less (the role term this fit removes)
    old_rp = compute_player_value(bucket="RP", **kw)
    assert old_rp["breakdown"][0]["salary"] < rp["breakdown"][0]["salary"]
