#!/usr/bin/env python3
"""Star shortfall decomposition (item 8 targeting, report only, read-only).

Cohort: first-time stars (definition (ii) of ``star_check_gate``) of the later history (``--now-tag`` copy) who were in the PROSPECT
sub-pool at the as-of snapshot (an as-of copy built with the current code, ``--asof-data``: FV graded, stat confidence < .5, age <= 25)
and whose first star season lies 1-5 seasons after the as-of season. At the snapshot: age, level, composite, ceiling, FV,
fv_continuous, peak_war, Star %, and the chain WAR of his POTENTIAL ratings (hitters: the ceiling score -> runs -> the as-of anchor,
saturated; starters: the as-of spine at the potential stuff / movement / control and current stamina, saturated).

  A = potential chain WAR >= 4.2 (the potentials already said star); B = below 4.2 (he had to exceed his earlier potentials).

A: the stages from the potential chain WAR to the projected path, as stored at the snapshot: distribution mean (development / closure,
bust mass), stored peak_war (the value model's peak), the path's best war_rate (development timing and aging), the path's best season
WAR (usage factor). B: potential change per tool and ceiling, snapshot -> the ``--now-tag`` copy.

    python3 scripts/research/star_shortfall.py --asof-data DIR --now-tag golden-pos-Sc --out F [--json F2]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import star_check as sc  # noqa: E402
import star_check_gate as gate  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "ppl", "emlb")
HIT_POT = ("pot_cntct", "pot_gap", "pot_pow", "pot_eye")
STAR = 4.2


def _ratings(conn: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return {int(r["player_id"]): r for r in conn.execute("SELECT * FROM latest_ratings")}


def _career(conn: sqlite3.Connection, pid: int) -> tuple[int, float]:
    pa = conn.execute("SELECT COALESCE(SUM(pa), 0) FROM mlb_batting_stats WHERE player_id=? AND split_id=1", (pid,)).fetchone()[0]
    ip = conn.execute("SELECT COALESCE(SUM(outs), 0) / 3.0 FROM mlb_pitching_stats WHERE player_id=? AND split_id=1", (pid,)).fetchone()[0]
    return int(pa or 0), float(ip or 0.0)


def league(lg: str, asof_dir: Path, now_tag: str) -> list[dict[str, Any]]:
    from statsplusplus.data.prospect_valuation import outcome_context, prospect_dist
    from statsplusplus.evaluation import pitcher_dist as pdist
    from statsplusplus.evaluation import pitcher_runs as pr
    from statsplusplus.evaluation.outcome_dist import score_to_war
    from statsplusplus.evaluation.service import pitcher_path_tables, pitcher_run_space
    now = (eb.BASE / now_tag / lg).resolve()
    asof = (asof_dir / lg).resolve()
    if not (asof / "league.db").exists():
        return []
    cn = sqlite3.connect(f"file:{now / 'league.db'}?mode=ro", uri=True)
    ca = sqlite3.connect(f"file:{asof / 'league.db'}?mode=ro", uri=True)
    cur_now = int(json.loads((now / "config" / "state.json").read_text())["year"])
    cur_asof = int(json.loads((asof / "config" / "state.json").read_text())["year"])
    data, years = sc.seasons(cn, cur_now)
    _, years_a = sc.seasons(ca, cur_asof)
    asof_season = years_a[-1]
    ctx_a = load_evaluation_context(asof)
    rs = ctx_a.run_space or {}
    octx = outcome_context(ctx_a)
    space = pitcher_run_space(ctx_a)
    tables = pitcher_path_tables(ctx_a) if space is not None else None
    ev_a = {int(r["player_id"]): r for r in store.evaluation_records(ca)}
    ev_n = {int(r["player_id"]): r for r in store.evaluation_records(cn)}
    rat_a, rat_n = _ratings(ca), _ratings(cn)
    scale = ctx_a.ratings_scale
    first = years[0]
    out: list[dict[str, Any]] = []
    for kind, minq in (("H", sc.MIN_PA), ("P", sc.MIN_IP)):
        tbl = gate.star_table(data[kind], years, minq, "ii")
        for pid, by in tbl.items():
            f = next((t for t in years if by.get(t)), None)
            if f is None or f < first + 3 or not (1 <= f - asof_season <= 5):
                continue
            e = ev_a.get(pid)
            if e is None or e["fv"] is None or (e["stat_confidence"] or 0) >= 0.5 or (e["age"] or 99) > 25:
                continue
            if (e["bucket"] in ("SP", "RP")) != (kind == "P"):
                continue
            ra, rn = rat_a.get(pid), rat_n.get(pid)
            if ra is None:
                continue
            row: dict[str, Any] = {"lg": lg, "kind": "hitters" if kind == "H" else "pitchers", "pid": pid, "name": e["name"], "bucket": e["bucket"],
                                   "age": e["age"], "level": e["level"], "composite": e["composite"], "ceiling": e["ceiling"], "fv": e["fv"],
                                   "fv_continuous": e["fv_continuous"], "peak_war": e["peak_war"], "star_pct": e["star_pct"], "first_star": f,
                                   "lead": f - asof_season, "realized": st.mean([data[kind][pid][y][0] for y in (f - 2, f - 1, f)
                                                                                 if y in data[kind][pid] and data[kind][pid][y][1] >= minq])}
            path = store.get_path(ca, pid)
            row["path_rate"] = max((y.war_rate for y in path), default=None)
            row["path_war"] = max((y.war for y in path), default=None)
            if kind == "H":
                row["pot_war"] = score_to_war(float(e["ceiling"]), e["bucket"], rs["comp_mapping"], rs["anchor"]) if e["ceiling"] is not None else None
                if octx is not None and ra["tool_only_score"] is not None:
                    pa, ip = _career(ca, pid)
                    row["dist_mean"] = prospect_dist(octx, ra["tool_only_score"], e["ceiling"], e["age"], e["level"], e["bucket"], pa, ip).mean_war
                row["pot_change"] = {k: (norm_continuous(rn[k], scale) - norm_continuous(ra[k], scale)) if rn is not None and ra[k] is not None and rn[k] is not None else None
                                     for k in HIT_POT}
            else:
                if space is None:
                    continue
                mt = space.movement_tool

                def n(v: Any) -> Optional[float]:
                    return norm_continuous(v, scale) if v is not None else None
                pot = {"stuff": n(ra["pot_stf"]), "movement": n(ra["pot_hra"] if mt == "hra" else ra["pot_mov"]), "control": n(ra["pot_ctrl"])}
                cur = {"stuff": n(ra["stf"]), "movement": n(ra["hra"] if mt == "hra" else ra["mov"]), "control": n(ra["ctrl"])}
                if any(v is None for v in (*pot.values(), *cur.values())):
                    continue
                sp = e["bucket"] == "SP"
                row["pot_war"] = pr.peak_war(space, {**pot, "pbabip": n(ra["pbabip"])}, sp, n(ra["stm"]))
                if tables is not None:
                    d = pdist.pitcher_outcome(space, pdist.table_for(tables, int(e["age"])), sp=sp, stamina=n(ra["stm"]), cur=cur, pot=pot,
                                              pbabip=n(ra["pbabip"]), bottom="shrunk")
                    row["dist_mean"] = d.mean_war
                keys = ("pot_stf", "pot_hra" if mt == "hra" else "pot_mov", "pot_ctrl")
                row["pot_change"] = {k: (n(rn[k]) - n(ra[k])) if rn is not None and n(rn[k]) is not None and n(ra[k]) is not None else None  # type: ignore[operator]
                                     for k in keys}
            en = ev_n.get(pid)
            row["ceiling_now"] = en["ceiling"] if en is not None else None
            row["cls"] = "A" if row.get("pot_war") is not None and row["pot_war"] >= STAR else "B"
            out.append(row)
    cn.close()
    ca.close()
    return out


def _m(xs: list[Optional[float]]) -> str:
    v = [x for x in xs if x is not None]
    return f"{st.mean(v):+.2f}" if v else "-"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--asof-data", required=True)
    ap.add_argument("--now-tag", default="golden-pos-Sc")
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    rows = [r for lg in LEAGUES for r in league(lg, Path(a.asof_data), a.now_tag)]
    out = [f"# Star shortfall decomposition (as-of {a.asof_data}, history {a.now_tag}; report only)\n", "Definitions in the header of `star_shortfall.py`.\n"]
    out.append("## Classification\n")
    out.append("| league | type | n | A (potential chain WAR >= 4.2) | B | majority |\n|---|---|---|---|---|---|")
    groups = [(lg, k) for lg in LEAGUES for k in ("hitters", "pitchers")] + [("vMLB + PPL", "hitters"), ("vMLB + PPL", "pitchers")]
    for lg, k in groups:
        g = [r for r in rows if r["kind"] == k and (r["lg"] == lg or (lg == "vMLB + PPL" and r["lg"] in ("vmlb", "ppl")))]
        na = sum(1 for r in g if r["cls"] == "A")
        nb = len(g) - na
        maj = "-" if not g else ("A" if na > nb else "B" if nb > na else "tie")
        out.append(f"| {lg} | {k} | {len(g)} | {na} | {nb} | {maj}{' (n < 5)' if 0 < len(g) < 5 else ''} |")
    out.append("\n## Players at the snapshot\n")
    out.append("| league | type | player | bucket | age | level | composite | ceiling (now) | FV | fv_continuous | peak_war | Star % | potential chain WAR | distribution mean | path best rate / season | first star season (lead) | realized star WAR | class |")
    out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda r: (r["lg"], r["kind"], -(r["pot_war"] or -9))):
        f = lambda v, p=2: "-" if v is None else f"{v:.{p}f}"  # noqa: E731
        out.append(f"| {r['lg']} | {r['kind']} | {r['name']} | {r['bucket']} | {r['age']} | {r['level']} | {f(r['composite'], 0)} | {f(r['ceiling'], 0)} ({f(r['ceiling_now'], 0)}) | "
                   f"{r['fv']} | {f(r['fv_continuous'], 1)} | {f(r['peak_war'])} | {f(r['star_pct'], 1)} | {f(r.get('pot_war'))} | {f(r.get('dist_mean'))} | "
                   f"{f(r['path_rate'])} / {f(r['path_war'])} | {r['first_star']} ({r['lead']}) | {f(r['realized'])} | {r['cls']} |")
    out.append("\n## A: stages from the potential chain WAR (means; each stage minus the one before)\n")
    out.append("| group | n | potential chain WAR | -> distribution mean | -> stored peak_war | -> path best war_rate | -> path best season WAR | realized star WAR |\n|---|---|---|---|---|---|---|---|")
    for lg, k in groups:
        g = [r for r in rows if r["cls"] == "A" and r["kind"] == k and (r["lg"] == lg or (lg == "vMLB + PPL" and r["lg"] in ("vmlb", "ppl")))]
        if not g:
            continue

        def d(a_: str, b_: str) -> str:
            return _m([(r.get(b_) - r.get(a_)) if r.get(a_) is not None and r.get(b_) is not None else None for r in g])
        out.append(f"| {lg} {k} | {len(g)} | {_m([r.get('pot_war') for r in g])} | {d('pot_war', 'dist_mean')} | {d('dist_mean', 'peak_war')} | "
                   f"{d('peak_war', 'path_rate')} | {d('path_rate', 'path_war')} | {_m([r['realized'] for r in g])} |")
    out.append("\n## B: potential change, snapshot -> now (20-80 points; means)\n")
    out.append("| group | n | per tool | ceiling |\n|---|---|---|---|")
    for lg, k in groups:
        g = [r for r in rows if r["cls"] == "B" and r["kind"] == k and (r["lg"] == lg or (lg == "vMLB + PPL" and r["lg"] in ("vmlb", "ppl")))]
        if not g:
            continue
        keys = sorted({kk for r in g for kk in r["pot_change"]})
        tools = ", ".join(f"{kk} {_m([r['pot_change'].get(kk) for r in g])}" for kk in keys)
        ceil = _m([(r["ceiling_now"] - r["ceiling"]) if r["ceiling_now"] is not None and r["ceiling"] is not None else None for r in g])
        out.append(f"| {lg} {k} | {len(g)} | {tools} | {ceil} |")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1, default=str))
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
