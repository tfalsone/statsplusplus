#!/usr/bin/env python3
"""Steps 2-4 of the catcher report (``catcher_report.py``; report only, read-only).

2  OOTP's implied positional runs: realized runs on OBSERVED bat, baserunning and fielding runs plus season-position dummies.
3  Catcher defense composition: realized catcher fielding runs on the catcher ratings and on the chain's catcher fielding runs; the split
   of the C value into bat, baserunning, fielding and positional, chain against realized.
4  One factor s on (fielding + positional), centred on its training mean, fitted on two of the last three seasons and scored on the third
   (chain at CURRENT tool ratings against each season's WAR, as in ``positional_reconcile``).
"""
from __future__ import annotations

import math
import random
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor_reproduction as ar  # noqa: E402
from star_chain_diagnostic import ols  # noqa: E402

BUCKETS = ("C", "SS", "2B", "3B", "CF", "COF", "1B")
_POS_BUCKET = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "COF", 8: "CF", 9: "COF"}
BAT_KEYS = ("ab", "h", "d", "t", "hr", "bb", "ibb", "hbp", "sf")


def ols_cov(X: list[list[float]], y: list[float]) -> tuple[list[float], list[list[float]]]:
    """OLS with intercept: coefficients and their covariance matrix."""
    n, k = len(X), len(X[0]) + 1
    Z = [[1.0, *r] for r in X]
    A = [[sum(Z[i][a] * Z[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    M = [A[i][:] + [1.0 if i == j else 0.0 for j in range(k)] for i in range(k)]
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        d = M[c][c]
        M[c] = [v / d for v in M[c]]
        for r in range(k):
            if r != c and M[r][c]:
                f = M[r][c]
                M[r] = [v - f * w for v, w in zip(M[r], M[c])]
    inv = [row[k:] for row in M]
    xty = [sum(Z[i][a] * y[i] for i in range(n)) for a in range(k)]
    beta = [sum(inv[a][b] * xty[b] for b in range(k)) for a in range(k)]
    res = sum((y[i] - sum(beta[j] * Z[i][j] for j in range(k))) ** 2 for i in range(n))
    s2 = res / (n - k)
    return beta, [[s2 * v for v in row] for row in inv]


def step2(lg: str, d: dict[str, Any], out: list[str]) -> None:
    from statsplusplus.evaluation import facet_runs as fr
    from statsplusplus.evaluation.woba import player_woba
    from statsplusplus.utils.positions import POSITIONAL_WAR_ADJUSTMENTS
    rs = d["ctx"].run_space
    wts, lg_w, sc_ = rs.get("woba_weights") or {}, rs.get("lg_woba", 0.320), rs.get("woba_scale", 1.28)
    conn, t, rpw = d["conn"], d["t"], d["rpw"]
    rows: list[dict[str, Any]] = []
    fld: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for r in conn.execute("SELECT player_id, year, position, SUM(ip) ip, SUM(COALESCE(zr,0)) zr, SUM(COALESCE(framing,0)) fr_, SUM(COALESCE(arm,0)) arm "
                          "FROM mlb_fielding_stats WHERE year BETWEEN ? AND ? GROUP BY player_id, year, position", (t - 2, t)):
        fld.setdefault((int(r["player_id"]), int(r["year"])), []).append(dict(r))
    for r in conn.execute("SELECT * FROM mlb_batting_stats WHERE split_id = 1 AND year BETWEEN ? AND ? AND pa >= 300", (t - 2, t)):
        pid, y = int(r["player_id"]), int(r["year"])
        w = player_woba({k: r[k] for k in BAT_KEYS}, wts)
        if w is None or r["war"] is None:
            continue
        fl = fld.get((pid, y), [])
        top = max(fl, key=lambda x: x["ip"]) if fl else None
        if top is not None and int(top["position"]) == 1:
            continue
        bucket = _POS_BUCKET.get(int(top["position"]), "DH") if top is not None else "DH"
        rows.append({"b": bucket, "y": float(r["war"]) * rpw, "bat": fr.bat_runs(w, lg_w, sc_, float(r["pa"])), "br": float(r["ubr"] or 0.0),
                     "fz": sum(x["zr"] for x in fl), "ffull": sum(x["zr"] + x["fr_"] + x["arm"] for x in fl)})
    out.append(f"\n## {lg}: OOTP's implied positional runs (hitters PA >= 300, seasons {t - 2}-{t}, n {len(rows)}; runs per win {rpw})\n")
    for fk, flab in (("ffull", "fielding = ZR + framing + arm"), ("fz", "fielding = ZR only")):
        names = sorted({r["b"] for r in rows if sum(1 for q in rows if q["b"] == r["b"]) >= 8})
        rr = [r for r in rows if r["b"] in names]
        X = [[r["bat"], r["br"], r[fk]] + [1.0 if r["b"] == b else 0.0 for b in names[1:]] for r in rr]
        beta, V = ols_cov(X, [r["y"] for r in rr])
        n_b = {b: sum(1 for r in rr if r["b"] == b) for b in names}
        wgt = {b: n_b[b] / len(rr) for b in names}
        out.append(f"Realized runs on observed bat, baserunning (UBR) and {flab} plus season-position dummies, no positional term: "
                   f"bat {beta[1]:.2f} ({math.sqrt(V[1][1]):.2f}), baserunning {beta[2]:.2f} ({math.sqrt(V[2][2]):.2f}), fielding {beta[3]:.2f} ({math.sqrt(V[3][3]):.2f}).\n")
        out.append("| position | n | implied positional runs vs mean (se) | implied WAR | credited WAR | credited runs vs mean | implied - credited (runs) |\n|---|---|---|---|---|---|---|")
        k = len(beta)
        cm = sum(wgt[b] * POSITIONAL_WAR_ADJUSTMENTS.get(b, 0.0) for b in names) * rpw
        for b in names:
            c = [0.0] * k
            for j, bj in enumerate(names[1:]):
                c[4 + j] = (1.0 if bj == b else 0.0) - wgt[bj]
            imp = sum(c[i] * beta[i] for i in range(k))
            se = math.sqrt(sum(c[i] * V[i][j] * c[j] for i in range(k) for j in range(k)))
            cred = POSITIONAL_WAR_ADJUSTMENTS.get(b, 0.0) * rpw - cm
            out.append(f"| {b} | {n_b[b]} | {imp:+.2f} ({se:.2f}) | {imp / rpw:+.2f} | {POSITIONAL_WAR_ADJUSTMENTS.get(b, 0.0):+.2f} | {cred:+.2f} | {imp - cred:+.2f} |")
        out.append("")


def step3(lg: str, d: dict[str, Any], out: list[str]) -> None:
    from statsplusplus.config.ratings import norm_continuous
    from statsplusplus.evaluation import facet_runs as fr
    from statsplusplus.evaluation.woba import player_woba
    conn, t, rpw, scale = d["conn"], d["t"], d["rpw"], d["ctx"].ratings_scale
    rat = {int(r["player_id"]): r for r in conn.execute("SELECT player_id, c_frm, c_blk, c_arm FROM latest_ratings")}
    chain = {p["pid"]: p["g_"] for p in d["pop"]}
    rows = []
    for r in conn.execute("SELECT player_id, year, SUM(g) g, SUM(ip) ip, SUM(COALESCE(zr,0)) zr, SUM(COALESCE(framing,0)) fr_, SUM(COALESCE(arm,0)) arm "
                          "FROM mlb_fielding_stats WHERE position = 2 AND year BETWEEN ? AND ? GROUP BY player_id, year HAVING SUM(ip) >= 250", (t - 2, t)):
        q = rat.get(int(r["player_id"]))
        if q is None or not r["g"]:
            continue
        v = [norm_continuous(q[k], scale) for k in ("c_frm", "c_blk", "c_arm")]
        if any(x is None for x in v):
            continue
        s = 162.0 / float(r["g"])
        pid = int(r["player_id"])
        rows.append({"pid": pid, "frm": v[0], "blk": v[1], "arm": v[2], "real": (float(r["fr_"]) + float(r["zr"])) * s, "real_arm": float(r["arm"]) * s,
                     "chain": chain[pid]["fld_tool"] if pid in chain else None})
    out.append(f"\n## {lg}: catcher defense composition ({len(rows)} catcher seasons {t - 2}-{t}, 250+ innings caught, runs scaled to 162 games)\n")
    out.append("| regressor | coefficient (runs per rating point) (se) | R2 | n |\n|---|---|---|---|")
    ys = [r["real"] for r in rows]
    for lab, key in (("framing rating", "frm"), ("blocking rating", "blk"), ("arm rating", "arm")):
        r1 = ols([[r[key]] for r in rows], ys)
        if r1:
            out.append(f"| realized framing + ZR on {lab} | {r1[0][1]:.3f} ({r1[1][1]:.3f}) | {r1[2]:.2f} | {len(rows)} |")
    r3 = ols([[r["frm"], r["blk"], r["arm"]] for r in rows], ys)
    if r3:
        out.append(f"| all three together | frm {r3[0][1]:.3f} ({r3[1][1]:.3f}), blk {r3[0][2]:.3f} ({r3[1][2]:.3f}), arm {r3[0][3]:.3f} ({r3[1][3]:.3f}) | {r3[2]:.2f} | {len(rows)} |")
    ra = ols([[r["arm"]] for r in rows], [r["real_arm"] for r in rows])
    if ra:
        out.append(f"| realized arm runs on arm rating | {ra[0][1]:.3f} ({ra[1][1]:.3f}) | {ra[2]:.2f} | {len(rows)} |")
    wc = [r for r in rows if r["chain"] is not None]
    rc = ols([[r["chain"]] for r in wc], [r["real"] for r in wc]) if len(wc) > 8 else None
    if rc:
        out.append(f"| realized framing + ZR on the chain's catcher fielding runs (1.0 = ratings convert to runs correctly) | {rc[0][1]:.2f} ({rc[1][1]:.2f}), intercept {rc[0][0]:+.2f} | {rc[2]:.2f} | {len(wc)} |")
        out.append(f"\nMean realized catcher defense {st.mean(r['real'] for r in wc):+.2f} runs, mean chain {st.mean(r['chain'] for r in wc):+.2f}; SD realized {st.pstdev([r['real'] for r in wc]):.2f}, chain {st.pstdev([r['chain'] for r in wc]):.2f}.\n")
    rs = d["ctx"].run_space
    wts, lg_w, sc_ = rs.get("woba_weights") or {}, rs.get("lg_woba", 0.320), rs.get("woba_scale", 1.28)
    obs: dict[int, dict[str, float]] = {}
    for r in conn.execute("SELECT * FROM mlb_batting_stats WHERE split_id = 1 AND year = ? AND pa >= 300", (t,)):
        w = player_woba({k: r[k] for k in BAT_KEYS}, wts)
        if w is not None:
            obs[int(r["player_id"])] = {"bat": fr.bat_runs(w, lg_w, sc_, float(r["pa"])), "br": float(r["ubr"] or 0.0)}
    ofl = {int(r[0]): float(r[1]) for r in conn.execute(
        "SELECT player_id, SUM(COALESCE(zr,0) + COALESCE(framing,0) + COALESCE(arm,0)) FROM mlb_fielding_stats WHERE year = ? GROUP BY player_id", (t,))}
    out.append("Composition of the value (runs per qualified anchor-season hitter; chain at 600 PA and full-season terms, realized components as observed that season; "
               "realized remainder = realized runs - observed bat - baserunning - fielding, which holds the replacement level and the position credit):\n")
    out.append("| component | chain, C | chain, other | chain C - other | realized, C | realized, other | realized C - other |\n|---|---|---|---|---|---|---|")
    pop = [p for p in d["pop"] if p["pid"] in obs]
    cs = [p for p in pop if p["b"] == "C"]
    os_ = [p for p in pop if p["b"] != "C"]

    def rem(p: dict[str, Any]) -> float:
        return float(p["war"] * rpw - obs[p["pid"]]["bat"] - obs[p["pid"]]["br"] - ofl.get(p["pid"], 0.0))
    spec = (("bat", lambda p: p["g_"]["bat_tool"], lambda p: obs[p["pid"]]["bat"]), ("baserunning", lambda p: p["g_"]["br_tool"], lambda p: obs[p["pid"]]["br"]),
            ("fielding", lambda p: p["g_"]["fld_tool"], lambda p: ofl.get(p["pid"], 0.0)),
            ("positional credit (chain) / remainder (realized)", lambda p: p["g_"]["pos"], rem),
            ("total (chain) / realized runs", lambda p: p["g_"]["total_tool"], lambda p: p["war"] * rpw))
    for lab, fc, fo in spec:
        cc, co = st.mean(fc(p) for p in cs), st.mean(fc(p) for p in os_)
        rc_, ro = st.mean(fo(p) for p in cs), st.mean(fo(p) for p in os_)
        out.append(f"| {lab} | {cc:+.2f} | {co:+.2f} | {cc - co:+.2f} | {rc_:+.2f} | {ro:+.2f} | {rc_ - ro:+.2f} |")


def step4(lg: str, d: dict[str, Any], out: list[str]) -> dict[str, Any]:
    from statsplusplus.evaluation import facet_runs as fr
    conn, t, anchor, ev = d["conn"], d["t"], d["anchor"], d["ev"]
    got = ar.capture(ar._scratch(d["src"], f"catch4-{lg}", lg))
    pit = {(int(r[0]), int(r[1])) for r in conn.execute("SELECT player_id, year FROM mlb_pitching_stats WHERE split_id = 1 AND year BETWEEN ? AND ? AND ip >= 20", (t - 2, t))}
    rows = []
    for r in conn.execute("SELECT player_id, year, SUM(war) w FROM mlb_batting_stats WHERE split_id = 1 AND year BETWEEN ? AND ? GROUP BY player_id, year HAVING SUM(pa) >= 300", (t - 2, t)):
        pid, y = int(r["player_id"]), int(r["year"])
        e, g = ev.get(pid), got.get(pid)
        if e is None or g is None or e["bucket"] not in BUCKETS or (pid, y) in pit or r["w"] is None:
            continue
        rows.append({"y": y, "b": e["bucket"], "war": float(r["w"]), "bt": g["bat_tool"] + g["br_tool"], "fp": g["fld_tool"] + g["pos"]})
    grid = [round(0.30 + 0.05 * i, 2) for i in range(31)]

    def pred(r: dict[str, Any], s: float, m: float) -> float:
        return float(fr.saturate_war(fr.runs_to_war(r["bt"] + m + s * (r["fp"] - m), anchor), anchor))

    def fit(tr: list[dict[str, Any]]) -> tuple[float, float]:
        m = st.mean(r["fp"] for r in tr)
        return min(grid, key=lambda s: sum((pred(r, s, m) - r["war"]) ** 2 for r in tr)), m
    s_all, _ = fit(rows)
    rng = random.Random(7)
    boots = [fit([rows[rng.randrange(len(rows))] for _ in rows])[0] for _ in range(80)]
    se_s = st.pstdev(boots)
    held: list[dict[str, Any]] = []
    for y in sorted({r["y"] for r in rows}):
        s, m = fit([r for r in rows if r["y"] != y])
        held += [{**r, "cur": pred(r, 1.0, m), "new": pred(r, s, m), "s": s} for r in rows if r["y"] == y]
    out.append(f"\n## {lg}: scale on fielding + positional (hitter-seasons PA >= 300, {t - 2}-{t}, n {len(rows)})\n")
    out.append(f"s fitted on all three seasons {s_all:.2f} (bootstrap se {se_s:.2f}); fitted without each season: "
               + ", ".join(f"{y}: {st.mean(h['s'] for h in held if h['y'] == y):.2f}" for y in sorted({h['y'] for h in held})) + ".\n")
    e0 = [abs(h["war"] - h["cur"]) for h in held]
    e1 = [abs(h["war"] - h["new"]) for h in held]
    out.append(f"Held-out population: MAE {st.mean(e0):.3f} -> {st.mean(e1):.3f}; P50 pinball (MAE / 2) {st.mean(e0) / 2:.3f} -> {st.mean(e1) / 2:.3f}; "
               f"RMSE {math.sqrt(st.mean(x * x for x in e0)):.3f} -> {math.sqrt(st.mean(x * x for x in e1)):.3f}; n {len(held)}.\n")
    out.append("Calibration by band of each model's own prediction (mean realized - predicted):\n")
    out.append("| group | band | n before / after | before | after | change in abs gap |\n|---|---|---|---|---|---|")
    worst = 0.0
    bands = ((-99, 1.0, "< 1"), (1.0, 2.0, "1-2"), (2.0, 3.0, "2-3"), (3.0, 4.0, "3-4"), (4.0, 99, ">= 4"))
    for grp in ("all hitters", "C", "SS"):
        sub = [h for h in held if grp == "all hitters" or h["b"] == grp]
        for lo, hi, lab in (bands if grp == "all hitters" else ((-99, 99, "all"),)):
            a = [h["war"] - h["cur"] for h in sub if lo <= h["cur"] < hi]
            b = [h["war"] - h["new"] for h in sub if lo <= h["new"] < hi]
            if len(a) >= 5 and len(b) >= 5:
                ch = abs(st.mean(b)) - abs(st.mean(a))
                if grp == "all hitters":
                    worst = max(worst, ch)
                out.append(f"| {grp} | {lab} | {len(a)} / {len(b)} | {st.mean(a):+.2f} | {st.mean(b):+.2f} | {ch:+.2f} |")
    cg0 = st.mean(h["war"] - h["cur"] for h in held if h["b"] == "C")
    cg1 = st.mean(h["war"] - h["new"] for h in held if h["b"] == "C")
    return {"mae0": st.mean(e0), "mae1": st.mean(e1), "worst": worst, "c0": cg0, "c1": cg1, "s": s_all, "se": se_s}
