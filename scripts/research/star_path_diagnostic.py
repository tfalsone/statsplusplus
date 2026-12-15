#!/usr/bin/env python3
"""Part B: the ratings path of today's stars (report only, read-only).

Stars: ``star_check`` rule on the current evaluated copy (``--tag``): mean WAR of the qualified seasons in t-2..t >= 4.2, >= 2 qualified,
qualified in t (hitters 300+ PA, pitchers 100+ IP), t = the last complete season.

Then: the as-of copy of the scorecard (``--asof-run``: the as-of frozen league evaluated with this tree's code and the leave-one-out
development prior, so its FV and Star % are "today's model at that snapshot"; its ratings_history ends at the as-of ratings date) and
the earliest ratings_history snapshot of the current copy. Now: the current copy's latest ratings.

Cohorts of stars at the as-of date (nested): (i) in the prospect pool (non-MLB level, FV graded, stat confidence < .5, age <= 25);
(ii) non-MLB level and age <= 25; (iii) age <= 25 at any level. Per tool (hitters: contact, gap, power, eye; pitchers: stuff, movement,
control; all on the 20-80 scale): mean potential then and now, mean raise, share raised by 5+ points, share whose current tool now
reached the potential it had then; the overall potential; FV and Star % then. Control: the as-of prospect pool's non-stars, same tools.

    python3 scripts/research/star_path_diagnostic.py --tag golden-i5 --asof-run new11 --out F
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")
HIT = ("cntct", "gap", "pow", "eye")
PIT = ("stf", "mov", "ctrl")
SC_DIR = eb.BASE / "scorecard"


def mean(x: Sequence[float]) -> float:
    return sum(x) / len(x) if x else float("nan")


def ratings_at(conn: sqlite3.Connection, table: str, date: Optional[str], scale: str, cols: Sequence[str]) -> dict[int, dict[str, Optional[float]]]:
    sel = ", ".join(["player_id", "ovr", "pot"] + list(cols) + [f"pot_{c}" for c in cols])
    where = f"WHERE snapshot_date = '{date}'" if date else ""
    out: dict[int, dict[str, Optional[float]]] = {}
    for r in conn.execute(f"SELECT {sel} FROM {table} {where}"):
        d = dict(zip(["player_id", "ovr", "pot"] + list(cols) + [f"pot_{c}" for c in cols], r))
        out[int(d["player_id"])] = {k: (norm_continuous(v, scale) if k != "player_id" else v) for k, v in d.items()}
    return out


def summarize(label: str, pids: list[int], then: dict[int, Any], now: dict[int, Any], first: dict[int, Any], cols: Sequence[str]) -> list[str]:
    ok = [p for p in pids if p in then and p in now]
    if not ok:
        return [f"| {label} | 0 | | | | | |"]
    rows = []
    for c in cols:
        d = [(now[p][f"pot_{c}"] - then[p][f"pot_{c}"], then[p][f"pot_{c}"], now[p][f"pot_{c}"], then[p][c], now[p][c]) for p in ok
             if None not in (now[p][f"pot_{c}"], then[p][f"pot_{c}"], then[p][c], now[p][c])]
        if not d:
            continue
        rows.append(f"| {label} | {len(ok)} | {c} | {mean([x[1] for x in d]):.1f} -> {mean([x[2] for x in d]):.1f} | {mean([x[0] for x in d]):+.1f} | "
                    f"{sum(1 for x in d if x[0] >= 5) / len(d):.0%} | {sum(1 for x in d if x[4] >= x[1]) / len(d):.0%} |")
    okp = [p for p in ok if None not in (now[p]["pot"], then[p]["pot"])]
    if okp:
        dp = [now[p]["pot"] - then[p]["pot"] for p in okp]
        rows.append(f"| {label} | {len(okp)} | overall pot | {mean([then[p]['pot'] for p in okp]):.1f} -> {mean([now[p]['pot'] for p in okp]):.1f} | {mean(dp):+.1f} | {sum(1 for d_ in dp if d_ >= 5) / len(dp):.0%} | |")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--asof-run", default="new11")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = ["# Part B: the ratings path of today's stars\n",
           f"Now = `{a.tag}`; then = the as-of copy `{a.asof_run}` (today's model, leave-one-out prior) and the league's ratings_history. Tool ratings on the 20-80 scale. "
           "`raised 5+` = share whose potential rose by 5 or more points; `reached` = share whose current tool now is at or above the potential it had then.\n"]
    for lg in LEAGUES:
        src = (eb.BASE / a.tag / lg).resolve()
        ctx = load_evaluation_context(src)
        scale = ctx.ratings_scale
        cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
        now_c = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
        then_c = sqlite3.connect(f"file:{SC_DIR / a.asof_run / 'root' / 'data' / lg / 'league.db'}?mode=ro", uri=True)
        data, years = sc.seasons(now_c, cur_year)
        t = years[-1]
        ev_now = {int(r["player_id"]): r for r in store.evaluation_records(now_c)}
        ev_then = {int(r["player_id"]): r for r in store.evaluation_records(then_c)}
        then_date = then_c.execute("SELECT MAX(snapshot_date) FROM ratings_history").fetchone()[0]
        first_date = now_c.execute("SELECT MIN(snapshot_date) FROM ratings_history").fetchone()[0]
        now_hit = ratings_at(now_c, "latest_ratings", None, scale, HIT)
        now_pit = ratings_at(now_c, "latest_ratings", None, scale, PIT)
        then_hit = ratings_at(then_c, "ratings_history", then_date, scale, HIT)
        then_pit = ratings_at(then_c, "ratings_history", then_date, scale, PIT)
        first_hit = ratings_at(now_c, "ratings_history", first_date, scale, HIT)
        first_pit = ratings_at(now_c, "ratings_history", first_date, scale, PIT)
        out.append(f"\n## {lg}: stars of {t - 2}-{t}; ratings then {then_date} (the as-of date; the history's first snapshot is {first_date}), now the latest\n")
        for kind, cols, minq, thn, nw, fr_ in (("hitters", HIT, sc.MIN_PA, then_hit, now_hit, first_hit), ("pitchers", PIT, sc.MIN_IP, then_pit, now_pit, first_pit)):
            tbl = sc.star_table(data["H" if kind == "hitters" else "P"], years, minq)
            is_pit = kind == "pitchers"
            stars = [p for p, by in tbl.items() if by.get(t) and p in ev_now and (ev_now[p]["bucket"] in ("SP", "RP")) == is_pit]
            pool = [p for p, r in ev_then.items() if r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25
                    and (r["bucket"] in ("SP", "RP")) == is_pit]
            coh_i = [p for p in stars if p in pool]
            coh_ii = [p for p in stars if p in ev_then and ev_then[p]["level"] != "MLB" and (ev_then[p]["age"] or 99) <= 25]
            coh_iii = [p for p in stars if p in ev_then and (ev_then[p]["age"] or 99) <= 25]
            out.append(f"### {lg} {kind}: {len(stars)} stars; at the as-of date {len(coh_i)} in the prospect pool, {len(coh_ii)} non-MLB and <= 25, {len(coh_iii)} <= 25 at any level "
                       f"(of the pool's {len(pool)} players)\n")
            if not coh_iii:
                out.append("No star was 25 or younger at the as-of date.\n")
                continue
            out.append("| cohort | n | tool | potential then -> now | mean raise | raised 5+ | reached then-potential |\n|---|---|---|---|---|---|---|")
            for lab, ids in (("(i) pool prospects", coh_i), ("(ii) non-MLB, <= 25", coh_ii), ("(iii) <= 25, any level", coh_iii)):
                if ids:
                    out += summarize(lab, ids, thn, nw, fr_, cols)
            ctrl = [p for p in pool if p not in set(stars)]
            hi = [p for p in ctrl if (ev_then[p]["fv"] or 0) >= 45]
            out += summarize("control: pool non-stars", ctrl, thn, nw, fr_, cols)
            out += summarize("control: pool non-stars, FV >= 45", hi, thn, nw, fr_, cols)
            if coh_ii:
                fv = [ev_then[p]["fv_continuous"] for p in coh_ii]
                sp = [ev_then[p]["star_pct"] or 0 for p in coh_ii]
                out.append(f"\nOn today's model at the as-of snapshot, the {len(coh_ii)} non-MLB stars aged <= 25: FV mean {mean(fv):.1f} (FV >= 50: {sum(1 for p in coh_ii if (ev_then[p]['fv'] or 0) >= 50)}, "
                           f"FV 45-49: {sum(1 for p in coh_ii if 45 <= (ev_then[p]['fv'] or 0) < 50)}, FV < 45: {sum(1 for p in coh_ii if (ev_then[p]['fv'] or 0) < 45)}), Star % mean {mean(sp):.1f} "
                           f"(sum {sum(sp) / 100:.2f} expected stars from {len(coh_ii)} actual; {sum(1 for x in sp if x >= 10)} with Star % >= 10); "
                           f"ceiling then {mean([float(ev_then[p]['ceiling'] or 0) for p in coh_ii]):.0f}, composite then {mean([float(ev_then[p]['composite'] or 0) for p in coh_ii]):.0f}, "
                           f"age then {mean([float(ev_then[p]['age']) for p in coh_ii]):.1f}.")
                pool_sp = [ev_then[p]["star_pct"] or 0 for p in pool]
                out.append(f"The whole pool then: {len(pool)} players, sum of Star % {sum(pool_sp) / 100:.2f} expected stars; the pool's FV >= 50 players: {sum(1 for p in pool if (ev_then[p]['fv'] or 0) >= 50)}, "
                           f"of whom {sum(1 for p in pool if (ev_then[p]['fv'] or 0) >= 50 and p in set(stars))} are stars now.\n")
            if coh_iii:
                fv3 = [ev_then[p]["fv_continuous"] for p in coh_iii if ev_then[p]["fv_continuous"] is not None]
                out.append(f"Cohort (iii): FV then (where graded, {len(fv3)}) mean {mean(fv3):.1f}; MLB-level at the as-of date: {sum(1 for p in coh_iii if ev_then[p]['level'] == 'MLB')} of {len(coh_iii)}.\n")
        now_c.close()
        then_c.close()
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
