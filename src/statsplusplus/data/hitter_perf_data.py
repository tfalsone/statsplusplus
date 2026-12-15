"""A hitter's prior-season minor-league OPS against what his ratings predict (the player page's MiLB panel).

The hitter counterpart of ``pitcher_perf_data.performance_population``: every hitter with a qualifying line in one
season (at least ``HITTER_PERF_MIN_PA`` at the MiLB league he batted most, under ``HITTER_PERF_SAMPLE_MAX_MLB_PA`` MLB
plate appearances through that season) gets his OPS above his league's environment (``perf``), the projected wOBA of
his current ratings (``xperf``; the evaluation's ``ratings.proj_woba``) and the residual of perf on xperf over the whole
population, in OPS points. One level, one season: no level discount table. Display only; nothing in the grade reads it.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Mapping

from statsplusplus.evaluation.constants import HITTER_PERF_MIN_PA, HITTER_PERF_SAMPLE_MAX_MLB_PA
from statsplusplus.evaluation.pitcher_perf import residuals


@dataclass(frozen=True)
class HitterPerfObs:
    """One hitter's season line: OPS above his league (``perf``), his ratings' projected wOBA (``xperf``), the residual
    over the population (OPS points, positive = better), plate appearances and the level."""

    perf: float
    xperf: float
    resid: float
    pa: float
    level: int
    league_id: int


def _ops(ab: float, h: float, d: float, t: float, hr: float, bb: float, hbp: float, sf: float) -> float:
    obp_den = ab + bb + hbp + sf
    obp = (h + bb + hbp) / obp_den if obp_den else 0.0
    slg = (h + d + 2 * t + 3 * hr) / ab if ab else 0.0
    return obp + slg


def hitter_performance_population(conn: sqlite3.Connection, season: int, levels: Mapping[int, int]
                                  ) -> dict[int, HitterPerfObs]:
    """``HitterPerfObs`` of every hitter with a stored projected wOBA and a qualifying ``season`` line."""
    per: dict[int, list[tuple[int, int, float, float]]] = {}
    env: dict[int, list[float]] = {}
    for pid, lid, pa, ab, h, d, t, hr, bb, hbp, sf in conn.execute(
            """SELECT player_id, league_id, SUM(pa), SUM(ab), SUM(h), SUM(d), SUM(t), SUM(hr), SUM(bb),
                      SUM(COALESCE(hbp, 0)), SUM(COALESCE(sf, 0))
               FROM batting_stats WHERE split_id = 1 AND league_id IS NOT NULL AND year = ? GROUP BY 1, 2""",
            (season,)):
        lv = levels.get(int(lid))
        if lv is None or not pa or not ab:
            continue
        ops = _ops(*(float(x or 0) for x in (ab, h, d, t, hr, bb, hbp, sf)))
        per.setdefault(int(pid), []).append((int(lid), lv, float(pa), ops))
        e = env.setdefault(int(lid), [0.0, 0.0])
        e[0] += ops * pa
        e[1] += pa
    envm = {lid: s / w for lid, (s, w) in env.items() if w > 0}
    mlb = {int(r[0]): float(r[1] or 0) for r in conn.execute(
        "SELECT player_id, SUM(pa) FROM batting_stats WHERE split_id = 1 AND league_id IS NULL AND year <= ? GROUP BY 1",
        (season,))}
    woba = {int(r[0]): float(r[1]) for r in conn.execute(
        "SELECT player_id, proj_woba FROM latest_ratings WHERE proj_woba IS NOT NULL")}
    keep: list[tuple[int, float, float, float, int, int]] = []
    for pid, ls in per.items():
        lid, lv, pa, ops = max(ls, key=lambda x: x[2])
        if pid not in woba or pa < HITTER_PERF_MIN_PA or mlb.get(pid, 0.0) >= HITTER_PERF_SAMPLE_MAX_MLB_PA:
            continue
        keep.append((pid, ops - envm[lid], woba[pid], pa, lv, lid))
    if len(keep) < 3:
        return {}
    res, _ = residuals([k[1] for k in keep], [k[2] for k in keep])
    return {pid: HitterPerfObs(perf, x, r, pa, lv, lid) for (pid, perf, x, pa, lv, lid), r in zip(keep, res)}
