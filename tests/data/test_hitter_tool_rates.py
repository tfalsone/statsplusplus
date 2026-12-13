"""The hitter tool split is added to a stored rates file without touching anything else (finalization §6z7)."""
from __future__ import annotations

import json
import sqlite3
from types import SimpleNamespace

from statsplusplus.data import outcome_validation as ov
from statsplusplus.evaluation.development_tools import rows_fingerprint


def test_ensure_hitter_tools_adds_only_its_key(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    raw = {"rates_version": 9, "hitters": {"status": "learned", "cycles": [], "ages": {"20": 1}},
           "pitchers": {"status": "learned"}, "gap_revision": {"fingerprint": "x"}, "pitcher_rows": {"fingerprint": "y"}}
    (tmp_path / "config" / ov.DEVELOPMENT_RATES_NAME).write_text(json.dumps(raw))
    conn = sqlite3.connect(":memory:")
    ctx = SimpleNamespace(ratings_scale="20-80")
    path = ov._ensure_hitter_tools(tmp_path, ctx, conn, json.loads(json.dumps(raw)))
    new = json.loads(path.read_text())
    assert new["hitters"].pop("hitter_tools") == {}          # no cycles: nothing measured, the evaluation uses the prior
    assert new == raw
    again = json.loads(path.read_text())
    assert ov._ensure_hitter_tools(tmp_path, ctx, conn, again) == path and json.loads(path.read_text()) == again


def test_pitcher_rows_fingerprint_ignores_the_hitters_only_field():
    node = {"status": "learned", "joint": [1, 2]}
    params = {"a": 1}
    assert rows_fingerprint(node, {}, "hra", params) == rows_fingerprint({**node, "hitter_tools": {}}, {}, "hra", params)
