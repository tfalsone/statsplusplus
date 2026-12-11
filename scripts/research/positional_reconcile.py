#!/usr/bin/env python3
"""Reconcile the positional component's coefficient with the matched-composite test (report only, read-only).

Hitters of the anchor season (PA >= 300, last complete season) on an evaluated copy (``--tag``), one league. Facets are captured from the
real engine run on a scratch copy (``anchor_reproduction.capture``): tool-projected bat, baserunning and fielding runs, and the positional
runs of the player's bucket (a constant per bucket).

1  The component regression of realized runs (WAR x runs per win) three ways: (a) bat, baserunning, fielding, positional; (b) with position
   fixed effects (the positional term is constant within a bucket, so it is absorbed by the fixed effects: the identified quantity is the
   slope of the bucket intercepts on the buckets' positional runs, 7 points, t with 5 df); (c) fielding and positional as one term.
2  Correlation of fielding and positional runs; mean fielding by bucket.
3  The matched-composite residual test per position: realized season WAR on the stored composite with one position-blind line, residual by
   bucket (in WAR and in composite points at 4 points per WAR).
4  Position credit audit: where the positional adjustment enters the chain, the anchor fit, the composite mapping and the realized WAR.
5  Per-position band calibration (realized WAR - chain WAR, saturated) for C and SS.

    python3 scripts/research/positional_reconcile.py --tag golden-i5 --leagues vmlb --out F
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor_reproduction as ar  # noqa: E402
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402
from star_chain_diagnostic import ols  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

T5 = 2.571      # two-sided 95 % t quantile at 5 df (7 buckets, 2 parameters)
BUCKETS = ("C", "SS", "2B", "3B", "CF", "COF", "1B")


def corr(x: Sequence[float], y: Sequence[float]) -> float:
    mx, my = st.mean(x), st.mean(y)
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy) if sx and sy else float("nan")


def wslope(x: list[float], y: list[float], w: list[float]) -> tuple[float, float]:
    """Weighted least squares slope and se (weights = bucket n)."""
    sw = sum(w)
    mx = sum(a * c for a, c in zip(x, w)) / sw
    my = sum(a * c for a, c in zip(y, w)) / sw
    sxx = sum(c * (a - mx) ** 2 for a, c in zip(x, w))
    b = sum(c * (a - mx) * (d - my) for a, d, c in zip(x, y, w)) / sxx
    res = sum(c * (d - my - b * (a - mx)) ** 2 for a, d, c in zip(x, y, w))
    return b, math.sqrt(res / (len(x) - 2) / sxx)


def league(lg: str, tag: str, out: list[str]) -> dict[str, Any]:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import facet_runs as fr
    from statsplusplus.utils.positions import POSITIONAL_WAR_ADJUSTMENTS
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    anchor = (ctx.run_space or {})["anchor"]
    rpw = float(anchor.get("runs_per_win") or 9.5)
    cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    got = ar.capture(ar._scratch(src, f"posrec-{tag}", lg))
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ev = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    _, years = sc.seasons(conn, cur_year)
    t = years[-1]
    pit = {int(r[0]) for r in conn.execute("SELECT player_id FROM mlb_pitching_stats WHERE split_id = 1 AND year = ? AND ip >= 20", (t,))}
    pop: list[dict[str, Any]] = []
    for r in conn.execute("SELECT player_id, SUM(war) w, SUM(pa) pa FROM mlb_batting_stats WHERE split_id = 1 AND year = ? GROUP BY player_id HAVING SUM(pa) >= 300", (t,)):
        pid = int(r["player_id"])
        e, g = ev.get(pid), got.get(pid)
        if e is None or g is None or e["bucket"] not in BUCKETS or pid in pit or r["w"] is None:
            continue
        sat = fr.saturate_war(fr.runs_to_war(g["total_tool"], anchor), anchor)
        pop.append({"b": e["bucket"], "war": float(r["w"]), "y": float(r["w"]) * rpw, "bat": g["bat_tool"], "br": g["br_tool"], "fld": g["fld_tool"],
                    "pos": g["pos"], "tot": g["total_tool"], "comp": float(e["composite"] or 0.0), "chain": sat})
    conn.close()
    n = len(pop)
    present = [b for b in BUCKETS if sum(1 for p in pop if p["b"] == b) >= 5]
    out.append(f"\n## {lg} (anchor season {t}, {n} hitters PA >= 300; runs per win {rpw})\n")
    n_b = {b: sum(1 for p in pop if p["b"] == b) for b in present}
    out.append("Positions: " + ", ".join(f"{b} {n_b[b]}" for b in present) + ".\n")

    # 1 component regressions
    X = [[p["bat"], p["br"], p["fld"], p["pos"]] for p in pop]
    y = [p["y"] for p in pop]
    ra = ols(X, y)
    assert ra is not None
    out.append("### 1. Component regression of realized runs\n")
    out.append("| specification | term | coefficient | se | 95 % CI |\n|---|---|---|---|---|")
    for i, lab in enumerate(("bat", "baserunning", "fielding", "positional")):
        c, s = ra[0][i + 1], ra[1][i + 1]
        out.append(f"| (a) as before | {lab} | {c:.2f} | {s:.2f} | {c - 1.96 * s:.2f} to {c + 1.96 * s:.2f} |")
    pp = [p for p in pop if p["b"] in present]
    base = present[0]
    Xf = [[p["bat"], p["br"], p["fld"]] + [1.0 if p["b"] == b else 0.0 for b in present[1:]] for p in pp]
    rf = ols(Xf, [p["y"] for p in pp])
    assert rf is not None
    for i, lab in enumerate(("bat", "baserunning", "fielding")):
        c, s = rf[0][i + 1], rf[1][i + 1]
        out.append(f"| (b) position fixed effects | {lab} | {c:.2f} | {s:.2f} | {c - 1.96 * s:.2f} to {c + 1.96 * s:.2f} |")
    alpha = {base: rf[0][0]}
    for j, b in enumerate(present[1:]):
        alpha[b] = rf[0][0] + rf[0][4 + j]
    posr = {b: next(p["pos"] for p in pp if p["b"] == b) for b in present}
    xs, ys, ws = [posr[b] for b in present], [alpha[b] for b in present], [float(n_b[b]) for b in present]
    mx = st.mean(xs)
    sxx = sum((a - mx) ** 2 for a in xs)
    my = st.mean(ys)
    g1 = sum((a - mx) * (c - my) for a, c in zip(xs, ys)) / sxx
    res = sum((c - my - g1 * (a - mx)) ** 2 for a, c in zip(xs, ys))
    se1 = math.sqrt(res / (len(xs) - 2) / sxx)
    g2, se2 = wslope(xs, ys, ws)
    out.append(f"| (b) position fixed effects | positional (slope of the bucket intercepts on positional runs, OLS over {len(xs)} buckets) | {g1:.2f} | {se1:.2f} | {g1 - T5 * se1:.2f} to {g1 + T5 * se1:.2f} |")
    out.append(f"| (b) position fixed effects | positional, weighted by bucket n | {g2:.2f} | {se2:.2f} | {g2 - T5 * se2:.2f} to {g2 + T5 * se2:.2f} |")
    Xc = [[p["bat"], p["br"], p["fld"] + p["pos"]] for p in pop]
    rc = ols(Xc, y)
    assert rc is not None
    for i, lab in enumerate(("bat", "baserunning", "fielding + positional")):
        c, s = rc[0][i + 1], rc[1][i + 1]
        out.append(f"| (c) fielding and positional as one term | {lab} | {c:.2f} | {s:.2f} | {c - 1.96 * s:.2f} to {c + 1.96 * s:.2f} |")
    out.append("\nBucket intercepts of (b) against the credited positional runs (the intercept differences are realized runs a position carries beyond bat, running and glove; implied WAR = difference to the weighted mean / runs per win):\n")
    out.append("| position | n | positional runs credited | credited WAR | bucket intercept (runs) | implied WAR vs league | implied - credited (WAR) |\n|---|---|---|---|---|---|---|")
    wm = sum(alpha[b] * n_b[b] for b in present) / sum(n_b.values())
    cm = sum(posr[b] * n_b[b] for b in present) / sum(n_b.values())
    for b in present:
        imp = (alpha[b] - wm) / rpw
        cred = (posr[b] - cm) / rpw
        out.append(f"| {b} | {n_b[b]} | {posr[b]:+.2f} | {POSITIONAL_WAR_ADJUSTMENTS.get(b, 0.0):+.2f} | {alpha[b]:+.2f} | {imp:+.2f} | {imp - cred:+.2f} |")

    # 2 correlations
    out.append("\n### 2. Fielding and positional runs\n")
    out.append(f"corr(fielding runs, positional runs) = {corr([p['fld'] for p in pop], [p['pos'] for p in pop]):+.2f} over the population; "
               f"corr(fielding + positional, positional) = {corr([p['fld'] + p['pos'] for p in pop], [p['pos'] for p in pop]):+.2f}.\n")
    out.append("| position | mean fielding runs | SD | mean bat runs | mean realized WAR |\n|---|---|---|---|---|")
    for b in present:
        g = [p for p in pop if p["b"] == b]
        out.append(f"| {b} | {st.mean(p['fld'] for p in g):+.2f} | {st.pstdev([p['fld'] for p in g]):.2f} | {st.mean(p['bat'] for p in g):+.2f} | {st.mean(p['war'] for p in g):.2f} |")

    # 3 matched composite
    mc = ols([[p["comp"]] for p in pop], [p["war"] for p in pop])
    assert mc is not None
    out.append("\n### 3. Matched-composite residual (one position-blind line of season WAR on the stored composite)\n")
    out.append(f"WAR = {mc[0][0]:.2f} + {mc[0][1]:.3f} x composite (R2 {mc[2]:.2f}); {1 / mc[0][1]:.1f} composite points per WAR.\n")
    out.append("| position | n | residual (WAR) | se | t | residual (composite points) | credited positional WAR | direction |\n|---|---|---|---|---|---|---|---|")
    mcres: dict[str, tuple[float, float]] = {}
    for b in present:
        g = [p for p in pop if p["b"] == b]
        r_ = [p["war"] - mc[0][0] - mc[0][1] * p["comp"] for p in g]
        m, s = st.mean(r_), st.pstdev(r_) / math.sqrt(len(r_))
        mcres[b] = (m, s)
        adj = POSITIONAL_WAR_ADJUSTMENTS.get(b, 0.0)
        direction = "over-credited" if (m < 0) == (adj > 0) and abs(m / s) >= 1.0 else ("under-credited" if abs(m / s) >= 1.0 else "none")
        out.append(f"| {b} | {len(g)} | {m:+.2f} | {s:.2f} | {m / s:+.1f} | {m / mc[0][1]:+.1f} | {adj:+.2f} | {direction} |")

    # 4 audit
    drift = max(abs(p["tot"] - (p["bat"] + p["br"] + p["fld"] + p["pos"])) for p in pop)
    out.append("\n### 4. Position credit audit\n")
    out.append(f"- Chain: tool run total = bat + baserunning + fielding + positional (max difference over the population {drift:.1e}); positional = POSITIONAL_WAR_ADJUSTMENTS[bucket] x the anchor's runs per win ({rpw}); fielding is from a per-position curve centred on that position's population, with no positional term.")
    out.append("- Anchor fit (`calibrate._calibrate_run_space`): the same total (`total_runs`, positional included once) is matched to OOTP WAR on mean and SD; runs per win and replacement come from that match. The fit builds the positional runs with runs per win 9.5, the chain afterwards with the fitted value (difference " + f"{(rpw / 9.5 - 1) * 100:+.1f} % of the positional runs).")
    out.append("- Composite map: the position's value enters once as `pos_pts`; the player's own positional runs are removed from the runs before the global centre (Session 103 fix), and `composite_to_runs` undoes the same subtraction.")
    out.append("- Realized: OOTP WAR contains one positional adjustment of its own; the regression and the residuals above compare it with the chain's single credit.")
    out.append(f"- The fitted rule matches the SD of the tool total to the SD of OOTP WAR ({rpw} runs per win); the regression slope of realized runs on the tool total is {ols([[p['tot']] for p in pop], y)[0][1]:.2f} (1.0 = the rule holds, below 1 = the runs-to-WAR slope is steeper than the data).")  # type: ignore[index]

    # 5 C and SS bands
    out.append("\n### 5. Band calibration by position (realized WAR - chain WAR, saturated chain)\n")
    out.append("| position | chain band | n | mean chain | mean realized | realized - chain | se |\n|---|---|---|---|---|---|---|")
    for b in ("C", "SS"):
        if b not in present:
            continue
        g_all = [p for p in pop if p["b"] == b]
        for lo, hi, lab in ((-99, 1.5, "< 1.5"), (1.5, 3.0, "1.5 - 3"), (3.0, 99, ">= 3"), (-99, 99, "all")):
            g = [p for p in g_all if lo <= p["chain"] < hi]
            if len(g) < 4:
                continue
            d = [p["war"] - p["chain"] for p in g]
            out.append(f"| {b} | {lab} | {len(g)} | {st.mean(p['chain'] for p in g):.2f} | {st.mean(p['war'] for p in g):.2f} | {st.mean(d):+.2f} | {st.pstdev(d) / math.sqrt(len(d)):.2f} |")
    return {"g_fe": (g1, se1), "g_w": (g2, se2), "a": ra, "mc": mcres, "present": present, "pos_wars": {b: POSITIONAL_WAR_ADJUSTMENTS.get(b, 0.0) for b in present}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--leagues", nargs="+", default=["vmlb", "emlb", "ppl"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# Positional reconciliation ({a.tag}; report only)\n", "Definitions in the header of `positional_reconcile.py`.\n"]
    res = {lg: league(lg, a.tag, out) for lg in a.leagues}
    out.append("\n## Rule check\n")
    out.append("| league | (a) positional coefficient (se) | (b) fixed-effects slope (se), CI | CI excludes 1.0 and slope < 0.7 | matched-composite sign at C / SS (t) |\n|---|---|---|---|---|")
    for lg, r in res.items():
        g, s = r["g_fe"]
        ci = (g - T5 * s, g + T5 * s)
        ok = g < 0.7 and ci[1] < 1.0
        mcc = " / ".join(f"{b} {r['mc'][b][0]:+.2f} ({r['mc'][b][0] / r['mc'][b][1]:+.1f})" for b in ("C", "SS") if b in r["mc"])
        out.append(f"| {lg} | {r['a'][0][4]:.2f} ({r['a'][1][4]:.2f}) | {g:.2f} ({s:.2f}), {ci[0]:.2f} to {ci[1]:.2f} | {'yes' if ok else 'no'} | {mcc} |")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
