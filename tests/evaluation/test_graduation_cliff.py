"""Graduation cliff (finalization STATUS 3zz): the year path's development projection is phased in over a stat-confidence
window around 0.1 instead of switching on there, so surplus is continuous in stat confidence across the old switch."""
import pytest

from statsplusplus.evaluation import player_value as pv
from statsplusplus.evaluation.constants import (
    DEVELOPMENT_ROOM_SC,
    DEVELOPMENT_ROOM_SC_HI,
    DEVELOPMENT_ROOM_SC_LO,
    STAT_CONFIDENCE_PA_FULL,
    STAT_CONFIDENCE_PA_MIN,
)

# A young MLB corner bat with room to grow: the development projection lowers his early years (the old step's jump).
FIXTURE = dict(fv_continuous=52.0, bucket="COF", age=22, level="MLB", composite=52, ceiling=64)


def _surplus(pa: int, room=None, monkeypatch=None) -> float:
    if room is not None:
        monkeypatch.setattr(pv, "development_room_weight", room)
    try:
        return float(pv.compute_player_value(career_pa=pa, **FIXTURE)["surplus"])
    finally:
        if room is not None:
            monkeypatch.undo()


def _old_step(sc: float) -> float:
    return 1.0 if sc > DEVELOPMENT_ROOM_SC else 0.0


def test_window_is_derived_from_the_stat_confidence_ramp():
    assert DEVELOPMENT_ROOM_SC_LO == pytest.approx(pv.stat_confidence(STAT_CONFIDENCE_PA_MIN, 0.0))
    assert (DEVELOPMENT_ROOM_SC_LO + DEVELOPMENT_ROOM_SC_HI) / 2 == pytest.approx(DEVELOPMENT_ROOM_SC)
    assert pv.stat_confidence(int(STAT_CONFIDENCE_PA_FULL), 0.0) == 1.0


def test_weight_is_a_ramp_equal_to_the_old_step_outside_the_window():
    w = pv.development_room_weight
    assert w(0.0) == w(DEVELOPMENT_ROOM_SC_LO) == 0.0
    assert w(DEVELOPMENT_ROOM_SC_HI) == w(1.0) == 1.0
    assert w(DEVELOPMENT_ROOM_SC) == pytest.approx(0.5)
    grid = [DEVELOPMENT_ROOM_SC_LO + k * (DEVELOPMENT_ROOM_SC_HI - DEVELOPMENT_ROOM_SC_LO) / 50 for k in range(51)]
    assert all(b >= a for a, b in zip(map(w, grid), map(w, grid[1:])))
    for sc in (0.0, 0.03, DEVELOPMENT_ROOM_SC_LO, DEVELOPMENT_ROOM_SC_HI, 0.2, 0.6, 1.0):
        assert w(sc) == _old_step(sc)


def test_surplus_is_continuous_across_the_old_switch(monkeypatch):
    # The fixture does exercise the cliff: the old step moves his surplus by more than $1M between 77 and 78 PA
    # (stat confidence 0.0997 -> 0.1015).
    assert pv.stat_confidence(77, 0.0) < DEVELOPMENT_ROOM_SC < pv.stat_confidence(78, 0.0)
    jump = _surplus(78, _old_step, monkeypatch) - _surplus(77, _old_step, monkeypatch)
    assert abs(jump) > 1_000_000
    # With the ramp no one-PA step across the window (51-110 PA: stat confidence 0.056-0.164) moves surplus by more
    # than 5 % of that jump. (Outside it the fixture has two steps that are not this switch: stat confidence entering
    # at 50 PA, and the arbitration grade's integer rounding at 113 PA.)
    path = [_surplus(pa) for pa in range(51, 111)]
    assert max(abs(b - a) for a, b in zip(path, path[1:])) < 0.05 * abs(jump)


def test_outside_the_window_surplus_equals_the_old_step(monkeypatch):
    for pa in (0, 30, 50, 120, 200, 400):
        sc = pv.stat_confidence(pa, 0.0)
        assert not DEVELOPMENT_ROOM_SC_LO < sc < DEVELOPMENT_ROOM_SC_HI
        old = pv.compute_player_value(career_pa=pa, **FIXTURE)
        monkeypatch.setattr(pv, "development_room_weight", _old_step)
        ref = pv.compute_player_value(career_pa=pa, **FIXTURE)
        monkeypatch.undo()
        assert old["surplus"] == ref["surplus"] and old["path"] == ref["path"]


def test_inside_the_window_surplus_lies_between_the_two_sides(monkeypatch):
    for pa in range(60, 105, 4):
        on = _surplus(pa, lambda sc: 1.0, monkeypatch)
        off = _surplus(pa, lambda sc: 0.0, monkeypatch)
        new = _surplus(pa)
        assert min(on, off) - 1 <= new <= max(on, off) + 1
