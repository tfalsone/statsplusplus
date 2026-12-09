"""Checkpoint scorecard, scoring step: old engine (main) vs new engine (branch) on the as-of data. Research only, read-only.

Inputs: the two engine runs of ``scorecard_build.py`` (``data/baselines/scorecard/{old,new}/root/data/<league>``) and the
frozen outcome data (``data/baselines/baseline-s112/frozen/<league>``). Nothing is written except the markdown report.
Nothing here is a tuning target.

    python3 scripts/research/scorecard_score.py [--out data/baselines/scorecard/report.md]

Sections: 1 established players, 2 prospects (+ C by FV tier), 3 calibration (new engine), 4 consistency,
A top end (ceiling >= 65, age <= 21), B relievers.
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data.db import init_schema  # noqa: E402
BASE = ROOT / "data" / "baselines"
SC = BASE / "scorecard"
NEW = "new2"      # the new engine's run (new = HEAD 1612901; new2 = with the pooled pitcher spine)
ASOF = BASE / "asof" / "frozen"
OUT = BASE / "baseline-s112" / "frozen"

# out_year: the scored season; k: seasons from the as-of state year to it (path index); window: ratings snapshots.
CFG: dict[str, dict[str, Any]] = {
    "vmlb": dict(out_year=2034, k=1, d0="2033-09-16", d1="2034-10-07", scaled=False, loo="vMLB"),
    "emlb": dict(out_year=2034, k=1, d0="2033-11-09", d1="2034-07-03", scaled=True, loo=None),
    "ppl": dict(out_year=1953, k=0, d0="1953-04-10", d1="1954-03-08", scaled=False, loo="PPL"),
}
MIN_PA, MIN_IP = {False: 130, True: 80}, {False: 30.0, True: 15.0}
# Finalization STATUS 3ll / 3mm: the as-of copies are rebuilds from ratings_history, which held no fielding then.
ASOF_CAVEAT = ("> **Caveat (STATUS 3ll / 3mm):** the as-of prospect evaluations used fielding ratings and listed positions from "
               "1.5-2.6 seasons later: the as-of copies were rebuilt from `ratings_history`, which held no fielding then, so the "
               "later fielding and positions were carried in. The hitter prospect results (sections 2, C and A) carry this bias; a clean rebuild "
               "needs a real earlier fielding snapshot, which `ratings_history` stores from 2035-07-20 (vMLB) / 1956-05-21 (PPL) on.\n")
FULL_PA, FULL_IP = 600.0, {"SP": 180.0, "RP": 65.0}
SC_BANDS = ((0.0, 0.3), (0.3, 0.7), (0.7, 0.95), (0.95, 1.01))
ORG_LEVELS = ("Rookie", "A-Short", "A", "AA", "AAA")
AMATEUR_LEVELS = ("Draft", "HS", "College")


def ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def eng_db(v: str, lg: str) -> sqlite3.Connection:
    d = SC / (NEW if v == "new" else v) / "root" / "data" / lg
    if v == "old":      # the old engine's tables lack the branch's additive columns; this branch's schema migration adds them
        init_schema(d)
    return sqlite3.connect(d / "league.db")


# ---------------------------------------------------------------------------
# small statistics
# ---------------------------------------------------------------------------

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


def spearman(x: Sequence[float], y: Sequence[float]) -> Optional[float]:
    if len(x) < 8:
        return None
    a, b = _ranks(x), _ranks(y)
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    sa = math.sqrt(sum((v - ma) ** 2 for v in a))
    sb = math.sqrt(sum((v - mb) ** 2 for v in b))
    if sa == 0 or sb == 0:
        return None
    return sum((p - ma) * (q - mb) for p, q in zip(a, b)) / (sa * sb)


def r2(pred: Sequence[float], y: Sequence[float]) -> float:
    m = sum(y) / len(y)
    sst = sum((v - m) ** 2 for v in y)
    return 1.0 - sum((p - v) ** 2 for p, v in zip(pred, y)) / sst if sst else float("nan")


def f(v: Optional[float], d: int = 2) -> str:
    return "-" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:.{d}f}"


def mean(x: Sequence[float]) -> Optional[float]:
    return sum(x) / len(x) if x else None


# ---------------------------------------------------------------------------
# data loading
# ---------------------------------------------------------------------------

def season_lines(conn: sqlite3.Connection) -> dict[str, dict[int, dict[int, dict[str, float]]]]:
    """Per player and year (stints summed): hitters pa / war, pitchers ip / blended war / g / gs / sv."""
    bat: dict[int, dict[int, dict[str, float]]] = defaultdict(dict)
    for pid, y, pa, w in conn.execute("SELECT player_id, year, SUM(pa), SUM(war) FROM mlb_batting_stats WHERE split_id=1 GROUP BY 1, 2"):
        bat[int(pid)][int(y)] = {"pa": float(pa or 0), "war": float(w or 0)}
    pit: dict[int, dict[int, dict[str, float]]] = defaultdict(dict)
    for pid, y, outs, w, g, gs, sv in conn.execute(
            """SELECT player_id, year, SUM(outs), SUM((war + COALESCE(ra9war, war)) / 2.0), SUM(g), SUM(gs), SUM(sv)
               FROM mlb_pitching_stats WHERE split_id=1 GROUP BY 1, 2"""):
        pit[int(pid)][int(y)] = {"ip": float(outs or 0) / 3.0, "war": float(w or 0), "g": float(g or 0),
                                 "gs": float(gs or 0), "sv": float(sv or 0)}
    return {"bat": bat, "pit": pit}      # type: ignore[dict-item]


def projections(v: str, lg: str, k: int, out_year: int) -> dict[int, float]:
    """Projected WAR in the scored season: new = the stored value path at that season, old = captured breakdown[k]."""
    c = eng_db(v, lg)
    if v == "new":
        out: dict[int, float] = {}
        for r in store.evaluation_records(c):
            if r["level"] == "MLB":
                out.update({int(r["player_id"]): float(y.war) for y in store.get_path(c, int(r["player_id"])) if y.season == out_year})
        return out
    raw = json.loads((SC / "old" / "root" / "data" / lg / "year1_war.json").read_text())
    return {int(p): float(w[k]) for p, w in raw.items() if len(w) > k}


class League:
    """Everything one league's scoring needs, loaded once."""

    def __init__(self, lg: str) -> None:
        self.lg, self.cfg = lg, CFG[lg]
        self.asof = ro(ASOF / lg / "league.db")
        self.out = ro(OUT / lg / "league.db")
        self.a_lines = season_lines(self.asof)
        self.o_lines = season_lines(self.out)
        self.state_year = int(json.loads((ASOF / lg / "config" / "state.json").read_text())["year"])
        self.ev: dict[str, dict[int, dict[str, Any]]] = {}
        self.proj: dict[str, dict[int, float]] = {}
        for v in ("old", "new"):
            c = eng_db(v, lg)
            self.ev[v] = {int(r["player_id"]): r for r in store.evaluation_records(c)}
            self.proj[v] = projections(v, lg, self.cfg["k"], self.cfg["out_year"])
        self.names = {int(p): n for p, n in self.out.execute("SELECT player_id, name FROM players")}
        self.pos = {int(p): (pos, role) for p, pos, role in self.out.execute("SELECT player_id, pos, role FROM players")}

    # -- usage role of a pitcher at the as-of date -------------------------------------------------------------
    def last_pitch_line(self, pid: int) -> Optional[dict[str, float]]:
        ys = self.a_lines["pit"].get(pid) or {}
        for y in sorted(ys, reverse=True):
            if ys[y]["ip"] > 0:
                return {**ys[y], "year": float(y)}
        return None

    def role(self, pid: int) -> str:
        e = self.ev["new"].get(pid) or self.ev["old"][pid]
        if e["bucket"] not in ("SP", "RP"):
            return "H"
        line = self.last_pitch_line(pid)
        if line and line["g"] > 0:
            return "SP" if line["gs"] / line["g"] >= 0.5 else "RP"
        return str(e["bucket"])

    def last_war(self, pid: int, hitter: bool) -> Optional[float]:
        ys = self.a_lines["bat" if hitter else "pit"].get(pid) or {}
        return ys[max(ys)]["war"] if ys else None


