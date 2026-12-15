#!/usr/bin/env python3
"""FV effect of a hitter development change by age band (report only; STATUS 3hh Step 1).

Reads two evaluated golden copies (``--head``, ``--new``; ``mode=ro``) through ``evaluation_store`` and writes ``--out``: per
league, hitter prospects (stat confidence < .5, age <= 25, FV graded, not SP / RP) present in both, by age band: n, mean
fv_continuous change, rounded FV changes and the 10 largest |fv_continuous| moves; then the age histogram of the 20
largest risers and fallers.

    python3 scripts/research/fv_age_bands.py --head golden-pos-H2 --new golden-hp5 --out F
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.data import evaluation_store as store  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
BANDS = ((15, 18), (19, 20), (21, 22), (23, 25))


def _recs(tag: str, lg: str) -> dict[int, dict[str, Any]]:
    conn = sqlite3.connect(f"file:{BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    out = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    conn.close()
    return out


def _hit(r: dict[str, Any]) -> bool:
    return r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25 and r["bucket"] not in ("SP", "RP")


def _fc(r: dict[str, Any]) -> float:
    return float(r["fv_continuous"] or 0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--head", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# FV effect by age band: {a.head} -> {a.new} (hitter prospects; report only)", ""]
    for lg, label in LEAGUES:
        h, n = _recs(a.head, lg), _recs(a.new, lg)
        ids = [p for p, r in n.items() if _hit(r) and p in h and h[p]["fv"] is not None]
        out += [f"## {label}", "", "| ages | n | mean fv_continuous HEAD -> new | mean change | rounded FV up / down |",
                "|---|---|---|---|---|"]
        for lo, hi in BANDS:
            s = [p for p in ids if lo <= (n[p]["age"] or 0) <= hi]
            if not s:
                continue
            mh, mn = st.mean(_fc(h[p]) for p in s), st.mean(_fc(n[p]) for p in s)
            up = sum(1 for p in s if n[p]["fv"] > h[p]["fv"])
            dn = sum(1 for p in s if n[p]["fv"] < h[p]["fv"])
            out.append(f"| {lo}-{hi} | {len(s)} | {mh:.2f} -> {mn:.2f} | {mn - mh:+.2f} | {up} / {dn} |")
        for lo, hi in BANDS:
            s = [p for p in ids if lo <= (n[p]["age"] or 0) <= hi]
            if not s:
                continue
            out += ["", f"10 largest moves, ages {lo}-{hi}:", "",
                    "| player | age | pos | lvl | current / potential | FV HEAD -> new | fv_continuous | change |",
                    "|---|---|---|---|---|---|---|---|"]
            for p in sorted(s, key=lambda p: -abs(_fc(n[p]) - _fc(h[p])))[:10]:
                r = n[p]
                out.append(f"| {r['name']} | {r['age']} | {r['bucket']} | {r['level']} | {r['composite']} / {r['ceiling']} | "
                           f"{h[p]['fv']} -> {r['fv']} | {_fc(h[p]):.1f} -> {_fc(r):.1f} | {_fc(r) - _fc(h[p]):+.1f} |")
        mv = sorted(ids, key=lambda p: _fc(n[p]) - _fc(h[p]))
        up = Counter(n[p]["age"] for p in mv[-20:])
        dn = Counter(n[p]["age"] for p in mv[:20])
        out += ["", "| 20 largest risers by age | 20 largest fallers by age |", "|---|---|",
                "| " + ", ".join(f"{k}: {v}" for k, v in sorted(up.items())) + " | "
                + ", ".join(f"{k}: {v}" for k, v in sorted(dn.items())) + " |", ""]
    Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
