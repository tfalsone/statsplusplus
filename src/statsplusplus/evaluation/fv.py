"""FV (Future Value) grade calculation.

Pure computation of prospect FV grades and risk labels from composite/ceiling
scores. No DB access, no global state.

Public API:
    calc_fv(ovr, pot, age, bucket, norm_age, ...) -> tuple[int, str]
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from statsplusplus.models.evaluation import EvaluationContext
    from statsplusplus.models.outcome import OutcomeDist

from statsplusplus.evaluation.constants import RISK_CLOSURE_SCALE
from statsplusplus.evaluation.development import closure_at, development_closure

# fv_from_peak_war reads the documented (absolute) ladder for any bucket except RP when no calibrated weights are given;
# pitchers are graded on that one ladder (design §6, P7), so their grade uses this bucket key.
ABSOLUTE_LADDER_BUCKET = "SP"


# ---------------------------------------------------------------------------
# Expected-gap defaults (risk label only; closure comes from the league development rates)
# ---------------------------------------------------------------------------

# Expected gap by age.
EXPECTED_GAP_HITTER_DEFAULT: dict[int, float] = {
    17: 20, 18: 17, 19: 13, 20: 12, 21: 10, 22: 6, 23: 4, 24: 3, 25: 3,
}
EXPECTED_GAP_PITCHER_DEFAULT: dict[int, float] = {
    17: 18, 18: 15, 19: 13, 20: 11, 21: 9, 22: 7, 23: 5, 24: 4, 25: 3,
}

# ---------------------------------------------------------------------------
# FV grade calculation
# ---------------------------------------------------------------------------

def fv_penalty(
    accuracy: str = "N",
    is_pitcher: bool = False,
    contact_l: int = 0,
    contact_r: int = 0,
    stuff_l: int = 0,
    stuff_r: int = 0,
) -> float:
    """Documented FV penalty points: scouting accuracy L −5, weak platoon split −5.

    Weak split = the weaker side (contact for hitters, stuff for pitchers, 20-80)
    at or below 25 with a gap of at least 10.
    """
    pen = 5.0 if accuracy == "L" else 0.0
    lo, hi = (stuff_l, stuff_r) if is_pitcher else (contact_l, contact_r)
    if lo and hi and min(lo, hi) <= 25 and abs(lo - hi) >= 10:
        pen += 5.0
    return pen


def calc_fv_with_dist(
    ovr: int,
    pot: int,
    age: int,
    bucket: str,
    norm_age: int,
    is_pitcher: bool = False,
    accuracy: str = "N",
    contact_l: int = 0,
    contact_r: int = 0,
    stuff_l: int = 0,
    stuff_r: int = 0,
    offensive_ceiling: Optional[int] = None,
    stat_risk_modifier: float = 0.0,
    work_ethic: str = "N",
    intelligence: str = "N",
    closure_table: Optional[dict[int, float]] = None,
    expected_gap_table: Optional[dict[int, float]] = None,
    run_anchor: Optional[dict[str, float]] = None,
    comp_mapping: Optional[dict[str, float]] = None,
    weights: Any = None,
    tool_ovr: Optional[int] = None,
    level: str = "",
    stat_confidence: float = 0.0,
    pitcher_dist: Any = None,
) -> tuple[int, str, float, Optional["OutcomeDist"]]:
    """Compute FV grade, risk label and (hitters) the outcome distribution.

    WAR-based FV with risk label. FV reflects ceiling quality relative to
    MLB position median. Risk captures development probability.

    Args:
        ovr: Current composite score (20-80).
        pot: True ceiling score (20-80).
        age: Player's current age.
        bucket: Positional bucket ("SS", "SP", etc.).
        norm_age: Expected age at current level.
        is_pitcher: Whether this is a pitcher.
        accuracy: Scouting accuracy code ("L" = low).
        contact_l/contact_r: Split contact ratings (for platoon penalty).
        stuff_l/stuff_r: Split stuff ratings (for platoon penalty).
        offensive_ceiling: Offensive ceiling (caps FV for bat-limited players).
        stat_risk_modifier: MiLB stat-based risk adjustment.
        work_ethic: Work ethic code.
        intelligence: Intelligence code.
        closure_table: The league's effective closure by 27 per age, stall and cuts included
            (``development.closure_by_age`` of the league rates); None uses the common prior.
        expected_gap_table: Override expected gap table (from model_weights).
        pitcher_dist: A pitcher prospect's peak-WAR distribution (``pitcher_dist.pitcher_outcome``). Pitchers are graded
            only from it: FV = ladder grade of its mean on the absolute ladder (``FV_TO_PEAK_WAR_DEFAULT`` + sub-40, FV 20
            at ``run_anchor["sat_bot"]``) minus the documented penalties, as hitters (design §6). Required for pitchers.

    Returns:
        Tuple of (fv_grade: int, risk: str, fv_continuous: float, dist), where
        ``dist`` is the outcome distribution (hitter ``OutcomeDist`` or the pitcher's; None on the legacy hitter path).
        fv_grade is rounded to nearest 5 (20-80).
        risk is "Low", "Medium", "High", or "Extreme".
        fv_continuous is the pre-rounding value for surplus interpolation.

    Raises:
        ValueError: for a pitcher without ``pitcher_dist``.
    """
    effective_pot = pot
    gap = max(0, effective_pot - ovr)

    # --- Ceiling-anchored WAR path (hitters) ---------------------------------
    # When run-space calibration is available and this is a hitter, derive the FV
    # grade by PROJECTING FUTURE WAR FROM THE CEILING (potential ratings) and
    # discounting it by the probability of realizing that ceiling, then reading
    # the grade off the FV→WAR ladder. This replaces the composite-anchored
    # formula below (which graded off current composite and let bench/role
    # players ride a modest ceiling to FV 55). Design: docs/fv_war_pipeline_diagnosis.md.
    ceiling_anchored = (
        not is_pitcher
        and bucket not in ("SP", "RP")
        and run_anchor is not None
        and comp_mapping is not None
        and ("slope" in comp_mapping or comp_mapping.get("comp_sd", 0) > 0)
    )
    dist: Any = None
    if is_pitcher or bucket in ("SP", "RP"):
        # --- Pitchers: the development-path distribution on the absolute ladder (pitcher evaluation step 4) ---
        if pitcher_dist is None:
            raise ValueError("pitchers are graded from their outcome distribution (pitcher_dist)")
        from statsplusplus.evaluation.surplus import fv_from_peak_war
        dist = pitcher_dist
        floor = (run_anchor or {}).get("sat_bot")
        # FV 20 sits at the league's (hitter) WAR floor. Where that floor is above the sub-40 ladder's FV-25 WAR
        # (vMLB, PPL), the ladder runs backwards below it; hitters never get there (their saturated WAR stays above
        # sat_bot), relievers can (their own bottom anchor is lower). A mean at or below the floor is FV 20.
        mean = dist.mean_war if floor is None else max(dist.mean_war, float(floor))
        fv = fv_from_peak_war(mean, ABSOLUTE_LADDER_BUCKET, None, war_floor=floor)
    elif ceiling_anchored:
        from statsplusplus.evaluation.outcome_dist import outcome_distribution
        from statsplusplus.evaluation.surplus import fv_from_peak_war

        # The ceiling_anchored guard already proves these are populated.
        assert comp_mapping is not None and run_anchor is not None
        # FV = ladder grade of the MEAN of the shared outcome distribution
        # (design section 0). Floor = pure tool grade (owned ability, stats kept
        # out of the grade); ceiling = the PAC-adjusted true ceiling. The documented
        # ladder (FV_TO_PEAK_WAR_DEFAULT + sub-40) is used at every position because
        # run-space WAR already includes positional value.
        _floor = float(tool_ovr if tool_ovr is not None else ovr)
        params = weights.outcome_prior if weights is not None else None
        dist = outcome_distribution(
            _floor, float(pot), float(age), level or "aaa", bucket, stat_confidence,
            params, comp_mapping, run_anchor, closure_table,
        )
        fv = fv_from_peak_war(
            dist.mean_war, bucket, None, war_floor=run_anchor.get("sat_bot"))
    else:
        # --- Legacy composite-anchored path (hitters without run-space calibration) ---
        # Compute expected peak composite
        if gap <= 3:
            fv = float(ovr)
        else:
            # The measured effective closure already contains stalls and cuts, so it is the share of
            # the gap realized (the former closure x bust-discount product, set to a target by hand).
            closure_tbl = closure_table or development_closure(None, "hitter")
            peak = ovr + gap * closure_at(closure_tbl, age)
            ceil_weight = max(0.0, min(0.5, (effective_pot - 50) / 30.0))
            fv = peak * (1.0 - ceil_weight) + effective_pot * ceil_weight

    # Documented penalties, applied after the base FV on both paths (for hitter
    # prospects: after the distribution-mean grade, so
    # fv_continuous == max(20, fv_from_peak_war(dist.mean_war) - penalties)).
    fv -= fv_penalty(accuracy, is_pitcher, contact_l, contact_r, stuff_l, stuff_r)

    if not ceiling_anchored and dist is None:
        # Composite-scale caps — only meaningful for the legacy composite path.
        # Ceiling cap: FV cannot exceed true_ceiling - 3
        fv = min(fv, effective_pot - 3)
        # Offensive ceiling cap for bat-limited hitters
        if offensive_ceiling is not None and offensive_ceiling < 45 and bucket not in ("SP", "RP"):
            fv = min(fv, 50)

    fv = max(20.0, fv)

    # Snap to nearest 5. fv_continuous already discounts the unrealized ceiling
    # (via the peak = ovr + gap*closure*bust blend and ceil_weight above), so we
    # round consistently regardless of gap. Previously high-gap players were
    # FLOORED (int()) while near-ceiling players were ROUNDED — a second penalty
    # on upside that produced a full-grade cliff between two players 0.1 apart in
    # continuous FV (e.g. a near-ceiling glove-first SS at 54.0 -> 55 vs a
    # high-upside COF at 53.96 -> 50). The gap discount belongs in the continuous
    # value, not the rounding step.
    fv_grade = round(fv / 5) * 5

    # Continuous FV for surplus interpolation
    fv_continuous = fv

    # --- Risk Label ---
    gap = max(0, effective_pot - ovr)
    closure_tbl = closure_table or development_closure(None, "pitcher" if is_pitcher else "hitter")
    closure = min(1.0, closure_at(closure_tbl, age) * RISK_CLOSURE_SCALE)

    if age <= 19:
        base_discount = 0.30
    elif age <= 21:
        base_discount = 0.35
    elif age <= 23:
        base_discount = 0.45
    else:
        base_discount = 0.60

    eg_table = expected_gap_table or (
        EXPECTED_GAP_PITCHER_DEFAULT if is_pitcher else EXPECTED_GAP_HITTER_DEFAULT
    )
    expected_gap = eg_table.get(max(17, min(25, int(age))), 5)
    excess_gap = max(0, gap - expected_gap)
    if excess_gap >= 15:
        gap_scale = 0.70
    elif excess_gap >= 8:
        gap_scale = 0.85
    else:
        gap_scale = 1.00

    char_adj = 0.0
    if work_ethic in ("H", "VH"):
        char_adj += 0.03
    elif work_ethic == "L":
        char_adj -= 0.03
    if intelligence in ("H", "VH"):
        char_adj += 0.02
    elif intelligence == "L":
        char_adj -= 0.02

    dev_confidence = closure * base_discount * gap_scale + char_adj
    dev_confidence = max(0.0, min(1.0, dev_confidence))

    # MiLB stat-based risk modifier
    if stat_risk_modifier:
        dev_confidence = max(0.0, min(1.0, dev_confidence + stat_risk_modifier))

    if gap < 3:
        risk = "Low"
    elif dev_confidence >= 0.40:
        risk = "Low"
    elif dev_confidence >= 0.25:
        risk = "Medium"
    elif dev_confidence >= 0.15:
        risk = "High"
    else:
        risk = "Extreme"

    return fv_grade, risk, fv_continuous, dist


def calc_fv(*args: Any, **kwargs: Any) -> tuple[int, str, float]:
    """``calc_fv_with_dist`` without the distribution: (fv_grade, risk, fv_continuous)."""
    fv_grade, risk, fv_continuous, _ = calc_fv_with_dist(*args, **kwargs)
    return fv_grade, risk, fv_continuous


def compute_performance_adjusted_ceiling(
    true_ceiling: float,
    stat_2080: float,
    player_age: int,
    norm_age: int,
    effective_pa: float,
    tool_only_score: float,
) -> int:
    """Compute performance-adjusted ceiling from MiLB stat signal.

    Adjusts the ceiling up or down based on how the player's level-relative
    production compares to their pure tool composite. Young players get more
    credit for outperformance; older players get penalized more for
    underperformance.

    Args:
        true_ceiling: Ceiling score on 20-80 scale.
        stat_2080: Level-relative production converted to 20-80 scale.
        player_age: Player's current age.
        norm_age: Expected age for a typical player at this level.
        effective_pa: Level-discounted effective PA (sample size).
        tool_only_score: Pure tool composite score.

    Returns:
        Adjusted ceiling, clamped to 20-80.
    """
    if effective_pa < 30 or true_ceiling <= 0:
        return int(true_ceiling)

    signal = (stat_2080 - tool_only_score) / 30.0
    signal = max(-1.0, min(1.0, signal))
    age_context = norm_age - player_age

    if signal > 0:
        age_mult = 1.0 + age_context * 0.15 if age_context > 0 else max(0.4, 1.0 + age_context * 0.20)
    else:
        age_mult = max(0.25, 1.0 - age_context * 0.25) if age_context > 0 else 1.0 + abs(age_context) * 0.15

    sample_confidence = min(1.0, (effective_pa - 30) / 270.0)
    max_adjustment = 6.0
    adjustment = signal * age_mult * sample_confidence * max_adjustment
    adjustment = max(-max_adjustment, min(max_adjustment, adjustment))

    result = true_ceiling + round(adjustment)
    return max(20, min(80, int(result)))


def compute_stat_risk_modifier(
    stat_2080: float,
    player_age: int,
    norm_age: int,
    effective_pa: float,
    tool_only_score: float,
) -> float:
    """Compute risk modifier based on MiLB stat performance.

    Returns a value between -0.12 and +0.12 that adjusts the development
    confidence used in risk label assignment. Positive = reduced risk (player
    is outperforming tools), negative = increased risk.

    Args:
        stat_2080: Level-relative production on 20-80 scale.
        player_age: Player's current age.
        norm_age: Expected age for a typical player at this level.
        effective_pa: Level-discounted effective PA.
        tool_only_score: Pure tool composite score.

    Returns:
        Risk modifier in [-0.12, +0.12].
    """
    if effective_pa < 50:
        return 0.0

    perf_delta = stat_2080 - tool_only_score
    normalized = max(-1.0, min(1.0, perf_delta / 15.0))
    age_context = norm_age - player_age
    sample_factor = min(1.0, (effective_pa - 50) / 200.0)
    base_mod = normalized * 0.08 * sample_factor

    if normalized > 0 and age_context > 0:
        base_mod *= (1.0 + age_context * 0.25)
    elif normalized < 0 and age_context < 0:
        base_mod *= (1.0 + abs(age_context) * 0.20)
    elif normalized < 0 and age_context > 0:
        base_mod *= max(0.2, 1.0 - age_context * 0.30)

    return max(-0.12, min(0.12, base_mod))


# ---------------------------------------------------------------------------
# Positional access premium
# ---------------------------------------------------------------------------

POSITIONAL_ACCESS: dict[str, dict[str, float]] = {
    "SS": {"access_threshold": 50, "base_premium": 2.0, "offense_scale": 0.06},
    "C":  {"access_threshold": 50, "base_premium": 1.5, "offense_scale": 0.05},
    "CF": {"access_threshold": 50, "base_premium": 1.5, "offense_scale": 0.05},
}


def positional_access_premium(
    bucket: str,
    offensive_grade: float,
    defensive_value: float,
    access_threshold: float = 50,
) -> float:
    """Compute positional value premium for premium defensive positions.

    Premium positions (SS, C, CF) get a bonus when the player has sufficient
    defensive ability to stick at the position AND elite offensive production.

    Args:
        bucket: Positional bucket.
        offensive_grade: Offensive composite grade (20-80 scale).
        defensive_value: Defensive rating at the position.
        access_threshold: Minimum defensive value to qualify for premium.

    Returns:
        Premium value (0-5 range, typically 1-3 for qualifying players).
    """
    params = POSITIONAL_ACCESS.get(bucket)
    if params is None:
        return 0.0
    if defensive_value < access_threshold:
        return 0.0
    base_premium = params["base_premium"]
    offense_scale = params["offense_scale"]
    return base_premium + (offensive_grade - 40) * offense_scale


# ---------------------------------------------------------------------------
# Dict-based adapter (legacy calling convention)
# ---------------------------------------------------------------------------


def calc_fv_from_dict(
    p: dict[str, Any],
    scale: str = "1-100",
    ctx: "EvaluationContext | None" = None,
) -> tuple[int, str]:
    """Compute FV for a prospect from a player dict (legacy interface).

    This is a convenience wrapper around calc_fv() for callers that work
    with pre-built player dicts. Mutates p by setting p["_fv_continuous"].

    Args:
        p: Player dict with keys: Ovr, Pot, Age, _bucket, _is_pitcher,
           Acc, Cntct_L, Cntct_R, Stf_L, Stf_R, _offensive_ceiling,
           _stat_risk_modifier, WrkEthic, Int, _norm_age.
        scale: Ratings scale for norm_floor.
        ctx: League evaluation context (calibrated dev curves, run-space
            anchor, FV->WAR tables). None uses the built-in defaults.

    Returns:
        (fv_grade, risk_label) tuple.
    """
    from statsplusplus.config.ratings import norm_floor as _nf

    # Development: the league's measured closure (common prior blended with its own seasons) for
    # both player types; the risk label's expected-gap table stays the documented default.
    raw_rates = ctx.development_rates if ctx is not None else None
    closure_h = development_closure(raw_rates, "hitter")
    closure_p = development_closure(raw_rates, "pitcher")
    expected_gap_h = dict(EXPECTED_GAP_HITTER_DEFAULT)
    expected_gap_p = dict(EXPECTED_GAP_PITCHER_DEFAULT)

    # Run-space anchor + comp_mapping (for the ceiling-anchored hitter path)
    # and the calibrated FV→WAR tables (ModelWeights) for ladder inversion.
    run_anchor = None
    comp_mapping = None
    _weights = None
    if ctx is not None:
        _rs = ctx.run_space or {}
        run_anchor = _rs.get("anchor")
        comp_mapping = _rs.get("comp_mapping")
        _weights = ctx.weights

    ovr = p.get("Ovr") or 0
    pot = p.get("Pot") or 0
    # Pure tool grade (computed 20-80, like composite but WITHOUT the MLB stat
    # blend) — the ceiling-anchored FV uses this for the current-ability floor and
    # the development gap so stats don't move the FV grade. None for leagues/paths
    # without a stored tool_only_score (calc_fv falls back to ovr).
    tool_ovr = p.get("ToolOnly")
    if tool_ovr is not None:
        tool_ovr = int(tool_ovr)
    age = p["Age"]
    bucket = p["_bucket"]
    is_pitcher = bool(p.get("_is_pitcher"))

    accuracy = p.get("Acc", "N")
    contact_l = _nf(p.get("Cntct_L", 0), scale)
    contact_r = _nf(p.get("Cntct_R", 0), scale)
    stuff_l = _nf(p.get("Stf_L", 0), scale)
    stuff_r = _nf(p.get("Stf_R", 0), scale)
    offensive_ceiling = p.get("_offensive_ceiling")
    stat_risk_modifier = p.get("_stat_risk_modifier", 0.0)
    work_ethic = p.get("WrkEthic", "N")
    intelligence = p.get("Int", "N")
    norm_age = p.get("_norm_age", 22)

    closure = closure_p if is_pitcher else closure_h
    expected_gap = expected_gap_p if is_pitcher else expected_gap_h

    fv_grade, risk, fv_continuous, dist = calc_fv_with_dist(
        ovr=ovr, pot=pot, age=age, bucket=bucket, norm_age=norm_age,
        is_pitcher=is_pitcher, accuracy=accuracy,
        contact_l=contact_l, contact_r=contact_r,
        stuff_l=stuff_l, stuff_r=stuff_r,
        offensive_ceiling=offensive_ceiling,
        stat_risk_modifier=stat_risk_modifier,
        work_ethic=work_ethic, intelligence=intelligence,
        closure_table=closure,
        expected_gap_table=expected_gap,
        run_anchor=run_anchor,
        comp_mapping=comp_mapping,
        weights=_weights,
        tool_ovr=tool_ovr,
        level=p.get("_level", ""),
        stat_confidence=float(p.get("_stat_confidence", 0.0)),
        pitcher_dist=p.get("_pitcher_dist"),
    )

    # Mutate player dict (legacy behavior)
    p["_fv_continuous"] = fv_continuous
    p["_outcome_dist"] = dist
    p["_fv_penalty"] = fv_penalty(accuracy, is_pitcher, contact_l, contact_r, stuff_l, stuff_r)

    return fv_grade, risk
