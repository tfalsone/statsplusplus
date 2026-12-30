"""tests/test_expected_form.py: the ratings band's numbers (#145): the fit, the spread, the gate, the cache.

Pure parts are checked against values worked out by hand. The fit runs on synthetic leagues whose every stat has an exact
planted truth (``tests/_expected_league.py``), so each expected value is compared with the probability the generator used,
for wOBA, OPS, xWOBA, K%, BB% and (for a pitcher) K-BB%, unconditionally. A hidden per-player talent gives the fit a real
tau, and a game-level effect makes counting every plate appearance as independent too narrow; coverage is counted on rolling
windows of out-of-fold players.
"""

from __future__ import annotations

import math
import sqlite3
import sys
import threading
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "src"))

from statsplusplus.data import expected_form as ef
from statsplusplus.data import plate_appearance_reader as reader
from statsplusplus.data.db import get_connection

from _expected_league import SEASON, _start, make_league, make_rich_league, truth_of


# --- pure maths worked out by hand ------------------------------------------------------------------------------------

def test_wls_recovers_an_exact_line_and_weights_pull_toward_heavy_points():
    beta = ef.wls([[0.0], [1.0], [2.0], [3.0]], [2.0, 5.0, 8.0, 11.0], [1.0, 2.0, 3.0, 4.0])
    assert beta == pytest.approx([2.0, 3.0])
    beta = ef.wls([[0.0], [1.0], [2.0]], [0.0, 1.0, 5.0], [1.0, 1.0, 100.0])        # the heavy point at x=2 is nearly on the line
    assert beta[0] + 2 * beta[1] == pytest.approx(5.0, abs=0.1)


TOT = [10, 8, 3, 5, 2, 1, 0, 1, 3.0, 3.3, 0, 0]       # pa, ab, h, tb, k, bb, hbp, sf, wnum, xnum, hr, outs


def test_season_values_by_hand():
    assert ef.season_value("woba", TOT) == pytest.approx(3.0 / (8 + 1 + 0 + 1))          # .300 over AB + BB + HBP + SF
    assert ef.season_value("xwoba", TOT) == pytest.approx(0.33)
    assert ef.season_value("k", TOT) == pytest.approx(0.2)
    assert ef.season_value("bb", TOT) == pytest.approx(0.1)
    assert ef.season_value("kbb", TOT) == pytest.approx(0.1)
    assert ef.season_value("ops", TOT) == pytest.approx((3 + 1 + 0) / 10 + 5 / 8)         # .400 + .625
    assert ef.unit_size("woba", TOT) == 10 and ef.unit_size("k", TOT) == 10
    assert ef.season_value("k", [0] * ef._NV) is None and ef.season_value("ops", [0] * ef._NV) is None


def cluster(pa, k=0, ab=None, h=0, tb=0):
    v = [0.0] * ef._NV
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
    assert ef.sampling_variance("woba", [cluster(0)], [0.0] * ef._NV) is None


# --- the fit's weights and spread are smooth, not each player's own noisy variance (F4, F5) -----------------------------

def test_a_player_with_no_events_does_not_get_a_weight_that_drags_the_line():
    xs = [[20.0 + 0.6 * i] for i in range(100)]
    obs = [0.30 - 0.002 * (x[0] - 20) + (0.0015 if i % 2 else -0.0015) for i, x in enumerate(xs)]
    n = [400.0] * 100
    var = [0.3 * 0.7 / 400] * 100
    clean = ef._fit_map(xs, obs, n, var)
    obs2, var2 = obs[:], var[:]
    obs2[50] += 0.12                                       # one player far off the line ...
    var2[50] = 0.0                                         # ... who also has a sampling variance of exactly zero (no events)
    dirty = ef._fit_map(xs, obs2, n, var2)
    assert clean.beta[1] == pytest.approx(-0.002, rel=0.05)
    assert dirty.beta[1] == pytest.approx(clean.beta[1], rel=0.05)         # his own zero is not read as certainty
    assert dirty.floor > 0


