#!/usr/bin/env python3
"""Pitcher outcome distribution from development paths: step 3 gate report (frozen data, read-only, nothing written to a league).

    mapping   joint rows before / after the quantile mapping (mean, P10, P90 per coordinate; Pearson and rank correlations)
    vd1       V-D1 on the drawn rows: coverage of the realized window growth and revision, per tool, V1 / V2 (stored blend beside it)
    vd2       V-D2 on the drawn paths: tool-pair growth correlations of the draws vs the step 2 measured table
    proto     prototype distributions of the league's pitcher prospects (SP / RP): mean peak WAR, P(>= FV-40 / FV-60 WAR), implied
              FV on the absolute ladder next to the stored FV, for the shrunk and the league bottom anchor; distribution wall time
    timing    wall time of the full fv_calc on a frozen copy (the 2x gate), with the projected cost of the distribution step

    python3 scripts/research/pitcher_dist_report.py mapping|vd1|vd2|proto|timing [--baseline baseline-s112] [--rates pe2-after]
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pitcher_common as pc  # noqa: E402
from pitcher_tool_rates_report import Measured, _cells  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data.pitcher_spine_data import load_pitcher_seasons  # noqa: E402
from statsplusplus.evaluation import constants as K  # noqa: E402
from statsplusplus.evaluation import development as dev  # noqa: E402
from statsplusplus.evaluation import development_tools as dt  # noqa: E402
from statsplusplus.evaluation import pitcher_dist as pdist  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as pr  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402
from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR  # noqa: E402
from statsplusplus.evaluation.surplus import fv_from_peak_war  # noqa: E402
from statsplusplus.models.development import DevObs  # noqa: E402

ROOT = pc.ROOT
BASE = ROOT / "data" / "baselines"
PRIMARY = ("vmlb", "ppl")
LEAGUES = ("vmlb", "ppl", "emlb")
BANDS = K.PITCHER_JOINT_BANDS
COORD = ("g_stuff", "r_stuff", "g_move", "r_move", "g_ctrl", "r_ctrl")


def ctx_for(baseline: str, rates: str, lg: str) -> Any:
    """The frozen league's context with the stored rates (rates version 6) of an eval_baseline snapshot."""
    ctx = load_evaluation_context(BASE / baseline / "frozen" / lg)
    path = BASE / rates / f"{lg}_development_rates.json"
    return replace(ctx, development_rates=json.loads(path.read_text())) if path.exists() else ctx


def with_spine(ctx: Any, baseline: str, lg: str) -> tuple[Any, pr.PitcherRunSpace]:
    """The context plus the pitcher run spine fitted on the frozen data (the frozen config predates the spine)."""
    conn = pc.conn_for(lg, baseline)
    data = load_pitcher_seasons(conn, pc.scale_for(lg, baseline))
    assert data is not None
    space = pr.fit_pitcher_run_space(data.seasons, movement_tool=data.movement_tool, has_pbabip=data.has_pbabip)
    assert space is not None
    tw = dict(ctx.tool_weights or {})
    tw["pitcher_run_space"] = pr.space_to_json(space)
    return replace(ctx, tool_weights=tw), space


def _q(values: Sequence[float], f: float) -> float:
    s = sorted(values)
    return s[int(f * (len(s) - 1))]


def _spearman(a: Sequence[float], b: Sequence[float]) -> float:
    return dt._pearson(dt.rank_u(a), dt.rank_u(b))


# ---------------------------------------------------------------------------
# mapping
# ---------------------------------------------------------------------------

