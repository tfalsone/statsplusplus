# Task List

Prioritized, code-verified open backlog for Stats++ (audited against `v1.26.0+`). Completed work lives in `docs/changelog.md`.

**How this backlog is tracked:**
- **`P1` (12) and `P2` (27)** are actively tracked as [GitHub Issues](https://github.com/tfalsone/statsplusplus/issues) (`#15`–`#47`, `#50`–`#55`) with `priority:*`, kind, and `area:*` labels. GitHub Issues is the live source of truth for active discussion and status on these items.
- **`P3` (47) and `Future` (23)** live here cleanly scoped and ready to promote into GitHub Issues when prioritized.
- **Priority rubric:** `P0` = outage/data corruption (0 open); `P1` = verified bug, data integrity/concurrency issue, or broken entry point; `P2` = high-value GM/UI feature, core model/perf/CI improvement, API audit, or key test gap; `P3` = polish, secondary model refinement, or tech debt; `Future` = multi-season data-gated research, major epics, or long-term ideas.

---

## P1 — Verified Bugs, Data Integrity & Broken Entry Points (12 — GitHub `#15`–`#25`, `#50`)

- [ ] **[#15](https://github.com/tfalsone/statsplusplus/issues/15) — Include pending `contract_extensions` in `player_inputs` and unified evaluation surplus/control** *(`bug` / `data, model` / `Standard`)*
  - **Scope:** `src/statsplusplus/data/player_inputs.py:269-292` (`_fill_history`) builds `ContractTerms` solely from `contracts` and ignores `contract_extensions` (fetched in `refresh.py:308-320`, shown on player page via `web/player_queries.py:961-976`). Players with signed extensions are evaluated as entering arb/FA when the current contract expires, omitting extension years, salaries, and option flags.
  - **Done when:** Unit tests verify a player on a 1-year deal + 5-year extension gets combined `years_control`, full salary tuple, extension final-year option flag, and `"contract"` control type in `player_evaluation` and `player_value_path`; players without extensions are unchanged.
- [ ] **[#16](https://github.com/tfalsone/statsplusplus/issues/16) — Validate `experimental_development` settings and guard ratings-scale recalculation with refresh lock** *(`bug` / `web-ui, data` / `Standard`)*
  - **Scope:** `web/settings_routes.py:96-104` writes unvalidated form strings straight into `s["experimental_development"]`. At `L73-79`, changing ratings scale spawns an unguarded daemon `threading.Thread` calling `run_batch()` without `acquire_refresh_lock`, risking concurrent SQLite writes with an active refresh.
  - **Done when:** Tests verify invalid/oversized `experimental_development` inputs are rejected and scale-change recalculation acquires/respects the per-league refresh lock and surfaces errors cleanly.
- [ ] **[#17](https://github.com/tfalsone/statsplusplus/issues/17) — Respect `model_epoch` boundaries across `dev_speed`, `snapshot_deltas`, and `ratings_history` composites** *(`bug` / `data, evaluation` / `Standard`)*
  - **Scope:** `web/player_queries.py:1295-1342` already splits `dev_history` timelines at `model_epoch` boundaries, **but**: (1) `evaluation/constants.py:27` still has `MODEL_EPOCH = 1` (never bumped after §7n stat-blend change); (2) `data/fv_calc.py:237-285` (`_compute_dev_speed_pass`) queries `ratings_history` without filtering on `model_epoch`; (3) `web/player_queries.py:1207-1214` (`snapshot_deltas`) compares the two newest rows ignoring `model_epoch`; (4) `evaluation_engine.py:2451-2476` only updates the latest row. Result: model updates show as fake player development/regression.
  - **Done when:** Unit tests confirm snapshots from a prior `model_epoch` are excluded from `dev_speed` and `snapshot_deltas` (never emitting cross-epoch phantom movement), and `MODEL_EPOCH` policy (bump vs backfill) is documented and enforced.
- [ ] **[#18](https://github.com/tfalsone/statsplusplus/issues/18) — Fix degenerate `_calibrate_scarcity`, audit the scarcity cliff, and check guaranteed years on low-ceiling veterans** *(`bug` / `model` / `Standard`)*
  - **Scope:** `evaluation/constants.py:473-476` (`SCARCITY_MULT_DEFAULT`) jumps `0.0 (42) → 0.50 (48) → 0.90 (51) → 1.0 (53)` — a 3-point cliff nearly doubling surplus. In `data/calibrate.py:1701-1788`, `_calibrate_scarcity` collapses to `{40: 1.0, 80: 1.0}` on vMLB (flattening scarcity to `1.0`). Meanwhile `evaluation/player_value.py:210-233` applies `scar_mult` to positive guaranteed-year blocks (zeroing them for low-ceiling vets) while counting negative blocks in full.
  - **Done when:** Diagnose vMLB's collapse, quantify guaranteed-year impact on low-ceiling vets across leagues, ship a non-degenerate calibrated curve/fallback + policy decision with unit tests.
- [ ] **[#19](https://github.com/tfalsone/statsplusplus/issues/19) — Compute `dev_speed` before evaluation pass so `dev_pace` does not lag by one refresh** *(`bug` / `data` / `S`)*
  - **Scope:** `data/evaluation_run.py:104-113` reads existing `dev_speed` rows during `build_env`, while `data/fv_calc.py:148-157` runs `_compute_dev_speed_pass()` *after* writing `player_evaluation` and `player_value_path`. `dev_pace` always lags by one refresh.
  - **Done when:** Single `fv_calc.run()` after a `ratings_history` update immediately reflects new `dev_speed` in `player_evaluation`/`player_value_path`; a second pass produces identical values.
- [ ] **[#20](https://github.com/tfalsone/statsplusplus/issues/20) — Read latest stored rows in `calibrate.py` `PAP_SCALE` and `COMPOSITE_TO_WAR` so output converges on pass 1** *(`bug` / `data` / `S`)*
  - **Scope:** `refresh.py:1755-1758` runs `calibrate` before `evaluation_engine` and `fv_calc`. `calibrate.py:2233-2241` queries `player_surplus WHERE eval_date = game_date` (0 rows → `$25M` fallback) and `calibrate.py:1342-1346` queries `latest_ratings WHERE composite_score IS NOT NULL` (0 rows → skipped). Also check order-dependence in `tests/test_arb_ceiling_rate_free.py:97-111`.
  - **Done when:** Regression test verifies `PAP_SCALE` and `COMPOSITE_TO_WAR` match between pass 1 and pass 2 on a new `game_date`, and `test_arb_ceiling_rate_free.py` passes in forward and reversed order.
- [ ] **[#21](https://github.com/tfalsone/statsplusplus/issues/21) — Payroll contract list filters 1-year deals using `DEFAULT_MINIMUM_SALARY` instead of active league minimum** *(`bug` / `web-ui` / `S`)*
  - **Scope:** `web/team_queries.py:18, 704` filters 1-year MLB contracts with `c["salary"] > DEFAULT_MINIMUM_SALARY` (`$825K`) instead of `get_eval_ctx().league_minimum` / `get_cfg().minimum_salary`, hiding valid 1-year contracts on lower-minimum leagues (e.g., PPL).
  - **Done when:** Unit test confirms a `$200K` 1-year contract appears on a `$50K`-minimum league (while `$50K` is hidden) and a `$900K` deal is hidden on a `$1M`-minimum league.
- [ ] **[#22](https://github.com/tfalsone/statsplusplus/issues/22) — Make `spp-*` CLI entry points wheel-compatible by moving remaining script logic into `src/statsplusplus/`** *(`bug, tech-debt` / `cli, ops` / `X`)*
  - **Scope:** All 14 `src/statsplusplus/cli/*.py` shims (`pyproject.toml:21-36`) invoke `runpy.run_path(_root / "scripts" / ...)`, which fails in every non-editable wheel install because `scripts/` is outside `src/`. Seven scripts still hold 3,239 lines of domain logic (`farm_analysis`, `roster_analysis`, `trade_targets`, `draft_board`, `standings`, `trade_calculator`, `team_needs`).
  - **Done when:** Core logic moved into `src/statsplusplus/`; `scripts/*.py` reduced to thin wrappers; building a wheel (`python -m build --wheel`), installing into a clean venv outside the repo, and running `spp-* --help` succeeds for all 14 entry points.
- [ ] **[#23](https://github.com/tfalsone/statsplusplus/issues/23) — Unify the two divergent Flask apps into a single `create_app()` factory and add `/offseason` to live-app web smoke** *(`bug, tech-debt` / `web-ui, ops` / `Standard`)*
  - **Scope:** Two divergent Flask apps exist: live 53-route module-level singleton `web/app.py` (used by `start.sh`/`start.bat`) vs broken 4-route factory `src/statsplusplus/web/app.py` (wired to `spp-web` in `pyproject.toml:36`, with empty `routes/api.py` and `routes/settings.py` stubs). Because `web/app.py` is an import-time singleton, `tests/test_offseason.py` still avoids the real app and `/offseason` is excluded from `tests/test_web_smoke.py:_ROUTES`.
  - **Done when:** One canonical `create_app()` serves all 53 routes for both `spp-web` and `start.sh`/`start.bat` (verified by `app.url_map` test); `/offseason` passes `<500` in `tests/test_web_smoke.py` on both `_web_ovr` and `_web_noovr` fixtures in any test order.
- [ ] **[#24](https://github.com/tfalsone/statsplusplus/issues/24) — Pitcher `true_ceiling` exceeds `composite_score` on pitch-only gaps with no tool development path** *(`bug` / `model` / `Standard`)*
  - **Scope:** `data/evaluation_engine.py:2155-2161` passes `potential_arsenal` into `compute_true_ceiling` (`evaluation/ceiling.py:170-173`, `composite.py:699-715`), whereas `compute_ceiling` (`L2148`) passes current `arsenal` and `pitcher_dist.py` develops only the 3 core tools. Pitchers at potential on all 3 core tools still show `true_ceiling > composite_score` on a pitch-only gap despite zero modeled development path.
  - **Done when:** Unit test for a pitcher with `current_tools == potential_tools` and a pitch gap (`arsenal != potential_arsenal`, including 45/65/70 threshold crossings) asserts `true_ceiling == composite_score`.
- [ ] **[#25](https://github.com/tfalsone/statsplusplus/issues/25) — Draft board: prevent prior-draft `/draftv2/` picks from greying out current pool returnees and polluting "My Picks"** *(`bug` / `web-ui, data` / `Standard`)*
  - **Scope:** `web/queries.py:1270-1283` (`get_draft_pool`) detects stale prior-draft picks via an amateur-vs-org check on initial load, but `web/api_routes.py:661-677` (`api_draft_picks`) returns raw `/draftv2/` rows unfiltered. Clicking `"⟳ Update Picks"` (`web/templates/league.html:2880-2897`) merges prior-draft picks into `localStorage`, greying out unsigned returnees in the current pool and showing stale "My Picks". *(Can be simplified via `/draftpool` + `/draftv2/?all=1` in [#53](https://github.com/tfalsone/statsplusplus/issues/53).)*
  - **Done when:** When `client.get_draft()` returns a completed prior draft (drafted players on org rosters + an unsigned returnee in the current pool), `/api/draft-picks` rejects/flags stale picks without greying returnees or polluting "My Picks"; live active-draft picks still update normally; manual "Clear picks" fallback works.
- [ ] **[#50](https://github.com/tfalsone/statsplusplus/issues/50) — Fix HTTP 401 token-expiry handling and migrate client auth to `Authorization: Bearer` header** *(`bug, api` / `data` / `Standard`)*
  - **Scope:** Effective 2026-10-19, StatsPlus returns HTTP `401` plain text for expired/unknown tokens (as well as invalid params). `src/statsplusplus/client/statsplus.py:257-273` only catches `429` and re-raises `401` raw, bypassing `_classify_message()` and `TokenExpiredError`. Also migrate `_fetch()` and `tokencheck()` from `?token=` query params to the preferred `Authorization: Bearer <token>` header.
  - **Done when:** `_fetch()` inspects HTTP `401` bodies via `_classify_message()` (raising `TokenExpiredError` on auth failures and a clear error on invalid params), sends `Authorization: Bearer <token>`, and unit tests in `tests/test_client.py` cover `401` expired token, `401` invalid param, and Bearer header dispatch.

---

## P2 — High-Value Features, Core Model/Perf/CI, API Upgrades & Test Gaps (27 — GitHub `#26`–`#47`, `#51`–`#55`)

### Model & Validation

- [ ] **[#26](https://github.com/tfalsone/statsplusplus/issues/26) — Recalibrate aging curves from longitudinal data: onset age (25–27), 34+ steepening, and survivorship correction** *(`model, bug` / `evaluation` / `X`)*
  - **Scope:** `DEV_*` curves are retired in favor of longitudinal `data/development_rates.py`, but aging still uses hardcoded literature tables (`constants.py:79-89`, `facet_runs.py:78-89`) holding flat through 27–28 (while hitter dev ends ~25), over-projecting ages 34+, and double-counting aging on already-aged current ratings (`docs/evaluation_system_overview.md:650-653`). Build on prior research in `scripts/research/aging_*.py`.
  - **Done when:** Forward-split WAR error across vMLB and PPL improves for ages 34+ and holds/improves across 25–33 without regressing mid-career or prospect valuations; unit tests verify monotonicity and shrinkage.

- [ ] **[#27](https://github.com/tfalsone/statsplusplus/issues/27) — Implement tool-specific position eligibility gating and value-based bucket selection in `assign_bucket`** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** `utils/positions.py:236-336` uses a fixed positional-grade priority cascade (`PotSS >= 50`, `PotCF >= 55`, `+10` drop-down overrides) without tool-specific viability gates (range for CF/SS, arm for 3B/RF) or value-based selection among eligible buckets. *(Note: `fv.positional_access_premium` referenced in old notes has been removed.)*
  - **Done when:** Backtest across vMLB/PPL eliminates miscast low-range CF/SS without spurious COF→CF or 2B→SS flips, and held-out WAR / bucket-centering diagnostics do not regress.

- [ ] **[#28](https://github.com/tfalsone/statsplusplus/issues/28) — Fix depth-chart playing time allocation edge cases (sub-3-game utility spray, bench squeeze, global assignment)** *(`enhancement` / `evaluation` / `Standard`)*
  - **Scope:** Rotating-DH empty slots were mitigated by `web/team_queries.py:1800-1831`, but `src/statsplusplus/projections.py:184-185, 294-489` still (1) sprays utility players with `<3` games at every position across all `viable_positions()`, (2) lets multi-position starters winning multiple slots squeeze dedicated bench backups, and (3) allocates greedily per position instead of globally maximizing team WAR.
  - **Done when:** Benchmark improves PA accuracy (target `>85%` within 100 PA); unit tests cover `<3`-game utility players and multi-position starter + bench backup rosters.

- [ ] **[#29](https://github.com/tfalsone/statsplusplus/issues/29) — Build unified repeatable surplus & trade-equivalence validation suite across leagues** *(`tech-debt` / `evaluation` / `Standard`)*
  - **Scope:** `data/outcome_validation.py` checks FV/outcome flow and `tests/evaluation/` covers unit invariants, but dollar-surplus end-to-end validation remains scattered across one-off `scripts/research/` scripts. Consolidate all 7 checks (top/bottom 25 prospect sanity, cross-position trade equivalence, prospect→MLB crossover continuity, age sensitivity at fixed FV, completed-trade backtest, FA `$/WAR` check, multi-position arb spot-checks).
  - **Done when:** Single runner emits a structured pass/warn report across all 7 checks on any league DB, with pytest smoke coverage on the synthetic fixture league.

### Web UI — High-Impact GM Features

- [ ] **[#30](https://github.com/tfalsone/statsplusplus/issues/30) — Add accessible in-app glossary / contextual help drawer backed by `GLOSSARY.md`** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** No `/help` or `/glossary` route or drawer exists (`web/templates/base.html:19-60`); metric definitions rely on hover-only `title="..."` attributes (`player.html:560-688`), inaccessible to keyboard/touch users and flagged by `docs/frontend_guide.md:44`. `GLOSSARY.md` now exists at repo root.
  - **Done when:** `?` nav button opens a slide-out drawer (or `/glossary`) via click and keyboard (`Enter`/`Space`), closes on `Escape`/backdrop, covers core metrics synced with `GLOSSARY.md`, and passes Playwright + `axe-core` WCAG AA checks.

- [ ] **[#31](https://github.com/tfalsone/statsplusplus/issues/31) — Surface position-relative percentiles and per-facet run breakdown on the player page** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `ratings.positional_percentile` and `positional_median` are already computed (`evaluation_engine.py:2379-2405`) and loaded (`web/player_queries.py:2100-2101`), yet `web/templates/player.html` never renders them, nor per-facet run contributions (`bat_runs`, `br_runs`, `fld_runs`, positional adj).
  - **Done when:** Player page renders position-relative percentiles and per-facet run breakdown for hitters with zero changes to stored grades/surplus; Playwright + `axe-core` pass.

- [ ] **[#32](https://github.com/tfalsone/statsplusplus/issues/32) — Team roster: display vs-LHP / vs-RHP composite ratings when toggling splits** *(`enhancement` / `web-ui, evaluation` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `web/templates/team.html:681-723, 996-1093` swaps stats on `Overall / vs L / vs R` toggles, but keeps `p.ovr` frozen at overall composite. Split tool ratings are already stored in `ratings`.
  - **Done when:** Evaluation helper computes split composites on the same scale as overall; toggling `vs L` / `vs R` on `/team/<tid>` updates rating column, sorting, and CSV export; unit tests verify asymmetric vs symmetric hitters/pitchers.

- [ ] **[#33](https://github.com/tfalsone/statsplusplus/issues/33) — Platoon Finder: surface L/R split hitters across MLB and MiLB rosters** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** Offseason Spring Planning (`offseason.html:1802-1826`) computes platoon badges for projected lineups and `scripts/team_needs.py:92-112` flags weak-side risks in CLI, but there is no in-season/org-wide Platoon Finder across MLB + MiLB. Reuse `project_ops_plus_splits` (`web/team_queries.py:1464`).
  - **Done when:** Unit tests verify configurable split-threshold filtering (`≥15`-pt L/R gap + `≥55` strong side) and `vs LHP`/`vs RHP` labeling; UI filters by hand and level across MLB + MiLB.

- [ ] **[#34](https://github.com/tfalsone/statsplusplus/issues/34) — Add team-page positional needs / `± vs league avg` comparison panel (web counterpart to `team_needs.py`)** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** Depth Chart (`team.html:447-504`) and Organization `Position Depth` (`team.html:524-592`) show positional WAR rank pills, but lack explicit `± vs league avg` deltas (Composite/Ovr, Surplus), severity-flagged upgrade priorities, and platoon flags from `scripts/team_needs.py`.
  - **Done when:** Team page displays `±Avg` vs league positional median and need severity for C–RF/DH/SP/RP sharing backend math with `team_needs.py`; Playwright + `axe-core` pass.

- [ ] **[#35](https://github.com/tfalsone/statsplusplus/issues/35) — Add division rival comparison (record, MLB/farm surplus, FV 50+, payroll) on Team page** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `web/templates/team.html:89-114` shows only W-L/RS/RA standings. `get_power_rankings` (`web/team_queries.py:121-200`) already computes league-wide MLB/farm surplus.
  - **Done when:** `/team/<tid>` compares all division teams on Record/Pyth, Run Diff, MLB Surplus, Farm Surplus, FV 50+, and Payroll matching `get_power_rankings()`/`get_summary()`; handles custom division counts; Playwright + `axe-core` pass.

- [ ] **[#36](https://github.com/tfalsone/statsplusplus/issues/36) — Add Farm System Health summary dashboard to Team Player Development tab** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `web/templates/team.html:855-956` shows Farm Top 15, Depth, and Age Distribution with no org health summary, even though `web/promotion_readiness.py:281` (`compute_team_promotion_readiness`), `dev_speed`, and `milb_perf` already exist.
  - **Done when:** Team Player Development tab renders promotion-ready/knocking counts, dev-pace breakdown, and stats-vs-tools alignment via a partial, degrading cleanly when `dev_speed` is empty; Playwright + `axe-core` pass.

- [ ] **[#37](https://github.com/tfalsone/statsplusplus/issues/37) — Web UI: Custom pool & filterable Prospect Explorer** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `/league` Prospects (`league.html:242-281`) supports only fixed presets (`Top 100`, `Top 30 by Team`, `Top 10 by Position`) + name search, and `/team/<tid>/minors` has no tool-threshold filtering or custom player-ID pool upload.
  - **Done when:** Users can slice (1) league prospects, (2) an org's full MiLB system, or (3) a custom CSV/ID pool with combined filters (pos, level, age, org, FV, ceiling, surplus, tool thresholds), sort, and export filtered CSV; Playwright + `axe-core` pass.

- [ ] **[#38](https://github.com/tfalsone/statsplusplus/issues/38) — Polish Spring Training Opening Day builder: auto-26 audit, lineup calibration & manual 1–9 reorder** *(`enhancement` / `web-ui, evaluation` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** Core model blockers (catcher defense, pitcher SP→RP re-pricing, cache keys) have landed. Remaining: (1) cross-league audit of `_spring_auto_config`, (2) calibrate `_spring_lineup_components` weights (`offseason_queries.py:2870-2912`) and `0.15` WAR auto-platoon margin (`L2193`), (3) persist manual 1–9 batting-order override in `_SPRING_PLAN_KEYS` (`L3381`), (4) optional context-only run-expectancy readout + UI polish.
  - **Done when:** Manual 1–9 overrides round-trip via `/api/spring-plan` and `/api/spring-project`; auto-26 audit findings have regression tests; all 5 Spring views pass Playwright + `axe-core`.

- [ ] **[#39](https://github.com/tfalsone/statsplusplus/issues/39) — Add interactive "My List" manual draft board builder with reorder and export on Draft tab** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `web/templates/league.html:826-847` has read-only `My Picks` and algorithmic `Auto-Draft List`, but no manual user-curated ranking sidebar with add/remove, reorder, `localStorage` persistence, drafted-player greying, and commissioner/StatsPlus ID export.
  - **Done when:** Playwright test adds 3 prospects, reorders via keyboard/buttons, reloads confirming `localStorage` persistence, greys drafted players, and validates both commissioner and ID-only export formats.

- [ ] **[#40](https://github.com/tfalsone/statsplusplus/issues/40) — Parse, display, and optionally weight OOTP draft Bonus Demand from draft pool** *(`enhancement` / `draft, web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `web/api_routes.py:685-717` (`api_draft_pool_upload`) parses only player IDs into `config/draft_pool.json`, discarding Bonus Demand, and `src/statsplusplus/draft/board.py` has no signability/demand weight. *(Live `/draftpool/` now exposes the demand column directly with a team token — coordinate with [#53](https://github.com/tfalsone/statsplusplus/issues/53) to pull demands from API with CSV upload fallback.)*
  - **Done when:** Bonus demands from `/draftpool/` (and uploaded CSV fallback) parse `$2.5M`/`500K`/`Slot`/blank cleanly, render a sortable `Demand` column, and support toggling demand weighting in `board.py` + settings modal.

- [ ] **[#41](https://github.com/tfalsone/statsplusplus/issues/41) — Account for secondary defensive eligibility in draft org-depth needs calculation** *(`bug` / `draft, web-ui` / `Standard`)*
  - **Scope:** `web/team_queries.py:1318-1386` (`get_draft_org_depth`) aggregates `positive_surplus_by_bucket` strictly by primary evaluation bucket, ignoring secondary positions (e.g., SS with 65 `pot_third_b`), producing false-red `needs-gap` indicators on the Draft tab.
  - **Done when:** Unit test verifies secondary-eligible players credit discounted depth to secondary positions and league-average normalization stays calibrated.

### Performance, Data, API & Ops/CI

- [ ] **[#42](https://github.com/tfalsone/statsplusplus/issues/42) — Move default user data directory to OS-standard location + Settings "Data Location" display** *(`ops, enhancement` / `config, web-ui` / `Standard`)*
  - **Scope:** PR #13 shipped `get_data_dir()` / `STATSPP_DATA_DIR` (`config/league_context.py:35-53`), but default still points to `<repo>/data`, `scripts/discord_post.py:11` / `cli/discord_post.py:20` still hardcode `BASE / "data"`, `start.sh`/`start.bat` lack first-run migration, and `web/templates/settings.html` has no "Data Location" display. Unblocks Stage 2 in-app upgrade (see Future: Stage 2 in-app upgrade).
  - **Done when:** Tests verify OS defaults (Windows/macOS/Linux), `STATSPP_DATA_DIR` override precedence, non-destructive migration from `<install>/data/`, zero remaining hardcoded `BASE / "data"`, and Settings displays active path + "Open folder".

- [ ] **[#43](https://github.com/tfalsone/statsplusplus/issues/43) — Eliminate duplicate tool-split fits during refresh and optimize `fv_calc` runtime** *(`perf` / `data` / `Standard`)*
  - **Scope:** On first refresh after a completed season or rates-version bump, `refresh.py:1755-1758` runs tool-split fits twice (`calibrate` → `ensure_development_caches`, then `_run_development_rates` → `write_development_rates`), adding 140–200s on top of ~100s steady `fv_calc` (`outcome_detail.py:326-334`).
  - **Done when:** Tool-split fits execute once per refresh on a version/season bump; `fv_calc` runtime benchmarked and reduced while golden evaluation outputs remain bit-for-bit identical.

- [ ] **[#44](https://github.com/tfalsone/statsplusplus/issues/44) — Decouple 15-year historical team-stats backfill from blocking first-refresh wall-clock** *(`perf` / `data, web-ui` / `Standard`)*
  - **Scope:** `data/refresh.py:964-982` synchronously fetches `/teambatstats` + `/teampitchstats` for up to 15 historical years (`~2 × 62s` render-paced per year = 30+ min), exceeding `web/api_routes.py:881`'s `timeout=600` (10 min) web refresh limit on deep leagues' initial pull.
  - **Done when:** Initial deep-league refresh does not burn 15×2 render windows on the blocking pull (either derived from unpaced player stats or deferred lazily/async), stays well under the web timeout, and preserves `$/WAR` accuracy.

- [ ] **[#45](https://github.com/tfalsone/statsplusplus/issues/45) — Implement Release Pipeline Stages 2–4: zip artifact boot test, Playwright UI check, and live-API canary** *(`ci` / `.github/workflows` / `Standard`)*
  - **Scope:** Stage 1 CI (`.github/workflows/ci.yml`: 3.10–3.13 pytest, blocking `mypy`, `check_docs --strict`) and CI-gated releases (`.github/workflows/release.yml`) are live. Remaining from `docs/testing_pipeline_design.md`: Stage 2 zip-extract boot validation, Stage 3 headless Playwright fixture check, Stage 4 scheduled/manual `pytest -m live_api` canary.
  - **Done when:** Stage 2 extracts actual built zip in clean env and verifies route 200s; Stage 3 Playwright job passes with zero console errors; Stage 4 canary runs via `workflow_dispatch` (graceful when secret unset).

- [ ] **[#46](https://github.com/tfalsone/statsplusplus/issues/46) — Move SQL readers out of `evaluation/arb.py` and `evaluation/war.py` into `data/`** *(`tech-debt` / `evaluation, data` / `Standard`)*
  - **Scope:** `tests/test_architecture.py:262-266` still allowlists `evaluation/arb.py` (`conn.execute` at `L250, 289, 293`) and `evaluation/war.py` (`L272, 283, 289`) in `EVAL_DB_ALLOWED`.
  - **Done when:** `EVAL_DB_ALLOWED` shrinks to `service.py` only; `pytest tests/test_architecture.py` and full suite pass with zero behavioral change.

- [ ] **[#47](https://github.com/tfalsone/statsplusplus/issues/47) — Add missing behavioral regression tests: def-curve centering, `_league_pos_rankings`, and `get_depth_chart` edge cases** *(`tech-debt` / `tests` / `Standard`)*
  - **Scope:** Pitcher stat-blending, OVR-less fixtures, and `ratings_history` write invariants (`tests/data/test_history_write.py`) have shipped. Remaining concrete gaps: (1) zero tests for `facet_runs.calibrate_grade_runs_curve(..., center_grade=...)` and `centered_clamp` in `tests/evaluation/test_defensive_runs.py`; (2) zero coverage for `web/team_queries.py:_league_pos_rankings`; (3) `tests/test_team_queries.py:314-332` `get_depth_chart` tests are shape-only without NULL-OVR / missing-eval / future-year behavioral assertions.
  - **Done when:** New behavioral tests fail if centering/clamping, positional ranking, or depth-chart fallback logic is mutated, and pass in hermetic `pytest -m "not live_api"`.

- [ ] **[#51](https://github.com/tfalsone/statsplusplus/issues/51) — Implement automatic 90-day token rotation via `POST /tokenrefresh/`** *(`enhancement, api` / `data, ops` / `Standard`)*
  - **Scope:** Call `POST /tokenrefresh/` with `Authorization: Bearer <token>` at the start of refresh (safe every run: returns `rotated: false` if `<7` days old) and atomically persist the new token to `state.json` / `app_config.json` before subsequent API calls when `rotated: true`.
  - **Done when:** Unit tests cover `rotated: false`, `rotated: true` atomic persistence + credential update, and `401` expired-token handling (`TokenExpiredError`, no overwrite).

- [ ] **[#52](https://github.com/tfalsone/statsplusplus/issues/52) — Ingest `/finances` (budget, payroll, cash, revenue, market, fan interest) and wire into Offseason/Team pages** *(`enhancement, api` / `data, web-ui` / `Standard`)*
  - **Scope:** Wrap `/finances/` CSV (`year`/`lid` repeatable up to 25), store authoritative multi-year team finances in SQLite (`team_finances`, non-fatal when disabled), auto-seed Offseason FA budget (keeping manual override), and enrich Team Finances & Division Rival comparison (`#35`).
  - **Done when:** Client parsing, disabled-finances handling, DB upsert, and Offseason/Team query consumption are tested and live.

- [ ] **[#53](https://github.com/tfalsone/statsplusplus/issues/53) — Add `/draftpool` and `/draftv2/?all=1` support to replace manual draft CSV uploads and power exact draft order** *(`enhancement, api` / `data, web-ui` / `Standard`)*
  - **Scope:** Wrap `/draftpool/` (remaining undrafted IDs + bonus demands with team token) and `/draftv2/?all=1` (complete draft order including unmade picks). Simplifies `web/queries.py:get_draft_pool`, `#25`, and `#40`, and gives Draft Sim exact upcoming/traded pick slots.
  - **Done when:** Live `/draftpool` + `/draftv2/?all=1` drive the Draft board automatically when active (with CSV fallback), covered by client and draft-board tests.

- [ ] **[#54](https://github.com/tfalsone/statsplusplus/issues/54) — Build polite historical ratings backfill CLI (`spp-backfill-ratings`) via `/ratings?date=YYYY-MM-DD`** *(`enhancement, api` / `data, model, cli` / `Standard`)*
  - **Scope:** Add `date=YYYY-MM-DD` support to `start_ratings_export`/`get_ratings` (recognizing the `AsOf` column and past-date plain-text errors) and build a resumable CLI pacing `>=15` min between uncached dates to backfill 5+ years of `ratings_history` (unblocking new-league `dev_speed` and multi-season model research).
  - **Done when:** Unit tests cover `date=` validation, `AsOf` header repair, 15-min rate-limit backoff, and idempotent resumability across runs.

- [ ] **[#55](https://github.com/tfalsone/statsplusplus/issues/55) — Batch `/player*statsv2` calls (repeatable `year`/`lid`) and use incremental `/gamehistory?start=` in `refresh.py`** *(`perf, api` / `data` / `Standard`)*
  - **Scope:** Allow sequence `year`/`lid` (chunked `<=25` per request) and `level` on `get_player_*_stats`, plus `start`/`end`/`lid`/repeatable `year` on `get_game_history`. Collapse 30–100+ sequential stat calls in `refresh.py:929-1148` into batched requests and incremental game-history pulls.
  - **Done when:** Unit tests verify repeated-param URLs, `>25` chunking, HTTP `204` handling, and identical DB upsert rows with dramatically fewer HTTP calls.

---

## P3 — Polish, Secondary Model Refinements & Tech Debt (47)

### Web UI Polish & Minor Features

- [ ] **Don't label "Bust" as "Most likely grade" in prospect chip tooltips (+ clean up unused `outcome_chart`)** *(`enhancement` / `web-ui` / `S`)*
  - **Scope:** Player page §6z `outlook_panel` already dropped the bar tag, but `evaluation/outcome_view.py:34-36, 127-137` still puts `"Most likely grade: Bust"` in prospect chip tooltips (`_prospect_macros.html:32`, `league.html:1150`). Also retire unused `outcome_chart` (`web/player_queries.py:1611`).
  - **Done when:** Unit test asserts `outcome_view.chip()` never prints `Most likely grade: Bust` when non-Bust buckets exist; web smoke passes.

- [ ] **Add plain hover tooltip for unprojected learning pitches (`<= 25` current)** *(`enhancement` / `web-ui` / `S`)*
  - **Scope:** `outcome_detail.py:286-289` skips pitches with `cur <= 25`, leaving `rail_row` (`player.html:22-25`) with no hover even when potential > current. Emit a plain hover message (`"new pitch, not projected yet"`) in `player_views.tool_projections`.
  - **Done when:** Unit + HTML test confirms a `20/55` pitch displays the tooltip without drawing projection rail segments.

- [ ] **Use plain grade bar (or document why) for BABIP Allow in pitcher ratings panel** *(`tech-debt` / `web-ui` / `S`)*
  - **Scope:** `web/templates/player.html:60` wraps `BABIP Allow` in `tool()` even though `pbabip` is held fixed and never projected (`pitcher_dist.py:287`). Switch to `grade()` or document the intentional `tool()` fallback.
  - **Done when:** Pitcher ratings panel renders cleanly with and without PBABIP; web smoke passes.

- [ ] **Surface stamina-based SP/RP role hint in team/farm depth views for `<20 IP` low-stamina pitchers** *(`enhancement` / `web-ui, cli` / `S`)*
  - **Scope:** MLB reliever usage is fixed (`pitcher_role.py`) and stamina is intentionally excluded from `bucket` (Decision P2). Reuse `offseason_queries._pitcher_role`'s display hint (`st < 40` → RP, `st < 48` → swing) in `web/team_queries.py` depth/farm views and fix stale comment at `offseason_queries.py:254`.
  - **Done when:** Starter-labeled pitcher with `<20 IP` and `st < 40` keeps `bucket == "SP"` while displaying a relief/swing hint; unit tests cover `<40`, `40–47`, `>=48`.

- [ ] **Surface `dev_speed` pace badges on minor-league affiliate roster pages (`team_minor.html`)** *(`enhancement` / `web-ui` / `S`)*
  - **Scope:** Remaining model sub-items were superseded by P3/outcome-dist/§6m; only `web/templates/team_minor.html` still omits `dev_speed` pace badges (present on player/team/league/offseason views).
  - **Done when:** `team_minor.html` displays `dev_speed` badges with graceful empty fallback, verified by route/template test.

- [ ] **Player page: show observed `G / FPCT / ZR` alongside each position in the Positions panel** *(`enhancement` / `web-ui` / `S`)*
  - **Scope:** Stats tab (`player.html:1618-1656`) already shows MLB fielding stats, but the Ratings `Positions` table (`player.html:136-146`) shows only OOTP ratings. Join career/recent `G`, `FPCT`, and `ZR` per rated position (including MiLB `fielding_stats` where available).
  - **Done when:** Multi-position player shows rating + `G / FPCT / ZR` per position (and `—` for 0 games); zero-fielding players render cleanly.

- [ ] **Surface calibration confidence / sample sizes (`calibration_n`) and pooled-fallback indicators in the UI** *(`enhancement` / `web-ui` / `S`)*
  - **Scope:** `calibrate.py` persists `calibration_n` and logs pooled-spine fallbacks, but `web/` never displays them. Show calibration date, sample sizes, and pooled/prior-only status in Settings/League diagnostics (plus evaluate small-sample prior shrinkage on hitter offensive weights).
  - **Done when:** Settings/diagnostics view renders `calibration_n`, date, and fallback flags, verified by route/template test.

- [ ] **Surface "Already up to date" status and add `--force` refresh option in web UI** *(`enhancement` / `web-ui` / `S`)*
  - **Scope:** `web/api_routes.py:886-906` ignores `"Already up to date"` in `refresh.py` stdout and prints `"Refreshed to <date>"`, and `POST /refresh` accepts no `force` flag (`base.html:153-157`). Surface the skipped status and add a low-friction Force re-pull option.
  - **Done when:** Unit tests verify `--force` forwards iff `force=true`, and skipped runs report `"Already up to date"`.

- [ ] **Trade calculator (CLI & web): flag stat-vs-ratings WAR divergence (`>1.5 WAR`)** *(`enhancement` / `cli, web-ui` / `S`)*
  - **Scope:** `player_evaluation` already stores `tool_war` and `stat_war`, yet `scripts/trade_calculator.py:152, 176` and `web/trade_queries.py:191` hardcode `"flags": []` (CLI `L236` already prints `d['flags']`). Populate a directional flag when `|stat_war - tool_war| > 1.5`.
  - **Done when:** Unit tests cover `>1.5`, `<=1.5`, and `stat_war is None` in both CLI and web trade payloads.

- [ ] **Player Development tab: rating change summary bullets, level promotion markers, and responsive SVG charts** *(`enhancement` / `web-ui, data` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** Enhance `web/templates/player.html:834-989, 1283-1362`: (1) concise rating-change bullets respecting `model_epoch`; (2) persist `level` in `ratings_history` (`data/db.py:256-285`) and plot promotion markers on the x-axis; (3) make `.dev-chart-svg` genuinely responsive at 375px/768px (replacing fixed `height:220px`).
  - **Done when:** Migration + query tests pass; Playwright verifies bullets, level markers, and zero overflow at 375px/768px.

- [ ] **Extend Organization Position Depth into 3-tier pipeline view (MLB Starter → AAA/Bridge Depth → Top Prospects)** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `web/templates/team.html:524-592` already pairs MLB Starter → single Top Prospect; add the middle AAA/MLB-ready bridge depth tier (including non-prospect 40-man depth) and secondary prospects per bucket.
  - **Done when:** Organization tab displays 3 tiers per position bucket, handles empty tiers cleanly, and passes Playwright + `axe-core`.

- [ ] **Add level-relative stat percentile column to prospect lists (and optional headline badge on player page)** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** Player page already shows full MiLB level-relative percentiles (`web/percentiles.py`); expose a compact sortable level-relative OPS/ERA percentile column on Farm Top 15, `/team/<tid>/minors`, and `/league` Prospects.
  - **Done when:** Prospect tables display sortable level-relative percentiles matching `web/percentiles.py` (with `—` when unqualified); Playwright + `axe-core` pass.

- [ ] **Store historical power-ranking snapshots and display rank trend indicators (`▲/▼/—`) on League page** *(`enhancement` / `data, web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `get_power_rankings` (`web/team_queries.py:121-200`) computes ranks dynamically with no snapshot persistence. Persist per-`game_date` ranks during refresh and display accessible rank deltas on `web/templates/league.html:90-122`.
  - **Done when:** Refresh persists snapshots; ≥2 snapshots render accurate accessible deltas; 1 snapshot degrades cleanly to `—`.

- [ ] **Add post-draft team haul summary and grades view on League Draft tab** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** `web/queries.py:1257-1306` and `league.html:749-855` have no post-draft summary state. Summarize each team's drafted surplus, FV 50+/45+ counts, best value pick, and relative haul grade once picks exist.
  - **Done when:** Fixture draft picks rank all drafting teams accurately by drafted surplus/FV and handle partial drafts cleanly.

- [ ] **Support league-scoped team logos (with monogram fallback) in team/player headers and standings** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** Must be league-agnostic (not hardcoded to 34 eMLB teams): resolve optional per-league logo assets (`data/<slug>/logos/<team_id>.png`) with clean generated SVG monogram fallback and `alt` text.
  - **Done when:** Teams with logo files render crisp `<img>` badges; teams without render fallback badges with zero 404s across eMLB and non-eMLB fixtures.

### Offseason & API Enhancements

- [ ] **Auto-enable Offseason page and auto-detect 6-station offseason sub-phase with manual override** *(`enhancement` / `web-ui` / `Standard`)*
  - **Scope:** `web/app.py:194-201, 517-523` still relies exclusively on manual `state.json` flags. Wire `season_clock.determine_phase()` for auto-enablement and infer default station across all 6 phases (`season_review`..`spring`) from DB transition signals while honoring manual overrides.
  - **Done when:** Tests verify `PHASE_OFF` auto-enables, `PHASE_REGULAR` stays hidden unless forced, and sub-phase detection respects manual `/api/set-offseason-phase` overrides.

- [ ] **Rework Offseason FA market board with needs-first positional grid and value-vs-cost context** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** Upgrade `web/templates/offseason.html:308-403` from a flat filterable table to a needs-first positional grid paired with the FA budget cart and visual value-vs-cost comparison.
  - **Done when:** Positional grid maps roster holes to top FAs, clicking updates FA cart & remaining `fa_budget`, and `tests/test_offseason.py` passes.

- [ ] **Refine FA `recommended_contract` with market tax, positional scarcity, and pipeline-aware term length** *(`enhancement` / `config, web-ui` / `Standard`)*
  - **Scope:** Upgrade `config/finance_settings.py:109-165` (`recommended_contract`) while preserving `{"aav", "years", "total"}` to incorporate market tax, positional scarcity, and org prospect ETA length shortening; update stale `(proj WAR × $/WAR)` tooltips in `offseason.html:342, 365, 397`.
  - **Done when:** Unit tests verify return shape, shorter term when near-ETA org prospect exists, and monotonicity; offseason and player queries agree.

- [ ] **Fetch and store anonymous OSA ratings (`/ratings?osa=1`) for scouted-vs-OSA comparison** *(`api` / `client, data, web-ui` / `Standard`)*
  - **Scope:** Add anonymous fetch path (`osa=True`, no `token=`) in `client/statsplus.py:506-532` with 15-min IP cooldown handling, separate OSA storage in `db.py`/`refresh.py` (non-fatal on rate-limit), and scouted-vs-OSA divergence indicators.
  - **Done when:** Client tests verify `?osa=1` omits `token=`; DB upsert keeps OSA separate from scouted `ratings`; refresh degrades gracefully on rate limit.

- [ ] **Ingest `/ballparks` park factors in refresh, display on team pages, and evaluate stat normalization** *(`api` / `data, web-ui` / `Standard`)*
  - **Scope:** `client/statsplus.py:501-503` (`get_ballparks`) has zero callers. Add `ballparks` table in `db.py`, non-fatal upsert in `refresh.py`, and park-factor display on team pages.
  - **Done when:** Idempotent migration + upsert tests + team-page rendering test + non-fatal refresh error handling.

- [ ] **Ingest `/schedule` for remaining schedule, Strength of Schedule, and season-phase detection** *(`api` / `data, web-ui` / `Standard`)*
  - **Scope:** Wrap `/schedule/` (`lid`, `all=1`, `tid`, `start`, `end`) to store current-season played + unplayed games, surface remaining schedule & Strength of Schedule on Team/League pages, and assist automatic season-phase detection.
  - **Done when:** Client + DB upsert tests pass; Team/League views display remaining games and opponent-strength summary gracefully in season and offseason.

- [ ] **Explore `/atbats` Statcast & advanced split integration (`exit_velo`, `launch_angle`, `sprint_speed`, `hit_xy`, BvP)** *(`api, enhancement` / `data, web-ui` / `Standard`)*
  - **Scope:** `/atbats/` exposes current-season per-PA play-by-play with batted-ball Statcast columns (`sprint_speed` OOTP27+), count/base/leverage splits, batting-order `spot`, and BvP matchups (1 req/60s/team; wiped by OOTP at season rollover). Design compact archiving/aggregation and player-page Statcast/split surfacing.
  - **Done when:** Design spec settles rollover archiving & storage budget; client handles `"At-bat data has not been imported..."` cleanly; player-page batted-ball/split summary tested.

- [ ] **Ingest `/votes` for player award/HOF history, League Awards, and Offseason Season Review recap** *(`api, enhancement` / `data, web-ui` / `Standard`)*
  - **Scope:** Wrap `/votes/` (`allstar`, `gg`, `ss`, `mvp`, `cy`, `rookie`, `reliever`, `gm`, `hof`; multi-year JSON, token-only, 10 req/min/team; handles `"Voting is still open..."`) to display award/HOF voting badges on player pages and season-review summaries.
  - **Done when:** Client handles open-window plain-text responses and all 3 ballot shapes (position, ranked, HOF); stored award results render on player/offseason views with unit tests.

- [ ] **Store newly documented `/players` and `/gamehistory` fields (`college`, `hsc_status`, `nick_name`, `last_team_id`, birth info, `cg0`/`cg1`, pitcher names)** *(`api` / `data` / `S`)*
  - **Scope:** Add idempotent schema columns and upsert mapping in `src/statsplusplus/data/db.py` and `refresh.py` for the 7 new `/players` columns (`college`, `hsc_status`, `nick_name`, `birth_city`, `birth_state`, `birth_nation`, `second_nation_id`) plus `last_team_id`, and Sept-2026 `/gamehistory` fields (`winning/losing/save/starter0/starter1_name`, `cg0`, `cg1`).
  - **Done when:** Migration and upsert unit tests verify backward-compatible null handling on older CSVs and populated values on current CSVs.

### Model Refinements & Calibration Checks

- [ ] **Audit hitter age-19 development prior row against measured cycle rates** *(`model` / `data` / `S`)*
  - **Scope:** Verify `DEVELOPMENT_PRIOR["hitters"]["ages"][19]` (`constants.py:253-255`, `development_prior_hitters.py:64`) against freshly measured rates; regenerate if discrepant or close with recorded check.
  - **Done when:** Comparison report recorded; any update passes `pytest` and eval golden checks.

- [ ] **Value two-way players across both hitting and pitching sides** *(`enhancement` / `model` / `Standard`)*
  - **Scope:** `evaluation_engine.py:2026, 2057` and `evaluation_run.py:632-860` value two-way players on their primary side only (unlike `stat_peak_war` in `war.py:171-172`). Combine batting + pitching tool value accounting for playing-time split.
  - **Done when:** Unit + integration tests confirm a two-way player's tool WAR, composite, and surplus exceed either single-side valuation alone while respecting playing-time constraints.

- [ ] **Model Super Two arbitration eligibility via `2.xxx` service-time cohort ranking** *(`enhancement` / `evaluation` / `Standard`)*
  - **Scope:** `arb.py:159, 315, 346-355` uses flat `ARB_ELIGIBILITY_SERVICE_YEARS = 3`. Rank `2.xxx` service-time players league-wide against a configurable Super Two cutoff (default ~17%) to assign 4 arb years (0 pre-arb left).
  - **Done when:** Unit tests verify top-cutoff `2.xxx` players get 4 arb years, bottom cohort keeps 1 pre-arb + 3 arb, and perpetual-arb leagues are unaffected.

- [ ] **Model counterfactual SP↔RP Stuff adjustment from pitch arsenal shape for role mismatches and role what-ifs** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** `pitcher_role.py` stopped stamina-based batch rerouting, but SP→RP what-if re-prices and usage-vs-label overrides still feed wrong-role `Stf` into `pitcher_runs.py`. Fit OOTP's SP↔RP Stuff delta from arsenal shape and apply when `eval_role != listed_role`.
  - **Done when:** Fitted Stuff-delta validated on held-out role-switchers in `ratings_history`; unit tests verify concentrated-arsenal SP→RP boosts `Stf` while flat arsenals barely move.

- [ ] **Align MLB composite stat-blend weights with capped `stat_war_weight` projections** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** Projections now cap `stat_war_weight` at `0.30` (hitter/SP) / `0.35` (RP), but MLB pitchers in `evaluation_engine.py:2275-2293` still call legacy `compute_composite_mlb` (`composite.py:829`) blending up to `0.60` stat weight. Audit and align composite stat caps with `stat_war_weight`.
  - **Done when:** Held-out check confirms composite-vs-projection alignment improves for established MLB players without degrading next-season WAR R².

- [ ] **Migrate pitcher composite/ceiling and fan/aging display lines onto the pitcher run spine** *(`tech-debt, enhancement` / `evaluation, web-ui` / `Standard`)*
  - **Scope:** Pitcher WAR/FV/surplus and the bell chart (`player_views.py:151-160`) already use `pitcher_runs`, but pitcher display `composite_score`/`ceiling_score` (`composite.py:645`), fan chart `_linear_comp` (`outcome_detail.py:324, 334`), and aging line `pts_per_war` (`service.py:708-721`) still use grade-space/linear approximations. Derive a pitcher runs/WAR→composite chain and retire legacy pitcher grade-space composite.
  - **Done when:** Pitcher composite, ceiling, `pitcher_detail`, and `aging_composites` route through `pitcher_run_space` (with uncalibrated fallback); monotonic vs spine WAR; golden/invariant tests pass.

- [ ] **Smooth lumpy pitcher-tool survival curves on player rating rails** *(`enhancement` / `model, web-ui` / `Standard`)*
  - **Scope:** Finite replayed paths (`table.n = 512` in `outcome_detail.py:337-345`) cause non-monotone interior jumps on ~2.5–6.6% of pitcher tool rails (`player_views.py:275-280`). Evaluate more paths or bridged smoothing if noticed in practice.
  - **Done when:** `player_views.is_uneven` rate drops to ~0% on pitcher tool rails without degrading per-level probability calibration.

- [ ] **Research & model L/R platoon exposure and partial-PA platoon value in hitter WAR/surplus** *(`model` / `evaluation` / `X`)*
  - **Scope:** Outside Spring Training (`slot_facets.py:16-39`), individual hitter WAR/surplus use overall ratings plus a flat `-5` weak-platoon FV penalty (`fv.py:42-59`). Research partial-PA platoon value on the run-space spine.
  - **Done when:** Empirical validation quantifies platoon-bat realized WAR across vMLB/PPL; if shipped, platoon hitters gain realistic partial-PA surplus without inflating everyday players.

- [ ] **Surface calibrated projected MLB stat lines (wOBA/OPS+, ERA/FIP) on prospect, draft, trade, and farm views** *(`enhancement` / `web-ui` / `Standard`)*
  - **Scope:** `project_war`/`project_ovr` were already removed from `projections.py`, and calibrated `proj_woba` / `pitcher_runs` rates now exist. Surface consistent projected stat lines via `evaluation.service` / `projections.py` on prospect/draft/trade/farm views.
  - **Done when:** Target views render projected stat lines without duplicating model formulas outside `evaluation/`.

- [ ] **Research (`Needs Repro/Decision`): verify whether extreme one-tool profiles still over-project under `v1.26.0`** *(`research` / `evaluation` / `Standard`)*
  - **Scope:** Since Koba's report, §6h added the pitcher control/movement knot at 60 (`pitcher_runs.py:310-375`) and draft board added `contact_floor_scale`, while modern run-space hitter composite (`composite.py:563-566`) bypasses `HITTER_IMBALANCE_*`. Measure predicted vs realized WAR residuals stratified by tool spread before changing formulas.
  - **Done when:** Read-only `scripts/research/` residual table by tool spread (`<15`, `15–25`, `>25`) for hitters & pitchers with sample sizes and explicit go/no-go decision.

- [ ] **Research (`Needs Repro/Decision`): re-measure PPL FV / ceiling-score distribution under `v1.26.0`** *(`research` / `evaluation` / `Standard`)*
  - **Scope:** Old `Acc=L` discounting lever was falsified in §5b/§5h, and `v1.26.0` moved to per-league longitudinal development + Arm G gap-terciles. Re-measure PPL's current 60+ FV counts and teen calibration vs vMLB/eMLB before making any upstream change.
  - **Done when:** Reproducible diagnostic comparing `v1.26.0` FV tier counts and teen realized WAR across PPL, vMLB, and eMLB, with keep/change decision.

### Tech Debt, Performance & Hygiene

- [ ] **Remove dead carrying-tool bonus plumbing (`carrying_tools.py`, calibration, and engine config)** *(`tech-debt` / `model, data` / `S`)*
  - **Scope:** `ct_bonus` is hardcoded `0.0` (`evaluation_engine.py:2085-2253`) and removed from UI, yet `evaluation/carrying_tools.py`, `ceiling.py` `ct_config`, `calibrate.py:_calibrate_carrying_tools`, and their tests remain. Keep live display helper `identify_carrying_tools`.
  - **Done when:** Zero grep hits for `carrying_tool_bonus`/`carrying_tool_config`/`carrying_tools.py`; `pytest` green; evaluation outputs unchanged.

- [ ] **Extract inline evaluation model constants into `evaluation/constants.py`** *(`tech-debt` / `model` / `S`)*
  - **Scope:** Centralize magic numbers from `player_value.py:618` (`arb_ovr`), `fv.py:224-243` (`base_discount`/`gap_scale`), `surplus.py:240-244` (`_BASE_SHIFT`/`_DEF_SCALED`), and unnamed pitch seed in `outcome_detail.py:294`.
  - **Done when:** Named constants live in `evaluation/constants.py`; full `pytest` passes with identical outputs.

- [ ] **Deduplicate `gap_band`, war saturator, and linear solver helpers in `evaluation/`** *(`tech-debt` / `model` / `S`)*
  - **Scope:** Consolidate `gap_band`/`gb`/`_gap_band` (`development.py:49`, `gap_cells.py:69`, `pitcher_dist.py:136`), `_Saturator` (`pitcher_dist.py:255`) vs `facet_runs.saturate_war`, and `_solve`/`_inverse` (`pitcher_runs.py:61`, `pitcher_perf.py:67`).
  - **Done when:** One canonical helper each + writer/reader boundary-key test for `gap_band`; full `pytest` passes.

- [ ] **Clean up remaining §7a review nits (`R3#13` DPW seed, `R6#7`/`R6#8` test hygiene, `R7#7` script)** *(`tech-debt` / `data, tests` / `S`)*
  - **Scope:** (1) Align `refresh.py:1282-1329` (`_refresh_dollar_per_war`) `skip` handling with post-season valuation; (2) isolate `tests/test_model_epoch.py:88-125` mutations to per-test tmp copies; (3) expand `tests/test_page_golden.py` beyond exit-code/refusal checks; (4) parameterize hardcoded names/team `57` in `scripts/research/arb_gate_report.py:26-27, 108`.
  - **Done when:** All 4 nits fixed; `test_model_epoch.py` and `test_page_golden.py` pass in any order.

- [ ] **Backfill `player_league_id` during refresh and tighten `primary_league_predicate` NULL allowance** *(`tech-debt` / `data` / `S`)*
  - **Scope:** `data/db.py:531-555` still permits `player_league_id IS NULL`. Backfill `player_league_id` via team→league mapping (`/lgdata`) in `refresh.py` and tighten the predicate for multi-league DBs.
  - **Done when:** Zero active team-rostered level-1 players have NULL `player_league_id` after refresh; tests verify non-primary exclusion and single-league (`primary_league_id=None`) compatibility.

- [ ] **Audit remaining `composite` consumers in `evaluation/` to retire legacy composite-anchored leftovers** *(`tech-debt` / `model` / `S`)*
  - **Scope:** Primary hitter/pitcher WAR paths migrated off `COMPOSITE_TO_WAR`. Audit remaining `composite` reads in `player_value.py:373, 397, 439-446, 451-452, 470, 479, 501, 571`, `ceiling.py:105, 134, 137, 185`, and `dev_speed.py:241-264`.
  - **Done when:** Every remaining `composite` consumer signed off as intentional or migrated, with `pytest` green.

- [ ] **Audit remaining legacy non-distribution surplus multipliers and near-maxed blend guard in `player_value.py`** *(`tech-debt` / `model` / `Standard`)*
  - **Scope:** Distribution prospects neutralize dev/cert/option multipliers and skip the near-maxed blend (`player_value.py:394-400, 450-482`), and RP discount is gone. Audit whether `effective_dev_discount`/`effective_cert_mult`/`option_mult` and `NEAR_MAXED_*` are still needed on crossover (`0 < sc < 1`), `--fv` what-if, and uncalibrated fallback paths.
  - **Done when:** Written audit + PR simplifying/removing redundant legacy guards with before/after surplus impact checks and passing `pytest`.

- [ ] **Store generated development priors (including `DEVELOPMENT_PRIOR`) as compact package data files** *(`tech-debt` / `data, model` / `Standard`)*
  - **Scope:** Move the 224-line `DEVELOPMENT_PRIOR` (`constants.py:236-459`) and ~2.49 MB of `evaluation/development_prior_*.py` generated dicts into compact package data (e.g., compressed JSON loaded & cached via `importlib.resources`, declared in `pyproject.toml`), updating generator scripts.
  - **Done when:** Loaders return bit-for-bit identical structures in both editable and wheel installs; `pytest` passes.

- [ ] **Reconcile `ratings.ceiling_score` (age-blended) vs `ratings.true_ceiling` / `player_evaluation.ceiling` (unblended)** *(`tech-debt` / `data` / `Standard`)*
  - **Scope:** Old PAC suspicion is obsolete. Today `ratings.ceiling_score` stores age-blended `compute_ceiling()` while `player_evaluation.ceiling` stores unblended `true_ceiling` (`player_inputs.py:199`), and `dev_speed` (`fv_calc.py:238`) reads `ratings_history.ceiling_score`. Standardize on one documented canonical ceiling or rename unambiguously.
  - **Done when:** Consistency test verifies 100% documented agreement across `ratings`, `ratings_history`, `player_evaluation`, `dev_speed`, and web/CLI queries.

- [ ] **DB & web hygiene: auto-closing connection context manager, remove `row_factory = None`, and friendly HTML/JSON 500 handlers** *(`tech-debt` / `data, web-ui` / `Standard`)*
  - **Scope:** (1) `data/db.py:34-62` docstring misleadingly suggests `with get_connection()` closes the connection (in `sqlite3`, `__exit__` only commits/rolls back); add a true closing context manager for scripts; (2) eliminate remaining `conn.row_factory = None` mutations (`evaluation/service.py:586-615`, `data/pitcher_spine_data.py:78-102`, `src/statsplusplus/web/routes/team.py:118`); (3) upgrade `@app.errorhandler(Exception)` (`web/app.py:165-170`) to return JSON 500 for `/api/*` and styled HTML 500 for browser routes when `DEBUG=False`.
  - **Done when:** Zero `row_factory = None` in `src/`/`web/`; unit tests verify auto-close on exit/exception and JSON vs HTML 500 envelopes.

- [ ] **Rebalance test suite: add multi-step pipeline invariants, prune trivial smoke tests, formalize pytest tiers** *(`tech-debt` / `tests` / `Standard`)*
  - **Scope:** Building on `test_history_write.py` and `test_cross_path_consistency.py`, add multi-step pipeline invariants (mixed-scale composite agreement, same-refresh calibration effect), prune trivial `*_returns_dict` smoke tests (`tests/test_team_queries.py:57-332`), and formalize tiered pytest markers.
  - **Done when:** Multi-step invariant tests pass in CI; agreed tiers documented and enforced via pytest markers.

- [ ] **Profile web page loads post-`v1.26` and cache/precompute percentiles and depth-chart rankings** *(`perf` / `web-ui` / `Standard`)*
  - **Scope:** Major original bottlenecks (composites, FV, surplus, outcome views) are now pre-computed during refresh (`ALLOWLIST_PIN = 0`). Profile `/team/<tid>`, `/player/<pid>`, `/league`, `/offseason` against a real-sized DB first; if any exceed `<1s`, target remaining on-the-fly hotspots (`web/percentiles.py`, `_league_pos_rankings`, `get_depth_chart`) with `(league_dir, eval_date/last_updated)`-keyed caching.
  - **Done when:** Recorded before/after benchmark; any added cache passes cross-league and post-refresh invalidation tests and meets `<1s` target.

---

## Future — Data-Gated Research, Major Epics & Long-Term Backlog (23)

### Data-Gated Model Research (waiting on 2–3+ clean seasons of `ratings_history`)

- [ ] **Re-measure pitch development models, prior shrinkage, and cross-league pitch-odds calibration (3+ seasons)** *(`model` / `evaluation, web-ui` / `Standard`)*
  - **Scope:** Once vMLB & PPL have ≥3 clean seasons of `ratings_history`: (1) separate model for `cur <= 25` learning pitches, (2) held-out validation of per-pitch-type vs `fst`/`other` splits, (3) smooth `n / (n + N0)` blend toward `PITCH_PRIOR` replacing hard `PITCH_MIN_BAND_N = 60` (`development_pitches.py:65-75`), and (4) cross-league pitch-odds calibration before enabling percentages in `player_views.pitch_projection`.
  - **Done when:** Held-out & forward-split Brier/calibration beats baseline on both vMLB and PPL before enabling calibrated pitch odds.

- [ ] **Re-validate hitter bat-tool split (`hitter_tools`) with 3 clean seasons of ratings history** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** Re-check `HITTER_TOOL_SPLIT_PRIOR` (`constants.py:982-984`), PPL spread, gap shift, and stored 5-point grid marks once 3 clean seasons accumulate.
  - **Done when:** Forward holdout error beats baseline on both vMLB and PPL; findings recorded in `docs/evaluation_model_findings.md`.

- [ ] **Re-measure year-to-year development momentum (§6m) after 3+ clean seasons** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** `development_paths.py:66-92` models independent years (`D4`); prior spread-widening failed PPL forward split. Pre-register and re-test after 3+ clean seasons.
  - **Done when:** Pre-registered rule passes forward-split gates on both vMLB and PPL before editing `development_paths.py`.

- [ ] **Re-test within-gap development slowdown and rating-level effects (§6x) with deeper history** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** Re-test within-gap deceleration and level effects in `development_paths.py` / `pitcher_dist.py` once 2+ full seasons past anchor and larger 60+ prospect cohorts exist.
  - **Done when:** Pre-registered validation passes forward-split checks on vMLB and PPL.

- [ ] **Add joint hitter/pitcher arrival-hazard model for "never becomes a regular" risk (§6e/§6h)** *(`model` / `evaluation` / `X`)*
  - **Scope:** `pitcher_dist.py:281-326` models only tool-path replay + talent residual, making weak-stuff/high-command arms read artificially safe. Revisit jointly for hitters & pitchers as a time-to-arrival hazard model once 3+ seasons exist.
  - **Done when:** Held-out and forward-split validation passes across vMLB and PPL without collapsing prospect pool surplus.

- [ ] **Model top-starter innings volume above staff-wide stamina slope (§6j C2)** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** `pitcher_runs.py:332-336` (`expected_ip`) adjusts IP solely by stamina, under-projecting top-tier starter workloads (14–19% low in PPL). Validate a quality-aware IP model once vMLB forward split is available.
  - **Done when:** Forward-split IP error improves for top starters in vMLB and PPL without regressing all-comers or prospect-scope checks.

- [ ] **Address pitcher spine under-prediction in the 55–59 movement/HRA band (§6h)** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** Single-knot response (`PITCHER_RESPONSE_KNOT=60.0`, `SLOPE=0.31` in `pitcher_runs.py:287-295`) under-predicts 55–59 movement/HRA. Re-fit response shape with more seasons without distorting prospect surplus.
  - **Done when:** Held-out 55–59 band residual drops in vMLB and PPL while preserving prospect surplus gates.

- [ ] **Re-measure and evaluate per-league calibration of `stat_war_weight` cap and ramp** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** `STAT_WAR_WEIGHT_*` (`constants.py:686-696`) uses global `0.30` cap (hitters/SP) and `0.35` (RP). Re-measure optimal cap/ramp for limited-PA outperformers and evaluate per-league calibration with prior shrinkage once deeper history exists.
  - **Done when:** Forward/hold-out next-season WAR R² beats global constants in vMLB and PPL without overfitting thin-history leagues.

- [ ] **Model tuning: test and validate a balanced L/R (weak-side) contact bonus for hitters** *(`model` / `evaluation` / `Standard`)*
  - **Scope:** `cntct_l`/`cntct_r` currently trigger only the `-5` weak-platoon FV penalty (`fv.py:56-59`). Re-measure whether a balanced L/R contact bonus adds out-of-sample R² on the run-space wOBA spine.
  - **Done when:** Multi-league hold-out WAR/wOBA R² and RMSE improve; unit tests cover balanced vs split hitters.

- [ ] **Research (`Needs Repro/Decision`): re-test whether ISO adds predictive signal beyond the wRAA run-space hitter stat blend** *(`research` / `evaluation` / `Standard`)*
  - **Scope:** Old `r=+0.25` ISO residual was measured against the retired OPS+ blend; MLB hitters now use `_observed_career_facets` (`evaluation_engine.py:522-560, 2264-2274`) based on calibrated wOBA/wRAA weights. Re-test on held-out seasons; close if wRAA already absorbs ISO.
  - **Done when:** Hold-out residual report across ≥2 leagues leading to close-as-noop or validated PR.

### Major Model Architecture Epics

- [ ] **Design evaluation: conditional-mean OLS runs→WAR anchor on tool-only runs vs spread-matched anchor** *(`model` / `evaluation` / `X`)*
  - **Scope:** `facet_runs.solve_war_anchor` (`calibrate.py:755-780`, `facet_runs.py:766-782`) matches spread (`SD(runs)/SD(WAR)`) on observed-bat totals rather than conditional-mean OLS on tool-only runs. Evaluate full trade-off interacting with `stat_war_weight` and fielding curves (Drop `ERROR_RUN` + plateau fielding curves).
  - **Done when:** Held-out WAR MAE/R² and prospect FV/surplus calibration report across vMLB and PPL + ADR recording decision.

- [ ] **Drop `ERROR_RUN` double-count and adopt plateau-aware fielding curves** *(blocked on Conditional-mean OLS runs→WAR anchor; `model` / `evaluation` / `Standard`)*
  - **Scope:** `calibrate.py:581, 644, 687` adds `ERROR_RUN * e` on top of OOTP ZR, and `facet_runs.py:686-763` uses linear slope + 15-pt clamp. Only improves held-out error once paired with the conditional-mean OLS runs→WAR anchor.
  - **Done when:** Paired with the conditional-mean OLS WAR anchor, held-out WAR MAE improves across vMLB/PPL and realized-on-chain fielding slopes sit near `1.0`.

### Platform, Long-Term Features & Product Decisions

- [ ] **Stage 2 in-app upgrade: one-click release download/install** *(blocked on [#42](https://github.com/tfalsone/statsplusplus/issues/42); `ops` / `web-ui` / `Standard`)*
  - **Scope:** Stage 1 (update check, badge, What's New modal, `/changelog`, hardened launchers) shipped in Session 104 (`updates.py`). Once user data lives outside the install dir ([#42](https://github.com/tfalsone/statsplusplus/issues/42)), design & build safe download/verify/restart with Windows file-lock handling and rollback (plus optional compact Discord link in `base.html:79-83`).
  - **Done when:** Triggering upgrade from an older release installs/restarts cleanly without touching external user data, rolling back safely on failure.

- [ ] **Feasibility study & design: Phase 3 BYOK AI Assistant GM chat interface** *(`enhancement` / `web-ui` / `X`)*
  - **Scope:** Zero AI/BYOK code exists. Write feasibility ADR covering key storage/Ollama, read-only server-side context/tool boundary, provider abstraction, cost transparency, and in-app packaged persona prompts.
  - **Done when:** Approved ADR (`docs/adr/`) settling security, provider abstraction, and MVP scope before any UI code.

- [ ] **Discord inbound sync (`discord_sync.py`) and lightweight query slash commands** *(`ops` / `cli` / `Standard`)*
  - **Scope:** Outbound webhooks (`discord_post.py`) and Settings widget exist. Add read-only inbound channel sync (`#feature-requests`, `#bug-reports`) with cursor tracking (migrating `discord_config.json` to `get_data_dir()`), plus optional read-only `/prospect`, `/standings` slash commands.
  - **Done when:** Mocked Discord API tests verify grouped markdown/JSON output, cursor dedup, and zero secret printing.

- [ ] **Add situation-aware Trades panel to Offseason page (reusable for Trade Deadline)** *(`enhancement` / `web-ui` / `X`)*
  - **Scope:** Replace static placeholder at `web/templates/offseason.html:717-726` with buyer/seller + trade-block + positional-needs trade partner/target recommendations.
  - **Done when:** Approved spec; `/offseason` Trades panel ranks partners/targets tailored to active team needs with unit tests and `<500` smoke check.

- [ ] **Add historical same-age/level prospect cohort comparisons (gated on multi-season DB history)** *(`enhancement` / `evaluation, web-ui` / `X`)*
  - **Scope:** Distinct from `v1.26.0`'s current-MLB outcome comps (`get_prospect_comps`), match prospects against historical same-age/level prospects from prior seasons to report empirical MLB reach rates and realized historical comps.
  - **Done when:** On ≥3-season fixture DB, returns verified historical nearest-neighbor cohorts and MLB debut rates; hides cleanly on `<2` seasons.

- [ ] **Add league milestone watch / news strip to League Overview** *(`enhancement` / `web-ui` / `Standard`; UI: `visual-interactive`)*
  - **Scope:** Compact scannable strip between `.standings-grid` and `.league-power-panel` (`league.html:49-124`) highlighting approaching/reached season & career milestones with player links and automatic empty-state hide.
  - **Done when:** Milestone query matches fixture stats accurately, hides in offseason/empty state, and passes Playwright + `axe-core`.

- [ ] **Add CLI org-overview scaffold (`spp-org`) automating `docs/org_overview_guide.md`** *(`enhancement` / `cli` / `Standard`)*
  - **Scope:** Web UI Org Overview (`team.html:520`, `team_queries.get_org_overview`) exists, but no CLI scaffold generates the 4-section markdown report template (`docs/org_overview_guide.md`).
  - **Done when:** `spp-org <team>` emits populated 4-section markdown verified against synthetic league fixture.

- [ ] **Overlap render-paced refreshes (`/teambatstats`, `/teampitchstats`, `/gamehistory`) with heavy fetches** *(`perf` / `data` / `Standard`)*
  - **Scope:** Follow Session-101 design: pre-warm render-paced paths in parallel with heavy unpaced fetches (like `start_ratings_export`), switch `_detect_league_structure` (`refresh.py:428-449`) to `/lgdata`, and skip redundant offseason `_refresh_league_averages` re-renders on unchanged `game_date`.
  - **Done when:** Unit tests verify `/lgdata` ordering and `>=62s` pacing invariant; full refresh produces identical DB/JSON with lower wall-clock.

- [ ] **Optional `/date`-keyed per-endpoint response cache for non-render StatsPlus endpoints** *(`perf` / `client` / `Standard`)*
  - **Scope:** Intra-refresh `_render_cache` (`client/statsplus.py:162-196`) and whole-refresh `/date` gate exist. Only pursue cross-refresh non-render endpoint caching (`/teams`, `/players`, `/contract`, `/ballparks`, `/lgdata`) if retry/ad-hoc CLI latency becomes painful.
  - **Done when:** Unit tests verify cache hit on unchanged `/date`, invalidation on date change or `--force`, and zero cross-league leakage.

- [ ] **Decision (`Needs Repro/Decision`): non-prospect 20–80 Value Grade & revisiting prospect definition** *(`enhancement` / `web-ui, model` / `Standard`)*
  - **Scope:** `docs/value_grade_research.md` is complete and `peak_war` is stored. Needs deeper exploration that may revisit the definition of a prospect itself (how/when players transition between prospect FV and established-player value grades), plus reconciling the original position-relative scale against `v1.26.0`'s unified absolute WAR ladder (`evaluation/surplus.py:93-99`).
  - **Done when:** Product & model exploration documented (ADR/spec) before any UI or classification changes.

- [ ] **Decision (`Needs Repro/Decision`): preview UI overhaul mockups before committing to incremental polish** *(`enhancement` / `web-ui` / `X`; UI: `visual-interactive`)*
  - **Scope:** Current dark navy/coral tokens were just formalized in `docs/frontend_guide.md:14-48`. Incremental polish is likely the right default, but keep open to preview 2–3 standalone HTML mockups (typography, density, visual hierarchy) before deciding whether to overhaul or close in favor of per-page polish.
  - **Done when:** 2–3 standalone HTML mockups across `/team`, `/league`, and `/player` reviewed; explicit decision recorded before editing `web/static/style.css`.

---

## Closed / Pruned in Backlog Audit (27 items)

Verified already shipped, superseded by `v1.26.0`, duplicated, or closed by product decision during the post-`v1.26.0` backlog audit (retained briefly for traceability; see `docs/changelog.md` for full release history).

| Item | Disposition | Evidence |
|---|---|---|
| MiLB level discounts / PAC / stat risk modifier inert | `ALREADY_FIXED` | PR #12 (`v1.26.0`): removed (`evaluation/service.py:549-575`, `evaluation_engine.py:2308-2310`); rebuilt `milb_performance` wired in `web/player_queries.py:1893-1896`. |
| Spring calibration caches keyed by `id(conn)` | `ALREADY_FIXED` | PR #12: `web/offseason_queries.py:1664-1695, 3058-3076` keyed by `(league_dir, eval_date, ...)`; zero `id(conn)` keys remain. |
| Batch ceiling applies no carrying-tool bonus vs player page | `OBSOLETE_SUPERSEDED` | `service.carrying_tool_bonus` deleted; zero refs in `web/`. Both paths apply `0.0`; dead plumbing tracked under P3 (Remove dead carrying-tool bonus plumbing). |
| Pitcher outcome distribution (release blocker) | `ALREADY_FIXED` | PR #12: `evaluation/pitcher_dist.py:1-326`, wired in `data/evaluation_run.py:804-885`. |
| Measured per-league development rates (release blocker) | `ALREADY_FIXED` | PR #12: `data/development_rates.py`, `evaluation/development*.py`, wired across hitters & pitchers. |
| FV meaning: peak-season role vs team-control value | `OBSOLETE_SUPERSEDED` | Closed decision (`"research noted, no change"`): unified peak-WAR ladder in `evaluation/surplus.py:87-100`. |
| Shared outcome distribution (FV + surplus + panel agree) | `ALREADY_FIXED` | PR #12 + PR #13: shared `outcome_dist`/`pitcher_dist`, Phase 4c cleanup complete, `Acc=L` penalty removed, talent residual shipped, `test_install_bootstrap` isolated. |
| Pitcher path decision (run-space vs split) | `ALREADY_FIXED` | PR #12: full pitcher run spine shipped (`evaluation/pitcher_runs.py:1-680`, `calibrate.py:1021-1044`); display composite migration tracked under P3 (Migrate pitcher composite/ceiling onto pitcher run spine). |
| Cross-path consistency on real copies runs only locally | `ALREADY_FIXED` | PR #13 (`101a182`/`a16b724`): `test_cross_path_consistency.py:64-67` writes to temp `STATSPP_DATA_DIR`; CI skip is solely because private league DBs are untracked. |
| Defensive positions keep overlaid current/potential bars | `DECIDED_KEEP_AS_IS` | Product decision (2026-12-17): keep overlaid `grade(d.cur, d.fut)` bars on `web/templates/player.html:136-146`. |
| Tool rail uses 5-point grades | `DECIDED_KEEP_AS_IS` | Product decision (2026-12-17): keep consistent 5-point scouting grades across chips, bars, rails, and hovers (`player_views.py:342-360`). |
| Two carrying-tool bonus implementations | `ALREADY_FIXED` | Only `evaluation/carrying_tools.py:66-123` exists; duplicate implementations in `evaluation_engine` and `service` deleted (remaining dead module tracked under P3). |
| `projections.project_ratings` linear ramp | `ALREADY_FIXED` | `src/statsplusplus/projections.py:92-125` now uses `closure_between` from measured development rates (`tests/evaluation/test_development_source.py:63-79`). |
| Residual-bat term (pre-`v1.26` FV tweak) | `OBSOLETE_SUPERSEDED` | Rejected standalone; replaced by `v1.26.0` outcome-distribution + anchor-chain pipeline (`evaluation/outcome_dist.py`). |
| Catcher defensive-runs model (HIGH PRIORITY) | `ALREADY_FIXED` | Fixed Sessions 97 & 109 (checkbox left unticked): `calibrate.py:702-737` + `facet_runs.py:686-763`, `tests/evaluation/test_defensive_runs.py`. |
| Prediction-optimal pitcher transform (decision) | `OBSOLETE_SUPERSEDED` | Pitcher WAR/FV/surplus moved to `pitcher_runs.py:446-449` and never read `tool_transforms`; display composite tracked under P3 (Migrate pitcher composite/ceiling onto pitcher run spine). |
| Re-run `fv_calc` + validation after Session-82 transform | `OBSOLETE_SUPERSEDED` | Pre-run-space one-off op; `fv_calc` rebuilt & re-run through Session 123. |
| Pitcher weight calibration validation | `OBSOLETE_SUPERSEDED` | `tool_weights["pitcher"]` no longer drives pitcher valuation (replaced by multivariate WLS in `pitcher_runs.py:85-235`). |
| SP underrepresentation in prospect rankings | `OBSOLETE_SUPERSEDED` | Session-49 note on retired grade-space pitcher FV; replaced by `pitcher_runs` + `pitcher_dist` on shared absolute FV ladder (`fv.py:144-153`). |
| Cross-sectional survivorship bias | `OBSOLETE_SUPERSEDED` | Replaced by longitudinal `ratings_history` development rates (`data/development_rates.py`, `evaluation/fv.py:306-319`). |
| `estimate_control()` rounds service time incorrectly | `ALREADY_FIXED` | Fixed Session 84 (checkbox left unticked): `evaluation/arb.py:181, 344` uses `days // 172` floor; no `math.ceil`. |
| Roster projection | `ALREADY_FIXED` | Shipped across 3-Year Depth Chart (`team.html:240-274`, `projections.py:565-656`), multi-year payroll (`team.html:815-853`), and Spring 26-Man Builder (`offseason_queries.py:3215`). |
| CSV export for minor league rosters | `ALREADY_FIXED` | Marked `DONE` in prior backlog with unchecked box; live in `team_minor.html:92, 193-197`, `team_minors_all.html:53, 298-302`, `web/static/sort.js:75-115`. |
| Development pace indicator | `OBSOLETE_SUPERSEDED` | Superseded by shipped `dev_speed` (`evaluation/dev_speed.py`, shown on player/team/league/offseason) and `web/promotion_readiness.py` + `young_by`. |
| Accuracy-scaled draft penalty research (`Acc=L`) | `OBSOLETE_SUPERSEDED` | `Acc=L` penalty empirically falsified & removed in §5b/§5h (`evaluation/fv.py:52-53`, `draft/board.py:244-248`). |
| 5a. OSA ratings fetch | `DUPLICATE` | Exact duplicate of OSA ratings pull (`/ratings?osa=1`, consolidated under P3). |
| Phase 2 — Interactive tools | `OBSOLETE_SUPERSEDED` | Trade workbench (`league.html:713-746`) & FA planner (`offseason.html:310-405`) shipped; remaining Prospect Explorer tracked in [#37](https://github.com/tfalsone/statsplusplus/issues/37). |
