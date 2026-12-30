"""The six classes of a batted ball, from exit velocity and launch angle (#145 Statcast page).

One table (``CLASSES``) names the classes and gives their plain words; ``classify`` puts a ball in one class from fixed regions (every
number is a named constant below). Pure: no database, files or global state. Display only; nothing here feeds FV, composite or surplus.
A ball's class is computed on demand and never stored.

The regions are Baseball Savant's six classes as the owner described them: Barrel (98 mph and up in a narrow window of angles that widens
with speed), Solid contact (just outside a barrel), Flares and burners (soft flies that drop in and hard grounders that get through),
Topped (into the ground), Under (popped up or lifted too high) and Weak (soft at any angle). The order of the tests in ``classify`` is the
precedence, which settles the places where the owner's ranges overlap or leave a gap:

* A hard ball (``BURNER_MIN_EV`` and up) from 0 to 10 degrees is a burner and a soft one is topped. The owner's "topped: below 0 to 10"
  and "burners: 0 to 15" overlap there; in the data a ball at 0 to 10 degrees and 80+ mph pays .28 to .78 wOBA, so most of the band is not topped.
* Flares and burners run 10 to 40 degrees (``FLARE_LA``), not the owner's "20 to 40 at softer speeds": the owner's ranges leave 10 to
  20 degrees to no class, and the league's own result by angle is under the average ball there, so those balls are flares and are not
  reclassified as topped. This is a deliberate widening, flagged for the owner.

The colours are the page's, not this module's: the six class colours live with the Statcast tab's stylesheet; the ribbon's barrel strip uses
the Barrel colour, the token ``--bbc-class-barrel`` in ``web/static/batted_balls.css`` (the one place its value is written).

How the numbers relate to OOTP's exit-velocity scale. They are MLB's, kept fixed on purpose: not fitted to make any share look right.
Measured on one league's regular season (137,644 batted balls; ``scripts/research/class_shares.py``): the median is 87.8 mph, the 10th
percentile 60.2, the 90th 107.2; 28.5% of balls are 95 mph or more (MLB's hard-hit rate is about 38%) and 23.7% are 98 or more. So the
scale is close to MLB's and a little lower at the hard end. The league's own result by angle crosses the average ball at 0 degrees
(topped below) and at 42 degrees (under above), and the 10th-percentile speed is 60.2 mph (weak below): within two degrees and a
fifth of a mph of the constants here, which is why they stay MLB's. The barrel window catches 10.8% of that league's balls; a league
whose barrel share came out above ``BARREL_SHARE_FLAG`` should have its cutoff looked at by the owner, not tuned here.

The painted regions (``region_columns``) are the class of each cell's centre, so a drawn colour edge can sit up to half a cell
(``EV_STEP`` / 2 = 1.25 mph, ``LA_STEP`` / 2 = 1.5 degrees) from the true edge in ``classify``. Counts, shares and tooltips use ``classify``
on the ball's exact values; a dot is drawn at the whole-number values the reply carries, so a dot within half a mph or half a degree of an edge can
sit on the neighbouring colour while its class (in its tooltip and the key) is the exact one.
"""

from __future__ import annotations

# key, plain name, one plain line (the class key's tooltip).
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
BARREL_LOW_PER_MPH = 1                   # the window's lower edge falls this many degrees per mph above BARREL_MIN_EV ...
BARREL_HIGH_NUM, BARREL_HIGH_DEN = 10, 9  # ... and its upper edge rises 10/9 of a degree per mph: 8 to 50 degrees at 116 mph
BARREL_LA_LIMIT = (8.0, 50.0)            # the window never goes past these
SOLID_EV_SLACK = 3.0                     # solid contact: a barrel if the ball were this many mph faster ...
SOLID_LA_SLACK = 4.0                     # ... and this many degrees outside the window on either side
WEAK_BELOW_EV = 60.0                     # under this speed a ball is weak at any angle (the league's 10th percentile is about 60)
UNDER_ABOVE_LA = 40.0                    # above this angle, and not solid or a barrel, it is under
BURNER_LA = (0.0, 10.0)                  # a hard ball in this range of angles is a burner ... (a soft one is topped)
BURNER_MIN_EV = 75.0                     # ... hard meaning at least this fast
FLARE_LA = (10.0, 40.0)                  # any other ball in this range of angles (not weak) is a flare; see the module docstring
BARREL_SHARE_FLAG = 0.15                 # a league barrel share above this goes to the owner for a calibrated cutoff

EV_STEP = 2.5                            # the region grid sent to the page: columns of this many mph ...
LA_STEP = 3.0                            # ... and rows of this many degrees (the class of each cell's centre)


def _in_barrel_window(ev: float, la: float, ev_slack: float = 0.0, la_slack: float = 0.0) -> bool:
    """Whether (ev + ev_slack, la) is in the barrel window widened by la_slack degrees each side. Integer-scaled (times 9) so a ball on an
    edge (107 mph and 40 degrees, 116 mph and 50) is decided exactly, not by a float that rounds either way."""
    e = ev + ev_slack
    if e < BARREL_MIN_EV:
        return False
    d = e - BARREL_MIN_EV
    lo = max(BARREL_LA_AT_MIN[0] - d * BARREL_LOW_PER_MPH, BARREL_LA_LIMIT[0]) - la_slack
    if la < lo:
        return False
    # la <= min(30 + d * 10 / 9, 50) + la_slack, multiplied through by 9 to keep the edge exact
    hi_scaled = min(9 * BARREL_LA_AT_MIN[1] + d * BARREL_HIGH_NUM, 9 * BARREL_LA_LIMIT[1]) + 9 * la_slack
    return 9 * la <= hi_scaled


def classify(ev: float, la: float) -> str:
    """The class key of a ball. The order of the tests is the precedence."""
    if _in_barrel_window(ev, la):
        return "barrel"
    if _in_barrel_window(ev, la, SOLID_EV_SLACK, SOLID_LA_SLACK):          # the window at a speed a little higher, widened a little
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
    every league: the regions are fixed. Each cell takes the class of its centre (see the module docstring for the offset that leaves)."""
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
