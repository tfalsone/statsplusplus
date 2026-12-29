"""tests/test_recent_form_pitcher.py: the Recent form panel for pitchers (#145, pitcher axis).

A pitcher's chart has one point per batter faced and its x axis is the count of batters faced, because a starter faces
about 22 batters on one date and a date axis would draw them as one vertical stalk. A window is offered once the
pitcher has faced at least the window plus 30 batters. A hitter keeps one point per game day on a date axis.
Expected numbers are worked out by hand from the rows the tests write.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_recent_form import (  # noqa: E402,F401  (the fixtures are used by name)
    BB, GO, HR, HITTER, K_, PITCHER, S, _fresh_cache, api_row, background, hand_woba, make_league, run, seed)

PATTERN = [K_, S, BB, GO, HR, K_, GO]            # repeating results; a mix so every window has its own value


def appearances(sizes, *, pitcher=PITCHER, start_id=1, every_days=5, first=date(2034, 4, 1)):
    """Rows for a pitcher's outings: outing i faces sizes[i] batters on one date, every_days apart. Returns (rows, codes)."""
    rows, codes, pid = [], [], start_id
    for i, size in enumerate(sizes):
        day = (first + timedelta(days=i * every_days)).isoformat()
        for _ in range(size):
            c = PATTERN[len(codes) % len(PATTERN)]
            rows.append(api_row(pid, day, c, pitcher=pitcher, game=1000 + i))
            codes.append(c)
            pid += 1
    return rows, codes


STARTER_SIZES = [24] * 27 + [23]                  # 28 starts, 671 batters faced: a season's worth, like a 163-inning starter
assert sum(STARTER_SIZES) == 671


def starter(tmp_path):
    d = make_league(tmp_path)
    rows, codes = appearances(STARTER_SIZES)
    seed(d, rows + background(6000, 5))
    return d, codes


# --- a starter: 28 starts used to give 21 to 27 points and so no window at all


def test_a_season_of_starts_offers_all_four_windows_with_a_point_for_every_batter(tmp_path):
    d, _ = starter(tmp_path)
    out = run(d, PITCHER)
    by = {w["n"]: w for w in out["windows"]}
    assert [by[w]["available"] for w in (25, 50, 100, 200)] == [True] * 4
    assert [by[w]["points"] for w in (25, 50, 100, 200)] == [647, 622, 572, 472]      # 671 - window + 1 window ends
    assert all(by[w]["reason"] is None for w in by)
    assert out["default_window"] == 200 and out["window"] == 200                      # the longest window on offer


def test_a_starters_chart_has_a_point_per_batter_thinned_to_140_and_x_is_batters_faced(tmp_path):
    d, codes = starter(tmp_path)
    out = run(d, PITCHER, window=100)
    pts = out["points"]
    assert out["x"] == "bf" and len(pts) == 140
    assert pts[0]["pa"] == 100 and pts[-1]["pa"] == 671                               # both ends kept: first full window, now
    assert [p["pa"] for p in pts] == sorted({p["pa"] for p in pts})                    # strictly increasing: no two points share an x
    for p in (pts[0], pts[70], pts[-1]):                                               # the value is the hand-computed wOBA against
        assert p["v"] == pytest.approx(hand_woba(codes[p["pa"] - 100:p["pa"]]), abs=1e-4)
    assert pts[-1]["v"] == pytest.approx(out["current"], abs=1e-4)


def test_the_tooltip_date_is_that_of_the_last_batter_in_the_window(tmp_path):
    d, _ = starter(tmp_path)
    pts = run(d, PITCHER, window=100)["points"]
    for p in pts:
        outing = (p["pa"] - 1) // 24 if p["pa"] <= 648 else 27                        # the 28th start faces 23, after 27 x 24 = 648
        assert p["d"] == (date(2034, 4, 1) + timedelta(days=5 * outing)).isoformat()


