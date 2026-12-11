"""Pure-math tests for the shared peak-WAR outcome distribution of a hitter prospect (development paths)."""

from __future__ import annotations

import math

import pytest

from statsplusplus.evaluation.constants import (
    FV_TO_PEAK_WAR_DEFAULT,
    OUTCOME_PRIOR,
    ModelWeights,
)
from statsplusplus.evaluation.outcome_dist import hitter_outcome, hitter_path_outcome, score_to_war
from statsplusplus.evaluation.service import default_hitter_path_tables
from statsplusplus.evaluation.surplus import fv_from_peak_war
from statsplusplus.models.outcome import EmpiricalOutcomeDist
from statsplusplus.utils.beta import beta_cdf, beta_ppf

# eMLB-shaped hybrid run-space calibration (values from a real league).
MAPPING = {
    "slope": 0.434, "pts_per_war": 4.0, "target_center": 50.0,
    "pos_centers": {"SS": 8.2, "1B": -6.34}, "global_center": -0.47,
    "top_knee": 70.0, "cap": 80.0, "floor": 20.0, "global_center_mode": True,
}
ANCHOR = {"runs_per_win": 9.214, "replacement_runs": 14.28,
          "sat_top": 8.58, "sat_bot": -1.44, "sat_mid": 1.9}


def dist(floor=35.0, ceil=60.0, age=20, **kw) -> EmpiricalOutcomeDist:
    # The development paths alone (residual_scale=0); the talent residual is tested in test_talent_residual.py.
    kw.setdefault("residual_scale", 0.0)
    return hitter_outcome(floor, ceil, age, "SS", default_hitter_path_tables(), None, MAPPING, ANCHOR, **kw)


# --- incomplete beta (utils.beta, still used by the OutcomeDist model) ----------

def test_beta_cdf_known_values():
    assert beta_cdf(0.3, 1, 1) == pytest.approx(0.3)
    assert beta_cdf(0.5, 2, 2) == pytest.approx(0.5)
    assert beta_cdf(0.25, 2, 2) == pytest.approx(0.15625)      # 3x^2 - 2x^3
    assert beta_cdf(0.5, 0.5, 0.5) == pytest.approx(0.5)
    assert beta_cdf(0.7, 3.5, 1) == pytest.approx(0.7 ** 3.5)
    assert beta_cdf(0.2, 0.5, 0.5) == pytest.approx(2 / math.pi * math.asin(math.sqrt(0.2)))


def test_beta_ppf_inverts_cdf():
    for a, b in ((1.5, 2.5), (0.2, 3.8)):
        for q in (0.05, 0.3, 0.5, 0.9):
            assert beta_cdf(beta_ppf(q, a, b), a, b) == pytest.approx(q, abs=1e-9)


# --- distribution --------------------------------------------------------------

def test_pitchers_not_supported():
    for b in ("SP", "RP"):
        with pytest.raises(ValueError, match="for hitters"):
            hitter_path_outcome(30, 60, b, default_hitter_path_tables()[20], None, MAPPING, ANCHOR)


def test_p_at_least_monotone_non_increasing():
    d = dist()
    lo, hi = d.values[0] - 1, d.ceiling_war + 1
    wars = [lo + i * (hi - lo) / 200 for i in range(201)]
    ps = [d.p_at_least(w) for w in wars]
    assert all(p2 <= p1 + 1e-12 for p1, p2 in zip(ps, ps[1:]))
    assert ps[0] == 1.0 and ps[-1] == 0.0


def test_points_never_exceed_the_ceiling_and_the_mean_is_not_below_the_floor():
    for kw in (dict(), dict(age=23, floor=45, ceil=58), dict(age=17, floor=25, ceil=70)):
        d = dist(**kw)
        assert max(d.values) <= d.ceiling_war + 1e-9
        assert d.mean_war >= d.floor_war - 1e-9        # the yearly mean floor: the mean share closed is never negative


def test_finished_player_is_point_mass():
    d = dist(floor=55.0, ceil=56.0)             # gap <= 2
    assert d.is_point_mass
    assert d.mean_war == d.quantile(0.5) == d.nonbust_median_war == d.floor_war
    assert d.points(9) == [(1.0, d.floor_war)]
    assert dist(floor=55.0, ceil=50.0).is_point_mass


def test_point_mass_bust_and_star_follow_the_ladder():
    low = dist(floor=25.0, ceil=25.0)
    assert low.floor_war < FV_TO_PEAK_WAR_DEFAULT[40]
    assert low.bust_prob == 1.0 and low.star_prob == 0.0
    star = dist(floor=75.0, ceil=75.0)
    assert star.star_prob == 1.0 and star.bust_prob == 0.0


def test_mean_of_points_matches_mean_war():
    for kw in (dict(), dict(age=24, floor=45, ceil=58), dict(age=17, floor=25, ceil=70)):
        d = dist(**kw)
        pts = d.points(200)
        assert sum(w for w, _ in pts) == pytest.approx(1.0)
        assert sum(w * x for w, x in pts) == pytest.approx(d.mean_war, abs=0.02)


def test_bust_star_probs_bounded_and_consistent():
    d = dist(floor=30.0, ceil=70.0, age=18)
    for p in (d.bust_prob, d.star_prob, d.regular_prob, d.contributor_prob):
        assert 0.0 <= p <= 1.0
    assert d.star_prob <= d.regular_prob <= d.contributor_prob <= 1.0


def test_younger_prospects_have_more_development_ahead():
    shares = [(d.mean_war - d.floor_war) / (d.ceiling_war - d.floor_war) for d in (dist(age=a) for a in (18, 21, 24))]
    assert shares[0] >= shares[1] >= shares[2] >= 0.0


def test_fv_of_mean_never_exceeds_fv_of_ceiling():
    for kw in (dict(), dict(age=22, floor=40, ceil=60), dict(floor=20, ceil=80, age=17)):
        d = dist(**kw)
        assert fv_from_peak_war(d.mean_war, "SS") <= fv_from_peak_war(d.ceiling_war, "SS") + 1e-9


def test_ladder_round_trip_is_exact():
    for fv in (40, 45, 50, 55, 60, 65, 70):
        assert fv_from_peak_war(FV_TO_PEAK_WAR_DEFAULT[fv], "SS") == pytest.approx(fv)


def test_model_weights_override_merges():
    assert ModelWeights().outcome_prior == OUTCOME_PRIOR
    mw = ModelWeights(raw={"OUTCOME_PRIOR": {"gap_point_mass": 5.0, "bogus": 1}})
    p = mw.outcome_prior
    assert p["gap_point_mass"] == 5.0 and "bogus" not in p
    assert OUTCOME_PRIOR["gap_point_mass"] != 5.0                                      # not mutated
    assert hitter_outcome(50, 54, 22, "SS", default_hitter_path_tables(), p, MAPPING, ANCHOR, 0.0).is_point_mass


def test_score_to_war_increasing():
    ws = [score_to_war(s, "SS", MAPPING, ANCHOR) for s in range(20, 81, 5)]
    assert all(b > a for a, b in zip(ws, ws[1:]))
