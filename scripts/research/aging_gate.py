#!/usr/bin/env python3
"""The aging prototype's report and pre-declared rule (report only; finalization STATUS 3nn Step 2).

Reads evaluated copies only (``mode=ro`` through ``evaluation_store``): the golden arms ``--golden H C A`` (tags under
``data/baselines``) and the as-of arms ``--asof H C A`` (run dirs under ``data/baselines/scorecard``, scored by
``scorecard_score``'s established-player rows against the following season; the as-of copies carry the later fielding
and listed positions, STATUS §3a caveat). Arms: H = HEAD, C = the current tables applied from the current age, A = the
measured curves (relative).

Sections: the held-out next-season WAR R^2 and mean bias (actual - projected) by role (H, SP, RP) and age band at the
as-of date (< 24, 24-26, 27-29, 30-32, 33+); FV / fv_continuous changes; surplus totals (MLB = no FV grade, prospects =
graded) and the 20 largest movers A vs H; the named list; the top 20 arbitration-eligible players' next-season salary
on the stored path; mean team WAR (sum of the first projected season's WAR of each team's MLB-level players). The rule:
(a) |bias| shrinks for 27-29 and 30-32 in vMLB and PPL, hitters and SP; (b) R^2 not worse by more than .02 in any
league (vMLB, PPL), role and age band; (c) no band's bias crosses zero by more than its current magnitude; (d) FV
unchanged except where explained. eMLB is reported, not read.

    python3 scripts/research/aging_gate.py --golden golden-agH golden-agC golden-agA --asof agH agC agA --out F
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_score as ss  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
PRIMARY = ("vmlb", "ppl")
BANDS = (("< 24", 0, 23), ("24-26", 24, 26), ("27-29", 27, 29), ("30-32", 30, 32), ("33+", 33, 99))
ARMS = ("H", "C", "A")
MIN_READ = 15      # STATUS 3oo: cells with fewer players are reported, not read
NAMES = ("Konnor Griffin", "Chad Nance", "Rusty Davis", "Noel Rosner", "Joe Read", "Kevin Mead", "Victor Vallejos",
         "Jim Musser")


def _ro(p: Path) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def heldout(asof: dict[str, str]) -> tuple[list[str], dict[tuple[str, str, str, str], tuple[float, float, int]]]:
    """(lines, {(arm, league, role, band): (R^2, bias, n)})."""
    res: dict[tuple[str, str, str, str], tuple[float, float, int]] = {}
    for arm, run in asof.items():
        ss.NEW = run
        for lg, _ in LEAGUES:
            rows = ss.established_rows(ss.League(lg))
            for role in ("H", "SP", "RP"):
                for lab, lo, hi in BANDS + (("all", 0, 99),):
                    rr = [r for r in rows if r["role"] == role and r["age"] is not None and lo <= int(r["age"]) <= hi]
                    if len(rr) < 8:
                        res[(arm, lg, role, lab)] = (float("nan"), float("nan"), len(rr))
                        continue
                    pred = [float(r["new"]) for r in rr]
                    act = [float(r["actual"]) for r in rr]
                    res[(arm, lg, role, lab)] = (ss.r2(pred, act), st.mean(a - p for a, p in zip(act, pred)), len(rr))
    out = ["## Held out: established players' next-season WAR (as-of copies, scored on the following season)", "",
           "Cells: R^2 / mean bias (actual - projected), per arm H -> C -> A; n. As-of caveat (STATUS §3a): the as-of copies "
           "carry the later fielding and listed positions.", ""]
    for lg, label in LEAGUES:
        out += [f"### {label}", "", "| role | age band | n | R^2: H / C / A | bias: H / C / A |", "|---|---|---|---|---|"]
        for role in ("H", "SP", "RP"):
            for lab, _, _ in BANDS + (("all", 0, 99),):
                v = [res.get((a, lg, role, lab), (float("nan"), float("nan"), 0)) for a in ARMS]
                out.append(f"| {role} | {lab} | {v[0][2]} | " + " / ".join(ss.f(x[0], 3) for x in v) + " | "
                           + " / ".join(("-" if x[1] != x[1] else f"{x[1]:+.2f}") for x in v) + " |")
        out.append("")
    return out, res


def rule(res: dict[tuple[str, str, str, str], tuple[float, float, int]], fv_ok: bool) -> list[str]:
    out = ["## Pre-declared rule (vMLB and PPL; arm A against H; cells with n < 15 reported, not read)", ""]
    a_ok, b_bad, c_bad = True, [], []
    for lg in PRIMARY:
        for role in ("H", "SP"):
            for lab in ("27-29", "30-32"):
                h, n = res[("H", lg, role, lab)], res[("A", lg, role, lab)]
                if h[2] < MIN_READ:
                    out.append(f"- (a) {lg} {role} {lab}: n {h[2]}, not read (|bias| {abs(h[1]):.2f} -> {abs(n[1]):.2f})"
                               if h[1] == h[1] else f"- (a) {lg} {role} {lab}: n {h[2]}, not read")
                    continue
                ok = h[1] == h[1] and n[1] == n[1] and abs(n[1]) < abs(h[1])
                a_ok = a_ok and ok
                out.append(f"- (a) {lg} {role} {lab}: |bias| {abs(h[1]):.2f} -> {abs(n[1]):.2f} {'shrinks' if ok else 'DOES NOT shrink'}")
        for role in ("H", "SP", "RP"):
            for lab, _, _ in BANDS + (("all", 0, 99),):
                h, n = res[("H", lg, role, lab)], res[("A", lg, role, lab)]
                if h[2] < MIN_READ:
                    continue
                if h[0] == h[0] and n[0] == n[0] and n[0] < h[0] - 0.02:
                    b_bad.append(f"{lg} {role} {lab} {h[0]:.3f} -> {n[0]:.3f}")
                if h[1] == h[1] and n[1] == n[1] and h[1] * n[1] < 0 and abs(n[1]) > abs(h[1]):
                    c_bad.append(f"{lg} {role} {lab} {h[1]:+.2f} -> {n[1]:+.2f}")
    out += ["", f"- (b) R^2 worse by more than .02: {', '.join(b_bad) if b_bad else 'none'}",
            f"- (c) bias crossing zero by more than its magnitude: {', '.join(c_bad) if c_bad else 'none'}",
            f"- (d) FV unchanged except where explained: {'yes' if fv_ok else 'see the FV section'}", "",
            f"**Rule: {'PASS' if a_ok and not b_bad and not c_bad and fv_ok else 'FAIL'}** "
            f"((a) {'pass' if a_ok else 'fail'}, (b) {'pass' if not b_bad else 'fail'}, (c) {'pass' if not c_bad else 'fail'}, "
            f"(d) {'pass' if fv_ok else 'check'}).", ""]
    return out


def golden(tags: dict[str, str]) -> tuple[list[str], bool]:
    out: list[str] = []
    fv_ok = True
    for lg, label in LEAGUES:
        conns = {a: _ro(BASE / t / lg / "league.db") for a, t in tags.items()}
        recs = {a: {int(r["player_id"]): r for r in store.evaluation_records(c)} for a, c in conns.items()}
        names = {int(r[0]): r[1] for r in conns["H"].execute("SELECT player_id, name FROM players")}
        team = {int(r[0]): r[1] for r in conns["H"].execute("SELECT player_id, team_id FROM players")}
        H, A = recs["H"], recs["A"]
        fv_ch = [p for p in H if p in A and ((H[p]["fv"] != A[p]["fv"]) or
                 abs(float(H[p]["fv_continuous"] or 0) - float(A[p]["fv_continuous"] or 0)) > 1e-6)]
        if lg in PRIMARY and fv_ch:
            fv_ok = False
        out += [f"## {label}", "", f"FV or fv_continuous changed (A vs H): {len(fv_ch)} of {len(H)}"
                + (": " + ", ".join(f"{names.get(p)} {H[p]['fv_continuous']} -> {A[p]['fv_continuous']}" for p in fv_ch[:10])
                   if fv_ch else "") + ".", ""]
        # surplus totals
        out += ["| group | H | C | A | A - H |", "|---|---|---|---|---|"]
        for grp, sel in (("MLB (no FV grade, level MLB)", lambda r: r["fv"] is None and r["level"] == "MLB"),
                         ("prospects (graded)", lambda r: r["fv"] is not None)):
            tot = {a: sum(float(r["surplus"] or 0) for r in recs[a].values() if sel(r)) / 1e6 for a in ARMS}
            out.append(f"| surplus, {grp} ($M) | {tot['H']:,.1f} | {tot['C']:,.1f} | {tot['A']:,.1f} | {tot['A'] - tot['H']:+,.1f} |")
        # team WAR
        tw: dict[str, dict[Any, float]] = {a: defaultdict(float) for a in ARMS}
        for a in ARMS:
            for p, r in recs[a].items():
                if r["level"] != "MLB" or team.get(p) in (None, 0):
                    continue
                path = store.get_path(conns[a], p)
                if path:
                    tw[a][team[p]] += float(path[0].war)
        tm = {a: (st.mean(tw[a].values()) if tw[a] else float("nan")) for a in ARMS}
        out.append(f"| mean team WAR (first projected season, MLB-level players) | {tm['H']:.1f} | {tm['C']:.1f} | "
                   f"{tm['A']:.1f} | {tm['A'] - tm['H']:+.1f} |")
        out.append("")
        # movers
        for grp, sel in (("MLB", lambda r: r["fv"] is None and r["level"] == "MLB"), ("prospects", lambda r: r["fv"] is not None)):
            mv = sorted(((float(A[p]["surplus"] or 0) - float(H[p]["surplus"] or 0), p) for p in H
                         if p in A and sel(H[p])), key=lambda x: -abs(x[0]))[:20]
            out += [f"20 largest surplus moves, {grp} (A - H, $M):", "", "| player | bucket | age | surplus H -> C -> A |",
                    "|---|---|---|---|"]
            for d, p in mv:
                out.append(f"| {names.get(p)} | {H[p]['bucket']} | {H[p]['age']} | "
                           + " -> ".join(f"{float(recs[a][p]['surplus'] or 0) / 1e6:,.1f}" for a in ARMS) + " |")
            out.append("")
        # named list
        nm = [(n, p) for p, n in names.items() if n in NAMES and p in H]
        if nm:
            out += ["Named players (fv_continuous / peak_war / surplus $M, H -> A):", "", "| player | H | A |", "|---|---|---|"]
            for n, p in sorted(nm):
                out.append(f"| {n} | {H[p]['fv_continuous']} / {H[p]['peak_war']} / {float(H[p]['surplus'] or 0) / 1e6:,.1f} | "
                           f"{A[p]['fv_continuous']} / {A[p]['peak_war']} / {float(A[p]['surplus'] or 0) / 1e6:,.1f} |")
            out.append("")
        # arbitration
        arb = []
        n_diff = 0
        for p, r in H.items():
            if r["ctrl_type"] not in ("arb", "pre-arb") or p not in A:
                continue
            ph = store.get_path(conns["H"], p)
            pa = store.get_path(conns["A"], p)
            if not ph or not pa:
                continue
            sh, sa = [float(y.salary) for y in ph], [float(y.salary) for y in pa]
            if [round(x) for x in sh] != [round(x) for x in sa]:
                n_diff += 1
            arb.append((max(sh), p, max(sa), sum(sh), sum(sa)))
        arb.sort(reverse=True)
        out += [f"Arbitration: pre-arbitration and arbitration paths with any projected salary differing (H vs A): {n_diff} of "
                f"{len(arb)}. Top 20 by the largest projected award (H -> A; control-period salary total H -> A, $M):", "",
                "| player | largest award | salary total |", "|---|---|---|"]
        for s0, p, s1, t0, t1 in arb[:20]:
            out.append(f"| {names.get(p)} | {s0 / 1e6:.2f} -> {s1 / 1e6:.2f} | {t0 / 1e6:.2f} -> {t1 / 1e6:.2f} |")
        out.append("")
    return out, fv_ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--golden", nargs=3, required=True)
    ap.add_argument("--asof", nargs=3, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    g, fv_ok = golden(dict(zip(ARMS, a.golden)))
    h, res = heldout(dict(zip(ARMS, a.asof)))
    txt = [f"# Aging prototype: H = {a.golden[0]} / {a.asof[0]}, C = {a.golden[1]} / {a.asof[1]}, "
           f"A = {a.golden[2]} / {a.asof[2]}", ""] + rule(res, fv_ok) + h + g
    a.out.write_text("\n".join(txt) + "\n")
    print(a.out, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
