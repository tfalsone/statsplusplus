"""tests/test_contact_quality.py — the league-internal contact-quality (expected wOBA) model and its gate (#145 slice 4).

Synthetic batted balls with a known exit-velocity / launch-angle rule; expected values are worked out by hand.
"""

import random
import sqlite3
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest

from statsplusplus import contact_quality as cq
from statsplusplus.data import atbats_ingest as ab
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data.db import get_connection, init_schema
from statsplusplus.rolling_stats import LeagueWoba

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
LEAGUE = LeagueWoba(weights=W, lg_woba=0.32, woba_scale=1.25)
K_, GO, AO, S, D, T, HR = 1, 4, 5, 6, 7, 8, 9


def ball(ev, la, result, date="2034-05-01", sac=0):
    return {"exit_velo": ev, "launch_angle": la, "result": result, "sac": sac, "date": date}


def test_value_of_a_batted_ball_is_its_woba_weight():
    assert cq.woba_value(ball(100.0, 28, HR), W) == 2.0
    assert cq.woba_value(ball(90.0, 10, S), W) == 0.9
    assert cq.woba_value(ball(95.0, 15, D), W) == 1.25
    assert cq.woba_value(ball(95.0, 15, T), W) == 1.6
    assert cq.woba_value(ball(70.0, -10, GO), W) == 0.0
    assert cq.woba_value(ball(85.0, 40, AO), W) == 0.0


def test_what_is_not_a_batted_ball_has_no_value():
    assert cq.woba_value(ball(0.0, 0, K_), W) is None                      # no contact
    assert cq.woba_value(ball(80.0, 5, 2), W) is None                      # a walk that carries a velocity
    assert cq.woba_value(ball(None, None, GO), W) is None                  # no velocity stored
    assert cq.woba_value(ball(60.0, None, GO), W) is None
    assert cq.woba_value(ball(0.0, 0, GO), W) is None
    assert cq.woba_value(ball(45.0, -40, GO, sac=1), W) is None            # a sacrifice hit (bunt) is not in wOBA
    assert cq.woba_value(ball(80.0, 40, AO, sac=1), W) == 0.0              # a sacrifice fly is, as an out


def test_bin_edges():
    assert cq.bin_of(60.0, 10) == cq.bin_of(64.9, 10)
    assert cq.bin_of(65.0, 10) != cq.bin_of(64.9, 10)
    assert cq.bin_of(10.0, 0) == cq.bin_of(10.0, 5.9) != cq.bin_of(10.0, 6.0)
    assert cq.bin_of(300.0, 0) == cq.bin_of(125.0, 0)                      # clamped at the top
    assert cq.bin_of(5.0, 0)[0] == cq.bin_of(20.0, 0)[0]                   # and at the bottom
    assert cq.bin_of(90.0, 500)[1] == cq.bin_of(90.0, 90)[1] and cq.bin_of(90.0, -500)[1] == cq.bin_of(90.0, -90)[1]


def test_a_dense_bin_predicts_its_mean_and_the_league_mean_is_the_fallback():
    rows = [ball(100.0, 28, HR)] * 150 + [ball(100.0, 28, GO)] * 50 + [ball(60.0, -30, GO)] * 200
    m = cq.fit(rows, W)
    assert m.n == 400 and m.league_mean == pytest.approx((150 * 2.0) / 400)
    n, k = 200, cq.K
    assert m.predict(100.0, 28) == pytest.approx((n * 1.5 + k * m._prior(cq.bin_of(100.0, 28))) / (n + k))
    assert m.predict(100.0, 28) > 1.3
    assert m.predict(60.0, -30) < 0.1
    assert m.predict(75.0, 60) == pytest.approx(m.league_mean)             # no ball nearby: the league mean


def test_a_sparse_bin_is_shrunk_by_n_over_n_plus_k():
    rows = [ball(60.0, -30, GO)] * 300 + [ball(110.0, 30, HR)]            # one lone home run, far from everything
    m = cq.fit(rows, W)
    lone = (1 * 2.0 + cq.K * m.league_mean) / (1 + cq.K)
    assert m.predict(110.0, 30) == pytest.approx(lone)
    assert m.predict(110.0, 30) < 0.5                                      # one home run does not make a barrel


