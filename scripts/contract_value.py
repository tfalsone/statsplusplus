"""
contract_value.py — Contract surplus breakdown for any player in the league.

Usage:
  python3 scripts/contract_value.py <player_id>
  python3 scripts/contract_value.py <name search> [--retention 0.25]

Reads the stored evaluation (the same per-year value path the player page shows). With
``--retention`` the value is re-priced through ``evaluate(..., Overrides(salary_retention=...))``,
the trade calculator's what-if path. No surplus model of its own.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.config.league_context import get_active_league_slug, get_league_dir
from statsplusplus.data import evaluation_store as store
from statsplusplus.data.db import get_connection
from statsplusplus.evaluation.service import Overrides, evaluate


def _f(x, spec=".2f"):
    return "—" if x is None else format(x, spec)


def _resolve(conn, query):
    """(player_id, name) for an id or a unique name match, else None."""
    q = query.strip()
    if q.isdigit():
        row = conn.execute("SELECT player_id, name FROM players WHERE player_id=?", (int(q),)).fetchone()
        return (row["player_id"], row["name"]) if row else None
    rows = conn.execute("SELECT player_id, name FROM players WHERE name LIKE ? ORDER BY level LIMIT 5",
                        (f"%{q}%",)).fetchall()
    if len(rows) > 1:
        sys.exit("Ambiguous name: " + ", ".join(f"{r['name']} (id:{r['player_id']})" for r in rows))
    return (rows[0]["player_id"], rows[0]["name"]) if rows else None


def contract_breakdown(query, retention=0.0):
    league_dir = get_league_dir(get_active_league_slug())
    conn = get_connection(league_dir)
    found = _resolve(conn, query)
    if not found:
        print(f"Player not found: {query}")
        conn.close()
        return
    pid, name = found
    ctx = load_evaluation_context(league_dir)

    if retention:
        ev = evaluate(conn, [pid], ctx, Overrides(salary_retention=retention)).get(pid)
    else:
        ev = store.get_evaluation(conn, pid)
    if ev is None:
        print(f"{name} has no stored evaluation (foreign league or outside the league's organizations).")
        conn.close()
        return
    path = ev.path if retention else store.get_path(conn, pid)

    c = conn.execute("SELECT * FROM contracts WHERE player_id=?", (pid,)).fetchone()
    flags = []
    if c:
        if c["no_trade"]:
            flags.append("NTC")
        if c["last_year_team_option"]:
            flags.append(f"team option yr {c['years']}")
        if c["last_year_player_option"]:
            flags.append(f"player option yr {c['years']}")

    print(f"\n{name} | {ev.bucket} | Age {ev.age} | {ev.level} | composite {ev.composite} / ceiling {ev.ceiling}")
    print(f"Peak WAR {_f(ev.peak_war)} (tools {_f(ev.tool_war)}"
          + (f", stats {_f(ev.stat_war)}" if ev.stat_war is not None else "") + f") | $/WAR ${ctx.dollars_per_war / 1e6:.2f}M")
    print(f"Control: {ev.ctrl_type}, {ev.years_control} yr" + (f" | {', '.join(flags)}" if flags else "")
          + (f" | {retention:.0%} salary retained" if retention else ""))
    if not path:
        print("No controlled years.")
    else:
        print(f"\n{'Season':>6} {'Age':>5} {'WAR':>5} {'Salary':>9} {'Value':>9} {'Surplus':>9}")
        for y in path:
            print(f"{y.season:>6} {y.age:>5.1f} {y.war:>5.2f} {y.salary / 1e6:>8.2f}M {y.value / 1e6:>8.2f}M "
                  f"{y.surplus / 1e6:>8.2f}M")
    print(f"\nTotal surplus: ${(ev.surplus or 0) / 1e6:.1f}M")
    conn.close()


def main():
    parser = argparse.ArgumentParser(description="Contract surplus breakdown (stored evaluation)")
    parser.add_argument("player", nargs="+", help="Player ID or name")
    parser.add_argument("--retention", type=float, default=0.0, help="Share of salary retained by the other team (0-1)")
    args = parser.parse_args()
    contract_breakdown(" ".join(args.player), args.retention)


if __name__ == "__main__":
    main()
