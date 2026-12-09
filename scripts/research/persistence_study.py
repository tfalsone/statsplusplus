#!/usr/bin/env python3
"""Year-to-year persistence of development, and the 65+ potential band on the unblended ceiling (report only;
finalization STATUS 3ll Step 3 and the §3ii band correction).

Reads one evaluated golden copy (``--gold``, ``mode=ro``): ratings snapshots through ``development_rates._History`` (the
D3 loader: hitters' bat unit from the league's tool -> wOBA fit; pitchers' mean stuff / movement / control points), its
engine-switch pairs and exclusions, the D3 one-year observations (``development_rates.collect``), and stored evaluations
through ``evaluation_store``. Shares are of the gap at the window start (potential - current, unit of the type), per year.

persist  Pairs of windows of one player, each >= ``--min-days`` (180 in PPL, the primary test; 150 for vMLB's half-year
         chains, support), neither excluded by the measurement (engine switch or unobservable gap), the player 17-25 at
         the first window's start with a positive gap at each window's start. Adjacent pairs share the middle snapshot,
         so scouting noise in that snapshot enters window 1's growth with + and window 2's with - and biases the growth
         correlation down; separated pairs start the second window at the next snapshot >= 25 days after the first
         window's end, which removes the shared snapshot. Spearman rank correlation of growth share t with t+1 and of
         revision share t with t+1, 90% CI by player bootstrap, by age band (17-19, 20-22, 23-25) and by potential band
         (unblended ceiling at the first window's start: < 50, 50-59, 60-64, 65+).
spread   What a persistence-aware draw changes. From the league's clean one-year observations (D3, top 1% of growth per
         age dropped as the measurement does), per age the (growth, revision) rows; paths from the start age to 26 with
         each year's row drawn at the growth-rank quantile u_y = Phi(z_y), z_y = rho z_(y-1) + sqrt(1 - rho^2) e_y
         (rho = 0: independent years, the rows' D4; rho = the measured separated growth persistence). Marginals per year
         are unchanged. Progress F = sum g_y prod(1 + r - g) capped at 1 (no floor). For a 65+ prospect (start gap = the
         band's mean gap at that age, current composite = the band's mean): mean, SD, P10 / P90 of F, and the share
         reaching composite 60 / 65 at 27.
bands    The §3ii Step 2 table re-read: one-year growth and revision shares (gap-weighted: sum change / sum gap, per year)
         for prospects 17-21 by starting potential band, once on the stored ``ratings_history.ceiling_score`` (the
         age-blended projected score §3ii used) and once on the unblended ceiling (``unblended``: the run-space composite
         of the snapshot's potential hitting tools and speed, with the player's latest fielding and stored bucket, the
         engines' ``true_ceiling`` definition; checked against the stored ``true_ceiling`` at the latest snapshot).

    python3 scripts/research/persistence_study.py --gold golden-pos-H2 --out-dir D [--sections persist spread bands]
"""
from __future__ import annotations

import argparse
import math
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
import dev_coverage as dc  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.evaluation import facet_runs as fr  # noqa: E402
from statsplusplus.evaluation.composite import project_woba_hitter  # noqa: E402
from statsplusplus.models.development import MeasureSpec  # noqa: E402
from statsplusplus.utils.positions import load_positional_models  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("ppl", "PPL", 180), ("vmlb", "vMLB", 150), ("emlb", "eMLB (ref)", 150))
AGES = (("17-19", 17, 19), ("20-22", 20, 22), ("23-25", 23, 25))
PBANDS = (("< 50", None, 50), ("50-59", 50, 60), ("60-64", 60, 65), ("65+", 65, None))
FIELD = ("ifr", "ifa", "ife", "tdp", "ofr", "ofa", "ofe", "c_frm", "c_blk", "c_arm")
N_BOOT = 400


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _age(dob: Optional[str], d: str) -> Optional[int]:
    if not dob:
        return None
    b, x = date.fromisoformat(str(dob)[:10]), date.fromisoformat(d)
    return x.year - b.year - ((x.month, x.day) < (b.month, b.day))


