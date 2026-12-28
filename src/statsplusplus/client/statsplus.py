"""StatsPlus API client.

HTTP client for the StatsPlus league data API. Handles authentication,
CSV parsing, ratings header repair, and rate limiting.

This module is self-contained: no dependency on DB, config, or evaluation layers.
Credentials are resolved lazily or set explicitly via configure().

Public API:
    configure(league_url, token) -> None
    tokencheck(slug, token) -> tuple[bool, str]
    refresh_token(slug, token) -> tuple[str, str, bool]
    get_players() -> list[dict]
    get_player_batting_stats(year, pid, split, lid, level) -> list[dict]
    get_player_pitching_stats(year, pid, split, lid, level) -> list[dict]
    get_player_fielding_stats(year, pid, split, lid, level) -> list[dict]
    get_contracts() -> list[dict]
    get_contract_extensions() -> list[dict]
    get_teams() -> list[dict]
    get_date() -> str
    get_exports() -> dict
    get_team_batting_stats(year, split) -> list[dict]
    get_team_pitching_stats(year, split) -> list[dict]
    get_draft(lid, all_picks) -> list[dict]
    get_draft_pool(lid) -> list[dict]
    get_finances(year, lid) -> list[dict]
    get_game_history(year, start, end, lid) -> list[dict]
    get_atbats() -> list[dict]
    iter_atbats() -> Iterator[dict]
    get_lgdata() -> dict
    get_tradeblock() -> dict
    get_ballparks(lid) -> dict
    get_ratings(player_ids, poll_url, skip_initial_wait, date, osa) -> list[dict]
    start_ratings_export(date, osa) -> str
"""

from __future__ import annotations

import csv
import io
import json
import logging
import math
import os
import re
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence, Union
from urllib.parse import urlencode

log = logging.getLogger("statspp.client")

# Deferred credential resolution — no module-level env reads.
_league_url: Optional[str] = None
_token: Optional[str] = None


class TokenExpiredError(Exception):
    """Raised when StatsPlus reports an expired or invalid API token.

    Tokens are valid for 90 days; the user must log in on the StatsPlus site
    to refresh the token, then update it in Settings. (StatsPlus discontinued
    session-cookie auth — the per-team API token is the only supported method.)
    """
    pass


class RateLimitedError(Exception):
    """Raised when a rate-limited endpoint refuses and the wait is too long to
    block on (e.g. the /ratings once-per-5-minutes-per-team cooldown)."""
    def __init__(self, seconds: int, message: str = ""):
        self.seconds = seconds
        super().__init__(message or f"Rate limited — try again in {seconds} seconds.")


class RatingsUpdatingError(RuntimeError):
    """Raised when StatsPlus keeps answering /ratings/ with 'ratings are being
    updated' after a short bounded wait. Not a rate limit: retrying later works."""
    def __init__(self, message: str = ""):
        super().__init__(message or (
            "StatsPlus is still updating its ratings, so the ratings export "
            "is not available yet. Try the refresh again in a few minutes."))


def configure(league_url: str, token: str = "") -> None:
    """Set credentials explicitly (used by onboarding, tests, etc.)."""
    global _league_url, _token
    _league_url = league_url
    _token = token


def _resolve_creds() -> tuple[str, str]:
    """Resolve credentials lazily.

    Priority: configure() > league_context > environment > .env file.
    Returns ``(league_url, token)``. The token is the sanctioned per-team API
    token (https://wiki.statsplus.net/web-tools/statsplus-api) — the only
    supported auth method since StatsPlus discontinued session-cookie auth.
    """
    global _league_url, _token
    if _league_url and _token:
        return _league_url, _token

    # Try league_context (multi-league path)
    try:
        from statsplusplus.config.league_context import (
            get_league_dir, get_statsplus_token,
        )
        token = get_statsplus_token()
        league_dir = get_league_dir()
        settings_path = league_dir / "config" / "league_settings.json"
        if settings_path.exists():
            settings = json.loads(settings_path.read_text())
            slug = settings.get("statsplus_slug", "")
            if slug and token:
                _league_url = str(slug)
                _token = str(token)
                return _league_url, _token
    except Exception:
        pass

    # Environment variables
    env_url = os.environ.get("STATSPLUS_LEAGUE_URL", "")
    env_token = os.environ.get("STATSPLUS_TOKEN", "")
    if env_url and env_token:
        _league_url = env_url
        _token = env_token
        return _league_url, _token

    # Legacy .env file
    env_path = Path(__file__).parent.parent.parent.parent / "statsplus" / ".env"
    if env_path.exists():
        try:
            for line in env_path.read_text().splitlines():
                line_s = line.strip()
                if line_s and not line_s.startswith("#") and "=" in line_s:
                    k, _, v = line_s.partition("=")
                    os.environ.setdefault(k.strip(), v.strip())
        except OSError:
            pass
        _league_url = os.environ.get("STATSPLUS_LEAGUE_URL", "")
        _token = os.environ.get("STATSPLUS_TOKEN", "")
        if _league_url and _token:
            return _league_url, _token

    raise RuntimeError(
        "StatsPlus API token not configured. "
        "Add your per-team token via Settings, app_config.json, or "
        "the STATSPLUS_TOKEN environment variable."
    )


def _base_url() -> str:
    slug, _ = _resolve_creds()
    return f"https://statsplus.net/{slug}/api"


# StatsPlus bot filtering serves a login page to requests with no User-Agent —
# identify the tool. https://wiki.statsplus.net/web-tools/statsplus-api#authentication
_USER_AGENT = "statsplusplus/1.0 (+https://github.com/statsplusplus)"
_WAIT_RE = re.compile(r"wait (\d+) seconds", re.IGNORECASE)
_RATE_LIMIT_MAX_RETRIES = 4

