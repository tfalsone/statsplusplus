---
lane: Standard
kit_version: "d7a0b2e"
issue: ~
ui_change: none
---
# Adopt `wf-kit` Profile, Frontend Guide, Domain-Steering Relocation & Antigravity Domain Skills

**Glossary terms:** active league, FV, Upside, surplus, living doc, guide doc
**Binding ADRs:** None

## Problem
`statsplusplus` currently has no harness-agnostic workflow profile (`.wf/profile.md`), no repo-root `AGENTS.md`, no living `docs/frontend_guide.md` documenting its design tokens and UI modularity rules, no `GLOSSARY.md` or `docs/adr/` index, and keeps 45 KB of domain-persona steering (`trade-analyst.md`, `draft-agent.md`, `beat-reporter.md`) inside always-loaded `.kiro/steering/` — inflating every dev session's token budget while leaving Antigravity without direct access to those 4 personas.

## Outcome & Goal Beyond the Goal
- **Outcome:** `statsplusplus` is cleanly onboarded to `wf-kit` (`kit_version: d7a0b2e`) for both KiroCrew and Antigravity with zero rule duplication: `AGENTS.md`, validated `.wf/profile.md`, `GLOSSARY.md`, `docs/adr/`, `docs/frontend_guide.md` (`Status: Guide`), updated `.github/pull_request_template.md`, domain steering relocated to `.kiro/domain-agents/`, `.kiro/steering/dev-agent.md` aligned with `AGENTS.md`, and thin `.agents/skills/{trade-analyst,draft-agent,beat-reporter,dev-agent}/SKILL.md` wrappers pointing to the canonical steering files.
- **Goal beyond the goal:** Both KiroCrew and Antigravity can develop, review, and run domain workflows on `statsplusplus` seamlessly with lower per-turn context tax and clear frontend/maintainability guardrails.

## Architecture & Modularity Plan
- **Single source of truth:** All 4 domain personas stay in one canonical location (`.kiro/domain-agents/{trade-analyst,draft-agent,beat-reporter}.md` and `.kiro/steering/dev-agent.md`). The 4 Antigravity skills under `.agents/skills/*/SKILL.md` are thin frontmatter wrappers pointing to those canonical files (zero duplicated prose).
- **Workflow adapter files:**
  - `AGENTS.md` (≤ 30 lines): project summary, pointer to `.wf/profile.md`, tier-1 docs, `GLOSSARY.md`, `docs/adr/README.md`, `docs/frontend_guide.md`, and the 5 standing agent permission/guardrail lines.
  - `.wf/profile.md` (`profile_version: 2`, `kit_version: "d7a0b2e"`): must pass `python3 ~/projects/wf-kit/scripts/lint_profile.py --strict` with 0 errors and 0 warnings (prose ≤ 10 non-empty lines).
  - `GLOSSARY.md`: concise domain vocabulary seed (active league, FV, Upside, Risk label, Surplus, Living doc, Guide doc, Historical doc).
  - `docs/adr/README.md` + `docs/adr/0000-template.md`: ADR index and template.
  - `docs/frontend_guide.md` (`Status: Guide`, registered in `docs/README.md` §2 & §3 Guides): documents exact `:root` CSS tokens (`web/static/style.css:1-11`), monospace typography/breakpoints, Jinja macros (`_prospect_macros.html`, `_structure_editor.html`, `pres` global), shared JS (`sort.js`, `money.js`), modular rules for new UI (partials, scoped CSS prefixes/`@layer`, external JS + `<script type="application/json">` / `data-*`, banning new Jinja-interpolated JS), and Playwright multi-route + `axe-core` verification.
  - `.github/pull_request_template.md`: add `Class: A-light | B-default | C-high`, `Workflow kit: <kit_version>`, and UI/accessibility evidence line while preserving existing checkboxes.
- **Steering cleanup:**
  - `git mv .kiro/steering/{trade-analyst,draft-agent,beat-reporter}.md .kiro/domain-agents/` (updating any internal self-reference paths inside those 3 files if they reference `.kiro/steering/<self>.md`).
  - Update `.kiro/steering/dev-agent.md`: align the "Do not run tests" and "Do not push" bullets so they explicitly note the `AGENTS.md` standing exceptions for `wf` tasks (isolated `verify.env` tests and `wf/*` feature-branch pushes; still never push `main` without approved release notes), and link `.wf/profile.md` & `docs/frontend_guide.md`.
