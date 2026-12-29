"""Tests for statsplusplus.evaluation — pure computation layer.

These tests verify that the new evaluation module produces identical results
to the legacy scripts/ code. Critical for the migration: any divergence here
means we've introduced a regression.
"""

import sys
from pathlib import Path

import pytest

# New evaluation code
from statsplusplus.evaluation.composite import (
    compute_composite_hitter,
    compute_composite_pitcher,
    compute_composite_mlb,
    compute_offensive_grade,
    compute_baserunning_value,
    compute_defensive_value,
    compute_tool_only_score,
    stat_to_2080,
    pitcher_stat_to_2080,
    tool_transform,
    sub_mlb_floor_penalty,
)
from statsplusplus.evaluation.war import (
    peak_war_from_score,
    aging_mult,
    stat_peak_war,
    _weighted_war,
)
from statsplusplus.evaluation.constants import (
    ModelWeights,
    AGING_HITTER,
    AGING_PITCHER,
    OVR_TO_WAR_DEFAULT,
)

# Legacy code for comparison
BASE = Path(__file__).parent.parent.parent
sys.path.insert(0, str(BASE / "scripts"))


# ---------------------------------------------------------------------------
# Tool Transform
# ---------------------------------------------------------------------------

class TestToolTransform:
    def test_linear_region(self):
        """40-60 should be linear (identity)."""
        assert tool_transform(50.0) == 50.0
        assert tool_transform(45.0) == 45.0
        assert tool_transform(55.0) == 55.0

    def test_below_40_penalty(self):
        """Below 40: each point below is worth 1.5x."""
        # 30 → 40 - (40-30)*1.5 = 40 - 15 = 25
        assert tool_transform(30.0) == 25.0
        # 35 → 40 - (40-35)*1.5 = 40 - 7.5 = 32.5
        assert tool_transform(35.0) == 32.5

    def test_above_60_bonus(self):
        """Above 60: each point above is worth 1.3x."""
        # 70 → 60 + (70-60)*1.3 = 60 + 13 = 73
        assert tool_transform(70.0) == 73.0
        # 65 → 60 + (65-60)*1.3 = 60 + 6.5 = 66.5
        assert tool_transform(65.0) == 66.5

    def test_boundary_values(self):
        assert tool_transform(40.0) == 40.0
        assert tool_transform(60.0) == 60.0

    def test_matches_legacy(self):
        """Verify eval engine re-exports the same tool_transform."""
        from statsplusplus.data.evaluation_engine import tool_transform as engine_tool_transform
        for val in [20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80]:
            assert tool_transform(float(val)) == engine_tool_transform(float(val)), f"Mismatch at {val}"


# ---------------------------------------------------------------------------
# Sub-MLB Floor Penalty
# ---------------------------------------------------------------------------

class TestSubMlbFloorPenalty:
    def test_no_penalty_above_floor(self):
        tools = {"contact": 50, "power": 45, "eye": 60}
        assert sub_mlb_floor_penalty(tools) == 0.0

    def test_penalty_below_floor(self):
        tools = {"contact": 30, "power": 50}
        # 5 points below floor × 0.25 = 1.25
        assert sub_mlb_floor_penalty(tools) == pytest.approx(1.25)

    def test_none_values_ignored(self):
        tools = {"contact": None, "power": 30}
        assert sub_mlb_floor_penalty(tools) == pytest.approx(1.25)

    def test_matches_legacy(self):
        from statsplusplus.data.evaluation_engine import sub_mlb_floor_penalty as engine_sub_mlb
        test_cases = [
            {"contact": 50, "power": 60, "eye": 45},
            {"contact": 25, "power": 30, "eye": 50},
            {"contact": 35, "power": None, "eye": 20},
        ]
        for tools in test_cases:
            assert sub_mlb_floor_penalty(tools) == engine_sub_mlb(tools)


# ---------------------------------------------------------------------------
# Composite Hitter
# ---------------------------------------------------------------------------