def cmd_mapping(args: argparse.Namespace) -> int:
    out: list[str] = []
    fb_total = 0
    maxdiff: dict[str, float] = {}
    repairs: list[str] = []
    for lg in LEAGUES:
        ctx = ctx_for(args.baseline, args.rates, lg)
        ctx, space = with_spine(ctx, args.baseline, lg)
        r = service.pitcher_tool_rates(ctx)
        out.append(f"\n### {lg}: movement tool {r.movement_tool}, status {r.status}, joint source {r.joint_source}")
        out.append("| band | coordinate | mean before | after | P10 before | after | P90 before | after |")
        out.append("|---|---|---|---|---|---|---|---|")
        corr: list[str] = ["| band | pair | Pearson growth before | after | Spearman growth before | after | Pearson revision before | after | Spearman revision before | after |",
                           "|---|---|---|---|---|---|---|---|---|---|"]
        for lo, hi in BANDS:
            b = dt.band_label(lo, hi)
            if b not in r.joint:
                continue
            raw, new = r.joint_raw[b], r.joint[b]
            fb_total += r.mapping_fallbacks.get(b, 0)
            for c, name in enumerate(COORD):
                xs, ys = [row[c] for row in raw], [row[c] for row in new]
                out.append(f"| {b} | {name} | {sum(xs) / len(xs):+.3f} | {sum(ys) / len(ys):+.3f} | {_q(xs, .1):+.3f} | {_q(ys, .1):+.3f} | {_q(xs, .9):+.3f} | {_q(ys, .9):+.3f} |")
            for name, i, j in dt.PAIRS:
                vals = []
                for idx in (dt.GROWTH, dt.REVISION):
                    for fn in (dt._pearson, _spearman):
                        vals.append((fn([x[idx[i]] for x in raw], [x[idx[j]] for x in raw]), fn([x[idx[i]] for x in new], [x[idx[j]] for x in new])))
                corr.append(f"| {b} | {name} | " + " | ".join(f"{a:+.2f} | {c:+.2f}" for a, c in vals) + " |")
                maxdiff[f"{lg} {b} {name}"] = max(abs(c - a) for (a, c), k in zip(vals, ("pg", "sg", "pr", "sr")) if k in ("sg", "sr"))
        out += ["", *corr]
        out.append(f"\nmarginal coordinates missing (kept the row values): {r.mapping_fallbacks}")
        for b in r.joint:
            mapped, _ = dt.assign_by_rank(r.joint_raw[b], [m or None for m in r.marginals[b]])
            tp, _ = dt.correlations(r.joint_raw[b])
            mp, _ = dt.correlations(mapped)
            tr, mr = dt._rev_corr(r.joint_raw[b]), dt._rev_corr(mapped)
            miss = max([abs(mp[k] - tp[k]) for k in tp] + [abs(mr[k] - tr[k]) for k in tr])
            lo, hi = next((lo, hi) for lo, hi in BANDS if dt.band_label(lo, hi) == b)
            ages = range(lo, hi + 1)
            rep_a = sum(1 for a in ages if r.repaired_age.get(a))
            own_a = sum(1 for a in ages if r.age_source.get(a) == "age")
            repairs.append(f"| {lg} | {b} | {miss:.3f} | {'yes' if r.repaired.get(b) else 'no'} | {own_a} of {len(ages)} | {rep_a} of {len(ages)} |")
    out.append(f"\nTotal fallback coordinates: {fb_total}. Largest change of a Spearman (rank) correlation between tools: {max(maxdiff.values()):.3f}")
    out += ["", "Largest Pearson miss of the rank-assigned rows (before any re-pairing) against the real rows; re-paired when > .05:",
            "Rates version 8: ages on their own marginals (else the band's) and ages whose rows were re-paired.",
            "| league | band | max Pearson miss (band rows) | band re-paired | ages on own marginals | ages re-paired |",
            "|---|---|---|---|---|---|", *repairs]
    text = "\n".join(out)
    path = BASE / f"{args.rates}-reports"
    path.mkdir(exist_ok=True)
    (path / "mapping.md").write_text(text)
    print(text if args.full else text.split("\n### ")[0] + f"\n(full tables: {path / 'mapping.md'}; --full prints them)\n" +
          text[text.index("\nTotal fallback"):])
    return 0


# ---------------------------------------------------------------------------
# vd1: coverage of the drawn rows
# ---------------------------------------------------------------------------

def _raw_from(m: Measured, keep: Any, label: str) -> dict[str, Any]:
    """A ``development_rates.json``-shaped pitcher node built from the observations ``keep`` selects."""
    obs = {t: [x for x in m.obs[t] if keep(x)] for t in K.PITCHER_TOOLS}
    tools, joint = dr.tool_rates_from_obs(obs, m.noise, m.cycles, m.seasons_of, m.spec)
    node = {"status": "learned", "cycles": [{"start": a, "end": b} for a, b in m.cycles],
            "tools": {t: asdict(v) for t, v in tools.items()}, "joint": [asdict(j) for j in joint]}
    return json.loads(json.dumps({"pitchers": node}))


