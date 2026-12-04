"""Common prior, per-league blend, regime and coverage checks (Phase 2): pure pieces on synthetic seasons."""
from __future__ import annotations

import math
from dataclasses import asdict

import pytest

from statsplusplus.evaluation.constants import (
    DEVELOPMENT_AGE_BANDS, DEVELOPMENT_BLEND_S0, DEVELOPMENT_BREAK_SDS, DEVELOPMENT_MIN_PLAYERS, DEVELOPMENT_PRIOR,
    EXPERIMENTAL_DEVELOPMENT_KEYS,
)
from statsplusplus.evaluation.development import (
    COVERAGE_TIE, between_season_spread, blend_league, interval_miss, league_rates, pool_seasons, prior_from_constant,
    quantile_coverage, resolve_regime, season_break_flags, settings_warnings,
)
from statsplusplus.models.development import (
    AgeSpread, CycleInfo, DevObs, MeasureSpec, PooledAge, SeasonAgeRates, SeasonRates, TypeRates,
)

Q = ("p05", "p10", "p25", "p50", "p75", "p90", "p95")


def _q(center: float) -> dict[str, float]:
    return {k: center + i * 0.01 for i, k in enumerate(Q)}


def _s(age: int, growth: float, revision: float = -0.05, n_players: int = 100, n_obs: int | None = None) -> SeasonAgeRates:
    return SeasonAgeRates(age, n_obs or n_players, n_players, growth, revision, _q(growth), _q(revision))


def _season(growth: float, ages: range = range(17, 27), **kw: float | int) -> dict[int, SeasonAgeRates]:
    return {a: _s(a, growth, **kw) for a in ages}    # type: ignore[arg-type]


def _prior(growth: float = 0.10, ages: range = range(17, 27)) -> dict[int, PooledAge]:
    return pool_seasons([_season(growth, ages)])


class TestPoolSeasons:
    def test_every_season_counts_once_whatever_its_size(self) -> None:
        big, small = {20: _s(20, 0.30, n_players=5000)}, {20: _s(20, 0.10, n_players=50)}
        pooled = pool_seasons([big, small])[20]
        assert pooled.growth == pytest.approx(0.20)             # not weighted toward the 5000
        assert pooled.n_seasons == 2 and pooled.n_players == 5050

    def test_quantiles_are_the_equal_weight_mean(self) -> None:
        pooled = pool_seasons([{20: _s(20, 0.30)}, {20: _s(20, 0.10)}])[20]
        assert pooled.growth_q["p50"] == pytest.approx(0.20 + 3 * 0.01)

    def test_an_age_missing_from_a_season_is_skipped_for_that_season(self) -> None:
        pooled = pool_seasons([{20: _s(20, 0.30), 21: _s(21, 0.5)}, {20: _s(20, 0.10)}])
        assert pooled[20].n_seasons == 2 and pooled[21].n_seasons == 1 and pooled[21].growth == 0.5


class TestBetweenSeasonSpread:
    def test_two_seasons_give_one_degree_of_freedom(self) -> None:
        a, b = _season(0.10, range(17, 20)), _season(0.14, range(17, 20))
        sp = {s.band: s for s in between_season_spread([[a, b]], [(17, 19)])}["17-19"]
        assert sp.dof == 3 and sp.growth_sd == pytest.approx(0.04 / math.sqrt(2))

    def test_a_league_with_one_season_contributes_nothing(self) -> None:
        sp = between_season_spread([[_season(0.10)]], DEVELOPMENT_AGE_BANDS)
        assert all(s.dof == 0 and s.growth_sd == 0.0 and s.revision_sd == 0.0 for s in sp)

    def test_pools_over_leagues_and_ages(self) -> None:
        l1 = [_season(0.10, range(17, 20)), _season(0.12, range(17, 20))]
        l2 = [_season(0.20, range(17, 20)), _season(0.26, range(17, 20)), _season(0.20, range(17, 20))]
        sp = between_season_spread([l1, l2, [_season(0.5)]], [(17, 19)])[0]
        ss = 3 * (2 * 0.01 ** 2) + 3 * (0.02 ** 2 * 2 + 0.04 ** 2)   # l1: 3 ages x 2 devs of .01; l2: mean .22
        assert sp.dof == 3 * 1 + 3 * 2
        assert sp.growth_sd == pytest.approx(math.sqrt(ss / sp.dof))


