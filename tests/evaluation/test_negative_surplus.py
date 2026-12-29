"""Established players owe their guaranteed money: surplus can go below $0 (finalization §6f).

Guaranteed years (signed years, the current season, player options) count at their real sign; a negative total is not
shrunk by the multipliers; a team option never costs more than its buyout; arbitration and pre-arb years count
max(0, ...); prospects (outcome-distribution points) keep the $0 floor.
"""
import pytest

from statsplusplus.evaluation.player_value import compute_player_value, established_year_values

M = 1_000_000


def _veteran(**overrides):
    """A declining 35-year-old with a long MLB record on a rich guaranteed deal."""
    args = dict(
        fv_continuous=0.0, bucket="1B", age=35, level="MLB", composite=45, ceiling=45,
        career_pa=4000, career_ip=0.0, stat_war=0.5, years_control=4,
        salaries=[25 * M] * 4, dpw=7 * M, min_sal=840_000,
    )
    args.update(overrides)
    return args


class TestEstablishedYearValues:
    def test_negative_guaranteed_block_is_not_scaled(self):
        out = established_year_values([-10.0, 4.0], ["G", "G"], [0.0, 0.0], 0.5)
        assert out == [-10.0, 4.0]

    def test_positive_guaranteed_block_takes_the_multiplier_years_sum_to_it(self):
        out = established_year_values([10.0, -4.0], ["G", "G"], [0.0, 0.0], 0.5)
        assert out == [5.0, -2.0]
        assert sum(out) == pytest.approx(0.5 * 6.0)

    def test_team_option_is_declined_for_the_buyout(self):
        assert established_year_values([-9.0], ["T"], [2.0], 0.8) == [-2.0]
        assert established_year_values([-1.0], ["T"], [2.0], 0.8) == [-1.0]     # worse than nothing only to the loss itself
        assert established_year_values([5.0], ["T"], [2.0], 0.8) == [4.0]

    def test_arbitration_year_is_floored_at_zero_and_scaled(self):
        assert established_year_values([-5.0, 5.0], ["A", "A"], [0.0, 0.0], 0.5) == [0.0, 2.5]

    def test_guaranteed_mult_decouples_positive_guaranteed_from_option_and_arb(self):
        out = established_year_values(
            [10.0, -4.0, 6.0, 8.0], ["G", "G", "T", "A"], [0.0, 0.0, 1.0, 0.0],
            mult=0.2, guaranteed_mult=0.8,
        )
        assert out == pytest.approx([8.0, -3.2, 1.2, 1.6])
        # Negative G block stays unscaled at 1.0 even when guaranteed_mult < 1.0
        neg = established_year_values(
            [-10.0, 4.0, 6.0], ["G", "G", "A"], [0.0, 0.0, 0.0],
            mult=0.2, guaranteed_mult=0.8,
        )
        assert neg == pytest.approx([-10.0, 4.0, 1.2])


