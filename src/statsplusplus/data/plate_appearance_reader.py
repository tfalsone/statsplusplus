"""Read a player's plate appearances and the league's wOBA calibration for ``rolling_stats`` (#145 slice 3).

Read-only: nothing here writes to the database or to any file. The ingest that fills ``plate_appearances`` is
``data/atbats_ingest.py``. No web wiring yet.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Optional

from statsplusplus import contact_quality as cq
from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.rolling_stats import LeagueWoba, PaSeries

_SIDE_COLUMN = {"batter": "batter_id", "pitcher": "pitcher_id"}
_WEIGHT_KEYS = ("ubb", "hbp", "b1", "b2", "b3", "hr")
_SELECT = "pa_id, date, time, game_id, game_type, team_id, inning, outs, result, sac"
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
    """A league's contact-quality model and its validation gate."""
    model: cq.ContactModel
    gate: cq.GateResult


_CONTACT_CACHE: dict[tuple[Any, ...], Optional[LeagueContact]] = {}
_CACHE_SIZE = 8


def clear_contact_cache() -> None:
    _CONTACT_CACHE.clear()


def league_contact_model(conn: sqlite3.Connection, woba: LeagueWoba, year: Optional[int] = None) -> Optional[LeagueContact]:
    """The league's contact-quality model and whether it passed the gate; None when the league has no batted balls.

    Nothing is stored: the model is rebuilt from ``plate_appearances`` and kept in memory per process, keyed on the
    database, the season, the weights and how many batted balls there are (so new rows rebuild it). Callers show the
    expected-wOBA series only when ``.gate.passed``.
    """
    season = _season(conn, year)
    if season is None:
        return None
    count, last = conn.execute(f"SELECT COUNT(*), MAX(pa_id) {_BATTED_SQL}", (season, REGULAR_SEASON)).fetchone()
    if not count:
        return None
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    key = (path, season, tuple(sorted(woba.weights.items())), count, last)
    if key not in _CONTACT_CACHE:
        rows = load_batted_balls(conn, season)
        model = cq.fit(rows, woba.weights)
        if len(_CONTACT_CACHE) >= _CACHE_SIZE:
            _CONTACT_CACHE.pop(next(iter(_CONTACT_CACHE)))
        _CONTACT_CACHE[key] = LeagueContact(model, cq.validate(rows, woba.weights))
    return _CONTACT_CACHE[key]
