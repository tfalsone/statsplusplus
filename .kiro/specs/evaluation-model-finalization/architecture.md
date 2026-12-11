# Evaluation Architecture — One Source of Truth

Status: DRAFT (Session 117). Companion to `design.md` (the model) — this file is the
software design that makes every part of the app tell the same story about a player.
Mapped from branch `model/outcome-distribution` (code as of `ad04eba`).

## 1. Problem

Player value is computed in many places, each with its own copy of part of the model. A
model change has to be made in every copy, and a missed copy shows a different FV, odds or
surplus for the same player on a different page. The spec's model changes (development rates,
outcome shape) touch exactly the logic that is duplicated most.

## 2. Current map (what computes what)

### 2.1 Development (how a player's ratings will change) — seven implementations

| # | Implementation | Where | Used by |
|---|---|---|---|
| D-a | Outcome distribution: stall mass + Beta(closure) | `evaluation/outcome_dist.py` | hitter-prospect FV, odds, surplus (batch), trade calculator |
| D-b | Legacy FV gap closure × bust discount | `evaluation/fv.py` | pitcher FV; hitter fallback without run-space |
| D-c | Young-MLB growth to full ceiling by 28/27 on `DEV_BAT` | `evaluation/player_value.py` + `facet_runs.py` | surplus of young established players (batch and every web recompute) |
| D-d | Debut ramp 60/80/90/100% | `player_value._UNIFIED_WAR_RAMP` | all prospect surplus |
| D-e | Linear ramp to full potential by peak age | `scripts/projections.py` `project_ovr` | depth chart (`team_queries.get_depth_chart`), spring page helpers |
| D-f | 3-scenario career outcome engine | `evaluation/outcomes.career_outcome_probs` | pitcher outcome panel, prospect comps, trade cards, `prospect_value.py` CLI |
| D-g | Cross-sectional `gap_closure` / `age_runway` / `expected_gap` tables | `data/calibrate.py` | D-a, D-b |

### 2.2 Per-year WAR / value — four implementations

| # | Implementation | Where | Used by |
|---|---|---|---|
| W-a | `compute_player_value` (tool/stat blend, ramp, aging, salary, surplus) | `evaluation/player_value.py` | `fv_calc` batch; called directly from `web/player_queries.get_player` (4 sites), `web/queries` (draft pool), `web/team_queries.get_depth_chart`, `web/trade_queries`, `web/offseason_queries` (`_proj_next_war`, `_proj_value_at_year`), `scripts/trade_calculator.py` |
| W-b | `project_war` (own stat blend 0.5^year, own OPS+/ERA/FIP coefficients) | `scripts/projections.py` | depth chart (6 sites in `team_queries`), spring page |
| W-c | Spring slot WAR | `web/offseason_queries._spring_slot_war`, `_spring_slot_rate_war` | spring roster builder |
| W-d | Team projection | `evaluation/team_projection.project_team` | spring page (consumes W-a / W-c output — correct layering) |

### 2.3 FV, odds and surplus — computed outside the batch

| Concern | Batch (stored) | Also computed on the fly in |
|---|---|---|
| FV | `fv_calc` → `player_evaluation` | `get_player` (minor leaguers without a `prospect_fv` row), `queries.get_draft_pool._build_prospect` (with forced `_norm_age` / `_level`), `scripts/farm_analysis.py` |
| Outcome odds | `fv_calc` (`bust_pct`, `star_pct`, `fv_if_works`) + `stored_outcome_display` | `outcome_display_from_ratings` (player page), `career_outcome_probs` (D-f) |
| Prospect surplus | `prospect_valuation.expected_prospect_value` | legacy `scripts/prospect_value.prospect_surplus` (CLI and imported by `get_player`), `scripts/trade_calculator.py` |
| Draft value | — | `scripts/draft_board.draft_value` re-applies risk / accuracy penalties (pitchers) on top of a risk-adjusted FV |

### 2.4 Context and inputs — loaded separately everywhere