def _pred(rows: Sequence[tuple[float, ...]], coord: int) -> SimpleNamespace:
    g = [r[2 * coord] for r in rows]
    v = [r[2 * coord + 1] for r in rows]
    qs = {"p10": 0.10, "p50": 0.50, "p90": 0.90}
    return SimpleNamespace(growth=sum(g) / len(g), revision=sum(v) / len(v),
                           growth_q={k: _q(g, f) for k, f in qs.items()}, revision_q={k: _q(v, f) for k, f in qs.items()})


def _drawn_rates(raw: Optional[dict[str, Any]], mt: str, slot_coord: int, leave_out: str) -> dict[int, Any]:
    r = dt.pitcher_tool_rates(raw, PITCHER_TOOL_PRIOR, mt, bands=BANDS, s0=K.DEVELOPMENT_BLEND_S0, min_players=K.DEVELOPMENT_MIN_PLAYERS,
                              break_sds=K.DEVELOPMENT_BREAK_SDS, joint_n=K.PITCHER_JOINT_N, joint_min_obs=K.PITCHER_JOINT_MIN_OBS,
                              leave_out=leave_out)
    out: dict[int, Any] = {}
    for a in range(17, 27):
        rows = pdist.rows_for_age(r, a)
        if rows:
            out[a] = _pred(rows, slot_coord)
    return out


def _stored_rates(raw: Optional[dict[str, Any]], tool: str, leave_out: str) -> dict[int, Any]:
    """The blended stored per-age rates of one tool (what step 2 validated), for the side-by-side."""
    node = ((raw or {}).get("pitchers") or {}).get("tools", {}).get(tool) or {}
    seasons = dev.season_rates_from_json(node) if node.get("status") == "learned" else []
    pages, _ = dt._prior_tool(PITCHER_TOOL_PRIOR, tool, leave_out)
    ages, _ = dev.blend_league(pages, [x for _, x in seasons], K.DEVELOPMENT_BLEND_S0, K.DEVELOPMENT_MIN_PLAYERS)
    return ages


