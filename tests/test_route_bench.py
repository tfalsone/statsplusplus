"""Tests for scripts/research/route_bench.py (subprocess-only per Rule 7)."""

from __future__ import annotations

import json, os, subprocess, sys  # noqa: E401
from pathlib import Path

from _fixture_league import build_fixture

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "research" / "route_bench.py"
SMOKE_ROUTES = (
    "/", "/league", "/team/1", "/team/1/minors",
    "/player/100", "/offseason", "/settings", "/changelog",
)


def _run_bench(*args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=120,
    )


def _snapshot_tree(path: Path) -> dict[str, tuple[int, int]]:
    if not path.exists():
        return {}
    return {
        p.relative_to(path).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted(path.rglob("*")) if p.is_file()
    }


def test_synthetic_benchmark_baseline_and_cross_run_parity(tmp_path: Path) -> None:
    """Synthetic 6-team/330-player run emits all 8 smoke routes, traces SQLite
    queries, leaves repo data/ untouched, and matches MD5 across runs."""
    data_before, baseline = _snapshot_tree(ROOT / "data"), tmp_path / "baseline.json"
    proc = _run_bench("--json", "--warm-runs", "2", "--baseline", str(baseline))
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    payload = json.loads(proc.stdout)
    assert baseline.exists() and json.loads(baseline.read_text()) == payload

    c = payload["fixture_counts"]
    assert (c["mlb_teams"], c["mlb_players"], c["milb_players"], c["total_players"], c["games"]) == (6, 150, 180, 330, 60)
    assert c["evaluated_players"] > 0

    routes = payload["routes"]
    assert tuple(routes.keys()) == SMOKE_ROUTES
    for route, entry in routes.items():
        assert entry["status"] in ((200, 302) if route == "/" else (200,)), (route, entry)
        assert entry["cold_ms"] > 0 and entry["warm_median_ms"] > 0
        assert entry["cold_queries"] >= 0 and entry["queries"] >= 0
        if route != "/":
            assert entry["cold_queries"] > 0 and (route == "/changelog" or entry["queries"] > 0), (route, entry)
        assert len(entry["md5"]) == 32 and entry["warm_match"] is True
    assert routes["/team/1"]["queries"] >= 50 and routes["/team/1/minors"]["queries"] >= 100
    assert _snapshot_tree(ROOT / "data") == data_before

    cmp_proc = _run_bench("--compare", str(baseline), "--warm-runs", "1", "--assert-warm-ms", "60000")
    assert cmp_proc.returncode == 0, f"STDOUT:\n{cmp_proc.stdout}\nSTDERR:\n{cmp_proc.stderr}"


def test_league_dir_read_only_and_failure_gates(tmp_path: Path, monkeypatch) -> None:
    """--league-dir never mutates source; --compare fails on drift; --assert-warm-ms fails when exceeded."""
    monkeypatch.setenv("STATSPP_DATA_DIR", str(tmp_path / "src_data"))
    league_dir = build_fixture("ro_league", with_ovr=True)
    before, baseline = _snapshot_tree(league_dir), tmp_path / "ro_base.json"

    proc = _run_bench("--league-dir", str(league_dir), "--json", "--warm-runs", "1", "--baseline", str(baseline))
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert _snapshot_tree(league_dir) == before

    for name, mut in (("bad_md5.json", lambda d: d["routes"]["/settings"].__setitem__("md5", "0" * 32)),
                      ("bad_status.json", lambda d: d["routes"]["/settings"].__setitem__("status", 404))):
        data = json.loads(baseline.read_text())
        mut(data)
        p = tmp_path / name
        p.write_text(json.dumps(data))
        assert _run_bench("--league-dir", str(league_dir), "--compare", str(p), "--warm-runs", "1").returncode == 1
    (tmp_path / "invalid.json").write_text("{}")
    assert _run_bench("--league-dir", str(league_dir), "--compare", str(tmp_path / "invalid.json"), "--warm-runs", "1").returncode != 0
    assert _run_bench("--league-dir", str(league_dir), "--assert-warm-ms", "0.0001", "--warm-runs", "1").returncode == 1
    assert _snapshot_tree(league_dir) == before