| Concern | Sites |
|---|---|
| `model_weights.json` / `tool_weights.json` read directly | 18 files (package, web, scripts) |
| `load_model_weights` | 11 files |
| `dollars_per_war` / `league_minimum` | 8 / 10 files |
| `LeagueConfig()` constructed | 29 files |
| Global state | `scripts/projections._ratings_scale` reads `flask.g` |
| Player inputs | `fv_calc.RATINGS_SQL` reused in `web/player_queries` (3) and `web/queries` (3), each rebuilding the input dict by hand (`_bucket`, `_level`, `_norm_age`, `Ovr`/`Pot` overrides) |
| `assign_bucket` | called in 13 files |
| Layering | `web/` imports `scripts/` modules: `projections` (5 sites), `draft_board`, `draft_settings`, `prospect_value` |

## 3. Principles

1. **Compute once, store, read.** Every player the app displays has a stored evaluation from
   the batch. Pages and CLI tools read it; they do not recompute.
2. **One context.** All league inputs to the model (weights, run-space calibration,
   development rates, $/WAR, minimum salary, arbitration rules, ratings scale) load in one
   function into one immutable object, passed explicitly. No other code reads those files.
3. **One inputs loader.** One query plus one builder turns DB rows into typed player inputs
   (bucket, level key, norm age, floor / ceiling scores). Nobody hand-builds the dict.
4. **One development model, one value path.** A single `project_development` produces the
   distribution of future ratings for every player at every age (prospects and young MLB
   players alike); one per-year value path turns it into WAR, salary and surplus. FV, odds,
   surplus, depth chart, spring and trade numbers all derive from it.
5. **What-ifs go through the same entry point.** Scenarios (a different contract, salary
   retention, role, playing time, future year) are overrides passed to the same function,
   never a re-implementation.
6. **Pure core, thin edges.** Computation stays in `evaluation/` (no I/O, no globals); the
   data layer loads and stores; web and CLI only call the facade and format. The one named
   exception is `evaluation/service.py`, the I/O edge of the package: it takes a connection
   and delegates to `data.evaluation_run`. No other module under `evaluation/` imports
   `statsplusplus.data` (enforced by an architecture test).
7. **Enforced, not hoped for.** Architecture tests fail the build when code crosses these
   boundaries.

## 4. Target architecture

```
  league files ──► config.load_evaluation_context(league_dir) ──► EvaluationContext (frozen)
                                                                        │
  league.db ────► data.player_inputs.load(conn, ids, ctx) ──► PlayerInputs
                                                                        │
                    evaluation.service.evaluate(inputs, ctx, overrides=None) ──► PlayerEvaluation
                      ├─ project_development(inputs, ctx)      (one development model)
                      ├─ value_path(dist, inputs, ctx, overrides) (per-year WAR / salary / surplus)
                      └─ grades(dist, ctx)                     (FV, If it works, odds)
                                                                        │
  data.fv_calc (batch) ── evaluate() for every displayed player ──► player_evaluation (+ value path)
                                                                        │
  data.evaluation_store.get(conn, ids) ◄── web/*, scripts/*  (read)     │
  evaluation.service.evaluate(..., overrides) ◄── what-ifs (trade calc, FA terms, spring, depth chart future years)
  web/display + CLI formatting ◄── one presentation adapter (labels, pills, thresholds)
```

| Module (new or changed) | Responsibility | Replaces |
|---|---|---|
| `models.EvaluationContext` + `config.evaluation_context.load_evaluation_context` | the only reader of weights / run-space / development rates / finance settings; cached per request (`web/context.py`) and per CLI `main()` | 18 direct JSON readers, 11 `load_model_weights`, scattered `dollars_per_war` / `league_minimum`, `projections._ratings_scale` |
| `models.PlayerInputs` + `data.player_inputs` | one SQL + builder (bucket, level key, norm age, floor / ceiling, stats, contract) | `RATINGS_SQL` copies and hand-built dicts |
| `evaluation.service` | `evaluate`, `project_development`, `value_path`, `grades`; `Overrides` dataclass | D-a … D-g, W-a / W-b development and blending pieces, on-the-fly FV / odds |
| `data.evaluation_store` | typed readers of `player_evaluation` and the stored value path | ad hoc SELECTs in web / scripts |
| `data.fv_calc` | loops `evaluate` over every displayed population (prospects, MLB, minor-league veterans, draft pool, FAs) and stores | today's batch plus the on-the-fly fallbacks |
| `web/display` (or package `presentation`) | outcome labels, pill and flag thresholds | thresholds spread across templates, `draft_board`, CLI |
| `projections`, `draft_settings`, `draft_board` core | moved into the package; web stops importing `scripts/` | `web` → `scripts` imports |

