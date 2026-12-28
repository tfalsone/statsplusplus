"""Tests for the unified evaluation model.

Covers stat_confidence() and compute_player_value() with cases for:
- Pure prospects (0 MLB time)
- Crossover players (partial MLB time)
- Established veterans (full MLB career)
- Edge cases (spring training, tiny samples, two-way)
"""

import pytest
from unittest.mock import patch

from statsplusplus.evaluation.player_value import (
    stat_confidence,
    stat_war_weight,
    compute_player_value,
    _PA_FULL_CONFIDENCE,
    _IP_FULL_CONFIDENCE,
    _PA_MIN_SIGNAL,
    _IP_MIN_SIGNAL,
)
from statsplusplus.evaluation.constants import STAT_WAR_WEIGHT_CAP


# ---------------------------------------------------------------------------
# stat_confidence tests
# ---------------------------------------------------------------------------

class TestStatConfidence:
    """Test the stat_confidence ramp function."""

    def test_zero_pa_zero_ip(self):
        """No MLB time → 0 confidence."""
        assert stat_confidence(0, 0.0) == 0.0

    def test_below_minimum_threshold(self):
        """Below minimum signal threshold → 0 confidence."""
        assert stat_confidence(20, 0.0) == 0.0
        assert stat_confidence(0, 10.0) == 0.0
        assert stat_confidence(_PA_MIN_SIGNAL - 1, _IP_MIN_SIGNAL - 1) == 0.0

    def test_at_minimum_threshold(self):
        """At minimum threshold → small but nonzero confidence."""
        pa_conf = stat_confidence(_PA_MIN_SIGNAL, 0.0)
        assert 0.0 < pa_conf < 0.2
        ip_conf = stat_confidence(0, _IP_MIN_SIGNAL)
        assert 0.0 < ip_conf < 0.2

    def test_midpoint(self):
        """Half of full confidence PA → ~0.4 (power curve is concave)."""
        mid_pa = int(_PA_FULL_CONFIDENCE / 2)
        conf = stat_confidence(mid_pa, 0.0)
        assert 0.3 <= conf <= 0.55

    def test_full_confidence_pa(self):
        """At full confidence threshold → 1.0."""
        assert stat_confidence(int(_PA_FULL_CONFIDENCE), 0.0) == 1.0

    def test_full_confidence_ip(self):
        """At full IP confidence threshold → 1.0."""
        assert stat_confidence(0, _IP_FULL_CONFIDENCE) == 1.0

    def test_above_threshold_caps_at_one(self):
        """Above threshold still returns 1.0."""
        assert stat_confidence(800, 0.0) == 1.0
        assert stat_confidence(0, 300.0) == 1.0

    def test_pa_dominates_when_higher(self):
        """PA-based confidence used when it's higher than IP-based."""
        # 300 PA > 30 IP in terms of confidence
        conf = stat_confidence(300, 30.0)
        pa_only = stat_confidence(300, 0.0)
        assert conf == pa_only

    def test_ip_dominates_when_higher(self):
        """IP-based confidence used when it's higher than PA-based."""
        # 100 IP > 60 PA in terms of confidence
        conf = stat_confidence(60, 100.0)
        ip_only = stat_confidence(0, 100.0)
        assert conf == ip_only

    def test_monotonically_increasing(self):
        """Confidence never decreases as PA increases."""
        prev = 0.0
        for pa in range(0, 600, 25):
            curr = stat_confidence(pa, 0.0)
            assert curr >= prev
            prev = curr

    def test_two_way_player(self):
        """Two-way player gets max of PA and IP confidence."""
        # 200 PA and 80 IP — both meaningful
        conf = stat_confidence(200, 80.0)
        pa_only = stat_confidence(200, 0.0)
        ip_only = stat_confidence(0, 80.0)
        assert conf == max(pa_only, ip_only)


# ---------------------------------------------------------------------------
# stat_war_weight tests — the CAPPED stat-WAR blend weight (distinct from
# stat_confidence). Hold-out validated: tools beat the WAR sample at every
# sample size, so this weight is slow and never exceeds the cap (~0.30).
# ---------------------------------------------------------------------------

