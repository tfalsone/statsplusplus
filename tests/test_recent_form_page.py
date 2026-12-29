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
from html.parser import HTMLParser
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


class _Dom(HTMLParser):
    """Just enough of a DOM to ask about elements by id: attributes, text inside, and scripts with a src."""

    def __init__(self):
        super().__init__()
        self.by_id: dict[str, dict] = {}
        self.stack: list[str | None] = []
        self.scripts: list[dict] = []
        self.links: list[dict] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script":
            self.scripts.append(a)
        if tag == "link":
            self.links.append(a)
        elif tag not in ("meta", "br", "img", "input"):
            self.stack.append(a.get("id"))
        if a.get("id"):
            self.by_id[a["id"]] = {"tag": tag, "attrs": a, "text": ""}

    def handle_endtag(self, tag):
        if tag not in ("meta", "br", "img", "input", "link") and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        for i in self.stack:
            if i:
                self.by_id[i]["text"] += data


def dom(html: str) -> _Dom:
    d = _Dom()
    d.feed(html)
    return d


@pytest.mark.real_web
def test_a_hitter_with_plate_appearances_gets_the_panel_shell(page_client):
    d = dom(page_client.get(f"/player/{HITTER}").get_data(as_text=True))
    shell = d.by_id["recent-form"]
    assert shell["tag"] == "section" and "hidden" in shell["attrs"] and "panel" in shell["attrs"]["class"]
    assert shell["attrs"]["data-endpoint"] == f"/api/player/{HITTER}/recent-form"
    assert any(s.get("src") == "/static/recent_form.js" and "defer" in s for s in d.scripts)
    assert any(link.get("href") == "/static/recent_form.css" for link in d.links)


@pytest.mark.real_web
def test_a_pitcher_with_batters_faced_gets_the_panel_shell(page_client):
    d = dom(page_client.get(f"/player/{PITCHER}").get_data(as_text=True))
    assert d.by_id["recent-form"]["attrs"]["data-endpoint"] == f"/api/player/{PITCHER}/recent-form"


@pytest.mark.real_web
def test_a_player_with_no_plate_appearances_gets_no_panel(page_client):
    d = dom(page_client.get(f"/player/{PROSPECT}").get_data(as_text=True))
    assert "recent-form" not in d.by_id
    assert not any("recent_form" in (s.get("src") or "") for s in d.scripts)


@pytest.mark.real_web
def test_the_shell_starts_hidden_with_nothing_to_read_in_it(page_client):
    d = dom(page_client.get(f"/player/{HITTER}").get_data(as_text=True))
    assert "hidden" in d.by_id["recent-form"]["attrs"] and "hidden" in d.by_id["rf-note"]["attrs"]
    text = re.sub(r"\s+", " ", d.by_id["recent-form"]["text"]).strip()
    assert text.replace("?", "").strip() == "Recent form" and not re.search(r"\d", text)   # a title and the ? button: no number, no stat name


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


def _hsl(css_value):
    m = re.fullmatch(r"hsl\((\d+), (\d+)%, (\d+)%\)", css_value.strip())
    assert m, css_value
    return tuple(int(x) for x in m.groups())


def test_hot_and_cold_use_the_percentile_rankings_hues_and_saturation():
    style = (STATIC / "style.css").read_text()
    css = (STATIC / "recent_form.css").read_text()
    pct = re.search(r"^\.pctile-fill \{[^}]*background: hsl\(calc\((\d+) - var\(--pctile\) \* ([\d.]+)\), (\d+)%, (\d+)%\)", style, re.S | re.M)
    assert pct, "the percentile bars' colour rule"
    base, per, sat = int(pct.group(1)), float(pct.group(2)), int(pct.group(3))
    hot_hue, cold_hue = round(base - 100 * per), round(base - 0 * per)              # the 100th and the 0th percentile
    tokens = dict(re.findall(r"--(rf-(?:hot|cold)-(?:line|text)): (hsl\([^)]*\))", css))
    assert set(tokens) == {"rf-hot-line", "rf-cold-line", "rf-hot-text", "rf-cold-text"}, tokens
    hues = {"rf-hot-line": hot_hue, "rf-hot-text": hot_hue, "rf-cold-line": cold_hue, "rf-cold-text": cold_hue}
    for name, hue in hues.items():
        h, s, lightness = _hsl(tokens[name])
        assert (h, s) == (hue, sat), (name, tokens[name], hue, sat)                  # the same hue and saturation as the app's bars
        assert lightness >= (65 if name.endswith("line") else 70), (name, lightness)  # and the lightness that clears WCAG on the panel
    assert _hsl(tokens["rf-cold-text"])[2] >= 72                                    # blue needs more for the same contrast: margin over 4.5:1
    assert (hot_hue, cold_hue) == (0, 240)                                          # better is red, worse is blue


def test_the_line_and_the_sentence_use_those_tokens_and_nothing_else_for_colour():
    js = (STATIC / "recent_form.js").read_text()
    css = (STATIC / "recent_form.css").read_text()
    grad = js[js.index("var HOT ="):js.index("function chartLabel(")]
    assert "var HOT = 'var(--rf-hot-line)'" in grad and "var COLD = 'var(--rf-cold-line)'" in grad
    assert "var(--red)" not in grad and "var(--green)" not in grad
    assert "data.league" in grad and "data.earlier" not in grad and "data.form" not in grad       # the league is the one reference: his season is not
    assert re.search(r"\.rf \.rf-hot \{ color: var\(--rf-hot-text\); \}", css)
    assert re.search(r"\.rf \.rf-cold \{ color: var\(--rf-cold-text\); \}", css)
    assert "rf-good" not in css and "rf-bad" not in css and "rf-good" not in js and "rf-bad" not in js


def test_every_narrow_screenshot_is_exactly_a_390_px_phone_wide():
    shots = sorted((_ROOT / "docs" / "screenshots" / "145-recent-form-v2").glob("panel-*-narrow.png"))
    assert len(shots) >= 11, [s.name for s in shots]                     # hitter, hover, both menus, pitcher x3, short, loading, error
    for shot in shots:
        header = shot.read_bytes()[:24]
        assert header[:8] == b"\x89PNG\r\n\x1a\n"
        assert int.from_bytes(header[16:20], "big") == 390, shot.name
