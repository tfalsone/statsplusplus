"""Regression tests for players with no stored evaluation row.

- get_player_card used assign_bucket without importing it, so a hitter with no
  player_surplus / prospect_fv row raised NameError.
- get_player's on-the-fly minor-league valuation called the removed legacy
  scripts/prospect_value module, so its surplus silently stayed $0.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "web"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import player_queries  # noqa: E402
import queries  # noqa: E402
from conftest import TEAM_ID, _ratings  # noqa: E402

UNTRACKED_ID = 301


@pytest.fixture
def untracked_hitter(db_conn):
    """An AA hitter with ratings but no player_surplus / prospect_fv row."""
    db_conn.execute(
        "INSERT INTO players (player_id, name, age, team_id, parent_team_id, level, pos, role) "
        "VALUES (?, 'Al Untracked', 26, ?, ?, '3', 6, 0)", (UNTRACKED_ID, TEAM_ID, TEAM_ID))
    r = _ratings(UNTRACKED_ID)
    db_conn.execute("INSERT INTO ratings ({}) VALUES ({})".format(
        ", ".join(r.keys()), ", ".join("?" * len(r))), list(r.values()))
    db_conn.commit()
    yield UNTRACKED_ID
    db_conn.execute("DELETE FROM ratings WHERE player_id=?", (UNTRACKED_ID,))
    db_conn.execute("DELETE FROM players WHERE player_id=?", (UNTRACKED_ID,))
    db_conn.commit()


def test_player_card_for_untracked_hitter(untracked_hitter):
    card = queries.get_player_card(untracked_hitter)
    assert card is not None


def test_prospect_surplus_detail_returns_breakdown(db_conn, untracked_hitter):
    out = player_queries._prospect_surplus_detail(
        db_conn, untracked_hitter, 26, 50.0, "SS", "aa", 56, 62)
    assert out is not None
    surplus, detail = out
    assert detail["rows"]
    assert detail["total"]["base"] == surplus
