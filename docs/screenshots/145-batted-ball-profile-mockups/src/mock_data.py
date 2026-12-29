"""Real numbers for the batted-ball profile mockups, read from a SNAPSHOT copy of a league database (never live data).

``profile(conn, pid, side, year)`` returns what a player-page block would show for one player and season: his batted-ball
figures, the league's for the same season, each figure's rank among the league's players with enough batted balls, the mix of
ground balls, line drives, fly balls and popups, and the "luck gap" (what his batted balls produced against what their quality
should have produced). It uses the aggregate's own helper (``season_totals_by_player``), so a season whose contact model failed
its gate has no barrel, xwOBA or luck gap (those come back as None).
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from typing import Any, Optional

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))

from statsplusplus.data import batted_ball_aggregate as bba  # noqa: E402

MIN_BATTED_BALLS = 50          # below this a rate is not shown (a fixed constant, as in the Advanced tab's slider default)
LUCK_SHOWN_AT = 0.015          # a luck gap smaller than this reads as "about what his contact earned"

# key, label, decimals, suffix, direction for hitters, direction for pitchers (None: not offered)
HITTER = [("ev", "Exit velo", 1, " mph", "high"), ("hard", "Hard-hit", 0, "%", "high"), ("sweet", "Sweet-spot", 0, "%", "high"),
          ("barrel", "Barrel", 1, "%", "high"), ("xw", "xwOBA", 3, "", "high"), ("sprint", "Sprint", 1, "", "high")]
PITCHER = [("ev", "Exit velo", 1, " mph", "low"), ("hard", "Hard-hit", 0, "%", "low"), ("gb", "Ground-ball", 0, "%", "high"),
           ("xw", "xwOBA", 3, "", "low")]


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def values(t: dict[str, Any]) -> dict[str, Optional[float]]:
    """Every figure of one player's totals; None where the denominator is missing (a failed gate has no model figures)."""
    bip = t["bip"] or 0
    if not bip:
        return {}
    xw = t["sum_xwoba"] / t["xwoba_bip"] if t["sum_xwoba"] is not None and t["xwoba_bip"] else None
    woba = t["sum_woba"] / t["woba_bip"] if t["sum_woba"] is not None and t["woba_bip"] else None
    return {"ev": t["sum_ev"] / bip, "hard": 100 * t["hard_n"] / bip, "sweet": 100 * t["sweet_n"] / bip,
            "barrel": 100 * t["barrel_n"] / t["barrel_bip"] if t["barrel_n"] is not None and t["barrel_bip"] else None,
            "xw": xw, "woba": woba if xw is not None else None,
            "gb": 100 * t["gb_n"] / bip, "ld": 100 * t["ld_n"] / bip, "fb": 100 * t["fb_n"] / bip, "pu": 100 * t["pu_n"] / bip,
            "sprint": t["sprint_sum"] / t["sprint_n"] if t["sprint_n"] else None}


def rank(value: float, cohort: list[float], high_is_better: bool) -> int:
    """Where a value sits among the league's players, 0 to 100, the best at 100 (the page's own rank rule)."""
    below = sum(1 for v in cohort if v < value)
    n = len(cohort)
    r = round(below / (n - 1) * 100) if n > 1 else 50
    return r if high_is_better else 100 - r


def seasons_with_rows(conn: sqlite3.Connection, pid: int, side: str) -> list[int]:
    return [r[0] for r in conn.execute("SELECT year FROM batted_ball_season WHERE player_id = ? AND side = ? ORDER BY year DESC", (pid, side))]


def profile(conn: sqlite3.Connection, pid: int, side: str, year: int) -> Optional[dict[str, Any]]:
    lg = conn.execute("SELECT * FROM batted_ball_league_season WHERE year = ?", (year,)).fetchone()
    mine = bba.season_totals_by_player(conn, side, [year], 1).get(pid)
    if lg is None or mine is None:
        return None
    lg = dict(lg)
    v = values(mine)
    out: dict[str, Any] = {"year": year, "side": side, "bip": mine["bip"], "enough": mine["bip"] >= MIN_BATTED_BALLS,
                           "gate": bool(lg["gate_passed"]), "cut": lg["hard_ev_cut"], "barrel_cut": lg["barrel_value_cut"], "seasons": seasons_with_rows(conn, pid, side)}
    pit = side == "pitcher"
    cohort_t = bba.season_totals_by_player(conn, side, [year], MIN_BATTED_BALLS)
    cohort = [values(t) for t in cohort_t.values()]
    league = {"ev": lg["lg_ev"], "sweet": 100 * lg["lg_sweet"], "barrel": None if lg["lg_barrel"] is None else 100 * lg["lg_barrel"],
              "xw": lg["lg_xwoba_con"], "gb": 100 * lg["lg_gb"], "ld": 100 * lg["lg_ld"], "fb": 100 * lg["lg_fb"], "pu": 100 * lg["lg_pu"],
              "sprint": lg["lg_sprint"], "woba": lg["lg_woba_con"], "hard": None}
    metrics = []
    for key, label, dec, suffix, direction in (PITCHER if pit else HITTER):
        val = v.get(key)
        if val is None:
            continue
        pool = sorted(c[key] for c in cohort if c.get(key) is not None)
        high = direction == "high"
        n = len(pool)
        metrics.append({"key": key, "label": label, "value": val, "dec": dec, "suffix": suffix, "league": league.get(key), "dir": direction,
                        "rank": rank(val, pool, high) if n > 1 else None, "lo": pool[int(0.05 * n)] if n else None,
                        "hi": pool[min(n - 1, int(0.95 * n))] if n else None})
    out["metrics"] = metrics
    out["mix"] = {k: v[k] for k in ("gb", "ld", "fb", "pu")}
    out["league_mix"] = {k: league[k] for k in ("gb", "ld", "fb", "pu")}
    luck = None
    if v.get("xw") is not None and v.get("woba") is not None:
        gap = v["woba"] - v["xw"]
        luck = {"produced": v["woba"], "expected": v["xw"], "gap": gap, "league": league["woba"], "league_expected": league["xw"],
                "lucky": (gap < 0) if pit else (gap > 0), "shown": abs(gap) >= LUCK_SHOWN_AT}
        wob = sorted(c["woba"] for c in cohort if c.get("woba") is not None)
        xws = sorted(c["xw"] for c in cohort if c.get("xw") is not None)
        luck["lo"] = min(wob[int(0.05 * len(wob))], xws[int(0.05 * len(xws))])
        luck["hi"] = max(wob[min(len(wob) - 1, int(0.95 * len(wob)))], xws[min(len(xws) - 1, int(0.95 * len(xws)))])
    out["luck"] = luck
    out["sprint"] = next((m for m in metrics if m["key"] == "sprint"), None)
    out["cohort"] = len(cohort)
    return out


