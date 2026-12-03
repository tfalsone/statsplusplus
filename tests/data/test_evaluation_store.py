"""data.evaluation_store: typed readers agree with the stored tables (Phase R, step R5)."""

from __future__ import annotations

import pytest

from statsplusplus.config.evaluation_context import load_evaluation_context
from statsplusplus.data import evaluation_store as store
from statsplusplus.data import fv_calc
from statsplusplus.data.db import get_connection
from statsplusplus.evaluation.service import evaluate
from tests._fixture_league import build_fixture, remove_fixture

SLUG = "evaluation_store_test"


@pytest.fixture(scope="module")
def league():
    league_dir = build_fixture(SLUG, with_ovr=True)
    fv_calc.run(league_dir)
    conn = get_connection(league_dir)
    try:
        yield conn, load_evaluation_context(league_dir)
    finally:
        conn.close()
        remove_fixture(SLUG)


def test_dates_agree_with_the_tables(league):
    conn, _ = league
    assert store.latest_evaluation_date(conn) == conn.execute("SELECT MAX(eval_date) FROM player_evaluation").fetchone()[0]
    assert store.latest_prospect_date(conn) == conn.execute("SELECT MAX(eval_date) FROM prospect_fv").fetchone()[0]
    assert store.latest_surplus_date(conn) == conn.execute("SELECT MAX(eval_date) FROM player_surplus").fetchone()[0]


def test_single_and_batch_readers_match_evaluate(league):
    conn, ctx = league
    live = evaluate(conn, None, ctx)
    ids = list(live)
    batch = store.get_evaluations(conn, ids)
    assert set(batch) == set(ids)
    for pid in ids:
        one = store.get_evaluation(conn, pid)
        assert one == batch[pid]
        assert one.to_row() == live[pid].to_row()
        assert store.get_path(conn, pid) == live[pid].path
    assert store.get_evaluation(conn, 987654321) is None


def test_prospect_and_surplus_views(league):
    conn, _ = league
    for r in conn.execute("SELECT player_id, fv, bucket, prospect_surplus FROM prospect_fv"):
        p = store.get_prospect(conn, r["player_id"])
        assert (p.fv, p.bucket, p.prospect_surplus) == (r["fv"], r["bucket"], r["prospect_surplus"])
    for r in conn.execute("SELECT player_id, surplus, ovr FROM player_surplus"):
        s = store.get_surplus(conn, r["player_id"])
        assert (s.surplus, s.ovr) == (r["surplus"], r["ovr"])
    assert store.get_prospect(conn, 987654321) is None and store.get_surplus(conn, 987654321) is None


def test_graded_and_bucket_readers(league):
    conn, _ = league
    graded = store.graded_evaluations(conn)
    assert graded and all(e.fv is not None for e in graded.values())
    assert set(graded) == {r[0] for r in conn.execute("SELECT player_id FROM player_evaluation WHERE fv IS NOT NULL")}
    pid = next(iter(graded))
    assert store.get_graded_evaluation(conn, pid) == graded[pid]
    assert store.stored_bucket(conn, pid) in (None, graded[pid].bucket)


def test_aggregates_match_direct_sums(league):
    conn, _ = league
    es, ep = store.latest_surplus_date(conn), store.latest_prospect_date(conn)
    by_team = store.surplus_by_team(conn, es)
    for team, total in by_team.items():
        assert store.team_surplus_total(conn, es, team) == total
    assert sum(v for _, v in store.positive_surplus_by_bucket(conn, es)) == conn.execute(
        "SELECT COALESCE(SUM(surplus),0) FROM player_surplus WHERE eval_date=? AND surplus > 0", (es,)).fetchone()[0]
    assert store.rookie_eligible_ids(conn, es, ep) <= {r[0] for r in conn.execute("SELECT player_id FROM player_surplus")}
    records = store.evaluation_records(conn)
    assert records and records[0].keys() >= {"player_id", "bucket", "surplus", "fv_continuous"}
