"""Active league directory resolution.

Resolves which league is active and provides the path to its data directory.
Used by both CLI (scripts) and web (Flask) to find data/<league>/.

The web layer overrides via Flask `g`; scripts use the default resolution
(from app_config.json or STATSPP_LEAGUE environment variable).
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path


def _project_root() -> Path:
    """Resolve the project root directory.

    Walks up from this file's location to find the directory containing 'data/'.
    """
    # This file is at src/statsplusplus/config/league_context.py
    # Project root is 4 levels up: config -> statsplusplus -> src -> root
    candidate = Path(__file__).resolve().parent.parent.parent.parent
    if (candidate / "data").exists():
        return candidate
    # Fallback: try cwd
    cwd = Path.cwd()
    if (cwd / "data").exists():
        return cwd
    return candidate


def get_data_dir() -> Path:
    """Return the root data directory.

    Priority:
      1. ``STATSPP_DATA_DIR`` environment variable (when non-empty after strip)
      2. ``_project_root() / "data"``
    """
    raw = os.environ.get("STATSPP_DATA_DIR", "").strip()
    if raw:
        return Path(raw).expanduser()
    return _project_root() / "data"


def get_app_config_path() -> Path:
    """Return the path to ``app_config.json`` inside the active data directory."""
    return get_data_dir() / "app_config.json"


APP_CONFIG_PATH: Path = get_app_config_path()


def _read_app_config() -> dict[str, str]:
    """Read the global app config (active league, token)."""
    cfg_path = get_app_config_path()
    if cfg_path.exists():
        try:
            data = json.loads(cfg_path.read_text())
            return {str(k): str(v) for k, v in data.items()}
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


_DEV_ENV_TRUE = frozenset({"1", "true", "yes", "on"})
_DEV_ENV_FALSE = frozenset({"0", "false", "no", "off"})


def _parse_dev_mode_env() -> bool | None:
    raw = os.environ.get("STATSPP_DEV_MODE", "").strip().lower()
    if raw in _DEV_ENV_TRUE:
        return True
    if raw in _DEV_ENV_FALSE:
        return False
    return None


def is_dev_mode_env_locked() -> bool:
    """Return True when ``STATSPP_DEV_MODE`` overrides ``app_config.json``."""
    return _parse_dev_mode_env() is not None


def get_dev_mode() -> bool:
    """Return whether global Developer Mode is enabled.

    Priority:
      1. ``STATSPP_DEV_MODE`` environment variable (when set to 1/true/yes/on or 0/false/no/off)
      2. ``app_config.json["dev_mode"]`` (raw JSON boolean)
      3. ``False`` (disabled by default)
    """
    env_val = _parse_dev_mode_env()
    if env_val is not None:
        return env_val
    cfg_path = get_app_config_path()
    if cfg_path.exists():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return bool(raw.get("dev_mode", False))
        except (json.JSONDecodeError, OSError):
            return False
    return False


def set_dev_mode(enabled: bool) -> None:
    """Atomically persist ``dev_mode`` in ``app_config.json``, preserving sibling keys."""
    cfg_path = get_app_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, object] = {}
    if cfg_path.exists():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = dict(loaded)
        except (json.JSONDecodeError, OSError):
            pass
    data["dev_mode"] = bool(enabled)
    payload = json.dumps(data, indent=2) + "\n"
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=cfg_path.parent,
            prefix=".app_config.",
            suffix=".tmp",
            delete=False,
            encoding="utf-8",
        ) as tf:
            tmp_path = tf.name
            tf.write(payload)
            tf.flush()
            os.fsync(tf.fileno())
        os.replace(tmp_path, cfg_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def get_active_league_slug() -> str:
    """Get the active league slug.

    Priority:
      1. STATSPP_LEAGUE environment variable
      2. app_config.json active_league key
      3. Default "emlb"
    """
    return os.environ.get("STATSPP_LEAGUE") or _read_app_config().get("active_league", "emlb")


def get_league_dir(slug: str | None = None) -> Path:
    """Return the data directory for a league.

    Args:
        slug: League slug (e.g., "emlb", "vmlb"). If None, uses the active league.

    Returns:
        Path to data/<slug>/ directory.

    Single source of truth:
        The active league is resolved from ONE place per context:
          - Web (Flask request): ``g.league_dir`` (set once in ``before_request``
            from ``session → app_config → default``). Web code must read it via
            ``get_cfg()``/``get_db()`` — NOT call this with ``slug=None``.
          - CLI / background: the process-global default (``STATSPP_LEAGUE`` env
            or ``app_config.json``).
        To enforce that, a ``slug=None`` call *inside a Flask request* is a bug
        (it bypasses the per-request league and silently serves the global one),
        so it raises rather than returning the wrong league's data.
    """
    if slug is None:
        # An explicit STATSPP_LEAGUE override is an unambiguous league selection
        # (single-league deploys, tests that drive a blueprint without the full
        # app's before_request). Honor it even inside a request. Absent that, a
        # no-slug call inside a Flask request bypasses the per-request league
        # (g.league_dir) and would silently serve the process-global league — a
        # bug — so raise instead.
        if not os.environ.get("STATSPP_LEAGUE"):
            # Without importing Flask (the config layer has no web dependency): a request
            # context can only exist once the web layer has imported it.
            flask = sys.modules.get("flask")
            if flask is not None and getattr(flask, "has_request_context")():
                raise RuntimeError(
                    "get_league_dir() called with no slug inside a Flask request. "
                    "The per-request league is the single source of truth — read it "
                    "via web_league_context.get_cfg().league_dir / get_db(), not the "
                    "process-global active league."
                )
        slug = get_active_league_slug()
    if os.environ.get("STATSPP_DATA_DIR", "").strip():
        return get_data_dir() / slug
    root = _project_root()
    league_dir = root / "data" / slug
    if league_dir.exists():
        return league_dir
    # Legacy fallback: pre-migration single-league installs
    legacy_db = root / "emlb.db"
    if legacy_db.exists():
        return root
    return league_dir  # Will fail downstream with clear path


def _global_league_dir() -> Path:
    """Resolve the process-global league dir WITHOUT the request-context guard.

    For internal use by the credential helpers below, whose documented fallback
    is "resolve from the active league" and which legitimately run during
    onboarding (in a request, before a league session is set). Web query code
    that needs the *per-request* league must use get_cfg()/get_db(), not this.
    """
    return get_league_dir(get_active_league_slug())


def get_statsplus_token(league_dir: Path | None = None) -> str:
    """Get the StatsPlus team API token for a league.

    The token is the sanctioned authentication method for scripts/tools
    (see https://wiki.statsplus.net/web-tools/statsplus-api): a per-team token
    from that league's User Settings (Prefs) page on the StatsPlus site, sent
    via the ``Authorization: Bearer <token>`` header. It is the only supported
    auth method — StatsPlus discontinued session-cookie authentication.

    Note: StatsPlus tokens expire 90 days after creation and are rotated
    automatically during locked refreshes via ``POST /tokenrefresh/``. An
    expired token returns HTTP 401 and must be refreshed on the StatsPlus site.

    Priority: per-league state.json (``statsplus_token``), then the global
    app_config.json (legacy single-league installs).

    Returns:
        Token string, or empty string if not configured.
    """
    if league_dir is None:
        league_dir = _global_league_dir()
    state_path = league_dir / "config" / "state.json"
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(state, dict):
                raw_tok = state.get("statsplus_token")
                if isinstance(raw_tok, str) and raw_tok.strip():
                    return raw_tok
        except (json.JSONDecodeError, OSError):
            pass
    cfg = _read_app_config()
    token = cfg.get("statsplus_token", "")
    return token if isinstance(token, str) and token.strip() else ""


def has_persisted_statsplus_token(league_dir: Path | None = None) -> bool:
    """Return True if a StatsPlus token is persisted on disk for this league.

    Checks ``<league_dir>/config/state.json`` first. If absent there and
    ``STATSPLUS_TOKEN`` is set in the environment, returns False so automatic
    rotation never invalidates an env-supplied token or another league's
    fallback token in ``app_config.json``. Otherwise falls back to checking
    legacy ``app_config.json``.
    """
    if league_dir is None:
        league_dir = _global_league_dir()
    state_path = league_dir / "config" / "state.json"
    if state_path.exists():
        try:
            raw = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                raw_tok = raw.get("statsplus_token")
                if isinstance(raw_tok, str) and raw_tok.strip():
                    return True
        except (json.JSONDecodeError, OSError):
            pass
    if os.environ.get("STATSPLUS_TOKEN", "").strip():
        return False
    return bool(_read_app_config().get("statsplus_token", "").strip())


def set_statsplus_token(
    token: str,
    league_dir: Path | None = None,
    *,
    expires: str | None = None,
) -> None:
    """Atomically persist the StatsPlus team API token for a specific league.

    Stores in ``<league_dir>/config/state.json`` via temp file + fsync +
    ``os.replace`` so a crash mid-write cannot corrupt state or lose a rotated
    token.

    Args:
        token: Per-team API token string.
        league_dir: Target league directory. If None, uses active league.
        expires: Optional UTC ISO expiry string from ``/tokenrefresh``. When
            None (e.g. manual token save), any stale ``statsplus_token_expires``
            field is removed.
    """
    if league_dir is None:
        league_dir = _global_league_dir()
    config_dir = league_dir / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    state_path = config_dir / "state.json"
    state: dict[str, object] = {}
    if state_path.exists():
        try:
            loaded = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                state = dict(loaded)
        except (json.JSONDecodeError, OSError):
            pass
    state["statsplus_token"] = token
    if expires:
        state["statsplus_token_expires"] = expires
    else:
        state.pop("statsplus_token_expires", None)

    payload = json.dumps(state, indent=2) + "\n"
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=config_dir,
            prefix=".state.",
            suffix=".tmp",
            delete=False,
            encoding="utf-8",
        ) as tf:
            tmp_path = tf.name
            tf.write(payload)
            tf.flush()
            os.fsync(tf.fileno())
        os.replace(tmp_path, state_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
