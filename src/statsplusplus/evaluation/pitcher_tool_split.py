"""How a pitcher's three tools (stuff, movement, control) develop apart from the row the path engine drew (finalization §7f;
pure, no I/O; display only).

The path engine replays one joint row per path and year: a share of the gap and a revision for each tool, drawn together from
the league's measured player-years. The tools' own spreads and links in those rows are only what the sample resolves, so the
displayed path of a tool takes the row's share plus a term of its own, the pitcher analogue of ``hitter_tool_split``:

    g_t = g_row,t + shift_t + e_t - mean(e),    e_t ~ N(0, sigma),  plus one N(0, block) term on one pair of tools

with the revision of the row unchanged and the share limited above at ``1 + r`` (a gap never goes negative). ``shift`` is
zero-sum over the three tools and ``mean(e)`` is taken over the three, so the mean of the tools' shares keeps the row's.
Nothing here feeds the pitcher's WAR, FV or surplus: the valuation reads the rows, not these paths.

The measurement (``measure``) is the hitter split's estimator on three tools: the shifts are the observed gap-weighted share
difference of each tool from the other two, over age band x gap band cells, minus the same difference in the rows
themselves; ``sigma`` and one pair block are the grid point whose rounded simulation is nearest (squared error) to the
observed cross-tool correlations of the three pairs. A league's values are shrunk to ``PITCHER_TOOL_SPLIT_PRIOR`` by
n / (n + N0) player-years.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from itertools import combinations
from typing import Any, Callable, Mapping, Optional, Sequence

from statsplusplus.evaluation import hitter_tool_split as hts
from statsplusplus.evaluation.constants import PITCHER_TOOL_SPLIT_N0, PITCHER_TOOL_SPLIT_PRIOR

TOOLS: tuple[str, ...] = ("stuff", "movement", "control")
PAIRS = list(combinations(range(3), 2))                        # stuff-movement, stuff-control, movement-control
BLOCK_KEYS: tuple[str, ...] = ("block_sm", "block_sc", "block_mc")
SHIFT_KEYS: tuple[str, ...] = ("shift_stuff", "shift_movement", "shift_control")
SIGMA_GRID = hts.SIGMA_GRID
BLOCK_GRID = hts.BLOCK_GRID
FIT_REPS = hts.FIT_REPS
MIN_UNITS = hts.MIN_UNITS
GAP_BAND_EDGES = hts.GAP_BAND_EDGES
TOOL_REPS = hts.TOOL_REPS

Unit = hts.Unit        # (pid, age, ((tool 0-2, gap, change in the rating), ...)); ratings on the 20-80 scale
Row = tuple[float, ...]  # (g_stuff, r_stuff, g_movement, r_movement, g_control, r_control)


def zero_split() -> dict[str, float]:
    return {k: 0.0 for k in PITCHER_TOOL_SPLIT_PRIOR}


def prior_split() -> dict[str, float]:
    return dict(PITCHER_TOOL_SPLIT_PRIOR)


def cross_r(units: Sequence[Unit]) -> list[float]:
    """r of the three tool pairs' shares, each tool's share taken from its age band's mean."""
    cells: dict[tuple[int, int], list[float]] = defaultdict(list)
    for _, age, rows in units:
        for t, gap, dl in rows:
            cells[(hts.band_index(age), t)].append(dl / gap)
    mean = {k: sum(v) / len(v) for k, v in cells.items()}
    var, nv = [0.0] * 3, [0] * 3
    cov, nc = [0.0] * 3, [0] * 3
    for _, age, rows in units:
        b = hts.band_index(age)
        d = {t: dl / gap - mean[(b, t)] for t, gap, dl in rows}
        for t, v in d.items():
            var[t] += v * v
            nv[t] += 1
        for k, (i, j) in enumerate(PAIRS):
            if i in d and j in d:
                cov[k] += d[i] * d[j]
                nc[k] += 1
    rs = []
    for k, (i, j) in enumerate(PAIRS):
        vi, vj = var[i] / max(1, nv[i]), var[j] / max(1, nv[j])
        rs.append(cov[k] / max(1, nc[k]) / math.sqrt(vi * vj) if vi > 0 and vj > 0 else 0.0)
    return rs


