#!/usr/bin/env python3
"""Highest-ceiling prospects across engine versions (report only; STATUS 3gg Step 3.4).

Reads evaluated golden copies (``--tags``, in order; ``mode=ro``) through ``evaluation_store`` and writes ``--out``: per
league, every prospect (stat confidence < .5, age <= 25, FV graded; hitters and pitchers) with potential (ceiling) >=
``--min-ceiling``, plus the named players, with fv_continuous, FV, If it works, Star % and Bust % in each copy.

    python3 scripts/research/ceiling_ablation.py --tags golden-pos-H2 golden-hp3 golden-hp4 --out F
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.data import evaluation_store as store  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
NAMES = ("Bryce Curry", "Bobby Teeple", "Chad Nance")


def _recs(tag: str, lg: str) -> dict[int, dict[str, Any]]:
    conn = sqlite3.connect(f"file:{BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    out = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    conn.close()
    return out


def _f(v: Any, fmt: str = "{:.1f}") -> str:
    return "-" if v is None else fmt.format(v)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", nargs="+", required=True)
    ap.add_argument("--min-ceiling", type=int, default=70)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# Highest-ceiling prospects (potential >= {a.min_ceiling}) and named players: " + " / ".join(a.tags), "",
           "Each cell lists the copies in the order of the title.", ""]
    for lg, label in LEAGUES:
        recs = [_recs(t, lg) for t in a.tags]
        last = recs[-1]
        pick = [p for p, r in last.items() if r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25
                and (r["ceiling"] or 0) >= a.min_ceiling]
        pick += [p for p, r in last.items() if r["name"] in NAMES and p not in pick]
        pick.sort(key=lambda p: -(last[p]["ceiling"] or 0))
        out += [f"## {label}: {len(pick)} players", "",
                "| name | pos | age | level | current / potential | fv_continuous | FV | If it works | Star % | Bust % |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for p in pick:
            r = last[p]
            rs = [x.get(p) or {} for x in recs]

            def col(k: str, fmt: str = "{:.1f}") -> str:
                return " / ".join(_f(x.get(k), fmt) for x in rs)
            out.append(f"| {r['name']} | {r['bucket']} | {r['age']} | {r['level']} | {r['composite']} / {r['ceiling']} | "
                       f"{col('fv_continuous')} | {col('fv', '{}')} | {col('fv_if_works')} | {col('star_pct')} | {col('bust_pct')} |")
        out.append("")
    Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
