"""Development-rate measurement on a small synthetic league (in-memory SQLite)."""
from __future__ import annotations

import json
import sqlite3

import pytest

from statsplusplus.data import development_rates as dr
from statsplusplus.evaluation.constants import DEVELOPMENT_PRIOR
from statsplusplus.models.development import MeasureSpec, Regime

FIT = [0.2, 0.002, 0.002, 0.002, 0.002]      # wOBA = .2 + .002 * (cntct + gap + pow + eye), 20-80 grades
DATES = ["2030-03-01", "2030-09-01", "2031-03-05", "2031-09-02"]
CYCLE = ("2030-03-01", "2031-03-05")
YEARS = (365 + 4) / 365.25
PLAIN = dict(noise=False, trim_top=0.0, min_n=1, exclude_unobservable=False)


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


SW_DATES = ["2030-03-01", "2030-09-01", "2030-11-15", "2031-03-05", "2031-09-02"]     # switch pair: 75 days


def _switch_league() -> sqlite3.Connection:
    """Everyone's ratings drop 5 grades (current and potential) between 2030-09-01 and 2030-11-15."""
    c = _league()
    _fillers(c, drop_at="2030-11-15", drop=5, dates=SW_DATES)
    # grows 4 grades before the switch, drops 5 / 5 with the league, holds, then grows 3
    _hitter(c, 1, "2009-06-01", dict(zip(SW_DATES, (40, 44, 39, 39, 42))),
            dict(zip(SW_DATES, (70, 70, 65, 65, 65))), SW_DATES)
    return c


def _yrs(cycle: tuple[str, str]) -> float:
    return dr._years(*cycle)


def test_engine_switch_pair_is_detected_and_recorded() -> None:
    c = _switch_league()
    h = dr._History(c, dr.HITTER, "20-80", FIT)
    assert [(s.start, s.end, s.days) for s in h.switches] == [("2030-09-01", "2030-11-15", 75)]
    assert h.switches[0].shifts["hitting_current"] == pytest.approx(-5.0)
    assert h.switches[0].unit_current == pytest.approx(-4 * 0.002 * 5)
    assert h.exclusion_reason("2030-03-01", "2031-03-05") == "contains engine switch 2030-09-01 -> 2030-11-15"


def test_cycle_with_a_switch_is_excluded_with_its_reason() -> None:
    c = _switch_league()
    both = [("2030-03-01", "2031-03-05"), ("2030-11-15", "2031-03-05")]
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(exclude_unobservable=True),
                        cycles=both, n_boot=0)
    assert t.status == "learned" and [(x.start, x.end) for x in t.cycles] == [("2030-11-15", "2031-03-05")]
    assert [(x.start, x.end) for x in t.excluded_cycles] == [("2030-03-01", "2031-03-05")]
    assert t.excluded_cycles[0].reason.startswith("contains engine switch")
    assert [(s.start, s.end) for s in t.switches] == [("2030-09-01", "2030-11-15")]       # still recorded
    # without exclusions the switch pair is just counted as change (the old behaviour of the research method)
    raw = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=both[:1], n_boot=0)
    assert raw.ages[20].growth == pytest.approx(-1 / 30 / _yrs(both[0]))


def test_league_with_no_usable_cycle_has_no_learned_rates() -> None:
    c = _league()
    _pitchers(c, 30, {d: 50 - (5 if d >= "2030-11-15" else 0) for d in SW_DATES}, SW_DATES)
    r = dr.measure_league(c, scale="20-80", woba_fit=None, n_boot=0)
    p = r.pitchers
    assert p is not None and p.status == "no_usable_cycle" and not p.ages and not p.closure
    assert p.status_reason == "all 2 cycles are unusable: 2 contain an engine switch, 0 have a snapshot gap over 180 days"
    assert p.cycle_rule == "anniversary_fallback" and len(p.excluded_cycles) == 2 and len(p.switches) == 1
    data = json.loads(json.dumps(dr.to_json(r)))
    assert data["pitchers"]["status"] == "no_usable_cycle" and data["pitchers"]["ages"] == {}


