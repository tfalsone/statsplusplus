"""Privacy-safe diagnostic formatting and GitHub issue helpers for in-app feedback (#122).

Pure domain & subprocess adapter layer — no Flask imports, no DB writes.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

FEEDBACK_REPO = "tfalsone/statsplusplus"

ALLOWED_KINDS: tuple[str, ...] = ("bug", "enhancement", "question")
ALLOWED_PRIORITIES: tuple[str, ...] = (
    "priority:P1",
    "priority:P2",
    "priority:P3",
    "priority:future",
)
ALLOWED_AREAS: tuple[str, ...] = (
    "area:web-ui",
    "area:model",
    "area:data",
    "area:ops",
    "area:cli",
)

MAX_TITLE_LEN = 200
MAX_DESCRIPTION_LEN = 10_000
MAX_LOG_LINES = 80
MAX_LOG_CHARS = 6_000
DEFAULT_MAX_URL_LEN = 6_000

_BEARER_RE = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{6,}")
_AUTH_HDR_RE = re.compile(r"(?i)\b((?:Proxy-)?Authorization\s*:\s*)([^\r\n]+)")
_COOKIE_HDR_RE = re.compile(r"(?i)\b((?:Set-)?Cookie\s*:\s*)([^\r\n]+)")
_QUERY_SECRET_RE = re.compile(
    r"(?i)((?:^|[?&])(?:token|auth|key|secret|api_key|access_token)=)[^&\s\"'<>]+"
)
_KV_SECRET_RE = re.compile(
    r'(?i)(\b(?:statsplus_token|flask_secret_key|webhook_url|api_key|access_token|token|secret|auth|key)["\']?\s*[:=]\s*["\']?)(?!\[REDACTED\])[^\s"\',;}\&<>]+'
)
_DISCORD_WEBHOOK_RE = re.compile(
    r"https?://(?:discord\.com|discordapp\.com)/api/webhooks/[^\s\"'<>]+"
)
_GH_TOKEN_RE = re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{12,}\b|\bgithub_pat_[A-Za-z0-9_]{12,}\b")
_POSIX_HOME_RE = re.compile(r"(?:/home|/Users)/[^/\s\"'<>]+/")
_WIN_HOME_BS_RE = re.compile(r"(?i)[A-Z]:\\Users\\[^\\\s\"'<>]+\\")
_WIN_HOME_FS_RE = re.compile(r"(?i)[A-Z]:/Users/[^/\s\"'<>]+/")


def scrub_text(text: str, *, extra_secrets: Sequence[str] = ()) -> str:
    """Redact credentials, tokens, webhooks, cookies, and local user home paths."""
    if not text:
        return ""
    out = text
    for secret in extra_secrets:
        s = secret.strip() if isinstance(secret, str) else ""
        if len(s) >= 8:
            out = out.replace(s, "[REDACTED]")
    out = _DISCORD_WEBHOOK_RE.sub("[REDACTED_WEBHOOK]", out)
    out = _GH_TOKEN_RE.sub("[REDACTED_GH_TOKEN]", out)
    out = _AUTH_HDR_RE.sub(r"\1[REDACTED]", out)
    out = _COOKIE_HDR_RE.sub(r"\1[REDACTED]", out)
    out = _BEARER_RE.sub(r"\1[REDACTED]", out)
    out = _QUERY_SECRET_RE.sub(r"\1[REDACTED]", out)
    out = _KV_SECRET_RE.sub(r"\1[REDACTED]", out)
    out = _POSIX_HOME_RE.sub("<HOME>/", out)
    out = _WIN_HOME_BS_RE.sub(r"<HOME>\\", out)
    out = _WIN_HOME_FS_RE.sub("<HOME>/", out)
    return out


def infer_area_label(path: str) -> str:
    """Infer default GitHub area label from the current web route path."""
    p = (path or "").strip()
    if p.startswith("/api/"):
        return "area:data"
    return "area:web-ui"


def _check_label_str(val: Any, name: str) -> str:
    if val is None:
        return ""
    if not isinstance(val, str):
        raise ValueError(f"Expected string for {name} label.")
    return val.strip()


def filter_labels(
    kind: Any,
    priority: Any,
    area: Any,
    *,
    dev_mode: bool,
) -> list[str]:
    """Validate labels against allowlists; strip priority/area when dev_mode is False."""
    labels: list[str] = []
    k = _check_label_str(kind, "kind")
    if k:
        if k not in ALLOWED_KINDS:
            raise ValueError(f"Unsupported kind label: {k!r}")
        labels.append(k)
    if dev_mode:
        pr = _check_label_str(priority, "priority")
        if pr:
            if pr not in ALLOWED_PRIORITIES:
                raise ValueError(f"Unsupported priority label: {pr!r}")
            labels.append(pr)
        ar = _check_label_str(area, "area")
        if ar:
            if ar not in ALLOWED_AREAS:
                raise ValueError(f"Unsupported area label: {ar!r}")
            labels.append(ar)
    return labels


def _bound_log_tail(log_tail: str) -> str:
    if not log_tail:
        return ""
    lines = log_tail.splitlines()[-MAX_LOG_LINES:]
    joined = "\n".join(lines)
    if len(joined) > MAX_LOG_CHARS:
        joined = joined[-MAX_LOG_CHARS:]
    return joined


def build_issue_markdown(
    description: str,
    context: Mapping[str, Any],
    include_flags: Mapping[str, Any],
    log_tail: str,
    *,
    dev_mode: bool,
    extra_secrets: Sequence[str] = (),
) -> str:
    """Build sanitized GitHub issue markdown body from user input and diagnostic context."""
    body_parts: list[str] = [scrub_text(description.strip(), extra_secrets=extra_secrets)]

    inc_page = bool(include_flags.get("page", True))
    inc_app = bool(include_flags.get("app_league", True))
    inc_js = bool(include_flags.get("js_errors", True))
    inc_log = bool(include_flags.get("log", True))

    diag_lines: list[str] = []
    if inc_page:
        raw_page = context.get("page")
        page: Mapping[str, Any] = raw_page if isinstance(raw_page, Mapping) else {}
        raw_path = str(page.get("path") or "/")
        raw_query = str(page.get("query") or "").lstrip("?")
        combined_route = f"{raw_path}?{raw_query}" if raw_query else raw_path
        route_clean = scrub_text(combined_route, extra_secrets=extra_secrets)
        tab = scrub_text(str(page.get("active_tab") or ""), extra_secrets=extra_secrets)
        vp = scrub_text(str(page.get("viewport") or ""), extra_secrets=extra_secrets)
        extras = [p for p in (f"tab: `{tab}`" if tab else "", f"viewport: `{vp}`" if vp else "") if p]
        diag_lines.append(f"- **Route:** `{route_clean}`" + (f" ({', '.join(extras)})" if extras else ""))

    if inc_app:
        app_ver = scrub_text(str(context.get("app_version") or "unknown"), extra_secrets=extra_secrets)
        py_ver = scrub_text(str(context.get("python_version") or "unknown"), extra_secrets=extra_secrets)
        git_sha = scrub_text(str(context.get("git_sha") or ""), extra_secrets=extra_secrets) if dev_mode else ""
        sha_part = f" (`{git_sha}`)" if git_sha else ""
        diag_lines.append(f"- **App:** Stats++ `v{app_ver}`{sha_part} · Python `{py_ver}`")

        raw_lg = context.get("league")
        lg: Mapping[str, Any] = raw_lg if isinstance(raw_lg, Mapping) else {}
        lg_bits: list[str] = []
        if lg.get("ratings_scale"):
            lg_bits.append(f"scale `{scrub_text(str(lg['ratings_scale']), extra_secrets=extra_secrets)}`")
        if lg.get("perpetual_arb") is not None:
            lg_bits.append(f"`perpetual_arb={str(bool(lg['perpetual_arb'])).lower()}`")
        if lg.get("game_date"):
            lg_bits.append(f"`game_date={scrub_text(str(lg['game_date']), extra_secrets=extra_secrets)}`")
        if lg.get("eval_date"):
            lg_bits.append(f"`eval_date={scrub_text(str(lg['eval_date']), extra_secrets=extra_secrets)}`")
        if lg.get("model_epoch") is not None:
            lg_bits.append(f"`model_epoch={lg['model_epoch']}`")
        diag_lines.append(f"- **League:** {', '.join(lg_bits) if lg_bits else 'unavailable'}")

    if inc_js:
        raw_errs = context.get("js_errors")
        errs = [scrub_text(str(e), extra_secrets=extra_secrets) for e in raw_errs[:10]] if isinstance(raw_errs, list) else []
        if errs:
            diag_lines.append("- **Client JS errors:**")
            for err in errs:
                diag_lines.append(f"  - `{err[:300]}`")
        else:
            diag_lines.append("- **Client JS errors:** none")

    if diag_lines:
        body_parts.append("---\n### Diagnostic Context\n" + "\n".join(diag_lines))

    if inc_log:
        bounded = _bound_log_tail(scrub_text(log_tail or "", extra_secrets=extra_secrets))
        if bounded:
            body_parts.append(
                "<details>\n<summary>Recent app log (redacted)</summary>\n\n```\n"
                + bounded
                + "\n```\n</details>"
            )

    return "\n\n".join(p for p in body_parts if p).strip()


def build_github_new_issue_url(
    title: str,
    body: str,
    labels: Sequence[str],
    *,
    repo: str = FEEDBACK_REPO,
    max_url_len: int = DEFAULT_MAX_URL_LEN,
) -> tuple[str, bool]:
    """Build a bounded prefilled GitHub new-issue URL; returns (url, was_truncated)."""
    base = f"https://github.com/{repo}/issues/new?"
    clean_labels = ",".join(lbl for lbl in labels if lbl)

    def _encode(b: str) -> str:
        params: dict[str, str] = {"title": title, "body": b}
        if clean_labels:
            params["labels"] = clean_labels
        return base + urlencode(params)

    full_url = _encode(body)
    if len(full_url) <= max_url_len:
        return full_url, False

    notice = "\n\n_(Truncated to fit GitHub URL limit — use Copy Markdown in Stats++ to paste the full log.)_"
    lo, hi = 0, len(body)
    best = _encode(notice.strip())
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = _encode(body[:mid].rstrip() + notice)
        if len(candidate) <= max_url_len:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    return best, True


def check_gh_available(*, timeout: float = 3.0) -> tuple[bool, str]:
    """Check whether GitHub CLI (`gh`) is installed and authenticated."""
    try:
        res = subprocess.run(
            ["gh", "auth", "status"],
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
    except FileNotFoundError:
        return False, "gh CLI not installed"
    except subprocess.TimeoutExpired:
        return False, "gh auth check timed out"
    except OSError as exc:
        return False, str(exc)
    if res.returncode == 0:
        return True, "gh ready"
    msg = (res.stderr or res.stdout or "gh not authenticated").strip().splitlines()
    return False, (msg[0][:160] if msg else "gh not authenticated")


def get_git_sha(repo_root: Path, *, timeout: float = 2.0) -> str:
    """Return short HEAD SHA when running from a git checkout, else empty string."""
    try:
        res = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return ""
    return res.stdout.strip() if res.returncode == 0 else ""


def create_github_issue(
    title: str,
    body: str,
    labels: Sequence[str],
    *,
    repo: str = FEEDBACK_REPO,
    timeout: float = 20.0,
) -> tuple[bool, str]:
    """Create a GitHub issue via `gh issue create --body-file -` (shell=False, stdin)."""
    cmd: list[str] = [
        "gh",
        "issue",
        "create",
        "--repo",
        repo,
        f"--title={title}",
        "--body-file",
        "-",
    ]
    for lbl in labels:
        if lbl:
            cmd.extend(["--label", lbl])
    try:
        res = subprocess.run(
            cmd,
            input=body,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
    except FileNotFoundError:
        return False, "gh CLI is not installed on PATH."
    except subprocess.TimeoutExpired:
        return False, "gh issue create timed out."
    except OSError as exc:
        return False, f"Failed to invoke gh: {exc}"
    if res.returncode == 0:
        out = res.stdout.strip().splitlines()
        url = out[-1].strip() if out else ""
        if url.startswith("https://"):
            return True, url
        return True, url or f"https://github.com/{repo}/issues"
    err = (res.stderr or res.stdout or f"gh exited with status {res.returncode}").strip()
    return False, err[:300]
