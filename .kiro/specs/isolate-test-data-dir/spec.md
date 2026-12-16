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
- **Outcome:** A new `STATSPP_DATA_DIR` environment variable redirects all runtime `data/` resolution (`get_data_dir()`, `get_app_config_path()`, `get_league_dir()`, `_read_app_config()`, logging, and web routes), and `pytest` automatically isolates every test run (including subprocesses and import-time `web/app.py` side effects) into a temporary directory via `tests/conftest.py`.
- **Goal beyond the goal:** Running `pytest` or `scripts/release.py prepare` on any checkout (live checkout, agent clone, or worktree) leaves `<repo>/data/` byte-for-byte untouched.

## Architecture & Modularity Plan
- **Single source of truth (`src/statsplusplus/config/league_context.py`):** Add typed `get_data_dir() -> Path` and `get_app_config_path() -> Path` functions (re-exported from `statsplusplus.config`).
  - When `os.environ.get("STATSPP_DATA_DIR", "").strip()` is non-empty, `get_data_dir()` returns `Path(raw).expanduser()` and `get_league_dir()` resolves `get_data_dir() / slug` directly (skipping the legacy `root / "emlb.db"` fallback).
  - When `STATSPP_DATA_DIR` is unset or whitespace-only, `get_data_dir()` returns `_project_root() / "data"` identically to today.
  - `_read_app_config()` (and all `app_config.json` readers/writers in `league_context.py`) call `get_app_config_path()`. Keep `APP_CONFIG_PATH: Path` exported for external compatibility.
- **Consumers updated to call `get_data_dir()` / `get_app_config_path()` dynamically:**
  - `src/statsplusplus/updates.py`, `src/statsplusplus/web/app.py`.
  - `web/app.py` (import-time `setup_logging(get_data_dir() / "logs")`, `flask_secret_key` load/save via `get_app_config_path()`, guarded `if data_dir.is_dir():` around the `init_schema` loop, and context processor league discovery).
  - `web/api_routes.py` (`_log_path`, guarded `/api/wipe-league`, `/api/draft-settings/copy`), `web/settings_routes.py`.
- **Test harness isolation:**
  - `tests/conftest.py`: In `pytest_configure` (before any test module imports `web/app.py`), if `os.environ.get("STATSPP_DATA_DIR", "").strip()` is empty, create a temp dir (`tempfile.mkdtemp(prefix="statspp-pytest-")`), store it in module state (`_OWNED_DATA_DIR`), and set `os.environ["STATSPP_DATA_DIR"]`. In `pytest_unconfigure`, delete **only** `_OWNED_DATA_DIR` (never delete a caller-provided `STATSPP_DATA_DIR`) and restore the prior env state.
  - `tests/_fixture_league.py`: Resolve data dir dynamically via `get_data_dir()` instead of caching `DATA_DIR = BASE / "data"` at import time.
  - Update hardcoded/monkeypatched tests cleanly: `tests/test_cli_smoke.py` (`get_data_dir() / slug_key`), `tests/test_web_smoke.py` (`get_data_dir() / "_web_ovr" / ...`), `tests/test_cross_path_consistency.py` (keep read-only `GOLDEN` rooted at `ROOT / "data" / "baselines"`, write working copies `dst` under `get_data_dir() / f"_xp_{lg}"`), `tests/test_updates.py` (use `STATSPP_DATA_DIR` instead of monkeypatching `updates.APP_CONFIG_PATH`), `tests/web/test_context.py` (use `STATSPP_DATA_DIR` or `monkeypatch.delenv("STATSPP_DATA_DIR", raising=False)` when testing `_project_root` fallback).
- **Cross-system boundaries:** `refresh.py` and `calibrate.py` CLI `main()` log dirs are left out of scope (they are not invoked by `pytest`, already delegate league dirs to `get_league_dir()`, and avoiding edits there prevents unrelated doc-ownership churn across model/API docs). No changes to `evaluation/`, DB schema, or live-API behavior.

