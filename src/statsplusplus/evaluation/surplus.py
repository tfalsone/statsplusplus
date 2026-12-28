"""Prospect and contract surplus computation.

Pure functions for computing dollar surplus value. No DB access.

Public API:
    peak_war_from_fv(fv, bucket, weights) -> float
    scarcity_multiplier(ceiling, bucket, def_rating) -> float
    age_adjusted_discount(level, age, ovr) -> float
    market_value(war, dpw, min_sal) -> float
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from statsplusplus.evaluation.constants import (
    FV_TO_PEAK_WAR_DEFAULT,
    FV_SUB40_WAR_LADDER,
    SCARCITY_DEF_SCALED_BUCKETS,
    SCARCITY_MULT_DEFAULT,
    SCARCITY_POS_BASE_SHIFT,
    ModelWeights,
    is_valid_scarcity_table,  # noqa: F401  (re-exported)
    parse_scarcity_table,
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


LADDER_MIN_STEP: float = 0.05    # smallest WAR gap between two rungs of the sub-40 ladder


def sub40_rungs(war_floor: Optional[float] = None) -> dict[int, float]:
    """WAR of the FV 20 / 25 / 30 / 35 rungs, strictly increasing at any league floor.

    The documented rungs are 35 = 0.0, 30 = -0.6, 25 = -1.2 WAR and FV 20 = the league's floor (``war_floor``, default
    -2.0). A floor above the FV-25 rung (vMLB -1.0, PPL -1.06) used to run the ladder backwards; the rungs are now pushed up
    in order so each stays at least ``LADDER_MIN_STEP`` above the one below, and a floor too close to the FV-40 rung is
    capped so FV 35 stays under it. Floors under -1.2 leave the documented rungs untouched.
    """
    top = _peak_war_ladder(40.0, "")
    rungs = {20: float(FV_SUB40_WAR_LADDER[20] if war_floor is None else war_floor), 25: FV_SUB40_WAR_LADDER[25],
             30: FV_SUB40_WAR_LADDER[30], 35: FV_SUB40_WAR_LADDER[35]}
    rungs[20] = min(rungs[20], top - 4 * LADDER_MIN_STEP - 1e-9)
    prev = rungs[20]
    for fv in (25, 30, 35):
        rungs[fv] = max(rungs[fv], prev + LADDER_MIN_STEP)
        prev = rungs[fv]
    return rungs


_LADDER_MEMO: dict[tuple[Any, ...], tuple[tuple[float, float], ...]] = {}


def _ladder_points(bucket: str, weights: Optional[ModelWeights], war_floor: Optional[float]) -> list[tuple[float, float]]:
    """(FV, WAR) of the whole ladder, ascending in both.

    The ladder depends only on ``war_floor`` and the two ladder constants (``bucket`` and ``weights`` are not read, see
    ``_peak_war_ladder``), so it is kept per that key (finalization STATUS 4c: fv_calc reads it about 160 000 times). The
    key holds the constants' contents, so a changed table builds a new ladder."""
    key = (war_floor, tuple(FV_TO_PEAK_WAR_DEFAULT.items()), tuple(FV_SUB40_WAR_LADDER.items()))
    pts = _LADDER_MEMO.get(key)
    if pts is None:
        built = [(float(fv), w) for fv, w in sub40_rungs(war_floor).items()]
        built += [(float(fv), _peak_war_ladder(float(fv), bucket, weights)) for fv in (40, 45, 50, 55, 60, 65, 70, 80)]
        pts = _LADDER_MEMO[key] = tuple(sorted(built))
    return list(pts)


def peak_war_from_fv(
    fv: float,
    bucket: str,
    weights: Optional[ModelWeights] = None,
    war_floor: Optional[float] = None,
) -> float:
    """Map FV grade to expected peak WAR/year.

    One documented ladder (FV_TO_PEAK_WAR_DEFAULT) for every bucket, hitters and
    pitchers (pitcher evaluation step 8 retired the per-league SP / RP tables).
    Below FV 40 the ladder is extended with the sub-40 rungs (``sub40_rungs``:
    35 AAAA, 30 org, 25 / 20 fringe, FV 20 at the league floor), the exact inverse of
    fv_from_peak_war and monotone at any floor.

    Args:
        fv: FV grade (continuous, supports interpolation).
        bucket: Positional bucket.
        weights: Calibrated model weights (for per-position tables).
        war_floor: Optional WAR at FV 20 (per-league saturation bottom cap);
            must match the value passed to fv_from_peak_war.

    Returns:
        Expected peak WAR per season at this FV.
    """
    pts = _ladder_points(bucket, weights, war_floor)
    if fv <= pts[0][0]:
        return pts[0][1]
    for (f0, w0), (f1, w1) in zip(pts, pts[1:]):
        if f0 <= fv <= f1:
            return w0 + (fv - f0) / (f1 - f0) * (w1 - w0)
    return pts[-1][1]


