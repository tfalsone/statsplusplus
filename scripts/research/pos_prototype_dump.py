#!/usr/bin/env python3
"""Per-player dump of an evaluated copy for the positional prototype report (read-only; run from the code tree of the arm).

Captures the facets from the real engine run of the tree this script is started from (``anchor_reproduction.capture`` on a scratch
copy) and writes, per hitter: bucket, listed position, tool-only facet runs, the saturated chain WAR at current ratings, and the
stored composite, ceiling, FV, fv_continuous, peak_war, surplus, age and level; plus the league's anchor and fielding curves, and the
realized WAR / PA of each hitter-season (300+ PA, t-2..t, pitcher seasons of 20+ IP excluded).

    python3 scripts/research/pos_prototype_dump.py --tag golden-pos-T --league vmlb --out F.json
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchor_reproduction as ar  # noqa: E402
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402


def main() -> None:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import facet_runs as fr
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--league", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    src = (eb.BASE / a.tag / a.league).resolve()
    ctx = load_evaluation_context(src)
    rs = ctx.run_space or {}
    anchor = rs["anchor"]
    got = ar.capture(ar._scratch(src, f"pp-{a.tag}", a.league))
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    _, years = sc.seasons(conn, cur_year)
    t = years[-1]
    listed = {int(r[0]): int(r[1] or 0) for r in conn.execute("SELECT player_id, pos FROM players")}
    players = {}
    for e in store.evaluation_records(conn):
        if e["bucket"] in ("SP", "RP"):
            continue
        pid = int(e["player_id"])
        g = got.get(pid)
        rec = {k: e[k] for k in ("name", "bucket", "age", "level", "composite", "ceiling", "fv", "fv_continuous", "peak_war", "surplus", "stat_confidence", "star_pct")}
        rec["pos"] = listed.get(pid, 0)
        if g is not None:
            rec.update(bat=g["bat_tool"], br=g["br_tool"], fld=g["fld_tool"], posr=g["pos"], total=g["total_tool"],
                       chain=fr.saturate_war(fr.runs_to_war(g["total_tool"], anchor), anchor))
        players[pid] = rec
    pit = {(int(r[0]), int(r[1])) for r in conn.execute(
        "SELECT player_id, year FROM mlb_pitching_stats WHERE split_id = 1 AND year BETWEEN ? AND ? GROUP BY 1, 2 HAVING SUM(outs) >= 60", (t - 2, t))}
    seasons = [[int(r[0]), int(r[1]), float(r[2]), float(r[3])] for r in conn.execute(
        "SELECT player_id, year, SUM(war), SUM(pa) FROM mlb_batting_stats WHERE split_id = 1 AND year BETWEEN ? AND ? GROUP BY 1, 2 HAVING SUM(pa) >= 300 AND SUM(war) IS NOT NULL",
        (t - 2, t)) if (int(r[0]), int(r[1])) not in pit]
    conn.close()
    out = {"anchor": anchor, "def_curve": rs.get("def_curve"), "t": t, "calib_year_hi": cur_year - 1, "players": players, "seasons": seasons}
    Path(a.out).write_text(json.dumps(out))
    print("wrote", a.out)


if __name__ == "__main__":
    main()
