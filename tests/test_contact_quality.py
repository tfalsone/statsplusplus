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
    first = reader.league_contact_model(conn, LEAGUE, ttl=0)
    again = reader.league_contact_model(conn, LEAGUE, ttl=0)
    assert again is first and len(calls) == 1                                              # looked again, unchanged: no refit
    seed(league_dir, [api_row(99999, "2034-09-30", HR, 108.0, 27, game=99999)])
    reader.league_contact_model(conn, LEAGUE, ttl=0)
    assert len(calls) == 2                                                                 # new data: refit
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


def _seed_league(league_dir, n, seed_no, signal=True):
    rows = synthetic_league(n, seed_no, signal=signal)
    seed(league_dir, [api_row(i + 1, r["date"], r["result"], r["exit_velo"], r["launch_angle"], game=i + 1)
                      for i, r in enumerate(rows)])


def test_concurrent_requests_build_the_model_once(league_dir, monkeypatch):
    """The build is held open until all six callers have reached the lock (counted by a proxy), so it cannot pass
    unless the callers really wait on one lock and the first build serves the rest."""
    _seed_league(league_dir, 1500, 14)
    reader.clear_contact_cache()

    class CountingLock:
        def __init__(self, inner):
            self.inner, self.arrived, self.guard, self.all_here = inner, 0, threading.Lock(), threading.Event()

        def __enter__(self):
            with self.guard:
                self.arrived += 1
                if self.arrived == 6:
                    self.all_here.set()
            return self.inner.__enter__()

        def __exit__(self, *exc):
            return self.inner.__exit__(*exc)

    lock = CountingLock(reader._CACHE_LOCK)
    monkeypatch.setattr(reader, "_CACHE_LOCK", lock)
    real, calls, reached = cq.validate, [], []

    def slow_validate(*a, **k):
        calls.append(1)
        reached.append(lock.all_here.wait(10))                 # held open until every caller is at the lock
        return real(*a, **k)

    monkeypatch.setattr(cq, "validate", slow_validate)
    barrier, out = threading.Barrier(6), []

    def work():
        conn = get_connection(league_dir)
        barrier.wait(10)
        out.append(reader.league_contact_model(conn, LEAGUE))
        conn.close()

    threads = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    assert reached == [True]                                   # all six were at the lock while the one build ran
    assert len(calls) == 1 and len(out) == 6 and all(o is out[0] for o in out)


