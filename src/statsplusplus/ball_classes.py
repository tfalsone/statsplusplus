"""The six classes of a batted ball, from exit velocity and launch angle (#145 Statcast page).

One table (``CLASSES``) names the classes, gives their palette key and plain words; ``classify`` puts a ball in one class from fixed
regions (every number is a named constant below). Pure: no database, files or global state. Display only; nothing here feeds FV,
composite or surplus. A ball's class is computed on demand and never stored.

The regions are Baseball Savant's six classes as described by the owner: Barrel (98 mph and up in a narrow window of angles that widens
with speed), Solid contact (just outside a barrel), Flares and burners (soft flies that drop in and hard grounders that get through),
Topped (into the ground), Under (popped up or lifted too high) and Weak (soft at any angle). The order of the tests in ``classify`` is
the precedence, which settles the places where the owner's ranges overlap (a hard ball from 0 to 15 degrees is a burner; a soft one
under 10 degrees is topped).

How the numbers relate to OOTP's exit-velocity scale. They are MLB's, kept fixed on purpose: not fitted to make any share look right.
Measured on one league's regular season (137,644 batted balls; ``scripts/research/class_shares.py``): the median is 87.8 mph, the 10th
percentile 60.2, the 90th 107.2; 28.5% of balls are 95 mph or more (MLB's hard-hit rate is about 38%) and 23.7% are 98 or more. So the
scale is close to MLB's and a little lower at the hard end. The league's own result by angle crosses the average ball at 0 degrees
(topped below) and at 42 degrees (under above), and the 10th-percentile speed is 60.2 mph (weak below): within two degrees and a
fifth of a mph of the constants here, which is why they stay MLB's. The barrel window catches 10.8% of that league's balls; a league
whose barrel share came out above ``BARREL_SHARE_FLAG`` should have its cutoff looked at by the owner, not tuned here.
"""

from __future__ import annotations

from typing import Optional

# key, plain name, one plain line (the class key's tooltip). The palette is in web/static/statcast.css under the same keys.
CLASSES: tuple[tuple[str, str, str], ...] = (
    ("barrel", "Barrel", "Hit hard at the best angle: the most damage"),
    ("solid", "Solid contact", "Almost a barrel: a little short in speed or angle"),
    ("flare", "Flares and burners", "Soft flies that drop in and hard grounders that get through"),
    ("topped", "Topped", "Hit into the ground"),
    ("under", "Under", "Popped up or lifted too high"),
    ("weak", "Weak", "Soft contact at any angle"),
)
KEYS: tuple[str, ...] = tuple(c[0] for c in CLASSES)
INDEX: dict[str, int] = {k: i for i, k in enumerate(KEYS)}

# ---------------------------------------------------------------- the constants (speeds in mph, angles in degrees)
BARREL_MIN_EV = 98.0
BARREL_LA_AT_MIN = (26.0, 30.0)          # the barrel's angle window at BARREL_MIN_EV
BARREL_WIDEN_LOW = 1.0                   # the window's lower edge falls this many degrees per mph above BARREL_MIN_EV ...
BARREL_WIDEN_HIGH = 20.0 / 18.0          # ... and its upper edge rises this many: 8 to 50 degrees at 116 mph
BARREL_LA_LIMIT = (8.0, 50.0)            # the window never goes past these
SOLID_EV_SLACK = 3.0                     # solid contact: a barrel if the ball were this many mph faster ...
SOLID_LA_SLACK = 4.0                     # ... and this many degrees outside the window on either side
WEAK_BELOW_EV = 60.0                     # under this speed a ball is weak at any angle (the league's 10th percentile is about 60)
UNDER_ABOVE_LA = 40.0                    # above this angle, and not solid or a barrel, it is under
BURNER_LA = (0.0, 15.0)                  # a hard ball in this range of angles is a burner ...
BURNER_MIN_EV = 75.0                     # ... hard meaning at least this fast
FLARE_LA = (10.0, 40.0)                  # any other ball in this range of angles (not weak) is a flare
BARREL_SHARE_FLAG = 0.15                 # a league barrel share above this goes to the owner for a calibrated cutoff

EV_STEP = 2.5                            # the region grid sent to the page: columns of this many mph ...
LA_STEP = 3.0                            # ... and rows of this many degrees (the class of each cell's centre)


def _barrel_window(ev: float) -> Optional[tuple[float, float]]:
    if ev < BARREL_MIN_EV:
        return None
    d = ev - BARREL_MIN_EV
    return (max(BARREL_LA_AT_MIN[0] - d * BARREL_WIDEN_LOW, BARREL_LA_LIMIT[0]),
            min(BARREL_LA_AT_MIN[1] + d * BARREL_WIDEN_HIGH, BARREL_LA_LIMIT[1]))


def classify(ev: float, la: float) -> str:
    """The class key of a ball. The order of the tests is the precedence."""
    w = _barrel_window(ev)
    if w is not None and w[0] <= la <= w[1]:
        return "barrel"
    w2 = _barrel_window(ev + SOLID_EV_SLACK)          # the window at a speed a little higher, widened a little
    if w2 is not None and w2[0] - SOLID_LA_SLACK <= la <= w2[1] + SOLID_LA_SLACK:
        return "solid"
    if ev < WEAK_BELOW_EV:
        return "weak"
    if la > UNDER_ABOVE_LA:
        return "under"
    if BURNER_LA[0] <= la < BURNER_LA[1] and ev >= BURNER_MIN_EV:
        return "flare"
    if FLARE_LA[0] <= la <= FLARE_LA[1]:
        return "flare"
    return "topped"


def class_index(ev: float, la: float) -> int:
    return INDEX[classify(ev, la)]


def region_columns() -> list[list[object]]:
    """The class regions as columns for the page to paint: ``[ev_low, [[la_low, class_index], ...]]`` for each ``EV_STEP`` of exit velocity
    from 0 to 120 mph, the angles from -90 to 90 in runs of equal class (a run ends where the next begins and the last at 90). The same for
    every league: the regions are fixed."""
    out: list[list[object]] = []
    n_ev, n_la = int(120 / EV_STEP), int(180 / LA_STEP)
    for i in range(n_ev):
        ev = i * EV_STEP
        runs: list[list[float]] = []
        for j in range(n_la):
            la = -90.0 + j * LA_STEP
            k = class_index(ev + EV_STEP / 2, la + LA_STEP / 2)
            if not runs or runs[-1][1] != k:
                runs.append([la, k])
        out.append([ev, [[int(r[0]), int(r[1])] for r in runs]])
    return out
