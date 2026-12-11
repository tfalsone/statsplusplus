#!/usr/bin/env python3
"""Where do PPL's (and the other leagues') regulars fall between the chain and the realized season? (report only, read-only)

The scorecard's established hitters of an as-of run (``--asof-run``, default ``new11``), by ex-ante tier (PA in the season before the
scored one), stage by stage in raw WAR per player-season: the realized scored season; the chain on the as-of ratings (tool-only run total ->
``runs_to_war`` -> ``saturate_war``); the stored ``tool_war`` (this build: the COMPOSITE_TO_WAR table); ``peak_war`` (70 % tool + 30 % record);
the value path's talent WAR for the scored season (``war_rate``: peak after development and aging, at the priced usage); the path's year WAR
(``war``: with the usage factor). Also the playing time: realized PA against the priced basis.

    python3 scripts/research/regulars_chain_stages.py --asof-run new11 --out F
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor_reproduction as ar  # noqa: E402
import scorecard_score as ss  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.evaluation import facet_runs as fr  # noqa: E402

TIERS = (("450+", 450.0, 1e9), ("250-449", 250.0, 450.0), ("< 250", -1.0, 250.0))


def mean(x: list[float]) -> float:
    return sum(x) / len(x) if x else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--asof-run", default="new11")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ss.NEW = a.asof_run
    out = [f"# Regulars, stage by stage ({a.asof_run})\n",
           "Raw WAR per player-season, means; established hitters of the scorecard (>= 130 PA in the scored season; eMLB partial season rescaled to 600 PA). "
           "Tier = PA in the season before the scored one. chain = tool-only run total on the as-of ratings through the league's anchor.\n"]
    for lg in ("vmlb", "emlb", "ppl"):
        L = ss.League(lg)
        src = ss.SC / a.asof_run / "root" / "data" / lg
        ctx = load_evaluation_context(src)
        anchor = (ctx.run_space or {})["anchor"]
        basis = float((((ctx.weights.get("USAGE_FACTOR") or {}).get("H")) or {}).get("basis") or 540.0)
        got = ar.capture(ar._scratch(src, f"regulars-{a.asof_run}", lg))
        conn = ss.eng_db("new", lg)
        rows: list[dict[str, Any]] = []
        for r in ss.established_rows(L):
            if r["role"] != "H":
                continue
            pid = r["pid"]
            g, e = got.get(pid), L.ev["new"][pid]
            if g is None or e["bucket"] in ("SP", "RP"):
                continue
            path = {y.season: y for y in ss.store.get_path(conn, pid)}.get(L.cfg["out_year"])
            if path is None:
                continue
            ln = L.o_lines["bat"].get(pid, {}).get(L.cfg["out_year"], {})
            prior = (L.a_lines["bat"].get(pid, {}).get(L.cfg["out_year"] - 1) or {}).get("pa", 0.0)
            rows.append({"tier": next(n for n, lo, hi in TIERS if lo <= prior < hi), "real": r["actual"], "pa": float(ln.get("pa", 0.0)),
                         "chain": fr.saturate_war(fr.runs_to_war(g["total_tool"], anchor), anchor), "tool": float(e["tool_war"] or 0),
                         "peak": float(e["peak_war"] or 0), "rate": float(path.war_rate), "path": float(path.war), "age": int(e["age"] or 0)})
        conn.close()
        out.append(f"\n## {lg} (priced basis {basis:.0f} PA; scored season {L.cfg['out_year']})\n")
        out.append("| tier | n | realized | chain | tool_war | peak_war | path talent (war_rate) | path year (war) | PA realized | realized - chain | chain - tool_war | tool_war - peak | peak - talent | talent - path |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for lab in ("all",) + tuple(n for n, _, _ in TIERS):
            g = rows if lab == "all" else [r for r in rows if r["tier"] == lab]
            if len(g) < 8:
                continue
            m = lambda k: mean([r[k] for r in g])  # noqa: E731
            out.append(f"| {lab} | {len(g)} | {m('real'):.2f} | {m('chain'):.2f} | {m('tool'):.2f} | {m('peak'):.2f} | {m('rate'):.2f} | {m('path'):.2f} | {m('pa'):.0f} | "
                       f"{m('real') - m('chain'):+.2f} | {m('chain') - m('tool'):+.2f} | {m('tool') - m('peak'):+.2f} | {m('peak') - m('rate'):+.2f} | {m('rate') - m('path'):+.2f} |")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
