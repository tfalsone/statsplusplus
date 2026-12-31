"""Read plate appearances and the league's wOBA calibration for ``rolling_stats`` and ``contact_quality`` (#145).

Read-only: nothing here writes to the database or to any file. A player's regular-season series and the league's wOBA
weights serve ``rolling_stats`` (slice 3); the league's batted balls and the cached contact-quality model with its gate
serve ``contact_quality`` (slice 4). The ingest that fills ``plate_appearances`` is ``data/atbats_ingest.py``. No web
wiring yet.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from statsplusplus import contact_quality as cq
from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.rolling_stats import LeagueWoba, PaSeries

_SIDE_COLUMN = {"batter": "batter_id", "pitcher": "pitcher_id"}
_WEIGHT_KEYS = ("ubb", "hbp", "b1", "b2", "b3", "hr")
_SELECT = "pa_id, date, time, game_id, game_type, team_id, inning, outs, result, sac, exit_velo, launch_angle"
# game_type 0 is the regular season: in one league's sample it is 2,645 games from opening day to the last day, while 2
# is the spring-training month before it and 4 and 8 are one-day all-star and showcase games (docs/client_reference.md).
# League wOBA comes from regular-season stats, so the series must too. Postseason PAs are therefore left out for now:
# no postseason game type appears in the sample (it ended on the last regular-season day), so its code is unobserved and
# is deliberately not guessed here. Add it once a sample that includes a postseason shows it.
REGULAR_SEASON = 0
# calibrate._calibrate_run_space writes this when the last season has no team stats; it is a placeholder, not data.
# tool_weights.json carries no provenance field and the value is rounded to 4 decimals, so a league whose real wOBA
# rounds to exactly .3200 would be taken for the placeholder (rare: about 1 in several thousand); it then shows no
# league reference, which is the safe direction.
_LG_WOBA_PLACEHOLDER = 0.32


def load_series(conn: sqlite3.Connection, player_id: int, *, side: str = "batter",
                year: Optional[int] = None) -> PaSeries:
    """One player's regular-season plate appearances for one season, in (date, time, game, inning, outs, id) order.

    ``side="batter"`` reads the PAs he had; ``side="pitcher"`` the PAs he faced; the series carries its side and its
    season (``year``). A traded player is one series: rows are matched on the player, never on the team. Only
    regular-season games are kept; spring training, the all-star game and the showcase game are left out, and the
    postseason too (its game type has not been observed, see ``REGULAR_SEASON``).

    ``year`` defaults to the current season: the latest season with a stored PA of any game type. Early in a season,
    when only spring-training rows exist for it, the series is therefore EMPTY rather than last season's; ask for
    ``year=`` explicitly to read an earlier season. ``year`` is None only for a player with no stored PA at all.
    """
    if side not in _SIDE_COLUMN:
        raise ValueError(f"side must be 'batter' or 'pitcher', not {side!r}")
    column = _SIDE_COLUMN[side]            # a fixed column name, never built from the caller's input
    if year is None:
        year = conn.execute(f"SELECT MAX(year) FROM plate_appearances WHERE {column} = ?", (player_id,)).fetchone()[0]
        if year is None:
            return PaSeries(side=side, rows=())
    cur = conn.execute(
        f"SELECT {_SELECT} FROM plate_appearances WHERE {column} = ? AND year = ? AND game_type = ? "
        "ORDER BY date, time, game_id, inning, outs, pa_id", (player_id, year, REGULAR_SEASON))
    names = [d[0] for d in cur.description]
    return PaSeries(side=side, rows=tuple(dict(zip(names, row)) for row in cur.fetchall()), year=year)


def load_league_woba(league_dir: Path) -> Optional[LeagueWoba]:
    """The league's wOBA weights, league wOBA and wOBA scale from its calibration, or None when it has none.

    None means wOBA cannot be shown for this league (the other rolling stats do not need it). The league wOBA is the
    last full season's; when calibration wrote its 0.320 placeholder it is returned as None with
    ``lg_woba_is_fallback`` set, so no league reference is shown. The weights carry no provenance of their own: a thin
    season can leave them at the canonical set (the calibration run prints which).
    """
    space = load_evaluation_context(Path(league_dir)).run_space
    if not space:
        return None
    weights = space.get("woba_weights")
    if not isinstance(weights, dict) or not all(isinstance(weights.get(k), (int, float)) for k in _WEIGHT_KEYS):
        return None
    lg, scale = space.get("lg_woba"), space.get("woba_scale")
    lg_val = float(lg) if isinstance(lg, (int, float)) else None
    fallback = lg_val is None or lg_val == _LG_WOBA_PLACEHOLDER
    return LeagueWoba(weights={k: float(weights[k]) for k in _WEIGHT_KEYS},
                      lg_woba=None if fallback else lg_val,
                      woba_scale=float(scale) if isinstance(scale, (int, float)) else None,
                      lg_woba_is_fallback=fallback)


_BATTED_SQL = ("FROM plate_appearances WHERE year = ? AND game_type = ? AND exit_velo IS NOT NULL "
               "AND launch_angle IS NOT NULL AND result IN ({}) ".format(",".join(str(c) for c in sorted(cq.IN_PLAY))))


def _season(conn: sqlite3.Connection, year: Optional[int]) -> Optional[int]:
    """The season asked for, else the latest with any stored PA (as ``load_series`` does)."""
    return year if year is not None else conn.execute("SELECT MAX(year) FROM plate_appearances").fetchone()[0]


def load_batted_balls(conn: sqlite3.Connection, year: Optional[int] = None) -> list[dict[str, Any]]:
    """The league's regular-season batted balls for a season (default: the current one), read-only.

    Rows carry ``date``, ``result``, ``sac``, ``exit_velo`` and ``launch_angle``, the inputs of ``contact_quality``.
    """
    season = _season(conn, year)
    if season is None:
        return []
    cur = conn.execute(f"SELECT date, result, sac, exit_velo, launch_angle {_BATTED_SQL}", (season, REGULAR_SEASON))
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


@dataclass(frozen=True)
class LeagueContact:
    """A league's contact-quality model, only when it passed the gate, and the gate result either way.

    ``model`` is None when the gate failed, so a failed league cannot be shown by mistake; ``gate`` keeps the reason.
    """
    model: Optional[cq.ContactModel]
    gate: cq.GateResult

    @property
    def usable(self) -> bool:
        return self.model is not None


CONTACT_TTL = 60.0              # seconds a built model is trusted without reading the season's fingerprint again
_now = time.monotonic           # replaced in tests


@dataclass
class _Entry:
    stamp: tuple[Any, ...]
    verified: float
    value: Any


_CONTACT_CACHE: dict[tuple[Any, ...], _Entry] = {}
_CACHE_LOCK = threading.Lock()
_CACHE_SIZE = 8


_MIX_CACHE: dict[tuple[str, int], tuple[float, list[tuple[int, int, int]]]] = {}
_MIX_LOCK = threading.Lock()


def clear_contact_cache() -> None:
    with _CACHE_LOCK:
        _CONTACT_CACHE.clear()
    with _MIX_LOCK:
        _MIX_CACHE.clear()
    with _CLASS_LOCK:
        _CLASS_CACHE.clear()
        _BARREL_CACHE.clear()


def has_plate_appearances(conn: sqlite3.Connection, player_id: int, side: str) -> bool:
    """Whether the player has any stored plate appearance on this side (an indexed lookup; the page gate)."""
    if side not in _SIDE_COLUMN:
        raise ValueError(f"side must be 'batter' or 'pitcher', not {side!r}")
    column = _SIDE_COLUMN[side]            # a fixed column name, never built from the caller's input
    try:
        return conn.execute(f"SELECT 1 FROM plate_appearances WHERE {column} = ? LIMIT 1", (player_id,)).fetchone() is not None
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):    # a league that has never ingested has no table
            return False
        raise                              # a locked or damaged database is a fault, not "nothing to show"


def league_result_mix(conn: sqlite3.Connection, season: int, ttl: float = CONTACT_TTL) -> list[tuple[int, int, int]]:
    """The league's regular-season PAs for a season as ``(result code, sacrifice flag, count)``, the league reference.

    One grouped read of the season; kept in memory per process for ``ttl`` seconds so a page view does not aggregate
    again (an in-memory database is never cached). A NULL result is code -1, which ``rolling_stats`` counts as a plate
    appearance and nothing else, as it does in a player's series. Read-only.
    """
    path = _db_file(conn)

    def read() -> list[tuple[int, int, int]]:
        return [(int(r[0]), int(r[1] or 0), int(r[2])) for r in conn.execute(
            "SELECT COALESCE(result, -1), sac, COUNT(*) FROM plate_appearances WHERE year = ? AND game_type = ? "
            "GROUP BY COALESCE(result, -1), sac", (season, REGULAR_SEASON))]

    if path is None:
        return read()
    key = (path, season)
    hit = _MIX_CACHE.get(key)
    if hit is not None and _now() - hit[0] < ttl:
        return hit[1]
    with _MIX_LOCK:
        hit = _MIX_CACHE.get(key)
        if hit is not None and _now() - hit[0] < ttl:
            return hit[1]
        value = read()
        while len(_MIX_CACHE) >= _CACHE_SIZE and key not in _MIX_CACHE:
            _MIX_CACHE.pop(next(iter(_MIX_CACHE)))
        _MIX_CACHE[key] = (_now(), value)
        return value


_CLASS_CACHE: dict[tuple[str, int], tuple[float, Optional[tuple[int, ...]]]] = {}
_CLASS_LOCK = threading.Lock()


def league_class_counts(conn: sqlite3.Connection, season: int, ttl: float = CONTACT_TTL) -> Optional[tuple[int, ...]]:
    """The number of the league's regular-season batted balls in each of the six classes (``ball_classes.KEYS`` order) for a season, None
    when the season has no batted balls. Every batted ball is classified once (one read, about 0.1 s on a full season) and the counts are kept
    in memory per process for ``ttl`` seconds (an in-memory database is never cached). A tuple, so a caller cannot change what is cached.
    Read-only."""
    from statsplusplus import ball_classes as bc

    path = _db_file(conn)

    def read() -> Optional[tuple[int, ...]]:
        counts = [0] * len(bc.KEYS)
        for r in conn.execute("SELECT exit_velo, launch_angle, result, sac " + _BATTED_SQL, (season, REGULAR_SEASON)):
            if cq.is_batted({"exit_velo": r[0], "launch_angle": r[1], "result": r[2], "sac": r[3]}):
                counts[bc.class_index(r[0], r[1])] += 1
        return tuple(counts) if sum(counts) else None

    if path is None:
        return read()
    key = (path, season)
    hit = _CLASS_CACHE.get(key)
    if hit is not None and _now() - hit[0] < ttl:
        return hit[1]
    with _CLASS_LOCK:
        hit = _CLASS_CACHE.get(key)
        if hit is not None and _now() - hit[0] < ttl:
            return hit[1]
        value = read()
        while len(_CLASS_CACHE) >= _CACHE_SIZE and key not in _CLASS_CACHE:
            _CLASS_CACHE.pop(next(iter(_CLASS_CACHE)))
        _CLASS_CACHE[key] = (_now(), value)
        return value


_BARREL_CACHE: dict[tuple[str, int], tuple[float, dict[int, tuple[int, int]]]] = {}


def pitcher_barrel_counts(conn: sqlite3.Connection, season: int, ttl: float = CONTACT_TTL) -> dict[int, tuple[int, int]]:
    """``{pitcher_id: (barrels, batted balls)}`` for the regular season: the Barrel class of ``ball_classes`` (the Statcast tab's
    definition, not the aggregate's model-based barrel) over every batted ball he allowed. One read of the season's batted balls,
    each classified once, kept in memory per process for ``ttl`` seconds (an in-memory database is never cached). Read-only."""
    from statsplusplus import ball_classes as bc

    path = _db_file(conn)

    def read() -> dict[int, tuple[int, int]]:
        out: dict[int, list[int]] = {}
        for pid, ev, la, res, sac in conn.execute(
                "SELECT pitcher_id, exit_velo, launch_angle, result, sac " + _BATTED_SQL + "AND pitcher_id IS NOT NULL", (season, REGULAR_SEASON)):
            if cq.is_batted({"exit_velo": ev, "launch_angle": la, "result": res, "sac": sac}):
                c = out.setdefault(pid, [0, 0])
                c[0] += bc.classify(ev, la) == "barrel"
                c[1] += 1
        return {p: (c[0], c[1]) for p, c in out.items()}

    if path is None:
        return read()
    key = (path, season)
    hit = _BARREL_CACHE.get(key)
    if hit is not None and _now() - hit[0] < ttl:
        return hit[1]
    with _CLASS_LOCK:
        hit = _BARREL_CACHE.get(key)
        if hit is not None and _now() - hit[0] < ttl:
            return hit[1]
        value = read()
        while len(_BARREL_CACHE) >= _CACHE_SIZE and key not in _BARREL_CACHE:
            _BARREL_CACHE.pop(next(iter(_BARREL_CACHE)))
        _BARREL_CACHE[key] = (_now(), value)
        return value


def league_class_shares(conn: sqlite3.Connection, season: int, ttl: float = CONTACT_TTL) -> Optional[tuple[float, ...]]:
    """The share of the league's batted balls in each of the six classes (``ball_classes.KEYS`` order), the class key's league tick; None when the
    season has no batted balls. From ``league_class_counts`` (same cache); a tuple."""
    counts = league_class_counts(conn, season, ttl)
    if counts is None:
        return None
    n = sum(counts)
    return tuple(c / n for c in counts)


def _stamp(conn: sqlite3.Connection, season: int) -> tuple[Any, ...]:
    """A fingerprint of the season's batted balls: new rows and in-place changes to a value, result, sacrifice flag or
    date all move it. It reads every batted ball (63 ms on a 240,011-row season), so callers on a page path use the TTL
    and only look again when it has run out."""
    return tuple(conn.execute(
        "SELECT COUNT(*), MAX(pa_id), SUM(exit_velo), SUM(launch_angle), SUM(result), SUM(sac), SUM(julianday(date)) "
        f"{_BATTED_SQL}", (season, REGULAR_SEASON)).fetchone())


def _db_file(conn: sqlite3.Connection) -> Optional[str]:
    """The database file of a connection; None for an in-memory database, which has no stable identity to cache on."""
    return conn.execute("PRAGMA database_list").fetchone()[2] or None


def _ident(path: str, season: int, woba: LeagueWoba) -> tuple[Any, ...]:
    """What the cached model is for: the database file, season and weights."""
    return (path, season, tuple(sorted(woba.weights.items())))


def _build(conn: sqlite3.Connection, season: int, woba: LeagueWoba) -> LeagueContact:
    rows = load_batted_balls(conn, season)
    gate = cq.validate(rows, woba.weights)
    if not gate.passed:
        return LeagueContact(None, gate)
    model = cq.fit(rows, woba.weights)
    return LeagueContact(model, gate)


def league_contact_model(conn: sqlite3.Connection, woba: LeagueWoba, year: Optional[int] = None,
                         ttl: float = CONTACT_TTL) -> Optional[LeagueContact]:
    """The league's contact-quality model and its gate result; None when the league has no batted balls.

    Show a contact-quality series only when ``.usable`` (the gate passed). Nothing is stored: the model is rebuilt from
    ``plate_appearances`` and kept in memory per process. A model built or checked less than ``ttl`` seconds ago is
    returned without reading the batted balls again (a page view costs nothing), so a change to the stored rows shows
    up after at most ``ttl`` seconds; after that the season's fingerprint is read once, and the model is rebuilt only
    when it changed. An in-memory database is never cached. One build at a time: concurrent callers wait for it, and
    a build that raises releases the lock and caches nothing.
    """
    season = _season(conn, year)
    if season is None:
        return None
    path = _db_file(conn)
    if path is None:                                 # in-memory database: nothing stable to key on, so never cached
        return _build(conn, season, woba) if _stamp(conn, season)[0] else None
    ident = _ident(path, season, woba)
    entry = _CONTACT_CACHE.get(ident)
    if entry is not None and _now() - entry.verified < ttl:
        return entry.value  # type: ignore[no-any-return]
    stamp = _stamp(conn, season)
    if not stamp[0]:                                 # no batted balls
        return None
    with _CACHE_LOCK:
        entry = _CONTACT_CACHE.get(ident)
        if entry is not None and entry.stamp == stamp:
            entry.verified = _now()
            return entry.value  # type: ignore[no-any-return]
        value = _build(conn, season, woba)
        while len(_CONTACT_CACHE) >= _CACHE_SIZE and ident not in _CONTACT_CACHE:
            _CONTACT_CACHE.pop(next(iter(_CONTACT_CACHE)))
        _CONTACT_CACHE[ident] = _Entry(stamp, _now(), value)
        return value
