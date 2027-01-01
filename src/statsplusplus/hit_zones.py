"""Where a batted ball went: the zone field of the Statcast tab (#145). Pure: no database, files or global state. Display only;
nothing here feeds FV, composite or surplus.

The source is the ``hit_loc`` column of ``plate_appearances``: an integer index over the game's own list of location squares, in the
game's own order. It is not a coordinate, and ``hit_xy`` is not a location at all (docs/client_reference.md, "Hit location"). The
table below is derived from the game's own spray charts and team fielding totals. It places a code in a drawn cell: one of 24
outfield depth cells (six lateral blocks by four ordered depth rings), two down-the-line cells, eight home-run wedges beyond the
fence, four infield fielder lanes and two side cells for balls through or over the infield. A code that is in no cell (near the
plate, pop-ups, wall balls, foul flies and a few unexplained codes) is not drawn and is in no share.

Left and right are as seen from behind home plate facing the outfield, so the left side is the third-base side. Depth is an order
(ring 1 shallow to ring 4 deep), never a distance in feet.

Each cell's share is taken over its own group: the outfield cells over the outfield balls, the infield cells over the infield balls,
the wedges over the home runs. A share is compared with the league's share at the same matchup. To keep a handful of balls from
painting a saturated colour, the share shown is blended toward the league's by ``n / (n + FADE_K)``, ``n`` being the balls the share
is taken over; the real counts are always kept beside it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any, Optional

FADE_K = 40                    # the share shown is blended toward the league's by n / (n + FADE_K); one number, used everywhere
DEPTH_STEPS = (1, 2, 3, 4)     # shallow to deep
BLOCKS = 6                     # lateral outfield blocks, left to right
WEDGES = 8                     # home-run wedges, left to right

# group names (a cell's share is taken over its group)
OUTFIELD, INFIELD, HOMERS = "of", "inf", "hr"
GROUPS = (OUTFIELD, INFIELD, HOMERS)

# {block: {depth ring: codes}}, left to right and shallow to deep.
_BLOCK_CODES: dict[int, dict[int, tuple[int, ...]]] = {
    0: {1: (55, 56), 2: (53, 51), 3: (48,), 4: (49,)},
    1: {1: (46,), 2: (45,), 3: (44,), 4: (47,)},
    2: {1: (63,), 2: (62,), 3: (61,), 4: (64,)},
    3: {1: (67,), 2: (66,), 3: (65,), 4: (68,)},
    4: {1: (59,), 2: (58,), 3: (57,), 4: (60,)},
    5: {1: (76, 77), 2: (74, 72), 3: (69,), 4: (70,)},
}
_LINE_CODES = {"L": (35,), "R": (19,)}                                   # down the left and right lines
_WEDGE_FIRST_CODE = 98                                                   # codes 98..105, left to right
_LANE_CODES = {"3B": (29, 31, 36), "SS": (38, 40, 42, 43), "2B": (22, 24, 26, 27), "1B": (15, 20)}     # left to right
# Through the infield, left and right half: ground balls that got through are scored at the infield square they went through. Codes 28 and 12
# (a mirror pair, mostly high-arc fly balls) sit in the same two blocks of the list, but where they land could not be told from the evidence
# (no side lean, no fielder), so they are left undrawn like the other codes that could not be placed.
_SIDE_CODES = {"L": (30, 32, 39, 41), "R": (13, 14, 16, 23, 25)}
LANES = tuple(_LANE_CODES)
SIDES = tuple(_SIDE_CODES)


def of_key(block: int, step: int) -> str:
    return f"of:{block}:{step}"


def _build() -> tuple[dict[int, str], dict[str, str]]:
    code_cell: dict[int, str] = {}
    group: dict[str, str] = {}

    def put(codes: Iterable[int], key: str, grp: str) -> None:
        group[key] = grp
        for c in codes:
            if c in code_cell:
                raise ValueError(f"code {c} is in two cells")
            code_cell[c] = key

    for block, steps in _BLOCK_CODES.items():
        for step, codes in steps.items():
            put(codes, of_key(block, step), OUTFIELD)
    for side, codes in _LINE_CODES.items():
        put(codes, f"line:{side}", OUTFIELD)
    for i in range(WEDGES):
        put((_WEDGE_FIRST_CODE + i,), f"wedge:{i}", HOMERS)
    for lane, codes in _LANE_CODES.items():
        put(codes, f"lane:{lane}", INFIELD)
    for side, codes in _SIDE_CODES.items():
        put(codes, f"side:{side}", INFIELD)
    return code_cell, group


CODE_CELL, CELL_GROUP = _build()
CELLS: tuple[str, ...] = tuple(CELL_GROUP)               # every drawn cell, in a fixed order
CELL_INDEX: dict[int, int] = {c: CELLS.index(k) for c, k in CODE_CELL.items()}      # code -> position in CELLS, for counting into a list
# ratings.bats holds these letters in every league checked (R, L, S for a switch hitter); ratings.throws holds R or L
BATS_CODES = ("L", "R", "S")


def cell_of(code: Optional[int]) -> Optional[str]:
    """The drawn cell of a ``hit_loc`` code, or None when the code is not drawn (or missing)."""
    return CODE_CELL.get(code) if code is not None else None


def cell_counts(codes: Iterable[Optional[int]]) -> Counter[str]:
    """How many balls are in each drawn cell; a code that is not drawn is not counted anywhere."""
    out: Counter[str] = Counter()
    for c in codes:
        k = cell_of(c)
        if k is not None:
            out[k] += 1
    return out


def group_totals(counts: Mapping[str, int]) -> dict[str, int]:
    """The balls in each group (outfield, infield, home runs): the denominators of the shares."""
    out = dict.fromkeys(GROUPS, 0)
    for k, n in counts.items():
        out[CELL_GROUP[k]] += n
    return out


def fade_weight(n: int) -> float:
    """How much of his own share is kept: ``n / (n + FADE_K)``; 0 with no balls."""
    return n / (n + FADE_K) if n > 0 else 0.0


def shown_share(count: int, n: int, league_share: float) -> float:
    """His share blended toward the league's: ``w * share + (1 - w) * league`` with ``w = n / (n + FADE_K)``. No balls: the league's."""
    if n <= 0:
        return league_share
    w = fade_weight(n)
    return w * (count / n) + (1 - w) * league_share


# (gap in share that paints the strongest colour, gap inside which a cell stays unfilled), by kind of cell
_TONE = {"of": (0.06, 0.01), "line": (0.05, 0.02), "wedge": (0.12, 0.02), "lane": (0.20, 0.02), "side": (0.20, 0.02)}


def _kind(key: str) -> str:
    return key.split(":", 1)[0]


def tone(key: str, gap: float) -> float:
    """The colour of a cell from the gap between the share shown and the league's: 0 inside the unfilled band, else -1..1 by the size of
    the gap (positive = a bigger share than the league, negative = smaller). The band is two points (one for a depth cell)."""
    cap, floor = _TONE[_kind(key)]
    if abs(gap) < floor - 1e-12:
        return 0.0
    return max(-1.0, min(1.0, gap / cap))


def zone_field(counts: Mapping[str, int], league: Mapping[str, int]) -> dict[str, Any]:
    """One field: every drawn cell with his real count, the balls its share is taken over, his share, the league's, the share shown
    (faded toward the league's) and the colour tone. ``counts`` and ``league`` are ``cell_counts`` results. A cell with no balls still
    appears (always drawn); a league with no balls in a group has share 0 there."""
    mine, theirs = group_totals(counts), group_totals(league)
    cells: dict[str, dict[str, Any]] = {}
    for key in CELLS:
        g = CELL_GROUP[key]
        n, den = int(counts.get(key, 0)), mine[g]
        lg = league.get(key, 0) / theirs[g] if theirs[g] else 0.0
        shown = shown_share(n, den, lg)
        cells[key] = {"n": n, "den": den, "share": round(n / den, 4) if den else 0.0, "league": round(lg, 4),
                      "shown": round(shown, 4), "tone": round(tone(key, shown - lg), 3)}
    return {"balls": sum(mine.values()), "groups": mine, "cells": cells}


def block_of(key: str) -> Optional[int]:
    """The lateral block (0..5, left to right) of an outfield depth cell, else None."""
    parts = key.split(":")
    return int(parts[1]) if parts[0] == "of" else None


def batter_side(bats: Optional[str], throws: Optional[str]) -> Optional[str]:
    """The side a batter hit from against a pitcher's hand: 'L' or 'R'; a switch hitter bats opposite the pitcher. None when unknown."""
    if bats in ("L", "R"):
        return bats
    if bats == "S" and throws in ("L", "R"):
        return "R" if throws == "L" else "L"
    return None
