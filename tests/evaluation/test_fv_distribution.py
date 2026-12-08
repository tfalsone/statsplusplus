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
    # FV is the ladder grade of the mean of max(point, 0): a bust below replacement counts as replacement
    assert dist.mean_war_floored(0.0) >= dist.mean_war - 1e-12
    assert fv_cont == pytest.approx(fv_from_peak_war(dist.mean_war_floored(0.0), "SS", None, war_floor=ANCHOR["sat_bot"]))
    assert fv_cont <= fv_from_peak_war(max(dist.ceiling_war, 0.0), "SS", None, war_floor=ANCHOR["sat_bot"]) + 1e-9
    assert fv_grade == round(fv_cont / 5) * 5


def test_floored_mean_matches_a_numeric_integral_of_the_distribution():
    from statsplusplus.models.outcome import OutcomeDist
    for floor_war, ceil_war, bust, mean in ((-1.2, 3.0, 0.3, 0.45), (-0.4, 1.5, 0.0, 0.6), (0.3, 2.0, 0.2, 0.5), (-2.0, -0.5, 0.1, 0.5)):
        d = OutcomeDist(floor_war, ceil_war, bust, mean, 4.0, 0.5, 2.0, 4.2)
        pts = d.points(4000)
        numeric = sum(w * max(v, 0.0) for w, v in pts)
        assert d.mean_war_floored(0.0) == pytest.approx(numeric, abs=2e-3)
        assert d.mean_war_floored(-9.0) == pytest.approx(d.mean_war)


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


# --- Phase 4b: expected-value surplus ---------------------------------------------

from statsplusplus.evaluation.player_value import (  # noqa: E402
    compute_player_value,
    compute_prospect_expected_value,
)

_KW = dict(bucket="SS", age=20, level="A", composite=35, ceiling=60,
           dpw=7_000_000, min_sal=840_000, weights=ModelWeights())


def test_expected_value_is_the_weighted_point_prices():
    dist = _fv(35, 60, 20, "a")[3]
    exp = compute_prospect_expected_value(dist, war_floor=ANCHOR["sat_bot"], **_KW)
    pts = dist.points(9)
    singles = [compute_player_value(
        fv_continuous=fv_from_peak_war(w, "SS", ModelWeights(), war_floor=ANCHOR["sat_bot"]),
        neutralize_prospect_risk=True, war_floor=ANCHOR["sat_bot"], **_KW)["surplus"] for _, w in pts]
    assert exp["surplus"] == pytest.approx(sum(w * s for (w, _), s in zip(pts, singles)), abs=1)
    assert exp["dev_discount"] == 1.0 and exp["certainty_mult"] == 1.0 and exp["surplus"] > 0
    assert len(exp["breakdown"]) == 6


def test_finished_player_expectation_is_its_single_point():
    dist = _fv(50, 51, 24, "aaa")[3]
    assert dist.is_point_mass
    exp = compute_prospect_expected_value(dist, war_floor=ANCHOR["sat_bot"], **{**_KW, "composite": 50, "ceiling": 51})
    point = compute_player_value(
        fv_continuous=fv_from_peak_war(dist.floor_war, "SS", None, war_floor=ANCHOR["sat_bot"]),
        neutralize_prospect_risk=True, **{**_KW, "composite": 50, "ceiling": 51})
    assert exp["surplus"] == point["surplus"]


def test_neutralize_flag_only_removes_the_prospect_multipliers():
    kw = dict(fv_continuous=55.0, **_KW)
    legacy = compute_player_value(**kw)
    neutral = compute_player_value(neutralize_prospect_risk=True, **kw)
    assert neutral["dev_discount"] == neutral["certainty_mult"] == 1.0
    assert neutral["scarcity_mult"] == legacy["scarcity_mult"]
    assert [r["war"] for r in neutral["breakdown"]] == [r["war"] for r in legacy["breakdown"]]