def test_a_build_that_raises_releases_the_lock_and_caches_nothing(league_dir, monkeypatch):
    _seed_league(league_dir, 1500, 15)
    reader.clear_contact_cache()
    real = cq.validate
    monkeypatch.setattr(cq, "validate", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    conn = get_connection(league_dir)
    with pytest.raises(RuntimeError):
        reader.league_contact_model(conn, LEAGUE)
    monkeypatch.setattr(cq, "validate", real)
    out = []
    t = threading.Thread(target=lambda: out.append(reader.league_contact_model(get_connection(league_dir), LEAGUE)))
    t.start()
    t.join(10)
    conn.close()
    assert not t.is_alive() and out and out[0] is not None                  # the lock was free, and a retry built it


def test_a_page_view_inside_the_ttl_does_not_read_the_fingerprint(league_dir, monkeypatch):
    _seed_league(league_dir, 1500, 16)
    reader.clear_contact_cache()
    stamps, clock = [], [1000.0]
    real = reader._stamp
    monkeypatch.setattr(reader, "_stamp", lambda *a: (stamps.append(1), real(*a))[1])
    monkeypatch.setattr(reader, "_now", lambda: clock[0])
    conn = get_connection(league_dir)
    first = reader.league_contact_model(conn, LEAGUE)
    assert len(stamps) == 1
    clock[0] += reader.CONTACT_TTL - 1
    assert reader.league_contact_model(conn, LEAGUE) is first and len(stamps) == 1     # trusted: no fingerprint
    clock[0] += 2
    assert reader.league_contact_model(conn, LEAGUE) is first and len(stamps) == 2     # past the TTL: look once, unchanged
    clock[0] += 1
    assert reader.league_contact_model(conn, LEAGUE) is first and len(stamps) == 2     # and trusted again
    conn.close()


def test_a_change_shows_up_only_once_the_ttl_has_run_out(league_dir, monkeypatch):
    _seed_league(league_dir, 1500, 17)
    reader.clear_contact_cache()
    clock = [1000.0]
    monkeypatch.setattr(reader, "_now", lambda: clock[0])
    conn = get_connection(league_dir)
    first = reader.league_contact_model(conn, LEAGUE)
    seed(league_dir, [api_row(99999, "2034-09-30", HR, 108.0, 27, game=99999)])        # new data, same season
    clock[0] += reader.CONTACT_TTL - 1
    assert reader.league_contact_model(conn, LEAGUE) is first                          # TTL live: not rebuilt
    clock[0] += 2
    second = reader.league_contact_model(conn, LEAGUE)
    seen = lambda lc: lc.gate.n_train + lc.gate.n_test
    assert second is not first and (seen(first), seen(second)) == (1500, 1501)           # TTL over: rebuilt
    conn.close()


def test_a_new_season_is_built_at_once_even_inside_the_ttl(league_dir, monkeypatch):
    seed(league_dir, [api_row(1, "2033-06-01", S, 90.0, 12)])
    reader.clear_contact_cache()
    monkeypatch.setattr(reader, "_now", lambda: 1000.0)
    conn = get_connection(league_dir)
    old = reader.league_contact_model(conn, LEAGUE)
    seed(league_dir, [api_row(2, "2034-04-02", HR, 105.0, 28)])                        # the current season changes
    new = reader.league_contact_model(conn, LEAGUE)
    conn.close()
    assert new is not old and len(reader._CONTACT_CACHE) == 2                          # a second entry, not the old one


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
    first = reader.league_contact_model(conn, LEAGUE, ttl=0)
    seed(league_dir, [dict(rows[3], exit_velo=99.0)])
    second = reader.league_contact_model(conn, LEAGUE, ttl=0)
    seed(league_dir, [dict(rows[4], result=HR)])
    third = reader.league_contact_model(conn, LEAGUE, ttl=0)
    seed(league_dir, [dict(rows[5], sac=1, result=AO)])
    fourth = reader.league_contact_model(conn, LEAGUE, ttl=0)
    seed(league_dir, [dict(rows[6], date="2034-04-20")])
    fifth = reader.league_contact_model(conn, LEAGUE, ttl=0)
    conn.close()
    assert len({id(first), id(second), id(third), id(fourth), id(fifth)}) == 5     # value, result, sac and date all count


def test_an_in_memory_database_is_never_cached(monkeypatch):
    """An in-memory database has no stable identity (a freed connection's address can be reused), so it is rebuilt."""
    reader.clear_contact_cache()
    conn = sqlite3.connect(":memory:")
    conn.executescript(db_schema_for_memory())
    conn.execute("CREATE UNIQUE INDEX ux_plate_appearances_season_pa ON plate_appearances(year, pa_id)")
    rows = synthetic_league(6000, 31)
    ab.upsert_plate_appearances(conn, [api_row(i + 1, r["date"], r["result"], r["exit_velo"], r["launch_angle"], game=i + 1)
                                       for i, r in enumerate(rows)])
    clock = [1000.0]
    monkeypatch.setattr(reader, "_now", lambda: clock[0])
    first = reader.league_contact_model(conn, LEAGUE)
    assert first is not None and first.gate.passed and reader._CONTACT_CACHE == {}
    conn.execute("DELETE FROM plate_appearances")                       # inside the TTL, the data is gone: no stale model
    assert reader.league_contact_model(conn, LEAGUE) is None
    assert reader._CONTACT_CACHE == {}


def db_schema_for_memory():
    from statsplusplus.data import db
    return db.SCHEMA


def test_the_prior_of_an_empty_bin_pools_every_neighbour_by_hand():
    """Neighbours: 10 home runs (total 20.0), 30 ground outs (0.0), 20 singles (18.0) in three of the eight cells."""
    rows = ([ball(100.0, 28, HR)] * 10                     # bin (20, 4): same exit-velocity bin, one launch-angle bin lower
            + [ball(95.0, 34, GO)] * 30                    # bin (19, 5): one exit-velocity bin lower, same launch-angle bin
            + [ball(105.0, 40, S)] * 20                    # bin (21, 6): one bin higher on both, the diagonal neighbour
            + [ball(60.0, -30, GO)] * 40)                  # far away: only moves the league mean
    m = cq.fit(rows, W)
    assert cq.bin_of(100.0, 34) == (20, 5) and m.cells.get((20, 5)) is None
    league_mean = (10 * 2.0 + 20 * 0.9) / 100              # 0.38
    assert m.league_mean == pytest.approx(league_mean)
    prior = (20.0 + 0.0 + 18.0 + cq.K * league_mean) / (10 + 30 + 20 + cq.K)    # (38 + 7.6) / 80 = 0.57
    assert prior == pytest.approx(0.57)
    assert m._prior((20, 5)) == pytest.approx(prior)
    assert m.predict(100.0, 34) == pytest.approx(prior)    # an empty bin is its prior


# --- the research script (M5)


def _write_sample(path, n=3000):
    import csv
    rng = random.Random(21)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["game_type", "date", "result", "sac", "exit_velo", "launch_angle", "sprint_speed"])
        for i in range(n):
            ev, la = rng.uniform(40, 115), rng.randint(-60, 70)
            res = HR if (ev > 98 and 18 < la < 36) else S if (ev > 82 and 4 < la < 22) else GO
            w.writerow([0, f"2034-{4 + i * 5 // n:02d}-{1 + (i % 28):02d}", res, 0, round(ev, 1), la, 25 + i % 9])
        for i in range(40):                                           # spring training and a strikeout: left out
            w.writerow([2, "2034-02-25", HR, 0, 110.0, 30, 30])
            w.writerow([0, "2034-05-01", K_, 0, 0.0, 0, 0])


