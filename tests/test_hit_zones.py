"""tests/test_hit_zones.py: the zone field's code table, counts, shares and fade (#145). Pure module, hand-computed values."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from statsplusplus import hit_zones as hz  # noqa: E402


def test_the_table_has_the_documented_cells():
    assert len(hz.CELLS) == 24 + 2 + 8 + 4 + 2 == 40
    assert sum(hz.CELL_GROUP[k] == hz.OUTFIELD for k in hz.CELLS) == 26
    assert sum(hz.CELL_GROUP[k] == hz.INFIELD for k in hz.CELLS) == 6
    assert sum(hz.CELL_GROUP[k] == hz.HOMERS for k in hz.CELLS) == 8


def test_every_code_has_exactly_one_cell_or_is_undrawn():
    assert len(hz.CODE_CELL) == len(set(hz.CODE_CELL))
    assert len(hz.CODE_CELL) == 28 + 2 + 8 + 13 + 9         # outfield blocks, lines, wedges, lanes, side cells (12 and 28 undrawn)
    # every cell owns at least one code
    assert set(hz.CODE_CELL.values()) == set(hz.CELLS)
    # the codes the decode leaves out are in no cell: near the plate and pop-ups, code 87, the wall, the foul flies
    for code in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 17, 18, 21, 33, 34, 37, 50, 52, 71, 73, 79, 80, 84, 85, 87, 12, 28, 0, 106):
        assert hz.cell_of(code) is None, code
    assert hz.cell_of(None) is None


def test_the_documented_decode_of_the_codes():
    """The decode the field rests on (docs/client_reference.md, "Hit location"): a regression guard, not a derivation."""
    assert [hz.CODE_CELL[98 + i] for i in range(8)] == [f"wedge:{i}" for i in range(8)], "eight home-run wedges, left to right"
    assert hz.cell_of(105) == "wedge:7" and hz.cell_of(106) is None and hz.cell_of(97) is None
    # the four centre blocks, shallowest to deepest
    assert [hz.cell_of(c) for c in (63, 62, 61, 64)] == [f"of:2:{s}" for s in (1, 2, 3, 4)]
    assert [hz.cell_of(c) for c in (67, 66, 65, 68)] == [f"of:3:{s}" for s in (1, 2, 3, 4)]
    assert [hz.cell_of(c) for c in (46, 45, 44, 47)] == [f"of:1:{s}" for s in (1, 2, 3, 4)]
    assert [hz.cell_of(c) for c in (59, 58, 57, 60)] == [f"of:4:{s}" for s in (1, 2, 3, 4)]
    assert hz.cell_of(55) == hz.cell_of(56) == "of:0:1" and hz.cell_of(49) == "of:0:4"
    assert hz.cell_of(76) == hz.cell_of(77) == "of:5:1" and hz.cell_of(70) == "of:5:4"
    assert hz.cell_of(35) == "line:L" and hz.cell_of(19) == "line:R"
    assert [hz.cell_of(c) for c in (29, 31, 36)] == ["lane:3B"] * 3
    assert [hz.cell_of(c) for c in (38, 40, 42, 43)] == ["lane:SS"] * 4
    assert [hz.cell_of(c) for c in (22, 24, 26, 27)] == ["lane:2B"] * 4
    assert [hz.cell_of(c) for c in (15, 20)] == ["lane:1B"] * 2
    assert {hz.cell_of(c) for c in (30, 32, 39, 41)} == {"side:L"} and {hz.cell_of(c) for c in (13, 14, 16, 23, 25)} == {"side:R"}
    assert hz.cell_of(12) is None and hz.cell_of(28) is None, "the mirror pair whose landing could not be told is not drawn"


def test_the_table_mirrors_left_and_right():
    """The game's list is built from mirrored blocks: a left block's code plus the offset (13, 4 or 21) is the same depth ring of its
    mirror block on the right; the infield's 1B and 2B codes mirror the 3B and SS codes by 16."""
    for left, right, off in ((1, 4, 13), (2, 3, 4), (0, 5, 21)):
        for code, key in hz.CODE_CELL.items():
            if hz.block_of(key) == left:
                step = int(key.split(":")[2])
                assert hz.cell_of(code + off) == hz.of_key(right, step), (code, off)
    assert [hz.cell_of(c + 16) for c in (15, 20)] == ["lane:3B", "lane:3B"]          # 1B 15, 20 mirror 3B 31, 36
    assert [hz.cell_of(c + 16) for c in (22, 27)] == ["lane:SS", "lane:SS"]          # 2B 22, 27 mirror SS 38, 43
    assert hz.cell_of(14 + 16) == "side:L" and hz.cell_of(25 + 16) == "side:L"           # the right side cells mirror the left ones


