"""Per-tool pitcher development (finalization §7f): the measurement and the pure path terms."""
from __future__ import annotations

import random

import pytest

from statsplusplus.evaluation import hitter_tool_split as hts
from statsplusplus.evaluation import pitcher_dist as pd
from statsplusplus.evaluation import pitcher_tool_split as pts
from statsplusplus.evaluation.constants import PITCHER_TOOL_SPLIT_N0, PITCHER_TOOL_SPLIT_PRIOR
from statsplusplus.models.development import PitcherToolRates
from tests.evaluation.test_pitcher_dist import _rows

ROWS = {a: [(0.02 * i, 0.0, 0.02 * ((i * 5) % 12), 0.0, 0.02 * ((i * 7) % 12), 0.0) for i in range(12)] for a in range(17, 27)}


def _units(split, n=700, seed=3):
    base = [(i, 19 + i % 4, tuple((t, 10.0 + 5 * (i % 3), 0.0) for t in range(3))) for i in range(n)]
    return pts.simulate(base, ROWS, split, 5.0, 1, seed)


def test_zero_split_gives_the_rows_own_shares():
    row = (0.3, 0.0, 0.1, 0.0, 0.5, 0.1)
    assert pts.tool_shares(row, pts.zero_split(), random.Random(1)) == [0.3, 0.1, 0.5]


def test_shares_keep_the_row_mean_and_are_capped_at_one_plus_r():
    row = (0.3, 0.0, 0.1, 0.0, 0.5, 0.0)
    rng = random.Random(2)
    sp = dict(PITCHER_TOOL_SPLIT_PRIOR, sigma=0.01)
    for _ in range(50):
        got = pts.tool_shares(row, sp, rng)
        assert sum(got) / 3 == pytest.approx(0.3, abs=0.05)
    top = (1.0, 0.0, 1.0, 0.0, 1.0, 0.0)
    assert max(pts.tool_shares(top, dict(PITCHER_TOOL_SPLIT_PRIOR, sigma=0.2), random.Random(3))) <= 1.0


def test_block_term_links_its_pair():
    flat = dict(pts.zero_split(), sigma=0.1)
    block = dict(flat, block_sc=0.3)
    r0 = pts.cross_r(hts.trim_units(_units(flat, 2000)))
    r1 = pts.cross_r(hts.trim_units(_units(block, 2000)))
    assert r1[1] > r0[1] + 0.1                      # the block pair rises; the centring pulls the other two pairs down
    assert r1[0] < r0[0] and r1[2] < r0[2]


def test_measure_returns_a_shrunk_split_and_none_when_thin():
    us = _units(dict(pts.zero_split(), sigma=0.12, block_sc=0.15), 700)
    m = pts.measure(us, ROWS, 5.0)
    assert m is not None and m["status"] == "learned" and m["n"] > 200
    w = m["n"] / (m["n"] + PITCHER_TOOL_SPLIT_N0)
    for k, v in PITCHER_TOOL_SPLIT_PRIOR.items():
        assert m[k] == pytest.approx(w * m["measured"][k] + (1 - w) * v, abs=1e-4)
    assert sum(m["measured"][k] for k in pts.SHIFT_KEYS) == pytest.approx(0.0, abs=1e-4)
    assert pts.measure(us[:100], ROWS, 5.0) is None
    assert pts.measure(us, {}, 5.0) is None


def test_split_of_falls_back_to_the_prior():
    assert pts.split_of(None) == PITCHER_TOOL_SPLIT_PRIOR
    stored = dict(PITCHER_TOOL_SPLIT_PRIOR, status="learned", sigma=0.07)
    assert pts.split_of({"pitchers": {"pitcher_tools": stored}})["sigma"] == 0.07
    assert pts.split_of({"pitchers": {"pitcher_tools": {}}}) == PITCHER_TOOL_SPLIT_PRIOR


def _table():
    rates = PitcherToolRates("hra", "prior_only", {}, {"17-19": _rows(3, seed=1), "20-22": _rows(3, seed=2),
                                                         "23-24": _rows(3, seed=3), "25-26": _rows(3, seed=4)}, {})
    return pd.table_for(pd.path_tables(rates, n_paths=128), 20)


def test_zero_split_paths_reproduce_the_tables_progress():
    table = _table()
    f = pts.tool_paths(table, pts.zero_split(), reps=2)
    for t in range(3):
        for p in range(table.n):
            assert f[t][2 * p] == pytest.approx(table.progress[p][t], abs=1e-9)
            assert f[t][2 * p + 1] == pytest.approx(table.progress[p][t], abs=1e-9)


def test_tool_paths_keep_the_row_mean_and_differ_by_tool():
    table = _table()
    f = pts.tool_paths(table, PITCHER_TOOL_SPLIT_PRIOR, reps=2)
    mean_tools = sum(sum(c) for c in f) / (3 * len(f[0]))
    mean_row = sum(sum(r) for r in table.progress) / (3 * table.n)
    assert mean_tools == pytest.approx(mean_row, abs=0.02)
    assert f[0][:40] != f[1][:40]
