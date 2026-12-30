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


@pytest.mark.parametrize("ev, la, want", [
    # the barrel's speed edge: 98 is in, just under is solid (it would be a barrel 3 mph faster) and never anything lower while in the slack
    (97.99, 28, "solid"), (98.0, 28, "barrel"),
    # the window at 98 mph is 26 to 30 degrees, inclusive; a hair outside is solid
    (98, 25.99, "solid"), (98, 26.0, "barrel"), (98, 30.0, "barrel"), (98, 30.01, "solid"),
    # the window's upper edge rises 10/9 of a degree per mph: exactly 40 degrees at 107 mph, 50 (the cap) at 116
    (107.0, 40.0, "barrel"), (107.0, 40.01, "solid"), (116.0, 50.0, "barrel"), (116.0, 50.01, "solid"), (130.0, 50.0, "barrel"),
    # the lower edge falls 1 degree per mph: 8 (the cap) at 116
    (116.0, 8.0, "barrel"), (116.0, 7.99, "solid"), (107.0, 17.0, "barrel"), (107.0, 16.99, "solid"),
    # weak is under 60 mph at any angle and 60.0 is not weak
    (59.99, 25, "weak"), (60.0, 25, "flare"), (60.0, -20, "topped"), (60.0, 60, "under"),
    # the angle edges: 0 degrees is not topped for a hard ball; -0.1 is; 10 and 40 are flares; 40.1 is under
    (80, 0.0, "flare"), (80, -0.1, "topped"), (70, 0.0, "topped"), (75.0, 0.0, "flare"), (74.99, 0.0, "topped"),
    (80, 9.99, "flare"), (70, 9.99, "topped"), (70, 10.0, "flare"), (80, 15.0, "flare"), (80, 40.0, "flare"), (80, 40.1, "under"),
])
def test_balls_on_the_edges(ev, la, want):
    assert bc.classify(ev, la) == want


def test_the_barrel_window_widens_with_speed():
    widths = []
    for ev in (98, 102, 106, 110, 116):
        las = [a for a in range(-90, 91) if bc.classify(ev, a) == "barrel"]
        widths.append(max(las) - min(las))
    assert widths == sorted(widths) and widths[0] == 4 and widths[-1] == 42      # 26 to 30 at 98 mph, 8 to 50 at 116
    at_100 = [a for a in range(-90, 91) if bc.classify(100, a) == "barrel"]
    assert (min(at_100), max(at_100), len(at_100)) == (24, 32, 9)                 # 26 - 2 to 30 + 2.2, whole degrees


def test_every_ball_under_60_mph_is_weak_and_none_above_a_barrel_speed_is_weak_or_topped_inside_the_window():
    assert {bc.classify(ev / 2, la) for ev in range(0, 119) for la in range(-90, 91)} == {"weak"}
    assert all(bc.classify(ev, la) != "weak" for ev in range(60, 125) for la in range(-90, 91))
    assert all(bc.classify(ev, 28) in ("barrel", "solid") for ev in range(95, 125))


def test_the_table_has_six_distinct_classes_each_reachable_and_the_index_follows_the_order():
    reached = {bc.classify(ev, la) for ev in range(0, 125) for la in range(-90, 91)}
    assert reached == set(bc.KEYS) and len(bc.CLASSES) == 6 and len(set(bc.KEYS)) == 6
    assert [bc.INDEX[k] for k in bc.KEYS] == list(range(6)) and bc.class_index(100, 28) == 0 and bc.class_index(50, 0) == 5


def test_the_precedence_is_barrel_then_solid_then_weak_then_under_then_burner_then_flare_then_topped():
    # one ball per rung, each of which would also fit a later rung
    assert bc.classify(100, 28) == "barrel"            # also a flare by angle
    assert bc.classify(96, 28) == "solid"              # also a flare
    assert bc.classify(59, 32) == "weak"               # too slow even for the solid slack, whatever the angle
    assert bc.classify(55, 28) == "weak"               # also a flare by angle
    assert bc.classify(90, 41) == "under"
    assert bc.classify(90, 5) == "flare"               # a burner, not topped
    assert bc.classify(70, 5) == "topped"              # soft at the same angle


def test_the_region_columns_cover_the_plane_with_runs_of_class_indexes():
    cols = bc.region_columns()
    assert len(cols) == 48 and cols[0][0] == 0.0 and cols[-1][0] == 117.5
    seen = set()
    for ev, runs in cols:
        assert runs[0][0] == -90 and [r[0] for r in runs] == sorted(r[0] for r in runs)
        assert all(a[1] != b[1] for a, b in zip(runs, runs[1:])), "adjacent runs of one class are merged"
        seen |= {r[1] for r in runs}
    assert seen == set(range(6))


def test_a_painted_cell_is_the_class_of_its_centre_and_an_edge_is_never_more_than_half_a_cell_from_the_true_one():
    cols = {ev: runs for ev, runs in bc.region_columns()}

    def painted(ev: float, la: float) -> int:
        runs = cols[(ev // bc.EV_STEP) * bc.EV_STEP]
        return [k for start, k in runs if start <= la][-1]
    wrong = total = 0
    for ev10 in range(0, 1200, 7):                              # a coarse sweep of speeds, 0.7 mph apart
        for la10 in range(-900, 900, 13):
            ev, la = ev10 / 10, la10 / 10
            total += 1
            if painted(ev, la) != bc.class_index(ev, la):
                wrong += 1
                # a ball painted wrongly has the true class within half a cell of it
                near = {bc.class_index(ev + de, la + dl) for de in (-bc.EV_STEP / 2, 0, bc.EV_STEP / 2) for dl in (-bc.LA_STEP / 2, 0, bc.LA_STEP / 2)}
                assert painted(ev, la) in near, (ev, la)
    assert 0 < wrong < 0.03 * total, (wrong, total)              # the grid is a close drawing of the table: a few percent of points at most, and not exact


def test_the_region_columns_are_the_same_every_time():
    assert bc.region_columns() == bc.region_columns()


def test_the_constants_are_named_and_the_flag_is_above_the_measured_share():
    assert bc.BARREL_MIN_EV == 98.0 and bc.WEAK_BELOW_EV == 60.0 and 0.10 < bc.BARREL_SHARE_FLAG < 0.5
    assert bc.BURNER_LA == (0.0, bc.FLARE_LA[0]), "a burner takes the angles under the flare range: the two constants meet"
