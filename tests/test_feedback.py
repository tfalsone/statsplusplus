"""Tests for #122 Slice 1: Developer Mode config, feedback sanitization/formatting, and API routes."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


# ── 1. Global Developer Mode config persistence & env override ───────────────


def test_dev_mode_defaults_false_and_persists_preserving_sibling_keys(tmp_path, monkeypatch):
    from statsplusplus.config import league_context as lc

    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPP_DEV_MODE", raising=False)

    assert lc.get_dev_mode() is False
    assert lc.is_dev_mode_env_locked() is False

    # Seed existing app_config.json with sibling keys
    cfg_path = tmp_path / "app_config.json"
    cfg_path.write_text(json.dumps({
        "active_league": "emlb",
        "statsplus_token": "tok_keep_me",
        "flask_secret_key": "sec_keep_me",
    }))

    lc.set_dev_mode(True)
    assert lc.get_dev_mode() is True
    raw = json.loads(cfg_path.read_text())
    assert raw["dev_mode"] is True
    assert raw["active_league"] == "emlb"
    assert raw["statsplus_token"] == "tok_keep_me"
    assert raw["flask_secret_key"] == "sec_keep_me"

    lc.set_dev_mode(False)
    assert lc.get_dev_mode() is False
    assert json.loads(cfg_path.read_text())["dev_mode"] is False


def test_dev_mode_env_override_and_lock(tmp_path, monkeypatch):
    from statsplusplus.config import league_context as lc

    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    lc.set_dev_mode(False)

    monkeypatch.setenv("STATSPP_DEV_MODE", "1")
    assert lc.get_dev_mode() is True
    assert lc.is_dev_mode_env_locked() is True

    lc.set_dev_mode(True)
    monkeypatch.setenv("STATSPP_DEV_MODE", "false")
    assert lc.get_dev_mode() is False
    assert lc.is_dev_mode_env_locked() is True

    # Unrecognized / empty env value falls back to disk config and does not lock
    monkeypatch.setenv("STATSPP_DEV_MODE", "")
    assert lc.is_dev_mode_env_locked() is False
    assert lc.get_dev_mode() is True


# ── 2. Redaction, label allowlist, markdown builder & bounded GitHub URL ─────


def test_scrub_text_redacts_secrets_tokens_webhooks_cookies_and_paths():
    from statsplusplus.utils.feedback import scrub_text

    active_tok = "sp_live_998877665544332211"
    flask_key = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4"
    sample = "\n".join([
        "Authorization: Bearer super_secret_bearer_token_123",
        "2026-12-20 12:00:00 INFO Authorization: Basic dXNlcjpwYXNzMTIz",
        "2026-12-20 12:00:01 DEBUG Cookie: session=log_cookie_val_888",
        "2026-12-20 12:00:02 DEBUG Set-Cookie: session=log_set_cookie_777; HttpOnly",
        '{"token":"json_tok_val_111","secret":"json_sec_val_222","auth":"json_auth_val_333","key":"json_key_val_444"}',
        "GET /api/players/?token=query_secret_999&auth=abc123&key=k999&secret=s999&year=2033",
        f'statsplus_token: "{active_tok}" and bare {active_tok}',
        f'flask_secret_key = "{flask_key}"',
        "Cookie: session=eyJ_cookie_val; other=xyz",
        "Set-Cookie: session=abc999; HttpOnly",
        "https://discord.com/api/webhooks/123456789/AbCdEfGhIjKlMnOp",
        "https://discordapp.com/api/webhooks/987654321/ZyXwVuTsRqPo",
        "ghp_1234567890abcdefghijklmnopqrstuvwxyz",
        "github_pat_11ABC_secretpatvalue999",
        "File /home/alice/projects/statsplusplus/web/app.py line 10",
        "File /Users/bob/Documents/statsplusplus/data/emlb/league.db",
        r"File C:\Users\charlie\statsplusplus\data\statspp.log",
        "File C:/Users/dana/statsplusplus/config.json",
    ])
    cleaned = scrub_text(sample, extra_secrets=(active_tok, flask_key))
    for secret in (
        "super_secret_bearer_token_123",
        "dXNlcjpwYXNzMTIz",
        "log_cookie_val_888",
        "log_set_cookie_777",
        "json_tok_val_111",
        "json_sec_val_222",
        "json_auth_val_333",
        "json_key_val_444",
        "query_secret_999",
        "abc123",
        "k999",
        "s999",
        active_tok,
        flask_key,
        "eyJ_cookie_val",
        "abc999",
        "AbCdEfGhIjKlMnOp",
        "ZyXwVuTsRqPo",
        "ghp_1234567890abcdefghijklmnopqrstuvwxyz",
        "github_pat_11ABC_secretpatvalue999",
        "/home/alice/",
        "/Users/bob/",
        r"C:\Users\charlie",
        "C:/Users/dana/",
    ):
        assert secret not in cleaned, f"Leaked secret {secret!r} in:\n{cleaned}"
    assert "year=2033" in cleaned
    assert "web/app.py" in cleaned


def test_filter_labels_and_infer_area_label():
    from statsplusplus.utils.feedback import filter_labels, infer_area_label

    assert infer_area_label("/team/1") == "area:web-ui"
    assert infer_area_label("/player/100") == "area:web-ui"
    assert infer_area_label("/api/log") == "area:data"

    # Dev mode keeps valid kind + priority + area
    assert filter_labels("bug", "priority:P2", "area:web-ui", dev_mode=True) == [
        "bug", "priority:P2", "area:web-ui",
    ]
    # Standard mode strips priority and area even if passed
    assert filter_labels("enhancement", "priority:P1", "area:model", dev_mode=False) == [
        "enhancement",
    ]
    # Invalid labels raise ValueError
    with pytest.raises(ValueError):
        filter_labels("not-a-kind", None, None, dev_mode=True)
    with pytest.raises(ValueError):
        filter_labels("bug", "priority:P99", None, dev_mode=True)
    with pytest.raises(ValueError):
        filter_labels("bug", None, "area:bogus", dev_mode=True)
    with pytest.raises(ValueError):
        filter_labels(123, None, None, dev_mode=True)


def test_build_issue_markdown_respects_include_flags_and_bounds_log():
    from statsplusplus.utils.feedback import build_issue_markdown

    big_log = "\n".join(f"2026-12-20 INFO line {i} /home/alice/repo/x.py" for i in range(150))
    ctx = {
        "page": {"path": "/team/1", "query": "?token=leaked_first_param_999&tab=contracts", "active_tab": "contracts", "viewport": "1440x900"},
        "app_version": "1.27.0",
        "git_sha": "abcdef1",
        "python_version": "3.12.3",
        "league": {"ratings_scale": "20-80", "perpetual_arb": False, "game_date": "2033-07-01", "eval_date": "2033-07-01", "model_epoch": 122},
        "js_errors": ["TypeError at /home/alice/app.js:12"],
    }
    md_full = build_issue_markdown(
        "Button overlaps badge",
        ctx,
        {"page": True, "app_league": True, "js_errors": True, "log": True},
        big_log,
        dev_mode=True,
    )
    assert "Button overlaps badge" in md_full
    assert "/team/1?token=[REDACTED]&tab=contracts" in md_full
    assert "??" not in md_full
    assert "leaked_first_param_999" not in md_full
    assert "abcdef1" in md_full
    assert "TypeError" in md_full
    assert "/home/alice/" not in md_full
    assert "line 149" in md_full
    assert "line 0\n" not in md_full  # capped to last 80 lines

    md_min = build_issue_markdown(
        "Minimal report",
        ctx,
        {"page": False, "app_league": False, "js_errors": False, "log": False},
        big_log,
        dev_mode=False,
    )
    assert "Minimal report" in md_min
    assert "Diagnostic Context" not in md_min
    assert "Recent app log" not in md_min


def test_build_github_new_issue_url_bounded_and_clean():
    from statsplusplus.utils.feedback import build_github_new_issue_url

    short_url, trunc = build_github_new_issue_url("Bug title", "Short body", ["bug"])
    assert trunc is False
    assert short_url.startswith("https://github.com/tfalsone/statsplusplus/issues/new?")
    assert "title=Bug+title" in short_url
    assert "labels=bug" in short_url

    huge_body = "x" * 12000 + " — unicode café"
    bounded_url, trunc2 = build_github_new_issue_url("Big", huge_body, ["bug", "priority:P2"], max_url_len=6000)
    assert trunc2 is True
    assert len(bounded_url) <= 6000
    assert "truncated" in bounded_url.lower()


def test_create_github_issue_uses_stdin_shell_false_and_handles_errors(monkeypatch):
    from statsplusplus.utils import feedback as fb

    seen: dict[str, object] = {}

    def _ok_run(cmd, **kw):
        seen["cmd"] = cmd
        seen["kw"] = kw
        return subprocess.CompletedProcess(cmd, 0, stdout="https://github.com/tfalsone/statsplusplus/issues/999\n", stderr="")

    monkeypatch.setattr(fb.subprocess, "run", _ok_run)
    ok, url = fb.create_github_issue("My Title", "Body text", ["bug", "priority:P2"])
    assert ok is True
    assert url == "https://github.com/tfalsone/statsplusplus/issues/999"
    cmd = seen["cmd"]
    assert isinstance(cmd, list)
    assert cmd[:4] == ["gh", "issue", "create", "--repo"]
    assert "tfalsone/statsplusplus" in cmd
    assert "--title=My Title" in cmd
    assert "--body-file" in cmd and "-" in cmd
    kw = seen["kw"]
    assert isinstance(kw, dict)
    assert kw.get("input") == "Body text"
    assert kw.get("shell", False) is False

    # Non-zero exit
    monkeypatch.setattr(
        fb.subprocess, "run",
        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="label 'bad' not found"),
    )
    ok2, err2 = fb.create_github_issue("T", "B", ["bug"])
    assert ok2 is False and "not found" in err2

    # Missing gh binary
    def _no_gh(*a, **kw):
        raise FileNotFoundError("gh")

    monkeypatch.setattr(fb.subprocess, "run", _no_gh)
    ok3, err3 = fb.create_github_issue("T", "B", ["bug"])
    assert ok3 is False and "gh" in err3.lower()


# ── 3. Flask API endpoints: exemptions, CSRF guard, context, preview, submit ─


@pytest.fixture()
def feedback_client(tmp_path, monkeypatch):
    """Isolated Flask test client backed by a fresh tmp_path STATSPP_DATA_DIR."""
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STATSPP_LEAGUE", "fresh_empty")
    monkeypatch.delenv("STATSPP_DEV_MODE", raising=False)

    web_dir = str(ROOT / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)
    import app as web_app
    import feedback_routes

    feedback_routes._clear_dev_cache()
    prev_testing = web_app.app.testing
    web_app.app.testing = True
    try:
        with web_app.app.test_client() as client:
            yield client, tmp_path, web_app, feedback_routes
    finally:
        web_app.app.testing = prev_testing
        feedback_routes._clear_dev_cache()


def test_api_exempt_without_league_db_or_settings_and_redacts_session_token(feedback_client, monkeypatch):
    client, tmp_path, _web_app, _fr = feedback_client

    # No league_settings.json, no league.db, no statspp.log — MUST return 200 (never 302)
    log_file = tmp_path / "logs" / "statspp.log"
    if log_file.exists():
        log_file.unlink()
    r = client.get("/api/feedback/context")
    assert r.status_code == 200
    d = r.get_json()
    assert d["ok"] is True
    assert d["dev_mode"] is False
    assert d["repo"] == "tfalsone/statsplusplus"
    assert d["log_exists"] is False
    assert "git_sha" not in d
    assert "gh_available" not in d

    # Now create a session-switched league token + log containing it and verify redaction
    lg_dir = tmp_path / "fresh_empty" / "config"
    lg_dir.mkdir(parents=True)
    tok = "sp_secret_session_tok_777888999"
    (lg_dir / "state.json").write_text(json.dumps({"statsplus_token": tok, "game_date": "2034-06-15"}))
    (lg_dir / "league_settings.json").write_text(json.dumps({"ratings_scale": "20-80", "perpetual_arb": True}))
    log_dir = tmp_path / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / "statspp.log").write_text(f"INFO token={tok} /home/alice/secret/path.py\n")

    r2 = client.get("/api/feedback/context")
    assert r2.status_code == 200
    d2 = r2.get_json()
    assert d2["log_exists"] is True
    assert tok not in d2["log_tail"]
    assert "/home/alice/" not in d2["log_tail"]
    assert d2["league"]["ratings_scale"] == "20-80"
    assert d2["league"]["perpetual_arb"] is True
    assert d2["league"]["game_date"] == "2034-06-15"


def test_api_dev_mode_toggle_env_lock_and_csrf_guards(feedback_client, monkeypatch):
    client, _tmp_path, _web_app, _fr = feedback_client

    # Non-JSON rejected
    r_bad_ct = client.post("/api/dev-mode", data="enabled=true")
    assert r_bad_ct.status_code == 400

    # Cross-site Sec-Fetch-Site rejected
    r_xs = client.post("/api/dev-mode", json={"enabled": True}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r_xs.status_code == 403

    # Foreign Origin, foreign Referer, and malformed IPv6/port Origins rejected (never 500)
    r_orig = client.post("/api/dev-mode", json={"enabled": True}, headers={"Origin": "https://evil.example"})
    assert r_orig.status_code == 403
    r_ref = client.post("/api/dev-mode", json={"enabled": True}, headers={"Referer": "https://evil.example/pwn"})
    assert r_ref.status_code == 403
    r_ipv6 = client.post("/api/dev-mode", json={"enabled": True}, headers={"Origin": "http://[::1"})
    assert r_ipv6.status_code == 403
    r_port = client.post("/api/dev-mode", json={"enabled": True}, headers={"Origin": "http://localhost:99999"})
    assert r_port.status_code == 403

    # Non-bool payload rejected
    r_nonbool = client.post("/api/dev-mode", json={"enabled": "yes"})
    assert r_nonbool.status_code == 400

    # Valid same-origin toggle succeeds
    r_on = client.post("/api/dev-mode", json={"enabled": True}, headers={"Origin": "http://localhost"})
    assert r_on.status_code == 200
    assert r_on.get_json() == {"ok": True, "dev_mode": True, "env_locked": False}

    # Env lock returns 409
    monkeypatch.setenv("STATSPP_DEV_MODE", "0")
    r_lock = client.post("/api/dev-mode", json={"enabled": True})
    assert r_lock.status_code == 409
    assert r_lock.get_json()["env_locked"] is True


def test_api_preview_and_submit_gating_and_gh_mock(feedback_client, monkeypatch):
    client, _tmp_path, _web_app, fr = feedback_client
    from statsplusplus.utils import feedback as fb

    # Preview works in standard mode and strips priority/area labels
    r_prev = client.post("/api/feedback/preview", json={
        "title": "Test issue",
        "description": "Details here",
        "kind": "bug",
        "priority": "priority:P1",
        "area": "area:model",
        "page_context": {"path": "/team/1", "active_tab": "contracts", "viewport": "1280x800"},
        "include": {"page": True, "app_league": True, "js_errors": False, "log": False},
    })
    assert r_prev.status_code == 200
    dp = r_prev.get_json()
    assert dp["ok"] is True
    assert dp["labels"] == ["bug"]
    assert dp["github_url"].startswith("https://github.com/tfalsone/statsplusplus/issues/new?")

    # Submit returns 403 while Dev Mode is off
    r_403 = client.post("/api/feedback/submit", json={
        "title": "Should be blocked",
        "description": "Dev mode is off",
        "kind": "bug",
    })
    assert r_403.status_code == 403

    # Enable Dev Mode
    assert client.post("/api/dev-mode", json={"enabled": True}).status_code == 200
    monkeypatch.setattr(fb, "check_gh_available", lambda timeout=3.0: (True, "gh ready"))
    fr._clear_dev_cache()
    r_ctx = client.get("/api/feedback/context")
    assert r_ctx.status_code == 200
    assert r_ctx.get_json()["gh_available"] is True

    # Invalid title -> 400
    r_400 = client.post("/api/feedback/submit", json={"title": "  ", "description": "Valid", "kind": "bug"})
    assert r_400.status_code == 400

    # Invalid label (and non-string label) -> 400
    r_bad_lbl = client.post("/api/feedback/submit", json={
        "title": "Valid", "description": "Valid", "kind": "bug", "priority": "priority:NOPE",
    })
    assert r_bad_lbl.status_code == 400
    r_int_lbl = client.post("/api/feedback/submit", json={
        "title": "Valid", "description": "Valid", "kind": 123,
    })
    assert r_int_lbl.status_code == 400

    # Successful gh submit -> 200
    monkeypatch.setattr(
        fb, "create_github_issue",
        lambda title, body, labels, **kw: (True, "https://github.com/tfalsone/statsplusplus/issues/555"),
    )
    r_ok = client.post("/api/feedback/submit", json={
        "title": "Good issue",
        "description": "Body",
        "kind": "enhancement",
        "priority": "priority:P2",
        "area": "area:web-ui",
    })
    assert r_ok.status_code == 200
    assert r_ok.get_json()["issue_url"] == "https://github.com/tfalsone/statsplusplus/issues/555"
    assert r_ok.get_json()["labels"] == ["enhancement", "priority:P2", "area:web-ui"]

    # gh failure -> 502 with fallback github_url + markdown
    monkeypatch.setattr(fb, "create_github_issue", lambda title, body, labels, **kw: (False, "not logged in"))
    r_502 = client.post("/api/feedback/submit", json={
        "title": "Fallback issue",
        "description": "Body",
        "kind": "bug",
    })
    assert r_502.status_code == 502
    d502 = r_502.get_json()
    assert d502["ok"] is False
    assert "not logged in" in d502["error"]
    assert d502["github_url"].startswith("https://github.com/tfalsone/statsplusplus/issues/new?")
    assert "Fallback issue" not in d502["markdown"] and "Body" in d502["markdown"]