class TestStatWarWeight:
    def test_below_minimum_is_zero(self):
        assert stat_war_weight(20, 0.0) == 0.0
        assert stat_war_weight(0, 0.0) == 0.0

    def test_never_exceeds_cap(self):
        """Even an enormous sample tops out at the cap — the WAR sample must
        never dominate the tool projection."""
        for pa in (700, 1500, 3000, 10000):
            assert stat_war_weight(pa, 0.0) <= STAT_WAR_WEIGHT_CAP + 1e-9
        assert stat_war_weight(10000, 0.0) == STAT_WAR_WEIGHT_CAP

    def test_small_sample_is_small_weight(self):
        """The Jim Dunn case: ~330 PA earns only a modest weight (was 0.77
        under the old full-confidence blend; now ~0.12)."""
        w = stat_war_weight(333, 0.0)
        assert 0.08 < w < 0.18

    def test_monotonic_up_to_cap(self):
        prev = -1.0
        for pa in range(0, 1200, 50):
            w = stat_war_weight(pa, 0.0)
            assert w >= prev - 1e-12
            prev = w

    def test_much_lower_than_old_confidence_at_small_samples(self):
        """The whole point of the fix: the blend weight is far below the legacy
        stat_confidence at the problem sample sizes."""
        for pa in (250, 333, 400):
            assert stat_war_weight(pa, 0.0) < stat_confidence(pa, 0.0)

    def test_ip_side_tracks_pa_side(self):
        """The IP path ramps like the PA path, to the default cap."""
        assert stat_war_weight(0, 400.0) == STAT_WAR_WEIGHT_CAP
        assert 0.0 < stat_war_weight(0, 50.0) < STAT_WAR_WEIGHT_CAP

    def test_cap_override_sets_the_plateau(self):
        """A cap override (relievers) plateaus at that cap and scales the ramp by it at every sample size."""
        from statsplusplus.evaluation.constants import STAT_WAR_WEIGHT_CAP_RP
        assert stat_war_weight(0, 400.0, cap=STAT_WAR_WEIGHT_CAP_RP) == STAT_WAR_WEIGHT_CAP_RP
        for ip in (30, 80, 150, 400):
            assert stat_war_weight(0, ip, cap=STAT_WAR_WEIGHT_CAP_RP) == pytest.approx(
                stat_war_weight(0, ip) * STAT_WAR_WEIGHT_CAP_RP / STAT_WAR_WEIGHT_CAP)


# ---------------------------------------------------------------------------
# compute_player_value tests — pure prospect cases
# ---------------------------------------------------------------------------