# ---------------------------------------------------------------------------
# 1 established players, B relievers
# ---------------------------------------------------------------------------

def established_rows(L: League) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    scaled = L.cfg["scaled"]
    for pid, e in L.ev["new"].items():
        o = L.ev["old"].get(pid)
        if o is None or e["level"] != "MLB" or o["level"] != "MLB":
            continue
        if pid not in L.proj["new"] or pid not in L.proj["old"]:
            continue
        role = L.role(pid)
        if role == "H":
            ln = L.o_lines["bat"].get(pid, {}).get(L.cfg["out_year"])
            if not ln or ln["pa"] < MIN_PA[scaled]:
                continue
            actual = ln["war"] * (FULL_PA / ln["pa"]) if scaled else ln["war"]
        else:
            ln = L.o_lines["pit"].get(pid, {}).get(L.cfg["out_year"])
            if not ln or ln["ip"] < MIN_IP[scaled]:
                continue
            actual = ln["war"] * (FULL_IP[role] / ln["ip"]) if scaled else ln["war"]
        lw = L.last_war(pid, role == "H")
        line = L.last_pitch_line(pid) if role != "H" else None
        out.append({"pid": pid, "role": role, "actual": actual, "old": L.proj["old"][pid], "new": L.proj["new"][pid],
                    "sc": float(e["stat_confidence"] or 0), "last": lw, "sv": (line or {}).get("sv", 0.0),
                    "old_peak": float(o["peak_war"] or 0), "new_peak": float(e["peak_war"] or 0), "age": e["age"]})
    return out


def sc_band(x: float) -> str:
    for lo, hi in SC_BANDS:
        if lo <= x < hi:
            return f"{lo:.2f}-{min(hi, 1.0):.2f}"
    return "?"


