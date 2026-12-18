"""Pitcher evaluation step 7 gate report: established pitchers on the run spine (research only; writes nothing to a league).

``--old`` / ``--new`` are eval_baseline snapshots (``data/baselines/<tag>/<league>_players.csv``) before and after;
``--data`` is an evaluated copy of this tree (``pitcher_step4_prepare.py``) for the arbitration and bullpen sections,
``--data-old`` the copy before (bullpen only).

    established  tool WAR / peak WAR / surplus of established pitchers before / after, by role; named relievers; movers
    perwar       surplus per peak WAR, starters vs relievers, in WAR bands (< 0.5, 0.5-1, 1-2, 2+)
    arb          the arbitration salary curve the projection uses (SP vs RP at equal WAR) against the league's actual
                 arbitration-year salaries per prior-season WAR
    bullpen      depth-chart bullpen WAR per team (first projected season) against each league's actual team relief WAR
                 (last two complete seasons), split established relievers / prospects / starter prospects re-priced as RP
    share        pitcher share of prospect surplus (unchanged by this step; re-reported)

    python3 scripts/research/pitcher_step7_report.py all [--old pe8-after] [--new pe9-after] [--data golden-pe9n]
"""
from __future__ import annotations

import argparse
import csv
import os
import shutil
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.league_config import LeagueConfig  # noqa: E402
from statsplusplus.data.service_time import service_time  # noqa: E402
from statsplusplus.evaluation.arb import arb_salary  # noqa: E402

ROOT = eb.ROOT
LEAGUES = ("vmlb", "ppl", "emlb")
NAMED = {"vmlb": ("Lior Gaytan", "Mike Shackleton")}
BANDS = ((-9.0, 0.5), (0.5, 1.0), (1.0, 2.0), (2.0, 99.0))


def _band(lo: float, hi: float) -> str:
    return f"< {hi:g}" if lo < -1 else (f"{lo:g}+" if hi > 50 else f"{lo:g}-{hi:g}")


