"""Pitcher peak-WAR outcome distribution from development paths (pure; no I/O).

Step 3 of ``.kiro/specs/pitcher-evaluation/``. A pitcher prospect's ratings (stuff, movement tool, control; PBABIP fixed)
are carried to age 27 along the league's development paths (``development_paths``), each path's peak ratings go through
the run spine (``pitcher_runs``: linear WAR, then the hitters' ``saturate_war`` with the role's anchors, shrunk bottom by
default), and the paths are the points of an ``EmpiricalOutcomeDist``: the interface surplus pricing and the odds adapters
already read. Nothing here reads a database, a file or the stored evaluations; nothing calls it yet.
"""

from __future__ import annotations

import math
from typing import Callable, Mapping, Optional, Sequence

from statsplusplus.evaluation.constants import DEVELOPMENT_LAST_AGE, FV_TO_PEAK_WAR_DEFAULT, PITCHER_JOINT_BANDS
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
    return tables_from_rows(rows_by_age_of(rates, last_age=last_age), last_age=last_age, n_paths=n_paths)


def rows_by_age_of(rates: PitcherToolRates, *, last_age: int = DEVELOPMENT_LAST_AGE) -> dict[int, Sequence[Row]]:
    """The rows drawn at each age 17 .. ``last_age`` (``rows_for_age``); ages without rows are absent."""
    rows_by_age: dict[int, Sequence[Row]] = {}
    for a in range(MIN_START_AGE, last_age + 1):
        rows = rows_for_age(rates, a)
        if rows:
            rows_by_age[a] = rows
    return rows_by_age


def tables_from_rows(rows_by_age: Mapping[int, Sequence[Row]], *, last_age: int = DEVELOPMENT_LAST_AGE,
                     n_paths: int = N_PATHS, path_floor: bool = True) -> dict[int, PathTable]:
    """The path table of every start age 17 .. ``last_age`` from the rows drawn at each age (``path_floor``: see
    ``build_path_table``). Shared by both player types: pitchers' rows hold 3 ratings, hitters' 1 (the bat unit)."""
    k = next((len(r[0]) // 2 for r in rows_by_age.values() if r), 3)
    return {a: build_path_table(rows_by_age, a, last_age, k=k, n_paths=n_paths, path_floor=path_floor)
            for a in range(MIN_START_AGE, last_age + 1)}


def table_for(tables: Mapping[int, PathTable], age: int) -> PathTable:
    """The table of a player aged ``age``: clamped to the measured start ages (older than the last age: no development)."""
    first, last = min(tables), max(tables)
    if age > last:
        return build_path_table({}, age, last, k=tables[last].k, n_paths=tables[last].n)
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


def pitcher_outcome(space: PitcherRunSpace, table: PathTable, *, sp: bool, stamina: Optional[float],
                    cur: Mapping[str, float], pot: Mapping[str, float], pbabip: Optional[float],
                    bottom: str = ANCHOR_DEFAULT) -> EmpiricalOutcomeDist:
    """Peak season WAR distribution of a pitcher.

    ``cur`` / ``pot`` hold the current and potential 20-80 ratings of ``stuff``, ``movement`` (the league's movement tool)
    and ``control``; ``pbabip`` is the fixed PBABIP rating (None where the league has none). Path ``p`` ends at
    ``cur + gap * progress`` per tool; its WAR is the spine's linear WAR there, bent by the role's anchors.
    """
    const, coef = linear_form(space, sp, stamina, pbabip)
    sat = _saturator(anchor_of(space, sp, bottom))
    cs = [cur[t] for t in TOOLS]
    ps = [max(cur[t], min(RATING_MAX, pot[t])) for t in TOOLS]
    base = const + sum(coef[t] * c for t, c in zip(TOOLS, cs))
    a0, a1, a2 = (coef[t] * (p - c) for t, p, c in zip(TOOLS, ps, cs))
    values = sorted(sat(base + a0 * x + a1 * y + a2 * z) for x, y, z in table.progress)
    n = len(values)
    floor = sat(base)
    ceiling = sat(base + a0 + a1 + a2)
    ladder = (FV_TO_PEAK_WAR_DEFAULT[40], FV_TO_PEAK_WAR_DEFAULT[50], FV_TO_PEAK_WAR_DEFAULT[60])
    return EmpiricalOutcomeDist(floor, ceiling, tuple(values), tuple([1.0 / n] * n), *ladder)
