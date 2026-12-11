#!/usr/bin/env python3
"""Phase 4 gate, V1: held-out coverage of one-year development, final code against the build before the package
(report only; finalization STATUS 4a Step 1).

Two engines, one observation population and one summarizer:

``--engine final``   (run from a clean ``git archive`` of the gate commit: ``PYTHONPATH=<root>/src``). The prediction is what
    the committed code draws for a player of that age and gap: the first year's draws of ``service.hitter_path_tables`` /
    ``service.pitcher_path_tables`` (``table_for`` picks the table by age and by the gap-tercile combination of the player's
    own starting gaps), built from the as-of copy of the league (``scorecard/gate4asof``: no learned rates, so the rows and the
    gap cells come from the leave-one-out priors of the OTHER primary league: ``gate4_build._loo``). Hitters: the draw's
    growth / revision share of the bat gap; pitchers: the draw's shares weighted by the player's own three gaps, summed.
``--engine before``  (run from a clean archive of the build before the package; ``golden-ww-head``). The old
    ``dev_coverage.py`` (closure-Beta hitters, age-only pitcher rows, leave-one-out priors) run unmodified except that each
    player-year's ``acc`` slot carries its gap band; its PIT lists are captured and summarized here.

Observations (both engines): the clean one-year cycles of ``development_rates.collect`` (D3 exclusions, ages 17-26, a gap in the
tool), cycle end month within one month of the start month. Hitters with a composite gap at the cycle start; pitchers with a gap in
all three tools. Gap band: hitters by the composite gap (< 6 / 6-16 / >= 16, the prior's tercile edges); pitchers by the majority
of the three tools' own tercile bands (sum of the three bands 0-2: low; 3-4: mid; 5-6: high). Realized shares within 0.005 of a
predicted value tie. eMLB has no usable year-apart cycle (reference only, n = 0).

Rule (pre-declared): in every primary-league cell (all, age band, gap band) with at least 40 players, the shares below p10 and above
p90 are each within 6-14 % (expected 10 %). A cell outside is listed with its n and the 90 % interval (1.645 se, clustered by
player).

    PYTHONPATH=<root>/src python3 scripts/research/gate4_coverage.py --engine final --out F.json
    PYTHONPATH=<root_head>/src python3 scripts/research/gate4_coverage.py --engine before --out B.json
    python3 scripts/research/gate4_coverage.py --report F.json B.json --out gate4_v1.md
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import sqlite3
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"))
AGE_BANDS = (("<=19", 0, 19), ("20-21", 20, 21), ("22-23", 22, 23), ("24-25", 24, 25), ("26", 26, 26))
GAP_BANDS = ("low", "mid", "high")
TIE = 0.005
BINS = ((0.0, 0.1), (0.1, 0.5), (0.5, 0.9), (0.9, 1.0))
Z90 = 1.645

Row = tuple[int, int, str, float, float]    # pid, age, gap band, lo, hi


def month_ok(d0: str, d1: str) -> bool:
    a, b = date.fromisoformat(d0), date.fromisoformat(d1)
    return abs((b.year * 12 + b.month) - (a.year * 12 + a.month) - 12) <= 1


def pit(pred: Sequence[float], x: float, tie: float) -> tuple[float, float]:
    n = len(pred)
    return bisect.bisect_left(pred, x - tie) / n, bisect.bisect_right(pred, x + tie) / n


def bins(lo: float, hi: float) -> list[float]:
    if hi - lo < 1e-12:
        v = min(lo, 1.0 - 1e-12)
        return [1.0 if b0 <= v < b1 or (b1 == 1.0 and v >= b0) else 0.0 for b0, b1 in BINS]
    return [max(0.0, min(hi, b1) - max(lo, b0)) / (hi - lo) for b0, b1 in BINS]


def summarize(rows: Sequence[Row]) -> dict[str, Any]:
    n = len(rows)
    if not n:
        return {"n": 0, "players": 0}
    out: dict[str, Any] = {"n": n, "players": len({r[0] for r in rows})}
    bs = [bins(r[3], r[4]) for r in rows]
    for name, vals in (("lo", [b[0] for b in bs]), ("hi", [b[3] for b in bs]), ("pit", [(r[3] + r[4]) / 2 for r in rows])):
        mean = sum(vals) / n
        by: dict[int, float] = defaultdict(float)
        for r, v in zip(rows, vals):
            by[r[0]] += v - mean
        out[name] = (mean, math.sqrt(sum(v * v for v in by.values())) / n)
    return out


# ---------------------------------------------------------------------------
# engine: final
# ---------------------------------------------------------------------------

def run_final(golden: str, asof: str) -> dict[str, list[Row]]:
    import gate4_build as g4
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data import development_rates as dr
    from statsplusplus.evaluation.development_prior_cells import GAP_CELL_PRIOR
    from statsplusplus.evaluation.pitcher_dist import table_for
    from statsplusplus.evaluation.service import hitter_path_tables, pitcher_path_tables
    from statsplusplus.models.development import MeasureSpec
    out: dict[str, list[Row]] = {}
    names = {"vmlb": "vMLB", "ppl": "PPL"}
    for lg, _ in LEAGUES:
        gd = BASE / golden / lg
        gctx = load_evaluation_context(gd)
        conn = sqlite3.connect(f"file:{gd / 'league.db'}?mode=ro", uri=True)
        scale = gctx.ratings_scale
        fit = (gctx.run_space or {}).get("tool_woba_fit")
        pairs = dr.league_switch_pairs(conn, scale=scale, woba_fit=fit)
        space = (gctx.tool_weights or {}).get("pitcher_run_space") or {}
        mt = str(space.get("movement_tool") if space.get("movement_tool") in ("hra", "movement") else "movement")
        saved = g4._loo(names[lg])
        try:
            actx = load_evaluation_context(BASE / "scorecard" / asof / "root" / "data" / lg)
            htab, ptab = hitter_path_tables(actx), pitcher_path_tables(actx)
        finally:
            g4._restore(saved)
        edges = GAP_CELL_PRIOR["edges"]
        spec = MeasureSpec()
        # hitters
        c = dr.collect(conn, dr.HITTER, scale=scale, woba_fit=fit, spec=spec, switch_pairs=pairs)
        keep = {i for i, cy in enumerate(c.cycles) if month_ok(*cy)}
        comp: dict[str, dict[int, Optional[float]]] = {}
        hg: list[Row] = []
        hp: list[Row] = []
        for x in c.obs:
            if x.cycle not in keep or x.gap <= 0:
                continue
            d0 = c.cycles[x.cycle][0]
            if d0 not in comp:
                comp[d0] = {int(p): (None if cs is None or cl is None else float(cl) - float(cs)) for p, cs, cl in conn.execute(
                    "SELECT player_id, composite_score, ceiling_score FROM ratings_history WHERE snapshot_date=?", (d0,))}
            g = comp[d0].get(x.pid)
            if g is None:
                continue
            g = max(0.0, g)
            band = GAP_BANDS[sum(1 for e in edges["bat"] if g >= e)]
            t = table_for(htab, x.age, (g,))
            if not t.draws:
                continue
            rows = t.draws[0]
            pg, pr = sorted(r[0] for r in rows), sorted(r[1] for r in rows)
            for coll, pred, val in ((hg, pg, x.grow / x.gap / x.years), (hp, pr, x.cut / x.gap / x.years)):
                lo, hi = pit(pred, val, TIE)
                coll.append((x.pid, x.age, band, lo, hi))
        out[f"{lg}|hitters|growth"], out[f"{lg}|hitters|potential"] = hg, hp
        # pitchers
        pc = dr.collect(conn, dr.PITCHER, scale=scale, spec=spec, switch_pairs=pairs)
        pk = [cy for cy in pc.cycles if month_ok(*cy)]
        tools = [dr.collect_tool(conn, t, scale=scale, cycles=pk, switch_pairs=pairs, spec=spec)[0] for t in ("stuff", mt, "control")]
        idx = [{(o.pid, o.cycle): o for o in obs} for obs in tools]
        pgl: list[Row] = []
        ppl: list[Row] = []
        for key, s in idx[0].items():
            m, k = idx[1].get(key), idx[2].get(key)
            if m is None or k is None:
                continue
            xs = (s, m, k)
            gaps = [o.gap for o in xs]
            if min(gaps) <= 0:
                continue
            tot = sum(gaps)
            tg = sum(o.grow for o in xs) / s.years
            tp = sum(o.cut for o in xs) / s.years
            slots = ("stuff", "movement", "control")
            tb = sum(sum(1 for e in edges[sl] if gp >= e) for sl, gp in zip(slots, gaps))
            band = "low" if tb <= 2 else "mid" if tb <= 4 else "high"
            t = table_for(ptab, s.age, tuple(gaps))
            if not t.draws:
                continue
            rows = t.draws[0]
            pc_ = sorted(sum(r[2 * j] * gaps[j] for j in range(3)) for r in rows)
            pp_ = sorted(sum(r[2 * j + 1] * gaps[j] for j in range(3)) for r in rows)
            for coll, pred, val in ((pgl, pc_, tg), (ppl, pp_, tp)):
                lo, hi = pit(pred, val, TIE * tot)
                coll.append((s.pid, s.age, band, lo, hi))
        out[f"{lg}|pitchers|growth"], out[f"{lg}|pitchers|potential"] = pgl, ppl
        conn.close()
    return out


# ---------------------------------------------------------------------------
# engine: before
# ---------------------------------------------------------------------------

def run_before(golden: str, root: Path) -> dict[str, list[Row]]:
    src = (root / "scripts" / "research" / "dev_coverage.py").read_text()
    # the gap band rides in the Pit's ``acc`` slot (the observation's own, so both engines use one definition)
    h_old = '        acc = L.acc.get(x.pid, "?")\n        for lab, ages in sets:'
    p_old = '        acc = L.acc.get(s.pid, "?")\n        means = []'
    assert src.count(h_old) == 1 and src.count(p_old) == 1, "dev_coverage.py differs from the expected 1d09cfd text"
    src = src.replace(h_old, '        acc = ("low", "mid", "high")[sum(1 for e in (6.0, 16.0) if gap_pts >= e)]\n        for lab, ages in sets:')
    src = src.replace(p_old, '        acc = PBAND(gaps)\n        means = []')
    ns: dict[str, Any] = {"__name__": "dev_coverage_gate4", "__file__": str(root / "scripts" / "research" / "dev_coverage.py")}
    sys.path.insert(0, str(root / "scripts" / "research"))
    # pitcher band: the prior's tercile edges for stuff / movement / control (the production prior's, one definition)
    edges = json.loads((BASE / "gate4" / "gap_edges.json").read_text())

    def pband(gaps: Sequence[float]) -> str:
        tb = sum(sum(1 for e in edges[sl] if gp >= e) for sl, gp in zip(("stuff", "movement", "control"), gaps))
        return "low" if tb <= 2 else "mid" if tb <= 4 else "high"
    ns["PBAND"] = pband
    exec(compile(src, "dev_coverage_gate4.py", "exec"), ns)
    ns["BASE"] = BASE
    rec: list[tuple[str, list[Any]]] = []
    orig_table = ns["table"]

    def table(title: str, groups: Any) -> Any:
        rec.append((title, list(groups[0][1])))
        return orig_table(title, groups)
    ns["table"] = table
    out: dict[str, list[Row]] = {}
    srcs = {"vmlb": "vMLB", "ppl": "PPL"}
    for lg, _ in LEAGUES:
        rec.clear()
        L = ns["League"](golden, lg)
        ns["run_hitters"](L, srcs[lg], [])
        ns["run_pitchers"](L, srcs[lg], [])
        for title, pits in rec:
            if "held-out" not in title or "noise" in title:
                continue
            rows = [(p.pid, p.age, p.acc, p.lo, p.hi) for p in pits]
            if title.startswith("Hitters, current"):
                out[f"{lg}|hitters|growth"] = rows
            elif title.startswith("Pitchers, current"):
                out[f"{lg}|pitchers|growth"] = rows
            elif title.startswith("Pitchers, potential"):
                out[f"{lg}|pitchers|potential"] = rows
    return out


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def cells(rows: Sequence[Row]) -> list[tuple[str, Sequence[Row]]]:
    g: list[tuple[str, Sequence[Row]]] = [("all", rows)]
    g += [(f"age {lab}", [r for r in rows if lo <= r[1] <= hi]) for lab, lo, hi in AGE_BANDS]
    g += [(f"gap {b}", [r for r in rows if r[2] == b]) for b in GAP_BANDS]
    return g


def fmt(s: dict[str, Any], key: str) -> str:
    m, se = s[key]
    return f"{100 * m:.1f} [{100 * (m - Z90 * se):.1f}, {100 * (m + Z90 * se):.1f}]"


def report(final: dict[str, list[Row]], before: dict[str, list[Row]], commit: str, out: Path) -> None:
    lines = [f"# Phase 4 gate, V1: held-out one-year coverage, final code ({commit}) against the build before the package", "",
             "Definitions and the rule in the header of `gate4_coverage.py`. Cells: share of the player-years below p10 / above p90 with "
             "the 90 % interval (clustered by player) and mean PIT; n = player-years (players). Expected 10 / 10 / .500. eMLB has no "
             "usable year-apart cycle (reference, n = 0).", ""]
    viol: list[str] = []
    for typ in ("hitters", "pitchers"):
        for coord in ("growth", "potential"):
            for lg, label in LEAGUES:
                k = f"{lg}|{typ}|{coord}"
                lines += [f"## {label}: {typ}, {coord}", "",
                          "| cell | n (players) | final < p10 | final > p90 | final mean PIT | before < p10 | before > p90 | before mean PIT |",
                          "|---|---|---|---|---|---|---|---|"]
                fb = dict(cells(final.get(k, [])))
                bb = dict(cells(before.get(k, [])))
                for name in fb:
                    s, b = summarize(fb[name]), summarize(bb.get(name, []))
                    if not s["n"]:
                        continue
                    bcell = (f"{fmt(b, 'lo')} | {fmt(b, 'hi')} | {b['pit'][0]:.3f}" if b["n"] else "- | - | -")
                    lines.append(f"| {name} | {s['n']} ({s['players']}) | {fmt(s, 'lo')} | {fmt(s, 'hi')} | {s['pit'][0]:.3f} | {bcell} |")
                    if s["players"] >= 40:
                        for tail, key in (("< p10", "lo"), ("> p90", "hi")):
                            m, se = s[key]
                            if not 0.06 <= m <= 0.14:
                                viol.append(f"{label} {typ} {coord}, {name}: {tail} {100 * m:.1f} % "
                                            f"[{100 * (m - Z90 * se):.1f}, {100 * (m + Z90 * se):.1f}], n {s['n']} ({s['players']} players)")
                lines.append("")
    lines += ["## Rule result (final code, primary cells with >= 40 players, both tails within 6-14 %)", ""]
    lines += (["**PASS**: every cell is inside 6-14 %."] if not viol else
              [f"**FAIL**: {len(viol)} tail readings outside 6-14 %:", ""] + [f"- {v}" for v in viol])
    out.write_text("\n".join(lines) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=("final", "before"))
    ap.add_argument("--golden", default=None)
    ap.add_argument("--asof", default="gate4asof")
    ap.add_argument("--root", default=None, help="archive root of the engine (before)")
    ap.add_argument("--report", nargs=2, metavar=("FINAL_JSON", "BEFORE_JSON"))
    ap.add_argument("--commit", default="153d85f")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.report:
        report(json.loads(Path(a.report[0]).read_text()), json.loads(Path(a.report[1]).read_text()), a.commit, Path(a.out))
        print(a.out)
        return 0
    if a.engine == "final":
        res = run_final(a.golden or "golden-final", a.asof)
    else:
        res = run_before(a.golden or "golden-ww-head", Path(a.root))
    Path(a.out).write_text(json.dumps(res))
    print(a.out, {k: len(v) for k, v in res.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
