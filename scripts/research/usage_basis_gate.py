#!/usr/bin/env python3
"""Usage-factor basis gate (Step 1 of STATUS §3cc; report only, read-only).

Two builds of the same code except the usage factor: ``--before`` / ``--after`` as-of scorecard runs (``scorecard/<run>/root/data``)
for the held-out check, ``--golden-before`` / ``--golden-after`` evaluated golden copies for the totals.

Held-out: the value path's projected WAR for the scored season (vMLB 2034, eMLB 2034, PPL 1953), from as-of data that stops before
it, against the realized season WAR. Section 1: MLB-level hitters at the as-of date with 130+ PA in the scored season (eMLB: a
partial season, 80+ PA, rescaled to 600 PA, as ``scorecard_score.established_rows``). Section 1b: every MLB-level hitter with a
projection, zero seasons included (eMLB rescaled by the share of the season played). MAE, bias (realized - projected), R2; band
calibration on each build's own projection (bands < 1, 1-2, 2-3, 3-4, >= 4) and per position (all, and < 1.5 / 1.5-3 / >= 3), n, se.
Pitchers: the projections must be identical (u = 1 for pitchers).

Golden copies: the stored ``USAGE_FACTOR`` per league; the realized usage of the ex-ante regulars (next-season PA / 600, zeros
included) by prior-season PA tier; hitter-prospect and MLB-hitter surplus totals; the hitter arbitration fit and the projected
arbitration salary (``service.projected_arb_salary``, arbitration year from service time, no prior-salary floor) of the top 20
arbitration-controlled hitters by peak WAR; named players; and a check that FV and fv_continuous are identical.

    python3 scripts/research/usage_basis_gate.py --before new14 --after new15 --golden-before golden-pos-Sc --golden-after golden-pos-U --out F
"""
from __future__ import annotations

import argparse
import math
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import scorecard_score as ss  # noqa: E402
import scorecard_usage_gate as ug  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
BANDS = ((-99, 1.0, "< 1"), (1.0, 2.0, "1-2"), (2.0, 3.0, "2-3"), (3.0, 4.0, "3-4"), (4.0, 99, ">= 4"))
PBANDS = ((-99, 1.5, "< 1.5"), (1.5, 3.0, "1.5-3"), (3.0, 99, ">= 3"), (-99, 99, "all"))
NAMED = ("Chad Nance", "Rusty Davis", "Noel Rosner", "Joe Read", "Kevin Mead", "Victor Vallejos", "Jim Musser")


def _se(x: list[float]) -> float:
    return st.pstdev(x) / math.sqrt(len(x)) if len(x) > 1 else float("nan")


def _gap(rows: list[dict[str, Any]], key: str, lo: float, hi: float) -> tuple[int, float, float]:
    d = [r["actual"] - r[key] for r in rows if lo <= r[key] < hi]
    return (len(d), st.mean(d), _se(d)) if len(d) >= 5 else (len(d), float("nan"), float("nan"))


