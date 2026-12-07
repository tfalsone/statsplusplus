#!/usr/bin/env python3
"""How long before they are stars are stars still in the prospect pool? (Phase 4 item 7 support; report only, read-only)

The prospect pool is the players with stat confidence < .5, an FV and age <= 25 (the ``prospect_fv`` rule). A true-talent star needs at
least two qualified MLB seasons, so by his first star season he has typically left the pool. For each first-time star of the history (the
``star_check`` rule; first star season f inside the history, debut after the history's first season so his career is observed) this
reconstructs, from the season lines and the age, whether he was pool-eligible at the start of season f-k (age <= 25 and
``stat_confidence`` of the career before that season < .5), k = 1..5, and the years from debut to first star season.

    python3 scripts/research/star_lead_check.py --tag golden-i5 --out F
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402
from statsplusplus.evaluation.player_value import stat_confidence  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = ["# Where are the stars one to five seasons before their first star season?\n",
           "Pool-eligible at the start of season f-k = age <= 25 and stat confidence of the career before that season < .5 (stat confidence from career PA and IP). "
           "First-time stars with a debut after the history's first season only. Age at a season = current age - years since.\n"]
    for lg in LEAGUES:
        src = (eb.BASE / a.tag / lg).resolve()
        cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        data, years = sc.seasons(conn, cur_year)
        age_now = {int(r[0]): int(r[1]) for r in conn.execute("SELECT player_id, age FROM players WHERE age IS NOT NULL")}
        pa: dict[int, dict[int, float]] = {}
        ip: dict[int, dict[int, float]] = {}
        for pid, ys in data["H"].items():
            pa[pid] = {y: v[1] for y, v in ys.items()}
        for pid, ys in data["P"].items():
            ip[pid] = {y: v[1] for y, v in ys.items()}
        conn.close()
        first = years[0]
        out.append(f"\n## {lg} (complete seasons {years[0]}-{years[-1]})\n")
        out.append("| type | first-time stars (debut observed) | pool-eligible at f-1 | f-2 | f-3 | f-4 | f-5 | never pool-eligible before f | median seasons debut -> first star | median age at first star |")
        out.append("|---|---|---|---|---|---|---|---|---|---|")
        for kind, minq, label in (("H", sc.MIN_PA, "hitters"), ("P", sc.MIN_IP, "pitchers")):
            tbl = sc.star_table(data[kind], years, minq)
            ever: dict[int, int] = {}
            for p in tbl:
                for t in years:
                    if tbl[p].get(t):
                        ever.setdefault(p, t)
            rows = []
            for p, f in ever.items():
                if f < first + 3 or p not in age_now:
                    continue
                allseasons = sorted(set(pa.get(p, {})) | set(ip.get(p, {})))
                debut = next((y for y in allseasons if pa.get(p, {}).get(y, 0) > 0 or ip.get(p, {}).get(y, 0) > 0), None)
                if debut is None or debut <= first:
                    continue
                rows.append((p, f, debut))
            if not rows:
                continue

            def eligible(p: int, s: int) -> bool:
                age = age_now[p] - (cur_year - s)
                cpa = sum(v for y, v in pa.get(p, {}).items() if y < s)
                cip = sum(v for y, v in ip.get(p, {}).items() if y < s)
                return age <= 25 and stat_confidence(int(cpa), float(cip)) < 0.5

            share = {k: sum(1 for p, f, _ in rows if eligible(p, f - k)) / len(rows) for k in range(1, 6)}
            never = sum(1 for p, f, d in rows if not any(eligible(p, f - k) for k in range(1, f - first + 1))) / len(rows)
            out.append(f"| {label} | {len(rows)} | " + " | ".join(f"{share[k]:.0%}" for k in range(1, 6)) + f" | {never:.0%} | {st.median([f - d for _, f, d in rows]):.0f} | "
                       f"{st.median([age_now[p] - (cur_year - f) for p, f, _ in rows]):.0f} |")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