class TestUnifiedSurplusPureProspect:
    """Players with 0 MLB time should produce prospect-like evaluations."""

    def _base_args(self, **overrides):
        """Default arguments for a typical FV 55 prospect."""
        args = dict(
            fv_continuous=55.0,
            bucket="SS",
            age=20,
            level="AA",
            composite=45,
            ceiling=62,
            career_pa=0,
            career_ip=0.0,
            stat_war=None,
            years_control=6,
            salaries=[840_000] * 6,
            dpw=7_000_000,
            min_sal=840_000,
        )
        args.update(overrides)
        return args

    def test_no_fv_established_uses_composite_war_only(self):
        """fv_continuous <= 0 with partial stat_confidence: no ladder-floor blend."""
        from statsplusplus.evaluation.surplus import peak_war_from_score
        args = self._base_args(fv_continuous=0.0, composite=52, ceiling=52,
                               age=29, level="MLB", career_pa=200)
        result = compute_player_value(**args)
        assert 0.0 < result["stat_confidence"] < 1.0
        assert result["tool_war"] == pytest.approx(peak_war_from_score(52, "SS", None))

    def test_zero_stat_confidence(self):
        """Pure prospect has stat_confidence = 0."""
        result = compute_player_value(**self._base_args())
        assert result["stat_confidence"] == 0.0

    def test_stat_war_is_none(self):
        """Pure prospect has no stat_war."""
        result = compute_player_value(**self._base_args())
        assert result["stat_war"] is None

    def test_peak_war_equals_tool_war(self):
        """With no stats, peak_war should equal tool_war."""
        result = compute_player_value(**self._base_args())
        assert result["peak_war"] == result["tool_war"]

    def test_positive_surplus(self):
        """FV 55 SS prospect should have significant positive surplus."""
        result = compute_player_value(**self._base_args())
        assert result["surplus"] > 10_000_000  # At least $10M

    def test_higher_fv_higher_surplus(self):
        """FV 60 should produce more surplus than FV 55."""
        result_55 = compute_player_value(**self._base_args(fv_continuous=55.0))
        result_60 = compute_player_value(**self._base_args(fv_continuous=60.0))
        assert result_60["surplus"] > result_55["surplus"]

    def test_younger_higher_surplus(self):
        """Younger prospect at same FV should have more surplus (more runway)."""
        result_20 = compute_player_value(**self._base_args(age=20))
        result_24 = compute_player_value(**self._base_args(age=24))
        assert result_20["surplus"] > result_24["surplus"]

    def test_six_year_breakdown(self):
        """Should produce a 6-year breakdown."""
        result = compute_player_value(**self._base_args())
        assert len(result["breakdown"]) == 6

    def test_dev_discount_applied(self):
        """Dev discount should be less than 1.0 for a prospect."""
        result = compute_player_value(**self._base_args())
        assert result["dev_discount"] < 1.0

    def test_certainty_mult_applied(self):
        """Certainty mult should be < 1.0 when composite << ceiling."""
        # Realization = 30/75 = 0.40 → 0.8 + 0.4*0.4 = 0.96 (below 1.0)
        result = compute_player_value(**self._base_args(composite=30, ceiling=75))
        assert result["certainty_mult"] < 1.0


# ---------------------------------------------------------------------------
# compute_player_value tests — established MLB cases
# ---------------------------------------------------------------------------