def test_stuff_only_switch_is_caught_per_rating_group() -> None:
    c = _league()
    for i in range(30):
        pid = 500 + i
        c.execute("INSERT INTO players VALUES (?, 11, '2009-06-01')", (pid,))
        for d in SW_DATES:
            stuff = 50 - (3 if d >= "2030-11-15" else 0)       # stuff -3 for everyone: mean of 3 moves only 1
            c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, d, stuff, 50, 50, stuff, 50, 50))
    h = dr._History(c, dr.PITCHER, "20-80", None)
    assert [(s.start, s.end) for s in h.switches] == [("2030-09-01", "2030-11-15")]
    assert h.switches[0].shifts["stuff_current"] == -3.0 and h.switches[0].shifts["movement_current"] == 0.0
    assert abs(h.switches[0].unit_current) < 2.0         # the mean alone (2 raw points = 2 grades here) would have missed it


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


DENSE = ["2030-03-01", "2030-06-01", "2030-09-01", "2030-12-01", "2031-03-05"]


def test_measure_league_serializes_and_pitchers_use_stuff_movement_control() -> None:
    c = _league()
    for i in range(30):
        pid = 500 + i
        c.execute("INSERT INTO players VALUES (?, 11, '2009-06-01')", (pid,))
        for d, v in zip(DENSE, (40, 41, 42, 43, 44)):
            c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, d, v, v, v, 60, 60, 60))
    for i in range(70):                      # static pitchers keep the league median still
        pid = 800 + i
        c.execute("INSERT INTO players VALUES (?, 11, '1995-06-01')", (pid,))
        for d in DENSE:
            c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, d, 50, 50, 50, 50, 50, 50))
    r = dr.measure_league(c, scale="20-80", woba_fit=None, game_date="2031-03-05", n_boot=5)
    assert r.hitters is None and r.pitchers is not None and r.rates_version == dr.RATES_VERSION
    assert r.pitchers.status == "learned" and r.pitchers.excluded_cycles == ()
    assert r.pitchers.ages[20].growth == pytest.approx(0.2, abs=0.03)       # 4 grades of a 20-grade gap per cycle
    data = json.loads(json.dumps(dr.to_json(r)))
    assert data["rates_version"] == dr.RATES_VERSION and "20" in data["pitchers"]["ages"]
    assert data["pitchers"]["closure"] and data["pitchers"]["n_boot"] == 5 and data["pitchers"]["switches"] == []


def _pitchers(c: sqlite3.Connection, n: int, stuff: dict[str, int], dates: list[str] = DATES, base: int = 0) -> None:
    for i in range(n):
        pid = 600 + base + i
        c.execute("INSERT INTO players VALUES (?, 11, '1995-06-01')", (pid,))
        for d in dates:
            c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, d, stuff[d], 50, 50, stuff[d], 50, 50))


def test_threshold_is_two_raw_points_on_the_leagues_own_scale() -> None:
    for raw_drop, flagged in ((2, True), (1, False)):
        c = _league()
        _pitchers(c, 30, {d: 50 - (raw_drop if d >= "2030-11-15" else 0) for d in SW_DATES}, SW_DATES)
        h = dr._History(c, dr.PITCHER, "1-100", None)      # one raw point is 0.6 grade points here
        assert bool(h.switches) is flagged


def test_snapshot_gap_over_180_days_excludes_the_cycle_and_is_not_a_switch() -> None:
    dates = ["2030-03-01", "2030-04-01", "2030-12-01", "2031-03-05"]       # the 04-01 -> 12-01 gap is 244 days
    c = _league()
    _fillers(c, 30, drop_at="2030-12-01", drop=5, dates=dates)           # a rescale-sized shift inside the long gap
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-04-01": 41, "2030-12-01": 40, "2031-03-05": 42},
            {d: 70 for d in dates}, dates=dates)
    h = dr._History(c, dr.HITTER, "20-80", FIT)
    assert h.switches == []                                                # only pairs of <= 90 days can be switches
    assert h.exclusion_reason("2030-03-01", "2031-03-05") == \
        "snapshot gap of 244 days (2030-04-01 -> 2030-12-01): a switch cannot be detected inside it"
    assert h.exclusion_reason("2030-12-01", "2031-03-05") is None
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(exclude_unobservable=True), n_boot=0)
    assert t.status == "no_usable_cycle" and "snapshot gap over 180 days" in t.status_reason


