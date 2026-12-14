"""§7h: ``shares_fn`` gives the same shares and uses the same draws as ``tool_shares`` (the simulation relies on both)."""

from __future__ import annotations

import random

import pytest

from statsplusplus.evaluation import hitter_tool_split as hts
from statsplusplus.evaluation import pitcher_tool_split as pts
from statsplusplus.evaluation.constants import HITTER_TOOL_SPLIT_PRIOR, PITCHER_TOOL_SPLIT_PRIOR


def _splits(prior, zero_keys):
    out = [dict(prior), {k: 0.0 for k in prior}]
    for key in zero_keys:                                   # each term switched off alone
        out.append(dict(prior, **{key: 0.0}))
    out.append({k: (v * 2.5 if "sigma" in k or "block" in k else v) for k, v in prior.items()})
    return out


@pytest.mark.parametrize("split", _splits(HITTER_TOOL_SPLIT_PRIOR, ("sigma", "sigma_block", "power_shift")))
def test_hitter_closure_matches_tool_shares(split):
    a, b = random.Random(5), random.Random(5)
    shares = hts.shares_fn(split)
    g_rng = random.Random(9)
    for _ in range(300):
        g = g_rng.uniform(-0.2, 1.2)
        assert shares(g, a) == hts.tool_shares(g, split, b)
    assert a.random() == b.random()                          # the same number of draws


@pytest.mark.parametrize("split", _splits(PITCHER_TOOL_SPLIT_PRIOR, tuple(PITCHER_TOOL_SPLIT_PRIOR)))
def test_pitcher_closure_matches_tool_shares(split):
    a, b = random.Random(5), random.Random(5)
    shares = pts.shares_fn(split)
    g_rng = random.Random(9)
    for _ in range(300):
        row = tuple(g_rng.uniform(-0.2, 1.2) if i % 2 == 0 else g_rng.uniform(0.0, 0.5) for i in range(6))
        assert shares(row, a) == pts.tool_shares(row, split, b)
    assert a.random() == b.random()


def test_band_index_cache_keeps_the_answers():
    assert [hts.band_index(a) for a in range(14, 40)] == [hts.band_index.__wrapped__(a) for a in range(14, 40)]