def _pband(v: Optional[float]) -> Optional[str]:
    if v is None:
        return None
    for lab, lo, hi in PBANDS:
        if (lo is None or v >= lo) and (hi is None or v < hi):
            return lab
    return None


def _ranks(x: Sequence[float]) -> list[float]:
    order = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for t in range(i, j + 1):
            r[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) < 3:
        return float("nan")
    ra, rb = _ranks(a), _ranks(b)
    try:
        return st.correlation(ra, rb)
    except st.StatisticsError:
        return float("nan")


def _boot_rho(rows: Sequence[tuple[int, float, float]], seed: int) -> tuple[float, float, float, int]:
    """Spearman of (pid, x, y) rows, 90% CI by player bootstrap; n = rows."""
    if len(rows) < 12:
        return float("nan"), float("nan"), float("nan"), len(rows)
    m = spearman([r[1] for r in rows], [r[2] for r in rows])
    by: dict[int, list[tuple[int, float, float]]] = defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
    pids = list(by)
    rng = random.Random(seed)
    bs = []
    for _ in range(N_BOOT):
        xs = [x for _ in pids for x in by[pids[int(rng.random() * len(pids))]]]
        bs.append(spearman([r[1] for r in xs], [r[2] for r in xs]))
    bs = sorted(v for v in bs if v == v)
    if not bs:
        return m, float("nan"), float("nan"), len(rows)
    return m, bs[int(.05 * len(bs))], bs[int(.95 * len(bs)) - 1], len(rows)


def _cell(t: tuple[float, float, float, int]) -> str:
    m, lo, hi, n = t
    if m != m:
        return f"n {n}"
    return f"{m:+.2f} [{lo:+.2f}, {hi:+.2f}] n {n}"


class L:
    """One golden league: the D3 histories, stored evaluations, and the unblended ceiling at any snapshot."""

    def __init__(self, gold: str, lg: str) -> None:
        self.lg = lg
        self.L = dc.League(gold, lg)
        self.conn = self.L.conn
        self.scale = self.L.scale
        self.h = {"H": dr._History(self.conn, dr.HITTER, self.scale, self.L.fit, self.L.pairs),
                  "P": dr._History(self.conn, dr.PITCHER, self.scale, None, self.L.pairs)}
        self.recs = {int(r["player_id"]): r for r in store.evaluation_records(self.conn)}
        self.rs = dict(self.L.ctx.run_space or {})
        self.pm = load_positional_models(self.L.ctx.weights)
        self.lr = {int(r["player_id"]): dict(r) for r in self.conn.execute("SELECT * FROM latest_ratings")}
        self._ub: dict[str, dict[int, Optional[float]]] = {}
        self._cs: dict[str, dict[int, Optional[float]]] = {}

    def ok(self, d0: str, d1: str, k: str) -> bool:
        h = self.h[k]
        return h.exclusion_reason(d0, d1) is None and (d0, d1) not in h.switch_pairs and not h.contains_switch(d0, d1)

    def _n(self, v: Any) -> Optional[float]:
        return None if v is None else norm_continuous(v, self.scale)

    def unblended(self, d: str) -> dict[int, Optional[float]]:
        """Run-space composite of the snapshot's potential hitting tools and speed, latest fielding, stored bucket."""
        if d not in self._ub:
            out: dict[int, Optional[float]] = {}
            hcols = {r[1] for r in self.conn.execute("PRAGMA table_info(ratings_history)")}
            sel = ", ".join(c for c in ("pot_cntct", "pot_gap", "pot_pow", "pot_eye", "speed", "steal", "stl_rt") if c in hcols)
            rpw = (self.rs.get("anchor") or {}).get("runs_per_win", 9.5)
            for r in self.conn.execute(f"SELECT player_id, {sel} FROM ratings_history WHERE snapshot_date=?", (d,)):
                pid = int(r[0])
                x = dict(zip([c.strip() for c in sel.split(",")], r[1:]))
                rec = self.recs.get(pid)
                lr = self.lr.get(pid)
                if rec is None or lr is None or rec["bucket"] in ("SP", "RP") or not self.rs.get("tool_woba_fit"):
                    continue
                tl = {"contact": self._n(x.get("pot_cntct")), "gap": self._n(x.get("pot_gap")),
                      "power": self._n(x.get("pot_pow")), "eye": self._n(x.get("pot_eye")),
                      "speed": self._n(x.get("speed")), "steal": self._n(x.get("steal", lr.get("steal"))),
                      "stl_rt": self._n(x.get("stl_rt", lr.get("stl_rt")))}
                w = project_woba_hitter(tl, self.rs)
                if w is None:
                    continue
                b = rec["bucket"]
                tot = (fr.bat_runs(w, self.rs.get("lg_woba", 0.320), self.rs.get("woba_scale", 1.28), 600.0)
                       + fr.baserunning_runs(tl, self.rs.get("br_curve"))
                       + fr.fielding_runs({t: self._n(lr.get(t)) for t in FIELD}, b, self.rs.get("def_curve"), self.pm)
                       + fr.positional_adj_runs(b, rpw))
                out[pid] = float(fr.runs_to_composite(tot, self.rs.get("comp_mapping"), b))
            self._ub[d] = out
        return self._ub[d]

    def stored_ceiling(self, d: str) -> dict[int, Optional[float]]:
        if d not in self._cs:
            self._cs[d] = {int(p): (None if c is None else float(c)) for p, c in self.conn.execute(
                "SELECT player_id, ceiling_score FROM ratings_history WHERE snapshot_date=?", (d,))}
        return self._cs[d]

    def composite_at(self, d: str) -> dict[int, Optional[float]]:
        return {int(p): (None if c is None else float(c)) for p, c in self.conn.execute(
            "SELECT player_id, composite_score FROM ratings_history WHERE snapshot_date=?", (d,))}


