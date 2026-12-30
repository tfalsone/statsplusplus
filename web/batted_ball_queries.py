"""Batted-ball metrics and the season choice for the league Advanced tab (#145, slice 7 part B).

Reads ``batted_ball_season`` and ``batted_ball_league_season`` (built by ``data/batted_ball_aggregate.py``) and adds their
metrics to the Advanced tab's player points. Display only: nothing here feeds FV, composite or surplus.

* The metrics exist only for a league that has aggregates; without them the payload carries no ``bb`` block and the page
  looks as it did.
* The stepper lists the seasons in the aggregate plus the newest season in the stat tables when that is newer (the aggregate is
  built by a background ingest and can lag a refresh). The default season is the newest STAT season, so the existing metrics
  never move back to an older year; a season without aggregate rows offers no batted-ball metrics and says so.
* The existing stats follow the chosen season where ``mlb_batting_stats`` and ``mlb_pitching_stats`` have that year; where they
  do not, the season shows its batted-ball metrics only. Ratings, Comp and Surplus are always as of now.
* Sums come from ``season_totals_by_player``, so a season whose contact model failed its gate (NULL expected-wOBA and barrel
  columns) gives no xwOBA, barrel or gap instead of a value divided by the wrong number of balls.
* "Hard-hit" is the league's top quarter of exit velocities for that season, so its league rate is 25% by construction and
  no league line is offered for it.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Optional

from statsplusplus.data import batted_ball_aggregate as bba

HARD = "Hard-hit % (league's top quarter)"
HARD_ALLOWED = "Hard-hit % allowed (league's top quarter)"
GAP = "Results gap (wOBA \u2212 xwOBA)"

# (key shown in the dropdown, internal column, decimals, direction, plain description)
HITTER_BB = [
    ("Avg exit velo", "ev", 1, "high", "Average exit velocity (mph) of his batted balls."),
    (HARD, "hard", 1, "high", "Share of his batted balls in the league's hardest-hit quarter that season. The league's own rate is 25% by "
                              "construction, so there is no league line."),
    ("Sweet-spot %", "sweet", 1, "high", "Share of his batted balls hit at a launch angle of 8 to 32 degrees."),
    ("Barrel %", "barrel", 1, "high", "Share of his batted balls that are barrels: the best 7% of the league's batted balls by expected wOBA."),
    ("xwOBA on contact", "xw", 3, "high", "What his contact should have produced (expected wOBA, xwOBA), from exit velocity and launch angle."),
    (GAP, "gap", 3, "neutral", "What he produced on contact minus what his contact should have produced. Above 0 = results ahead of his "
                               "contact; below 0 = results behind it."),
    ("Ground-ball %", "gb", 1, "neutral", "Share of his batted balls hit at a launch angle under 10 degrees."),
    ("Fly-ball %", "fb", 1, "neutral", "Share of his batted balls hit at a launch angle of 25 to under 50 degrees."),
    ("Sprint speed", "sprint", 1, "high", "Average sprint speed on his batted balls."),
]
PITCHER_BB = [
    ("Avg exit velo allowed", "ev", 1, "low", "Average exit velocity (mph) of the batted balls he allowed."),
    (HARD_ALLOWED, "hard", 1, "low", "Share of the batted balls he allowed that were in the league's hardest-hit quarter that season. "
                                     "The league's own rate is 25% by construction, so there is no league line."),
    ("Ground-ball % allowed", "gb", 1, "high", "Share of the batted balls he allowed hit at a launch angle under 10 degrees."),
    ("xwOBA on contact allowed", "xw", 3, "low", "What the contact he allowed should have produced (expected wOBA, xwOBA)."),
]
# Columns that need the contact model (NULL for a season whose gate failed).
_MODEL = {"barrel", "xw", "gap"}
# Existing percentage stats get one-decimal ticks as well.
EXISTING_ONE_DECIMAL = ("BB%", "K%", "HR/FB%")
MIN_BIP_FLOOR = 10                # a dot needs this many batted balls to be sent at all
MIN_BIP_DEFAULT = 50              # the slider's start
MIN_BIP_MAX, MIN_BIP_STEP = 200, 5
_NO_LEAGUE_LINE = {HARD, HARD_ALLOWED}


def seasons(conn: sqlite3.Connection) -> list[int]:
    """Seasons in the aggregate, newest first. Empty when the league has none (or the table does not exist yet)."""
    try:
        return [r[0] for r in conn.execute("SELECT year FROM batted_ball_league_season ORDER BY year DESC")]
    except sqlite3.OperationalError:
        return []


def stepper_seasons(agg_years: list[int], newest_stat_year: Optional[int]) -> list[int]:
    """The seasons the stepper offers, newest first: the aggregate's, plus the newest stat season when the aggregate lags it."""
    if not agg_years:
        return []
    return sorted(set(agg_years) | ({newest_stat_year} if newest_stat_year else set()), reverse=True)


