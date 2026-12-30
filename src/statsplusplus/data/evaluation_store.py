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


# ---------------------------------------------------------------------------
# The one prospect ranking key
# ---------------------------------------------------------------------------
# Every list that ranks prospects (draft board and draft value, auto-draft, Rule 5, prospect lists, farm report, team page)
# orders by ``(fv_continuous, peak_war)`` descending. Define it here and nowhere else.
#
# Why two columns: FV counts a bust as replacement (the ladder grade of the mean of max(point, 0) WAR), so every prospect whose
# outcomes all sit at or below replacement grades exactly 35.0 and the rounded grade ties them even more. ``peak_war`` is the
# plain expected peak WAR of the same outcomes (after the documented penalties), NOT floored: for those prospects it is
# negative, and its value says how far below replacement the expected outcome sits (-0.6 WAR is about an FV-30 role, -1.2 an
# FV-25 role). It orders the prospects the floored FV cannot tell apart, and changes nothing above them. Without it the
# hitter rank correlation with later progress falls by more than .04 (finalization STATUS 3f).

PEAK_WAR_MISSING = -9.0          # a prospect with no stored expected WAR ranks last among equal FV
RANK_SCORE_PEAK_WAR_WEIGHT = 1e-3   # scalar form: peak_war moves the score by under 0.02, never past a real FV difference


def prospect_rank_order(alias: str = "", fv_expr: Optional[str] = None) -> str:
    """SQL ``ORDER BY`` fragment (without the keyword) of the prospect ranking key, descending.

    ``alias`` prefixes the columns (``pf`` for ``prospect_fv`` / ``pe`` for ``evaluated_player``); ``fv_expr`` replaces the FV
    column when the query computes its own (a fallback expression).
    """
    p = f"{alias}." if alias else ""
    return f"{fv_expr or p + 'fv_continuous'} DESC, COALESCE({p}peak_war, {PEAK_WAR_MISSING}) DESC"


def prospect_rank_key(fv_continuous: Optional[float], peak_war: Optional[float]) -> tuple[float, float]:
    """Ascending sort key of the same ranking (best prospect first): ``sorted(rows, key=...)``."""
    return (-(fv_continuous if fv_continuous is not None else 0.0), -(peak_war if peak_war is not None else PEAK_WAR_MISSING))


def prospect_rank_score(fv_continuous: Optional[float], peak_war: Optional[float]) -> float:
    """The ranking key as one number (higher is better), for scores that are themselves a single value. A row without a
    stored expected WAR adds nothing (the score equals the continuous FV)."""
    return (fv_continuous or 0.0) + RANK_SCORE_PEAK_WAR_WEIGHT * (peak_war if peak_war is not None else 0.0)
_SURPLUS_COLS = ("player_id, eval_date, name, bucket, age, ovr, fv, fv_str, surplus, surplus_yr1, "
                 "level, team_id, parent_team_id")


# ---------------------------------------------------------------------------
# Evaluation dates
# ---------------------------------------------------------------------------

def latest_evaluation_date(conn: Any) -> Optional[str]:
    """Date of the stored evaluation (``player_evaluation``), or None when nothing is stored."""
    date: Optional[str] = conn.execute("SELECT MAX(eval_date) FROM player_evaluation").fetchone()[0]
    return date


