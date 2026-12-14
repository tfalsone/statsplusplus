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


def test_pct_text_one_metric():
    assert pv.pct_text(1 / 140) == "1%"
    assert pv.pct_text(0.1367) == "14%"
    assert pv.pct_text(0.003) == "under 1%"
    assert pv.pct_text(0.0) == "essentially never"
    assert not hasattr(pv, "one_in")


# --------------------------------------------------------------------------- the tool rail
SHARE = [0.1696, 0.3317, 0.5056, 0.6647]          # Del Vecchio's stored shared share (§6w boundaries)
CURVE = [[0.0, 1.0], [0.5, 0.25], [0.6647, 0.10], [1.0, 0.0069]]


def _zones(t):
    import json
    return json.loads(t["hover"])


def _text_at(t, v):
    return next(z[2] for z in _zones(t) if z[0] - 1e-9 <= v <= z[1] + 1e-9)


def _levels_of(t):
    """The level each hover zone names: today's zone reads today's level, every other zone (g-5, g] reads g."""
    return [(z[0], z[1], z[2]) for z in _zones(t)]


def test_tool_rail_edges_and_mark_are_on_5_point_levels():
    """§7b variant D: middle half g5(v75)..g5(v25), outer to g5(v10), the notch on g5(v50); segments on levels."""
    t = pv.tool_projection(40, 75, SHARE, CURVE, 0.0069)        # v75 45.9, v50 51.6, v25 57.7, v10 63.3
    assert t is not None and (t["cur"], t["pot"]) == (40, 75)
    assert (t["a"], t["n"], t["b"], t["c"]) == (45, 50, 60, 65)
    mid, outer = t["segments"]
    assert (mid["from"], mid["to"], outer["from"], outer["to"]) == (45, 60, 60, 65)
    assert mid["bg"].endswith("0.78)") and outer["bg"].endswith("0.42)")               # middle half brighter
    for s in t["segments"]:
        assert s["left"] == pytest.approx(pv.bar_pct(s["from"]), abs=0.01)
        assert s["left"] + s["width"] == pytest.approx(pv.bar_pct(s["to"]), abs=0.02)
    assert t["notch"] == pytest.approx(pv.bar_pct(50), abs=0.01)


def test_tool_hover_one_text_per_level_with_per_level_odds():
    t = pv.tool_projection(40, 75, SHARE, CURVE, 0.0069)
    zs = _zones(t)
    assert zs[0][:2] == [20.0, 40.0]                                                     # 20 up to today reads today
    assert [z[:2] for z in zs[1:]] == [[float(g - 5), float(g)] for g in range(45, 80, 5)]   # (g-5, g] reads g
    for lo, hi, _ in zs[1:]:
        assert lo % 5 == 0 and hi % 5 == 0
    assert len({z[2] for z in zs}) == len(zs)                                          # each level its own text
    assert zs[0][2].startswith("40 today · ends here ")
    assert _text_at(t, 48) == "50 · his middle outcome · ends here 21%"
    assert _text_at(t, 42) == "45 · ends here 22%"
    assert _text_at(t, 68) == "70 · ends here 4%"                                       # percent at every size
    assert _text_at(t, 75) == "75 · scouted potential · ends here 3%"
    assert not any("1 in" in z[2] or "of the time" in z[2] or "most likely" in z[2] for z in zs)
    # the percents shown sum to 100
    import re
    levels, ends = pv.level_odds(40, 75, lambda v: pv._chance_at(CURVE, (v - 40) / 35))
    assert sum(pv.round_to_100(ends)) == 100 and sum(ends) == pytest.approx(1.0)
    assert levels == list(range(40, 80, 5))
    shown = [int(m) for z in zs for m in re.findall(r"ends here (\d+)%", z[2])]
    assert shown == pv.round_to_100(ends)


def test_per_level_odds_count_the_outcomes_that_round_to_the_level():
    """Correction 1: P(ends at g) = P(reaches g - 2.5) - P(reaches g + 2.5); today takes the rest, potential P(pot - 2.5)."""
    reach = {42.5: 0.9, 47.5: 0.6, 52.5: 0.2}
    levels, ends = pv.level_odds(40, 55, lambda v: reach[v])
    assert levels == [40, 45, 50, 55]
    assert ends == pytest.approx([0.1, 0.3, 0.4, 0.2])
    assert pv.round_to_100([1 / 3, 1 / 3, 1 / 3]) == [34, 33, 33]


