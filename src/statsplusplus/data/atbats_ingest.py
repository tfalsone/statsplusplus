"""Incremental ingest of ``/atbats`` plate appearances into ``plate_appearances`` (#145 slice 2).

The API serves only the current season and OOTP clears it at rollover, so each run stores what it sees
and keeps it. Display only: nothing here feeds the evaluation.

Deferred, not part of the refresh: ``data/refresh.py`` starts this module as a detached background
process after the refresh is complete and its lock is released (``python -m statsplusplus.data.atbats_ingest``,
league chosen by ``STATSPP_LEAGUE`` / ``STATSPP_DATA_DIR``). The pull is paced (about 1 request per
minute), downloads tens of MB and can retry, so it must not delay the refresh or a first refresh. It has
its own lock file, so two runs never overlap and a refresh running meanwhile is not blocked; SQLite
serializes the short chunked writes. It never raises: a failed or empty pull is logged and retried later.

What is "needed": a played game of the current season (``games``) that has no ``plate_appearances`` rows. The
endpoint has no date filter, so one run downloads the whole season (about 25 MB) and upserts it. Games the
endpoint does not serve are remembered in ``atbats_pull`` (a hash of their ids) so they do not trigger a request
every refresh; a new such game asks again. Because at-bat data can be imported after the games were played, and
OOTP clears it at rollover, a request is also made again once 24 hours of wall-clock time have passed since the last
pull, whether or not a new game appeared (an empty answer is retried on that clock only). A failed pull, or a
response that is not recognisably CSV with an ``id`` column, records nothing and is retried at once. This assumes a
game's plate appearances arrive together.

The API's ids are not stable between at-bat imports, so ``(year, pa_id)`` cannot recognise a plate appearance across
pulls. A successful, complete pull is therefore authoritative for the seasons it contains. The response is first
staged in a TEMP table, and only after it was read completely does one short transaction write it, season by season
(``_apply_staged``): a season is replaced only when the response holds every distinct plate appearance (by content)
already stored for it, otherwise nothing is written for that season. A truncated, partial or failed response
therefore changes nothing. If the API legitimately serves fewer plate appearances than are stored (a league restored
from a backup, an edited game), the season is left as it is until the operator runs the ingest once with
``STATSPP_ATBATS_REPLACE=1``.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from statsplusplus.client import statsplus as client
from statsplusplus.config.league_context import get_league_dir
from statsplusplus.data import batted_ball_aggregate
from statsplusplus.data.db import get_connection
from statsplusplus.utils.logging import get_logger

log = get_logger(__name__)

CHUNK = 5000
LOCK_NAME = ".atbats.lock"
REPROBE_HOURS = 24
REPLACE_ENV = "STATSPP_ATBATS_REPLACE"   # operator escape hatch, see ``_apply_staged``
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


_STAGE = "pa_stage"
_VALS = ", ".join(_VALUE_COLS)
_STAGE_DDL = (f"CREATE TEMP TABLE IF NOT EXISTS {_STAGE} ({', '.join(_ALL_COLS)}, PRIMARY KEY (year, pa_id))")
_STAGE_INSERT = f"INSERT OR REPLACE INTO {_STAGE} ({', '.join(_ALL_COLS)}) VALUES ({', '.join('?' * len(_ALL_COLS))})"
# Same write as ``_UPSERT`` but from the staging table (SQLite needs the WHERE before ON CONFLICT after a SELECT).
_APPLY = (
    f"INSERT INTO plate_appearances ({', '.join(_ALL_COLS)}) SELECT {', '.join(_ALL_COLS)} FROM {_STAGE} "
    "WHERE year = ? "
    "ON CONFLICT (year, pa_id) DO UPDATE SET "
    + ", ".join(f"{c}=excluded.{c}" for c in _VALUE_COLS)
    + " WHERE " + " OR ".join(f"plate_appearances.{c} IS NOT excluded.{c}" for c in _VALUE_COLS)
)


def _stage_rows(conn: sqlite3.Connection, rows: Iterable[dict[str, Any]]) -> int:
    """Hold a chunk of the response in the TEMP staging table (not in ``plate_appearances``). Returns rows staged.

    Staging is keyed on (season, id) with the last row winning, so an id repeated inside one response collapses
    to one row, as the upsert always did. A TEMP table takes no lock on the database file, so the paced download
    never blocks the refresh.
    """
    batch = [t for t in (_row(r) for r in rows) if t is not None]
    if batch:
        conn.executemany(_STAGE_INSERT, batch)
    return len(batch)


def _staged_seasons(conn: sqlite3.Connection) -> list[int]:
    return [r[0] for r in conn.execute(f"SELECT DISTINCT year FROM {_STAGE} ORDER BY year")]


def _missing_from_response(conn: sqlite3.Connection, year: int) -> int:
    """How many distinct stored plate appearances of a season (by content, not id) the staged response lacks.

    Two rows that differ only in ``pa_id`` are one plate appearance (renumbered copies), so a season whose stored
    content is all present in the response has lost nothing by being replaced with the response.
    """
    return int(conn.execute(
        f"SELECT COUNT(*) FROM (SELECT {_VALS} FROM plate_appearances WHERE year = ? "
        f"EXCEPT SELECT {_VALS} FROM {_STAGE} WHERE year = ?)", (year, year)).fetchone()[0])


def _apply_staged(conn: sqlite3.Connection, force: bool = False) -> tuple[int, list[int]]:
    """Write the staged response into ``plate_appearances``, season by season. The caller commits. Returns (rows deleted, seasons skipped).

    The API renumbers ids between at-bat imports, so ``(season, id)`` cannot recognise a plate appearance across
    pulls and a complete pull is authoritative for the seasons it contains. A season is written only when the
    response holds every distinct plate appearance (by content) already stored for it: a season only grows, so a
    response that lacks stored content is partial (or from an older import) and nothing at all is written for that
    season, neither a delete nor an overwrite. When it passes, rows whose id the response lacks are deleted and the
    response is upserted. Everything removed therefore has its content in the response, and nothing stored only
    there is lost. Seasons the response did not contain are untouched. ``force`` (the operator's
    ``STATSPP_ATBATS_REPLACE``) skips the check for a response that was read completely.
    """
    removed = 0
    skipped: list[int] = []
    for year in _staged_seasons(conn):
        lacking = 0 if force else _missing_from_response(conn, year)
        if lacking:
            log.warning("at-bats: season %s: the response lacks %d plate appearances already stored; looks partial, "
                        "nothing written for it, so its new plate appearances are not stored either. If the API "
                        "legitimately serves fewer, run one ingest with %s=1", year, lacking, REPLACE_ENV)
            skipped.append(year)
            continue
        removed += conn.execute(
            f"DELETE FROM plate_appearances WHERE year = ? AND pa_id NOT IN (SELECT pa_id FROM {_STAGE} WHERE year = ?)",
            (year, year)).rowcount
        conn.execute(_APPLY, (year,))
    return removed, skipped


def _latest_played_date(conn: sqlite3.Connection) -> str:
    return conn.execute("SELECT MAX(date) FROM games WHERE played = 1").fetchone()[0] or ""


def _missing_games(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    """Played games of the current season (the season of the latest played game) with no plate-appearance rows.

    Earlier seasons are ignored: the API serves only the current season, so they can never be filled.
    """
    season = season_of(_latest_played_date(conn))
    if season is None:
        return []
    return [(r[0], r[1] or "") for r in conn.execute(
        "SELECT g.game_id, g.date FROM games g WHERE g.played = 1 AND g.game_id IS NOT NULL "
        "AND g.date >= ? AND g.date < ? "
        "AND NOT EXISTS (SELECT 1 FROM plate_appearances p WHERE p.game_id = g.game_id)",
        (f"{season}-01-01", f"{season + 1}-01-01"))]


def _signature(missing: list[tuple[int, str]]) -> str:
    return hashlib.sha1(",".join(str(g) for g in sorted(m[0] for m in missing)).encode()).hexdigest()


def _hours_since(stamp: Optional[str], now: datetime) -> Optional[float]:
    try:
        return (now - datetime.fromisoformat(stamp or "")).total_seconds() / 3600
    except ValueError:
        return None


def atbats_needed(conn: sqlite3.Connection, now: Optional[datetime] = None) -> bool:
    """True when a current-season played game has no stored plate appearances and a request could change that.

    False when no game has been played. After a successful pull, a request is made again when a new game lacking
    rows appears, and in any case once ``REPROBE_HOURS`` of wall-clock time have passed: at-bat data can be
    imported after the games were played (the id set then never changes), and OOTP clears it at rollover, so a
    league that has not published yet, or an offseason with no new games, must still be re-checked. After an empty
    answer only the wall clock counts, so a league with no at-bat data costs at most one request a day.
    """
    missing = _missing_games(conn)
    if not missing:
        return False
    state = conn.execute("SELECT missing_sig, was_empty, pulled_at FROM atbats_pull WHERE id = 1").fetchone()
    if state is None:
        return True
    age = _hours_since(state[2], now or datetime.now(timezone.utc))
    if age is None or age >= REPROBE_HOURS:
        return True
    if state[1]:
        return False
    return bool(_signature(missing) != state[0])


def _record_pull(conn: sqlite3.Connection, seen: int) -> None:
    """Remember what a successful pull left unserved (a failed pull records nothing, so it is retried)."""
    conn.execute(
        "INSERT INTO atbats_pull (id, missing_sig, was_empty, pulled_at) VALUES (1, ?, ?, ?) "
        "ON CONFLICT (id) DO UPDATE SET missing_sig=excluded.missing_sig, was_empty=excluded.was_empty, "
        "pulled_at=excluded.pulled_at",
        (_signature(_missing_games(conn)), 0 if seen else 1, datetime.now(timezone.utc).isoformat()))


def _refresh_aggregate(conn: sqlite3.Connection, league_dir: Path) -> None:
    """Bring the per-season batted-ball aggregate up to date. Non-fatal: the ingest never fails because of it."""
    try:
        built = batted_ball_aggregate.refresh(conn, league_dir)
        if built:
            log.info("at-bats: batted-ball aggregate built for seasons %s", built)
    except Exception as e:
        log.warning("batted-ball aggregate failed (non-fatal, will retry): %s", e)


def _pull(league_dir: Path, api: Any, force_replace: bool = False) -> Optional[dict[str, Any]]:
    try:
        conn = get_connection(league_dir)
        try:
            if not atbats_needed(conn):
                log.info("at-bats: nothing new to pull, skipped")
                _refresh_aggregate(conn, league_dir)          # also backfills a database that has rows and no aggregate yet
                return None
            seen = 0
            removed = 0
            skipped: list[int] = []
            batch: list[dict[str, Any]] = []
            try:
                conn.execute(_STAGE_DDL)
                conn.execute(f"DELETE FROM {_STAGE}")
                for row in api.iter_atbats(strict=True):
                    batch.append(row)
                    if len(batch) >= CHUNK:
                        seen += _stage_rows(conn, batch)
                        batch = []
                seen += _stage_rows(conn, batch)
                # Only reached when the whole response was read: a failed read raised above and wrote nothing.
                # One short transaction writes every season that passes its check, and the pull record.
                conn.commit()
                removed, skipped = _apply_staged(conn, force_replace)
                _record_pull(conn, seen)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.execute(f"DROP TABLE IF EXISTS {_STAGE}")
            stored = conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0]
            _refresh_aggregate(conn, league_dir)
        finally:
            conn.close()
    except Exception as e:   # non-fatal by design: nothing here may fail a refresh
        log.warning("at-bats ingest failed (non-fatal, will retry): %s", e)
        return None
    if seen == 0:
        log.info("at-bats: league has no at-bat data (not imported yet)")
    else:
        log.info("at-bats: %d rows seen, %d stored, %d stale removed", seen, stored, removed)
    return {"seen": seen, "stored": stored, "removed": removed, "skipped": skipped}


def ingest_atbats(league_dir: Path, api: Any, force_replace: bool = False) -> Optional[dict[str, Any]]:
    """Pull ``/atbats`` once and store it, holding the ingest's own lock. Never raises.

    Returns ``{"seen": n, "stored": total_rows, "removed": stale_rows_deleted, "skipped": [seasons left unchanged]}``, or None when nothing was attempted (nothing needed,
    another ingest is running) or the pull failed. None is never an error for the caller.
    """
    try:
        from statsplusplus.data.refresh import acquire_refresh_lock, release_refresh_lock
        ok, detail = acquire_refresh_lock(league_dir, lock_name=LOCK_NAME)
        if not ok:
            log.info("at-bats: another ingest is running, skipped (%s)", detail)
            return None
        try:
            return _pull(league_dir, api, force_replace)
        finally:
            release_refresh_lock(league_dir, lock_name=LOCK_NAME)
    except Exception as e:
        log.warning("at-bats ingest could not run (non-fatal): %s", e)
        return None


def _seed_pacing(epoch: float) -> None:
    client.seed_last_render(epoch)


def main() -> None:
    """Background entry point: one ingest for the league chosen by the environment. Never raises; a crash is logged."""
    try:
        from statsplusplus.utils.logging import setup_logging
        league_dir = get_league_dir()
        setup_logging(league_dir.parent / "logs")
        raw = os.environ.get("STATSPP_LAST_RENDER_EPOCH", "")
        if raw:
            try:
                _seed_pacing(float(raw))
            except ValueError:
                pass
        ingest_atbats(league_dir, client, force_replace=os.environ.get(REPLACE_ENV, "") == "1")
    except Exception:
        log.exception("at-bats ingest crashed")


if __name__ == "__main__":
    main()
