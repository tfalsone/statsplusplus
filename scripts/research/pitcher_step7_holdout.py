"""Pitcher evaluation step 7: next-season WAR hold-out for established pitchers (R5). Research only, read-only.

For each league and each target season T whose previous season T-1 has a ratings snapshot, the spine is fitted on the
league's other seasons (T left out), and every MLB pitcher of T-1 is predicted for T:

    tool   spine peak WAR (saturated, shrunk bottom anchor) at his T-1 ratings, in his T-1 usage role, current stamina
    stat   weighted MLB WAR of his seasons through T-1 (weights 3, 3, 2, 1, most recent first; blended war / ra9war)
    blend  (1 - w) * tool + w * stat, w = stat_war_weight(0, career IP through T-1, cap) for caps 0 .. 1

Target: his blended WAR in T (pitchers with at least ``--min-ip`` innings in T). Reported per league and role: R^2 and
mean squared error of tool, stat and the blend for every cap, the cap with the lowest error overall and per career-IP
band, next to the current caps (SP 0.30, RP 0.15).

    python3 scripts/research/pitcher_step7_holdout.py [--data golden-pe8n] [--min-ip 30]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data.pitcher_spine_data import load_pitcher_seasons  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as pr  # noqa: E402
from statsplusplus.evaluation.constants import STAT_WAR_WEIGHT_CAP, STAT_WAR_WEIGHT_CAP_RP  # noqa: E402
from statsplusplus.evaluation.player_value import stat_war_weight  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
CAPS = tuple(round(0.05 * i, 2) for i in range(21))
IP_BANDS = ((0, 100), (100, 250), (250, 500), (500, 99999))
WEIGHTS = (3.0, 3.0, 2.0, 1.0)


def mlb_war(conn: sqlite3.Connection) -> tuple[dict[int, dict[int, float]], dict[int, dict[int, float]]]:
    """Per pitcher and season: blended WAR and IP at the top level (stints summed)."""
    war: dict[int, dict[int, float]] = defaultdict(dict)
    ip: dict[int, dict[int, float]] = defaultdict(dict)
    for pid, y, w, outs in conn.execute(
            """SELECT player_id, year, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(outs) FROM pitching_stats
               WHERE split_id = 1 AND league_id IS NULL GROUP BY 1, 2"""):
        war[int(pid)][int(y)] = float(w or 0)
        ip[int(pid)][int(y)] = float(outs or 0) / 3.0
    return war, ip


def r2(pred: list[float], y: list[float]) -> float:
    m = sum(y) / len(y)
    ss = sum((v - m) ** 2 for v in y)
    return 1.0 - sum((p - v) ** 2 for p, v in zip(pred, y)) / ss if ss else float("nan")


def mse(pred: list[float], y: list[float]) -> float:
    return sum((p - v) ** 2 for p, v in zip(pred, y)) / len(y)


def rows_for(lg: str, data: str, min_ip: float) -> list[dict[str, Any]]:
    d = eb.BASE / data / lg
    ctx = load_evaluation_context(d)
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    sd = load_pitcher_seasons(conn, ctx.ratings_scale)
    conn.row_factory = None
    assert sd is not None
    war, ip = mlb_war(conn)
    seasons = sorted({s.season for s in sd.seasons})
    out: list[dict[str, Any]] = []
    for t in seasons:
        if t - 1 not in seasons:
            continue
        space = pr.fit_pitcher_run_space([s for s in sd.seasons if s.season != t], movement_tool=sd.movement_tool,
                                         has_pbabip=sd.has_pbabip)
        if space is None:
            continue
        for s in (x for x in sd.seasons if x.season == t - 1):
            if ip[s.pid].get(t, 0.0) < min_ip:
                continue
            tools = pr.tools_of(s)
            tool = pr.peak_war(space, tools, s.sp, s.stamina)
            hist = [war[s.pid][y] for y in range(t - 1, t - 5, -1) if y in war[s.pid]]
            ws = WEIGHTS[:len(hist)]
            stat = sum(w * v for w, v in zip(ws, hist)) / sum(ws) if hist else None
            cip = sum(v for y, v in ip[s.pid].items() if y <= t - 1)
            out.append({"lg": lg, "t": t, "sp": s.sp, "tool": tool, "stat": stat, "cip": cip, "y": war[s.pid][t]})
    conn.close()
    return out


def report(rows: list[dict[str, Any]], label: str) -> None:
    for role in (True, False):
        sel = [r for r in rows if r["sp"] == role and r["stat"] is not None]
        if len(sel) < 20:
            continue
        y = [r["y"] for r in sel]
        cur = STAT_WAR_WEIGHT_CAP if role else STAT_WAR_WEIGHT_CAP_RP

        def blend(c: float, rs: list[dict[str, Any]]) -> list[float]:
            out = []
            for r in rs:
                w = stat_war_weight(0, r["cip"], cap=c)
                out.append((1 - w) * r["tool"] + w * r["stat"])
            return out
        errs = {c: mse(blend(c, sel), y) for c in CAPS}
        best = min(errs, key=lambda c: errs[c])
        band_best = []
        for lo, hi in IP_BANDS:
            b = [r for r in sel if lo <= r["cip"] < hi]
            if len(b) < 15:
                band_best.append(f"- ({len(b)})")
                continue
            by = [r["y"] for r in b]
            # the plain stat weight in this band (not the ramp): which mix predicts best
            e = {c: mse([(1 - c) * r["tool"] + c * r["stat"] for r in b], by) for c in CAPS}
            band_best.append(f"{min(e, key=lambda c: e[c]):.2f} ({len(b)})")
        print(f"| {label} | {'SP' if role else 'RP'} | {len(sel)} | {r2([r['tool'] for r in sel], y):.3f} | "
              f"{r2([r['stat'] for r in sel], y):.3f} | {r2(blend(cur, sel), y):.3f} (cap {cur:.2f}) | "
              f"{r2(blend(best, sel), y):.3f} (cap {best:.2f}) | {errs[cur]:.3f} -> {errs[best]:.3f} | " + " | ".join(band_best) + " |")


GRID = (0.15, 0.30, 0.45, 0.60, 0.75)


def cap_table(by_lg: dict[str, list[dict[str, Any]]]) -> None:
    """R^2 at the decision grid of caps per league and role, the pooled best cap (vMLB + PPL) and every league's loss
    against its own best cap at the pooled best (adoption rule: every loss <= .02)."""
    print("\n## R^2 of next-season WAR at fixed stat-WAR caps (ramped by career IP)\n")
    print("| league | role | n | " + " | ".join(f"cap {c:.2f}" for c in GRID) + " | own best cap (R^2) | loss at the pooled best |")
    print("|---|---|---|" + "---|" * len(GRID) + "---|---|")
    pooled = [r for lg in ("vmlb", "ppl") for r in by_lg.get(lg, [])]

    def r2_at(rs: list[dict[str, Any]], c: float) -> float:
        return r2([(1 - stat_war_weight(0, r["cip"], cap=c)) * r["tool"] + stat_war_weight(0, r["cip"], cap=c) * r["stat"]
                   for r in rs], [r["y"] for r in rs])
    for role in (True, False):
        pr_ = [r for r in pooled if r["sp"] == role and r["stat"] is not None]
        pbest = max(CAPS, key=lambda c: r2_at(pr_, c))
        for lg, rows in list(by_lg.items()) + [("vMLB + PPL", pooled)]:
            sel = [r for r in rows if r["sp"] == role and r["stat"] is not None]
            if len(sel) < 20:
                continue
            own = max(CAPS, key=lambda c: r2_at(sel, c))
            loss = r2_at(sel, own) - r2_at(sel, pbest)
            print(f"| {lg} | {'SP' if role else 'RP'} | {len(sel)} | " + " | ".join(f"{r2_at(sel, c):.3f}" for c in GRID) +
                  f" | {own:.2f} ({r2_at(sel, own):.3f}) | {loss:.3f} at {pbest:.2f} |")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", default="golden-pe8n")
    p.add_argument("--min-ip", type=float, default=30.0)
    a = p.parse_args()
    print(f"## Next-season WAR hold-out, established pitchers (spine fitted without the target season; target IP >= {a.min_ip:g})\n")
    print("R^2 of next-season WAR. 'best cap' minimizes the squared error of the ramped blend (stat_war_weight, IP-based);")
    print("per career-IP band: the plain stat weight with the lowest error (n).\n")
    print("| league (target seasons) | role | n | tool R^2 | stat R^2 | blend, current cap | blend, best cap | MSE current -> best | "
          + " | ".join(f"IP {lo}-{hi if hi < 99999 else '+'}" for lo, hi in IP_BANDS) + " |")
    print("|---|---|---|---|---|---|---|---|" + "---|" * len(IP_BANDS))
    allrows: list[dict[str, Any]] = []
    by_lg: dict[str, list[dict[str, Any]]] = {}
    for lg in LEAGUES:
        rows = rows_for(lg, a.data, a.min_ip)
        by_lg[lg] = rows
        allrows += [r for r in rows if lg != "emlb"]
        report(rows, f"{lg} ({', '.join(sorted({str(r['t']) for r in rows}))})")
    report(allrows, "vMLB + PPL pooled")
    cap_table(by_lg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
