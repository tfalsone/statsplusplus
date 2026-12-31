"""tests/test_plate_appearances.py — plate_appearances table and /atbats ingest (#145 slice 2).

Offline: the client is stubbed with the redacted real sample in ``tests/fixtures/atbats_sample.csv``.
No request is ever sent to StatsPlus.
"""

import logging
import os
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest

from statsplusplus.client import statsplus as client
from statsplusplus.data import atbats_ingest as ab
from statsplusplus.data import refresh
from statsplusplus.data.db import get_connection, init_schema

FIXTURE = Path(__file__).parent / "fixtures" / "atbats_sample.csv"
SAMPLE_GAMES = [12421, 12424, 12439, 12511, 12455, 12602, 14429, 14464, 747, 1967, 616, 1010, 893]


def _sample_rows():
    return client._parse_csv(FIXTURE.read_text())


@pytest.fixture
def league_dir(tmp_path):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    return d


def _count(league_dir):
    conn = get_connection(league_dir)
    try:
        return conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0]
    finally:
        conn.close()


def _play(league_dir, games):
    """Mark games as played: ``games`` is a list of (game_id, date)."""
    conn = get_connection(league_dir)
    conn.executemany("INSERT OR REPLACE INTO games (game_id, date, played) VALUES (?,?,1)", games)
    conn.commit()
    conn.close()


# --------------------------------------------------------------------------- schema


def test_schema_has_table_columns_and_indexes(league_dir):
    conn = get_connection(league_dir)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(plate_appearances)")}
    assert {"pa_id", "year", "date", "time", "game_id", "game_type", "batter_id",
            "pitcher_id", "team_id", "inning", "outs", "result", "exit_velo",
            "launch_angle", "sprint_speed", "hit_loc", "hit_xy"} <= cols
    idx = {r[1]: [c[2] for c in conn.execute(f"PRAGMA index_info({r[1]})")]
           for r in conn.execute("PRAGMA index_list(plate_appearances)")}
    assert ["batter_id", "date"] == next(v[:2] for v in idx.values() if v[:1] == ["batter_id"])
    assert ["pitcher_id", "date"] == next(v[:2] for v in idx.values() if v[:1] == ["pitcher_id"])
    assert ["game_id"] in idx.values()          # the "which games have rows" check must not scan the table
    conn.close()


def test_init_schema_twice_keeps_rows(league_dir):
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, _sample_rows())
    conn.commit()
    conn.close()
    init_schema(league_dir)
    assert _count(league_dir) == 21


# --------------------------------------------------------------------------- upsert


def test_upsert_is_idempotent_and_maps_columns(league_dir):
    conn = get_connection(league_dir)
    rows = _sample_rows()
    assert ab.upsert_plate_appearances(conn, rows) == 21
    assert ab.upsert_plate_appearances(conn, rows) == 21
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0] == 21
    r = conn.execute("SELECT * FROM plate_appearances WHERE pa_id=2").fetchone()
    assert (r["batter_id"], r["pitcher_id"], r["game_id"], r["date"]) == (232, 33237, 12421, "2034-02-23")
    assert r["year"] == 2034
    assert (r["exit_velo"], r["launch_angle"], r["sprint_speed"]) == (60.0, 88, 30)
    conn.close()


def test_unchanged_rows_are_not_rewritten(league_dir):
    """A steady-state refresh re-reads the whole season; identical rows must cost no write."""
    conn = get_connection(league_dir)
    rows = _sample_rows()
    ab.upsert_plate_appearances(conn, rows)
    before = conn.total_changes
    ab.upsert_plate_appearances(conn, rows)
    assert conn.total_changes == before
    ab.upsert_plate_appearances(conn, [dict(rows[0], result=9)])
    assert conn.total_changes == before + 1
    conn.close()