def test_the_variance_line_has_a_floor_so_a_band_cannot_collapse():
    m = ef._Map(beta=(0.0, 1.0), tau2=0.0, va=-1.0, vb=0.0, mean=0.0, floor=0.04)       # a line that would give a negative variance
    assert m.unit_variance(0.3) == 0.04
    assert ef._Map(beta=(0.0,), tau2=0.0, va=0.0, vb=0.0, mean=0.0).unit_variance(0.3) > 0
    xs = [[float(i)] for i in range(80)]
    obs = [0.2 + 0.001 * i for i in range(80)]
    fit = ef._fit_map(xs, obs, [400.0] * 80, [0.0] * 80)           # every player has zero sampling variance
    assert fit.floor == 0.0 and fit.unit_variance(0.25) > 0 and fit.tau2 >= 1e-9


# --- exact planted truth, unconditionally ----------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def rich(tmp_path_factory):
    """Hitters: every rating varies; a hidden talent on strikeouts (SD .02) and home runs (SD .006); a game effect."""
    return make_rich_league(tmp_path_factory.mktemp("rich"), n=160, seed=11, talent_sd=0.02, hr_talent_sd=0.006, game_effect=0.2)


@pytest.fixture(scope="module")
def rich_contact(tmp_path_factory):
    """Hitters whose balls in play carry an exit velocity and launch angle that decide the hit: a contact model passes."""
    return make_rich_league(tmp_path_factory.mktemp("rich_contact"), n=160, seed=5, contact=True)


@pytest.fixture(scope="module")
def rich_pitchers(tmp_path_factory):
    return make_rich_league(tmp_path_factory.mktemp("rich_pitchers"), n=160, seed=21, side="pitcher", talent_sd=0.02, game_effect=0.2, lines=True)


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
        return ef.expectation(conn, d, pid, side, stat, window, SEASON)
    finally:
        conn.close()


def mean_abs_error(d, info, stat, key, mult, side="batter", sample=60):
    errs = []
    for pid in list(info)[:sample]:
        r = ask(d, pid, stat, side=side)
        assert r["shown"] is True and r["reason"] is None, (stat, pid, r)
        errs.append(abs(r["value"] - mult * truth_of(info[pid][1])[key]))
    return sum(errs) / len(errs), max(errs)


def test_strikeout_share_is_in_points_and_within_a_point_of_what_his_ratings_plant(rich):
    d, info = rich
    mean, worst = mean_abs_error(d, info, "k_pct", "k", 100.0)
    assert mean < 0.9 and worst < 3.0                      # percentage points
    r = ask(d, next(iter(info)))
    assert 5 < r["value"] < 40 and r["low"] < r["value"] < r["high"]


def test_walk_share_is_in_points_and_close_to_the_planted_chance(rich):
    d, info = rich
    mean, worst = mean_abs_error(d, info, "bb_pct", "bb", 100.0)
    assert mean < 0.9 and worst < 2.5                       # a walk share that also depends on the strikeout chance; the map reads eye alone


def test_woba_is_a_fraction_and_close_to_the_planted_value(rich):
    d, info = rich
    mean, worst = mean_abs_error(d, info, "woba", "woba", 1.0)
    assert mean < 0.008 and worst < 0.03
    r = ask(d, next(iter(info)), "woba")
    assert 0.2 < r["value"] < 0.5 and 0.0 < r["low"] < r["value"] < r["high"] < 1.0


def test_ops_is_a_plain_number_and_close_to_the_planted_value(rich):
    d, info = rich
    mean, worst = mean_abs_error(d, info, "ops", "ops", 1.0)
    assert mean < 0.02 and worst < 0.07
    assert 0.5 < ask(d, next(iter(info)), "ops")["value"] < 1.2


def test_a_pitchers_strikeouts_walks_and_their_difference_follow_the_planted_chances(rich_pitchers):
    d, info = rich_pitchers
    for stat, key, bound in (("k_pct", "k", 0.9), ("bb_pct", "bb", 0.8), ("k_minus_bb", "kbb", 1.2)):
        mean, worst = mean_abs_error(d, info, stat, key, 100.0, side="pitcher")
        assert mean < bound and worst < 4.0, (stat, mean, worst)


def test_xwoba_has_a_band_when_the_league_has_a_contact_model_and_follows_power(rich_contact):
    d, info = rich_contact
    vals, power = [], []
    for pid in list(info)[:80]:
        r = ask(d, pid, "xwoba")
        assert r["shown"] is True, r
        vals.append(r["value"])
        power.append(info[pid][0]["pow"])
    assert all(0.05 < v < 0.7 for v in vals)               # a fraction (not points)
    mv, mp = sum(vals) / len(vals), sum(power) / len(power)
    corr = sum((a - mv) * (b - mp) for a, b in zip(vals, power)) / math.sqrt(
        sum((a - mv) ** 2 for a in vals) * sum((b - mp) ** 2 for b in power))
    assert corr > 0.7


