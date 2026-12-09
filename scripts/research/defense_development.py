#!/usr/bin/env python3
"""Defensive development: whether the frozen copies can measure it, and the facet breakdown of the top end (report only;
finalization STATUS 3ll Steps 1-2).

OOTP fielding ratings carry no potential, and the development paths hold defense flat at the current rating. Inputs are
read only (``mode=ro``): the as-of frozen leagues (``data/baselines/asof/frozen``), the baseline-s112 frozen leagues, and
one evaluated golden copy (``--gold``) for the run-space calibration and the stored evaluations (through
``evaluation_store``). Ratings go to the 20-80 scale with ``norm_continuous`` (vMLB, PPL 20-80; eMLB 1-100).

provenance  Step 1's precondition. Per league: the as-of copy's ratings date and last game date, the players rated in
            both copies, how many have all ten fielding tools (ifr, ifa, ife, tdp, ofr, ofa, ofe, c_frm, c_blk, c_arm)
            identical at the two dates, how many have the four hitting tools identical, how many changed listed position,
            and whether ``ratings_history`` stores any fielding column. A copy whose ratings date lies well before its last
            game and whose fielding matches the later copy for every player is an as-of rebuild with the later fielding
            copied in: it holds no second fielding observation, so no longitudinal fielding change can be measured from it.
facets      Step 2, on ``--gold``. Universe: rostered players of the primary league's organizations. Today: hitters aged
            25-30 with tool composite (``latest_ratings.tool_only_score``) >= 60. Young cohorts 18 / 19 / 20 / 21 at full
            realization: the evaluated ceiling (potential hitting tools, current speed and fielding). Each player's run total
            is split into bat (wRAA from the tool -> wOBA fit), baserunning, fielding and positional runs (``facet_runs``, the
            chain's facets) at his stored bucket; the recomputed composite is checked against the stored one. Mean runs per
            facet for today's group, each cohort, each cohort's ceiling >= 60 subgroup, and the difference. Then an UPPER
            BOUND for defensive development (not a measurement): the cross-sectional rise of each fielding tool at the
            player's bucket, mean at 25-27 minus mean at his age band (rostered hitters at the gold snapshot, floored at 0),
            added to his current tool, as if the whole cross-sectional rise were development and none of it selection. The
            young ceilings recomputed with it: counts with ceiling >= 60 / 65 per cohort before and after, against today's
            count per age-year, and the share of the gap that closes ((after - before) / (today - before)).

    python3 scripts/research/defense_development.py --gold golden-pos-H2 --out-dir D [--sections provenance facets]
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import star_trace as tr  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.db import ORG_ID_SQL  # noqa: E402
from statsplusplus.data.prospect_valuation import _stored_hitter_inputs  # noqa: E402
from statsplusplus.evaluation import facet_runs as fr  # noqa: E402
from statsplusplus.evaluation.composite import project_woba_hitter  # noqa: E402
from statsplusplus.utils.positions import load_positional_models  # noqa: E402

BASE = ROOT / "data" / "baselines"
LEAGUES = (("vmlb", "vMLB"), ("ppl", "PPL"), ("emlb", "eMLB (ref)"))
TOOLS = ("ifr", "ifa", "ife", "tdp", "ofr", "ofa", "ofe", "c_frm", "c_blk", "c_arm")
HIT = ("cntct", "gap", "pow", "eye")
AGEB = (("17-18", 17, 18), ("19-20", 19, 20), ("21-22", 21, 22), ("23-24", 23, 24), ("25-27", 25, 27))
UTM = ("C", "SS", "2B", "CF")


def _ro(p: Path) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _band(age: int) -> Optional[str]:
    for lab, lo, hi in AGEB:
        if lo <= age <= hi:
            return lab
    return "17-18" if age < 17 else None


# ---------------------------------------------------------------------------
# provenance (Step 1)
# ---------------------------------------------------------------------------

def section_provenance() -> list[str]:
    out = ["# Step 1: can the frozen copies measure fielding development? (report only)", "",
           "Definitions in the header of `defense_development.py` (section provenance).", "",
           "| league | as-of copy: ratings date / last game | later copy: ratings date | rated in both | all ten fielding tools "
           "identical | four hitting tools identical | listed position changed | `ratings_history` fielding columns |",
           "|---|---|---|---|---|---|---|---|"]
    cols = ", ".join(TOOLS + HIT)
    for lg, label in LEAGUES:
        a = _ro(BASE / "asof" / "frozen" / lg / "league.db")
        b = _ro(BASE / "baseline-s112" / "frozen" / lg / "league.db")
        ra = {int(r[0]): tuple(r[1:]) for r in a.execute(f"SELECT player_id, {cols} FROM latest_ratings")}
        rb = {int(r[0]): tuple(r[1:]) for r in b.execute(f"SELECT player_id, {cols} FROM latest_ratings")}
        both = [p for p in ra if p in rb]
        k = len(TOOLS)
        same_f = sum(1 for p in both if ra[p][:k] == rb[p][:k])
        same_h = sum(1 for p in both if ra[p][k:] == rb[p][k:])
        pa = {int(r[0]): r[1] for r in a.execute("SELECT player_id, pos FROM players")}
        pb = {int(r[0]): r[1] for r in b.execute("SELECT player_id, pos FROM players")}
        moved = sum(1 for p in pa if p in pb and pa[p] != pb[p])
        hcols = {r[1] for r in b.execute("PRAGMA table_info(ratings_history)")}
        fh = [t for t in TOOLS if t in hcols]
        ad = a.execute("SELECT MAX(snapshot_date) FROM ratings").fetchone()[0]
        ag = a.execute("SELECT MAX(date) FROM games").fetchone()[0]
        bd = b.execute("SELECT MAX(snapshot_date) FROM ratings").fetchone()[0]
        out.append(f"| {label} | {ad} / {ag} | {bd} | {len(both):,} | {same_f:,} ({100 * same_f / max(1, len(both)):.1f}%) | "
                   f"{same_h:,} ({100 * same_h / max(1, len(both)):.1f}%) | {moved} of {len(pa):,} | "
                   f"{', '.join(fh) if fh else 'none'} |")
    out.append("")
    return out


# ---------------------------------------------------------------------------
# facets (Step 2)
# ---------------------------------------------------------------------------

def _universe(conn: sqlite3.Connection) -> set[int]:
    orgs = tr.primary_orgs(conn)
    return {int(r[0]) for r in conn.execute(
        f"SELECT p.player_id, {ORG_ID_SQL} FROM players p WHERE COALESCE(p.free_agent, 0) = 0 AND COALESCE(p.team_id, 0) != 0")
        if r[1] is not None and int(r[1]) in orgs}


class Gold:
    """One evaluated golden league: run-space calibration, stored evaluations and the latest ratings."""

    def __init__(self, gold: str, lg: str) -> None:
        self.dir = BASE / gold / lg
        self.ctx = load_evaluation_context(self.dir)
        self.rs = dict(self.ctx.run_space or {})
        self.pm = load_positional_models(self.ctx.weights)
        self.conn = _ro(self.dir / "league.db")
        self.scale = self.ctx.ratings_scale
        self.recs = {int(r["player_id"]): r for r in store.evaluation_records(self.conn)}
        self.uni = _universe(self.conn)
        self.lr = {int(r["player_id"]): dict(r) for r in self.conn.execute("SELECT * FROM latest_ratings")}

    def _n(self, v: Any) -> Optional[float]:
        return None if v is None else norm_continuous(v, self.scale)

    def tools(self, pid: int, potential: bool) -> dict[str, Optional[float]]:
        x = self.lr[pid]
        pre = "pot_" if potential else ""
        return {"contact": self._n(x[pre + "cntct"]), "gap": self._n(x[pre + "gap"]), "power": self._n(x[pre + "pow"]),
                "eye": self._n(x[pre + "eye"]), "speed": self._n(x["speed"]), "steal": self._n(x["steal"]),
                "stl_rt": self._n(x["stl_rt"])}

    def defense(self, pid: int) -> dict[str, Optional[float]]:
        x = self.lr[pid]
        return {t: self._n(x[t]) for t in TOOLS}

    def facets(self, pid: int, potential: bool,
               defense: Optional[dict[str, Optional[float]]] = None) -> Optional[dict[str, float]]:
        r = self.recs.get(pid)
        if r is None or pid not in self.lr or not self.rs.get("tool_woba_fit"):
            return None
        b = r["bucket"]
        tl = self.tools(pid, potential)
        w = project_woba_hitter(tl, self.rs)
        if w is None:
            return None
        rpw = (self.rs.get("anchor") or {}).get("runs_per_win", 9.5)
        d = defense if defense is not None else self.defense(pid)
        f = {"bat": fr.bat_runs(w, self.rs.get("lg_woba", 0.320), self.rs.get("woba_scale", 1.28), 600.0),
             "br": fr.baserunning_runs(tl, self.rs.get("br_curve")),
             "fld": fr.fielding_runs(d, b, self.rs.get("def_curve"), self.pm),
             "pos": fr.positional_adj_runs(b, rpw)}
        f["total"] = f["bat"] + f["br"] + f["fld"] + f["pos"]
        f["comp"] = float(fr.runs_to_composite(f["total"], self.rs.get("comp_mapping"), b))
        return f


FACETS = ("bat", "br", "fld", "pos", "total", "comp")


def _mean_row(label: str, fs: Sequence[dict[str, float]]) -> str:
    if not fs:
        return f"| {label} | 0 | " + " | ".join("-" for _ in FACETS) + " |"
    return f"| {label} | {len(fs)} | " + " | ".join(
        f"{st.mean(f[k] for f in fs):.1f}" if k == "comp" else f"{st.mean(f[k] for f in fs):+.1f}" for k in FACETS) + " |"


def cross_section(g: Gold, hit: dict[int, Any]) -> dict[str, dict[str, dict[str, float]]]:
    """Mean 20-80 fielding tool per bucket and age band at the gold snapshot (rostered hitters)."""
    acc: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for p, r in hit.items():
        lab = _band(int(r["age"]))
        if lab is None:
            continue
        for t, v in g.defense(p).items():
            if v is not None:
                acc[(r["bucket"], lab, t)].append(v)
    out: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    for (b, lab, t), xs in acc.items():
        out[b][lab][t] = st.mean(xs)
    return out


def bound_tools(tools: dict[str, Optional[float]], bucket: str, age: int,
                cs: dict[str, dict[str, dict[str, float]]]) -> dict[str, Optional[float]]:
    """Current fielding plus the bucket's cross-sectional rise from the player's age band to 25-27 (floored at 0)."""
    lab = _band(age)
    out: dict[str, Optional[float]] = {}
    for t, v in tools.items():
        hi, lo = cs.get(bucket, {}).get("25-27", {}).get(t), cs.get(bucket, {}).get(lab or "", {}).get(t)
        out[t] = v if v is None or hi is None or lo is None else min(max(80.0, v), v + max(0.0, hi - lo))
    return out


def section_facets(gold: str) -> list[str]:
    out = ["# Step 2: facet breakdown of the top end (report only)", "",
           "Definitions in the header of `defense_development.py` (section facets). Runs per facet (600-PA basis); comp = "
           "the recomputed 20-80 composite. The defensive-development rows are an UPPER BOUND (the whole cross-sectional rise "
           "taken as development), not a measurement: Step 1 found no second fielding observation.", ""]
    for lg, label in LEAGUES:
        g = Gold(gold, lg)
        hit = {p: r for p, r in g.recs.items() if p in g.uni and r["age"] is not None
               and r["bucket"] not in ("SP", "RP") and p in g.lr}
        tool = {p: g.lr[p]["tool_only_score"] for p in hit}
        cs = cross_section(g, hit)
        chk_c: list[bool] = []
        chk_t: list[bool] = []
        dif_c: list[float] = []
        dif_t: list[float] = []
        today = [p for p, r in hit.items() if 25 <= r["age"] <= 30 and (tool[p] or 0) >= 60]
        for p, r in hit.items():
            if 25 <= r["age"] <= 30 and tool[p] is not None:
                f = g.facets(p, False)
                if f is not None:
                    chk_c.append(abs(f["comp"] - float(tool[p])) <= 1.0)
                    dif_c.append(f["comp"] - float(tool[p]))
        tf = [f for f in (g.facets(p, False) for p in today) if f is not None]
        cohorts = {a: [p for p, r in hit.items() if r["age"] == a] for a in (18, 19, 20, 21)}
        pot_f: dict[int, Optional[dict[str, float]]] = {}
        dev_f: dict[int, Optional[dict[str, float]]] = {}
        for a, ps in cohorts.items():
            for p in ps:
                f = g.facets(p, True)
                pot_f[p] = f
                dev_f[p] = None if f is None else g.facets(p, True, bound_tools(g.defense(p), hit[p]["bucket"], a, cs))
                ce = hit[p]["ceiling"]
                if f is not None and ce is not None:
                    chk_t.append(abs(max(f["comp"], float(tool[p] or 0)) - float(ce)) <= 1.0)
                    dif_t.append(max(f["comp"], float(tool[p] or 0)) - float(ce))
        out += [f"## {label} (`{gold}`)", "",
                f"Recomputed composite within 1 point of the stored: tool composite (ages 25-30) {100 * st.mean(chk_c):.0f}% of "
                f"{len(chk_c)} (mean recomputed - stored {st.mean(dif_c):+.2f}, mean |difference| "
                f"{st.mean(abs(x) for x in dif_c):.2f}); ceiling (cohorts 18-21) "
                f"{100 * st.mean(chk_t) if chk_t else float('nan'):.0f}% of {len(chk_t)} (mean {st.mean(dif_t) if dif_t else 0:+.2f}, "
                f"|difference| {st.mean(abs(x) for x in dif_t) if dif_t else 0:.2f}).", "",
                "| group | n | bat | baserunning | fielding | positional | total | comp |", "|---|---|---|---|---|---|---|---|"]
        out.append(_mean_row("today: tool composite >= 60, ages 25-30 (current)", tf))
        top_all: list[dict[str, float]] = []
        for a, ps in cohorts.items():
            fs = [f for f in (pot_f[p] for p in ps) if f is not None]
            hi = [f for p in ps if (f := pot_f[p]) is not None and float(hit[p]["ceiling"] or 0) >= 60]
            top_all += hi
            out.append(_mean_row(f"cohort {a}, all (full realization)", fs))
            out.append(_mean_row(f"cohort {a}, ceiling >= 60", hi))
        out.append(_mean_row("cohorts 18-21, ceiling >= 60", top_all))
        if tf and top_all:
            out.append("| difference: today >= 60 minus cohorts 18-21 ceiling >= 60 | | " + " | ".join(
                f"{st.mean(f[k] for f in tf) - st.mean(f[k] for f in top_all):+.1f}" for k in FACETS) + " |")
        bk_t: dict[str, int] = defaultdict(int)
        for p in today:
            bk_t[hit[p]["bucket"]] += 1
        bk_y: dict[str, int] = defaultdict(int)
        for ps in cohorts.values():
            for p in ps:
                if float(hit[p]["ceiling"] or 0) >= 60:
                    bk_y[hit[p]["bucket"]] += 1
        out += ["", "Buckets: today >= 60: " + ", ".join(f"{k} {v}" for k, v in sorted(bk_t.items())) +
                "; cohorts 18-21 ceiling >= 60: " + ", ".join(f"{k} {v}" for k, v in sorted(bk_y.items())) + ".", ""]
        # the cross-sectional rise (the planning session's observation)
        out += ["Cross-sectional fielding rise, mean at 25-27 minus mean at 17-18 (bucket, rostered hitters; selection and "
                "development mixed):", "", "| bucket | " + " | ".join(TOOLS) + " |", "|---|" + "---|" * len(TOOLS)]
        for b in ("C", "SS", "2B", "3B", "CF", "COF"):
            cells = []
            for t in TOOLS:
                hi_, lo_ = cs.get(b, {}).get("25-27", {}).get(t), cs.get(b, {}).get("17-18", {}).get(t)
                cells.append("-" if hi_ is None or lo_ is None else f"{hi_ - lo_:+.1f}")
            out.append(f"| {b} | " + " | ".join(cells) + " |")
        out.append("")
        # upper bound applied to the young ceilings
        today_n = {T: sum(1 for p, r in hit.items() if 25 <= r["age"] <= 30 and (tool[p] or 0) >= T) / 6 for T in (60, 65)}

        def before(p: int) -> float:
            return max(float(hit[p]["ceiling"] or 0), float(tool[p] or 0))

        def after(p: int) -> float:
            f0, f1 = pot_f.get(p), dev_f.get(p)
            return before(p) + ((f1["comp"] - f0["comp"]) if f0 is not None and f1 is not None else 0.0)
        def shares(p: int) -> list[tuple[float, float]]:
            """(weight, F) of the stored closure-Beta outcome distribution; [] when the player has none."""
            r = hit[p]
            if not (r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5 and (r["age"] or 99) <= 25
                    and r["fv_if_works"] is not None):
                return []
            inp = _stored_hitter_inputs(g.conn, g.ctx, p)
            d = inp["dist"] if inp else None
            if d is None:
                return []
            span = d.ceiling_war - d.floor_war
            if span <= 0 or d.is_point_mass:
                return [(1.0, 0.0)]
            return [(w, (v - d.floor_war) / span) for w, v in d.points(256)]

        def projected(p: int, T: float, bound: bool) -> float:
            """P(composite at 27 >= T): current + F x (ceiling - current), plus the fielding gain on every path (bound)."""
            t = float(tool[p] or 0)
            ce = before(p)
            add = (after(p) - ce) if bound else 0.0
            sh = shares(p)
            if not sh:
                return 1.0 if t + add >= T else 0.0
            return sum(w for w, f in sh if t + f * (ce - t) + add >= T)
        out += ["Upper bound applied to the young (fielding runs gained: cohort mean / up-the-middle mean "
                f"({', '.join(UTM)}); composite points gained at the ceiling; then the cohort's count reaching T, "
                "full realization (ceiling) and projected at 27 (closure-Beta, stored distribution; the gain added on every "
                "path), before -> after, against today per age-year; ratio = projected / today):", "",
                "| cohort | n | fielding runs gained | composite points gained | >= 60: ceiling | >= 60: projected (ratio) | "
                ">= 65: ceiling | >= 65: projected (ratio) |", "|---|---|---|---|---|---|---|---|"]
        for a, ps in cohorts.items():
            ok = [p for p in ps if pot_f[p] is not None and dev_f[p] is not None]
            gr = [dev_f[p]["fld"] - pot_f[p]["fld"] for p in ok]  # type: ignore[index]
            gr_u = [dev_f[p]["fld"] - pot_f[p]["fld"] for p in ok if hit[p]["bucket"] in UTM]  # type: ignore[index]
            gc = [after(p) - before(p) for p in ok]
            gc_u = [after(p) - before(p) for p in ok if hit[p]["bucket"] in UTM]
            cells = []
            for T in (60, 65):
                b0 = sum(1 for p in ps if before(p) >= T)
                b1 = sum(1 for p in ps if after(p) >= T)
                p0 = sum(projected(p, T, False) for p in ps)
                p1 = sum(projected(p, T, True) for p in ps)
                tn = today_n[T]
                rat = (f"{p0 / tn:.2f} -> {p1 / tn:.2f}") if tn else "-"
                cells += [f"{b0} -> {b1} (today {tn:.1f})", f"{p0:.2f} -> {p1:.2f} ({rat})"]

            def m(xs: Sequence[float]) -> str:
                return f"{st.mean(xs):+.1f}" if xs else "-"
            out.append(f"| {a} | {len(ps)} | {m(gr)} / {m(gr_u)} | {m(gc)} / {m(gc_u)} | " + " | ".join(cells) + " |")
        out += [""] + _named(g, hit, cs) + [""]
    return out


NAMES = ("Konnor Griffin", "Chad Nance", "Rusty Davis", "Noel Rosner", "Joe Read", "Kevin Mead", "Victor Vallejos",
         "Jim Musser")


def _named(g: Gold, hit: dict[int, Any], cs: dict[str, dict[str, dict[str, float]]]) -> list[str]:
    """The named prospects of this league: the upper bound's effect on the closure-Beta FV (floor and ceiling moved by the
    fielding gain in composite points, i.e. the gain on every path), rebuilt through ``prospect_dist``."""
    from statsplusplus.data.prospect_valuation import outcome_context, prospect_dist, ratings_penalty
    from statsplusplus.evaluation.constants import REPLACEMENT_WAR
    from statsplusplus.evaluation.surplus import fv_from_peak_war
    names = {str(r[1]): int(r[0]) for r in g.conn.execute(
        f"SELECT player_id, name FROM players WHERE name IN ({','.join('?' * len(NAMES))})", NAMES)}
    octx = outcome_context(g.ctx)
    rows = []
    wf = (g.rs.get("anchor") or {}).get("sat_bot")
    for nm, p in names.items():
        r = g.recs.get(p)     # not only the rostered universe: Griffin is an unsigned draft-pool player
        if r is None or r["bucket"] in ("SP", "RP") or p not in g.lr or r["age"] is None or octx is None or r["fv_if_works"] is None or g.lr[p]["tool_only_score"] is None:
            continue
        f0 = g.facets(p, True)
        f1 = g.facets(p, True, bound_tools(g.defense(p), r["bucket"], int(r["age"]), cs))
        if f0 is None or f1 is None:
            continue
        dl = f1["comp"] - f0["comp"]
        t, ce = float(g.lr[p]["tool_only_score"]), float(r["ceiling"])
        pen = ratings_penalty(g.lr[p]["acc"], g.lr[p]["cntct_l"], g.lr[p]["cntct_r"], g.scale)
        vals = []
        for add in (0.0, dl):
            d = prospect_dist(octx, t + add, ce + add, r["age"], r["level"], r["bucket"], 0, 0.0)
            fv = max(20.0, float(fv_from_peak_war(d.mean_war_floored(REPLACEMENT_WAR), r["bucket"], None, war_floor=wf)) - pen)
            vals.append((fv, 100 * d.star_prob))
        rows.append(f"| {nm} ({r['bucket']}, {r['age']}) | {t:.0f} / {ce:.0f} | {float(r['fv_continuous']):.1f} | "
                    f"{f1['fld'] - f0['fld']:+.1f} | {dl:+.1f} | {vals[0][0]:.1f} -> {vals[1][0]:.1f} | "
                    f"{vals[0][1]:.1f} -> {vals[1][1]:.1f} |")
    if not rows:
        return []
    return ["Named prospects, upper bound, closure-Beta engine rebuilt (stored fv_continuous beside the rebuild):", "",
            "| player | current / ceiling | stored fv_continuous | fielding runs gained | composite points | "
            "fv_continuous rebuilt: before -> after | Star %: before -> after |", "|---|---|---|---|---|---|---|"] + rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--gold", default="golden-pos-H2")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--sections", nargs="+", default=["provenance", "facets"])
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    if "provenance" in a.sections:
        (a.out_dir / "provenance.md").write_text("\n".join(section_provenance()) + "\n")
        print(a.out_dir / "provenance.md", flush=True)
    if "facets" in a.sections:
        (a.out_dir / "facets.md").write_text("\n".join(section_facets(a.gold)) + "\n")
        print(a.out_dir / "facets.md", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
