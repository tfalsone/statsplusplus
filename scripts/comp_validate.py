#!/usr/bin/env python3
"""Comp-based FV validation tool.

Finds MLB player-seasons matching a prospect's tool profile (current or ceiling)
and shows the actual WAR distribution. Used for model validation and calibration.

Usage:
    # By player name (uses current tools)
    python3 scripts/comp_validate.py "Zack Gelof"

    # By player name, ceiling profile
    python3 scripts/comp_validate.py "Eric Kiefer" --ceiling

    # Manual profile
    python3 scripts/comp_validate.py --bucket 2B --contact 50 --power 40 --eye 45 --gap 50

    # Adjust tolerance (default 10)
    python3 scripts/comp_validate.py "Zack Gelof" --tolerance 8
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from statsplusplus.data import evaluation_store as store
from statsplusplus.config.league_context import get_league_dir, get_active_league_slug
from statsplusplus.config.league_config import LeagueConfig
from statsplusplus.config.ratings import norm_continuous as _norm_c
from statsplusplus.data.comps import find_comps, summarize
from statsplusplus.data.db import get_connection
from statsplusplus.utils.positions import assign_bucket

_league_dir = get_league_dir(get_active_league_slug())
_cfg = LeagueConfig(base_dir=_league_dir)
_scale = _cfg.ratings_scale

def norm(val):
    return _norm_c(val, _scale)


def get_prospect_profile(conn, name, use_ceiling=False):
    """Look up a prospect's tool profile by name.

    Returns (target_tools, bucket, full_name) or (None, None, None) if not found.
    """
    row = conn.execute("""
        SELECT p.player_id, p.name, p.pos, p.role,
               r.cntct, r.pow, r.eye, r.gap,
               r.pot_cntct, r.pot_pow, r.pot_eye, r.pot_gap,
               r.stf, r.mov, r.ctrl,
               r.pot_stf, r.pot_mov, r.pot_ctrl,
               r.pot_c, r.pot_ss, r.pot_second_b, r.pot_third_b, r.pot_first_b,
               r.pot_lf, r.pot_cf, r.pot_rf
        FROM latest_ratings r
        JOIN players p ON r.player_id = p.player_id
        WHERE p.name LIKE ?
        ORDER BY r.snapshot_date DESC LIMIT 1
    """, (f"%{name}%",)).fetchone()

    if not row:
        return None, None, None

    # Use prospect_fv bucket if available, else assign
    pf_row = store.get_prospect(conn, row["player_id"])
    if pf_row:
        bucket = pf_row.bucket
    else:
        try:
            bucket = assign_bucket(dict(row), use_pot=use_ceiling)
        except Exception:
            bucket = "SP" if row["role"] in (11, 12, 13) else "COF"

    is_pitcher = bucket in ("SP", "RP")

    if is_pitcher:
        if use_ceiling:
            tools = {
                "stuff": norm(row["pot_stf"]),
                "movement": norm(row["pot_mov"]),
                "control": norm(row["pot_ctrl"]),
            }
        else:
            tools = {
                "stuff": norm(row["stf"]),
                "movement": norm(row["mov"]),
                "control": norm(row["ctrl"]),
            }
    else:
        if use_ceiling:
            tools = {
                "contact": norm(row["pot_cntct"]),
                "power": norm(row["pot_pow"]),
                "eye": norm(row["pot_eye"]),
                "gap": norm(row["pot_gap"]),
            }
        else:
            tools = {
                "contact": norm(row["cntct"]),
                "power": norm(row["pow"]),
                "eye": norm(row["eye"]),
                "gap": norm(row["gap"]),
            }

    # Filter None values
    tools = {k: v for k, v in tools.items() if v is not None}
    return tools, bucket, row["name"]


def main():
    parser = argparse.ArgumentParser(description="Comp-based FV validation")
    parser.add_argument("name", nargs="?", help="Player name to look up")
    parser.add_argument("--ceiling", action="store_true", help="Use potential tools")
    parser.add_argument("--bucket", help="Position bucket (SS, 2B, COF, etc.)")
    parser.add_argument("--contact", type=float)
    parser.add_argument("--power", type=float)
    parser.add_argument("--eye", type=float)
    parser.add_argument("--gap", type=float)
    parser.add_argument("--stuff", type=float)
    parser.add_argument("--movement", type=float)
    parser.add_argument("--control", type=float)
    parser.add_argument("--tolerance", type=float, default=10)
    parser.add_argument("--min-pa", type=int, default=200)
    parser.add_argument("--year", type=int, help="Restrict to single year (most reliable)")
    parser.add_argument("--recent", type=int, metavar="N", help="Restrict to last N years")
    args = parser.parse_args()

    conn = get_connection(_league_dir)

    if args.name:
        tools, bucket, full_name = get_prospect_profile(conn, args.name, args.ceiling)
        if not tools:
            print(f"Player not found: {args.name}")
            return
        if args.bucket:
            bucket = args.bucket
        mode = "ceiling" if args.ceiling else "current"
        print(f"\n{full_name} ({mode} tools, {bucket}):")
        print(f"  Profile: {', '.join(f'{k}={v:.0f}' for k, v in tools.items())}")
    else:
        if not args.bucket:
            print("--bucket required when specifying manual tools")
            return
        bucket = args.bucket
        tools = {}
        if args.contact is not None:
            tools["contact"] = args.contact
        if args.power is not None:
            tools["power"] = args.power
        if args.eye is not None:
            tools["eye"] = args.eye
        if args.gap is not None:
            tools["gap"] = args.gap
        if args.stuff is not None:
            tools["stuff"] = args.stuff
        if args.movement is not None:
            tools["movement"] = args.movement
        if args.control is not None:
            tools["control"] = args.control
        if not tools:
            print("Specify at least one tool (--contact, --power, --eye, --gap, --stuff, --movement, --control)")
            return
        print(f"\nManual profile ({bucket}):")
        print(f"  Profile: {', '.join(f'{k}={v:.0f}' for k, v in tools.items())}")

    # Determine year bounds
    min_year = max_year = None
    if args.year:
        min_year = max_year = args.year
    elif args.recent:
        import json
        with open(_league_dir / "config" / "state.json") as f:
            cur_year = int(json.load(f)["game_date"][:4])
        min_year = cur_year - args.recent + 1

    comps = find_comps(conn, tools, bucket, _scale, args.tolerance, args.min_pa,
                      min_year=min_year, max_year=max_year)
    stats = summarize(comps)

    if not stats:
        print(f"  No comps found (tolerance={args.tolerance})")
        conn.close()
        return

    year_note = ""
    if min_year and max_year and min_year == max_year:
        year_note = f", year={min_year}"
    elif min_year:
        year_note = f", years≥{min_year}"
    else:
        year_note = ", all years — ⚠️  uses current ratings vs historical stats"

    print(f"\n  Comps found: {stats['n']} player-seasons (tolerance={args.tolerance}{year_note})")
    print(f"  WAR: mean={stats['mean']:.1f}  median={stats['median']:.1f}  "
          f"P25={stats['p25']:.1f}  P75={stats['p75']:.1f}  "
          f"range=[{stats['min']:.1f}, {stats['max']:.1f}]")

    # Implied FV from median WAR
    if stats["median"] >= 4.0:
        implied = "60+"
    elif stats["median"] >= 3.0:
        implied = "55-60"
    elif stats["median"] >= 2.0:
        implied = "50-55"
    elif stats["median"] >= 1.0:
        implied = "45-50"
    else:
        implied = "40-45"
    print(f"  Implied FV: ~{implied}")

    # Show closest comps (deduplicated by name, show best season)
    print(f"\n  Closest comps:")
    seen = set()
    shown = 0
    for c in comps:
        if c["name"] in seen:
            continue
        seen.add(c["name"])
        print(f"    {c['name']:<22} WAR={c['war']:>4.1f}  "
              f"({c['year']}, age {c['age']})  dist={c['dist']}")
        shown += 1
        if shown >= 8:
            break

    conn.close()


if __name__ == "__main__":
    main()