# ---------------------------------------------------------------------------
# persist
# ---------------------------------------------------------------------------

def _triples(lg: L, k: str, min_days: int, separated: bool) -> list[tuple[str, str, str, str]]:
    """(a, b, b2, c): window 1 = a -> b, window 2 = b2 -> c (b2 = b when adjacent). Starts greedily >= min_days apart."""
    ds = lg.h[k].dates
    out: list[tuple[str, str, str, str]] = []
    last: Optional[str] = None
    for a in ds:
        if last is not None and _days(last, a) < min_days:
            continue
        b = next((d for d in ds if _days(a, d) >= min_days), None)
        if b is None or not lg.ok(a, b, k):
            continue
        b2 = next((d for d in ds if _days(b, d) >= 25), None) if separated else b
        if b2 is None:
            continue
        c = next((d for d in ds if _days(b2, d) >= min_days), None)
        if c is None or not lg.ok(b2, c, k):
            continue
        out.append((a, b, b2, c))
        last = a
    return out


def persistence_rows(lg: L, k: str, min_days: int, separated: bool) -> tuple[list[dict[str, Any]], list[tuple[str, str, str, str]]]:
    h = lg.h[k]
    rows: list[dict[str, Any]] = []
    trip = _triples(lg, k, min_days, separated)
    for a, b, b2, c in trip:
        sa, sb, sb2, sc = h.snaps[a], h.snaps[b], h.snaps[b2], h.snaps[c]
        y1, y2 = _days(a, b) / 365.25, _days(b2, c) / 365.25
        ub = lg.unblended(a) if k == "H" else {}
        comp = lg.composite_at(a) if k == "H" else {}
        for p, x in sa.items():
            if p not in sb or p not in sb2 or p not in sc:
                continue
            age = _age(h.dob.get(p), a)
            if age is None or not 17 <= age <= 25:
                continue
            g0, g1 = x.p - x.c, sb2[p].p - sb2[p].c
            if g0 <= 0 or g1 <= 0:
                continue
            u = ub.get(p)
            cp = comp.get(p)
            if u is not None and cp is not None:
                u = max(u, cp)
            rows.append({"pid": p, "age": age, "pband": _pband(u),
                         "g1": (sb[p].c - x.c) / g0 / y1, "r1": (sb[p].p - x.p) / g0 / y1,
                         "g2": (sc[p].c - sb2[p].c) / g1 / y2, "r2": (sc[p].p - sb2[p].p) / g1 / y2})
    return rows, trip


