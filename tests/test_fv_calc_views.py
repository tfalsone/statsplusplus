"""fv_calc recreates the prospect_fv / player_surplus views; their columns must match init_schema's (db.SCHEMA).

Regression: ``f4ecbcb`` added ``peak_war`` to the ``db.SCHEMA`` prospect view but not to fv_calc's copy, so after any
refresh (fv_calc runs last) the draft board, the depth chart and ``prospect_query.py`` failed with
"no such column: pf.peak_war" until something ran ``init_schema`` again (an app restart).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fixture_league import build_fixture, remove_fixture  # noqa: E402
from statsplusplus.data import fv_calc  # noqa: E402
from statsplusplus.data.db import get_connection, init_schema  # noqa: E402

VIEWS = ("prospect_fv", "player_surplus")


def _cols(ld: Path) -> dict:
    conn = get_connection(ld)
    out = {v: [r[1] for r in conn.execute(f"PRAGMA table_info({v})")] for v in VIEWS}
    conn.close()
    return out


def test_fv_calc_views_match_init_schema():
    ld = build_fixture("_fv_calc_views_test", True)
    try:
        fv_calc.run(ld)
        after_fv_calc = _cols(ld)
        init_schema(ld)
        assert after_fv_calc == _cols(ld)
        assert "peak_war" in after_fv_calc["prospect_fv"]
    finally:
        remove_fixture("_fv_calc_views_test")
