"""Unit tests for PR G evaluation hygiene: canonical gap_band writer/reader boundary
parity, WarSaturator vs saturate_war parity, linear solver / invert_matrix parity,
and extracted evaluation constants.
"""

from __future__ import annotations

import pytest

from statsplusplus.evaluation import constants as C
from statsplusplus.evaluation import development, facet_runs, gap_cells, pitcher_dist, pitcher_perf, pitcher_runs
from statsplusplus.evaluation.development_paths import build_path_table
from statsplusplus.evaluation.surplus import scarcity_multiplier


def test_gap_band_writer_and_reader_agree_on_every_boundary():
    """gap_cells.build_cells (writer) and pitcher_dist.table_for (reader) must assign
    identical band indices across all boundary values (edge - eps, edge, edge + eps).
    """
    edges = (8.0, 18.0)
    # Check canonical gap_band across boundaries
    assert development.gap_band(-5.0, edges) == 0
    assert development.gap_band(0.0, edges) == 0
    assert development.gap_band(8.0 - 1e-9, edges) == 0
    assert development.gap_band(8.0, edges) == 1
    assert development.gap_band(8.0 + 1e-9, edges) == 1
    assert development.gap_band(18.0 - 1e-9, edges) == 1
    assert development.gap_band(18.0, edges) == 2
    assert development.gap_band(18.0 + 1e-9, edges) == 2

    # Writer: build_cells puts observations at exact edge values into the right band key
    # Obs: (pid, age, band_gap, rev_share, weight_gap, growth_share)
    # Band 0 (< 8.0), Band 1 (8.0 <= g < 18.0), Band 2 (>= 18.0)
    prior_obs = []
    pid = 1
    for band_gap, rev_val in ((7.9999, -0.10), (8.0, 0.05), (17.9999, 0.05), (18.0, 0.25)):
        for _ in range(C.DEVELOPMENT_MIN_PLAYERS):
            prior_obs.append((pid, 20, band_gap, rev_val, 10.0, 0.20))
            pid += 1

    cells = gap_cells.build_cells(own=None, prior=prior_obs, edges=edges, w=0.0, bands=((19, 21),))
    assert "19-21|0" in cells and all(v == pytest.approx(-0.10) for v in cells["19-21|0"])
    assert "19-21|1" in cells and all(v == pytest.approx(0.05) for v in cells["19-21|1"])
    assert "19-21|2" in cells and all(v == pytest.approx(0.25) for v in cells["19-21|2"])

    # Reader: GapTables selects matching combo tuple at exact boundaries
    t0 = build_path_table({}, 20, 20, k=1, n_paths=1)
    t1 = build_path_table({}, 20, 20, k=1, n_paths=2)
    t2 = build_path_table({}, 20, 20, k=1, n_paths=3)
    tables = pitcher_dist.GapTables(
        by_combo={20: {(0,): t0, (1,): t1, (2,): t2}},
        mid={20: t1},
        edges=(edges,),
    )
    assert pitcher_dist.table_for(tables, 20, gaps=(7.9999,)) is t0
    assert pitcher_dist.table_for(tables, 20, gaps=(8.0,)) is t1
    assert pitcher_dist.table_for(tables, 20, gaps=(17.9999,)) is t1
    assert pitcher_dist.table_for(tables, 20, gaps=(18.0,)) is t2


def test_war_saturator_matches_saturate_war_single_and_batch():
    anchor = {"sat_bot": -2.0, "sat_mid": 1.8, "sat_top": 8.5}
    sat = facet_runs.WarSaturator(anchor)
    probe = [-5.0, -2.0, 0.0, 1.8, 4.0, 8.5, 14.0]
    for w in probe:
        assert sat(w) == pytest.approx(facet_runs.saturate_war(w, anchor), abs=1e-12)
    assert sat.many(probe) == [pytest.approx(facet_runs.saturate_war(w, anchor), abs=1e-12) for w in probe]
    assert isinstance(pitcher_dist._saturator(anchor), facet_runs.WarSaturator)


def test_canonical_linear_solver_and_invert_matrix():
    a = [[4.0, 1.0], [2.0, 3.0]]
    b = [9.0, 13.0]
    x = pitcher_runs.solve_linear(a, b)
    assert x == pytest.approx([1.4, 3.4], abs=1e-12)

    inv = pitcher_runs.invert_matrix(a)
    # Verify A @ A^-1 == I
    for i in range(2):
        for j in range(2):
            dot = sum(a[i][k] * inv[k][j] for k in range(2))
            assert dot == pytest.approx(1.0 if i == j else 0.0, abs=1e-12)

    # Singular matrix safely returns zeros instead of exploding
    assert pitcher_runs.solve_linear([[1.0, 2.0], [2.0, 4.0]], [3.0, 6.0]) == [0.0, 0.0]

    # pivot_floor keeps non-collinear regressors intact when a collinear column exists
    collinear_x = [[1.0, 40.0], [2.0, 40.0], [3.0, 40.0], [4.0, 40.0]]
    collinear_y = [3.0, 5.0, 7.0, 9.0]
    beta_c, _ = pitcher_perf.wls(collinear_x, collinear_y)
    assert beta_c[1] == pytest.approx(2.0, abs=1e-6)

    # pitcher_perf.wls uses canonical invert_matrix and recovers exact linear fit
    xs = [[1.0], [2.0], [3.0], [4.0], [5.0]]
    ys = [3.0, 5.0, 7.0, 9.0, 11.0]
    beta, se = pitcher_perf.wls(xs, ys)
    assert beta == pytest.approx([1.0, 2.0], abs=1e-10)
    assert all(s == pytest.approx(0.0, abs=1e-10) for s in se)


def test_extracted_constants_present_and_consistent():
    assert C.ARB_WAR_TO_OVR_SLOPE == pytest.approx(0.19)
    assert C.ARB_WAR_TO_OVR_BASE == 50
    assert (C.ARB_OVR_MIN, C.ARB_OVR_MAX) == (40, 75)
    assert C.PITCH_SIM_BASE_SEED == 20261213
    assert C.PITCH_SIM_AGE_STRIDE == 7
    assert C.SCARCITY_POS_BASE_SHIFT["SS"] == 4
    assert "SS" in C.SCARCITY_DEF_SCALED_BUCKETS
    assert C.RISK_AGE_BASE_DISCOUNT == ((19, 0.30), (21, 0.35), (23, 0.45))
    assert C.RISK_AGE_BASE_DISCOUNT_DEFAULT == pytest.approx(0.60)
    assert C.RISK_EXCESS_GAP_SCALE == ((15, 0.70), (8, 0.85))
    assert C.RISK_EXCESS_GAP_SCALE_DEFAULT == pytest.approx(1.00)
    assert (C.RISK_EXPECTED_GAP_AGE_MIN, C.RISK_EXPECTED_GAP_AGE_MAX, C.RISK_EXPECTED_GAP_DEFAULT) == (17, 25, 5)
    assert scarcity_multiplier(50, "SS", def_rating=70) > scarcity_multiplier(50, "1B", def_rating=50)
