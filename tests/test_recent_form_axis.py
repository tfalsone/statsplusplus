"""tests/test_recent_form_axis.py: one y range per player and stat on the Recent form chart (#145), and BAND_Z.

The reply's ``axis`` is made once from the 50, 100 and 200 windows (their lines, the league value and their bands), so the
chart does not rescale when the reader switches windows and the band visibly widens as the window shrinks. ``plain`` is the
same range without the bands (a hidden band must not stretch the axis). ``BAND_Z`` scales only the drawn band.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))

from statsplusplus import rolling_stats as rs
from statsplusplus.data import expected_form as ef
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data import recent_form as rf
from statsplusplus.data.db import get_connection

from _expected_league import SEASON, make_league, make_rich_league


@pytest.fixture(autouse=True)
def _fresh_cache():
    ef.clear_cache()
    rf.clear_axis_cache()
    reader.clear_contact_cache()
    yield
    ef.clear_cache()
    rf.clear_axis_cache()
    reader.clear_contact_cache()


@pytest.fixture(scope="module")
def pitchers(tmp_path_factory):
    return make_rich_league(tmp_path_factory.mktemp("axis_pitchers"), n=130, side="pitcher", lines=True)


def run(d, pid, **kw):
    conn = get_connection(d)
    try:
        return rf.recent_form(conn, d, pid, **kw)
    finally:
        conn.close()


def drawn(j):
    return [p["v"] for p in j["points"] if p["v"] is not None]


def test_the_axis_is_the_same_for_every_banded_window_and_holds_each_ones_line_and_band(pitchers):
    d, info = pitchers
    pid = next(iter(info))
    replies = {w: run(d, pid, window=w, stat="k_pct") for w in (50, 100, 200)}
    axes = [replies[w]["axis"] for w in (50, 100, 200)]
    assert axes[0] == axes[1] == axes[2] and axes[0]["windows"] == [50, 100, 200]
    a = axes[0]
    for w, j in replies.items():
        e = j["expected"]
        assert e["shown"] is True
        assert a["lo"] <= min(drawn(j)) and max(drawn(j)) <= a["hi"]                       # every window's line fits
        assert a["lo"] <= e["low"] and e["high"] <= a["hi"]                                 # and every window's band
        assert a["plain"]["lo"] <= min(drawn(j)) and max(drawn(j)) <= a["plain"]["hi"]
    lines = [v for j in replies.values() for v in drawn(j)] + [replies[50]["league"]]
    bands = [x for j in replies.values() for x in (j["expected"]["low"], j["expected"]["value"], j["expected"]["high"])]
    assert a["plain"] == {"lo": min(lines), "hi": max(lines)}                               # plain: the lines and the league only
    assert (a["lo"], a["hi"]) == (min(lines + bands), max(lines + bands))
    widths = [replies[w]["expected"]["high"] - replies[w]["expected"]["low"] for w in (200, 100, 50)]
    assert widths[0] < widths[1] < widths[2]                     # on one range, the band is visibly wider at 50 than at 200


def test_the_25_window_carries_the_same_axis(pitchers):
    d, info = pitchers
    pid = next(iter(info))
    assert run(d, pid, window=25, stat="k_pct")["axis"] == run(d, pid, window=100, stat="k_pct")["axis"]


def test_without_a_band_the_axis_is_the_plain_range(pitchers, monkeypatch):
    d, info = pitchers
    pid = next(iter(info))
    with_band = run(d, pid, window=100, stat="k_pct")["axis"]

    def boom(*a, **k):
        raise ValueError("fit failed")
    monkeypatch.setattr(ef, "expectation", boom)
    rf.clear_axis_cache()
    without = run(d, pid, window=100, stat="k_pct")
    assert without["expected"]["shown"] is False
    a = without["axis"]
    assert (a["lo"], a["hi"]) == (a["plain"]["lo"], a["plain"]["hi"]) and a["plain"] == with_band["plain"]


def test_a_hitter_offered_fewer_windows_gets_a_range_from_those_only(tmp_path):
    d, truth = make_league(tmp_path)
    pid = next(iter(truth))
    j = run(d, pid, window=50, stat="k_pct")
    offered = [x["n"] for x in j["windows"] if x["available"] and x["n"] in rf.AXIS_WINDOWS]
    assert j["axis"] is None if not offered else j["axis"]["windows"] == offered


def test_the_extra_windows_are_rolled_once_per_player_and_stat(pitchers, monkeypatch):
    d, info = pitchers
    pid = next(iter(info))
    run(d, pid, window=100, stat="bb_pct")                        # the league fits and the axis lines are made here
    calls = []
    real = rs.rolling_stat

    def counting(series, window, key, **kw):
        calls.append((window, key))
        return real(series, window, key, **kw)
    monkeypatch.setattr(rs, "rolling_stat", counting)
    for w in (50, 200):
        calls.clear()
        assert run(d, pid, window=w, stat="bb_pct")["axis"]["windows"] == [50, 100, 200]
        assert calls and {cw for cw, _ in calls} == {w}, calls         # cached: only the window asked for is rolled
    rf.clear_axis_cache()
    calls.clear()
    run(d, pid, window=100, stat="bb_pct")
    assert sorted({w for w, k in calls if k == "bb_pct"}) == [50, 100, 200]           # uncached: the two other windows are rolled


def test_band_z_of_one_reproduces_the_band_exactly_and_scales_only_the_drawing(pitchers, monkeypatch):
    assert ef.BAND_Z == 1.0
    d, info = pitchers
    pid = next(iter(info))
    conn = get_connection(d)
    try:
        e = ef.expectation(conn, d, pid, "pitcher", "k_pct", 100, SEASON)
        fit = ef.league_fits(conn, d, SEASON, "pitcher").fits["k_pct"]
        ratings = ef._read_ratings_for(conn, pid, ef.BAND_STATS["pitcher"]["k_pct"][1], "20-80")
        value, half = ef.expected_range(fit, ratings, pid, 100)
        assert e["value"] == pytest.approx(100 * value) and e["low"] == pytest.approx(100 * (value - half))
        assert e["high"] == pytest.approx(100 * (value + half))                       # today's band: +/- 1 x the spread
        usable = fit.usable
        monkeypatch.setattr(ef, "BAND_Z", 0.5)
        narrow = ef.expectation(conn, d, pid, "pitcher", "k_pct", 100, SEASON)
        assert narrow["value"] == pytest.approx(e["value"])
        assert narrow["high"] - narrow["low"] == pytest.approx((e["high"] - e["low"]) / 2)
        assert ef.league_fits(conn, d, SEASON, "pitcher").fits["k_pct"].usable is usable       # the gate does not read it
    finally:
        conn.close()
