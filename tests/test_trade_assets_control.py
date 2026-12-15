"""trade_assets.py Status shows team control (finalization §5k), as contract_value.py and free_agents.py do.

Before, the Status read the contract length only, so a pre-arb player on a one-year minimum deal printed RENTAL
(vMLB Jim Dunn: RENTAL while contract_value.py said pre-arb, 6 yr).
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fixture_league import MLB_HITTER_ID, MLB_SP_ID, TEAM_ID, build_fixture, remove_fixture  # noqa: E402
from statsplusplus.data import evaluation_store as store  # noqa: E402
from statsplusplus.data import fv_calc  # noqa: E402
from statsplusplus.data.db import get_connection  # noqa: E402

BASE = Path(__file__).resolve().parent.parent
SLUG = "_trade_assets_control"


def test_pre_arb_player_on_a_one_year_minimum_deal_shows_pre_arb(monkeypatch):
    ld = build_fixture(SLUG, True)
    try:
        conn = get_connection(ld)
        minimum = 720_000
        conn.execute("UPDATE contracts SET years=1, current_year=0, salary_0=?, salary_1=0, salary_2=0 "
                     "WHERE player_id=?", (minimum, MLB_HITTER_ID))
        conn.commit()
        conn.close()
        fv_calc.run(ld)
        conn = get_connection(ld)
        ev = store.get_evaluation(conn, MLB_HITTER_ID)
        sp = store.get_evaluation(conn, MLB_SP_ID)
        conn.close()
        assert ev is not None and ev.ctrl_type == "pre-arb" and sp is not None
        monkeypatch.setenv("STATSPP_LEAGUE", SLUG)
        ns = runpy.run_path(str(BASE / "scripts" / "trade_assets.py"), run_name="assets")
        mlb, _ = ns["get_assets"](team_id=TEAM_ID, mlb_only=True)
        status = {r["pid"]: r["status"] for r in mlb}
        assert status[MLB_HITTER_ID] == f"PRE-ARB {ev.years_control}y"          # not RENTAL
        # A multi-year deal reads its contract years (the starter keeps the fixture's 3-year contract).
        assert status[MLB_SP_ID] == (f"CONTRACT {sp.years_control}y" if sp.ctrl_type == "contract"
                                     else f"{sp.ctrl_type.upper()} {sp.years_control}y")
    finally:
        remove_fixture(SLUG)
