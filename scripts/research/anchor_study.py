#!/usr/bin/env python3
"""Runs -> WAR anchor: spread matching against regression (Step 5; report only, read-only).

Per league on an evaluated copy (``--tag``):

1  The anchor's own sample, rebuilt as ``calibrate._calibrate_run_space`` builds it: ``mlb_batting_stats`` rows of the latest complete
   season (state year - 1) with 300+ PA (one row per stint, not summed), bucket from the listed position (``players.pos`` / role),
   run total = bat runs from the row's OBSERVED wOBA at 600 PA + tool baserunning + tool fielding (current ratings, the copy's curves)
   + positional runs (at 9.5 runs per win, as calibrate builds them). The spread-matched runs per win (SD of runs / SD of WAR) is
   checked against the stored anchor. Then OLS of season WAR on the same totals: slope b, runs per win 1 / b (se by the delta method), r.
2  The chain's tool-only run total (``pos_prototype_dump.py`` dump of the same copy) against realized WAR: OLS over hitter-seasons with
   300+ PA in t-2..t, and with WAR averaged over each player's qualified seasons (one row per player).

    python3 scripts/research/anchor_study.py --tag golden-pos-T --dumps /tmp/pp --out F
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
_POS = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "COF", 8: "CF", 9: "COF", 10: "1B"}


def ols(x: list[float], y: list[float]) -> dict[str, float]:
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    b = sxy / sxx
    res = sum((c - my - b * (a - mx)) ** 2 for a, c in zip(x, y))
    se = math.sqrt(res / (n - 2) / sxx)
    return {"n": n, "b": b, "se": se, "r": sxy / math.sqrt(sxx * syy), "rpw": 1 / b, "rpw_se": se / b ** 2,
            "rpw_sm": st.pstdev(x) / st.pstdev(y), "repl": my / b - mx}


def anchor_sample(lg: str, tag: str) -> tuple[list[float], list[float], dict[str, Any]]:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.config.ratings import norm
    from statsplusplus.evaluation import facet_runs as fr
    from statsplusplus.evaluation.woba import player_woba
    from statsplusplus.utils.positions import load_positional_models
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    rs = ctx.run_space or {}
    scale = ctx.ratings_scale
    pmodels = load_positional_models(ctx.weights)
    year_hi = int(json.loads((src / "config" / "state.json").read_text())["year"]) - 1
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    q = """SELECT r.*, p.pos, p.role, p.player_id, b.war, b.ab, b.h, b.d, b.t, b.hr, b.bb, b.ibb, b.hbp, b.sf
           FROM latest_ratings r JOIN players p ON r.player_id = p.player_id
           JOIN mlb_batting_stats b ON b.player_id = p.player_id AND b.split_id = 1
           WHERE b.pa >= 300 AND p.role NOT IN (11, 12, 13) AND b.year = ?"""
    R, W = [], []
    for r in conn.execute(q, (year_hi,)):
        w = player_woba({k: r[k] for k in ("ab", "h", "d", "t", "hr", "bb", "ibb", "hbp", "sf")}, rs.get("woba_weights") or {})
        if w is None or r["war"] is None:
            continue
        bk = _POS.get(int(r["pos"] or 0), "COF")

        def n(k: str) -> Any:
            return norm(r[k], scale)
        dt = {bk: (n("ifr") if bk in ("SS", "2B", "3B") else n("ofr")), "ifr": n("ifr"), "ofr": n("ofr"), "ife": n("ife"), "ifa": n("ifa"),
              "tdp": n("tdp"), "ofe": n("ofe"), "ofa": n("ofa"), "c_frm": n("c_frm"), "c_blk": n("c_blk"), "c_arm": n("c_arm")}
        parts = fr.total_runs(w, rs["lg_woba"], rs["woba_scale"], {"speed": n("speed"), "steal": n("steal")}, dt, bk,
                              br_curve=rs.get("br_curve"), def_curve=rs.get("def_curve"), positional_models=pmodels, pa=600, runs_per_win=9.5)
        R.append(parts["total_runs"])
        W.append(float(r["war"]))
    conn.close()
    return R, W, rs["anchor"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-pos-T")
    ap.add_argument("--dumps", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# Runs -> WAR anchor: spread matching vs regression ({a.tag}; report only)\n", "Definitions in the header of `anchor_study.py`.\n",
           "| league | sample | n | stored runs per win | spread-matched (rebuilt) | OLS runs per win (se) | r | OLS replacement runs | stored replacement runs |",
           "|---|---|---|---|---|---|---|---|---|"]
    for lg in LEAGUES:
        R, W, anc = anchor_sample(lg, a.tag)
        o = ols(R, W)
        out.append(f"| {lg} | anchor sample (season {json.loads((eb.BASE / a.tag / lg / 'config' / 'state.json').read_text())['year'] - 1}, observed bat at 600 PA) | {o['n']} | {anc['runs_per_win']} | "
                   f"{o['rpw_sm']:.3f} | {o['rpw']:.2f} ({o['rpw_se']:.2f}) | {o['r']:.2f} | {o['repl']:.2f} | {anc['replacement_runs']} |")
        d = json.loads((Path(a.dumps) / f"{a.tag}_{lg}.json").read_text())
        P = d["players"]
        seas = [(str(pid), war) for pid, _, war, _ in d["seasons"] if str(pid) in P and "total" in P[str(pid)]]
        o2 = ols([P[p]["total"] for p, _ in seas], [w for _, w in seas])
        out.append(f"| {lg} | chain tool-only total, hitter-seasons t-2..t | {o2['n']} | | {o2['rpw_sm']:.3f} | {o2['rpw']:.2f} ({o2['rpw_se']:.2f}) | {o2['r']:.2f} | {o2['repl']:.2f} | |")
        byp: dict[str, list[float]] = {}
        for p, w in seas:
            byp.setdefault(p, []).append(w)
        o3 = ols([P[p]["total"] for p in byp], [st.mean(v) for v in byp.values()])
        out.append(f"| {lg} | chain tool-only total, WAR averaged per player | {o3['n']} | | {o3['rpw_sm']:.3f} | {o3['rpw']:.2f} ({o3['rpw_se']:.2f}) | {o3['r']:.2f} | {o3['repl']:.2f} | |")
    out.append("\nUnder errors in the run total (current ratings for past seasons, the tool projection for everyone), OLS of WAR on runs is attenuated: "
               "1 / b over-states runs per win by about 1 / r^2 relative to a noise-free slope; spread matching instead equals 1 / (b / r).")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