def stored_model_epoch(conn: Any) -> int:
    """Model epoch of the stored evaluation (``player_evaluation.model_epoch``): 0 when the rows are unstamped
    (written before the stamp) or the column does not exist yet."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(player_evaluation)").fetchall()}
    if "model_epoch" not in cols:
        return 0
    epoch = conn.execute("SELECT MAX(COALESCE(model_epoch, 0)) FROM player_evaluation").fetchone()[0]
    return int(epoch or 0)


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


def _outcome_view(row: Any) -> Any:
    import json
    from statsplusplus.models.outcome import OutcomeView
    detail = None
    if len(row) > 17 and row[17]:
        try:
            detail = json.loads(row[17])
        except ValueError:
            detail = None
    return OutcomeView(probs=tuple(float(v) for v in row[1:8]), run_first=int(row[8]), run_last=int(row[9]),
                       run_share=float(row[10]), most_likely=int(row[11]), p25_war=float(row[12]),
                       p75_war=float(row[13]), p90_war=float(row[14]), upside=float(row[15]), panel=json.loads(row[16]),
                       detail=detail)


_VIEW_COLS = ("player_id, p_bust, p40, p45, p50, p55, p60, p65, run_first, run_last, run_share, most_likely, "
              "p25_war, p75_war, p90_war, upside, panel")


def outcome_view_cols(conn: Any) -> str:
    """The view columns to read: with the §6z ``detail`` column when the table has it (a DB not yet migrated reads
    without it, and the page shows today's values only)."""
    try:
        have = {r[1] for r in conn.execute("PRAGMA table_info(player_outcome_view)")}
    except Exception:
        have = set()
    return _VIEW_COLS + (", detail" if "detail" in have else "")


_view_cols = outcome_view_cols


def get_outcome_view(conn: Any, player_id: int, cols: Optional[str] = None) -> Optional[Any]:
    """A player's stored outcome view (``models.outcome.OutcomeView``: the FV chart, chip, Career Outcome panel and the
    projection views) at the latest evaluation date, or None (no distribution, or a league DB from before the table)."""
    select_cols = cols if cols is not None else outcome_view_cols(conn)
    try:
        row = conn.execute(f"SELECT {select_cols} FROM player_outcome_view WHERE player_id = ? "
                           "ORDER BY eval_date DESC LIMIT 1", (player_id,)).fetchone()
    except Exception:
        return None
    return None if row is None else _outcome_view(row)


def get_outcome_views(conn: Any, player_ids: Any) -> dict[int, Any]:
    """Stored outcome views of many players at the latest evaluation date (missing players are absent)."""
    ids = [int(p) for p in player_ids]
    if not ids:
        return {}
    try:
        ed = conn.execute("SELECT MAX(eval_date) FROM player_outcome_view").fetchone()[0]
    except Exception:
        return {}
    out: dict[int, Any] = {}
    for i in range(0, len(ids), 900):
        chunk = ids[i:i + 900]
        q = f"SELECT {_VIEW_COLS} FROM player_outcome_view WHERE eval_date = ? AND player_id IN ({','.join('?' * len(chunk))})"
        for row in conn.execute(q, (ed, *chunk)):
            out[int(row[0])] = _outcome_view(row)
    return out


def get_arb_fit(conn: Any, kind: str) -> Optional[Any]:
    """The league's stored arbitration fit (``kind`` "pitcher" or "hitter"; ``models.arb.ArbFit``), or None (a
    perpetual-arbitration league, or a league DB from before the table)."""
    from statsplusplus.models.arb import ArbFit
    try:
        row = conn.execute("SELECT a, b, c, n, w, smear_sp, smear_rp FROM arb_fit WHERE kind = ?", (kind,)).fetchone()
    except Exception:
        return None
    return None if row is None else ArbFit(float(row[0]), float(row[1]), float(row[2]), int(row[3]), float(row[4]),
                                           float(row[5]), float(row[6]))


def evaluation_buckets(conn: Any) -> dict[int, str]:
    """Bucket of every stored evaluation at the latest date (``{player_id: bucket}``; empty when nothing is stored)."""
    ed = latest_evaluation_date(conn)
    if ed is None:
        return {}
    return {int(p): str(b) for p, b in conn.execute("SELECT player_id, bucket FROM player_evaluation WHERE eval_date=?", (ed,))}


def peak_wars(conn: Any, player_ids: Any) -> dict[int, float]:
    """Stored peak WAR of the given players at the latest date (``{player_id: peak_war}``; players without one, and an
    empty store, are absent)."""
    ids = [int(i) for i in player_ids]
    try:
        ed = latest_evaluation_date(conn)
    except sqlite3.OperationalError:
        return {}
    if ed is None or not ids:
        return {}
    out: dict[int, float] = {}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        q = ",".join("?" * len(chunk))
        for p, w in conn.execute(f"SELECT player_id, peak_war FROM player_evaluation WHERE eval_date=? "
                                 f"AND player_id IN ({q}) AND peak_war IS NOT NULL", (ed, *chunk)):
            out[int(p)] = float(w)
    return out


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


_SECONDARY_GRADE_SQL = ("lr.pot_c, lr.pot_ss, lr.pot_second_b, lr.pot_third_b, "
                        "lr.pot_first_b, lr.pot_lf, lr.pot_cf, lr.pot_rf")
_SECONDARY_GRADE_KEYS = ("pot_c", "pot_ss", "pot_second_b", "pot_third_b", "pot_first_b", "pot_lf", "pot_cf", "pot_rf")


def _player_rows(cursor_rows: Iterable[Any]) -> list[dict[str, Any]]:
    keys = ("player_id", "bucket", "surplus") + _SECONDARY_GRADE_KEYS
    return [dict(zip(keys, r)) for r in cursor_rows]


def positive_surplus_player_rows(
    conn: Any, eval_date: str, team_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Per-player rows behind ``positive_surplus_by_bucket``: same filters, one dict per player.

    Keys: ``player_id``, ``bucket``, ``surplus`` and the potential position grades
    ``pot_c`` ... ``pot_rf`` from the latest ratings snapshot (``None`` when he has none).
    """
    sql = (f"SELECT ps.player_id, ps.bucket, ps.surplus, {_SECONDARY_GRADE_SQL} FROM player_surplus ps "
           "LEFT JOIN latest_ratings lr ON lr.player_id = ps.player_id WHERE ps.eval_date=? AND ps.surplus > 0")
    params: tuple[Any, ...] = (eval_date,)
    if team_id is not None:
        sql += " AND ps.team_id=?"
        params = (eval_date, team_id)
    return _player_rows(conn.execute(sql, params).fetchall())


def positive_prospect_surplus_player_rows(
    conn: Any, eval_date: str, org_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Per-player rows behind ``positive_prospect_surplus_by_bucket`` (same filters, same keys)."""
    from statsplusplus.data.db import ORG_ID_SQL
    sql = (f"SELECT pf.player_id, pf.bucket, pf.prospect_surplus, {_SECONDARY_GRADE_SQL} FROM prospect_fv pf "
           "JOIN players p ON pf.player_id = p.player_id LEFT JOIN latest_ratings lr ON lr.player_id = pf.player_id "
           "WHERE pf.eval_date=? AND p.level != '1' AND pf.prospect_surplus > 0")
    params: tuple[Any, ...] = (eval_date,)
    if org_id is not None:
        sql += f" AND {ORG_ID_SQL}=?"
        params = (eval_date, org_id)
    return _player_rows(conn.execute(sql, params).fetchall())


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
