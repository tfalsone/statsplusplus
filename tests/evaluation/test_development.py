"""Pure development-rate pieces on synthetic observations."""
from __future__ import annotations

import random

import pytest

from statsplusplus.evaluation.development import (
    bootstrap_ranges, effective_closure, estimate_noise, gap_band, noise_adjusted_growth,
    quantile, rates_by_age, reversal_table, shrink_spread, with_ranges, closure_table,
)
from statsplusplus.models.development import DevObs, MeasureSpec, NoiseModel


def _obs(n: int, age: int = 20, gap: float = 0.05, grow: float = 0.01, cut: float = -0.005,
         years: float = 1.0, pid0: int = 0) -> list[DevObs]:
    return [DevObs(pid0 + i, age, gap, grow, cut, years, 0) for i in range(n)]


def test_quantile_lower_index() -> None:
    v = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert quantile(v, 0.0) == 1.0 and quantile(v, 0.5) == 3.0 and quantile(v, 1.0) == 5.0
    assert quantile(v, 0.9) == 4.0     # int(0.9 * 4) = 3


def test_gap_band_open_last_band() -> None:
    assert [gap_band(g, (0.025, 0.05)) for g in (0.01, 0.025, 0.04, 0.05, 0.2)] == [0, 1, 1, 2, 2]


class TestEffectiveClosure:
    def test_growth_only_chain(self) -> None:
        g = {17: 0.5, 18: 0.5}
        assert effective_closure(g, {}, 17, 18, cuts=False) == pytest.approx(0.75)

    def test_cut_shrinks_the_remaining_gap(self) -> None:
        g, r = {17: 0.5, 18: 0.5}, {17: -0.2}
        # year 1: closes .5, gap -> 1 - .5 - .2 = .3; year 2: closes .5 * .3
        assert effective_closure(g, r, 17, 18, cuts=True) == pytest.approx(0.65)

    def test_raise_does_not_grow_the_gap(self) -> None:
        assert effective_closure({17: 0.5}, {17: +0.3}, 17, 17, cuts=True) == pytest.approx(0.5)

    def test_negative_growth_counts_as_zero_and_missing_ages_are_skipped(self) -> None:
        assert effective_closure({17: -0.1, 19: 0.2}, {}, 17, 19, cuts=False) == pytest.approx(0.2)

    def test_stops_at_last_age(self) -> None:
        g = {a: 0.1 for a in range(17, 30)}
        assert effective_closure(g, {}, 20, 21, cuts=False) == pytest.approx(0.1 + 0.09)

    def test_never_exceeds_one_and_monotone_in_start_age(self) -> None:
        g = {a: 0.4 for a in range(17, 27)}
        vals = [effective_closure(g, {}, s, 26, cuts=False) for s in range(17, 27)]
        assert all(0 <= v <= 1 for v in vals)
        assert vals == sorted(vals, reverse=True)


