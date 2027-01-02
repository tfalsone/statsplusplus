# Documentation Index & Registry

This file is the single entry point to the Stats++ documentation. It tells you
which document to read for a given system, and whether that document is current.

It also holds the **doc-status convention** and the **ownership map** that the
end-of-session documentation checklist and the staleness-check script both use.

**Folder layout:** living and guide docs (plus the logs and this index) sit at the
top level of `docs/`. Historical/archived docs live in `docs/archive/`. If a doc is
in `archive/`, it is frozen — do not update it; read it for history only.

---

## 1. Doc-Status Convention

Every substantive document in `docs/` carries a status header directly below its
title. The header has one standard form:

```
> **Status:** Living · **Owns:** evaluation pipeline (`src/statsplusplus/evaluation/`)
> **Writing standard:** ASD-STE100 · **Last verified against code:** Session 95
```

Fields:

- **Status** — one of `Living`, `Guide`, or `Historical` (defined below).
- **Owns** — the code area the document describes, with the primary path(s). Omit
  for `Historical` docs.
- **Writing standard** — `ASD-STE100` for new/rewritten living docs, else `prose`.
- **Last verified against code** — the session in which a human or agent last read
  the document against the code and confirmed it is accurate. This is NOT the last
  edit; it is the last *verification*. Bump it only after an actual check.

### Status values

| Status | Meaning | Maintenance rule |
|---|---|---|
| **Living** | Describes a system that changes. Must track the code. | Verify whenever the owned code area changes. Bump *Last verified*. |
| **Guide** | A repeatable process or methodology. Changes rarely. | Verify only when the methodology changes, not for routine code edits. |
| **Historical** | A frozen snapshot, design doc, or research trail. | Never update. Carries a deprecation banner pointing to the living doc. |

A `Historical` document uses a banner instead of the status line:

```
> **⚠ HISTORICAL — not maintained.** This document is a <design doc / research
> trail / point-in-time assessment> from Session N. It does not describe the
> current system. For the current state, see `docs/<living-doc>.md`.
```

---

## 2. Ownership Map (code area → living doc)

When a code area in the left column changes, verify the document in the right
column and bump its *Last verified* line. This is the authoritative map for the
`dev-agent.md` end-of-session checklist and `scripts/check_docs.py`.

| Code area | Owning living doc |
|---|---|
| `src/statsplusplus/evaluation/` (facet_runs, fv, composite, ceiling, player_value, surplus, woba, war) | `evaluation_system_overview.md` |
| `src/statsplusplus/evaluation/` empirical accuracy, $/WAR, surplus concepts | `valuation_model.md`, `evaluation_model_findings.md` |
| `src/statsplusplus/evaluation/{surplus,player_value,fv}.py` value-grade research | `value_grade_research.md` (`scripts/research/{analyze_grade_divergence,proto_value_grade}.py`) |
| `src/statsplusplus/data/calibrate.py`, `fv_calc.py`, `evaluation_engine.py`, `outcome_validation.py`, `surplus_validation.py`, `development_rates.py`, `pitch_development.py`, `prospect_valuation.py`, `src/statsplusplus/config/evaluation_context.py`, `src/statsplusplus/models/evaluation.py`, `src/statsplusplus/data/player_inputs.py`, `src/statsplusplus/models/player_inputs.py`, `src/statsplusplus/data/evaluation_run.py`, `src/statsplusplus/data/evaluation_store.py`, `src/statsplusplus/models/player_evaluation.py`, `src/statsplusplus/data/pitcher_spine_data.py`, `src/statsplusplus/models/pitcher_runs.py`, `src/statsplusplus/data/pitcher_perf_data.py`, `src/statsplusplus/data/hitter_perf_data.py`, `src/statsplusplus/data/arb_fit.py`, `src/statsplusplus/data/service_time.py`, `src/statsplusplus/data/stat_history.py`, `src/statsplusplus/data/usage_factor.py`, `src/statsplusplus/data/season_clock.py`, `src/statsplusplus/data/market_contracts.py`, `src/statsplusplus/models/arb.py` | `evaluation_system_overview.md`, `system_overview.md` |
| `src/statsplusplus/config/league_context.py`, `league_config.py`, multi-league resolution | `system_overview.md` (§ "Active league" design decision; `archive/multi_league_spec.md` is the original planning spec) |
| MiLB stat ingestion (refresh; no evaluation reader since Session 122) | `evaluation_system_overview.md` §4.3 (`archive/milb_stat_integration_spec.md` is the original design spec) |
| `src/statsplusplus/client/`, `src/statsplusplus/data/refresh.py` | `client_reference.md`, `statsplus_api_analysis.md` |
| Depth chart (`web/team_queries.py` depth logic, `team.html`) | `archive/depth_chart_spec.md` (design spec) + `system_overview.md` |
| Any script, query function, route, or data-source interface | `tools_reference.md` |
| `.github/workflows/` (CI + release pipeline) | `testing_pipeline_design.md` |
| Scripts, routes, DB tables, data flow, UI layout, design decisions (index) | `system_overview.md` |
| Directory layout, file add/remove | `../STRUCTURE.md` |
| Data pull/storage conventions, refresh workflow | `../RULES.md` |