def valid_seasons(conn: sqlite3.Connection) -> list[int]:
    """The seasons ``/api/league/advanced`` accepts (empty for a league without aggregates)."""
    row = conn.execute("SELECT MAX(year) FROM mlb_batting_stats").fetchone()
    return stepper_seasons(seasons(conn), row[0] if row else None)


def _values(t: dict[str, Any]) -> dict[str, Optional[float]]:
    """The metrics of one player's totals (``season_totals``), None where the denominator is missing."""
    bip = t["bip"] or 0
    if not bip:
        return {}
    xw = t["sum_xwoba"] / t["xwoba_bip"] if t["sum_xwoba"] is not None and t["xwoba_bip"] else None
    woba = t["sum_woba"] / t["woba_bip"] if t["sum_woba"] is not None and t["woba_bip"] else None
    return {
        "ev": t["sum_ev"] / bip, "hard": 100 * t["hard_n"] / bip, "sweet": 100 * t["sweet_n"] / bip,
        "barrel": 100 * t["barrel_n"] / t["barrel_bip"] if t["barrel_n"] is not None and t["barrel_bip"] else None,
        "xw": xw, "gap": woba - xw if woba is not None and xw is not None and t["woba_bip"] == t["xwoba_bip"] else None,
        "gb": 100 * t["gb_n"] / bip, "fb": 100 * t["fb_n"] / bip,
        "sprint": t["sprint_sum"] / t["sprint_n"] if t["sprint_n"] else None,
    }


def _league(conn: sqlite3.Connection, year: int) -> Optional[dict[str, Any]]:
    cur = conn.execute("SELECT * FROM batted_ball_league_season WHERE year = ?", (year,))
    row = cur.fetchone()
    return dict(zip([d[0] for d in cur.description], row)) if row else None


def _league_averages(lg: dict[str, Any]) -> dict[str, float]:
    """League line per axis key for the season. None entries (a failed gate) are left out; hard-hit has none."""
    pct = lambda v: None if v is None else 100 * v                      # noqa: E731
    xw, woba = lg["lg_xwoba_con"], lg["lg_woba_con"]
    hitters = {"Avg exit velo": lg["lg_ev"], "Sweet-spot %": pct(lg["lg_sweet"]), "Barrel %": pct(lg["lg_barrel"]), "xwOBA on contact": xw,
               GAP: woba - xw if woba is not None and xw is not None else None,
               "Ground-ball %": pct(lg["lg_gb"]), "Fly-ball %": pct(lg["lg_fb"]), "Sprint speed": lg["lg_sprint"]}
    pitchers = {"Avg exit velo allowed": lg["lg_ev"], "Ground-ball % allowed": pct(lg["lg_gb"]), "xwOBA on contact allowed": xw}
    return {k: round(v, 3) for k, v in {**hitters, **pitchers}.items() if v is not None}


def _available(spec: list, gate_passed: bool) -> list:
    return [s for s in spec if gate_passed or s[1] not in _MODEL]


