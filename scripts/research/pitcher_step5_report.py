#!/usr/bin/env python3
"""Pitcher evaluation step 5 gate report (research only; reads evaluated frozen copies, writes nothing to a league).

``--old`` / ``--new`` are evaluated copies made by ``pitcher_step4_prepare.py`` with the step 4 code (pitcher surplus on
the legacy stack) and with this tree (pitcher prospect surplus = expectation over the distribution).

    all   surplus by FV tier and role, hitter : pitcher ratio at equal FV, the hitter / SP / RP split next to MLB WAR,
          the reliever surplus discount on and off, spot checks, trade calculator and trade cards, point-mean check, timing

    python3 scripts/research/pitcher_step5_report.py all [--old golden-pe5n] [--new golden-pe6n]
"""
from __future__ import annotations

import argparse
import json
import os
import runpy
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from pitcher_step4_report import LEAGUES, SPOT, TIERS, League, _m, _tier  # noqa: E402
from statsplusplus.evaluation import player_value as pv  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402
from statsplusplus.evaluation.player_value import EXPECTATION_POINTS  # noqa: E402

ROOT = eb.ROOT


def _pros(L: League, which: dict[int, dict[str, Any]], role: str) -> list[dict[str, Any]]:
    if role == "hitters":
        return list(L.prospects(which, False).values())
    return [r for r in L.prospects(which, True).values() if r["bucket"] == role]


def t_tiers(Ls: dict[str, League]) -> None:
    print("## Pitcher prospect surplus by FV tier and role ($M; before = step 4 legacy stack, after = expectation)\n")
    print("| league | role | " + " | ".join(f"FV {t} before / after" for t in TIERS) + " | total before -> after |")
    print("|---|---|" + "---|" * (len(TIERS) + 1))
    for lg, L in Ls.items():
        for role in ("SP", "RP"):
            cells = []
            for t in TIERS:
                a = sum(r["surplus"] or 0 for r in _pros(L, L.old, role) if _tier(r["fv"]) == t)
                b = sum(r["surplus"] or 0 for r in _pros(L, L.new, role) if _tier(r["fv"]) == t)
                cells.append(f"{_m(a)} / {_m(b)}")
            ta = sum(r["surplus"] or 0 for r in _pros(L, L.old, role))
            tb = sum(r["surplus"] or 0 for r in _pros(L, L.new, role))
            print(f"| {lg} | {role} | " + " | ".join(cells) + f" | {_m(ta)} -> {_m(tb)} |")
    print()


