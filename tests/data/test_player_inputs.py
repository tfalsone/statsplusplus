"""data.player_inputs: one query + builder for per-player model inputs (Phase R, R2)."""

from __future__ import annotations

from typing import Any

import pytest

from statsplusplus.data.player_inputs import (
    PLAYER_INPUTS_SQL, build_player_inputs, classify_player, is_draft_amateur,
    level_key_for, load_player_inputs,
)
from statsplusplus.data.db import get_connection
from tests._fixture_league import build_fixture, remove_fixture

ROLE_MAP = {"0": "position_player", "11": "starter", "12": "reliever", "13": "closer"}
SLUG = "player_inputs_test"


def _row(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "ID": 1, "Age": 20, "level": 3, "pos": 6, "role": 0, "Ovr": 40, "Pot": 60,
        "composite_score": 52, "ceiling_score": 58, "true_ceiling": 66, "secondary_composite": None,
        "defensive_value": 55, "offensive_grade": 50, "offensive_ceiling": 61,
        "PotSS": 60, "PotC": 0, "Pot2B": 0, "Pot3B": 0, "PotCF": 0, "PotLF": 0, "PotRF": 0, "Pot1B": 0,
    }
    base.update(kw)
    return base


def test_batch_scores_extras_and_bucket():
    p = build_player_inputs(_row(), ROLE_MAP, scores="batch")
    assert p is not None
    assert (p.fv_floor, p.fv_ceiling) == (52, 66) and (p.composite, p.ceiling) == (52, 66)
    assert p.bucket == "SS" and not p.is_pitcher and p.role == "position_player"
    d = p.to_dict()
    assert d["Ovr"] == 52 and d["Pot"] == 66
    assert d["_defensive_value"] == 55 and d["_offensive_ceiling"] == 61 and d["_mlb_median"] == 50
    assert d["_bucket"] == "SS" and d["_level"] == "aa" and d["_norm_age"] == 24


def test_batch_combines_secondary_composite():
    p = build_player_inputs(_row(secondary_composite=60), ROLE_MAP, scores="batch")
    assert p is not None and p.fv_floor > 52 and p.composite == 52


def test_composite_scores_have_no_extras():
    d = build_player_inputs(_row(secondary_composite=60), ROLE_MAP, scores="composite").to_dict()  # type: ignore[union-attr]
    assert d["Ovr"] == 52 and "_defensive_value" not in d and "_mlb_median" not in d


def test_legacy_scores_read_raw_columns():
    p = build_player_inputs(_row(), ROLE_MAP, scores="legacy")
    assert p is not None and (p.composite, p.ceiling, p.fv_floor, p.fv_ceiling) == (40, 60, 40, 60)
    assert "_defensive_value" not in p.to_dict()
    assert build_player_inputs(_row(Ovr=None, Pot=None), ROLE_MAP, scores="legacy").fv_floor == 0  # type: ignore[union-attr]


def test_malformed_rating_is_dropped():
    assert build_player_inputs(_row(composite_score="n/a", Ovr="x"), ROLE_MAP) is None


@pytest.mark.parametrize("level,key,norm", [
    (1, "aaa", 26), (2, "aaa", 26), (3, "aa", 24), (4, "a", 22), (5, "a-short", 21), (6, "usl", 19),
    (8, "intl", 17), (0, "draft", 18), (10, "draft", 18), (11, "draft", 18), (None, "draft", 18),
])
def test_level_keys(level, key, norm):
    assert level_key_for(level) == key
    p = build_player_inputs(_row(level=level), ROLE_MAP)
    assert p is not None and (p.level_key, p.norm_age) == (key, norm)


def test_unmapped_level_uses_default():
    p = build_player_inputs(_row(level=7), ROLE_MAP)
    assert p is not None and p.level_key is None and p.norm_age is None
    assert "_level" not in p.to_dict()
    d = p.to_dict(level_default="a-short")
    assert d["_level"] == "a-short" and d["_norm_age"] == 21


def test_pitcher_classification():
    assert classify_player({"role": 11, "pos": 1}, ROLE_MAP) == ("starter", "1", True)
    assert classify_player({"role": 0, "pos": "P"}, ROLE_MAP) == ("position_player", "P", True)
    assert classify_player({"role": 0, "pos": 4}, ROLE_MAP) == ("position_player", "4", False)


def test_draft_amateur_signal():
    assert is_draft_amateur({"draft_eligible": 1, "pro_service_years": 0})
    assert not is_draft_amateur({"draft_eligible": 1, "pro_service_years": None})
    assert not is_draft_amateur({"draft_eligible": 0, "pro_service_years": 3})


def test_loader_matches_query_rows():
    league_dir = build_fixture(SLUG, with_ovr=True)
    try:
        conn = get_connection(league_dir)
        rows = conn.execute(PLAYER_INPUTS_SQL).fetchall()
        everyone = load_player_inputs(conn, ROLE_MAP)
        assert len(everyone) == len(rows) > 0
        pid = everyone[0].player_id
        one = load_player_inputs(conn, ROLE_MAP, [pid])
        assert [i.player_id for i in one] == [pid]
        assert load_player_inputs(conn, ROLE_MAP, []) == []
        extra = load_player_inputs(conn, ROLE_MAP, [pid], extra_select="r.bats AS Bats")
        assert "Bats" in extra[0].row
        limited = load_player_inputs(conn, ROLE_MAP, where="p.age >= 0", suffix="ORDER BY r.pot DESC LIMIT 1")
        assert len(limited) == 1
        conn.close()
    finally:
        remove_fixture(SLUG)


def test_loader_bucket_matches_stored_evaluation_for_every_player():
    """The draft-detail panel, the player card and the batch bucket a player the same way."""
    from statsplusplus.data import fv_calc
    league_dir = build_fixture(SLUG, with_ovr=True)
    try:
        fv_calc.run(league_dir)
        conn = get_connection(league_dir)
        stored = {r[0]: r[1] for r in conn.execute("SELECT player_id, bucket FROM player_evaluation")}
        assert stored
        from statsplusplus.config.league_config import LeagueConfig
        rm = {str(k): v for k, v in LeagueConfig(base_dir=league_dir).role_map.items()}
        loaded = {i.player_id: i.bucket for i in load_player_inputs(conn, rm, scores="legacy")}
        assert {pid: loaded[pid] for pid in stored} == stored
        conn.close()
    finally:
        remove_fixture(SLUG)
