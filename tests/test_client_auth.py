"""Hermetic unit tests for StatsPlus client auth hardening (#50) and token rotation (#51).

Exercises HTTP 401 classification (auth vs invalid-param), Authorization: Bearer
headers, POST /tokenrefresh/, atomic token persistence, refresh._maybe_refresh_token,
and onboarding Step 3 re-reading a rotated token from disk — without hitting the network.
"""

from __future__ import annotations

import io
import json
import logging
import sys
import urllib.error
from email.message import Message
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from statsplusplus.client import statsplus as client
from statsplusplus.client import refresh_token as pkg_refresh_token
from statsplusplus.config import (
    has_persisted_statsplus_token,
    get_statsplus_token,
    set_statsplus_token,
)
from statsplusplus.data import refresh as refresh_mod


def _http_error(code: int, body: str, url: str = "https://statsplus.net/test/api/players/") -> urllib.error.HTTPError:
    hdrs = Message()
    hdrs["Content-Type"] = "text/plain"
    return urllib.error.HTTPError(url, code, "Error", hdrs, io.BytesIO(body.encode("utf-8")))


class _FakeResp:
    def __init__(self, body: str, content_type: str = "application/json") -> None:
        self._raw = body.encode("utf-8")
        self.headers = {"Content-Type": content_type}

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeResp":
        return self

    def __exit__(self, *args: object) -> bool:
        return False


# ---------------------------------------------------------------------------
# R1: HTTP 401 classification & TokenExpiredError
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        "API token has expired. Tokens are valid for 90 days.",
        "Invalid or unknown API token",
        "This API requires user to be logged in",
        "Invalid Token",
        "Token expired",
        "Missing API token",
        "Missing token",
        "Unauthorized",
    ],
)
def test_fetch_401_auth_body_raises_token_expired_without_retry(monkeypatch, body):
    calls = {"n": 0}
    monkeypatch.setattr(client, "_resolve_creds", lambda: ("emlb", "tok-abc"))

    def fake_urlopen(req, **kw):
        calls["n"] += 1
        raise _http_error(401, body, req.full_url)

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(client.TokenExpiredError):
        client._fetch("https://statsplus.net/emlb/api/players/")
    assert calls["n"] == 1


def test_fetch_401_invalid_param_reraises_readable_http_error_without_retry(monkeypatch):
    calls = {"n": 0}
    monkeypatch.setattr(client, "_resolve_creds", lambda: ("emlb", "tok-abc"))

    def fake_urlopen(req, **kw):
        calls["n"] += 1
        raise _http_error(401, "Invalid year: 9999", req.full_url)

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(urllib.error.HTTPError) as exc_info:
        client._fetch("https://statsplus.net/emlb/api/playerbatstatsv2/?year=9999")
    assert exc_info.value.code == 401
    # Body stream must remain readable by downstream callers after _fetch inspects it.
    assert exc_info.value.read() == b"Invalid year: 9999"
    assert calls["n"] == 1


def test_fetch_200_plaintext_expired_token_still_raises_token_expired(monkeypatch):
    monkeypatch.setattr(client, "_resolve_creds", lambda: ("emlb", "tok-abc"))
    monkeypatch.setattr(
        client.urllib.request,
        "urlopen",
        lambda req, **kw: _FakeResp("API token has expired.", content_type="text/plain"),
    )
    with pytest.raises(client.TokenExpiredError):
        client._fetch("https://statsplus.net/emlb/api/players/")


# ---------------------------------------------------------------------------
# R2: Authorization: Bearer header (no ?token= on URLs)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://statsplus.net/emlb/api/players/",
        "https://statsplus.net/emlb/api/players/?retired=0",
        "https://statsplus.net/emlb/api/mycsv/?request=req-123",
    ],
)
def test_fetch_sends_bearer_header_and_never_appends_token_query(monkeypatch, url):
    captured = {}
    monkeypatch.setattr(client, "_resolve_creds", lambda: ("emlb", "secret-tok-999"))

    def fake_urlopen(req, **kw):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        return _FakeResp("[]", content_type="application/json")

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)

    assert client._fetch(url) == "[]"
    assert captured["url"] == url
    assert "token=" not in captured["url"]
    assert captured["auth"] == "Bearer secret-tok-999"


