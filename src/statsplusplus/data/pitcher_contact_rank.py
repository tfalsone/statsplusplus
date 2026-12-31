"""Batted-ball percentile rows for the pitcher percentile panel (#145). Display only: nothing here feeds FV, composite or surplus.

``rank_rows(conn, pid, season)`` returns the rows to append to the panel, each ranked against the league's pitchers of the same
role for that season. The panel keeps its own rows and order; these come after them under one heading that names the cohort
("Contact allowed, vs starters" / "Contact allowed, vs relievers").

* Source: ``batted_ball_season`` side 'pitcher' (one grouped read through ``batted_ball_aggregate.season_totals_by_player``), the
  season's pitching totals (one grouped read) and one pass over the season's batted balls for the Barrel class
  (``plate_appearance_reader.pitcher_barrel_counts``). Never one query per pitcher.
* Cohort: pitchers with at least ``MIN_BIP`` batted balls allowed that season, split by listed role (11 starter, 12 and 13
  reliever), so workload-sensitive rates are not mixed. The player is held to the same floor. The panel's own rows are not split
  by role; only these rows are. The role is the player's CURRENT listed role (``players.role``), used for every season: a past-season
  view of a pitcher who changed role is ranked against the cohort of his current role.
* Direction: a high percentile always means better. A lower-is-better value is negated before ranking, so tied values get the
  bottom of their tie in the better-is-higher order, the same rank for both directions. This is deliberate and differs from the
  panel's existing lower-is-better rows, which rank high-is-worse and then flip (``100 - pctile``), giving a tie the better rank:
  here a tied pitcher is never shown as better than a peer with the same value just because lower is better.
* Barrel is the Barrel class of the Statcast tab (``ball_classes``: 98 mph and up in a window of angles that widens with speed), not
  the Advanced tab's model-based top 7%. Barrels and xwOBA on contact need the league's contact model: both are left out of a
  season whose gate failed.
* Left out silently (an empty list, nothing logged): no aggregate table or season, no row for the player, under ``MIN_BIP``
  batted balls, a player without a pitcher role, and a cohort smaller than ``MIN_COHORT``.
"""

from __future__ import annotations

import sqlite3
import threading
from typing import Any, Optional

from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data import plate_appearance_reader as reader

MIN_BIP = 50                      # batted balls allowed a pitcher needs, to be ranked and to be in the cohort
MIN_COHORT = 5                    # fewer pitchers than this in a cohort and a percentile means nothing: the rows are left out
STARTER_ROLE = 11
RELIEVER_ROLES = (12, 13)
COHORT_NOTE = {"sp": "Contact allowed, vs starters", "rp": "Contact allowed, vs relievers"}

# (key, label, one-line tooltip with the standard name, lower is better, display format, unit shown after the value)
ROWS = (
    ("exit_velo", "Exit velo", "Exit velocity allowed: the average (mph) of the batted balls he allowed. Lower is better.", True, ".1f", ""),
    ("hard", "Hard-hit %", "Hard-hit % allowed: the share of the batted balls he allowed that were in the league's hardest-hit quarter. Lower is better.", True, ".1f", "%"),
    ("barrel", "Barrels", "Barrels allowed: the share of the batted balls he allowed that were barrels, the Statcast tab's best class (barrel %). Lower is better.", True, ".1f", "%"),
    ("xwoba", "xwOBA", "xwOBA on contact allowed: what the contact he allowed should have produced (expected wOBA, xwOBA). Lower is better.", True, ".3f", ""),
    ("k_bb", "K-BB%", "K-BB%: strikeouts minus walks per batter faced. Higher is better.", False, ".1f", "%"),
)

_CACHE: dict[tuple[str, int, str], tuple[float, "_Pool"]] = {}
_LOCK = threading.Lock()
_CACHE_SIZE = 8


class _Pool:
    """One season's cohort members and their values: ``values[key][pid]``, ``group[pid]`` ('sp' or 'rp')."""

    def __init__(self, values: dict[str, dict[int, float]], group: dict[int, str]) -> None:
        self.values, self.group = values, group


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()
    reader.clear_contact_cache()


