#!/usr/bin/env python3
"""The PPL 1953 hitter miss under item 1, against vMLB 2034, and three measured candidates (report only; finalization
STATUS 3qq Step 1).

Inputs, read only: the as-of engine runs of ``scorecard_build.py`` (``--arms``, e.g. agH agR) scored on the first full next
season (vMLB 2034 = path index 1 from the 2033-09-16 copy, PPL 1953 = path index 0 from the 1953-04-10 copy, whose MLB
batting stops at 1952; eMLB 2034 reference), through ``scorecard_score`` (season lines, roles) and ``evaluation_store``. The
projection is the captured per-year WAR (``year1_war.json``). As-of caveat (STATUS §3a): later fielding and listed positions.

Rows: hitters MLB-level at the as-of date with >= 130 PA in the scored season. u = the league's usage factor
(``player_value.usage_factor``, the share of a 600-PA season the value path prices); projected rate (per 600 PA) = projected
WAR / u; realized rate = WAR x 600 / PA; share = PA / 600. Bias = actual - projected = usage + rate, usage = projected rate x
(share - u), rate = (realized rate - projected rate) x share. Prior PA = MLB PA in the as-of copy's last season (vMLB 2033 is
partial at the as-of date and is scaled by the league's full-season PA ratio, 2032 / 2033 totals); 2-season mean = mean of the
last two seasons' PA (same scaling). Tiers on prior PA: < 300, 300-449, 450+.

Candidates, each measured in one league and held out in the other, both directions (loss = mean squared error of WAR):
(a) stat weight: best w (0..1, step .05) in path WAR x ((1 - w) tool_war + w stat_war) / peak_war, per band, with a 90%
    bootstrap CI of w; applied to the other league.
(b) prior playing time: OLS slope of the per-600 rate residual (realized - projected rate) on prior PA (per 100 PA) and on the
    2-season mean, with a 90% bootstrap CI; applied to the other league as a correction u x slope x (PA - that league's mean
    prior PA) / 100 to the projected WAR (the slope transfers, no level).
(c) usage: mean u against the realized share by prior-PA tier.
A candidate passes only if held-out loss improves both ways and the two leagues' estimates agree within their CIs.

    python3 scripts/research/prior_pa_diag.py --arms agH agR --out F
"""
from __future__ import annotations

import argparse
import json
import random
import statistics as st
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_score as ss  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.evaluation.player_value import usage_factor  # noqa: E402

HORIZONS = (("vmlb", "vMLB", 2034, 1), ("ppl", "PPL", 1953, 0), ("emlb", "eMLB (ref)", 2034, 1))
PRIMARY = ("vmlb", "ppl")
BANDS = (("24-26", 24, 26), ("27-29", 27, 29), ("30-32", 30, 32), ("33+", 33, 99), ("all", 0, 99))
TIERS = (("< 300", 0, 300), ("300-449", 300, 450), ("450+", 450, 10 ** 6))
MIN_READ = 15
N_BOOT = 300


