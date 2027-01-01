# EMLB Analytics Platform — System Overview

> **Status:** Living · **Owns:** architecture, data flow, DB tables, routes, query functions, design decisions
> **Writing standard:** prose · **Last verified against code:** Session 180 (`/player/<pid>` lazy `#tab-advanced` cutover via `LeagueTabs.create()`, `web/static/player_tabs.js`, `get_player(pid, include_pctile_history=False)` + `has_pctile_history`, Statcast `<a>` trailing outside `[role="tablist"]`, `#142` slice 4b-3, review fix round 1); Session 179 (phase-only `/offseason` SSR gating via `load_offseason_panels` in `src/statsplusplus/web/routes/pages.py`, `#offseason-phase-body` block in `web/templates/offseason.html`, and `LeagueCache`-backed `GET /api/offseason/phase/<phase>` in `web/api_routes.py`, `#142` slice 4c-1, verified on clean tree with 66-route inventory); Session 178 (`_zone_field.html`, `zone_field.js`, the hand toggle in `batted_balls.js`, `#145`, review round 1: the toggle keeps focus, a hand view has no floor; checked again after the data half, Session 177, landed on main; re-review round: the toggle and the count sit beside the heading, not in it); Session 177 (`_player_advanced.html` partial & `LeagueCache`-backed `?format=html` on `/api/player-percentile-history/<pid>`, `#142` slice 4b-2, review fix round 1; `hit_zones.py`, `data/zone_reader.py`, `data/batted_ball_profile.py` `field` and `hand`, `/api/player/<pid>/batted-balls?hand=`, `#145`); Session 176 (isolated per-instance `LeagueTabs.create(opts)` factory and `data-lt-manual` auto-init guard in `web/static/league_tabs.js`, `#142` slice 4b-1, review fix round 1); Session 175 (global nav progress bar, pending link state & guarded `no-store` intent prefetch in `web/templates/base.html` and `web/static/nav_progress.{css,js}`, `#142` slice 4a, review fix round 1); Session 174 (`data/atbats_ingest.py`: each complete `/atbats` pull replaces the stored rows of its seasons, `#217`); Session 173 (`batted_ball_aggregate.ensure_current`, the unit rebuild on first need, `#145`); Session 172 (the exit-velocity unit per league, `exit_velo_unit.py`, `#145`); Session 171 (verbatim extraction of legacy `/league` Draft JS into `web/static/league_draft.js`, shrinking `web/templates/league.html` to 989 lines, `#142` slice 3f-2); Session 170 (`data/pitcher_contact_rank.py`, `data/plate_appearance_reader.pitcher_barrel_counts`, `web/percentiles.py`: batted-ball percentile rows on a pitcher's panel, ranked against same-role pitchers, `#145`); Session 169 (verbatim extraction of `/league` Advanced Scatter JS into `web/static/league_advanced.js`, `#tab-advanced` styles into `web/static/league_tabs.css` with `:root` tokens only, and Prospects + Side Panel JS into `web/static/league_prospects.js` using `spFmtDraft`, `#142` slice 3f-1); Session 168 (`LeagueCache.league_signature` normalizes 0-byte `league.db-wal` to `(-1, -1)` in `src/statsplusplus/web/cache.py`; removed `sig[3] == 0` workaround in `web/promotion_readiness.py`); Session 167 (lazy `/league` Draft cutover via `/api/league/draft` & `LeagueDraftHelpers`, zero live StatsPlus HTTP on `GET /league`, deferred `DRAFT_PICKS_KEY` `localStorage`, modal `Escape`/focus return, and `#140` empty-pool fix removing `pageerror:fdc6affa` from `tests/ui_axe_baseline.json`, `#142` slice 3e-2, review fix round 1); Session 166 (`data/recent_form.py` `axis` on `/api/player/<pid>/recent-form` with its cache, `expected_form.BAND_Z`, `#145`); Session 165 (pitcher wOBA, xwOBA and FIP bands, the coverage gate and the `weak` flag in `data/expected_form.py`, the payload's `weak`, `weak_note` and `reason_text`; `recent_form.js` draws a weak band and the quiet no-band line (review round 1: its reason said once to each reader, the weak sentence only from the reply; checked again on main after #206 merged), #145); Session 164 (the Overview's Statcast panel replaced by one Statcast line in the season's Stats panel: `_statcast_line.html`, `web/routes/player.py` `_has_statcast_line`, the `?brief=1` reply's results words, `#145`); Session 163 (the trimmed batted-ball card: no contact ribbon (ground, line, fly, pop) and no barrels strip, so `data/batted_ball_profile.py` sends no `mix` or `summary` and no longer takes `league_dir`, and `data/plate_appearance_reader.LeagueContact` no longer carries `class_values`; the map's column holds the gauge, the class key, the result key, the legend and the numbers, `#145`); Session 161 (review round 2: the Statcast tab's batted-ball card in the data row, the bins view's legend; review round 2 of #197: `league_class_counts` (the raw denominators) and tuples from the reader, the Advanced tab's axis "Results gap", the Barrel red as one token; `/player/<id>/statcast` and the player page's tab bar and teaser in `web/routes/player.py` and `player.html`, `?brief=1` on `/api/player/<pid>/batted-balls`, the grid map's payload (`fingerprint`) removed from `data/batted_ball_profile.py`, `#145` Statcast slice 2); Session 160 (review round 2: `league_class_counts` (the raw denominators) and tuples from the reader, the Advanced tab's axis "Results gap", the Barrel red as one token; review round 1: the class regions table measured at 1.6 KB per reply, exact barrel edges, `BURNER_LA` and `FLARE_LA` documented, a missing date is no date, the Advanced tab's gap description, the ribbon's barrel strip in the Barrel red; `ball_classes.py` six classes of a batted ball and `data/plate_appearance_reader.league_class_shares`, `data/batted_ball_profile.py` `statcast` payload, barrels as the Barrel class, the hitter-only results gap that replaced the old gauge, `/api/player/<pid>/batted-balls`, `#145` Statcast slice 1); Session 159 (`web/static/recent_form.js` and `.css` draw the `expected` block as the ratings band with its legend and Hide/Show, see `frontend_guide.md`, `#145` slice 3, review round 1, on top of the squashed slices 1 and 2; the `expected` block of `/api/player/<pid>/recent-form`, `data/recent_form.py`, `#145` slice 2, review round 1: the window is judged before the series, any fit or database fault costs the block, a fit still being built is `building`; `data/expected_form.py`: the Recent form ratings band, a league-internal fit from current ratings to the season rate with a game-clustered spread, a smoothed variance line with a floor, an out-of-fold R-squared gate and a per-key single-flight cache that remembers failures, display only, `#145` slice 1, review round 1); Session 158 (uncached, `_client_lock()`-serialized `GET /api/league/draft` in `web/api_routes.py` and external batched DOM/delegation/toolbar module `web/static/league_draft_helpers.js`, `#142` slice 3e-1); Session 157 (lazy `/league` Advanced Scatter tab via `LeagueCache`-backed `/api/league/scatter`, `window.AdvSeason.{init,cancel}` lazy stepper mount, permanent `.panel` frame, empty-side guards, WCAG 2.5.3 labels, keyboard `aria-pressed` side toggle & focusable narrow chart region, `#142` slice 3d, review fix round 1); Session 156 (latest-`eval_date` scoping via `evaluation_store.latest_{prospect,surplus}_date` across 5 `web/queries.py` functions and 3 `web/team_queries.py` minor-league queries, `#142` slice 2e); Session 155 (lazy `/league` Prospects tab via `LeagueCache`-backed `/api/league/prospects`, retry-safe dropdown reset, `initSort` + `data-sort-value`/`lt-num` sorting, `data-csv-text` CSV export, Column guide, `#142` slice 3c, review fix round 1); Session 154 (review round 2: `ContactModel.bin_value`/`bin_counts` read by `_fingerprint`; review round 1: `_fingerprint` on `contact_quality.bin_of` with `off_map`, one `core` rule, `v_mid`; `data/batted_ball_profile.py` `_fingerprint`, the `fingerprint` key of the card's route, `#145` card 3); Session 153 (`promotion_readiness` `LeagueCache`-cached threshold calibration and preloaded batch context, `evaluation_store.outcome_view_cols` / batched `get_draft_pool` views, request-scoped `g` memoization for `get_payroll_summary` / `_league_pos_rankings`, `get_db()` reuse in `get_payroll_summary`, per-pid `get_path` caching in `get_depth_chart`, and `queries.get_affiliates` reuse in `routes/team.py:team_minors_all`, `#142` slice 2d); Session 152 (review round 3: `figures` docstring limited to the NOT NULL columns; review round 2: histogram span edges, the luck cache documented and bounded; review round 1: `batted_ball_profile` says nothing about standing inside the even band and "the contact he allows" for a pitcher, `show_batted_balls` by primary-key lookups; `web/routes/player.py` `show_batted_balls`, `_batted_balls.html`, `batted_balls.js`, `batted_balls.css`, `data/batted_ball_profile.py` standing and the hard-hit note, `#145` card 2); Session 151 (review round 1: `seasons_of` by key, `league_luck` cache and overflow, NULL-safe league figures; `data/batted_ball_profile.py`, `LeagueContact.class_values` in `data/plate_appearance_reader.py`, `/api/player/<pid>/batted-balls`, `#145` card 1); Session 150 (`data/recent_form.py`: `standing`, `standing_text` and `standing_note` against the league average replace `form`, `form_text`, `form_note` and `earlier`; `recent_form.js`, `#145`); Session 149 (a pitcher's stat names, descriptions and hot and cold margins, and the note "only a rule of thumb", in `data/recent_form.py`; "Through Aug 13" in the pitcher's tooltip and a one-line message for a window with no valued point in `recent_form.js`, `pitcher_outs.py` sharing `FIP_WEIGHTS` with `rolling_stats.py`, `#145`); Session 148 (explicit `LeagueCache` invalidation across `web/{api,settings,feedback}_routes.py` writes and guarded background refresh/recalc `finally` blocks, plus `/api/game-date` 60s/15s TTL cache and `client.configure()` serialization under `game_date_lock`, `#142` slice 2c, review fix round 1); Session 147 (`data/pitcher_outs.py`, a pitcher's menu with FIP and K-BB% in `data/recent_form.py` and `rolling_stats.py`, the `era` format in `recent_form.js`, the season typed as an int in `recent_form()`, no FIP over a window with fewer than 12 outs and none for a league under 3,000 outs, `recent_form.js` gaps for a point with no value and the no-stat fallback, `#145`); Session 146 (`data/batted_ball_aggregate.py` `season_totals_by_player`, `years=[]` as no season and a failed season not blocking later ones, `web/batted_ball_queries.py`, `get_scatter_data(season=)` in `web/queries.py`, `/api/league/advanced`, `_advanced_season.html`, `advanced_season.js`, `league.html`'s Advanced tab, `#145` slice 7 part B); Session 145 (`data/recent_form.py` pitcher windows and one point per batter faced, `x` and `window_hint` in the payload, `recent_form.js` chart axis, `#145`); Session 144 (lazy `/league` Positional Rankings via `LeagueCache`-backed `/api/league/rankings`, `_league_rankings.html`, `LeagueTabs.mountRankings`/`applyOvrColors`, `#142` slice 3b, review fix round 3); Session 143 (`data/batted_ball_aggregate.py`, `batted_ball_season` and `batted_ball_league_season` in `data/db.py`, the aggregate hook in `data/atbats_ingest.py`, `#145` slice 7 part A); Session 142 (the window strip in the flow and field-by-field memory in `recent_form.js`, `recent_form.css` colour minors: blue text 73% lightness; `data/recent_form.py` one point per game day, `windows` and `default_window`, `web/api_routes.py` optional window, `recent_form.js`, `#145`); Session 141 (the Recent form panel's hot and cold colours, `recent_form.css` and `recent_form.js`, `#145`); Session 140 (the Recent form panel's title, menus and hover chart: `_recent_form.html`, `recent_form.js`, `recent_form.css`, `#145` v2, review rounds 1 and 2: chart points rounded to 4 decimals, a card trend only when it is a line, `earlier` and `band` in the payload); Session 139 (`/league` APG tab shell, `#league-bootstrap`, hash sync, Waivers retry/sort/escape/alignment & Trade `selectOrg` abort/error/retry, `#142` slice 3a-2, review fix round 2); Session 138 (shared `/league` lazy-tab assets `_league_tab_states.html`, `league_tabs.{css,js}`, and `sort.js` colspan guard, `#142` slice 3a-1, review fix round 1); Session 137 (per-app `LeagueCache`, `app.py` metadata caching, and `LeagueConfig` connection closing, `#142` slice 2b; the Recent form panel on `player.html`: `_recent_form.html`, `recent_form.js`, `recent_form.css`, `#145` slice 5 page half); Session 136 (`data/recent_form.py`, `xwoba` and the league reference in `rolling_stats.py`, `/api/player/<pid>/recent-form`, `#145` slice 5 data half); Session 135 (contact-quality cache trusts a model for 60 seconds, `#145`); Session 134 (`contact_quality.py` and the league contact reader in `data/plate_appearance_reader.py`, `#145` slice 4; no route yet); Session 133 (`rolling_stats.py` and `data/plate_appearance_reader.py`, `#145` slice 3; no route yet); Session 132 (`plate_appearances` table and its indexes in `SECONDARY_INDEXES`, `atbats_pull` and the background `/atbats` ingest, `#145`; no route yet); Session 131 (affiliate-scoped age 24–32 empirical MLB-absorption scarcity calibration, smoothed `SCARCITY_MULT_DEFAULT`, wired `weights.scarcity_mult`, and scarcity excluded from guaranteed-year blocks, `#18`, review polish; SQLite secondary indexes, gated `ANALYZE`, and `temp_store=MEMORY` in `data/db.py`, `#142` slice 1); Session 130 (final-year contract salary reads the current signed year and a contract with no year left reads as a minimum deal, `#134`); Session 129 (`data/surplus_validation.py` runner, `#29`)

## Purpose

League-wide analytics platform for managing one organization (`my_team_id` in
`state.json`) in a StatsPlus (OOTP) league. Supports farm system evaluation, MLB roster
analysis, trade target identification, standings tracking, and free agent analysis
across every team in the league.

---

## Data Flow

```
StatsPlus API
     │
     ▼
refresh.py ─────────────────────────────────────────────────────────────────────┐
  Writes: players, teams, ratings, contracts, batting_stats, pitching_stats,    │
          fielding_stats, team_batting_stats, team_pitching_stats, games,       │
          league_averages.json, league_settings.json, state.json                │
  Pulls:  /players, /ratings, /contracts, /batting, /pitching, /fielding,       │
          /lgdata (league hierarchy + MiLB league IDs), /gamehistory            │
     │                                                                          │
     ▼                                                                          │
calibrate.py ─────────────────────────────────────────────────────────────────── │
  Reads:  ratings (latest_ratings / scored ratings_history fallback), stats     │
  Writes: config/tool_weights.json (component regression), model_weights.json   │
          (incl. PAP_SCALE from latest stored eval_date & COMPOSITE_TO_WAR)     │
     │                                                                          │
     ▼                                                                          │
evaluation_engine.py ───────────────────────────────────────────────────────── │
  Reads:  ratings, players, batting_stats, pitching_stats, tool_weights.json    │
  Writes: ratings (composite_score, ceiling_score, tool_only_score,             │
          secondary_composite, offensive_grade, baserunning_value,              │
          defensive_value, durability_score, offensive_ceiling),                │
          ratings_history                                                       │
     │                                                                          │
     ▼                                                                          │
outcome_validation.write_development_rates ─────────────────────────────────── │
  Writes: config/development_rates.json, once per completed season (per-season  │
          rates, blend with the common prior, pitch rows, hitters' bat-tool     │
          split); fv_calc reads it in the same refresh. A failure logs ERROR.   │
     │                                                                          │
     ▼                                                                          │
fv_calc.py ─────────────────────────────────────────────────────────────────── │
  Reads:  players, ratings (composite_score/ceiling_score), ratings_history,    │
          batting_stats, pitching_stats, contracts                              │
  Writes: dev_speed (computed first inside the outer transaction so dev_pace    │
          uses current-run z), player_evaluation, player_value_path,            │
          player_outcome_points, player_outcome_view, arb_fit (views            │
          prospect_fv, player_surplus); rolls back if a run evaluates nobody    │
     │                                                                          │
     ├──► outcome_validation.run   (report only: writes config/outcome_validation.json)
     ├──► state.json refreshed_game_date (the date gate's marker: set last)     │
     ├──► farm_analysis.py         (prospect_fv → tmp/farm_scaffold)            │
     ├──► roster_analysis.py       (ratings, stats, contracts → tmp/roster_scaffold)
     ├──► prospect_query.py        (prospect_fv, players, teams — read-only)    │
     ├──► contract_value.py        (stored evaluation + value path — read-only) │
     ├──► prospect_value.py        (stored evaluation + value path — read-only) │
     ├──► trade_calculator.py      (stored evaluation; what-ifs via evaluate)   │
     ├──► trade_targets.py         (players, contracts, contract_extensions, player_surplus) │
     ├──► trade_assets.py          (player_surplus, prospect_fv, contracts)     │
     ├──► team_needs.py            (players, ratings, batting_stats, pitching_stats) │
     ├──► draft_board.py           (prospect_fv, ratings, players + draft_settings.json) │
     ├──► standings.py             (pitching_stats, team_*_stats — read-only)   │
     └──► free_agents.py           (contracts, player_surplus — read-only)      │

                    ┌──────────────────────────────────────────────────────────┐
                    │  statsplusplus.web.app:create_app() (Flask; web/app.py)  │
                    │  Reads: all DB tables via queries.py (read-only)         │
                    │  Routes: /, /team/<id>, /league, /player/<id>, /settings, │
                    │          /offseason (phase-aware, manual toggle),         │
                    │          /changelog (version history)                    │
                    └──────────────────────────────────────────────────────────┘
```

**In-app update experience (Stage 1):** the nav shows a green "⬆ Update" link and
a dismissible "What's New" popup when a newer release exists. A single version
source (`statsplusplus.version.current_version` — source-tree `pyproject.toml`,
then installed metadata) feeds a cached GitHub-releases check
(`statsplusplus.updates`, `/api/update-check`, cached ~6h in `app_config.json`).
The popup surfaces curated highlights from `docs/whats_new.json` for versions newer
than `updates.last_seen_version` (`/api/whats-new` + `/api/whats-new/dismiss`); a
`/changelog` page and a site footer show the running version. The one-click
self-installer is deferred (Stage 2, gated on the external-data-directory refactor).

**Dynamic pages:** `/offseason` is a phase-aware page (behind a manual toggle in
Settings → Dynamic Pages, stored as `offseason_mode` in `state.json`). A sub-phase
stepper (`offseason_phase` in `state.json`) gates which panels show via
`offseason_queries.panels_for_phase`. Panels — **Season in Review** (a
"wrapped"-style season recap: record + pyth verdict, league-ranked
strengths/weaknesses, top WAR performers, farm top-prospects with per-level/
affiliate season lines + WAR, and near-MLB "Knocking on the Door" contributors
with role-scaled expected WAR via `get_season_review`), Arbitration (tender
decisions, perpetual-arb-aware, `$/WAR`-scaled thresholds), Free Agency market
board (unsigned + league-played FAs, need-flag via `get_draft_org_depth` primary-bucket ratio; its optional secondary-position credit is off and unwired, `#41`; Proj
WAR via the shared `compute_player_value`), Extension candidates, and always-on
Trades — all reuse existing valuation data. The chronological phase keys are
`season_review, arbitration, options, free_agency, rule5, spring` (the route
guards against a stale saved phase). `routes/pages.py:load_offseason_panels(tid, phase)` gates SSR loaders strictly to the active phase (`spring` only when `phase == "spring"`, `finance` only when `show["free_agency"]`). Query module: `web/offseason_queries.py`.
Endpoints: `/api/toggle-offseason`, `/api/set-offseason-phase`, and `GET /api/offseason/phase/<phase>` (renders the `#offseason-phase-body` block from `offseason.html` for `"all"` or any non-spring phase, cached in `LeagueCache` scoped by `(slug, sig)` under `("offseason_phase", tid, panel_phase)` where `"all"` maps to `""`, since all server-side writers invalidate the league cache; returns `400` for `"spring"` or unknown phases). A **Contract
Options** panel (`get_option_decisions`) surfaces own-team option decisions:
team options get an Exercise/Decline rec (breakeven `proj_value > option_salary
− buyout`, projected value from the shared `compute_player_value`), player/vesting
options are informational, and `next_last_year_*` options show as a next-offseason
heads-up. A **Rule 5** panel (`get_rule5`) surfaces protection/draft decisions.
Eligibility is OOTP-validated (checked against an exported draft pool, 1,919/1,919
recall): `pro_service_years ≥ years_protected_from_rule_5 − 1` (OOTP exposes a
player one year before the raw protection window elapses — `years_protected_from_rule_5`
is the window LENGTH, 4 or 5 by signing age, not a countdown) AND off the 40-man
(`is_on_secondary != 1`) AND `level != '0'` (excludes historical/FA only; MLB-level
players off the 40-man ARE eligible). FV is sourced from `player_evaluation` (the
full table, not the age-capped `prospect_fv` view, which silently dropped 26+
eligibles).

The panel has three sections, all **advisory** (no auto-decisions):

- **40-man header** — count/cap/open and the team's draft position (reverse
  standings, scoped to the 30 MLB clubs). A collapsible **"Need room?"** cut-candidate
  list surfaces the lowest-value 40-man members, gated on BOTH value axes (low
  composite AND low surplus) so a good reliever with a broken-low surplus survives
  on composite and a premium young prospect with low composite survives on surplus.
- **Protect side** — your eligible prospects, triaged into four tiers (Protect /
  Consider / fringe / Expose) by a value × draftability recommendation
  (`_rule5_protect_rec`), each with readiness, a level-qualified season stat line as
  evidence, and a SP→RP role label.
- **Draft-targets side** — other orgs' eligible players, ranked **results-first**
  (`_rule5_target_score` = 0.60 × level-adjusted performance + 0.40 × upside(FV, age); the FV term is the FV's
  percentile within the target's role, starters / relievers / hitters, `_rule5_fv_within_role`, since Phase 5)
  so proven upper-level arms outrank FV-mirages; a top-targets strip gated to
  upper-level reps, a sortable pool with pos/level/FV pills, and a readiness filter
  (default: exclude Distant). Need-fill is a ★ flag only, not a ranking key (Rule 5
  is upside-hoarding, not hole-filling).

Readiness applies a **relief-as-floor** for pitchers (any arm at AA+ or with MLB
service is MLB-ready, since a Rule 5 arm only needs to be carried in the bullpen).
`draft_eligible` is amateur-draft eligibility, not a Rule 5 signal. The panel is only
actionable pre-draft; a league past the Rule 5 draft shows no active eligibles.

A **Spring Training** panel (`get_spring_projection`, `spring_projection_delta`,
`save/load/delete_spring_plan`) is an **Opening Day roster builder**: the GM
constructs a 26-man and sees a projected team cascade respond live. The cascade uses
the pure `statsplusplus.evaluation.team_projection` module — record from the WAR
identity (`replacement_wins + team_WAR`, tanh-saturated), run differential derived
from the record (so the two agree), split into hitting/baserunning/fielding/pitching
facet runs by each player's run-space facet components. Per-league constants
(`RUNS_PER_WIN`, `LG_TEAM_RUNS`, `WIN_BAND_SD`, replacement win%) are fit from team
history by `calibrate.derive_projection_calibration` (defaults for thin-history
leagues). The point-estimate record leads; the header's change panel shows the
**cumulative delta of the whole plan vs the saved plan** (or the auto 26 when
none is saved) — not just the last edit — and expands to a **move-by-move
breakdown** (`spring_change_breakdown`): the config is diffed into discrete moves
(starter swaps, platoon/playing-time changes, staff add/drops, bench add/drops,
role tweaks) and each move's win / run-diff impact is its SEQUENTIAL marginal
effect applied in canonical order, so the moves sum exactly to the headline
total. Season luck cancels between two configs, so the delta is precise; the
±`WIN_BAND_SD` band is a quiet context line. Five views render one shared config (Board / Decisions /
Lineups / Field / Table, default Board), edited in place (patches header + active view,
no full re-render). The **Lineups** view shows two projected **1–9 batting orders** — vs RHP and vs
LHP — derived from the PA pie (`_spring_lineup_cards` → `constructed.lineups`):
per position the starter vs each hand is whoever takes the most PA in that hand's
wedge (a platoon → different names in the two cards), and the nine starters are
ordered 1–9 by COMPONENT — not raw OPS+ — via `_spring_lineup_components`
(`_spring_order_nine`): on-base proxy (eye+contact) leads off, the best overall
vs-hand bat (`facets.bat_*` wRAA) bats 2nd, the best power (pow+gap) hits cleanup
(#4), per The Book / FanGraphs lineup research (design.md §13; the projection
itself is order-independent). A `config.lineup_prefs` lever
(`{style:modern|traditional, leadoff:obp|speed}`) biases it — `traditional` puts
the best hitter at #3; `leadoff:"speed"` puts a strong baserunner
(baserunning_value + speed) on top instead of the OBP leader. Each slot shows the
batting number, player, position, batting-hand badge, and OPS+ vs that hand; the
card header shows the L/R/S mix. The view doubles as a validation lens on the
auto deployment. The **auto-config auto-platoons** (Phase 4 of
`_spring_auto_config`): for each field/DH slot it checks whether splitting the
slot — the best-vs-RHP rostered body on the ~71% RHP wedge, the best-vs-LHP body
on the ~29% LHP wedge (hand-specific value via `_spring_slot_rate_war_hand`) —
beats the everyday starter playing both hands by a worthwhile margin (~0.15 WAR),
and if so writes a `pa_alloc` platoon (changing the projected record). Candidates
are the slot's eligible rostered reserves; this is what corrects a lefty starter
weak vs LHP being deployed against lefties. Playing time is a derived PA "pie": a fixed slot budget (~658 PA, 467 vs
RHP / 191 vs LHP) filled by platoon assignment × realistic start-shares (backup
catcher required), with per-player PA sliders, conservation (reallocating draws from
other players), add/remove, and three-way splits. **Each slot's contribution is
built facet-by-facet in RUNS** (not off the bundled scalar): `_spring_pool` pulls
the raw tools and computes per-player current-age facet runs at a 600-PA baseline
via the evaluation engine's run-space spine (`statsplusplus.evaluation.facet_runs`)
using the same per-league calibration the engine uses (`tool_weights.json` →
`run_space`) — bat wRAA (overall + per-hand from the split tools), baserunning
runs, fielding runs AT each eligible slot, and the positional adjustment per slot.
A PA-wedge allocation (`_slot_contrib`) is valued by summing these: bat per hand,
baserunning/fielding/positional pro-rated by PA, then run → WAR via the league
anchor. This keeps a platoon bat's offensive edge in the BAT facet so it is never
scaled down by the slot's defensive/positional penalty (fixing a bug where adding
a better vs-LHP bat out of position could lower the projection). The
`PlayerContribution` facet shares (`bat/br/fld_share`) are each player's real run
split, so the engine's facet breakdown is honest. Falls back to the scalar
slot-adjusted path (`_spring_slot_war`) when a league's calibration predates the
run-space model.
**Per-player PA cap:** because each position's pie is balanced independently, a
multi-position utility bat could be allocated more than a full season of PA
across spots; `_spring_contributions` sums each hitter's total PA across all
positions and, past a realistic ceiling (`_SPRING_PLAYER_PA_CAP` ≈ 700), scales
his per-position reps and the WAR they generate down proportionally (he still
plays everywhere, just less) and emits an `over_allocated` warning naming the
player and positions — so the projected record stays physically possible.
Out-of-options is a per-player user toggle (not in the API) that forces a must-decide.
**Roster/bench accounting is derived, not static:** `_spring_contributions`
aggregates each hitter's projected-contribution WAR + pie PA across all positions
(`constructed.hitter_pie`) and exposes `constructed.active_hitters` (the union of
everyone taking pie PA — incl. platoon partners added via `pa_alloc` — and the
explicit `config.bench` reserves), so no rostered body goes unaccounted. The
**bench** renders as *reserves*: each chip shows the player's full-season RATE
(primary — his value if pressed into duty, since a pure unused reserve's projected
contribution is ~0) plus his projected pie contribution + a "plays {pos}" tag when
he's actually filling a platoon/backup pie. An "+ add reserve" control adds bench
depth (hitters not already rostered). **Staff (rotation/bullpen) rows** are valued
by the ROLE each arm fills, with one pitcher-role valuation (pitcher evaluation
step 8, `_spring_role_war`): his native role is his own `war_proj`; the other role
is his evaluation re-priced in that role (`service.evaluate` with a bucket
override, the run spine's role-specific WAR per 9 and role innings, as the depth
chart does), so a starter in the pen carries no starter offset. Each role's WAR is
scaled from the spine's role-mean innings to a full spring slot (`sp_war` /
`rp_war`), and `_spring_contributions._war_per_ip(pid, role)` applies it per
inning to the IP he'll throw in that role. Each row shows a per-full-
slot WAR RATE (role-valued talent) plus his calibrated role-IP CONTRIBUTION and
projected innings. **Staff IP is calibrated per league** (`_spring_staff_ip`,
one source with the depth chart since the pitcher evaluation step 8 review:
`team_queries._depth_chart_staff_ip`, the last two complete seasons; rotation =
innings of pitchers used as starters, bullpen = the top-8 relievers' innings; the
rest of a team's relief innings come from arms off the 26; generic 830 / 615 IP
without that history; the team-projection calibration and the league-mean anchor
are cached by league directory and evaluation date). Role IP is distributed by each role's share weight over a
FULL staff's weight sum, so a SHORT staff (e.g. a 7-man pen) under-covers the
season rather than inflating each remaining arm's innings. **The roster is an
explicit 26:** the auto-config fills a full 8-man bullpen (ranked by RP-role
value), the bench fills to 4, and the 26th spot is a GM choice between a 5th bench
bat ("+ add reserve") and an 8th arm ("+ add arm", `springAddArm`); a `N / 26`
count readout in the header (green at 26, amber under, red over) shows the roster
size. **Handedness badges** (from `latest_ratings`): pitchers show an RHP/LHP badge
(`throws`) on every staff row, candidate, and add-arm option (lefties
highlighted), and a bullpen with NO left-hander raises a `no_lhp_reliever`
warning (a pen usually carries at least one lefty specialist); hitters show an
RHB/LHB/SHB badge (`bats`, switch = S) on lineup starters, bench reserves, the
swap pool, the Field cards, and the Table, with lefties/switch-hitters
highlighted for at-a-glance lineup-balance reading. Plans persist per team in
`config/spring_plans.json`. Endpoints: `/api/spring-plan`
(GET/POST/DELETE), `/api/spring-project` (POST). The pool's wOBA stat surfaces the
exact stored model projection (`ratings.proj_woba`, written by the evaluation engine
from the tool→wOBA fit), falling back to an OPS+ × league-wOBA estimate for leagues
whose ratings lack `proj_woba` (before their next refresh). **Platoon intelligence:** every pool hitter carries a `platoon`
profile (`_spring_platoon_profile` from projected split OPS+ — strong/weak hand +
split; `real` when the gap is meaningful AND the strong side is above average),
surfaced as a `vs{hand}HP +N` badge on candidate/table rows. `get_spring_projection`
also returns `platoon_suggestions`: for each hitter slot (field **and DH**) not
already platooned, `_spring_suggest_platoon` proposes the best strong-side partner
for the starter's weak hand, projects the win delta of applying it, and surfaces
only net-positive ones — the board shows a one-click "Apply" that writes the
suggested `pa_alloc`. DH platoons are supported (no defensive cost); a DH partner
is restricted to players not already an everyday field starter (no double-roster).