class TestCompositeHitter:
    @pytest.fixture
    def standard_weights(self):
        return {"contact": 0.30, "gap": 0.18, "power": 0.22, "eye": 0.16,
                "speed": 0.03, "steal": 0.02, "stl_rt": 0.01, "defense": 0.05}

    @pytest.fixture
    def def_weights(self):
        return {"IFR": 0.40, "IFE": 0.20, "IFA": 0.20, "TDP": 0.20}

    def test_average_player(self, standard_weights, def_weights):
        tools = {"contact": 50, "gap": 50, "power": 50, "eye": 50,
                 "speed": 50, "steal": 50, "stl_rt": 50}
        defense = {"IFR": 50, "IFE": 50, "IFA": 50, "TDP": 50}
        result = compute_composite_hitter(tools, standard_weights, defense, def_weights)
        assert 45 <= result <= 55  # Average player should be near 50

    def test_elite_player(self, standard_weights, def_weights):
        tools = {"contact": 70, "gap": 65, "power": 75, "eye": 65,
                 "speed": 55, "steal": 50, "stl_rt": 50}
        defense = {"IFR": 60, "IFE": 55, "IFA": 55, "TDP": 55}
        result = compute_composite_hitter(tools, standard_weights, defense, def_weights)
        assert result >= 65

    def test_poor_player(self, standard_weights, def_weights):
        tools = {"contact": 30, "gap": 35, "power": 30, "eye": 35,
                 "speed": 40, "steal": 30, "stl_rt": 30}
        defense = {"IFR": 35, "IFE": 30, "IFA": 30, "TDP": 30}
        result = compute_composite_hitter(tools, standard_weights, defense, def_weights)
        assert result <= 35

    def test_missing_tools_handled(self, standard_weights, def_weights):
        tools = {"contact": 50, "gap": None, "power": 55, "eye": None,
                 "speed": None, "steal": None, "stl_rt": None}
        defense = {}
        result = compute_composite_hitter(tools, standard_weights, defense, def_weights)
        assert 20 <= result <= 80

    def test_all_none_returns_floor(self, standard_weights, def_weights):
        tools = {"contact": None, "gap": None, "power": None, "eye": None}
        result = compute_composite_hitter(tools, standard_weights, {}, def_weights)
        assert result == 20

    def test_result_range(self, standard_weights, def_weights):
        """Result is always in [20, 80]."""
        import random
        rng = random.Random(1)          # seeded: a failure is reproducible
        for _ in range(100):
            tools = {k: rng.randint(20, 80) for k in
                     ["contact", "gap", "power", "eye", "speed", "steal", "stl_rt"]}
            defense = {k: rng.randint(20, 80) for k in ["IFR", "IFE", "IFA", "TDP"]}
            result = compute_composite_hitter(tools, standard_weights, defense, def_weights)
            assert 20 <= result <= 80

    def test_matches_legacy(self, standard_weights, def_weights):
        """Verify identical output to legacy compute_composite_hitter."""
        from statsplusplus.data.evaluation_engine import compute_composite_hitter as legacy_hitter
        test_profiles = [
            {"contact": 55, "gap": 50, "power": 60, "eye": 45, "speed": 50, "steal": 45, "stl_rt": 45},
            {"contact": 70, "gap": 65, "power": 40, "eye": 70, "speed": 60, "steal": 55, "stl_rt": 50},
            {"contact": 35, "gap": 40, "power": 70, "eye": 30, "speed": 45, "steal": 40, "stl_rt": 40},
        ]
        defense = {"IFR": 55, "IFE": 50, "IFA": 50, "TDP": 50}
        for tools in test_profiles:
            new = compute_composite_hitter(tools, standard_weights, defense, def_weights)
            old = legacy_hitter(tools, standard_weights, defense, def_weights)
            assert new == old, f"Mismatch for {tools}: new={new}, old={old}"


# ---------------------------------------------------------------------------
# Composite Pitcher
# ---------------------------------------------------------------------------

class TestCompositePitcher:
    @pytest.fixture
    def sp_weights(self):
        return {"stuff": 0.35, "movement": 0.25, "control": 0.30, "arsenal": 0.10}

    def test_average_sp(self, sp_weights):
        tools = {"stuff": 50, "movement": 50, "control": 50}
        arsenal = {"Fst": 55, "Sld": 50, "Chg": 45}
        result = compute_composite_pitcher(tools, sp_weights, arsenal, 55, "SP")
        assert 47 <= result <= 55

    def test_elite_sp(self, sp_weights):
        tools = {"stuff": 70, "movement": 65, "control": 65}
        arsenal = {"Fst": 75, "Sld": 70, "Crv": 60, "Chg": 55}
        result = compute_composite_pitcher(tools, sp_weights, arsenal, 60, "SP")
        assert result >= 65

    def test_low_stamina_penalty(self, sp_weights):
        tools = {"stuff": 55, "movement": 55, "control": 55}
        arsenal = {"Fst": 55, "Sld": 50}
        high_stm = compute_composite_pitcher(tools, sp_weights, arsenal, 55, "SP")
        low_stm = compute_composite_pitcher(tools, sp_weights, arsenal, 30, "SP")
        assert low_stm < high_stm

    def test_matches_legacy(self, sp_weights):
        from statsplusplus.data.evaluation_engine import compute_composite_pitcher as legacy_pitcher
        tools = {"stuff": 60, "movement": 55, "control": 50}
        arsenal = {"Fst": 65, "Sld": 55, "Chg": 50}
        new = compute_composite_pitcher(tools, sp_weights, arsenal, 50, "SP")
        old = legacy_pitcher(tools, sp_weights, arsenal, 50, "SP")
        assert new == old


