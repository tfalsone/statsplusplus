"""Review fixes (§7a, R2): silent fallbacks now say why, and stale or partial stored inputs degrade safely."""
import logging

import pytest

from statsplusplus.evaluation import development as dev
from statsplusplus.evaluation import development_tools as dt
from statsplusplus.evaluation import pitcher_dist
from statsplusplus.evaluation import pitcher_runs
from statsplusplus.evaluation.slot_facets import slot_bat_runs


def test_stale_spine_version_warns(caplog):
    with caplog.at_level(logging.WARNING):
        assert pitcher_runs.space_from_json({"version": -1}) is None
    assert "version" in caplog.text


def test_malformed_spine_warns_with_the_reason(caplog):
    with caplog.at_level(logging.WARNING):
        assert pitcher_runs.space_from_json({"version": pitcher_runs.PITCHER_SPINE_VERSION}) is None
    assert "malformed" in caplog.text


def test_empty_spine_is_silent(caplog):
    with caplog.at_level(logging.WARNING):
        assert pitcher_runs.space_from_json(None) is None
    assert caplog.text == ""


def test_closure_at_tolerates_a_missing_age():
    table = {18: 0.5, 20: 0.3}              # no 19
    assert dev.closure_at(table, 19.5) == pytest.approx(0.5 * 0.5 + 0.3 * 0.5)   # the hole reads as the youngest value


def test_stale_season_rates_fall_back_with_a_warning(caplog):
    raw = {"seasons": [{"season": 2030, "ages": {"20": {"not_a_field": 1}}}]}
    with caplog.at_level(logging.WARNING):
        assert dev.season_rates_from_json(raw) == []
    assert "prior only" in caplog.text


def test_rows_fingerprint_covers_the_row_selection_constants(monkeypatch):
    before = dt.rows_fingerprint({"a": 1}, {"p": 1}, "movement", {})
    monkeypatch.setattr(dt, "SWAP_PASSES", dt.SWAP_PASSES + 1)
    assert dt.rows_fingerprint({"a": 1}, {"p": 1}, "movement", {}) != before


def test_a_build_error_in_a_gap_table_surfaces_instead_of_reading_as_absent():
    def boom(combo):
        raise KeyError("arm")
    cells = pitcher_dist._LazyCombos(boom, [(0,), (1,)])
    assert (0,) in cells and (2,) not in cells          # membership does not build
    with pytest.raises(KeyError):
        cells[(0,)]


def test_slot_bat_runs_without_a_woba_scale_is_none():
    assert slot_bat_runs({"proj_woba": 0.33}, None, {}, 0.320, 600.0) is None


def test_one_half_up_grade5_for_every_surface():
    """R1#9 / R4#6: 42.5 reads 45 and 52.5 reads 55 in the lists, the chip and the hover, as the page script rounds."""
    from statsplusplus.evaluation.outcome_view import grade5
    from statsplusplus.evaluation.player_views import g5
    from statsplusplus.evaluation.service import grade5 as service_grade5
    from statsplusplus.presentation import grade5 as presentation_grade5
    for x, want in ((42.5, 45), (52.5, 55), (57.4, 55), (47.4, 45), (60.0, 60)):
        assert grade5(x) == service_grade5(x) == presentation_grade5(x) == g5(x) == want
