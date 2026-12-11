"""The scouting-accuracy L -5 FV penalty is removed (finalization §5h; §5b: accuracy has no measured effect on the
development mean or spread, either type, held out both ways). The weak-platoon -5 and its surplus shift stay.

End to end on the fixture league: the batch (``fv_calc``) grades an Acc=L prospect exactly as the same prospect at
Acc=A (FV, continuous FV, surplus, peak WAR, Bust %), while a weak contact split still costs 5 FV points and lowers
(never raises) his surplus.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fixture_league import PROSPECT_ID, build_fixture, remove_fixture  # noqa: E402
from statsplusplus.data import fv_calc  # noqa: E402
from statsplusplus.data.db import get_connection  # noqa: E402

COLS = "fv, fv_continuous, surplus, surplus_yr1, peak_war, bust_pct, star_pct, fv_if_works"


@pytest.fixture()
def league():
    ld = build_fixture("_accl_removed_test", True)
    try:
        yield ld
    finally:
        remove_fixture("_accl_removed_test")


def _grade(ld: Path, **ratings) -> tuple:
    conn = get_connection(ld)
    sets = ", ".join(f"{k}=?" for k in ratings)
    conn.execute(f"UPDATE ratings SET {sets} WHERE player_id=?", (*ratings.values(), PROSPECT_ID))
    conn.commit()
    conn.close()
    fv_calc.run(ld)
    conn = get_connection(ld)
    row = conn.execute(f"SELECT {COLS} FROM player_evaluation WHERE player_id=?", (PROSPECT_ID,)).fetchone()
    conn.close()
    return tuple(row)


def test_acc_l_prospect_grades_as_the_same_prospect_at_acc_a(league):
    base = _grade(league, acc="A")
    assert base[0] is not None                                   # a graded prospect
    assert _grade(league, acc="L") == base                        # FV, continuous FV, surplus, peak WAR, odds


def test_the_weak_platoon_penalty_and_its_surplus_shift_are_unchanged(league):
    base = _grade(league, acc="A", cntct_l=60, cntct_r=60)
    weak = _grade(league, acc="A", cntct_l=1, cntct_r=60)        # weaker side <= 25 on 20-80, gap >= 10
    assert weak[1] == pytest.approx(base[1] - 5.0)                # -5 FV points
    assert weak[2] <= base[2]                                     # penalized surplus <= unpenalized
    assert _grade(league, acc="L", cntct_l=1, cntct_r=60) == weak  # Acc=L adds nothing on top
