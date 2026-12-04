"""Prospect and contract surplus computation.

Pure functions for computing dollar surplus value. No DB access.

Public API:
    peak_war_from_fv(fv, bucket, weights) -> float
    scarcity_multiplier(ceiling, bucket, def_rating) -> float
    age_adjusted_discount(level, age, ovr) -> float
    market_value(war, dpw, min_sal) -> float
"""

from __future__ import annotations

from typing import Any, Optional

from statsplusplus.evaluation.constants import (
    FV_TO_PEAK_WAR_DEFAULT,
    FV_TO_PEAK_WAR_RP_DEFAULT,
    FV_SUB40_WAR_LADDER,
    SCARCITY_MULT_DEFAULT,
    ModelWeights,
)
from statsplusplus.evaluation.war import peak_war_from_score  # noqa: F401  (re-exported)
from statsplusplus.utils.positions import (
    DEVELOPMENT_DISCOUNT,
    LEVEL_NORM_AGE,
)


# ---------------------------------------------------------------------------
# FV → peak WAR interpolation
# ---------------------------------------------------------------------------

def _interp_dict(tbl: dict[int, float], value: float) -> float:
    """Interpolate from a sorted {key: value} dict."""
    pts = sorted(tbl.keys())
    if value >= pts[-1]:
        return tbl[pts[-1]]
    if value <= pts[0]:
        return tbl[pts[0]]
    for i in range(len(pts) - 1):
        if pts[i] <= value <= pts[i + 1]:
            t = (value - pts[i]) / (pts[i + 1] - pts[i])
            return tbl[pts[i]] + t * (tbl[pts[i + 1]] - tbl[pts[i]])
    return tbl[pts[0]]


def peak_war_from_fv(
    fv: float,
    bucket: str,
    weights: Optional[ModelWeights] = None,
    war_floor: Optional[float] = None,
) -> float:
    """Map FV grade to expected peak WAR/year.

    Uses the calibrated SP / RP tables; hitters use the documented ladder
    (FV_TO_PEAK_WAR_DEFAULT) at every position.
    Below FV 40 the calibrated ladder is extended with FV_SUB40_WAR_LADDER
    (35 AAAA, 30 org, 25/20 fringe), the exact inverse of fv_from_peak_war.

    Args:
        fv: FV grade (continuous, supports interpolation).
        bucket: Positional bucket.
        weights: Calibrated model weights (for per-position tables).
        war_floor: Optional WAR at FV 20 (per-league saturation bottom cap);
            must match the value passed to fv_from_peak_war.

    Returns:
        Expected peak WAR per season at this FV.
    """
    if fv < 40:
        tbl = dict(FV_SUB40_WAR_LADDER)
        if war_floor is not None:
            tbl[20] = war_floor
        tbl[40] = _peak_war_ladder(40.0, bucket, weights)
        return _interp_dict(tbl, fv)
    return _peak_war_ladder(fv, bucket, weights)


def _peak_war_ladder(
    fv: float,
    bucket: str,
    weights: Optional[ModelWeights] = None,
) -> float:
    """Calibrated (40+) FV→WAR ladder lookup; clamps below its first point."""
    if weights is not None:
        if bucket == "RP":
            return _interp_dict(weights.fv_to_peak_war_rp, fv)
        elif bucket == "SP":
            return _interp_dict(weights.fv_to_peak_war_sp, fv)
        else:
            # Hitters: the documented role ladder at every position (run-space WAR
            # already includes positional value); the calibrated per-position OVR
            # ladders are retired for hitters.
            return _interp_dict(FV_TO_PEAK_WAR_DEFAULT, fv)

    # Defaults
    if bucket == "RP":
        return _interp_dict(FV_TO_PEAK_WAR_RP_DEFAULT, fv)
    return _interp_dict(FV_TO_PEAK_WAR_DEFAULT, fv)


