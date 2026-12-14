"""How a hitter's five bat tools develop apart from the bat unit (finalization §6z7; pure, no I/O; display only).

The path engine moves the bat unit with one share of the gap per year. The tools only partly move together, and power closes
slower (§6z6), so each tool takes the unit's drawn row plus a term of its own:

    g_t = g_unit + shift_t + e_t - mean(e),    e_t ~ N(0, sigma),  plus one N(0, sigma_block) term on contact and avoid K

with the revision share of the row unchanged. ``shift`` is zero-sum over the five tools (power slower, the other four share
the offset) and ``mean(e)`` is taken over the five tools, so the mean of the tools' yearly shares equals the unit's and the
bat-unit WAR distribution (FV, Upside, Bust, surplus) does not move.

The measurement (``measure``) takes player-years of the five tools' one-year changes, builds the cross-tool correlation and the
power shift from them and fits ``sigma`` and ``sigma_block`` so that the rows drawn through the model, rounded to the league's
rating grid, show the observed cross-tool correlation (the other nine pairs, and the contact / avoid K pair).
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from functools import lru_cache
from itertools import combinations
from typing import Any, Callable, Mapping, Optional, Sequence

from statsplusplus.config.ratings import raw_point_grade
from statsplusplus.evaluation.constants import (
    HITTER_TOOL_SHIFT_SHARE, HITTER_TOOL_SPLIT_N0, HITTER_TOOL_SPLIT_PRIOR, PITCHER_JOINT_BANDS,
)

TOOLS: tuple[str, ...] = ("contact", "gap", "power", "eye", "avoidk")
CONTACT, GAP, POWER, EYE, AVOIDK = range(5)
RATING_COLUMNS: dict[str, str] = {"contact": "cntct", "gap": "gap", "power": "pow", "eye": "eye", "avoidk": "ks"}
PAGE_KEYS: dict[str, str] = {"hit": "contact", "gap": "gap", "power": "power", "eye": "eye", "krate": "avoidk"}
PAIRS = list(combinations(range(5), 2))
CA_PAIR = PAIRS.index((CONTACT, AVOIDK))

SIGMA_GRID = (0.0, 0.04, 0.08, 0.12, 0.16, 0.20, 0.24, 0.28)
BLOCK_GRID = (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40)
FIT_REPS = 8
MIN_UNITS = 200            # player-years needed to measure a league (fewer: the common prior)
TRIM_TOP = 0.01
GAP_BAND_EDGES = (8.0, 15.0)
TOOL_REPS = 8              # draws of the tool terms per development path

# One player-year: (pid, age, ((tool, gap, change in the rating), ...)); ratings on the 20-80 scale.
Unit = tuple[int, int, tuple[tuple[int, float, float], ...]]


def rating_step(scale: str) -> float:
    """The grid a league's ratings move on, in 20-80 points: 5 on the 20-80 scale (every rating a multiple of 5), else one
    raw point of the scale."""
    return 5.0 if scale == "20-80" else raw_point_grade(scale)


@lru_cache(maxsize=None)
def band_index(age: int) -> int:
    for i, (lo, hi) in enumerate(PITCHER_JOINT_BANDS):
        if lo <= age <= hi:
            return i
    return 0 if age < PITCHER_JOINT_BANDS[0][0] else len(PITCHER_JOINT_BANDS) - 1


def trim_units(units: Sequence[Unit]) -> list[Unit]:
    """Drop tool rows whose share is above the top ``TRIM_TOP`` of their age band x tool (once); keep units with 3+ tools."""
    cells: dict[tuple[int, int], list[float]] = defaultdict(list)
    for _, age, rows in units:
        b = band_index(age)
        for t, gap, dl in rows:
            cells[(b, t)].append(dl / gap)
    cut = {k: sorted(v)[min(len(v) - 1, int((1.0 - TRIM_TOP) * len(v)))] for k, v in cells.items()}
    out: list[Unit] = []
    for pid, age, rows in units:
        b = band_index(age)
        kept = tuple((t, gap, dl) for t, gap, dl in rows if dl / gap <= cut[(b, t)])
        if len(kept) >= 3:
            out.append((pid, age, kept))
    return out


def cross_tool_r(units: Sequence[Unit]) -> tuple[float, float]:
    """(mean r of the nine pairs without contact / avoid K, r of contact / avoid K) of the tools' shares, each tool's share
    taken from its age band's mean."""
    cells: dict[tuple[int, int], list[float]] = defaultdict(list)
    for _, age, rows in units:
        for t, gap, dl in rows:
            cells[(band_index(age), t)].append(dl / gap)
    mean = {k: sum(v) / len(v) for k, v in cells.items()}
    var, nv = [0.0] * 5, [0] * 5
    cov, nc = [0.0] * len(PAIRS), [0] * len(PAIRS)
    for _, age, rows in units:
        b = band_index(age)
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
    return (sum(rs) - rs[CA_PAIR]) / (len(PAIRS) - 1), rs[CA_PAIR]