def test_today_at_20_stays_hoverable_on_its_bar_stub():
    """A rating of 20 is drawn as a 2 % stub; today's zone covers it and the next level starts where it ends."""
    t = pv.tool_projection(20, 35, SHARE, CURVE)
    zs = _zones(t)
    assert zs[0][0] == 20.0 and zs[0][1] == pytest.approx(21.2) and zs[0][2].startswith("20 today")
    assert zs[1][:2] == [pytest.approx(21.2), 25.0] and zs[1][2].startswith("25 ")
    assert [z[:2] for z in zs[2:]] == [[25.0, 30.0], [30.0, 35.0]]


def test_low_chance_wording():
    assert pv.chance_text(0.0, 0) == "essentially never"
    assert pv.chance_text(0.012, 1) == "1%"
    assert pv.chance_text(0.003, 0) == "under 1%"                                      # rounds to 0 but is above 0
    assert pv.chance_text(0.2, 20) == "20%"


def test_band_collapse_and_no_rail():
    assert pv.tool_projection(60, 60, SHARE, CURVE, 0.1) is None
    assert pv.tool_projection(40, 70, [0.0, 0.0, 0.0, 0.0], CURVE, 0.1) is None        # stays at today's level: nothing
    one = pv.rail_geometry(40, 70, 53.0, 54.0, 54.5, 55.5)                          # band at one level L = 55 -> 50..55
    assert (one["a"], one["b"], one["n"], one["outer"]) == (50, 55, 55, False)
    at_today = pv.rail_geometry(40, 70, 40.5, 41.0, 41.5, 52.0)                     # L == today: no band, no mark
    assert not at_today["mid"] and at_today["n"] is None and (at_today["b"], at_today["c"]) == (40, 50)
    no_outer = pv.rail_geometry(40, 70, 44.0, 47.0, 51.0, 52.0)                     # g5(v10) == g5(v25): no outer segment
    assert no_outer["mid"] and not no_outer["outer"]
    clamp = pv.rail_geometry(40, 60, 39.0, 70.0, 75.0, 80.0)                        # clamped to today..potential
    assert (clamp["a"], clamp["b"], clamp["c"], clamp["n"]) == (40, 60, 60, 60)


def test_pitcher_tool_fallback_switch_reads_at_least():
    t = pv.tool_projection(40, 75, SHARE, CURVE, 0.0069, at_least=True)
    assert _text_at(t, 30) == "40 today"
    assert _text_at(t, 48).startswith("50 · his middle outcome · he gets this far ")
    assert _text_at(t, 75).startswith("75 · scouted potential · he gets this far ")
    assert "1 in" not in _text_at(t, 75).replace("1 in 10", "")
    assert pv.PITCHER_TOOLS_AT_LEAST is False                                          # measured: per-level odds stay
    assert pv.is_uneven([20, 10, 30, 5, 12, 4, 19]) is True                            # 12 is a secondary interior peak
    assert pv.is_uneven([20, 30, 25, 15, 10]) is False


def test_tool_projections_hitters_share_one_closure_pitchers_their_own():
    hit = {"kind": "hitter", "share_at": SHARE, "share_curve": CURVE, "pot_odds": 0.0069}
    out = pv.tool_projections(hit, {"eye": (40, 75), "gap": (40, 70), "power": (60, 60)})
    assert set(out) == {"eye", "gap", "power"}                                     # §7i: power (60/60) reads "no development projected"
    pit = {"kind": "pitcher", "movement_tool": "hra",
           "tools": {"stuff": {"share_at": [0.25, 0.48, 0.77, 1.0], "share_curve": CURVE, "p_reach": 0.1367},
                     "movement": {"share_at": [0.0, 0.48, 0.81, 1.0], "share_curve": CURVE, "p_reach": 0.1445},
                     "control": {"share_at": [0.0, 0.33, 0.65, 0.92], "share_curve": CURVE, "p_reach": 0.0645}}}
    out = pv.tool_projections(pit, {"stuff": (40, 80), "movement": (45, 60), "hra": (45, 60), "control": (35, 65)})
    assert set(out) == {"stuff", "hra", "control"}                  # the league's movement tool is HRA
    assert _text_at(out["stuff"], 80).startswith("80 · scouted potential · ends here")
    assert _text_at(out["control"], 65).startswith("65 · scouted potential · ends here")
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
    assert "Scouted potential 69 · 1%" in svg and "MLB COFs average 48" in svg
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