def fv_from_peak_war(
    peak_war: float,
    bucket: str,
    weights: Optional[ModelWeights] = None,
    war_floor: Optional[float] = None,
) -> float:
    """Invert the FV→peak-WAR ladder: map a projected peak WAR to a continuous FV.

    The inverse of peak_war_from_fv, used by the ceiling-anchored FV grade (which
    projects a WAR from potential ratings and reads off the grade). Builds the
    per-position FV→WAR ladder (40..70/80) and extends it below 40 with the
    industry role ladder (FV_SUB40_WAR_LADDER: 35 AAAA, 30 org, 25/20 fringe) so
    below-replacement talent grades 35/30/25/20 instead of flooring at 40.

    Args:
        peak_war: Projected (already risk-discounted + saturated) peak WAR.
        bucket: Positional bucket.
        weights: Calibrated model weights (per-position FV→WAR tables).
        war_floor: Optional WAR corresponding to the FV-20 floor (per-league
            run-space saturation bottom cap). Overrides the default 20-anchor.

    Returns:
        Continuous FV grade (interpolated), clamped to [20, 80].
    """
    # Upper ladder (40+) from the calibrated per-position table.
    pts: list[tuple[float, float]] = []
    for fv in (40, 45, 50, 55, 60, 65, 70, 80):
        pts.append((float(fv), _peak_war_ladder(float(fv), bucket, weights)))
    # Sub-40 role ladder (industry role scale), with an optional per-league floor.
    for fv, war in FV_SUB40_WAR_LADDER.items():
        w = war
        if fv == 20 and war_floor is not None:
            w = war_floor
        pts.append((float(fv), float(w)))
    # Sort ascending by WAR and interpolate FV from the WAR axis.
    pts.sort(key=lambda t: t[1])
    war = max(pts[0][1], min(pts[-1][1], peak_war))
    if war <= pts[0][1]:
        return pts[0][0]
    if war >= pts[-1][1]:
        return pts[-1][0]
    for i in range(len(pts) - 1):
        f0, w0 = pts[i]
        f1, w1 = pts[i + 1]
        if w0 <= war <= w1:
            t = (war - w0) / (w1 - w0) if w1 > w0 else 0.0
            return max(20.0, min(80.0, f0 + t * (f1 - f0)))
    return pts[0][0]


# ---------------------------------------------------------------------------
# Discount and scarcity
# ---------------------------------------------------------------------------

_LEVEL_ALIAS: dict[str, str] = {
    "aaa": "AAA", "aa": "AA", "a": "A", "a-short": "A-Short",
    "usl": "USL", "dsl": "DSL", "intl": "Intl", "mlb": "MLB",
    "draft": "DSL", "rookie": "USL",
}

_LEVEL_AGE_DISCOUNT_RATE: float = 0.04


def age_adjusted_discount(
    level: str,
    age: int,
    ovr: Optional[int] = None,
) -> float:
    """Development discount adjusted for age vs level norm.

    +4% per year younger than norm, -4% per year older. Clamped [0.15, 0.95].
    For amateur/draft prospects, uses composite score to estimate effective level.

    Args:
        level: Current level string (e.g., "AAA", "AA", "Draft").
        age: Player's current age.
        ovr: Composite score (for estimating effective level of amateurs).

    Returns:
        Float discount in [0.15, 0.95].
    """
    effective_level = level
    if level.lower() in ("draft", "dsl", "intl", "college", "hs") and ovr is not None:
        if ovr >= 50:
            effective_level = "AAA"
        elif ovr >= 42:
            effective_level = "AA"
        elif ovr >= 35:
            effective_level = "A"
        else:
            effective_level = "A-Short"

    lookup_level = _LEVEL_ALIAS.get(effective_level.lower(), effective_level)
    base = DEVELOPMENT_DISCOUNT.get(lookup_level.lower(), 0.45)
    norm_key = effective_level.lower().replace(" ", "-")
    if norm_key == "rookie":
        norm_key = "usl"
    norm_age = LEVEL_NORM_AGE.get(norm_key)
    if norm_age is None:
        return base
    return max(0.15, min(0.95, base + (norm_age - age) * _LEVEL_AGE_DISCOUNT_RATE))


