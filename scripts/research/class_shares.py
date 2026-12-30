#!/usr/bin/env python3
"""The league's share of batted balls in each of the six classes (#145 Statcast page): the barrel-sanity gate. Read-only.

    python scripts/research/class_shares.py --db SNAPSHOT/league.db [--season YEAR] [--min-balls 50]

``SNAPSHOT/league.db`` is a copy of a league database that holds ingested ``/atbats`` rows (never the live one). Prints, for the
season (default: the newest with plate appearances), the share of all regular-season batted balls in each class
(``statsplusplus.ball_classes``), the outcome mix and wOBA on contact of each class from the league's own linear weights when
``--weights-json`` is given, and the spread across hitters and across pitchers with at least ``--min-balls`` balls of the share of
barrels. It flags a league whose barrel share is above ``ball_classes.BARREL_SHARE_FLAG``: that goes to the owner for a calibrated
cutoff; nothing is tuned here.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from statsplusplus import ball_classes as bc  # noqa: E402
from statsplusplus import contact_quality as cq  # noqa: E402


def pct(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * len(s)))]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--season", type=int)
    ap.add_argument("--min-balls", type=int, default=50)
    ap.add_argument("--weights-json", type=Path, help="a JSON file with the league's wOBA weights (ubb, hbp, b1, b2, b3, hr)")
    a = ap.parse_args()
    conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    season = a.season or conn.execute("SELECT MAX(year) FROM plate_appearances WHERE game_type = 0").fetchone()[0]
    weights = None
    if a.weights_json:
        data = json.loads(a.weights_json.read_text())
        block = data.get("run_space", data).get("woba_weights", data)
        weights = {k: float(block[k]) for k in ("ubb", "hbp", "b1", "b2", "b3", "hr")}
    rows = [{"exit_velo": r[0], "launch_angle": r[1], "result": r[2], "sac": r[3], "batter": r[4], "pitcher": r[5]} for r in conn.execute(
        "SELECT exit_velo, launch_angle, result, sac, batter_id, pitcher_id FROM plate_appearances "
        "WHERE year = ? AND game_type = 0 AND exit_velo IS NOT NULL AND launch_angle IS NOT NULL AND result IN (%s)"
        % ",".join(str(c) for c in sorted(cq.IN_PLAY)), (season,))]       # the aggregate's own filter, then cq.is_batted
    rows = [r for r in rows if cq.is_batted(r)]
    n = len(rows)
    if not n:
        print(f"season {season}: no batted balls")
        return 2
    for r in rows:
        r["k"] = bc.classify(r["exit_velo"], r["launch_angle"])
    print(f"season {season}: {n} batted balls")
    evs = [r["exit_velo"] for r in rows]
    print(f"exit velocity: median {pct(evs, .5):.1f}, p10 {pct(evs, .1):.1f}, p90 {pct(evs, .9):.1f}, 95+ {sum(e >= 95 for e in evs) / n:.1%}, 98+ {sum(e >= 98 for e in evs) / n:.1%}")
    print(f"{'class':20s}{'share':>8s}{'wOBA':>8s}   out  1B   2B   3B   HR")
    for k in bc.KEYS:
        sub = [r for r in rows if r["k"] == k]
        mix = {"out": 0, "1B": 0, "2B": 0, "3B": 0, "HR": 0}
        for r in sub:
            mix[{6: "1B", 7: "2B", 8: "3B", 9: "HR"}.get(r["result"], "out")] += 1
        woba = sum((cq.woba_value(r, weights) or 0.0) for r in sub) / len(sub) if weights and sub else float("nan")
        print(f"{k:20s}{len(sub) / n:8.1%}{woba:8.3f}   " + " ".join(f"{mix[m] / max(len(sub), 1):4.0%}" for m in mix))
    barrel = sum(r["k"] == "barrel" for r in rows) / n
    for side in ("batter", "pitcher"):
        per: dict[int, list[bool]] = {}
        for r in rows:
            per.setdefault(r[side], []).append(r["k"] == "barrel")
        sh = [sum(v) / len(v) for v in per.values() if len(v) >= a.min_balls]
        if not sh:
            print(f"{side}s with {a.min_balls}+ balls: none")
            continue
        print(f"{side}s with {a.min_balls}+ balls ({len(sh)}): barrel share p10 {pct(sh, .1):.1%}, median {pct(sh, .5):.1%}, p90 {pct(sh, .9):.1%}, p99 {pct(sh, .99):.1%}, max {max(sh):.1%}")
    print(f"league barrel share {barrel:.1%}; flag above {bc.BARREL_SHARE_FLAG:.0%}: {'FLAGGED, goes to the owner' if barrel > bc.BARREL_SHARE_FLAG else 'not flagged'}")
    return 1 if barrel > bc.BARREL_SHARE_FLAG else 0


if __name__ == "__main__":
    sys.exit(main())
