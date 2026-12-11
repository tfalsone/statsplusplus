#!/usr/bin/env python3
"""Cross-league picture of a model change on evaluated copies (finalization Phase 4; report only).

Compares two evaluated copies (``data/baselines/<before>`` and ``<after>``) hitter by hitter: FV tier counts (FV >= 50, 55, 60),
the high-ceiling cohort (hitters with a ceiling of 65+), established hitters' tool_war / peak_war / surplus by WAR band, the
largest FV and peak WAR movers. Pitchers are checked for any change at all.

    python3 scripts/research/correction_picture.py --before golden-u2 --after golden-fix --out F
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
import sqlite3  # noqa: E402


def load(tag: str, lg: str) -> dict[int, dict]:
    c = sqlite3.connect(f"file:{eb.BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    out = {int(r["player_id"]): r for r in store.evaluation_records(c)}
    c.close()
    return out


def mean(x: list[float]) -> float:
    return sum(x) / len(x) if x else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    w = [f"# {a.before} -> {a.after}\n"]
    for lg in ("vmlb", "emlb", "ppl"):
        b, f = load(a.before, lg), load(a.after, lg)
        ids = [p for p in b if p in f]
        hit = [p for p in ids if b[p]["bucket"] not in ("SP", "RP")]
        pit = [p for p in ids if b[p]["bucket"] in ("SP", "RP")]
        w.append(f"\n## {lg}\n")
        w.append(f"Pitchers: {sum(1 for p in pit if any(b[p][k] != f[p][k] for k in ('fv', 'fv_continuous', 'peak_war', 'tool_war', 'composite', 'surplus')))} of {len(pit)} differ in FV, peak WAR, tool WAR, composite or surplus.\n")
        w.append("Hitter FV tiers (graded hitters, FV not null), before -> after:\n")
        w.append("| tier | before | after |\n|---|---|---|")
        graded = [p for p in hit if b[p]["fv"] is not None or f[p]["fv"] is not None]
        for lab, lo in (("FV >= 45", 45), ("FV >= 50", 50), ("FV >= 55", 55), ("FV >= 60", 60)):
            w.append(f"| {lab} | {sum(1 for p in graded if (b[p]['fv'] or 0) >= lo)} | {sum(1 for p in graded if (f[p]['fv'] or 0) >= lo)} |")
        chg = [p for p in graded if b[p]["fv"] != f[p]["fv"]]
        w.append(f"\nHitters whose FV changes: {len(chg)} of {len(graded)}; fv_continuous changes: {sum(1 for p in graded if b[p]['fv_continuous'] != f[p]['fv_continuous'])}.\n")
        coh = [p for p in graded if (b[p]["ceiling"] or 0) >= 65]
        w.append(f"High-ceiling cohort (hitters, ceiling 65+): n {len(coh)}; mean fv_continuous {mean([b[p]['fv_continuous'] for p in coh]):.2f} -> {mean([f[p]['fv_continuous'] for p in coh]):.2f}; "
                 f"mean peak_war {mean([b[p]['peak_war'] for p in coh]):.2f} -> {mean([f[p]['peak_war'] for p in coh]):.2f}; mean surplus ${mean([b[p]['surplus'] for p in coh]) / 1e6:.1f}M -> ${mean([f[p]['surplus'] for p in coh]) / 1e6:.1f}M.\n")
        est = [p for p in hit if b[p]["level"] == "MLB"]
        w.append("Established (MLB-level) hitters by before-peak WAR band: n, mean tool_war, peak_war and surplus, before -> after\n")
        w.append("| band | n | tool_war | peak_war | surplus $M |\n|---|---|---|---|---|")
        for lo, hi in ((-9, 1), (1, 2), (2, 3.5), (3.5, 99)):
            g = [p for p in est if lo <= b[p]["peak_war"] < hi]
            if g:
                w.append(f"| {lo} to {hi} | {len(g)} | {mean([b[p]['tool_war'] for p in g]):.2f} -> {mean([f[p]['tool_war'] for p in g]):.2f} | "
                         f"{mean([b[p]['peak_war'] for p in g]):.2f} -> {mean([f[p]['peak_war'] for p in g]):.2f} | "
                         f"{mean([b[p]['surplus'] for p in g]) / 1e6:.1f} -> {mean([f[p]['surplus'] for p in g]) / 1e6:.1f} |")
        pro = [p for p in graded if b[p]["level"] != "MLB"]
        w.append(f"\nHitter prospects (graded, not MLB-level): n {len(pro)}; mean peak_war {mean([b[p]['peak_war'] for p in pro]):.2f} -> {mean([f[p]['peak_war'] for p in pro]):.2f}; "
                 f"mean surplus ${mean([b[p]['surplus'] for p in pro]) / 1e6:.2f}M -> ${mean([f[p]['surplus'] for p in pro]) / 1e6:.2f}M.\n")
        mv = sorted(hit, key=lambda p: -abs(f[p]["peak_war"] - b[p]["peak_war"]))[:6]
        w.append("Largest peak WAR movers:\n")
        w.append("| player | bucket | level | peak_war | FV | surplus $M |\n|---|---|---|---|---|---|")
        for p in mv:
            w.append(f"| {b[p]['name']} | {b[p]['bucket']} | {b[p]['level']} | {b[p]['peak_war']:.2f} -> {f[p]['peak_war']:.2f} | {b[p]['fv']} -> {f[p]['fv']} | "
                     f"{b[p]['surplus'] / 1e6:.1f} -> {f[p]['surplus'] / 1e6:.1f} |")
    Path(a.out).write_text("\n".join(w) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