def _f(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _m(v: float) -> str:
    return f"{v / 1e6:,.1f}"


def _load(tag: str, lg: str) -> dict[str, dict[str, Any]]:
    return {r["player_id"]: r for r in csv.DictReader(open(eb.BASE / tag / f"{lg}_players.csv"))}


def _est(rows: dict[str, dict[str, Any]], bucket: str) -> list[dict[str, Any]]:
    return [r for r in rows.values() if r["hitter"] == "0" and r["bucket"] == bucket and r["prospect"] == "0"
            and r["ctrl_type"] != "fa" and r["level"] == "MLB"]


def t_established(a: argparse.Namespace) -> None:
    print("## Established MLB pitchers: tool WAR (composite table -> spine), peak WAR and surplus\n")
    print("corr(tool WAR, stat WAR) is in-sample (the stat WAR is the player's own weighted MLB record), a sanity check only.\n")
    print("| league | role | n | mean tool WAR before -> after | mean peak WAR before -> after | corr(tool, stat) before -> after | "
          "total surplus before -> after $M |")
    print("|---|---|---|---|---|---|---|")
    for lg in LEAGUES:
        o, n = _load(a.old, lg), _load(a.new, lg)
        for b in ("SP", "RP"):
            sel = [r for r in _est(n, b) if r["player_id"] in o]
            if not sel:
                continue
            t0 = [_f(o[r["player_id"]]["tool_war"]) for r in sel]
            t1 = [_f(r["tool_war"]) for r in sel]
            p0 = [_f(o[r["player_id"]]["peak_war"]) for r in sel]
            p1 = [_f(r["peak_war"]) for r in sel]
            ws = [(i, _f(r["stat_war"])) for i, r in enumerate(sel) if r["stat_war"] not in ("", None)]
            c0 = st.correlation([t0[i] for i, _ in ws], [v for _, v in ws]) if len(ws) > 2 else float("nan")
            c1 = st.correlation([t1[i] for i, _ in ws], [v for _, v in ws]) if len(ws) > 2 else float("nan")
            s0 = sum(_f(o[r["player_id"]]["surplus"]) for r in sel)
            s1 = sum(_f(r["surplus"]) for r in sel)
            print(f"| {lg} | {b} | {len(sel)} | {st.mean(t0):+.2f} -> {st.mean(t1):+.2f} | {st.mean(p0):+.2f} -> {st.mean(p1):+.2f} | "
                  f"{c0:.2f} -> {c1:.2f} | {_m(s0)} -> {_m(s1)} |")
    print("\n| league | pitcher | role | age | ceiling | stat WAR | tool WAR before -> after | peak WAR before -> after | "
          "surplus before -> after $M |")
    print("|---|---|---|---|---|---|---|---|---|")
    for lg in LEAGUES:
        o, n = _load(a.old, lg), _load(a.new, lg)
        est = [r for b in ("SP", "RP") for r in _est(n, b) if r["player_id"] in o]
        named = [r for r in est if r["name"] in NAMED.get(lg, ())]
        dk = lambda r: _f(r["peak_war"]) - _f(o[r["player_id"]]["peak_war"])            # noqa: E731
        movers = sorted(est, key=dk)
        for r in named + movers[-4:][::-1] + movers[:4]:
            x = o[r["player_id"]]
            print(f"| {lg} | {r['name']}{' (named)' if r in named else ''} | {r['bucket']} | {r['age']} | {r['ceiling']} | "
                  f"{r['stat_war'] or '-'} | {_f(x['tool_war']):+.2f} -> {_f(r['tool_war']):+.2f} | "
                  f"{_f(x['peak_war']):+.2f} -> {_f(r['peak_war']):+.2f} | {_m(_f(x['surplus']))} -> {_m(_f(r['surplus']))} |")
    print("\nYoung established pitchers (25 or younger, MLB): per-tool development\n")
    print("| league | n | mean peak WAR before -> after | total surplus before -> after $M |")
    print("|---|---|---|---|")
    for lg in LEAGUES:
        o, n = _load(a.old, lg), _load(a.new, lg)
        sel = [r for b in ("SP", "RP") for r in _est(n, b) if r["player_id"] in o and int(_f(r["age"])) <= 25]
        if sel:
            print(f"| {lg} | {len(sel)} | {st.mean(_f(o[r['player_id']]['peak_war']) for r in sel):+.2f} -> "
                  f"{st.mean(_f(r['peak_war']) for r in sel):+.2f} | {_m(sum(_f(o[r['player_id']]['surplus']) for r in sel))} -> "
                  f"{_m(sum(_f(r['surplus']) for r in sel))} |")
    print()


def t_perwar(a: argparse.Namespace) -> None:
    print("## Surplus per peak WAR, starters vs relievers, at equal peak WAR (after; $M per WAR, mean over players)\n")
    print("Established: MLB, pre-arb or arbitration, 3+ years of control. Prospects: pre-arb, 6 years. RP : SP above 1 means a "
          "reliever carries more surplus per WAR than a starter (the arbitration curve's role term, see 'arb').\n")
    for kind in ("established", "prospects"):
        print(f"### {kind}\n")
        print("| league | " + " | ".join(f"WAR {_band(lo, hi)}: SP / RP (n) = RP : SP" for lo, hi in BANDS) + " |")
        print("|---|" + "---|" * len(BANDS))
        for lg in LEAGUES:
            n = _load(a.new, lg)
            cells = []
            for lo, hi in BANDS:
                v: dict[str, list[float]] = {}
                for b in ("SP", "RP"):
                    if kind == "established":
                        sel = [r for r in _est(n, b) if r["ctrl_type"] in ("pre-arb", "arb", "contract")
                               and int(_f(r["years_control"])) >= 3]
                    else:
                        sel = [r for r in n.values() if r["hitter"] == "0" and r["bucket"] == b and r["prospect"] == "1"
                               and r["ctrl_type"] == "pre-arb" and int(_f(r["years_control"])) == 6]
                    v[b] = [_f(r["surplus"]) / 1e6 / _f(r["peak_war"]) for r in sel
                            if lo <= _f(r["peak_war"]) < hi and _f(r["peak_war"]) > 0.05]
                s, rr = v["SP"], v["RP"]
                if s and rr:
                    ms, mr = st.mean(s), st.mean(rr)
                    cells.append(f"{ms:.1f} / {mr:.1f} ({len(s)}/{len(rr)}) = {mr / ms if ms else float('nan'):.2f}")
                else:
                    cells.append(f"- ({len(s)}/{len(rr)})")
            print(f"| {lg} | " + " | ".join(cells) + " |")
        print()


def t_arb(a: argparse.Namespace) -> None:
    print("## The arbitration salary curve: model at equal WAR, SP vs RP, against the league's arbitration salaries\n")
    print("Model: `player_value` maps projected WAR to an Ovr (`WAR / 0.19 + 50`) and prices the first arbitration year with "
          "`arb.arb_salary` (RP: `ARB_RP_BASE * exp(ARB_RP_EXP * ovr)`, fitted once on 35 reliever arbitration contracts and shared "
          "by every league; SP and hitters: `ARB_HITTER_*`). League: MLB players with 3-5 completed service years on a "
          "contract signed for the current season, current salary against the prior season's blended WAR, by usage role "
          "(GS >= 50 % of G). PPL has perpetual arbitration (its own fitted curve) and is skipped.\n")
    print("| league | WAR band | model 1st-arb salary SP / RP $M | league salary SP (n) | league salary RP (n) | league RP : SP | model RP : SP |")
    print("|---|---|---|---|---|---|---|")
    for lg in ("vmlb", "emlb"):
        d = eb.BASE / a.data / lg
        ctx = load_evaluation_context(d)
        cfg = LeagueConfig(base_dir=d)
        conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        year = int(cfg.year)
        prev = year - 1
        stats = {int(r[0]): (float(r[1] or 0), float(r[2] or 0), float(r[3] or 0)) for r in conn.execute(
            """SELECT player_id, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(g), SUM(gs) FROM pitching_stats
               WHERE split_id = 1 AND league_id IS NULL AND year = ? GROUP BY 1""", (prev,))}
        rows: dict[str, list[tuple[float, float]]] = {"SP": [], "RP": []}
        for c in conn.execute("SELECT player_id, salary_0, current_year, years FROM contracts WHERE is_major = 1"):
            pid = int(c["player_id"])
            if pid not in stats or int(c["years"] or 0) != 1:
                continue
            svc = service_time(conn, pid)
            if not svc.exact or not 3 <= svc.completed_years <= 5:
                continue
            war, g, gs = stats[pid]
            if g <= 0:
                continue
            rows["SP" if gs >= 0.5 * g else "RP"].append((war, float(c["salary_0"] or 0)))
        conn.close()
        mn = ctx.league_minimum
        for lo, hi in BANDS:
            mid = 0.25 if lo < -1 else (2.5 if hi > 50 else (lo + hi) / 2)
            ovr = max(40, min(75, int(mid / 0.19 + 50)))
            msp, mrp = arb_salary(ovr, "SP", 1, mn, mn), arb_salary(ovr, "RP", 1, mn, mn)
            s = [v for w, v in rows["SP"] if lo <= w < hi]
            r = [v for w, v in rows["RP"] if lo <= w < hi]
            ls = st.median(s) if s else None
            lr = st.median(r) if r else None
            ratio = f"{lr / ls:.2f}" if ls and lr else "-"
            print(f"| {lg} | {_band(lo, hi)} | {_m(msp)} / {_m(mrp)} | {_m(ls) if ls else '-'} ({len(s)}) | "
                  f"{_m(lr) if lr else '-'} ({len(r)}) | {ratio} | {mrp / msp:.2f} |")
    print("\nLeague salaries are medians; they include players who signed multi-year deals earlier only if the deal is one year.\n")


def t_bullpen(a: argparse.Namespace) -> None:
    print("## Depth-chart bullpen WAR per team against actual team relief WAR\n")
    print("Projected: the depth chart's first season, sum of the bullpen's allocated WAR per MLB team (copies of the evaluated "
          "leagues under data/_s7_<league>, removed afterwards). Actual: per team and season, the blended WAR of pitchers with "
          "GS < 50 % of G (stints by team), mean over the last two complete seasons. 'Before' runs the same code on the "
          "--data-old copy (stored values before this step).\n")
    print("| league | copy | teams | projected bullpen WAR per team (mean) | of it: established RP | prospect RP | starter prospects as RP | "
          "established SP in the pen | actual relief WAR per team (seasons) | projected : actual |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    sys.path[:0] = [str(ROOT / "web"), str(ROOT / "scripts")]
    for tag in (a.data_old, a.data):
        dirs = {}
        for lg in LEAGUES:
            dst = ROOT / "data" / f"_s7_{lg}"
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(eb.BASE / tag / lg, dst)
            dirs[lg] = dst
        os.environ["STATSPP_LEAGUE"] = f"_s7_{LEAGUES[0]}"
        try:
            from app import app as flask_app  # type: ignore
            for lg in LEAGUES:
                os.environ["STATSPP_LEAGUE"] = f"_s7_{lg}"
                d = dirs[lg]
                cfg = LeagueConfig(base_dir=d)
                conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
                ev = {int(r[0]): (r[1], r[2]) for r in conn.execute("SELECT player_id, bucket, fv FROM evaluated_player")}
                actual: dict[int, list[float]] = {}
                seasons = [int(r[0]) for r in conn.execute(
                    """SELECT year FROM pitching_stats WHERE split_id = 1 AND league_id IS NULL GROUP BY year
                       HAVING SUM(outs) > 0.9 * (SELECT MAX(t) FROM (SELECT SUM(outs) t FROM pitching_stats
                       WHERE split_id = 1 AND league_id IS NULL GROUP BY year)) ORDER BY year DESC LIMIT 2""")]
                tids = sorted(cfg.mlb_team_ids)
                for y in seasons:
                    per: dict[int, float] = {}
                    for tid, pid, w, g, gs in conn.execute(
                            """SELECT team_id, player_id, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(g), SUM(gs) FROM pitching_stats
                               WHERE split_id = 1 AND league_id IS NULL AND year = ? GROUP BY 1, 2""", (y,)):
                        if g and gs < 0.5 * g and tid in tids:
                            per[int(tid)] = per.get(int(tid), 0.0) + float(w or 0)
                    for tid, v in per.items():
                        actual.setdefault(tid, []).append(v)
                conn.close()
                parts = {"est_rp": [], "pro_rp": [], "pro_sp": [], "est_sp": [], "total": []}
                import team_queries  # type: ignore
                for tid in tids:
                    with flask_app.test_request_context(f"/team/{tid}"):
                        flask_app.preprocess_request()
                        dc = team_queries.get_depth_chart(tid)
                    by = dc.get("by_year") or {}
                    if not by:
                        continue
                    y0 = by[sorted(by)[0]]
                    acc = {k: 0.0 for k in parts}
                    for e in y0.get("rp") or []:
                        b, fv = ev.get(int(e["pid"]), (None, None))
                        key = ("pro_sp" if b == "SP" else "pro_rp") if fv is not None else ("est_sp" if b == "SP" else "est_rp")
                        acc[key] += float(e.get("war") or 0)
                    acc["total"] = float((y0.get("pos_war") or {}).get("RP") or sum(acc.values()))
                    for k in parts:
                        parts[k].append(acc[k])
                act = [st.mean(v) for v in actual.values() if v]
                ma = st.mean(act) if act else float("nan")
                mt = st.mean(parts["total"]) if parts["total"] else float("nan")
                print(f"| {lg} | {tag} | {len(parts['total'])} | {mt:.2f} | {st.mean(parts['est_rp']):.2f} | {st.mean(parts['pro_rp']):.2f} | "
                      f"{st.mean(parts['pro_sp']):.2f} | {st.mean(parts['est_sp']):.2f} | {ma:.2f} ({', '.join(map(str, seasons))}) | "
                      f"{mt / ma if ma else float('nan'):.2f} |")
        finally:
            for dd in dirs.values():
                shutil.rmtree(dd, ignore_errors=True)
    print()


def t_share(a: argparse.Namespace) -> None:
    print("## Pitcher share of prospect surplus (after; prospects are not changed by this step)\n")
    print("| league | hitters $M | SP $M | RP $M | pitcher share |")
    print("|---|---|---|---|---|")
    for lg in LEAGUES:
        n = _load(a.new, lg)
        tot = {"h": 0.0, "SP": 0.0, "RP": 0.0}
        for r in n.values():
            if r["prospect"] != "1" or r["fv"] in ("", None):
                continue
            k = "h" if r["hitter"] == "1" else r["bucket"]
            if k in tot:
                tot[k] += _f(r["surplus"])
        s = (tot["SP"] + tot["RP"]) / max(1.0, sum(tot.values()))
        print(f"| {lg} | {_m(tot['h'])} | {_m(tot['SP'])} | {_m(tot['RP'])} | {100 * s:.1f} % |")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("cmd", choices=["all", "established", "perwar", "arb", "bullpen", "share"])
    p.add_argument("--old", default="pe8-after")
    p.add_argument("--new", default="pe9-after")
    p.add_argument("--data", default="golden-pe9n")
    p.add_argument("--data-old", dest="data_old", default="golden-pe8n")
    a = p.parse_args()
    for name, fn in (("established", t_established), ("perwar", t_perwar), ("arb", t_arb), ("share", t_share),
                     ("bullpen", t_bullpen)):
        if a.cmd in ("all", name):
            fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
