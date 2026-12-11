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


@pytest.fixture
def eval_league(tmp_path, monkeypatch, db_conn):
    """A league directory for the batch model's evaluation context (the model branch values an unstored player
    through ``evaluate``, which reads the league's state and settings)."""
    import json
    from conftest import TEAM_ID, YEAR, _make_cfg
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data.evaluation_run import build_env
    cfg = _make_cfg()
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "state.json").write_text(json.dumps(
        {"game_date": cfg.game_date, "year": YEAR, "my_team_id": TEAM_ID}))
    (tmp_path / "config" / "league_settings.json").write_text(json.dumps(
        {"role_map": {str(k): v for k, v in cfg.role_map.items()}, "minimum_salary": cfg.minimum_salary,
         "ratings_scale": cfg.ratings_scale}))
    ctx = load_evaluation_context(tmp_path)
    monkeypatch.setattr(player_queries, "get_eval_ctx", lambda: ctx)
    monkeypatch.setattr(player_queries, "get_eval_env", lambda conn: build_env(conn, ctx))
    return tmp_path


def test_prospect_surplus_detail_returns_breakdown(db_conn, untracked_hitter, eval_league):
    out = player_queries._prospect_surplus_detail(
        db_conn, untracked_hitter, 26, 50.0, "SS", "aa", 56, 62)
    assert out is not None
    surplus, detail = out
    assert detail["rows"]
    assert detail["total"]["base"] == surplus


def test_player_page_values_a_minor_leaguer_without_a_stored_row(db_conn, untracked_hitter, eval_league):
    """The page falls back to the batch model for him (not stored), so the surplus is not a silent $0."""
    page = player_queries.get_player(untracked_hitter)
    val = page["valuation"]
    assert val.get("type") == "prospect" and val.get("surplus") not in (None, 0)
    assert page["surplus_detail"]["rows"]
    assert page["surplus_detail"]["total"]["base"] == pytest.approx(val["surplus"] * 1e6, rel=0.01, abs=1e5)
