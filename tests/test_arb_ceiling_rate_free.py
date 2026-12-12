"""The perpetual-arbitration salary ceiling carries no market rate (finalization §6l, §6n).

Calibrate fitted ``ceiling_pct = median(salary / (prior WAR x dpw))`` with the $/WAR on disk, and fv_calc rewrote the
rate afterwards, so the first pass priced the ceiling at the old rate. The model now stores the measured
``ceiling_dpw = median(salary / prior WAR)`` and the ceiling is ``ceiling_dpw x WAR``.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fixture_league import build_fixture, remove_fixture  # noqa: E402
from statsplusplus.data.db import get_connection  # noqa: E402
from statsplusplus.evaluation.arb import arb_salary_perpetual  # noqa: E402

BASE = {"k": 2561.0, "exp": 0.72, "discount": 4.0}


def test_ceiling_dpw_ignores_the_market_rate():
    m = {**BASE, "ceiling_dpw": 12_000.0, "ceiling_pct": 0.588}
    # A career large enough that the ceiling, not the growth term, sets the salary.
    lo = arb_salary_perpetual(30, 1.0, 20_000, 1_000, career_war=60.0, model=m)
    hi = arb_salary_perpetual(30, 1.0, 40_000, 1_000, career_war=60.0, model=m)
    assert lo == hi == 12_000


def test_fallback_without_ceiling_dpw_is_the_old_share_of_the_rate():
    m = {**BASE, "ceiling_pct": 0.5}
    assert arb_salary_perpetual(30, 1.0, 20_000, 1_000, career_war=60.0, model=m) == 10_000
    assert arb_salary_perpetual(30, 1.0, 40_000, 1_000, career_war=60.0, model=m) == 20_000


# --- one-pass convergence on a perpetual fixture league -------------------------------------------------------------

SLUG = "_arb_ceiling_rate_free"
CLONES = 40


def _clone(conn: sqlite3.Connection, table: str, src_pid: int, new_pid: int) -> None:
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    sel = ", ".join("?" if c == "player_id" else c for c in cols)
    conn.execute(f"INSERT INTO {table} ({', '.join(cols)}) SELECT {sel} FROM {table} WHERE player_id=?",
                 (new_pid, src_pid))


@pytest.fixture()
def league(monkeypatch):
    ld = build_fixture(SLUG, with_ovr=True)
    try:
        settings = ld / "config" / "league_settings.json"
        s = json.loads(settings.read_text())
        s["perpetual_arb"] = True
        settings.write_text(json.dumps(s))
        conn = get_connection(ld)
        for i in range(CLONES):
            pid = 5000 + i
            for table in ("players", "ratings"):
                _clone(conn, table, 100, pid)
            conn.execute("UPDATE players SET name=? WHERE player_id=?", (f"Clone {i}", pid))
            _clone(conn, "contracts", 100, pid)
            conn.execute("UPDATE contracts SET years=1, salary_0=? WHERE player_id=?", (900_000 + 40_000 * i, pid))
            for year, war in ((2030, 5.0), (2031, 5.0), (2032, 3.0 + 0.1 * i)):
                conn.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, g, pa, ab, war) "
                             "VALUES (?, ?, 1, 1, 150, 600, 540, ?)", (pid, year, war))
        conn.commit()
        conn.close()
        monkeypatch.setenv("STATSPP_LEAGUE", SLUG)
        yield ld
    finally:
        remove_fixture(SLUG)


def _pass(ld: Path) -> None:
    from statsplusplus.data import calibrate, evaluation_engine, fv_calc
    calibrate.calibrate()
    evaluation_engine.run(league_dir=ld)
    fv_calc.run(league_dir=ld)


def _stored(ld: Path):
    conn = get_connection(ld)
    try:
        ev = conn.execute("SELECT player_id, surplus, surplus_yr1, peak_war, fv_continuous FROM player_evaluation "
                          "ORDER BY player_id").fetchall()
        path = conn.execute("SELECT * FROM player_value_path ORDER BY 1, 2").fetchall()
        return [tuple(r) for r in ev], [tuple(r) for r in path]
    finally:
        conn.close()


def test_second_calibrate_engine_fv_calc_pass_changes_no_stored_value(league):
    _pass(league)
    weights = json.loads((league / "config" / "model_weights.json").read_text())
    model = weights.get("ARB_SALARY_MODEL")
    assert model and model.get("ceiling_dpw", 0) > 0, "the perpetual arb model must carry ceiling_dpw"
    avgs = json.loads((league / "config" / "league_averages.json").read_text())
    assert avgs["dollar_per_war"] != 8_000_000, "fv_calc must have rewritten the rate, or the test proves nothing"
    first = _stored(league)
    assert first[0] and first[1]
    _pass(league)
    second = _stored(league)
    assert second == first
    again = json.loads((league / "config" / "model_weights.json").read_text())["ARB_SALARY_MODEL"]
    # ceiling_pct is the display share of the rate and follows the rate; the fitted model does not.
    assert {k: v for k, v in again.items() if k != "ceiling_pct"} == {k: v for k, v in model.items() if k != "ceiling_pct"}
