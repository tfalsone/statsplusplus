"""Hermetic tests for scripts/ui_check.py (testing pipeline Stage 3).

Covers the pure logic only (baseline comparison, overflow math, static-URL
detection, route list, skip/missing-playwright behavior). The browser sweep
itself runs in the CI job `UI sweep (Playwright)`; Playwright is not a project
dependency, so nothing here imports it.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("ui_check", _ROOT / "scripts" / "ui_check.py")
assert _SPEC and _SPEC.loader
ui = importlib.util.module_from_spec(_SPEC)
sys.modules["ui_check"] = ui
_SPEC.loader.exec_module(ui)


# --- overflow math -----------------------------------------------------------

@pytest.mark.parametrize("scroll,client,expected", [
    (1280, 1280, False),
    (1281, 1280, False),   # 1px rounding tolerance
    (1282, 1280, True),
    (844, 390, True),
])
def test_horizontal_overflow(scroll, client, expected):
    assert ui.has_horizontal_overflow(scroll, client) is expected


# --- static URL detection ----------------------------------------------------

@pytest.mark.parametrize("url,expected", [
    ("http://127.0.0.1:5055/static/style.css", True),
    ("http://127.0.0.1:5055/static/sort.js?v=3", True),
    ("http://127.0.0.1:5055/api/log", False),
    ("http://127.0.0.1:5055/player/100?next=/static/x", False),
    ("http://127.0.0.1:5055", False),
])
def test_is_static_url(url, expected):
    assert ui.is_static_url(url) is expected


# --- axe summary + ratchet ---------------------------------------------------

def _viol(rule, impact, n):
    return {"id": rule, "impact": impact, "nodes": [{}] * n}


def test_summarize_axe_keeps_only_critical_and_serious_and_sums_nodes():
    out = ui.summarize_axe([
        _viol("color-contrast", "serious", 3),
        _viol("color-contrast", "serious", 2),
        _viol("label", "critical", 1),
        _viol("region", "moderate", 9),
        _viol("heading-order", "minor", 4),
    ])
    assert out == {"color-contrast": 5, "label": 1}


def test_compare_axe_flags_only_new_or_larger():
    baseline = {"/a": {"color-contrast": 5}, "/b": {}}
    current = {
        "/a": {"color-contrast": 6, "label": 1},   # more nodes + a new rule
        "/b": {},
        "/c": {"select-name": 2},                  # route not in baseline
    }
    new = ui.compare_axe(current, baseline)
    assert new == [
        "/a: axe 'color-contrast' 6 node(s) (baseline 5)",
        "/a: axe 'label' 1 node(s) (baseline 0)",
        "/c: axe 'select-name' 2 node(s) (baseline 0)",
    ]


def test_compare_axe_improvements_and_equal_pass():
    baseline = {"/a": {"color-contrast": 5, "label": 2}}
    assert ui.compare_axe({"/a": {"color-contrast": 5}}, baseline) == []
    assert ui.compare_axe({"/a": {"color-contrast": 1}}, baseline) == []
    assert ui.compare_axe({}, baseline) == []


def test_split_known_only_new_keys_fail():
    failures = [
        ("/league [desktop] pageerror", "boom"),
        ("/team/1 [desktop] console", "new error"),
    ]
    new, old = ui.split_known(failures, ["/league [desktop] pageerror"])
    assert new == ["new error"]
    assert old == ["boom"]


def test_format_baseline_roundtrips_and_is_stable():
    text = ui.format_baseline("4.10.2", {"/b": {"z": 1, "a": 2}, "/a": {}}, ["y", "x", "x"])
    doc = json.loads(text)
    assert list(doc["routes"]) == ["/a", "/b"]
    assert list(doc["routes"]["/b"]) == ["a", "z"]
    assert doc["known_issues"] == ["x", "y"]
    assert text.endswith("\n")


# --- committed config sanity --------------------------------------------------

def test_committed_baseline_is_valid_and_covers_every_route():
    doc = json.loads(ui.BASELINE_PATH.read_text(encoding="utf-8"))
    assert doc["axe_core"] == ui.AXE_VERSION
    assert set(doc["routes"]) == set(ui.SMOKE_ROUTES)
    for rules in doc["routes"].values():
        assert all(isinstance(n, int) and n > 0 for n in rules.values())


def test_smoke_routes_match_profile_and_fixture_ids():
    """SMOKE_ROUTES must equal the core smoke list in docs/frontend_guide.md (read from the
    file, not a copy of the constant) and use ids that exist in the fixture league."""
    import re

    import _fixture_league as fx
    guide = (_ROOT / "docs" / "frontend_guide.md").read_text(encoding="utf-8")
    line = next(ln for ln in guide.splitlines() if "core smoke routes" in ln)
    listed = re.findall(r"`(/[^`\s]*)`", line.split("core smoke routes", 1)[1])
    assert listed, "could not parse the smoke route list from frontend_guide.md"
    assert ui.SMOKE_ROUTES == listed
    assert f"/team/{fx.TEAM_ID}" in ui.SMOKE_ROUTES
    assert f"/team/{fx.TEAM_ID}/minors" in ui.SMOKE_ROUTES
    assert f"/player/{fx.MLB_HITTER_ID}" in ui.SMOKE_ROUTES


def test_viewports_and_overflow_policy():
    assert ui.VIEWPORTS == {"desktop": (1280, 800), "narrow": (390, 844)}
    assert ui.OVERFLOW_FAILS == {"desktop", "narrow"}   # narrow is ratcheted against known issues


# --- message keys and baseline recording rules ---------------------------------

def test_message_key_differs_per_message_and_is_stable():
    a = ui.message_key("pageerror", "TypeError: x is null")
    assert a == ui.message_key("pageerror", "TypeError: x is null")
    assert a != ui.message_key("pageerror", "ReferenceError: y")
    assert a.startswith("pageerror:") and len(a.split(":")[1]) == 8


def test_different_pageerror_on_known_route_is_new():
    known = [f"/league [desktop] {ui.message_key('pageerror', 'old')}"]
    failures = [(f"/league [desktop] {ui.message_key('pageerror', 'other')}", "other")]
    assert ui.split_known(failures, known) == (["other"], [])


def test_failure_kind_parses_hashed_and_plain_keys():
    assert ui.failure_kind("/team/1 [narrow] overflow") == "overflow"
    assert ui.failure_kind("/a [desktop] console:0123abcd") == "console"
    assert ui.failure_kind("/a [desktop] http") == "http"


def test_unrecordable_flags_http_exception_static():
    fs = [("/a [desktop] http", "m1"), ("/a [desktop] exception", "m2"),
          ("/a [desktop] static", "m3"), ("/a [desktop] overflow", "ok"),
          ("/a [desktop] pageerror:00000000", "ok"), ("/a [desktop] console:00000000", "ok")]
    assert ui.unrecordable(fs) == ["m1", "m2", "m3"]


# --- main() exit codes with a stubbed sweep --------------------------------------

@pytest.fixture
def stubbed(monkeypatch, tmp_path):
    """main() with all browser/server plumbing stubbed; returns a setter for the sweep result."""
    monkeypatch.delenv("UI_CHECK_SKIP", raising=False)
    monkeypatch.setitem(sys.modules, "playwright", object())
    monkeypatch.setattr(ui, "port_in_use", lambda base: False)
    monkeypatch.setattr(ui, "build_fixture", lambda d: None)
    monkeypatch.setattr(ui, "fetch_axe", lambda w: "")
    monkeypatch.setattr(ui, "start_server", lambda *a, **k: None)
    monkeypatch.setattr(ui, "wait_ready", lambda *a, **k: None)
    monkeypatch.setattr(ui, "stop_server", lambda p: None)
    baseline = tmp_path / "baseline.json"
    monkeypatch.setattr(ui, "BASELINE_PATH", baseline)
    state = {"failures": [], "axe": {}}
    monkeypatch.setattr(ui, "sweep", lambda base, js: (state["failures"], [], state["axe"]))
    return state, baseline


def _write_baseline(path, known, routes=None):
    path.write_text(ui.format_baseline(ui.AXE_VERSION, routes or {}, known), encoding="utf-8")


def test_main_fails_on_new_failure(stubbed, capsys):
    state, baseline = stubbed
    _write_baseline(baseline, [])
    state["failures"] = [("/a [desktop] http", "/a [desktop]: HTTP 500")]
    assert ui.main([]) == 1
    assert "HTTP 500" in capsys.readouterr().err


def test_main_fails_on_new_narrow_overflow_route(stubbed, capsys):
    state, baseline = stubbed
    _write_baseline(baseline, ["/league [narrow] overflow"])
    state["failures"] = [("/league [narrow] overflow", "known"), ("/settings [narrow] overflow", "new one")]
    assert ui.main([]) == 1
    captured = capsys.readouterr()
    assert "new one" in captured.err and "KNOWN: known" in captured.out
    assert "overflow [narrow]: 2/" in captured.out


def test_main_passes_when_only_known_issues(stubbed, capsys):
    state, baseline = stubbed
    _write_baseline(baseline, ["/league [narrow] overflow"], {"/league": {"label": 1}})
    state["failures"] = [("/league [narrow] overflow", "known")]
    state["axe"] = {"/league": {"label": 1}}
    assert ui.main([]) == 0
    assert "KNOWN: known" in capsys.readouterr().out


def test_main_fails_on_new_axe_violation(stubbed, capsys):
    state, baseline = stubbed
    _write_baseline(baseline, [], {"/league": {"label": 1}})
    state["axe"] = {"/league": {"label": 2}}
    assert ui.main([]) == 1
    assert "NEW axe violation" in capsys.readouterr().err


def test_main_fails_without_baseline(stubbed, capsys):
    assert ui.main([]) == 1
    assert "baseline missing" in capsys.readouterr().err


@pytest.mark.parametrize("kind", ["http", "exception", "static"])
def test_update_baseline_refuses_unrecordable_kinds(stubbed, capsys, kind):
    state, baseline = stubbed
    state["failures"] = [(f"/a [desktop] {kind}", f"/a [desktop]: {kind} broke"),
                         ("/a [desktop] overflow", "ov")]
    assert ui.main(["--update-baseline"]) == 1
    assert "REFUSED" in capsys.readouterr().err
    assert not baseline.exists()


def test_update_baseline_records_recordable_kinds(stubbed):
    state, baseline = stubbed
    key = f"/league [desktop] {ui.message_key('pageerror', 'boom')}"
    state["failures"] = [(key, "boom"), ("/league [narrow] overflow", "ov")]
    state["axe"] = {"/league": {"label": 1}}
    assert ui.main(["--update-baseline"]) == 0
    doc = json.loads(baseline.read_text(encoding="utf-8"))
    assert doc["known_issues"] == sorted([key, "/league [narrow] overflow"])
    assert doc["routes"] == {"/league": {"label": 1}}


def test_axe_integrity_constant_is_sha512():
    assert ui.AXE_INTEGRITY.startswith("sha512-") and len(ui.AXE_INTEGRITY) == 7 + 88


# --- CLI behavior without a browser -----------------------------------------

def test_skip_flag_exits_zero(capsys):
    assert ui.main(["--skip"]) == 0
    assert "SKIP" in capsys.readouterr().out


def test_skip_env_exits_zero(monkeypatch):
    monkeypatch.setenv("UI_CHECK_SKIP", "1")
    assert ui.main([]) == 0


def test_missing_playwright_fails_clearly(monkeypatch, capsys):
    monkeypatch.delenv("UI_CHECK_SKIP", raising=False)
    monkeypatch.setitem(sys.modules, "playwright", None)  # makes `import playwright` raise
    assert ui.main([]) == 2
    err = capsys.readouterr().err
    assert "playwright is not installed" in err and "--skip" in err


# --- workflow wiring ---------------------------------------------------------

def test_ci_workflow_adds_ui_job_without_touching_required_names():
    text = (_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "name: UI sweep (Playwright)" in text
    # A flaky browser job must never block a tagged release (release.yml verify = ci.yml).
    job = text[text.index("  ui-sweep:"):]
    assert "if: github.ref_type != 'tag'" in job
    assert "permissions:\n      contents: read" in job
    assert "continue-on-error" not in text
    for required in ("name: test (py${{ matrix.python-version }})",
                     "name: docs drift (check_docs)", "name: mypy"):
        assert text.count(required) == 1
    # Playwright must stay out of the dependency files (owner decision).
    pyproject = (_ROOT / "pyproject.toml").read_text(encoding="utf-8").lower()
    assert "playwright" not in pyproject


def test_the_sweep_fixture_has_plate_appearances_so_the_recent_form_panel_is_on_the_page():
    import _fixture_league as fx
    from statsplusplus.data import recent_form as rf
    from statsplusplus.data.db import get_connection
    slug = "_ui_seed_pa"
    league = fx.build_fixture(slug, True)
    try:
        fx.seed_plate_appearances(slug)
        conn = get_connection(league)
        try:
            hitter = rf.recent_form(conn, league, fx.MLB_HITTER_ID)
            starter = rf.recent_form(conn, league, fx.MLB_SP_ID)
        finally:
            conn.close()
        assert hitter["available"] and hitter["n"] == 260 and hitter["unit"] == "PA"
        assert starter["available"] and starter["n"] == 220 and starter["unit"] == "BF"
        assert "ui_seed_pa" not in "".join(ui.SMOKE_ROUTES)
    finally:
        fx.remove_fixture(slug)
