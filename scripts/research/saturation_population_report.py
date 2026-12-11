"""Saturation anchors: which population each tail is fitted on, against the documented one (read-only, report only).

Documented: ``sat_bot`` / ``sat_mid`` / ``sat_top`` are p02 / median / p98 of the league's full-time WAR seasons (hitters: the real
full-time hitter distribution; pitchers: full-time role players over the calibration years, SP = GS >= 50 % of G and IP >= 100, RP =
IP >= 40, blended war). This script replicates what ``calibrate`` fits and varies one difference at a time:

  hitters   as fitted: the latest complete season only (game year - 1), PA >= 300, one row per stint (a traded player counts as two
            part-seasons), players with ratings only; then summed stints, PA >= 400 / 500, the calibration window (last 3
            complete seasons), every stored season
  pitchers  as fitted: complete seasons with a matched end-of-season ratings snapshot (pitchers with a ratings row in it); then
            the same seasons without the ratings requirement, the calibration window, every stored season

    python3 scripts/research/saturation_population_report.py [--data baseline-s112] [--evaluated golden-topend]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data.pitcher_spine_data import load_pitcher_seasons  # noqa: E402
from statsplusplus.evaluation.constants import (  # noqa: E402
    CALIBRATION_YEARS, PITCHER_SAT_RP_MIN_IP, PITCHER_SAT_SP_MIN_IP,
)

LEAGUES = ("vmlb", "emlb", "ppl")


def q(x: Sequence[float]) -> tuple[float, float, float, int]:
    s = sorted(x)
    n = len(s)
    if n < 5:
        return (float("nan"),) * 3 + (n,)
    import statistics
    return s[int(0.02 * n)], statistics.median(s), s[min(n - 1, int(0.98 * n))], n


def cell(t: tuple[float, float, float, int]) -> str:
    return f"{t[0]:.2f} / {t[1]:.2f} / {t[2]:.2f} (n {t[3]})"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="baseline-s112")
    ap.add_argument("--evaluated", default="golden-topend")
    a = ap.parse_args()
    out = ["# Saturation anchors: fitted population vs the documented one\n",
           "p02 / median / p98 (n). 'stored' = the evaluated league's `tool_weights.json` (HEAD code on the frozen data).\n"]
    for lg in LEAGUES:
        conn = sqlite3.connect(f"file:{eb.BASE / a.data / 'frozen' / lg / 'league.db'}?mode=ro", uri=True)
        ctx = load_evaluation_context(eb.BASE / a.evaluated / lg)
        state = json.loads((eb.BASE / a.data / "frozen" / lg / "config" / "state.json").read_text())
        gy = int(state["year"])
        year_hi = gy - 1
        anchor = (ctx.run_space or {}).get("anchor") or {}
        out.append(f"\n## {lg} (game year {gy}; latest-season rule reads {year_hi}; calibration window {gy - CALIBRATION_YEARS}-{year_hi})\n")
        out.append("### Hitters\n")
        out.append(f"stored anchor: {anchor.get('sat_bot')} / {anchor.get('sat_mid')} / {anchor.get('sat_top')}\n")
        out.append("| population | p02 / median / p98 (n) |")
        out.append("|---|---|")
        rows = conn.execute("""SELECT b.player_id, b.year, b.war, b.pa FROM mlb_batting_stats b JOIN players p ON p.player_id=b.player_id
                               WHERE b.split_id=1 AND p.role NOT IN (11,12,13)""").fetchall()
        rated = {int(r[0]) for r in conn.execute("SELECT player_id FROM latest_ratings")}
        per_row = [(int(r[0]), int(r[1]), float(r[2] or 0), float(r[3] or 0)) for r in rows]
        summed: dict[tuple[int, int], list[float]] = {}
        for pid, y, w, pa in per_row:
            e = summed.setdefault((pid, y), [0.0, 0.0])
            e[0] += w
            e[1] += pa
        out.append(f"| as fitted: {year_hi} only, PA >= 300 per stint row, rated players | "
                   f"{cell(q([w for pid, y, w, pa in per_row if y == year_hi and pa >= 300 and pid in rated]))} |")
        out.append(f"| {year_hi} only, PA >= 300, stints summed | {cell(q([v[0] for (pid, y), v in summed.items() if y == year_hi and v[1] >= 300]))} |")
        for thr in (400, 500):
            out.append(f"| {year_hi} only, PA >= {thr}, stints summed | {cell(q([v[0] for (pid, y), v in summed.items() if y == year_hi and v[1] >= thr]))} |")
        win = range(gy - CALIBRATION_YEARS, gy)
        for thr in (300, 500):
            out.append(f"| calibration window, PA >= {thr}, stints summed | {cell(q([v[0] for (pid, y), v in summed.items() if y in win and v[1] >= thr]))} |")
        out.append(f"| every stored season, PA >= 500, stints summed | {cell(q([v[0] for v in summed.values() if v[1] >= 500]))} |")

        out.append("\n### Pitchers (blended war / ra9war)\n")
        sat = ((ctx.tool_weights or {}).get("pitcher_run_space") or {}).get("sat") or {}
        data = load_pitcher_seasons(conn, ctx.ratings_scale)
        prow = conn.execute("""SELECT player_id, year, SUM(outs)/3.0, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(g), SUM(gs)
                               FROM mlb_pitching_stats WHERE split_id=1 GROUP BY 1, 2""").fetchall()
        out.append("| role | stored (p02 shrunk / own, median, p98) | fitted population: seasons with a snapshot and ratings | same seasons, ratings not required | calibration window | every stored season |")
        out.append("|---|---|---|---|---|---|")
        for role, thr in (("SP", PITCHER_SAT_SP_MIN_IP), ("RP", PITCHER_SAT_RP_MIN_IP)):
            def sel(r: tuple, years: Sequence[int] | None) -> bool:
                pid, y, ip, war, g, gs = r
                is_sp = g and gs >= 0.5 * g
                return (years is None or y in years) and ip >= thr and (is_sp if role == "SP" else not is_sp)
            fit_years = set(data.snapshots) if data else set()
            fit = [s.war for s in (data.seasons if data else []) if (s.sp if role == "SP" else not s.sp) and s.ip >= thr]
            s_ = sat.get(role) or {}
            stored = (f"{s_.get('sat_bot_shrunk')} / {s_.get('sat_bot')}, {s_.get('sat_mid')}, {s_.get('sat_top')} ({s_.get('source')}, n {s_.get('n')})"
                      if s_ else "-")
            out.append(f"| {role} | {stored} | {cell(q(fit))} | {cell(q([r[3] for r in prow if sel(r, sorted(fit_years))]))} | "
                       f"{cell(q([r[3] for r in prow if sel(r, list(win))]))} | {cell(q([r[3] for r in prow if sel(r, None)]))} |")
    path = eb.BASE / a.evaluated / "saturation_population.md"
    path.write_text("\n".join(out) + "\n")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
