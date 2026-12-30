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
    return re.search(r'<div class="tab-bar[^"]*">(.*?)</div>', html, re.S).group(1)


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
        assert labels.index("Statcast") == labels.index("Advanced") + 1
    assert labels[0] == "Overview"


def test_the_overview_has_no_teaser_panel_and_the_stats_panel_has_one_statcast_line(client_a):
    html = page(client_a, "/player/100")
    assert 'id="recent-form"' in html and 'id="batted-balls"' not in html
    assert 'id="sc-teaser"' not in html and "statcast_teaser.js" not in html and "sc-teaser" not in html
    assert "batted_balls.js" not in html and "statcast_map.js" not in html and "statcast_overview.js" in html
    assert re.search(r'<button class="tab active" data-tab="overview">', html), "the other tabs are still buttons"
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
    html = page(client_a, "/player/100")
    assert "querySelector('.tab-bar .tab[data-tab=\"' + want" not in html and "b.dataset.tab === want" in html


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