**Offseason budget (finance settings):** driven by per-league finance settings
(`statsplusplus.config.finance_settings`, stored as
`config/finance_settings.json`). Rather than reconstruct OOTP's cash-flow-based
budget math (which isn't fully recoverable from stored data), the user enters the
free-agent figure the game already shows on the contract-offer screen — "money
for free agents" (`fa_budget`). The standalone budget panel was removed (Session
89); the editor is now inline in the Free Agency **targets cart**, where the
draw-down happens. The FA cart draws down from `fa_budget`
(`finance_settings.available_for_fa`, pure). Each FA row carries a
**recommended contract** (`finance_settings.recommended_contract` — value-based
`aav = max(avg_aged_war × $/WAR, min_salary)`, where the peak WAR is aged across
the chosen term so an aging FA is priced for what he'll produce on the deal, not a
peak he won't reach again; age-curve length; a cost *estimate*, not the player's
demand, which the API doesn't expose). The same recommended contract shows on the
**player page** Surplus Projection panel for free agents, alongside a per-year
WAR/value/surplus projection over the proposed deal (single source of truth). A
**localStorage per-league targets cart** (`spp_fa_targets_<slug>`) draws down
`fa_budget` by each target's AAV (single-offseason money), with per-target
AAV/years override; on load, a target the user has not edited takes the board's current
estimate (Phase 5), an edited one keeps the user's numbers. Endpoints:
`GET`/`POST /api/finance-settings` (shared `finance_payload`). The
pipeline-aware length / market-tax refinement of the estimate and a needs-first
positional-grid front door are deferred.

**Rule:** `fv_calc.py` is the sole writer of `prospect_fv` and `player_surplus`.
All other analysis scripts are read-only against the DB. Its stored-row inserts (`player_evaluation`,
`player_value_path`, `player_outcome_points`, `player_outcome_view`) name their columns, so a database another
version extended stays writable; `init_schema`'s migrations add this version's columns to an older one.

**Unstored players on the player page.** A minor leaguer with no stored evaluation (an org veteran past the
prospect cutoff, or a player added since the last refresh) is valued on the fly by the batch model
(`player_queries._evaluate_unstored` → `service.evaluate`, not stored; `_prospect_surplus_detail` returns the surplus
and its per-year table), so his surplus is not a silent $0. His odds and outcome chart wait for the next refresh.

---

## Scripts

| Script | Purpose |
|---|---|
| `data/refresh.py` (package; `python3 -m statsplusplus.data.refresh`) | Pulls data from StatsPlus API into DB (all teams). |
| `data/surplus_validation.py` (package; `python3 -m statsplusplus.data.surplus_validation [--league SLUG] [--json]`) | Read-only report of pass / warn / fail / skip checks on stored surplus (prospects, cross-position, age at fixed FV). Reports only; a league with no stored evaluation skips every check. |
| `data/fv_calc.py` (package; `python3 -m statsplusplus.data.fv_calc`) | Computes FV for all prospects + surplus for all MLB players. Uses composite_score/ceiling_score when available, falls back to OVR/POT. About 14 s on an eMLB-size league with the outcome distributions (budget R-E2: 15.2 s). |
| `data/evaluation_engine.py` (package) | Custom player evaluation — computes Composite_Score, Ceiling_Score, Tool_Only_Score from tool ratings. Non-linear piecewise tool transform, WAR-derived recombination shares, asymmetric pitcher stat blend, SP innings-volume adjustment. Component-level scores (offensive_grade, baserunning_value, defensive_value, durability_score) and component ceilings. Component-level regression for weight derivation. Two-way player handling. Age-weighted ceiling blend, POT soft cap. Pure functions + batch pipeline. |
| `farm_analysis.py` | Farm scaffold for the managed org (`my_team_id`) — ranked prospects, grade tables, FV history, dev signals. |
| `roster_analysis.py` | MLB roster scaffold for the managed org — player cards, stat lines, contract info, surplus. |
| `prospect_query.py` | League-wide prospect rankings and farm system comparisons. |
| `draft_board.py` | Draft board CLI; the core is `statsplusplus.draft.board` (league dir passed explicitly). `draft_value` adds no risk-label penalty (inside FV since R7) and no Acc=L penalty (none anywhere since §5h), and no ceiling bonus or SP control floor (Phase 5); the pool payload sends the upside label (`presentation.upside_risk`) and Upside, not the stored risk. Draft board analysis — board display, best-available, two-list-merge pick list, auto-draft upload, comparison, simulation. Configurable via `statsplusplus.config.draft_settings` parameters. |
| `config/draft_settings.py` (package) | Draft board settings persistence and validation. Manages the slider parameters (the draft board shows 8; risk tolerance (R8) and upside (Phase 5: no ceiling bonus) are kept in the saved settings but have no slider and no effect; the reliever discount slider was removed in pitcher evaluation step 4) (needs, balance, arsenal, personality, contact penalty, accuracy, survival threshold) per round group. Stored at `config/draft_settings.json`. |
| `scripts/research/` | Research tier (R8): `benchmark` (the `statsplusplus.cli.benchmark` shim runs it), `model_regression`, `analyze_grade_divergence`, `proto_value_grade`, `development_rates_report`, `eval_baseline`, `page_golden`. May use model internals; nothing outside the directory imports it (architecture rule 7). |
| `presentation.py` (package) | Presentation adapter: bust flag, Bust % / risk colours, draft-board profile-pill cut-offs. Jinja global `pres` (registered in `src/statsplusplus/web/app.py`) and CLI (`draft_board` flags). |
| `exit_velo_unit.py` (package) | The unit of a league's stored exit velocity (`#145`): mph or km/h (a metric export is about 1.609 times larger). `data/plate_appearance_reader.league_ev_unit` resolves it (the league's `exit_velo_unit` setting in `config/league_settings.json`, else detection: the median of the first 2,000 stored batted balls in (season, `pa_id`) order, read through the unique index with no sort, above 120 means km/h, and under 300 balls it is mph; 300 is also the aggregate's `MIN_LEAGUE_BIP`, so one constant; detection is kept 60 seconds per database, and the setting file is re-read when its modification time or size changes) and every reader of `plate_appearances.exit_velo` selects it through `ev_select`, so stored rows stay raw and the fixed mph thresholds of `ball_classes` and `contact_quality` keep their meaning. The unit is part of the contact model's cache key, the class-count cache key, the pitcher percentile pool cache key, the expected-form signature and the batted-ball aggregate's `source_sig` (a hash part and a `:kmh` suffix, both only when not mph, so an mph league's aggregates are not rebuilt); a change of unit rebuilds them with no re-ingest and no schema change. The aggregate is stored in mph, converted when it was built, so a season whose recorded unit (`built_unit` of its `source_sig`) is not the current one is rebuilt from the raw rows on first need (`batted_ball_aggregate.ensure_current`, called by `usable_seasons`, so a web request can write the aggregate tables, and, before the pull check, by `refresh._spawn_atbats_ingest`; one rebuild at a time per process, a reader waits at most 2 seconds for the rebuild lock and 2 seconds for the database and otherwise skips without remembering anything, a real build failure is logged and remembered for 5 minutes), and a season that could not be rebuilt is left out by `usable_seasons`, so the card, the Advanced tab's batted-ball metrics and the pitcher contact rows never show a mix of converted and unconverted figures. The Statcast card says "Exit velocity converted from km/h." once, in its legend, for such a league. |
| `contact_quality.py` (package) | League-internal contact quality (`#145`): expected wOBA of a batted ball from exit velocity (5 mph bins) and launch angle (6 degree bins). Each bin's mean wOBA value comes from the league's own results with the calibrated weights; a bin keeps n / (n + 20) of its own mean and takes the rest from the mean of its eight neighbouring bins, which is itself shrunk toward the league mean by the same 20 (no neighbours: the league mean). `validate` is the gate, a guardrail: fit on the earlier part of the season by date, require a lower error than the league mean on the later part, report R-squared and bias. `data/plate_appearance_reader.league_contact_model` builds it per process (nothing stored, one build at a time, trusted for 60 seconds before the season's fingerprint is read again, so a page view costs one indexed lookup and a change to the stored rows shows up after at most 60 seconds; a new season is built at once, an in-memory database is never cached, and the background ingest runs in its own process so it cannot clear the cache) and returns the gate result with the model only when the gate passed (`usable`); a contact-quality series is shown only then. Regular-season batted balls only. Sprint speed is not in the model. Display only; the player page's Recent form panel reads it (through `data/recent_form.py`). |
| `ball_classes.py` (package) | The six classes of a batted ball (`#145` Statcast page): Barrel, Solid contact, Flares and burners, Topped, Under, Weak, from exit velocity and launch angle by fixed regions (Savant's, as the owner described them), in one table (`CLASSES`) with every number a named constant and the order of the tests as the precedence. `classify(ev, la)` is computed on demand and never stored; `region_columns()` gives the regions as columns of runs for the page to paint (the same for every league). The constants are MLB's and are not tuned: on one league's season the 10th-percentile exit velocity (60.2 mph), the angle where the league's result by angle crosses the average ball on the ground side (0 degrees) and on the fly side (42) land within a fifth of a mph and two degrees of them, and the barrel window catches 10.8% of balls (`scripts/research/class_shares.py` reports the shares and flags a league above `BARREL_SHARE_FLAG`, 15%, for the owner to calibrate). `data/plate_appearance_reader.league_class_counts` is the league's number of balls per class (the raw denominators) and `league_class_shares` the share of each, both tuples, kept 60 seconds per process. Display only. |
| `data/batted_ball_aggregate.py` | The per-season batted-ball aggregate (`#145` slice 7): `build_season(conn, league_dir, year)` recomputes one regular season from `plate_appearances` into `batted_ball_season` and `batted_ball_league_season` in one transaction (counts and sums, league-relative hard-hit cut, 8 to 32 degree sweet spot, a barrel from the contact model's top 7%, NULL model columns when the gate failed, nothing below 300 batted balls); `season_totals_by_player(conn, side, years, min_bip)` is `season_totals` for every player in one query (`years=[]` is no season); `refresh(conn, league_dir)` rebuilds the seasons whose raw rows, wOBA weights, constants or `BUILDER_VERSION` changed (`source_sig`) and backfills an empty table, skipping a season under the minimum after one count; `season_totals` sums a player over seasons with the denominators the NULL model columns need. Expected wOBA and the barrel cut are in-sample, and the league hard-hit rate is about 0.25 by construction (the cut differs per season). Called by `atbats_ingest` after a pull. |
| `data/batted_ball_profile.py` | The data behind the Statcast tab's batted-ball card (`#145`): `profile(conn, pid, side, season)` builds one payload from the aggregate tables and his own balls: the headline phrases (one `PHRASES` table, league-relative bands, rules of thumb and unvalidated), the results gauge for a hitter only (his produced against expected wOBA on contact: ahead of, behind or in line with his contact, a verdict whose band narrows with the batted balls, the league's hitters as a histogram; a pitcher has none), the `statcast` map data (each ball's class, whole numbers only, a dot per ball up to 700 balls and counts per contact-model bin per result above, his share of balls in each class beside the league's, the class regions; barrels in the class key and in the numbers are the Barrel class; the type phrase is still read from his ground, line-drive and fly-ball shares against the league's, which are no longer sent as a `mix` block: the shares and the league's still arrive as strings in `numbers`, so the type phrase has no figure beside it until "Show the numbers" is opened) and the exact figures for a disclosure. (The earlier grid map of his balls on the contact model's bins is gone: the six-class map replaces it.) `{"show": false}` with no aggregates or no rows, `state: "sofar"` under 50 batted balls, no expected-wOBA figures for a season whose gate failed. His seasons are primary-key lookups per league season (no scan); the league's results-gap histogram is cached per database, season and `source_sig` (hitters only), with an `overflow` count past its span; an unknown season is `{"show": false}`. `hand` (`all`, `L`, `R`) limits the figures counted from his own balls (the map, class shares, exit velocity, hard-hit, sweet-spot, barrels) to the balls against one opposing hand, set beside the league at the same matchup; the headline, the results verdict, expected and actual wOBA on contact and sprint speed come from the season aggregate, which has no hand split, and stay on all his balls (their numbers carry `all_only`, and the reply lists them in `all_only_fields`, with `hand_bip`, the balls against that hand). A hand view has no floor: under 50 season batted balls it still draws the map, the numbers from his own balls and the field, with no headline, no verdict and no season-level numbers yet; only `hand=all` keeps the "so far" state it had before. Unless brief, the reply carries `field` (`zone_reader.field_block`) for both hands whatever `hand` is, also under 50 batted balls, and `unknown_hand`. |
| `data/expected_form.py` | The Recent form panel's ratings band (`#145`): where a player's ratings alone put his rolling stat and the range it usually lands in. Display only: nothing here feeds FV, composite or surplus, nothing is stored and no table or `db.py` change is involved. For hitter wOBA, xwOBA, OPS, K% and BB% and pitcher wOBA, xwOBA, FIP (on the league's ERA scale: FIP over the innings his outs make, plus the league's FIP constant), K%, BB% and K-BB% it fits, once per league, season and side, a weighted least squares map from the players' CURRENT ratings (`latest_ratings`, on the 20-80 scale through `norm_continuous`) to their season rate, over players with at least 300 PA (200 BF); weights are 1 / (sampling variance + the spread the ratings leave unexplained), and a player in the fit is read from the fold that did not contain him. The band is `expected ± BAND_Z × sqrt(v / (window × denominator per PA) + tau²)` (`BAND_Z` 1.0, read only by the drawn `low` and `high`; the coverage gate is at ±1 whatever it is): `v` is the per-denominator variance with each GAME's plate appearances as one draw (counting each PA as independent is about a quarter too narrow), `tau²` the leftover spread of talent; on held-out rolling values it covers about two in three (65-70% on two leagues; `scripts/research/expected_band_coverage.py`). The gate is empirical coverage, not R-squared: the band is shown when its held-out coverage at windows of 50, 100 and 200 (game-granular rolling windows over each player's own games) is within 62-74% (`COVERAGE_LOW/HIGH`; a share is only known to about 2 points, and a tighter 65-71% hid a stat whose coverage was 64.8%) at every window it could judge, and at least two were judged; else the reason is `poor_coverage` (outside) or `no_fit` (unstable). A stat whose out-of-fold R-squared is under 0.40 is still shown with `weak: true` (and `weak_note`: ratings explain little of it, so the usual range is wide). A window is judged when at least 60 held-out players give it a value (one player's overlapping values count as one), on whole games (a starter's window of 50 holds 50 to about 75 batters faced; the research script also counts the chart's exact windows), and a FIP value needs 12 outs as the chart's does. `tau²` is fit by moments, so at the season's own sample size a band covers about 68% by construction however little the ratings explain: the gate catches drift and clustering the variance line misses, not a stat the ratings barely explain (that is `weak`). There is no "too wide" rule: an honest band's half width stays under the league's own spread of rolling values at the same window (the full band runs at 1.15 to 1.88 times that spread on two leagues), so a rule at twice it could not fire. A league whose ratings export has no values for the ratings a stat needs has `missing_ratings`, FIP without stored pitching lines `no_fip`; wOBA, xwOBA and OPS also need the league's wOBA calibration (xwOBA its contact model). A window under 50 has none. The fit is a rule of thumb that depends on the league's ratings scale and on whether stored ratings are scouted (not known), is league-internal (no external tables) and reads ratings written after the season as current. The per-unit variance is a straight line in the expected value with a floor of a quarter of the pool's median (the fit's weights and the band both read the line, never a player's own noisy variance, so a player with no events cannot dominate the fit or collapse a band); a rate's band is cut at zero, K-BB% is not. Cached per process like the contact model (TTL, then a cheap signature of the plate appearances, ratings, wOBA weights and ratings scale; bounded) with one build at a time per league, season and side (another league or the other side is never held up; a request that finds a build running is served the previous fit, else waits up to 20 s and then gets the reason `building`); a build or signature that fails (a missing table, a singular system) is remembered for 30 s as `no_fit` and `expectation` never raises; `warm_up(db_path, league_dir)` builds both sides in a background thread (not wired into the app). A first build takes about 5 to 10 s per side on a full season (measured on two leagues: hitters 5.2 and 7.5 s, pitchers 5.1 and 9.7 s, the pitcher build also deriving every game's outs for FIP); the pitcher signature also follows the stored pitching lines FIP's constant comes from. |
| `hit_zones.py` | The zone field's table and arithmetic (`#145`), pure and display only. `CODE_CELL` maps a `hit_loc` code to one of 40 drawn cells (24 outfield depth cells: six lateral blocks by four ordered rings; two down-the-line cells; eight home-run wedges; four infield lanes; two side cells for balls through the infield; codes 12 and 28 are left undrawn because where they land could not be told), and a code in no cell is not drawn and in no share. `cell_counts`, `zone_field` (every cell always present with his count, the balls its share is taken over, his share, the league's, the share shown and a colour tone in -1..1) and the fade: the share shown is his blended toward the league's by `n / (n + FADE_K)` (`FADE_K` = 40, `n` the balls the share is taken over: outfield balls for the outfield cells, infield balls for lanes and side cells, home runs for wedges), so a handful of balls cannot paint a saturated cell; real counts are kept beside it. A cell is unfilled inside two points of the league (one point for a depth cell). There is no minimum of balls anywhere. Depth is an order, never feet. `batter_side` makes a switch hitter bat opposite the pitcher. |
| `data/zone_reader.py` | Reads the balls behind the zone field and the hand toggle (`#145`), read-only. `player_balls` is one query for a player's regular-season balls in play with the opposing hand of each (the pitcher's throwing hand for a hitter; the batter's side for a pitcher, a switch hitter opposite the pitcher; the opponent's hands are primary-key lookups inside it, and a pitcher's own hand is passed in). Hands come from `ratings` (letters R, L, S; R, L). `league_matchups` reads the league's hands once and makes one pass over the season's balls in play, counted per matchup (batter side by pitcher hand) into integer lists, each distinct exit velocity and angle classified once (about 0.6 s on a 250,000-row season, was 1.1 s); kept 60 seconds per database file, season, unit and thresholds, one build per key at a time, and cleared with `clear_contact_cache`. `field_block` builds the payload: both hands always, each against the league at the same matchup (a hitter's own side against that pitcher hand; a pitcher's own throwing hand against that batter side); `None` when neither he nor the league has a ball with a location. `unknown_hand` counts his balls whose opponent's hand is unknown (in the "all" figures, in neither field). |
| `rolling_stats.py` (package) | Rolling-window plate-appearance stats (`#145`): `rolling_stat(series, window, stat)` over a player's `plate_appearances` rows (wOBA with the league's calibrated weights, OPS, AVG, OBP, SLG, K%, BB%; a pitcher's rows are batters faced), pure and display only. Result codes are inferred (`RESULT_CODES`), walks are all unintentional, the sacrifice flag (seen on walks, ground outs and air outs only) removes an at-bat from an out and makes a flagged air out a sacrifice fly (inferred; on a walk the flag's meaning is not confirmed), and order is date, time, game, inning, outs, id (the API id is not chronological, so a batter twice in one inning with the same outs can be misordered). `data/plate_appearance_reader.py` loads a `PaSeries` (regular-season games only, postseason left out because its game type is unobserved; the side and season travel with it; the default season is the latest of any game type, so early in a season it is empty rather than last year's) and the calibration (read-only; a placeholder league wOBA is flagged and not returned as a value). Results carry `higher_is_better` and `NOTES` carries the intentional-walk sentence. `xwoba` (xwOBA, the contact-quality stat; `expected=` takes the league's model, so it is in `ALL_STATS` and not in `STATS`) counts each batted ball at its modelled value and everything else at what happened, with wOBA's denominator; `league_stat(mix, stat)` is the league reference from the season's result counts (`data/plate_appearance_reader.league_result_mix`, grouped once and kept 60 seconds per process), and for contact quality it is counted the way a player's value is (the league's wOBA numerator with the balls in play's actual sum swapped for the model's, `ContactModel.total_expected`), close to the league's wOBA but not equal to it. The payload says what the league value is (`league_label`, `league_basis`) and leaves it out below 2,000 league plate appearances. A two-way player is read on one side only, by his stored role. `data/recent_form.py` assembles one player's panel data (window, stat, current, season, league, a one-point-per-game-day trend, which windows are offered, the offered stats with their group, description and a card each; xwOBA only when the league's gate passed) for `/api/player/<pid>/recent-form`. |
| `projections.py` (package) | Depth chart and spring helpers: position assignment (observed fielding games, including a utility man's sub-3-game positions, weight his positions before the ratings fallback), playing-time allocation (`allocate_playing_time`, which re-applies the per-player PA cap after redistribution, `backfill_dh` for the capped DH backfill, `allocate_pitcher_time`), roster availability (option / non-tender decisions), OPS+ display projections, and ERA / FIP from a full-season WAR (`project_era(war, bucket, lg_era)`). No WAR model of its own since R8: WAR comes from the stored value path (`war_rate`; a season off the path takes the nearest path season), a starting-pitcher prospect pushed to the bullpen is re-priced through `evaluate(..., Overrides(bucket="RP"))`, and the league position ranks read `evaluation_store.season_war_rates`. Since the pitcher evaluation step 7 review the depth chart takes its rotation and bullpen innings from the league's last two complete seasons (`team_queries._depth_chart_staff_ip`: starters' IP, top-8 relievers' IP), scales each arm's full-season WAR by his innings over the spine's role-mean IP, and re-prices any pitcher whose evaluation bucket differs from the chart role (a listed reliever who starts by usage, or the reverse) through the same bucket override. |
| `data/comps.py` (package) | Tool-profile comps: MLB player-seasons matching a ratings profile (`find_comps`, `summarize`; explicit ratings scale). Used by the player page (prospect comp stats; target and comps on the league scale since R8) and `scripts/comp_validate.py`. |
| `contract_value.py` | Contract surplus breakdown from the stored evaluation and value path; `--retention` via `evaluate(..., Overrides)`. CLI only. |
| `prospect_value.py` | Prospect FV, Upside, Bust %, surplus and value path from the stored evaluation; what-ifs via `evaluate(..., Overrides)`. CLI only. |
| `trade_calculator.py` | Trade package evaluation — surplus balance with sensitivity ranges. Accepts player names or IDs via `--offer`/`--receive`. Team-agnostic. |
| `trade_targets.py` | Trade target finder — MLB players by position with contract status (RENTAL/ARB/RENTAL+EXT/OPTION/CONTROLLED), seller classification, split ratings, pro-rated salary. |
| `trade_assets.py` | Tradeable assets for any team — MLB surplus players + farm prospects ranked by value. |
| `team_needs.py` | Positional needs vs league average — OPS/ERA gaps flagged by severity, upgrade priority list, platoon flags, `--aaa-roster` for full AAA depth. Works for any team. |
| `standings.py` | League-wide standings — pythagorean W/L alongside actual W/L (from `standings` table) with delta (Δ) column. `--actual` flag shows team-specific actual record with delta. `--team <ABBR>` shows team-specific actual record + playoff picture (division leaders, WC race with GB). Importable: `actual_record()`, `all_actual_records()`, `league_standings_actual()`, `playoff_picture()`. |
| `free_agents.py` | Upcoming free agent class — expiring contracts with FA/ARB/TO status. ARB-eligible players (service time < 6 years) distinguished from true walk-year FAs. |
| `player_utils.py` | Shared evaluation logic — bucketing, FV calc, WAR/aging curves, normalization. |
| `league_config.py` | Single abstraction for league-specific settings. Loads from `league_settings.json` + `state.json`. |
| `constants.py` | Valuation tables — FV→WAR, OVR→WAR, aging curves, arb %, discount rates. |
| `db.py` | DB connection, schema init, 20 idempotent secondary indexes + gated `ANALYZE`, WAL mode, `temp_store=MEMORY`, `timeout=30`. |
| `data.py` | Data access helpers (used by farm_analysis.py). |

---

## DB Tables

| Table | Owner | Description |
|---|---|---|
| `players` | `refresh.py` | All players across all orgs and levels. Expanded fields: injury (DL status, days), service time (exact years/days), roster status (DFA/waivers/traded/FA), draft history, demographics, `organization_id` (org attribution — see `db.ORG_ID_SQL`), `player_league_id` (negative = international-complex, drives level=8). Steady-state refresh pulls `?retired=0`; first refresh / `--full` pulls all. |
| `teams` | `refresh.py` | Team ID → name mapping (34 MLB orgs) |
| `ratings` | `refresh.py` + `evaluation_engine.py` | Scouting ratings (latest snapshot only). Full 121 columns from refresh. The evaluation engine writes derived columns back to the latest snapshot: `composite_score`, `ceiling_score`, `tool_only_score`, `secondary_composite`, component grades, `true_ceiling`, `positional_percentile/median`, and `proj_woba` (exact model projected wOBA for hitters, from the tool→wOBA fit). Old snapshots pruned on refresh. |
| `ratings_history` | `refresh.py` / `spp-backfill-ratings` | Monthly in-game rating snapshots (80 cols). Ovr/pot, hitter/pitcher tools (cur+pot), all pitch types (cur+pot), extended ratings, and fielding ratings (positional ratings cur+pot, defensive tools; stored from the first refresh after they were added, nothing reads them yet). Backfillable 5+ years via `spp-backfill-ratings` (`statsplusplus.data.backfill_ratings`, `#54`). ~1.3MB/snapshot. |
| `contracts` | `refresh.py` | Active contracts league-wide |
| `contract_extensions` | `refresh.py` | Pending contract extensions (only rows with years > 0) |
| `batting_stats` | `refresh.py` | Batting stats by player/year/split (33 cols). `league_id` NULL = MLB, non-null = MiLB league. |
| `pitching_stats` | `refresh.py` | Pitching stats by player/year/split (53 cols). `league_id` NULL = MLB, non-null = MiLB league. |
| `team_batting_stats` | `refresh.py` | Team-level batting aggregates (split 1: authoritative `/teambatstats` for current & prior year; historical years derived locally from `mlb_batting_stats` via `_derive_team_stats_from_players`) |
| `team_pitching_stats` | `refresh.py` | Team-level pitching aggregates (split 1: authoritative `/teampitchstats` for current & prior year; historical years derived locally from `mlb_pitching_stats` via `_derive_team_stats_from_players`) |
| `plate_appearances` | `data/atbats_ingest.py` (started in the background by `refresh.py:main`) | One row per plate appearance from `/atbats` (`#145`): batter, pitcher, game, date, result code, and exit velocity / launch angle / sprint speed (NULL when there was no batted ball). Key `(season, pa_id)`; the API id is unique within one response but not stable across pulls (an at-bat import can renumber it, `#217`), so each successful, complete pull is authoritative for the seasons it contains. The response is staged in a TEMP table and written only after it was read completely, season by season: a season is replaced (rows whose id the pull lacks deleted, the rest upserted) only when the response holds every distinct plate appearance stored for it, compared by content; otherwise nothing is written for that season and a warning is logged. Seasons absent from the response are untouched, and a failed, empty or non-CSV pull writes nothing. If the API legitimately serves fewer plate appearances than are stored (a restore, an edited game), the season stays as it is, and its new plate appearances are not stored either, until the operator runs the ingest once with `STATSPP_ATBATS_REPLACE=1` on that one command (the refresh starts the ingest with a copy of its own environment, so an exported value would stay on for every later pull). A skipped season is logged as a warning and listed in the ingest's result as `skipped`; the pull is still recorded as done. Identical plate appearances count once in the check but are stored as the response lists them. The next pull therefore removes any duplicates an earlier renumbered pull left, with no manual step. Indexed (in `SECONDARY_INDEXES`) by the unique `(year, pa_id)`, `(batter_id, date, game_id)`, `(pitcher_id, date, game_id)` and `(game_id)`. No sequence column (the API id is not chronological): read in date, time, game id, inning, outs, id order. The API serves only the current season, so history starts when ingestion starts; rows are kept (the per-season aggregate `batted_ball_season` is built from them; they are not pruned). Display only, nothing in the evaluation reads it. After a refresh completes and unlocks, `refresh.py` starts a detached process that pulls once under its own lock (`.atbats.lock`, created atomically); it never delays or fails the refresh. It is also started when the game date is unchanged, so a failed pull is retried, but not while a refresh holds its lock. A pull is needed when a played game of the current season has no rows; games the endpoint did not serve are remembered in `atbats_pull` (a hash of their ids, whether the answer was empty, and when), and the endpoint is asked again after 24 hours of wall-clock time whatever happens, because data can be imported late and OOTP clears it at rollover. A response that is not CSV with an `id` column counts as a failed pull. One full season is about 240K rows and 25 MB in one league sample. |
| `batted_ball_season` | `data/batted_ball_aggregate.py` (built after the `/atbats` ingest; a season built in another exit-velocity unit is also rebuilt by a web read, see `ensure_current`) | One row per (season, player, side) (`#145`): plate appearances, batted balls, summed and maximum exit velocity, counts of hard-hit, sweet-spot, barrel, ground-ball, line-drive, fly-ball and popup balls, summed expected wOBA value (contact model) and actual wOBA value, and the batter's sprint-speed count, sum and maximum. Counts and sums only, so stints and seasons combine; side `pitcher` is the balls he allowed. Barrel and expected-wOBA columns are NULL for a season whose model gate failed. Index `ix_batted_ball_season_player` (player, side, year). Display only. |
| `batted_ball_league_season` | `data/batted_ball_aggregate.py` | One row per season: the hard-hit exit-velocity cut (the harder-hit quarter of the league's balls), the sweet-spot band (8 to 32 degrees), the launch-angle class bounds, the barrel value cut (top 7% by the contact model; NULL when the gate failed), the gate result, the league's own rates and a fingerprint of the raw rows the season was built from. |
| `games` | `refresh.py` | Game results (23K+ games, 2024-2033). runs0=away, runs1=home |
| `fielding_stats` | `refresh.py` | Player fielding stats by position (G, IP, TC, E, ZR, framing, arm). `league_id` column for MiLB. |
| `player_value_path` | `fv_calc.py` | Per-year value path (Phase R step R3, decision A2): `player_id, eval_date, year_index, season, age, war, salary, value, surplus, war_rate`, written from the same `evaluate()` call as `player_evaluation`. `surplus` is each year's share of `player_evaluation.surplus`: for hitter prospects the expectation over the distribution points whose total is above the release floor (0), so the years sum to the total to within $1 of rounding; a floored prospect is 0 in every year; an established player's years are signed (a guaranteed year can be negative). `war` is the expected realized WAR (with the playing-time ramp; surplus and the player page use it); `war_rate` is the full-season talent WAR (development + aging, no ramp; the depth chart and spring use it, since they allocate playing time). `season` = evaluation year + years to MLB (+ 1 for a major leaguer once the regular season is over) + `year_index`. For a major leaguer in season, year 0 (`war`, `salary`, `value`, `surplus`) is weighted by the share of the regular season still to play (`data/season_clock.py`; finalization §6i); `war_rate` stays the full-season rate. Cleared and rewritten each run. |
| `arb_fit` | `fv_calc.py` | The league's arbitration fits (`kind` `pitcher` / `hitter`; `a, b, c, n, w, smear_sp, smear_rp`; none in a perpetual-arbitration league), written with `player_evaluation` and read through `evaluation_store.get_arb_fit` by `service.projected_arb_salary`. Cleared and rewritten each run. |
| `player_outcome_view` | `fv_calc.py` | The FV outcome chart, list chip and Career Outcome panel view of every distribution (finalization §5m; since §6z5 also one row per developing player with no FV, for his projection views only): `player_id, eval_date, model_epoch`, the seven bucket probabilities `p_bust, p40, p45, p50, p55, p60, p65` (edges: the FV-40 WAR, then ladder midpoints), `run_first, run_last, run_share` (the smallest adjacent run holding half or more), `most_likely`, `p25_war, p75_war, p90_war`, `upside` (= `fv_if_works`) and `panel` (the Career Outcome panel payload, JSON) and `detail` (finalization §6z, JSON, NULL before it: the player page's projection views from the same distribution, `evaluation/outcome_detail.py`: peak WAR at 1 in 10 below / P25 / middle / P75 / 1 in 10 above for every age to the peak age, replayed year by year on the player's own path table and checked to end on the stored distribution, with the composite each WAR maps to (hitters on the model's own chain, `outcome_dist.war_to_score`; pitchers on the line through today's and potential's composite); hitters the shared gap-closure share at 3 in 4 / 1 in 2 / 1 in 4 / 1 in 10 and its survival curve, bridged above the 1-in-10 point to the potential odds (P(peak within a quarter WAR of full closure)); pitchers each tool's own progress at those chances, its survival curve and its chance of reaching potential; the potential grade on the ladder). Computed once from the full distribution (`evaluation/outcome_view.py`); read through `evaluation_store.get_outcome_view(s)`. Cleared and rewritten each run. |
| `player_outcome_points` | `fv_calc.py` | Pitcher prospects' outcome distribution (pitcher evaluation step 8): `player_id, eval_date, floor_war, ceiling_war, points` (JSON list of `OUTCOME_POINTS_N` = 256 equal-weight mid-quantiles of the full, residual-smoothed peak-WAR distribution; finalization §5k, 64 before), from the same `evaluate()` call as `player_evaluation`. The outcome panel reads it. Cleared and rewritten each run. |
| `prospect_fv` | `fv_calc.py` | FV grades for prospects and rookie-eligible MLB players (<130 AB, <50 IP, age ≤ 24). Includes `fv_continuous` (pre-rounding FV for interpolated surplus) and, for hitter prospects, `fv_if_works` / `bust_pct` / `star_pct` (Session 115; view on `player_evaluation`). Cleared and rewritten each run. |
| `player_surplus` | `fv_calc.py` | Surplus value for all MLB players. Cleared and rewritten each run. |
| `dev_speed` | `fv_calc.py` | Development-speed metric per player — how fast the developmentally-relevant component (offensive grade for hitters, composite for pitchers) is moving vs same-group/age/league peers, from longitudinal `ratings_history`, as a z-score + POT-gap context + confidence tier. A **separate axis, not blended into FV/surplus** (avoids double-counting). Pure logic in `evaluation/dev_speed.py`; spec at `.kiro/specs/development-speed-metric/design.md`. Cleared and rewritten each run. |
| `trade_block` | `refresh.py` | Player IDs on the trade block (from `/tradeblock` endpoint). Cleared and repopulated each refresh. |
| `standings` | `refresh.py` | Real W-L-GB-PCT-streak-magic# for all teams (from `/lgdata`). Used by seller classification and `standings.py` display. |
| `team_finances` | `refresh.py` | Authoritative OOTP team finances per `(team_id, year)` from `/finances` (payroll, budget, cash, revenues, expenses, market, fan loyalty/interest, ticket price, attendance; non-fatal when disabled). Auto-seeds Offseason FA budget when no manual override is saved (`#52`). |
| `affiliate_leagues` | `refresh.py`, `db.init_schema` | The primary league's own minor leagues (`/lgdata`: level 2-6 leagues whose parent is the primary). Written by refresh (the primary league is found first, then its direct-child leagues; zero affiliates logs a warning); backfilled for an existing DB from `league_settings.json` (`minor_leagues`, `milb_league_map`) only. Stat-row league ids are not a source: they include co-resident top-level leagues. The `mlb_*` views keep the MLB rows of a player currently assigned to one of them (a veteran optioned to AAA). |
| `league_meta` | `refresh.py` | One row (`id=1`) holding `primary_league_id` (from `/lgdata`, `primary=True`). Scopes the `mlb_*` views to *our* MLB when a co-resident top-level league exists (e.g. NPB in PPL — separate `level=1`, non-primary). Empty → no scoping (single-top-league DBs unaffected). See `db.primary_league_predicate`. |

**"MLB" = the primary league.** The `mlb_batting_stats` / `mlb_pitching_stats` /
`mlb_fielding_stats` views filter `league_id IS NULL` **and** (when `league_meta`
has a `primary_league_id`) restrict to players whose CURRENT league is that league, none (NULL / 0, free agents), or one of its affiliates (`affiliate_leagues`; his MLB rows were earned in the primary league whatever club he is on now) — a co-resident
non-primary top-level league (NPB) is also `level=1` with `league_id NULL` top-
level stats and would otherwise contaminate calibration/medians. Query code that
scopes MLB directly (not via the views) uses `db.primary_league_predicate(cfg.primary_league_id)`
(no-op when None). Backward compatible: single-top-league leagues have no primary
set and behave exactly as before.

---

## Key Design Decisions

**Run-space facet hitter model (Session 92)** — Hitter value is built additively in
**runs** rather than the old grade-space share-weighted blend: `bat (wRAA) +
baserunning (UBR-runs) + fielding (ZR-runs) + positional adjustment → WAR
(OOTP-anchored) → 20-80 composite`. Pure math in `evaluation/facet_runs.py`;
per-league params (`run_space` in `tool_weights.json`) derived by
`calibrate._calibrate_run_space` (wOBA scale, br/def curves per position, OOTP-WAR
anchor, runs→composite map, tool→wOBA fit, wOBA weights). Offensive tools regress
against per-player **wOBA** (`evaluation/woba.py`), not total WAR, fixing the
positional confound (power now correctly dominant over gap). MLB hitters blend
observed career wRAA/UBR/ZR per facet by stabilization confidence (bat slow,
baserunning fast, fielding slowest; one row per season, each weighted by recency x PA or IP, §7n), replacing the OPS+ `compute_composite_mlb`
blend so composite and WAR share one run total; prospects blend level-relative
MiLB wRAA/UBR (defense tool-only). `compute_composite_hitter` falls back to the
grade-space blend when `run_space` is absent (backward compatible). Pitchers
unchanged (out of scope v1). Per-facet aging into the projection is deferred.


**Pitcher run spine** — `calibrate` also writes `pitcher_run_space` into `tool_weights.json`: per-league rate fits of K %, BB %, HR % and BABIP on stuff, the movement tool (HRA when the league has the rating), control and PBABIP, the runs-per-9 and WAR-per-9 map, innings volume per role, and saturation anchors per role (p02 / median / p98 of full-time pitcher WAR; the p98 from the full-time seasons of the calibration years, from stats alone; bootstrap ranges, and the bottom anchor stored both as the league's own p02 and shrunk toward the pooled value by sample size). The inputs are MLB pitcher-seasons joined to the end-of-season ratings snapshot of the same season (`data/pitcher_spine_data.py`); the fit is pure (`evaluation/pitcher_runs.py`). A league without a complete season and a matching snapshot (every first refresh holds one snapshot) gets the **pooled spine** (`pooled: true`, a log warning, a `calibrate` warning line): the pooled rate slopes (`PITCHER_POOLED_SLOPES`), rho, beta, delta_sp and saturation anchors, with each role's innings (mean and stamina slope, the pooled prior where the role has under 20 pitchers) and the league's level (rate intercepts, run environment, WAR-map intercept) taken from its current ratings and its latest season of stats (`load_current_pitcher_seasons`); the next calibrate with a season-end snapshot replaces it. Only a league with no season of 60 pitchers has no entry (its pitcher prospects then get no FV). It prices every pitcher since the pitcher evaluation (`.kiro/specs/pitcher-evaluation/`): prospect FV, odds and surplus from the outcome distribution, established pitchers' WAR path, and role re-prices on the depth chart and spring pages.

**One prospect ranking key** — every list that ranks prospects (draft board and `draft_value`, the auto-draft list, Rule 5 lists and target score, prospect lists, team page, farm report, `prospect_query`) orders by `(fv_continuous, peak_war)` descending, defined once in `data.evaluation_store` (`prospect_rank_order` / `prospect_rank_key` / `prospect_rank_score`); the `prospect_fv` view carries `peak_war`. FV counts a bust as replacement, so prospects with no outcome above replacement tie at 35.0, and the unfloored `peak_war` orders them.

**One evaluation context, enforced by tests** — Every league-level input to the evaluation model (calibrated weights, run-space calibration, development rates, $/WAR, minimum salary, perpetual-arb flag, ratings scale, finance settings) loads in one function, `config.evaluation_context.load_evaluation_context(league_dir)`, into one frozen `models.EvaluationContext`. Web handlers cache it per request (`get_eval_ctx()`); CLI scripts load it once at start-up; each batch step loads it on entry because `calibrate` rewrites the weights between steps. No other module opens `model_weights.json`, `tool_weights.json` or `development_rates.json`. `tests/test_architecture.py` scans imports with `ast` and fails the build on a new violation of: evaluation reached only through the facades (`evaluation.service`, `data.evaluation_store`, `config.evaluation_context`), `web/` and `src/statsplusplus/web/` importing `scripts/`, flask imported under `src/` outside `statsplusplus.web`, or a weight file named outside the loader; and no module of `statsplusplus.evaluation` touches the database (`sqlite3`, `.execute`) outside the `EVAL_DB_ALLOWED` list (only the `service.py` facade). `web/` and `scripts/` read the base table and the value path only through `data.evaluation_store` and the views `prospect_fv`, `player_surplus`, `evaluated_player` in their own SQL (rule 6). Today's violations are listed in `tests/architecture_allowlist.py`; a second test pins its length so it only shrinks (Phase R of `.kiro/specs/evaluation-model-finalization/`, target: empty at step R8). Since R8 the rest of the model that pages and production CLIs use (contract projection, outcome odds, point prices, spring slot facets and team projection, ratings-analysis panels, the batch trigger) is reached through functions on `evaluation.service`; the research tier `scripts/research/` is exempt and nothing imports it (rule 7). `config/league_context.py` no longer imports Flask: its request guard checks `sys.modules`.

**Refresh stage durations and what is kept within a run (§7h)** — `refresh.main` logs `stage <name> took <s>s` at INFO for the pull, calibrate, evaluation engine, development rates, `fv_calc` and the validation report. The development rates, the pitcher rows, the hitter rows, the gap cells and both tool splits are measured only when their stored fingerprint or the completed-cycle set changes; an unchanged league logs `development rates current (no new whole cycle): kept` and the rates stage takes about 0.1 s. Within one `fv_calc` run the display pass keeps each tool's sorted progress column, its survival curve and its reach chance per path table (`outcome_detail._SortedCol` in the run cache), so players on the same table do the sort and the scans once. These are speed-ups only: the stored outputs are identical (checked by a full golden diff, first and second run).

**Data directory — `STATSPP_DATA_DIR` override & test isolation** — `statsplusplus.config.league_context.get_data_dir()`
(re-exported from `statsplusplus.config`) is the single source of truth for the root data directory:
when `STATSPP_DATA_DIR` is non-empty after stripping whitespace it returns `Path(raw).expanduser()`,
and otherwise it returns `_project_root() / "data"`. `get_app_config_path()` returns
`get_data_dir() / "app_config.json"` (while `APP_CONFIG_PATH` remains exported for backwards
compatibility). When `STATSPP_DATA_DIR` is set, `get_league_dir(slug)` resolves
`get_data_dir() / slug` directly without falling back to a legacy `<repo>/emlb.db`. Runtime
consumers — `_read_app_config()`, `statsplusplus.updates`, `src/statsplusplus/web/app.py`
(canonical `create_app()` factory: logging, `flask_secret_key`, guarded `init_schema` startup
loop, league switcher discovery; `web/app.py` delegates lazily via PEP 562),
`web/api_routes.py` (`_log_path`, guarded `/api/wipe-league`,
`/api/draft-settings/copy`), and `web/settings_routes.py` — call `get_data_dir()` /
`get_app_config_path()` dynamically. During tests, `tests/conftest.py` (`pytest_configure` /
`pytest_unconfigure`) automatically allocates a temporary `STATSPP_DATA_DIR` if the caller did not
set one, removes only the pytest-owned directory on exit, and leaves `<repo>/data/` untouched.

**Active league — single source of truth per context** — Two league selectors exist by
design, for two different contexts: the **process-global** default (`app_config.json`
`active_league` / `STATSPP_LEAGUE` env, used by CLI and the initial browser load) and the
**per-browser** selection (Flask `session["active_league"]`, set by the nav switch-league
dropdown, so a tab can view a different league without mutating global state). In a web
request the resolved league is stashed once in `g.league_dir`/`g.league_config` by
`before_request` (priority: `session → app_config → default`); web code must read it via
`web_league_context.get_cfg()`/`get_db()`. To enforce that, `get_league_dir()` **raises** when
called with no slug inside a Flask request (no explicit `STATSPP_LEAGUE` override) — silently
re-resolving the global there is the session-vs-global bug that caused the cross-league draft
pool leak (Session 91). Credential helpers keep a global fallback via unguarded
`_global_league_dir()` for onboarding (runs before a league session exists).

**Two-tier ratings storage** — `ratings` table keeps only the latest snapshot (all teams overwritten
via `INSERT OR REPLACE`). `ratings_history` stores monthly in-game snapshots with slim columns
for development tracking. Demographics (height/bats/throws) are backfilled on existing rows via UPDATE.

**`contract_team_id` is unreliable for org membership** — The StatsPlus API retains the original
signing team's ID in `contract_team_id` even after Rule 5 drafts or other transfers. All contract
queries in `team_queries.py` (contracts, payroll summary, upcoming FA, org-overview retention) use
`_CONTRACT_ORG_SQL` + `_contract_org_params()` to filter by the player's current org
(`ORG_ID_SQL`) and never by `contract_team_id`, so traded-in players appear and traded-away
players do not.

**Multi-stint stat aggregation** — `batting_stats` and `pitching_stats` store one row per team per
year (PK includes `team_id`). `player_queries.py` aggregates stints into one combined row per year
for display, preserving per-team breakdown as a `stints` list. Rate stats (ERA, OPS, K%, etc.) are
recomputed from summed counting stats — `_bat_row`/`_pit_row` store raw counts (`_d`, `_t`, `_er`,
`_hra`, `_bf`, etc.) alongside computed rates for this purpose. Percentile queries use `GROUP BY
player_id` with `SUM` to aggregate stints before computing rankings.

**FV calculation** — `calc_fv()` / `calc_fv_with_dist()` / `calc_fv_from_dict()` in `evaluation/fv.py`. Hitters (Session 115, outcome-distribution Phase 4a): FV = the documented FV→WAR ladder (`FV_TO_PEAK_WAR_DEFAULT` + `FV_SUB40_WAR_LADDER`, same at every position) read at the MEAN peak WAR of the outcome distribution (`evaluation/outcome_dist.py`: floor = tool grade, ceiling = true ceiling, share of the gap drawn from the league's measured development paths, the hitters' bat unit on the pitchers' row machinery with the yearly mean floor of the closure chain, `service.hitter_path_tables`; the closure-Beta path is removed, finalization STATUS 3yy), then the weak-platoon −5 penalty (the scouting-accuracy L −5 is removed, finalization §5h: no measured effect on development, §5b). `fv_calc` stores `fv_if_works` (Upside: ladder grade of the P90 peak WAR, floored at `fv_continuous`; the upside risk label is computed from it for display, `presentation.upside_risk`), `bust_pct` and `star_pct` from the same distribution. The stored risk label is retired (finalization §5c): `player_evaluation.risk` stays as a column and is NULL for every new row; displays read Bust %, Upside and the upside label. Pitcher prospects (pitcher evaluation step 4) are graded from their own distribution (`evaluation/pitcher_dist.py`) on the same ladder; the legacy composite-gap path is only the hitters' no-run-space fallback. Both distributions carry the measured talent residual (`OUTCOME_RESIDUAL_SD`, hitters 0.73 WAR / 600 PA, pitchers 0.050 WAR / 9 IP x expected innings, in unbent WAR before the bend, shrunk by the stat-WAR weight; finalization §5k). Prospect surplus (hitters Phase 4b, pitchers step 5) = expectation over the distribution via `data/prospect_valuation.py` (dev / certainty / option multipliers off, FV penalties as a WAR shift; pitcher points priced at their own WAR through `compute_player_value(point_war=...)`); one function for `fv_calc`, the player-page breakdown and `trade_calculator.py`. The pitchers' mapped development rows are cached in `development_rates.json` (`pitcher_rows`, fingerprinted). The hitters' measured rows are stored there too (`hitters.tools` / `hitters.joint`); the league's arm G gap cells too (`gap_revision`: growth and revision by age band x gap tercile, both types, `data/gap_cells.py`); during refresh, `calibrate` runs with `--skip-dev-caches` and `outcome_validation.write_development_rates` updates all development caches in a single pass right before `fv_calc` (standalone `calibrate` runs still call `ensure_development_caches`). Established pitchers (pitcher evaluation step 7) take their tool WAR from the pitcher run spine at their current ratings, with per-tool development for the young ones (`pitcher_runs.war_path`), instead of the composite → WAR table. PAC and the stat risk modifier are removed (pitchers at step 6, hitters in Session 122; they were inert). The pitchers' performance modifier (prior-season MiLB FIP relative to the level and to the spine's expectation from the ratings; `evaluation/pitcher_perf.py`, `data/pitcher_perf_data.py`) is measured per league in `development_rates.json` (rates version 9) but held: no evaluation applies it (pitcher evaluation step 6 review). Gap closure for ages 23+ is capped by the measured `OUTCOME_PRIOR['closure_cap_by_age']`. A prospect's surplus keeps its $0 floor; an established player is owed his guaranteed money, so his surplus can be negative (finalization §6f: `player_value.established_year_values`, options and buyouts from `contracts`; trade scenarios scale a positive surplus only, `surplus.scenario_surplus`).

Pitcher FV path (also the fallback for hitters in a league without run-space calibration). Three-score model inputs from evaluation engine:
- **Composite** (composite_score): current tool value, continuous 20-80 scale
- **Projected** (ceiling_score): age-blended likely outcome
- **True Ceiling** (true_ceiling): pure potential, no age blend — used as FV ceiling input

Core formula (developing prospects, gap > 3):
```
peak = composite + gap × closure
ceil_weight = max(0, min(0.5, (ceiling - 50) / 30))
FV = peak × (1 - ceil_weight) + ceiling × ceil_weight
```
- `closure`: the league's measured effective closure by age 27 for the player type (`development.closure_by_age`; the stall and potential cuts are already in it, so the former bust discount is gone)
- `ceil_weight`: elite ceilings (>50) get partial ceiling credit (up to 50% at ceiling 80)
- Maxed players (gap ≤ 3): `FV = composite` (standard rounding)
- Developing players: floor rounding (must project to 50.0+ for FV 50)
- Ceiling cap: `FV ≤ ceiling - 3`
- Offensive ceiling cap: bat-limited hitters (offensive_ceiling < 45) capped at FV 50
- Accuracy L: -5 FV. Platoon splits: -5 FV. RP ceiling ×0.85, FV cap 55.

Stored risk labels (Low/Medium/High/Extreme) from development confidence (legacy; Phase 5):
- `dev_confidence = closure_rate × age_discount × gap_scale + character_adj`
- Still written to `prospect_fv.risk`, read by no page or tool: every display shows Bust %, Upside and the upside
  label (`presentation.upside_risk`), or "Run a refresh to compute odds" before a league is refreshed on the model (not after a code error in the player page's valuation block, which is logged to `statspp` instead)
- No "+" grades — clean FV tiers (40/45/50/55/60/65/70)

**Tool interaction terms** — Disabled (Session 57). Were `contact × eye`, `power × eye` (hitters) and `stuff × movement` (pitchers). Empirically redundant with the piecewise tool transform — residual correlation with WAR is ~0.01 after the linear model. Product features are collinear with their components (r=0.85-0.93). Code retained but guarded by weight=0 check.

**Pitcher composite extended ratings** — `compute_composite_pitcher()` in `evaluation_engine.py` uses HRA and PBABIP as optional weighted tools when available. Calibration produces weights automatically; leagues without extended ratings degrade gracefully to stuff/movement/control + arsenal.

**League-calibrated model** — `calibrate.py` derives valuation tables from the league's own data:

**StatsPlus API Ctrl bug** — The ratings CSV mislabels all three Ctrl columns. Data positions are correct (overall, vs_R, vs_L) but headers read `Ctrl_R`, `Ctrl_L`, `Ctrl_L` (duplicate). `_fix_ratings_header()` in `client.py` remaps: `Ctrl_R` → `Ctrl`, first `Ctrl_L` → `Ctrl_R`, second `Ctrl_L` stays. Applies to both 113-col and 126-col formats.

**League-calibrated model** — `calibrate.py` derives valuation tables from the league's own data:
- Position-specific `OVR_TO_WAR` regression (9 buckets: C, SS, 2B, 3B, CF, COF, 1B, SP, RP). All positions target mean WAR.
- No FV → WAR tables: hitters and pitchers use the documented `FV_TO_PEAK_WAR_DEFAULT` ladder at every position (hitter tables stopped in Session 115; the `FV_TO_PEAK_WAR_SP` / `_RP` tables, their composite variants and the SP / RP `COMPOSITE_TO_WAR` tables at pitcher evaluation step 8: pitchers price on the run spine). An older `model_weights.json` that still carries them is ignored.
- `ARB_PCT` from actual arb salary outcomes
- `SCARCITY_MULT` from mid-season affiliate-scoped empirical MLB absorption (ages 24–32, `ceiling_score` primary with `norm(pot)` fallback, 3-band interior smoothing, degeneracy guard via `parse_scarcity_table` / `is_valid_scarcity_table`, offseason preservation/healing via `load_evaluation_context`); wired into `compute_player_value` via `weights.scarcity_mult` with fallback to smoothed `SCARCITY_MULT_DEFAULT`, and excluded from positive guaranteed-year blocks (`established_year_values(..., guaranteed_mult=...)`, `#18`)
- Stored in `config/model_weights.json`. `constants.py` loads calibrated values when present, falls back to hardcoded defaults. Runs automatically during refresh (before fv_calc).

**Surplus model** — one engine: `compute_player_value` (W-a), run by the batch through `evaluation.service.evaluate` for every
evaluated player and stored in `player_evaluation` / `player_value_path` (see `evaluation_system_overview.md` and
`valuation_model.md`). `data/player_inputs._fill_history` merges pending `contract_extensions` onto `ContractTerms`
(years, salaries, and option flags) so unified evaluation reflects signed extensions (`#15`). The CLIs `contract_value.py`
and `prospect_value.py` are thin readers of the stored evaluation, with what-ifs through `evaluate(..., Overrides)`.

**Settings safety (`web/settings_routes.py`)** — `save_experimental_development` validates/caps marker inputs
(max 64 chars, plain printable character set; returns HTTP 400 on invalid input without mutating config). Changing
`ratings_scale` acquires the per-league refresh lock (`acquire_refresh_lock` / `release_refresh_lock`) before launching
background `run_batch()` recalculation, returning HTTP 409 if a refresh or recalculation is already in progress (`#16`).

**Money units (§7l)** — the query modules return surplus in dollars; one formatter turns it into the league's unit. `utils/formatting.money_unit(league_minimum)` picks millions (minimum $100K or more) or thousands (below $100K: "$42.5K", whole dollars under $10K); `base.html` sets `window.MONEY_UNIT` and loads `static/money.js` (`spFmtUnit`, `spFmtSigned`, `spFmtDraft`, `spFmtMoney`); templates use the `surplus`, `surplus_n` and `surplus_dash` filters (unit from the `money_unit` context value) and `money` (scale-free, `fmt_money`). The stat-leaders scatter "Surplus" axis is in the league's unit.

**Fan chart and no-development rule (§7l)** — the fan's y-axis spans at least 20 composite points, centred on the data and kept inside 20-80, with a gridline every 10; stored display values outside 20-80 (a weak pitcher's WAR-to-composite line) are drawn at the scale's end. A player with no stored projection whose tools are all at potential (to the 5-point level) reads "No further development projected" on the Development tab and "no development projected" over every rated row (`player_views.no_development_rails`). Learning pitches (`cur <= 25`, `pot > cur`) skipped by pitch simulation show a plain `"new pitch, not projected yet"` hover tooltip without rail segments (`player_views.unprojected_pitch`). Rail hovers: "median outcome" (notch), "middle 50% of outcomes" (brighter segment), "upside, to 1 in 10" (fainter segment).

**Outlook tab (finalization §6z)** — one panel, read from the stored outcome view (`service.outlook_panel`, `evaluation/player_views.py`): the seven FV grade buckets (Bust red, the half-or-more run bright, the rest dim), each with its WAR a season from the ladder, the FV diamond and the Upside tick, scouted potential as one faint end marker with its odds ("Chance his peak lands at or near the grade his scouted potentials add up to"), one summary sentence from the same bucket edges as the bars ("X% solid regular (50) or better · Y% star (60+) · Z% never a regular"), "Middle 50% of outcomes: x-y WAR a season" and one legend line. Only a player with an outcome distribution has the tab (§7l): an established player (no FV) has no Outlook tab and no placeholder; the Valuation tab's per-year WAR table carries his seasons ahead. Below it the **MLB Comps** (`queries.get_prospect_comps`): three named markers on a WAR-a-season scale for 1 in 10 / Median / If he stalls; WAR targets are the stored distribution's WAR there, tool targets today + F x (potential - today) with F that WAR's share of the gap (capped at potential); 70% tool / 30% WAR match among MLB players at the position; a hollow "No close match" marker when no comp is within 1.0 WAR and ~9.5 tool points (20-80, rms); each marker links to the player and shows team, age, comp WAR, the matched outcome WAR and the closest and furthest tools; one line "Players like his 1-in-10 outcome produce about X WAR a season" (`data.comps.find_comps` at the 1-in-10 tools). The FV Outcomes chart, the Career Outcome Probabilities panel (WAR ladder, confidence meter, threshold chips, "Most likely" tag) and the Ceiling Profile line are gone. **Career outcome probabilities (payload)** — still read from the stored outcome view by `service.outcome_display` (`prospect_valuation.stored_outcome_display`): the panel payload the batch computed from the full distribution (hitters and pitchers; `player_outcome_view`, finalization §5m), so Bust % and Star % equal the stored grade's percentages and no page rebuilds a distribution. FV-ladder thresholds; the range line reads "Middle half: x-y WAR" ("Half of his outcomes fall in this range"); Star % shows `--` when no outcome reaches the FV-60 WAR. `service.outcome_chart` / `current_grade_chart` remain as pure helpers while `web/player_queries.py` no longer computes the retired `outcome_chart` payload. Prospect chip tooltips omit `"Most likely grade"` when Bust is the tallest bucket. The legacy three-scenario engine (`career_outcome_probs`) was retired at pitcher evaluation step 8: a player without a stored distribution (an established player, or a league not yet refreshed on the new code) shows no odds.

**$/WAR** — Market rate (§6k). Sum of the current-year salary (`data/market_contracts.py`: the contract's `current_year` index, one later after the regular season) over the market contracts (multi-year major-league deals of players aged 28+ with a first-year salary above a threshold scaled to the league minimum; all major-league contracts above it when fewer than 30) divided by the model's expected full-season year-0 WAR of the same players. `fv_calc` computes it in the evaluation run (market contracts valued first, then every player priced at the rate; `evaluation_run._market_priced`) and writes `dollar_per_war` and `dollar_per_war_note` to `config/league_averages.json`. The refresh writes only a seed (current-year salary over last season's realized WAR); a league with no market contract that has a projection keeps it. Every reader (arbitration scaling, FA cart, recommended contract, trade tools) takes the stored value.

**Arb salary projection** — Every page and tool that prices an arbitration year (the arbitration board, the team page payroll, the roster-availability gate of the next-season projection) calls one reader, `evaluation.service.projected_arb_salary(conn, ctx, pid, arb_year, prior_salary)`; an architecture test (rule 8) stops any other module from computing arbitration. It reads the stored evaluation (peak WAR, bucket) and the stored fit (`arb_fit` table), and floors the result at the prior salary. A league database without a stored fit (an evaluation from before the fit) keeps the composite curve below until its next refresh. Perpetual leagues use `arb_salary_perpetual` on WAR, age and career WAR.
**Usage factor** — `data/usage_factor.py` measures, at calibrate time, the expected usage of an ex-ante regular (zero seasons included) over the priced basis per role (hitters, SP, RP) and writes it as `USAGE_FACTOR` in `model_weights.json`; `compute_player_value` multiplies the realized year WAR of hitters by it (surplus and `player_value_path.war` move; `war_rate`, `peak_war` and FV do not); the hitter arbitration fit, in the batch and in `service.projected_arb_salary`, is priced on `peak_war` times it. Pitchers' u is measured and stored but applied as 1 (`USAGE_APPLIED`).
The composite curve, `arb_model.arb_salary()`:
- Arb 1: exponential base from player quality (`ARB_HITTER_BASE × exp(ARB_HITTER_EXP × composite)`)
- Arb 2-3: prior salary + raise (raise scales with composite)
- Properly escalates year over year (not flat percentage of market value)
- Salary discounted to present value same as market value for surplus calculation
- **Pitchers** in standard-arbitration leagues (pitcher evaluation step 7 review) use the league's contract fit instead (`data/arb_fit.py`): `salary = minimum × smear × exp(a + b × WAR + c × (arb year − 1))` on the projected peak WAR (smear: Duan's retransformation factor, the mean of exp(residual) of the league's contracts on its fit; one per league unless the roles' residual variances differ, step 8 review), one curve for starters and relievers, never below the prior year. The fit is from the league's one-year arbitration contracts of pitchers on their weighted MLB WAR record, shrunk toward the pooled `PITCHER_ARB_PRIOR` by n / (n + 40). Hitters are priced the same way with their own prior (`HITTER_ARB_PRIOR`, `arb_fit.hitter_arb_fit`); perpetual-arbitration leagues keep `arb_salary_perpetual`

**IP storage** — the API returns `ip` as a truncated integer; `outs` is precise. All IP
values in the DB are stored as true decimal innings (`outs / 3`). ERA computed from outs
(`er * 27 / outs`). Display uses `fmt_ip` Jinja filter (33.333 → "33.1").

**SQLite WAL mode, indexes & pragmas** — `db.py` opens connections with `sqlite3.connect(..., timeout=30)` (30s lock timeout), enables WAL journal mode (concurrent reads during writes so the web UI stays browsable during background refreshes), and sets per-connection `PRAGMA temp_store=MEMORY` (keeping `cache_size` at SQLite's `-2000` default and omitting `PRAGMA optimize` on reads). `init_schema()` runs under `open_connection()`, idempotently creates 20 secondary indexes (`SECONDARY_INDEXES`) after all column migrations, and executes `ANALYZE` (`_maybe_analyze`) only when new indexes were added or `sqlite_stat1` is missing/empty on a populated DB.

**League configuration** — all league-specific settings (team IDs, divisions, mappings,
year, pyth exponent, ratings scale) live in `config/league_settings.json` and are accessed via
`league_config.config`. No hardcoded team IDs or league assumptions in scripts or web code.
`ratings_scale` (`"1-100"` or `"20-80"`) controls how `norm()` in `player_utils.py` handles
tool grades and how projection models interpret raw inputs.

**Summary reuse** — Both scaffold scripts support summary reuse from history files:
- `farm_analysis.py` reads `history/prospects.json` — dev signals (FV movement, stagnation, new season)
- `roster_analysis.py` reads `history/roster_notes.json` — Ovr movement ±5 and season-based refresh triggers

**Model epoch** (finalization Phase 5) — `constants.MODEL_EPOCH` is bumped on every model change that moves stored grades. `fv_calc` stamps it on every `player_evaluation` row (`model_epoch`, nullable; NULL = epoch 0, written before the stamp); `evaluation_store.stored_model_epoch(conn)` reads it. The farm report stamps each `history/prospects.json` entry with the stored epoch and compares FV only within one epoch (rules in `evaluation/history.py`, reached through `evaluation.service`); across a boundary it prints "model change (epoch a -> b)" instead of a move. A `roster_notes.json` note written under another epoch gets a rewrite flag. The evaluation engine also stamps the `ratings_history` row whose composite / ceiling / components it rewrites (`ratings_history.model_epoch`, nullable; older rows keep theirs). The player page's development timeline shows every point's Comp / Ceil, the points of an earlier epoch than the newest point's dimmed (§5u): the Overview chart draws each epoch's run of points as its own series (dimmed, dashed, hollow dots for an earlier epoch; never a line across the boundary) with a dashed "Model update" line midway between the runs, the Rating History table dims earlier Comp / Ceil and puts a "Model update" divider at the boundary, and its Comp / Ceil change uses the newest epoch's points only (`player_queries._model_segments`, `_same_model_delta`); tool ratings are one series over every point, and `compute_snapshot_deltas` returns zero composite / ceiling / component deltas, no riser or reduced-ceiling flag and `model_change = (a, b)` across an epoch boundary. Not covered: `dev_speed` (its window reads composite / offensive-grade history across epochs).

**Results against contact (Session 159, `#145`)** — The batted-ball card's first verdict on the gap between what a hitter's contact produced and what it should have produced (a two-way phrase of chance, with a gauge for pitchers too) is replaced by a plain comparison with his contact, for hitters only; a pitcher has no verdict and no gauge. Why: a split-half test on one league's regular season (137,644 batted balls; hitters with at least 100 balls in each half, 329 of them) found that a hitter's expected wOBA on contact in the first half predicts his second-half results better than his first-half results do (r 0.60 against 0.54; difference 0.059, 95% interval 0.008 to 0.114; odd and even games agree), and that the hitters with the largest negative gap closed about 92% of it, where regression to the league mean alone predicts about 46% (0.030 beyond it, interval 0.009 to 0.045). For pitchers the same test showed no consistent effect (the contact a pitcher allows barely repeats from half to half). The gap is also partly skill: it correlates 0.26 with the contact rating. So a hitter's chip reads "Results ahead of contact", "Results behind contact" or "Results in line with contact", on a track from "behind" through "contact quality" to "ahead". This is one league and one season, a rule of thumb, unvalidated elsewhere; the band is one standard error. Exit velocity for a hitter follows his power rating (r 0.94), and launch angle follows rules by result and ball type (a ground out never above 10 degrees, a home run only from 20 to 45): the map describes how the ball was struck, and the result is settled by the game after that. Barrels are the Barrel class of `ball_classes.py` everywhere on the Statcast page; the Advanced tab's barrel rate is a different, model-based figure (the league's top 7% of contact-model bins) and is unchanged.

---

## Standard Workflows

### Full evaluation cycle (new game date)
```bash
python3 -m statsplusplus.data.refresh 2033       # all teams — auto-fetches date, updates state, runs fv_calc
python3 scripts/farm_analysis.py                 # farm scaffold
python3 scripts/roster_analysis.py               # roster scaffold
# Read scaffolds, write/update summaries, assemble reports
```

### Angels-only refresh (faster, active session)
```bash
python3 -m statsplusplus.data.refresh 2033       # Angels only — same auto-state + fv_calc
python3 scripts/farm_analysis.py
python3 scripts/roster_analysis.py
```

### Standings and free agents
```bash
python3 scripts/standings.py                     # from DB
python3 scripts/standings.py --refresh           # fresh from API
python3 scripts/free_agents.py --bucket SP       # upcoming FA starters
python3 scripts/free_agents.py --angels          # Angels expiring contracts
```

### Prospect queries
```bash
python3 scripts/prospect_query.py top --bucket SP --fv-min 50 --age-max 23
python3 scripts/prospect_query.py systems
python3 scripts/prospect_query.py team "Texas"
```

### Contract / trade evaluation
```bash
python3 scripts/contract_value.py "McClanahan"
python3 scripts/prospect_value.py --player 52392
python3 scripts/trade_calculator.py --trade '{"angels_send": [...], "angels_receive": [...]}'
```

---

## Web UI

Local Flask app at `web/`. Dark theme, monospace font, no CSS/JS frameworks.

### Routes

| Route | Template | Description |
|---|---|---|
| `/` | redirect | Redirects to `/team/<my_team_id>` |
| `/dashboard` | redirect | Redirects to `/team/<my_team_id>` |
| `/team/<id>` | `team.html` or `team_minor.html` | MLB team page (roster, depth chart, contracts, farm) or minor league team page (notables, full roster). Detected by player level. |
| `/league` | `league.html` | League overview (vitals KPIs, 2×3 division standings grid with WC badges, scrollable power rankings with score heatmap, hero leader cards with MLB/AL/NL toggle), lazy Prospects tab (`/api/league/prospects`, Top 100 / Top 30 by Team / Top 10 by Position with side panel, Column guide, sortable columns), lazy Positional Rankings tab (`/api/league/rankings` + `_league_rankings.html`, Column guide, `aria-pressed` subtabs), lazy Advanced stats tab (`/api/league/scatter` + `_advanced_season.html` via `AdvSeason.{init,cancel}`, 1D distribution / 2D scatter; stat OR current-rating axes via grouped optgroup; HR/FB% selectable; regression + goodness-oriented r/R², good-zone gradient, position/threshold filters, and a toggleable indicator suite — line/confidence band/outliers/quadrants/mean/good-zone/league-avg; click a point → player page), trade builder tab, lazy Draft tab (`/api/league/draft` + `LeagueDraftHelpers` batched DOM/delegation, deferred `localStorage`, modal `Escape`/focus return, `#140` empty-pool CTA, zero live HTTP on `GET /league`) |
| `/player/<id>/statcast` | `player.html` (`statcast_page`), `_statcast.html` | GET — the Statcast tab (`#145`): the player page's header and tab bar (Statcast the current tab, every other tab a link back with `?tab=<name>`) and under it the batted-ball card with its six-class map, result key and class key, its opposing-hand toggle, and the zone field card (`_zone_field.html`; both hands side by side, drawn from the same reply's `field` block). A hand view never shows the "so far" sentence (the season card `vs all` keeps it under 50 batted balls); it draws what that matchup has, and an empty matchup says so in one line. A player with no batted-ball rows is redirected to `/player/<id>`. |
| `/player/<id>` | `player.html` | Player detail — ratings, stats, percentiles, contract, surplus projection (`routes/player.py` passes `include_pctile_history=False` to skip the 3 eager multi-year history loaders and gates the `Advanced` tab on `has_pctile_history`, computed via a single indexed `EXISTS` check against `latest_ratings` + `mlb_*` / MiLB stats / `mlb_fielding_stats`). Non-`statcast_page` tabs use W3C APG manual-activation `[role="tablist"]` (`data-lt-manual="1"`) via `LeagueTabs.create()` in `web/static/player_tabs.js`, lazily loading `/api/player-percentile-history/<pid>?format=html` into `#tab-advanced` with `.lt-skel`/`.lt-error`+Retry, `aria-pressed` & focus-preserving split switching (`Show Percentiles` persisted across splits/Retry and in-flight split aborts on tab switch), `?tab=` deep links, and `openPlayerTab()`; the Statcast `<a>` sits as the trailing link after the panel tabs on both `/player/<pid>` (strictly outside `[role="tablist"]`, never `role="tab"`) and `statcast_page=True` (link-only with `aria-current="page"`). The tab bar scrolls inside itself when it is wider than the page; the Overview tab has no Statcast panel: the season's Stats panel ends with one Statcast line (`_statcast_line.html`, filled by `statcast_overview.js` from `?brief=1`; only for a player whose newest season has 50 batted balls, and for his main side if he is two-way) with a link to the tab; one read (`batted_ball_profile.page_flags`) tells the page both that the tab is there and that the line is. It carries the "Recent form" panel (`_recent_form.html`, `recent_form.js`, `recent_form.css`) after the stats snapshot, only for a player with stored plate appearances; it reads `/api/player/<pid>/recent-form` and updates in place. Its one sentence compares the recent value with the league average, in five tiers (well above, above, about the league average, below, well below; reversed for a stat where lower is better and for a pitcher), and the line and the verdict are coloured against the league too (red better, blue worse), never against his own season; under 50 plate appearances (batters faced) it says too few to compare, and with no league average the line is grey and says nothing. A failure on the first load shows the panel with Try again. |
| `/settings` | `settings.html` | Team selector (`my_team_id` in `config/state.json`); About & Updates (including `Send Feedback` drawer trigger); league identity, financial, token and structure forms; a collapsed, hidden-by-default "Experimental: league development settings" form (`experimental_development` in `league_settings.json`; regime markers for the learned development rates, never rate multipliers); and an opt-in **Developer Tools** card (`#dev-tools`, hidden unless `dev_mode` is enabled or `/settings?dev=1` is visited / `#footer-version` is clicked 5 times within 3s) |
| `/refresh` | JSON | POST — starts background refresh (`refresh.py`); accepts optional `{"force": true}` JSON to forward `--force`. Returns 409 if already running. |
| `/refresh/status` | JSON | GET — returns `{running, result, up_to_date, message}` for polling (surfaces `"Already up to date"` when skipped). |
| `/api/league/draft` | JSON | GET — returns live `{"draft_pool", "draft_depth", "num_teams"}` serialized under Slice 2c's `_client_lock()` (`cache.game_date_lock`, `nullcontext()` fallback) and **never** cached in `LeagueCache`, backing the lazy `/league` Draft tab. |
| `/api/league/prospects` | JSON | GET — returns `{"top100", "all_prospects", "year"}` cached via `LeagueCache` (`copy_value=True`, graceful uncached fallback) for the lazy `/league` Prospects tab. |
| `/api/league/rankings` | JSON | GET — returns `{"html", "group_count"}` rendered from `_league_rankings.html`, cached as an immutable tuple via `LeagueCache` (with graceful uncached fallback) for the lazy `/league` Rankings tab. |
| `/api/league/scatter` | JSON | GET — returns `queries.get_scatter_data()` cached via `LeagueCache` (`copy_value=True`, graceful uncached fallback) for the lazy `/league` Advanced Scatter tab. |
| `/api/player-search` | JSON | GET — autocomplete player search (`?q=`), up to 15 results. Used by nav search bar and trade tab. |
| `/api/player-card/<pid>` | JSON | GET — side-panel-style player data (tools with grade bars, pitches, defense, stats) for any player. Used by comp inline expand. |
| `/api/player-percentile-history/<pid>` | JSON or HTML | GET — multi-year percentile history (`?split=1\|2\|3`, `?format=json\|html`; 400 on invalid `format` or `split`), cached via `LeagueCache` (`("player_pctile_history", pid, split_id, fmt)`, `copy_value=(fmt == "json")`). JSON default returns MLB split history (404 if missing/no data); `?format=html` renders `_player_advanced.html` (`split=1` all-levels + WAR bars + Career MLB row + fielding; `split=2\|3` MLB-split rows preserving the split switcher even when empty; `.lt-empty` if no history; 404 if unknown player). |
| `/api/league/advanced` | JSON | GET — the Advanced tab's points for one season the stepper offers (`?season=<year>`, default the newest stat season): the existing stats where the stat tables have that year, plus the batted-ball metrics. 404 for a season the stepper does not offer, 400 for a non-number. |
| `/api/player/<pid>/batted-balls` | JSON | GET — the Statcast tab's data for one player (`?season=<year>`, default his newest season in the aggregate; a pitcher's side by role; `?brief=1` stops at the headline and, for a hitter, the words of the results verdict (`results`: `kind` and `word`; no ball is read), for the player page's one Statcast line): headline, the hitter's results gauge (`results`, null for a pitcher), the Statcast map data (`statcast`) and the exact figures; `{"show": false}` when there is nothing to show, `state: "sofar"` under 50 batted balls; a non-number season is a 400. |
| `/api/player/<pid>/recent-form` | JSON | GET — the Recent form panel's data (`?window=25\|50\|100\|200&stat=woba\|xwoba\|k_pct\|bb_pct\|ops`, without a window the player's own default, the longest of the four that gives 30 game days, and wOBA): current, season and league values, a trend with one point per calendar date (the value after that date's last plate appearance, so a doubleheader is one point; at most 140), `windows` (each preset's `n`, whether it is `available`, the game days it gives and, when not, a `reason`), `default_window`, the stats this league offers, each with its group, a one-line description and a card (the value in the chosen window and a small trend of its own, at most 60 points and left out when it is not a line; xwOBA only when its gate passed), and, where the verdict applies, `earlier` and `band` (what it compared with and the steady band, for painting the line by the same rule), and a count with no trend when the player has fewer plate appearances than the window. `{"available": false}` when there is nothing to show; 400 for a window or stat the league cannot offer (any other error is a 500). `axis` (Session 166): one y range for the player and stat, `lo` and `hi` over the 50, 100 and 200 windows he is offered (their drawn lines, the league value and their bands), `plain` the same without the bands and `windows` the windows it was made from, or null when none of them has a line; the same for every window of the stat, so the chart does not rescale. The lines' extents are kept per database file, player, stat, season and series (bounded, 512); the bands are read from the cached fits each time. Measured on a full season: about 11 ms more per request uncached (43 to 54 ms median for hitters, 69 to 81 ms for pitchers), none cached; about 90 bytes more. Also an `expected` block for the chosen stat and window (`data/expected_form.py`): `shown`, `reason` (`not_offered`, `short_window` (judged before `short_series`), `short_series`, `building`, `no_ratings`, `no_fit`, `missing_ratings`, `no_weights`, `no_contact_model`, `no_fip`, or `poor_coverage` when `shown` is false; `reason_text` says it in a sentence), `value`, `low`, `high` in the panel's own units (a rate in percentage points), a plain `note`, `weak` (the ratings explain under 40% of the stat; the band is still shown) and `weak_note`; it never changes `standing`, `band`, `league` or any other field (only the band's part of `axis`), and a fault in the fit costs the block (`no_fit`), not the reply. Read-only. |
| `/api/draft-detail/<pid>` | JSON | GET — compact grid data for draft prospect detail panel (tools, pitches, fielding, positions, character). |
| `/api/draft-picks` | JSON | GET — fetch current draft picks from StatsPlus API. |
| `/api/draft-pool-upload` | JSON | POST — upload CSV of draft-eligible player IDs from OOTP export. |
| `/api/draft-sim` | JSON | POST — run draft simulation (`{pick, rounds, seed}`). Returns projected picks. Uses saved draft settings. |
| `/api/draft-upload-list` | JSON | POST — generate urgency-greedy auto-draft list (`{top}`). Writes file + returns preview. Uses saved draft settings. |
| `/api/draft-settings` | JSON | GET — load current draft settings (round groups, slider values). POST — save settings. |
| `/api/draft-settings/copy` | JSON | POST — copy draft settings from another league to the active league (`{from_league}`). |
| `/api/open-file-location` | JSON | POST — open system file explorer to a file's directory. |
| `/api/org-players/<tid>` | JSON | GET — full org roster (MLB + farm) for trade tab |
| `/api/trade-value` | JSON | POST — single-player trade valuation with retention support |

### Team Page Features

Tabbed layout (Main / Depth Chart / Organization / Hitters / Pitchers / Contracts / Finances / Player Development) with client-side JS tab switching. Page title (`<h1>`) shows full team name. Summary bar persists across all tabs.

- **Summary bar** — game date, MLB surplus, farm surplus, FV 50+ count, payroll, roster composition (SP/RP/Pos counts)
- **Main tab** — division standings (pythagorean W/L, viewed team highlighted, team names linked) and team batting/pitching stats side-by-side with league rank out of the league's N teams (top-5 bright green, bottom-5 red). Record breakdown panel (Overall/Home/Away/vs Division/1-Run/L10/Streak). Recent games panel (last 10 with linked opponents and pitchers with running records; postseason games are included and tagged `PS`, and pitcher records are counted separately for the regular season and the postseason; the record breakdown, L10/streak and standings still use regular-season games only, while the season phase already reads postseason games).
- **Roster tab** — position players and pitchers sorted by WAR (Pos/Role first column), surplus leaders (MLB + farm combined, top 15 by surplus)
- **Contracts tab** — MLB contracts only (`is_major=1`) sorted by salary with surplus/option flags, upcoming free agents (multi-year deals expiring within 2 years, or age 30+ on 1-year deals — excludes pre-arb/arb players with team control)
- **Finances tab** — committed payroll table with 6-year horizon. Per-player salary by year with TO/PO option markers and NTC badges. Arb/pre-arb projections shown in italics with `est` superscript. Pre-arb summary row for min-salary players with no projected future. Total committed row in footer.
- **Organization tab** — cross-level org summary. Position depth table (8 field positions + SP 1-5 + RP top 3: MLB player with color-coded Ovr/WAR/surplus + top prospect with FV/level badge/surplus, deduplicated, OF labeled as LF/CF/RF + league rank pill). Surplus leaders (top 20 combined MLB+Farm with level badges). Retention priorities (positive-surplus players with ≤2yr control; multi-year contracts use contract years, 1-year uses `_estimate_control()`). Committed payroll 4-year bar chart.
- **Player Development tab** — farm top 15 (sorted by FV with surplus), farm depth (by position bucket and level, with total surplus, league average, and league rank), age distribution (MLB and farm FV 40+ with horizontal bars and league average markers)
- All queries parameterized by `team_id` — any team's page viewable via `/team/<id>`

### Player Page Features

MLB players use a three-tab layout (Overview / Stats / Contract). Prospects display all content on a single page without tabs.

- **Ratings panel** — 20-80 grade bars, colour-coded by tier. **Rated rows (§6z8; tools since §6z, pitches since §6z5)**: every rated row with a stored projection (bat tools, the pitcher tools stuff / movement (or HRA) / control, and each pitch) shows today's level as the full-height grade bar and the faint bar to potential's level, and beyond today an inset rail of two segments: his middle half (from the level of the value he reaches 3 in 4 of the time to the level of the value he reaches 1 in 4, brighter) and from there to the 1-in-10 level (fainter), with a white notch on the level of the 1-in-2 value (his middle outcome). Since §7b (variant D) every edge, mark and hover zone sits on a 5-point level (`player_views.rail_geometry`, half-up `g5`, clamped to today..potential; a middle half that collapses to one level L is drawn L-5..L, at today's level there is no band and no mark; a rating of 20 keeps its 2 % bar stub, and today's hover zone covers it). Hitters' bat tools read their own marks (§6z7), pitcher tools their own progress, BABIP and details stored before §6z7 the unit's shared share. No numbers beside the bar. A mouse-following readout (and left/right keys on a focused row, one level per key) reads stored zones (`player_views.rail_hover`), one text per level: the stretch (g-5, g] reads level g, 20 up to today reads today. Tools give the chance of ending at each level (the outcomes that round to it: P(reaches g - 2.5) - P(reaches g + 2.5); today's level takes the rest, potential's level P(reaches pot - 2.5); the percents sum to 100): "Eye 40 today · ends here 11%", "Eye 50 · his middle outcome · ends here 21%", "Eye 70 · ends here 4%", "Eye 75 · scouted potential · ends here 3%". One metric everywhere (§7i, `player_views.pct_text` / `chance_text`): whole percent, "under 1%" when the chance is above 0 but rounds to 0, "essentially never" at exactly 0; no "about 1 in N" anywhere (the same percent form on the fan chart's potential label and the Outlook panel's chance of reaching potential). Pitcher tools would switch to "he gets this far" by the pre-declared rule of §7b if more than 10 % of their rails were uneven in a league; measured 2.5 / 2.5 / 6.6 % (vMLB / PPL / eMLB), so they keep the per-level odds (`player_views.PITCHER_TOOLS_AT_LEAST`). Pitches have values only (no percentages, no odds), one line per level in the tools' frame (§7i): "40 today", "45 · short of his middle outcomes", "50 · his middle outcome", "55 · within his middle outcomes", "60 · beyond his middle outcomes", "65 · 1 in 10 gets this far", "70 · above his 1 in 10", "75 · scouted potential" (a level that is both the 1-in-10 end and potential reads scouted potential). A row whose gap rounds to 0 on the 5-point scale keeps its row and reads "no development projected" over the bar (`player_views.no_development`; tools and pitches with a stored view). Pitches never feed WAR, FV or surplus. No-gap rows, established players and players without a stored view: today's bar and the faint potential bar. Positions and the vs L / R view keep the overlaid current/potential bars. A developing player with no FV (a major leaguer or a veteran with tools left to develop) gets the same rails, fan chart and bell as a prospect; his Outlook tab stays the one established line. Sections: Hitting tools → Running (Speed/Steal) → Positions → Defense. Defense ordered by position type (infielders: Range/Error/Arm/Turn DP; outfielders: Range/Error/Arm; catchers: Blocking/Framing/Arm). Pitchers show GB% as raw percentage.
- **L/R split toggles** — on Ratings, Percentile Rankings, and Overview stats snapshot. On Ratings the per-hand view shows today's per-hand rating as the solid bar with the faint extension to the overall scouted potential, no rails and no readout odds (projections cover overall ratings only); toggling back restores the rails. Split percentile expected values use split-specific ratings (e.g. `cntct_l` for vs-L).
- **Stats tab split selector** — 3-button selector (Overall / vs L / vs R) on batting and pitching stats tables. Each view shows full year-by-year history for that split (2020-2033).
- **Stats snapshot** — compact current-year stats on Overview tab between scouting report and percentiles. Pitchers show pitching stats, hitters show batting stats. L/R toggle for current year.
- **Percentile rankings** — Baseball Savant style with fill bars, dots, blue-to-red gradient. Performance tags for rating-to-stat divergence (Hot/Cold/Lucky/Unlucky). Scaled threshold (25 at midrange, 15 at extremes). Unqualified players shown in grey with "(small sample)" label. Hitter BABIP expected uses regression model (cntct + speed, R²=0.23) plus historical residual adjustment from 2+ prior qualifying seasons. Pitcher BABIP expected uses pbabip regression model (BABIP = 0.439 - 0.0028 × pbabip). Pitcher qualification: SP 0.7 IP/team game, RP 0.35 IP/team game (RP detected by GS/G < 0.25). A pitcher's MLB panel also carries batted-ball rows (`data/pitcher_contact_rank.py`, display only): exit velocity, hard-hit % (the league's top quarter) and the Barrel class (the Statcast tab's, from `ball_classes`, not the Advanced tab's model-based top 7%) allowed, xwOBA on contact allowed, and K-BB%, each ranked against pitchers of the same listed role (11 starters, 12 and 13 relievers) with at least 50 batted balls allowed in that season's `batted_ball_season` (one grouped read, plus one pass over the season's balls for the barrels, both kept 60 seconds). The panel's existing rows are not split by role. The role is the current listed one for every season, the rows are not computed for the percentile history tables, and the pool is kept 60 seconds per process without being cleared by a refresh. Barrels and xwOBA are hidden for a season whose contact-model gate failed.
- **Fielding percentiles** — per-position FPCT/ZR (all), +Arm (OF), +Framing (C). ZR expected from rating composites (IF: IFR/IFE, OF: OFR, C: IFR/CArm/CBlk). Framing expected from CFrm/CBlk. Qualifier: 1.0 IP per team game.
- **Fielding stats** — Year/Pos/G/IP/TC/A/E/DP/FPCT/ZR/Arm table.
- **Contract panel** — year-by-year salary with NTC badge on header, TO/PO badges on final year row.
- **Surplus projection** — year-by-year breakdown (MLB: WAR/market/salary/surplus; prospects: control years/ETA/dev discount). Pessimistic/optimistic range.
- **Stats tables** — Batting: Year/G/PA → slash/ISO → BB%/SO%/BABIP → HR/RBI/SB-CS → OPS+/WAR. Pitching: Year/G/GS/IP → ERA/ERA+/FIP/SIERA → K%/BB%/K-BB%/GB%/BABIP → W/L/SV/HLD → WAR.
- **Header** — Compact identity bar: Team/Level, Name, Position, Age, Ht/B-T, Comp (color-coded), Ovr/Pot, FV (prospects), Surplus, PAP (MLB; payroll-adjusted performance, scale $25M, or proportional to $/WAR in a thousands-unit league), Performance indicator.
- **Player Evaluation panel** — the positional bell of MLB players at his position (§6z, `service.peer_bell`; pool: MLB players at the bucket who played this season, `player_queries._mlb_context`): Now as a dot on the curve, his peak middle half as a shaded slice, 1 in 10 as a thin mark, scouted potential as a faint ring (all from the stored `detail.peak_comp`); when the 1-in-10 mark is at or above potential (hitters and pitchers alike, §7i) only one mark is drawn, at the 1 in 10, hover "Peak, 1 in 10 · above his scouted potential: better than N% of ...", and a pitcher's potential is no longer lifted to the 1 in 10, labels are peer shares with a hover meaning ("Peak, 1 in 10: better than 94% of MLB COFs"), quartile shading of the field; labels sit on two rows (`player_views._place`): marks at the same rounded share share one label whose hover names them all, same-row labels never overlap and other-row labels are staggered; established players show Now only. **Pitchers** have no WAR-to-composite chain, so each mark's peer share is counted in WAR (share of the pool's stored `peak_war` below his stored outcome WAR at Now, the middle-half edges, 1 in 10 and potential; `_mlb_context` returns the pool's `war_vals`) and the mark is drawn at the pool's composite of that same share (`player_views.pool_quantile`). Component bars show today's values only (Offense/Baserunning/Defense or Pitching/Durability); a listed first baseman, whose stored `defensive_value` is NULL (no 1B `DEFENSIVE_WEIGHTS`), gets a display Defense grade at his evaluation bucket, at 1B / DH the game's 1B positional rating (`service.display_defensive_value`; display only, the value model reads the stored value). "vs. Game Rating" shows Comp vs OVR only. Development tracking deltas. A link line "What he could become → Outlook" (established: "Seasons ahead → Outlook").
- **Development tab** — opens with the **fan chart** (§6z, `service.fan_chart`): composite history (earlier-model points dimmed), then nested bands by age to his peak age from the stored `detail.years` (middle half darker, out to 1 in 10 either side lighter), the full-closure path as a thin dashed line ending at scouted potential with its odds, the MLB average at his position as a faint line, direct labels at the right edge, every age on the x axis and a 50 tick. Established players: history plus the aging line from the stored value path. The Development Pace panel, the Development Charts and the Rating History table follow.

### Key Files

| File | Purpose |
|---|---|
| `src/statsplusplus/web/app.py` | Canonical Flask application factory (`create_app()`, `spp-web` `main()`): registers all 7 blueprints (`pages`, `team`, `league`, `player`, `settings`, `api`, `feedback`), middleware, `pres` global, template filters, context processor, and JSON/HTML 500 error handler |
| `src/statsplusplus/web/cache.py` | Per-app thread-safe bounded-LRU `LeagueCache` on `app.extensions["league_cache"]` (WAL/config-mtime with 0-byte `league.db-wal` normalized to `(-1, -1)` + league-dir + env-aware signatures, deep-copy mutator safety, TTL bucket, `game_date_lock`, `get_league_cache`); explicitly invalidated on `web/{api,settings,feedback}_routes.py` writes and background refresh/recalc `finally` blocks, and backs `/api/game-date` 60s/15s TTL caching serialized under `game_date_lock` |
| `src/statsplusplus/web/routes/{pages,team,league,player}.py` | Core page blueprints (`/`, `/dashboard`, `/offseason`, `/changelog`, `/team/<id>`, `/team/<id>/minors`, `/league`, `/player/<id>`) |
| `web/app.py` | Thin backward-compatible launcher shim (`sys.path` self-bootstrap + PEP 562 lazy `app` delegating to `statsplusplus.web.app.create_app`) |
| `web/feedback_routes.py` | In-app feedback & Developer Mode API blueprint (`/api/feedback/*`, `/api/dev-mode`) |
| `web/templates/_dev_feedback.html`, `web/static/dev_feedback.{css,js}` | Modular slide-over feedback drawer, opt-in Dev Mode floating pill (`Alt+Shift+F`), client error ring buffer, and 5-click `#footer-version` unlock |
| `web/templates/base.html`, `web/static/nav_progress.{css,js}` | Global navigation feedback shell (`#np-bar` `aria-hidden="true"`, `#np-live-status` polite status, `#np-bootstrap` JSON island) and guarded `cache: "no-store"` intent prefetch (`X-SPP-Prefetch: 1`, per-league 30s TTL dedup, `/switch-league/*` cache clear, `saveData` & reduced-motion support) |
| `web/queries.py` | State helpers, league queries (prospects, leaders, player search, draft pool), re-exports from extracted modules |
| `web/batted_ball_queries.py` | The Advanced tab's batted-ball metrics and season choice (`#145`): `seasons(conn)` (the seasons in `batted_ball_league_season`, newest first), `valid_seasons` (those plus the newest stat season when the aggregate lags it: what the stepper and `/api/league/advanced` accept), `add_batted_ball(...)` merges one season's metrics into `get_scatter_data`'s payload from `season_totals_by_player` (a season whose gate failed has no xwOBA, barrel or gap; a season without aggregate rows has none of them and says so), adds directions, one-decimal tick counts, plain descriptions and the season's league lines (none for hard-hit, which is 25% by construction). Without aggregates it adds nothing. |
| `web/team_queries.py` | Team-level queries — standings, roster, farm, contracts, surplus, age distribution, farm depth, depth chart, draft org depth |
| `web/player_queries.py` | Player detail query — ratings, stats, splits, contract, surplus, personality, scouting summary |
| `web/trade_queries.py` | Trade tab queries — org roster (MLB + farm), trade valuation adapter |
| `web/percentiles.py` | Percentile rankings — hitter + pitcher, with expected range markers and performance tags |
| `web/promotion_readiness.py` | Promotion readiness and demotion risk assessment — league-calibrated badges (Ready/Knocking/Overmatched/Struggling) for minor league and MLB players |
| `web/templates/team.html` | Team page — standings, stats, roster, contracts, farm |
| `web/templates/_prospect_macros.html` | Shared prospect-display macros (finalization §5m: `chip` renders chip C, the range chip, from the row's stored `chip`, a segment with `zero` set drawn dim (an empty segment, or a Bust share below 0.5 %, §5r); `grade5` uses `presentation.grade5`, FV's rounding): `risk_tag` ("Upside 60 High · 18% bust": Upside and its upside risk label; "Run a refresh to compute odds" when `bust_pct` is NULL, never the stored risk), `if_works`, `bust_color`, `grade5`; imported by every prospect list |
| `web/templates/player.html`, `web/templates/_player_advanced.html`, `web/static/player_tabs.js` | Player detail template (`grade`, `pctile_grid`, `toggleSplits()`, lazy `#tab-advanced` shell + W3C APG tab bar via `player_tabs.js` & `LeagueTabs.create()`) and Advanced-tab partial with zero `<script>`/`<style>` blocks (`_player_advanced.html` — all-levels / `split=2\|3` MLB-split percentile history with `fmt_ip` pitcher IP, WAR bars, Career MLB row, split buttons preserved on empty non-default splits, fielding history, `.lt-empty` state) |
| `web/templates/league.html` | League page — vitals KPIs, `#league-bootstrap` JSON island, `.lt-tablist` manual-activation APG tabs (`LeagueTabs`, URL hash sync, `#lt-live-status`), standings, power rankings, lazy Prospects tab (`/api/league/prospects`, retry-safe dropdowns, Column guide, `initSort`), standings tab (expanded + H2H matrix), lazy Rankings tab (`/api/league/rankings` + `_league_rankings.html`, `aria-pressed` subtabs, `initSort`), lazy Advanced tab (`/api/league/scatter`, permanent `.panel` frame, `AdvSeason.{init,cancel}` stepper mount, empty-side guards, WCAG 2.5.3 labels, keyboard `aria-pressed` side toggle, beeswarm ↔ 2D scatter SVG), Waivers tab (skeleton, HTML-escaped sortable table, Retry), Trade tab (`_trade_package.html`, per-side `AbortController` + `resp.ok` + skeleton/Retry), Draft tab (board, detail/picks sidebar, settings modal) |
| `web/static/style.css` | Dark theme, grade bar tiers, percentile styling, rank coloring, draft bar chart styles |
| `web/templates/_league_tab_states.html`, `web/templates/_league_rankings.html`, `web/static/league_tabs.{css,js}`, `web/static/league_advanced.js`, `web/static/league_prospects.js`, `web/static/league_draft_helpers.js`, `web/static/league_draft.js` | Shared `/league` lazy-tab macros, lazy Positional Rankings partial (`_league_rankings.html`, `LeagueCache`-backed `/api/league/rankings`, Column guide), strictly `.lt-*`-scoped `:root`-token styles (`.lt-pos-*`, `.lt-prospect-*`, `.lt-adv-*`, `.lt-panel .adv-*`), `window.LeagueTabs` APG tab controller (global helpers `mountRankings`, AA `applyOvrColors`, `getBootstrap`; isolated per-instance `LeagueTabs.create(opts)` factory with `tablist`, `fallbackTab`, `leagueSlug`, `liveRegionId`, `syncHash` options and `data-lt-manual` auto-init guard), extracted Advanced Scatter (`league_advanced.js`, `window.AdvChart`), Prospects/Side Panel (`league_prospects.js`, `spFmtDraft`, `window.{renderPanel,chipHTML,upside5,fvBadge,lvlBadge}`), and Draft board/simulator/settings (`league_draft.js`, loaded after `league_prospects.js`) controllers, plus `window.LeagueDraftHelpers` batched Draft DOM/delegation/toolbar module (`renderDraftRowsBatched`, `bindDraftTbodyDelegation`, `renderDraftToolbarAndNeeds`) |
| `web/static/sort.js` | Client-side table sorting (numeric, string, positional spectrum) with `<td colspan>` / empty-row guard, `data-csv-text` CSV export opt-in, and smart rank renumbering |

---

## Reference Docs

| Doc | Purpose |
|---|---|
| `docs/farm_analysis_guide.md` | FV methodology, bucketing rules, report format, checklist |
| `docs/roster_analysis_guide.md` | Roster analysis process, player card format, checklist |
| `docs/trade_analysis_guide.md` | Trade evaluation process, surplus model, calibration log |
| `docs/trade_target_workflow.md` | Trade target search workflow (6-step process) |
| `docs/org_overview_guide.md` | Org overview report template |
| `docs/prospect_query_guide.md` | prospect_query.py usage and examples |
| `docs/client_reference.md` | StatsPlus API client reference |
| `docs/ootp/ratings_and_attributes.md` | OOTP ratings system reference |
| `docs/ootp/financial_model.md` | OOTP financial mechanics |
| `docs/ootp/aging_and_development.md` | Aging curves and development factors |
| `RULES.md` | Data pull/storage rules, refresh workflow |
| `STRUCTURE.md` | Directory layout and file conventions |
| `PURPOSE.md` | Goals and affiliates |
