"""tests/test_expected_form.py: the ratings band's numbers (#145): the fit, the spread, the gate, the cache.

Pure parts are checked against values worked out by hand; the fit runs on a synthetic league whose rates follow a planted line
of the ratings, so the expected value is known in advance. Coverage is counted on rolling windows of held-out (out-of-fold)
players, with a game-level effect added so counting every plate appearance as independent would not cover.
"""

from __future__ import annotations

import json
import math
import random
import sys
import threading
from datetime import date, timedelta
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))

from statsplusplus.data import expected_form as ef
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data.db import get_connection, init_schema

W = {"ubb": 0.7, "hbp": 0.75, "b1": 0.9, "b2": 1.25, "b3": 1.6, "hr": 2.0}
K_, BB, GO, S = 1, 2, 4, 6
GAMES, PER_GAME = 100, 4                      # 400 plate appearances a player


# --- pure maths worked out by hand ------------------------------------------------------------------------------------

def test_wls_recovers_an_exact_line_and_weights_pull_toward_heavy_points():
    beta = ef.wls([[0.0], [1.0], [2.0], [3.0]], [2.0, 5.0, 8.0, 11.0], [1.0, 2.0, 3.0, 4.0])
    assert beta == pytest.approx([2.0, 3.0])
    beta = ef.wls([[0.0], [1.0], [2.0]], [0.0, 1.0, 5.0], [1.0, 1.0, 100.0])        # the heavy point at x=2 is nearly on the line
    assert beta[0] + 2 * beta[1] == pytest.approx(5.0, abs=0.1)


TOT = [10, 8, 3, 5, 2, 1, 0, 1, 3.0, 3.3]          # pa, ab, h, tb, k, bb, hbp, sf, wnum, xnum


def test_season_values_by_hand():
    assert ef.season_value("woba", TOT) == pytest.approx(3.0 / (8 + 1 + 0 + 1))          # .300 over AB + BB + HBP + SF
    assert ef.season_value("xwoba", TOT) == pytest.approx(0.33)
    assert ef.season_value("k", TOT) == pytest.approx(0.2)
    assert ef.season_value("bb", TOT) == pytest.approx(0.1)
    assert ef.season_value("kbb", TOT) == pytest.approx(0.1)
    assert ef.season_value("ops", TOT) == pytest.approx((3 + 1 + 0) / 10 + 5 / 8)         # .400 + .625
    assert ef.unit_size("woba", TOT) == 10 and ef.unit_size("k", TOT) == 10
    assert ef.season_value("k", [0] * 10) is None and ef.season_value("ops", [0] * 10) is None


def cluster(pa, k=0, ab=None, h=0, tb=0):
    v = [0.0] * 10
    v[0], v[1], v[2], v[3], v[4] = pa, pa if ab is None else ab, h, tb, k
    return v


def test_a_game_is_one_draw_so_the_variance_is_larger_than_counting_every_plate_appearance():
    c1, c2 = cluster(4, k=2), cluster(4, k=0)
    tot = [a + b for a, b in zip(c1, c2)]                  # 2 strikeouts in 8: R = .25, total denominator 8
    # game 1: (2 - .25 * 4) / 8 = .125, game 2: (0 - 1) / 8 = -.125
    assert ef.sampling_variance("k", [c1, c2], tot) == pytest.approx(2 * 0.125 ** 2)
    one_each = [cluster(1, k=1), cluster(1, k=1)] + [cluster(1)] * 6
    # each PA alone: two with (1 - .25) / 8 and six with -.25 / 8
    assert ef.sampling_variance("k", one_each, tot) == pytest.approx(2 * (0.75 / 8) ** 2 + 6 * (0.25 / 8) ** 2)
    assert ef.sampling_variance("k", [c1, c2], tot) > ef.sampling_variance("k", one_each, tot)


def test_the_variance_of_ops_is_the_linearised_variance_of_obp_plus_slg():
    c1, c2 = cluster(4, h=2, tb=3), cluster(4)
    tot = [a + b for a, b in zip(c1, c2)]                  # ab 8, h 2, tb 3: obp .25, slg .375
    # game 1: (2 - .25 * 4) / 8 + (3 - .375 * 4) / 8 = .3125; game 2 is its mirror
    assert ef.sampling_variance("ops", [c1, c2], tot) == pytest.approx(2 * 0.3125 ** 2)
    assert ef.sampling_variance("woba", [cluster(0)], [0.0] * 10) is None


# --- a synthetic league whose rates follow a planted line of the ratings ------------------------------------------------

