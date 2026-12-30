"""tests/test_recent_form_expected.py: the ratings band in the Recent form payload (#145).

The ``expected`` block rides on the existing reply for the stat and window asked for. It never changes the league-relative
colour, verdict or any other field, and a fault in the fit costs the band, not the panel.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))

from statsplusplus.data import expected_form as ef
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data import recent_form as rf
from statsplusplus.data.db import get_connection

from _expected_league import make_league

KEYS = {"shown", "reason", "value", "low", "high", "note"}


@pytest.fixture(autouse=True)
def _fresh_cache():
    ef.clear_cache()
    reader.clear_contact_cache()
    yield
    ef.clear_cache()
    reader.clear_contact_cache()


def run(d, pid, **kw):
    conn = get_connection(d)
    try:
        return rf.recent_form(conn, d, pid, **kw)
    finally:
        conn.close()


def test_a_hitters_reply_carries_the_band_for_the_stat_and_window_asked_for(tmp_path):
    d, truth = make_league(tmp_path)
    pid = next(iter(truth))
    for window in (50, 100, 200):
        j = run(d, pid, window=window, stat="k_pct")
        e = j["expected"]
        assert set(e) == KEYS and e["shown"] is True and e["reason"] is None
        assert e["low"] < e["value"] < e["high"] and 5 < e["value"] < 40         # points of K%, not a fraction
        conn = get_connection(d)
        direct = ef.expectation(conn, d, pid, "batter", "k_pct", window, 2034)
        conn.close()
        assert {k: e[k] for k in ("shown", "value", "low", "high")} == {k: direct[k] for k in ("shown", "value", "low", "high")}
        assert e["note"] == rf.EXPECTED_NOTE
    assert run(d, pid, window=50, stat="k_pct")["expected"]["high"] - run(d, pid, window=50, stat="k_pct")["expected"]["low"] > \
        run(d, pid, window=200, stat="k_pct")["expected"]["high"] - run(d, pid, window=200, stat="k_pct")["expected"]["low"]


def test_a_window_under_50_has_a_reason_and_no_numbers(tmp_path):
    d, truth = make_league(tmp_path)
    e = run(d, next(iter(truth)), window=25, stat="k_pct")["expected"]
    assert e == {"shown": False, "reason": "short_window", "value": None, "low": None, "high": None, "note": None}


def test_the_band_never_changes_the_leagues_colour_the_verdict_or_any_other_field(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path)
    pid = next(iter(truth))
    with_band = run(d, pid, window=100, stat="k_pct")
    assert with_band["expected"]["shown"] is True

    def boom(*a, **k):
        raise ValueError("fit failed")
    monkeypatch.setattr(ef, "expectation", boom)
    ef.clear_cache()
    without = run(d, pid, window=100, stat="k_pct")
    assert without["expected"]["shown"] is False and without["expected"]["reason"] == "no_fit"
    a, b = dict(with_band), dict(without)
    a.pop("expected")
    b.pop("expected")
    assert a == b                                           # standing, band, league, points, cards: all identical


def test_the_stats_without_a_band_say_so_and_pitchers_get_theirs(tmp_path):
    d, truth = make_league(tmp_path, side="pitcher")
    pid = next(iter(truth))
    assert run(d, pid, window=100, stat="woba")["expected"]["reason"] == "not_offered"        # wOBA against has no band
    kbb = run(d, pid, window=100, stat="k_minus_bb")["expected"]
    assert kbb["shown"] and kbb["low"] < kbb["value"] < kbb["high"]
    k = run(d, pid, window=100, stat="k_pct")["expected"]
    assert k["shown"] and k["value"] > 0


def test_a_stat_the_leagues_fit_cannot_explain_has_no_band_and_says_why(tmp_path):
    d, truth = make_league(tmp_path, related=False)
    e = run(d, next(iter(truth)), window=100, stat="k_pct")["expected"]
    assert e["shown"] is False and e["reason"] == "weak" and e["note"] is None


def test_a_hitter_with_fewer_plate_appearances_than_the_window_has_no_band(tmp_path):
    d, truth = make_league(tmp_path)
    conn = get_connection(d)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (7, 'N', 20, 1, '1', 8, 0)")
    conn.execute("INSERT INTO ratings (player_id, snapshot_date, cntct, gap, pow, eye, ks) VALUES (7, '2034-09-30', 50, 50, 50, 50, 50)")
    for i in range(30):
        conn.execute("INSERT INTO plate_appearances (pa_id, year, date, game_id, game_type, batter_id, pitcher_id, result, sac) "
                     "VALUES (?, 2034, '2034-05-01', ?, 0, 7, 9000, 4, 0)", (900000 + i, 7000 + i // 4))
    conn.commit()
    conn.close()
    j = run(d, 7, window=100, stat="k_pct")
    assert j["enough"] is False and j["expected"]["reason"] == "short_series" and j["expected"]["shown"] is False


def test_a_league_too_small_to_fit_has_the_panel_and_no_band(tmp_path):
    d, truth = make_league(tmp_path, n=ef.MIN_POOL - 1)
    j = run(d, next(iter(truth)), window=100, stat="k_pct")
    assert j["available"] is True and j["expected"]["reason"] == "no_fit"


def test_a_leagues_export_without_the_ratings_needed_has_no_band(tmp_path):
    d, truth = make_league(tmp_path, ks_null=True)
    assert run(d, next(iter(truth)), window=100, stat="k_pct")["expected"]["reason"] == "missing_ratings"


def test_the_reply_is_plain_json(tmp_path):
    import json
    d, truth = make_league(tmp_path)
    json.dumps(run(d, next(iter(truth)), window=100, stat="k_pct"))


def add_hitter(d, pid, n):
    conn = get_connection(d)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (?, 'N', 20, 1, '1', 8, 0)", (pid,))
    conn.execute("INSERT INTO ratings (player_id, snapshot_date, cntct, gap, pow, eye, ks) VALUES (?, '2034-09-30', 50, 50, 50, 50, 50)", (pid,))
    for i in range(n):
        conn.execute("INSERT INTO plate_appearances (pa_id, year, date, game_id, game_type, batter_id, pitcher_id, result, sac) "
                     "VALUES (?, 2034, '2034-05-01', ?, 0, ?, 9000, 4, 0)", (900000 + pid * 100 + i, pid * 100 + i // 4, pid))
    conn.commit()
    conn.close()


def test_the_window_is_judged_before_the_series_so_a_25_window_on_a_short_series_says_short_window(tmp_path):
    d, truth = make_league(tmp_path)
    add_hitter(d, 8, 20)
    short = run(d, 8, window=25, stat="k_pct")
    assert short["enough"] is False and short["expected"]["reason"] == "short_window"        # 20 PA, window 25
    assert run(d, 8, window=100, stat="k_pct")["expected"]["reason"] == "short_series"      # a window of 50 or more he has not reached


def test_a_stat_without_a_band_says_so_whatever_the_window(tmp_path):
    d, truth = make_league(tmp_path, side="pitcher")
    for window in (25, 100):
        assert run(d, next(iter(truth)), window=window, stat="woba")["expected"]["reason"] == "not_offered"


@pytest.mark.parametrize("fault", [sqlite3.OperationalError("no such table: latest_ratings"), sqlite3.DatabaseError("locked"), OSError("gone")])
def test_a_database_or_file_fault_in_the_fit_costs_the_block_and_not_the_reply(tmp_path, monkeypatch, fault):
    d, truth = make_league(tmp_path)
    pid = next(iter(truth))
    with_band = run(d, pid, window=100, stat="k_pct")

    def boom(*a, **k):
        raise fault
    monkeypatch.setattr(ef, "expectation", boom)
    j = run(d, pid, window=100, stat="k_pct")
    assert j["expected"]["shown"] is False and j["expected"]["reason"] == "no_fit"
    a, b = dict(with_band), dict(j)
    a.pop("expected")
    b.pop("expected")
    assert a == b


def test_a_fit_still_being_built_is_passed_through_as_building_with_no_note(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path)
    monkeypatch.setattr(ef, "expectation", lambda *a, **k: {"shown": False, "reason": "building", "value": None, "low": None, "high": None})
    e = run(d, next(iter(truth)), window=100, stat="k_pct")["expected"]
    assert e == {"shown": False, "reason": "building", "value": None, "low": None, "high": None, "note": None}
