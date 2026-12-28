"""Canonical Flask application factory for Stats++.

Creates and configures the Flask app with:
- File logging to STATSPP_DATA_DIR/logs/statspp.log
- Persistent Flask session secret key in app_config.json
- All 7 production blueprints (pages, team, league, player, settings, api, feedback)
- Presentation global (`pres`) and all 6 Jinja template filters
- Request-scoped league context middleware, DB teardown, context processor, and
  production JSON/HTML 500 error handling

Usage:
    from statsplusplus.web.app import create_app
    app = create_app()
    app.run(host="127.0.0.1", port=5001, debug=True)
"""

from __future__ import annotations

import json
import secrets
import sys
from pathlib import Path

from flask import Flask, Response, g, jsonify, redirect, request, session
from jinja2 import pass_context
import werkzeug.exceptions

from statsplusplus import presentation as _presentation
from statsplusplus.config.league_config import LeagueConfig, league_minimum
from statsplusplus.config.league_context import (
    get_active_league_slug,
    get_app_config_path,
    get_data_dir,
    get_dev_mode,
    get_league_dir,
    is_dev_mode_env_locked,
)
from statsplusplus.utils import formatting as fmt
from statsplusplus.utils.fileio import atomic_write_text
from statsplusplus.utils.logging import get_logger, setup_logging
from statsplusplus.web.cache import LeagueCache
from statsplusplus.web.context import close_conn

log = get_logger("web")

_EXEMPT_PREFIXES = (
    "/settings",
    "/onboard",
    "/switch-league",
    "/refresh",
    "/static",
    "/api/test-connection",
    "/api/game-date",
    "/api/wipe-league",
    "/api/update-check",
    "/api/whats-new",
    "/api/feedback/",
    "/api/dev-mode",
    "/changelog",
)

_NO_SETTINGS_EXEMPT_PREFIXES = (
    "/onboard",
    "/static",
    "/api/feedback/",
    "/api/dev-mode",
)


def _money_unit() -> str:
    """Display unit for summed values in the active league (M or K), from its minimum salary."""
    if getattr(g, "league_dir", None):
        return fmt.money_unit(league_minimum(Path(g.league_dir)))
    return fmt.MONEY_UNIT_M


@pass_context
def _fmt_surplus(ctx, val):
    """Dollars to the league's unit (M, K or whole dollars)."""
    return fmt.fmt_surplus(val, ctx.get("money_unit", fmt.MONEY_UNIT_M))


@pass_context
def _fmt_surplus_or_dash(ctx, val):
    return fmt.fmt_surplus_or_dash(val, ctx.get("money_unit", fmt.MONEY_UNIT_M))


@pass_context
def _fmt_surplus_num(ctx, val):
    return fmt.fmt_surplus_num(val, ctx.get("money_unit", fmt.MONEY_UNIT_M))


