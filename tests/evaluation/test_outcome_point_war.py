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


def _tables(scale: float) -> ModelWeights:
    """Weights whose composite -> WAR table is the default one times ``scale`` (a second mapping the chain never reads)."""
    tbl = {str(s): scale * (s - 40) / 10.0 for s in range(20, 81, 5)}
    return ModelWeights(raw={"COMPOSITE_TO_WAR": {"SS": tbl}})


def test_year_path_development_runs_on_the_chain():
    # STATUS 3ee Step 1: a developing outcome point (stat confidence > 0.1) projects its years from its chain floor WAR
    # toward its own WAR, so the composite -> WAR table does not move the year path or peak_war.
    kw = dict(fv_continuous=52.0, bucket="SS", age=22, level="AAA", composite=50, ceiling=58, career_pa=150,
              dpw=7_000_000, min_sal=840_000, neutralize_prospect_risk=True, floor_war=2.0)
    a = compute_player_value(weights=_tables(1.0), **kw)
    b = compute_player_value(weights=_tables(3.0), **kw)
    assert a["stat_confidence"] > 0.1
    assert [r["war"] for r in a["path"]] == [r["war"] for r in b["path"]]
    assert a["peak_war"] == b["peak_war"]
    # the projection is active: a lower floor lowers the early years, not peak_war
    low = compute_player_value(weights=_tables(1.0), **{**kw, "floor_war": 1.5})
    assert low["peak_war"] == a["peak_war"]
    assert low["path"][0]["war"] < a["path"][0]["war"]
    # without the chain floor (single-path callers) the years still do not read the COMPOSITE_TO_WAR table: since item 1
    # (finalization STATUS 3ww) it is calibrate report output only, the fallback is the OVR -> WAR table
    single = {k: v for k, v in kw.items() if k != "floor_war"}
    ta = compute_player_value(weights=_tables(1.0), **single)
    tb = compute_player_value(weights=_tables(3.0), **single)
    assert [r["war"] for r in ta["path"]] == [r["war"] for r in tb["path"]]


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