def test_no_batted_ball_stores_null_contact_fields(league_dir):
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, _sample_rows())
    r = conn.execute("SELECT * FROM plate_appearances WHERE pa_id=8").fetchone()   # a walk: velo 0.0
    assert r["result"] == 2
    assert r["exit_velo"] is None and r["launch_angle"] is None and r["sprint_speed"] is None
    n_batted = conn.execute("SELECT COUNT(*) FROM plate_appearances WHERE exit_velo IS NOT NULL").fetchone()[0]
    expected = sum(1 for x in _sample_rows() if float(x["exit_velo"]) > 0)
    assert n_batted == expected
    conn.close()


def test_changed_row_is_replaced_not_duplicated(league_dir):
    conn = get_connection(league_dir)
    rows = _sample_rows()
    ab.upsert_plate_appearances(conn, rows)
    ab.upsert_plate_appearances(conn, [dict(rows[0], result=9)])
    assert conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0] == 21
    assert conn.execute("SELECT result FROM plate_appearances WHERE pa_id=2").fetchone()[0] == 9
    conn.close()


def test_same_pa_id_in_two_seasons_is_two_rows(league_dir):
    """Whether ids repeat after a rollover is not verified; the key includes the season as a precaution."""
    conn = get_connection(league_dir)
    r = _sample_rows()[0]
    ab.upsert_plate_appearances(conn, [r, dict(r, date="2035-04-02")])
    assert conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0] == 2
    assert sorted(x[0] for x in conn.execute("SELECT year FROM plate_appearances")) == [2034, 2035]
    conn.close()


def test_row_without_a_usable_season_is_skipped(league_dir):
    conn = get_connection(league_dir)
    r = _sample_rows()[0]
    n = ab.upsert_plate_appearances(conn, [dict(r, date=""), dict(r, id=None), dict(r, date="garbage"), r])
    assert n == 1
    assert conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0] == 1
    conn.close()


def test_season_of():
    assert ab.season_of("2034-02-23") == 2034
    assert ab.season_of("") is None and ab.season_of(None) is None and ab.season_of("x") is None


# --------------------------------------------------------------------------- what is still needed


def test_needed_false_without_played_games(league_dir):
    conn = get_connection(league_dir)
    conn.execute("INSERT INTO games (game_id, date, played) VALUES (1, '2034-04-01', 0)")
    conn.commit()
    assert ab.atbats_needed(conn) is False
    conn.close()


def test_needed_true_when_nothing_stored_and_games_played(league_dir):
    _play(league_dir, [(1, "2034-04-01")])
    conn = get_connection(league_dir)
    assert ab.atbats_needed(conn) is True
    conn.close()


def test_needed_false_when_every_played_game_has_rows(league_dir):
    _play(league_dir, [(g, "2034-04-01") for g in SAMPLE_GAMES])
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, _sample_rows())
    conn.commit()
    assert ab.atbats_needed(conn) is False
    conn.close()


def test_needed_when_a_second_game_on_the_same_day_has_no_rows(league_dir):
    """Tie day: PAs for one game of 2034-02-23 are stored, a later game of that day is not (partial day)."""
    _play(league_dir, [(12421, "2034-02-23"), (99999, "2034-02-23")])
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, _sample_rows())
    conn.commit()
    assert ab.atbats_needed(conn) is True
    conn.close()


def test_needed_when_an_older_game_has_no_rows(league_dir):
    _play(league_dir, [(g, "2034-04-01") for g in SAMPLE_GAMES] + [(88888, "2034-01-15")])
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, _sample_rows())
    conn.commit()
    assert ab.atbats_needed(conn) is True
    conn.close()


def test_games_the_endpoint_does_not_serve_do_not_trigger_a_request_every_refresh(league_dir):
    """After a successful pull, the games still missing are remembered as unserved (minor-league games, say)."""
    _play(league_dir, [(g, "2034-04-01") for g in SAMPLE_GAMES] + [(77777, "2034-04-02")])
    out = ab.ingest_atbats(league_dir, _FakeClient(_sample_rows()))
    assert out["seen"] == 21
    conn = get_connection(league_dir)
    assert ab.atbats_needed(conn) is False              # 77777 was tried and not served
    conn.execute("INSERT INTO games (game_id, date, played) VALUES (77778, '2034-04-03', 1)")
    conn.commit()
    assert ab.atbats_needed(conn) is True               # a new unserved game: ask again
    conn.close()


