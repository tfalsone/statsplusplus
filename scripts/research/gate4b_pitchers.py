#!/usr/bin/env python3
"""Pitcher development review (report only; finalization STATUS 4b Step 2).

Run from a clean ``git archive`` root (``PYTHONPATH=<root>/src``). Reads the checkpoint scorecard's two as-of engine runs
(``scorecard/old`` = ``main`` f38bd0c, ``scorecard/<--new>`` = the current build) and outcome copies through
``scorecard_score`` (read-only except the old engine's schema migration on its own copy), and the gap-cell prior's packed
observations (``GAP_CELL_PRIOR``: the vMLB and PPL trimmed one-year observations per pitcher tool). Sections (``--out`` one file):

A  The deficit: Spearman of the prospect ranking key (``fv_o`` / ``fv_n``) and of the floor-only composite with the window's
   share of the gap closed, the tool-grade change and MLB arrival, pitchers (org prospects), per league, by role (new evaluation
   bucket) x age band (all, <= 21, 22-25). PPL has no progress outcome (280-day snapshot gap); arrival only.
B  Where the rank is lost: the same outcomes against each step of the new engine separately (the ranking key; peak_war; the
   stored outcome distribution's floor = the spine at current ratings; its ceiling = the spine at potential; the development
   expectation E = (mean - floor) / (ceiling - floor); fv_continuous) and the old engine's (ranking key; peak_war; composite;
   ceiling), pitchers <= 25, org.
(a) Gap dependence: per primary league, pitcher tool and age band, the realized mean one-year growth and revision share by gap
   tercile (the league's own observations, ``GAP_CELL_PRIOR``) against (i) the age-only joint rows' mean (the leave-one-out
   pitcher prior, ``rows_for_age``; no gap term) and (ii) the other league's cell mean (what a held-out league draws). Slope =
   high-tercile mean - low-tercile mean, 90 % CI by player bootstrap (200 draws).
(b) vMLB SP 22-25 and eMLB (reference) SP / RP: Spearman of FV (old, new) and floor-only with the share of each TOOL's gap closed
   over the window (stuff, the movement tool, control; outcome copy ratings_history at d0 / d1), by level.
(c) eMLB revision upper tail (reference): the window's realized one-year potential revision share per tool (P90, share with a raise
   above the tie) against the share and P90 of raises in the pooled prior's rows at the same ages.
(d) Per-league gap term: held-out pinball (P10 / P50 / P90) of growth and revision on half the league's players (split by player
   id parity), comparing cells built from the OTHER league (production held-out) with cells from the league's own other half;
   both halves scored. A per-league term is supported only if own-half cells beat other-league cells in both halves of both leagues.
S  Hitter : pitcher surplus at equal FV (org prospects, FV 40 / 45 / 50): per type and engine the mean surplus, peak_war, years of
   control, and for the new engine (the stored value path) the path years, effective peak years (sum WAR / peak_war), the last
   path year's WAR rate / peak (aging), the discounted value, the salary over the path and salary above the league minimum
   (arbitration). The old engine stores no path: surplus, peak_war and years of control only.

    PYTHONPATH=<root>/src python3 scripts/research/gate4b_pitchers.py --new gate4basof --out F
"""
from __future__ import annotations

import argparse
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_score as ss  # noqa: E402

PRIM = (("vmlb", "vMLB"), ("ppl", "PPL"))
BANDS = (("all", 0, 99), ("<= 21", 0, 21), ("22-25", 22, 25))
SLOTS = ("stuff", "movement", "control")
QS = (0.1, 0.5, 0.9)
TIE = 0.005


def f3(v: Optional[float]) -> str:
    return "-" if v is None else f"{v:.3f}"


def rho(sel: Sequence[dict[str, Any]], key: str, oc: str) -> tuple[Optional[float], int]:
    s = [r for r in sel if r.get(oc) is not None and r.get(key) is not None]
    return (ss.spearman([r[key] for r in s], [r[oc] for r in s]) if len(s) >= 20 else None), len(s)


