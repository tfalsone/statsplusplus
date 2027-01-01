"""Tests for statsplusplus.web.context — request-scoped connection caching."""

import json
import sqlite3

import pytest

from statsplusplus.web.app import create_app
from statsplusplus.data.db import get_connection, init_schema


@pytest.fixture
def league_dir(tmp_path):
    """Create a minimal league directory with config and DB."""
    ld = tmp_path / "test_league"
    ld.mkdir()
    config_dir = ld / "config"
    config_dir.mkdir()

    # state.json
    (config_dir / "state.json").write_text(json.dumps({
        "game_date": "2033-07-15",
        "year": 2033,
        "my_team_id": 44,
    }))

    # league_settings.json
    (config_dir / "league_settings.json").write_text(json.dumps({
        "league": "Test League",
        "ratings_scale": "1-100",
        "team_names": {"44": "Test Team"},
        "team_abbr": {"44": "TST"},
        "divisions": {"Division": [44]},
        "pos_map": {"1": "P", "2": "C"},
        "role_map": {"11": "SP"},
        "level_map": {"1": "MLB"},
        "minimum_salary": 825000,
    }))

    # league_averages.json
    (config_dir / "league_averages.json").write_text(json.dumps({
        "year": 2033, "teams_in_sample": 20,
        "batting": {"avg": 0.255, "obp": 0.320, "slg": 0.410, "ops": 0.730,
                    "woba": 0.315, "babip": 0.295, "iso": 0.155, "k_pct": 0.22, "bb_pct": 0.08},
        "pitching": {"era": 4.10, "fip": 4.05, "x_fip": 4.10, "k_pct": 0.22,
                     "bb_pct": 0.08, "k_bb_pct": 0.14, "babip": 0.295, "avg": 0.255, "obp": 0.320},
        "dollar_per_war": 8000000,
    }))

    # Initialize DB with schema
    init_schema(ld)

    # Insert some test data
    conn = get_connection(ld)
    conn.execute(
        "INSERT INTO players (player_id, name, age, team_id, parent_team_id, level, pos, role) "
        "VALUES (1, 'Test Player', 25, 44, 44, '1', 6, 0)"
    )
    conn.execute(
        "INSERT INTO player_evaluation (player_id, eval_date, name, bucket, age, level, "
        "team_id, parent_team_id, composite, ceiling, fv, fv_str, surplus, surplus_yr1, "
        "stat_confidence, peak_war, years_control, ctrl_type) "
        "VALUES (1, '2033-07-15', 'Test Player', 'SS', 25, 'MLB', "
        "44, 44, 55, 60, 55, '55', 10000000, 5000000, "
        "1.0, 3.0, 3, 'contract')"
    )
    conn.execute(
        "INSERT INTO batting_stats (player_id, year, team_id, split_id, ab, h, pa) "
        "VALUES (1, 2033, 44, 1, 300, 80, 350)"
    )
    conn.commit()
    conn.close()

    return ld


@pytest.fixture
def app(league_dir, monkeypatch):
    """Create a test Flask app pointed at the test league."""
    monkeypatch.setenv("STATSPP_LEAGUE", "test_league")
    monkeypatch.setenv("STATSPP_DATA_DIR", str(league_dir.parent))
    # Write app config pointing to our test league
    (league_dir.parent / "app_config.json").write_text(json.dumps({
        "active_league": "test_league",
    }))

    test_app = create_app(league_dir.parent)
    test_app.config["TESTING"] = True
    return test_app