def test_tokencheck_sends_bearer_header_and_redacts_errors(monkeypatch):
    captured = {}

    def ok_urlopen(req, **kw):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        return _FakeResp("44", content_type="text/plain")

    monkeypatch.setattr(client.urllib.request, "urlopen", ok_urlopen)
    ok, detail = client.tokencheck("emlb", "tok-secret-1234")
    assert (ok, detail) == (True, "44")
    assert captured["url"] == "https://statsplus.net/emlb/api/tokencheck/"
    assert "token=" not in captured["url"]
    assert captured["auth"] == "Bearer tok-secret-1234"

    # HTTP 400 and HTTP 401 both return (False, detail) with any echoed token scrubbed.
    for code in (400, 401):
        monkeypatch.setattr(
            client.urllib.request,
            "urlopen",
            lambda req, _c=code, **kw: (_ for _ in ()).throw(
                _http_error(_c, "Invalid Token: tok-secret-1234", req.full_url)
            ),
        )
        ok, detail = client.tokencheck("emlb", "tok-secret-1234")
        assert ok is False
        assert "tok-secret-1234" not in detail
        assert "[redacted]" in detail


# ---------------------------------------------------------------------------
# R3: POST /tokenrefresh/
# ---------------------------------------------------------------------------


def test_refresh_token_post_not_rotated(monkeypatch):
    assert pkg_refresh_token is client.refresh_token
    captured = {}
    monkeypatch.setattr(client, "_league_url", "emlb")
    monkeypatch.setattr(client, "_token", "tok-old")

    def fake_urlopen(req, **kw):
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["auth"] = req.get_header("Authorization")
        captured["timeout"] = kw.get("timeout")
        return _FakeResp(
            json.dumps({"token": "tok-old", "expires": "2027-03-17T00:00:00Z", "rotated": False})
        )

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)
    tok, exp, rotated = client.refresh_token()
    assert (tok, exp, rotated) == ("tok-old", "2027-03-17T00:00:00Z", False)
    assert captured["method"] == "POST"
    assert captured["url"] == "https://statsplus.net/emlb/api/tokenrefresh/"
    assert "token=" not in captured["url"]
    assert captured["auth"] == "Bearer tok-old"
    assert captured["timeout"] == client._FETCH_TIMEOUT


def test_refresh_token_rotated_updates_matching_module_token_only(monkeypatch):
    monkeypatch.setattr(client, "_league_url", "emlb")
    monkeypatch.setattr(client, "_token", "tok-old")
    monkeypatch.setattr(
        client.urllib.request,
        "urlopen",
        lambda req, **kw: _FakeResp(
            json.dumps({"token": "tok-new", "expires": None, "rotated": True})
        ),
    )

    tok, exp, rotated = client.refresh_token(slug="emlb", token="tok-old")
    assert (tok, exp, rotated) == ("tok-new", "", True)
    assert client._token == "tok-new"

    # Rotating a different league's explicit token must NOT overwrite module _token.
    monkeypatch.setattr(
        client.urllib.request,
        "urlopen",
        lambda req, **kw: _FakeResp(
            json.dumps({"token": "tok-other-new", "expires": "2027-04-01Z", "rotated": True})
        ),
    )
    tok2, exp2, rotated2 = client.refresh_token(slug="ppl", token="tok-other-old")
    assert (tok2, exp2, rotated2) == ("tok-other-new", "2027-04-01Z", True)
    assert client._token == "tok-new"