def power_d(units: Sequence[Unit]) -> float:
    """Power's gap-weighted yearly share minus the other four tools', standardised over age band x gap band cells (weights:
    power's share of its own gap by cell). Negative: power closes slower."""
    acc: dict[tuple[int, int, bool], list[float]] = defaultdict(lambda: [0.0, 0.0])
    for _, age, rows in units:
        for t, gap, dl in rows:
            gb = sum(1 for e in GAP_BAND_EDGES if gap >= e)
            a = acc[(band_index(age), gb, t == POWER)]
            a[0] += gap
            a[1] += dl
    total = d = 0.0
    for (b, gb, is_p), (g, _) in list(acc.items()):
        if not is_p or g <= 0:
            continue
        o = acc.get((b, gb, False))
        if o is None or o[0] <= 0:
            continue
        total += g
        d += g * (acc[(b, gb, True)][1] / g - o[1] / o[0])
    return d / total if total > 0 else 0.0


def shifts_for(power_shift: float) -> list[float]:
    """Yearly share shifts of the five tools: power's, the other four equal and opposite (the sum is zero)."""
    o = -power_shift / 4.0
    return [o, o, power_shift, o, o]


def tool_shares(g: float, split: Mapping[str, float], rng: random.Random) -> list[float]:
    """The five tools' shares for the unit share ``g`` (mean over the tools = ``g`` plus the zero-sum shifts)."""
    se, sb = split["sigma"], split["sigma_block"]
    e = [rng.gauss(0.0, se) if se > 0 else 0.0 for _ in range(5)]
    if sb > 0:
        b = rng.gauss(0.0, sb)
        e[CONTACT] += b
        e[AVOIDK] += b
    m = sum(e) / 5.0
    sh = shifts_for(split["power_shift"])
    return [g + sh[t] + e[t] - m for t in range(5)]


def shares_fn(split: Mapping[str, float]) -> Callable[[float, random.Random], list[float]]:
    """``tool_shares`` for one split as a closure: the same draws in the same order and the same arithmetic, with the split's
    lookups made once (the simulation and the tool paths call it millions of times)."""
    se, sb = split["sigma"], split["sigma_block"]
    s0, s1, s2, s3, s4 = shifts_for(split["power_shift"])

    def shares(g: float, rng: random.Random) -> list[float]:
        gauss = rng.gauss
        if se > 0:
            e0, e1, e2, e3, e4 = gauss(0.0, se), gauss(0.0, se), gauss(0.0, se), gauss(0.0, se), gauss(0.0, se)
        else:
            e0 = e1 = e2 = e3 = e4 = 0.0
        if sb > 0:
            b = gauss(0.0, sb)
            e0 += b
            e4 += b
        m = sum([e0, e1, e2, e3, e4]) / 5.0
        return [g + s0 + e0 - m, g + s1 + e1 - m, g + s2 + e2 - m, g + s3 + e3 - m, g + s4 + e4 - m]
    return shares


def simulate(units: Sequence[Unit], shared: Mapping[int, Sequence[float]], split: Mapping[str, float], step: float,
             reps: int, seed: int) -> list[Unit]:
    """Each observed player-year ``reps`` times: a unit share from its age band's rows, the tools' shares through ``split``,
    each tool's change rounded to the league's grid with an independent uniform phase."""
    rng = random.Random(seed)
    out: list[Unit] = []
    lo, hi = min(shared), max(shared)
    shares = shares_fn(split)
    for pid, age, rows in units:
        pool = shared[min(hi, max(lo, age))]
        for r in range(reps):
            gt = shares(pool[int(rng.random() * len(pool))], rng)
            out.append(((pid * 64) + r, age, tuple(
                (t, gap, step * math.floor(rng.random() + gt[t] * gap / step)) for t, gap, _ in rows)))
    return out


