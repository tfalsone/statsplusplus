"""Batted-ball metrics and the season choice for the league Advanced tab (#145, slice 7 part B).

Reads ``batted_ball_season`` and ``batted_ball_league_season`` (built by ``data/batted_ball_aggregate.py``) and adds their
metrics to the Advanced tab's player points. Display only: nothing here feeds FV, composite or surplus.

* The metrics exist only for a league that has aggregates; without them the payload carries no ``bb`` block and the page
  looks as it did.
* A season is one of the seasons in the aggregate (newest first, the newest is the default). The existing stats follow the
  season when ``mlb_batting_stats`` and ``mlb_pitching_stats`` have that year; where they do not, the season shows its
  batted-ball metrics only. Ratings, Comp and Surplus are always as of now.
* Sums come from ``season_totals``, so a season whose contact model failed its gate (NULL expected-wOBA and barrel columns)
  gives no xwOBA, barrel or gap value instead of a value divided by the wrong number of balls.
* "Hard-hit" is the league's top quarter of exit velocities for that season, so its league rate is 25% by construction and
  no league line is offered for it.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Optional

from statsplusplus.data import batted_ball_aggregate as bba

# (key shown in the dropdown, internal column, decimals, direction, plain description)
HITTER_BB = [
    ("Avg exit velo", "ev", 1, "high", "Average exit velocity (mph) of his batted balls."),
    ("Hard-hit %", "hard", 1, "high", "Share of his batted balls in the league's hardest-hit quarter that season. The league's own rate is 25% by "
                                      "construction, so there is no league line."),
    ("Sweet-spot %", "sweet", 1, "high", "Share of his batted balls hit at a launch angle of 8 to 32 degrees."),
    ("Barrel %", "barrel", 1, "high", "Share of his batted balls that are barrels: the best 7% of the league's batted balls by expected wOBA."),
    ("xwOBA on contact", "xw", 3, "high", "Expected wOBA on contact (xwOBA), from exit velocity and launch angle."),
    ("wOBA \u2212 xwOBA gap", "gap", 3, "neutral", "What his batted balls actually scored minus what their quality predicts. Above 0: running lucky. "
                                                  "Below 0: running unlucky."),
    ("Ground-ball %", "gb", 1, "neutral", "Share of his batted balls hit at a launch angle under 10 degrees."),
    ("Fly-ball %", "fb", 1, "neutral", "Share of his batted balls hit at a launch angle of 25 to under 50 degrees."),
    ("Sprint speed", "sprint", 1, "high", "Average sprint speed on his batted balls."),
]
PITCHER_BB = [
    ("Avg exit velo allowed", "ev", 1, "low", "Average exit velocity (mph) of the batted balls he allowed."),
    ("Hard-hit % allowed", "hard", 1, "low", "Share of the batted balls he allowed that were in the league's hardest-hit quarter that season. "
                                             "The league's own rate is 25% by construction, so there is no league line."),
    ("Ground-ball % allowed", "gb", 1, "high", "Share of the batted balls he allowed hit at a launch angle under 10 degrees."),
    ("xwOBA on contact allowed", "xw", 3, "low", "Expected wOBA (xwOBA) on the contact he allowed."),
]
# Columns that need the contact model (NULL for a season whose gate failed).
_MODEL = {"barrel", "xw", "gap"}
# Existing percentage stats get one-decimal ticks as well.
EXISTING_ONE_DECIMAL = ("BB%", "K%", "HR/FB%")
MIN_BIP_FLOOR = 10                # a dot needs this many batted balls to be sent at all; the slider default is 50
MIN_BIP_DEFAULT = 50
_NO_LEAGUE_LINE = {"Hard-hit %", "Hard-hit % allowed"}


def seasons(conn: sqlite3.Connection) -> list[int]:
    """Seasons in the aggregate, newest first. Empty when the league has none (or the table does not exist yet)."""
    try:
        return [r[0] for r in conn.execute("SELECT year FROM batted_ball_league_season ORDER BY year DESC")]
    except sqlite3.OperationalError:
        return []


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
               "wOBA \u2212 xwOBA gap": woba - xw if woba is not None and xw is not None else None,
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


def add_batted_ball(conn: sqlite3.Connection, data: dict[str, Any], year: int, abbr: dict, my_tid: Any, pos_names: dict) -> dict[str, Any]:
    """Merge one season's batted-ball metrics into the Advanced payload (``queries.get_scatter_data``) and return it.

    Existing points gain the metrics and ``bip``; a player with batted balls but no stat line for the season (a year the stat
    tables do not have) becomes a point with only the batted-ball fields. Leagues without aggregates, or a season that is not
    in them, come back unchanged.
    """
    years = seasons(conn)
    lg = _league(conn, year) if year in years else None
    if lg is None:
        return data
    gate = bool(lg["gate_passed"])
    spec = {"hitters": ("batter", _available(HITTER_BB, gate)), "pitchers": ("pitcher", _available(PITCHER_BB, gate))}
    dirs, dec, desc = {}, {}, {}
    for key, (side, cols) in spec.items():
        have = {d["pid"]: d for d in data[key]}
        ids = [r[0] for r in conn.execute(
            "SELECT player_id FROM batted_ball_season WHERE year = ? AND side = ? AND bip >= ?", (year, side, MIN_BIP_FLOOR))]
        who = _who(conn, [i for i in ids if i not in have])
        for pid in ids:
            totals = bba.season_totals(conn, pid, side, [year])
            vals = _values(totals)
            d = have.get(pid)
            if d is None:
                w = who.get(pid)
                if w is None:
                    continue
                is_pitcher = key == "pitchers"
                d = {"pid": pid, "name": w["name"], "team": abbr.get(w["team_id"], "?"),
                     "pos": ("SP" if str(w["role"]) == "11" else "RP") if is_pitcher else pos_names.get(w["pos"], "?"),
                     "mine": 1 if w["org"] == my_tid else 0, "pt": None}
                data[key].append(d)
            d["bip"] = totals["bip"]
            for label, col, nd, _direction, _text in cols:
                v = vals.get(col)
                d[label] = round(v, nd) if v is not None else None
        data["hitter_bb" if key == "hitters" else "pitcher_bb"] = [c[0] for c in cols]
        for label, col, nd, direction, text in cols:
            dirs[label], dec[label], desc[label] = direction, nd, text
    data["direction"] = {**data["direction"], **dirs}
    data["decimals"] = {**{k: 1 for k in EXISTING_ONE_DECIMAL}, **dec}
    data["descriptions"] = desc
    data["lgavg"] = {k: v for k, v in {**data.get("lgavg", {}), **_league_averages(lg)}.items() if k not in _NO_LEAGUE_LINE}
    data["bb"] = {"seasons": years, "season": year, "gate_passed": gate, "bip_floor": MIN_BIP_FLOOR, "bip_default": MIN_BIP_DEFAULT,
                  "keys": [c[0] for _s, cols in spec.values() for c in cols], "stats_season": data.get("stats_season")}
    return data
