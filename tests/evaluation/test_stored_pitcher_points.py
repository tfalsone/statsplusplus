"""Pitcher prospects' stored distribution and the display axis (finalization §5k, commit 2).

The stored points are ``OUTCOME_POINTS_N`` (256) equal-weight mid-quantiles of the full, residual-smoothed distribution.
Equal-weight points cannot carry an arbitrary share exactly: the share of points below any line is within half a point
step (0.5 / 256) of the distribution's, and the panel shows the stored Bust / Star % themselves. The display axis
reaches the distribution's top (the residual can pass the ceiling's WAR), and Star % is "--" only when the whole
distribution stays below the FV-60 line.
"""
from __future__ import annotations

import pytest

from statsplusplus.data.evaluation_run import _outcome_points
from statsplusplus.evaluation import pitcher_dist as pd
from statsplusplus.evaluation import pitcher_runs as pr
from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT as L, OUTCOME_POINTS_N
from statsplusplus.evaluation.outcomes import hitter_outcome_probs
from statsplusplus.models.development import PitcherToolRates
from statsplusplus.models.outcome import EmpiricalOutcomeDist
from tests.evaluation.test_outcome_dist import ANCHOR, MAPPING
from tests.evaluation.test_pitcher_dist import CUR, POT, _rows
from tests.evaluation.test_pitcher_runs import _league


def _pitcher(age: int = 20) -> EmpiricalOutcomeDist:
    space = pr.fit_pitcher_run_space(_league(), movement_tool="hra", has_pbabip=True)
    assert space is not None
    rates = PitcherToolRates("hra", "prior_only", {}, {"17-19": _rows(3, seed=1), "20-22": _rows(3, seed=2),
                                                         "23-24": _rows(3, seed=3), "25-26": _rows(3, seed=4)}, {})
    return pd.pitcher_outcome(space, pd.table_for(pd.path_tables(rates, n_paths=256), age), sp=True, stamina=55.0,
                              cur=CUR, pot=POT, pbabip=50.0)


def test_stored_points_carry_the_distributions_bust_and_star_share_to_half_a_point_step():
    d = _pitcher()
    floor, ceiling, q = _outcome_points(d)
    assert OUTCOME_POINTS_N == 256 and len(q) == 256 and list(q) == sorted(q)
    assert (floor, ceiling) == (d.floor_war, d.ceiling_war)
    pts = EmpiricalOutcomeDist(floor, ceiling, tuple(q), tuple([1.0 / 256] * 256), L[40], L[50], L[60])
    for war in (L[40], L[50], L[60], d.quantile(0.5)):
        assert abs(pts.p_at_least(war) - d.p_at_least(war)) <= 0.5 / 256 + 1e-12
    assert abs(pts.bust_prob - d.bust_prob) <= 0.5 / 256 + 1e-12


def test_display_axis_reaches_the_distributions_top_and_star_capped_reads_the_whole_distribution():
    # a finished hitter just below the FV-60 line: without the residual he cannot reach it, with it he can
    from statsplusplus.evaluation.outcome_dist import hitter_outcome
    from statsplusplus.evaluation.service import default_hitter_path_tables
    paths = default_hitter_path_tables()
    for floor in range(50, 80):
        flat = hitter_outcome(floor, floor, 27, "SS", paths, None, MAPPING, ANCHOR, 0.0)
        if flat.ceiling_war >= L[60] - 0.6:
            break
    flat = hitter_outcome(floor, floor, 27, "SS", paths, None, MAPPING, ANCHOR, 0.0)
    wide = hitter_outcome(floor, floor, 27, "SS", paths, None, MAPPING, ANCHOR, 1.0)
    assert flat.ceiling_war < L[60] and wide.quantile(1.0) > wide.ceiling_war
    oc_flat, oc_wide = hitter_outcome_probs(flat, "SS"), hitter_outcome_probs(wide, "SS")
    assert oc_flat["star_capped"] is (flat.quantile(1.0) < L[60])
    assert oc_wide["star_capped"] is (wide.quantile(1.0) < L[60])
    if wide.quantile(1.0) >= L[60]:
        assert oc_wide["star_capped"] is False and oc_wide["thresholds"]["Star"] == pytest.approx(wide.star_prob, abs=1e-3)
