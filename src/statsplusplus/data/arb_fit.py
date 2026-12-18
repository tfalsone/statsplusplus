"""Pitcher and hitter arbitration salaries fitted from the league's own contracts (pitcher evaluation step 7 review, C; hitters: finalization Phase 4).

Hitters use the same sample rule and form with their own prior (``HITTER_ARB_PRIOR``) and one smearing factor (no role).

Sample: MLB pitchers on a one-year contract of the latest contract season (the newest ``season_year`` with at least
``ARB_FIT_MIN_SEASON_CONTRACTS`` one-year major-league deals) with 3-5 completed service years (standard arbitration;
arbitration year = completed years - 2). Fit, pooled across roles (no reliever term: it failed the sign / |t| rule in
the step 7 review report, ``scripts/research/pitcher_arb_fit.py``):

    ln(salary / league minimum) = a + b * WAR + c * (arbitration year - 1)

WAR is the pitcher's weighted MLB WAR record (``war.stat_peak_war``; an arbitration award follows the record, and the
projection supplies the expected record). The league's own coefficients shrink toward the pooled prior
``PITCHER_ARB_PRIOR`` by ``n / (n + ARB_FIT_SHRINK_K)``. The salary is the fit times Duan's smearing factor (the mean of
exp(residual) of the league's contracts on that fit; step 8 review), since exp of a log fit returns about the median
award, not the mean. Perpetual-arbitration leagues have their own salary model and get
no fit. The batch and the service path build it from the same league data, so they agree.
"""

from __future__ import annotations

import math
import sqlite3
from typing import Any, Optional

from statsplusplus.evaluation.constants import (
    ARB_FIT_MIN_N, ARB_FIT_MIN_SEASON_CONTRACTS, ARB_FIT_SHRINK_K, ARB_SMEAR_ROLE_VAR_RATIO, HITTER_ARB_PRIOR,
    HITTER_ARB_SMEAR_PRIOR, PITCHER_ARB_PRIOR, PITCHER_ARB_SMEAR_PRIOR,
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
               min_sal: float) -> list[tuple[float, int, float, str]]:
    """``(record WAR, arbitration year, ln(salary / minimum), role)`` of the league's standard-arbitration pitchers; role
    = SP or RP in his latest MLB season (10+ starts = SP), used only for the smearing factor's role test."""
    from statsplusplus.data.service_time import service_time
    from statsplusplus.evaluation.war import stat_peak_war
    season = contract_season(conn)
    if season is None or min_sal <= 0:
        return []
    out: list[tuple[float, int, float, str]] = []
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
        role = "SP" if max(hist, key=lambda h: h["year"]).get("is_sp") else "RP"
        out.append((float(rec), svc.completed_years - 2, math.log(float(sal) / min_sal), role))
    return out


def fit_league(sample: list[tuple[Any, ...]]) -> tuple[float, float, float]:
    """Least squares of ``ln(salary / minimum)`` on WAR and the arbitration year (intercept, per WAR, per year)."""
    from statsplusplus.evaluation.pitcher_perf import wls
    b, _ = wls([[s[0], s[1] - 1] for s in sample], [s[2] for s in sample])
    return b[0], b[1], b[2]


def smearing(sample: list[tuple[Any, ...]], a: float, b: float, c: float) -> tuple[float, float]:
    """Duan's smearing factors ``(SP, RP)`` of ``sample`` on the fit (a, b, c): the mean of exp(residual), one value for
    both roles unless each role has ``ARB_FIT_MIN_N`` contracts and their residual variances differ by more than
    ``ARB_SMEAR_ROLE_VAR_RATIO``."""
    res = {"SP": [], "RP": []}  # type: dict[str, list[float]]
    for s in sample:
        res[s[3] if len(s) > 3 else "RP"].append(s[2] - (a + b * s[0] + c * (s[1] - 1)))

    def smear(r: list[float]) -> float:
        return sum(math.exp(x) for x in r) / len(r)

    def var(r: list[float]) -> float:
        m = sum(r) / len(r)
        return sum((x - m) ** 2 for x in r) / len(r)

    allr = res["SP"] + res["RP"]
    if not allr:
        return 1.0, 1.0
    if min(len(res["SP"]), len(res["RP"])) >= ARB_FIT_MIN_N:
        vs, vr = var(res["SP"]), var(res["RP"])
        if vr > 0 and not 1 / ARB_SMEAR_ROLE_VAR_RATIO <= vs / vr <= ARB_SMEAR_ROLE_VAR_RATIO:
            return smear(res["SP"]), smear(res["RP"])
    f = smear(allr)
    return f, f


