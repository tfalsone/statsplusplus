"""Each full /atbats pull is authoritative for the seasons it contains (#217, Refs #145).

The API renumbers ``id`` between imports, so ``(year, pa_id)`` is not a stable key. After a successful, complete
pull the rows of every season in the response that were not seen in it are deleted, unless the response is smaller
than what is stored for that season (a partial answer must never delete real rows).
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from statsplusplus.data import atbats_ingest as ab
from statsplusplus.data.db import get_connection, init_schema


def _pa(n: int, pa_id: int, year: int = 2034) -> dict:
    """The n-th plate appearance of a synthetic season; ``n`` fixes the content, ``pa_id`` is the API's number."""
    return {"id": pa_id, "date": f"{year}-04-{1 + n % 28:02d}", "time": 1900 + n, "game_id": 100 + n // 9,
            "game_type": 0, "player_id": 1000 + n % 40, "pitcher_id": 2000 + n % 17, "team_id": 1 + n % 5,
            "inning": 1 + n % 9, "outs": n % 3, "result": 1 + n % 6, "sac": 0, "hit_loc": n % 9,
            "hit_xy": 50 + n, "exit_velo": 80.0 + n % 30, "launch_angle": float(n % 50), "sprint_speed": 27.0}


def _pull(n: int, ids: list[int], year: int = 2034) -> list[dict]:
    return [_pa(i, ids[i], year) for i in range(n)]


class _Api:
    def __init__(self, rows=None):
        self.rows = rows

    def iter_atbats(self, strict=False):
        return iter(self.rows or [])


@pytest.fixture
def league_dir(tmp_path: Path) -> Path:
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    conn = get_connection(d)
    conn.execute("INSERT INTO games (game_id, date, played) VALUES (1, '2034-04-02', 1)")
    conn.commit()
    conn.close()
    return d


def _state(league_dir: Path, year: int = 2034) -> list[tuple]:
    conn = get_connection(league_dir)
    try:
        return sorted(tuple(r) for r in conn.execute(
            "SELECT year, date, time, game_id, batter_id, pitcher_id, inning, outs, result "
            "FROM plate_appearances WHERE year = ?", (year,)))
    finally:
        conn.close()


def _expected(rows: list[dict]) -> list[tuple]:
    return sorted((int(r["date"][:4]), r["date"], r["time"], r["game_id"], r["player_id"], r["pitcher_id"],
                   r["inning"], r["outs"], r["result"]) for r in rows)


def _force_due(league_dir: Path) -> None:
    """Make the next ingest run (a pull is otherwise skipped for 24 h when no new game appeared)."""
    conn = get_connection(league_dir)
    conn.execute("UPDATE atbats_pull SET pulled_at = '2000-01-01T00:00:00+00:00'")
    conn.commit()
    conn.close()


def _ids(n: int, offset: int) -> list[int]:
    return [offset + 7 * i for i in range(n)]


def test_renumbered_second_pull_replaces_the_first_exactly(league_dir):
    first = _pull(300, _ids(300, 10))
    second = _pull(300, _ids(300, 13))                   # same PAs, every id shifted
    second[0]["id"] = first[5]["id"]                     # an id that collides with an unrelated earlier PA
    second[5]["id"] = 99999
    assert ab.ingest_atbats(league_dir, _Api(first))["stored"] == 300
    _force_due(league_dir)
    out = ab.ingest_atbats(league_dir, _Api(second))
    assert out["stored"] == 300 and out["removed"] > 0
    assert _state(league_dir) == _expected(second)       # count and content equal the second pull


def test_normal_growth_keeps_every_row_and_removes_nothing(league_dir):
    full = _pull(400, _ids(400, 10))
    ab.ingest_atbats(league_dir, _Api(full[:300]))
    _force_due(league_dir)
    out = ab.ingest_atbats(league_dir, _Api(full))
    assert out["removed"] == 0 and _state(league_dir) == _expected(full)