def test_an_empty_bin_next_to_a_dense_one_takes_its_neighbours_not_the_league_mean():
    rows = [ball(100.0, 28, HR)] * 100 + [ball(60.0, -30, GO)] * 400
    m = cq.fit(rows, W)
    ev, la = 100.0, 28 + 6                                                 # the next launch-angle bin: no balls in it
    assert cq.bin_of(ev, la) != cq.bin_of(100.0, 28)
    # dense neighbour: 100 balls worth 200 in total, shrunk once toward the league mean by K
    assert m.predict(ev, la) == pytest.approx((200.0 + cq.K * m.league_mean) / (100 + cq.K))
    assert m.predict(ev, la) > 1.5 > m.league_mean


def test_a_lone_ball_does_not_make_its_neighbours_a_barrel():
    """The neighbour mean is itself shrunk: one home run next door is one ball, not a trend."""
    rows = [ball(60.0, -30, GO)] * 300 + [ball(110.0, 30, HR)]
    m = cq.fit(rows, W)
    expect = (2.0 + cq.K * m.league_mean) / (1 + cq.K)
    assert m.predict(110.0, 36) == pytest.approx(expect)                 # the next launch-angle bin, empty
    assert m.predict(115.0, 36) == pytest.approx(expect)                 # and the next exit-velocity bin
    assert expect < 0.2


def test_the_prior_is_the_league_mean_when_nothing_is_next_to_a_bin():
    m = cq.fit([ball(60.0, -30, GO)] * 50 + [ball(110.0, 30, HR)] * 50, W)
    assert m._prior(cq.bin_of(80.0, 70)) == m.league_mean


def test_fit_is_deterministic_and_order_free():
    rng = random.Random(3)
    rows = [ball(rng.uniform(40, 115), rng.uniform(-60, 70), rng.choice([GO, AO, S, D, HR])) for _ in range(500)]
    shuffled = rows[:]
    rng.shuffle(shuffled)
    a, b = cq.fit(rows, W), cq.fit(shuffled, W)
    for ev, la in ((90, 10), (100, 28), (60, -30), (75, 45)):
        assert a.predict(ev, la) == pytest.approx(b.predict(ev, la))
    assert a.league_mean == pytest.approx(b.league_mean)


def test_fit_ignores_what_is_not_a_batted_ball():
    m = cq.fit([ball(0.0, 0, K_)] * 50 + [ball(80.0, 5, 2)] * 10, W)
    assert m.n == 0 and m.predict(90.0, 10) == 0.0


