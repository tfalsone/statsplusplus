"""tests/test_pitcher_percentile_page.py: the batted-ball rows on the pitcher percentile panel, through the real app (#145).

The fixture league gets eight more starters with at-bat data (so the starters' cohort passes its minimum) and a batted-ball aggregate.
The ranking itself is hand-computed in tests/data/test_pitcher_contact_rank.py; here the rows are shown on the page and in the panel's
JSON, in the place the brief names, and left out where there is nothing to rank.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))
sys.path.insert(0, str(_ROOT / "tests"))

pytestmark = pytest.mark.real_web

from _fixture_league import YEAR, build_fixture, remove_fixture, seed_plate_appearances  # noqa: E402

SLUG = "_pctile_bb"
STARTERS = list(range(301, 309))
NEW_LABELS = ["Exit velo allowed", "Hard-hit % allowed", "Barrels allowed", "xwOBA on contact allowed", "K-BB%"]


def body(client, path):
    """A page's markup without its scripts (the script holds the class names as strings)."""
    return re.sub(r"<script.*?</script>", "", client.get(path).get_data(as_text=True), flags=re.S)


def _extra_pitchers(league_dir: Path) -> None:
    from statsplusplus.data import atbats_ingest
    from statsplusplus.data.db import get_connection

    conn = get_connection(league_dir)
    for i, pid in enumerate(STARTERS):
        conn.execute("INSERT INTO players (player_id, name, age, team_id, parent_team_id, level, pos, role) VALUES (?, ?, 26, 2, 0, '1', 1, 11)",
                     (pid, f"Extra Arm {pid}"))
        conn.execute("INSERT INTO ratings (player_id, snapshot_date, ovr, pot, stf, mov, ctrl, ctrl_r, ctrl_l, stm, league_id) "
                     "VALUES (?, '2033-04-01', 50, 55, 50, 50, 50, 50, 50, 50, 1)", (pid,))
        conn.execute("INSERT INTO pitching_stats (player_id, year, team_id, split_id, ip, outs, g, gs, era, k, bb, ha, er, r, war, bf) "
                     "VALUES (?, ?, 2, 1, 150, 450, 28, 28, ?, ?, 50, 140, 60, 65, 2.0, 640)", (pid, YEAR, 3.0 + i / 10, 120 + 8 * i))
    conn.commit()
    rows = []
    for i, pid in enumerate(STARTERS + [101]):
        for j in range(80):                       # eighty batted balls each; the harder the higher his index
            rows.append({"id": 20_000 + i * 100 + j, "player_id": 800 + j % 7, "pitcher_id": pid, "team_id": 1, "game_id": 700 + j,
                         "date": f"{YEAR}-05-{1 + j % 27:02d}", "time": 1905, "game_type": 0, "inning": 1, "outs": 0, "result": 4 if j % 3 else 6,
                         "sac": 0, "hit_loc": 0, "hit_xy": 255, "exit_velo": 80.0 + i + j % 10, "launch_angle": 10 + j % 30, "sprint_speed": 0})
    atbats_ingest.upsert_plate_appearances(conn, rows)
    conn.commit()
    conn.close()


@pytest.fixture(scope="module")
def client():
    import os

    from statsplusplus.config.league_context import get_data_dir
    from statsplusplus.data import batted_ball_aggregate as bba
    from statsplusplus.data.db import get_connection
    build_fixture(SLUG, True)
    seed_plate_appearances(SLUG)
    league_dir = Path(get_data_dir()) / SLUG
    _extra_pitchers(league_dir)
    conn = get_connection(league_dir)
    bba.refresh(conn, league_dir)
    conn.close()
    prev = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = SLUG
    from statsplusplus.web.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    try:
        yield app.test_client()
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(SLUG)


def test_the_panel_data_carries_the_new_rows_after_the_existing_ones(client):
    data = client.get(f"/api/player-percentiles/301?year={YEAR}&level=1").get_json()
    labels = [s["label"] for s in data["stats"]]
    assert labels[-5:] == NEW_LABELS
    assert "ERA" in labels[:-5] and "ERA" not in labels[-5:]
    new = [s for s in data["stats"] if s.get("group")]
    assert {s["group"] for s in new} == {"vs starters"}
    assert all(0 <= s["pctile"] <= 100 and s["title"] for s in new)


def test_the_player_page_shows_the_heading_and_a_tooltip_on_each_new_row(client):
    html = body(client, "/player/301")
    assert '<h3 class="pctile-subhead">vs starters</h3>' in html
    block = html[html.index("pctile-grid-wide"):]
    assert "Exit velo allowed" in block and "Hard-hit % allowed" in block and "K-BB%" in block
    assert re.search(r'<div class="pctile-row" title="Average exit velocity \(mph\)[^"]*Lower is better\.">', block)
    assert html.index("pctile-subhead") > html.index(">ERA<")                  # after the existing rows


def test_the_hard_hit_row_ranks_the_softest_contact_highest(client):
    rows = {s["label"]: s for s in client.get(f"/api/player-percentiles/301?year={YEAR}&level=1").get_json()["stats"]}
    softest = rows["Exit velo allowed"]["pctile"]
    hardest = {s["label"]: s for s in client.get(f"/api/player-percentiles/308?year={YEAR}&level=1").get_json()["stats"]}["Exit velo allowed"]["pctile"]
    assert softest == 100 and hardest == 0


def test_left_and_right_splits_do_not_get_the_new_rows(client):
    for split in (2, 3):
        r = client.get(f"/api/player-percentiles/301?year={YEAR}&level=1&split={split}")
        if r.status_code == 200:
            assert not [s for s in r.get_json()["stats"] if s.get("group")]


def test_a_minor_league_level_gets_no_new_rows(client):
    r = client.get(f"/api/player-percentiles/301?year={YEAR}&level=3")
    if r.status_code == 200:
        assert not [s for s in r.get_json()["stats"] if s.get("group")]


def test_a_pitcher_without_enough_batted_balls_gets_the_old_panel_only(client):
    data = client.get(f"/api/player-percentiles/102?year={YEAR}&level=1")
    if data.status_code == 200:
        assert not [s for s in data.get_json()["stats"] if s.get("group")]
    assert 'class="pctile-subhead"' not in body(client, "/player/102")


def test_a_hitter_panel_is_unchanged(client):
    assert 'class="pctile-subhead"' not in body(client, "/player/100")


def test_the_script_renders_the_same_block_for_a_year_or_level_change(client):
    html = client.get("/player/301").get_data(as_text=True)
    assert "pctile-grid-wide" in html and "extra[0].group" in html and "s.title" in html
