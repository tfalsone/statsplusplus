#!/usr/bin/env python3
"""Item 6: does ``fv_from_peak_war(peak_war)`` agree with the stored ``fv_continuous``? (report only; STATUS 3cc Step 3)

Reads frozen golden league DBs (``mode=ro``) through ``evaluation_store`` and ``prospect_valuation``; writes only ``--out``.

The two numbers of a hitter prospect:

* ``fv_continuous`` (``fv.calc_fv``): the ladder grade of the outcome distribution's FLOORED mean,
  ``fv_from_peak_war(dist.mean_war_floored(REPLACEMENT_WAR), bucket, war_floor=sat_bot)``, minus the documented penalty
  points. The distribution's WAR is the run spine (``score_to_war``: composite -> runs -> WAR -> saturate).
* ``peak_war`` (``compute_prospect_expected_value``): the weighted mean over the distribution's points (``points(9)``) of
  ``compute_player_value(fv_continuous=fv_q)["peak_war"]``, where ``fv_q`` is the point's ladder FV after the penalty's
  WAR shift. Inside, each point goes FV -> WAR again (``peak_war_from_fv``), is blended toward
  ``peak_war_from_score(composite)`` (a composite -> WAR TABLE, not the run spine) by stat confidence, then toward the
  same table WAR by the near-maxed blend (composite / ceiling > 0.7, when the table WAR is lower), then toward the MLB
  ``stat_war`` by the capped stat weight.

The decomposition rebuilds each step from the stored inputs (``prospect_valuation._stored_hitter_inputs``) and reads
every WAR on the same ladder (``fv_from_peak_war`` with the league floor), so each column is a grade-point step:

    floor     fv(mean_war) - pen          - fv(mean_war_floored) + pen     (the FV's floor at replacement)
    points    fv(sum w (war_i - shift))   - (fv(mean_war) - pen)           (9-point quadrature, penalty as a WAR shift)
    trip      fv(sum w fv_war_i)          - fv(sum w (war_i - shift))      (FV -> WAR round trip of each point)
    sc        lerp toward the table WAR by stat confidence
    nearmax   the near-maxed blend toward the table WAR
    stat      the capped stat-WAR blend
    resid     stored peak_war's grade - the rebuilt one (rebuild error)

Pitchers: ``fv_continuous`` is the absolute-ladder grade of the floored mean; ``peak_war`` prices each point at its own
WAR (no ladder round trip, no table WAR); only the difference distribution is reported.

Usage:
    python3 scripts/research/fv_peak_divergence.py [--golden golden-pos-Sc] [--out /tmp/pp/fv_peak.md]
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as es  # noqa: E402
from statsplusplus.data.prospect_valuation import (  # noqa: E402
    _stored_hitter_inputs, outcome_context, penalty_war, ratings_penalty,
)
from statsplusplus.evaluation.constants import (  # noqa: E402
    NEAR_MAXED_DENOMINATOR, NEAR_MAXED_REALIZATION_THRESHOLD, REPLACEMENT_WAR, STAT_WAR_WEIGHT_CAP,
)
from statsplusplus.evaluation.fv import ABSOLUTE_LADDER_BUCKET  # noqa: E402
from statsplusplus.evaluation.player_value import EXPECTATION_POINTS, stat_confidence, stat_war_weight  # noqa: E402
from statsplusplus.evaluation.surplus import fv_from_peak_war, peak_war_from_fv  # noqa: E402
from statsplusplus.evaluation.war import peak_war_from_score  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = ("vmlb", "ppl", "emlb")
NAMED_NAMES = ("Rusty Davis", "Noel Rosner", "Chad Nance")
STEPS = ("floor", "points", "trip", "sc", "nearmax", "stat", "resid")


def _q(v: list[float], f: float) -> float:
    s = sorted(v)
    return s[int(f * (len(s) - 1))]


def decompose(conn: sqlite3.Connection, ctx: Any, ev: Any) -> Optional[dict[str, Any]]:
    inp = _stored_hitter_inputs(conn, ctx, ev.player_id)
    if inp is None:
        return None
    dist, pe, r, octx = inp["dist"], inp["pe"], inp["r"], inp["ctx"]
    w = ctx.weights
    b = pe["bucket"]
    wf = octx.war_floor

    def fv(x: float) -> float:
        return fv_from_peak_war(x, b, None, war_floor=wf)

    pen = ratings_penalty(r["cntct_l"], r["cntct_r"], ctx.ratings_scale)
    w0 = dist.mean_war_floored(REPLACEMENT_WAR)
    w1 = dist.mean_war
    shift = penalty_war(dist, pen, b, wf)
    pts = dist.points(EXPECTATION_POINTS)
    w2 = sum(wt * (x - shift) for wt, x in pts)
    fvw = [peak_war_from_fv(fv_from_peak_war(x - shift, b, w, war_floor=wf), b, w) for _, x in pts]
    w3 = sum(wt * x for (wt, _), x in zip(pts, fvw))
    sc = stat_confidence(inp["pa"], inp["ip"])
    comp, ceil = float(pe["composite"]), float(pe["ceiling"])
    cw = peak_war_from_score(comp, b, w)
    tw = [x + (cw - x) * sc for x in fvw]
    w4 = sum(wt * x for (wt, _), x in zip(pts, tw))
    th = w.get_param("NEAR_MAXED_REALIZATION_THRESHOLD", NEAR_MAXED_REALIZATION_THRESHOLD) if w else NEAR_MAXED_REALIZATION_THRESHOLD
    den = w.get_param("NEAR_MAXED_DENOMINATOR", NEAR_MAXED_DENOMINATOR) if w else NEAR_MAXED_DENOMINATOR
    real = comp / ceil if ceil > 0 else 0.0
    nm = []
    for fw, t in zip(fvw, tw):
        if ceil > 0 and sc < 0.5 and real > th and cw < fw:
            bw = max(0.0, (real - th) / den) ** 2
            nm.append(t * (1 - bw) + cw * bw)
        else:
            nm.append(t)
    w5 = sum(wt * x for (wt, _), x in zip(pts, nm))
    sw = stat_war_weight(inp["pa"], inp["ip"], cap=STAT_WAR_WEIGHT_CAP) if ev.stat_war is not None else 0.0
    w6 = sum(wt * ((1 - sw) * x + sw * (ev.stat_war or 0.0)) for (wt, _), x in zip(pts, nm)) if sw > 0 else w5
    B = float(ev.fv_continuous)
    A = fv(float(ev.peak_war))
    g0 = max(20.0, fv(w0) - pen)
    g1 = max(20.0, fv(w1) - pen)
    g = [g0, g1, fv(w2), fv(w3), fv(w4), fv(w5), fv(w6), A]
    steps = {k: g[i + 1] - g[i] for i, k in enumerate(STEPS)}
    return {"pid": ev.player_id, "name": ev.name, "bucket": b, "age": ev.age, "level": ev.level, "comp": comp,
            "tool": float(r["tool_only_score"]), "ceil": ceil, "sc": sc, "pa": inp["pa"], "stat_war": ev.stat_war,
            "sw": sw, "pen": pen, "bust": dist.bust_prob, "w0": w0, "w1": w1, "w2": w2, "w3": w3, "w4": w4, "w5": w5,
            "w6": w6, "table_war": cw, "real": real, "peak": float(ev.peak_war), "A": A, "B": B, "B_rebuilt": g0,
            "diff": A - B, "steps": steps}


def league(golden: str, lg: str, out: list[str]) -> dict[str, Any]:
    d = BASE / golden / lg
    ctx = load_evaluation_context(d)
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    evs = es.graded_evaluations(conn)
    octx = outcome_context(ctx)
    wf = octx.war_floor if octx else None
    hit: list[dict[str, Any]] = []
    pit: list[float] = []
    for ev in evs.values():
        if ev.fv_continuous is None or ev.peak_war is None:
            continue
        if ev.bucket in ("SP", "RP"):
            pit.append(fv_from_peak_war(float(ev.peak_war), ABSOLUTE_LADDER_BUCKET, None, war_floor=wf) - float(ev.fv_continuous))
            continue
        row = decompose(conn, ctx, ev)
        if row is not None:
            hit.append(row)
    out.append(f"\n## {lg}\n")
    out.append(f"Graded evaluations: {len(evs)}; hitters with an outcome distribution {len(hit)}, pitchers {len(pit)}. "
               f"League WAR floor (FV 20) {wf}.\n")
    out.append("| type | n | mean | sd | p1 | p10 | p50 | p90 | p99 | share abs > 1 | share abs > 2.5 |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for lab, v in (("hitters: fv(peak_war) - fv_continuous", [h["diff"] for h in hit]),
                   ("hitters: rebuilt FV - stored fv_continuous (rebuild check)", [h["B_rebuilt"] - h["B"] for h in hit]),
                   ("pitchers: fv(peak_war) - fv_continuous", pit)):
        if not v:
            continue
        out.append(f"| {lab} | {len(v)} | {st.mean(v):+.2f} | {st.pstdev(v):.2f} | {_q(v, .01):+.2f} | {_q(v, .1):+.2f} | "
                   f"{_q(v, .5):+.2f} | {_q(v, .9):+.2f} | {_q(v, .99):+.2f} | "
                   f"{100 * sum(abs(x) > 1 for x in v) / len(v):.1f}% | {100 * sum(abs(x) > 2.5 for x in v) / len(v):.1f}% |")
    if hit:
        out.append("\nHitters: mean grade-point step (mean abs step in brackets; share of players where the step is nonzero):\n")
        out.append("| " + " | ".join(STEPS) + " |")
        out.append("|" + "---|" * len(STEPS))
        out.append("| " + " | ".join(
            f"{st.mean(h['steps'][k] for h in hit):+.2f} [{st.mean(abs(h['steps'][k]) for h in hit):.2f}; "
            f"{100 * sum(abs(h['steps'][k]) > 0.01 for h in hit) / len(hit):.0f}%]" for k in STEPS) + " |")
        out.append("\nHitters by stored fv_continuous tier: n, mean diff, then the mean of each step:\n")
        out.append("| tier | n | mean diff | share abs diff > 0.25 | " + " | ".join(STEPS) + " |")
        out.append("|" + "---|" * (4 + len(STEPS)))
        for lab, lo, hi in (("< 35", 0, 35), ("35-40", 35, 40), ("40-45", 40, 45), ("45-50", 45, 50), ("50-55", 50, 55),
                            (">= 55", 55, 99)):
            t = [h for h in hit if lo <= h["B"] < hi]
            if not t:
                continue
            out.append(f"| {lab} | {len(t)} | {st.mean(h['diff'] for h in t):+.2f} | "
                       f"{100 * sum(abs(h['diff']) > .25 for h in t) / len(t):.0f}% | "
                       + " | ".join(f"{st.mean(h['steps'][k] for h in t):+.2f}" for k in STEPS) + " |")
        out.append("\nSize of the table-WAR blends (stat-confidence lerp + near-maxed blend, W nearmax - W trip, WAR) and of the "
                   "round trip (W trip - W points, WAR), hitters:\n")
        out.append("| part | population | n affected (abs > 0.005 WAR) | mean change of affected | min | max |")
        out.append("|---|---|---|---|---|---|")
        parts: tuple[tuple[str, Callable[[dict[str, Any]], float]], ...] = (
            ("table-WAR blends", lambda h: float(h["w5"] - h["w3"])), ("round trip", lambda h: float(h["w3"] - h["w2"])))
        for part, f in parts:
            for pop, sel in (("all", hit), ("fv_continuous >= 45", [h for h in hit if h["B"] >= 45])):
                v = [f(h) for h in sel if abs(f(h)) > 0.005]
                if v:
                    out.append(f"| {part} | {pop} ({len(sel)}) | {len(v)} | {st.mean(v):+.3f} | {min(v):+.3f} | {max(v):+.3f} |")
                else:
                    out.append(f"| {part} | {pop} ({len(sel)}) | 0 | - | - | - |")
        top = sorted(hit, key=lambda h: -abs(h["diff"]))[:20]
        top45 = sorted([h for h in hit if h["B"] >= 45], key=lambda h: -abs(h["diff"]))[:20]
        named = [h for h in hit if h["name"] in NAMED_NAMES]
        cols = ("player | pid | pos | age | lvl | tool | comp | ceil | real | sc | PA | stat_war | sw | pen | bust | "
                "W floored mean | W mean | W points | W trip | W sc | W nearmax | W stat | table WAR | stored peak | "
                "fv(peak) | fv_cont | diff | " + " | ".join(STEPS))
        for title, rows in (("Named (worked examples)", named), ("Top 20 divergences (|diff|)", top),
                            ("Top 20 divergences among fv_continuous >= 45", top45)):
            out.append(f"\n{title}:\n")
            out.append("| " + cols + " |")
            out.append("|" + "---|" * (cols.count("|") + 1))
            for h in rows:
                sw_ = f"{h['stat_war']:.2f}" if h["stat_war"] is not None else "-"
                out.append(
                    f"| {h['name']} | {h['pid']} | {h['bucket']} | {h['age']} | {h['level']} | {h['tool']:.1f} | "
                    f"{h['comp']:.1f} | {h['ceil']:.1f} | {h['real']:.2f} | {h['sc']:.2f} | {h['pa']} | {sw_} | "
                    f"{h['sw']:.2f} | {h['pen']:.1f} | {h['bust']:.2f} | {h['w0']:.2f} | {h['w1']:.2f} | {h['w2']:.2f} | "
                    f"{h['w3']:.2f} | {h['w4']:.2f} | {h['w5']:.2f} | {h['w6']:.2f} | {h['table_war']:.2f} | "
                    f"{h['peak']:.2f} | {h['A']:.2f} | {h['B']:.2f} | {h['diff']:+.2f} | "
                    + " | ".join(f"{h['steps'][k]:+.2f}" for k in STEPS) + " |")
    return {"hit": hit, "pit": pit}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--golden", default="golden-pos-Sc")
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "pp" / "fv_peak.md"))
    args = ap.parse_args()
    out = [f"# Item 6: fv_from_peak_war(peak_war) vs fv_continuous on {args.golden} (report only)",
           "\nDefinitions in the header of `fv_peak_divergence.py`. W columns are WAR; steps are grade points."]
    for lg in LEAGUES:
        league(args.golden, lg, out)
    Path(args.out).write_text("\n".join(out) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
