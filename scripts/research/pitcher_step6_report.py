"""Pitcher evaluation step 6 gate report: the performance modifier (research only; reads evaluated frozen copies).

``--old`` / ``--new`` are evaluated copies made by ``pitcher_step4_prepare.py`` with the step 5 review code (3181aff)
and with this tree (performance modifier on, PAC and the stat risk modifier off for pitchers).

    beta     fitted coefficients per league and season next to the prior and the Phase A table
    vd1      V-D1 coverage of the realized next-cycle shares with and without the modifier, beta held out by league
    interp   interpolation error vs an exact per-player rebuild (200 shifted prospects per league)
    moves    pitcher FV and surplus moves: distribution, largest 10 up / down, split by the sign of the residual
    spot     young outperformers, old underperformers, TB / CHC / ANA pitcher prospects with MiLB lines
    sym      symmetry: mean FV / peak-WAR shift of outperformers vs underperformers at equal |resid|
    ratio    hitter : SP surplus at equal FV and the pitcher share of prospect surplus (step 5 report's table)
    pac      what removing PAC and the stat risk modifier changed for pitchers (stored ceiling, risk label)
    timing   fv_calc wall time per league (both copies' timing.json)

    python3 scripts/research/pitcher_step6_report.py all [--old golden-pe6rp] [--new golden-pe7n]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from pitcher_step4_report import LEAGUES, SPOT, League, _m, _tier  # noqa: E402
from pitcher_step5_report import t_ratio  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data import evaluation_run as er  # noqa: E402
from statsplusplus.data import pitcher_perf_data as ppd  # noqa: E402
from statsplusplus.evaluation import pitcher_dist as pdist  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402
from statsplusplus.evaluation.constants import DEVELOPMENT_BLEND_S0, DEVELOPMENT_LAST_AGE, FV_TO_PEAK_WAR_DEFAULT  # noqa: E402
from statsplusplus.evaluation.development_paths import build_path_table  # noqa: E402
from statsplusplus.evaluation.pitcher_perf import PerfBeta, blend_beta, perf_shift  # noqa: E402
from statsplusplus.evaluation.player_value import stat_confidence  # noqa: E402

PHASE_A = {"vmlb": [(2033, 0.039, 0.012, 0.018, 0.014)], "ppl": [(1953, 0.022, 0.016, 0.045, 0.022), (1954, 0.065, 0.012, 0.064, 0.015)]}
SLOTS = (("stuff", 0), ("movement", 1), ("control", 2))
QS = (0.10, 0.50, 0.90)


class Step6(League):
    """``League`` plus the step 6 inputs of the new copy: perf population, beta, env, the grid."""

    def __init__(self, lg: str, old: str, new: str) -> None:
        super().__init__(lg, old, new)
        self.raw_conn = sqlite3.connect(self.dir_new / "league.db")
        self.env = er.build_env(self.c_new, self.ctx)
        self.pop, self.beta = er.pitcher_perf_inputs(self.c_new, self.ctx, self.env)
        self.rates = service.pitcher_drawn_rates(self.ctx)
        self._grid: Any = None

    def shift(self, pid: int) -> tuple[float, float]:
        i = self.inputs.get(pid)
        return er.pitcher_shift(self.c_new, self.ctx, self.env, i) if i is not None else (0.0, 0.0)

    @property
    def grid(self) -> Any:
        if self._grid is None:
            self._grid = pdist.perf_grid(self.rates)
        return self._grid

    def fits(self) -> list[dict[str, Any]]:
        node = (self.ctx.development_rates or {}).get("pitchers") or {}
        return list(node.get("performance") or [])


def _f(v: Optional[float], d: int = 2, sign: bool = True) -> str:
    return "-" if v is None else (f"{v:+.{d}f}" if sign else f"{v:.{d}f}")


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


def t_interp(Ls: dict[str, Step6]) -> None:
    print("## Interpolation error vs an exact per-player rebuild (200 shifted pitcher prospects per league)\n")
    print("| league | sampled | mean |mean WAR diff| | largest | mean |P(>= FV-50 WAR) diff| pp | largest pp | pass (0.02 WAR, 0.5 pp) |")
    print("|---|---|---|---|---|---|---|")
    w50 = FV_TO_PEAK_WAR_DEFAULT[50]
    for lg, L in Ls.items():
        rows_by_age = {a: r for a in range(17, DEVELOPMENT_LAST_AGE + 1) if (r := pdist.rows_for_age(L.rates, a))}
        cands = sorted(p for p in L.prospects(L.new, True) if p in L.pop and L.shift(p) != (0.0, 0.0))
        step = max(1, len(cands) // 200)
        sample = cands[::step][:200]
        dm, dp = [], []
        for pid in sample:
            inp = L.inputs[pid]
            x = er.pitcher_dist_inputs(inp, L.space.movement_tool, L.scale)
            if x is None:
                continue
            dg, drv = L.shift(pid)
            prog = pdist.grid_progress(L.grid, x["age"], dg, drv)
            kw = dict(sp=x["sp"], stamina=x["stamina"], cur=x["cur"], pot=x["pot"], pbabip=x["pbabip"])
            a = pdist.pitcher_outcome(L.space, None, progress=prog, **kw) if prog is not None else None
            start = max(17, x["age"])
            exact_t = build_path_table(rows_by_age, start, DEVELOPMENT_LAST_AGE, k=3, shift=(dg, drv))
            b = pdist.pitcher_outcome(L.space, exact_t, **kw)
            if a is None:
                continue
            dm.append(abs(a.mean_war - b.mean_war))
            dp.append(100 * abs(a.p_at_least(w50) - b.p_at_least(w50)))
        ok = max(dm) <= 0.02 and max(dp) <= 0.5
        over = sum(1 for v in dp if v > 0.5)
        print(f"| {lg} | {len(dm)} | {st.mean(dm):.4f} | {max(dm):.4f} | {st.mean(dp):.3f} | {max(dp):.3f} | "
              f"{'yes' if ok else f'NO ({over} over 0.5 pp)'} |")
    print("\nOne path is 0.195 pp of P(>= FV-50 WAR) (512 paths).\n")


def _sign(L: Step6, pid: int) -> str:
    po = L.pop.get(pid)
    if po is None or L.shift(pid) == (0.0, 0.0):
        return "no line"
    return "resid > 0" if po.resid > 0 else "resid < 0"


def t_moves(Ls: dict[str, Step6]) -> None:
    print("## Pitcher prospect FV and surplus moves (old = step 5 review, new = performance modifier)\n")
    print("| league | group | n | FV -10 or less | -5 | same | +5 | +10 or more | mean peak WAR change | surplus before -> after $M |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for lg, L in Ls.items():
        both = [p for p in L.prospects(L.new, True) if p in L.old and L.old[p]["fv"] is not None]
        for g in ("resid > 0", "resid < 0", "no line"):
            sel = [p for p in both if _sign(L, p) == g]
            if not sel:
                continue
            c = Counter(max(-10, min(10, L.new[p]["fv"] - L.old[p]["fv"])) for p in sel)
            dw = st.mean((L.new[p]["peak_war"] or 0) - (L.old[p]["peak_war"] or 0) for p in sel)
            sa = sum(L.old[p]["surplus"] or 0 for p in sel)
            sb = sum(L.new[p]["surplus"] or 0 for p in sel)
            print(f"| {lg} | {g} | {len(sel)} | {c[-10]} | {c[-5]} | {c[0]} | {c[5]} | {c[10]} | {dw:+.3f} | {_m(sa)} -> {_m(sb)} |")
    print()
    for lg, L in Ls.items():
        both = [p for p in L.prospects(L.new, True) if p in L.old and L.old[p]["fv"] is not None]
        key = lambda p: (L.new[p]["fv_continuous"] or 0) - (L.old[p]["fv_continuous"] or 0)   # noqa: E731
        for title, sel in (("up", sorted(both, key=key, reverse=True)[:10]), ("down", sorted(both, key=key)[:10])):
            print(f"### {lg}: largest 10 {title} (by continuous FV)\n")
            print("| player | age | level | bucket | IP | perf | resid | shift growth / revision | FV | peak WAR | surplus $M |")
            print("|---|---|---|---|---|---|---|---|---|---|---|")
            for p in sel:
                o, n, po = L.old[p], L.new[p], L.pop.get(p)
                dg, drv = L.shift(p)
                print(f"| {L.name(p)} | {n['age']} | {n['level']} | {n['bucket']} | {po.ip if po else 0:.0f} | {_f(po.perf if po else None)} | "
                      f"{_f(po.resid if po else None)} | {dg:+.3f} / {drv:+.3f} | {o['fv']} -> {n['fv']} ({key(p):+.1f}) | "
                      f"{o['peak_war']:+.2f} -> {n['peak_war']:+.2f} | {_m(o['surplus'] or 0)} -> {_m(n['surplus'] or 0)} |")
            print()


def _row(L: Step6, p: int) -> str:
    o, n, po = L.old.get(p) or {}, L.new[p], L.pop.get(p)
    dg, drv = L.shift(p)
    return (f"| {L.name(p)} | {n['age']} | {n['level']} | {n['bucket']} | {po.ip if po else 0:.0f} | {_f(po.perf if po else None)} | "
            f"{_f(po.resid if po else None)} | {dg:+.3f} / {drv:+.3f} | {o.get('fv')} -> {n['fv']} | "
            f"{(o.get('peak_war') or 0):+.2f} -> {n['peak_war']:+.2f} | {_m(o.get('surplus') or 0)} -> {_m(n['surplus'] or 0)} |")


HEAD = ("| player | age | level | bucket | IP | perf | resid | shift growth / revision | FV | peak WAR | surplus $M |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|")


def t_spot(Ls: dict[str, Step6]) -> None:
    print("## Spot checks\n")
    for lg, L in Ls.items():
        pros = [p for p in L.prospects(L.new, True) if p in L.pop and L.shift(p) != (0.0, 0.0)]
        young = sorted((p for p in pros if L.new[p]["age"] <= 21 and L.pop[p].resid >= 1.0), key=lambda p: -L.pop[p].resid)[:6]
        old = sorted((p for p in pros if L.new[p]["age"] >= 24 and L.pop[p].resid <= -1.0), key=lambda p: L.pop[p].resid)[:6]
        for title, sel in ((f"{lg}: young outperformers (21 or younger, resid >= +1)", young),
                           (f"{lg}: old underperformers (24 or older, resid <= -1)", old)):
            print(f"### {title}\n\n{HEAD}")
            for p in sel:
                print(_row(L, p))
            print()
        tid = next((t for t, ab in L.cfg.team_abbr_map.items() if ab == SPOT[lg]), None)
        org = [p for p in L.prospects(L.new, True) if p in L.pop and tid in (
            (L.players.get(p) or {}).get("parent_team_id"), (L.players.get(p) or {}).get("organization_id"),
            (L.players.get(p) or {}).get("team_id"))]
        org.sort(key=lambda p: -(L.new[p]["fv_continuous"] or 0))
        print(f"### {lg} {SPOT[lg]}: pitcher prospects with a qualifying MiLB line (top 8 by FV)\n\n{HEAD}")
        for p in org[:8]:
            print(_row(L, p))
        print()


def t_sym(Ls: dict[str, Step6]) -> None:
    print("## Symmetry: mean shift of outperformers vs underperformers at equal |resid| (pitcher prospects with a line)\n")
    print("| league | abs(resid) | outperformers n: FV / peak WAR change | underperformers n: FV / peak WAR change |")
    print("|---|---|---|---|")
    bins = ((0.0, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 9.0))
    for lg, L in Ls.items():
        both = [p for p in L.prospects(L.new, True) if p in L.old and L.old[p]["fv"] is not None and p in L.pop]
        for lo, hi in bins:
            cells = []
            for sgn in (1, -1):
                sel = [p for p in both if lo <= abs(L.pop[p].resid) < hi and (L.pop[p].resid > 0) == (sgn > 0)]
                if not sel:
                    cells.append("-")
                    continue
                dfv = st.mean((L.new[p]["fv_continuous"] or 0) - (L.old[p]["fv_continuous"] or 0) for p in sel)
                dw = st.mean((L.new[p]["peak_war"] or 0) - (L.old[p]["peak_war"] or 0) for p in sel)
                cells.append(f"{len(sel)}: {dfv:+.2f} / {dw:+.3f}")
            print(f"| {lg} | {lo:g}-{hi:g} | {cells[0]} | {cells[1]} |")
    print()


def t_pac(Ls: dict[str, Step6]) -> None:
    print("## PAC and the stat risk modifier removed for pitchers: stored ceiling and risk label\n")
    print("| league | pitcher prospects | ceiling changed | risk label changed | label moves |")
    print("|---|---|---|---|---|")
    for lg, L in Ls.items():
        both = [p for p in L.prospects(L.new, True) if p in L.old and L.old[p]["fv"] is not None]
        ceil = sum(1 for p in both if L.old[p]["ceiling"] != L.new[p]["ceiling"])
        risk = [(L.old[p]["risk"], L.new[p]["risk"]) for p in both if L.old[p]["risk"] != L.new[p]["risk"]]
        moves = ", ".join(f"{a}->{b} {n}" for (a, b), n in Counter(risk).most_common(4))
        print(f"| {lg} | {len(both)} | {ceil} | {len(risk)} | {moves or '-'} |")
    print()


def t_timing(args: argparse.Namespace) -> None:
    print("## fv_calc wall time per league (second run on each evaluated copy, this machine)\n")
    old = json.loads((eb.BASE / args.old / "timing.json").read_text())
    new = json.loads((eb.BASE / args.new / "timing.json").read_text())
    base = {"vmlb": 34.2, "ppl": 24.4, "emlb": 20.6}
    print("| league | before pitcher work (step 3 era) | step 5 review | step 6 | step 6 : before | step 6 without the row cache |")
    print("|---|---|---|---|---|---|")
    for lg in LEAGUES:
        print(f"| {lg} | {base[lg]:.1f}s | {old[lg]:.1f}s | {new[lg]:.1f}s | {new[lg] / base[lg]:.2f}x | {new.get(lg + '_no_cache', 0):.1f}s |")
    print()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("cmd", choices=["all", "beta", "vd1", "interp", "moves", "spot", "sym", "ratio", "pac", "timing"])
    p.add_argument("--old", default="golden-pe6rp")
    p.add_argument("--new", default="golden-pe7n")
    args = p.parse_args()
    Ls = {lg: Step6(lg, args.old, args.new) for lg in LEAGUES}
    table = {"beta": t_beta, "vd1": t_vd1, "interp": t_interp, "moves": t_moves, "spot": t_spot, "sym": t_sym,
             "ratio": t_ratio, "pac": t_pac}
    for name, fn in table.items():
        if args.cmd in ("all", name):
            fn(Ls)          # type: ignore[arg-type]
    if args.cmd in ("all", "timing"):
        t_timing(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