class TestUnifiedSurplusEstablishedMLB:
    """Players with 600+ PA should produce MLB-model-like evaluations."""

    def _base_args(self, **overrides):
        """Default arguments for an established 3-WAR hitter."""
        args = dict(
            fv_continuous=55.0,
            bucket="SS",
            age=27,
            level="MLB",
            composite=60,
            ceiling=62,
            career_pa=1500,
            career_ip=0.0,
            stat_war=3.0,
            years_control=3,
            salaries=[5_000_000, 8_000_000, 12_000_000],
            dpw=7_000_000,
            min_sal=840_000,
        )
        args.update(overrides)
        return args

    def test_high_stat_confidence(self):
        """Established player has stat_confidence = 1.0."""
        result = compute_player_value(**self._base_args())
        assert result["stat_confidence"] == 1.0

    def test_peak_war_blends_capped_toward_stat_war(self):
        """peak_war is the tool projection blended toward stat_war by the CAPPED
        stat-WAR weight (hitters top out at 0.30), NOT equal to stat_war. A noisy
        MLB WAR sample never dominates the tool projection — hold-out validated
        that tools predict next-season WAR better at every sample size. (This
        replaced the old peak_war==stat_war assertion when the full-confidence
        blend over-trusted small samples — the Jim Dunn fix, Session 108.)"""
        from statsplusplus.evaluation.player_value import stat_war_weight
        result = compute_player_value(**self._base_args())
        sw = stat_war_weight(1500, 0.0)           # capped weight for a deep sample
        assert sw == 0.30
        expected = (1 - sw) * result["tool_war"] + sw * result["stat_war"]
        assert abs(result["peak_war"] - expected) < 1e-6
        # Sits strictly between the two projections (tool_war 3.2 > stat_war 3.0).
        lo, hi = sorted((result["tool_war"], result["stat_war"]))
        assert lo <= result["peak_war"] <= hi

    def test_dev_discount_fully_faded(self):
        """Dev discount should be ~1.0 for established player."""
        result = compute_player_value(**self._base_args())
        assert result["dev_discount"] >= 0.99

    def test_certainty_mult_fully_faded(self):
        """Certainty mult should be ~1.0 for established player."""
        result = compute_player_value(**self._base_args())
        assert result["certainty_mult"] >= 0.99

    def test_surplus_reflects_contract_cost(self):
        """Higher salary should reduce surplus."""
        cheap = compute_player_value(**self._base_args(
            salaries=[1_000_000, 2_000_000, 3_000_000]))
        expensive = compute_player_value(**self._base_args(
            salaries=[15_000_000, 18_000_000, 20_000_000]))
        assert cheap["surplus"] > expensive["surplus"]

    def test_overpaid_player_low_surplus(self):
        """A genuinely low-ability player (weak tools AND weak stats) on $15M/yr
        should have near-zero surplus. Must drag down BOTH the tool projection
        (low composite/FV) and the stat sample — since the capped stat-WAR blend
        means one unlucky stat line alone no longer declares a strong-tools
        player a 1-WAR scrub (that was the old over-trust bug)."""
        result = compute_player_value(**self._base_args(
            fv_continuous=40.0, composite=42, ceiling=44,
            stat_war=1.0,
            salaries=[15_000_000, 15_000_000, 15_000_000]))
        assert result["surplus"] < 5_000_000

    def test_three_year_breakdown(self):
        """Should produce breakdown matching control length."""
        result = compute_player_value(**self._base_args())
        assert len(result["breakdown"]) == 3

    def test_pitcher_blend_capped_like_hitters(self):
        """Starting pitchers now use the SAME capped stat-WAR blend as hitters:
        a deep IP sample tops out at 0.30 weight, so peak_war stays tool-anchored
        (NOT equal to stat_war). stat_confidence still reaches 1.0 (fades prospect
        discounts) but no longer drives the WAR blend. (Session 108 pitcher pass.)"""
        from statsplusplus.evaluation.player_value import stat_war_weight
        from statsplusplus.evaluation.constants import STAT_WAR_WEIGHT_CAP
        result = compute_player_value(**self._base_args(
            bucket="SP", career_pa=0, career_ip=600.0, stat_war=3.0))
        assert result["stat_confidence"] == 1.0          # discounts fully faded
        sw = stat_war_weight(0, 600.0, cap=STAT_WAR_WEIGHT_CAP)
        assert sw == STAT_WAR_WEIGHT_CAP                  # deep sample -> cap
        expected = (1 - sw) * result["tool_war"] + sw * result["stat_war"]
        assert abs(result["peak_war"] - expected) < 1e-6

    def test_reliever_blend_uses_lower_cap(self):
        """Relievers have their own stat-WAR cap (0.35, set by the pitcher evaluation step 7 review hold-out). A
        good-tools RP with an unlucky IP sample still keeps most of his tool value."""
        from statsplusplus.evaluation.player_value import stat_war_weight
        from statsplusplus.evaluation.constants import STAT_WAR_WEIGHT_CAP_RP
        result = compute_player_value(**self._base_args(
            bucket="RP", career_pa=0, career_ip=300.0, stat_war=0.2))
        sw = stat_war_weight(0, 300.0, cap=STAT_WAR_WEIGHT_CAP_RP)
        assert sw == STAT_WAR_WEIGHT_CAP_RP              # plateaued at RP cap
        # peak_war leans heavily on tool_war, not the 0.2 stat sample.
        assert result["peak_war"] > 0.6 * result["tool_war"]


# ---------------------------------------------------------------------------
# compute_player_value tests — crossover cases
# ---------------------------------------------------------------------------

