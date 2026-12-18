"""Model vs actual awarded arbitration salary, pitchers and hitters (hitters: the league fit, ``data.arb_fit.hitter_arb_fit``, beside the old curve) (pitcher evaluation step 7 review, C.1 / C.3). Read-only.

Sample per standard-arbitration league: MLB players on a one-year contract of the latest contract season with 3-5
completed service years (arbitration year = completed years - 2), as ``data.arb_fit``. WAR band by the weighted MLB WAR
record (``stat_peak_war``). Per league, group (starters, relievers, hitters), WAR band and arbitration year: n, mean actual
salary, and the mean model salary:

    pitchers   the league's contract fit (``data.arb_fit.pitcher_arb_fit``) at the record WAR and at the projected peak WAR
               (stored ``peak_war``, what surplus pricing feeds it); the old curve (``arb.arb_salary`` chained by year) beside
    hitters    the current curve, ``arb.arb_salary`` chained by year from the rating ``player_value`` derives from the
               projected peak WAR (``WAR / 0.19 + 50``), as surplus pricing does

With ``--role usage`` (step 8 review follow-up) pitchers are grouped by usage in the award season instead of the
evaluation bucket: SP when GS >= 50 % of G (``pitcher_role.usage_role``'s share, no innings minimum) in the contract
season's MLB line, else in the season before when the award season has no MLB games; ``none`` without either.

    python3 scripts/research/arb_award_check.py [--data golden-pe11n] [--role bucket|usage]
"""
from __future__ import annotations

import argparse
import sqlite3
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_run as er  # noqa: E402
from statsplusplus.data.arb_fit import contract_season  # noqa: E402
from statsplusplus.data.service_time import service_time  # noqa: E402
from statsplusplus.evaluation.arb import arb_salary  # noqa: E402
from statsplusplus.evaluation.war import stat_peak_war  # noqa: E402

LEAGUES = ("vmlb", "emlb")
BANDS = ((-9.0, 0.5), (0.5, 1.0), (1.0, 2.0), (2.0, 99.0))


def _band(w: float) -> str:
    for lo, hi in BANDS:
        if lo <= w < hi:
            return "< 0.5" if lo < -1 else (f"{lo:g}+" if hi > 50 else f"{lo:g}-{hi:g}")
    return "?"


def _chain(war: float, bucket: str, year: int, min_sal: float) -> float:
    ovr = max(40, min(75, int(war / 0.19 + 50)))
    sal = float(arb_salary(ovr, bucket, 1, int(min_sal), int(min_sal)))
    for y in range(2, year + 1):
        sal = float(arb_salary(ovr, bucket, y, int(sal), int(min_sal)))
    return sal


def _usage(conn: sqlite3.Connection, season: int) -> dict[int, str]:
    from statsplusplus.evaluation.constants import PITCHER_USAGE_SP_SHARE
    out: dict[int, str] = {}
    for yr in (season - 1, season):           # the award season overrides the season before
        for pid, g, gs in conn.execute("SELECT player_id, SUM(g), SUM(gs) FROM mlb_pitching_stats WHERE split_id = 1 "
                                       "AND year = ? GROUP BY player_id", (yr,)):
            if g:
                out[int(pid)] = "SP" if (gs or 0) >= PITCHER_USAGE_SP_SHARE * g else "RP"
    return out


