"""tests/data/test_exit_velo_unit.py: a league whose ``/atbats`` export gives exit velocity in km/h (#145).

Stored values stay raw. The unit is auto-detected (or set in ``config/league_settings.json``) and every reader converts to mph
once, at read time. A km/h league is built from the SAME balls as an mph league with every exit velocity multiplied by
1.609344, so the expected result of every consumer is what the mph league gives. Exit velocities carry a 0.03 offset so none
sits on a 5 mph bin edge, where the last bit of a multiply-then-divide round trip could move a ball to the next bin.
Temp SQLite databases only.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "web"))

from statsplusplus import exit_velo_unit as evu
from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data import batted_ball_profile as bbp
from statsplusplus.data import expected_form as ef
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data.db import get_connection, init_schema
from tests.data.test_batted_ball_profile import HITTER, W, rows, seed

K = 1.609344
YEAR = 2034


def _shift(data, factor=1.0):
    """The fixture balls with 0.03 added (off every bin edge), then scaled: factor K is the same league exported in km/h."""
    return [{**r, "exit_velo": (r["exit_velo"] + 0.03) * factor} for r in data]


def _make(tmp_path, name, factor, setting=None, data=None):
    d = tmp_path / name
    (d / "config").mkdir(parents=True)
    init_schema(d)
    (d / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    if setting is not None:
        (d / "config" / "league_settings.json").write_text(json.dumps({"exit_velo_unit": setting}))
    seed(d, _shift(rows(YEAR) if data is None else data, factor))
    return d


@pytest.fixture(autouse=True)
def _fresh():
    reader.clear_contact_cache()
    ef.clear_cache()
    yield
    reader.clear_contact_cache()
    ef.clear_cache()


@pytest.fixture
def mph_league(tmp_path):
    return _make(tmp_path, "mph", 1.0)


@pytest.fixture
def kmh_league(tmp_path):
    return _make(tmp_path, "kmh", K)


def conn_of(d):
    c = get_connection(d)
    return c


# ------------------------------------------------------------------------------------------ the pure module
def test_to_mph_divides_kmh_by_1_609344_and_leaves_mph_alone():
    assert evu.to_mph(160.9344, "kmh") == pytest.approx(100.0)
    assert evu.to_mph(100.0, "mph") == 100.0
    assert evu.to_mph(None, "kmh") is None


def test_detection_calls_a_median_above_120_kmh_and_anything_else_mph():
    assert evu.detect(120.01, 300) == "kmh" and evu.detect(142.0, 5000) == "kmh"
    assert evu.detect(120.0, 5000) == "mph" and evu.detect(88.0, 5000) == "mph"


def test_a_sample_under_300_balls_is_never_detected_as_kmh():
    assert evu.detect(150.0, 299) == "mph" and evu.detect(150.0, 300) == "kmh"
    assert evu.detect(None, 0) == "mph"


def test_detection_and_the_aggregate_share_one_minimum():
    assert bba.MIN_LEAGUE_BIP == evu.MIN_BALLS == 300


def test_a_setting_is_mph_or_kmh_and_anything_else_means_auto():
    assert evu.parse_setting("kmh") == "kmh" and evu.parse_setting("MPH") == "mph" and evu.parse_setting(" kmh ") == "kmh"
    for bad in ("auto", "kph", "", None, 5, ["kmh"]):
        assert evu.parse_setting(bad) is None


def test_the_sql_expression_is_the_bare_column_for_mph_and_a_division_for_kmh():
    assert evu.sql("mph") == "exit_velo"
    assert evu.sql("kmh") == "(exit_velo / 1.609344)"
    assert evu.sql("kmh", "p.exit_velo") == "(p.exit_velo / 1.609344)"


# ------------------------------------------------------------------------------------------ the league's unit
def test_a_kmh_export_is_detected_from_its_data_and_an_mph_one_is_not(mph_league, kmh_league):
    assert reader.league_ev_unit(conn_of(mph_league)) == "mph"
    assert reader.league_ev_unit(conn_of(kmh_league)) == "kmh"


def test_a_league_with_few_batted_balls_stays_mph_even_when_the_values_look_like_kmh(tmp_path):
    d = _make(tmp_path, "few", K, data=rows(YEAR, n=250))
    assert reader.league_ev_unit(conn_of(d)) == "mph"


def test_a_kmh_league_with_300_to_499_balls_is_detected_and_its_aggregate_is_built_in_mph(tmp_path):
    d = _make(tmp_path, "mid", K, data=rows(YEAR, n=400))
    c = get_connection(d)
    assert reader.league_ev_unit(c) == "kmh"
    assert bba.refresh(c, d) == [YEAR]
    lg_ev, cut = c.execute("SELECT lg_ev, hard_ev_cut FROM batted_ball_league_season WHERE year = ?", (YEAR,)).fetchone()
    assert 60 < lg_ev < 100 and 80 < cut < 125                # mph, not the raw km/h 140
    assert c.execute("SELECT MAX(max_ev) FROM batted_ball_season").fetchone()[0] < 130
    assert bba.built_unit(c.execute("SELECT source_sig FROM batted_ball_league_season").fetchone()[0]) == "kmh"
    c.close()


def test_the_setting_wins_over_the_data_both_ways(tmp_path):
    forced_mph = _make(tmp_path, "a", K, setting="mph")
    forced_kmh = _make(tmp_path, "b", 1.0, setting="kmh")
    assert reader.league_ev_unit(conn_of(forced_mph)) == "mph"
    assert reader.league_ev_unit(conn_of(forced_kmh)) == "kmh"


def test_an_unusable_setting_falls_back_to_detection(tmp_path):
    d = _make(tmp_path, "c", K, setting="auto")
    assert reader.league_ev_unit(conn_of(d)) == "kmh"
    (d / "config" / "league_settings.json").write_text("{not json")
    assert reader.league_ev_unit(conn_of(d)) == "kmh"


def test_changing_the_setting_takes_effect_without_a_restart(kmh_league):
    conn = conn_of(kmh_league)
    assert reader.league_ev_unit(conn) == "kmh"
    path = kmh_league / "config" / "league_settings.json"
    path.write_text(json.dumps({"exit_velo_unit": "mph"}))
    assert reader.league_ev_unit(conn) == "mph"
    path.write_text(json.dumps({"exit_velo_unit": "kmh", "pad": "x" * 7}))      # a different size, so a different file stamp
    assert reader.league_ev_unit(conn) == "kmh"


# ------------------------------------------------------------------------------------------ every consumer gets mph
def test_a_players_series_carries_mph(mph_league, kmh_league):
    a = reader.load_series(conn_of(mph_league), HITTER, year=YEAR).rows
    b = reader.load_series(conn_of(kmh_league), HITTER, year=YEAR).rows
    assert len(a) == len(b) > 100
    assert [r["exit_velo"] for r in b] == pytest.approx([r["exit_velo"] for r in a])
    assert max(r["exit_velo"] for r in b) < 130


def test_the_leagues_batted_balls_carry_mph(mph_league, kmh_league):
    a = reader.load_batted_balls(conn_of(mph_league), YEAR)
    b = reader.load_batted_balls(conn_of(kmh_league), YEAR)
    assert [r["exit_velo"] for r in b] == pytest.approx([r["exit_velo"] for r in a])


def test_the_six_class_counts_are_the_mph_leagues_not_a_wall_of_barrels(mph_league, kmh_league):
    a = reader.league_class_counts(conn_of(mph_league), YEAR)
    b = reader.league_class_counts(conn_of(kmh_league), YEAR)
    assert a == b
    raw = bbp.bc.class_index(160.0, 28.0)                      # the raw km/h value alone would be a barrel
    assert raw == 0 and b[0] / sum(b) < 0.3


def test_the_contact_model_bins_by_mph_so_exit_velocity_still_counts(mph_league, kmh_league):
    a = reader.league_contact_model(conn_of(mph_league), reader.load_league_woba(mph_league), YEAR)
    b = reader.league_contact_model(conn_of(kmh_league), reader.load_league_woba(kmh_league), YEAR)
    assert a is not None and b is not None and a.usable and b.usable
    for ev in (50.5, 70.5, 85.5, 95.5, 105.5):
        assert b.model.predict(ev, 25) == pytest.approx(a.model.predict(ev, 25))
    assert b.model.predict(60.5, 25) != pytest.approx(b.model.predict(105.5, 25))        # speed is not folded into one top bin
    assert b.gate.passed and b.gate.r2 == pytest.approx(a.gate.r2)


def _season_row(d):
    c = get_connection(d)
    try:
        return c.execute("SELECT bip, sum_ev, max_ev, hard_n, sweet_n, barrel_n, sum_xwoba, sum_woba FROM batted_ball_season "
                         "WHERE year = ? AND player_id = ? AND side = 'batter'", (YEAR, HITTER)).fetchone(), c.execute(
            "SELECT hard_ev_cut, barrel_value_cut, lg_ev, lg_hard, lg_barrel, lg_xwoba_con, gate_passed FROM batted_ball_league_season "
            "WHERE year = ?", (YEAR,)).fetchone()
    finally:
        c.close()


def test_the_aggregate_is_built_in_mph(mph_league, kmh_league):
    for d in (mph_league, kmh_league):
        c = get_connection(d)
        assert bba.refresh(c, d) == [YEAR]
        c.close()
    (pa, la), (pb, lb) = _season_row(mph_league), _season_row(kmh_league)
    assert pb == pytest.approx(pa) and lb == pytest.approx(la)
    assert lb[2] < 100 and pb[2] < 130                             # league average and the hitter's max in mph


def test_the_players_statcast_balls_and_the_cards_figures_are_in_mph(mph_league, kmh_league):
    out = {}
    for name, d in (("mph", mph_league), ("kmh", kmh_league)):
        c = get_connection(d)
        bba.refresh(c, d)
        out[name] = bbp.profile(c, HITTER, "batter", YEAR)
        c.close()
    a, b = out["mph"], out["kmh"]
    assert b["state"] == "ok" and a["state"] == "ok"
    assert b["statcast"]["balls"] is not None and len(b["statcast"]["balls"]) <= bbp.MAX_DOTS      # the dot case
    assert b["statcast"]["balls"] == a["statcast"]["balls"]
    assert b["statcast"]["cells"] == a["statcast"]["cells"] is None
    assert max(ball[0] for ball in b["statcast"]["balls"]) < 130
    assert [c["n"] for c in b["statcast"]["classes"]] == [c["n"] for c in a["statcast"]["classes"]]
    assert b["numbers"][0]["value"] == a["numbers"][0]["value"] and "mph" in b["numbers"][0]["value"]
    assert b["numbers"][1]["note"] == a["numbers"][1]["note"]


def test_the_expected_form_clusters_use_the_converted_balls(mph_league, kmh_league):
    out = {}
    for name, d in (("mph", mph_league), ("kmh", kmh_league)):
        c = get_connection(d)
        weights = reader.load_league_woba(d)
        model = reader.league_contact_model(c, weights, YEAR).model
        out[name] = ef._read_clusters(c, YEAR, "batter", weights, model)
        c.close()
    assert out["mph"].keys() == out["kmh"].keys()
    for pid in out["mph"]:
        assert [x for c in out["kmh"][pid] for x in c] == pytest.approx([x for c in out["mph"][pid] for x in c])


def test_the_recent_form_payload_is_the_same_for_a_kmh_league(tmp_path):
    from statsplusplus.data import recent_form as rf
    from tests._expected_league import make_rich_league

    def payload(name, factor):
        d, truth = make_rich_league(tmp_path / name, contact=True)
        c = get_connection(d)
        c.execute("UPDATE plate_appearances SET exit_velo = (exit_velo + 0.03) * ? WHERE exit_velo > 0", (factor,))
        c.commit()
        c.close()
        reader.clear_contact_cache()
        ef.clear_cache()
        c = get_connection(d)
        try:
            pid = next(iter(truth))
            return reader.league_ev_unit(c), rf.recent_form(c, d, pid, window=100, stat="xwoba")
        finally:
            c.close()

    unit_a, a = payload("m", 1.0)
    unit_b, b = payload("k", K)
    assert (unit_a, unit_b) == ("mph", "kmh")
    assert a["available"] and b["available"]
    assert json.dumps(b, sort_keys=True) == json.dumps(a, sort_keys=True)


# ------------------------------------------------------------------------------------------ mph leagues are untouched
def test_an_mph_league_reads_the_stored_values_as_they_are(mph_league):
    c = conn_of(mph_league)
    raw = [r[0] for r in c.execute("SELECT exit_velo FROM plate_appearances WHERE batter_id = ? AND year = ? AND game_type = 0 "
                                   "ORDER BY date, time, game_id, inning, outs, pa_id", (HITTER, YEAR))]
    got = [r["exit_velo"] for r in reader.load_series(c, HITTER, year=YEAR).rows]
    assert got == raw


def test_an_mph_leagues_aggregate_signature_is_the_one_it_always_had():
    # Pinned from the builder before the unit existed: an mph league must not rebuild every season on upgrade.
    assert bba._config_sig(W) == "b731f587d91d" == bba._config_sig(W, "mph")
    assert bba._config_sig(W, "kmh") != bba._config_sig(W, "mph")


# ------------------------------------------------------------------------------------------ caches know the unit
def test_a_unit_change_rebuilds_the_contact_model_without_a_refresh(kmh_league):
    conn = conn_of(kmh_league)
    woba = reader.load_league_woba(kmh_league)
    as_kmh = reader.league_contact_model(conn, woba, YEAR, ttl=0)
    path = kmh_league / "config" / "league_settings.json"
    path.write_text(json.dumps({"exit_velo_unit": "mph"}))            # now the raw 100-170 values are read as mph
    as_mph = reader.league_contact_model(conn, woba, YEAR, ttl=0)
    assert as_kmh is not as_mph
    assert as_kmh.model.predict(60.5, 25) != pytest.approx(as_mph.model.predict(60.5, 25))


def test_a_unit_change_changes_the_class_counts_and_the_aggregate_is_rebuilt(kmh_league):
    conn = conn_of(kmh_league)
    right = reader.league_class_counts(conn, YEAR, ttl=0)
    assert bba.refresh(conn, kmh_league) == [YEAR]
    assert bba.refresh(conn, kmh_league) == []                         # unchanged: nothing to do
    (kmh_league / "config" / "league_settings.json").write_text(json.dumps({"exit_velo_unit": "mph"}))
    assert reader.league_class_counts(conn, YEAR, ttl=0) != right
    assert bba.seasons_to_build(conn, kmh_league) == [YEAR]
    (kmh_league / "config" / "league_settings.json").write_text(json.dumps({"exit_velo_unit": "kmh"}))
    assert bba.seasons_to_build(conn, kmh_league) == []                # back to the unit it was built with


def test_the_fit_signature_moves_with_the_unit(kmh_league):
    conn = conn_of(kmh_league)
    a = ef._signature(conn, kmh_league, YEAR, "batter")
    (kmh_league / "config" / "league_settings.json").write_text(json.dumps({"exit_velo_unit": "mph"}))
    assert ef._signature(conn, kmh_league, YEAR, "batter") != a


# ------------------------------------------------------------------------------------------ the card's one quiet line
def test_the_card_payload_says_the_export_was_converted_only_for_a_kmh_league(mph_league, kmh_league):
    out = {}
    for name, d in (("mph", mph_league), ("kmh", kmh_league)):
        c = get_connection(d)
        bba.refresh(c, d)
        out[name] = bbp.profile(c, HITTER, "batter", YEAR)
        brief = bbp.profile(c, HITTER, "batter", YEAR, brief=True)
        assert ("ev_unit" in brief) == (name == "kmh")
        c.close()
    assert out["kmh"]["ev_unit"] == "kmh" and "ev_unit" not in out["mph"]


def test_a_pitchers_barrel_counts_are_the_mph_leagues_and_follow_a_unit_change(mph_league, kmh_league):
    a = reader.pitcher_barrel_counts(conn_of(mph_league), YEAR)
    b = reader.pitcher_barrel_counts(conn_of(kmh_league), YEAR)
    assert a == b and sum(v[0] for v in b.values()) / sum(v[1] for v in b.values()) < 0.3
    (kmh_league / "config" / "league_settings.json").write_text(json.dumps({"exit_velo_unit": "mph"}))
    assert reader.pitcher_barrel_counts(conn_of(kmh_league), YEAR, ttl=0) != b


def test_the_pitcher_percentile_pool_is_in_mph_with_its_barrels_and_follows_a_unit_change(mph_league, kmh_league):
    from statsplusplus.data import pitcher_contact_rank as pcr
    pools = {}
    for name, d in (("mph", mph_league), ("kmh", kmh_league)):
        c = get_connection(d)
        for pid in range(101, 114):
            c.execute("INSERT INTO players (player_id, role) VALUES (?, 11)", (pid,))
        c.commit()
        assert bba.refresh(c, d) == [YEAR]
        pcr.clear_cache()
        pools[name] = pcr._pool(c, YEAR, ttl=0)
        c.close()
    a, b = pools["mph"], pools["kmh"]
    assert a is not None and b is not None and a.group == b.group and b.values["barrel"]
    for key in ("exit_velo", "hard", "barrel", "xwoba"):
        assert b.values[key] == pytest.approx(a.values[key])
    assert max(b.values["exit_velo"].values()) < 130
    # a unit change (the aggregate is rebuilt for it) must not be answered from the pool cached for the other unit
    c = get_connection(kmh_league)
    (kmh_league / "config" / "league_settings.json").write_text(json.dumps({"exit_velo_unit": "mph"}))
    assert bba.refresh(c, kmh_league) == [YEAR]
    wrong = pcr._pool(c, YEAR, ttl=3600)
    assert wrong is not None and max(wrong.values["exit_velo"].values()) > 130
    c.close()


def test_the_players_statcast_cells_are_the_same_for_a_kmh_league_in_the_density_case(tmp_path):
    out = {}
    for name, factor in (("mph", 1.0), ("kmh", K)):
        d = _make(tmp_path, "big" + name, factor, data=rows(YEAR, n=4500))
        c = get_connection(d)
        bba.refresh(c, d)
        out[name] = bbp.profile(c, HITTER, "batter", YEAR)["statcast"]
        c.close()
    assert out["kmh"]["balls"] is None and out["kmh"]["cells"] and out["kmh"]["cells"] == out["mph"]["cells"]


# ------------------------------------------------------------------------------------------ a unit that flips after the build
def _built(d):
    c = get_connection(d)
    assert bba.refresh(c, d) == [YEAR]
    return c


def test_a_unit_flipped_after_the_build_never_gives_a_mixed_card(kmh_league, monkeypatch):
    from statsplusplus.data import pitcher_contact_rank as pcr
    import batted_ball_queries as bbq
    bba.clear_heal_state()
    c = _built(kmh_league)
    for pid in range(101, 114):
        c.execute("INSERT INTO players (player_id, role) VALUES (?, 11)", (pid,))
    c.commit()
    assert bbp.profile(c, HITTER, "batter", YEAR)["state"] == "ok" and bbq.seasons(c) == [YEAR]
    assert bbp.page_flags(c, HITTER)[0] is True
    pcr.clear_cache()
    assert pcr._pool(c, YEAR, ttl=0) is not None
    (kmh_league / "config" / "league_settings.json").write_text(json.dumps({"exit_velo_unit": "mph"}))
    # the aggregate says km/h was converted; the live reads would now say mph. With the rebuild failing (the first need would
    # normally rebuild it, see test_exit_velo_unit_heal), nothing aggregate-derived is shown.
    real_build = bba.build_season
    monkeypatch.setattr(bba, "build_season", lambda *a, **k: (_ for _ in ()).throw(sqlite3.OperationalError("locked")))
    assert bbp.profile(c, HITTER, "batter", YEAR) == {"show": False}
    assert bbp.profile(c, HITTER, "batter") == {"show": False}
    assert bbp.page_flags(c, HITTER) == (False, False)
    assert bbq.seasons(c) == [] and bbq.valid_seasons(c) == []
    pcr.clear_cache()
    assert pcr._pool(c, YEAR, ttl=0) is None
    assert bba.seasons_to_build(c, kmh_league) == [YEAR]               # the next ingest rebuilds it, and the card returns
    monkeypatch.setattr(bba, "build_season", real_build)
    assert bba.refresh(c, kmh_league) == [YEAR]
    assert bbp.profile(c, HITTER, "batter", YEAR)["state"] == "ok"
    c.close()


def test_an_aggregate_built_before_the_unit_existed_is_not_shown_for_a_kmh_league_when_it_cannot_be_rebuilt(kmh_league, monkeypatch):
    bba.clear_heal_state()
    c = _built(kmh_league)
    sig = c.execute("SELECT source_sig FROM batted_ball_league_season").fetchone()[0]
    assert sig.endswith(":kmh")
    c.execute("UPDATE batted_ball_league_season SET source_sig = ?", (sig[:-4],))      # what a raw-labelled-mph build looked like
    c.commit()
    assert bba.built_unit(sig[:-4]) == "mph"
    monkeypatch.setattr(bba, "build_season", lambda *a, **k: (_ for _ in ()).throw(sqlite3.OperationalError("locked")))
    assert bbp.profile(c, HITTER, "batter", YEAR) == {"show": False}
    c.close()


def test_an_mph_leagues_aggregate_signature_has_no_unit_suffix(mph_league):
    c = _built(mph_league)
    sig = c.execute("SELECT source_sig FROM batted_ball_league_season").fetchone()[0]
    assert not sig.endswith(":kmh") and bba.built_unit(sig) == "mph"
    c.close()


# ------------------------------------------------------------------------------------------ detection is cheap and stable
def test_detection_reads_a_bounded_sample_in_index_order(kmh_league):
    c = conn_of(kmh_league)
    seen = []
    c.set_trace_callback(seen.append)
    reader.clear_contact_cache()
    assert reader.league_ev_unit(c) == "kmh"
    c.set_trace_callback(None)
    sql = " ".join(seen)
    assert "LIMIT" in sql and "OFFSET" not in sql and "COUNT(*)" not in sql
    plan = " ".join(str(r[-1]) for r in c.execute("EXPLAIN QUERY PLAN " + reader._SAMPLE_SQL, (evu.SAMPLE,)))
    assert "TEMP B-TREE" not in plan and "ux_plate_appearances_season_pa" in plan


def test_the_unit_does_not_flip_as_the_league_grows_or_later_data_arrives(tmp_path):
    base = rows(YEAR, n=4000)
    unit = []
    d = _make(tmp_path, "grow", K, data=base[:350])
    c = get_connection(d)
    unit.append(reader.league_ev_unit(c))
    for stop in (350, 800, 2500):
        more = _shift(base[stop:stop + (1700 if stop == 800 else 450)], K) if stop != 350 else []
        for r in more:
            c.execute(f"INSERT INTO plate_appearances ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
        c.commit()
        reader.clear_contact_cache()
        unit.append(reader.league_ev_unit(c))
    assert unit == ["kmh"] * 4
    # a later season that looks like mph (a mixed history) does not change a unit decided by the first thousands of balls
    later = [{**r, "year": YEAR + 1, "date": f"{YEAR + 1}-05-01", "pa_id": 900_000 + i, "exit_velo": 80.03 + i % 20}
             for i, r in enumerate(rows(YEAR, n=6000))]
    for r in later:
        c.execute(f"INSERT INTO plate_appearances ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", tuple(r.values()))
    c.commit()
    reader.clear_contact_cache()
    assert reader.league_ev_unit(c) == "kmh"
    c.close()
