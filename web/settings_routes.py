"""Settings, onboarding, and league-switching routes.

Blueprint: settings_bp
Prefix: none (routes are /, /settings, /onboard/*, /switch-league/<slug>)
"""

from contextlib import nullcontext
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from flask import Blueprint, current_app, g, has_app_context, jsonify, redirect, render_template, request, session

from statsplusplus.config.league_config import DEFAULT_MINIMUM_SALARY
from statsplusplus.config.league_context import (
    get_active_league_slug,
    get_app_config_path,
    get_data_dir,
    get_league_dir,
    get_statsplus_token,
    set_statsplus_token,
)
from statsplusplus.data.refresh import acquire_refresh_lock, release_refresh_lock
from statsplusplus.utils.logging import get_logger
from statsplusplus.web.cache import get_league_cache

settings_bp = Blueprint("settings", __name__)
log = get_logger("web.settings")

_EXP_DEV_MAX_LEN = 64
_EXP_DEV_RE = re.compile(r"^[A-Za-z0-9 ._+\-/%()]+$")
_recalc_lock_guard = threading.Lock()


def _invalidate_league(slug: str | None = None, *, app=None) -> None:
    cache = get_league_cache(app)
    target = slug if slug is not None else (str(g.league_slug) if has_app_context() and getattr(g, "league_slug", None) else Path(_get_cfg().league_dir).name)
    if cache is not None and target: cache.invalidate_league(target)


def _invalidate_global(*, app=None) -> None:
    if (cache := get_league_cache(app)) is not None: cache.invalidate_global()


def _client_lock():
    return cache.game_date_lock if (cache := get_league_cache()) is not None else nullcontext()


def _validate_experimental_development(form, keys) -> tuple[dict[str, str], str | None]:
    """Validate and trim experimental development marker inputs.

    Returns ``(cleaned_dict, None)`` on success, or ``({}, error_message)`` if
    any non-empty value exceeds ``_EXP_DEV_MAX_LEN`` or contains disallowed characters.
    """
    cleaned: dict[str, str] = {}
    for k in keys:
        raw = form.get(k, "")
        if not isinstance(raw, str):
            return {}, f"Invalid value for {k}."
        val = raw.strip()
        if not val:
            continue
        if len(val) > _EXP_DEV_MAX_LEN:
            return {}, f"{k} must be at most {_EXP_DEV_MAX_LEN} characters."
        if not _EXP_DEV_RE.fullmatch(val):
            return {}, f"{k} contains invalid characters (use letters, digits, spaces, or ._+-/%())."
        cleaned[k] = val
    return cleaned, None


def _trigger_scale_recalculation(league_dir: Path, ratings_scale: str, *, slug: str | None = None, app=None) -> tuple[bool, str]:
    """Spawn a background fv_calc recalculation guarded by the per-league refresh lock.

    Returns ``(True, detail)`` when launched, or ``(False, message)`` when the
    league refresh lock is already held.
    """
    with _recalc_lock_guard:
        ok, detail = acquire_refresh_lock(league_dir)
    if not ok:
        log.warning("ratings_scale changed to %s — skipped recalculation (%s)", ratings_scale, detail)
        return False, f"Ratings scale saved, but recalculation was skipped: {detail}"

    target_app = app if app is not None else (current_app._get_current_object() if has_app_context() else None)
    target_slug = slug or (str(g.league_slug) if has_app_context() and getattr(g, "league_slug", None) else league_dir.name)

    def _recalc():
        try:
            from statsplusplus.evaluation.service import run_batch
            run_batch(league_dir)
        except Exception:
            log.exception("ratings_scale recalculation failed for %s", league_dir)
        finally:
            try:
                _invalidate_league(target_slug, app=target_app)
            except Exception:
                log.warning("cache invalidation failed for %s", target_slug, exc_info=True)
            finally:
                release_refresh_lock(league_dir)

    t = threading.Thread(target=_recalc, daemon=True)
    try:
        t.start()
    except Exception:
        release_refresh_lock(league_dir)
        raise
    log.info("ratings_scale changed to %s — triggered fv_calc recalculation", ratings_scale)
    return True, detail


