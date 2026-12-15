"""Draft board CLI tool.

Usage:
    python3 scripts/draft_board.py board [--top N]
    python3 scripts/draft_board.py available [--top N]
    python3 scripts/draft_board.py pick N
    python3 scripts/draft_board.py upload [--top N]
    python3 scripts/draft_board.py compare ID1 ID2 [ID3]
    python3 scripts/draft_board.py sim PICK [--rounds N] [--seed S]

Modes:
    board      Full ranked draft board from uploaded pool
    available  Board minus already-taken players (mid-draft)
    pick N     Generate ranked list of exactly N players (pre-draft submission)
    upload     Write StatsPlus auto-draft file (data/<league>/tmp/draft_upload.txt)
    compare    Side-by-side comparison of 2-3 prospects by player_id or name
    sim        Simulate draft (other teams pick by POT, we pick by value)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from statsplusplus.config.league_context import get_league_dir, get_active_league_slug
from statsplusplus.presentation import bust_flag, grade5, upside_risk
from statsplusplus.draft.board import (
    _arsenal_adjustment, _connect, _load_pool_ids, _query_board, build_pick_list, compute_adp, draft_value,
    load_board, simulate_draft,
)


def _get_taken_pids():
    """Fetch already-drafted player IDs from StatsPlus API."""
    try:
        from statsplusplus.client import statsplus as client
        from statsplusplus.config.league_context import get_statsplus_token
        from statsplusplus.config.league_config import LeagueConfig
        cfg = LeagueConfig()
        slug = cfg.settings.get("statsplus_slug", "")
        token = get_statsplus_token()
        if slug and token:
            client.configure(slug, token)
        raw = client.get_draft()
        return {d["ID"] for d in raw if d.get("ID")}
    except Exception as e:
        print(f"Warning: could not fetch draft picks from API: {e}", file=sys.stderr)
        return set()



# ═══════════════════════════════════════════════════════════════════════════
# Display — CLI output formatting
# ═══════════════════════════════════════════════════════════════════════════

def _flags(r):
    flags = []
    if r["acc"] == "L":
        flags.append("Acc=L!")
    # Bust % for hitters and pitchers (both carry the outcome distribution); the stored risk label is not read.
    if bust_flag(r["bust_pct"], r["fv"]):
        flags.append(f"BUST{r['bust_pct']:.0f}%")
    if r["bucket"] in ("SP", "RP") and (r["pot_ctrl"] or 0) < 45:
        flags.append("ctl<45")
    if r["bucket"] == "SP" and _arsenal_adjustment(r) < 0:
        flags.append("thin")
    return " ".join(flags)


def _ut(r):
    """Upside on FV's 5-point rounding (the board shows FV as a grade), e.g. ``60``; ``-`` without a distribution."""
    return "-" if r["fv_if_works"] is None else str(grade5(r["fv_if_works"]))


def _risk(r):
    """The risk label (how far Upside sits above FV, ``presentation.upside_risk``), short form; ``-`` without one."""
    if r["fv_if_works"] is None:
        return "-"
    lab = upside_risk(r["fv_if_works"], r["fv_continuous"]) or "-"
    return lab.replace("Very High", "VHigh").replace("Medium", "Med")


def _print_board(rows, limit=None, adp=None):
    if limit:
        rows = rows[:limit]
    print(f"{'#':>3} {'Name':24s} {'Age':>3} {'Pos':4s} {'FV':>3} {'Upside':>6} {'Risk':<7} "
          f"{'Ceil':>4} {'$M':>6} {'ExpRd':>5} {'Flags'}")
    print("-" * 90)
    for i, r in enumerate(rows, 1):
        surplus_m = r["prospect_surplus"] / 1e6
        f = _flags(r)
        exp_rd = ""
        if adp and r["player_id"] in adp:
            a = adp[r["player_id"]]
            exp_rd = f"Rd{a['exp_round']}"
            if a["label"]:
                f = f"{a['label']} {f}".strip()
        print(f"{i:3d} {r['name']:24s} {r['age']:3d} {r['bucket']:4s} "
              f"{r['fv_str']:>3} {_ut(r):>6} {_risk(r):<7} {r['true_ceiling']:4d} "
              f"{surplus_m:6.1f} {exp_rd:>5} {f}")


