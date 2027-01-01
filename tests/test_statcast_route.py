"""tests/test_statcast_route.py: the Statcast tab's address and the player page it leaves (#145 Statcast slice 2).

The real app against the Advanced tab's fixture leagues (Flask test client): league A has aggregates and plate appearances for players
100 (a hitter) and 101 (a pitcher) and none for 102 (a pitcher with no rows); league B has no batted-ball data at all.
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

from test_advanced_batted_ball import client_a, client_b, raw  # noqa: E402,F401  (fixtures)

pytestmark = pytest.mark.real_web


def drop_rows(player_id):
    """Player ``player_id`` has no aggregate rows (the page's gate), as a player who never batted or faced a batter in the sample."""
    import sqlite3

    from statsplusplus.config.league_context import get_data_dir
    from test_advanced_batted_ball import SLUG_A
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")
    conn.execute("DELETE FROM batted_ball_season WHERE player_id = ?", (player_id,))
    conn.commit()
    conn.close()


def page(client, url, status=200):
    r = client.get(url)
    assert r.status_code == status, (url, r.status_code)
    return r.get_data(as_text=True)


def tab_bar(html):
    m = re.search(r'<div class="tab-bar[^"]*">(.*?)</div>\s*(?:<div id="lt-live-status"|<link|<div class="tab-content)', html, re.S)
    return m.group(1) if m else re.search(r'<div class="tab-bar[^"]*">(.*?)</div>', html, re.S).group(1)


def test_the_statcast_tab_has_the_card_and_the_map_script_and_none_of_the_other_tabs_content(client_a):
    html = page(client_a, "/player/100/statcast")
    assert 'id="batted-balls"' in html and "statcast_map.js" in html and "batted_balls.js" in html and "statcast.css" in html
    assert html.index("statcast_map.js") < html.index("batted_balls.js"), "the map's script is loaded first: the card draws it"
    assert 'id="tab-overview"' not in html and 'id="tab-stats"' not in html and 'id="recent-form"' not in html
    assert "toggleSplits" not in html, "the player page's inline script is not on this page"
    assert 'id="sc-teaser"' not in html and 'id="sc-line"' not in html


def test_the_tab_bar_marks_statcast_current_and_links_every_other_tab_back_to_the_player_page(client_a):
    bar = tab_bar(page(client_a, "/player/100/statcast"))
    assert re.search(r'<a class="tab active" href="/player/100/statcast" aria-current="page">Statcast</a>', bar)
    assert "data-tab=" not in bar and "<button" not in bar
    assert 'href="/player/100?tab=overview">Overview</a>' in bar and 'href="/player/100?tab=stats">Stats</a>' in bar
    assert "tab-bar-scroll" in page(client_a, "/player/100/statcast"), "the bar scrolls inside itself"


def test_the_statcast_tab_sits_after_advanced_when_there_is_one(client_a):
    bar = tab_bar(page(client_a, "/player/100"))
    labels = re.findall(r">([A-Za-z]+)</(?:a|button)>", bar)
    assert "Statcast" in labels
    if "Advanced" in labels:
        assert labels.index("Statcast") > labels.index("Advanced")
    assert labels[0] == "Overview"


def test_the_overview_has_no_teaser_panel_and_the_stats_panel_has_one_statcast_line(client_a):
    html = page(client_a, "/player/100")
    assert 'id="recent-form"' in html and 'id="batted-balls"' not in html
    assert 'id="sc-teaser"' not in html and "statcast_teaser.js" not in html and "sc-teaser" not in html
    assert "batted_balls.js" not in html and "statcast_map.js" not in html and "statcast_overview.js" in html
    assert re.search(r'<button[^>]*class="tab active"[^>]*data-tab="overview"', html), "the other tabs are still buttons"
    assert html.count('id="sc-line"') == 1
    assert html.index("snapshot-table") < html.index('id="sc-line"') < html.index('id="recent-form"'), "one line under the season's stats table, above Recent form"
    assert re.search(r'<a class="sc-line-link" href="/player/100/statcast" aria-label="See Statcast for [^"]+">See Statcast</a>', html)


def test_a_pitchers_line_is_in_his_stats_panel_and_asks_for_his_own_reply(client_a):
    import sqlite3

    from statsplusplus.config.league_context import get_data_dir
    from test_advanced_batted_ball import SLUG_A
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")          # the shared fixture's pitching lines have no wins or saves
    conn.execute("UPDATE pitching_stats SET w = 0, l = 0, sv = 0, hld = 0, bs = 0, qs = 0")
    conn.commit()
    conn.close()
    html = page(client_a, "/player/101")
    assert html.count('id="sc-line"') == 1 and "sc-teaser" not in html
    assert re.search(r'id="sc-line"[^>]*data-endpoint="/api/player/101/batted-balls\?brief=1"', html)
    assert re.search(r'href="/player/101/statcast" aria-label="See Statcast for [^"]+"', html)


def test_a_player_with_no_batted_ball_rows_has_no_tab_no_teaser_and_is_sent_to_the_player_page(client_a):
    drop_rows(102)
    r = client_a.get("/player/102/statcast")
    assert r.status_code == 302 and r.headers["Location"].endswith("/player/102")
    html = page(client_a, "/player/102")
    assert "Statcast</a>" not in html and 'id="sc-line"' not in html and 'id="batted-balls"' not in html


def test_a_league_without_aggregates_has_no_tab_and_an_unknown_player_is_a_404(client_b):
    assert "/statcast" not in page(client_b, "/player/100") and 'id="sc-line"' not in page(client_b, "/player/100")
    assert client_b.get("/player/100/statcast").status_code == 302
    assert client_b.get("/player/99999/statcast", follow_redirects=True).status_code == 404


def test_the_tab_link_target_is_never_used_as_a_selector(client_a):
    html, js = page(client_a, "/player/100"), (_ROOT / "web/static/player_tabs.js").read_text(encoding="utf-8")
    assert "querySelector('.tab-bar .tab[data-tab=\"' + want" not in html and "player_tabs.js" in html and "dataset.tab" in js and "querySelector(" not in js.split("findTab")[1].split("openPlayerTab")[0]


BRIEF_KEYS = {"show", "side", "season", "seasons", "bip", "min", "title", "gate", "state", "headline", "results"}


def test_the_brief_reply_is_the_headline_and_the_results_chip_words_only_and_reads_no_ball(client_a, monkeypatch):
    from statsplusplus.data import batted_ball_profile as bbp

    def no_balls(*a, **k):
        raise AssertionError("the brief reply reads no ball")
    monkeypatch.setattr(bbp, "_his_rows", no_balls)
    d = client_a.get("/api/player/100/batted-balls?brief=1").get_json()
    assert d["show"] and d["state"] == "ok" and d["headline"]["type"] and d["bip"] >= 50
    assert set(d) == BRIEF_KEYS and not {"mix", "statcast", "numbers", "summary"} & set(d)
    assert set(d["results"]) == {"kind", "word"} and d["results"]["word"] in bbp.PHRASES["gap"].values()
    assert d["results"]["kind"] in bbp.PHRASES["gap"] and bbp.PHRASES["gap"][d["results"]["kind"]] == d["results"]["word"]
    p = client_a.get("/api/player/101/batted-balls?brief=1").get_json()
    assert set(p) == BRIEF_KEYS and p["results"] is None and p["headline"]["type"].endswith("pitcher"), "a pitcher has no verdict against his contact"
    drop_rows(102)
    assert client_a.get("/api/player/102/batted-balls?brief=1").get_json() == {"show": False}


def test_the_brief_reply_logs_nothing_above_info_when_there_is_nothing_to_show(client_a, client_b, caplog):
    import logging
    caplog.set_level(logging.INFO)
    assert client_a.get("/api/player/99999/batted-balls?brief=1").get_json() == {"show": False}
    assert client_b.get("/api/player/100/batted-balls?brief=1").get_json() == {"show": False}
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING], [r.getMessage() for r in caplog.records]


