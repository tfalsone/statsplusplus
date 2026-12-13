#!/usr/bin/env python3
"""Evaluation baseline snapshots: freeze league data, run the pipeline, compare.

Purpose: measure whether a model change moves player evaluation in the right
direction. A snapshot freezes each league's league.db + config (sqlite backup),
runs the CURRENT code's pipeline on the frozen copy (calibrate -> evaluation
engine -> fv_calc, the refresh order), and exports what the app shows. Running a
later snapshot with ``--data-from <tag>`` reuses the same frozen data, so any
difference between the two is caused by code, not by a data refresh.

Never writes to live league data. Output: data/baselines/<tag>/ (gitignored).

Usage:
    python3 scripts/eval_baseline.py snapshot --tag before [--leagues emlb vmlb ppl]
    python3 scripts/eval_baseline.py snapshot --tag after --data-from before
    python3 scripts/eval_baseline.py compare before after [--league emlb]
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import shutil
import sqlite3
import statistics as st
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
BASE = ROOT / "data" / "baselines"
LEVELS = ["Draft", "Rookie", "A-Short", "A", "AA", "AAA", "MLB"]
TIERS = [70, 65, 60, 55, 50, 45, 40, 35]
from statsplusplus.config.evaluation_context import DEVELOPMENT_RATES, load_evaluation_context  # noqa: E402
from statsplusplus.data.outcome_validation import (  # noqa: E402  (after sys.path insert)
    FG_HITTER, median_regular_grade as _median_regular_grade, regular_tenure as _regular_tenure,
)


# ---------------------------------------------------------------------------
# Snapshot
# ---------------------------------------------------------------------------

def _freeze(src_dir: Path, dst_dir: Path) -> None:
    """Copy config files and a consistent DB image (sqlite online backup)."""
    (dst_dir / "config").mkdir(parents=True, exist_ok=True)
    for f in (src_dir / "config").iterdir():
        if f.is_file():
            shutil.copy2(f, dst_dir / "config" / f.name)
    src = sqlite3.connect(f"file:{src_dir / 'league.db'}?mode=ro", uri=True)   # the live source is only read
    out = sqlite3.connect(dst_dir / "league.db")
    src.backup(out)
    out.close()
    src.close()


@contextlib.contextmanager
def _pinned_league(league_dir: Path):
    """Point every get_league_dir() binding at league_dir for the pipeline run."""
    import statsplusplus.config.league_context as lc
    from statsplusplus.data import calibrate, evaluation_engine, fv_calc  # noqa: F401  (load modules)

    def pinned(slug: str | None = None) -> Path:
        return league_dir

    orig = lc.get_league_dir          # capture BEFORE patching (league_context is in the loop too)
    saved = [mod for name, mod in list(sys.modules.items())
             if name.startswith("statsplusplus") and getattr(mod, "get_league_dir", None) is orig]
    for mod in saved:
        mod.get_league_dir = pinned
    calibrate._cfg_cache = None
    try:
        yield
    finally:
        for mod in saved:
            mod.get_league_dir = orig
        calibrate._cfg_cache = None


def _run_pipeline(league_dir: Path, log_path: Path) -> None:
    from statsplusplus.config import league_context as lc
    from statsplusplus.data import calibrate, evaluation_engine, fv_calc
    from statsplusplus.data.db import init_schema
    buf = io.StringIO()
    with _pinned_league(league_dir):
        # Guard: refuse to run if anything still resolves outside the frozen copy.
        if lc.get_league_dir().resolve() != league_dir.resolve() or \
                calibrate.get_league_dir().resolve() != league_dir.resolve():
            raise RuntimeError(f"league pin failed; refusing to run against {lc.get_league_dir()}")
        init_schema(league_dir)     # refresh does this first: the schema and the mlb_* views are the current code's before calibrate reads them
        with contextlib.redirect_stdout(buf):
            calibrate.calibrate()
            evaluation_engine.run(league_dir=league_dir)
            try:   # the refresh measures the development rates before fv_calc; absent in older code
                from statsplusplus.data import outcome_validation
                outcome_validation.write_development_rates(league_dir)
            except ImportError:
                outcome_validation = None
            fv_calc.run(league_dir)
            if outcome_validation is not None:   # validation report (refresh runs it after fv_calc)
                outcome_validation.run(league_dir, rates=False)
    log_path.write_text(buf.getvalue())
    live = (ROOT / "data").resolve()
    for line in buf.getvalue().splitlines():   # post-check: every write stayed in the copy
        if "Wrote " in line:
            p = Path(line.split("Wrote ", 1)[1].strip()).resolve()
            if live in p.parents and BASE.resolve() not in p.parents:
                raise RuntimeError(f"pipeline wrote outside the frozen copy: {p}")


def _export(league_dir: Path, lg: str, out_dir: Path) -> dict:
    """Export per-player evaluation rows and compute summary metrics."""
    from statsplusplus.data.prospect_valuation import stored_outcome_display

    conn = sqlite3.connect(league_dir / "league.db")
    conn.row_factory = sqlite3.Row
    eval_ctx = load_evaluation_context(league_dir)
    state = json.loads((league_dir / "config" / "state.json").read_text())
    my_team = state.get("my_team_id")
    prospects = {r[0] for r in conn.execute("SELECT player_id FROM prospect_fv")}
    rows = conn.execute("""
        SELECT pe.*, r.ovr, r.pot, r.tool_only_score, r.true_ceiling, r.composite_score AS rating_composite
        FROM evaluated_player pe JOIN latest_ratings r USING(player_id)""").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["prospect"] = int(d["player_id"] in prospects)
        d["hitter"] = int(d["bucket"] not in ("SP", "RP"))
        d.update(C=None, R=None, AS=None, Bust=None)
        if d["prospect"] and d["fv"]:
            # What every display reads: the stored distribution (hitters rebuilt from stored inputs, pitchers from
            # player_outcome_points since pitcher evaluation step 8; the legacy engine is retired). CSV columns keep the
            # C / R / AS names (AS = Star odds) so older snapshots stay comparable; empty without a stored distribution.
            oc = stored_outcome_display(conn, eval_ctx, d["player_id"])
            if oc:
                th = oc["thresholds"]
                d["C"], d["R"], d["AS"] = (th.get(k) for k in ("Contributor", "Regular", "Star"))
                d["Bust"] = None if d["C"] is None else round(1 - d["C"], 3)
        out.append(d)
    cols = ["player_id", "name", "age", "level", "bucket", "hitter", "prospect", "team_id", "parent_team_id",
            "composite", "ceiling", "tool_only_score", "true_ceiling", "ovr", "pot", "fv", "fv_str",
            "fv_continuous", "risk", "tool_war", "stat_war", "stat_confidence", "peak_war", "surplus",
            "surplus_yr1", "years_control", "ctrl_type", "fv_if_works", "bust_pct", "star_pct",
            "C", "R", "AS", "Bust"]
    with open(out_dir / f"{lg}_players.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    return _metrics(conn, out, my_team)


def _metrics(conn: sqlite3.Connection, out: list[dict], my_team) -> dict:
    m: dict = {}
    for kind, is_hit in (("hitters", 1), ("pitchers", 0)):
        ps = [d for d in out if d["prospect"] and d["hitter"] == is_hit and d["fv"]]
        k: dict = {"n": len(ps)}
        k["tier_counts"] = {t: sum(1 for d in ps if d["fv"] == t) for t in TIERS}
        k["surplus_total_m"] = round(sum(d["surplus"] or 0 for d in ps) / 1e6, 1)
        k["surplus_by_level_m"] = {lv: round(sum(d["surplus"] or 0 for d in ps if d["level"] == lv) / 1e6, 1)
                                   for lv in LEVELS}
        k["surplus_mean_by_fv_m"] = {t: round(st.mean([d["surplus"] or 0 for d in ps if d["fv"] == t]) / 1e6, 1)
                                     for t in TIERS if any(d["fv"] == t for d in ps)}
        k["odds_median_by_fv"] = {}
        for t in TIERS:
            s = [d for d in ps if d["fv"] == t and d["C"] is not None]
            if s:
                k["odds_median_by_fv"][t] = {x: round(st.median(d[x] for d in s), 3) for x in ("C", "R", "AS", "Bust")}
        dist_ps = [d for d in ps if d.get("star_pct") is not None]
        if dist_ps:   # outcome-distribution columns (Phase 4+ snapshots only)
            k["dist_mean_by_fv"] = {t: {"star_pct": round(st.mean(d["star_pct"] for d in dist_ps if d["fv"] == t), 1),
                                        "bust_pct": round(st.mean(d["bust_pct"] for d in dist_ps if d["fv"] == t), 1)}
                                    for t in TIERS if any(d["fv"] == t for d in dist_ps)}
        k["fv_above_ceiling"] = sum(1 for d in ps if (d["fv_continuous"] or 0) > (d["ceiling"] or 0) + 0.5)
        m[kind] = k
    hit = [d for d in out if d["prospect"] and d["hitter"] and d["fv"]]
    coh = [d for d in hit if 18 <= d["age"] <= 21 and d["R"] is not None]
    reg_cut = _median_regular_grade(conn)
    n_grade = conn.execute("""SELECT COUNT(*) FROM evaluated_player pe JOIN latest_ratings r USING(player_id)
        WHERE pe.level='MLB' AND pe.bucket NOT IN ('SP','RP') AND r.tool_only_score>=?""", (reg_cut,)).fetchone()[0]
    tenure = _regular_tenure(conn)
    m["flow"] = {
        "expected_regulars_per_cohort_18_21": round(sum(d["R"] for d in coh) / 4, 1),
        "slot_inflow_per_year": round(n_grade / tenure, 1) if tenure else None,
        "median_regular_grade": reg_cut, "regular_tenure_seasons": round(tenure, 2),
    }
    est = [d for d in out if not d["prospect"]]
    m["established"] = {"n": len(est), "surplus_total_m": round(sum(d["surplus"] or 0 for d in est) / 1e6, 1),
                        "peak_war_total": round(sum(d["peak_war"] or 0 for d in est), 1)}
    def brief(d):
        return {k: d[k] for k in ("player_id", "name", "age", "level", "bucket", "composite", "ceiling",
                                  "fv", "fv_continuous", "surplus", "C", "AS", "Bust")}
    m["top_hitters_by_fv"] = [brief(d) for d in sorted(hit, key=lambda d: -(d["fv_continuous"] or 0))[:25]]
    m["top_prospects_by_surplus"] = [brief(d) for d in sorted([d for d in out if d["prospect"]],
                                                              key=lambda d: -(d["surplus"] or 0))[:25]]
    if my_team:
        org = [d for d in out if d["prospect"] and my_team in (d["team_id"], d["parent_team_id"])]
        m["my_org_top"] = [brief(d) for d in sorted(org, key=lambda d: -(d["fv_continuous"] or 0))[:25]]
    return m


def cmd_snapshot(args) -> None:
    tag_dir = BASE / args.tag
    if tag_dir.exists() and not args.force:
        sys.exit(f"{tag_dir} exists (use --force to overwrite)")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "src", "scripts", "web"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip())
    manifest = {"tag": args.tag, "created": datetime.now().isoformat(timespec="seconds"),
                "commit": commit, "code_dirty": dirty, "data_from": args.data_from or "live", "leagues": {}}
    for lg in args.leagues:
        src = (BASE / args.data_from / "frozen" / lg) if args.data_from else (ROOT / "data" / lg)
        if not (src / "league.db").exists():
            sys.exit(f"no data for {lg} at {src}")
        work = tag_dir / "work" / lg
        if work.exists():
            shutil.rmtree(work)
        _freeze(src, work)
        if not args.data_from:      # keep a pristine frozen copy as the shared data source
            _freeze(src, tag_dir / "frozen" / lg)
        state = json.loads((work / "config" / "state.json").read_text())
        print(f"[{lg}] running pipeline at {commit}{' (dirty)' if dirty else ''} on {src} ...", flush=True)
        _run_pipeline(work, tag_dir / f"{lg}_pipeline.log")
        metrics = _export(work, lg, tag_dir)
        (tag_dir / f"{lg}_metrics.json").write_text(json.dumps(metrics, indent=2))
        report = work / "config" / "outcome_validation.json"
        if report.exists():
            shutil.copy2(report, tag_dir / f"{lg}_outcome_validation.json")
        rates = work / "config" / DEVELOPMENT_RATES
        if rates.exists():
            shutil.copy2(rates, tag_dir / f"{lg}_development_rates.json")
            # R-E1: gate snapshots read a frozen rates file, never relearn. Seed it into the frozen
            # data once (a snapshot of live data already froze it with the rest of the config).
            frozen_cfg = tag_dir / "frozen" / lg / "config" if not args.data_from else src / "config"
            if not (frozen_cfg / DEVELOPMENT_RATES).exists():
                shutil.copy2(rates, frozen_cfg / DEVELOPMENT_RATES)
                print(f"[{lg}] froze development_rates.json into {frozen_cfg}")
        manifest["leagues"][lg] = {"game_date": state.get("game_date"), "my_team_id": state.get("my_team_id")}
        h = metrics["hitters"]
        print(f"[{lg}] hitter prospects {h['n']}, FV60+ {sum(v for t, v in h['tier_counts'].items() if t >= 60)}, "
              f"FV>ceiling {h['fv_above_ceiling']}, surplus ${h['surplus_total_m']:,.0f}M")
        shutil.rmtree(work)   # metrics + CSV are the record; the frozen copy is the data
    (tag_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"wrote {tag_dir}")


# ---------------------------------------------------------------------------
# Compare
# ---------------------------------------------------------------------------

def _load_csv(path: Path) -> dict[int, dict]:
    with open(path) as f:
        return {int(r["player_id"]): r for r in csv.DictReader(f)}


def _f(x):
    return float(x) if x not in (None, "") else None


def cmd_compare(args) -> None:
    a_dir, b_dir = BASE / args.a, BASE / args.b
    ma, mb = (json.loads((d / "manifest.json").read_text()) for d in (a_dir, b_dir))
    print(f"{args.a} ({ma['commit']}, data {ma['data_from']}) -> {args.b} ({mb['commit']}, data {mb['data_from']})")
    if mb["data_from"] not in (args.a, ma["data_from"]) and ma["data_from"] != mb["data_from"]:
        print("WARNING: snapshots use different data; differences mix code and data changes")
    for lg in args.leagues or ma["leagues"]:
        A = json.loads((a_dir / f"{lg}_metrics.json").read_text())
        B = json.loads((b_dir / f"{lg}_metrics.json").read_text())
        print(f"\n=== {lg} ===")
        for kind in ("hitters", "pitchers"):
            a, b = A[kind], B[kind]
            print(f"[{kind}] n {a['n']} -> {b['n']}  surplus ${a['surplus_total_m']:,.0f}M -> ${b['surplus_total_m']:,.0f}M"
                  f"  FV>ceiling {a['fv_above_ceiling']} -> {b['fv_above_ceiling']}")
            print("   tiers   " + "  ".join(f"{t}:{a['tier_counts'].get(str(t),0)}->{b['tier_counts'].get(str(t),0)}"
                                           for t in TIERS))
            print("   surplus by level ($M) " + "  ".join(
                f"{lv}:{a['surplus_by_level_m'].get(lv,0):,.0f}->{b['surplus_by_level_m'].get(lv,0):,.0f}" for lv in LEVELS
                if a['surplus_by_level_m'].get(lv) or b['surplus_by_level_m'].get(lv)))
            if kind == "hitters":
                print("   per-tier mean surplus $M / median star odds vs FanGraphs (surplus, star):")
                for t in TIERS:
                    s = str(t)
                    if s in a["surplus_mean_by_fv_m"] or s in b["surplus_mean_by_fv_m"]:
                        oa = a["odds_median_by_fv"].get(s, {}).get("AS"); ob = b["odds_median_by_fv"].get(s, {}).get("AS")
                        fg = FG_HITTER.get(t)
                        print(f"     FV {t}: ${a['surplus_mean_by_fv_m'].get(s,0):.1f} -> ${b['surplus_mean_by_fv_m'].get(s,0):.1f}"
                              f" | star {oa if oa is not None else '-'} -> {ob if ob is not None else '-'}"
                              + (f" | FG ${fg[0]:.1f}, {fg[1]:.0%}" if fg else ""))
        fa, fb = A["flow"], B["flow"]
        print(f"flow: expected regulars/cohort {fa['expected_regulars_per_cohort_18_21']} -> "
              f"{fb['expected_regulars_per_cohort_18_21']}  (slot inflow {fb['slot_inflow_per_year']}/yr)")
        ea, eb = A["established"], B["established"]
        print(f"established players: surplus ${ea['surplus_total_m']:,.0f}M -> ${eb['surplus_total_m']:,.0f}M, "
              f"peak WAR {ea['peak_war_total']} -> {eb['peak_war_total']}")
        pa, pb = _load_csv(a_dir / f"{lg}_players.csv"), _load_csv(b_dir / f"{lg}_players.csv")
        moves = []
        for pid, r in pa.items():
            s = pb.get(pid)
            if s and r["prospect"] == "1" and _f(r["fv_continuous"]) and _f(s["fv_continuous"]) is not None:
                moves.append((_f(s["fv_continuous"]) - _f(r["fv_continuous"]), r, s))
        moves.sort(key=lambda x: x[0])
        def line(dv, r, s):
            return (f"     {r['name'][:20]:20} {r['bucket']:3} {r['age']:>2} {r['level']:6} {r['composite']}/{r['ceiling']}"
                    f"  FV {_f(r['fv_continuous']):.1f} -> {_f(s['fv_continuous']):.1f} ({dv:+.1f})"
                    f"  ${(_f(r['surplus']) or 0)/1e6:.1f}M -> ${(_f(s['surplus']) or 0)/1e6:.1f}M")
        print("   largest FV drops:")
        for x in moves[:8]:
            print(line(*x))
        print("   largest FV rises:")
        for x in moves[-8:][::-1]:
            print(line(*x))
        if "my_org_top" in A:
            print("   my org (top by baseline FV):")
            for d in A["my_org_top"][:15]:
                s = pb.get(d["player_id"])
                if s:
                    print(line((_f(s["fv_continuous"]) or 0) - (d["fv_continuous"] or 0), pa[d["player_id"]], s))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot", help="freeze data, run the current pipeline, export")
    s.add_argument("--tag", required=True)
    s.add_argument("--leagues", nargs="+", default=["emlb", "vmlb", "ppl"])
    s.add_argument("--data-from", help="reuse the frozen data of an existing snapshot tag")
    s.add_argument("--force", action="store_true")
    c = sub.add_parser("compare", help="compare two snapshots")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--leagues", nargs="+")
    args = p.parse_args()
    {"snapshot": cmd_snapshot, "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    main()