def section_established(Ls: dict[str, League], rows: dict[str, list[dict[str, Any]]], w: list[str]) -> None:
    w.append("## 1. Established players: next-season WAR\n")
    w.append("Projection = each engine's expected WAR for the scored season (old: `compute_player_value` breakdown at that season; "
             "new: the stored value path). Actual = that season's WAR (pitchers blended war/ra9war); hitters >= 130 PA, pitchers >= 30 IP "
             "(eMLB: partial season, >= 80 PA / 15 IP, WAR rescaled to 600 PA / 180 IP SP / 65 IP RP). Persistence = last season's WAR "
             "(same rescaling is NOT applied to it; reference only). Bias = mean(actual - projected).\n")
    w.append("| league | role | n | R² old | R² new | new - old | bias old | bias new | RMSE old | RMSE new | R² persistence | within .02? |")
    w.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for lg, rs in rows.items():
        for role in ("H", "SP", "RP"):
            sel = [r for r in rs if r["role"] == role]
            if len(sel) < 15:
                w.append(f"| {lg} | {role} | {len(sel)} | - | - | - | - | - | - | - | - | n too small |")
                continue
            y = [r["actual"] for r in sel]
            ro_, rn_ = r2([r["old"] for r in sel], y), r2([r["new"] for r in sel], y)
            per = [r for r in sel if r["last"] is not None]
            rp = r2([r["last"] for r in per], [r["actual"] for r in per]) if len(per) >= 15 else None
            rm = lambda key: math.sqrt(sum((r[key] - r["actual"]) ** 2 for r in sel) / len(sel))  # noqa: E731
            ok = "yes" if rn_ >= ro_ - 0.02 else "NO"
            w.append(f"| {lg} | {role} | {len(sel)} | {f(ro_,3)} | {f(rn_,3)} | {rn_ - ro_:+.3f} | "
                     f"{mean([r['actual'] - r['old'] for r in sel]):+.2f} | {mean([r['actual'] - r['new'] for r in sel]):+.2f} | "
                     f"{f(rm('old'))} | {f(rm('new'))} | {f(rp,3)} | {ok} |")
    w.append("\nBias by stat-confidence band (new engine's `stat_confidence`, same players for both engines): mean(actual - projected), n.\n")
    w.append("| league | role | band | n | actual | bias old | bias new |")
    w.append("|---|---|---|---|---|---|---|")
    for lg, rs in rows.items():
        for role in ("H", "SP", "RP"):
            for lo, hi in SC_BANDS:
                sel = [r for r in rs if r["role"] == role and lo <= r["sc"] < hi]
                if len(sel) < 8:
                    continue
                w.append(f"| {lg} | {role} | {lo:.2f}-{min(hi,1.0):.2f} | {len(sel)} | {mean([r['actual'] for r in sel]):.2f} | "
                         f"{mean([r['actual'] - r['old'] for r in sel]):+.2f} | {mean([r['actual'] - r['new'] for r in sel]):+.2f} |")


def section_relievers(Ls: dict[str, League], rows: dict[str, list[dict[str, Any]]], w: list[str]) -> None:
    w.append("\n## B. Established relievers (role by usage)\n")
    w.append("Bands are the reliever's WAR in his last as-of season (known ex ante). Projected = year projection for the scored season; "
             "peak = stored `peak_war` (what the preview compared).\n")
    w.append("| league | last-season WAR band | n | last WAR | actual | old proj | new proj | actual - old | actual - new | old peak | new peak |")
    w.append("|---|---|---|---|---|---|---|---|---|---|---|")
    bands = ((-9, 0.25), (0.25, 0.75), (0.75, 1.25), (1.25, 99))
    for lg, rs in rows.items():
        rp = [r for r in rs if r["role"] == "RP" and r["last"] is not None]
        for lo, hi in list(bands) + [(-9, 99)]:
            sel = [r for r in rp if lo <= r["last"] < hi]
            if len(sel) < 5:
                continue
            lab = "all" if (lo, hi) == (-9, 99) else (f"< {hi}" if lo == -9 else (f">= {lo}" if hi == 99 else f"{lo}-{hi}"))
            w.append(f"| {lg} | {lab} | {len(sel)} | {mean([r['last'] for r in sel]):.2f} | {mean([r['actual'] for r in sel]):.2f} | "
                     f"{mean([r['old'] for r in sel]):.2f} | {mean([r['new'] for r in sel]):.2f} | "
                     f"{mean([r['actual'] - r['old'] for r in sel]):+.2f} | {mean([r['actual'] - r['new'] for r in sel]):+.2f} | "
                     f"{mean([r['old_peak'] for r in sel]):.2f} | {mean([r['new_peak'] for r in sel]):.2f} |")
    w.append("\nNamed closers (top 8 by saves in the last as-of season among scored relievers): actual vs projected next season.\n")
    w.append("| league | closer | age | saves (last) | last WAR | actual | old proj | new proj | old peak | new peak |")
    w.append("|---|---|---|---|---|---|---|---|---|---|")
    for lg, rs in rows.items():
        top = sorted([r for r in rs if r["role"] == "RP"], key=lambda r: -r["sv"])[:8]
        for r in top:
            w.append(f"| {lg} | {Ls[lg].names.get(r['pid'], r['pid'])} | {r['age']} | {r['sv']:.0f} | {f(r['last'])} | {r['actual']:.2f} | "
                     f"{r['old']:.2f} | {r['new']:.2f} | {r['old_peak']:.2f} | {r['new_peak']:.2f} |")


# ---------------------------------------------------------------------------
# 2 prospects
# ---------------------------------------------------------------------------

def outcome_ruler(L: League) -> tuple[dict[str, dict[int, Any]], Optional[str]]:
    """Per player type, the window's DevObs (``grow`` = change in tool-only current grade, ``gap`` = potential - current)."""
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data import development_rates as dr
    from statsplusplus.models.development import MeasureSpec, NoiseModel
    ctx = load_evaluation_context(OUT / L.lg)
    fit = (ctx.run_space or {}).get("tool_woba_fit")
    res: dict[str, dict[int, Any]] = {}
    why: Optional[str] = None
    spec = MeasureSpec(noise=False, trim_top=0.0, annualize_quantiles=False)
    for name, kind, ft in (("H", dr.HITTER, fit), ("P", dr.PITCHER, None)):
        h = dr._History(L.out, kind, ctx.ratings_scale, ft, None)
        bad = h.exclusion_reason(L.cfg["d0"], L.cfg["d1"])
        if bad:
            why = bad
            res[name] = {}
            continue
        res[name] = {o.pid: o for o in h.observations(L.cfg["d0"], L.cfg["d1"], spec, NoiseModel.none(), 0)}
    return res, why


