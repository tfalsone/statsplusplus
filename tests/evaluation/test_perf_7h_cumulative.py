"""§7h: the running sums of an outcome distribution's weights are the loop's additions, in order."""

from __future__ import annotations

import random

from statsplusplus.models.outcome import EmpiricalOutcomeDist


def _dist(weights):
    n = len(weights)
    return EmpiricalOutcomeDist(0.0, 1.0, tuple(float(i) for i in range(n)), tuple(weights), 1.0, 2.0, 3.0)


def test_cumulative_matches_the_loop():
    rng = random.Random(4)
    for n in (1, 7, 300):
        w = [rng.random() / n for _ in range(n)]
        acc, want = 0.0, []
        for x in w:
            acc += x
            want.append(acc)
        assert _dist(w)._cumulative == tuple(want)
    assert _dist([0.5, -0.1, 0.6])._cumulative is None            # a negative weight: quantile scans instead
