---
lane: Standard
kit_version: "d7a0b2e"
issue: ~
ui_change: none
---
# Isolate Test Data Directory via `STATSPP_DATA_DIR`

**Glossary terms:** active league, data directory
**Binding ADRs:** None

## Problem
Running `pytest -m 'not live_api'` writes fixture leagues (`_smoke_ovr`, `_smoke_noovr`, `_web_ovr`, `_web_noovr`, `_xp_*`), `data/logs/statspp.log`, and `data/app_config.json` directly into `<repo>/data/`, and importing `web/app.py` runs `init_schema` across every live league DB in `<repo>/data/`. This pollutes the live Flask app and forced `scripts/release.py prepare` to run with `--skip-checks` on `v1.26.0`.

## Outcome & Goal Beyond the Goal
- **Outcome:** A new `STATSPP_DATA_DIR` environment variable redirects all runtime `data/` resolution (`get_data_dir()`, `get_app_config_path()`, `get_league_dir()`, logging, and web routes), and `pytest` automatically isolates every test run (including subprocesses and import-time `web/app.py` side effects) into a temporary directory via `tests/conftest.py`.
- **Goal beyond the goal:** Running `pytest` or `scripts/release.py prepare` on any checkout (live checkout, agent clone, or worktree) leaves `<repo>/data/` byte-for-byte untouched.

## Architecture & Modularity Plan
- **Single source of truth (`src/statsplusplus/config/league_context.py`):** Add typed `get_data_dir() -> Path` and `get_app_config_path() -> Path` functions (re-exported from `statsplusplus.config`).
  - When `STATSPP_DATA_DIR` is set and non-empty, `get_data_dir()` returns `Path(os.environ["STATSPP_DATA_DIR"]).expanduser()` and `get_league_dir()` resolves `get_data_dir() / slug` directly (skipping the legacy `root / "emlb.db"` fallback).
  - When `STATSPP_DATA_DIR` is unset, `get_data_dir()` preserves existing `_project_root() / "data"` behavior identically.
  - Keep `APP_CONFIG_PATH: Path` exported for backwards compatibility, and preserve monkeypatch compatibility: if a caller/test explicitly patches `league_context.APP_CONFIG_PATH` (or `updates.APP_CONFIG_PATH`) to a different `Path`, respect that override when `STATSPP_DATA_DIR` is not redirecting it (or update those targeted tests cleanly — see AC-5).
- **Consumers updated to call `get_data_dir()` / `get_app_config_path()` dynamically:**
  - `src/statsplusplus/updates.py`, `src/statsplusplus/web/app.py`, `src/statsplusplus/data/refresh.py` (`setup_logging`), `src/statsplusplus/data/calibrate.py` (`setup_logging`).
  - `web/app.py` (import-time `setup_logging`, `flask_secret_key` load/save, `init_schema` loop, context processor league discovery), `web/api_routes.py` (`_log_path`, `/api/wipe-league`, `/api/draft-settings/copy`), `web/settings_routes.py`.
- **Test harness isolation:**
  - `tests/conftest.py`: In `pytest_configure` (before any test module imports `web/app.py`), if `STATSPP_DATA_DIR` is not already set, create a dedicated temp dir (`tempfile.mkdtemp(prefix="statspp-pytest-")`), set `os.environ["STATSPP_DATA_DIR"]`, and clean it up in `pytest_unconfigure` (restoring prior env).
  - `tests/_fixture_league.py`: Resolve data dir dynamically via `get_data_dir()` instead of caching `DATA_DIR = BASE / "data"` at import time.
  - Hardcoded test paths fixed: `tests/test_cli_smoke.py` (`get_data_dir() / slug_key`), `tests/test_web_smoke.py` (`get_data_dir() / "_web_ovr" / ...`), `tests/test_cross_path_consistency.py` (keep read-only `GOLDEN` rooted at `ROOT / "data" / "baselines"`, write working copies `dst` under `get_data_dir() / f"_xp_{lg}"`).
