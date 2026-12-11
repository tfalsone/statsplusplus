"""The one prospect ranking key: (fv_continuous, peak_war) descending."""
from __future__ import annotations

import sqlite3

from statsplusplus.data.evaluation_store import prospect_rank_key, prospect_rank_order, prospect_rank_score

ROWS = [("a", 35.0, -1.1), ("b", 35.0, -0.2), ("c", 41.0, 0.6), ("d", 35.0, None), ("e", None, None), ("f", 35.0, -0.7)]


def test_the_sql_fragment_python_key_and_scalar_agree():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE t (name TEXT, fv_continuous REAL, peak_war REAL)")
    c.executemany("INSERT INTO t VALUES (?, ?, ?)", ROWS)
    sql = [r[0] for r in c.execute(f"SELECT name FROM t x ORDER BY {prospect_rank_order('x')}")]
    py = [n for n, fv, pw in sorted(ROWS, key=lambda r: prospect_rank_key(r[1], r[2]))]
    assert sql[:5] == py[:5] == ["c", "b", "f", "a", "d"]       # equal FV is ordered by how far below replacement the mean sits
    scores = sorted([r for r in ROWS if r[2] is not None], key=lambda r: -prospect_rank_score(r[1], r[2]))
    assert [r[0] for r in scores] == ["c", "b", "f", "a"]


def test_the_fv_expression_can_be_replaced():
    assert prospect_rank_order("pf", fv_expr="fv_sort").startswith("fv_sort DESC")
    assert "pe.peak_war" in prospect_rank_order("pe")


def test_a_missing_expected_war_adds_nothing_to_the_score():
    assert prospect_rank_score(35.0, None) == 35.0 and prospect_rank_score(None, None) == 0.0
    assert prospect_rank_score(35.0, -1.0) < 35.0 < prospect_rank_score(35.0, 1.0)