def _ensure_secret_key() -> str:
    """Load or generate and persist the Flask session secret key in app_config.json."""
    app_cfg_path = get_app_config_path()
    app_cfg: dict[str, object] = {}
    if app_cfg_path.exists():
        try:
            loaded = json.loads(app_cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                app_cfg = dict(loaded)
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass
        except OSError as exc:
            log.warning(
                "Could not read %s (%s); using ephemeral Flask secret key",
                app_cfg_path,
                exc,
            )
            return secrets.token_hex(32)
    existing = app_cfg.get("flask_secret_key")
    if isinstance(existing, str) and bool(existing.strip()):
        return existing
    key = secrets.token_hex(32)
    app_cfg["flask_secret_key"] = key
    app_cfg_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(app_cfg_path, json.dumps(app_cfg, indent=2) + "\n")
    return key


def _init_league_schemas() -> None:
    """Run idempotent DB schema migration on startup for all leagues in data dir."""
    try:
        from statsplusplus.data import db as _db_mod

        data_dir = get_data_dir()
        if data_dir.is_dir():
            for league_dir in data_dir.iterdir():
                if league_dir.is_dir() and (league_dir / "league.db").exists():
                    _db_mod.init_schema(league_dir)
    except Exception:
        pass  # non-fatal on startup — queries will fail with clear error if schema is stale


def create_app(project_root: Path | None = None, *, init_db: bool = True) -> Flask:
    """Create and configure the canonical Flask application.

    Args:
        project_root: Optional project root directory. Falls back to the repo
            root when omitted or when ``project_root / "web" / "templates"``
            does not exist.
        init_db: Run idempotent startup schema checks across leagues in
            ``get_data_dir()``. Set ``False`` in unit tests that do not need
            startup migration scans.

    Returns:
        Configured Flask app ready to serve all production routes.
    """
    repo_root = Path(__file__).resolve().parents[3]
    if project_root is not None and (project_root / "web" / "templates").is_dir():
        web_root = project_root / "web"
    else:
        web_root = repo_root / "web"

    if str(web_root) not in sys.path:
        sys.path.insert(0, str(web_root))

    # Configure file logging so web errors land in STATSPP_DATA_DIR/logs/statspp.log.
    # Idempotent — safe if already configured.
    setup_logging(get_data_dir() / "logs")

    app = Flask(
        __name__,
        template_folder=str(web_root / "templates"),
        static_folder=str(web_root / "static"),
    )
    app.json.sort_keys = False
    app.jinja_env.policies["json.dumps_kwargs"] = {"sort_keys": False}
    app.jinja_env.globals["pres"] = _presentation
    app.secret_key = _ensure_secret_key()
    cache = LeagueCache()
    app.extensions["league_cache"] = cache
    _rjson = lambda p: json.loads(p.read_text()) if p.exists() else {}

    def _try_json(slug: str, sig: tuple[object, ...], key: str, path: Path) -> dict | None:
        try:
            return cache.get_or_set_league(slug, sig, key, lambda: _rjson(path))
        except (json.JSONDecodeError, OSError):
            return None

    # --- Template filters ---
    app.jinja_env.filters["fmt_ip"] = fmt.fmt_ip
    app.jinja_env.filters["short"] = fmt.short_name
    app.jinja_env.filters["money"] = fmt.fmt_money
    app.jinja_env.filters["surplus"] = _fmt_surplus
    app.jinja_env.filters["surplus_dash"] = _fmt_surplus_or_dash
    app.jinja_env.filters["surplus_n"] = _fmt_surplus_num

    # --- Register all 7 production blueprints ---
    from statsplusplus.web.routes.pages import bp as pages_bp
    from statsplusplus.web.routes.team import bp as team_bp
    from statsplusplus.web.routes.league import bp as league_bp
    from statsplusplus.web.routes.player import bp as player_bp
    from settings_routes import settings_bp
    from api_routes import api_bp
    from feedback_routes import feedback_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(team_bp)
    app.register_blueprint(league_bp)
    app.register_blueprint(player_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(feedback_bp)

    if init_db:
        _init_league_schemas()

    # --- Request lifecycle ---

    @app.before_request
    def _set_league_context() -> None | werkzeug.wrappers.Response:
        """Populate Flask g with league-scoped config.

        Active league priority:
          1. Flask session (per-browser, set by /switch-league)
          2. app_config.json / STATSPP_LEAGUE (global default, set by onboarding)
        """
        global_sig = cache.global_signature(get_data_dir(), get_app_config_path())
        slug = session.get("active_league") or cache.get_or_set_global(
            global_sig, "active_league_slug", get_active_league_slug, copy_value=False
        )
        league_dir = get_league_dir(slug)
        league_sig = cache.league_signature(slug, league_dir)
        settings_exist = league_sig[4] >= 0

        if not settings_exist and not request.path.startswith(_NO_SETTINGS_EXEMPT_PREFIXES):
            return redirect("/onboard")

        cfg_dir = league_dir / "config"
        cfg = LeagueConfig(
            base_dir=league_dir,
            preloaded_settings=_try_json(slug, league_sig, "league_settings", cfg_dir / "league_settings.json"),
            preloaded_state=_try_json(slug, league_sig, "state", cfg_dir / "state.json"),
        )
        g.league_slug, g.league_dir, g.league_config = slug, league_dir, cfg
        g.league_ready = league_sig[0] >= 0 and league_sig[8] >= 0
        if league_sig[8] >= 0:
            la = _try_json(slug, league_sig, "league_averages", cfg_dir / "league_averages.json")
            if la is not None:
                g._la_cache = la

        if not g.league_ready and not any(
            request.path.startswith(p) for p in _EXEMPT_PREFIXES
        ):
            return redirect("/settings")
        return None

    @app.teardown_request
    def _teardown(exc: BaseException | None) -> None:
        """Close DB connection and log errors."""
        close_conn(exc)
        if exc and not isinstance(exc, werkzeug.exceptions.HTTPException):
            log.error("Request teardown error: %s", exc, exc_info=exc)

    @app.errorhandler(Exception)
    def _handle_exception(e: Exception):
        if isinstance(e, werkzeug.exceptions.HTTPException):
            return e
        log.error(
            "Unhandled exception on %s %s: %s",
            request.method,
            request.path,
            e,
            exc_info=True,
        )
        propagate = app.config.get("PROPAGATE_EXCEPTIONS")
        if propagate is None:
            propagate = app.testing or app.debug
        if propagate:
            raise e
        if request.path.startswith("/api/") or request.path.startswith("/refresh"):
            return jsonify({"ok": False, "error": "Internal server error"}), 500
        body = (
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<title>Server Error — Stats++</title>"
            "<style>body{background:#0d1117;color:#e6edf3;font-family:monospace;padding:3rem;line-height:1.6;}"
            ".card{max-width:560px;margin:0 auto;background:#161b22;border:1px solid #30363d;border-radius:8px;padding:1.5rem 2rem;}"
            "h1{margin:0 0 .5rem;font-size:1.25rem;color:#f85149;}a{color:#58a6ff;}</style></head>"
            "<body><div class='card'><h1>Something went wrong (500)</h1>"
            "<p>An unexpected error occurred while rendering this page. The full traceback has been recorded in the app log.</p>"
            "<p><a href='/'>Return to dashboard</a> · <a href='/api/log'>View log</a></p>"
            "</div></body></html>"
        )
        return Response(body, status=500, mimetype="text/html")

    # --- Context processors ---

    @app.context_processor
    def _inject_globals() -> dict:
        """Inject global template variables safely even without before_request."""
        cfg = getattr(g, "league_config", None)
        slug = cfg.settings.get("statsplus_slug", "") if cfg is not None else ""

        data_dir = get_data_dir()
        global_sig = cache.global_signature(data_dir, get_app_config_path())
        league_list = cache.get_or_set_global(
            global_sig, "league_list",
            lambda: [
                {"slug": d.name, "name": json.loads((d / "config" / "league_settings.json").read_text()).get("league", d.name)}
                for d in sorted(data_dir.iterdir())
                if d.is_dir() and (d / "config" / "league_settings.json").exists()
            ] if data_dir.is_dir() else [],
        )

        ld = Path(g.league_dir) if getattr(g, "league_dir", None) else None
        active_slug = getattr(g, "league_slug", "") or (ld.name if ld else "")
        league_sig = cache.league_signature(active_slug, ld) if ld is not None else None
        offseason_mode = False
        try:
            if ld is not None and league_sig is not None:
                st = cache.get_or_set_league(active_slug, league_sig, "state", lambda: _rjson(ld / "config" / "state.json"))
                offseason_mode = bool(st.get("offseason_mode", False))
        except Exception:
            offseason_mode = False

        return {
            "statsplus_base": f"https://statsplus.net/{slug}",
            "all_teams": (
                cache.get_or_set_league(active_slug, league_sig, "all_teams", lambda: sorted(cfg.team_names_map.items(), key=lambda x: x[1]))
                if cfg is not None and getattr(g, "league_ready", False) and league_sig is not None
                else []
            ),
            "league_name": cfg.settings.get("league", "League") if cfg is not None else "League",
            "league_list": league_list,
            "active_league_slug": getattr(g, "league_slug", ""),
            "league_ready": getattr(g, "league_ready", False),
            "offseason_mode": offseason_mode,
            "money_unit": cache.get_or_set_league(active_slug, league_sig, "money_unit", _money_unit, copy_value=False) if ld and league_sig else fmt.MONEY_UNIT_M,
            "dev_mode": cache.get_or_set_global(global_sig, "dev_mode", get_dev_mode, copy_value=False),
            "dev_mode_env_locked": is_dev_mode_env_locked(),
        }

    return app


def main() -> None:
    """Entry point for running the web server (`spp-web`)."""
    app = create_app()
    app.run(host="127.0.0.1", port=5001, debug=True)