class TestRatesByAge:
    def test_means_and_quantiles_of_identical_players(self) -> None:
        r = rates_by_age(_obs(100), MeasureSpec())[20]
        assert r.n_obs == 100 and r.n_players == 100
        assert r.growth == pytest.approx(0.2) and r.revision == pytest.approx(-0.1)
        assert all(v == pytest.approx(0.2) for v in r.growth_q.values())
        assert r.no_prog == 0 and r.cut25 == 0 and r.raise25 == 0

    def test_years_annualize(self) -> None:
        r = rates_by_age(_obs(100, grow=0.02, cut=-0.01, years=2.0), MeasureSpec())[20]
        assert r.growth == pytest.approx(0.2) and r.revision == pytest.approx(-0.1)

    def test_min_n_skips_thin_ages(self) -> None:
        assert 20 not in rates_by_age(_obs(19), MeasureSpec(min_n=20))

    def test_trims_top_gainers_from_means_but_not_quantiles(self) -> None:
        obs = _obs(99) + [DevObs(999, 20, 0.05, 0.05, -0.005, 1.0, 0)]   # one jump to the ceiling (share 1.0)
        trimmed = rates_by_age(obs, MeasureSpec())[20]
        assert trimmed.n_trimmed == 1 and trimmed.growth == pytest.approx(0.2)
        assert trimmed.growth_q["p95"] == pytest.approx(0.2) and max(trimmed.growth_q.values()) < 1.0
        untrimmed = rates_by_age(obs, MeasureSpec(trim_top=0.0))[20]
        assert untrimmed.n_trimmed == 0 and untrimmed.growth > 0.2

    def test_age_window_and_released_count(self) -> None:
        obs = _obs(30, age=16) + _obs(30, age=27) + [
            DevObs(i, 20, 0.05, 0.0, 0.0, 1.0, 0, released=True) for i in range(500, 530)]
        r = rates_by_age(obs, MeasureSpec())
        assert list(r) == [20] and r[20].n_released == 30

    def test_big_cut_and_raise_shares(self) -> None:
        obs = [DevObs(i, 20, 0.04, 0.0, -0.02, 1.0, 0) for i in range(10)] + \
              [DevObs(100 + i, 20, 0.04, 0.0, 0.02, 1.0, 0) for i in range(5)] + _obs(5, gap=0.04, cut=0.0, pid0=200)
        r = rates_by_age(obs, MeasureSpec())[20]
        assert r.cut25 == pytest.approx(0.5) and r.raise25 == pytest.approx(0.25)

    def test_joint_pairing_by_growth_bin(self) -> None:
        stall = [DevObs(i, 20, 0.05, 0.0, -0.025, 1.0, 0) for i in range(10)]       # share 0, revision -.5
        fast = [DevObs(100 + i, 20, 0.05, 0.02, 0.0, 1.0, 0) for i in range(10)]    # share .4, revision 0
        j = {b.label: b for b in rates_by_age(stall + fast, MeasureSpec())[20].joint}
        assert j["stall"].share_of_obs == pytest.approx(0.5) and j["stall"].mean_revision == pytest.approx(-0.5)
        assert j["fast"].mean_revision == pytest.approx(0.0) and j["slow"].share_of_obs == 0

    def test_legacy_spec_is_the_research_method(self) -> None:
        s = MeasureSpec.legacy()
        assert (s.frame, s.keep_released, s.noise, s.trim_top, s.max_age, s.annualize_quantiles) == \
               (False, False, False, 0.0, 25, False)


class TestNoise:
    def test_band_means_and_pooled_fallback(self) -> None:
        rows = [(0.03, 0.0003, -0.0003)] * 200 + [(0.08, 0.0016, 0.0)] * 5     # band 2 too thin
        m = estimate_noise(rows, (0.025, 0.05), ["a -> b"], min_n=100)
        assert m.growth_share[1] == pytest.approx(0.01)
        assert m.revision_share[1] == pytest.approx(-0.01)
        pooled = (200 * 0.0003 + 5 * 0.0016) / (200 * 0.03 + 5 * 0.08)
        assert m.growth_share[0] == pytest.approx(pooled) and m.growth_share[2] == pytest.approx(pooled)
        assert m.n_per_band == (0, 200, 5) and m.pairs == ("a -> b",)

    def test_adjusts_growth_by_band_share_of_gap(self) -> None:
        m = NoiseModel((0.025, 0.05), (0.0, 0.01, 0.02), (0, 0, 0), (1, 1, 1), 0.0, 0.0, ())
        assert noise_adjusted_growth(0.01, 0.03, m) == pytest.approx(0.01 - 0.01 * 0.03)
        assert noise_adjusted_growth(0.01, 0.01, m) == 0.01
        assert noise_adjusted_growth(0.01, 0.1, NoiseModel.none()) == 0.01

    def test_empty_rows(self) -> None:
        assert estimate_noise([], (0.025,)).growth_share == ()

    def test_shrink_spread_removes_noise_variance(self) -> None:
        q = {"p10": -1.0, "p50": 0.0, "p90": 1.0}
        out = shrink_spread(q, observed_sd=1.0, noise_sd=0.6)
        assert out["p50"] == 0.0 and out["p90"] == pytest.approx(0.8) and out["p10"] == pytest.approx(-0.8)
        assert shrink_spread(q, 1.0, 1.5) == {"p10": 0.0, "p50": 0.0, "p90": 0.0}    # all noise
        assert shrink_spread(q, 1.0, 0.0) == q

    def test_rates_report_the_noise_floor(self) -> None:
        rng = random.Random(1)
        obs = [DevObs(i, 20, 0.05, rng.gauss(0.01, 0.01), 0.0, 1.0, 0) for i in range(400)]
        noise = NoiseModel((), (), (), (), 0.1, 0.0, ())
        r = rates_by_age(obs, MeasureSpec(), noise)[20]
        spread = r.growth_q["p90"] - r.growth_q["p10"]
        assert (r.growth_q_floor["p90"] - r.growth_q_floor["p10"]) < spread