def arrived(L: League) -> set[int]:
    y = L.cfg["out_year"]
    s = {p for p, ys in L.o_lines["bat"].items() if ys.get(y, {}).get("pa", 0) > 0}
    s |= {p for p, ys in L.o_lines["pit"].items() if ys.get(y, {}).get("ip", 0) > 0}
    return s


def prospect_pop(L: League, levels: Sequence[str]) -> list[dict[str, Any]]:
    """Prospects graded by both engines (non-MLB, FV present in both)."""
    out = []
    for pid, e in L.ev["new"].items():
        o = L.ev["old"].get(pid)
        if o is None or e["level"] not in levels or o["level"] not in levels:
            continue
        if e["fv"] is None or o["fv"] is None or e["stat_confidence"] is None or float(e["stat_confidence"]) >= 0.5:
            continue
        out.append({"pid": pid, "hit": e["bucket"] not in ("SP", "RP"), "age": e["age"], "level": e["level"], "ceiling": e["ceiling"],
                    "fv_o": store.prospect_rank_score(float(o["fv_continuous"] or o["fv"]), o["peak_war"]),
                    "fv_n": store.prospect_rank_score(float(e["fv_continuous"] or e["fv"]), e["peak_war"]),
                    "tier_o": o["fv"], "tier_n": e["fv"],
                    "s_o": float(o["surplus"] or 0), "s_n": float(e["surplus"] or 0),
                    "floor_o": float(o["composite"] or 0), "floor_n": float(e["composite"] or 0)})
    return out


def attach_outcomes(L: League, pop: list[dict[str, Any]], ruler: dict[str, dict[int, Any]], arr: set[int]) -> None:
    for r in pop:
        ob = ruler["H" if r["hit"] else "P"].get(r["pid"])
        r["grow"] = ob.grow if ob else None
        r["closed"] = ob.grow / ob.gap if ob else None
        r["gap"], r["years"], r["oage"] = (ob.gap, ob.years, ob.age) if ob else (None, None, None)
        r["arr"] = 1.0 if r["pid"] in arr else 0.0


def rho_row(sel: list[dict[str, Any]], outcome: str) -> list[Optional[float]]:
    s = [r for r in sel if r.get(outcome) is not None]
    y = [r[outcome] for r in s]
    return [spearman([r[k] for r in s], y) for k in ("fv_o", "fv_n", "floor_o", "floor_n", "s_o", "s_n")] + [float(len(s))]


def section_prospects(Ls: dict[str, League], pops: dict[tuple[str, str], list[dict[str, Any]]], whys: dict[str, Optional[str]], w: list[str]) -> None:
    w.append("\n## 2. Prospects: rank correlation of FV / surplus / floor-only with later outcomes\n")
    w.append(ASOF_CAVEAT)
    w.append("Population: non-MLB players graded by both engines with stat confidence < 0.5 (the `prospect_fv` rule); org = Rookie..AAA, "
             "amateur = Draft / HS / College. FV = the shared prospect ranking key `(fv_continuous, peak_war)` as one score (`evaluation_store.prospect_rank_score`); floor-only = the engine's as-of `composite` (current ratings, no "
             "development). (a) progress = change in tool-only current grade (hitters: batting wOBA from the tools; pitchers: mean "
             "stuff / movement / control points) over the window, and the share of the starting gap it closes; players with no gap, "
             "established hitters (>= 250 PA) and ages outside 17-26 are not in (a). (b) arrival = any MLB appearance in the scored "
             "season. Spearman rho; n = players in that outcome.\n")
    for lg, why in whys.items():
        if why:
            w.append(f"- **{lg}: progress outcome unavailable** ({Ls[lg].cfg['d0']} -> {Ls[lg].cfg['d1']}: {why}); arrival only.")
    w.append("")
    w.append("| league | pop | type | outcome | n | FV old | FV new | floor old | floor new | surplus old | surplus new | new FV - old FV |")
    w.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for (lg, popname), pop in pops.items():
        for typ, sel in (("hitters", [r for r in pop if r["hit"]]), ("pitchers", [r for r in pop if not r["hit"]]), ("all", pop)):
            for oc, lab in (("grow", "(a) tool grade change"), ("closed", "(a) share of gap closed"), ("arr", "(b) MLB arrival")):
                if typ == "all" and oc == "grow":
                    continue          # different units for hitters (wOBA) and pitchers (points)
                v = rho_row(sel, oc)
                if v[-1] < 8:
                    continue
                d = (v[1] - v[0]) if v[0] is not None and v[1] is not None else None
                w.append(f"| {lg} | {popname} | {typ} | {lab} | {int(v[-1])} | " + " | ".join(f(x, 3) for x in v[:-1]) +
                         f" | {'-' if d is None else f'{d:+.3f}'} |")


def tier_of(t: Optional[int]) -> str:
    return "-" if t is None else (">=55" if t >= 55 else str(t) if t >= 40 else "<=35")


