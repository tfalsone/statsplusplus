"""The innings behind a pitcher's FIP (#145): outs recorded while he faced each batter, and the league's FIP constant.

Display only: nothing here feeds FV, composite or surplus, and nothing is stored.

``plate_appearances`` keeps the outs BEFORE each plate appearance, never the outs made on it, so a pitcher's outs are
derived from the rows around his: within one half-inning (game, inning, batting team) the PAs are grouped by the outs
before them, and the gap from a group's outs to the next group's is the number of outs made in that group. The gap is
given to the group's last out-type PA (strikeout, ground out, air out), or to its last PA when none is, so a double
play counts two outs, a runner caught stealing is an out on the PA he was running in, and a batter who reaches on a
fielder's choice or an error is not counted. The last group of a half-inning is closed at 3 outs.

What it cannot see, and the one place it misses: in a game's LAST inning the data cannot tell a half-inning that ended
(3 outs) from a game that ended early (a walk-off, or a home team ahead after eight and a half). The last group there is
closed at 3 outs only when its last PA is an out; otherwise the outs after it are unknown and counted as none. A runner
thrown out for the last out of that inning, or the outs made in a walk-off, can therefore be missed. Measured against the
stored pitching lines of one league (522 pitchers, 201,340 batters faced, every count exact): derived outs were 0.55% below
the stored outs in total, 2.0 outs per pitcher on average (0.7 of an inning over a season), at most 15, and correlated
0.9999 with them; counting only the batter's own outs (a strikeout or an out in play) was 2.6% low and 7.1 outs per pitcher
off. A window of 100 batters faced is about 70 outs, so the error in a window's innings is well under 1%.

Two attributions the data cannot settle, both counted on the last play of a group of plate appearances at the same outs:
a dropped third strike (the batter reaches, the result is still a strikeout) leaves the group's one out on its last
out-type play, not on the strikeout; and an out made on the bases (caught stealing, a pickoff) after a pitching change goes
to the group's last plate appearance, whoever was pitching. The half-inning's total is always right; which pitcher is
credited can be off by one out in these cases.

``league_fip_constant`` is FIP's constant from the league's own stored pitching lines (earned runs, innings, home runs,
walks, hit batters, strikeouts), so the league's FIP over its STORED innings equals its earned run average. A pitcher's
innings are derived (see above, about 0.55% low), so a league-average pitcher's FIP is close to the league ERA and not exactly
it. The constant is not offered, and FIP is hidden, until the league has MIN_LEAGUE_OUTS stored outs (1,000 innings, about
the first week of a season). No external table is used.
"""

from __future__ import annotations

import sqlite3
import threading
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Optional

from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.rolling_stats import FIP_WEIGHTS          # home runs, walks plus hit batters, strikeouts: one definition

OUT_RESULTS = (1, 4, 5)          # strikeout, ground-ball out, air out: the results that are an out on the batter
_CHUNK = 400                     # game ids per query (SQLite's limit on bound parameters is far above this)
MIN_LEAGUE_OUTS = 3000           # a league constant needs at least this many stored outs (1,000 innings); a fixed floor, not tuned


def outs_by_pa(rows: Iterable[Mapping[str, Any]]) -> dict[int, int]:
    """``{pa_id: outs made on that plate appearance}`` for whole games of plate appearances.

    ``rows`` must hold every plate appearance of each game it names (``pa_id``, ``game_id``, ``inning``, ``team_id`` (the
    batting team), ``outs`` (before the PA) and ``result``): the outs on a PA come from the PAs after it. See the module
    docstring for the rule and for what it misses.
    """
    halves: dict[tuple[Any, Any, Any], list[Mapping[str, Any]]] = defaultdict(list)
    last_inning: dict[Any, int] = {}
    for r in rows:
        halves[(r["game_id"], r["inning"], r["team_id"])].append(r)
        last_inning[r["game_id"]] = max(last_inning.get(r["game_id"], 0), r["inning"] or 0)
    made: dict[int, int] = {}
    for (game, inning, _team), prs in halves.items():
        groups: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
        for r in sorted(prs, key=lambda x: (int(x["outs"] or 0), x["pa_id"])):
            groups[int(r["outs"] or 0)].append(r)
            made[r["pa_id"]] = 0
        keys = sorted(groups)
        for i, outs in enumerate(keys):
            group = groups[outs]
            if i + 1 < len(keys):
                after = keys[i + 1]
            elif (inning or 0) < last_inning[game] or group[-1]["result"] in OUT_RESULTS:
                after = 3
            else:
                after = outs                                  # the game's last half-inning ended on a PA that is not an out
            outlike = [r for r in group if r["result"] in OUT_RESULTS]
            if after > outs:
                made[(outlike or group)[-1]["pa_id"]] += after - outs
    return made


def load_outs(conn: sqlite3.Connection, games: Iterable[int], season: int) -> dict[int, int]:
    """``outs_by_pa`` over every regular-season plate appearance of the given games (read-only, indexed on game id)."""
    made: dict[int, int] = {}
    ordered = sorted(set(games))
    for i in range(0, len(ordered), _CHUNK):
        part = ordered[i:i + _CHUNK]
        cur = conn.execute(
            "SELECT pa_id, game_id, inning, team_id, outs, result FROM plate_appearances WHERE year = ? AND game_type = ? "
            f"AND game_id IN ({','.join('?' * len(part))})", (season, reader.REGULAR_SEASON, *part))
        names = [d[0] for d in cur.description]
        made.update(outs_by_pa(dict(zip(names, row)) for row in cur.fetchall()))
    return made


@dataclass(frozen=True)
class FipConstant:
    """FIP's league constant and the league's earned run average it is built from."""
    constant: float
    lg_era: float


_CACHE: dict[tuple[str, int], tuple[float, Optional[FipConstant]]] = {}
_LOCK = threading.Lock()
_TTL = 60.0


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()


def league_fip_constant(conn: sqlite3.Connection, season: int) -> Optional[FipConstant]:
    """The league's FIP constant for a season: its ERA minus its raw FIP, both over the league's stored pitching lines
    (``mlb_pitching_stats``, overall split). None when the league has no such lines or fewer than MIN_LEAGUE_OUTS outs,
    and FIP is then not offered. Kept in memory for a minute per database file, as the league reference is."""
    path = reader._db_file(conn)
    key = (path or "", season)
    if path is not None:
        hit = _CACHE.get(key)
        if hit is not None and reader._now() - hit[0] < _TTL:
            return hit[1]
    try:
        row = conn.execute(
            "SELECT SUM(er), SUM(outs), SUM(hra), SUM(bb), SUM(hp), SUM(k) FROM mlb_pitching_stats WHERE year = ? AND split_id = 1",
            (season,)).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such" in str(exc):                              # a league without the view or table has no stored lines
            row = None
        else:
            raise
    value: Optional[FipConstant] = None
    if row is not None and (row[1] or 0) >= MIN_LEAGUE_OUTS and row[0] is not None:
        er, outs, hr, bb, hp, k = (float(x or 0) for x in row)
        innings = outs / 3.0
        raw = (FIP_WEIGHTS[0] * hr + FIP_WEIGHTS[1] * (bb + hp) + FIP_WEIGHTS[2] * k) / innings
        lg_era = 9.0 * er / innings
        value = FipConstant(constant=lg_era - raw, lg_era=lg_era)
    if path is not None:
        with _LOCK:
            _CACHE[key] = (reader._now(), value)
    return value
