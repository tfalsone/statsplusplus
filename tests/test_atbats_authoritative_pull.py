"""Each full /atbats pull is authoritative for the seasons it contains (#217, Refs #145).

The API renumbers ``id`` between imports, so ``(year, pa_id)`` is not a stable key. A complete pull replaces the
stored rows of every season it contains, but only when the response holds every distinct plate appearance (by
content) already stored for that season. Otherwise nothing is written for the season: no delete and no overwrite.
"""

from __future__ import annotations

import logging
from pathlib import Path

import sqlite3

import pytest

from statsplusplus.data import atbats_ingest as ab
from statsplusplus.data.db import get_connection, init_schema


def _pa(n: int, pa_id: int, year: int = 2034) -> dict:
    """The n-th plate appearance of a synthetic season; ``n`` fixes the content, ``pa_id`` is the API's number."""
    return {"id": pa_id, "date": f"{year}-04-{1 + n % 28:02d}", "time": 1900 + n, "game_id": 100 + n // 9,
            "game_type": 0, "player_id": 1000 + n % 40, "pitcher_id": 2000 + n % 17, "team_id": 1 + n % 5,
            "inning": 1 + n % 9, "outs": n % 3, "result": 1 + n % 6, "sac": 0, "hit_loc": n % 9,
            "hit_xy": 50 + n, **_contact(n)}


def _contact(n: int) -> dict:
    """Contact columns as the API sends them: a third of the PAs have no batted ball (a walk, a strikeout).

    ``n % 3 == 0``: the API's 0 (stored as NULL). ``n % 3 == 1``: an empty cell (NULL). Otherwise real values.
    """
    if n % 3 == 0:
        return {"exit_velo": 0, "launch_angle": 0, "sprint_speed": 0}
    if n % 3 == 1:
        return {"exit_velo": "", "launch_angle": "", "sprint_speed": ""}
    return {"exit_velo": 80.0 + n % 30, "launch_angle": float(n % 50), "sprint_speed": 27.0}


_CSV_HEADER = ("id,date,time,game_id,game_type,player_id,pitcher_id,team_id,inning,outs,result,sac,hit_loc,hit_xy,"
               "exit_velo,launch_angle,sprint_speed")


def _csv_body(rows: list[dict]) -> str:
    """The rows as the endpoint's CSV text, so the real reader parses them (an empty cell stays empty)."""
    cols = _CSV_HEADER.split(",")
    return "\n".join([_CSV_HEADER] + [",".join(str(r[c]) for c in cols) for r in rows]) + "\n"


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
    assert out == {"seen": 250, "stored": 250, "removed": 0, "skipped": []}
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


# ----------------------------------------------------------------------------- partial pulls write nothing


def _dump(league_dir: Path) -> list[tuple]:
    """Every stored column of every row, the id included."""
    conn = get_connection(league_dir)
    try:
        return sorted(tuple(r) for r in conn.execute(
            "SELECT pa_id, year, date, time, game_id, game_type, batter_id, pitcher_id, team_id, inning, outs, result, "
            "sac, hit_loc, hit_xy, exit_velo, launch_angle, sprint_speed FROM plate_appearances"))
    finally:
        conn.close()


def _permuted_ids(full: list[dict], keep: int) -> list[dict]:
    """The first ``keep`` plate appearances, each carrying the id of ANOTHER stored plate appearance.

    Every id collides with a stored row of different content, so an upsert would overwrite real rows.
    """
    ids = [r["id"] for r in full]
    return [dict(full[i], id=ids[(i + 1) % len(full)]) for i in range(keep)]