# Proactive pacing for render-limited endpoints. StatsPlus renders team-stats /
# game-history at most once per minute per caller; requesting a render too soon
# returns 429 (team stats) and costs a wasted round-trip + retry wait. Rather
# than fire blindly and eat the penalty on every historical-year pull (which
# turned a deep retro-league first refresh into a ~40-min, 429-storm run), we
# pace ourselves: track the last render request and sleep just enough to clear
# the per-minute window before the next one. Collecting an already-rendered copy
# is free and never counts, so pacing only the render request is optimal.
_RENDER_MIN_INTERVAL = 62.0  # seconds (1/min limit + small margin)
_RENDER_PATHS = ("/teambatstats", "/teampitchstats", "/gamehistory", "/atbats")
# /atbats shares the 1-request-per-minute pacing but its payload (tens of MB for a season) is never memoized.
_UNCACHED_PATHS = ("/atbats",)
_last_render_ts: float = 0.0


def last_render_epoch() -> Optional[float]:
    """Wall-clock time (epoch seconds) of the last paced request, or None if none was sent in this process."""
    if not _last_render_ts:
        return None
    return time.time() - (time.monotonic() - _last_render_ts)


def seed_last_render(epoch: float) -> None:
    """Adopt another process's last paced-request time (epoch seconds) so this process waits out the same window.

    Ignored when it is older than the window (nothing to wait for) or in the future (clock skew).
    """
    global _last_render_ts
    age = time.time() - epoch
    if 0 <= age < _RENDER_MIN_INTERVAL:
        _last_render_ts = time.monotonic() - age


# Within a single refresh the same render-paced payload (e.g. the current-year
# /teambatstats) is requested from several independent steps — _upsert_team_stats,
# _detect_league_structure and _refresh_league_averages all want the identical
# team-stats render. Each distinct request otherwise burns a fresh 62s pacing
# window even though the server-side payload is unchanged for the duration of
# one refresh. This memo makes the second+ request of an identical render URL a
# free in-process lookup rather than another paced round-trip. It is scoped
# EXPLICITLY to a refresh via begin_render_cache()/clear_render_cache() so it can
# never leak a stale payload across refreshes (a later refresh is a new game
# state) — when no scope is active, caching is a no-op and every request hits the
# network exactly as before. Only render-paced paths are cached; the cheap,
# already-rendered endpoints are left untouched.
_render_cache: Optional[dict[str, str]] = None


def begin_render_cache() -> None:
    """Start caching render-paced payloads for the current refresh.

    Call once at the top of a refresh. Subsequent identical render requests
    (same path + query, token aside) return the first response without a new
    paced round-trip. Idempotent: starting again simply resets the cache.
    """
    global _render_cache
    _render_cache = {}


def clear_render_cache() -> None:
    """End the render-cache scope so later requests always hit the network.

    Call in a finally at the end of a refresh so a stale team-stats payload can
    never bleed into a later refresh.
    """
    global _render_cache
    _render_cache = None

# Per-request socket timeout. urlopen() with no timeout blocks on the system
# default, which for a wedged/half-open connection is effectively forever — a
# single stalled render request (e.g. a slow server-side team-stats render on a
# large league) would then freeze the entire refresh pipeline silently, with no
# log line and no error. Bounding each request means a stall raises TimeoutError
# instead, which the _fetch retry loop treats as transient. Must exceed the
# render pacing window (62s) so a legitimately slow render isn't cut off early.
_FETCH_TIMEOUT = 180.0  # seconds

# Transient server-side errors (#63). Retried on a budget of their own, so it
# applies even when a caller passes _retries=0 (e.g. start_ratings_export) and
# never changes the 429 / 401 handling.
_HTTP5XX_RETRY_CODES = frozenset({500, 502, 503, 504})
# Seconds before each retry. 3 retries, 50s of waiting per _fetch call on a
# normal path. Retry-After may raise one wait (never lower it) up to the cap
# (3 x 60s = 180s per call). On render-paced paths each wait is at least the
# remainder of the render window (~62s), so up to 3 x 62s = ~186s per call.
# The budget is per _fetch call, not per caller.
_HTTP5XX_WAITS = (5, 15, 30)
_HTTP5XX_RETRY_AFTER_CAP = 60  # seconds
_ASCII_INT_RE = re.compile(r"[0-9]+")


def _retry_after_seconds(value: Optional[str]) -> Optional[int]:
    """Parse a Retry-After header as ASCII delta-seconds; None if unusable.
    HTTP-dates, negatives, unicode digits and other junk return None."""
    if not value:
        return None
    value = value.strip()
    if not _ASCII_INT_RE.fullmatch(value):
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _render_path(url: str) -> bool:
    return any(p in url for p in _RENDER_PATHS)

# Auth/status plain-text human messages the API documents (HTTP 401 since
# 2026-10-19 for expired/unknown/missing tokens; HTTP 200 on older/some paths).
_AUTH_TOKEN_MESSAGES = (
    "api token has expired",
    "invalid or unknown api token",
    "requires user to be logged in",
    "invalid token",
    "token expired",
    "missing api token",
    "no api token",
    "api token required",
    "token is required",
    "missing token",
    "token missing",
    "unauthorized",
)
_MSG_RATINGS_UPDATING = "ratings are being updated"
_TOKEN_EXPIRED_MSG = (
    "StatsPlus API token missing, expired, or invalid — log in "
    "on the StatsPlus site to get your per-team token, then add "
    "it in Settings."
)


