#!/usr/bin/env python3
"""Development-distribution coverage: PIT of realized one-year development against the model's own prediction.

Report only (STATUS section 3cc, Step 2). Reads the frozen golden league DBs (``mode=ro``); writes nothing but ``--out``.

Population. Prospects measured by ``development_rates.collect`` (the measurement the model is built from: ages 17-26,
hitters with fewer than 250 MLB PA, engine-switch cycles and snapshot gaps over the unobservable limit excluded, scouting-
noise-corrected growth, released players kept as stalled), restricted to cycles whose end month is within one month of
the start month. eMLB has no usable cycle (reference only, reported as such).

Prediction. Each league is predicted by the development prior built WITHOUT its own seasons (``leave_one_out``): the
other source league's evidence, i.e. the rates a league with no learned seasons runs on. The golden copies' own
``development_rates.json`` contains the tested cycles, so it is not used.

* Hitters, current (bat wOBA, the unit the closure table is measured in). The model's distribution is the outcome
  distribution (``outcome_dist``): the share of the gap closed by 27 is F = 0 with probability p_bust, else
  Beta(m, kappa), m = closure(age) / (1 - p_bust). It has no yearly step of its own; the value path advances by the mean
  one-year closure ``closure_between(age, age + 1)``. The one-year step used here keeps each player's draw: the
  one-year share is X = r * F with r = closure_between(age, age + 1) / closure(age), so E[X] is the value path's
  one-year mean and the spread is the outcome distribution's. p_bust uses the start snapshot's ceiling - composite gap
  (ratings_history), the level of the season played during the cycle (most PA), stat confidence 0.
* Hitters, potential. The outcome distribution holds the ceiling fixed (cuts enter only through the closure mean), so
  the model predicts no one-year change: no PIT exists. The realized revision is reported against that point.
* Pitchers. The model draws one joint row per year (``pitcher_dist.rows_for_age``): annual shares (g, r) of each tool's
  own gap for stuff, the league's movement tool and control. The one-year predicted change of the summed current points
  is sum_t g_t * gap_t over the age's rows (equal weight), and of the summed potential points sum_t r_t * gap_t; the
  player's own gaps weight the rows. Players enter when all three tools have a gap (as the rows do).

PIT. Interval [P(X < x), P(X <= x)] with changes within 0.005 of the gap of a predicted value counted as ties; bin
shares spread each interval uniformly; mean PIT uses the interval midpoint. Standard errors are clustered by player
(a player appears in up to two overlapping cycles of a season).

Level and Acc. Level is the level of the season played during the cycle (stat lines; "none" = no line). Acc is the
current scouting accuracy (no history of it is stored), so the Acc split is a proxy.

Usage:
    python3 scripts/research/dev_coverage.py [--golden golden-pos-Sc] [--out /tmp/pp/dev_coverage.md]
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
import tempfile
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data.pitcher_perf_data import levels_of  # noqa: E402
from statsplusplus.evaluation import constants as K  # noqa: E402
from statsplusplus.evaluation import development as dev  # noqa: E402
from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR  # noqa: E402
from statsplusplus.evaluation.development_tools import pitcher_tool_rates  # noqa: E402
from statsplusplus.evaluation.outcome_dist import bust_probability  # noqa: E402
from statsplusplus.evaluation.pitcher_dist import rows_for_age  # noqa: E402
from statsplusplus.models.development import DevObs, MeasureSpec  # noqa: E402
from beta_math import beta_cdf  # noqa: E402  (scripts/research/beta_math.py)
from statsplusplus.utils.positions import LEVEL_KEY_MAP  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", None))
AGE_BANDS = (("<=19", 0, 19), ("20-21", 20, 21), ("22-23", 22, 23), ("24-25", 24, 25), ("26", 26, 26))
BINS = (("<p10", 0.0, 0.1), ("p10-p50", 0.1, 0.5), ("p50-p90", 0.5, 0.9), (">p90", 0.9, 1.0))
EXPECTED = (0.10, 0.40, 0.40, 0.10)
TIE = dev.COVERAGE_TIE
_PRIOR_LEVEL = {"mlb": "aaa", "rookie": "usl"}   # prospect_valuation's level keys (rookie-eligible MLB graded at AAA)


# ---------------------------------------------------------------------------
# PIT bookkeeping
# ---------------------------------------------------------------------------

class Pit:
    """One realized outcome's PIT interval plus the split keys it belongs to."""

    __slots__ = ("pid", "lo", "hi", "age", "level", "acc")

    def __init__(self, pid: int, lo: float, hi: float, age: int, level: str, acc: str) -> None:
        self.pid, self.lo, self.hi, self.age, self.level, self.acc = pid, lo, hi, age, level, acc

    def bins(self) -> list[float]:
        lo, hi = self.lo, self.hi
        if hi - lo < 1e-12:
            v = min(lo, 1.0 - 1e-12)
            return [1.0 if b0 <= v < b1 or (b1 == 1.0 and v >= b0) else 0.0 for _, b0, b1 in BINS]
        return [max(0.0, min(hi, b1) - max(lo, b0)) / (hi - lo) for _, b0, b1 in BINS]