def test_refresh_token_error_paths(monkeypatch):
    # HTTP 401 -> TokenExpiredError
    monkeypatch.setattr(
        client.urllib.request,
        "urlopen",
        lambda req, **kw: (_ for _ in ()).throw(_http_error(401, "API token has expired", req.full_url)),
    )
    with pytest.raises(client.TokenExpiredError):
        client.refresh_token(slug="emlb", token="tok-dead")

    # HTTP 405 -> re-raises HTTPError
    monkeypatch.setattr(
        client.urllib.request,
        "urlopen",
        lambda req, **kw: (_ for _ in ()).throw(_http_error(405, "Method Not Allowed", req.full_url)),
    )
    with pytest.raises(urllib.error.HTTPError) as exc_405:
        client.refresh_token(slug="emlb", token="tok-abc")
    assert exc_405.value.code == 405

    # HTTP 200 auth-failure text -> TokenExpiredError
    monkeypatch.setattr(
        client.urllib.request,
        "urlopen",
        lambda req, **kw: _FakeResp("API token has expired.", content_type="text/plain"),
    )
    with pytest.raises(client.TokenExpiredError):
        client.refresh_token(slug="emlb", token="tok-abc")

    # HTTP 200 non-auth HTML -> ValueError without leaking body
    monkeypatch.setattr(
        client.urllib.request,
        "urlopen",
        lambda req, **kw: _FakeResp("<html>SECRET-BODY-MARKER</html>", content_type="text/html"),
    )
    with pytest.raises(ValueError) as exc_html:
        client.refresh_token(slug="emlb", token="tok-abc")
    assert "SECRET-BODY-MARKER" not in str(exc_html.value)

    # HTTP 200 non-dict JSON -> ValueError
    monkeypatch.setattr(
        client.urllib.request,
        "urlopen",
        lambda req, **kw: _FakeResp("[]"),
    )
    with pytest.raises(ValueError):
        client.refresh_token(slug="emlb", token="tok-abc")

    # HTTP 200 JSON missing token -> ValueError
    monkeypatch.setattr(
        client.urllib.request,
        "urlopen",
        lambda req, **kw: _FakeResp(json.dumps({"rotated": False})),
    )
    with pytest.raises(ValueError):
        client.refresh_token(slug="emlb", token="tok-abc")


# ---------------------------------------------------------------------------
# R4: Atomic set_statsplus_token & has_persisted_statsplus_token
# ---------------------------------------------------------------------------


