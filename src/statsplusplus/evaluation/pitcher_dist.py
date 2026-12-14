"""Pitcher peak-WAR outcome distribution from development paths (pure; no I/O).

Step 3 of ``.kiro/specs/pitcher-evaluation/``. A pitcher prospect's ratings (stuff, movement tool, control; PBABIP fixed)
are carried to age 27 along the league's development paths (``development_paths``), each path's peak ratings go through
the run spine (``pitcher_runs``: linear WAR, then the hitters' ``saturate_war`` with the role's anchors, shrunk bottom by
default), and the paths are the points of an ``EmpiricalOutcomeDist``: the interface surplus pricing and the odds adapters
already read. Nothing here reads a database, a file or the stored evaluations. The batch (``data.evaluation_run``) builds it
for every pitcher prospect: pitcher FV, surplus and the outcome display read this one object.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from itertools import product
from typing import Any, Callable, Mapping, Optional, Sequence

from statsplusplus.evaluation.constants import (DEVELOPMENT_LAST_AGE, FV_TO_PEAK_WAR_DEFAULT, OUTCOME_RESIDUAL_SD,
                                                PITCHER_JOINT_BANDS)
from statsplusplus.evaluation.development_paths import N_PATHS, RATING_MAX, PathTable, build_path_table
from statsplusplus.evaluation.development_tools import Row, band_of
from statsplusplus.evaluation.pitcher_runs import RESPONSE_TOOLS, anchor_of, expected_ip, linear_form, respond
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
    ``build_path_table``)."""
    k = next((len(r[0]) // 2 for r in rows_by_age.values() if r), 3)   # ratings per row: pitchers 3, hitters 1 (the bat unit)
    return {a: build_path_table(rows_by_age, a, last_age, k=k, n_paths=n_paths, path_floor=path_floor)
            for a in range(MIN_START_AGE, last_age + 1)}


def _mean_shift(rs: Sequence[Row], target: float, coord: int) -> tuple[tuple[Row, ...], float]:
    """``rs`` with coordinate ``coord`` (0 growth, 1 revision of a one-rating row) shifted by one constant so its equal-weight
    mean is ``target``, every row kept within ``g <= 1 + r`` (growth capped at ``1 + r``; a revision shift is upward only,
    so it never breaks the bound). Returns the rows and the shift."""
    def apply(d: float) -> tuple[Row, ...]:
        if coord == 0:
            return tuple((min(r[0] + d, 1.0 + r[1]), *r[1:]) for r in rs)
        return tuple((r[0], r[1] + d, *r[2:]) for r in rs)

    def mean(rows: Sequence[Row]) -> float:
        return sum(r[coord] for r in rows) / len(rows)
    lo, hi = 0.0, 2.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if mean(apply(mid)) < target else (lo, mid)
    d = (lo + hi) / 2
    return apply(d), d


def mean_floor_rows(rows_by_age: Mapping[int, Sequence[Row]], growth: Mapping[int, float], revision: Mapping[int, float]
                    ) -> tuple[dict[int, Sequence[Row]], dict[int, tuple[float, float]]]:
    """Hitter rows with the closure chain's yearly mean floor (STATUS 3hh Step 1; one rating, the bat unit).

    ``development.effective_closure`` (the chain behind ``development_closure``) closes, in the year the player is ``a``,
    ``max(0, growth[a])`` of the remaining gap, and shrinks the remaining gap by that and by ``max(0, -revision[a])``
    (a potential raise is not counted). The mirror on the rows of age ``a``: their mean growth is at least
    ``max(0, growth[a])``, and their mean revision is at least ``min(0, revision[a])`` (the chain's counted revision; a
    mean raise is kept, as the chain leaves the gap where it is). Each is a constant shift of that age's draws, upward
    only; draws already at or above the floor are not touched. Ages without a chain rate are floored at 0 / unshifted.
    Returns the rows and the (growth, revision) shift per age."""
    out: dict[int, Sequence[Row]] = {}
    shifts: dict[int, tuple[float, float]] = {}
    for a, rs in rows_by_age.items():
        if not rs:
            continue
        rows: Sequence[Row] = rs
        dg = dr_ = 0.0
        g_floor = max(0.0, float(growth[a])) if a in growth else 0.0
        if sum(r[0] for r in rows) / len(rows) < g_floor:
            rows, dg = _mean_shift(rows, g_floor, 0)
        if a in revision:
            r_floor = min(0.0, float(revision[a]))
            if sum(r[1] for r in rows) / len(rows) < r_floor:
                rows, dr_ = _mean_shift(rows, r_floor, 1)
        out[a] = rows
        shifts[a] = (dg, dr_)
    return out, shifts


def table_for(tables: Mapping[int, PathTable], age: int, gaps: Optional[Sequence[float]] = None) -> PathTable:
    """The table of a pitcher aged ``age``: clamped to the measured start ages (older than the last age: no development).

    ``GapTables`` (the gap-conditioned revision arm) also pick by the band of each rating's starting gap ``gaps`` (the
    same units as the arm's bands); without ``gaps`` they return the middle-band table."""
    first, last = min(tables), max(tables)
    if age > last:
        return build_path_table({}, age, last, k=tables[last].k, n_paths=tables[last].n)
    a = max(first, age)
    if isinstance(tables, GapTables) and gaps is not None:
        combo = tuple(_gap_band(float(g), e) for g, e in zip(gaps, tables.edges))
        by = tables.by_combo[a]
        return by[combo] if combo in by else tables[a]
    return tables[a]


def _gap_band(gap: float, edges: Sequence[float]) -> int:
    return sum(1 for e in edges if gap >= e)


class _LazyCombos(Mapping[tuple[int, ...], PathTable]):
    """One start age's tables by gap-band combination, each built on first use and kept (finalization STATUS 3zz).

    Every table depends only on its own start age and combination (the path seeds are per age and year), so building
    on demand gives the same tables as building them all: a page that re-prices a few prospects builds a few cells,
    and a batch run that grades every prospect still builds each cell once."""

    def __init__(self, build: Callable[[tuple[int, ...]], PathTable], combos: Sequence[tuple[int, ...]]) -> None:
        self._build = build
        self._combos = list(combos)
        self._valid = frozenset(self._combos)
        self._built: dict[tuple[int, ...], PathTable] = {}

    def __getitem__(self, combo: tuple[int, ...]) -> PathTable:
        t = self._built.get(combo)
        if t is None:
            if combo not in self._valid:
                raise KeyError(combo)
            t = self._built[combo] = self._build(combo)
        return t

    def __contains__(self, combo: object) -> bool:
        # Membership by the valid set, not by building: a KeyError inside ``_build`` must surface, not read as "absent".
        return combo in self._valid

    def __iter__(self) -> Any:
        return iter(self._combos)

    def __len__(self) -> int:
        return len(self._combos)


class GapTables(Mapping[int, PathTable]):
    """Path tables per start age (``tables[a]``: the middle gap band) plus, per start age, one table per combination of
    the ratings' starting-gap bands (``by_combo[a][combo]``; gap-conditioned revisions, finalization STATUS 3hh Step 3).
    Every table is built when first read (``_LazyCombos``, finalization STATUS 3zz)."""

    def __init__(self, by_combo: Mapping[int, Mapping[tuple[int, ...], PathTable]], mid: tuple[int, ...],
                 edges: Sequence[Sequence[float]]) -> None:
        self.by_combo = dict(by_combo)
        self.mid = mid
        self.edges = [tuple(e) for e in edges]

    def __getitem__(self, age: int) -> PathTable:
        return self.by_combo[age][self.mid]

    def __iter__(self) -> Any:
        return iter(self.by_combo)

    def __len__(self) -> int:
        return len(self.by_combo)


def gap_revision_tables(rows_by_age: Mapping[int, Sequence[Row]], arm: Mapping[str, Any], *,
                        last_age: int = DEVELOPMENT_LAST_AGE, n_paths: int = N_PATHS, path_floor: bool = True,
                        shifts: Optional[Mapping[int, tuple[float, float]]] = None) -> GapTables:
    """Path tables with potential revisions drawn from gap-conditioned cells (research arm, STATUS 3hh Step 3).

    ``arm`` (stored by ``scripts/research/gap_revision_prepare.py``): per rating ``t``, ``edges[t]`` (gap band edges),
    ``rep[t]`` (the representative starting gap of each band: the pooled median) and ``cells[t]`` ("<age band>|<gap band>"
    -> the cell's revision-share quantiles, ``len`` equally spaced levels; a missing cell keeps the age-only row). A path's
    rating in year ``a`` with remaining gap ``rep * keep`` draws the cell's quantile at the drawn row's revision rank.

    Arm G (STATUS 3ss): when the arm holds ``growth_cells`` (same keys, growth-share quantiles) the growth share is drawn
    the same way at the row's growth rank. ``shifts`` (hitters: the yearly mean floor's (growth, revision) shift per age,
    ``mean_floor_rows``) is added to the drawn cell values so the floor applies to the conditioned rows too."""
    from statsplusplus.evaluation.development_paths import build_gap_path_table
    edges = [list(e) for e in arm["edges"]]
    reps = [list(r) for r in arm["rep"]]
    cells = [{k: list(v) for k, v in c.items()} for c in arm["cells"]]
    k = len(edges)
    band_of_age = {a: f"{lo}-{hi}" for lo, hi in PITCHER_JOINT_BANDS for a in range(lo, hi + 1)}

    def draw(src: Sequence[Mapping[str, Sequence[float]]], coord: int) -> Callable[[int, int, float, float], Optional[float]]:
        # Each (age, rating, gap band) cell's draws with the age's shift added, computed once (the same ``float(q) +
        # shift`` per value as a draw made it; finalization STATUS 4c): a path table draws millions of times.
        pre: dict[tuple[int, int], list[Optional[list[float]]]] = {}
        for a, b in band_of_age.items():
            s = shifts[a][coord] if shifts and a in shifts else 0.0
            for t in range(k):
                cells_t = []
                for band in range(len(edges[t]) + 1):
                    qs = src[t].get(f"{b}|{band}")
                    cells_t.append([float(v) + s for v in qs] if qs else None)
                pre[(a, t)] = cells_t
        sorted_edges = [list(e) == sorted(e) for e in edges]

        def f(a: int, t: int, gap: float, u: float) -> Optional[float]:
            p = pre.get((a, t))
            if p is None:
                return None
            vals = p[bisect_right(edges[t], gap) if sorted_edges[t] and gap == gap else _gap_band(gap, edges[t])]
            if vals is None:
                return None
            n = len(vals)
            j = int(u * n)
            return vals[j if j < n - 1 else n - 1]       # min(n - 1, j)
        return f
    q = draw(cells, 1)
    gcells = arm.get("growth_cells")
    gq = draw([{k: list(v) for k, v in c.items()} for c in gcells], 0) if gcells else None

    combos = list(product(*(range(len(r)) for r in reps)))
    mid = tuple(len(r) // 2 for r in reps)

    def builder(a: int) -> Callable[[tuple[int, ...]], PathTable]:
        def build(c: tuple[int, ...]) -> PathTable:
            return build_gap_path_table(rows_by_age, a, last_age, k=k, start_gaps=[reps[t][c[t]] for t in range(k)],
                                        revision_q=q, n_paths=n_paths, path_floor=path_floor, growth_q=gq)
        return build

    by_combo = {a: _LazyCombos(builder(a), combos) for a in range(MIN_START_AGE, last_age + 1)}
    return GapTables(by_combo, mid, edges)


class _Saturator:
    """``facet_runs.saturate_war`` for one anchor (identical arithmetic; hoists the anchor lookups). ``many`` bends a list in
    one pass (the residual convolution bends hundreds of values per call)."""

    __slots__ = ("mid", "up", "down")

    def __init__(self, anchor: Mapping[str, float]) -> None:
        bot, mid, top = anchor["sat_bot"], anchor["sat_mid"], anchor["sat_top"]
        self.mid, self.up, self.down = mid, max(0.1, top - mid), max(0.1, mid - bot)

    def __call__(self, war: float) -> float:
        mid = self.mid
        if war >= mid:
            return mid + self.up * math.tanh((war - mid) / self.up)
        return mid + self.down * math.tanh((war - mid) / self.down)

    def many(self, wars: Sequence[float]) -> list[float]:
        mid, up, down, tanh = self.mid, self.up, self.down, math.tanh
        return [mid + up * tanh((w - mid) / up) if w >= mid else mid + down * tanh((w - mid) / down) for w in wars]


def _saturator(anchor: Mapping[str, float]) -> Callable[[float], float]:
    """``facet_runs.saturate_war`` for one anchor as a callable (identical arithmetic; hoists the anchor lookups)."""
    return _Saturator(anchor)


def pitcher_outcome(space: PitcherRunSpace, table: PathTable, *, sp: bool, stamina: Optional[float],
                    cur: Mapping[str, float], pot: Mapping[str, float], pbabip: Optional[float],
                    bottom: str = ANCHOR_DEFAULT, residual_scale: float = 1.0) -> EmpiricalOutcomeDist:
    """Peak season WAR distribution of a pitcher.

    ``cur`` / ``pot`` hold the current and potential 20-80 ratings of ``stuff``, ``movement`` (the league's movement tool)
    and ``control``; ``pbabip`` is the fixed PBABIP rating (None where the league has none). Path ``p`` ends at
    ``cur + gap * progress`` per tool; its WAR is the spine's linear WAR there, bent by the role's anchors.
    """
    const, coef = linear_form(space, sp, stamina, pbabip)
    sat = _saturator(anchor_of(space, sp, bottom))
    cs = [cur[t] for t in TOOLS]
    ps = [max(cur[t], min(RATING_MAX, pot[t])) for t in TOOLS]
    cf = [coef[t] for t in TOOLS]
    bent = [t in RESPONSE_TOOLS for t in TOOLS]

    (c0, c1, c2), (f0, f1, f2) = cs, cf
    d0, d1, d2 = ps[0] - cs[0], ps[1] - cs[1], ps[2] - cs[2]
    b0, b1, b2 = bent

    def lin(u0: float, u1: float, u2: float) -> float:
        """Spine WAR (before the role's bend) of the path at progress (u0, u1, u2) per tool; control and movement enter
        through their effective rating (the tools unrolled in order, the same arithmetic as a loop over them)."""
        v = const
        x = c0 + d0 * u0
        v += f0 * (respond(x) if b0 else x)
        x = c1 + d1 * u1
        v += f1 * (respond(x) if b1 else x)
        x = c2 + d2 * u2
        v += f2 * (respond(x) if b2 else x)
        return v

    floor = sat(lin(0.0, 0.0, 0.0))
    ceiling = sat(lin(1.0, 1.0, 1.0))
    ladder = (FV_TO_PEAK_WAR_DEFAULT[40], FV_TO_PEAK_WAR_DEFAULT[50], FV_TO_PEAK_WAR_DEFAULT[60])
    # The talent residual is a rate (WAR per 9 IP, STATUS 5i) scaled to the role's expected innings (the same volume the
    # spine's season WAR uses), times ``residual_scale`` (1 - the stat-WAR weight for a player with an MLB record).
    sd = float(OUTCOME_RESIDUAL_SD["pitcher"]) * expected_ip(space, sp, stamina) / 9.0 * float(residual_scale)
    if sd <= 0.0:
        values = sorted(sat(lin(x, y, z)) for x, y, z in table.progress)
        n = len(values)
        return EmpiricalOutcomeDist(floor, ceiling, tuple(values), tuple([1.0 / n] * n), *ladder)
    # The talent residual (STATUS 5f) is added to each path's linear (unbent) WAR, before the role's bend.
    from statsplusplus.evaluation.outcome_dist import convolve_residual
    vals, wts = convolve_residual([lin(x, y, z) for x, y, z in table.progress], sd, sat)
    return EmpiricalOutcomeDist(floor, ceiling, vals, wts, *ladder)
