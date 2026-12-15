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


def _settings(league_dir: Path, **dev: str) -> None:
    path = league_dir / "config" / "league_settings.json"
    cfg = json.loads(path.read_text())
    cfg["experimental_development"] = dev
    path.write_text(json.dumps(cfg))


def _rates(league_dir: Path) -> dict:
    return json.loads((league_dir / "config" / ov.DEVELOPMENT_RATES_NAME).read_text())


def test_development_rates_update_once_per_season_not_per_refresh():
    league_dir = build_fixture(SLUG, with_ovr=True)
    try:
        ov.write_development_rates(league_dir)
        path = league_dir / "config" / ov.DEVELOPMENT_RATES_NAME
        stored = _rates(league_dir)
        stored["game_date"] = "KEPT"                       # a later refresh with no new whole cycle must not rewrite it
        path.write_text(json.dumps(stored))
        ov.write_development_rates(league_dir)
        assert _rates(league_dir)["game_date"] == "KEPT"
        stored["rates_version"] = 0                         # an out-of-date file is measured again
        path.write_text(json.dumps(stored))
        ov.write_development_rates(league_dir)
        assert _rates(league_dir)["game_date"] != "KEPT"
    finally:
        remove_fixture(SLUG)


def test_changing_filled_experimental_settings_restarts_the_learned_history():
    league_dir = build_fixture(SLUG, with_ovr=True)
    try:
        ov.write_development_rates(league_dir)
        assert _rates(league_dir)["regime"] == {"settings": {}, "since": None}
        _settings(league_dir, aging_speed="Fast", unknown_key="x")          # first entry: annotation only
        ov.write_development_rates(league_dir)
        assert _rates(league_dir)["regime"] == {"settings": {"aging_speed": "Fast"}, "since": None}
        assert any("regime markers" in w for w in _rates(league_dir)["warnings"])
        _settings(league_dir, aging_speed="Slow")                           # a change: restart at the game date
        ov.write_development_rates(league_dir)
        state = json.loads((league_dir / "config" / "state.json").read_text())
        assert _rates(league_dir)["regime"] == {"settings": {"aging_speed": "Slow"}, "since": state["game_date"]}
    finally:
        remove_fixture(SLUG)


def test_run_skips_the_rates_when_asked(tmp_path, monkeypatch):
    """R3#6: the refresh measures the rates before fv_calc, so the report step after it must not measure again."""
    (tmp_path / "config").mkdir()
    calls = []
    monkeypatch.setattr(ov, "build_report", lambda d: {})
    monkeypatch.setattr(ov, "write_development_rates", lambda d: calls.append(d))
    assert ov.run(tmp_path, rates=False) is not None
    assert calls == []
    ov.run(tmp_path)
    assert calls == [tmp_path]