def section_tiers(pops: dict[tuple[str, str], list[dict[str, Any]]], w: list[str]) -> None:
    w.append("\n## C. Middle tiers: realized outcomes by FV tier, old vs new\n")
    w.append("Per tier of each engine's own FV: n, MLB arrival rate, mean share of gap closed. A better-ranking engine has a steeper "
             "ladder (higher tiers realize more) and puts fewer eventual arrivals in low tiers.\n")
    w.append("| league | type | tier | n old | arrival old | closed old | n new | arrival new | closed new |")
    w.append("|---|---|---|---|---|---|---|---|---|")
    for (lg, popname), pop in pops.items():
        if popname != "org":
            continue
        for typ, hit in (("hitters", True), ("pitchers", False)):
            sel = [r for r in pop if r["hit"] == hit]
            for t in (">=55", "50", "45", "40", "<=35"):
                a = [r for r in sel if tier_of(r["tier_o"]) == t]
                b = [r for r in sel if tier_of(r["tier_n"]) == t]
                if len(a) + len(b) < 6:
                    continue
                cl = lambda x: mean([r["closed"] for r in x if r["closed"] is not None])  # noqa: E731
                w.append(f"| {lg} | {typ} | {t} | {len(a)} | {f(mean([r['arr'] for r in a]), 3)} | {f(cl(a), 3)} | "
                         f"{len(b)} | {f(mean([r['arr'] for r in b]), 3)} | {f(cl(b), 3)} |")
    w.append("\nDeflation groups: prospects the old engine graded FV 50+ (org), split by how far the new FV moved them. If the deflated "
             "group realizes like the group the new engine keeps, the deflation ranks worse; if it realizes like the lower tiers, better.\n")
    w.append("| league | type | group | n | arrival | closed | mean old FV | mean new FV |")
    w.append("|---|---|---|---|---|---|---|---|")
    for (lg, popname), pop in pops.items():
        if popname != "org":
            continue
        for typ, hit in (("hitters", True), ("pitchers", False)):
            base = [r for r in pop if r["hit"] == hit and (r["tier_o"] or 0) >= 50]
            low = [r for r in pop if r["hit"] == hit and (r["tier_o"] or 0) <= 45]
            groups = (("old>=50, new drop <= 5", [r for r in base if r["tier_o"] - (r["tier_n"] or 0) <= 5]),
                      ("old>=50, new drop 10", [r for r in base if r["tier_o"] - (r["tier_n"] or 0) == 10]),
                      ("old>=50, new drop >= 15", [r for r in base if r["tier_o"] - (r["tier_n"] or 0) >= 15]),
                      ("reference: old <= 45", low))
            for lab, g in groups:
                if len(g) < 6:
                    continue
                w.append(f"| {lg} | {typ} | {lab} | {len(g)} | {f(mean([r['arr'] for r in g]), 3)} | "
                         f"{f(mean([r['closed'] for r in g if r['closed'] is not None]), 3)} | "
                         f"{f(mean([r['tier_o'] for r in g]), 1)} | {f(mean([r['tier_n'] or 0 for r in g]), 1)} |")


def attach_predicted(L: League, pop: list[dict[str, Any]]) -> None:
    """Expected change in the tool-only grade over the window under the new engine's own rates: the mean annual growth share of
    the player's age (hitters: the batting group; pitchers: the mean of the three tools) x gap x years. Same prior as the build."""
    import scorecard_build as sb
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import service
    ctx = load_evaluation_context(SC / NEW / "root" / "data" / L.lg)
    saved = sb._leave_one_out(L.cfg["loo"]) if L.cfg["loo"] else None
    try:
        hit = service.development_rates(ctx, "hitter").ages
        pit = list(service.pitcher_tool_ages(ctx).values())
    finally:
        if saved is not None:
            sb._restore(saved)
    for r in pop:
        if r.get("gap") is None:
            r["pred"] = None
            continue
        a = r["oage"]
        if r["hit"]:
            g = hit[a].growth if a in hit else None
        else:
            gs = [t[a].growth for t in pit if a in t]
            g = sum(gs) / len(gs) if len(gs) == len(pit) else None
        r["pred"] = None if g is None else g * r["gap"] * r["years"]


# ---------------------------------------------------------------------------
# A top end
# ---------------------------------------------------------------------------

