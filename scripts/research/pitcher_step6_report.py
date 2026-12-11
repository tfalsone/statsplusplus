"""Pitcher performance modifier report (step 6; HELD at the step 6 review). Research only: reads an evaluated frozen copy.

The modifier is measured each season with the development rates (``development_rates.json``, rates version 9) but no
evaluation applies it: it failed V-D1 held out by league (design 5.3). This report re-checks it on a league's copy.

    beta     fitted coefficients per league and season next to the prior and the Phase A table, and the population
    vd1      V-D1 of the realized next-cycle shares with and without the shift, beta held out by league (coverage,
             pinball loss, mean bias by residual group)
    timing   fv_calc wall time per league (``--old`` / ``--new`` copies' timing.json)

    python3 scripts/research/pitcher_step6_report.py all [--old golden-pe6rp] [--new golden-pe8n]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from pitcher_step4_report import LEAGUES  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.config.league_config import LeagueConfig  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data import pitcher_perf_data as ppd  # noqa: E402
from statsplusplus.evaluation import pitcher_dist as pdist  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402
from statsplusplus.evaluation.pitcher_perf import PerfBeta, blend_beta, perf_shift  # noqa: E402
from statsplusplus.evaluation.player_value import stat_confidence  # noqa: E402

PHASE_A = {"vmlb": [(2033, 0.039, 0.012, 0.018, 0.014)], "ppl": [(1953, 0.022, 0.016, 0.045, 0.022), (1954, 0.065, 0.012, 0.064, 0.015)]}
SLOTS = (("stuff", 0), ("movement", 1), ("control", 2))
QS = (0.10, 0.50, 0.90)


class Step6:
    """One evaluated copy's inputs: context, spine, drawn rows, the prior-season population and the blended beta."""

    def __init__(self, lg: str, tag: str) -> None:
        d = eb.BASE / tag / lg
        self.ctx = load_evaluation_context(d)
        self.cfg = LeagueConfig(base_dir=d)
        self.scale = self.ctx.ratings_scale
        self.space = service.pitcher_run_space(self.ctx)
        self.raw_conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
        self.rates = service.pitcher_drawn_rates(self.ctx)
        self.beta = service.pitcher_perf_beta(self.ctx)
        season = ppd.perf_season(self.raw_conn, int(self.cfg.year))
        self.pop = ppd.performance_population(self.raw_conn, season, ppd.levels_of(self.cfg.settings), self.space,
                                              ppd.current_ratings(self.raw_conn, self.space.movement_tool, self.scale))

    def fits(self) -> list[dict[str, Any]]:
        node = (self.ctx.development_rates or {}).get("pitchers") or {}
        return list(node.get("performance") or [])


