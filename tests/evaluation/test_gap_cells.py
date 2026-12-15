"""Arm G: growth and revision rows by age band x gap tercile (finalization STATUS 3ss / 3yy, commit 3)."""

from __future__ import annotations

import pytest

from statsplusplus.evaluation.constants import DEVELOPMENT_MIN_PLAYERS, GAP_CELL_N_Q
from statsplusplus.evaluation.gap_cells import build_cells, gap_cells_node, pack_obs, unpack_obs
from statsplusplus.evaluation.pitcher_dist import gap_revision_tables, table_for, tables_from_rows

AGES = range(17, 27)
ROWS = {a: ((0.10, -0.05), (0.20, 0.0), (0.30, -0.10)) for a in AGES}
EDGES = [6.0, 16.0]
REP = [2.0, 10.0, 22.0]


def _arm(cells: dict, gcells: dict) -> dict:
    return {"edges": [EDGES], "rep": [REP], "cells": [cells], "growth_cells": [gcells]}


def test_a_large_and_a_small_gap_prospect_at_the_same_age_draw_different_cells():
    q = lambda v: [v] * GAP_CELL_N_Q   # noqa: E731
    arm = _arm({"20-22|0": q(0.0), "20-22|2": q(-0.20)}, {"20-22|0": q(0.05), "20-22|2": q(0.35)})
    tables = gap_revision_tables(ROWS, arm, path_floor=False)
    small, large = table_for(tables, 20, (3.0,)), table_for(tables, 20, (25.0,))
    assert small.progress != large.progress
    # in the first year each path draws its starting band's cell (later years band by the gap left on the path)
    assert all(row[0] == pytest.approx(0.05) for row in small.draws[0])
    assert all(row[0] == pytest.approx(0.35) for row in large.draws[0])


def test_tables_built_on_first_read_equal_tables_built_directly_in_any_order():
    # The gap-band tables are built when first read (finalization STATUS 3zz: the team page re-prices a few pitchers);
    # each must equal a direct build of its own age and band, whatever was read before it.
    from itertools import product

    q = lambda v: [v] * GAP_CELL_N_Q   # noqa: E731
    arm = _arm({"20-22|0": q(0.0), "20-22|2": q(-0.20)}, {"20-22|0": q(0.05), "20-22|2": q(0.35)})
    keys = [(a, (b,)) for a, b in product(AGES, range(len(REP)))]
    reads = []
    for order in (keys, keys[::-1]):
        tables = gap_revision_tables(ROWS, arm, path_floor=False)
        reads.append({key: tables.by_combo[key[0]][key[1]] for key in order})
    first = gap_revision_tables(ROWS, arm, path_floor=False)
    direct = {(a, c): first.by_combo[a][c] for a, c in keys}
    assert reads[0] == reads[1] == direct
    for a in AGES:
        assert first[a] == first.by_combo[a][(1,)]           # tables[a] is the middle band
    assert set(AGES) <= set(first)
    assert set(first.by_combo[20]) == {(0,), (1,), (2,)}


def test_a_missing_cell_keeps_the_age_only_rows():
    tables = gap_revision_tables(ROWS, _arm({}, {}), path_floor=False)
    plain = tables_from_rows(ROWS, path_floor=False)
    for a in (17, 20, 24):
        for gap in (3.0, 10.0, 25.0):
            assert table_for(tables, a, (gap,)).progress == plain[a].progress


def _obs(n_players: int, age: int, band_gap: float, rev: float, growth: float, pid0: int = 0) -> list:
    return [(pid0 + i, age, band_gap, rev, 10.0, growth) for i in range(n_players)]


def test_a_cell_under_40_players_falls_back_to_the_age_only_row():
    own = _obs(DEVELOPMENT_MIN_PLAYERS, 20, 3.0, -0.1, 0.2) + _obs(DEVELOPMENT_MIN_PLAYERS - 1, 20, 25.0, -0.3, 0.4, 1000)
    cells = build_cells(own, [], EDGES, 1.0)
    assert "20-22|0" in cells and "20-22|2" not in cells
    assert cells["20-22|0"] == [-0.1] * GAP_CELL_N_Q
    growth = build_cells(own, [], EDGES, 1.0, val=5)
    assert growth["20-22|0"] == [0.2] * GAP_CELL_N_Q


def test_the_cell_mixes_own_and_prior_by_the_d1_weight():
    own = _obs(50, 21, 10.0, -0.4, 0.0)
    prior = _obs(50, 21, 10.0, 0.0, 0.0, 5000)
    cells = build_cells(own, prior, EDGES, 1 / 3)["20-22|1"]
    share_own = sum(1 for v in cells if v == -0.4) / len(cells)
    assert share_own == pytest.approx(1 / 3, abs=1 / GAP_CELL_N_Q)
    # a source under the threshold is dropped: own alone carries the cell
    assert build_cells(own, prior[:10], EDGES, 1 / 3)["20-22|1"] == [-0.4] * GAP_CELL_N_Q


def test_stored_observations_round_trip_exactly():
    obs = [(12, 19, 7.123456789012345, -0.1 / 3, 13.5, 0.2 / 7), (99999, 26, 0.0, 0.0, 1e-9, -1.0)]
    assert unpack_obs(pack_obs(obs)) == obs


def test_a_source_league_is_left_out_of_its_own_prior():
    prior = {"version": 1, "edges": {s: EDGES for s in ("bat", "stuff", "movement", "control")},
             "rep": {s: REP for s in ("bat", "stuff", "movement", "control")},
             "leagues": [{"league": "A"}, {"league": "B"}],
             "obs": {"A": {"bat": pack_obs(_obs(50, 21, 10.0, -0.4, 0.0))},
                     "B": {"bat": pack_obs(_obs(50, 21, 10.0, 0.0, 0.0, 5000))}}}
    as_a = gap_cells_node({}, {}, prior, "A")["hitter"]["cells"][0]["20-22|1"]
    as_other = gap_cells_node({}, {}, prior, None)["hitter"]["cells"][0]["20-22|1"]
    assert as_a == [0.0] * GAP_CELL_N_Q                  # B only
    assert -0.4 in as_other and 0.0 in as_other          # A and B