class TestUnifiedSurplusCrossover:
    """Players in the transition zone between prospect and established."""

    def _base_args(self, **overrides):
        """Default: a promising rookie with ~150 PA."""
        args = dict(
            fv_continuous=55.0,
            bucket="CF",
            age=23,
            level="MLB",
            composite=50,
            ceiling=62,
            career_pa=150,
            career_ip=0.0,
            stat_war=2.5,
            years_control=6,
            salaries=[840_000] * 6,
            dpw=7_000_000,
            min_sal=840_000,
        )
        args.update(overrides)
        return args

    def test_partial_stat_confidence(self):
        """150 PA should give partial confidence."""
        result = compute_player_value(**self._base_args())
        assert 0.2 < result["stat_confidence"] < 0.6

    def test_blended_peak_war(self):
        """Peak WAR should be between tool_war and stat_war."""
        result = compute_player_value(**self._base_args())
        lower = min(result["tool_war"], result["stat_war"])
        upper = max(result["tool_war"], result["stat_war"])
        assert lower <= result["peak_war"] <= upper

    def test_partial_discount_fading(self):
        """Discounts should be partially faded (between raw and 1.0)."""
        result = compute_player_value(**self._base_args())
        # Dev discount should be above the raw prospect value but below 1.0
        # (unless MLB level already gives high raw discount)
        assert result["dev_discount"] < 1.0 or result["stat_confidence"] > 0.9

    def test_spring_training_invite(self):
        """Level=MLB with 0 PA should use tools only (no 50% flat discount)."""
        result = compute_player_value(**self._base_args(
            career_pa=0, career_ip=0.0, stat_war=None,
            level="MLB"))
        assert result["stat_confidence"] == 0.0
        assert result["peak_war"] == result["tool_war"]
        # Should NOT be half of tool_war (the old NO_TRACK_RECORD_DISCOUNT behavior)
        assert result["peak_war"] > 1.5  # FV 55 CF should project > 1.5 WAR

    def test_twenty_pa_noise_suppressed(self):
        """20 PA should give near-zero stat confidence (noise suppressed)."""
        result = compute_player_value(**self._base_args(
            career_pa=20, career_ip=0.0, stat_war=5.0))  # Noisy hot start
        assert result["stat_confidence"] == 0.0  # Below minimum threshold
        assert result["peak_war"] == result["tool_war"]  # Stats ignored

    def test_gradient_smooth(self):
        """Surplus should change smoothly as PA increases (no cliffs).

        Sampled at 50-PA granularity: the capped stat-WAR blend and the (full
        0→1) discount-fade evolve on different schedules, so a coarse 100-PA
        step straddling the ~300-400 PA discount-fade region can look like a
        cliff that finer sampling shows is a smooth climb."""
        # FV 50 is the grade this player's tools imply (composite 50, ceiling 62, age 23: measured closure
        # ~.16, FV ~52). The development projection switches on at stat_confidence 0.1 and replaces the
        # FV-based projection by composite + the league's closure; an FV far above that (the old
        # fixture's 55, set when growth ran to the full ceiling by 28) makes the switch a cliff by construction.
        surpluses = []
        for pa in range(0, 550, 50):
            args = self._base_args(career_pa=pa, stat_war=3.0)
            args["fv_continuous"] = 50.0
            surpluses.append(compute_player_value(**args)["surplus"])

        # Check no wild jumps — since both WAR blend and discount fading
        # compound, allow up to 60% of range per step
        total_range = max(surpluses) - min(surpluses)
        if total_range > 0:
            for i in range(1, len(surpluses)):
                step = abs(surpluses[i] - surpluses[i - 1])
                assert step < total_range * 0.60, (
                    f"Jump at PA step {i}: {step} vs range {total_range}")


# ---------------------------------------------------------------------------
# compute_player_value tests — edge cases
# ---------------------------------------------------------------------------

