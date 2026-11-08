# Handoff — Outcome distribution Phase 6 (docs and release)

Project: `/home/thomas/projects/statsplusplus`. Work on `main` in this checkout (league data and
baselines live in gitignored `data/`). Read first: `design.md` §0, `tasks.md` Phase 6, the
dev-agent steering (end-of-session checklist, steps 11-12), `handoff-phase5.md`.

## State at handoff

Phases 1-5 are committed on `main`, nothing pushed, not released:
`b44119c`, `d69d506` (1), `e1b0cc0`, `34ae177` (2-3), `0b62dea` + `8c08a16` (4a),
`2bbac88` + `5b7e063` (4b), `c425be7` (5: displays). Phase 5 changed no stored number
(`snapshot --tag phase5` identical to `phase4b2`, all three leagues).

What users now see (hitter prospects; pitchers unchanged in v1):
- FV = ladder grade of the distribution mean, shown with **If it works** (5-grade) and
  **Bust %** in lists, player page header, trade cards and CLIs; Career Outcome panel and
  draft board C% / R% / Star% / Bust% read the same distribution (Contributor >= FV 40 WAR,
  Regular >= FV 50, Star >= FV 60, Bust below FV 40).
- **Star % shows `--`** when the ceiling WAR is below the FV-60 WAR (upside tail not modeled
  yet). Display only; stored `star_pct` is unchanged.
- Surplus = expectation over the same distribution.
- Draft board drops the hitter risk penalty and the Acc=L -2 (inside FV); pills re-cut.

## Scope

### 6.1 Doc rewrites (owning Living docs; bump verified line AND `docs/README.md` registry row)
- `README.md` FV section: role anchors, If it works, Bust %, what Star `--` means.
- `docs/valuation_model.md`: FV definition (mean of the distribution), surplus as expectation,
  removal of the prospect development / certainty / option multipliers for hitters.
- `docs/evaluation_system_overview.md`: pipeline entry point; distribution module, outcome
  prior, validation report, `prospect_valuation` as the one pricing entry point.
- `docs/farm_analysis_guide.md`: the FV table becomes role anchors (40 bench ~0.5 WAR ...
  70 ~7.0), `fv_if_works` / `bust_pct` columns, list sort (tier, then `fv_continuous`).
- `docs/tools_reference.md` and `docs/system_overview.md`: already touched in Phase 5; verify
  against code, remove the legacy-engine prose that no longer describes hitters, and document
  `_prospect_macros.html`, `hitter_outcome_probs`, `stored_outcome_display`,
  `outcome_display_from_ratings`.
- Also check `docs/trade_analysis_guide.md` and `docs/prospect_query_guide.md` for the old
  risk-label language; update only if the methodology text is now wrong.
- Changelog: one Session entry; `task_list.md`: remove done items, keep the carried-forward
  ones below. Run `python3 scripts/check_docs.py --strict` once at the end.

### 6.2 Release notes draft (write to `notes.md`; do NOT post or tag)
Title in the dev-agent style (descriptive, not "Session N"). Bullets, one sentence each,
grouped Improvements / Model changes:
- Hitter-prospect FV is the expected role grade, shown with If it works, Bust % and Star %.
- Hitter-prospect surplus is an expectation over the same outcome range.
- Career Outcome panel, draft board columns and profile pills use one vocabulary on the FV
  ladder; Star % shows `--` where the ceiling cannot reach the star line.
- Draft board no longer double-counts hitter risk and Acc=L.
- Pitchers unchanged.
Migration note: each league's numbers update on its next refresh (`fv_calc` must run); until
then the new columns are NULL and displays fall back to the stored risk label.
Preview: `python3 scripts/release.py discord --notes-file notes.md --preview`.

### 6.3 Version bump
**Minor** (model and behavior change). `python3 scripts/release.py prepare --bump minor
--notes-file notes.md --dry-run` first. It runs `pytest -m 'not live_api'`, `mypy` and
`check_docs --strict`, so `test_install_bootstrap` must pass in a normal checkout there.

## Gate: the release waits for Thomas's approval of the notes
Stop after the dry-run and show: the notes, the version, the dry-run output. Do not run
`prepare` for real, push, tag or post to Discord until the notes are approved. After approval:
dev-agent step 12 (push exactly `git push origin main` and `git push origin vX.Y.Z`, then
`release.py discord`, then `release.py verify-release`).

## Carried forward (not Phase 6 work)
- `task_list.md`: migrate the waiver wire and draft-sim output off the risk label; NULL the
  hitter `risk` column once `valuation["type"]` in `web/player_queries.py` no longer reads it.
- Phase 4c: remove the dead `surplus.prospect_surplus` path; make `scripts/prospect_value.py`
  a thin CLI (update `tests/test_prospect_value.py`, `TestProspectSurplus`).
- Not verified in Phase 5: `test_install_bootstrap` was not run in the main checkout, because
  importing `web/app.py` runs `init_schema` over every league under `data/` at import time.
  An equivalent check (both source trees stripped from `sys.path`, app imported from a copy
  with an empty `data/`) passed. Run it where `data/` is disposable, or accept the migration.
- Deferred: upside tail (design section 13), bust-prior tuning, re-measure 23+ closure caps,
  Acc=L as wider uncertainty, accuracy backtest as a permanent tool, Rookie-level hitter
  surplus drift (x1.26 / x1.55 / x1.31 vs Phase 2-3).
- Scratch harness (gitignored): `data/emlb/tmp/acc/`; baselines
  `data/baselines/{baseline-s112,phase1,phase23,phase4a,phase4b,phase4b2,phase5}`.
