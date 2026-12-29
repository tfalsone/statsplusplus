"""In-app feedback & Developer Mode API routes (#122).

Blueprint: feedback_bp
Endpoints:
    GET  /api/feedback/context — sanitized app/league/log context for overlay
    POST /api/feedback/preview — formatted markdown + bounded prefilled GitHub URL
    POST /api/feedback/submit  — Dev-Mode-gated direct `gh issue create`
    POST /api/dev-mode         — toggle global Developer Mode in app_config.json
"""

from __future__ import annotations

import json
import os
import platform
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from flask import Blueprint, current_app, g, jsonify, request

from statsplusplus.config.league_context import (
    get_app_config_path,
    get_dev_mode,
    get_statsplus_token,
    is_dev_mode_env_locked,
    set_dev_mode,
)
from statsplusplus.utils import feedback as fb
from statsplusplus.version import current_version
from statsplusplus.web.cache import get_league_cache

feedback_bp = Blueprint("feedback", __name__)

_REPO_ROOT = Path(__file__).resolve().parent.parent
_DEV_CACHE_TTL = 60.0
_dev_cache: dict[str, Any] = {"ts": 0.0, "gh_available": False, "gh_status": "", "git_sha": ""}


def _clear_dev_cache() -> None:
    _dev_cache.update({"ts": 0.0, "gh_available": False, "gh_status": "", "git_sha": ""})


def _get_dev_runtime_info() -> tuple[bool, str, str]:
    """Lazily probe gh auth status + git SHA (cached 60s, called only in Dev Mode)."""
    now = time.monotonic()
    if now - float(_dev_cache["ts"]) < _DEV_CACHE_TTL and _dev_cache["ts"] > 0.0:
        return bool(_dev_cache["gh_available"]), str(_dev_cache["gh_status"]), str(_dev_cache["git_sha"])
    gh_ok, gh_status = fb.check_gh_available()
    git_sha = fb.get_git_sha(_REPO_ROOT)
    _dev_cache.update({"ts": now, "gh_available": gh_ok, "gh_status": gh_status, "git_sha": git_sha})
    return gh_ok, gh_status, git_sha


def _norm_host_port(scheme: str, netloc: str) -> tuple[str, int]:
    parsed = urlparse(f"{scheme}://{netloc}")
    host = (parsed.hostname or "").lower()
    port = parsed.port or (443 if scheme == "https" else 80)
    return host, port


def _same_origin_url(raw_url: str) -> bool:
    try:
        parsed = urlparse(raw_url)
        scheme = (parsed.scheme or "").lower()
        req_scheme = (request.scheme or "http").lower()
        if scheme not in ("http", "https") or scheme != req_scheme or not parsed.netloc:
            return False
        return _norm_host_port(scheme, parsed.netloc) == _norm_host_port(req_scheme, request.host or "")
    except ValueError:
        return False


def _require_same_origin_json():
    """Enforce JSON content-type and same-origin headers on mutating endpoints."""
    if not request.is_json:
        return jsonify({"ok": False, "error": "Expected application/json request body."}), 400
    sfs = (request.headers.get("Sec-Fetch-Site") or "").strip().lower()
    if sfs and sfs not in ("same-origin", "none"):
        return jsonify({"ok": False, "error": "Cross-site requests are not permitted."}), 403
    origin = (request.headers.get("Origin") or "").strip()
    if origin:
        if not _same_origin_url(origin):
            return jsonify({"ok": False, "error": "Cross-origin requests are not permitted."}), 403
    else:
        referer = (request.headers.get("Referer") or "").strip()
        if referer and not _same_origin_url(referer):
            return jsonify({"ok": False, "error": "Cross-origin requests are not permitted."}), 403
    return None


def _collect_extra_secrets() -> tuple[str, ...]:
    """Gather active secrets (session league token, env token, Flask secret key) for literal scrubbing."""
    secrets_list: list[str] = []
    league_dir = getattr(g, "league_dir", None)
    try:
        tok = get_statsplus_token(Path(league_dir) if league_dir else None)
        if tok:
            secrets_list.append(tok)
    except Exception:
        pass
    env_tok = os.environ.get("STATSPLUS_TOKEN", "").strip()
    if env_tok:
        secrets_list.append(env_tok)
    sk = getattr(current_app, "secret_key", None)
    if isinstance(sk, str) and sk:
        secrets_list.append(sk)
    cfg_path = get_app_config_path()
    if cfg_path.exists():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key in ("flask_secret_key", "statsplus_token"):
                    val = raw.get(key)
                    if isinstance(val, str) and val.strip():
                        secrets_list.append(val.strip())
        except (json.JSONDecodeError, OSError):
            pass
    return tuple(dict.fromkeys(secrets_list))


