#!/usr/bin/env python3
"""23+ row match by age of year, and the "If it works" definition (report only; STATUS 3gg Steps 1-2).

Reads three evaluated golden copies through ``evaluation_store`` (``mode=ro``): ``--head`` (model branch), ``--before``
(row engine with the match by start age) and ``--after`` (match by age of year, If it works on P75 floored at FV), and
writes ``--out``:

1. Step 1: hitter prospects aged 19-22 (stat confidence < .5, FV graded), ``--before`` -> ``--after``: n, mean
   fv_continuous change, the 10 largest moves per league; and the age histogram of the 20 largest fv_continuous risers and
   fallers of all hitter prospects (HEAD -> before, HEAD -> after).
2. Step 2: per league and type (hitter / pitcher prospects with a stored If it works), the share where the floor binds
   (If it works == fv_continuous), the mean If it works - fv_continuous by FV tier (before and after), the count of rows
   where If it works < fv_continuous, and the named players.

    python3 scripts/research/iiw_age_report.py --head golden-pos-H2 --before golden-hp3 --after golden-hp4a --out F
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
NAMES = ("Chad Nance", "Rusty Davis", "Noel Rosner", "Joe Read", "Kevin Mead", "Victor Vallejos", "Jim Musser",
         "Bryce Curry", "Bobby Teeple")
TIERS = ((None, 40), (40, 45), (45, 50), (50, 55), (55, 60), (60, None))


def _recs(tag: str, lg: str) -> dict[int, dict[str, Any]]:
    conn = sqlite3.connect(f"file:{BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    out = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    conn.close()
    return out


def _prospect(r: dict[str, Any]) -> bool:
    return r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25


def _hit(r: dict[str, Any]) -> bool:
    return _prospect(r) and r["bucket"] not in ("SP", "RP")


def _fc(r: dict[str, Any]) -> float:
    return float(r["fv_continuous"] or 0)


def step1(lg: str, label: str, h: dict[int, Any], b: dict[int, Any], a: dict[int, Any], out: list[str]) -> None:
    ids = [p for p, r in a.items() if _hit(r) and 19 <= (r["age"] or 0) <= 22 and p in b and b[p]["fv"] is not None]
    out += [f"### {label}", ""]
    if ids:
        d = [_fc(a[p]) - _fc(b[p]) for p in ids]
        ch = sum(1 for p in ids if a[p]["fv"] != b[p]["fv"])
        out.append("| age | n | mean fv_continuous before -> after | mean change |\n|---|---|---|---|")
        for age in (19, 20, 21, 22, None):
            s = [p for p in ids if age is None or a[p]["age"] == age]
            if s:
                mb, ma = st.mean(_fc(b[p]) for p in s), st.mean(_fc(a[p]) for p in s)
                out.append(f"| {age or 'all'} | {len(s)} | {mb:.2f} -> {ma:.2f} | {ma - mb:+.2f} |")
        out += ["", f"Rounded FV changes: {ch} of {len(ids)}; mean |change| {st.mean(abs(x) for x in d):.2f}.", "",
                "| player | age | pos | lvl | current / potential | FV before -> after | fv_continuous | change |",
                "|---|---|---|---|---|---|---|---|"]
        for p in sorted(ids, key=lambda p: -abs(_fc(a[p]) - _fc(b[p])))[:10]:
            r = a[p]
            out.append(f"| {r['name']} | {r['age']} | {r['bucket']} | {r['level']} | {r['composite']} / {r['ceiling']} | "
                       f"{b[p]['fv']} -> {r['fv']} | {_fc(b[p]):.1f} -> {_fc(r):.1f} | {_fc(r) - _fc(b[p]):+.1f} |")
    out += ["", "Age histogram of the 20 largest fv_continuous risers / fallers of hitter prospects vs HEAD:", "",
            "| comparison | 20 largest risers by age | 20 largest fallers by age |", "|---|---|---|"]
    for tag, x in (("HEAD -> before", b), ("HEAD -> after", a)):
        com = [p for p, r in x.items() if _hit(r) and p in h and h[p]["fv"] is not None]
        mv = sorted(com, key=lambda p: _fc(x[p]) - _fc(h[p]))
        up = Counter(x[p]["age"] for p in mv[-20:])
        dn = Counter(x[p]["age"] for p in mv[:20])
        out.append(f"| {tag} | " + ", ".join(f"{k}: {v}" for k, v in sorted(up.items())) + " | "
                   + ", ".join(f"{k}: {v}" for k, v in sorted(dn.items())) + " |")
    out.append("")


def step2(lg: str, label: str, b: dict[int, Any], a: dict[int, Any], out: list[str]) -> dict[str, Any]:
    res: dict[str, Any] = {}
    out += [f"### {label}", "",
            "| type | prospects with If it works | floor binds (If it works = FV) | FV 50+: n / floor binds | rows below FV before "
            "-> after |", "|---|---|---|---|---|"]
    for typ, pred in (("hitters", lambda r: r["bucket"] not in ("SP", "RP")), ("pitchers", lambda r: r["bucket"] in ("SP", "RP"))):
        s = [p for p, r in a.items() if _prospect(r) and pred(r) and r["fv_if_works"] is not None]
        if not s:
            continue
        binds = [p for p in s if abs(float(a[p]["fv_if_works"]) - round(_fc(a[p]), 2)) < 0.006]
        s50 = [p for p in s if a[p]["fv"] >= 50]
        b50 = [p for p in s50 if p in binds]
        below_b = sum(1 for p in s if p in b and b[p]["fv_if_works"] is not None and float(b[p]["fv_if_works"]) < _fc(b[p]) - 0.005)
        below_a = sum(1 for p in s if float(a[p]["fv_if_works"]) < _fc(a[p]) - 0.005)
        res[typ] = (len(s50), len(b50))
        out.append(f"| {typ} | {len(s)} | {len(binds)} ({100 * len(binds) / len(s):.0f}%) | {len(s50)} / {len(b50)} "
                   f"({100 * len(b50) / len(s50):.0f}%) | {below_b} -> {below_a} |" if s50 else
                   f"| {typ} | {len(s)} | {len(binds)} ({100 * len(binds) / len(s):.0f}%) | 0 / 0 | {below_b} -> {below_a} |")
    out += ["", "Mean If it works - fv_continuous by FV tier (fv_continuous), before (non-bust median) -> after (P75, floored):",
            "", "| type | tier | n | before | after |", "|---|---|---|---|---|"]
    for typ, pred in (("hitters", lambda r: r["bucket"] not in ("SP", "RP")), ("pitchers", lambda r: r["bucket"] in ("SP", "RP"))):
        for lo, hi in TIERS:
            s = [p for p, r in a.items() if _prospect(r) and pred(r) and r["fv_if_works"] is not None
                 and (lo is None or _fc(r) >= lo) and (hi is None or _fc(r) < hi)
                 and p in b and b[p]["fv_if_works"] is not None]
            if not s:
                continue
            gb = st.mean(float(b[p]["fv_if_works"]) - _fc(b[p]) for p in s)
            ga = st.mean(float(a[p]["fv_if_works"]) - _fc(a[p]) for p in s)
            tl = f"< {hi}" if lo is None else (f"{lo}+" if hi is None else f"{lo}-{hi}")
            out.append(f"| {typ} | {tl} | {len(s)} | {gb:+.2f} | {ga:+.2f} |")
    named = [p for p, r in a.items() if r["name"] in NAMES and r["fv_if_works"] is not None]
    if named:
        out += ["", "| player | pos | age | FV | fv_continuous | If it works before -> after | Star % | Bust % |",
                "|---|---|---|---|---|---|---|---|"]
        for p in named:
            r, o = a[p], b.get(p, {})
            out.append(f"| {r['name']} | {r['bucket']} | {r['age']} | {r['fv']} | {_fc(r):.1f} | "
                       f"{o.get('fv_if_works')} -> {r['fv_if_works']} | {r['star_pct']} | {r['bust_pct']} |")
    out.append("")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--head", required=True)
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    data = {lg: (_recs(a.head, lg), _recs(a.before, lg), _recs(a.after, lg)) for lg, _ in LEAGUES}
    out = [f"# Steps 1-2: {a.head} (HEAD), {a.before} (before), {a.after} (after)", "", "## Step 1: 23+ match by age of year", ""]
    for lg, label in LEAGUES:
        step1(lg, label, *data[lg], out)
    out += ["## Step 2: If it works", ""]
    for lg, label in LEAGUES:
        step2(lg, label, data[lg][1], data[lg][2], out)
    Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
