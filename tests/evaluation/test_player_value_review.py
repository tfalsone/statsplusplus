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
