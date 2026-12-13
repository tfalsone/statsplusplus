"""Player-page projection displays (finalization §6z, ``evaluation.player_views``): every mark comes from the stored view."""
from __future__ import annotations

import re

import pytest

from statsplusplus.evaluation import player_views as pv

POOL = [38, 41, 43, 44, 45, 46, 47, 48, 48, 49, 50, 50, 51, 52, 53, 54, 55, 57, 59, 62]
PEAK = [41.3, 46.2, 50.6, 55.0, 59.1]           # stored peak composite at 1 in 10 below .. 1 in 10 above


def _labels(svg: str) -> list[str]:
    return re.findall(r"</title>([^<]+)</text>", svg)


def test_peer_share_counts_ties_half():
    assert pv.peer_share([40, 50, 50, 60], 50) == pytest.approx(50.0)
    assert pv.peer_share([40, 50, 60], 61) == pytest.approx(100.0)


def test_bell_prospect_labels_are_peer_shares_of_the_stored_peak():
    b = pv.peer_bell(POOL, 42, bucket="COF", peak=PEAK, potential=69)
    assert b is not None and b["prospect"] and b["pool"] == "MLB COFs"
    sh = b["shares"]
    assert sh["now"] == pytest.approx(pv.peer_share(POOL, 42), abs=0.05)
    assert sh["a"] == pytest.approx(pv.peer_share(POOL, PEAK[1]), abs=0.05)
    assert sh["z"] == pytest.approx(pv.peer_share(POOL, PEAK[3]), abs=0.05)
    assert sh["u"] == pytest.approx(pv.peer_share(POOL, PEAK[4]), abs=0.05)
    assert sh["pot"] == pytest.approx(100.0)
    labels = _labels(b["svg"])
    assert f"{sh['now']:.0f}%" in labels and f"{sh['a']:.0f}–{sh['z']:.0f}%" in labels
    assert "Peak, 1 in 10: better than" in b["svg"] and "of MLB COFs" in b["svg"]
    for word in ("percentile", "median", "mean", "sigma", "best case"):
        assert word not in b["svg"].lower()


def test_bell_established_shows_now_only():
    b = pv.peer_bell(POOL, 55, bucket="SS", peak=None, potential=None)
    assert b is not None and not b["prospect"]
    assert _labels(b["svg"]) == [f"{pv.peer_share(POOL, 55):.0f}%"]
    assert "Peak" not in b["svg"]


def test_bell_needs_a_pool():
    assert pv.peer_bell([50, 51], 50, bucket="SS") is None


def test_one_in_plain_odds():
    assert pv.one_in(1 / 140) == "about 1 in 140"
    assert pv.one_in(0.0069) == "about 1 in 140"
    assert pv.one_in(0.1367) == "about 1 in 7"
    assert pv.one_in(0.0) == "essentially never"


# --------------------------------------------------------------------------- the tool rail
SHARE = [0.1696, 0.3317, 0.5056, 0.6647]          # Del Vecchio's stored shared share (§6w boundaries)
CURVE = [[0.0, 1.0], [0.5, 0.25], [0.6647, 0.10], [1.0, 0.0069]]


def test_tool_rail_ends_are_today_plus_share_times_gap_and_potential():
    t = pv.tool_projection(39, 77, SHARE, CURVE, 0.0069)
    assert t is not None
    assert t["ends"] == [round(39 + f * 38, 2) for f in SHARE] + [77.0]
    assert [round(x, 2) for x in t["ends"][:4]] == [45.44, 51.6, 58.21, 64.26]      # §6w Eye 45.45 / 51.60 / 58.21 / 64.26
    assert len(t["segments"]) == 5
    assert [s["bg"].rsplit(",", 1)[1] for s in t["segments"]] == ["0.95)", "0.78)", "0.6)", "0.42)", "0.26)"]
    # colour at each segment's end value, 5-point rounding
    assert t["segments"][0]["border"] == pv.GRADE_HEX[45] and t["segments"][-1]["border"] == pv.GRADE_HEX[75]
    assert t["pot_txt"] == "about 1 in 140"
    import json
    pts = json.loads(t["pts"])
    assert pts[0][1] == pytest.approx(1.0, abs=1e-3) and pts[-1] == [77.0, 0.0069]
    # the segment starts where today's fill ends (one value for fill and chip)
    assert t["segments"][0]["left"] == pytest.approx(pv.bar_pct(39), abs=0.01)


