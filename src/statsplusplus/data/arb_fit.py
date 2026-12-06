"""Pitcher arbitration salaries fitted from the league's own contracts (pitcher evaluation step 7 review, C).

Sample: MLB pitchers on a one-year contract of the latest contract season (the newest ``season_year`` with at least
``ARB_FIT_MIN_SEASON_CONTRACTS`` one-year major-league deals) with 3-5 completed service years (standard arbitration;
arbitration year = completed years - 2). Fit, pooled across roles (no reliever term: it failed the sign / |t| rule in
the step 7 review report, ``scripts/research/pitcher_arb_fit.py``):

    ln(salary / league minimum) = a + b * WAR + c * (arbitration year - 1)

WAR is the pitcher's weighted MLB WAR record (``war.stat_peak_war``; an arbitration award follows the record, and the
projection supplies the expected record). The league's own coefficients shrink toward the pooled prior
``PITCHER_ARB_PRIOR`` by ``n / (n + ARB_FIT_SHRINK_K)``. Perpetual-arbitration leagues have their own salary model and get
no fit. The batch and the service path build it from the same league data, so they agree.
"""

from __future__ import annotations

import math
import sqlite3
from typing import Any, Optional

from statsplusplus.evaluation.constants import (
    ARB_FIT_MIN_N, ARB_FIT_MIN_SEASON_CONTRACTS, ARB_FIT_SHRINK_K, PITCHER_ARB_PRIOR,
)
from statsplusplus.models.arb import ArbFit


def contract_season(conn: sqlite3.Connection) -> Optional[int]:
    """The newest season with at least ``ARB_FIT_MIN_SEASON_CONTRACTS`` one-year major-league contracts."""
    rows = conn.execute(
        """SELECT season_year, COUNT(*) FROM contracts WHERE is_major = 1 AND years = 1 AND season_year > 0
           GROUP BY season_year ORDER BY season_year DESC""").fetchall()
    for y, n in rows:
        if n >= ARB_FIT_MIN_SEASON_CONTRACTS:
            return int(y)
    return None


def arb_sample(conn: sqlite3.Connection, pit_hist: dict[int, list[dict[str, Any]]], two_way: set[int],
               min_sal: float) -> list[tuple[float, int, float]]:
    """``(record WAR, arbitration year, ln(salary / minimum))`` of the league's standard-arbitration pitchers."""
    from statsplusplus.evaluation.arb import service_time
    from statsplusplus.evaluation.war import stat_peak_war
    season = contract_season(conn)
    if season is None or min_sal <= 0:
        return []
    out: list[tuple[float, int, float]] = []
    for pid, sal in conn.execute(
            "SELECT player_id, salary_0 FROM contracts WHERE is_major = 1 AND years = 1 AND season_year = ?", (season,)):
        hist = pit_hist.get(int(pid))
        if not hist or not sal or float(sal) <= 0:
            continue
        svc = service_time(conn, int(pid))
        if not svc.exact or not 3 <= svc.completed_years <= 5:
            continue
        bucket = "SP" if hist[0].get("is_sp") else "RP"
        rec = stat_peak_war(int(pid), bucket, {}, pit_hist, two_way=two_way)
        if rec is None:
            continue
        out.append((float(rec), svc.completed_years - 2, math.log(float(sal) / min_sal)))
    return out


def fit_league(sample: list[tuple[float, int, float]]) -> tuple[float, float, float]:
    """Least squares of ``ln(salary / minimum)`` on WAR and the arbitration year (intercept, per WAR, per year)."""
    from statsplusplus.evaluation.pitcher_perf import wls
    b, _ = wls([[w, y - 1] for w, y, _ in sample], [v for _, _, v in sample])
    return b[0], b[1], b[2]


def pitcher_arb_fit(conn: sqlite3.Connection, pit_hist: dict[int, list[dict[str, Any]]], two_way: set[int],
                    min_sal: float, perpetual: bool) -> Optional[ArbFit]:
    """The league's pitcher arbitration fit, or None for a perpetual-arbitration league (its own model applies)."""
    if perpetual:
        return None
    sample = arb_sample(conn, pit_hist, two_way, min_sal)
    n = len(sample)
    pa, pb, pc = PITCHER_ARB_PRIOR["a"], PITCHER_ARB_PRIOR["b"], PITCHER_ARB_PRIOR["c"]
    if n < ARB_FIT_MIN_N:
        return ArbFit(pa, pb, pc, n, 0.0)
    a, b, c = fit_league(sample)
    w = n / (n + ARB_FIT_SHRINK_K)
    return ArbFit(w * a + (1 - w) * pa, w * b + (1 - w) * pb, w * c + (1 - w) * pc, n, w)
