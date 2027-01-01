"""API routes — AJAX endpoints, CSV export, refresh trigger.

Blueprint: api_bp
Prefix: none (routes are /api/*, /refresh, /refresh/status)
"""

from contextlib import nullcontext
import hashlib
import os
import subprocess
import sys
import threading
from pathlib import Path

from flask import Blueprint, Response, current_app, g, has_app_context, jsonify, render_template, request, session

from statsplusplus.config.league_context import (
    get_app_config_path,
    get_data_dir,
    get_statsplus_token,
    set_statsplus_token,
)
from statsplusplus.utils.logging import get_logger
from statsplusplus.web.cache import get_league_cache

api_bp = Blueprint("api", __name__)
log = get_logger("web.api")

_refresh_lock = threading.Lock()
_refresh_status = {"running": False, "result": None, "message": "", "up_to_date": False}
_GAME_DATE_OK_TTL = 60.0
_GAME_DATE_ERR_TTL = 15.0


def _active_slug(cfg=None) -> str:
    return str(g.league_slug) if has_app_context() and getattr(g, "league_slug", None) else Path((cfg or _get_cfg()).league_dir).name


def _invalidate_league(slug: str | None = None, *, app=None) -> None:
    cache = get_league_cache(app)
    target = slug if slug is not None else (_active_slug() if cache is not None else "")
    if cache is not None and target:
        cache.invalidate_league(target)


def _client_lock():
    cache = get_league_cache()
    return cache.game_date_lock if cache is not None else nullcontext()


def _get_cfg():
    """Get config from request context or fallback."""
    if hasattr(g, "league_config"):
        return g.league_config
    from statsplusplus.config.league_config import LeagueConfig; config = LeagueConfig()
    return config


# ── Update check + What's New ──


@api_bp.route("/api/update-check")
def api_update_check():
    """Report whether a newer release is available (cached ~6h).

    ``?force=1`` bypasses the cache. League-agnostic — safe before onboarding.
    """
    from statsplusplus import updates
    force = request.args.get("force") in ("1", "true", "yes")
    try:
        return jsonify(updates.check_for_update(force=force))
    except Exception as e:
        log.error("update-check failed: %s", e)
        # Degrade gracefully — the nav treats a failed check as "unknown".
        from statsplusplus.version import current_version
        return jsonify({"current": current_version(), "latest": None,
                        "update_available": False, "checked_at": None,
                        "release_url": "https://github.com/tfalsone/statsplusplus/releases/latest"})


@api_bp.route("/api/whats-new")
def api_whats_new():
    """Return curated highlights for versions newer than the user's last-seen
    version (for the post-upgrade popup). Shows nothing on a fresh install."""
    from statsplusplus import updates
    try:
        return jsonify(updates.whats_new_unseen())
    except Exception as e:
        log.error("whats-new failed: %s", e)
        from statsplusplus.version import current_version
        return jsonify({"show": False, "current": current_version(), "entries": []})