def heldout(lg: str, before: str, after: str, out: list[str], verdict: dict[str, Any]) -> None:
    ss.NEW = before
    L = ss.League(lg)
    ev_b, pr_b = L.ev["new"], L.proj["new"]
    ev_a, pr_a = ug._load(after, lg)
    bucket = {p: e["bucket"] for p, e in ev_b.items()}
    L.ev["new"], L.proj["new"] = ev_b, pr_b
    sec1_b = {r["pid"]: r for r in ss.established_rows(L)}
    L.ev["new"], L.proj["new"] = ev_a, pr_a
    sec1_a = {r["pid"]: r for r in ss.established_rows(L)}
    frac = ug._season_fraction(L)
    all_b = {r["pid"]: r for r in ug._all_rows(L, ev_b, pr_b, frac)}
    all_a = {r["pid"]: r for r in ug._all_rows(L, ev_a, pr_a, frac)}
    pit_diff = max((abs(pr_a[p] - pr_b[p]) for p in pr_b if p in pr_a and ev_b[p]["bucket"] in ("SP", "RP")), default=0.0)
    out.append(f"\n## {lg}: held-out value-path WAR, scored season {L.cfg['out_year']} (as-of data ends before it; no calibrate window contains it)\n")
    out.append(f"Pitchers: largest projection change {pit_diff:.4f} WAR (u = 1).\n")
    v: dict[str, Any] = {"pit_diff": pit_diff}
    for sec, rb, ra in (("1 (130+ PA)", sec1_b, sec1_a), ("1b (all MLB hitters, zeros included)", all_b, all_a)):
        ids = [p for p in rb if p in ra and rb[p]["role"] == "H"]
        b = [{"actual": rb[p]["actual"], "p": rb[p].get("new", rb[p].get("p")), "b": bucket.get(p)} for p in ids]
        a = [{"actual": ra[p]["actual"], "p": ra[p].get("new", ra[p].get("p")), "b": bucket.get(p)} for p in ids]
        mae_b = st.mean(abs(r["actual"] - r["p"]) for r in b)
        mae_a = st.mean(abs(r["actual"] - r["p"]) for r in a)
        bias_b, bias_a = st.mean(r["actual"] - r["p"] for r in b), st.mean(r["actual"] - r["p"] for r in a)
        r2b, r2a = ss.r2([r["p"] for r in b], [r["actual"] for r in b]), ss.r2([r["p"] for r in a], [r["actual"] for r in a])
        out.append(f"### Section {sec}, hitters, n {len(ids)}\n")
        out.append(f"MAE {mae_b:.3f} -> {mae_a:.3f} ({mae_a - mae_b:+.3f}); bias {bias_b:+.2f} -> {bias_a:+.2f}; R2 {r2b:.3f} -> {r2a:.3f}.\n")
        out.append("| band | before: gap (se), n | after: gap (se), n | change in abs gap |\n|---|---|---|---|")
        worst = -9.0
        fails: list[str] = []
        for lo, hi, lab in BANDS:
            nb, gb, sb = _gap(b, "p", lo, hi)
            na, ga, sa = _gap(a, "p", lo, hi)
            ch = abs(ga) - abs(gb) if not (math.isnan(ga) or math.isnan(gb)) else float("nan")
            if not math.isnan(ch):
                worst = max(worst, ch)
                if ch > 0.3:
                    fails.append(f"all {lab} {gb:+.2f} -> {ga:+.2f} ({'under' if ga > 0 else 'over'}-projected after)")
            out.append(f"| {lab} | {gb:+.2f} ({sb:.2f}), {nb} | {ga:+.2f} ({sa:.2f}), {na} | {ch:+.2f} |")
        out.append("\n| position | band | before: gap (se), n | after: gap (se), n | change in abs gap |\n|---|---|---|---|---|")
        pworst = -9.0
        for bk in ("C", "SS", "2B", "3B", "CF", "COF", "1B"):
            gb_ = [r for r in b if r["b"] == bk]
            ga_ = [r for r in a if r["b"] == bk]
            for lo, hi, lab in PBANDS:
                nb, gb, sb = _gap(gb_, "p", lo, hi)
                na, ga, sa = _gap(ga_, "p", lo, hi)
                if math.isnan(gb) or math.isnan(ga):
                    continue
                ch = abs(ga) - abs(gb)
                pworst = max(pworst, ch)
                if ch > 0.3:
                    fails.append(f"{bk} {lab} {gb:+.2f} -> {ga:+.2f} ({'under' if ga > 0 else 'over'}-projected after)")
                out.append(f"| {bk} | {lab} | {gb:+.2f} ({sb:.2f}), {nb} | {ga:+.2f} ({sa:.2f}), {na} | {ch:+.2f} |")
        v[sec] = {"mae_b": mae_b, "mae_a": mae_a, "band": worst, "pos": pworst, "bias_b": bias_b, "bias_a": bias_a, "n": len(ids),
                  "fails": fails}
        out.append("")
    verdict[lg] = v


