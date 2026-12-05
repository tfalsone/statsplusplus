"""Development paths: joint draws of yearly growth and revision shares, folded into per-path progress (pure; no I/O).

The one distribution engine of the pitcher-evaluation spec (step 3) and, in Phase 4, of hitters. It is generic in the
rating vector: a rating is a (current, potential) pair, and a "row" is one player-year's ``(growth, revision)`` shares of
each rating's own gap, ``(g_1, r_1, ..., g_k, r_k)``. Nothing here names a tool; a pitcher passes three ratings, a hitter
one bat unit (or four tools).

Model. Each year, each rating moves by shares of its remaining gap:

    cur' = cur + g * gap          pot' = pot + r * gap          gap' = gap * (1 + r - g)      (g <= 1 + r)

so after the last year ``cur_end = cur + gap0 * F`` and ``pot_end = pot + gap0 * R`` with

    F = sum_y g_y * prod_{j<y} (1 + r_j - g_j)        R = sum_y r_y * prod_{j<y} (1 + r_j - g_j)

``F`` and ``R`` depend only on the start age, the rows and the path, not on the player's ratings or gaps. They are built
once per start age (N paths, deterministic) and applied to any player: ``N * k`` multiply-adds, no per-year work.

Paths. In each year every row of the age's sample is drawn by the same number of paths (``N / rows``, so the draws'
means, spreads and correlations are exactly the sample's), and each year's paths are paired with the other years' by an
independent deterministic shuffle: years are independent (D4), the correlation between ratings lives inside each row, and
the result is reproducible.

Progress. ``peak_progress`` is ``F`` limited to [0, 1]: a path never ends below the current rating (a bad draw is a stall)
or above the original potential, which keeps the peak non-decreasing in every current and potential rating (the FV
invariants). Potential raises and declines beyond that are not modelled here; ``F`` and ``R`` are kept raw for the
shape work of Phase 4.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from functools import lru_cache
from typing import Mapping, Sequence

Row = tuple[float, ...]
N_PATHS = 512
RATING_MIN, RATING_MAX = 20.0, 80.0


@dataclass(frozen=True)
class PathTable:
    """The paths of one start age: raw ``F`` / ``R`` per path and rating, the bounded progress, and the draws."""

    start_age: int
    last_age: int
    k: int                                          # number of ratings
    growth: tuple[tuple[float, ...], ...]           # F per path, per rating (raw)
    revision: tuple[tuple[float, ...], ...]         # R per path, per rating (raw)
    progress: tuple[tuple[float, ...], ...]         # F limited to [0, 1], per path, per rating
    draws: tuple[tuple[Row, ...], ...]              # per year (start_age .. last_age), per path: the drawn row

    @property
    def n(self) -> int:
        return len(self.progress)

    @property
    def years(self) -> int:
        return len(self.draws)


def _seed(age: int, year: int) -> int:
    return 1_000_003 * age + 7_919 * year + 17


def _balanced_slots(m: int, n: int, seed: int) -> list[int]:
    """Row index drawn by each of ``n`` paths in one year: every one of the ``m`` rows exactly ``n / m`` times (the
    remainder spread over the first rows when ``m`` does not divide ``n``), in a deterministic shuffled order.

    Each year's rows are therefore balanced exactly, whatever the number of paths, and different years are paired
    independently (an own Fisher-Yates over ``random.Random(seed).random()``, so the order does not depend on the
    Python version's ``shuffle``).
    """
    slots = [i % m for i in range(n)]
    rng = random.Random(seed)
    for i in range(n - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        slots[i], slots[j] = slots[j], slots[i]
    return slots


@lru_cache(maxsize=4096)
def _slots(m: int, n: int, seed: int) -> tuple[int, ...]:
    return tuple(_balanced_slots(m, n, seed))


def shift_row(row: Row, dg: float, dr: float) -> Row:
    """A row with every rating's growth share moved by ``dg`` and revision share by ``dr`` (``g <= 1 + r`` kept)."""
    out: list[float] = []
    for t in range(len(row) // 2):
        r = row[2 * t + 1] + dr
        out += [min(row[2 * t] + dg, 1.0 + r), r]
    return tuple(out)


def build_path_table(rows_by_age: Mapping[int, Sequence[Row]], start_age: int, last_age: int, *, k: int,
                     n_paths: int = N_PATHS, shift: tuple[float, float] = (0.0, 0.0)) -> PathTable:
    """``n_paths`` deterministic paths from ``start_age`` through ``last_age`` (inclusive; no years when start > last).

    ``rows_by_age[a]`` are the equal-weight rows drawn in the year the player is ``a`` (an age without rows contributes
    no development that year). Rows must have ``2 * k`` coordinates with ``g <= 1 + r``. ``shift = (dg, dr)`` moves every
    drawn row's growth and revision shares (``shift_row``) in every year: the performance modifier's grid. Path ``p``
    draws the same rows whatever the shift, so tables of one start age are aligned path by path.
    """
    ages = [a for a in range(start_age, last_age + 1) if rows_by_age.get(a)]
    slots = [_slots(len(rows_by_age[a]), n_paths, _seed(a, y)) for y, a in enumerate(ages)]
    dg, dr = shift
    moved = shift != (0.0, 0.0)
    draws: list[list[Row]] = [[] for _ in ages]
    growth: list[tuple[float, ...]] = []
    revision: list[tuple[float, ...]] = []
    progress: list[tuple[float, ...]] = []
    for p in range(n_paths):
        keep = [1.0] * k
        f = [0.0] * k
        r_tot = [0.0] * k
        for y, a in enumerate(ages):
            row = rows_by_age[a][slots[y][p]]
            if moved:
                row = shift_row(row, dg, dr)
            draws[y].append(row)
            for t in range(k):
                g, r = row[2 * t], row[2 * t + 1]
                f[t] += g * keep[t]
                r_tot[t] += r * keep[t]
                keep[t] *= 1.0 + r - g
        growth.append(tuple(f))
        revision.append(tuple(r_tot))
        progress.append(tuple(min(1.0, max(0.0, v)) for v in f))
    return PathTable(start_age, last_age, k, tuple(growth), tuple(revision), tuple(progress), tuple(tuple(d) for d in draws))


def peak_ratings(table: PathTable, cur: Sequence[float], pot: Sequence[float]) -> list[tuple[float, ...]]:
    """Peak current rating of every path: ``cur + max(0, pot - cur) * progress``, bounded to 20-80 (per path, per rating)."""
    gaps = [max(0.0, p - c) for c, p in zip(cur, pot)]
    return [tuple(min(RATING_MAX, max(RATING_MIN, c + g * pr)) for c, g, pr in zip(cur, gaps, path)) for path in table.progress]
