"""Review fixes (§7a, group F): the fv_calc stamp and idempotence on a real run, a cold-start league, and the season
phase edges.

The fv_calc runs use a copy of the fixture league in a tmp dir (``fv_calc.run`` takes the league dir; nothing resolves
the active league)."""
from __future__ import annotations

import math
import shutil
import sqlite3
from pathlib import Path

import pytest

from _fixture_league import build_fixture, remove_fixture


@pytest.fixture(scope="module")
def cold_league(tmp_path_factory) -> Path:
    """The fixture league copied to a tmp dir: no ratings_history rows, no development_rates.json, no tool weights."""
    slug = "_review_cold_fixture"
    src = build_fixture(slug, True)
    dst = tmp_path_factory.mktemp("cold") / "lg"
    try:
        shutil.copytree(src, dst)
    finally:
        remove_fixture(slug)
    from statsplusplus.data import fv_calc
    fv_calc.run(dst)
    fv_calc.run(dst)              # a second run replaces, never duplicates
    return dst


def test_every_stored_row_carries_the_model_epoch_and_no_row_is_duplicated(cold_league):
    from statsplusplus.evaluation.constants import MODEL_EPOCH
    c = sqlite3.connect(cold_league / "league.db")
    epochs = {r[0] for r in c.execute("SELECT model_epoch FROM player_evaluation")}
    n = c.execute("SELECT COUNT(*) FROM player_evaluation").fetchone()[0]
    dup = c.execute("SELECT player_id, eval_date FROM player_evaluation GROUP BY 1, 2 HAVING COUNT(*) > 1").fetchall()
    c.close()
    assert n > 0 and epochs == {MODEL_EPOCH}
    assert dup == []


def test_a_cold_start_league_evaluates_on_the_prior(cold_league):
    """No ratings_history and no development_rates.json: the prior only, finite FV and surplus, no exception."""
    assert not (cold_league / "config" / "development_rates.json").exists()
    c = sqlite3.connect(cold_league / "league.db")
    assert c.execute("SELECT COUNT(*) FROM ratings_history").fetchone()[0] == 0
    rows = c.execute("SELECT player_id, fv, fv_continuous, surplus FROM player_evaluation").fetchall()
    c.close()
    assert rows
    assert any(fv is not None for _, fv, _, _ in rows)          # the prospect is graded
    for pid, fv, fvc, surplus in rows:
        assert surplus is not None and math.isfinite(surplus), pid
        assert fvc is None or math.isfinite(fvc), pid


# --- season_clock.determine_phase -----------------------------------------------------------------------------------

def _games(rows):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE games (date TEXT, game_type INTEGER, played INTEGER, home_team INTEGER, away_team INTEGER)")
    c.executemany("INSERT INTO games VALUES (?, ?, ?, 1, 2)", rows)
    return c


def _regular(year, first="04-01", last="09-28"):
    return [(f"{year}-{first}", 0, 1), (f"{year}-{last}", 0, 1)]


def test_phase_without_games():
    from statsplusplus.data.season_clock import PHASE_OFF, PHASE_SPRING, determine_phase
    c = _games([])
    assert determine_phase(c, "2034-03-10", 2034) == PHASE_SPRING
    assert determine_phase(c, "2034-11-10", 2034) == PHASE_OFF


def test_phase_with_preseason_games_only():
    """Exhibition rows (neither regular season nor postseason) do not start the season."""
    from statsplusplus.data.season_clock import PHASE_SPRING, determine_phase
    c = _games([("2034-03-05", 1, 1), ("2034-03-20", 1, 1)])
    assert determine_phase(c, "2034-03-22", 2034) == PHASE_SPRING


def test_phase_the_day_after_the_last_playoff_game():
    from statsplusplus.data.season_clock import PHASE_OFF, PHASE_POST, determine_phase
    c = _games(_regular(2034) + [("2034-10-01", 3, 1), ("2034-10-25", 3, 1)])
    assert determine_phase(c, "2034-10-26", 2034) == PHASE_POST          # within the recency window
    assert determine_phase(c, "2034-11-20", 2034) == PHASE_OFF           # well past it: season over


def test_phase_across_the_year_rollover():
    """January after a finished season: the new year has no games, so it reads Offseason (Spring from February)."""
    from statsplusplus.data.season_clock import PHASE_OFF, PHASE_REGULAR, PHASE_SPRING, determine_phase
    c = _games(_regular(2033) + [("2033-10-01", 3, 1), ("2033-10-25", 3, 1)])
    assert determine_phase(c, "2034-01-15", 2034) == PHASE_OFF
    assert determine_phase(c, "2034-02-20", 2034) == PHASE_SPRING
    c.executemany("INSERT INTO games VALUES (?, 0, 1, 1, 2)", [("2034-04-01",), ("2034-04-05",)])
    assert determine_phase(c, "2034-04-06", 2034) == PHASE_REGULAR
