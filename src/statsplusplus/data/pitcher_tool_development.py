"""Per-league measurement of how a pitcher's three tools develop apart (finalization §7f; display only).

Reads the league's ratings history over the cycles its pitcher unit measurement kept (no engine switch, no long gap), builds
one player-year per pitcher and season (the earliest cycle on ties) of the three tools' one-year changes, and hands them to
``evaluation.pitcher_tool_split.measure`` with the joint rows the league's path tables draw. Pooled over every usable season;
shrunk to the common prior where the sample is thin. Stored on the league's pitcher rates (``pitchers.pitcher_tools``); a
league with no usable cycle stores nothing and runs on the prior.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any, Mapping, Optional, Sequence

from statsplusplus.config.ratings import norm_continuous
from statsplusplus.data.development_rates import TOOL_COLUMNS
from statsplusplus.evaluation import hitter_tool_split as hts
from statsplusplus.evaluation import pitcher_tool_split as pts

_PITCHER_ROLES = (11, 12, 13)
MIN_GAP = 3.0                 # rating points: a tool needs this much gap at the start of the cycle
MIN_AGE, MAX_AGE = 17, 27


def _age(dob: str, d: str) -> int:
    a, b = date.fromisoformat(dob[:10]), date.fromisoformat(d)
    return b.year - a.year - ((b.month, b.day) < (a.month, a.day))


def player_years(conn: sqlite3.Connection, *, scale: str, movement_tool: str, cycles: Sequence[tuple[str, str]],
                 seasons: Sequence[int]) -> list[pts.Unit]:
    """One player-year per pitcher and season: the three tools' one-year rating changes over the earliest cycle in which the
    pitcher is aged 17-27 at the start with a gap of at least ``MIN_GAP`` in all three tools (stuff, the league's movement
    tool, control)."""
    roles = ",".join(str(r) for r in _PITCHER_ROLES)
    dob = {int(r[0]): str(r[1]) for r in conn.execute(
        f"SELECT player_id, date_of_birth FROM players WHERE role IN ({roles}) AND date_of_birth IS NOT NULL")}
    cols = [TOOL_COLUMNS["stuff"], TOOL_COLUMNS[movement_tool], TOOL_COLUMNS["control"]]
    dates = sorted({d for c in cycles for d in c})
    if not dates:
        return []
    sel = ", ".join(f"h.{c}, h.pot_{c}" for c in cols)
    marks = ",".join("?" * len(dates))
    snaps: dict[str, dict[int, tuple[list[Optional[float]], list[Optional[float]]]]] = {}
    try:
        rows_db = conn.execute(f"SELECT h.snapshot_date, h.player_id, {sel} FROM ratings_history h "
                               f"WHERE h.snapshot_date IN ({marks})", dates).fetchall()
    except sqlite3.OperationalError:       # a history table without the pitchers' rating columns: nothing to measure
        return []
    for row in rows_db:
        pid = int(row[1])
        if pid not in dob:
            continue
        v = [norm_continuous(x, scale) for x in row[2:]]
        snaps.setdefault(str(row[0]), {})[pid] = ([v[0], v[2], v[4]], [v[1], v[3], v[5]])
    best: dict[tuple[int, int], tuple[str, pts.Unit]] = {}
    for (d0, d1), season in zip(cycles, seasons):
        s0, s1 = snaps.get(d0, {}), snaps.get(d1, {})
        for pid, (cur0, pot0) in s0.items():
            age = _age(dob[pid], d0)
            if not MIN_AGE <= age <= MAX_AGE or pid not in s1:
                continue
            cur1 = s1[pid][0]
            found: list[tuple[int, float, float]] = []
            for t in range(3):
                c0, p0, c1 = cur0[t], pot0[t], cur1[t]
                if c0 is not None and p0 is not None and c1 is not None and p0 - c0 >= MIN_GAP:
                    found.append((t, float(p0) - float(c0), float(c1) - float(c0)))
            if len(found) < 3:
                continue
            key = (pid, season)
            if key not in best or d0 < best[key][0]:
                best[key] = (d0, (pid, age, tuple(found)))
    return [v[1] for v in best.values()]


def measure_pitcher_tools(conn: sqlite3.Connection, *, scale: str, movement_tool: str, cycles: Sequence[tuple[str, str]],
                          seasons: Sequence[int], rows: Mapping[int, Sequence[Sequence[float]]]) -> dict[str, Any]:
    """The league's per-tool split (``{}`` when there is no usable sample: the evaluation then uses the common prior).
    ``rows`` are the joint rows the league's pitcher paths draw, by age (``pitcher_dist.rows_by_age_of``)."""
    if not cycles:
        return {}
    units = player_years(conn, scale=scale, movement_tool=movement_tool, cycles=cycles, seasons=seasons)
    out = pts.measure(units, {a: [tuple(float(v) for v in r) for r in rs] for a, rs in rows.items()},
                      hts.rating_step(scale))
    return out or {}