def test_failed_pull_is_retried_on_the_next_run(league_dir):
    """A failed pull records nothing, so the next call (even with no new game date) asks again."""
    _play(league_dir, [(12421, "2034-02-23")])
    assert ab.ingest_atbats(league_dir, _FakeClient(exc=RuntimeError("boom"))) is None
    conn = get_connection(league_dir)
    assert ab.atbats_needed(conn) is True
    conn.close()
    out = ab.ingest_atbats(league_dir, _FakeClient(_sample_rows()))
    assert out["seen"] == 21 and _count(league_dir) == 21


def _age_pull(league_dir, hours):
    """Pretend the last successful pull happened ``hours`` ago."""
    from datetime import datetime, timedelta, timezone
    conn = get_connection(league_dir)
    conn.execute("UPDATE atbats_pull SET pulled_at=?",
                 ((datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(),))
    conn.commit()
    conn.close()


def test_empty_answer_is_asked_again_after_a_day_not_before(league_dir):
    _play(league_dir, [(1, "2034-04-01")])
    assert ab.ingest_atbats(league_dir, _FakeClient([]))["seen"] == 0
    conn = get_connection(league_dir)
    conn.execute("INSERT INTO games (game_id, date, played) VALUES (2, '2034-04-02', 1)")
    conn.commit()
    assert ab.atbats_needed(conn) is False              # a new game, but the league had no data minutes ago
    conn.close()
    _age_pull(league_dir, 25)
    conn = get_connection(league_dir)
    assert ab.atbats_needed(conn) is True
    conn.close()


def test_offseason_empty_answer_is_still_reprobed_by_wall_clock(league_dir):
    """No new game ever arrives in the offseason; the wall clock alone must bring the retry."""
    _play(league_dir, [(1, "2034-09-30")])
    ab.ingest_atbats(league_dir, _FakeClient([]))
    _age_pull(league_dir, 25)
    conn = get_connection(league_dir)
    assert ab.atbats_needed(conn) is True
    conn.close()


def test_data_imported_after_the_last_game_is_picked_up(league_dir):
    """Same game set, data arrives later: the id-set hash is unchanged but a day later we look again."""
    _play(league_dir, [(g, "2034-09-30") for g in SAMPLE_GAMES])
    ab.ingest_atbats(league_dir, _FakeClient([]))        # imported nothing yet
    conn = get_connection(league_dir)
    assert ab.atbats_needed(conn) is False
    conn.close()
    _age_pull(league_dir, 25)
    out = ab.ingest_atbats(league_dir, _FakeClient(_sample_rows()))
    assert out["seen"] == 21 and _count(league_dir) == 21


def test_unserved_games_are_reprobed_after_a_day(league_dir):
    _play(league_dir, [(g, "2034-04-01") for g in SAMPLE_GAMES] + [(77777, "2034-04-02")])
    ab.ingest_atbats(league_dir, _FakeClient(_sample_rows()))
    conn = get_connection(league_dir)
    assert ab.atbats_needed(conn) is False
    conn.close()
    _age_pull(league_dir, 25)
    conn = get_connection(league_dir)
    assert ab.atbats_needed(conn) is True
    conn.close()


def test_only_current_season_games_count_as_missing(league_dir):
    _play(league_dir, [(g, "2034-04-01") for g in SAMPLE_GAMES] + [(55555, "2033-06-01")])
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, _sample_rows())
    conn.commit()
    assert ab.atbats_needed(conn) is False              # the 2033 game is last season's: ignored
    conn.close()


# --------------------------------------------------------------------------- ingest


class _FakeClient:
    def __init__(self, rows=None, exc=None):
        self.rows, self.exc, self.calls = rows, exc, 0

    def iter_atbats(self, strict=False):
        self.strict = strict
        self.calls += 1
        if self.exc:
            raise self.exc
        return iter(self.rows or [])