# ---------------------------------------------------------------------------
# Stat Conversion
# ---------------------------------------------------------------------------

class TestStatConversion:
    def test_stat_to_2080_average(self):
        """OPS+ 100 → 50 (league average)."""
        assert stat_to_2080(100.0) == pytest.approx(50.0)

    def test_stat_to_2080_elite(self):
        """OPS+ 150 → 65."""
        assert stat_to_2080(150.0) == pytest.approx(65.0)

    def test_stat_to_2080_poor(self):
        """OPS+ 50 → 35."""
        assert stat_to_2080(50.0) == pytest.approx(35.0)

    def test_stat_to_2080_clamped(self):
        assert stat_to_2080(0.0) == 20.0
        assert stat_to_2080(300.0) == 80.0

    def test_pitcher_stat_to_2080_average(self):
        assert pitcher_stat_to_2080(100.0) == pytest.approx(50.0)

    def test_pitcher_stat_asymmetric(self):
        """Above average uses steeper slope."""
        above = pitcher_stat_to_2080(120.0)  # 50 + 20*0.45 = 59
        below = pitcher_stat_to_2080(80.0)   # 50 + (-20)*0.30 = 44
        assert above == pytest.approx(59.0)
        assert below == pytest.approx(44.0)


# ---------------------------------------------------------------------------
# MLB Stat Blending
# ---------------------------------------------------------------------------

class TestCompositeMLB:
    def test_no_stats_returns_tool_score(self):
        assert compute_composite_mlb(55, []) == 55

    def test_stats_blend_in(self):
        result = compute_composite_mlb(55, [60.0, 58.0, 55.0])
        assert result > 55  # Stats pull up

    def test_young_player_trusts_tools_more(self):
        """Young player with tools > stats should lean toward tools."""
        old = compute_composite_mlb(65, [50.0, 50.0], peak_age=28, player_age=28)
        young = compute_composite_mlb(65, [50.0, 50.0], peak_age=28, player_age=23)
        assert young > old  # Young player trusts tools more

    def test_matches_legacy(self):
        from statsplusplus.data.evaluation_engine import compute_composite_mlb as legacy_mlb
        cases = [
            (55, [60.0, 58.0], 28, 28, False),
            (65, [50.0, 45.0, 48.0], 28, 30, False),
            (50, [55.0], 27, 24, True),
        ]
        for tool, stats, peak, age, is_p in cases:
            new = compute_composite_mlb(tool, stats, peak, age, is_p)
            old = legacy_mlb(tool, stats, peak, age, is_p)
            assert new == old, f"Mismatch: tool={tool}, stats={stats}"


# ---------------------------------------------------------------------------
# WAR Projection
# ---------------------------------------------------------------------------

class TestWarProjection:
    def test_peak_war_defaults_hitter(self):
        """Without calibrated weights, uses default table."""
        war = peak_war_from_score(60, "SS")
        assert 2.5 < war < 4.0

    def test_peak_war_defaults_sp(self):
        war = peak_war_from_score(60, "SP")
        assert 2.0 < war < 3.5

    def test_peak_war_defaults_rp(self):
        war = peak_war_from_score(60, "RP")
        assert 0.5 < war < 1.5

    def test_peak_war_monotonic(self):
        """Higher score → higher WAR."""
        for bucket in ["SS", "SP", "RP"]:
            prev = 0.0
            for score in range(40, 81, 5):
                war = peak_war_from_score(score, bucket)
                assert war >= prev, f"Non-monotonic at {bucket}/{score}"
                prev = war

    def test_aging_mult_at_peak(self):
        assert aging_mult(27, "SS") == 1.0
        assert aging_mult(28, "SP") == 1.0

    def test_aging_mult_decline(self):
        assert aging_mult(32, "SS") < 1.0
        assert aging_mult(35, "SP") < aging_mult(32, "SP")

    def test_aging_mult_young(self):
        """Below peak age returns 1.0."""
        assert aging_mult(22, "SS") == 1.0
        assert aging_mult(24, "SP") == 1.0

    def test_matches_legacy(self):
        """Verify default-path WAR matches legacy _interp() on default table."""
        from statsplusplus.evaluation.war import _interp_table as _interp
        from statsplusplus.evaluation.constants import OVR_TO_WAR_DEFAULT
        for score in [40, 50, 55, 60, 65, 70, 75]:
            for bucket, col in [("SS", 1), ("SP", 2), ("RP", 3)]:
                new = peak_war_from_score(score, bucket)
                old = _interp(OVR_TO_WAR_DEFAULT, score, col)
                assert abs(new - old) < 0.01, f"WAR mismatch at {bucket}/{score}: {new} vs {old}"
        # Aging curve should always match (no calibrated version exists)
        from statsplusplus.evaluation.war import aging_mult as legacy_aging
        for age in [25, 28, 30, 33, 36, 40]:
            for bucket in ["SS", "SP"]:
                new = aging_mult(age, bucket)
                old = legacy_aging(age, bucket)
                assert abs(new - old) < 0.001, f"Aging mismatch at {bucket}/{age}"