# --- 4b: penalties reach surplus; 23+ closure cap ------------------------------------

from statsplusplus.data.prospect_valuation import expected_prospect_value, penalty_war  # noqa: E402
from statsplusplus.evaluation.development import closure_at, development_closure  # noqa: E402
from statsplusplus.evaluation.outcome_dist import bust_probability, outcome_distribution  # noqa: E402
from statsplusplus.models.outcome import OutcomeContext  # noqa: E402

_CTX = OutcomeContext(prior=OUTCOME_PRIOR, comp_mapping=MAPPING, run_anchor=ANCHOR,
                      closure=None, war_floor=ANCHOR["sat_bot"])


def test_zero_penalty_surplus_identical_to_unpenalized():
    dist = _fv(35, 60, 20, "a")[3]
    a = expected_prospect_value(dist, _CTX, **_KW)
    b = compute_prospect_expected_value(dist, war_floor=ANCHOR["sat_bot"], **_KW)
    assert a == b and penalty_war(dist, 0.0, "SS", ANCHOR["sat_bot"]) == 0.0


@pytest.mark.parametrize("pen", [5.0, 10.0])
def test_penalized_surplus_not_above_unpenalized(pen):
    dist = _fv(40, 62, 20, "a")[3]
    base = expected_prospect_value(dist, _CTX, **_KW)["surplus"]
    lower = expected_prospect_value(dist, _CTX, penalty=pen, **_KW)["surplus"]
    assert lower <= base
    # the WAR shift is exactly the penalty's WAR at the mean
    fv0 = fv_from_peak_war(dist.mean_war, "SS", None, war_floor=ANCHOR["sat_bot"])
    shifted = peak_war_from_fv(fv0 - pen, "SS", None, war_floor=ANCHOR["sat_bot"])
    assert penalty_war(dist, pen, "SS", ANCHOR["sat_bot"]) == pytest.approx(dist.mean_war - shifted)


def test_fv_invariant_holds_with_penalties():
    fv0 = _fv(45, 65, 23, "aa")[2]
    _, _, fv_l, dist = _fv(45, 65, 23, "aa", accuracy="L")
    assert fv_l == pytest.approx(max(20.0, fv_from_peak_war(dist.mean_war, "SS", None,
                                                            war_floor=ANCHOR["sat_bot"]) - 5))
    assert fv_l == pytest.approx(fv0 - 5)


def test_expected_share_of_the_gap_equals_the_measured_closure():
    """The Beta carries closure / (1 - p_bust), so E[F] = (1 - p_bust) x mean = the league's measured closure."""
    table = development_closure(None, "hitter")
    for age in range(17, 25):                       # ages whose closure is above the 0.02 floor
        d = outcome_distribution(30, 60, age, "a", "SS", 0.0, OUTCOME_PRIOR, MAPPING, ANCHOR)
        expected_share = (1.0 - d.bust_mass) * d.closure_mean
        assert expected_share == pytest.approx(closure_at(table, age), abs=1e-9)


def test_closure_falls_with_age_and_is_zero_after_development():
    means = [outcome_distribution(30, 60, a, "aa", "SS", 0.0, OUTCOME_PRIOR, MAPPING, ANCHOR).closure_mean
             for a in range(21, 30)]
    assert all(m2 <= m1 + 1e-12 for m1, m2 in zip(means, means[1:]))
    late = outcome_distribution(30, 60, 28, "aa", "SS", 0.0, OUTCOME_PRIOR, MAPPING, ANCHOR)
    assert late.closure_mean == OUTCOME_PRIOR["closure_floor"]


def test_a_league_table_replaces_the_prior():
    flat = {a: 0.30 for a in range(17, 27)}
    d = outcome_distribution(30, 60, 20, "a", "SS", 0.0, OUTCOME_PRIOR, MAPPING, ANCHOR, flat)
    assert (1.0 - d.bust_mass) * d.closure_mean == pytest.approx(0.30)