def p_k(ks):
    return 0.32 - 0.004 * (ks - 20)                 # 20 -> .32, 80 -> .08


def make_league(tmp_path, *, n=120, seed=7, side="batter", related=True, game_effect=0.0, ks_null=False, weights=True, scale="20-80"):
    d = tmp_path / "lg"
    (d / "config").mkdir(parents=True)
    init_schema(d)
    (d / "config" / "league_settings.json").write_text(json.dumps({"ratings_scale": scale}))
    if weights:
        (d / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"woba_scale": 1.25, "lg_woba": 0.33, "woba_weights": W}}))
    conn = get_connection(d)
    rng = random.Random(seed)
    rows, pa_id, truth = [], 1, {}
    for i in range(n):
        pid = 100 + i
        ks = rng.randint(20, 80)
        p = p_k(ks) if related else 0.2
        truth[pid] = p
        conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (?,?,?,?,?,?,?)",
                     (pid, f"P{pid}", 27, 1, "1", 8 if side == "batter" else 1, 0 if side == "batter" else 11))
        conn.execute("INSERT INTO ratings (player_id, snapshot_date, cntct, gap, pow, eye, ks, stf, ctrl) VALUES (?,?,?,?,?,?,?,?,?)",
                     (pid, "2034-09-30", 50, 50, 50, 50, None if ks_null else ks, ks, ks))
        for g in range(GAMES):
            shift = rng.uniform(-game_effect, game_effect)
            pg = min(0.95, max(0.02, p + shift))
            d_ = (date(2034, 4, 1) + timedelta(days=g // 3)).isoformat()
            for j in range(PER_GAME):
                res = K_ if rng.random() < pg else (BB if rng.random() < 0.1 else GO)
                batter, pitcher = (pid, 9000) if side == "batter" else (8000, pid)
                rows.append((pa_id, 2034, d_, 1905, pid * 1000 + g, 0, batter, pitcher, 1, 1, 0, res, 0, 0, 255, 0.0, 0, 0))
                pa_id += 1
    conn.executemany("INSERT INTO plate_appearances (pa_id, year, date, time, game_id, game_type, batter_id, pitcher_id, team_id, "
                     "inning, outs, result, sac, hit_loc, hit_xy, exit_velo, launch_angle, sprint_speed) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (9000, 'Pit', 27, 2, '1', 1, 11)")
    conn.commit()
    conn.close()
    return d, truth


@pytest.fixture(autouse=True)
def _fresh_cache():
    ef.clear_cache()
    reader.clear_contact_cache()
    yield
    ef.clear_cache()
    reader.clear_contact_cache()


def ask(d, pid, stat="k_pct", window=100, side="batter"):
    conn = get_connection(d)
    try:
        return ef.expectation(conn, d, pid, side, stat, window, 2034)
    finally:
        conn.close()


def test_the_expected_strikeout_rate_follows_the_planted_line_of_the_ratings(tmp_path):
    d, truth = make_league(tmp_path)
    errs = []
    for pid, p in truth.items():
        r = ask(d, pid)
        assert r["shown"] and r["reason"] is None
        errs.append(abs(r["value"] - 100 * p))
    assert sum(errs) / len(errs) < 1.2                    # percentage points; the planted rate itself is hit with sampling noise
    assert max(errs) < 4.0


def test_the_band_is_the_value_plus_and_minus_one_spread_in_the_panels_units(tmp_path):
    d, truth = make_league(tmp_path)
    pid = next(iter(truth))
    r = ask(d, pid)
    assert r["low"] < r["value"] < r["high"]
    assert r["value"] - r["low"] == pytest.approx(r["high"] - r["value"])             # symmetric away from the floor at zero
    assert 100 * min(truth.values()) < 100 and r["value"] < 40                           # a share in points, not a fraction


def test_a_longer_window_gives_a_narrower_band_by_about_the_square_root_of_its_length(tmp_path):
    d, truth = make_league(tmp_path)
    pid = list(truth)[3]
    half = {w: (lambda r: (r["high"] - r["low"]) / 2)(ask(d, pid, window=w)) for w in (50, 100, 200)}
    assert half[50] > half[100] > half[200]
    assert 1.2 < half[100] / half[200] < 1.45             # sqrt(2) = 1.41 if sampling alone, less with the player-to-player spread


def test_a_window_under_50_and_a_stat_without_a_band_say_why_and_draw_nothing(tmp_path):
    d, truth = make_league(tmp_path)
    pid = next(iter(truth))
    assert ask(d, pid, window=25) == {"shown": False, "reason": "short_window", "value": None, "low": None, "high": None}
    assert ask(d, pid, stat="fip")["reason"] == "not_offered"
    assert ask(d, pid, stat="woba", side="pitcher")["reason"] == "not_offered"        # a pitcher's wOBA against has no band
    assert ask(d, pid, stat="xwoba", side="pitcher")["reason"] == "not_offered"
    assert ask(d, pid, stat="made_up")["reason"] == "not_offered"


def test_ratings_that_explain_nothing_fail_the_gate_and_show_no_band(tmp_path):
    d, truth = make_league(tmp_path, related=False)
    r = ask(d, next(iter(truth)))
    assert r["shown"] is False and r["reason"] == "weak"
    conn = get_connection(d)
    fits = ef.league_fits(conn, d, 2034, "batter")
    conn.close()
    assert fits.fits["k_pct"].r2 < ef.GATE_R2


def test_ratings_that_explain_the_stat_pass_the_gate_with_a_high_out_of_fold_r_squared(tmp_path):
    d, _ = make_league(tmp_path)
    conn = get_connection(d)
    fit = ef.league_fits(conn, d, 2034, "batter").fits["k_pct"]
    conn.close()
    assert fit.usable and fit.r2 > 0.75
    assert len(fit.members) == 120


def test_a_gate_floor_is_applied_per_stat(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path)
    monkeypatch.setattr(ef, "GATE_R2", 0.999)
    assert ask(d, next(iter(truth)))["reason"] == "weak"


def test_a_league_whose_export_has_no_values_for_a_needed_rating_shows_no_band(tmp_path):
    d, truth = make_league(tmp_path, ks_null=True)
    assert ask(d, next(iter(truth)))["reason"] == "missing_ratings"


def test_a_league_with_no_ratings_stored_at_all_shows_no_band_and_reads_nothing_else(tmp_path):
    d, truth = make_league(tmp_path)
    conn = get_connection(d)
    conn.execute("DELETE FROM ratings")
    conn.commit()
    conn.close()
    for stat in ("k_pct", "woba", "ops"):
        assert ask(d, next(iter(truth)), stat=stat)["reason"] == "missing_ratings"


def test_a_player_without_ratings_gets_no_band_and_a_league_too_small_to_fit_gets_none(tmp_path):
    d, truth = make_league(tmp_path)
    conn = get_connection(d)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (7, 'N', 20, 1, '1', 8, 0)")
    conn.execute("INSERT INTO plate_appearances (pa_id, year, date, game_id, game_type, batter_id, pitcher_id, result, sac) "
                 "VALUES (999999, 2034, '2034-05-01', 7, 0, 7, 9000, 1, 0)")
    conn.commit()
    conn.close()
    assert ask(d, 7)["reason"] == "no_ratings"
    small, truth2 = make_league(tmp_path / "s", n=ef.MIN_POOL - 1)
    assert ask(small, next(iter(truth2)))["reason"] == "no_fit"


def test_woba_needs_the_leagues_weights_and_xwoba_its_contact_model(tmp_path):
    d, truth = make_league(tmp_path, weights=False)
    pid = next(iter(truth))
    assert ask(d, pid, stat="woba")["reason"] == "no_weights"
    assert ask(d, pid, stat="ops")["shown"] in (True, False)           # OPS needs no weights; it is judged on its own fit
    d2, truth2 = make_league(tmp_path / "w")
    assert ask(d2, next(iter(truth2)), stat="xwoba")["reason"] == "no_contact_model"       # no batted balls in this league


def test_wOBA_is_given_as_a_fraction_and_ops_alongside(tmp_path):
    d, truth = make_league(tmp_path)
    pid = next(iter(truth))
    w = ask(d, pid, stat="woba")
    if w["shown"]:
        assert 0.0 < w["low"] < w["value"] < w["high"] < 1.0
    o = ask(d, pid, stat="ops")
    if o["shown"]:
        assert 0.0 < o["value"] < 2.0


def test_a_pitcher_gets_strikeouts_minus_walks_from_the_batters_he_faced(tmp_path):
    d, truth = make_league(tmp_path, side="pitcher")
    pid = next(iter(truth))
    r = ask(d, pid, stat="k_minus_bb", side="pitcher")
    assert r["shown"] and r["low"] < r["value"] < r["high"]
    k = ask(d, pid, stat="k_pct", side="pitcher")
    assert abs(k["value"] - 100 * truth[pid]) < 6


# --- held-out coverage --------------------------------------------------------------------------------------------------

def rolling(d, pid, w):
    """A hitter's rolling strikeout share after each game day, from his own rows, in points."""
    conn = get_connection(d)
    rows = conn.execute("SELECT date, result FROM plate_appearances WHERE batter_id = ? ORDER BY pa_id", (pid,)).fetchall()
    conn.close()
    k = [1 if r[1] == K_ else 0 for r in rows]
    out = []
    for hi in range(w, len(rows) + 1):
        if hi == len(rows) or rows[hi][0] != rows[hi - 1][0]:
            out.append(100.0 * sum(k[hi - w:hi]) / w)
    return out


def test_about_two_in_three_held_out_rolling_values_land_inside_the_band_where_counting_each_pa_alone_would_not(tmp_path):
    d, truth = make_league(tmp_path, n=150, seed=3, game_effect=0.28)
    inside = naive = total = 0
    conn = get_connection(d)
    fit = ef.league_fits(conn, d, 2034, "batter").fits["k_pct"]
    conn.close()
    for pid in truth:
        r = ask(d, pid, window=100)
        e, half = r["value"], (r["high"] - r["low"]) / 2
        # the band counting every PA as an independent draw (binomial at his expected rate, 100 PA, in points) plus the same spread of talent
        tau = math.sqrt(fit.map_for(pid).tau2) * 100
        naive_half = math.sqrt(e * (100 - e) / 100 + tau ** 2)
        for v in rolling(d, pid, 100):
            total += 1
            inside += abs(v - e) <= half
            naive += abs(v - e) <= naive_half
    assert 0.62 <= inside / total <= 0.74, inside / total
    assert naive / total < inside / total - 0.03, (naive / total, inside / total)


# --- cache --------------------------------------------------------------------------------------------------------------

def count_builds(monkeypatch):
    calls = []
    real = ef.build

    def counting(*a, **k):
        calls.append(1)
        return real(*a, **k)
    monkeypatch.setattr(ef, "build", counting)
    return calls


def test_a_second_request_inside_the_ttl_does_not_rebuild_and_a_changed_league_rebuilds_after_it(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path)
    calls = count_builds(monkeypatch)
    clock = [1000.0]
    monkeypatch.setattr(reader, "_now", lambda: clock[0])
    pid = next(iter(truth))
    ask(d, pid)
    ask(d, pid, window=200)
    assert len(calls) == 1                                  # both windows read the one cached fit
    clock[0] += reader.CONTACT_TTL + 1
    ask(d, pid)
    assert len(calls) == 1                                  # time is up, the signature is unchanged: no rebuild
    conn = get_connection(d)
    conn.execute("INSERT INTO plate_appearances (pa_id, year, date, game_id, game_type, batter_id, pitcher_id, result, sac) "
                 "VALUES (888888, 2034, '2034-09-01', 5, 0, ?, 9000, 1, 0)", (pid,))
    conn.commit()
    conn.close()
    clock[0] += reader.CONTACT_TTL + 1
    ask(d, pid)
    assert len(calls) == 2                                  # a new plate appearance moved the signature


def test_new_ratings_rebuild_the_fit_after_the_ttl(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path)
    calls = count_builds(monkeypatch)
    clock = [1000.0]
    monkeypatch.setattr(reader, "_now", lambda: clock[0])
    pid = next(iter(truth))
    ask(d, pid)
    conn = get_connection(d)
    conn.execute("UPDATE ratings SET ks = ks + 1 WHERE player_id = ?", (pid,))
    conn.commit()
    conn.close()
    clock[0] += reader.CONTACT_TTL + 1
    ask(d, pid)
    assert len(calls) == 2


def test_the_cache_is_bounded(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path)
    monkeypatch.setattr(ef, "_SIZE", 2)
    conn = get_connection(d)
    for season in (2031, 2032, 2033):
        ef.league_fits(conn, d, season, "batter")
    conn.close()
    assert len(ef._CACHE) <= 2


def test_concurrent_first_requests_build_the_fit_once(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path)
    calls = count_builds(monkeypatch)
    pid = next(iter(truth))
    out = []

    def go():
        out.append(ask(d, pid)["value"])
    threads = [threading.Thread(target=go) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(calls) == 1 and len(set(out)) == 1


def test_an_in_memory_database_is_never_cached(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path)
    src = get_connection(d)
    import sqlite3
    mem = sqlite3.connect(":memory:")
    src.backup(mem)
    src.close()
    mem.row_factory = sqlite3.Row
    calls = count_builds(monkeypatch)
    ef.league_fits(mem, d, 2034, "batter")
    ef.league_fits(mem, d, 2034, "batter")
    assert len(calls) == 2 and not ef._CACHE
