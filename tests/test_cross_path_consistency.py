"""Cross-path consistency (design.md §7.3): every consumer shows the stored FV, Bust % and surplus.

For a sample per league (hitter and pitcher prospects, a graduated young MLB player, a minor-league
veteran, draft-pool players, own-org farm prospects) the stored row (``data.evaluation_store``), the
player page, the trade calculator, the draft board and the farm report must agree.

Two runs of the same checks:

- the page harness's frozen copies (``data/baselines/<tag>/<league>``, tag from ``STATSPP_GOLDEN``,
  default ``golden-data``; prepared by ``scripts/research/page_golden.py prepare``), copied to
  ``data/_xp_<league>`` for the run; marker ``frozen_data``, skips when the copies are absent; the pitcher sample's
  service-path check runs only when ``STATSPP_GOLDEN`` names copies evaluated by the current code;
- the synthetic fixture league (``tests/_fixture_league.py`` plus one player per sample type, then
  the batch), which runs everywhere including CI.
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

pytestmark = [pytest.mark.real_web]


def _sample(db: Path, league_dir: Path, *, odds: bool = True) -> dict[str, list[int]]:
    c = sqlite3.connect(db)

    def q(sql: str, n: int) -> list[int]:
        return [r[0] for r in c.execute(sql + f" ORDER BY player_id LIMIT {n}")]

    ep = "evaluated_player"
    pool_path = league_dir / "config" / "draft_pool.json"
    pool = json.loads(pool_path.read_text())["player_ids"] if pool_path.exists() else []
    ph = ",".join(str(int(p)) for p in pool) or "NULL"
    out = {
        "hitter prospect": q(f"SELECT player_id FROM {ep} WHERE {'bust_pct IS NOT NULL AND fv >= 45' if odds else 'bucket NOT IN (' + chr(39) + 'SP' + chr(39) + ',' + chr(39) + 'RP' + chr(39) + ') AND fv IS NOT NULL'} AND level != 'MLB'", 3),
        "pitcher prospect SP": q(f"SELECT player_id FROM {ep} WHERE bucket = 'SP' AND fv IS NOT NULL AND level != 'MLB'", 2),
        "pitcher prospect RP": q(f"SELECT player_id FROM {ep} WHERE bucket = 'RP' AND fv IS NOT NULL AND level != 'MLB'", 2),
        "young established SP": q(f"SELECT player_id FROM {ep} WHERE bucket = 'SP' AND fv IS NULL AND level = 'MLB' AND age <= 25", 1),
        "established RP": q(f"SELECT player_id FROM {ep} WHERE bucket = 'RP' AND fv IS NULL AND level = 'MLB'", 1),
        "draft-pool arm": q(f"SELECT player_id FROM {ep} WHERE player_id IN ({ph}) AND bucket IN ('SP','RP') AND fv IS NOT NULL", 1),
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
        # Migrate the copy here. The app's import-time scan of data/ would do it, but only when this module is the
        # first to import the app; after another test imported it (tests/test_web_smoke.py), an older frozen copy kept
        # its old schema (no player_value_path.war_rate) and the player page fell back to the free-agent projection.
        from statsplusplus.data.db import init_schema
        init_schema(dst)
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


def _check_paths(lg: str, league_dir: Path, *, odds: bool, service_check: bool = True) -> None:
    os.environ["STATSPP_LEAGUE"] = league_dir.name
    sample = _sample(league_dir / "league.db", league_dir, odds=odds)
    # Minor-league veterans without a graded row may legitimately not exist (the batch grades them).
    assert all(v for k, v in sample.items() if k != "minor-league veteran"), f"a sample type is empty: {sample}"

    from app import app as flask_app   # imported after the copies exist (init_schema runs at import)
    from statsplusplus.data import evaluation_store as store
    from statsplusplus.data.db import get_connection

    tc = runpy.run_path(str(ROOT / "scripts" / "trade_calculator.py"), run_name="tc")
    farm = {p["ID"]: p for p in runpy.run_path(str(ROOT / "scripts" / "farm_analysis.py"), run_name="farm")["load_all"]()}
    sample["own farm"] = sorted(farm)[:3]           # own-org prospects, as the farm report lists them
    pids = sorted({p for ids in sample.values() for p in ids})

    conn = get_connection(league_dir)
    stored = {p: store.get_evaluation(conn, p) for p in pids}
    views = store.get_outcome_views(conn, pids)
    client = flask_app.test_client()
    # The pitcher sample through the service path (``evaluation.service.evaluate``, as the what-if pages and the
    # trade calculator call it): it must reproduce the stored FV, Bust % and surplus (pitcher evaluation step 5).
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.evaluation import service
    ectx = load_evaluation_context(league_dir)
    pitcher_ids = [p for k in ("pitcher prospect SP", "pitcher prospect RP", "young established SP", "established RP",
                               "draft-pool arm") for p in sample[k]]
    via_service = service.evaluate(conn, pitcher_ids, ectx)
    conn.close()
    assert all(stored.values())

    bad: list[str] = []

    def check(path: str, pid: int, field: str, got, want) -> None:
        if got != want:
            bad.append(f"{lg} {pid} {path} {field}: {got!r} != stored {want!r}")

    for pid in pitcher_ids if service_check else ():
        ev, sv = stored[pid], via_service.get(pid)
        for field in ("fv", "bust_pct", "surplus", "bucket"):
            check("service", pid, field, getattr(sv, field, None), getattr(ev, field))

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
        # finalization §5m: the FV outcome chart and the Career Outcome panel read the stored view; the rendered page
        # shows the same values.
        view = views.get(pid) if ev.fv is not None else None      # a developing player without an FV has a view for his rails only (§6z5)
        chart = page.get("outcome_chart")
        if view is not None:
            from statsplusplus.evaluation.outcome_view import run_label
            check("player chart", pid, "run", (chart or {}).get("run"), run_label(view))
            check("player chart", pid, "bars", [b["pct"] for b in (chart or {}).get("bars", [])],
                  [round(100 * x) for x in view.probs])
            check("player chart", pid, "fv", (chart or {}).get("fv"), round(ev.fv_continuous))
            check("player chart", pid, "upside", (chart or {}).get("upside"), round(view.upside))
            oc = page.get("outcome_probs") or {}
            check("player panel", pid, "middle half", tuple(oc.get("likely_range") or ()),
                  (round(view.p25_war, 1) + 0.0, round(view.p75_war, 1) + 0.0))
            html = client.get(f"/player/{pid}").get_data(as_text=True)
            # finalization §6z: one Outlook panel; its sentence comes from the same bucket edges as the bars.
            ol = page.get("outlook") or {}
            probs = view.probs
            check("player outlook", pid, "sentence numbers", ol.get("nums"),
                  (round(100 * sum(probs[3:])), round(100 * (probs[5] + probs[6])), round(100 * probs[0])))
            for want in (ol.get("sentence", "<no sentence>"),
                         f"FV {ev.fv}</span>", f"Upside {int(round(view.upside / 5) * 5)}</span>",
                         f"Middle half: <strong>{oc.get('likely_range', ('', ''))[0]}–{oc.get('likely_range', ('', ''))[1]} WAR a season",
                         "Brighter bars hold half or more of his outcomes;"):
                check("rendered page", pid, want, want in html, True)
            for gone in ("Career Outcome Probabilities", "FV Outcomes", "Most likely", "Ceiling Profile", "Confidence"):
                check("rendered page", pid, f"no {gone}", gone in html, False)

        trade = tc["value_player"]({"player_id": pid})["data"]
        check("trade calculator", pid, "fv", trade["fv"], ev.fv)
        check("trade calculator", pid, "bust_pct", trade.get("bust_pct"), ev.bust_pct)
        check("trade calculator", pid, "surplus", trade["total_surplus"]["base"], ev.surplus)

        if pid in board:
            e = board[pid]
            # Phase 5: the pool payload carries the upside label of the stored row, never the stored risk column.
            from statsplusplus.presentation import upside_risk
            check("draft board", pid, "no risk key", "risk" in e, False)
            check("draft board", pid, "upside", e.get("upside"), upside_risk(ev.fv_if_works, ev.fv_continuous))
            check("draft board", pid, "fv_if_works", e.get("fv_if_works"), ev.fv_if_works)
            check("draft board", pid, "fv", e["fv"], ev.fv)
            check("draft board", pid, "bust_pct", e.get("bust_pct"), ev.bust_pct)
            check("draft board", pid, "surplus", e["surplus"], round(ev.surplus / 1e6, 3) if ev.surplus else 0)
            # finalization §5m: the board's chip C is the stored view's
            if views.get(pid) is not None:
                from statsplusplus.evaluation.service import outcome_chip
                check("draft board", pid, "chip", e.get("chip"), outcome_chip(views[pid], float(ev.fv_continuous or ev.fv),
                                                                               int(ev.fv)))

        if pid in farm:
            check("farm report", pid, "fv", farm[pid]["_fv"], ev.fv)
            check("farm report", pid, "surplus", farm[pid]["_surplus"], ev.surplus)

    assert [p for p in sample["draft pool"] if p in board], "no draft-pool player on the board"
    assert sample["own farm"], "no own-org prospect in the farm report"
    assert not bad, "\n".join(bad)


@pytest.mark.frozen_data
@pytest.mark.parametrize("lg", LEAGUES)
def test_every_path_shows_the_stored_fv_bust_and_surplus(leagues, lg):
    # The service-path check needs copies evaluated by the current code's pipeline (calibrate -> engine -> fv_calc),
    # e.g. ``pitcher_step4_prepare.py prepare``; name them with STATSPP_GOLDEN. The default golden-data copies hold
    # evaluations from older code, which the pages show as stored but the service path no longer reproduces.
    _check_paths(lg, leagues[lg], odds=True, service_check="STATSPP_GOLDEN" in os.environ)


SYNTH = "xp_synthetic"


def _add_sample_players(league_dir: Path) -> None:
    """One player per sample type on top of the fixture league (ids 300+), a draft pool, then the batch."""
    from statsplusplus.data import fv_calc
    from statsplusplus.data.db import get_connection

    settings_path = league_dir / "config" / "league_settings.json"
    settings = json.loads(settings_path.read_text())
    settings["role_map"] = {"0": "position_player", "11": "starter", "12": "starter", "13": "reliever"}
    settings["pos_map"] = {"1": "P", "2": "C", "3": "1B", "4": "2B", "5": "3B", "6": "SS", "7": "LF", "8": "CF", "9": "RF", "10": "DH"}
    settings_path.write_text(json.dumps(settings))
    conn = get_connection(league_dir)

    def add(pid, name, age, level, pos, role, team, parent, comp, ceil, *, amateur=False, pitcher=False, stats=None):
        conn.execute(
            "INSERT OR REPLACE INTO players (player_id, name, age, team_id, parent_team_id, level, pos, role, "
            "free_agent, draft_eligible, pro_service_years) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (pid, name, age, 0 if amateur else team, 0 if amateur else parent, level, pos, role,
             1 if amateur else 0, 1 if amateur else 0, 0 if amateur else None))
        conn.execute(
            "INSERT OR REPLACE INTO ratings (player_id, snapshot_date, ovr, pot, composite_score, ceiling_score, "
            "tool_only_score, league_id, cntct, gap, pow, eye, ks, speed, steal, pot_cntct, pot_gap, pot_pow, "
            "pot_eye, pot_ks, ss, cf, stf, mov, ctrl, ctrl_r, ctrl_l, stm, vel, pot_stf, pot_mov, pot_ctrl, "
            "acc, wrk_ethic, height, bats, throws) VALUES (?,?,?,?,?,?,?,1,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, "2033-04-01", comp, ceil, comp, ceil, comp,
             50 if not pitcher else 20, 48, 50, 52, 50, 55, 45, ceil - 3, ceil - 6, ceil - 2, ceil - 4, 52, 50, 50,
             55 if pitcher else 20, 52, 50, 50, 50, 55, "93", 60, 55, 54, "A", "N", 185, "R", "R"))
        if stats:
            conn.execute(
                "INSERT OR REPLACE INTO batting_stats (player_id, year, team_id, split_id, pa, ab, h, hr, bb, k, g, "
                "avg, obp, slg, war) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (pid, 2033, team, 1, *stats))

    own = (1, 1)
    add(300, "Hitter Prospect", 19, "4", 8, 0, *own, 47, 63)
    add(301, "Pitcher Prospect", 20, "3", 1, 11, *own, 45, 62, pitcher=True)
    add(304, "Relief Prospect", 21, "3", 1, 13, *own, 44, 58, pitcher=True)
    add(302, "Young Regular", 24, "1", 6, 0, *own, 52, 60, stats=(350, 320, 90, 12, 30, 70, 90, .281, .340, .450, 1.8))
    add(303, "Minor Veteran", 29, "2", 7, 0, *own, 44, 46)
    add(305, "Developing Arm", 25, "1", 1, 11, *own, 45, 62, pitcher=True)     # 68 MLB innings: not a prospect, tools left to develop
    conn.execute("INSERT OR REPLACE INTO pitching_stats (player_id, year, team_id, split_id, ip, g, gs, era, k, bb, war, outs) "
                 "VALUES (305, 2033, 1, 1, 68.0, 14, 12, 4.4, 61, 28, 0.4, 204)")
    for pid in (301, 305):                                                      # fastball and slider, current / potential
        conn.execute("UPDATE ratings SET fst=?, pot_fst=?, sld=?, pot_sld=? WHERE player_id=?", (45, 65, 40, 70, pid))
    for i, (age, comp, ceil) in enumerate([(18, 40, 66), (19, 42, 60), (21, 46, 58)]):
        add(310 + i, f"Draft Bat {i}", age, "10", 6, 0, 0, 0, comp, ceil, amateur=True)
    add(313, "Draft Arm", 20, "10", 1, 11, 0, 0, 40, 62, amateur=True, pitcher=True)
    conn.execute("UPDATE batting_stats SET hbp = COALESCE(hbp, 0), sf = COALESCE(sf, 0), d = COALESCE(d, 0), t = COALESCE(t, 0)")
    conn.commit()
    conn.close()
    (league_dir / "config" / "draft_pool.json").write_text(json.dumps({"player_ids": [310, 311, 312, 313]}))
    # Pitcher prospects are graded from the calibrated pitcher run spine (pitcher evaluation step 4): give the synthetic
    # league one, fitted on synthetic MLB seasons (the fixture rates the movement rating, not HRA or PBABIP).
    from statsplusplus.evaluation.pitcher_runs import space_to_json
    from tests._pitcher_fixture import synthetic_space
    tw_path = league_dir / "config" / "tool_weights.json"
    tw = json.loads(tw_path.read_text()) if tw_path.exists() else {}
    tw["pitcher_run_space"] = space_to_json(synthetic_space("movement", has_pbabip=False))
    tw_path.write_text(json.dumps(tw))
    fv_calc.run(league_dir)


@pytest.fixture(scope="module")
def synthetic_league():
    from tests._fixture_league import build_fixture, remove_fixture
    prev = os.environ.get("STATSPP_LEAGUE")
    league_dir = build_fixture(SYNTH, with_ovr=True)
    sys.path[:0] = [str(ROOT / "web"), str(ROOT / "scripts")]
    try:
        _add_sample_players(league_dir)
        yield league_dir
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(SYNTH)


def test_the_batch_stores_one_outcome_view_per_distribution(synthetic_league):
    """finalization §5m: every player with a stored distribution has one stored view, computed from the full
    distribution: probabilities sum to 1, the Bust bucket is the stored Bust %, Upside is the stored fv_if_works."""
    from statsplusplus.data import evaluation_store as store
    from statsplusplus.data.db import get_connection
    from statsplusplus.evaluation.constants import MODEL_EPOCH
    conn = get_connection(synthetic_league)
    evs = store.graded_evaluations(conn)
    views = store.get_outcome_views(conn, list(evs))
    epochs = {r[0] for r in conn.execute("SELECT DISTINCT model_epoch FROM player_outcome_view")}
    conn.close()
    with_dist = [p for p, e in evs.items() if e.bust_pct is not None]
    assert with_dist and set(views) == set(with_dist) and epochs == {MODEL_EPOCH}
    assert any(evs[p].bucket in ("SP", "RP") for p in with_dist)   # the synthetic league grades pitchers from a distribution
    for pid in with_dist:
        v, e = views[pid], evs[pid]
        assert sum(v.probs) == pytest.approx(1.0, abs=1e-9)
        assert abs(100 * v.probs[0] - e.bust_pct) <= 0.05 + 1e-9         # stored Bust % is rounded to 0.1
        assert v.upside == pytest.approx(e.fv_if_works, abs=1e-9)
        assert v.p25_war <= v.p75_war <= v.p90_war
        assert v.panel["likely_range"] == [round(v.p25_war, 1) + 0.0, round(v.p75_war, 1) + 0.0]


def test_every_path_agrees_on_the_synthetic_league(synthetic_league):
    _check_paths("synthetic", synthetic_league, odds=False)


def test_a_starter_prospect_re_priced_as_a_reliever_uses_the_reliever_distribution(synthetic_league):
    # The depth chart re-prices a starting-pitcher prospect as a reliever (service.evaluate, bucket override RP). Since
    # step 5 prices pitcher prospects at their distribution's WAR, the what-if must rebuild the distribution on the
    # reliever spine; pricing the starter's distribution under the RP bucket would value him as a starter.
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data.db import get_connection
    from statsplusplus.data.evaluation_run import _pitcher_prospect_dist, build_env, load_player_inputs
    from statsplusplus.evaluation import service

    pid = _sample(synthetic_league / "league.db", synthetic_league, odds=False)["pitcher prospect SP"][0]
    ectx = load_evaluation_context(synthetic_league)
    conn = get_connection(synthetic_league)
    try:
        as_sp = service.evaluate(conn, [pid], ectx)[pid]
        as_rp = service.evaluate(conn, [pid], ectx, service.Overrides(bucket="RP"))[pid]
        env = build_env(conn, ectx)
        inp = load_player_inputs(conn, env.role_map, [pid], with_history=True, use_custom_scores=env.use_custom_scores,
                                 ratings_scale=ectx.ratings_scale)[0]
        sp_dist = _pitcher_prospect_dist(ectx, env, inp)
        rp_dist = _pitcher_prospect_dist(ectx, env, inp, bucket="RP")
    finally:
        conn.close()
    assert as_sp.bucket == "SP" and as_rp.bucket == "RP"
    assert rp_dist.mean_war < sp_dist.mean_war
    assert abs(as_sp.peak_war - sp_dist.mean_war) < 0.05
    assert abs(as_rp.peak_war - rp_dist.mean_war) < 0.05


def test_a_pitcher_re_priced_in_his_own_role_equals_the_stored_path(synthetic_league):
    # The team page's depth chart re-prices pitchers one at a time (service.evaluate with a bucket override), building
    # only the gap-band path tables it reads (finalization STATUS 3zz). In the pitcher's own evaluation bucket that
    # re-pricing must reproduce the batch's stored year path (war_rate, war, surplus) exactly.
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data import evaluation_store as store
    from statsplusplus.data.db import get_connection
    from dataclasses import astuple
    # (The synthetic league stores no gap cells; the lazily built gap-band tables are checked against direct builds in
    # tests/evaluation/test_gap_cells.py.)
    from statsplusplus.evaluation import service

    sample = _sample(synthetic_league / "league.db", synthetic_league, odds=False)
    pids = [p for k in ("pitcher prospect SP", "pitcher prospect RP", "young established SP", "established RP")
            for p in sample.get(k, [])]
    ectx = load_evaluation_context(synthetic_league)
    conn = get_connection(synthetic_league)
    try:
        assert pids
        for pid in pids:
            bucket = store.stored_bucket(conn, pid)
            ev = service.evaluate(conn, [pid], ectx, service.Overrides(bucket=bucket))[pid]
            stored = store.get_path(conn, pid)
            assert stored, pid
            assert [astuple(y) for y in stored] == [astuple(y) for y in ev.path], pid
    finally:
        conn.close()


def test_a_pitcher_prospect_s_outcome_panel_reads_the_stored_distribution(synthetic_league):
    # Pitcher evaluation step 8: the batch stores each pitcher prospect's distribution (player_outcome_points) and the
    # outcome panel reads it, never rebuilding it live; Bust and Star are the stored grade's percentages. Without a
    # stored row there is no panel (the legacy career-outcome engine is retired).
    import json
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data.db import get_connection
    from statsplusplus.data.evaluation_run import _pitcher_prospect_dist, build_env, load_player_inputs
    from statsplusplus.evaluation import service
    from statsplusplus.evaluation.constants import OUTCOME_POINTS_N

    sample = _sample(synthetic_league / "league.db", synthetic_league, odds=False)
    pid = sample["pitcher prospect SP"][0]
    est = sample["established RP"][0]
    ectx = load_evaluation_context(synthetic_league)
    conn = get_connection(synthetic_league)
    try:
        row = conn.execute("SELECT floor_war, ceiling_war, points FROM player_outcome_points WHERE player_id=?",
                           (pid,)).fetchone()
        pe = conn.execute("SELECT bust_pct, star_pct FROM player_evaluation WHERE player_id=?", (pid,)).fetchone()
        env = build_env(conn, ectx)
        inp = load_player_inputs(conn, env.role_map, [pid], with_history=True, use_custom_scores=env.use_custom_scores,
                                 ratings_scale=ectx.ratings_scale)[0]
        dist = _pitcher_prospect_dist(ectx, env, inp)
        oc = service.outcome_display(conn, ectx, pid, fv=None, age=None, level=None, bucket="SP")
        none_est = service.outcome_display(conn, ectx, est, fv=None, age=None, level=None, bucket="RP")
        assert conn.execute("SELECT COUNT(*) FROM player_outcome_points WHERE player_id=?", (est,)).fetchone()[0] == 0
        conn.execute("SAVEPOINT s")
        conn.execute("DELETE FROM player_outcome_view WHERE player_id=?", (pid,))   # the panel reads the stored view (§5m)
        none_gone = service.outcome_display(conn, ectx, pid, fv=None, age=None, level=None, bucket="SP")
        note_gone = service.odds_refresh_note(conn, pid)
        conn.execute("ROLLBACK TO s")
        note_kept = service.odds_refresh_note(conn, pid)
    finally:
        conn.close()
    pts = json.loads(row[2])
    assert len(pts) == OUTCOME_POINTS_N and pts == sorted(pts)
    assert row[0] == pytest.approx(dist.floor_war, abs=1e-9) and row[1] == pytest.approx(dist.ceiling_war, abs=1e-9)
    assert sum(pts) / len(pts) == pytest.approx(dist.mean_war, abs=0.05)
    assert oc is not None and oc["bust"] == pytest.approx(pe[0] / 100.0, abs=1e-3)
    assert oc["thresholds"]["Star"] == pytest.approx(pe[1] / 100.0, abs=1e-3)
    assert none_est is None and none_gone is None
    # Step 8 review / §5m: a graded prospect without a stored outcome view says why there are no odds.
    assert note_gone == "Run a refresh to compute odds" and note_kept is None


def test_projection_views_read_the_stored_detail_and_degrade_without_it(synthetic_league):
    """finalization §6z: the batch stores each distribution's projection views; the player page draws the bell, the
    tool rails, the fan chart, the one Outlook panel and the comps from them (the 1-in-10 point is the stored Upside path,
    the middle is the stored median, comp WAR targets are the distribution's WAR there); an established player gets the
    bell with Now only and one Outlook line; without a stored view the page shows today's values only."""
    from statsplusplus.data import evaluation_store as store
    from statsplusplus.data.db import get_connection
    from statsplusplus.config.evaluation_context import load_evaluation_context
    from statsplusplus.data.evaluation_run import _pitcher_prospect_dist, build_env, load_player_inputs
    os.environ["STATSPP_LEAGUE"] = synthetic_league.name
    sample = _sample(synthetic_league / "league.db", synthetic_league, odds=False)
    from statsplusplus.data import fv_calc
    from tests.evaluation.test_outcome_dist import ANCHOR, MAPPING
    pit, est = sample["pitcher prospect SP"][0], sample["young MLB"][0]
    # The synthetic league has no hitter run-space calibration (hitters graded on the legacy path, no distribution):
    # give it the eMLB-shaped one for this test, re-run the batch, and restore both afterwards.
    tw_path = synthetic_league / "config" / "tool_weights.json"
    tw_saved = tw_path.read_text()
    tw = json.loads(tw_saved)
    tw["run_space"] = dict(tw.get("run_space") or {}, comp_mapping=MAPPING, anchor=ANCHOR)
    tw_path.write_text(json.dumps(tw))
    fv_calc.run(synthetic_league)
    try:
        _projection_checks(synthetic_league, store, get_connection, load_evaluation_context, _pitcher_prospect_dist,
                           build_env, load_player_inputs, pit, est)
    finally:
        tw_path.write_text(tw_saved)
        fv_calc.run(synthetic_league)


def _snapshot(conn) -> dict:
    return {t: conn.execute(f"SELECT * FROM {t} ORDER BY 1, 2, 3").fetchall()
            for t in ("player_evaluation", "player_value_path", "player_outcome_points")}


def _developing_checks(synthetic_league, store, get_connection, flask_app, player_queries, ppage):
    """finalization §6z5: a player with no FV (more than 130 AB or 50 IP) who still has tools to develop gets the stored
    projection view; he gets no FV, and no stored evaluation, value-path or outcome-point value moves."""
    from unittest import mock
    from statsplusplus.data import evaluation_run, fv_calc
    conn = get_connection(synthetic_league)
    with_view = _snapshot(conn)
    views = {pid: store.get_outcome_view(conn, pid) for pid in (302, 305)}
    fv = {pid: conn.execute("SELECT fv, fv_continuous, bust_pct FROM player_evaluation WHERE player_id=?", (pid,)).fetchone()
          for pid in (302, 305)}
    in_prospect_view = conn.execute("SELECT COUNT(*) FROM prospect_fv WHERE player_id IN (302, 305)").fetchone()[0]
    conn.close()
    assert in_prospect_view == 0 and all(f[0] is None and not f[1] and f[2] is None for f in fv.values())
    assert views[302].detail["kind"] == "hitter" and views[305].detail["kind"] == "pitcher"
    assert set(views[305].detail["pitches"]) == {"fst", "sld"}
    for row in views[305].detail["pitches"].values():                              # monotone, never above potential
        v75, v25, v10 = row["v"]
        assert row["cur"] <= v75 <= v25 <= v10 <= row["pot"] + 1e-9
    with flask_app.test_request_context("/player/305"):
        flask_app.preprocess_request()
        page = player_queries.get_player(305)
    assert not page["projected"] and page["outlook"] is None and page["outlook_line"]
    assert page["tool_proj"] and {"pitch:fst", "pitch:sld"} <= set(page["tool_proj"])
    assert page["fan"] and page["fan"]["prospect"] and page["outcome_chart"] and page["outcome_chart"]["current"]
    assert ppage["tool_proj"]
    # the same batch without the display pass: every stored evaluation value is the same
    with mock.patch.object(evaluation_run, "_display_pass", lambda *a, **k: None):
        fv_calc.run(synthetic_league)
    conn = get_connection(synthetic_league)
    without = _snapshot(conn)
    gone = [pid for pid in (302, 305) if store.get_outcome_view(conn, pid) is None]
    conn.close()
    assert gone == [302, 305]
    assert without == with_view
    fv_calc.run(synthetic_league)
    # vs L / R (§6z5): per-hand ratings keep the earlier faint potential bars, no rails and no hover odds; the overall
    # table keeps its rails.
    conn = get_connection(synthetic_league)
    conn.execute("UPDATE ratings SET cntct_l=40, cntct_r=45, gap_l=40, gap_r=45, pow_l=40, pow_r=45, eye_l=40, eye_r=45, "
                 "ks_l=40, ks_r=45 WHERE player_id=302")
    conn.commit()
    conn.close()
    html = flask_app.test_client().get("/player/302").get_data(as_text=True)
    split = html.split('<table class="grade-table split-lr"', 1)[1].split("</table>", 1)[0]
    assert split.count('class="grade-pot"') == 10 and "tp-row" not in split and "tp-seg" not in split
    assert 'class="grade tp-row"' in html.split('<table class="grade-table split-overall">', 1)[1].split("</table>", 1)[0]


def _projection_checks(synthetic_league, store, get_connection, load_evaluation_context, _pitcher_prospect_dist,
                       build_env, load_player_inputs, pit, est):
    conn = get_connection(synthetic_league)
    hit = conn.execute("SELECT player_id FROM evaluated_player WHERE bust_pct IS NOT NULL AND bucket NOT IN ('SP','RP') "
                       "AND level != 'MLB' ORDER BY player_id LIMIT 1").fetchone()[0]
    views = store.get_outcome_views(conn, [hit, pit])
    hv, pv_ = store.get_outcome_view(conn, hit), store.get_outcome_view(conn, pit)
    ectx = load_evaluation_context(synthetic_league)
    env = build_env(conn, ectx)
    inp = load_player_inputs(conn, env.role_map, [pit], with_history=True, use_custom_scores=env.use_custom_scores,
                             ratings_scale=ectx.ratings_scale)[0]
    pdist = _pitcher_prospect_dist(ectx, env, inp)
    conn.close()
    assert views[hit].detail is None                 # the list reader leaves the projection out
    for v, kind in ((hv, "hitter"), (pv_, "pitcher")):
        d = v.detail
        assert d is not None and d["kind"] == kind
        assert d["peak_war"][4] == pytest.approx(v.p90_war, abs=1e-9)              # the 1-in-10 point = the Upside path
        assert d["peak_war"][1] == pytest.approx(v.p25_war, abs=1e-9)
        assert d["peak_war"][3] == pytest.approx(v.p75_war, abs=1e-9)
        assert d["years"][-1]["war"] == d["peak_war"] and d["pot_grade"] is not None
    assert pv_.detail["peak_war"][2] == pytest.approx(pdist.quantile(0.5), abs=1e-9)   # the middle = the stored median
    assert set(pv_.detail["tools"]) == {"stuff", "movement", "control"}

    from app import app as flask_app
    import player_queries
    client = flask_app.test_client()
    with flask_app.test_request_context(f"/player/{hit}"):
        flask_app.preprocess_request()
        page = player_queries.get_player(hit)
        epage = player_queries.get_player(est)
        ppage = player_queries.get_player(pit)
    assert page["projected"] and page["tool_proj"] and page["fan"]["prospect"] and page["outlook"]
    assert page["bell"] is None or page["bell"]["prospect"]
    comps = page["prospect_comps"]
    if comps:
        for pick, q in zip(comps["picks"], (0.9, 0.5, 0.25)):
            assert pick["war"] == pytest.approx(round(hv.detail["peak_war"][hv.detail["qs"].index(q)], 2))
    assert ppage["projected"] and set(ppage["tool_proj"]) <= {"stuff", "movement", "control", "pitch:fst", "pitch:sld"} and ppage["tool_proj"]
    assert not epage["projected"] and epage["outlook"] is None            # no FV: the Outlook panel stays one line
    assert bool(epage["tool_proj"]) == bool(store.get_outcome_view(get_connection(synthetic_league), est).detail)
    assert epage["outlook_line"] and epage["outlook_line"].startswith("Projects about ")
    _developing_checks(synthetic_league, store, get_connection, flask_app, player_queries, ppage)
    html = client.get(f"/player/{hit}").get_data(as_text=True)
    for want in ("grade tp-row\"", "fan-chart", "ol-panel", 'class="label">Comp</span>', "What he could become"):
        assert want in html, want
    for gone in ("Career Outcome Probabilities", "FV Outcomes", "Ceiling Profile", "Comp / Ceil", "Ceil vs POT"):
        assert gone not in html, gone
    ehtml = client.get(f"/player/{est}").get_data(as_text=True)
    # a developing player without an FV (§6z5) has rails when the batch stored a detail for him; his Outlook stays one line
    assert ("grade tp-row\"" in ehtml) == bool(epage["tool_proj"]) and "Projects about " in ehtml and "Seasons ahead" in ehtml

    # Without a stored projection view (a league evaluated before §6z): today's values only, nothing breaks.
    conn = get_connection(synthetic_league)
    conn.execute("UPDATE player_outcome_view SET detail = NULL")
    conn.commit()
    conn.close()
    try:
        html = client.get(f"/player/{hit}").get_data(as_text=True)
        with flask_app.test_request_context(f"/player/{hit}"):
            flask_app.preprocess_request()
            page = player_queries.get_player(hit)
        assert "grade tp-row\"" not in html and not page["projected"] and page["prospect_comps"] is None
        assert page["outlook"] is not None and page["outlook"]["pot"] is None and "ol-panel" in html
        assert page["fan"] is None or not page["fan"]["prospect"]
    finally:
        from statsplusplus.data import fv_calc
        fv_calc.run(synthetic_league)       # the outer finally restores the calibration and re-runs the batch again