def _read_redacted_log_tail(extra_secrets: tuple[str, ...]) -> tuple[bool, str, int]:
    from api_routes import _log_path

    path = _log_path()
    if not path.exists():
        return False, "", 0
    try:
        all_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        tail_lines = all_lines[-fb.MAX_LOG_LINES:]
        scrubbed = fb.scrub_text("\n".join(tail_lines), extra_secrets=extra_secrets)
        if len(scrubbed) > fb.MAX_LOG_CHARS:
            scrubbed = scrubbed[-fb.MAX_LOG_CHARS:]
        return True, scrubbed, len(tail_lines)
    except OSError:
        return False, "", 0


def _collect_league_summary() -> dict[str, Any]:
    """Read non-sensitive active league summary without requiring league.db."""
    summary: dict[str, Any] = {
        "ratings_scale": None,
        "perpetual_arb": None,
        "game_date": None,
        "eval_date": None,
        "model_epoch": None,
    }
    league_dir_raw = getattr(g, "league_dir", None)
    if not league_dir_raw:
        return summary
    league_dir = Path(league_dir_raw)

    settings_path = league_dir / "config" / "league_settings.json"
    if settings_path.exists():
        try:
            s = json.loads(settings_path.read_text(encoding="utf-8"))
            if isinstance(s, dict):
                summary["ratings_scale"] = s.get("ratings_scale")
                summary["perpetual_arb"] = bool(s.get("perpetual_arb", False))
        except (json.JSONDecodeError, OSError):
            pass

    state_path = league_dir / "config" / "state.json"
    if state_path.exists():
        try:
            st = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(st, dict):
                summary["game_date"] = st.get("game_date")
        except (json.JSONDecodeError, OSError):
            pass

    db_path = league_dir / "league.db"
    if db_path.exists():
        try:
            from statsplusplus.data import db as _db
            from statsplusplus.data import evaluation_store as _eval_store
            with _db.open_connection(league_dir) as conn:
                eval_date = _eval_store.latest_evaluation_date(conn)
                if eval_date is not None:
                    summary["eval_date"] = eval_date
                    summary["model_epoch"] = _eval_store.stored_model_epoch(conn)
        except Exception:
            pass
    return summary


def _build_context_payload(dev_mode: bool, extra_secrets: tuple[str, ...]) -> tuple[dict[str, Any], bool, str, int]:
    log_exists, log_tail, log_lines = _read_redacted_log_tail(extra_secrets)
    ctx: dict[str, Any] = {
        "app_version": current_version(),
        "python_version": platform.python_version(),
        "league": _collect_league_summary(),
    }
    if dev_mode:
        gh_ok, gh_status, git_sha = _get_dev_runtime_info()
        ctx["git_sha"] = git_sha
        ctx["gh_available"] = gh_ok
        ctx["gh_status"] = gh_status
    return ctx, log_exists, log_tail, log_lines


@feedback_bp.route("/api/feedback/context")
def api_feedback_context():
    """Return sanitized diagnostic context for the in-app feedback overlay."""
    dev_mode = get_dev_mode()
    extra_secrets = _collect_extra_secrets()
    ctx, log_exists, log_tail, log_lines = _build_context_payload(dev_mode, extra_secrets)
    payload: dict[str, Any] = {
        "ok": True,
        "dev_mode": dev_mode,
        "env_locked": is_dev_mode_env_locked(),
        "repo": fb.FEEDBACK_REPO,
        "app_version": ctx["app_version"],
        "python_version": ctx["python_version"],
        "league": ctx["league"],
        "log_exists": log_exists,
        "log_tail": log_tail,
        "log_lines": log_lines,
    }
    if dev_mode:
        payload["git_sha"] = fb.scrub_text(str(ctx.get("git_sha", "")), extra_secrets=extra_secrets)
        payload["gh_available"] = ctx.get("gh_available", False)
        payload["gh_status"] = fb.scrub_text(str(ctx.get("gh_status", "")), extra_secrets=extra_secrets)
    return jsonify(payload)


