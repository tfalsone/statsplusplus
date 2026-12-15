"""evaluation.service.evaluate and the stored value path (Phase R, step R3; decision A2).

Invariants:
  * the stored years sum to the stored total (``player_value_path.surplus`` vs ``player_evaluation.surplus``);
  * ``evaluate`` without overrides reproduces the stored rows and path;
  * overrides change the result and are never stored.
"""

from __future__ import annotations

import pytest

from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.data import fv_calc
from statsplusplus.data.db import get_connection
from statsplusplus.evaluation.constants import MODEL_EPOCH
from statsplusplus.evaluation.player_value import compute_player_value
from statsplusplus.evaluation.service import Overrides, build_env, evaluate
from tests._fixture_league import build_fixture, remove_fixture

SLUG = "evaluation_service_test"


@pytest.fixture(scope="module")
def league():
    league_dir = build_fixture(SLUG, with_ovr=True)
    fv_calc.run(league_dir)
    conn = get_connection(league_dir)
    try:
        yield league_dir, conn, load_evaluation_context(league_dir)
    finally:
        conn.close()
        remove_fixture(SLUG)


def _stored_path(conn, pid):
    return conn.execute(
        "SELECT year_index, season, age, war, salary, value, surplus, war_rate FROM player_value_path "
        "WHERE player_id=? ORDER BY year_index", (pid,)).fetchall()


def test_stored_totals_equal_sum_of_stored_years(league):
    _, conn, _ = league
    rows = conn.execute("SELECT player_id, surplus FROM player_evaluation").fetchall()
    assert rows
    with_path = 0
    for pid, total in rows:
        years = [r["surplus"] for r in _stored_path(conn, pid)]
        with_path += bool(years)
        assert abs(total - sum(years)) <= 1.0 + 1e-6   # integer rounding of the point totals and the total, (pid, total, sum(years))
    assert with_path


def test_evaluate_without_overrides_reproduces_stored_rows_and_path(league):
    _, conn, ctx = league
    stored = {r["player_id"]: tuple(r) for r in conn.execute("SELECT * FROM player_evaluation")}
    evals = evaluate(conn, None, ctx)
    assert set(evals) == set(stored)
    for pid, e in evals.items():
        assert e.to_row() + (MODEL_EPOCH,) == stored[pid]      # the stored row carries the stamp
        got = [(y.year_index, y.season, y.age, y.war, y.salary, y.value, y.surplus, y.war_rate) for y in e.path]
        assert got == [tuple(r) for r in _stored_path(conn, pid)]


def test_war_rate_is_war_without_the_playing_time_ramp(league):
    """war_rate (talent) >= war (realized); they agree for established players (no ramp)."""
    _, conn, ctx = league
    evals = evaluate(conn, None, ctx)
    ramped = 0
    for e in evals.values():
        for y in e.path:
            assert y.war_rate >= y.war - 1e-9
            if e.stat_confidence >= 1.0:
                assert abs(y.war_rate - y.war) < 1e-9
            ramped += y.war_rate > y.war + 1e-6
    assert ramped


def test_evaluate_a_subset_matches_the_batch(league):
    _, conn, ctx = league
    pids = [r[0] for r in conn.execute("SELECT player_id FROM player_evaluation")]
    env = build_env(conn, ctx)
    batch = evaluate(conn, None, ctx, env=env)
    for pid in pids:
        assert evaluate(conn, [pid], ctx, env=env)[pid] == batch[pid]
    assert evaluate(conn, [987654321], ctx, env=env) == {}


def test_overrides_change_the_result_and_are_not_stored(league):
    _, conn, ctx = league
    pid = conn.execute("SELECT player_id FROM player_evaluation WHERE years_control > 0 LIMIT 1").fetchone()[0]
    before = conn.execute("SELECT * FROM player_evaluation WHERE player_id=?", (pid,)).fetchone()
    base = evaluate(conn, [pid], ctx)[pid]
    cheap = evaluate(conn, [pid], ctx, Overrides(years_control=3, salaries=(900_000, 900_000, 900_000)))[pid]
    dear = evaluate(conn, [pid], ctx, Overrides(years_control=3, salaries=(30_000_000,) * 3))[pid]
    assert cheap.surplus > dear.surplus
    assert len(cheap.path) == 3 and base.to_row() + (MODEL_EPOCH,) == tuple(before)
    assert tuple(conn.execute("SELECT * FROM player_evaluation WHERE player_id=?", (pid,)).fetchone()) == tuple(before)


@pytest.mark.parametrize("kw", [
    dict(fv_continuous=55, bucket="SS", age=21, level="AA", composite=45, ceiling=62),
    dict(fv_continuous=45, bucket="SP", age=23, level="AAA", composite=48, ceiling=55),
    dict(fv_continuous=40, bucket="RP", age=24, level="AAA", composite=45, ceiling=50),
    dict(fv_continuous=0, bucket="CF", age=29, level="MLB", composite=58, ceiling=58, career_pa=2000,
         stat_war=3.5, years_control=3, salaries=[9_000_000, 9_000_000, 9_000_000]),
    dict(fv_continuous=0, bucket="1B", age=33, level="MLB", composite=45, ceiling=45, career_pa=3000,
         stat_war=0.2, years_control=3, salaries=[25_000_000, 25_000_000, 25_000_000]),   # owed money: negative
])
def test_path_sums_to_total_for_the_pure_value_function(kw):
    r = compute_player_value(dpw=8_000_000, min_sal=800_000, **kw)
    assert abs(r["surplus"] - sum(y["surplus"] for y in r["path"])) <= 1e-6
    assert [round(y["war"], 2) for y in r["path"]] == [y["war"] for y in r["breakdown"]]


def test_development_rates_load_through_the_context_and_the_service(league):
    """Phase 2: the rates come through ``EvaluationContext.development_rates`` (no loader of their own)."""
    from statsplusplus.evaluation.constants import DEVELOPMENT_PRIOR
    from statsplusplus.evaluation.service import development_rates
    league_dir, _, ctx = league
    assert ctx.development_rates is None and ctx.experimental_development == {}     # the fixture league has neither
    for kind in ("hitter", "pitcher"):
        r = development_rates(ctx, kind)
        assert r.status == "prior_only" and r.seasons == 0 and r.w == 0.0
        assert r.prior_version == DEVELOPMENT_PRIOR["version"] and sorted(r.ages) == list(range(17, 27))
        assert all(a.source == "prior" for a in r.ages.values()) and r.notes


def test_experimental_development_settings_reach_the_context(league):
    import json
    league_dir, _, _ = league
    path = league_dir / "config" / "league_settings.json"
    original = path.read_text()
    try:
        cfg = json.loads(original)
        cfg["experimental_development"] = {"aging_speed": "Fast", "batter_development_speed": "", "other": "ignored"}
        path.write_text(json.dumps(cfg))
        assert load_evaluation_context(league_dir).experimental_development == {"aging_speed": "Fast"}
    finally:
        path.write_text(original)