def test_ingest_stores_rows_then_is_incremental(league_dir):
    _play(league_dir, [(12421, "2034-02-23")])
    rows = _sample_rows()
    out = ab.ingest_atbats(league_dir, _FakeClient(rows[:15]))
    assert out["seen"] == 15 and _count(league_dir) == 15
    _play(league_dir, [(14464, "2034-03-26")])           # a new game was played: the API returns everything again
    ab.ingest_atbats(league_dir, _FakeClient(rows))
    assert _count(league_dir) == 21


def test_ingest_skips_the_request_when_nothing_is_missing(league_dir):
    fake = _FakeClient(_sample_rows())
    assert ab.ingest_atbats(league_dir, fake) is None     # no played game: no request at all
    assert fake.calls == 0


def test_not_imported_league_stores_nothing_and_logs_below_warning(league_dir, caplog):
    _play(league_dir, [(1, "2034-04-01")])
    with caplog.at_level(logging.DEBUG):
        out = ab.ingest_atbats(league_dir, _FakeClient([]))
    assert out["seen"] == 0 and _count(league_dir) == 0
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_client_error_is_non_fatal_and_warns(league_dir, caplog):
    _play(league_dir, [(1, "2034-04-01")])
    with caplog.at_level(logging.DEBUG):
        out = ab.ingest_atbats(league_dir, _FakeClient(exc=RuntimeError("boom")))
    assert out is None and _count(league_dir) == 0
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_token_expired_is_non_fatal(league_dir):
    _play(league_dir, [(1, "2034-04-01")])
    assert ab.ingest_atbats(league_dir, _FakeClient(exc=client.TokenExpiredError("x"))) is None


def test_ingest_stages_the_download_and_holds_no_write_lock(league_dir, monkeypatch):
    """While the response is still being read nothing is written to the table and another writer is not blocked."""
    _play(league_dir, [(12421, "2034-02-23")])
    monkeypatch.setattr(ab, "CHUNK", 5)
    rows = _sample_rows()[:12]
    seen_by_other = []

    class _Spy:
        def iter_atbats(self, strict=False):
            for i, r in enumerate(rows):
                other = sqlite3.connect(str(league_dir / "league.db"), timeout=0.2)
                seen_by_other.append((i, other.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0]))
                other.execute("INSERT OR REPLACE INTO games (game_id, date, played) VALUES (99999, '2034-02-24', 0)")
                other.commit()                                  # raises 'database is locked' if the ingest held the lock
                other.close()
                yield r

    out = ab.ingest_atbats(league_dir, _Spy())
    assert out["seen"] == 12 and _count(league_dir) == 12
    assert all(n == 0 for _, n in seen_by_other)              # written once, after the whole response was read


def test_ingest_has_its_own_lock(league_dir):
    """A second ingest while one is running does nothing (no request). The test's own pid is a live pid."""
    from statsplusplus.data.refresh import acquire_refresh_lock
    _play(league_dir, [(1, "2034-04-01")])
    ok, _ = acquire_refresh_lock(league_dir, lock_name=ab.LOCK_NAME)
    assert ok
    lock = league_dir / ab.LOCK_NAME
    try:
        fake = _FakeClient(_sample_rows())
        assert ab.ingest_atbats(league_dir, fake) is None
        assert fake.calls == 0
    finally:
        lock.unlink()
    out = ab.ingest_atbats(league_dir, _FakeClient(_sample_rows()))
    assert out["seen"] == 21
    assert not (league_dir / ab.LOCK_NAME).exists()       # released


def test_ingest_lock_is_separate_from_the_refresh_lock(league_dir):
    """A refresh holding its lock does not stop the ingest, and the ingest never takes the refresh lock."""
    from statsplusplus.data.refresh import acquire_refresh_lock
    _play(league_dir, [(1, "2034-04-01")])
    ok, _ = acquire_refresh_lock(league_dir)
    assert ok
    out = ab.ingest_atbats(league_dir, _FakeClient(_sample_rows()))
    assert out["seen"] == 21
    assert (league_dir / ".refresh.lock").exists()
    (league_dir / ".refresh.lock").unlink()


# --------------------------------------------------------------------------- deferral from refresh