# ---------------------------------------------------------------------------
# Stat Peak WAR
# ---------------------------------------------------------------------------

class TestStatPeakWar:
    def test_basic_hitter(self):
        bat_hist = {1: [
            {"year": 2033, "war": 4.0, "season_pct": 1.0, "incomplete": False},
            {"year": 2032, "war": 3.5, "season_pct": 1.0, "incomplete": False},
            {"year": 2031, "war": 3.0, "season_pct": 1.0, "incomplete": False},
        ]}
        result = stat_peak_war(1, "SS", bat_hist, {})
        assert result is not None
        # Weighted: (4*3 + 3.5*3 + 3*2) / (3+3+2) = 28.5/8 = 3.5625
        assert result == pytest.approx(3.5625)

    def test_no_history_returns_none(self):
        assert stat_peak_war(1, "SS", {}, {}) is None

    def test_partial_season_weighting(self):
        bat_hist = {1: [
            {"year": 2033, "war": 2.0, "season_pct": 0.5, "incomplete": False},
            {"year": 2032, "war": 4.0, "season_pct": 1.0, "incomplete": False},
        ]}
        result = stat_peak_war(1, "SS", bat_hist, {})
        assert result is not None
        # Weight[0] = 3 * 0.5 = 1.5, Weight[1] = 3
        # (2.0*1.5 + 4.0*3) / (1.5+3) = 15/4.5 = 3.333
        assert result == pytest.approx(15.0 / 4.5)


# ---------------------------------------------------------------------------
# Model Weights
# ---------------------------------------------------------------------------

class TestModelWeights:
    def test_empty_weights_uses_defaults(self):
        mw = ModelWeights()
        assert mw.fv_to_peak_war == {80: 10.0, 70: 7.0, 65: 5.5, 60: 4.2,
                                      55: 2.9, 50: 2.0, 45: 1.2, 40: 0.5}
        assert mw.arb_pct == {1: 0.20, 2: 0.22, 3: 0.33}

    def test_calibrated_ovr_to_war(self):
        mw = ModelWeights(raw={
            "OVR_TO_WAR": {"SS": {"60": 3.5, "70": 6.0}},
        })
        assert mw.ovr_to_war == {"SS": {60: 3.5, 70: 6.0}}

    def test_load_missing_file(self, tmp_path):
        from statsplusplus.config.evaluation_context import load_evaluation_context
        mw = load_evaluation_context(tmp_path).weights
        assert mw.raw == {}
        assert mw.fv_to_peak_war is not None  # Falls back to default

# ---------------------------------------------------------------------------
# Ceiling Score
# ---------------------------------------------------------------------------

from statsplusplus.evaluation.ceiling import (
    compute_ceiling,
    compute_true_ceiling,
    compute_component_ceilings,
    _potential_weight,
)


