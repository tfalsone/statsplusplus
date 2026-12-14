"""§7h: the closure forms used in the display hot loops give the same floats as the per-call functions they replace."""

from __future__ import annotations

import math
import random

from statsplusplus.evaluation.facet_runs import saturate_war
from statsplusplus.evaluation.outcome_dist import (
    OUTCOME_RESIDUAL_BIN,
    convolve_residual,
    residual_offsets,
    saturator,
    unsaturate_war,
    unsaturator,
)
from tests.evaluation.test_outcome_dist import ANCHOR


def _wars() -> list[float]:
    rng = random.Random(7)
    return [rng.uniform(-6.0, 14.0) for _ in range(4000)] + [ANCHOR["sat_mid"], ANCHOR["sat_top"], ANCHOR["sat_bot"], 0.0]


def test_unsaturator_is_unsaturate_war():
    f = unsaturator(ANCHOR)
    assert all(f(w) == unsaturate_war(w, ANCHOR) for w in _wars())
    plain = unsaturator({"runs_per_win": 9.0})
    assert all(plain(w) == unsaturate_war(w, {"runs_per_win": 9.0}) == w for w in (-1.0, 0.0, 3.5))


def test_saturator_is_saturate_war():
    f = saturator(ANCHOR)
    assert all(f(w) == saturate_war(w, dict(ANCHOR)) for w in _wars())
    bare = saturator({"runs_per_win": 9.0})
    assert all(bare(w) == saturate_war(w, {"runs_per_win": 9.0}) for w in (-1.0, 0.0, 3.5))


def _reference_convolve(raw, sd, bend):
    """convolve_residual as written before §7h."""
    if sd <= 0.0:
        vals = sorted(bend(r) for r in raw)
        return tuple(vals), tuple([1.0 / len(vals)] * len(vals))
    width = OUTCOME_RESIDUAL_BIN * sd
    bins: dict[int, list[float]] = {}
    for r in raw:
        b = bins.setdefault(math.floor(r / width), [0.0, 0.0])
        b[0] += 1.0
        b[1] += r
    n, offs = float(len(raw)), residual_offsets()
    k = float(len(offs))
    pairs = sorted((bend(s / c + sd * z), c / (n * k)) for c, s in bins.values() for z in offs)
    return tuple(v for v, _ in pairs), tuple(w for _, w in pairs)


def test_convolve_residual_is_unchanged():
    rng = random.Random(11)
    bend = saturator(ANCHOR)
    for sd in (0.0, 0.3, 0.9, 2.5):
        for n in (1, 2, 40, 700):
            raw = [rng.uniform(-3.0, 9.0) for _ in range(n)]
            raw += raw[: n // 3]                              # repeated values: equal bins and tied outputs
            assert convolve_residual(raw, sd, bend) == _reference_convolve(raw, sd, bend)
    flat = [2.0] * 50
    assert convolve_residual(flat, 0.5, lambda x: 1.0) == _reference_convolve(flat, 0.5, lambda x: 1.0)   # all values tie