class TestBlend:
    @pytest.mark.parametrize("n_seasons, w", [(0, 0.0), (1, 1 / 3), (2, 0.5), (4, 2 / 3)])
    def test_weight_is_s_over_s_plus_s0(self, n_seasons: int, w: float) -> None:
        ages, got = blend_league(_prior(0.10), [_season(0.20)] * n_seasons, DEVELOPMENT_BLEND_S0, DEVELOPMENT_MIN_PLAYERS)
        assert got == pytest.approx(w)
        assert ages[20].growth == pytest.approx(w * 0.20 + (1 - w) * 0.10)
        assert ages[20].growth_q["p50"] == pytest.approx(w * (0.20 + 0.03) + (1 - w) * (0.10 + 0.03))
        assert ages[20].source == ("blend" if n_seasons else "prior")

    def test_an_age_below_the_minimum_sample_keeps_the_prior(self) -> None:
        own = {**_season(0.30), 22: _s(22, 0.30, n_players=DEVELOPMENT_MIN_PLAYERS - 1)}
        ages, _ = blend_league(_prior(0.10), [own], DEVELOPMENT_BLEND_S0, DEVELOPMENT_MIN_PLAYERS)
        assert ages[22].source == "prior" and ages[22].growth == pytest.approx(0.10) and ages[22].w == 0.0
        assert ages[21].source == "blend"

    def test_minimum_sample_counts_players_across_seasons(self) -> None:
        half = DEVELOPMENT_MIN_PLAYERS // 2
        own = [_season(0.30, n_players=half), _season(0.30, n_players=half)]
        ages, _ = blend_league(_prior(0.10), own, DEVELOPMENT_BLEND_S0, DEVELOPMENT_MIN_PLAYERS)
        assert ages[20].source == "blend"

    def test_an_age_only_the_league_has_uses_its_own_rates(self) -> None:
        ages, _ = blend_league(_prior(0.10, range(17, 26)), [_season(0.30)], DEVELOPMENT_BLEND_S0, DEVELOPMENT_MIN_PLAYERS)
        assert ages[26].growth == pytest.approx(0.30)


class TestSeasonBreakFlags:
    SPREAD = (AgeSpread("17-19", 0.01, 0.01, 3), AgeSpread("20-22", 0.0, 0.0, 0))

    def test_flags_a_newest_season_far_from_the_earlier_ones(self) -> None:
        league = [(1954, _season(0.10)), (1955, _season(0.10)), (1956, _season(0.20))]
        flags = season_break_flags(league, _prior(0.10), self.SPREAD, 2.0)
        assert len(flags) == 1 and "season 1956" in flags[0] and "17-19" in flags[0] and "earlier seasons" in flags[0]

    def test_only_the_newest_season_is_judged(self) -> None:
        league = [(1954, _season(0.10)), (1955, _season(0.30)), (1956, _season(0.20))]   # 1955 is out; 1956 sits at the earlier mean
        assert season_break_flags(league, _prior(0.10), self.SPREAD, 2.0) == ()

    def test_a_season_within_the_spread_is_not_flagged(self) -> None:
        league = [(1954, _season(0.10)), (1955, _season(0.11))]
        assert season_break_flags(league, _prior(0.10), self.SPREAD, 2.0) == ()

    def test_a_single_season_is_compared_with_the_prior(self) -> None:
        flags = season_break_flags([(2034, _season(0.20))], _prior(0.10), self.SPREAD, 2.0)
        assert len(flags) == 1 and "the prior" in flags[0]

    def test_a_band_without_a_spread_estimate_is_not_judged(self) -> None:
        # 20-22 has dof 0: a huge difference is not flagged
        assert not any("20-22" in f for f in season_break_flags([(1, _season(0.9))], _prior(0.10), self.SPREAD, 2.0))


