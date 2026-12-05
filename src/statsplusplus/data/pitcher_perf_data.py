"""Inputs of the pitcher performance modifier from a league database (pitcher-evaluation step 6, design 5.3).

``performance_population`` gives every pitcher with a qualifying minor-league line in one season (at least
``PERF_MIN_IP`` at the level he pitched most, under ``PERF_SAMPLE_MAX_MLB_IP`` MLB innings through that season) his
perf (FIP better than his level's environment), the spine's expectation from the ratings he is given, and the residual
of perf on that expectation over the whole population. The batch (current ratings, the prior season) and the
development-rate measurement (ratings at a cycle start, the season before the cycle) call the same function, so the
residual means the same in both.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any, Mapping, Optional

from statsplusplus.evaluation.constants import PERF_MIN_IP, PERF_SAMPLE_MAX_MLB_IP
from statsplusplus.evaluation.pitcher_perf import expected_fip_core, fip_core, residuals
from statsplusplus.models.pitcher_runs import PitcherRunSpace


@dataclass(frozen=True)
class PerfObs:
    """One pitcher's prior-season line: level-relative FIP (``perf``, runs per 9, positive = better), the spine's
    expectation from his ratings (``xperf``), the residual over the population, innings and the level."""

    perf: float
    xperf: float
    resid: float
    ip: float
    level: int
    league_id: int


def levels_of(settings: Mapping[str, Any]) -> dict[int, int]:
    """MiLB league id -> level (2 AAA ... 6 rookie) from ``league_settings.json``'s cumulative ``milb_league_map``
    (historical leagues included), else its ``minor_leagues``."""
    out: dict[int, int] = {}
    for lid, v in (settings.get("milb_league_map") or {}).items():
        lv = v.get("level") if isinstance(v, dict) else v
        if lv is not None:
            out[int(lid)] = int(lv)
    for ml in settings.get("minor_leagues") or []:
        if ml.get("lid") is not None and ml.get("level") is not None:
            out.setdefault(int(ml["lid"]), int(ml["level"]))
    return out


def perf_season(conn: sqlite3.Connection, year: int) -> int:
    """The prior season of an evaluation in ``year``: ``year`` once its regular season is complete, else ``year - 1``.

    Complete = it has played at least ``QUIET_MIN_SEASON_SHARE`` of the median earlier season's regular-season games
    (the development-rate measurement's rule; the games table holds no unplayed schedule)."""
    from statsplusplus.data.development_rates import QUIET_MIN_SEASON_SHARE
    try:
        counts = dict(conn.execute(
            """SELECT CAST(substr(date, 1, 4) AS INTEGER), COUNT(*) FROM games
               WHERE game_type = 0 AND played = 1 GROUP BY 1""").fetchall())
    except sqlite3.Error:
        return year - 1
    earlier = sorted(v for y, v in counts.items() if y < year)
    if not earlier:
        return year - 1
    med = earlier[len(earlier) // 2]
    return year if counts.get(year, 0) >= QUIET_MIN_SEASON_SHARE * med else year - 1


def _lines(conn: sqlite3.Connection, season: int, levels: Mapping[int, int]
           ) -> tuple[dict[int, tuple[int, int, float, float]], dict[int, float]]:
    """Per pitcher, the season's line at the MiLB league he pitched most ``(league_id, level, ip, fip core)``, and the
    IP-weighted environment FIP core of every MiLB league (all its pitchers)."""
    per: dict[int, list[tuple[int, int, float, float]]] = {}
    env: dict[int, list[float]] = {}
    for pid, lid, outs, hr, bb, hbp, k in conn.execute(
            """SELECT player_id, league_id, SUM(outs), SUM(hra), SUM(bb), SUM(COALESCE(hp, 0)), SUM(k)
               FROM pitching_stats WHERE split_id = 1 AND league_id IS NOT NULL AND year = ? GROUP BY 1, 2""", (season,)):
        lv = levels.get(int(lid))
        if lv is None or not outs:
            continue
        ip = outs / 3.0
        f = fip_core(hr or 0, bb or 0, hbp or 0, k or 0, ip)
        per.setdefault(int(pid), []).append((int(lid), lv, ip, f))
        e = env.setdefault(int(lid), [0.0, 0.0])
        e[0] += f * ip
        e[1] += ip
    best = {pid: max(ls, key=lambda x: x[2]) for pid, ls in per.items()}
    return best, {lid: s / w for lid, (s, w) in env.items() if w > 0}


def _mlb_ip(conn: sqlite3.Connection, season: int) -> dict[int, float]:
    return {int(r[0]): float(r[1] or 0) for r in conn.execute(
        "SELECT player_id, SUM(outs) / 3.0 FROM pitching_stats WHERE split_id = 1 AND league_id IS NULL AND year <= ? "
        "GROUP BY 1", (season,))}


def performance_population(conn: sqlite3.Connection, season: int, levels: Mapping[int, int], space: PitcherRunSpace,
                           ratings: Mapping[int, Mapping[str, Optional[float]]]) -> dict[int, PerfObs]:
    """``PerfObs`` of every pitcher in ``ratings`` (20-80 stuff / movement / control; the league's movement tool) with a
    qualifying ``season`` line; the residual is fitted over exactly this population."""
    lines, env = _lines(conn, season, levels)
    mlb = _mlb_ip(conn, season)
    keep: list[tuple[int, float, float, float, int, int]] = []
    for pid, (lid, lv, ip, f) in lines.items():
        tools = ratings.get(pid)
        if tools is None or ip < PERF_MIN_IP or mlb.get(pid, 0.0) >= PERF_SAMPLE_MAX_MLB_IP or lid not in env:
            continue
        keep.append((pid, -(f - env[lid]), -expected_fip_core(space, tools), ip, lv, lid))
    if not keep:
        return {}
    res, _ = residuals([k[1] for k in keep], [k[2] for k in keep])
    return {pid: PerfObs(perf, x, r, ip, lv, lid) for (pid, perf, x, ip, lv, lid), r in zip(keep, res)}


def current_ratings(conn: sqlite3.Connection, movement_tool: str, scale: str) -> dict[int, dict[str, Optional[float]]]:
    """Current 20-80 stuff / movement tool / control of every pitcher (``latest_ratings``)."""
    from statsplusplus.config.ratings import norm_continuous
    mcol = "hra" if movement_tool == "hra" else "mov"
    out: dict[int, dict[str, Optional[float]]] = {}
    for pid, s, m, c in conn.execute(
            f"""SELECT r.player_id, r.stf, r.{mcol}, r.ctrl FROM latest_ratings r JOIN players p USING(player_id)
                WHERE p.role IN (11, 12, 13) OR p.pos = 1"""):
        v = [norm_continuous(x, scale) if x is not None else None for x in (s, m, c)]
        if None not in v:
            out[int(pid)] = {"stuff": v[0], "movement": v[1], "control": v[2]}
    return out
