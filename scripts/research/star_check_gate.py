#!/usr/bin/env python3
"""Item 7 star check, corrected gate definitions (report only; a guardrail, never a fit target; read-only).

Extends ``star_check_pool.py``. Star definitions (a season is QUALIFIED at 300+ PA hitters / 100+ IP pitchers, in a complete season):

* (i)   single season: qualified in t and WAR_t >= 4.2.
* (ii)  3-season mean (the item 7 rule since the start): qualified in t, >= 2 qualified seasons in t-2..t, mean WAR of the qualified ones >= 4.2.
* (iii) 2 of 3: qualified in t and >= 2 qualified seasons in t-2..t with WAR >= 4.2.

First-time star season f = the first season the definition holds. Counted only from the history's 4th season on (the first three are burn-in).
Censoring filter ("filtered"): a first-time star counts only if at least three history seasons before f were seasons he was not a star in
(a season with a line and no star status) or seasons before his debut; a veteran of an unobserved past needs three observed non-star seasons.

Check pool = prospect pool (stat confidence < .5, FV graded, age <= 25) + young MLB (MLB level, age <= 25, no stored Star %, not a star of the
history under the definition). Star % of a young MLB hitter: his outcome distribution rebuilt from the stored inputs with the mean pinned to
``peak_war``. Young MLB starter: the pitcher outcome distribution of his current / potential ratings on the league's spine and path tables, shifted so
its mean equals ``peak_war``. T(K) = first-time stars per season x sum_{k<=K} s_k (s_k from the check pool, age <= 25 at the start of f-k).
Horizon-matched expected: the Star % of the pool members whose lead (median age at first star of the definition - age, at least 1) is <= K.

    python3 scripts/research/star_check_gate.py --tag golden-i5 --out F
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.prospect_valuation import level_key, outcome_context  # noqa: E402
from statsplusplus.evaluation.outcome_dist import outcome_distribution  # noqa: E402
from statsplusplus.evaluation.player_value import stat_confidence  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")
KS = (3, 4, 5)
STAR = 4.2
DEFS = ("i", "ii", "iii")
DEF_LABEL = {"i": "(i) single season", "ii": "(ii) 3-season mean", "iii": "(iii) 2 of 3"}


def star_table(data: dict[int, dict[int, tuple[float, float]]], years: list[int], minq: float, rule: str) -> dict[int, dict[int, bool]]:
    out: dict[int, dict[int, bool]] = {}
    ys = set(years)
    for pid, lines in data.items():
        for t in years:
            if t not in lines or lines[t][1] < minq:
                continue
            win = [lines[y][0] for y in (t - 2, t - 1, t) if y in ys and y in lines and lines[y][1] >= minq]
            if rule == "i":
                ok = lines[t][0] >= STAR
            elif rule == "ii":
                ok = len(win) >= 2 and st.mean(win) >= STAR
            else:
                ok = sum(1 for w in win if w >= STAR) >= 2
            out.setdefault(pid, {})[t] = ok
    return out


def _p_star(points: list[tuple[float, float]], sd: float) -> float:
    """P(peak >= STAR) of weighted points, each widened by an independent normal term N(0, sd) (sd = 0: the step)."""
    if sd <= 0:
        return sum(w for w, v in points if v >= STAR)
    return sum(w * 0.5 * (1.0 + math.erf((v - STAR) / (sd * math.sqrt(2.0)))) for w, v in points)


def pitcher_dist_star(ctx: Any, conn: sqlite3.Connection, rows: list[dict[str, Any]], sd: float = 0.0) -> dict[int, float]:
    """Star % of young MLB starters: the pitcher outcome distribution shifted so its mean equals peak_war; ``sd`` adds an
    independent normal residual at peak (research only)."""
    from statsplusplus.evaluation import pitcher_dist as pdist
    from statsplusplus.evaluation.service import pitcher_path_tables, pitcher_run_space
    space = pitcher_run_space(ctx)
    if space is None:
        return {}
    tables = pitcher_path_tables(ctx)
    mt = space.movement_tool
    lr = {int(r["player_id"]): r for r in conn.execute("SELECT * FROM latest_ratings")}
    out: dict[int, float] = {}
    for r in rows:
        q = lr.get(int(r["player_id"]))
        pw = float(r["peak_war"] or 0.0)
        if q is None:
            out[int(r["player_id"])] = _p_star([(1.0, pw)], sd)        # no ratings: centred on peak_war
            continue

        def n(v: Any) -> Any:
            return norm_continuous(v, ctx.ratings_scale) if v is not None else None
        cur = {"stuff": n(q["stf"]), "movement": n(q["hra"] if mt == "hra" else q["mov"]), "control": n(q["ctrl"])}
        pot = {"stuff": n(q["pot_stf"]), "movement": n(q["pot_hra"] if mt == "hra" else q["pot_mov"]), "control": n(q["pot_ctrl"])}
        if any(v is None for v in (*cur.values(), *pot.values())):
            out[int(r["player_id"])] = _p_star([(1.0, pw)], sd)        # a spine rating missing: centred on peak_war
            continue
        d = pdist.pitcher_outcome(space, pdist.table_for(tables, int(r["age"])), sp=True, stamina=n(q["stm"]), cur=cur, pot=pot,
                                  pbabip=n(q["pbabip"]), bottom="shrunk")
        shift = float(r["peak_war"] or 0.0) - d.mean_war
        out[int(r["player_id"])] = _p_star([(w, v + shift) for w, v in zip(d.weights, d.values)], sd)
    return out


def hitter_dist_star(ctx: Any, conn: sqlite3.Connection, rows: list[dict[str, Any]], sd: float = 0.0) -> dict[int, float]:
    oc = outcome_context(ctx)
    tool_only = {int(p): t for p, t in conn.execute("SELECT player_id, tool_only_score FROM latest_ratings")}
    out: dict[int, float] = {}
    for r in rows:
        pw = float(r["peak_war"] or 0.0)
        t0 = tool_only.get(int(r["player_id"]))
        if oc is None or t0 is None or r["ceiling"] is None:
            out[int(r["player_id"])] = _p_star([(1.0, pw)], sd)
            continue
        d = outcome_distribution(float(t0), float(r["ceiling"]), float(r["age"]), level_key(str(r["level"])), r["bucket"],
                                 float(r["stat_confidence"] or 0.0), oc.prior, oc.comp_mapping, oc.run_anchor, oc.closure)
        span = d.ceiling_war - d.floor_war
        if d.is_point_mass or span <= 0:
            # no development gap: a point mass at peak_war (was: at the tool-only floor, which ignored the stat-blended peak)
            out[int(r["player_id"])] = _p_star([(1.0, pw)], sd)
            continue
        m = max(0.02, min(0.98, (pw - d.floor_war) / (span * max(1e-9, 1.0 - d.bust_mass))))
        pts = dataclasses.replace(d, closure_mean=m).points(200)
        # the clamped Beta mean misses peak_war when peak_war lies outside the floor..ceiling span: shift onto peak_war
        shift = pw - sum(w * v for w, v in pts)
        out[int(r["player_id"])] = _p_star([(w, v + shift) for w, v in pts], sd)
    return out


def _split(lg: str, label: str, inflow: float, rows: list[tuple[int, int]], pros: list[dict[str, Any]], ymlb_k: list[dict[str, Any]],
           sp_pro: dict[int, float], sp_y0: dict[int, float], sp_yr: dict[int, float] | None, af: float, T: dict[int, float],
           age_now: dict[int, int], cur_year: int, pa: dict[int, dict[int, float]], ip: dict[int, dict[int, float]]) -> dict[str, Any]:
    """Definition (ii), no filter, horizon-matched: the prospect and young-MLB sub-pools against T(K) and against their own
    share-adjusted targets. A first-time star sat in the PROSPECT sub-pool at f-k when he was 25 or younger and the stat confidence of
    his career before f-k was below .5 (the prospect pool's rule); in the young-MLB sub-pool when 25 or younger and not in the prospect
    sub-pool. T_sub(K) = first-time stars per season x sum_{k<=K} s_k(sub)."""
    n = max(1, len(rows))

    def in_pros(p: int, s0: int) -> bool:
        cpa = sum(v for y, v in pa.get(p, {}).items() if y < s0)
        cip = sum(v for y, v in ip.get(p, {}).items() if y < s0)
        return age_now[p] - (cur_year - s0) <= 25 and stat_confidence(int(cpa), float(cip)) < 0.5

    def young(p: int, s0: int) -> bool:
        return age_now[p] - (cur_year - s0) <= 25
    s_pro = {k: sum(1 for p, f in rows if in_pros(p, f - k)) / n for k in range(1, 6)}
    s_yng = {k: sum(1 for p, f in rows if young(p, f - k) and not in_pros(p, f - k)) / n for k in range(1, 6)}
    t_pro = {k: inflow * sum(s_pro[j] for j in range(1, k + 1)) for k in KS}
    t_yng = {k: inflow * sum(s_yng[j] for j in range(1, k + 1)) for k in KS}

    def hm(pool: list[dict[str, Any]], sp: dict[int, float], k: int) -> float:
        return sum(sp.get(int(r["player_id"]), 0.0) for r in pool if max(1, round(af - (r["age"] or 25))) <= k)
    res: dict[str, Any] = {"lg": lg, "type": label, "af": af, "T": T, "T_pro": t_pro, "T_yng": t_yng, "s_pro": s_pro, "s_yng": s_yng,
                           "pros": {k: hm(pros, sp_pro, k) for k in KS}, "ymlb": {k: hm(ymlb_k, sp_y0, k) for k in KS}}
    if sp_yr is not None:
        res["ymlb_r"] = {k: hm(ymlb_k, sp_yr, k) for k in KS}
    return res


def league(lg: str, tag: str, out: list[str], summary: list[str], rsd: dict[str, float] | None = None,
           split_rows: list[dict[str, Any]] | None = None) -> None:
    split_rows = split_rows if split_rows is not None else []
    src = (eb.BASE / tag / lg).resolve()
    cur_year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ctx = load_evaluation_context(src)
    data, years = sc.seasons(conn, cur_year)
    age_now = {int(r[0]): int(r[1]) for r in conn.execute("SELECT player_id, age FROM players WHERE age IS NOT NULL")}
    recs = store.evaluation_records(conn)
    first = years[0]
    count_years = [t for t in years if t >= first + 3]
    out.append(f"\n## {lg}\n")
    out.append(f"Stats history: complete seasons {years[0]}-{years[-1]} ({len(years)}); burn-in {years[0]}-{years[2]}; counted seasons {count_years[0]}-{count_years[-1]} ({len(count_years)}).\n")
    for kind, minq, label in (("H", sc.MIN_PA, "hitters"), ("P", sc.MIN_IP, "starters")):
        sel: Callable[[dict[str, Any]], bool] = (lambda r: r["bucket"] not in ("SP", "RP")) if kind == "H" else (lambda r: r["bucket"] == "SP")
        pros = [r for r in recs if r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25 and sel(r)]
        ymlb = [r for r in recs if str(r["level"]) == "MLB" and (r["age"] or 99) <= 25 and r["star_pct"] is None and sel(r)]
        sp_pro = {int(r["player_id"]): (r["star_pct"] or 0) / 100.0 for r in pros}
        sd = float((rsd or {}).get("H" if kind == "H" else "SP", 0.0))
        fdist = hitter_dist_star if kind == "H" else pitcher_dist_star
        sp_y = fdist(ctx, conn, ymlb, sd)
        sp_y0 = sp_y if sd <= 0 else fdist(ctx, conn, ymlb, 0.0)
        sp_y_old = {int(r["player_id"]): (1.0 if float(r["peak_war"] or 0) >= STAR else 0.0) for r in ymlb}
        lines = data[kind]
        pa = {p: {y: v[1] for y, v in ys.items()} for p, ys in data["H"].items()}
        ip = {p: {y: v[1] for y, v in ys.items()} for p, ys in data["P"].items()}
        out.append(f"### {lg} {label}\n")
        out.append(f"Young MLB starters / hitters scored: {len(ymlb)} (distribution method: {sum(1 for r in ymlb if int(r['player_id']) in sp_y)}; 0/1 step on peak_war >= 4.2 for the old reading).\n")
        out.append("| definition | filter | first-time stars / season | dropped by filter | s_k (k=1..5) | T(3) / T(4) / T(5) | expected: prospects / young MLB / both | ratio vs T(3) / T(4) / T(5) | horizon-matched ratio vs T(3) / T(4) / T(5) |\n|---|---|---|---|---|---|---|---|---|")
        for rule in DEFS:
            tbl = star_table(lines, years, minq, rule)
            ever: dict[int, int] = {}
            for p, by in tbl.items():
                for t in years:
                    if by.get(t):
                        ever.setdefault(p, t)
            # noise stars: a single qualified season at >= 4.2 that never becomes a star under this rule
            for filt in ("none", "filtered"):
                firsts = [p for p, f in ever.items() if f in count_years]
                dropped = 0
                if filt == "filtered":
                    keep = []
                    for p in firsts:
                        f = ever[p]
                        seen = sorted(set(pa.get(p, {})) | set(ip.get(p, {})))
                        debut = next((y for y in seen if pa.get(p, {}).get(y, 0) > 0 or ip.get(p, {}).get(y, 0) > 0), None)
                        prior = sum(1 for y in years if y < f and ((debut is None or y < debut) or (y in lines[p] and not tbl.get(p, {}).get(y, False))))
                        if prior >= 3:
                            keep.append(p)
                    dropped = len(firsts) - len(keep)
                    firsts = keep
                inflow = len(firsts) / len(count_years)
                rows = []
                for p in firsts:
                    if p not in age_now:
                        continue
                    seen = sorted(set(pa.get(p, {})) | set(ip.get(p, {})))
                    debut = next((y for y in seen if pa.get(p, {}).get(y, 0) > 0 or ip.get(p, {}).get(y, 0) > 0), None)
                    if debut is None or debut <= first:
                        continue
                    rows.append((p, ever[p]))
                n = max(1, len(rows))
                s_k = {k: sum(1 for p, f in rows if age_now[p] - (cur_year - (f - k)) <= 25) / n for k in range(1, 6)}
                T = {k: inflow * sum(s_k[j] for j in range(1, k + 1)) for k in KS}
                af = st.median([age_now[p] - (cur_year - f) for p, f in rows]) if rows else 26.0
                ymlb_k = [r for r in ymlb if int(r["player_id"]) not in ever and int(r["player_id"]) in sp_y]
                e_pro = sum(sp_pro.values())
                e_y = sum(sp_y[int(r["player_id"])] for r in ymlb_k)
                ratios = " / ".join(f"{(e_pro + e_y) / T[k]:.2f}" if T[k] else "n/a" for k in KS)
                hm = []
                for k in KS:
                    e = sum(sp_pro[int(r["player_id"])] for r in pros if max(1, round(af - (r["age"] or 25))) <= k)
                    e += sum(sp_y[int(r["player_id"])] for r in ymlb_k if max(1, round(af - (r["age"] or 25))) <= k)
                    hm.append(f"{e / T[k]:.2f}" if T[k] else "n/a")
                if rule == "ii" and filt == "none":
                    split_rows.append(_split(lg, label, inflow, rows, pros, ymlb_k, sp_pro, sp_y0, sp_y if sd > 0 else None, af, T,
                                             age_now, cur_year, pa, ip))
                tag_ = f"{DEF_LABEL[rule]}" + (" [9ccff25 definition, 0/1 starters]" if rule == "ii" and filt == "none" else "")
                out.append(f"| {tag_} | {filt} | {inflow:.1f} | {dropped} | " + " / ".join(f"{s_k[k]:.2f}" for k in range(1, 6)) + " | "
                           + " / ".join(f"{T[k]:.1f}" for k in KS) + f" | {e_pro:.2f} / {e_y:.2f} / {e_pro + e_y:.2f} | {ratios} | {' / '.join(hm)} |")
                summary.append(f"| {lg} | {label} | {DEF_LABEL[rule]} | {filt} | {inflow:.1f} | {' / '.join(f'{T[k]:.1f}' for k in KS)} | {e_pro + e_y:.2f} | {ratios} | {' / '.join(hm)} |")
        # noise stars: single-season >= 4.2 players who never reach (ii) / (iii)
        t1, t2, t3 = (star_table(lines, years, minq, r) for r in DEFS)
        singles = {p for p, by in t1.items() if any(by.get(t) for t in count_years)}
        e2 = {p for p, by in t2.items() if any(by.get(t) for t in years)}
        e3 = {p for p, by in t3.items() if any(by.get(t) for t in years)}
        out.append(f"\nSingle-season stars in the counted seasons: {len(singles)}; never a star under (ii): {len(singles - e2)} ({len(singles - e2) / max(1, len(singles)):.0%}); never under (iii): {len(singles - e3)} ({len(singles - e3) / max(1, len(singles)):.0%}).")
        if kind == "P":
            out.append("Young MLB starters, expected stars: old 0/1 step on peak_war: " + f"{sum(sp_y_old.values()):.2f}" + "; distribution method: " + f"{sum(sp_y.values()):.2f}" + " (before any removal of players who are already stars).")
        out.append("")
    conn.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-i5")
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default=None, help="write the sub-pool split as JSON")
    ap.add_argument("--residual-json", default=None, help="{league: {H: sd, SP: sd}}: an independent normal residual at peak for young MLB players (research)")
    a = ap.parse_args()
    out = ["# Star check, corrected gate definitions (guardrail, report only)\n", "Definitions in the header of `star_check_gate.py`.\n"]
    summary: list[str] = []
    rsd = json.loads(Path(a.residual_json).read_text()) if a.residual_json else {}
    if rsd:
        out.append("Young MLB players carry an independent normal residual at peak (sd per league and type): "
                   + "; ".join(f"{lg} " + ", ".join(f"{k} {v:.2f}" for k, v in d.items()) for lg, d in rsd.items()) + ".\n")
    split: list[dict[str, Any]] = []
    for lg in LEAGUES:
        league(lg, a.tag, out, summary, rsd.get(lg), split)
    out.append("\n## Split by sub-pool: definition (ii), no filter, horizon-matched expected stars against T(3) / T(4) / T(5)\n")
    out.append("T_sub = first-time stars per season x the share of them that sat in that sub-pool k seasons before (see `_split`).\n")
    out.append("| league | type | sub-pool | expected (K = 3 / 4 / 5) | ratio vs T(K) | share-adjusted target T_sub(K) | ratio vs T_sub(K) | s_k sub-pool, k = 1..5 |")
    out.append("|---|---|---|---|---|---|---|---|")
    for r in split:
        for key, lab, tkey, skey in (("pros", "prospects", "T_pro", "s_pro"), ("ymlb", "young MLB", "T_yng", "s_yng"),
                                     ("ymlb_r", "young MLB + residual", "T_yng", "s_yng")):
            if key not in r:
                continue
            e, t_all, t_sub = r[key], r["T"], r[tkey]
            out.append(f"| {r['lg']} | {r['type']} | {lab} | " + " / ".join(f"{e[k]:.2f}" for k in KS) + " | "
                       + " / ".join(f"{e[k] / t_all[k]:.2f}" if t_all[k] else "n/a" for k in KS) + " | "
                       + " / ".join(f"{t_sub[k]:.1f}" for k in KS) + " | " + " / ".join(f"{e[k] / t_sub[k]:.2f}" if t_sub[k] else "n/a" for k in KS)
                       + " | " + " / ".join(f"{r[skey][k]:.2f}" for k in range(1, 6)) + " |")
    if a.json:
        Path(a.json).write_text(json.dumps(split, indent=1, default=str))
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
