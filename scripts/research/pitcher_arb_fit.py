"""Pitcher arbitration salaries from contract data (pitcher evaluation step 7 review, C). Research only, read-only.

Sample per league (``data.arb_fit.arb_sample``): MLB pitchers on a one-year contract of the latest contract season with
3-5 completed service years; arbitration year = completed years - 2. Fits

    ln(salary / league minimum) = a + b * WAR + c * (arbitration year - 1) [+ g * RP]

with WAR either the weighted MLB WAR record (``stat_peak_war``, what the batch fit uses) or the model's projected peak
WAR (stored ``peak_war``), with and without the reliever term. ``prior`` prints the pooled vMLB + eMLB record fit without
the reliever term (the ``PITCHER_ARB_PRIOR`` constant). PPL (perpetual arbitration) is checked for the role artifact:
median salary reliever : starter by record-WAR band, against the perpetual model's 1.00 (it has no role term).

    python3 scripts/research/pitcher_arb_fit.py [--data golden-pe9n]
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

LEAGUES = ("vmlb", "emlb", "ppl")
STANDARD = ("vmlb", "emlb")
BANDS = ((-9.0, 0.5), (0.5, 1.0), (1.0, 2.0), (2.0, 99.0))


def sample(lg: str, data: str) -> list[dict[str, Any]]:
    d = eb.BASE / data / lg
    ctx = load_evaluation_context(d)
    conn = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    env = er.build_env(conn, ctx)
    perpetual = bool(ctx.perpetual_arb)
    season = contract_season(conn)
    ev = {int(r["player_id"]): r for r in conn.execute("SELECT player_id, bucket, peak_war FROM evaluated_player")}
    out = []
    for c in conn.execute("SELECT player_id, salary_0 FROM contracts WHERE is_major = 1 AND years = 1 AND season_year = ?",
                          (season,)):
        pid = int(c["player_id"])
        hist = env.pit_hist.get(pid)
        e = ev.get(pid)
        sal = float(c["salary_0"] or 0)
        if not hist or e is None or e["bucket"] not in ("SP", "RP") or sal <= 0:
            continue
        svc = service_time(conn, pid)
        if not perpetual and (not svc.exact or not 3 <= svc.completed_years <= 5):
            continue
        rec = stat_peak_war(pid, "SP" if hist[0].get("is_sp") else "RP", {}, env.pit_hist, two_way=env.two_way)
        if rec is None:
            continue
        out.append({"rp": e["bucket"] == "RP", "rec": rec, "proj": float(e["peak_war"] or 0),
                    "yr": 1 if perpetual else svc.completed_years - 2, "y": math.log(sal / ctx.league_minimum), "sal": sal})
    conn.close()
    return out


def fit(rows: list[dict[str, Any]], x: str, rp: bool) -> tuple[list[float], list[float], float]:
    X = [[r[x], r["yr"] - 1] + ([1.0 if r["rp"] else 0.0] if rp else []) for r in rows]
    y = [r["y"] for r in rows]
    b, se = wls(X, y)
    pred = [b[0] + sum(c * v for c, v in zip(b[1:], xx)) for xx in X]
    m = sum(y) / len(y)
    return b, se, 1 - sum((p - v) ** 2 for p, v in zip(pred, y)) / sum((v - m) ** 2 for v in y)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", default="golden-pe9n")
    a = p.parse_args()
    S = {lg: sample(lg, a.data) for lg in LEAGUES}
    print("## Arbitration-year salary fits, pitchers: ln(salary / minimum) (coefficients with t)\n")
    print("| league | WAR | n (RP) | a | b per WAR (t) | c per arb year (t) | g reliever (t) | R^2 | R^2 without g |")
    print("|---|---|---|---|---|---|---|---|---|")
    for x in ("rec", "proj"):
        for lg in STANDARD + ("pooled",):
            rows = S[lg] if lg != "pooled" else [r for k in STANDARD for r in S[k]]
            b, se, r2 = fit(rows, x, True)
            _, _, r2n = fit(rows, x, False)
            t = [bb / s if s else float("nan") for bb, s in zip(b, se)]
            print(f"| {lg} | {'record' if x == 'rec' else 'projected'} | {len(rows)} ({sum(r['rp'] for r in rows)}) | {b[0]:.3f} | "
                  f"{b[1]:+.3f} ({t[1]:.1f}) | {b[2]:+.3f} ({t[2]:.1f}) | {b[3]:+.3f} ({t[3]:.1f}) | {r2:.3f} | {r2n:.3f} |")
    b, se, r2 = fit([r for k in STANDARD for r in S[k]], "rec", False)
    print(f"\nPooled prior (record WAR, no reliever term): a = {b[0]:.4f}, b = {b[1]:.4f}, c = {b[2]:.4f} "
          f"(se {se[0]:.4f} / {se[1]:.4f} / {se[2]:.4f}), R^2 {r2:.3f}, n {sum(len(S[k]) for k in STANDARD)}\n")
    print("## PPL (perpetual arbitration): one-year contracts, median salary RP : SP by record-WAR band\n")
    print("The perpetual model (`arb_salary_perpetual`) prices on WAR and career WAR only: RP : SP = 1.00 at equal WAR.\n")
    print("| WAR band | SP n | RP n | median RP : SP |")
    print("|---|---|---|---|")
    for lo, hi in BANDS:
        sp = sorted(r["sal"] for r in S["ppl"] if not r["rp"] and lo <= r["rec"] < hi)
        rp = sorted(r["sal"] for r in S["ppl"] if r["rp"] and lo <= r["rec"] < hi)
        ratio = f"{rp[len(rp) // 2] / sp[len(sp) // 2]:.2f}" if sp and rp else "-"
        print(f"| {lo:g} to {hi:g} | {len(sp)} | {len(rp)} | {ratio} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