Guide docs own a *process*, not a code path. Verify them only when the process changes:

| Process | Owning guide |
|---|---|
| Farm system report methodology | `farm_analysis_guide.md` |
| MLB roster scaffold methodology | `roster_analysis_guide.md` |
| Trade analysis methodology | `trade_analysis_guide.md`, `trade_target_workflow.md` |
| Prospect query usage | `prospect_query_guide.md` |
| Org overview methodology | `org_overview_guide.md` |
| Frontend design tokens, UI modularity & browser verification | `frontend_guide.md` |

---

## 3. Document Registry

### Living — must track the code (top level of `docs/`)

| Document | Owns | Last verified |
|---|---|---|
| `evaluation_system_overview.md` | Evaluation pipeline (the entry point) | Session 153 (`evaluation_store.outcome_view_cols` / `get_outcome_view(cols=...)`, pre-fetched `view`/`view_loaded` kwargs in `prospect_valuation` & `service`, `#142` slice 2d); Session 131 (affiliate-scoped scarcity calibration, smoothed `SCARCITY_MULT_DEFAULT`, wired `weights.scarcity_mult`, guaranteed-year scarcity exclusion, `#18`, review polish) |
| `system_overview.md` | Architecture, data flow, DB, routes, design decisions | Session 180 (`/player/<pid>` lazy `#tab-advanced` cutover via `LeagueTabs.create()`, `web/static/player_tabs.js`, `get_player(pid, include_pctile_history=False)` + `has_pctile_history`, Statcast `<a>` trailing outside `[role="tablist"]`, `#142` slice 4b-3, review fix round 2); Session 179 (phase-only `/offseason` SSR gating via `load_offseason_panels` in `src/statsplusplus/web/routes/pages.py`, `#offseason-phase-body` block in `web/templates/offseason.html`, and `LeagueCache`-backed `GET /api/offseason/phase/<phase>` in `web/api_routes.py`, `#142` slice 4c-1, verified on clean tree with 66-route inventory); Session 178 (`_zone_field.html`, `zone_field.js`, the hand toggle in `batted_balls.js`, `#145`, review round 1: the toggle keeps focus, a hand view has no floor; checked again after the data half, Session 177, landed on main; re-review round: the toggle and the count sit beside the heading, not in it); Session 177 (`_player_advanced.html` partial & `LeagueCache`-backed `?format=html` on `/api/player-percentile-history/<pid>`, `#142` slice 4b-2, review fix round 1; `hit_zones.py`, `data/zone_reader.py`, `data/batted_ball_profile.py` `field` and `hand`, `/api/player/<pid>/batted-balls?hand=`, `#145`); Session 176 (isolated per-instance `LeagueTabs.create(opts)` factory and `data-lt-manual` auto-init guard in `web/static/league_tabs.js`, `#142` slice 4b-1, review fix round 1); Session 175 (global nav progress bar, pending link state & guarded `no-store` intent prefetch in `web/templates/base.html` and `web/static/nav_progress.{css,js}`, `#142` slice 4a, review fix round 1); Session 174 (`data/atbats_ingest.py`: each complete `/atbats` pull replaces the stored rows of its seasons, `#217`); Session 173 (`batted_ball_aggregate.ensure_current`, the unit rebuild on first need, `#145`); Session 172 (the exit-velocity unit per league, `exit_velo_unit.py`, `#145`); Session 171 (verbatim extraction of legacy `/league` Draft JS into `web/static/league_draft.js`, shrinking `web/templates/league.html` to 989 lines, `#142` slice 3f-2); Session 170 (`data/pitcher_contact_rank.py`, `data/plate_appearance_reader.pitcher_barrel_counts`, `web/percentiles.py`: batted-ball percentile rows on a pitcher's panel, ranked against same-role pitchers, `#145`); Session 169 (verbatim extraction of `/league` Advanced Scatter JS into `web/static/league_advanced.js`, `#tab-advanced` styles into `web/static/league_tabs.css` with `:root` tokens only, and Prospects + Side Panel JS into `web/static/league_prospects.js` using `spFmtDraft`, `#142` slice 3f-1); Session 168 (`LeagueCache.league_signature` normalizes 0-byte `league.db-wal` to `(-1, -1)` in `src/statsplusplus/web/cache.py`; removed `sig[3] == 0` workaround in `web/promotion_readiness.py`); Session 167 (lazy `/league` Draft cutover via `/api/league/draft` & `LeagueDraftHelpers`, zero live StatsPlus HTTP on `GET /league`, deferred `DRAFT_PICKS_KEY` `localStorage`, modal `Escape`/focus return, and `#140` empty-pool fix removing `pageerror:fdc6affa` from `tests/ui_axe_baseline.json`, `#142` slice 3e-2, review fix round 1); Session 166 (`data/recent_form.py` `axis` on `/api/player/<pid>/recent-form` with its cache, `expected_form.BAND_Z`, `#145`); Session 165 (pitcher wOBA, xwOBA and FIP bands, the coverage gate and the `weak` flag in `data/expected_form.py`, the payload's `weak`, `weak_note` and `reason_text`; `recent_form.js` draws a weak band and the quiet no-band line (review round 1: its reason said once to each reader, the weak sentence only from the reply; checked again on main after #206 merged), #145); Session 164 (the Overview's Statcast panel replaced by one Statcast line in the season's Stats panel: `_statcast_line.html`, `web/routes/player.py` `_has_statcast_line`, the `?brief=1` reply's results words, `#145`); Session 163 (the trimmed batted-ball card: no contact ribbon (ground, line, fly, pop) and no barrels strip, so `data/batted_ball_profile.py` sends no `mix` or `summary` and no longer takes `league_dir`, and `data/plate_appearance_reader.LeagueContact` no longer carries `class_values`; the map's column holds the gauge, the class key, the result key, the legend and the numbers, `#145`); Session 161 (review round 2: the Statcast tab's batted-ball card in the data row, the bins view's legend; review round 2 of #197: `league_class_counts` (the raw denominators) and tuples from the reader, the Advanced tab's axis "Results gap", the Barrel red as one token; `/player/<id>/statcast` and the player page's tab bar and teaser in `web/routes/player.py` and `player.html`, `?brief=1` on `/api/player/<pid>/batted-balls`, the grid map's payload (`fingerprint`) removed from `data/batted_ball_profile.py`, `#145` Statcast slice 2); Session 160 (review round 2: `league_class_counts` (the raw denominators) and tuples from the reader, the Advanced tab's axis "Results gap", the Barrel red as one token; review round 1: the class regions table measured at 1.6 KB per reply, exact barrel edges, `BURNER_LA` and `FLARE_LA` documented, a missing date is no date, the Advanced tab's gap description, the ribbon's barrel strip in the Barrel red; `ball_classes.py` six classes of a batted ball and `data/plate_appearance_reader.league_class_shares`, `data/batted_ball_profile.py` `statcast` payload, barrels as the Barrel class, the hitter-only results gap that replaced the old gauge, `/api/player/<pid>/batted-balls`, `#145` Statcast slice 1); Session 159 (`web/static/recent_form.js` and `.css` draw the `expected` block as the ratings band with its legend and Hide/Show, see `frontend_guide.md`, `#145` slice 3, review round 1, on top of the squashed slices 1 and 2; the `expected` block of `/api/player/<pid>/recent-form`, `data/recent_form.py`, `#145` slice 2, review round 1: the window is judged before the series, any fit or database fault costs the block, a fit still being built is `building`; `data/expected_form.py`: the Recent form ratings band, a league-internal fit from current ratings to the season rate with a game-clustered spread, a smoothed variance line with a floor, an out-of-fold R-squared gate and a per-key single-flight cache that remembers failures, display only, `#145` slice 1, review round 1); Session 158 (uncached, `_client_lock()`-serialized `GET /api/league/draft` in `web/api_routes.py` and external batched DOM/delegation/toolbar module `web/static/league_draft_helpers.js`, `#142` slice 3e-1); Session 157 (lazy `/league` Advanced Scatter tab via `LeagueCache`-backed `/api/league/scatter`, `window.AdvSeason.{init,cancel}` lazy stepper mount, permanent `.panel` frame, empty-side guards, WCAG 2.5.3 labels, keyboard `aria-pressed` side toggle & focusable narrow chart region, `#142` slice 3d, review fix round 1); Session 156 (latest-`eval_date` scoping via `evaluation_store.latest_{prospect,surplus}_date` across 5 `web/queries.py` functions and 3 `web/team_queries.py` minor-league queries, `#142` slice 2e); Session 155 (lazy `/league` Prospects tab via `LeagueCache`-backed `/api/league/prospects`, retry-safe dropdown reset, `initSort` + `data-sort-value`/`lt-num` sorting, `data-csv-text` CSV export, Column guide, `#142` slice 3c, review fix round 1); Session 154 (review round 2: `ContactModel.bin_value`/`bin_counts` read by `_fingerprint`; review round 1: `_fingerprint` on `contact_quality.bin_of` with `off_map`, one `core` rule, `v_mid`; `data/batted_ball_profile.py` `_fingerprint`, the `fingerprint` key of the card's route, `#145` card 3); Session 153 (`promotion_readiness` `LeagueCache`-cached threshold calibration and preloaded batch context, `evaluation_store.outcome_view_cols` / batched `get_draft_pool` views, request-scoped `g` memoization for `get_payroll_summary` / `_league_pos_rankings`, `get_db()` reuse in `get_payroll_summary`, per-pid `get_path` caching in `get_depth_chart`, and `queries.get_affiliates` reuse in `routes/team.py:team_minors_all`, `#142` slice 2d); Session 152 (review round 3: `figures` docstring limited to the NOT NULL columns; review round 2: histogram span edges, the luck cache documented and bounded; review round 1: `batted_ball_profile` says nothing about standing inside the even band and "the contact he allows" for a pitcher, `show_batted_balls` by primary-key lookups; `web/routes/player.py` `show_batted_balls`, `_batted_balls.html`, `batted_balls.js`, `batted_balls.css`, `data/batted_ball_profile.py` standing and the hard-hit note, `#145` card 2); Session 151 (review round 1: `seasons_of` by key, `league_luck` cache and overflow, NULL-safe league figures; `data/batted_ball_profile.py`, `LeagueContact.class_values` in `data/plate_appearance_reader.py`, `/api/player/<pid>/batted-balls`, `#145` card 1); Session 150 (`data/recent_form.py`: `standing`, `standing_text` and `standing_note` against the league average replace `form`, `form_text`, `form_note` and `earlier`; `recent_form.js`, `#145`); Session 149 (a pitcher's stat names, descriptions and hot and cold margins, and the note "only a rule of thumb", in `data/recent_form.py`; "Through Aug 13" in the pitcher's tooltip and a one-line message for a window with no valued point in `recent_form.js`, `pitcher_outs.py` sharing `FIP_WEIGHTS` with `rolling_stats.py`, `#145`); Session 148 (explicit `LeagueCache` invalidation across `web/{api,settings,feedback}_routes.py` writes and guarded background refresh/recalc `finally` blocks, plus `/api/game-date` 60s/15s TTL cache and `client.configure()` serialization under `game_date_lock`, `#142` slice 2c, review fix round 1); Session 147 (`data/pitcher_outs.py`, a pitcher's menu with FIP and K-BB% in `data/recent_form.py` and `rolling_stats.py`, the `era` format in `recent_form.js`, the season typed as an int in `recent_form()`, no FIP over a window with fewer than 12 outs and none for a league under 3,000 outs, `recent_form.js` gaps for a point with no value and the no-stat fallback, `#145`); Session 146 (`data/batted_ball_aggregate.py` `season_totals_by_player`, `years=[]` as no season and a failed season not blocking later ones, `web/batted_ball_queries.py`, `get_scatter_data(season=)` in `web/queries.py`, `/api/league/advanced`, `_advanced_season.html`, `advanced_season.js`, `league.html`'s Advanced tab, `#145` slice 7 part B); Session 145 (`data/recent_form.py` pitcher windows and one point per batter faced, `x` and `window_hint` in the payload, `recent_form.js` chart axis, `#145`); Session 144 (lazy `/league` Positional Rankings via `LeagueCache`-backed `/api/league/rankings`, `_league_rankings.html`, `LeagueTabs.mountRankings`/`applyOvrColors`, `#142` slice 3b, review fix round 3); Session 143 (`data/batted_ball_aggregate.py`, `batted_ball_season` and `batted_ball_league_season` in `data/db.py`, the aggregate hook in `data/atbats_ingest.py`, `#145` slice 7 part A); Session 142 (the window strip in the flow and field-by-field memory in `recent_form.js`, `recent_form.css` colour minors: blue text 73% lightness; `data/recent_form.py` one point per game day, `windows` and `default_window`, `web/api_routes.py` optional window, `recent_form.js`, `#145`); Session 141 (the Recent form panel's hot and cold colours, `recent_form.css` and `recent_form.js`, `#145`); Session 140 (the Recent form panel's title, menus and hover chart: `_recent_form.html`, `recent_form.js`, `recent_form.css`, `#145` v2, review rounds 1 and 2: chart points rounded to 4 decimals, a card trend only when it is a line, `earlier` and `band` in the payload); Session 139 (`/league` APG tab shell, `#league-bootstrap`, hash sync, Waivers retry/sort/escape/alignment & Trade `selectOrg` abort/error/retry, `#142` slice 3a-2, review fix round 2); Session 138 (shared `/league` lazy-tab assets `_league_tab_states.html`, `league_tabs.{css,js}`, and `sort.js` colspan guard, `#142` slice 3a-1, review fix round 1); Session 137 (per-app `LeagueCache`, `app.py` metadata caching, and `LeagueConfig` connection closing, `#142` slice 2b; the Recent form panel on `player.html`: `_recent_form.html`, `recent_form.js`, `recent_form.css`, `#145` slice 5 page half); Session 136 (`data/recent_form.py`, `xwoba` and the league reference in `rolling_stats.py`, `/api/player/<pid>/recent-form`, `#145` slice 5 data half); Session 135 (contact-quality cache trusts a model for 60 seconds, `#145`); Session 134 (`contact_quality.py` and the league contact reader in `data/plate_appearance_reader.py`, `#145` slice 4; no route yet); Session 133 (`rolling_stats.py` and `data/plate_appearance_reader.py`, `#145` slice 3; no route yet); Session 132 (`plate_appearances` table and its indexes in `SECONDARY_INDEXES`, `atbats_pull` and the background `/atbats` ingest, `#145`; no route yet); Session 131 (affiliate-scoped age 24–32 empirical MLB-absorption scarcity calibration, smoothed `SCARCITY_MULT_DEFAULT`, wired `weights.scarcity_mult`, and scarcity excluded from guaranteed-year blocks, `#18`, review polish; SQLite secondary indexes, gated `ANALYZE`, and `temp_store=MEMORY` in `data/db.py`, `#142` slice 1); Session 130 (final-year contract salary reads the current signed year and a contract with no year left reads as a minimum deal, `#134`); Session 129 (`data/surplus_validation.py` runner, `#29`) |
| `valuation_model.md` | Surplus/valuation model (plain language) | Session 131 (affiliate-scoped scarcity calibration, smoothed `SCARCITY_MULT_DEFAULT`, wired `weights.scarcity_mult`, guaranteed-year scarcity exclusion, `#18`, review polish) |
| `evaluation_model_findings.md` | Model accuracy (release-gate tables, Session 122), empirical WAR drivers (Session 79) | Session 153 (optional `view`/`view_loaded` pass-through in `evaluation/service`, `#142` slice 2d — no accuracy change); Session 131 (scarcity calibration/smoothing and guaranteed-year scarcity exclusion, `#18`, review polish — FV/WAR accuracy tables unchanged) |
| `value_grade_research.md` | Value-grade research findings + decisions | Session 131 (scarcity calibration/smoothing and guaranteed-year scarcity exclusion, `#18`, review polish — no change to research findings) |
| `client_reference.md` | StatsPlus API client and fields | Session 126 (client 5xx retry and `RatingsUpdatingError`, `#63`) |
| `statsplus_api_analysis.md` | API wiki analysis, endpoint coverage | Session 126 (client 5xx retry and `RatingsUpdatingError`, `#63`, review fix round 1) |
| `tools_reference.md` | CLI tools, query functions, data sources | Session 180 (`get_player(pid, include_pctile_history=True)` + indexed `has_pctile_history` (`ab>0`/`ip>0`), `#142` slice 4b-3, review fix round 2); Session 179 (`routes/pages.py:load_offseason_panels` phase-only `/offseason` SSR gating and `GET /api/offseason/phase/<phase>` cached partial HTML route in `web/api_routes.py`, `#142` slice 4c-1); Session 177 (`GET /api/player-percentile-history/<pid>` `LeagueCache`-backed `?format=html` & `_player_advanced.html` partial, `#142` slice 4b-2, review fix round 1); Session 156 (latest-`eval_date` scoping in `web/queries.py` & `web/team_queries.py`, `#142` slice 2e); Session 153 (`outcome_view_cols`, batched `get_draft_pool` views, `/team` dedup, `get_affiliates` `level_num`, `#142` slice 2d); Session 131 (`scripts/research/route_bench.py`, `#142` slice 2a, review fix round 1) |
| `testing_pipeline_design.md` | CI/release pipeline (Stages 1-4 shipped) — `.github/workflows/` | Session 128 (Stage 3 Playwright UI sweep, `#45`) |

### Guide — methodology, changes rarely (top level of `docs/`)

| Document | Process |
|---|---|
| `farm_analysis_guide.md` | Farm system evaluation and reporting |
| `roster_analysis_guide.md` | MLB roster scaffold generation |
| `trade_analysis_guide.md` | Trade analysis workflow |
| `trade_target_workflow.md` | Trade target search |
| `prospect_query_guide.md` | Prospect query usage |
| `org_overview_guide.md` | Organizational overview reporting |
| `frontend_guide.md` | Frontend design tokens, shared UI primitives, modularity rules, and browser verification |

### Historical — frozen, not maintained (moved to `docs/archive/`)

Archived docs are kept for history. They are NOT maintained and do not describe
the current system. Each carries a banner pointing at its living replacement.

| Document | What it is |
|---|---|
| `archive/evaluation_model.md` | Pre-run-space model reference (superseded Sessions 92-94) |
| `archive/evaluation_engine_assessment.md` | Session 48 engine assessment |
| `archive/unified_evaluation_design.md` | Session 78 design doc (stat_confidence blend shipped; FV section superseded) |
| `archive/unified_evaluation_implementation.md` | Session 78 implementation plan |
| `archive/fv_war_pipeline_diagnosis.md` | Session 94 FV reframe research trail |
| `archive/multi_league_spec.md` | Pre-build multi-league planning spec (feature now shipped) |
| `archive/depth_chart_spec.md` | Depth chart design spec (feature shipped and stable) |
| `archive/milb_stat_integration_spec.md` | MiLB stat integration design spec (shipped Session 74; composite blend superseded by run-space Session 92) |
| `archive/positional_context_findings.md` | Session 46-47 research findings |
| `archive/api_impact_analysis.md` | API integration planning |
| `archive/refactoring_plan.md` | Package refactor plan (done Session 77) |
| `archive/code_audit.md` | Session 76 code audit |
| `archive/code_cleanup.md` | Code cleanup tracker |
| `archive/assistant_gm_requirements.md` | Original requirements draft |
| `archive/expansion_roadmap.md` | Original strategic roadmap |

### Logs and registries (no status header, top level of `docs/`)

| Document | Role |
|---|---|
| `README.md` (this file) | Doc index, status convention, ownership map |
| `adr/README.md` | Architecture Decision Records index (`adr/0000-template.md`) |
| `../GLOSSARY.md` | Canonical domain and documentation-class vocabulary |
| `changelog.md` | Per-session completed work |
| `task_list.md` | Open backlog |

---

## 4. How To Keep This Current

1. When you change a code area, find its owning living doc in the ownership map
   (Section 2). Verify the doc against the new code. Fix it if it drifted. Bump its
   *Last verified* line in the header AND in the registry table (Section 3).
2. When you add a new document, give it a status header and add it to the registry.
3. When a document becomes obsolete, change its header to the `Historical` banner,
   point it at the replacement, `git mv` it into `docs/archive/`, and move its
   registry row to the Historical table.
4. Run `python3 scripts/check_docs.py` to find living docs whose owned code changed
   after the doc was last touched. The script reports candidates; a human decides.

CI runs `python3 scripts/check_docs.py --strict` on pull requests and pushes to `main` to enforce steps 1–4.