class TestRequestContext:
    def test_get_conn_returns_same_connection(self, app, league_dir):
        """Within a request, get_conn() returns the same connection object."""
        from statsplusplus.web.context import get_conn

        with app.test_request_context("/"):
            from flask import g
            g.league_dir = league_dir
            g.league_config = None  # Not needed for this test

            conn1 = get_conn()
            conn2 = get_conn()
            assert conn1 is conn2

    def test_conn_closed_on_teardown(self, app, league_dir):
        """Connection is closed after request teardown."""
        from statsplusplus.web.context import get_conn, close_conn

        with app.test_request_context("/"):
            from flask import g
            g.league_dir = league_dir

            conn = get_conn()
            # Verify it's open
            conn.execute("SELECT 1")
            close_conn()
            # Connection should be closed now
            # (sqlite3 doesn't raise on closed cursor in all cases,
            # but g._db_conn should be None)
            assert g._db_conn is None

    def test_get_eval_date_cached(self, app, league_dir):
        """get_eval_date() returns cached value on second call."""
        from statsplusplus.web.context import get_eval_date, get_conn

        with app.test_request_context("/"):
            from flask import g
            g.league_dir = league_dir

            ed1 = get_eval_date()
            ed2 = get_eval_date()
            assert ed1 == ed2
            assert ed1 == "2033-07-15"

    def test_get_league_averages_cached(self, app, league_dir):
        """get_league_averages() caches per request."""
        from statsplusplus.web.context import get_league_averages

        with app.test_request_context("/"):
            from flask import g
            g.league_dir = league_dir

            # Need a minimal cfg for league_dir access
            class FakeCfg:
                def __init__(self, ld):
                    self._league_dir = ld
                @property
                def league_dir(self):
                    return self._league_dir
                @property
                def year(self):
                    return 2033
            g.league_config = FakeCfg(league_dir)

            la1 = get_league_averages()
            la2 = get_league_averages()
            assert la1 is la2  # Same object (cached)
            assert la1["dollar_per_war"] == 8_000_000


# ---------------------------------------------------------------------------
# App Factory + Blueprints
# ---------------------------------------------------------------------------

