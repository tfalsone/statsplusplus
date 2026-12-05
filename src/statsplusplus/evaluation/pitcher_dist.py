"""Pitcher peak-WAR outcome distribution from development paths (pure; no I/O).

Step 3 of ``.kiro/specs/pitcher-evaluation/``. A pitcher prospect's ratings (stuff, movement tool, control; PBABIP fixed)
are carried to age 27 along the league's development paths (``development_paths``), each path's peak ratings go through
the run spine (``pitcher_runs``: linear WAR, then the hitters' ``saturate_war`` with the role's anchors, shrunk bottom by
default), and the paths are the points of an ``EmpiricalOutcomeDist``: the interface surplus pricing and the odds adapters
already read. Nothing here reads a database, a file or the stored evaluations; nothing calls it yet.
"""

from __future__ import annotations

import math
from array import array
from dataclasses import dataclass
from typing import Callable, Mapping, Optional, Sequence

from statsplusplus.evaluation.constants import (
    DEVELOPMENT_LAST_AGE, FV_TO_PEAK_WAR_DEFAULT, PERF_GRID, PITCHER_JOINT_BANDS,
)
from statsplusplus.evaluation.development_paths import N_PATHS, RATING_MAX, PathTable, build_path_table
from statsplusplus.evaluation.development_tools import Row, band_of
from statsplusplus.evaluation.pitcher_runs import anchor_of, linear_form
from statsplusplus.models.development import PitcherToolRates
from statsplusplus.models.outcome import EmpiricalOutcomeDist
from statsplusplus.models.pitcher_runs import PitcherRunSpace

ANCHOR_DEFAULT = "shrunk"          # the evaluation's bottom anchor (step 4 decision); "league" stays for reports only
MIN_START_AGE = 17
TOOLS = ("stuff", "movement", "control")


def rows_for_age(rates: PitcherToolRates, age: int) -> Optional[tuple[Row, ...]]:
    """The joint rows drawn in the year a pitcher is ``age``: the age band's rows carrying that age's blended empirical
    marginals (rates version 8; the band's marginals where the age had too few players), in the real rows' rank structure.
    None when the band has no rows."""
    if age in rates.joint_age:
        return rates.joint_age[age]
    band = band_of(age, PITCHER_JOINT_BANDS)
    if band is None or band not in rates.joint:
        return None
    return rates.joint[band]


def path_tables(rates: PitcherToolRates, *, last_age: int = DEVELOPMENT_LAST_AGE, n_paths: int = N_PATHS) -> dict[int, PathTable]:
    """The path table of every start age 17 .. ``last_age`` (a league's rates; build once, reuse for every pitcher).

    The rows drawn in a year are ``rows_for_age`` (the age band's rows). An age without rows develops nothing.
    """
    rows_by_age: dict[int, Sequence[Row]] = {}
    for a in range(MIN_START_AGE, last_age + 1):
        rows = rows_for_age(rates, a)
        if rows:
            rows_by_age[a] = rows
    return {a: build_path_table(rows_by_age, a, last_age, k=3, n_paths=n_paths) for a in range(MIN_START_AGE, last_age + 1)}


def table_for(tables: Mapping[int, PathTable], age: int) -> PathTable:
    """The table of a pitcher aged ``age``: clamped to the measured start ages (older than the last age: no development)."""
    first, last = min(tables), max(tables)
    if age > last:
        return build_path_table({}, age, last, k=3, n_paths=tables[last].n)
    return tables[max(first, age)]


def _saturator(anchor: Mapping[str, float]) -> Callable[[float], float]:
    """``facet_runs.saturate_war`` for one anchor as a closure (identical arithmetic; hoists the anchor lookups)."""
    bot, mid, top = anchor["sat_bot"], anchor["sat_mid"], anchor["sat_top"]
    up, down = max(0.1, top - mid), max(0.1, mid - bot)

    def f(war: float) -> float:
        if war >= mid:
            return mid + up * math.tanh((war - mid) / up)
        return mid + down * math.tanh((war - mid) / down)
    return f


Progress = Sequence[tuple[float, ...]]


@dataclass(frozen=True)
class PerfGrid:
    """Per start age, the raw progress ``F`` of every path on the performance grid (``PERF_GRID`` x ``PERF_GRID`` of growth
    and revision shifts), flat (path-major, 3 tools) to keep 49 tables per age small. Path ``p`` draws the same rows in
    every cell, so a player's ``F`` interpolates cell by cell, path by path, and is bounded to [0, 1] afterwards (``F`` is a
    polynomial in the shift; the bound is not, so interpolating the bounded progress would blur paths at the bound)."""

    steps: tuple[float, ...]
    cells: Mapping[int, Mapping[tuple[int, int], "array[float]"]]
    n: int