def test_a_switch_seen_in_one_type_applies_to_the_whole_league() -> None:
    c = _league()
    _fillers(c, 30, dates=SW_DATES)                                   # hitters do not move at all
    _hitter(c, 1, "2009-06-01", dict(zip(SW_DATES, (40, 44, 42, 42, 45))), dates=SW_DATES)
    _pitchers(c, 30, {d: 50 - (5 if d >= "2030-11-15" else 0) for d in SW_DATES}, SW_DATES)
    pairs = dr.league_switch_pairs(c, scale="20-80", woba_fit=FIT)
    assert pairs == {("2030-09-01", "2030-11-15")}
    assert dr._History(c, dr.HITTER, "20-80", FIT).switches == []
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(exclude_unobservable=True),
                        cycles=[CYCLE], switch_pairs=pairs, n_boot=0)
    assert t.status == "no_usable_cycle" and t.excluded_cycles[0].reason.startswith("contains engine switch")


def _games(c: sqlite3.Connection, seasons: dict[int, tuple[str, str, int]]) -> None:
    c.execute("CREATE TABLE games (game_id INTEGER, date TEXT, game_type INTEGER, played INTEGER)")
    gid = 0
    for first, last, n in seasons.values():
        for i in range(n):
            gid += 1
            d = first if i == 0 else last if i == n - 1 else first
            c.execute("INSERT INTO games VALUES (?, ?, 0, 1)", (gid, d))


QUIET_SEASONS = {2030: ("2030-04-01", "2030-10-01", 100), 2031: ("2031-04-02", "2031-10-02", 100),
                 2032: ("2032-04-01", "2032-10-04", 100), 2033: ("2033-04-01", "2033-05-01", 10)}


def test_quiet_cycles_pair_snapshots_between_the_last_game_and_the_next_opening_day() -> None:
    c = _league()
    _games(c, QUIET_SEASONS)
    dates = ["2030-08-01",                                   # in season: never a boundary
             "2030-10-05", "2030-12-01", "2031-03-20",       # quiet period after 2030
             "2031-07-01",
             "2031-10-06", "2031-11-20", "2032-03-25",       # quiet period after 2031
             "2032-10-10", "2033-02-01"]                     # after 2032 (complete); 2033 is in progress
    got = dr.quiet_cycles(c, dates)
    assert got == [("2030-10-05", "2031-10-06"), ("2030-12-01", "2031-11-20"), ("2031-03-20", "2032-03-25"),
                   ("2031-10-06", "2032-10-10"), ("2031-11-20", "2032-10-10"), ("2032-03-25", "2033-02-01")]
    assert all(d not in ("2030-08-01", "2031-07-01") for cyc in got for d in cyc)     # never an in-season boundary


def test_quiet_cycles_need_a_games_table_and_two_complete_seasons() -> None:
    c = _league()
    assert dr.quiet_cycles(c, ["2030-10-05", "2031-10-06"]) == []            # no games table
    _games(c, {2030: ("2030-04-01", "2030-10-01", 100), 2031: ("2031-04-02", "2031-06-01", 20)})
    assert dr.quiet_cycles(c, ["2030-10-05", "2031-10-06"]) == []            # 2031 is still in progress


def test_cycle_rule_is_reported() -> None:
    c = _league()
    _fillers(c)
    _hitter(c, 1, "2009-06-01", {"2030-03-01": 40, "2030-09-01": 42, "2031-03-05": 45, "2031-09-02": 47})
    fallback = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), n_boot=0)
    assert fallback.cycle_rule == "anniversary_fallback" and fallback.notes
    _games(c, {2030: ("2030-04-01", "2030-08-01", 100), 2031: ("2031-04-02", "2031-06-02", 100),
               2032: ("2032-04-02", "2032-06-02", 100)})
    quiet = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), n_boot=0)
    assert quiet.cycle_rule == "quiet_period"
    assert [(x.start, x.end) for x in quiet.cycles] == [("2030-09-01", "2031-09-02")]