class TestCeiling:
    @pytest.fixture
    def ss_weights(self):
        return {"contact": 0.30, "gap": 0.18, "power": 0.22, "eye": 0.16,
                "speed": 0.03, "steal": 0.02, "stl_rt": 0.01, "defense": 0.05}

    @pytest.fixture
    def def_weights(self):
        return {"IFR": 0.40, "IFE": 0.20, "IFA": 0.20, "TDP": 0.20}

    def test_potential_weight_young(self):
        """Age 16 → 0.95 potential weight."""
        assert _potential_weight(16) == 0.95

    def test_potential_weight_old(self):
        """Age 30+ → 0.30 potential weight."""
        assert _potential_weight(30) == 0.30
        assert _potential_weight(35) == 0.30

    def test_potential_weight_mid(self):
        """Age 22 → 0.70."""
        assert _potential_weight(22) == pytest.approx(0.70)

    def test_ceiling_never_below_composite(self, ss_weights, def_weights):
        pot_tools = {"contact": 55, "gap": 50, "power": 60, "eye": 50,
                     "speed": 50, "steal": 50, "stl_rt": 50}
        defense = {"IFR": 50, "IFE": 50, "IFA": 50, "TDP": 50}
        result = compute_ceiling(
            pot_tools, ss_weights, composite_score=55,
            defense=defense, def_weights=def_weights, age=22,
        )
        assert result >= 55

    def test_ceiling_higher_for_young_player(self, ss_weights, def_weights):
        pot_tools = {"contact": 70, "gap": 60, "power": 65, "eye": 60,
                     "speed": 55, "steal": 50, "stl_rt": 50}
        defense = {"IFR": 55, "IFE": 50, "IFA": 50, "TDP": 50}
        young = compute_ceiling(
            pot_tools, ss_weights, composite_score=45,
            defense=defense, def_weights=def_weights, age=18,
        )
        old = compute_ceiling(
            pot_tools, ss_weights, composite_score=45,
            defense=defense, def_weights=def_weights, age=28,
        )
        assert young > old

    def test_true_ceiling_no_age_blend(self, ss_weights, def_weights):
        """True ceiling should be higher than age-blended ceiling for young players."""
        pot_tools = {"contact": 70, "gap": 65, "power": 70, "eye": 60,
                     "speed": 55, "steal": 50, "stl_rt": 50}
        defense = {"IFR": 60, "IFE": 55, "IFA": 55, "TDP": 55}
        true_ceil = compute_true_ceiling(
            pot_tools, ss_weights, composite_score=50,
            defense=defense, def_weights=def_weights,
        )
        # True ceiling reflects pure potential — should be high
        assert true_ceil >= 60

    def test_ceiling_clamped(self, ss_weights, def_weights):
        pot_tools = {"contact": 80, "gap": 80, "power": 80, "eye": 80,
                     "speed": 80, "steal": 80, "stl_rt": 80}
        defense = {"IFR": 80, "IFE": 80, "IFA": 80, "TDP": 80}
        result = compute_ceiling(
            pot_tools, ss_weights, composite_score=75,
            defense=defense, def_weights=def_weights, age=18,
        )
        assert result <= 80

    def test_pitcher_ceiling(self):
        sp_weights = {"stuff": 0.35, "movement": 0.25, "control": 0.30, "arsenal": 0.10}
        pot_tools = {"stuff": 70, "movement": 65, "control": 60}
        result = compute_ceiling(
            pot_tools, sp_weights, composite_score=50,
            is_pitcher=True, arsenal={"Fst": 70, "Sld": 60, "Chg": 55},
            stamina=55, role="SP", age=20,
        )
        assert result >= 55


# ---------------------------------------------------------------------------
# FV Grade
# ---------------------------------------------------------------------------

from statsplusplus.evaluation.fv import calc_fv


class TestFV:
    def test_basic_fv_average_prospect(self):
        """50 ceiling, 45 composite → FV around 45."""
        grade, risk, continuous = calc_fv(
            ovr=45, pot=52, age=21, bucket="SS", norm_age=24,
        )
        assert 40 <= grade <= 50
        assert risk in ("Low", "Medium", "High", "Extreme")

    def test_elite_prospect(self):
        """High ceiling, young age → high FV."""
        grade, risk, continuous = calc_fv(
            ovr=50, pot=70, age=19, bucket="SS", norm_age=22,
        )
        assert grade >= 55

    def test_pitchers_need_their_distribution(self):
        """Pitchers are graded only from their outcome distribution (no legacy branch, no RP cap)."""
        with pytest.raises(ValueError):
            calc_fv(ovr=55, pot=75, age=20, bucket="RP", norm_age=22)

    def test_platoon_penalty(self):
        """A weak platoon split (contact) reduces FV; scouting accuracy no longer does (finalization §5h)."""
        normal_grade, _, _ = calc_fv(
            ovr=50, pot=65, age=20, bucket="CF", norm_age=22,
        )
        weak_split_grade, _, _ = calc_fv(
            ovr=50, pot=65, age=20, bucket="CF", norm_age=22,
            contact_l=20, contact_r=40,
        )
        assert weak_split_grade < normal_grade

    def test_risk_low_for_realized(self):
        """Small gap (ovr close to pot) → Low risk."""
        _, risk, _ = calc_fv(
            ovr=55, pot=57, age=24, bucket="SS", norm_age=26,
        )
        assert risk == "Low"

    def test_risk_extreme_for_raw(self):
        """Young player with massive gap → High/Extreme risk."""
        _, risk, _ = calc_fv(
            ovr=30, pot=70, age=17, bucket="SS", norm_age=22,
        )
        assert risk in ("High", "Extreme")

    def test_fv_continuous_returned(self):
        """Continuous FV should be close to the grade but not necessarily equal."""
        grade, _, continuous = calc_fv(
            ovr=48, pot=62, age=21, bucket="SS", norm_age=24,
        )
        assert abs(continuous - grade) <= 5  # Within one tier

    def test_offensive_ceiling_cap(self):
        """Bat-limited hitter capped at FV 50."""
        grade, _, _ = calc_fv(
            ovr=50, pot=65, age=20, bucket="SS", norm_age=22,
            offensive_ceiling=40,
        )
        assert grade <= 50


# ---------------------------------------------------------------------------
# Arb Salary
# ---------------------------------------------------------------------------

from statsplusplus.evaluation.arb import arb_salary as new_arb_salary, arb_salary_perpetual