def test_a_window_is_offered_from_exactly_the_window_plus_30_batters_faced(tmp_path):
    d = make_league(tmp_path)
    rows, _ = appearances([20, 20, 14])                                                # 54 = 25 + 29: not yet
    seed(d, rows + background(6000, 5))
    w = {x["n"]: x for x in run(d, PITCHER, window=25)["windows"]}[25]
    assert not w["available"] and w["reason"] == "needs 1 more BF"
    d2 = make_league(tmp_path / "b")
    rows, _ = appearances([20, 20, 15])                                                # 55 = 25 + 30: offered
    seed(d2, rows + background(6000, 5))
    out = run(d2, PITCHER, window=25)
    w = {x["n"]: x for x in out["windows"]}[25]
    assert w["available"] and w["reason"] is None and w["points"] == 31 == len(out["points"])


def test_the_reasons_are_in_batters_faced(tmp_path):
    d = make_league(tmp_path)
    rows, _ = appearances([20, 20, 20, 20, 20, 20])                                    # 120 BF
    seed(d, rows + background(6000, 5))
    by = {w["n"]: w for w in run(d, PITCHER)["windows"]}
    assert [by[w]["available"] for w in (25, 50, 100, 200)] == [True, True, False, False]
    assert by[100]["reason"] == "needs 10 more BF" and by[200]["reason"] == "120 BF so far"


# --- a reliever: 1 to 4 batters an outing


def test_a_reliever_with_one_to_four_batters_an_outing_gets_one_point_per_batter(tmp_path):
    d = make_league(tmp_path)
    sizes = [1, 3, 4, 2, 1, 4, 3, 2] * 8                                               # 64 outings, 160 BF
    rows, codes = appearances(sizes, every_days=2)
    seed(d, rows + background(6000, 5))
    out = run(d, PITCHER)
    by = {w["n"]: w for w in out["windows"]}
    assert [by[w]["available"] for w in (25, 50, 100, 200)] == [True, True, True, False]
    assert by[100]["points"] == 61 and by[200]["reason"] == "160 BF so far"
    assert out["default_window"] == 100 and len(out["points"]) == 61                    # fewer than 140: none thinned
    last = out["points"][-1]
    assert last["pa"] == 160 and last["v"] == pytest.approx(hand_woba(codes[-100:]), abs=1e-4)
    first = out["points"][0]                                                           # a window that ends inside an outing: that outing's date
    assert first["pa"] == 100 and first["d"] == rows[99]["date"]


def test_a_pitcher_with_too_few_batters_for_any_window_defaults_to_the_smallest(tmp_path):
    d = make_league(tmp_path)
    rows, _ = appearances([20, 20])
    seed(d, rows + background(6000, 5))
    out = run(d, PITCHER)
    assert out["default_window"] == 25 and not out["windows"][0]["available"]
    assert out["windows"][0]["reason"] == "needs 15 more BF"


def test_the_cards_follow_the_same_per_batter_series(tmp_path):
    d, _ = starter(tmp_path)
    out = run(d, PITCHER, window=100)
    assert len({c["key"] for c in out["cards"]}) == 5
    for c in out["cards"]:
        assert len(c["points"]) == 60 and c["points"][-1] == pytest.approx(c["value"], abs=1e-3), c["key"]


def test_the_payload_stays_small(tmp_path):
    d, _ = starter(tmp_path)
    out = run(d, PITCHER, window=25)
    assert len(json.dumps(out)) < 16_000


# --- hitters are unchanged


def test_a_hitter_keeps_the_date_axis_and_the_game_day_rule(tmp_path):
    d = make_league(tmp_path)
    rows = [api_row(i + 1, (date(2034, 3, 1) + timedelta(days=i // 4)).isoformat(), PATTERN[i % 7]) for i in range(400)]
    seed(d, rows + background(6000, 5))
    out = run(d, HITTER, window=25)
    assert out["x"] == "date" and len(out["points"]) == 94
    by = {w["n"]: w for w in out["windows"]}
    assert by[25]["points"] == 100 - 6                                                 # game days the window ends on: days 7..100
    assert out["window_hint"] == "Greyed out: under 30 game days."


def test_a_pitchers_hint_for_a_greyed_window_says_batters_faced(tmp_path):
    d, _ = starter(tmp_path)
    assert run(d, PITCHER)["window_hint"] == "Greyed out: needs 30 more batters faced than its size."
