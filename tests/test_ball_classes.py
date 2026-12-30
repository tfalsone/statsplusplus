"""tests/test_ball_classes.py: the six classes of a batted ball (#145 Statcast page). Pure; no database."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from statsplusplus import ball_classes as bc  # noqa: E402


@pytest.mark.parametrize("ev, la, want", [
    (98, 26, "barrel"), (98, 30, "barrel"), (100, 28, "barrel"), (116, 8, "barrel"), (116, 50, "barrel"), (105, 37, "barrel"),
    (97, 28, "solid"), (98, 24, "solid"), (110, 50, "solid"), (95.1, 28, "solid"),
    (80, 25, "flare"), (85, 30, "flare"), (85, 5, "flare"), (95, 14, "flare"), (75, 12, "flare"),
    (80, -20, "topped"), (90, -1, "topped"), (70, 3, "topped"),
    (90, 60, "under"), (80, 45, "under"), (75, 41, "under"),
    (59.9, 25, "weak"), (40, -60, "weak"), (50, 80, "weak"),
])
def test_known_balls(ev, la, want):
    assert bc.classify(ev, la) == want


def test_the_barrel_window_widens_with_speed():
    widths = []
    for ev in (98, 102, 106, 110, 116):
        las = [a for a in range(-90, 91) if bc.classify(ev, a) == "barrel"]
        widths.append(max(las) - min(las))
    assert widths == sorted(widths) and widths[0] == 4 and widths[-1] == 42      # 26 to 30 at 98 mph, 8 to 50 at 116


def test_just_under_the_barrel_speed_is_solid_not_a_barrel():
    assert bc.classify(97.9, 28) == "solid" and bc.classify(98.0, 28) == "barrel"


def test_every_point_has_one_class_and_the_table_is_complete():
    seen = {bc.classify(ev, la) for ev in range(0, 125) for la in range(-90, 91)}
    assert seen == set(bc.KEYS) and len(bc.CLASSES) == 6 and len(set(bc.KEYS)) == 6
    assert [bc.INDEX[k] for k in bc.KEYS] == list(range(6))


def test_the_region_columns_cover_the_plane_with_runs_of_class_indexes():
    cols = bc.region_columns()
    assert len(cols) == 48 and cols[0][0] == 0.0 and cols[-1][0] == 117.5
    seen = set()
    for ev, runs in cols:
        assert runs[0][0] == -90 and [r[0] for r in runs] == sorted(r[0] for r in runs)
        assert all(a[1] != b[1] for a, b in zip(runs, runs[1:])), "adjacent runs of one class are merged"
        seen |= {r[1] for r in runs}
    assert seen == set(range(6))
    # a cell's class is the class of its centre: the column at 100 mph holds the barrel at 28 degrees
    col = next(runs for ev, runs in cols if ev == 100.0)
    at28 = [k for la, k in col if la <= 28][-1]
    assert at28 == bc.INDEX["barrel"]


def test_the_region_columns_are_the_same_every_time():
    assert bc.region_columns() == bc.region_columns()


def test_the_constants_are_named_and_the_flag_is_above_the_measured_share():
    assert bc.BARREL_MIN_EV == 98.0 and bc.WEAK_BELOW_EV == 60.0 and 0.10 < bc.BARREL_SHARE_FLAG < 0.5
