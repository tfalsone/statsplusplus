"""Surplus validation suite: report structure on the fixture league, check logic on synthetic rows."""

from __future__ import annotations

import sqlite3

import pytest

from statsplusplus.data import surplus_validation as sv
from statsplusplus.data.surplus_validation import Row
from tests._fixture_league import build_fixture, remove_fixture

SLUG = "surplus_validation_test"
STATUSES = {sv.PASS, sv.WARN, sv.FAIL, sv.SKIP}


def _row(pid, bucket="SS", age=22, fv=50.0, surplus=10.0, conf=0.1):
    return Row(pid, bucket, age, fv, surplus, conf)


@pytest.fixture()
def league_dir():
    d = build_fixture(SLUG, with_ovr=True)
    yield d
    remove_fixture(SLUG)


def test_runner_reports_structured_status_for_each_check(league_dir):
    checks = sv.run_checks(league_dir)
    assert [c.name for c in checks] == ["prospects", "cross_position", "age_at_fixed_fv"]
    for c in checks:
        assert c.status in STATUSES
        assert isinstance(c.metrics, dict) and isinstance(c.detail, str)


def test_no_check_raises_on_fixture(league_dir):
    assert all(c.status != sv.FAIL for c in sv.run_checks(league_dir))


def test_missing_db_is_a_failed_check_not_an_exception(tmp_path):
    checks = sv.run_checks(tmp_path)
    assert [c.status for c in checks] == [sv.FAIL]


def test_connection_is_read_only(league_dir):
    conn = sv.open_readonly(league_dir)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM player_evaluation")
    finally:
        conn.close()


def test_cli_json_and_exit_code(league_dir, capsys):
    assert sv.main(["--league", SLUG, "--json"]) == 0
    assert '"prospects"' in capsys.readouterr().out


def test_spearman_handles_ties_and_constants():
    assert sv.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert sv.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert sv.spearman([1, 1, 1], [1, 2, 3]) is None
    assert sv.spearman([1, 2], [1, 2]) is None


def test_prospects_pass_warn_and_skip():
    good = [_row(i, fv=40 + i * 0.5, surplus=i * 1.0) for i in range(30)]
    assert sv.check_prospects(good).status == sv.PASS
    bad = [_row(i, fv=40 + i * 0.5, surplus=-i * 1.0) for i in range(30)]
    assert sv.check_prospects(bad).status == sv.WARN
    assert sv.check_prospects(good[:5]).status == sv.SKIP
    vets = [_row(i, fv=40 + i, surplus=i, conf=0.9) for i in range(30)]
    assert sv.check_prospects(vets).status == sv.SKIP


def test_cross_position_ratio_and_pitchers_reported_apart():
    rows = []
    for i in range(3):
        rows += [_row(i, "SS", fv=50.0, surplus=10.0), _row(10 + i, "CF", fv=50.2, surplus=12.0),
                 _row(20 + i, "SP", fv=50.0, surplus=30.0)]
    res = sv.check_cross_position(rows)
    assert res.status == sv.PASS
    assert res.metrics["levels"]["50"]["pitchers"] == {"SP": 30.0}
    skewed = [r if r.bucket != "CF" else _row(r.player_id, "CF", fv=50.0, surplus=40.0) for r in rows]
    assert sv.check_cross_position(skewed).status == sv.WARN
    assert sv.check_cross_position([]).status == sv.SKIP


def test_age_at_fixed_fv_allows_one_band_violation():
    def band(lo, sign):
        return [_row(lo * 100 + i, age=18 + i, fv=lo + 1.0, surplus=sign * i) for i in range(12)]
    ok = band(40, -1) + band(45, 1) + band(50, -1)
    assert sv.check_age_at_fixed_fv(ok).status == sv.PASS
    two = band(40, 1) + band(45, 1) + band(50, -1)
    res = sv.check_age_at_fixed_fv(two)
    assert res.status == sv.WARN and res.metrics["violations"] == ["40-45", "45-50"]
    assert sv.check_age_at_fixed_fv([]).status == sv.SKIP