# ---------------------------------------------------------------------------
# Phase 2: seasons, restart date, once-per-season update
# ---------------------------------------------------------------------------

SEASON_DATES = ["2030-08-01", "2030-10-05", "2030-12-01", "2031-03-20", "2031-07-01", "2031-10-06", "2031-11-20",
                "2032-03-25", "2032-07-01", "2032-10-10"]
THREE_SEASONS = {y: v for y, v in QUIET_SEASONS.items() if y <= 2032}


def _season_league() -> sqlite3.Connection:
    c = _league()
    _games(c, THREE_SEASONS)
    _fillers(c, 30, dates=SEASON_DATES)
    # a 20-year-old prospect (at the 2030-10-05 start) who grows 2 grades per snapshot, potential fixed at 70
    _hitter(c, 1, "2010-06-01", {d: 40 + 2 * i for i, d in enumerate(SEASON_DATES)}, dates=SEASON_DATES)
    return c


def test_cycle_season_is_the_year_with_most_games_inside_the_cycle() -> None:
    c = _league()
    assert dr.cycle_season(c, "2030-10-05", "2031-10-06") == 2031            # no games table: midpoint year
    _games(c, THREE_SEASONS)
    assert dr.cycle_season(c, "2030-10-05", "2031-10-06") == 2031
    assert dr.cycle_season(c, "2030-12-01", "2031-11-20") == 2031            # overlapping cycle, same season
    assert dr.cycle_season(c, "2031-10-06", "2032-10-10") == 2032


def test_overlapping_cycles_of_one_season_count_once() -> None:
    c = _season_league()
    cycles = [("2030-10-05", "2031-10-06"), ("2030-12-01", "2031-11-20"), ("2031-10-06", "2032-10-10")]
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=cycles, n_boot=0)
    assert [s.season for s in t.seasons] == [2031, 2032]
    assert [len(s.cycles) for s in t.seasons] == [2, 1]
    assert all(20 in s.ages or 21 in s.ages for s in t.seasons)
    s2031 = t.seasons[0]
    age = min(s2031.ages)
    assert s2031.ages[age].n_players == 1              # one player observed in two cycles: one distinct player
    assert s2031.ages[age].n_obs == 2
    assert s2031.ages[age].growth_q.keys() == {"p05", "p10", "p25", "p50", "p75", "p90", "p95"}
    assert sum(s.n_obs for s in t.seasons) == sum(x.n_obs for x in t.cycles)


def test_a_league_with_no_usable_cycle_has_no_seasons() -> None:
    c = _switch_league()
    t = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(exclude_unobservable=True),
                        cycles=[("2030-03-01", "2031-03-05")], n_boot=0)
    assert t.status == "no_usable_cycle" and t.seasons == ()


def test_restart_date_excludes_earlier_cycles_with_the_reason() -> None:
    c = _season_league()
    cycles = [("2030-10-05", "2031-10-06"), ("2031-10-06", "2032-10-10")]
    c_all = dr.collect(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=cycles)
    assert c_all.cycles == cycles and c_all.seasons == [2031, 2032]
    late = dr.collect(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=cycles, min_start="2031-01-01")
    assert late.cycles == [("2031-10-06", "2032-10-10")] and late.seasons == [2032]
    assert [(e.start, e.reason) for e in late.excluded] == [("2030-10-05", "starts before the settings change on 2031-01-01")]
    none = dr.measure_type(c, dr.HITTER, scale="20-80", woba_fit=FIT, spec=_spec(), cycles=cycles, min_start="2033-01-01", n_boot=0)
    assert none.status == "no_usable_cycle" and "settings change" in none.status_reason


def _stored(c: sqlite3.Connection, regime: Regime | None = None) -> dict:
    r = dr.measure_league(c, scale="20-80", woba_fit=FIT, game_date="2032-10-10", n_boot=0, regime=regime)
    return json.loads(json.dumps(dr.to_json(r)))


