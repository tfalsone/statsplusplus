#!/usr/bin/env python3
"""Phase gate comparison of two ``eval_baseline`` snapshots (read-only): the tables of the D6 gate.

    python3 scripts/research/phase_compare.py p2-after p3-after [--leagues emlb vmlb ppl]

Per league: FV tier counts, mean FV move by age and by level, surplus by level, the hitter / pitcher prospect
surplus ratio, the user's org farm (D6: ANA / TB / CHC are the orgs of ``my_team_id`` in the snapshots) and the 10
biggest FV movers among prospects.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent.parent / "data" / "baselines"
LEVELS = ("Draft", "Rookie", "A-Short", "A", "AA", "AAA", "MLB")


def rows(tag: str, lg: str) -> dict[int, dict]:
    with open(BASE / tag / f"{lg}_players.csv") as f:
        return {int(r["player_id"]): r for r in csv.DictReader(f)}


def num(x: str) -> float | None:
    return float(x) if x not in ("", None) else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--leagues", nargs="+", default=["emlb", "vmlb", "ppl"])
    args = ap.parse_args()
    man = json.loads((BASE / args.b / "manifest.json").read_text())
    for lg in args.leagues:
        A, B = rows(args.a, lg), rows(args.b, lg)
        ma = json.loads((BASE / args.a / f"{lg}_metrics.json").read_text())
        mb = json.loads((BASE / args.b / f"{lg}_metrics.json").read_text())
        print(f"\n=== {lg} ===")
        for kind in ("hitters", "pitchers"):
            a, b = ma[kind], mb[kind]
            tiers = sorted({int(t) for t in a["tier_counts"]} | {int(t) for t in b["tier_counts"]})
            print(f"{kind}: n {a['n']} -> {b['n']}   tiers " + "  ".join(
                f"{t}:{a['tier_counts'].get(str(t), 0)}->{b['tier_counts'].get(str(t), 0)}" for t in tiers))
            print("   surplus by level $M: " + "  ".join(
                f"{lv} {a['surplus_by_level_m'].get(lv, 0):,.0f}->{b['surplus_by_level_m'].get(lv, 0):,.0f}"
                for lv in LEVELS if a["surplus_by_level_m"].get(lv) or b["surplus_by_level_m"].get(lv)))
        for tag, m in ((args.a, ma), (args.b, mb)):
            h, p = m["hitters"], m["pitchers"]
            hs = sum(v for k, v in h["surplus_by_level_m"].items() if k != "MLB")
            ps = sum(v for k, v in p["surplus_by_level_m"].items() if k != "MLB")
            print(f"   prospect surplus ${hs:,.0f}M hitters / ${ps:,.0f}M pitchers = {hs / ps if ps else float('nan'):.2f}  ({tag})")

        by_age: dict[tuple[str, int], list[float]] = defaultdict(list)
        by_level: dict[tuple[str, str], list[float]] = defaultdict(list)
        moves = []
        for pid, r in A.items():
            s = B.get(pid)
            if not s or r["prospect"] != "1" or num(r["fv_continuous"]) is None or num(s["fv_continuous"]) is None:
                continue
            d = num(s["fv_continuous"]) - num(r["fv_continuous"])     # type: ignore[operator]
            kind = "hit" if r["hitter"] == "1" else "pit"
            by_age[(kind, min(26, int(float(r["age"]))))].append(d)
            by_level[(kind, r["level"])].append(d)
            moves.append((d, r, s))
        print("   mean FV move by age (prospects):")
        for kind in ("hit", "pit"):
            print(f"     {kind}: " + "  ".join(f"{a}:{sum(v) / len(v):+.1f}(n{len(v)})"
                                               for (k, a), v in sorted(by_age.items()) if k == kind and a >= 17))
            print(f"     {kind} by level: " + "  ".join(f"{lv}:{sum(v) / len(v):+.1f}"
                                                        for (k, lv), v in sorted(by_level.items()) if k == kind and len(v) >= 20))
        my = man["leagues"][lg]["my_team_id"]
        farm = sorted((x for x in moves if x[1]["parent_team_id"] == str(my) or x[1]["team_id"] == str(my)),
                      key=lambda x: -(num(x[1]["fv_continuous"]) or 0))[:15]
        print(f"   my org (team {my}) top 15 by old FV:")
        for d, r, s in farm:
            print(f"     {r['name'][:22]:22} {r['bucket']:3} {int(float(r['age'])):>2} {r['level']:6} "
                  f"FV {num(r['fv_continuous']):.1f}->{num(s['fv_continuous']):.1f} ({d:+.1f})  "
                  f"${(num(r['surplus']) or 0) / 1e6:.1f}M->${(num(s['surplus']) or 0) / 1e6:.1f}M")
        big = sorted(moves, key=lambda x: -abs(x[0]))[:10]
        print("   10 biggest FV movers:")
        for d, r, s in big:
            print(f"     {r['name'][:22]:22} {r['bucket']:3} {int(float(r['age'])):>2} {r['level']:6} "
                  f"{r['composite']}/{r['ceiling']}  FV {num(r['fv_continuous']):.1f}->{num(s['fv_continuous']):.1f} ({d:+.1f})")


if __name__ == "__main__":
    main()