def _type_json(seasons: list[tuple[int, dict[int, SeasonAgeRates]]], status: str = "learned", reason: str = "",
               cycles: tuple[tuple[str, str], ...] = ()) -> dict:
    infos = tuple(CycleInfo(a, b, 1.0, {}, 0.0, 0.0, 0, 0, 0) for a, b in cycles)
    t = TypeRates("bat_woba", 0.01, 1.0, status, reason, "quiet_period", infos, (), (), None, {}, (), (), 0.0, 0,   # type: ignore[arg-type]
                  seasons=tuple(SeasonRates(y, (("a", "b"),), 1, ages) for y, ages in seasons))
    d = asdict(t)
    d.pop("noise")
    return d


SRC_CYCLE = ("2033-10-04", "2034-10-07")


def _prior_const(growth: float = 0.10, loo_growth: float = 0.30) -> dict:
    def ages(g: float) -> dict:
        return {a: {"growth": g, "revision": -0.05, "growth_q": _q(g), "revision_q": _q(-0.05),
                    "n_seasons": 3, "n_obs": 1000, "n_players": 900} for a in range(17, 27)}
    spread = {"17-19": {"growth_sd": 0.01, "revision_sd": 0.01, "dof": 3}}
    loo = {"SRC": {"hitters": {"ages": ages(loo_growth)}, "pitchers": {"ages": ages(loo_growth)}}}
    return {"version": 7, "source_settings": None, "hitters": {"ages": ages(growth), "spread": spread},
            "pitchers": {"ages": ages(growth), "spread": spread}, "leave_one_out": loo,
            "sources": [{"league": "SRC", "cycles": {2034: [" -> ".join(SRC_CYCLE)]}}]}


def _rates(raw: dict | None, kind: str = "hitter", prior: dict | None = None):
    return league_rates(raw, kind, prior or _prior_const(), s0=2.0, min_players=40, break_sds=2.0)


class TestLeagueRates:
    def test_no_file_runs_on_the_prior(self) -> None:
        r = _rates(None)
        assert r.status == "prior_only" and r.seasons == 0 and r.w == 0.0 and r.prior_version == 7
        assert r.ages[20].growth == pytest.approx(0.10) and "no development_rates.json" in r.notes[0]

    def test_a_league_with_no_usable_cycle_says_why(self) -> None:
        raw = {"hitters": _type_json([], "no_usable_cycle", "all 2 cycles are unusable: 2 contain an engine switch")}
        r = _rates(raw)
        assert r.status == "prior_only" and "engine switch" in r.notes[0]

    def test_a_learned_league_blends_and_counts_seasons_not_cycles(self) -> None:
        raw = {"hitters": _type_json([(2034, _season(0.40))])}      # one season (however many cycles it held)
        r = _rates(raw)
        assert r.status == "blended" and r.seasons == 1 and r.w == pytest.approx(1 / 3)
        assert r.ages[20].growth == pytest.approx(0.10 + (0.40 - 0.10) / 3)

    def test_json_round_trip_gives_the_same_rates(self) -> None:
        import json
        raw = json.loads(json.dumps({"hitters": _type_json([(1, _season(0.2)), (2, _season(0.3))])}))   # int keys become strings
        r = _rates(raw)
        assert r.seasons == 2 and r.w == pytest.approx(0.5) and r.ages[20].growth == pytest.approx(0.5 * 0.25 + 0.5 * 0.10)

    def test_a_new_prior_applies_without_a_new_measurement(self) -> None:
        raw = {"hitters": _type_json([(2034, _season(0.40))])}
        assert _rates(raw, prior=_prior_const(0.10)).ages[20].growth != _rates(raw, prior=_prior_const(0.20)).ages[20].growth

    def test_a_source_league_blends_against_the_prior_built_without_its_own_seasons(self) -> None:
        raw = {"hitters": _type_json([(2034, _season(0.50))], cycles=(SRC_CYCLE, ("2034-10-07", "2035-10-01")))}
        r = _rates(raw)
        assert r.notes and "(SRC)" in r.notes[0]
        assert r.ages[20].growth == pytest.approx(0.30 + (0.50 - 0.30) / 3)       # LOO prior .30, not the full .10
        full = league_rates(raw, "hitter", _prior_const(), s0=2.0, min_players=40, break_sds=2.0,
                                                      leave_one_out=False)
        assert full.ages[20].growth == pytest.approx(0.10 + (0.50 - 0.10) / 3) and not full.notes

    def test_a_league_that_is_not_a_source_uses_the_full_prior(self) -> None:
        raw = {"hitters": _type_json([(2034, _season(0.50))], cycles=(("2040-01-01", "2041-01-01"),))}
        r = _rates(raw)
        assert not r.notes and r.ages[20].growth == pytest.approx(0.10 + (0.50 - 0.10) / 3)

    def test_a_source_league_with_later_seasons_still_matches(self) -> None:
        raw = {"hitters": _type_json([(2034, _season(0.50)), (2035, _season(0.50))], cycles=(SRC_CYCLE, ("2034-10-07", "2035-10-01")))}
        assert "(SRC)" in _rates(raw).notes[0] and _rates(raw).w == pytest.approx(0.5)

    def test_a_league_with_no_usable_cycle_uses_the_full_prior(self) -> None:
        r = _rates({"hitters": _type_json([], "no_usable_cycle", "x")})
        assert r.ages[20].growth == pytest.approx(0.10)

    def test_pitchers_read_their_own_block(self) -> None:
        raw = {"hitters": _type_json([(2034, _season(0.40))])}
        assert _rates(raw, "pitcher").status == "prior_only"