def _cluster_se(rows: Sequence[Pit], val: Callable[[Pit], float]) -> tuple[float, float]:
    n = len(rows)
    mean = sum(val(r) for r in rows) / n
    by: dict[int, float] = defaultdict(float)
    for r in rows:
        by[r.pid] += val(r) - mean
    return mean, math.sqrt(sum(v * v for v in by.values())) / n


def summarize(rows: Sequence[Pit]) -> dict[str, Any]:
    if not rows:
        return {"n": 0}
    out: dict[str, Any] = {"n": len(rows), "players": len({r.pid for r in rows})}
    for i, (name, _, _) in enumerate(BINS):
        def share(r: Pit, i: int = i) -> float:
            return r.bins()[i]
        out[name] = _cluster_se(rows, share)
    out["mean_pit"] = _cluster_se(rows, lambda r: (r.lo + r.hi) / 2)
    return out


def _cell(v: tuple[float, float]) -> str:
    return f"{100 * v[0]:.1f} ({100 * v[1]:.1f})"


def table(title: str, groups: Sequence[tuple[str, Sequence[Pit]]]) -> list[str]:
    out = [f"\n{title}\n", "| group | n (players) | < p10 | p10-p50 | p50-p90 | > p90 | mean PIT (se) |",
           "|---|---|---|---|---|---|---|"]
    for label, rows in groups:
        s = summarize(rows)
        if not s["n"]:
            continue
        cells = " | ".join(_cell(s[name]) for name, _, _ in BINS)
        m = s["mean_pit"]
        out.append(f"| {label} | {s['n']} ({s['players']}) | {cells} | {m[0]:.3f} ({m[1]:.3f}) |")
    return out


def splits(rows: Sequence[Pit]) -> list[tuple[str, Sequence[Pit]]]:
    g: list[tuple[str, Sequence[Pit]]] = [("all", rows)]
    g += [(f"age {lab}", [r for r in rows if lo <= r.age <= hi]) for lab, lo, hi in AGE_BANDS]
    for lv in sorted({r.level for r in rows}):
        g.append((f"level {lv}", [r for r in rows if r.level == lv]))
    for acc in sorted({r.acc for r in rows}):
        g.append((f"Acc {acc} (current)", [r for r in rows if r.acc == acc]))
    return g


# ---------------------------------------------------------------------------
# League data
# ---------------------------------------------------------------------------

def _month_ok(d0: str, d1: str) -> bool:
    a, b = date.fromisoformat(d0), date.fromisoformat(d1)
    diff = (b.year * 12 + b.month) - (a.year * 12 + a.month)
    return abs(diff - 12) <= 1


class League:
    def __init__(self, golden: str, lg: str) -> None:
        self.dir = BASE / golden / lg
        self.ctx = load_evaluation_context(self.dir)
        self.conn = sqlite3.connect(f"file:{self.dir / 'league.db'}?mode=ro", uri=True)
        self.conn.row_factory = sqlite3.Row
        self.scale = self.ctx.ratings_scale
        self.fit = (self.ctx.run_space or {}).get("tool_woba_fit")
        self.pairs = dr.league_switch_pairs(self.conn, scale=self.scale, woba_fit=self.fit)
        settings = json.loads((self.dir / "config" / "league_settings.json").read_text())
        self.levels = levels_of(settings)
        self.acc = {int(r[0]): str(r[1]) if r[1] else "?" for r in self.conn.execute(
            "SELECT player_id, acc FROM latest_ratings")}
        self._lv: dict[tuple[str, int], dict[int, str]] = {}

    def level_in(self, table: str, weight: str, season: int) -> dict[int, str]:
        key = (table, season)
        if key not in self._lv:
            best: dict[int, tuple[float, int]] = {}
            for r in self.conn.execute(
                    f"SELECT player_id, league_id, SUM({weight}) w FROM {table} WHERE year = ? AND split_id = 1 "
                    "GROUP BY player_id, league_id", (season,)):
                lv = 1 if r["league_id"] is None else self.levels.get(int(r["league_id"]), 0)
                w = float(r["w"] or 0)
                if r["player_id"] not in best or w > best[r["player_id"]][0]:
                    best[r["player_id"]] = (w, lv)
            self._lv[key] = {pid: LEVEL_KEY_MAP.get(lv, "?") if lv else "?" for pid, (_, lv) in best.items()}
        return self._lv[key]

    def scores_at(self, d: str) -> dict[int, tuple[Optional[float], Optional[float]]]:
        return {int(r[0]): (r[1], r[2]) for r in self.conn.execute(
            "SELECT player_id, composite_score, ceiling_score FROM ratings_history WHERE snapshot_date = ?", (d,))}


