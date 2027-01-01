"""Tests for P3 quick-fix batch: chip tooltip Bust guard, learning-pitch hover,
PBABIP plain grade bar, trade WAR divergence flags, and web refresh up-to-date / --force.
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import jinja2
import pytest

from _fixture_league import build_fixture, remove_fixture, MLB_HITTER_ID, MLB_SP_ID
from statsplusplus.evaluation.outcome_view import chip, likely_run, most_likely
from statsplusplus.evaluation.player_views import tool_projections, unprojected_pitch
from statsplusplus.models.outcome import OutcomeView
from statsplusplus.presentation import war_divergence_flags

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "web" / "templates"


# ---------------------------------------------------------------------------
# 1. Chip tooltip: never label "Bust" as "Most likely grade"
# ---------------------------------------------------------------------------


def test_chip_never_labels_bust_as_most_likely_grade():
    # Bust is tallest (55%), non-Bust buckets exist
    probs_bust = (0.55, 0.15, 0.15, 0.10, 0.05, 0.0, 0.0)
    first, last, share = likely_run(probs_bust)
    v_bust = OutcomeView(probs_bust, first, last, share, most_likely(probs_bust), 0.1, 0.9, 1.8, 45.0, {})
    c_bust = chip(v_bust, 38.0, 40)
    assert c_bust["most_likely"] is None

    # Non-Bust tallest (50 bucket = 40%)
    probs_50 = (0.10, 0.10, 0.15, 0.40, 0.15, 0.10, 0.0)
    f2, l2, s2 = likely_run(probs_50)
    v_50 = OutcomeView(probs_50, f2, l2, s2, most_likely(probs_50), 1.5, 2.5, 3.5, 58.0, {})
    c_50 = chip(v_50, 50.0, 50)
    assert c_50["most_likely"] == "50"

    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TEMPLATES)), autoescape=True)
    macros = env.get_template("_prospect_macros.html").module

    html_bust = str(macros.chip({"chip": c_bust}))
    assert "Most likely grade" not in html_bust
    assert "Bust: 55%" in html_bust

    html_50 = str(macros.chip({"chip": c_50}))
    assert "Most likely grade: 50" in html_50
    assert "Bust: 10%" in html_50


# ---------------------------------------------------------------------------
# 2. Unprojected learning pitches (<= 25 current, pot > cur)
# ---------------------------------------------------------------------------


def test_learning_pitch_emits_plain_hover_without_rail_segments():
    detail = {
        "kind": "pitcher",
        "movement_tool": "movement",
        "tools": {},
        "pitches": {
            "fst": {"share": [0.25, 0.60, 0.90], "share50": 0.45},
        },
    }
    tools = {
        "pitch:fst": (45, 65),
        "pitch:chg": (20, 55),  # learning pitch: cur <= 25, pot > cur
        "pitch:sld": (25, 55),  # boundary: cur == PITCH_MIN_CUR (25), pot > cur
        "pitch:splt": (20, 35), # low-pot learning pitch: cur <= 25, pot > cur
        "pitch:crv": (20, 20),  # no gap: should NOT be labeled unprojected new pitch
    }
    proj = tool_projections(detail, tools)
    assert proj["pitch:fst"]["segments"]  # normal projected pitch keeps segments
    for k in ("pitch:chg", "pitch:sld", "pitch:splt"):
        assert k in proj
        assert proj[k]["segments"] == []
        assert proj[k]["notch"] is None
        assert "new pitch, not projected yet" in proj[k]["hover"]
    assert "pitch:crv" not in proj
    assert tool_projections(None, tools) == {}


@pytest.mark.real_web
def test_player_page_renders_learning_pitch_hover_and_plain_pbabip_bar():
    """End-to-end HTML check on /player/<MLB_SP_ID>:
    - A 20/55 learning pitch renders data-hover='...new pitch, not projected yet...' with zero .tp-seg spans.
    - BABIP Allow renders as a plain grade bar (no tp-row class) when present, and omits cleanly when absent.
    """
    web_dir = str(ROOT / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)

    slug = "_player_p3_html"
    league_dir = build_fixture(slug, True)
    prev = os.environ.get("STATSPP_LEAGUE")
    try:
        conn = sqlite3.connect(league_dir / "league.db")
        # Give MLB_SP_ID a 20/55 learning changeup and a PBABIP rating
        conn.execute(
            "UPDATE ratings SET chg=20, pot_chg=55, pbabip=50, pot_pbabip=55 WHERE player_id=?",
            (MLB_SP_ID,),
        )
        conn.commit()
        conn.close()

        os.environ["STATSPP_LEAGUE"] = slug
        import app as web_app
        import queries

        web_app.app.config["TESTING"] = True
        client_web = web_app.app.test_client()

        orig_get_player = queries.get_player

        def _with_learning_pitch_proj(pid, *args, **kwargs):
            data = orig_get_player(pid, *args, **kwargs)
            data["tool_proj"] = {
                **data.get("tool_proj", {}),
                "pitch:chg": unprojected_pitch(20, 55),
                "pbabip": unprojected_pitch(50, 55),  # prove template ignores tp for pbabip
            }
            return data

        with patch.object(queries, "get_player", side_effect=_with_learning_pitch_proj):
            resp = client_web.get(f"/player/{MLB_SP_ID}")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)

        import re
        chg_match = re.search(r"<tr><td>Changeup</td>.*?</tr>", html, re.S)
        assert chg_match, "Changeup row missing from pitcher page"
        assert "new pitch, not projected yet" in chg_match.group(0)
        assert "tp-row" in chg_match.group(0)
        assert "tp-seg" not in chg_match.group(0)

        babip_match = re.search(r"<tr[^>]*><td>BABIP Allow</td>.*?</tr>", html, re.S)
        assert babip_match, "BABIP Allow row missing when pbabip present"
        assert "tp-row" not in babip_match.group(0)
        assert "grade-track" in babip_match.group(0)

        # Clear pbabip and confirm clean rendering without BABIP Allow
        conn = sqlite3.connect(league_dir / "league.db")
        conn.execute("UPDATE ratings SET pbabip=NULL, pot_pbabip=NULL WHERE player_id=?", (MLB_SP_ID,))
        conn.commit()
        conn.close()

        resp2 = client_web.get(f"/player/{MLB_SP_ID}")
        assert resp2.status_code == 200
        html2 = resp2.get_data(as_text=True)
        assert "<td>BABIP Allow</td>" not in html2
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)


# ---------------------------------------------------------------------------
# 4. Trade calculator (CLI & web) stat-vs-ratings WAR divergence flags
# ---------------------------------------------------------------------------


def test_war_divergence_flags_thresholds_and_missing():
    assert war_divergence_flags(2.0, 3.6) == ["Stats +1.6 WAR above ratings"]
    assert war_divergence_flags(4.0, 2.2) == ["Stats -1.8 WAR below ratings"]
    assert war_divergence_flags(2.0, 3.5) == []   # exactly 1.5 -> not > 1.5
    assert war_divergence_flags(2.0, 0.5) == []   # exactly -1.5 -> not > 1.5
    assert war_divergence_flags(2.0, 2.5) == []
    assert war_divergence_flags(2.0, None) == []
    assert war_divergence_flags(None, 3.0) == []


@pytest.mark.real_web
def test_trade_web_and_cli_populate_war_divergence_flags():
    web_dir = str(ROOT / "web")
    scripts_dir = str(ROOT / "scripts")
    for d in (web_dir, scripts_dir):
        if d not in sys.path:
            sys.path.insert(0, d)

    slug = "_trade_flags"
    league_dir = build_fixture(slug, True)
    prev = os.environ.get("STATSPP_LEAGUE")
    try:
        conn = sqlite3.connect(league_dir / "league.db")
        # Set MLB_HITTER_ID to stat_war >> tool_war (+2.4 WAR) and MLB_SP_ID to equal (0.0 diff)
        conn.execute(
            "UPDATE player_evaluation SET tool_war=1.5, stat_war=3.9, stat_confidence=0.90 "
            "WHERE player_id=?",
            (MLB_HITTER_ID,),
        )
        conn.execute(
            "UPDATE player_evaluation SET tool_war=3.0, stat_war=NULL, stat_confidence=0.90 "
            "WHERE player_id=?",
            (MLB_SP_ID,),
        )
        conn.commit()
        conn.close()

        os.environ["STATSPP_LEAGUE"] = slug
        import app as web_app
        import trade_queries

        with web_app.app.test_request_context("/league"):
            web_app.app.preprocess_request()
            res_hit = trade_queries.get_trade_value(MLB_HITTER_ID)
            res_sp = trade_queries.get_trade_value(MLB_SP_ID)

        assert res_hit is not None
        assert res_hit["flags"] == ["Stats +2.4 WAR above ratings"]
        assert res_sp is not None
        assert res_sp["flags"] == []

        # CLI path (scripts/trade_calculator.py)
        import importlib
        import trade_calculator
        importlib.reload(trade_calculator)
        cli_hit = trade_calculator.value_player({"player_id": MLB_HITTER_ID})
        cli_sp = trade_calculator.value_player({"player_id": MLB_SP_ID})
        assert cli_hit["data"]["flags"] == ["Stats +2.4 WAR above ratings"]
        assert cli_sp["data"]["flags"] == []

        # CLI what-if override path (scripts/trade_calculator.py:176)
        from types import SimpleNamespace
        fake_ev = SimpleNamespace(
            surplus=5_000_000, fv=50, stat_confidence=0.90, bucket="CF",
            level="1", years_control=3, tool_war=4.0, stat_war=2.0,
        )
        with patch("statsplusplus.evaluation.service.evaluate", return_value={MLB_HITTER_ID: fake_ev}):
            cli_whatif = trade_calculator.value_player({"player_id": MLB_HITTER_ID, "age": 27})
        assert cli_whatif["data"]["flags"] == ["Stats -2.0 WAR below ratings"]
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)


# ---------------------------------------------------------------------------
# 5. Web /refresh: "Already up to date" status and optional --force forwarding
# ---------------------------------------------------------------------------


@pytest.mark.real_web
def test_web_refresh_forwards_force_flag_and_reports_already_up_to_date():
    web_dir = str(ROOT / "web")
    if web_dir not in sys.path:
        sys.path.insert(0, web_dir)

    slug = "_refresh_force"
    league_dir = build_fixture(slug, True)
    prev = os.environ.get("STATSPP_LEAGUE")
    try:
        os.environ["STATSPP_LEAGUE"] = slug
        import api_routes
        import app as web_app

        captured_cmds: list[list[str]] = []

        def _make_fake_run(stdout_text: str):
            def _fake_run(cmd, **_kwargs):
                captured_cmds.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, stdout=stdout_text, stderr="")
            return _fake_run

        # Direct _run_refresh: skipped ("Already up to date") without --force
        api_routes._refresh_lock.acquire()
        with patch.object(api_routes.subprocess, "run", side_effect=_make_fake_run(
            "Already up to date (game date 2033-07-01). Use --force to re-pull.\n"
        )):
            api_routes._run_refresh(slug, league_dir, "smoke", token="t", force=False)
        assert "--force" not in captured_cmds[-1]
        assert api_routes._refresh_status["result"] == "ok"
        assert api_routes._refresh_status["up_to_date"] is True
        assert "Already up to date" in api_routes._refresh_status["message"]

        # Direct _run_refresh: forced re-pull passes --force and reports Refreshed
        api_routes._refresh_lock.acquire()
        with patch.object(api_routes.subprocess, "run", side_effect=_make_fake_run("Refresh complete\n")):
            api_routes._run_refresh(slug, league_dir, "smoke", token="t", force=True)
        assert "--force" in captured_cmds[-1]
        assert api_routes._refresh_status["result"] == "ok"
        assert api_routes._refresh_status["up_to_date"] is False
        assert "Refreshed to 2033-07-01" in api_routes._refresh_status["message"]

        # Route POST /refresh forwards force iff JSON force is strictly True
        web_app.app.config["TESTING"] = True
        client_web = web_app.app.test_client()
        started_kwargs: list[dict] = []

        class _FakeThread:
            def __init__(self, target=None, args=(), kwargs=None, daemon=True):
                started_kwargs.append(dict(kwargs or {}))
            def start(self):
                api_routes._refresh_status["running"] = False
                api_routes._refresh_lock.release()

        with patch.object(api_routes.threading, "Thread", _FakeThread):
            r_default = client_web.post("/refresh")
            assert r_default.status_code == 200 and r_default.get_json()["force"] is False
            assert started_kwargs[-1]["force"] is False

            r_false = client_web.post("/refresh", json={"force": False})
            assert r_false.status_code == 200 and r_false.get_json()["force"] is False
            assert started_kwargs[-1]["force"] is False

            r_str = client_web.post("/refresh", json={"force": "true"})
            assert r_str.status_code == 200 and r_str.get_json()["force"] is False
            assert started_kwargs[-1]["force"] is False

            r_true = client_web.post("/refresh", json={"force": True})
            assert r_true.status_code == 200 and r_true.get_json()["force"] is True
            assert started_kwargs[-1]["force"] is True

            # Non-dict JSON body must not crash or leak _refresh_lock
            r_list = client_web.post("/refresh", json=["force"])
            assert r_list.status_code == 200 and r_list.get_json()["force"] is False
            assert started_kwargs[-1]["force"] is False
            assert not api_routes._refresh_lock.locked()
    finally:
        if prev is None:
            os.environ.pop("STATSPP_LEAGUE", None)
        else:
            os.environ["STATSPP_LEAGUE"] = prev
        remove_fixture(slug)
