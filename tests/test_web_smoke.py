"""Smoke tests: the live Flask app boots and its key routes return 200.

Guards the coverage gap from the Session 80 audit — nothing exercised the real
`web/app.py` (module-level `app`, full route set + real before_request) against
a fixture DB. This drives the app's actual request lifecycle (league-context
resolution, request-scoped DB, query execution, template rendering) rather than
mocking the data layer, so it catches wiring/schema regressions.

Runs against both an OVR/POT-present and an OVR/POT-less (PPL-style) fixture
league. All routes must render without a 500.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "web"))
sys.path.insert(0, str(_ROOT / "scripts"))

from _fixture_league import build_fixture, remove_fixture, MLB_HITTER_ID, PROSPECT_ID, TEAM_ID

_SLUGS = {"_web_ovr": True, "_web_noovr": False}


@pytest.fixture(scope="module")
def app_client():
    """Build fixture leagues, point the live app at one via STATSPP_LEAGUE,
    and yield (test_client, set_league) so tests can switch leagues."""
    for slug, with_ovr in _SLUGS.items():
        build_fixture(slug, with_ovr)

    prev_env = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = "_web_ovr"

    # Build the canonical app after fixtures exist — create_app() runs init_schema.
    from statsplusplus.web.app import create_app
    flask_app = create_app()
    flask_app.config["TESTING"] = True

    def _set_league(slug: str) -> None:
        os.environ["STATSPP_LEAGUE"] = slug

    try:
        with flask_app.test_client() as client:
            yield client, _set_league
    finally:
        if prev_env is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev_env
        for slug in _SLUGS:
            remove_fixture(slug)


# GET routes that render a page or return read-only JSON. `{tid}`/`{pid}`
# are substituted with fixture IDs.
_ROUTES = [
    "/dashboard",
    "/league",
    "/offseason",
    f"/team/{TEAM_ID}",
    f"/team/{TEAM_ID}/minors",
    f"/player/{MLB_HITTER_ID}",
    f"/player/{MLB_HITTER_ID}/statcast",
    f"/player/{PROSPECT_ID}",
    "/settings",
    f"/api/prospect/{PROSPECT_ID}",
    f"/api/player-card/{MLB_HITTER_ID}",
    f"/api/draft-detail/{PROSPECT_ID}",
    f"/api/player-percentiles/{MLB_HITTER_ID}",
    "/api/log",
    "/api/league/draft",
    "/api/league/prospects",
    "/api/league/rankings",
    "/api/league/scatter",
    "/api/offseason/phase/all",
    "/changelog",
]


@pytest.mark.real_web
@pytest.mark.parametrize("slug", list(_SLUGS))
def test_offseason_returns_200(app_client, slug):
    """AC-4: /offseason renders HTTP 200 on both OVR-present and OVR-less fixtures."""
    client, set_league = app_client
    set_league(slug)
    resp = client.get("/offseason")
    assert resp.status_code == 200, (
        f"/offseason on {slug} returned {resp.status_code}\n"
        f"{resp.get_data(as_text=True)[:1500]}"
    )


@pytest.mark.real_web
@pytest.mark.parametrize("slug", list(_SLUGS))
@pytest.mark.parametrize("route", _ROUTES)
def test_route_renders(app_client, route, slug):
    """Every key route returns a non-5xx status on both league types."""
    client, set_league = app_client
    set_league(slug)
    resp = client.get(route)
    assert resp.status_code < 500, (
        f"{route} on {slug} returned {resp.status_code}\n"
        f"{resp.get_data(as_text=True)[:1500]}"
    )


@pytest.mark.real_web
def test_root_redirects(app_client):
    """`/` redirects to a team page (not a 500)."""
    client, set_league = app_client
    set_league("_web_ovr")
    resp = client.get("/")
    assert resp.status_code in (200, 302)


@pytest.mark.real_web
def test_log_endpoint_returns_tail_and_path(app_client):
    """The bug-report log endpoint returns a tail + path, and serves a download."""
    client, set_league = app_client
    set_league("_web_ovr")
    r = client.get("/api/log?lines=10")
    assert r.status_code == 200
    j = r.get_json()
    assert j["ok"] is True
    assert j["path"].endswith("statspp.log")
    assert "tail" in j  # may be empty in a fresh test env — shape is what matters
    # Download path returns either the file (200) or a clean 404 when no log exists.
    rd = client.get("/api/log?download=1")
    assert rd.status_code in (200, 404)


@pytest.mark.real_web
def test_experimental_development_settings_save_and_render(app_client):
    """The hidden form stores only non-empty known keys and shows them again."""
    import json
    client, set_league = app_client
    set_league("_web_ovr")
    r = client.post("/settings", data={"action": "save_experimental_development", "aging_speed": " Fast ",
                                       "batter_development_speed": "", "other": "x"})
    assert r.status_code == 302
    from statsplusplus.config.league_context import get_data_dir
    saved = json.loads((get_data_dir() / "_web_ovr" / "config" / "league_settings.json").read_text())
    assert saved["experimental_development"] == {"aging_speed": "Fast"}
    page = client.get("/settings").get_data(as_text=True)
    assert "Experimental: league development settings" in page and 'value="Fast"' in page


# Pinned production route inventory: 66 (rule, methods) entries across 7 blueprints
# (62 unique URL patterns; HEAD/OPTIONS excluded). Asserted directly against
# statsplusplus.web.app.create_app() — never tautologically against web/app.py.
_EXPECTED_ROUTE_INVENTORY: list[tuple[str, tuple[str, ...]]] = [
    ("/", ("GET",)),
    ("/api/dev-mode", ("POST",)),
    ("/api/draft-detail/<int:pid>", ("GET",)),
    ("/api/draft-picks", ("GET",)),
    ("/api/draft-pool-upload", ("POST",)),
    ("/api/draft-settings", ("GET",)),
    ("/api/draft-settings", ("POST",)),
    ("/api/draft-settings/copy", ("POST",)),
    ("/api/draft-sim", ("POST",)),
    ("/api/draft-upload-list", ("POST",)),
    ("/api/feedback/context", ("GET",)),
    ("/api/feedback/preview", ("POST",)),
    ("/api/feedback/submit", ("POST",)),
    ("/api/finance-settings", ("GET",)),
    ("/api/finance-settings", ("POST",)),
    ("/api/game-date", ("GET",)),
    ("/api/league/advanced", ("GET",)),
    ("/api/league/draft", ("GET",)),
    ("/api/league/prospects", ("GET",)),
    ("/api/league/rankings", ("GET",)),
    ("/api/league/scatter", ("GET",)),
    ("/api/log", ("GET",)),
    ("/api/offseason/phase/<phase>", ("GET",)),
    ("/api/open-file-location", ("POST",)),
    ("/api/org-players/<int:team_id>", ("GET",)),
    ("/api/player-card/<int:pid>", ("GET",)),
    ("/api/player-percentile-history/<int:pid>", ("GET",)),
    ("/api/player-percentiles/<int:pid>", ("GET",)),
    ("/api/player-popup/<int:pid>", ("GET",)),
    ("/api/player-search", ("GET",)),
    ("/api/player/<int:pid>/batted-balls", ("GET",)),
    ("/api/player/<int:pid>/recent-form", ("GET",)),
    ("/api/prospect/<int:pid>", ("GET",)),
    ("/api/save-structure", ("POST",)),
    ("/api/save-token", ("POST",)),
    ("/api/session-token", ("GET",)),
    ("/api/set-offseason-phase", ("POST",)),
    ("/api/spring-plan", ("DELETE",)),
    ("/api/spring-plan", ("GET",)),
    ("/api/spring-plan", ("POST",)),
    ("/api/spring-project", ("POST",)),
    ("/api/test-connection", ("POST",)),
    ("/api/toggle-offseason", ("POST",)),
    ("/api/trade-value", ("POST",)),
    ("/api/update-check", ("GET",)),
    ("/api/waiver-wire", ("GET",)),
    ("/api/whats-new", ("GET",)),
    ("/api/whats-new/dismiss", ("POST",)),
    ("/api/wipe-league", ("POST",)),
    ("/changelog", ("GET",)),
    ("/dashboard", ("GET",)),
    ("/league", ("GET",)),
    ("/offseason", ("GET",)),
    ("/onboard", ("GET",)),
    ("/onboard/refresh-status", ("GET",)),
    ("/onboard/start-refresh", ("POST",)),
    ("/onboard/step1", ("POST",)),
    ("/onboard/step3", ("GET", "POST")),
    ("/player/<int:pid>", ("GET",)),
    ("/player/<int:pid>/statcast", ("GET",)),
    ("/refresh", ("POST",)),
    ("/refresh/status", ("GET",)),
    ("/settings", ("GET", "POST")),
    ("/switch-league/<slug>", ("GET",)),
    ("/team/<int:tid>", ("GET",)),
    ("/team/<int:tid>/minors", ("GET",)),
]


def test_create_app_registers_pinned_66_routes_and_7_blueprints():
    """AC-1: Canonical create_app() exposes the full 66-entry route inventory
    across all 7 blueprints and dead stub modules are removed."""
    from statsplusplus.web.app import create_app

    app = create_app(init_db=False)
    assert set(app.blueprints) == {
        "pages", "team", "league", "player", "settings", "api", "feedback",
    }

    actual = sorted(
        (r.rule, tuple(sorted(m for m in r.methods if m not in ("HEAD", "OPTIONS"))))
        for r in app.url_map.iter_rules()
        if r.endpoint != "static"
    )
    assert len(actual) == 66
    assert actual == _EXPECTED_ROUTE_INVENTORY
    assert not (_ROOT / "src" / "statsplusplus" / "web" / "routes" / "api.py").exists()
    assert not (_ROOT / "src" / "statsplusplus" / "web" / "routes" / "settings.py").exists()


def test_web_app_shim_zero_import_side_effects_and_lazy_app(tmp_path):
    """AC-2: Bare `import app` performs zero writes to STATSPP_DATA_DIR and does
    not run init_schema; accessing `app.app` lazily initializes via create_app()."""
    import sqlite3
    import subprocess

    data_dir = tmp_path / "isolated_data"
    dummy_league = data_dir / "dummy"
    dummy_league.mkdir(parents=True)
    # Empty sqlite file — init_schema would create tables inside it if called on bare import.
    db_path = dummy_league / "league.db"
    sqlite3.connect(db_path).close()

    env = dict(os.environ)
    env["STATSPP_DATA_DIR"] = str(data_dir)
    env["PYTHONPATH"] = f"{_ROOT / 'src'}{os.pathsep}{_ROOT / 'web'}"

    script = (
        "import sqlite3\n"
        "from pathlib import Path\n"
        "import app\n"
        "from statsplusplus.web import app as pkg_web\n"
        "assert app.create_app is pkg_web.create_app\n"
        "assert app.log is pkg_web.log\n"
        f"dd = Path({str(data_dir)!r})\n"
        "assert not (dd / 'app_config.json').exists(), 'bare import wrote app_config.json'\n"
        "assert not (dd / 'logs' / 'statspp.log').exists(), 'bare import wrote statspp.log'\n"
        "conn = sqlite3.connect(dd / 'dummy' / 'league.db')\n"
        "tables = conn.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall()\n"
        "conn.close()\n"
        "assert tables == [], f'bare import ran init_schema: {tables}'\n"
        # Now trigger PEP 562 lazy initialization via `app.app`
        "flask_app = app.app\n"
        "assert flask_app is app.app\n"
        "rules = [r for r in flask_app.url_map.iter_rules() if r.endpoint != 'static']\n"
        "assert len(rules) == 66\n"
        "assert (dd / 'app_config.json').exists()\n"
        "assert (dd / 'logs' / 'statspp.log').exists()\n"
        "conn = sqlite3.connect(dd / 'dummy' / 'league.db')\n"
        "tables_after = conn.execute(\"SELECT name FROM sqlite_master WHERE type='table'\").fetchall()\n"
        "conn.close()\n"
        "assert len(tables_after) > 0, 'lazy app.app did not run init_schema'\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


def test_spp_web_main_binds_localhost_and_delegates_to_create_app(monkeypatch):
    """AC-2: statsplusplus.web.app:main (spp-web) calls create_app() and binds localhost:5001."""
    from statsplusplus.web import app as pkg_web

    calls: list[dict] = []

    class _FakeApp:
        def run(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr(pkg_web, "create_app", lambda: _FakeApp())
    pkg_web.main()
    assert calls == [{"host": "127.0.0.1", "port": 5001, "debug": True}]


def test_web_app_shim_preserves_port_5001_main_block():
    """AC-2 & AC-6: web/app.py delegates to create_app() and preserves literal `port=5001)`."""
    src = (_ROOT / "web" / "app.py").read_text(encoding="utf-8")
    assert "create_app().run(" in src
    assert "port=5001)" in src