def _stub_main(tmp_path, monkeypatch, calls, *, stored="", date="2034-05-01"):
    league_dir = tmp_path / "lg"
    (league_dir / "config").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(refresh, "get_league_dir", lambda: league_dir)
    monkeypatch.setattr(refresh, "BASE", tmp_path)
    monkeypatch.setattr(refresh, "_cfg", SimpleNamespace(my_team_id=1, year=2034))
    monkeypatch.setattr(refresh.client, "get_date", lambda: date)
    monkeypatch.setattr(refresh, "_stored_game_date", lambda: stored)
    monkeypatch.setattr(refresh, "_maybe_refresh_token", lambda d: None)
    monkeypatch.setattr(refresh, "refresh_league", lambda *a, **k: calls.append("pull"))
    monkeypatch.setattr(refresh, "update_state", lambda *a, **k: None)
    for name in ("_run_calibrate", "_run_evaluation_engine", "_run_fv_calc"):
        monkeypatch.setattr(refresh, name, lambda *a, **k: None)
    monkeypatch.setattr(refresh, "_run_development_rates", lambda *a, **k: None)
    monkeypatch.setattr(refresh, "_run_outcome_validation", lambda *a, **k: None)
    monkeypatch.setattr(refresh, "mark_refresh_complete", lambda d: calls.append("complete"))
    monkeypatch.setattr(refresh, "release_refresh_lock", lambda d, **k: calls.append("unlock"))
    monkeypatch.setattr(refresh, "_spawn_atbats_ingest", lambda d: calls.append("spawn"))
    return league_dir


def test_main_defers_the_atbats_pull_until_the_refresh_is_complete_and_unlocked(tmp_path, monkeypatch):
    calls = []
    _stub_main(tmp_path, monkeypatch, calls)
    monkeypatch.setattr(sys, "argv", ["refresh.py", "--force"])
    refresh.main()
    assert calls.index("complete") < calls.index("unlock") < calls.index("spawn")


def test_main_spawns_after_the_lock_even_with_no_fv(tmp_path, monkeypatch):
    calls = []
    _stub_main(tmp_path, monkeypatch, calls)
    monkeypatch.setattr(sys, "argv", ["refresh.py", "--force", "--no-fv"])
    refresh.main()
    assert calls[-1] == "spawn" and calls.index("unlock") < calls.index("spawn")


def test_main_still_spawns_when_the_game_date_is_unchanged(tmp_path, monkeypatch):
    """A pull that failed earlier is retried on the next refresh even though the /date gate skips the refresh."""
    calls = []
    _stub_main(tmp_path, monkeypatch, calls, stored="2034-05-01", date="2034-05-01")
    monkeypatch.setattr(sys, "argv", ["refresh.py"])
    refresh.main()
    assert calls == ["spawn"]


def test_a_failing_spawn_never_fails_the_refresh(tmp_path, monkeypatch):
    monkeypatch.setenv("STATSPP_ALLOW_ATBATS_SPAWN", "1")
    calls = []
    league_dir = _stub_main(tmp_path, monkeypatch, calls)
    init_schema(league_dir)
    conn = get_connection(league_dir)
    conn.execute("INSERT INTO games (game_id, date, played) VALUES (1, '2034-04-01', 1)")
    conn.commit()
    conn.close()
    monkeypatch.undo()                                    # use the real spawn, with a Popen that fails
    monkeypatch.setenv("STATSPP_ALLOW_ATBATS_SPAWN", "1")
    spawned = []
    monkeypatch.setattr(refresh, "get_league_dir", lambda: league_dir)

    def _boom(*a, **k):
        spawned.append(a)
        raise OSError("no fork")

    monkeypatch.setattr(refresh.subprocess, "Popen", _boom)
    refresh._spawn_atbats_ingest(league_dir)              # must not raise
    assert spawned