def golden(lg: str, before: str, after: str, out: list[str]) -> None:
    from statsplusplus.data.usage_factor import _complete_years, _lines
    from statsplusplus.data.service_time import service_time
    from statsplusplus.evaluation.service import projected_arb_salary
    out.append(f"\n## {lg}: golden copies {before} -> {after}\n")
    res: dict[str, Any] = {}
    for tag in (before, after):
        src = (eb.BASE / tag / lg).resolve()
        ctx = load_evaluation_context(src)
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        recs = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
        uf = ctx.weights.raw.get("USAGE_FACTOR") or {}
        hit = [r for r in recs.values() if r["bucket"] not in ("SP", "RP")]
        res[tag] = {"u": uf.get("H", {}), "recs": recs, "ctx": ctx,
                    "pros_surplus": sum((r["surplus"] or 0) for r in hit if r["fv"] is not None),
                    "mlb_surplus": sum((r["surplus"] or 0) for r in hit if str(r["level"]) == "MLB" and r["fv"] is None),
                    "fit": store.get_arb_fit(conn, "hitter")}
        arb = sorted([r for r in hit if r["ctrl_type"] == "arb"], key=lambda r: -(r["peak_war"] or -9))[:20]
        sal = {}
        for r in arb:
            ay = max(1, min(3, service_time(conn, int(r["player_id"])).completed_years - 2))
            sal[int(r["player_id"])] = (ay, projected_arb_salary(conn, ctx, int(r["player_id"]), ay, 0))
        res[tag]["arb"] = (arb, sal)
        if tag == before:
            import json
            bat, pit = _lines(conn)
            game_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
            years = _complete_years(bat, game_year - 1)      # the seasons ``usage_factor.measure`` counts
            tiers: dict[str, list[float]] = {"450-549": [], "550-649": [], "650+": []}
            for pid, ys in bat.items():
                for y in years:
                    prev = ys.get(y - 1)
                    if prev is None or prev[0] < 450:
                        continue
                    if pit.get(pid, {}).get(y - 1, (0, 0, 0))[0] >= 20:
                        continue
                    cur = ys.get(y)
                    val = cur[0] if cur is not None else (0.0 if any(yy > y for yy in ys) else None)
                    if val is None:
                        continue
                    t = "450-549" if prev[0] < 550 else "550-649" if prev[0] < 650 else "650+"
                    tiers[t].append(val / 600.0)
            res["tiers"] = tiers
        conn.close()
    ub, ua = res[before]["u"], res[after]["u"]
    out.append(f"Stored hitter usage factor: u {ub.get('u')} -> {ua.get('u')} (raw {ub.get('raw')} -> {ua.get('raw')}, basis {ub.get('basis')} -> {ua.get('basis')} PA, "
               f"expected PA {ub.get('mean')}, n {ub.get('n')}, w {ub.get('w')}). u is one value per league and role, flat in age and tier; "
               "the realized usage of the ex-ante regulars (next-season PA / 600, zeros included) by prior-season PA tier:\n")
    if ua.get("transitions"):
        from statsplusplus.evaluation.player_value import usage_path
        w = res[after]["ctx"].weights
        tr = ua["transitions"]
        out.append("Stored transition usage (after; 600-PA basis): projected u by year 1-6 from each state (raw year-1 u, n):\n")
        out.append("| state | n | raw u | year 1 | 2 | 3 | 4 | 5 | 6 |\n|---|---|---|---|---|---|---|---|---|")
        for s_ in tr["states"]:
            pth = usage_path(w, s_, 6) or []
            out.append(f"| {s_} | {tr['n'].get(s_)} | {tr['raw_u'].get(s_)} | " + " | ".join(f"{x:.3f}" for x in pth) + " |")
        out.append("")
    if ua.get("tiers"):
        out.append("Stored tiered u (after; 600-PA basis; shrunk toward the pooled tier prior): " + ", ".join(
            f"{t} {v.get('u')} (raw {v.get('raw')}, n {v.get('n')}, w {v.get('w')})" for t, v in ua["tiers"].items()) + ".\n")
    out.append("| prior-season PA | n | mean | p10 | p90 |\n|---|---|---|---|---|")
    for t, v in res["tiers"].items():
        if len(v) >= 10:
            s = sorted(v)
            out.append(f"| {t} | {len(v)} | {st.mean(v):.3f} | {s[int(0.1 * (len(s) - 1))]:.3f} | {s[int(0.9 * (len(s) - 1))]:.3f} |")
    pb, pa = res[before], res[after]
    out.append(f"\nHitter surplus totals: prospects ${pb['pros_surplus'] / 1e6:,.0f}M -> ${pa['pros_surplus'] / 1e6:,.0f}M; MLB hitters ${pb['mlb_surplus'] / 1e6:,.0f}M -> ${pa['mlb_surplus'] / 1e6:,.0f}M.")
    fb, fa = pb["fit"], pa["fit"]
    if fb is not None and fa is not None:
        out.append(f"Hitter arbitration fit (a, b, c, n, w): ({fb.a:.4f}, {fb.b:.4f}, {fb.c:.4f}, {fb.n}, {fb.w:.3f}) -> ({fa.a:.4f}, {fa.b:.4f}, {fa.c:.4f}, {fa.n}, {fa.w:.3f}).")
    else:
        out.append("Hitter arbitration fit: none (perpetual arbitration; u does not enter the perpetual model).")
    ch = sum(1 for p, r in pb["recs"].items() if p in pa["recs"] and (r["fv"] != pa["recs"][p]["fv"] or r["fv_continuous"] != pa["recs"][p]["fv_continuous"]))
    out.append(f"FV / fv_continuous differences: {ch} of {len(pb['recs'])} evaluations.\n")
    arb, sal_b = pb["arb"]
    _, sal_a = pa["arb"]
    if arb:
        out.append("Top 20 arbitration-controlled hitters by peak WAR: projected arbitration salary $M (arbitration year from service time):\n")
        out.append("| player | bucket | peak_war | arb year | before | after |\n|---|---|---|---|---|---|")
        for r in arb:
            p = int(r["player_id"])
            out.append(f"| {r['name']} | {r['bucket']} | {r['peak_war']:.2f} | {sal_b[p][0]} | {sal_b[p][1] / 1e6:.2f} | {sal_a.get(p, (0, 0))[1] / 1e6:.2f} |")
    names = [p for p, r in pb["recs"].items() if r["name"] in NAMED]
    if names:
        out.append("\nNamed players (composite, ceiling, FV, fv_continuous, peak_war, surplus $M before -> after):\n")
        out.append("| player | composite | ceiling | FV | fv_continuous | peak_war | surplus $M |\n|---|---|---|---|---|---|---|")
        for p in names:
            b, a = pb["recs"][p], pa["recs"].get(p, {})
            out.append(f"| {b['name']} | {b['composite']} | {b['ceiling']} | {b['fv']} -> {a.get('fv')} | {b['fv_continuous']} -> {a.get('fv_continuous')} | "
                       f"{b['peak_war']:.2f} -> {a.get('peak_war', 0):.2f} | {(b['surplus'] or 0) / 1e6:.1f} -> {(a.get('surplus') or 0) / 1e6:.1f} |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", default="new14")
    ap.add_argument("--after", default="new15")
    ap.add_argument("--golden-before", default="golden-pos-Sc")
    ap.add_argument("--golden-after", default="golden-pos-U")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# Usage-factor basis gate: as-of {a.before} -> {a.after}, golden {a.golden_before} -> {a.golden_after} (report only)\n",
           "Definitions in the header of `usage_basis_gate.py`.\n"]
    verdict: dict[str, Any] = {}
    for lg in LEAGUES:
        heldout(lg, a.before, a.after, out, verdict)
        golden(lg, a.golden_before, a.golden_after, out)
    out.append("\n## Rule inputs\n")
    out.append("| league | section | n | MAE before -> after | worst all-hitter band change | worst position band change |\n|---|---|---|---|---|---|")
    for lg, v in verdict.items():
        for sec in ("1 (130+ PA)", "1b (all MLB hitters, zeros included)"):
            s = v[sec]
            out.append(f"| {lg} | {sec} | {s['n']} | {s['mae_b']:.3f} -> {s['mae_a']:.3f} ({s['mae_a'] - s['mae_b']:+.3f}) | {s['band']:+.2f} | {s['pos']:+.2f} |")
    out.append("\nBands worsening by more than 0.3 WAR (gap = actual - projected; positive = under-projected):\n")
    for lg, v in verdict.items():
        for sec in ("1 (130+ PA)", "1b (all MLB hitters, zeros included)"):
            for f_ in v[sec].get("fails", []):
                out.append(f"- {lg} {sec}: {f_}")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
