#!/usr/bin/env python3
"""Does a carrying tool predict development beyond the ratings? (Phase 3, tested like PAC in design D8.)

For hitter prospects of the clean league-seasons (vMLB 2034, PPL 1954, PPL 1955; eMLB has no usable
cycle), regress the next cycle's growth and potential revision (shares of the gap per year) on

    carrying   1 if the potential tools earn a carrying-tool bonus at the player's position (or the bonus itself)
    controls   gap (potential - current bat wOBA), current bat wOBA, age fixed effects (within-age demeaning)

Fit on one league-season, score the others (errors centred per season, as in the D8 test) and report the
coefficient per fit and the held-out error removed by the carrying term. Read-only on frozen baselines.

    python3 scripts/research/carrying_tool_test.py [--baseline baseline-s112] [--max-age 24]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts" / "research"))
import development_rates_report as R  # noqa: E402
from statsplusplus.config.ratings import norm_continuous  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.data.evaluation_engine import load_carrying_tool_config  # noqa: E402
from statsplusplus.evaluation.carrying_tools import compute_carrying_tool_bonus  # noqa: E402

POS = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "LF", 8: "CF", 9: "RF", 10: "DH"}


def solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Solve a x = b (Gaussian elimination with partial pivoting)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        if abs(m[c][c]) < 1e-12:
            return [0.0] * n
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][k] * x[k] for k in range(r + 1, n))) / m[r][r]
    return x


def ols(x: list[list[float]], y: list[float]) -> tuple[list[float], list[float]]:
    """Coefficients and standard errors (no intercept: inputs are centred)."""
    k = len(x[0])
    xtx = [[sum(r[i] * r[j] for r in x) for j in range(k)] for i in range(k)]
    xty = [sum(r[i] * yy for r, yy in zip(x, y)) for i in range(k)]
    beta = solve(xtx, xty)
    resid = [yy - sum(b * v for b, v in zip(beta, r)) for r, yy in zip(x, y)]
    s2 = sum(e * e for e in resid) / max(1, len(y) - k)
    se = []
    for i in range(k):
        e = [0.0] * k
        e[i] = 1.0
        col = solve(xtx, e)
        se.append(math.sqrt(max(0.0, s2 * col[i])))
    return beta, se


def centre(rows: list[dict], key_age: str = "age") -> None:
    """Within-age demeaning of every numeric feature and outcome (age fixed effects)."""
    by: dict[int, list[dict]] = {}
    for r in rows:
        by.setdefault(r[key_age], []).append(r)
    for rs in by.values():
        for k in ("carry", "bonus", "gap", "cur", "grow", "cut"):
            m = sum(r[k] for r in rs) / len(rs)
            for r in rs:
                r[k + "_c"] = r[k] - m


def winsor(rows: list[dict], key: str) -> None:
    v = sorted(r[key] for r in rows)
    lo, hi = v[int(0.01 * (len(v) - 1))], v[int(0.99 * (len(v) - 1))]
    for r in rows:
        r[key] = max(lo, min(hi, r[key]))


def season_rows(baseline: str, lg: str, max_age: int) -> dict[str, list[dict]]:
    conn, scale, fit = R._open(baseline, lg)
    pairs = dr.league_switch_pairs(conn, scale=scale, woba_fit=fit)
    c = dr.collect(conn, dr.HITTER, scale=scale, woba_fit=fit, switch_pairs=pairs)
    assert c.empty is None and c.hist is not None
    cfg = load_carrying_tool_config(R.BASE / baseline / "frozen" / lg)
    pos = {int(p): POS.get(int(q)) for p, q in conn.execute("SELECT player_id, pos FROM players")}
    out: dict[str, list[dict]] = {}
    for x in c.obs:
        if x.age > max_age or x.cycle >= len(c.cycles):
            continue
        d0 = c.cycles[x.cycle][0]
        bucket = pos.get(x.pid)
        row = conn.execute("SELECT pot_cntct, pot_gap, pot_pow, pot_eye FROM ratings_history "
                           "WHERE player_id=? AND snapshot_date=?", (x.pid, d0)).fetchone()
        snap = c.hist.snaps[d0].get(x.pid)
        if not bucket or row is None or snap is None or any(v is None for v in row):
            continue
        tools = dict(zip(("contact", "gap", "power", "eye"), (float(norm_continuous(v, scale)) for v in row)))
        bonus, _ = compute_carrying_tool_bonus(tools, bucket, cfg)
        out.setdefault(f"{lg} {c.seasons[x.cycle]}", []).append({
            "age": x.age, "carry": 1.0 if bonus > 0 else 0.0, "bonus": bonus, "gap": x.gap, "cur": snap.c,
            "grow": x.grow / x.gap / x.years, "cut": x.cut / x.gap / x.years})
    for rows in out.values():
        winsor(rows, "grow")
        winsor(rows, "cut")
        centre(rows)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baseline", default="baseline-s112")
    ap.add_argument("--max-age", type=int, default=24)
    args = ap.parse_args()
    seasons: dict[str, list[dict]] = {}
    for lg in ("vmlb", "ppl"):
        seasons.update(season_rows(args.baseline, lg, args.max_age))
    print(f"hitter prospects aged <= {args.max_age}; carrying = a potential tool earns the bonus at his position\n")
    print(f"{'league-season':14} {'n':>6} {'carrying %':>10} | {'growth coef (se)':>20} {'revision coef (se)':>22}   (share of gap per year, vs age peers with the same gap and level)")
    for name, rows in seasons.items():
        feats = lambda r: [r["carry_c"], r["gap_c"], r["cur_c"]]  # noqa: E731
        bg, sg = ols([feats(r) for r in rows], [r["grow_c"] for r in rows])
        br, sr = ols([feats(r) for r in rows], [r["cut_c"] for r in rows])
        print(f"{name:14} {len(rows):6} {100 * sum(r['carry'] for r in rows) / len(rows):9.1f}% | "
              f"{bg[0]:+10.4f} ({sg[0]:.4f}) {br[0]:+12.4f} ({sr[0]:.4f})")
    print("\nHeld out (fit on the other league-seasons, score this one; errors centred per season):")
    print(f"{'held-out':14} {'outcome':9} {'MSE controls only':>18} {'MSE + carrying':>16} {'error removed':>14}")
    for held in seasons:
        train = [r for k, rs in seasons.items() if k != held for r in rs]
        test = seasons[held]
        for outcome in ("grow", "cut"):
            y = [r[outcome + "_c"] for r in train]
            b0, _ = ols([[r["gap_c"], r["cur_c"]] for r in train], y)
            b1, _ = ols([[r["carry_c"], r["gap_c"], r["cur_c"]] for r in train], y)
            e0 = [r[outcome + "_c"] - (b0[0] * r["gap_c"] + b0[1] * r["cur_c"]) for r in test]
            e1 = [r[outcome + "_c"] - (b1[0] * r["carry_c"] + b1[1] * r["gap_c"] + b1[2] * r["cur_c"]) for r in test]
            m0 = sum(e * e for e in e0) / len(e0)
            m1 = sum(e * e for e in e1) / len(e1)
            print(f"{held:14} {outcome:9} {m0:18.5f} {m1:16.5f} {100 * (m0 - m1) / m0:13.2f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