# ---------------------------------------------------------------- the shape of his contact (the fingerprint)
import time  # noqa: E402

from statsplusplus import contact_quality as cq  # noqa: E402
from statsplusplus.data import plate_appearance_reader as reader  # noqa: E402

CLASS_EDGES = (("gb", None, 10), ("ld", 10, 25), ("fb", 25, 50), ("pu", 50, None))


def launch_class(la: float) -> str:
    return "gb" if la < 10 else "ld" if la < 25 else "fb" if la < 50 else "pu"


def player_balls(conn: sqlite3.Connection, pid: int, side: str, year: int) -> list[tuple[float, float]]:
    """One player's regular-season batted balls (exit velocity, launch angle), read on demand: one indexed lookup of his rows."""
    col = "batter_id" if side == "batter" else "pitcher_id"
    rows = conn.execute(f"SELECT exit_velo, launch_angle, result, sac FROM plate_appearances WHERE {col} = ? AND year = ? AND game_type = ?",
                        (pid, year, reader.REGULAR_SEASON)).fetchall()
    return [(r["exit_velo"], r["launch_angle"]) for r in rows if cq.is_batted(dict(r))]


def fingerprint(conn: sqlite3.Connection, league_dir: Path, pid: int, side: str, year: int, raw_year: Optional[int] = None) -> dict[str, Any]:
    """The player's balls plus the league's shape and quality for the same season, from the app's own cached contact model.

    ``raw_year`` lets a stand-in season (an aggregate-only year of the snapshot) borrow another year's raw rows for the picture.
    """
    ry = raw_year or year
    t0 = time.perf_counter()
    balls = player_balls(conn, pid, side, ry)
    t_player = time.perf_counter() - t0
    woba = reader.load_league_woba(league_dir)
    t1 = time.perf_counter()
    lc = reader.league_contact_model(conn, woba, ry) if woba else None
    t_model = time.perf_counter() - t1
    model = lc.model if lc is not None else None
    out: dict[str, Any] = {"balls": balls, "model": model, "ms_player": 1000 * t_player, "ms_model": 1000 * t_model}
    if model is not None:
        out["cells"] = {b: (n, model._value(b)) for b, (n, _t) in model.cells.items()}
        mine: dict[str, list[float]] = {k: [] for k, _lo, _hi in CLASS_EDGES}
        for ev, la in balls:
            mine[launch_class(la)].append(model.predict(ev, la))
        out["class_mine"] = {k: (sum(v) / len(v) if v else None) for k, v in mine.items()}
        theirs: dict[str, list[float]] = {k: [0, 0.0] for k, _lo, _hi in CLASS_EDGES}
        for r in conn.execute("SELECT exit_velo, launch_angle FROM plate_appearances WHERE year = ? AND game_type = ? AND exit_velo > 0 "
                              "AND launch_angle IS NOT NULL AND result IN (%s) AND NOT (COALESCE(sac,0) <> 0 AND result = 4)"
                              % ",".join(str(c) for c in sorted(cq.IN_PLAY)), (ry, reader.REGULAR_SEASON)):
            c = launch_class(r[1])
            theirs[c][0] += 1
            theirs[c][1] += model.predict(r[0], r[1])
        out["class_league"] = {k: (v[1] / v[0] if v[0] else None) for k, v in theirs.items()}
    return out


def luck_scores(conn: sqlite3.Connection, side: str, year: int) -> list[float]:
    """The league's luck scores for the season (his produced minus expected, flipped for pitchers so that high is lucky)."""
    cohort = bba.season_totals_by_player(conn, side, [year], MIN_BATTED_BALLS)
    out = []
    for t in cohort.values():
        v = values(t)
        if v.get("xw") is not None and v.get("woba") is not None:
            g = v["woba"] - v["xw"]
            out.append(-g if side == "pitcher" else g)
    return sorted(out)
