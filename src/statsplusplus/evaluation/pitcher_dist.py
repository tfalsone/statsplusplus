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
from statsplusplus.evaluation import development_tools as dt
from statsplusplus.evaluation.development_tools import Row, band_of
from statsplusplus.evaluation.pitcher_runs import anchor_of, linear_form
from statsplusplus.models.development import PitcherToolRates
from statsplusplus.models.outcome import EmpiricalOutcomeDist
from statsplusplus.models.pitcher_runs import PitcherRunSpace

ANCHOR_DEFAULT = "shrunk"          # bottom anchor of the saturation; "league" is the per-league alternative (step 4 compares)
MIN_START_AGE = 17
TOOLS = ("stuff", "movement", "control")


def rows_for_age(rates: PitcherToolRates, age: int) -> Optional[tuple[Row, ...]]:
    """The joint rows drawn in the year a pitcher is ``age``: the age band's rows, each coordinate re-read at the age's
    own blended quantile (``dt.quantile_at``) for the rank the row holds in the band.

    The band's rows carry the dependence between the tools (ranks); the age's marginals come from its own blended rates, so
    the drawn growth and revision shares of each tool have exactly the stored per-age quantiles. An age without stored
    quantiles keeps the band's values. Growth is limited to ``1 + revision``. None when the band has no rows.
    """
    return rows_and_shape(rates, age)[0]


def rows_and_shape(rates: PitcherToolRates, age: int) -> tuple[Optional[tuple[Row, ...]], list[tuple[float, float]]]:
    """``rows_for_age`` plus, per coordinate, the stretch shape ``gamma`` and the mean left unmatched (see below).

    Seven quantiles do not fix a mean: linear interpolation between, say, P75 = .39 and P90 = .81 of stuff growth at 21
    averages .25 against the stored mean of .17 (the real stretch is concentrated near its lower end). So each stretch
    between knots is bent by one ``gamma`` per coordinate and age, chosen so the drawn rows average the stored (trimmed,
    gap-weighted) mean; the knot values themselves are kept, so the stored quantiles stay matched.
    """
    band = band_of(age, PITCHER_JOINT_BANDS)
    if band is None or band not in rates.joint:
        return None, []
    rows, us = rates.joint[band], rates.joint_u.get(band)
    if not us:
        return rows, []
    knots: list[Optional[Sequence[float]]] = []
    targets: list[Optional[float]] = []
    for slot in TOOLS:
        ba = rates.tools[slot].ages.get(age)
        for q, m in ((ba.growth_q, ba.growth), (ba.revision_q, ba.revision)) if ba is not None else ((None, None), (None, None)):
            ok = q is not None and all(n in q for n in dt.KNOT_NAMES)
            knots.append(tuple(q[n] for n in dt.KNOT_NAMES) if ok and q is not None else None)
            targets.append(m if ok else None)
    shape: list[tuple[float, float]] = []
    for c, (kc, tc) in enumerate(zip(knots, targets)):
        if kc is None or tc is None:
            shape.append((1.0, 0.0))
        else:
            shape.append(dt.mean_matching_gamma(kc, [u[c] for u in us], tc))
    out: list[Row] = []
    for row, u in zip(rows, us):
        vals = [row[c] if (kc := knots[c]) is None else dt.quantile_at_shaped(kc, u[c], shape[c][0]) for c in range(len(row))]
        for t in range(len(vals) // 2):
            vals[2 * t] = min(vals[2 * t], 1.0 + vals[2 * t + 1])
        out.append(tuple(vals))
    return tuple(out), shape


def path_tables(rates: PitcherToolRates, *, last_age: int = DEVELOPMENT_LAST_AGE, n_paths: int = N_PATHS) -> dict[int, PathTable]:
    """The path table of every start age 17 .. ``last_age`` (a league's rates; build once, reuse for every pitcher).

    The rows drawn in a year are ``rows_for_age`` (the band's rank structure, the age's own marginals). An age without
    rows develops nothing.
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
