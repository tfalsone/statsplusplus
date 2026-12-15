"""§7h: the hoisted forms of the hot loops give exactly the results of the forms they replaced."""

from __future__ import annotations

import math
import random
from collections import defaultdict

from statsplusplus.evaluation import hitter_tool_split as hts
from statsplusplus.evaluation import pitcher_tool_split as pts
from statsplusplus.evaluation.constants import PITCHER_TOOL_SPLIT_PRIOR
from statsplusplus.evaluation.outcome_dist import saturator
from tests.evaluation.test_outcome_dist import ANCHOR


def test_saturator_many_is_the_elementwise_call():
    f = saturator(ANCHOR)
    rng = random.Random(3)
    wars = [rng.uniform(-6.0, 14.0) for _ in range(2000)] + [ANCHOR["sat_mid"]]
    assert f.many(wars) == [f(w) for w in wars]


def _units(n=400, seed=3):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        gaps = [rng.uniform(2.0, 30.0) for _ in range(3 + i % 3)]
        out.append((i, rng.randint(17, 27), tuple((t, g, 5.0 * rng.randint(0, 6)) for t, g in enumerate(gaps))))
    return out


def test_trim_units_matches_the_unhoisted_form():
    units = _units()
    cells = defaultdict(list)
    for _, age, rows in units:
        for t, gap, dl in rows:
            cells[(hts.band_index(age), t)].append(dl / gap)
    cut = {k: sorted(v)[min(len(v) - 1, int((1.0 - hts.TRIM_TOP) * len(v)))] for k, v in cells.items()}
    want = []
    for pid, age, rows in units:
        kept = tuple((t, gap, dl) for t, gap, dl in rows if dl / gap <= cut[(hts.band_index(age), t)])
        if len(kept) >= 3:
            want.append((pid, age, kept))
    assert hts.trim_units(units) == want


def test_pitcher_simulate_matches_the_min_max_form():
    units = [(i, a, tuple((t, g, d) for t, g, d in rows if t < 3)) for i, a, rows in _units(120)]
    rng0 = random.Random(1)
    rows = {a: [tuple(rng0.uniform(-0.1, 1.3) if k % 2 == 0 else rng0.uniform(0.0, 0.4) for k in range(6)) for _ in range(30)]
            for a in range(17, 28)}
    split = dict(PITCHER_TOOL_SPLIT_PRIOR, sigma=0.3)
    got = pts.simulate(units, rows, split, 5.0, 3, 7)
    rng = random.Random(7)
    want = []
    for pid, age, rs in units:
        for r in range(3):
            gt = pts.tool_shares(pts._pick(rows, age, rng), split, rng)
            want.append(((pid * 64) + r, age, tuple(
                (t, gap, 5.0 * math.floor(rng.random() + max(0.0, min(1.0, gt[t])) * gap / 5.0)) for t, gap, _ in rs)))
    assert got == want