def test_a_player_under_fifty_batted_balls_gets_no_line_on_the_page_and_a_sofar_brief_reply(client_a):
    import sqlite3

    from statsplusplus.config.league_context import get_data_dir
    from test_advanced_batted_ball import SLUG_A
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")
    old = conn.execute("SELECT year, side, bip FROM batted_ball_season WHERE player_id = 100").fetchall()
    assert old
    conn.execute("UPDATE batted_ball_season SET bip = 30 WHERE player_id = 100")
    conn.commit()
    try:
        html = page(client_a, "/player/100")
        assert 'id="sc-line"' not in html, "nothing is added for a player with too few balls: no row, no gap"
        assert 'href="/player/100/statcast"' in html, "the tab is still in the bar: the tab itself says so far"
        d = client_a.get("/api/player/100/batted-balls?brief=1").get_json()
        assert d["state"] == "sofar" and "headline" not in d and "results" not in d
    finally:
        for year, side, bip in old:
            conn.execute("UPDATE batted_ball_season SET bip = ? WHERE player_id = 100 AND year = ? AND side = ?", (bip, year, side))
        conn.commit()
        conn.close()


def _db():
    import sqlite3

    from statsplusplus.config.league_context import get_data_dir
    from test_advanced_batted_ball import SLUG_A
    return sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")


