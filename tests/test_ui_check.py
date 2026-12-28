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
    import _fixture_league as fx
    assert ui.SMOKE_ROUTES == [
        "/", "/league", "/team/1", "/team/1/minors", "/player/100",
        "/offseason", "/settings", "/changelog",
    ]
    assert f"/team/{fx.TEAM_ID}" in ui.SMOKE_ROUTES
    assert f"/player/{fx.MLB_HITTER_ID}" in ui.SMOKE_ROUTES


def test_viewports_and_overflow_policy():
    assert ui.VIEWPORTS == {"desktop": (1280, 800), "narrow": (390, 844)}
    assert ui.OVERFLOW_FAILS == {"desktop"}   # narrow is a warning until pages are clean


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
    for required in ("name: test (py${{ matrix.python-version }})",
                     "name: docs drift (check_docs)", "name: mypy"):
        assert text.count(required) == 1
    # Playwright must stay out of the dependency files (owner decision).
    pyproject = (_ROOT / "pyproject.toml").read_text(encoding="utf-8").lower()
    assert "playwright" not in pyproject
