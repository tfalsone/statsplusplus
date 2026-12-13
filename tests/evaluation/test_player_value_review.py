"""Review fixes (§7a, R1#2, R1#3, R1#7): the $0 prospect floor, the mixture's year-0 WAR, the hitter penalty shift."""
import pytest

from statsplusplus.evaluation import player_value as pv

PROSPECT = dict(fv_continuous=40.0, bucket="SS", age=19, level="A", composite=35, ceiling=50)


def test_prospect_with_a_known_expensive_contract_is_floored_at_zero():
    """R1#3: a prospect (stat confidence < 0.5) with a signed contract and no distribution keeps the $0 floor."""
    out = pv.compute_player_value(career_pa=0, years_control=6, salaries=[8_000_000] * 6, **PROSPECT)
    assert out["stat_confidence"] < 0.5
    assert out["surplus"] == 0


def test_established_player_with_a_bad_contract_goes_negative():
    out = pv.compute_player_value(fv_continuous=0.0, bucket="SS", age=30, level="MLB", composite=45, ceiling=45,
                                  career_pa=3000, years_control=4, salaries=[20_000_000] * 4)
    assert out["stat_confidence"] >= 0.5
    assert out["surplus"] < 0


def _dist(values, weights):
    from statsplusplus.models.outcome import EmpiricalOutcomeDist
    return EmpiricalOutcomeDist(floor_war=values[0], ceiling_war=values[-1], values=tuple(values), weights=tuple(weights),
                                war_contributor=1.0, war_regular=2.0, war_star=4.0)


def test_mixture_year0_war_is_the_weighted_mean_of_the_points():
    """R1#2: ``year0_full_war`` is accumulated over the points, not copied from the first one."""
    kw = dict(bucket="SP", age=23, level="MLB", composite=45, ceiling=60, years_control=3, price_point_war=True,
              ladder_bucket="SP")
    lo = pv.compute_prospect_expected_value(_dist([0.5], [1.0]), **kw)["year0_full_war"]
    hi = pv.compute_prospect_expected_value(_dist([4.5], [1.0]), **kw)["year0_full_war"]
    mix = pv.compute_prospect_expected_value(_dist([0.5, 4.5], [0.5, 0.5]), **kw)["year0_full_war"]
    assert hi > lo
    share_hi = sum(w for w, v in _dist([0.5, 4.5], [0.5, 0.5]).points(pv.EXPECTATION_POINTS) if v > 2.0)
    assert 0.0 < share_hi < 1.0
    assert mix == pytest.approx(lo + (hi - lo) * share_hi)