def load(new: str) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]], dict[str, Optional[str]]]:
    ss.NEW = new
    Ls: dict[str, Any] = {}
    pops: dict[str, list[dict[str, Any]]] = {}
    whys: dict[str, Optional[str]] = {}
    for lg in ("vmlb", "ppl", "emlb"):
        L = ss.League(lg)
        ruler, why = ss.outcome_ruler(L)
        pop = [r for r in ss.prospect_pop(L, ss.ORG_LEVELS) if not r["hit"]]
        ss.attach_outcomes(L, pop, ruler, ss.arrived(L))
        for r in pop:
            e, o = L.ev["new"][r["pid"]], L.ev["old"][r["pid"]]
            r["role"] = "SP" if e["bucket"] == "SP" else "RP"
            r["peak_n"], r["peak_o"] = float(e["peak_war"] or 0), float(o["peak_war"] or 0)
            r["fvc_n"] = float(e["fv_continuous"] or e["fv"])
            r["comp_o"], r["ceil_o"] = float(o["composite"] or 0), float(o["ceiling"] or 0)
            r["ceil_n_grade"] = float(e["ceiling"] or 0)
        c = ss.eng_db("new", lg)
        from statsplusplus.data import evaluation_store as store
        for r in pop:
            pts = store.get_outcome_points(c, r["pid"])
            if pts is None:
                continue
            lo, hi, q = pts
            mean = sum(q) / len(q)
            r["floor_war"], r["ceil_war"] = lo, hi
            r["dev_e"] = (mean - lo) / (hi - lo) if hi - lo > 1e-9 else 0.0
        c.close()
        Ls[lg], pops[lg], whys[lg] = L, pop, why
    return Ls, pops, whys


def section_a(pops: dict[str, list[dict[str, Any]]], whys: dict[str, Optional[str]]) -> list[str]:
    out = ["## A. The deficit: pitchers (org prospects) by role and age", "",
           "Spearman; FV = the prospect ranking key. 'new - old' on FV. n = players with the outcome. PPL: arrival only.", "",
           "| league | role | ages | outcome | n | FV old | FV new | floor old | floor new | new - old |", "|---|---|---|---|---|---|---|---|---|---|"]
    for lg, pop in pops.items():
        for role in ("all", "SP", "RP"):
            for bn, lo, hi in BANDS:
                sel = [r for r in pop if (role == "all" or r["role"] == role) and lo <= (r["age"] or 0) <= hi]
                for oc, ol in (("closed", "gap closed"), ("grow", "tool-grade change"), ("arr", "MLB arrival")):
                    if whys[lg] and oc != "arr":
                        continue
                    vo, n = rho(sel, "fv_o", oc)
                    vn, _ = rho(sel, "fv_n", oc)
                    fo, _ = rho(sel, "floor_o", oc)
                    fn, _ = rho(sel, "floor_n", oc)
                    if vo is None or vn is None:
                        continue
                    out.append(f"| {lg} | {role} | {bn} | {ol} | {n} | {f3(vo)} | {f3(vn)} | {f3(fo)} | {f3(fn)} | {vn - vo:+.3f} |")
    return out + [""]