## 5. Enforcement

| Mechanism | Rule |
|---|---|
| Architecture tests (pytest, no new dependency: parse imports with `ast`; ratchet allow-list from R1, A4) | `web/` and `scripts/` import evaluation only through `evaluation.service`, `data.evaluation_store`, `config.evaluation_context`; `web/` never imports `scripts/`; nothing in `src/` outside `statsplusplus.web` imports `flask` (amended after R1: the web layer in `src/statsplusplus/web` is allowed to; retiring or finishing that stub package stays with the task-list item "Finish web layer migration", outside Phase R); only `config.evaluation_context` opens `*_weights.json` / `development_rates.json` |
| Research tier (R8) | `scripts/research/` holds model research, calibration and validation tools; it is exempt from the facade rule and nothing outside it (web, production scripts, the package) may import it |
| Stored-evaluation access (rule 6, narrowed after R5) | `web/` and `scripts/` may read the views `prospect_fv` and `player_surplus` in their own SQL (the views are the single definition of each population), and the full-population view `evaluated_player` (all stored evaluations, same definition role); the base table `player_evaluation` and `player_value_path` are read only through `data.evaluation_store`; evaluation dates come only from the store's date helpers (no hand-written `MAX(eval_date)`); only the batch writes any of the four tables. Population filters (who counts as a prospect, an MLB player, an evaluated player) belong in views, not in page SQL: a page that needs a new population gets a view in `data/db.py`, not its own `WHERE` over the base table. Scan: string constants in `web/` and `scripts/`; counts ratchet down |
| Cross-path consistency test (`design.md` §7.3) | stored row, player page, trade calculator, draft board and farm report agree on FV, Bust % and surplus for a sample per league (`tests/test_cross_path_consistency.py`, on the page harness's frozen copies; marker `frozen_data`, skips when the copies are absent, as in CI) |
| Characterization gate | refactor steps are behavior-preserving: `eval_baseline.py snapshot` on frozen data must be byte-identical to the previous step; a step that intentionally changes output says so and gets its own report |
| Types | new modules typed and mypy-clean; dataclasses for every cross-module interface (`EvaluationContext`, `PlayerInputs`, `Overrides`, `PlayerEvaluation`) |
| Docs | `docs/README.md` ownership map and `check_docs.py` `DOC_OWNERSHIP` gain the new modules; `evaluation_system_overview.md` documents the single entry point |

## 6. Refactor plan (Phase R)

Runs after Phase 1 (read-only measurement) and **before Phase 2** (A3): Phase 2 loads the
rates through the context R1 builds, and Phase 3 swaps the development model in one place. Each step is its own commit with a
frozen-data gate.

| Step | Change | Output change |
|---|---|---|
| R1 | `EvaluationContext` + loader (with a slot for `development_rates.json`, filled in Phase 2); migrate every context reader | none (zero diff) |
| R2 | `PlayerInputs` + loader; migrate `RATINGS_SQL` copies and hand-built dicts | none, except the draft-pool forced norm-age workaround (reported) |
| R3 | `evaluation.service.evaluate` wrapping today's code paths (FV, distribution, `compute_player_value`); `fv_calc` calls it and writes `player_value_path` (A2) | none (new table only) |
| R4 | Batch coverage for every displayed population; remove on-the-fly FV / odds / surplus paths (player page fallback, draft pool, `farm_analysis`, legacy `prospect_value.prospect_surplus` on the player page) | yes, where fallbacks disagreed with the batch (reported) |
| R5 | `data.evaluation_store`; web / scripts readers migrate | none |
| R6 | What-ifs through `evaluate(..., overrides)`: trade calculator, offseason (`_proj_next_war`, `_proj_value_at_year`, FA contract terms), depth chart, spring | none for trade / offseason; depth chart and spring change to agree with the player page (reported) |
| R7 | Move `projections`, `draft_settings`, `draft_board` core into the package; one presentation adapter; `draft_value` stops re-applying risk to a risk-adjusted FV | draft-board order for pitchers (reported) |
| R8 | Architecture tests and the consistency test on; delete dead duplicates (`projections.project_ovr`, legacy `prospect_surplus`, D-f once pitchers use the distribution) | none |

After Phase R, the model phases change only `evaluation.service` internals:
Phase 3 replaces `project_development` (D-a … D-g collapse into it), Phase 4 replaces the
distribution shape, and every page follows automatically.

## 7. Decisions

| # | Decision | Recommendation |
|---|---|---|
| A1 | Players without a stored row | **DECIDED (Thomas, Session 117): store every displayed player.** The batch covers every population a page or CLI tool can show (prospects, MLB, minor-league veterans, draft pool, free agents); a coverage test asserts every displayable player has a stored row. Rejected: compute on demand (values can differ by computation time; model work on every page load; a second calling pattern). **R4 note (Thomas, Session 119): foreign / independent-league players (levels 7, 8) and players outside the league's organizations stay unevaluated** (storing them would put them in `prospect_fv` / `player_surplus` and the prospect lists). The player page says "Not evaluated — foreign league / outside the league's organizations"; the coverage test names these exclusions explicitly |
| A2 | Per-year value path | **DECIDED (Thomas, Session 117): store it for batch players; what-ifs recompute through `evaluate(..., overrides)`.** New table `player_value_path` (player_id, year index, season, age, WAR, salary, value, surplus, and since the R6 follow-up `war_rate`, the full-season talent WAR without the playing-time ramp; ~45–65k rows per league), written by the batch from the same `evaluate` call as the totals, read through `data.evaluation_store`. Tests: stored totals equal the sum of the stored years; `evaluate` with no overrides reproduces the stored path. Rejected: recompute per page load (model work on every view), pre-storing common what-ifs (scenario keys and invalidation for one contract length the user may not pick) |
| A3 | Sequencing | **DECIDED (Thomas, Session 117): Phase 1 → Phase R → Phase 2 → Phase 3.** Phase 2's prior and per-league blend load through the `EvaluationContext` built in R1 instead of a loader of its own. Phase 1 is written to the §5 rules (typed, pure core in `evaluation/`, no config reads of its own); each step is reviewed against §5 until the R8 tests are on. Rejected: 1 → 2 → R → 3 (Phase 2 adds a loader R must migrate), R first (delays Phase 1 for no reason), parallel branch (two designs of the same loader) |
| A4 | Architecture-test strictness | **DECIDED (Thomas, Session 117): ratchet from R1.** The four rules (§5) fail the build from R1 except for an allow-list of today's violations; a second test pins the list length to at most the previous step's (same discipline as `TYPING DEBT` in `pyproject.toml`); each R step removes its entries; an empty list is R8's exit condition. Imports are found with `ast` (all import statements, including in-function), not regex. Rejected: warn until R8 (new violations slip in), report only (drift returns) |
| A5 | Rule 6 scope (Thomas, Session 119, after R5) | **DECIDED: narrow, do not move list SQL into the store.** Views are allowed in page and CLI SQL (joins, list queries); the base table and the value path only through the store; dates only from the store; writes only from the batch. Implementation note: the offseason, farm and roster queries need the all-evaluations population, which no existing view defines, so `evaluated_player` (`SELECT * FROM player_evaluation`, created in `data/db.py`) is that population's single definition. Rejected: moving ~45 page queries verbatim into the store (turns it into a page-SQL module); leaving them as violations |
