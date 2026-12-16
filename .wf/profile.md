---
profile_version: 2
kit_version: "d7a0b2e"
project: statsplusplus
repo: tfalsone/statsplusplus
default_branch: main
base_ref: origin/main
branch_prefix: "wf/"

workspace:
  agent_clone: "~/workplace/agents/statsplusplus"

tracker:
  mode: light-github
  issues_for: ["multi-pr", "external"]

merge:
  method: squash
  integration_exception: true
  who: human
  classes:
    - {name: A-light, when: "docs, comments, templates, or test-only changes"}
    - {name: C-high, when: "touches needs_human, one-way door, new dependency, or major UI flow", cross_model_review: true}
    - {name: B-default, when: "otherwise"}

verify:
  env:
    PYTHONPATH: "{worktree}/src"
  targeted: "python3 -m pytest -q {tests}"
  full:
    - "python3 -m pytest -m 'not live_api' -q"
    - "mypy"
    - "python3 scripts/check_docs.py --strict"
  perf: ~
  eyetest: ~
  pre_suite_guard: ~
  ci_required:
    - "test (py3.10)"
    - "test (py3.11)"
    - "test (py3.12)"
    - "test (py3.13)"
    - "docs drift (check_docs)"
    - "mypy"

frontend:
  enabled: true
  stack: flask-jinja-vanilla
  guide: docs/frontend_guide.md
  tokens_file: web/static/style.css
  preview_port: 5055
  dev_server_cmd: "flask --app web/app.py run --host 127.0.0.1 --port 5055"
  smoke_routes:
    - "/"
    - "/league"
    - "/team/1"
    - "/team/1/minors"
    - "/player/100"
    - "/offseason"
    - "/settings"
    - "/changelog"
  axe_gate: true
  golden_gate: "python3 scripts/research/page_golden.py"

docs:
  glossary: GLOSSARY.md
  adr_dir: docs/adr
  spec_dir: .kiro/specs
  tier1:
    - PURPOSE.md
    - STRUCTURE.md
    - RULES.md
  checklist: ".kiro/steering/dev-agent.md#End-of-session documentation checklist"
  ownership_map: docs/README.md

standards:
  - ".kiro/steering/dev-agent.md#Code Style & Principles"
  - ".kiro/steering/dev-agent.md#Data Rules"
  - ".kiro/steering/dev-agent.md#Web UI Conventions"
  - "docs/frontend_guide.md"

forbidden_paths:
  - "data/**"
  - "**/league.db*"
  - ".env*"
  - "docs/archive/**"

needs_human:
  - "src/statsplusplus/evaluation/constants.py"
  - "src/statsplusplus/data/db.py"
  - ".github/workflows/**"
  - "pyproject.toml"
  - "docs/whats_new.json"
  - "scripts/release.py"

size_limits:
  ticket_changed_lines: 400
  review_diff_lines: 800

budgets:
  implementer_minutes: 90
  implementer_tool_calls: 400
  reader_words: 400
  fix_rounds: 2

release:
  who: human
  preview_cmd: "python3 scripts/release.py discord --notes-file <notes> --preview"
  prepare_cmd: "python3 scripts/release.py prepare --bump <patch|minor|major> --notes-file <notes>"
  verify_cmd: "python3 scripts/release.py verify-release"
---
# Stats++ Workflow Profile

- Always-loaded dev rules and end-of-session checklists live in `.kiro/steering/dev-agent.md`; domain-persona guides live in `.kiro/domain-agents/` (also wrapped as thin skills under `.agents/skills/`).
- All domain logic lives under `src/statsplusplus/` (`evaluation/` is pure computation; web layer is read-only against SQLite `league.db`).
- Keep `docs/README.md` §2 and `scripts/check_docs.py` `DOC_OWNERSHIP` in sync whenever living docs or owned code paths change.
- Run UI previews and Playwright/`axe-core` sweeps only against fixture/test data — never touch live `data/<league>/league.db`.
