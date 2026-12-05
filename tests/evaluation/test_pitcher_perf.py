"""Pitcher performance modifier (pitcher-evaluation step 6): the pure pieces."""
from __future__ import annotations

import sqlite3

import pytest

from statsplusplus.evaluation.constants import PERF_BETA_PRIOR, PERF_CLAMP, PERF_GRID, PERF_SHIFT_MAX
from statsplusplus.evaluation.development_paths import build_path_table, shift_row
from statsplusplus.evaluation.pitcher_perf import PerfBeta, blend_beta, fip_core, perf_shift, residuals

BETA = PerfBeta(0.04, 0.04, 0.0, 0, "prior")


def test_fip_core():
    assert fip_core(hr=2, bb=10, hbp=1, k=30, ip=50) == pytest.approx((26 + 33 - 60) / 50)


def test_shift_is_linear_symmetric_and_bounded():
    up = perf_shift(1.0, 60.0, 0.0, BETA)
    down = perf_shift(-1.0, 60.0, 0.0, BETA)
    assert up == pytest.approx((0.02, 0.02)) and down == pytest.approx((-0.02, -0.02))
    assert perf_shift(2.0, 60.0, 0.0, BETA)[0] == pytest.approx(2 * up[0])
    # the residual is clamped, the shift bounded
    assert perf_shift(10.0, 1e9, 0.0, BETA)[0] == pytest.approx(0.04 * PERF_CLAMP)
    assert perf_shift(10.0, 1e9, 0.0, PerfBeta(1.0, 1.0, 0, 0, "x")) == (PERF_SHIFT_MAX, PERF_SHIFT_MAX)


def test_shift_fades_with_mlb_stat_confidence_and_grows_with_innings():
    assert perf_shift(1.0, 60.0, 1.0, BETA) == (0.0, 0.0)
    assert perf_shift(1.0, 60.0, 0.5, BETA)[0] == pytest.approx(0.01)
    assert perf_shift(1.0, 120.0, 0.0, BETA)[0] > perf_shift(1.0, 40.0, 0.0, BETA)[0]


def test_blend_beta_shrinks_own_seasons_toward_the_prior():
    assert blend_beta([], 2.0) == PerfBeta(PERF_BETA_PRIOR["growth"], PERF_BETA_PRIOR["revision"], 0.0, 0, "prior")
    s = [{"n": 500, "beta_growth": 0.10, "se_growth": 0.01, "beta_revision": 0.0, "se_revision": 0.01}]
    b = blend_beta(s, 2.0)
    assert b.w == pytest.approx(1 / 3) and b.growth == pytest.approx(0.10 / 3 + 0.04 * 2 / 3)
    assert blend_beta([dict(s[0], n=10)], 2.0).source == "prior"          # a thin season does not count


def test_residuals_remove_what_the_ratings_explain():
    x = [0.0, 1.0, 2.0, 3.0]
    res, (a, b) = residuals([1.0 + 2.0 * v for v in x], x)
    assert a == pytest.approx(1.0) and b == pytest.approx(2.0) and all(abs(r) < 1e-12 for r in res)


def test_shift_row_moves_every_rating_and_keeps_growth_under_one_plus_revision():
    row = (0.2, -0.1, 0.95, 0.0)
    assert shift_row(row, 0.05, 0.01) == pytest.approx((0.25, -0.09, 1.0, 0.01))


def _rows():
    return {a: [(0.1 * (i % 5), -0.05 * (i % 3), 0.05 * (i % 4), 0.0, 0.2, -0.02) for i in range(16)] for a in range(17, 27)}


def test_zero_shift_is_the_unshifted_table_and_paths_stay_aligned():
    rows = _rows()
    base = build_path_table(rows, 19, 26, k=3, n_paths=64)
    assert build_path_table(rows, 19, 26, k=3, n_paths=64, shift=(0.0, 0.0)) == base
    up = build_path_table(rows, 19, 26, k=3, n_paths=64, shift=(0.05, 0.0))
    # path p draws the same rows: every path's raw progress rises with a growth shift
    assert all(u >= b for pu, pb in zip(up.growth, base.growth) for u, b in zip(pu, pb))


def test_grid_progress_is_exact_on_the_grid_nodes():
    from statsplusplus.evaluation import pitcher_dist as pdist
    from statsplusplus.models.development import PitcherToolRates

    class R:   # the two members rows_for_age reads
        joint_age = {a: tuple(tuple(r) for r in rs) for a, rs in _rows().items()}
        joint: dict = {}
    grid = pdist.perf_grid(R, last_age=26, n_paths=64)          # type: ignore[arg-type]
    for dg, dr in ((0.0, 0.0), (PERF_GRID[1], PERF_GRID[5]), (PERF_GRID[-1], PERF_GRID[0])):
        exact = build_path_table(_rows(), 20, 26, k=3, n_paths=64, shift=(dg, dr)).progress
        got = pdist.grid_progress(grid, 20, dg, dr)
        assert got is not None
        assert all(g == pytest.approx(e) for pg, pe in zip(got, exact) for g, e in zip(pg, pe))
    assert PitcherToolRates  # imported for the type the stub stands in for


def test_perf_season_waits_for_a_complete_season():
    from statsplusplus.data.pitcher_perf_data import perf_season
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE games (date TEXT, game_type INT, played INT)")
    for y, n in ((2032, 100), (2033, 100), (2034, 30)):
        c.executemany("INSERT INTO games VALUES (?, 0, 1)", [(f"{y}-05-01",)] * n)
    assert perf_season(c, 2034) == 2033            # 2034 in progress
    c.executemany("INSERT INTO games VALUES (?, 0, 1)", [("2034-08-01",)] * 70)
    assert perf_season(c, 2034) == 2034            # 2034 complete


def test_measurement_recovers_the_residual_coefficient(monkeypatch):
    # Growth and revision built as base + beta * resid: the fit (with the age / gap / current / young controls) finds beta.
    from types import SimpleNamespace

    from statsplusplus.data import development_rates as dr
    from statsplusplus.data import pitcher_perf_data as ppd
    from statsplusplus.models.development import DevObs

    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE ratings_history (player_id INT, snapshot_date TEXT, stf INT, mov INT, ctrl INT)")
    pop, obs = {}, {"stuff": [], "movement": [], "control": []}
    for i in range(200):
        pid, resid, age = 1000 + i, ((i * 37) % 41 - 20) / 10.0, 18 + i % 7
        c.execute("INSERT INTO ratings_history VALUES (?, '2033-10-04', 40, 40, 40)", (pid,))
        pop[pid] = ppd.PerfObs(perf=resid, xperf=0.0, resid=resid, ip=80.0, level=4, league_id=1)
        for t in obs:
            gap = 10.0 + (i % 3)
            obs[t].append(DevObs(pid, age, gap, gap * (0.2 + 0.05 * resid), gap * (-0.05 + 0.03 * resid), 1.0, 0))
    monkeypatch.setattr(ppd, "performance_population", lambda *a, **k: pop)
    fits = dr.measure_pitcher_performance(c, scale="20-80", cycles=[("2033-10-04", "2034-10-04")], obs=obs,
                                          space=SimpleNamespace(movement_tool="movement"), levels={1: 4})
    assert len(fits) == 1 and fits[0].n == 200
    assert fits[0].beta_growth == pytest.approx(0.05, abs=1e-4) and fits[0].beta_revision == pytest.approx(0.03, abs=1e-4)