class TestAppFactory:
    def test_blueprints_registered(self, app):
        """All 7 production blueprints should be registered."""
        assert set(app.blueprints) == {
            "pages", "team", "league", "player", "settings", "api", "feedback",
        }

    def test_blueprint_routes_exist(self, app):
        """Core blueprint routes should be in the URL map."""
        rules = [r.rule for r in app.url_map.iter_rules()]
        assert "/" in rules
        assert "/dashboard" in rules
        assert "/offseason" in rules
        assert "/changelog" in rules
        assert "/team/<int:tid>" in rules
        assert "/team/<int:tid>/minors" in rules
        assert "/league" in rules
        assert "/player/<int:pid>" in rules
        assert "/settings" in rules
        assert "/api/log" in rules
        assert "/api/feedback/context" in rules

    def test_filters_and_pres_global_registered(self, app):
        """AC-3: pres global and all 6 Jinja filters are registered."""
        from statsplusplus import presentation
        from statsplusplus.utils import formatting as fmt

        assert app.jinja_env.globals.get("pres") is presentation
        for name in ("fmt_ip", "short", "money", "surplus", "surplus_dash", "surplus_n"):
            assert name in app.jinja_env.filters, f"missing filter: {name}"
        assert app.jinja_env.filters["money"] is fmt.fmt_money

        t = app.jinja_env.from_string(
            "{{ ip|fmt_ip }}|{{ name|short }}|{{ val|surplus }}|{{ zero|surplus_dash }}|{{ val|surplus_n }}"
        )
        assert t.render(ip=33.333, name="Fernando Tatis Jr.", val=42_500, zero=0, money_unit="K") == (
            "33.1|F. Tatis Jr.|$42.5K|—|42.5"
        )
        assert t.render(ip=10.0, name="Mike Trout", val=47_200_000, zero=20_000, money_unit="M") == (
            "10.0|M. Trout|$47.2M|—|47.2"
        )

    def test_context_processor_all_ten_keys_safe_without_before_request(self, app):
        """AC-3: All 10 context_processor keys resolve safely in a bare request context."""
        ctx_fn = app.template_context_processors[None][-1]
        with app.test_request_context("/"):
            injected = ctx_fn()
        expected_keys = {
            "statsplus_base",
            "all_teams",
            "league_name",
            "league_list",
            "active_league_slug",
            "league_ready",
            "offseason_mode",
            "money_unit",
            "dev_mode",
            "dev_mode_env_locked",
        }
        assert set(injected.keys()) == expected_keys
        assert injected["statsplus_base"] == "https://statsplus.net/"
        assert injected["all_teams"] == []
        assert injected["league_name"] == "League"
        assert injected["money_unit"] == "M"
        assert injected["offseason_mode"] is False

    @pytest.mark.real_web
    def test_session_active_league_precedence(self, tmp_path, monkeypatch):
        """AC-3: session['active_league'] overrides global default in before_request."""
        for slug, name in (("lg_default", "Default League"), ("lg_session", "Session League")):
            cfg_dir = tmp_path / slug / "config"
            cfg_dir.mkdir(parents=True)
            (cfg_dir / "league_settings.json").write_text(json.dumps({
                "league": name,
                "statsplus_slug": slug,
                "ratings_scale": "1-100",
                "team_names": {"1": "Team One"},
                "team_abbr": {"1": "ONE"},
                "divisions": {"East": [1]},
                "pos_map": {"1": "P"},
                "role_map": {"11": "SP"},
                "level_map": {"1": "MLB"},
                "minimum_salary": 720000,
            }))
            (cfg_dir / "state.json").write_text(json.dumps({
                "game_date": "2033-04-01", "year": 2033, "my_team_id": 1,
            }))
            (cfg_dir / "league_averages.json").write_text(json.dumps({"year": 2033}))
            init_schema(tmp_path / slug)

        (tmp_path / "app_config.json").write_text(json.dumps({"active_league": "lg_default"}))
        monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
        monkeypatch.delenv("STATSPP_LEAGUE", raising=False)

        test_app = create_app(init_db=False)
        test_app.config["TESTING"] = True

        with test_app.test_client() as client:
            # Default league when session has no override
            resp = client.get("/changelog")
            assert resp.status_code == 200
            html1 = resp.get_data(as_text=True)
            assert 'href="/switch-league/lg_default" class="active"' in html1
            assert 'href="/switch-league/lg_session" class="active"' not in html1

            # Session override wins over app_config.json
            with client.session_transaction() as sess:
                sess["active_league"] = "lg_session"
            resp2 = client.get("/changelog")
            assert resp2.status_code == 200
            html2 = resp2.get_data(as_text=True)
            assert 'href="/switch-league/lg_session" class="active"' in html2
            assert 'href="/switch-league/lg_default" class="active"' not in html2

    @pytest.mark.real_web
    def test_missing_settings_exemptions_and_redirect(self, tmp_path, monkeypatch):
        """AC-3: When settings do not exist, non-exempt routes redirect to /onboard;
        /onboard, /static, /api/feedback/, and /api/dev-mode remain exempt."""
        monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
        monkeypatch.setenv("STATSPP_LEAGUE", "nonexistent_league")

        test_app = create_app(init_db=False)
        test_app.config["TESTING"] = True

        with test_app.test_client() as client:
            r_dash = client.get("/dashboard")
            assert r_dash.status_code == 302
            assert r_dash.headers["Location"].endswith("/onboard")

            r_onboard = client.get("/onboard")
            assert r_onboard.status_code == 200

            r_static = client.get("/static/dev_feedback.css")
            assert r_static.status_code == 200

            r_fb = client.get("/api/feedback/context")
            assert r_fb.status_code == 200

            r_dev = client.post("/api/dev-mode", json={"enabled": False})
            assert r_dev.status_code != 302

    @pytest.mark.real_web
    def test_not_ready_exemptions_and_redirect(self, tmp_path, monkeypatch):
        """AC-3: When settings exist but DB/averages are missing, non-exempt routes
        redirect to /settings while _EXEMPT_PREFIXES (incl. /changelog, /api/feedback/) pass."""
        cfg_dir = tmp_path / "partial_lg" / "config"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "league_settings.json").write_text(json.dumps({
            "league": "Partial League",
            "ratings_scale": "1-100",
            "team_names": {"1": "Team One"},
            "team_abbr": {"1": "ONE"},
            "divisions": {"East": [1]},
        }))
        (cfg_dir / "state.json").write_text(json.dumps({
            "game_date": "2033-04-01", "year": 2033, "my_team_id": 1,
        }))
        monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
        monkeypatch.setenv("STATSPP_LEAGUE", "partial_lg")

        test_app = create_app(init_db=False)
        test_app.config["TESTING"] = True

        with test_app.test_client() as client:
            r_league = client.get("/league")
            assert r_league.status_code == 302
            assert r_league.headers["Location"].endswith("/settings")

            for exempt in ("/settings", "/changelog", "/api/feedback/context", "/api/whats-new"):
                r = client.get(exempt)
                assert r.status_code == 200, f"{exempt} returned {r.status_code}"

    def test_error_handler_json_and_html_500(self, app, monkeypatch):
        """AC-3: Production 500 handler returns JSON for /api/* & /refresh*, HTML for pages."""
        def _boom():
            raise RuntimeError("synthetic boom")

        monkeypatch.setitem(app.view_functions, "api.api_log", _boom)
        monkeypatch.setitem(app.view_functions, "api.refresh_status", _boom)
        monkeypatch.setitem(app.view_functions, "pages.changelog", _boom)

        app.debug = False
        app.testing = False
        app.config["PROPAGATE_EXCEPTIONS"] = None
        client = app.test_client()

        r_api = client.get("/api/log")
        assert r_api.status_code == 500
        assert r_api.is_json
        assert r_api.get_json() == {"ok": False, "error": "Internal server error"}

        r_ref = client.get("/refresh/status")
        assert r_ref.status_code == 500
        assert r_ref.is_json
        assert r_ref.get_json() == {"ok": False, "error": "Internal server error"}

        r_html = client.get("/changelog")
        assert r_html.status_code == 500
        assert "text/html" in r_html.content_type
        assert "Something went wrong (500)" in r_html.get_data(as_text=True)
        assert "synthetic boom" not in r_html.get_data(as_text=True)

        assert client.get("/does-not-exist-404").status_code == 404

        app.testing = True
        with pytest.raises(RuntimeError, match="synthetic boom"):
            client.get("/api/log")


