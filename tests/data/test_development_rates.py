"""Development-rate measurement on a small synthetic league (in-memory SQLite)."""
from __future__ import annotations

import json
import sqlite3

import pytest

from statsplusplus.data import development_rates as dr
from statsplusplus.models.development import MeasureSpec

FIT = [0.2, 0.002, 0.002, 0.002, 0.002]      # wOBA = .2 + .002 * (cntct + gap + pow + eye), 20-80 grades
DATES = ["2030-03-01", "2030-09-01", "2031-03-05", "2031-09-02"]
CYCLE = ("2030-03-01", "2031-03-05")
YEARS = (365 + 4) / 365.25
PLAIN = dict(noise=False, trim_top=0.0, min_n=1)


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


def _fillers(c: sqlite3.Connection, n: int = 30, drop_at: str | None = None, drop: int = 0,
             dates: list[str] = DATES) -> None:
    """``n`` established-looking hitters (no gap) that keep the league median still, or drop ``drop`` grades
    from ``drop_at`` on (a league-wide rescale)."""
    for i in range(n):
        cur = {d: 60 - (drop if drop_at and d >= drop_at else 0) for d in dates}
        _hitter(c, 7000 + i, "1995-01-01", cur, dict(cur), dates)


def _regulars(c: sqlite3.Connection, n: int, dob: str, drop_at: str | None = None, drop: int = 0) -> None:
    """``n`` 400-PA hitters (2029 season) born ``dob`` whose ratings drop ``drop`` grades from ``drop_at`` on."""
    for i in range(n):
        pid = 9000 + i
        cur = {d: 60 - (drop if drop_at and d >= drop_at else 0) for d in DATES}
        _hitter(c, pid, dob, cur, dict(cur))
        c.execute("INSERT INTO mlb_batting_stats VALUES (?, 2029, 500, 1)", (pid,))


def _spec(**kw: object) -> MeasureSpec:
    return MeasureSpec(**{**PLAIN, **kw})    # type: ignore[arg-type]


def test_annual_cycles_use_the_first_snapshot_on_or_after_one_year() -> None:
    dates = ["2030-03-01", "2030-09-01", "2031-03-05", "2031-09-02", "2032-03-04"]
    # 2031-03-05 -> 2032-03-05 would need a snapshot on or after 2032-03-05: none, so no cycle
    assert dr.annual_cycles(dates) == [("2030-03-01", "2031-03-05"), ("2030-09-01", "2031-09-02")]


def test_annual_cycles_drop_cycles_longer_than_a_season_and_handle_leap_day() -> None:
    assert dr.annual_cycles(["2030-03-01", "2032-03-01"]) == []
    assert dr.annual_cycles(["2028-02-29", "2029-03-01"]) == [("2028-02-29", "2029-03-01")]


def test_growth_share_and_age_from_birth_date() -> None:
    c = _league()
    _fillers(c)
    # age 20 on 2030-03-01; current 40 -> 45 over the cycle, potential fixed at 70: gap 30 grades
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 42, "2031-03-05": 45, "2031-09-02": 47})
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=[CYCLE], n_boot=0)
    assert t is not None and list(t.ages) == [20] and not t.switches
    assert t.ages[20].growth == pytest.approx(5 / 30 / YEARS)
    assert t.ages[20].revision == pytest.approx(0.0)


def test_released_player_is_stalled_not_dropped() -> None:
    c = _league()
    _fillers(c)
    # present at the start and mid snapshots, gone by the end of the cycle
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 44}, dates=DATES[:2])
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=[CYCLE], n_boot=0)
    assert t is not None
    a = t.ages[20]
    assert a.n_released == 1 and a.n_obs == 1
    assert a.growth == pytest.approx(4 / 30 / YEARS)       # grew to his last snapshot, then stalled
    dropped = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, cycles=[CYCLE],
                              spec=_spec(keep_released=False), n_boot=0)
    assert dropped is not None and not dropped.ages