def cmd_vd1(args: argparse.Namespace) -> int:
    m = {lg: Measured(args.baseline, lg) for lg in PRIMARY}
    v, p = m["vmlb"], m["ppl"]
    spec = v.spec
    cases: list[tuple[str, str, float, str, Any, Any, str]] = []      # check, label, tol, league(of test), raw builder, test obs fn, leave_out
    rows: list[tuple[str, str, str, float, dict[str, Any], dict[str, Any]]] = []
    # (tool, check, label, tol, drawn coverage, stored coverage)
    scen = []
    for tr, te in ((1954, 1955), (1955, 1954)):
        idx_tr = {i for i, s in enumerate(p.seasons_of) if s == tr}
        scen.append(("V1", f"PPL {tr}->{te}", 5, p, (lambda x, idx=idx_tr: x.cycle in idx), (lambda t, te=te: p.by_season(t, te)), "PPL"))
    for par in (0, 1):
        scen.append(("V1", f"vMLB split {par}->{1 - par}", 5, v, (lambda x, par=par: x.pid % 2 == par),
                     (lambda t, par=par: [x for x in v.by_season(t, v.seasons[0]) if x.pid % 2 != par]), "vMLB"))
    for dst, src_name, mm in (("ppl", "vmlb", p), ("vmlb", "ppl", v)):
        for y in mm.seasons:
            scen.append(("V2", f"{src_name} prior -> {dst} {y}", 10, mm, None, (lambda t, mm=mm, y=y: mm.by_season(t, y)),
                         "PPL" if dst == "ppl" else "vMLB"))
    for tool, mt, coord in (("stuff", "hra", 0), ("hra", "hra", 1), ("movement", "movement", 1), ("control", "hra", 2)):
        for check, label, tol, mm, keep, test_obs, leave in scen:
            raw = _raw_from(mm, keep, label) if keep is not None else None
            drawn = _drawn_rates(raw, mt, coord, leave)
            stored = _stored_rates(raw, tool, leave)
            obs = test_obs(tool)
            rows.append((tool, check, label, tol, dev.quantile_coverage(obs, drawn, BANDS, spec), dev.quantile_coverage(obs, stored, BANDS, spec)))
    labels = [dt.band_label(lo, hi) for lo, hi in BANDS]
    print("V-D1 on the drawn rows: predicted P10 / P50 / P90 of the annual growth and revision shares of the blended, mapped joint rows")
    print("(what a path draws each year) vs the realized shares; 'stored' = the stored blended per-age rates (step 2's check) on the same")
    print("bands. Cells = growth / revision x P10 / P50 / P90 (6 per band), tolerance V1 +-5, V2 +-10 points.\n")
    print(f"{'tool':8} {'chk':3} {'prediction':32} {'tol':>3}  drawn " + " ".join(f"{b:>8}" for b in labels) + "   stored " + " ".join(f"{b:>8}" for b in labels))
    for tool, check, label, tol, d, s in rows:
        def cells(c: dict[str, Any]) -> list[str]:
            return [(f"{_cells(c[b], tol)[0]}/6" if b in c else "-").rjust(8) for b in labels]
        print(f"{tool:8} {check:3} {label:32} {tol:>3}        {' '.join(cells(d))}          {' '.join(cells(s))}")
    print("\nCells passing, all bands (V1 +-5, V2 +-10):")
    print("| tool | V1 drawn | V1 stored | V2 drawn | V2 stored |")
    print("|---|---|---|---|---|")
    for tool in K.PITCHER_TOOLS:
        cell = []
        for chk in ("V1", "V2"):
            for which in (4, 5):
                ok = tot = 0
                for r in (x for x in rows if x[0] == tool and x[1] == chk):
                    for b in labels:
                        if b in r[which]:
                            ok += _cells(r[which][b], r[3])[0]
                            tot += 6
                cell.append(f"{ok}/{tot}")
        print(f"| {tool} | {cell[0]} | {cell[1]} | {cell[2]} | {cell[3]} |")
    return 0


# ---------------------------------------------------------------------------
# vd2: correlations of the drawn paths
# ---------------------------------------------------------------------------

def cmd_vd2(args: argparse.Namespace) -> int:
    print("V-D2 on the drawn paths: correlation between the tools' annual growth shares across the paths' draws (the first year of the")
    print("table that starts at the band's first age), against the step 2 measured table (corr over every player-year; HRA definition).")
    print("Pass: every pair within +-.05.\n")
    print("Two targets: 'league measured' is the league's own step 2 table (every player-year of that league); 'blend target' is the same")
    print("correlation of the blended real rows the league runs on (own seasons with weight w, the other league's prior with 1 - w), which")
    print("is what the paths are meant to reproduce. They differ by the blend: PPL's 25-26 movement-control is -.04 on its own and +.3 in vMLB.\n")
    print("| league | band | pair | league measured | blend target | drawn (mapped, re-paired rows) | drawn - blend | pass (<= .05) | drawn - measured |")
    print("|---|---|---|---|---|---|---|---|---|")
    worst = 0.0
    worst_meas = 0.0
    for lg in PRIMARY:
        ctx = ctx_for(args.baseline, args.rates, lg)
        ctx, space = with_spine(ctx, args.baseline, lg)
        r = service.pitcher_tool_rates(ctx)
        tables = pdist.path_tables(r)
        joint = {j["band"]: j for j in ctx.development_rates["pitchers"]["joint"] if j["movement_tool"] == r.movement_tool}
        for lo, hi in BANDS:
            b = dt.band_label(lo, hi)
            draws = tables[lo].draws[0]
            g, _ = dt.correlations(draws)
            tgt, _ = dt.correlations(r.joint_raw[b])
            meas = joint[b]["corr_growth"]
            for name in meas:
                d = g[name] - tgt[name]
                worst = max(worst, abs(d))
                worst_meas = max(worst_meas, abs(g[name] - meas[name]))
                print(f"| {lg} | {b} | {name} | {meas[name]:+.2f} | {tgt[name]:+.2f} | {g[name]:+.2f} | {d:+.2f} | {'yes' if abs(d) <= .05 else 'NO'} | {g[name] - meas[name]:+.2f} |")
    print(f"\nLargest difference from the blend target: {worst:.3f}; from the league's own measured table: {worst_meas:.3f}")
    return 0