def fit_spreads(units: Sequence[Unit], shared: Mapping[int, Sequence[float]], power_shift: float, step: float
                ) -> tuple[float, float]:
    """(sigma, sigma_block): the grid point whose rounded simulation is nearest (squared error) to the observed mean r of
    the nine other pairs and the observed contact / avoid K r."""
    r9_obs, ca_obs = cross_tool_r(units)

    def sim_r(se: float, sb: float) -> tuple[float, float]:
        s = trim_units(simulate(units, shared, {"sigma": se, "sigma_block": sb, "power_shift": power_shift}, step, FIT_REPS, 7))
        return cross_tool_r(s)
    best = min(((sim_r(x, y), x, y) for x in SIGMA_GRID for y in BLOCK_GRID),
               key=lambda c: (c[0][0] - r9_obs) ** 2 + (c[0][1] - ca_obs) ** 2)
    se, sb = best[1], best[2]
    return se, sb


def shrink(measured: Mapping[str, float], n: int) -> dict[str, float]:
    """A league's measured split pulled toward the common prior by ``n / (n + HITTER_TOOL_SPLIT_N0)``."""
    w = n / (n + HITTER_TOOL_SPLIT_N0)
    return {k: round(w * float(measured[k]) + (1.0 - w) * v, 5) for k, v in HITTER_TOOL_SPLIT_PRIOR.items()}


def measure(units: Sequence[Unit], shared: Mapping[int, Sequence[float]], step: float) -> Optional[dict[str, Any]]:
    """The league's tool split from its player-years, or None when there are too few (or no unit rows to draw from).

    ``shared`` are the unit rows' yearly shares by age (the rows the path tables draw at that age). Returns the measured values, the player-year
    count, and the final (shrunk) ``sigma`` / ``sigma_block`` / ``power_shift`` the evaluation reads."""
    if not shared or any(not v for v in shared.values()):
        return None
    us = trim_units(units)
    if len(us) < MIN_UNITS:
        return None
    d = power_d(us)
    shift = HITTER_TOOL_SHIFT_SHARE * d
    se, sb = fit_spreads(us, shared, shift, step)
    r9, ca = cross_tool_r(us)
    final = shrink({"sigma": se, "sigma_block": sb, "power_shift": shift}, len(us))
    return {"status": "learned", "n": len(us), "step": step, "power_d": round(d, 5), "r_other": round(r9, 4),
            "r_contact_avoidk": round(ca, 4), "measured": {"sigma": se, "sigma_block": sb, "power_shift": round(shift, 5)},
            **final}


def prior_split() -> dict[str, float]:
    return dict(HITTER_TOOL_SPLIT_PRIOR)


def split_of(raw: Optional[Mapping[str, Any]]) -> dict[str, float]:
    """The split a league's stored ``development_rates.json`` gives (the common prior without a learned one)."""
    node = (((raw or {}).get("hitters") or {}).get("hitter_tools") or {})
    if node.get("status") == "learned" and all(k in node for k in HITTER_TOOL_SPLIT_PRIOR):
        return {k: float(node[k]) for k in HITTER_TOOL_SPLIT_PRIOR}
    return prior_split()


def tool_paths(table: Any, split: Mapping[str, float], reps: int = TOOL_REPS) -> list[list[float]]:
    """Each tool's progress ``F`` (limited above at 1) on every path of ``table`` (one bat-unit rating) and ``reps`` draws
    of the tool terms: ``out[t]`` has ``table.n * reps`` values, path-major. The unit's rows are shared, so the mean over the
    tools follows the unit's progress."""
    rng = random.Random(20261214 + 31 * table.start_age + 7 * table.years)
    out: list[list[float]] = [[] for _ in range(5)]
    shares = shares_fn(split)
    for p in range(table.n):
        for _ in range(reps):
            f, keep = [0.0] * 5, [1.0] * 5
            for y in range(table.years):
                g, r = table.draws[y][p][0], table.draws[y][p][1]
                gt = shares(g, rng)
                for t in range(5):
                    gx = min(gt[t], 1.0 + r)                       # a gap never goes negative (the engine's rule)
                    f[t] += gx * keep[t]
                    keep[t] *= 1.0 + r - gx
            for t in range(5):
                out[t].append(min(1.0, f[t]))
    return out


def reach_chance(shares: Sequence[float], gap: float, step: float) -> float:
    """Chance a tool's displayed rating ends within one point of its potential. The game shows ratings on a grid of ``step``:
    a share ``F`` of the gap moves the rating by ``step * floor(U + F * gap / step)`` (``U`` uniform), so a tool with a small
    gap needs one step, a large gap most of the gap. Averaged over the draws of ``shares``."""
    m = math.ceil(max(0.0, gap - 1.0) / step - 1e-9)
    total = 0.0
    for f in shares:
        x = max(0.0, min(1.0, f)) * gap / step
        total += max(0.0, min(1.0, x - m + 1.0))
    return total / len(shares)