# ---------------------------------------------------------------------------
# Hitters
# ---------------------------------------------------------------------------

def hitter_cdf(s: float, r: float, pb: float, a: float, b: float, point: bool) -> tuple[float, float]:
    """PIT interval of a realized annual share ``s`` under X = r * F (F: atom at 0 with mass pb, else Beta(a, b))."""
    if point or r <= 0:
        if s < -TIE:
            return 0.0, 0.0
        return (0.0, 1.0) if s <= TIE else (1.0, 1.0)
    if s < -TIE:
        return 0.0, 0.0
    if s <= TIE:
        return 0.0, pb
    v = s / r
    p = 1.0 if v >= 1.0 else pb + (1.0 - pb) * beta_cdf(v, a, b)
    return p, p


_GRID = 100
_cdf_cache: dict[tuple[float, float], list[float]] = {}


def _beta_masses(a: float, b: float) -> list[float]:
    key = (round(a, 3), round(b, 3))
    if key not in _cdf_cache:
        edges = [beta_cdf(k / _GRID, key[0], key[1]) for k in range(_GRID + 1)]
        _cdf_cache[key] = [edges[k + 1] - edges[k] for k in range(_GRID)]
    return _cdf_cache[key]


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def hitter_cdf_noisy(s: float, r: float, pb: float, a: float, b: float, point: bool, sd: float) -> float:
    """P(X + e <= s), e ~ Normal(0, sd): the prediction with the measured one-observation scouting noise added."""
    if point or r <= 0:
        return _phi(s / sd)
    p = pb * _phi(s / sd)
    for k, w in enumerate(_beta_masses(a, b)):
        if w > 0:
            p += (1.0 - pb) * w * _phi((s - r * (k + 0.5) / _GRID) / sd)
    return p


