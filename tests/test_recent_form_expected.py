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

from _expected_league import make_league, make_rich_league

KEYS = {"shown", "reason", "value", "low", "high", "weak", "note", "weak_note", "reason_text"}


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
    assert e == {"shown": False, "reason": "short_window", "value": None, "low": None, "high": None, "weak": False, "note": None,
                 "weak_note": None, "reason_text": ef.REASONS["short_window"]}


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
    axis_a, axis_b = a.pop("axis"), b.pop("axis")
    assert a == b                                           # standing, band, league, points, cards: all identical
    assert axis_a["plain"] == axis_b["plain"] and axis_a["windows"] == axis_b["windows"]      # the band only widens the shown range
    assert axis_a["lo"] <= axis_b["lo"] and axis_a["hi"] >= axis_b["hi"]


def test_a_pitchers_reply_has_a_band_for_every_stat_of_his_menu_including_the_default(tmp_path):
    d, info = make_rich_league(tmp_path, n=130, side="pitcher", lines=True)
    pid = next(iter(info))
    opening = run(d, pid)                                                  # the panel opens on wOBA against for a pitcher
    assert opening["stat"] == "woba" and opening["expected"]["shown"] is True
    for stat in ("woba", "fip", "k_minus_bb", "k_pct", "bb_pct"):
        e = run(d, pid, window=100, stat=stat)["expected"]
        assert e["shown"] is True and e["low"] < e["value"] < e["high"], (stat, e)
    fip = run(d, pid, window=100, stat="fip")["expected"]
    assert 2.0 < fip["value"] < 7.0                                        # earned run average scale, not a per-batter rate


def test_a_weak_band_is_shown_flagged_and_says_the_ratings_explain_little(tmp_path):
    d, truth = make_league(tmp_path, related=False)
    j = run(d, next(iter(truth)), window=100, stat="k_pct")
    e = j["expected"]
    assert e["shown"] is True and e["weak"] is True and e["reason"] is None
    assert e["weak_note"] == ef.WEAK_NOTE == "Ratings explain little of this stat, so the usual range is wide."
    assert e["note"].endswith(ef.WEAK_NOTE) and e["note"].startswith(rf.EXPECTED_NOTE)
    strong, _ = make_league(tmp_path / "s")
    e2 = run(strong, 100, window=100, stat="k_pct")["expected"]
    assert e2["shown"] is True and e2["weak"] is False and e2["weak_note"] is None and e2["note"] == rf.EXPECTED_NOTE


def test_a_band_that_does_not_hold_its_coverage_has_no_band_and_a_plain_reason(tmp_path):
    d, info = make_rich_league(tmp_path, n=120, seed=3, drift=0.12)
    e = run(d, next(iter(info)), window=100, stat="k_pct")["expected"]
    assert e["shown"] is False and e["reason"] == "poor_coverage" and e["note"] is None and e["weak"] is False
    assert e["reason_text"] == ef.REASONS["poor_coverage"]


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


def test_a_short_window_is_judged_before_a_missing_rating(tmp_path):
    d, truth = make_league(tmp_path, side="pitcher")
    assert run(d, next(iter(truth)), window=25, stat="woba")["expected"]["reason"] == "short_window"
    e = run(d, next(iter(truth)), window=100, stat="woba")["expected"]                   # his league's export has no movement rating
    assert e["reason"] == "missing_ratings" and e["reason_text"] == ef.REASONS["missing_ratings"]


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
    monkeypatch.setattr(ef, "expectation", lambda *a, **k: {"shown": False, "reason": "building", "value": None, "low": None, "high": None, "weak": False})
    e = run(d, next(iter(truth)), window=100, stat="k_pct")["expected"]
    assert e == {"shown": False, "reason": "building", "value": None, "low": None, "high": None, "weak": False, "note": None,
                 "weak_note": None, "reason_text": ef.REASONS["building"]}