def rows_for(lg: str, data: str, role: str = "bucket") -> list[dict[str, Any]]:
    d = eb.BASE / data / lg
    ctx = load_evaluation_context(d)
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    env = er.build_env(conn, ctx)
    fit = er.pitcher_arb_fit_for(conn, ctx, env)
    hfit = er.hitter_arb_fit_for(conn, ctx, env)
    mn = float(ctx.league_minimum)
    uf = ctx.weights.get("USAGE_FACTOR") or {}
    u_of = lambda b: float((uf.get("SP" if b == "SP" else "RP" if b == "RP" else "H") or {}).get("u") or 1.0)  # noqa: E731
    season = contract_season(conn)
    ev = {int(r["player_id"]): r for r in conn.execute("SELECT player_id, bucket, peak_war FROM evaluated_player")}
    usage = _usage(conn, int(season)) if role == "usage" and season is not None else {}
    out = []
    for c in conn.execute("SELECT player_id, salary_0 FROM contracts WHERE is_major = 1 AND years = 1 AND season_year = ?",
                          (season,)):
        pid, sal = int(c["player_id"]), float(c["salary_0"] or 0)
        e = ev.get(pid)
        if e is None or sal <= 0:
            continue
        svc = service_time(conn, pid)
        if not svc.exact or not 3 <= svc.completed_years <= 5:
            continue
        yr = svc.completed_years - 2
        proj = float(e["peak_war"] or 0)
        if e["bucket"] in ("SP", "RP"):
            hist = env.pit_hist.get(pid)
            if not hist:
                continue
            rec = stat_peak_war(pid, "SP" if hist[0].get("is_sp") else "RP", {}, env.pit_hist, two_way=env.two_way)
            if rec is None or fit is None:
                continue
            prior_rec = prior_proj = prior_u = mn
            for y in range(1, yr + 1):              # never a cut year over year, as compute_player_value applies it
                prior_rec = max(fit.salary(rec, y, mn, e["bucket"]), prior_rec if y > 1 else mn)
                prior_proj = max(fit.salary(proj * u_of(e["bucket"]), y, mn, e["bucket"]), prior_proj if y > 1 else mn)
                prior_u = max(fit.salary(proj * u_of(e["bucket"]), y, mn, e["bucket"]), prior_u if y > 1 else mn)
            out.append({"g": (usage.get(pid, "none") + " (usage)") if role == "usage" else e["bucket"], "rec": rec, "proj": proj, "bkt": e["bucket"], "yr": yr, "act": sal, "fit_rec": prior_rec, "fit_proj": prior_proj, "fit_proj_u": prior_u,
                        "old": _chain(proj, e["bucket"], yr, mn)})
        else:
            rec = stat_peak_war(pid, e["bucket"], env.bat_hist, {}, two_way=env.two_way)
            if rec is None:
                continue
            row = {"g": "hitters", "rec": rec, "proj": proj, "yr": yr, "act": sal, "old": _chain(proj, e["bucket"], yr, mn)}
            if hfit is not None:
                prior_rec = prior_proj = prior_u = mn
                for y in range(1, yr + 1):          # never a cut year over year, as compute_player_value applies it
                    prior_rec = max(hfit.salary(rec, y, mn), prior_rec if y > 1 else mn)
                    prior_proj = max(hfit.salary(proj * u_of(e["bucket"]), y, mn), prior_proj if y > 1 else mn)
                    prior_u = max(hfit.salary(proj * u_of(e["bucket"]), y, mn), prior_u if y > 1 else mn)
                row.update(fit_rec=prior_rec, fit_proj=prior_proj, fit_proj_u=prior_u)
            out.append(row)
    conn.close()
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", default="golden-pe11n")
    p.add_argument("--role", choices=["bucket", "usage"], default="bucket")
    a = p.parse_args()
    pit = ("SP (usage)", "RP (usage)", "none (usage)") if a.role == "usage" else ("SP", "RP")
    for title, groups in (("Pitchers", pit), ("Hitters", ("hitters",))):
        print(f"## {title}: actual vs model arbitration salary ($M, means), by record-WAR band and arbitration year\n")
        if title == "Pitchers":
            print("| league | role | WAR band | arb year | n | actual | fit at record WAR | fit at projected WAR | old curve (projected) |")
            print("|---|---|---|---|---|---|---|---|---|")
        else:
            print("| league | WAR band | arb year | n | actual | fit at record WAR | fit at projected WAR | old curve (projected) | fit(projected) : actual | old : actual |")
            print("|---|---|---|---|---|---|---|---|---|---|")
        tot: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for lg in LEAGUES:
            rows = [r for r in rows_for(lg, a.data, a.role) if r["g"] in groups]
            cells: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
            for r in rows:
                cells[(r["g"], _band(r["rec"]), r["yr"])].append(r)
                tot[(lg, r["g"])].append(r)
            order = ["< 0.5", "0.5-1", "1-2", "2+"]
            for (g, band, yr), rs in sorted(cells.items(), key=lambda k: (k[0][0], order.index(k[0][1]), k[0][2])):
                m = lambda k: st.mean(r[k] for r in rs) / 1e6                                       # noqa: E731
                if title == "Pitchers":
                    print(f"| {lg} | {g} | {band} | {yr} | {len(rs)} | {m('act'):.2f} | {m('fit_rec'):.2f} | {m('fit_proj'):.2f} | "
                          f"{m('old'):.2f} |")
                else:
                    fr = f"{m('fit_rec'):.2f}" if "fit_rec" in rs[0] else "-"
                    fp = f"{m('fit_proj'):.2f}" if "fit_proj" in rs[0] else "-"
                    ratio = f"{m('fit_proj') / m('act'):.2f}" if "fit_proj" in rs[0] else "-"
                    print(f"| {lg} | {band} | {yr} | {len(rs)} | {m('act'):.2f} | {fr} | {fp} | {m('old'):.2f} | {ratio} | {m('old') / m('act'):.2f} |")
        print(f"\n### {title}: totals (all bands and years)\n")
        for (lg, g), rs in sorted(tot.items()):
            act = sum(r["act"] for r in rs) / 1e6
            parts = [f"actual {act:,.1f}"]
            for k, lab in (("fit_rec", "fit at record"), ("fit_proj", "fit at projected"), ("old", "old curve")):
                if k in rs[0]:
                    v = sum(r[k] for r in rs) / 1e6
                    parts.append(f"{lab} {v:,.1f} ({v / act:.2f})")
            print(f"- {lg} {g} (n {len(rs)}): " + ", ".join(parts) + " $M")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
