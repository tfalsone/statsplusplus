# Directory Structure

```
statsplusplus/
├── pyproject.toml              # Package definition, entry points, pinned deps
├── README.md
├── PURPOSE.md                  # Project goals and design principles
├── STRUCTURE.md                # This file
├── RULES.md                    # Data pull and storage rules
├── GLOSSARY.md                 # Canonical domain & documentation vocabulary
├── start.sh / start.bat        # Launchers (venv setup, deps, stale-file prune, run app)
├── prune_stale.py              # Manifest-based cleanup of stale files on upgrade (zip installs)
├── .github/                    # workflows/: CI (ci.yml — pytest+mypy matrix, check_docs --strict; push to main + PRs) + release (release.yml — tag→zip); pull_request_template.md
│
├── src/statsplusplus/          # Core package (all logic lives here)
│   ├── version.py                  # Single version source (reads pyproject/metadata) + semver compare
│   ├── presentation.py             # Display thresholds and labels (bust flag, bust/risk colours, draft profile-pill cut-offs); Jinja global `pres` + CLI
│   ├── exit_velo_unit.py           # The unit (mph or km/h) of a league's stored exit velocity: detection rule, setting parser, conversion (#145)
│   ├── contact_quality.py          # League-internal contact quality: expected wOBA of a batted ball from exit velocity and launch angle, plus its validation gate; pure, display only (#145)
│   ├── hit_zones.py                # The zone field's code table (hit_loc code to drawn cell), counts, shares and the early-season fade; pure, display only (#145)
│   ├── rolling_stats.py            # Rolling-window PA stats (wOBA, OPS, AVG/OBP/SLG, K%, BB%, K-BB%, a pitcher's FIP) for a batter or a pitcher's BF; pure, display only (#145)
│   ├── projections.py              # Depth chart / spring helpers: position assignment, playing-time allocation, roster availability, OPS+/ERA/FIP display projections
│   ├── updates.py                  # GitHub update check (cached) + "What's New" highlights gating
│   ├── models/                     # Typed dataclasses (contracts between layers)
│   ├── draft/board.py              # Draft board core: pool loading, draft_value, ADP, org needs, pick lists, simulation
│   ├── evaluation/                 # Pure computation (no I/O, no global state)
│   │   ├── composite.py               # Composite scores, tool transforms, defensive scoring (run-space + grade-space fallback)
│   │   ├── facet_runs.py               # Run-space facet spine (bat wRAA + br + fielding + pos → WAR → 20-80)
│   │   ├── woba.py                     # Per-player wOBA + per-league/year run-env weight derivation
│   │   ├── ceiling.py                  # Ceiling computation
│   │   ├── fv.py                       # FV grades, risk labels, PAC, positional access
│   │   ├── player_value.py            # Player surplus model (stat_confidence gradient)
│   │   ├── outcomes.py                # Career outcome probability distributions
│   │   ├── outcome_dist.py            # Hitter peak-WAR outcome distribution (FV, surplus and the outcome displays read it)
│   │   ├── dev_speed.py               # Development-speed metric (pure; longitudinal z)
│   │   ├── war.py                      # WAR projection, aging curves, stat history
│   │   ├── surplus.py                  # Prospect/contract surplus helpers, scarcity
│   │   ├── arb.py                      # Arb salary, service time, team control
│   │   ├── team_projection.py          # Spring Opening Day team projection (WAR→record→run-diff→facets)
│   │   ├── slot_facets.py              # Per-slot facet runs for roster what-ifs (spring); reached through service
│   │   ├── service.py                  # Evaluation facade for web/CLI: evaluate(conn, player_ids, ctx, overrides) -> PlayerEvaluation
│   │   ├── history.py                  # Model-epoch rules for stored history deltas (pure)
│   │   ├── outcome_view.py             # FV chart / chip buckets, likely run, from one distribution (pure)
│   │   ├── outcome_detail.py           # Stored projection views of a distribution: per-age bands, gap-closure shares, per-tool pitcher progress, per-pitch marks, per-tool hitter progress (pure)
│   │   ├── hitter_tool_split.py       # Hitter bat-tool split: per-tool terms on the unit path, measurement fit, chance of potential on the rating grid (pure; display only)
│   │   ├── pitcher_tool_split.py      # Pitcher tool split (stuff, movement, control): per-tool terms on the replayed row, measurement fit, common prior (pure; display only)
│   │   ├── development_pitches.py      # Pitch development rows (fastball / other pitches by age band), row mixtures and the share-of-gap simulation (pure; display only)
│   │   ├── development_prior_pitches.py # Common prior of the pitch rows (generated; used where a league has too little pitch history)
│   │   ├── player_views.py             # Player-page displays from the stored views: bell, tool rails, fan chart, Outlook panel, comps markers (pure)
│   │   └── constants.py                # All model constants, ModelWeights container, MODEL_EPOCH
│   ├── config/                     # League resolution, ratings normalization
│   │   ├── league_config.py            # LeagueConfig class, dollars_per_war, league_minimum
│   │   ├── league_context.py           # Active league resolution, token management
│   │   ├── finance_settings.py         # Per-league offseason budget pools + available-to-spend calc
│   │   ├── draft_settings.py           # Per-league draft board slider settings (load/save/validate, slider → parameters)
│   │   ├── evaluation_context.py       # load_evaluation_context(league_dir) → EvaluationContext; the only reader/writer of model_weights.json, tool_weights.json, development_rates.json
│   │   └── ratings.py                  # norm(), norm_continuous(), norm_floor() (pure, explicit scale)
│   ├── client/                     # StatsPlus API client
│   │   └── statsplus.py
│   ├── data/                       # DB access + write pipelines
│   │   ├── db.py                       # Connection management, schema, all migrations
│   │   ├── evaluation_engine.py        # Batch player evaluation (composite/ceiling)
│   │   ├── refresh.py                  # API → DB pipeline
│   │   ├── plate_appearance_reader.py  # Read-only loaders for rolling_stats: a player's season of plate_appearances, the league's wOBA calibration
│   │   ├── pitcher_outs.py             # Outs made per plate appearance (derived from the outs before each) and the league's FIP constant, for a pitcher's FIP (display only, #145)
│   │   ├── expected_form.py            # The Recent form ratings band: a league-internal fit from current ratings to a stat's season rate, its game-clustered spread and empirical-coverage gate, with a weak flag (display only, #145)
│   │   ├── recent_form.py              # One player's Recent form panel data (current/season/league values, trend, offered chips) for /api/player/<pid>/recent-form (#145)
│   │   ├── atbats_ingest.py            # /atbats plate appearances → plate_appearances (display only; runs as a detached background step after a refresh, with its own lock)
│   │   ├── batted_ball_aggregate.py    # Per-season batted-ball aggregate from plate_appearances → batted_ball_season + batted_ball_league_season (counts and sums, league-relative thresholds; built after the ingest)
│   │   ├── pitcher_contact_rank.py     # Batted-ball percentile rows for a pitcher's panel (#145): ranked against same-role pitchers with 50+ batted balls allowed
│   │   ├── zone_reader.py              # The balls behind the zone field and the hand toggle: a player's balls with the opposing hand, the league per matchup (one grouped read, 60 s cache), the field payload (#145)
│   │   ├── batted_ball_profile.py      # The Statcast tab's batted-ball card data: headline phrases, results gauge, Statcast map data, exact figures (#145)
│   │   ├── calibrate.py               # Per-league model calibration
│   │   ├── fv_calc.py                  # Batch FV/surplus computation
│   │   ├── outcome_validation.py       # Outcome-distribution validation report (config/outcome_validation.json); also writes config/development_rates.json
│   │   ├── surplus_validation.py       # Surplus validation runner: structured pass/warn/fail/skip report on a league DB (read-only, report only)
│   │   ├── development_rates.py        # Measured development rates from ratings_history (per cycle, per season; blend with the common prior); pitchers also per tool with joint player-year samples
│   │   ├── hitter_tool_development.py  # Per-league measurement of the hitter tool split (cross-tool correlation, power shift) from ratings_history; display only
│   │   ├── pitcher_tool_development.py # Per-league measurement of the pitcher tool split (cross-tool correlation, shifts) from ratings_history; display only
│   │   ├── pitch_development.py        # Pitch development rows per league (fastball / other pitches by age band) from ratings_history; display only
│   │   ├── pitcher_spine_data.py       # MLB pitcher-seasons joined to the end-of-season ratings snapshot (input of the pitcher run spine)
│   │   ├── pitcher_perf_data.py        # Pitcher performance-modifier inputs: prior-season MiLB lines, environment FIP, residual on the spine
│   │   ├── hitter_perf_data.py         # Hitters' MiLB panel line: prior-season OPS above the level, residual on the ratings' projected wOBA
│   │   ├── season_clock.py             # Season phase + share of the regular season still to play, from the games table (in-season pro-rating, path start after the season)
│   │   ├── market_contracts.py         # Market-contract set behind the league $/WAR (current-year salary; read by refresh for the seed and by the evaluation run for the rate)
│   │   ├── arb_fit.py                  # Pitcher arbitration salary fit from the league's contracts (models/arb.py ArbFit)
│   │   ├── backfill_ratings.py         # Polite resumable historical ratings backfill CLI (`spp-backfill-ratings`) via `/ratings?date=`
│   │   ├── service_time.py             # MLB service-time and control-period SQLite readers (pure math in evaluation/arb.py)
│   │   ├── stat_history.py             # Season stat-history SQLite reader for WAR projection (pure math in evaluation/war.py)
│   │   # evaluation/development_paths.py (generic path engine), evaluation/pitcher_dist.py (pitcher outcome distribution),
│   │   # evaluation/development_tools.py + development_prior_tools.py (per-tool rates, joint rows, generated prior), evaluation/pitcher_runs.py (spine), evaluation/pitcher_role.py (pitcher evaluation bucket),
│   │   # evaluation/pitcher_perf.py (performance modifier, held: residual, coefficients, per-year shift; measured and reported only)
│   │   ├── prospect_valuation.py       # Hitter-prospect expected-value surplus (shared by fv_calc, player page, trade calculator)
│   │   ├── player_inputs.py            # PLAYER_INPUTS_SQL + build/load_player_inputs: the one per-player inputs loader (bucket, level key, norm age, floor/ceiling)
│   │   ├── evaluation_run.py           # Implementation of evaluate: FV pass + value pass over PlayerInputs; per-year value path
│   │   ├── evaluation_store.py         # Typed readers of player_evaluation / prospect_fv / player_surplus / player_value_path
│   │   └── comps.py                    # Tool-profile comps (find_comps, summarize; explicit ratings scale)
│   ├── web/                        # Canonical Flask app factory, core blueprints, context
│   │   ├── app.py                      # Canonical create_app() + spp-web main() + middleware/filters/error handler
│   │   ├── cache.py                    # Per-app thread-safe read-only LeagueCache (app.extensions["league_cache"])
│   │   ├── context.py                  # Request-scoped DB + config
│   │   └── routes/                     # Core page blueprints (pages.py, team.py, league.py, player.py)
│   ├── cli/                        # CLI entry points (spp-* commands)
│   └── utils/                      # Shared utilities
│       ├── formatting.py               # fmt_money, fmt_ip, height_str, fmt_table
│       ├── positions.py                # assign_bucket, display_pos, level maps, pitch fields
│       ├── fileio.py                   # atomic_write_text (temp file + os.replace) for config writers
│       ├── feedback.py                 # Privacy-safe feedback redaction, markdown builder, GitHub issue helpers (#122)
│       └── logging.py                  # Centralized log config
│
├── scripts/                    # CLI tools (import from package)
│   ├── contract_value.py           # Contract surplus breakdown (stored evaluation; --retention via evaluate)
│   ├── prospect_value.py           # Prospect value (stored evaluation; what-ifs via evaluate)
│   ├── draft_board.py              # Draft board CLI (core in statsplusplus.draft.board)
│   ├── trade_calculator.py         # Trade surplus balance calculator
│   ├── trade_targets.py            # Trade target finder by position
│   ├── trade_assets.py             # Tradeable assets for any team
│   ├── team_needs.py               # Positional needs vs league average
│   ├── depth_chart_pa_accuracy.py  # Depth-chart hitter PA accuracy harness (read-only, snapshot copies)
│   ├── standings.py                # Pythagorean standings
│   ├── free_agents.py              # Free agent class analysis
│   ├── prospect_query.py           # Prospect rankings
│   ├── farm_analysis.py            # Farm system report generator
│   ├── roster_analysis.py          # Roster scaffold generator
│   ├── comp_validate.py            # Comp-based FV validation CLI (comps from statsplusplus.data.comps)
│   ├── check_docs.py               # Documentation staleness checker (ownership map in docs/README.md)
│   ├── build_release_zip.sh        # Release zip builder (quoted -x excludes + generated MANIFEST.txt; used by release.yml and CI boot test)
│   ├── ci_zip_boot_test.sh         # Stage 2 release zip boot test (zip/MANIFEST content checks, clean extract, start.sh, smoke routes)
│   ├── ui_check.py                 # Stage 3 Playwright UI sweep (fixture league, status/console/static/overflow checks, axe ratchet vs tests/ui_axe_baseline.json)
│   ├── release.py                  # Release helper: bump, whats_new, commit, tag, Discord embed
│   └── research/                   # Research tier: model research, calibration, validation (may use model internals;
│       │                           #   nothing outside this directory imports it — tests/test_architecture.py; not shipped
│       │                           #   in the release zip; README.md: named-league studies, --write modes regenerate src/ priors)
│       ├── README.md                   # What the research tier is and is not
│       ├── make_pitcher_tool_prior.py  # Generator of PITCHER_TOOL_SPLIT_PRIOR (training-side measurements of vMLB and PPL) and the forward calibration of the pitcher-tool odds (prints; read-only)
│       ├── make_pitch_prior.py         # Generator of evaluation/development_prior_pitches.py (--write)
│       ├── beta_outcome.py, beta_math.py # The earlier Beta-model outcome distribution and its math (research scripts only)
│       ├── benchmark.py                # Evaluation accuracy benchmark
│       ├── model_regression.py         # Model accuracy testing + parameter calibration
│       ├── analyze_grade_divergence.py # Composite/ceiling vs WAR-anchored value grade (read-only)
│       ├── proto_value_grade.py        # Prototype: per-bucket value grade exploration (read-only)
│       ├── development_rates_report.py # Development-rate measurement, prior generation and V1/V2 validation on frozen data (read-only)
│       ├── pitcher_tool_rates_report.py # Pitcher development by tool: prior generation (development_prior_tools.py), V-D1 coverage per tool, V-D2 correlations
│       ├── pitcher_spine_report.py     # Pitcher run spine: calibrated terms, V-S1 held-out check, V-S2 no-clamp bands, tails (read-only)
│       ├── pitcher_dist_report.py      # Pitcher distribution (step 3 gate): row mapping, V-D1 / V-D2 on the drawn rows, prototype FV, timing
│       ├── pitcher_step{4,5,6,7}_report.py, pitcher_step7_holdout.py, pitcher_step8_spring.py, pitcher_step9_report.py, pitcher_spine_fallback.py, pitcher_level_gap.py, pitcher_arb_fit.py, arb_award_check.py, pitcher_bullpen_ip.py, pitcher_rp_discount_report.py, pitcher_step4_prepare.py # Pitcher evaluation gate reports, hold-out and evaluated frozen copies
│       ├── scorecard_build.py, scorecard_score.py # Checkpoint / release scorecard: old engine (main) vs new on as-of frozen data, scored on the next season (build runs one engine in its own code root; score is read-only)
│       ├── pitch_mix_test.py           # Does the pitch mix change stuff development beyond the stuff rate (research check)
│       ├── pitcher_{common,spine,development,performance}.py # Pitcher evaluation research (spine, development by tool and pitch, performance modifier)
│       ├── eval_baseline.py            # Evaluation snapshots: freeze league data, run pipeline on the copy, compare
│       ├── page_golden.py              # Page golden harness: hash every page/API response on frozen copies
│       └── route_bench.py              # Offline route TTFB, all-connection SQLite query count, and MD5 benchmark on synthetic or read-only league copies
│
├── web/                        # Flask web application (launcher shim, legacy blueprints, queries, templates, static)
│   ├── app.py                      # Thin backward-compatible launcher shim (PEP 562 lazy app → statsplusplus.web.app.create_app)
│   ├── settings_routes.py          # Settings/onboarding blueprint
│   ├── api_routes.py               # API/refresh blueprint
│   ├── feedback_routes.py          # In-app feedback & Developer Mode API blueprint (#122)
│   ├── web_league_context.py       # Request-scoped DB connection
│   ├── queries.py                  # League-wide queries
│   ├── batted_ball_queries.py      # Advanced tab: batted-ball metrics and the chosen season (reads the aggregate tables)
│   ├── team_queries.py             # Team-specific queries
│   ├── player_queries.py           # Player page data
│   ├── percentiles.py              # Percentile rankings
│   ├── trade_queries.py            # Trade tab queries
│   ├── offseason_queries.py        # Offseason page: arb, FA board, extensions, phase gating
│   ├── templates/                  # Jinja2 templates (shared partials: _dev_feedback.html, _advanced_season.html, _batted_balls.html, _league_rankings.html, _league_tab_states.html, _player_advanced.html, _prospect_macros.html, _recent_form.html, _structure_editor.html)
│   └── static/                     # CSS, JS, favicon assets (style.css, advanced_season.{css,js}, batted_balls.{css,js}, dev_feedback.{css,js}, league_advanced.js, league_draft.js, league_draft_helpers.js, league_prospects.js, league_tabs.{css,js}, money.js, nav_progress.{css,js}, offseason_tabs.js, recent_form.{css,js}, sort.js)
│
├── tests/                      # Test suite (~980 tests)
│   ├── models/                     # Model + utility tests
│   ├── evaluation/                 # Pure computation tests
│   ├── data/                       # DB integration tests
│   ├── web/                        # Web context, cache, lazy-tab & Draft UI/axe tests
│   ├── test_evaluation_service.py  # evaluate(): stored totals = sum of stored years; no-override reproduces the stored path
│   ├── test_evaluation_coverage.py # every displayable player has a stored evaluation row (decision A1)
│   ├── test_architecture.py        # ast import-scan rules (evaluation facades, no web→scripts, no flask in src outside statsplusplus.web, weight files) + ratchet allow-list (architecture_allowlist.py)
│   └── test_*.py                   # Integration tests
│
├── data/                       # Runtime data (gitignored)
│   ├── app_config.json
│   └── <league>/league.db, config/, history/, reports/
│
└── docs/                       # Documentation (see docs/README.md — index, status convention, ownership map)
    ├── README.md                     # Doc index + registry + code→doc ownership map
    ├── evaluation_system_overview.md # Evaluation pipeline — single entry point (ASD-STE100)
    ├── system_overview.md            # Architecture, data flow, DB, routes, design decisions
    ├── frontend_guide.md             # Design tokens, shared macros/JS, UI modularity & Playwright/axe gate (Guide)
    ├── *.md                          # Living + Guide docs (status header on each)
    ├── adr/                          # Architecture Decision Records (README.md index + 0000-template.md)
    └── archive/                      # Historical/frozen docs (not maintained; banner on each)
```

