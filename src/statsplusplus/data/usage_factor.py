"""Usage factor of the value path (finalization Phase 4, playing time): how much of its priced season a regular plays.

The model's WAR is priced at a basis season: hitters at the usage of the PA >= 300 hitters the runs -> WAR anchor is fitted
on (``calibrate._calibrate_run_space``, latest complete season), pitchers at the innings of the starters with 10+ GS and
relievers with 20+ IP. A regular who is injured, sent down or benched plays less. ``u`` is the expected usage of an ex-ante
regular, zero seasons included, divided by that basis, capped at 1, one value per role (hitters, SP, RP), flat in age and tier:

* ex-ante regular = a hitter with 450+ PA in the prior season (pitcher seasons of 20+ IP excluded), a starter (GS >= half of
  G, 20+ IP) or a reliever (5+ IP, otherwise) of the prior season;
* a regular with no line in season Y but a line in a later season is a zero season (injured all year, in the minors, or out
  and back) and counts as 0; one with no later line left the game and is not counted (rosters by season are not stored);
* seasons: the last ``USAGE_YEARS`` complete seasons up to ``game_year - 1`` (complete = its most-played player reached 90 %
  of the league's most-played season).

The league value shrinks toward the pooled cross-league prior by ``n / (n + USAGE_SHRINK_K)``, n = regular seasons counted.
Written by ``calibrate`` as ``USAGE_FACTOR``; ``compute_player_value`` multiplies the realized year WAR by it (the talent rate,
``war_rate``, and the peak WAR, FV and fv_continuous are untouched).
"""

from __future__ import annotations

import sqlite3
import statistics as st
from collections import defaultdict
from typing import Any

from statsplusplus.evaluation.constants import (
    PITCHER_RP_MIN_IP, PITCHER_SP_MIN_GS, PITCHER_USAGE_SP_SHARE, USAGE_APPLIED, USAGE_MIN_N, USAGE_PRIOR, USAGE_REGULAR_PA,
    USAGE_SHRINK_K, USAGE_YEARS,
)

ROLES = ("H", "SP", "RP")
_ANCHOR_PA = 300.0            # the runs -> WAR anchor's hitters (calibrate._calibrate_run_space)
_PITCHER_YEAR_IP = 20.0       # a hitter-season with this many innings pitched is a pitcher's, not a hitter's


def _lines(conn: sqlite3.Connection) -> tuple[dict[int, dict[int, tuple[float, float]]], dict[int, dict[int, tuple[float, float, float]]]]:
    bat: dict[int, dict[int, tuple[float, float]]] = defaultdict(dict)
    for pid, yr, pa, g in conn.execute(
            "SELECT player_id, year, SUM(pa), SUM(g) FROM mlb_batting_stats WHERE split_id = 1 GROUP BY player_id, year"):
        bat[int(pid)][int(yr)] = (float(pa or 0), float(g or 0))
    pit: dict[int, dict[int, tuple[float, float, float]]] = defaultdict(dict)
    for pid, yr, outs, g, gs in conn.execute(
            "SELECT player_id, year, SUM(outs), SUM(g), SUM(gs) FROM mlb_pitching_stats WHERE split_id = 1 GROUP BY player_id, year"):
        pit[int(pid)][int(yr)] = (float(outs or 0) / 3.0, float(g or 0), float(gs or 0))
    return bat, pit


def _complete_years(bat: dict[int, dict[int, tuple[float, float]]], last: int) -> list[int]:
    top: dict[int, float] = defaultdict(float)
    for ys in bat.values():
        for y, (_, g) in ys.items():
            top[y] = max(top[y], g)
    if not top:
        return []
    ref = max(top.values())
    return sorted(y for y, g in top.items() if y <= last and g >= 0.9 * ref)[-USAGE_YEARS:]


