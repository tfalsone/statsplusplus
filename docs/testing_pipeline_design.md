# Testing & Release Pipeline Design

> **Status:** Living (partially implemented) · **Owns:** `.github/workflows/` (CI + release)
> **Writing standard:** prose · **Last verified against code:** Session 128 (Stage 3 Playwright UI sweep, `#45`)
> **Progress:** Stage 1 (CI: pytest + mypy on the Python matrix, plus a
> `check_docs.py --strict` docs-drift job) is **implemented**; mypy is **blocking**
> (modules with known gaps are listed under `TYPING DEBT` in `pyproject.toml`)
> (`.github/workflows/ci.yml`, Sessions 95/110). The release zip build (`release.yml`)
> is gated by CI (see "Release gate" below). Stage 2 (release zip boot test) and
> Stage 4 (the manual live-API canary, `.github/workflows/live-api-canary.yml`) are
> **implemented**. Stage 3 (the Playwright UI sweep, `scripts/ui_check.py`, ci.yml job
> `UI sweep (Playwright)`) is **implemented**; it is not a required check and is skipped on
> tag runs so a flaky browser job cannot block a release. All four stages are shipped; the
> staged design below is kept as the rationale and the record of what each stage covers.

Status: **Stages 1 (Session 95), 2 (Session 126), 3 (Session 128) and 4 (Session 126) shipped.**

## Context: what Stats++ is (and isn't)

A conventional alpha/beta/gamma/prod pipeline assumes a *deployed service* you
push to and promote between environments. Stats++ doesn't fit that shape:

- It's a **locally-installed Flask app** (`localhost:5001`), distributed as a
  **release zip** users extract and run via `start.sh` / `start.bat`.
- There is **no prod environment we control**. "Prod" is the user's machine —
  their OS, their Python version, their StatsPlus API token, their league's data
  quirks (OVR/POT-less leagues like PPL, different rating scales, sparse data).
- The **StatsPlus API is a third-party dependency** we don't control and can't
  run repeatable tests against (rate limits, live data, auth).

So the useful translation of the pipeline model is:

> **The artifact is the release zip. The "environments" are the dimensions
> along which it can break** — Python version, OS, league data shape, and the
> live API. Pipeline stages are gates the artifact passes before a human tags a
> release.

## The core problem (from the Session 80 audit)

The test suite validates **the source tree with mocks**, but users run **the zip
artifact against real data and the real API**. Nothing tested the thing users
actually get. Every bug that session (broken entry points, PPL crashes, ratings
CSV format change, stale `start.sh` behavior) was invisible to a green suite.

## Release gate

Pushing a `v*` tag runs `release.yml`. Its `build` job publishes the GitHub Release
(not a draft), which the in-app updater reads as `latest`. So `build` needs two jobs first:

- `verify` calls `ci.yml` as a reusable workflow (`workflow_call`): the full Python
  3.10-3.13 test matrix, mypy and `check_docs.py --strict`. The full matrix is kept
  because the release is what users install on their own Python, and one reusable
  call avoids duplicated steps.
- `tag-matches-version` fails unless the tag equals `v<pyproject.toml version>`.

`scripts/release.py prepare` runs pytest, mypy and `check_docs.py --strict` locally
before it commits or tags. If `verify` fails, the tag produced no release. Fix it with a
new commit; deleting and re-pushing the tag needs the user's explicit approval.

