"""tests/test_batted_ball_card_page.py: the batted-ball card's shell on the player page (#145, card 2 of 3).

The page is built by the real app against the Advanced tab's fixture leagues (one with aggregates, one without). What the browser does with
the script is in tests/test_batted_ball_card_browser.py (Playwright, skipped where it is not installed); here the shell, its gate, its place on
the page and the rules every new UI file follows (no inline script, scoped styles, design tokens, textContent only).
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

STATIC = _ROOT / "web" / "static"
PARTIAL = _ROOT / "web" / "templates" / "_batted_balls.html"


def page(client, pid):
    r = client.get(f"/player/{pid}")
    assert r.status_code == 200
    return r.get_data(as_text=True)


def test_a_player_with_aggregate_rows_gets_the_hidden_shell_with_its_endpoint(client_a):
    html = page(client_a, 100)
    m = re.search(r'<section class="panel bbc" id="batted-balls"([^>]*)>', html)
    assert m and " hidden" in m.group(1) and 'data-endpoint="/api/player/100/batted-balls"' in m.group(1)
    assert 'aria-labelledby="bbc-title"' in m.group(1)
    assert "/static/batted_balls.js" in html and "/static/batted_balls.css" in html


def test_the_card_sits_between_recent_form_and_the_percentile_rankings(client_a):
    html = page(client_a, 100)
    assert html.index('id="recent-form"') < html.index('id="batted-balls"') < html.index("Percentile Rankings")


def test_a_pitcher_gets_the_shell_too(client_a):
    import sqlite3

    from statsplusplus.config.league_context import get_data_dir
    from test_advanced_batted_ball import SLUG_A
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")          # the shared fixture's pitching lines have no wins or saves
    conn.execute("UPDATE pitching_stats SET w = 0, l = 0, sv = 0, hld = 0, bs = 0, qs = 0")
    conn.commit()
    conn.close()
    assert 'id="batted-balls"' in page(client_a, 101)


def test_a_league_without_aggregates_gets_no_shell(client_b):
    html = page(client_b, 100)
    assert 'id="batted-balls"' not in html and "batted_balls.js" not in html


def test_a_player_with_no_rows_gets_no_shell(client_a):
    import sqlite3

    from statsplusplus.config.league_context import get_data_dir
    from test_advanced_batted_ball import SLUG_A
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")
    conn.execute("DELETE FROM batted_ball_season WHERE player_id = 102")
    conn.commit()
    conn.close()
    assert 'id="batted-balls"' not in page(client_a, 102)


def _strip(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def test_the_new_ui_files_use_no_inline_script_scoped_styles_tokens_and_textcontent_only():
    partial = PARTIAL.read_text()
    for body in re.findall(r"<script(?![^>]*\bsrc=)(?![^>]*application/json)[^>]*>(.*?)</script>", partial, re.S):
        assert not body.strip(), "inline executable script in the partial"
    assert "style=" not in partial
    css = _strip((STATIC / "batted_balls.css").read_text())
    for sel in re.findall(r"([^{}]+)\{", css):
        if sel.strip().startswith("@container"):                # a container rule's prelude is a size condition, not a selector
            continue
        for part in sel.split(","):
            assert part.strip().startswith(".bbc"), part
    # the only fixed colours are the data-viz ones: label white or black (picked per tint for contrast) and the barrels' gold;
    # the results gap has no good or bad colour, only neutral tones
    assert set(re.findall(r"#[0-9a-fA-F]{3,8}\b", css)) <= {"#fff", "#000", "#e8322c", "#f5c542"}    # labels white or black, the Barrel class red on the ribbon's strip, gold on the grid map's zone


def test_the_cards_red_and_blue_are_the_recent_form_panels_and_there_is_no_hue_sweep():
    css = (STATIC / "batted_balls.css").read_text()
    rf = (STATIC / "recent_form.css").read_text()
    for mine, theirs in (("--bbc-better", "--rf-hot-line"), ("--bbc-worse", "--rf-cold-line"), ("--bbc-better-text", "--rf-hot-text"),
                         ("--bbc-worse-text", "--rf-cold-text")):
        value = re.search(re.escape(theirs) + r":\s*([^;]+);", rf).group(1).strip()
        assert re.search(re.escape(mine) + r":\s*" + re.escape(value) + ";", css), (mine, value)
    assert "240 -" not in css and "calc(240" not in css                         # the old 240-to-0 hue sweep through green is gone
    assert "#2ecc71" not in css and "#b88ad0" not in css and "#9b59b6" not in css  # the results gap has no good or bad colour
    assert not re.search(r"rgb\(|hsl\((?!calc|\d)", css.replace("rgba(", "").replace("hsl(215", "").replace("hsl(calc", ""))
    js = (STATIC / "batted_balls.js").read_text()
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "{{" not in js and "document.write" not in js
    assert "eval(" not in js


def test_the_barrel_red_is_written_once_in_a_token_and_the_strip_uses_it():
    css = (STATIC / "batted_balls.css").read_text()
    assert len(re.findall(r"--bbc-class-barrel:\s*#e8322c;", css)) == 1
    assert re.search(r"\.bbc svg \.bbc-barrel \{ fill: var\(--bbc-class-barrel\); \}", css)
    src = (_ROOT / "src" / "statsplusplus" / "ball_classes.py").read_text()
    assert "--bbc-class-barrel" in src and "e8322c" not in src and "d42f2b" not in src, "the docstring names the token, not a value"
    for path in list(STATIC.glob("*.css")) + list(STATIC.glob("*.js")):
        assert "d42f2b" not in path.read_text(), path.name           # the earlier value is nowhere
