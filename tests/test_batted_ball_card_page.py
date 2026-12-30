"""tests/test_batted_ball_card_page.py: the batted-ball card's shell on the Statcast tab, and the one Statcast line in the player page's stats panel (#145).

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


def page(client, pid, tab=True):
    """The Statcast tab's page (where the card is) or, with ``tab=False``, the player page."""
    r = client.get(f"/player/{pid}/statcast" if tab else f"/player/{pid}")
    assert r.status_code == 200
    return r.get_data(as_text=True)


def test_a_player_with_aggregate_rows_gets_the_hidden_shell_with_its_endpoint(client_a):
    html = page(client_a, 100)
    m = re.search(r'<section class="panel bbc" id="batted-balls"([^>]*)>', html)
    assert m and " hidden" in m.group(1) and 'data-endpoint="/api/player/100/batted-balls"' in m.group(1)
    assert 'aria-labelledby="bbc-title"' in m.group(1)
    assert "/static/batted_balls.js" in html and "/static/batted_balls.css" in html


def test_the_line_sits_in_the_stats_panel_above_recent_form_and_the_card_is_not_on_the_player_page(client_a):
    html = page(client_a, 100, tab=False)
    assert html.index("snapshot-table") < html.index('id="sc-line"') < html.index('id="recent-form"') < html.index("Percentile Rankings")
    assert 'id="batted-balls"' not in html and "sc-teaser" not in html


def test_a_pitcher_gets_the_shell_too(client_a):
    import sqlite3

    from statsplusplus.config.league_context import get_data_dir
    from test_advanced_batted_ball import SLUG_A
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")          # the shared fixture's pitching lines have no wins or saves
    conn.execute("UPDATE pitching_stats SET w = 0, l = 0, sv = 0, hld = 0, bs = 0, qs = 0")
    conn.commit()
    conn.close()
    assert 'id="batted-balls"' in page(client_a, 101)
    assert 'id="sc-line"' in page(client_a, 101, tab=False)


def test_a_league_without_aggregates_gets_no_shell_and_no_line(client_b):
    html = page(client_b, 100, tab=False)
    assert 'id="batted-balls"' not in html and "batted_balls.js" not in html and 'id="sc-line"' not in html


def test_a_player_with_no_rows_gets_no_shell(client_a):
    import sqlite3

    from statsplusplus.config.league_context import get_data_dir
    from test_advanced_batted_ball import SLUG_A
    conn = sqlite3.connect(Path(get_data_dir()) / SLUG_A / "league.db")
    conn.execute("DELETE FROM batted_ball_season WHERE player_id = 102")
    conn.commit()
    conn.close()
    html = page(client_a, 102, tab=False)
    assert 'id="batted-balls"' not in html and 'id="sc-line"' not in html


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
    # the only fixed colour is the data-viz one, the Barrel class red (the map's palette reads it); the results gap has no good or bad
    # colour, only neutral tones, and the ribbon's slates and white or black labels went with the ribbon
    assert set(re.findall(r"#[0-9a-fA-F]{3,8}\b", css)) <= {"#e8322c"}


def test_the_cards_red_and_blue_are_the_recent_form_panels_and_there_is_no_hue_sweep():
    css = (STATIC / "batted_balls.css").read_text()
    rf = (STATIC / "recent_form.css").read_text()
    for gone in ("--bbc-better:", "--bbc-worse:", "--bbc-mid", "--bbc-gb", "--bbc-ld", "--bbc-fb", "--bbc-pu", ".bbc-seg", ".bbc-lgtri", ".bbc-barrel", ".bbc-brltick"):
        assert gone not in css, f"{gone} only fed the ribbon and the barrels strip"
    for mine, theirs in (("--bbc-better-text", "--rf-hot-text"), ("--bbc-worse-text", "--rf-cold-text")):
        value = re.search(re.escape(theirs) + r":\s*([^;]+);", rf).group(1).strip()
        assert re.search(re.escape(mine) + r":\s*" + re.escape(value) + ";", css), (mine, value)
    assert "240 -" not in css and "calc(240" not in css                         # the old 240-to-0 hue sweep through green is gone
    assert "#2ecc71" not in css and "#b88ad0" not in css and "#9b59b6" not in css  # the results gap has no good or bad colour
    assert not re.search(r"rgb\(|hsl\((?!calc|\d)", css.replace("rgba(", "").replace("hsl(215", "").replace("hsl(calc", ""))
    js = (STATIC / "batted_balls.js").read_text()
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "{{" not in js and "document.write" not in js
    assert "eval(" not in js


