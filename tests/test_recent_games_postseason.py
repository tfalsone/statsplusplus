"""Team page Recent Games includes postseason games (game_type 3) tagged PS (#70).

Only ``get_recent_games`` widens to game_type 3. Records, L10/streak and the season phase must not change.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

import team_queries
from conftest import TEAM_ID, PITCHER_ID, YEAR

_OPP = 2
# game_id, date, game_type, runs0 (away), runs1 (home), winning, losing
_REG_WIN = (1, f"{YEAR}-04-01", 0, 3, 5, PITCHER_ID, None)      # seeded by conftest: TEAM home win
_REG_LOSS = (2, f"{YEAR}-04-02", 0, 2, 4, None, PITCHER_ID)     # seeded by conftest (away team scored 2, TEAM 4)
_POST = [
    (101, f"{YEAR}-10-05", 3, 1, 6, PITCHER_ID, None),   # TEAM home, wins
    (102, f"{YEAR}-10-06", 3, 2, 3, PITCHER_ID, None),   # TEAM home, wins
]


@pytest.fixture
def with_postseason(db_conn):
    """Seed the opponent team and two type-3 games; remove them afterwards."""
    db_conn.execute(
        "INSERT OR IGNORE INTO teams (team_id, name, level, parent_team_id, league) "
        "VALUES (?, 'Rival', '1', 0, 'TL')", (_OPP,))
    for gid, date, gt, r0, r1, w, l in _POST:
        db_conn.execute(
            "INSERT INTO games (game_id, home_team, away_team, date, runs0, runs1, game_type, played, "
            "winning_pitcher, losing_pitcher) VALUES (?,?,?,?,?,?,?,1,?,?)",
            (gid, TEAM_ID, _OPP, date, r0, r1, gt, w, l))
    db_conn.commit()
    yield
    db_conn.execute("DELETE FROM games WHERE game_id IN (101, 102)")
    db_conn.execute("DELETE FROM teams WHERE team_id=?", (_OPP,))
    db_conn.commit()


@pytest.fixture
def opp_only(db_conn):
    db_conn.execute(
        "INSERT OR IGNORE INTO teams (team_id, name, level, parent_team_id, league) "
        "VALUES (?, 'Rival', '1', 0, 'TL')", (_OPP,))
    db_conn.commit()
    yield
    db_conn.execute("DELETE FROM teams WHERE team_id=?", (_OPP,))
    db_conn.commit()


def test_postseason_game_listed_and_flagged(with_postseason):
    rows = team_queries.get_recent_games(TEAM_ID)
    post = [r for r in rows if r["date"].startswith(f"{YEAR}-10")]
    assert [r["date"] for r in post] == [f"{YEAR}-10-06", f"{YEAR}-10-05"]
    assert all(r["postseason"] is True for r in post)


def test_regular_season_game_not_flagged(with_postseason):
    rows = team_queries.get_recent_games(TEAM_ID)
    reg = [r for r in rows if r["date"].startswith(f"{YEAR}-04")]
    assert len(reg) == 2
    assert all(r["postseason"] is False for r in reg)


def test_pitcher_tallies_separate_per_game_type(with_postseason):
    rows = {r["date"]: r for r in team_queries.get_recent_games(TEAM_ID)}
    # Regular season: 1 W on 04-01, then 1 L on 04-02.
    assert rows[f"{YEAR}-04-01"]["wp"]["stat"] == "(1-0)"
    assert rows[f"{YEAR}-04-02"]["lp"]["stat"] == "(1-1)"
    # Postseason starts its own count at 0, not on top of the regular-season 1-1.
    assert rows[f"{YEAR}-10-05"]["wp"]["stat"] == "(1-0)"
    assert rows[f"{YEAR}-10-06"]["wp"]["stat"] == "(2-0)"


def test_record_l10_streak_unchanged_and_phase_reads_postseason(db_conn, opp_only):
    """Record/L10/streak/standings ignore type-3 rows. Phase deliberately reads them (types 0 and 3)."""
    in_post = f"{YEAR}-10-07"  # after the seeded type-3 games, within the 10-day recency window

    def snapshot():
        return (
            team_queries.get_record_breakdown(TEAM_ID),
            team_queries.get_standings(),
            team_queries.get_power_rankings(),  # carries L10 and streak
        )

    before = snapshot()
    assert before[0] is not None  # the regular-season rows are really being counted
    assert before[2] and before[2][0]["l10"] != "-"
    # Regular rows only: the last played game is ~6 months back, so the phase is over.
    assert team_queries._determine_phase(db_conn, in_post, YEAR) == "Offseason"
    for gid, date, gt, r0, r1, w, l in _POST:
        db_conn.execute(
            "INSERT INTO games (game_id, home_team, away_team, date, runs0, runs1, game_type, played, "
            "winning_pitcher, losing_pitcher) VALUES (?,?,?,?,?,?,?,1,?,?)",
            (gid, TEAM_ID, _OPP, date, r0, r1, gt, w, l))
    db_conn.commit()
    try:
        assert snapshot() == before
        assert team_queries._determine_phase(db_conn, in_post, YEAR) == "Postseason"
    finally:
        db_conn.execute("DELETE FROM games WHERE game_id IN (101, 102)")
        db_conn.commit()


# ── Rendered team page (fixture league, never live data) ─────────────────────

@pytest.fixture(scope="module")
def ps_client():
    from _fixture_league import build_fixture, remove_fixture
    from statsplusplus.data.db import get_connection

    slug = "_ps_recent"
    ld = build_fixture(slug, True)
    conn = get_connection(ld)
    for gid, date, gt, r0, r1 in ((201, f"{YEAR}-09-30", 0, 1, 2), (202, f"{YEAR}-10-05", 3, 1, 6)):
        conn.execute(
            "INSERT INTO games (game_id, home_team, away_team, date, runs0, runs1, game_type, played, "
            "winning_pitcher) VALUES (?,?,?,?,?,?,?,1,101)", (gid, TEAM_ID, 2, date, r0, r1, gt))
    conn.commit()
    conn.close()
    prev = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = slug
    from app import app as flask_app
    flask_app.config["TESTING"] = True
    try:
        with flask_app.test_client() as client:
            yield client
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)


@pytest.mark.real_web
def test_team_page_renders_ps_badge_only_on_postseason_row(ps_client, monkeypatch):
    monkeypatch.setenv("STATSPP_LEAGUE", "_ps_recent")
    resp = ps_client.get(f"/team/{TEAM_ID}")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    panel = html[html.index("<h2>Recent Games</h2>"):]
    panel = panel[:panel.index("</table>")]
    assert panel.count('title="Postseason game"') == 1
    rows = [r for r in panel.split("<tr>") if "<td" in r]
    assert len(rows) == 2
    assert "Postseason game" in rows[0] and "10-05" in rows[0]
    assert "Postseason game" not in rows[1] and "09-30" in rows[1]
