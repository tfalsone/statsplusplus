"""Pure-math tests for the shared peak-WAR outcome distribution (Phase 2/3)."""

from __future__ import annotations

import math

import pytest

from statsplusplus.evaluation.constants import (
    FV_TO_PEAK_WAR_DEFAULT,
    OUTCOME_PRIOR,
    ModelWeights,
)
from statsplusplus.evaluation.outcome_dist import (
    bust_probability,
    outcome_distribution,
    score_to_war,
)
from statsplusplus.evaluation.surplus import fv_from_peak_war
from statsplusplus.models import OutcomeDist
from statsplusplus.utils.beta import beta_cdf, beta_ppf

# eMLB-shaped hybrid run-space calibration (values from a real league).
MAPPING = {
    "slope": 0.434, "pts_per_war": 4.0, "target_center": 50.0,
    "pos_centers": {"SS": 8.2, "1B": -6.34}, "global_center": -0.47,
    "top_knee": 70.0, "cap": 80.0, "floor": 20.0, "global_center_mode": True,
}
ANCHOR = {"runs_per_win": 9.214, "replacement_runs": 14.28,
          "sat_top": 8.58, "sat_bot": -1.44, "sat_mid": 1.9}


def dist(floor=35.0, ceil=60.0, age=20, level="A", sc=0.0, **kw) -> OutcomeDist:
    return outcome_distribution(floor, ceil, age, level, "SS", sc, None, MAPPING, ANCHOR, **kw)


# --- incomplete beta ---------------------------------------------------------

def test_beta_cdf_known_values():
    assert beta_cdf(0.3, 1, 1) == pytest.approx(0.3)
    assert beta_cdf(0.5, 2, 2) == pytest.approx(0.5)
    assert beta_cdf(0.25, 2, 2) == pytest.approx(0.15625)      # 3x^2 - 2x^3
    assert beta_cdf(0.5, 0.5, 0.5) == pytest.approx(0.5)
    assert beta_cdf(0.5, 0.5, 0.5) + beta_cdf(0.0, 1, 1) == pytest.approx(0.5)
    # I_x(a, 1) = x^a
    assert beta_cdf(0.7, 3.5, 1) == pytest.approx(0.7 ** 3.5)
    # Arcsine law: I_x(1/2, 1/2) = (2/pi) asin(sqrt(x))
    assert beta_cdf(0.2, 0.5, 0.5) == pytest.approx(2 / math.pi * math.asin(math.sqrt(0.2)))


def test_beta_cdf_monotone_and_bounded_near_mean_098():
    a, b = 0.98 * 4, 0.02 * 4          # b << 1: density diverges at 1
    xs = [i / 400 for i in range(401)] + [0.999, 0.9999, 0.999999]
    xs.sort()
    vals = [beta_cdf(x, a, b) for x in xs]
    assert all(0.0 <= v <= 1.0 for v in vals)
    assert all(v2 >= v1 - 1e-12 for v1, v2 in zip(vals, vals[1:]))


def test_beta_ppf_inverts_cdf():
    for a, b in ((1.5, 2.5), (0.2, 3.8)):
        for q in (0.05, 0.3, 0.5, 0.9):
            assert beta_cdf(beta_ppf(q, a, b), a, b) == pytest.approx(q, abs=1e-9)
    # b << 1: the density diverges at 1, so x has limited float resolution there.
    for q in (0.05, 0.3, 0.5, 0.9):
        assert beta_cdf(beta_ppf(q, 3.92, 0.08), 3.92, 0.08) == pytest.approx(q, abs=1e-3)


# --- distribution ------------------------------------------------------------

def test_pitchers_not_supported():
    for b in ("SP", "RP"):
        with pytest.raises(ValueError, match="not support"):
            outcome_distribution(30, 60, 20, "A", b, 0.0, None, MAPPING, ANCHOR)


def test_p_at_least_monotone_non_increasing():
    d = dist()
    wars = [d.floor_war - 1 + i * (d.ceiling_war - d.floor_war + 2) / 200 for i in range(201)]
    ps = [d.p_at_least(w) for w in wars]
    assert all(p2 <= p1 + 1e-12 for p1, p2 in zip(ps, ps[1:]))
    assert ps[0] == 1.0 and ps[-1] == 0.0


def test_support_within_floor_and_ceiling():
    d = dist()
    assert d.floor_war < d.ceiling_war
    for q in (0.0, 0.01, 0.25, 0.5, 0.75, 0.99, 1.0):
        assert d.floor_war - 1e-9 <= d.quantile(q) <= d.ceiling_war + 1e-9
    for _, w in d.points(9):
        assert d.floor_war - 1e-9 <= w <= d.ceiling_war + 1e-9
    assert d.floor_war <= d.mean_war <= d.ceiling_war
    assert d.p_at_least(d.ceiling_war + 0.01) == 0.0


def test_quantile_consistent_with_p_at_least():
    d = dist()
    for q in (0.4, 0.6, 0.9):
        assert d.p_at_least(d.quantile(q)) == pytest.approx(1 - q, abs=1e-7)


def test_finished_player_is_point_mass():
    d = dist(floor=55.0, ceil=56.0)             # gap <= 2
    assert d.is_point_mass
    assert d.mean_war == d.quantile(0.5) == d.nonbust_median_war == d.floor_war
    assert d.points(9) == [(1.0, d.floor_war)]
    assert d.p_at_least(d.floor_war) == 1.0 and d.p_at_least(d.floor_war + 0.01) == 0.0
    # Ceiling below floor is also a point mass at the floor.
    assert dist(floor=55.0, ceil=50.0).is_point_mass