def test_the_statcast_files_follow_the_same_rules_no_inline_script_scoped_styles_no_markup_from_data():
    for name in ("_statcast.html", "_statcast_line.html"):
        html = (_ROOT / "web" / "templates" / name).read_text()
        for body in re.findall(r"<script(?![^>]*\bsrc=)(?![^>]*application/json)[^>]*>(.*?)</script>", html, re.S):
            assert not body.strip(), f"inline executable script in {name}"
        assert "style=" not in html, name
    css = _strip((STATIC / "statcast.css").read_text())
    for sel in re.findall(r"([^{}]+)\{", css):
        if sel.strip().startswith("@container"):
            continue
        for part in sel.split(","):
            assert part.strip().startswith((".sc-", ".bbc")), part
    for name in ("statcast_map.js", "statcast_overview.js"):
        js = (STATIC / name).read_text()
        assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "{{" not in js and "document.write" not in js and "eval(" not in js, name
    # the one place the map sets a style from data is a width, a left edge and an opacity through the CSS object model, never markup
    assert "setAttribute('style'" not in (STATIC / "statcast_map.js").read_text()


def test_the_barrel_red_is_written_once_in_a_token_and_the_map_palette_uses_it():
    css = (STATIC / "batted_balls.css").read_text()
    assert len(re.findall(r"--bbc-class-barrel:\s*#e8322c;", css)) == 1
    assert re.search(r"--sc-c0:\s*var\(--bbc-class-barrel\)", (STATIC / "statcast.css").read_text())
    src = (_ROOT / "src" / "statsplusplus" / "ball_classes.py").read_text()
    assert "--bbc-class-barrel" in src and "e8322c" not in src and "d42f2b" not in src, "the docstring names the token, not a value"
    for path in list(STATIC.glob("*.css")) + list(STATIC.glob("*.js")):
        assert "d42f2b" not in path.read_text(), path.name           # the earlier value is nowhere


def test_the_overview_line_has_its_own_rules_scoped_to_sc_line_with_the_recent_form_panels_text_colours():
    """The headline's phrase colours are the Recent form panel's (the same grey-centred red and blue text); the rules live in the stylesheet
    every page loads, scoped to ``.sc-line``, so the Overview needs no extra file and no ``.bbc`` rules."""
    css = (STATIC / "style.css").read_text()
    rf = (STATIC / "recent_form.css").read_text()
    block = "\n".join(re.findall(r"[^{}\n]*\.sc-line[^{}]*\{[^}]*\}", _strip(css)))
    assert block, "the .sc-line rules are in style.css"
    for mine, theirs in (("--sc-line-better", "--rf-hot-text"), ("--sc-line-worse", "--rf-cold-text")):
        value = re.search(re.escape(theirs) + r":\s*([^;]+);", rf).group(1).strip()
        assert re.search(re.escape(mine) + r":\s*" + re.escape(value) + ";", block), (mine, value)
    for sel in re.findall(r"([^{}]+)\{", block):
        for part in sel.split(","):
            assert ".sc-line" in part, part
    assert "#" not in re.sub(r"var\(--[a-z-]+\)", "", re.sub(r"/\*.*?\*/", "", block)).replace("#sc-line", ""), "no fixed colours: design tokens only"
    assert ".sc-teaser" not in css and ".sc-teaser" not in (STATIC / "statcast.css").read_text()
    assert not (STATIC / "statcast_teaser.js").exists() and not (_ROOT / "web" / "templates" / "_statcast_teaser.html").exists()
