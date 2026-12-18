"""Display thresholds and labels for evaluation outputs: the one presentation adapter (Phase R step R7).

Web templates (as the Jinja global ``pres``) and CLI tools read outcome labels, pill and flag thresholds
from here instead of hard-coding their own. Model thresholds (the FV ladder, the outcome tiers) stay in
the model; this module only decides how a stored value is shown.
"""
from __future__ import annotations

from typing import Optional

# Bust flag (draft board, CLI): a prospect graded FV >= BUST_FLAG_MIN_FV with Bust >= BUST_FLAG_PCT.
BUST_FLAG_PCT = 60
BUST_FLAG_MIN_FV = 40

# Bust % colour bands (prospect lists, team farm): green < 20 <= amber < 40 <= orange < 60 <= red.
BUST_COLOR_BANDS: tuple[tuple[float, str], ...] = ((20, "#4caf50"), (40, "#ffc107"), (60, "#ff9800"))
BUST_COLOR_TOP = "#f44336"

# Risk label colours (the upside risk label below, and the stored risk column of leagues not yet refreshed).
RISK_COLORS: dict[str, str] = {"Low": "#4caf50", "Medium": "#ffc107", "High": "#ff9800", "Very High": "#ff5722"}
RISK_COLOR_TOP = "#f44336"

# Upside risk label (R-C3, finalization STATUS 3uu / 3yy): from the grade points between the Upper tail (the ladder grade
# of the outcome distribution's P90 peak WAR, floored at fv_continuous; stored as fv_if_works) and fv_continuous.
# Low < 3 <= Medium < 6 <= High < 10 <= Very High < 14 <= Extreme. Bands set by Thomas, never fitted to any real-life list.
UPSIDE_RISK_BANDS: tuple[tuple[float, str], ...] = ((3, "Low"), (6, "Medium"), (10, "High"), (14, "Very High"))
UPSIDE_RISK_TOP = "Extreme"

# Draft-board profile pill (percent odds from the outcome display; realization = current / potential).
PROFILE_PROVEN_REALIZATION = 0.6   # tools at least 60% of potential count as proven
# Hitters (shared distribution, FV-ladder thresholds)
PROFILE_STAR_PCT = 25              # Star odds for Safe Star / Boom-Bust / Upside+ / Projection
PROFILE_UPSIDE_STAR_PCT = 10       # Star odds for Upside
PROFILE_REGULAR_PCT = 50           # Regular odds for Safe / Likely
PROFILE_BOOM_BUST_PCT = 40         # Bust odds for Boom/Bust
PROFILE_LOTTERY_PCT = 50           # Bust odds for Lottery
# Legacy engine (pitchers): cut-offs on its own tiers
PROFILE_LEGACY_CONTRIBUTOR_PCT = 50
PROFILE_LEGACY_LOTTERY_PCT = 70
PROFILE_LEGACY_STEADY_PCT = 35
PROFILE_LEGACY_UPSIDE_STAR_PCT = 15


def bust_flag(bust_pct: Optional[float], fv: Optional[float]) -> bool:
    """True when the bust flag shows: Bust >= BUST_FLAG_PCT on a prospect graded FV >= BUST_FLAG_MIN_FV."""
    return bust_pct is not None and fv is not None and bust_pct >= BUST_FLAG_PCT and fv >= BUST_FLAG_MIN_FV


def bust_color(bust_pct: float) -> str:
    """Colour of a Bust % marker."""
    for upper, color in BUST_COLOR_BANDS:
        if bust_pct < upper:
            return color
    return BUST_COLOR_TOP


def risk_color(risk: Optional[str]) -> str:
    """Colour of a risk label."""
    return RISK_COLORS.get(risk or "", RISK_COLOR_TOP)


def grade5(value: float) -> int:
    """A continuous grade (FV, Upside) on the 5-point scale, rounded as the FV grade is: the lists, chips and CLI tools
    show Upside this way wherever FV shows as a grade (finalization §5m). Half up, the one copy in
    ``evaluation.outcome_view.grade5``."""
    from statsplusplus.evaluation.outcome_view import grade5 as _grade5
    return _grade5(value)


def upside_risk(upper_tail: Optional[float], fv_continuous: Optional[float]) -> Optional[str]:
    """The upside risk label of a prospect graded from an outcome distribution: the band of ``upper_tail -
    fv_continuous`` (``UPSIDE_RISK_BANDS``); None when either is missing (no distribution). Computed for display only;
    nothing stores it."""
    if upper_tail is None or fv_continuous is None:
        return None
    gap = float(upper_tail) - float(fv_continuous)
    for upper, label in UPSIDE_RISK_BANDS:
        if gap < upper:
            return label
    return UPSIDE_RISK_TOP


# Trade calculator (CLI & web): flag stat-vs-ratings WAR divergence when |stat_war - tool_war| > threshold.
WAR_DIVERGENCE_THRESHOLD = 1.5


def war_divergence_flags(
    tool_war: Optional[float],
    stat_war: Optional[float],
    threshold: float = WAR_DIVERGENCE_THRESHOLD,
) -> list[str]:
    """Return a directional flag when ``|stat_war - tool_war| > threshold`` (empty when either is missing)."""
    if tool_war is None or stat_war is None:
        return []
    diff = float(stat_war) - float(tool_war)
    if diff > threshold:
        return [f"Stats +{diff:.1f} WAR above ratings"]
    if diff < -threshold:
        return [f"Stats {diff:.1f} WAR below ratings"]
    return []