def test_stored_rates_are_current_until_a_new_whole_cycle_exists() -> None:
    c = _season_league()
    stored = _stored(c)
    assert stored["rates_version"] == dr.RATES_VERSION and stored["hitters"]["status"] == "learned"
    assert dr.recorded_cycles(stored) and set(dr.candidate_cycles(c)) <= dr.recorded_cycles(stored)
    assert dr.is_current(c, stored, Regime({}))
    # a completed 2033 season with a snapshot in its quiet period adds a whole cycle
    for i in range(100):
        c.execute("INSERT INTO games VALUES (?, ?, 0, 1)", (9000 + i, "2033-04-01" if i < 99 else "2033-10-01"))
    c.execute("INSERT INTO ratings_history (player_id, snapshot_date) VALUES (7000, '2033-10-12')")
    assert ("2032-10-10", "2033-10-12") in dr.candidate_cycles(c)
    assert not dr.is_current(c, stored, Regime({}))


def test_stored_rates_are_not_current_after_a_version_prior_or_regime_change() -> None:
    c = _season_league()
    stored = _stored(c)
    assert dr.is_current(c, stored, Regime({}))
    assert not dr.is_current(c, None, Regime({}))
    assert not dr.is_current(c, {**stored, "rates_version": dr.RATES_VERSION - 1}, Regime({}))
    assert not dr.is_current(c, stored, Regime({"aging_speed": "Fast"}))
    assert not dr.is_current(c, stored, Regime({}, "2031-01-01"))
    bad_prior = {**stored, "blend": {k: {**v, "prior_version": -1} for k, v in stored["blend"].items()}}
    assert not dr.is_current(c, bad_prior, Regime({}))


def test_measure_league_stores_the_blend_and_the_settings_warning() -> None:
    c = _season_league()
    regime = Regime({"aging_speed": "Fast"}, None)
    stored = _stored(c, regime)
    assert stored["regime"] == {"settings": {"aging_speed": "Fast"}, "since": None}
    assert any("regime markers" in w for w in stored["warnings"])
    h = stored["blend"]["hitter"]
    assert h["status"] == "blended" and h["seasons"] == 2 and h["w"] == pytest.approx(0.5)
    assert h["prior_version"] == DEVELOPMENT_PRIOR["version"]


def _tool_league(n_dev: int = 60) -> sqlite3.Connection:
    """Age-20 pitchers whose stuff, movement and control grow by different amounts (current 40 -> potential 60), plus static
    veterans that keep the league median still. The history has no HRA columns, like a league without the rating."""
    c = _league()
    for i in range(n_dev):
        pid = 500 + i
        c.execute("INSERT INTO players VALUES (?, 11, '2009-06-01')", (pid,))
        end = {"stf": 48 + (i % 3), "mov": 44 + (i % 2), "ctrl": 42}
        for d, f in zip(DENSE, (0.0, 0.25, 0.5, 0.75, 1.0)):
            v = {k: round(40 + f * (e - 40)) for k, e in end.items()}
            c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, d, v["stf"], v["mov"], v["ctrl"], 60, 60, 60))
    for i in range(80):
        pid = 800 + i
        c.execute("INSERT INTO players VALUES (?, 11, '1995-06-01')", (pid,))
        for d in DENSE:
            c.execute("INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl)"
                      " VALUES (?,?,?,?,?,?,?,?)", (pid, d, 50, 50, 50, 50, 50, 50))
    return c


