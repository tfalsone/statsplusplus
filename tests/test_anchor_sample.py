"""The runs -> WAR anchor sample (finalization STATUS §3bb): one PA basis, stints summed, the evaluation bucket."""
from __future__ import annotations

import sqlite3

import pytest

from statsplusplus.data.calibrate import _anchor_sample

BAT = ("ab", "h", "d", "t", "hr", "bb", "ibb", "hbp", "sf")


def _league(with_evaluation: bool = True) -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE latest_ratings (player_id INTEGER, cntct INTEGER)")
    c.execute("CREATE TABLE players (player_id INTEGER, pos INTEGER, role INTEGER)")
    c.execute("CREATE TABLE mlb_batting_stats (player_id INTEGER, year INTEGER, split_id INTEGER, war REAL, pa INTEGER, "
              + ", ".join(f"{k} INTEGER" for k in BAT) + ")")
    c.executemany("INSERT INTO latest_ratings VALUES (?, 50)", [(1,), (2,), (3,), (4,)])
    c.executemany("INSERT INTO players VALUES (?, ?, ?)", [(1, 6, 0), (2, 3, 0), (3, 10, 0), (4, 6, 11)])
    rows = [
        (1, 2034, 1, 1.0, 200), (1, 2034, 1, 1.5, 250),      # traded: two stints under 300 PA each, 450 PA summed
        (2, 2034, 1, 3.0, 600),
        (2, 2034, 2, 9.0, 600),                               # a split row is not a season
        (3, 2034, 1, 2.0, 280),                               # under the floor
        (4, 2034, 1, 1.0, 400),                               # a pitcher
        (2, 2033, 1, 5.0, 600),                               # another season
    ]
    c.executemany("INSERT INTO mlb_batting_stats VALUES (?, ?, ?, ?, ?, " + ", ".join("0" for _ in BAT) + ")", rows)
    if with_evaluation:
        c.execute("CREATE TABLE player_evaluation (player_id INTEGER, eval_date TEXT, bucket TEXT)")
        c.executemany("INSERT INTO player_evaluation VALUES (?, '2035-01-01', ?)", [(1, "2B"), (2, "COF")])
    return c


def _by_pid(rows: list[dict]) -> dict[int, dict]:
    return {int(r["player_id"]): r for r in rows}


def test_traded_players_stints_are_summed_before_the_pa_floor() -> None:
    r = _by_pid(_anchor_sample(_league(), 2034))
    assert set(r) == {1, 2}
    assert r[1]["pa"] == 450 and r[1]["war"] == pytest.approx(2.5)


def test_runs_and_war_share_one_pa_basis() -> None:
    r = _by_pid(_anchor_sample(_league(), 2034))
    assert r[1]["war_600"] == pytest.approx(2.5 * 600 / 450)
    assert r[2]["war_600"] == pytest.approx(3.0)


def test_the_sample_uses_the_evaluation_bucket() -> None:
    r = _by_pid(_anchor_sample(_league(), 2034))
    assert r[1]["bucket"] == "2B" and r[1]["pos"] == 6     # listed SS, evaluated 2B
    assert r[2]["bucket"] == "COF"


def test_without_a_stored_evaluation_the_bucket_is_left_to_the_listed_position() -> None:
    r = _by_pid(_anchor_sample(_league(with_evaluation=False), 2034))
    assert r[1]["bucket"] is None and r[2]["bucket"] is None
