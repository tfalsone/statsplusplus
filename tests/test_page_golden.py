"""Tests for scripts/research/page_golden.py: refusal guards, sampling, and comparison reporting."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from _fixture_league import build_fixture, remove_fixture, TEAM_ID

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "research" / "page_golden.py"


def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def _load_module():
    spec = importlib.util.spec_from_file_location("page_golden_mod", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_refuses_data_outside_the_baselines_dir(tmp_path):
    r = _run("run", "--code-root", str(tmp_path), "--data", "../emlb", "--out", str(tmp_path / "o.json"))
    assert r.returncode != 0 and "refusing" in r.stderr + r.stdout


def test_refuses_an_absolute_league_directory(tmp_path):
    r = _run("prepare", "--from", str(tmp_path), "--out", "x")
    assert r.returncode != 0 and "refusing" in r.stderr + r.stdout


def test_compare_reports_route_families_missing_and_changed_routes(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    base = {
        "emlb:/player/100": {"status": 200, "md5": "aaa", "len": 1200},
        "emlb:/team/1": {"status": 200, "md5": "bbb", "len": 800},
    }
    a.write_text(json.dumps(base))
    b.write_text(json.dumps(base))
    r_same = _run("compare", str(a), str(b))
    assert r_same.returncode == 0
    assert "differing: 0" in r_same.stdout

    changed = {
        "emlb:/player/100": {"status": 200, "md5": "zzz", "len": 1250},
        "emlb:/team/1": {"status": 200, "md5": "bbb", "len": 800},
        "emlb:/api/waiver-wire": {"status": 500, "md5": "err", "len": 40},
    }
    b.write_text(json.dumps(changed))
    r_diff = _run("compare", str(a), str(b))
    assert r_diff.returncode == 1
    assert "differing: 2" in r_diff.stdout
    assert "emlb:/player/100 1200 -> 1250" in r_diff.stdout
    assert "differing by route family:" in r_diff.stdout
    assert "'player': 1" in r_diff.stdout
    assert "'api': 1" in r_diff.stdout


def test_sample_selects_deduplicated_players_and_my_team_first():
    mod = _load_module()
    slug = "_pg_sample"
    league_dir = build_fixture(slug, True)
    try:
        pids, tids = mod._sample(league_dir)
        assert len(pids) == len(set(pids))
        assert len(pids) > 0
        assert tids[0] == TEAM_ID
        assert len(tids) == len(set(tids))
    finally:
        remove_fixture(slug)
