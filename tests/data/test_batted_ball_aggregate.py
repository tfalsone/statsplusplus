"""tests/data/test_batted_ball_aggregate.py: the per-season batted-ball aggregate (#145 slice 7, part A).

Temp SQLite databases only. Small fixtures are worked out by hand (exit velocities 60..99 ten times each, launch angles
in a fixed cycle); the contact-model parts are recomputed in the test from the same rows with ``contact_quality``.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))     # tests/ (for the shared helpers)

from statsplusplus import contact_quality as cq
from statsplusplus.data import atbats_ingest as ab
from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data.db import get_connection, init_schema

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
GO, AO, S, D, HR, K_, BB = 4, 5, 6, 7, 9, 1, 2
LA_CYCLE = [-5, 5, 12, 20, 28, 40, 60]                     # ground ball, ground ball, line, line, fly, fly, popup


@pytest.fixture
def league(tmp_path):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    (d / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    return d


def insert(league_dir, rows):
    """rows: dicts with the plate_appearances columns that matter; the rest default."""
    conn = get_connection(league_dir)
    for i, r in enumerate(rows):
        base = {"pa_id": 100_000 + i, "year": 2034, "date": "2034-05-01", "time": 1905, "game_id": 1, "game_type": 0,
                "batter_id": 1, "pitcher_id": 101, "team_id": 1, "inning": 1, "outs": 0, "result": GO, "sac": 0,
                "hit_loc": 0, "hit_xy": 0, "exit_velo": 80.0, "launch_angle": 5, "sprint_speed": 28}
        base.update(r)
        base.setdefault("year", int(base["date"][:4]))
        conn.execute(f"INSERT INTO plate_appearances ({', '.join(base)}) VALUES ({', '.join('?' * len(base))})", tuple(base.values()))
    conn.commit()
    conn.close()


def small_league(n=400, year=2034):
    """n batted balls: exit velocity 60 + i % 40 (each value n / 40 times), launch angle cycling, 4 batters and 2 pitchers."""
    rows = []
    for i in range(n):
        rows.append({"pa_id": year * 1000 + i, "year": year, "date": f"{year}-05-{1 + i % 28:02d}", "exit_velo": 60.0 + i % 40,
                     "launch_angle": LA_CYCLE[i % 7], "result": S if 60 + i % 40 >= 80 else GO, "batter_id": 1 + i % 4,
                     "pitcher_id": 101 + i % 2, "team_id": 10 + i % 4, "sprint_speed": 25 + i % 4})
    return rows


def run(league_dir, year=2034):
    conn = get_connection(league_dir)
    try:
        return bba.build_season(conn, league_dir, year)
    finally:
        conn.close()


def one(league_dir, sql, args=()):
    conn = get_connection(league_dir)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, args).fetchone()
    finally:
        conn.close()


def all_rows(league_dir, sql, args=()):
    conn = get_connection(league_dir)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


# --- the schema


def test_the_tables_exist_with_a_key_per_season_player_and_side(league):
    conn = get_connection(league)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(batted_ball_season)")}
    assert {"year", "player_id", "side", "pa", "bip", "sum_ev", "max_ev", "hard_n", "sweet_n", "barrel_n", "gb_n", "ld_n",
            "fb_n", "pu_n", "sum_xwoba", "sum_woba", "sprint_n", "sprint_sum", "sprint_max"} <= cols
    lcols = {r[1] for r in conn.execute("PRAGMA table_info(batted_ball_league_season)")}
    assert {"year", "hard_ev_cut", "sweet_lo", "sweet_hi", "barrel_value_cut", "gate_passed", "gate_reason", "bip", "lg_ev",
            "lg_hard", "lg_sweet", "lg_barrel", "lg_gb", "lg_ld", "lg_fb", "lg_xwoba_con", "source_sig"} <= lcols
    pk = [r[1] for r in conn.execute("PRAGMA table_info(batted_ball_season)") if r[5]]
    assert sorted(pk) == ["player_id", "side", "year"]
    conn.close()


# --- thresholds, by hand


def test_the_hard_hit_cut_is_the_exit_velocity_a_quarter_of_the_balls_reach(league):
    insert(league, small_league())
    run(league)
    lg = one(league, "SELECT * FROM batted_ball_league_season WHERE year = 2034")
    # 400 balls, 60..99 ten times each: index int(0.75 * 400) = 300 of the ascending list is 60 + 30 = 90
    assert lg["hard_ev_cut"] == 90.0 and lg["bip"] == 400
    assert lg["lg_hard"] == pytest.approx(100 / 400)                            # the quarter at 90 and up
    assert (lg["sweet_lo"], lg["sweet_hi"]) == (8, 32)


def test_every_batted_ball_is_counted_in_one_launch_angle_class_and_the_sweet_band(league):
    insert(league, small_league())
    run(league)
    lg = one(league, "SELECT * FROM batted_ball_league_season WHERE year = 2034")
    # the cycle -5, 5, 12, 20, 28, 40, 60 over 400 balls: 400 = 57 * 7 + 1, so the first angle (-5) has one extra
    n = {a: 57 + (1 if a == -5 else 0) for a in LA_CYCLE}
    assert lg["lg_gb"] == pytest.approx((n[-5] + n[5]) / 400)                    # under 10 degrees
    assert lg["lg_ld"] == pytest.approx((n[12] + n[20]) / 400)                   # 10 to under 25
    assert lg["lg_fb"] == pytest.approx((n[28] + n[40]) / 400)                   # 25 to under 50
    assert lg["lg_sweet"] == pytest.approx((n[12] + n[20] + n[28]) / 400)        # 8 to 32 degrees
    rows = all_rows(league, "SELECT SUM(gb_n + ld_n + fb_n + pu_n) AS s, SUM(bip) AS b FROM batted_ball_season WHERE side = 'batter'")
    assert rows[0]["s"] == rows[0]["b"] == 400


def test_a_batters_row_is_his_counts_and_sums_by_hand(league):
    insert(league, small_league())
    run(league)
    # batter 1 has i = 0, 4, 8, ... : exit velocity 60 + i % 40 -> 60, 64, 68, ... a repeating set of ten values
    mine = [i for i in range(400) if 1 + i % 4 == 1]
    ev = [60 + i % 40 for i in mine]
    la = [LA_CYCLE[i % 7] for i in mine]
    r = one(league, "SELECT * FROM batted_ball_season WHERE year = 2034 AND player_id = 1 AND side = 'batter'")
    assert r["pa"] == r["bip"] == 100
    assert r["sum_ev"] == pytest.approx(sum(ev)) and r["max_ev"] == max(ev)
    assert r["hard_n"] == sum(e >= 90 for e in ev)
    assert r["sweet_n"] == sum(8 <= a <= 32 for a in la)
    assert (r["gb_n"], r["ld_n"], r["fb_n"], r["pu_n"]) == (sum(a < 10 for a in la), sum(10 <= a < 25 for a in la),
                                                          sum(25 <= a < 50 for a in la), sum(a >= 50 for a in la))
    sp = [25 + i % 4 for i in mine]
    assert r["sprint_n"] == 100 and r["sprint_sum"] == sum(sp) and r["sprint_max"] == max(sp)


def test_a_pitcher_row_counts_the_balls_he_allowed_and_has_no_sprint_speed(league):
    insert(league, small_league())
    run(league)
    r = one(league, "SELECT * FROM batted_ball_season WHERE year = 2034 AND player_id = 101 AND side = 'pitcher'")
    assert r["bip"] == 200 and r["pa"] == 200                                   # every other ball, i % 2 == 0
    assert r["sprint_n"] is None and r["sprint_sum"] is None and r["sprint_max"] is None
    batters = all_rows(league, "SELECT SUM(bip) AS b FROM batted_ball_season WHERE side = 'batter'")[0]["b"]
    pitchers = all_rows(league, "SELECT SUM(bip) AS b FROM batted_ball_season WHERE side = 'pitcher'")[0]["b"]
    assert batters == pitchers == 400                                           # each ball is one batter's and one pitcher's


def test_a_traded_player_is_one_row_with_both_stints_summed(league):
    insert(league, small_league())
    run(league)
    teams = all_rows(league, "SELECT COUNT(DISTINCT team_id) AS t FROM plate_appearances WHERE batter_id = 1")[0]["t"]
    assert teams == 1                                                           # the fixture's batter 1 had one team: now trade him
    conn = get_connection(league)
    conn.execute("UPDATE plate_appearances SET team_id = 99 WHERE batter_id = 1 AND pa_id % 2 = 0")
    conn.commit()
    conn.close()
    run(league)
    rows = all_rows(league, "SELECT * FROM batted_ball_season WHERE player_id = 1 AND side = 'batter'")
    assert len(rows) == 1 and rows[0]["bip"] == 100                              # two teams, one row, the whole season


def test_plate_appearances_that_are_not_batted_balls_count_as_pa_only(league):
    rows = small_league()
    rows += [{"pa_id": 900_000 + i, "result": K_, "exit_velo": None, "launch_angle": None, "sprint_speed": None, "batter_id": 1,
              "pitcher_id": 101, "date": "2034-06-01"} for i in range(5)]
    rows += [{"pa_id": 910_000 + i, "result": BB, "exit_velo": None, "launch_angle": None, "sprint_speed": None, "batter_id": 1,
              "pitcher_id": 101, "date": "2034-06-02"} for i in range(3)]
    rows += [{"pa_id": 920_000, "result": GO, "sac": 1, "exit_velo": 40.0, "launch_angle": -10, "batter_id": 1, "pitcher_id": 101,
              "date": "2034-06-03"}]                                           # a sacrifice bunt is not a batted ball
    insert(league, rows)
    run(league)
    r = one(league, "SELECT * FROM batted_ball_season WHERE player_id = 1 AND side = 'batter' AND year = 2034")
    assert r["pa"] == 100 + 5 + 3 + 1 and r["bip"] == 100


def test_spring_training_and_other_game_types_are_left_out(league):
    insert(league, small_league() + [{"pa_id": 800_000 + i, "game_type": 2, "exit_velo": 110.0, "launch_angle": 28, "result": HR,
                                      "batter_id": 1, "date": "2034-03-01"} for i in range(50)])
    run(league)
    lg = one(league, "SELECT * FROM batted_ball_league_season WHERE year = 2034")
    assert lg["bip"] == 400                                                     # the fifty spring home runs are not in


# --- minimum counts, no data, gate


def test_a_season_with_too_few_batted_balls_is_not_built(league):
    insert(league, small_league(n=bba.MIN_LEAGUE_BIP - 1))
    assert run(league) is None
    assert all_rows(league, "SELECT COUNT(*) AS n FROM batted_ball_season")[0]["n"] == 0
    assert all_rows(league, "SELECT COUNT(*) AS n FROM batted_ball_league_season")[0]["n"] == 0


def test_a_league_with_no_plate_appearances_builds_nothing(league):
    conn = get_connection(league)
    assert bba.refresh(conn, league) == []
    conn.close()
    assert all_rows(league, "SELECT COUNT(*) AS n FROM batted_ball_season")[0]["n"] == 0


def test_a_league_whose_gate_failed_keeps_hard_hit_and_sweet_spot_and_drops_the_model_columns(league):
    insert(league, small_league())                                             # 400 balls: too few to validate the model (needs 1,300)
    run(league)
    lg = one(league, "SELECT * FROM batted_ball_league_season WHERE year = 2034")
    assert lg["gate_passed"] == 0 and "too few" in lg["gate_reason"]
    assert lg["barrel_value_cut"] is None and lg["lg_xwoba_con"] is None and lg["lg_barrel"] is None
    r = one(league, "SELECT * FROM batted_ball_season WHERE player_id = 1 AND side = 'batter'")
    assert r["hard_n"] is not None and r["sweet_n"] is not None
    assert r["barrel_n"] is None and r["sum_xwoba"] is None                      # no model, no expected-wOBA columns


def test_a_league_with_no_wOBA_weights_cannot_build_the_model_columns(league):
    (league / "config" / "tool_weights.json").unlink()
    insert(league, small_league())
    run(league)
    lg = one(league, "SELECT * FROM batted_ball_league_season WHERE year = 2034")
    assert lg["gate_passed"] == 0 and lg["lg_xwoba_con"] is None and lg["lg_woba_con"] is None
    assert one(league, "SELECT sum_woba FROM batted_ball_season WHERE player_id = 1 AND side = 'batter'")["sum_woba"] is None


def signal_league(year=2034, n=6000, seed=3):
    """A league big enough to pass the gate: results follow exit velocity and angle (as in test_recent_form.background)."""
    import random
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        ev, la = round(rng.uniform(40, 115), 1), rng.randint(-60, 70)
        p_hr = 0.6 if (ev > 98 and 18 < la < 36) else 0.02
        p_hit = 0.55 if (ev > 82 and 4 < la < 22) else 0.12
        u = rng.random()
        res = HR if u < p_hr else S if u < p_hr + p_hit else GO
        rows.append({"pa_id": year * 1000 + i, "year": year, "date": f"{year}-{4 + i * 5 // n:02d}-{1 + (i * 5 // n) % 28 + i % 20:02d}",
                     "exit_velo": ev, "launch_angle": la, "result": res, "batter_id": 1 + i % 30, "pitcher_id": 101 + i % 12,
                     "sprint_speed": 24 + i % 9})
    return rows


def test_a_league_that_passes_the_gate_gets_expected_wOBA_barrels_and_the_league_figures(league):
    rows = signal_league()
    insert(league, rows)
    run(league)
    lg = one(league, "SELECT * FROM batted_ball_league_season WHERE year = 2034")
    batted = [dict(r, date=r["date"]) for r in rows if cq.is_batted(r)]
    model = cq.fit(batted, W)
    assert lg["gate_passed"] == 1 and lg["bip"] == len(batted)
    preds = sorted(model.predict(r["exit_velo"], r["launch_angle"]) for r in batted)
    cut = preds[int((1 - bba.BARREL_SHARE) * len(preds))]
    assert lg["barrel_value_cut"] == pytest.approx(cut)
    assert lg["lg_xwoba_con"] == pytest.approx(sum(preds) / len(preds))
    assert lg["lg_woba_con"] == pytest.approx(sum(cq.woba_value(r, W) for r in batted) / len(batted))
    assert lg["lg_barrel"] == pytest.approx(sum(model.predict(r["exit_velo"], r["launch_angle"]) >= cut for r in batted) / len(batted))
    for pid in (1, 7, 30):                                                      # a few players, recomputed independently
        mine = [r for r in batted if r["batter_id"] == pid]
        got = one(league, "SELECT * FROM batted_ball_season WHERE player_id = ? AND side = 'batter' AND year = 2034", (pid,))
        assert got["bip"] == len(mine)
        assert got["sum_xwoba"] == pytest.approx(sum(model.predict(r["exit_velo"], r["launch_angle"]) for r in mine))
        assert got["sum_woba"] == pytest.approx(sum(cq.woba_value(r, W) for r in mine))
        assert got["barrel_n"] == sum(model.predict(r["exit_velo"], r["launch_angle"]) >= cut for r in mine)


# --- rebuild


def test_a_rebuild_gives_exactly_the_same_rows(league):
    insert(league, signal_league(n=2000))
    run(league)
    first = all_rows(league, "SELECT * FROM batted_ball_season ORDER BY year, player_id, side")
    first_lg = all_rows(league, "SELECT * FROM batted_ball_league_season")
    run(league)
    assert all_rows(league, "SELECT * FROM batted_ball_season ORDER BY year, player_id, side") == first
    assert [{k: v for k, v in r.items() if k != "built_at"} for r in all_rows(league, "SELECT * FROM batted_ball_league_season")] == \
           [{k: v for k, v in r.items() if k != "built_at"} for r in first_lg]


def test_a_rebuild_replaces_a_player_who_is_gone_and_is_one_transaction(league):
    insert(league, small_league())
    run(league)
    conn = get_connection(league)
    conn.execute("DELETE FROM plate_appearances WHERE batter_id = 4")
    conn.commit()
    conn.close()
    run(league)
    assert one(league, "SELECT COUNT(*) AS n FROM batted_ball_season WHERE player_id = 4 AND side = 'batter'")["n"] == 0


def test_only_seasons_that_changed_are_rebuilt_and_a_first_run_backfills_all(league, monkeypatch):
    insert(league, small_league(year=2033) + small_league(year=2034))
    seen = []
    real = bba.build_season
    monkeypatch.setattr(bba, "build_season", lambda conn, d, y: (seen.append(y), real(conn, d, y))[1])
    conn = get_connection(league)
    assert bba.refresh(conn, league) == [2033, 2034] and seen == [2033, 2034]       # the table is empty: everything is built
    seen.clear()
    assert bba.refresh(conn, league) == [] and seen == []                            # nothing changed
    conn.execute("UPDATE plate_appearances SET exit_velo = exit_velo + 1 WHERE year = 2034 AND pa_id % 5 = 0")
    conn.commit()                                                                    # same row count, different values
    assert bba.refresh(conn, league) == [2034] and seen == [2034]
    conn.close()


def test_building_a_season_reads_the_raw_rows_once_and_values_each_ball_once(league):
    insert(league, signal_league(n=3000))
    conn = get_connection(league)
    statements = []
    conn.set_trace_callback(statements.append)
    assert bba.build_season(conn, league, 2034)["gate_passed"]
    conn.close()
    assert sum(s.startswith("SELECT batter_id, pitcher_id") for s in statements) == 1     # one pass over the raw rows

    class Boom:                                                                    # a ball already valued is not valued again
        def predict(self, ev, la):
            raise AssertionError("predict called again")
    rows = [dict(r, _x=0.3) for r in small_league(n=50)]
    got = bba.aggregate(rows, bba.Thresholds(hard_ev=90.0, barrel_cut=0.5), Boom(), W)
    assert sum(c.bip for (_, side), c in got.items() if side == "batter") == 50


# --- the fingerprint: raw rows, weights, constants, builder version


def pending(league_dir):
    conn = get_connection(league_dir)
    try:
        return bba.seasons_to_build(conn, league_dir)
    finally:
        conn.close()


def refreshed(league_dir):
    conn = get_connection(league_dir)
    try:
        return bba.refresh(conn, league_dir)
    finally:
        conn.close()


def test_unchanged_inputs_do_not_trigger_a_rebuild(league):
    insert(league, small_league())
    assert refreshed(league) == [2034]
    assert pending(league) == [] and refreshed(league) == []


def test_weights_that_appear_after_the_first_build_trigger_a_rebuild(league):
    weights_file = league / "config" / "tool_weights.json"
    saved = weights_file.read_text()
    weights_file.unlink()
    insert(league, small_league())
    assert refreshed(league) == [2034]
    assert one(league, "SELECT sum_woba FROM batted_ball_season WHERE player_id = 1 AND side = 'batter'")["sum_woba"] is None
    weights_file.write_text(saved)                                                 # a calibration ran since
    assert pending(league) == [2034]
    assert refreshed(league) == [2034]
    assert one(league, "SELECT sum_woba FROM batted_ball_season WHERE player_id = 1 AND side = 'batter'")["sum_woba"] is not None
    assert pending(league) == []


def test_changed_weights_trigger_a_rebuild(league):
    insert(league, small_league())
    refreshed(league)
    (league / "config" / "tool_weights.json").write_text(json.dumps(
        {"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": dict(W, hr=2.1)}}))
    assert pending(league) == [2034]


@pytest.mark.parametrize("target,value", [(bba, ("HARD_HIT_SHARE", 0.3)), (bba, ("BARREL_SHARE", 0.05)), (bba, ("SWEET_HIGH", 30)),
                                          (bba, ("GB_MAX", 12)), (bba, ("BUILDER_VERSION", 2)), (cq, ("K", 25)),
                                          (cq, ("EV_BIN", 4.0)), (cq, ("LA_BIN", 5.0))])
def test_a_changed_constant_or_builder_version_triggers_a_rebuild(league, monkeypatch, target, value):
    insert(league, small_league())
    refreshed(league)
    assert pending(league) == []
    monkeypatch.setattr(target, value[0], value[1])
    assert pending(league) == [2034]


@pytest.mark.parametrize("sql", [
    "UPDATE plate_appearances SET batter_id = 2 WHERE pa_id = 2034000",
    "UPDATE plate_appearances SET pitcher_id = 102 WHERE pa_id = 2034002",
    "UPDATE plate_appearances SET sac = 1 WHERE pa_id = 2034000",
    "UPDATE plate_appearances SET sprint_speed = sprint_speed + 1 WHERE pa_id = 2034001",
    "UPDATE plate_appearances SET date = '2034-06-15' WHERE pa_id = 2034003",
])
def test_an_in_place_change_to_any_column_the_aggregate_reads_triggers_a_rebuild(league, sql):
    insert(league, small_league())
    refreshed(league)
    conn = get_connection(league)
    conn.execute(sql)
    conn.commit()
    conn.close()
    assert pending(league) == [2034]


def test_a_season_under_the_minimum_is_skipped_without_a_rebuild_and_starts_when_it_reaches_it(league, monkeypatch):
    insert(league, small_league(n=bba.MIN_LEAGUE_BIP - 1))
    monkeypatch.setattr(bba, "build_season", lambda *a: pytest.fail("a season under the minimum was read again"))
    assert pending(league) == [] and refreshed(league) == []
    monkeypatch.undo()
    insert(league, [{"pa_id": 777_000, "date": "2034-05-02", "exit_velo": 85.0, "launch_angle": 10, "result": S}])
    assert refreshed(league) == [2034]                                             # the count is now at the minimum


def test_a_season_that_drops_below_the_minimum_loses_its_rows_once_then_is_skipped(league):
    insert(league, small_league(n=bba.MIN_LEAGUE_BIP))
    assert refreshed(league) == [2034]
    conn = get_connection(league)
    conn.execute("DELETE FROM plate_appearances WHERE pa_id = 2034000")
    conn.commit()
    conn.close()
    assert pending(league) == [2034] and refreshed(league) == []
    assert one(league, "SELECT COUNT(*) AS n FROM batted_ball_league_season")["n"] == 0
    assert pending(league) == []


def test_a_failure_while_writing_a_season_leaves_the_old_rows_in_place(league):
    insert(league, small_league())
    run(league)
    before = all_rows(league, "SELECT * FROM batted_ball_season ORDER BY player_id, side")
    before_lg = all_rows(league, "SELECT * FROM batted_ball_league_season")
    conn = get_connection(league)
    conn.execute("UPDATE plate_appearances SET exit_velo = exit_velo + 1 WHERE pa_id % 3 = 0")
    conn.execute("CREATE TRIGGER boom BEFORE INSERT ON batted_ball_league_season BEGIN SELECT RAISE(ABORT, 'boom'); END")
    conn.commit()
    with pytest.raises(sqlite3.DatabaseError):                                      # the player rows go in, the league row fails
        bba.build_season(conn, league, 2034)
    conn.close()
    assert all_rows(league, "SELECT * FROM batted_ball_season ORDER BY player_id, side") == before
    assert all_rows(league, "SELECT * FROM batted_ball_league_season") == before_lg


# --- summing over seasons


def test_season_totals_divide_only_over_the_seasons_that_have_the_column(league):
    insert(league, signal_league(year=2033, n=2500, seed=1) + small_league(year=2034))   # 2033 passes the gate, 2034 cannot
    refreshed(league)
    conn = get_connection(league)
    t = bba.season_totals(conn, 1, "batter")
    only_2033 = bba.season_totals(conn, 1, "batter", years=[2033])
    both = {y: one(league, "SELECT * FROM batted_ball_season WHERE year = ? AND player_id = 1 AND side = 'batter'", (y,)) for y in (2033, 2034)}
    conn.close()
    assert both[2034]["sum_xwoba"] is None and both[2034]["barrel_n"] is None             # the 2034 gate failed
    assert t["bip"] == both[2033]["bip"] + both[2034]["bip"]
    assert t["xwoba_bip"] == t["barrel_bip"] == both[2033]["bip"] < t["bip"]                # the denominator leaves 2034 out
    assert t["sum_xwoba"] == pytest.approx(both[2033]["sum_xwoba"]) == only_2033["sum_xwoba"]
    assert t["sum_woba"] == pytest.approx(both[2033]["sum_woba"] + both[2034]["sum_woba"]) and t["woba_bip"] == t["bip"]
    nothing = bba.season_totals(get_connection(league), 999, "batter")
    assert nothing["bip"] is None and nothing["sum_xwoba"] is None


# --- the ingest hook


class _Client:
    def __init__(self, rows):
        self.rows = rows

    def iter_atbats(self, strict=False):
        return iter(self.rows)


def test_the_ingest_builds_the_aggregate_after_a_successful_pull(league):
    api_rows = [{"id": r["pa_id"], "player_id": r["batter_id"], "pitcher_id": r["pitcher_id"], "team_id": r["team_id"],
                 "game_id": 1, "date": r["date"], "time": 1905, "game_type": 0, "inning": 1, "outs": 0, "result": r["result"],
                 "sac": 0, "hit_loc": 0, "hit_xy": 0, "exit_velo": r["exit_velo"], "launch_angle": r["launch_angle"],
                 "sprint_speed": r["sprint_speed"]} for r in small_league()]
    conn = get_connection(league)
    conn.execute("INSERT OR REPLACE INTO games (game_id, date, played) VALUES (1, '2034-05-28', 1)")
    conn.commit()
    conn.close()
    assert ab.ingest_atbats(league, _Client(api_rows)) is not None
    assert one(league, "SELECT COUNT(*) AS n FROM plate_appearances")["n"] == 400
    hooked = all_rows(league, "SELECT * FROM batted_ball_season ORDER BY player_id, side")
    hooked_lg = [{k: v for k, v in r.items() if k != "built_at"} for r in all_rows(league, "SELECT * FROM batted_ball_league_season")]
    assert len(hooked_lg) == 1 and hooked_lg[0]["bip"] == 400 and len(hooked) == 4 + 2     # the hook built a real season
    conn = get_connection(league)
    bba.build_season(conn, league, 2034)                                                   # the builder's own output
    conn.close()
    assert all_rows(league, "SELECT * FROM batted_ball_season ORDER BY player_id, side") == hooked
    assert [{k: v for k, v in r.items() if k != "built_at"} for r in all_rows(league, "SELECT * FROM batted_ball_league_season")] == hooked_lg


def test_the_ingest_backfills_an_existing_database_when_there_is_nothing_new_to_pull(league, monkeypatch):
    insert(league, small_league())                                                  # raw rows exist, the aggregate does not
    called = []
    monkeypatch.setattr(bba, "refresh", lambda conn, d: called.append(d) or [])
    monkeypatch.setattr(ab, "atbats_needed", lambda conn, now=None: False)
    assert ab.ingest_atbats(league, _Client([])) is None                            # nothing to pull, as before
    assert called == [league]                                                       # but the aggregate was looked after


def test_a_failure_in_the_aggregate_never_fails_the_ingest(league, monkeypatch):
    def boom(conn, d):
        raise RuntimeError("aggregate broke")
    monkeypatch.setattr(bba, "refresh", boom)
    monkeypatch.setattr(ab, "atbats_needed", lambda conn, now=None: False)
    assert ab.ingest_atbats(league, _Client([])) is None                            # logged, not raised


# --- one query for every player, and the years rule


def test_the_bulk_totals_equal_the_per_player_totals_and_leave_out_players_under_the_minimum(league):
    insert(league, signal_league(year=2033, n=2500, seed=1) + small_league(year=2034))
    refreshed(league)
    conn = get_connection(league)
    for side in ("batter", "pitcher"):
        for years in ([2033], [2034], [2033, 2034], None):
            bulk = bba.season_totals_by_player(conn, side, years)
            assert bulk and all(t == bba.season_totals(conn, pid, side, years) for pid, t in bulk.items())
    everyone = bba.season_totals_by_player(conn, "batter", [2034])
    some = bba.season_totals_by_player(conn, "batter", [2034], min_bip=101)
    assert set(some) == {pid for pid, t in everyone.items() if t["bip"] >= 101} and len(some) < len(everyone)
    conn.close()


def test_an_empty_list_of_years_means_no_season_and_none_means_every_season(league):
    insert(league, small_league(year=2033) + small_league(year=2034))
    refreshed(league)
    conn = get_connection(league)
    assert bba.season_totals(conn, 1, "batter", [])["bip"] is None
    assert bba.season_totals_by_player(conn, "batter", []) == {}
    both = bba.season_totals(conn, 1, "batter", None)["bip"]
    assert both == bba.season_totals(conn, 1, "batter", [2033])["bip"] + bba.season_totals(conn, 1, "batter", [2034])["bip"]
    conn.close()


def test_one_season_that_fails_does_not_block_the_later_ones(league, monkeypatch):
    insert(league, small_league(year=2033) + small_league(year=2034))
    real = bba.build_season

    def flaky(conn, d, y):
        if y == 2033:
            raise RuntimeError("bad season")
        return real(conn, d, y)
    monkeypatch.setattr(bba, "build_season", flaky)
    conn = get_connection(league)
    assert bba.refresh(conn, league) == [2034]                                       # 2033 is logged and left for the next call
    assert one(league, "SELECT COUNT(*) AS n FROM batted_ball_league_season WHERE year = 2034")["n"] == 1
    monkeypatch.setattr(bba, "build_season", real)
    assert bba.refresh(conn, league) == [2033]                                       # retried, 2034 untouched
    conn.close()
