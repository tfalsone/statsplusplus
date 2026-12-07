#!/usr/bin/env python3
"""Unit check of the star-check reconstruction fix (report only, read-only).

Star % of established MLB hitters and starters with peak_war >= 4.2 (plus named players) under the current ``star_check_gate``
reconstruction and under an older copy of it (``--old-dir``: a directory holding the previous ``star_check_gate.py``), no residual.

    python3 scripts/research/gate_fix_check.py --tag golden-pos-T --old-dir DIR --names "Ben Ford" "Mario Ortiz" --out F
"""
from __future__ import annotations

import argparse
import importlib.util
import sqlite3
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import star_check_gate as new  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")


def load_old(d: str) -> Any:
    spec = importlib.util.spec_from_file_location("star_check_gate_old", str(Path(d) / "star_check_gate.py"))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-pos-T")
    ap.add_argument("--old-dir", required=True)
    ap.add_argument("--names", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    old = load_old(a.old_dir)
    out = [f"# Star-check reconstruction fix, before / after ({a.tag}; no residual; report only)\n",
           "| league | player | bucket | age | peak_war | Star % before | after |", "|---|---|---|---|---|---|---|"]
    for lg in LEAGUES:
        src = (eb.BASE / a.tag / lg).resolve()
        ctx = load_evaluation_context(src)
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        recs = [r for r in store.evaluation_records(conn) if str(r["level"]) == "MLB" and r["peak_war"] is not None
                and (r["peak_war"] >= 4.2 or r["name"] in a.names) and r["bucket"] != "RP"]
        hit = [r for r in recs if r["bucket"] != "SP"]
        sp = [r for r in recs if r["bucket"] == "SP"]
        b_h, a_h = old.hitter_dist_star(ctx, conn, hit), new.hitter_dist_star(ctx, conn, hit, 0.0)
        b_p, a_p = old.pitcher_dist_star(ctx, conn, sp), new.pitcher_dist_star(ctx, conn, sp, 0.0)
        for r in sorted(recs, key=lambda r: -r["peak_war"]):
            pid = int(r["player_id"])
            b, af = (b_p, a_p) if r["bucket"] == "SP" else (b_h, a_h)
            bv, av = b.get(pid), af.get(pid)
            if bv is None and av is None:
                continue
            out.append(f"| {lg} | {r['name']} | {r['bucket']} | {r['age']} | {r['peak_war']:.2f} | "
                       f"{'-' if bv is None else f'{100 * bv:.0f}'} | {'-' if av is None else f'{100 * av:.0f}'} |")
        conn.close()
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
