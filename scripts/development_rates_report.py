#!/usr/bin/env python3
"""Development-rate measurement report on a frozen baseline (read-only).

Runs ``statsplusplus.data.development_rates`` against the frozen league DBs of an
``eval_baseline`` snapshot (opened ``mode=ro``) and prints tables:

    gate     the Session 117 research method reproduces data/baselines/clean_leagues.json
    compare  old method vs the D3 method side by side, with frame variants

Usage:
    python3 scripts/development_rates_report.py gate [--baseline baseline-s112]
    python3 scripts/development_rates_report.py compare [--leagues vmlb ppl emlb] [--n-boot 200]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.models.development import MeasureSpec, TypeRates  # noqa: E402

BASE = ROOT / "data" / "baselines"
# Spans of the Session 117 research (clean of league-wide re-grades); eMLB is reference only.
SPANS = {"vmlb": ("2033-09-16", "2034-11-04"), "ppl": ("1954-02-08", "1955-11-19"),
         "emlb": ("2033-11-09", "2034-07-03")}
CLOSURE_AGES = (17, 19, 21, 22, 23, 24, 25)
TOLERANCE = 1e-6


def _open(baseline: str, lg: str) -> tuple[sqlite3.Connection, str, list[float]]:
    fz = BASE / baseline / "frozen" / lg
    scale = str(json.loads((fz / "config" / "league_settings.json").read_text()).get("ratings_scale", "1-100"))
    fit = json.loads((fz / "config" / "tool_weights.json").read_text())["run_space"]["tool_woba_fit"]
    return sqlite3.connect(f"file:{fz / 'league.db'}?mode=ro", uri=True), scale, fit


def _closure(t: Optional[TypeRates]) -> dict[int, Any]:
    return {c.start_age: c for c in t.closure} if t else {}


def _legacy(conn: sqlite3.Connection, kind: dr._Kind, scale: str, fit: list[float], lg: str) -> Optional[TypeRates]:
    return dr.measure_type(conn, kind, scale=scale, woba_fit=fit, spec=MeasureSpec.legacy(),
                           cycles=[SPANS[lg]], n_boot=0)


def cmd_gate(args: argparse.Namespace) -> int:
    ref = json.loads((BASE / "clean_leagues.json").read_text())
    ok = True
    for lg in ("vmlb", "ppl"):
        conn, scale, fit = _open(args.baseline, lg)
        hit, pit = _legacy(conn, dr.HITTER, scale, fit, lg), _legacy(conn, dr.PITCHER, scale, fit, lg)
        assert hit is not None and pit is not None
        worst = 0.0
        for a, r in hit.ages.items():
            R = ref[lg]["rates"][str(a)]
            assert r.n_obs == R["n"], (lg, a, r.n_obs, R["n"])
            diffs = [r.growth - R["grow"], r.revision - R["cut"], r.no_prog - R["no_prog"],
                     r.cut25 - R["cut25"], r.raise25 - R["raise25"]]
            diffs += [r.growth_q[k] - v for k, v in zip(("p25", "p50", "p75"), R["q"])]
            worst = max(worst, *(abs(d) for d in diffs))
        for name, t, ek, gk in (("hitters", hit, "eff_cuts", "eff_growth"), ("pitchers", pit, "pitch_eff_cuts", "pitch_eff_growth")):
            c = _closure(t)
            worst = max(worst, *(abs(c[a].with_cuts - ref[lg][ek][str(a)]) for a in c),
                        *(abs(c[a].growth_only - ref[lg][gk][str(a)]) for a in c))
        good = worst < TOLERANCE
        ok &= good
        print(f"{lg}: ages {min(hit.ages)}-{max(hit.ages)}, n per age matches, max abs diff {worst:.2e}  {'PASS' if good else 'FAIL'}")
    return 0 if ok else 1


def _fmt(v: Optional[float], nd: int = 2) -> str:
    return "-" if v is None else f"{v:.{nd}f}"


def _rng(c: Any, which: str) -> str:
    lo, hi = getattr(c, f"{which}_lo"), getattr(c, f"{which}_hi")
    return f"{getattr(c, which):.2f} [{_fmt(lo)}-{_fmt(hi)}]"


def _print_type(lg: str, label: str, old: Optional[TypeRates], new: Optional[TypeRates],
                variants: dict[str, Optional[TypeRates]]) -> None:
    if old is None or new is None:
        print(f"\n### {lg} {label}: not available")
        return
    print(f"\n### {lg} {label}")
    print(f"cycles {len(new.cycles)} (span {new.years:.2f} y), re-grade pairs {list(new.regrade_pairs)}; "
          f"old method: one span {SPANS[lg][0]} -> {SPANS[lg][1]}")
    print("\n| Age | n old | n new | released | growth/yr old | growth/yr new [90%] | ceiling Δ/yr old | ceiling Δ/yr new [90%] |")
    print("|---|---|---|---|---|---|---|---|")
    for a in sorted(new.ages):
        n, o = new.ages[a], old.ages.get(a)
        print(f"| {a} | {o.n_obs if o else '-'} | {n.n_obs} | {n.n_released} ({n.n_released / n.n_obs:.0%}) | "
              f"{_fmt(o.growth if o else None, 3)} | {n.growth:+.3f} [{_fmt(n.growth_lo, 3)}, {_fmt(n.growth_hi, 3)}] | "
              f"{_fmt(o.revision if o else None, 3)} | {n.revision:+.3f} [{_fmt(n.revision_lo, 3)}, {_fmt(n.revision_hi, 3)}] |")
    print("\nEffective closure by 27 (stall included):\n")
    print("| Start age | old, cuts | old, growth only | new, cuts [90%] | new, growth only [90%] |")
    print("|---|---|---|---|---|")
    co, cn = _closure(old), _closure(new)
    for a in CLOSURE_AGES:
        if a in cn:
            print(f"| {a} | {_fmt(co[a].with_cuts if a in co else None)} | {_fmt(co[a].growth_only if a in co else None)} | "
                  f"{_rng(cn[a], 'with_cuts')} | {_rng(cn[a], 'growth_only')} |")
    print("\nNew-method effective closure (with cuts) by frame definition and per cycle:\n")
    ages = [a for a in (17, 19, 21, 23) if a in cn]
    print("| Variant | " + " | ".join(f"age {a}" for a in ages) + " |")
    print("|---|" + "---|" * len(ages))
    for name, t in variants.items():
        c = _closure(t)
        print(f"| {name} | " + " | ".join(_fmt(c[a].with_cuts if a in c else None) for a in ages) + " |")
    for c in new.cycles:
        print(f"| cycle {c.start} -> {c.end}{' (re-grade)' if c.contains_regrade else ''} | "
              + " | ".join(_fmt(c.closure.get(a)) for a in ages) + " |")
    print("\n| Cycle | frame current | frame potential | regulars | obs | released |")
    print("|---|---|---|---|---|---|")
    scale = 1000 if label == "hitters" else 1
    for c in new.cycles:
        print(f"| {c.start} -> {c.end} | {c.frame_current * scale:+.1f} | {c.frame_potential * scale:+.1f} | {c.n_regulars} | {c.n_obs} | {c.n_released} |")
    nz = new.noise
    print(f"\nScouting noise ({'x1000 ' if label == 'hitters' else ''}share of gap, per observation): "
          f"{len(nz.pairs)} near-zero pairs; band edges {nz.edges}; growth correction "
          f"{[round(x, 4) for x in nz.growth_share]}; potential (not applied) {[round(x, 4) for x in nz.revision_share]}; "
          f"n per band {list(nz.n_per_band)}; spread floor sd growth {nz.growth_sd:.3f}, potential {nz.revision_sd:.3f}"
          + (f"; NOTE {new.notes[0]}" if new.notes else ""))
    print("\nYear-to-year reversal (window-2 potential change per year / starting gap; baseline "
          f"{new.reversal_baseline:+.3f}):\n")
    print("| Window-1 potential change | n | mean window-1 share | window-2 potential/yr | window-2 growth/yr |")
    print("|---|---|---|---|---|")
    for r in new.reversal:
        print(f"| {r.band} | {r.n} | {r.window1_revision:+.2f} | {r.window2_revision:+.3f} | {r.window2_growth:+.3f} |")


def cmd_compare(args: argparse.Namespace) -> int:
    out: dict[str, Any] = {}
    for lg in args.leagues:
        conn, scale, fit = _open(args.baseline, lg)
        tag = " (reference only: CCP boosts / re-rates)" if lg == "emlb" else ""
        print(f"\n## {lg}{tag}")
        for kind, label in ((dr.HITTER, "hitters"), (dr.PITCHER, "pitchers")):
            f = fit if kind is dr.HITTER else None
            old = _legacy(conn, kind, scale, fit, lg)
            new = dr.measure_type(conn, kind, scale=scale, woba_fit=f, n_boot=args.n_boot)
            variants: dict[str, Optional[TypeRates]] = {
                "old method, whole cycles": dr.measure_type(
                    conn, kind, scale=scale, woba_fit=f, n_boot=0,
                    spec=replace(MeasureSpec.legacy(), max_age=26, closure_last_age=26, annualize_quantiles=True)),
                "new, no frame": dr.measure_type(conn, kind, scale=scale, woba_fit=f, n_boot=0,
                                                 spec=MeasureSpec(frame=False)),
                "new, frame = all regulars (as specified)": new,
                "new, frame = regulars aged <= 27": dr.measure_type(
                    conn, kind, scale=scale, woba_fit=f, n_boot=0, spec=MeasureSpec(frame_max_age=27)),
            }
            _print_type(lg, label, old, new, variants)
            out[f"{lg}_{label}"] = {"old": bool(old), "new": bool(new)}
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("gate", "compare"):
        s = sub.add_parser(name)
        s.add_argument("--baseline", default="baseline-s112")
        if name == "compare":
            s.add_argument("--leagues", nargs="+", default=["vmlb", "ppl", "emlb"])
            s.add_argument("--n-boot", type=int, default=200)
    args = p.parse_args()
    return {"gate": cmd_gate, "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