def run_hitters(L: League, src: str, out: list[str]) -> dict[str, Any]:
    spec = MeasureSpec()
    c = dr.collect(L.conn, dr.HITTER, scale=L.scale, woba_fit=L.fit, spec=spec, switch_pairs=L.pairs)
    keep = {i for i, cyc in enumerate(c.cycles) if _month_ok(*cyc)}
    obs = [x for x in c.obs if x.cycle in keep]
    pages, _ = dev.prior_from_constant(K.DEVELOPMENT_PRIOR, "hitters", src)
    loo, _w = dev.blend_league(pages, [], K.DEVELOPMENT_BLEND_S0, K.DEVELOPMENT_MIN_PLAYERS)
    prod = dev.development_ages(L.ctx.development_rates, "hitter")
    sets = (("held-out (leave-one-out prior)", loo), ("as run (league blend, own seasons included)", prod))
    prior = L.ctx.weights.outcome_prior
    kappa = float(prior["kappa"])
    noise_sd = c.noise.growth_sd
    out.append(f"\nCycles used: {', '.join(f'{a} -> {b}' for i, (a, b) in enumerate(c.cycles) if i in keep)}"
               f" (excluded: {'; '.join(f'{e.start} -> {e.end}: {e.reason}' for e in c.excluded) or 'none'}).")
    pits: dict[str, list[Pit]] = {lab: [] for lab, _ in sets}
    noisy: list[Pit] = []
    beyond = {"above r": 0, "below 0": 0}
    rev = {"cut": 0, "flat": 0, "raise": 0, "sum": 0.0, "gap": 0.0}
    no_gap = 0
    real: dict[int, list[DevObs]] = defaultdict(list)
    tables = {lab: dev.closure_by_age(ages) for lab, ages in sets}
    for x in obs:
        d0 = c.cycles[x.cycle][0]
        season = c.seasons[x.cycle]
        lvk = L.level_in("batting_stats", "pa", season).get(x.pid, "none")
        comp, ceil = L.scores_at(d0).get(x.pid, (None, None))
        if comp is None or ceil is None:
            gap_pts, no_gap = 15.0, no_gap + 1
        else:
            gap_pts = float(ceil) - float(comp)
        point = gap_pts <= float(prior["gap_point_mass"])
        pb = bust_probability(gap_pts, x.age, _PRIOR_LEVEL.get(lvk, lvk if lvk != "none" else "default"), 0.0, prior)
        s = x.grow / x.gap / x.years
        acc = L.acc.get(x.pid, "?")
        for lab, ages in sets:
            clo = dev.closure_at(tables[lab], x.age)
            m = max(float(prior["closure_floor"]), min(float(prior["closure_cap"]), clo / max(1e-9, 1.0 - pb)))
            one = dev.closure_between(ages, x.age, x.age + 1)
            r = one / clo if clo > 0 else 0.0
            lo, hi = hitter_cdf(s, r, pb, m * kappa, (1 - m) * kappa, point)
            pits[lab].append(Pit(x.pid, lo, hi, x.age, lvk, acc))
            if lab == sets[0][0]:
                if s > r + TIE and not point:
                    beyond["above r"] += 1
                if s < -TIE:
                    beyond["below 0"] += 1
                if noise_sd > 0:
                    p = hitter_cdf_noisy(s, r, pb, m * kappa, (1 - m) * kappa, point, noise_sd)
                    noisy.append(Pit(x.pid, p, p, x.age, lvk, acc))
        real[x.age].append(x)
        sh = x.cut / x.gap / x.years
        rev["cut" if sh < -TIE else "raise" if sh > TIE else "flat"] += 1
        rev["sum"] += x.cut / x.years
        rev["gap"] += x.gap
    n = len(obs)
    out.append(f"{n} observations, {len({x.pid for x in obs})} players, {sum(x.released for x in obs)} released "
               f"(carried as stalled); {no_gap} without a start composite/ceiling (p_bust at the full-gap rate).")
    out.append(f"Outside the support of X (held-out): realized share above r (more than the model's whole one-year range) "
               f"{100 * beyond['above r'] / n:.1f}%; current fell (share below 0, which X cannot do) "
               f"{100 * beyond['below 0'] / n:.1f}%. Measured scouting-noise sd of one observation's share: {noise_sd:.3f}.")
    lab0, lab1 = sets[0][0], sets[1][0]
    out += table(f"Hitters, current (bat wOBA share of gap per year) vs X = r * F, {lab0}. Shares in % (se).",
                 splits(pits[lab0]))
    out += table(f"Hitters, current vs X = r * F, {lab1} (in-sample means; all and age only).",
                 splits(pits[lab1])[:1 + len(AGE_BANDS)])
    if noisy:
        out += table(f"Hitters, current vs X = r * F plus Normal(0, {noise_sd:.3f}) scouting noise, {lab0} "
                     "(diagnostic: the outcome distribution models true development; a one-year observation also "
                     "carries the noise; all and age only).", splits(noisy)[:1 + len(AGE_BANDS)])
    out.append(f"\nHitters, potential: the model predicts no one-year change. Realized: cut {100 * rev['cut'] / n:.1f}%, "
               f"unchanged {100 * rev['flat'] / n:.1f}%, raised {100 * rev['raise'] / n:.1f}%; gap-weighted mean revision "
               f"{rev['sum'] / rev['gap']:+.4f} of the gap per year. No PIT exists for a point prediction.")
    out.append("\nHitters, one-year closure (share of the start gap closed in a year) vs the closure table's implied mean "
               "(closure_between(age, age + 1) of the leave-one-out prior):\n")
    out.append("| age | n | realized, gap-weighted | realized, top 1% trimmed (the rates' convention) | implied, held-out | "
               "realized / held-out | implied, as run | realized / as run |")
    out.append("|---|---|---|---|---|---|---|---|")
    trimmed = dev.rates_by_age(obs, spec, None)
    for a in sorted(real):
        xs = real[a]
        g = sum(x.grow / x.years for x in xs) / sum(x.gap for x in xs)
        t = trimmed[a].growth if a in trimmed else float("nan")
        cells = []
        for _, ages in sets:
            imp = dev.closure_between(ages, a, a + 1)
            cells.append(f"{imp:.4f} | " + (f"{g / imp:.2f}" if imp > 1e-9 else "-"))
        out.append(f"| {a} | {len(xs)} | {g:.4f} | {t:.4f} | {' | '.join(cells)} |")
    res = {"current": summarize(pits[lab0]), "current as run": summarize(pits[lab1])}
    if noisy:
        res["current noisy"] = summarize(noisy)
    return res


