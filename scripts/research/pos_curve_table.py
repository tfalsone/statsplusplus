#!/usr/bin/env python3
"""Fielding curves before / after (Step F4; report only): slope, prior, w, n, clamp, population share at a clamp bound and the population
fielding-run range, from the evaluated copies' ``tool_weights.json`` and the dumps of ``pos_prototype_dump.py``.

    python3 scripts/research/pos_curve_table.py --dumps DIR --before golden-i5 --after golden-pos-F --out F
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
POSITIONS = ("C", "SS", "2B", "3B", "CF", "COF")
# the prototype's FIELDING_PRIOR_SLOPE_BY_POS (knee_fit.py, golden-i5, knee 12.5)
PRIOR = {"C": 1.0126, "SS": 2.9868, "2B": 2.1654, "3B": 1.1216, "CF": 2.7657, "COF": 1.6064}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dumps", required=True)
    ap.add_argument("--before", default="golden-i5")
    ap.add_argument("--after", default="golden-pos-F")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# Fielding curves, {a.before} -> {a.after} (report only)\n",
           "| league | position | slope | prior | w own | n in band | clamp (runs) | population at a clamp bound | population fielding runs min / max | elite cap moves > 5 runs |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for lg in LEAGUES:
        cur = {t: (load_evaluation_context(eb.BASE / t / lg).run_space or {})["def_curve"] for t in (a.before, a.after)}
        dumps = {t: json.loads((Path(a.dumps) / f"{t}_{lg}.json").read_text())["players"] for t in (a.before, a.after)}
        for bk in POSITIONS:
            c0, c1 = cur[a.before].get(bk), cur[a.after].get(bk)
            if not c0 or not c1:
                continue
            share, rng = [], []
            for t, c in ((a.before, c0), (a.after, c1)):
                vals = [p["fld"] for p in dumps[t].values() if p["bucket"] == bk and "fld" in p]
                hit = sum(1 for v in vals if abs(v - c["clamp_lo"]) < 1e-6 or abs(v - c["clamp_hi"]) < 1e-6)
                share.append(f"{hit / max(1, len(vals)):.1%}")
                rng.append(f"{min(vals):+.1f} / {max(vals):+.1f}")
            move = c1["clamp_hi"] - c0["clamp_hi"]
            out.append(f"| {lg} | {bk} | {c0['slope']:.2f} -> {c1['slope']:.2f} | {PRIOR.get(bk, float('nan')):.2f} | {c1.get('w_own', '-')} | {c1.get('n_band', '-')} | "
                       f"+/-{c0['clamp_hi']:.1f} -> +/-{c1['clamp_hi']:.1f} | {share[0]} -> {share[1]} | {rng[0]} -> {rng[1]} | {'YES ' if abs(move) > 5 else ''}{move:+.1f} |")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