def test_set_statsplus_token_atomic_preserves_keys_and_manages_expires(tmp_path, monkeypatch):
    league_dir = tmp_path / "emlb"
    cfg_dir = league_dir / "config"
    cfg_dir.mkdir(parents=True)
    state_path = cfg_dir / "state.json"
    state_path.write_text(json.dumps({"game_date": "2034-05-01", "my_team_id": 44}))

    set_statsplus_token("tok-v1", league_dir, expires="2027-03-01T00:00:00Z")
    saved = json.loads(state_path.read_text())
    assert saved["game_date"] == "2034-05-01"
    assert saved["my_team_id"] == 44
    assert saved["statsplus_token"] == "tok-v1"
    assert saved["statsplus_token_expires"] == "2027-03-01T00:00:00Z"
    assert list(cfg_dir.glob("*.tmp")) == []

    # Manual token update (expires=None) clears stale statsplus_token_expires.
    set_statsplus_token("tok-manual", league_dir)
    saved2 = json.loads(state_path.read_text())
    assert saved2["statsplus_token"] == "tok-manual"
    assert "statsplus_token_expires" not in saved2

    # Simulated failure during os.replace leaves prior state.json intact & cleans tmp.
    monkeypatch.setattr("statsplusplus.config.league_context.os.replace", lambda a, b: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        set_statsplus_token("tok-lost", league_dir)
    assert json.loads(state_path.read_text())["statsplus_token"] == "tok-manual"
    assert list(cfg_dir.glob("*.tmp")) == []


def test_has_persisted_statsplus_token_matrix(tmp_path, monkeypatch):
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPLUS_TOKEN", raising=False)
    league_dir = tmp_path / "vmlb"
    (league_dir / "config").mkdir(parents=True)

    # 1. Neither state.json nor app_config.json has a token -> False
    assert has_persisted_statsplus_token(league_dir) is False

    # 1b. JSON null token in state.json must NOT be treated as literal "None"
    (league_dir / "config" / "state.json").write_text(json.dumps({"statsplus_token": None}))
    assert has_persisted_statsplus_token(league_dir) is False
    assert get_statsplus_token(league_dir) == ""

    # 2. Legacy app_config.json token with no env override -> True
    (tmp_path / "app_config.json").write_text(json.dumps({"statsplus_token": "legacy-tok"}))
    assert has_persisted_statsplus_token(league_dir) is True

    # 3. Env var set while league's state.json has no token -> False (don't rotate env/other league)
    monkeypatch.setenv("STATSPLUS_TOKEN", "env-tok")
    assert has_persisted_statsplus_token(league_dir) is False

    # 4. League's own state.json has token -> True even if env var is set
    set_statsplus_token("league-tok", league_dir)
    assert has_persisted_statsplus_token(league_dir) is True


# ---------------------------------------------------------------------------
# R5: refresh._maybe_refresh_token & onboard_step3 re-read
# ---------------------------------------------------------------------------


def _setup_league(tmp_path: Path, slug: str = "emlb", token: str | None = "tok-old") -> Path:
    league_dir = tmp_path / slug
    cfg_dir = league_dir / "config"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "league_settings.json").write_text(json.dumps({"statsplus_slug": slug}))
    state = {"game_date": "2034-05-01"}
    if token is not None:
        state["statsplus_token"] = token
    (cfg_dir / "state.json").write_text(json.dumps(state))
    return league_dir


def test_maybe_refresh_token_not_rotated_does_not_write_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPLUS_TOKEN", raising=False)
    league_dir = _setup_league(tmp_path, token="tok-old")

    writes = []
    monkeypatch.setattr(refresh_mod, "set_statsplus_token", lambda *a, **kw: writes.append(a))
    monkeypatch.setattr(client, "refresh_token", lambda slug=None, token=None: ("tok-old", "2027-03-01Z", False))

    refresh_mod._maybe_refresh_token(league_dir)
    assert writes == []