def section_persist(gold: str, store_rho: dict[str, float]) -> list[str]:
    out = ["# Step 3: year-to-year persistence of growth and revision (report only)", "",
           "Definitions in the header of `persistence_study.py` (section persist). Cells: Spearman rho [90% CI] n. "
           "Adjacent windows share their middle snapshot (scouting noise biases the growth rho down); separated windows do "
           "not.", ""]
    for code, label, mind in LEAGUES:
        lg = L(gold, code)
        out += [f"## {label} (windows >= {mind} days)", ""]
        for k, kname in (("H", "hitters (bat unit)"), ("P", "pitchers (mean stuff / movement / control)")):
            res = {}
            for sep in (False, True):
                res[sep] = persistence_rows(lg, k, mind, sep)
            if not res[False][0] and not res[True][0]:
                out += [f"### {kname}: no usable window pair", ""]
                continue
            out += [f"### {kname}", ""]
            for sep in (False, True):
                out.append(f"- {'separated' if sep else 'adjacent'} windows: " + ("; ".join(
                    f"{a} -> {b} | {b2} -> {c}" for a, b, b2, c in res[sep][1]) or "none"))
            out += ["", "| group | growth t vs t+1: adjacent | separated | revision t vs t+1: adjacent | separated |",
                    "|---|---|---|---|---|"]
            groups: list[tuple[str, Any]] = [("all 17-25", lambda r: True)]
            groups += [(f"age {lab}", (lambda lo, hi: (lambda r: lo <= r["age"] <= hi))(lo, hi)) for lab, lo, hi in AGES]
            if k == "H":
                groups += [(f"potential {lab}", (lambda lab: (lambda r: r["pband"] == lab))(lab)) for lab, _, _ in PBANDS]
            for gname, f in groups:
                cells = []
                for key in (("g1", "g2"), ("r1", "r2")):
                    for sep in (False, True):
                        rr = [(r["pid"], r[key[0]], r[key[1]]) for r in res[sep][0] if f(r)]
                        t = _boot_rho(rr, zlib.crc32(f"{code}{k}{gname}{key}{sep}".encode()))
                        cells.append(_cell(t))
                        if gname == "all 17-25" and sep and key[0] == "g1":
                            store_rho[f"{code}{k}"] = t[0]
                out.append(f"| {gname} | " + " | ".join(cells[i] for i in (0, 1, 2, 3)) + " |")
            out.append("")
    return out


# ---------------------------------------------------------------------------
# spread
# ---------------------------------------------------------------------------

def year_rows(lg: L) -> dict[int, list[tuple[float, float]]]:
    """Clean one-year hitter observations per age: (annual growth share, annual revision share), top 1% of growth dropped."""
    c = dr.collect(lg.conn, dr.HITTER, scale=lg.scale, woba_fit=lg.L.fit, spec=MeasureSpec(), switch_pairs=lg.L.pairs)
    keep = {i for i, cy in enumerate(c.cycles) if dc._month_ok(*cy)}
    by: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for x in c.obs:
        if x.cycle in keep and 17 <= x.age <= 26 and x.gap > 0 and x.years > 0:
            by[x.age].append((x.grow / x.gap / x.years, x.cut / x.gap / x.years))
    out: dict[int, list[tuple[float, float]]] = {}
    for a, rs in by.items():
        rs.sort(key=lambda t: t[0])
        cut = int(len(rs) * 0.99)
        out[a] = rs[:cut] if cut >= 10 else rs
    return out


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def simulate(rows: dict[int, list[tuple[float, float]]], start: int, rho: float, n: int, seed: int) -> list[float]:
    rng = random.Random(seed)
    ages = [a for a in range(start, 27) if rows.get(a)]
    out = []
    for _ in range(n):
        z = rng.gauss(0.0, 1.0)
        f, keep = 0.0, 1.0
        for i, a in enumerate(ages):
            if i:
                z = rho * z + math.sqrt(max(0.0, 1 - rho * rho)) * rng.gauss(0.0, 1.0)
            rs = rows[a]
            g, r = rs[min(len(rs) - 1, int(_phi(z) * len(rs)))]
            g = min(g, 1.0 + r)
            f += g * keep
            keep *= 1.0 + r - g
        out.append(min(1.0, f))
    return out


