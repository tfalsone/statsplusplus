"""Typed readers of the stored evaluation tables (Phase R, step R5).

The only place outside the batch that names ``player_evaluation``, ``prospect_fv``,
``player_surplus`` and ``player_value_path``. Pages and CLI tools read stored
evaluations here; ``tests/test_architecture.py`` counts the string constants in
``web/`` and ``scripts/`` that still name those tables (a ratchet that only goes down).

Single and batch readers return the typed models of ``models.player_evaluation``. Every
reader takes ``eval_date=None`` for "the latest stored evaluation".
"""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable, Optional

from statsplusplus.models.player_evaluation import (
    PlayerEvaluation, ProspectRow, SurplusRow, YearValue,
)

_EVAL_COLS = (
    "player_id, eval_date, name, bucket, age, level, team_id, parent_team_id, composite, ceiling, "
    "fv, fv_str, fv_continuous, risk, tool_war, stat_war, stat_confidence, peak_war, surplus, "
    "surplus_yr1, years_control, ctrl_type, fv_if_works, bust_pct, star_pct"
)
_PROSPECT_COLS = ("player_id, eval_date, fv, fv_str, level, bucket, prospect_surplus, risk, fv_continuous, "
                  "fv_if_works, bust_pct, star_pct")
_SURPLUS_COLS = ("player_id, eval_date, name, bucket, age, ovr, fv, fv_str, surplus, surplus_yr1, "
                 "level, team_id, parent_team_id")


# ---------------------------------------------------------------------------
# Evaluation dates
# ---------------------------------------------------------------------------

def latest_evaluation_date(conn: Any) -> Optional[str]:
    """Date of the stored evaluation (``player_evaluation``), or None when nothing is stored."""
    date: Optional[str] = conn.execute("SELECT MAX(eval_date) FROM player_evaluation").fetchone()[0]
    return date


def latest_prospect_date(conn: Any) -> Optional[str]:
    """Latest ``eval_date`` of the prospect view."""
    date: Optional[str] = conn.execute("SELECT MAX(eval_date) FROM prospect_fv").fetchone()[0]
    return date


def latest_surplus_date(conn: Any) -> Optional[str]:
    """Latest ``eval_date`` of the MLB-player view."""
    date: Optional[str] = conn.execute("SELECT MAX(eval_date) FROM player_surplus").fetchone()[0]
    return date


# ---------------------------------------------------------------------------
# Single and batch readers
# ---------------------------------------------------------------------------

def _evaluation(row: Any) -> PlayerEvaluation:
    return PlayerEvaluation(*tuple(row))


def get_evaluation(conn: Any, player_id: int, eval_date: Optional[str] = None) -> Optional[PlayerEvaluation]:
    """The stored evaluation of one player (without its value path), or None."""
    if eval_date is None:
        row = conn.execute(f"SELECT {_EVAL_COLS} FROM player_evaluation WHERE player_id=? "
                           "ORDER BY eval_date DESC LIMIT 1", (player_id,)).fetchone()
    else:
        row = conn.execute(f"SELECT {_EVAL_COLS} FROM player_evaluation WHERE player_id=? AND eval_date=?",
                           (player_id, eval_date)).fetchone()
    return _evaluation(row) if row is not None else None


def get_evaluations(
    conn: Any, player_ids: Iterable[int], eval_date: Optional[str] = None,
) -> dict[int, PlayerEvaluation]:
    """Stored evaluations of many players (latest evaluation date unless given), keyed by player id."""
    ids = list(player_ids)
    ed = eval_date if eval_date is not None else latest_evaluation_date(conn)
    out: dict[int, PlayerEvaluation] = {}
    for k in range(0, len(ids), 500):
        chunk = ids[k:k + 500]
        for row in conn.execute(
                f"SELECT {_EVAL_COLS} FROM player_evaluation WHERE eval_date=? "
                f"AND player_id IN ({','.join('?' * len(chunk))})", (ed, *chunk)):
            ev = _evaluation(row)
            out[ev.player_id] = ev
    return out


def get_path(conn: Any, player_id: int, eval_date: Optional[str] = None) -> list[YearValue]:
    """The stored per-year value path of one player (empty when none)."""
    ed = eval_date if eval_date is not None else latest_evaluation_date(conn)
    rows = conn.execute(
        "SELECT year_index, season, age, war, salary, value, surplus, COALESCE(war_rate, war) "
        "FROM player_value_path "
        "WHERE player_id=? AND eval_date=? ORDER BY year_index", (player_id, ed)).fetchall()
    return [YearValue(*tuple(r)) for r in rows]