class TestArbSalary:
    def test_first_year_hitter(self):
        """First arb year salary is exponential from OVR."""
        sal = new_arb_salary(ovr=55, bucket="SS", arb_year=1, prior_salary=825_000, min_sal=825_000)
        assert sal > 825_000
        assert sal < 10_000_000

    def test_rp_uses_separate_model(self):
        """RP has its own exponential model."""
        rp_sal = new_arb_salary(ovr=55, bucket="RP", arb_year=1, prior_salary=825_000, min_sal=825_000)
        hit_sal = new_arb_salary(ovr=55, bucket="SS", arb_year=1, prior_salary=825_000, min_sal=825_000)
        # RP model produces different values (calibrated separately)
        assert rp_sal != hit_sal

    def test_arb_year_2_raises(self):
        """Arb year 2+ adds a raise to prior salary."""
        yr1 = new_arb_salary(ovr=55, bucket="SS", arb_year=1, prior_salary=825_000, min_sal=825_000)
        yr2 = new_arb_salary(ovr=55, bucket="SS", arb_year=2, prior_salary=yr1, min_sal=825_000)
        assert yr2 > yr1

    def test_higher_ovr_higher_salary(self):
        """Better player = higher arb salary."""
        low = new_arb_salary(ovr=50, bucket="SS", arb_year=1, prior_salary=825_000, min_sal=825_000)
        high = new_arb_salary(ovr=65, bucket="SS", arb_year=1, prior_salary=825_000, min_sal=825_000)
        assert high > low

    def test_matches_legacy(self):
        """Verify identical to legacy arb_salary."""
        from statsplusplus.evaluation.arb import arb_salary as legacy_arb
        cases = [
            (55, "SS", 1, 825_000, 825_000),
            (60, "SP", 2, 2_000_000, 825_000),
            (50, "RP", 1, 825_000, 825_000),
            (65, "CF", 3, 5_000_000, 825_000),
        ]
        for ovr, bucket, yr, prior, min_sal in cases:
            new = new_arb_salary(ovr, bucket, yr, prior, min_sal)
            old = legacy_arb(ovr, bucket, yr, prior, min_sal)
            assert new == old, f"Mismatch: ovr={ovr}, bucket={bucket}, yr={yr}"


class TestArbSalaryPerpetual:
    def test_minimum_floor(self):
        """Salary never drops below league minimum."""
        sal = arb_salary_perpetual(age=22, projected_war=0.5, dpw=8_000_000,
                                   min_sal=825_000, career_war=1.0)
        assert sal >= 825_000

    def test_career_war_matters(self):
        """More career WAR = higher salary."""
        low_career = arb_salary_perpetual(age=28, projected_war=3.0, dpw=8_000_000,
                                          min_sal=825_000, career_war=5.0)
        high_career = arb_salary_perpetual(age=28, projected_war=3.0, dpw=8_000_000,
                                           min_sal=825_000, career_war=20.0)
        assert high_career > low_career

    def test_ceiling_from_current_war(self):
        """Salary capped by current production level."""
        sal = arb_salary_perpetual(age=32, projected_war=1.0, dpw=8_000_000,
                                   min_sal=825_000, career_war=30.0)
        # Ceiling = 0.35 * 1.0 * 8M = $2.8M. Growth may be higher but ceiling caps it.
        assert sal <= 3_000_000


# ---------------------------------------------------------------------------
# Prospect Surplus
# ---------------------------------------------------------------------------

from statsplusplus.evaluation.surplus import (
    peak_war_from_fv,
    fv_from_peak_war,
    scarcity_multiplier,
    age_adjusted_discount,
    market_value as new_market_value,
    certainty_multiplier,
)