class TestUnifiedSurplusEdgeCases:
    """Edge cases that caused problems in the dual-model system."""

    def test_low_fv_low_surplus(self):
        """FV 35 player should have very low surplus."""
        result = compute_player_value(
            fv_continuous=35.0, bucket="1B", age=22, level="A",
            composite=35, ceiling=45,
            career_pa=0, career_ip=0.0, stat_war=None,
            years_control=6, salaries=[840_000] * 6,
            dpw=7_000_000, min_sal=840_000,
        )
        assert result["surplus"] < 5_000_000

    def test_elite_prospect(self):
        """FV 65 SS prospect should have very high surplus."""
        result = compute_player_value(
            fv_continuous=65.0, bucket="SS", age=19, level="A",
            composite=50, ceiling=70,
            career_pa=0, career_ip=0.0, stat_war=None,
            years_control=6, salaries=[840_000] * 6,
            dpw=7_000_000, min_sal=840_000,
        )
        assert result["surplus"] > 30_000_000

    def test_pitcher_uses_ip_confidence(self):
        """Pitcher with 80 IP should get IP-based confidence."""
        result = compute_player_value(
            fv_continuous=55.0, bucket="SP", age=24, level="MLB",
            composite=52, ceiling=60,
            career_pa=5, career_ip=80.0, stat_war=2.0,
            years_control=6, salaries=[840_000] * 6,
            dpw=7_000_000, min_sal=840_000,
        )
        # Power curve: (80/120)^1.4 ≈ 0.60
        assert 0.45 < result["stat_confidence"] < 0.70

    def test_rp_lower_surplus_than_sp(self):
        """RP at same FV should have lower surplus than SP."""
        sp = compute_player_value(
            fv_continuous=55.0, bucket="SP", age=22, level="AA",
            composite=48, ceiling=60,
            career_pa=0, career_ip=0.0, stat_war=None,
            years_control=6, salaries=[840_000] * 6,
            dpw=7_000_000, min_sal=840_000,
        )
        rp = compute_player_value(
            fv_continuous=55.0, bucket="RP", age=22, level="AA",
            composite=48, ceiling=60,
            career_pa=0, career_ip=0.0, stat_war=None,
            years_control=6, salaries=[840_000] * 6,
            dpw=7_000_000, min_sal=840_000,
        )
        assert sp["surplus"] > rp["surplus"]

    def test_zero_years_control(self):
        """Player with 0 years control should have 0 surplus."""
        result = compute_player_value(
            fv_continuous=60.0, bucket="CF", age=32, level="MLB",
            composite=62, ceiling=63,
            career_pa=3000, career_ip=0.0, stat_war=3.5,
            years_control=0, salaries=[],
            dpw=7_000_000, min_sal=840_000,
        )
        assert result["surplus"] == 0
        assert result["breakdown"] == []

    def test_surplus_yr1_matches_first_year(self):
        """surplus_yr1 should equal the first year's surplus in breakdown."""
        result = compute_player_value(
            fv_continuous=55.0, bucket="SS", age=22, level="AAA",
            composite=48, ceiling=60,
            career_pa=0, career_ip=0.0, stat_war=None,
            years_control=6, salaries=[840_000] * 6,
            dpw=7_000_000, min_sal=840_000,
        )
        assert result["surplus_yr1"] == result["breakdown"][0]["surplus"]