class TestComputePlayerValueEstablished:
    def test_declining_player_on_guaranteed_deal_is_negative(self):
        r = compute_player_value(**_veteran())
        assert r["surplus"] < 0
        assert sum(p["surplus"] for p in r["path"]) == pytest.approx(r["surplus"], abs=1.0)
        assert r["surplus_yr1"] == r["breakdown"][0]["surplus"] < 0

    def test_negative_total_ignores_the_multipliers(self):
        r = compute_player_value(**_veteran())
        exact = sum(p["market_value"] - p["salary"] * (1 - 0.05) ** i for i, p in enumerate(r["path"]))
        assert r["surplus"] == pytest.approx(exact, abs=5.0)

    def test_player_option_year_counts_at_its_real_sign(self):
        base = compute_player_value(**_veteran())
        opt = compute_player_value(**_veteran(year_kinds=[None, None, None, "player"], option_buyouts=[0, 0, 0, 0]))
        assert opt["surplus"] == base["surplus"]

    def test_team_option_never_worse_than_minus_buyout(self):
        no_opt = compute_player_value(**_veteran(years_control=3, salaries=[25 * M] * 3))
        for buyout in (0, 3 * M):
            r = compute_player_value(**_veteran(year_kinds=[None, None, None, "team"], option_buyouts=[0, 0, 0, buyout]))
            last = r["path"][-1]["surplus"]
            assert -buyout <= last <= 0
            assert r["surplus"] == pytest.approx(no_opt["surplus"] + last, abs=2.0)
        free = compute_player_value(**_veteran(year_kinds=[None, None, None, "team"], option_buyouts=[0, 0, 0, 0]))
        assert free["surplus"] == pytest.approx(no_opt["surplus"], abs=2.0)

    def test_arbitration_years_never_below_zero(self):
        r = compute_player_value(**_veteran(salaries=[25 * M, None, None, None], pre_arb_years=0))
        assert r["path"][0]["surplus"] < 0                       # the signed current year is owed
        assert all(p["surplus"] >= 0 for p in r["path"][1:])      # later arbitration years can be non-tendered

    def test_current_season_option_is_guaranteed(self):
        base = compute_player_value(**_veteran())
        cur = compute_player_value(**_veteran(year_kinds=["team", None, None, None], option_buyouts=[5 * M, 0, 0, 0]))
        assert cur["surplus"] == base["surplus"]
        assert cur["path"][0]["surplus"] == base["path"][0]["surplus"]

    def test_prospect_points_keep_the_zero_floor(self):
        r = compute_player_value(**_veteran(
            age=22, level="AA", career_pa=0, stat_war=None, fv_continuous=45.0, composite=35, ceiling=45,
            neutralize_prospect_risk=True, point_war=0.3))
        assert r["surplus"] >= 0
        assert all(p["surplus"] >= 0 for p in r["path"])

    def test_a_positive_contract_is_scaled_as_before(self):
        r = compute_player_value(**_veteran(age=27, composite=60, ceiling=60, stat_war=5.0, salaries=[2 * M] * 4))
        assert r["surplus"] > 0
        assert sum(p["surplus"] for p in r["path"]) == pytest.approx(r["surplus"], abs=1.0)

    def test_low_ceiling_bargain_veteran_preserves_full_guaranteed_surplus(self):
        """AC-6: sc=1.0 veteran with ceiling<=42 (scar_mult==0) keeps full positive G-block PV."""
        r = compute_player_value(**_veteran(
            bucket="COF", age=30, composite=42, ceiling=40,
            career_pa=3000, stat_war=2.5, years_control=2,
            salaries=[1 * M, 1 * M],
        ))
        assert r["stat_confidence"] == 1.0
        assert r["scarcity_mult"] == 0.0
        raw_pv = sum(p["market_value"] - p["salary"] * (1 - 0.05) ** i for i, p in enumerate(r["path"]))
        assert raw_pv > 0
        assert r["surplus"] == pytest.approx(raw_pv, abs=5.0)
        assert sum(p["surplus"] for p in r["path"]) == pytest.approx(r["surplus"], abs=1.0)

    def test_mixed_guaranteed_with_arb_and_team_option_keeps_scarcity_on_non_guaranteed(self):
        """AC-6: G years exclude scar_mult while positive A and T years remain scaled by scar_mult."""
        # Mixed G + A (year 0 signed bargain, years 1-2 arb) with scar_mult == 0.0
        ga = compute_player_value(**_veteran(
            bucket="COF", age=29, composite=42, ceiling=40,
            career_pa=2500, stat_war=2.5, years_control=3,
            salaries=[1 * M, None, None], pre_arb_years=0,
        ))
        assert ga["scarcity_mult"] == 0.0
        raw_g0 = ga["path"][0]["market_value"] - ga["path"][0]["salary"]
        assert raw_g0 > 0
        assert ga["path"][0]["surplus"] == pytest.approx(raw_g0, abs=5.0)
        assert ga["path"][1]["surplus"] == pytest.approx(0.0, abs=1e-6)
        assert ga["path"][2]["surplus"] == pytest.approx(0.0, abs=1e-6)
        assert sum(p["surplus"] for p in ga["path"]) == pytest.approx(ga["surplus"], abs=1.0)

        # Mixed G + T (years 0-1 guaranteed, year 2 positive team option) with scar_mult == 0.50 (ceiling 50, 3B shift 0)
        gt = compute_player_value(**_veteran(
            bucket="3B", age=29, composite=48, ceiling=50,
            career_pa=2500, stat_war=2.5, years_control=3,
            salaries=[1 * M, 1 * M, 1 * M],
            year_kinds=[None, None, "team"], option_buyouts=[0, 0, 0],
        ))
        assert gt["scarcity_mult"] == pytest.approx(0.50)
        raw_pv = [p["market_value"] - p["salary"] * (1 - 0.05) ** i for i, p in enumerate(gt["path"])]
        assert all(v > 0 for v in raw_pv)
        assert gt["path"][0]["surplus"] == pytest.approx(raw_pv[0], abs=5.0)
        assert gt["path"][1]["surplus"] == pytest.approx(raw_pv[1], abs=5.0)
        assert gt["path"][2]["surplus"] == pytest.approx(0.50 * raw_pv[2], abs=5.0)
        assert sum(p["surplus"] for p in gt["path"]) == pytest.approx(gt["surplus"], abs=1.0)

    def test_lower_sc_signed_guaranteed_retains_non_scarcity_multipliers(self):
        """AC-6: signed established player with sc < 1.0 excludes scar_mult on G but keeps dev * cert * option."""
        # 29-year-old signed AAA player: is_prospect=False (age > 25), use_known_salaries=True, sc=0.0, scar_mult=0.0
        r = compute_player_value(**_veteran(
            bucket="COF", age=29, level="AAA", composite=35, ceiling=40,
            career_pa=0, stat_war=None, fv_continuous=0.0, years_control=2,
            salaries=[840_000, 840_000],
        ))
        assert r["stat_confidence"] == 0.0
        assert r["scarcity_mult"] == 0.0
        assert 0.0 < r["dev_discount"] < 1.0
        non_scar = r["dev_discount"] * r["certainty_mult"]
        raw_pv = sum(
            p["market_value"] - p["salary"] * (1 - 0.05) ** (r["years_to_mlb"] + i)
            for i, p in enumerate(r["path"])
        )
        assert raw_pv > 0
        assert r["surplus"] == pytest.approx(raw_pv * non_scar, rel=0.02)
        assert r["surplus"] < raw_pv * 0.95  # non-scarcity multipliers definitely applied
        assert sum(p["surplus"] for p in r["path"]) == pytest.approx(r["surplus"], abs=1.0)

    def test_prospect_still_applies_scarcity_multiplier(self):
        """AC-6: prospects keep scar_mult (ceiling<=40 -> scar_mult==0 -> surplus==0)."""
        r = compute_player_value(**_veteran(
            bucket="COF", age=21, level="AA", composite=38, ceiling=40,
            career_pa=0, stat_war=None, fv_continuous=45.0, years_control=6,
            salaries=[840_000] * 6,
        ))
        assert r["scarcity_mult"] == 0.0
        assert r["surplus"] == 0


