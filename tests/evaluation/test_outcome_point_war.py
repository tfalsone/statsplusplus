"""Item 6 (finalization STATUS 3cc / 3dd): an outcome-distribution point is priced at the WAR FV reads.

Each point of a hitter prospect's outcome distribution goes WAR -> ladder FV -> WAR inside ``compute_player_value``. With
``neutralize_prospect_risk`` (the per-point path) no stat-confidence lerp or near-maxed blend toward the composite -> WAR
table applies, and the ladder round trip uses the league floor, so the stored ``peak_war`` is the distribution's own mean
(after the penalty shift) and FV is untouched.
"""

from __future__ import annotations

import pytest

from statsplusplus.evaluation.constants import ModelWeights
from statsplusplus.evaluation.fv import calc_fv_with_dist
from statsplusplus.evaluation.player_value import compute_player_value, compute_prospect_expected_value
from statsplusplus.evaluation.surplus import fv_from_peak_war, peak_war_from_fv

from .test_outcome_dist import ANCHOR, MAPPING

FLOOR = ANCHOR["sat_bot"]
_KW = dict(bucket="SS", level="AAA", dpw=7_000_000, min_sal=840_000, weights=ModelWeights())


def _dist(tool: float, ceil: float, age: int, level: str = "aaa", **kw: object):
    return calc_fv_with_dist(ovr=tool, pot=ceil, age=age, bucket="SS", norm_age=22, run_anchor=ANCHOR,
                             comp_mapping=MAPPING, weights=ModelWeights(), tool_ovr=tool, level=level, **kw)


# A near-maxed prospect (composite / ceiling > 0.7) with some MLB time: both table-WAR blends would fire.
CASES = ((57, 57, 24, 77), (55, 62, 22, 0), (52, 58, 23, 120), (35, 60, 20, 0), (28, 40, 21, 0))


@pytest.mark.parametrize("tool,ceil,age,pa", CASES)
def test_stored_peak_war_is_the_distribution_mean(tool, ceil, age, pa):
    _, _, fv_cont, dist = _dist(tool, ceil, age)
    exp = compute_prospect_expected_value(dist, war_floor=FLOOR, age=age, composite=tool, ceiling=ceil,
                                          career_pa=pa, **_KW)
    quad = sum(w * x for w, x in dist.points(9))
    assert exp["peak_war"] == pytest.approx(quad, abs=0.006)     # rounded to 0.01
    assert exp["peak_war"] == pytest.approx(dist.mean_war, abs=0.05)   # 9-point quadrature of the same mean
    # FV reads the floored mean of the same distribution; pricing does not feed it
    assert fv_cont == pytest.approx(fv_from_peak_war(dist.mean_war_floored(0.0), "SS", None, war_floor=FLOOR))


def test_fv_does_not_depend_on_the_pricing_path():
    # calc_fv takes no pricing input: the same ratings give the same grade whatever the surplus path does
    a = _dist(57, 57, 24)
    b = _dist(57, 57, 24)
    assert a[:3] == b[:3]


def test_the_single_path_call_is_unchanged():
    # Without neutralize_prospect_risk the stat-confidence lerp and the near-maxed blend still apply
    kw = dict(fv_continuous=56.0, age=24, composite=57, ceiling=57, career_pa=300, **_KW)
    r = compute_player_value(**kw)
    fv_war = peak_war_from_fv(56.0, "SS", ModelWeights())
    assert r["tool_war"] != pytest.approx(fv_war, abs=1e-6)
    neutral = compute_player_value(neutralize_prospect_risk=True, **kw)
    assert neutral["tool_war"] == pytest.approx(fv_war, abs=0.006)


@pytest.mark.parametrize("war", (-1.39, -1.0, -0.6, -0.2, 0.0, 0.3, 1.2, 2.9, 5.5, 9.0))
@pytest.mark.parametrize("floor", (-1.39, -2.0, -2.25))
def test_round_trip_is_exact_above_and_below_replacement(war, floor):
    if war < floor:
        return
    fv = fv_from_peak_war(war, "SS", None, war_floor=floor)
    assert peak_war_from_fv(fv, "SS", None, war_floor=floor) == pytest.approx(war, abs=1e-9)
    # compute_player_value's own FV -> WAR step uses the floor it is given
    r = compute_player_value(fv_continuous=fv, age=24, composite=50, ceiling=50, neutralize_prospect_risk=True,
                             war_floor=floor, **_KW)
    assert r["tool_war"] == pytest.approx(war, abs=0.006)