def perf_grid(rates: PitcherToolRates, *, last_age: int = DEVELOPMENT_LAST_AGE, n_paths: int = N_PATHS,
              steps: Sequence[float] = PERF_GRID) -> PerfGrid:
    """The performance grid of every start age 17 .. ``last_age`` (build once per league, like ``path_tables``)."""
    rows_by_age: dict[int, Sequence[Row]] = {}
    for a in range(MIN_START_AGE, last_age + 1):
        rows = rows_for_age(rates, a)
        if rows:
            rows_by_age[a] = rows
    cells: dict[int, dict[tuple[int, int], "array[float]"]] = {}
    for a in range(MIN_START_AGE, last_age + 1):
        cells[a] = {}
        for i, dg in enumerate(steps):
            for j, dr in enumerate(steps):
                t = build_path_table(rows_by_age, a, last_age, k=3, n_paths=n_paths, shift=(dg, dr))
                cells[a][(i, j)] = array("d", (v for path in t.growth for v in path))   # raw F: smooth in the shift
    return PerfGrid(tuple(steps), cells, n_paths)


def _bracket(steps: Sequence[float], x: float) -> tuple[int, float]:
    """Lower grid index and the fraction toward the next one (``x`` clamped to the grid)."""
    x = min(steps[-1], max(steps[0], x))
    for i in range(len(steps) - 1):
        if x <= steps[i + 1]:
            return i, (x - steps[i]) / (steps[i + 1] - steps[i])
    return len(steps) - 2, 1.0


def grid_progress(grid: PerfGrid, age: int, dg: float, dr: float) -> Optional[Progress]:
    """A player's path progress at shift ``(dg, dr)``: ``F`` bilinear in the grid, per path and tool, then bounded to
    [0, 1] as in ``development_paths``. None when ``age`` is past the grid's last start age (no development)."""
    ages = grid.cells
    if age > max(ages):
        return None
    cell = ages[max(min(ages), age)]
    i, u = _bracket(grid.steps, dg)
    j, v = _bracket(grid.steps, dr)
    c00, c10, c01, c11 = cell[(i, j)], cell[(i + 1, j)], cell[(i, j + 1)], cell[(i + 1, j + 1)]
    w00, w10, w01, w11 = (1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v
    flat = [min(1.0, max(0.0, w00 * a + w10 * b + w01 * c + w11 * d)) for a, b, c, d in zip(c00, c10, c01, c11)]
    return [tuple(flat[3 * p: 3 * p + 3]) for p in range(grid.n)]


def pitcher_outcome(space: PitcherRunSpace, table: Optional[PathTable], *, sp: bool, stamina: Optional[float],
                    cur: Mapping[str, float], pot: Mapping[str, float], pbabip: Optional[float],
                    bottom: str = ANCHOR_DEFAULT, progress: Optional[Progress] = None) -> EmpiricalOutcomeDist:
    """Peak season WAR distribution of a pitcher.

    ``cur`` / ``pot`` hold the current and potential 20-80 ratings of ``stuff``, ``movement`` (the league's movement tool)
    and ``control``; ``pbabip`` is the fixed PBABIP rating (None where the league has none). Path ``p`` ends at
    ``cur + gap * progress`` per tool; its WAR is the spine's linear WAR there, bent by the role's anchors. ``progress``
    (a performance-shifted player's, ``grid_progress``) replaces the table's.
    """
    const, coef = linear_form(space, sp, stamina, pbabip)
    sat = _saturator(anchor_of(space, sp, bottom))
    cs = [cur[t] for t in TOOLS]
    ps = [max(cur[t], min(RATING_MAX, pot[t])) for t in TOOLS]
    base = const + sum(coef[t] * c for t, c in zip(TOOLS, cs))
    a0, a1, a2 = (coef[t] * (p - c) for t, p, c in zip(TOOLS, ps, cs))
    prog = progress if progress is not None else (table.progress if table is not None else ((0.0, 0.0, 0.0),))
    values = sorted(sat(base + a0 * x + a1 * y + a2 * z) for x, y, z in prog)
    n = len(values)
    floor = sat(base)
    ceiling = sat(base + a0 + a1 + a2)
    ladder = (FV_TO_PEAK_WAR_DEFAULT[40], FV_TO_PEAK_WAR_DEFAULT[50], FV_TO_PEAK_WAR_DEFAULT[60])
    return EmpiricalOutcomeDist(floor, ceiling, tuple(values), tuple([1.0 / n] * n), *ladder)
