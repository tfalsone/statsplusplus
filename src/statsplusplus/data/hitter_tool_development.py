"""Per-league measurement of how a hitter's five bat tools develop apart (finalization §6z7).

Reads the league's ratings history over the cycles its unit measurement kept (no engine switch, no long gap), builds one
player-year per hitter and season (the cycle with the most tools, earliest on ties) of the five tools' one-year changes, and
hands them to ``evaluation.hitter_tool_split.measure``. Pooled over every usable season; shrunk to the common prior where the
sample is thin. Stored on the league's hitter rates (``hitters.hitter_tools``); a league with no usable cycle stores nothing
and runs on the prior.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any, Mapping, Optional, Sequence

from statsplusplus.config.ratings import norm_continuous
from statsplusplus.evaluation import hitter_tool_split as hts

_PITCHER_ROLES = (11, 12, 13)
MIN_GAP = 3.0                 # rating points: a tool needs this much gap at the start of the cycle
MIN_AGE, MAX_AGE = 17, 27
PA_ESTABLISHED = 250          # hitters with this many MLB PA before the cycle are not prospects


def _age(dob: str, d: str) -> int:
    a, b = date.fromisoformat(dob[:10]), date.fromisoformat(d)
    return b.year - a.year - ((b.month, b.day) < (a.month, a.day))


def shared_rows(rates_raw: Mapping[str, Any]) -> dict[int, list[float]]:
    """The bat unit's yearly shares at each age: the rows the hitter path tables draw (``rates_raw`` = the league's
    ``{"hitters": ...}`` rates before the common-prior blend is applied to anything else)."""
    from statsplusplus.evaluation.pitcher_dist import rows_by_age_of
    from statsplusplus.evaluation.service import _hitter_row_rates_from
    rows = rows_by_age_of(_hitter_row_rates_from(rates_raw))
    return {a: [float(r[0]) for r in rs] for a, rs in rows.items() if rs}


def player_years(conn: sqlite3.Connection, *, scale: str, cycles: Sequence[tuple[str, str]],
                 seasons: Sequence[int]) -> list[hts.Unit]:
    """One player-year per hitter and season: the five tools' one-year rating changes over the cycle with the most tools
    (earliest start on ties), for prospects aged 17-27 at the start with a gap of at least ``MIN_GAP`` in the tool."""
    roles = ",".join(str(r) for r in _PITCHER_ROLES)
    dob = {int(r[0]): str(r[1]) for r in conn.execute(
        f"SELECT player_id, date_of_birth FROM players WHERE role NOT IN ({roles}) AND date_of_birth IS NOT NULL")}
    dates = sorted({d for c in cycles for d in c})
    cols = ", ".join(f"h.{c}, h.pot_{c}" for c in hts.RATING_COLUMNS.values())
    marks = ",".join("?" * len(dates))
    snaps: dict[str, dict[int, tuple[list[Optional[float]], list[Optional[float]]]]] = {}
    try:
        rows_db = conn.execute(f"SELECT h.snapshot_date, h.player_id, {cols} FROM ratings_history h "
                               f"WHERE h.snapshot_date IN ({marks})", dates).fetchall()
    except sqlite3.OperationalError:       # a history table without the five bat tools: nothing to measure
        return []
    for row in rows_db:
        pid = int(row[1])
        if pid not in dob:
            continue
        vals = [norm_continuous(v, scale) for v in row[2:]]
        snaps.setdefault(str(row[0]), {})[pid] = ([vals[2 * i] for i in range(5)], [vals[2 * i + 1] for i in range(5)])
    pa_cache: dict[int, dict[int, float]] = {}

    def pa_before(year: int) -> dict[int, float]:
        if year not in pa_cache:
            try:
                pa_cache[year] = {int(r[0]): float(r[1] or 0.0) for r in conn.execute(
                    "SELECT player_id, SUM(pa) FROM mlb_batting_stats WHERE split_id=1 AND year<? GROUP BY player_id", (year,))}
            except sqlite3.Error:
                pa_cache[year] = {}
        return pa_cache[year]

    best: dict[tuple[int, int], tuple[tuple[int, str], hts.Unit]] = {}
    for (d0, d1), season in zip(cycles, seasons):
        s0, s1 = snaps.get(d0, {}), snaps.get(d1, {})
        pa = pa_before(int(d0[:4]))
        for pid, (cur0, pot0) in s0.items():
            age = _age(dob[pid], d0)
            if not MIN_AGE <= age <= MAX_AGE or pid not in s1 or pa.get(pid, 0.0) >= PA_ESTABLISHED:
                continue
            cur1 = s1[pid][0]
            found: list[tuple[int, float, float]] = []
            for t in range(5):
                c0, p0, c1 = cur0[t], pot0[t], cur1[t]
                if c0 is not None and p0 is not None and c1 is not None and p0 - c0 >= MIN_GAP:
                    found.append((t, float(p0) - float(c0), float(c1) - float(c0)))
            rows = tuple(found)
            if len(rows) < 3:
                continue
            key, score = (pid, season), (-len(rows), d0)
            if key not in best or score < best[key][0]:
                best[key] = (score, (pid, age, rows))
    return [v[1] for v in best.values()]


def measure_hitter_tools(conn: sqlite3.Connection, *, scale: str, cycles: Sequence[tuple[str, str]],
                         seasons: Sequence[int], rates_raw: Mapping[str, Any]) -> dict[str, Any]:
    """The league's per-tool split (``{}`` when there is no usable sample: the evaluation then uses the common prior)."""
    if not cycles:
        return {}
    units = player_years(conn, scale=scale, cycles=cycles, seasons=seasons)
    out = hts.measure(units, shared_rows(rates_raw), hts.rating_step(scale))
    return out or {}