## Non-Functional & Rollout
- **Performance / latency / storage budget:** Zero measurable runtime overhead (< 1 ms per env lookup); temp dir cleaned up on pytest exit (zero persistent disk growth).
- **Migration / backwards compatibility / rollout:** 100% backwards-compatible when `STATSPP_DATA_DIR` is unset or whitespace-only. Existing live leagues in `data/` work unchanged.

## Acceptance Criteria
- **AC-1:** `get_data_dir()` returns `Path(val.strip()).expanduser()` when `STATSPP_DATA_DIR` is non-empty, and `_project_root() / "data"` when unset or whitespace-only; `get_app_config_path()` returns `get_data_dir() / "app_config.json"`; `_read_app_config()` reads `get_app_config_path()`; `get_league_dir(slug)` resolves `get_data_dir() / slug` without falling back to `<repo>/emlb.db` when `STATSPP_DATA_DIR` is set. — *Verifier:* unit tests in `tests/test_data_dir_isolation.py`.
- **AC-2:** Importing `web/app.py` with `STATSPP_DATA_DIR` pointing to an empty (or non-existent) temp dir writes `logs/statspp.log` and `app_config.json` inside that temp dir, does not crash on missing `data_dir`, and leaves `<repo>/data/` untouched. — *Verifier:* subprocess test in `tests/test_data_dir_isolation.py`.
- **AC-3:** `web/api_routes.py` (`_log_path`, `/api/wipe-league` incl. missing `data_dir` guard, `/api/draft-settings/copy`), `web/settings_routes.py`, `src/statsplusplus/updates.py`, and `src/statsplusplus/web/app.py` resolve paths via `get_data_dir()` / `get_app_config_path()` dynamically. — *Verifier:* unit tests in `tests/test_data_dir_isolation.py` + `tests/test_updates.py` + `tests/web/test_context.py`.
- **AC-4:** Running the full `pytest -m 'not live_api' -q` suite leaves `<repo>/data/` byte-for-byte unchanged (portable before/after recursive file+mtime snapshot of `<repo>/data/` is identical, and caller-provided `STATSPP_DATA_DIR` is never deleted by `pytest_unconfigure`). — *Verifier:* before/after snapshot during full `pytest` run + unit check of `conftest` ownership guard.
- **AC-5:** Existing tests (`tests/test_updates.py`, `tests/web/test_context.py`, `tests/test_architecture.py`, full suite) and strict `mypy` pass with zero new typing debt or architecture violations. — *Verifier:* `verify.full` (`pytest`, `mypy`, `scripts/check_docs.py --strict`).
- **AC-6:** Owned living doc `docs/system_overview.md` (owns `src/statsplusplus`, `web`), its registry row in `docs/README.md`, and `docs/changelog.md` are updated and verified against the final code as the last commit, so `scripts/check_docs.py --strict` passes on a clean committed tree. — *Verifier:* `python3 scripts/check_docs.py --strict` on clean committed tree.

## Verification & Gates
- `verify.full` on a clean committed tree (`git status --porcelain` empty) before ready AND after every review fix round:
  - Isolated venv + `PYTHONPATH="{worktree}/src"` `pytest -m 'not live_api' -q`
  - Isolated venv `mypy`
  - `python3 scripts/check_docs.py --strict`
- Portable before/after snapshot of `<worktree>/data` confirming zero writes into repo `data/`.

## Merge Danger
- **Door:** two-way
- **Class:** B-default
- **Blast radius & rollback:** `src/statsplusplus/config/{league_context,__init__}.py`, `src/statsplusplus/updates.py`, `src/statsplusplus/web/app.py`, `web/{app,api_routes,settings_routes}.py`, `tests/{conftest,_fixture_league,test_cli_smoke,test_web_smoke,test_cross_path_consistency,test_updates,web/test_context,test_data_dir_isolation}.py`, `docs/{system_overview,README,changelog}.md`. Revert single squash commit to roll back.

## Non-Goals / Out of Scope
- Editing `src/statsplusplus/data/{refresh,calibrate}.py` CLI `main()` log paths (not invoked by `pytest`).
- Changing `scripts/research/` baseline storage locations (remains under `data/baselines/`).
- Cleaning up already-existing `_smoke_*` folders in local `data/` (manual user cleanup after merge).

## Open Questions
- None
