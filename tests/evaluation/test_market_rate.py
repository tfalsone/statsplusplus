"""The league's market $/WAR: current-year salary over the model's expected full-season year-0 WAR (finalization §6k)."""

from __future__ import annotations

import json
import sqlite3

import pytest

from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.data import fv_calc
from statsplusplus.data.db import get_connection
from statsplusplus.data.market_contracts import market_contracts, salary_threshold
from statsplusplus.evaluation.player_value import compute_player_value
from statsplusplus.evaluation.surplus import market_dollars_per_war
from tests._fixture_league import build_fixture, remove_fixture

MIN_SAL = 800_000


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    cols = ", ".join(f"salary_{i} INTEGER" for i in range(15))
    c.execute("CREATE TABLE players (player_id INTEGER, level INTEGER, age INTEGER)")
    c.execute(f"CREATE TABLE contracts (player_id INTEGER, is_major INTEGER, years INTEGER, current_year INTEGER, {cols})")
    return c


def _add(c, pid, salaries, current_year, age=30, level=1, is_major=1):
    sal = list(salaries) + [None] * (15 - len(salaries))
    c.execute("INSERT INTO players VALUES (?,?,?)", (pid, level, age))
    c.execute("INSERT INTO contracts VALUES (?,?,?,?," + ",".join("?" * 15) + ")",
              (pid, is_major, len(salaries), current_year, *sal))


def test_rate_is_salary_over_expected_war():
    salaries = {1: 10_000_000, 2: 20_000_000, 3: 5_000_000}
    wars = {1: 1.0, 2: 3.0, 4: 9.0}                       # 3 has no WAR, 4 has no salary: both left out
    assert market_dollars_per_war(salaries, wars) == (7_500_000, 2, 30_000_000, 4.0)


def test_no_projection_means_no_rate():
    assert market_dollars_per_war({1: 5_000_000}, {}) is None
    assert market_dollars_per_war({1: 5_000_000}, {1: 0.0}) is None


def test_current_year_salary_not_the_first_year():
    c = _conn()
    _add(c, 1, [10_000_000, 15_000_000, 20_000_000], current_year=2)
    assert market_contracts(c, MIN_SAL) == {1: 20_000_000}


def test_after_the_season_the_next_contract_year_is_used_and_an_ended_contract_drops_out():
    c = _conn()
    _add(c, 1, [10_000_000, 15_000_000, 20_000_000], current_year=0)
    _add(c, 2, [10_000_000, 15_000_000], current_year=1)             # last year just finished
    assert market_contracts(c, MIN_SAL, skip=1) == {1: 15_000_000}


def test_set_filters_and_fallback():
    thr = salary_threshold(MIN_SAL)
    c = _conn()
    for pid in range(1, 31):
        _add(c, pid, [thr, thr], current_year=0)                     # 30 multi-year age-30 contracts: the primary set
    _add(c, 100, [thr], current_year=0)                              # one year: out
    _add(c, 101, [thr, thr], current_year=0, age=26)                 # under 28: out
    _add(c, 102, [thr - 1, thr - 1], current_year=0)                 # first-year salary below the threshold: out
    _add(c, 103, [thr, thr], current_year=0, level=2)                # not major league: out
    got = market_contracts(c, MIN_SAL)
    assert set(got) == set(range(1, 31))
    c2 = _conn()
    _add(c2, 1, [thr], current_year=0)
    _add(c2, 2, [thr, thr], current_year=0, age=26)
    assert set(market_contracts(c2, MIN_SAL)) == {1, 2}              # fewer than 30: every contract above the threshold


def test_value_path_exposes_the_war_before_the_in_season_share():
    kw = dict(fv_continuous=0.0, bucket="SS", age=29, level="MLB", composite=60, ceiling=60, career_pa=3000,
              stat_war=4.0, years_control=3, salaries=[10_000_000, 11_000_000, 12_000_000], dpw=8_000_000,
              min_sal=MIN_SAL)
    full, part = compute_player_value(**kw), compute_player_value(year0_share=0.25, **kw)
    assert part["year0_full_war"] == pytest.approx(full["year0_full_war"])
    assert part["path"][0]["war"] == pytest.approx(full["path"][0]["war"] * 0.25)


SLUG = "market_rate_test"


@pytest.fixture(scope="module")
def league():
    league_dir = build_fixture(SLUG, with_ovr=True)
    yield league_dir
    remove_fixture(SLUG)


def test_batch_prices_at_the_rate_of_the_same_run(league):
    avg = league / "config" / "league_averages.json"
    fv_calc.run(league)
    stored = json.loads(avg.read_text())
    assert stored["dollar_per_war_note"].startswith("Market rate:")
    conn = get_connection(league)
    try:
        ctx = load_evaluation_context(league)
        assert ctx.dollars_per_war == stored["dollar_per_war"]
        # Year 0 of a contract player is priced at the rate computed in this same run: value = WAR x rate (above 1 WAR).
        rows = conn.execute(
            "SELECT v.war, v.value FROM player_value_path v JOIN player_evaluation e USING (player_id) "
            "WHERE v.year_index = 0 AND v.war >= 1.0 AND e.ctrl_type = 'contract' AND e.level = 'MLB'").fetchall()
        assert rows
        for r in rows:
            assert r["value"] == pytest.approx(r["war"] * stored["dollar_per_war"], rel=1e-6)
        # and the stored rate is salary / expected WAR over the market contracts
        sal = sum(market_contracts(conn, ctx.league_minimum).values())
        assert f"current-year salary ${sal:,}" in stored["dollar_per_war_note"]
    finally:
        conn.close()


def test_fallback_keeps_the_existing_rate_for_a_league_with_no_market_contracts(league):
    avg = league / "config" / "league_averages.json"
    conn = get_connection(league)
    conn.execute("DELETE FROM contracts")
    conn.commit()
    conn.close()
    data = json.loads(avg.read_text())
    data["dollar_per_war"] = 7_654_321
    data["dollar_per_war_note"] = "seed"
    avg.write_text(json.dumps(data))
    fv_calc.run(league)
    after = json.loads(avg.read_text())
    assert after["dollar_per_war"] == 7_654_321 and after["dollar_per_war_note"] == "seed"
