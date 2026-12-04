#!/usr/bin/env python3
"""Pitcher performance modifier (Phase A, item 4, design D8): does level-relative FIP above what the ratings predict
move next-cycle growth and potential revision?

Unit: pitcher prospects aged 17-25 at the start of a usable cycle, gap (potential - current, mean of stuff / movement /
control) >= 3, < 50 MLB IP before, >= 40 IP at one MiLB level in the season before the cycle. perf = -(FIP - the
league-environment mean FIP) (runs per 9, positive = better); resid = perf minus its regression on current ratings.
Outcomes: growth and potential change over the cycle as shares of the gap (released = stalled). Leagues / seasons:
vMLB 2033, PPL 1953, PPL 1954 (the seasons before the clean cycles). Held out: fit on one league-season, score the
other two (errors centred per league-season).

    python3 scripts/research/pitcher_performance.py
"""
from __future__ import annotations

import json
import math
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from typing import Any

import pitcher_common as pc
from statsplusplus.config.ratings import norm_continuous
from statsplusplus.data import development_rates as dr
from statsplusplus.utils.positions import LEVEL_KEY_MAP, LEVEL_NORM_AGE

# (league, stats season, cycle start, cycle end): the cycle whose start follows that season's last game
SEASONS = (("vmlb", 2033, "2033-10-04", "2034-10-07"), ("ppl", 1953, "1954-02-08", "1955-02-24"), ("ppl", 1954, "1954-11-08", "1955-11-19"))


def load(lg: str, season: int, d0: str, d1: str) -> list[dict[str, Any]]:
    conn = pc.conn_for(lg)
    scale = pc.scale_for(lg)
    cfg = json.loads((pc.ROOT / "data" / "baselines" / pc.BASELINE / "frozen" / lg / "config" / "league_settings.json").read_text())
    lmap = cfg.get("milb_league_map") or {}
    dob = {int(r[0]): r[1] for r in conn.execute("SELECT player_id, date_of_birth FROM players WHERE role IN (11,12,13) AND date_of_birth IS NOT NULL")}

    def snap(d: str) -> dict[int, tuple[float, float]]:
        out = {}
        for r in conn.execute("SELECT player_id, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl FROM ratings_history WHERE snapshot_date = ?", (d,)):
            v = [norm_continuous(x, scale) for x in r[1:]]
            if None not in v and r[0] in dob:
                f = [float(x) for x in v if x is not None]
                out[int(r[0])] = (sum(f[:3]) / 3, sum(f[3:]) / 3)
        return out

    s0, s1 = snap(d0), snap(d1)
    mlb_ip = {int(r[0]): r[1] for r in conn.execute("SELECT player_id, SUM(ip) FROM pitching_stats WHERE split_id=1 AND league_id IS NULL AND year < ? GROUP BY 1", (season + 1,))}
    lines: dict[int, list[tuple[int, int, float, float]]] = defaultdict(list)
    for r in conn.execute("""SELECT player_id, league_id, SUM(outs), SUM(hra), SUM(bb), SUM(COALESCE(hp,0)), SUM(k)
                             FROM pitching_stats WHERE split_id=1 AND league_id IS NOT NULL AND year = ? GROUP BY 1, 2""", (season,)):
        lv = lmap.get(str(r[1]))
        lv = lv.get("level") if isinstance(lv, dict) else lv
        if lv is None or not r[2]:
            continue
        ip = r[2] / 3
        lines[int(r[0])].append((int(r[1]), int(lv), ip, (13 * r[3] + 3 * (r[4] + r[5]) - 2 * r[6]) / ip))
    env = defaultdict(lambda: [0.0, 0.0])
    for ls in lines.values():
        for lid, lv, ip, fip in ls:
            env[lid][0] += fip * ip
            env[lid][1] += ip
    rows = []
    for pid, (c0, p0) in s0.items():
        gap = p0 - c0
        if gap < 3 or (mlb_ip.get(pid) or 0) >= 50 or pid not in lines:
            continue
        age = dr._years_between(dob[pid], d0)
        if not 17 <= age <= 25:
            continue
        lid, lv, ip, fip = max(lines[pid], key=lambda x: x[2])
        key = LEVEL_KEY_MAP.get(lv)
        if ip < 40 or key not in LEVEL_NORM_AGE:
            continue
        g, ce = ((s1[pid][0] - c0) / gap, (s1[pid][1] - p0) / gap) if pid in s1 else (0.0, 0.0)
        rows.append({"k": f"{lg}-{season}", "age": age, "gap": gap / 10, "cur": c0 / 10, "young": LEVEL_NORM_AGE[key] - age,
                     "perf": -(fip - env[lid][0] / env[lid][1]), "growth": g, "ceiling": ce, "ip": ip})
    b = pc.wls([[r["cur"]] for r in rows], [r["perf"] for r in rows])[0]
    for r in rows:
        r["resid"] = r["perf"] - (b[0] + b[1] * r["cur"])
    conn.close()
    return rows