# --------------------------------------------------------------------------- the Outlook panel and comps
def _chart(probs):
    from statsplusplus.models.outcome import OUTCOME_BUCKETS
    return {"bars": [{"label": OUTCOME_BUCKETS[i], "prob": p, "pct": round(100 * p), "kind": "other", "most_likely": False}
                     for i, p in enumerate(probs)], "fv": 45, "fv_x": 0.4, "upside": 55, "upside_x": 0.6}


def test_outlook_sentence_uses_the_bars_bucket_edges():
    probs = (0.30, 0.20, 0.15, 0.15, 0.10, 0.07, 0.03)
    ol = pv.outlook_panel(_chart(probs), probs, [0.4, 1.9], {"pot_grade": 63.4, "pot_odds": 1 / 140}, 0.9)
    assert ol["sentence"] == "35% solid regular (50) or better · 10% star (60+) · 30% never a regular"
    assert ol["nums"] == (35, 10, 30)
    assert [b["war"] for b in ol["bars"]] == ["under ½ WAR", "~½ WAR", "~1 WAR", "~2 WAR", "~3 WAR", "~4 WAR", "5+ WAR"]
    assert ol["pot"] == {"x": 0.9, "grade": 65, "odds": "1%"}
    assert ol["mid"] == [0.4, 1.9]
    small = (0.002, 0.3, 0.3, 0.2, 0.1, 0.098, 0.0)
    assert "under 1% never a regular" in pv.outlook_panel(_chart(small), small, [], None, None)["sentence"]
    assert pv.outlook_panel(_chart(small), small, [], None, None)["pot"] is None


def test_established_line():
    assert pv.established_line([(28, 2.1), (29, 2.0), (30, 1.8)]) == "Projects about 2.1 WAR a season through age 30"
    assert pv.established_line([(31, 3.0), (32, 2.4), (33, 1.9)]) == "Projects about 3.0 WAR a season now, about 1.9 by age 33"
    assert pv.established_line([]) is None


def test_comp_markers_place_named_and_hollow_markers_on_the_war_scale():
    picks = [{"label": "1 in 10", "q": 0.9, "war": 3.3, "comp": {"pid": 7, "name": "A Star", "team": "BOS", "age": 28, "war": 3.1}},
             {"label": "Middle", "q": 0.5, "war": 1.8, "comp": None},
             {"label": "If he stalls", "q": 0.25, "war": 1.0, "comp": {"pid": 8, "name": "B Guy", "team": "NYY", "age": 30, "war": 1.1}}]
    m = pv.comp_markers(picks)
    assert m is not None and [x["name"] for x in m["markers"]] == ["B Guy", "No close match", "A Star"]
    xs = [x["x"] for x in m["markers"]]
    assert xs == sorted(xs) and all(0 <= x <= 100 for x in xs)
    assert m["markers"][2]["color"] == pv.UPC and m["markers"][1]["color"] == pv.BANDC
    assert m["markers"][0]["tip_side"] == "l" and m["markers"][2]["tip_side"] == "r"     # tooltip stays inside the panel
    assert pv.comp_markers([]) is None


# --------------------------------------------------------------------------- the pitcher bell (§6z2): shares counted in WAR
SP_COMP = [30, 33, 36, 38, 40, 42, 44, 46, 48, 50, 52, 54, 56, 58, 60, 62, 64, 66, 68, 70]
SP_WAR = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2, 1.5, 1.8, 2.1, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.2, 4.5, 5.0, 5.5]
# A Sampayo-like arm: low floor WAR, a modest middle half, a thin upside, potential far above today.
MARKS = (0.1, 0.9, 2.0, 3.1, 4.4)


def test_pool_quantile_inverts_peer_share():
    for s in (5.0, 25.0, 50.0, 75.0, 95.0):
        assert pv.peer_share(SP_COMP, pv.pool_quantile(SP_COMP, s)) == pytest.approx(s, abs=3.0)


def test_pitcher_bell_shares_are_monotone_and_counted_in_war():
    b = pv.peer_bell(SP_COMP, 30, bucket="SP", peak=[0, 0, 0, 0, 0], potential=70, war_pool=SP_WAR, marks_war=MARKS)
    assert b is not None and b["prospect"]
    sh = b["shares"]
    assert sh["now"] <= sh["a"] <= sh["z"] <= sh["u"] <= sh["pot"]
    assert sh["now"] == pytest.approx(pv.peer_share(SP_WAR, MARKS[0]), abs=0.05)
    assert sh["a"] == pytest.approx(pv.peer_share(SP_WAR, MARKS[1]), abs=0.05)
    assert sh["u"] == pytest.approx(pv.peer_share(SP_WAR, MARKS[3]), abs=0.05)