# ---------------------------------------------------------------------------
# Pitchers
# ---------------------------------------------------------------------------

def _rows_pit(pred: Sequence[float], x: float, tie: float) -> tuple[float, float]:
    n = len(pred)
    return sum(p < x - tie for p in pred) / n, sum(p <= x + tie for p in pred) / n


def run_pitchers(L: League, src: str, out: list[str]) -> dict[str, Any]:
    spec = MeasureSpec()
    c = dr.collect(L.conn, dr.PITCHER, scale=L.scale, spec=spec, switch_pairs=L.pairs)
    keep = [cyc for cyc in c.cycles if _month_ok(*cyc)]
    pop = {(x.pid, c.cycles[x.cycle]) for x in c.obs}
    space = (L.ctx.tool_weights or {}).get("pitcher_run_space") or {}
    mtool = space.get("movement_tool") if space.get("movement_tool") in ("hra", "movement") else "movement"
    rates = pitcher_tool_rates(None, PITCHER_TOOL_PRIOR, str(mtool), bands=K.PITCHER_JOINT_BANDS,
                               s0=K.DEVELOPMENT_BLEND_S0, min_players=K.DEVELOPMENT_MIN_PLAYERS,
                               break_sds=K.DEVELOPMENT_BREAK_SDS, joint_n=K.PITCHER_JOINT_N,
                               joint_min_obs=K.PITCHER_JOINT_MIN_OBS, leave_out=src)
    from statsplusplus.evaluation.service import pitcher_drawn_rates
    rate_sets = (("held-out (leave-one-out prior)", rates), ("as run (league blend, own seasons included)",
                                                             pitcher_drawn_rates(L.ctx)))
    tools = [dr.collect_tool(L.conn, t, scale=L.scale, cycles=keep, switch_pairs=L.pairs, spec=spec)[0]
             for t in ("stuff", str(mtool), "control")]
    idx = [{(x.pid, x.cycle): x for x in obs} for obs in tools]
    cur: dict[str, list[Pit]] = {lab: [] for lab, _ in rate_sets}
    pot: dict[str, list[Pit]] = {lab: [] for lab, _ in rate_sets}
    by_age: dict[int, list[tuple[float, float, float, float]]] = defaultdict(list)
    for key, s in idx[0].items():
        m, k = idx[1].get(key), idx[2].get(key)
        if m is None or k is None or (s.pid, keep[s.cycle]) not in pop:
            continue
        xs = (s, m, k)
        gaps = [x.gap for x in xs]
        tot = sum(gaps)
        rc = sum(x.grow for x in xs) / s.years
        rp = sum(x.cut for x in xs) / s.years
        season = c.seasons[c.cycles.index(keep[s.cycle])]
        lvk = L.level_in("pitching_stats", "outs", season).get(s.pid, "none")
        acc = L.acc.get(s.pid, "?")
        means = []
        for lab, rs in rate_sets:
            rows = rows_for_age(rs, s.age)
            if not rows:
                break
            pc = [sum(row[2 * t] * gaps[t] for t in range(3)) for row in rows]
            pp = [sum(row[2 * t + 1] * gaps[t] for t in range(3)) for row in rows]
            lo, hi = _rows_pit(pc, rc, TIE * tot)
            cur[lab].append(Pit(s.pid, lo, hi, s.age, lvk, acc))
            lo, hi = _rows_pit(pp, rp, TIE * tot)
            pot[lab].append(Pit(s.pid, lo, hi, s.age, lvk, acc))
            means.append(sum(pc) / len(pc))
        if len(means) == 2:
            by_age[s.age].append((rc, means[0], means[1], tot))
    lab0, lab1 = rate_sets[0][0], rate_sets[1][0]
    out.append(f"\nMovement tool {mtool}; cycles {', '.join(f'{a} -> {b}' for a, b in keep)}; "
               f"{len(cur[lab0])} player-years with a gap in all three tools.")
    out += table(f"Pitchers, current (summed stuff + movement + control points per year) vs the age's joint rows, {lab0}.",
                 splits(cur[lab0]))
    out += table(f"Pitchers, current vs the joint rows, {lab1} (all and age only).", splits(cur[lab1])[:1 + len(AGE_BANDS)])
    out += table(f"Pitchers, potential (summed potential points per year) vs the age's joint rows, {lab0}.", splits(pot[lab0]))
    out += table(f"Pitchers, potential vs the joint rows, {lab1} (all and age only).", splits(pot[lab1])[:1 + len(AGE_BANDS)])
    out.append("\nPitchers, one-year closure (summed current gain / summed start gap) vs the rows' mean:\n")
    out.append("| age | n | realized | implied, held-out | realized / held-out | implied, as run | realized / as run |")
    out.append("|---|---|---|---|---|---|---|")
    for a in sorted(by_age):
        v = by_age[a]
        tg = sum(t[3] for t in v)
        g = sum(t[0] for t in v) / tg
        cells = []
        for j in (1, 2):
            imp = sum(t[j] for t in v) / tg
            cells.append(f"{imp:.4f} | " + (f"{g / imp:.2f}" if abs(imp) > 1e-9 else "-"))
        out.append(f"| {a} | {len(v)} | {g:.4f} | {' | '.join(cells)} |")
    return {"current": summarize(cur[lab0]), "potential": summarize(pot[lab0]),
            "current as run": summarize(cur[lab1]), "potential as run": summarize(pot[lab1])}