def synthetic_league(n, seed, signal=True, days=100):
    """Batted balls over `days` dates; with signal the result follows exit velocity and launch angle."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        ev, la = rng.uniform(40, 115), rng.uniform(-60, 70)
        if signal:
            p_hr = 0.6 if (ev > 98 and 18 < la < 36) else 0.02
            p_hit = 0.55 if (ev > 82 and 4 < la < 22) else 0.12
            u = rng.random()
            result = HR if u < p_hr else S if u < p_hr + p_hit else GO
        else:
            result = rng.choice([GO, GO, GO, S, HR])
        rows.append(ball(round(ev, 1), round(la), result, date=f"2034-{4 + i * days // n // 30:02d}-{1 + (i * days // n) % 28:02d}"))
    return rows


def test_the_gate_passes_when_contact_predicts_results():
    g = cq.validate(synthetic_league(6000, 1), W)
    assert g.passed and g.reason == "ok"
    assert g.mse_model < g.mse_baseline and g.r2 > 0.1
    assert abs(g.bias) < 0.05
    assert g.n_train > 0 and g.n_test > 0 and g.n_train + g.n_test == 6000


def test_the_gate_fails_when_contact_carries_no_signal():
    g = cq.validate(synthetic_league(6000, 2, signal=False), W)
    assert not g.passed and g.reason == "model does not beat the league mean"


def test_the_gate_fails_on_too_little_data():
    g = cq.validate(synthetic_league(300, 3), W)
    assert not g.passed and "too few" in g.reason


def test_the_split_is_by_date_with_the_earlier_part_for_training():
    rows = synthetic_league(2000, 4)
    train, test = cq.split_by_date(rows)
    assert max(r["date"] for r in train) < min(r["date"] for r in test)
    assert len(train) + len(test) == 2000 and 0.55 < len(train) / 2000 < 0.7


def test_the_gate_reports_the_baseline_beside_the_model():
    g = cq.validate(synthetic_league(6000, 5), W)
    assert g.mse_baseline > g.mse_model > 0 and g.r2 < 1


@pytest.fixture
def league_dir(tmp_path):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    return d


def api_row(pa_id, date, result, ev, la, game_type=0, sac=0, game=1):
    return {"id": pa_id, "player_id": pa_id % 7, "pitcher_id": 900, "team_id": 10, "game_id": game, "date": date,
            "time": 1905, "game_type": game_type, "inning": 1, "outs": 0, "result": result, "sac": sac,
            "hit_loc": 0, "hit_xy": 255, "exit_velo": ev, "launch_angle": la, "sprint_speed": 28 if ev else 0}


def seed(league_dir, rows):
    conn = get_connection(league_dir)
    ab.upsert_plate_appearances(conn, rows)
    conn.commit()
    conn.close()


def test_reader_gives_regular_season_batted_balls_of_the_current_season(league_dir):
    seed(league_dir, [api_row(1, "2034-04-02", HR, 105.0, 28), api_row(2, "2034-04-03", GO, 70.0, -20),
                      api_row(3, "2034-04-04", K_, 0.0, 0),                              # no contact
                      api_row(4, "2034-02-25", HR, 110.0, 30, game_type=2),              # spring training
                      api_row(5, "2034-07-11", HR, 112.0, 30, game_type=4),              # all-star game
                      api_row(6, "2033-06-01", S, 90.0, 12)])                            # last season
    conn = get_connection(league_dir)
    rows = reader.load_batted_balls(conn)
    conn.close()
    assert sorted(r["result"] for r in rows) == [GO, HR]
    assert all(set(r) >= {"date", "result", "sac", "exit_velo", "launch_angle"} for r in rows)


def test_reader_year_picks_a_season(league_dir):
    seed(league_dir, [api_row(1, "2034-04-02", HR, 105.0, 28), api_row(2, "2033-06-01", S, 90.0, 12)])
    conn = get_connection(league_dir)
    assert [r["result"] for r in reader.load_batted_balls(conn, year=2033)] == [S]
    conn.close()


def test_the_league_model_is_cached_until_the_data_changes(league_dir, monkeypatch):
    rows = synthetic_league(1500, 8)
    seed(league_dir, [api_row(i + 1, r["date"], r["result"], r["exit_velo"], r["launch_angle"], game=i + 1)
                      for i, r in enumerate(rows)])
    calls = []
    real = cq.validate
    monkeypatch.setattr(cq, "validate", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    reader.clear_contact_cache()
    conn = get_connection(league_dir)
    first = reader.league_contact_model(conn, LEAGUE)
    again = reader.league_contact_model(conn, LEAGUE)
    assert again is first and len(calls) >= 1
    n = len(calls)
    reader.league_contact_model(conn, LEAGUE)
    assert len(calls) == n                                                                 # cached: no refit
    seed(league_dir, [api_row(99999, "2034-09-30", HR, 108.0, 27, game=99999)])
    reader.league_contact_model(conn, LEAGUE)
    assert len(calls) > n                                                                  # new data: refit
    conn.close()


def test_the_league_model_says_whether_the_gate_passed(league_dir):
    rows = synthetic_league(6000, 9)
    seed(league_dir, [api_row(i + 1, r["date"], r["result"], r["exit_velo"], r["launch_angle"], game=i + 1)
                      for i, r in enumerate(rows)])
    reader.clear_contact_cache()
    conn = get_connection(league_dir)
    league = reader.league_contact_model(conn, LEAGUE)
    conn.close()
    assert league.gate.passed and league.model.n == 6000


def test_a_league_with_no_batted_balls_has_no_model(league_dir):
    reader.clear_contact_cache()
    conn = get_connection(league_dir)
    assert reader.league_contact_model(conn, LEAGUE) is None
    conn.close()


def test_split_by_date_cannot_wrap_around_when_nothing_is_asked_for_training():
    rows = [ball(90.0, 10, S, date="2034-05-01")] * 5                    # first and last row share a date
    assert cq.split_by_date(rows, fraction=0.0) == ([], rows)
    assert cq.split_by_date([]) == ([], [])


# --- the contract of league_contact_model


def test_a_failed_gate_gives_no_model_but_keeps_the_gate_for_diagnostics(league_dir):
    rows = synthetic_league(6000, 12, signal=False)
    seed(league_dir, [api_row(i + 1, r["date"], r["result"], r["exit_velo"], r["launch_angle"], game=i + 1)
                      for i, r in enumerate(rows)])
    reader.clear_contact_cache()
    conn = get_connection(league_dir)
    league = reader.league_contact_model(conn, LEAGUE)
    conn.close()
    assert league.model is None and league.usable is False
    assert not league.gate.passed and league.gate.reason == "model does not beat the league mean"


def test_a_passed_gate_is_usable(league_dir):
    rows = synthetic_league(6000, 13)
    seed(league_dir, [api_row(i + 1, r["date"], r["result"], r["exit_velo"], r["launch_angle"], game=i + 1)
                      for i, r in enumerate(rows)])
    reader.clear_contact_cache()
    conn = get_connection(league_dir)
    league = reader.league_contact_model(conn, LEAGUE)
    conn.close()
    assert league.usable and league.model is not None and league.gate.passed


def test_concurrent_requests_build_the_model_once(league_dir, monkeypatch):
    rows = synthetic_league(1500, 14)
    seed(league_dir, [api_row(i + 1, r["date"], r["result"], r["exit_velo"], r["launch_angle"], game=i + 1)
                      for i, r in enumerate(rows)])
    reader.clear_contact_cache()
    real, calls = cq.validate, []
    monkeypatch.setattr(cq, "validate", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    out = []

    def work():
        conn = get_connection(league_dir)
        out.append(reader.league_contact_model(conn, LEAGUE))
        conn.close()

    threads = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(calls) == 1 and all(o is out[0] for o in out)


def test_the_cache_is_bounded_and_evicts_the_oldest(league_dir, monkeypatch):
    seed(league_dir, [api_row(1, "2034-04-02", HR, 105.0, 28)])
    reader.clear_contact_cache()
    monkeypatch.setattr(reader, "_CACHE_SIZE", 2)
    conn = get_connection(league_dir)
    for scale in (1.0, 1.1, 1.2):
        reader.league_contact_model(conn, LeagueWoba(weights={**W, "hr": 2.0 * scale}, lg_woba=0.32))
    conn.close()
    assert len(reader._CONTACT_CACHE) == 2


def test_an_in_place_change_to_a_row_rebuilds_the_model(league_dir, monkeypatch):
    """Same row count, same newest id: only the stored values changed (a corrected re-import)."""
    rows = [api_row(i + 1, "2034-04-02", GO, 70.0 + i % 20, 5, game=i + 1) for i in range(40)]
    seed(league_dir, rows)
    reader.clear_contact_cache()
    conn = get_connection(league_dir)
    first = reader.league_contact_model(conn, LEAGUE)
    seed(league_dir, [dict(rows[3], exit_velo=99.0)])
    second = reader.league_contact_model(conn, LEAGUE)
    seed(league_dir, [dict(rows[4], result=HR)])
    third = reader.league_contact_model(conn, LEAGUE)
    conn.close()
    assert first is not second and second is not third


def test_the_cache_key_works_for_an_in_memory_database():
    conn = sqlite3.connect(":memory:")
    conn.executescript(db_schema_for_memory())
    key = reader._cache_key(conn, 2034, LEAGUE)
    assert key is not None and id(conn) in key
    other = sqlite3.connect(":memory:")
    other.executescript(db_schema_for_memory())
    assert reader._cache_key(other, 2034, LEAGUE) != key


def db_schema_for_memory():
    from statsplusplus.data import db
    return db.SCHEMA