def measure(conn: sqlite3.Connection, game_year: int) -> dict[str, dict[str, float]]:
    """Per role (``H`` / ``SP`` / ``RP``): ``{"raw": u before shrinkage, "n": regular seasons counted, "basis": priced usage,
    "mean": expected usage with zeros}``; a role without ``USAGE_MIN_N`` regular seasons is absent."""
    bat, pit = _lines(conn)
    years = _complete_years(bat, game_year - 1)
    if not years:
        return {}
    out: dict[str, dict[str, float]] = {}

    def pitching_ip(pid: int, y: int) -> float:
        return pit.get(pid, {}).get(y, (0.0, 0.0, 0.0))[0]

    # hitters
    anchor = [pa for pid, ys in bat.items() for y, (pa, _) in ys.items()
              if y == years[-1] and pa >= _ANCHOR_PA and pitching_ip(pid, y) < _PITCHER_YEAR_IP]
    vals: list[float] = []
    for pid, ys in bat.items():
        for y in years:
            prev = ys.get(y - 1)
            if prev is None or prev[0] < USAGE_REGULAR_PA or pitching_ip(pid, y - 1) >= _PITCHER_YEAR_IP:
                continue
            cur = ys.get(y)
            if cur is not None:
                vals.append(cur[0])
            elif any(yy > y for yy in ys):
                vals.append(0.0)
    if anchor and len(vals) >= USAGE_MIN_N:
        out["H"] = {"raw": min(1.0, st.mean(vals) / st.mean(anchor)), "n": float(len(vals)),
                    "basis": st.mean(anchor), "mean": st.mean(vals)}

    # pitchers: the basis is the role's innings among the starters with 10+ GS / relievers with 20+ IP of the same seasons
    def is_sp(line: tuple[float, float, float]) -> bool:
        return line[2] >= PITCHER_USAGE_SP_SHARE * line[1] and line[0] >= 20.0

    basis_sp = [pl[0] for pys in pit.values() for y, pl in pys.items() if y in years and is_sp(pl) and pl[2] >= PITCHER_SP_MIN_GS]
    basis_rp = [pl[0] for pys in pit.values() for y, pl in pys.items()
                if y in years and not is_sp(pl) and pl[0] >= PITCHER_RP_MIN_IP]
    cohort: dict[str, list[float]] = {"SP": [], "RP": []}
    for pys in pit.values():
        for y in years:
            prev_p = pys.get(y - 1)
            if prev_p is None or prev_p[0] < 5.0:
                continue
            role = "SP" if is_sp(prev_p) else "RP"
            cur_p = pys.get(y)
            if cur_p is not None:
                cohort[role].append(cur_p[0])
            elif any(yy > y for yy in pys):
                cohort[role].append(0.0)
    for role, basis in (("SP", basis_sp), ("RP", basis_rp)):
        if basis and len(cohort[role]) >= USAGE_MIN_N:
            out[role] = {"raw": min(1.0, st.mean(cohort[role]) / st.mean(basis)), "n": float(len(cohort[role])),
                         "basis": st.mean(basis), "mean": st.mean(cohort[role])}
    return out


def usage_factor(conn: sqlite3.Connection, game_year: int) -> dict[str, Any]:
    """The league's ``USAGE_FACTOR``: per role the shrunk ``u`` and its evidence, plus the shrinkage constant."""
    meas = measure(conn, game_year)
    out: dict[str, Any] = {"k": USAGE_SHRINK_K, "years": USAGE_YEARS}
    for role in ROLES:
        m = meas.get(role)
        prior = USAGE_PRIOR[role]
        n = int(m["n"]) if m else 0
        w = n / (n + USAGE_SHRINK_K)
        raw = m["raw"] if m else None
        u = prior if raw is None else min(1.0, w * raw + (1.0 - w) * prior)
        out[role] = {"u": round(u if role in USAGE_APPLIED else 1.0, 4), "shrunk": round(u, 4), "raw": None if raw is None else round(raw, 4), "n": n, "w": round(w, 3),
                     "basis": None if m is None else round(m["basis"], 1), "mean": None if m is None else round(m["mean"], 1)}
    return out
