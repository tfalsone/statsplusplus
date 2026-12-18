"""Service-time and control-period DB readers (moved out of evaluation/arb.py, #46).

All pure service-time / control-year math lives in ``statsplusplus.evaluation.arb``.
This module holds only the SQLite queries that load ``mlb_service_days`` and
game-count fallback totals.
"""

from __future__ import annotations

from typing import Any, Optional

from statsplusplus.evaluation.arb import (
    ServiceTime,
    _coerce_days,
    estimate_control_from_service,
    estimate_service_years_from_games,
    service_time_from_days,
)


def service_time(conn: Any, player_id: int) -> ServiceTime:
    """Resolve a player's MLB service time — the single source of truth.

    Reads cumulative ``mlb_service_days`` from the players table and derives every
    representation callers need (fractional years, completed years, display
    days). Falls back to the games-based heuristic only when the API provides no
    MLB service data.
    """
    row = conn.execute(
        "SELECT mlb_service_days FROM players WHERE player_id=?",
        (player_id,),
    ).fetchone()
    days = _coerce_days(row[0]) if row else None
    if days is not None:
        return service_time_from_days(days)

    est = _estimate_service_time_from_games(conn, player_id)
    return service_time_from_days(None, fallback_years=est)


def estimate_service_time(conn: Any, player_id: int) -> float:
    """Fractional MLB service years. Thin wrapper over ``service_time``."""
    return service_time(conn, player_id).years


def _estimate_service_time_from_games(conn: Any, player_id: int) -> float:
    """Estimate fractional MLB service years from games played."""
    bat_by_year: dict[int, int] = {
        row[0]: row[1]
        for row in conn.execute(
            "SELECT year, SUM(g) FROM mlb_batting_stats WHERE player_id=? AND split_id=1 GROUP BY year",
            (player_id,),
        ).fetchall()
    }
    pit_by_year: dict[int, tuple[int, int]] = {
        row[0]: (row[1], row[2])
        for row in conn.execute(
            "SELECT year, SUM(g), SUM(gs) FROM mlb_pitching_stats WHERE player_id=? AND split_id=1 GROUP BY year",
            (player_id,),
        ).fetchall()
    }
    return estimate_service_years_from_games(bat_by_year, pit_by_year)


def estimate_control(
    conn: Any,
    player_id: int,
    age: int,
    salary: int,
    min_sal: int,
    perpetual_arb: bool = False,
    bucket: Optional[str] = None,
) -> tuple[Optional[int], Optional[list[None]], int]:
    """Estimate remaining team control years and salary schedule."""
    svc = service_time(conn, player_id)
    return estimate_control_from_service(
        svc,
        age=age,
        salary=salary,
        min_sal=min_sal,
        perpetual_arb=perpetual_arb,
        bucket=bucket,
    )