# ---------------------------------------------------------------------------
# proto
# ---------------------------------------------------------------------------

def _prospects(conn: sqlite3.Connection, scale: str, tool: str) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    n = lambda v: norm_continuous(v, scale)          # noqa: E731
    out = []
    for r in conn.execute("""SELECT f.player_id, f.fv, f.fv_continuous, f.level, p.age, p.role, r.stf, r.mov, r.hra, r.ctrl, r.pbabip, r.stm,
                                    r.pot_stf, r.pot_mov, r.pot_hra, r.pot_ctrl
                             FROM prospect_fv f JOIN players p USING(player_id) JOIN ratings r USING(player_id)
                             WHERE p.role IN (11, 12, 13) AND f.fv IS NOT NULL"""):
        mv, pmv = (n(r["hra"]), n(r["pot_hra"])) if tool == "hra" else (n(r["mov"]), n(r["pot_mov"]))
        cur = {"stuff": n(r["stf"]), "movement": mv, "control": n(r["ctrl"])}
        pot = {"stuff": n(r["pot_stf"]), "movement": pmv, "control": n(r["pot_ctrl"])}
        if any(v is None for v in (*cur.values(), *pot.values())):
            continue
        out.append({"pid": r["player_id"], "age": int(r["age"]), "sp": r["role"] == 11, "stamina": n(r["stm"]), "cur": cur, "pot": pot,
                    "pbabip": n(r["pbabip"]), "fv": int(r["fv"]), "fvc": float(r["fv_continuous"] or 0.0), "level": r["level"]})
    return out