def section_b(pops: dict[str, list[dict[str, Any]]], whys: dict[str, Optional[str]]) -> list[str]:
    keys = (("fv_o", "old: ranking key"), ("peak_o", "old: peak_war"), ("comp_o", "old: composite (floor)"), ("ceil_o", "old: ceiling"),
            ("fv_n", "new: ranking key"), ("fvc_n", "new: fv_continuous"), ("peak_n", "new: peak_war"),
            ("floor_war", "new: spine at current (dist floor)"), ("ceil_war", "new: spine at potential (dist ceiling)"),
            ("dev_e", "new: development expectation E"), ("ceil_n_grade", "new: stored ceiling grade"))
    out = ["## B. Where the rank is lost: each step against each outcome (pitchers <= 25, org)", "",
           "| league | outcome | n | " + " | ".join(lab for _, lab in keys) + " |", "|---|---|---|" + "---|" * len(keys)]
    for lg, pop in pops.items():
        sel = [r for r in pop if (r["age"] or 99) <= 25]
        for oc, ol in (("closed", "gap closed"), ("grow", "tool-grade change"), ("arr", "MLB arrival")):
            if whys[lg] and oc != "arr":
                continue
            vals = [rho(sel, k, oc) for k, _ in keys]
            out.append(f"| {lg} | {ol} | {max(v[1] for v in vals)} | " + " | ".join(f3(v[0]) for v in vals) + " |")
    return out + [""]


def _prior() -> Any:
    from statsplusplus.evaluation.development_prior_cells import GAP_CELL_PRIOR
    return GAP_CELL_PRIOR


def _obs(lg_name: str, slot: str) -> list[tuple[int, int, float, float, float, float]]:
    from statsplusplus.evaluation.gap_cells import prior_obs
    return prior_obs(_prior(), [lg_name], slot)


def _wmean(rows: Sequence[Any], val: int) -> Optional[float]:
    tw = sum(r[4] for r in rows)
    return sum(r[val] * r[4] for r in rows) / tw if tw > 0 else None


def _slope_ci(rows: Sequence[Any], edges: Sequence[float], val: int, seed: int) -> tuple[Optional[float], float, float]:
    def band(r: Any) -> int:
        return sum(1 for e in edges if r[2] >= e)

    def slope(rs: Sequence[Any]) -> Optional[float]:
        hi = _wmean([r for r in rs if band(r) == 2], val)
        lo = _wmean([r for r in rs if band(r) == 0], val)
        return None if hi is None or lo is None else hi - lo
    by: dict[int, list[Any]] = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    pids = list(by)
    rng = random.Random(seed)
    bs = []
    for _ in range(200):
        s = slope([x for _ in pids for x in by[pids[int(rng.random() * len(pids))]]])
        if s is not None:
            bs.append(s)
    bs.sort()
    p = slope(rows)
    return p, (bs[int(.05 * len(bs))] if bs else float("nan")), (bs[int(.95 * len(bs)) - 1] if bs else float("nan"))