def _parse_feedback_request(data: Any, *, dev_mode: bool, require_text: bool):
    if not isinstance(data, dict):
        return None, (jsonify({"ok": False, "error": "Invalid JSON object."}), 400)
    title = str(data.get("title") or "").strip()
    description = str(data.get("description") or "").strip()
    if require_text:
        if not title:
            return None, (jsonify({"ok": False, "error": "Title is required."}), 400)
        if len(title) > fb.MAX_TITLE_LEN:
            return None, (jsonify({"ok": False, "error": f"Title must be <= {fb.MAX_TITLE_LEN} characters."}), 400)
        if not description:
            return None, (jsonify({"ok": False, "error": "Description is required."}), 400)
        if len(description) > fb.MAX_DESCRIPTION_LEN:
            return None, (jsonify({"ok": False, "error": f"Description must be <= {fb.MAX_DESCRIPTION_LEN} characters."}), 400)
    else:
        title = title[:fb.MAX_TITLE_LEN]
        description = description[:fb.MAX_DESCRIPTION_LEN]

    try:
        labels = fb.filter_labels(
            data.get("kind"),
            data.get("priority"),
            data.get("area"),
            dev_mode=dev_mode,
        )
    except ValueError as exc:
        return None, (jsonify({"ok": False, "error": str(exc)}), 400)

    page_ctx = data.get("page_context") if isinstance(data.get("page_context"), dict) else {}
    include = data.get("include") if isinstance(data.get("include"), dict) else {}
    return {
        "title": title,
        "description": description,
        "labels": labels,
        "page_context": page_ctx,
        "include": include,
    }, None


@feedback_bp.route("/api/feedback/preview", methods=["POST"])
def api_feedback_preview():
    """Return scrubbed issue markdown and a bounded prefilled GitHub new-issue URL."""
    guard = _require_same_origin_json()
    if guard is not None:
        return guard
    dev_mode = get_dev_mode()
    parsed, err = _parse_feedback_request(request.get_json(silent=True), dev_mode=dev_mode, require_text=False)
    if err is not None:
        return err

    extra_secrets = _collect_extra_secrets()
    ctx, _log_exists, log_tail, _log_lines = _build_context_payload(dev_mode, extra_secrets)
    ctx["page"] = parsed["page_context"]
    ctx["js_errors"] = parsed["page_context"].get("js_errors", [])

    markdown = fb.build_issue_markdown(
        parsed["description"],
        ctx,
        parsed["include"],
        log_tail,
        dev_mode=dev_mode,
        extra_secrets=extra_secrets,
    )
    clean_title = fb.scrub_text(parsed["title"], extra_secrets=extra_secrets)
    github_url, url_truncated = fb.build_github_new_issue_url(
        clean_title,
        markdown,
        parsed["labels"],
    )
    return jsonify({
        "ok": True,
        "markdown": markdown,
        "github_url": github_url,
        "url_truncated": url_truncated,
        "labels": parsed["labels"],
    })


@feedback_bp.route("/api/feedback/submit", methods=["POST"])
def api_feedback_submit():
    """Create a GitHub issue directly via local `gh` CLI (Developer Mode only)."""
    guard = _require_same_origin_json()
    if guard is not None:
        return guard
    if not get_dev_mode():
        return jsonify({"ok": False, "error": "Developer Mode is disabled."}), 403

    parsed, err = _parse_feedback_request(request.get_json(silent=True), dev_mode=True, require_text=True)
    if err is not None:
        return err

    extra_secrets = _collect_extra_secrets()
    ctx, _log_exists, log_tail, _log_lines = _build_context_payload(True, extra_secrets)
    ctx["page"] = parsed["page_context"]
    ctx["js_errors"] = parsed["page_context"].get("js_errors", [])

    markdown = fb.build_issue_markdown(
        parsed["description"],
        ctx,
        parsed["include"],
        log_tail,
        dev_mode=True,
        extra_secrets=extra_secrets,
    )
    clean_title = fb.scrub_text(parsed["title"], extra_secrets=extra_secrets)
    github_url, url_truncated = fb.build_github_new_issue_url(
        clean_title,
        markdown,
        parsed["labels"],
    )
    ok, result = fb.create_github_issue(clean_title, markdown, parsed["labels"])
    if ok:
        return jsonify({"ok": True, "issue_url": result, "labels": parsed["labels"]})
    return jsonify({
        "ok": False,
        "error": fb.scrub_text(result, extra_secrets=extra_secrets),
        "github_url": github_url,
        "url_truncated": url_truncated,
        "markdown": markdown,
    }), 502


@feedback_bp.route("/api/dev-mode", methods=["POST"])
def api_dev_mode():
    """Toggle persistent global Developer Mode in app_config.json."""
    guard = _require_same_origin_json()
    if guard is not None:
        return guard
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("enabled"), bool):
        return jsonify({"ok": False, "error": "Expected JSON body with boolean 'enabled'."}), 400
    if is_dev_mode_env_locked():
        return jsonify({
            "ok": False,
            "error": "Locked by STATSPP_DEV_MODE environment variable.",
            "dev_mode": get_dev_mode(),
            "env_locked": True,
        }), 409
    set_dev_mode(data["enabled"])
    _clear_dev_cache()
    cache = get_league_cache()
    if cache is not None:
        cache.invalidate_global()
    return jsonify({"ok": True, "dev_mode": get_dev_mode(), "env_locked": False})
