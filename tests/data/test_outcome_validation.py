"""Outcome-distribution validation report: failure isolation and re-grade detection."""

from __future__ import annotations

import json
from pathlib import Path

from statsplusplus.data import outcome_validation as ov
from tests._fixture_league import build_fixture, remove_fixture

SLUG = "outcome_validation_test"


def test_report_failure_never_raises(tmp_path: Path):
    # No league.db / config at all: the report logs and returns None.
    assert ov.run(tmp_path) is None


def test_report_writes_json_for_fixture_league():
    league_dir = build_fixture(SLUG, with_ovr=True)
    try:
        path = ov.run(league_dir)
        assert path == league_dir / "config" / ov.REPORT_NAME
        rep = json.loads(path.read_text())
        assert rep["provisional_prior"] is True
        assert set(rep) >= {"prior", "flow", "tiers", "transitions"}
        assert rep["prior"]["kappa"] == 4.0
        # The fixture league has no run-space calibration: distribution sections are absent.
        assert rep["tiers"] is None
        rates = json.loads((league_dir / "config" / ov.DEVELOPMENT_RATES_NAME).read_text())
        assert rates["rates_version"] >= 1 and rates["hitters"] is None   # no run-space fit, no hitter rates
    finally:
        remove_fixture(SLUG)


def test_regrade_pair_detection():
    cur = (50.0, 50.0, 50.0, 50.0)
    pot = (60.0, 60.0, 60.0, 60.0)
    a = {i: (cur, pot) for i in range(20)}
    drift = {i: ((50.5 if i % 2 else 50.0,) * 4, pot) for i in range(20)}       # median shift ~0.25
    regrade = {i: ((47.0,) * 4, (57.0,) * 4) for i in range(20)}                 # whole league -3
    assert ov._pair_shift(a, drift) < ov.REGRADE_MEDIAN_SHIFT
    assert ov._pair_shift(a, regrade) >= ov.REGRADE_MEDIAN_SHIFT
    assert ov._pair_shift(a, {}) == 0.0
