"""tests/data/test_exit_velo_unit_heal.py: a league whose aggregate was built in another exit-velocity unit is rebuilt on first need (#145 hotfix).

A km/h league's aggregate built before the unit existed carries no ``:kmh`` suffix (it reads as mph) while detection now says
km/h. Without a rebuild the Statcast tab is hidden until the next at-bat pull. Temp SQLite databases only.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data import batted_ball_profile as bbp
from statsplusplus.data import expected_form as ef
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data import refresh
from statsplusplus.data.db import get_connection
from tests.data.test_batted_ball_profile import HITTER
from tests.data.test_exit_velo_unit import K, YEAR, _make


@pytest.fixture(autouse=True)
def _fresh():
    for f in (reader.clear_contact_cache, ef.clear_cache, bba.clear_heal_state):
        f()
    yield
    for f in (reader.clear_contact_cache, ef.clear_cache, bba.clear_heal_state):
        f()


def _legacy(d):
    """A km/h league whose aggregate was built before the unit existed: raw km/h values, an unsuffixed signature."""
    c = get_connection(d)
    reader.clear_contact_cache()
    # build with the unit forced to mph, which is what the pre-unit code did (raw values stored as if mph)
    (d / "config" / "league_settings.json").write_text(json.dumps({"exit_velo_unit": "mph"}))
    assert bba.refresh(c, d) == [YEAR]
    (d / "config" / "league_settings.json").unlink()
    reader.clear_contact_cache()
    assert reader.league_ev_unit(c) == "kmh"
    assert not c.execute("SELECT source_sig FROM batted_ball_league_season").fetchone()[0].endswith(":kmh")
    assert c.execute("SELECT MAX(max_ev) FROM batted_ball_season").fetchone()[0] > 130          # km/h values labelled as mph
    return c


def test_a_legacy_kmh_aggregate_hides_the_tab_until_it_is_rebuilt_and_the_rebuild_shows_it(tmp_path):
    d = _make(tmp_path, "kmh", K)
    c = _legacy(d)
    assert bba._stale_seasons(c, "kmh") == [YEAR]                       # the cause: built unit mph, detected unit kmh
    assert bba.ensure_current(c) == [YEAR]
    sig = c.execute("SELECT source_sig FROM batted_ball_league_season").fetchone()[0]
    assert sig.endswith(":kmh") and bba.built_unit(sig) == "kmh"
    assert c.execute("SELECT MAX(max_ev) FROM batted_ball_season").fetchone()[0] < 130          # converted to mph
    assert bba.usable_seasons(c) == [YEAR]
    assert bbp.page_flags(c, HITTER)[0] is True
    assert bba.ensure_current(c) == []                                  # in step now: nothing more to do


def test_the_tab_appears_on_first_read_with_no_hook_call(tmp_path):
    c = _legacy(_make(tmp_path, "kmh", K))
    assert bbp.page_flags(c, HITTER)[0] is True                         # usable_seasons heals on first need
    assert bbp.profile(c, HITTER, "batter", YEAR)["state"] == "ok"


def test_the_rebuilt_aggregate_matches_an_mph_league_built_from_the_same_balls(tmp_path):
    c = _legacy(_make(tmp_path, "kmh", K))
    bba.ensure_current(c)
    m = _make(tmp_path, "mph", 1.0)
    cm = get_connection(m)
    bba.refresh(cm, m)
    q = "SELECT player_id, side, pa, bip, hard_n, sweet_n, barrel_n, gb_n, ld_n, fb_n, pu_n FROM batted_ball_season ORDER BY player_id, side"
    assert c.execute(q).fetchall() == cm.execute(q).fetchall()
    a, b = (x.execute("SELECT MAX(max_ev), SUM(sum_ev) FROM batted_ball_season").fetchone() for x in (c, cm))
    assert a == pytest.approx(b)


def test_an_mph_league_is_not_rebuilt_and_its_signature_is_untouched(tmp_path):
    d = _make(tmp_path, "mph", 1.0)
    c = get_connection(d)
    assert bba.refresh(c, d) == [YEAR]
    before = c.execute("SELECT source_sig, built_at FROM batted_ball_league_season").fetchone()
    calls = []
    orig = bba.build_season
    bba.build_season = lambda *a, **k: calls.append(a) or orig(*a, **k)           # type: ignore[assignment]
    try:
        assert bba.ensure_current(c) == [] and bba.usable_seasons(c) == [YEAR]
    finally:
        bba.build_season = orig                                                 # type: ignore[assignment]
    assert calls == []
    assert c.execute("SELECT source_sig, built_at FROM batted_ball_league_season").fetchone() == before
    assert not before[0].endswith(":kmh")


def test_a_season_with_no_aggregate_is_not_built_by_the_heal(tmp_path):
    d = _make(tmp_path, "kmh", K)
    c = get_connection(d)
    assert bba.ensure_current(c) == [] and bba.usable_seasons(c) == []
    assert c.execute("SELECT COUNT(*) FROM batted_ball_league_season").fetchone()[0] == 0


def test_concurrent_callers_rebuild_a_season_once(tmp_path):
    d = _make(tmp_path, "kmh", K)
    _legacy(d).close()
    calls, orig = [], bba.build_season
    gate = threading.Barrier(6)
    results = []

    def build(*a, **k):
        calls.append(a[2])
        return orig(*a, **k)

    def worker():
        c = get_connection(d)
        gate.wait()
        results.append(bba.usable_seasons(c))
        c.close()

    bba.build_season = build                                                    # type: ignore[assignment]
    try:
        ts = [threading.Thread(target=worker) for _ in range(6)]
        [t.start() for t in ts]
        [t.join(60) for t in ts]
    finally:
        bba.build_season = orig                                                 # type: ignore[assignment]
    assert calls == [YEAR]
    assert results == [[YEAR]] * 6


def test_a_failed_rebuild_keeps_the_tab_hidden_raises_nothing_and_is_not_retried_at_once(tmp_path, monkeypatch):
    c = _legacy(_make(tmp_path, "kmh", K))
    calls = []

    def boom(*a, **k):
        calls.append(1)
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(bba, "build_season", boom)
    assert bba.usable_seasons(c) == []
    assert bbp.page_flags(c, HITTER) == (False, False)
    assert bba.ensure_current(c) == []
    assert calls == [1]                                                          # remembered: no rebuild storm
    monkeypatch.undo()
    bba.clear_heal_state()
    assert bba.usable_seasons(c) == [YEAR]                                       # a later try, after the fault clears, works


def test_an_in_memory_database_is_never_rebuilt():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE batted_ball_league_season (year INTEGER, source_sig TEXT)")
    c.execute("INSERT INTO batted_ball_league_season VALUES (2034, '1:2')")
    assert bba.ensure_current(c) == []


def test_the_post_refresh_path_heals_even_when_no_pull_is_needed(tmp_path, monkeypatch):
    monkeypatch.setenv("STATSPP_ALLOW_ATBATS_SPAWN", "1")
    d = _make(tmp_path, "kmh", K)
    _legacy(d).close()
    monkeypatch.setattr(refresh.subprocess, "Popen", lambda *a, **k: pytest.fail("no pull is needed, nothing is spawned"))
    refresh._spawn_atbats_ingest(d)
    c = get_connection(d)
    assert c.execute("SELECT source_sig FROM batted_ball_league_season").fetchone()[0].endswith(":kmh")
