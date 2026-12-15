"""The pitcher tool split is added to a stored rates file without touching anything else (finalization §7f)."""
from __future__ import annotations

import json
import sqlite3
from types import SimpleNamespace

from statsplusplus.data import outcome_validation as ov
from statsplusplus.evaluation.development_tools import rows_fingerprint


def test_pitcher_rows_fingerprint_ignores_the_display_only_split():
    node = {"status": "learned", "joint": [1, 2]}
    params = {"a": 1}
    assert rows_fingerprint(node, {}, "hra", params) == rows_fingerprint({**node, "pitcher_tools": {"n": 1}}, {}, "hra", params)


def test_a_failing_split_step_is_logged_and_leaves_the_file_alone(tmp_path):
    (tmp_path / "config").mkdir()
    raw = {"rates_version": 9, "hitters": {"status": "learned"}, "pitchers": {"status": "learned", "cycles": []}}
    path = tmp_path / "config" / ov.DEVELOPMENT_RATES_NAME
    path.write_text(json.dumps(raw))
    ctx = SimpleNamespace(ratings_scale="20-80", tool_weights=None)           # not an EvaluationContext: the step fails
    assert ov._try_pitcher_tools(tmp_path, ctx, sqlite3.connect(":memory:"), path) == path
    assert json.loads(path.read_text()) == raw


def test_a_league_without_learned_pitchers_is_left_alone(tmp_path):
    (tmp_path / "config").mkdir()
    raw = {"pitchers": {"status": "no_usable_cycle"}}
    path = tmp_path / "config" / ov.DEVELOPMENT_RATES_NAME
    path.write_text(json.dumps(raw))
    assert ov._ensure_pitcher_tools(tmp_path, SimpleNamespace(), sqlite3.connect(":memory:"), json.loads(path.read_text())) == path
    assert json.loads(path.read_text()) == raw