def section_spread(gold: str, rhos: dict[str, float]) -> list[str]:
    out = ["# Step 3b: what a persistence-aware draw would change (report only; not built)", "",
           "Definitions in the header of `persistence_study.py` (section spread). rho = the league's measured separated "
           "growth persistence (all 17-25; section persist). F = share of the gap closed by 27.", ""]
    for code, label, _ in LEAGUES:
        lg = L(gold, code)
        rho = rhos.get(f"{code}H", float("nan"))
        src = "own"
        if rho != rho:
            rho, src = rhos.get("pplH", float("nan")), "PPL's (no separated window pair of its own)"
        rows = year_rows(lg)
        if not rows or rho != rho:
            out += [f"## {label}: no clean one-year hitter rows (prior only)", ""]
            continue
        hit = {p: r for p, r in lg.recs.items() if r["bucket"] not in ("SP", "RP") and r["age"] is not None and p in lg.lr}
        out += [f"## {label} (rho = {rho:+.2f}, {src}; rows per age: " + ", ".join(f"{a} {len(v)}" for a, v in sorted(rows.items())) + ")", "",
                "| start age | 65+ prospects at this age (n; mean current / ceiling) | rho | mean F | SD F | P10 / P90 F | "
                "P(composite >= 60 at 27) | P(>= 65) | SD composite at 27 |", "|---|---|---|---|---|---|---|---|---|"]
        pool = [(float(lg.lr[p]["tool_only_score"] or 0), float(r["ceiling"] or 0)) for p, r in hit.items()
                if 18 <= r["age"] <= 21 and float(r["ceiling"] or 0) >= 65 and lg.lr[p]["tool_only_score"] is not None]
        for start in (18, 19, 20, 21):
            here = [(float(lg.lr[p]["tool_only_score"] or 0), float(r["ceiling"] or 0)) for p, r in hit.items()
                    if r["age"] == start and float(r["ceiling"] or 0) >= 65 and lg.lr[p]["tool_only_score"] is not None]
            base = here or pool
            if not base:
                continue
            t, ce = st.mean(x[0] for x in base), st.mean(x[1] for x in base)
            for rr in (0.0, rho):
                fs = sorted(simulate(rows, start, rr, 20000, 17 + start))
                comp = [t + f * (ce - t) for f in fs]
                out.append(f"| {start} | {len(here)}{'' if here else ' (pooled 18-21)'}; {t:.1f} / {ce:.1f} | {rr:+.2f} | "
                           f"{st.mean(fs):.3f} | {st.pstdev(fs):.3f} | {fs[len(fs) // 10]:.2f} / {fs[9 * len(fs) // 10]:.2f} | "
                           f"{100 * sum(1 for v in comp if v >= 60) / len(comp):.1f}% | "
                           f"{100 * sum(1 for v in comp if v >= 65) / len(comp):.1f}% | {st.pstdev(comp):.2f} |")
        out.append("")
    return out


# ---------------------------------------------------------------------------
# bands (the §3ii correction)
# ---------------------------------------------------------------------------

