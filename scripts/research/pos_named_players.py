#!/usr/bin/env python3
"""Named before / after for a positional change (report only; reads ``pos_prototype_dump.py`` dumps and the copies' players table).

* one organization's top 10 hitting prospects (``--league`` / ``--org``) plus named players (``--pid``);
* top 15 catchers per league (prospects by FV, MLB by peak_war) and the top 10 risers in composite among 1B / COF / DH-listed hitters;
* catchers' FV 50+ / 55+ counts and share of the top 100 hitter prospects.

Prospect rank = position in ``evaluation_store.prospect_rank_key`` order among all graded prospects (hitters and pitchers) of the league.

    python3 scripts/research/pos_named_players.py --dumps DIR --before golden-i5 --after golden-pos-T --league vmlb --org 57 --pid 70002 63464 --out F
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.db import ORG_ID_SQL  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
COLS = ("composite", "ceiling", "fv", "fv_continuous", "peak_war", "surplus")


def ranks(tag: str, lg: str) -> dict[int, int]:
    conn = sqlite3.connect(f"file:{eb.BASE / tag / lg / 'league.db'}?mode=ro", uri=True)
    rows = [r for r in store.evaluation_records(conn) if r["fv"] is not None]
    conn.close()
    rows.sort(key=lambda r: store.prospect_rank_key(r["fv_continuous"], r["peak_war"]))
    return {int(r["player_id"]): i + 1 for i, r in enumerate(rows)}


def fmt(p: dict[str, Any], q: dict[str, Any], k: str) -> str:
    a, b = p.get(k), q.get(k)
    if k == "surplus":
        a, b = (a / 1e6 if a is not None else None), (b / 1e6 if b is not None else None)
    f = "{:.0f}" if k in ("composite", "ceiling", "fv") else ("{:.1f}" if k in ("surplus", "fv_continuous") else "{:.2f}")
    return f"{f.format(a) if a is not None else '-'} -> {f.format(b) if b is not None else '-'}"


def row(name: str, pid: str, P0: dict[str, Any], P1: dict[str, Any], r0: dict[int, int], r1: dict[int, int]) -> str:
    p, q = P0[pid], P1.get(pid, {})
    flag = "!" if p.get("fv") is not None and q.get("fv") is not None and abs(q["fv"] - p["fv"]) >= 5 else ""
    return (f"| {name} | {p['bucket']} | {p['age']} | {p['level']} | " + " | ".join(fmt(p, q, k) for k in COLS)
            + f" | {r0.get(int(pid), '-')} -> {r1.get(int(pid), '-')} | {flag} |")


HEAD = "| player | bucket | age | level | composite | ceiling | FV | fv_continuous | peak_war | surplus $M | prospect rank | tier |\n|---|---|---|---|---|---|---|---|---|---|---|---|"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dumps", required=True)
    ap.add_argument("--before", default="golden-i5")
    ap.add_argument("--after", default="golden-pos-T")
    ap.add_argument("--league", default="vmlb")
    ap.add_argument("--org", type=int, default=None)
    ap.add_argument("--pid", type=int, nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# Named before / after, {a.before} -> {a.after} (report only)\n", "Definitions in the header of `pos_named_players.py`. ! = FV moves by a tier (5) or more.\n"]
    D = {(t, lg): json.loads((Path(a.dumps) / f"{t}_{lg}.json").read_text())["players"] for t in (a.before, a.after) for lg in LEAGUES}
    R = {(t, lg): ranks(t, lg) for t in (a.before, a.after) for lg in LEAGUES}
    if a.org is not None:
        lg = a.league
        conn = sqlite3.connect(f"file:{eb.BASE / a.before / lg / 'league.db'}?mode=ro", uri=True)
        org = {int(r[0]) for r in conn.execute(f"SELECT p.player_id FROM players p WHERE {ORG_ID_SQL} = ?", (a.org,))}
        conn.close()
        P0, P1 = D[(a.before, lg)], D[(a.after, lg)]
        mine = sorted([pid for pid, p in P0.items() if int(pid) in org and p["fv"] is not None], key=lambda pid: R[(a.before, lg)].get(int(pid), 99999))[:10]
        out.append(f"## {lg}, organization {a.org}: top 10 hitting prospects (by {a.before} rank) and named players\n")
        out.append(HEAD)
        for pid in mine + [str(x) for x in a.pid if str(x) not in mine and str(x) in P0]:
            out.append(row(P0[pid]["name"], pid, P0, P1, R[(a.before, lg)], R[(a.after, lg)]))
    for lg in LEAGUES:
        P0, P1 = D[(a.before, lg)], D[(a.after, lg)]
        cs = [(pid, p) for pid, p in P0.items() if p["bucket"] == "C"]
        pros = sorted([x for x in cs if x[1]["fv"] is not None], key=lambda x: -(x[1]["fv_continuous"] or 0))[:15]
        mlb = sorted([x for x in cs if x[1]["fv"] is None and str(x[1]["level"]) == "MLB"], key=lambda x: -(x[1]["peak_war"] or -9))[:15]
        for lab, sel in (("catcher prospects (by FV)", pros), ("MLB catchers (by peak_war)", mlb)):
            out.append(f"\n## {lg}: top 15 {lab}\n")
            out.append(HEAD)
            out += [row(p["name"], pid, P0, P1, R[(a.before, lg)], R[(a.after, lg)]) for pid, p in sel]
        risers = [(pid, p) for pid, p in P0.items() if (p["bucket"] in ("1B", "COF") or p["pos"] == 10) and p.get("composite") is not None
                  and P1.get(pid, {}).get("composite") is not None]
        risers.sort(key=lambda x: -(P1[x[0]]["composite"] - x[1]["composite"] + 0.001 * (x[1]["peak_war"] or 0)))
        out.append(f"\n## {lg}: top 10 composite risers among 1B / COF / DH-listed hitters\n")
        out.append(HEAD)
        out += [row(p["name"] + (" (DH)" if p["pos"] == 10 else ""), pid, P0, P1, R[(a.before, lg)], R[(a.after, lg)]) for pid, p in risers[:10]]
    out.append("\n## Catchers league-wide\n")
    out.append("| league | catcher prospects FV 50+ | FV 55+ | catchers in the top 100 hitter prospects |\n|---|---|---|---|")
    for lg in LEAGUES:
        cells = []
        for t in (a.before, a.after):
            P = D[(t, lg)]
            c = [p for p in P.values() if p["bucket"] == "C" and p["fv"] is not None]
            top = sorted([p for p in P.values() if p["fv"] is not None], key=lambda p: -(p["fv_continuous"] or 0))[:100]
            cells.append((sum(1 for p in c if p["fv"] >= 50), sum(1 for p in c if p["fv"] >= 55), sum(1 for p in top if p["bucket"] == "C")))
        out.append(f"| {lg} | {cells[0][0]} -> {cells[1][0]} | {cells[0][1]} -> {cells[1][1]} | {cells[0][2]} -> {cells[1][2]} |")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