def test_released_before_any_later_snapshot_counts_zero_change() -> None:
    c = _league()
    _fillers(c)
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40}, dates=DATES[:1])
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, cycles=[CYCLE], spec=_spec(), n_boot=0)
    assert t is not None and t.ages[20].growth == 0.0 and t.ages[20].n_released == 1


def _switch_league() -> sqlite3.Connection:
    """Everyone's ratings drop 5 grades (current and potential) between 2030-09-01 and 2031-03-05."""
    c = _league()
    _fillers(c, drop_at="2031-03-05", drop=5)
    # grows 4 grades before the switch, drops 5 / 5 with the league, grows 3 after
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 44, "2031-03-05": 39, "2031-09-02": 42},
            {"2030-03-01": 70, "2030-09-01": 70, "2031-03-05": 65, "2031-09-02": 65})
    return c


def test_engine_switch_pair_is_detected_and_neutralized() -> None:
    c = _switch_league()
    h = dr._History(c, dr.HITTER, "20-80", FIT)
    assert [(s.start, s.end) for s in h.switches] == [("2030-09-01", "2031-03-05")]
    assert h.switches[0].shifts["hitting_current"] == pytest.approx(-5.0)
    assert h.switches[0].unit_current == pytest.approx(-4 * 0.002 * 5)
    cycle = ("2030-03-01", "2031-03-05")
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=[cycle], n_boot=0)
    assert t is not None and t.cycles[0].contains_switch
    # +4 grades before the switch (gap 30), nothing across it
    assert t.ages[20].growth == pytest.approx(4 / 30 / _yrs(cycle))
    assert t.ages[20].revision == pytest.approx(0.0)
    raw = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(neutralize=False),
                          cycles=[cycle], n_boot=0)
    assert raw is not None and raw.ages[20].growth == pytest.approx(-1 / 30 / _yrs(cycle))
    assert raw.ages[20].revision < 0


def _yrs(cycle: tuple[str, str]) -> float:
    return dr._years(*cycle)


def test_cycle_chains_through_the_pairs_after_a_switch_against_their_own_gap() -> None:
    c = _switch_league()
    cycle = ("2030-09-01", "2031-09-02")           # starts with the switch pair, then +3 grades
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=[cycle], n_boot=0)
    assert t is not None
    # after the switch the gap is 65 - 39 = 26 grades; +3 grades is 3/26 of it, relative to that pair's own gap
    assert t.ages[21].growth == pytest.approx(3 / 26 / _yrs(cycle))   # age 21 on 2030-09-01


def test_cycles_with_a_switch_can_be_excluded() -> None:
    c = _switch_league()
    kw = dict(scale="20-80", woba_fit=FIT, spec=_spec(), cycles=[("2030-03-01", "2031-03-05")], n_boot=0)
    assert dr.measure_type(c, dr.HITTER, exclude_switch_cycles=True, **kw) is None    # type: ignore[arg-type]


def test_stuff_only_switch_is_caught_per_rating_group() -> None:
    c = _league()
    for i in range(30):
        pid = 500 + i
        c.execute("INSERT INTO players VALUES (?, 11, '2009-06-01')", (pid,))
        for d in DATES:
            stuff = 50 - (1 if d >= "2031-03-05" else 0)       # stuff -1 for everyone: mean of 3 moves only .33
            c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, d, stuff, 50, 50, stuff, 50, 50))
    h = dr._History(c, dr.PITCHER, "20-80", None)
    assert [(s.start, s.end) for s in h.switches] == [("2030-09-01", "2031-03-05")]
    assert h.switches[0].shifts["stuff_current"] == -1.0 and h.switches[0].shifts["movement_current"] == 0.0
    assert abs(h.switches[0].unit_current) < dr.REGRADE_MEDIAN_SHIFT     # the mean alone would have missed it


