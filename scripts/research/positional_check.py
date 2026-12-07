#!/usr/bin/env python3
"""Positional run values against realized WAR on the pooled anchor (finalization Phase 4; report only).

For hitters with 300+ PA in each of the last three complete seasons, per bucket: realized WAR minus the anchor chain's WAR
for the same player-season, where the chain's run total is the anchor's own definition (bat runs from the season's observed
wOBA at 600 PA, plus the tool-based baserunning, fielding and positional runs the engine computed). The chain is
``runs_to_war`` with the league's (pooled) anchor, unsaturated, as the anchor is solved. A bucket whose residual has the same
sign in all three leagues and exceeds the season-to-season spread of its own seasonal means is a candidate for a positional
change; anything else is noise.

    python3 scripts/research/positional_check.py --tag golden-fix2 --out F
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor_reproduction as ar  # noqa: E402
import eval_baseline as eb  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402


def league(lg: str, tag: str) -> dict[str, dict[str, Any]]:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import facet_runs as fr
    from statsplusplus.evaluation.woba import player_woba
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    rs = ctx.run_space or {}
    anchor, wts = rs.get("anchor") or {}, rs.get("woba_weights") or {}
    lg_w, sc = rs.get("lg_woba", 0.320), rs.get("woba_scale", 1.28)
    year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    seasons = [year - 3, year - 2, year - 1]
    got = ar.capture(ar._scratch(src, f"pos-{tag}", lg))
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ev = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    out: dict[str, dict[int, list[float]]] = {}
    for r in conn.execute("SELECT * FROM mlb_batting_stats WHERE split_id = 1 AND pa >= 300 AND year BETWEEN ? AND ?", (seasons[0], seasons[-1])):
        pid = int(r["player_id"])
        e, g = ev.get(pid), got.get(pid)
        if e is None or g is None or e["bucket"] not in ar.HITTER_BUCKETS or r["war"] is None:
            continue
        w = player_woba({k: r[k] for k in ("ab", "h", "d", "t", "hr", "bb", "ibb", "hbp", "sf")}, wts)
        if w is None:
            continue
        total = fr.bat_runs(w, lg_w, sc, 600.0) + g["br_tool"] + g["fld_tool"] + g["pos"]
        out.setdefault(e["bucket"], {}).setdefault(int(r["year"]), []).append(float(r["war"]) - fr.runs_to_war(total, anchor))
    conn.close()
    res = {}
    for b, by_year in out.items():
        means = [st.mean(v) for y, v in sorted(by_year.items()) if len(v) >= 5]
        allv = [x for v in by_year.values() for x in v]
        res[b] = {"n": len(allv), "mean": st.mean(allv), "by_year": [round(st.mean(v), 2) for _, v in sorted(by_year.items())],
                  "sd_seasons": st.pstdev(means) if len(means) >= 2 else float("nan"), "rpw": float(anchor.get("runs_per_win") or 9.5)}
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-fix2")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    data = {lg: league(lg, a.tag) for lg in ("vmlb", "emlb", "ppl")}
    w = [f"# Realized WAR minus the anchor chain, by position, last three complete seasons ({a.tag})\n",
         "Residual = realized WAR - runs_to_war(observed-wOBA bat runs + tool baserunning + tool fielding + positional runs). Seasons oldest first. "
         "`noise` = SD of the seasonal bucket means. A candidate needs the same sign in all three leagues AND |mean| > noise in each.\n",
         "| bucket | league | n | mean WAR | by season | noise | runs (x runs per win) |", "|---|---|---|---|---|---|---|"]
    buckets = sorted({b for d in data.values() for b in d})
    cand = []
    for b in buckets:
        signs, ok = [], True
        for lg in ("vmlb", "emlb", "ppl"):
            d = data[lg].get(b)
            if not d or d["n"] < 25:
                w.append(f"| {b} | {lg} | {d['n'] if d else 0} | n too small | | | |")
                ok = False
                continue
            w.append(f"| {b} | {lg} | {d['n']} | {d['mean']:+.2f} | {d['by_year']} | {d['sd_seasons']:.2f} | {d['mean'] * d['rpw']:+.1f} |")
            signs.append(d["mean"] > 0)
            ok = ok and abs(d["mean"]) > d["sd_seasons"]
        if ok and len(signs) == 3 and len(set(signs)) == 1:
            cand.append(b)
    w.append(f"\nCandidates on the raw residual (same sign in all three leagues and above the seasonal noise in each): {cand or 'none'}.\n")
    # The raw residual carries the league-wide level of the anchor (the chain's replacement level); the position effect is the
    # residual minus the league's overall mean over all positions (PA-weighted by player-seasons).
    overall = {lg: (sum(d["n"] * d["mean"] for d in data[lg].values()) / sum(d["n"] for d in data[lg].values())) for lg in data}
    w.append("Position-relative residual (bucket mean minus the league's overall mean; overall mean " +
             ", ".join(f"{lg} {m:+.2f}" for lg, m in overall.items()) + "):\n")
    w.append("| bucket | vmlb | emlb | ppl | same sign / above noise in each |\n|---|---|---|---|---|")
    cand2 = []
    for b in buckets:
        cells, signs, ok = [], [], True
        for lg in ("vmlb", "emlb", "ppl"):
            d = data[lg].get(b)
            if not d or d["n"] < 25:
                cells.append("n too small")
                ok = False
                continue
            v = d["mean"] - overall[lg]
            cells.append(f"{v:+.2f} ({d['sd_seasons']:.2f})")
            signs.append(v > 0)
            ok = ok and abs(v) > d["sd_seasons"]
        good = ok and len(signs) == 3 and len(set(signs)) == 1
        if good:
            cand2.append(b)
        w.append(f"| {b} | {' | '.join(cells)} | {'yes' if good else 'no'} |")
    w.append(f"\nCandidates on the position-relative residual: {cand2 or 'none'}.\n")
    Path(a.out).write_text("\n".join(w) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
