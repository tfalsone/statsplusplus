"""The one reader of arbitration salaries (``evaluation.service.projected_arb_salary``) and the stored fit it reads."""
from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest

from statsplusplus.data import evaluation_store as store
from statsplusplus.data import fv_calc
from statsplusplus.evaluation import service
from statsplusplus.models.arb import ArbFit

MIN = 700_000
FIT = ArbFit(0.6, 0.35, 0.4, 100, 0.7, 1.1, 1.1)


def _ctx(perpetual: bool = False):
    return SimpleNamespace(league_minimum=MIN, perpetual_arb=perpetual, dollars_per_war=8_000_000, weights={}, memo={})


def _ev(bucket: str = "CF", peak_war: float = 2.0, stat_war=None):
    return SimpleNamespace(bucket=bucket, peak_war=peak_war, stat_war=stat_war, composite=55, age=27)


@pytest.fixture
def patched(monkeypatch):
    def install(ev, fits):
        monkeypatch.setattr(store, "get_evaluation", lambda conn, pid, eval_date=None: ev)
        monkeypatch.setattr(store, "get_arb_fit", lambda conn, kind: fits.get(kind))
    return install


def test_standard_arbitration_prices_the_stored_fit_on_peak_war(patched):
    patched(_ev("CF", 2.0), {"hitter": FIT})
    assert service.projected_arb_salary(None, _ctx(), 1, 1, MIN) == FIT.salary(2.0, 1, MIN, "CF")


def test_pitchers_use_the_pitcher_fit(patched):
    pit = ArbFit(0.1, 0.5, 0.2, 80, 0.6, 1.0, 1.0)
    patched(_ev("SP", 2.0), {"hitter": FIT, "pitcher": pit})
    assert service.projected_arb_salary(None, _ctx(), 1, 2, MIN) == pit.salary(2.0, 2, MIN, "SP")


def test_an_arbitration_salary_is_never_a_cut(patched):
    patched(_ev("CF", 0.0), {"hitter": FIT})
    assert service.projected_arb_salary(None, _ctx(), 1, 3, 9_000_000) == 9_000_000


def test_a_league_without_a_fit_keeps_the_composite_curve(patched):
    from statsplusplus.evaluation.arb import arb_salary
    patched(_ev("CF", 2.0), {})
    assert service.projected_arb_salary(None, _ctx(), 1, 1, MIN) == arb_salary(55, "CF", 1, MIN, MIN)


def test_a_player_without_a_stored_evaluation_keeps_his_salary(patched):
    patched(None, {"hitter": FIT})
    assert service.projected_arb_salary(None, _ctx(), 1, 1, 1_234_567) == 1_234_567


def test_perpetual_arbitration_keeps_its_own_model(patched, monkeypatch):
    patched(_ev("CF", 2.0, stat_war=3.0), {"hitter": FIT})
    seen = {}

    def perp(age, war, dpw, min_sal, career_war=0.0, model=None):
        seen.update(age=age, war=war, career_war=career_war)
        return 4_000_000

    monkeypatch.setattr("statsplusplus.evaluation.arb.arb_salary_perpetual", perp)
    monkeypatch.setattr("statsplusplus.data.arb_fit.career_war", lambda conn, pid: 9.5)
    assert service.projected_arb_salary(None, _ctx(perpetual=True), 1, 1, MIN) == 4_000_000
    assert seen == {"age": 27, "war": 3.0, "career_war": 9.5}


def test_the_batch_stores_the_fits_and_the_store_reads_them_back(monkeypatch):
    conn = sqlite3.connect(":memory:")
    monkeypatch.setattr("statsplusplus.data.evaluation_run.pitcher_arb_fit_for", lambda c, ctx, env: None)
    monkeypatch.setattr("statsplusplus.data.evaluation_run.hitter_arb_fit_for", lambda c, ctx, env: FIT)
    fv_calc._store_arb_fits(conn, None, SimpleNamespace(game_date="2034-05-01"))
    assert store.get_arb_fit(conn, "hitter") == FIT
    assert store.get_arb_fit(conn, "pitcher") is None          # a perpetual league (or no pitcher fit) stores none
    fv_calc._store_arb_fits(conn, None, SimpleNamespace(game_date="2034-05-02"))   # replaced, not appended
    assert conn.execute("SELECT COUNT(*) FROM arb_fit").fetchone()[0] == 1


def test_a_league_db_from_before_the_table_reads_none():
    assert store.get_arb_fit(sqlite3.connect(":memory:"), "hitter") is None


def test_a_hitters_fit_is_priced_on_usage_scaled_peak_war_and_pitchers_on_peak_war(patched):
    ctx = _ctx()
    ctx.weights = {"USAGE_FACTOR": {"H": {"u": 0.9}, "SP": {"u": 0.8}}}
    patched(_ev("CF", 2.0), {"hitter": FIT})
    assert service.projected_arb_salary(None, ctx, 1, 1, MIN) == FIT.salary(1.8, 1, MIN, "CF")
    pit = ArbFit(0.1, 0.5, 0.2, 80, 0.6, 1.0, 1.0)
    ctx.memo.clear()   # a context reads each player's stored evaluation once; the stored row changes here
    patched(_ev("SP", 2.0), {"pitcher": pit})
    assert service.projected_arb_salary(None, ctx, 1, 1, MIN) == pit.salary(2.0, 1, MIN, "SP")