class TestBootstrap:
    def _population(self) -> list[DevObs]:
        rng = random.Random(7)
        return [DevObs(i, 18 + i % 4, 0.05, rng.gauss(0.006, 0.01), rng.gauss(-0.004, 0.005), 1.0, 0)
                for i in range(1200)]

    def test_deterministic_and_brackets_the_point_estimate(self) -> None:
        obs, spec = self._population(), MeasureSpec(trim_top=0.0)
        a = bootstrap_ranges(obs, spec, 60, seed=3)
        assert a == bootstrap_ranges(obs, spec, 60, seed=3)
        rates = rates_by_age(obs, spec)
        for age, r in rates.items():
            lo, hi = a.growth[age]
            assert lo <= r.growth <= hi and lo < hi
        closure = closure_table(rates, spec.closure_last_age)
        ages, rows = with_ranges(rates, closure, a)
        assert all(x.growth_lo is not None and x.growth_hi is not None for x in ages.values())
        assert all(c.with_cuts_lo is not None and c.with_cuts_lo <= c.with_cuts_hi for c in rows)   # type: ignore[operator]

    def test_range_narrows_with_more_players(self) -> None:
        rng = random.Random(11)
        def width(n: int) -> float:
            obs = [DevObs(i, 20, 0.05, rng.gauss(0.01, 0.01), 0.0, 1.0, 0) for i in range(n)]
            lo, hi = bootstrap_ranges(obs, MeasureSpec(trim_top=0.0), 80, seed=1).growth[20]
            return hi - lo
        assert width(1500) < width(150)

    def test_resamples_players_not_observations(self) -> None:
        # one player seen in many cycles: the range must reflect one player's uncertainty
        obs = [DevObs(1, 20, 0.05, 0.01 if i % 2 else 0.0, 0.0, 1.0, i) for i in range(40)] + \
              [DevObs(2, 20, 0.05, 0.01, 0.0, 1.0, i) for i in range(40)]
        lo, hi = bootstrap_ranges(obs, MeasureSpec(trim_top=0.0), 100, seed=2).growth[20]
        assert hi - lo > 0.05      # resampling two players gives all-A, all-B or mixed, far from a tight range


def test_reversal_bands() -> None:
    # (gap, w1 potential change, w2 potential change, w2 growth, w2 years)
    rows = [(0.04, -0.02, -0.01, 0.0, 1.0)] * 3 + [(0.04, 0.0, -0.004, 0.004, 1.0)] * 6 + [(0.04, 0.02, -0.02, 0.0, 1.0)] * 2
    table, base = reversal_table(rows)
    by = {r.band: r for r in table}
    assert by["cut >= 25%"].n == 3 and by["flat"].n == 6 and by["raised >= 10%"].n == 2
    assert by["cut >= 25%"].window1_revision == pytest.approx(-0.5)
    assert by["flat"].window2_revision == pytest.approx(-0.1) and by["flat"].window2_growth == pytest.approx(0.1)
    assert base == pytest.approx((3 * -0.01 + 6 * -0.004 + 2 * -0.02) / (11 * 0.04))