def percentile(value: float, peers: list[float]) -> int:
    """The share of peers strictly below ``value``, 0 to 100 (the panel's own rule: ties rank at the bottom of their tie)."""
    n = len(peers)
    return round(sum(1 for v in peers if v < value) / (n - 1) * 100) if n > 1 else 50


def _gate_passed(conn: sqlite3.Connection, season: int) -> Optional[bool]:
    """None when the aggregate has no row for the season (or no table), else whether the contact model passed its gate."""
    try:
        row = conn.execute("SELECT gate_passed, source_sig FROM batted_ball_league_season WHERE year = ?", (season,)).fetchone()
        unit = reader.league_ev_unit(conn)
    except sqlite3.OperationalError:
        return None
    if row is None or bba.built_unit(row[1]) != unit:            # an aggregate built in another unit is not read (see usable_seasons)
        return None
    return bool(row[0])


def _build(conn: sqlite3.Connection, season: int) -> Optional[_Pool]:
    gate = _gate_passed(conn, season)
    if gate is None:
        return None
    totals = bba.season_totals_by_player(conn, "pitcher", [season], min_bip=MIN_BIP)
    if not totals:
        return None
    roles = {r[0]: r[1] for r in conn.execute("SELECT player_id, role FROM players WHERE role IN (11, 12, 13)")}
    group = {p: ("sp" if roles[p] == STARTER_ROLE else "rp") for p in totals if p in roles}
    barrels = reader.pitcher_barrel_counts(conn, season) if gate else {}
    stats = {r[0]: (r[1] or 0, r[2] or 0, r[3] or 0) for r in conn.execute(
        "SELECT player_id, SUM(k), SUM(bb), SUM(bf) FROM mlb_pitching_stats WHERE year = ? AND split_id = 1 GROUP BY player_id", (season,))}
    values: dict[str, dict[int, float]] = {k[0]: {} for k in ROWS}
    for p in group:
        t = totals[p]
        values["exit_velo"][p] = t["sum_ev"] / t["bip"]
        values["hard"][p] = 100 * t["hard_n"] / t["bip"]
        if gate and t["sum_xwoba"] is not None and t["xwoba_bip"]:
            values["xwoba"][p] = t["sum_xwoba"] / t["xwoba_bip"]
        if gate and barrels.get(p, (0, 0))[1]:
            values["barrel"][p] = 100 * barrels[p][0] / barrels[p][1]
        k, bb, bf = stats.get(p, (0, 0, 0))
        if bf > 0:
            values["k_bb"][p] = 100 * (k - bb) / bf
    return _Pool(values, group)


def _pool(conn: sqlite3.Connection, season: int, ttl: float = reader.CONTACT_TTL) -> Optional[_Pool]:
    path = reader._db_file(conn)
    if path is None:
        return _build(conn, season)
    key = (path, season, reader.league_ev_unit(conn))
    hit = _CACHE.get(key)
    if hit is not None and reader._now() - hit[0] < ttl:
        return hit[1]
    with _LOCK:
        hit = _CACHE.get(key)
        if hit is not None and reader._now() - hit[0] < ttl:
            return hit[1]
        pool = _build(conn, season)
        while len(_CACHE) >= _CACHE_SIZE and key not in _CACHE:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = (reader._now(), pool)  # type: ignore[assignment]
        return pool


def rank_rows(conn: sqlite3.Connection, pid: int, season: int) -> list[dict[str, Any]]:
    """The panel rows for one pitcher and season (an empty list when there is nothing to show; see the module docstring)."""
    pool = _pool(conn, season)
    if pool is None or pid not in pool.group:
        return []
    mine = pool.group[pid]
    out = []
    for key, label, tip, lower, fmt, unit in ROWS:
        vals = pool.values[key]
        if pid not in vals:
            continue
        peers = [v for p, v in vals.items() if pool.group[p] == mine]
        if len(peers) < MIN_COHORT:
            continue
        sign = -1.0 if lower else 1.0
        out.append({"label": label, "value": vals[pid], "pctile": percentile(sign * vals[pid], [sign * v for v in peers]),
                    "tag": None, "expected": None, "expected_range": None, "fmt": fmt, "unit": unit, "title": tip,
                    "group": COHORT_NOTE[mine], "cohort_size": len(peers)})
    return out
