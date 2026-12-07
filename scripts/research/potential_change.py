#!/usr/bin/env python3
"""Item 8 measurement: the one-year potential-change process, and a research reconstruction with it (report only, read-only).

``measure``  One-year transitions from ``ratings_history``: the league's annual cycles as ``development_rates.collect`` keeps them
             (quiet-period cycles one season apart, tolerance 60 days; cycles with an engine switch or a snapshot gap over
             ``UNOBSERVABLE_GAP_DAYS`` excluded). Players aged 25 or younger at the cycle start (from date of birth), split into
             prospects (career MLB stat confidence before the cycle's season < .5) and young MLB. Per tool potential (hitters: contact,
             gap, power, eye, the tools the chain's tool -> wOBA fit uses; pitchers: stuff, the league's movement tool, control, the
             spine's tools), on the 20-80 scale: the one-year change. Mean, SD, P(>= +5), P(>= +10), P(<= -5), by age band, group,
             potential band and Acc (current Acc: history does not store it); cross-tool correlations; consecutive-cycle
             autocorrelation where a league has two cycles. Per league with the D1 shrinkage w = S / (S + 2) toward the pooled
             vMLB + PPL prior (S = seasons of cycles). Writes the transitions to ``--json``.
``reconstruct``  For every prospect of the ``--tag`` copy's prospect sub-pool: draws a potential path year by year from his age to
             age 27, each year a joint change vector resampled from the transitions of his age band and group (with probability w
             from his league, else from the pooled vMLB + PPL set), potentials capped at 80 and floored at the current rating. Hitters:
             the ceiling moves by the chain's own mapping (tool -> wOBA fit -> runs at 600 PA -> composite points); pitchers: the spine
             distribution is rebuilt at the new potentials. The outcome distribution is rebuilt for each draw; Star %, the floored mean
             (FV) and the mean (peak) are averaged over draws, and the shift is applied to the stored values. Ablation: mean change only
             (each year the cell mean), spread only (draws minus the cell mean), both.

    python3 scripts/research/potential_change.py measure --tag golden-pos-Sc --out F --json F2
    python3 scripts/research/potential_change.py reconstruct --tag golden-pos-Sc --transitions F2 --gate-json G --out F3
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import statistics as st
import sys
from datetime import date
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
HIT = (("contact", "cntct"), ("gap", "gap"), ("power", "pow"), ("eye", "eye"))
PEAK_AGE = 27
N_DRAWS = 40
STAR = 4.2


def age_band(a: int) -> str:
    return "<=19" if a <= 19 else "20-21" if a <= 21 else "22-23" if a <= 23 else "24-25"


def pot_band(p: float) -> str:
    return "<45" if p < 45 else "45-55" if p < 55 else "55-65" if p < 65 else ">=65"


def _pitch_tools(movement_tool: str) -> tuple[tuple[str, str], ...]:
    return (("stuff", "stf"), ("movement", "hra" if movement_tool == "hra" else "mov"), ("control", "ctrl"))


def transitions(lg: str, tag: str) -> dict[str, Any]:
    from statsplusplus.data import development_rates as dr
    from statsplusplus.evaluation.player_value import stat_confidence
    from statsplusplus.evaluation.service import pitcher_run_space
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    scale = ctx.ratings_scale
    fit = (ctx.run_space or {}).get("tool_woba_fit")
    space = pitcher_run_space(ctx)
    mt = space.movement_tool if space is not None else "movement"
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    switches = dr.league_switch_pairs(conn, scale=scale, woba_fit=fit)
    col = dr.collect(conn, dr.HITTER, scale=scale, woba_fit=fit, switch_pairs=switches)
    cycles = list(col.cycles)
    seasons = sorted(set(col.seasons))
    conn.row_factory = sqlite3.Row
    dob = {int(r["player_id"]): r["date_of_birth"] for r in conn.execute("SELECT player_id, date_of_birth FROM players")}
    role = {int(r["player_id"]): int(r["role"] or 0) for r in conn.execute("SELECT player_id, role FROM players")}
    acc = {int(r["player_id"]): r["acc"] for r in conn.execute("SELECT player_id, acc FROM latest_ratings")}
    pa: dict[int, dict[int, float]] = {}
    for p, y, v in conn.execute("SELECT player_id, year, SUM(pa) FROM mlb_batting_stats WHERE split_id = 1 GROUP BY 1, 2"):
        pa.setdefault(int(p), {})[int(y)] = float(v or 0)
    ip: dict[int, dict[int, float]] = {}
    for p, y, v in conn.execute("SELECT player_id, year, SUM(outs) / 3.0 FROM mlb_pitching_stats WHERE split_id = 1 GROUP BY 1, 2"):
        ip.setdefault(int(p), {})[int(y)] = float(v or 0)
    cols = ("player_id", "cntct", "gap", "pow", "eye", "pot_cntct", "pot_gap", "pot_pow", "pot_eye", "stf", "mov", "hra", "ctrl",
            "pot_stf", "pot_mov", "pot_hra", "pot_ctrl")

    def snap(d: str) -> dict[int, sqlite3.Row]:
        return {int(r["player_id"]): r for r in conn.execute(f"SELECT {', '.join(cols)} FROM ratings_history WHERE snapshot_date = ?", (d,))}
    rows: list[dict[str, Any]] = []
    for ci, (d0, d1) in enumerate(cycles):
        s0, s1 = snap(d0), snap(d1)
        y0 = int(d0[:4])
        for pid, a in s0.items():
            b = s1.get(pid)
            if b is None or not dob.get(pid):
                continue
            try:
                born = date.fromisoformat(str(dob[pid])[:10])
            except ValueError:
                continue
            age = int((date.fromisoformat(d0) - born).days // 365.25)
            if age > 25 or age < 16:
                continue
            is_p = role.get(pid, 0) in (11, 12, 13)
            cpa = sum(v for y, v in pa.get(pid, {}).items() if y < y0)
            cip = sum(v for y, v in ip.get(pid, {}).items() if y < y0)
            grp = "prospect" if stat_confidence(int(cpa), float(cip)) < 0.5 else "young MLB"
            tools = _pitch_tools(mt) if is_p else HIT
            dl: dict[str, float] = {}
            pot0: dict[str, float] = {}
            ok = True
            for name, c in tools:
                p0, p1 = norm_continuous(a[f"pot_{c}"], scale), norm_continuous(b[f"pot_{c}"], scale)
                if p0 is None or p1 is None:
                    ok = False
                    break
                dl[name], pot0[name] = p1 - p0, p0
            if ok:
                rows.append({"pid": pid, "cycle": ci, "kind": "P" if is_p else "H", "age": age, "group": grp, "acc": acc.get(pid), "d": dl, "pot0": pot0})
    conn.close()
    return {"lg": lg, "cycles": cycles, "seasons": seasons, "excluded": [(e.start, e.end, e.reason) for e in col.excluded], "rows": rows,
            "movement_tool": mt}


def _summ(v: list[float]) -> str:
    if len(v) < 5:
        return f"n {len(v)}"
    return (f"n {len(v)}: mean {st.mean(v):+.2f}, SD {st.pstdev(v):.2f}, P(>=+5) {sum(x >= 5 for x in v) / len(v):.1%}, "
            f"P(>=+10) {sum(x >= 10 for x in v) / len(v):.1%}, P(<=-5) {sum(x <= -5 for x in v) / len(v):.1%}")


def _corr(a: list[float], b: list[float]) -> float:
    if len(a) < 3 or st.pstdev(a) == 0 or st.pstdev(b) == 0:
        return float("nan")
    ma, mb = st.mean(a), st.mean(b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (len(a) * st.pstdev(a) * st.pstdev(b))


def cmd_measure(a: argparse.Namespace) -> None:
    T = {lg: transitions(lg, a.tag) for lg in LEAGUES}
    out = [f"# One-year potential change ({a.tag}; report only)\n", "Definitions in the header of `potential_change.py`.\n"]
    out.append("| league | cycles kept (seasons S) | excluded | w = S / (S + 2) | transitions hitters / pitchers |\n|---|---|---|---|---|")
    for lg, t in T.items():
        S = len(t["seasons"])
        out.append(f"| {lg} | {len(t['cycles'])} ({S}: {', '.join(map(str, t['seasons']))}) | {len(t['excluded'])} | {S / (S + 2):.2f} | "
                   f"{sum(r['kind'] == 'H' for r in t['rows'])} / {sum(r['kind'] == 'P' for r in t['rows'])} |")
    for kind, label in (("H", "hitters"), ("P", "pitchers")):
        out.append(f"\n## {label}\n")
        for lg in list(LEAGUES) + ["pooled vMLB + PPL"]:
            rs = [r for r in (T["vmlb"]["rows"] + T["ppl"]["rows"] if lg.startswith("pooled") else T[lg]["rows"]) if r["kind"] == kind]
            if not rs:
                continue
            tools = list(rs[0]["d"])
            out.append(f"### {lg} {label}\n")
            out.append("| split | " + " | ".join(tools) + " |\n|---|" + "---|" * len(tools))
            out.append("| all | " + " | ".join(_summ([r["d"][t] for r in rs]) for t in tools) + " |")
            for lab, key in (("age", lambda r: age_band(r["age"])), ("group", lambda r: r["group"]), ("Acc (current)", lambda r: str(r["acc"]))):
                for v in sorted({key(r) for r in rs}):
                    g = [r for r in rs if key(r) == v]
                    out.append(f"| {lab} {v} | " + " | ".join(_summ([r["d"][t] for r in g]) for t in tools) + " |")
            for t in tools:
                for b in ("<45", "45-55", "55-65", ">=65"):
                    g = [r["d"][t] for r in rs if pot_band(r["pot0"][t]) == b]
                    if len(g) >= 5:
                        out.append(f"| {t} potential {b} | " + " | ".join(_summ(g) if tt == t else "" for tt in tools) + " |")
            out.append("\nCross-tool correlation of the one-year changes: " + ", ".join(
                f"{tools[i]}-{tools[j]} {_corr([r['d'][tools[i]] for r in rs], [r['d'][tools[j]] for r in rs]):+.2f}"
                for i in range(len(tools)) for j in range(i + 1, len(tools))) + ".")
            if not lg.startswith("pooled") and len(T[lg]["cycles"]) >= 2:
                by: dict[int, dict[int, dict[str, float]]] = {}
                for r in rs:
                    by.setdefault(r["pid"], {})[r["cycle"]] = r["d"]
                ac = []
                for t in tools:
                    xs, ys = [], []
                    for cyc in by.values():
                        ks = sorted(cyc)
                        for i in range(len(ks) - 1):
                            if T[lg]["cycles"][ks[i]][1] <= T[lg]["cycles"][ks[i + 1]][0]:
                                xs.append(cyc[ks[i]][t]); ys.append(cyc[ks[i + 1]][t])
                    ac.append(f"{t} {_corr(xs, ys):+.2f} (n {len(xs)})")
                out.append("Consecutive non-overlapping cycles, same player, autocorrelation of the change: " + ", ".join(ac) + ".")
            out.append("")
    if a.json:
        Path(a.json).write_text(json.dumps(T))
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


def _pool(T: dict[str, Any], lg: str, kind: str, band: str, grp: str) -> tuple[list[dict[str, float]], list[dict[str, float]], float]:
    def cell(rows: list[dict[str, Any]]) -> list[dict[str, float]]:
        c = [r["d"] for r in rows if r["kind"] == kind and age_band(r["age"]) == band and r["group"] == grp]
        if len(c) < 20:
            c = [r["d"] for r in rows if r["kind"] == kind and age_band(r["age"]) == band]
        return c
    own = cell(T[lg]["rows"])
    pooled = cell(T["vmlb"]["rows"] + T["ppl"]["rows"])
    S = len(T[lg]["seasons"])
    return own, pooled, S / (S + 2)


def cmd_reconstruct(a: argparse.Namespace) -> None:
    from statsplusplus.data.prospect_valuation import level_key, outcome_context
    from statsplusplus.evaluation import pitcher_dist as pdist
    from statsplusplus.evaluation.constants import REPLACEMENT_WAR
    from statsplusplus.evaluation.fv import ABSOLUTE_LADDER_BUCKET
    from statsplusplus.evaluation.outcome_dist import outcome_distribution
    from statsplusplus.evaluation.player_value import stat_confidence
    from statsplusplus.evaluation.service import pitcher_path_tables, pitcher_run_space
    from statsplusplus.evaluation.surplus import fv_from_peak_war
    T = json.loads(Path(a.transitions).read_text())
    gate = {(g["lg"], g["type"]): g for g in json.loads(Path(a.gate_json).read_text())}
    rng = random.Random(122)
    out = [f"# Potential-change reconstruction ({a.tag}; research only, nothing wired into src/)\n", "Definitions in the header of `potential_change.py`.\n"]
    named = {"Chad Nance", "Rusty Davis", "Noel Rosner", "Joe Read", "Kevin Mead", "Victor Vallejos", "Jim Musser"}
    summary: list[str] = []
    for lg in LEAGUES:
        src = (eb.BASE / a.tag / lg).resolve()
        ctx = load_evaluation_context(src)
        rs = ctx.run_space or {}
        octx = outcome_context(ctx)
        space = pitcher_run_space(ctx)
        tables = pitcher_path_tables(ctx) if space is not None else None
        mt = T[lg]["movement_tool"]
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        lr = {int(r["player_id"]): r for r in conn.execute("SELECT * FROM latest_ratings")}
        cpa = {int(p): int(v or 0) for p, v in conn.execute("SELECT player_id, SUM(pa) FROM mlb_batting_stats WHERE split_id = 1 GROUP BY 1")}
        cip = {int(p): float(v or 0) for p, v in conn.execute("SELECT player_id, SUM(outs) / 3.0 FROM mlb_pitching_stats WHERE split_id = 1 GROUP BY 1")}
        recs = [r for r in store.evaluation_records(conn) if r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25]
        fit = rs.get("tool_woba_fit") or [0, 0, 0, 0, 0]
        slope_pts = (rs.get("comp_mapping") or {}).get("slope", 0.0)
        wscale = rs.get("woba_scale", 1.28)
        war_floor = (rs.get("anchor") or {}).get("sat_bot")

        def n(v: Any) -> Optional[float]:
            return norm_continuous(v, ctx.ratings_scale) if v is not None else None
        results: dict[str, list[dict[str, Any]]] = {"both": [], "mean": [], "spread": []}
        for r in recs:
            pid = int(r["player_id"])
            q = lr.get(pid)
            if q is None:
                continue
            kind = "P" if r["bucket"] in ("SP", "RP") else "H"
            age = int(r["age"])
            years = max(0, PEAK_AGE - age)
            grp = "prospect"
            if kind == "H":
                if octx is None or q["tool_only_score"] is None or r["ceiling"] is None:
                    continue
                cur = {nm: n(q[c]) for nm, c in HIT}
                pot = {nm: n(q[f"pot_{c}"]) for nm, c in HIT}
            else:
                if space is None or tables is None or r["bucket"] != "SP":
                    continue
                tl = _pitch_tools(mt)
                cur = {nm: n(q[c]) for nm, c in tl}
                pot = {nm: n(q[f"pot_{c}"]) for nm, c in tl}
            if any(v is None for v in (*cur.values(), *pot.values())):
                continue
            sc_ = stat_confidence(cpa.get(pid, 0), cip.get(pid, 0.0))

            def price(p_new: dict[str, float]) -> tuple[float, float, float]:
                """(Star %, floored mean, mean) of the distribution at the potentials ``p_new``."""
                if kind == "H":
                    dw = sum(fit[i + 1] * (p_new[nm] - pot[nm]) for i, (nm, _) in enumerate(HIT))
                    ceil = float(r["ceiling"]) + dw / wscale * 600.0 * slope_pts
                    d = outcome_distribution(float(q["tool_only_score"]), max(float(q["tool_only_score"]), ceil), float(age),
                                             level_key(str(r["level"])), r["bucket"], sc_, octx.prior, octx.comp_mapping, octx.run_anchor, octx.closure)
                else:
                    d = pdist.pitcher_outcome(space, pdist.table_for(tables, age), sp=True, stamina=n(q["stm"]), cur=cur, pot=p_new,
                                              pbabip=n(q["pbabip"]), bottom="shrunk")
                return d.star_prob, d.mean_war_floored(REPLACEMENT_WAR), d.mean_war
            base = price(pot)
            ladder = ABSOLUTE_LADDER_BUCKET if kind == "P" else r["bucket"]
            fv0 = fv_from_peak_war(base[1], ladder, None, war_floor=war_floor)
            bands = [age_band(min(25, age + y)) for y in range(years)]
            cells = {b: _pool(T, lg, kind, b, grp) for b in set(bands)}
            means = {b: {t: st.mean(d[t] for d in (c[0] + c[1])) if (c[0] + c[1]) else 0.0 for t in pot} for b, c in cells.items()}
            for mode in ("both", "mean", "spread"):
                acc_ = [0.0, 0.0, 0.0]
                draws = 1 if mode == "mean" else N_DRAWS
                for _ in range(draws):
                    p_new = dict(pot)
                    for b in bands:
                        own, pooled, w = cells[b]
                        src_ = own if (own and rng.random() < w) else pooled
                        if mode == "mean" or not src_:
                            dlt = means[b]
                        else:
                            dd = rng.choice(src_)
                            dlt = {t: dd[t] - (means[b][t] if mode == "spread" else 0.0) for t in pot}
                        p_new = {t: min(80.0, max(cur[t], p_new[t] + dlt[t])) for t in pot}
                    s_, fl, mn = price(p_new)
                    acc_ = [acc_[0] + s_, acc_[1] + fl, acc_[2] + mn]
                star, fl, mn = (x / draws for x in acc_)
                fv1 = fv_from_peak_war(fl, ladder, None, war_floor=war_floor)
                results[mode].append({"pid": pid, "name": r["name"], "kind": kind, "bucket": r["bucket"], "age": age, "level": r["level"],
                                      "star0": base[0], "star1": star, "fvc0": r["fv_continuous"], "fvc1": (r["fv_continuous"] or 0) + (fv1 - fv0),
                                      "fv0": r["fv"], "peak0": r["peak_war"], "peak1": (r["peak_war"] or 0) + (mn - base[2])})
        conn.close()
        out.append(f"\n## {lg}\n")
        out.append("| type | mode | prospects | Star % sum before -> after | mean fv_continuous before -> after (change) | mean peak_war change | FV 50+ / 55+ / 60+ before -> after |")
        out.append("|---|---|---|---|---|---|---|")
        for kind, label in (("H", "hitters"), ("P", "starters")):
            for mode in ("both", "mean", "spread"):
                g = [x for x in results[mode] if x["kind"] == kind]
                if not g:
                    continue

                def cnt(key: str, k: int) -> int:
                    return sum(1 for x in g if (x[key] or 0) >= k)
                out.append(f"| {label} | {mode} | {len(g)} | {sum(x['star0'] for x in g):.2f} -> {sum(x['star1'] for x in g):.2f} | "
                           f"{st.mean(x['fvc0'] or 0 for x in g):.2f} -> {st.mean(x['fvc1'] for x in g):.2f} ({st.mean(x['fvc1'] - (x['fvc0'] or 0) for x in g):+.2f}) | "
                           f"{st.mean(x['peak1'] - (x['peak0'] or 0) for x in g):+.2f} | " + " / ".join(f"{cnt('fvc0', k)}" for k in (50, 55, 60)) + " -> "
                           + " / ".join(f"{cnt('fvc1', k)}" for k in (50, 55, 60)) + " |")
                gt = gate.get((lg, label))
                if gt and mode == "both":
                    af = gt.get("af", 26.0)
                    hm0 = {k: sum(x["star0"] for x in g if max(1, round(af - x["age"])) <= int(k)) for k in ("3", "4", "5")}
                    hm1 = {k: sum(x["star1"] for x in g if max(1, round(af - x["age"])) <= int(k)) for k in ("3", "4", "5")}
                    tp = gt["T_pro"]
                    summary.append(f"| {lg} | {label} | {sum(x['star0'] for x in g):.2f} -> {sum(x['star1'] for x in g):.2f} | "
                                   + " / ".join(f"{sum(x['star0'] for x in g) / tp[k]:.2f} -> {sum(x['star1'] for x in g) / tp[k]:.2f}" for k in ("3", "4", "5")) + " | "
                                   + " / ".join(f"{hm0[k] / tp[k]:.2f} -> {hm1[k] / tp[k]:.2f}" for k in ("3", "4", "5")) + " |")
        for kind, label in (("H", "hitters"), ("P", "starters")):
            g = sorted([x for x in results["both"] if x["kind"] == kind], key=lambda x: -(x["fvc0"] or 0))
            sel = g[:20] + [x for x in g[20:] if x["name"] in named]
            out.append(f"\n{lg} {label}: top 20 prospects by fv_continuous, plus named players (mode both)\n")
            out.append("| player | bucket | age | level | FV | fv_continuous before -> after | peak_war before -> after | Star % before -> after |\n|---|---|---|---|---|---|---|---|")
            for x in sel:
                out.append(f"| {x['name']} | {x['bucket']} | {x['age']} | {x['level']} | {x['fv0']} | {(x['fvc0'] or 0):.1f} -> {x['fvc1']:.1f} | "
                           f"{(x['peak0'] or 0):.2f} -> {x['peak1']:.2f} | {100 * x['star0']:.1f} -> {100 * x['star1']:.1f} |")
    out.append("\n## Gate, prospect sub-pool (mode both): Star % sum, ratio vs share-adjusted T_pro(K) unmatched and horizon-matched, before -> after\n")
    out.append("| league | type | Star % sum | unmatched vs T_pro(3) / T_pro(4) / T_pro(5) | horizon-matched vs T_pro(3) / T_pro(4) / T_pro(5) |\n|---|---|---|---|---|")
    out += summary
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("--tag", default="golden-pos-Sc")
    m.add_argument("--out", required=True)
    m.add_argument("--json", required=True)
    r = sub.add_parser("reconstruct")
    r.add_argument("--tag", default="golden-pos-Sc")
    r.add_argument("--transitions", required=True)
    r.add_argument("--gate-json", required=True)
    r.add_argument("--out", required=True)
    a = ap.parse_args()
    cmd_measure(a) if a.cmd == "measure" else cmd_reconstruct(a)


if __name__ == "__main__":
    main()
