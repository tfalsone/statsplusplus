"""Pitcher evaluation, step 5 review: the RP surplus discount removed. Report only.

Compares two ``eval_baseline`` snapshots (``data/baselines/<tag>/<league>_players.csv``): reliever prospect surplus by FV
tier, established reliever surplus (named relievers), and surplus per peak WAR for starters vs relievers at equal peak
WAR, so a role term left anywhere in the pricing shows up. The scarcity table's role shift (SP +2, RP -2 on the ceiling)
is the one role term the pricing still carries; its size is reported from the league's own scarcity table.

    python3 scripts/research/pitcher_rp_discount_report.py [--old pe6-after] [--new pe6rp-after] [--ctx golden-pe6n]
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.evaluation.surplus import scarcity_multiplier  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = ("vmlb", "ppl", "emlb")
TIERS = ("<=40", "45", "50", "55", "60+")
NAMED = {"vmlb": ("Lior Gaytan", "Mike Shackleton")}
WAR_BINS = ((0.25, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0), (2.0, 3.0), (3.0, 9.0))


def _load(tag: str, lg: str) -> dict[str, dict[str, Any]]:
    return {r["player_id"]: r for r in csv.DictReader(open(BASE / tag / f"{lg}_players.csv"))}


def _f(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _tier(fv: Any) -> str:
    f = _f(fv)
    return "<=40" if f <= 40 else "60+" if f >= 60 else str(int(f))


def _m(v: float) -> str:
    return f"{v / 1e6:,.1f}"


def _pit(rows: dict[str, dict[str, Any]], bucket: str, prospect: bool) -> list[dict[str, Any]]:
    return [r for r in rows.values() if r["hitter"] == "0" and r["bucket"] == bucket and (r["prospect"] == "1") == prospect
            and r["ctrl_type"] != "fa"]


def t_prospects(old: dict[str, Any], new: dict[str, Any]) -> None:
    print("## Reliever prospect surplus by FV tier ($M, before = with the discount, after = without)\n")
    print("| league | " + " | ".join(f"FV {t} (n) before / after" for t in TIERS) + " | total before -> after |")
    print("|---|" + "---|" * (len(TIERS) + 1))
    for lg in LEAGUES:
        o, n = old[lg], new[lg]
        cells, to, tn = [], 0.0, 0.0
        for t in TIERS:
            ids = [r["player_id"] for r in _pit(n, "RP", True) if _tier(r["fv"]) == t]
            a = sum(_f(o[i]["surplus"]) for i in ids if i in o)
            b = sum(_f(n[i]["surplus"]) for i in ids)
            to, tn = to + a, tn + b
            cells.append(f"{_m(a)} / {_m(b)} ({len(ids)})")
        print(f"| {lg} | " + " | ".join(cells) + f" | {_m(to)} -> {_m(tn)} |")
    print()


def t_established(old: dict[str, Any], new: dict[str, Any]) -> None:
    print("## Established relievers (MLB, not prospects, not free agents)\n")
    print("| league | relievers | with surplus > 0 before / after | total before -> after $M | starters' total (unchanged) $M |")
    print("|---|---|---|---|---|")
    for lg in LEAGUES:
        o, n = old[lg], new[lg]
        rp = _pit(n, "RP", False)
        a = sum(_f(o[r["player_id"]]["surplus"]) for r in rp if r["player_id"] in o)
        b = sum(_f(r["surplus"]) for r in rp)
        pa = sum(1 for r in rp if _f(o.get(r["player_id"], {}).get("surplus")) > 0)
        pb = sum(1 for r in rp if _f(r["surplus"]) > 0)
        sp = sum(_f(r["surplus"]) for r in _pit(n, "SP", False))
        print(f"| {lg} | {len(rp)} | {pa} / {pb} | {_m(a)} -> {_m(b)} | {_m(sp)} |")
    print()
    print("| league | reliever | age | peak WAR | stat WAR | years control (type) | surplus before -> after $M |")
    print("|---|---|---|---|---|---|---|")
    for lg in LEAGUES:
        o, n = old[lg], new[lg]
        rp = _pit(n, "RP", False)
        named = [r for r in rp if r["name"] in NAMED.get(lg, ())]
        top = sorted((r for r in rp if r not in named), key=lambda r: -_f(r["surplus"]))[:5]
        for r in named + top:
            b = o.get(r["player_id"], {})
            print(f"| {lg} | {r['name']}{' (named)' if r in named else ''} | {r['age']} | {_f(r['peak_war']):.2f} | "
                  f"{r['stat_war'] or '-'} | {r['years_control']} ({r['ctrl_type']}) | "
                  f"{_m(_f(b.get('surplus')))} -> {_m(_f(r['surplus']))} |")
    print()


def t_per_war(new: dict[str, Any]) -> None:
    print("## Surplus per peak WAR at equal peak WAR, starters vs relievers (after; $M per WAR, mean over players)\n")
    print("Prospects: pre-arb, six control years. Established: pre-arb or arbitration, same years of control in the bin "
          "pair (3+). A ratio below 1 is a role term the pricing still applies.\n")
    for kind, prospect in (("prospects", True), ("established", False)):
        print(f"### {kind}\n")
        print("| league | " + " | ".join(f"WAR {lo:g}-{hi:g} SP / RP (n)" for lo, hi in WAR_BINS) + " |")
        print("|---|" + "---|" * len(WAR_BINS))
        for lg in LEAGUES:
            n = new[lg]
            cells = []
            for lo, hi in WAR_BINS:
                vals: dict[str, list[float]] = {}
                for b in ("SP", "RP"):
                    sel = [r for r in _pit(n, b, prospect) if lo <= _f(r["peak_war"]) < hi
                           and (int(_f(r["years_control"])) == 6 if prospect else int(_f(r["years_control"])) >= 3)
                           and r["ctrl_type"] in (("pre-arb",) if prospect else ("pre-arb", "arb"))]
                    vals[b] = [_f(r["surplus"]) / 1e6 / _f(r["peak_war"]) for r in sel]
                s, rr = vals["SP"], vals["RP"]
                if s and rr:
                    ms, mr = sum(s) / len(s), sum(rr) / len(rr)
                    cells.append(f"{ms:.1f} / {mr:.1f} ({len(s)}/{len(rr)}) = {mr / ms if ms else float('nan'):.2f}")
                else:
                    cells.append(f"- ({len(s)}/{len(rr)})")
            print(f"| {lg} | " + " | ".join(cells) + " |")
        print()


def t_scarcity(new: dict[str, Any], ctx_tag: str) -> None:
    print("## The remaining role term: scarcity's ceiling shift (SP +2, RP -2)\n")
    print("Reliever prospects with surplus: scarcity multiplier at their ceiling as RP vs as SP (league's scarcity table).\n")
    print("| league | reliever prospects | mean scarcity as RP | mean as SP | RP : SP |")
    print("|---|---|---|---|---|")
    for lg in LEAGUES:
        ctx = load_evaluation_context(BASE / ctx_tag / lg)
        table = ctx.weights.scarcity_mult if ctx.weights is not None else None
        rp = [r for r in _pit(new[lg], "RP", True) if _f(r["surplus"]) > 0]
        a = [scarcity_multiplier(_f(r["ceiling"]), bucket="RP", scarcity_table=table) for r in rp]
        b = [scarcity_multiplier(_f(r["ceiling"]), bucket="SP", scarcity_table=table) for r in rp]
        if rp:
            ma, mb = sum(a) / len(a), sum(b) / len(b)
            print(f"| {lg} | {len(rp)} | {ma:.3f} | {mb:.3f} | {ma / mb if mb else float('nan'):.2f} |")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--old", default="pe6-after")
    p.add_argument("--new", default="pe6rp-after")
    p.add_argument("--ctx", default="golden-pe6n")
    a = p.parse_args()
    old = {lg: _load(a.old, lg) for lg in LEAGUES}
    new = {lg: _load(a.new, lg) for lg in LEAGUES}
    t_prospects(old, new)
    t_established(old, new)
    t_per_war(new)
    t_scarcity(new, a.ctx)
    return 0


if __name__ == "__main__":
    sys.exit(main())
