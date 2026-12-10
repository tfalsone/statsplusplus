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
from typing import Callable, Mapping, Optional, Sequence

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


def build_path_table(rows_by_age: Mapping[int, Sequence[Row]], start_age: int, last_age: int, *, k: int,
                     n_paths: int = N_PATHS, path_floor: bool = True) -> PathTable:
    """``n_paths`` deterministic paths from ``start_age`` through ``last_age`` (inclusive; no years when start > last).

    ``rows_by_age[a]`` are the equal-weight rows drawn in the year the player is ``a`` (an age without rows contributes
    no development that year). Rows must have ``2 * k`` coordinates with ``g <= 1 + r``. Progress is bounded above at 1;
    with ``path_floor`` (pitchers) also below at 0, so a path never ends below the current rating. Without it (hitters,
    whose rows carry the yearly mean floor instead, STATUS 3hh) a path may end below the current rating.
    """
    ages = [a for a in range(start_age, last_age + 1) if rows_by_age.get(a)]
    slots = [_balanced_slots(len(rows_by_age[a]), n_paths, _seed(a, y)) for y, a in enumerate(ages)]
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
            draws[y].append(row)
            for t in range(k):
                g, r = row[2 * t], row[2 * t + 1]
                f[t] += g * keep[t]
                r_tot[t] += r * keep[t]
                keep[t] *= 1.0 + r - g
        growth.append(tuple(f))
        revision.append(tuple(r_tot))
        progress.append(tuple(min(1.0, max(0.0, v)) if path_floor else min(1.0, v) for v in f))
    return PathTable(start_age, last_age, k, tuple(growth), tuple(revision), tuple(progress), tuple(tuple(d) for d in draws))


def peak_ratings(table: PathTable, cur: Sequence[float], pot: Sequence[float]) -> list[tuple[float, ...]]:
    """Peak current rating of every path: ``cur + max(0, pot - cur) * progress``, bounded to 20-80 (per path, per rating)."""
    gaps = [max(0.0, p - c) for c, p in zip(cur, pot)]
    return [tuple(min(RATING_MAX, max(RATING_MIN, c + g * pr)) for c, g, pr in zip(cur, gaps, path)) for path in table.progress]


def build_gap_path_table(rows_by_age: Mapping[int, Sequence[Row]], start_age: int, last_age: int, *, k: int,
                         start_gaps: Sequence[float],
                         revision_q: Callable[[int, int, float, float], Optional[float]], n_paths: int = N_PATHS,
                         path_floor: bool = True,
                         growth_q: Optional[Callable[[int, int, float, float], Optional[float]]] = None) -> PathTable:
    """``build_path_table`` with gap-conditioned potential revisions (research arm, finalization STATUS 3hh Step 3).

    The same paths and drawn rows; in each year, each rating's revision share is replaced by
    ``revision_q(age, t, remaining_gap, u)``, where ``remaining_gap = start_gaps[t] * keep`` is the rating's gap left on
    that path (absolute units of ``start_gaps``) and ``u`` is the drawn row's rank of ``r_t`` among the age's rows (the
    row's growth / revision rank pairing is kept). ``revision_q`` returns None to keep the row's own revision. Growth is
    unchanged unless ``growth_q`` is given (arm G, finalization STATUS 3ss): then each year's growth share is replaced
    the same way, by ``growth_q(age, t, remaining_gap, u_g)`` at the drawn row's growth rank ``u_g``; a replaced revision
    is raised to ``g - 1`` where needed so ``g <= 1 + r`` holds.
    """
    ages = [a for a in range(start_age, last_age + 1) if rows_by_age.get(a)]
    slots = [_balanced_slots(len(rows_by_age[a]), n_paths, _seed(a, y)) for y, a in enumerate(ages)]
    ranks: dict[int, list[list[float]]] = {}
    granks: dict[int, list[list[float]]] = {}
    for a in ages:
        rs = rows_by_age[a]
        m = len(rs)
        per_t: list[list[float]] = []
        per_g: list[list[float]] = []
        for t in range(k):
            for col, dest in ((2 * t + 1, per_t), (2 * t, per_g)):
                order = sorted(range(m), key=lambda i: rs[i][col])
                u = [0.0] * m
                for pos, i in enumerate(order):
                    u[i] = (pos + 0.5) / m
                dest.append(u)
        ranks[a] = per_t
        granks[a] = per_g
    draws: list[list[Row]] = [[] for _ in ages]
    growth: list[tuple[float, ...]] = []
    revision: list[tuple[float, ...]] = []
    progress: list[tuple[float, ...]] = []
    # Per-year lookups hoisted out of the path loop; ``h if h > x else x`` is ``max(x, h)`` (same result, ties keep
    # ``x``). Same arithmetic in the same order as before (finalization STATUS 4c: fv_calc builds ~230 of these tables).
    years = [(y, a, slots[y], rows_by_age[a], ranks[a], granks[a], draws[y]) for y, a in enumerate(ages)]
    ts = range(k)
    for p in range(n_paths):
        keep = [1.0] * k
        f = [0.0] * k
        r_tot = [0.0] * k
        for y, a, slot_y, rows_a, ranks_a, granks_a, draws_y in years:
            i = slot_y[p]
            row = rows_a[i]
            new = list(row)
            for t in ts:
                g, r = row[2 * t], row[2 * t + 1]
                kt = keep[t]
                gap_t = start_gaps[t] * kt
                if growth_q is not None:
                    qg = growth_q(a, t, gap_t, granks_a[t][i])
                    if qg is not None:
                        g = qg
                        new[2 * t] = g
                        h = g - 1.0
                        r = h if h > r else r
                        new[2 * t + 1] = r
                q = revision_q(a, t, gap_t, ranks_a[t][i])
                if q is not None:
                    h = g - 1.0
                    r = h if h > q else q
                    new[2 * t + 1] = r
                f[t] += g * kt
                r_tot[t] += r * kt
                keep[t] = kt * (1.0 + r - g)
            draws_y.append(tuple(new))
        growth.append(tuple(f))
        revision.append(tuple(r_tot))
        progress.append(tuple(min(1.0, max(0.0, v)) if path_floor else min(1.0, v) for v in f))
    return PathTable(start_age, last_age, k, tuple(growth), tuple(revision), tuple(progress), tuple(tuple(d) for d in draws))