def _render_settings_page(cfg, queries, **extra):
    """Render settings.html with shared GET / validation-error context."""
    current_team = queries.get_my_team_id()
    teams = sorted(cfg.team_names_map.items(), key=lambda x: x[1])
    state = queries.get_state()

    from web_league_context import get_db
    counts = {}
    try:
        conn = get_db()
        for tbl in ["players", "ratings", "batting_stats", "pitching_stats", "contracts", "teams"]:
            counts[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
    except Exception:
        counts = {tbl: 0 for tbl in ["players", "ratings", "batting_stats", "pitching_stats", "contracts", "teams"]}

    all_mlb_teams = {int(k): v for k, v in cfg.team_abbr_map.items()}
    statsplus_token = get_statsplus_token(cfg.league_dir)
    ctx = {
        "current": current_team,
        "teams": teams,
        "cfg": cfg,
        "state": state,
        "statsplus_token": statsplus_token,
        "counts": counts,
        "league_groups": cfg.leagues,
        "all_mlb_teams": all_mlb_teams,
        "leagues_json": json.dumps(cfg.leagues, indent=2),
    }
    ctx.update(extra)
    return render_template("settings.html", **ctx)


def _get_cfg():
    """Get config from request context or fallback."""
    if hasattr(g, "league_config"):
        return g.league_config
    from statsplusplus.config.league_config import LeagueConfig; config = LeagueConfig()
    return config


# ── Settings ──


@settings_bp.route("/settings", methods=["GET", "POST"])
def settings():
    import queries
    cfg = _get_cfg()

    if request.method == "POST":
        action = request.form.get("action", "")

        if action == "set_team":
            queries.set_my_team(int(request.form["team_id"]))
            _invalidate_league()

        elif action == "save_identity":
            s = cfg.settings
            s["league"] = request.form.get("league_name", s.get("league", ""))
            slug = request.form.get("statsplus_slug", "").strip()
            if slug:
                s["statsplus_slug"] = slug
            wc = request.form.get("wild_cards_per_league", "")
            if wc.isdigit():
                s["wild_cards_per_league"] = int(wc)
            dh = request.form.get("dh_rule", "")
            if dh in ("No DH", "Universal DH", "AL Only DH"):
                s["dh_rule"] = dh
            scale_changed = False
            rs = request.form.get("ratings_scale", "")
            if rs in ("1-100", "20-80"):
                scale_changed = rs != s.get("ratings_scale")
                s["ratings_scale"] = rs
            settings_path = cfg.league_dir / "config" / "league_settings.json"
            settings_path.write_text(json.dumps(s, indent=2) + "\n")
            cfg.reload()
            _invalidate_league()
            if scale_changed:
                started, recalc_msg = _trigger_scale_recalculation(cfg.league_dir, rs)
                if not started:
                    return _render_settings_page(cfg, queries, recalc_error=recalc_msg), 409

        elif action == "save_financial":
            s = cfg.settings
            ms = request.form.get("minimum_salary", "")
            if ms.isdigit():
                s["minimum_salary"] = int(ms)
            pe = request.form.get("pyth_exp", "")
            try:
                s["pyth_exp"] = round(float(pe), 2)
            except (ValueError, TypeError):
                pass
            s["perpetual_arb"] = bool(request.form.get("perpetual_arb"))
            settings_path = cfg.league_dir / "config" / "league_settings.json"
            settings_path.write_text(json.dumps(s, indent=2) + "\n")
            cfg.reload()
            _invalidate_league()

        elif action == "save_experimental_development":
            # Experimental and hidden: the commissioner's OOTP development settings, if known. Regime markers
            # for the learned development rates only (a change restarts them); never applied as multipliers.
            cleaned, err = _validate_experimental_development(request.form, cfg.EXPERIMENTAL_DEVELOPMENT_KEYS)
            if err is not None:
                return _render_settings_page(cfg, queries, dev_error=err), 400
            s = cfg.settings
            s["experimental_development"] = cleaned
            settings_path = cfg.league_dir / "config" / "league_settings.json"
            settings_path.write_text(json.dumps(s, indent=2) + "\n")
            cfg.reload()
            _invalidate_league()

        elif action == "save_token":
            # Sanctioned auth (https://wiki.statsplus.net/web-tools/statsplus-api):
            # a per-team API token from this league's Prefs page on StatsPlus.
            # This is the only supported auth method (cookie auth discontinued).
            token = request.form.get("statsplus_token", "").strip()
            set_statsplus_token(token, cfg.league_dir)
            _invalidate_league()

        elif action == "save_structure":
            try:
                leagues = json.loads(request.form.get("leagues_json", "[]"))
                if not isinstance(leagues, list):
                    raise ValueError("Must be a JSON array")
                s = cfg.settings
                s["leagues"] = leagues
                flat = {}
                for lg in leagues:
                    for div_name, tids in lg.get("divisions", {}).items():
                        flat[f"{lg['short']} {div_name}"] = tids
                s["divisions"] = flat
                settings_path = cfg.league_dir / "config" / "league_settings.json"
                settings_path.write_text(json.dumps(s, indent=2) + "\n")
                cfg.reload()
                _invalidate_league()
            except (ValueError, json.JSONDecodeError, KeyError) as e:
                return _render_settings_page(
                    cfg, queries,
                    leagues_json=request.form.get("leagues_json", ""),
                    structure_error=str(e),
                )

        return redirect("/settings")

    # GET — gather all settings data
    return _render_settings_page(cfg, queries)


# ── League Switching ──


@settings_bp.route("/switch-league/<slug>")
def switch_league(slug):
    league_dir = get_league_dir(slug)
    if not (league_dir / "config" / "league_settings.json").exists():
        return "League not found", 404
    session["active_league"] = slug
    return redirect("/")


# ── Onboarding Wizard ──

_onboard_refresh = {"running": False, "stage": "", "error": "", "done": False, "slug": ""}


@settings_bp.route("/onboard")
def onboard():
    return render_template("onboard.html", step=1, slug="",
                           statsplus_token=get_statsplus_token())


@settings_bp.route("/onboard/step1", methods=["POST"])
def onboard_step1():
    slug = request.form.get("slug", "").strip().lower()
    token = request.form.get("statsplus_token", "").strip()

    def _err(msg):
        return render_template("onboard.html", step=1, slug=slug,
                               statsplus_token=token, error=msg)

    if not slug:
        return _err("Slug is required")
    if not token:
        return _err("An API token is required — grab your per-team token from StatsPlus")

    # Persist the token globally so it survives until the league dir exists.
    app_cfg_path = get_app_config_path()
    app_cfg_path.parent.mkdir(parents=True, exist_ok=True)
    app_cfg = json.loads(app_cfg_path.read_text()) if app_cfg_path.exists() else {}
    app_cfg["statsplus_token"] = token
    app_cfg_path.write_text(json.dumps(app_cfg, indent=2) + "\n")
    _invalidate_global()
    _invalidate_league(slug)

    try:
        from statsplusplus.client import statsplus as client
        # Validate the token cheaply. Do NOT kick off a /ratings export here —
        # /ratings is rate-limited to once per 5 min per team, and firing it on a
        # save/verify burns that budget so the user's next refresh gets refused.
        # The refresh kicks off its own ratings export when it actually needs it.
        ok, detail = client.tokencheck(slug, token)
        if not ok:
            return _err(f"Token check failed: {detail}")
        with _client_lock():
            client.configure(slug, token)
            client.get_date()  # cheap, non-rate-limited connectivity check
        ratings_poll_url = ""
    except client.TokenExpiredError:
        return _err("Token expired or invalid — log in on StatsPlus to refresh it.")
    except Exception as e:
        return _err(f"Connection failed: {e}")
    return render_template("onboard.html", step=2, slug=slug,
                           ratings_poll_url=ratings_poll_url)


def _run_onboard_refresh(slug, ratings_poll_url="", *, app=None):
    """Run refresh.py for onboarding, capturing stage progress."""
    _log = get_logger("onboard")
    _log.info("=== onboard refresh started (slug=%s) ===", slug)
    try:
        token = get_statsplus_token()
        script = Path(__file__).parent.parent / "src" / "statsplusplus" / "data" / "refresh.py"
        cmd = [sys.executable, "-u", str(script)]
        env = {**os.environ, "STATSPLUS_LEAGUE_URL": slug, "STATSPP_LEAGUE": slug}
        if token:
            env["STATSPLUS_TOKEN"] = token
        if ratings_poll_url:
            env["RATINGS_POLL_URL"] = ratings_poll_url
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, env=env,
        )
        for line in proc.stdout:
            line = line.strip()
            if line:
                _log.debug(line)
            if line.startswith("──"):
                _onboard_refresh["stage"] = line
        proc.wait(timeout=600)
        if proc.returncode != 0:
            _log.error("refresh exited with code %d", proc.returncode)
            _onboard_refresh["error"] = _onboard_refresh["stage"] or "Refresh failed"
            if "TokenExpiredError" in (_onboard_refresh["stage"] or ""):
                _onboard_refresh["error"] = "Token expired or invalid — go back and update your API token."
        else:
            _log.info("=== onboard refresh complete ===")
            _onboard_refresh["done"] = True
    except Exception as e:
        _log.exception("onboard refresh failed")
        _onboard_refresh["error"] = str(e)[:200]
    finally:
        try:
            _invalidate_league(slug, app=app)
        except Exception:
            _log.warning("cache invalidation failed for %s", slug, exc_info=True)
        finally:
            _onboard_refresh["running"] = False


