"""Load MLB pitcher-seasons for the pitcher run spine (read-only).

A pitcher-season joins the MLB stats of a complete season (``mlb_pitching_stats``, primary-league scoped) with the
ratings of the end-of-season snapshot of ``ratings_history`` that belongs to those stats (see
``evaluation.pitcher_runs.season_snapshots``: nearest to the last game, before any engine switch that follows the
stats). The fit itself is pure (``evaluation.pitcher_runs``); ``data.calibrate`` calls this loader and writes the result
to ``tool_weights.json`` under ``pitcher_run_space``.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Optional

from statsplusplus.config.ratings import norm_continuous
from statsplusplus.data import development_rates as dr
from statsplusplus.evaluation.constants import PITCHER_SAT_RP_MIN_IP, PITCHER_SAT_SP_MIN_IP, PITCHER_MIN_BF, PITCHER_MIN_SEASON_PITCHERS, PITCHER_SEASON_MIN_SHARE
from statsplusplus.evaluation.pitcher_runs import season_snapshots
from statsplusplus.models.pitcher_runs import PitcherSeason

HRA_SHARE_MIN = 0.9          # the league has the HRA / PBABIP rating when this share of its MLB pitchers carries it


@dataclass(frozen=True)
class SpineData:
    """Pitcher-seasons of one league plus what the loader learned about its ratings."""

    seasons: list[PitcherSeason]
    movement_tool: str                 # "hra" | "movement"
    has_pbabip: bool
    snapshots: dict[int, str]          # season -> ratings snapshot date


def _games_by_season(conn: sqlite3.Connection) -> dict[int, tuple[str, str, int]]:
    try:
        rows = conn.execute("""SELECT CAST(substr(date, 1, 4) AS INTEGER), MIN(date), MAX(date), COUNT(*)
                               FROM games WHERE game_type = 0 AND played = 1 GROUP BY 1""").fetchall()
    except sqlite3.Error:
        return {}
    return {int(y): (str(a), str(b), int(n)) for y, a, b, n in rows if y}


def snapshots_by_season(conn: sqlite3.Connection, scale: str) -> dict[int, str]:
    """Season -> matching ratings snapshot (empty when the league has no usable pair)."""
    dates = [str(r[0]) for r in conn.execute("SELECT DISTINCT snapshot_date FROM ratings_history ORDER BY 1")]
    seasons = _games_by_season(conn)
    if not dates or not seasons:
        return {}
    switches = sorted(dr.league_switch_pairs(conn, scale=scale, woba_fit=None))
    return season_snapshots(seasons, dates, switches, PITCHER_SEASON_MIN_SHARE)


_SELECT = """SELECT s.player_id, s.ip, s.bf, s.k, s.bb, s.hp, s.hra, s.ha, s.ab, s.sf, s.r, s.g, s.gs, s.war, s.ra9war,
                  h.stf, h.mov, h.ctrl, h.hra AS hra_rating, h.pbabip, h.stm
           FROM (SELECT player_id, SUM(ip) ip, SUM(bf) bf, SUM(k) k, SUM(bb) bb, SUM(COALESCE(hp, 0)) hp, SUM(hra) hra,
                        SUM(ha) ha, SUM(ab) ab, SUM(COALESCE(sf, 0)) sf, SUM(r) r, SUM(g) g, SUM(gs) gs, SUM(war) war,
                        SUM(COALESCE(ra9war, war)) ra9war
                 FROM mlb_pitching_stats WHERE split_id = 1 AND year = ? GROUP BY player_id HAVING SUM(bf) >= ?) s
           """


def _season_rows(conn: sqlite3.Connection, year: int, snap: str) -> list[sqlite3.Row]:
    cur = conn.cursor()
    cur.row_factory = sqlite3.Row  # type: ignore[assignment]
    try:
        return cur.execute(
            _SELECT + "JOIN ratings_history h ON h.player_id = s.player_id AND h.snapshot_date = ?",
            (year, PITCHER_MIN_BF, snap)).fetchall()
    finally:
        cur.close()


def _current_rows(conn: sqlite3.Connection, year: int) -> list[sqlite3.Row]:
    cur = conn.cursor()
    cur.row_factory = sqlite3.Row  # type: ignore[assignment]
    try:
        return cur.execute(_SELECT + "JOIN latest_ratings h ON h.player_id = s.player_id", (year, PITCHER_MIN_BF)).fetchall()
    finally:
        cur.close()


def load_current_pitcher_seasons(conn: sqlite3.Connection, scale: str) -> Optional[SpineData]:
    """Fallback input for a league with no season matched to a ratings snapshot: the latest season with enough pitchers,
    joined to the CURRENT ratings (the stats are at most one rating update older). None without such a season."""
    try:
        years = [int(r[0]) for r in conn.execute("SELECT DISTINCT year FROM mlb_pitching_stats WHERE split_id = 1 ORDER BY 1 DESC")]
        for y in years:
            rows = _current_rows(conn, y)
            if len(rows) >= PITCHER_MIN_SEASON_PITCHERS:
                return _build({y: rows}, scale, {})
    except sqlite3.Error:
        return None
    return None


def load_pitcher_seasons(conn: sqlite3.Connection, scale: str,
                         snapshots: Optional[dict[int, str]] = None) -> Optional[SpineData]:
    """Pitcher-seasons of every complete season with a matching snapshot, or None when there are none."""
    snaps = snapshots if snapshots is not None else snapshots_by_season(conn, scale)
    if not snaps:
        return None
    raw = {y: _season_rows(conn, y, d) for y, d in snaps.items()}
    return _build(raw, scale, snaps)


def _build(raw: dict[int, list[sqlite3.Row]], scale: str, snaps: dict[int, str]) -> Optional[SpineData]:
    total = sum(len(v) for v in raw.values())
    if total == 0:
        return None
    has_hra = sum(1 for v in raw.values() for r in v if norm_continuous(r["hra_rating"], scale) is not None) / total >= HRA_SHARE_MIN
    has_pb = sum(1 for v in raw.values() for r in v if norm_continuous(r["pbabip"], scale) is not None) / total >= HRA_SHARE_MIN
    out: list[PitcherSeason] = []
    for y, rows in raw.items():
        for r in rows:
            stuff, ctrl = norm_continuous(r["stf"], scale), norm_continuous(r["ctrl"], scale)
            mov = norm_continuous(r["hra_rating"] if has_hra else r["mov"], scale)
            pb = norm_continuous(r["pbabip"], scale) if has_pb else None
            if stuff is None or ctrl is None or mov is None or (has_pb and pb is None):
                continue
            g, gs = float(r["g"] or 0), float(r["gs"] or 0)
            out.append(PitcherSeason(
                pid=int(r["player_id"]), season=y, sp=g > 0 and gs >= 0.5 * g, stuff=stuff, movement=mov, control=ctrl,
                pbabip=pb, stamina=norm_continuous(r["stm"], scale), bf=float(r["bf"]), ip=float(r["ip"]),
                k=float(r["k"] or 0), bb=float(r["bb"] or 0), hbp=float(r["hp"] or 0), hr=float(r["hra"] or 0),
                hits=float(r["ha"] or 0), ab=float(r["ab"] or 0), sf=float(r["sf"] or 0), runs=float(r["r"] or 0),
                gs=gs, g=g, war=(float(r["war"] or 0) + float(r["ra9war"] or 0)) / 2))
    return SpineData(out, "hra" if has_hra else "movement", has_pb, dict(snaps))


def full_time_pitcher_wars(conn: sqlite3.Connection, first_year: int, last_year: int) -> dict[str, list[float]]:
    """Blended WAR (mean of war and ra9war) of every full-time pitcher season in ``first_year``..``last_year``, by usage role:
    SP = GS >= 50 % of G and IP >= ``PITCHER_SAT_SP_MIN_IP``, RP = the rest with IP >= ``PITCHER_SAT_RP_MIN_IP`` (stints
    summed). Stats only: no ratings snapshot is needed. The population of the saturation anchors."""
    out: dict[str, list[float]] = {"SP": [], "RP": []}
    try:
        rows = conn.execute(
            """SELECT SUM(outs) / 3.0, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(g), SUM(gs) FROM mlb_pitching_stats
               WHERE split_id = 1 AND year >= ? AND year <= ? GROUP BY player_id, year""", (first_year, last_year)).fetchall()
    except sqlite3.Error:
        return out
    for ip, war, g, gs in rows:
        if war is None or not g:
            continue
        if gs >= 0.5 * g:
            if ip >= PITCHER_SAT_SP_MIN_IP:
                out["SP"].append(float(war))
        elif ip >= PITCHER_SAT_RP_MIN_IP:
            out["RP"].append(float(war))
    return out
