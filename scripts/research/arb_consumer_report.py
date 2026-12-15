#!/usr/bin/env python3
"""Arbitration consumers before / after the fit (finalization Phase 4): the arbitration board and the team page payroll.

Reads frozen baseline copies only (``data/baselines/<tag>/<league>/``), through the real query functions
(``web/offseason_queries.get_arbitration``, ``web/team_queries.get_payroll_summary``) with the database and league
config patched to the copy. Writes ``<out>`` markdown comparing the states in order (first = reference).

    python3 scripts/research/arb_consumer_report.py --tags golden-2b golden-hfit golden-arbc --out data/baselines/golden-arbc/arb_consumers.md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "web"))
BASELINES = REPO / "data" / "baselines"
LEAGUES = ("vmlb", "emlb", "ppl")


def collect(tag: str, league: str) -> dict:
    import offseason_queries as osq
    import team_queries as tq
    import web_league_context as wlc
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.config.league_config import LeagueConfig
    from statsplusplus.data.db import get_connection

    ld = (BASELINES / tag / league).resolve()
    if BASELINES.resolve() not in ld.parents:
        sys.exit(f"refusing {ld}: not under {BASELINES}")
    cfg = LeagueConfig(base_dir=ld)
    conn = get_connection(ld)
    ctx = load_evaluation_context(ld)
    for mod in (osq, tq, wlc):
        for name, val in (("get_db", lambda: conn), ("get_cfg", lambda: cfg), ("get_eval_ctx", lambda: ctx)):
            if hasattr(mod, name):
                setattr(mod, name, val)
    mine = int(cfg.my_team_id or 0)
    teams = sorted(cfg.mlb_team_ids)
    board = {}
    for t in teams:
        for a in osq.get_arbitration(t):
            board[a["pid"]] = {**a, "team": t}
    pay = tq.get_payroll_summary(mine) if mine else {}
    conn.close()
    return {"board": board, "mine": mine, "payroll": pay}


def m(x: float) -> str:
    return f"{x / 1e6:.2f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--leagues", nargs="+", default=list(LEAGUES))
    args = ap.parse_args()
    ref, *rest = args.tags
    out = [f"# Arbitration consumers: {' -> '.join(args.tags)}\n"]
    for lg in args.leagues:
        data = {t: collect(t, lg) for t in args.tags}
        out.append(f"\n## {lg}\n")
        b0 = data[ref]["board"]
        for t in rest:
            b1 = data[t]["board"]
            both = [p for p in b0 if p in b1]
            if not both:
                out.append(f"{ref} -> {t}: no common arbitration-board players ({len(b0)} / {len(b1)})\n")
                continue
            s0 = sum(b0[p]["proj_salary"] for p in both)
            s1 = sum(b1[p]["proj_salary"] for p in both)
            chg = [p for p in both if b0[p]["rec"] != b1[p]["rec"]]
            out.append(f"**{ref} -> {t}**: {len(both)} players on both boards, total projected salary "
                       f"${m(s0)}M -> ${m(s1)}M ({s1 / s0 if s0 else 0:.2f}x), tender call changes {len(chg)}.\n")
            out.append("| bucket | n | proj salary $M before -> after | tender call changes |\n|---|---|---|---|")
            groups = {"hitters": [p for p in both if b0[p]["pos"] not in ("SP", "RP", "P")],
                      "SP": [p for p in both if b0[p]["pos"] == "SP"],
                      "RP": [p for p in both if b0[p]["pos"] == "RP"]}
            for g, ps in groups.items():
                if ps:
                    out.append(f"| {g} | {len(ps)} | {m(sum(b0[p]['proj_salary'] for p in ps))} -> "
                               f"{m(sum(b1[p]['proj_salary'] for p in ps))} | "
                               f"{sum(1 for p in ps if b0[p]['rec'] != b1[p]['rec'])} |")
            mine = data[t]["mine"]
            rows = sorted((p for p in both if b1[p]["team"] == mine), key=lambda p: -b1[p]["proj_salary"])[:12]
            if rows:
                out.append(f"\nTeam {mine} board (top 12 by projected salary):\n")
                out.append("| player | pos | now $M | proj before -> after $M | tender call before -> after |\n|---|---|---|---|---|")
                for p in rows:
                    a0, a1 = b0[p], b1[p]
                    out.append(f"| {a1['name']} | {a1['pos']} | {m(a1['cur_salary'])} | {m(a0['proj_salary'])} -> "
                               f"{m(a1['proj_salary'])} | {a0['rec']} -> {a1['rec']} |")
            big = sorted(chg, key=lambda p: -abs(b1[p]["surplus"] - b0[p]["surplus"]))[:8]
            if big:
                out.append("\nLargest tender-call changes (league-wide):\n")
                out.append("| player | team | pos | surplus $M before -> after | call before -> after |\n|---|---|---|---|---|")
                for p in big:
                    a0, a1 = b0[p], b1[p]
                    out.append(f"| {a1['name']} | {a1['team']} | {a1['pos']} | {m(a0['surplus'])} -> {m(a1['surplus'])} | "
                               f"{a0['rec']} -> {a1['rec']} |")
            p0, p1 = data[ref]["payroll"], data[t]["payroll"]
            if p0 and p1 and p0.get("totals"):
                out.append(f"\nTeam {mine} payroll by year (team page, committed + projected arbitration), $M:\n")
                out.append("| year | " + " | ".join(str(y) for y in p1["years"]) + " |\n|---|" + "---|" * len(p1["years"]))
                out.append(f"| {ref} | " + " | ".join(m(x) for x in p0["totals"]) + " |")
                out.append(f"| {t} | " + " | ".join(m(x) for x in p1["totals"]) + " |")
            out.append("")
    Path(args.out).write_text("\n".join(out) + "\n")
    print("wrote", args.out)


if __name__ == "__main__":
    main()
