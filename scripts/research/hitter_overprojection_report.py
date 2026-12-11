#!/usr/bin/env python3
"""Residual over-projection of established hitters (finalization Phase 4; report only, read-only).

Scorecard section 1: established hitters (>= 130 PA in the scored season) are projected above their actual WAR (vMLB -0.66,
eMLB -0.41 mean actual - projected before the usage factor). Where does it come from? For the same players, by stat-confidence
band and by age, each stored component's mean WAR beside the actual:

* tool_war   the tools-only talent projection (full season, no aging),
* stat_war   the weighted record of past MLB seasons (the stat side of the blend),
* peak_war   the blend (capped stat weight) that the value path starts from,
* proj       the value path's year-one WAR (peak x ramp x aging x usage factor).

Reading: ``actual - tool_war`` large and ``actual - stat_war`` small points at the tools; ``actual - peak_war`` between them
with sc near 1 points at the capped stat weight (the blend keeps the tool side); ``proj - peak_war`` (the multiplier the path
applies) against ``actual - peak_war`` points at aging / usage. Nothing is changed.

    python3 scripts/research/hitter_overprojection_report.py --run new8 --out data/baselines/scorecard/hitter_overprojection.md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_score as ss  # noqa: E402

AGE_BANDS = ((0, 25, "<=25"), (26, 28, "26-28"), (29, 31, "29-31"), (32, 99, "32+"))


def _age_band(a: Any) -> str:
    a = int(a or 0)
    return next(n for lo, hi, n in AGE_BANDS if lo <= a <= hi)


def _row(label: str, sel: list[dict[str, Any]]) -> str:
    m = lambda k: ss.mean([r[k] for r in sel]) or 0.0  # noqa: E731
    act, tool, stat, peak, proj = m("actual"), m("tool"), m("stat"), m("peak"), m("new")
    return (f"| {label} | {len(sel)} | {act:.2f} | {tool:.2f} | {stat:.2f} | {peak:.2f} | {proj:.2f} | {act - tool:+.2f} | {act - stat:+.2f} | "
            f"{act - peak:+.2f} | {act - proj:+.2f} | {proj - peak:+.2f} |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="new8")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ss.NEW = a.run
    out = [f"# Residual over-projection of established hitters ({a.run})\n",
           "Means in WAR for the scorecard's established hitters. `proj - peak` is what the value path's ramp, aging and usage factor do to "
           "the blended peak WAR.\n"]
    head = ["| group | n | actual | tool_war | stat_war | peak_war | proj | actual - tool | actual - stat | actual - peak | actual - proj | proj - peak |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for lg in ("vmlb", "emlb", "ppl"):
        L = ss.League(lg)
        rows = []
        for r in ss.established_rows(L):
            if r["role"] != "H":
                continue
            e = L.ev["new"][r["pid"]]
            if e["stat_war"] is None:
                continue
            rows.append({**r, "tool": float(e["tool_war"] or 0), "stat": float(e["stat_war"]), "peak": float(e["peak_war"] or 0)})
        out += [f"\n## {lg}\n", "By stat-confidence band\n", *head, _row("all", rows)]
        for lo, hi in ss.SC_BANDS:
            sel = [r for r in rows if lo <= r["sc"] < hi]
            if len(sel) >= 8:
                out.append(_row(f"sc {lo:.2f}-{min(hi, 1.0):.2f}", sel))
        out += ["\nBy age (sc 0.95+ only, the bulk of the sample)\n", *head]
        top = [r for r in rows if r["sc"] >= 0.95]
        for _, _, name in AGE_BANDS:
            sel = [r for r in top if _age_band(r["age"]) == name]
            if len(sel) >= 8:
                out.append(_row(f"age {name}", sel))
        out += ["\nBy tool-vs-record gap (sc 0.95+): stat_war minus tool_war\n", *head]
        for label, f in (("record above tools by 1+", lambda r: r["stat"] - r["tool"] >= 1.0),
                         ("within 1", lambda r: abs(r["stat"] - r["tool"]) < 1.0),
                         ("record below tools by 1+", lambda r: r["stat"] - r["tool"] <= -1.0)):
            sel = [r for r in top if f(r)]
            if len(sel) >= 8:
                out.append(_row(label, sel))
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