class TestPitcherPointPricing:
    """Pitcher evaluation step 5: a pitcher prospect's points are priced at their own WAR."""

    _KW = dict(bucket="SP", age=21, level="AA", composite=45, ceiling=60, dpw=8_000_000, min_sal=700_000)

    def test_point_war_replaces_the_tool_projection(self):
        from statsplusplus.evaluation.player_value import compute_player_value
        r = compute_player_value(fv_continuous=50.0, point_war=3.3, neutralize_prospect_risk=True, **self._KW)
        assert r["tool_war"] == pytest.approx(3.3) and r["peak_war"] == pytest.approx(3.3)

    def test_no_reliever_tool_war_cap_on_a_priced_point(self):
        from statsplusplus.evaluation.player_value import compute_player_value
        kw = dict(self._KW, bucket="RP")
        capped = compute_player_value(fv_continuous=70.0, neutralize_prospect_risk=True, **kw)
        point = compute_player_value(fv_continuous=70.0, point_war=2.4, neutralize_prospect_risk=True, **kw)
        assert point["tool_war"] == pytest.approx(2.4) and capped["tool_war"] < 2.4

    def test_a_negative_point_prices_every_year_at_zero_war(self):
        from statsplusplus.evaluation.player_value import compute_player_value
        r = compute_player_value(fv_continuous=20.0, point_war=-0.8, neutralize_prospect_risk=True, **self._KW)
        assert all(y["war"] == 0.0 for y in r["breakdown"]) and all(y["war_rate"] == 0.0 for y in r["path"])
        assert r["surplus"] == 0

    def test_no_reliever_surplus_discount(self):
        # Step 5 review (R2): the role is in the reliever's WAR, not in a surplus multiplier. With the same salaries
        # (pre-arb years only) and a ceiling where scarcity is 1 for both roles, a reliever point prices as a starter's.
        from statsplusplus.evaluation.player_value import compute_player_value
        kw = dict(self._KW, ceiling=70, years_control=3, pre_arb_years=3)
        sp = compute_player_value(fv_continuous=45.0, point_war=1.2, neutralize_prospect_risk=True, **kw)
        rp = compute_player_value(fv_continuous=45.0, point_war=1.2, neutralize_prospect_risk=True, **dict(kw, bucket="RP"))
        assert sp["scarcity_mult"] == rp["scarcity_mult"] == 1.0
        assert rp["surplus"] == sp["surplus"] > 0

    def test_expectation_rises_with_the_points_and_a_penalty_never_raises_it(self):
        from statsplusplus.data.prospect_valuation import pitcher_penalty_war
        from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT as L
        from statsplusplus.evaluation.player_value import compute_prospect_expected_value
        from statsplusplus.models.outcome import EmpiricalOutcomeDist

        def dist(vals):
            v = tuple(sorted(vals))
            return EmpiricalOutcomeDist(v[0], v[-1], v, tuple([1.0 / len(v)] * len(v)), L[40], L[50], L[60])
        lo, hi = dist([0.0, 1.0, 2.0]), dist([1.0, 2.0, 3.0])
        val = lambda d, s=0.0: compute_prospect_expected_value(                      # noqa: E731
            d, war_floor=-1.0, war_shift=s, price_point_war=True, ladder_bucket="SP", **self._KW)["surplus"]
        assert val(hi) > val(lo) > 0
        shift = pitcher_penalty_war(hi, 5.0, -1.0)
        assert shift > 0 and val(hi, shift) < val(hi)
        assert pitcher_penalty_war(hi, 0.0, -1.0) == 0.0
        assert pitcher_penalty_war(dist([-1.4, -1.3, -1.2]), 5.0, -1.0) >= 0.0      # below the floor: never negative


class TestScarcityWeightsWiring:
    """AC-5: compute_player_value reads weights.scarcity_mult when scarcity_table is None."""

    def _prospect_args(self, **overrides):
        args = dict(
            fv_continuous=50.0, bucket="3B", age=21, level="AA",
            composite=42, ceiling=50, career_pa=0, career_ip=0.0,
            stat_war=None, years_control=6, salaries=[840_000] * 6,
            dpw=7_000_000, min_sal=840_000,
        )
        args.update(overrides)
        return args

    def test_uses_weights_scarcity_mult_when_override_is_none(self):
        from statsplusplus.evaluation.constants import ModelWeights
        custom_weights = ModelWeights(raw={"SCARCITY_MULT": {"40": 0.0, "50": 0.85, "80": 1.0}})
        default_res = compute_player_value(**self._prospect_args())
        custom_res = compute_player_value(**self._prospect_args(weights=custom_weights))
        assert default_res["scarcity_mult"] == pytest.approx(0.50)
        assert custom_res["scarcity_mult"] == pytest.approx(0.85)
        assert custom_res["surplus"] > default_res["surplus"]

    def test_explicit_scarcity_table_overrides_weights(self):
        from statsplusplus.evaluation.constants import ModelWeights
        custom_weights = ModelWeights(raw={"SCARCITY_MULT": {"40": 0.0, "50": 0.85, "80": 1.0}})
        explicit = {40: 0.0, 50: 0.25, 80: 1.0}
        res = compute_player_value(**self._prospect_args(weights=custom_weights, scarcity_table=explicit))
        assert res["scarcity_mult"] == pytest.approx(0.25)

    def test_degenerate_or_malformed_weights_falls_back_to_default(self):
        from statsplusplus.evaluation.constants import ModelWeights
        default_res = compute_player_value(**self._prospect_args())
        for bad in ({"40": 1.0, "80": 1.0}, {"bad": 0.0, "50": 0.5, "80": 1.0}):
            w = ModelWeights(raw={"SCARCITY_MULT": bad})
            res = compute_player_value(**self._prospect_args(weights=w))
            assert res["scarcity_mult"] == pytest.approx(default_res["scarcity_mult"])
            assert res["surplus"] == default_res["surplus"]