def tool_d(units: Sequence[Unit]) -> list[float]:
    """Per tool: its gap-weighted yearly share minus the other two tools', standardised over age band x gap band cells
    (weights: the tool's share of its own gap by cell). Negative: the tool closes slower than the others."""
    acc: dict[tuple[int, int, int], list[float]] = defaultdict(lambda: [0.0, 0.0])
    for _, age, rows in units:
        for t, gap, dl in rows:
            a = acc[(hts.band_index(age), sum(1 for e in GAP_BAND_EDGES if gap >= e), t)]
            a[0] += gap
            a[1] += dl
    out = []
    for t in range(3):
        total = d = 0.0
        for (b, gb, tt), (g, _) in list(acc.items()):
            if tt != t or g <= 0:
                continue
            og = sum(acc[(b, gb, u)][0] for u in range(3) if u != t and (b, gb, u) in acc)
            oy = sum(acc[(b, gb, u)][1] for u in range(3) if u != t and (b, gb, u) in acc)
            if og <= 0:
                continue
            total += g
            d += g * (acc[(b, gb, t)][1] / g - oy / og)
        out.append(d / total if total > 0 else 0.0)
    return out


def tool_shares(row: Sequence[float], split: Mapping[str, float], rng: random.Random) -> list[float]:
    """The three tools' shares for the joint ``row``: each tool's own share plus its shift, its own term and the pair
    blocks, centred so the mean of the terms is zero; limited above at ``1 + r`` of the row."""
    se = split["sigma"]
    e = [rng.gauss(0.0, se) if se > 0 else 0.0 for _ in range(3)]
    for k, (i, j) in enumerate(PAIRS):
        b = split[BLOCK_KEYS[k]]
        if b > 0:
            z = rng.gauss(0.0, b)
            e[i] += z
            e[j] += z
    m = sum(e) / 3.0
    return [min(row[2 * t] + split[SHIFT_KEYS[t]] + e[t] - m, 1.0 + row[2 * t + 1]) for t in range(3)]


def shares_fn(split: Mapping[str, float]) -> Callable[[Sequence[float], random.Random], list[float]]:
    """``tool_shares`` for one split as a closure: the same draws in the same order and the same arithmetic, with the split's
    lookups made once (the simulation and the tool paths call it millions of times)."""
    se = split["sigma"]
    blocks = [(i, j, split[BLOCK_KEYS[k]]) for k, (i, j) in enumerate(PAIRS) if split[BLOCK_KEYS[k]] > 0]
    h0, h1, h2 = (split[k] for k in SHIFT_KEYS)

    def shares(row: Sequence[float], rng: random.Random) -> list[float]:
        gauss = rng.gauss
        e = [gauss(0.0, se), gauss(0.0, se), gauss(0.0, se)] if se > 0 else [0.0, 0.0, 0.0]
        for i, j, b in blocks:
            z = gauss(0.0, b)
            e[i] += z
            e[j] += z
        m = sum(e) / 3.0
        return [min(row[0] + h0 + e[0] - m, 1.0 + row[1]), min(row[2] + h1 + e[1] - m, 1.0 + row[3]),
                min(row[4] + h2 + e[2] - m, 1.0 + row[5])]
    return shares


def _pick(rows: Mapping[int, Sequence[Row]], age: int, rng: random.Random) -> Row:
    lo, hi = min(rows), max(rows)
    rs = rows[min(hi, max(lo, age))]
    return rs[int(rng.random() * len(rs))]


def simulate(units: Sequence[Unit], rows: Mapping[int, Sequence[Row]], split: Mapping[str, float], step: float, reps: int,
             seed: int) -> list[Unit]:
    """Each observed player-year ``reps`` times: a joint row from its age's rows, the tools' shares through ``split``, each
    tool's change rounded to the league's grid with an independent uniform phase."""
    rng = random.Random(seed)
    out: list[Unit] = []
    shares = shares_fn(split)
    for pid, age, rs in units:
        for r in range(reps):
            gt = shares(_pick(rows, age, rng), rng)
            unit = []
            for t, gap, _ in rs:
                x = gt[t]
                x = x if x < 1.0 else 1.0                   # min(1.0, x)
                x = x if x > 0.0 else 0.0                   # max(0.0, x)
                unit.append((t, gap, step * math.floor(rng.random() + x * gap / step)))
            out.append(((pid * 64) + r, age, tuple(unit)))
    return out


def _measured_split(sigma: float, block_pair: Optional[int], block: float, shifts: Sequence[float]) -> dict[str, float]:
    out = zero_split()
    out["sigma"] = sigma
    if block_pair is not None:
        out[BLOCK_KEYS[block_pair]] = block
    for k, s in zip(SHIFT_KEYS, shifts):
        out[k] = s
    return out


