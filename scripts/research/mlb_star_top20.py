#!/usr/bin/env python3
"""Star % of the top 20 MLB hitters and starters per league, without and with a residual term (Step 3; report only, read-only).

Top 20 by stored ``peak_war`` among MLB-level hitters and SP of ``--tag``. Star % as ``star_check_gate`` builds it for established players
(hitters: the outcome distribution from the stored inputs with its mean pinned to ``peak_war``; starters: the pitcher outcome
distribution shifted to ``peak_war``), with sd = 0 and with the per-league residual SD of ``--residual-json``.

    python3 scripts/research/mlb_star_top20.py --tag golden-pos-Treg --residual-json F --out F2
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import star_check_gate as g  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-pos-Treg")
    ap.add_argument("--residual-json", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rsd = json.loads(Path(a.residual_json).read_text())
    out = [f"# Star % of the top 20 MLB players, without / with the residual term ({a.tag}; report only)\n"]
    for lg in LEAGUES:
        src = (eb.BASE / a.tag / lg).resolve()
        ctx = load_evaluation_context(src)
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        recs = [r for r in store.evaluation_records(conn) if str(r["level"]) == "MLB" and r["peak_war"] is not None]
        for kind, sel in (("H", lambda r: r["bucket"] not in ("SP", "RP")), ("SP", lambda r: r["bucket"] == "SP")):
            top = sorted([r for r in recs if sel(r)], key=lambda r: -r["peak_war"])[:20]
            sd = float(rsd.get(lg, {}).get(kind, 0.0))
            f = g.hitter_dist_star if kind == "H" else g.pitcher_dist_star
            s0, s1 = f(ctx, conn, top, 0.0), f(ctx, conn, top, sd)
            out.append(f"\n## {lg} {'hitters' if kind == 'H' else 'starters'} (residual sd {sd:.2f})\n")
            out.append("| player | bucket | age | peak_war | Star % without | with residual |\n|---|---|---|---|---|---|")
            for r in top:
                pid = int(r["player_id"])
                out.append(f"| {r['name']} | {r['bucket']} | {r['age']} | {r['peak_war']:.2f} | {100 * s0.get(pid, float('nan')):.0f} | {100 * s1.get(pid, float('nan')):.0f} |")
            out.append(f"| sum (expected stars among the 20) | | | | {sum(s0.values()):.2f} | {sum(s1.values()):.2f} |")
        conn.close()
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