def test_a_real_tau_comes_from_what_the_ratings_leave_unexplained(rich):
    d, info = rich
    conn = get_connection(d)
    fit = ef.league_fits(conn, d, SEASON, "batter").fits["k_pct"]
    conn.close()
    tau = math.sqrt(fit.full.tau2)
    assert 0.012 < tau < 0.03                              # the hidden talent's SD is .02
    half = {w: (lambda r: (r["high"] - r["low"]) / 200)(ask(d, next(iter(info)), window=w)) for w in (50, 100, 200)}
    assert half[200] > tau * 0.9                           # a long window cannot be narrower than the talent spread
    assert half[50] > half[100] > half[200]
    assert 1.15 < half[100] / half[200] < 1.45


_CLUSTERS: dict = {}


def rolling_values(d, pid, stat, games, side="batter"):
    """The stat over every run of ``games`` consecutive games (4 plate appearances each) of a player."""
    key = (str(d), side)
    if key not in _CLUSTERS:                                # one scan of the season per league and side, not one per player
        conn = get_connection(d)
        _CLUSTERS[key] = ef._read_clusters(conn, SEASON, side, reader.load_league_woba(d), None)
        conn.close()
    clusters = _CLUSTERS[key][pid]                          # oldest game first: rows were stored in order
    out = []
    for lo in range(0, len(clusters) - games + 1):
        tot = [sum(c[i] for c in clusters[lo:lo + games]) for i in range(ef._NV)]
        v = ef.season_value(stat, tot)
        if v is not None:
            out.append(v)
    return out


@pytest.mark.parametrize("league,side,panel,internal,mult", [
    ("rich", "batter", "k_pct", "k", 100.0), ("rich", "batter", "woba", "woba", 1.0), ("rich", "batter", "ops", "ops", 1.0),
    ("rich", "batter", "bb_pct", "bb", 100.0), ("rich_pitchers", "pitcher", "k_pct", "k", 100.0),
    ("rich_pitchers", "pitcher", "k_minus_bb", "kbb", 100.0)])
def test_about_two_in_three_held_out_rolling_values_land_inside_the_band(request, league, side, panel, internal, mult):
    d, info = request.getfixturevalue(league)
    inside = total = 0
    for pid in info:
        r = ask(d, pid, panel, 100, side)
        assert r["shown"] is True
        for v in rolling_values(d, pid, internal, 25, side):         # 25 games of 4 plate appearances: the 100 window
            total += 1
            inside += r["low"] <= v * mult <= r["high"]
    assert 0.6 <= inside / total <= 0.76, (panel, inside / total)


def test_counting_every_plate_appearance_as_independent_would_cover_less(rich):
    d, info = rich
    conn = get_connection(d)
    fit = ef.league_fits(conn, d, SEASON, "batter").fits["k_pct"]
    conn.close()
    inside = naive = total = 0
    for pid in info:
        r = ask(d, pid)
        e = r["value"]
        tau = math.sqrt(fit.map_for(pid).tau2) * 100
        naive_half = math.sqrt(e * (100 - e) / 100 + tau ** 2)           # binomial at his expected rate over 100 PA, in points
        for v in rolling_values(d, pid, "k", 25):
            total += 1
            inside += r["low"] <= 100 * v <= r["high"]
            naive += abs(100 * v - e) <= naive_half
    assert naive / total < inside / total - 0.03, (naive / total, inside / total)


# --- reasons, the gate, ratings that are missing (the small league) ----------------------------------------------------

def test_the_band_is_the_value_plus_and_minus_one_spread_in_the_panels_units(tmp_path):
    d, truth = make_league(tmp_path)
    pid = next(iter(truth))
    r = ask(d, pid)
    assert r["low"] < r["value"] < r["high"]
    assert r["value"] - r["low"] == pytest.approx(r["high"] - r["value"])             # symmetric away from the floor at zero
    assert r["value"] < 40                                  # a share in points, not a fraction


