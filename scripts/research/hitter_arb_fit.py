"""Hitter arbitration salaries from contract data (finalization Phase 4, hitter arbitration fit). Research only, read-only.

Sample per standard-arbitration league (as ``data.arb_fit``): MLB hitters on a one-year contract of the latest contract season
with 3-5 completed service years; arbitration year = completed years - 2. Fits, as for pitchers,

    ln(salary / league minimum) = a + b * record WAR + c * (arbitration year - 1) [+ g * position term]

with record WAR = the weighted MLB WAR record (``stat_peak_war``). Position terms are tested only by the sign / |t| rule
(same sign in both leagues, pooled |t| > 2): up the middle (C, SS, CF) and first base. The last lines print the pooled vMLB + eMLB
fit without a position term (the ``HITTER_ARB_PRIOR`` constant) and each league's Duan smearing factor on it.

    python3 scripts/research/hitter_arb_fit.py [--data golden-2b]
"""
from __future__ import annotations

import argparse
import math
import sqlite3
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import evaluation_run as er  # noqa: E402
from statsplusplus.data.arb_fit import contract_season  # noqa: E402
from statsplusplus.data.service_time import service_time  # noqa: E402
from statsplusplus.evaluation.pitcher_perf import wls  # noqa: E402
from statsplusplus.evaluation.war import stat_peak_war  # noqa: E402

STANDARD = ("vmlb", "emlb")
UTM = ("C", "SS", "CF")


def sample(lg: str, data: str) -> list[dict[str, Any]]:
    d = eb.BASE / data / lg
    ctx = load_evaluation_context(d)
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    env = er.build_env(conn, ctx)
    season = contract_season(conn)
    ev = {int(r["player_id"]): r for r in conn.execute("SELECT player_id, bucket, peak_war FROM evaluated_player")}
    out = []
    for c in conn.execute("SELECT player_id, salary_0 FROM contracts WHERE is_major = 1 AND years = 1 AND season_year = ?", (season,)):
        pid, sal = int(c["player_id"]), float(c["salary_0"] or 0)
        e = ev.get(pid)
        if e is None or e["bucket"] in ("SP", "RP") or sal <= 0:
            continue
        svc = service_time(conn, pid)
        if not svc.exact or not 3 <= svc.completed_years <= 5:
            continue
        rec = stat_peak_war(pid, e["bucket"], env.bat_hist, {}, two_way=env.two_way)
        if rec is None:
            continue
        out.append({"rec": rec, "proj": float(e["peak_war"] or 0), "yr": svc.completed_years - 2, "y": math.log(sal / ctx.league_minimum),
                    "utm": 1.0 if e["bucket"] in UTM else 0.0, "b1": 1.0 if e["bucket"] == "1B" else 0.0})
    conn.close()
    return out


def fit(rows: list[dict[str, Any]], x: str, terms: tuple[str, ...]) -> tuple[list[float], list[float], float]:
    X = [[r[x], r["yr"] - 1] + [r[t] for t in terms] for r in rows]
    y = [r["y"] for r in rows]
    b, se = wls(X, y)
    pred = [b[0] + sum(c * v for c, v in zip(b[1:], xx)) for xx in X]
    m = sum(y) / len(y)
    return b, se, 1 - sum((p - v) ** 2 for p, v in zip(pred, y)) / sum((v - m) ** 2 for v in y)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", default="golden-2b")
    a = p.parse_args()
    S = {lg: sample(lg, a.data) for lg in STANDARD}
    print("## Arbitration-year salary fits, hitters: ln(salary / minimum) (coefficients with t)\n")
    print("| league | WAR | n | a | b per WAR (t) | c per arb year (t) | g up the middle (t) | g first base (t) | R^2 | R^2 without g |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for x in ("rec", "proj"):
        for lg in STANDARD + ("pooled",):
            rows = S[lg] if lg != "pooled" else [r for k in STANDARD for r in S[k]]
            b, se, r2 = fit(rows, x, ("utm", "b1"))
            _, _, r2n = fit(rows, x, ())
            t = [bb / s if s else float("nan") for bb, s in zip(b, se)]
            print(f"| {lg} | {'record' if x == 'rec' else 'projected'} | {len(rows)} | {b[0]:.3f} | {b[1]:+.3f} ({t[1]:.1f}) | "
                  f"{b[2]:+.3f} ({t[2]:.1f}) | {b[3]:+.3f} ({t[3]:.1f}) | {b[4]:+.3f} ({t[4]:.1f}) | {r2:.3f} | {r2n:.3f} |")
    print("\nPer-league position terms (sign check): " + "; ".join(
        f"{lg} utm {fit(S[lg], 'rec', ('utm',))[0][3]:+.3f}, 1B {fit(S[lg], 'rec', ('b1',))[0][3]:+.3f}" for lg in STANDARD))
    rows = [r for k in STANDARD for r in S[k]]
    b, se, r2 = fit(rows, "rec", ())
    print(f"\nPooled prior (record WAR, no position term): a = {b[0]:.4f}, b = {b[1]:.4f}, c = {b[2]:.4f} "
          f"(se {se[0]:.4f} / {se[1]:.4f} / {se[2]:.4f}), R^2 {r2:.3f}, n {len(rows)}")
    for lg in STANDARD:
        res = [r["y"] - (b[0] + b[1] * r["rec"] + b[2] * (r["yr"] - 1)) for r in S[lg]]
        print(f"Duan smearing factor of {lg} on the pooled prior: {sum(math.exp(x) for x in res) / len(res):.3f} (n {len(res)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
