#!/usr/bin/env python3
"""Catchers: workload confound, OOTP's implied positional runs, catcher defense composition, and a combined fielding + positional scale
(Report D; report only, read-only).

Hitters of the anchor season (PA >= 300) on an evaluated copy (``--tag``), one league per call. Facets from the real engine run on a scratch
copy (``anchor_reproduction.capture``). ``--step`` selects the part: 1 workload, 2 implied positional runs, 3 catcher defense composition,
4 the scale candidate (steps 2-4 live in ``catcher_steps.py``).

    python3 scripts/research/catcher_report.py --tag golden-i5 --league vmlb --step 1 --out F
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
import anchor_reproduction as ar  # noqa: E402
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

BUCKETS = ("C", "SS", "2B", "3B", "CF", "COF", "1B")


def se_of(x: list[float]) -> float:
    return st.pstdev(x) / math.sqrt(len(x)) if len(x) > 1 else float("nan")


def load(lg: str, tag: str) -> dict[str, Any]:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import facet_runs as fr
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    rs = ctx.run_space or {}
    anchor = rs["anchor"]
    rpw = float(anchor.get("runs_per_win") or 9.5)
    cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    got = ar.capture(ar._scratch(src, f"catch-{tag}", lg))
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ev = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    data, years = sc.seasons(conn, cur_year)
    t = years[-1]
    pit = {int(r[0]) for r in conn.execute("SELECT player_id FROM mlb_pitching_stats WHERE split_id = 1 AND year = ? AND ip >= 20", (t,))}
    # workload over the last three complete seasons, per qualified (300+ PA) hitter-season
    work: list[dict[str, Any]] = []
    for r in conn.execute("SELECT player_id, year, SUM(pa) pa, SUM(g) g, SUM(gs) gs, SUM(war) war FROM mlb_batting_stats WHERE split_id = 1 AND year BETWEEN ? AND ? "
                          "GROUP BY player_id, year HAVING SUM(pa) >= 300", (t - 2, t)):
        e = ev.get(int(r["player_id"]))
        if e is None or e["bucket"] not in BUCKETS or int(r["player_id"]) in pit:
            continue
        work.append({"b": e["bucket"], "pa": float(r["pa"]), "g": float(r["g"] or 0), "gs": float(r["gs"] or 0), "war": float(r["war"] or 0), "year": int(r["year"])})
    pop: list[dict[str, Any]] = []
    for r in conn.execute("SELECT player_id, SUM(war) w, SUM(pa) pa, SUM(g) g FROM mlb_batting_stats WHERE split_id = 1 AND year = ? GROUP BY player_id HAVING SUM(pa) >= 300", (t,)):
        pid = int(r["player_id"])
        e, g = ev.get(pid), got.get(pid)
        if e is None or g is None or e["bucket"] not in BUCKETS or pid in pit or r["w"] is None:
            continue
        sat = fr.saturate_war(fr.runs_to_war(g["total_tool"], anchor), anchor)
        pop.append({"pid": pid, "b": e["bucket"], "war": float(r["w"]), "pa": float(r["pa"]), "g": float(r["g"] or 0), "chain": sat, "g_": g})
    usage = (ctx.weights.raw.get("USAGE_FACTOR") or {}).get("H", {})
    return {"ctx": ctx, "anchor": anchor, "rpw": rpw, "t": t, "work": work, "pop": pop, "usage": usage, "src": src, "conn": conn, "ev": ev}


def step1(lg: str, d: dict[str, Any], out: list[str]) -> dict[str, float]:
    work, pop, t = d["work"], d["pop"], d["t"]
    out.append(f"\n## {lg}: workload (qualified = 300+ PA; seasons {t - 2}-{t}; calibration on {t})\n")
    out.append("| bucket | qualified seasons | PA per season | games | games started | WAR per season | WAR per 600 PA |\n|---|---|---|---|---|---|---|")
    groups = [("C", [w for w in work if w["b"] == "C"]), ("all other buckets", [w for w in work if w["b"] != "C"])] + \
             [(b, [w for w in work if w["b"] == b]) for b in BUCKETS if b != "C"]
    for lab, g in groups:
        if not g:
            continue
        out.append(f"| {lab} | {len(g)} | {st.mean(w['pa'] for w in g):.0f} | {st.mean(w['g'] for w in g):.0f} | {st.mean(w['gs'] for w in g):.0f} | "
                   f"{st.mean(w['war'] for w in g):.2f} | {sum(w['war'] for w in g) / sum(w['pa'] for w in g) * 600:.2f} |")
    allpa = st.mean(p["pa"] for p in pop)
    u = d["usage"]
    out.append(f"\nWhat the chain and the stored path assume: the chain prices every hitter at 600 PA of bat, a full-season baserunning, fielding (catcher defense curve scaled to 162 games, `calibrate`) and positional credit (a flat run value per bucket, no workload term). "
               f"The runs -> WAR anchor is fitted on the PA >= 300 hitters of {t} (mean {allpa:.0f} PA). The stored path multiplies realized year WAR by the usage factor `u` = {u.get('u', 'n/a')} (hitters, ONE value for all buckets). Neither is position-aware.\n")
    out.append("Band calibration of C against the saturated chain (realized - chain; chain bands as in `positional_reconcile`):\n")
    out.append("| basis | band | n | mean chain | mean realized | realized - chain | se | t |\n|---|---|---|---|---|---|---|---|")
    res: dict[str, float] = {}
    for basis in ("per qualified season", "per 600 PA", "per 162 games"):
        for lo, hi, lab in ((-99, 1.5, "< 1.5"), (1.5, 3.0, "1.5 - 3"), (3.0, 99, ">= 3"), (-99, 99, "all C")):
            g = [p for p in pop if p["b"] == "C" and lo <= p["chain"] < hi]
            if len(g) < 4:
                continue
            if basis == "per qualified season":
                real = [p["war"] for p in g]
            elif basis == "per 600 PA":
                real = [p["war"] / p["pa"] * 600 for p in g]
            else:
                real = [p["war"] / p["g"] * 162 for p in g]
            diff = [r - p["chain"] for r, p in zip(real, g)]
            m, s = st.mean(diff), se_of(diff)
            out.append(f"| {basis} | {lab} | {len(g)} | {st.mean(p['chain'] for p in g):.2f} | {st.mean(real):.2f} | {m:+.2f} | {s:.2f} | {m / s:+.1f} |")
            if lab == "all C":
                res[basis] = m
    for basis in ("per qualified season", "per 600 PA"):
        g = [p for p in pop if p["b"] != "C"]
        real = [p["war"] if basis == "per qualified season" else p["war"] / p["pa"] * 600 for p in g]
        diff = [r - p["chain"] for r, p in zip(real, g)]
        out.append(f"| {basis} | all other buckets | {len(g)} | {st.mean(p['chain'] for p in g):.2f} | {st.mean(real):.2f} | {st.mean(diff):+.2f} | {se_of(diff):.2f} | {st.mean(diff) / se_of(diff):+.1f} |")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--league", required=True)
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = [f"# Catchers, {a.league} ({a.tag}; report only)\n"]
    d = load(a.league, a.tag)
    import catcher_steps as cs
    if a.step == 1:
        step1(a.league, d, out)
    elif a.step == 2:
        cs.step2(a.league, d, out)
    elif a.step == 3:
        cs.step3(a.league, d, out)
    elif a.step == 4:
        r = cs.step4(a.league, d, out)
        out.append(f"\nRULE INPUTS: mae0={r['mae0']:.4f} mae1={r['mae1']:.4f} worst_band_shift={r['worst']:.3f} c_gap0={r['c0']:.3f} c_gap1={r['c1']:.3f} s={r['s']:.2f} se={r['se']:.2f}")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