def rows_for(run: str, lg: str, year: int, k: int) -> list[dict[str, Any]]:
    ss.NEW = run
    L = ss.League(lg)
    conn = ss.eng_db("new", lg)
    ev = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    y1 = {int(p): w for p, w in json.loads((ss.SC / run / "root" / "data" / lg / "year1_war.json").read_text()).items()}
    ctx = load_evaluation_context(ss.SC / run / "root" / "data" / lg)
    u = usage_factor(ctx.weights, "SS")
    bat = L.a_lines["bat"]
    tot: dict[int, float] = {}
    for ys in bat.values():
        for y, yln in ys.items():
            tot[y] = tot.get(y, 0.0) + yln["pa"]
    last = max(tot)
    scale = {y: 1.0 for y in tot}
    if last - 1 in tot and tot[last] < 0.95 * tot[last - 1]:
        scale[last] = tot[last - 1] / tot[last]           # partial season at the as-of date
    out = []
    for pid, e in ev.items():
        if e["level"] != "MLB" or e["age"] is None or e["bucket"] in ("SP", "RP") or L.role(pid) != "H":
            continue
        w = y1.get(pid)
        if w is None or len(w) <= k:
            continue
        ln = L.o_lines["bat"].get(pid, {}).get(year)
        if not ln or ln["pa"] < ss.MIN_PA[L.cfg["scaled"]]:
            continue
        act = ln["war"] * (ss.FULL_PA / ln["pa"]) if L.cfg["scaled"] else ln["war"]
        pa = ss.FULL_PA if L.cfg["scaled"] else ln["pa"]
        p1 = bat.get(pid, {}).get(last, {}).get("pa", 0.0) * scale[last]
        p2 = bat.get(pid, {}).get(last - 1, {}).get("pa", 0.0) * scale.get(last - 1, 1.0)
        proj = float(w[k])
        out.append({"pid": pid, "age": int(e["age"]), "act": act, "pa": pa, "share": pa / 600.0, "u": u, "proj": proj,
                    "prate": proj / u if u else proj, "rrate": act * 600.0 / pa, "prior": p1, "prior2": (p1 + p2) / 2,
                    "tool": None if e["tool_war"] is None else float(e["tool_war"]),
                    "stat": None if e["stat_war"] is None else float(e["stat_war"]), "peak": float(e["peak_war"] or 0)})
    return out


def _mse(xs: Sequence[float]) -> float:
    return st.mean(x * x for x in xs) if xs else float("nan")


def decomp_rows(rows: list[dict[str, Any]], label: str) -> list[str]:
    if not rows:
        return [f"| {label} | 0 | - | - | - | - | - | - | - |"]
    bias = st.mean(r["act"] - r["proj"] for r in rows)
    usage = st.mean(r["prate"] * (r["share"] - r["u"]) for r in rows)
    return [f"| {label} | {len(rows)}{'' if len(rows) >= MIN_READ else ' (not read)'} | {bias:+.2f} | {usage:+.2f} | "
            f"{bias - usage:+.2f} | {st.mean(r['share'] for r in rows):.2f} / {st.mean(r['u'] for r in rows):.2f} | "
            f"{st.mean(r['rrate'] for r in rows):.2f} / {st.mean(r['prate'] for r in rows):.2f} | "
            f"{st.mean(r['act'] for r in rows):.2f} / {st.mean(r['proj'] for r in rows):.2f} | "
            f"{st.mean(r['prior'] for r in rows):.0f} |"]


def best_w(rows: list[dict[str, Any]]) -> Optional[float]:
    rr = [r for r in rows if r["tool"] is not None and r["stat"] is not None and r["peak"] > 0.05]
    if len(rr) < MIN_READ:
        return None
    best: Optional[tuple[float, float]] = None
    for i in range(21):
        w = i / 20
        loss = sum((r["act"] - r["proj"] * ((1 - w) * r["tool"] + w * r["stat"]) / r["peak"]) ** 2 for r in rr)
        if best is None or loss < best[0]:
            best = (loss, w)
    return best[1] if best else None


def boot(rows: list[dict[str, Any]], f: Any, seed: int) -> tuple[Optional[float], float, float]:
    m = f(rows)
    if m is None:
        return None, float("nan"), float("nan")
    rng = random.Random(seed)
    n = len(rows)
    bs = sorted(v for v in (f([rows[int(rng.random() * n)] for _ in range(n)]) for _ in range(N_BOOT)) if v is not None)
    if not bs:
        return m, float("nan"), float("nan")
    return m, bs[int(.05 * len(bs))], bs[int(.95 * len(bs)) - 1]


def slope(key: str) -> Any:
    def f(rows: list[dict[str, Any]]) -> Optional[float]:
        if len(rows) < MIN_READ:
            return None
        xs = [r[key] / 100.0 for r in rows]
        ys = [r["rrate"] - r["prate"] for r in rows]
        mx, my = st.mean(xs), st.mean(ys)
        sxx = sum((x - mx) ** 2 for x in xs)
        return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else None
    return f


def band(rows: list[dict[str, Any]], lo: int, hi: int) -> list[dict[str, Any]]:
    return [r for r in rows if lo <= r["age"] <= hi]


