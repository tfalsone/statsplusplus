"""
prospect_value.py — Prospect value: FV, outcome odds and surplus from the stored evaluation.

Usage:
  python3 scripts/prospect_value.py --player <player_id>
  python3 scripts/prospect_value.py --player <player_id> [--fv 55] [--age 21] [--level AA] [--bucket SS]

Without overrides it prints the stored evaluation (what the player page and the trade calculator
show). Overrides re-price the player through ``evaluate(..., Overrides)``, the trade calculator's
what-if path; an FV override prices that one FV (no outcome distribution). No surplus model of its own.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.config.league_context import get_active_league_slug, get_league_dir
from statsplusplus.data import evaluation_store as store
from statsplusplus.data.db import get_connection
from statsplusplus.presentation import grade5
from statsplusplus.evaluation.service import Overrides, evaluate


def _f(x, spec=".2f"):
    return "—" if x is None else format(x, spec)


def main():
    parser = argparse.ArgumentParser(description="Prospect value (stored evaluation, optional what-if)")
    parser.add_argument("--player", type=int, required=True, help="Player ID")
    parser.add_argument("--fv", type=float, help="Price this FV instead of the outcome distribution")
    parser.add_argument("--age", type=int, help="Age override")
    parser.add_argument("--level", help="Level override (MLB, AAA, AA, A, A-Short, USL, DSL, Intl)")
    parser.add_argument("--bucket", help="Positional bucket override (SP, RP, C, SS, 2B, CF, COF, 3B, 1B)")
    args = parser.parse_args()

    league_dir = get_league_dir(get_active_league_slug())
    conn = get_connection(league_dir)
    pid = args.player
    row = conn.execute("SELECT name FROM players WHERE player_id=?", (pid,)).fetchone()
    if not row:
        sys.exit(f"Player {pid} not found")

    what_if = any(v is not None for v in (args.fv, args.age, args.level, args.bucket))
    if what_if:
        ev = evaluate(conn, [pid], load_evaluation_context(league_dir), Overrides(
            fv_continuous=args.fv, age=args.age, level=args.level, bucket=args.bucket)).get(pid)
        path = ev.path if ev else []
    else:
        ev = store.get_evaluation(conn, pid)
        path = store.get_path(conn, pid) if ev else []
    conn.close()
    if ev is None:
        sys.exit(f"{row['name']} has no evaluation (foreign league or outside the league's organizations)")

    fv = f"{args.fv:g} (override)" if args.fv is not None else (ev.fv_str or str(ev.fv) if ev.fv is not None else "—")
    print(f"\n{row['name']} | {ev.bucket} | Age {ev.age} | {ev.level}" + ("  [what-if]" if what_if else ""))
    print(f"FV {fv}"
          + (f" | Upside {grade5(ev.fv_if_works) if ev.fv_if_works is not None else '-'} | Bust {_f(ev.bust_pct, '.0f')}%"
             f" | Star {_f(ev.star_pct, '.0f')}%"
             if ev.bust_pct is not None and not what_if else ""))
    print(f"Composite {ev.composite} / ceiling {ev.ceiling} | peak WAR {_f(ev.peak_war)}")
    print(f"Control: {ev.ctrl_type}, {ev.years_control} yr")
    if path:
        print(f"\n{'Season':>6} {'Age':>5} {'WAR':>5} {'Salary':>9} {'Value':>9} {'Surplus':>9}")
        for y in path:
            print(f"{y.season:>6} {y.age:>5.1f} {y.war:>5.2f} {y.salary / 1e6:>8.2f}M {y.value / 1e6:>8.2f}M "
                  f"{y.surplus / 1e6:>8.2f}M")
    print(f"\nSurplus: ${(ev.surplus or 0) / 1e6:.1f}M")


if __name__ == "__main__":
    main()