class TestRegime:
    A = {"aging_speed": "Fast"}
    B = {"aging_speed": "Slow"}

    def test_first_run_has_no_restart(self) -> None:
        assert resolve_regime(None, {}, "2035-01-01") == resolve_regime(None, {}, "2036-01-01")
        r = resolve_regime(None, self.A, "2035-01-01")
        assert r.settings == self.A and r.since is None

    def test_first_entry_of_settings_is_an_annotation_not_a_restart(self) -> None:
        assert resolve_regime({"settings": {}, "since": None}, self.A, "2035-01-01").since is None

    def test_clearing_settings_keeps_the_history(self) -> None:
        r = resolve_regime({"settings": self.A, "since": "2034-01-01"}, {}, "2035-01-01")
        assert r.settings == {} and r.since == "2034-01-01"

    def test_unchanged_settings_keep_since(self) -> None:
        assert resolve_regime({"settings": self.A, "since": "2034-01-01"}, dict(self.A), "2035-01-01").since == "2034-01-01"

    def test_a_change_between_two_filled_sets_restarts_at_the_game_date(self) -> None:
        assert resolve_regime({"settings": self.A, "since": None}, self.B, "2035-01-01").since == "2035-01-01"

    def test_blank_values_are_dropped(self) -> None:
        assert resolve_regime(None, {"aging_speed": "", "x": None, "y": 1}, "d").settings == {"y": 1}

    def test_warnings_state_that_the_source_settings_are_unknown(self) -> None:
        assert settings_warnings({}, None) == ()
        (w,) = settings_warnings(self.A, None)
        assert "unknown" in w and "regime markers" in w

    def test_warnings_flag_a_divergence_from_known_source_settings(self) -> None:
        (w,) = settings_warnings(self.B, self.A)
        assert "aging_speed" in w and "not adjusted" in w
        assert settings_warnings(self.A, self.A) == ()


