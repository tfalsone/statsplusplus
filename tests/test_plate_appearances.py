"""tests/test_plate_appearances.py — plate_appearances table and /atbats ingest (#145 slice 2).

Offline: the client is stubbed with the redacted real sample in ``tests/fixtures/atbats_sample.csv``.
No request is ever sent to StatsPlus.
"""

import logging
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


def test_no_batted_ball_stores_null_contact_fields(league_dir):
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, _sample_rows())
    r = conn.execute("SELECT * FROM plate_appearances WHERE pa_id=8").fetchone()   # a strikeout: velo 0.0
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
    changed = dict(rows[0], result=9)
    ab.upsert_plate_appearances(conn, [changed])
    assert conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0] == 21
    assert conn.execute("SELECT result FROM plate_appearances WHERE pa_id=2").fetchone()[0] == 9
    conn.close()


def test_same_pa_id_in_two_seasons_is_two_rows(league_dir):
    """OOTP wipes the at-bat table at rollover, so ids can repeat; the key includes the season."""
    conn = get_connection(league_dir)
    r = _sample_rows()[0]
    ab.upsert_plate_appearances(conn, [r, dict(r, date="2035-04-02")])
    assert conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0] == 2
    assert sorted(x[0] for x in conn.execute("SELECT year FROM plate_appearances")) == [2034, 2035]
    conn.close()


def test_year_is_null_when_date_is_unusable_and_row_still_stored(league_dir):
    conn = get_connection(league_dir)
    r = _sample_rows()[0]
    ab.upsert_plate_appearances(conn, [dict(r, date="")])
    ab.upsert_plate_appearances(conn, [dict(r, date="")])    # still idempotent without a year
    assert conn.execute("SELECT year FROM plate_appearances").fetchall()[0][0] is None
    assert conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0] == 1
    conn.close()


def test_season_of():
    assert ab.season_of("2034-02-23") == 2034
    assert ab.season_of("") is None and ab.season_of(None) is None and ab.season_of("x") is None


# --------------------------------------------------------------------------- guard


def _games_conn(league_dir, games):
    conn = get_connection(league_dir)
    conn.executemany("INSERT INTO games (game_id, date, played) VALUES (?,?,?)", games)
    conn.commit()
    return conn


def test_needed_false_without_played_games(league_dir):
    conn = _games_conn(league_dir, [(1, "2034-04-01", 0)])
    assert ab.atbats_needed(conn) is False
    conn.close()


def test_needed_true_when_nothing_stored_and_games_played(league_dir):
    conn = _games_conn(league_dir, [(1, "2034-04-01", 1)])
    assert ab.atbats_needed(conn) is True
    conn.close()


def test_needed_compares_latest_played_game_with_latest_stored_pa(league_dir):
    conn = _games_conn(league_dir, [(1, "2034-02-23", 1)])
    ab.upsert_plate_appearances(conn, _sample_rows())
    conn.commit()
    last = conn.execute("SELECT MAX(date) FROM plate_appearances").fetchone()[0]
    conn.execute("UPDATE games SET date=?", (last,))
    assert ab.atbats_needed(conn) is False                # nothing newer than what is stored
    conn.execute("INSERT INTO games (game_id, date, played) VALUES (2, '2099-01-01', 1)")
    assert ab.atbats_needed(conn) is True
    conn.close()


# --------------------------------------------------------------------------- ingest


class _FakeClient:
    def __init__(self, rows=None, exc=None):
        self.rows, self.exc, self.calls = rows, exc, 0

    def iter_atbats(self):
        self.calls += 1
        if self.exc:
            raise self.exc
        return iter(self.rows or [])


def _seed_played_game(league_dir, date="2034-09-30"):
    conn = _games_conn(league_dir, [(1, date, 1)])
    conn.close()


def test_ingest_stores_rows_then_is_incremental(league_dir):
    _seed_played_game(league_dir)
    rows = _sample_rows()
    fake = _FakeClient(rows[:15])
    out = ab.ingest_atbats(league_dir, fake)
    assert out["seen"] == 15 and _count(league_dir) == 15
    fake2 = _FakeClient(rows)                             # the API returns everything again plus new rows
    ab.ingest_atbats(league_dir, fake2)
    assert _count(league_dir) == 21


def test_ingest_skips_the_request_when_no_new_games(league_dir):
    fake = _FakeClient(_sample_rows())
    assert ab.ingest_atbats(league_dir, fake) is None     # no played game: no request at all
    assert fake.calls == 0


