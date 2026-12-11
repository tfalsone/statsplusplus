#!/usr/bin/env python3
"""Why does the prospect pool expect so few stars? Part A: can the chain reach today's stars from their own ratings? (report only)

Read-only on frozen copies. For each league, hitters and pitchers, on an evaluated copy (``--tag``, default ``golden-i5``):

A1  The current true-talent stars (``star_check`` rule: mean WAR of the qualified seasons in t-2..t >= 4.2, >= 2 qualified, qualified in t,
    t = the last complete season; hitters 300+ PA, pitchers 100+ IP). Their CURRENT ratings through the hitter chain (tool-only run
    total -> ``runs_to_war`` -> ``saturate_war``; also unsaturated, and through the stored composite round trip) and through the stored
    ``tool_war`` / ``peak_war`` (and, with ``--chain-tag``, the same stored values of a copy built with the chain as the hitters'
    composite -> WAR map); for pitchers the stored spine WAR (``tool_war`` of an established pitcher is the saturated spine at current
    ratings and role). Mean chain WAR against mean realized WAR, and how many stars each puts at >= 4.2.
A2  In the anchor season t, over the whole qualified population (hitters 300+ PA; SP GS >= 10; RP IP >= 20): realized WAR on chain WAR,
    OLS slope and intercept, and a calibration table by band of chain WAR (banded on the chain, so no selection on the outcome).
    Hitters: slope per season and per 600 PA, the slope on the unsaturated chain, on the tool run total, and a regression of realized
    runs (WAR x runs per win) on the four tool components (bat, baserunning, fielding, positional) to see which one is mis-scaled; the
    slope of observed-wOBA bat runs on tool-projected bat runs; the spread-matching rule against the regression's runs per win.
    Pitchers: the same on the spine, per season and per 9 IP.

    python3 scripts/research/star_chain_diagnostic.py --tag golden-i5 --chain-tag golden-i5-t12 --out F
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor_reproduction as ar  # noqa: E402
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402
from pitcher_gap_report import unsaturate  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")
STAR = 4.2


def ols(rows: Sequence[Sequence[float]], y: Sequence[float]) -> Optional[tuple[list[float], list[float], float]]:
    """OLS with intercept: (coefficients [a, b1, ...], standard errors, R2). Normal equations, Gauss-Jordan."""
    n, k = len(rows), len(rows[0]) + 1
    if n <= k + 2:
        return None
    X = [[1.0, *r] for r in rows]
    A = [[sum(X[i][a] * X[i][b] for i in range(n)) for b in range(k)] for a in range(k)]
    b = [sum(X[i][a] * y[i] for i in range(n)) for a in range(k)]
    M = [A[i][:] + [1.0 if i == j else 0.0 for j in range(k)] + [b[i]] for i in range(k)]
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            return None
        M[c], M[p] = M[p], M[c]
        d = M[c][c]
        M[c] = [v / d for v in M[c]]
        for r in range(k):
            if r != c and M[r][c] != 0:
                f = M[r][c]
                M[r] = [v - f * w for v, w in zip(M[r], M[c])]
    beta = [M[i][2 * k] for i in range(k)]
    res = [y[i] - sum(beta[j] * X[i][j] for j in range(k)) for i in range(n)]
    s2 = sum(r * r for r in res) / (n - k)
    se = [math.sqrt(max(0.0, s2 * M[i][k + i])) for i in range(k)]
    my = sum(y) / n
    sst = sum((v - my) ** 2 for v in y)
    return beta, se, (1 - sum(r * r for r in res) / sst) if sst else float("nan")


def slope(x: Sequence[float], y: Sequence[float]) -> str:
    r = ols([[v] for v in x], list(y))
    return "n/a" if r is None else f"{r[0][1]:.2f} (se {r[1][1]:.2f}), intercept {r[0][0]:+.2f}, R2 {r[2]:.2f}"


def mean(x: Sequence[float]) -> float:
    return sum(x) / len(x) if x else float("nan")


def bands(rows: list[dict[str, Any]], key: str, edges: Sequence[float], labels: Sequence[str], ys: Sequence[str]) -> list[str]:
    out = ["| chain band | n | mean chain | " + " | ".join(f"mean {y}" for y in ys) + " | realized - chain |", "|---|---|---|" + "---|" * len(ys) + "---|"]
    for i, lab in enumerate(labels):
        lo, hi = edges[i], edges[i + 1]
        g = [r for r in rows if lo <= r[key] < hi]
        if len(g) >= 5:
            out.append(f"| {lab} | {len(g)} | {mean([r[key] for r in g]):.2f} | " + " | ".join(f"{mean([r[y] for r in g]):.2f}" for y in ys)
                       + f" | {mean([r[ys[0]] for r in g]) - mean([r[key] for r in g]):+.2f} |")
    return out


def hitters(lg: str, tag: str, chain_tag: Optional[str], out: list[str]) -> dict[str, Any]:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import facet_runs as fr
    from statsplusplus.evaluation.woba import player_woba
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    rs = ctx.run_space or {}
    anchor, mapping, wts = rs["anchor"], rs["comp_mapping"], rs.get("woba_weights") or {}
    lg_w, sc_ = rs.get("lg_woba", 0.320), rs.get("woba_scale", 1.28)
    rpw = float(anchor.get("runs_per_win") or 9.5)
    cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    got = ar.capture(ar._scratch(src, f"stars-{tag}", lg))
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ev = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    ev2: dict[int, Any] = {}
    if chain_tag:
        c2 = sqlite3.connect(f"file:{eb.BASE / chain_tag / lg / 'league.db'}?mode=ro", uri=True)
        ev2 = {int(r["player_id"]): r for r in store.evaluation_records(c2)}
        c2.close()
    data, years = sc.seasons(conn, cur_year)
    t = years[-1]
    tbl = sc.star_table(data["H"], years, sc.MIN_PA)
    pit_ip = {int(p): float(ip or 0) for p, ip in conn.execute("SELECT player_id, SUM(outs) / 3.0 FROM mlb_pitching_stats WHERE split_id = 1 AND year = ? GROUP BY player_id", (t,))}
    stat_rows: dict[int, dict[str, Any]] = {}
    for r in conn.execute("SELECT * FROM mlb_batting_stats WHERE split_id = 1 AND year = ? AND pa >= 300", (t,)):
        stat_rows[int(r["player_id"])] = dict(r)
    conn.close()

    def chain_of(pid: int) -> Optional[dict[str, float]]:
        e, g = ev.get(pid), got.get(pid)
        if e is None or g is None or e["bucket"] not in ar.HITTER_BUCKETS:
            return None
        lin = fr.runs_to_war(g["total_tool"], anchor)
        sat = fr.saturate_war(lin, anchor)
        rt = fr.runs_to_war_saturated(fr.composite_to_runs(float(e["composite"]), mapping, e["bucket"]), anchor)
        return {"lin": lin, "sat": sat, "rt": rt, "tool": float(e["tool_war"] or 0), "peak": float(e["peak_war"] or 0),
                "tool2": float((ev2.get(pid) or {}).get("tool_war") or 0), "peak2": float((ev2.get(pid) or {}).get("peak_war") or 0),
                "runs": g["total_tool"], "bat": g["bat_tool"], "br": g["br_tool"], "fld": g["fld_tool"], "pos": g["pos"]}

    # ---- A1: the stars
    stars = []
    for pid, by in tbl.items():
        if not by.get(t):
            continue
        c = chain_of(pid)
        if c is None:
            continue
        win = [(data["H"][pid][y][0], data["H"][pid][y][1]) for y in (t - 2, t - 1, t) if y in data["H"][pid] and data["H"][pid][y][1] >= sc.MIN_PA]
        c["real"] = mean([w for w, _ in win])
        c["real600"] = sum(w for w, _ in win) / sum(p for _, p in win) * 600.0
        c["pa"] = mean([p for _, p in win])
        c["pid"] = pid
        stars.append(c)
    out.append(f"\n## {lg} hitters: stars, last complete season {t}\n")
    out.append(f"{len(stars)} stars (mean qualified WAR in {t - 2}-{t} >= {STAR}); mean PA per qualified season {mean([s['pa'] for s in stars]):.0f}.\n")
    out.append("| measure (current ratings) | mean WAR | stars at >= 4.2 | share |\n|---|---|---|---|")
    n = len(stars)
    out.append(f"| realized, per qualified season | {mean([s['real'] for s in stars]):.2f} | {sum(1 for s in stars if s['real'] >= STAR)} | {sum(1 for s in stars if s['real'] >= STAR) / n:.2f} |")
    out.append(f"| realized, per 600 PA | {mean([s['real600'] for s in stars]):.2f} | | |")
    rows_a1 = [("chain unsaturated: runs_to_war(tool-only run total)", "lin"), ("chain: saturate_war(runs_to_war(...))", "sat"),
               ("composite round trip: composite_to_runs -> runs_to_war -> saturate", "rt"), ("stored tool_war (this build: COMPOSITE_TO_WAR table)", "tool"),
               ("stored peak_war (this build)", "peak")]
    if chain_tag:
        rows_a1 += [("stored tool_war (chain as the map)", "tool2"), ("stored peak_war (chain as the map)", "peak2")]
    for lab, k in rows_a1:
        m = mean([s[k] for s in stars])
        c = sum(1 for s in stars if s[k] >= STAR)
        out.append(f"| {lab} | {m:.2f} (vs realized {m - mean([s['real'] for s in stars]):+.2f}) | {c} | {c / n:.2f} |")
    # held-out: the stars of the three seasons BEFORE t (window t-3..t-1), scored on season t, which was not in the selection
    held = []
    for pid, by in tbl.items():
        if not by.get(t - 1):
            continue
        c = chain_of(pid)
        if c is None:
            continue
        if pid in stat_rows:
            c["real_t"] = float(stat_rows[pid]["war"] or 0)
            held.append(c)
    n_prev = sum(1 for pid, by in tbl.items() if by.get(t - 1) and chain_of(pid) is not None)
    if held:
        out.append(f"Held-out (stars of {t - 3}-{t - 1} by the same rule, n {n_prev}; {len(held)} qualified again in {t}, scored on {t} only, which was not in their selection): "
                   f"mean realized {mean([h['real_t'] for h in held]):.2f}; chain {mean([h['sat'] for h in held]):.2f} ({mean([h['sat'] for h in held]) - mean([h['real_t'] for h in held]):+.2f}), "
                   f"unsaturated {mean([h['lin'] for h in held]):.2f}, stored tool_war {mean([h['tool'] for h in held]):.2f}, peak_war {mean([h['peak'] for h in held]):.2f}"
                   + (f", chain-as-map tool_war {mean([h['tool2'] for h in held]):.2f}" if chain_tag else "") + ".\n")
    qs = sorted(s["sat"] for s in stars)
    out.append(f"\nChain WAR (saturated) of the stars: min {qs[0]:.2f}, p25 {qs[len(qs) // 4]:.2f}, median {qs[len(qs) // 2]:.2f}, p75 {qs[3 * len(qs) // 4]:.2f}, max {qs[-1]:.2f}. "
               f"Saturation moves the stars' mean by {mean([s['sat'] - s['lin'] for s in stars]):+.2f} WAR; the composite round trip by {mean([s['rt'] - s['sat'] for s in stars]):+.2f}; "
               f"the stored table by {mean([s['tool'] - s['sat'] for s in stars]):+.2f}. Anchor: runs per win {anchor.get('runs_per_win')}, replacement runs {anchor.get('replacement_runs')}, "
               f"sat_mid / sat_top {anchor.get('sat_mid')} / {anchor.get('sat_top')} (the cap is the p98 of the league's full-time seasons).\n")

    # ---- A2: the whole qualified population
    pop = []
    for pid, r in stat_rows.items():
        if pit_ip.get(pid, 0.0) >= 20.0:
            continue
        c = chain_of(pid)
        if c is None:
            continue
        w = player_woba({k: r[k] for k in ("ab", "h", "d", "t", "hr", "bb", "ibb", "hbp", "sf")}, wts)
        c.update(real=float(r["war"] or 0), pa=float(r["pa"]), pid=pid, obs_bat=(fr.bat_runs(w, lg_w, sc_, 600.0) if w is not None else float("nan")))
        c["real600"] = c["real"] / c["pa"] * 600.0
        pop.append(c)
    out.append(f"\n### {lg} hitters: the qualified population in {t} ({len(pop)} hitters, PA >= 300, mean PA {mean([p['pa'] for p in pop]):.0f})\n")
    out.append("| realized WAR on | slope (se), intercept, R2 |\n|---|---|")
    for lab, key, yk in (("chain (saturated), per season", "sat", "real"), ("chain (saturated), per 600 PA", "sat", "real600"), ("chain unsaturated, per season", "lin", "real"),
                         ("stored tool_war (table), per season", "tool", "real"), ("stored peak_war, per season", "peak", "real"),
                         ("tool run total (runs), realized x runs per win", "runs", "real")):
        x = [p[key] for p in pop]
        y = [p[yk] * (rpw if key == "runs" else 1.0) for p in pop]
        out.append(f"| {lab} | {slope(x, y)} |")
        if key == "runs":
            r = ols([[v] for v in x], y)
            if r:
                out.append(f"| (the fitted rule is 1 run = 1 / runs per win = {1 / rpw:.3f} WAR; the regression gives {r[0][1] / rpw:.3f} WAR per run, i.e. runs per win {rpw / r[0][1]:.2f} instead of {rpw:.2f}) | |")
    for lo in (2.0, 3.0):
        sub = [p for p in pop if p["sat"] >= lo]
        out.append(f"| chain (saturated) >= {lo} only (n {len(sub)}), per season | {slope([p['sat'] for p in sub], [p['real'] for p in sub])} |")
    for lo in (2.0, 3.0):
        sub = [p for p in pop if p["lin"] >= lo]
        out.append(f"| chain UNSATURATED >= {lo} only (n {len(sub)}), per season | {slope([p['lin'] for p in sub], [p['real'] for p in sub])} |")
    okb = [p for p in pop if p["obs_bat"] == p["obs_bat"]]
    out.append(f"\nSpread: SD of chain (saturated) {st.pstdev([p['sat'] for p in pop]):.2f}, of chain unsaturated {st.pstdev([p['lin'] for p in pop]):.2f}, of realized {st.pstdev([p['real'] for p in pop]):.2f}; "
               f"SD of the tool run total {st.pstdev([p['runs'] for p in pop]):.2f} runs against {st.pstdev([p['obs_bat'] + p['br'] + p['fld'] + p['pos'] for p in okb]):.2f} runs "
               f"with the observed-wOBA bat runs (the anchor's spread rule matches the SD of the latter to the SD of WAR).\n")
    out += bands(pop, "sat", (-9, 1.0, 2.0, 3.0, 4.0, 99), ("< 1", "1 - 2", "2 - 3", "3 - 4", ">= 4"), ("real", "real600"))
    out.append("\nThe same bands on the UNSATURATED chain (what `saturate_war` does to the top):\n")
    out += bands(pop, "lin", (-9, 1.0, 2.0, 3.0, 4.0, 99), ("< 1", "1 - 2", "2 - 3", "3 - 4", ">= 4"), ("real", "real600"))
    X = [[p["bat"], p["br"], p["fld"], p["pos"]] for p in pop]
    y = [p["real"] * rpw for p in pop]
    r = ols(X, y)
    if r:
        out.append("\nRealized runs (WAR x runs per win) on the four tool components (each coefficient is 1.0 if the chain scales it right; the intercept is the replacement level):\n")
        out.append("| component | coefficient (se) | mean (runs) | SD (runs) |\n|---|---|---|---|")
        for i, lab in enumerate(("bat (tool wOBA -> runs)", "baserunning", "fielding", "positional")):
            out.append(f"| {lab} | {r[0][i + 1]:.2f} ({r[1][i + 1]:.2f}) | {mean([x[i] for x in X]):+.2f} | {st.pstdev([x[i] for x in X]):.2f} |")
        out.append(f"| intercept (runs) | {r[0][0]:+.2f} ({r[1][0]:.2f}); anchor replacement runs {anchor.get('replacement_runs')} | | R2 {r[2]:.2f} |")
    out.append(f"\nBat only: observed-wOBA bat runs (the season's own line) on tool-projected bat runs: {slope([p['bat'] for p in okb], [p['obs_bat'] for p in okb])}.")
    ch = [p for p in pop if p["sat"] >= STAR]
    out.append(f"\nPlayers the chain puts at >= 4.2: {len(ch)} of {len(pop)}" + (f"; their realized mean {mean([p['real'] for p in ch]):.2f}" if ch else "")
               + f"; realized stars this season (>= 4.2): {sum(1 for p in pop if p['real'] >= STAR)}, of whom the chain puts {sum(1 for p in pop if p['real'] >= STAR and p['sat'] >= STAR)} at >= 4.2 "
               f"and {sum(1 for p in pop if p['real'] >= STAR and p['sat'] >= 3.2)} at >= 3.2.\n")
    return {"stars": stars, "pop": pop, "anchor": anchor}


def pitchers(lg: str, tag: str, out: list[str]) -> None:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.config.ratings import norm_continuous
    from statsplusplus.evaluation.pitcher_runs import expected_ip, space_from_json
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    space = space_from_json((ctx.tool_weights or {}).get("pitcher_run_space"))
    assert space is not None
    cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ev = {int(r["player_id"]): r for r in store.evaluation_records(conn) if r["bucket"] in ("SP", "RP")}
    stm = {int(r[0]): norm_continuous(r[1], ctx.ratings_scale) for r in conn.execute("SELECT player_id, stm FROM latest_ratings")}
    data, years = sc.seasons(conn, cur_year)
    t = years[-1]
    tbl = sc.star_table(data["P"], years, sc.MIN_IP)
    rows: dict[int, dict[str, Any]] = {}
    for pid, war, ip, gs in conn.execute(
            "SELECT player_id, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(outs) / 3.0, SUM(gs) FROM mlb_pitching_stats WHERE split_id = 1 AND year = ? GROUP BY player_id", (t,)):
        rows[int(pid)] = {"real": float(war or 0), "ip": float(ip or 0), "gs": float(gs or 0)}
    conn.close()
    out.append(f"\n## {lg} pitchers, last complete season {t}\n")
    for role in ("SP", "RP"):
        sat = (space.sat or {}).get(role)
        anchor = {"sat_top": sat.sat_top, "sat_bot": sat.sat_bot_shrunk, "sat_mid": sat.sat_mid}

        def entry(pid: int) -> Optional[dict[str, float]]:
            e = ev.get(pid)
            if e is None or e["bucket"] != role or pid not in rows:
                return None
            eip = expected_ip(space, role == "SP", stm.get(pid))
            tw = float(e["tool_war"] or 0)
            return {"tool": tw, "lin": unsaturate(tw, anchor), "peak": float(e["peak_war"] or 0), "eip": eip, "pid": pid}

        stars = []
        for pid, by in tbl.items():
            if not by.get(t):
                continue
            c = entry(pid)
            if c is None:
                continue
            win = [data["P"][pid][y] for y in (t - 2, t - 1, t) if y in data["P"][pid] and data["P"][pid][y][1] >= sc.MIN_IP]
            c["real"] = mean([w for w, _ in win])
            c["ip"] = mean([i for _, i in win])
            stars.append(c)
        held = []
        for pid, by in tbl.items():
            if by.get(t - 1) and pid in rows and rows[pid]["ip"] >= sc.MIN_IP:
                c = entry(pid)
                if c is not None:
                    c["real_t"] = rows[pid]["real"]
                    held.append(c)
        if held:
            out.append(f"Held-out {role} (stars of {t - 3}-{t - 1} who pitched 100+ IP again in {t}: {len(held)}): mean realized {mean([h['real_t'] for h in held]):.2f}; spine {mean([h['tool'] for h in held]):.2f} "
                       f"({mean([h['tool'] for h in held]) - mean([h['real_t'] for h in held]):+.2f}); stored peak_war {mean([h['peak'] for h in held]):.2f}.\n")
        out.append(f"### {lg} {role}: stars (mean qualified WAR {t - 2}-{t} >= {STAR}): {len(stars)}\n")
        if stars:
            out.append("| measure (current ratings) | mean WAR | stars at >= 4.2 |\n|---|---|---|")
            out.append(f"| realized, per qualified season (mean IP {mean([s['ip'] for s in stars]):.0f}, role mean {space.ip[role].mean_ip:.0f}) | {mean([s['real'] for s in stars]):.2f} | {sum(1 for s in stars if s['real'] >= STAR)} |")
            for lab, k in (("spine, saturated (stored tool_war)", "tool"), ("spine, saturation undone", "lin"), ("stored peak_war", "peak")):
                out.append(f"| {lab} | {mean([s[k] for s in stars]):.2f} (vs realized {mean([s[k] for s in stars]) - mean([s['real'] for s in stars]):+.2f}) | {sum(1 for s in stars if s[k] >= STAR)} |")
            out.append(f"\nSpine WAR of the stars: min {min(s['tool'] for s in stars):.2f}, median {sorted(s['tool'] for s in stars)[len(stars) // 2]:.2f}, max {max(s['tool'] for s in stars):.2f}; "
                       f"the role's saturation top (p98) is {anchor['sat_top']:.2f}.\n")
        pop = []
        for pid, r in rows.items():
            e = entry(pid)
            if e is None or r["ip"] <= 0:
                continue
            if (role == "SP" and r["gs"] < 10) or (role == "RP" and r["ip"] < 20):
                continue
            e.update(real=r["real"], ip=r["ip"], real9=r["real"] / r["ip"] * 9, tool9=e["tool"] / e["eip"] * 9 if e["eip"] > 0 else float("nan"),
                     lin9=e["lin"] / e["eip"] * 9 if e["eip"] > 0 else float("nan"))
            pop.append(e)
        pop = [p for p in pop if p["tool9"] == p["tool9"]]
        if len(pop) < 25:
            continue
        out.append(f"### {lg} {role}: the qualified population in {t} ({len(pop)}, mean IP {mean([p['ip'] for p in pop]):.0f})\n")
        out.append("| realized on | slope (se), intercept, R2 |\n|---|---|")
        out.append(f"| spine (saturated), WAR per season | {slope([p['tool'] for p in pop], [p['real'] for p in pop])} |")
        out.append(f"| spine unsaturated, WAR per season | {slope([p['lin'] for p in pop], [p['real'] for p in pop])} |")
        out.append(f"| spine (saturated), WAR per 9 IP | {slope([p['tool9'] for p in pop], [p['real9'] for p in pop])} |")
        top = [p for p in pop if p["tool"] >= (2.0 if role == "SP" else 0.8)]
        out.append(f"| spine (saturated) at the top (n {len(top)}), WAR per season | {slope([p['tool'] for p in top], [p['real'] for p in top])} |")
        out.append(f"\nSD of spine {st.pstdev([p['tool'] for p in pop]):.2f}, of realized {st.pstdev([p['real'] for p in pop]):.2f}.\n")
        edges = (-9, 1.0, 2.0, 3.0, 4.0, 99) if role == "SP" else (-9, 0.0, 0.5, 1.0, 1.5, 99)
        labs = ("< 1", "1 - 2", "2 - 3", "3 - 4", ">= 4") if role == "SP" else ("< 0", "0 - 0.5", "0.5 - 1", "1 - 1.5", ">= 1.5")
        out += bands(pop, "tool", edges, labs, ("real", "real9"))
        out.append("")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--chain-tag", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--leagues", nargs="+", default=list(LEAGUES))
    a = ap.parse_args()
    out = [f"# Part A: can the chain reach today's stars from their own ratings? ({a.tag})\n",
           "Stars and populations as defined in the header of `star_chain_diagnostic.py`. WAR is raw season WAR (the scale the anchor is fitted on) unless marked per 600 PA / per 9 IP. "
           "Chain = tool-only run total (current ratings, no observed stats) through the league's runs -> WAR anchor.\n"]
    for lg in a.leagues:
        hitters(lg, a.tag, a.chain_tag, out)
        pitchers(lg, a.tag, out)
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