def season_war_rates(conn: Any, season: int, eval_date: Optional[str] = None) -> dict[int, float]:
    """Full-season talent WAR (``war_rate``) of every player with a stored path, for ``season``.

    A player whose path does not cover ``season`` takes the nearest season on his path (a prospect
    before his ETA, the first path season; ties go to the earlier season).
    """
    ed = eval_date if eval_date is not None else latest_evaluation_date(conn)
    best: dict[int, tuple[tuple[int, int], float]] = {}
    for pid, sn, wr in conn.execute(
            "SELECT player_id, season, COALESCE(war_rate, war) FROM player_value_path WHERE eval_date=?", (ed,)):
        key = (abs(sn - season), sn)
        if pid not in best or key < best[pid][0]:
            best[pid] = (key, wr or 0.0)
    return {pid: v for pid, (_, v) in best.items()}


def get_prospect(conn: Any, player_id: int, eval_date: Optional[str] = None) -> Optional[ProspectRow]:
    """The player's row in the prospect view (age <= 25, stat confidence < 0.5, graded), or None."""
    ed = eval_date if eval_date is not None else latest_prospect_date(conn)
    row = conn.execute(f"SELECT {_PROSPECT_COLS} FROM prospect_fv WHERE player_id=? AND eval_date=?",
                       (player_id, ed)).fetchone()
    return ProspectRow(*tuple(row)) if row is not None else None


def get_surplus(conn: Any, player_id: int, eval_date: Optional[str] = None) -> Optional[SurplusRow]:
    """The player's row in the MLB-player view, or None."""
    ed = eval_date if eval_date is not None else latest_surplus_date(conn)
    row = conn.execute(f"SELECT {_SURPLUS_COLS} FROM player_surplus WHERE player_id=? AND eval_date=?",
                       (player_id, ed)).fetchone()
    return SurplusRow(*tuple(row)) if row is not None else None


def graded_evaluations(conn: Any, eval_date: Optional[str] = None) -> dict[int, PlayerEvaluation]:
    """Every stored evaluation that carries an FV grade (latest date unless given), keyed by player id."""
    ed = eval_date if eval_date is not None else latest_evaluation_date(conn)
    return {ev.player_id: ev for ev in (
        _evaluation(r) for r in conn.execute(
            f"SELECT {_EVAL_COLS} FROM player_evaluation WHERE eval_date=? AND fv IS NOT NULL", (ed,)))}


def get_graded_evaluation(conn: Any, player_id: int) -> Optional[PlayerEvaluation]:
    """The player's latest stored evaluation that carries an FV grade, or None."""
    row = conn.execute(f"SELECT {_EVAL_COLS} FROM player_evaluation WHERE player_id=? AND fv IS NOT NULL "
                       "ORDER BY eval_date DESC LIMIT 1", (player_id,)).fetchone()
    return _evaluation(row) if row is not None else None


def get_outcome_points(conn: Any, player_id: int) -> Optional[tuple[float, float, list[float]]]:
    """A pitcher prospect's stored outcome distribution ``(floor, ceiling, mid-quantiles)`` at the latest evaluation
    date, or None (no row, or a league DB from before the table)."""
    import json
    try:
        row = conn.execute(
            "SELECT floor_war, ceiling_war, points FROM player_outcome_points WHERE player_id = ? "
            "ORDER BY eval_date DESC LIMIT 1", (player_id,)).fetchone()
    except Exception:
        return None
    if row is None or row[2] is None:
        return None
    return float(row[0]), float(row[1]), [float(v) for v in json.loads(row[2])]


def stored_bucket(conn: Any, player_id: int) -> Optional[str]:
    """Bucket of the player's stored evaluation (MLB view first, then the prospect view), or None."""
    row = conn.execute(
        "SELECT bucket FROM player_surplus WHERE player_id=? "
        "UNION ALL SELECT bucket FROM prospect_fv WHERE player_id=? LIMIT 1", (player_id, player_id)).fetchone()
    return row[0] if row else None


def rookie_eligible_ids(conn: Any, surplus_date: str, prospect_date: str) -> set[int]:
    """Ids present in both the MLB view and the prospect view (rookie-eligible MLB players)."""
    rows = conn.execute(
        "SELECT ps.player_id FROM player_surplus ps JOIN prospect_fv pf ON ps.player_id = pf.player_id "
        "WHERE ps.eval_date = ? AND pf.eval_date = ?", (surplus_date, prospect_date)).fetchall()
    return {r[0] for r in rows}


