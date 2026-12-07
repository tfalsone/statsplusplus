#!/usr/bin/env python3
"""Ratings -> WAR residual spread around the anchor's prediction (Step 3; report only, read-only).

Hitters (dump of ``pos_prototype_dump.py`` for ``--tag``): residual = realized WAR per 600 PA - chain WAR at current ratings
(tool-only run total through the copy's anchor and ``saturate_war``), per hitter-season (300+ PA, t-2..t) and averaged per player.
Starters (the copy's DB): residual = realized season WAR (war / ra9war blend, 100+ IP, GS >= 10) - stored ``tool_war`` (the spine at
current ratings and role), per season and per player.

Season noise removed (method): within-player variance of the residuals (players with 2+ seasons, unbiased, pooled) is the season-noise
variance s_s^2; the between-player variance of the per-player mean residual is s_p^2 + s_s^2 / k, so the talent residual variance is
s_p^2 = var(mean residual) - mean(s_s^2 / k_i), floored at 0. ``--json`` writes {league: {"H": s_p, "SP": s_p}} for
``star_check_gate.py --residual-json``.

    python3 scripts/research/residual_spread.py --tag golden-pos-Treg --dumps DIR --out F --json F2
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
import star_check as sc  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
BUCKETS = ("C", "SS", "2B", "3B", "CF", "COF", "1B")


def decompose(by: dict[str, list[float]]) -> dict[str, float]:
    seasons = [x for v in by.values() for x in v]
    multi = [v for v in by.values() if len(v) >= 2]
    num = sum(sum((x - st.mean(v)) ** 2 for x in v) for v in multi)
    den = sum(len(v) - 1 for v in multi)
    s_s2 = num / den if den else float("nan")
    means = [st.mean(v) for v in by.values()]
    var_m = st.pvariance(means)
    s_p2 = var_m - st.mean([s_s2 / len(v) for v in by.values()])
    return {"n_seasons": len(seasons), "n_players": len(by), "sd_season": st.pstdev(seasons), "mean": st.mean(seasons),
            "sd_player_mean": math.sqrt(var_m), "sd_noise": math.sqrt(s_s2), "sd_talent": math.sqrt(max(0.0, s_p2))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-pos-Treg")
    ap.add_argument("--dumps", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    out = [f"# Ratings -> WAR residual spread ({a.tag}; report only)\n", "Definitions and the season-noise method in the header of `residual_spread.py`.\n"]
    res_json: dict[str, dict[str, float]] = {}
    out.append("| league | type | seasons / players | mean residual | SD per season | SD of the per-player mean | season-noise SD | talent residual SD (noise removed) |")
    out.append("|---|---|---|---|---|---|---|---|")
    bands_out: list[str] = []
    for lg in LEAGUES:
        d = json.loads((Path(a.dumps) / f"{a.tag}_{lg}.json").read_text())
        P = d["players"]
        by: dict[str, list[float]] = {}
        rows = []
        for pid, _y, war, pa in d["seasons"]:
            p = P.get(str(pid))
            if p is None or "chain" not in p or p["bucket"] not in BUCKETS:
                continue
            r = war * 600.0 / pa - p["chain"]
            by.setdefault(str(pid), []).append(r)
            rows.append((p["chain"], p.get("stat_confidence") or 0.0, r))
        h = decompose(by)
        res_json.setdefault(lg, {})["H"] = round(h["sd_talent"], 3)
        out.append(f"| {lg} | hitters (per 600 PA) | {h['n_seasons']} / {h['n_players']} | {h['mean']:+.2f} | {h['sd_season']:.2f} | {h['sd_player_mean']:.2f} | {h['sd_noise']:.2f} | {h['sd_talent']:.2f} |")
        bands_out.append(f"\n{lg} hitters, residual by prediction band and stat confidence (per season):\n")
        bands_out.append("| group | n | mean residual | SD |\n|---|---|---|---|")
        for lo, hi, lab in ((-99, 1.0, "prediction < 1"), (1.0, 2.0, "1-2"), (2.0, 3.0, "2-3"), (3.0, 4.0, "3-4"), (4.0, 99, ">= 4")):
            g = [r for c, _, r in rows if lo <= c < hi]
            if len(g) >= 5:
                bands_out.append(f"| {lab} | {len(g)} | {st.mean(g):+.2f} | {st.pstdev(g):.2f} |")
        for lo, hi, lab in ((0.0, 0.5, "stat confidence < .5"), (0.5, 0.8, ".5-.8"), (0.8, 1.01, ">= .8")):
            g = [r for _, s, r in rows if lo <= s < hi]
            if len(g) >= 5:
                bands_out.append(f"| {lab} | {len(g)} | {st.mean(g):+.2f} | {st.pstdev(g):.2f} |")
        # starters
        src = (eb.BASE / a.tag / lg).resolve()
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        ev = {int(r["player_id"]): r for r in store.evaluation_records(conn) if r["bucket"] == "SP"}
        cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
        _, years = sc.seasons(conn, cur_year)
        t = years[-1]
        bys: dict[str, list[float]] = {}
        for pid, y, war, ip, gs in conn.execute(
                "SELECT player_id, year, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(outs) / 3.0, SUM(gs) FROM mlb_pitching_stats WHERE split_id = 1 "
                "AND year BETWEEN ? AND ? GROUP BY 1, 2 HAVING SUM(outs) >= 300 AND SUM(gs) >= 10", (t - 2, t)):
            e = ev.get(int(pid))
            if e is None or e["tool_war"] is None:
                continue
            bys.setdefault(str(pid), []).append(float(war) - float(e["tool_war"]))
        conn.close()
        if len(bys) >= 20:
            s = decompose(bys)
            res_json[lg]["SP"] = round(s["sd_talent"], 3)
            out.append(f"| {lg} | starters (per season) | {s['n_seasons']} / {s['n_players']} | {s['mean']:+.2f} | {s['sd_season']:.2f} | {s['sd_player_mean']:.2f} | {s['sd_noise']:.2f} | {s['sd_talent']:.2f} |")
    out += bands_out
    if a.json:
        Path(a.json).write_text(json.dumps(res_json, indent=1))
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
