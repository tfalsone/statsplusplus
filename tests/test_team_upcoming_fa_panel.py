"""Team page Upcoming Free Agents panel: table in free-agency leagues, a note in perpetual-arb leagues."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from _fixture_league import build_fixture, remove_fixture, TEAM_ID

_NOTE = "No free agency in this league. Expiring contracts go to arbitration."
_SLUGS = {"_upfa_fa": False, "_upfa_perp": True}


@pytest.fixture(scope="module")
def app_client():
    for slug, perpetual in _SLUGS.items():
        ld = build_fixture(slug, True)
        if perpetual:
            settings = ld / "config" / "league_settings.json"
            s = json.loads(settings.read_text())
            s["perpetual_arb"] = True
            settings.write_text(json.dumps(s))
    prev = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = "_upfa_fa"
    from app import app as flask_app
    flask_app.config["TESTING"] = True
    try:
        with flask_app.test_client() as client:
            yield client
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        for slug in _SLUGS:
            remove_fixture(slug)


def _panel(html: str) -> str:
    start = html.index("<h2>Upcoming Free Agents</h2>")
    return html[start:html.index("</div>", start)]


@pytest.mark.real_web
def test_free_agency_league_renders_table(app_client, monkeypatch):
    monkeypatch.setenv("STATSPP_LEAGUE", "_upfa_fa")
    panel = _panel(app_client.get(f"/team/{TEAM_ID}").get_data(as_text=True))
    assert "<table>" in panel
    assert _NOTE not in panel


@pytest.mark.real_web
def test_perpetual_arb_league_renders_note_not_table(app_client, monkeypatch):
    monkeypatch.setenv("STATSPP_LEAGUE", "_upfa_perp")
    panel = _panel(app_client.get(f"/team/{TEAM_ID}").get_data(as_text=True))
    assert f'<p class="text-dim">{_NOTE}</p>' in panel
    assert "<table>" not in panel