def test_maybe_refresh_token_rotated_persists_configures_and_redacts_logs(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPLUS_TOKEN", raising=False)
    league_dir = _setup_league(tmp_path, token="tok-old-secret")

    configured = []
    monkeypatch.setattr(client, "configure", lambda slug, tok: configured.append((slug, tok)))
    monkeypatch.setattr(
        client,
        "refresh_token",
        lambda slug=None, token=None: ("tok-new-secret", "2027-03-17T00:00:00Z", True),
    )

    with caplog.at_level(logging.INFO):
        refresh_mod._maybe_refresh_token(league_dir)

    assert get_statsplus_token(league_dir) == "tok-new-secret"
    saved = json.loads((league_dir / "config" / "state.json").read_text())
    assert saved["statsplus_token_expires"] == "2027-03-17T00:00:00Z"
    assert configured == [("emlb", "tok-new-secret")]
    assert "tok-old-secret" not in caplog.text
    assert "tok-new-secret" not in caplog.text
    assert "2027-03-17T00:00:00Z" in caplog.text


def test_maybe_refresh_token_env_only_skips_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STATSPLUS_TOKEN", "env-only-tok")
    league_dir = _setup_league(tmp_path, token=None)

    called = []
    monkeypatch.setattr(client, "refresh_token", lambda **kw: called.append(kw))
    refresh_mod._maybe_refresh_token(league_dir)
    assert called == []


def test_maybe_refresh_token_propagates_token_expired_and_disk_oserror(tmp_path, monkeypatch):
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPLUS_TOKEN", raising=False)
    league_dir = _setup_league(tmp_path, token="tok-old")

    # TokenExpiredError must propagate and leave state.json unchanged.
    monkeypatch.setattr(
        client,
        "refresh_token",
        lambda **kw: (_ for _ in ()).throw(client.TokenExpiredError("expired")),
    )
    with pytest.raises(client.TokenExpiredError):
        refresh_mod._maybe_refresh_token(league_dir)
    assert get_statsplus_token(league_dir) == "tok-old"

    # Disk OSError after rotated=True MUST propagate loudly (never swallowed by URLError handler).
    monkeypatch.setattr(
        client,
        "refresh_token",
        lambda **kw: ("tok-new", "2027-03-17Z", True),
    )
    monkeypatch.setattr(
        refresh_mod,
        "set_statsplus_token",
        lambda *a, **kw: (_ for _ in ()).throw(OSError("readonly fs")),
    )
    with pytest.raises(OSError, match="readonly fs"):
        refresh_mod._maybe_refresh_token(league_dir)


def test_maybe_refresh_token_transient_errors_warn_and_continue(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPLUS_TOKEN", raising=False)
    league_dir = _setup_league(tmp_path, token="tok-old")

    for err in (
        urllib.error.URLError("dns glitch"),
        _http_error(405, "Method Not Allowed"),
        ValueError("Invalid /tokenrefresh response"),
    ):
        monkeypatch.setattr(client, "refresh_token", lambda _e=err, **kw: (_ for _ in ()).throw(_e))
        with caplog.at_level(logging.WARNING):
            refresh_mod._maybe_refresh_token(league_dir)
        assert get_statsplus_token(league_dir) == "tok-old"


def test_onboard_step3_rereads_rotated_token_from_state_json(tmp_path, monkeypatch):
    """Regression guard (Spec Critic B1): onboarding's refresh subprocess can rotate
    a >=7-day-old token on disk; GET /onboard/step3 must re-read state.json and call
    client.configure() before client.get_teams()."""
    from flask import Flask
    import sqlite3

    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    league_dir = _setup_league(tmp_path, slug="emlb", token="tok-rotated-by-refresh")

    # Minimal SQLite DB for onboard_step3 queries
    db_path = league_dir / "league.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE players (player_id INT, team_id INT, level TEXT)")
    conn.execute("INSERT INTO players VALUES (1, 44, '1')")
    conn.execute("CREATE TABLE latest_ratings (player_id INT, ovr INT, pot INT)")
    conn.execute("INSERT INTO latest_ratings VALUES (1, 60, 70)")
    conn.commit()
    conn.close()

    # Simulate stale cached token in Flask process from onboard_step1
    monkeypatch.setattr(client, "_league_url", "emlb")
    monkeypatch.setattr(client, "_token", "tok-stale-from-step1")
    configured = []

    def fake_configure(slug, tok):
        configured.append((slug, tok))
        client._league_url = slug
        client._token = tok

    def fake_get_teams():
        assert client._token == "tok-rotated-by-refresh"
        return [{"ID": 44, "Name": "Anaheim", "Nickname": "Angels"}]

    monkeypatch.setattr(client, "configure", fake_configure)
    monkeypatch.setattr(client, "get_teams", fake_get_teams)

    sys.path.insert(0, str(Path(__file__).parent.parent / "web"))
    import settings_routes

    app = Flask(
        __name__,
        template_folder=str(Path(__file__).parent.parent / "web" / "templates"),
    )
    app.secret_key = "test"
    app.register_blueprint(settings_routes.settings_bp)
    # Stub url_for endpoints referenced by base.html / onboard.html if needed
    monkeypatch.setattr(settings_routes, "render_template", lambda tpl, **ctx: json.dumps({"teams": ctx["teams"]}))

    with app.test_client() as tc:
        resp = tc.get("/onboard/step3?slug=emlb")
    assert resp.status_code == 200
    assert configured == [("emlb", "tok-rotated-by-refresh")]
