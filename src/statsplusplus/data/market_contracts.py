"""The market-contract set behind the league's dollars per WAR (finalization §6k).

The set is multi-year major-league contracts of players aged 28+ (past arbitration) whose first-year salary is above a
threshold scaled to the league minimum; with fewer than ``MIN_MARKET_CONTRACTS`` of those, every major-league contract
above the threshold. Each row carries the salary of the contract's CURRENT year (``current_year`` is a 0-based index
into ``salary_0..salary_14``; the first-year salary is only the set filter, as before).

Read by ``refresh`` (seed from last season's realized WAR) and ``evaluation_run`` (the rate from the model's expected WAR).
"""
from __future__ import annotations

from typing import Any, Optional

from statsplusplus.evaluation.constants import DEFAULT_MINIMUM_SALARY

MIN_MARKET_CONTRACTS = 30
_SALARY_COLS = ", ".join(f"c.salary_{i}" for i in range(15))


def salary_threshold(min_sal: Optional[int]) -> int:
    """Smallest first-year salary of a market contract, scaled from 5M by the league's minimum salary."""
    if not min_sal:
        return 5_000_000
    return max(round(5_000_000 * min_sal / DEFAULT_MINIMUM_SALARY), min_sal * 3)


def market_contracts(conn: Any, min_sal: Optional[int], skip: int = 0) -> dict[int, int]:
    """``{player_id: salary of the contract year index current_year + skip}`` over the market-contract set.

    ``skip`` is 1 once the regular season is over (``current_year`` still indexes the finished season, so the year the
    model values next is one later). A contract with no such year left is not in the result."""
    thr = salary_threshold(min_sal)
    sql = (f"SELECT p.player_id, c.years, c.current_year, {_SALARY_COLS} "
           "FROM contracts c JOIN players p ON c.player_id = p.player_id "
           "WHERE p.level = 1 AND c.is_major = 1 AND c.salary_0 >= ?")
    rows = conn.execute(sql + " AND c.years >= 2 AND p.age >= 28", (thr,)).fetchall()
    if len(rows) < MIN_MARKET_CONTRACTS:
        rows = conn.execute(sql, (thr,)).fetchall()
    out: dict[int, int] = {}
    for r in rows:
        i = int(r["current_year"] or 0) + skip
        if i < int(r["years"] or 0) and i < 15 and r[f"salary_{i}"]:
            out[int(r["player_id"])] = int(r[f"salary_{i}"])
    return out
