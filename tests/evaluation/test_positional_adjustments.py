"""The positional adjustment table keeps its centring convention (finalization STATUS §3x)."""

from statsplusplus.utils.positions import POSITIONAL_WAR_ADJUSTMENTS

# The eight fielded positions, COF counting for LF and RF.
FIELDED_WEIGHTS = {"C": 1, "1B": 1, "2B": 1, "3B": 1, "SS": 1, "CF": 1, "COF": 2}


def test_eight_fielded_positions_sum_to_zero() -> None:
    total = sum(w * POSITIONAL_WAR_ADJUSTMENTS[p] for p, w in FIELDED_WEIGHTS.items())
    assert abs(total) < 0.05