@settings_bp.route("/onboard/start-refresh", methods=["POST"])
def onboard_start_refresh():
    data = request.get_json(silent=True) or {}
    slug = data.get("slug", "")
    if _onboard_refresh["running"]:
        return jsonify({"status": "already_running"})
    league_dir = get_data_dir() / slug
    config_dir = league_dir / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("history", "reports", "tmp"):
        (league_dir / sub).mkdir(exist_ok=True)
    settings_path = config_dir / "league_settings.json"
    if not settings_path.exists():
        settings_path.write_text(json.dumps({
            "league": slug.upper(),
            "statsplus_slug": slug,
            "year": 2033,
            "default_team_id": 1,
            "divisions": {},
            "team_abbr": {},
            "team_names": {},
            "pos_map": {"1": "P", "2": "C", "3": "1B", "4": "2B", "5": "3B", "6": "SS", "7": "LF", "8": "CF", "9": "RF", "10": "DH"},
            "level_map": {"1": "MLB", "2": "AAA", "3": "AA", "4": "A", "5": "A-Short", "6": "Rookie", "7": "Indy", "8": "Intl"},
            "role_map": {"0": "position_player", "11": "starter", "12": "reliever", "13": "closer"},
            "minimum_salary": DEFAULT_MINIMUM_SALARY,
            "pyth_exp": 1.83,
            "wild_cards_per_league": 3,
        }, indent=2) + "\n")
    state_path = config_dir / "state.json"
    if not state_path.exists():
        state_path.write_text(json.dumps({"game_date": "", "year": 2033, "my_team_id": 1}, indent=2) + "\n")
    app_cfg_path = get_app_config_path()
    app_cfg = json.loads(app_cfg_path.read_text()) if app_cfg_path.exists() else {}
    app_cfg["active_league"] = slug
    app_cfg_path.parent.mkdir(parents=True, exist_ok=True)
    app_cfg_path.write_text(json.dumps(app_cfg, indent=2) + "\n")
    bootstrap_token = get_statsplus_token(league_dir)
    if bootstrap_token:
        set_statsplus_token(bootstrap_token, league_dir)
    _invalidate_global()
    _invalidate_league(slug)

    app = current_app._get_current_object()
    _onboard_refresh.update(running=True, stage="Starting...", error="", done=False, slug=slug)
    ratings_poll_url = data.get("ratings_poll_url", "")
    threading.Thread(target=_run_onboard_refresh, args=(slug, ratings_poll_url), kwargs={"app": app}, daemon=True).start()
    return jsonify({"status": "started"})


