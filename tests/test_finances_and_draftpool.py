"""Unit and route tests for /finances (#52), /draftpool + /draftv2/?all=1 (#53), and stale draft picks (#25)."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from _fixture_league import build_fixture, remove_fixture, TEAM_ID, MLB_HITTER_ID, PROSPECT_ID
from statsplusplus.client import statsplus as client
from statsplusplus.data import db, refresh


# ---------------------------------------------------------------------------
# #52 — /finances client, DB upsert, disabled-finances handling, auto-seed
# ---------------------------------------------------------------------------


def test_get_finances_parses_csv_and_encodes_params(monkeypatch):
    urls: list[str] = []

    def _fake_fetch(url: str, _retries: int = 3) -> str:
        urls.append(url)
        return (
            "year,league_id,team_id,abbr,name,nickname,payroll,budget,cash,"
            "total_revenue,total_expenses,player_expenses,staff_expenses,"
            "market,fan_loyalty,fan_interest,ticket_price,attendance\n"
            "2033,100,1,NYM,New York,Mets,180000000,220000000,15000000,"
            "250000000,210000000,180000000,20000000,10,8,92,45.5,3200000\n"
        )

    monkeypatch.setattr(client, "_fetch", _fake_fetch)
    monkeypatch.setattr(client, "_league_url", "test")
    monkeypatch.setattr(client, "_token", "tok")

    rows = client.get_finances(year=2033, lid=100)
    assert urls == ["https://statsplus.net/test/api/finances/?year=2033&lid=100"]
    assert len(rows) == 1
    assert rows[0]["team_id"] == 1
    assert rows[0]["budget"] == 220_000_000
    assert rows[0]["payroll"] == 180_000_000
    assert rows[0]["ticket_price"] == 45.5

    # Repeatable year/lid batching via _batched_csv (#52 + #55)
    multi = client.get_finances(year=[2032, 2033], lid=[100, 101])
    assert urls[-1] == "https://statsplus.net/test/api/finances/?year=2032&year=2033&lid=100&lid=101"
    assert len(multi) == 1
    assert client.get_finances(year=[]) == []


def test_upsert_finances_stores_and_handles_disabled_blank_rows(tmp_path):
    db.init_schema(tmp_path)
    conn = db.get_connection(tmp_path)
    try:
        # Blank/empty response (finances disabled) -> 0 rows stored, no error
        assert refresh._upsert_finances(conn, [], fetched_date="2033-07-01") == 0

        # Partial columns & blank strings tolerated cleanly
        n = refresh._upsert_finances(
            conn,
            [
                {
                    "team_id": 1, "year": 2033, "league_id": 100,
                    "abbr": "TST", "name": "Test", "nickname": "Club",
                    "payroll": 120_000_000, "budget": 165_000_000, "cash": 5_000_000,
                    "market": 7, "fan_loyalty": 6, "fan_interest": 80,
                    "ticket_price": "32.50", "attendance": "",
                },
                {"team_id": "", "year": 2033},  # invalid row skipped
            ],
            fetched_date="2033-07-01",
        )
        conn.commit()
        assert n == 1
        row = dict(conn.execute("SELECT * FROM team_finances WHERE team_id=1 AND year=2033").fetchone())
        assert row["budget"] == 165_000_000
        assert row["payroll"] == 120_000_000
        assert row["cash"] == 5_000_000
        assert row["ticket_price"] == 32.5
        assert row["attendance"] is None
        assert row["fetched_date"] == "2033-07-01"
    finally:
        conn.close()


@pytest.mark.real_web
def test_finance_payload_auto_seeds_from_team_finances_and_respects_manual_override():
    """When no manual fa_budget is saved, /api/finance-settings auto-seeds
    budget - payroll from team_finances. Saving a manual override (including 0)
    takes strict precedence.
    """
    web_dir = str(Path(__file__).resolve().parent.parent / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)

    slug = "_fin_seed_web"
    league_dir = build_fixture(slug, True)
    prev = os.environ.get("STATSPP_LEAGUE")
    try:
        os.environ["STATSPP_LEAGUE"] = slug
        import app as web_app

        conn = sqlite3.connect(league_dir / "league.db")
        conn.execute(
            "INSERT OR REPLACE INTO team_finances (team_id, year, payroll, budget, cash, market, fan_interest) "
            "VALUES (?, 2033, 140000000, 185000000, 12000000, 8, 88)",
            (TEAM_ID,),
        )
        conn.commit()
        conn.close()

        web_app.app.config["TESTING"] = True
        client_web = web_app.app.test_client()

        # No manual override -> auto-seeded from 185M - 140M = 45M
        r1 = client_web.get("/api/finance-settings")
        assert r1.status_code == 200
        d1 = r1.get_json()
        assert d1["ok"] is True
        assert d1["auto_seeded"] is True
        assert d1["settings"]["fa_budget"] == 45_000_000.0
        assert d1["available"] == 45_000_000.0
        assert d1["finances"]["budget"] == 185_000_000

        # Explicit manual override (even 0!) overrides auto-seed
        r2 = client_web.post(
            "/api/finance-settings",
            json={"settings": {"fa_budget": 0, "ext_budget": 10_000_000}},
        )
        assert r2.status_code == 200
        d2 = r2.get_json()
        assert d2["auto_seeded"] is False
        assert d2["settings"]["fa_budget"] == 0.0
        assert d2["available"] == 0.0
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)


# ---------------------------------------------------------------------------
# #53 & #25 — /draftpool, /draftv2/?all=1, and stale prior-draft pick filtering
# ---------------------------------------------------------------------------


def test_get_draft_all_picks_and_get_draft_pool_urls(monkeypatch):
    urls: list[str] = []

    def _fake_fetch(url: str, _retries: int = 3) -> str:
        urls.append(url)
        if "draftpool" in url:
            return "ID,Name,Demand\n501,Ace Prospect,$2.5M\n502,Bat Prospect,Slot\n"
        return "ID,Round,Pick In Round,Overall,Player Name,Team,Team ID,Position,Age,College\n,1,1,1,,NYM,1,,,\n"

    monkeypatch.setattr(client, "_fetch", _fake_fetch)
    monkeypatch.setattr(client, "_league_url", "test")
    monkeypatch.setattr(client, "_token", "tok")

    pool = client.get_draft_pool(lid=100)
    assert urls[-1] == "https://statsplus.net/test/api/draftpool/?lid=100"
    assert len(pool) == 2 and pool[0]["Demand"] == "$2.5M"

    order = client.get_draft(lid=100, all_picks=True)
    assert urls[-1] == "https://statsplus.net/test/api/draftv2/?lid=100&all=1"
    assert len(order) == 1 and order[0]["Overall"] == 1

    made_only = client.get_draft(lid=100)
    assert urls[-1] == "https://statsplus.net/test/api/draftv2/?lid=100"
    assert len(made_only) == 1


def test_is_draft_picks_stale_and_parse_draft_pool_rows(tmp_path):
    web_dir = str(Path(__file__).resolve().parent.parent / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)
    import queries

    pids, demands = queries._parse_draft_pool_rows([
        {"ID": 501, "Name": "A", "Demand": "$3.0M"},
        {"player_id": "502", "name": "B", "bonus_demand": "Slot"},
        {"ID": 501, "Name": "Dup"},  # duplicate skipped
        {"ID": "", "Name": "Blank"},
    ])
    assert pids == [501, 502]
    assert demands == {501: "$3.0M", 502: "Slot"}

    conn = sqlite3.connect(tmp_path / "draft.db")
    conn.execute(
        "CREATE TABLE players (player_id INTEGER PRIMARY KEY, level TEXT, "
        "team_id INTEGER, parent_team_id INTEGER, organization_id INTEGER)"
    )
    # Completed prior draft: MLB player (parent_team_id=0, team_id=10), MiLB org players,
    # and 1 unsigned returnee still on amateur level.
    conn.executemany(
        "INSERT INTO players VALUES (?,?,?,?,?)",
        [
            (1, "1", 10, 0, 10),   # MLB org player (parent_team_id=0!)
            (2, "2", 110, 11, 11), # MiLB org player
            (3, "3", 120, 12, 12), # MiLB org player
            (4, "10", 0, 0, 0),    # unsigned returnee still in college
            (5, "10", 0, 0, 0),    # current amateur
            (6, "11", 0, 0, 0),    # current amateur
        ],
    )
    conn.commit()
    try:
        # Prior draft: 3 in org (including MLB with parent_team_id=0) vs 1 in amateur -> stale=True
        prior_picks = [{"pid": 1}, {"pid": 2}, {"pid": 3}, {"pid": 4}]
        assert queries.is_draft_picks_stale(conn, prior_picks) is True

        # Single MLB-rostered prior pick (parent_team_id=0, team_id=10) -> stale=True
        assert queries.is_draft_picks_stale(conn, [{"pid": 1}]) is True

        # Active draft: 2 in amateur vs 0 in org -> stale=False
        active_picks = [{"pid": 5}, {"pid": 6}]
        assert queries.is_draft_picks_stale(conn, active_picks) is False

        # Brand-new draft before local DB refresh (unknown IDs: in_amateur=0, in_org=0) -> stale=False
        unknown_picks = [{"pid": 99901}, {"pid": 99902}]
        assert queries.is_draft_picks_stale(conn, unknown_picks) is False
    finally:
        conn.close()


@pytest.mark.real_web
def test_api_draft_picks_rejects_stale_prior_draft_and_serves_active_draft():
    """#25 + #53 route verification:
    - When /draftv2/ returns players already signed into orgs (plus an unsigned returnee),
      /api/draft-picks flags stale=True and returns picks=[] so returnees aren't greyed out.
    - When /draftv2/ returns amateur players (active draft), /api/draft-picks returns picks
      and `?all=1` also returns the full order including unmade slots.
    """
    web_dir = str(Path(__file__).resolve().parent.parent / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)

    slug = "_draft_picks_web"
    league_dir = build_fixture(slug, True)
    prev = os.environ.get("STATSPP_LEAGUE")
    try:
        os.environ["STATSPP_LEAGUE"] = slug
        import app as web_app

        conn = sqlite3.connect(league_dir / "league.db")
        # Add two amateur players (level='10', parent_team_id=0) for active-draft test
        conn.execute(
            "INSERT INTO players (player_id, name, pos, age, team_id, parent_team_id, level) "
            "VALUES (901, 'Am One', 'SS', 21, 0, 0, '10'), (902, 'Am Two', 'SP', 20, 0, 0, '11')"
        )
        conn.commit()
        conn.close()

        web_app.app.config["TESTING"] = True
        client_web = web_app.app.test_client()

        # Case 1: Completed prior draft (MLB_HITTER_ID + PROSPECT_ID are in orgs, 901 is unsigned returnee)
        stale_raw = [
            {"ID": MLB_HITTER_ID, "Player Name": "Joe Hitter", "Team": "NYM", "Team ID": TEAM_ID, "Position": "CF", "Age": 26, "Round": 1, "Pick In Round": 1, "Overall": 1, "College": ""},
            {"ID": PROSPECT_ID, "Player Name": "Bob Prospect", "Team": "NYM", "Team ID": TEAM_ID, "Position": "SS", "Age": 20, "Round": 1, "Pick In Round": 2, "Overall": 2, "College": ""},
            {"ID": 901, "Player Name": "Am One", "Team": "NYM", "Team ID": TEAM_ID, "Position": "SS", "Age": 21, "Round": 1, "Pick In Round": 3, "Overall": 3, "College": "UCLA"},
        ]
        with patch("statsplusplus.client.statsplus.get_draft", return_value=stale_raw):
            r_stale = client_web.get("/api/draft-picks")
        assert r_stale.status_code == 200
        d_stale = r_stale.get_json()
        assert d_stale["stale"] is True
        assert d_stale["picks"] == []
        assert d_stale["prior_picks_count"] == 3

        # Case 2: Active draft with `?all=1` (1 made pick on amateur 901 + 1 unmade slot)
        active_raw = [
            {"ID": 901, "Player Name": "Am One", "Team": "NYM", "Team ID": TEAM_ID, "Position": "SS", "Age": 21, "Round": 1, "Pick In Round": 1, "Overall": 1, "College": "UCLA", "Supp": 0},
            {"ID": "", "Player Name": "", "Team": "BOS", "Team ID": 2, "Position": "", "Age": "", "Round": 1, "Pick In Round": 2, "Overall": 2, "College": "", "Supp": 0},
        ]
        with patch("statsplusplus.client.statsplus.get_draft", return_value=active_raw) as m_draft:
            r_act = client_web.get("/api/draft-picks?all=1")
        assert r_act.status_code == 200
        d_act = r_act.get_json()
        assert d_act["stale"] is False
        assert len(d_act["picks"]) == 1 and d_act["picks"][0]["pid"] == 901
        assert len(d_act["order"]) == 2 and d_act["order"][1]["pid"] is None
        m_draft.assert_called_once_with(all_picks=True)
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)


@pytest.mark.real_web
def test_get_draft_pool_uses_live_draftpool_with_bonus_demands():
    """Live /draftpool/ populates the draft board without a manual CSV upload
    and attaches bonus_demand to each prospect while discarding stale prior-draft picks.
    """
    web_dir = str(Path(__file__).resolve().parent.parent / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)

    slug = "_draft_live_pool"
    league_dir = build_fixture(slug, True)
    prev = os.environ.get("STATSPP_LEAGUE")
    try:
        os.environ["STATSPP_LEAGUE"] = slug
        import app as web_app
        import queries

        stale_picks = [
            {"ID": MLB_HITTER_ID, "Player Name": "Joe Hitter", "Team": "NYM", "Team ID": TEAM_ID, "Position": "CF", "Age": 26, "Round": 1, "Pick In Round": 1, "Overall": 1, "College": ""},
        ]
        live_pool = [
            {"ID": PROSPECT_ID, "Name": "Bob Prospect", "Demand": "$2.2M"},
        ]
        with web_app.app.test_request_context("/league"):
            web_app.app.preprocess_request()
            with patch("statsplusplus.client.statsplus.get_draft", return_value=stale_picks), \
                 patch("statsplusplus.client.statsplus.get_draft_pool", return_value=live_pool):
                res = queries.get_draft_pool()

        assert res["state"] == "live_pool"
        assert res["picks"] == []  # stale prior-draft picks discarded
        assert len(res["players"]) == 1
        assert res["players"][0]["pid"] == PROSPECT_ID
        assert res["players"][0]["bonus_demand"] == "$2.2M"
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)


@pytest.mark.real_web
def test_finance_payload_pre_migration_db_without_team_finances():
    """Pre-migration DBs missing team_finances degrade cleanly without 500."""
    web_dir = str(Path(__file__).resolve().parent.parent / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)

    slug = "_fin_pre_mig"
    league_dir = build_fixture(slug, True)
    prev = os.environ.get("STATSPP_LEAGUE")
    try:
        conn = sqlite3.connect(league_dir / "league.db")
        conn.execute("DROP TABLE IF EXISTS team_finances")
        conn.commit()
        conn.close()

        os.environ["STATSPP_LEAGUE"] = slug
        import app as web_app

        web_app.app.config["TESTING"] = True
        r = web_app.app.test_client().get("/api/finance-settings")
        assert r.status_code == 200
        d = r.get_json()
        assert d["ok"] is True
        assert d["finances"] is None
        assert d["auto_seeded"] is False
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)


@pytest.mark.real_web
def test_draft_sim_and_upload_list_support_live_pool_and_stale_fallback():
    """Draft Sim and Auto-Draft List work in live_pool mode (zero CSV upload or stale CSV
    replaced by fresh /draftpool/), and still return HTTP 409 on stale CSV when live
    /draftpool/ is unavailable.
    """
    web_dir = str(Path(__file__).resolve().parent.parent / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)

    slug = "_draft_live_board"
    league_dir = build_fixture(slug, True)
    prev = os.environ.get("STATSPP_LEAGUE")
    try:
        # Put PROSPECT_ID on an amateur level so staleness checks treat it as draft-eligible,
        # and persist a league token so board._fetch_live_pool_ids uses this league's creds.
        conn = sqlite3.connect(league_dir / "league.db")
        conn.execute("UPDATE players SET level='10', team_id=0, parent_team_id=0 WHERE player_id=?", (PROSPECT_ID,))
        conn.commit()
        conn.close()

        state_path = league_dir / "config" / "state.json"
        st = json.loads(state_path.read_text())
        st["statsplus_token"] = "live-tok"
        state_path.write_text(json.dumps(st))

        os.environ["STATSPP_LEAGUE"] = slug
        import app as web_app

        web_app.app.config["TESTING"] = True
        client_web = web_app.app.test_client()

        live_pool = [{"ID": PROSPECT_ID, "Name": "Bob Prospect", "Demand": "$2.2M"}]

        # Case 1: No draft_pool.json -> falls back to live /draftpool/
        with patch("statsplusplus.client.statsplus.get_draft_pool", return_value=live_pool):
            r_sim = client_web.post("/api/draft-sim", json={"pick": 1, "rounds": 1, "seed": 42})
            r_list = client_web.post("/api/draft-upload-list", json={"top": 10})
        assert r_sim.status_code == 200
        assert any(p["pid"] == PROSPECT_ID for p in r_sim.get_json()["picks"])
        assert r_list.status_code == 200
        assert r_list.get_json()["count"] == 1

        # Case 2: Stale draft_pool.json (MLB_HITTER_ID is level='1') -> live /draftpool/ rescues it
        pool_path = league_dir / "config" / "draft_pool.json"
        pool_path.write_text(json.dumps({"player_ids": [MLB_HITTER_ID]}))
        with patch("statsplusplus.client.statsplus.get_draft_pool", return_value=live_pool):
            r_sim2 = client_web.post("/api/draft-sim", json={"pick": 1, "rounds": 1, "seed": 42})
        assert r_sim2.status_code == 200
        assert any(p["pid"] == PROSPECT_ID for p in r_sim2.get_json()["picks"])

        # Case 3: Stale draft_pool.json + empty live /draftpool/ -> still returns HTTP 409 StalePoolError
        with patch("statsplusplus.client.statsplus.get_draft_pool", return_value=[]):
            r_stale = client_web.post("/api/draft-sim", json={"pick": 1, "rounds": 1, "seed": 42})
        assert r_stale.status_code == 409
        assert r_stale.get_json()["stale_pool"] is True
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)
