"""Player-page development timeline across a model change (finalization §5c, commit 2a).

``ratings_history`` rows carry the model epoch their composite / ceiling / components were written under (the engine
stamps the newest row; NULL = epoch 0). A composite move between rows of different epochs is a model change, not
development: the snapshot deltas, the riser flag and the timeline's composite / ceiling ignore it, while tool moves
(game ratings) stay.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fixture_league import build_fixture, remove_fixture  # noqa: E402
from statsplusplus.data import evaluation_engine  # noqa: E402
from statsplusplus.data.db import get_connection  # noqa: E402
from statsplusplus.data.evaluation_engine import compute_snapshot_deltas  # noqa: E402
from statsplusplus.evaluation.constants import MODEL_EPOCH  # noqa: E402


def _snap(comp, ceil, cntct, epoch, date="2033-04-01"):
    s = {"player_id": 1, "snapshot_date": date, "composite_score": comp, "ceiling_score": ceil,
         "offensive_grade": comp, "defensive_value": 50, "cntct": cntct, "pow": 50}
    if epoch is not None:
        s["model_epoch"] = epoch
    return s


def test_no_composite_riser_across_an_epoch_boundary():
    prev, cur = _snap(50, 55, 40, None), _snap(58, 62, 50, 1)          # unstamped = epoch 0
    d = compute_snapshot_deltas(cur, prev)
    assert d["composite_delta"] == 0 and d["ceiling_delta"] == 0 and d["offensive_delta"] == 0
    assert not d["is_riser"] and not d["reduced_ceiling"] and d["top_component_change"] == ""
    assert d["model_change"] == (0, 1)
    assert d["tool_deltas"] == {"cntct": 10, "pow": 0}                  # tool moves stay; no model score in tools
    # Within one epoch the same move is a riser.
    d = compute_snapshot_deltas(_snap(58, 62, 50, 1), _snap(50, 55, 40, 1))
    assert d["composite_delta"] == 8 and d["is_riser"] and d["model_change"] is None
    assert d["tool_deltas"]["cntct"] == 10 and d["tool_deltas"]["composite_score"] == 8


def test_text_columns_do_not_break_the_deltas():
    """``prone`` (H/N/L text) raised a TypeError, so the page silently showed no development deltas at all."""
    d = compute_snapshot_deltas(dict(_snap(58, 62, 50, 1), prone="N"), dict(_snap(50, 55, 40, 1), prone="L"))
    assert d["is_riser"] and "prone" not in d["tool_deltas"]


def test_player_page_timeline_hides_earlier_epoch_composites(db_conn):
    import player_queries
    from conftest import HITTER_ID
    rows = [("2033-01-01", 45, 50, 40, None), ("2033-02-01", 46, 51, 42, 0), ("2033-03-01", 54, 58, 45, 1)]
    db_conn.execute("DELETE FROM ratings_history WHERE player_id=?", (HITTER_ID,))
    db_conn.executemany("INSERT INTO ratings_history (player_id, snapshot_date, composite_score, ceiling_score, "
                        "cntct, model_epoch) VALUES (?,?,?,?,?,?)", [(HITTER_ID, *r) for r in rows])
    try:
        p = player_queries.get_player(HITTER_ID)
        sd, dh = p["snapshot_deltas"], p["dev_history"]
        assert sd["composite_delta"] == 0 and not sd["is_riser"] and sd["model_change"] == (0, 1)
        assert [s["composite"] for s in dh["snapshots"]] == [None, None, 54]
        assert [s["ceiling"] for s in dh["snapshots"]] == [None, None, 58]
        assert dh["prior_model_points"] == 2
        assert [s["tools"]["cntct"] is not None for s in dh["snapshots"]] == [True, True, True]
    finally:
        db_conn.execute("DELETE FROM ratings_history WHERE player_id=?", (HITTER_ID,))


@pytest.fixture()
def league_dir():
    ld = build_fixture("_timeline_epoch_test", with_ovr=True)
    try:
        yield ld
    finally:
        remove_fixture("_timeline_epoch_test")


def test_engine_stamps_the_row_it_rewrites(league_dir):
    conn = get_connection(league_dir)
    conn.executemany("INSERT OR IGNORE INTO ratings_history (player_id, snapshot_date, composite_score, "
                     "ceiling_score, ovr, pot) VALUES (100, ?, 40, 45, 55, 60)", [("2033-02-01",), ("2033-04-01",)])
    conn.commit()
    conn.close()
    evaluation_engine.run(league_dir=league_dir)
    conn = get_connection(league_dir)
    got = conn.execute("SELECT snapshot_date, model_epoch FROM ratings_history WHERE player_id=100 "
                       "ORDER BY snapshot_date").fetchall()
    conn.close()
    assert [tuple(r) for r in got] == [("2033-02-01", None), ("2033-04-01", MODEL_EPOCH)]
