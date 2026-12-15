#!/usr/bin/env python3
"""Double-count check for the usage factor (finalization Phase 4): do the fitted aging curves already carry the usage decline? Read-only.

For ex-ante regulars (hitters: prior-season PA >= 450; starters: GS >= half of G and 20+ IP; relievers: otherwise) who played
(survivors, as the aging curves' sample), by age in the season: playing time per season (PA / IP), the rate (WAR per 600 PA /
per 180 IP SP / per 65 IP RP) and WAR per season, each as a ratio to the 25-27 age band, beside the league's fitted aging
multiplier at that age (``war.aging_mult``, the whole-player curve; hitters: the bucket SS curve) as a ratio to its 25-27 value.

Reading: if the fitted multiplier tracks WAR per season (rate x usage), the curve already carries the usage decline and an age
term in the usage factor would count it twice; if it tracks the rate alone, the usage decline is not in the curve. The
columns ``curve - rate`` and ``curve - WAR`` give the gaps (the smaller absolute gap names what the curve follows).

    python3 scripts/research/usage_aging_check.py --data golden-usage [--out F]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "src"))
BASE = REPO / "data" / "baselines"
BANDS = ((0, 24, "<=24"), (25, 27, "25-27"), (28, 30, "28-30"), (31, 33, "31-33"), (34, 99, "34+"))
MID = {"<=24": 23, "25-27": 26, "28-30": 29, "31-33": 32, "34+": 35}


def band(age: int) -> str:
    return next(n for lo, hi, n in BANDS if lo <= age <= hi)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="golden-usage")
    ap.add_argument("--out")
    a = ap.parse_args()
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data.usage_factor import _complete_years, _lines
    from statsplusplus.evaluation.war import aging_mult
    out = [f"# Do the fitted aging curves carry the usage decline? ({a.data})\n"]
    for lg in ("vmlb", "emlb", "ppl"):
        d = BASE / a.data / lg
        conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
        cur_year = int(json.loads((d / "config" / "state.json").read_text())["year"])
        ctx = load_evaluation_context(d)
        age_now = {int(r[0]): int(r[1]) for r in conn.execute("SELECT player_id, age FROM players WHERE age IS NOT NULL")}
        bat, pit = _lines(conn)
        years = _complete_years(bat, cur_year - 1)
        war_b: dict[tuple[int, int], float] = {}
        for pid, y, w in conn.execute("SELECT player_id, year, SUM(war) FROM mlb_batting_stats WHERE split_id=1 GROUP BY 1, 2"):
            war_b[(int(pid), int(y))] = float(w or 0)
        war_p: dict[tuple[int, int], float] = {}
        for pid, y, w in conn.execute("SELECT player_id, year, SUM((war + COALESCE(ra9war, war)) / 2.0) FROM mlb_pitching_stats "
                                      "WHERE split_id=1 GROUP BY 1, 2"):
            war_p[(int(pid), int(y))] = float(w or 0)
        groups: dict[str, dict[str, list[tuple[float, float]]]] = {"H": defaultdict(list), "SP": defaultdict(list), "RP": defaultdict(list)}
        for pid, ys in bat.items():
            if pid not in age_now:
                continue
            for y in years:
                prev, cur = ys.get(y - 1), ys.get(y)
                if prev is None or cur is None or prev[0] < 450 or pit.get(pid, {}).get(y, (0.0,))[0] >= 20:
                    continue
                groups["H"][band(age_now[pid] - (cur_year - y))].append((cur[0], war_b.get((pid, y), 0.0)))
        for pid, ys in pit.items():
            if pid not in age_now:
                continue
            for y in years:
                prev, cur = ys.get(y - 1), ys.get(y)
                if prev is None or cur is None or prev[0] < 5:
                    continue
                role = "SP" if prev[2] >= 0.5 * prev[1] and prev[0] >= 20 else "RP"
                groups[role][band(age_now[pid] - (cur_year - y))].append((cur[0], war_p.get((pid, y), 0.0)))
        out.append(f"\n## {lg}\n")
        for role, per in (("H", 600.0), ("SP", 180.0), ("RP", 65.0)):
            g = groups[role]
            base = g.get("25-27", [])
            if len(base) < 30:
                continue
            u0 = st.mean(x for x, _ in base)
            w0 = st.mean(w for _, w in base)
            r0 = sum(w for _, w in base) / max(sum(x for x, _ in base), 1e-9)
            bucket = "SS" if role == "H" else role
            c0 = aging_mult(MID["25-27"], bucket, ctx.weights)
            out.append(f"\n**{role}** (played seasons of ex-ante regulars; ratios to the 25-27 band; rate = WAR per {per:.0f} {'PA' if role == 'H' else 'IP'})\n")
            out.append("| age | n | PA or IP | usage | rate | WAR / season | fitted curve | curve - rate | curve - WAR |")
            out.append("|---|---|---|---|---|---|---|---|---|")
            for _, _, name in BANDS:
                v = g.get(name, [])
                if len(v) < 20:
                    continue
                u = st.mean(x for x, _ in v) / u0
                r = (sum(w for _, w in v) / max(sum(x for x, _ in v), 1e-9)) / r0 if r0 > 0 else float("nan")
                wr = st.mean(w for _, w in v) / w0 if w0 > 0 else float("nan")
                c = aging_mult(MID[name], bucket, ctx.weights) / c0
                out.append(f"| {name} | {len(v)} | {st.mean(x for x, _ in v):.0f} | {u:.2f} | {r:.2f} | {wr:.2f} | {c:.2f} | {c - r:+.2f} | {c - wr:+.2f} |")
        conn.close()
    text = "\n".join(out) + "\n"
    if a.out:
        Path(a.out).write_text(text)
        print("wrote", a.out)
    else:
        print(text)


if __name__ == "__main__":
    main()