def test_a_window_under_50_and_a_stat_without_a_band_say_why_and_draw_nothing(tmp_path):
    d, truth = make_league(tmp_path)
    pid = next(iter(truth))
    assert ask(d, pid, window=25) == {"shown": False, "reason": "short_window", "value": None, "low": None, "high": None, "weak": False}
    assert ask(d, pid, stat="made_up")["reason"] == "not_offered"
    assert ask(d, pid, stat="ops", side="pitcher")["reason"] == "not_offered"        # a pitcher has no OPS band; his wOBA against, xwOBA and FIP have


def test_ratings_that_explain_nothing_still_get_a_band_flagged_weak(tmp_path):
    d, truth = make_league(tmp_path, related=False)
    r = ask(d, next(iter(truth)))
    assert r["shown"] is True and r["weak"] is True and r["low"] < r["value"] < r["high"]      # as honest as any: its width includes the leftover spread
    conn = get_connection(d)
    fit = ef.league_fits(conn, d, SEASON, "batter").fits["k_pct"]
    conn.close()
    assert fit.r2 < ef.WEAK_R2 and fit.usable                      # the coverage gate passes: the band is not worse for a weak stat
    assert all(ef.COVERAGE_LOW <= share <= ef.COVERAGE_HIGH for _, share, _, _ in fit.judged)


def test_ratings_that_explain_the_stat_are_not_weak_and_hold_their_coverage(tmp_path):
    d, _ = make_league(tmp_path)
    conn = get_connection(d)
    fit = ef.league_fits(conn, d, SEASON, "batter").fits["k_pct"]
    conn.close()
    assert fit.usable and not fit.weak and fit.r2 > 0.75
    assert len(fit.members) == 120
    assert ask(d, 100)["weak"] is False


def test_the_weak_line_follows_the_out_of_fold_r_squared_and_nothing_else(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path)
    monkeypatch.setattr(ef, "WEAK_R2", 0.999)
    assert ask(d, next(iter(truth)))["weak"] is True               # shown, flagged: no longer hidden by a floor on R-squared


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


def test_woba_needs_the_leagues_weights_and_xwoba_its_contact_model_but_ops_does_not(tmp_path):
    d, info = make_rich_league(tmp_path / "nw", n=100, weights=False)
    pid = next(iter(info))
    assert ask(d, pid, stat="woba")["reason"] == "no_weights"
    assert ask(d, pid, stat="xwoba")["reason"] == "no_weights"
    ops = ask(d, pid, stat="ops")
    assert ops["shown"] is True and 0.5 < ops["value"] < 1.2                    # OPS needs no weights and has real signal here
    d2, info2 = make_rich_league(tmp_path / "w", n=100)
    assert ask(d2, next(iter(info2)), stat="xwoba")["reason"] == "no_contact_model"       # no batted balls in this league


# --- clamps ---------------------------------------------------------------------------------------------------------------

def test_a_rate_is_never_under_zero_but_a_difference_can_be(tmp_path, monkeypatch):
    d, truth = make_league(tmp_path, side="pitcher")
    pid = next(iter(truth))
    monkeypatch.setattr(ef, "expected_range", lambda *a: (-0.01, 0.03))
    k = ask(d, pid, "k_pct", side="pitcher")
    assert k["value"] == 0.0 and k["low"] == 0.0 and k["high"] == pytest.approx(2.0)          # a rate: cut at zero
    kbb = ask(d, pid, "k_minus_bb", side="pitcher")
    assert kbb["value"] == pytest.approx(-1.0) and kbb["low"] == pytest.approx(-4.0) and kbb["high"] == pytest.approx(2.0)


# --- cache: per-key single flight, failures remembered, signature, warm-up -----------------------------------------------

def count_builds(monkeypatch):
    calls = []
    real = ef.build

    def counting(*a, **k):
        calls.append(a[2:])
        return real(*a, **k)
    monkeypatch.setattr(ef, "build", counting)
    return calls


@pytest.fixture
def small(tmp_path):
    return make_league(tmp_path, n=80)


def test_a_second_request_inside_the_ttl_does_not_rebuild_and_a_changed_league_rebuilds_after_it(small, monkeypatch):
    d, truth = small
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


