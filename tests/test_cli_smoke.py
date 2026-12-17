"""Smoke tests: every CLI tool runs against a fixture league.

Guards the class of bug found in the Session 80 refactor audit — tools that
crash (or silently return nothing) on leagues that don't surface OVR/POT
(e.g. PPL stores NULL ovr/pot; the app uses its own composite/ceiling instead).

Each tool is run as a subprocess with STATSPP_LEAGUE pointed at an on-disk
fixture league, exercising the real invocation path (module-level context
resolution + query execution) rather than a mocked internal function.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from _fixture_league import build_fixture, remove_fixture

BASE = Path(__file__).resolve().parent.parent

_SLUGS = {"_smoke_ovr": True, "_smoke_noovr": False}


@pytest.fixture(scope="module")
def fixture_leagues():
    """Build normal + OVR-less fixture leagues under data/; clean up after."""
    for slug, with_ovr in _SLUGS.items():
        build_fixture(slug, with_ovr)
    try:
        yield list(_SLUGS.keys())
    finally:
        for slug in _SLUGS:
            remove_fixture(slug)


# Tools that read the DB and should exit cleanly on any league.
_TOOLS = [
    ["standings.py"],
    ["team_needs.py"],
    ["trade_assets.py"],
    ["trade_targets.py", "--bucket", "SP"],
    ["free_agents.py"],
    ["free_agents.py", "--my-team"],
    ["prospect_query.py", "top", "--n", "5"],
    ["roster_analysis.py"],
    ["farm_analysis.py"],
    ["research/benchmark.py"],
    # Thin CLIs over the stored evaluation and evaluate(..., Overrides) (R8).
    ["contract_value.py", "100"],
    ["contract_value.py", "100", "--retention", "0.25"],
    ["prospect_value.py", "--player", "103"],
    ["prospect_value.py", "--player", "103", "--fv", "55", "--level", "AA"],
    # What-if path (an override without a bucket): main's regression case, now through evaluate(..., Overrides).
    ["trade_calculator.py", "--trade",
     '{"my_team_send": [{"player_id": 103, "fv": 50}], "my_team_receive": [{"player_id": 100}]}'],
    ["trade_calculator.py", "--trade",
     '{"my_team_send": [{"player_id": 100, "age": 30, "retention": 0.25}], "my_team_receive": [{"player_id": 103, "level": "AAA"}]}'],
]


def _run_tool(tool_args, slug):
    env = dict(os.environ)
    env["STATSPP_LEAGUE"] = slug
    return subprocess.run(
        [sys.executable, str(BASE / "scripts" / tool_args[0]), *tool_args[1:]],
        env=env, capture_output=True, text=True, timeout=120, cwd=str(BASE),
    )


@pytest.mark.parametrize("slug_key", list(_SLUGS))
def test_free_agents_min_war_reads_the_stored_peak_war(fixture_leagues, slug_key, monkeypatch):
    """Phase 5: --min-war filters on the stored projected peak WAR, not on surplus / $/WAR (surplus is not a WAR rate)."""
    import runpy
    from statsplusplus.config.league_context import get_data_dir
    from statsplusplus.data import evaluation_store as store
    from statsplusplus.data.db import get_connection
    monkeypatch.setenv("STATSPP_LEAGUE", slug_key)
    ns = runpy.run_path(str(BASE / "scripts" / "free_agents.py"), run_name="fa")
    everyone = ns["upcoming_fas"](None, 3, None, None, False)
    conn = get_connection(get_data_dir() / slug_key)
    peak = {p: e.peak_war for p, e in store.get_evaluations(conn, [r["pid"] for r in everyone]).items()}
    conn.close()
    for r in everyone:
        assert r["war"] == peak.get(r["pid"])
    cut = sorted(w for w in peak.values() if w is not None)
    mw = cut[len(cut) // 2] if cut else 0.0
    kept = {r["pid"] for r in ns["upcoming_fas"](None, 3, None, mw, False)}
    assert kept == {p for p, w in peak.items() if w is not None and w >= mw}


@pytest.mark.parametrize("slug_key", list(_SLUGS))
@pytest.mark.parametrize("tool_args", _TOOLS, ids=lambda a: "_".join(a).replace(".py", ""))
def test_cli_tool_runs_cleanly(fixture_leagues, tool_args, slug_key):
    """Every CLI tool exits 0 on both OVR-present and OVR-less fixture leagues."""
    proc = _run_tool(tool_args, slug_key)
    assert proc.returncode == 0, (
        f"{' '.join(tool_args)} on {slug_key} exited {proc.returncode}\n"
        f"STDERR:\n{proc.stderr[-2000:]}"
    )
    # finalization §5m: the "Upside" rename (no Upper tail / UT / If it works / best case in any tool's output)
    import re
    old = re.compile(r"Upper tail|\bUT\b|If it works|best case", re.I)
    assert not old.search(proc.stdout), old.search(proc.stdout).group(0)