class TestSecretKeyPersistence:
    """A2-1: _ensure_secret_key recovers from corrupt/non-dict/OSError config and writes atomically."""

    def test_recovers_from_corrupt_json(self, tmp_path, monkeypatch):
        from statsplusplus.web.app import _ensure_secret_key

        monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
        cfg_path = tmp_path / "app_config.json"
        cfg_path.write_text("{corrupt json")

        key1 = _ensure_secret_key()
        assert isinstance(key1, str) and len(key1) == 64
        int(key1, 16)
        assert json.loads(cfg_path.read_text(encoding="utf-8")) == {"flask_secret_key": key1}
        assert _ensure_secret_key() == key1

    @pytest.mark.parametrize("raw", ["[1, 2, 3]", "null", '"scalar"'])
    def test_recovers_from_non_dict_json(self, tmp_path, monkeypatch, raw):
        from statsplusplus.web.app import _ensure_secret_key

        monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
        cfg_path = tmp_path / "app_config.json"
        cfg_path.write_text(raw)

        key1 = _ensure_secret_key()
        assert isinstance(key1, str) and len(key1) == 64
        assert json.loads(cfg_path.read_text(encoding="utf-8")) == {"flask_secret_key": key1}
        assert _ensure_secret_key() == key1

    def test_recovers_from_invalid_utf8_bytes(self, tmp_path, monkeypatch):
        from statsplusplus.web.app import _ensure_secret_key

        monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
        cfg_path = tmp_path / "app_config.json"
        cfg_path.write_bytes(b"\xff\xfe\x00")

        key1 = _ensure_secret_key()
        assert isinstance(key1, str) and len(key1) == 64
        int(key1, 16)
        assert json.loads(cfg_path.read_text(encoding="utf-8")) == {"flask_secret_key": key1}
        assert _ensure_secret_key() == key1

    @pytest.mark.parametrize("bad_val", ["", "   ", 123, None])
    def test_replaces_invalid_or_blank_secret_key(self, tmp_path, monkeypatch, bad_val):
        from statsplusplus.web.app import _ensure_secret_key

        monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
        cfg_path = tmp_path / "app_config.json"
        cfg_path.write_text(json.dumps({"active_league": "emlb", "flask_secret_key": bad_val}))

        key1 = _ensure_secret_key()
        assert isinstance(key1, str) and len(key1) == 64
        int(key1, 16)
        saved = json.loads(cfg_path.read_text(encoding="utf-8"))
        assert saved == {"active_league": "emlb", "flask_secret_key": key1}
        assert _ensure_secret_key() == key1

    def test_oserror_on_read_returns_ephemeral_key_without_overwriting(
        self, tmp_path, monkeypatch, caplog
    ):
        import logging
        from pathlib import Path
        import statsplusplus.web.app as web_app_mod

        monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
        cfg_path = tmp_path / "app_config.json"
        original_payload = json.dumps({"active_league": "emlb", "statsplus_token": "tok123"})
        cfg_path.write_text(original_payload, encoding="utf-8")

        real_read_text = Path.read_text

        def _flaky_read(self, *args, **kwargs):
            if self == cfg_path:
                raise OSError("unreadable config")
            return real_read_text(self, *args, **kwargs)

        write_calls = []

        def _spy_write(path, text):
            write_calls.append((path, text))

        monkeypatch.setattr(Path, "read_text", _flaky_read)
        monkeypatch.setattr(web_app_mod, "atomic_write_text", _spy_write)

        with caplog.at_level(logging.WARNING, logger="statspp.web"):
            key = web_app_mod._ensure_secret_key()

        assert isinstance(key, str) and len(key) == 64
        int(key, 16)
        assert write_calls == []
        assert real_read_text(cfg_path, encoding="utf-8") == original_payload
        matching = [
            r for r in caplog.records
            if r.name == "statspp.web"
            and r.levelno == logging.WARNING
            and "unreadable config" in r.getMessage()
        ]
        assert len(matching) == 1

    def test_uses_atomic_write_and_preserves_sibling_keys(self, tmp_path, monkeypatch):
        import statsplusplus.web.app as web_app_mod

        monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
        cfg_path = tmp_path / "app_config.json"
        cfg_path.write_text(json.dumps({"active_league": "emlb"}))

        calls = []
        real_atomic = web_app_mod.atomic_write_text

        def _spy(path, text):
            calls.append((path, text))
            return real_atomic(path, text)

        monkeypatch.setattr(web_app_mod, "atomic_write_text", _spy)

        key1 = web_app_mod._ensure_secret_key()
        assert len(calls) == 1
        assert calls[0][0] == cfg_path
        saved = json.loads(cfg_path.read_text(encoding="utf-8"))
        assert saved["active_league"] == "emlb"
        assert saved["flask_secret_key"] == key1
        assert not list(tmp_path.glob("*.tmp"))

        # Subsequent call returns persisted key without rewriting
        key2 = web_app_mod._ensure_secret_key()
        assert key2 == key1
        assert len(calls) == 1