def test_new_ratings_a_new_scale_or_new_weights_rebuild_the_fit_after_the_ttl(small, monkeypatch):
    d, truth = small
    calls = count_builds(monkeypatch)
    clock = [1000.0]
    monkeypatch.setattr(reader, "_now", lambda: clock[0])
    pid = next(iter(truth))
    ask(d, pid)

    def later():
        clock[0] += reader.CONTACT_TTL + 1
        ask(d, pid)
    conn = get_connection(d)
    conn.execute("UPDATE ratings SET ks = ks + 1 WHERE player_id = ?", (pid,))
    conn.commit()
    conn.close()
    later()
    assert len(calls) == 2                                  # ratings
    later()
    assert len(calls) == 2                                  # nothing changed
    settings = d / "config" / "league_settings.json"
    settings.write_text(settings.read_text().replace("20-80", "1-100"))
    later()
    assert len(calls) == 3                                  # the ratings scale
    weights = d / "config" / "tool_weights.json"
    weights.write_text(weights.read_text().replace("0.9", "0.95"))
    later()
    assert len(calls) == 4                                  # the wOBA weights


def test_the_cache_is_bounded(small, monkeypatch):
    d, truth = small
    monkeypatch.setattr(ef, "_SIZE", 2)
    conn = get_connection(d)
    for season in (2031, 2032, 2033):
        ef.league_fits(conn, d, season, "batter")
    conn.close()
    assert len(ef._CACHE) <= 2


def test_concurrent_first_requests_build_the_fit_once(small, monkeypatch):
    d, truth = small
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


def test_one_leagues_build_does_not_hold_up_another(small, monkeypatch):
    d, truth = small
    release, started = threading.Event(), threading.Event()
    real = ef.build

    def slow_for_2031(conn, league_dir, season, side):
        if season == 2031 and side == "batter":
            started.set()
            release.wait(10)
        return real(conn, league_dir, season, side)
    monkeypatch.setattr(ef, "build", slow_for_2031)
    blocked = threading.Thread(target=lambda: ef.league_fits(get_connection(d), d, 2031, "batter"))
    blocked.start()
    assert started.wait(5)
    done = []
    other = threading.Thread(target=lambda: done.append(ef.league_fits(get_connection(d), d, SEASON, "batter")))
    other.start()
    other.join(5)                                           # another season, and the other side, are not stalled by it
    assert done and done[0] is not None
    side = []
    t2 = threading.Thread(target=lambda: side.append(ef.league_fits(get_connection(d), d, 2031, "pitcher")))
    t2.start()
    t2.join(5)
    assert side
    release.set()
    blocked.join(10)


def test_a_request_that_finds_a_build_running_says_building_then_gets_the_band(small, monkeypatch):
    d, truth = small
    pid = next(iter(truth))
    release, started = threading.Event(), threading.Event()
    real = ef.build

    def slow(conn, league_dir, season, side):
        started.set()
        release.wait(10)
        return real(conn, league_dir, season, side)
    monkeypatch.setattr(ef, "build", slow)
    monkeypatch.setattr(ef, "BUILD_WAIT", 0.05)
    leader = threading.Thread(target=lambda: ask(d, pid))
    leader.start()
    assert started.wait(5)
    r = ask(d, pid)                                         # a second request, while the first is building
    assert r == {"shown": False, "reason": "building", "value": None, "low": None, "high": None, "weak": False}
    release.set()
    leader.join(10)
    assert ask(d, pid)["shown"] is True


def test_a_build_that_fails_is_remembered_as_no_fit_not_repeated_on_every_request(small, monkeypatch):
    d, truth = small
    pid = next(iter(truth))
    calls = []

    def boom(*a, **k):
        calls.append(1)
        raise ValueError("singular")
    monkeypatch.setattr(ef, "build", boom)
    clock = [1000.0]
    monkeypatch.setattr(reader, "_now", lambda: clock[0])
    for _ in range(3):
        assert ask(d, pid)["reason"] == "no_fit"
    assert len(calls) == 1
    clock[0] += ef.FAIL_TTL + 1
    ask(d, pid)
    assert len(calls) == 2                                  # tried again once the failure has aged


def test_a_missing_table_is_a_no_fit_and_not_an_exception(small):
    d, truth = small
    conn = get_connection(d)
    conn.execute("DROP TABLE plate_appearances")
    conn.commit()
    conn.close()
    r = ask(d, next(iter(truth)))
    assert r["shown"] is False and r["reason"] == "no_fit"
    assert ask(d, next(iter(truth)))["reason"] == "no_fit"