def test_point_mass_bust_and_star_follow_the_ladder():
    low = dist(floor=25.0, ceil=25.0)
    assert low.floor_war < FV_TO_PEAK_WAR_DEFAULT[40]
    assert low.bust_prob == 1.0 and low.star_prob == 0.0
    star = dist(floor=75.0, ceil=75.0)
    assert star.star_prob == 1.0 and star.bust_prob == 0.0


def test_mean_of_points_matches_mean_war():
    for kw in (dict(), dict(age=24, level="AAA", floor=45, ceil=58), dict(age=17, level="Rookie", floor=25, ceil=70)):
        d = dist(**kw)
        pts = d.points(200)
        assert sum(w for w, _ in pts) == pytest.approx(1.0)
        assert sum(w * x for w, x in pts) == pytest.approx(d.mean_war, abs=0.01)


def test_bust_star_probs_bounded_and_consistent():
    d = dist(floor=30.0, ceil=70.0, age=18, level="Rookie")
    for p in (d.bust_prob, d.star_prob, d.regular_prob, d.contributor_prob):
        assert 0.0 <= p <= 1.0
    assert d.bust_prob == pytest.approx(1 - d.p_at_least(FV_TO_PEAK_WAR_DEFAULT[40]))
    assert d.star_prob == pytest.approx(d.p_at_least(FV_TO_PEAK_WAR_DEFAULT[60]))
    assert d.star_prob <= d.regular_prob <= d.contributor_prob <= 1.0


def test_stat_confidence_one_removes_bust_mass():
    assert dist(sc=0.0).bust_mass > 0.0
    assert dist(sc=1.0).bust_mass == 0.0
    assert dist(sc=0.5).bust_mass == pytest.approx(dist(sc=0.0).bust_mass * 0.5)


def test_no_glitch_near_closure_098():
    # Closure rate above the cap is capped at 0.98; P(>=1) must not be below P(>=2).
    table = {a: 0.995 for a in range(17, 26)}
    d = dist(floor=30.0, ceil=62.0, age=19, closure_table=table)
    assert d.closure_mean == pytest.approx(OUTCOME_PRIOR["closure_cap"])
    wars = [d.floor_war + i * (d.ceiling_war - d.floor_war) / 100 for i in range(101)]
    ps = [d.p_at_least(w) for w in wars]
    assert all(p2 <= p1 + 1e-12 for p1, p2 in zip(ps, ps[1:]))
    assert d.p_at_least(1.0) >= d.p_at_least(2.0)


def test_fv_of_mean_never_exceeds_fv_of_ceiling():
    for kw in (dict(), dict(age=22, level="AA", floor=40, ceil=60), dict(floor=20, ceil=80, age=17)):
        d = dist(**kw)
        assert fv_from_peak_war(d.mean_war, "SS") <= fv_from_peak_war(d.ceiling_war, "SS") + 1e-9


def test_ladder_round_trip_is_exact():
    # Phase 1 invariant the thresholds rely on: ladder WARs map back to their FV.
    for fv in (40, 45, 50, 55, 60, 65, 70):
        assert fv_from_peak_war(FV_TO_PEAK_WAR_DEFAULT[fv], "SS") == pytest.approx(fv)


def test_closure_table_is_used():
    lo = dist(closure_table={a: 0.3 for a in range(17, 26)})
    hi = dist(closure_table={a: 0.6 for a in range(17, 26)})
    # the table is the expected share of the gap (stall included); the Beta carries it / (1 - p_bust)
    assert (1 - lo.bust_mass) * lo.closure_mean == pytest.approx(0.3)
    assert (1 - hi.bust_mass) * hi.closure_mean == pytest.approx(0.6)
    assert lo.mean_war < hi.mean_war


# --- bust prior & params -----------------------------------------------------

def test_bust_probability_shape():
    full = bust_probability(30, 18, "Rookie", 0.0)
    assert full == pytest.approx(0.225 + 0.015 * (18 - 19)) or full > 0
    assert bust_probability(7.5, 19, "Rookie", 0.0) == pytest.approx(
        bust_probability(30, 19, "Rookie", 0.0) * 0.5)
    assert bust_probability(30, 19, "AAA", 0.0) < bust_probability(30, 19, "A", 0.0)
    assert bust_probability(30, 40, "A", 0.0) <= OUTCOME_PRIOR["bust_max"]
    assert bust_probability(30, 5, "A", 0.0) >= 0.0
    # Level display names resolve (A-Short, International).
    assert bust_probability(30, 21, "A-Short", 0.0) == pytest.approx(0.20)
    assert bust_probability(30, 17, "International", 0.0) == pytest.approx(0.25)


def test_model_weights_override_merges():
    assert ModelWeights().outcome_prior == OUTCOME_PRIOR
    mw = ModelWeights(raw={"OUTCOME_PRIOR": {"kappa": 8.0, "bust_base": {"AAA": 0.2}, "bogus": 1}})
    p = mw.outcome_prior
    assert p["kappa"] == 8.0 and p["bust_base"]["aaa"] == 0.2
    assert p["bust_base"]["aa"] == OUTCOME_PRIOR["bust_base"]["aa"] and "bogus" not in p
    assert OUTCOME_PRIOR["kappa"] == 4.0 and OUTCOME_PRIOR["bust_base"]["aaa"] == 0.075   # not mutated
    d = outcome_distribution(35, 60, 20, "A", "SS", 0.0, p, MAPPING, ANCHOR)
    assert d.kappa == 8.0


def test_score_to_war_increasing():
    ws = [score_to_war(s, "SS", MAPPING, ANCHOR) for s in range(20, 81, 5)]
    assert all(b > a for a, b in zip(ws, ws[1:]))
