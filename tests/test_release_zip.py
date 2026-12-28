"""Hermetic regression tests for scripts/build_release_zip.sh.

Uses a lightweight executable ``zip`` shim placed first on ``PATH`` so tests:
1. Record the exact ``argv`` passed by bash to ``zip`` (catching shell glob
   expansion before ``zip`` ever runs).
2. Build a real zip archive via Python's ``zipfile`` with Info-ZIP ``-x``
   semantics (including Info-ZIP's quirk that ``dir/*`` excludes contents but
   not the bare ``dir/`` entry itself unless ``dir/`` is also excluded).
3. Run hermetically on any machine with bash + Python + unzip, without
   requiring the Info-ZIP ``zip`` binary to be installed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_BUILD_SCRIPT = _ROOT / "scripts" / "build_release_zip.sh"
_CI_BOOT_SCRIPT = _ROOT / "scripts" / "ci_zip_boot_test.sh"

_EXCLUDED_DIRS = (
    ".git",
    "data",
    "__pycache__",
    "*/__pycache__",
    ".kiro",
    ".playwright-mcp",
    "tests",
    "docs/screenshots",
    "assets/screenshots",
    "samples",
    "scripts/research",
    ".venv",
    ".pytest_cache",
    ".mypy_cache",
    ".hypothesis",
    "*.egg-info",
)

_EXCLUDED_EXTRA_PATTERNS = (
    ".git",
    ".gitignore",
    ".env",
    "*/.env",
    "*.pyc",
    "*.pyo",
    "assets/*.png",
    "assets/*.jpg",
    "*.Zone.Identifier",
    "*:Zone.Identifier",
    "MANIFEST.txt",
)

_FORBIDDEN_ENTRY_RE = re.compile(
    r"^(\.git|tests|scripts/research|data|\.venv|\.kiro|\.playwright-mcp"
    r"|__pycache__|\.pytest_cache|\.mypy_cache|\.hypothesis"
    r"|docs/screenshots|assets/screenshots|samples)(/|$)"
    r"|(^|/)__pycache__(/|$)"
    r"|\.py[co]$"
    r"|\.egg-info(/|$)"
    r"|(^|/)\.env$"
    r"|^\.gitignore$"
    r"|Zone\.Identifier$"
    r"|^assets/[^/]+\.(png|jpg)$"
)

_CORE_SHIPPED_FILES = (
    "pyproject.toml",
    "start.sh",
    "prune_stale.py",
    "src/statsplusplus/__init__.py",
    "web/app.py",
)

_ZIP_SHIM_BODY = textwrap.dedent(
    """\
    import fnmatch
    import json
    import os
    import sys
    import zipfile
    from pathlib import Path


    def _matches_exclude(entry: str, pat: str) -> bool:
        # Info-ZIP quirk: `dir/*` matches files and subdirs inside `dir/`,
        # but does NOT exclude the bare `dir/` directory entry itself unless
        # `dir/` is also excluded.
        if entry.endswith("/") and pat.endswith("/*"):
            return fnmatch.fnmatchcase(entry, pat) and not fnmatch.fnmatchcase(
                entry, pat[:-1]
            )
        return fnmatch.fnmatchcase(entry, pat)


    def _is_excluded(entry: str, patterns: list[str]) -> bool:
        return any(_matches_exclude(entry, pat) for pat in patterns)


    def main() -> int:
        argv = sys.argv[1:]
        log_path = os.environ.get("ZIP_SHIM_LOG")
        if log_path:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(argv) + "\\n")

        if not argv:
            return 2

        mode = argv[0]
        if mode == "-j":
            out_zip = Path(argv[1])
            src_file = Path(argv[2])
            with zipfile.ZipFile(out_zip, "a", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.write(src_file, arcname=src_file.name)
            return 0

        if mode == "-r":
            out_zip = Path(argv[1])
            root = Path(argv[2])
            excludes: list[str] = []
            i = 3
            while i < len(argv):
                if argv[i] == "-x":
                    i += 1
                    continue
                excludes.append(argv[i])
                i += 1

            entries: list[tuple[str, Path | None]] = []
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames.sort()
                filenames.sort()
                rel_dir = Path(dirpath).relative_to(root)
                for dname in dirnames:
                    rel = (rel_dir / dname).as_posix() + "/"
                    if not _is_excluded(rel, excludes):
                        entries.append((rel, None))
                for fname in filenames:
                    fpath = Path(dirpath) / fname
                    rel = (rel_dir / fname).as_posix()
                    if not _is_excluded(rel, excludes):
                        entries.append((rel, fpath))

            with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for rel, fpath in entries:
                    if fpath is None:
                        info = zipfile.ZipInfo(rel)
                        info.external_attr = 0o40755 << 16
                        zf.writestr(info, b"")
                    else:
                        zf.write(fpath, arcname=rel)
            return 0

        sys.stderr.write(f"zip shim: unsupported invocation: {argv!r}\\n")
        return 2


    if __name__ == "__main__":
        raise SystemExit(main())
    """
)


def _install_zip_shim(bin_dir: Path) -> Path:
    bin_dir.mkdir(parents=True, exist_ok=True)
    shim = bin_dir / "zip"
    shim.write_text(f"#!{sys.executable}\n{_ZIP_SHIM_BODY}", encoding="utf-8")
    shim.chmod(shim.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return shim


def _touch(path: Path, content: str = "ok\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _make_fake_repo(tmp_path: Path, *, git_as_file: bool = False) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()

    script_dst = repo / "scripts" / "build_release_zip.sh"
    script_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(_BUILD_SCRIPT, script_dst)

    # Core shipped files (including paths whose names resemble excluded dirs)
    for rel in _CORE_SHIPPED_FILES:
        _touch(repo / rel)
    _touch(repo / "src/statsplusplus/data/db.py")
    _touch(repo / "docs/testing_pipeline_design.md")
    _touch(repo / ".github/workflows/ci.yml")
    _touch(repo / "scripts/standings.py")

    # Excluded files & directories (both top-level and nested)
    if git_as_file:
        _touch(repo / ".git", "gitdir: /some/local/path\n")
    else:
        _touch(repo / ".git/HEAD", "ref: refs/heads/main\n")
        _touch(repo / ".git/objects/ab/cdef")

    excluded_files = (
        ".gitignore",
        "data/app_config.json",
        "data/emlb/league.db",
        "__pycache__/root.pyc",
        "src/statsplusplus/__pycache__/version.cpython-312.pyc",
        "src/statsplusplus/stale.pyo",
        ".kiro/steering/dev-agent.md",
        ".playwright-mcp/shot.png",
        "tests/test_root.py",
        "tests/evaluation/test_nested.py",
        "docs/screenshots/ui.png",
        "assets/screenshots/home.png",
        "assets/banner.png",
        "assets/photo.jpg",
        "samples/sample.csv",
        "scripts/research/benchmark.py",
        "scripts/research/sub/exp.py",
        ".venv/bin/python",
        ".pytest_cache/v/cache/nodeids",
        ".mypy_cache/3.12/mod.meta.json",
        ".hypothesis/examples/abc",
        "src/statsplusplus.egg-info/PKG-INFO",
        "top.egg-info/SOURCES.txt",
        ".env",
        "sub/.env",
        "readme.Zone.Identifier",
        "notes.txt:Zone.Identifier",
        "MANIFEST.txt",
    )
    for rel in excluded_files:
        content = "stale/old.py\n" if rel == "MANIFEST.txt" else "secret\n"
        _touch(repo / rel, content)

    return repo


def _run_build_script(
    script_path: Path,
    out_zip: Path,
    tmp_path: Path,
) -> tuple[list[list[str]], list[str], list[str]]:
    bin_dir = tmp_path / "shim_bin"
    _install_zip_shim(bin_dir)
    log_path = tmp_path / "zip_argv.jsonl"
    if log_path.exists():
        log_path.unlink()

    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["ZIP_SHIM_LOG"] = str(log_path)

    res = subprocess.run(
        ["bash", str(script_path), str(out_zip)],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, (
        f"build_release_zip.sh failed (rc={res.returncode}):\n"
        f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
    )

    invocations = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    with zipfile.ZipFile(out_zip, "r") as zf:
        entries = zf.namelist()
        manifest_lines = zf.read("MANIFEST.txt").decode("utf-8").splitlines()

    return invocations, entries, manifest_lines


def _extract_x_pairs(zip_r_argv: list[str]) -> list[str]:
    """Verify every trailing arg after ``-r <out> .`` is a strict ``-x <pat>`` pair."""
    assert zip_r_argv[:3][0] == "-r"
    assert zip_r_argv[2] == "."
    rest = zip_r_argv[3:]
    assert len(rest) % 2 == 0, (
        f"Expected even number of '-x <pat>' args (shell glob expansion likely), "
        f"got {len(rest)} args: {rest[:20]}"
    )
    patterns: list[str] = []
    for i in range(0, len(rest), 2):
        assert rest[i] == "-x", (
            f"Expected '-x' at position {i}, got {rest[i]!r} "
            f"(shell glob expansion leaked positional arg); context={rest[max(0, i-2):i+4]}"
        )
        patterns.append(rest[i + 1])
    return patterns


def test_exclude_patterns_arrive_quoted_without_glob_expansion(tmp_path: Path) -> None:
    repo = _make_fake_repo(tmp_path)
    out_zip = tmp_path / "release.zip"

    invocations, _, _ = _run_build_script(
        repo / "scripts" / "build_release_zip.sh", out_zip, tmp_path
    )
    assert len(invocations) == 2
    patterns = _extract_x_pairs(invocations[0])

    # Every excluded directory must exclude BOTH contents (`dir/*`) and bare dir (`dir/`).
    expected_patterns = set(_EXCLUDED_EXTRA_PATTERNS)
    for d in _EXCLUDED_DIRS:
        expected_patterns.add(f"{d}/*")
        expected_patterns.add(f"{d}/")

    missing = sorted(expected_patterns - set(patterns))
    assert not missing, f"Missing exclude patterns in zip argv: {missing}"

    # Ensure zero shell-expanded concrete paths leaked into argv.
    expanded_leaks = [
        p for p in patterns
        if p in {
            "tests/test_root.py",
            "tests/evaluation",
            ".git/HEAD",
            "scripts/research/benchmark.py",
            "data/app_config.json",
        }
    ]
    assert not expanded_leaks, f"Shell glob expansion leaked concrete paths: {expanded_leaks}"


def test_zip_and_manifest_contain_zero_excluded_paths_and_all_core_files(
    tmp_path: Path,
) -> None:
    repo = _make_fake_repo(tmp_path)
    out_zip = tmp_path / "release.zip"

    _, entries, manifest_lines = _run_build_script(
        repo / "scripts" / "build_release_zip.sh", out_zip, tmp_path
    )

    bad_zip = [e for e in entries if _FORBIDDEN_ENTRY_RE.search(e)]
    assert not bad_zip, f"Excluded entries shipped in zip: {bad_zip}"

    bad_manifest = [m for m in manifest_lines if _FORBIDDEN_ENTRY_RE.search(m)]
    assert not bad_manifest, f"Excluded entries listed in MANIFEST.txt: {bad_manifest}"

    assert "stale/old.py" not in manifest_lines
    assert "MANIFEST.txt" in entries
    for core in _CORE_SHIPPED_FILES:
        assert core in entries, f"Core file missing from zip: {core}"
        assert core in manifest_lines, f"Core file missing from MANIFEST.txt: {core}"

    # Verify lookalike legitimate files were NOT mistakenly excluded.
    for legit in (
        "src/statsplusplus/data/db.py",
        "docs/testing_pipeline_design.md",
        ".github/workflows/ci.yml",
        "scripts/standings.py",
    ):
        assert legit in entries, f"Legitimate file wrongly excluded from zip: {legit}"
        assert legit in manifest_lines, f"Legitimate file wrongly excluded from MANIFEST.txt: {legit}"


def test_worktree_git_file_is_excluded(tmp_path: Path) -> None:
    repo = _make_fake_repo(tmp_path, git_as_file=True)
    out_zip = tmp_path / "release.zip"

    _, entries, manifest_lines = _run_build_script(
        repo / "scripts" / "build_release_zip.sh", out_zip, tmp_path
    )
    assert ".git" not in entries
    assert ".git" not in manifest_lines


def test_real_repo_build_has_no_glob_expansion_or_excluded_entries(
    tmp_path: Path,
) -> None:
    out_zip = tmp_path / "real-release.zip"

    invocations, entries, manifest_lines = _run_build_script(
        _BUILD_SCRIPT, out_zip, tmp_path
    )
    _extract_x_pairs(invocations[0])

    bad_zip = [e for e in entries if _FORBIDDEN_ENTRY_RE.search(e)]
    assert not bad_zip, f"Excluded entries shipped from real repo: {bad_zip[:20]}"

    bad_manifest = [m for m in manifest_lines if _FORBIDDEN_ENTRY_RE.search(m)]
    assert not bad_manifest, f"Excluded entries in real MANIFEST.txt: {bad_manifest[:20]}"

    assert "MANIFEST.txt" in entries
    for core in _CORE_SHIPPED_FILES:
        assert core in entries
        assert core in manifest_lines


def test_ci_boot_script_forbidden_regex_matches_excludes_and_allows_real_zip(
    tmp_path: Path,
) -> None:
    """Verify the exact _FORBIDDEN_RE in scripts/ci_zip_boot_test.sh catches all
    excluded paths and produces zero false positives on the real release zip."""
    boot_text = _CI_BOOT_SCRIPT.read_text(encoding="utf-8")
    m = re.search(r"^_FORBIDDEN_RE='([^']+)'$", boot_text, re.MULTILINE)
    assert m is not None, "_FORBIDDEN_RE assignment missing from ci_zip_boot_test.sh"
    forbidden_re = m.group(1)

    must_match = (
        ".git",
        ".git/",
        ".git/HEAD",
        "tests/",
        "tests/test_release_zip.py",
        "scripts/research/",
        "scripts/research/benchmark.py",
        "data/",
        "data/app_config.json",
        ".venv/",
        ".venv/bin/python",
        ".kiro/",
        ".playwright-mcp/shot.png",
        "__pycache__/",
        "src/statsplusplus/__pycache__/",
        "src/statsplusplus/__pycache__/mod.cpython-312.pyc",
        "mod.pyc",
        "mod.pyo",
        ".pytest_cache/",
        ".mypy_cache/",
        ".hypothesis/",
        "src/statsplusplus.egg-info/",
        "src/statsplusplus.egg-info/PKG-INFO",
        ".env",
        "sub/.env",
        ".gitignore",
        "foo.Zone.Identifier",
        "foo:Zone.Identifier",
    )
    for sample in must_match:
        res = subprocess.run(
            ["grep", "-E", forbidden_re],
            input=f"{sample}\n",
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, (
            f"ci_zip_boot_test.sh _FORBIDDEN_RE failed to match {sample!r}"
        )

    out_zip = tmp_path / "real-release.zip"
    _, entries, manifest_lines = _run_build_script(_BUILD_SCRIPT, out_zip, tmp_path)

    for label, lines in (("zip", entries), ("MANIFEST.txt", manifest_lines)):
        res = subprocess.run(
            ["grep", "-E", forbidden_re],
            input="\n".join(lines) + "\n",
            capture_output=True,
            text=True,
        )
        assert res.returncode == 1, (
            f"ci_zip_boot_test.sh _FORBIDDEN_RE flagged entries in {label}:\n{res.stdout}"
        )

