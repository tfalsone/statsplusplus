#!/usr/bin/env python3
"""OOTP's own positional adjustment, measured from realized WAR (report only, read-only; positional prototype Step 0-1).

Population: hitter-seasons with 300+ PA in the last three complete seasons (a season with 20+ IP pitched is a pitcher's), from the
``mlb_*`` views of an evaluated copy (``--tag``). Primary position = the fielding position with the most innings; DH when the player
fielded in fewer than half of his batting games (or not at all).

Model (per league, WAR on the left so the leagues share one scale):

    WAR = b_bat * bat / rpw + b_br * br / rpw + b_fld * fld / rpw + sum_pos g_pos * (PA / 600) * [pos = primary]

bat = wRAA from the season's observed wOBA at its PA; br = UBR; fld = observed fielding runs of the season (three definitions, below).
There is no intercept and no common PA term: g_pos holds the position credit plus the replacement level, both per 600 PA, which is
the chain's basis (``facet_runs.total_runs`` adds ``positional_adj_runs`` to a 600-PA bat total and full-season facets). The table is
reported centred like ``POSITIONAL_WAR_ADJUSTMENTS``: the eight fielded positions (C, 1B, 2B, 3B, SS, CF, and COF counted twice
for LF and RF) sum to 0; DH is relative to that zero.

Pooled (vMLB + PPL): league-specific component slopes, one shared g_pos, and a league PA / 600 term for the second league (its
replacement level). Standard errors: bootstrap over players (all seasons of a resampled player go together), 200 draws.

Fielding definitions: ``chain`` = what the chain's fielding curves are fitted on (C: framing + ZR; SS / 2B / 3B / 1B: ZR - 0.5 x
errors; CF / COF: ZR - 0.5 x errors + arm); ``zfa`` = ZR + framing + arm (Report D); ``zr`` = ZR only.

    python3 scripts/research/positional_table.py --tag golden-i5 --out F [--json F2]
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402

POS = ("C", "1B", "2B", "3B", "SS", "CF", "COF", "DH")
FIELDED_WEIGHT = {"C": 1.0, "1B": 1.0, "2B": 1.0, "3B": 1.0, "SS": 1.0, "CF": 1.0, "COF": 2.0}
CODE = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "COF", 8: "CF", 9: "COF"}
DEFS = ("chain", "zfa", "zr")
BAT_KEYS = ("ab", "h", "d", "t", "hr", "bb", "ibb", "hbp", "sf")
N_BOOT = 200


def rows_for(lg: str, tag: str, first_back: int = 2) -> tuple[list[dict[str, Any]], float, int]:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import facet_runs as fr
    from statsplusplus.evaluation.woba import player_woba
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    rs = ctx.run_space or {}
    rpw = float(rs["anchor"]["runs_per_win"])
    wts, lg_w, scl = rs.get("woba_weights") or {}, rs.get("lg_woba", 0.320), rs.get("woba_scale", 1.28)
    cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    _, years = sc.seasons(conn, cur_year)
    t = years[-1]
    pit = {(int(r[0]), int(r[1])) for r in conn.execute(
        "SELECT player_id, year FROM mlb_pitching_stats WHERE split_id = 1 AND year BETWEEN ? AND ? GROUP BY player_id, year HAVING SUM(outs) >= 60", (t - first_back, t))}
    fld: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for r in conn.execute("SELECT player_id, year, position, SUM(g) g, SUM(ip) ip, SUM(COALESCE(zr,0)) zr, SUM(COALESCE(framing,0)) frm, "
                          "SUM(COALESCE(arm,0)) arm, SUM(COALESCE(e,0)) e FROM mlb_fielding_stats WHERE year BETWEEN ? AND ? GROUP BY player_id, year, position", (t - first_back, t)):
        fld.setdefault((int(r["player_id"]), int(r["year"])), []).append(dict(r))
    bat: dict[tuple[int, int], dict[str, float]] = {}
    for r in conn.execute("SELECT player_id, year, SUM(pa) pa, SUM(g) g, SUM(war) war, SUM(COALESCE(ubr,0)) ubr, " + ", ".join(f"SUM({k}) {k}" for k in BAT_KEYS)
                          + " FROM mlb_batting_stats WHERE split_id = 1 AND year BETWEEN ? AND ? GROUP BY player_id, year HAVING SUM(pa) >= 300", (t - first_back, t)):
        bat[(int(r["player_id"]), int(r["year"]))] = dict(r)
    conn.close()
    out = []
    for key, r in bat.items():
        if key in pit or r["war"] is None:
            continue
        w = player_woba({k: r[k] or 0 for k in BAT_KEYS}, wts)
        if w is None:
            continue
        fl = [x for x in fld.get(key, []) if int(x["position"]) != 1]
        top = max(fl, key=lambda x: x["ip"] or 0) if fl else None
        if top is None or float(top["g"] or 0) < 0.5 * float(r["g"] or 0) or int(top["position"]) not in CODE:
            pos = "DH"
        else:
            pos = CODE[int(top["position"])]

        def chain_def(x: dict[str, Any]) -> float:
            p = CODE.get(int(x["position"]))
            if p == "C":
                return float(x["frm"] + x["zr"])
            if p in ("CF", "COF"):
                return float(x["zr"] - 0.5 * x["e"] + x["arm"])
            return float(x["zr"] - 0.5 * x["e"])
        out.append({"pid": key[0], "year": key[1], "y": float(r["war"]), "pos": pos, "pt": float(r["pa"]) / 600.0,
                    "bat": fr.bat_runs(w, lg_w, scl, float(r["pa"])) / rpw, "br": float(r["ubr"]) / rpw,
                    "chain": sum(chain_def(x) for x in fl) / rpw, "zfa": sum(x["zr"] + x["frm"] + x["arm"] for x in fl) / rpw,
                    "zr": sum(x["zr"] for x in fl) / rpw})
    return out, rpw, t


def design(rows_by_lg: dict[str, list[dict[str, Any]]], fdef: str, pos: tuple[str, ...]) -> tuple[list[tuple[int, list[float], float]], list[str]]:
    """(player key, x, y) per row and the column names; one league block of component slopes per league, shared g_pos."""
    lgs = list(rows_by_lg)
    cols = [f"{c}_{lg}" for lg in lgs for c in ("bat", "br", "fld")] + [f"pt_{lg}" for lg in lgs[1:]] + [f"g_{p}" for p in pos]
    data = []
    for li, lg in enumerate(lgs):
        for r in rows_by_lg[lg]:
            x = [0.0] * len(cols)
            x[3 * li], x[3 * li + 1], x[3 * li + 2] = r["bat"], r["br"], r[fdef]
            if li > 0:
                x[3 * len(lgs) + li - 1] = r["pt"]
            x[3 * len(lgs) + len(lgs) - 1 + pos.index(r["pos"])] = r["pt"]
            data.append((hash((lg, r["pid"])), x, r["y"]))
    return data, cols


def solve(A: list[list[float]], b: list[float]) -> Optional[list[float]]:
    k = len(b)
    M = [A[i][:] + [b[i]] for i in range(k)]
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            return None
        M[c], M[p] = M[p], M[c]
        d = M[c][c]
        M[c] = [v / d for v in M[c]]
        for r in range(k):
            if r != c and M[r][c]:
                f = M[r][c]
                M[r] = [v - f * w for v, w in zip(M[r], M[c])]
    return [M[i][k] for i in range(k)]


def fit_boot(data: list[tuple[int, list[float], float]], k: int, seed: int) -> tuple[list[float], list[list[float]]]:
    """Point estimate and bootstrap draws (players resampled) from per-player sufficient statistics."""
    by: dict[int, tuple[list[list[float]], list[float]]] = {}
    for key, x, y in data:
        A, b = by.setdefault(key, ([[0.0] * k for _ in range(k)], [0.0] * k))
        nz = [i for i in range(k) if x[i]]
        for i in nz:
            b[i] += x[i] * y
            for j in nz:
                A[i][j] += x[i] * x[j]
    players = list(by.values())

    def from_sample(sample: list[tuple[list[list[float]], list[float]]]) -> Optional[list[float]]:
        A = [[0.0] * k for _ in range(k)]
        b = [0.0] * k
        for Ap, bp in sample:
            for i in range(k):
                if bp[i] or Ap[i][i]:
                    b[i] += bp[i]
                    Ai, Api = A[i], Ap[i]
                    for j in range(k):
                        Ai[j] += Api[j]
        return solve(A, b)
    est = from_sample(players)
    assert est is not None
    rng = random.Random(seed)
    draws = []
    for _ in range(N_BOOT):
        d = from_sample([players[rng.randrange(len(players))] for _ in players])
        if d is not None:
            draws.append(d)
    return est, draws


def centred(g: dict[str, float]) -> dict[str, float]:
    z = sum(FIELDED_WEIGHT[p] * g[p] for p in FIELDED_WEIGHT) / sum(FIELDED_WEIGHT.values())
    return {p: v - z for p, v in g.items()}


def table(rows_by_lg: dict[str, list[dict[str, Any]]], fdef: str, seed: int) -> dict[str, Any]:
    pos = tuple(p for p in POS if sum(1 for rs in rows_by_lg.values() for r in rs if r["pos"] == p) >= 5)
    data, cols = design(rows_by_lg, fdef, pos)
    est, draws = fit_boot(data, len(cols), seed)
    gi = [cols.index(f"g_{p}") for p in pos]

    def gdict(v: list[float]) -> dict[str, float]:
        return centred({p: v[i] for p, i in zip(pos, gi)}) if all(p in pos for p in FIELDED_WEIGHT) else {p: v[i] for p, i in zip(pos, gi)}
    g = gdict(est)
    gd = [gdict(d) for d in draws]
    se = {p: st.pstdev([d[p] for d in gd]) for p in pos}
    comps = {c: (est[i], st.pstdev([d[i] for d in draws])) for i, c in enumerate(cols) if not c.startswith("g_")}
    n = {p: sum(1 for rs in rows_by_lg.values() for r in rs if r["pos"] == p) for p in pos}
    return {"g": g, "se": se, "n": n, "comps": comps, "rows": len(data)}


def main() -> None:
    from statsplusplus.utils.positions import POSITIONAL_WAR_ADJUSTMENTS as PWA
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default=None)
    ap.add_argument("--seasons", type=int, default=3, help="number of last complete seasons (3 = t-2..t; 2 = t-1..t, the held-out check)")
    a = ap.parse_args()
    data = {lg: rows_for(lg, a.tag, a.seasons - 1) for lg in ("vmlb", "ppl", "emlb")}
    rows = {lg: d[0] for lg, d in data.items()}
    out = [f"# OOTP's positional adjustment measured from realized WAR ({a.tag}; report only)\n", "Definitions in the header of `positional_table.py`.\n",
           "Basis: WAR per 600 PA (the chain's full-season basis), centred so the eight fielded positions (COF twice) sum to 0, the convention of "
           "`POSITIONAL_WAR_ADJUSTMENTS` (current table sums to " + f"{sum(FIELDED_WEIGHT[p] * PWA[p] for p in FIELDED_WEIGHT):+.2f}" + " over the same weights).\n"]
    out.append("| league | seasons | hitter-seasons | runs per win | " + " | ".join(f"n {p}" for p in POS) + " |\n|---|---|---|---|" + "---|" * len(POS))
    for lg, (rs, rpw, t) in data.items():
        out.append(f"| {lg} | {t - a.seasons + 1}-{t} | {len(rs)} | {rpw} | " + " | ".join(str(sum(1 for r in rs if r["pos"] == p)) for p in POS) + " |")
    res: dict[str, Any] = {}
    for fdef in DEFS:
        fits = {"pooled": table({"vmlb": rows["vmlb"], "ppl": rows["ppl"]}, fdef, 11)}
        for lg in ("vmlb", "ppl", "emlb"):
            fits[lg] = table({lg: rows[lg]}, fdef, 12)
        res[fdef] = fits
        out.append(f"\n## Fielding = {fdef}\n")
        out.append("| position | current (WAR) | pooled vMLB + PPL (se) | vMLB (se) | PPL (se) | eMLB (se), reference | |vMLB - PPL| / pooled se | vMLB and PPL within 2 pooled se of each other |\n|---|---|---|---|---|---|---|---|")
        for p in POS:
            pl = fits["pooled"]
            if p not in pl["g"]:
                out.append(f"| {p} | {PWA.get(p, 0.0):+.2f} | not measured (n {sum(1 for r in rows['vmlb'] + rows['ppl'] if r['pos'] == p)}) | | | | | |")
                continue
            cells = []
            for lg in ("vmlb", "ppl", "emlb"):
                f = fits[lg]
                cells.append(f"{f['g'][p]:+.2f} ({f['se'][p]:.2f})" if p in f["g"] else "n/a")
            v, q = fits["vmlb"]["g"].get(p), fits["ppl"]["g"].get(p)
            z = abs(v - q) / pl["se"][p] if v is not None and q is not None and pl["se"][p] else float("nan")
            out.append(f"| {p} | {PWA.get(p, 0.0):+.2f} | {pl['g'][p]:+.2f} ({pl['se'][p]:.2f}) | " + " | ".join(cells) + f" | {z:.1f} | {'yes' if z <= 2 else 'NO'} |")
        cm = fits["pooled"]["comps"]
        out.append("\nComponent slopes (pooled fit; 1.0 = the observed component converts to WAR at the league's runs per win): "
                   + ", ".join(f"{c} {v:.2f} ({s:.2f})" for c, (v, s) in cm.items()) + ".")
    if a.json:
        Path(a.json).write_text(json.dumps({f: {k: {"g": v["g"], "se": v["se"], "n": v["n"]} for k, v in fits.items()} for f, fits in res.items()}, indent=1))
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
