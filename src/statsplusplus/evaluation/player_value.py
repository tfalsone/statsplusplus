"""Player value computation — surplus model for all players.

Computes dollar surplus value from tool ratings, stat history, and contract
context. Smoothly transitions from tool-based projection (prospects) to
stat-based evidence (established MLB players) as track record accumulates.

Design reference: docs/unified_evaluation_design.md

Public API:
    stat_confidence(career_pa, career_ip) -> float
    compute_player_value(fv_continuous, bucket, age, level, ...) -> dict
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Optional

from statsplusplus.evaluation.arb import arb_salary, arb_salary_perpetual
from statsplusplus.evaluation.development import (
    GrowthRates, closure_between, development_ages, development_end_age,
)
from statsplusplus.evaluation.constants import (
    ARB_OVR_MAX,
    ARB_OVR_MIN,
    ARB_WAR_TO_OVR_BASE,
    ARB_WAR_TO_OVR_SLOPE,
    USAGE_APPLIED,
    PROSPECT_DISCOUNT_RATE,
    STAT_CONFIDENCE_PA_FULL,
    STAT_CONFIDENCE_IP_FULL,
    STAT_CONFIDENCE_PA_MIN,
    STAT_CONFIDENCE_IP_MIN,
    STAT_CONFIDENCE_EXPONENT,
    PROSPECT_MAX_AGE,
    PROSPECT_STAT_CONFIDENCE,
    DEVELOPMENT_ROOM_SC_LO,
    DEVELOPMENT_ROOM_SC_HI,
    STAT_WAR_WEIGHT_PA_FULL,
    STAT_WAR_WEIGHT_IP_FULL,
    STAT_WAR_WEIGHT_EXPONENT,
    STAT_WAR_WEIGHT_CAP,
    STAT_WAR_WEIGHT_CAP_RP,
    STAT_WAR_WEIGHT_PA_MIN,
    STAT_WAR_WEIGHT_IP_MIN,
    NEAR_MAXED_REALIZATION_THRESHOLD,
    NEAR_MAXED_DENOMINATOR,
    OPTION_VALUE_FV_FLOOR,
    OPTION_VALUE_FV_FULL,
    OPTION_VALUE_GAP_DIVISOR,
    OPTION_VALUE_YOUTH_PIVOT,
    OPTION_VALUE_YOUTH_RANGE,
    OPTION_VALUE_MULTIPLIER,
    ModelWeights,
)
from statsplusplus.evaluation.surplus import (
    age_adjusted_discount,
    fv_from_peak_war,
    certainty_multiplier,
    market_value,
    peak_war_from_fv,
    scarcity_multiplier,
)
from statsplusplus.models.outcome import EmpiricalOutcomeDist
from statsplusplus.models.arb import ArbFit
from statsplusplus.models.pitcher_runs import PitcherWarPath
from statsplusplus.evaluation.war import aging_mult, peak_war_from_score
from statsplusplus.utils.positions import (
    POSITIONAL_WAR_ADJUSTMENTS,
    YEARS_TO_MLB,
)


# ---------------------------------------------------------------------------
# Stat confidence
# ---------------------------------------------------------------------------

# Thresholds for full confidence (stat projection fully trusted)
_PA_FULL_CONFIDENCE: float = STAT_CONFIDENCE_PA_FULL
_IP_FULL_CONFIDENCE: float = STAT_CONFIDENCE_IP_FULL

# Minimum PA/IP to register any stat signal at all
_PA_MIN_SIGNAL: int = STAT_CONFIDENCE_PA_MIN
_IP_MIN_SIGNAL: float = STAT_CONFIDENCE_IP_MIN

# Power curve exponent — >1.0 makes the ramp concave (less weight to small samples)
# At 1.4: 50 PA=8%, 100 PA=22%, 200 PA=47%, 300 PA=71%, 400 PA=100%
_CONFIDENCE_EXPONENT: float = STAT_CONFIDENCE_EXPONENT


def stat_confidence(career_pa: int, career_ip: float) -> float:
    """Compute confidence in MLB stat-based projection.

    Returns a value between 0.0 (pure tool-based projection) and 1.0
    (pure stat-based projection) based on accumulated MLB playing time.

    Uses the larger of the PA-based and IP-based confidence (for two-way
    players or players who have both, the stronger signal wins).

    The ramp uses a power curve (exponent 1.4) above the minimum signal
    threshold. This gives less weight to small samples than a linear ramp:
    - 50 PA/15 IP: barely registers (~5-8%)
    - 150 PA/50 IP: meaningful but modest (~25-30%)
    - 300 PA/100 IP: strong signal (~65-70%)
    - 400 PA/120 IP: full confidence (1.0)

    Args:
        career_pa: Total career MLB plate appearances.
        career_ip: Total career MLB innings pitched.

    Returns:
        Float in [0.0, 1.0].
    """
    # PA-based confidence (hitters, or pitchers who also bat)
    if career_pa >= _PA_MIN_SIGNAL:
        pa_conf = min(1.0, (career_pa / _PA_FULL_CONFIDENCE) ** _CONFIDENCE_EXPONENT)
    else:
        pa_conf = 0.0

    # IP-based confidence (pitchers)
    if career_ip >= _IP_MIN_SIGNAL:
        ip_conf = min(1.0, (career_ip / _IP_FULL_CONFIDENCE) ** _CONFIDENCE_EXPONENT)
    else:
        ip_conf = 0.0

    return float(max(pa_conf, ip_conf))


def development_room_weight(sc: float) -> float:
    """Share of the development projection the year path takes at stat confidence ``sc``: 0 up to
    ``DEVELOPMENT_ROOM_SC_LO``, 1 from ``DEVELOPMENT_ROOM_SC_HI``, linear between (centred on the old 0.1 switch;
    finalization STATUS 3zz). Outside the window it equals the old step, so those players price as before."""
    if sc <= DEVELOPMENT_ROOM_SC_LO:
        return 0.0
    if sc >= DEVELOPMENT_ROOM_SC_HI:
        return 1.0
    return (sc - DEVELOPMENT_ROOM_SC_LO) / (DEVELOPMENT_ROOM_SC_HI - DEVELOPMENT_ROOM_SC_LO)


def stat_war_weight(career_pa: int, career_ip: float, cap: float = STAT_WAR_WEIGHT_CAP) -> float:
    """Weight given to the MLB stat-WAR sample when blending with the tool-based
    WAR projection (``compute_player_value`` Step 2).

    DISTINCT from ``stat_confidence``: that fades prospect discounts and the
    FV→composite tool projection 0→1 as a player establishes himself (a proven
    veteran should shed all prospect treatment). This, instead, answers a
    narrower question — how much should a noisy MLB WAR sample OVERRIDE the
    tool-based projection? A next-season hold-out (hitters AND pitchers, all
    leagues) showed the tool projection beats the WAR sample at every sample
    size, and the optimal stat weight asymptotes to a modest cap, never 1.0. So
    this ramp is slow and **capped**: ~0.12 at 333 PA / 100 IP, ~0.25 at 600 PA /
    ~210 IP, plateauing at ``cap``.

    ``cap`` is the plateau the ramp approaches. Default 0.30 (hitters and
    starting pitchers). Relievers pass ``STAT_WAR_WEIGHT_CAP_RP`` (0.35): set by the pitcher evaluation step 7
    review hold-out, where the reliever tool WAR (now from the run spine) predicts next season weakly enough that a
    larger share of the record helps.

    Uses the larger of the PA- and IP-based weights (two-way / dual-signal).
    """
    if career_pa >= STAT_WAR_WEIGHT_PA_MIN:
        pa_w = cap * min(1.0, (career_pa / STAT_WAR_WEIGHT_PA_FULL) ** STAT_WAR_WEIGHT_EXPONENT)
    else:
        pa_w = 0.0
    if career_ip >= STAT_WAR_WEIGHT_IP_MIN:
        ip_w = cap * min(1.0, (career_ip / STAT_WAR_WEIGHT_IP_FULL) ** STAT_WAR_WEIGHT_EXPONENT)
    else:
        ip_w = 0.0
    return float(max(pa_w, ip_w))


# ---------------------------------------------------------------------------
# WAR ramp for pre-peak players in the unified model
# ---------------------------------------------------------------------------

# Year-by-year ramp for players still developing. Represents the fraction of
# peak WAR they're expected to produce in each year of team control.
# For established players (stat_confidence ~1.0), the aging curve alone applies.
# For prospects, this ramp models the typical development arc from debut.
_UNIFIED_WAR_RAMP: dict[int, float] = {
    1: 0.60,  # Debut year — partial, adjusting
    2: 0.80,  # Second year — establishing
    3: 0.90,  # Third year — approaching peak
    4: 1.00,  # Peak
    5: 1.00,  # Peak
    6: 1.00,  # Peak (aging curve handles decline)
}


# ---------------------------------------------------------------------------
# Level aliases for years-to-MLB lookup
# ---------------------------------------------------------------------------

_LEVEL_ALIAS: dict[str, str] = {
    "aaa": "AAA", "aa": "AA", "a": "A", "a-short": "A-Short",
    "usl": "USL", "dsl": "DSL", "intl": "Intl", "mlb": "MLB",
    "draft": "DSL", "rookie": "USL", "college": "DSL", "hs": "DSL",
}


# ---------------------------------------------------------------------------
# Unified surplus calculation
# ---------------------------------------------------------------------------

def usage_factor(weights: Optional[ModelWeights], bucket: str) -> float:
    """The league's usage factor for this bucket's role (``data.usage_factor``): the share of its priced season a regular is
    expected to play, zero seasons included. Hitters only (``USAGE_APPLIED``): the pitchers' priced basis already averages pitchers
    who pitched. 1.0 without a calibrated ``USAGE_FACTOR`` (a league not yet recalibrated)."""
    raw = weights.get("USAGE_FACTOR") if weights is not None else None
    role = "SP" if bucket == "SP" else "RP" if bucket == "RP" else "H"
    node = raw.get(role) if isinstance(raw, dict) and role in USAGE_APPLIED else None
    return min(1.0, float(node["u"])) if isinstance(node, dict) and node.get("u") is not None else 1.0


def established_year_values(
    sp: list[float],
    kinds: list[str],
    buyout_pv: list[float],
    mult: float,
    guaranteed_mult: Optional[float] = None,
) -> list[float]:
    """Each year's stored surplus for an established player, by the option the team holds on that year (§6f).

    ``sp`` is the year's present-value surplus (market value minus salary), ``kinds`` is "G" (guaranteed: a signed
    year, the current season, a player option), "T" (team option) or "A" (arbitration / pre-arb), ``buyout_pv`` the
    present value of a team option year's buyout, ``mult`` the development x certainty x scarcity (x option) multiplier,
    and ``guaranteed_mult`` the multiplier applied to positive guaranteed-year blocks (defaults to ``mult`` when None;
    ``compute_player_value`` passes the non-scarcity multiplier so positive guaranteed blocks exclude ``scar_mult``).

    - Guaranteed years are one block. Their total counts as ``guaranteed_mult`` x total when positive and unscaled
      (1.0x) when negative (a liability is certain). Each year in the block takes the same factor, so the years sum
      to the block even when they mix signs.
    - A team option year counts ``mult`` x surplus when positive, else at worst minus its buyout (the team declines).
    - An arbitration / pre-arb year counts ``mult`` x max(surplus, 0) (non-tender or release).
    """
    block = sum(s for s, k in zip(sp, kinds) if k == "G")
    g_mult = mult if guaranteed_mult is None else guaranteed_mult
    g_scale = g_mult if block > 0 else 1.0
    out: list[float] = []
    for s, k, b in zip(sp, kinds, buyout_pv):
        if k == "G":
            out.append(s * g_scale)
        elif k == "T":
            out.append(s * mult if s > 0 else max(s, -b))
        else:
            out.append(mult * max(s, 0.0))
    return out


def compute_player_value(
    # Tool-based inputs
    fv_continuous: float,
    bucket: str,
    age: int,
    level: str,
    composite: int,
    ceiling: int,
    # Stat-based inputs
    career_pa: int = 0,
    career_ip: float = 0.0,
    stat_war: Optional[float] = None,
    # Control/contract inputs
    years_control: int = 6,
    salaries: Optional[list[Optional[int]]] = None,
    pre_arb_years: int = 3,
    # League context
    dpw: int = 7_000_000,
    min_sal: int = 840_000,
    perpetual_arb: bool = False,
    perp_model: Optional[dict[str, Any]] = None,
    career_war_start: float = 0.0,
    weights: Optional[ModelWeights] = None,
    # Evaluation modifiers
    def_rating: Optional[int] = None,
    scarcity_table: Optional[Mapping[int, float]] = None,
    facet_runs: Optional[dict[str, float]] = None,
    dev_pace: float = 1.0,
    neutralize_prospect_risk: bool = False,
    development_rates: Optional[Mapping[int, GrowthRates]] = None,
    point_war: Optional[float] = None,
    pitcher_war: Optional[PitcherWarPath] = None,
    arb_fit: Optional[ArbFit] = None,
    war_floor: Optional[float] = None,
    floor_war: Optional[float] = None,
    score_war: Optional[Callable[[float], float]] = None,
    tool_score: Optional[float] = None,
    year_kinds: Optional[list[Optional[str]]] = None,
    option_buyouts: Optional[list[int]] = None,
    season_shift: int = 0,
    year0_share: float = 1.0,
) -> dict[str, Any]:
    """Compute unified surplus for any player.

    Single entry point that handles pure prospects, crossover players, and
    established MLB veterans through a smooth stat_confidence gradient.

    Salary projection:
        If `salaries` is provided, uses those directly (for players on known contracts).
        If `salaries` is None, estimates salary schedule: pre-arb years at min_sal,
        then arb escalation based on projected WAR.

    Args:
        fv_continuous: Continuous FV grade (pre-rounding), read on the one FV -> WAR ladder (``peak_war_from_fv``). Drives tool-based WAR.
        bucket: Positional bucket ("SS", "SP", "RP", etc.).
        age: Player's current age.
        level: Current level string ("MLB", "AAA", "AA", etc.).
        composite: Current composite score (20-80).
        ceiling: True ceiling score (20-80).
        career_pa: Career MLB plate appearances.
        career_ip: Career MLB innings pitched.
        stat_war: Peak WAR from stat history (None if no qualifying MLB stats).
        years_control: Estimated remaining years of team control.
        salaries: Known salary schedule (len >= years_control). If None, estimated; a None entry estimates that
            year (a one-year arbitration deal: its known salary, then the projected arbitration years).
        development_rates: The league's per-age growth / revision (``development_ages``) for this
            player's type: the one development source. None uses the common prior.
        pre_arb_years: Years of pre-arb control remaining (for salary estimation). Negative for a player already in
            arbitration (``arb.arb_year_offset``: 3 minus service), so path year y is arbitration year
            ``y - pre_arb_years + 1``.
        dpw: Dollars per WAR for this league.
        min_sal: League minimum salary.
        perpetual_arb: Whether this is a perpetual arb league.
        perp_model: Perpetual arb model parameters (the league's calibrated ``ARB_SALARY_MODEL``; None uses the
            defaults).
        career_war_start: The player's career MLB WAR before the path (perpetual arbitration prices each year on
            career WAR to date: this plus the projected path so far).
        weights: Calibrated model weights.
        def_rating: Defensive potential rating (for scarcity adjustment).
        scarcity_table: Override scarcity table.
        neutralize_prospect_risk: Skip the prospect development discount,
            certainty multiplier and option premium (set to 1.0), and price the FV's
            own ladder WAR (no stat-confidence lerp or near-maxed blend toward the
            composite -> WAR table). Used when the risk is carried by an outcome
            distribution instead (``compute_prospect_expected_value``).
        war_floor: WAR at FV 20 (the league's run-space saturation bottom) for the FV -> WAR
            step; must match the floor the FV was read with. None = the default ladder floor.
        floor_war: With ``neutralize_prospect_risk``: the outcome distribution's floor WAR (the chain WAR of the
            current ratings). The year path's development projection then runs on the chain, from this WAR toward
            the point's own peak WAR. None keeps the composite -> WAR table projection.
        point_war: Price this peak WAR directly (one point of a pitcher prospect's development-path distribution,
            pitcher evaluation step 5). It replaces the tool projection: no FV ladder, no composite blend, no
            near-maxed blend, no reliever tool-WAR cap and no composite development projection (the distribution
            already holds development). None (every other caller) keeps the FV-based projection.
        pitcher_war: An established pitcher's spine WAR path (pitcher evaluation step 7): ``now`` replaces the
            composite -> WAR table as the tool projection, and the development projection reads ``at(age)`` (each
            tool closing its own gap) instead of growing the composite. None keeps the composite projection.
        arb_fit: The league's arbitration fit for this player's type (``data.arb_fit``: pitchers, step 7 review, one curve for
            starters and relievers; hitters, Phase 4): his arbitration years are priced on his peak WAR with it. None
            (perpetual-arbitration leagues, a league without contracts) keeps ``arb.arb_salary``.
        score_war: Hitters: the league's anchor chain from a 20-80 score to WAR (``outcome_dist.score_to_war`` at the
            player's bucket; the mapping FV and the outcome points use). The tool WAR then comes from ``tool_score`` (the
            current tool ratings) through it, and the development projection grows the composite on it (finalization
            STATUS 3pp-3ww, item 1). None (no run-space calibration) keeps the default OVR -> WAR table. Pitchers ignore it.
        tool_score: The hitter's current tool-only score (``tool_only``); None uses ``composite``.
        year_kinds: Per path year of a known contract: ``"team"`` / ``"vesting"`` / ``"player"`` for an option year, None for
            a guaranteed year (see ``established_year_values``). None = every known salary is guaranteed.
        option_buyouts: Per path year, the buyout paid when a team option year is declined (0 elsewhere).
        season_shift: A player at the MLB level whose path starts ``season_shift`` seasons after the current one (1 once
            the regular season is over: the finished season counts for nothing). Ages and development start there;
            the time discount does not (the path is priced as of the start of that season). Ignored below MLB.
        year0_share: Share of the current regular season still to be played (``data.season_clock``). It weights year 0
            (value, salary, surplus and the WAR shown) of a player at the MLB level whose path starts now. 1.0 = no
            pro-rating (spring, a prospect whose path starts later, or after the season: ``season_shift`` covers that).

    Returns:
        Dict with stat_confidence, tool_war, stat_war, peak_war, surplus,
        surplus_yr1, breakdown, dev_discount, certainty_mult, scarcity_mult,
        years_control, years_to_mlb.
    """
    sc = stat_confidence(career_pa, career_ip)

    # --- Step 1: Tool-based WAR projection ---
    # For prospects (low stat_confidence), FV-based projection is correct —
    # FV encodes development probability and ceiling quality.
    # For established players (high stat_confidence), composite-based projection
    # is more appropriate — it reflects current proven ability.
    # Blend the two tool projections by stat_confidence.
    fv_war = peak_war_from_fv(fv_continuous, bucket, weights, war_floor=war_floor)
    hitter_chain = score_war if bucket not in ("SP", "RP") else None
    if hitter_chain is not None:
        # Item 1 (finalization STATUS 3ww): a hitter's tool WAR from his current tool ratings through the anchor chain
        # (composite_to_runs -> runs_to_war -> saturate_war), not the survivor-fitted COMPOSITE_TO_WAR table.
        composite_war = float(hitter_chain(tool_score if tool_score is not None else composite))
    else:
        # No chain (pitchers, a league without run-space calibration): the OVR -> WAR table. COMPOSITE_TO_WAR is
        # calibrate report output only and is not read on the valuation path.
        composite_war = peak_war_from_score(composite, bucket, weights, composite_table=False)
    # No FV (fv_continuous <= 0, established player): the ladder floor is not a
    # projection, so use composite WAR alone rather than blending it in.
    # Established pitchers (pitcher evaluation step 7): the run spine at the current ratings replaces the composite ->
    # WAR table (no clamp; PBABIP and role included).
    if pitcher_war is not None and point_war is None:
        composite_war = pitcher_war.now
    # An outcome-distribution point (neutralize_prospect_risk) is priced at its own chain WAR: the distribution already
    # holds the development gap and the stat confidence (which fades p_bust), so neither the stat-confidence lerp nor the
    # near-maxed blend toward the composite -> WAR table applies (finalization STATUS 3cc / 3dd, item 6).
    if fv_continuous > 0 and neutralize_prospect_risk:
        tool_war = fv_war
    else:
        tool_war = _lerp(fv_war, composite_war, sc) if fv_continuous > 0 else composite_war
    if point_war is not None:
        tool_war = float(point_war)

    # Near-maxed prospect blend: when a player has nearly reached their ceiling
    # (realization > 70%), blend FV-based peak WAR toward composite-based WAR.
    # This prevents near-maxed average players from projecting as if they have
    # elite upside remaining. Not on an outcome-distribution point (see above).
    if ceiling > 0 and sc < 0.5 and point_war is None and not neutralize_prospect_risk:
        _nm_threshold = weights.get_param("NEAR_MAXED_REALIZATION_THRESHOLD", NEAR_MAXED_REALIZATION_THRESHOLD) if weights else NEAR_MAXED_REALIZATION_THRESHOLD
        _nm_denom = weights.get_param("NEAR_MAXED_DENOMINATOR", NEAR_MAXED_DENOMINATOR) if weights else NEAR_MAXED_DENOMINATOR
        realization = composite / ceiling
        if realization > _nm_threshold and composite_war < fv_war:
            blend_w = max(0.0, (realization - _nm_threshold) / _nm_denom) ** 2
            tool_war = tool_war * (1 - blend_w) + composite_war * blend_w

    # RP cap: cap RP tool_war at the FV-based maximum so the composite blend
    # can't inflate RP projections beyond what the FV grade system intends.
    # Formerly gated on sc < 0.75, on the premise that established RPs were
    # "driven by stat_war" so the cap wasn't needed. That premise is gone: the
    # capped stat-WAR blend (below) now leaves even established RPs leaning
    # ~85% on tool_war, so the cap must apply at ALL stat_confidence.
    if bucket == "RP" and fv_continuous > 0 and point_war is None:
        tool_war = min(tool_war, peak_war_from_fv(min(fv_continuous, 50.0), bucket, weights, war_floor=war_floor))

    # --- Step 2: Blend WAR projections ---
    # The noisy MLB WAR sample only MODESTLY overrides the tool projection — it
    # never dominates, because a next-season-WAR hold-out (hitters AND pitchers,
    # all leagues) showed tools predict future WAR better at every sample size.
    # `stat_war_weight` ramps slowly to a cap: 0.30 for hitters and starting
    # pitchers, 0.35 for relievers (pitcher evaluation step 7 review: per-league hold-out with the spine tool WAR).
    # This fixes both the undervalued
    # good hitter off a third of a season (Jim Dunn) and good relievers crushed
    # off 40-50 noisy IP (Session 98/108).
    if stat_war is not None:
        cap = STAT_WAR_WEIGHT_CAP_RP if bucket == "RP" else STAT_WAR_WEIGHT_CAP
        sw = stat_war_weight(career_pa, career_ip, cap=cap)
        if sw > 0.0:
            peak_war = (1.0 - sw) * tool_war + sw * stat_war
        else:
            peak_war = tool_war
    else:
        peak_war = tool_war

    # --- Step 3: Determine years-to-MLB (for prospects not yet at MLB) ---
    shift = int(season_shift) if level.upper() == "MLB" else 0
    if level.upper() == "MLB":
        years_out = float(shift)
    else:
        # For amateur/draft/low-level players, use composite to estimate
        # effective level (same logic as prospect_surplus).
        effective_level = level
        if level.lower() in ("draft", "dsl", "intl", "college", "hs", "rookie", "usl"):
            if composite >= 50:
                effective_level = "AAA"
            elif composite >= 42:
                effective_level = "AA"
            elif composite >= 35:
                effective_level = "A"
            else:
                effective_level = "A-Short"
        lookup = _LEVEL_ALIAS.get(effective_level.lower(), effective_level)
        years_out = YEARS_TO_MLB.get(lookup.lower(), 3.0)

    # --- Step 4: Compute evaluation discounts (fading with stat_confidence) ---
    raw_dev_discount = age_adjusted_discount(level, age, ovr=composite)
    raw_cert_mult = certainty_multiplier(composite, ceiling)
    effective_scarcity_table = (
        scarcity_table if scarcity_table is not None
        else (weights.scarcity_mult if weights is not None else None)
    )
    scar_mult = scarcity_multiplier(
        float(ceiling), bucket=bucket,
        def_rating=def_rating, scarcity_table=effective_scarcity_table,
    )

    # Fade prospect-style discounts as stat evidence accumulates
    effective_dev_discount = _lerp(raw_dev_discount, 1.0, sc)
    effective_cert_mult = _lerp(raw_cert_mult, 1.0, sc)
    if neutralize_prospect_risk:
        effective_dev_discount = effective_cert_mult = 1.0

    # Option value: young prospects with significant ceiling-composite gaps
    # have upside optionality — they might develop beyond their FV projection.
    # This adds a premium that scales with youth and gap size, fading with
    # stat_confidence (established players don't get upside premium).
    # Scaled by FV: full premium at FV 55+, reduced at FV 45-50, none below 45.
    option_mult = 1.0
    if sc < 0.5 and ceiling > composite and not neutralize_prospect_risk:
        _ov_fv_floor = weights.get_param("OPTION_VALUE_FV_FLOOR", OPTION_VALUE_FV_FLOOR) if weights else OPTION_VALUE_FV_FLOOR
        _ov_fv_full = weights.get_param("OPTION_VALUE_FV_FULL", OPTION_VALUE_FV_FULL) if weights else OPTION_VALUE_FV_FULL
        _ov_gap_div = weights.get_param("OPTION_VALUE_GAP_DIVISOR", OPTION_VALUE_GAP_DIVISOR) if weights else OPTION_VALUE_GAP_DIVISOR
        _ov_youth_pivot = int(weights.get_param("OPTION_VALUE_YOUTH_PIVOT", OPTION_VALUE_YOUTH_PIVOT)) if weights else OPTION_VALUE_YOUTH_PIVOT
        _ov_youth_range = weights.get_param("OPTION_VALUE_YOUTH_RANGE", OPTION_VALUE_YOUTH_RANGE) if weights else OPTION_VALUE_YOUTH_RANGE
        _ov_mult = weights.get_param("OPTION_VALUE_MULTIPLIER", OPTION_VALUE_MULTIPLIER) if weights else OPTION_VALUE_MULTIPLIER

        fv_scale = max(0.0, min(1.0, (fv_continuous - _ov_fv_floor) / (_ov_fv_full - _ov_fv_floor)))
        gap_pct = min(1.0, (ceiling - composite) / _ov_gap_div)
        youth_factor = max(0.0, min(1.0, (_ov_youth_pivot - age) / _ov_youth_range))
        option_mult = 1.0 + gap_pct * youth_factor * _ov_mult * fv_scale * (1.0 - sc * 2)

    # --- Step 5: Project year-by-year WAR and surplus ---
    rows: list[dict[str, Any]] = []
    full_wars: list[float] = []      # per year, before the year 0 share (the arbitration pricing reads the full seasons)
    full_sals: list[float] = []
    exact: list[tuple[float, float, float, float, float]] = []   # unrounded (war, value, salary, surplus, war_rate) per year
    total_surplus = 0.0
    use_known_salaries = salaries is not None and len(salaries) >= years_control

    # Development projection: for players who have not reached the end of development (measured from the
    # league rates, not a fixed age) and have room to grow, project composite growth toward the ceiling by the
    # expected share of the gap the league's rates close. This is the same development model FV uses.
    dev_ages = development_rates if development_rates is not None else development_ages(
        None, "pitcher" if bucket in ("SP", "RP") else "hitter")
    end_age = development_end_age(dev_ages)
    # Only apply development projection for players who are already
    # producing near their projection level (composite WAR >= 60% of peak WAR).
    # This prevents the projection from dragging down prospects whose composite
    # is still low but whose FV correctly encodes their expected outcome.
    dev_gap = pitcher_war.gap if pitcher_war is not None else float(ceiling - composite)
    # An outcome-distribution point with its chain floor (``floor_war``) develops on the chain: from the floor WAR
    # toward the point's own WAR, so the year path reads the same WAR as peak_war and FV (STATUS 3ee Step 1). Without it
    # (established players, single-path callers) the composite -> WAR table projection is kept.
    chain_dev = neutralize_prospect_risk and floor_war is not None and pitcher_war is None
    start_war = float(floor_war) if chain_dev and floor_war is not None else composite_war
    # Need some stat evidence to justify the growth projection: phased in over the stat-confidence window
    # (``development_room_weight``) instead of switching on at 0.1 (finalization STATUS 3zz, the graduation cliff).
    room_w = development_room_weight(sc)
    has_development_room = (
        dev_gap > 0
        and (age + years_out) < end_age
        and room_w > 0.0
        and start_war >= peak_war * 0.6  # Already producing meaningfully
        and point_war is None  # a distribution point is already a peak outcome
    )

    usage_u = usage_factor(weights, bucket)
    # Established players owe their guaranteed money (§6f). A prospect keeps the $0 floor whether or not he has a signed
    # contract: an outcome-distribution point, or (without a distribution) a player the app counts as a prospect (graded,
    # stat confidence < 0.5, age <= 25: the ``prospect_fv`` cut). Anyone else is established with stat confidence >= 0.5,
    # or with known salaries (a 29-year-old minor leaguer on a signed deal is owed it).
    is_prospect = fv_continuous > 0 and sc < PROSPECT_STAT_CONFIDENCE and age <= PROSPECT_MAX_AGE
    established_contracts = (not neutralize_prospect_risk and point_war is None and not is_prospect
                             and (sc >= PROSPECT_STAT_CONFIDENCE or use_known_salaries))
    year_kind: list[str] = []           # per path year: "G" guaranteed, "T" team option, "A" arbitration / pre-arb
    year_buyout_pv: list[float] = []    # present value of a team option year's buyout
    for yr in range(years_control):
        ctrl_year = yr + 1
        player_age = age + years_out + yr
        time_discount = (1 - PROSPECT_DISCOUNT_RATE) ** (years_out - shift + yr)
        # Year 0 of a player already in the majors is the season in progress: only its unplayed part is still worth
        # anything (value and salary alike). Every other year, and any year 0 that starts later, counts in full.
        share = year0_share if (yr == 0 and level.upper() == "MLB" and shift == 0) else 1.0

        # WAR projection for this year
        # Development ramp: a prospect's climb to peak production over control
        # years. P3 — dev_pace shifts WHERE on the ramp this year lands: a fast
        # developer (dev_pace>1) reaches peak sooner (effective year advanced),
        # a stalled one (dev_pace<1) later. TIMING only — the peak (ceiling) is
        # unchanged. Neutral (dev_pace=1) leaves the ramp as-is. Fades with sc.
        if dev_pace != 1.0 and sc < 0.9:
            eff_ctrl_year = 1.0 + (ctrl_year - 1.0) * dev_pace
            # interpolate the ramp at the (fractional) effective year
            lo = int(eff_ctrl_year)
            frac = eff_ctrl_year - lo
            r_lo = _UNIFIED_WAR_RAMP.get(lo, 1.0)
            r_hi = _UNIFIED_WAR_RAMP.get(lo + 1, 1.0)
            ramp = r_lo + (r_hi - r_lo) * frac
        else:
            ramp = _UNIFIED_WAR_RAMP.get(ctrl_year, 1.0)
        effective_ramp = _lerp(ramp, 1.0, sc)  # Established players skip the ramp

        # Development growth: project composite toward ceiling for pre-peak players.
        # P2: growth follows the age-based BAT development curve (prospect
        # development is bat-driven — it grows latest/most) rather than a flat
        # linear ramp. P3: the rate is scaled by dev_pace (a clamped dev_speed
        # modifier — a fast developer closes the gap sooner; TIMING only, the
        # ceiling is unchanged). Fades with stat_confidence.
        if has_development_room and sc < 0.9:
            # Share of the gap the league's rates close between now and this control year's age;
            # dev_pace shifts the timing (fast developers sooner), the ceiling is unchanged.
            if pitcher_war is not None:
                # Per-tool development (step 7): each tool closes its own gap at the league's per-tool rates.
                projected_war = pitcher_war.at(player_age)
            else:
                progress = min(1.0, closure_between(dev_ages, age + years_out - shift, player_age) * dev_pace)
                if chain_dev:
                    projected_war = start_war + (peak_war - start_war) * progress
                else:
                    projected_composite = composite + (ceiling - composite) * progress
                    projected_war = (float(hitter_chain(projected_composite)) if hitter_chain is not None
                                     else peak_war_from_score(projected_composite, bucket, weights, composite_table=False))
            # Blend development projection with base peak_war projection
            dev_weight = (1.0 - sc) * min(1.0, dev_gap / 20.0) * room_w
            year_war = _lerp(peak_war, projected_war, dev_weight)
        else:
            year_war = peak_war

        # Aging: per-facet when the run-space facet split is available (hitters),
        # else the whole-player bucket curve (pitchers / fallback). Per-facet
        # ages baserunning/defense faster than the bat (spec: per-facet-aging).
        if facet_runs and bucket not in ("SP", "RP"):
            from statsplusplus.evaluation.facet_runs import facet_aging_mult
            _age_mult = facet_aging_mult(
                player_age,
                facet_runs.get("bat_runs", 0.0),
                facet_runs.get("baserunning_runs", 0.0),
                facet_runs.get("fielding_runs", 0.0),
            )
        else:
            _age_mult = aging_mult(player_age, bucket, weights)

        # war_rate: full-season talent WAR this year (development + aging, no ramp).
        # The ramp is a playing-time term and applies to the realized ``war`` only.
        war_rate = max(0.0, year_war * _age_mult)
        war = year_war * effective_ramp * _age_mult * usage_u
        war = max(0.0, war)

        # Market value (time-discounted)
        mkt_val = market_value(war, dpw, min_sal) * time_discount

        # Salary estimation
        known_salary = salaries[yr] if use_known_salaries and salaries is not None else None
        if known_salary is not None:
            salary = known_salary
        elif perpetual_arb:
            cum_war = career_war_start + sum(round(w, 2) for w in full_wars) + war
            salary = arb_salary_perpetual(
                int(player_age), war, dpw, min_sal,
                career_war=cum_war, model=perp_model,
            )
        elif yr < pre_arb_years:
            salary = min_sal
        else:
            # Arb salary estimation from projected WAR
            arb_yr = yr - pre_arb_years + 1
            arb_ovr = max(
                ARB_OVR_MIN,
                min(ARB_OVR_MAX, int(peak_war / ARB_WAR_TO_OVR_SLOPE + ARB_WAR_TO_OVR_BASE)),
            )
            if arb_fit is not None:
                # The league's contract fit on WAR (pitchers: step 7 review, one curve for both roles; hitters: Phase 4), never a cut.
                prior_sal = round(full_sals[-1]) if full_sals else min_sal
                salary = max(arb_fit.salary(peak_war * usage_u, arb_yr, min_sal, bucket), prior_sal if arb_yr > 1 else min_sal)
            elif arb_yr == 1:
                salary = arb_salary(arb_ovr, bucket, 1, min_sal, min_sal)
            else:
                prior_sal = round(full_sals[-1]) if full_sals else min_sal
                salary = arb_salary(arb_ovr, bucket, arb_yr, prior_sal, min_sal)

        full_wars.append(war)
        full_sals.append(salary)
        surplus = (mkt_val - salary * time_discount) * share
        mkt_val *= share
        salary_w = salary * share
        war *= share
        total_surplus += surplus
        if known_salary is None:
            year_kind.append("A")          # arbitration or pre-arb: not yet signed
            year_buyout_pv.append(0.0)
        else:
            opt = year_kinds[yr] if year_kinds is not None and yr < len(year_kinds) else None
            # A team (or vesting) option is declined when it loses money; a player option is guaranteed (a released
            # player is still paid the option), as is the current season, whatever the contract's flags say.
            is_team_opt = yr > 0 and opt in ("team", "vesting")
            year_kind.append("T" if is_team_opt else "G")
            year_buyout_pv.append(
                float(option_buyouts[yr]) * time_discount
                if is_team_opt and option_buyouts is not None and yr < len(option_buyouts) else 0.0)

        rows.append({
            "control_year": ctrl_year,
            "player_age": round(player_age, 1),
            "war": round(war, 2),
            "market_value": round(mkt_val),
            "salary": round(salary_w),
            "surplus": round(surplus),
        })
        exact.append((war, mkt_val, salary_w, surplus, war_rate))

    # --- Step 6: Apply evaluation multipliers ---
    # No reliever surplus discount (pitcher evaluation step 5 review, R2): a reliever's lower WAR on the reliever spine
    # and the absolute ladder already carries the role, so a further 0.35-0.65 multiplier counted it twice.
    non_scarcity_mult = effective_dev_discount * effective_cert_mult * option_mult
    combined_mult = non_scarcity_mult * scar_mult

    if established_contracts:
        # An established player (no outcome distribution): guaranteed money is owed, so it is not floored at 0 (§6f).
        # Positive guaranteed-year blocks exclude scar_mult (priced symmetrically with negative guaranteed blocks at
        # sc = 1.0); team options and arbitration/pre-arb years keep scar_mult.
        contrib = established_year_values(
            [e[3] for e in exact],
            year_kind,
            year_buyout_pv,
            combined_mult,
            guaranteed_mult=non_scarcity_mult,
        )
        exact_total = sum(contrib)
        final_surplus = round(exact_total)
        for r, c in zip(rows, contrib):
            r["surplus"] = round(c)
        # The stored years sum to the stored (rounded) total, as for prospects.
        round_scale = (final_surplus / exact_total) if exact_total != 0 else 1.0
        path_surplus = [c * round_scale for c in contrib]
        path_unfloored = contrib
    else:
        final_surplus = max(0, round(total_surplus * combined_mult))

        # Apply multipliers to per-year breakdown for display
        for r in rows:
            r["surplus"] = round(r["surplus"] * combined_mult)

        # Per-year path (unrounded). ``surplus`` is each year's share of the stored total:
        # the multiplied year surplus, scaled so the years sum to ``final_surplus`` (all zero
        # when the total is floored at 0). Stored in ``player_value_path``.
        exact_total = total_surplus * combined_mult
        floor_scale = (final_surplus / exact_total) if exact_total > 0 else 0.0
        path_surplus = [e[3] * combined_mult * floor_scale for e in exact]
        path_unfloored = [e[3] * combined_mult for e in exact]

    surplus_yr1 = rows[0]["surplus"] if rows else 0

    path = [
        {"control_year": r["control_year"], "player_age": r["player_age"], "war": w, "market_value": v,
         "salary": sal, "surplus": ps, "surplus_unfloored": pu, "war_rate": wr}
        for r, (w, v, sal, _sp, wr), ps, pu in zip(rows, exact, path_surplus, path_unfloored)
    ]

    return {
        "stat_confidence": round(sc, 3),
        "tool_war": round(tool_war, 2),
        "stat_war": round(stat_war, 2) if stat_war is not None else None,
        "peak_war": round(peak_war, 2),
        "surplus": final_surplus,
        "surplus_yr1": surplus_yr1,
        "breakdown": rows,
        "path": path,
        "dev_discount": round(effective_dev_discount, 3),
        "certainty_mult": round(effective_cert_mult, 3),
        "scarcity_mult": round(scar_mult, 3),
        "years_control": years_control,
        "years_to_mlb": round(years_out, 1),
        # The WAR year 0 is priced on, before the in-season share (the market $/WAR reads it; not stored).
        "year0_full_war": full_wars[0] if full_wars else None,
    }


# ---------------------------------------------------------------------------
# Expectation over an outcome distribution (hitter prospects)
# ---------------------------------------------------------------------------

EXPECTATION_POINTS: int = 9   # equal-weight non-bust Beta quantiles (plus the bust atom)


def compute_prospect_expected_value(
    dist: EmpiricalOutcomeDist,
    war_floor: Optional[float] = None,
    n_points: int = EXPECTATION_POINTS,
    war_shift: float = 0.0,
    price_point_war: bool = False,
    ladder_bucket: Optional[str] = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Surplus of a prospect as an expectation over its outcome distribution.

    Each distribution point is priced by ``compute_player_value`` with
    ``fv_continuous`` set to the point's ladder FV and the prospect development /
    certainty / option multipliers neutralized (the distribution owns that risk);
    scarcity, time discount, salary/arb, ramp and aging are unchanged. ``kwargs``
    are the ``compute_player_value`` arguments (``fv_continuous`` is ignored).
    Scalar outputs are weight-averaged; the per-year breakdown is too.

    Args:
        dist: The prospect's shared outcome distribution.
        war_floor: WAR at FV 20 (run-space saturation bottom) for the WAR -> FV step.
        n_points: Equal-weight non-bust Beta quantiles.
        war_shift: WAR subtracted from every point before pricing (the WAR
            equivalent of the documented FV penalties; 0 = none).
        price_point_war: Price each point at its own WAR (``compute_player_value(point_war=...)``) instead of through
            the FV ladder; pitchers (step 5). Hitters keep the FV round trip (unchanged).
        ladder_bucket: The ladder of the point's FV (pitchers: the one absolute ladder); None = ``bucket``.
    """
    kwargs.pop("fv_continuous", None)
    bucket = kwargs["bucket"]
    weights = kwargs.get("weights")
    acc: dict[str, float] = {"surplus": 0.0, "surplus_yr1": 0.0, "tool_war": 0.0, "peak_war": 0.0}
    rows: list[dict[str, Any]] = []
    path: list[dict[str, Any]] = []
    base: dict[str, Any] = {}
    year0_acc = year0_wgt = 0.0     # year0_full_war is the one other scalar that varies by point: weight-average it too
    for wgt, war in dist.points(n_points):
        if price_point_war:
            lw = war - war_shift
            fv_q = fv_from_peak_war(lw, ladder_bucket or bucket, None, war_floor=war_floor)
            r = compute_player_value(fv_continuous=fv_q, neutralize_prospect_risk=True, point_war=lw, war_floor=war_floor,
                                     **kwargs)
        else:
            fv_q = fv_from_peak_war(war - war_shift, bucket, weights, war_floor=war_floor)
            r = compute_player_value(fv_continuous=fv_q, neutralize_prospect_risk=True, war_floor=war_floor,
                                     floor_war=dist.floor_war, **kwargs)
        if not base:
            base = r
        for k in acc:
            acc[k] += wgt * r[k]
        if r.get("year0_full_war") is not None:
            year0_acc += wgt * r["year0_full_war"]
            year0_wgt += wgt
        for i, prow in enumerate(r["path"]):
            if i >= len(path):
                path.append({k: 0.0 for k in ("war", "war_rate", "market_value", "salary", "surplus")}
                            | {"control_year": prow["control_year"], "player_age": prow["player_age"]})
            for k in ("war", "war_rate", "market_value", "salary"):
                path[i][k] += wgt * prow[k]
            # A year's surplus counts only for points whose total survives the release floor (> 0),
            # so the years sum to the stored total.
            if r["surplus"] > 0:
                path[i]["surplus"] += wgt * prow["surplus_unfloored"]
        for i, row in enumerate(r["breakdown"]):
            if i >= len(rows):
                rows.append({k: 0.0 for k in ("war", "market_value", "salary", "surplus")}
                            | {"control_year": row["control_year"], "player_age": row["player_age"]})
            for k in ("war", "market_value", "salary", "surplus"):
                rows[i][k] += wgt * row[k]
    for row in rows:
        for k in ("market_value", "salary", "surplus"):
            row[k] = round(row[k])
        row["war"] = round(row["war"], 2)
    out = dict(base)
    out.update(
        surplus=max(0, round(acc["surplus"])), surplus_yr1=round(acc["surplus_yr1"]),
        tool_war=round(acc["tool_war"], 2), peak_war=round(acc["peak_war"], 2),
        breakdown=rows, path=path,
    )
    out["year0_full_war"] = year0_acc / year0_wgt if year0_wgt > 0 else None
    return out


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation from a to b by factor t (0=a, 1=b)."""
    return a + (b - a) * t
