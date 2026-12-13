"""Review fixes (§7a, group B): failures are logged, writes are atomic, a bad store keeps the old rows."""
import json
import logging
import sqlite3

from statsplusplus.config import evaluation_context as ec
from statsplusplus.data import fv_calc
from statsplusplus.utils.fileio import atomic_write_text


def test_atomic_write_replaces_and_leaves_no_temp(tmp_path):
    p = tmp_path / "a.json"
    atomic_write_text(p, "one")
    atomic_write_text(p, "two")
    assert p.read_text() == "two"
    assert [f.name for f in tmp_path.iterdir()] == ["a.json"]


def test_unreadable_weights_file_warns_and_falls_back(tmp_path, caplog):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / ec.MODEL_WEIGHTS).write_text("{truncated")
    with caplog.at_level(logging.WARNING):
        assert ec._read_json(tmp_path / "config" / ec.MODEL_WEIGHTS) is None
    assert "cannot be read" in caplog.text
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        assert ec._read_json(tmp_path / "config" / "absent.json") is None
    assert caplog.text == ""            # a missing file is normal


def test_savers_write_valid_json(tmp_path):
    (tmp_path / "config").mkdir()
    ec.save_model_weights(tmp_path, {"a": 1})
    ec.save_tool_weights(tmp_path, {"b": 2})
    ec.save_development_rates(tmp_path, {"c": 3})
    assert json.loads((tmp_path / "config" / ec.MODEL_WEIGHTS).read_text()) == {"a": 1}
    assert json.loads((tmp_path / "config" / ec.TOOL_WEIGHTS).read_text()) == {"b": 2}
    assert json.loads((tmp_path / "config" / ec.DEVELOPMENT_RATES).read_text()) == {"c": 3}


def test_empty_evaluations_keep_the_stored_rows(caplog):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE player_value_path (player_id INTEGER)")
    fv_calc._store_evaluations(conn, {}, "2034-01-01")          # fresh league: creates the tables
    conn.execute("INSERT INTO player_evaluation (player_id, eval_date) VALUES (1, '2034-01-01')")
    with caplog.at_level(logging.ERROR):
        fv_calc._store_evaluations(conn, {}, "2034-01-02")
    assert conn.execute("SELECT COUNT(*) FROM player_evaluation").fetchone()[0] == 1
    assert "stored rows are kept" in caplog.text
