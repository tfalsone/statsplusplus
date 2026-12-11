"""The development-row machinery is shared by both player types (finalization STATUS 3yy, commit 1).

Measurement (``development_rates.joint_rows``), reader (``development_tools.rating_rates``) and path builder
(``pitcher_dist.tables_from_rows``) take any rating set: pitchers' three tools or hitters' one bat unit.
"""

from __future__ import annotations

from statsplusplus.data.development_rates import joint_rows
from statsplusplus.evaluation.development_paths import build_path_table
from statsplusplus.evaluation.pitcher_dist import table_for, tables_from_rows
from statsplusplus.models.development import DevObs


def _obs(pid: int, age: int, gap: float, grow: float, cut: float, cycle: int = 0) -> DevObs:
    return DevObs(pid=pid, age=age, gap=gap, grow=grow, cut=cut, years=1.0, cycle=cycle)


def test_joint_rows_takes_any_number_of_ratings():
    a = [_obs(1, 20, 10.0, 2.0, -1.0), _obs(2, 21, 5.0, 1.0, 0.0)]
    b = [_obs(1, 20, 4.0, 1.0, 0.0)]
    one = joint_rows(a)
    assert [r[3] for r in one] == [(0.2, -0.1), (0.2, 0.0)]
    two = joint_rows(a, b)
    assert len(two) == 1 and two[0][3] == (0.2, -0.1, 0.25, 0.0)


def test_tables_from_rows_infers_the_rating_count_and_the_floor_is_optional():
    rows = {a: ((-0.4, 0.0), (0.1, 0.0)) for a in range(17, 28)}
    floored = tables_from_rows(rows, n_paths=8)
    free = tables_from_rows(rows, n_paths=8, path_floor=False)
    assert floored[17].k == 1 and free[17].k == 1
    assert min(p[0] for p in floored[20].progress) >= 0.0
    assert min(p[0] for p in free[20].progress) < 0.0
    # the raw growth is the same; only the bound differs
    assert floored[20].growth == free[20].growth


def test_table_for_keeps_the_rating_count_past_the_last_age():
    rows = {a: ((0.1, 0.0, 0.1, 0.0, 0.1, 0.0),) for a in range(17, 28)}
    tables = tables_from_rows(rows, n_paths=4)
    old = table_for(tables, 40)
    assert old.k == 3 and all(p == (0.0, 0.0, 0.0) for p in old.progress)
    assert build_path_table(rows, 20, 26, k=3, n_paths=4) == tables[20]   # DEVELOPMENT_LAST_AGE
