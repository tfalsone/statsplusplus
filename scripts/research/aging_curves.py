#!/usr/bin/env python3
"""Per-facet aging curves measured from ratings, within player (report + prototype input; finalization STATUS 3nn Step 1).

Reads golden copies (``--gold``, ``mode=ro``: ratings snapshots, run-space and pitcher-spine calibration, stored
evaluations through ``evaluation_store``) and, for fielding, the frozen baseline-s112 / live snapshot pair of STATUS 3mm
(``defense_longitudinal.Pair``). Ratings to 20-80 with ``norm_continuous``.

Population: players who are established in MLB at the window start (hitters >= 130 MLB PA, pitchers >= 30 MLB IP, in
the start season or the one before), aged 24-34 at the start (age at the snapshot). A player with no rating row (or no
roster spot in a primary-league organization, fielding pair) at the window end is carried as stalled (change 0, R-C1):
leaving MLB usually follows decline, so the stall understates it.

Windows: hitting, baserunning and pitching tools over the league's clean one-year cycles (D3: quiet-period cycles one
season apart within a month, engine-switch and unobservable-gap cycles excluded); fielding over the 3mm pair (vMLB 98
days, PPL 184 days; annualised, possibly seasonal). eMLB has no clean cycle and no fielding pair (reference: none).

Facets and their run values (the chain): bat = wRAA per 600 PA from the tool -> wOBA fit (contact, gap, power, eye);
baserunning = the calibrated speed curve (``facet_runs.baserunning_runs``, steal held at the start value); fielding =
``facet_runs.fielding_runs`` at the player's stored bucket; pitchers = the stuff / movement / control tools (movement =
the league's movement tool), turned into WAR through the spine (``pitcher_runs.peak_war``).

Curve: d(a) = the mean yearly change at age a (start age), runs per 600 PA (hitter facets) or 20-80 points per tool
(pitchers). Pooled = player-weighted vMLB + PPL; per league the D1 blend w x own + (1 - w) x pooled, w = S / (S + 2)
(S = learned seasons: vMLB 1, PPL 2); eMLB the pooled curve; leave-one-out (as-of copies, out of sample): vMLB the PPL
curve, PPL the vMLB curve, eMLB pooled. Peak age P = the first age >= 24 with d(a) <= 0. Multiplier: 1 at ages 25..P;
after P the cumulative change sum_{k=P}^{a-1} min(0, d(k)) (monotone non-increasing), expressed as a fraction of the
facet's share of the reference player's value: m_f(a) = 1 + cum_f(a) / (share_f x W_ref x runs_per_win), where W_ref =
the mean stored peak_war of the league's established hitters aged 26-28 (>= 400 PA in the last complete season) and
share_f = their mean positive facet run share as the value path weights it (``facet_runs_from_grades``); so for the
reference player the value path's facet blend reproduces the measured run decline in WAR. Pitchers: m(a) = spine WAR of
the reference tools plus the cumulative tool change over spine WAR of the reference tools (reference = the mean tools,
stamina and PBABIP of established SP / RP aged 26-28). Ages <= 24 keep the current tables' values; past 34 the current
table's shape continues from the measured value at 34. Floor 0.05.

    python3 scripts/research/aging_curves.py --gold golden-pos-H2 --out-dir D
writes D/aging_curves.md and D/curves/<league>.json (blended) and D/curves_loo/<league>.json (leave-one-out).
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import statistics as st
import sys
import zlib
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import defense_longitudinal as dl  # noqa: E402
import dev_coverage as dc  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.prospect_valuation import facet_runs_from_grades  # noqa: E402
from statsplusplus.evaluation import facet_runs as fr  # noqa: E402
from statsplusplus.evaluation import pitcher_runs as prn  # noqa: E402
from statsplusplus.evaluation.constants import AGING_PITCHER  # noqa: E402
from statsplusplus.evaluation.service import pitcher_run_space  # noqa: E402
from statsplusplus.models.development import MeasureSpec  # noqa: E402
from statsplusplus.utils.positions import load_positional_models  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
PRIMARY = ("vmlb", "ppl")
SEASONS = {"vmlb": 1, "ppl": 2}
AGES = range(24, 35)
FACETS = ("bat", "baserunning", "fielding")
PTOOLS = ("stuff", "movement", "control")
OLD = {"bat": fr.AGING_BAT, "baserunning": fr.AGING_BASERUNNING, "fielding": fr.AGING_DEFENSE,
       "SP": AGING_PITCHER, "RP": AGING_PITCHER}
N_BOOT = 300


def _ro(p: Path) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _age(dob: Optional[str], d: str) -> Optional[int]:
    if not dob:
        return None
    b, x = date.fromisoformat(str(dob)[:10]), date.fromisoformat(d)
    return x.year - b.year - ((x.month, x.day) < (b.month, b.day))


def _ci(vals: Sequence[float], seed: int) -> tuple[float, float, float]:
    if not vals:
        return float("nan"), float("nan"), float("nan")
    m = sum(vals) / len(vals)
    if len(vals) < 5:
        return m, float("nan"), float("nan")
    rng = random.Random(seed)
    n = len(vals)
    bs = sorted(sum(vals[int(rng.random() * n)] for _ in range(n)) / n for _ in range(N_BOOT))
    return m, bs[int(.05 * N_BOOT)], bs[int(.95 * N_BOOT) - 1]


class Lg:
    def __init__(self, gold: str, lg: str) -> None:
        self.lg = lg
        self.L = dc.League(gold, lg)
        self.ctx = self.L.ctx
        self.conn = _ro(BASE / gold / lg / "league.db")
        self.scale = self.L.scale
        self.rs = dict(self.ctx.run_space or {})
        self.pm = load_positional_models(self.ctx.weights)
        self.space = pitcher_run_space(self.ctx)
        self.recs = {int(r["player_id"]): r for r in store.evaluation_records(self.conn)}
        self.dob = {int(r[0]): r[1] for r in self.conn.execute("SELECT player_id, date_of_birth FROM players")}
        roles = ",".join(str(r) for r in dr._PITCHER_ROLES)
        self.is_p = {int(r[0]) for r in self.conn.execute(f"SELECT player_id FROM players WHERE role IN ({roles})")}
        self.pa: dict[tuple[int, int], float] = defaultdict(float)
        for r in self.conn.execute("SELECT player_id, year, SUM(pa) FROM mlb_batting_stats WHERE split_id=1 GROUP BY 1, 2"):
            self.pa[(int(r[0]), int(r[1]))] = float(r[2] or 0)
        self.ip: dict[tuple[int, int], float] = defaultdict(float)
        for r in self.conn.execute("SELECT player_id, year, SUM(ip) FROM mlb_pitching_stats WHERE split_id=1 GROUP BY 1, 2"):
            self.ip[(int(r[0]), int(r[1]))] = float(r[2] or 0)
        self.hist: dict[str, dict[int, dict[str, Optional[float]]]] = defaultdict(dict)
        for r in self.conn.execute("SELECT snapshot_date, player_id, cntct, gap, pow, eye, speed, stf, mov, ctrl, hra, "
                                   "pbabip, stm FROM ratings_history"):
            self.hist[str(r[0])][int(r[1])] = {k: (None if r[k] is None else norm_continuous(r[k], self.scale))
                                               for k in ("cntct", "gap", "pow", "eye", "speed", "stf", "mov", "ctrl", "hra",
                                                         "pbabip", "stm")}
        self.mov_key = "hra" if self.space is not None and self.space.movement_tool == "hra" else "mov"
        self.steal = {int(r[0]): (None if r[1] is None else norm_continuous(r[1], self.scale))
                      for r in self.conn.execute("SELECT player_id, steal FROM latest_ratings")}
        self.cycles: list[tuple[str, str]] = []
        if self.L.fit:
            c = dr.collect(self.L.conn, dr.HITTER, scale=self.scale, woba_fit=self.L.fit, spec=MeasureSpec(),
                           switch_pairs=self.L.pairs)
            self.cycles = [cy for cy in c.cycles if dc._month_ok(*cy)]

    def established(self, pid: int, year: int, pitcher: bool) -> bool:
        if pitcher:
            return self.ip[(pid, year)] >= 30 or self.ip[(pid, year - 1)] >= 30
        return self.pa[(pid, year)] >= 130 or self.pa[(pid, year - 1)] >= 130

    def bat(self, t: dict[str, Optional[float]]) -> Optional[float]:
        fit = self.L.fit
        if not fit or any(t[k] is None for k in ("cntct", "gap", "pow", "eye")):
            return None
        w = fit[0] + fit[1] * t["cntct"] + fit[2] * t["gap"] + fit[3] * t["pow"] + fit[4] * t["eye"]  # type: ignore[operator]
        return float(w) * 600.0 / float(self.rs.get("woba_scale", 1.28))

    def br(self, speed: Optional[float], steal: Optional[float]) -> Optional[float]:
        if speed is None:
            return None
        return fr.baserunning_runs({"speed": speed, "steal": steal}, self.rs.get("br_curve"))

    def changes(self) -> dict[str, list[tuple[int, int, float]]]:
        """Per facet / pitcher tool: (pid, start age, yearly change) over the clean cycles; stalled players change 0."""
        out: dict[str, list[tuple[int, int, float]]] = defaultdict(list)
        for d0, d1 in self.cycles:
            yrs = (date.fromisoformat(d1) - date.fromisoformat(d0)).days / 365.25
            y0 = int(d0[:4])
            a0, a1 = self.hist[d0], self.hist[d1]
            for p, x in a0.items():
                age = _age(self.dob.get(p), d0)
                if age is None or not 24 <= age <= 34:
                    continue
                pit = p in self.is_p
                if not self.established(p, y0, pit):
                    continue
                y = a1.get(p)
                if pit:
                    for tl, k in (("stuff", "stf"), ("movement", self.mov_key), ("control", "ctrl")):
                        if x[k] is None:
                            continue
                        ch = (y[k] - x[k]) / yrs if y is not None and y[k] is not None else 0.0  # type: ignore[operator]
                        out[f"P_{tl}"].append((p, age, ch))
                else:
                    b0 = self.bat(x)
                    if b0 is not None:
                        b1 = self.bat(y) if y is not None else None
                        out["bat"].append((p, age, (b1 - b0) / yrs if b1 is not None else 0.0))
                    steal = self.steal.get(p)          # history keeps no steal rating: held at the latest value
                    r0 = self.br(x["speed"], steal)
                    if r0 is not None:
                        r1 = self.br(y["speed"], steal) if y is not None else None
                        out["baserunning"].append((p, age, (r1 - r0) / yrs if r1 is not None else 0.0))
        return out

    def fielding(self) -> list[tuple[int, int, float]]:
        """Fielding runs change per year over the 3mm pair, established hitters at the stored bucket (vMLB, PPL)."""
        paths = {x[0]: (x[2], x[3]) for x in dl.PAIRS}
        if self.lg not in paths:
            return []
        pr = dl.Pair(*paths[self.lg])
        y0 = int(pr.a.date[:4])
        out = []
        for o in pr.obs:
            if not 24 <= o["age"] <= 34 or not self.established(o["pid"], y0, False):
                continue
            rec = self.recs.get(o["pid"])
            if rec is None or rec["bucket"] in ("SP", "RP"):
                continue
            b = rec["bucket"]
            t0 = dict(o["t0"])
            t1 = {t: t0[t] + o["win"][t] for t in dl.TOOLS}
            f0 = fr.fielding_runs(t0, b, self.rs.get("def_curve"), self.pm)
            f1 = fr.fielding_runs(t1, b, self.rs.get("def_curve"), self.pm)
            out.append((o["pid"], o["age"], (f1 - f0) * 365.25 / pr.days))
        return out


# ---------------------------------------------------------------------------
# reference player and curves
# ---------------------------------------------------------------------------

def last_complete(lg: Lg) -> int:
    tot: dict[int, float] = defaultdict(float)
    for (_, y), v in lg.pa.items():
        tot[y] += v
    med = st.median(tot.values())
    return max(y for y, v in tot.items() if v >= 0.9 * med)


def reference(lg: Lg) -> dict[str, Any]:
    y = last_complete(lg)
    hit, sp, rp = [], [], []
    lr = {int(r["player_id"]): dict(r) for r in lg.conn.execute("SELECT * FROM latest_ratings")}
    for p, r in lg.recs.items():
        if r["age"] is None or not 26 <= r["age"] <= 28 or p not in lr:
            continue
        if r["bucket"] in ("SP", "RP"):
            if lg.ip[(p, y)] >= (100 if r["bucket"] == "SP" else 40):
                (sp if r["bucket"] == "SP" else rp).append(p)
        elif lg.pa[(p, y)] >= 400:
            hit.append(p)
    shares = {f: 0.0 for f in FACETS}
    for p in hit:
        x = lr[p]
        f = facet_runs_from_grades(x["offensive_grade"], x["baserunning_value"], x["defensive_value"]) or {}
        v = {"bat": max(0.0, f.get("bat_runs", 0.0)), "baserunning": max(0.0, f.get("baserunning_runs", 0.0)),
             "fielding": max(0.0, f.get("fielding_runs", 0.0))}
        s = sum(v.values())
        for k in FACETS:
            shares[k] += (v[k] / s if s > 0 else (1.0 if k == "bat" else 0.0)) / max(1, len(hit))
    w_ref = st.mean(float(lg.recs[p]["peak_war"] or 0) for p in hit) if hit else float("nan")

    def ptools(ps: list[int]) -> Optional[dict[str, float]]:
        if not ps:
            return None
        n = lambda v: norm_continuous(v, lg.scale)  # noqa: E731
        mv = "hra" if lg.mov_key == "hra" else "mov"
        rows = [lr[p] for p in ps if all(lr[p][k] is not None for k in ("stf", mv, "ctrl"))]
        if not rows:
            return None
        return {"stuff": st.mean(n(x["stf"]) for x in rows), "movement": st.mean(n(x[mv]) for x in rows),
                "control": st.mean(n(x["ctrl"]) for x in rows),
                "pbabip": st.mean(n(x["pbabip"]) for x in rows if x["pbabip"] is not None) if any(x["pbabip"] is not None for x in rows) else None,
                "stamina": st.mean(n(x["stm"]) for x in rows if x["stm"] is not None)}
    return {"season": y, "n_hit": len(hit), "w_ref": w_ref, "shares": shares,
            "rpw": float((lg.rs.get("anchor") or {}).get("runs_per_win", 9.5)),
            "SP": ptools(sp), "RP": ptools(rp), "n_sp": len(sp), "n_rp": len(rp)}


def by_age(rows: Sequence[tuple[int, int, float]]) -> dict[int, tuple[float, int]]:
    acc: dict[int, list[float]] = defaultdict(list)
    for _, a, v in rows:
        acc[a].append(v)
    return {a: (st.mean(v), len(v)) for a, v in acc.items()}


def blend(own: dict[int, tuple[float, int]], pooled: dict[int, tuple[float, int]], w: float) -> dict[int, float]:
    out = {}
    for a in AGES:
        p = pooled.get(a, (0.0, 0))[0]
        o = own.get(a)
        out[a] = (w * o[0] + (1 - w) * p) if o is not None and o[1] >= 10 else p
    return out


def peak_age(d: dict[int, float]) -> int:
    return next((a for a in AGES if d[a] <= 0), 34)


def _extend(m: dict[int, float], old: dict[int, float]) -> dict[int, float]:
    """Ages <= 24 from the current table; 35+ the current table's shape from the measured value at 34; floor 0.05."""
    out = {a: float(fr._aging_mult(a, old)) for a in range(16, 25)}
    out.update({a: max(0.05, v) for a, v in m.items() if 25 <= a <= 34})
    o34 = fr._aging_mult(34, old)
    for a in range(35, 43):
        out[a] = max(0.05, out[34] * fr._aging_mult(a, old) / o34) if o34 > 0 else 0.05
    return out