def _print_tools(rows, limit=None):
    if limit:
        rows = rows[:limit]
    print()
    print(f"{'#':>3} {'Name':24s} {'Pos':4s} Tools (cur/pot)")
    print("-" * 82)
    for i, r in enumerate(rows, 1):
        if r["bucket"] in ("SP", "RP"):
            print(f"{i:3d} {r['name']:24s} {r['bucket']:4s} "
                  f"Stf {r['stf']:2d}/{r['pot_stf']:2d}  "
                  f"Mov {r['mov']:2d}/{r['pot_mov']:2d}  "
                  f"Ctl {r['ctrl']:2d}/{r['pot_ctrl']:2d}  Acc={r['acc']}")
        else:
            def_val = ""
            if r["bucket"] == "C":
                def_val = f" C={r['c_frm']}"
            elif r["bucket"] in ("SS", "2B", "3B"):
                def_val = f" IF={r['ifr']}"
            elif r["bucket"] in ("CF", "COF"):
                def_val = f" OF={r['ofr']}"
            print(f"{i:3d} {r['name']:24s} {r['bucket']:4s} "
                  f"Cnt {r['cntct']:2d}/{r['pot_cntct']:2d}  "
                  f"Gap {r['gap']:2d}/{r['pot_gap']:2d}  "
                  f"Pow {r['pow']:2d}/{r['pot_pow']:2d}  "
                  f"Eye {r['eye']:2d}/{r['pot_eye']:2d}  "
                  f"Spd {r['speed']:2d}{def_val}  Acc={r['acc']}")


def _print_compare(rows):
    """Side-by-side comparison of 2-3 prospects."""
    names = [r["name"] for r in rows]
    w = max(20, max(len(n) for n in names) + 2)

    def _row(label, values):
        print(f"  {label:12s}", end="")
        for v in values:
            print(f"{str(v):>{w}}", end="")
        print()

    print(f"\n{'':12s}", end="")
    for n in names:
        print(f"{n:>{w}}", end="")
    print("\n" + "-" * (12 + w * len(rows)))

    _row("FV", [r["fv_str"] for r in rows])
    _row("Upside", [_ut(r) for r in rows])
    _row("Risk", [_risk(r) for r in rows])
    _row("Bust %", ["-" if r["bust_pct"] is None else f"{r['bust_pct']:.0f}" for r in rows])
    _row("Ceiling", [r["true_ceiling"] for r in rows])
    _row("Composite", [r["composite_score"] for r in rows])
    _row("Surplus", [f"${r['prospect_surplus']/1e6:.1f}M" for r in rows])
    _row("Age", [r["age"] for r in rows])
    _row("Position", [r["bucket"] for r in rows])
    _row("Acc", [r["acc"] for r in rows])
    print()

    all_pitchers = all(r["bucket"] in ("SP", "RP") for r in rows)
    all_hitters = all(r["bucket"] not in ("SP", "RP") for r in rows)

    if all_pitchers:
        _row("Stuff", [f"{r['stf']}/{r['pot_stf']}" for r in rows])
        _row("Movement", [f"{r['mov']}/{r['pot_mov']}" for r in rows])
        _row("Control", [f"{r['ctrl']}/{r['pot_ctrl']}" for r in rows])
    elif all_hitters:
        _row("Contact", [f"{r['cntct']}/{r['pot_cntct']}" for r in rows])
        _row("Gap", [f"{r['gap']}/{r['pot_gap']}" for r in rows])
        _row("Power", [f"{r['pow']}/{r['pot_pow']}" for r in rows])
        _row("Eye", [f"{r['eye']}/{r['pot_eye']}" for r in rows])
        _row("Speed", [r["speed"] for r in rows])
    else:
        for r in rows:
            print(f"\n  {r['name']}:")
            if r["bucket"] in ("SP", "RP"):
                print(f"    Stf {r['stf']}/{r['pot_stf']}  Mov {r['mov']}/{r['pot_mov']}  Ctl {r['ctrl']}/{r['pot_ctrl']}")
            else:
                print(f"    Cnt {r['cntct']}/{r['pot_cntct']}  Gap {r['gap']}/{r['pot_gap']}  "
                      f"Pow {r['pow']}/{r['pot_pow']}  Eye {r['eye']}/{r['pot_eye']}  Spd {r['speed']}")
    print()
    for r in rows:
        f = _flags(r)
        if f:
            print(f"  ⚠ {r['name']}: {f}")


