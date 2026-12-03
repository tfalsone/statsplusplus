"""Development-rate measurement on a small synthetic league (in-memory SQLite)."""
from __future__ import annotations

import json
import sqlite3

import pytest

from statsplusplus.data import development_rates as dr
from statsplusplus.models.development import MeasureSpec

FIT = [0.2, 0.002, 0.002, 0.002, 0.002]      # wOBA = .2 + .002 * (cntct + gap + pow + eye), 20-80 grades
DATES = ["2030-03-01", "2030-09-01", "2031-03-05", "2031-09-02"]


def _league() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE players (player_id INTEGER, role INTEGER, date_of_birth TEXT);
        CREATE TABLE ratings_history (player_id INTEGER, snapshot_date TEXT,
            cntct INTEGER, gap INTEGER, pow INTEGER, eye INTEGER,
            pot_cntct INTEGER, pot_gap INTEGER, pot_pow INTEGER, pot_eye INTEGER,
            stf INTEGER, mov INTEGER, ctrl INTEGER, pot_stf INTEGER, pot_mov INTEGER, pot_ctrl INTEGER);
        CREATE TABLE mlb_batting_stats (player_id INTEGER, year INTEGER, pa INTEGER, split_id INTEGER);
        CREATE TABLE mlb_pitching_stats (player_id INTEGER, year INTEGER, ip REAL, split_id INTEGER);
    """)
    return c


def _hitter(c: sqlite3.Connection, pid: int, dob: str, cur: dict[str, int], pot: dict[str, int] | None = None,
            dates: list[str] = DATES) -> None:
    """``cur`` maps date -> current grade of all four tools; potential defaults to 70."""
    c.execute("INSERT OR IGNORE INTO players VALUES (?, 5, ?)", (pid, dob))
    for d in dates:
        v = cur[d]
        p = (pot or {}).get(d, 70)
        c.execute("INSERT INTO ratings_history (player_id, snapshot_date, cntct, gap, pow, eye, pot_cntct, pot_gap,"
                  " pot_pow, pot_eye) VALUES (?,?,?,?,?,?,?,?,?,?)", (pid, d, v, v, v, v, p, p, p, p))


def _regulars(c: sqlite3.Connection, n: int, drop_at: str | None, drop: int = 0) -> None:
    """``n`` established 400-PA hitters (2029 season), grade 60, optionally dropping at ``drop_at``."""
    for i in range(n):
        pid = 9000 + i
        cur = {d: 60 - (drop if drop_at and d >= drop_at else 0) for d in DATES}
        _hitter(c, pid, "2000-01-01", cur, {d: cur[d] for d in DATES})
        c.execute("INSERT INTO mlb_batting_stats VALUES (?, 2029, 500, 1)", (pid,))


def test_annual_cycles_use_the_first_snapshot_on_or_after_one_year() -> None:
    dates = ["2030-03-01", "2030-09-01", "2031-03-05", "2031-09-02", "2032-03-04"]
    # 2031-03-05 -> 2032-03-05 would need a snapshot on or after 2032-03-05: none, so no cycle
    assert dr.annual_cycles(dates) == [("2030-03-01", "2031-03-05"), ("2030-09-01", "2031-09-02")]


def test_annual_cycles_drop_cycles_longer_than_a_season_and_handle_leap_day() -> None:
    assert dr.annual_cycles(["2030-03-01", "2032-03-01"]) == []
    assert dr.annual_cycles(["2028-02-29", "2029-03-01"]) == [("2028-02-29", "2029-03-01")]


def test_growth_share_and_age_from_birth_date() -> None:
    c = _league()
    # age 20 on 2030-03-01; current 40 -> 45 over the cycle, potential fixed at 70: gap 30 grades
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 42, "2031-03-05": 45, "2031-09-02": 47})
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=MeasureSpec(
        frame=False, noise=False, trim_top=0.0, min_n=1), cycles=[("2030-03-01", "2031-03-05")], n_boot=0)
    assert t is not None and list(t.ages) == [20]
    gap = 4 * 0.002 * 30
    years = (365 + 4) / 365.25
    assert t.ages[20].growth == pytest.approx(4 * 0.002 * 5 / gap / years)
    assert t.ages[20].revision == pytest.approx(0.0)


def test_released_player_is_stalled_not_dropped() -> None:
    c = _league()
    _hitter(c, 2, "2009-06-01", {d: 60 for d in DATES}, {d: 60 for d in DATES})     # keeps every snapshot date alive
    # present at the start and mid snapshots, gone by the end of the cycle
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 44}, dates=DATES[:2])
    spec = MeasureSpec(frame=False, noise=False, trim_top=0.0, min_n=1)
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=spec, cycles=[("2030-03-01", "2031-03-05")], n_boot=0)
    assert t is not None
    a = t.ages[20]
    assert a.n_released == 1 and a.n_obs == 1
    gap, years = 4 * 0.002 * 30, (365 + 4) / 365.25
    assert a.growth == pytest.approx(4 * 0.002 * 4 / gap / years)       # grew to his last snapshot, then stalled
    legacy = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, cycles=[("2030-03-01", "2031-03-05")],
                             spec=MeasureSpec(frame=False, noise=False, trim_top=0.0, min_n=1, keep_released=False),
                             n_boot=0)
    assert legacy is None or not legacy.ages


def test_released_before_any_later_snapshot_counts_zero_change() -> None:
    c = _league()
    _hitter(c, 2, "2009-06-01", {d: 60 for d in DATES}, {d: 60 for d in DATES})
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40}, dates=DATES[:1])
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, cycles=[("2030-03-01", "2031-03-05")],
                        spec=MeasureSpec(frame=False, noise=False, trim_top=0.0, min_n=1), n_boot=0)
    assert t is not None and t.ages[20].growth == 0.0 and t.ages[20].n_released == 1


def test_frame_removes_a_league_wide_shift_of_the_regulars() -> None:
    c = _league()
    _regulars(c, dr.REGULAR_MIN_COUNT + 5, drop_at="2031-03-05", drop=5)    # everyone established loses 5 grades
    # prospect loses 5 grades in current and potential over the same pair: pure re-grade, no development
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 40, "2031-03-05": 35, "2031-09-02": 35},
            {"2030-03-01": 70, "2030-09-01": 70, "2031-03-05": 65, "2031-09-02": 65})
    spec = dict(noise=False, trim_top=0.0, min_n=1)
    raw = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=MeasureSpec(frame=False, **spec),
                          cycles=[("2030-03-01", "2031-03-05")], n_boot=0)
    framed = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=MeasureSpec(frame=True, **spec),
                             cycles=[("2030-03-01", "2031-03-05")], n_boot=0)
    assert raw is not None and framed is not None
    assert raw.ages[20].growth < 0 and raw.ages[20].revision < 0
    assert framed.ages[20].growth == pytest.approx(0.0, abs=1e-9)
    assert framed.ages[20].revision == pytest.approx(0.0, abs=1e-9)
    assert framed.cycles[0].n_regulars == dr.REGULAR_MIN_COUNT + 5
    assert framed.cycles[0].frame_current == pytest.approx(-4 * 0.002 * 5)


def test_too_few_regulars_means_no_frame() -> None:
    c = _league()
    _regulars(c, 10, drop_at="2031-03-05", drop=5)
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 40, "2031-03-05": 35, "2031-09-02": 35})
    h = dr._History(c, dr.HITTER, "20-80", FIT)
    assert h.frame("2030-03-01", "2031-03-05") == (0.0, 0.0, 0)


def test_established_hitters_are_not_prospects() -> None:
    c = _league()
    _hitter(c, 1, "2009-06-01", {d: 40 for d in DATES})
    c.execute("INSERT INTO mlb_batting_stats VALUES (1, 2029, 300, 1)")
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=MeasureSpec(min_n=1, noise=False, frame=False),
                        cycles=[("2030-03-01", "2031-03-05")], n_boot=0)
    assert t is not None and not t.ages


def test_regrade_pair_detected_from_median_shift() -> None:
    c = _league()
    for i in range(30):
        _hitter(c, i + 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 40, "2031-03-05": 38, "2031-09-02": 38})
    h = dr._History(c, dr.HITTER, "20-80", FIT)
    assert h.regrade_pairs() == [("2030-09-01", "2031-03-05")]


def test_noise_uses_only_short_flat_pairs() -> None:
    c = _league()
    dates = ["2030-03-01", "2030-04-01", "2030-09-01", "2030-10-01"]      # 31 d, 153 d, 30 d
    for i in range(150):
        # grows only in the long pair; nudges up 1 grade on the short pairs
        cur = {"2030-03-01": 40, "2030-04-01": 40, "2030-09-01": 50, "2030-10-01": 50}
        if i % 2:
            cur["2030-04-01"] = 41
        _hitter(c, i + 1, "2009-06-01", cur, {d: 70 for d in dates}, dates=dates)
    h = dr._History(c, dr.HITTER, "20-80", FIT)
    m = h.noise_model(MeasureSpec(), [])
    # 03-01 -> 04-01 grows too fast to be "zero development"; 04-01 -> 09-01 is 153 days (too long)
    assert m.pairs == ("2030-09-01 -> 2030-10-01",)


def test_measure_league_serializes_and_pitchers_use_stuff_movement_control() -> None:
    c = _league()
    for i in range(30):
        pid = 500 + i
        c.execute("INSERT INTO players VALUES (?, 11, '2009-06-01')", (pid,))
        for d, v in zip(DATES, (40, 42, 44, 46)):
            c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, d, v, v, v, 60, 60, 60))
    r = dr.measure_league(c, scale="20-80", woba_fit=None, game_date="2031-09-02", n_boot=5)
    assert r.hitters is None and r.pitchers is not None and r.rates_version == dr.RATES_VERSION
    a = r.pitchers.ages[20]
    assert a.growth == pytest.approx(0.21, abs=0.03)      # 4 grades of a 20-grade gap per cycle
    data = json.loads(json.dumps(dr.to_json(r)))
    assert data["rates_version"] == dr.RATES_VERSION and "20" in data["pitchers"]["ages"]
    assert data["pitchers"]["closure"] and data["pitchers"]["n_boot"] == 5
