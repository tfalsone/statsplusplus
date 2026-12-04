"""scripts/research/page_golden.py refuses anything but a frozen baseline copy and a clean code root."""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "research" / "page_golden.py"


def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def test_refuses_data_outside_the_baselines_dir(tmp_path):
    r = _run("run", "--code-root", str(tmp_path), "--data", "../emlb", "--out", str(tmp_path / "o.json"))
    assert r.returncode != 0 and "refusing" in r.stderr + r.stdout


def test_refuses_an_absolute_league_directory(tmp_path):
    r = _run("prepare", "--from", str(tmp_path), "--out", "x")
    assert r.returncode != 0 and "refusing" in r.stderr + r.stdout


def test_compare_exit_codes(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text('{"x": {"status": 200, "md5": "1", "len": 1}}')
    b.write_text('{"x": {"status": 200, "md5": "1", "len": 1}}')
    assert _run("compare", str(a), str(b)).returncode == 0
    b.write_text('{"x": {"status": 200, "md5": "2", "len": 1}}')
    assert _run("compare", str(a), str(b)).returncode == 1