def section_bands(gold: str) -> list[str]:
    out = ["# §3ii Step 2 re-read on the unblended ceiling (report only)", "",
           "Definitions in the header of `persistence_study.py` (section bands). Cells: gap-weighted annual share, growth / "
           "revision [revision 90% CI], players. Stored = `ratings_history.ceiling_score` (age-blended); unblended = the "
           "engines' true-ceiling definition recomputed at the cycle start.", ""]
    for code, label, _ in LEAGUES:
        lg = L(gold, code)
        latest = max(lg.h["H"].dates) if lg.h["H"].dates else None
        if latest is not None:
            ub = lg.unblended(latest)
            diffs = [float(v) - float(lg.lr[p]["true_ceiling"]) for p, v in ub.items()
                     if v is not None and p in lg.lr and lg.lr[p].get("true_ceiling") is not None
                     and lg.recs.get(p) is not None and (lg.recs[p]["age"] or 99) <= 21]
        else:
            diffs = []
        c = dr.collect(lg.conn, dr.HITTER, scale=lg.scale, woba_fit=lg.L.fit, spec=MeasureSpec(), switch_pairs=lg.L.pairs)
        keep = {i for i, cy in enumerate(c.cycles) if dc._month_ok(*cy)}
        obs = [x for x in c.obs if x.cycle in keep and 17 <= x.age <= 21]
        out += [f"## {label}", ""]
        if diffs:
            out.append(f"Check at the latest snapshot ({latest}; players <= 21): unblended - stored `true_ceiling` mean "
                       f"{st.mean(diffs):+.2f}, |difference| {st.mean(abs(d) for d in diffs):.2f}, within 1 point "
                       f"{100 * sum(1 for d in diffs if abs(d) <= 1) / len(diffs):.0f}% (n {len(diffs)}). The snapshot's "
                       "history tools may differ from `latest_ratings` by a few days.")
        if not obs:
            out += ["", "No clean one-year hitter cycle (prior only).", ""]
            continue
        out += ["", "| band | stored ceiling_score | unblended ceiling |", "|---|---|---|"]
        tagged: dict[str, list[tuple[Any, Optional[str]]]] = {"stored": [], "unblended": []}
        for x in obs:
            d0 = c.cycles[x.cycle][0]
            cs = lg.stored_ceiling(d0).get(x.pid)
            u = lg.unblended(d0).get(x.pid)
            cp = lg.composite_at(d0).get(x.pid) if u is not None else None
            if u is not None and cp is not None:
                u = max(u, cp)
            tagged["stored"].append((x, _pband(cs)))
            tagged["unblended"].append((x, _pband(u)))

        def share(xs: Sequence[Any], attr: str) -> float:
            g = sum(x.gap * x.years for x in xs)
            return sum(getattr(x, attr) for x in xs) / g if g else float("nan")

        def ci(xs: Sequence[Any], seed: int) -> tuple[float, float]:
            by: dict[int, list[Any]] = defaultdict(list)
            for x in xs:
                by[x.pid].append(x)
            pids = list(by)
            if len(pids) < 5:
                return float("nan"), float("nan")
            rng = random.Random(seed)
            bs = sorted(share([y for _ in pids for y in by[pids[int(rng.random() * len(pids))]]], "cut") for _ in range(N_BOOT))
            return bs[int(.05 * N_BOOT)], bs[int(.95 * N_BOOT) - 1]
        for lab, _, _ in PBANDS + (("all", None, None),):
            cells = []
            for kind in ("stored", "unblended"):
                xs = [x for x, b in tagged[kind] if lab == "all" or b == lab]
                if not xs:
                    cells.append("-")
                    continue
                lo, hi = ci(xs, zlib.crc32(f"{code}{lab}{kind}".encode()))
                cells.append(f"{share(xs, 'grow'):+.3f} / {share(xs, 'cut'):+.3f} [{lo:+.3f}, {hi:+.3f}] "
                             f"({len({x.pid for x in xs})})")
            out.append(f"| {lab} | " + " | ".join(cells) + " |")
        moved = sum(1 for (x, s), (_, u) in zip(tagged["stored"], tagged["unblended"]) if s != u)
        out += ["", f"Observations changing band between the two ceilings: {moved} of {len(obs)}.", ""]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--gold", default="golden-pos-H2")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--sections", nargs="+", default=["persist", "spread", "bands"])
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    rhos: dict[str, float] = {}
    if "persist" in a.sections or "spread" in a.sections:
        txt = section_persist(a.gold, rhos)
        if "persist" in a.sections:
            (a.out_dir / "persist.md").write_text("\n".join(txt) + "\n")
            print(a.out_dir / "persist.md", flush=True)
    if "spread" in a.sections:
        (a.out_dir / "spread.md").write_text("\n".join(section_spread(a.gold, rhos)) + "\n")
        print(a.out_dir / "spread.md", flush=True)
    if "bands" in a.sections:
        (a.out_dir / "bands.md").write_text("\n".join(section_bands(a.gold)) + "\n")
        print(a.out_dir / "bands.md", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