def test_the_warm_up_builds_both_sides_in_the_background_so_the_first_view_does_not_wait(small, monkeypatch):
    d, truth = small
    calls = count_builds(monkeypatch)
    ef.warm_up(str(d / "league.db"), d).join(30)
    assert len(calls) == 2                                  # batter and pitcher
    ask(d, next(iter(truth)))
    assert len(calls) == 2                                  # the first request found the fit ready


def test_an_in_memory_database_is_never_cached(small, monkeypatch):
    d, truth = small
    src = get_connection(d)
    mem = sqlite3.connect(":memory:")
    src.backup(mem)
    src.close()
    mem.row_factory = sqlite3.Row
    calls = count_builds(monkeypatch)
    ef.league_fits(mem, d, SEASON, "batter")
    ef.league_fits(mem, d, SEASON, "batter")
    assert len(calls) == 2 and not ef._CACHE


# --- pitchers: wOBA against, xwOBA against and FIP get bands too (they were gated off by an R-squared floor) --------------------

def test_a_pitchers_woba_against_has_a_band_close_to_the_planted_value_and_flagged_by_its_own_r_squared(rich_pitchers):
    d, info = rich_pitchers
    mean, worst = mean_abs_error(d, info, "woba", "woba", 1.0, side="pitcher")
    assert mean < 0.012 and worst < 0.04
    conn = get_connection(d)
    fit = ef.league_fits(conn, d, SEASON, "pitcher").fits["woba"]
    conn.close()
    assert fit.usable and ask(d, next(iter(info)), "woba", side="pitcher")["weak"] is (fit.r2 < ef.WEAK_R2)


def test_a_pitchers_fip_is_on_the_earned_run_average_scale_from_the_leagues_own_lines(rich_pitchers):
    d, info = rich_pitchers
    conn = get_connection(d)
    fit = ef.league_fits(conn, d, SEASON, "pitcher").fits["fip"]
    const = ef.pitcher_outs.league_fip_constant(conn, SEASON)
    conn.close()
    scale, constant = fit.affine
    assert scale == 1.0 and constant == pytest.approx(const.constant)
    errs = []
    for pid in list(info)[:60]:
        r = ask(d, pid, "fip", side="pitcher")
        assert r["shown"] is True and r["low"] < r["value"] < r["high"]
        errs.append(abs(r["value"] - (truth_of(info[pid][1])["fip"] + constant)))
    assert sum(errs) / len(errs) < 0.35 and max(errs) < 1.2                                # runs per 9 innings


def test_fip_needs_the_leagues_pitching_lines(tmp_path):
    d, info = make_rich_league(tmp_path, n=100, side="pitcher")                           # no stored pitching lines
    assert ask(d, next(iter(info)), "fip", side="pitcher")["reason"] == "no_fip"
    assert ask(d, next(iter(info)), "k_pct", side="pitcher")["shown"] is True


def test_a_pitchers_xwoba_against_has_a_band_when_the_league_has_a_contact_model(tmp_path):
    d, info = make_rich_league(tmp_path, n=130, side="pitcher", contact=True)
    r = ask(d, next(iter(info)), "xwoba", side="pitcher")
    assert r["shown"] is True and 0.05 < r["value"] < 0.7 and r["low"] < r["value"] < r["high"]


def test_fip_counts_home_runs_walks_and_strikeouts_over_his_innings():
    tot = [10, 8, 3, 5, 2, 1, 0, 1, 3.0, 3.3, 1, 30]                  # 10 batters faced, 1 home run, 1 walk, 2 strikeouts, 30 outs
    assert ef.season_value("fip", tot) == pytest.approx((13 * 1 + 3 * 1 - 2 * 2) / (30 / 3))
    assert ef.unit_size("fip", tot) == pytest.approx(10.0)             # his innings


# --- the coverage gate -----------------------------------------------------------------------------------------------------

