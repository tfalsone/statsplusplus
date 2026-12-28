"""Read a player's plate appearances and the league's wOBA calibration for ``rolling_stats`` (#145 slice 3).

Read-only: nothing here writes to the database or to any file. The ingest that fills ``plate_appearances`` is
``data/atbats_ingest.py``. No web wiring yet.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Optional

from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.rolling_stats import LeagueWoba

_SIDE_COLUMN = {"batter": "batter_id", "pitcher": "pitcher_id"}
_WEIGHT_KEYS = ("ubb", "hbp", "b1", "b2", "b3", "hr")
_SELECT = "pa_id, date, time, game_id, team_id, inning, outs, result, sac"


def load_series(conn: sqlite3.Connection, player_id: int, *, side: str = "batter",
                year: Optional[int] = None) -> list[dict[str, Any]]:
    """One player's plate appearances for one season, in (date, time, game, inning, outs, id) order.

    ``side="batter"`` reads the PAs he had; ``side="pitcher"`` the PAs he faced. A traded player is one series: rows
    are matched on the player, never on the team. ``year`` defaults to the player's latest season stored.
    """
    column = _SIDE_COLUMN[side]            # a fixed column name, never built from the caller's input
    if year is None:
        year = conn.execute(f"SELECT MAX(year) FROM plate_appearances WHERE {column} = ?", (player_id,)).fetchone()[0]
        if year is None:
            return []
    cur = conn.execute(
        f"SELECT {_SELECT} FROM plate_appearances WHERE {column} = ? AND year = ? "
        "ORDER BY date, time, game_id, inning, outs, pa_id", (player_id, year))
    names = [d[0] for d in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def load_league_woba(league_dir: Path) -> Optional[LeagueWoba]:
    """The league's wOBA weights, league wOBA and wOBA scale from its calibration, or None when it has none.

    None means wOBA cannot be shown for this league (the other rolling stats do not need it).
    """
    space = load_evaluation_context(Path(league_dir)).run_space
    if not space:
        return None
    weights = space.get("woba_weights")
    lg, scale = space.get("lg_woba"), space.get("woba_scale")
    if not isinstance(weights, dict) or not all(isinstance(weights.get(k), (int, float)) for k in _WEIGHT_KEYS):
        return None
    if not isinstance(lg, (int, float)) or not isinstance(scale, (int, float)):
        return None
    return LeagueWoba(weights={k: float(weights[k]) for k in _WEIGHT_KEYS}, lg_woba=float(lg), woba_scale=float(scale))