def pitcher_arb_fit(conn: sqlite3.Connection, pit_hist: dict[int, list[dict[str, Any]]], two_way: set[int],
                    min_sal: float, perpetual: bool) -> Optional[ArbFit]:
    """The league's pitcher arbitration fit, or None for a perpetual-arbitration league (its own model applies)."""
    if perpetual:
        return None
    sample = arb_sample(conn, pit_hist, two_way, min_sal)
    n = len(sample)
    pa, pb, pc = PITCHER_ARB_PRIOR["a"], PITCHER_ARB_PRIOR["b"], PITCHER_ARB_PRIOR["c"]
    if n < ARB_FIT_MIN_N:
        return ArbFit(pa, pb, pc, n, 0.0, PITCHER_ARB_SMEAR_PRIOR, PITCHER_ARB_SMEAR_PRIOR)
    a, b, c = fit_league(sample)
    w = n / (n + ARB_FIT_SHRINK_K)
    fa, fb, fc = w * a + (1 - w) * pa, w * b + (1 - w) * pb, w * c + (1 - w) * pc
    s_sp, s_rp = smearing(sample, fa, fb, fc)
    return ArbFit(fa, fb, fc, n, w, s_sp, s_rp)


def hitter_arb_sample(conn: sqlite3.Connection, bat_hist: dict[int, list[dict[str, Any]]], pit_hist: dict[int, list[dict[str, Any]]],
                      two_way: set[int], min_sal: float) -> list[tuple[float, int, float]]:
    """``(record WAR, arbitration year, ln(salary / minimum))`` of the league's standard-arbitration hitters (a player with
    batting history and no pitching history, or a two-way player), by the rule of ``arb_sample``."""
    from statsplusplus.data.service_time import service_time
    from statsplusplus.evaluation.war import stat_peak_war
    season = contract_season(conn)
    if season is None or min_sal <= 0:
        return []
    out: list[tuple[float, int, float]] = []
    for pid, sal in conn.execute(
            "SELECT player_id, salary_0 FROM contracts WHERE is_major = 1 AND years = 1 AND season_year = ?", (season,)):
        pid = int(pid)
        if not bat_hist.get(pid) or (pit_hist.get(pid) and pid not in two_way) or not sal or float(sal) <= 0:
            continue
        svc = service_time(conn, pid)
        if not svc.exact or not 3 <= svc.completed_years <= 5:
            continue
        rec = stat_peak_war(pid, "DH", bat_hist, {}, two_way=two_way)
        if rec is None:
            continue
        out.append((float(rec), svc.completed_years - 2, math.log(float(sal) / min_sal)))
    return out


def hitter_arb_fit(conn: sqlite3.Connection, bat_hist: dict[int, list[dict[str, Any]]], pit_hist: dict[int, list[dict[str, Any]]],
                   two_way: set[int], min_sal: float, perpetual: bool) -> Optional[ArbFit]:
    """The league's hitter arbitration fit (shrunk toward ``HITTER_ARB_PRIOR`` by ``n / (n + ARB_FIT_SHRINK_K)``, Duan smearing
    on the shrunk fit), or None for a perpetual-arbitration league (its own model applies)."""
    if perpetual:
        return None
    sample = hitter_arb_sample(conn, bat_hist, pit_hist, two_way, min_sal)
    n = len(sample)
    pa, pb, pc = HITTER_ARB_PRIOR["a"], HITTER_ARB_PRIOR["b"], HITTER_ARB_PRIOR["c"]
    if n < ARB_FIT_MIN_N:
        return ArbFit(pa, pb, pc, n, 0.0, HITTER_ARB_SMEAR_PRIOR, HITTER_ARB_SMEAR_PRIOR)
    a, b, c = fit_league(sample)
    w = n / (n + ARB_FIT_SHRINK_K)
    fa, fb, fc = w * a + (1 - w) * pa, w * b + (1 - w) * pb, w * c + (1 - w) * pc
    smear = sum(math.exp(s[2] - (fa + fb * s[0] + fc * (s[1] - 1))) for s in sample) / n
    return ArbFit(fa, fb, fc, n, w, smear, smear)


_CAREER_BAT_WAR = "SELECT player_id, COALESCE(SUM(war), 0) FROM mlb_batting_stats WHERE split_id=1"
_CAREER_PIT_WAR = ("SELECT player_id, COALESCE(SUM((war + COALESCE(ra9war, war)) / 2.0), 0) "
                   "FROM mlb_pitching_stats WHERE split_id=1")


def career_war(conn: sqlite3.Connection, player_id: int) -> float:
    """Cumulative career MLB WAR (batting plus blended pitching) for the perpetual-arbitration model."""
    bat = conn.execute(_CAREER_BAT_WAR + " AND player_id=?", (player_id,)).fetchone()[1] or 0
    pit = conn.execute(_CAREER_PIT_WAR + " AND player_id=?", (player_id,)).fetchone()[1] or 0
    return float(bat + pit)


def career_war_by_player(conn: sqlite3.Connection) -> dict[int, float]:
    """``career_war`` for every player with MLB stats, in two queries (the batch's perpetual-arbitration start)."""
    out: dict[int, float] = {}
    for sql in (_CAREER_BAT_WAR, _CAREER_PIT_WAR):
        for pid, war in conn.execute(sql + " GROUP BY player_id"):
            out[pid] = out.get(pid, 0.0) + float(war or 0)
    return out