class TestTradeScenarios:
    """The 0.85 / 1.00 / 1.15 scenarios scale upside only; a liability is the same in all three."""

    def test_positive_value_scales(self):
        from statsplusplus.evaluation.surplus import scenario_surplus
        assert [scenario_surplus(10 * M, m) for m in (0.85, 1.0, 1.15)] == [8_500_000, 10 * M, 11_500_000]

    def test_negative_value_is_the_same_in_every_scenario(self):
        from statsplusplus.evaluation.surplus import scenario_surplus
        assert {scenario_surplus(-20 * M, m) for m in (0.85, 1.0, 1.15)} == {-20 * M}

    def test_zero_stays_zero(self):
        from statsplusplus.evaluation.surplus import scenario_surplus
        assert scenario_surplus(0, 1.15) == 0

    def test_moving_a_bad_contract_costs_a_sweetener(self):
        """A receives a -20M contract and sends a +5M prospect: net is negative in every scenario (the old clamp read
        the contract as 0 and the trade as -5M at worst)."""
        from statsplusplus.evaluation.surplus import scenario_surplus
        for m_recv, m_send in ((0.85, 1.15), (1.0, 1.0), (1.15, 0.85)):
            assert scenario_surplus(-20 * M, m_recv) - scenario_surplus(5 * M, m_send) < -14 * M