def test_truncated_pull_deletes_nothing(league_dir, caplog):
    full = _pull(400, _ids(400, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    _force_due(league_dir)
    with caplog.at_level(logging.INFO):
        out = ab.ingest_atbats(league_dir, _Api(_pull(400, _ids(400, 3))[:200]))
    assert out["removed"] == 0
    assert set(_expected(full)) <= set(_state(league_dir))
    assert any(r.levelno == logging.WARNING and "not removing" in r.getMessage() for r in caplog.records)


def test_guard_tolerance_boundary(league_dir):
    n = 2000
    full = _pull(n, _ids(n, 10))
    renumbered = _pull(n, _ids(n, 5))
    short_by = int(n * ab.SWEEP_TOLERANCE)
    assert short_by >= 1
    ab.ingest_atbats(league_dir, _Api(full))
    _force_due(league_dir)
    out = ab.ingest_atbats(league_dir, _Api(renumbered[: n - short_by]))         # exactly at the tolerance: sweeps
    assert out["removed"] > 0
    _force_due(league_dir)
    ab.ingest_atbats(league_dir, _Api(renumbered))
    conn = get_connection(league_dir)
    conn.execute("DELETE FROM plate_appearances")
    conn.commit()
    conn.close()
    _force_due(league_dir)
    ab.ingest_atbats(league_dir, _Api(full))
    assert len(_state(league_dir)) == n
    _force_due(league_dir)
    out = ab.ingest_atbats(league_dir, _Api(renumbered[: n - short_by - 1]))     # one past it: keeps
    assert out["removed"] == 0


def test_empty_body_deletes_nothing(league_dir):
    full = _pull(100, _ids(100, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    _force_due(league_dir)
    ab.ingest_atbats(league_dir, _Api([]))               # "not imported" / header-only CSV
    assert _state(league_dir) == _expected(full)


def test_failed_pull_deletes_nothing(league_dir):
    full = _pull(100, _ids(100, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    _force_due(league_dir)

    class _Dies:
        def iter_atbats(self, strict=False):
            yield from _pull(50, _ids(50, 3))
            raise ValueError("connection dropped")

    assert ab.ingest_atbats(league_dir, _Dies()) is None
    assert len(_state(league_dir)) >= 100
    assert set(_expected(full)) <= set(_state(league_dir))


def test_pull_of_one_season_leaves_the_other_stored_season_alone(league_dir):
    old = _pull(120, _ids(120, 10), year=2033)
    cur = _pull(120, _ids(120, 10))
    ab.ingest_atbats(league_dir, _Api(old))
    _force_due(league_dir)
    ab.ingest_atbats(league_dir, _Api(cur))
    assert _state(league_dir, 2033) == _expected(old) and _state(league_dir, 2034) == _expected(cur)
    _force_due(league_dir)
    renumbered = _pull(120, _ids(120, 11))
    ab.ingest_atbats(league_dir, _Api(renumbered))
    assert _state(league_dir, 2033) == _expected(old)
    assert _state(league_dir, 2034) == _expected(renumbered)


def test_two_seasons_in_one_response_are_guarded_separately(league_dir):
    a = _pull(100, _ids(100, 10), 2033)
    b = _pull(100, _ids(100, 10), 2034)
    ab.ingest_atbats(league_dir, _Api(a + b))
    _force_due(league_dir)
    a2 = _pull(100, _ids(100, 11), 2033)
    out = ab.ingest_atbats(league_dir, _Api(a2 + _pull(100, _ids(100, 11), 2034)[:40]))
    assert _state(league_dir, 2033) == _expected(a2)      # complete season: swept
    assert set(_expected(b)) <= set(_state(league_dir, 2034))   # short season: kept
    assert out["removed"] > 0


def test_first_ever_pull_stores_everything(league_dir):
    rows = _pull(250, _ids(250, 10))
    out = ab.ingest_atbats(league_dir, _Api(rows))
    assert out == {"seen": 250, "stored": 250, "removed": 0}
    assert _state(league_dir) == _expected(rows)


def test_existing_duplicates_are_cleaned_by_the_next_pull(league_dir):
    """The live shape: two renumbered pulls left two copies of many PAs; the next pull leaves exactly one."""
    first = _pull(200, _ids(200, 10))
    second = _pull(200, _ids(200, 3))
    conn = get_connection(league_dir)
    for rows in (first, second):                         # seed both by plain upsert, as the old code did
        ab.upsert_plate_appearances(conn, rows)
    conn.commit()
    conn.close()
    assert len(_state(league_dir)) > 200
    out = ab.ingest_atbats(league_dir, _Api(second))
    assert out["stored"] == 200 and out["removed"] > 0
    assert _state(league_dir) == _expected(second)


def test_chunking_does_not_change_the_result(league_dir, monkeypatch):
    monkeypatch.setattr(ab, "CHUNK", 7)
    first = _pull(100, _ids(100, 10))
    second = _pull(100, _ids(100, 4))
    ab.ingest_atbats(league_dir, _Api(first))
    _force_due(league_dir)
    ab.ingest_atbats(league_dir, _Api(second))
    assert _state(league_dir) == _expected(second)


def test_stale_rows_disappear_from_the_aggregates(league_dir, monkeypatch):
    """The batted-ball aggregate is rebuilt from the swept table, so a stale copy no longer counts."""
    from statsplusplus.data import batted_ball_aggregate as agg
    monkeypatch.setattr(agg, "MIN_LEAGUE_BIP", 10)
    first = _pull(300, _ids(300, 10))
    second = _pull(300, _ids(300, 3))
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, first)
    conn.commit()
    conn.close()
    ab.ingest_atbats(league_dir, _Api(second))
    conn = get_connection(league_dir)
    try:
        built = conn.execute("SELECT COUNT(*) FROM batted_ball_season WHERE year = 2034").fetchone()[0]
        pa = conn.execute("SELECT SUM(pa) FROM batted_ball_season WHERE year = 2034 AND side = 'batter'").fetchone()[0]
        stored = conn.execute("SELECT COUNT(*) FROM plate_appearances WHERE year = 2034 AND game_type = 0").fetchone()[0]
    finally:
        conn.close()
    assert built > 0 and stored == 300 and pa == 300
