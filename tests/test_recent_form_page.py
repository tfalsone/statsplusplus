"""tests/test_recent_form_page.py: the Recent form panel on the player page (#145 slice 5, page half).

The page is built by the real app against an on-disk fixture league. What the browser does with the script (chips,
in-place update, remembered choice) is checked in the Playwright run recorded in the PR; here the shell, its gate, and
the rules every new UI file follows (no inline script, no interpolation in script, scoped styles, design tokens).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from test_recent_form import HITTER, PITCHER, PROSPECT, W, background, player_rows, seed  # noqa: E402

SLUG = "_rf_page"
STATIC = _ROOT / "web" / "static"
PARTIAL = _ROOT / "web" / "templates" / "_recent_form.html"


@pytest.fixture(scope="module")
def page_client():
    from _fixture_league import build_fixture, remove_fixture
    league = build_fixture(SLUG, with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    seed(league, player_rows(130) + background(6000, 21))
    prev = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = SLUG
    from statsplusplus.web.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    try:
        with app.test_client() as c:
            yield c
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(SLUG)


@pytest.mark.real_web
def test_a_hitter_with_plate_appearances_gets_the_panel_shell(page_client):
    html = page_client.get(f"/player/{HITTER}").get_data(as_text=True)
    assert 'id="recent-form"' in html and "Recent form" in html
    assert f'data-endpoint="/api/player/{HITTER}/recent-form"' in html
    assert "/static/recent_form.js" in html and "/static/recent_form.css" in html


@pytest.mark.real_web
def test_a_pitcher_with_batters_faced_gets_the_panel_shell(page_client):
    html = page_client.get(f"/player/{PITCHER}").get_data(as_text=True)
    assert f'data-endpoint="/api/player/{PITCHER}/recent-form"' in html


@pytest.mark.real_web
def test_a_player_with_no_plate_appearances_gets_no_panel(page_client):
    html = page_client.get(f"/player/{PROSPECT}").get_data(as_text=True)
    assert 'id="recent-form"' not in html and "recent_form.js" not in html


@pytest.mark.real_web
def test_the_shell_starts_hidden_and_has_no_numbers_in_it(page_client):
    html = page_client.get(f"/player/{HITTER}").get_data(as_text=True)
    shell = html[html.index('id="recent-form"'):html.index("</section>", html.index('id="recent-form"'))]
    assert " hidden" in shell.split(">")[0]                         # shown by the script once there is something to show
    assert not re.search(r"\d\.\d{3}", shell)                       # every number comes from the route


@pytest.mark.real_web
def test_the_static_files_are_served(page_client):
    for name in ("recent_form.js", "recent_form.css"):
        assert page_client.get(f"/static/{name}").status_code == 200


# --- the rules every new UI file follows


def test_the_partial_has_no_inline_script_and_no_interpolation_in_a_script():
    text = PARTIAL.read_text()
    scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", text, flags=re.S)
    assert all(body.strip() == "" for body in scripts)               # only <script src=...></script>
    assert re.search(r'<script src="/static/recent_form.js" defer></script>', text)
    assert 'style="' not in text                                    # no inline styles


def test_the_script_has_no_template_syntax_and_parses():
    src = (STATIC / "recent_form.js").read_text()
    assert "{{" not in src and "{%" not in src
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    out = subprocess.run([node, "--check", str(STATIC / "recent_form.js")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_the_styles_are_scoped_and_use_the_design_tokens():
    css = (STATIC / "recent_form.css").read_text()
    css_no_comments = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css_no_comments)    # no raw colours
    selectors = [s.strip() for block in re.findall(r"([^{}]+)\{", css_no_comments) for s in block.split(",")]
    assert selectors and all(s.startswith(".rf") for s in selectors), [s for s in selectors if not s.startswith(".rf")]


def test_the_script_remembers_the_choice_under_one_key_and_defaults_to_100_woba():
    src = (STATIC / "recent_form.js").read_text()
    assert "statspp.recentForm" in src
    assert "window: 100" in src and "stat: 'woba'" in src


def test_no_stats_vocabulary_is_in_the_panel_text():
    """The words a GM reads are plain; standard names are allowed only where the route puts them, in the tooltips."""
    text = PARTIAL.read_text() + (STATIC / "recent_form.js").read_text()
    for word in ("percentile", "sigma", "standard deviation", "regression", "intentional"):
        assert word.lower() not in text.lower(), word
    assert "wOBA" not in text and "xwOBA" not in text              # a stat key like 'woba' is not shown; the name is
