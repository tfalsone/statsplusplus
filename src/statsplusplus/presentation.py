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

# Risk label colours (pitchers and leagues without the outcome distribution).
RISK_COLORS: dict[str, str] = {"Low": "#4caf50", "Medium": "#ffc107", "High": "#ff9800"}
RISK_COLOR_TOP = "#f44336"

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
