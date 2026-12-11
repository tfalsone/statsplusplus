#!/usr/bin/env python3
"""Base configuration vs a research arm: pitcher tier moves and FV 50+ drops (report only; STATUS 3hh Step 3).

Reads three evaluated golden copies through ``evaluation_store`` (``mode=ro``): ``--head`` (model branch), ``--base`` and
``--arm``, and writes ``--out``: per league, every pitcher prospect (stat confidence < .5, age <= 25, FV graded) whose
rounded FV moves by a full tier or more base -> arm (with fv_continuous, Star %, Bust %), the counts by direction, hitter
prospect moves base -> arm by age band, and the FV 50+ full-tier drops vs HEAD of hitters and pitchers in base and arm.

    python3 scripts/research/arm_compare.py --head golden-pos-H2 --base golden-hp5 --arm golden-hp5g --out F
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
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
BANDS = ((15, 18), (19, 20), (21, 22), (23, 25))


def _recs(tag: str, lg: str) -> dict[int, dict[str, Any]]:
    conn = sqlite3.connect(f"file:{BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    out = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    conn.close()
    return out


def _pros(r: dict[str, Any]) -> bool:
    return r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25


def _pit(r: dict[str, Any]) -> bool:
    return r["bucket"] in ("SP", "RP")


def _fc(r: dict[str, Any]) -> float:
    return float(r["fv_continuous"] or 0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--head", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# {a.base} (base) -> {a.arm} (arm), HEAD {a.head}; report only", ""]
    for lg, label in LEAGUES:
        h, b, m = _recs(a.head, lg), _recs(a.base, lg), _recs(a.arm, lg)
        out += [f"## {label}", ""]
        pits = [p for p, r in m.items() if _pros(r) and _pit(r) and p in b and b[p]["fv"] is not None]
        mv = [p for p in pits if abs(m[p]["fv"] - b[p]["fv"]) >= 5]
        up = sum(1 for p in mv if m[p]["fv"] > b[p]["fv"])
        d = [_fc(m[p]) - _fc(b[p]) for p in pits]
        out += [f"Pitcher prospects: {len(pits)}; mean fv_continuous change {st.mean(d) if d else 0:+.2f}; rounded FV moved a "
                f"full tier or more: {len(mv)} ({up} up, {len(mv) - up} down).", ""]
        if mv:
            out += ["| player | role | age | lvl | current / potential | FV base -> arm | fv_continuous | Star % | Bust % |",
                    "|---|---|---|---|---|---|---|---|---|"]
            for p in sorted(mv, key=lambda p: -abs(_fc(m[p]) - _fc(b[p]))):
                r, o = m[p], b[p]
                out.append(f"| {r['name']} | {r['bucket']} | {r['age']} | {r['level']} | {r['composite']} / {r['ceiling']} | "
                           f"{o['fv']} -> {r['fv']} | {_fc(o):.1f} -> {_fc(r):.1f} | {o['star_pct']} -> {r['star_pct']} | "
                           f"{o['bust_pct']} -> {r['bust_pct']} |")
            out.append("")
        hit = [p for p, r in m.items() if _pros(r) and not _pit(r) and p in b and b[p]["fv"] is not None]
        out += ["Hitter prospects base -> arm by age band:", "", "| ages | n | mean fv_continuous change | rounded FV up / down |",
                "|---|---|---|---|"]
        for lo, hi in BANDS:
            s = [p for p in hit if lo <= (m[p]["age"] or 0) <= hi]
            if s:
                out.append(f"| {lo}-{hi} | {len(s)} | {st.mean(_fc(m[p]) - _fc(b[p]) for p in s):+.2f} | "
                           f"{sum(1 for p in s if m[p]['fv'] > b[p]['fv'])} / {sum(1 for p in s if m[p]['fv'] < b[p]['fv'])} |")
        out += ["", "FV 50+ full-tier drops vs HEAD (HEAD FV 50+ prospects whose rounded FV falls 5+):", "",
                "| type | HEAD FV 50+ | base | arm |", "|---|---|---|---|"]
        for typ, pred in (("hitters", lambda r: not _pit(r)), ("pitchers", _pit)):
            fifty = [p for p, r in h.items() if _pros(r) and pred(r) and r["fv"] >= 50]
            db = sum(1 for p in fifty if p in b and b[p]["fv"] is not None and b[p]["fv"] <= h[p]["fv"] - 5)
            dm = sum(1 for p in fifty if p in m and m[p]["fv"] is not None and m[p]["fv"] <= h[p]["fv"] - 5)
            out.append(f"| {typ} | {len(fifty)} | {db} | {dm} |")
        out.append("")
    Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