def section_ga() -> list[str]:
    from statsplusplus.evaluation import constants as K
    from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR
    from statsplusplus.evaluation.development_tools import pitcher_tool_rates
    from statsplusplus.evaluation.pitcher_dist import rows_for_age
    P = _prior()
    out = ["## (a) Gap dependence of the pitcher rows", "",
           "Realized = the league's own trimmed one-year observations (gap-weighted mean share per year). Age-only rows = the leave-one-out "
           "joint rows' mean (no gap term). Other league = the cell mean a held-out league draws. Slope = high minus low tercile, 90 % CI.", "",
           "| league | tool | ages | coord | realized low / mid / high | age-only rows | other league low / mid / high | realized slope [90 %] | other-league slope |",
           "|---|---|---|---|---|---|---|---|---|"]
    mt = {"vMLB": "hra", "PPL": "hra"}
    for lg in ("vMLB", "PPL"):
        other = "PPL" if lg == "vMLB" else "vMLB"
        rates = pitcher_tool_rates(None, PITCHER_TOOL_PRIOR, mt[lg], bands=K.PITCHER_JOINT_BANDS, s0=K.DEVELOPMENT_BLEND_S0,
                                   min_players=K.DEVELOPMENT_MIN_PLAYERS, break_sds=K.DEVELOPMENT_BREAK_SDS, joint_n=K.PITCHER_JOINT_N,
                                   joint_min_obs=K.PITCHER_JOINT_MIN_OBS, leave_out=lg)
        for t, slot in enumerate(SLOTS):
            own, oth = _obs(lg, slot), _obs(other, slot)
            edges = P["edges"][slot]
            for lo, hi in K.PITCHER_JOINT_BANDS:
                so = [r for r in own if lo <= r[1] <= hi]
                sx = [r for r in oth if lo <= r[1] <= hi]
                if len({r[0] for r in so}) < 40:
                    continue
                rows = [rw for a in range(lo, hi + 1) for rw in (rows_for_age(rates, a) or ())]
                for coord, val, ci in (("growth", 5, 0), ("revision", 3, 1)):
                    def tm(rs: Sequence[Any], b: int) -> str:
                        m = _wmean([r for r in rs if sum(1 for e in edges if r[2] >= e) == b], val)
                        return "-" if m is None else f"{m:+.3f}"
                    am = st.fmean(r[2 * t + ci] for r in rows) if rows else None
                    p, l90, h90 = _slope_ci(so, edges, val, seed=hash((lg, slot, lo, coord)) & 0xffff)
                    px, _, _ = _slope_ci(sx, edges, val, seed=1)
                    out.append(f"| {lg} | {slot} | {lo}-{hi} | {coord} | {tm(so, 0)} / {tm(so, 1)} / {tm(so, 2)} | "
                               f"{'-' if am is None else f'{am:+.3f}'} | {tm(sx, 0)} / {tm(sx, 1)} / {tm(sx, 2)} | "
                               f"{'-' if p is None else f'{p:+.3f}'} [{l90:+.3f}, {h90:+.3f}] | {'-' if px is None else f'{px:+.3f}'} |")
    return out + [""]


def _tool_closed(L: Any) -> dict[int, dict[str, float]]:
    """Per pitcher: share of each tool's gap closed over the scorecard window (outcome copy ratings_history)."""
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.config.ratings import norm_continuous
    ctx = load_evaluation_context(ss.OUT / L.lg)
    space = (ctx.tool_weights or {}).get("pitcher_run_space") or {}
    mt = "hra" if space.get("movement_tool") == "hra" else "mov"
    cols = {"stuff": ("stf", "pot_stf"), "movement": (mt, f"pot_{mt}"), "control": ("ctrl", "pot_ctrl")}
    d0, d1 = L.cfg["d0"], L.cfg["d1"]

    def snap(d: str) -> dict[int, Any]:
        sel = ", ".join(c for pr in cols.values() for c in pr)
        return {int(r[0]): r[1:] for r in L.out.execute(f"SELECT player_id, {sel} FROM ratings_history WHERE snapshot_date=?", (d,))}
    a, b = snap(d0), snap(d1)
    out: dict[int, dict[str, float]] = {}
    for p, x in a.items():
        y = b.get(p)
        if y is None:
            continue
        rec: dict[str, float] = {}
        for i, s in enumerate(SLOTS):
            c0, p0, c1 = (norm_continuous(v, ctx.ratings_scale) for v in (x[2 * i], x[2 * i + 1], y[2 * i]))
            if c0 is None or p0 is None or c1 is None or p0 - c0 <= 0:
                continue
            rec[s] = (float(c1) - float(c0)) / (float(p0) - float(c0))
        out[p] = rec
    return out


