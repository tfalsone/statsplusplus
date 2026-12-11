"""Regression: the player page's development deltas survive a text rating column.

``ratings_history`` stores ``prone`` (injury proneness, H/N/L text). ``compute_snapshot_deltas`` subtracted every
shared column, raised a TypeError on it, and the player page caught the error and showed no "since last update"
line and no tool changes for every player of a league that stores ``prone``.
"""
from statsplusplus.data.evaluation_engine import compute_snapshot_deltas


def _snap(comp, ceil, cntct, prone):
    return {"player_id": 1, "snapshot_date": "2033-04-01", "composite_score": comp, "ceiling_score": ceil,
            "offensive_grade": comp, "defensive_value": 50, "cntct": cntct, "prone": prone}


def test_text_prone_does_not_break_the_deltas():
    d = compute_snapshot_deltas(_snap(58, 62, 50, "N"), _snap(50, 55, 40, "L"))
    assert d["composite_delta"] == 8 and d["ceiling_delta"] == 7 and d["is_riser"]
    assert d["tool_deltas"]["cntct"] == 10 and "prone" not in d["tool_deltas"]
