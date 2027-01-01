"""tests/test_zone_field_route.py: the zone field and the hand filter on GET /api/player/<pid>/batted-balls, through the real app
on a fixture league (#145). The fixture league is the Advanced tab's; here its balls get locations and its players hands."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_advanced_batted_ball import SLUG_A, client_a, raw  # noqa: E402,F401  (fixtures)

pytestmark = pytest.mark.real_web

CODES = (46, 63, 67, 98, 99, 29, 31, 28, 12, 35, 1, 5, 87, 55, 76, 22)


@pytest.fixture(scope="module")
def located(client_a):
    from statsplusplus.config.league_context import get_data_dir
    from statsplusplus.data import plate_appearance_reader as reader
    from statsplusplus.data import zone_reader as zr
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")
    conn.execute("DELETE FROM ratings WHERE player_id IN (100, 101, 102, 200, 201)")
    for pid, bats, throws in ((100, "R", "R"), (200, "L", "R"), (101, "R", "R"), (102, "R", "L"), (201, "R", "R")):
        conn.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (?, '2033-01-01', ?, ?)", (pid, bats, throws))
    conn.execute(f"UPDATE plate_appearances SET hit_loc = CASE pa_id % {len(CODES)} " +
                 " ".join(f"WHEN {i} THEN {c}" for i, c in enumerate(CODES)) + " END")
    conn.commit()
    conn.close()
    reader.clear_contact_cache()
    zr.clear_cache()
    return client_a


def get(client, pid, query=""):
    r = client.get(f"/api/player/{pid}/batted-balls{query}")
    assert r.status_code == 200, r.data
    return r.get_json()


def test_a_hitter_has_the_field_for_both_hands(located):
    d = get(located, 100)
    f = d["field"]
    assert d["hand"] == "all" and f["kind"] == "batter" and [x["title"] for x in f["fields"]] == ["vs LHP", "vs RHP"]
    assert all(len(x["cells"]) == 40 for x in f["fields"]) and f["fields"][0]["thirds"] == ["Pull", "Center", "Oppo"]
    assert sum(x["balls"] for x in f["fields"]) > 0
    c = f["fields"][1]["cells"]["of:1:1"]
    assert set(c) == {"n", "den", "share", "league", "shown", "tone"} and -1 <= c["tone"] <= 1


def test_a_pitcher_has_absolute_thirds_and_the_batter_sides(located):
    d = get(located, 101)
    assert d["field"]["kind"] == "pitcher" and [x["title"] for x in d["field"]["fields"]] == ["vs LHB", "vs RHB"]
    assert d["field"]["fields"][0]["thirds"] == ["Left", "Center", "Right"]


def test_the_hand_filter_limits_the_map_and_keeps_the_field(located):
    allv, left, right = get(located, 100), get(located, 100, "?hand=L"), get(located, 100, "?hand=R")
    n = lambda d: sum(c["n"] for c in d["statcast"]["classes"])  # noqa: E731
    assert 0 < n(left) and n(left) + n(right) < n(allv), "the fixture has pitchers whose hand is unknown: in all, in neither hand"
    assert left["field"] == allv["field"] == right["field"]
    assert any(x.get("all_only") for x in left["numbers"]) and not any(x.get("all_only") for x in allv["numbers"])


def test_a_bad_hand_is_a_400_and_the_brief_reply_is_unchanged(located):
    assert located.get("/api/player/100/batted-balls?hand=X").status_code == 400
    b = get(located, 100, "?brief=1&hand=L")
    assert "field" not in b and "hand" not in b