def test_pitcher_bell_band_is_narrower_than_the_straight_line_method():
    # Straight line: composite 30 today to 70 potential; the middle half at the line's WAR fractions spans the field.
    line = [30 + (w - MARKS[0]) / (MARKS[4] - MARKS[0]) * 40 for w in MARKS]
    old = pv.peer_bell(SP_COMP, 30, bucket="SP", peak=[0, line[1], 0, line[2], line[3]], potential=70)
    new = pv.peer_bell(SP_COMP, 30, bucket="SP", peak=[0, 0, 0, 0, 0], potential=70, war_pool=SP_WAR, marks_war=MARKS)
    assert old is not None and new is not None
    assert new["shares"]["z"] - new["shares"]["a"] <= old["shares"]["z"] - old["shares"]["a"]


def test_pitcher_bell_without_war_pool_and_hitters_are_unchanged():
    a = pv.peer_bell(POOL, 42, bucket="COF", peak=PEAK, potential=69)
    b = pv.peer_bell(POOL, 42, bucket="COF", peak=PEAK, potential=69, war_pool=None, marks_war=None)
    assert a is not None and b is not None and a["svg"] == b["svg"] and a["shares"] == b["shares"]


def test_war_marks_reads_the_stored_view():
    d = {"w0": 0.1, "w1": 4.4, "peak_war": [0.2, 0.9, 1.5, 2.0, 3.1]}
    assert pv.war_marks(d) == (0.1, 0.9, 2.0, 3.1, 4.4)


# ---- bell label layout (§6z4): equal shares merge, close labels stagger, no boxes overlap

def _boxes(placed):
    return [(d["row"], d["lx"] - d["w"] / 2, d["lx"] + d["w"] / 2) for d in placed]


def _lab(x, txt):
    return {"x": x, "txt": txt}


def _assert_clear(placed, width=560.0):
    b = _boxes(placed)
    for i, (r, a, z) in enumerate(b):
        assert 12 - 1e-6 <= a and z <= width - 12 + 1e-6
        for r2, a2, z2 in b[i + 1:]:
            if r == r2:
                assert z <= a2 or z2 <= a                                 # same row: boxes never overlap
    for i, p in enumerate(placed):
        for q in placed[i + 1:]:
            if p["row"] != q["row"]:
                assert abs(p["lx"] - q["lx"]) >= (p["w"] + q["w"]) / 4 - 1e-6   # other row: staggered, not stacked


@pytest.mark.parametrize("xs", [
    [300, 301, 302, 303, 304],                                    # all five within a few points
    [400, 400],                                                   # Now == middle low
    [300, 300, 300],
    [20, 30, 540, 545],                                           # edges
])
def test_place_never_overlaps(xs):
    txts = ["83%", "83–89%", "92%", "92%", "100%"]
    placed = pv._place([_lab(x, txts[i % 5]) for i, x in enumerate(xs)], 560.0)
    assert len(placed) == len(xs)
    _assert_clear(placed)


def test_place_now_equal_middle_low_reads_as_two_labels():
    placed = pv._place([_lab(400, "83%"), _lab(405, "83–89%")], 560.0)
    _assert_clear(placed)
    assert abs(placed[0]["lx"] - placed[1]["lx"]) > 15


def _bell_with_marks(now, a, z, u, pot):
    pool = [float(x) for x in range(30, 80)]
    return pv.peer_bell(pool, now, bucket="RP", peak=[0, a, 0, z, u], potential=pot)


def test_bell_equal_shares_merge_into_one_label_with_both_names():
    b = _bell_with_marks(50, 55, 62, 79, 79)                     # 1 in 10 and potential at the top of the pool
    assert b is not None
    assert b["shares"]["u"] == b["shares"]["pot"]
    labels = _labels(b["svg"])
    assert labels.count(f"{b['shares']['u']:.0f}%") == 1
    assert "1 in 10 · above his scouted potential: better than" in b["svg"]       # §7i: at or above potential, one mark


def test_bell_now_and_middle_low_keep_two_labels():
    b = _bell_with_marks(50, 50, 62, 70, 75)
    assert b is not None
    labels = _labels(b["svg"])
    assert len(labels) == 4 and f"{b['shares']['now']:.0f}%" in labels