def test_truncated_renumbered_pull_leaves_the_stored_rows_byte_identical(league_dir, caplog):
    full = _pull(400, _ids(400, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    before = _dump(league_dir)
    _force_due(league_dir)
    with caplog.at_level(logging.INFO):
        out = ab.ingest_atbats(league_dir, _Api(_permuted_ids(full, 200)))
    assert out["removed"] == 0
    assert _dump(league_dir) == before
    assert any(r.levelno == logging.WARNING and "nothing written" in r.getMessage() for r in caplog.records)


def test_truncated_pull_with_the_same_ids_writes_nothing(league_dir):
    full = _pull(400, _ids(400, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    before = _dump(league_dir)
    _force_due(league_dir)
    ab.ingest_atbats(league_dir, _Api(full[:150]))
    assert _dump(league_dir) == before


def test_one_missing_plate_appearance_is_a_partial_pull(league_dir):
    """The simplest rule: a single stored plate appearance the response lacks keeps the season as it is."""
    full = _pull(300, _ids(300, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    before = _dump(league_dir)
    _force_due(league_dir)
    renumbered = _pull(300, _ids(300, 4))
    out = ab.ingest_atbats(league_dir, _Api(renumbered[:-1]))
    assert out["removed"] == 0 and _dump(league_dir) == before


def test_a_pa_only_in_storage_is_never_deleted_by_a_pull_that_has_new_ones(league_dir):
    full = _pull(300, _ids(300, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    before = _dump(league_dir)
    _force_due(league_dir)
    other = _pull(330, _ids(330, 4))[30:]                       # new plate appearances, none of the stored ones
    ab.ingest_atbats(league_dir, _Api(other))
    assert _dump(league_dir) == before


def test_failed_read_after_colliding_ids_writes_nothing(league_dir):
    full = _pull(100, _ids(100, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    before = _dump(league_dir)
    _force_due(league_dir)

    class _Dies:
        def iter_atbats(self, strict=False):
            yield from _permuted_ids(full, 90)
            raise ValueError("connection dropped")

    assert ab.ingest_atbats(league_dir, _Dies()) is None
    assert _dump(league_dir) == before


def test_empty_answer_writes_nothing(league_dir):
    full = _pull(100, _ids(100, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    before = _dump(league_dir)
    _force_due(league_dir)
    ab.ingest_atbats(league_dir, _Api([]))
    assert _dump(league_dir) == before


# ------------------------------------------------------ through the real strict client reader


def _serve(monkeypatch, body: str) -> None:
    from statsplusplus.client import statsplus as client
    monkeypatch.setattr(client, "_get", lambda path, *a, **k: body)


def test_login_page_body_is_a_failed_pull_and_writes_nothing(league_dir, monkeypatch):
    from statsplusplus.client import statsplus as client
    full = _pull(100, _ids(100, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    before = _dump(league_dir)
    _force_due(league_dir)
    _serve(monkeypatch, "<html><body>Please log in to continue</body></html>")
    assert ab.ingest_atbats(league_dir, client) is None
    assert _dump(league_dir) == before


def test_header_only_csv_and_not_imported_message_write_nothing(league_dir, monkeypatch):
    from statsplusplus.client import statsplus as client
    full = _pull(100, _ids(100, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    before = _dump(league_dir)
    for body in ("id,date,time,game_id\n", "At-bat data has not been imported for this league yet."):
        _force_due(league_dir)
        _serve(monkeypatch, body)
        out = ab.ingest_atbats(league_dir, client)
        assert out is not None and out["seen"] == 0 and out["removed"] == 0
        assert _dump(league_dir) == before


def test_real_reader_csv_renumbered_pull_replaces_the_season(league_dir, monkeypatch):
    from statsplusplus.client import statsplus as client
    _serve(monkeypatch, _csv_body(_pull(60, _ids(60, 10))))
    ab.ingest_atbats(league_dir, client)
    _force_due(league_dir)
    renumbered = _pull(60, _ids(60, 3))
    _serve(monkeypatch, _csv_body(renumbered))
    out = ab.ingest_atbats(league_dir, client)
    assert out["stored"] == 60 and out["removed"] > 0
    assert sorted(r[0] for r in _dump(league_dir)) == sorted(_ids(60, 3))
    assert _state(league_dir) == _expected(renumbered)
    conn = get_connection(league_dir)
    try:
        nulls = conn.execute("SELECT COUNT(*) FROM plate_appearances WHERE exit_velo IS NULL AND launch_angle IS NULL "
                             "AND sprint_speed IS NULL").fetchone()[0]
    finally:
        conn.close()
    assert nulls == 40                                           # both the 0 and the empty cell are stored as NULL


def test_real_reader_live_duplicates_with_null_contact_columns_are_cleaned(league_dir, monkeypatch):
    """Every PA stored twice, a third of them with NULL contact columns; the next pull must leave one copy of each."""
    from statsplusplus.client import statsplus as client
    first = _pull(90, _ids(90, 10))
    second = _pull(90, _ids(90, 5))
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, first + [dict(r, id=r["id"] + 100000) for r in second])
    conn.commit()
    conn.close()
    assert len(_state(league_dir)) == 180
    _serve(monkeypatch, _csv_body(second))
    out = ab.ingest_atbats(league_dir, client)
    assert out["stored"] == 90 and out["removed"] > 0
    assert _state(league_dir) == _expected(second)


def test_real_reader_truncated_renumbered_csv_with_null_columns_changes_nothing(league_dir, monkeypatch):
    from statsplusplus.client import statsplus as client
    full = _pull(120, _ids(120, 10))
    _serve(monkeypatch, _csv_body(full))
    ab.ingest_atbats(league_dir, client)
    before = _dump(league_dir)
    _force_due(league_dir)
    _serve(monkeypatch, _csv_body(_permuted_ids(full, 80)))
    out = ab.ingest_atbats(league_dir, client)
    assert out["removed"] == 0 and out["skipped"] == [2034]
    assert _dump(league_dir) == before


# ------------------------------------------------------------------ identical PAs and repeated ids


def test_identical_plate_appearances_in_one_response_are_both_kept(league_dir):
    """Two genuinely identical PAs (same content, different ids) in the response are both stored."""
    rows = _pull(20, _ids(20, 10))
    rows.append(dict(rows[3], id=9001))
    out = ab.ingest_atbats(league_dir, _Api(rows))
    assert out["stored"] == 21
    _force_due(league_dir)
    out = ab.ingest_atbats(league_dir, _Api(rows))               # the same answer again: still both, nothing removed
    assert out["stored"] == 21 and out["removed"] == 0


def test_a_repeated_id_inside_one_response_collapses_to_the_last_row(league_dir):
    rows = _pull(20, _ids(20, 10))
    rows.append(dict(rows[5], id=rows[2]["id"]))                 # reuses the id of PA 2 with the content of PA 5
    out = ab.ingest_atbats(league_dir, _Api(rows))
    assert out["seen"] == 21 and out["stored"] == 20


def test_identical_stored_copies_count_once_so_live_duplicates_are_cleaned(league_dir):
    """The live shape: every PA stored twice under two ids. A response with each PA once leaves exactly one copy."""
    first = _pull(100, _ids(100, 10))
    second = _pull(100, _ids(100, 3))
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, first + [dict(r, id=r["id"] + 100000) for r in second])
    conn.commit()
    conn.close()
    assert len(_state(league_dir)) == 200
    out = ab.ingest_atbats(league_dir, _Api(second))
    assert out["stored"] == 100 and out["removed"] > 0
    assert _state(league_dir) == _expected(second)


# --------------------------------------------------------------------------- operator escape hatch


def test_force_replace_takes_a_smaller_answer_as_the_truth(league_dir):
    full = _pull(300, _ids(300, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    _force_due(league_dir)
    smaller = _pull(200, _ids(200, 10))
    out = ab.ingest_atbats(league_dir, _Api(smaller), force_replace=True)
    assert out["stored"] == 200 and _state(league_dir) == _expected(smaller)


def test_force_replace_still_writes_nothing_for_a_failed_read(league_dir):
    full = _pull(100, _ids(100, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    before = _dump(league_dir)
    _force_due(league_dir)

    class _Dies:
        def iter_atbats(self, strict=False):
            yield from _pull(10, _ids(10, 3))
            raise ValueError("dropped")

    assert ab.ingest_atbats(league_dir, _Dies(), force_replace=True) is None
    assert _dump(league_dir) == before


def test_cli_reads_the_replace_variable(league_dir, monkeypatch):
    seen = {}
    monkeypatch.setattr(ab, "get_league_dir", lambda: league_dir)
    monkeypatch.setattr(ab, "ingest_atbats", lambda d, api, force_replace=False: seen.setdefault("f", force_replace))
    monkeypatch.setenv(ab.REPLACE_ENV, "1")
    ab.main()
    assert seen["f"] is True
    seen.clear()
    monkeypatch.delenv(ab.REPLACE_ENV)
    ab.main()
    assert seen["f"] is False


def test_a_skipped_season_is_named_in_the_result_and_the_warning(league_dir, caplog):
    full = _pull(100, _ids(100, 10))
    ab.ingest_atbats(league_dir, _Api(full))
    _force_due(league_dir)
    with caplog.at_level(logging.WARNING):
        out = ab.ingest_atbats(league_dir, _Api(full[:50]))
    assert out["skipped"] == [2034]
    assert any("STATSPP_ATBATS_REPLACE" in r.getMessage() for r in caplog.records)
    _force_due(league_dir)
    assert ab.ingest_atbats(league_dir, _Api(full))["skipped"] == []
