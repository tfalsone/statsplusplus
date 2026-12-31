"""Tests for LeagueCache, app.py metadata caching, and LeagueConfig close() (Issue #142 Slice 2b)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
from typing import Any
import pytest

from statsplusplus.config.league_config import LeagueConfig
from statsplusplus.data import db as _db
from statsplusplus.web.app import create_app
from statsplusplus.web.cache import LeagueCache, get_league_cache
from statsplusplus.web.context import get_league_averages


def _make_league(root: Path, slug: str, name: str, tid: int, tname: str, offseason: bool,
                 min_sal: int, dpw: int, *, with_names: bool = True) -> Path:
    ld, cfg = root / slug, root / slug / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    s: dict[str, Any] = {"league": name, "statsplus_slug": f"sp_{slug}", "minimum_salary": min_sal,
                         "divisions": {"East": [tid]}, "pos_map": {"1": "P", "6": "SS"}, "role_map": {"11": "SP"}, "level_map": {"1": "MLB"}}
    if with_names: s.update({"team_names": {str(tid): tname}, "team_abbr": {str(tid): tname[:3].upper()}})
    (cfg / "league_settings.json").write_text(json.dumps(s))
    (cfg / "state.json").write_text(json.dumps({"game_date": "2034-06-01", "year": 2034, "my_team_id": tid, "offseason_mode": offseason}))
    (cfg / "league_averages.json").write_text(json.dumps({"year": 2034, "dollar_per_war": dpw, "batting": {"avg": 0.25}, "pitching": {"era": 4.0}}))
    _db.init_schema(ld)
    with closing(_db.get_connection(ld)) as conn:
        conn.execute("INSERT INTO teams (team_id, name, level) VALUES (?, ?, '1')", (tid, tname))
        conn.execute("INSERT INTO players (player_id, name, age, team_id, parent_team_id, level, pos, role) VALUES (?, 'P', 25, ?, ?, '1', 6, 0)", (tid * 10, tid, tid))
        conn.commit()
    return ld


def test_league_cache_core_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert get_league_cache() is None
    now = [100.0]
    cache = LeagueCache(max_entries=2, max_leagues=2, clock=lambda: now[0])
    assert hasattr(cache.game_date_lock, "acquire")
    ld = _make_league(tmp_path, "alpha", "Alpha", 1, "Aces", False, 825000, 8_000_000)
    sigs = [cache.league_signature("alpha", ld)]
    assert sigs[0][2:4] == (-1, -1)  # missing league.db-wal
    (ld / "league.db-wal").write_bytes(b"wal-bytes"); sigs.append(cache.league_signature("alpha", ld))
    (ld / "config" / "state.json").write_text(json.dumps({"year": 2035, "offseason_mode": True}))
    sigs.append(cache.league_signature("alpha", ld))
    cache.invalidate_league("alpha"); sigs.append(cache.league_signature("alpha", ld))
    sig_alt = cache.league_signature("alpha", tmp_path / "alt" / "alpha")
    assert len(set(sigs + [sig_alt])) == 5  # includes league_dir path

    app_cfg = tmp_path / "app_config.json"
    app_cfg.write_text(json.dumps({"active_league": "alpha", "dev_mode": False}))
    gs = [cache.global_signature(tmp_path, app_cfg)]
    (tmp_path / "gamma" / "config").mkdir(parents=True)
    (tmp_path / "gamma" / "config" / "league_settings.json").write_text('{"league": "Gamma"}')
    gs.append(cache.global_signature(tmp_path, app_cfg))
    for k, v in (("STATSPP_LEAGUE", "gamma"), ("STATSPP_DEV_MODE", "1")):
        monkeypatch.setenv(k, v); gs.append(cache.global_signature(tmp_path, app_cfg))
    cache.invalidate_global(); gs.append(cache.global_signature(tmp_path, app_cfg))
    assert len(set(gs)) == 5

    sig = cache.league_signature("alpha", ld)
    with pytest.raises(ValueError):
        cache.get_or_set_league("alpha", sig, "err", lambda: (_ for _ in ()).throw(ValueError("boom")))
    assert cache.get_or_set_league("alpha", sig, "err", lambda: "ok", copy_value=False) == "ok"
    assert cache.get_or_set_league("alpha", sig_alt, "err", lambda: "alt", copy_value=False) == "alt"
    cache.get_or_set_league("alpha", sig, "k1", lambda: {"divisions": {"East": [1]}})["divisions"]["East"].append(999)
    assert cache.get_or_set_league("alpha", sig, "k1", lambda: {"divisions": {"East": [2]}}) == {"divisions": {"East": [1]}}
    for k, v in (("k2", 2), ("k3", 3)): cache.get_or_set_league("alpha", sig, k, lambda v=v: v, copy_value=False)
    assert cache.get_or_set_league("alpha", sig, "k1", lambda: 10, copy_value=False) == 10
    for s in ("beta", "gamma"): cache.get_or_set_league(s, sig, "x", lambda: 1, copy_value=False)
    assert "alpha" not in cache._leagues

    cache.set_ttl("alpha", "gd", {"d": "2034-06-01"}, 60.0); cache.set_ttl("beta", "gd", {"d": "2034-07-01"}, 60.0)
    cache.get_ttl("alpha", "gd")["d"] = "mut"
    assert cache.get_ttl("alpha", "gd") == {"d": "2034-06-01"}
    cache.invalidate_ttl("alpha")
    assert cache.get_ttl("alpha", "gd") is None and cache.get_ttl("beta", "gd") == {"d": "2034-07-01"}
    now[0] += 60.0; assert cache.get_ttl("beta", "gd") is None

    def _w(i: int) -> None:
        for j in range(25):
            cache.get_or_set_league("alpha", sig, f"t{j % 3}", lambda: {"i": i})
            if j % 7 == 0: cache.invalidate_league("alpha")
    with ThreadPoolExecutor(max_workers=4) as pool: list(pool.map(_w, range(4)))


@pytest.mark.real_web
def test_session_isolation_warm_reads_and_league_config_close(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ld_a = _make_league(tmp_path, "alpha", "Alpha League", 1, "Aces", True, 825000, 9_000_000)
    _make_league(tmp_path, "beta", "Beta League", 2, "Bears", False, 10000, 1_000_000)
    (tmp_path / "app_config.json").write_text(json.dumps({"active_league": "alpha", "dev_mode": False}))
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STATSPP_LEAGUE", raising=False); monkeypatch.delenv("STATSPP_DEV_MODE", raising=False)
    app1, app2 = create_app(init_db=False), create_app(init_db=False)
    assert isinstance(app1.extensions["league_cache"], LeagueCache) and app1.extensions["league_cache"] is not app2.extensions["league_cache"]
    with app1.app_context(): assert get_league_cache() is app1.extensions["league_cache"]

    @app1.route("/_probe")
    def _probe():
        from flask import g, jsonify
        ctx: dict[str, Any] = {}
        for fn in app1.template_context_processors[None]: ctx.update(fn())
        g.league_config.settings.setdefault("divisions", {}).setdefault("East", []).append(999)
        return jsonify({
            "slug": g.league_slug, "league_name": ctx["league_name"], "offseason_mode": ctx["offseason_mode"],
            "all_teams": ctx["all_teams"], "money_unit": ctx["money_unit"], "dev_mode": ctx["dev_mode"],
            "dpw": get_league_averages()["dollar_per_war"], "divs": list(g.league_config.divisions["East"]),
        })

    client = app1.test_client()
    watched, reads, orig_read = {"league_settings.json", "state.json", "league_averages.json", "app_config.json"}, [], Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **kw: (reads.append(self.name) if self.name in watched else None) or orig_read(self, *a, **kw))
    assert client.get("/changelog").status_code == 200 and set(reads) == watched
    reads.clear()
    assert client.get("/changelog").status_code == 200 and client.get("/changelog").status_code == 200 and reads == []

    def _probe_as(slug: str | None) -> dict[str, Any]:
        with client.session_transaction() as sess:
            sess.pop("active_league", None) if slug is None else sess.__setitem__("active_league", slug)
        return client.get("/_probe").get_json()

    ra, ra2, rb = _probe_as("alpha"), _probe_as("alpha"), _probe_as("beta")
    assert (ra["league_name"], ra["offseason_mode"], ra["all_teams"], ra["money_unit"], ra["dpw"]) == ("Alpha League", True, [[1, "Aces"]], "M", 9_000_000)
    assert ra2["divs"] == [1, 999]
    assert (rb["league_name"], rb["offseason_mode"], rb["all_teams"], rb["money_unit"], rb["dpw"]) == ("Beta League", False, [[2, "Bears"]], "K", 1_000_000)
    cache = app1.extensions["league_cache"]; cache.invalidate_league("alpha")
    assert "alpha" not in cache._leagues and "beta" in cache._leagues and _probe_as(None)["slug"] == "alpha"
    monkeypatch.setenv("STATSPP_LEAGUE", "beta"); monkeypatch.setenv("STATSPP_DEV_MODE", "1")
    r_env = _probe_as(None); assert r_env["slug"] == "beta" and r_env["dev_mode"] is True

    monkeypatch.delenv("STATSPP_LEAGUE", raising=False)
    (ld_a / "config" / "league_averages.json").write_text("{corrupt")
    assert client.get("/changelog").status_code == 200  # malformed JSON never 500s exempt routes

    ld_nodb = _make_league(tmp_path, "nodb", "NoDB", 3, "Cubs", False, 825000, 8_000_000, with_names=False)
    counts, orig_conn = {"open": 0, "close": 0}, _db.get_connection
    class _Tracked:
        def __init__(self, c: Any) -> None: self._c = c
        def __getattr__(self, n: str) -> Any: return getattr(self._c, n)
        def close(self) -> None: counts["close"] += 1; self._c.close()
    monkeypatch.setattr(_db, "get_connection", lambda *a, **kw: (counts.__setitem__("open", counts["open"] + 1) or _Tracked(orig_conn(*a, **kw))))
    cfg = LeagueConfig(base_dir=ld_nodb)
    assert cfg.team_abbr_map == {3: "CUB"} and cfg.team_names_map == {3: "Cubs"} and cfg.mlb_team_ids == {3} and isinstance(cfg.has_extended_ratings, bool)
    assert counts["open"] == counts["close"] == 5


def test_league_signature_normalizes_empty_wal(tmp_path: Path) -> None:
    cache = LeagueCache()
    ld = _make_league(tmp_path, "alpha", "Alpha", 1, "Aces", False, 825000, 8_000_000)
    wal = ld / "league.db-wal"
    if wal.exists():
        wal.unlink()

    sig_missing = cache.league_signature("alpha", ld)
    assert sig_missing[2:4] == (-1, -1)

    calls = [0]

    def _load() -> str:
        calls[0] += 1
        return f"v{calls[0]}"

    assert cache.get_or_set_league("alpha", sig_missing, "k", _load) == "v1"
    assert calls[0] == 1

    # Creating a 0-byte WAL, touching it with a new mtime_ns, and removing it leave sig unchanged
    wal.write_bytes(b"")
    os.utime(wal, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
    sig_empty_1 = cache.league_signature("alpha", ld)
    assert sig_empty_1 == sig_missing
    assert cache.get_or_set_league("alpha", sig_empty_1, "k", _load) == "v1"

    os.utime(wal, ns=(1_800_000_000_000_000_000, 1_800_000_000_000_000_000))
    sig_empty_2 = cache.league_signature("alpha", ld)
    assert sig_empty_2 == sig_missing
    assert cache.get_or_set_league("alpha", sig_empty_2, "k", _load) == "v1"

    wal.unlink()
    sig_removed = cache.league_signature("alpha", ld)
    assert sig_removed == sig_missing
    assert cache.get_or_set_league("alpha", sig_removed, "k", _load) == "v1"
    assert calls[0] == 1

    # Non-empty WAL bytes change the signature and invalidate the cached value
    wal.write_bytes(b"wal-data")
    sig_nonempty = cache.league_signature("alpha", ld)
    assert sig_nonempty != sig_missing
    assert sig_nonempty[3] == len(b"wal-data")
    assert cache.get_or_set_league("alpha", sig_nonempty, "k", _load) == "v2"
    assert calls[0] == 2