def section_topend(Ls: dict[str, League], pops: dict[tuple[str, str], list[dict[str, Any]]], w: list[str]) -> None:
    w.append("\n## A. Top end: ceiling >= 65 and age <= 21 (both engines' prospects, org and amateur)\n")
    w.append("Cohort = the new engine's ceiling >= 65 and age <= 21. 'Expected' = the new engine's own mean development for each player "
             "(growth share of his age x gap x window years, the rates the FV discount is built from); realized / expected > 1 means "
             "the cohort develops faster than the model assumes. Raw share-of-gap closed is not comparable across tiers (gaps differ "
             "a lot), so the comparison is realized against expected for the same players. Comparison group = every other prospect "
             "of the same type with a window outcome. Grade change units: hitters wOBA points x 1000, pitchers mean tool points.\n")
    w.append("| league | pop | type | cohort n (in a) | realized | expected | realized / expected | others: realized / expected | cohort arrival | others arrival | mean new FV | mean old FV |")
    w.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for lg, popname in [(a, b) for a in Ls for b in ("org + amateur", "org only")]:
        pop = pops[(lg, "org")] + (pops[(lg, "amateur")] if popname == "org + amateur" else [])
        for typ, hit in (("hitters", True), ("pitchers", False)):
            sel = [r for r in pop if r["hit"] == hit]
            co = [r for r in sel if (r["ceiling"] or 0) >= 65 and (r["age"] or 99) <= 21]
            ids = {r["pid"] for r in co}
            if len(co) < 5:
                continue
            sc = 1000.0 if hit else 1.0
            def ratio(g: list[dict[str, Any]]) -> tuple[Optional[float], Optional[float], Optional[float]]:
                z = [r for r in g if r.get("pred") is not None and r.get("grow") is not None]
                if not z:
                    return None, None, None
                a, b = sum(r["grow"] for r in z) * sc, sum(r["pred"] for r in z) * sc
                return a / len(z), b / len(z), (a / b if b else None)
            ra, rb, rr = ratio(co)
            oa, ob_, orr = ratio([r for r in sel if r["pid"] not in ids])
            n_a = len([r for r in co if r.get("pred") is not None and r.get("grow") is not None])
            w.append(f"| {lg} | {popname} | {typ} | {len(co)} ({n_a}) | {f(ra, 2)} | {f(rb, 2)} | {f(rr, 2)} | {f(orr, 2)} | "
                     f"{f(mean([r['arr'] for r in co]), 3)} | {f(mean([r['arr'] for r in sel if r['pid'] not in ids]), 3)} | "
                     f"{f(mean([r['tier_n'] for r in co]), 1)} | {f(mean([r['tier_o'] for r in co]), 1)} |")
    for lg in Ls:
        for label, pop in (("all prospects", pops[(lg, "org")] + pops[(lg, "amateur")]), ("org prospects only (Rookie..AAA)", pops[(lg, "org")])):
            rs = sorted([r for r in pop if (r["age"] or 99) <= 21 and (r["ceiling"] or 0) >= 65],
                        key=lambda r: (-(r["ceiling"] or 0), -r["fv_n"]))[:10]
            if not rs:
                continue
            w.append(f"\n{lg}: the 10 highest-ceiling {label} with ceiling >= 65 and age <= 21.\n")
            w.append("| player | age | level | pos | ceiling | old FV | new FV | realized (grade pts) | expected | MLB arrival |")
            w.append("|---|---|---|---|---|---|---|---|---|---|")
            for r in rs:
                sc = 1000.0 if r["hit"] else 1.0
                pos = Ls[lg].ev["new"][r["pid"]]["bucket"]
                g = None if r.get("grow") is None else r["grow"] * sc
                pr = None if r.get("pred") is None else r["pred"] * sc
                w.append(f"| {Ls[lg].names.get(r['pid'], r['pid'])} | {r['age']} | {r['level']} | {pos} | {r['ceiling']} | {r['tier_o']} | "
                         f"{r['tier_n']} | {f(g, 1)} | {f(pr, 1)} | {'yes' if r['arr'] else 'no'} |")


# ---------------------------------------------------------------------------
# 4 consistency
# ---------------------------------------------------------------------------

def section_split(Ls: dict[str, League], pops: dict[tuple[str, str], list[dict[str, Any]]], w: list[str]) -> None:
    w.append("\n## D. Pitcher prospect ranking split by role and age (org prospects)\n")
    w.append("Spearman of FV (old, new) and of the floor-only composite against (a) share of the gap closed and (b) MLB arrival, within "
             "role and within age band. Role three ways: the game's role label (players.role 11 starter, 12 reliever, 13 closer; the leagues' role_map), the new "
             "engine's evaluation bucket, the old engine's bucket. Rule (decided before running): if new >= old - .02 within each "
             "role, the overall gap is role-blind outcomes against the role-aware FV; if new is worse within a role, stop and find the "
             "cause. 'new - old' is on FV. n = players in that outcome.\n")
    w.append("| league | role split | role | ages | outcome | n | FV old | FV new | floor old | floor new | new - old | rule |")
    w.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    bands = (("all", 0, 99), ("<= 21", 0, 21), ("22-25", 22, 25))
    for lg, L in Ls.items():
        if lg == "ppl":
            continue
        pop = [r for r in pops[(lg, "org")] if not r["hit"]]
        lab = {int(p): ("SP" if role == 11 else "RP") for p, (pos, role) in L.pos.items() if role in (11, 12, 13)}
        for r in pop:
            r["role_label"] = lab.get(r["pid"], "?")
            r["role_new"] = "SP" if L.ev["new"][r["pid"]]["bucket"] == "SP" else "RP"
            r["role_old"] = "SP" if L.ev["old"][r["pid"]]["bucket"] == "SP" else "RP"
        for key, kname in (("role_label", "game label"), ("role_new", "new bucket"), ("role_old", "old bucket")):
            for role in ("SP", "RP"):
                for bname, lo, hi in bands:
                    sel = [r for r in pop if r[key] == role and lo <= (r["age"] or 0) <= hi]
                    for oc, ocl in (("closed", "gap closed"), ("arr", "arrival")):
                        v = rho_row(sel, oc)
                        if v[-1] < 30:
                            continue
                        d = v[1] - v[0] if v[0] is not None and v[1] is not None else None
                        verdict = "-" if d is None else ("ok" if d >= -0.02 else "WORSE")
                        w.append(f"| {lg} | {kname} | {role} | {bname} | {ocl} | {int(v[-1])} | {f(v[0], 3)} | {f(v[1], 3)} | "
                                 f"{f(v[2], 3)} | {f(v[3], 3)} | {'-' if d is None else f'{d:+.3f}'} | {verdict} |")


