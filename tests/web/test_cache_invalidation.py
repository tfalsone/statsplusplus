"""Tests for cache invalidation wiring and /api/game-date TTL cache (Issue #142 Slice 2c)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import io
import json
from pathlib import Path
import threading
import time
from typing import Any
import pytest

from statsplusplus.client import statsplus as sp_client
from statsplusplus.data import db as _db
from statsplusplus.web.app import create_app


def _make_league(root: Path, slug: str, name: str, tid: int, tname: str,
                 *, token: str = "") -> Path:
    ld, cfg = root / slug, root / slug / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "league_settings.json").write_text(json.dumps({
        "league": name, "statsplus_slug": f"sp_{slug}", "minimum_salary": 825000,
        "ratings_scale": "20-80", "divisions": {"East": [tid]},
        "team_names": {str(tid): tname}, "team_abbr": {str(tid): tname[:3].upper()},
        "pos_map": {"1": "P", "6": "SS"}, "role_map": {"11": "SP"}, "level_map": {"1": "MLB"},
    }))
    state: dict[str, Any] = {
        "game_date": "2034-06-01", "year": 2034, "my_team_id": tid, "offseason_mode": False,
    }
    if token:
        state["statsplus_token"] = token
    (cfg / "state.json").write_text(json.dumps(state))
    (cfg / "league_averages.json").write_text(json.dumps({
        "year": 2034, "dollar_per_war": 8_000_000, "batting": {"avg": 0.25}, "pitching": {"era": 4.0},
    }))
    _db.init_schema(ld)
    with closing(_db.get_connection(ld)) as conn:
        conn.execute("INSERT INTO teams (team_id, name, level) VALUES (?, ?, '1')", (tid, tname))
        conn.execute(
            "INSERT INTO players (player_id, name, age, team_id, parent_team_id, level, pos, role)"
            " VALUES (?, 'P', 25, ?, ?, '1', 6, 0)", (tid * 10, tid, tid),
        )
        conn.commit()
    return ld


def _setup_two_leagues(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ld_a = _make_league(tmp_path, "alpha", "Alpha", 1, "Aces", token="secret-tok-alpha-999")
    ld_b = _make_league(tmp_path, "beta", "Beta", 2, "Bears", token="secret-tok-beta-888")
    (tmp_path / "app_config.json").write_text(json.dumps({"active_league": "alpha", "dev_mode": False}))
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPP_LEAGUE", raising=False)
    monkeypatch.delenv("STATSPP_DEV_MODE", raising=False)
    app = create_app(init_db=False)
    return app, app.extensions["league_cache"], ld_a, ld_b


def _switch(client: Any, slug: str) -> None:
    with client.session_transaction() as sess:
        sess["active_league"] = slug


@pytest.mark.real_web
def test_game_date_ttl_isolation_key_privacy_and_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, cache, _, _ = _setup_two_leagues(tmp_path, monkeypatch)
    now = [1000.0]
    cache._clock = lambda: now[0]

    calls: list[tuple[str, str]] = []
    state = {"slug": "", "token": ""}
    fail_for: set[str] = set()
    dates = {"sp_alpha": "2034-06-05", "sp_beta": "2034-07-10"}

    def fake_configure(slug: str, token: str) -> None:
        state["slug"], state["token"] = slug, token

    def fake_get_date() -> str:
        s, t = state["slug"], state["token"]
        calls.append((s, t))
        if s in fail_for:
            raise RuntimeError("unreachable")
        return f" {dates[s]} \n"

    monkeypatch.setattr(sp_client, "configure", fake_configure)
    monkeypatch.setattr(sp_client, "get_date", fake_get_date)

    client = app.test_client()
    # Success TTL (60s): cached hit, then miss at +60s
    _switch(client, "alpha")
    r1 = client.get("/api/game-date").get_json()
    assert r1 == {"local": "2034-06-01", "remote": "2034-06-05"}
    now[0] += 59.0
    assert client.get("/api/game-date").get_json() == r1
    assert len(calls) == 1
    assert "secret-tok-alpha-999" not in repr(cache._ttl)

    # Strict session-league isolation: beta gets its own remote date; alpha invalidation leaves beta cached
    _switch(client, "beta")
    rb = client.get("/api/game-date").get_json()
    assert rb == {"local": "2034-06-01", "remote": "2034-07-10"}
    assert len(calls) == 2
    cache.invalidate_league("alpha")
    assert client.get("/api/game-date").get_json() == rb
    assert len(calls) == 2  # beta still cached

    # Alpha re-fetches immediately after invalidation, and also after 60s TTL expiry
    _switch(client, "alpha")
    dates["sp_alpha"] = "2034-06-06"
    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-06"
    assert len(calls) == 3
    now[0] += 60.0
    dates["sp_alpha"] = "2034-06-07"
    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-07"
    assert len(calls) == 4

    # Failure negative TTL (15s): None cached via wrapper, re-fetches at +15s
    cache.invalidate_league("alpha")
    fail_for.add("sp_alpha")
    assert client.get("/api/game-date").get_json() == {"local": "2034-06-01", "remote": None}
    assert len(calls) == 5
    now[0] += 14.0
    assert client.get("/api/game-date").get_json() == {"local": "2034-06-01", "remote": None}
    assert len(calls) == 5
    now[0] += 1.0
    fail_for.discard("sp_alpha")
    assert client.get("/api/game-date").get_json()["remote"] == "2034-06-07"
    assert len(calls) == 6

    # Concurrent configure + get_date serialized under cache.game_date_lock
    cache.invalidate_ttl()
    active_inside, overlap = [0], [False]
    observed: list[tuple[str, str]] = []

    def slow_configure(slug: str, token: str) -> None:
        state["slug"], state["token"] = slug, token

    def slow_get_date() -> str:
        active_inside[0] += 1
        if active_inside[0] > 1:
            overlap[0] = True
        s = state["slug"]
        time.sleep(0.03)
        observed.append((s, state["slug"]))
        active_inside[0] -= 1
        return dates[s]

    monkeypatch.setattr(sp_client, "configure", slow_configure)
    monkeypatch.setattr(sp_client, "get_date", slow_get_date)

    barrier = threading.Barrier(2)

    def _hit(slug: str) -> str:
        c = app.test_client()
        _switch(c, slug)
        barrier.wait()
        return c.get("/api/game-date").get_json()["remote"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        res_a, res_b = list(pool.map(_hit, ["alpha", "beta"]))
    assert (res_a, res_b) == ("2034-06-07", "2034-07-10")
    assert overlap[0] is False
    assert all(before == after for before, after in observed)
