#!/usr/bin/env python3
"""Display readers moved onto the chain WAR: before (composite -> WAR default table) vs after (report only; STATUS 3ff Step 2).

Reads evaluated golden copies (``mode=ro``) through ``evaluation_store``:

* the outcome panel's position-average marker per bucket: ``war.peak_war_from_score(52, bucket)`` (the table the panel read)
  vs ``service.position_average_war`` (hitters: the run-space chain at 52; pitchers: the run spine at 52 tools);
* the prospect comps' WAR: ``war.peak_war_from_score(composite, bucket)`` vs ``service.comp_war`` for the named players and
  10 sample MLB players per league (every 10th by composite).

    python3 scripts/research/display_chain_moves.py [--golden golden-pos-H2] [--out F]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.evaluation.service import comp_war, position_average_war  # noqa: E402
from statsplusplus.evaluation.war import peak_war_from_score  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = ("vmlb", "ppl", "emlb")
BUCKETS = ("C", "SS", "2B", "3B", "CF", "COF", "1B", "SP", "RP")
NAMES = ("Chad Nance", "Rusty Davis", "Noel Rosner", "Joe Read", "Kevin Mead", "Victor Vallejos", "Jim Musser")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--golden", default="golden-pos-H2")
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "pp" / "display_moves.md"))
    args = ap.parse_args()
    out = [f"# Display readers on the chain WAR, {args.golden} (report only)"]
    for lg in LEAGUES:
        d = BASE / args.golden / lg
        ctx = load_evaluation_context(d)
        conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        out.append(f"\n## {lg}\n\nPosition-average marker (WAR):\n")
        out.append("| bucket | before (table at 52) | after (chain at 52) |\n|---|---|---|")
        for b in BUCKETS:
            after = position_average_war(ctx, b)
            out.append(f"| {b} | {peak_war_from_score(52, b):.1f} | {'-' if after is None else f'{after:.1f}'} |")
        evs = store.graded_evaluations(conn) | {e.player_id: e for e in store.get_evaluations(
            conn, [int(r[0]) for r in conn.execute("SELECT player_id FROM player_surplus")]).values()}
        named = [e for e in evs.values() if e.name in NAMES]
        mlb = sorted([e for e in evs.values() if str(e.level) == "MLB" and e.composite is not None and e.fv is None],
                     key=lambda e: e.composite)
        sample = mlb[:: max(1, len(mlb) // 10)][:10]
        out.append("\nComp WAR (the WAR a comp's ratings imply):\n")
        out.append("| player | bucket | level | composite | before (table) | after (chain) |\n|---|---|---|---|---|---|")
        for e in named + sample:
            out.append(f"| {e.name} | {e.bucket} | {e.level} | {e.composite} | {peak_war_from_score(e.composite, e.bucket):.2f} | "
                       f"{comp_war(ctx, e):.2f} |")
        conn.close()
    Path(args.out).write_text("\n".join(out) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