def section_consistency(Ls: dict[str, League], w: list[str]) -> None:
    w.append("\n## 4. Consistency: hitter : pitcher prospect surplus\n")
    w.append("Org prospects (Rookie..AAA, stat confidence < 0.5) with an FV, each engine's own population. Mean surplus ($M) by FV tier; "
             "ratio = hitters / pitchers.\n")
    w.append("| league | engine | FV 40 H / P (ratio) | FV 45 H / P (ratio) | FV 50 H / P (ratio) | FV 55 H / P (ratio) | pitcher share of prospect surplus | pitcher share of last-season MLB WAR |")
    w.append("|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        war_p = sum(v[max(v)]["war"] for v in L.a_lines["pit"].values() if v)
        war_h = sum(v[max(v)]["war"] for v in L.a_lines["bat"].values() if v)
        for eng in ("old", "new"):
            pr = [e for e in L.ev[eng].values() if e["level"] in ORG_LEVELS and e["fv"] is not None
                  and e["stat_confidence"] is not None and float(e["stat_confidence"]) < 0.5]
            cells = []
            for t in (40, 45, 50, 55):
                h = [e["surplus"] or 0 for e in pr if e["fv"] == t and e["bucket"] not in ("SP", "RP")]
                p = [e["surplus"] or 0 for e in pr if e["fv"] == t and e["bucket"] in ("SP", "RP")]
                if len(h) >= 5 and len(p) >= 5:
                    mh, mp = sum(h) / len(h) / 1e6, sum(p) / len(p) / 1e6
                    cells.append(f"{mh:.1f} / {mp:.1f} ({mh / mp:.2f})" if mp > 0 else f"{mh:.1f} / {mp:.1f} (-)")
                else:
                    cells.append(f"n {len(h)} / {len(p)}")
            tot = sum(e["surplus"] or 0 for e in pr)
            ps = sum(e["surplus"] or 0 for e in pr if e["bucket"] in ("SP", "RP"))
            w.append(f"| {lg} | {eng} | " + " | ".join(cells) + f" | {ps / tot:.1%} | {war_p / (war_p + war_h):.1%} |" if tot else f"| {lg} | {eng} | - |")


# ---------------------------------------------------------------------------
# 3 calibration (new engine)
# ---------------------------------------------------------------------------

def _mid(iv: tuple[float, float]) -> float:
    return (iv[0] + iv[1]) / 2


def cov_cells(c: dict[str, Any]) -> tuple[list[str], float]:
    """Coverage of the predicted P10 / P50 / P90 as ``lo-hi`` intervals (growth, then revision) and the largest miss.

    Realized shares tie at "no change", so a quantile inside that mass has a coverage RANGE, not a point; the nominal level is
    met when it lies inside the range (``development.interval_miss``). A midpoint of the range is not a coverage."""
    from statsplusplus.evaluation import development as dev
    cells, worst = [], 0.0
    for metric in ("growth", "revision"):
        for name, nominal in dev.COVERAGE_LEVELS:
            lo, hi = c[f"{metric}_{name}"]
            cells.append(f"{lo:.0%}-{hi:.0%}")
            worst = max(worst, dev.interval_miss(lo, hi, nominal))
    return cells, worst


def _pitcher_groups(L: League, ctx: Any, scale: str, pairs: Any, cyc: list[tuple[str, str]], spec: Any, suffix: str
                    ) -> list[tuple[str, list[Any], dict[int, Any]]]:
    """Per pitcher tool: the window's observations and the predicted per-age quantiles of the rates ``ctx`` runs on."""
    from types import SimpleNamespace
    from statsplusplus.data import development_rates as dr
    from statsplusplus.evaluation import pitcher_dist as pdist
    from statsplusplus.evaluation import service
    from statsplusplus.evaluation.service import _pitcher_movement_tool
    r = service.pitcher_tool_rates(ctx)
    mt = _pitcher_movement_tool(ctx)
    out: list[tuple[str, list[Any], dict[int, Any]]] = []
    for tool, coord, ttool in (("stuff", 0, "stuff"), ("movement", 1, mt), ("control", 2, "control")):
        obs, _ = dr.collect_tool(L.out, ttool, scale=scale, cycles=cyc, switch_pairs=pairs)
        rates: dict[int, Any] = {}
        for a in range(17, 27):
            rows = pdist.rows_for_age(r, a)
            if rows:
                g = [x[2 * coord] for x in rows]
                v = [x[2 * coord + 1] for x in rows]
                q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))]  # noqa: E731
                rates[a] = SimpleNamespace(growth=sum(g) / len(g), revision=sum(v) / len(v),
                                           growth_q={"p10": q(g, .1), "p50": q(g, .5), "p90": q(g, .9)},
                                           revision_q={"p10": q(v, .1), "p50": q(v, .5), "p90": q(v, .9)})
        out.append((f"pitchers: {tool}" + (" (HRA)" if tool == "movement" and mt == "hra" else "") + suffix, obs, rates))
    return out


