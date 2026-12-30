"""tests/test_batted_ball_route.py: GET /api/player/<pid>/batted-balls on the real app (#145, card slice 1).

Two fixture leagues are shared with the Advanced tab's tests: one with three seasons of aggregates (2031 too thin for the contact model),
one with no plate appearances at all. The data rules themselves are tested in tests/data/test_batted_ball_profile.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_advanced_batted_ball import SLUG_A, client_a, client_b, raw  # noqa: E402,F401  (fixtures)

pytestmark = pytest.mark.real_web


def get(client, pid, season=None):
    r = client.get(f"/api/player/{pid}/batted-balls" + ("" if season is None else f"?season={season}"))
    assert r.status_code == 200, r.data
    return r.get_json()


def test_a_hitter_gets_his_newest_season_and_the_card_data(client_a):
    d = get(client_a, 100)
    assert d["show"] and d["state"] == "ok" and d["side"] == "batter" and d["season"] == 2033 and d["seasons"] == [2033, 2032, 2031]
    assert d["title"] == "Batted balls" and d["bip"] >= 50 and d["gate"] is True
    assert d["results"]["word"] in ("Results ahead of contact", "Results behind contact", "Results in line with contact") and len(d["results"]["hist"]) == 24
    assert "luck" not in d and "lucky" not in str(d).lower()
    sc = d["statcast"]
    assert [c["key"] for c in sc["classes"]] == ["barrel", "solid", "flare", "topped", "under", "weak"] and (len(sc["balls"]) if sc["balls"] else sum(sum(c[2:]) for c in sc["cells"])) == d["bip"]
    assert all(len(b) == 5 and isinstance(b[0], int) and isinstance(b[1], int) for b in (sc["balls"] or [])) and sc["regions"]
    assert not {"mix", "summary"} & set(d), "the ribbon and the barrel strip are gone, and so is what only fed them"


def test_a_pitcher_gets_the_balls_he_allowed(client_a):
    d = get(client_a, 101)
    assert d["side"] == "pitcher" and d["title"] == "Batted balls allowed" and d["headline"]["type"].endswith("pitcher")
    assert d["results"] is None and d["statcast"]["classes"], "a pitcher keeps his map and has no verdict against his contact"


def test_the_season_asked_for_is_the_one_returned_and_a_season_he_has_no_rows_for_is_empty(client_a):
    assert get(client_a, 100, 2032)["season"] == 2032
    assert get(client_a, 100, 1999) == {"show": False}
    assert client_a.get("/api/player/100/batted-balls?season=abc").status_code == 400


def test_a_player_with_no_rows_gets_an_empty_payload_not_an_error(client_a):
    assert get(client_a, 9999) == {"show": False}


def test_a_season_whose_contact_model_failed_has_the_count_based_figures_only(client_a):
    d = get(client_a, 100, 2031)
    assert d["state"] == "ok" and d["gate"] is False and d["results"] is None and d["headline"]["quality"] is None


def test_fewer_than_fifty_batted_balls_is_the_so_far_state(client_a):
    import sqlite3

    from statsplusplus.config.league_context import get_data_dir
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")
    conn.execute("INSERT OR REPLACE INTO batted_ball_season (year, player_id, side, pa, bip, sum_ev, hard_n, sweet_n, gb_n, ld_n, fb_n, pu_n) "
                 "VALUES (2033, 7777, 'batter', 70, 30, 2500.0, 5, 10, 12, 8, 8, 2)")
    conn.commit()
    conn.close()
    d = get(client_a, 7777)
    assert d["state"] == "sofar" and d["bip"] == 30 and "luck" not in d and "mix" not in d and "headline" not in d


def test_a_league_without_aggregates_is_empty_and_logs_nothing_above_info(client_b, caplog):
    with caplog.at_level("DEBUG"):
        assert get(client_b, 100) == {"show": False}
    assert not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR")]