def fit_spreads(units: Sequence[Unit], rows: Mapping[int, Sequence[Row]], shifts: Sequence[float], step: float
                ) -> tuple[float, Optional[int], float]:
    """(sigma, block pair or None, block): the grid point (sigma alone, or sigma with one pair's block) whose rounded
    simulation is nearest (squared error) to the observed cross-tool r of the three pairs; ties go to the smaller block."""
    obs = cross_r(units)
    cands: list[tuple[float, Optional[int], float]] = [(se, None, 0.0) for se in SIGMA_GRID]
    cands += [(se, k, b) for k in range(3) for se in SIGMA_GRID for b in BLOCK_GRID[1:]]
    scored = []
    for se, k, b in cands:
        sp = _measured_split(se, k, b, shifts)
        rs = cross_r(hts.trim_units(simulate(units, rows, sp, step, FIT_REPS, 7)))
        scored.append((sum((x - y) ** 2 for x, y in zip(rs, obs)), b, se, k))
    best = min(scored, key=lambda c: (c[0], c[1]))
    return best[2], best[3], best[1]


def shrink(measured: Mapping[str, float], n: int) -> dict[str, float]:
    """A league's measured split pulled toward the common prior by ``n / (n + PITCHER_TOOL_SPLIT_N0)``."""
    w = n / (n + PITCHER_TOOL_SPLIT_N0)
    return {k: round(w * float(measured[k]) + (1.0 - w) * v, 5) for k, v in PITCHER_TOOL_SPLIT_PRIOR.items()}


def measure(units: Sequence[Unit], rows: Mapping[int, Sequence[Row]], step: float) -> Optional[dict[str, Any]]:
    """The league's pitcher tool split from its player-years, or None when there are too few (or no rows to draw from).

    ``rows`` are the joint rows the path tables draw, by age. Returns the measured values, the player-year count and the
    final (shrunk) values the evaluation reads."""
    if not rows or any(not v for v in rows.values()):
        return None
    us = hts.trim_units(units)
    if len(us) < MIN_UNITS:
        return None
    d_obs = tool_d(us)
    d_rows = tool_d(hts.trim_units(simulate(us, rows, zero_split(), step, FIT_REPS, 7)))
    resid = [a - b for a, b in zip(d_obs, d_rows)]
    mr = sum(resid) / 3.0
    shifts = [(x - mr) / 1.5 for x in resid]           # zero-sum; 1.5 = a tool's weight against the other two
    se, pair, block = fit_spreads(us, rows, shifts, step)
    measured = _measured_split(se, pair, block, shifts)
    final = shrink(measured, len(us))
    return {"status": "learned", "n": len(us), "step": step, "r_obs": [round(x, 4) for x in cross_r(us)],
            "d_obs": [round(x, 5) for x in d_obs], "d_rows": [round(x, 5) for x in d_rows],
            "measured": {k: round(v, 5) for k, v in measured.items()}, **final}


def split_of(raw: Optional[Mapping[str, Any]]) -> dict[str, float]:
    """The split a league's stored ``development_rates.json`` gives (the common prior without a learned one)."""
    node = (((raw or {}).get("pitchers") or {}).get("pitcher_tools") or {})
    if node.get("status") == "learned" and all(k in node for k in PITCHER_TOOL_SPLIT_PRIOR):
        return {k: float(node[k]) for k in PITCHER_TOOL_SPLIT_PRIOR}
    return prior_split()


def tool_paths(table: Any, split: Mapping[str, float], reps: int = TOOL_REPS) -> list[list[float]]:
    """Each tool's progress ``F`` (limited to [0, 1]) on every path of ``table`` (one pitcher's rows) and ``reps`` draws of
    the tool terms: ``out[t]`` has ``table.n * reps`` values, path-major. The rows are shared, so the mean over the tools
    follows the row's progress, and a zero split reproduces ``table.progress``."""
    rng = random.Random(20261215 + 31 * table.start_age + 7 * table.years)
    out: list[list[float]] = [[] for _ in range(3)]
    shares = shares_fn(split)
    for p in range(table.n):
        for _ in range(reps):
            f, keep = [0.0] * 3, [1.0] * 3
            for y in range(table.years):
                row = table.draws[y][p]
                gt = shares(row, rng)
                for t in range(3):
                    f[t] += gt[t] * keep[t]
                    keep[t] *= 1.0 + row[2 * t + 1] - gt[t]
            for t in range(3):
                out[t].append(max(0.0, min(1.0, f[t])))
    return out