def test_the_held_out_coverage_is_counted_by_hand_on_a_tiny_league():
    flat = ef._Map(beta=(0.25,), tau2=0.0, va=0.01, vb=0.0, mean=0.25)
    one_in_four = [[4.0, 4.0, 0, 0, 1.0, 0, 0, 0, 0, 0, 0, 0] for _ in range(20)]      # 20 games of 4 batters faced, one strikeout in each
    all_strikeouts = [[4.0, 4.0, 0, 0, 4.0, 0, 0, 0, 0, 0, 0, 0] for _ in range(20)]
    got = ef._coverage("k", [flat] * 5, {7: ([0.0], one_in_four), 8: ([0.0], all_strikeouts)})
    # a window of 50 holds 13 games (52 batters); a value is taken after every second game: games 14, 16, 18 and 20, four a player.
    # His windows are all .25, the expected value: inside. The other's are all 1.0: outside, the band's half width is sqrt(.01 / 52).
    assert got[0] == (50, 0.5, 8, 2)                                                  # eight values, from two players
    assert got[1] == (100, 0.0, 0, 0) and got[2] == (200, 0.0, 0, 0)                 # 25 games would be needed for 100: neither has them


def test_clusters_come_in_game_order_whatever_order_the_rows_were_stored_in(tmp_path):
    d, conn = _start(tmp_path, "20-80", True)
    conn.execute("INSERT INTO players (player_id, name, age, team_id, level, pos, role) VALUES (5, 'P', 27, 1, '1', 8, 0)")
    for pa_id, day, game, result in ((30, "2034-04-01", 1, 1), (20, "2034-04-02", 2, 2), (10, "2034-04-03", 3, 4)):      # stored newest first
        conn.execute("INSERT INTO plate_appearances (pa_id, year, date, time, game_id, game_type, batter_id, pitcher_id, result, sac) "
                     "VALUES (?, 2034, ?, 1905, ?, 0, 5, 9, ?, 0)", (pa_id, day, game, result))
    conn.commit()
    clusters = ef._read_clusters(conn, SEASON, "batter", None, None)[5]
    conn.close()
    assert [(c[ef._K], c[ef._BB]) for c in clusters] == [(1, 0), (0, 1), (0, 0)]       # the strikeout game, the walk game, the out game


def test_a_band_that_does_not_hold_its_coverage_is_not_shown(tmp_path):
    d, info = make_rich_league(tmp_path, n=120, seed=3, drift=0.12)             # everyone's strikeout chance moves by .24 through the season
    conn = get_connection(d)
    fit = ef.league_fits(conn, d, SEASON, "batter").fits["k_pct"]
    conn.close()
    assert any(share < ef.COVERAGE_LOW for _, share, _, _ in fit.judged) and not fit.usable
    r = ask(d, next(iter(info)))
    assert r["shown"] is False and r["reason"] == "poor_coverage"


def test_the_coverage_gate_is_a_range_not_a_floor(tmp_path, monkeypatch):
    d, info = make_rich_league(tmp_path, n=120, seed=3)
    monkeypatch.setattr(ef, "COVERAGE_HIGH", 0.5)                               # a band that holds MORE than this share fails too
    assert ask(d, next(iter(info)))["reason"] == "poor_coverage"


def test_a_stat_with_too_few_held_out_values_is_not_judged_and_two_judged_windows_are_needed(tmp_path, monkeypatch):
    d, info = make_rich_league(tmp_path, n=100, seed=4)
    monkeypatch.setattr(ef, "MIN_JUDGED_PLAYERS", 10 ** 9)
    assert ask(d, next(iter(info)))["reason"] == "no_fit"                       # nothing could be judged: not stable


def test_no_band_is_hidden_for_being_wide_an_honest_band_stays_under_twice_the_leagues_spread(rich_pitchers):
    # half^2 = v / n + tau^2 and tau^2 is the players' spread less what the ratings explain and less the season's sampling, so a
    # typical band is never as wide as twice the league's own spread of rolling values at the same window: no such rule is kept.
    d, info = rich_pitchers
    assert "too_wide" not in ef.REASONS and not hasattr(ef, "TOO_WIDE")
    conn = get_connection(d)
    fits = ef.league_fits(conn, d, SEASON, "pitcher").fits
    conn.close()
    for key, fit in fits.items():
        m = fit.full
        for w in (50, 100, 200):
            units = w * fit.per_pa
            half = math.sqrt(m.unit_variance(m.mean) / units + m.tau2)
            assert 2 * half < 2 * fit.spread(units), (key, w)
            assert fit.spread(units) > math.sqrt(fit.var_obs)                    # a window spreads more than whole seasons do


