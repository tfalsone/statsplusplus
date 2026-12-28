"""Incremental ingest of ``/atbats`` plate appearances into ``plate_appearances`` (#145 slice 2).

The API serves only the current season and OOTP clears it at rollover, so each refresh stores what it
sees and keeps it. Display only: nothing here feeds the evaluation.

Called by ``data/refresh.py:main`` after the refresh has been marked complete, inside the per-league
refresh lock. It never raises: a failed or empty pull leaves the refresh result untouched.

Cost model: the endpoint has no date filter, so one run downloads the whole season (about 25 MB for
a full season) and upserts it. ``INSERT OR REPLACE`` on the (season, PA id) key makes that idempotent
and picks up a corrected row. Rows are stored in chunks of ``CHUNK`` so memory stays flat. The request is
skipped when no played game is newer than the newest stored PA (offseason, or nothing new).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

from statsplusplus.data.db import get_connection
from statsplusplus.utils.logging import get_logger

log = get_logger(__name__)

CHUNK = 5000

_INSERT = """
    INSERT OR REPLACE INTO plate_appearances (
        pa_id, year, date, time, game_id, game_type, batter_id, pitcher_id, team_id,
        inning, outs, result, sac, hit_loc, hit_xy, exit_velo, launch_angle, sprint_speed
    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
"""


def season_of(date: Any) -> Optional[int]:
    """Season of an ISO ``YYYY-MM-DD`` date, or None when the date is unusable."""
    if not isinstance(date, str) or len(date) < 4 or not date[:4].isdigit():
        return None
    return int(date[:4])


def _num(v: Any) -> Any:
    return v if isinstance(v, (int, float)) else None


def _row(r: dict[str, Any]) -> tuple[Any, ...]:
    date = r.get("date")
    ev = _num(r.get("exit_velo"))
    batted = ev is not None and ev > 0
    return (
        r.get("id"), season_of(date), date or None, _num(r.get("time")), r.get("game_id"),
        r.get("game_type"), r.get("player_id"), r.get("pitcher_id"), r.get("team_id"),
        r.get("inning"), r.get("outs"), r.get("result"), r.get("sac"),
        r.get("hit_loc"), r.get("hit_xy"),
        ev if batted else None,
        _num(r.get("launch_angle")) if batted else None,
        _num(r.get("sprint_speed")) if batted else None,
    )


def upsert_plate_appearances(conn: sqlite3.Connection, rows: Iterable[dict[str, Any]]) -> int:
    """Insert or replace PA rows keyed on (season, PA id). Returns the number of rows processed."""
    n = 0
    batch: list[tuple[Any, ...]] = []
    for r in rows:
        if r.get("id") is None:
            continue
        batch.append(_row(r))
        n += 1
        if len(batch) >= CHUNK:
            conn.executemany(_INSERT, batch)
            batch = []
    if batch:
        conn.executemany(_INSERT, batch)
    return n


def atbats_needed(conn: sqlite3.Connection) -> bool:
    """True when a played game is newer than the newest stored PA (or nothing is stored yet).

    False when no game has been played, so an offseason or unplayed league sends no request.
    """
    last_game = conn.execute("SELECT MAX(date) FROM games WHERE played = 1").fetchone()[0]
    if not last_game:
        return False
    last_pa = conn.execute("SELECT MAX(date) FROM plate_appearances").fetchone()[0]
    return last_pa is None or last_game > last_pa


def ingest_atbats(league_dir: Path, client: Any) -> Optional[dict[str, int]]:
    """Pull ``/atbats`` once and store it. Returns ``{"seen": n, "stored": total_rows}`` or None.

    None means nothing was attempted or the pull failed; neither is an error for the refresh.
    A league with no at-bat data returns ``{"seen": 0, ...}`` and logs at info level only.
    """
    conn = get_connection(league_dir)
    try:
        if not atbats_needed(conn):
            log.info("at-bats: no new played games, skipped")
            return None
        try:
            seen = 0
            batch: list[dict[str, Any]] = []
            for row in client.iter_atbats():
                batch.append(row)
                if len(batch) >= CHUNK:
                    seen += upsert_plate_appearances(conn, batch)
                    conn.commit()
                    batch = []
            seen += upsert_plate_appearances(conn, batch)
            conn.commit()
        except Exception as e:   # non-fatal by design: the refresh itself already succeeded
            conn.rollback()
            log.warning("at-bats ingest failed (non-fatal): %s", e)
            return None
        stored = conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0]
        if seen == 0:
            log.info("at-bats: league has no at-bat data (not imported yet)")
        else:
            log.info("at-bats: %d rows seen, %d stored", seen, stored)
        return {"seen": seen, "stored": stored}
    finally:
        conn.close()