def test_not_imported_league_stores_nothing_and_logs_below_warning(league_dir, caplog):
    _seed_played_game(league_dir)
    with caplog.at_level(logging.DEBUG):
        out = ab.ingest_atbats(league_dir, _FakeClient([]))
    assert out["seen"] == 0 and _count(league_dir) == 0
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_client_error_is_non_fatal_and_warns(league_dir, caplog):
    _seed_played_game(league_dir)
    with caplog.at_level(logging.DEBUG):
        out = ab.ingest_atbats(league_dir, _FakeClient(exc=RuntimeError("boom")))
    assert out is None and _count(league_dir) == 0
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_token_expired_is_non_fatal(league_dir):
    _seed_played_game(league_dir)
    assert ab.ingest_atbats(league_dir, _FakeClient(exc=client.TokenExpiredError("x"))) is None


def test_ingest_commits_in_chunks(league_dir, monkeypatch):
    _seed_played_game(league_dir)
    monkeypatch.setattr(ab, "CHUNK", 5)
    out = ab.ingest_atbats(league_dir, _FakeClient(_sample_rows()))
    assert out["seen"] == 21 and _count(league_dir) == 21


# --------------------------------------------------------------------------- refresh wiring


def test_main_runs_atbats_after_completion_marker_inside_lock_and_survives_failure(tmp_path, monkeypatch):
    calls = []
    league_dir = tmp_path / "lg"
    (league_dir / "config").mkdir(parents=True)
    monkeypatch.setattr(refresh, "get_league_dir", lambda: league_dir)
    monkeypatch.setattr(refresh, "BASE", tmp_path)
    monkeypatch.setattr(refresh, "_cfg", SimpleNamespace(my_team_id=1, year=2034))
    monkeypatch.setattr(refresh.client, "get_date", lambda: "2034-05-01")
    monkeypatch.setattr(refresh, "_maybe_refresh_token", lambda d: None)
    monkeypatch.setattr(refresh, "refresh_league", lambda *a, **k: calls.append("pull"))
    monkeypatch.setattr(refresh, "update_state", lambda *a, **k: calls.append("state"))
    for name in ("_run_calibrate", "_run_evaluation_engine", "_run_fv_calc"):
        monkeypatch.setattr(refresh, name, lambda *a, **k: calls.append(name))
    monkeypatch.setattr(refresh, "_run_development_rates", lambda *a, **k: calls.append("dev"))
    monkeypatch.setattr(refresh, "_run_outcome_validation", lambda *a, **k: calls.append("val"))
    monkeypatch.setattr(refresh, "mark_refresh_complete", lambda d: calls.append("complete"))
    monkeypatch.setattr(refresh, "release_refresh_lock", lambda d: calls.append("unlock"))

    def _boom(d, c):
        calls.append("atbats")
        raise RuntimeError("ingest blew up")

    monkeypatch.setattr(ab, "ingest_atbats", _boom)      # the real _run_atbats must swallow this
    monkeypatch.setattr(sys, "argv", ["refresh.py", "--force"])
    refresh.main()
    assert calls.index("complete") < calls.index("atbats") < calls.index("unlock")


def test_main_skips_atbats_with_no_fv_flag_is_not_special(tmp_path, monkeypatch):
    """--no-fv skips the model stages only; the at-bat step still runs after the completion marker."""
    calls = []
    league_dir = tmp_path / "lg"
    (league_dir / "config").mkdir(parents=True)
    monkeypatch.setattr(refresh, "get_league_dir", lambda: league_dir)
    monkeypatch.setattr(refresh, "BASE", tmp_path)
    monkeypatch.setattr(refresh, "_cfg", SimpleNamespace(my_team_id=1, year=2034))
    monkeypatch.setattr(refresh.client, "get_date", lambda: "2034-05-01")
    monkeypatch.setattr(refresh, "_maybe_refresh_token", lambda d: None)
    monkeypatch.setattr(refresh, "refresh_league", lambda *a, **k: None)
    monkeypatch.setattr(refresh, "update_state", lambda *a, **k: None)
    monkeypatch.setattr(refresh, "mark_refresh_complete", lambda d: calls.append("complete"))
    monkeypatch.setattr(refresh, "_run_atbats", lambda d: calls.append("atbats"))
    monkeypatch.setattr(sys, "argv", ["refresh.py", "--force", "--no-fv"])
    refresh.main()
    assert calls == ["complete", "atbats"]
