#!/usr/bin/env python3
"""Plateau-aware fielding curve: shared knee and per-position prior slopes (Step F1-F2; report only, read-only).

Calibration samples as ``calibrate._calibrate_run_space`` builds them (``fielding_stats`` joined to current ratings, seasons
state year - 2 .. state year - 1; C 250+ IP and 20+ games with framing, SS / 2B / 3B 400+ IP and 40+ games, CF / COF 250+ IP and 40+
games; runs scaled to 162 games). Targets after Step 2a: ZR (infield), ZR + arm (outfield), framing + ZR (catcher). The blend weights
are the ones ``facet_runs.calibrate_multitool_curve`` derives from these targets with the calibrate priors; the centre is the mean
blended grade of the league's players in that bucket (``player_evaluation.bucket``), as ``calibrate._bucket_center`` centres it.

F1  For each knee k on the grid {5, 7.5, 10, 12.5, 15}, every (league, position) cell is fitted with runs = a + b * clip(x, -k, k),
    x = grade - centre; SSE summed per league and pooled over vMLB + PPL. Rule: the pooled best knee is used only if vMLB's and PPL's own
    best knees are within one grid step of it.
F2  At the chosen knee: per league and position, the in-band OLS slope (|x| <= k), the prior (the same slope pooled over vMLB + PPL),
    w = n / (n + 40) and the shrunk slope. eMLB uses the prior and does not enter it.

    python3 scripts/research/knee_fit.py --tag golden-i5 --out F [--json F2]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

GRID = (5.0, 7.5, 10.0, 12.5, 15.0)
POSITIONS = ("C", "SS", "2B", "3B", "CF", "COF")
CODES = {"C": (2,), "SS": (6,), "2B": (4,), "3B": (5,), "CF": (8,), "COF": (7, 9)}
TOOLS = {"C": ("c_frm", "c_blk", "c_arm"), "SS": ("ifr", "ife", "ifa", "tdp"), "2B": ("ifr", "ife", "ifa", "tdp"),
         "3B": ("ifr", "ife", "ifa", "tdp"), "CF": ("ofr", "ofe", "ofa"), "COF": ("ofr", "ofe", "ofa")}
PRIORS = {"C": {"c_frm": 0.5, "c_blk": 0.35, "c_arm": 0.15},
          "SS": {"ifr": 0.40, "ife": 0.22, "ifa": 0.26, "tdp": 0.12}, "2B": {"ifr": 0.42, "ife": 0.24, "ifa": 0.18, "tdp": 0.16},
          "3B": {"ifr": 0.25, "ife": 0.32, "ifa": 0.28, "tdp": 0.15},
          "CF": {"ofr": 0.55, "ofe": 0.25, "ofa": 0.20}, "COF": {"ofr": 0.55, "ofe": 0.28, "ofa": 0.17}}
SHRINK = {"C": 0.6}          # the calibrate shrink argument (only feeds the weights' fit call; the slope is refitted here)
PRIOR_STRENGTH = 40.0


def samples(lg: str, tag: str) -> dict[str, list[tuple[float, float]]]:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.config.ratings import norm_continuous
    from statsplusplus.evaluation import facet_runs as fr
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    scale = ctx.ratings_scale
    year_hi = int(json.loads((src / "config" / "state.json").read_text())["year"]) - 1
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    bucket = {int(r["player_id"]): r["bucket"] for r in store.evaluation_records(conn)}
    lr = {int(r["player_id"]): r for r in conn.execute("SELECT * FROM latest_ratings")}
    out: dict[str, list[tuple[float, float]]] = {}
    for bk in POSITIONS:
        ip_min, g_min = (250, 20) if bk == "C" else ((400, 40) if bk in ("SS", "2B", "3B") else (250, 40))
        extra = " AND f.framing IS NOT NULL" if bk == "C" else " AND f.zr IS NOT NULL"
        q = (f"SELECT f.player_id, f.g, f.zr, f.arm, f.framing FROM fielding_stats f JOIN latest_ratings r ON r.player_id = f.player_id "
             f"WHERE f.position IN ({','.join(map(str, CODES[bk]))}) AND f.ip >= ? AND f.year BETWEEN ? AND ?{extra}")
        trows, obs = [], []
        for x in conn.execute(q, (ip_min, year_hi - 1, year_hi)):
            g = x["g"] or 0
            if g < g_min:
                continue
            s = 162.0 / g
            r = lr[int(x["player_id"])]
            tr = {k: norm_continuous(r[k], scale) for k in TOOLS[bk]}
            if bk != "C" and any(v is None for v in tr.values()):
                continue
            zr, arm, frm = x["zr"] or 0.0, x["arm"] or 0.0, x["framing"] or 0.0
            y = (frm + zr) if bk == "C" else (zr + (arm if bk in ("CF", "COF") else 0.0))
            trows.append(tr)
            obs.append(y * s)
        tools = fr.CATCHER_DEF_TOOLS if bk == "C" else (fr.OUTFIELD_DEF_TOOLS if bk in ("CF", "COF") else fr.INFIELD_DEF_TOOLS)
        cur = fr.calibrate_multitool_curve(tools, trows, obs, shrink=SHRINK.get(bk, 0.55), weight_prior=PRIORS[bk], prior_strength=PRIOR_STRENGTH)
        if not cur:
            continue
        w = cur["weights"]
        pop = [fr._blended_def_grade({k: norm_continuous(r[k], scale) for k in TOOLS[bk]}, w) for pid, r in lr.items() if bucket.get(pid) == bk]
        pop = [g for g in pop if g is not None]
        if not pop:
            continue
        centre = sum(pop) / len(pop)
        pts = []
        for tr, y in zip(trows, obs):
            g = fr._blended_def_grade(tr, w)
            if g is not None:
                pts.append((g - centre, y))
        out[bk] = pts
    conn.close()
    return out


def fit_clip(pts: list[tuple[float, float]], k: float) -> float:
    xs = [max(-k, min(k, x)) for x, _ in pts]
    ys = [y for _, y in pts]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    a = my - b * mx
    return sum((y - a - b * x) ** 2 for x, y in zip(xs, ys))


def inband(pts: list[tuple[float, float]], k: float) -> tuple[float, int]:
    sel = [(x, y) for x, y in pts if abs(x) <= k]
    n = len(sel)
    if n < 3:
        return 0.0, n
    mx, my = sum(x for x, _ in sel) / n, sum(y for _, y in sel) / n
    sxx = sum((x - mx) ** 2 for x, _ in sel)
    return (sum((x - mx) * (y - my) for x, y in sel) / sxx if sxx else 0.0), n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    S = {lg: samples(lg, a.tag) for lg in ("vmlb", "ppl", "emlb")}
    out = [f"# Plateau-aware fielding curve: knee and prior slopes ({a.tag}; report only)\n", "Definitions in the header of `knee_fit.py`.\n"]
    out.append("Calibration samples (seasons): " + "; ".join(f"{lg} " + ", ".join(f"{bk} {len(p)}" for bk, p in s.items()) for lg, s in S.items()) + ".\n")
    out.append("## F1. SSE of runs = a + b x clip(grade - centre, -k, k), summed over the league's positions\n")
    out.append("| knee k | vMLB | PPL | pooled vMLB + PPL | eMLB (ref) |\n|---|---|---|---|---|")
    sse = {lg: {k: sum(fit_clip(p, k) for p in S[lg].values() if len(p) >= 8) for k in GRID} for lg in S}
    for k in GRID:
        out.append(f"| {k:g} | {sse['vmlb'][k]:.0f} | {sse['ppl'][k]:.0f} | {sse['vmlb'][k] + sse['ppl'][k]:.0f} | {sse['emlb'][k]:.0f} |")
    best = {lg: min(GRID, key=lambda k: sse[lg][k]) for lg in S}
    pooled = min(GRID, key=lambda k: sse["vmlb"][k] + sse["ppl"][k])
    step = {k: i for i, k in enumerate(GRID)}
    ok = abs(step[best["vmlb"]] - step[pooled]) <= 1 and abs(step[best["ppl"]] - step[pooled]) <= 1
    out.append(f"\nBest knee: pooled {pooled:g}, vMLB {best['vmlb']:g}, PPL {best['ppl']:g}, eMLB {best['emlb']:g} (reference). Rule (both within one grid step of the pooled): {'HOLDS' if ok else 'FAILS'}.\n")
    out.append("Per position, SSE at each knee (vMLB + PPL):\n")
    out.append("| position | " + " | ".join(f"k {k:g}" for k in GRID) + " | best |\n|---|" + "---|" * len(GRID) + "---|")
    for bk in POSITIONS:
        row = {k: sum(fit_clip(S[lg][bk], k) for lg in ("vmlb", "ppl") if len(S[lg].get(bk, [])) >= 8) for k in GRID}
        out.append(f"| {bk} | " + " | ".join(f"{row[k]:.0f}" for k in GRID) + f" | {min(GRID, key=lambda k: row[k]):g} |")
    k = pooled
    res: dict[str, Any] = {"knee": k, "rule": ok, "prior": {}, "slopes": {}}
    out.append(f"\n## F2. In-band slopes at knee {k:g} (runs per grade point; w = n / (n + 40))\n")
    out.append("| position | prior (pooled vMLB + PPL, n) | vMLB own (n) -> shrunk | PPL own (n) -> shrunk | eMLB own (n) -> shrunk |\n|---|---|---|---|---|")
    for bk in POSITIONS:
        prior, pn = inband([p for lg in ("vmlb", "ppl") for p in S[lg].get(bk, [])], k)
        res["prior"][bk] = round(prior, 4)
        cells = []
        for lg in ("vmlb", "ppl", "emlb"):
            own, n = inband(S[lg].get(bk, []), k)
            w = n / (n + PRIOR_STRENGTH)
            sh = w * own + (1 - w) * prior
            res["slopes"].setdefault(lg, {})[bk] = round(sh, 4)
            cells.append(f"{own:.2f} ({n}) -> {sh:.2f}")
        out.append(f"| {bk} | {prior:.2f} ({pn}) | " + " | ".join(cells) + " |")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