**Doc maintenance:** every living doc carries a status header
(`Living`/`Guide`/`Historical` + `Last verified against code`). The ownership map
in `docs/README.md` maps code areas to their owning living doc. `scripts/check_docs.py`
flags living docs whose owned code changed after the doc (enforced in CI with `--strict`).

## Architecture Layers

```
┌───────────────────────────────────────────────────────────────┐
│  CLI (scripts/ + cli/)          │  Web (web/)                   │
│  spp-* commands                 │  Flask routes + templates     │
├─────────────────────────────────┴─────────────────────────────┤
│  Evaluation (evaluation/)                                       │
│  Pure computation — no I/O, no DB, no global state              │
├───────────────────────────────────────────────────────────────┤
│  Data (data/)                   │  Config (config/)             │
│  DB + pipelines (only writer)   │  League resolution + ratings  │
├─────────────────────────────────┴─────────────────────────────┤
│  Models (models/)                                               │
│  Typed dataclasses — contracts between all layers               │
└───────────────────────────────────────────────────────────────┘
```

## Design Principles

- **No singletons or global state.** Every function receives what it needs as parameters.
- **Entry points resolve context.** CLI `main()` and web `before_request` are the only
  places that read `app_config.json` and create `LeagueConfig`.
- **Package is self-contained.** `src/statsplusplus/` has zero dependency on `scripts/`.
- **Web layer is read-only.** All DB writes go through `data/` pipelines.
- **Pure computation in `evaluation/`.** No DB, no I/O, no global state.

