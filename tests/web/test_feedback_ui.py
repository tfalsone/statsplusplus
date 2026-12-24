"""UI template, Settings unlock, and frontend modularity tests for #122 (slice 2)."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import jinja2
import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "tests"))

from _fixture_league import build_fixture, remove_fixture


@pytest.fixture()
def isolated_ui_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Boot web/app.py against an isolated STATSPP_DATA_DIR with a synthetic fixture."""
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPP_DEV_MODE", raising=False)
    monkeypatch.delenv("STATSPP_LEAGUE", raising=False)

    slug = "_fb_ui"
    build_fixture(slug, with_ovr=True)
    monkeypatch.setenv("STATSPP_LEAGUE", slug)

    from app import app as flask_app
    flask_app.config["TESTING"] = True
    try:
        with flask_app.test_client() as client:
            yield client, tmp_path
    finally:
        remove_fixture(slug)


@pytest.mark.real_web
def test_standard_mode_footer_and_settings_hide_dev_controls(isolated_ui_client):
    """AC-1: Default-off hides #fb-fab and #dev-tools while showing quiet Feedback triggers."""
    client, _ = isolated_ui_client

    resp_league = client.get("/league")
    assert resp_league.status_code == 200
    html = resp_league.get_data(as_text=True)
    assert 'id="fb-footer-btn"' in html
    assert 'id="footer-version"' in html
    assert 'href="/changelog"' in html
    assert 'id="fb-backdrop"' in html
    assert 'id="fb-fab"' not in html
    # Version text must be separated from the Changelog link so 5-click unlock doesn't navigate on click 1.
    assert re.search(r'<span[^>]*id="footer-version"', html)

    resp_settings = client.get("/settings")
    assert resp_settings.status_code == 200
    s_html = resp_settings.get_data(as_text=True)
    assert 'id="settings-send-feedback-btn"' in s_html
    assert 'id="dev-tools"' not in s_html
    assert 'id="fb-fab"' not in s_html


@pytest.mark.real_web
def test_settings_dev_query_unlocks_card_and_env_lock_disables_toggle(
    isolated_ui_client, monkeypatch: pytest.MonkeyPatch
):
    """AC-7: /settings?dev=1 reveals #dev-tools; STATSPP_DEV_MODE disables the toggle."""
    client, _ = isolated_ui_client

    resp = client.get("/settings?dev=1")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'id="dev-tools"' in html
    assert 'id="dev-mode-toggle"' in html
    assert "disabled" not in re.search(r'<input[^>]*id="dev-mode-toggle"[^>]*>', html).group(0)

    monkeypatch.setenv("STATSPP_DEV_MODE", "1")
    resp_locked = client.get("/settings")
    assert resp_locked.status_code == 200
    l_html = resp_locked.get_data(as_text=True)
    assert 'id="dev-tools"' in l_html
    assert 'id="fb-fab"' in l_html
    toggle_tag = re.search(r'<input[^>]*id="dev-mode-toggle"[^>]*>', l_html).group(0)
    assert "disabled" in toggle_tag
    assert "STATSPP_DEV_MODE" in l_html


def test_dev_feedback_partial_renders_without_dev_mode_context():
    """AC-9: _dev_feedback.html uses dev_mode|default(false) for dual-app safety."""
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(_ROOT / "web" / "templates")),
        undefined=jinja2.StrictUndefined,
    )
    tpl = env.get_template("_dev_feedback.html")
    rendered = tpl.render()
    assert 'id="fb-backdrop"' in rendered
    assert 'id="fb-fab"' not in rendered
    m = re.search(r'<script type="application/json" id="fb-bootstrap">(.*?)</script>', rendered, re.S)
    assert m is not None
    data = json.loads(m.group(1))
    assert data["dev_mode"] is False
    assert data["env_locked"] is False


def test_frontend_modularity_css_tokens_and_js_privacy_constraints():
    """AC-3 & AC-9: Scoped .fb-* CSS with zero raw hex/rgb colors; JS never touches document.cookie."""
    css_path = _ROOT / "web" / "static" / "dev_feedback.css"
    js_path = _ROOT / "web" / "static" / "dev_feedback.js"
    tpl_path = _ROOT / "web" / "templates" / "_dev_feedback.html"

    css = css_path.read_text(encoding="utf-8")
    js = js_path.read_text(encoding="utf-8")
    tpl = tpl_path.read_text(encoding="utf-8")

    css_no_comments = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

    # Zero raw hex or rgb/rgba color literals in feature CSS.
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css_no_comments), "Raw hex color found in dev_feedback.css"
    assert not re.search(r"\brgba?\s*\(", css_no_comments, re.I), "Raw rgb/rgba color found in dev_feedback.css"

    # Combined static budget <= 20 KB.
    assert css_path.stat().st_size + js_path.stat().st_size <= 20_480

    # Every selector (including inside @media blocks) is prefixed with .fb-.
    css_selectors_only = re.sub(r"@media[^{]+\{", "", css_no_comments)
    for match in re.finditer(r"([^{}]+)\{", css_selectors_only):
        selector_block = match.group(1).strip()
        if not selector_block:
            continue
        for sel in selector_block.split(","):
            sel = sel.strip()
            assert sel.startswith(".fb-"), f"Unprefixed CSS selector in dev_feedback.css: {sel!r}"

    # No Jinja interpolation inside any executable <script> in _dev_feedback.html.
    exec_scripts = re.findall(
        r"<script(?![^>]*\btype\s*=\s*['\"]application/json['\"])[^>]*>(.*?)</script>",
        tpl,
        flags=re.S | re.I,
    )
    assert exec_scripts == [], "Unexpected executable inline <script> in _dev_feedback.html"

    # Privacy boundary: dev_feedback.js never reads document.cookie.
    assert "document.cookie" not in js