def test_pitcher_tools_are_measured_on_their_own_gap_with_the_unit_cycles() -> None:
    c = _tool_league()
    r = dr.measure_league(c, scale="20-80", woba_fit=None, game_date="2031-03-05", n_boot=0)
    assert r.rates_version == dr.RATES_VERSION == 10 and r.pitchers is not None and r.pitchers.status == "learned"
    assert r.pitchers.performance == ()          # rates version 9: no spine given, so no performance-modifier fits
    t = r.pitchers.tools
    assert set(t) == {"stuff", "movement", "hra", "control"}
    assert t["hra"].status == "absent" and t["hra"].seasons == ()                  # the league does not rate HRA
    assert all(t[k].status == "learned" for k in ("stuff", "movement", "control"))
    g = {k: t[k].ages[20].growth for k in ("stuff", "movement", "control")}
    assert g["stuff"] == pytest.approx(9 / 20 / ((365 + 4) / 365.25), abs=0.06)      # 8-10 of a 20-point gap
    assert g["stuff"] > g["movement"] > g["control"] > 0                              # each tool on its own gap
    assert [s.season for s in t["stuff"].seasons] == [s.season for s in r.pitchers.seasons]
    # rates version 7: one empirical marginal per season and band, whose mean is the band's gap-weighted rate
    m = next(x for x in t["stuff"].marginals if x.band == "20-22" and x.age is None)
    assert len(m.growth) == len(m.revision) == 128 and m.n_obs == 60
    assert sum(m.growth) / 128 == pytest.approx(t["stuff"].ages[20].growth, abs=0.01)
    assert t["hra"].marginals == ()
    # rates version 8: an age with at least 40 kept players also gets its own marginal; one with fewer does not
    ages = {(x.band, x.age): x for x in t["stuff"].marginals if x.age is not None}
    assert ("20-22", 20) in ages and ages[("20-22", 20)].n_obs >= 40
    assert all(x.n_obs >= 40 for x in ages.values())
    assert sum(ages[("20-22", 20)].growth) / 128 == pytest.approx(t["stuff"].ages[20].growth, abs=0.01)


def test_joint_samples_keep_whole_player_years_for_the_movement_definitions_the_league_has() -> None:
    c = _tool_league()
    r = dr.measure_league(c, scale="20-80", woba_fit=None, game_date="2031-03-05", n_boot=0)
    assert r.pitchers is not None
    assert {j.movement_tool for j in r.pitchers.joint} == {"movement"}               # no HRA, so no HRA definition
    band = next(j for j in r.pitchers.joint if j.band == "20-22")
    assert band.n_obs == 60 and band.n_players == 60 and len(band.seasons) == 1
    pts = band.seasons[0].points
    assert len(pts) == 60 and all(len(p) == 6 for p in pts)
    assert {round(p[0], 2) for p in pts} == {round(p[0], 2) for p in pts if p[0] > 0}      # every stuff share is positive
    assert set(band.corr_growth) == {"stuff-movement", "stuff-control", "movement-control"}


def test_pitcher_tools_survive_the_json_round_trip_and_feed_the_reader() -> None:
    from statsplusplus.evaluation.constants import (
        DEVELOPMENT_BLEND_S0, DEVELOPMENT_BREAK_SDS, DEVELOPMENT_MIN_PLAYERS, PITCHER_JOINT_BANDS, PITCHER_JOINT_MIN_OBS,
        PITCHER_JOINT_N,
    )
    from statsplusplus.evaluation.development_prior_tools import PITCHER_TOOL_PRIOR
    from statsplusplus.evaluation.development_tools import pitcher_tool_rates
    r = dr.measure_league(_tool_league(), scale="20-80", woba_fit=None, game_date="2031-03-05", n_boot=0)
    raw = json.loads(json.dumps(dr.to_json(r)))
    assert raw["pitchers"]["tools"]["hra"]["status"] == "absent" and raw["pitchers"]["joint"]
    out = pitcher_tool_rates(raw, PITCHER_TOOL_PRIOR, "movement", bands=PITCHER_JOINT_BANDS, s0=DEVELOPMENT_BLEND_S0,
                             min_players=DEVELOPMENT_MIN_PLAYERS, break_sds=DEVELOPMENT_BREAK_SDS, joint_n=PITCHER_JOINT_N,
                             joint_min_obs=PITCHER_JOINT_MIN_OBS)
    assert out.status == "blended" and out.joint_source["20-22"] == "blend"
    assert out.tools["stuff"].seasons == 1 and out.tools["stuff"].w == pytest.approx(1 / 3)


def test_a_league_with_no_usable_cycle_has_no_tool_rates() -> None:
    r = dr.measure_league(_league(), scale="20-80", woba_fit=None, game_date="2031-03-05", n_boot=0)
    assert r.pitchers is not None and r.pitchers.status != "learned" and r.pitchers.tools == {} and r.pitchers.joint == ()