def t_ratio(Ls: dict[str, League]) -> None:
    print("## Hitter : pitcher prospect surplus at equal FV (mean $M per prospect, after)\n")
    print("| league | FV | hitters (n) | SP (n) | RP (n) | hitter : SP | hitter : RP |")
    print("|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        for t in TIERS:
            m = {}
            for role in ("hitters", "SP", "RP"):
                sel = [r for r in _pros(L, L.new, role) if _tier(r["fv"]) == t]
                m[role] = (sum(r["surplus"] or 0 for r in sel) / len(sel) if sel else None, len(sel))
            f = lambda x: "-" if x[0] is None else f"{x[0] / 1e6:,.2f} ({x[1]})"                    # noqa: E731
            r_ = lambda a, b: "-" if a[0] is None or not b[0] else f"{a[0] / b[0]:.2f}"            # noqa: E731
            print(f"| {lg} | {t} | {f(m['hitters'])} | {f(m['SP'])} | {f(m['RP'])} | {r_(m['hitters'], m['SP'])} | "
                  f"{r_(m['hitters'], m['RP'])} |")
    print("\nTotal prospect surplus split next to MLB WAR (last two complete seasons, top level; pitcher WAR blended):\n")
    print("| league | hitters $M | SP $M | RP $M | pitcher share of prospect surplus (before -> after) | pitcher share of MLB WAR |")
    print("|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        tot = {role: sum(r["surplus"] or 0 for r in _pros(L, L.new, role)) for role in ("hitters", "SP", "RP")}
        old = {role: sum(r["surplus"] or 0 for r in _pros(L, L.old, role)) for role in ("hitters", "SP", "RP")}
        sh = lambda d: (d["SP"] + d["RP"]) / max(1.0, sum(d.values()))                           # noqa: E731
        c = L.c_new
        bat = dict(c.execute("SELECT year, SUM(war) FROM batting_stats WHERE league_id IS NULL AND split_id = 1 GROUP BY year").fetchall())
        pit = dict(c.execute("SELECT year, SUM((war + COALESCE(ra9war, war)) / 2.0) FROM pitching_stats WHERE league_id IS NULL "
                             "AND split_id = 1 GROUP BY year").fetchall())
        years = sorted(y for y in bat if y in pit)
        full = [y for y in years if (bat[y] or 0) + (pit[y] or 0) >= 0.5 * max((bat[x] or 0) + (pit[x] or 0) for x in years)][-2:]
        mlb = sum(pit[y] for y in full) / sum(bat[y] + pit[y] for y in full)
        print(f"| {lg} | {_m(tot['hitters'])} | {_m(tot['SP'])} | {_m(tot['RP'])} | {100 * sh(old):.1f} % -> {100 * sh(tot):.1f} % | "
              f"{100 * mlb:.1f} % ({', '.join(map(str, full))}) |")
    print()


def t_rp_discount(Ls: dict[str, League]) -> None:
    print("## Reliever surplus with and without the RP surplus discount (RP_DISCOUNT_*; $M, after)\n")
    print("The discount multiplies reliever surplus by 0.35 rising to 0.65 with peak WAR (a market effect on reliever WAR). "
          "'Off' re-runs the RP prospects with the multiplier at 1.\n")
    print("| league | " + " | ".join(f"FV {t} on / off" for t in TIERS) + " | total on / off | off : on |")
    print("|---|" + "---|" * (len(TIERS) + 2))
    if not hasattr(pv, "RP_DISCOUNT_BASE"):
        print("(the running code has no RP surplus discount: removed at the step 5 review; run from 029f511 for this table)\n")
        return
    for lg, L in Ls.items():
        ids = [r["player_id"] for r in _pros(L, L.new, "RP")]
        orig_get = type(L.ctx.weights).get_param

        def get_param(self: Any, key: str, default: Any = None) -> Any:
            if key == "RP_DISCOUNT_BASE":
                return 1.0
            if key == "RP_DISCOUNT_RANGE":
                return 0.0
            return orig_get(self, key, default)
        consts = (pv.RP_DISCOUNT_BASE, pv.RP_DISCOUNT_RANGE)
        try:
            type(L.ctx.weights).get_param = get_param            # type: ignore[method-assign]
            pv.RP_DISCOUNT_BASE, pv.RP_DISCOUNT_RANGE = 1.0, 0.0  # type: ignore[misc]
            off = service.evaluate(L.c_new, ids, L.ctx)
        finally:
            type(L.ctx.weights).get_param = orig_get             # type: ignore[method-assign]
            pv.RP_DISCOUNT_BASE, pv.RP_DISCOUNT_RANGE = consts    # type: ignore[misc]
        cells, ton, toff = [], 0.0, 0.0
        for t in TIERS:
            sel = [r for r in _pros(L, L.new, "RP") if _tier(r["fv"]) == t]
            a = sum(r["surplus"] or 0 for r in sel)
            b = sum((off[r["player_id"]].surplus if r["player_id"] in off else 0) for r in sel)
            ton, toff = ton + a, toff + b
            cells.append(f"{_m(a)} / {_m(b)}")
        print(f"| {lg} | " + " | ".join(cells) + f" | {_m(ton)} / {_m(toff)} | {toff / ton if ton else float('nan'):.2f} |")
    print()


def t_spot(Ls: dict[str, League]) -> None:
    print("## Spot checks (pitcher prospects, top 8 by FV)\n")
    for lg, L in Ls.items():
        tid = next((t for t, ab in L.cfg.team_abbr_map.items() if ab == SPOT[lg]), None)
        org = [p for p, r in L.prospects(L.new, True).items() if tid in (
            (L.players.get(p) or {}).get("parent_team_id"), (L.players.get(p) or {}).get("organization_id"),
            (L.players.get(p) or {}).get("team_id"))]
        org.sort(key=lambda p: -L.new[p]["fv_continuous"])
        print(f"### {lg} {SPOT[lg]}\n")
        print("| player | age | level | bucket | FV | mean peak WAR | priced peak WAR | surplus before -> after $M |")
        print("|---|---|---|---|---|---|---|---|")
        for p in org[:8]:
            r, d, o = L.new[p], L.dist(p), L.old.get(p) or {}
            print(f"| {L.name(p)} | {r['age']} | {r['level']} | {r['bucket']} | {r['fv']} | {d.mean_war:+.2f} | {r['peak_war']:+.2f} | "
                  f"{_m(o.get('surplus') or 0)} -> {_m(r['surplus'] or 0)} |")
        print()


def t_points(Ls: dict[str, League]) -> None:
    print(f"## Point check: the {EXPECTATION_POINTS} priced points against the distribution (pitcher prospects, after)\n")
    print("Stored peak WAR = weight-average of the priced points' WAR (penalty shift included); mean = the 512-path mean.\n")
    print("| league | prospects | mean |points - distribution| | largest | points mean - distribution mean (all) |")
    print("|---|---|---|---|---|")
    for lg, L in Ls.items():
        diffs = []
        for p, r in L.prospects(L.new, True).items():
            d = L.dist(p)
            pts = sum(w * v for w, v in d.points(EXPECTATION_POINTS))
            diffs.append(pts - d.mean_war)
        print(f"| {lg} | {len(diffs)} | {sum(abs(x) for x in diffs) / len(diffs):.3f} | {max(abs(x) for x in diffs):.3f} | "
              f"{sum(diffs) / len(diffs):+.3f} |")
    print()


def t_trade(Ls: dict[str, League], new: str) -> None:
    print("## Trade calculator and trade cards (two pitcher prospects per league, after)\n")
    print("Copies of the evaluated leagues under data/_s5_<league> (removed afterwards); the trade calculator's value_player "
          "and the app's /api/trade-value (the trade card), each against the stored surplus.\n")
    print("| league | player | bucket | FV | stored surplus $M | trade calculator $M | trade card $M | match |")
    print("|---|---|---|---|---|---|---|---|")
    dirs = {}
    for lg in LEAGUES:
        dst = ROOT / "data" / f"_s5_{lg}"
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(eb.BASE / new / lg, dst)
        dirs[lg] = dst
    os.environ["STATSPP_LEAGUE"] = f"_s5_{LEAGUES[0]}"
    sys.path[:0] = [str(ROOT / "web"), str(ROOT / "scripts")]
    try:
        from app import app as flask_app  # type: ignore
        for lg, L in Ls.items():
            os.environ["STATSPP_LEAGUE"] = f"_s5_{lg}"
            tc = runpy.run_path(str(ROOT / "scripts" / "trade_calculator.py"), run_name="tc")   # resolves the league on load
            picks = []
            for role in ("SP", "RP"):
                sel = sorted(_pros(L, L.new, role), key=lambda r: -(r["surplus"] or 0))
                picks += [r["player_id"] for r in sel[:1]]
            for p in picks:
                r = L.new[p]
                res = tc["value_player"]({"player_id": p})
                if "data" not in res:
                    print(f"| {lg} | {L.name(p)} | value_player: {res} |")
                    continue
                val = res["data"]["total_surplus"]["base"]
                with flask_app.test_client() as client:
                    resp = client.post("/api/trade-value", json={"player_id": p, "retention_pct": 0.0})
                    body = resp.get_json() or {}
                card = body.get("surplus")
                if isinstance(card, dict):
                    card = card.get("base")
                ok = val == max(0, r["surplus"] or 0) and card == val
                print(f"| {lg} | {L.name(p)} | {r['bucket']} | {r['fv']} | {_m(r['surplus'] or 0)} | {_m(val or 0)} | "
                      f"{_m(card or 0) if isinstance(card, (int, float)) else card} | {'yes' if ok else 'NO'} |")
    finally:
        for d in dirs.values():
            shutil.rmtree(d, ignore_errors=True)
    print()


def t_timing(old: str, new: str) -> None:
    print("## Timing: fv_calc per league (second run on each evaluated copy, this machine)\n")
    a = json.loads((eb.BASE / old / "timing.json").read_text())
    b = json.loads((eb.BASE / new / "timing.json").read_text())
    print("| league | step 4 code | step 5, with the row cache | step 5, without | saved by the cache |")
    print("|---|---|---|---|---|")
    for lg in LEAGUES:
        print(f"| {lg} | {a[lg]:.1f}s | {b[lg]:.1f}s | {b.get(lg + '_no_cache', float('nan')):.1f}s | "
              f"{b.get(lg + '_no_cache', float('nan')) - b[lg]:.1f}s |")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["all", "tiers", "ratio", "rp", "spot", "points", "trade", "timing"])
    p.add_argument("--old", default="golden-pe5n")
    p.add_argument("--new", default="golden-pe6n")
    args = p.parse_args()
    if args.cmd == "timing":
        t_timing(args.old, args.new)
        return 0
    Ls = {lg: League(lg, args.old, args.new) for lg in LEAGUES}
    for name, fn in (("tiers", t_tiers), ("ratio", t_ratio), ("rp", t_rp_discount), ("spot", t_spot), ("points", t_points)):
        if args.cmd in (name, "all"):
            fn(Ls)
    if args.cmd in ("trade", "all"):
        t_trade(Ls, args.new)
    if args.cmd == "all":
        t_timing(args.old, args.new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