def section_gb(Ls: dict[str, Any], pops: dict[str, list[dict[str, Any]]]) -> list[str]:
    out = ["## (b) vMLB SP 22-25 and eMLB (reference): FV and floor-only against each tool's gap closed, by level", "",
           "| league | cell | level | tool | n | FV old | FV new | floor old | floor new | new - old |", "|---|---|---|---|---|---|---|---|---|---|"]
    cells = (("vmlb", "SP 22-25", lambda r: r["role"] == "SP" and 22 <= (r["age"] or 0) <= 25),
             ("emlb", "SP all", lambda r: r["role"] == "SP"), ("emlb", "RP all", lambda r: r["role"] == "RP"))
    tcs = {lg: _tool_closed(Ls[lg]) for lg in ("vmlb", "emlb")}
    for lg, name, flt in cells:
        pop = [r for r in pops[lg] if flt(r)]
        for r in pop:
            for s in SLOTS:
                r[f"tc_{s}"] = tcs[lg].get(r["pid"], {}).get(s)
        for lvl in ("all",) + ss.ORG_LEVELS:
            sel = [r for r in pop if lvl == "all" or r["level"] == lvl]
            for s in SLOTS:
                vo, n = rho(sel, "fv_o", f"tc_{s}")
                vn, _ = rho(sel, "fv_n", f"tc_{s}")
                fo, _ = rho(sel, "floor_o", f"tc_{s}")
                fn, _ = rho(sel, "floor_n", f"tc_{s}")
                if vo is None or vn is None:
                    continue
                out.append(f"| {lg} | {name} | {lvl} | {s} | {n} | {f3(vo)} | {f3(vn)} | {f3(fo)} | {f3(fn)} | {vn - vo:+.3f} |")
    return out + [""]


def section_gc(Ls: dict[str, Any]) -> list[str]:
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.config.ratings import norm_continuous
    from statsplusplus.evaluation import constants as K
    from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR
    from statsplusplus.evaluation.development_tools import pitcher_tool_rates
    from statsplusplus.evaluation.pitcher_dist import rows_for_age
    L = Ls["emlb"]
    ctx = load_evaluation_context(ss.OUT / "emlb")
    cols = {"stuff": ("stf", "pot_stf"), "movement": ("mov", "pot_mov"), "control": ("ctrl", "pot_ctrl")}
    d0, d1 = L.cfg["d0"], L.cfg["d1"]
    from datetime import date
    yrs = (date.fromisoformat(d1) - date.fromisoformat(d0)).days / 365.25
    sel = ", ".join(c for pr in cols.values() for c in pr)
    a = {int(r[0]): r[1:] for r in L.out.execute(f"SELECT player_id, {sel} FROM ratings_history WHERE snapshot_date=?", (d0,))}
    b = {int(r[0]): r[1:] for r in L.out.execute(f"SELECT player_id, {sel} FROM ratings_history WHERE snapshot_date=?", (d1,))}
    dob = {int(p): d for p, d in L.out.execute("SELECT player_id, date_of_birth FROM players WHERE role IN (11, 12, 13)") if d}
    rates = pitcher_tool_rates(None, PITCHER_TOOL_PRIOR, "movement", bands=K.PITCHER_JOINT_BANDS, s0=K.DEVELOPMENT_BLEND_S0,
                               min_players=K.DEVELOPMENT_MIN_PLAYERS, break_sds=K.DEVELOPMENT_BREAK_SDS, joint_n=K.PITCHER_JOINT_N,
                               joint_min_obs=K.PITCHER_JOINT_MIN_OBS)
    out = ["## (c) eMLB (reference): potential revision upper tail against the pooled prior", "",
           f"Window {d0} -> {d1} ({yrs:.2f} years; annualized). Pitchers 17-25 with a gap in the tool. Raise = annual revision share above "
           f"{TIE}. Prior = the pooled rows' revision coordinate at the same ages (equal weight per player-age).", "",
           "| tool | n | realized raise share | realized P90 | prior raise share | prior P90 |", "|---|---|---|---|---|---|"]
    for i, s in enumerate(SLOTS):
        real: list[float] = []
        pri: list[float] = []
        for p, x in a.items():
            if p not in b or p not in dob:
                continue
            age = int(d0[:4]) - int(str(dob[p])[:4])
            if not 17 <= age <= 25:
                continue
            c0, p0, p1 = (norm_continuous(v, ctx.ratings_scale) for v in (x[2 * i], x[2 * i + 1], b[p][2 * i + 1]))
            if c0 is None or p0 is None or p1 is None or p0 - c0 <= 0:
                continue
            real.append((float(p1) - float(p0)) / (float(p0) - float(c0)) / yrs)
            rows = rows_for_age(rates, age) or ()
            pri += [rw[2 * i + 1] for rw in rows]
        if not real or not pri:
            continue
        real.sort()
        pri.sort()
        out.append(f"| {s} | {len(real)} | {100 * sum(1 for v in real if v > TIE) / len(real):.1f}% | {real[int(.9 * len(real))]:+.3f} | "
                   f"{100 * sum(1 for v in pri if v > TIE) / len(pri):.1f}% | {pri[int(.9 * len(pri))]:+.3f} |")
    return out + [""]


