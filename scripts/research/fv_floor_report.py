"""FV with busts floored at replacement level (finalization Phase 4 step 2b; report only, read-only, nothing is built).

FV stays the mean of peak WAR on the one ladder (D9), but each outcome point counts as max(point, floor) in the mean, as surplus
already prices it. This script applies that to the stored outcome points of every prospect (hitters: the rebuilt distribution;
pitchers: ``player_outcome_points``) and reports the FV that results:

  floor 0.0   replacement level (the case asked for)
  floor -0.6  the FV-30 role (a sensitivity: busts keep a small negative)

The change in the grade is the difference of the ladder grade of the floored mean and of the plain mean on the same points, added to
the stored continuous FV (so the documented penalties stay); the tier is the continuous FV rounded to the nearest 5, as stored.

    python3 scripts/research/fv_floor_report.py [--tag golden-topend] [--out FILE]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import top_end_check as te  # noqa: E402
from statsplusplus.evaluation.constants import FV_SUB40_WAR_LADDER, FV_TO_PEAK_WAR_DEFAULT  # noqa: E402

NAMES = ("Konnor Griffin", "Bryce Curry", "Chad Nance", "Mauricio Sampayo")
FLOORS = (0.0, -0.6)
BANDS = ((0, 10), (10, 30), (30, 50), (50, 101))


def tier(x: float) -> int:
    return int(math.floor((x + 2.5) / 5.0) * 5)


def mean(x: list[float]) -> float:
    return sum(x) / len(x) if x else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-topend")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    Ls = {lg: te.Lg(a.tag, lg) for lg in te.LEAGUES}
    w = ["# FV with busts floored at replacement level (report only)\n",
         f"Evaluated copies `data/baselines/{a.tag}/<league>` (frozen baseline-s112 data, HEAD code). Prospects only (stat confidence < 0.5). "
         "Delta = ladder grade of the floored mean minus the plain mean on the same points; new FV = stored continuous FV + delta.\n"]
    w.append("## The sub-40 ladder in each league (why 2b carries the ladder fix)\n")
    w.append(f"Ladder WAR: FV 40 {FV_TO_PEAK_WAR_DEFAULT[40]}, 35 {FV_SUB40_WAR_LADDER[35]}, 30 {FV_SUB40_WAR_LADDER[30]}, 25 {FV_SUB40_WAR_LADDER[25]}, "
             f"FV 20 = the league's `sat_bot` (default {FV_SUB40_WAR_LADDER[20]}). The ladder is monotone only while `sat_bot` < {FV_SUB40_WAR_LADDER[25]}.\n")
    w.append("| league | hitter sat_bot | monotone | SP sat_bot (shrunk) | RP sat_bot (shrunk) | pitcher FV-20 clamp |")
    w.append("|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        sat = ((L.ctx.tool_weights or {}).get("pitcher_run_space") or {}).get("sat") or {}
        fl = L.war_floor()
        w.append(f"| {lg} | {fl} | {'yes' if fl is not None and fl < FV_SUB40_WAR_LADDER[25] else '**no**'} | "
                 f"{(sat.get('SP') or {}).get('sat_bot_shrunk')} | {(sat.get('RP') or {}).get('sat_bot_shrunk')} | yes (evaluation/fv.py) |")
    for floor in FLOORS:
        w.append(f"\n## Floor {floor:+.1f} WAR\n")
        w.append("Tier counts of prospects, before -> after (stored tier -> tier of the new continuous FV):\n")
        w.append("| league | type | <= 30 | 35 | 40 | 45 | 50 | 55 | 60+ | FV 50+ | FV 60+ |")
        w.append("|---|---|---|---|---|---|---|---|---|---|---|")
        moves: dict[str, list[tuple[dict[str, Any], float, float]]] = {}
        for lg, L in Ls.items():
            rows: list[tuple[dict[str, Any], float, float]] = []
            for r in L.pros:
                pts = L.points(r)
                if not pts or r["fv_continuous"] is None:
                    continue
                d = L.fv_of([(wt, max(v, floor)) for wt, v in pts], r["bucket"]) - L.fv_of(pts, r["bucket"])
                rows.append((r, r["fv_continuous"], r["fv_continuous"] + d))
            moves[lg] = rows
            for typ, hit in (("hitters", True), ("pitchers", False)):
                g = [(r, b, n) for r, b, n in rows if L.hitter(r) == hit]
                cells = []
                for lo, hi in ((0, 30), (35, 35), (40, 40), (45, 45), (50, 50), (55, 55), (60, 99)):
                    b = sum(1 for _, x, _ in g if lo <= tier(x) <= hi)
                    n = sum(1 for _, _, y in g if lo <= tier(y) <= hi)
                    cells.append(f"{b} -> {n}")
                b50, n50 = sum(1 for _, x, _ in g if tier(x) >= 50), sum(1 for _, _, y in g if tier(y) >= 50)
                b60, n60 = sum(1 for _, x, _ in g if tier(x) >= 60), sum(1 for _, _, y in g if tier(y) >= 60)
                w.append(f"| {lg} | {typ} | " + " | ".join(cells) + f" | {b50} -> {n50} | {b60} -> {n60} |")
        w.append("\nMean move in FV points (new - stored), by stored tier and by stored Bust % band:\n")
        w.append("| league | type | tier <= 30 | 35 | 40 | 45 | 50 | 55+ | Bust < 10 % | 10-30 | 30-50 | >= 50 % |")
        w.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for lg, L in Ls.items():
            for typ, hit in (("hitters", True), ("pitchers", False)):
                g = [(r, b, n) for r, b, n in moves[lg] if L.hitter(r) == hit]
                cells = []
                for lo, hi in ((0, 30), (35, 35), (40, 40), (45, 45), (50, 50), (55, 99)):
                    d = [n - b for r, b, n in g if lo <= tier(b) <= hi]
                    cells.append(f"{mean(d):+.1f} (n {len(d)})" if d else "-")
                for lo, hi in BANDS:
                    d = [n - b for r, b, n in g if lo <= (r["bust_pct"] or 0) < hi]
                    cells.append(f"{mean(d):+.1f} (n {len(d)})" if d else "-")
                w.append(f"| {lg} | {typ} | " + " | ".join(cells) + " |")
        w.append("\nHigh-ceiling cohort (Star % >= 20 or ceiling >= 65), mean FV before -> after:\n")
        w.append("| league | type | n | FV | FV 50+ before -> after |")
        w.append("|---|---|---|---|---|")
        for lg, L in Ls.items():
            for typ, hit in (("hitters", True), ("pitchers", False)):
                g = [(r, b, n) for r, b, n in moves[lg] if L.hitter(r) == hit and ((r["star_pct"] or 0) >= 20 or (r["ceiling"] or 0) >= 65)]
                if g:
                    w.append(f"| {lg} | {typ} | {len(g)} | {mean([b for _, b, _ in g]):.1f} -> {mean([n for _, _, n in g]):.1f} | "
                             f"{sum(1 for _, b, _ in g if tier(b) >= 50)} -> {sum(1 for _, _, n in g if tier(n) >= 50)} |")
        w.append("\nNamed cases and the ten biggest FV moves per league:\n")
        w.append("| league | player | age | level | pos | composite / ceiling | FV before -> after | tier | Bust % |")
        w.append("|---|---|---|---|---|---|---|---|---|")
        for lg, L in Ls.items():
            rows = moves[lg]
            sel = [t for t in rows if t[0]["name"] in NAMES] + sorted(rows, key=lambda t: -abs(t[2] - t[1]))[:10]
            seen: set[int] = set()
            for r, b, n in sel:
                if int(r["player_id"]) in seen:
                    continue
                seen.add(int(r["player_id"]))
                w.append(f"| {lg} | {r['name']} | {r['age']} | {r['level']} | {r['bucket']} | {r['composite']} / {r['ceiling']} | "
                         f"{b:.1f} -> {n:.1f} | {tier(b)} -> {tier(n)} | {te.f1(r['bust_pct'], 0)} |")
    out = a.out or eb.BASE / a.tag / "fv_floor_report.md"
    out.write_text("\n".join(w) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