@pytest.mark.parametrize("balls,line", [(49, False), (50, True)])
def test_the_line_needs_fifty_batted_balls_in_his_newest_season_and_not_one_fewer(client_a, balls, line):
    conn = _db()
    old = conn.execute("SELECT year, side, bip FROM batted_ball_season WHERE player_id = 100").fetchall()
    newest = max(y for y, _, _ in old)
    conn.execute("UPDATE batted_ball_season SET bip = ? WHERE player_id = 100 AND year = ?", (balls, newest))
    conn.commit()
    try:
        html = page(client_a, "/player/100")
        assert ('id="sc-line"' in html) is line
        d = client_a.get("/api/player/100/batted-balls?brief=1").get_json()
        assert d["state"] == ("ok" if line else "sofar") and d["bip"] == balls and d["min"] == 50
        assert 'href="/player/100/statcast"' in html, "the tab is there for any player with a batted-ball row"
    finally:
        for year, side, bip in old:
            conn.execute("UPDATE batted_ball_season SET bip = ? WHERE player_id = 100 AND year = ? AND side = ?", (bip, year, side))
        conn.commit()
        conn.close()


def _two_way(monkeypatch, pid):
    """Make the page treat player ``pid`` as two-way: his stat lines and ratings from both a hitter (100) and a pitcher (101) of the fixture league
    (the fixture has no player with both), through ``queries.get_player``, which is what the route calls."""
    import queries
    real = queries.get_player

    def both(p_id, *args, **kwargs):
        p = real(p_id, *args, **kwargs)
        if p is None or p_id != pid:
            return p
        hit, pit = real(100, *args, **kwargs), real(101, *args, **kwargs)
        p = dict(p, bat_stats=hit["bat_stats"], pit_stats=pit["pit_stats"], bat_splits=hit["bat_splits"], pit_splits=pit["pit_splits"],
                 ratings=pit["ratings"], hit_ratings=hit["ratings"], is_two_way=True)
        return p
    monkeypatch.setattr(queries, "get_player", both)


def _zero_pitching_lines():
    conn = _db()
    conn.execute("UPDATE pitching_stats SET w = 0, l = 0, sv = 0, hld = 0, bs = 0, qs = 0")
    conn.commit()
    conn.close()


def _block_of(html, needle):
    """Which of a two-way page's switchable blocks (``tw-pit`` or ``tw-hit``) the first ``needle`` is inside: the nearest one opened before it."""
    i = html.index(needle)
    pit, hit = html.rfind('class="tw-pit"', 0, i), html.rfind('class="tw-hit"', 0, i)
    return "pit" if pit > hit else "hit"


def test_a_two_way_player_with_a_pitchers_role_has_the_line_in_his_pitching_panel_only(client_a, monkeypatch):
    _zero_pitching_lines()
    _two_way(monkeypatch, 101)
    html = page(client_a, "/player/101")
    assert 'class="tw-pit"' in html and 'class="tw-hit"' in html, "the page treats him as two-way"
    assert html.count('id="sc-line"') == 1 and _block_of(html, 'id="sc-line"') == "pit"
    assert re.search(r'id="sc-line"[^>]*data-endpoint="/api/player/101/batted-balls\?brief=1"', html)
    assert client_a.get("/api/player/101/batted-balls?brief=1").get_json()["side"] == "pitcher", "the words are his main side's"


