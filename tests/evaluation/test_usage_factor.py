"""Usage factor of the value path (finalization Phase 4, playing time)."""
from __future__ import annotations

import sqlite3

import pytest

from statsplusplus.data import usage_factor as uf
from statsplusplus.evaluation.constants import ModelWeights, USAGE_PRIOR, USAGE_SHRINK_K
from statsplusplus.evaluation.player_value import compute_player_value, usage_factor


def _db(hitter_pa: dict[int, dict[int, float]], pitchers: dict[int, dict[int, tuple[float, float, float]]] | None = None):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE mlb_batting_stats (player_id, year, split_id, pa, g)")
    conn.execute("CREATE TABLE mlb_pitching_stats (player_id, year, split_id, outs, g, gs)")
    for pid, ys in hitter_pa.items():
        for y, pa in ys.items():
            conn.execute("INSERT INTO mlb_batting_stats VALUES (?,?,1,?,?)", (pid, y, pa, 162 if pa >= 450 else 80))
    for pid, ys in (pitchers or {}).items():
        for y, (ip, g, gs) in ys.items():
            conn.execute("INSERT INTO mlb_pitching_stats VALUES (?,?,1,?,?,?)", (pid, y, ip * 3, g, gs))
    return conn


def _hitters(n: int, pa: float, anchor_pa: float = 540.0):
    """``n`` regulars with 500 PA in 2029 and ``pa`` after, plus 40 anchor hitters of ``anchor_pa`` in the last season."""
    d: dict[int, dict[int, float]] = {}
    for i in range(n):
        d[i] = {y: (500.0 if y == 2029 else pa) for y in range(2029, 2035)}
    for j in range(40):
        d[1000 + j] = {2034: anchor_pa}
    return d


def test_a_regular_who_plays_less_than_the_anchor_hitters_gets_the_ratio():
    conn = _db(_hitters(20, 459.0))
    m = uf.measure(conn, 2035)["H"]
    assert m["basis"] == pytest.approx((40 * 540.0 + 20 * 459.0) / 60)   # the anchor: every PA >= 300 hitter of the last season
    assert m["raw"] == pytest.approx(459.0 / m["basis"], abs=0.01)


def test_a_zero_season_counts_and_a_player_who_never_returns_does_not():
    d = _hitters(20, 540.0)
    d[500] = {2029: 600.0, 2031: 600.0}           # nothing in 2030: a zero season (returns in 2031)
    d[501] = {2029: 600.0, 2030: 600.0}           # nothing after 2030: left the game, not counted
    with_zero = uf.measure(_db(d), 2035)["H"]
    without = uf.measure(_db(_hitters(20, 540.0)), 2035)["H"]
    assert with_zero["n"] > without["n"]
    assert with_zero["mean"] < without["mean"] + 600.0


def test_the_factor_is_capped_at_one_and_shrinks_toward_the_prior():
    conn = _db(_hitters(60, 600.0))               # regulars play more than the anchor hitters: capped at 1
    out = uf.usage_factor(conn, 2035)
    n = out["H"]["n"]
    assert out["H"]["raw"] == 1.0
    w = n / (n + USAGE_SHRINK_K)
    assert out["H"]["u"] == pytest.approx(w * 1.0 + (1 - w) * USAGE_PRIOR["H"], abs=1e-3)
    assert out["k"] == USAGE_SHRINK_K


def test_a_role_without_enough_seasons_takes_the_prior():
    out = uf.usage_factor(_db(_hitters(5, 400.0)), 2035)
    assert out["H"]["n"] < 30 and out["H"]["u"] == USAGE_PRIOR["H"] and out["H"]["raw"] is None
    assert out["SP"]["shrunk"] == USAGE_PRIOR["SP"] and out["RP"]["shrunk"] == USAGE_PRIOR["RP"]


def test_starters_and_relievers_are_measured_by_their_prior_season_role():
    pit: dict[int, dict[int, tuple[float, float, float]]] = {}
    for i in range(30):
        pit[i] = {y: (170.0 if y < 2034 else 120.0, 32, 32) for y in range(2029, 2035)}          # starters
        pit[100 + i] = {y: (60.0 if y < 2034 else 30.0, 60, 0) for y in range(2029, 2035)}        # relievers
    out = uf.measure(_db(_hitters(35, 540.0), pit), 2035)
    assert out["SP"]["basis"] > out["SP"]["mean"] and out["RP"]["basis"] > out["RP"]["mean"]
    assert 0 < out["SP"]["raw"] < 1 and 0 < out["RP"]["raw"] < 1


def _weights(h=0.9, sp=0.8, rp=0.95):
    return ModelWeights({"USAGE_FACTOR": {"H": {"u": h}, "SP": {"u": sp}, "RP": {"u": rp}}})


def test_the_factor_for_a_bucket_and_without_one():
    w = _weights()
    assert (usage_factor(w, "SS"), usage_factor(w, "SP"), usage_factor(w, "RP")) == (0.9, 1.0, 1.0)   # hitters only
    assert usage_factor(None, "SS") == 1.0 and usage_factor(ModelWeights({}), "SP") == 1.0


def test_the_value_path_scales_realized_war_only():
    kw = dict(fv_continuous=0.0, age=27, level="MLB", composite=55, ceiling=55, career_pa=2000, dpw=8_000_000,
              min_sal=700_000, years_control=3, pre_arb_years=0, point_war=2.0, neutralize_prospect_risk=True)
    base = compute_player_value(bucket="SS", **kw)
    scaled = compute_player_value(bucket="SS", weights=_weights(h=0.9), **kw)
    assert scaled["peak_war"] == base["peak_war"] and scaled["tool_war"] == base["tool_war"]
    for a, b in zip(base["path"], scaled["path"]):
        assert b["war"] == pytest.approx(0.9 * a["war"], abs=0.02)
        assert b["war_rate"] == a["war_rate"]
    assert scaled["surplus"] < base["surplus"]


def test_pitchers_are_measured_but_not_scaled():
    pit = {i: {y: (170.0 if y < 2034 else 120.0, 32, 32) for y in range(2029, 2035)} for i in range(30)}
    out = uf.usage_factor(_db(_hitters(35, 540.0), pit), 2035)
    assert out["SP"]["raw"] is not None and out["SP"]["raw"] < 1.0 and out["SP"]["u"] == 1.0
    assert out["SP"]["shrunk"] < 1.0


def test_the_arbitration_fit_prices_a_hitter_on_usage_scaled_peak_war():
    from statsplusplus.models.arb import ArbFit
    f = ArbFit(0.64, 0.41, 0.41, 100, 0.7, 1.1, 1.1)
    kw = dict(fv_continuous=0.0, age=27, level="MLB", composite=55, ceiling=55, career_pa=2000, dpw=8_000_000, min_sal=700_000,
              years_control=2, pre_arb_years=0, point_war=2.0, neutralize_prospect_risk=True, arb_fit=f)
    r = compute_player_value(bucket="SS", weights=_weights(h=0.9), **kw)
    assert [x["salary"] for x in r["breakdown"]] == [f.salary(1.8, y, 700_000) for y in (1, 2)]
