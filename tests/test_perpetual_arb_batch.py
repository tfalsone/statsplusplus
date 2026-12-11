"""Perpetual-arbitration salaries in the batch (finalization STATUS §5x, bug B; gate §5v-b).

The batch called the perpetual model without the league's calibrated ``ARB_SALARY_MODEL`` and with career WAR starting
at 0, so every arbitration year priced at the minimum, while the player page and arbitration board
(``service.projected_arb_salary``) pass both. The batch now prices each year with the calibrated model on the
player's career WAR to date (``arb_fit.career_war`` plus the projected path so far).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fixture_league import build_fixture, remove_fixture  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data.arb_fit import career_war, career_war_by_player  # noqa: E402
from statsplusplus.data.db import get_connection  # noqa: E402
from statsplusplus.evaluation.arb import arb_salary_perpetual  # noqa: E402
from statsplusplus.evaluation.service import evaluate  # noqa: E402

SLUG = "_perpetual_arb_test"
PID = 100                                                   # Joe Hitter, no contract: the arbitration default
MODEL = {"k": 2561.0, "exp": 0.72, "discount": 4.0, "ceiling_pct": 0.588}   # PPL's calibrated form (5v-b)


@pytest.fixture()
def league():
    ld = build_fixture(SLUG, with_ovr=True)
    try:
        settings = ld / "config" / "league_settings.json"
        s = json.loads(settings.read_text())
        s["perpetual_arb"] = True
        settings.write_text(json.dumps(s))
        weights = ld / "config" / "model_weights.json"
        w = json.loads(weights.read_text()) if weights.exists() else {}
        w["ARB_SALARY_MODEL"] = MODEL
        weights.write_text(json.dumps(w))
        conn = get_connection(ld)
        conn.execute("DELETE FROM contracts WHERE player_id=?", (PID,))
        for year in (2030, 2031, 2032):                     # a career well past the model's discount
            conn.execute("INSERT INTO batting_stats (player_id, year, team_id, split_id, pa, ab, war) "
                         "VALUES (?, ?, 1, 1, 600, 540, 4.0)", (PID, year))
        conn.commit()
        conn.close()
        yield ld
    finally:
        remove_fixture(SLUG)


def test_batch_prices_perpetual_arbitration_on_the_calibrated_model_and_career_war(league):
    ctx = load_evaluation_context(league)
    assert ctx.perpetual_arb and ctx.weights.get("ARB_SALARY_MODEL") == MODEL
    conn = get_connection(league)
    try:
        cw = career_war(conn, PID)
        assert cw == pytest.approx(14.4) and career_war_by_player(conn)[PID] == pytest.approx(cw)
        ev = evaluate(conn, [PID], ctx)[PID]
    finally:
        conn.close()
    min_sal, dpw = ctx.league_minimum, ctx.dollars_per_war
    assert ev.path, "no value path"
    run = 0.0
    for y in ev.path:
        # The player page's inputs: the calibrated model, career WAR to date (career + path so far).
        expected = arb_salary_perpetual(int(y.age), y.war, dpw, min_sal, career_war=cw + run + y.war, model=MODEL)
        assert round(y.salary) == expected, (y.year_index, round(y.salary), expected)
        assert y.salary > min_sal, "priced at the minimum (the bug)"
        run += round(y.war, 2)


def test_career_war_by_player_matches_career_war(league):
    conn = get_connection(league)
    try:
        by = career_war_by_player(conn)
        for pid in (100, 101, 102, 200):
            assert by.get(pid, 0.0) == pytest.approx(career_war(conn, pid))
    finally:
        conn.close()
