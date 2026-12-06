"""Gate report for a change to the saturation anchors (research only, read-only): evaluated copies before and after.

    python3 scripts/research/saturation_gate_report.py --before golden-topend --after golden-sat [--out FILE]

Per league: the anchors before and after; how many stored evaluations changed (by column, hitters and pitchers, prospects and
established) and by how much; the high-ceiling cohort (Star % >= 20 or ceiling >= 65); the ten biggest movers by FV (named) and the
named cases; hitter : pitcher prospect surplus at equal FV; FV >= 50 / 60 counts. The established-player and prospect scorecard
numbers come from ``scorecard_score.py`` on rebuilt as-of runs.
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")
PROSPECT = ("Draft", "HS", "College", "Rookie", "A-Short", "A", "AA", "AAA")
NAMES = ("Konnor Griffin", "Bryce Curry", "Chad Nance", "Mauricio Sampayo", "Mike French")
COLS = ("composite", "ceiling", "fv", "fv_continuous", "peak_war", "surplus", "tool_war", "bust_pct", "star_pct", "fv_if_works")


def load(tag: str, lg: str) -> tuple[dict[int, dict[str, Any]], Any]:
    d = eb.BASE / tag / lg
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    return {int(r["player_id"]): r for r in store.evaluation_records(conn)}, load_evaluation_context(d)


def m(x: list[float]) -> float:
    return sum(x) / len(x) if x else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    w = [f"# Saturation gate: {a.before} -> {a.after}\n"]
    for lg in LEAGUES:
        B, cb = load(a.before, lg)
        A, ca = load(a.after, lg)
        anc = lambda c: (c.run_space or {}).get("anchor") or {}  # noqa: E731
        sat = lambda c, r: ((c.tool_weights or {}).get("pitcher_run_space") or {}).get("sat", {}).get(r) or {}  # noqa: E731
        w.append(f"\n## {lg}\n")
        w.append("Anchors (bot / mid / top): hitters "
                 f"{anc(cb).get('sat_bot')} / {anc(cb).get('sat_mid')} / {anc(cb).get('sat_top')} -> "
                 f"{anc(ca).get('sat_bot')} / {anc(ca).get('sat_mid')} / {anc(ca).get('sat_top')}; "
                 + "; ".join(f"{r}: {sat(cb, r).get('sat_bot_shrunk')} / {sat(cb, r).get('sat_mid')} / {sat(cb, r).get('sat_top')} -> "
                             f"{sat(ca, r).get('sat_bot_shrunk')} / {sat(ca, r).get('sat_mid')} / {sat(ca, r).get('sat_top')}" for r in ("SP", "RP")) + "\n")
        common = sorted(set(A) & set(B))
        w.append(f"Rows: {len(B)} before, {len(A)} after, {len(common)} in both.\n")
        w.append("| group | n | " + " | ".join(f"{c} changed" for c in ("fv", "peak_war", "surplus", "composite", "ceiling")) + " | mean FV move | mean surplus move $M |")
        w.append("|---|---|---|---|---|---|---|---|---|")
        groups = {
            "hitters, prospects": lambda r: r["bucket"] not in ("SP", "RP") and r["level"] in PROSPECT,
            "hitters, MLB": lambda r: r["bucket"] not in ("SP", "RP") and r["level"] == "MLB",
            "pitchers, prospects": lambda r: r["bucket"] in ("SP", "RP") and r["level"] in PROSPECT,
            "pitchers, MLB": lambda r: r["bucket"] in ("SP", "RP") and r["level"] == "MLB",
        }
        for gname, f in groups.items():
            ids = [i for i in common if f(B[i])]
            ch = {c: sum(1 for i in ids if (B[i][c] or 0) != (A[i][c] or 0)) for c in ("fv", "peak_war", "surplus", "composite", "ceiling")}
            fvm = [(A[i]["fv_continuous"] or 0) - (B[i]["fv_continuous"] or 0) for i in ids if B[i]["fv_continuous"] is not None and A[i]["fv_continuous"] is not None]
            sm = [((A[i]["surplus"] or 0) - (B[i]["surplus"] or 0)) / 1e6 for i in ids]
            w.append(f"| {gname} | {len(ids)} | " + " | ".join(str(ch[c]) for c in ("fv", "peak_war", "surplus", "composite", "ceiling")) +
                     f" | {m(fvm):+.2f} | {m(sm):+.2f} |")
        # FV tier counts and moves by stored tier and Bust % band (prospects, by type)
        def tier(x: float) -> int:
            return int((x + 2.5) // 5 * 5)
        w.append("\nProspect tier counts before -> after (<= 30 | 35 | 40 | 45 | 50+ | 60+), and mean FV move by Bust % band (stored; < 10 | 10-30 | 30-50 | >= 50):\n")
        w.append("| type | <= 30 | 35 | 40 | 45 | 50+ | 60+ | Bust < 10 % | 10-30 | 30-50 | >= 50 % |")
        w.append("|---|---|---|---|---|---|---|---|---|---|")
        for typ, hit in (("hitters", True), ("pitchers", False)):
            ids = [i for i in common if B[i]["level"] in PROSPECT and (B[i]["bucket"] not in ("SP", "RP")) == hit
                   and B[i]["fv_continuous"] is not None and A[i]["fv_continuous"] is not None and (B[i]["stat_confidence"] or 0) < 0.5]
            tb = [tier(B[i]["fv_continuous"]) for i in ids]
            ta = [tier(A[i]["fv_continuous"]) for i in ids]
            cells = [f"{sum(1 for t in tb if lo <= t <= hi)} -> {sum(1 for t in ta if lo <= t <= hi)}" for lo, hi in ((0, 30), (35, 35), (40, 40), (45, 45), (50, 99), (60, 99))]
            for lo, hi in ((0, 10), (10, 30), (30, 50), (50, 101)):
                d = [A[i]["fv_continuous"] - B[i]["fv_continuous"] for i in ids if lo <= (B[i]["bust_pct"] or 0) < hi]
                cells.append(f"{m(d):+.2f} (n {len(d)})" if d else "-")
            w.append(f"| {typ} | " + " | ".join(cells) + " |")
        # size of the peak-WAR moves: the tanh bend moves every value a little, so "unchanged" needs a size
        w.append("\nSize of the peak-WAR move, rows (all groups): " + ", ".join(
            f"{lab} {sum(1 for i in common if lo <= abs((A[i]['peak_war'] or 0) - (B[i]['peak_war'] or 0)) < hi)}"
            for lab, lo, hi in (("= 0", 0.0, 1e-9), ("< 0.02", 1e-9, 0.02), ("0.02-0.1", 0.02, 0.1), ("0.1-0.5", 0.1, 0.5), (">= 0.5", 0.5, 1e9))))
        w.append(f"FV moved by 2.5 or more: {sum(1 for i in common if B[i]['fv_continuous'] is not None and A[i]['fv_continuous'] is not None and abs(A[i]['fv_continuous'] - B[i]['fv_continuous']) >= 2.5)} rows; "
                 f"surplus moved by 10 % or more: {sum(1 for i in common if (B[i]['surplus'] or 0) > 0 and abs((A[i]['surplus'] or 0) - B[i]['surplus']) >= 0.1 * B[i]['surplus'])} rows.")
        # counts of unchanged
        tot = sum(1 for i in common if all((B[i][c] or 0) == (A[i][c] or 0) for c in ("fv_continuous", "peak_war", "surplus")))
        w.append(f"\nByte-identical (FV, peak WAR and surplus all equal): {tot} of {len(common)}; changed: {len(common) - tot}.\n")
        # cohort
        co = [i for i in common if B[i]["level"] in PROSPECT and ((B[i]["star_pct"] or 0) >= 20 or (B[i]["ceiling"] or 0) >= 65)]
        for typ, hit in (("hitters", True), ("pitchers", False)):
            g = [i for i in co if (B[i]["bucket"] not in ("SP", "RP")) == hit]
            if g:
                w.append(f"High-ceiling cohort, {typ} (n {len(g)}): FV {m([B[i]['fv_continuous'] for i in g]):.1f} -> {m([A[i]['fv_continuous'] for i in g]):.1f}; "
                         f"surplus ${m([B[i]['surplus'] / 1e6 for i in g]):.1f}M -> ${m([A[i]['surplus'] / 1e6 for i in g]):.1f}M; "
                         f"Star % {m([B[i]['star_pct'] or 0 for i in g]):.1f} -> {m([A[i]['star_pct'] or 0 for i in g]):.1f}; "
                         f"Bust % {m([B[i]['bust_pct'] or 0 for i in g]):.1f} -> {m([A[i]['bust_pct'] or 0 for i in g]):.1f}\n")
        # movers and named
        def row(i: int) -> str:
            b, x = B[i], A[i]
            return (f"| {b['name']} | {b['age']} | {b['level']} | {b['bucket']} | {b['composite']} / {b['ceiling']} | "
                    f"{(b['fv_continuous'] or 0):.1f} -> {(x['fv_continuous'] or 0):.1f} | {(b['peak_war'] or 0):.2f} -> {(x['peak_war'] or 0):.2f} | "
                    f"{b['surplus'] / 1e6:.1f} -> {x['surplus'] / 1e6:.1f} | {b['star_pct'] if b['star_pct'] is None else round(b['star_pct'])} -> "
                    f"{x['star_pct'] if x['star_pct'] is None else round(x['star_pct'])} |")
        head = "| player | age | level | pos | composite / ceiling | FV | peak WAR | surplus $M | Star % |\n|---|---|---|---|---|---|---|---|---|"
        movers = sorted([i for i in common if B[i]["fv_continuous"] is not None and A[i]["fv_continuous"] is not None],
                        key=lambda i: -abs(A[i]["fv_continuous"] - B[i]["fv_continuous"]))[:10]
        w.append("The 10 biggest FV movers:\n\n" + head)
        w += [row(i) for i in movers]
        named = [i for i in common if B[i]["name"] in NAMES]
        if named:
            w.append("\nNamed cases:\n\n" + head)
            w += [row(i) for i in named]
        # ratio
        w.append("\nHitter : pitcher prospect surplus at equal FV (org prospects, stat confidence < 0.5), before -> after:\n")
        w.append("| FV | hitters $M | pitchers $M | ratio |")
        w.append("|---|---|---|---|")
        for t in (40, 45, 50, 55):
            cells = []
            for D in (B, A):
                h = [D[i]["surplus"] / 1e6 for i in D if D[i]["level"] in PROSPECT[3:] and D[i]["fv"] == t and D[i]["bucket"] not in ("SP", "RP") and (D[i]["stat_confidence"] or 0) < 0.5]
                p = [D[i]["surplus"] / 1e6 for i in D if D[i]["level"] in PROSPECT[3:] and D[i]["fv"] == t and D[i]["bucket"] in ("SP", "RP") and (D[i]["stat_confidence"] or 0) < 0.5]
                cells.append((m(h), m(p), len(h), len(p)))
            (h0, p0, nh, np_), (h1, p1, _, _) = cells
            w.append(f"| {t} | {h0:.1f} -> {h1:.1f} (n {nh}) | {p0:.1f} -> {p1:.1f} (n {np_}) | {h0 / p0 if p0 else float('nan'):.2f} -> {h1 / p1 if p1 else float('nan'):.2f} |")
        w.append("\nFV >= 50 / >= 60 counts (prospects): " + ", ".join(
            f"{typ}: " + " / ".join(f"{sum(1 for D in (B,) for i in D if D[i]['level'] in PROSPECT and (D[i]['bucket'] in ('SP','RP')) == (typ == 'pitchers') and (D[i]['fv'] or 0) >= t)}"
                                    f" -> {sum(1 for D in (A,) for i in D if D[i]['level'] in PROSPECT and (D[i]['bucket'] in ('SP','RP')) == (typ == 'pitchers') and (D[i]['fv'] or 0) >= t)} (FV {t}+)"
                                    for t in (50, 60)) for typ in ("hitters", "pitchers")))
    out = a.out or eb.BASE / a.after / "saturation_gate.md"
    out.write_text("\n".join(w) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