def test_cell_counts_counts_drawn_codes_only():
    codes = [46, 46, 47, 63, 98, 99, 99, 29, 31, 30, 87, 5, 1, 12, 28, None]
    c = hz.cell_counts(codes)
    assert dict(c) == {"of:1:1": 2, "of:1:4": 1, "of:2:1": 1, "wedge:0": 1, "wedge:1": 2, "lane:3B": 2, "side:L": 1}
    assert hz.group_totals(c) == {"of": 4, "inf": 3, "hr": 3}
    assert hz.cell_counts([]) == {}


def test_fade_is_n_over_n_plus_forty():
    assert hz.FADE_K == 40
    assert hz.fade_weight(0) == 0.0 and hz.fade_weight(40) == 0.5 and hz.fade_weight(160) == pytest.approx(0.8)
    # 4 balls, 2 in the cell (share .5), league .25: w = 4/44; shown = 4/44 * .5 + 40/44 * .25
    assert hz.shown_share(2, 4, 0.25) == pytest.approx(0.272727, abs=1e-6)
    assert hz.shown_share(0, 0, 0.3) == 0.3, "no balls: the league's share, so nothing is painted"
    # a large sample keeps nearly all of his own share
    assert hz.shown_share(300, 1000, 0.1) == pytest.approx(0.3 * 1000 / 1040 + 0.1 * 40 / 1040)


def test_tone_bands_and_scale():
    assert hz.tone("of:2:2", 0.0099) == 0.0 and hz.tone("of:2:2", -0.0099) == 0.0, "a depth cell is unfilled inside one point"
    assert hz.tone("of:2:2", 0.03) == pytest.approx(0.5) and hz.tone("of:2:2", -0.12) == -1.0
    assert hz.tone("lane:SS", 0.019) == 0.0 and hz.tone("lane:SS", 0.10) == pytest.approx(0.5), "elsewhere the band is two points"
    assert hz.tone("wedge:3", 0.06) == pytest.approx(0.5) and hz.tone("line:L", -0.025) == pytest.approx(-0.5)


def test_zone_field_end_to_end_with_hand_computed_values():
    mine = hz.cell_counts([46, 46, 47, 63, 98, 99, 99, 29, 31, 30])
    lg = hz.cell_counts([46] * 10 + [47] * 10 + [63] * 20 + [98] * 5 + [99] * 5 + [29] * 6 + [30] * 4)
    f = hz.zone_field(mine, lg)
    assert f["balls"] == 10 and f["groups"] == {"of": 4, "inf": 3, "hr": 3}
    assert len(f["cells"]) == len(hz.CELLS), "every cell always draws"
    c = f["cells"]["of:1:1"]                      # 2 of 4 outfield balls; league 10 of 40
    assert (c["n"], c["den"], c["share"], c["league"]) == (2, 4, 0.5, 0.25)
    assert c["shown"] == pytest.approx(0.2727, abs=1e-4) and c["tone"] == pytest.approx(0.379, abs=1e-3)
    w = f["cells"]["wedge:1"]                     # 2 of 3 homers; league 5 of 10; w = 3/43
    assert w["shown"] == pytest.approx(3 / 43 * (2 / 3) + 40 / 43 * 0.5, abs=1e-4)
    empty = f["cells"]["lane:1B"]
    assert (empty["n"], empty["share"], empty["league"]) == (0, 0.0, 0.0) and empty["tone"] == 0.0


def test_a_field_with_no_balls_draws_every_cell_neutral():
    f = hz.zone_field({}, hz.cell_counts([46, 98, 29]))
    assert f["balls"] == 0 and len(f["cells"]) == len(hz.CELLS)
    assert all(c["tone"] == 0.0 and c["n"] == 0 for c in f["cells"].values()), "no balls: shown = league, so no colour"
    assert hz.zone_field({}, {})["balls"] == 0


def test_a_few_balls_cannot_paint_a_saturated_colour():
    """Two balls in one depth cell of 2 outfield balls against a league share of 5%: raw gap .95, faded gap .95 * 2/42 = .045."""
    lg = hz.cell_counts([46] * 5 + [63] * 95)
    f = hz.zone_field(hz.cell_counts([46, 46]), lg)
    assert f["cells"]["of:1:1"]["tone"] == pytest.approx(0.95 * 2 / 42 / 0.06, abs=1e-3) and f["cells"]["of:1:1"]["tone"] < 1


def test_batter_side_is_the_opposite_of_the_pitcher_for_a_switch_hitter():
    assert hz.batter_side("R", "L") == "R" and hz.batter_side("L", "R") == "L"
    assert hz.batter_side("S", "R") == "L" and hz.batter_side("S", "L") == "R"
    assert hz.batter_side("S", None) is None and hz.batter_side(None, "R") is None and hz.batter_side("X", "R") is None
