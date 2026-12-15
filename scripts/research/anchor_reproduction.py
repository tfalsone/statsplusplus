#!/usr/bin/env python3
"""Anchor-to-tool_war reproduction (finalization Phase 4; report only).

For each league's anchor season (the latest complete season at calibrate time, state year - 1) and the anchor population
(hitters with 300+ PA, as ``calibrate._calibrate_run_space`` fits its runs -> WAR anchor), every stage of the hitter
chain per player, as means and per 600 PA, beside the realized WAR:

    facet runs (bat / baserunning / fielding / positional, observed facets blended as the engine does)
      -> run total -> runs_to_war (the anchor) -> saturate_war -> composite (stored)
      -> composite_to_runs -> runs_to_war -> saturate_war   (the round trip)
      -> tool_war (stored: the league's COMPOSITE_TO_WAR table at the composite) -> peak_war (stored: 70 % tool + <= 30 % record)

The facets are captured from the real engine run on a scratch copy (``compute_composite_hitter`` is wrapped; nothing else
changes), so the numbers are what the engine computed, not a re-implementation. Also: the regression population of the
COMPOSITE_TO_WAR table (AB >= 300, the last three seasons, MLB level) against the table's own prediction, the mapping
flags (positional centre mode), and, for pitchers, the spine's tool WAR against realized WAR in the fitting season.

    python3 scripts/research/anchor_reproduction.py --tag golden-u2 [--out F]        # data/baselines/<tag>/<league>
    python3 scripts/research/anchor_reproduction.py --root scorecard/new8/root/data --out F   # an as-of scorecard copy
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402  (this tree's src first on sys.path)
from statsplusplus.data import evaluation_store as store  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")
HITTER_BUCKETS = ("C", "SS", "2B", "3B", "CF", "COF", "1B")


def _scratch(src: Path, name: str, lg: str) -> Path:
    dst = (eb.BASE / f"repro-{name}" / lg).resolve()
    if eb.BASE.resolve() not in dst.parents:
        sys.exit(f"refusing {dst}")
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "config").mkdir(parents=True)
    for f in (src / "config").iterdir():
        if f.is_file():
            shutil.copy2(f, dst / "config" / f.name)
    s = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    d = sqlite3.connect(dst / "league.db")
    s.backup(d)
    d.close()
    s.close()
    return dst


def capture(scratch: Path) -> dict[int, dict[str, Any]]:
    """Run the engine on the scratch copy; per player the last composite call's facet runs."""
    import contextlib
    import io
    from statsplusplus.data import evaluation_engine as ee
    from statsplusplus.evaluation import facet_runs as fr
    from statsplusplus.evaluation.composite import project_woba_hitter
    real = ee.compute_composite_hitter
    got: dict[int, dict[str, Any]] = {}

    def wrapped(tools, weights, defense, def_weights, transforms=None, run_space=None, bucket=None,   # type: ignore[no-untyped-def]
                positional_models=None, observed=None):
        res = real(tools, weights, defense, def_weights, transforms, run_space=run_space, bucket=bucket,
                   positional_models=positional_models, observed=observed)
        pid = sys._getframe(1).f_locals.get("player_id")
        if pid is not None and run_space and bucket and run_space.get("tool_woba_fit") and run_space.get("comp_mapping"):
            proj = project_woba_hitter(tools, run_space)
            if proj is not None:
                lg_w, sc = run_space.get("lg_woba", 0.320), run_space.get("woba_scale", 1.28)
                rpw = run_space.get("anchor", {}).get("runs_per_win", 9.5)
                bat0 = fr.bat_runs(proj, lg_w, sc, 600.0)
                br0 = fr.baserunning_runs(tools, run_space.get("br_curve"))
                fld0 = fr.fielding_runs(defense or {}, bucket, run_space.get("def_curve"), positional_models)
                pos = fr.positional_adj_runs(bucket, rpw)
                bat, br, fld = bat0, br0, fld0
                if observed:
                    if observed.get("bat_runs") is not None and observed.get("bat_pa", 0) > 0:
                        c = fr.facet_stat_confidence("bat", observed["bat_pa"]); bat = (1 - c) * bat0 + c * observed["bat_runs"]
                    if observed.get("br_runs") is not None and observed.get("br_pa", 0) > 0:
                        c = fr.facet_stat_confidence("baserunning", observed["br_pa"]); br = (1 - c) * br0 + c * observed["br_runs"]
                    if observed.get("fld_runs") is not None and observed.get("fld_ip", 0) > 0:
                        c = fr.facet_stat_confidence("fielding", observed["fld_ip"]); fld = (1 - c) * fld0 + c * observed["fld_runs"]
                rec = {"bat": bat, "br": br, "fld": fld, "pos": pos, "total": bat + br + fld + pos, "bat_tool": bat0,
                       "br_tool": br0, "fld_tool": fld0, "total_tool": bat0 + br0 + fld0 + pos, "composite_call": int(res),
                       "observed": bool(observed)}
                prev = got.get(int(pid))
                if prev is None or observed or not prev["observed"]:
                    got[int(pid)] = rec
        return res

    ee.compute_composite_hitter = wrapped
    try:
        with eb._pinned_league(scratch):
            with contextlib.redirect_stdout(io.StringIO()):
                ee.run(league_dir=scratch)
    finally:
        ee.compute_composite_hitter = real
    return got