def design(r: dict[str, Any], extra: list[str]) -> list[float]:
    return [r["age"], r["gap"], r["cur"], r["young"]] + [r[e] for e in extra]


def main() -> None:
    sets = {f"{lg}-{s}": load(lg, s, a, b) for lg, s, a, b in SEASONS}
    print("## Sample")
    for k, rows in sets.items():
        print(f"- {k}: n={len(rows)}, mean growth {st.mean(r['growth'] for r in rows):+.3f}, mean potential change {st.mean(r['ceiling'] for r in rows):+.3f}, sd of resid {st.pstdev(r['resid'] for r in rows):.2f} runs")
    print("\n## Coefficient of resid (per run of FIP better than the ratings predict), controls age, gap, current, young-for-level")
    print("| league-season | outcome | resid | se | young-for-level | se |")
    print("|---|---|---|---|---|---|")
    for k, rows in sets.items():
        for out in ("growth", "ceiling"):
            b, se = pc.wls([design(r, ["resid"]) for r in rows], [r[out] for r in rows])
            print(f"| {k} | {out} | {b[5]:+.3f} | {se[5]:.3f} | {b[4]:+.3f} | {se[4]:.3f} |")
    print("\n## Held out: fit on one league-season, score the others (RMSE centred per league-season); error removed by adding resid")
    print("| fit on | outcome | RMSE controls | RMSE + resid | removed |")
    print("|---|---|---|---|---|")
    for k in sets:
        train = sets[k]
        test = [r for kk in sets if kk != k for r in sets[kk]]
        for out in ("growth", "ceiling"):
            res = []
            for extra in ([], ["resid"]):
                b, _ = pc.wls([design(r, extra) for r in train], [r[out] for r in train])
                err: dict[str, list[float]] = defaultdict(list)
                for r in test:
                    err[r["k"]].append(pc.predict(b, design(r, extra)) - r[out])
                sq = []
                for e in err.values():
                    m = st.mean(e)
                    sq += [(v - m) ** 2 for v in e]
                res.append(math.sqrt(st.mean(sq)))
            print(f"| {k} | {out} | {res[0]:.4f} | {res[1]:.4f} | {100 * (res[0] - res[1]) / res[0]:+.2f}% |")
    print("\n## Interaction with age-for-level (resid x young): is an age-shaped modifier (PAC) supported?")
    for k, rows in sets.items():
        for out in ("growth", "ceiling"):
            for r in rows:
                r["rxy"] = r["resid"] * r["young"]
            b, se = pc.wls([design(r, ["resid", "rxy"]) for r in rows], [r[out] for r in rows])
            print(f"- {k} {out}: resid {b[5]:+.3f} ({se[5]:.3f}), resid x young {b[6]:+.3f} ({se[6]:.3f})")


if __name__ == "__main__":
    main()