def _classify_message(body: str) -> str:
    """Classify an API response body: auth_token / wait / transient / data.
    Only documented human messages are recognized; the ratings-poll 'still in
    progress' body is left as data for the poll loop. A 'requires login'
    response now maps to auth_token — session-cookie auth was discontinued, so
    login-required means the token is missing or invalid."""
    low = body.lower()
    if any(msg in low for msg in _AUTH_TOKEN_MESSAGES):
        return "auth_token"
    if _WAIT_RE.search(body):
        return "wait"
    if _MSG_RATINGS_UPDATING in low:
        return "transient"
    return "data"


def _fetch(url: str, _retries: int = _RATE_LIMIT_MAX_RETRIES) -> str:
    global _last_render_ts
    _, token = _resolve_creds()
    headers = {"Accept": "application/json", "User-Agent": _USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body: str = ""
    is_render = _render_path(url)
    if is_render:
        # Pace to the per-minute render window: wait out the remainder since the
        # last render request before firing, so we don't provoke a 429 + retry.
        gap = time.monotonic() - _last_render_ts
        if _last_render_ts and gap < _RENDER_MIN_INTERVAL:
            wait = _RENDER_MIN_INTERVAL - gap
            log.info("Pacing render request — waiting %.0fs (1/min limit)", wait)
            time.sleep(wait)
        _last_render_ts = time.monotonic()
    attempt = -1
    server_errors = 0  # 5xx retries used; separate from the `_retries` budget
    while True:
        attempt += 1
        if attempt > _retries:
            break
        req = urllib.request.Request(url, headers=headers)
        ctype = ""
        try:
            with urllib.request.urlopen(req, timeout=_FETCH_TIMEOUT) as r:
                if getattr(r, "status", 200) == 204:
                    return ""
                ctype = (r.headers.get("Content-Type") or "").lower()
                body = r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < _retries:
                retry_after = e.headers.get("Retry-After") if e.headers else None
                if retry_after and retry_after.isdigit():
                    wait = int(retry_after)
                elif is_render:
                    # No useful Retry-After; the render limit is ~1/min, so a
                    # short wait just 429s again. Wait a full window.
                    wait = int(_RENDER_MIN_INTERVAL)
                else:
                    wait = 35
                log.info("Rate limited (429) — waiting %ds (attempt %d)", wait, attempt + 1)
                time.sleep(wait + 2)
                if is_render:
                    _last_render_ts = time.monotonic()
                continue
            if e.code in _HTTP5XX_RETRY_CODES and server_errors < len(_HTTP5XX_WAITS):
                # Status-only decision: the body is never inspected, so this
                # cannot mask an auth or rate-limit message.
                retry_after = e.headers.get("Retry-After") if e.headers else None
                wait = _HTTP5XX_WAITS[server_errors]
                ra = _retry_after_seconds(retry_after)
                if ra is not None:
                    wait = max(wait, min(ra, _HTTP5XX_RETRY_AFTER_CAP))
                if is_render:
                    # The failed attempt was stamped when it was sent; a retry
                    # inside the render window would just draw a 429. Wait out
                    # the remainder (the 62s interval already has the margin).
                    remaining = _RENDER_MIN_INTERVAL - (time.monotonic() - _last_render_ts)
                    wait = max(wait, int(math.ceil(max(remaining, 0.0))))
                server_errors += 1
                e.close()
                log.warning("HTTP %d from StatsPlus — retrying in %ds (5xx retry %d/%d)",
                            e.code, wait, server_errors, len(_HTTP5XX_WAITS))
                time.sleep(wait)
                if is_render:
                    # The failed attempt still consumed its render window.
                    _last_render_ts = time.monotonic()
                attempt -= 1  # a 5xx retry does not spend the `_retries` budget
                continue
            if e.code == 401:
                try:
                    raw = e.read()
                except Exception:
                    raw = b""
                finally:
                    e.close()
                err_body = raw.decode("utf-8", errors="replace")
                if _classify_message(err_body) == "auth_token":
                    raise TokenExpiredError(_TOKEN_EXPIRED_MSG) from e
                # Non-auth 401 (e.g. invalid year/lid/pid/split/retired):
                # restore a readable body stream before re-raising, never retry.
                raise urllib.error.HTTPError(
                    e.url, e.code, e.msg, e.hdrs, io.BytesIO(raw)
                ) from e
            raise
        except (TimeoutError, socket.timeout, urllib.error.URLError) as e:
            # A stalled or dropped connection (incl. the socket read timeout).
            # Treat as transient and retry rather than hanging or aborting the
            # whole pipeline. socket.timeout is an alias of TimeoutError on
            # 3.10+; a read/connect timeout can also surface as URLError whose
            # .reason is the timeout.
            if attempt < _retries:
                log.warning(
                    "Request stalled/failed (%s) — retrying (attempt %d)",
                    getattr(e, "reason", e), attempt + 1)
                time.sleep(5)
                if is_render:
                    # The failed attempt still consumed its render window.
                    _last_render_ts = time.monotonic()
                continue
            raise
        is_data_ctype = ("text/csv" in ctype) or ("json" in ctype)
        # Several CSV endpoints (/players, /teams, /contract, /player*statsv2)
        # serve real CSV data as text/plain; only classify short non-CSV bodies
        # as HTTP-200 human messages so large CSV payloads can never false-match.
        if not is_data_ctype and len(body) < 1000:
            decision = _classify_message(body)
            if decision == "auth_token":
                raise TokenExpiredError(_TOKEN_EXPIRED_MSG)
            if decision == "wait" and attempt < _retries:
                m = _WAIT_RE.search(body)
                wait = int(m.group(1)) if m else 30
                log.info("Rate limited — waiting %ds (attempt %d)", wait, attempt + 1)
                time.sleep(wait + 2)
                continue
            if decision == "transient" and attempt < _retries:
                log.info("StatsPlus data not ready — retrying (attempt %d)", attempt + 1)
                time.sleep(15)
                continue
        return body
    return body


_MAX_REPEAT_PARAMS = 25      # StatsPlus wiki cap for repeatable year/lid params


def _encode_params(params: Optional[dict[str, Any]]) -> str:
    """Encode query params, expanding non-string sequences into repeated keys."""
    if not params:
        return ""
    pairs: list[tuple[str, str]] = []
    for k, v in params.items():
        if v is None:
            continue
        if isinstance(v, Sequence) and not isinstance(v, (str, bytes)):
            for item in v:
                if item is not None:
                    pairs.append((k, str(item)))
        else:
            pairs.append((k, str(v)))
    return urlencode(pairs)


def _get(path: str, params: Optional[dict[str, Any]] = None) -> str:
    qs = _encode_params(params)
    url = f"{_base_url()}{path}" + (f"?{qs}" if qs else "")
    # Serve an identical render-paced payload from the per-refresh memo rather
    # than paying another 62s window. Keyed on the URL (auth is sent via the
    # Authorization: Bearer header inside _fetch, not in the URL). Only
    # render paths are eligible, and only while a cache scope is active.
    cacheable = (_render_cache is not None and _render_path(url)
                 and not any(p in url for p in _UNCACHED_PATHS))
    if cacheable:
        hit = _render_cache.get(url)  # type: ignore[union-attr]
        if hit is not None:
            log.info("Reusing cached render payload (%s)", path.strip("/"))
            return hit
    result = str(_fetch(url))
    if cacheable:
        _render_cache[url] = result  # type: ignore[index]
    return result


def _coerce(v: Any) -> Any:
    """CSV cell to int, else float, else the string unchanged."""
    try:
        return int(v)
    except (ValueError, TypeError):
        try:
            return float(v)
        except (ValueError, TypeError):
            return v


def _parse_csv(text: str) -> list[dict[str, Any]]:
    if not text.strip():
        return []
    return [{k: _coerce(v) for k, v in row.items()}
            for row in csv.DictReader(io.StringIO(text))]


def _csv(path: str, params: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    return _parse_csv(_get(path, params))


def _json(path: str, params: Optional[dict[str, Any]] = None) -> Any:
    return json.loads(_get(path, params))


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

def get_players(retired: Optional[int] = None) -> list[dict[str, Any]]:
    """Fetch all players in the league.

    Args:
        retired: Pass 0 to exclude retired players (a documented `/players`
            filter added July 2026). None omits the param (all players).
    """
    return _csv("/players/", {"retired": retired})


def _normalize_repeat(
    val: Optional[Union[int, Sequence[int]]],
) -> tuple[bool, list[Optional[Any]]]:
    """Normalize a scalar or sequence repeatable param into chunks of <= _MAX_REPEAT_PARAMS.

    Returns ``(is_empty_sequence, chunks)``. When the caller explicitly passes an
    empty sequence (e.g. ``year=[]``), returns ``(True, [])`` so callers skip HTTP I/O.
    """
    if val is None:
        return False, [None]
    if isinstance(val, Sequence) and not isinstance(val, (str, bytes)):
        items = [x for x in val if x is not None]
        if not items:
            return True, []
        return False, [
            items[i : i + _MAX_REPEAT_PARAMS]
            for i in range(0, len(items), _MAX_REPEAT_PARAMS)
        ]
    return False, [val]


def _batched_csv(
    path: str,
    *,
    year: Optional[Union[int, Sequence[int]]] = None,
    lid: Optional[Union[int, Sequence[int]]] = None,
    extra: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Fetch a CSV endpoint supporting repeatable ``year`` and ``lid`` params (chunked <= 25)."""
    y_empty, y_chunks = _normalize_repeat(year)
    l_empty, l_chunks = _normalize_repeat(lid)
    if y_empty or l_empty:
        return []
    out: list[dict[str, Any]] = []
    base = extra or {}
    for yc in y_chunks:
        for lc in l_chunks:
            params: dict[str, Any] = {"year": yc}
            params.update(base)
            params["lid"] = lc
            out.extend(_csv(path, params))
    return out


def get_player_batting_stats(
    year: Optional[Union[int, Sequence[int]]] = None,
    pid: Optional[int] = None,
    split: Optional[int] = None,
    lid: Optional[Union[int, Sequence[int]]] = None,
    level: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Fetch player batting stats (supports repeatable ``year`` and ``lid``, chunked <= 25)."""
    return _batched_csv(
        "/playerbatstatsv2/",
        year=year,
        lid=lid,
        extra={"pid": pid, "split": split, "level": level},
    )


def get_player_pitching_stats(
    year: Optional[Union[int, Sequence[int]]] = None,
    pid: Optional[int] = None,
    split: Optional[int] = None,
    lid: Optional[Union[int, Sequence[int]]] = None,
    level: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Fetch player pitching stats (supports repeatable ``year`` and ``lid``, chunked <= 25)."""
    return _batched_csv(
        "/playerpitchstatsv2/",
        year=year,
        lid=lid,
        extra={"pid": pid, "split": split, "level": level},
    )


def get_player_fielding_stats(
    year: Optional[Union[int, Sequence[int]]] = None,
    pid: Optional[int] = None,
    split: Optional[int] = None,
    lid: Optional[Union[int, Sequence[int]]] = None,
    level: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Fetch player fielding stats (supports repeatable ``year`` and ``lid``, chunked <= 25)."""
    return _batched_csv(
        "/playerfieldstatsv2/",
        year=year,
        lid=lid,
        extra={"pid": pid, "split": split, "level": level},
    )


def get_contracts() -> list[dict[str, Any]]:
    """Fetch all active contracts."""
    return _csv("/contract/")


def get_contract_extensions() -> list[dict[str, Any]]:
    """Fetch pending contract extensions."""
    return _csv("/contractextension/")


def get_teams() -> list[dict[str, Any]]:
    """Fetch all teams."""
    return _csv("/teams/")


def get_date() -> str:
    """Fetch current in-game date."""
    return _get("/date/").strip()


def _redact_token(text: str, token: str) -> str:
    if token and token in text:
        return text.replace(token, "[redacted]")
    return text


def tokencheck(slug: str, token: str) -> tuple[bool, str]:
    """Validate a StatsPlus API token against a league.

    Uses the documented /tokencheck endpoint with Authorization: Bearer header
    (https://wiki.statsplus.net/web-tools/statsplus-api): returns the team ID
    (plain text) on success, or HTTP 400/401 with "Invalid Token" / "Token expired".

    Args:
        slug: League URL slug (e.g. "emlb").
        token: The per-team API token to validate.

    Returns:
        (ok, detail). On success ``ok`` is True and ``detail`` is the team ID.
        On failure ``ok`` is False and ``detail`` is a human-readable reason.
    """
    if not token:
        return False, "No token provided"
    url = f"https://statsplus.net/{slug}/api/tokencheck/"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "text/plain",
            "User-Agent": _USER_AGENT,
            "Authorization": f"Bearer {token}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_FETCH_TIMEOUT) as r:
            body = r.read().decode("utf-8", errors="replace").strip()
        # Success is a team ID; guard against HTTP-200 message bodies too.
        decision = _classify_message(body)
        if decision == "auth_token":
            return False, "Token expired or invalid"
        return True, body
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", errors="replace").strip() or f"HTTP {e.code}"
        except Exception:
            detail = f"HTTP {e.code}"
        return False, _redact_token(detail, token)
    except Exception as e:
        return False, _redact_token(str(e), token)


def refresh_token(
    slug: Optional[str] = None,
    token: Optional[str] = None,
) -> tuple[str, str, bool]:
    """Call POST /tokenrefresh/ to rotate a still-valid StatsPlus API token.

    Tokens under 7 days old return unchanged (``rotated=False``). When
    ``rotated=True``, the old token is invalidated immediately on StatsPlus, so
    callers must persist the returned token before making further requests.

    Args:
        slug: League URL slug. Defaults to resolved credentials.
        token: Current valid API token. Defaults to resolved credentials.

    Returns:
        ``(new_token, expires, rotated)`` where ``expires`` is a UTC ISO string
        (or empty string if absent).

    Raises:
        TokenExpiredError: Token is already expired, unknown, or rejected (401).
        urllib.error.HTTPError: Other HTTP error (e.g. 405).
        ValueError: Malformed or non-JSON response.
    """
    global _token
    if not slug or not token:
        res_slug, res_tok = _resolve_creds()
        slug = slug or res_slug
        token = token or res_tok

    url = f"https://statsplus.net/{slug}/api/tokenrefresh/"
    req = urllib.request.Request(
        url,
        data=b"",
        method="POST",
        headers={
            "Accept": "application/json",
            "User-Agent": _USER_AGENT,
            "Authorization": f"Bearer {token}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_FETCH_TIMEOUT) as r:
            body = r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise TokenExpiredError(_TOKEN_EXPIRED_MSG) from e
        raise

    try:
        data = json.loads(body)
    except json.JSONDecodeError as e:
        if _classify_message(body) == "auth_token":
            raise TokenExpiredError(_TOKEN_EXPIRED_MSG) from e
        raise ValueError("Invalid /tokenrefresh response") from e

    if not isinstance(data, dict):
        raise ValueError("Invalid /tokenrefresh response")
    raw_tok = data.get("token")
    if not isinstance(raw_tok, str) or not raw_tok.strip():
        raise ValueError("Invalid /tokenrefresh response: missing token")

    new_tok = raw_tok.strip()
    expires = str(data.get("expires") or "")
    rotated = bool(data.get("rotated", False))
    if rotated and _token == token:
        _token = new_tok
    return new_tok, expires, rotated


def get_exports() -> Any:
    """Check available data exports."""
    return _json("/exports/")


def get_team_batting_stats(
    year: Optional[int] = None,
    split: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Fetch team-level batting stats."""
    return _csv("/teambatstats/", {"year": year, "split": split})


def get_team_pitching_stats(
    year: Optional[int] = None,
    split: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Fetch team-level pitching stats."""
    return _csv("/teampitchstats/", {"year": year, "split": split})


def get_draft(lid: Optional[int] = None, all_picks: bool = False) -> list[dict[str, Any]]:
    """Fetch draft data.

    Args:
        lid: Optional league ID.
        all_picks: When True, passes ``all=1`` to return the complete draft order
            including unmade and traded picks (added May 2026).
    """
    params: dict[str, Any] = {"lid": lid}
    if all_picks:
        params["all"] = 1
    return _csv("/draftv2/", params)


def get_draft_pool(lid: Optional[int] = None) -> list[dict[str, Any]]:
    """Fetch remaining undrafted players in the current draft pool.

    With a team token on leagues using draft demands, rows also carry the
    player's signing bonus demand.
    """
    return _csv("/draftpool/", {"lid": lid})


def get_finances(
    year: Optional[Union[int, Sequence[int]]] = None,
    lid: Optional[Union[int, Sequence[int]]] = None,
) -> list[dict[str, Any]]:
    """Fetch team finances (payroll, budget, cash, revenue, expenses, market, fan interest).

    Supports repeatable ``year`` and ``lid`` (chunked <= 25 per request).
    """
    return _batched_csv("/finances/", year=year, lid=lid)


def get_game_history(
    year: Optional[Union[int, Sequence[int]]] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    lid: Optional[Union[int, Sequence[int]]] = None,
) -> list[dict[str, Any]]:
    """Fetch game results (supports repeatable ``year``, ``start``/``end`` ISO dates, and ``lid``)."""
    return _batched_csv(
        "/gamehistory/",
        year=year,
        lid=lid,
        extra={"start": start, "end": end},
    )


_MSG_ATBATS_NOT_IMPORTED = "at-bat data has not been imported"


def iter_atbats(strict: bool = False) -> Iterator[dict[str, Any]]:
    """Stream current-season per-plate-appearance rows from ``/atbats/`` (token-only).

    Same rows and coercion as ``get_atbats()``, yielded one at a time so a caller can store them in chunks
    instead of holding a whole season (hundreds of thousands of dicts) in memory. The request is sent when the
    generator is first advanced. Yields nothing when the league has no at-bat data (the "has not been imported"
    message, a header-only CSV or an empty body).

    ``strict=True`` raises ``ValueError`` for any body that is neither the "not imported" message nor a CSV with an
    ``id`` column (an empty 204 body, a login or error page), so a caller can tell a genuine empty answer from a
    failed request.

    The endpoint allows about 1 request per 60 s per team, so ``/atbats`` shares the render pacing window, and the
    payload is never memoized.
    """
    body = _get("/atbats/")
    if _MSG_ATBATS_NOT_IMPORTED in body[:200].lower():
        return
    if not body.strip():
        if strict:
            raise ValueError("empty /atbats response")
        return
    reader = csv.DictReader(io.StringIO(body))
    if strict and "id" not in (reader.fieldnames or []):
        raise ValueError("unrecognized /atbats response (no id column)")
    for row in reader:
        yield {k: _coerce(v) for k, v in row.items()}


def get_atbats() -> list[dict[str, Any]]:
    """Fetch current-season per-plate-appearance play-by-play as a list (see ``iter_atbats``).

    One row per PA for the whole league (columns and units in
    ``docs/client_reference.md``). Returns ``[]`` when the league has no at-bat
    data. Prefer ``iter_atbats()`` for a full season.
    """
    return list(iter_atbats())


def get_lgdata() -> Any:
    """League structure: leagues, subleagues, divisions, teams, standings."""
    return _json("/lgdata/")


def get_tradeblock() -> Any:
    """Player IDs on the trade block."""
    return _json("/tradeblock/")


def get_ballparks(lid: Optional[int] = None) -> Any:
    """Park factors for all ballparks."""
    return _json("/ballparks/", {"lid": lid})


def validate_iso_date(date_str: str) -> str:
    """Validate YYYY-MM-DD calendar date string for historical /ratings?date= requests."""
    from datetime import date as _date

    s = date_str.strip()
    if len(s) != 10 or s[4] != "-" or s[7] != "-":
        raise ValueError(f"Invalid ratings date {date_str!r}: expected YYYY-MM-DD.")
    try:
        _date.fromisoformat(s)
    except ValueError as exc:
        raise ValueError(f"Invalid ratings date {date_str!r}: expected YYYY-MM-DD.") from exc
    return s


_validate_iso_date = validate_iso_date


def start_ratings_export(date: Optional[str] = None, osa: bool = False) -> str:
    """Kick off the ratings export and return the poll URL.

    Current `/ratings` is rate-limited to once per 5 minutes per team; historical
    `/ratings?date=YYYY-MM-DD` renders are limited to once per 15 minutes per team.
    Short waits are slept through; longer cooldowns raise RateLimitedError so
    callers can back off cleanly. A 'ratings are being updated' body is retried
    (3 attempts, 20s apart, 40s of waiting), then raises RatingsUpdatingError.
    5xx retries happen inside _fetch on their own per-call budget (3 retries, 50s),
    and each of the 3 attempts calls _fetch. Worst case is therefore about
    3 x 50s + 40s = 190s of waiting, or about 3 x 180s + 40s = 580s if the server
    sends Retry-After at the 60s cap.
    """
    _RATINGS_MAX_BLOCKING_WAIT = 45
    _RATINGS_UPDATING_WAIT = 20  # seconds; 3 attempts -> 40s of waiting
    q_parts: list[str] = []
    if date is not None:
        q_parts.append(f"date={validate_iso_date(date)}")
    if osa:
        q_parts.append("osa=1")
    url = f"{_base_url()}/ratings/" + (f"?{'&'.join(q_parts)}" if q_parts else "")
    cooldown_label = "15 minutes" if date is not None else "5 minutes"
    resp = ""
    for attempt in range(3):
        resp = _fetch(url, _retries=0)
        m = _WAIT_RE.search(resp)
        if m:
            secs = int(m.group(1))
            if secs <= _RATINGS_MAX_BLOCKING_WAIT and attempt < 2:
                log.info("ratings: rate limited — waiting %ds...", secs)
                time.sleep(secs + 2)
                continue
            raise RateLimitedError(
                secs,
                f"StatsPlus limits ratings pulls to once per {cooldown_label} per team. "
                f"Try again in about {secs} seconds.")
        if _classify_message(resp) == "transient":
            if attempt < 2:
                log.info("ratings: StatsPlus is updating ratings — waiting %ds...",
                         _RATINGS_UPDATING_WAIT)
                time.sleep(_RATINGS_UPDATING_WAIT)
                continue
            raise RatingsUpdatingError()
        break
    match = re.search(r"https?://\S+", resp)
    if not match:
        raise ValueError(f"Unexpected /ratings/ response: {resp}")
    return match.group(0).rstrip(".)")


def get_ratings(
    player_ids: Optional[list[int]] = None,
    poll_url: Optional[str] = None,
    skip_initial_wait: bool = False,
    date: Optional[str] = None,
    osa: bool = False,
) -> list[dict[str, Any]]:
    """Fetch and parse player ratings (triggers export if needed).

    This is a long-running operation (~30-90 seconds) due to API export time.

    Args:
        player_ids: Optional filter to specific player IDs.
        poll_url: Pre-existing export URL (skip triggering new export).
        skip_initial_wait: Skip the initial 30s wait (for retries).
        date: Optional historical ``YYYY-MM-DD`` snapshot date (past-date export
            includes ``AsOf`` column and retired players active on that date).
        osa: When True, request OSA ratings (``osa=1``).

    Returns:
        List of player rating dicts with corrected column names.
    """
    if date is not None:
        date = validate_iso_date(date)
    if poll_url is None:
        poll_url = (
            start_ratings_export(date=date, osa=osa)
            if (date is not None or osa)
            else start_ratings_export()
        )

    if not skip_initial_wait:
        log.info("ratings: waiting 30s for export...")
        time.sleep(30)

    # A poll URL's request ID can expire server-side if the rest of the refresh
    # ran long (deep retro leagues with many rate-limited historical pulls can
    # take 30-40 min, well past the export's validity window). When that happens
    # the endpoint returns "The request ID is no longer valid..." rather than
    # CSV — detect it and re-request a fresh export once, instead of silently
    # returning 0 rows (which wipes downstream evaluation).
    reexported = False
    for attempt in range(20):
        text = _fetch(poll_url)
        if "no longer valid" in text or "request again" in text:
            if reexported:
                raise RuntimeError(
                    "Ratings export request ID expired twice — the refresh is "
                    "running too long for the export to stay valid.")
            log.warning("ratings: export request ID expired — re-requesting a "
                        "fresh export")
            poll_url = (
                start_ratings_export(date=date, osa=osa)
                if (date is not None or osa)
                else start_ratings_export()
            )
            reexported = True
            time.sleep(30)
            continue
        if "still in progress" not in text and not text.startswith("Request received"):
            text = _fix_ratings_header(text)
            rows = _parse_csv(text)
            log.info("ratings: parsed %d rows from %d bytes", len(rows), len(text))
            if not rows:
                first_500 = text[:500].replace("\n", "\\n")
                log.warning("ratings: empty parse — first 500 chars: %s", first_500)
            if player_ids:
                id_set = set(player_ids)
                rows = [r for r in rows if r.get("ID") in id_set]
            return rows
        log.info("ratings: not ready, waiting 15s... (attempt %d)", attempt + 1)
        time.sleep(15)

    raise TimeoutError("Ratings export timed out after ~5 minutes.")


# ---------------------------------------------------------------------------
# Ratings header repair
# ---------------------------------------------------------------------------

_RATINGS_EXPECTED_113 = (
    "ID,Name,Pos,League,Team,Org,LgLvl,Age,Height,Bats,Throws,"
    "Cntct,Gap,Pow,Eye,Ks,Cntct_R,Gap_R,Pow_R,Eye_R,Ks_R,"
    "Cntct_L,Gap_L,Pow_L,Eye_L,Ks_L,PotCntct,PotGap,PotPow,PotEye,PotKs,"
    "IFR,IFE,IFA,TDP,OFR,OFE,OFA,CBlk,CArm,CFrm,"
    "P,C,1B,2B,3B,SS,LF,CF,RF,PotP,PotC,Pot1B,Pot2B,Pot3B,PotSS,PotLF,PotCF,PotRF,"
    "Speed,StlRt,Steal,Run,SacBunt,BuntHit,"
    "Stf,Mov,Ctrl,Stf_R,Mov_R,Ctrl_R,Stf_L,Mov_L,Ctrl_L,"
    "PotStf,PotMov,PotCtrl,Vel,GB,Stm,Hold,"
    "Fst,Snk,Cutt,Crv,Sld,Chg,Splt,Frk,CirChg,Scr,Kncrv,Knbl,"
    "PotFst,PotSnk,PotCutt,PotCrv,PotSld,PotChg,PotSplt,PotFrk,"
    "PotCirChg,PotScr,PotKncrv,PotKnbl,"
    "Int,WrkEthic,Greed,Loy,Lead,Acc,Ovr,Pot"
).split(",")

_RATINGS_EXPECTED_126 = (
    "ID,Name,Pos,League,Team,Org,LgLvl,Age,Height,Bats,Throws,"
    "Cntct,Gap,Pow,Eye,Ks,BABIP,Cntct_R,Gap_R,Pow_R,Eye_R,Ks_R,BABIP_R,"
    "Cntct_L,Gap_L,Pow_L,Eye_L,Ks_L,BABIP_L,PotCntct,PotGap,PotPow,PotEye,PotKs,PotBABIP,"
    "IFR,IFE,IFA,TDP,OFR,OFE,OFA,CBlk,CArm,CFrm,"
    "P,C,1B,2B,3B,SS,LF,CF,RF,PotP,PotC,Pot1B,Pot2B,Pot3B,PotSS,PotLF,PotCF,PotRF,"
    "Speed,StlRt,Steal,Run,SacBunt,BuntHit,"
    "Stf,Mov,HRA,PBABIP,Ctrl,Stf_R,Mov_R,HRA_R,PBABIP_R,"
    "Ctrl_R,Stf_L,Mov_L,HRA_L,PBABIP_L,Ctrl_L,"
    "PotStf,PotMov,PotHRA,PotPBABIP,PotCtrl,Vel,GB,Stm,Hold,"
    "Fst,Snk,Cutt,Crv,Sld,Chg,Splt,Frk,CirChg,Scr,Kncrv,Knbl,"
    "PotFst,PotSnk,PotCutt,PotCrv,PotSld,PotChg,PotSplt,PotFrk,"
    "PotCirChg,PotScr,PotKncrv,PotKnbl,"
    "Int,WrkEthic,Greed,Loy,Lead,Prone,Acc,Ovr,Pot"
).split(",")

# Newer OOTP export (127 cols). Drops Ovr, Pot, Prone — leagues that don't
# surface OVR/POT (e.g. PPL) never populated these anyway. Adds GBType, FBType,
# PotVel, ArmSlot. The three Ctrl columns are already correctly labeled.
_RATINGS_EXPECTED_127 = (
    "ID,Name,Pos,League,Team,Org,LgLvl,Age,Height,Bats,Throws,"
    "Cntct,Gap,Pow,Eye,Ks,BABIP,Cntct_R,Gap_R,Pow_R,Eye_R,Ks_R,BABIP_R,"
    "Cntct_L,Gap_L,Pow_L,Eye_L,Ks_L,BABIP_L,PotCntct,PotGap,PotPow,PotEye,PotKs,PotBABIP,"
    "IFR,IFE,IFA,TDP,OFR,OFE,OFA,CBlk,CArm,CFrm,"
    "P,C,1B,2B,3B,SS,LF,CF,RF,PotP,PotC,Pot1B,Pot2B,Pot3B,PotSS,PotLF,PotCF,PotRF,"
    "Speed,StlRt,Steal,Run,SacBunt,BuntHit,GBType,FBType,"
    "Stf,Mov,HRA,PBABIP,Ctrl,Stf_R,Mov_R,HRA_R,PBABIP_R,"
    "Ctrl_R,Stf_L,Mov_L,HRA_L,PBABIP_L,Ctrl_L,"
    "PotStf,PotMov,PotHRA,PotPBABIP,PotCtrl,Vel,PotVel,ArmSlot,GB,Stm,Hold,"
    "Fst,Snk,Cutt,Crv,Sld,Chg,Splt,Frk,CirChg,Scr,Kncrv,Knbl,"
    "PotFst,PotSnk,PotCutt,PotCrv,PotSld,PotChg,PotSplt,PotFrk,"
    "PotCirChg,PotScr,PotKncrv,PotKnbl,"
    "Int,WrkEthic,Greed,Loy,Lead,Acc"
).split(",")

_RATINGS_KNOWN_FORMATS: dict[int, list[str]] = {
    113: _RATINGS_EXPECTED_113,
    126: _RATINGS_EXPECTED_126,
    127: _RATINGS_EXPECTED_127,
}


# Exports seen since 2026-12 (logged by the warning below as additions to a known layout, nothing removed), known by
# their column SET: the refresh logs record which columns were added, not their order, and rows are read by column
# name (csv.DictReader), so a set match is what matters; a renamed or dropped column still warns.
_RATINGS_KNOWN_SETS: dict[int, frozenset[str]] = {
    118: frozenset(_RATINGS_EXPECTED_113) | {"ArmSlot", "FBType", "G/F", "GBType", "PotVel"},
    128: frozenset(_RATINGS_EXPECTED_127) | {"G/F"},
    131: frozenset(_RATINGS_EXPECTED_127) | {"G/F", "Ovr", "Pot", "Prone"},
}


def _fix_ratings_header(text: str) -> str:
    """Fix known API header issues and validate against expected columns."""
    lines = text.split("\n", 1)
    if len(lines) < 2:
        return text

    cols = lines[0].split(",")

    # Find the three Ctrl columns
    has_plain_ctrl = "Ctrl" in cols
    ctrl_r_idx: Optional[int] = None
    ctrl_l_indices: list[int] = []
    for i, c in enumerate(cols):
        if c == "Ctrl_R":
            ctrl_r_idx = i
        elif c == "Ctrl_L":
            ctrl_l_indices.append(i)

    # Only repair the mislabeled legacy header. Newer exports label the three
    # Ctrl columns correctly; if a plain "Ctrl" is already present the header is
    # well-formed and the rename would corrupt it.
    if has_plain_ctrl:
        pass  # already correct — no repair needed
    elif ctrl_r_idx is not None and len(ctrl_l_indices) >= 2:
        cols[ctrl_r_idx] = "Ctrl"
        cols[ctrl_l_indices[0]] = "Ctrl_R"
    elif ctrl_r_idx is not None and len(ctrl_l_indices) == 1:
        cols[ctrl_r_idx] = "Ctrl"
        cols[ctrl_l_indices[0]] = "Ctrl_R"
    elif len(ctrl_l_indices) >= 2:
        cols[ctrl_l_indices[1]] = "Ctrl"

    header = ",".join(cols)

    # Validate against known formats (historical /ratings?date= exports include an
    # additive "AsOf" column — ignore it during layout validation while preserving
    # it in the returned CSV header so callers can inspect row["AsOf"]).
    actual = [c for c in header.split(",") if c != "AsOf"]
    expected = _RATINGS_KNOWN_FORMATS.get(len(actual))
    if expected and actual != expected:
        diff = [(i, e, a) for i, (e, a) in enumerate(zip(expected, actual)) if e != a]
        log.warning(
            "Ratings CSV header: %d columns match count but %d differ: %s",
            len(actual), len(diff), diff[:5],
        )
    elif not expected and _RATINGS_KNOWN_SETS.get(len(actual)) == frozenset(actual):
        pass  # a known newer export (same columns, read by name)
    elif not expected:
        closest = min(_RATINGS_KNOWN_FORMATS.values(), key=lambda f: abs(len(f) - len(actual)))
        added = set(actual) - set(closest)
        removed = set(closest) - set(actual)
        parts: list[str] = []
        if added:
            parts.append(f"new columns: {sorted(added)}")
        if removed:
            parts.append(f"removed columns: {sorted(removed)}")
        parts.append(f"column count {len(actual)} (known: {sorted(_RATINGS_KNOWN_FORMATS.keys())})")
        log.warning("Ratings CSV header changed — %s", "; ".join(parts))

    lines[0] = header
    return "\n".join(lines)
