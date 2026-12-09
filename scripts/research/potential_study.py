#!/usr/bin/env python3
"""Where top-end potentials go: scale drift, the age profile of high potentials, raises against growth, and the draft
boundary (report only; finalization STATUS 3kk Steps 2-5).

Reads frozen golden copies (``--gold``; ``mode=ro``): ratings snapshots through ``development_rates._History`` (the D3
measurement's loader: hitters' bat unit = the league's tool -> wOBA fit, plus the hitting tools' mean in 20-80 points;
pitchers' mean stuff / movement / control points), the measurement's cycles and exclusions (engine-switch pairs and
unobservable gaps), stored evaluations through ``evaluation_store``. The game's own overall / potential columns are not
used (empty in PPL, not on the 20-80 scale in vMLB). One markdown file per section under ``--out-dir``:

drift    Established MLB players aged 26-31 at the pair start with >= 400 MLB PA (hitters) / >= 100 IP (pitchers) in the
         season of each snapshot: mean change in current and potential per tool (20-80 points) and in the type's unit, for
         every adjacent snapshot pair the measurement does not exclude, summed over the chain, and per one-year cycle; 90%
         CI by player bootstrap. The aging expectation: the aging tables (``AGING_HITTER`` / ``AGING_PITCHER``) hold WAR
         flat through 28 and lower it 3-9% a year at 29-31, so the 26-28 subgroup is reported separately with expectation 0,
         and for any established player potential should follow current (gap about 0). Also the league-wide mean
         potential (points) at each age 18-24 per snapshot. Then the framed re-measurement: the prospect revision rows'
         65+ band (composite ceiling at the cycle start, as §3ii) with the Phase 1 MLB-regular frame subtracted
         (``MeasureSpec(frame=True)``, regulars 26-31), and Griffin's (eMLB 57516) projected potential composite at 27 from
         the league's own chained rates, framed and unframed.
profile  Per snapshot: players by age (18-30) with potential and with current >= 55 / 60 / 65 / 70 (mean-tool points;
         hitters and pitchers), the universe being every rated player at the snapshot except those now in a co-resident
         league's organization (history keeps no team). At the latest snapshot, the age-25 high potentials split into
         present at the earliest snapshot with the same potential then, present with a lower one (raised), and absent
         (later entrants).
raises   Clean one-year cycles, prospects 18-25 (the measurement's observations): P(potential raised >= 3 points) and mean
         potential change by one-year current change (<= 0, 0-3, 3-6, >= 6 points) x starting gap (< 5, 5-10, >= 10
         points); hitters and pitchers. Cross-year (PPL): adjacent non-excluded windows of >= 180 days each; year-1 growth
         band against year-2 raises.
boundary Primary-league draftees of the last two drafts with a snapshot before the draft: potential (points) at the first
         snapshot, after each adjacent step, and now; per step the mean change of draftees against age-matched undrafted
         prospects at the same step (ages 17-22); the post-boundary yearly revision (unit share of the gap) against the
         league's chained revision rate at the same age; by slot band.

    python3 scripts/research/potential_study.py --gold golden-pos-H2 --out-dir F [--sections drift profile raises boundary]
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_coverage as dc  # noqa: E402
import star_trace as tr  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.db import ORG_ID_SQL  # noqa: E402
from statsplusplus.evaluation import development as dev  # noqa: E402
from statsplusplus.evaluation.constants import DEVELOPMENT_LAST_AGE  # noqa: E402
from statsplusplus.models.development import MeasureSpec  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
TOOLS = {"H": ("cntct", "gap", "pow", "eye"), "P": ("stf", "mov", "ctrl")}
GRIFFIN = (57516, 18, 42.0, 73.0)          # pid, age, current tool grade, evaluated ceiling (eMLB)
N_BOOT = 200


def _ro(p: Path) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _age(dob: Optional[str], d: str) -> Optional[int]:
    if not dob:
        return None
    b, x = date.fromisoformat(str(dob)[:10]), date.fromisoformat(d)
    return x.year - b.year - ((x.month, x.day) < (b.month, b.day))


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _mean_ci(vals: Sequence[tuple[int, float]], seed: int = 1) -> tuple[float, float, float]:
    """Mean of (pid, value) and a 90% CI by player bootstrap."""
    if not vals:
        return float("nan"), float("nan"), float("nan")
    by: dict[int, list[float]] = defaultdict(list)
    for p, v in vals:
        by[p].append(v)
    pids = list(by)
    m = sum(v for _, v in vals) / len(vals)
    if len(pids) < 5:
        return m, float("nan"), float("nan")
    rng = random.Random(seed)
    bs = []
    for _ in range(N_BOOT):
        xs = [v for _ in pids for v in by[pids[int(rng.random() * len(pids))]]]
        bs.append(sum(xs) / len(xs))
    bs.sort()
    return m, bs[int(.05 * N_BOOT)], bs[int(.95 * N_BOOT) - 1]


def _wci(rows: Sequence[tuple[int, float, float]], seed: int = 9) -> tuple[float, float, float]:
    """Gap-weighted share sum(change) / sum(gap) of (pid, change, gap) rows (the rows' mean), 90% CI by player bootstrap."""
    def share(xs: Sequence[tuple[int, float, float]]) -> float:
        g = sum(x[2] for x in xs)
        return sum(x[1] for x in xs) / g if g else float("nan")
    by: dict[int, list[tuple[int, float, float]]] = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    pids = list(by)
    m = share(rows)
    if len(pids) < 5:
        return m, float("nan"), float("nan")
    rng = random.Random(seed)
    bs = sorted(share([x for _ in pids for x in by[pids[int(rng.random() * len(pids))]]]) for _ in range(N_BOOT))
    return m, bs[int(.05 * N_BOOT)], bs[int(.95 * N_BOOT) - 1]


def _cell(t: tuple[float, float, float], fmt: str = "{:+.2f}") -> str:
    m, lo, hi = t
    return fmt.format(m) + ("" if lo != lo else f" [{fmt.format(lo)}, {fmt.format(hi)}]")


class Lg:
    def __init__(self, gold: str, lg: str) -> None:
        self.lg = lg
        self.L = dc.League(gold, lg)
        self.conn = _ro(BASE / gold / lg / "league.db")
        self.scale = self.L.scale
        self.h = {"H": dr._History(self.L.conn, dr.HITTER, self.scale, self.L.fit, self.L.pairs),
                  "P": dr._History(self.L.conn, dr.PITCHER, self.scale, None, self.L.pairs)}
        self.dob = {int(r[0]): r[1] for r in self.conn.execute("SELECT player_id, date_of_birth FROM players")}
        self.orgs = tr.primary_orgs(self.conn)
        self.foreign = {int(r[0]) for r in self.conn.execute(
            f"SELECT p.player_id, {ORG_ID_SQL} FROM players p WHERE COALESCE(p.team_id, 0) != 0")
            if r[1] is not None and int(r[1]) not in self.orgs}
        self.pa = self._qual("SELECT player_id, year, SUM(pa) FROM mlb_batting_stats WHERE split_id=1 GROUP BY 1, 2", 400)
        self.ip = self._qual("SELECT player_id, year, SUM(ip) FROM mlb_pitching_stats WHERE split_id=1 GROUP BY 1, 2", 100)
        self._tools: dict[str, dict[str, dict[int, tuple[list[float], list[float]]]]] = {}

    def _qual(self, sql: str, thr: float) -> dict[int, set[int]]:
        out: dict[int, set[int]] = defaultdict(set)
        for p, y, q in self.conn.execute(sql):
            if q is not None and float(q) >= thr:
                out[int(y)].add(int(p))
        return out

    def tools(self, k: str) -> dict[str, dict[int, tuple[list[float], list[float]]]]:
        """Per snapshot, per player: current and potential 20-80 points of the type's tools (players of the type only)."""
        if k not in self._tools:
            cols = TOOLS[k]
            sel = ", ".join(list(cols) + [f"pot_{c}" for c in cols])
            ids = set(self.h[k].dob)
            out: dict[str, dict[int, tuple[list[float], list[float]]]] = defaultdict(dict)
            for r in self.conn.execute(f"SELECT snapshot_date, player_id, {sel} FROM ratings_history"):
                pid = int(r[1])
                if pid not in ids:
                    continue
                vals = [norm_continuous(x, self.scale) for x in r[2:]]
                if any(v is None for v in vals):
                    continue
                f = [float(v) for v in vals if v is not None]
                out[str(r[0])][pid] = (f[:len(cols)], f[len(cols):])
            self._tools[k] = out
        return self._tools[k]

    def ok(self, d0: str, d1: str, k: str) -> bool:
        return self.h[k].exclusion_reason(d0, d1) is None and (d0, d1) not in self.h[k].switch_pairs


# ---------------------------------------------------------------------------
# drift
# ---------------------------------------------------------------------------

def _group(lg: Lg, k: str, d0: str, d1: str, lo: int, hi: int) -> list[int]:
    q = lg.pa if k == "H" else lg.ip
    t = lg.tools(k)
    y0, y1 = int(d0[:4]), int(d1[:4])
    return [p for p in t[d0] if p in t[d1] and p in q.get(y0, ()) and p in q.get(y1, ())
            and lo <= (_age(lg.dob.get(p), d0) or 0) <= hi]


def section_drift(gold: str) -> list[str]:
    out = ["# Step 2: scale drift (frame test; report only)", "",
           "Definitions in the header of `potential_study.py` (section drift). Changes in 20-80 points (tools) and in the type's "
           "unit (hitters: bat-unit wOBA x 1000; pitchers: mean points); 90% CI by player bootstrap. Expectation: 0 for the "
           "26-28 subgroup (aging tables flat through 28) and, for potential, the same as current (established gap about 0).", ""]
    for code, label in LEAGUES:
        lg = Lg(gold, code)
        out += [f"## {label}", ""]
        for k, kname in (("H", "hitters"), ("P", "pitchers")):
            t = lg.tools(k)
            h = lg.h[k]
            dates = sorted(t)
            pairs = [(a, b) for a, b in zip(dates, dates[1:]) if lg.ok(a, b, k)]
            skipped = [(a, b) for a, b in zip(dates, dates[1:]) if not lg.ok(a, b, k)]
            cols = TOOLS[k]
            out += [f"### {kname}: adjacent pairs (summed over {len(pairs)} kept pairs; excluded: "
                    + (", ".join(f"{a} -> {b}" for a, b in skipped) or "none") + ")", "",
                    "| ages | pairs | player-pairs | " + " | ".join(f"{c} cur / pot" for c in cols) + " | unit cur / pot |",
                    "|---|---|---|" + "---|" * (len(cols) + 1)]
            for lo_, hi_ in ((26, 31), (26, 28)):
                tot_c = [0.0] * len(cols)
                tot_p = [0.0] * len(cols)
                var_c = [0.0] * len(cols)
                var_p = [0.0] * len(cols)
                uc = up = uvc = uvp = 0.0
                n_pp = 0
                for a, b in pairs:
                    g = _group(lg, k, a, b, lo_, hi_)
                    if len(g) < 5:
                        continue
                    n_pp += len(g)
                    for i in range(len(cols)):
                        dcur = [t[b][p][0][i] - t[a][p][0][i] for p in g]
                        dpot = [t[b][p][1][i] - t[a][p][1][i] for p in g]
                        tot_c[i] += st.mean(dcur)
                        tot_p[i] += st.mean(dpot)
                        var_c[i] += st.pvariance(dcur) / len(dcur)
                        var_p[i] += st.pvariance(dpot) / len(dpot)
                    gg = [p for p in g if p in h.snaps[a] and p in h.snaps[b]]
                    if gg:
                        sc_ = 1000.0 if k == "H" else 1.0
                        dc_ = [sc_ * (h.snaps[b][p].c - h.snaps[a][p].c) for p in gg]
                        dp_ = [sc_ * (h.snaps[b][p].p - h.snaps[a][p].p) for p in gg]
                        uc += st.mean(dc_)
                        up += st.mean(dp_)
                        uvc += st.pvariance(dc_) / len(dc_)
                        uvp += st.pvariance(dp_) / len(dp_)
                z = 1.645
                cells = [f"{tot_c[i]:+.2f}±{z * var_c[i] ** .5:.2f} / {tot_p[i]:+.2f}±{z * var_p[i] ** .5:.2f}" for i in range(len(cols))]
                out.append(f"| {lo_}-{hi_} | {len(pairs)} | {n_pp} | " + " | ".join(cells)
                           + f" | {uc:+.1f}±{z * uvc ** .5:.1f} / {up:+.1f}±{z * uvp ** .5:.1f} |")
            span = f"{pairs[0][0]} -> {pairs[-1][1]}" if pairs else "-"
            out += ["", f"Span of the chain: {span}. ± is the 90% half-width (pair means independent).", ""]
            # per one-year cycle
            cyc = [c for c in dr.annual_cycles(dates) if lg.ok(*c, k) and dc._month_ok(*c)]
            if cyc:
                out += [f"{kname}, one-year cycles (26-31; unit change and mean-tool change, current / potential):", "",
                        "| cycle | n | unit current | unit potential | mean tools current | mean tools potential |",
                        "|---|---|---|---|---|---|"]
                for a, b in cyc:
                    g = [p for p in _group(lg, k, a, b, 26, 31) if p in h.snaps[a] and p in h.snaps[b]]
                    if len(g) < 5:
                        continue
                    sc_ = 1000.0 if k == "H" else 1.0
                    out.append(f"| {a} -> {b} | {len(g)} | "
                               f"{_cell(_mean_ci([(p, sc_ * (h.snaps[b][p].c - h.snaps[a][p].c)) for p in g], 1), '{:+.1f}')} | "
                               f"{_cell(_mean_ci([(p, sc_ * (h.snaps[b][p].p - h.snaps[a][p].p)) for p in g], 2), '{:+.1f}')} | "
                               f"{_cell(_mean_ci([(p, st.mean(t[b][p][0]) - st.mean(t[a][p][0])) for p in g], 3))} | "
                               f"{_cell(_mean_ci([(p, st.mean(t[b][p][1]) - st.mean(t[a][p][1])) for p in g], 4))} |")
                out.append("")
                # age gradient: aging steepens with age, a scale drift does not (all one-year cycles pooled, regulars 24-33)
                out += [f"{kname}, one-year cycles pooled, by age at the cycle start (qualified in both seasons): mean change in "
                        "mean-tool points, current / potential", "", "| age | player-cycles | current | potential |", "|---|---|---|---|"]
                for a_ in range(24, 34):
                    vc: list[tuple[int, float]] = []
                    vp: list[tuple[int, float]] = []
                    for a, b in cyc:
                        for p in _group(lg, k, a, b, a_, a_):
                            vc.append((p, st.mean(t[b][p][0]) - st.mean(t[a][p][0])))
                            vp.append((p, st.mean(t[b][p][1]) - st.mean(t[a][p][1])))
                    if len(vc) >= 10:
                        out.append(f"| {a_} | {len(vc)} | {_cell(_mean_ci(vc, 10))} | {_cell(_mean_ci(vp, 11))} |")
                out.append("")
            # league-wide mean potential by age, per snapshot
            out += [f"{kname}: league-wide mean potential (mean-tool points) by age, per snapshot (players now in a co-resident "
                    "league's organization left out):", "", "| snapshot | " + " | ".join(str(a) for a in range(18, 25)) + " |",
                    "|---|" + "---|" * 7]
            for d in dates:
                row = []
                for a_ in range(18, 25):
                    v = [st.mean(t[d][p][1]) for p in t[d] if p not in lg.foreign and _age(lg.dob.get(p), d) == a_]
                    row.append(f"{st.mean(v):.1f}" if v else "-")
                out.append(f"| {d} | " + " | ".join(row) + " |")
            out.append("")
        # framed re-measurement of the hitter revision rows (primary leagues only)
        out += _framed(lg, label)
    return out


def _framed(lg: Lg, label: str) -> list[str]:
    node = (lg.L.ctx.development_rates or {}).get("hitters") or {}
    if node.get("status") != "learned":
        return [f"Framed re-measurement: {label} has no learned hitter seasons (runs on the prior).", ""]
    cycles = [(x["start"], x["end"]) for x in node["cycles"]]
    out = ["### Hitter revision rows with the MLB-regular frame subtracted (regulars 26-31)", "",
           "| measurement | 65+ band revision share (n) | all 17-21 revision share | Griffin's potential composite at 27 "
           "(own chained rates) |", "|---|---|---|---|"]
    for lab, spec in (("as measured", MeasureSpec()), ("framed", MeasureSpec(frame=True, frame_min_age=26, frame_max_age=31))):
        c = dr.collect(lg.L.conn, dr.HITTER, scale=lg.scale, woba_fit=lg.L.fit, spec=spec, cycles=cycles, switch_pairs=lg.L.pairs)
        pots: dict[str, dict[int, Optional[float]]] = {}

        def pot(x: Any) -> Optional[float]:
            d0 = c.cycles[x.cycle][0]
            if d0 not in pots:
                pots[d0] = {int(p): (None if v is None else float(v)) for p, v in lg.L.conn.execute(
                    "SELECT player_id, ceiling_score FROM ratings_history WHERE snapshot_date=?", (d0,))}
            return pots[d0].get(x.pid)
        young = [x for x in c.obs if 17 <= x.age <= 21 and x.gap > 0]
        top = [x for x in young if (pot(x) or 0) >= 65]

        def wm(xs: Sequence[Any]) -> float:
            g = sum(x.gap for x in xs)
            return sum(x.cut / x.years for x in xs) / g if g else float("nan")
        rates = dev.rates_by_age(c.obs, spec, c.noise)
        g = {a: r.growth for a, r in rates.items()}
        r = {a: r.revision for a, r in rates.items()}
        _, age0, cur0, ceil0 = GRIFFIN
        gap, keep, cuts = ceil0 - cur0, 1.0, 0.0
        for a in range(age0, DEVELOPMENT_LAST_AGE + 1):
            if a in g:
                gg = max(0.0, g[a]) * keep
                cut = max(0.0, -r.get(a, 0.0)) * keep
                cuts += cut
                keep = max(0.0, keep - gg - cut)
        out.append(f"| {lab} | {wm(top):+.3f} ({len(top)}) | {wm(young):+.3f} | {ceil0 - gap * cuts:.1f} |")
    return out + [""]


# ---------------------------------------------------------------------------
# profile
# ---------------------------------------------------------------------------

THR = (55, 60, 65, 70)


def section_profile(gold: str) -> list[str]:
    out = ["# Step 3: age profile of high potentials (report only)", "",
           "Definitions in the header of `potential_study.py` (section profile). Points = mean of the type's tools (20-80).", ""]
    for code, label in LEAGUES:
        lg = Lg(gold, code)
        out += [f"## {label}", ""]
        for k, kname in (("H", "hitters"), ("P", "pitchers")):
            t = lg.tools(k)
            dates = sorted(t)
            show = sorted({dates[0], dates[len(dates) // 2], dates[-1]})
            for d in show:
                cnt: dict[tuple[str, int, int], int] = defaultdict(int)
                for p, (cur, pot) in t[d].items():
                    if p in lg.foreign:
                        continue
                    a = _age(lg.dob.get(p), d)
                    if a is None or not 18 <= a <= 30:
                        continue
                    for T in THR:
                        cnt[("pot", T, a)] += st.mean(pot) >= T
                        cnt[("cur", T, a)] += st.mean(cur) >= T
                out += [f"### {kname}, snapshot {d}: players with potential >= T / current >= T by age", "",
                        "| T | " + " | ".join(str(a) for a in range(18, 31)) + " |", "|---|" + "---|" * 13]
                for T in THR:
                    out.append(f"| {T} | " + " | ".join(f"{cnt[('pot', T, a)]} / {cnt[('cur', T, a)]}" for a in range(18, 31)) + " |")
                out.append("")
            # split of the age-25 high potentials at the latest snapshot
            d0, d1 = dates[0], dates[-1]
            out += [f"{kname}: players aged 23-25 at {d1} with potential >= T, by their state at the earliest snapshot {d0}:", "",
                    "| T | aged 23-25 now | present then with potential >= T | present then, lower (raised since) | "
                    "absent then (later entrants) | mean potential then of the raised |", "|---|---|---|---|---|---|"]
            for T in (55, 60, 65):
                now = [p for p, (_, pot) in t[d1].items() if p not in lg.foreign and 23 <= (_age(lg.dob.get(p), d1) or 0) <= 25
                       and st.mean(pot) >= T]
                same = [p for p in now if p in t[d0] and st.mean(t[d0][p][1]) >= T]
                raised = [p for p in now if p in t[d0] and st.mean(t[d0][p][1]) < T]
                absent = [p for p in now if p not in t[d0]]
                mr = f"{st.mean(st.mean(t[d0][p][1]) for p in raised):.1f}" if raised else "-"
                out.append(f"| {T} | {len(now)} | {len(same)} | {len(raised)} | {len(absent)} | {mr} |")
            out.append("")
        # composite at the latest snapshot (the §3ii unit), hitters
        ev = store.evaluation_records(lg.conn)
        lr = {int(r[0]): (r[1], r[2]) for r in lg.conn.execute("SELECT player_id, tool_only_score, ceiling_score FROM latest_ratings")}
        uni = {p for p in lr if p not in lg.foreign}
        out += ["Hitters at the latest snapshot, composite scale (`latest_ratings` tool_only_score / ceiling_score; the §3ii unit): "
                "ceiling >= T / current >= T by age", "", "| T | " + " | ".join(str(a) for a in range(18, 31)) + " |",
                "|---|" + "---|" * 13]
        ages = {int(r["player_id"]): r["age"] for r in ev if r["bucket"] not in ("SP", "RP")}
        for T in (60, 65, 70):
            cells = []
            for a in range(18, 31):
                ps = [p for p in uni if ages.get(p) == a]
                cells.append(f"{sum(1 for p in ps if (lr[p][1] or 0) >= T)} / {sum(1 for p in ps if (lr[p][0] or 0) >= T)}")
            out.append(f"| {T} | " + " | ".join(cells) + " |")
        out.append("")
    return out


# ---------------------------------------------------------------------------
# raises
# ---------------------------------------------------------------------------

GROW = (("<= 0", None, 0.0), ("0-3", 0.0, 3.0), ("3-6", 3.0, 6.0), (">= 6", 6.0, None))
GAPB = (("< 5", None, 5.0), ("5-10", 5.0, 10.0), (">= 10", 10.0, None))


def _band(v: float, bands: Sequence[tuple[str, Optional[float], Optional[float]]]) -> str:
    """Growth bands are closed on the right ((lo, hi]); gap bands on the left ([lo, hi))."""
    right = bands is GROW
    for lab, lo, hi in bands:
        above = lo is None or (v > lo if right else v >= lo)
        below = hi is None or (v <= hi if right else v < hi)
        if above and below:
            return lab
    return bands[-1][0]


def section_raises(gold: str) -> list[str]:
    out = ["# Step 4: potential raises against growth (report only)", "",
           "Definitions in the header of `potential_study.py` (section raises). Points = mean of the type's tools. Growth band "
           "edges: <= 0 / (0, 3] / (3, 6] / > 6 points a year; gap bands [0, 5) / [5, 10) / >= 10 points.", ""]
    for code, label in LEAGUES:
        lg = Lg(gold, code)
        out += [f"## {label}", ""]
        for k, kind, kname in (("H", dr.HITTER, "hitters"), ("P", dr.PITCHER, "pitchers")):
            t = lg.tools(k)
            c = dr.collect(lg.L.conn, kind, scale=lg.scale, woba_fit=lg.L.fit if k == "H" else None, spec=MeasureSpec(),
                           switch_pairs=lg.L.pairs)
            keep = {i for i, cy in enumerate(c.cycles) if dc._month_ok(*cy)}
            rows = []
            for x in c.obs:
                if x.cycle not in keep or not 18 <= x.age <= 25:
                    continue
                d0, d1 = c.cycles[x.cycle]
                if x.pid not in t[d0] or x.pid not in t[d1]:
                    continue
                c0, p0 = st.mean(t[d0][x.pid][0]), st.mean(t[d0][x.pid][1])
                c1, p1 = st.mean(t[d1][x.pid][0]), st.mean(t[d1][x.pid][1])
                rows.append((x.pid, c1 - c0, p1 - p0, max(0.0, p0 - c0)))
            if not rows:
                out += [f"### {kname}: no clean one-year cycle", ""]
                continue
            out += [f"### {kname}: {len(rows)} player-years", "",
                    "| growth band | gap band | n | P(raise >= 3) | mean potential change [90%] |", "|---|---|---|---|---|"]
            for gl, _, _ in GROW:
                for bl, _, _ in GAPB:
                    s = [r for r in rows if _band(r[1], GROW) == gl and _band(r[3], GAPB) == bl]
                    if len(s) < 10:
                        continue
                    out.append(f"| {gl} | {bl} | {len(s)} | {100 * sum(1 for r in s if r[2] >= 3) / len(s):.1f}% | "
                               f"{_cell(_mean_ci([(r[0], r[2]) for r in s], 5))} |")
                s = [r for r in rows if _band(r[1], GROW) == gl]
                out.append(f"| {gl} | all | {len(s)} | {100 * sum(1 for r in s if r[2] >= 3) / max(1, len(s)):.1f}% | "
                           f"{_cell(_mean_ci([(r[0], r[2]) for r in s], 6))} |")
            gs, ps = [r[1] for r in rows], [r[2] for r in rows]
            corr = st.correlation(gs, ps) if len(rows) > 2 else float("nan")
            out += ["", f"Correlation of one-year current change and potential change: {corr:+.3f} (n {len(rows)}).", ""]
        if code == "ppl":
            out += _cross_year(lg)
    return out


def _cross_year(lg: Lg) -> list[str]:
    out = ["### PPL cross-year: year-1 growth against year-2 potential change (adjacent windows of >= 180 days each)", ""]
    for k, kname in (("H", "hitters"), ("P", "pitchers")):
        t = lg.tools(k)
        dates = sorted(t)
        trip = []
        for i, a in enumerate(dates):
            for j in range(i + 1, len(dates)):
                b = dates[j]
                if _days(a, b) < 180:
                    continue
                for c in dates[j + 1:]:
                    if _days(b, c) >= 180 and lg.ok(a, b, k) and lg.ok(b, c, k):
                        trip.append((a, b, c))
                        break
                break
        trip = [x for x in trip if x[0] == min(y[0] for y in trip if y[1] == x[1])] if trip else []
        if not trip:
            out += [f"{kname}: no two adjacent non-excluded windows.", ""]
            continue
        rows = []
        for a, b, c in trip:
            for p in t[a]:
                if p not in t[b] or p not in t[c]:
                    continue
                ag = _age(lg.dob.get(p), a)
                if ag is None or not 18 <= ag <= 24:
                    continue
                g1 = st.mean(t[b][p][0]) - st.mean(t[a][p][0])
                r2 = st.mean(t[c][p][1]) - st.mean(t[b][p][1])
                gap = st.mean(t[a][p][1]) - st.mean(t[a][p][0])
                if gap <= 0:
                    continue
                rows.append((p, g1, r2))
        out += [f"{kname}: windows " + "; ".join(f"{a} -> {b} -> {c}" for a, b, c in trip) + f" ({len(rows)} players aged 18-24)", "",
                "| year-1 growth band | n | year-2 P(raise >= 3) | year-2 mean potential change [90%] |", "|---|---|---|---|"]
        for gl, _, _ in GROW:
            s = [r for r in rows if _band(r[1], GROW) == gl]
            if s:
                out.append(f"| {gl} | {len(s)} | {100 * sum(1 for r in s if r[2] >= 3) / len(s):.1f}% | {_cell(_mean_ci([(r[0], r[2]) for r in s], 7))} |")
        if len(rows) > 2:
            out.append(f"\nCorrelation of year-1 growth and year-2 potential change: {st.correlation([r[1] for r in rows], [r[2] for r in rows]):+.3f}.")
        out.append("")
    return out


# ---------------------------------------------------------------------------
# boundary
# ---------------------------------------------------------------------------

SLOTS = (("1-30", 1, 30), ("31-100", 31, 100), ("101+", 101, 10 ** 6))


def section_boundary(gold: str) -> list[str]:
    out = ["# Step 5: the draft boundary (report only)", "",
           "Definitions in the header of `potential_study.py` (section boundary). Points = mean of the type's tools.", ""]
    for code, label in LEAGUES:
        lg = Lg(gold, code)
        team_org = {int(a): int(b) if b else int(a) for a, b in lg.conn.execute("SELECT team_id, parent_team_id FROM teams")}
        drafted = {int(r[0]): (int(r[1]), int(r[2] or 0)) for r in lg.conn.execute(
            "SELECT player_id, draft_year, draft_overall_pick, draft_team_id FROM players WHERE COALESCE(draft_year, 0) > 0 "
            "AND COALESCE(draft_team_id, 0) != 0") if team_org.get(int(r[3]), int(r[3])) in lg.orgs}
        years = sorted({y for y, _ in drafted.values()})[-2:]
        out += [f"## {label}: drafts {', '.join(map(str, years))}", ""]
        rates = dev.development_ages(lg.L.ctx.development_rates, "hitter")
        prates = dev.development_ages(lg.L.ctx.development_rates, "pitcher")
        for k, kname in (("H", "hitters"), ("P", "pitchers")):
            t = lg.tools(k)
            h = lg.h[k]
            dates = sorted(t)
            for y in years:
                ids = [p for p, (yy, _) in drafted.items() if yy == y and p in t[dates[-1]]]
                pre = [d for d in dates if int(d[:4]) <= y and d < f"{y}-07-01"]
                ids = [p for p in ids if any(p in t[d] for d in pre)] if pre else []
                if not ids:
                    out += [f"### {kname}, {y} draft: no draftee has a snapshot before the draft (first snapshot {dates[0]}).", ""]
                    continue
                draftset = set(ids)
                undrafted = {p for p in t[dates[-1]] if p not in drafted and p not in lg.foreign}
                out += [f"### {kname}, {y} draft: {len(ids)} draftees with a pre-draft snapshot", "",
                        "| step | draftees: n, mean potential change | age-matched undrafted: n, mean change | excess (draftees - undrafted) | "
                        "excluded step |", "|---|---|---|---|---|"]
                steps = list(zip(dates, dates[1:]))
                excess: dict[tuple[str, str], float] = {}
                for a, b in steps:
                    dd = [(p, st.mean(t[b][p][1]) - st.mean(t[a][p][1])) for p in ids if p in t[a] and p in t[b]]
                    if not dd:
                        continue
                    ages_d = [_age(lg.dob.get(p), a) for p, _ in dd]
                    lo_, hi_ = min(a_ for a_ in ages_d if a_ is not None), max(a_ for a_ in ages_d if a_ is not None)
                    uu = [(p, st.mean(t[b][p][1]) - st.mean(t[a][p][1])) for p in undrafted if p in t[a] and p in t[b]
                          and lo_ <= (_age(lg.dob.get(p), a) or 0) <= hi_ and st.mean(t[a][p][1]) > st.mean(t[a][p][0])]
                    md = st.mean(v for _, v in dd)
                    mu = st.mean(v for _, v in uu) if uu else float("nan")
                    excess[(a, b)] = md - (mu if mu == mu else 0.0)
                    out.append(f"| {a} -> {b} | {len(dd)}, {md:+.2f} | {len(uu)}, {mu:+.2f} | {md - mu:+.2f} | "
                               f"{'yes' if not lg.ok(a, b, k) else ''} |")
                if not excess:
                    out.append("")
                    continue
                big = min(excess, key=lambda s: excess[s])
                tot = sum(excess.values())
                out += ["", f"Largest excess drop: {big[0]} -> {big[1]} ({excess[big]:+.2f} points; total excess over all steps "
                        f"{tot:+.2f}; that step's share {100 * excess[big] / tot:.0f}% of the total)." if tot < 0 else
                        f"Total excess over all steps {tot:+.2f} (no net excess drop).", ""]
                # by slot band: potential first / after the big step / now; post-boundary yearly revision vs the chain
                out += ["| slot | n | potential first snapshot | after the largest step | now | post-step yearly revision share "
                        "(unit) | chained revision rate at the same age |", "|---|---|---|---|---|---|---|"]
                for sl, lo_, hi_ in SLOTS:
                    s = [p for p in ids if lo_ <= drafted[p][1] <= hi_]
                    s = [p for p in s if p in t[big[1]]]
                    if not s:
                        continue
                    first = st.mean(st.mean(t[min(d for d in dates if p in t[d])][p][1]) for p in s)
                    after = st.mean(st.mean(t[big[1]][p][1]) for p in s)
                    now = st.mean(st.mean(t[dates[-1]][p][1]) for p in s)
                    yrs = _days(big[1], dates[-1]) / 365.25
                    post: list[tuple[int, float, float]] = []      # (pid, potential change per year, starting gap)
                    chain: list[tuple[float, float]] = []          # (chained revision rate at the age, gap)
                    for p in s:
                        if p in h.snaps.get(big[1], {}) and p in h.snaps.get(dates[-1], {}) and yrs > 0.3:
                            r0, r1 = h.snaps[big[1]][p], h.snaps[dates[-1]][p]
                            gap = r0.p - r0.c
                            if gap > 0:
                                post.append((p, (r1.p - r0.p) / yrs, gap))
                                a_ = _age(lg.dob.get(p), big[1])
                                rk = rates if k == "H" else prates
                                if a_ is not None and a_ in rk:
                                    chain.append((rk[a_].revision, gap))
                    post_c = _cell(_wci(post), "{:+.3f}") if post else "-"
                    chain_c = f"{sum(r * g for r, g in chain) / sum(g for _, g in chain):+.3f}" if chain else "-"
                    out.append(f"| {sl} | {len(s)} | {first:.1f} | {after:.1f} | {now:.1f} | {post_c} | {chain_c} |")
                out.append("")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default="golden-pos-H2")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--sections", nargs="+", default=["drift", "profile", "raises", "boundary"])
    a = ap.parse_args()
    od = Path(a.out_dir)
    od.mkdir(parents=True, exist_ok=True)
    fns = {"drift": section_drift, "profile": section_profile, "raises": section_raises, "boundary": section_boundary}
    for s in a.sections:
        (od / f"{s}.md").write_text("\n".join(fns[s](a.gold)) + "\n")
        print(od / f"{s}.md", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