def _mean(x: list[float]) -> float:
    return sum(x) / len(x) if x else float("nan")


def hitters(lg: str, src: Path, scratch: Path, out: list[str]) -> None:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import facet_runs as fr
    ctx = load_evaluation_context(src)
    rs = ctx.run_space or {}
    anchor, mapping = rs.get("anchor") or {}, rs.get("comp_mapping") or {}
    year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    ay = year - 1
    got = capture(scratch)
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ev = {int(r["player_id"]): r for r in store.evaluation_records(conn)}
    war: dict[int, tuple[float, float]] = {}
    for pid, w, pa in conn.execute("SELECT player_id, SUM(war), SUM(pa) FROM mlb_batting_stats WHERE split_id = 1 AND year = ? GROUP BY player_id", (ay,)):
        war[int(pid)] = (float(w or 0), float(pa or 0))
    pit = {int(r[0]) for r in conn.execute("SELECT player_id FROM mlb_pitching_stats WHERE split_id = 1 AND year = ? AND ip >= 20", (ay,))}
    rows = []
    for pid, (w, pa) in war.items():
        e, g = ev.get(pid), got.get(pid)
        if pa < 300 or e is None or g is None or pid in pit or e["bucket"] not in HITTER_BUCKETS:
            continue
        w3 = fr.runs_to_war(g["total"], anchor)
        w4 = fr.saturate_war(w3, anchor)
        rt_runs = fr.composite_to_runs(float(e["composite"]), mapping, e["bucket"])
        w6 = fr.runs_to_war_saturated(rt_runs, anchor)
        rows.append({"pid": pid, "pa": pa, "war": w, "g": g, "w3": w3, "w4": w4, "comp": float(e["composite"]), "rt_runs": rt_runs,
                     "w6": w6, "tool": float(e["tool_war"] or 0), "peak": float(e["peak_war"] or 0), "stat": e["stat_war"],
                     "bucket": e["bucket"], "w3_tool_only": fr.runs_to_war(g["total_tool"], anchor)})
    n = len(rows)
    mpa = _mean([r["pa"] for r in rows])
    k = 600.0 / mpa
    out.append(f"\n## {lg} hitters: anchor season {ay}, {n} hitters with PA >= 300, mean PA {mpa:.0f} (x{k:.3f} converts to per 600 PA)\n")
    out.append(f"Anchor: runs_per_win {anchor.get('runs_per_win')}, replacement_runs {anchor.get('replacement_runs')}, sat_bot / mid / top "
               f"{anchor.get('sat_bot')} / {anchor.get('sat_mid')} / {anchor.get('sat_top')}; composite mapping: global_center_mode "
               f"{mapping.get('global_center_mode')}, pts_per_war {mapping.get('pts_per_war')}, global_center {mapping.get('global_center')}, "
               f"target_center {mapping.get('target_center')}.\n")
    m = lambda key: _mean([r[key] for r in rows])  # noqa: E731
    mg = lambda key: _mean([r["g"][key] for r in rows])  # noqa: E731
    out.append("| stage | mean | per 600 PA | step from the previous WAR stage |")
    out.append("|---|---|---|---|")
    out.append(f"| facet runs: bat / baserunning / fielding / positional (per 600 PA runs) | {mg('bat'):+.2f} / {mg('br'):+.2f} / {mg('fld'):+.2f} / {mg('pos'):+.2f} | | |")
    out.append(f"| run total (tools blended with observed facets) | {mg('total'):+.2f} runs | | |")
    out.append(f"| run total, tools only | {mg('total_tool'):+.2f} runs | | |")
    stages = [("runs_to_war(run total): the anchor", "w3"), ("saturate_war(...)", "w4"),
              ("composite -> composite_to_runs -> runs_to_war -> saturate (round trip)", "w6"),
              ("tool_war (stored: COMPOSITE_TO_WAR table at the composite)", "tool"), ("peak_war (stored)", "peak")]
    out.append(f"| realized WAR (anchor season) | {m('war'):.2f} | {m('war') * k:.2f} | |")
    prev = m("war")
    for label, key in stages:
        v = m(key)
        out.append(f"| {label} | {v:.2f} | {v * k:.2f} | {v - prev:+.2f} |")
        prev = v
    out.append(f"| composite (stored; 20-80, integer) | {m('comp'):.1f} | | |")
    out.append(f"\nRound trip: mean composite -> runs {m('rt_runs'):+.2f} against the run total {mg('total'):+.2f} (difference {m('rt_runs') - mg('total'):+.2f} runs); "
               f"saturated WAR {m('w6'):.2f} against {m('w4'):.2f} before the round trip. Saturation bend: {m('w4') - m('w3'):+.2f} WAR. "
               f"Tools-only run total in WAR: {m('w3_tool_only'):.2f}.\n")
    by = {}
    for r in rows:
        by.setdefault(r["bucket"], []).append(r)
    out.append("By bucket (mean WAR; the table is per bucket): realized / anchor total / tool_war / gap tool - realized\n")
    out.append("| bucket | n | realized | runs_to_war | tool_war | tool - realized | positional adj (runs) |")
    out.append("|---|---|---|---|---|---|---|")
    for b, rr in sorted(by.items()):
        if len(rr) >= 8:
            out.append(f"| {b} | {len(rr)} | {_mean([r['war'] for r in rr]):.2f} | {_mean([r['w3'] for r in rr]):.2f} | "
                       f"{_mean([r['tool'] for r in rr]):.2f} | {_mean([r['tool'] for r in rr]) - _mean([r['war'] for r in rr]):+.2f} | "
                       f"{_mean([r['g']['pos'] for r in rr]):+.2f} |")
    # the COMPOSITE_TO_WAR regression population against the table's own prediction
    yr_lo = year - 3 - 1
    pop = conn.execute(
        "SELECT p.player_id, bs.year, bs.war FROM players p JOIN mlb_batting_stats bs ON bs.player_id = p.player_id "
        "WHERE p.level IN ('1', 1) AND bs.split_id = 1 AND bs.year > ? AND bs.year <= ? AND bs.ab >= 300", (yr_lo, year - 1)).fetchall()
    from statsplusplus.evaluation.war import peak_war_from_score
    ws, ts = [], []
    for pid, _y, w in pop:
        e = ev.get(int(pid))
        if e is not None and e["bucket"] in HITTER_BUCKETS:
            ws.append(float(w or 0))
            ts.append(peak_war_from_score(float(e["composite"]), e["bucket"], ctx.weights))
    out.append(f"\nCOMPOSITE_TO_WAR regression population (AB >= 300, seasons {yr_lo + 1}-{year - 1}, MLB level now): {len(ws)} player-seasons, mean WAR "
               f"{_mean(ws):.2f}, mean table(stored composite) {_mean(ts):.2f} (gap {_mean(ts) - _mean(ws):+.2f}).\n")
    conn.close()