# --------------------------------------------------------------------------- the pitch rails (§6z5)
def test_pitch_rail_has_two_segments_a_notch_and_values_only():
    t = pv.pitch_projection(40, 75, [0.1, 0.4, 0.6], 0.25)        # v75 43.5, v50 48.75, v25 54.0, v10 61.0
    assert t is not None
    assert (t["a"], t["n"], t["b"], t["c"]) == (45, 50, 55, 60)
    mid, outer = t["segments"]
    assert (mid["from"], mid["to"], outer["from"], outer["to"]) == (45, 55, 55, 60)
    assert mid["bg"].endswith("0.78)") and outer["bg"].endswith("0.42)")               # middle half brighter
    assert mid["border"] == pv.GRADE_HEX[55] and outer["border"] == pv.GRADE_HEX[60]
    assert t["notch"] == pytest.approx(pv.bar_pct(50), abs=0.01)
    texts = [z[2] for z in _zones(t)]
    assert not any("%" in x or "1 in 1" in x.replace("1 in 10", "") for x in texts)      # values only, no odds
    # §7i: one line per level, the tools' frame; the stretch (g-5, g] names g (levels 40..75, a 45, n 50, b 55, c 60)
    assert _text_at(t, 39) == "40 today" and _text_at(t, 40) == "40 today"
    assert _text_at(t, 42) == "45 · short of his middle outcomes" and _text_at(t, 45) == "45 · short of his middle outcomes"
    assert _text_at(t, 48) == "50 · his middle outcome"
    assert _text_at(t, 52) == "55 · within his middle outcomes"
    assert _text_at(t, 58) == "60 · 1 in 10 gets this far"
    assert _text_at(t, 62) == "65 · above his 1 in 10" and _text_at(t, 68) == "70 · above his 1 in 10"
    assert _text_at(t, 75) == "75 · scouted potential"
    assert len({x for x in texts}) == len(texts) == 8                                 # one line per level
    assert pv.pitch_projection(60, 60, [0.1, 0.4, 0.6]) is None
    assert pv.pitch_projection(40, 70, [0.0, 0.0, 0.0]) is None                          # he stays where he is: no rail
    only_outer = pv.pitch_projection(40, 70, [0.0, 0.0, 0.5])
    assert only_outer is not None and len(only_outer["segments"]) == 1 and only_outer["notch"] is None


def test_tool_projections_read_pitch_keys():
    detail = {"kind": "pitcher", "movement_tool": "movement", "tools": {},
              "pitches": {"sld": {"share": [0.1, 0.4, 0.6], "share50": 0.25}, "chg": {"share": [0.0, 0.0, 0.0]}}}
    out = pv.tool_projections(detail, {"pitch:sld": (40, 75), "pitch:chg": (40, 60), "pitch:fst": (50, 70)})
    assert set(out) == {"pitch:sld", "pitch:chg"} and out["pitch:sld"]["notch"] is not None
    assert _zones(out["pitch:chg"])[0][2] == "no development projected"


def test_rated_rows_print_no_numbers_beside_the_bar_and_read_the_stored_zones():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[2] / "web" / "templates" / "player.html").read_text()
    macro = html.split("macro rail_row(", 1)[1].split("endmacro", 1)[0]
    assert "data-hover=" in macro and "tp-notch" in macro and "grade-pot" in macro
    after_track = macro.rsplit("</span></span>", 1)[1]
    assert "{{" not in after_track                                                     # nothing after the bar
    assert 'class="edge"' not in html and "tp-edge" not in html
    js = html.split("// Rated-row hover", 1)[1].split("function openPlayerTab", 1)[0]
    assert "of the time" not in js and "fmt(" not in js and "Math.round" not in js     # all wording comes from the zones


def test_hitter_rails_read_each_tools_own_marks_with_the_shared_share_as_fallback():
    own = {"share_at": [0.1, 0.2, 0.4, 0.7], "share_curve": CURVE, "p_reach": 0.25}
    hit = {"kind": "hitter", "share_at": SHARE, "share_curve": CURVE, "pot_odds": 0.0069,
           "tools": {"eye": own, "avoidk": dict(own, p_reach=0.01)}}
    out = pv.tool_projections(hit, {"eye": (40, 75), "krate": (40, 70), "babip": (40, 70), "gap": (40, 70)})
    # the tool's own marks (40 + share x 35 = 43.5, 47, 54, 64.5 -> levels 45, 45, 55, 65) ...
    assert (out["eye"]["a"], out["eye"]["n"], out["eye"]["b"], out["eye"]["c"]) == (45, 45, 55, 65)
    # ... and the unit's shared marks for a rating without its own (BABIP) and an older detail (gap)
    shared = pv.tool_projection(40, 70, SHARE, CURVE)
    assert out["babip"]["hover"] == shared["hover"] and out["gap"]["hover"] == shared["hover"]
    assert out["krate"]["hover"] != shared["hover"]