_GAME_POS = {1: "P", 2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS",
             7: "LF", 8: "CF", 9: "RF", 10: "DH"}
_ROLE_TO_POS = {11: "SP", 12: "SP", 13: "RP"}


def _game_position(conn, player_id):
    r = conn.execute("SELECT pos, role FROM players WHERE player_id=?", (player_id,)).fetchone()
    if not r:
        return "?"
    return _ROLE_TO_POS.get(r["role"]) or _GAME_POS.get(r["pos"], "?")


# ═══════════════════════════════════════════════════════════════════════════
# CLI Commands
# ═══════════════════════════════════════════════════════════════════════════

def cmd_board(args):
    rows, adp, needs, num_teams, conn = load_board(get_league_dir())
    _print_board(rows, limit=args.top, adp=adp)
    _print_tools(rows, limit=args.top)


def cmd_available(args):
    rows, adp, needs, num_teams, conn = load_board(get_league_dir())
    taken = _get_taken_pids()
    remaining_pids = [r["player_id"] for r in rows if r["player_id"] not in taken]
    if not remaining_pids:
        print("No players remaining (or could not fetch picks).")
        return
    remaining = [r for r in rows if r["player_id"] in set(remaining_pids)]
    adp = compute_adp(remaining, num_teams)
    print(f"({len(taken)} players already taken, {len(remaining)} remaining)\n")
    _print_board(remaining, limit=args.top, adp=adp)
    _print_tools(remaining, limit=args.top)


def cmd_pick(args):
    rows, adp, needs, num_teams, conn = load_board(get_league_dir())
    balance_bonus = 0 if args.no_balance else 2.0

    # Load settings from disk if available
    settings = None
    try:
        from statsplusplus.config.draft_settings import load_settings
        settings = load_settings(get_league_dir())
    except Exception:
        pass

    ordered = build_pick_list(rows, adp, needs, num_teams, args.n,
                              balance_bonus=balance_bonus, settings=settings)

    print(f"Pre-draft ranked list — Top {args.n}\n")
    _print_board(ordered, limit=args.n, adp=adp)
    _print_tools(ordered, limit=args.n)

    print(f"\n{'=' * 40}")
    print(f"Commissioner List (copy/paste ready):\n")
    for i, r in enumerate(ordered, 1):
        gpos = _game_position(conn, r["player_id"])
        print(f"{i:2d}. {gpos:3s}  {r['name']}")


def cmd_upload(args):
    rows, adp, needs, num_teams, conn = load_board(get_league_dir())
    limit = min(args.top or 500, 3000)
    balance_bonus = 0 if args.no_balance else 2.0

    # Load settings from disk if available
    settings = None
    try:
        from statsplusplus.config.draft_settings import load_settings
        settings = load_settings(get_league_dir())
    except Exception:
        pass

    ordered = build_pick_list(rows, adp, needs, num_teams, limit,
                              balance_bonus=balance_bonus, settings=settings)

    ranked_ids = [str(r["player_id"]) for r in ordered]
    out_path = get_league_dir() / "tmp" / "draft_upload.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(ranked_ids) + "\n")
    print(f"Wrote {len(ranked_ids)} player IDs to {out_path}")
    print(f"Strategy: two-list merge, sqrt threshold ({num_teams} teams)")

    if needs:
        print(f"Org needs (Rd3+): {', '.join(f'{b}(+{v})' for b, v in sorted(needs.items(), key=lambda x: -x[1]))}")

    print(f"\nTop 30:")
    print(f"{'#':>3} {'Name':24s} {'Pos':4s} {'FV':>4} {'Upside':>6} {'Risk':<7} {'ExpRd':>5}")
    print("-" * 55)
    for i, r in enumerate(ordered[:30], 1):
        a = adp.get(r["player_id"], {})
        print(f"{i:3d} {r['name']:24s} {r['bucket']:4s} {r['fv_str']:>4} "
              f"{_ut(r):>6} {_risk(r):<7} Rd{a.get('exp_round', '?'):>2}")


