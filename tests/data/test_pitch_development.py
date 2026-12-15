"""Pitch development rows measured per league (finalization §6z5): fastball and all other pitches apart."""
from __future__ import annotations

import json
import sqlite3

import pytest

from statsplusplus.data import development_rates as dr
from statsplusplus.data.pitch_development import measure_pitches

DENSE = ["2030-03-01", "2030-06-01", "2030-09-01", "2030-12-01", "2031-03-05"]
CYCLES = [("2030-03-01", "2031-03-05")]


def _league(with_pitch_columns: bool = True) -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    pitch = ", fst INTEGER, pot_fst INTEGER, sld INTEGER, pot_sld INTEGER" if with_pitch_columns else ""
    c.executescript(f"""
        CREATE TABLE players (player_id INTEGER, role INTEGER, date_of_birth TEXT);
        CREATE TABLE ratings_history (player_id INTEGER, snapshot_date TEXT,
            cntct INTEGER, gap INTEGER, pow INTEGER, eye INTEGER, pot_cntct INTEGER, pot_gap INTEGER, pot_pow INTEGER,
            pot_eye INTEGER, stf INTEGER, mov INTEGER, ctrl INTEGER, pot_stf INTEGER, pot_mov INTEGER, pot_ctrl INTEGER{pitch});
        CREATE TABLE mlb_batting_stats (player_id INTEGER, year INTEGER, pa INTEGER, split_id INTEGER);
        CREATE TABLE mlb_pitching_stats (player_id INTEGER, year INTEGER, ip REAL, split_id INTEGER);
    """)
    for i in range(30):                      # 20-year-olds: the fastball climbs 4 points a year, the slider 2
        pid = 500 + i
        c.execute("INSERT INTO players VALUES (?, 11, '2009-06-01')", (pid,))
        for d, k in zip(DENSE, range(5)):
            row = (pid, d, 40 + k, 40 + k, 40 + k, 60, 60, 60)
            if with_pitch_columns:
                row += (40 + k, 60, 30 + k // 2, 55)
            c.execute(f"INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl"
                      f"{', fst, pot_fst, sld, pot_sld' if with_pitch_columns else ''}) "
                      f"VALUES ({','.join('?' * len(row))})", row)
    for i in range(70):                      # static pitchers keep the league median still
        pid = 800 + i
        c.execute("INSERT INTO players VALUES (?, 11, '1995-06-01')", (pid,))
        for d in DENSE:
            row = (pid, d, 50, 50, 50, 50, 50, 50) + ((50, 50, 45, 45) if with_pitch_columns else ())
            c.execute(f"INSERT INTO ratings_history (player_id, snapshot_date, stf, mov, ctrl, pot_stf, pot_mov, pot_ctrl"
                      f"{', fst, pot_fst, sld, pot_sld' if with_pitch_columns else ''}) "
                      f"VALUES ({','.join('?' * len(row))})", row)
    return c


def test_fastball_and_other_pitches_are_measured_apart_per_band() -> None:
    c = _league()
    r = measure_pitches(c, scale="20-80", cycles=CYCLES, switch_pairs=None)
    band = r["bands"]["20-22"]
    assert band["fastball"]["n"] > 0 and band["other"]["n"] > 0
    assert band["n"] == band["fastball"]["n"] + band["other"]["n"]
    mean = lambda rows: sum(g for g, _ in rows) / len(rows)       # noqa: E731
    fast, other = mean(band["fastball"]["rows"]), mean(band["other"]["rows"])
    assert fast == pytest.approx(4 / 20 / ((365 + 4) / 365.25), abs=0.06)         # 4 of a 20-point gap
    assert 0.0 < other < fast                                                      # the slider closes less of its gap
    assert "17-19" not in r["bands"] and "23-25" not in r["bands"]


def test_a_pitch_being_learned_or_below_potential_40_has_no_rows() -> None:
    c = _league()
    c.execute("UPDATE ratings_history SET sld = 20, pot_sld = 35")
    c.execute("UPDATE ratings_history SET fst = 20 WHERE player_id < 510")           # 10 players have no fastball yet
    r = measure_pitches(c, scale="20-80", cycles=CYCLES, switch_pairs=None)
    band = r["bands"]["20-22"]
    assert band["other"]["n"] == 0 and band["fastball"]["n"] <= 20


def test_a_history_without_pitch_columns_measures_nothing() -> None:
    r = measure_pitches(_league(False), scale="20-80", cycles=CYCLES, switch_pairs=None)
    assert r == {"version": 1, "bands": {}}


def test_measure_league_stores_the_pitch_rows_and_a_file_without_them_is_stale() -> None:
    c = _league()
    rates = dr.measure_league(c, scale="20-80", woba_fit=None, game_date="2031-03-05", n_boot=0)
    data = json.loads(json.dumps(dr.to_json(rates)))
    assert data["pitchers"]["pitches"]["bands"]["20-22"]["fastball"]["rows"]
    assert data["hitters"] is None
    assert dr.is_current(c, data, dr.Regime({}))
    old = {k: v for k, v in data["pitchers"].items() if k != "pitches"}
    # same rates version and regime, but a learned pitcher file from before the pitch rows: measure again
    assert not dr.is_current(c, {**data, "pitchers": old}, dr.Regime({}))