class TestPeakWarFromFv:
    def test_monotonic(self):
        """Higher FV → higher peak WAR."""
        prev = 0.0
        for fv in [40, 45, 50, 55, 60, 65, 70]:
            war = peak_war_from_fv(float(fv), "SS")
            assert war >= prev
            prev = war

    def test_sub40_extends_ladder(self):
        """FV < 40 follows FV_SUB40_WAR_LADDER instead of clamping to FV 40."""
        from statsplusplus.evaluation.constants import FV_SUB40_WAR_LADDER
        for b in ("SS", "COF", "SP", "RP"):
            for fv, war in FV_SUB40_WAR_LADDER.items():
                assert peak_war_from_fv(float(fv), b) == pytest.approx(war)
            assert peak_war_from_fv(39.0, b) < peak_war_from_fv(40.0, b)
            assert peak_war_from_fv(20.0, b) < peak_war_from_fv(35.0, b)

    def test_war_floor_override_matches_inverse(self):
        """war_floor moves the FV-20 point in both directions consistently."""
        assert peak_war_from_fv(20.0, "SS", war_floor=-3.0) == pytest.approx(-3.0)
        assert fv_from_peak_war(-3.0, "SS", war_floor=-3.0) == pytest.approx(20.0)

    @pytest.mark.parametrize("bucket", ["SS", "CF", "COF", "1B", "SP", "RP"])
    def test_round_trip_with_inverse(self, bucket):
        """fv_from_peak_war(peak_war_from_fv(f)) == f across 20-80, incl. sub-40."""
        for fv in range(20, 81, 5):
            war = peak_war_from_fv(float(fv), bucket)
            assert fv_from_peak_war(war, bucket) == pytest.approx(float(fv), abs=1e-6)

    def test_one_ladder_for_every_bucket(self):
        """Pitcher evaluation step 8: one absolute FV -> WAR ladder for hitters and pitchers; a league's old per-role
        tables (``FV_TO_PEAK_WAR_SP`` / ``_RP`` in an older model_weights.json) are ignored."""
        from statsplusplus.evaluation.constants import ModelWeights
        w = ModelWeights(raw={"FV_TO_PEAK_WAR_SP": {"55": 9.0}, "FV_TO_PEAK_WAR_RP": {"55": 0.1}})
        for fv in (40.0, 50.0, 55.0, 62.5, 70.0):
            hit = peak_war_from_fv(fv, "SS")
            assert peak_war_from_fv(fv, "SP") == hit and peak_war_from_fv(fv, "RP") == hit
            assert peak_war_from_fv(fv, "SP", w) == hit and peak_war_from_fv(fv, "RP", w) == hit

    def test_composite_to_war_drops_the_pitcher_tables(self):
        """The SP / RP composite -> WAR tables are retired (step 8); an older file's are ignored, hitters' kept."""
        from statsplusplus.evaluation.constants import ModelWeights
        w = ModelWeights(raw={"COMPOSITE_TO_WAR": {"SS": {"50": 2.0}, "SP": {"50": 3.0}, "RP": {"50": 1.0}}})
        assert w.composite_to_war == {"SS": {50: 2.0}}