def evaluation_records(conn: Any, eval_date: Optional[str] = None) -> list[dict[str, Any]]:
    """Every stored evaluation as a column-name dict (latest date unless given), for research scripts."""
    ed = eval_date if eval_date is not None else latest_evaluation_date(conn)
    cur = conn.execute(f"SELECT {_EVAL_COLS} FROM player_evaluation WHERE eval_date=?", (ed,))
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


# ---------------------------------------------------------------------------
# Aggregates (team / organization / bucket totals)
# ---------------------------------------------------------------------------

def team_surplus_total(conn: Any, eval_date: str, team_id: int) -> int:
    """Total stored surplus of the MLB players on a team."""
    total: int = conn.execute(
        "SELECT COALESCE(SUM(surplus),0) FROM player_surplus WHERE eval_date=? AND team_id=?",
        (eval_date, team_id)).fetchone()[0]
    return total


def org_prospect_surplus_total(conn: Any, eval_date: str, org_id: int) -> int:
    """Total stored prospect surplus of an organization."""
    from statsplusplus.data.db import ORG_ID_SQL
    total: int = conn.execute(
        f"SELECT COALESCE(SUM(prospect_surplus),0) FROM prospect_fv pf JOIN players p ON pf.player_id=p.player_id "
        f"WHERE pf.eval_date=? AND {ORG_ID_SQL}=?", (eval_date, org_id)).fetchone()[0]
    return total


def org_prospect_count(conn: Any, eval_date: str, org_id: int, min_fv: int) -> int:
    """Number of an organization's prospects graded at ``min_fv`` or better."""
    from statsplusplus.data.db import ORG_ID_SQL
    n: int = conn.execute(
        f"SELECT COUNT(*) FROM prospect_fv pf JOIN players p ON pf.player_id=p.player_id "
        f"WHERE pf.eval_date=? AND {ORG_ID_SQL}=? AND pf.fv>=?", (eval_date, org_id, min_fv)).fetchone()[0]
    return n


def surplus_by_team(conn: Any, eval_date: str) -> dict[int, int]:
    """Stored MLB surplus per team id."""
    return dict(conn.execute(
        "SELECT team_id, SUM(surplus) FROM player_surplus WHERE eval_date=? GROUP BY team_id", (eval_date,)).fetchall())


def prospect_surplus_by_org(conn: Any, eval_date: str) -> dict[int, int]:
    """Stored prospect surplus per organization id."""
    from statsplusplus.data.db import ORG_ID_SQL
    return dict(conn.execute(
        f"SELECT {ORG_ID_SQL}, SUM(pf.prospect_surplus) FROM prospect_fv pf JOIN players p ON pf.player_id=p.player_id "
        f"WHERE pf.eval_date=? GROUP BY {ORG_ID_SQL}", (eval_date,)).fetchall())


def positive_surplus_by_bucket(conn: Any, eval_date: str, team_id: Optional[int] = None) -> list[tuple[str, int]]:
    """``(bucket, summed positive MLB surplus)`` for one team, or the whole league."""
    if team_id is None:
        rows = conn.execute("SELECT bucket, SUM(surplus) FROM player_surplus WHERE eval_date=? AND surplus > 0 "
                            "GROUP BY bucket", (eval_date,)).fetchall()
    else:
        rows = conn.execute("SELECT bucket, SUM(surplus) FROM player_surplus WHERE eval_date=? AND team_id=? "
                            "AND surplus > 0 GROUP BY bucket", (eval_date, team_id)).fetchall()
    return [(r[0], r[1]) for r in rows]


def positive_prospect_surplus_by_bucket(
    conn: Any, eval_date: str, org_id: Optional[int] = None,
) -> list[tuple[str, int]]:
    """``(bucket, summed positive prospect surplus)`` of minor-league prospects, for one org or the league."""
    from statsplusplus.data.db import ORG_ID_SQL
    if org_id is None:
        rows = conn.execute(
            "SELECT pf.bucket, SUM(pf.prospect_surplus) FROM prospect_fv pf JOIN players p ON pf.player_id = p.player_id "
            "WHERE pf.eval_date=? AND p.level != '1' AND pf.prospect_surplus > 0 GROUP BY pf.bucket",
            (eval_date,)).fetchall()
    else:
        rows = conn.execute(
            f"SELECT pf.bucket, SUM(pf.prospect_surplus) FROM prospect_fv pf JOIN players p ON pf.player_id = p.player_id "
            f"WHERE pf.eval_date=? AND {ORG_ID_SQL}=? AND p.level != '1' AND pf.prospect_surplus > 0 "
            f"GROUP BY pf.bucket", (eval_date, org_id)).fetchall()
    return [(r[0], r[1]) for r in rows]