def hitter_curve(d: dict[int, float], share: float, ref: dict[str, Any], old: dict[int, float]) -> tuple[dict[int, float], int]:
    P = peak_age(d)
    denom = max(1e-6, share * ref["w_ref"] * ref["rpw"])
    m: dict[int, float] = {}
    cum = 0.0
    for a in range(25, 35):
        if a > P:
            cum += min(0.0, d[a - 1])
        m[a] = 1.0 + cum / denom if share > 0.01 else 1.0
    return _extend(m, old), P


def pitcher_curve(lg: Lg, dts: dict[str, dict[int, float]], role: str, ref: dict[str, Any]) -> tuple[dict[int, float], int]:
    tools = ref.get(role)
    if lg.space is None or tools is None:
        return {a: float(fr._aging_mult(a, AGING_PITCHER)) for a in range(16, 43)}, 27
    sp = role == "SP"

    def W(delta: dict[str, float]) -> float:
        t = {k: min(80.0, max(20.0, tools[k] + delta.get(k, 0.0))) for k in PTOOLS}
        return float(prn.peak_war(lg.space, {**t, "pbabip": tools["pbabip"]}, sp, tools["stamina"]))
    base = W({})
    dW = {a: W({k: dts[k][a] for k in PTOOLS}) - base for a in AGES}
    P = next((a for a in AGES if dW[a] <= 0), 34)
    m: dict[int, float] = {}
    cum = {k: 0.0 for k in PTOOLS}
    run = 1.0
    for a in range(25, 35):
        if a > P:
            for k in PTOOLS:
                cum[k] += dts[k][a - 1]
        v = W(cum) / base if base > 0 else 1.0
        run = min(run, v)
        m[a] = run
    return _extend(m, AGING_PITCHER), P


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def _cell(rows: Sequence[tuple[int, int, float]], a: int, seed: str, fmt: str = "{:+.2f}") -> str:
    v = [x[2] for x in rows if x[1] == a]
    if len(v) < 10:
        return f"n {len(v)}"
    m, lo, hi = _ci(v, zlib.crc32(seed.encode()))
    return f"{fmt.format(m)} [{fmt.format(lo)}, {fmt.format(hi)}] n {len(v)}"