# ---------------------------------------------------------------------------

def trigger(res: dict[str, dict[str, Any]], out: list[str]) -> None:
    out.append("\n## Trigger\n")
    out.append("Rows without a suffix are the held-out test (the rule applies to them); 'as run' uses in-sample means.\n")
    out.append("| type | vMLB > p90 (se) | PPL > p90 (se) | vMLB mean PIT | PPL mean PIT | top spread rule | closure-mean rule |")
    out.append("|---|---|---|---|---|---|---|")
    for typ in ("hitter current", "hitter current, as run", "hitter current + noise (diagnostic)", "pitcher current",
                "pitcher current, as run", "pitcher potential", "pitcher potential, as run"):
        v, p = res.get("vmlb", {}).get(typ), res.get("ppl", {}).get(typ)
        if not v or not p or not v.get("n") or not p.get("n"):
            continue
        tv, tp = v[">p90"][0], p[">p90"][0]
        mv, mp = v["mean_pit"][0], p["mean_pit"][0]
        if tv < .06 and tp < .06:
            spread = "mis-sized: top too wide (too few above p90)"
        elif tv > .14 and tp > .14:
            spread = "mis-sized: top too narrow (too many above p90)"
        else:
            spread = "not triggered"
        if mv < .45 and mp < .45:
            mean = "biased: realized below the predicted (closure mean too high)"
        elif mv > .55 and mp > .55:
            mean = "biased: realized above the predicted (closure mean too low)"
        else:
            mean = "not triggered"
        out.append(f"| {typ} | {100 * tv:.1f} ({100 * v['>p90'][1]:.1f}) | {100 * tp:.1f} ({100 * p['>p90'][1]:.1f}) | "
                   f"{mv:.3f} | {mp:.3f} | {spread} | {mean} |")
    out.append("| hitter potential | - | - | - | - | no PIT (point prediction) | - |")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--golden", default="golden-pos-Sc")
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "pp" / "dev_coverage.md"))
    args = ap.parse_args()
    out = [f"# Development-distribution coverage on {args.golden} (report only)",
           "\nDefinitions in the header of `dev_coverage.py`. Expected bin shares 10 / 40 / 40 / 10; mean PIT 0.5."]
    res: dict[str, dict[str, Any]] = {}
    for lg, src in LEAGUES:
        out.append(f"\n## {lg}")
        if src is None:
            out.append("\nNo usable year-apart cycle (reference only; not tested).")
            continue
        L = League(args.golden, lg)
        h = run_hitters(L, src, out)
        p = run_pitchers(L, src, out)
        res[lg] = {"hitter current": h["current"], "hitter current, as run": h["current as run"],
                   "pitcher current": p["current"], "pitcher current, as run": p["current as run"],
                   "pitcher potential": p["potential"], "pitcher potential, as run": p["potential as run"]}
        if "current noisy" in h:
            res[lg]["hitter current + noise (diagnostic)"] = h["current noisy"]
    trigger(res, out)
    Path(args.out).write_text("\n".join(out) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
