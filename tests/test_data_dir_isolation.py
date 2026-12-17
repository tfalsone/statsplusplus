"""Tests for STATSPP_DATA_DIR runtime redirection and pytest test isolation.

Covers:
  - AC-1: get_data_dir(), get_app_config_path(), _read_app_config(), get_league_dir()
  - AC-2: subprocess import of web/app.py with non-existent/empty STATSPP_DATA_DIR
  - AC-3: dynamic data-dir resolution in web/api_routes.py, web/settings_routes.py,
          src/statsplusplus/updates.py, and src/statsplusplus/web/app.py
  - AC-4: conftest.py _OWNED_DATA_DIR ownership guard (never deletes caller dir)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


# ── AC-1: Single source of truth in statsplusplus.config.league_context ──────


def test_config_reexports_data_dir_helpers():
    import statsplusplus.config as cfg

    assert callable(cfg.get_data_dir)
    assert callable(cfg.get_app_config_path)
    assert isinstance(cfg.APP_CONFIG_PATH, Path)


def test_get_data_dir_honors_env_with_strip_and_expanduser(monkeypatch, tmp_path):
    from statsplusplus.config.league_context import get_app_config_path, get_data_dir

    target = tmp_path / "custom_data"
    monkeypatch.setenv("STATSPP_DATA_DIR", f"  {target}  ")
    assert get_data_dir() == target
    assert get_app_config_path() == target / "app_config.json"

    # Tilde expansion
    monkeypatch.setenv("STATSPP_DATA_DIR", "  ~/statspp_tilde_test  ")
    assert get_data_dir() == Path("~/statspp_tilde_test").expanduser()


@pytest.mark.parametrize("raw", [None, "", "   ", "\t\n  "])
def test_get_data_dir_falls_back_to_project_root_when_unset_or_blank(monkeypatch, tmp_path, raw):
    from statsplusplus.config import league_context as lc

    fake_root = tmp_path / "repo"
    fake_root.mkdir()
    monkeypatch.setattr(lc, "_project_root", lambda: fake_root)
    if raw is None:
        monkeypatch.delenv("STATSPP_DATA_DIR", raising=False)
    else:
        monkeypatch.setenv("STATSPP_DATA_DIR", raw)

    assert lc.get_data_dir() == fake_root / "data"
    assert lc.get_app_config_path() == fake_root / "data" / "app_config.json"


def test_read_app_config_reads_dynamically_from_statspp_data_dir(monkeypatch, tmp_path):
    from statsplusplus.config.league_context import _read_app_config, get_active_league_slug

    monkeypatch.delenv("STATSPP_LEAGUE", raising=False)

    d1 = tmp_path / "dir1"
    d1.mkdir()
    (d1 / "app_config.json").write_text(json.dumps({"active_league": "alpha", "statsplus_token": "tok1"}))

    d2 = tmp_path / "dir2"
    d2.mkdir()
    (d2 / "app_config.json").write_text(json.dumps({"active_league": "beta", "statsplus_token": "tok2"}))

    monkeypatch.setenv("STATSPP_DATA_DIR", str(d1))
    assert _read_app_config()["active_league"] == "alpha"
    assert get_active_league_slug() == "alpha"

    monkeypatch.setenv("STATSPP_DATA_DIR", str(d2))
    assert _read_app_config()["active_league"] == "beta"
    assert get_active_league_slug() == "beta"


def test_get_league_dir_skips_legacy_emlb_db_fallback_when_env_set(monkeypatch, tmp_path):
    from statsplusplus.config import league_context as lc

    fake_root = tmp_path / "repo"
    fake_root.mkdir()
    (fake_root / "emlb.db").write_text("legacy")
    monkeypatch.setattr(lc, "_project_root", lambda: fake_root)

    iso_dir = tmp_path / "isolated_data"
    monkeypatch.setenv("STATSPP_DATA_DIR", str(iso_dir))
    assert lc.get_league_dir("emlb") == iso_dir / "emlb"

    # When unset, legacy emlb.db fallback still applies
    monkeypatch.delenv("STATSPP_DATA_DIR", raising=False)
    assert lc.get_league_dir("emlb") == fake_root


# ── AC-2: Subprocess import of web/app.py with isolated STATSPP_DATA_DIR ─────


def _snapshot_tree(path: Path) -> list[tuple[str, int, int]] | None:
    if not path.exists():
        return None
    entries: list[tuple[str, int, int]] = []
    for p in sorted(path.rglob("*")):
        st = p.stat()
        entries.append((p.relative_to(path).as_posix(), st.st_size, st.st_mtime_ns))
    return entries


@pytest.mark.parametrize("precreate", [False, True], ids=["nonexistent", "empty"])
def test_web_app_import_isolates_logs_and_config(tmp_path, precreate):
    target_data = tmp_path / "isolated_web_data"
    if precreate:
        target_data.mkdir()

    repo_data = ROOT / "data"
    before = _snapshot_tree(repo_data)

    env = dict(os.environ)
    env["STATSPP_DATA_DIR"] = str(target_data)
    env["PYTHONPATH"] = f"{ROOT / 'src'}{os.pathsep}{ROOT / 'web'}"

    script = (
        "import app\n"
        "assert app.app.secret_key, 'missing secret key'\n"
        "app.log.info('isolation smoke line')\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"

    cfg_file = target_data / "app_config.json"
    log_file = target_data / "logs" / "statspp.log"
    assert cfg_file.exists(), "app_config.json not written into STATSPP_DATA_DIR"
    assert json.loads(cfg_file.read_text()).get("flask_secret_key")
    assert log_file.exists(), "logs/statspp.log not written into STATSPP_DATA_DIR"
    assert _snapshot_tree(repo_data) == before, "repo data/ was modified on web/app.py import"


# ── AC-3: Dynamic data-dir resolution across consumers ───────────────────────


def test_api_routes_log_path_follows_statspp_data_dir(monkeypatch, tmp_path):
    sys.path.insert(0, str(ROOT / "web"))
    import api_routes

    d1 = tmp_path / "logs_a"
    d2 = tmp_path / "logs_b"
    monkeypatch.setenv("STATSPP_DATA_DIR", str(d1))
    assert api_routes._log_path() == d1 / "logs" / "statspp.log"

    monkeypatch.setenv("STATSPP_DATA_DIR", str(d2))
    assert api_routes._log_path() == d2 / "logs" / "statspp.log"


def test_api_wipe_league_guards_missing_data_dir_and_wipes_inside_data_dir(monkeypatch, tmp_path):
    from flask import Flask
    sys.path.insert(0, str(ROOT / "web"))
    import api_routes

    test_app = Flask(__name__)
    test_app.secret_key = "test-secret"
    test_app.register_blueprint(api_routes.api_bp)
    client = test_app.test_client()

    # Non-existent data_dir: must not crash with FileNotFoundError
    missing_dir = tmp_path / "does_not_exist"
    monkeypatch.setenv("STATSPP_DATA_DIR", str(missing_dir))

    r_missing = client.post("/api/wipe-league", json={"slug": "ghost"})
    assert r_missing.status_code == 404
    assert r_missing.get_json()["ok"] is False

    r_all_empty = client.post("/api/wipe-league", json={})
    assert r_all_empty.status_code == 200
    assert r_all_empty.get_json() == {"ok": True, "redirect": "/onboard"}
    assert (missing_dir / "app_config.json").exists()

    # Existing league inside STATSPP_DATA_DIR is wiped cleanly
    populated = tmp_path / "populated"
    for slug in ("lg_a", "lg_b"):
        cfg_dir = populated / slug / "config"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "league_settings.json").write_text(json.dumps({"league": slug.upper()}))
    (populated / "app_config.json").write_text(json.dumps({"active_league": "lg_a"}))
    monkeypatch.setenv("STATSPP_DATA_DIR", str(populated))

    r_wipe = client.post("/api/wipe-league", json={"slug": "lg_a"})
    assert r_wipe.status_code == 200
    assert r_wipe.get_json() == {"ok": True, "redirect": "/"}
    assert not (populated / "lg_a").exists()
    assert (populated / "lg_b").exists()
    assert json.loads((populated / "app_config.json").read_text())["active_league"] == "lg_b"


def test_api_draft_settings_copy_uses_statspp_data_dir(monkeypatch, tmp_path):
    from flask import Flask, g
    from statsplusplus.config.draft_settings import load_settings, save_settings
    from statsplusplus.config.league_config import LeagueConfig
    sys.path.insert(0, str(ROOT / "web"))
    import api_routes

    data_dir = tmp_path / "draft_copy_data"
    src_lg = data_dir / "src_lg"
    dst_lg = data_dir / "dst_lg"
    for ld in (src_lg, dst_lg):
        (ld / "config").mkdir(parents=True)
        (ld / "config" / "league_settings.json").write_text(json.dumps({"league": ld.name}))

    custom = load_settings(src_lg)
    custom["active_preset"] = "org_needs"
    custom["round_groups"][0]["settings"]["need"] = 1.0
    save_settings(src_lg, custom)

    monkeypatch.setenv("STATSPP_DATA_DIR", str(data_dir))
    test_app = Flask(__name__)
    test_app.secret_key = "test-secret"
    test_app.register_blueprint(api_routes.api_bp)

    @test_app.before_request
    def _bind_dst():
        g.league_config = LeagueConfig(base_dir=dst_lg)

    resp = test_app.test_client().post("/api/draft-settings/copy", json={"from_league": "src_lg"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["ok"] is True
    copied = load_settings(dst_lg)
    assert copied["active_preset"] == "org_needs"
    assert copied["round_groups"][0]["settings"]["need"] == pytest.approx(1.0)


def test_settings_routes_onboard_writes_to_statspp_data_dir(monkeypatch, tmp_path):
    from flask import Flask
    from statsplusplus.client import statsplus as sp_client
    sys.path.insert(0, str(ROOT / "web"))
    import settings_routes

    data_dir = tmp_path / "onboard_data"
    monkeypatch.setenv("STATSPP_DATA_DIR", str(data_dir))
    monkeypatch.setattr(sp_client, "tokencheck", lambda slug, tok: (True, "1"))
    monkeypatch.setattr(sp_client, "configure", lambda slug, tok: None)
    monkeypatch.setattr(sp_client, "get_date", lambda: "2033-04-01")

    test_app = Flask(
        __name__,
        template_folder=str(ROOT / "web" / "templates"),
        static_folder=str(ROOT / "web" / "static"),
    )
    test_app.secret_key = "test-secret"
    test_app.register_blueprint(settings_routes.settings_bp)

    resp = test_app.test_client().post(
        "/onboard/step1",
        data={"slug": "newlg", "statsplus_token": "secret-tok"},
    )
    assert resp.status_code == 200
    cfg_path = data_dir / "app_config.json"
    assert cfg_path.exists()
    assert json.loads(cfg_path.read_text())["statsplus_token"] == "secret-tok"


def test_updates_module_resolves_app_config_dynamically(monkeypatch, tmp_path):
    from statsplusplus import updates

    d1 = tmp_path / "upd1"
    d2 = tmp_path / "upd2"

    monkeypatch.setenv("STATSPP_DATA_DIR", str(d1))
    updates.mark_seen("1.20.0")
    assert json.loads((d1 / "app_config.json").read_text())["updates"]["last_seen_version"] == "1.20.0"

    monkeypatch.setenv("STATSPP_DATA_DIR", str(d2))
    updates.mark_seen("1.21.0")
    assert json.loads((d2 / "app_config.json").read_text())["updates"]["last_seen_version"] == "1.21.0"
    assert json.loads((d1 / "app_config.json").read_text())["updates"]["last_seen_version"] == "1.20.0"


def test_src_web_app_context_processor_discovers_leagues_from_statspp_data_dir(monkeypatch, tmp_path):
    from statsplusplus.web.app import create_app

    data_dir = tmp_path / "pkg_web_data"
    for slug, name in (("alpha", "Alpha League"), ("beta", "Beta League")):
        cfg_dir = data_dir / slug / "config"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "league_settings.json").write_text(json.dumps({"league": name}))

    monkeypatch.setenv("STATSPP_DATA_DIR", str(data_dir))
    pkg_app = create_app(ROOT)
    ctx_fn = pkg_app.template_context_processors[None][-1]
    with pkg_app.test_request_context("/"):
        injected = ctx_fn()
    assert injected["league_list"] == [
        {"slug": "alpha", "name": "Alpha League"},
        {"slug": "beta", "name": "Beta League"},
    ]


# ── AC-4: conftest ownership guard ───────────────────────────────────────────


def test_conftest_preserves_caller_provided_data_dir(monkeypatch, tmp_path):
    import conftest

    caller_dir = tmp_path / "caller_owned"
    caller_dir.mkdir()
    marker = caller_dir / "keep.txt"
    marker.write_text("do not delete")

    monkeypatch.setattr(conftest, "_OWNED_DATA_DIR", None)
    monkeypatch.setattr(conftest, "_PREV_DATA_DIR", None)
    monkeypatch.setenv("STATSPP_DATA_DIR", str(caller_dir))

    conftest.pytest_configure(config=None)
    assert conftest._OWNED_DATA_DIR is None
    assert os.environ.get("STATSPP_DATA_DIR") == str(caller_dir)

    conftest.pytest_unconfigure(config=None)
    assert caller_dir.exists()
    assert marker.read_text() == "do not delete"
    assert os.environ.get("STATSPP_DATA_DIR") == str(caller_dir)


def test_conftest_creates_and_cleans_owned_temp_dir_when_unset(monkeypatch):
    import conftest

    monkeypatch.setattr(conftest, "_OWNED_DATA_DIR", None)
    monkeypatch.setattr(conftest, "_PREV_DATA_DIR", None)
    monkeypatch.delenv("STATSPP_DATA_DIR", raising=False)

    conftest.pytest_configure(config=None)
    owned = conftest._OWNED_DATA_DIR
    assert owned is not None
    assert owned.is_dir()
    assert os.environ.get("STATSPP_DATA_DIR") == str(owned)

    conftest.pytest_unconfigure(config=None)
    assert not owned.exists()
    assert conftest._OWNED_DATA_DIR is None
    assert "STATSPP_DATA_DIR" not in os.environ