def test_spawn_is_detached_and_targets_this_league(tmp_path, monkeypatch):
    monkeypatch.setenv("STATSPP_ALLOW_ATBATS_SPAWN", "1")
    league_dir = tmp_path / "data" / "xl"
    (league_dir / "config").mkdir(parents=True)
    init_schema(league_dir)
    _play(league_dir, [(1, "2034-04-01")])
    seen = {}

    class _P:
        def __init__(self, cmd, **kw):
            seen["cmd"], seen["kw"] = cmd, kw

    monkeypatch.setattr(refresh.subprocess, "Popen", _P)
    refresh._spawn_atbats_ingest(league_dir)
    assert seen["cmd"][-2:] == ["-m", "statsplusplus.data.atbats_ingest"] or \
        seen["cmd"][1:3] == ["-m", "statsplusplus.data.atbats_ingest"]
    kw = seen["kw"]
    assert kw["env"]["STATSPP_LEAGUE"] == "xl"
    assert Path(kw["env"]["STATSPP_DATA_DIR"]) == league_dir.parent
    assert kw["stdin"] == kw["stdout"] == kw["stderr"] == refresh.subprocess.DEVNULL
    assert kw.get("start_new_session") or kw.get("creationflags")


def test_spawn_does_nothing_when_no_pull_is_needed(tmp_path, monkeypatch):
    monkeypatch.setenv("STATSPP_ALLOW_ATBATS_SPAWN", "1")
    league_dir = tmp_path / "lg"
    (league_dir / "config").mkdir(parents=True)
    init_schema(league_dir)                               # no played games
    called = []
    monkeypatch.setattr(refresh.subprocess, "Popen", lambda *a, **k: called.append(1))
    refresh._spawn_atbats_ingest(league_dir)
    assert called == []


def test_ingest_cli_runs_one_ingest_for_the_active_league(league_dir, monkeypatch):
    _play(league_dir, [(12421, "2034-02-23")])
    monkeypatch.setattr(ab, "get_league_dir", lambda: league_dir)
    monkeypatch.setattr(ab, "client", _FakeClient(_sample_rows()))
    ab.main()
    assert _count(league_dir) == 21


# --------------------------------------------------------------------------- review round 2


def test_ingest_asks_the_client_for_a_strict_read(league_dir):
    _play(league_dir, [(1, "2034-04-01")])
    fake = _FakeClient(_sample_rows())
    ab.ingest_atbats(league_dir, fake)
    assert fake.strict is True


def test_an_error_page_is_a_failed_pull_not_an_empty_answer(league_dir, monkeypatch):
    """F7: a login/error page or a 204 must not record an empty answer (which would start a blackout)."""
    _play(league_dir, [(1, "2034-04-01")])
    for body in ("<html>please sign in</html>", "", "Request too soon, wait"):
        monkeypatch.setattr(client, "_get", lambda path, params=None, b=body: b)
        assert ab.ingest_atbats(league_dir, client) is None
        conn = get_connection(league_dir)
        assert conn.execute("SELECT COUNT(*) FROM atbats_pull").fetchone()[0] == 0
        assert ab.atbats_needed(conn) is True
        conn.close()


def test_not_imported_message_and_header_only_csv_are_genuine_empty_answers(league_dir, monkeypatch):
    _play(league_dir, [(1, "2034-04-01")])
    monkeypatch.setattr(client, "_get", lambda path, params=None: "At-bat data has not been imported for this league yet.")
    assert ab.ingest_atbats(league_dir, client)["seen"] == 0
    conn = get_connection(league_dir)
    assert conn.execute("SELECT was_empty FROM atbats_pull").fetchone()[0] == 1
    conn.close()


def test_ingest_never_raises_even_when_the_database_cannot_be_opened(league_dir, monkeypatch):
    """F5: the connection and the need check are inside the guard."""
    def _boom(*a, **k):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(ab, "get_connection", _boom)
    assert ab.ingest_atbats(league_dir, _FakeClient(_sample_rows())) is None


def test_cli_logs_a_crash_instead_of_dying_silently(league_dir, monkeypatch, caplog):
    monkeypatch.setattr(ab, "get_league_dir", lambda: league_dir)

    def _boom(*a, **k):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(ab, "ingest_atbats", _boom)
    with caplog.at_level(logging.DEBUG):
        ab.main()                                          # does not raise
    assert any(r.levelno >= logging.ERROR and "kaboom" in (r.exc_text or r.getMessage() or "")
               or (r.exc_info and "kaboom" in str(r.exc_info[1])) for r in caplog.records)