class TestCoverage:
    def _rates(self, **kw: float) -> dict[int, PooledAge]:
        return pool_seasons([{a: _s(a, 0.0, 0.0) for a in range(17, 27)}])

    def test_interval_miss(self) -> None:
        assert interval_miss(0.4, 0.6, 0.5) == 0.0
        assert interval_miss(0.1, 0.2, 0.5) == pytest.approx(0.3)
        assert interval_miss(0.7, 0.8, 0.5) == pytest.approx(0.2)

    def test_realized_shares_inside_the_prediction_cover_nominal(self) -> None:
        # predicted growth quantiles 0.0..0.06 (p05..p95); realized shares spread uniformly across that range
        rates = {20: _prior(0.0)[20]}
        obs = [DevObs(i, 20, 1.0, 0.0 + 0.0006 * i, 0.0, 1.0, 0) for i in range(100)]    # 0.000 .. 0.0594
        cov = quantile_coverage(obs, rates, [(20, 20)], MeasureSpec())["20-20"]
        lo, hi = cov["growth_p50"]
        assert lo <= 0.5 <= hi and cov["n"] == 100

    def test_ties_produce_a_range_not_a_point(self) -> None:
        # every realized share sits within COVERAGE_TIE of the predicted quantile: lo 0, hi 1
        rates = {20: pool_seasons([{20: SeasonAgeRates(20, 10, 10, 0.0, 0.0, {k: 0.0 for k in Q}, {k: 0.0 for k in Q})}])[20]}
        obs = [DevObs(i, 20, 1.0, COVERAGE_TIE / 2, 0.0, 1.0, 0) for i in range(10)]
        lo, hi = quantile_coverage(obs, rates, [(20, 20)], MeasureSpec())["20-20"]["growth_p50"]
        assert (lo, hi) == (0.0, 1.0)

    def test_ages_without_a_prediction_are_skipped(self) -> None:
        obs = [DevObs(1, 30, 1.0, 0.1, 0.0, 1.0, 0)]
        assert quantile_coverage(obs, _prior(0.1), DEVELOPMENT_AGE_BANDS, MeasureSpec()) == {}

    def test_a_predicted_mean_above_the_realized_mean_shows_a_positive_diff(self) -> None:
        obs = [DevObs(i, 20, 1.0, 0.10, 0.0, 1.0, 0) for i in range(30)]
        cov = quantile_coverage(obs, {20: _prior(0.30)[20]}, [(20, 20)], MeasureSpec(min_n=1))["20-20"]
        assert cov["growth_mean_diff"] == pytest.approx(0.20)


class TestShippedPrior:
    def test_documented_and_complete(self) -> None:
        p = DEVELOPMENT_PRIOR
        assert p["version"] >= 1 and p["source_settings"] is None and "equal weight per season" in p["method"]
        assert [s["league"] for s in p["sources"]] == ["vMLB", "PPL"]
        assert set(p["leave_one_out"]) == {"vMLB", "PPL"}
        assert len(p["sources"][0]["seasons"]) == 1 and len(p["sources"][1]["seasons"]) == 2
        for kind in ("hitters", "pitchers"):
            ages, spread = prior_from_constant(p, kind)
            assert sorted(ages) == list(range(17, 27))
            assert [s.band for s in spread] == [f"{lo}-{hi}" for lo, hi in DEVELOPMENT_AGE_BANDS]
            assert all(a.n_seasons == 3 for a in ages.values())      # vMLB 1 + PPL 2
            for src, seasons in (("vMLB", 2), ("PPL", 1)):           # built without the source's own seasons
                loo, _ = prior_from_constant(p, kind, src)
                assert sorted(loo) == list(range(17, 27)) and all(a.n_seasons == seasons for a in loo.values())
            for a in ages.values():
                assert list(a.growth_q) == list(Q) and list(a.revision_q) == list(Q)
                assert list(a.growth_q.values()) == sorted(a.growth_q.values())
                assert list(a.revision_q.values()) == sorted(a.revision_q.values())

    def test_spread_has_an_estimate_in_every_band(self) -> None:
        for kind in ("hitters", "pitchers"):
            assert all(v["dof"] > 0 and v["growth_sd"] > 0 for v in DEVELOPMENT_PRIOR[kind]["spread"].values())

    def test_experimental_keys_are_the_three_documented_settings(self) -> None:
        assert set(EXPERIMENTAL_DEVELOPMENT_KEYS) == {
            "batter_development_speed", "pitcher_development_speed", "aging_speed", "talent_change_randomness"}
        assert DEVELOPMENT_BREAK_SDS > 0