def test_the_research_script_runs_on_a_synthetic_sample(tmp_path, capsys):
    import importlib.util
    path = Path(__file__).parent.parent / "scripts" / "research" / "contact_quality_gate.py"
    spec = importlib.util.spec_from_file_location("contact_quality_gate", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sample, weights = tmp_path / "s.csv", tmp_path / "w.json"
    _write_sample(sample)
    weights.write_text('{"run_space": {"woba_weights": %s}}' % str(W).replace("'", '"'))
    mod.main([str(sample), "--weights-json", str(weights)])
    out = capsys.readouterr().out
    assert "gate: GateResult(passed=True" in out and "model: 3000 regular-season batted balls" in out
    assert "sprint speed: ground balls on the later part" in out


def test_the_sprint_check_uses_only_batted_balls():
    import importlib.util
    path = Path(__file__).parent.parent / "scripts" / "research" / "contact_quality_gate.py"
    spec = importlib.util.spec_from_file_location("contact_quality_gate2", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rows = [ball(None, None, K_, date=f"2034-07-{1 + i % 28:02d}") | {"sprint_speed": 0} for i in range(2000)]
    rows += [ball(80.0 + i % 10, 5, S if i % 3 == 0 else GO, date=f"2034-06-{1 + i % 28:02d}") | {"sprint_speed": 26 + i % 6} for i in range(400)]
    assert "ground balls on the later part" in mod.sprint_check(rows, W)    # late strikeouts must not take the whole test part


def test_the_model_totals_for_a_league_reference_are_worked_out_by_hand():
    """Three bins: 10 home runs (20.0), 30 ground outs next to them (0.0) and 40 ground outs far away (0.0).

    League mean 20/80 = 0.25. Bin A: prior (0 + 20 x 0.25) / (30 + 20) = 0.1, value (20 + 20 x 0.1) / 30 = 0.7333.
    Bin B: prior (20 + 5) / 30 = 0.8333, value (0 + 20 x 0.8333) / 50 = 0.3333. Bin C has no neighbour: prior 0.25,
    value (0 + 20 x 0.25) / 60 = 0.08333. Summed over the balls: 10 x 0.7333 + 30 x 0.3333 + 40 x 0.08333 = 20.6667.
    """
    rows = [ball(100.0, 28, HR)] * 10 + [ball(95.0, 34, GO)] * 30 + [ball(60.0, -30, GO)] * 40
    m = cq.fit(rows, W)
    assert m.total_actual() == pytest.approx(20.0)
    assert m.total_expected() == pytest.approx(20.0 + 2 / 3)
    assert m.total_expected() == pytest.approx(sum(m.predict(r["exit_velo"], r["launch_angle"]) for r in rows))
