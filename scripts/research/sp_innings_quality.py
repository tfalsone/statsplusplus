#!/usr/bin/env python3
"""Starting-pitcher innings against quality, and a candidate that fits innings and the per-9 spread together (report only, read-only).

Per league on a frozen evaluated copy (``--tag``):

B1  Shape: SP pitcher-seasons (usage role SP, GS >= 10, stamina known) of the spine's own fitting seasons. Innings regressed on the spine's
    per-9 quality (``war9`` in the SP role) with an intercept, alone and with stamina; quintile means of innings (is it linear?); a
    quadratic term.
B2  Candidate: season WAR = saturate_war([m9 + c (v - m9)] x IPhat / 9), v = per-9 quality, m9 its mean over the training SP seasons,
    IPhat = max(0, expected_ip(stamina) + b (v - m9)). (c, b) fitted TOGETHER on the training seasons by least squares of the realized
    season WAR (grid c 0.50-2.00, b -10..200 innings per WAR/9); the spine itself is refitted without the target season each time.
    Also reported: spread only (b = 0) and innings only (c = 1). Current = ``pitcher_runs.peak_war`` (c = 1, b = 0).
B3  The held-out test of ``pitcher_step7_holdout``: spine and (c, b) fitted without target season T, every SP of T-1 (GS >= 10, ratings of
    T-1) predicted for T, target = his blended WAR in T (IP in T >= 30, and >= 100 as a second population). MAE, RMSE, bias; the star
    gap (stars of T-3..T-1 by the ``star_check`` rule, scored on T); calibration by band of each model's own prediction.

    python3 scripts/research/sp_innings_quality.py --tag golden-i5 --out F
"""
from __future__ import annotations

import argparse
import math
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import pitcher_step7_holdout as h7  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data.pitcher_spine_data import load_pitcher_seasons  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as pr  # noqa: E402
from statsplusplus.evaluation.facet_runs import saturate_war  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
CS = [round(0.5 + 0.1 * i, 2) for i in range(16)]
BS = list(range(-10, 210, 10))
BANDS = ((-99, 1.0, "< 1"), (1.0, 2.0, "1-2"), (2.0, 3.0, "2-3"), (3.0, 4.0, "3-4"), (4.0, 99, ">= 4"))


def ols1(x: list[float], y: list[float]) -> tuple[float, float, float, float]:
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sxx
    a0 = my - b * mx
    res = sum((c - a0 - b * a) ** 2 for a, c in zip(x, y))
    se = math.sqrt(res / (n - 2) / sxx)
    r2 = 1 - res / sum((c - my) ** 2 for c in y)
    return a0, b, se, r2


def ols_multi(rows: list[list[float]], y: list[float]) -> list[float]:
    k = len(rows[0]) + 1
    X = [[1.0, *r] for r in rows]
    A = [[sum(r[i] * r[j] for r in X) for j in range(k)] + [sum(r[i] * v for r, v in zip(X, y))] for i in range(k)]
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(A[r][c]))
        A[c], A[p] = A[p], A[c]
        d = A[c][c]
        A[c] = [v / d for v in A[c]]
        for r in range(k):
            if r != c:
                f = A[r][c]
                A[r] = [v - f * w for v, w in zip(A[r], A[c])]
    return [A[i][k] for i in range(k)]


def sp_rows(seasons: list[Any]) -> list[Any]:
    return [s for s in seasons if s.sp and s.gs >= 10 and s.stamina is not None]


def feature(space: Any, s: Any) -> tuple[float, float]:
    """(per-9 quality v, expected innings without a quality term)."""
    return pr.war9(space, pr.tools_of(s), True), pr.expected_ip(space, True, s.stamina)


def cand(space: Any, s: Any, c: float, b: float, m9: float) -> float:
    v, eip = feature(space, s)
    lin = (m9 + c * (v - m9)) * max(0.0, eip + b * (v - m9)) / 9.0
    return float(saturate_war(lin, pr.anchor_of(space, True)))


def fit_cb(space: Any, train: list[Any], cs: list[float], bs: list[int]) -> tuple[float, float, float]:
    feats = [feature(space, s) for s in train]
    m9 = sum(v for v, _ in feats) / len(feats)
    anc = pr.anchor_of(space, True)
    best = (1e18, 1.0, 0.0)
    for c in cs:
        for b in bs:
            sse = 0.0
            for (v, eip), s in zip(feats, train):
                lin = (m9 + c * (v - m9)) * max(0.0, eip + b * (v - m9)) / 9.0
                sse += (saturate_war(lin, anc) - s.war) ** 2
            if sse < best[0]:
                best = (sse, c, float(b))
    return best[1], best[2], m9


