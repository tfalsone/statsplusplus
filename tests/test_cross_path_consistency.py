"""Cross-path consistency (design.md §7.3): every consumer shows the stored FV, Bust % and surplus.

For a sample per league (hitter and pitcher prospects, a graduated young MLB player, a minor-league
veteran, draft-pool players, own-org farm prospects) the stored row (``data.evaluation_store``), the
player page, the trade calculator, the draft board and the farm report must agree.

Runs on the page harness's frozen copies (``data/baselines/<tag>/<league>``, tag from
``STATSPP_GOLDEN``, default ``golden-data``; prepared by ``scripts/research/page_golden.py prepare``),
copied to ``data/_xp_<league>`` for the run. Skips when the copies are absent (CI).
"""
from __future__ import annotations

import json
import os
import runpy
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "data" / "baselines" / os.environ.get("STATSPP_GOLDEN", "golden-data")
LEAGUES = ("emlb", "vmlb", "ppl")

pytestmark = [pytest.mark.real_web, pytest.mark.frozen_data]


def _sample(db: Path, league_dir: Path) -> dict[str, list[int]]:
    c = sqlite3.connect(db)

    def q(sql: str, n: int) -> list[int]:
        return [r[0] for r in c.execute(sql + f" ORDER BY player_id LIMIT {n}")]

    ep = "evaluated_player"
    pool_path = league_dir / "config" / "draft_pool.json"
    pool = json.loads(pool_path.read_text())["player_ids"] if pool_path.exists() else []
    ph = ",".join(str(int(p)) for p in pool) or "NULL"
    out = {
        "hitter prospect": q(f"SELECT player_id FROM {ep} WHERE bust_pct IS NOT NULL AND level != 'MLB' AND fv >= 45", 3),
        "pitcher prospect": q(f"SELECT player_id FROM {ep} WHERE bucket IN ('SP','RP') AND fv IS NOT NULL AND level != 'MLB'", 3),
        "young MLB": q(f"SELECT player_id FROM {ep} WHERE level = 'MLB' AND age <= 25 AND fv IS NULL", 2),
        "minor-league veteran": q(f"SELECT player_id FROM {ep} WHERE fv IS NULL AND level != 'MLB' AND ctrl_type != 'fa'", 2),
        "draft pool": q(f"SELECT player_id FROM {ep} WHERE player_id IN ({ph}) AND fv IS NOT NULL", 3),
    }
    c.close()
    return out


@pytest.fixture(scope="module")
def leagues():
    if not all((GOLDEN / lg / "league.db").exists() for lg in LEAGUES):
        pytest.skip(f"no frozen golden copies under {GOLDEN} (prepare with scripts/research/page_golden.py)")
    dirs = {}
    for lg in LEAGUES:
        dst = ROOT / "data" / f"_xp_{lg}"
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(GOLDEN / lg, dst)
        dirs[lg] = dst
    prev = os.environ.get("STATSPP_LEAGUE")
    os.environ["STATSPP_LEAGUE"] = "_xp_emlb"
    sys.path[:0] = [str(ROOT / "web"), str(ROOT / "scripts")]
    try:
        yield dirs
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        for d in dirs.values():
            shutil.rmtree(d, ignore_errors=True)


@pytest.mark.parametrize("lg", LEAGUES)
def test_every_path_shows_the_stored_fv_bust_and_surplus(leagues, lg):
    os.environ["STATSPP_LEAGUE"] = f"_xp_{lg}"
    league_dir = leagues[lg]
    sample = _sample(league_dir / "league.db", league_dir)
    assert sample["hitter prospect"] and sample["pitcher prospect"], sample

    from app import app as flask_app   # imported after the copies exist (init_schema runs at import)
    from statsplusplus.data import evaluation_store as store
    from statsplusplus.data.db import get_connection

    tc = runpy.run_path(str(ROOT / "scripts" / "trade_calculator.py"), run_name="tc")
    farm = {p["ID"]: p for p in runpy.run_path(str(ROOT / "scripts" / "farm_analysis.py"), run_name="farm")["load_all"]()}
    sample["own farm"] = sorted(farm)[:3]           # own-org prospects, as the farm report lists them
    pids = sorted({p for ids in sample.values() for p in ids})

    conn = get_connection(league_dir)
    stored = {p: store.get_evaluation(conn, p) for p in pids}
    conn.close()
    assert all(stored.values())

    bad: list[str] = []

    def check(path: str, pid: int, field: str, got, want) -> None:
        if got != want:
            bad.append(f"{lg} {pid} {path} {field}: {got!r} != stored {want!r}")

    with flask_app.test_request_context("/league"):
        flask_app.preprocess_request()
        import queries
        board = {e["pid"]: e for e in queries.get_draft_pool()["players"]}

    for pid in pids:
        ev = stored[pid]
        with flask_app.test_request_context(f"/player/{pid}"):
            flask_app.preprocess_request()
            import player_queries
            page = player_queries.get_player(pid)
        val = page.get("valuation") or {}
        if val.get("fv") is not None or ev.fv is not None:
            check("player page", pid, "fv", val.get("fv"), ev.fv)
        if ev.bust_pct is not None:
            check("player page", pid, "bust_pct", val.get("bust_pct"), ev.bust_pct)
        detail = page.get("surplus_detail")
        if detail:
            check("player page", pid, "surplus", detail["total"]["base"], ev.surplus)

        trade = tc["value_player"]({"player_id": pid})["data"]
        check("trade calculator", pid, "fv", trade["fv"], ev.fv)
        check("trade calculator", pid, "bust_pct", trade.get("bust_pct"), ev.bust_pct)
        check("trade calculator", pid, "surplus", trade["total_surplus"]["base"], max(0, ev.surplus))

        if pid in board:
            e = board[pid]
            check("draft board", pid, "fv", e["fv"], ev.fv)
            check("draft board", pid, "bust_pct", e.get("bust_pct"), ev.bust_pct)
            check("draft board", pid, "surplus", e["surplus"], round(ev.surplus / 1e6, 3) if ev.surplus else 0)

        if pid in farm:
            check("farm report", pid, "fv", farm[pid]["_fv"], ev.fv)
            check("farm report", pid, "surplus", farm[pid]["_surplus"], ev.surplus)

    assert [p for p in sample["draft pool"] if p in board], "no draft-pool player on the board"
    assert sample["own farm"], "no own-org prospect in the farm report"
    assert not bad, "\n".join(bad)
