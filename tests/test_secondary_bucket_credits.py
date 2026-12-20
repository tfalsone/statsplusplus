"""Default-off secondary-position credit seam for draft org depth (#41 slice 1).

Covers the pure helper ``secondary_bucket_credits``, the row-level store reads, and
``get_draft_org_depth(secondary=True, secondary_weight=w)``. The default path is pinned in
tests/test_org_depth_characterization.py; nothing here enables the credit anywhere.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "web"))

import team_queries
from statsplusplus.data import evaluation_store as store
from statsplusplus.utils.positions import secondary_bucket_credits
from test_org_depth_characterization import ED, depth_db  # noqa: F401  (fixture)


def _row(bucket, **grades):
    return {"bucket": bucket, **{f"pot_{k}": v for k, v in grades.items()}}


# ── pure helper ──────────────────────────────────────────────────────────────

def test_ss_with_high_pot_3b_credits_3b():
    credits = secondary_bucket_credits(_row("SS", ss=60, third_b=55), 0.4)
    assert credits == pytest.approx({"SS": 0.6, "3B": 0.4})


def test_credits_sum_to_one_and_split_equally_among_qualifying_buckets():
    credits = secondary_bucket_credits(_row("SS", ss=60, third_b=60, second_b=52, first_b=44), 0.5)
    assert credits == pytest.approx({"SS": 0.5, "3B": 0.25, "2B": 0.25})
    assert sum(credits.values()) == pytest.approx(1.0)


def test_below_entry_bar_gives_no_credit():
    # 3B bar is 45, 2B bar 50, CF bar 55.
    assert secondary_bucket_credits(_row("SS", third_b=44, second_b=49, cf=54), 0.4) == {"SS": 1.0}


def test_entry_bar_is_inclusive_and_position_specific():
    assert secondary_bucket_credits(_row("C", third_b=45), 0.2) == pytest.approx({"C": 0.8, "3B": 0.2})
    assert secondary_bucket_credits(_row("C", cf=55), 0.2) == pytest.approx({"C": 0.8, "CF": 0.2})


def test_corner_of_uses_best_of_lf_rf_and_primary_is_never_its_own_secondary():
    assert secondary_bucket_credits(_row("1B", first_b=80, rf=47, lf=30), 0.3) == pytest.approx({"1B": 0.7, "COF": 0.3})
    assert secondary_bucket_credits(_row("COF", lf=70, rf=70), 0.3) == {"COF": 1.0}


def test_pitchers_missing_grades_and_zero_weight_are_primary_only():
    assert secondary_bucket_credits(_row("SP", third_b=70), 0.5) == {"SP": 1.0}
    assert secondary_bucket_credits(_row("RP"), 0.5) == {"RP": 1.0}
    assert secondary_bucket_credits(_row("SS", ss=60, third_b=None, second_b=0), 0.5) == {"SS": 1.0}
    assert secondary_bucket_credits(_row("SS", third_b=70), 0.0) == {"SS": 1.0}
    assert secondary_bucket_credits({"bucket": None, "pot_third_b": 70}, 0.5) == {}


def test_custom_threshold_rule_and_weight_validation():
    strict = lambda bucket, grade: grade >= 60  # noqa: E731
    row = _row("SS", third_b=55, second_b=60)
    assert secondary_bucket_credits(row, 0.4, strict) == pytest.approx({"SS": 0.6, "2B": 0.4})
    for bad in (-0.1, 1.1):
        with pytest.raises(ValueError):
            secondary_bucket_credits(row, bad)


# ── store: row-level reads ───────────────────────────────────────────────────

def _add_ratings(conn, pid, **pots):
    cols = ",".join(f"pot_{k}" for k in pots)
    conn.execute(f"INSERT INTO ratings (player_id, snapshot_date, {cols}) VALUES (?,?,{','.join('?' * len(pots))})",
                 (pid, "2030-01-01", *pots.values()))


@pytest.fixture()
def rated_db(depth_db):  # noqa: F811
    conn = depth_db
    conn.execute("CREATE VIEW IF NOT EXISTS latest_ratings AS SELECT * FROM ratings "
                 "WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM ratings)")
    _add_ratings(conn, 1, third_b=60, second_b=50)    # team 1 MLB SS 10: credits 3B and 2B
    _add_ratings(conn, 8, third_b=55)                 # team 2 MLB SS 30: credits 3B
    _add_ratings(conn, 101, third_b=50)               # team 1 farm SS 15: credits 3B
    conn.commit()
    return conn


def test_store_rows_match_aggregates_and_carry_grades(rated_db):
    rows = store.positive_surplus_player_rows(rated_db, ED)
    agg = dict(store.positive_surplus_by_bucket(rated_db, ED))
    by_bucket: dict = {}
    for r in rows:
        by_bucket[r["bucket"]] = by_bucket.get(r["bucket"], 0) + r["surplus"]
    assert by_bucket == agg
    p1 = next(r for r in rows if r["player_id"] == 1)
    assert (p1["bucket"], p1["surplus"], p1["pot_third_b"], p1["pot_second_b"]) == ("SS", 10, 60, 50)
    assert next(r for r in rows if r["player_id"] == 2)["pot_third_b"] is None  # no ratings row
    assert {r["player_id"] for r in store.positive_surplus_player_rows(rated_db, ED, 2)} == {8, 9, 10, 11, 12}


def test_store_prospect_rows_match_aggregates_and_exclude_mlb_level(rated_db):
    rows = store.positive_prospect_surplus_player_rows(rated_db, ED)
    agg = dict(store.positive_prospect_surplus_by_bucket(rated_db, ED))
    by_bucket: dict = {}
    for r in rows:
        by_bucket[r["bucket"]] = by_bucket.get(r["bucket"], 0) + r["surplus"]
    assert by_bucket == agg
    assert 201 not in {r["player_id"] for r in rows}
    assert {r["player_id"] for r in store.positive_prospect_surplus_player_rows(rated_db, ED, 1)} == {101, 102, 103}


# ── get_draft_org_depth(secondary=...) ───────────────────────────────────────

def test_default_output_is_unchanged_by_the_seam(rated_db):
    explicit_off = team_queries.get_draft_org_depth(1, secondary=False)
    assert explicit_off == team_queries.get_draft_org_depth(1)
    assert explicit_off["SS"] == {"mlb": 15, "farm": 15, "total": 30, "ratio": 1.85}
    assert explicit_off["3B"]["ratio"] == 1.5 and explicit_off["2B"]["ratio"] == 0.0


def test_secondary_requires_explicit_weight(rated_db):
    with pytest.raises(ValueError):
        team_queries.get_draft_org_depth(1, secondary=True)


def test_secondary_splits_credit_with_same_rule_for_team_and_league(rated_db):
    out = team_queries.get_draft_org_depth(1, secondary=True, secondary_weight=0.4)
    # Hand-computed: p1 10 -> SS 6, 3B 2, 2B 2; p101 15 -> SS 9, 3B 6; p8 30 -> SS 18, 3B 12.
    assert (out["SS"]["mlb"], out["SS"]["farm"], out["SS"]["total"]) == (11, 9, 20)
    assert (out["3B"]["mlb"], out["3B"]["farm"], out["3B"]["total"]) == (2, 15, 17)
    assert (out["2B"]["mlb"], out["2B"]["farm"], out["2B"]["total"]) == (2, 0, 2)
    # League averages: SS (29+14)/4=10.75, 3B (26+18)/4=11, 2B 2/4=0.5 -> ratios stay calibrated.
    assert (out["SS"]["ratio"], out["3B"]["ratio"], out["2B"]["ratio"]) == (1.86, 1.55, 4.0)
    # Positions with no credited players are untouched.
    base = team_queries.get_draft_org_depth(1)
    for pos in ("C", "1B", "CF", "LF/RF", "SP", "RP"):
        assert out[pos] == base[pos]


def test_secondary_credit_conserves_league_surplus(rated_db):
    ed_s = store.latest_surplus_date(rated_db)
    rows = store.positive_surplus_player_rows(rated_db, ed_s) + store.positive_prospect_surplus_player_rows(rated_db, ed_s)
    default_total = sum(r["surplus"] for r in rows)
    credited = team_queries._credited_key_sums(rows, 0.4)
    assert sum(credited.values()) == pytest.approx(default_total)
    assert credited["3B"] == pytest.approx(44.0) and credited["SS"] == pytest.approx(43.0)


def test_secondary_weight_zero_equals_default(rated_db):
    for tid in (1, 2, 3):
        assert team_queries.get_draft_org_depth(tid, secondary=True, secondary_weight=0.0) == \
            team_queries.get_draft_org_depth(tid)
