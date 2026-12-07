#!/usr/bin/env python3
"""Positional prototype report: a baseline against prototype arms (default golden-i5, T, F, TF; Step 4; report only, reads the dumps of ``pos_prototype_dump.py``).

Error and calibration use the chain WAR at current ratings (tool-only facet runs of each arm's own engine run -> that arm's runs -> WAR
anchor -> saturate_war) against realized WAR of each hitter-season (300+ PA, t-2..t). Season t-2 is outside calibrate's windows (the
anchor is fitted on t, the fielding curves on t-1..t); the positional table was measured on t-2..t of vMLB and PPL, so t-2 is held
out of the per-league calibration but not of the table. Error metric: MAE and P50 pinball (MAE / 2) as in Reports B and D.

    python3 scripts/research/pos_prototype_report.py --dumps DIR --out F
"""
from __future__ import annotations

import argparse
import json
import math
import statistics as st
from pathlib import Path
from typing import Any

ARMS = ("golden-i5", "golden-pos-T", "golden-pos-F", "golden-pos-TF")
SHORT = {"golden-i5": "i5", "golden-pos-T": "T", "golden-pos-F": "F", "golden-pos-TF": "TF"}
LEAGUES = ("vmlb", "ppl", "emlb")
BUCKETS = ("C", "SS", "2B", "3B", "CF", "COF", "1B")
BANDS = ((-99, 1.0, "< 1"), (1.0, 2.0, "1-2"), (2.0, 3.0, "2-3"), (3.0, 4.0, "3-4"), (4.0, 99, ">= 4"))
PER600 = False      # --per600: realized WAR per 600 PA (the chain's basis) instead of season WAR
PBANDS = ((-99, 1.5, "< 1.5"), (1.5, 3.0, "1.5-3"), (3.0, 99, ">= 3"), (-99, 99, "all"))


def se(x: list[float]) -> float:
    return st.pstdev(x) / math.sqrt(len(x)) if len(x) > 1 else float("nan")


def rows(d: dict[str, Any], season: int | None = None) -> list[dict[str, Any]]:
    out = []
    for pid, y, war, pa in d["seasons"]:
        p = d["players"].get(str(pid))
        if p is None or "chain" not in p or p["bucket"] not in BUCKETS or (season is not None and y != season):
            continue
        out.append({"pid": pid, "b": p["bucket"], "war": war * 600.0 / pa if PER600 else war, "chain": p["chain"]})
    return out


def gap(rs: list[dict[str, Any]], lo: float, hi: float) -> tuple[int, float, float]:
    d = [r["war"] - r["chain"] for r in rs if lo <= r["chain"] < hi]
    return (len(d), st.mean(d), se(d)) if len(d) >= 5 else (len(d), float("nan"), float("nan"))


