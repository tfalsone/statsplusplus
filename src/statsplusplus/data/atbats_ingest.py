"""Incremental ingest of ``/atbats`` plate appearances into ``plate_appearances`` (#145 slice 2).

The API serves only the current season and OOTP clears it at rollover, so each run stores what it sees
and keeps it. Display only: nothing here feeds the evaluation.

Deferred, not part of the refresh: ``data/refresh.py`` starts this module as a detached background
process after the refresh is complete and its lock is released (``python -m statsplusplus.data.atbats_ingest``,
league chosen by ``STATSPP_LEAGUE`` / ``STATSPP_DATA_DIR``). The pull is paced (about 1 request per
minute), downloads tens of MB and can retry, so it must not delay the refresh or a first refresh. It has
its own lock file, so two runs never overlap and a refresh running meanwhile is not blocked; SQLite
serializes the short chunked writes. It never raises: a failed or empty pull is logged and retried later.

What is "needed": a played game (``games``) that has no ``plate_appearances`` rows. The endpoint has no
date filter, so one run downloads the whole season (about 25 MB) and upserts it. Games the endpoint does
not serve (no rows come back for them) are remembered in ``atbats_pull`` so they do not trigger a request
every refresh; a new such game, or a week of game dates after an empty answer, asks again. A failed pull
records nothing, so the next refresh retries it. This assumes a game's plate appearances arrive together.
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import date as _date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from statsplusplus.client import statsplus as client
from statsplusplus.config.league_context import get_league_dir
from statsplusplus.data.db import get_connection
from statsplusplus.utils.logging import get_logger

log = get_logger(__name__)

CHUNK = 5000
LOCK_NAME = ".atbats.lock"
EMPTY_RETRY_DAYS = 7

# Stored columns after the key (year, pa_id); an existing row is rewritten only when one of them differs.
_VALUE_COLS = ("date", "time", "game_id", "game_type", "batter_id", "pitcher_id", "team_id", "inning", "outs",
               "result", "sac", "hit_loc", "hit_xy", "exit_velo", "launch_angle", "sprint_speed")
_ALL_COLS = ("pa_id", "year") + _VALUE_COLS
_UPSERT = (
    f"INSERT INTO plate_appearances ({', '.join(_ALL_COLS)}) VALUES ({', '.join('?' * len(_ALL_COLS))}) "
    "ON CONFLICT (year, pa_id) DO UPDATE SET "
    + ", ".join(f"{c}=excluded.{c}" for c in _VALUE_COLS)
    + " WHERE " + " OR ".join(f"plate_appearances.{c} IS NOT excluded.{c}" for c in _VALUE_COLS)
)


def season_of(date: Any) -> Optional[int]:
    """Season of an ISO ``YYYY-MM-DD`` date, or None when the date is unusable."""
    if not isinstance(date, str) or len(date) < 4 or not date[:4].isdigit():
        return None
    return int(date[:4])


def _num(v: Any) -> Any:
    return v if isinstance(v, (int, float)) else None


def _row(r: dict[str, Any]) -> Optional[tuple[Any, ...]]:
    """One API row as a table row, or None when it has no id or no usable season."""
    date = r.get("date")
    year = season_of(date)
    if r.get("id") is None or year is None:
        return None
    ev = _num(r.get("exit_velo"))
    batted = ev is not None and ev > 0
    return (
        r["id"], year, date, _num(r.get("time")), r.get("game_id"), r.get("game_type"),
        r.get("player_id"), r.get("pitcher_id"), r.get("team_id"),
        r.get("inning"), r.get("outs"), r.get("result"), r.get("sac"),
        r.get("hit_loc"), r.get("hit_xy"),
        ev if batted else None,
        _num(r.get("launch_angle")) if batted else None,
        _num(r.get("sprint_speed")) if batted else None,
    )


def upsert_plate_appearances(conn: sqlite3.Connection, rows: Iterable[dict[str, Any]]) -> int:
    """Insert or update PA rows keyed on (season, PA id); identical rows are not rewritten.

    Rows without an id or a usable season are skipped. Returns the number of rows processed.
    """
    batch = [t for t in (_row(r) for r in rows) if t is not None]
    if batch:
        conn.executemany(_UPSERT, batch)
    return len(batch)


def _missing_games(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    """Played games with no plate-appearance rows: (game_id, date)."""
    return [(r[0], r[1] or "") for r in conn.execute(
        "SELECT g.game_id, g.date FROM games g WHERE g.played = 1 AND g.game_id IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM plate_appearances p WHERE p.game_id = g.game_id)")]


def _signature(missing: list[tuple[int, str]]) -> str:
    return hashlib.sha1(",".join(str(g) for g in sorted(m[0] for m in missing)).encode()).hexdigest()


def _latest_played_date(conn: sqlite3.Connection) -> str:
    return conn.execute("SELECT MAX(date) FROM games WHERE played = 1").fetchone()[0] or ""


def _days_since(earlier: str, later: str) -> Optional[int]:
    try:
        return (_date.fromisoformat(later[:10]) - _date.fromisoformat(earlier[:10])).days
    except ValueError:
        return None


def atbats_needed(conn: sqlite3.Connection) -> bool:
    """True when a played game has no stored plate appearances and a request could change that.

    False when no game has been played (offseason, unplayed league). False when the games still lacking
    rows are exactly the ones the last successful pull left unserved. After an empty answer (no at-bat
    data), false until a week of game dates has passed.
    """
    missing = _missing_games(conn)
    if not missing:
        return False
    state = conn.execute("SELECT missing_sig, empty_date FROM atbats_pull WHERE id = 1").fetchone()
    if state is None:
        return True
    if state[1]:
        gap = _days_since(state[1], _latest_played_date(conn))
        if gap is not None and gap < EMPTY_RETRY_DAYS:
            return False
    return bool(_signature(missing) != state[0])


def _record_pull(conn: sqlite3.Connection, seen: int) -> None:
    """Remember what a successful pull left unserved (a failed pull records nothing, so it is retried)."""
    conn.execute(
        "INSERT INTO atbats_pull (id, missing_sig, empty_date, pulled_at) VALUES (1, ?, ?, ?) "
        "ON CONFLICT (id) DO UPDATE SET missing_sig=excluded.missing_sig, empty_date=excluded.empty_date, "
        "pulled_at=excluded.pulled_at",
        (_signature(_missing_games(conn)), None if seen else (_latest_played_date(conn) or None),
         datetime.now(timezone.utc).isoformat()))


def _pull(league_dir: Path, api: Any) -> Optional[dict[str, int]]:
    conn = get_connection(league_dir)
    try:
        if not atbats_needed(conn):
            log.info("at-bats: nothing new to pull, skipped")
            return None
        try:
            seen = 0
            batch: list[dict[str, Any]] = []
            for row in api.iter_atbats():
                batch.append(row)
                if len(batch) >= CHUNK:
                    seen += upsert_plate_appearances(conn, batch)
                    conn.commit()
                    batch = []
            seen += upsert_plate_appearances(conn, batch)
            conn.commit()
            _record_pull(conn, seen)
            conn.commit()
        except Exception as e:   # non-fatal by design: nothing here may fail a refresh
            conn.rollback()
            log.warning("at-bats ingest failed (non-fatal, will retry): %s", e)
            return None
        stored = conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0]
        if seen == 0:
            log.info("at-bats: league has no at-bat data (not imported yet)")
        else:
            log.info("at-bats: %d rows seen, %d stored", seen, stored)
        return {"seen": seen, "stored": stored}
    finally:
        conn.close()


def ingest_atbats(league_dir: Path, api: Any) -> Optional[dict[str, int]]:
    """Pull ``/atbats`` once and store it, holding the ingest's own lock.

    Returns ``{"seen": n, "stored": total_rows}``, or None when nothing was attempted (nothing needed,
    another ingest is running) or the pull failed. None is never an error for the caller.
    """
    from statsplusplus.data.refresh import acquire_refresh_lock, release_refresh_lock
    ok, detail = acquire_refresh_lock(league_dir, lock_name=LOCK_NAME)
    if not ok:
        log.info("at-bats: another ingest is running, skipped (%s)", detail)
        return None
    try:
        return _pull(league_dir, api)
    finally:
        release_refresh_lock(league_dir, lock_name=LOCK_NAME)


def main() -> None:
    """Background entry point: one ingest for the league chosen by the environment."""
    from statsplusplus.utils.logging import setup_logging
    league_dir = get_league_dir()
    setup_logging(league_dir.parent / "logs")
    ingest_atbats(league_dir, client)


if __name__ == "__main__":
    main()
