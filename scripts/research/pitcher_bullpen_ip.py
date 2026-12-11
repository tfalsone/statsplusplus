"""Depth-chart bullpen innings against the league's actual relief innings (pitcher evaluation step 7 review, D). Read-only.

Actual, per MLB team and season (last two complete seasons; relievers = GS < 50 % of G): team IP, relief IP, relief
arms, the top-8 relievers' IP, relief WAR and WAR per 9. Depth chart as it was before the step 7 review fix (``projections.allocate_pitcher_time`` and
``team_queries._fmt_pitcher``): team IP ``DEFAULT_TEAM_IP``, 38 % to the pen over at most 8 arms, each arm's WAR =
his full-season WAR x min(IP / full IP, 1) with full IP 70 (RP) / 200 (SP). The spine prices that full-season WAR at the
league's role-mean IP, shown beside it.

    python3 scripts/research/pitcher_bullpen_ip.py [--data golden-pe9n]
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.league_config import LeagueConfig  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402
from statsplusplus.projections import DEFAULT_TEAM_IP  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", default="golden-pe9n")
    a = p.parse_args()
    rp_dc = DEFAULT_TEAM_IP * 0.38
    print("| league | seasons | team IP | relief IP (share) | relief arms | top-8 relief IP (per arm) | relief WAR | relief WAR / 9 | "
          "starter WAR / 9 | depth chart: team IP / pen IP / per arm / full IP | spine role-mean IP SP / RP |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for lg in LEAGUES:
        d = eb.BASE / a.data / lg
        ctx = load_evaluation_context(d)
        space = service.pitcher_run_space(ctx)
        tids = LeagueConfig(base_dir=d).mlb_team_ids
        conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
        tot = {y: o for y, o in conn.execute(
            "SELECT year, SUM(outs) FROM pitching_stats WHERE split_id = 1 AND league_id IS NULL GROUP BY year")}
        top = max(tot.values())
        seasons = sorted((y for y, o in tot.items() if o >= 0.9 * top), reverse=True)[:2]
        T: list[float] = []
        R: list[float] = []
        N: list[int] = []
        T8: list[float] = []
        W: list[float] = []
        w9r: list[tuple[float, float]] = []
        w9s: list[tuple[float, float]] = []
        for y in seasons:
            per: dict[int, list[tuple[float, float, bool]]] = {}
            for tid, outs, w, g, gs in conn.execute(
                    """SELECT team_id, SUM(outs), SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(g), SUM(gs) FROM pitching_stats
                       WHERE split_id = 1 AND league_id IS NULL AND year = ? GROUP BY team_id, player_id""", (y,)):
                if tid in tids and outs:
                    per.setdefault(int(tid), []).append((outs / 3.0, float(w or 0), bool(g and gs < 0.5 * g)))
            for arms in per.values():
                rel = [x for x in arms if x[2]]
                T.append(sum(x[0] for x in arms))
                R.append(sum(x[0] for x in rel))
                N.append(len(rel))
                T8.append(sum(sorted((x[0] for x in rel), reverse=True)[:8]))
                W.append(sum(x[1] for x in rel))
                w9r += [(x[1], x[0]) for x in rel]
                w9s += [(x[1], x[0]) for x in arms if not x[2]]
        conn.close()
        r9 = 9 * sum(w for w, _ in w9r) / sum(i for _, i in w9r)
        s9 = 9 * sum(w for w, _ in w9s) / sum(i for _, i in w9s)
        print(f"| {lg} | {', '.join(map(str, seasons))} | {st.mean(T):.0f} | {st.mean(R):.0f} ({st.mean(R) / st.mean(T):.0%}) | "
              f"{st.mean(N):.1f} | {st.mean(T8):.0f} ({st.mean(T8) / 8:.0f}) | {st.mean(W):.2f} | {r9:.3f} | {s9:.3f} | "
              f"{DEFAULT_TEAM_IP} / {rp_dc:.0f} / {rp_dc / 8:.0f} / 70 | {space.ip['SP'].mean_ip:.0f} / {space.ip['RP'].mean_ip:.0f} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
