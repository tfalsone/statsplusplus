#!/usr/bin/env python3
"""FV effect of the 23+ closure match alone (report only; STATUS 3ff Step 3).

Reads two evaluated golden copies built from the same code except the 23+ row match (``--unmatched``, ``--matched``;
``mode=ro``) through ``evaluation_store`` and writes ``--out``: for hitter prospects aged 23-25 (stat confidence < .5, FV
graded), n, mean FV and fv_continuous in each copy, the mean move, and the 10 largest |fv_continuous| moves per league.

    python3 scripts/research/row_match_fv_effect.py --unmatched golden-hp2 --matched golden-hp3 --out F
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.data import evaluation_store as store  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = ("vmlb", "ppl", "emlb")


def _recs(tag: str, lg: str) -> dict[int, dict[str, Any]]:
    conn = sqlite3.connect(f"file:{BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    out = {int(r["player_id"]): dict(r) for r in store.evaluation_records(conn)}
    conn.close()
    return out


def _keep(r: dict[str, Any]) -> bool:
    return (r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and 23 <= (r["age"] or 0) <= 25
            and r.get("bucket") not in ("SP", "RP"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unmatched", required=True)
    ap.add_argument("--matched", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# 23+ closure match alone: {a.unmatched} (unmatched) vs {a.matched} (matched)", "",
           "Hitter prospects aged 23-25 (stat confidence < .5, FV graded).", ""]
    for lg in LEAGUES:
        u, m = _recs(a.unmatched, lg), _recs(a.matched, lg)
        ids = [p for p, r in m.items() if _keep(r) and p in u and u[p]["fv"] is not None]
        if not ids:
            out += [f"## {lg}", "", "no players", ""]
            continue
        d = [(m[p]["fv_continuous"] or 0) - (u[p]["fv_continuous"] or 0) for p in ids]
        out += [f"## {lg}", "", "| age | n | mean FV (i) | mean FV (ii) | mean fv_cont (i) | mean fv_cont (ii) | mean move |",
                "|---|---|---|---|---|---|---|"]
        for age in (23, 24, 25, None):
            s = [p for p in ids if age is None or m[p]["age"] == age]
            if not s:
                continue
            fu = st.mean(u[p]["fv"] for p in s); fm = st.mean(m[p]["fv"] for p in s)
            cu = st.mean(u[p]["fv_continuous"] or 0 for p in s); cm = st.mean(m[p]["fv_continuous"] or 0 for p in s)
            out.append(f"| {age or 'all'} | {len(s)} | {fu:.2f} | {fm:.2f} | {cu:.2f} | {cm:.2f} | {cm - cu:+.2f} |")
        tiers = sum(1 for p in ids if m[p]["fv"] != u[p]["fv"])
        out += ["", f"Rounded FV changes: {tiers} of {len(ids)}. Mean |move| {st.mean(abs(x) for x in d):.2f}.", "",
                "| name | age | pos | FV (i) | FV (ii) | fv_cont (i) | fv_cont (ii) | move |", "|---|---|---|---|---|---|---|---|"]
        top = sorted(ids, key=lambda p: -abs((m[p]["fv_continuous"] or 0) - (u[p]["fv_continuous"] or 0)))[:10]
        for p in top:
            r = m[p]
            out.append(f"| {r.get('name', p)} | {r['age']} | {r.get('bucket')} | {u[p]['fv']} | {r['fv']} | "
                       f"{u[p]['fv_continuous'] or 0:.1f} | {r['fv_continuous'] or 0:.1f} | "
                       f"{(r['fv_continuous'] or 0) - (u[p]['fv_continuous'] or 0):+.1f} |")
        out.append("")
    Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)


if __name__ == "__main__":
    main()