def pitchers(lg: str, src: Path, out: list[str]) -> None:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    ctx = load_evaluation_context(src)
    ipm = ((ctx.tool_weights or {}).get("pitcher_run_space") or {}).get("ip") or {}
    year = int(json.loads((src / "config" / "state.json").read_text())["year"])
    ay = year - 1
    conn = sqlite3.connect(f"file:{src / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    ev = {int(r["player_id"]): r for r in store.evaluation_records(conn) if r["bucket"] in ("SP", "RP")}
    out.append(f"\n## {lg} pitchers: fitting season {ay} (SP: GS >= 10, RP: IP >= 20 by the stored bucket)\n")
    out.append("| role | n | realized WAR (war / ra9war blend) | spine tool_war | peak_war | tool - realized | realized WAR per 9 | spine WAR per 9 (tool_war / mean IP x 9) | mean IP realized | role mean IP |")
    out.append("|---|---|---|---|---|---|---|---|---|---|")
    for role in ("SP", "RP"):
        rows = []
        for pid, w, ip, gs in conn.execute(
                "SELECT player_id, SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(outs) / 3.0, SUM(gs) FROM mlb_pitching_stats "
                "WHERE split_id = 1 AND year = ? GROUP BY player_id", (ay,)):
            e = ev.get(int(pid))
            if e is None or e["bucket"] != role or float(ip or 0) <= 0:
                continue
            if (role == "SP" and (gs or 0) < 10) or (role == "RP" and float(ip) < 20):
                continue
            rows.append((float(w or 0), float(ip), float(e["tool_war"] or 0), float(e["peak_war"] or 0)))
        if len(rows) < 15:
            continue
        mip = float((ipm.get(role) or {}).get("mean_ip") or _mean([r[1] for r in rows]))
        rw, tw, pk = _mean([r[0] for r in rows]), _mean([r[2] for r in rows]), _mean([r[3] for r in rows])
        r9 = sum(r[0] for r in rows) / sum(r[1] for r in rows) * 9
        out.append(f"| {role} | {len(rows)} | {rw:.2f} | {tw:.2f} | {pk:.2f} | {tw - rw:+.2f} | {r9:.2f} | {tw / mip * 9:.2f} | "
                   f"{_mean([r[1] for r in rows]):.0f} | {mip:.0f} |")
    conn.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag")
    ap.add_argument("--root", help="directory holding the league dirs (e.g. data/baselines/scorecard/new8/root/data)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--leagues", nargs="+", default=list(LEAGUES))
    ap.add_argument("--no-pitchers", action="store_true")
    a = ap.parse_args()
    base = (eb.BASE / a.tag) if a.tag else Path(a.root)
    name = a.tag or Path(a.root).parent.parent.name
    out = [f"# Anchor-to-tool_war reproduction ({name})\n"]
    for lg in a.leagues:
        src = (base / lg).resolve()
        hitters(lg, src, _scratch(src, name, lg), out)
        if not a.no_pitchers:
            pitchers(lg, src, out)
    Path(a.out).write_text("\n".join(out) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
