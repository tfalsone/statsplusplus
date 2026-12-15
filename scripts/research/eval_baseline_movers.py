#!/usr/bin/env python3
"""Per-player before / after of two ``eval_baseline`` snapshots (report only; reads the exported ``<league>_players.csv``).

Reports, per league: the number of players whose FV columns (fv, fv_continuous, fv_if_works, bust_pct, star_pct) differ,
prospect surplus totals (hitters / pitchers, ``prospect = 1``), the N largest peak_war and surplus movers, and named
players.

Usage:
    python3 scripts/research/eval_baseline_movers.py eb-S eb-I6 [--n 20] [--names "Chad Nance" ...] [--out FILE]
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent.parent
BASE = ROOT / "data" / "baselines"
LEAGUES = ("vmlb", "ppl", "emlb")
FV_COLS = ("fv", "fv_continuous", "fv_if_works", "bust_pct", "star_pct")
NAMES = ("Chad Nance", "Rusty Davis", "Noel Rosner", "Joe Read", "Kevin Mead", "Victor Vallejos", "Jim Musser")


def _load(tag: str, lg: str) -> dict[int, dict[str, str]]:
    with open(BASE / tag / f"{lg}_players.csv", newline="") as f:
        return {int(r["player_id"]): r for r in csv.DictReader(f)}


def _f(v: str) -> Optional[float]:
    return float(v) if v not in ("", None) else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--names", nargs="*", default=list(NAMES))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    out = [f"# {args.a} -> {args.b}: per-player movers (report only)"]
    for lg in LEAGUES:
        a, b = _load(args.a, lg), _load(args.b, lg)
        common = sorted(set(a) & set(b))
        out.append(f"\n## {lg}\n\nplayers {len(a)} -> {len(b)} (common {len(common)})\n")
        diffs = {c: sum(a[p][c] != b[p][c] for p in common) for c in FV_COLS}
        out.append("FV columns differing: " + ", ".join(f"{c} {n}" for c, n in diffs.items()) + "\n")
        out.append("| prospect surplus ($M) | before | after | change |")
        out.append("|---|---|---|---|")
        for lab, hit in (("hitters", "1"), ("pitchers", "0")):
            sa = sum(float(a[p]["surplus"] or 0) for p in common if a[p]["prospect"] == "1" and a[p]["hitter"] == hit) / 1e6
            sb = sum(float(b[p]["surplus"] or 0) for p in common if b[p]["prospect"] == "1" and b[p]["hitter"] == hit) / 1e6
            out.append(f"| {lab} | {sa:,.1f} | {sb:,.1f} | {sb - sa:+,.1f} |")
        sa = sum(float(a[p]["surplus"] or 0) for p in common if a[p]["prospect"] != "1") / 1e6
        sb = sum(float(b[p]["surplus"] or 0) for p in common if b[p]["prospect"] != "1") / 1e6
        out.append(f"| (non-prospects, all) | {sa:,.1f} | {sb:,.1f} | {sb - sa:+,.1f} |")
        moved = [p for p in common if a[p]["peak_war"] != b[p]["peak_war"] or a[p]["surplus"] != b[p]["surplus"]]
        out.append(f"\nPlayers whose peak_war or surplus changed: {len(moved)} "
                   f"(hitters {sum(a[p]['hitter'] == '1' for p in moved)}, pitchers {sum(a[p]['hitter'] != '1' for p in moved)}; "
                   f"prospects {sum(a[p]['prospect'] == '1' for p in moved)})")

        def row(p: int) -> str:
            ra, rb = a[p], b[p]
            pa, pb = _f(ra["peak_war"]) or 0.0, _f(rb["peak_war"]) or 0.0
            sa_, sb_ = float(ra["surplus"] or 0) / 1e6, float(rb["surplus"] or 0) / 1e6
            return (f"| {ra['name']} | {ra['bucket']} | {ra['age']} | {ra['level']} | {ra['composite']}/{ra['ceiling']} | "
                    f"{ra['stat_confidence']} | {ra['fv_continuous']} | {pa:.2f} -> {pb:.2f} ({pb - pa:+.2f}) | "
                    f"{sa_:.1f} -> {sb_:.1f} ({sb_ - sa_:+.1f}) |")

        head = ("| player | pos | age | lvl | comp/ceil | sc | fv_continuous | peak_war | surplus $M |\n"
                "|---|---|---|---|---|---|---|---|---|")
        for title, key in (("peak_war", lambda p: abs((_f(b[p]["peak_war"]) or 0) - (_f(a[p]["peak_war"]) or 0))),
                           ("surplus", lambda p: abs(float(b[p]["surplus"] or 0) - float(a[p]["surplus"] or 0)))):
            out.append(f"\nLargest {title} movers:\n\n{head}")
            out += [row(p) for p in sorted(moved, key=key, reverse=True)[:args.n]]
        named = [p for p in common if a[p]["name"] in args.names]
        if named:
            out.append(f"\nNamed:\n\n{head}")
            out += [row(p) for p in named]
    text = "\n".join(out) + "\n"
    if args.out:
        Path(args.out).write_text(text)
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