def section(arms: list[str]) -> list[str]:
    out = ["# The PPL 1953 hitter miss under item 1 (report only)", "",
           "Definitions in the header of `prior_pa_diag.py`. As-of caveat (STATUS §3a): later fielding and listed positions. "
           "Cells with n < 15 are reported, not read.", ""]
    data = {(a, lg): rows_for(a, lg, y, k) for a in arms for lg, _, y, k in HORIZONS}
    hdr = ["| group | n | bias | usage | rate | share / u | per-600 rate: realized / projected | season WAR: realized / projected | "
           "mean prior PA |", "|---|---|---|---|---|---|---|---|---|"]
    for lg, label, year, _ in HORIZONS:
        for a in arms:
            rows = data[(a, lg)]
            out += [f"## {label} {year}, arm {a}", ""] + hdr
            for lab, lo, hi in BANDS:
                out += decomp_rows(band(rows, lo, hi), f"age {lab}")
            for lab, lo, hi in TIERS:
                out += decomp_rows([r for r in rows if lo <= r["prior"] < hi], f"prior PA {lab}")
            out.append("")
    # candidates under the last arm (R)
    arm = arms[-1]
    out += [f"## Candidates under arm {arm} (vMLB 2034 <-> PPL 1953)", "", "### (a) stat weight", "",
            "| band | best w vMLB [90%] | best w PPL [90%] | vMLB loss: arm -> PPL's w | PPL loss: arm -> vMLB's w | agree / both improve |",
            "|---|---|---|---|---|---|"]
    for lab, lo, hi in BANDS:
        est = {lg: boot(band(data[(arm, lg)], lo, hi), best_w, 7) for lg in PRIMARY}
        cells = []
        both = True
        for lg, other in (("vmlb", "ppl"), ("ppl", "vmlb")):
            rr = [r for r in band(data[(arm, lg)], lo, hi) if r["tool"] is not None and r["stat"] is not None and r["peak"] > 0.05]
            w = est[other][0]
            if not rr or w is None:
                cells.append("-")
                both = False
                continue
            h = _mse([r["act"] - r["proj"] for r in rr])
            n = _mse([r["act"] - r["proj"] * ((1 - w) * r["tool"] + w * r["stat"]) / r["peak"] for r in rr])
            both = both and n < h
            cells.append(f"{h:.2f} -> {n:.2f} (n {len(rr)})")
        ok = [v for v in est.values() if v[0] is not None]
        agree = len(ok) == 2 and not (ok[0][2] < ok[1][1] or ok[1][2] < ok[0][1])
        out.append(f"| {lab} | " + " | ".join("-" if e[0] is None else f"{e[0]:.2f} [{e[1]:.2f}, {e[2]:.2f}]" for e in est.values())
                   + " | " + " | ".join(cells) + f" | {'yes' if agree else 'no'} / {'yes' if both else 'no'} |")
    out += ["", "### (b) prior playing time (slope of the per-600 rate residual per 100 prior PA)", "",
            "| measure | band | slope vMLB [90%] | slope PPL [90%] | vMLB loss: arm -> PPL's slope | PPL loss: arm -> vMLB's slope | agree / both improve |",
            "|---|---|---|---|---|---|---|"]
    for key, name in (("prior", "prior-season PA"), ("prior2", "2-season mean PA")):
        for lab, lo, hi in BANDS:
            est = {lg: boot(band(data[(arm, lg)], lo, hi), slope(key), 11) for lg in PRIMARY}
            cells = []
            both = True
            for lg, other in (("vmlb", "ppl"), ("ppl", "vmlb")):
                rr = band(data[(arm, lg)], lo, hi)
                b = est[other][0]
                if len(rr) < MIN_READ or b is None:
                    cells.append("-")
                    both = False
                    continue
                mp = st.mean(r[key] for r in rr)
                h = _mse([r["act"] - r["proj"] for r in rr])
                n = _mse([r["act"] - (r["proj"] + r["u"] * b * (r[key] - mp) / 100.0) for r in rr])
                both = both and n < h
                cells.append(f"{h:.2f} -> {n:.2f} (n {len(rr)})")
            ok = [v for v in est.values() if v[0] is not None]
            agree = len(ok) == 2 and not (ok[0][2] < ok[1][1] or ok[1][2] < ok[0][1])
            out.append(f"| {name} | {lab} | " + " | ".join("-" if e[0] is None else f"{e[0]:+.3f} [{e[1]:+.3f}, {e[2]:+.3f}]"
                                                             for e in est.values())
                       + " | " + " | ".join(cells) + f" | {'yes' if agree else 'no'} / {'yes' if both else 'no'} |")
    out += ["", "### (c) usage: mean u against the realized share by prior-PA tier", "",
            "| league | tier | n | u | realized share | share / u |", "|---|---|---|---|---|---|"]
    for lg, label, _, _ in HORIZONS:
        for lab, lo, hi in TIERS + (("all", 0, 10 ** 6),):
            rr = [r for r in data[(arm, lg)] if lo <= r["prior"] < hi]
            if not rr:
                continue
            u, s = st.mean(r["u"] for r in rr), st.mean(r["share"] for r in rr)
            out.append(f"| {label} | {lab} | {len(rr)} | {u:.2f} | {s:.2f} | {s / u:.2f} |")

    def tier_factor(rows: list[dict[str, Any]], lo: int, hi: int) -> Any:
        def f(rs: list[dict[str, Any]]) -> Optional[float]:
            t = [r for r in rs if lo <= r["prior"] < hi]
            return st.mean(r["share"] for r in t) / st.mean(r["u"] for r in t) if len(t) >= 10 else None
        return f
    out += ["", "Held out: league X's share / u per prior-PA tier applied to league Y's projected WAR as a factor:", "",
            "| tier | factor vMLB [90%] | factor PPL [90%] | agree |", "|---|---|---|---|"]
    fac: dict[str, dict[str, float]] = {lg: {} for lg in PRIMARY}
    agree_all = True
    for lab, lo, hi in TIERS:
        est = {lg: boot(data[(arm, lg)], tier_factor(data[(arm, lg)], lo, hi), 13) for lg in PRIMARY}
        for lg in PRIMARY:
            if est[lg][0] is not None:
                fac[lg][lab] = float(est[lg][0])  # type: ignore[arg-type]
        ok = [v for v in est.values() if v[0] is not None]
        agree = len(ok) == 2 and not (ok[0][2] < ok[1][1] or ok[1][2] < ok[0][1])
        agree_all = agree_all and agree
        out.append(f"| {lab} | " + " | ".join("-" if e[0] is None else f"{e[0]:.2f} [{e[1]:.2f}, {e[2]:.2f}]" for e in est.values())
                   + f" | {'yes' if agree else 'no'} |")

    def tier_of(r: dict[str, Any]) -> str:
        return next(lab for lab, lo, hi in TIERS if lo <= r["prior"] < hi)
    out += ["", "| league scored | band | n | loss: arm -> the other league's tier factors | bias: arm -> corrected |",
            "|---|---|---|---|---|"]
    both = True
    for lg, other in (("vmlb", "ppl"), ("ppl", "vmlb")):
        for lab, lo, hi in BANDS:
            rr = band(data[(arm, lg)], lo, hi)
            if len(rr) < MIN_READ:
                continue
            h_res = [r["act"] - r["proj"] for r in rr]
            n_res = [r["act"] - r["proj"] * fac[other].get(tier_of(r), 1.0) for r in rr]
            if lab == "all":
                both = both and _mse(n_res) < _mse(h_res)
            out.append(f"| {lg} | {lab} | {len(rr)} | {_mse(h_res):.2f} -> {_mse(n_res):.2f} | {st.mean(h_res):+.2f} -> {st.mean(n_res):+.2f} |")
    out += ["", f"(c) verdict: factors agree in every tier: {'yes' if agree_all else 'no'}; all-ages held-out loss improves both "
            f"ways: {'yes' if both else 'no'}.", ""]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arms", nargs="+", default=["agH", "agR"])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.write_text("\n".join(section(a.arms)) + "\n")
    print(a.out, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
