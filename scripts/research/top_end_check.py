"""Top-end value check (finalization Phase 4 step 2; report only, read-only, nothing is tuned).

Thomas's case: eMLB Konnor Griffin (18, draft SS, 41 / 71, FV 52.5, $46.6M) against Mike French (23, MLB SS, 52 / 52, FV 50.0, $38.0M).
Development speed is out (scorecard question A: the high-ceiling young cohort developed at 0.62-0.94 of expected), so this
tests the value side only, on the evaluated copies of a ``scripts/research/page_golden.py prepare`` (default tag ``topend``):

  T1  surplus by FV tier and by Star % band, as a ratio to FV 50, beside the FanGraphs hitter table (context, not a target)
  T2  FV as the mean vs busts floored at replacement (0 WAR) vs the non-bust grade (If it works), cohort FV moves by Bust %
  T3  the top saturation bend: ceiling WAR before / after, against the league's real top full-time seasons
  T4  the prospect time discount, from the stored expected paths: cohort : FV 50 surplus ratio with and without it
  T5  arbitration absorbing star surplus: salary paid as a share of market value by tier
  T6  linear $/WAR vs a star premium: what the league's own free-agent-era contracts pay per WAR by WAR band
  T7  Bust % of 18-19-year-old amateurs vs the draft-boundary revision finding (potential cuts of 1.3-2.3 points), as FV and WAR

Cohort = prospects with Star % >= 20 or ceiling >= 65 (hitters and pitchers). Hitter points come from the rebuilt outcome
distribution, pitcher points from the stored ``player_outcome_points``.

    python3 scripts/research/top_end_check.py [--tag topend] [--out data/baselines/<tag>/top_end_report.md]
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data import prospect_valuation as pv  # noqa: E402
from statsplusplus.data.outcome_validation import FG_HITTER  # noqa: E402
from statsplusplus.evaluation.constants import PROSPECT_DISCOUNT_RATE  # noqa: E402
from statsplusplus.evaluation.facet_runs import composite_to_runs, runs_to_war  # noqa: E402
from statsplusplus.evaluation.surplus import fv_from_peak_war  # noqa: E402

LEAGUES = ("vmlb", "emlb", "ppl")
ORG = ("Rookie", "A-Short", "A", "AA", "AAA")
AMATEUR = ("Draft", "HS", "College")
TIERS = (40, 45, 50, 55, 60, 65)


def mean(x: list[float]) -> float:
    return sum(x) / len(x) if x else float("nan")


def f1(v: float, d: int = 1) -> str:
    return "-" if v != v else f"{v:.{d}f}"


class Lg:
    def __init__(self, tag: str, lg: str) -> None:
        d = eb.BASE / tag / lg
        self.lg = lg
        self.dir = d
        self.conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
        self.conn.row_factory = sqlite3.Row
        self.ctx = load_evaluation_context(d)
        self.octx = pv.outcome_context(self.ctx)
        self.eval_year = int(str(store.latest_evaluation_date(self.conn))[:4])
        self.recs = {int(r["player_id"]): r for r in store.evaluation_records(self.conn)}
        self.pros = [r for r in self.recs.values()
                     if r["level"] in ORG + AMATEUR and r["fv"] is not None and (r["stat_confidence"] or 0) < 0.5]
        self._pts: dict[int, Optional[list[tuple[float, float]]]] = {}
        self._dist: dict[int, Any] = {}

    def hitter(self, r: dict[str, Any]) -> bool:
        return r["bucket"] not in ("SP", "RP")

    def points(self, r: dict[str, Any]) -> Optional[list[tuple[float, float]]]:
        pid = int(r["player_id"])
        if pid not in self._pts:
            pts = None
            if self.hitter(r):
                inp = pv._stored_hitter_inputs(self.conn, self.ctx, pid)
                if inp:
                    self._dist[pid] = inp
                    pts = inp["dist"].points(9)
            else:
                o = store.get_outcome_points(self.conn, pid)
                if o:
                    pts = [(1.0 / len(o[2]), v) for v in o[2]]
            self._pts[pid] = pts
        return self._pts[pid]

    def war_floor(self) -> Optional[float]:
        return self.octx.war_floor if self.octx else None

    def fv_of(self, pts: list[tuple[float, float]], bucket: str) -> float:
        m = sum(w * v for w, v in pts)
        fl = self.war_floor()
        return fv_from_peak_war(m if fl is None else max(m, fl), bucket, None, war_floor=fl)


def cohort(L: Lg) -> list[dict[str, Any]]:
    return [r for r in L.pros if (r["star_pct"] or 0) >= 20 or (r["ceiling"] or 0) >= 65]


def t1(Ls: dict[str, Lg], w: list[str]) -> None:
    w.append("## T1. Surplus by FV tier and Star % band (prospects, mean $M, ratio to FV 50)\n")
    w.append(f"FanGraphs hitter reference (Clemens 2026), ratio to FV 50 = {FG_HITTER[50][0]:.0f} $M: " +
             ", ".join(f"FV {t}: {FG_HITTER[t][0] / FG_HITTER[50][0]:.2f}" for t in (40, 45, 55, 60, 65, 70)) + ". Context only.\n")
    w.append("| league | type | " + " | ".join(f"FV {t}" for t in TIERS) + " | FV 70+ |")
    w.append("|---|---|" + "---|" * (len(TIERS) + 1))
    for lg, L in Ls.items():
        for typ, hit in (("hitters", True), ("pitchers", False)):
            sel = [r for r in L.pros if L.hitter(r) == hit]
            base = mean([r["surplus"] / 1e6 for r in sel if r["fv"] == 50])
            cells = []
            for t in TIERS:
                g = [r["surplus"] / 1e6 for r in sel if r["fv"] == t]
                cells.append(f"{mean(g):.1f} ({mean(g) / base:.2f}x, n {len(g)})" if len(g) >= 3 and base == base and base > 0 else f"n {len(g)}")
            g = [r["surplus"] / 1e6 for r in sel if (r["fv"] or 0) >= 70]
            cells.append(f"{mean(g):.1f} (n {len(g)})" if g else "n 0")
            w.append(f"| {lg} | {typ} | " + " | ".join(cells) + " |")
    w.append("\nBy Star % band (surplus mean $M, mean FV, n):\n")
    w.append("| league | type | < 5 % | 5-20 % | 20-40 % | >= 40 % |")
    w.append("|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        for typ, hit in (("hitters", True), ("pitchers", False)):
            sel = [r for r in L.pros if L.hitter(r) == hit and r["star_pct"] is not None]
            cells = []
            for lo, hi in ((0, 5), (5, 20), (20, 40), (40, 101)):
                g = [r for r in sel if lo <= r["star_pct"] < hi]
                cells.append(f"{mean([r['surplus'] / 1e6 for r in g]):.1f} / FV {mean([r['fv_continuous'] for r in g]):.1f} / n {len(g)}" if g else "-")
            w.append(f"| {lg} | {typ} | " + " | ".join(cells) + " |")


def t2(Ls: dict[str, Lg], w: list[str]) -> None:
    w.append("\n## T2. FV definition: the mean vs busts floored at replacement (0 WAR) vs the non-bust grade\n")
    w.append("Cohort FV on the ladder of: the distribution mean (stored), the mean with every point floored at 0 WAR, and the stored "
             "If-it-works grade (hitters). Moves are floored minus mean, in FV points, by Bust % band.\n")
    w.append("| league | type | cohort n | mean FV | floored-at-0 FV | If it works | Bust < 30 %: move (n) | 30-50 %: move (n) | >= 50 %: move (n) |")
    w.append("|---|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        for typ, hit in (("hitters", True), ("pitchers", False)):
            rows = []
            for r in cohort(L):
                if L.hitter(r) != hit:
                    continue
                pts = L.points(r)
                if not pts:
                    continue
                m = L.fv_of(pts, r["bucket"])
                fl = L.fv_of([(wt, max(v, 0.0)) for wt, v in pts], r["bucket"])
                rows.append((r, m, fl))
            if not rows:
                continue
            cells = []
            for lo, hi in ((0, 30), (30, 50), (50, 101)):
                g = [fl - m for r, m, fl in rows if lo <= (r["bust_pct"] or 0) < hi]
                cells.append(f"{mean(g):+.1f} ({len(g)})" if g else "-")
            iw = [r["fv_if_works"] for r, _, _ in rows if r["fv_if_works"] is not None]
            w.append(f"| {lg} | {typ} | {len(rows)} | {mean([m for _, m, _ in rows]):.1f} | {mean([fl for _, _, fl in rows]):.1f} | "
                     f"{f1(mean(iw))} | " + " | ".join(cells) + " |")
    w.append("\nGriffin-type cases (hitters, age <= 19, ceiling >= 65): the ten with the largest stored Bust %:\n")
    w.append("| league | player | age | level | ceiling | FV mean | FV floored at 0 | If it works | Bust % | Star % | surplus $M |")
    w.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        g = sorted([r for r in cohort(L) if L.hitter(r) and (r["age"] or 99) <= 19 and (r["ceiling"] or 0) >= 65],
                   key=lambda r: -(r["bust_pct"] or 0))[:10]
        for r in g:
            pts = L.points(r)
            if not pts:
                continue
            w.append(f"| {lg} | {r['name']} | {r['age']} | {r['level']} | {r['ceiling']} | {L.fv_of(pts, r['bucket']):.1f} | "
                     f"{L.fv_of([(wt, max(v, 0.0)) for wt, v in pts], r['bucket']):.1f} | {f1(r['fv_if_works'])} | "
                     f"{f1(r['bust_pct'], 0)} | {f1(r['star_pct'], 0)} | {r['surplus'] / 1e6:.1f} |")


NAMED = ("Konnor Griffin", "Mike French")


def named(Ls: dict[str, Lg], w: list[str]) -> None:
    w.append("\n## T0. The named case (stored values in the frozen league)\n")
    w.append("| league | player | age | level | pos | composite / ceiling | FV | If it works | Bust % | Star % | surplus $M | FV, busts floored at 0 |")
    w.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        for r in L.recs.values():
            if r["name"] in NAMED:
                pts = L.points(r)
                fl = f"{L.fv_of([(wt, max(v, 0.0)) for wt, v in pts], r['bucket']):.1f}" if pts else "-"
                w.append(f"| {lg} | {r['name']} | {r['age']} | {r['level']} | {r['bucket']} | {r['composite']} / {r['ceiling']} | {f1(r['fv_continuous'])} | "
                         f"{f1(r['fv_if_works'])} | {f1(r['bust_pct'], 0)} | {f1(r['star_pct'], 0)} | {r['surplus'] / 1e6:.1f} | {fl} |")


def t3(Ls: dict[str, Lg], w: list[str]) -> None:
    w.append("\n## T3. The top saturation bend (hitters)\n")
    w.append("Ceiling WAR before and after `saturate_war`, the league anchor `sat_top` (p98 of full-time WAR) against the league's real "
             "top full-time seasons (>= 500 PA, all stored seasons), and the cohort's FV if the bend were removed at the top "
             "(mean WAR shifted by E[F] x the ceiling difference).\n")
    w.append("| league | sat_top | real p98 | real max | cohort n | ceiling WAR unbent / bent | cohort FV bent | FV unbent | moves >= 2.5 FV |")
    w.append("|---|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        if not L.octx:
            continue
        bat = sorted(float(x[0]) for x in L.conn.execute(
            "SELECT SUM(war) FROM mlb_batting_stats WHERE split_id=1 GROUP BY player_id, year HAVING SUM(pa) >= 500"))
        p98 = bat[int(0.98 * (len(bat) - 1))]
        rows = []
        for r in cohort(L):
            if not L.hitter(r) or L.points(r) is None:
                continue
            inp = L._dist.get(int(r["player_id"]))
            if not inp:
                continue
            d = inp["dist"]
            if d.is_point_mass:
                continue
            raw = runs_to_war(composite_to_runs(float(r["ceiling"]), dict(L.octx.comp_mapping), r["bucket"]), dict(L.octx.run_anchor))
            ef = (d.mean_war - d.floor_war) / (d.ceiling_war - d.floor_war)
            m = d.mean_war
            fl = L.war_floor()
            fv_b = fv_from_peak_war(max(m, fl) if fl is not None else m, r["bucket"], None, war_floor=fl)
            fv_u = fv_from_peak_war(max(m + ef * (raw - d.ceiling_war), fl) if fl is not None else m + ef * (raw - d.ceiling_war),
                                    r["bucket"], None, war_floor=fl)
            rows.append((raw, d.ceiling_war, fv_b, fv_u))
        if not rows:
            continue
        w.append(f"| {lg} | {L.octx.run_anchor['sat_top']:.2f} | {p98:.2f} | {bat[-1]:.2f} | {len(rows)} | "
                 f"{mean([a for a, _, _, _ in rows]):.2f} / {mean([b for _, b, _, _ in rows]):.2f} | {mean([x for _, _, x, _ in rows]):.1f} | "
                 f"{mean([y for _, _, _, y in rows]):.1f} | {sum(1 for _, _, x, y in rows if y - x >= 2.5)} |")


def _path_sums(L: Lg, r: dict[str, Any]) -> Optional[tuple[float, float, float, float]]:
    path = store.get_path(L.conn, int(r["player_id"]))
    if not path:
        return None
    val = sal_d = val_u = sal_u = 0.0
    for y in path:
        disc = (1 - PROSPECT_DISCOUNT_RATE) ** max(0, y.season - L.eval_year)
        val += y.value
        sal_d += y.salary * disc
        val_u += y.value / disc
        sal_u += y.salary
    return val, sal_d, val_u, sal_u


def t4_t5(Ls: dict[str, Lg], w: list[str]) -> None:
    w.append("\n## T4. The prospect time discount (5 % a year) and T5. Arbitration absorbing surplus\n")
    w.append("From each prospect's stored expected value path (market value time-discounted, salary undiscounted; the discount is undone "
             "per season). Surplus here is value minus salary before the stored multipliers, so ratios are approximate. "
             "'Cohort : FV 50' is the mean surplus ratio with the discount and without it; salary share = discounted salary / "
             "discounted market value.\n")
    w.append("| league | type | cohort n | cohort : FV 50, discounted | undiscounted | salary share: cohort | FV 50 |")
    w.append("|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        for typ, hit in (("hitters", True), ("pitchers", False)):
            co = [r for r in cohort(L) if L.hitter(r) == hit][:150]
            peers = [r for r in L.pros if L.hitter(r) == hit and r["fv"] == 50][:150]
            a = [s for s in (_path_sums(L, r) for r in co) if s]
            b = [s for s in (_path_sums(L, r) for r in peers) if s]
            if len(a) < 5 or len(b) < 5:
                continue
            sd = lambda xs: mean([v - s for v, s, _, _ in xs])  # noqa: E731
            su = lambda xs: mean([vu - su_ for _, _, vu, su_ in xs])  # noqa: E731
            w.append(f"| {lg} | {typ} | {len(a)} | {sd(a) / sd(b):.2f} | {su(a) / su(b):.2f} | "
                     f"{mean([s / v for v, s, _, _ in a if v > 0]):.2f} | {mean([s / v for v, s, _, _ in b if v > 0]):.2f} |")


def t6(Ls: dict[str, Lg], w: list[str]) -> None:
    w.append("\n## T6. Linear $/WAR vs a star premium: what the league's own contracts pay\n")
    w.append("MLB hitters with 6+ service years (free-agent priced), the last two seasons' WAR (>= 400 PA) against the current salary. "
             "A star premium would show as a higher $ per WAR in the top band. Median $M per WAR and the ratio to the 1.5-3 WAR band; "
             "the league's $/WAR beside it (PPL has no dollar scale: its $/WAR and salaries read 0).\n")
    w.append("| league | $/WAR (model) | 0.5-1.5 WAR | 1.5-3 | 3-5 | 5+ | n |")
    w.append("|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        year = int(L.conn.execute("SELECT MAX(year) FROM mlb_batting_stats WHERE split_id=1").fetchone()[0])
        rows = []
        for yr in (year, year - 1):
            q = L.conn.execute(
                """SELECT b.war, c.current_year, c.salary_0, c.salary_1, c.salary_2, c.salary_3, c.salary_4
                   FROM (SELECT player_id, SUM(war) war, SUM(pa) pa FROM mlb_batting_stats WHERE split_id=1 AND year=? GROUP BY player_id) b
                   JOIN contracts c ON c.player_id=b.player_id JOIN players p ON p.player_id=b.player_id
                   WHERE b.pa >= 400 AND p.mlb_service_years >= 6 AND c.is_major=1""", (yr,)).fetchall()
            rows += q
        pts = []
        for r in rows:
            sal = r[2 + int(r["current_year"] or 0)] if int(r["current_year"] or 0) <= 4 else None
            if sal and r["war"] and r["war"] > 0.5:
                pts.append((float(r["war"]), float(sal) / 1e6 / float(r["war"])))
        cells = []
        base = None
        for lo, hi in ((0.5, 1.5), (1.5, 3), (3, 5), (5, 99)):
            g = [v for war, v in pts if lo <= war < hi]
            med = st.median(g) if len(g) >= 5 else None
            if lo == 1.5:
                base = med
            cells.append((med, len(g)))
        out = [f"{m:.1f} (n {n})" if m is not None else f"n {n}" for m, n in cells]
        if base:
            out = [c if m is None else f"{c}, {m / base:.2f}x" for c, (m, _) in zip(out, cells)]
        dpw = L.ctx.dollars_per_war if hasattr(L.ctx, "dollars_per_war") else None
        w.append(f"| {lg} | {f1(dpw / 1e6 if dpw else float('nan'))} | " + " | ".join(out) + f" | {len(pts)} |")


def t7(Ls: dict[str, Lg], w: list[str]) -> None:
    w.append("\n## T7. Bust % of 17-19-year-old amateurs vs the draft-boundary revision finding\n")
    w.append("Finding (pitcher spec 2.6 item 11): draftees aged 17-19 lose 1.3-2.3 (hitters) points of potential across the draft boundary "
             "that same-age professionals do not. Hitters: stored Bust % and FV of amateurs and of same-age org prospects, and the FV and "
             "surplus change if the ceiling is cut by 1.8 points (the middle of the range) before the distribution is built.\n")
    w.append("| league | group (ceiling >= 60) | n | mean Bust %, stored -> after the cut | mean FV (ladder of the mean) | FV after a 1.8-point ceiling cut | surplus $M (stored) |")
    w.append("|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        if not L.octx:
            continue
        for lab, lv in (("amateurs 17-19", AMATEUR), ("org prospects 17-19", ORG)):
            g = [r for r in L.pros if L.hitter(r) and r["level"] in lv and 17 <= (r["age"] or 0) <= 19 and r["bust_pct"] is not None
                 and (r["ceiling"] or 0) >= 60][:400]
            if len(g) < 10:
                continue
            fv0, fv1, bust1 = [], [], []
            for r in g:
                inp = pv._stored_hitter_inputs(L.conn, L.ctx, int(r["player_id"]))
                if not inp:
                    continue
                fl = L.war_floor()
                for cut, acc in ((0.0, fv0), (1.8, fv1)):
                    d = pv.prospect_dist(L.octx, inp["r"]["tool_only_score"], float(inp["pe"]["ceiling"]) - cut, inp["pe"]["age"],
                                         inp["pe"]["level"], inp["pe"]["bucket"], inp["pa"], inp["ip"])
                    acc.append(fv_from_peak_war(max(d.mean_war, fl or -9), r["bucket"], None, war_floor=fl))
                    if cut:
                        bust1.append(100 * d.bust_prob)
            w.append(f"| {lg} | {lab} | {len(g)} | {mean([r['bust_pct'] for r in g]):.0f} -> {mean(bust1):.0f} | {mean(fv0):.1f} | "
                     f"{mean(fv1):.1f} ({mean(fv1) - mean(fv0):+.1f}) | {mean([r['surplus'] / 1e6 for r in g]):.1f} |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="golden-topend")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--leagues", nargs="+", default=list(LEAGUES))
    a = ap.parse_args()
    Ls = {lg: Lg(a.tag, lg) for lg in a.leagues}
    w = ["# Top-end value check (value side only; report only)\n",
         f"Evaluated copies: `data/baselines/{a.tag}/<league>` (frozen baseline-s112 data, HEAD code). Cohort = prospects with Star % >= 20 "
         "or ceiling >= 65.\n"]
    for fn in (named, t1, t2, t3, t4_t5, t6, t7):
        fn(Ls, w)
    out = a.out or eb.BASE / a.tag / "top_end_report.md"
    out.write_text("\n".join(w) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