def test_a_two_way_player_with_a_position_players_role_has_the_line_in_his_hitting_panel_only(client_a, monkeypatch):
    _zero_pitching_lines()
    _two_way(monkeypatch, 100)
    html = page(client_a, "/player/100")
    assert 'class="tw-pit"' in html and 'class="tw-hit"' in html
    assert html.count('id="sc-line"') == 1 and _block_of(html, 'id="sc-line"') == "hit", "in the hitting block, which a two-way page shows after the switch"
    assert client_a.get("/api/player/100/batted-balls?brief=1").get_json()["side"] == "batter"


@pytest.mark.parametrize("role,pitcher", [(10, False), (11, True), (12, True), (13, True), (0, False)])
def test_the_page_and_the_route_agree_on_which_roles_are_pitchers(client_a, role, pitcher):
    """``player.html`` picks the pitching or hitting stats panel from the player's role (11 to 13 are pitchers); the route's side comes from the same
    set. Player 101 has pitcher rows only: his line is there for a pitcher role and not at all for another (no hitter rows to show)."""
    conn = _db()
    old = conn.execute("SELECT role FROM players WHERE player_id = 101").fetchone()[0]
    conn.execute("UPDATE players SET role = ? WHERE player_id = 101", (role,))
    conn.execute("UPDATE pitching_stats SET w = 0, l = 0, sv = 0, hld = 0, bs = 0, qs = 0")
    conn.commit()
    try:
        r = client_a.get("/player/101")
        d = client_a.get("/api/player/101/batted-balls?brief=1").get_json()
        assert (d["show"] and d["side"] == "pitcher") is pitcher
        if r.status_code == 200:
            assert ('id="sc-line"' in r.get_data(as_text=True)) is pitcher
    finally:
        conn.execute("UPDATE players SET role = ? WHERE player_id = 101", (old,))
        conn.commit()
        conn.close()


def test_one_page_request_looks_the_side_and_the_seasons_up_once(client_a, monkeypatch):
    from statsplusplus.data import batted_ball_profile as bbp
    calls = {"side": 0, "seasons": 0}
    real_side, real_seasons = bbp.side_of, bbp.seasons_of
    monkeypatch.setattr(bbp, "side_of", lambda *a, **k: calls.__setitem__("side", calls["side"] + 1) or real_side(*a, **k))
    monkeypatch.setattr(bbp, "seasons_of", lambda *a, **k: calls.__setitem__("seasons", calls["seasons"] + 1) or real_seasons(*a, **k))
    page(client_a, "/player/100")
    assert calls == {"side": 1, "seasons": 1}, calls
    calls.update(side=0, seasons=0)
    page(client_a, "/player/100/statcast")
    assert calls == {"side": 1, "seasons": 1}, calls


def test_the_brief_words_and_the_full_reply_come_from_one_rule_in_every_season(client_a):
    for season in (2033, 2032, 2031):
        b = client_a.get(f"/api/player/100/batted-balls?brief=1&season={season}").get_json()
        f = client_a.get(f"/api/player/100/batted-balls?season={season}").get_json()
        assert (b["results"] is None) == (f["results"] is None), season
        if f["results"]:
            assert b["results"] == {"kind": f["results"]["kind"], "word": f["results"]["word"]}, season
        assert b["headline"] == f["headline"], season


def test_the_sizer_carries_the_longest_phrase_of_each_kind_for_his_side(client_a):
    from statsplusplus.data import batted_ball_profile as bbp
    assert bbp.longest_words("batter") == {"type": "Ground-ball hitter", "quality": "Average contact", "chip": "Results in line with contact"}
    assert bbp.longest_words("pitcher") == {"type": "Ground-ball pitcher", "quality": "Average contact allowed", "chip": None}
    html = page(client_a, "/player/100")
    sizer = re.search(r'<p class="sc-line-sizer" aria-hidden="true">(.*?)</p>', html, re.S).group(1)
    assert "Ground-ball hitter" in sizer and "Average contact" in sizer and "Results in line with contact" in sizer