## CLI Entry Points

After `pip install -e .`, all tools are available as `spp-*` commands:

| Command | Purpose |
|---------|---------|
| `spp-standings` | Pythagorean standings |
| `spp-targets` | Trade target finder by position |
| `spp-trade` | Trade surplus balance calculator |
| `spp-assets` | Tradeable assets for any team |
| `spp-needs` | Positional needs vs league average |
| `spp-fa` | Free agent class analysis |
| `spp-prospects` | League-wide prospect rankings |
| `spp-draft` | Draft board, simulation, auto-draft |
| `spp-contract` | Contract surplus analysis |
| `spp-prospect-value` | Prospect surplus calculator |
| `spp-farm` | Farm system report |
| `spp-roster` | Roster scaffold generator |
| `spp-refresh` | Full league data refresh |
| `spp-calibrate` | Model calibration |
| `spp-web` | Local Flask web dashboard (`127.0.0.1:5001`) |

Also callable as: `python3 -m statsplusplus.cli.standings --help`
Or legacy: `python3 scripts/standings.py --actual`

## DB Tables (league.db)

| Table | Owner | Description |
|---|---|---|
| `players` | refresh | All players across all orgs and levels |
| `teams` | refresh | Team ID → name, level, parent org, league |
| `ratings` | refresh | Scouting ratings (121+ cols). PK: `(player_id, snapshot_date)` |
| `ratings_history` | refresh | Monthly in-game rating snapshots |
| `contracts` | refresh | Active contracts (up to 15 salary years, options, incentives) |
| `batting_stats` | refresh | Player batting stats by year/split/team. `league_id` NULL = MLB |
| `pitching_stats` | refresh | Player pitching stats |
| `fielding_stats` | refresh | Fielding by position |
| `team_batting_stats` | refresh | Team-level batting aggregates |
| `team_pitching_stats` | refresh | Team-level pitching aggregates |
| `games` | refresh | Game results with scores |
| `standings` | refresh | Real W-L-GB from StatsPlus API |
| `trade_block` | refresh | Players confirmed available |
| `player_evaluation` | fv_calc | Unified player value (surplus, WAR projection, FV) |
| `player_value_path` | fv_calc | Per-year value path of every evaluated player (WAR, talent WAR without the playing-time ramp, salary, value, surplus); years sum to `player_evaluation.surplus` |
| `player_outcome_points` | fv_calc | Pitcher prospects' stored outcome distribution (floor, ceiling, 64 mid-quantiles of peak WAR); the outcome panel reads it |
| `prospect_fv` | fv_calc | View on player_evaluation (prospects only) |
| `player_surplus` | fv_calc | View on player_evaluation (MLB only) |
| `dev_speed` | fv_calc | Development-speed metric per player (separate axis; not blended into FV/surplus) |
| `affiliate_leagues` | refresh | League ids of the primary league's own minor leagues; the `mlb_*` views keep the MLB history of a player currently assigned to one. |
| `league_meta` | refresh | One row: `primary_league_id` (from `/lgdata`). Scopes `mlb_*` views to our MLB, excluding co-resident top-level leagues (e.g. NPB). Empty = no scoping. |

| View | Description |
|---|---|
| `latest_ratings` | Most recent snapshot only |
| `prospect_fv` | player_evaluation filtered to prospects (sc < 0.5, age ≤ 25) |
| `player_surplus` | player_evaluation filtered to MLB level |
| `evaluated_player` | every stored evaluation (all levels, graded or not); the population view pages join instead of the base table |
| `mlb_batting_stats` | Batting filtered to MLB: `league_id IS NULL` AND (when set) players whose current league is the primary, none (NULL / 0), or one of its affiliates (`affiliate_leagues`) — see `league_meta` |
| `mlb_pitching_stats` | Pitching filtered to MLB (primary-league-scoped) |
| `mlb_fielding_stats` | Fielding filtered to MLB (primary-league-scoped) |