def test_pitch_levels_beyond_the_middle_half_and_potential_that_is_the_one_in_ten_end():
    t = pv.pitch_projection(40, 75, [0.05, 0.3, 0.5], 0.2)
    wide = pv.pitch_projection(40, 75, [0.1, 0.3, 0.9])           # v10 71.5 -> c 70: levels 60, 65 beyond, 70 the end
    assert _text_at(wide, 58) == "60 · beyond his middle outcomes" and _text_at(wide, 68) == "70 · 1 in 10 gets this far"
    cap = pv.pitch_projection(40, 60, [0.1, 0.3, 1.0])            # 1 in 10 end == potential: reads scouted potential
    assert _text_at(cap, 59) == "60 · scouted potential" and t is not None


def test_pitch_stretch_above_today_names_the_next_level_not_today():
    t = pv.pitch_projection(40, 75, [0.3, 0.5, 0.7])              # v75 50.5 -> the middle half starts at 50 (levels 45 below it)
    assert (t["a"], t["lo"] if "lo" in t else t["cur"]) == (50, 40)
    assert _text_at(t, 41) == "45 · short of his middle outcomes"                       # 40-45 stretch names 45, not today
    assert _text_at(t, 45) == "45 · short of his middle outcomes" and _text_at(t, 40) == "40 today"


def test_no_development_row_keeps_the_row_with_one_hover():
    detail = {"kind": "pitcher", "movement_tool": "movement", "tools": {"stuff": {"share_at": [0, 0, 0, 0], "share_curve": CURVE, "p_reach": 0.0}},
              "pitches": {"scr": {"share": [0.0, 0.0, 0.0]}}}
    out = pv.tool_projections(detail, {"stuff": (50, 51), "pitch:scr": (23, 24), "control": (50, 60)})
    assert set(out) == {"stuff", "pitch:scr"}                                         # control has no stored tool: nothing claimed
    for k in ("stuff", "pitch:scr"):
        assert _zones(out[k]) == [[20.0, 80.0, "no development projected"]] and out[k]["segments"] == []
    hit = {"kind": "hitter", "share_at": SHARE, "share_curve": CURVE, "pot_odds": 0.0069, "tools": {}}
    assert _zones(pv.tool_projections(hit, {"eye": (60, 60)})["eye"])[0][2] == "no development projected"
    assert pv.tool_projections(None, {"eye": (60, 60)}) == {}


def test_bell_one_mark_when_one_in_ten_is_at_or_above_potential():
    pool = [float(x) for x in range(30, 80)]
    b = pv.peer_bell(pool, 42, bucket="COF", peak=[0, 46, 0, 52, 60], potential=57)       # 1 in 10 (60) above potential (57)
    assert b is not None and "1 in 10 · above his scouted potential: better than" in b["svg"]
    assert "scouted potential: better than" not in b["svg"].replace("above his scouted potential: better than", "")
    assert "stroke-dasharray=\"2 1.5\"" not in b["svg"]                                    # no potential ring
    labels = _labels(b["svg"])
    assert len(labels) == 3                                                              # Now, middle half, one upside mark
    b2 = pv.peer_bell(pool, 42, bucket="COF", peak=[0, 46, 0, 52, 57], potential=57)       # equal: also one mark
    assert "above his scouted potential" in b2["svg"]
    ok = pv.peer_bell(pool, 42, bucket="COF", peak=[0, 46, 0, 52, 56], potential=57)       # potential above: both marks
    assert "above his scouted potential" not in ok["svg"] and "Scouted potential: better than" in ok["svg"]


def test_pitcher_bell_potential_is_not_lifted_to_the_one_in_ten():
    marks = (0.1, 0.9, 2.0, 3.1, 2.5)                          # potential WAR 2.5 below the 1 in 10 (3.1)
    b = pv.peer_bell(SP_COMP, 30, bucket="SP", peak=[0, 0, 0, 0, 0], potential=70, war_pool=SP_WAR, marks_war=marks)
    assert b is not None and b["shares"]["pot"] < b["shares"]["u"]
    assert "1 in 10 · above his scouted potential" in b["svg"]
    assert b["shares"]["now"] <= b["shares"]["a"] <= b["shares"]["z"] <= b["shares"]["u"]