def _who(conn: sqlite3.Connection, pids: list[int]) -> dict[int, sqlite3.Row]:
    if not pids:
        return {}
    marks = ",".join("?" * len(pids))
    return {r["player_id"]: r for r in conn.execute(
        f"SELECT player_id, name, team_id, pos, role, COALESCE(NULLIF(organization_id,0), NULLIF(parent_team_id,0), team_id) AS org "
        f"FROM players WHERE player_id IN ({marks})", pids)}


def _position(row: sqlite3.Row, is_pitcher: bool, pos_names: dict[int, str]) -> Optional[str]:
    """The position name a point is filtered by, or None when the player has no usable one."""
    if is_pitcher:
        return "SP" if str(row["role"]) == "11" else "RP"
    try:
        return pos_names.get(int(row["pos"]))
    except (TypeError, ValueError):
        return None


def add_batted_ball(conn: sqlite3.Connection, data: dict[str, Any], season: int, abbr: dict, my_tid: Any, pos_names: dict,
                    agg_years: list[int], stepper: list[int]) -> dict[str, Any]:
    """Merge one season's batted-ball metrics into the Advanced payload (``queries.get_scatter_data``) and return it.

    Always adds the ``bb`` block (the stepper's seasons and the slider's limits) for a league with aggregates. When the season
    has aggregate rows, existing points gain the metrics and ``bip``, and a player with batted balls but no stat line for the
    season becomes a point with only the batted-ball fields (players without a usable position are left out: the position
    filter would hide them). A season without aggregate rows gets no batted-ball metrics (``bb.has_data`` is false).
    """
    lg = _league(conn, season) if season in agg_years else None
    gate = bool(lg and lg["gate_passed"])
    data["hitter_bb"], data["pitcher_bb"] = [], []
    data["decimals"] = {k: 1 for k in EXISTING_ONE_DECIMAL}
    data["descriptions"] = {}
    data["bb"] = {"seasons": stepper, "season": season, "has_data": lg is not None, "gate_passed": gate, "keys": [],
                  "bip_floor": MIN_BIP_FLOOR, "bip_default": MIN_BIP_DEFAULT, "bip_max": MIN_BIP_MAX, "bip_step": MIN_BIP_STEP}
    if lg is None:
        return data
    spec = {"hitters": ("batter", _available(HITTER_BB, gate)), "pitchers": ("pitcher", _available(PITCHER_BB, gate))}
    dirs, dec, desc = {}, {}, {}
    for key, (side, cols) in spec.items():
        totals = bba.season_totals_by_player(conn, side, [season], MIN_BIP_FLOOR)
        have = {d["pid"]: d for d in data[key]}
        who = _who(conn, [i for i in totals if i not in have])
        for pid, t in totals.items():
            vals = _values(t)
            d = have.get(pid)
            if d is None:
                w = who.get(pid)
                pos = _position(w, key == "pitchers", pos_names) if w is not None else None
                if pos not in data["hitter_pos" if key == "hitters" else "pitcher_pos"]:
                    continue
                d = {"pid": pid, "name": w["name"], "team": abbr.get(w["team_id"], "?"), "pos": pos,
                     "mine": 1 if w["org"] == my_tid else 0, "pt": None}
                data[key].append(d)
            d["bip"] = t["bip"]
            for label, col, nd, _direction, _text in cols:
                v = vals.get(col)
                d[label] = round(v, nd) if v is not None else None
        data["hitter_bb" if key == "hitters" else "pitcher_bb"] = [c[0] for c in cols]
        for label, _col, nd, direction, text in cols:
            dirs[label], dec[label], desc[label] = direction, nd, text
    data["direction"] = {**data["direction"], **dirs}
    data["decimals"].update(dec)
    data["descriptions"] = desc
    data["lgavg"] = {k: v for k, v in {**data.get("lgavg", {}), **_league_averages(lg)}.items() if k not in _NO_LEAGUE_LINE}
    data["bb"]["keys"] = [c[0] for _s, cols in spec.values() for c in cols]
    data["zero_axes"] = [GAP] if gate else []              # a gap reads from 0, so its axis always includes 0
    return data