def test_no_switch_when_only_some_players_move() -> None:
    c = _league()
    _fillers(c)
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 50, "2031-03-05": 55, "2031-09-02": 60})
    assert dr._History(c, dr.HITTER, "20-80", FIT).switches == []


def test_peak_age_frame_is_a_diagnostic_and_applies_only_when_asked() -> None:
    c = _league()
    _fillers(c, 100)
    _regulars(c, dr.REGULAR_MIN_COUNT + 5, "2002-06-01", drop_at="2031-03-05", drop=1)   # age 27, small drift
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 42, "2031-03-05": 45, "2031-09-02": 47})
    h = dr._History(c, dr.HITTER, "20-80", FIT)
    assert h.switches == []
    assert h.frame(*CYCLE, 27, 28) == pytest.approx((-4 * 0.002, -4 * 0.002, dr.REGULAR_MIN_COUNT + 5))
    assert h.frame(*CYCLE, 33, 40) == (0.0, 0.0, 0)
    off = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=[CYCLE], n_boot=0)
    on = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, cycles=[CYCLE], n_boot=0,
                         spec=_spec(frame=True, frame_min_age=27, frame_max_age=28))
    assert off is not None and on is not None
    assert off.ages[20].growth == pytest.approx(5 / 30 / YEARS)
    assert on.ages[20].growth == pytest.approx((5 + 1) / 30 / YEARS)
    assert off.cycles[0].n_peak_regulars == dr.REGULAR_MIN_COUNT + 5
    assert off.cycles[0].peak_frame_current == pytest.approx(-4 * 0.002)


def test_too_few_regulars_means_no_frame() -> None:
    c = _league()
    _regulars(c, 10, "2002-06-01", drop_at="2031-03-05", drop=5)
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 40, "2031-03-05": 35, "2031-09-02": 35})
    h = dr._History(c, dr.HITTER, "20-80", FIT)
    assert h.frame("2030-03-01", "2031-03-05") == (0.0, 0.0, 0)


def test_established_hitters_are_not_prospects() -> None:
    c = _league()
    _fillers(c)
    _hitter(c, 1, "2009-06-01", {d: 40 for d in DATES})
    c.execute("INSERT INTO mlb_batting_stats VALUES (1, 2029, 300, 1)")
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=[CYCLE], n_boot=0)
    assert t is not None and not t.ages


def test_noise_uses_only_short_flat_pairs() -> None:
    c = _league()
    dates = ["2030-03-01", "2030-04-01", "2030-09-01", "2030-10-01"]      # 31 d, 153 d, 30 d
    for i in range(150):
        grower = i % 5 < 2                                                   # 40% move, so the median stays 0
        cur = {"2030-03-01": 40, "2030-04-01": 41 if grower else 40,
               "2030-09-01": 50 if grower else 40, "2030-10-01": 50 if grower else 40}
        _hitter(c, i + 1, "2009-06-01", cur, {d: 70 for d in dates}, dates=dates)
    h = dr._History(c, dr.HITTER, "20-80", FIT)
    assert h.switches == []
    m = h.noise_model(MeasureSpec())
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
    for i in range(70):                      # static pitchers keep the league median still
        pid = 800 + i
        c.execute("INSERT INTO players VALUES (?, 11, '1995-06-01')", (pid,))
        for d in DATES:
            c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, d, 50, 50, 50, 50, 50, 50))
    r = dr.measure_league(c, scale="20-80", woba_fit=None, game_date="2031-09-02", n_boot=5)
    assert r.hitters is None and r.pitchers is not None and r.rates_version == dr.RATES_VERSION
    assert r.pitchers.ages[20].growth == pytest.approx(0.21, abs=0.03)      # 4 grades of a 20-grade gap per cycle
    data = json.loads(json.dumps(dr.to_json(r)))
    assert data["rates_version"] == dr.RATES_VERSION and "20" in data["pitchers"]["ages"]
    assert data["pitchers"]["closure"] and data["pitchers"]["n_boot"] == 5 and data["pitchers"]["switches"] == []
