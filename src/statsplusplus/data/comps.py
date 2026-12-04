"""Tool-profile comps: MLB player-seasons whose ratings match a target profile.

Used by the player page (prospect comp stats) and the ``scripts/comp_validate.py`` CLI.
Ratings are normalized to 20-80 with an explicit league ``scale``.
"""
from __future__ import annotations

from math import sqrt
from typing import Any, Optional

from statsplusplus.config.ratings import norm_continuous

_POS_CLAUSE = {
    "C": "p.pos = 2",
    "1B": "p.pos = 3",
    "2B": "p.pos = 4",
    "3B": "p.pos = 5",
    "SS": "p.pos = 6",
    "CF": "p.pos IN (8)",
    "COF": "p.pos IN (3,7,8,9)",
    "LF": "p.pos IN (3,7,9)",
    "RF": "p.pos IN (3,7,9)",
}


def find_comps(conn: Any, target_tools: dict[str, float], bucket: str, scale: str, tolerance: float = 10,
               min_pa: float = 200, min_year: Optional[int] = None,
               max_year: Optional[int] = None) -> list[dict[str, Any]]:
    """Find MLB player-seasons matching a tool profile.

    Args:
        conn: DB connection.
        target_tools: dict with keys from {contact, gap, power, eye} or
            {stuff, movement, control} on 20-80 scale.
        bucket: position bucket.
        scale: the league ratings scale (comps' raw ratings are normalized with it).
        tolerance: max average per-tool distance to qualify as a comp.
        min_pa: minimum PA (hitters) or IP (pitchers) for a season to count.
        min_year: earliest year to include (inclusive).
        max_year: latest year to include (inclusive).

    Returns:
        List of comp dicts sorted by distance.

    Note: Uses current ratings snapshot against historical stats. Most reliable
    for current/recent seasons where ratings haven't shifted significantly.
    """
    is_pitcher = bucket in ("SP", "RP")
    year_clause = ""
    if min_year:
        year_clause += f" AND {{t}}.year >= {int(min_year)}"
    if max_year:
        year_clause += f" AND {{t}}.year <= {int(max_year)}"

    if is_pitcher:
        if bucket == "SP":
            role_clause = "p.role IN (11,12,13) AND ps.ip >= ?"
        else:
            role_clause = "p.role IN (12,13) AND ps.ip >= ?"
        rows = conn.execute(f"""
            SELECT p.name, p.age, r.stf, r.mov, r.ctrl,
                   ps.war, ps.ip, ps.k, ps.bb, ps.year
            FROM latest_ratings r
            JOIN players p ON r.player_id = p.player_id
            JOIN mlb_pitching_stats ps ON ps.player_id = p.player_id
            WHERE p.level = 1 AND {role_clause}
              AND ps.split_id = 1{year_clause.format(t='ps')}
        """, (min_pa,)).fetchall()

        col_map = {"stuff": "stf", "movement": "mov", "control": "ctrl"}
        tool_keys = [k for k in ("stuff", "movement", "control") if k in target_tools]
    else:
        pos_clause = _POS_CLAUSE.get(bucket, "p.pos NOT IN (1,10)")
        rows = conn.execute(f"""
            SELECT p.name, p.age, r.cntct, r.pow, r.eye, r.gap, r.speed,
                   bs.war, bs.pa, bs.hr, bs.sb, bs.year
            FROM latest_ratings r
            JOIN players p ON r.player_id = p.player_id
            JOIN mlb_batting_stats bs ON bs.player_id = p.player_id
            WHERE p.level = 1 AND {pos_clause}
              AND bs.split_id = 1 AND bs.pa >= ?{year_clause.format(t='bs')}
        """, (min_pa,)).fetchall()

        col_map = {"contact": "cntct", "power": "pow", "eye": "eye", "gap": "gap"}
        tool_keys = [k for k in ("contact", "power", "eye", "gap") if k in target_tools]

    n_tools = len(tool_keys)
    if n_tools == 0:
        return []

    matches = []
    for r in rows:
        raw = {k: norm_continuous(r[col_map[k]], scale) for k in tool_keys}
        if any(v is None for v in raw.values()):
            continue
        tools = {k: float(v) for k, v in raw.items() if v is not None}

        dist = sqrt(sum((tools[k] - target_tools[k]) ** 2 for k in tool_keys))
        avg_dist = dist / sqrt(n_tools)

        if avg_dist <= tolerance:
            # Normalize to full-season rate (WAR per 600 PA / 180 IP)
            pa = r["ip"] if is_pitcher else r["pa"]
            raw_war = r["war"]
            if is_pitcher:
                war_rate = raw_war * 180.0 / pa if pa >= 40 else raw_war
            else:
                war_rate = raw_war * 600.0 / pa if pa >= 200 else raw_war
            matches.append({
                "name": r["name"], "age": r["age"], "war": round(war_rate, 2),
                "pa": pa,
                "hr": None if is_pitcher else r["hr"],
                "sb": None if is_pitcher else r["sb"],
                "year": r["year"], "dist": round(avg_dist, 1),
                "tools": tools,
            })

    return sorted(matches, key=lambda x: float(x["dist"]))


def summarize(comps: list[dict[str, Any]]) -> Optional[dict[str, float]]:
    """Return summary statistics for a list of comps."""
    if not comps:
        return None
    wars = sorted(float(c["war"]) for c in comps)
    n = len(wars)
    return {
        "n": n,
        "mean": sum(wars) / n,
        "median": wars[n // 2],
        "p25": wars[n // 4],
        "p75": wars[3 * n // 4],
        "min": wars[0],
        "max": wars[-1],
    }
