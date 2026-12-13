"""Per-tool hitter development (finalization §6z7): the measurement and the pure path terms."""
from __future__ import annotations

import random

import pytest

from statsplusplus.evaluation import hitter_tool_split as hts
from statsplusplus.evaluation.constants import HITTER_TOOL_SPLIT_N0, HITTER_TOOL_SPLIT_PRIOR
from statsplusplus.evaluation.service import default_hitter_path_tables

SHARED = {a: [0.02 * i for i in range(12)] for a in range(17, 27)}


def _units(split, n=500, seed=3):
    rng = random.Random(seed)
    base = [(i, 19 + i % 4, tuple((t, 10.0 + 5 * (i % 3), 0.0) for t in range(5))) for i in range(n)]
    return hts.simulate(base, SHARED, split, 5.0, 1, seed + rng.randrange(5))


def test_rating_step_follows_the_league_grid():
    assert hts.rating_step("20-80") == 5.0
    assert hts.rating_step("1-100") == pytest.approx(0.6)


def test_contact_and_avoid_k_are_strongly_linked_with_the_block_term():
    flat = {"sigma": 0.1, "sigma_block": 0.0, "power_shift": 0.0}
    block = {"sigma": 0.1, "sigma_block": 0.3, "power_shift": 0.0}
    _, ca0 = hts.cross_tool_r(hts.trim_units(_units(flat, 1500)))
    r9, ca = hts.cross_tool_r(hts.trim_units(_units(block, 1500)))
    assert ca > ca0 + 0.1 and ca > r9 + 0.1


def test_power_shift_is_measured_as_negative():
    us = _units({"sigma": 0.05, "sigma_block": 0.0, "power_shift": -0.04}, 1500)
    assert hts.power_d(us) < -0.03


def test_measure_returns_a_shrunk_split_and_none_when_thin():
    us = _units({"sigma": 0.12, "sigma_block": 0.15, "power_shift": -0.02}, 600)
    m = hts.measure(us, SHARED, 5.0)
    assert m is not None and m["status"] == "learned" and m["n"] > 200
    w = m["n"] / (m["n"] + HITTER_TOOL_SPLIT_N0)
    for k, v in HITTER_TOOL_SPLIT_PRIOR.items():
        assert m[k] == pytest.approx(w * m["measured"][k] + (1 - w) * v, abs=1e-4)
    assert hts.measure(us[:100], SHARED, 5.0) is None
    assert hts.measure(us, {}, 5.0) is None


def test_split_of_falls_back_to_the_prior():
    assert hts.split_of(None) == HITTER_TOOL_SPLIT_PRIOR
    raw = {"hitters": {"hitter_tools": {"status": "learned", "sigma": 0.1, "sigma_block": 0.2, "power_shift": -0.01}}}
    assert hts.split_of(raw)["sigma"] == 0.1


def test_tool_paths_keep_the_unit_mean():
    table = default_hitter_path_tables()[19]
    f = hts.tool_paths(table, HITTER_TOOL_SPLIT_PRIOR, reps=2)
    n = table.n
    mean_tools = sum(sum(col) for col in f) / (5 * len(f[0]))
    mean_unit = sum(min(1.0, r[0]) for r in table.progress) / n
    assert mean_tools == pytest.approx(mean_unit, abs=0.02)
    # power is slower, and the tools differ path by path
    assert sum(f[hts.POWER]) < sum(f[hts.GAP])
    assert f[hts.CONTACT][:50] != f[hts.GAP][:50]


def test_smaller_gap_reaches_potential_more_often_on_the_grid():
    shares = [0.5] * 10 + [0.9] * 10
    assert hts.reach_chance(shares, 5.0, 5.0) > hts.reach_chance(shares, 10.0, 5.0) > hts.reach_chance(shares, 25.0, 5.0)
    assert hts.reach_chance([1.0], 25.0, 5.0) == 1.0


def test_contact_and_avoid_k_paths_move_together_more_than_other_pairs():
    table = default_hitter_path_tables()[19]
    raw = hts.tool_paths(table, HITTER_TOOL_SPLIT_PRIOR, reps=2)
    mean = [sum(c) / 5 for c in zip(*raw)]
    f = [[x - m for x, m in zip(col, mean)] for col in raw]          # what is left of each tool beside the unit

    def corr(a, b):
        n = len(a)
        ma, mb = sum(a) / n, sum(b) / n
        cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
        return cov / (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
    assert corr(f[hts.CONTACT], f[hts.AVOIDK]) > corr(f[hts.GAP], f[hts.EYE]) + 0.1
