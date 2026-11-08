"""Phase 4a invariants: hitter-prospect FV is the ladder grade of the outcome-distribution mean."""

from __future__ import annotations

import pytest

from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT, OUTCOME_PRIOR, ModelWeights
from statsplusplus.evaluation.fv import calc_fv_with_dist
from statsplusplus.evaluation.surplus import fv_from_peak_war, peak_war_from_fv

from .test_outcome_dist import ANCHOR, MAPPING

LEVELS = (("draft", 18), ("a", 20), ("aa", 22), ("aaa", 24))
FLOOR_CEIL = ((25, 60), (35, 60), (38, 52), (45, 65), (50, 55), (30, 30))


def _fv(floor, ceil, age, level, **kw):
    return calc_fv_with_dist(
        ovr=floor, pot=ceil, age=age, bucket="SS", norm_age=22, run_anchor=ANCHOR,
        comp_mapping=MAPPING, weights=ModelWeights(), tool_ovr=floor, level=level, **kw)


@pytest.mark.parametrize("floor,ceil", FLOOR_CEIL)
@pytest.mark.parametrize("level,age", LEVELS)
def test_fv_is_ladder_grade_of_mean(floor, ceil, age, level):
    fv_grade, _, fv_cont, dist = _fv(floor, ceil, age, level)
    assert dist is not None
    assert fv_cont == pytest.approx(fv_from_peak_war(dist.mean_war, "SS", None, war_floor=ANCHOR["sat_bot"]))
    assert fv_cont <= fv_from_peak_war(dist.ceiling_war, "SS", None, war_floor=ANCHOR["sat_bot"]) + 1e-9
    assert fv_grade == round(fv_cont / 5) * 5


@pytest.mark.parametrize("kw,pen", [({"accuracy": "L"}, 5), ({"contact_l": 20, "contact_r": 60}, 5),
                                    ({"accuracy": "L", "contact_l": 20, "contact_r": 60}, 10)])
def test_documented_penalties_apply_after_the_mean(kw, pen):
    base = _fv(45, 65, 20, "a")[2]
    assert _fv(45, 65, 20, "a", **kw)[2] == pytest.approx(max(20.0, base - pen))


def test_hitter_ladder_is_documented_at_every_position_and_round_trips():
    raw = {"FV_TO_PEAK_WAR_BY_POS": {"SS": {"40": 9.0, "70": 9.9}}, "FV_TO_PEAK_WAR": {"40": 9.0, "70": 9.9}}
    w = ModelWeights(raw=raw)
    for bucket in ("SS", "C", "COF", "1B"):
        for fv, war in FV_TO_PEAK_WAR_DEFAULT.items():
            assert peak_war_from_fv(float(fv), bucket, w) == pytest.approx(war)
            assert fv_from_peak_war(war, bucket, w) == pytest.approx(fv)


def test_bust_prior_is_monotone_by_level():
    b = OUTCOME_PRIOR["bust_base"]
    assert min(b["draft"], b["intl"]) >= b["rookie"] >= b["a"] >= b["aa"] >= b["aaa"]
