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
pulls. A successful, complete pull is therefore authoritative for the seasons it contains: after the upserts, the
rows of those seasons whose id it did not return are deleted (``_sweep``), unless the season came back smaller than
what is stored, which marks a partial answer and deletes nothing.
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
# A pull may be this fraction smaller than what a season already stores and still count as complete. The
# API's ids are not stable between imports, so a pull is authoritative for its seasons (see ``_sweep``); a
# legitimate pull never has fewer PAs than an earlier one, so the tolerance only absorbs a few edited games.
SWEEP_TOLERANCE = 0.001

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


def upsert_plate_appearances(conn: sqlite3.Connection, rows: Iterable[dict[str, Any]],
                             seen: Optional[dict[int, set[Any]]] = None) -> int:
    """Insert or update PA rows keyed on (season, PA id); identical rows are not rewritten.

    Rows without an id or a usable season are skipped. Returns the number of rows processed. When ``seen`` is
    given, each processed row's id is added to ``seen[season]`` (the mark of the mark-and-sweep in ``_sweep``).
    """
    batch = [t for t in (_row(r) for r in rows) if t is not None]
    if batch:
        conn.executemany(_UPSERT, batch)
        if seen is not None:
            for t in batch:
                seen.setdefault(t[1], set()).add(t[0])
    return len(batch)


def _stored_distinct(conn: sqlite3.Connection) -> dict[int, int]:
    """Per season, the number of distinct plate appearances stored, counted by content and not by id.

    Rows that differ only in ``pa_id`` are copies of one PA left by an earlier renumbered pull, so they count once.
    """
    cols = ", ".join(_VALUE_COLS)
    return {r[0]: r[1] for r in conn.execute(
        f"SELECT year, COUNT(*) FROM (SELECT DISTINCT year, {cols} FROM plate_appearances) GROUP BY year")}


def _sweep(conn: sqlite3.Connection, seen: dict[int, set[Any]], before: dict[int, int]) -> int:
    """Delete stored rows, of the seasons this pull contained, whose (season, id) the pull did not return.

    The API renumbers ids between at-bat imports, so a complete pull replaces what is stored for its seasons.
    A season is swept only when the pull returned at least ``before`` (the distinct PAs stored before the pull)
    less ``SWEEP_TOLERANCE``: a season only grows, so a smaller answer is partial and must never delete rows.
    Seasons the response did not contain are not touched. The caller commits. Returns the rows deleted.
    """
    removed = 0
    for year, ids in sorted(seen.items()):
        have = before.get(year, 0)
        if len(ids) < have - int(have * SWEEP_TOLERANCE):
            log.warning("at-bats: season %s returned %d plate appearances but %d are stored; "
                        "looks partial, not removing rows", year, len(ids), have)
            continue
        stale = [(rid,) for rid, pa_id in conn.execute(
            "SELECT rowid, pa_id FROM plate_appearances WHERE year = ?", (year,)) if pa_id not in ids]
        for i in range(0, len(stale), CHUNK):
            conn.executemany("DELETE FROM plate_appearances WHERE rowid = ?", stale[i:i + CHUNK])
        removed += len(stale)
    return removed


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


def _pull(league_dir: Path, api: Any) -> Optional[dict[str, int]]:
    try:
        conn = get_connection(league_dir)
        try:
            if not atbats_needed(conn):
                log.info("at-bats: nothing new to pull, skipped")
                _refresh_aggregate(conn, league_dir)          # also backfills a database that has rows and no aggregate yet
                return None
            seen = 0
            marks: dict[int, set[Any]] = {}
            before = _stored_distinct(conn)
            batch: list[dict[str, Any]] = []
            try:
                for row in api.iter_atbats(strict=True):
                    batch.append(row)
                    if len(batch) >= CHUNK:
                        seen += upsert_plate_appearances(conn, batch, marks)
                        conn.commit()
                        batch = []
                seen += upsert_plate_appearances(conn, batch, marks)
                conn.commit()
                # Only reached when the whole response was read: a failed read raised above and swept nothing.
                removed = _sweep(conn, marks, before)
                _record_pull(conn, seen)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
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
    return {"seen": seen, "stored": stored, "removed": removed}


def ingest_atbats(league_dir: Path, api: Any) -> Optional[dict[str, int]]:
    """Pull ``/atbats`` once and store it, holding the ingest's own lock. Never raises.

    Returns ``{"seen": n, "stored": total_rows, "removed": stale_rows_deleted}``, or None when nothing was attempted (nothing needed,
    another ingest is running) or the pull failed. None is never an error for the caller.
    """
    try:
        from statsplusplus.data.refresh import acquire_refresh_lock, release_refresh_lock
        ok, detail = acquire_refresh_lock(league_dir, lock_name=LOCK_NAME)
        if not ok:
            log.info("at-bats: another ingest is running, skipped (%s)", detail)
            return None
        try:
            return _pull(league_dir, api)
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
        ingest_atbats(league_dir, client)
    except Exception:
        log.exception("at-bats ingest crashed")


if __name__ == "__main__":
    main()
