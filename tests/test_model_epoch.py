"""MODEL_EPOCH (finalization Phase 5, commit 7): stored grades and history entries carry the model epoch they were
computed under, and a delta across an epoch boundary is never shown as a move.

Pure rules (``evaluation.history``), the stored epoch (``evaluation_store.stored_model_epoch``, fv_calc's stamp) and
both report scaffolds end to end on the fixture league: ``farm_analysis.py`` against ``history/prospects.json`` and
``roster_analysis.py`` against ``history/roster_notes.json``.
"""
from __future__ import annotations

import json
import os
import runpy
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from _fixture_league import build_fixture, remove_fixture

BASE = Path(__file__).resolve().parent.parent
SLUG = "_epoch_fixture"


@pytest.fixture(scope="module")
def league():
    path = build_fixture(SLUG, True)
    try:
        yield path
    finally:
        remove_fixture(SLUG)


def _set_stored_epoch(league_dir: Path, epoch) -> None:
    c = sqlite3.connect(league_dir / "league.db")
    c.execute("UPDATE player_evaluation SET model_epoch=?", (epoch,))
    c.commit()
    c.close()


@pytest.fixture
def isolated_league(league, tmp_path):
    """Per-test isolated copy of the module fixture under tmp_path so DB/history
    mutations never leak across tests regardless of execution order."""
    copy_dir = tmp_path / SLUG
    shutil.copytree(league, copy_dir)
    return tmp_path, copy_dir


def _run(script: str, data_dir: Path | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ, STATSPP_LEAGUE=SLUG)
    if data_dir is not None:
        env["STATSPP_DATA_DIR"] = str(data_dir)
    return subprocess.run([sys.executable, str(BASE / "scripts" / script)], env=env, capture_output=True,
                          text=True, timeout=120, cwd=str(BASE))


def test_history_rules():
    from statsplusplus.evaluation.history import entry_epoch, model_change_note, same_epoch
    assert entry_epoch({}) == 0 and entry_epoch({"model_epoch": None}) == 0 and entry_epoch({"model_epoch": 2}) == 2
    entries = [{"fv": 45}, {"fv": 50, "model_epoch": 1}, {"fv": 40, "model_epoch": 0}]
    assert [e["fv"] for e in same_epoch(entries, 0)] == [45, 40]
    assert [e["fv"] for e in same_epoch(entries, 1)] == [50]
    assert model_change_note(0, 1) == "model change (epoch 0 -> 1)"


def test_stored_epoch_and_the_fv_calc_stamp(tmp_path):
    from statsplusplus.data import evaluation_store as store
    from statsplusplus.evaluation.constants import MODEL_EPOCH
    c = sqlite3.connect(tmp_path / "x.db")
    c.execute("CREATE TABLE player_evaluation (player_id INTEGER, eval_date TEXT)")
    assert store.stored_model_epoch(c) == 0                      # pre-stamp DB: no column
    c.execute("ALTER TABLE player_evaluation ADD COLUMN model_epoch INTEGER")
    c.execute("INSERT INTO player_evaluation VALUES (1, '2030-01-01', NULL)")
    assert store.stored_model_epoch(c) == 0                      # unstamped rows
    c.execute("UPDATE player_evaluation SET model_epoch=?", (MODEL_EPOCH,))
    assert store.stored_model_epoch(c) == MODEL_EPOCH
    c.close()
    # That every written row carries the code's epoch is checked on a real fv_calc run
    # (tests/test_review_pipeline.py::test_every_stored_row_carries_the_model_epoch_and_no_row_is_duplicated).


def test_farm_dev_signal_never_moves_across_an_epoch(league, monkeypatch):
    monkeypatch.setenv("STATSPP_LEAGUE", SLUG)
    ns = runpy.run_path(str(BASE / "scripts" / "farm_analysis.py"), run_name="farm")
    dev_signal = ns["dev_signal"]
    old = {"date": "2030-01-01", "fv": 45, "ovr": 40}            # unstamped = epoch 0
    sig = dev_signal(1, 55, {1: [old]}, current_ovr=40, epoch=1)
    assert "model change (epoch 0 -> 1)" in sig and "FV +" not in sig
    # Same epoch: a real move is still reported.
    assert dev_signal(1, 55, {1: [dict(old, model_epoch=1)]}, current_ovr=40, epoch=1).startswith("[FV +10")
    # Mixed history: only the same-epoch entry is the baseline (55 -> 55 is no move; 45 from epoch 0 is ignored).
    mixed = [old, {"date": "2030-02-01", "fv": 55, "ovr": 40, "model_epoch": 1}]
    sig = dev_signal(1, 55, {1: mixed}, current_ovr=40, epoch=1)
    assert "FV +" not in sig and "model change" not in sig


def test_farm_report_stamps_and_flags_the_boundary(isolated_league):
    data_dir, league_copy = isolated_league
    _set_stored_epoch(league_copy, 1)
    hist = league_copy / "history"
    hist.mkdir(exist_ok=True)
    (hist / "prospects.json").write_text(json.dumps(
        {"103": {"name": "Bob Prospect", "summary": "old text",
                 "history": [{"date": "2033-01-01", "fv": 40, "fv_str": "40", "level": "AA", "bucket": "SS",
                              "ovr": 40}]}}))
    proc = _run("farm_analysis.py", data_dir=data_dir)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert "model change (epoch 0 -> 1)" in proc.stdout
    assert "[FV +" not in proc.stdout and "[FV -" not in proc.stdout
    entries = json.loads((hist / "prospects.json").read_text())["103"]["history"]
    assert entries[-1]["model_epoch"] == 1 and "model_epoch" not in entries[0]


def test_roster_note_from_another_epoch_asks_for_a_rewrite(isolated_league):
    data_dir, league_copy = isolated_league
    _set_stored_epoch(league_copy, 1)
    hist = league_copy / "history"
    hist.mkdir(exist_ok=True)
    notes = {"100": {"summary": "Joe note", "last_ovr": 60, "last_year": None},
             "101": {"summary": "Sam note", "last_ovr": 60, "last_year": None, "model_epoch": 1}}
    (hist / "roster_notes.json").write_text(json.dumps(notes))
    proc = _run("roster_analysis.py", data_dir=data_dir)
    assert proc.returncode == 0, proc.stderr[-2000:]
    game_date = json.loads((league_copy / "config" / "state.json").read_text())["game_date"]
    lines = (league_copy / "tmp" / f"roster_scaffold_{game_date}.md").read_text().splitlines()
    signal = {n: lines[lines.index(n) - 1] for n in ("Joe note", "Sam note")}   # the flag sits above the note
    assert "model change (epoch 0 -> 1)" in signal["Joe note"]
    assert "model change" not in signal["Sam note"]
