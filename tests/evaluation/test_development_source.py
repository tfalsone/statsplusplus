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