def test_spawn_is_off_under_pytest_unless_opted_in(tmp_path, monkeypatch):
    """F5: a test run that reaches the real spawn must never start a process by accident."""
    league_dir = tmp_path / "lg"
    (league_dir / "config").mkdir(parents=True)
    init_schema(league_dir)
    _play(league_dir, [(1, "2034-04-01")])
    monkeypatch.delenv("STATSPP_ALLOW_ATBATS_SPAWN", raising=False)
    called = []
    monkeypatch.setattr(refresh.subprocess, "Popen", lambda *a, **k: called.append(1))
    refresh._spawn_atbats_ingest(league_dir)
    assert called == []


def test_spawn_skipped_while_a_refresh_is_running(tmp_path, monkeypatch):
    """F3: the unchanged-date path must not start an ingest next to a live refresh."""
    monkeypatch.setenv("STATSPP_ALLOW_ATBATS_SPAWN", "1")
    league_dir = tmp_path / "lg"
    (league_dir / "config").mkdir(parents=True)
    init_schema(league_dir)
    _play(league_dir, [(1, "2034-04-01")])
    called = []
    monkeypatch.setattr(refresh.subprocess, "Popen", lambda *a, **k: called.append(1))
    ok, _ = refresh.acquire_refresh_lock(league_dir)       # our own live pid, fresh
    assert ok
    refresh._spawn_atbats_ingest(league_dir)
    assert called == []
    refresh.release_refresh_lock(league_dir)
    refresh._spawn_atbats_ingest(league_dir)
    assert called == [1]


def test_spawn_passes_the_last_render_time_so_the_child_paces_itself(tmp_path, monkeypatch):
    """F6: the child process has no memory of the refresh's paced requests; the parent hands over the time."""
    import time
    monkeypatch.setenv("STATSPP_ALLOW_ATBATS_SPAWN", "1")
    league_dir = tmp_path / "data" / "xl"
    (league_dir / "config").mkdir(parents=True)
    init_schema(league_dir)
    _play(league_dir, [(1, "2034-04-01")])
    seen = {}
    monkeypatch.setattr(refresh.subprocess, "Popen", lambda cmd, **kw: seen.update(kw))
    monkeypatch.setattr(client, "_last_render_ts", time.monotonic() - 10)
    refresh._spawn_atbats_ingest(league_dir)
    epoch = float(seen["env"]["STATSPP_LAST_RENDER_EPOCH"])
    assert abs(epoch - (time.time() - 10)) < 2


def test_no_last_render_means_no_env_var(tmp_path, monkeypatch):
    monkeypatch.setenv("STATSPP_ALLOW_ATBATS_SPAWN", "1")
    monkeypatch.delenv("STATSPP_LAST_RENDER_EPOCH", raising=False)
    league_dir = tmp_path / "data" / "xl"
    (league_dir / "config").mkdir(parents=True)
    init_schema(league_dir)
    _play(league_dir, [(1, "2034-04-01")])
    seen = {}
    monkeypatch.setattr(refresh.subprocess, "Popen", lambda cmd, **kw: seen.update(kw))
    monkeypatch.setattr(client, "_last_render_ts", 0.0)
    refresh._spawn_atbats_ingest(league_dir)
    assert "STATSPP_LAST_RENDER_EPOCH" not in seen["env"]


def test_child_seeds_its_pacing_clock_from_the_parent(league_dir, monkeypatch):
    import time
    _play(league_dir, [(12421, "2034-02-23")])
    monkeypatch.setattr(ab, "get_league_dir", lambda: league_dir)
    monkeypatch.setattr(ab, "client", _FakeClient(_sample_rows()))
    seeded = []
    monkeypatch.setattr(ab, "_seed_pacing", lambda v: seeded.append(v))
    monkeypatch.setenv("STATSPP_LAST_RENDER_EPOCH", str(time.time() - 5))
    ab.main()
    assert len(seeded) == 1 and abs(seeded[0] - (time.time() - 5)) < 2


