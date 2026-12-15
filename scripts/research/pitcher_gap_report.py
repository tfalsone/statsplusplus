#!/usr/bin/env python3
"""Why does the pitcher spine sit below realized WAR in its own fitting season? (finalization Phase 4; report only)

For pitchers of the last three complete seasons (SP: GS >= 10, RP: IP >= 20, by the stored bucket), per season and role:
mean realized WAR (war / ra9war blend), the stored spine ``tool_war`` (saturated, at the role's expected innings), the same
with the saturation undone (``saturate_war`` inverted with the role's anchors), realized innings against the role's mean innings,
and WAR per 9 IP weighted by innings (what the spine's intercept reproduces) against the unweighted mean of per-pitcher rates.

    python3 scripts/research/pitcher_gap_report.py --tag golden-u2 --out F
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402


def unsaturate(w: float, a: dict) -> float:
    top, bot, mid = a["sat_top"], a["sat_bot"], a["sat_mid"]
    if w >= mid:
        span = max(0.1, top - mid)
        f = max(-0.999999, min(0.999999, (w - mid) / span))
        return mid + span * math.atanh(f)
    span = max(0.1, mid - bot)
    f = max(-0.999999, min(0.999999, (w - mid) / span))
    return mid + span * math.atanh(f)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-u2")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from statsplusplus.config.evaluation_context import load_evaluation_context
    w = [f"# Pitcher spine against realized WAR in its fitting seasons ({a.tag})\n",
         "Means per pitcher. tool_war = stored spine WAR (saturated, expected innings from stamina); linear = the same with the saturation undone; "
         "IP = realized innings against the role's mean innings; rate = WAR per 9 IP (weighted = sum WAR / sum IP; flat = mean of per-pitcher rates).\n",
         "| league | role | season | n | realized WAR | tool_war | linear | tool - realized | IP / role IP | rate weighted | rate flat | spine rate (tool_war / role IP x 9) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for lg in ("vmlb", "emlb", "ppl"):
        src = (eb.BASE / a.tag / lg).resolve()
        ctx = load_evaluation_context(src)
        sp = (ctx.tool_weights or {}).get("pitcher_run_space") or {}
        year = int(json.loads((src / "config" / "state.json").read_text())["year"])
        conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        ev = {int(r["player_id"]): r for r in store.evaluation_records(conn) if r["bucket"] in ("SP", "RP")}
        for role in ("SP", "RP"):
            sat = (sp.get("sat") or {}).get(role) or {}
            anchor = {"sat_top": sat.get("sat_top"), "sat_bot": sat.get("sat_bot_shrunk", sat.get("sat_bot")), "sat_mid": sat.get("sat_mid")}
            mip = float((sp.get("ip") or {}).get(role, {}).get("mean_ip") or 0)
            if None in anchor.values() or mip <= 0:
                continue
            for y in (year - 3, year - 2, year - 1):
                rows = []
                for pid, war, ip, gs in conn.execute(
                        "SELECT player_id, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(outs) / 3.0, SUM(gs) FROM mlb_pitching_stats "
                        "WHERE split_id = 1 AND year = ? GROUP BY player_id", (y,)):
                    e = ev.get(int(pid))
                    if e is None or e["bucket"] != role or float(ip or 0) <= 0:
                        continue
                    if (role == "SP" and (gs or 0) < 10) or (role == "RP" and float(ip) < 20):
                        continue
                    t = float(e["tool_war"] or 0)
                    rows.append((float(war or 0), float(ip), t, unsaturate(t, anchor)))
                if len(rows) < 25:
                    continue
                rw, tw, lw = st.mean(r[0] for r in rows), st.mean(r[2] for r in rows), st.mean(r[3] for r in rows)
                rate_w = sum(r[0] for r in rows) / sum(r[1] for r in rows) * 9
                rate_f = st.mean(r[0] / r[1] * 9 for r in rows)
                w.append(f"| {lg} | {role} | {y} | {len(rows)} | {rw:.2f} | {tw:.2f} | {lw:.2f} | {tw - rw:+.2f} | {st.mean(r[1] for r in rows) / mip:.2f} | "
                         f"{rate_w:.3f} | {rate_f:.3f} | {tw / mip * 9:.3f} |")
        conn.close()
    Path(a.out).write_text("\n".join(w) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