def test_tool_rail_collapses_thin_segments_and_no_gap_has_none():
    t = pv.tool_projection(50, 52, [0.0, 0.05, 0.5, 0.9], CURVE, 0.05)
    assert t is not None and len(t["segments"]) == 2              # widths 0 / 0.1 / 0.9 / 0.8 / 0.2: under 0.3 collapse
    assert pv.tool_projection(60, 60, SHARE, CURVE, 0.1) is None


def test_tool_projections_hitters_share_one_closure_pitchers_their_own():
    hit = {"kind": "hitter", "share_at": SHARE, "share_curve": CURVE, "pot_odds": 0.0069}
    out = pv.tool_projections(hit, {"eye": (40, 75), "gap": (40, 70), "power": (60, 60)})
    assert set(out) == {"eye", "gap"}
    pit = {"kind": "pitcher", "movement_tool": "hra",
           "tools": {"stuff": {"share_at": [0.25, 0.48, 0.77, 1.0], "share_curve": CURVE, "p_reach": 0.1367},
                     "movement": {"share_at": [0.0, 0.48, 0.81, 1.0], "share_curve": CURVE, "p_reach": 0.1445},
                     "control": {"share_at": [0.0, 0.33, 0.65, 0.92], "share_curve": CURVE, "p_reach": 0.0645}}}
    out = pv.tool_projections(pit, {"stuff": (40, 80), "movement": (45, 60), "hra": (45, 60), "control": (35, 65)})
    assert set(out) == {"stuff", "hra", "control"}                  # the league's movement tool is HRA
    assert out["stuff"]["pot_txt"] == "about 1 in 7" and out["control"]["pot_txt"] == "about 1 in 16"
    assert pv.tool_projections(None, {"eye": (40, 75)}) == {}


# --------------------------------------------------------------------------- the fan chart
def _detail(age=20, peak_age=25):
    years = [{"age": a, "comp": [40 + (a - age) * k for k in (0.5, 1.0, 1.6, 2.2, 2.8)]} for a in range(age + 1, peak_age + 1)]
    return {"years": years, "pot_odds": 0.0069}


def test_fan_chart_prospect_bands_labels_and_every_age():
    hist = [{"age": 19.2, "comp": 38, "cur": False}, {"age": 19.7, "comp": 39, "cur": True}, {"age": 20.0, "comp": 40, "cur": True}]
    f = pv.fan_chart(hist, age=20, now=40, bucket="COF", pos_avg=48.0, detail=_detail(), potential=69)
    assert f is not None and f["prospect"] and f["dimmed"]
    svg = f["svg"]
    assert svg.count("<polygon") == 2                        # middle half and out to 1 in 10
    assert "Scouted potential 69 · 1 in 140" in svg and "MLB COFs average 48" in svg
    for a in range(20, 26):                                   # history starts at 19.2: the first whole age is 20
        assert f">{a}</text>" in svg                          # every age on the x axis
    assert ">50</text>" in svg                               # the 50 tick
    assert "Middle half" in svg and "legend" not in svg.lower()


def test_fan_chart_established_aging_line_no_bands():
    f = pv.fan_chart([{"age": 29.5, "comp": 61, "cur": True}], age=30, now=62, bucket="SS", pos_avg=50.0,
                     aging=[(31, 60.0), (32, 58.5), (33, 57.0)])
    assert f is not None and not f["prospect"]
    assert "<polygon" not in f["svg"] and "Projected 59 at 33" in f["svg"]      # shifted to start at Now (62 - 60)


def test_fan_chart_without_anything_to_draw_is_none():
    assert pv.fan_chart([], age=24, now=50, bucket="SS", pos_avg=None) is None