`ci.yml` runs on pushes to `main` and on every pull request (and as the release's
`verify`); pushes to other branches run CI through their pull request, not twice.
`.github/pull_request_template.md` holds the pull-request checklist (summary, evidence,
verification, merge danger, docs, deviations). The release zip excludes `tests/`,
`.kiro/`, `data/` and `scripts/research/` (named-league studies that need the dev
machine's frozen copies; see `scripts/research/README.md`).

After the push, `scripts/release.py verify-release` (read-only, via `gh`) confirms the
`Build Release` run passed, the release zip exists with `MANIFEST.txt` and the right
version, and `releases/latest` points at the tag.

Workflow actions are kept on Node 24 majors (`actions/checkout@v5`,
`actions/setup-python@v6`, `softprops/action-gh-release@v3`) because GitHub is deprecating
the Node 20 runtime. The release action's new major was only exercised by the next tag push.

## Proposed stages

### Stage 1 — "Alpha": commit/PR CI (fast, every push, hermetic)
GitHub Actions, no network.
- Unit + integration tests (existing ~720) — logic correctness.
- Smoke tests (entry points, CLI tools, web routes vs fixture leagues).
- `mypy` on the typed packages (blocking in CI; per-module relaxations are listed under `TYPING DEBT` in
  `pyproject.toml` and should only shrink).
- **Matrix: Python 3.10 / 3.11 / 3.12 / 3.13** — we advertise "3.10+" but CI
  tests none. The original bug report was on 3.14.
- Gate: green → mergeable.

### Stage 2 — "Beta": artifact validation (implemented, Session 126)
`ci.yml` job `release zip boot test` (`zip-boot`; it runs on every PR and as the release
`verify` gate, with a single retry on attempt 1 failure for transient pip/PyPI flakes,
and is not in the required checks). `scripts/ci_zip_boot_test.sh`:
- builds the zip with `scripts/build_release_zip.sh`, the same script `release.yml` calls
  (passing `_EXCLUDES` via a quoted `-x "$pat"` array so bash never glob-expands exclude
  patterns before `zip` sees them, excluding both `dir/*` and bare `dir/` entries for dev/cache
  directories, and generating `MANIFEST.txt` from `unzip -Z1`), so the tested zip is the
  shipped zip;
- extracts it into a clean temp dir and verifies both `unzip -Z1` and `MANIFEST.txt` contain
  zero excluded entries (`.git`, `tests`, `scripts/research`, `data`, `.venv`, `.kiro`,
  `.playwright-mcp`, `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.hypothesis`, `.pyc`/`.pyo`,
  `.egg-info`, `.env`, `.gitignore`, `Zone.Identifier`) and include core shipped files
  (`pyproject.toml`, `start.sh`, `prune_stale.py`, `src/statsplusplus/__init__.py`,
  `web/app.py`, `MANIFEST.txt`) (`#128`);
- clears stale `/tmp/spp_install.log` before launching and in `cleanup()`, then runs the
  extracted `./start.sh` (new `.venv`, real `pip install -e .`) in its own process group, with
  `STATSPP_DATA_DIR` set to a temp dir holding the fixture league (`tests/_fixture_league.py`
  from the checkout, because the zip carries no fixture builder) and `STATSPP_LEAGUE`;
- polls `127.0.0.1:5001`, requests every route in `tests/test_web_smoke.py` `_ROUTES`
  (same bar: status below 500), asserts the launcher printed `Installed Stats++ v<version>.`,
  `MANIFEST.txt` exists, and no `data/` appeared inside the install, then kills the process
  group (the debug reloader forks a child).
- Locally: `BOOT_TEST_PORT=<free port>` rewrites the port in the throwaway extraction when
  5001 is busy; `PYTHON=` picks an interpreter that has pytest.
- Not covered: `start.bat`, upgrade over an existing install, Windows.

### Stage 3 — "Gamma": frontend / rendering (implemented, Session 128)
`ci.yml` job `UI sweep (Playwright)` (`ui-sweep`; runs on every PR and push, is not in the
required checks, and is skipped on tag runs with `if: github.ref_type != 'tag'`). `release.yml`'s
`verify` calls all of ci.yml, so without the guard a flaky browser download could block a
release; a skipped job counts as success for the called workflow. Remove the guard after
several consecutive green runs. The job has `permissions: contents: read` and no
`continue-on-error`. It runs `scripts/ui_check.py`, which:
- builds the fixture league (`tests/_fixture_league.py`) into a temp `STATSPP_DATA_DIR`
  (never the real `data/`), boots `flask --app web/app.py run` on port 5055
  (`UI_CHECK_PORT` overrides it), and kills the server's whole process group and removes
  the temp dir on exit;
- visits the profile smoke routes (`/`, `/league`, `/team/1`, `/team/1/minors`,
  `/player/100`, `/offseason`, `/settings`, `/changelog`) at desktop (1280x800) and narrow
  (390x844) and fails on HTTP status 400 or above, any `console.error`, any `pageerror`,
  any failed `/static/*` request, and document-level horizontal overflow at desktop and at
  narrow width. Existing offenders are recorded as `known_issues` (every route currently
  overflows at 390px); a NEW route overflowing fails, and the output summary prints the
  overflowing routes per viewport. `console` and `pageerror` keys carry a short hash of the
  message, so a different error on a known route is new;
- injects axe-core (exact pin in `AXE_VERSION`, fetched with `npm pack`, or a local file
  via `UI_CHECK_AXE_JS`; nothing is vendored) at desktop and fails on NEW critical or
  serious violations versus the committed `tests/ui_axe_baseline.json` (rule id and
  affected-node count per route; fewer is fine). The same file lists `known_issues`, the
  existing page findings that were recorded rather than fixed. `--update-baseline` records
  only `console`, `pageerror` and overflow findings and refuses (exit 1) when `http`,
  `exception` or `static` failures exist. **Re-record the baseline from CI output**
  (`UI_CHECK_AXE_DETAIL=1` prints the per-route counts), not from a local run: node counts for
  geometry rules such as `target-size` differ between a local machine and the CI runner
  (font metrics), so the baseline keeps the CI-observed value (`/settings` `target-size: 3`)
  and a local re-record would lower it and make CI fail. The axe-core tarball is checked against
  its npm integrity hash (`AXE_INTEGRITY`). The script installs SIGTERM/SIGINT handlers so a
  cancelled run still stops the server and removes the temp dir. A failing ratchet prints the affected selectors; `UI_CHECK_AXE_DETAIL=1` prints them always.
- Playwright and Chromium are installed only inside the CI job (pinned Playwright, one
  retry of the browser install); they are not in `pyproject.toml`. The script exits 2 with
  an install hint when Playwright is missing, and `--skip` (or `UI_CHECK_SKIP=1`) exits 0.
- Pure logic and `main()` exit codes (stubbed sweep) are covered by `tests/test_ui_check.py`
  (no browser needed).
- Not covered: key-element assertions (standings rows, rating bars, draft board),
  screenshots, and states behind interaction.

### Stage 4 — "Prod": live-integration canary (manual / scheduled, non-blocking)
Validates the StatsPlus API **contract** — the thing that broke this week.
Can't run in public CI (token, live third party, rate limits). A scheduled or
`make canary` job using a real token from a secret, hitting the live API
read-only, asserting: ratings CSV column count is a known format, `/date`
responds, endpoints return expected shapes. Alerts when the external contract
drifts *before* a user's refresh silently corrupts data.

**Built (Session 126):** `.github/workflows/live-api-canary.yml`, trigger
`workflow_dispatch` only (no push, pull request or schedule), not a required
check, `contents: read` permissions, one ubuntu job on Python 3.12 (30-minute
timeout for rate-limited/retried live requests).

- **Run it:** Actions tab, "Live API canary", "Run workflow". It runs
  `pytest -m live_api tests/test_client.py -q`.
- **Owner setup:** add two repository secrets, `STATSPLUS_TOKEN` and
  `STATSPLUS_LEAGUE_URL` (the **league slug**, e.g., `emlb`, not a full URL;
  the client builds `https://statsplus.net/<slug>/api`). The client reads
  exactly these environment variables
  (`src/statsplusplus/client/statsplus.py`, `_resolve_creds`), so no data
  directory is needed on the runner.
- **Skip behavior:** a step maps the secrets to env and checks whether
  `STATSPLUS_TOKEN` is empty or whitespace-only (a job-level `if: secrets...`
  is not supported). If so, the step writes a `::notice::` and exits 0, so the
  run is green and clearly marked as skipped. A token without a non-blank
  `STATSPLUS_LEAGUE_URL` fails the run.
- **Secrets:** never echoed. The client sends the token in an
  `Authorization: Bearer` header and does not log it; GitHub's masking of
  secret values in logs is a backstop. Secrets are not exposed to pull
  requests from forks.
- **Scope:** the tests pick the season and a sample player from the live league,
  so they need no league-specific constants.

## Priority order

1. **CI workflow** (pytest + mypy on the Python matrix, every push/PR) — highest
   value; nothing runs the suite automatically today.
2. **Fix release bugs** in `start.sh`/`start.bat` (install command + shim
   handling — see separate discussion).
3. **Artifact boot test** in the release workflow.
4. **Playwright rendering check.**
5. **API contract canary.**

## Non-goals
- Chasing code-coverage percentages.
- Mocking the StatsPlus API for "integration" tests — a mock of a contract we
  don't control gives false confidence (a mock would have happily passed the old
  126-col format forever). The value is a canary against the *real* API.
- A heavyweight multi-environment promotion system — there's no environment to
  promote to.

## Recommendation

Do Stages 1–2 first: ~80% of the risk reduction for ~30% of the effort, directly
addressing this session's failures. Stages 3–4 are worthwhile follow-ups, not
blockers.
