"""The hitter outcomes adapter reads the shared distribution (outcome-distribution Phase 5)."""

from __future__ import annotations

import pytest

from statsplusplus.evaluation.outcome_dist import hitter_outcome
from statsplusplus.evaluation.service import default_hitter_path_tables
from statsplusplus.evaluation.outcomes import hitter_outcome_probs

MAPPING = {
    "slope": 0.434, "pts_per_war": 4.0, "target_center": 50.0,
    "pos_centers": {"SS": 8.2}, "global_center": -0.47,
    "top_knee": 70.0, "cap": 80.0, "floor": 20.0, "global_center_mode": True,
}
ANCHOR = {"runs_per_win": 9.214, "replacement_runs": 14.28,
          "sat_top": 8.58, "sat_bot": -1.44, "sat_mid": 1.9}


def _dist(floor=35.0, ceil=62.0, age=20, level="A", residual_scale=0.0):
    # The development paths alone (residual_scale=0); the talent residual is tested in test_talent_residual.py.
    return hitter_outcome(floor, ceil, age, "SS", default_hitter_path_tables(), None, MAPPING, ANCHOR, residual_scale)


def test_thresholds_are_the_distribution_probabilities():
    d = _dist()
    oc = hitter_outcome_probs(d, "SS")
    assert oc["thresholds"]["Contributor"] == pytest.approx(d.contributor_prob, abs=1e-3)
    assert oc["thresholds"]["Regular"] == pytest.approx(d.regular_prob, abs=1e-3)
    assert oc["thresholds"]["Star"] == pytest.approx(d.star_prob, abs=1e-3)
    assert oc["bust"] == pytest.approx(d.bust_prob, abs=1e-3)
    assert set(oc["thresholds"]) == {"Contributor", "Regular", "Star"}


def test_payload_shape():
    oc = hitter_outcome_probs(_dist(), "SS")
    assert {"tiers", "thresholds", "bust", "star_capped", "confidence", "likely_range", "pos_avg_war", "bucket"} <= set(oc)
    for t in oc["tiers"]:
        assert set(t) == {"war", "prob", "label", "zone"}


def test_tiers_are_monotone_and_zones_bracket_likely_range():
    oc = hitter_outcome_probs(_dist(), "SS")
    probs = [t["prob"] for t in oc["tiers"]]
    assert all(b <= a + 1e-9 for a, b in zip(probs, probs[1:]))
    lo, hi = oc["likely_range"]
    assert lo <= hi
    mids = [t["war"] for t in oc["tiers"] if t["zone"] == "mid"]
    assert mids and min(mids) >= lo - 0.13 and max(mids) <= hi + 0.13


def test_point_mass_reads_full_confidence():
    oc = hitter_outcome_probs(_dist(floor=60.0, ceil=60.0), "SS")
    assert oc["confidence"] == 1.0
    assert oc["thresholds"]["Star"] in (0.0, 1.0)


def test_star_capped_when_ceiling_below_star_line():
    low = _dist(floor=30.0, ceil=45.0)
    high = _dist(floor=40.0, ceil=75.0)
    oc_low, oc_high = hitter_outcome_probs(low, "SS"), hitter_outcome_probs(high, "SS")
    assert low.ceiling_war < low.war_star and oc_low["star_capped"] is True
    assert oc_low["thresholds"]["Star"] == 0.0           # stored value stays numeric
    assert high.ceiling_war >= high.war_star and oc_high["star_capped"] is False
