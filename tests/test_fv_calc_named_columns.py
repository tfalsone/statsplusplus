"""fv_calc's stored-row inserts name their columns (main f38bd0c, carried onto the evaluation-model branch).

- A DB that another version extended with an extra column stays writable (a positional insert raised
  "table player_evaluation has N columns but M values were supplied" and the refresh failed at fv_calc).
- A DB from before this version (player_evaluation without the outcome columns or model_epoch, player_value_path
  without war_rate) is writable after ``init_schema``'s migrations.
"""
from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest

from statsplusplus.data import fv_calc
from statsplusplus.data.db import init_schema
from statsplusplus.evaluation.constants import MODEL_EPOCH


def _evaluation(pid: int) -> SimpleNamespace:
    row = (pid, "2035-04-13", "A Player", "SS", 22, "AA", 57, 57, 50, 60, 50, "50", 50.4, None,
           1.0, None, 0.0, 2.1, 30_000_000, 1_000_000, 6, "pre-arb", 55.2, 12.0, 4.0)
    return SimpleNamespace(
        bucket="SS", age=22,
        to_row=lambda: row,
        path_rows=lambda: [(pid, "2035-04-13", 1, 2036, 23.0, 0.8, 800_000, 9_000_000, 8_200_000, 1.4)],
        outcome_row=lambda: (pid, "2035-04-13", -0.2, 4.1, "[0.1, 1.0, 2.0]"),
        outcome_view_row=lambda epoch: (pid, "2035-04-13", epoch, 0.12, 0.1, 0.2, 0.3, 0.2, 0.08, 0.0,
                                        2, 4, 0.7, 3, 1.0, 2.5, 3.4, 55.2, "{}"))


@pytest.fixture
def conn(tmp_path):
    c = sqlite3.connect(tmp_path / "league.db")
    yield c
    c.close()


def test_store_writes_into_a_table_extended_by_another_version(conn, monkeypatch):
    monkeypatch.setattr(fv_calc, "_compute_dev_speed_pass", lambda *a, **k: None)
    conn.execute("""CREATE TABLE player_value_path (player_id INTEGER, eval_date TEXT, year_index INTEGER,
        season INTEGER, age REAL, war REAL, salary REAL, value REAL, surplus REAL, war_rate REAL, later_col REAL,
        PRIMARY KEY (player_id, eval_date, year_index))""")
    fv_calc._store_evaluations(conn, {1: _evaluation(1)}, "2035-04-13")   # creates the other tables
    conn.execute("ALTER TABLE player_evaluation ADD COLUMN later_col REAL")
    conn.execute("ALTER TABLE player_outcome_view ADD COLUMN later_col REAL")
    fv_calc._store_evaluations(conn, {2: _evaluation(2)}, "2035-04-13")
    assert conn.execute("SELECT player_id, model_epoch, fv_if_works FROM player_evaluation").fetchall() == \
        [(2, MODEL_EPOCH, 55.2)]
    assert conn.execute("SELECT player_id, war_rate FROM player_value_path").fetchall() == [(2, 1.4)]
    assert conn.execute("SELECT player_id, upside, model_epoch FROM player_outcome_view").fetchall() == \
        [(2, 55.2, MODEL_EPOCH)]


def test_store_writes_into_an_older_schema_after_init_schema(tmp_path, monkeypatch):
    monkeypatch.setattr(fv_calc, "_compute_dev_speed_pass", lambda *a, **k: None)
    (tmp_path / "config").mkdir()
    c = sqlite3.connect(tmp_path / "league.db")
    c.execute("""CREATE TABLE player_evaluation (
        player_id INTEGER, eval_date TEXT, name TEXT, bucket TEXT, age INTEGER, level TEXT, team_id INTEGER,
        parent_team_id INTEGER, composite INTEGER, ceiling INTEGER, fv INTEGER, fv_str TEXT, fv_continuous REAL,
        risk TEXT, tool_war REAL, stat_war REAL, stat_confidence REAL, peak_war REAL, surplus INTEGER,
        surplus_yr1 INTEGER, years_control INTEGER, ctrl_type TEXT, PRIMARY KEY (player_id, eval_date))""")
    c.execute("""CREATE TABLE player_value_path (player_id INTEGER, eval_date TEXT, year_index INTEGER,
        season INTEGER, age REAL, war REAL, salary REAL, value REAL, surplus REAL,
        PRIMARY KEY (player_id, eval_date, year_index))""")
    c.commit()
    c.close()
    init_schema(tmp_path)
    c = sqlite3.connect(tmp_path / "league.db")
    try:
        fv_calc._store_evaluations(c, {3: _evaluation(3)}, "2035-04-13")
        assert c.execute("SELECT player_id, bust_pct, model_epoch FROM player_evaluation").fetchall() == \
            [(3, 12.0, MODEL_EPOCH)]
        assert c.execute("SELECT war_rate FROM player_value_path").fetchall() == [(1.4,)]
    finally:
        c.close()
