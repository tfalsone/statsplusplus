"""Hitters on the measured development rows with the yearly mean floor (finalization STATUS 3yy, commit 2).

The hitters' per-year rows are shifted, age by age, so each year's mean growth and mean revision are at least the closure
chain's floored values (``pitcher_dist.mean_floor_rows``); there is no per-path floor. Pitchers keep the per-path floor.
"""

from __future__ import annotations

import pytest

from statsplusplus.evaluation.development import closure_at, development_ages, development_closure
from statsplusplus.evaluation.pitcher_dist import mean_floor_rows, tables_from_rows

AGES = range(17, 27)


def _chain() -> tuple[dict[int, float], dict[int, float]]:
    ages = development_ages(None, "hitter")
    return {a: r.growth for a, r in ages.items()}, {a: r.revision for a, r in ages.items()}


def test_mean_share_closed_by_27_equals_development_closure_at_every_start_age():
    growth, revision = _chain()
    # rows below the chain at every age: the floor lifts them to exactly the chain's floored growth and revision
    rows = {a: ((0.0, min(0.0, revision[a]) - 0.05),) * 2 for a in AGES}
    shifted, _ = mean_floor_rows(rows, growth, revision)
    tables = tables_from_rows(shifted, path_floor=False)
    closure = development_closure(None, "hitter")
    for a in AGES:
        mean_f = sum(p[0] for p in tables[a].progress) / tables[a].n
        assert mean_f == pytest.approx(closure_at(closure, a), abs=1e-9), a


def test_paths_may_end_below_the_start_while_the_yearly_mean_holds_the_floor():
    growth, revision = _chain()
    rows = {a: ((-0.6, 0.0), (0.5, 0.0)) for a in AGES}          # mean growth -0.05: below the chain at every age
    shifted, shifts = mean_floor_rows(rows, growth, revision)
    for a in AGES:
        rs = shifted[a]
        assert sum(r[0] for r in rs) / len(rs) >= max(0.0, growth[a]) - 1e-9
        assert sum(r[1] for r in rs) / len(rs) >= min(0.0, revision[a]) - 1e-9
        assert shifts[a][0] > 0.0
    tables = tables_from_rows(shifted, path_floor=False)
    assert any(min(p[0] for p in tables[a].progress) < 0.0 for a in AGES)       # a single path may end below the start


def test_rows_already_above_the_floor_are_not_touched():
    growth, revision = _chain()
    rows = {a: ((0.9, 0.0),) for a in AGES}
    shifted, shifts = mean_floor_rows(rows, growth, revision)
    assert shifted == rows and all(s == (0.0, 0.0) for s in shifts.values())


def test_pitchers_keep_the_per_path_floor():
    rows = {a: ((-0.6, 0.0, -0.6, 0.0, -0.6, 0.0), (0.2, 0.0, 0.2, 0.0, 0.2, 0.0)) for a in AGES}
    tables = tables_from_rows(rows)            # the pitchers' call: path_floor default
    assert all(min(min(p) for p in tables[a].progress) >= 0.0 for a in AGES)