def hand_fit(shares, r2=0.6, players=200):
    """A fit whose held-out coverage at 50, 100 and 200 is ``shares``; everything else is a flat, finite map."""
    flat = ef._Map(beta=(0.25,), tau2=0.001, va=0.2, vb=0.0, mean=0.25)
    return ef.StatFit("k", ("ks",), (flat,) * ef.FOLDS, flat, frozenset(), r2, 1.0,
                      coverage=tuple((w, s, 5000, players) for w, s in zip((50, 100, 200), shares)))


@pytest.mark.parametrize("share,ok", [(0.62, True), (0.6199, False), (0.74, True), (0.7401, False), (0.68, True)])
def test_the_gate_accepts_62_to_74_percent_at_every_judged_window_and_nothing_outside(share, ok):
    assert ef.COVERAGE_LOW == 0.62 and ef.COVERAGE_HIGH == 0.74
    assert hand_fit((0.68, share, 0.68)).usable is ok


def test_the_case_that_set_the_range_a_strong_stat_at_64_8_percent_is_shown_and_not_weak():
    fit = hand_fit((0.663, 0.656, 0.648), r2=0.72)      # held-out coverage that a 65-71% gate hid
    assert fit.usable and not fit.weak


def test_a_hand_built_weak_stat_that_holds_its_coverage_is_shown_flagged_weak():
    fit = hand_fit((0.678, 0.680, 0.678), r2=0.34)
    assert fit.usable and fit.weak
    assert not hand_fit((0.678, 0.680, 0.678), r2=0.40).weak                 # the floor itself is not weak


def test_a_window_is_judged_by_its_players_not_its_overlapping_values():
    assert len(hand_fit((0.68, 0.68, 0.68), players=ef.MIN_JUDGED_PLAYERS).judged) == 3
    few = hand_fit((0.68, 0.68, 0.68), players=ef.MIN_JUDGED_PLAYERS - 1)     # thousands of values, from too few players
    assert few.judged == () and not few.stable and not few.usable


def test_the_coverage_of_fip_skips_a_window_with_fewer_outs_than_the_chart_draws_fip_for():
    from statsplusplus import rolling_stats as rs
    flat = ef._Map(beta=(4.0,), tau2=0.0, va=50.0, vb=0.0, mean=4.0)

    def games(outs):                                   # 25 games of 4 batters faced, each with this many outs and one strikeout
        return [[4.0, 4.0, 0, 0, 1.0, 0, 0, 0, 0, 0, 0, float(outs)] for _ in range(25)]
    # a window of 50 holds 13 games: 13 outs when each game has one, 0 when none has any
    enough = ef._coverage("fip", [flat] * 5, {1: ([0.0], games(1))})
    none = ef._coverage("fip", [flat] * 5, {1: ([0.0], games(0))})
    assert 13 >= rs.MIN_FIP_OUTS and enough[0][2] > 0
    assert none[0][2] == 0                             # no outs: no FIP, as on the chart
    short = [[4.0, 4.0, 0, 0, 1.0, 0, 0, 0, 0, 0, 0, 0.5] for _ in range(25)]       # 6.5 outs over 13 games: under the chart's 12
    assert ef._coverage("fip", [flat] * 5, {1: ([0.0], short)})[0][2] == 0


def test_the_fip_core_uses_the_charts_own_weights(monkeypatch):
    from statsplusplus import rolling_stats as rs
    tot = [10, 8, 3, 5, 2, 1, 0, 1, 3.0, 3.3, 1, 30]
    monkeypatch.setattr(rs, "FIP_WEIGHTS", (10, 1, -1))
    assert ef.season_value("fip", tot) == pytest.approx((10 * 1 + 1 * 1 - 1 * 2) / 10)


def test_new_pitching_lines_move_the_pitcher_signature_and_not_the_hitter_one(rich_pitchers):
    d, _ = rich_pitchers
    conn = get_connection(d)
    before_p, before_b = ef._signature(conn, d, SEASON, "pitcher"), ef._signature(conn, d, SEASON, "batter")
    conn.execute("INSERT INTO pitching_stats (player_id, year, team_id, split_id, outs, er, hra, bb, hp, k, bf) "
                 "VALUES (901, ?, 1, 1, 30, 9, 1, 2, 0, 5, 40)", (SEASON,))
    try:
        assert ef._signature(conn, d, SEASON, "pitcher") != before_p
        assert ef._signature(conn, d, SEASON, "batter") == before_b
    finally:
        conn.execute("DELETE FROM pitching_stats WHERE player_id = 901")
        conn.commit()
        conn.close()