def _cellq(rows: Sequence[Any], edges: Sequence[float], val: int) -> dict[tuple[str, int], list[float]]:
    from statsplusplus.evaluation.constants import PITCHER_JOINT_BANDS
    out: dict[tuple[str, int], list[float]] = {}
    for lo, hi in PITCHER_JOINT_BANDS:
        for b in range(3):
            v = sorted(r[val] for r in rows if lo <= r[1] <= hi and sum(1 for e in edges if r[2] >= e) == b)
            if len({r[0] for r in rows if lo <= r[1] <= hi and sum(1 for e in edges if r[2] >= e) == b}) >= 40:
                out[(f"{lo}-{hi}", b)] = [v[min(len(v) - 1, int(q * len(v)))] for q in QS]
    return out


def _pin(y: float, pred: Sequence[float]) -> float:
    return sum(max(q * (y - p), (q - 1) * (y - p)) for q, p in zip(QS, pred)) / len(QS)


def section_gd() -> list[str]:
    from statsplusplus.evaluation.constants import PITCHER_JOINT_BANDS
    P = _prior()
    band_of = {a: f"{lo}-{hi}" for lo, hi in PITCHER_JOINT_BANDS for a in range(lo, hi + 1)}
    out = ["## (d) Per-league gap term: held-out pinball (P10 / P50 / P90; lower is better)", "",
           "Scored half = the league's players with even (or odd) id; 'own other half' cells are built from the other parity of the same "
           "league, 'other league' cells from the whole other primary league (what a held-out league draws). A scored observation whose "
           "cell has fewer than 40 players in either source is skipped for both, so both models score the same observations.", "",
           "| league | tool | coord | scored half | n | other-league cells | own other-half cells | own better |", "|---|---|---|---|---|---|---|---|"]
    verdict: list[bool] = []
    for lg in ("vMLB", "PPL"):
        other = "PPL" if lg == "vMLB" else "vMLB"
        for slot in SLOTS:
            own, oth = _obs(lg, slot), _obs(other, slot)
            edges = P["edges"][slot]
            for coord, val in (("growth", 5), ("revision", 3)):
                cx = _cellq(oth, edges, val)
                for par in (0, 1):
                    fit = [r for r in own if r[0] % 2 != par]
                    test = [r for r in own if r[0] % 2 == par]
                    co = _cellq(fit, edges, val)
                    lo_ = lx = 0.0
                    n = 0
                    for r in test:
                        k = (band_of.get(r[1], ""), sum(1 for e in edges if r[2] >= e))
                        if k not in co or k not in cx:
                            continue
                        lo_ += _pin(r[val], co[k])
                        lx += _pin(r[val], cx[k])
                        n += 1
                    if not n:
                        continue
                    better = lo_ / n < lx / n
                    verdict.append(better)
                    out.append(f"| {lg} | {slot} | {coord} | {'even' if par == 0 else 'odd'} | {n} | {lx / n:.4f} | {lo_ / n:.4f} | "
                               f"{'yes' if better else 'no'} |")
    out += ["", f"Own-half cells better in {sum(verdict)} of {len(verdict)} readings "
            f"({'a per-league gap term is supported' if verdict and all(verdict) else 'not supported in every reading'}).", ""]
    return out