@settings_bp.route("/onboard/refresh-status")
def onboard_refresh_status():
    return jsonify({
        "running": _onboard_refresh["running"],
        "stage": _onboard_refresh["stage"],
        "error": _onboard_refresh["error"],
        "done": _onboard_refresh["done"],
    })


@settings_bp.route("/onboard/step3", methods=["GET", "POST"])
def onboard_step3():
    slug = request.args.get("slug", "") or request.form.get("slug", "")
    slug = slug.strip()
    league_dir = get_data_dir() / slug

    if request.method == "GET":
        settings_path = league_dir / "config" / "league_settings.json"
        s = json.loads(settings_path.read_text()) if settings_path.exists() else {}
        from statsplusplus.client import statsplus as client
        # Re-read token from disk: the onboarding refresh subprocess may have
        # rotated a >=7-day-old token via POST /tokenrefresh/, invalidating the
        # token cached in this process during Step 1.
        sp_slug = s.get("statsplus_slug") or slug
        sp_token = get_statsplus_token(league_dir)
        with _client_lock():
            if sp_slug and sp_token:
                client.configure(sp_slug, sp_token)
            raw_teams = client.get_teams()
        api_teams = {t["ID"]: f"{t['Name']} {t['Nickname']}" for t in raw_teams
                     if t.get("Nickname")}
        from statsplusplus.data import db as _db
        conn = _db.get_connection(league_dir)
        try:
            mlb_ids = conn.execute('''
                SELECT DISTINCT p.team_id
                FROM players p WHERE p.level = '1'
            ''').fetchall()
            max_rating = conn.execute(
                "SELECT MAX(MAX(ovr, pot)) FROM latest_ratings"
            ).fetchone()
        finally:
            conn.close()
        teams = sorted(
            [(r[0], api_teams.get(r[0], f"Team {r[0]}")) for r in mlb_ids if r[0] in api_teams],
            key=lambda x: x[1])
        max_val = max_rating[0] if max_rating and max_rating[0] else 0
        if max_val > 80:
            detected_scale = "1-100"
        elif max_val <= 20:
            detected_scale = "1-20"
        else:
            detected_scale = "20-80"
        leagues = s.get("leagues", [])
        all_mlb_teams = {int(k): v for k, v in s.get("team_abbr", {}).items()}
        team_names_map = {int(k): v for k, v in s.get("team_names", {}).items()}
        return render_template("onboard.html", step=3, slug=slug, teams=teams,
                               league_name=slug.upper(), leagues=leagues,
                               all_mlb_teams=all_mlb_teams,
                               team_names_map=team_names_map,
                               min_salary=s.get("minimum_salary"),
                               detected_scale=detected_scale)

    # POST — save configuration
    league_name = request.form.get("league_name", slug.upper())
    team_id = int(request.form.get("team_id", 1))
    settings_path = league_dir / "config" / "league_settings.json"
    s = json.loads(settings_path.read_text())
    s["league"] = league_name
    sp_slug = request.form.get("statsplus_slug", "").strip()
    if sp_slug:
        s["statsplus_slug"] = sp_slug
    wc = request.form.get("wild_cards_per_league", "")
    if wc.isdigit():
        s["wild_cards_per_league"] = int(wc)
    dh = request.form.get("dh_rule", "")
    if dh in ("No DH", "Universal DH", "AL Only DH"):
        s["dh_rule"] = dh
    rs = request.form.get("ratings_scale", "")
    if rs in ("1-100", "20-80"):
        s["ratings_scale"] = rs
    ms = request.form.get("minimum_salary", "")
    if ms.isdigit():
        s["minimum_salary"] = int(ms)
    settings_path.write_text(json.dumps(s, indent=2) + "\n")
    state_path = league_dir / "config" / "state.json"
    st = json.loads(state_path.read_text())
    st["my_team_id"] = team_id
    state_path.write_text(json.dumps(st, indent=2) + "\n")
    try:
        script = Path(__file__).parent.parent / "src" / "statsplusplus" / "data" / "fv_calc.py"
        subprocess.run([sys.executable, str(script)],
                       capture_output=True, text=True, timeout=120)
    except Exception:
        pass
    _invalidate_league(slug)
    return render_template("onboard.html", step=4, league_name=league_name)
