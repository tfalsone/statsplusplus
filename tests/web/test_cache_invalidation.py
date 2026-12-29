"""Tests for cache invalidation wiring and /api/game-date TTL cache (Issue #142 Slice 2c)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import io, json, threading, time
from pathlib import Path
from typing import Any
import pytest

from statsplusplus.client import statsplus as sp_client
from statsplusplus.config.league_config import LeagueConfig
from statsplusplus.web.app import create_app
from tests.web.test_cache import _make_league as _base_league


def _make_league(root: Path, slug: str, name: str, tid: int, tname: str, token: str) -> Path:
    ld = _base_league(root, slug, name, tid, tname, False, 825000, 8_000_000)
    sp = ld / "config" / "league_settings.json"
    sp.write_text(json.dumps({**json.loads(sp.read_text()), "ratings_scale": "20-80"}))
    st = ld / "config" / "state.json"
    st.write_text(json.dumps({**json.loads(st.read_text()), "statsplus_token": token}))
    return ld

def _setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ld_a = _make_league(tmp_path, "alpha", "Alpha", 1, "Aces", "secret-tok-alpha-999")
    ld_b = _make_league(tmp_path, "beta", "Beta", 2, "Bears", "secret-tok-beta-888")
    (tmp_path / "app_config.json").write_text(json.dumps({"active_league": "alpha", "dev_mode": False}))
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPP_LEAGUE", raising=False); monkeypatch.delenv("STATSPP_DEV_MODE", raising=False)
    app = create_app(init_db=False)
    return app, app.extensions["league_cache"], ld_a, ld_b
def _switch(client: Any, slug: str) -> None:
    with client.session_transaction() as sess: sess["active_league"] = slug
def _wait(pred: Any, timeout: float = 5.0) -> None:
    end = time.monotonic() + timeout
    while not pred() and time.monotonic() < end: time.sleep(0.01)
    assert pred()
def _stub_gd(monkeypatch: pytest.MonkeyPatch, prefix: str) -> None:
    n = [0]; monkeypatch.setattr(sp_client, "configure", lambda s, t: None)
    monkeypatch.setattr(sp_client, "get_date", lambda: (n.__setitem__(0, n[0] + 1) or f"{prefix}-{n[0]:02d}"))


@pytest.mark.real_web
def test_game_date_ttl_isolation_key_privacy_and_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, cache, _, _ = _setup(tmp_path, monkeypatch)
    now = [1000.0]; cache._clock = lambda: now[0]
    calls, state, fail_for = [], {"slug": "", "token": ""}, set()
    dates = {"sp_alpha": "2034-06-05", "sp_beta": "2034-07-10"}

    def fake_cfg(slug: str, token: str) -> None: state["slug"], state["token"] = slug, token
    def fake_gd() -> str:
        calls.append((state["slug"], state["token"]))
        if state["slug"] in fail_for: raise RuntimeError("unreachable")
        return f" {dates[state['slug']]} \n"

    monkeypatch.setattr(sp_client, "configure", fake_cfg); monkeypatch.setattr(sp_client, "get_date", fake_gd)
    client = app.test_client(); _switch(client, "alpha")

    # 60s success TTL + raw token absent from cache keys + session isolation (AC-3, AC-5)
    r1 = client.get("/api/game-date").get_json()
    assert r1 == {"local": "2034-06-01", "remote": "2034-06-05"}
    now[0] += 59.0
    assert client.get("/api/game-date").get_json() == r1 and len(calls) == 1
    assert "secret-tok-alpha-999" not in repr(cache._ttl)
    # Strict isolation + missing-credential guard (A2-1): unconfigured league skips get_date()
    _make_league(tmp_path, "notok", "NoTok", 3, "Cubs", "")
    _switch(client, "notok")
    assert client.get("/api/game-date").get_json() == {"local": "2034-06-01", "remote": None} and len(calls) == 1
    _switch(client, "beta"); rb = client.get("/api/game-date").get_json()
    assert rb == {"local": "2034-06-01", "remote": "2034-07-10"} and len(calls) == 2
    cache.invalidate_league("alpha")
    assert client.get("/api/game-date").get_json() == rb and len(calls) == 2  # beta untouched
    _switch(client, "alpha"); dates["sp_alpha"] = "2034-06-06"
    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-06" and len(calls) == 3
    now[0] += 60.0; dates["sp_alpha"] = "2034-06-07"
    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-07" and len(calls) == 4

    # 15s failure TTL: cached None distinguished from miss
    cache.invalidate_league("alpha"); fail_for.add("sp_alpha")
    assert client.get("/api/game-date").get_json() == {"local": "2034-06-01", "remote": None} and len(calls) == 5
    now[0] += 14.0
    assert client.get("/api/game-date").get_json() == {"local": "2034-06-01", "remote": None} and len(calls) == 5
    now[0] += 1.0; fail_for.discard("sp_alpha")
    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-07" and len(calls) == 6

    # Concurrent configure() + get_date() serialized under cache.game_date_lock
    cache.invalidate_ttl(); inside, overlap, seen = [0], [False], []
    def slow_gd() -> str:
        inside[0] += 1; overlap[0] = overlap[0] or inside[0] > 1
        s = state["slug"]; time.sleep(0.03); seen.append((s, state["slug"])); inside[0] -= 1
        return dates[s]
    monkeypatch.setattr(sp_client, "get_date", slow_gd)
    barrier = threading.Barrier(2)
    def _hit(slug: str) -> str:
        c = app.test_client(); _switch(c, slug); barrier.wait()
        return c.get("/api/game-date").get_json()["remote"]
    with ThreadPoolExecutor(max_workers=2) as pool: res_a, res_b = list(pool.map(_hit, ["alpha", "beta"]))
    assert (res_a, res_b) == ("2034-06-07", "2034-07-10") and not overlap[0] and all(a == b for a, b in seen)


@pytest.mark.real_web
def test_api_routes_invalidation_and_refresh_finally(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import api_routes
    from statsplusplus.config import draft_settings

    app, cache, ld_a, ld_b = _setup(tmp_path, monkeypatch)
    draft_settings.save_settings(ld_b, draft_settings.load_settings(ld_b))
    client = app.test_client(); _switch(client, "alpha"); _stub_gd(monkeypatch, "2034-06")
    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-01"

    def _seed() -> tuple[int, int]:
        cache.set_ttl("alpha", ("k",), ("v",), 60.0); cache.set_ttl("beta", ("k",), ("vb",), 60.0)
        return cache._league_gen.get("alpha", 0), cache._global_gen

    # Same-token /api/save-token forces immediate re-fetch via invalidation (not tok_hash change)
    assert client.post("/api/save-token", json={"token": "secret-tok-alpha-999"}).status_code == 200
    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-02"
    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-02"  # cached

    for fn in (
        lambda: client.post("/api/toggle-offseason"),
        lambda: client.post("/api/set-offseason-phase", json={"phase": "spring"}),
        lambda: client.post("/api/save-structure", json={"leagues": [{"short": "AL", "divisions": {"East": [1]}}]}),
        lambda: client.post("/api/draft-pool-upload", data={"file": (io.BytesIO(b"ID\n10\n"), "p.csv")}),
        lambda: client.post("/api/draft-settings", json={"settings": draft_settings.load_settings(ld_a)}),
        lambda: client.post("/api/draft-settings/copy", json={"from_league": "beta"}),
        lambda: client.post("/api/finance-settings", json={"settings": {"fa_budget": 10.0}}),
        lambda: client.post("/api/spring-plan", json={"team_id": 1, "config": {"lineup": {}, "bench": [], "rotation": [], "bullpen": []}}),
        lambda: client.delete("/api/spring-plan", json={"team_id": 1}),
    ):
        g0, _ = _seed()
        assert fn().status_code == 200 and cache._league_gen.get("alpha", 0) > g0 and cache.get_ttl("beta", ("k",)) == ("vb",)

    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-03"
    # /refresh thread captures app and invalidates league + TTL in finally (even on error)
    done = threading.Event()
    monkeypatch.setattr(api_routes.subprocess, "run", lambda *a, **kw: (done.set(), (_ for _ in ()).throw(RuntimeError("boom"))))
    g0, _ = _seed()
    assert client.post("/refresh", json={"force": False}).status_code == 200 and done.wait(timeout=5.0)
    assert api_routes._refresh_lock.acquire(timeout=5.0)  # waits for full finally cleanup
    assert cache._league_gen.get("alpha", 0) > g0 and client.get("/api/game-date").get_json()["remote"] == "2034-06-04"
    api_routes._run_refresh("alpha", ld_a, "sp_alpha")  # safe without app; releases acquired lock

    g0, gg0 = _seed()
    assert client.post("/api/wipe-league", json={"slug": "alpha"}).status_code == 200
    assert cache._league_gen.get("alpha", 0) > g0 and cache._global_gen > gg0


@pytest.mark.real_web
def test_settings_onboard_and_feedback_invalidation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import settings_routes

    app, cache, _, _ = _setup(tmp_path, monkeypatch)
    client = app.test_client(); _switch(client, "alpha"); _stub_gd(monkeypatch, "2034-08")
    assert client.get("/api/game-date").get_json()["remote"] == "2034-08-01"

    ga0, gg0 = cache._league_gen.get("alpha", 0), cache._global_gen
    assert client.get("/switch-league/beta").status_code == 302
    assert (cache._league_gen.get("alpha", 0), cache._global_gen) == (ga0, gg0)  # session-only
    _switch(client, "alpha")

    exp_key, recalc_released = LeagueConfig.EXPERIMENTAL_DEVELOPMENT_KEYS[0], threading.Event()
    orig_release = settings_routes.release_refresh_lock
    monkeypatch.setattr("statsplusplus.evaluation.service.run_batch", lambda ld: None)
    monkeypatch.setattr(settings_routes, "release_refresh_lock", lambda ld: (orig_release(ld), recalc_released.set()))
    # Same-token save_token clears game-date TTL via invalidation (not tok_hash change)
    assert client.post("/settings", data={"action": "save_token", "statsplus_token": "secret-tok-alpha-999"}).status_code == 302
    assert client.get("/api/game-date").get_json()["remote"] == "2034-08-02"
    for form in (
        {"action": "set_team", "team_id": "1"},
        {"action": "save_identity", "league_name": "Alpha2", "ratings_scale": "1-100"},
        {"action": "save_financial", "minimum_salary": "900000", "pyth_exp": "1.83"},
        {"action": "save_experimental_development", exp_key: "1.0"},
        {"action": "save_structure", "leagues_json": json.dumps([{"short": "AL", "divisions": {"East": [1]}}])},
    ):
        ga0 = cache._league_gen.get("alpha", 0)
        assert client.post("/settings", data=form).status_code == 302
        if form["action"] == "save_identity":
            assert recalc_released.wait(timeout=5.0) and cache._league_gen.get("alpha", 0) >= ga0 + 2
        else:
            assert cache._league_gen.get("alpha", 0) > ga0

    # Warm TTL before 400 validation failure -> neither league_gen nor TTL invalidated
    assert client.get("/api/game-date").get_json()["remote"] == "2034-08-03"
    ga0 = cache._league_gen.get("alpha", 0)
    assert client.post("/settings", data={"action": "save_experimental_development", exp_key: "bad;drop"}).status_code == 400
    assert cache._league_gen.get("alpha", 0) == ga0 and client.get("/api/game-date").get_json()["remote"] == "2034-08-03"

    gg0 = cache._global_gen
    assert client.post("/api/dev-mode", json={"enabled": True}).status_code == 200 and cache._global_gen > gg0

    monkeypatch.setattr(sp_client, "tokencheck", lambda s, t: (False, "bad"))
    gg0 = cache._global_gen
    assert client.post("/onboard/step1", data={"slug": "gamma", "statsplus_token": "tok-g"}).status_code == 200 and cache._global_gen > gg0

    gate = threading.Event()
    class _FakeProc:
        stdout: list[str] = []; returncode = 0
        def wait(self, timeout: int = 600) -> int: gate.wait(timeout=5.0); return 0
    monkeypatch.setattr(settings_routes.subprocess, "Popen", lambda *a, **kw: _FakeProc())
    gg0, gl0 = cache._global_gen, cache._league_gen.get("gamma", 0)
    assert client.post("/onboard/start-refresh", json={"slug": "gamma"}).status_code == 200
    gl1 = cache._league_gen.get("gamma", 0)
    assert cache._global_gen > gg0 and gl1 > gl0
    gate.set(); _wait(lambda: not settings_routes._onboard_refresh["running"])
    assert cache._league_gen.get("gamma", 0) > gl1

    monkeypatch.setattr(settings_routes.subprocess, "run", lambda *a, **kw: None)
    gl0 = cache._league_gen.get("gamma", 0)
    assert client.post("/onboard/step3", data={"slug": "gamma", "league_name": "Gamma", "team_id": "1"}).status_code == 200
    assert cache._league_gen.get("gamma", 0) > gl0