def shape(lg: str, tag: str, out: list[str]) -> None:
    d = eb.BASE / tag / lg
    ctx = load_evaluation_context(d)
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    sd = load_pitcher_seasons(conn, ctx.ratings_scale)
    conn.close()
    assert sd is not None
    space = pr.fit_pitcher_run_space(sd.seasons, movement_tool=sd.movement_tool, has_pbabip=sd.has_pbabip)
    rows = sp_rows(sd.seasons)
    v = [pr.war9(space, pr.tools_of(s), True) for s in rows]
    ip = [s.ip for s in rows]
    a0, b, se, r2 = ols1(v, ip)
    out.append(f"\n### {lg}: SP innings on per-9 quality ({len(rows)} SP seasons, seasons {sorted({s.season for s in rows})})\n")
    out.append(f"Role mean innings {space.ip['SP'].mean_ip:.0f}; stamina slope {space.ip['SP'].stamina_slope:.2f} innings per point. Per-9 quality v: mean {st.mean(v):.2f}, SD {st.pstdev(v):.2f} WAR per 9.\n")
    out.append(f"- innings = {a0:.0f} + {b:.1f} x v (se {se:.1f}), R2 {r2:.3f}: one SD of quality moves innings by {b * st.pstdev(v):.1f}.")
    stm = [float(s.stamina) for s in rows]
    X = [[x, z] for x, z in zip(v, stm)]
    beta = ols_multi(X, ip)
    out.append(f"- innings on v and stamina: v {beta[1]:.1f} per WAR/9, stamina {beta[2]:.2f} per point.")
    vq = sorted(range(len(v)), key=lambda i: v[i])
    out.append("\n| quality quintile | n | mean v | mean innings | mean stamina | mean realized WAR |\n|---|---|---|---|---|---|")
    for q in range(5):
        idx = vq[q * len(vq) // 5:(q + 1) * len(vq) // 5]
        out.append(f"| {q + 1} | {len(idx)} | {st.mean(v[i] for i in idx):.2f} | {st.mean(ip[i] for i in idx):.0f} | {st.mean(stm[i] for i in idx):.1f} | {st.mean(rows[i].war for i in idx):.2f} |")
    mv = st.mean(v)
    quad = ols_multi([[x - mv, (x - mv) ** 2] for x in v], ip)
    out.append(f"\nQuadratic: innings = {quad[0]:.0f} + {quad[1]:.1f} (v - m) + {quad[2]:.1f} (v - m)^2 (a negative square term is concavity).")


def holdout(lg: str, tag: str, out: list[str]) -> Optional[dict[str, Any]]:
    d = eb.BASE / tag / lg
    ctx = load_evaluation_context(d)
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    sd = load_pitcher_seasons(conn, ctx.ratings_scale)
    conn.row_factory = None
    assert sd is not None
    war, ipd = h7.mlb_war(conn)
    conn.close()
    seasons = sorted({s.season for s in sd.seasons})
    recs: list[dict[str, Any]] = []
    fits: list[str] = []
    for t in seasons:
        if t - 1 not in seasons:
            continue
        train_seasons = [s for s in sd.seasons if s.season != t]
        space = pr.fit_pitcher_run_space(train_seasons, movement_tool=sd.movement_tool, has_pbabip=sd.has_pbabip)
        if space is None:
            continue
        train = sp_rows(train_seasons)
        if len(train) < 40:
            continue
        both = fit_cb(space, train, CS, BS)
        spread = fit_cb(space, train, CS, [0])
        innings = fit_cb(space, train, [1.0], BS)
        fits.append(f"T={t}: both c {both[0]:.2f} b {both[1]:.0f}; spread only c {spread[0]:.2f}; innings only b {innings[1]:.0f}; n train {len(train)}")
        for s in sp_rows([x for x in sd.seasons if x.season == t - 1]):
            if t not in war[s.pid]:
                continue
            prior = [war[s.pid][y] for y in (t - 3, t - 2, t - 1) if y in war[s.pid] and ipd[s.pid].get(y, 0) >= 100]
            recs.append({"t": t, "y": war[s.pid][t], "ipT": ipd[s.pid].get(t, 0.0),
                         "cur": pr.peak_war(space, pr.tools_of(s), True, s.stamina),
                         "both": cand(space, s, both[0], both[1], both[2]), "spread": cand(space, s, spread[0], 0.0, spread[2]),
                         "innings": cand(space, s, 1.0, innings[1], innings[2]),
                         "star": len(prior) >= 2 and st.mean(prior) >= 4.2})
    out.append(f"\n### {lg}: held-out SP population (target seasons {sorted({r['t'] for r in recs})})\n")
    out.append("Fits (spine and (c, b) without the target season):\n")
    out += [f"- {f}" for f in fits]
    res: dict[str, Any] = {"recs": recs}
    for min_ip in (30.0, 100.0):
        pop = [r for r in recs if r["ipT"] >= min_ip]
        if len(pop) < 20:
            continue
        out.append(f"\nTarget IP >= {min_ip:g} (n {len(pop)}; mean realized WAR {st.mean(r['y'] for r in pop):.2f}):\n")
        out.append("| model | MAE | P50 pinball (MAE / 2) | RMSE | bias (realized - pred) | stars: n, gap pred - realized | worst band shift in |bias| |\n|---|---|---|---|---|---|---|")
        cal: dict[str, dict[str, float]] = {}
        for key, lab in (("cur", "current (c = 1, b = 0)"), ("both", "candidate: spread and innings together"), ("spread", "spread only (b = 0)"), ("innings", "innings only (c = 1)")):
            e = [r["y"] - r[key] for r in pop]
            stars = [r for r in pop if r["star"]]
            sg = f"{len(stars)}, {st.mean(r[key] - r['y'] for r in stars):+.2f}" if stars else "0"
            cal[key] = {}
            for lo, hi, lab_b in BANDS:
                g = [r["y"] - r[key] for r in pop if lo <= r[key] < hi]
                if len(g) >= 5:
                    cal[key][lab_b] = st.mean(g)
            worst = max((abs(cal[key][b]) - abs(cal["cur"][b]) for b in cal[key] if b in cal.get("cur", {})), default=0.0)
            out.append(f"| {lab} | {st.mean(abs(x) for x in e):.3f} | {st.mean(abs(x) for x in e) / 2:.3f} | {math.sqrt(st.mean(x * x for x in e)):.3f} | {st.mean(e):+.2f} | {sg} | {worst:+.2f} |")
            res[(min_ip, key)] = {"mae": st.mean(abs(x) for x in e), "worst": worst}
        out.append("\nCalibration by band of each model's own prediction (mean realized - predicted; n in brackets for the current model):\n")
        out.append("| band | " + " | ".join(("current", "both", "spread only", "innings only")) + " |\n|---|---|---|---|---|")
        for lo, hi, lab_b in BANDS:
            n_cur = sum(1 for r in pop if lo <= r["cur"] < hi)
            cells = [f"{cal[k][lab_b]:+.2f}" if lab_b in cal[k] else "-" for k in ("cur", "both", "spread", "innings")]
            out.append(f"| {lab_b} ({n_cur}) | " + " | ".join(cells) + " |")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--out", required=True)
    ap.add_argument("--leagues", nargs="+", default=list(LEAGUES))
    a = ap.parse_args()
    out = [f"# Starting-pitcher innings against quality ({a.tag}; report only)\n", "Definitions in the header of `sp_innings_quality.py`.\n"]
    verdict: list[str] = []
    for lg in a.leagues:
        out.append(f"\n## {lg}\n")
        shape(lg, a.tag, out)
        r = holdout(lg, a.tag, out)
        if r:
            for m in (30.0, 100.0):
                if (m, "both") in r:
                    verdict.append(f"| {lg} | {m:g} | {r[(m, 'cur')]['mae']:.3f} | {r[(m, 'both')]['mae']:.3f} | {r[(m, 'both')]['mae'] - r[(m, 'cur')]['mae']:+.3f} | {r[(m, 'both')]['worst']:+.2f} |")
    out.append("\n## Rule summary (candidate = spread and innings together)\n")
    out.append("| league | target IP >= | MAE current | MAE candidate | change | worst band |bias| shift |\n|---|---|---|---|---|---|")
    out += verdict
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
