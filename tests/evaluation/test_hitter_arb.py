"""Hitter arbitration salaries from the league's contracts (finalization Phase 4)."""
from __future__ import annotations

import math
import sqlite3
from types import SimpleNamespace

import pytest

from statsplusplus.data import arb_fit
from statsplusplus.evaluation.constants import ARB_FIT_SHRINK_K, HITTER_ARB_PRIOR, HITTER_ARB_SMEAR_PRIOR
from statsplusplus.models.arb import ArbFit

MIN = 700_000


def _league(n: int, a: float, b: float, c: float, noise: float = 0.0):
    """A league of ``n`` standard-arbitration hitters whose awards follow ln(salary / min) = a + b * WAR + c * (year - 1)."""
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE contracts (player_id INTEGER, is_major INTEGER, years INTEGER, season_year INTEGER, salary_0 INTEGER)")
    bat, wars, years = {}, {}, {}
    for i in range(n):
        pid, war, yr = 1000 + i, (i % 11) / 3.0, 1 + i % 3
        sal = MIN * math.exp(a + b * war + c * (yr - 1) + (noise if i % 2 else -noise))
        conn.execute("INSERT INTO contracts VALUES (?, 1, 1, 2034, ?)", (pid, round(sal)))
        bat[pid], wars[pid], years[pid] = [{"year": 2033}], war, yr
    # contract_season needs 50 one-year major contracts in the season
    for j in range(60):
        conn.execute("INSERT INTO contracts VALUES (?, 1, 1, 2034, ?)", (9000 + j, MIN))
    return conn, bat, wars, years


@pytest.fixture
def patched(monkeypatch):
    def install(wars, years):
        monkeypatch.setattr("statsplusplus.data.service_time.service_time",
                            lambda conn, pid: SimpleNamespace(exact=pid in years, completed_years=years.get(pid, 0) + 2))
        monkeypatch.setattr("statsplusplus.evaluation.war.stat_peak_war",
                            lambda pid, bucket, bat, pit, two_way=None: wars.get(pid))
    return install


def test_the_sample_is_the_standard_arbitration_hitters(patched):
    conn, bat, wars, years = _league(30, 0.5, 0.4, 0.3)
    patched(wars, years)
    pit = {1000: [{"year": 2033}]}                       # a pitcher: no hitter sample row
    got = arb_fit.hitter_arb_sample(conn, bat, pit, set(), MIN)
    assert len(got) == 29
    assert all(0 < arb_year <= 3 for _, arb_year, _ in got)


def test_a_league_over_the_minimum_fits_and_shrinks_toward_the_prior(patched):
    conn, bat, wars, years = _league(120, 1.0, 0.3, 0.5)
    patched(wars, years)
    f = arb_fit.hitter_arb_fit(conn, bat, {}, set(), MIN, perpetual=False)
    assert f is not None and f.n == 120
    w = 120 / (120 + ARB_FIT_SHRINK_K)
    assert f.w == pytest.approx(w)
    assert f.a == pytest.approx(w * 1.0 + (1 - w) * HITTER_ARB_PRIOR["a"], abs=1e-3)
    assert f.b == pytest.approx(w * 0.3 + (1 - w) * HITTER_ARB_PRIOR["b"], abs=1e-3)
    assert f.smear_sp == f.smear_rp > 0


def test_a_small_league_takes_the_prior_and_a_perpetual_league_gets_no_fit(patched):
    conn, bat, wars, years = _league(5, 1.0, 0.3, 0.5)
    patched(wars, years)
    f = arb_fit.hitter_arb_fit(conn, bat, {}, set(), MIN, perpetual=False)
    assert f is not None and f.w == 0.0 and (f.a, f.b, f.c) == (HITTER_ARB_PRIOR["a"], HITTER_ARB_PRIOR["b"], HITTER_ARB_PRIOR["c"])
    assert f.smear_rp == HITTER_ARB_SMEAR_PRIOR
    assert arb_fit.hitter_arb_fit(conn, bat, {}, set(), MIN, perpetual=True) is None


def test_a_hitter_priced_with_the_fit_is_paid_the_fitted_award_and_never_cut():
    from statsplusplus.evaluation.player_value import compute_player_value
    f = ArbFit(0.64, 0.41, 0.41, 100, 0.7, 1.1, 1.1)
    kw = dict(fv_continuous=0.0, age=27, level="MLB", composite=55, ceiling=55, career_pa=2000, dpw=8_000_000, min_sal=MIN,
              years_control=3, pre_arb_years=0, point_war=1.5, neutralize_prospect_risk=True)
    r = compute_player_value(bucket="SS", arb_fit=f, **kw)
    assert [x["salary"] for x in r["breakdown"]] == [f.salary(1.5, y, MIN) for y in (1, 2, 3)]
    assert compute_player_value(bucket="SS", **kw)["breakdown"][0]["salary"] != r["breakdown"][0]["salary"]
    # §5y: a player already in arbitration (service 4: pre_arb_years = 3 - 4 = -1) starts at arbitration year 2.
    kw4 = dict(kw, years_control=2, pre_arb_years=-1)
    r4 = compute_player_value(bucket="SS", arb_fit=f, **kw4)
    assert [x["salary"] for x in r4["breakdown"]] == [f.salary(1.5, y, MIN) for y in (2, 3)]