- **Docs upkeep:** Update `STRUCTURE.md` and `docs/README.md` (adding `docs/frontend_guide.md` to Guides and `GLOSSARY.md` + `docs/adr/README.md` to Logs/Registries) + `docs/changelog.md`.

## Non-Functional & Rollout
- **Performance / latency / storage budget:** Reduces always-loaded `.kiro/steering/` context by ~45 KB (~12–15k tokens per session). Zero runtime impact on the Flask app or CLI tools.
- **Migration / backwards compatibility / rollout:** Additive docs/config change; zero product code touched. Post-merge, user repoints `~/.kiro/agents/{trade-analyst,draft-agent,beat-reporter}.json` from `.kiro/steering/` to `.kiro/domain-agents/`.

## Acceptance Criteria
- **AC-1:** `AGENTS.md` is ≤ 30 lines, includes the standing agent permission/guardrail lines, and points to `.wf/profile.md`, tier-1 docs, `GLOSSARY.md`, `docs/adr/README.md`, and `docs/frontend_guide.md`. — *Verifier:* `wc -l AGENTS.md` + Axis 2 review.
- **AC-2:** `.wf/profile.md` passes `python3 ~/projects/wf-kit/scripts/lint_profile.py --strict .wf/profile.md` with 0 errors and 0 warnings, and matches the approved 6-line digest (`kit_version: "d7a0b2e"`, `workspace.agent_clone: "~/workplace/agents/statsplusplus"`, `preview_port: 5055`, `axe_gate: true`, `smoke_routes`, `forbidden_paths`, `needs_human`). — *Verifier:* `lint_profile.py --strict`.
- **AC-3:** `docs/frontend_guide.md` carries `Status: Guide`, accurately documents the exact 9 `:root` CSS tokens from `web/static/style.css`, `_prospect_macros.html`, `sort.js`, `money.js`, modular UI rules, and Playwright/`axe` verification, and is registered in `docs/README.md`. — *Verifier:* Axis 2 review + `scripts/check_docs.py --strict`.
- **AC-4:** `trade-analyst.md`, `draft-agent.md`, and `beat-reporter.md` are moved cleanly to `.kiro/domain-agents/` (only `dev-agent.md` remains in `.kiro/steering/`), and `.kiro/steering/dev-agent.md` aligns cleanly with `AGENTS.md` without dropping any existing release/doc checklist steps. — *Verifier:* `ls .kiro/steering .kiro/domain-agents` + diff audit.
- **AC-5:** Four thin Antigravity skills exist under `.agents/skills/{trade-analyst,draft-agent,beat-reporter,dev-agent}/SKILL.md`, each with valid YAML frontmatter (`name` matching directory, concise `description`) pointing to the canonical `.kiro/domain-agents/*.md` or `.kiro/steering/dev-agent.md` file with zero duplicated prose. — *Verifier:* YAML frontmatter parse check + Axis 1/2 review.
- **AC-6:** `GLOSSARY.md`, `docs/adr/{README.md,0000-template.md}`, `.github/pull_request_template.md`, `STRUCTURE.md`, `docs/README.md`, and `docs/changelog.md` are updated; `scripts/check_docs.py --strict` and `mypy` pass cleanly on a clean committed tree with zero local machine paths leaked (other than `workspace.agent_clone` using `~/` portable path). — *Verifier:* `verify.full` on clean committed tree.

## Verification & Gates
- `python3 /home/thomas/projects/wf-kit/scripts/lint_profile.py --strict .wf/profile.md`
- Clean committed tree (`git status --porcelain` empty): `python3 scripts/check_docs.py --strict`, `mypy`, and targeted/full pytest check (note: since PR 2 branches from `main` before PR 1 merges, run pytest with explicit `STATSPP_DATA_DIR=/tmp/statspp-pr2-test` or verify no code changed + `test_architecture.py` & `test_template_js_syntax.py` pass without creating `<worktree>/data`).

## Merge Danger
- **Door:** two-way
- **Class:** B-default (docs, templates, steering relocation, skills — zero product code or CI workflow edits)
- **Blast radius & rollback:** Docs/config/steering files only; revert single squash commit to roll back.

## Non-Goals / Out of Scope
- Modifying `.github/workflows/release.yml` or `ci.yml` (`needs_human` — excluding `.wf/*`, `.agents/*`, `AGENTS.md` from release zip can be a small optional follow-up).
- Editing `~/.kiro/agents/*.json` outside the repo (printed as post-merge step for user after PR 2 merges).
- Changing any Python/HTML/CSS/JS product code.

## Open Questions
- None