def build(gold: str, out_dir: Path) -> list[str]:
    lgs = {lg: Lg(gold, lg) for lg, _ in LEAGUES}
    ch: dict[str, dict[str, list[tuple[int, int, float]]]] = {}
    for lg, L in lgs.items():
        c = L.changes()
        c["fielding"] = L.fielding()
        ch[lg] = c
    keys = list(FACETS) + [f"P_{t}" for t in PTOOLS]
    pooled_rows = {k: [x for lg in PRIMARY for x in ch[lg].get(k, [])] for k in keys}
    pooled = {k: by_age(pooled_rows[k]) for k in keys}
    refs = {lg: reference(L) for lg, L in lgs.items()}
    out = ["# Step 1: aging curves measured from ratings, within player (report)", "",
           "Definitions in the header of `aging_curves.py`. Hitter facets: runs per 600 PA per year; pitcher tools: 20-80 "
           "points per year; [90% CI by player bootstrap]; stalled players (no row at the window end) count as 0.", ""]
    out += ["## Windows and reference players", "", "| league | clean one-year cycles (bat, baserunning, pitchers) | fielding pair | "
            "reference hitters (26-28, >= 400 PA): n, mean peak_war, facet shares bat / br / fld | reference SP / RP (n) |",
            "|---|---|---|---|---|"]
    for lg, label in LEAGUES:
        L, r = lgs[lg], refs[lg]
        fp = {x[0]: x for x in dl.PAIRS}.get(lg)
        out.append(f"| {label} | {', '.join(f'{a} -> {b}' for a, b in L.cycles) or 'none'} | "
                   f"{'s112 -> live copy' if fp else 'none'} | {r['n_hit']}, {r['w_ref']:.2f}, "
                   f"{r['shares']['bat']:.2f} / {r['shares']['baserunning']:.2f} / {r['shares']['fielding']:.2f} | "
                   f"{r['n_sp']} / {r['n_rp']} |")
    out.append("")
    curves: dict[str, dict[str, Any]] = {}
    loo: dict[str, dict[str, Any]] = {}
    for lg, _ in LEAGUES:
        w = SEASONS[lg] / (SEASONS[lg] + 2) if lg in PRIMARY else 0.0
        own = {k: by_age(ch[lg].get(k, [])) for k in keys}
        other = {k: by_age(ch["ppl" if lg == "vmlb" else "vmlb"].get(k, [])) for k in keys} if lg in PRIMARY else pooled
        for tag, dsrc in (("blend", {k: blend(own[k], pooled[k], w) if lg in PRIMARY else blend({}, pooled[k], 0.0)
                                     for k in keys}),
                          ("loo", {k: blend(other[k], pooled[k], 1.0) if lg in PRIMARY else blend({}, pooled[k], 0.0)
                                   for k in keys})):
            r = refs[lg]
            hc, peaks = {}, {}
            for f in FACETS:
                hc[f], peaks[f] = hitter_curve(dsrc[f], r["shares"][f], r, OLD[f])
            # whole-hitter curve (what the prototype applies): the facets' run changes are additive, so the reference
            # player's WAR multiplier is 1 + sum_f cum_f(a) / (W_ref x runs_per_win); ages <= 24 from the current blend
            tot: dict[int, float] = {}
            cumf = {f: 0.0 for f in FACETS}
            for a in range(25, 35):
                for f in FACETS:
                    if a > peaks[f]:
                        cumf[f] += min(0.0, dsrc[f][a - 1])
                tot[a] = 1.0 + sum(cumf.values()) / max(1e-6, r["w_ref"] * r["rpw"])
            cur_blend = {a: sum(r["shares"][f] * fr._aging_mult(a, OLD[f]) for f in FACETS) for a in range(16, 43)}
            hc_total = _extend(tot, cur_blend)
            pc = {}
            for role in ("SP", "RP"):
                pc[role], peaks[role] = pitcher_curve(lgs[lg], {t: dsrc[f"P_{t}"] for t in PTOOLS}, role, r)
            obj = {"source": f"aging_curves.py ({tag}; w_own {w:.2f})", "hitter": {f: {str(a): round(v, 4) for a, v in hc[f].items()}
                                                                                  for f in FACETS},
                   "hitter_total": {str(a): round(v, 4) for a, v in hc_total.items()},
                   "pitcher": {ro: {str(a): round(v, 4) for a, v in pc[ro].items()} for ro in ("SP", "RP")},
                   "peak": peaks, "d": {k: {str(a): round(v, 4) for a, v in dsrc[k].items()} for k in keys}}
            (curves if tag == "blend" else loo)[lg] = obj
    for sub, src in (("curves", curves), ("curves_loo", loo)):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
        for lg, obj in src.items():
            (out_dir / sub / f"{lg}.json").write_text(json.dumps(obj, indent=1))
    # tables
    for k, title in (("bat", "Bat (runs / 600 PA a year)"), ("baserunning", "Baserunning (runs / 600 PA a year)"),
                     ("fielding", "Fielding (runs / 600 PA a year; 3mm pair, annualised)"),
                     ("P_stuff", "Pitchers: stuff (points a year)"), ("P_movement", "Pitchers: movement tool (points a year)"),
                     ("P_control", "Pitchers: control (points a year)")):
        out += [f"## {title}", "", "| age | pooled vMLB + PPL | vMLB own | PPL own | eMLB (ref) own |", "|---|---|---|---|---|"]
        for a in AGES:
            out.append(f"| {a} | {_cell(pooled_rows[k], a, f'p{k}{a}')} | {_cell(ch['vmlb'].get(k, []), a, f'v{k}{a}')} | "
                       f"{_cell(ch['ppl'].get(k, []), a, f'q{k}{a}')} | {_cell(ch['emlb'].get(k, []), a, f'e{k}{a}')} |")
        out.append("")
    out += ["## Multipliers (D1-blended; 1 = the facet's value at its peak age) beside the current tables", ""]
    for f, old in (("bat", "AGING_BAT"), ("baserunning", "AGING_BASERUNNING"), ("fielding", "AGING_DEFENSE")):
        out += [f"### {f} (peak age: vMLB {curves['vmlb']['peak'][f]}, PPL {curves['ppl']['peak'][f]}, eMLB {curves['emlb']['peak'][f]})", "",
                f"| age | vMLB | PPL | eMLB (ref) | {old} (rebased to its peak) |", "|---|---|---|---|---|"]
        for a in range(24, 36):
            out.append(f"| {a} | " + " | ".join(f"{curves[lg]['hitter'][f][str(a)]:.2f}" for lg, _ in LEAGUES) +
                       f" | {fr._aging_mult(a, OLD[f]):.2f} |")
        out.append("")
    for role in ("SP", "RP"):
        out += [f"### pitchers, {role} (peak age: vMLB {curves['vmlb']['peak'][role]}, PPL {curves['ppl']['peak'][role]})", "",
                "| age | vMLB | PPL | eMLB (ref) | AGING_PITCHER |", "|---|---|---|---|---|"]
        for a in range(24, 36):
            out.append(f"| {a} | " + " | ".join(f"{curves[lg]['pitcher'][role][str(a)]:.2f}" for lg, _ in LEAGUES) +
                       f" | {fr._aging_mult(a, AGING_PITCHER):.2f} |")
        out.append("")
    out += ["## Implied total for the reference hitter: 1 + sum of the facets' cumulative run change / (W_ref x runs per "
            "win), the curve the prototype applies (`hitter_total`), beside the current facet blend at the reference shares", "",
            "The per-facet multipliers above are exact only at the reference shares: the measured change is additive in runs, so "
            "a multiplier on a facet's share would age a bat-only hitter about 1 / share_bat (~2.4x) too fast. The prototype "
            "therefore applies the whole-hitter curve.", "", "| age | vMLB new / current blend | PPL new / current blend | eMLB (ref) new / current | AGING_HITTER |",
            "|---|---|---|---|---|"]
    from statsplusplus.evaluation.constants import AGING_HITTER
    for a in range(24, 36):
        cells = []
        for lg, _ in LEAGUES:
            s = refs[lg]["shares"]
            new = curves[lg]["hitter_total"][str(a)]
            cur = sum(s[f] * fr._aging_mult(a, OLD[f]) for f in FACETS)
            cells.append(f"{new:.2f} / {cur:.2f}")
        out.append(f"| {a} | " + " | ".join(cells) + f" | {fr._aging_mult(a, AGING_HITTER):.2f} |")
    out.append("")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--gold", default="golden-pos-H2")
    ap.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    (a.out_dir / "aging_curves.md").write_text("\n".join(build(a.gold, a.out_dir)) + "\n")
    print(a.out_dir / "aging_curves.md", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
