#!/usr/bin/env python3
"""Item 7 star check on a redefined check pool (report only; a guardrail, never a fit target; read-only).

The old check compared the stars the prospect pool expects with ALL first-time stars. Only part of the first-time stars were in the pool
shortly before their breakout, so this version measures against what the check pool can supply:

* CHECK POOL = the prospect pool (``star_check.pool_rows``: stat confidence < .5, FV graded, age <= 25) PLUS the young MLB players
  (MLB level, age <= 25, no stored Star %, not already a star of the history: a first-time star is a future event).
* Star % of a prospect = stored ``star_pct`` (its outcome distribution). A young MLB hitter has none: his distribution is rebuilt from the
  stored inputs (tool-only floor, ceiling, age, stat confidence, the league's prior and closure), with the Beta mean set so the mean peak
  WAR equals his stored ``peak_war`` ("peak_war on the same distribution"); Star % = P(peak >= 4.2). A young MLB pitcher: 1 if
  ``peak_war`` >= 4.2 else 0 (a point mass). Column "point" gives that point-mass reading for hitters too.
* TARGET T(K) = first-time stars per season x sum_{k=1..K} s_k, s_k = share of first-time stars (debut observed) who were in the check
  pool k seasons before their first star season (age <= 25 at the start of f-k). Old pool: age <= 25 and stat confidence of the
  career before < .5.
* Star = ``star_check`` rule (mean WAR of qualified seasons in t-2..t >= 4.2, >= 2 qualified, qualified in t; hitters 300+ PA, pitchers
  100+ IP; WAR the war / ra9war blend for pitchers). Pitchers: starters only on the expected side (no reliever is a star).

    python3 scripts/research/star_check_pool.py --tag golden-i5 --out F
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.prospect_valuation import level_key, outcome_context  # noqa: E402
from statsplusplus.evaluation.outcome_dist import outcome_distribution  # noqa: E402
from statsplusplus.evaluation.player_value import stat_confidence  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")
KS = (3, 4, 5)


def lead_shares(lg: str, tag: str) -> dict[str, Any]:
    """Per type: first-time stars per season, and s_k for the old and the new pool."""
    src = (eb.BASE / tag / lg).resolve()
    cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    data, years = sc.seasons(conn, cur_year)
    age_now = {int(r[0]): int(r[1]) for r in conn.execute("SELECT player_id, age FROM players WHERE age IS NOT NULL")}
    conn.close()
    pa = {p: {y: v[1] for y, v in ys.items()} for p, ys in data["H"].items()}
    ip = {p: {y: v[1] for y, v in ys.items()} for p, ys in data["P"].items()}
    first = years[0]
    out: dict[str, Any] = {"years": years}
    for kind, minq in (("H", sc.MIN_PA), ("P", sc.MIN_IP)):
        r = sc.analyze(kind, data[kind], years, minq, age_now, cur_year)
        tbl = sc.star_table(data[kind], years, minq)
        ever: dict[int, int] = {}
        for p in tbl:
            for t in years:
                if tbl[p].get(t):
                    ever.setdefault(p, t)
        rows = []
        for p, f in ever.items():
            if f < first + 3 or p not in age_now:
                continue
            seen = sorted(set(pa.get(p, {})) | set(ip.get(p, {})))
            debut = next((y for y in seen if pa.get(p, {}).get(y, 0) > 0 or ip.get(p, {}).get(y, 0) > 0), None)
            if debut is None or debut <= first:
                continue
            rows.append((p, f))

        def young(p: int, s: int) -> bool:
            return age_now[p] - (cur_year - s) <= 25

        def old_pool(p: int, s: int) -> bool:
            cpa = sum(v for y, v in pa.get(p, {}).items() if y < s)
            cip = sum(v for y, v in ip.get(p, {}).items() if y < s)
            return young(p, s) and stat_confidence(int(cpa), float(cip)) < 0.5

        n = len(rows)
        out[kind] = {"inflow": r["inflow"], "n": n, "old_share_of_all": r["share"],
                     "s_old": {k: sum(1 for p, f in rows if old_pool(p, f - k)) / n for k in range(1, 6)},
                     "s_new": {k: sum(1 for p, f in rows if young(p, f - k)) / n for k in range(1, 6)}, "age_first": r["age_first"], "ever": set(ever)}
    return out


def young_star_pct(lg: str, tag: str, kind: str, rows: list[dict[str, Any]]) -> tuple[list[float], list[float]]:
    """(Star % rebuilt on peak_war, point-mass Star %) of the young MLB rows, as probabilities."""
    src = (eb.BASE / tag / lg).resolve()
    ctx = load_evaluation_context(src)
    oc = outcome_context(ctx)
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    tool_only = {int(p): t for p, t in conn.execute("SELECT player_id, tool_only_score FROM latest_ratings")}
    conn.close()
    rebuilt: list[float] = []
    point: list[float] = []
    for r in rows:
        pw = float(r["peak_war"] or 0.0)
        point.append(1.0 if pw >= 4.2 else 0.0)
        t0 = tool_only.get(int(r["player_id"]))
        if kind != "H" or oc is None or t0 is None or r["ceiling"] is None:
            rebuilt.append(point[-1])
            continue
        d = outcome_distribution(float(t0), float(r["ceiling"]), float(r["age"]), level_key(str(r["level"])), r["bucket"],
                                 float(r["stat_confidence"] or 0.0), oc.prior, oc.comp_mapping, oc.run_anchor, oc.closure)
        span = d.ceiling_war - d.floor_war
        if d.is_point_mass or span <= 0:
            rebuilt.append(1.0 if d.floor_war >= d.war_star else 0.0)
            continue
        m = (pw - d.floor_war) / (span * max(1e-9, 1.0 - d.bust_mass))
        m = max(0.02, min(0.98, m))
        rebuilt.append(dataclasses.replace(d, closure_mean=m).star_prob)
    return rebuilt, point


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = ["# Star check on the redefined check pool (guardrail, report only)\n",
           "Star = mean WAR of qualified seasons in t-2..t >= 4.2 (>= 2 qualified, qualified in t; hitters 300+ PA, pitchers 100+ IP). T(K) = first-time stars per "
           "season x sum of s_k (k = 1..K), s_k = share of first-time stars (debut observed) in the check pool k seasons before their first star season. "
           "Expected = sum of Star % of the check pool (not limited to K seasons ahead). Old pool = age <= 25 and stat confidence < .5; new pool = age <= 25 at any level "
           "(prospects + young MLB).\n"]
    for lg in LEAGUES:
        ls = lead_shares(lg, a.tag)
        src = eb.BASE / a.tag / lg
        c = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        recs = store.evaluation_records(c)
        c.close()
        out.append(f"\n## {lg} (complete seasons {ls['years'][0]}-{ls['years'][-1]})\n")
        out.append("| type | first-time stars per season | first stars with observed debut | s_k old pool, k=1..5 | s_k new pool, k=1..5 |\n|---|---|---|---|---|")
        for kind, label in (("H", "hitters"), ("P", "pitchers")):
            x = ls[kind]
            out.append(f"| {label} | {x['inflow']:.1f} | {x['n']} | " + " / ".join(f"{x['s_old'][k]:.2f}" for k in range(1, 6)) + " | "
                       + " / ".join(f"{x['s_new'][k]:.2f}" for k in range(1, 6)) + " |")
        out.append("\n| type | sub-pool | n | expected stars (sum of Star %) | T(3) old / new | T(4) old / new | T(5) old / new | ratio vs new T(3) / T(4) / T(5) |\n|---|---|---|---|---|---|---|---|")
        for kind, label in (("H", "hitters"), ("P", "starters")):
            x = ls[kind]
            sel = (lambda r: r["bucket"] not in ("SP", "RP")) if kind == "H" else (lambda r: r["bucket"] == "SP")
            pros = [r for r in recs if r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25 and sel(r)]
            ymlb = [r for r in recs if str(r["level"]) == "MLB" and (r["age"] or 99) <= 25 and r["star_pct"] is None and sel(r)
                    and int(r["player_id"]) not in x["ever"]]
            e_pro = sum((r["star_pct"] or 0) / 100.0 for r in pros)
            rebuilt, point = young_star_pct(lg, a.tag, kind, ymlb)
            e_y, e_yp = sum(rebuilt), sum(point)
            Tn = {k: x["inflow"] * sum(x["s_new"][j] for j in range(1, k + 1)) for k in KS}
            To = {k: x["inflow"] * sum(x["s_old"][j] for j in range(1, k + 1)) for k in KS}
            for name, n, e in (("prospects", len(pros), e_pro), ("young MLB", len(ymlb), e_y), ("both", len(pros) + len(ymlb), e_pro + e_y)):
                out.append(f"| {label} | {name} | {n} | {e:.2f} | " + " | ".join(f"{To[k]:.1f} / {Tn[k]:.1f}" for k in KS)
                           + " | " + " / ".join(f"{e / Tn[k]:.2f}" if Tn[k] else "n/a" for k in KS) + " |")
            out.append(f"| {label} | (young MLB, point-mass reading) | {len(ymlb)} | {e_yp:.2f} | | | | |")
            # the old check's ratio for the same build: the old pool's expected stars within H = 8, against all first-time stars x through-pool share x H
            af = x["age_first"]
            cum = 0.0
            for r in sc.pool_rows(a.tag, lg, kind):
                if kind == "P" and r["bucket"] != "SP":
                    continue
                if max(1, round(af - (r["age"] or 25))) <= sc.HORIZON:
                    cum += (r["star_pct"] or 0) / 100.0
            out.append(f"| {label} | OLD check (pool, within H = 8, vs inflow x through-pool share x 8; share {x['old_share_of_all']:.2f}) | | {cum:.2f} | needed {x['inflow'] * x['old_share_of_all'] * 8:.1f} | | | ratio {cum / (x['inflow'] * x['old_share_of_all'] * 8):.2f} |")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