def cmd_compare(args):
    conn = _connect(get_league_dir())
    pids = _load_pool_ids(get_league_dir())

    targets = []
    for val in args.players:
        if val.isdigit():
            targets.append(int(val))
        else:
            ph = ",".join("?" * len(pids))
            match = conn.execute(
                f"SELECT player_id FROM players WHERE name LIKE ? AND player_id IN ({ph})",
                [f"%{val}%"] + pids
            ).fetchone()
            if match:
                targets.append(match[0])
            else:
                sys.exit(f"Player not found in draft pool: {val}")

    rows = _query_board(conn, targets)
    if len(rows) < 2:
        sys.exit("Need at least 2 players to compare.")
    by_id = {r["player_id"]: r for r in rows}
    _print_compare([by_id[t] for t in targets if t in by_id])


def cmd_sim(args):
    rows, adp, needs, num_teams, conn = load_board(get_league_dir())
    pick_pos = args.pick
    num_rounds = args.rounds

    if needs:
        print(f"Org needs: {', '.join(f'{b}(+{v})' for b, v in sorted(needs.items(), key=lambda x: -x[1]))}\n")

    our_picks, other_picks_by_round = simulate_draft(
        rows, adp, needs, num_teams, pick_pos, num_rounds, seed=args.seed)

    print(f"Draft Simulation — Pick #{pick_pos}, {num_rounds} rounds, {num_teams} teams\n")
    print(f"{'Rd':>2} {'Pick':>4} {'Name':24s} {'Pos':4s} {'FV':>4} {'Pot':>3} {'Ceil':>4} {'$M':>6}")
    print("-" * 60)
    for rd, slot, r in our_picks:
        overall = (rd - 1) * num_teams + slot
        print(f"{rd:2d} {overall:4d} {r['name']:24s} {r['bucket']:4s} "
              f"{r['fv_str']:>4} {r['pot']:3d} {r['true_ceiling']:4d} "
              f"{r['prospect_surplus'] / 1e6:6.1f}")

    print(f"\n{'─' * 60}")
    print("Context: picks around ours\n")
    for rd_idx, round_picks in enumerate(other_picks_by_round):
        our_idx = next((i for i, (s, r, ours) in enumerate(round_picks) if ours), None)
        if our_idx is None:
            continue
        start = max(0, our_idx - 3)
        end = min(len(round_picks), our_idx + 4)
        print(f"  Round {rd_idx + 1}:")
        for i in range(start, end):
            slot, r, is_ours = round_picks[i]
            overall = rd_idx * num_teams + slot
            marker = ">>>" if is_ours else "   "
            print(f"    {marker} #{overall:3d} {r['name']:24s} {r['bucket']:4s} "
                  f"FV {r['fv_str']:>3} Pot {r['pot']:2d}")
        print()


# ═══════════════════════════════════════════════════════════════════════════
# Entry point
# ═══════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="Draft board analysis tool")
    sub = parser.add_subparsers(dest="cmd")

    p_board = sub.add_parser("board", help="Full ranked draft board")
    p_board.add_argument("--top", type=int, default=30)

    p_avail = sub.add_parser("available", help="Best available (excludes taken)")
    p_avail.add_argument("--top", type=int, default=30)

    p_pick = sub.add_parser("pick", help="Ranked list for pre-draft submission")
    p_pick.add_argument("n", type=int, help="Number of players to list")
    p_pick.add_argument("--no-balance", action="store_true",
                        help="Disable pitcher/hitter balance adjustment")

    p_upload = sub.add_parser("upload", help="Generate StatsPlus auto-draft file")
    p_upload.add_argument("--top", type=int, default=500,
                          help="Number of players to generate (max 3000; StatsPlus cap)")
    p_upload.add_argument("--no-balance", action="store_true",
                          help="Disable pitcher/hitter balance adjustment")

    p_cmp = sub.add_parser("compare", help="Head-to-head comparison")
    p_cmp.add_argument("players", nargs="+", help="Player IDs or names (2-3)")

    p_sim = sub.add_parser("sim", help="Simulate draft (other teams pick by POT)")
    p_sim.add_argument("pick", type=int, help="Your pick position (1-N)")
    p_sim.add_argument("--rounds", type=int, default=5, help="Number of rounds")
    p_sim.add_argument("--seed", type=int, default=None, help="Random seed")

    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        return

    {"board": cmd_board, "available": cmd_available, "pick": cmd_pick,
     "upload": cmd_upload, "compare": cmd_compare, "sim": cmd_sim}[args.cmd](args)


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as e:
        sys.exit(str(e))
