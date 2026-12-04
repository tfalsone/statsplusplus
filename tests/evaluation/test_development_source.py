"""One development source (Phase 3): closure, progress and the end of development from the league rates."""
from __future__ import annotations

import pytest

from statsplusplus.evaluation.development import (
    closure_at, closure_between, closure_by_age, development_ages, development_closure, development_end_age,
    effective_closure,
)
from statsplusplus.models.development import PooledAge

Q = {k: 0.0 for k in ("p05", "p10", "p25", "p50", "p75", "p90", "p95")}


def _ages(growth: dict[int, float], revision: float = 0.0) -> dict[int, PooledAge]:
    return {a: PooledAge(a, g, revision, dict(Q), dict(Q), 1, 100, 100) for a, g in growth.items()}


def test_closure_by_age_chains_the_rates_to_the_last_age() -> None:
    ages = _ages({24: 0.5, 25: 0.5, 26: 0.0})
    t = closure_by_age(ages)
    assert t[24] == pytest.approx(0.75) and t[25] == pytest.approx(0.5) and t[26] == 0.0


def test_a_potential_cut_lowers_closure() -> None:
    assert closure_by_age(_ages({24: 0.5, 25: 0.5}, -0.2))[24] < closure_by_age(_ages({24: 0.5, 25: 0.5}))[24]


def test_closure_at_interpolates_and_is_zero_after_development() -> None:
    t = {20: 0.4, 21: 0.3, 22: 0.2}
    assert closure_at(t, 19) == 0.4 and closure_at(t, 20.5) == pytest.approx(0.35)
    assert closure_at(t, 22.5) == pytest.approx(0.1) and closure_at(t, 23) == 0.0 and closure_at(t, 30) == 0.0
    assert closure_at({}, 20) == 0.0


def test_closure_between_is_the_share_closed_before_the_target_age() -> None:
    ages = _ages({20: 0.2, 21: 0.2, 22: 0.2, 23: 0.0})
    assert closure_between(ages, 20, 20) == 0.0 and closure_between(ages, 20, 19) == 0.0
    assert closure_between(ages, 20, 21) == pytest.approx(0.2)
    assert closure_between(ages, 20, 22) == pytest.approx(1 - 0.8 * 0.8)
    assert closure_between(ages, 20, 21.5) == pytest.approx(0.2 + 0.5 * (closure_between(ages, 20, 22) - 0.2))
    # to the last age equals the chained closure
    g = {a: r.growth for a, r in ages.items()}
    assert closure_between(ages, 20, 24) == pytest.approx(effective_closure(g, {}, 20, 23, False))


def test_development_end_age() -> None:
    assert development_end_age(_ages({22: 0.15, 23: 0.1, 24: 0.05, 25: -0.01, 26: -0.03})) == 25
    assert development_end_age(_ages({24: 0.1, 25: 0.1, 26: 0.1})) == 27                 # still growing at 26
    assert development_end_age(_ages({24: 0.1, 25: 0.0, 26: 0.1})) == 27                 # a later rise resets it
    assert development_end_age(_ages({24: 0.0, 25: 0.0, 26: 0.0})) == 24


def test_the_prior_gives_documented_hitter_and_pitcher_end_ages() -> None:
    hit, pit = development_ages(None, "hitter"), development_ages(None, "pitcher")
    assert development_end_age(hit) == 25
    assert development_end_age(pit) >= 26
    assert closure_at(development_closure(None, "hitter"), 17) > closure_at(development_closure(None, "hitter"), 23) > 0.0


# --- player projection and the depth chart read the same rates ---------------------------------

def test_project_ratings_moves_by_the_share_the_rates_close() -> None:
    from statsplusplus.projections import project_ratings
    r = {"cntct": 40, "pot_cntct": 60, "gap": 40, "pot_gap": 60, "pow": 40, "pot_pow": 60, "eye": 40, "pot_eye": 60}
    rates = _ages({20: 0.25, 21: 0.25, 22: 0.0})
    out = project_ratings(r, 2, 20, "CF", rates)
    assert out["cntct"] == pytest.approx(40 + 20 * (1 - 0.75 * 0.75))
    assert project_ratings(r, 0, 20, "CF", rates)["cntct"] == 40                 # no years ahead: unchanged
    assert project_ratings(r, 3, 22, "CF", rates)["cntct"] == 40                 # development is over for this league
    slow = project_ratings(r, 2, 20, "CF", _ages({20: 0.05, 21: 0.05}))["cntct"]
    assert slow < out["cntct"]


def test_project_ratings_defaults_to_the_prior_by_player_type() -> None:
    from statsplusplus.projections import project_ratings
    r = {"cntct": 40, "pot_cntct": 60, "stf": 40, "pot_stf": 60}
    assert 40 < project_ratings(r, 2, 19, "CF")["cntct"] < 60
    assert 40 < project_ratings(r, 2, 19, "SP")["stf"] < 60


def _cpv(**kw: object) -> dict:
    from statsplusplus.evaluation.player_value import compute_player_value
    base = dict(fv_continuous=50.0, bucket="CF", age=22, level="MLB", composite=50, ceiling=64, career_pa=300,
                stat_war=2.0, years_control=5, salaries=[840000] * 5, dpw=7_000_000, min_sal=840_000)
    return compute_player_value(**{**base, **kw})    # type: ignore[arg-type]


def test_player_value_growth_follows_the_league_rates() -> None:
    fast = _cpv(development_rates=_ages({a: 0.4 for a in range(17, 26)}))
    none = _cpv(development_rates=_ages({a: 0.0 for a in range(17, 26)}))
    assert fast["surplus"] > none["surplus"]
    assert fast["total_war"] > none["total_war"] if "total_war" in fast else True


def test_player_value_stops_developing_at_the_leagues_end_of_development() -> None:
    early = _ages({22: 0.3, 23: 0.0, 24: 0.0, 25: 0.0, 26: 0.0})     # ends at 23
    late = _ages({a: 0.3 for a in range(22, 27)})                      # still growing at 26
    assert development_end_age(early) == 23 and development_end_age(late) == 27
    old = dict(age=24, composite=50, ceiling=64)
    assert _cpv(development_rates=late, **old)["surplus"] > _cpv(development_rates=early, **old)["surplus"]