def scarcity_multiplier(
    ceiling: float,
    bucket: Optional[str] = None,
    def_rating: Optional[int] = None,
    scarcity_table: Optional[dict[int, float]] = None,
) -> float:
    """Interpolate scarcity multiplier from ceiling score.

    Position-adjusted: premium positions get a ceiling shift. For defense-
    dependent positions, the shift scales with defensive ability.

    Args:
        ceiling: Ceiling score (or pot) for lookup.
        bucket: Position bucket for positional adjustment.
        def_rating: Defensive rating for defense-dependent adjustment.
        scarcity_table: Override table (from model_weights).

    Returns:
        Multiplier in [0.0, 1.0].
    """
    _BASE_SHIFT: dict[str, int] = {
        "SS": 4, "CF": 2, "SP": 2, "C": 1, "2B": 1, "3B": 1,
        "COF": -2, "RP": -2, "1B": -3,
    }
    _DEF_SCALED: set[str] = {"CF", "SS", "C", "2B", "3B"}

    shift = _BASE_SHIFT.get(bucket or "", 0)
    if bucket and bucket in _DEF_SCALED:
        dr = def_rating or 0
        scale = max(0.0, min(1.0, (dr - 50) / 20.0)) if dr >= 50 else 0.0
        shift = int(shift * scale)

    effective_ceiling = ceiling + shift
    table = scarcity_table or SCARCITY_MULT_DEFAULT
    pts = sorted(table.keys())

    if effective_ceiling <= pts[0]:
        return table[pts[0]]
    if effective_ceiling >= pts[-1]:
        return table[pts[-1]]
    for i in range(len(pts) - 1):
        if pts[i] <= effective_ceiling <= pts[i + 1]:
            t = (effective_ceiling - pts[i]) / (pts[i + 1] - pts[i])
            return table[pts[i]] + t * (table[pts[i + 1]] - table[pts[i]])
    return 1.0


def certainty_multiplier(ovr: int, pot: int) -> float:
    """Adjust surplus based on how much ceiling is already realized.

    Realization ~1.0 = neutral. Realization ~0.3 = -8% to -15%.
    Capped at 1.0 to avoid double-counting.
    """
    if not ovr or not pot or pot <= 0:
        return 1.0
    realization = ovr / pot
    return max(0.85, min(1.0, 0.8 + 0.4 * realization))


def market_value(war: float, dpw: int, min_sal: int) -> float:
    """Smooth market value: linear ramp from min_sal at 0 WAR to war×dpw at 1.0 WAR.

    Above 1.0 WAR uses standard war×dpw. Below 0 returns min_sal.
    Eliminates the cliff at replacement level.
    """
    if war <= 0:
        return float(min_sal)
    if war >= 1.0:
        return war * dpw
    return min_sal + war * (dpw - min_sal)


# ---------------------------------------------------------------------------
# Main prospect surplus calculation
# ---------------------------------------------------------------------------

def calc_pap(
    war: float | None,
    salary: int | float,
    team_games: int | None,
    dpw: int | float,
    pap_scale: float = 25_000_000,
) -> float | None:
    """Compute Payroll-Adjusted Performance score (1-10 scale).

    PAP measures how much surplus value a player is producing relative to
    their salary. 5.0 = break-even, >5 = surplus, <5 = overpaid.

    Args:
        war: Player's WAR (None → returns None).
        salary: Player's salary in dollars.
        team_games: Games played by the team (for annualization).
        dpw: Dollars per WAR for this league.
        pap_scale: Scaling factor for the tanh curve (default $25M).

    Returns:
        PAP score rounded to 2 decimal places, or None if inputs invalid.
    """
    from math import tanh

    if war is None or team_games is None or team_games < 5:
        return None
    annualized = war * (162 / team_games)
    surplus = annualized * dpw - salary
    return round(5 + 5 * tanh(surplus / pap_scale), 2)
