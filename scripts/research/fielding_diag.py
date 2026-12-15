#!/usr/bin/env python3
"""Fielding definition and curve diagnostics for the positional prototype (Step 2; report only, read-only).

``errors``   Step 2a. The Step 1 regression of ``positional_table.py`` (fielding = ZR + framing + arm, per league), with errors as a
             separate regressor (season errors / runs per win, so the coefficient is runs per error). Bootstrap se over players.
``plateau``  Step 2b. Is the observed grade -> fielding-runs relation linear over the population's grade range? Per position, the
             calibration sample of ``calibrate._calibrate_run_space`` (current ratings, seasons year_lo..year_hi, the same IP / games
             filters, runs per 162 games), binned by the curve's blended grade relative to the curve's centre: mean observed runs
             per bin, and the OLS slope inside and outside +/-7.5 grade points.
``onchain``  Step 2c. Per position: realized fielding runs per 162 games (ZR for 2B / 3B / SS / 1B, ZR + arm for CF / COF, framing + ZR for
             C; seasons t-2..t, same filters) on the chain's fielding runs of the player at that bucket (captured from the real engine
             run of the tree this script is started from), and the share of the bucket's scored population at a clamp bound.

    python3 scripts/research/fielding_diag.py errors --tag golden-i5 --out F
    python3 scripts/research/fielding_diag.py plateau --tag golden-i5 --out F
    python3 scripts/research/fielding_diag.py onchain --tag golden-i5 --league vmlb --out F
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor_reproduction as ar  # noqa: E402
import eval_baseline as eb  # noqa: E402
import positional_table as pt  # noqa: E402
import star_check as sc  # noqa: E402
from star_chain_diagnostic import ols  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

POS_CODES = {"C": (2,), "1B": (3,), "2B": (4,), "3B": (5,), "SS": (6,), "CF": (8,), "COF": (7, 9)}
TOOLS = {"C": ("c_frm", "c_blk", "c_arm"), "SS": ("ifr", "ife", "ifa", "tdp"), "2B": ("ifr", "ife", "ifa", "tdp"), "3B": ("ifr", "ife", "ifa", "tdp"),
         "CF": ("ofr", "ofe", "ofa"), "COF": ("ofr", "ofe", "ofa")}


def errors(tag: str, out: list[str]) -> None:
    out.append("## 2a. Errors as a separate regressor (fielding = ZR + framing + arm; runs per error, bootstrap se over players)\n")
    out.append("| league | hitter-seasons | errors coefficient (runs per error) | se | z vs 0 | z vs -0.5 | fielding (ZR + framing + arm) slope (se) |\n|---|---|---|---|---|---|---|")
    for lg in ("vmlb", "ppl", "emlb"):
        rows, rpw, t = pt.rows_for(lg, tag)
        src = (eb.BASE / tag / lg).resolve()
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        ev: dict[tuple[int, int], float] = {}
        for pid, y, e in conn.execute("SELECT player_id, year, SUM(COALESCE(e,0)) FROM mlb_fielding_stats WHERE position != 1 AND year BETWEEN ? AND ? GROUP BY 1, 2", (t - 2, t)):
            ev[(int(pid), int(y))] = float(e)
        conn.close()
        pos = tuple(p for p in pt.POS if sum(1 for r in rows if r["pos"] == p) >= 5)
        cols = ["bat", "br", "fld", "err"] + [f"g_{p}" for p in pos]
        data = []
        for r in rows:
            x = [r["bat"], r["br"], r["zfa"], ev.get((r["pid"], r["year"]), 0.0) / rpw] + [r["pt"] if r["pos"] == p else 0.0 for p in pos]
            data.append((r["pid"], x, r["y"]))
        est, draws = pt.fit_boot(data, len(cols), 21)
        c, s = est[3], st.pstdev([d[3] for d in draws])
        out.append(f"| {lg} | {len(rows)} | {c:+.3f} | {s:.3f} | {c / s:+.1f} | {(c + 0.5) / s:+.1f} | {est[2]:.2f} ({st.pstdev([d[2] for d in draws]):.2f}) |")


def _sample(conn: sqlite3.Connection, bk: str, scale: str, y0: int, y1: int, target: str) -> list[dict[str, Any]]:
    """Calibration-style sample at one position: current ratings, season fielding runs per 162 games."""
    from statsplusplus.config.ratings import norm_continuous
    codes = POS_CODES[bk]
    ip_min, g_min = (250, 20) if bk == "C" else ((400, 40) if bk in ("SS", "2B", "3B", "1B") else (250, 40))
    q = (f"SELECT f.player_id, f.year, f.g, f.zr, f.e, f.arm, f.framing, r.* FROM fielding_stats f JOIN latest_ratings r ON r.player_id = f.player_id "
         f"WHERE f.position IN ({','.join(str(c) for c in codes)}) AND f.ip >= ? AND f.year BETWEEN ? AND ? AND f.zr IS NOT NULL")
    out = []
    for x in conn.execute(q, (ip_min, y0, y1)):
        g = x["g"] or 0
        if g < g_min:
            continue
        s = 162.0 / g
        zr, e, arm, frm = (x["zr"] or 0.0), (x["e"] or 0.0), (x["arm"] or 0.0), (x["framing"] or 0.0)
        if target == "old":
            obs = (frm + zr) if bk == "C" else (zr - 0.5 * e + (arm if bk in ("CF", "COF") else 0.0))
        else:
            obs = (frm + zr) if bk == "C" else (zr + (arm if bk in ("CF", "COF") else 0.0))
        tools = {k: norm_continuous(x[k], scale) for k in TOOLS.get(bk, ())}
        out.append({"pid": int(x["player_id"]), "year": int(x["year"]), "obs": obs * s, "tools": tools})
    return out


def plateau(tag: str, out: list[str]) -> None:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import facet_runs as fr
    out.append("\n## 2b. Linearity of observed fielding runs in the curve's grade (calibration sample; runs per 162 games; grade relative to the curve centre)\n")
    out.append("| league | position | n | mean runs at grade -15..-7.5 / -7.5..0 / 0..7.5 / 7.5..15 / > 15 (n) | OLS slope inside +/-7.5 (se) | OLS slope outside (se) | stored slope |\n|---|---|---|---|---|---|---|")
    for lg in ("vmlb", "ppl", "emlb"):
        src = (eb.BASE / tag / lg).resolve()
        ctx = load_evaluation_context(src)
        rs = ctx.run_space or {}
        curves = rs.get("def_curve") or {}
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
        _, years = sc.seasons(conn, cur_year)
        y1 = years[-1]
        for bk in ("C", "SS", "2B", "3B", "CF", "COF"):
            cv = curves.get(bk)
            if not cv or "weights" not in cv:
                continue
            smp = _sample(conn, bk, ctx.ratings_scale, y1 - 2, y1, "old")
            pts = []
            for r in smp:
                gde = fr._blended_def_grade(r["tools"], cv["weights"])
                if gde is not None:
                    pts.append((gde - cv["mean_grade"], r["obs"]))
            if len(pts) < 20:
                continue
            cells = []
            for lo, hi in ((-15, -7.5), (-7.5, 0), (0, 7.5), (7.5, 15), (15, 99)):
                b = [y for x, y in pts if lo <= x < hi]
                cells.append(f"{st.mean(b):+.1f} ({len(b)})" if len(b) >= 3 else f"- ({len(b)})")
            ins = [(x, y) for x, y in pts if abs(x) <= 7.5]
            outs = [(x, y) for x, y in pts if abs(x) > 7.5]
            r1 = ols([[x] for x, _ in ins], [y for _, y in ins]) if len(ins) > 8 else None
            r2 = ols([[x] for x, _ in outs], [y for _, y in outs]) if len(outs) > 8 else None
            out.append(f"| {lg} | {bk} | {len(pts)} | " + " / ".join(cells) + f" | {r1[0][1]:.2f} ({r1[1][1]:.2f})" if r1 else "| - ")
            out[-1] += (f" | {r2[0][1]:.2f} ({r2[1][1]:.2f})" if r2 else " | -") + f" | {cv['slope']:.2f} |"
        conn.close()


def onchain(tag: str, lg: str, out: list[str]) -> None:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    curves = (ctx.run_space or {}).get("def_curve") or {}
    got = ar.capture(ar._scratch(src, f"fdiag-{tag}", lg))
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ev = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    _, years = sc.seasons(conn, cur_year)
    t = years[-1]
    out.append(f"\n## 2c. {lg} ({tag}): realized fielding runs per 162 games on the chain's fielding runs, seasons {t - 2}-{t}\n")
    out.append("| position | n | coefficient (se) | intercept | R2 | SD realized / chain | scored population | at a clamp bound | clamp (runs) |\n|---|---|---|---|---|---|---|---|---|")
    for bk in ("C", "SS", "2B", "3B", "CF", "COF"):
        smp = _sample(conn, bk, ctx.ratings_scale, t - 2, t, "new")
        pairs = [(got[r["pid"]]["fld_tool"], r["obs"]) for r in smp if r["pid"] in got and ev.get(r["pid"]) is not None and ev[r["pid"]]["bucket"] == bk]
        cv = curves.get(bk) or {}
        popl = [g["fld_tool"] for pid, g in got.items() if ev.get(pid) is not None and ev[pid]["bucket"] == bk]
        lo, hi = cv.get("clamp_lo"), cv.get("clamp_hi")
        hits = sum(1 for v in popl if lo is not None and (abs(v - lo) < 1e-6 or abs(v - hi) < 1e-6))
        r = ols([[x] for x, _ in pairs], [y for _, y in pairs]) if len(pairs) > 8 else None
        if r is None:
            out.append(f"| {bk} | {len(pairs)} | - | | | | {len(popl)} | {hits} | |")
            continue
        out.append(f"| {bk} | {len(pairs)} | {r[0][1]:.2f} ({r[1][1]:.2f}) | {r[0][0]:+.2f} | {r[2]:.2f} | {st.pstdev([y for _, y in pairs]):.2f} / {st.pstdev([x for x, _ in pairs]):.2f} | "
                   f"{len(popl)} | {hits} ({hits / max(1, len(popl)):.1%}) | {lo} / {hi} |")
    conn.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("errors", "plateau", "onchain"))
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--league", default="vmlb")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out: list[str] = []
    if a.cmd == "errors":
        errors(a.tag, out)
    elif a.cmd == "plateau":
        plateau(a.tag, out)
    else:
        onchain(a.tag, a.league, out)
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)
    random.seed(0)


if __name__ == "__main__":
    main()
