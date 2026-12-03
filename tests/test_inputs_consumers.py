"""Regression intent carried over from main's fixes (408bf2e, 12a8d76), on the inputs loader."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "web"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import queries
from conftest import _ratings, _r

UNTRACKED_HITTER = 9301


def test_player_card_works_for_an_untracked_hitter(db_conn):
    """A hitter with ratings but no stored evaluation gets a derived bucket (no NameError, no '?')."""
    _r(db_conn, "players", player_id=UNTRACKED_HITTER, name="Una Tracked", age=19,
       team_id=0, parent_team_id=0, level="0", pos=6, role=0)
    r = _ratings(UNTRACKED_HITTER)
    db_conn.execute("INSERT INTO ratings ({}) VALUES ({})".format(", ".join(r), ", ".join("?" * len(r))),
                    list(r.values()))
    try:
        card = queries.get_player_card(UNTRACKED_HITTER)
        assert card is not None
        assert card["bucket"] not in ("?", None, "")
    finally:
        db_conn.execute("DELETE FROM ratings WHERE player_id=?", (UNTRACKED_HITTER,))
        db_conn.execute("DELETE FROM players WHERE player_id=?", (UNTRACKED_HITTER,))