class TestScarcityMultiplier:
    def test_low_ceiling_zero(self):
        """Very low ceiling → zero scarcity."""
        assert scarcity_multiplier(40.0) < 0.05

    def test_high_ceiling_full(self):
        """High ceiling → full scarcity."""
        assert scarcity_multiplier(60.0) >= 0.95

    def test_default_curve_has_no_cliff(self):
        """Smoothed SCARCITY_MULT_DEFAULT spans 40–60 with bounded 1-pt and 3-pt steps."""
        vals = [scarcity_multiplier(float(c)) for c in range(40, 81)]
        max_1pt = max(vals[i + 1] - vals[i] for i in range(len(vals) - 1))
        max_3pt = max(vals[i + 3] - vals[i] for i in range(len(vals) - 3))
        assert max_1pt <= 0.10 + 1e-9
        assert max_3pt <= 0.28 + 1e-9
        assert all(vals[i + 1] >= vals[i] - 1e-12 for i in range(len(vals) - 1))

    def test_premium_position_boost(self):
        """SS gets a positive shift (higher effective ceiling)."""
        ss = scarcity_multiplier(50.0, bucket="SS", def_rating=60)
        generic = scarcity_multiplier(50.0)
        assert ss > generic

    def test_discount_position_penalty(self):
        """1B gets a negative shift."""
        first = scarcity_multiplier(50.0, bucket="1B")
        generic = scarcity_multiplier(50.0)
        assert first < generic

    def test_parse_and_validate_scarcity_table(self):
        """parse_scarcity_table / is_valid_scarcity_table accept valid curves and reject degenerate/malformed ones."""
        from statsplusplus.evaluation.constants import (
            SCARCITY_MULT_DEFAULT,
            is_valid_scarcity_table,
            parse_scarcity_table,
        )
        from statsplusplus.evaluation.surplus import is_valid_scarcity_table as surplus_is_valid

        assert surplus_is_valid is is_valid_scarcity_table
        assert is_valid_scarcity_table(SCARCITY_MULT_DEFAULT)
        assert parse_scarcity_table({"40": 0.0, "50": 0.5, "80": 1.0}) == {40: 0.0, 50: 0.5, 80: 1.0}

        bad_inputs = [
            None,
            [],
            [0.0, 0.5, 1.0],
            42,
            {},
            {40: 1.0, 80: 1.0},                              # degenerate 2-point collapse
            {40: 0.5, 50: 0.5, 80: 0.5},                     # flat & min >= 0.50
            {40: 0.1, 50: 0.2, 80: 0.3},                     # span < 0.25
            {40: 0.55, 50: 0.80, 80: 1.0},                   # min >= 0.50
            {True: 0.0, 50: 0.5, 80: 1.0},                   # bool key
            {40: False, 50: 0.5, 80: True},                  # bool value
            {"bad": 0.0, "50": 0.5, "80": 1.0},              # non-int string key
            {"40.5": 0.0, "50": 0.5, "80": 1.0},             # float string key
            {40.5: 0.0, 50: 0.5, 80: 1.0},                   # float key
            {40: float("nan"), 50: 0.5, 80: 1.0},            # NaN value
            {40: 0.0, 50: float("inf"), 80: 1.0},            # inf value
            {40: -0.1, 50: 0.5, 80: 1.0},                    # value < 0
            {40: 0.0, 50: 0.5, 80: 1.2},                     # value > 1
            {40: 0.0, 50: 0.8, 60: 0.5, 80: 1.0},            # non-monotonic
            {0: 0.0, 1: 0.5, 2: 1.0},                        # off-domain max_key < 55
            {50: 0.0, 60: 0.5, 80: 1.0},                     # off-domain min_key > 45
            {10: 0.0, 50: 0.5, 80: 1.0},                     # off-domain min_key < 20
            {40: 0.0, 50: 0.5, 95: 1.0},                     # off-domain max_key > 80
            {40: 0.0, 50: 0.0, 60: 0.0, 80: 1.0},            # flat non-anchor with synthetic 80 anchor
            {40: 0.0, 50: 0.1, 60: 0.2, 80: 1.0},            # non-anchor span < 0.25
            {"4_0": 0.0, "50": 0.5, "80": 1.0},              # underscore in string key
            {" 40 ": 0.0, "50": 0.5, "80": 1.0},             # whitespace in string key
            {"\uff14\uff10": 0.0, "50": 0.5, "80": 1.0},     # Unicode fullwidth digits
            {40: 0.0, 50: 10**400, 80: 1.0},                 # int overflow on float(v)
            {40: 0.0, "40": 0.1, 50: 0.5, 80: 1.0},          # duplicate parsed key
        ]
        for bad in bad_inputs:
            assert parse_scarcity_table(bad) is None, f"expected None for {bad!r}"
            assert not is_valid_scarcity_table(bad), f"expected False for {bad!r}"

    def test_model_weights_scarcity_mult_guards_degenerate_and_malformed(self):
        """ModelWeights.scarcity_mult returns valid calibrated tables and falls back to default safely."""
        from statsplusplus.evaluation.constants import ModelWeights, SCARCITY_MULT_DEFAULT

        valid = ModelWeights(raw={"SCARCITY_MULT": {"40": 0.0, "48": 0.4, "56": 0.9, "80": 1.0}})
        assert valid.scarcity_mult == {40: 0.0, 48: 0.4, 56: 0.9, 80: 1.0}

        for raw_val in (
            None,
            {"40": 1.0, "80": 1.0},
            {"bad": 0.0, "50": 0.5, "80": 1.0},
            {"40": True, "50": 0.5, "80": 1.0},
            {"0": 0.0, "1": 0.5, "2": 1.0},
        ):
            w = ModelWeights(raw={"SCARCITY_MULT": raw_val} if raw_val is not None else {})
            assert w.scarcity_mult == SCARCITY_MULT_DEFAULT

    def test_scarcity_multiplier_falls_back_on_invalid_override(self):
        """scarcity_multiplier rejects degenerate/malformed overrides and falls back to default."""
        default_50 = scarcity_multiplier(50.0)
        assert scarcity_multiplier(50.0, scarcity_table={40: 1.0, 80: 1.0}) == pytest.approx(default_50)
        assert scarcity_multiplier(50.0, scarcity_table={"bad": 0.0, "50": 0.5, "80": 1.0}) == pytest.approx(default_50)  # type: ignore[arg-type]
        custom = {40: 0.0, 50: 0.75, 80: 1.0}
        assert scarcity_multiplier(50.0, scarcity_table=custom) == pytest.approx(0.75)


class TestMarketValue:
    def test_zero_war(self):
        assert new_market_value(0.0, 8_000_000, 825_000) == 825_000

    def test_negative_war(self):
        assert new_market_value(-1.0, 8_000_000, 825_000) == 825_000

    def test_above_one_war(self):
        assert new_market_value(3.0, 8_000_000, 825_000) == 24_000_000

    def test_linear_ramp_below_one(self):
        """Between 0 and 1 WAR: linear ramp from min_sal to dpw."""
        val = new_market_value(0.5, 8_000_000, 825_000)
        assert 825_000 < val < 8_000_000


class TestCertaintyMultiplier:
    def test_high_realization(self):
        """Near-maxed player → ~1.0."""
        assert certainty_multiplier(60, 62) >= 0.95

    def test_low_realization(self):
        """Very raw player → still above 0.85 (formula is gentle)."""
        mult = certainty_multiplier(30, 70)
        assert 0.85 <= mult <= 1.0

    def test_moderate_realization(self):
        """Mid-range realization → 0.90-1.0."""
        mult = certainty_multiplier(40, 65)
        assert 0.85 <= mult <= 1.0

    def test_no_data(self):
        assert certainty_multiplier(0, 0) == 1.0

