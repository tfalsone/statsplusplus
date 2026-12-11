"""Tests for dev_pace (P3). The per-facet development curves were retired in Phase 3."""
from statsplusplus.evaluation.facet_runs import dev_pace_from_z


def test_dev_pace_clamped_modifier():
    """dev_pace is a bounded modifier around 1.0, never a driver."""
    assert dev_pace_from_z(0.0) == 1.0
    assert dev_pace_from_z(None) == 1.0
    assert 0.6 <= dev_pace_from_z(10.0) <= 1.4   # extreme positive clamped
    assert 0.6 <= dev_pace_from_z(-10.0) <= 1.4  # extreme negative clamped
    # fast > neutral > stalled
    assert dev_pace_from_z(3.0) > 1.0 > dev_pace_from_z(-3.0)


def test_dev_pace_low_confidence_pulls_to_neutral():
    """Low dev_speed confidence dampens the adjustment toward 1.0."""
    hi = dev_pace_from_z(4.0, confidence=1.0)
    lo = dev_pace_from_z(4.0, confidence=0.3)
    assert abs(lo - 1.0) < abs(hi - 1.0)