def section_s(Ls: dict[str, Any]) -> list[str]:
    from statsplusplus.config.league_config import league_minimum
    from statsplusplus.data import evaluation_store as store
    out = ["## S. Hitter : pitcher surplus at equal FV (org prospects, stat confidence < .5)", "",
           "Means per player. New engine from its stored value path; the old engine stores none (surplus, peak_war, years only). "
           "Eff. peak years = sum of path WAR / peak_war. Aging = last path year's WAR rate / peak_war. Arb = path salary above the league "
           "minimum x path years.", "",
           "| league | engine | FV | type | n | surplus $M | peak_war | years of control | path years | eff. peak years | aging (last / peak) | "
           "value $M | salary $M | arb $M |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for lg, L in Ls.items():
        minimum = league_minimum(ss.OUT / lg)
        for eng in ("old", "new"):
            c = ss.eng_db(eng, lg) if eng == "new" else None
            pr = [e for e in L.ev[eng].values() if e["level"] in ss.ORG_LEVELS and e["fv"] is not None
                  and e["stat_confidence"] is not None and float(e["stat_confidence"]) < 0.5]
            for fv in (40, 45, 50):
                for typ in ("hitters", "pitchers"):
                    sel = [e for e in pr if e["fv"] == fv and ((e["bucket"] in ("SP", "RP")) == (typ == "pitchers"))]
                    if len(sel) < 5:
                        continue
                    sur = st.fmean(float(e["surplus"] or 0) for e in sel) / 1e6
                    pk = st.fmean(float(e["peak_war"] or 0) for e in sel)
                    yc = st.fmean(float(e["years_control"] or 0) for e in sel)
                    extra = "- | - | - | - | - | -"
                    if c is not None:
                        py, ep, ag, va, sa, ar = [], [], [], [], [], []
                        for e in sel:
                            path = store.get_path(c, int(e["player_id"]))
                            if not path:
                                continue
                            pkw = float(e["peak_war"] or 0)
                            py.append(len(path))
                            ep.append(sum(y.war for y in path) / pkw if pkw > 0 else 0.0)
                            ag.append(path[-1].war_rate / pkw if pkw > 0 else 0.0)
                            va.append(sum(y.value for y in path) / 1e6)
                            sa.append(sum(y.salary for y in path) / 1e6)
                            ar.append(sum(max(0.0, y.salary - minimum) for y in path) / 1e6)
                        if py:
                            extra = (f"{st.fmean(py):.1f} | {st.fmean(ep):.2f} | {st.fmean(ag):.2f} | {st.fmean(va):.1f} | "
                                     f"{st.fmean(sa):.1f} | {st.fmean(ar):.1f}")
                    out.append(f"| {lg} | {eng} | {fv} | {typ} | {len(sel)} | {sur:.1f} | {pk:.2f} | {yc:.1f} | {extra} |")
            if c is not None:
                c.close()
    return out + [""]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", default="gate4basof")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sections", nargs="+", default=["A", "B", "a", "b", "c", "d", "S"])
    a = ap.parse_args()
    out = [f"# Pitcher development review (report only; old = `main` f38bd0c, new = `{a.new}`)", "",
           "Definitions in the header of `gate4b_pitchers.py`. eMLB is a reference column.", ss.ASOF_CAVEAT, ""]
    need = set(a.sections) & {"A", "B", "b", "c", "S"}
    Ls, pops, whys = load(a.new) if need else ({}, {}, {})
    for s in a.sections:
        out += {"A": lambda: section_a(pops, whys), "B": lambda: section_b(pops, whys), "a": section_ga,
                "b": lambda: section_gb(Ls, pops), "c": lambda: section_gc(Ls), "d": section_gd, "S": lambda: section_s(Ls)}[s]()
        Path(a.out).write_text("\n".join(out) + "\n")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