def cmd_proto(args: argparse.Namespace) -> int:
    print("Prototype (report only, nothing writes it): pitcher prospects (prospect_fv, 25 and under) valued on the league spine and its")
    print("path tables. 'FV new' = ladder grade of the mean peak WAR on the ABSOLUTE ladder (documented hitter ladder + sub-40 extension,")
    print("FV-20 floor = the league's hitter sat_bot); 'FV stored' = today's pitcher FV (legacy per-role ladder). Penalties are not applied.\n")
    tiers = (40, 45, 50, 55, 60, 65)
    for lg in LEAGUES:
        ctx, space = with_spine(ctx_for(args.baseline, args.rates, lg), args.baseline, lg)
        floor = float((ctx.run_space or {}).get("anchor", {}).get("sat_bot", -1.0))
        t0 = time.time()
        rates = service.pitcher_tool_rates(ctx)
        tables = service.pitcher_path_tables(ctx)
        t_tables = time.time() - t0
        conn = pc.conn_for(lg, args.baseline)
        pros = _prospects(conn, pc.scale_for(lg, args.baseline), space.movement_tool)
        print(f"### {lg}: movement tool {space.movement_tool}, rates {rates.status} (joint {sorted(set(rates.joint_source.values()))}), "
              f"{len(pros)} pitcher prospects, path tables {t_tables:.2f}s")
        print("| role | anchor | n | mean peak WAR | P(>= FV-40 WAR) | P(>= FV-60 WAR) | mean FV new / stored | FV tiers new (40 45 50 55 60 65+) | stored | wall time |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for sp in (True, False):
            sel = [x for x in pros if x["sp"] == sp]
            if not sel:
                continue
            for bottom in ("shrunk", "league"):
                t1 = time.time()
                dists = [service.pitcher_outcome(ctx, tables, age=x["age"], sp=sp, stamina=x["stamina"], cur=x["cur"], pot=x["pot"],
                                                 pbabip=x["pbabip"], bottom=bottom) for x in sel]
                dt_s = time.time() - t1
                fvs = [fv_from_peak_war(d.mean_war, "COF", None, war_floor=floor) for d in dists]
                new = [int(5 * round(f / 5)) for f in fvs]
                cnt = lambda arr: " ".join(str(sum(1 for v in arr if (v >= t and (t == 65 or v < t + 5)) or (t == 40 and v < 40 and False))) for t in tiers)   # noqa: E731
                below = lambda arr: sum(1 for v in arr if v < 40)                                                                                  # noqa: E731
                stored = [x["fv"] for x in sel]
                print(f"| {'SP' if sp else 'RP'} | {bottom} | {len(sel)} | {sum(d.mean_war for d in dists) / len(dists):+.2f} | "
                      f"{sum(d.contributor_prob for d in dists) / len(dists):.2f} | {sum(d.star_prob for d in dists) / len(dists):.3f} | "
                      f"{sum(fvs) / len(fvs):.1f} / {sum(x['fvc'] for x in sel) / len(sel):.1f} | <40:{below(new)} {cnt(new)} | <40:{below(stored)} {cnt(stored)} | {dt_s:.1f}s |")
        print()
    return 0


# ---------------------------------------------------------------------------
# timing
# ---------------------------------------------------------------------------

def cmd_timing(args: argparse.Namespace) -> int:
    import contextlib
    import io
    import shutil
    import tempfile
    import os
    import eval_baseline as eb
    from statsplusplus.data import fv_calc
    scratch = Path(os.environ.get("KIROCREW_SCRATCH") or tempfile.gettempdir()) / "pe3-timing"
    print("Wall time of the full fv_calc on a frozen copy (current code; the distribution is not wired in) and of the distribution step")
    print("for every pitcher prospect (both anchors would double it; one anchor is the consumer's cost):\n")
    print("| league | fv_calc | distribution step (all pitcher prospects, 1 anchor) | tables | projected fv_calc | ratio | pass (<= 2x) |")
    print("|---|---|---|---|---|---|---|")
    for lg in LEAGUES:
        work = scratch / lg
        if work.exists():
            shutil.rmtree(work)
        eb._freeze(BASE / args.baseline / "frozen" / lg, work)
        t0 = time.time()
        with eb._pinned_league(work), contextlib.redirect_stdout(io.StringIO()):
            fv_calc.run(work)
        t_fv = time.time() - t0
        shutil.rmtree(work)
        ctx, space = with_spine(ctx_for(args.baseline, args.rates, lg), args.baseline, lg)
        t1 = time.time()
        tables = service.pitcher_path_tables(ctx)
        t_tab = time.time() - t1
        pros = _prospects(pc.conn_for(lg, args.baseline), pc.scale_for(lg, args.baseline), space.movement_tool)
        t2 = time.time()
        for x in pros:
            service.pitcher_outcome(ctx, tables, age=x["age"], sp=x["sp"], stamina=x["stamina"], cur=x["cur"], pot=x["pot"], pbabip=x["pbabip"])
        t_dist = time.time() - t2
        proj = t_fv + t_dist + t_tab
        print(f"| {lg} | {t_fv:.1f}s | {t_dist:.1f}s ({len(pros)}) | {t_tab:.2f}s | {proj:.1f}s | {proj / t_fv:.2f}x | {'yes' if proj <= 2 * t_fv else 'NO'} |")
    return 0


def _own_rate(mm: Measured, tool: str, key: str, ages: Sequence[int], idx: set[int]) -> Optional[float]:
    """Gap-weighted annual rate of one season's observations at ``ages`` (top gainers per age trimmed as rates_by_age does);
    None with fewer than the per-age minimum of players."""
    kept: list[DevObs] = []
    for a in ages:
        sel = sorted((x for x in mm.obs[tool] if x.cycle in idx and x.age == a and x.gap > 0), key=lambda x: x.grow / x.gap / x.years)
        kept += sel[: len(sel) - int(len(sel) * mm.spec.trim_top)]
    if len(kept) < K.DEVELOPMENT_MIN_PLAYERS:
        return None
    return sum((x.grow if key == "growth" else x.cut) / x.years for x in kept) / sum(x.gap for x in kept)


def cmd_means(args: argparse.Namespace) -> int:
    """Drawn means vs the stored rates, per age (rates version 8: each age draws the band's rows on its own marginals)."""
    print("Drawn means of the rows each age draws (128 rows), max over ages 17-26:")
    print("  (a) drawn - the blended marginal the rows were given (only the growth <= 1 + revision cap separates them);")
    print("  (b) own-rates case (w ~ 1, the league's own seasons only): drawn - the age's stored rate from the same observations")
    print("      (gap-weighted, top gainers trimmed, per season, seasons weighted equally; the band's rate in a season where the")
    print("      age has fewer than 40 players), with the own marginal's mean - that rate beside it (resolution of 128 values);")
    print("  (c) drawn - the age's stored blended per-age rate (what the league's per-age rates say), and the same for the band's")
    print("      rows (rates version 7, one marginal per band) for comparison. Gate: (b) within .012.\n")
    print("| league | tool | coordinate | (a) drawn - marginal (age) | (b) own: drawn - stored age rate (age) | own marginal - stored | (c) per-age rows (age) | (c) band rows, v7 (age) |")
    print("|---|---|---|---|---|---|---|---|")
    from statsplusplus.evaluation.development_tools import pitcher_tool_rates as reader
    for lg in LEAGUES:
        ctx, _ = with_spine(ctx_for(args.baseline, args.rates, lg), args.baseline, lg)
        r = service.pitcher_tool_rates(ctx)
        own = reader(ctx.development_rates, PITCHER_TOOL_PRIOR, r.movement_tool, bands=BANDS, s0=1e-9, min_players=K.DEVELOPMENT_MIN_PLAYERS,
                     break_sds=K.DEVELOPMENT_BREAK_SDS, joint_n=K.PITCHER_JOINT_N, joint_min_obs=K.PITCHER_JOINT_MIN_OBS)
        mm = Measured(args.baseline, lg) if lg in PRIMARY else None
        mean = lambda rows, c: sum(x[c] for x in rows) / len(rows)            # noqa: E731
        for ci, slot in enumerate(pdist.TOOLS):
            tool = r.movement_tool if slot == "movement" else slot
            for key, off in (("growth", 0), ("revision", 1)):
                c = 2 * ci + off
                worst: dict[str, tuple[float, int]] = {k: (0.0, 0) for k in ("a", "b", "q", "c8", "c7")}

                def upd(k: str, v: float, a: int) -> None:
                    if abs(v) > worst[k][0]:
                        worst[k] = (abs(v), a)
                for lo, hi in BANDS:
                    b = dt.band_label(lo, hi)
                    for a in range(lo, hi + 1):
                        rows = r.joint_age.get(a)
                        if not rows:
                            continue
                        dm = mean(rows, c)
                        marg = r.marginals_age[a][c]
                        if marg:
                            upd("a", dm - sum(marg) / len(marg), a)
                        ba = r.tools[slot].ages.get(a)
                        if ba is not None:
                            upd("c8", dm - getattr(ba, key), a)
                            upd("c7", mean(r.joint[b], c) - getattr(ba, key), a)
                        if mm is not None and own.joint_age.get(a):
                            rates_s = []
                            for season in sorted(set(mm.seasons_of)):
                                idx = {i for i, s in enumerate(mm.seasons_of) if s == season}
                                v = _own_rate(mm, tool, key, [a], idx)
                                v = v if v is not None else _own_rate(mm, tool, key, range(lo, hi + 1), idx)
                                if v is not None:
                                    rates_s.append(v)
                            if rates_s:
                                rate = sum(rates_s) / len(rates_s)
                                upd("b", mean(own.joint_age[a], c) - rate, a)
                                om = own.marginals_age[a][c]
                                if om:
                                    upd("q", sum(om) / len(om) - rate, a)
                f = lambda k: f"{worst[k][0]:.3f} ({worst[k][1]})"                  # noqa: E731
                ownc = f"{f('b')} | {worst['q'][0]:.3f}" if mm is not None else "no own data | -"
                print(f"| {lg} | {slot} | {key} | {f('a')} | {ownc} | {f('c8')} | {f('c7')} |")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["mapping", "vd1", "vd2", "proto", "timing", "means"])
    p.add_argument("--baseline", default="baseline-s112")
    p.add_argument("--rates", default="pe4a-after", help="eval_baseline snapshot holding <league>_development_rates.json (rates version 7)")
    p.add_argument("--full", action="store_true")
    args = p.parse_args()
    return {"mapping": cmd_mapping, "vd1": cmd_vd1, "vd2": cmd_vd2, "proto": cmd_proto, "timing": cmd_timing,
            "means": cmd_means}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