def test_offseason_spring_warning_uses_statspp_web_logger(app, league_dir, monkeypatch, caplog):
    """A2-2: Spring projection failure logs warning on statspp.web (not bare web)."""
    import logging
    import api_routes
    import offseason_queries as osq
    import queries
    import statsplusplus.web.routes.pages as pages_mod

    sp = league_dir / "config" / "state.json"
    st = json.loads(sp.read_text(encoding="utf-8"))
    st["offseason_phase"] = "spring"
    sp.write_text(json.dumps(st), encoding="utf-8")

    monkeypatch.setattr(queries, "get_my_team_id", lambda: 44)
    monkeypatch.setattr(osq, "get_arbitration", lambda tid: {})
    monkeypatch.setattr(osq, "get_market_board", lambda tid: {})
    monkeypatch.setattr(osq, "get_extension_candidates", lambda tid: {})
    monkeypatch.setattr(osq, "get_option_decisions", lambda tid: {})
    monkeypatch.setattr(osq, "get_rule5", lambda tid: {})
    monkeypatch.setattr(osq, "get_season_review", lambda tid: {})
    monkeypatch.setattr(osq, "panels_for_phase", lambda phase: {})
    monkeypatch.setattr(api_routes, "finance_payload", lambda tid: {})

    def _boom(_tid):
        raise RuntimeError("synthetic spring boom")

    monkeypatch.setattr(osq, "load_spring_plan", _boom)
    monkeypatch.setattr(pages_mod, "render_template", lambda tpl, **kw: "ok")

    with caplog.at_level(logging.WARNING, logger="statspp.web"):
        resp = app.test_client().get("/offseason")

    assert resp.status_code == 200
    matching = [
        r for r in caplog.records
        if r.name == "statspp.web"
        and r.levelno == logging.WARNING
        and "spring projection failed: synthetic spring boom" in r.getMessage()
    ]
    assert len(matching) == 1
