"""The talent residual in the outcome distributions (finalization STATUS 5f / 5i / 5k).

Every outcome distribution carries the measured talent residual (``OUTCOME_RESIDUAL_SD``: hitters WAR per 600 PA,
pitchers WAR per 9 IP scaled to the role's expected innings) as equal-weight normal offsets in unbent WAR, before the
saturation bend; FV and surplus apply the replacement floor last. A player with an MLB record keeps the (1 - stat-WAR
weight) share of it.
"""
from __future__ import annotations

import statistics as st

import pytest

from statsplusplus.evaluation import pitcher_dist as pd
from statsplusplus.evaluation import pitcher_runs as pr
from statsplusplus.evaluation.constants import (OUTCOME_RESIDUAL_SD, STAT_WAR_WEIGHT_CAP, STAT_WAR_WEIGHT_CAP_RP)
from statsplusplus.evaluation.outcome_dist import (convolve_residual, hitter_outcome, residual_offsets, residual_scale,
                                                   unsaturate_war)
from statsplusplus.evaluation.player_value import stat_war_weight
from statsplusplus.evaluation.service import default_hitter_path_tables
from statsplusplus.models.development import PitcherToolRates
from tests.evaluation.test_outcome_dist import ANCHOR, MAPPING
from tests.evaluation.test_pitcher_dist import CUR, _rows
from tests.evaluation.test_pitcher_runs import _league


def _hitter(floor, ceil, age=20, scale=1.0):
    return hitter_outcome(floor, ceil, age, "SS", default_hitter_path_tables(), None, MAPPING, ANCHOR, scale)


def _sd(d):
    m = sum(w * v for w, v in zip(d.weights, d.values))
    return sum(w * (v - m) ** 2 for w, v in zip(d.weights, d.values)) ** 0.5


def test_offsets_are_mean_zero_unit_variance_and_sd_zero_is_the_prior_distribution():
    z = residual_offsets()
    assert len(z) == 32 and abs(sum(z)) < 1e-12 and sum(x * x for x in z) / len(z) == pytest.approx(1.0, abs=1e-12)
    raw = [0.3, -0.2, 1.7, 2.25, 0.3]
    vals, wts = convolve_residual(raw, 0.0, lambda x: 2.0 * x)
    assert vals == tuple(sorted(2.0 * r for r in raw)) and wts == tuple([0.2] * 5)
    # scale 0 (no residual) is exactly the development-path distribution: equal weights over the paths
    d = _hitter(35, 60, scale=0.0)
    n = len(d.values)
    assert d.weights == tuple([1.0 / n] * n) and list(d.values) == sorted(d.values)


def test_a_point_mass_becomes_a_spread_with_the_same_pre_floor_mean():
    # identity bend: the offsets and the binning keep the mean exactly
    vals, wts = convolve_residual([1.0], 0.73, lambda x: x)
    assert len(vals) == 32 and sum(wts) == pytest.approx(1.0)
    assert sum(w * v for w, v in zip(wts, vals)) == pytest.approx(1.0, abs=1e-12)
    assert st.pstdev(vals) == pytest.approx(0.73, rel=1e-9)
    # a finished hitter: a point mass without the residual, a spread around the same unbent WAR with it
    point = _hitter(55, 56, age=24, scale=0.0)
    spread = _hitter(55, 56, age=24)
    assert point.is_point_mass and len(spread.values) > 1
    unbent = sum(w * unsaturate_war(v, ANCHOR) for w, v in zip(spread.weights, spread.values))
    assert unbent == pytest.approx(unsaturate_war(point.floor_war, ANCHOR), abs=1e-9)
    assert spread.floor_war == point.floor_war


def test_a_relievers_war_spread_is_smaller_than_a_starters_at_the_same_per_9_rate():
    space = pr.fit_pitcher_run_space(_league(), movement_tool="hra", has_pbabip=True)
    assert space is not None
    rates = PitcherToolRates("hra", "prior_only", {}, {"17-19": _rows(3, seed=1), "20-22": _rows(3, seed=2),
                                                         "23-24": _rows(3, seed=3), "25-26": _rows(3, seed=4)}, {})
    table = pd.table_for(pd.path_tables(rates, n_paths=64), 31)             # no development left: the residual alone
    kw = dict(stamina=55.0, cur=CUR, pot=CUR, pbabip=50.0)
    sp, rp = pd.pitcher_outcome(space, table, sp=True, **kw), pd.pitcher_outcome(space, table, sp=False, **kw)
    assert pr.expected_ip(space, False, 55.0) < pr.expected_ip(space, True, 55.0)
    assert 0.0 < _sd(rp) < _sd(sp)


def test_an_established_players_residual_shrinks_by_the_stat_weight():
    assert residual_scale(0, 0.0, "SS") == 1.0
    assert residual_scale(3000, 0.0, "SS") == pytest.approx(1.0 - stat_war_weight(3000, 0.0, cap=STAT_WAR_WEIGHT_CAP))
    assert residual_scale(0, 400.0, "RP") == pytest.approx(1.0 - stat_war_weight(0, 400.0, cap=STAT_WAR_WEIGHT_CAP_RP))
    s = residual_scale(3000, 0.0, "SS")
    assert 0.0 <= s < 1.0
    full, shrunk = _hitter(55, 56, age=24), _hitter(55, 56, age=24, scale=s)
    assert _sd(shrunk) < _sd(full)
    assert OUTCOME_RESIDUAL_SD == {"hitter": 0.73, "pitcher": 0.050}
