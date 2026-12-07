#!/usr/bin/env python3
"""Runs -> WAR anchor sample corrections, measured one at a time (Step 1; report only, read-only).

The anchor's sample as ``calibrate._calibrate_run_space`` builds it (``anchor_study.anchor_sample``), with three switchable fixes added
cumulatively:

* S1 basis: season WAR per 600 PA (WAR x 600 / PA) against the 600-PA run total;
* S2 stints: stints of a season summed before the 300-PA floor (one row per player-season);
* S3 bucket: the evaluation bucket (``player_evaluation.bucket`` of the copy) instead of the listed position.

For each: n, spread-matched runs per win and replacement runs, ``sat_mid`` / ``sat_bot`` (median / p02 of the sample's WAR), r. On
S1 + S2 + S3 also OLS of WAR on runs (runs per win = 1 / slope) and the reverse regression (runs on WAR; runs per win = its slope).

    python3 scripts/research/anchor_sample_fix.py --tag golden-pos-T --out F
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
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
_POS = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "COF", 8: "CF", 9: "COF", 10: "1B"}
HITTER_BUCKETS = ("C", "SS", "2B", "3B", "CF", "COF", "1B")
BAT = ("ab", "h", "d", "t", "hr", "bb", "ibb", "hbp", "sf")


def sample(lg: str, tag: str, s1: bool, s2: bool, s3: bool) -> tuple[list[float], list[float], dict[str, Any]]:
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
    ev = {int(r["player_id"]): r["bucket"] for r in store.evaluation_records(conn)}
    if s2:
        q = ("SELECT r.*, p.pos, p.role, p.player_id, b.war, b.pa, " + ", ".join(f"b.{k}" for k in BAT)
             + " FROM latest_ratings r JOIN players p ON r.player_id = p.player_id JOIN (SELECT player_id, SUM(war) war, SUM(pa) pa, "
             + ", ".join(f"SUM({k}) {k}" for k in BAT) + " FROM mlb_batting_stats WHERE split_id = 1 AND year = ? GROUP BY player_id HAVING SUM(pa) >= 300) b"
             " ON b.player_id = p.player_id WHERE p.role NOT IN (11, 12, 13)")
    else:
        q = ("SELECT r.*, p.pos, p.role, p.player_id, b.war, b.pa, " + ", ".join(f"b.{k}" for k in BAT)
             + " FROM latest_ratings r JOIN players p ON r.player_id = p.player_id JOIN mlb_batting_stats b ON b.player_id = p.player_id AND b.split_id = 1"
             " WHERE b.pa >= 300 AND p.role NOT IN (11, 12, 13) AND b.year = ?")
    R, W = [], []
    for r in conn.execute(q, (year_hi,)):
        w = player_woba({k: r[k] for k in BAT}, rs.get("woba_weights") or {})
        if w is None or r["war"] is None:
            continue
        bk = _POS.get(int(r["pos"] or 0), "COF")
        if s3:
            b = ev.get(int(r["player_id"]))
            if b in HITTER_BUCKETS:
                bk = b

        def n(k: str) -> Any:
            return norm(r[k], scale)
        dt = {bk: (n("ifr") if bk in ("SS", "2B", "3B") else n("ofr")), "ifr": n("ifr"), "ofr": n("ofr"), "ife": n("ife"), "ifa": n("ifa"),
              "tdp": n("tdp"), "ofe": n("ofe"), "ofa": n("ofa"), "c_frm": n("c_frm"), "c_blk": n("c_blk"), "c_arm": n("c_arm")}
        parts = fr.total_runs(w, rs["lg_woba"], rs["woba_scale"], {"speed": n("speed"), "steal": n("steal")}, dt, bk,
                              br_curve=rs.get("br_curve"), def_curve=rs.get("def_curve"), positional_models=pmodels, pa=600, runs_per_win=9.5)
        R.append(parts["total_runs"])
        W.append(float(r["war"]) * (600.0 / float(r["pa"]) if s1 else 1.0))
    conn.close()
    return R, W, rs["anchor"]


def stats(R: list[float], W: list[float]) -> dict[str, float]:
    n = len(R)
    mr, mw = st.mean(R), st.mean(W)
    sr, sw = st.pstdev(R), st.pstdev(W)
    cov = sum((a - mr) * (b - mw) for a, b in zip(R, W)) / n
    r = cov / (sr * sw)
    b = cov / sr ** 2                     # WAR per run (OLS of WAR on runs)
    c = cov / sw ** 2                     # runs per WAR (runs on WAR)
    ws = sorted(W)
    res = sum((w - mw - b * (x - mr)) ** 2 for x, w in zip(R, W))
    se_b = math.sqrt(res / (n - 2) / (n * sr ** 2))
    rpw_sm = sr / sw
    return {"n": n, "r": r, "rpw_sm": rpw_sm, "repl_sm": mw * rpw_sm - mr, "rpw_ols": 1 / b, "rpw_ols_se": se_b / b ** 2,
            "repl_ols": mw / b - mr, "rpw_rev": c, "repl_rev": mw * c - mr, "sat_mid": st.median(ws), "sat_bot": ws[int(0.02 * n)]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-pos-T")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# Anchor sample corrections ({a.tag}; report only)\n", "Definitions in the header of `anchor_sample_fix.py`.\n",
           "| league | sample | n | r | runs per win (spread) | replacement runs | sat_mid | sat_bot |", "|---|---|---|---|---|---|---|---|"]
    tail = ["\nS1 + S2 + S3 sample, three estimators:\n", "| league | spread-matched runs per win / replacement | OLS WAR on runs: runs per win (se) / replacement | reverse (runs on WAR): runs per win / replacement |", "|---|---|---|---|"]
    for lg in LEAGUES:
        stored = None
        for lab, flags in (("none (as calibrate)", (False, False, False)), ("S1", (True, False, False)), ("S1 + S2", (True, True, False)), ("S1 + S2 + S3", (True, True, True))):
            R, W, anc = sample(lg, a.tag, *flags)
            s = stats(R, W)
            stored = anc
            out.append(f"| {lg} | {lab} | {s['n']} | {s['r']:.2f} | {s['rpw_sm']:.3f} | {s['repl_sm']:.2f} | {s['sat_mid']:.2f} | {s['sat_bot']:.2f} |")
        out.append(f"| {lg} | stored anchor | | | {stored['runs_per_win']} | {stored['replacement_runs']} | {stored.get('sat_mid')} | {stored.get('sat_bot')} |")
        tail.append(f"| {lg} | {s['rpw_sm']:.2f} / {s['repl_sm']:.2f} | {s['rpw_ols']:.2f} ({s['rpw_ols_se']:.2f}) / {s['repl_ols']:.2f} | {s['rpw_rev']:.2f} / {s['repl_rev']:.2f} |")
    Path(a.out).write_text("\n".join(out + tail) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