@api_bp.route("/api/whats-new/dismiss", methods=["POST"])
def api_whats_new_dismiss():
    """Mark the current version's What's New as seen so the popup stops showing."""
    from statsplusplus import updates
    try:
        updates.mark_seen()
        return jsonify({"ok": True})
    except Exception as e:
        log.error("whats-new dismiss failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


def _log_path():
    """Resolve the app log file path (data/logs/statspp.log)."""
    return get_data_dir() / "logs" / "statspp.log"


@api_bp.route("/api/log")
def api_log():
    """Return the app log for bug reports.

    Default: a JSON payload with the recent tail (for a copy-to-clipboard button)
    and the file path. ``?download=1`` serves the full file as a download.
    ``?lines=N`` controls the tail length (default 400, capped at 5000).
    """
    from flask import send_file
    path = _log_path()
    if request.args.get("download") in ("1", "true", "yes"):
        if not path.exists():
            return jsonify({"ok": False, "error": "No log file yet."}), 404
        return send_file(str(path), as_attachment=True, download_name="statspp.log",
                         mimetype="text/plain")
    lines = request.args.get("lines", default=400, type=int) or 400
    lines = max(1, min(lines, 5000))
    if not path.exists():
        return jsonify({"ok": True, "exists": False, "path": str(path),
                        "tail": "", "truncated": False})
    try:
        # Read the tail without loading a huge file fully into memory.
        all_lines = path.read_text(errors="replace").splitlines()
        tail_lines = all_lines[-lines:]
        truncated = len(all_lines) > len(tail_lines)
        return jsonify({"ok": True, "exists": True, "path": str(path),
                        "tail": "\n".join(tail_lines), "truncated": truncated,
                        "total_lines": len(all_lines)})
    except OSError as e:
        return jsonify({"ok": False, "error": str(e)}), 500


# ── Simple data endpoints ──


@api_bp.route("/api/toggle-offseason", methods=["POST"])
def toggle_offseason():
    """Flip the manual Offseason-mode flag for the active league.

    Stored in the league's state.json (writable, league-scoped). Phase A uses a
    manual toggle; auto-detection is future work.
    """
    import json
    cfg = _get_cfg()
    state_path = Path(cfg.league_dir) / "config" / "state.json"
    try:
        state = json.loads(state_path.read_text()) if state_path.exists() else {}
        new_val = not bool(state.get("offseason_mode", False))
        state["offseason_mode"] = new_val
        state_path.write_text(json.dumps(state, indent=2) + "\n")
        _invalidate_league()
        return jsonify({"ok": True, "offseason_mode": new_val})
    except Exception as e:
        log.error("toggle-offseason failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


# Offseason phases (chronological) — drives which panels the /offseason page
# surfaces. Manual selection for now (auto-detection is future work).
OFFSEASON_PHASES = ["season_review", "arbitration", "options", "free_agency",
                    "rule5", "spring"]


@api_bp.route("/api/set-offseason-phase", methods=["POST"])
def set_offseason_phase():
    """Set the manually-selected offseason sub-phase for the active league.

    An empty/absent phase means "show all panels" (no phase focus).
    """
    import json
    data = request.get_json(silent=True) or {}
    phase = (data.get("phase") or "").strip().lower()
    if phase and phase not in OFFSEASON_PHASES:
        return jsonify({"ok": False, "error": "unknown phase"}), 400
    cfg = _get_cfg()
    state_path = Path(cfg.league_dir) / "config" / "state.json"
    try:
        state = json.loads(state_path.read_text()) if state_path.exists() else {}
        state["offseason_phase"] = phase  # "" clears the focus
        state_path.write_text(json.dumps(state, indent=2) + "\n")
        _invalidate_league()
        return jsonify({"ok": True, "phase": phase})
    except Exception as e:
        log.error("set-offseason-phase failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


@api_bp.route("/api/offseason/phase/<phase>")
def api_offseason_phase(phase):
    """Return rendered HTML fragment for a non-spring offseason phase.

    Maps ``"all"`` to ``""`` and computes only the loaders required for that
    phase. Cached in ``LeagueCache`` keyed by ``("offseason_phase", tid, phase)``
    (all server-side writers — ``/api/finance-settings``, ``/api/set-offseason-phase``,
    ``/refresh``, ``/settings`` — call ``_invalidate_league()``; the FA targets
    cart lives client-side in ``localStorage``).
    """
    norm = (phase or "").strip().lower()
    if norm not in OFFSEASON_PHASES and norm != "all":
        return jsonify({"error": "unknown phase"}), 400
    if norm == "spring":
        return jsonify({"error": "spring requires full page load"}), 400

    import queries
    from statsplusplus.web.routes.pages import load_offseason_panels

    panel_phase = "" if norm == "all" else norm
    tid = queries.get_my_team_id()

    def _build() -> str:
        ctx = load_offseason_panels(tid, panel_phase)
        current_app.update_template_context(ctx)
        tpl = current_app.jinja_env.get_template("offseason.html")
        return "".join(tpl.blocks["offseason_phase_body"](tpl.new_context(ctx)))

    cache = get_league_cache()
    league_dir = getattr(g, "league_dir", None)
    if cache is not None and league_dir is not None:
        slug = getattr(g, "league_slug", "") or Path(league_dir).name
        sig = cache.league_signature(slug, Path(league_dir))
        html = cache.get_or_set_league(
            slug, sig, ("offseason_phase", tid, panel_phase), _build, copy_value=False
        )
    else:
        html = _build()
    return Response(html, status=200, mimetype="text/html")


# ── Spring Training — Opening Day plan persistence ──


def _resolve_team_id(data):
    """Team id from the request body, defaulting to my-team."""
    tid = data.get("team_id")
    if tid is not None:
        try:
            return int(tid)
        except (TypeError, ValueError):
            return None
    import queries
    return queries.get_my_team_id()


@api_bp.route("/api/spring-plan", methods=["GET"])
def api_spring_plan_get():
    """Load a team's saved Opening Day plan + re-project it against current data.

    Query param `team_id` (defaults to my-team). Returns the saved config
    reconciled to the current pool, plus the full projection for that config so
    the page can render the plan directly. 404-style {ok, plan:null} when none.
    """
    import offseason_queries as osq
    import queries
    try:
        tid = request.args.get("team_id")
        team_id = int(tid) if tid is not None else queries.get_my_team_id()
        plan = osq.load_spring_plan(team_id)
        if plan is None:
            return jsonify({"ok": True, "plan": None})
        proj = osq.get_spring_projection(team_id, plan["config"],
                                         plan["out_of_options"])
        return jsonify({"ok": True, "plan": plan, "projection": proj})
    except Exception as e:
        log.error("spring-plan GET failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


@api_bp.route("/api/spring-plan", methods=["POST"])
def api_spring_plan_save():
    """Save a team's Opening Day plan.

    Body: {team_id?, config:{lineup,bench,rotation,bullpen}, out_of_options:[]}.
    """
    import offseason_queries as osq
    data = request.get_json(silent=True) or {}
    team_id = _resolve_team_id(data)
    config = data.get("config")
    if team_id is None or not isinstance(config, dict):
        return jsonify({"ok": False, "error": "team_id and config required"}), 400
    try:
        rec = osq.save_spring_plan(team_id, config, data.get("out_of_options"))
        _invalidate_league()
        return jsonify({"ok": True, "saved": rec})
    except Exception as e:
        log.error("spring-plan POST failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


@api_bp.route("/api/spring-project", methods=["POST"])
def api_spring_project():
    """Re-project an edited Opening Day config and return the cascade + delta.

    The live-edit endpoint: the UI POSTs the current (edited) config after each
    change and gets back the projection plus the delta vs a baseline — the
    precise decision signal the page foregrounds.

    Body:
        {team_id?,
         config: {lineup, bench, rotation, bullpen},   # required — the edit
         baseline?: {...},        # diff against this; omitted = auto recommend
         out_of_options?: [pid],
         baseline_out_of_options?: [pid]}
    """
    import offseason_queries as osq
    data = request.get_json(silent=True) or {}
    team_id = _resolve_team_id(data)
    config = data.get("config")
    if team_id is None or not isinstance(config, dict):
        return jsonify({"ok": False, "error": "team_id and config required"}), 400
    try:
        res = osq.spring_projection_delta(
            team_id, config,
            baseline=data.get("baseline"),
            out_of_options=data.get("out_of_options"),
            baseline_out_of_options=data.get("baseline_out_of_options"))
        return jsonify({"ok": True, **res})
    except Exception as e:
        log.error("spring-project failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


@api_bp.route("/api/spring-plan", methods=["DELETE"])
def api_spring_plan_delete():
    """Delete a team's saved plan (revert to the auto recommendation)."""
    import offseason_queries as osq
    data = request.get_json(silent=True) or {}
    team_id = _resolve_team_id(data)
    if team_id is None:
        return jsonify({"ok": False, "error": "team_id required"}), 400
    try:
        existed = osq.delete_spring_plan(team_id)
        _invalidate_league()
        return jsonify({"ok": True, "deleted": existed})
    except Exception as e:
        log.error("spring-plan DELETE failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


def finance_payload(team_id):
    """The finance panel's data: saved manual FA/extension budgets (authoritative
    when set) plus auto-seeded FA budget room from `/finances` (`team_finances`)
    when no manual override has been saved (#52).
    """
    import team_queries
    from statsplusplus.config import finance_settings as fin

    settings = fin.load_settings(_get_cfg().league_dir)
    fin_row = None
    auto_seeded = False
    try:
        fin_row = team_queries.get_team_finances(team_id)
    except Exception:
        fin_row = None
    if settings.get("fa_budget") is None and fin_row is not None:
        budget = fin_row.get("budget")
        payroll = fin_row.get("payroll")
        if budget is not None and payroll is not None:
            settings = dict(settings)
            settings["fa_budget"] = max(0.0, float(budget) - float(payroll))
            auto_seeded = True
    return {
        "settings": settings,
        "available": fin.available_for_fa(settings),
        "finances": fin_row,
        "auto_seeded": auto_seeded,
    }


@api_bp.route("/api/finance-settings", methods=["GET"])
def api_finance_settings_get():
    """Return finance settings + derived available for the active league."""
    try:
        import queries
        return jsonify({"ok": True, **finance_payload(queries.get_my_team_id())})
    except Exception as e:
        log.error("finance-settings GET failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


@api_bp.route("/api/finance-settings", methods=["POST"])
def api_finance_settings_post():
    """Save finance settings for the active league and return the recomputed
    figures (so the client can render the new available-to-spend without a
    second request)."""
    data = request.get_json(silent=True) or {}
    settings = data.get("settings")
    if settings is None:
        return jsonify({"ok": False, "error": "Missing 'settings' in request body"}), 400
    try:
        import queries
        from statsplusplus.config import finance_settings as fin
        fin.save_settings(_get_cfg().league_dir, settings)
        _invalidate_league()
        return jsonify({"ok": True, **finance_payload(queries.get_my_team_id())})
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:
        log.error("finance-settings POST failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


@api_bp.route("/api/prospect/<int:pid>")
def api_prospect(pid):
    import queries
    data = queries.get_prospect_summary(pid)
    if not data:
        return jsonify({"error": "not found"}), 404
    return jsonify(data)


@api_bp.route("/api/player-popup/<int:pid>")
def api_player_popup(pid):
    from player_queries import get_player_popup
    data = get_player_popup(pid)
    if not data:
        return jsonify({"error": "not found"}), 404
    return jsonify(data)


@api_bp.route("/api/player-search")
def api_player_search():
    import queries
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify([])
    return jsonify(queries.search_players(q))


@api_bp.route("/api/player-card/<int:pid>")
def api_player_card(pid):
    import queries
    data = queries.get_player_card(pid)
    if not data:
        return jsonify({"error": "not found"}), 404
    return jsonify(data)


@api_bp.route("/api/waiver-wire")
def api_waiver_wire():
    from queries import get_waiver_wire
    return jsonify({"players": get_waiver_wire()})


@api_bp.route("/api/league/rankings")
def api_league_rankings():
    """Return rendered Positional Rankings HTML partial and group count (cached)."""
    import queries
    from statsplusplus.web.cache import get_league_cache

    def _build() -> tuple[str, int]:
        pos_rankings = queries.get_positional_rankings()
        html = render_template(
            "_league_rankings.html",
            pos_rankings=pos_rankings,
            my_abbr=queries.get_my_team_abbr(),
        )
        return (html, len(pos_rankings))

    cache = get_league_cache()
    league_dir = getattr(g, "league_dir", None)
    if cache is not None and league_dir is not None:
        slug = getattr(g, "league_slug", "") or Path(league_dir).name
        sig = cache.league_signature(slug, Path(league_dir))
        html, group_count = cache.get_or_set_league(
            slug, sig, "league_rankings", _build, copy_value=False
        )
    else:
        html, group_count = _build()
    return jsonify({"html": html, "group_count": group_count})


@api_bp.route("/api/league/prospects")
def api_league_prospects():
    """Return Top 100 and all FV>=40 prospects plus season year (cached)."""
    import queries

    def _build() -> dict:
        return {"top100": queries.get_top_prospects(100), "all_prospects": queries.get_all_prospects(), "year": _get_cfg().year}

    cache, league_dir = get_league_cache(), getattr(g, "league_dir", None)
    if cache is not None and league_dir is not None:
        slug = getattr(g, "league_slug", "") or Path(league_dir).name
        sig = cache.league_signature(slug, Path(league_dir))
        payload = cache.get_or_set_league(slug, sig, "league_prospects", _build, copy_value=True)
    else:
        payload = _build()
    return jsonify(payload)


@api_bp.route("/api/league/scatter")
def api_league_scatter():
    """Return league-wide hitter/pitcher scatter plot data (cached)."""
    import queries

    def _build() -> dict:
        return queries.get_scatter_data()

    cache, league_dir = get_league_cache(), getattr(g, "league_dir", None)
    if cache is not None and league_dir is not None:
        slug = getattr(g, "league_slug", "") or Path(league_dir).name
        sig = cache.league_signature(slug, Path(league_dir))
        payload = cache.get_or_set_league(slug, sig, "league_scatter", _build, copy_value=True)
    else:
        payload = _build()
    return jsonify(payload)


@api_bp.route("/api/league/draft")
def api_league_draft():
    """Return live draft pool, org depth, and team count (uncached; lock-serialized)."""
    import queries

    with _client_lock():
        draft_pool = queries.get_draft_pool()
    draft_depth = queries.get_draft_org_depth(queries.get_my_team_id()) if draft_pool else {}
    return jsonify({
        "draft_pool": draft_pool,
        "draft_depth": draft_depth,
        "num_teams": len(_get_cfg().mlb_team_ids),
    })


@api_bp.route("/api/org-players/<int:team_id>")
def api_org_players(team_id):
    import trade_queries
    return jsonify(trade_queries.get_org_players(team_id))


@api_bp.route("/api/trade-value", methods=["POST"])
def api_trade_value():
    import trade_queries
    data = request.get_json(silent=True) or {}
    pid = data.get("player_id")
    if not pid:
        return jsonify({"error": "player_id required"}), 400
    result = trade_queries.get_trade_value(pid, data.get("retention_pct", 0.0))
    if not result:
        return jsonify({"error": "player not found"}), 404
    return jsonify(result)


@api_bp.route("/api/save-structure", methods=["POST"])
def api_save_structure():
    import json
    cfg = _get_cfg()
    data = request.get_json(silent=True)
    if not data or "leagues" not in data:
        return jsonify({"ok": False, "error": "Missing leagues data"}), 400
    leagues = data["leagues"]
    if not isinstance(leagues, list):
        return jsonify({"ok": False, "error": "leagues must be an array"}), 400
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
    return jsonify({"ok": True})


@api_bp.route("/api/wipe-league", methods=["POST"])
def api_wipe_league():
    import json
    import shutil

    data = request.get_json(silent=True) or {}
    slug = data.get("slug")
    data_dir = get_data_dir()
    app_cfg_path = get_app_config_path()

    existing = (
        [d.name for d in sorted(data_dir.iterdir())
         if d.is_dir() and (d / "config" / "league_settings.json").exists()]
        if data_dir.is_dir() else []
    )

    targets = [slug] if slug else list(existing)
    if slug and slug not in existing:
        return jsonify({"ok": False, "error": "League not found"}), 404

    for s in targets:
        shutil.rmtree(data_dir / s, ignore_errors=True)

    remaining = (
        [d.name for d in sorted(data_dir.iterdir())
         if d.is_dir() and (d / "config" / "league_settings.json").exists()]
        if data_dir.is_dir() else []
    )

    app_cfg = json.loads(app_cfg_path.read_text()) if app_cfg_path.exists() else {}
    if remaining:
        app_cfg["active_league"] = remaining[0]
        redirect_to = "/"
    else:
        app_cfg.pop("active_league", None)
        redirect_to = "/onboard"
    app_cfg_path.parent.mkdir(parents=True, exist_ok=True)
    app_cfg_path.write_text(json.dumps(app_cfg, indent=2) + "\n")

    # Clear session if it pointed to a deleted league
    if session.get("active_league") in targets:
        session.pop("active_league", None)
    if (cache := get_league_cache()) is not None:
        for s in targets:
            cache.invalidate_league(s)
        cache.invalidate_global()

    return jsonify({"ok": True, "redirect": redirect_to})


@api_bp.route("/api/open-file-location", methods=["POST"])
def api_open_file_location():
    import platform
    import shutil

    data = request.get_json(silent=True) or {}
    path = data.get("path", "")
    if not path:
        return jsonify({"ok": False, "error": "No path"}), 400
    folder = str(Path(path).parent)
    try:
        system = platform.system()
        if system == "Linux":
            for cmd in ["xdg-open", "nautilus", "dolphin", "thunar", "nemo", "pcmanfm"]:
                if shutil.which(cmd):
                    subprocess.Popen([cmd, folder])
                    return jsonify({"ok": True})
            return jsonify({"ok": False, "error": f"No file manager found. File is at: {folder}"}), 500
        elif system == "Darwin":
            subprocess.Popen(["open", folder])
        elif system == "Windows":
            subprocess.Popen(["explorer", folder])
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


# ── Draft detail ──


@api_bp.route("/api/draft-detail/<int:pid>")
def api_draft_detail(pid):
    """Compact grid data for draft prospect detail panel."""
    from web_league_context import get_db
    from statsplusplus.config.ratings import norm as _pnorm_raw
    _scale = _get_cfg().ratings_scale
    n = lambda v: _pnorm_raw(v, _scale) if v else None

    conn = get_db()
    p = conn.execute("SELECT name, age, pos, role, level FROM players WHERE player_id=?", (pid,)).fetchone()
    if not p:
        return jsonify({"error": "not found"}), 404

    r = conn.execute("SELECT * FROM latest_ratings WHERE player_id=?", (pid,)).fetchone()
    if not r:
        return jsonify({"error": "no ratings"}), 404
    r = dict(zip([d[0] for d in conn.execute("SELECT * FROM latest_ratings LIMIT 0").description], r))

    is_pitcher = p["role"] in (11, 12, 13)
    pos_str = {11: "SP", 12: "RP", 13: "CL"}.get(p["role"]) or {
        1: 'P', 2: 'C', 3: '1B', 4: '2B', 5: '3B', 6: 'SS', 7: 'LF', 8: 'CF', 9: 'RF'
    }.get(p["pos"], "?")

    from statsplusplus.evaluation.service import player_inputs as load_player_inputs
    _cfg = _get_cfg()  # session/request league — not a fresh global LeagueConfig
    # Same inputs loader as the batch, so the bucket matches the stored evaluation
    # (pitchers: pitcher_role; the raw latest_ratings columns are lowercase and assign_bucket ignores them).
    _inp = load_player_inputs(conn, {str(k): v for k, v in _cfg.role_map.items()}, [pid],
                              ratings_scale=_cfg.ratings_scale)
    bucket = _inp[0].bucket if _inp else ("SP" if is_pitcher else "COF")
    if bucket in ("SP", "RP"):
        is_pitcher = True
        pos_str = bucket
    else:
        is_pitcher = False
        if pos_str == "P":
            pos_str = {2: 'C', 3: '1B', 4: '2B', 5: '3B', 6: 'SS', 7: 'LF', 8: 'CF', 9: 'RF'}.get(p["pos"], bucket)

    from statsplusplus.utils.formatting import height_str as _ht
    out = {
        "pid": pid, "name": p["name"], "age": p["age"], "pos": pos_str,
        "ovr": n(r["ovr"]) or r.get("composite_score") or 0,
        "pot": n(r["pot"]) or r.get("true_ceiling") or r.get("ceiling_score") or 0,
        "composite_score": r.get("composite_score"),
        "true_ceiling": r.get("true_ceiling") or r.get("ceiling_score"),
        "height": _ht(r["height"]) if r["height"] else None,
        "bats": r["bats"], "throws": r["throws"],
        "acc": r["acc"], "inj": r["prone"],
        "we": r["wrk_ethic"], "int": r["int_"],
        "lead": r["lead"], "loy": r["loy"], "greed": r["greed"],
        "is_pitcher": is_pitcher,
    }

    if is_pitcher:
        t_l, t_p, t_c = ["Stuff", "Mov"], [n(r.get("pot_stf")), n(r.get("pot_mov"))], [n(r.get("stf")), n(r.get("mov"))]
        if r.get("hra") or r.get("pot_hra"):
            t_l.append("HRA"); t_p.append(n(r.get("pot_hra"))); t_c.append(n(r.get("hra")))
        if r.get("pbabip") or r.get("pot_pbabip"):
            t_l.append("BA"); t_p.append(n(r.get("pot_pbabip"))); t_c.append(n(r.get("pbabip")))
        t_l.append("Ctrl"); t_p.append(n(r.get("pot_ctrl"))); t_c.append(n(r.get("ctrl")))
        out["tools"] = {"labels": t_l, "pot": t_p, "cur": t_c}
        pitches = []
        for fld, nm in [("fst", "FB"), ("snk", "SI"), ("crv", "CB"), ("sld", "SL"), ("chg", "CH"),
                        ("splt", "SPL"), ("cutt", "CUT"), ("cir_chg", "CC"), ("scr", "SCR"),
                        ("frk", "FRK"), ("kncrv", "KC"), ("knbl", "KN")]:
            cur = r.get(fld) or 0
            pot = r.get("pot_" + fld) or 0
            if cur >= 20 or pot >= 20:
                pitches.append({"name": nm, "cur": n(cur), "pot": n(pot)})
        pitches.sort(key=lambda x: x["pot"] or 0, reverse=True)
        out["pitches"] = pitches
        out["misc"] = {"vel": r.get("vel"), "stm": n(r.get("stm")), "hold": n(r.get("hold"))}
    else:
        t_l, t_p, t_c = ["Con"], [n(r.get("pot_cntct"))], [n(r.get("cntct"))]
        if r.get("babip") or r.get("pot_babip"):
            t_l.append("BA"); t_p.append(n(r.get("pot_babip"))); t_c.append(n(r.get("babip")))
        if r.get("ks") or r.get("pot_ks"):
            t_l.append("Ks"); t_p.append(n(r.get("pot_ks"))); t_c.append(n(r.get("ks")))
        t_l += ["Gap", "Pow", "Eye"]
        t_p += [n(r.get("pot_gap")), n(r.get("pot_pow")), n(r.get("pot_eye"))]
        t_c += [n(r.get("gap")), n(r.get("pow")), n(r.get("eye"))]
        out["tools"] = {"labels": t_l, "pot": t_p, "cur": t_c}
        out["running"] = {
            "labels": ["Spd", "Stl", "Run", "Sac", "Bunt"],
            "vals": [n(r.get("speed")), n(r.get("steal")), n(r.get("run")), n(r.get("sac_bunt")), n(r.get("bunt_hit"))],
        }
        out["fielding"] = {
            "cols": ["C", "IF", "OF"],
            "range": [None, n(r.get("ifr")), n(r.get("ofr"))],
            "error": [None, n(r.get("ife")), n(r.get("ofe"))],
            "arm": [n(r.get("c_arm")), n(r.get("ifa")), n(r.get("ofa"))],
            "tdp": n(r.get("tdp")),
            "c_blk": n(r.get("c_blk")),
            "c_frm": n(r.get("c_frm")),
        }
        pos_grades = {}
        for col, label in [("c", "C"), ("first_b", "1B"), ("second_b", "2B"), ("third_b", "3B"),
                           ("ss", "SS"), ("lf", "LF"), ("cf", "CF"), ("rf", "RF")]:
            cur = n(r.get(col) or 0)
            pot = n(r.get("pot_" + col) or 0)
            if (cur and cur > 20) or (pot and pot > 20) or label == pos_str:
                pos_grades[label] = [cur or 20, pot or 20]
        out["positions"] = pos_grades

    return jsonify(out)


# ── Percentiles ──


@api_bp.route("/api/player-percentiles/<int:pid>")
def api_player_percentiles(pid):
    """Return percentile rankings for a specific year and optionally a specific level."""
    from percentiles import get_hitter_percentiles, get_pitcher_percentiles, get_fielding_percentiles, available_pctile_years
    from web_league_context import get_db
    year = request.args.get("year", type=int)
    split_id = request.args.get("split", 1, type=int)
    stat_type = request.args.get("type", "main")
    level = request.args.get("level", type=int)
    if year is None:
        return jsonify({"error": "year required"}), 400
    if year == 0:
        _is_pit = False
        conn = get_db()
        _role_check = conn.execute("SELECT role FROM players WHERE player_id=?", (pid,)).fetchone()
        if _role_check:
            _is_pit = _role_check[0] in (11, 12, 13)
        _yrs = available_pctile_years(pid, is_pitcher=_is_pit, level=level)
        year = _yrs[0] if _yrs else None
        if not year:
            return jsonify({"error": "no data for level"}), 404
    conn = get_db()
    role = conn.execute("SELECT role FROM players WHERE player_id=?", (pid,)).fetchone()
    if not role:
        return jsonify({"error": "not found"}), 404

    if stat_type == "fielding":
        data = get_fielding_percentiles(pid, year=year)
        if not data:
            return jsonify({"error": "no data for year"}), 404
        return jsonify({"year": year, "positions": data})

    is_pitcher = role[0] in (11, 12, 13)
    if is_pitcher:
        data = get_pitcher_percentiles(pid, split_id=split_id, year=year, level=level)
    else:
        data = get_hitter_percentiles(pid, split_id=split_id, year=year, level=level)
    if not data:
        return jsonify({"error": "no data for year"}), 404
    years = available_pctile_years(pid, is_pitcher=is_pitcher, level=level)
    return jsonify({"year": year, "stats": data, "level": level, "available_years": years})


def _history_to_all_levels(hist):
    """Project MLB split percentile history into the all-levels table row shape."""
    if not hist:
        return None
    rows = [
        {"year": yr, "level": 1, "level_label": "MLB", "sample": hist["sample_sizes"].get(yr, 0),
         "stats": {s["label"]: s["values"][yr] for s in hist["stats"] if yr in s["values"]}}
        for yr in sorted(hist["years"])
    ]
    rows = [r for r in rows if r["stats"]]
    if not rows:
        return None
    return {
        "rows": rows,
        "stat_labels": [{"label": s["label"], "fmt": s["fmt"]} for s in hist["stats"]],
        "sample_label": hist["sample_label"],
    }


@api_bp.route("/api/player-percentile-history/<int:pid>")
def api_player_percentile_history(pid):
    """Return percentile history JSON (default) or rendered Advanced-tab HTML partial (cached)."""
    from percentiles import get_fielding_percentile_history, get_percentile_history, get_percentile_history_all_levels
    from web_league_context import get_db

    fmt = request.args.get("format", "json")
    if fmt not in ("json", "html"):
        return jsonify({"error": "invalid format"}), 400
    raw_split = request.args.get("split")
    if raw_split is None:
        split_id = 1
    elif raw_split in ("1", "2", "3"):
        split_id = int(raw_split)
    else:
        return jsonify({"error": "invalid split"}), 400
    role = get_db().execute("SELECT role FROM players WHERE player_id=?", (pid,)).fetchone()
    if not role:
        return jsonify({"error": "not found"}), 404
    is_pitcher = role[0] in (11, 12, 13)

    def _build():
        if fmt == "html":
            pctile_history = get_percentile_history(pid, is_pitcher=is_pitcher, split_id=split_id)
            pctile_history_all = (
                get_percentile_history_all_levels(pid, is_pitcher=is_pitcher)
                if split_id == 1 else _history_to_all_levels(pctile_history)
            )
            return render_template(
                "_player_advanced.html",
                player_id=pid, is_pitcher=is_pitcher, split_id=split_id,
                pctile_history=pctile_history, pctile_history_all=pctile_history_all,
                fld_pctile_history=get_fielding_percentile_history(pid),
            )
        return get_percentile_history(pid, is_pitcher=is_pitcher, split_id=split_id)

    cache, league_dir = get_league_cache(), getattr(g, "league_dir", None)
    if cache is not None and league_dir is not None:
        slug = getattr(g, "league_slug", "") or Path(league_dir).name
        sig = cache.league_signature(slug, Path(league_dir))
        result = cache.get_or_set_league(
            slug, sig, ("player_pctile_history", pid, split_id, fmt),
            _build, copy_value=(fmt == "json"),
        )
    else:
        result = _build()
    if fmt == "html":
        return result, 200, {"Content-Type": "text/html; charset=utf-8"}
    if not result:
        return jsonify({"error": "no data"}), 404
    return jsonify(result)


# ── Recent form (player page panel) ──


@api_bp.route("/api/player/<int:pid>/recent-form")
def api_player_recent_form(pid):
    """The Recent form panel's data for one player: ?window=25|50|100|200&stat=woba|xwoba|k_pct|bb_pct|ops."""
    from statsplusplus.data import recent_form
    from statsplusplus.web.context import get_cfg
    from web_league_context import get_db
    raw = request.args.get("window")
    try:
        window = None if raw is None else int(raw)         # none: the player's own default window
    except ValueError:
        return jsonify({"error": "window must be a number"}), 400
    try:
        out = recent_form.recent_form(get_db(), get_cfg().league_dir, pid, window=window,
                                      stat=request.args.get("stat") or None)
    except recent_form.BadRequest as exc:      # only the caller's window or stat; any other error is ours
        return jsonify({"error": str(exc)}), 400
    return jsonify(out)


# ── Batted balls (player page card) ──


@api_bp.route("/api/player/<int:pid>/batted-balls")
def api_player_batted_balls(pid):
    """The Statcast page's data for one player: ?season=<year> (default his newest season in the aggregate); ``?brief=1`` stops at the
    headline and a hitter's results words (the player page's one Statcast line); ``?hand=all|L|R`` limits the figures counted from his own
    balls to one opposing hand (the reply always carries the zone field for both hands).

    An empty payload (``{"show": false}``) when the league has no aggregates or he has no rows for the season: the card stays hidden."""
    from statsplusplus.data import batted_ball_profile
    from web_league_context import get_db
    raw = request.args.get("season")
    try:
        season = None if raw is None else int(raw)
    except ValueError:
        return jsonify({"error": "season must be a number"}), 400
    hand = request.args.get("hand", "all")
    if hand not in batted_ball_profile.HANDS:
        return jsonify({"error": "hand must be all, L or R"}), 400
    conn = get_db()
    return jsonify(batted_ball_profile.profile(conn, pid, batted_ball_profile.side_of(conn, pid), season,
                                               brief=request.args.get("brief") == "1", hand=hand))


# ── League Advanced tab: one season (#145) ──


@api_bp.route("/api/league/advanced")
def api_league_advanced():
    """The Advanced tab's points for one season in the batted-ball aggregate: ?season=2033 (default: the newest)."""
    import queries
    raw = request.args.get("season")
    try:
        season = None if raw is None else int(raw)
    except ValueError:
        return jsonify({"error": "season must be a number"}), 400
    import batted_ball_queries
    from web_league_context import get_db
    if season is not None and season not in batted_ball_queries.valid_seasons(get_db()):
        return jsonify({"error": "no batted-ball data for that season"}), 404
    return jsonify(queries.get_scatter_data(season=season))


# ── Draft picks ──


@api_bp.route("/api/draft-picks")
def api_draft_picks():
    """Fetch current draft picks from StatsPlus API.

    Filters out completed prior-draft picks via `queries.is_draft_picks_stale` (#25)
    so clicking "Update Picks" never greys out unsigned returnees in the current
    pool or pollutes "My Picks". Pass `?all=1` to also return the full upcoming
    draft order from `/draftv2/?all=1` (#53).
    """
    try:
        import queries
        from statsplusplus.client import statsplus as client
        from web_league_context import get_db

        cfg = _get_cfg()
        slug = cfg.settings.get("statsplus_slug", "")
        token = get_statsplus_token(cfg.league_dir)
        include_all = request.args.get("all") in ("1", "true", "yes")
        with _client_lock():
            if slug and token:
                client.configure(slug, token)
            raw = client.get_draft(all_picks=include_all)
        picks = [
            {
                "pid": d["ID"], "name": d["Player Name"], "team": d["Team"],
                "tid": d["Team ID"], "pos": d["Position"], "age": d["Age"],
                "round": d["Round"], "pick": d["Pick In Round"],
                "overall": d["Overall"], "college": d["College"],
            }
            for d in raw if d.get("ID")
        ]
        conn = get_db()
        if queries.is_draft_picks_stale(conn, picks):
            return jsonify({
                "picks": [],
                "stale": True,
                "prior_picks_count": len(picks),
            })
        payload = {"picks": picks, "stale": False}
        if include_all:
            payload["order"] = [
                {
                    "pid": d.get("ID") or None,
                    "team": d.get("Team"),
                    "tid": d.get("Team ID"),
                    "round": d.get("Round"),
                    "pick": d.get("Pick In Round"),
                    "overall": d.get("Overall"),
                    "supp": d.get("Supp"),
                }
                for d in raw
            ]
        return jsonify(payload)
    except Exception as e:
        return jsonify({"picks": [], "stale": False, "error": str(e)})


# ── Draft pool and simulation ──


@api_bp.route("/api/draft-pool-upload", methods=["POST"])
def api_draft_pool_upload():
    """Upload a CSV of draft-eligible player IDs exported from OOTP."""
    import csv
    import io
    import json

    f = request.files.get("file")
    if not f:
        return jsonify({"ok": False, "error": "No file uploaded"}), 400
    try:
        text = f.read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        headers = reader.fieldnames or []
        id_col = None
        for h in headers:
            if h.strip().lower().replace(" ", "").replace("_", "") in ("id", "playerid", "pid"):
                id_col = h
                break
        if not id_col:
            return jsonify({"ok": False, "error": f"No player ID column found. Headers: {headers[:10]}"}), 400
        pids = []
        for row in reader:
            val = row.get(id_col, "").strip()
            if val.isdigit():
                pids.append(int(val))
        if not pids:
            return jsonify({"ok": False, "error": "No valid player IDs found in file"}), 400
        pool_path = _get_cfg().league_dir / "config" / "draft_pool.json"
        pool_path.write_text(json.dumps({"player_ids": pids}, indent=2))
        _invalidate_league()
        return jsonify({"ok": True, "total": len(pids)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@api_bp.route("/api/draft-sim", methods=["POST"])
def api_draft_sim():
    """Run a draft simulation."""
    data = request.get_json(silent=True) or {}
    try:
        from statsplusplus.draft.board import load_board, simulate_draft, StalePoolError
        from statsplusplus.config.draft_settings import load_settings

        # Session-aware league (see api_draft_upload_list note).
        league_dir = _get_cfg().league_dir
        try:
            rows, adp, needs, num_teams, conn = load_board(league_dir)
        except StalePoolError as e:
            log.warning("draft-sim blocked: stale pool (league=%s): %s | %s",
                        league_dir, e, getattr(e, "report", {}))
            return jsonify({"error": str(e), "stale_pool": True}), 409
        pick_pos = data.get("pick", 30)
        num_rounds = data.get("rounds", 7)
        seed = data.get("seed")

        settings = data.get("settings") or load_settings(league_dir)

        our_picks, _ = simulate_draft(rows, adp, needs, num_teams, pick_pos,
                                      num_rounds, seed, settings=settings)

        from statsplusplus.presentation import upside_risk as _upside_risk
        picks_out = [{"round": rd, "overall": (rd - 1) * num_teams + slot,
                      "pid": r["player_id"], "name": r["name"],
                      "pos": r["bucket"], "fv": r["fv"],
                      "fv_str": r["fv_str"], "pot": r["pot"],
                      "ceiling": r["true_ceiling"],
                      "surplus": round(r["prospect_surplus"]),
                      "bust_pct": r["bust_pct"], "fv_if_works": r["fv_if_works"],
                      "upside": _upside_risk(r["fv_if_works"], r["fv_continuous"])}
                     for rd, slot, r in our_picks]

        need_strs = [f"{b}(+{v})" for b, v in sorted(needs.items(), key=lambda x: -x[1])] if needs else []
        return jsonify({"picks": picks_out, "needs": need_strs, "num_teams": num_teams})
    except Exception as e:
        log.exception("draft-sim failed: %s", e)
        return jsonify({"error": str(e)}), 500


@api_bp.route("/api/draft-upload-list", methods=["POST"])
def api_draft_upload_list():
    """Generate the auto-draft list using saved settings and return it."""
    data = request.get_json(silent=True) or {}
    limit = data.get("top", 500)
    exclude_pids = set(data.get("exclude", []))

    try:
        from statsplusplus.draft.board import load_board, build_pick_list, StalePoolError
        from statsplusplus.config.draft_settings import load_settings

        # Use the REQUEST's league (session-aware), not the process-global active
        # league — they can differ when the user switched leagues in the nav, and
        # a mismatch builds the board from the wrong league (cross-league leak).
        league_dir = _get_cfg().league_dir
        try:
            rows, adp, needs, num_teams, conn = load_board(league_dir)
        except StalePoolError as e:
            log.warning("draft-upload-list blocked: stale pool (league=%s): %s | %s",
                        league_dir, e, getattr(e, "report", {}))
            return jsonify({"ok": False, "error": str(e), "stale_pool": True}), 409

        if exclude_pids:
            rows = [r for r in rows if r["player_id"] not in exclude_pids]

        settings = data.get("settings") or load_settings(league_dir)

        ordered = build_pick_list(rows, adp, needs, num_teams, min(limit, 3000),
                                  settings=settings)
        ranked_ids = [str(r["player_id"]) for r in ordered]

        out_path = league_dir / "tmp" / "draft_upload.txt"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text("\n".join(ranked_ids) + "\n")

        preview = [{"rank": i + 1, "pid": r["player_id"], "name": r["name"],
                    "pos": r["bucket"], "fv_str": r["fv_str"],
                    "exp_round": adp.get(r["player_id"], {}).get("exp_round")}
                   for i, r in enumerate(ordered[:30])]
        return jsonify({"ok": True, "count": len(ranked_ids),
                        "path": str(out_path), "preview": preview})
    except Exception as e:
        log.exception("draft-upload-list failed: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


@api_bp.route("/api/draft-settings", methods=["GET"])
def api_draft_settings_get():
    """Return current draft board settings for the active league."""
    try:
        from statsplusplus.config.draft_settings import load_settings, PRESETS
        settings = load_settings(_get_cfg().league_dir)
        return jsonify({"ok": True, "settings": settings, "presets": PRESETS})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@api_bp.route("/api/draft-settings", methods=["POST"])
def api_draft_settings_post():
    """Save draft board settings for the active league."""
    data = request.get_json(silent=True) or {}
    settings = data.get("settings")
    if not settings:
        return jsonify({"ok": False, "error": "Missing 'settings' in request body"}), 400
    try:
        from statsplusplus.config.draft_settings import save_settings
        save_settings(_get_cfg().league_dir, settings)
        _invalidate_league()
        return jsonify({"ok": True})
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@api_bp.route("/api/draft-settings/copy", methods=["POST"])
def api_draft_settings_copy():
    """Copy draft settings from another league to the active league."""
    import json
    data = request.get_json(silent=True) or {}
    from_league = data.get("from_league")
    if not from_league:
        return jsonify({"ok": False, "error": "Missing 'from_league'"}), 400
    try:
        from statsplusplus.config.draft_settings import copy_settings

        source_dir = get_data_dir() / from_league
        if not source_dir.exists():
            return jsonify({"ok": False, "error": f"League '{from_league}' not found"}), 404

        copied = copy_settings(source_dir, _get_cfg().league_dir)
        _invalidate_league()
        return jsonify({"ok": True, "settings": copied})
    except FileNotFoundError as e:
        return jsonify({"ok": False, "error": str(e)}), 404
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


# ── Refresh ──


def _refresh_error_message(err):
    """Map a failed refresh subprocess's output to a user-readable message."""
    lines = err.splitlines()
    last = lines[-1] if lines else "Unknown error"
    if ("TokenExpiredError" in err or "API token" in err
            or "requires user to be logged in" in err):
        last = ("StatsPlus API token missing, expired, or invalid — log in "
                "on StatsPlus to get your per-team token, then add it in Settings.")
    elif "RatingsUpdatingError" in err:
        last = ("StatsPlus is still updating its ratings, so the ratings export "
                "is not available yet. Try the refresh again in a few minutes.")
    elif "RateLimitedError" in err or "once per 5 minutes" in err or "Request too soon" in err:
        # Surface the wait time if present.
        import re as _re
        _m = _re.search(r"in about (\d+) seconds", err) or _re.search(r"wait (\d+) seconds", err)
        _secs = _m.group(1) if _m else None
        last = ("StatsPlus limits ratings pulls to once per 5 minutes. "
                + (f"Try again in about {_secs} seconds." if _secs else "Try again shortly."))
    return last


def _run_refresh(slug, league_dir, statsplus_slug, token="", force=False, *, app=None):
    """Run refresh.py in background thread."""
    _log = get_logger("web")
    _log.info("=== dashboard refresh started (league=%s, force=%s) ===", slug, force)
    try:
        from statsplusplus.data import db as _db_mod
        from statsplusplus.config.league_config import LeagueConfig
        bg_cfg = LeagueConfig(base_dir=league_dir)
        script = Path(__file__).parent.parent / "src" / "statsplusplus" / "data" / "refresh.py"
        env = {**os.environ, "STATSPP_LEAGUE": slug}
        if token:
            env["STATSPLUS_TOKEN"] = token
        if statsplus_slug:
            env["STATSPLUS_LEAGUE_URL"] = statsplus_slug
        cmd = [sys.executable, str(script), str(bg_cfg.year)]
        if force:
            cmd.append("--force")
        result = subprocess.run(
            cmd,
            capture_output=True, text=True, timeout=600, env=env,
        )
        if result.stdout:
            for line in result.stdout.strip().splitlines():
                _log.debug(line)
        if result.returncode == 0:
            import json
            bg_cfg.reload()
            state = json.loads(bg_cfg.state_path.read_text())
            combined_out = (result.stdout or "") + "\n" + (result.stderr or "")
            if "already up to date" in combined_out.lower():
                msg = f"Already up to date ({state['game_date']})"
                _log.info("refresh skipped: %s", msg)
                _refresh_status["result"] = "ok"
                _refresh_status["up_to_date"] = True
                _refresh_status["message"] = msg
            else:
                warnings = []
                try:
                    conn = _db_mod.get_connection(league_dir)
                    for tbl, minimum in [("players", 100), ("ratings", 100),
                                          ("teams", 10), ("contracts", 50)]:
                        n = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
                        if n < minimum:
                            warnings.append(f"{tbl}: {n} rows (expected ≥{minimum})")
                    conn.close()
                except Exception:
                    pass
                msg = f"Refreshed to {state['game_date']}"
                if warnings:
                    msg += " ⚠ " + "; ".join(warnings)
                _log.info("refresh ok: %s", msg)
                _refresh_status["result"] = "ok"
                _refresh_status["up_to_date"] = False
                _refresh_status["message"] = msg
        else:
            err = result.stderr.strip() or result.stdout.strip()
            _log.error("refresh failed (rc=%d):\n%s", result.returncode, err)
            last = _refresh_error_message(err)
            _refresh_status["result"] = "error"
            _refresh_status["up_to_date"] = False
            _refresh_status["message"] = last[:300]
    except subprocess.TimeoutExpired:
        _log.error("refresh timed out (10 min)")
        _refresh_status["result"] = "error"
        _refresh_status["up_to_date"] = False
        _refresh_status["message"] = "Refresh timed out (10 min)"
    except Exception as e:
        _log.exception("refresh failed")
        _refresh_status["result"] = "error"
        _refresh_status["up_to_date"] = False
        _refresh_status["message"] = str(e)[:200]
    finally:
        try:
            _invalidate_league(slug, app=app)
        except Exception:
            _log.warning("cache invalidation failed for %s", slug, exc_info=True)
        finally:
            _refresh_status["running"] = False
            _refresh_lock.release()


@api_bp.route("/refresh", methods=["POST"])
def refresh():
    data = request.get_json(silent=True)
    force = isinstance(data, dict) and data.get("force") is True
    if not _refresh_lock.acquire(blocking=False):
        return jsonify({"status": "already_running"}), 409
    try:
        cfg = _get_cfg()
        slug = g.league_slug
        league_dir = g.league_dir
        statsplus_slug = cfg.settings.get("statsplus_slug", "")
        token = get_statsplus_token(league_dir)
        app = current_app._get_current_object()
        _refresh_status["running"] = True
        _refresh_status["result"] = None
        _refresh_status["up_to_date"] = False
        _refresh_status["message"] = ""
        threading.Thread(
            target=_run_refresh,
            args=(slug, league_dir, statsplus_slug, token),
            kwargs={"force": force, "app": app},
            daemon=True,
        ).start()
    except Exception:
        _refresh_status["running"] = False
        _refresh_lock.release()
        raise
    return jsonify({"status": "started", "force": force})


@api_bp.route("/refresh/status")
def refresh_status():
    return jsonify({
        "running": _refresh_status["running"],
        "result": _refresh_status["result"],
        "up_to_date": bool(_refresh_status.get("up_to_date", False)),
        "message": _refresh_status["message"],
    })


# ── Connection management ──


@api_bp.route("/api/game-date")
def api_game_date():
    """Return local and remote game dates for staleness check."""
    import queries
    from statsplusplus.client import statsplus as client
    local_date = queries.get_state().get("game_date", "")
    cfg = _get_cfg()
    league_slug, sp_slug = _active_slug(cfg), cfg.settings.get("statsplus_slug", "")
    token = get_statsplus_token(cfg.league_dir) or ""
    if not (sp_slug and token):
        return jsonify({"local": local_date, "remote": None})
    cache_key = ("game_date", league_slug, sp_slug, hashlib.sha256(token.encode("utf-8")).hexdigest()[:16])
    cache = get_league_cache()
    if cache is not None and (cached := cache.get_ttl(league_slug, cache_key, copy_value=False)) is not None:
        return jsonify({"local": local_date, "remote": cached[0]})
    with _client_lock():
        if cache is not None and (cached := cache.get_ttl(league_slug, cache_key, copy_value=False)) is not None:
            return jsonify({"local": local_date, "remote": cached[0]})
        try:
            client.configure(sp_slug, token)
            remote_date: str | None = client.get_date().strip()
        except Exception:
            remote_date = None
        if cache is not None:
            cache.set_ttl(league_slug, cache_key, (remote_date,), _GAME_DATE_OK_TTL if remote_date else _GAME_DATE_ERR_TTL, copy_value=False)
    return jsonify({"local": local_date, "remote": remote_date})


@api_bp.route("/api/session-token")
def api_session_token():
    """Return the API token for the active league (for the Settings/session panel)."""
    token = get_statsplus_token(_get_cfg().league_dir) or ""
    return jsonify({"token": token})


@api_bp.route("/api/save-token", methods=["POST"])
def api_save_token():
    """Save the StatsPlus API token for the active league."""
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()
    try:
        set_statsplus_token(token, _get_cfg().league_dir)
        _invalidate_league()
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@api_bp.route("/api/test-connection", methods=["POST"])
def api_test_connection():
    """Test the StatsPlus API connection.

    Validates the per-team API token via the documented /tokencheck endpoint
    (returns the team it maps to). Accepts a ``token`` in the JSON body, falling
    back to the saved token. Session-cookie auth was discontinued by StatsPlus.
    """
    cfg = _get_cfg()
    slug = cfg.settings.get("statsplus_slug", "")
    data = request.get_json(silent=True) or {}
    from statsplusplus.client import statsplus as client

    token = (data.get("token") or "").strip()
    if not token:
        token = get_statsplus_token(cfg.league_dir)
    if not token:
        return jsonify({"ok": False, "error": "No API token configured — add your per-team token."})
    ok, detail = client.tokencheck(slug, token)
    if not ok:
        return jsonify({"ok": False, "error": f"Token check failed: {detail}"})
    # Token is valid; also report the game date for a friendly confirmation.
    try:
        with _client_lock():
            client.configure(slug, token)
            date = client.get_date()
    except Exception:
        date = None
    return jsonify({"ok": True, "method": "token", "team_id": detail, "game_date": date})