def main() -> None:
    global ARMS, PER600
    ap = argparse.ArgumentParser()
    ap.add_argument("--dumps", required=True)
    ap.add_argument("--gate", default=None, help="directory with star_gate_<tag>.md files")
    ap.add_argument("--out", required=True)
    ap.add_argument("--arms", nargs="+", default=list(ARMS), help="dump tags, the first is the baseline")
    ap.add_argument("--per600", action="store_true", help="score against realized WAR per 600 PA (the chain's basis)")
    ap.add_argument("--fld-arm", default="golden-pos-F", help="arm for the fielding-run movers (section 8)")
    ap.add_argument("--dh-arm", default="golden-pos-TF", help="arm for the DH-listed moves (section 7)")
    a = ap.parse_args()
    ARMS = tuple(a.arms)
    PER600 = a.per600
    for x in ARMS:
        SHORT.setdefault(x, x.replace("golden-pos-", "").replace("golden-", ""))
    D = {(arm, lg): json.loads((Path(a.dumps) / f"{arm}_{lg}.json").read_text()) for arm in ARMS for lg in LEAGUES}
    out = ["# Positional prototype: " + " vs ".join(SHORT[x] for x in ARMS) + (" (realized WAR per 600 PA)" if PER600 else " (realized season WAR)") + " (report only)\n", "Definitions in the header of `pos_prototype_report.py`.\n"]
    verdict: dict[tuple[str, str], dict[str, Any]] = {}

    out.append("## 1. Population error (chain WAR vs realized WAR, hitter-seasons 300+ PA)\n")
    out.append("| league | season | n | " + " | ".join(f"MAE {SHORT[x]}" for x in ARMS) + " | " + " | ".join(f"pinball {SHORT[x]}" for x in ARMS) + " |\n|---|---|---|" + "---|" * (2 * len(ARMS)))
    for lg in LEAGUES:
        t = D[(ARMS[0], lg)]["t"]
        for season, lab in ((t - 2, f"{t - 2} (held out of calibrate)"), (None, f"{t - 2}-{t}")):
            maes = {}
            n = 0
            for arm in ARMS:
                rs = rows(D[(arm, lg)], season)
                n = len(rs)
                maes[arm] = st.mean(abs(r["war"] - r["chain"]) for r in rs)
            out.append(f"| {lg} | {lab} | {n} | " + " | ".join(f"{maes[x]:.3f}" for x in ARMS) + " | " + " | ".join(f"{maes[x] / 2:.3f}" for x in ARMS) + " |")
            if season is not None:
                for arm in ARMS:
                    verdict.setdefault((arm, lg), {})["mae"] = maes[arm]

    out.append("\nWhole-population slope of realized season WAR on the chain WAR (OLS, seasons t-2..t; 1.0 = calibrated spread; reported, not tuned):\n")
    out.append("| league | " + " | ".join(f"{SHORT[x]} slope (se)" for x in ARMS) + " |\n|---|" + "---|" * len(ARMS))
    for lg in LEAGUES:
        cells = []
        for arm in ARMS:
            rs = rows(D[(arm, lg)])
            xs, ys = [r["chain"] for r in rs], [r["war"] for r in rs]
            mx, my = st.mean(xs), st.mean(ys)
            sxx = sum((x - mx) ** 2 for x in xs)
            b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
            res = sum((y - my - b * (x - mx)) ** 2 for x, y in zip(xs, ys))
            cells.append(f"{b:.2f} ({math.sqrt(res / (len(xs) - 2) / sxx):.2f})")
        out.append(f"| {lg} | " + " | ".join(cells) + " |")

    out.append("\n## 2. All-hitter band calibration (realized - chain, bands on each arm's own chain; seasons t-2..t)\n")
    out.append("| league | band | " + " | ".join(f"{SHORT[x]} (n)" for x in ARMS) + " |\n|---|---|" + "---|" * len(ARMS))
    for lg in LEAGUES:
        base = {b[2]: gap(rows(D[(ARMS[0], lg)]), b[0], b[1]) for b in BANDS}
        for lo, hi, lab in BANDS:
            cells = []
            for arm in ARMS:
                n, m, s = gap(rows(D[(arm, lg)]), lo, hi)
                cells.append(f"{m:+.2f} ({n})")
                if arm != ARMS[0] and not math.isnan(m) and not math.isnan(base[lab][1]):
                    v = verdict.setdefault((arm, lg), {})
                    v["band_worst"] = max(v.get("band_worst", -9.0), abs(m) - abs(base[lab][1]))
            out.append(f"| {lg} | {lab} | " + " | ".join(cells) + " |")

    out.append("\n## 3. Per-position band calibration (realized - chain; se; seasons t-2..t)\n")
    out.append("| league | position | band | " + " | ".join(f"{SHORT[x]} gap (se), n" for x in ARMS) + " |\n|---|---|---|" + "---|" * len(ARMS))
    for lg in LEAGUES:
        for b in BUCKETS:
            for lo, hi, lab in PBANDS:
                cells = []
                g0 = gap([r for r in rows(D[(ARMS[0], lg)]) if r["b"] == b], lo, hi)
                for arm in ARMS:
                    n, m, s = gap([r for r in rows(D[(arm, lg)]) if r["b"] == b], lo, hi)
                    cells.append(f"{m:+.2f} ({s:.2f}), {n}" if not math.isnan(m) else f"- ({n})")
                    if arm != ARMS[0] and not math.isnan(m) and not math.isnan(g0[1]):
                        v = verdict.setdefault((arm, lg), {})
                        v["pos_worst"] = max(v.get("pos_worst", -9.0), abs(m) - abs(g0[1]))
                        if lab == "all":
                            v.setdefault("all_gap", {})[b] = (g0[1], m)
                out.append(f"| {lg} | {b} | {lab} | " + " | ".join(cells) + " |")

    out.append("\n## 4. Anchor\n")
    out.append("| league | arm | runs per win | replacement runs | sat_mid | sat_top |\n|---|---|---|---|---|---|")
    for lg in LEAGUES:
        for arm in ARMS:
            an = D[(arm, lg)]["anchor"]
            out.append(f"| {lg} | {SHORT[arm]} | {an.get('runs_per_win')} | {an.get('replacement_runs')} | {an.get('sat_mid')} | {an.get('sat_top')} |")

    out.append("\n## 5. Per player, top 20 at C, SS, 1B, COF (prospects by baseline fv_continuous; MLB by baseline peak_war). Values in arm order; ! = FV moves by a tier (5) or more\n")
    flags: dict[str, int] = {}
    for lg in LEAGUES:
        P = {arm: D[(arm, lg)]["players"] for arm in ARMS}
        for b in ("C", "SS", "1B", "COF"):
            pool = [(pid, p) for pid, p in P[ARMS[0]].items() if p["bucket"] == b]
            pros = sorted([x for x in pool if x[1]["fv"] is not None], key=lambda x: -(x[1]["fv_continuous"] or 0))[:20]
            mlb = sorted([x for x in pool if x[1]["fv"] is None and str(x[1]["level"]) == "MLB"], key=lambda x: -(x[1]["peak_war"] or -9))[:20]
            for grp, sel in (("prospects", pros), ("MLB", mlb)):
                out.append(f"\n### {lg} {b} {grp}\n")
                out.append("| player | age | level | composite | ceiling | FV | peak_war | surplus $M | flag |\n|---|---|---|---|---|---|---|---|---|")
                for pid, p0 in sel:
                    vals = [P[arm].get(pid, {}) for arm in ARMS]

                    def f(k: str, fmt: str, m: float = 1.0) -> str:
                        return " / ".join((fmt.format(v[k] * m) if v.get(k) is not None else "-") for v in vals)
                    fvs = [v.get("fv") for v in vals]
                    flag = "!" if p0["fv"] is not None and any(x is not None and abs(x - p0["fv"]) >= 5 for x in fvs[1:]) else ""
                    if flag:
                        flags[lg] = flags.get(lg, 0) + 1
                    out.append(f"| {p0['name']} | {p0['age']} | {p0['level']} | {f('composite', '{:.0f}')} | {f('ceiling', '{:.0f}')} | {f('fv', '{:.0f}')} | "
                               f"{f('peak_war', '{:.2f}')} | {f('surplus', '{:.1f}', 1e-6)} | {flag} |")
    out.append("\nFV tier flags in these lists: " + ", ".join(f"{lg} {flags.get(lg, 0)}" for lg in LEAGUES) + ".\n")

    out.append("\n## 6. Distribution by position\n")
    out.append("| league | position | arm | composite mean / p90 | prospect FV mean / p90 | FV 50+ / 55+ / 60+ |\n|---|---|---|---|---|---|")
    for lg in LEAGUES:
        for b in BUCKETS:
            for arm in ARMS:
                P = [p for p in D[(arm, lg)]["players"].values() if p["bucket"] == b]
                comp = sorted(p["composite"] for p in P if p["composite"] is not None)
                fv = sorted(p["fv_continuous"] for p in P if p["fv"] is not None and p["fv_continuous"] is not None)
                cnt = [sum(1 for p in P if p["fv"] is not None and p["fv"] >= k) for k in (50, 55, 60)]
                out.append(f"| {lg} | {b} | {SHORT[arm]} | {st.mean(comp):.1f} / {comp[int(0.9 * (len(comp) - 1))]:.0f} | "
                           + (f"{st.mean(fv):.1f} / {fv[int(0.9 * (len(fv) - 1))]:.1f}" if fv else "-") + f" | {' / '.join(map(str, cnt))} |")
    out.append("\nTop-100 hitter prospects (fv_continuous) by position (pitchers are unchanged by construction and not in the dump):\n")
    out.append("| league | arm | " + " | ".join(BUCKETS) + " |\n|---|---|" + "---|" * len(BUCKETS))
    for lg in LEAGUES:
        for arm in ARMS:
            P = [p for p in D[(arm, lg)]["players"].values() if p["fv"] is not None]
            top = sorted(P, key=lambda p: -(p["fv_continuous"] or 0))[:100]
            out.append(f"| {lg} | {SHORT[arm]} | " + " | ".join(str(sum(1 for p in top if p["bucket"] == b)) for b in BUCKETS) + " |")

    out.append("\n## 7. DH-listed players (players.pos = 10; the evaluation buckets them as 1B): top 10 by composite change in the --dh-arm\n")
    for lg in LEAGUES:
        P0, P1 = D[(ARMS[0], lg)]["players"], D[(a.dh_arm, lg)]["players"]
        dh = [(pid, p) for pid, p in P0.items() if p["pos"] == 10 and pid in P1 and p["composite"] is not None and P1[pid]["composite"] is not None]
        dh.sort(key=lambda x: -abs(P1[x[0]]["composite"] - x[1]["composite"]))
        out.append(f"\n{lg}: {len(dh)} DH-listed hitters.\n")
        out.append("| player | bucket | composite i5 -> TF | FV i5 -> TF | peak_war i5 -> TF |\n|---|---|---|---|---|")
        for pid, p in dh[:10]:
            q = P1[pid]
            out.append(f"| {p['name']} | {p['bucket']} | {p['composite']:.0f} -> {q['composite']:.0f} | {p['fv']} -> {q['fv']} | {p['peak_war']:.2f} -> {q['peak_war']:.2f} |")

    out.append("\n## 8. Top 10 per league by fielding-run change in the --fld-arm (tool-only fielding runs, baseline -> arm)\n")
    for lg in LEAGUES:
        P0, P1 = D[(ARMS[0], lg)]["players"], D[(a.fld_arm, lg)]["players"]
        ch = [(pid, p) for pid, p in P0.items() if "fld" in p and pid in P1 and "fld" in P1[pid]]
        for direction, key in (("gains", lambda x: -(P1[x[0]]["fld"] - x[1]["fld"])), ("losses", lambda x: (P1[x[0]]["fld"] - x[1]["fld"]))):
            out.append(f"\n{lg} {direction}:\n")
            out.append("| player | bucket | age | level | fielding runs i5 -> F | composite i5 -> F | FV i5 -> F |\n|---|---|---|---|---|---|---|")
            for pid, p in sorted(ch, key=key)[:10]:
                q = P1[pid]
                out.append(f"| {p['name']} | {p['bucket']} | {p['age']} | {p['level']} | {p['fld']:+.1f} -> {q['fld']:+.1f} | {p['composite']:.0f} -> {q['composite']:.0f} | {p['fv']} -> {q['fv']} |")

    if a.gate:
        out.append("\n## 9. Star gate (definition (ii), no filter, horizon-matched ratio vs T(3) / T(4) / T(5))\n")
        out.append("| league | type | " + " | ".join(SHORT[x] for x in ARMS) + " |\n|---|---|" + "---|" * len(ARMS))
        cells: dict[tuple[str, str, str], str] = {}
        for arm in ARMS:
            gp = Path(a.gate) / f"star_gate_{arm}.md"
            txt = gp.read_text().splitlines() if gp.exists() else []
            lg = typ = ""
            for line in txt:
                if line.startswith("### "):
                    lg, typ = line[4:].split()[0], line[4:].split()[1]
                if line.startswith("| (ii) 3-season mean") and "| none |" in line:
                    cells[(lg, typ, arm)] = line.rstrip(" |").split("|")[-1].strip()
        for lg in LEAGUES:
            for typ in ("hitters", "starters"):
                out.append(f"| {lg} | {typ} | " + " | ".join(cells.get((lg, typ, arm), "-") for arm in ARMS) + " |")

    out.append("\n## Rule inputs (each arm against the baseline)\n")
    out.append("| arm | league | MAE held-out i5 -> arm | worst all-hitter band |gap| change | worst position band |gap| change | |gap| all: C / 1B / COF (i5 -> arm) |\n|---|---|---|---|---|---|")
    for arm in ARMS[1:]:
        for lg in LEAGUES:
            v = verdict[(arm, lg)]
            ag = v.get("all_gap", {})
            out.append(f"| {SHORT[arm]} | {lg} | {verdict[(ARMS[0], lg)]['mae']:.3f} -> {v['mae']:.3f} | {v.get('band_worst', float('nan')):+.2f} | {v.get('pos_worst', float('nan')):+.2f} | "
                       + " / ".join(f"{abs(ag[b][0]):.2f} -> {abs(ag[b][1]):.2f}" if b in ag else "-" for b in ("C", "1B", "COF")) + " |")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