def test_seed_last_render_sets_the_monotonic_clock(monkeypatch):
    import time
    monkeypatch.setattr(client, "_last_render_ts", 0.0)
    client.seed_last_render(time.time() - 10)
    assert abs((time.monotonic() - client._last_render_ts) - 10) < 2
    assert abs((time.time() - client.last_render_epoch()) - 10) < 2


def test_seed_ignores_a_stale_or_bogus_time(monkeypatch):
    import time
    monkeypatch.setattr(client, "_last_render_ts", 0.0)
    client.seed_last_render(time.time() - 3600)            # long ago: nothing to wait for
    assert client._last_render_ts == 0.0
    client.seed_last_render(time.time() + 3600)            # in the future: clock skew, ignore
    assert client._last_render_ts == 0.0


# --- locks (F2, F4)


class _FakeKernel32:
    """Stands in for ctypes.windll.kernel32."""

    def __init__(self, handle=1, exit_code=259, last_error=0):
        self.handle, self.exit_code, self.last_error = handle, exit_code, last_error
        self.closed = []

    def OpenProcess(self, access, inherit, pid):
        self.access = access
        return self.handle

    def GetLastError(self):
        return self.last_error

    def GetExitCodeProcess(self, handle, ref):
        ref._obj.value = self.exit_code
        return 1

    def CloseHandle(self, handle):
        self.closed.append(handle)


def test_windows_liveness_never_terminates_and_reads_the_exit_code():
    k = _FakeKernel32(exit_code=259)                      # STILL_ACTIVE
    assert refresh._pid_alive_windows(123, k) is True
    assert k.access == 0x1000                             # PROCESS_QUERY_LIMITED_INFORMATION only
    assert k.closed == [1]
    assert refresh._pid_alive_windows(123, _FakeKernel32(exit_code=0)) is False


def test_windows_liveness_for_missing_and_protected_processes():
    assert refresh._pid_alive_windows(123, _FakeKernel32(handle=0, last_error=87)) is False   # no such pid
    assert refresh._pid_alive_windows(123, _FakeKernel32(handle=0, last_error=5)) is True     # access denied


def test_pid_alive_uses_the_windows_check_only_on_windows(monkeypatch):
    monkeypatch.setattr(refresh.os, "name", "nt")
    monkeypatch.setattr(refresh, "_pid_alive_windows", lambda pid, k=None: pid == 42)
    monkeypatch.setattr(refresh.os, "kill", lambda *a: (_ for _ in ()).throw(AssertionError("os.kill on Windows")))
    assert refresh._pid_alive(42) is True and refresh._pid_alive(43) is False


def test_lock_creation_is_atomic_when_another_process_wins_the_race(tmp_path, monkeypatch):
    """F4: the lock is created with an exclusive create, so a competitor that appears after our check wins."""
    import json
    d = tmp_path / "lg"
    d.mkdir()
    real_link = os.link

    def racing_link(src, dst, *a, **k):
        Path(dst).write_text(json.dumps({"pid": os.getpid(), "started_at": datetime_now_iso()}))
        return real_link(src, dst, *a, **k)               # now raises FileExistsError

    monkeypatch.setattr(refresh.os, "link", racing_link)
    ok, detail = refresh.acquire_refresh_lock(d)
    assert ok is False and "already" in detail.lower()


def datetime_now_iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def test_stale_lock_is_still_reclaimed_with_the_exclusive_create(tmp_path):
    import json
    d = tmp_path / "lg"
    d.mkdir()
    (d / ".refresh.lock").write_text(json.dumps({"pid": 99999999, "started_at": datetime_now_iso()}))
    ok, _ = refresh.acquire_refresh_lock(d)
    assert ok is True
    assert json.loads((d / ".refresh.lock").read_text())["pid"] == os.getpid()
    assert not list(d.glob(".refresh.lock.*"))             # no stray temp or stale files left behind