def section_calibration(Ls: dict[str, League], w: list[str]) -> None:
    from dataclasses import replace
    from types import SimpleNamespace
    import scorecard_build as sb
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data import development_rates as dr
    from statsplusplus.evaluation import constants as K
    from statsplusplus.evaluation import development as dev
    from statsplusplus.evaluation import pitcher_dist as pdist
    from statsplusplus.evaluation import service
    from statsplusplus.models.development import MeasureSpec
    w.append("\n## 3. Calibration of the new engine's development distribution\n")
    w.append("Predicted P10 / P50 / P90 of each player's annual share of the gap (growth of the current rating, revision of the potential) "
             "from the rates the as-of engine runs on (leave-one-out prior for vMLB / PPL, as in the build), against the realized shares "
             "over the window. Cells are the share of realized values at or below the predicted quantile, as a range (realized shares tie at 'no "
             "change', so a quantile inside that mass has a range, not a point): the level (10 / 50 / 90 %) is met when it lies inside the range; "
             "'largest miss' is the distance of the worst level from its range (pass: within 10 points). Hitters: one rating group (the four batting tools). Pitchers: per tool. "
             "PPL has no usable window (snapshot gap), so it is absent.\n")
    w.append("| league | group | n | growth P10 | growth P50 | growth P90 | revision P10 | revision P50 | revision P90 | largest miss | pass (<= 10) |")
    w.append("|---|---|---|---|---|---|---|---|---|---|---|")
    spec = MeasureSpec(noise=False, trim_top=0.0, annualize_quantiles=False)
    for lg, L in Ls.items():
        cfg = L.cfg
        ctx = load_evaluation_context(SC / NEW / "root" / "data" / lg)
        ctx_out = load_evaluation_context(OUT / lg)
        scale = ctx_out.ratings_scale
        saved = sb._leave_one_out(cfg["loo"]) if cfg["loo"] else None
        try:
            fit = (ctx_out.run_space or {}).get("tool_woba_fit")
            pairs = dr.league_switch_pairs(L.out, scale=scale, woba_fit=fit)
            cyc = [(cfg["d0"], cfg["d1"])]
            groups: list[tuple[str, list[Any], dict[int, Any]]] = []
            hh = dr._History(L.out, dr.HITTER, scale, fit, None)
            if not hh.exclusion_reason(*cyc[0]):
                hobs = hh.observations(cyc[0][0], cyc[0][1], spec, __import__("statsplusplus.models.development", fromlist=["NoiseModel"]).NoiseModel.none(), 0)
                groups.append(("hitters: batting tools", hobs, dict(service.development_rates(ctx, "hitter").ages)))
            else:
                w.append(f"| {lg} | hitters | - | window excluded: {hh.exclusion_reason(*cyc[0])} | | | | |")
            ph = dr._History(L.out, dr.PITCHER, scale, None, None)
            if not ph.exclusion_reason(*cyc[0]):
                variants = [("", ctx)]
                if lg == "vmlb":   # vMLB's own measured rates (in-sample: they include this very window) beside the PPL-only prior
                    own = load_evaluation_context(BASE / "golden-pe14n" / "vmlb").development_rates   # measured on vMLB's full history
                    variants = [(" [PPL-only prior]", ctx), (" [vMLB own rates, in-sample]", replace(ctx, development_rates=own))]
                for suffix, cx in variants:
                    groups += _pitcher_groups(L, cx, scale, pairs, cyc, spec, suffix)
            else:
                w.append(f"| {lg} | pitchers | - | window excluded: {ph.exclusion_reason(*cyc[0])} | | | | |")
            for lab, obs, rates in groups:
                cov = dev.quantile_coverage(obs, rates, [(17, 26)], spec).get("all")
                if not cov:
                    continue
                cells, worst = cov_cells(cov)
                w.append(f"| {lg} | {lab} | {cov['n']} | " + " | ".join(cells) + f" | {worst:.1%} | {'yes' if worst <= 0.10 else 'NO'} |")
        finally:
            if saved is not None:
                sb._restore(saved)


# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=SC / "report.md")
    ap.add_argument("--leagues", nargs="+", default=["vmlb", "emlb", "ppl"])
    global NEW
    ap.add_argument("--new", default=NEW, help="directory under data/baselines/scorecard holding the new engine's run")
    a = ap.parse_args()
    NEW = a.new
    Ls = {lg: League(lg) for lg in a.leagues}
    w: list[str] = ["# Checkpoint scorecard: old engine (`main` f38bd0c) vs new engine (branch 1612901)\n", ASOF_CAVEAT]
    est = {lg: established_rows(L) for lg, L in Ls.items()}
    section_established(Ls, est, w)
    pops: dict[tuple[str, str], list[dict[str, Any]]] = {}
    whys: dict[str, Optional[str]] = {}
    for lg, L in Ls.items():
        ruler, why = outcome_ruler(L)
        whys[lg] = why
        arr = arrived(L)
        for name, lv in (("org", ORG_LEVELS), ("amateur", AMATEUR_LEVELS)):
            pop = prospect_pop(L, lv)
            attach_outcomes(L, pop, ruler, arr)
            if not why:
                attach_predicted(L, pop)
            pops[(lg, name)] = pop
    section_prospects(Ls, pops, whys, w)
    section_tiers(pops, w)
    section_calibration({k: v for k, v in Ls.items() if not whys[k]}, w)
    section_consistency(Ls, w)
    section_split(Ls, pops, w)
    section_topend(Ls, pops, w)
    section_relievers(Ls, est, w)
    a.out.write_text("\n".join(w) + "\n")
    print(f"wrote {a.out} ({len(w)} lines)")


if __name__ == "__main__":
    main()