- **Cross-system boundaries:** `scripts/research/page_golden.py` and `eval_baseline.py` remain untouched except ensuring `page_golden.py` isn't broken when `STATSPP_DATA_DIR` is unset; no changes to `evaluation/`, DB schema, or live-API behavior.

## Non-Functional & Rollout
- **Performance / latency / storage budget:** Zero measurable runtime overhead (< 1 ms per env lookup); temp dir cleaned up on pytest exit (zero persistent disk growth).
- **Migration / backwards compatibility / rollout:** 100% backwards-compatible when `STATSPP_DATA_DIR` is unset. Existing live leagues in `data/` work unchanged.

## Acceptance Criteria
- **AC-1:** `get_data_dir()` returns `Path(STATSPP_DATA_DIR)` when set, and `_project_root() / "data"` when unset; `get_app_config_path()` returns `get_data_dir() / "app_config.json"`; `get_league_dir(slug)` resolves `get_data_dir() / slug` without falling back to `<repo>/emlb.db` when `STATSPP_DATA_DIR` is set. — *Verifier:* new unit tests in `tests/test_data_dir_isolation.py`.
- **AC-2:** Importing `web/app.py` with `STATSPP_DATA_DIR` pointing to an empty temp dir writes `logs/statspp.log` and `app_config.json` inside that temp dir and leaves `<repo>/data/` untouched. — *Verifier:* subprocess test in `tests/test_data_dir_isolation.py`.
- **AC-3:** `web/api_routes.py` (`_log_path`, `/api/wipe-league`, `/api/draft-settings/copy`), `web/settings_routes.py`, `src/statsplusplus/updates.py`, and `src/statsplusplus/web/app.py` resolve paths via `get_data_dir()` / `get_app_config_path()` dynamically rather than stale import-time `<repo>/data` bindings. — *Verifier:* unit tests in `tests/test_data_dir_isolation.py` + existing `tests/test_updates.py` and `tests/web/test_context.py`.
- **AC-4:** Running the full `pytest -m 'not live_api' -q` suite (including `test_cli_smoke.py`, `test_web_smoke.py`, `test_install_bootstrap.py`) creates **zero** files or directories inside `<repo>/data/`. — *Verifier:* before/after directory snapshot of `<worktree>/data` (must remain absent/unchanged) during full `pytest` run.
- **AC-5:** Existing tests (`tests/test_updates.py`, `tests/web/test_context.py`, `tests/test_architecture.py`, all ~1,160 tests) and strict `mypy` pass cleanly with zero new typing debt or architecture violations. — *Verifier:* `verify.full` (`pytest`, `mypy`, `scripts/check_docs.py --strict`).
- **AC-6:** Owned living doc `docs/system_overview.md` (owns `src/statsplusplus`, `web`) and `docs/changelog.md` are updated and verified against the final code as the last commit, so `scripts/check_docs.py --strict` passes on a clean committed tree. — *Verifier:* `python3 scripts/check_docs.py --strict` on clean committed tree.

## Verification & Gates
- `verify.full` on a clean committed tree (`git status --porcelain` empty) before ready AND after every review fix round:
  - Isolated venv + `PYTHONPATH="{worktree}/src"` `pytest -m 'not live_api' -q`
  - Isolated venv `mypy`
  - `python3 scripts/check_docs.py --strict`
- Before/after check confirming `<worktree>/data` does not exist (and live `/home/thomas/projects/statsplusplus/data` is untouched).

## Merge Danger
- **Door:** two-way
- **Class:** B-default
- **Blast radius & rollback:** Core config path helper (`league_context.py`), `web/` startup/routes, `updates.py`, test fixtures (`conftest.py`, `_fixture_league.py`, 3 test files), `docs/system_overview.md`, `docs/changelog.md`. Revert single squash commit to roll back.

## Non-Goals / Out of Scope
- Changing `scripts/research/` baseline storage locations (remains under `data/baselines/`).
- Changing `eval_baseline.py` or `page_golden.py` CLI behavior when `STATSPP_DATA_DIR` is unset.
- Cleaning up already-existing `_smoke_*` folders in the user's live `data/` (done manually by user after merge).

## Open Questions
- None