def t_beta(Ls: dict[str, Step6]) -> None:
    print("## Fitted performance coefficients (per run of FIP better than the ratings predict; share of the gap per year)\n")
    print("Prior (pooled, Phase A): growth +.040 / revision +.040. Blend: w = seasons / (seasons + 2).\n")
    print("| league | stats season (cycle) | n | growth (se) | revision (se) | resid sd | Phase A growth / revision |")
    print("|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        pa = {s: (g, gs, r, rs) for s, g, gs, r, rs in PHASE_A.get(lg, [])}
        for f in L.fits():
            a = pa.get(f["season"])
            ref = f"{a[0]:+.3f} ({a[1]:.3f}) / {a[2]:+.3f} ({a[3]:.3f})" if a else "-"
            print(f"| {lg} | {f['season']} ({f['start']} -> {f['end']}) | {f['n']} | {f['beta_growth']:+.3f} ({f['se_growth']:.3f}) | "
                  f"{f['beta_revision']:+.3f} ({f['se_revision']:.3f}) | {f['resid_sd']:.2f} | {ref} |")
        if not L.fits():
            print(f"| {lg} | no usable development cycle (runs on the prior) | - | - | - | - | - |")
    print("\n| league | blended growth | blended revision | w | source | population with a line (prior season) | resid sd |")
    print("|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        b = L.beta
        rs = [p.resid for p in L.pop.values()]
        print(f"| {lg} | {b.growth:+.3f} | {b.revision:+.3f} | {b.w:.2f} | {b.source} | {len(L.pop)} | "
              f"{st.pstdev(rs) if rs else 0:.2f} |")
    print()


def _held_out_beta(Ls: dict[str, Step6], lg: str) -> PerfBeta:
    other = [x for k, L in Ls.items() if k != lg and k in ("vmlb", "ppl") for x in L.fits()]
    b = blend_beta(other, 0.0)            # s0 = 0: the other league's seasons alone
    return b


def _q(vals: list[float], f: float) -> float:
    s = sorted(vals)
    return s[int(f * (len(s) - 1))]


def t_vd1(Ls: dict[str, Step6]) -> None:
    print("## V-D1 with and without the modifier (vMLB and PPL; beta held out: fitted on the other league only)\n")
    print("Realized annual growth and revision shares of each tool over each usable cycle, for the pitchers with a qualifying")
    print("prior-season line, against the drawn rows' P10 / P50 / P90 for the age (without) and the same quantiles moved by the")
    print("player's shift (with). Coverage = share realized at or below the quantile (target 10 / 50 / 90). Loss = mean pinball")
    print("loss over the three quantiles (lower is better).\n")
    print("| league | beta held out (growth / revision) | tool | n | growth coverage without -> with | revision coverage without -> with | "
          "loss growth without -> with | loss revision without -> with |")
    print("|---|---|---|---|---|---|---|---|")
    bias: dict[tuple[str, str, str, str], list[Any]] = {}
    for lg in ("vmlb", "ppl"):
        if lg not in Ls:
            continue
        L = Ls[lg]
        b = _held_out_beta(Ls, lg)
        conn = L.raw_conn
        space = L.space
        pit = dr.measure_type(conn, dr.PITCHER, scale=L.scale,
                              switch_pairs=dr.league_switch_pairs(conn, scale=L.scale, woba_fit=None))
        cycles = [(c.start, c.end) for c in pit.cycles]
        levels = ppd.levels_of(L.cfg.settings)
        tools = {"stuff": "stuff", "movement": space.movement_tool, "control": "control"}
        obs = {slot: dr.collect_tool(conn, t, scale=L.scale, cycles=cycles, switch_pairs=None)[0] for slot, t in tools.items()}
        seen: set[int] = set()
        shifts: dict[tuple[int, int], tuple[float, float]] = {}
        resid_of: dict[tuple[int, int], float] = {}
        for i, (d0, d1) in enumerate(cycles):
            season = dr.cycle_season(conn, d0, d1)
            if season in seen:
                continue
            seen.add(season)
            pop = ppd.performance_population(conn, season - 1, levels, space, dr._history_ratings(conn, d0, space.movement_tool, L.scale))
            mlb = ppd._mlb_ip(conn, season - 1)
            for pid, po in pop.items():
                shifts[(pid, i)] = perf_shift(po.resid, po.ip, stat_confidence(0, mlb.get(pid, 0.0)), b)
                resid_of[(pid, i)] = po.resid
        for slot, k in SLOTS:
            cov = {key: [[0, 0, 0], [0, 0, 0]] for key in ("g", "r")}
            loss = {key: [0.0, 0.0] for key in ("g", "r")}
            n = 0
            for x in obs[slot]:
                s = shifts.get((x.pid, x.cycle))
                rows = pdist.rows_for_age(L.rates, max(17, x.age))
                if s is None or not rows or x.gap <= 0 or x.years <= 0:
                    continue
                n += 1
                real = {"g": x.grow / x.gap / x.years, "r": x.cut / x.gap / x.years}
                rv = resid_of[(x.pid, x.cycle)]
                grp = "resid > +0.5" if rv > 0.5 else "resid < -0.5" if rv < -0.5 else "|resid| <= 0.5"
                for key, c, d in (("g", 2 * k, s[0]), ("r", 2 * k + 1, s[1])):
                    vals = [row[c] for row in rows]
                    mu = sum(vals) / len(vals)
                    acc = bias.setdefault((lg, slot, key, grp), [0, 0.0, 0.0])
                    acc[0] += 1
                    acc[1] += real[key] - mu
                    acc[2] += real[key] - mu - d
                    for w, delta in enumerate((0.0, d)):
                        for j, q in enumerate(QS):
                            pq = _q(vals, q) + delta
                            cov[key][w][j] += real[key] <= pq
                            e = real[key] - pq
                            loss[key][w] += max(q * e, (q - 1) * e)
            if not n:
                continue
            fc = lambda key: " / ".join(f"{100 * cov[key][0][j] / n:.0f}" for j in range(3)) + " -> " + \
                " / ".join(f"{100 * cov[key][1][j] / n:.0f}" for j in range(3))                     # noqa: E731
            fl = lambda key: f"{loss[key][0] / n / 3:.4f} -> {loss[key][1] / n / 3:.4f} ({100 * (loss[key][0] - loss[key][1]) / loss[key][0]:+.1f} %)"  # noqa: E731
            print(f"| {lg} | {b.growth:+.3f} / {b.revision:+.3f} | {slot} | {n} | {fc('g')} | {fc('r')} | {fl('g')} | {fl('r')} |")
    print("\nThe drawn rows carry a point mass at zero growth (stalls) and the realized shares too, so a small shift moves a "
          "quantile across the mass and the P10 / P50 coverage jumps; the pinball loss is not affected by that.\n")
    print("Mean bias (realized minus predicted mean annual share; 0 is unbiased), by residual group, without -> with:\n")
    print("| league | tool | share | resid > +0.5 (n) | abs(resid) <= 0.5 (n) | resid < -0.5 (n) |")
    print("|---|---|---|---|---|---|")
    for lg in ("vmlb", "ppl"):
        for slot, _ in SLOTS:
            for key, name in (("g", "growth"), ("r", "revision")):
                cells = []
                for grp in ("resid > +0.5", "|resid| <= 0.5", "resid < -0.5"):
                    a = bias.get((lg, slot, key, grp))
                    cells.append("-" if not a else f"{a[1] / a[0]:+.3f} -> {a[2] / a[0]:+.3f} ({a[0]})")
                print(f"| {lg} | {slot} | {name} | " + " | ".join(cells) + " |")
    print()


def t_timing(args: argparse.Namespace) -> None:
    print("## fv_calc wall time per league (second run on each evaluated copy, this machine)\n")
    old = json.loads((eb.BASE / args.old / "timing.json").read_text())
    new = json.loads((eb.BASE / args.new / "timing.json").read_text())
    base = {"vmlb": 34.2, "ppl": 24.4, "emlb": 20.6}
    print(f"| league | before pitcher work (step 3 era) | {args.old} | {args.new} | {args.new} : before | {args.new} without the row cache |")
    print("|---|---|---|---|---|---|")
    for lg in LEAGUES:
        print(f"| {lg} | {base[lg]:.1f}s | {old[lg]:.1f}s | {new[lg]:.1f}s | {new[lg] / base[lg]:.2f}x | {new.get(lg + '_no_cache', 0):.1f}s |")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("cmd", choices=["all", "beta", "vd1", "timing"])
    p.add_argument("--old", default="golden-pe6rp")
    p.add_argument("--new", default="golden-pe8n")
    args = p.parse_args()
    if args.cmd in ("all", "beta", "vd1"):
        Ls = {lg: Step6(lg, args.new) for lg in LEAGUES}
        for name, fn in (("beta", t_beta), ("vd1", t_vd1)):
            if args.cmd in ("all", name):
                fn(Ls)
    if args.cmd in ("all", "timing"):
        t_timing(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