def _peak_war_ladder(
    fv: float,
    bucket: str,
    weights: Optional[ModelWeights] = None,
) -> float:
    """The (40+) FV→WAR ladder; clamps below its first point. One absolute ladder for every bucket (D9): hitters since
    Phase 4a, starters and relievers since pitcher evaluation step 8, which retired the per-league SP / RP tables
    (``FV_TO_PEAK_WAR_SP`` / ``_RP``; an older ``model_weights.json`` that still carries them is ignored). ``bucket`` and
    ``weights`` are kept for the callers' signature."""
    return _interp_dict(FV_TO_PEAK_WAR_DEFAULT, fv)


def fv_from_peak_war(
    peak_war: float,
    bucket: str,
    weights: Optional[ModelWeights] = None,
    war_floor: Optional[float] = None,
) -> float:
    """Invert the FV→peak-WAR ladder: map a projected peak WAR to a continuous FV.

    The inverse of peak_war_from_fv, used by the ceiling-anchored FV grade (which
    projects a WAR from potential ratings and reads off the grade). The ladder is the
    upper table (40..80) plus the sub-40 rungs (``sub40_rungs``: 35 AAAA, 30 org,
    25 / 20 fringe), strictly increasing at any floor, so a WAR at or below the
    FV-20 rung grades 20 and the grade never runs backwards.

    Args:
        peak_war: Projected (already risk-discounted + saturated) peak WAR.
        bucket: Positional bucket.
        weights: Calibrated model weights (per-position FV→WAR tables).
        war_floor: Optional WAR corresponding to the FV-20 floor (per-league run-space
            saturation bottom cap). Overrides the default 20-anchor.

    Returns:
        Continuous FV grade (interpolated), clamped to [20, 80].
    """
    pts = _ladder_points(bucket, weights, war_floor)
    if peak_war <= pts[0][1]:
        return pts[0][0]
    if peak_war >= pts[-1][1]:
        return pts[-1][0]
    for (f0, w0), (f1, w1) in zip(pts, pts[1:]):
        if w0 <= peak_war <= w1:
            return max(20.0, min(80.0, f0 + (peak_war - w0) / (w1 - w0) * (f1 - f0)))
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
    scarcity_table: Optional[Mapping[int, float]] = None,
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
    shift = SCARCITY_POS_BASE_SHIFT.get(bucket or "", 0)
    if bucket and bucket in SCARCITY_DEF_SCALED_BUCKETS:
        dr = def_rating or 0
        scale = max(0.0, min(1.0, (dr - 50) / 20.0)) if dr >= 50 else 0.0
        shift = int(shift * scale)

    effective_ceiling = ceiling + shift
    parsed = parse_scarcity_table(scarcity_table) if scarcity_table is not None else None
    table = parsed if parsed is not None else SCARCITY_MULT_DEFAULT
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


def market_dollars_per_war(salaries: Mapping[int, int], wars: Mapping[int, float]) -> Optional[tuple[int, int, int, float]]:
    """League dollars per WAR from market contracts: sum of current-year salary / sum of the model's expected
    full-season year-0 WAR, over the players that have both. Returns ``(rate, n, salary, war)``; None when no player
    has both or the WAR sums to zero or less (the caller keeps its existing rate)."""
    pids = [p for p in salaries if p in wars]
    sal = sum(int(salaries[p]) for p in pids)
    war = sum(float(wars[p]) for p in pids)
    if not pids or war <= 0:
        return None
    return round(sal / war), len(pids), sal, war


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

# PAP squash scale tuned for a millions league, and the $/WAR it was tuned at. Thousands leagues scale by dpw / baseline.
PAP_DEFAULT_SCALE = 25_000_000
PAP_BASELINE_DPW = 9_000_000


def calc_pap(
    war: float | None,
    salary: int | float,
    team_games: int | None,
    dpw: int | float,
    pap_scale: float = PAP_DEFAULT_SCALE,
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


def scenario_surplus(base: float, mult: float) -> int:
    """A trade scenario's surplus (pessimistic 0.85 / base 1.00 / optimistic 1.15 of the stored value).

    The scenario scales the positive part only. A negative surplus is guaranteed money owed more than the player is
    worth: it is certain, so it is the same in every scenario (scaling it by 0.85 would make a bad contract look better
    in the pessimistic case). A prospect's stored surplus is never negative, so he is scaled as before.
    """
    return round(mult * max(base, 0.0) + min(base, 0.0))
