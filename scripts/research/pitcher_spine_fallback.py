#!/usr/bin/env python3
"""Pitchers the run spine cannot price, per league, and which spine rating is missing (pitcher evaluation step 8 review).

A pitcher whose current or potential stuff, movement tool (HRA where the league rates it) or control is missing gets no
spine inputs (``evaluation_run.pitcher_dist_inputs`` returns None). A prospect then gets no FV grade; an established
pitcher keeps the composite -> WAR fallback (Ovr -> WAR since step 8). Read-only on an evaluated frozen copy.

Usage:
    python3 scripts/research/pitcher_spine_fallback.py [--data golden-pe13n] [--leagues vmlb ppl emlb]
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
BASE = REPO / "data" / "baselines"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", default="golden-pe13n")
    p.add_argument("--leagues", nargs="+", default=["vmlb", "ppl", "emlb"])
    a = p.parse_args()
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.config.ratings import norm_continuous
    from statsplusplus.data.db import get_connection
    from statsplusplus.data.evaluation_run import build_env, load_player_inputs
    from statsplusplus.evaluation.service import pitcher_run_space

    print("| League | Pitchers evaluated | No spine inputs | of them MLB | of them minor leaguers (no FV grade) "
          "| Missing ratings (count) | Level of the fallbacks |")
    # both groups are valued through the composite -> WAR fallback; a minor leaguer also gets no FV grade
    print("|---|---|---|---|---|---|---|")
    for lg in a.leagues:
        ld = BASE / a.data / lg
        ctx = load_evaluation_context(ld)
        conn = get_connection(ld)
        space = pitcher_run_space(ctx)
        mt = space.movement_tool if space is not None else "movement"
        rows = conn.execute("SELECT player_id, level, fv FROM evaluated_player WHERE bucket IN ('SP','RP')").fetchall()
        meta = {r[0]: (r[1], r[2]) for r in rows}
        env = build_env(conn, ctx)
        inps = load_player_inputs(conn, env.role_map, list(meta), with_history=False,
                                  use_custom_scores=env.use_custom_scores, ratings_scale=ctx.ratings_scale)
        miss: Counter = Counter()
        lv: Counter = Counter()
        n_est = n_pro = n_bad = 0
        for inp in inps:
            r = inp.row
            mv, pmv = (inp.hra, inp.pot_hra) if mt == "hra" else (r.get("Mov"), r.get("PotMov"))
            vals = {"stuff": r.get("Stf"), "movement" if mt != "hra" else "hra": mv, "control": r.get("Ctrl"),
                    "pot stuff": r.get("PotStf"), "pot movement" if mt != "hra" else "pot hra": pmv,
                    "pot control": r.get("PotCtrl")}
            gone = [k for k, v in vals.items() if v is None or norm_continuous(v, ctx.ratings_scale) is None]
            if not gone:
                continue
            n_bad += 1
            miss[", ".join(gone)] += 1
            level, fv = meta.get(inp.player_id, (None, None))
            lv[str(level)] += 1
            if level == "MLB":
                n_est += 1
            else:
                n_pro += 1
        conn.close()
        print(f"| {lg} | {len(meta)} | {n_bad} | {n_est} | {n_pro} | "
              f"{'; '.join(f'{k} ({v})' for k, v in miss.most_common()) or '—'} | "
              f"{', '.join(f'{k} {v}' for k, v in lv.most_common()) or '—'} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
