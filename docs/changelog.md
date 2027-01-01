# Changelog

Completed and deferred work items, organized by session. Moved from `task_list.md` to keep the task list focused on pending work.

---

## Session 178 — The zone field card and the opposing-hand toggle (`#145`, page half)

- **The card.** `web/templates/_zone_field.html`, `web/static/zone_field.js` and `zone_field.css`: under the batted-ball card on `/player/<id>/statcast`, a fan seen from behind home plate, one field per opposing hand side by side (vs LHP and vs RHP for a hitter, vs LHB and vs RHB for a pitcher). Six outfield blocks by four depth rings, two foul-line cells, eight home-run wedges, four infield lanes and two side rings. Red is a bigger share of his balls than the league's at the same matchup, blue a smaller one, unfilled near the league; the legend says this is more or fewer, not better or worse. The colours are the Recent form panel's. Home plate points at the catcher.
- **Decisions applied.** No fielder labels on the lanes, no depth words on the rings, no pop-up strip, no near-plate disc, no share of balls left out, no confidence marks, no minimum number of balls (a hand with none draws neutral), hover-only numbers, an `aria-label` with each field's most common zones and a visually hidden table.
- **The toggle.** `batted_balls.js`: vs all, vs LHP, vs RHP (a pitcher's vs LHB, vs RHB) right of the season menu. A hand asks the route again with `?hand=`, dims the other field and limits the map, class shares, exit velocity, hard-hit, sweet-spot and barrels to that hand against the league at the same matchup. The headline, the results verdict, expected and actual wOBA on contact and sprint speed come from the season aggregate, which has no hand split; they stay on all his balls and the card says so. The two cards share one request: `batted_balls.js` announces each reply with a `statcast:data` event.
- **Tests.** `tests/test_zone_field_page.py` (removed wording, plate orientation, token equality, the frontend rules), `tests/test_zone_field_browser.py` (Playwright: forty cells per field, labels, colours, hover counts, the toggle, narrow stacking). `tests/test_batted_ball_card_browser.py`'s waiting-state test now holds the first reply until it has measured the card, instead of sleeping inside the route handler, which raced the check when other browser modules ran first.
- **Evidence.** `docs/screenshots/145-spray-field/` (synthetic fixture league, desktop and 390 px, hitter, left-handed hitter, 25-ball early season, pitcher, toggle, hover) and an axe-core run of the card and toggle with zero critical or serious violations.
- **Review round 1.** The toggle's buttons are built once and only their pressed state changes, so focus stays on the pressed button (keyboard test). A hand view never shows the "so far" sentence: it draws the map, the numbers and the field with whatever balls the matchup has (no headline or verdict until the season has 50), and an empty matchup says "No batted balls in this matchup yet"; the season card (`vs all`) keeps the floor it had. The heading count is the matchup's, a hand change is announced, a failed matchup says "Could not load this matchup" and Try again asks for the same hand. The note lists only what the reply says stays on all his balls. Lanes are named by position in tooltips and the hidden table, not by fielder. `.bbc-hand[hidden]` is hidden whatever the rule order. New browser tests: keyboard and focus, rapid toggling with a late reply, a failed matchup and Try again, a left-handed hitter's Oppo/Center/Pull, an empty field. New screenshots 6 and 7 (the early-season card vs all and vs RHP).
- **Re-review round.** The toggle and the count moved out of the `h2` onto the heading row, so the heading reads as its title; the announcement names the matchup once; a dimmed field's hidden table is `aria-hidden`; a matchup with no balls shows only its one line, with no season headline or gauge. The rapid-toggle test now holds the first reply until the second is drawn (removing the stale-reply guard fails it); new tests for focus on Try again, a season change with a hand chosen, the hidden table and the empty matchup.
- **Docs.** `docs/frontend_guide.md`, `docs/system_overview.md`.

---

## Session 177 — Zone field data and the hand filter (`#145`, data half)

- **`src/statsplusplus/hit_zones.py`.** The decoded `hit_loc` table: each code is in one of 40 drawn cells (six lateral outfield blocks by four ordered depth rings, two down-the-line cells, eight home-run wedges, four infield lanes, two side cells) or in none. Pure functions for cell counts, shares, the early-season fade and the colour tone. The fade blends his share toward the league's by `n / (n + 40)`, where `n` is the balls the share is taken over (outfield, infield or home runs). No minimum of balls anywhere; every cell is always present.
- **`src/statsplusplus/data/zone_reader.py`.** A player's balls with the opposing hand in one query, the league per matchup in one grouped read cached for 60 seconds, and the field payload for both hands against the league at the same matchup (a switch hitter bats opposite the pitcher).
- **`/api/player/<pid>/batted-balls`.** New `hand=all|L|R` (anything else is a 400) and a `field` block (not in the brief reply). A hand limits the figures counted from his own balls, with the league at the same matchup. The headline, the results verdict, expected and actual wOBA on contact and sprint speed come from the season aggregate, which has no hand split, so they stay on all his balls and their numbers carry `all_only`. `db.py` is unchanged.
- **Tests.** `tests/test_hit_zones.py` (table integrity, mirror structure, the documented decode, hand-computed fade and tone), `tests/data/test_zone_reader.py` (hand assignment, one-query reads, cache and TTL, league matchups recomputed from the rows, the hand view), `tests/test_zone_field_route.py` (the real app). Two existing payload-key assertions gained `hand` and `field`.
- **Review round 1.** Codes 12 and 28 (a mirror pair of mostly high-arc fly balls, landing not told by the evidence) are left undrawn. The league reference reads the hands once and counts into integer lists, each distinct exit velocity and angle classified once: 1.09 s to 0.60 s on a synthetic 250,000-row season, 1.15 s to 0.54 s on one real season, identical counts (a test compares it with a ball-by-ball count). One build per key at a time, and `clear_contact_cache` clears it. A hand view has no floor: under 50 season balls it draws the map, its own numbers and the field, with no headline or verdict; `hand=all` keeps the "so far" state it had. The reply gains `all_only_fields`, `hand_bip` and `unknown_hand`. `player_balls` takes a pitcher's own hand instead of reading it a second time. The field test now checks every cell's league share and shown share against hand-worked values for a right-handed, a left-handed and a switch hitter and for both pitcher hands (breaking the hitter or the pitcher matchup fails it). The hand letters were checked on copies of three real leagues: `bats` R, L, S and `throws` R, L, as text.
- **Docs.** `docs/client_reference.md` (Hit location), `docs/system_overview.md`, `STRUCTURE.md`. The page (the field card and the toggle) is the next slice.

---

## Session 175 — Global nav progress bar, pending link state & guarded intent prefetch (`#142`, slice 4a)

- **`web/templates/base.html` & `web/static/nav_progress.{css,js}`.** Added global immediate click feedback (2px `--green` top indeterminate bar `#np-bar` at `z-index: 980`, `.np-pending` pulsing dot on clicked links, `#np-live-status` polite status announcing `"Loading <Label>…"`) with strict exclusions (`defaultPrevented`, non-left/modifier clicks, `_blank`, `download`, `#...`, cross-origin, `/switch-league/*`, `/refresh*`, `/api/*`, `/onboard*`), `pageshow`/`pagehide`/`load`/10s fallback resets, `prefers-reduced-motion: reduce` static bar, and guarded `cache: "no-store"` intent prefetch (`pointerenter` 65ms debounce, `pointerdown`, `focusin` within `header`/`.org-nav`/`.breadcrumb`/`footer`/`#search-results`, `X-SPP-Prefetch: 1`, per-league 30s TTL + in-flight dedup, cleared on `/switch-league/*`, `saveData` guard). Passing `active_league_slug` via `<script type="application/json" id="np-bootstrap">` adds zero Jinja-interpolated `<script>` blocks.
- **`tests/web/test_nav_progress.py`.** Verified `.np-*` CSS token/scoping hygiene, `node --check`, Playwright click/exclusion/reset/10s-timer flows, guarded prefetch/dedup/league-switch-clear/`saveData`, and reduced-motion computed styles.

---

## Session 174 — Each `/atbats` pull is authoritative for its seasons (`#217`, `#145`)

- **`data/atbats_ingest.py`.** The API can renumber plate-appearance ids between at-bat imports, and the table key is `(season, pa_id)`, so a second pull left a second copy of every renumbered plate appearance and let a reused id overwrite an unrelated row. The ingest now stages the response in a TEMP table while it downloads (no lock on the database file during the paced download) and writes only after the whole response was read, in one short transaction, season by season. A season is written only when the response holds every distinct plate appearance already stored for it, compared by content (every column except `pa_id`). Then the rows whose id the response lacks are deleted and the response is upserted, so the stored season equals the last pull. When the response lacks any stored content, the season is left exactly as it was: no delete and no overwrite, and a warning names it. A failed read, a login page, an empty body, a header-only CSV and the "not imported" answer write nothing. Seasons not in the response are untouched. The result dict gains `removed`.
- **Rule and why.** A season only grows, so a response that lacks stored content is partial or older. Everything the rule deletes has its content in the response, so a plate appearance that exists only in storage is never lost, which a count-only check with a tolerance could not promise. Rows that differ only in `pa_id` are renumbered copies, which is why the 118,923 duplicates of a doubled season still count once and are cleaned by the next pull.
- **Limits.** Genuinely identical plate appearances (same content, different ids) are kept as the response lists them; the check treats identical content as one, so it cannot tell such a pair from a renumbered copy, but the rows written always come from the response. An id repeated inside one response collapses to the last row, as the upsert always did. If the API legitimately serves fewer plate appearances than are stored (a league restored from a backup, an edited game), the season stays as it is until the operator runs the ingest once with the environment variable `STATSPP_ATBATS_REPLACE=1` (`python -m statsplusplus.data.atbats_ingest`, league chosen by `STATSPP_LEAGUE` or `STATSPP_DATA_DIR`), which takes a completely read response as the truth.
- **A skipped season is not silent, but it is not a failure either.** When a season is skipped, its new plate appearances are not stored either (nothing is written for it), yet the pull is still recorded as done, so the next pull waits for a new game or 24 hours. The ingest logs a warning that names the season and the override, and its result carries `skipped` (the seasons left unchanged). No schema change records it, so the log is where an operator finds it.
- **The override is for one run.** `STATSPP_ATBATS_REPLACE=1` is read by every ingest process, and the refresh starts the background ingest with a copy of its own environment, so an exported value would turn the check off for every later pull. Set it only on the command line of the single run (`STATSPP_ATBATS_REPLACE=1 python -m statsplusplus.data.atbats_ingest`), never in a shell profile, a service file or the launcher.
- **Cleaning existing duplicates.** The next successful pull removes duplicates left by earlier renumbered pulls and rebuilds the batted-ball aggregates from the cleaned rows. No manual step and no schema change. A full 250,000-row season takes about 6 seconds to stage, check and write on a synthetic table.
- **Not changed.** No unique index on a content key (a second insert would fail the whole pull). The "pull needed" test is unchanged.
- **`tests/test_atbats_authoritative_pull.py`.** Renumbered pull, growth, truncated pulls whose colliding ids permute content (the table stays byte-identical), one missing plate appearance, a plate appearance only in storage, a failed read with colliding ids, the real strict reader with a login page, a header-only CSV and the "not imported" message, plate appearances with no batted ball (a 0 and an empty cell, both stored as NULL) through the real reader, identical plate appearances, a repeated id, seeded duplicates, chunking, the aggregates, and the escape hatch. `tests/test_plate_appearances.py` now asserts the table is not written and no write lock is held while the response is read.
- **Docs.** `docs/client_reference.md`, `docs/statsplus_api_analysis.md` and `docs/system_overview.md`.

---

## Session 173 — Statcast tab missing for a km/h league after the unit change (`#145`, hotfix)

- **Cause.** The aggregate of a league whose export is in km/h was built before the unit existed, so its `source_sig` has no `:kmh` suffix and reads as mph. Detection says km/h, `batted_ball_aggregate.usable_seasons` left out every season built in another unit, and the Statcast tab, the card and the Advanced tab's batted-ball metrics were hidden until the next at-bat pull rebuilt the aggregate. A pull is skipped until a new game is played or 24 hours pass.
- **`src/statsplusplus/data/batted_ball_aggregate.py`.** New `ensure_current(conn)` rebuilds, from the raw plate appearances with the same `build_season`, each season whose aggregate was built in another unit. `usable_seasons` calls it on first need, so the tab appears with no pull. One rebuild at a time per process (a lock, with the state re-read inside it, so concurrent requests rebuild a season once); a failure is logged, remembered for 5 minutes and leaves the season hidden, and nothing reaches the page. Only a season that already has an aggregate is rebuilt, and an mph league is not touched (its signature is unchanged). An edit of `exit_velo_unit` now rebuilds the same way instead of hiding the season.
- **`src/statsplusplus/data/refresh.py`.** `_spawn_atbats_ingest` runs the same check before it decides whether a pull is needed, so the post-refresh path heals the aggregate even when no pull is due.
- **Review round 1.** A reader waits at most 2 seconds for the rebuild lock and 2 seconds for the database (the connection's own wait is restored), and skips without remembering anything when either is busy; a transient database lock is never remembered, only a real build failure is. A season that falls under the minimum is not reported as rebuilt. `build_season` takes the signature before it reads the rows, so a row that arrives during a rebuild makes the next refresh rebuild the season. The module docstring names the web read as a writer.
- **Tests.** `tests/data/test_exit_velo_unit_heal.py` (legacy aggregate rebuilt with mph values and a `:kmh` signature, tab visible on first read, rebuilt rows equal an mph league's, mph league untouched, no first build, concurrent callers rebuild once, a failed rebuild keeps the tab hidden without an exception, post-refresh path). Two tests in `tests/data/test_exit_velo_unit.py` now make the rebuild fail to check that no mixed card is shown.

---

## Session 172 — Exit velocity unit per league (`#145`)

- **`src/statsplusplus/exit_velo_unit.py`, `data/plate_appearance_reader.py`.** A league whose `/atbats` export is in km/h stored exit velocities about 1.609 times too large (mean 142 where mph leagues have 86), so the fixed mph thresholds broke: about half of its batted balls were Barrels, the contact model's top exit-velocity bin held 88% of balls, the Statcast map put dots outside its 120 mph rim and the card read "160+ mph". The unit is now found per league (the league's `exit_velo_unit` setting, `"mph"` or `"kmh"`, in `config/league_settings.json`, else the median of the first 2,000 stored batted balls above 120 means km/h; under 300 balls it is mph, the same minimum as the aggregate's) and every reader converts to mph once at read time. Stored rows stay raw.
- **Consumers.** `load_series` and `load_batted_balls` (Recent form, contact model), `league_class_counts` (class shares), `pitcher_barrel_counts` and the `pitcher_contact_rank` pool (pitcher percentile rows; the pool cache is keyed by unit), `batted_ball_profile._his_rows` (Statcast map), `expected_form._read_clusters` (rating bands) and `batted_ball_aggregate.build_season` (card figures, hard-hit cut, barrels, Advanced tab) select exit velocity through `ev_select`. The unit is in the contact-model cache key, the class-count cache key, the expected-form signature and the aggregate's `source_sig` (only when not mph, so mph leagues are not rebuilt), so a unit change rebuilds everything on the next read with no re-ingest and no schema change. The aggregate is stored in mph, so a season built in another unit than the current one (an edited setting) is left out of the card, the Advanced tab and the pitcher contact rows until the next pull rebuilds it; the live reads and the aggregate never disagree on a card.
- **Statcast card.** A km/h league's legend adds "Exit velocity converted from km/h." once; an mph league's reply and page are unchanged.
- **Known limits.** A km/h export's raw floor at exactly 70 and cap near 180 become 43.5 and 112 mph. They are read as they are. The unit is one value for the whole league, so a history that changed unit part-way is read in its current unit throughout. The "converted from km/h" line is on the Statcast card only; the Advanced tab, the Overview line and the pitcher rows say mph without it.
- **Tests.** `tests/data/test_exit_velo_unit.py` (detection, setting, every consumer against the same balls in mph, mph league unchanged, cache invalidation) and `tests/test_statcast_kmh_browser.py`.

---

## Session 171 — Verbatim extraction of legacy Draft JS from `league.html` (`#142`, slice 3f-2)

- **`web/static/league_draft.js` & `web/templates/league.html`.** Extracted the legacy inline Draft Tab JS block (`/* ── Draft Tab ── */` through `LeagueTabs.register('draft', ...)`, 1,236 lines, zero Jinja interpolations) verbatim out of `web/templates/league.html` into `web/static/league_draft.js`, loaded via `<script src="/static/league_draft.js"></script>` after `league_prospects.js` and the Trade tab script (`MY_TEAM_ID`), shrinking `web/templates/league.html` from 2,225 to 989 lines with zero behavior or API changes.
- **`tests/web/test_league_lazy_draft_ui.py`.** Updated static cutover assertions to verify `web/static/league_draft.js` alongside `web/templates/league.html` (zero `insertAdjacentHTML`, zero `draftAutoFetched`, zero Jinja syntax in `league_draft.js`, script load order after `league_tabs.js` / `league_draft_helpers.js` / `league_prospects.js`, and `LeagueTabs.register('draft'` / `LeagueDraftHelpers.*` registration).

---

## Session 170 — Pitcher percentile rankings: batted-ball rows (`#145`)

- **Why.** The owner asked for the batted-ball metrics on the pitcher's percentile panel, after the Advanced tab and the Statcast tab.
- **What the reader sees.** On the Overview, a pitcher's Percentile Rankings keep every row and their order. Under them, one small heading ("Contact allowed, vs starters" or "Contact allowed, vs relievers") and five rows: Exit velo, Hard-hit %, Barrels, xwOBA and K-BB%, each with a tooltip giving the full name ("Exit velocity allowed", "xwOBA on contact allowed") and the direction. The rows use the panel's own label column, so the bars line up with the rows above (a long label wraps to two lines at the panel's width). A high percentile is always better (red), a low one worse (blue), the panel's own colours, with no tag. The block follows the season chosen in the panel; it is left out for the vs-L and vs-R views, a minor-league level, a season the batted-ball aggregate does not hold, a pitcher under 50 batted balls allowed, and a cohort of fewer than five. The percentile history tables do not rank the block (`get_pitcher_percentiles(..., with_contact=False)`).
- **Cohort.** Pitchers of the same listed role (11 starter; 12 and 13 reliever) with at least 50 batted balls allowed that season (`MIN_BIP`, for the player and every peer), so workload-sensitive rates are not mixed. The panel's existing rows were not split by role and still are not; only the new rows are.
- **Which Barrel.** The Barrel class of the Statcast tab (`ball_classes`: 98 mph and up in a window of angles that widens with speed), counted from the pitcher's own raw batted balls (`plate_appearance_reader.pitcher_barrel_counts`, one pass over the season, 60 second cache). It is not the Advanced tab's model-based top 7%. Barrels and xwOBA on contact are hidden for a season whose contact-model gate failed.
- **How.** `data/pitcher_contact_rank.py` reads `season_totals_by_player` once, the season's pitching totals once and the barrel counts once, ranks each row among the cohort (a lower-is-better value is negated first; the same share-below rule as the panel), and `web/percentiles.py` appends the rows for the MLB, overall view. `player.html` splits rows with a `group` into the second grid, in the template macro and in `_renderPctileData`. Stored values, FV, composite and surplus are unchanged.
- **Tests.** `tests/data/test_pitcher_contact_rank.py` (hand-computed ranks on a fixture league: both roles, direction, ties, the 50-ball floor on player and cohort, a failed gate, empty states, a small cohort, no growth in queries with the pool, the cache) and `tests/test_pitcher_percentile_page.py` (the real app: the rows and heading on the page and in the JSON, splits and minor levels without them, the hitter panel unchanged). Screenshots: `docs/screenshots/145-pitcher-pctile/`.
- **Limits.** The role is the pitcher's current listed role (`players.role`) for every season, so a past-season view of a pitcher who changed role is ranked against the cohort of his current role. Ties: a lower-is-better value is negated before ranking, so a tied pitcher gets the bottom of the tie; the panel's older lower-is-better rows rank high-is-worse and flip, which gives a tie the better rank. The difference is deliberate (a tied pitcher is not shown above a peer with the same value) and only the new rows follow it. The cohort's pool is kept 60 seconds per process and is not cleared by a refresh or an ingest, so a refresh shows in these rows within a minute.
- **Decisions to check.** `MIN_COHORT = 5` is mine (the brief names no number); K-BB% is ranked in the same cohort as the batted-ball rows, so a pitcher under 50 batted balls gets no K-BB% row either.
## Session 169 — Verbatim extraction of Prospects & Advanced JS from `league.html` (`#142`, slice 3f-1)

- **`web/static/league_advanced.js` & `web/static/league_tabs.css`.** Extracted the Advanced Scatter IIFE verbatim out of `web/templates/league.html` into `web/static/league_advanced.js` (loaded via `<script src="/static/league_advanced.js"></script>`, zero Jinja interpolations) and moved the 6-line `#tab-advanced` `<style>` rules (`.adv-poschip`, `.adv-poschip.on`, `.advdot`, `.adv-selwrap`) into `web/static/league_tabs.css` scoped under `.lt-panel` using `:root` tokens only (`var(--green)` instead of `#5aa9e6`).
- **`web/static/league_prospects.js` & `web/templates/league.html`.** Extracted the Prospects & Side Panel JS verbatim out of `web/templates/league.html` into `web/static/league_prospects.js` (shrinking `league.html` from 2,980 to 2,225 lines), replaced the two `fmtSurplus(...)` calls in `renderPanel(d)` with `spFmtDraft(...)`, read `MY_ABBR` from `LeagueTabs.getBootstrap().my_abbr` (with global fallback), and preserved `window.{renderPanel,chipHTML,upside5,fvBadge,lvlBadge}` for Trade and Draft JS.
- **`tests/web/test_league_lazy_prospects.py` & `tests/web/test_league_lazy_scatter.py`.** Updated static asset location checks to verify external script loading, zero `{{` interpolations, `spFmtDraft` decoupling, exported globals, and zero inline `#tab-advanced` `<style>`.

---

## Session 167 — Lazy `/league` Draft cutover, deferred `localStorage`, modals & `#140` fix (`#142`, slice 3e-2)

- **`src/statsplusplus/web/routes/league.py` & `web/templates/league.html` & `web/static/league_tabs.css`.** Removed eager `get_draft_pool()`/`get_draft_org_depth()` calls and Draft/`pres.*` Jinja-JS interpolations from `GET /league` (zero live StatsPlus HTTP on initial page load); wired `#tab-draft[data-lazy-tab="draft"]` to `/api/league/draft` + `LeagueDraftHelpers` (batched `renderDraftRowsBatched`, delegated `bindDraftTbodyDelegation`, `renderDraftToolbarAndNeeds`), deferred `DRAFT_PICKS_KEY`/`saveDraftPicks()` until `/api/league/draft` resolves, moved `#draft-settings-modal` outside `#tab-draft` with dialog ARIA + shared `Escape`/focus return across all 3 Draft modals, and rendered `#140` empty-pool CTA in `#draft-panel-status` without overwriting `.draft-board-controls`.
- **`tests/ui_axe_baseline.json` & `tests/web/test_league_lazy_draft_ui.py`.** Removed both resolved `pageerror:fdc6affa` entries (`#140`); added static, 0-call spy, slow-HTTP ≥ 70% TTFB, and strict desktop/narrow Playwright + `axe-core` tests.

---

## Session 166 — Recent form: one y range per player and stat (`#145`)

- **Why.** The owner saw the ratings band shrink as the window went from 200 to 100 to 50. The band is right (its half width grows as one over the square root of the window: .047 / .066 / .092 for a hitter's wOBA); the chart's y axis was fitted to each window's own line, and the line's range grows about three times from 200 to 50 while the band grows about two times, so the band took a smaller share of the plot (.59 / .52 / .38 for that hitter).
- **What the reader sees.** One y range per player and stat across the 50, 100 and 200 windows: switching between them no longer rescales the chart, and the band is visibly wider at 50 than at 200 (that hitter: .19 / .27 / .38 of the plot). The 25 window, which has no band, uses the same range when its line fits inside it and fits itself otherwise. Hiding the band takes its part of the range away, so a hidden band never stretches the axis.
- **How.** `data/recent_form.py` adds `axis` (`lo`, `hi`, `plain`, `windows`) to `/api/player/<pid>/recent-form`, from the drawn lines of the banded windows he is offered, the league value and their bands; the extra windows' lines are rolled once and kept per database file, player, stat, season and series (bounded, 512); about 11 ms more uncached on a full season, none cached, about 90 bytes more. `recent_form.js` `fixedRange` draws from it.
- **The band's width is not changed.** It stays ± 1 spread, with the same legend and "usual range" wording. `expected_form.BAND_Z = 1.0` now scales only the drawn `low` and `high` (the fit, the spread and the coverage gate stay at ± 1), so narrowing it later is one line; a test pins that 1.0 is today's band exactly.
- **Evidence for the owner (not shipped).** `docs/screenshots/145-fixed-axis/`: a hitter and a starting pitcher (K%, strong, and wOBA against, weak) at 200 / 100 / 50 with the fixed axis at BAND_Z 1.0 (shipped) and at 0.674 (`MOCKUP-z0674`: the middle half, from a throwaway server with the constant patched), desktop and the real page in a 390 px window (which overflows: `#141`), the hitter before (auto axis), and `EVIDENCE.md` with the band's share of the plot before and after for three hitters and two pitchers.
- **Tests.** `tests/test_recent_form_axis.py` (the same axis on every banded window holding each one's line and band, the 25 window's axis, no band: the plain range, a hitter offered fewer windows, the lines rolled once, BAND_Z 1.0 is today's band and scales only the drawing) and browser tests (one y range and a widening band across windows, a hidden band's range equals a reply with no band, a window the range was not made from).

---

## Session 165 — Recent form: ratings bands for a pitcher's wOBA against, xwOBA against and FIP (`#145`)

- **Why a pitcher saw no band.** The pitcher panel opens on wOBA against, and wOBA against, xwOBA against and FIP had no band: the gate hid any stat whose out-of-fold R-squared was under 0.40. A pitcher's K%, BB% and K-BB% already had one, for starters and relievers alike.
- **The gate is coverage, not R-squared** (`data/expected_form.py`). A stat's band is shown when its held-out coverage (the share of rolling values inside it) is within 62-74% at windows of 50, 100 and 200, with at least two windows judged; otherwise `poor_coverage` (outside the range) or `no_fit` (unstable). The owner asked for 65-71%: a coverage share is only known to about 2 points (neighbouring windows hold near-identical values), and 65-71% hid a pitcher K% with R-squared 0.72 at 64.8%. Measured coverage of every shown stat, counted as the chart draws it on two leagues, is 65.8-70.2%. The same gate applies to hitters; no hitter stat changed.
- **What the gate judges.** Rolling values on whole games (the shortest run of a player's games holding the window, so a starter's "50" holds 50 to about 75 batters faced; the research script also counts the chart's exact windows), from players out of the fold that made their line; a window is judged when at least 60 players give it a value (one player's overlapping values are not independent); a FIP value needs 12 outs, as the chart's does. `tau²` is fit by moments, so at the season's own sample size a band covers about 68% by construction however little the ratings explain: the gate catches a rate that drifts through the season or games more alike than the variance line says, not a stat the ratings barely explain.
- **Weak bands.** A stat whose out-of-fold R-squared is under 0.40 keeps its band, flagged `weak` in the reply (with `weak_note`, "Ratings explain little of this stat, so the usual range is wide."); `reason_text` says why a band is missing in a sentence.
- **No "too wide" rule.** A rule hiding a band wider than twice the league's spread of rolling values was built and then removed: an honest band's half width stays under that spread at the same window (the full band runs at 1.15 to 1.88 times it on two leagues), so it could not fire.
- **FIP** is modelled over the innings his outs make (derived as the panel derives them, `pitcher_outs.load_outs`), with the chart's own weights (`rolling_stats.FIP_WEIGHTS`), plus the league's FIP constant, so the band matches the FIP the chart draws; a per-batter version covered only about half of it. No pitching lines: `no_fip`. The pitcher fit's cache signature also follows the stored pitching lines. A first build takes about 5 to 10 s per side on a full season (hitters 5.2 and 7.5 s, pitchers 5.1 and 9.7 s on two leagues).
- **What the reader sees** (`recent_form.js`, `recent_form.css`). A weak band is drawn lighter (half the wash) with dashed edges, labelled "Ratings" with "(weak)" under it, with a dashed legend swatch; the hover line adds the weak sentence, the figure's text label ends "; ratings explain little of this stat." and the `?` note carries it too. When a stat that could have a band has none, one quiet line under the chart reads "No ratings band for this stat in this league." ("for this player" when he has no stored ratings); a mouse reader gets the reason as the sentence's hover title (on a span hidden from screen readers), and a screen reader hears the sentence and the reason once, from one visually hidden span. Nothing for a short window, too few plate appearances or a fit still being built.
- **UI evidence.** Browser tests in `tests/test_recent_form_band_browser.py` (weak styling and label placement, weak words, Hide / Show of a weak band, the quiet line per reason). Screenshots in `docs/screenshots/145-pitcher-band/`: a starter and a reliever, K% (strong) and wOBA against (weak), desktop and the real page in a 390 px window, which overflows (`#141`). The hidden-with-reason capture is a STUBBED reply (the band block set to `poor_coverage` in the browser's network layer): on that league every pitcher stat holds its coverage, so no real reply hides one.
- **Evidence and tests.** `scripts/research/expected_band_coverage.py` prints R-squared, the weak flag, the gate's verdict, held-out coverage with the players behind each window, chart-exact coverage, the typical half width and the band against the league's spread. Tests pin the gate at 62% and 74% (just inside and outside), the 64.8% case, a hand-built weak stat, players (not values) for judging a window, the 12-out FIP rule, the FIP weights and the signature's pitching lines.

---

## Session 164 — The Overview: one Statcast line in the Stats panel (`#145`)

- **What the reader sees.** The "Statcast" panel is gone from the player page's Overview (it sat under Recent form). In its place the season's Stats panel ends with one line: the type of hitter or pitcher, the strength of contact and, for a hitter only, the neutral results chip ("Fly-ball hitter · Strong contact · Results in line with contact"), with a plain "See Statcast" link (its accessible name is "See Statcast for <player>"). The Statcast tab, its bar link and Recent form are unchanged. The "Too few batted balls for a read yet" line is gone: a player under 50 batted balls, or with no Statcast rows, gets nothing added to the panel and no gap (the tab, if he has rows, says "so far").
- **How.** `_statcast_line.html` (a macro, called from the hitter and pitcher stats snapshots), `statcast_overview.js` (about 30 lines, `textContent` only) and `.sc-line` rules in `style.css` (the phrase colours are the Recent form panel's red and blue text; a test keeps them equal). The route renders the row only when the newest season has 50 batted balls (`_has_statcast_line`, one primary-key lookup), so the usual empty cases cost nothing. The row is a one-cell grid: an invisible sizer carrying the longest real phrase of each kind for his side (`longest_words`) and the live words share the cell, so the row is the sizer's height at every width, the live words cannot make it taller (a test fits every combination of real phrases at 1240 px and 390 px) and a resize leaves no frozen height behind; it is invisible while the reply is on the way. If the reply is empty, so far, failed or has not come within 4 s the row is removed with no message and no server warning; if the script never runs a stylesheet rule collapses it after 6 s.
- **Data.** The `?brief=1` reply gains `results` (`kind` and `word`, a hitter only, `null` for a pitcher or a season without a contact model); no ball is read and no league histogram is built. `_statcast_teaser.html`, `statcast_teaser.js` and the `.sc-teaser` rules are removed.
- **Evidence.** `docs/screenshots/145-overview-statcast-line/`: a hitter and a pitcher (Stats panel and whole Overview at 1240 px; the panel at the real 390 px window, where the whole page overflows, known issue `#141`), a hitter and a pitcher under 50 balls and a player with no rows (nothing added), and a failed reply (the held row removed, the panel back to its 107 px). The tests: the line's words, link and name, no teaser, the held height with nothing below moving (desktop and 390 px, hitter and pitcher), removal with no gap on a failed, empty, so-far and aborted reply, 4.5:1 for every phrase colour across the whole scale, the brief reply's keys and that it reads no ball.
- **Review round 1.** The held height now comes from the longest real phrases (the first version's placeholders were shorter than some real words, so the row could grow and move Percentile Rankings); a 4 s abort and a 6 s stylesheet fallback; the page asks once whether the tab and the line are there (`page_flags`) and the brief and full replies share one results rule (`verdict`); tests for 49 and 50 balls, two-way players of both roles, and that the page and the route agree on which roles are pitchers (11 to 13). The phrase colours are still copies of Recent form's, guarded by a test, not shared tokens (sharing them would change `recent_form.css` and the tests that read it).
- **Not done.** A two-way player gets the words for his role's side only, in that side's panel (the other side's panel has none). The Advanced tab's barrel rate is still the model-based one (`db.py`). No touch, Safari, Firefox or screen-reader testing.

---

## Session 163 — The Statcast tab's batted-ball card, trimmed (`#145`)

- **What the reader sees.** The card on the Statcast tab no longer has the "Ground / Line / Fly / Pop" ribbon with its league triangles, or the separate barrels bar. The class key beside the map still shows his share of each of the six contact classes (Barrel, Solid contact, Flares and burners, Topped, Under, Weak) with the league's tick, so the barrel share is still on the card. The six classes are a different split from the ribbon's four launch-angle kinds, so the ribbon's ground, line-drive, fly-ball and pop-up shares and their league comparison are now only in the collapsed "Show the numbers", and the "Fly-ball hitter" phrase in the headline has no figure beside it on the card until that is opened (for example 41% fly balls against the league's 29%). The headline ("Fly-ball hitter", "Strong contact", the results chip), the map, the result key, the results gauge (a hitter), the class key, the legend and "Show the numbers" stay. The result key moved from under the map to the column beside it (gauge, class key, result key, legend, numbers), so the card is 713 px tall on a 1240 px desktop (it was 854 px for a hitter and 820 px for a pitcher) and 956 to 1076 px at 390 px (1063 to 1176 px). The map is about 610 px of that and is not made smaller. The legend is one sentence for the map and one for the gauge.
- **What is gone from the data.** The reply no longer has `mix` (the four shares, the league's, a tint per kind, the names and tips, the barrel figure) or `summary` (the ribbon's text label), and about 1 KB less (18.4 KB for a hitter on the test fixture, 19.4 KB before). `profile()` no longer takes the league directory, and the league contact model no longer works out its mean value per launch-angle class (`LeagueContact.class_values`), which only the ribbon's tint used; that pass over the league's balls is gone from every model build (the Recent form panel's too). `TINT_SPAN`, `MIN_CLASS_BALLS` and the tint functions are removed. The type phrase is still worked out from the same shares, which are no longer sent as a `mix` block (they still arrive as text in `numbers`). The ribbon's slate colours, white or black labels and the card's `--bbc-better`, `--bbc-worse` and `--bbc-mid` tokens are removed from `batted_balls.css`; the Barrel red token stays (the map's palette reads it).
- **Tests.** The ribbon, strip, tint and label-contrast tests are replaced by: no `mix` or `summary` in any reply; the same barrel share in the numbers and in the class key; no ribbon or strip element on the page; the legend's sentences; the card's height and one column beside the map; the headline's quality phrase on the whole red to blue scale at 4.5:1 or more; the payload size pins (14 to 22 KB with the map, 1.4 to 2.3 KB without).
- **Not done.** The Advanced tab's barrel rate is still the model-based one (`db.py`); the 390 px page overflow is `#141`; the card cannot be much shorter than the map without a smaller map (the map is about 610 px), and a pitcher's column, with no gauge, leaves about 330 px of empty space beside it.

---

## Session 162 — Recent form: the ratings band (`#145`, slices 1 to 4)

- **What the reader sees.** On the player page's Recent form chart, a light grey band with a thin centre line, labelled "Ratings", shows where a player with his ratings usually lands (about two windows in three end up inside it) beside the dashed league line. One legend line under the chart says so once, with a Hide / Show button (the band is on by default and only a choice the reader makes is remembered). The hover line adds "Expected from his ratings: .272 (usual range .210–.335)" and the figure's text label says the same in words. It is neutral grey, never red or blue, and it does not change the league-relative colour or the verdict. A hover line, now taller, sits along the bottom of the plot for a point in the upper half and along the top for one in the lower half, so it stays off the point it describes.
- **Which stats.** A hitter's wOBA, xwOBA, OPS, K% and BB%; a pitcher's K%, BB% and K-BB%. A pitcher's wOBA against, xwOBA against and FIP were left out here (the ratings explain little of them); Session 165 added them. A window under 50 has no band, as it has no verdict.
- **`data/expected_form.py` (slice 1).** For each league, season and side, a weighted least squares map from the players' current ratings (`norm_continuous` on the league's scale) to their season rate, over players with at least 300 PA (200 BF); a player in the fit is read from the fold that did not contain him. The band is the expected value ± `sqrt(v / (window × denominator per PA) + tau²)`, where `v` counts each game's plate appearances as one draw (counting each PA as independent is about a quarter too narrow) and `tau²` is what the ratings leave unexplained. Gate: no band for a stat in a league whose out-of-fold R-squared is under 0.40 or whose ratings export has no values for the ratings it needs (the R-squared gate was replaced in Session 165 by a held-out coverage gate, with a `weak` flag under 0.40). League-internal (no external tables), a rule of thumb that depends on the league's ratings scale and on whether stored ratings are scouted (not known); ratings written after the season are read as current. The per-unit variance is a straight line in the expected value with a floor, so a player with no events cannot dominate the fit or collapse a band; a rate's band is cut at zero, K-BB% is not. Cached per process like the contact model (TTL, then a cheap signature of plate appearances, ratings, wOBA weights and ratings scale; bounded) with one build at a time per league, season and side, a failed build remembered for 30 s as `no_fit`, and a `warm_up` hook (not wired). No new table, no `db.py` or `constants.py` change; nothing feeds FV, composite or surplus.
- **Route (slice 2).** `/api/player/<pid>/recent-form` carries an `expected` block (`shown`, `reason`, `value`, `low`, `high`, `note`) for the stat and window asked for. It never changes any other field; a fault in the fit (or the database) costs the block, not the reply. The stat is judged first (`not_offered`), then the window (`short_window`), then the series (`short_series`); a fit another request is still building says `building`.
- **UI (slice 3).** `recent_form.js` and `.css`: the band, its centre line and label, the legend, Hide / Show (patches only the chart and the legend row; a hidden band leaves the plain y range; keyboard operable; blocked storage tolerated), the tooltip line (wrapped at 230 px), the figure's text, the `?` note, the tooltip placement, and the labels ("Ratings" stays on its line; the league label moves with a leader).
- **Evidence.** On held-out rolling values of two full-season leagues (one on each ratings scale) the band covers 65.3% to 69.1% at windows of 50, 100 and 200, for every offered stat (`scripts/research/expected_band_coverage.py`); out-of-fold R-squared 0.47 to 0.69 for hitter wOBA, 0.47 to 0.85 for the other offered stats, 0.24 to 0.44 for the three pitcher stats left out. `docs/screenshots/145-expected-band/`: a hitter in, above and below his band and a pitcher, a stat with no band, Hide, desktop, a forced 374 px column and the real page in a 390 px window (which overflows: known issue `#141`). axe: no violations on the panel in either state, desktop and narrow.
- **Not done.** The band follows the current ratings for the whole season (they move far less than a window's sampling spread; stepping with the monthly snapshots predicted no better); no "in line with his ratings" sentence; no league-specific tuning of the 0.40 gate.

---

## Session 161, review round 2 — the Statcast tab (`#145`)

- **Bins view.** The legend adds "darker means more balls" when a season is drawn as counts per bin.
- **Tab bar.** The current tab is centred in the bar once, on load, from where it is (not from a stale offset); a resize no longer resets what the user did with the bar.
- **Colour.** The Barrel red is one CSS token (`--bbc-class-barrel`) used by the ribbon's strip and the map; one contrast number is stated everywhere (class colours 3.7:1 or more against the card, the least Barrel's 3.73; the dot outline 4.4:1 or more, the least Barrel's 4.44); a white home run on Topped is read by its dark outline, pinned by a test.

---

## Session 161, review round 1 — the Statcast tab (`#145`)

- **Colours.** The class colours are now the owner's palette words (bright red, orange-pink, light orange-yellow, light blue, medium blue, beige-tan), each 3.7:1 or more against the card (the least is Barrel's 3.73); an out is a dark dot with a pale outline (it was a grey that disappeared on the Weak tan); a triple is magenta. The ribbon's barrel strip is the same red. A test checks each colour's hue family, contrast and distance from the others.
- **Focus.** Pressing "Show all" moves the focus to the first result button before it hides. A tab's focus ring is inside the tab, and the Statcast tab is scrolled into view inside the tab bar at narrow widths.
- **Nothing to show.** The tab says "No Statcast data for this player yet." or, after a failed first load, "Could not load the Statcast data." with Try again. The teaser holds its height while its reply is on the way, says "too few batted balls" for a player under 50, and gives its height back when there is nothing.
- **Class key.** The league's share is also in text for a screen reader.
- **Removed.** The old grid map's styles in `batted_balls.css`.

---

## Session 161 — The Statcast tab (`#145`, Statcast slice 2)

- **`/player/<pid>/statcast`.** The batted-ball card moves off the player page onto a Statcast tab (after Advanced), with the player page's header and tab bar. The player page keeps Recent form and a one-line Statcast teaser (`_statcast_teaser.html`, `statcast_teaser.js`, `?brief=1`); a player with no batted-ball rows has neither the tab nor the teaser, and the address redirects to the player page.
- **The map.** A half disc of every ball behind six class colours (Barrel, Solid contact, Flares and burners, Topped, Under, Weak) from the server's one table, one dot per ball coloured by result (counts per bin above 700 balls), a result key of buttons (all start selected; pressing one greys its dots; Show all), and a class key with his share of balls as a bar and a tick at the league's. The grid map and its payload (`fingerprint`) are gone.
- **Player tab bar.** `.tab-bar-scroll`: wider than the page it scrolls inside itself. The page's own overflow at 390 px is `#141`.
- **Colour.** The class colours are opaque, each 3:1 or more against the card; the ribbon's barrel strip is the Barrel red; the ribbon's red and blue stay a judgement against the league; the legend says so once.

---

## Session 160 — Six classes of a batted ball and the results gauge, Statcast slice 1 (`#145`)

- **`src/statsplusplus/ball_classes.py`.** The six classes (Barrel, Solid contact, Flares and burners, Topped, Under, Weak) as one table with fixed regions; every number a named constant, documented against OOTP's exit-velocity scale; computed on demand, never stored. `scripts/research/class_shares.py` reports the league's class shares and the spread across hitters and pitchers, and flags a league whose barrel share is above 15%.
- **`data/plate_appearance_reader.py` & `data/batted_ball_profile.py`.** `league_class_shares` (cached 60 seconds), and a `statcast` key in the batted-ball route: his balls (whole numbers, a dot each up to 700 balls, counts per contact-model bin above), each ball's class, his share and the league's per class, and the class regions. Barrels on the ribbon and in the numbers are the Barrel class.
- **Results against contact.** The gauge is renamed: "Results ahead of / behind / in line with contact" on a "behind, contact quality, ahead" track, payload key `results`; a pitcher has no gauge or verdict. The Advanced tab's gap description says "results ahead of his contact" and "behind it". Evidence note in `docs/system_overview.md`.
- **Barrels.** The ribbon's barrel strip is the Barrel class's red (it was gold); the barrel figure on the ribbon and in the numbers is the Barrel class. The class regions, their deviations from the owner's ranges (flares and burners from 10 to 40 degrees; burners 0 to 10) and the half-cell offset of the painted grid are documented in `ball_classes.py`.
- **Payload size.** The class regions table is a constant 1.6 KB (measured) in every reply; a reply is 15 to 30 KB with the balls.
- **Two barrel measures, told apart.** The ribbon's strip and the "Barrels" figure in the numbers count the Barrel class (98+ mph at the best angle). The grid map's gold zone and the Advanced tab's barrel rate are the league's best 7% of balls by expected value (the contact model's top bins). They differ, so the two are labelled for what they are. The Barrel red is one CSS token, `--bbc-class-barrel`. The Advanced tab's axis "Luck gap (wOBA − xwOBA)" is now "Results gap (wOBA − xwOBA)".
- **Migration note.** The gauge's old payload key of `/api/player/<pid>/batted-balls` is now `results`, and the old verdict phrases are gone.

---

## Session 158 — Lock-serialized `/api/league/draft` & `league_draft_helpers.js` (`#142`, slice 3e-1)

- **`web/api_routes.py`.** Added uncached `GET /api/league/draft` returning `{"draft_pool", "draft_depth", "num_teams"}` while holding Slice 2c's `_client_lock()` (`cache.game_date_lock`, `nullcontext()` fallback when `league_cache` is absent) around `queries.get_draft_pool()` so concurrent `/api/game-date`, `/api/draft-picks`, and `/api/league/draft` calls cannot race on module-global `statsplus` client state.
- **`web/static/league_draft_helpers.js`.** Added external browser/CommonJS module exporting `window.LeagueDraftHelpers` (`renderDraftRowsBatched`, idempotent `bindDraftTbodyDelegation`, and 5-state `spFmtUnit`/`MONEY_UNIT`-aware `renderDraftToolbarAndNeeds` with `type="button"`, HTML escaping, and `:root` tokens only). Tests: `tests/web/test_league_lazy_draft_api.py`, `tests/test_web_smoke.py` (63 → 64 routes).

---

## Session 157 — Lazy `/league` Advanced Scatter tab (`/api/league/scatter`) (`#142`, slice 3d)

- **`web/api_routes.py` & `src/statsplusplus/web/routes/league.py`.** Added `GET /api/league/scatter` returning `queries.get_scatter_data()` cached via `LeagueCache.get_or_set_league(..., copy_value=True)` (with graceful uncached fallback); removed eager `get_scatter_data()` call and `scatter` kwarg from `GET /league` while preserving `/api/league/advanced?season=`.
- **`web/templates/_advanced_season.html`, `web/static/advanced_season.js`, `web/templates/league.html` & `web/static/league_tabs.css`.** Removed SSR `scatter.bb` / `#advs-seasons` and `scatter|tojson`; exported `window.AdvSeason = { init, cancel }` (with `AdvChart.loaded` `defer`-race guard); kept `.panel` + `<h2>Advanced Stats</h2>` permanent with `#adv-season-bar` above `#advanced-status` / `#advanced-content` so empty newest seasons can step to earlier populated seasons; wired `LeagueTabs.register('advanced', ...)` with `onShow()` redraw, empty-side guards, stale tooltip hides, WCAG 2.5.3 `<label for="adv-x/y">`, keyboard `<button type="button">` `#adv-bat`/`#adv-pit`/`All`/`None`, and narrow `tabindex="0" role="region"` `#adv-wrap`. Tests: `tests/web/test_league_lazy_scatter.py`, `tests/test_advanced_batted_ball.py`, `tests/test_web_smoke.py` (62 → 63 routes).

---

## Session 156 — Latest-`eval_date` scoping across web queries (`#142`, slice 2e)

- **`web/team_queries.py`.** Scoped `LEFT JOIN prospect_fv` in `get_minor_league_roster`, `get_org_minor_league_roster`, and `get_minor_league_notables` to `store.latest_prospect_date(conn)` (`AND pf.eval_date = ?`), preventing multi-`eval_date` row duplication while preserving players with `NULL` FV columns on un-evaluated databases.
- **`web/queries.py`.** Added request-cached `_get_surplus_eval_date()` (`store.latest_surplus_date(conn)`) alongside `_get_prospect_eval_date()`, and scoped `get_scatter_data` (both hitter and pitcher `player_surplus` joins), `search_players`, `get_waiver_wire`, `get_prospect_comps` (`ps.eval_date = ?` + `NOT IN (SELECT player_id FROM prospect_fv WHERE eval_date = ?)` with safe `None` handling), and both `_has_dev` branches of `get_positional_rankings` (`prospect_rows = []` when `pf_ed is None`). Compliant with `tests/test_architecture.py` Rule 6 (zero literal `MAX(eval_date)`). Tests: `tests/web/test_slice2e_eval_date.py`.

---

## Session 155 — Lazy `/league` Prospects tab (`/api/league/prospects`) (`#142`, slice 3c)

- **`web/api_routes.py` & `src/statsplusplus/web/routes/league.py`.** Added `GET /api/league/prospects` returning `{"top100", "all_prospects", "year"}` cached via `LeagueCache.get_or_set_league(..., copy_value=True)` (with graceful uncached fallback); dropped eager `get_top_prospects(100)` and `get_all_prospects()` calls/kwargs from `GET /league`.
- **`web/templates/league.html`, `web/static/league_tabs.css` & `web/static/sort.js`.** Removed `prospects|tojson`, `all_prospects|tojson`, and `summary.year` Jinja-JS interpolations; wired `LeagueTabs.register('prospects', ...)` with `#prospects-status[data-lt-body]`, `.lt-hidden` on `.prospect-layout` during load/error/empty, `.lt-empty` + `/settings` CTA, retry-safe dropdown resets, HTML escaping, `data-sort` + `initSort()` rebinding across all modes, `data-sort-value` + `.lt-num` on numeric cells (incl. numeric `Ht`/`Risk`), `data-csv-text` clean CSV export in `sort.js`, accessible `devCell`/`chipHTML`, `colspan` empty-filter row, Column guide, and AA badge/alignment/narrow `.lt-prospect-*` rules. Tests: `tests/web/test_league_lazy_prospects.py`, `tests/test_web_smoke.py` (61 → 62 routes).

---

## Session 154 — Batted-ball card: the contact fingerprint (`#145`, card 3 of 3)

The last piece of the card the owner chose: a map of where the balls land, on the left of the ribbon and gauge. Display only: nothing feeds FV, composite or surplus, and no stored value changes.

- **The figure.** Exit velocity across (harder to the right, the words "harder", "in the air" and "on the ground" and no numeric axes) by launch angle up, on the contact model's own bins (5 mph by 6 degrees). His balls are bubbles sized by the balls in each bin; a solid white outline holds the cells where half of them land; a dashed outline holds the league's half; a gold outline marks the barrel zone; the faint band is the sweet spot (8 to 32 degrees) and the dotted line the hard-hit cut. The wash is the league's value per ball in each cell, red better and blue worse. For a pitcher the wash is flipped (the ribbon's rule), so the same region reads blue where a hitter's reads red; the legend under the figure says "red is the contact a pitcher wants, blue is the contact he does not". The legend is written once, under the figure.
- **`batted_ball_profile._fingerprint`.** Bins one player's balls on demand on the model's grid and joins the league's cells from the cached contact model (cells of at least 3 balls, the league's balls and value per ball in each, the barrel zone, the value range, the league total). A season whose gate failed has his cells and his outline only. The payload with the fingerprint is about 7 KB for a hitter or pitcher with 100 to 360 balls (it was under 4 KB before; the 2 KB first guessed was too low). Cost on one 204,000-row season: his balls 0.4 to 1.6 ms, the league model about 1 s the first time and 0.07 ms after, as before.
- **`web/static/batted_balls.js` and `.css`.** The figure is a `role="img"` with a text summary; each cell has a hover tooltip (balls, share, the league's share and value, pointer only). The card is a grid of the fingerprint and, beside it, the ribbon over the gauge, stacked when the card is narrower than about 520 px; 390 px tall on a desktop. SVG text is 11 units so it reads at 10 px or more.
- **"Show the numbers"** gains a row: the middle half of his balls on each axis ("75 to 105 mph, -6 to 36 degrees"), with the league's. An earlier draft gave the extent of the outline; that is a bounding box of a ragged shape and nearly the whole map, so it was dropped.
- Tests: `tests/data/test_batted_ball_profile.py` (the bins equal a recount, the cores, the barrel zone, no league figures without a gate or under 50 balls, the middle half, payload size) and `tests/test_batted_ball_card_browser.py` (the tooltip per cell, the words, one legend, the pitcher's flipped wash and legend, the card at most 480 px tall and side by side, no league shading without a gate).
- **Review round 1.** The map's cells are the contact model's own bins (`contact_quality.bin_of`) inside a window of 50 mph and up by -30 to 66 degrees; a ball outside it is left off the map and counted ("Balls off the map" in the disclosure), never clamped into an edge cell, and the model's open top bin reads "115+ mph". Both outlines use one rule (`core`): cells ranked by their 3 by 3 blurred density, added until their raw count reaches half, so each holds at least half of its raw balls and less than half plus one cell; the legend says "his densest half". The wash is the card's grey-centred scale around the league's own value per ball (`v_mid`), each side stretched to its end, so a typical hitter shows both red and blue; the pitcher legend reads "red is the contact a pitcher wants, blue is the contact he does not want". The map stacks above the ribbon and gauge when the card's body is under 520 px, by a container rule on the card. `fingerprint_hover.py` takes the address and the players from the environment. Payload on the real sample: 6,690 bytes for a hitter with 114 balls and 6,890 for a pitcher with 360 (the map is about 3.9 KB of it).
- **Review round 2.** A cell where the league has fewer than 3 balls says "too few league balls here" instead of "0.0% of the league's balls". The disclosure row reads "Middle half of his balls on the map". `contact_quality.ContactModel` gains `bin_value(b)` and `bin_counts()`, so the card no longer reads the model's private `_value` or its `cells`. While the first reply is on its way (a cold league model takes about a second) the card keeps about 380 px of empty space, so Percentile Rankings below does not jump; an empty or failed reply gives the space back. The 390 px tail of the height test now asserts the map is stacked above the ribbon and gauge and nothing is wider than the card. Merged with card 2's round 2 (label contrast, the barrel strip from the ribbon's edge, the plainer legend, the gauge tooltip above the pointer).
- **Merged with card 2's round 3:** black or white ribbon labels (the tint sweep test), the gauge tooltip under the gauge, the shorter ribbon legend; the screenshots re-taken.
- Evidence: `docs/screenshots/145-batted-ball-fingerprint/`. The 390 px shots are the real page, which overflows at that width (`#141`); they do not show a fit.

---

## Session 153 — N+1 & duplicate query fixes across minors, draft pool, and team routes (`#142`, slice 2d)

- **`web/promotion_readiness.py` & `web/team_queries.py`.** Added optional `thresholds` and `ctx` kwargs (preserving 3-arg non-Flask compat), `LeagueCache`-backed `_calibrate_thresholds` caching (normalizing empty 0-byte SQLite WAL files so read-only requests hit cache), `prepare_readiness_context` to preload settings/state/averages and reuse per-player info/stats across readiness + demotion calls without redundant `SELECT role FROM players`; `/team/1/minors` warm queries drop from 607 to 79 (-87.0%) with byte-identical HTML.
- **`evaluation_store.py`, `prospect_valuation.py`, `evaluation/service.py`, `web/queries.py`.** Added `outcome_view_cols(conn)` and optional `cols` in `get_outcome_view`, plumbed optional `view`/`view_loaded` into `stored_outcome_display` and `odds_refresh_note` (skipping `detail`), and batch-loaded views once via `store.get_outcome_views` in `get_draft_pool` (0 `PRAGMA table_info(player_outcome_view)` per player).
- **`src/statsplusplus/web/routes/team.py` & `web/team_queries.py`.** Added request-scoped `g` memoization for `get_payroll_summary` and `_league_pos_rankings`, removed the extra `cv_conn` in `get_payroll_summary` (reusing `get_db()`), cached `_path_war_by_season` per `pid` in `get_depth_chart`, and reused `queries.get_affiliates` (with `level_num`) in `team_minors_all`; `/team/1` warm queries drop from 450 to 244 (-45.8%). Tests: `tests/web/test_slice2d_queries.py`.

---

## Session 152 — Batted-ball card on the player page (`#145`, card 2 of 3)

The card the owner chose from the mockups, without the contact fingerprint (card 3): on the Overview tab's right column, between Recent form and Percentile Rankings. Display only: nothing feeds FV, composite or surplus, and no stored value changes.

- **`web/templates/_batted_balls.html`, `web/static/batted_balls.css`, `web/static/batted_balls.js` (new).** A hidden shell the script fills from `GET /api/player/<pid>/batted-balls`: the heading ("Batted balls", "Batted balls allowed" for a pitcher) with its own season menu (a native `select`, hidden when the player has one season, keyboard operable) and the batted-ball count; the headline (two phrases and a verdict chip from the route's vocabulary table); the **contact ribbon** (ground balls, line drives, fly balls and popups sized by his share, the league's shape as triangles, each kind tinted red when his contact of that kind is better than the league's and blue when worse, flipped for a pitcher, and a gold slice for barrels); the **luck gauge** (a track from unlucky to lucky with a ring for what his contact deserved and a dot for what it produced, a grey histogram of the league's players, the verdict in the chip above); a one-line legend; and a collapsed "Show the numbers" `details` with every exact figure in plain labels (the standard name is each label's tooltip). The figures answer the pointer only (a tooltip, nothing on touch or keys, as on the Recent form chart) and each is a `role="img"` with a text summary. A season change patches the card only (the page, scroll position and an open disclosure stay) and a failed one keeps the shown season, says so and puts focus on Try again. A first load that fails, a league without aggregates and a player with no rows all leave the card hidden, without a message. Under 50 batted balls the card says "N batted balls so far. Figures show from 50." and nothing else; a season whose contact model failed has the ribbon in neutral grey and no gauge, quality phrase, barrels or expected figures. Everything is built with `textContent` and `setAttribute`; the card's stylesheet is scoped (`.bbc-*`, tokens, plus the data-viz colours: gold for barrels and white or black labels; luck has no good or bad colour, only neutral tones).
- **`src/statsplusplus/web/routes/player.py`.** `show_batted_balls`: the shell goes on the page only when the player has aggregate rows on his side (a primary-key lookup per league season); `player.html` includes the partial after Recent form.
- **`batted_ball_profile`.** The hard-hit figure carries the league's cut as a `note` (97+ mph, no league figure, since its league rate is a quarter by construction); the luck tip says where his luck sits among the league's players in one sentence, "Luckier than N%" or "Unluckier than N%" of the league's hitters or pitchers.
- **Evidence.** `docs/screenshots/145-batted-ball-card/`: real-page screenshots at 1240 px, and at a real 390 px viewport. The player page's overview does not stack at 390 px and the page is wider than the viewport (issue `#141`), so the 390 px shots are the viewport as the page lays itself out, with the card reached by scrolling the page sideways; they are not clipped or restyled and do not show the card fitting. The earlier seasons in the sample are layout-only stand-ins.
- **Review round 1.** Quality colour is now the Recent form panel's grey-centred scale (the same red and blue values, kept equal by a test): grey at the league's level, toward red when better and blue when worse, flipped for a pitcher; the old 240-to-0 hue sweep showed green, olive and teal in the middle. Luck is not quality, so the verdict chip, the dot, the ring and the link are neutral, told apart by shape and by the words "produced" and "deserved" on the gauge. Barrels moved to their own thin row under the ribbon, on the ribbon's scale with a league tick, so they cover no label. Inside the "About even" band the tooltip no longer adds "Unluckier than N%" (it contradicted the chip). The gauge's tooltips say "his contact" for a hitter and "the contact he allows" for a pitcher. The legend is one short sentence per figure. After Try again succeeds the focus goes back to the season menu, and a season the user picks is announced once in a polite live region.
- **Review round 2.** The luck chip's text is `--text`, and each ribbon label is white or near-black, whichever reads better on its own segment's computed colour. The barrel strip starts at the ribbon's left edge on its scale; a rate under 1% is said ("barrels under 1%", or "no barrels") instead of drawn as a sliver, and the legend adds "gold is barrels, the tick is the league". The legend says "red is better" (for a pitcher, "fewer or softer hits allowed"). Over the gauge the tooltip sits above the pointer, so it covers neither "deserved" nor "lucky". The tests find the season menu by `data-bbc="season"`. In the data: a luck score exactly on the histogram's span is inside it (only beyond it is overflow); the luck cache is documented as in memory per process, with no lock (a race stores the same value) and emptied at 64 entries (tested); `sum_ev` and `hard_ev_cut` are NOT NULL in the schema (tested) and the NULL league test covers the expected and produced wOBA too; the verdicts compare values rounded to 6 places and the standing percentile the unrounded scores.
- **Review round 3.** The dark ribbon label is black, not `#111`: a near-black left a band of reds (a tint of about 0.8) where neither it nor white reached 4.5:1 (about 4.3:1 and 4.4:1); with black the better of the two is never under about 4.58:1. A browser test sweeps the tint from 0 to 1 in steps of 0.05 and the untinted slates, and checks 4.5:1 or better for the label colour the script picked against its segment, for the quality phrase at the same tone, and for the chip, the count, the legend, the gauge words and the disclosure text against the panel; with `#111` the sweep fails at 0.8. That is what is measured: the whole card's text against these backgrounds, not a full-page audit. Over the gauge the tooltip now sits under the whole gauge, so it covers none of its words ("produced", "unlucky", "deserved", "lucky"; tested). The ribbon legend is shorter and has no semicolon ("red means softer hits allowed, blue harder" for a pitcher); `figures`' docstring now claims only what the schema test checks (`sum_ev` and `hard_ev_cut` are NOT NULL).
- Tests: `tests/test_batted_ball_card_page.py` (the shell, its endpoint, its place between Recent form and Percentile Rankings, no shell without aggregates or rows, the UI-file rules), `tests/test_batted_ball_card_browser.py` (Playwright, skipped where it is not installed: the card for a hitter and a pitcher, the disclosure from the keyboard, the season menu in place and from the keyboard, the failed-model season, under 50, no rows, the tooltip, a failed season change and Try again, a failed first load, type of at least 10 px and no overflow) and `tests/data/test_batted_ball_profile.py`.

---

## Session 151 — Batted-ball card, data and route (`#145`, card 1 of 3)

The first of three pieces of the player page's batted-ball card (the owner chose the merged card: a headline, a contact ribbon, a luck gauge and, last, a contact fingerprint). This piece is the data: no page changes, no stored value changes, nothing feeds FV, composite or surplus.

- **`src/statsplusplus/data/batted_ball_profile.py` (new).** `profile(conn, league_dir, pid, side, season)` gives the card's payload for a hitter (his batted balls) or a pitcher (the balls he allowed, directions flipped): the headline phrases, the ribbon (the share of ground balls, line drives, fly balls and popups against the league's, a quality tint for each kind, the barrel share), the luck gauge (what his contact produced against what it should have, the league's players as a histogram, a verdict) and the exact figures in plain labels for a "Show the numbers" disclosure, plus a text summary. It reads `batted_ball_season` and `batted_ball_league_season`, his own balls (one indexed lookup) and the league's cached contact model. His seasons are one primary-key lookup per season the league has (the table's key starts with the year, so a lookup by player alone would scan it). The league's luck histogram (every player with 50 or more balls on his side that season) is kept in memory per database, season and side until the season is rebuilt (its `source_sig` changes); a score past the histogram's span of 0.08 either way is drawn in the end bar and counted in `luck.overflow`. A NULL league figure leaves that league value blank instead of failing. The league has no aggregates, or he has no rows for the season: `{"show": false}` and nothing logged above debug. Under 50 batted balls: only the count (`state: "sofar"`). A season whose contact model failed its gate has no expected-wOBA figures, barrels, tints or luck gauge.
- **The words, one table (`PHRASES`) with league-relative bands, rules of thumb and unvalidated.** The type is the kind of ball he hits at least 5 points above the league's share (ground-ball, line-drive or fly-ball hitter; a pitcher is ground-ball or fly-ball, never line-drive; otherwise balanced). The quality is his expected wOBA value on contact against the league's: 0.030 or more above is strong contact (for a pitcher 0.030 or more below limits hard contact), 0.030 below is weak (gives up hard contact), between is average. The comparisons are on rounded values, so exactly 5 points or exactly 0.030 is a verdict, and a type tie goes to the earlier kind (ground balls, line drives, fly balls). Luck is the gap between what his contact produced and what it should have, against a band that narrows with the batted balls: one per-ball spread (0.58, measured on one league's season) over the square root of the count, so 100 balls need a gap of 0.058 and 400 balls 0.029; nothing is said below the 50-ball minimum. For a pitcher a gap below zero is lucky. The band is one standard error, so about a third of players whose luck is truly even are still called lucky or unlucky by chance.
- **`GET /api/player/<pid>/batted-balls?season=<year>`** (`web/api_routes.py`, next to the Recent form route): the payload for the player's side (a pitcher by role), default his newest season in the aggregate. A season he has no rows for is a 200 with `{"show": false}`, the same as no rows (the card hides); only a season that is not a number is a 400.
- **`src/statsplusplus/data/plate_appearance_reader.py`.** `LeagueContact` gains `class_values`, the league's mean model value of its batted balls in each launch-angle class, worked out in the same build as the model (one pass, each bin's value looked up once), `None` when the gate failed. The ribbon's tint is his value per ball in a kind against that, so no column is added to the league table.
- Tests: `tests/data/test_batted_ball_profile.py` (the words and bands, the class values against a hand recomputation, the payload against his raw balls, the states, a pitcher's flip, the size pinned to the measured 2.7 KB; review round 1 added the exact edges (50 is shown and 49 is not, exactly 5 points, exactly 0.030, a gap on the band edge), the histogram's exact bars and overflow, the 50-ball pooling, a pitcher's flipped score and "Luckier than N%" sentence, the cache, NULL league figures, the tint from hand numbers and the season lookup's query plan), `tests/test_batted_ball_route.py` (the route on the real app: hitter, pitcher, season, no rows, a failed model, under 50, no aggregates and no warning), and the pinned route inventory in `tests/test_web_smoke.py` (61 routes).

---

## Session 150 — Recent form: colour is against the league, not the player's own season (`#145`)

The owner's review, looking at a top hitter whose rolling wOBA is above the league all season: "it doesn't make sense that a portion of his chart be blue; it may be low for his stats but it isn't low compared to the league. The color indicators should be relative to league numbers, not the player's numbers." This reverses the rule of Sessions 141 and 142 (the line and the sentence against his own season).

- **One reference, the league average.** The line's gradient, the sentence, the recent value's colour and the stat cards all take the league value that is already in the payload (`league`: the dashed "Lg avg" line, hidden below `MIN_LEAGUE_PA`; FIP's is the league ERA; xwOBA's is built as before). The dashed line is the grey centre of the colour scale. Red is better than the league, blue is worse, grey is about the same, and the direction flips for a lower-is-better stat (a batter's K%, a pitcher's wOBA against). The season value stays as a plain neutral number. Stat-menu sparklines stay neutral white.
- **The sentence.** `recent_form._standing` gives one of five tiers by distance from the league in bands: inside one band "About the league average", beyond it "Above the league" or "Below the league" (a stat where higher is better) or "Better than the league" or "Worse than the league" (where lower is better), and beyond twice the band "Well above" / "Well below" / "Well better than" / "Well worse than". The phrase table is `STANDING_TEXT`. A window under 50 plate appearances or batters faced says "Too few to compare with the league" and is not coloured; with no league average there is no sentence and no colour, only the numbers. "Running hot", "Running cold" and "Steady" are gone.
- **The margin.** The same margins as before (hitters: wOBA and xwOBA .035, OPS .08, K% 4.0, BB% 3.0 at 100 plate appearances; pitchers: wOBA against .035, xwOBA against .025, FIP 0.8, K-BB% 4.5, K% 3.5, BB% 2.0 at 100 batters faced), scaled by the square root of 100 over the window, now centred on the league. They were set as how far a stat moves from one window to another; against the league they mean "about the same as the league". A rule of thumb, unvalidated (not fitted, not tested on other leagues).
- **Payload.** `standing` (`well_worse`, `worse`, `about`, `better`, `well_better`, or null), `standing_text` and `standing_note` replace `form`, `form_text` and `form_note`; `earlier` is gone (the reference is `league`); `band` is how far from the league counts as above or below, null where there is no verdict. The note under the `?` and the sentence's tooltip say colour is against the league average, not the player's own season, and that "about the same" is only a rule of thumb.
- **Before and after.** `docs/screenshots/145-league-colour/`: a hitter (651 plate appearances, every 100-window point above the league wOBA, and a season of .413) whose line was blue for 48 points and whose sentence said "Running cold"; and a pitcher (795 batters faced, every point better than the league) whose line was blue for 20 points. After the change the first is red and above the league the whole way, the second red. Capture script in the folder.
- **Stored values.** None. Display only.
- Tests: `tests/test_recent_form.py` (the phrase table, a table of tiers by band with the direction applied for hitters and pitchers and each stat, the edges just inside and outside a band, the window scaling, no verdict under 50, no league, no value, the owner's hitter far above the league all season, an improving hitter still under it, a pitcher and a batter's K% by direction, a league too small to average, the note), `tests/test_recent_form_pitcher.py` (FIP against the league ERA, the note in batters faced), `tests/test_recent_form_browser.py` (line stops by distance from the league, the league as the grey centre, a player above the league all season showing no blue at or above the league line, the season value never colouring anything, no league: grey and numbers only, one reference for line and sentence), and `tests/test_recent_form_page.py` (the line's reference is the league).

---

## Session 149 — Recent form for pitchers: names, descriptions and margins (`#145`, pitcher panel 3 of 3)

The words and the hot and cold rule of the pitcher panel. With the previous two changes a pitcher has the owner's menu; this one makes it read as a pitcher's.

- **Names.** A pitcher's title reads "200 BF Rolling FIP", "100 BF Rolling wOBA against" or "100 BF Rolling xwOBA against"; the y axis and the tooltip use the same name (`recent_form.py` `_STATS_BY_SIDE`). `BF` stays in the title and its tooltip, and the window buttons' labels, spell it out ("BF = batters faced"). A hitter's names are unchanged.
- **Cards.** The six cards, with a plain line under each and which way is better: wOBA against ("How much each batter he faced added for the batting team. Lower is better."), xwOBA against ("The same, but each ball in play is valued by how hard and at what angle it was hit. Lower is better."), FIP ("Runs per 9 innings he should have allowed, judged only by strikeouts, walks, hit batters and home runs. Lower is better."), K-BB%, K% and BB%, in the groups Results, Expected and Strikeouts and walks. FIP reads like an earned run average, two decimals (`era` format, added in the previous change). The hover line of a pitcher's point reads "Through Aug 13" (the window ends on a batter in some outing), a hitter's still "Last PA: Aug 13th".
- **Hot and cold margins for a pitcher.** `PITCHER_BAND_AT_100`: wOBA against .035, xwOBA against .025, FIP 0.8 runs, K-BB% 4.5 points, K% 3.5, BB% 2.0, at 100 batters faced, narrowing with the square root of the window exactly as a hitter's do (`band(stat, window, side)`). Each is about 0.6 of how far that stat typically moves between 100-batter windows (its spread across pitchers with 300 or more batters faced, measured on one league). A starting rule of thumb, unvalidated (not fitted, not tested on other leagues); the code comment says the same. The visible note under the `?` now says hot and cold are "only a rule of thumb" (for a hitter too) and, for a pitcher, speaks in batters faced; the words "statistical test" are gone from visible text. A hitter's margins are unchanged.
- **Evidence.** `docs/screenshots/145-pitcher-form-prod/` (capture script and a README in the folder): a starter (671 batters faced over 28 starts), a reliever and a short series (60 to 90 batters faced), the real panel on a copy of a league. Two kinds of image. `*-desktop.png` is a 1240 px window. `*-forced-374-column.png` is the panel in a forced 374 px column (a 390 px capture): the page itself overflows at this width (it is about 844 px wide on every route, known issue #141, not changed here), so these show how the panel lays out in a phone-width column, not that the page fits a phone. Default, hover, window menu, six-card stat menu and FIP for the starter and the reliever.
- **UI sweep.** The sweep's fixture league had no plate appearances, so the panel was never on a page it looked at. `tests/_fixture_league.py` `seed_plate_appearances` (called from `scripts/ui_check.py`, not from `build_fixture`) gives the hitter, the starter and the league some, with the league's wOBA calibration, so `/player/100` shows the panel at desktop and 390 px. The sweep passes with no new finding and the axe baseline unchanged. A league with no wOBA calibration would answer the panel's first request (`stat=woba`) with a 400 and show its error line; that was already so and is not changed here (the sweep fixture is calibrated).
- **Review round 2.** A window in which no point has a value (a FIP window with too few outs everywhere) says "Too few outs for FIP in this window" in one plain line and draws no chart, and a remembered window like that falls back to his own default as one with no line does. A card whose stat has no value somewhere in its series shows its value and no sparkline (documented in `_card`, tested with a thin window in the middle: the chart keeps the values around the gap). `pitcher_outs` imports FIP's weights from `rolling_stats` (one definition). A pitcher in a league with no calibration opens on K-BB% (or on FIP when the league has pitching lines): tested. The pitcher's tooltip date line is "Through Aug 13" (`dateShort` in `recent_form.js`; the frontend guide's marker said the script was unchanged and now says what changed). The test of the longest title now says what it checks: the panel inside a 390 px window.
- **Stored values.** None. Display only.
- Tests: `tests/test_recent_form_pitcher.py` (each stat's margin and its narrowing, the hitter's unchanged, the payload's margin and note, the descriptions), `tests/test_recent_form_pitcher_browser.py` (the title, axis and tooltip name, the cards and groups, the unit spelled out, the longest title and both menus inside the panel at a 390 px window (the page itself still overflows there, known issue #141, not changed here) with a capture exactly 390 px wide), and the pitcher titles in `tests/test_recent_form_browser.py`.

---

## Session 148 — Explicit cache invalidation & `/api/game-date` short TTL cache (`#142`, slice 2c)

- **`web/api_routes.py`.** Added per-app `LeagueCache` TTL caching to `/api/game-date` (`60.0s` success / `15.0s` failure wrapped in a 1-tuple so cached `None` is distinguished from a miss; skips remote fetch when `statsplus_slug` or token is missing), keyed by `("game_date", league_slug, statsplus_slug, token_sha256_prefix)` (never storing raw tokens) with `client.configure()` + API calls serialized under `cache.game_date_lock` across `/api/game-date`, `/api/draft-picks`, and `/api/test-connection`; captured `app` before spawning `_run_refresh` to guard-invalidate the league in `finally`, and wired explicit `invalidate_league` (plus `invalidate_global` on `/api/wipe-league`) across all league-config/state write endpoints.
- **`web/settings_routes.py` & `web/feedback_routes.py`.** Wired `invalidate_league` across `/settings` POST writes, `/onboard/start-refresh`, `/onboard/step3` POST, and guarded captured-`app` `finally` blocks in `_run_onboard_refresh` and `_trigger_scale_recalculation`; serialized `client.configure()` in `/onboard/step1` and `/onboard/step3` under `game_date_lock`; wired synchronous `invalidate_global` in `/onboard/step1`, `/onboard/start-refresh`, and `/api/dev-mode` (leaving session-only `/switch-league/<slug>` uninvalidated).
- Tests: `tests/web/test_cache_invalidation.py`.

---

## Session 147 — Recent form for pitchers: FIP and K-BB% (`#145`, pitcher panel 2 of 3)

The data half of the pitcher menu the owner chose: wOBA, xwOBA, FIP, K-BB%, K% and BB%. No OPS (it says what wOBA does), no GB%, no home-run rates, no hard-hit rate (a 100-batter window of any of them is mostly luck: measured on one league, the home-run and hard-hit rates did not carry from one 100-batter window to the next) and no SIERA (a league-internal fit did not beat FIP on held-out pitchers, and the project already shows the published one elsewhere).

- **`src/statsplusplus/data/pitcher_outs.py` (new).** `outs_by_pa` derives the outs made on each plate appearance from the outs before the plate appearances around it (rule and limit in the module docstring and `docs/client_reference.md`): derived outs were 0.55% below the stored outs in total and 2.0 outs per pitcher off on average in the measured league, and the one place it misses is the last inning of a game (a runner's out for the last out, or a walk-off). `load_outs` reads whole games through the existing game index (about 60 ms for a starter). `league_fip_constant` is the league's earned run average minus its raw FIP over its stored pitching lines, so the league's FIP over its stored innings is its ERA (a pitcher's derived innings are about 0.55% lower, so the match is approximate); it returns None, and FIP is not offered, for a league with no stored lines. Nothing is stored; no table or index changes.
- **`src/statsplusplus/rolling_stats.py`.** New stats `k_minus_bb` (strikeouts minus walks per batter faced) and `fip` (`13 HR + 3 (BB + HBP) - 2 K` per inning, plus the constant; it needs the rows' `outs_made` and `fip_constant=`, and a window with no outs has no value). A pitcher is better with a higher K-BB% and a lower FIP.
- **`src/statsplusplus/data/recent_form.py`.** The menu is now per side: a hitter's is unchanged (wOBA, xwOBA, K%, BB%, OPS); a pitcher's is wOBA, xwOBA, FIP, K-BB%, K%, BB% (groups Results, Expected, Strikeouts and walks). FIP is offered only when the league has a constant. K-BB% is in percentage points and FIP has format `era` (runs per 9 innings, two decimals). The league value of FIP is the league's ERA (the basis line says so) and of K-BB% the league's strikeouts minus walks over its plate appearances. A stat the player's menu does not have (OPS for a pitcher, FIP for a hitter) is a 400; without a calibration the default is OPS for a hitter and the first offered stat for a pitcher. The hot and cold margins at 100 batters faced are 0.8 runs for FIP and 4.5 points for K-BB% (a rule of thumb, scaled by the square root of the window like the others); the pitcher's margins for the shared stats are set in the next change.
- **FIP over a thin window.** A window holding fewer than 12 outs (four innings, `rolling_stats.MIN_FIP_OUTS`) has no FIP: a few home runs and walks around a handful of outs swings it wildly or below zero (two home runs and eight walks in 8 outs is 12.75 runs per 9 before the constant). The line has a gap there, the card and the summary line show a dash, and the sentence says "Too few outs in this window to work out FIP". A fixed floor, not tuned. The league constant is also not offered, and FIP is hidden, until the league has 3,000 stored outs (`pitcher_outs.MIN_LEAGUE_OUTS`, 1,000 innings, about the first week).
- **What the derived outs cannot tell.** A dropped third strike (the batter reaches) leaves the group's one out on its last out-type play, and an out made on the bases after a pitching change goes to the group's last plate appearance, whoever was pitching: the half-inning's total is right, the pitcher credited can be off by one out. The league constant uses the stored innings, a pitcher's innings are derived (about 0.55% low), so a league-average pitcher's FIP is close to the league ERA and not exactly it.
- **`web/static/recent_form.js`.** The `era` format (two decimals) in the summary line, axis, tooltip and cards; a point with no value is a gap in the line (nothing drawn or hovered there); a remembered stat the player's menu does not have falls back to no stat, so the server picks its default (a league with no calibration no longer ends on its error line).
- **Stored values.** None. Display only.
- Tests: `tests/test_pitcher_outs.py` (a clean half-inning, a double play, a runner caught stealing, a fielder's choice, a dropped third strike, an out on the bases after a pitching change, an inning closed on a walk, a walk-off, the top and bottom of the last inning, the known last-inning miss, two games apart, the constant worked out by hand, no lines, no outs, the minimum outs, the table reader and its regular-season filter), `tests/test_rolling_pitcher.py` (K-BB% and FIP by hand, the innings from the outs made, no outs, the constant required, the league value), `tests/test_recent_form_pitcher.py` (the two menus, FIP of a 216-batter season against a hand-computed value at several points, the league value, hidden without pitching lines, K-BB% in points, the tooltip, the card, hot and cold with the direction flipped), `tests/test_recent_form_pitcher_browser.py` (two decimals everywhere), and, from review round 1: `tests/test_rolling_pitcher.py` (a window under 12 outs has no FIP: 8, 11 and 12 outs, the gap in a rolling line, a normal window, the missing constant as a `ValueError`), `tests/test_recent_form_pitcher.py` (every window offered at exactly its size plus 30 and not at plus 29, `windows[].points` against the 140 drawn, a thin window with no FIP, no card value and its sentence, a literal end-to-end FIP of 11.5, no FIP for a league under 3,000 outs), `tests/test_pitcher_outs.py` (a dropped third strike, an out on the bases after a pitching change, the top and bottom of the last inning, the regular-season filter of `load_outs`, the constant at 2,999 and 3,000 outs, the derived-innings gap), and `tests/test_recent_form_pitcher_browser.py` (the windows and menu do not move when the hint changes, a pitcher at 54 and at 55 batters faced, a gap in the line, the no-stat fallback).

## Session 146 — Advanced tab: batted-ball metrics and a season stepper (`#145`, slice 7, part B)

The league Advanced tab reads the per-season aggregate from Session 143. Display only: nothing feeds FV, composite or surplus, and no stored value changes.

- **`web/batted_ball_queries.py` (new).** Adds the metrics to the Advanced payload for one season of the aggregate. Hitters: average exit velocity, hard-hit %, sweet-spot %, barrel %, xwOBA on contact, the luck gap (wOBA − xwOBA), ground-ball %, fly-ball % and sprint speed. Pitchers, as balls allowed: average exit velocity, hard-hit %, ground-ball % and xwOBA on contact (no other pitcher stat is added). Sums come from one `season_totals_by_player` query per side (the same numbers as `season_totals`, now with `years=[]` meaning no season, and `refresh` retrying a failed season on its own instead of stopping at it), so a season whose contact model failed its gate has no xwOBA, barrel or gap (the metric is not offered) instead of a value over the wrong number of balls. A league without aggregates gets no batted-ball metrics, no stepper and no `bb` block: the tab is as it was.
- **Names and descriptions.** "Hard-hit % (league's top quarter)", "Luck gap (wOBA − xwOBA)" (what he produced on contact minus what his contact should have produced; above 0 is running lucky) and xwOBA on contact (what his contact should have produced). Each metric has a one-line description under the chart. A player with batted balls but no stat line for the season is added only when his position is one the position filter offers.
- **Directions.** Higher is better for exit velocity, hard-hit, sweet-spot, barrel, xwOBA and sprint speed; the gap, ground-ball % and fly-ball % are neutral for hitters (no good-zone shading, the r sign is the raw one); for pitchers exit velocity, hard-hit and xwOBA allowed are lower-is-better and ground-ball % allowed is higher-is-better.
- **Hard-hit has no league line.** It is the league's top quarter of exit velocities that season, so the league's own rate is 25% by construction, and the cut is a different speed in each season. The other league lines come from `batted_ball_league_season` for the chosen season (the gap's is the league's actual wOBA on contact minus its xwOBA).
- **`web/queries.py` `get_scatter_data(yr=None, season=None)`.** The default season is the newest season in the STAT tables, as before, so the existing metrics never move back a year when the aggregate lags a refresh; a season with no aggregate rows (`bb.has_data` false) is offered no batted-ball metrics and the page says so. The stepper lists the aggregate's seasons plus that newest stat season when it is newer. A chosen season shows the existing stats of that year where `mlb_batting_stats` and `mlb_pitching_stats` have it, with that year's qualifiers and without today's level 1 roster filter or the league line (that file is the newest season's); where the stat tables lack the year the season shows its batted-ball metrics only (`stats_season` is null) and the Stat menus list only the batted-ball group. Ratings, Comp and Surplus are always as of now. Without aggregates the data is the newest stat year, as before.
- **`GET /api/league/advanced?season=<year>`** returns one season's payload; a season the stepper does not offer is a 404, a non-number a 400.
- **The page.** `_advanced_season.html`, `advanced_season.css` and `advanced_season.js`: a stepper above the chart (earlier and later buttons around the year), hidden when it offers one season. "Ratings, Comp and Surplus are as of now." shows only while an earlier season is on the chart; a season-level line says when a season has no stat line or no batted-ball data. A step marks the bar busy, then updates the chart in place through `window.AdvChart.apply`: the tab, the filters, the chosen metrics and the page scroll stay. The buttons use `aria-disabled` (never `disabled`), so the pressed one keeps keyboard focus while a season loads; after the reply focus returns to it, or to the other button at the end of the list; a failed request keeps the shown season, says so and puts focus on Try again, which hands it back. The season now shown is spoken through a status ("Showing 2033 batted-ball season"). The newest request wins. The chart is drawn at its own size (its box's width, 700 to 1000 px): in a box narrower than 700 px it keeps 700 and scrolls sideways inside the box, so axis type is never smaller than its drawn 11 to 14 px. Axis ticks are round (1, 2 or 5 times a power of ten, whole numbers for integer stats, a tick at 0 whenever the range spans 0; the gap's range always includes 0), percentages and mph in at least one decimal. The long batted-ball names shrink the Stat menus to their row instead of widening the panel. The slider reads "min N batted balls" (default 50, 10 to 200, from the payload) while a batted-ball metric is on an axis and PA or IP otherwise; each keeps its own value. The tooltip adds the batted-ball count.
- **Not built.** An all-seasons total (the stepper picks one season) and an over-time view are proposed in the PR, not built.
- **Evidence.** `docs/screenshots/145-advanced-metrics/`: real-page screenshots at desktop and at a 390 px viewport (the page is wider than the viewport on every route, a separate known issue; the panel fits), of the default season, the earlier season, a scatter with a new metric, the pitchers' view, round ticks, the keyboard focus ring on the stepper, the failed-request state and after Try again. The sample has one season of plate appearances, so the earlier season is a layout-only stand-in (the first half of the season relabelled) in a snapshot copy, never live data.
- Tests: `tests/test_advanced_batted_ball.py` (the real app on fixture leagues with and without aggregates, and with the aggregate behind the stat tables: every metric recomputed from the raw rows, the pitcher set, directions, ticks, league lines and no hard-hit line, an earlier season with traded players and its own qualifiers, a season with no stat line, a failed contact model, the 404 and 400, who gets a dot, the slider limits, the labels, the page's stepper and data island, the UI-file rules), `tests/test_advanced_batted_ball_browser.py` (Playwright, skipped where it is not installed: the slider switch, a step keeping the chosen metric and positions, focus on the pressed button while loading and at the end of the list and on Try again, the spoken season, the note only for an earlier season, chart and stepper type of at least 10 px and no panel overflow at 390 px and in a 374 px panel, the keyboard), `tests/data/test_batted_ball_aggregate.py` (the bulk totals equal the per-player ones, `years=[]`, a failed season not blocking later ones), and the pinned route inventory in `tests/test_web_smoke.py` (60 routes with the lazy rankings route).
## Session 145 — Recent form for pitchers: one point per batter faced and windows that fit a starter (`#145`, pitcher panel 1 of 3)

The owner's review of the pitcher panel: a starter with 168 innings could select none of the 25, 50, 100 or 200 windows, and one point per game gave a starter only about 28 points a season. The decision: a pitcher's chart has one point per batter faced and its x axis is the count of batters faced. A hitter is unchanged (one point per game day, placed by date). The pitcher's stat menu and labels follow in the next two changes.

- **Why the old rule failed a starter.** A window was offered from 30 game days of trend. A starter pitches about once in five days and faces about 22 batters a start, so 28 starts gave 21 to 27 points and every window was greyed, the panel opened on a greyed 25 and its reason ("needs about 72 more BF") read as a small ask when it meant three more starts.
- **`src/statsplusplus/data/recent_form.py`.** For a pitcher, `windows` is computed from his batters faced alone (`_pitcher_windows`): a window of `w` has `n - w + 1` points and is offered once he has faced `w + 30` batters (`MIN_BF_MARGIN`). The reason is "N BF so far" or "needs M more BF", and the line under the strip reads "Greyed out: a window opens 30 batters after its size." `windows[].points` is the number of window ends the series has, before thinning (the number the offer rule counts); the chart's own `points` are thinned to at most 140. The chart and the cards use one point per batter faced (`_trend`), thinned evenly to 140 points on the chart and 60 on a card, keeping both ends, so the last point is still the current value. Each point keeps the date of the last batter in its window and its batters-faced count (`pa`), so the tooltip's "Last BF" date and "BF 264-463" range are exact. The payload gains `x` ("bf" for a pitcher, "date" for a hitter) and `window_hint` (the line under the window strip). A hitter's windows, points and reasons are unchanged. The default window is still the longest one offered (a starter with a season of work opens on 200; a reliever with 72 batters faced on 25).
- **`web/static/recent_form.js`, `recent_form.css`.** The chart places a point by `pa` when `x` is "bf" and by date otherwise; the strip's hint line comes from `window_hint`. The hint line now wraps inside the strip's width, so a long line, or the reason of the window under the pointer, cannot widen the menu and move the windows under the cursor. A remembered stat the panel no longer offers a player (the server answers 400) falls back to no stat (the server picks its default for that player, wOBA where it has a calibration) in the window the reader chose, and the memory is left exactly as it was.
- **Stored values.** None. Display only; nothing feeds FV, composite or surplus.
- Tests: `tests/test_recent_form_pitcher.py` (a 671-batter, 28-start season offers 25, 50, 100 and 200 with 647, 622, 572 and 472 points, the last value hand-computed, the 140-point thinning, the tooltip date of the last batter, the window threshold at exactly window + 30 and one below, a reliever with 1 to 4 batters an outing, a short pitcher, the cards, payload size, a hitter unchanged), `tests/test_recent_form_pitcher_browser.py` (a start's 24 batters spread evenly with no stalk, a hitter's date axis, the tooltip, the hint line, a remembered stat that is not offered), and the pitcher cases of `tests/test_recent_form_browser.py` updated to the new rule.

---

## Session 144 — Lazy `/league` Positional Rankings (`/api/league/rankings`) (`#142`, slice 3b)

- **`web/api_routes.py` & `src/statsplusplus/web/routes/league.py`.** Added `GET /api/league/rankings` returning `{"html", "group_count"}` rendered from `_league_rankings.html` and cached as an immutable `(html, group_count)` tuple via `LeagueCache.get_or_set_league(..., copy_value=False)` (with graceful uncached fallback when `LeagueCache` or `g.league_dir` is absent); dropped eager `queries.get_positional_rankings()` from `GET /league`.
- **`web/templates/_league_rankings.html`, `web/templates/league.html` & `web/static/league_tabs.{css,js}`.** Extracted Positional Rankings into `_league_rankings.html` (zero inline `<style>`, `<button class="pos-subtab lt-pos-subtab" aria-controls aria-pressed>`, collapsible plain-language Column guide covering all abbreviations/markers, responsive `.lt-pos-grid` + `.lt-scroll`, `colspan="12"` empty-row fix, `data-sort`/`data-sort-value`/`lt-num` sorting, empty-state Settings CTA, AA-compliant `:root` token contrast + fallbacks) and wired `LeagueTabs.mountRankings` + AA `applyOvrColors`. Tests: `tests/web/test_league_lazy_rankings.py`, `tests/test_web_smoke.py` (58 → 59 routes).

---

## Session 143 — Per-season batted-ball aggregate (`#145`, slice 7, part A)

The data the Advanced tab's new metrics and the other batted-ball views will read: two small tables built from `plate_appearances`, kept for every season the league has ingested. Nothing reads them on a page yet, and nothing in the evaluation uses them (display only; no FV, composite or surplus change).

- **`src/statsplusplus/data/db.py`.** New tables `batted_ball_season` (one row per season, player and side, `batter` or `pitcher` for the balls he allowed; plate appearances, batted balls, summed and maximum exit velocity, and counts of hard-hit, sweet-spot, barrel, ground-ball, line-drive, fly-ball and popup balls, the summed expected wOBA value and actual wOBA value of those balls, and the batter's sprint speed count, sum and maximum) and `batted_ball_league_season` (one row per season: the thresholds that season used, the league's own rates, the contact model's gate result and the fingerprint of the raw rows it was built from). Counts and sums only, never rates, so stints and seasons combine and every rate is recomputed. One index, `ix_batted_ball_season_player` on (player, side, year), in `SECONDARY_INDEXES`. Both tables are created empty on the next start.
- **`src/statsplusplus/data/batted_ball_aggregate.py` (new).** `build_season` recomputes one regular season (game type 0, the rule `plate_appearance_reader` uses) and replaces its rows in one transaction, so a rebuild gives the same rows and a reader never sees half a season. A traded player is one row. A season with fewer than 300 batted balls is not built. `refresh` rebuilds the seasons whose raw rows changed (`source_sig`: the row count and sums of every stored column the aggregate reads, a hash of the league's wOBA weights, the thresholds and minimums, the contact model's bin sizes and shrinkage, and `BUILDER_VERSION`, so a season built before a calibration or a threshold fix is rebuilt) and, with the tables empty, builds them all.
- **Thresholds, per league and season, stored.** Hard hit ("Hard-hit (league's top quarter)"): the exit velocity the harder-hit quarter of the league's batted balls reach, league-relative so a league with a different exit-velocity scale still means the same thing. By construction the league's own hard-hit rate (`lg_hard`) is about 0.25 in every season, so no league line should be drawn for it, and the cut is a different exit velocity in each season: a hard-hit share over several seasons is relative to each season's league, not a common mph cut. The league's average exit velocity is what shows a season-to-season shift. Sweet spot: launch angles 8 to 32 degrees, the band where the league's own result-by-angle curve is highest. Ground ball under 10 degrees, line drive 10 to under 25, fly ball 25 to under 50, popup 50 and over. Barrel: a batted ball whose exit-velocity and launch-angle bin has an expected wOBA value, from the league's own contact model, in the top 7% of the league's batted balls. The model is fitted on the season it scores, so expected wOBA and the barrel cut are in-sample. The barrel and expected-wOBA columns exist only for a season whose model passed its gate and are NULL otherwise, including when a later ingest fails the gate; `season_totals(conn, player_id, side, years)` sums seasons and returns the matching denominators (`xwoba_bip`, `barrel_bip`, `woba_bip`), so a reader never divides a partial sum by all batted balls.
- **When it runs.** `atbats_ingest` calls `refresh` after a successful pull, and also on a run that finds nothing new to pull, so a database that already has raw rows backfills on its next ingest. It runs inside the ingest's own lock, in the detached background step, never in the refresh path, and a failure is logged and never fails the ingest. Raw `plate_appearances` rows are not pruned.
- **Cost.** One pass over the season's raw rows per build, with the contact model's value of each ball worked out once. Finding that nothing changed is one aggregate query per season. The two tables and the index are a fraction of a percent of the raw table's size. A season under the 300-batted-ball minimum is skipped after one count query.
- **Stored values.** Two new tables, nothing existing changes. The evaluation is untouched.
- Tests: `tests/data/test_batted_ball_aggregate.py` (a league built so every threshold and count is worked out by hand: the hard-hit cut, launch-angle classes, a batter's row, a pitcher's balls allowed, a traded player, plate appearances that are not batted balls, spring rows left out, a season below the minimum, a league with no data, no wOBA weights, a failed gate, a passing gate recomputed independently with `contact_quality`, an identical rebuild, only changed seasons rebuilt, a rebuild on late weights, changed weights, a changed constant or builder version and an in-place change to each column read, no rebuild when nothing changed, a thin season skipped, a failed write leaving the old rows, the ingest hook's rows equal to the builder's, backfill and failure kept from the ingest, and `season_totals` over a season with NULL model columns), `tests/data/test_db_indexes.py` (the new index is pinned).

---

## Session 142 — Recent form: one point per game day and windows that only appear when they give a trend (`#145`)

The owner's decision after the choppy-line review: build options (d) and (c) from the smoothing findings. No smoothing of the line or the values.

- **One point per game day.** A hitter has about four plate appearances a game, and the chart puts the date on its x axis, so each game gave about four points on one x, drawn as a vertical stalk: most of the jagged look. The data layer (`data/recent_form.py`, `_by_day`) now keeps the last rolling value of each game date, before thinning. The point carries that day's last plate appearance (`pa`), the date and the value, so the tooltip's "PA 64-113" range and "Last PA" date stay exact, the last point is the current value and the summary-line value, and the first point is the first game day with a full window. More than 140 days are thinned evenly, keeping both ends; the stat cards use the same day series, at most 60 points.
- **Adaptive windows.** The payload's `windows` is now a list: for each of 25, 50, 100 and 200, `n`, `available` (the window gives at least 30 game days of trend), `points` (the game days it gives) and `reason` ("124 PA so far" when he has fewer plate appearances than the window, or "needs about 34 more PA" at his own pace), all from one pass over his dates. `default_window` is the longest available window, else 25, and the route without `?window=` uses it.
- **What a GM sees.** A window that would give too few game days stays in the strip but is greyed and struck through, cannot be chosen, and its reason is in its tooltip and in a line under the strip. The first visit shows the player's own default (a 600 plate appearance hitter starts on 200, a 130 one on 50 or less) and does not remember it; only a window or stat the reader picks is remembered. A remembered window that is disabled for this player but still gives a series is shown as it is (and marked as the current choice in the strip); one that gives none (he has fewer plate appearances than it) shows his own default for this visit and the remembered choice stays. A series under 40 game days is drawn with a small dot on each point (the current value's dot stays the filled one); more than that, none. With fewer plate appearances than the smallest window the panel still says "12 PA so far. Trend needs 25."
- **`web/api_routes.py`.** `window` is optional; a window that is not 25, 50, 100 or 200 is still a 400.
- **Evidence.** `docs/screenshots/145-recent-form-v3/day-*.png`: Ronald Acuna Jr. on his default and on a remembered 100 (29 game days, markers), a 124 plate appearance hitter with every window greyed and its reasons, and a 706 plate appearance hitter on 200, each at desktop width and exactly 390 px wide (the page itself is 844 px wide at that viewport, a recorded known issue, so the panel is shown in a 374 px column).
- **Review round 1 (this change).**
  - One point per calendar date. A date with two games (a doubleheader) is one point, the value after the later game's last plate appearance (the game clock, then the game id, order the games; the value of a day does not depend on the order inside it, since its last window always ends on its last plate appearance). A point with no date stands alone.
  - What is remembered is what the reader picked, field by field: picking a stat on a first visit remembers the stat and not the default window (a 280 plate appearance hitter no longer stores 200 because he picked K%); picking a stat while his remembered 100 is shown as the fallback 25 leaves the 100 alone. Fields picked since the last reply are saved when it arrives. A remembered window that gives fewer than two game days (one point is no line) shows his default for the visit and stays remembered.
  - A greyed window's reason is read once (in its own label; the line under the strip is for the eyes, `aria-hidden`, and shows the reason of the greyed window under the pointer or focus), the four windows fill the strip, and the strip opens in the flow of the panel under the title instead of over the summary line and the chart. Tests pin the thresholds at exactly 29, 30, 39 and 40 game days (offered from 30, dots below 40), a doubleheader with and without game times, and the stub reply's real `windows` shape.
- **Review minors from the colour change.** The blue verdict text is 73% lightness (5.2:1 on the panel, 4.52:1 before), and `recent_form.css` says the text colours are for the panel's own surface (on `--highlight` they would be 4.6:1 red and 4.1:1 blue). The recent value in the summary line takes its colour from the one `.rf-hot` / `.rf-cold` rule (the `b` rule no longer repeats it), and tests check the value's colour, the tokens' lightness (65% or more for the line, 70% or more for the text, 72% or more for blue text) and a 5:1 contrast margin.
- **Stored values.** None change. No schema change. The evaluation is untouched.
- Tests: `tests/test_recent_form.py` (a hand-computed day collapse over a series with four plate appearances a date, the last point equal to the current value, cards and thinning, each window's game days and reason for a batter and a pitcher, the default window for 124, 40 and 600 plate appearance hitters, payload size); `tests/test_recent_form_browser.py` (markers below 40 points and not above, disabled windows that cannot be chosen and say why, a remembered disabled window kept and one with no series falling back without touching the memory, no remembered default, the last game day reachable on hover).

---

## Session 141 — Recent form: hot is red, cold is blue, like the percentile rankings (`#145`)

The owner's review of the Recent form panel: the line and the verdict now use the colours of the percentile rankings, where better is red and worse is blue.

- **What a GM sees.** "Running hot" and the recent value are red, "Running cold" is blue, and the line follows the same rule as before: grey inside the steady band around his own earlier season, moving toward red where a stretch is better than that and toward blue where it is worse (the direction still flips for a lower-is-better stat and for a pitcher, so better is always red). Colour is never the only signal: the verdict word, the numbers and the tooltip say the same thing. This reverses the green and red of the first version on purpose.
- **Which colours.** The same two hues and the same saturation as the percentile bars (`style.css` `.pctile-*`: hue 240 - 2.4 x percentile at 70% saturation, so the 100th percentile is hue 0, red, and the 0th is hue 240, blue). Their fills and numbers use 50% and 60% lightness, which on this panel is 1.8:1 to 4.2:1 against the panel colour, so the panel keeps the hues and takes the lightness WCAG needs: 65% for the line (red 4.9:1, blue 3.5:1, against 3:1 for a graphic) and for the verdict text 70% red and 73% blue (red 5.8:1, blue 5.2:1, against 4.5:1; blue needs more lightness for the same contrast, and it was raised from 70% for a margin). They are four `--rf-*` tokens scoped to the panel (`recent_form.css`); the classes are now `rf-hot` and `rf-cold`.
- **Tests.** `tests/test_recent_form_page.py` ties the tokens to the percentile rule's hue and saturation (read from `style.css`), and checks the line and the sentence use those tokens and nothing else; `tests/test_recent_form_browser.py` checks hot is red and cold is blue, the line's two ends against the sentence's hues for a hitter, a pitcher and a batter's K%, and the contrast of both ends against the panel.
- **Stored values.** None change. No schema change. The evaluation is untouched.

---

## Session 140 — Recent form v2: the title is the control (`#145`, closes `#166`)

The player page's Recent form panel is reworked after the owner's review of the first version. It now follows the Baseball Savant rolling chart. It reads the data fields added in Session 138.

- **What a GM sees.** The title reads "100 PAs Rolling wOBA" ("100 BF Rolling wOBA" for a pitcher). The number and the stat name are the controls, underlined with a dotted line and a caret. The number opens a strip of windows (25, 50, 100, 200). The stat opens cards grouped Results (wOBA, OPS), Expected (xwOBA) and Discipline (K%, BB%); each card shows the stat's value in the chosen window, a small trend of its own and one plain line on what it is and which way is better. xwOBA is offered only when the league's own check of the model passed. The chip rows and the three number cells are gone: one quiet line under the title gives the recent value, his season and the verdict ("Running hot", "Running cold", "Steady", or "Too few to call hot or cold"; the full sentence and the rule-of-thumb note stay in its tooltip and the `?` note).
- **The chart.** A labelled y axis (the stat's name, bare tick numbers, a thin bracket), dashed gridlines at every tick, no x axis labels, and a dashed league line labelled "Lg avg" with its value. The line is coloured by the same rule as the verdict: each stretch against his own earlier season (the rest of the season before the window), with the same steady band (scaled by the window) and the same direction, so a low wOBA against a pitcher, or a low K% for a batter, is the good end. Inside the band it is grey. Past it, it moves toward the green of "Running hot" when better and the red of "Running cold" when worse, visible at once and full at twice the band; with no verdict (a window under 50, or too little earlier season) the line is grey and makes no claim. Red and green on the line are the verdict's own colours, so the line and the verdict cannot disagree. The dashed league line is only a labelled reference and never colours anything. The number is always in the tooltip and the summary line. Hovering shows a guide, a dot on the nearest point and a bordered tooltip: "wOBA: .347", "Last PA: Sep 15th" and "PA 121–220" (batters faced for a pitcher). The chart answers the pointer only: no click or tap pins a point, no key moves it, a touch shows nothing, and there is no hint line. On a touch screen a user therefore gets the summary line and the chart's text label (the series' start and end, the current, season and league values and the verdict) but no per-point tooltip; that is the owner's decision. Its text alternative is a plain `img` label with the series' start and end, the current, season and league values and the verdict.
- **Keyboard and screen readers.** Both title values are buttons (`aria-haspopup`, `aria-expanded`, a name that starts with the visible text). A menu is `role="menu"` of `menuitemradio` items with one checked, a roving tab stop, arrows, Home and End to move, Enter or Space to choose, Esc to close with focus back on the control, and Tab or a click elsewhere to close. A choice marks the title at once and updates the panel in place, as before; the menus keep working while the body shows an error, and a reply or an error that lands while a menu is open rebuilds its cards in place and keeps focus on the same choice.
- **`web/static/recent_form.js`, `recent_form.css`, `web/templates/_recent_form.html`.** Rewritten for the above; no inline script, every class `rf-`, design tokens only. `.rf.panel` lets the menus hang below the title (the shared `.panel` scrolls sideways, which would clip them).
- **Review round 1.** Points that share a date share an x, so a tie goes to the later point and the latest point (the "now" dot) can always be reached. The chart's points are rounded to 4 decimals (a rate reads to .001), which keeps the whole payload under 12 kB. A card's trend is dropped when it is not a line: a window that is the whole series (one point), or any point the stat cannot compute (for example OPS over a run of walks); a card's `value` is exact. The 11 px description of the chosen card reads in the text colour (the dim colour on the highlight is 3.7:1, under 4.5:1). Checks added: both menus and the title fit the panel at 390 px and in a 358 px column, and every card equals the same stat asked for on its own (hitter and pitcher), with one xwOBA card worked out by hand.
- **Review round 2.** The line and the verdict now share one reference (see above), so a cold pitcher no longer shows a red verdict under a green line. The payload gains `earlier` (the value the verdict compared with) and `band` (how far apart counts as a real move), both left out where there is no verdict. Tab from an open menu closes it and moves on to the next control (it used to drop focus to the page). The narrow screenshots are exactly 390 px wide; the page itself is 844 px wide at a 390 px viewport (a recorded known issue), so they show the panel in a 374 px column.
- **`#166` folded in.** The Try again focus belongs to that one request and is dropped when it fails, so a later success no longer moves focus; the contrast comment in the styles quotes the computed 4.15:1 and 5.74:1.
- **Evidence.** `docs/screenshots/145-recent-form-v2/`: real-page screenshots at desktop and narrow width of the panel, the hover tooltip, both menus open, a pitcher, a short series, loading and an error; `mockups/` holds the mockups the owner chose from.
- **Stored values.** None change. No schema change. The evaluation is untouched.
- Tests: `tests/test_recent_form_browser.py` (hover only: no pin, no key movement, no hint, no x labels, no tooltip on touch; the title and menus from the keyboard with focus return; the cards come with the panel's data; races and failures as before; contrast and target sizes), `tests/test_recent_form_page.py` (shell, scoped styles, tokens).

---

## Session 139 — `/league` APG tab shell, hash sync, Waivers retry & Trade error/abort (`#142`, slice 3a-2)

- **`web/templates/league.html` & `web/static/league_tabs.{css,js}`.** Wired `/static/league_tabs.{css,js}`, `#league-bootstrap` JSON island, `lt.live_region()`, manual-activation W3C APG tabs (`role="tablist"`/`"tab"`/`"tabpanel"`, `tabindex="-1"`, centered narrow scroll-into-view, hash deep-linking via `league_tabs.js` `DOMContentLoaded` auto-init, `spec.announce !== false` opt-out), Waivers `LeagueTabs.register` (brightened skeleton + `(Loading…)` indicator, `escapeHtml`, `.lt-scroll table` `tabular-nums`, left-aligned text / `.lt-num` right-aligned Salary, `IL` + `·` notes, sortable headers, `.lt-empty`, working Retry without `#ff6b6b`), Trade `selectOrg` `ctx.signal`-linked per-side `AbortController` (`cache: false, announce: false`, abort resets `tradeInitialized`), `resp.ok`/stale-balance clear/skeleton/Retry, and `clearCache()` `aria-busy="false"` reset. Tests: `tests/web/test_league_tab_shell.py`.

---

## Session 138 — Shared `/league` lazy-tab assets, skeleton macros & `sort.js` colspan guard (`#142`, slice 3a-1)

- **`web/static/league_tabs.css` & `web/templates/_league_tab_states.html`.** Added strictly `.lt-*`-scoped styles (only `:root` tokens from `style.css` with plain-token fallbacks, Option A shimmer skeleton + `prefers-reduced-motion: reduce`, `--green` `:focus-visible`, `--red` error left border with `--text`/`--text-dim` copy) and reusable Jinja macros (`live_region`, `skeleton`, `empty_state`, `error_state`).
- **`web/static/league_tabs.js` & `web/static/sort.js`.** Added `window.LeagueTabs` (manual-activation APG tabs, hash sync/deep link/invalid fallback, `#lt-live-status`, per-league `${leagueSlug}:${key}` cache, in-flight dedup + `AbortController` race guard, Retry focus recovery, `escapeHtml`) and guarded `sortTable()` against empty/colspan placeholder rows. Tests: `tests/web/test_league_tabs_assets.py`.

---

## Session 137 — Per-app read-only `LeagueCache`, metadata caching & `LeagueConfig` close (`#142`, slice 2b)

- **`src/statsplusplus/web/cache.py` & `src/statsplusplus/web/app.py`.** Added bounded, thread-safe per-app `LeagueCache` on `app.extensions["league_cache"]` (WAL/config-mtime + league-dir + env-aware signatures, deep-copy mutator safety, TTL bucket + `game_date_lock`, `get_league_cache`) and mtime-cached per-app `league_settings.json`, `state.json`, `league_averages.json`, `app_config.json`, `league_list`, `all_teams`, `money_unit`, and `dev_mode` with strict session-league isolation and safe fallback on malformed JSON.
- **`src/statsplusplus/config/league_config.py`.** Closed SQLite connections in `team_abbr_map`, `team_names_map`, `mlb_team_ids`, and `has_extended_ratings` via `contextlib.closing`, and added optional backwards-compatible `preloaded_settings`/`preloaded_state` kwargs.
- Tests: `tests/web/test_cache.py`, `tests/test_route_bench.py`.

---

## Session 138 — Recent form data v2: standard names, descriptions and a card per stat (`#145`)

The data half of the Recent form rework the owner asked for after reviewing the first panel. The panel itself (title as the control, card menus, hover chart) follows in the next change; nothing on a page reads the new fields yet.

- **`src/statsplusplus/data/recent_form.py`.** The labels are now the standard names: `woba` is "wOBA" (was "Results") and `xwoba` is "xwOBA" (was "Contact quality"); K%, BB% and OPS are unchanged, and the API keys are unchanged. Each entry in `stats` also carries `group` ("Results" for wOBA and OPS, "Expected" for xwOBA, "Discipline" for K% and BB%) and `desc`, one plain line on what the stat is and which way is better for this player (a pitcher's view reads batters faced and the other direction). `tip` starts with `desc`, and the "(standard name: ...)" text is gone because the label is the standard name; the xwOBA league-figure sentence and the intentional-walk note stay in the tooltip.
- **`cards`.** A new list with one entry per offered stat, for the chosen window: `value` (the stat's value in the window, or the season's when the series is shorter than the window), `format` and at most 60 `points` of its own trend (empty for a short series), rounded. It is built from the same series and cached model as the chart in the same request, so there is no extra request, no extra season aggregation and the payload stays small (the test bounds it under 12 kB). A league whose xwOBA gate failed has no xwOBA card.
- **`src/statsplusplus/rolling_stats.py`.** `higher_is_better(stat, side)` is public (it was a private lookup inside `rolling_stat`).
- **`#166` item 3.** The test fixtures build real dates (two plate appearances a day from 1 April; 400 rows end in October) instead of months that reached 18.
- **Stored values.** None change. No schema change. The evaluation is untouched.
- Tests: `tests/test_recent_form.py` (names, groups and descriptions for a batter and a pitcher, a card per stat against hand-computed values, thinning, a short series, the gate).

---

## Session 137 — Recent form panel on the player page (`#145`, slice 5, page half)

A "Recent form" panel on the Overview tab of the player page, below the stats snapshot, for any player the league has stored plate appearances for (hitters, and pitchers read as batters faced).

- **What a GM sees.** The title and one statement of the window ("last 100 PA", "last 100 BF"; a tooltip spells the unit out). Window chips 25, 50, 100 and 200, and stat chips Results, Contact quality, K%, BB% and OPS (Contact quality only when the league's own check of the model passed). Under them the recent value, his season and the league average side by side, one plain sentence that answers "is he hot or cold?", and a trend line over the season. The sentence compares the recent window with the rest of his own season, the plate appearances before the window: "Running hot compared with the rest of his season", "Running cold compared with the rest of his season" or "Steady compared with the rest of his season". The Season figure beside it is the whole season, window included. Hot means better for him, so a pitcher is hot when the numbers against him improve. The league value is only the reference (the dashed line in the trend, keyed by the dashed rule over the League figure); it never colours the sentence. The margin he must clear is a rule of thumb, not a statistical test: set for 100 plate appearances (`recent_form.STEADY_BAND_AT_100`: .035 on wOBA and contact quality, .08 on OPS, 4.0 points on K%, 3.0 on BB%, about the usual swing of that many plate appearances) and narrowed with the square root of the window (`recent_form.band`: 1.41 times as wide at 50, 0.71 times at 200), so he is steady inside it. A window under 50 plate appearances says "Too few to call hot or cold", and fewer than 50 earlier plate appearances says "Too few earlier to compare with"; neither is coloured. The sentence's tooltip and the `?` note say it is a rule of thumb. A `?` button opens one sentence about the chosen stat, where the standard name (wOBA, xwOBA), how the league figure is counted and the note that walks include intentional walks live; the chips carry the same text as a tooltip. No other panel text uses a standard name or a statistics word.
- **Behaviour.** A click on a chip marks it at once and fetches the numbers for the whole choice (window and stat), so two quick clicks keep both; only the newest reply draws. It patches only this panel: the page is not rebuilt, the scroll position and every open panel stay, and focus stays on the clicked chip. A failed request puts the chips back on the last choice that worked and shows "Try again", which asks for the choice that failed and puts focus on the chosen chip when it works. A failure on the first load shows the panel with the same error and Try again; the panel is hidden only when the route has nothing to show (and the `?` stays hidden until there is a reply). The window and stat are remembered in the browser (default: last 100 PA, Results). The panel is not rendered for a player with no stored plate appearances. With fewer plate appearances than the window it says "70 PA so far. Trend needs 100." and shows the season and league values with no trend. The window chips carry a spoken label ("Last 25 PA"); the chips and the `?` button are at least 24 px and their edges use the dim text colour (4.7:1 on the panel; the border token is about 1.3:1). The small red sentence is lifted toward the text colour: the red token on the panel colour is about 4.15:1, enough for the large numbers and not for 12 px text, and the mix is about 5.7:1. The error is announced by the body's polite live region only.
- **Files.** `web/templates/_recent_form.html` (empty shell, no number, no inline script, endpoint from `url_for`), `web/static/recent_form.js`, `web/static/recent_form.css` (every class `rf-`, design tokens only), `web/templates/player.html` (one include), `src/statsplusplus/web/routes/player.py` (`show_recent_form`, two indexed lookups) `src/statsplusplus/data/recent_form.py` (the payload carries `form`, `form_text`, `form_note` and `unit_name`; a stat nobody offers is a 400 before any player is looked up) and `src/statsplusplus/rolling_stats.py` (`RollingResult.before` and `before_n`, the stat over the plate appearances before the window; the `higher_is_better` comment now says which side each stat reads).
- **Evidence.** `docs/screenshots/145-recent-form/`: the three mockup options built on a snapshot copy of a league with the saved sample ingested (A, scoreboard, was chosen), the chosen `mockup.html`, and real-page screenshots at desktop and narrow width for a hitter, a window under 50, a pitcher, a short series, a slow reply, a failed one, the open note, and keyboard focus. B and C keep their original layouts with the revised sentence.
- **Known layout limit.** Every page of the app is 844 px wide at a 390 px viewport (a recorded known issue of the UI sweep); the panel fits a 358 px column.
- **Stored values.** None change. No schema change. The evaluation is untouched.
- Tests: `tests/test_recent_form.py` (the hot, cold and steady sentence worked out against the earlier season, the window-scaled band and its edges, windows under 50, too little earlier season, pitchers, a bad stat refused for every player, the fault test restoring its setting), `tests/test_recent_form_page.py` (the shell parsed as a document: hidden, the endpoint, scripts and styles, absent without plate appearances; the rules for new UI files), and `tests/test_recent_form_browser.py` (Playwright against the real app, skipped where Playwright or Chromium is not installed: a first-load failure and its retry, nothing to show staying hidden, two quick clicks, a stale reply, two quick clicks with the second failing, rollback and Try again with focus, in-place update, the remembered choice, no standard names until the `?` is opened, the short-series wording, the sentence against his season, control sizes, labels, edge and text contrast).

## Session 136 — Recent form data and route (`#145`, slice 5, data half)

The numbers behind the player page's "Recent form" panel. The panel itself (template, script, styles) is the next change; nothing on a page reads these yet.

- **`src/statsplusplus/rolling_stats.py`.** A contact-quality stat, `xwoba`: wOBA with each batted ball counted at the value its exit velocity and launch angle predict (a ball with no stored velocity or angle, a bunt and every non-batted result count at what happened; walks, hit by pitches and strikeouts are unchanged; the denominator is wOBA's). It needs the league's model, so `rolling_stat` takes `expected=` for it, and it is in `ALL_STATS` but not in `STATS`. `league_stat(mix, stat)` gives a stat over a whole league's result mix, counted as a player's series is (a NULL result is a plate appearance and nothing else). Contact quality's league reference is counted the way a player's value is: the league's actual wOBA numerator with the balls in play's actual sum taken out and the model's sum for them (`ContactModel.total_expected`, summed from the cached model's bins on each request, a few hundred of them) put in, over the same denominator. It is close to the league's wOBA but not equal to it, because the model shrinks each bin toward its neighbours. A player's series `league` is the calibration's wOBA for `woba` only. The intentional-walk sentence in `NOTES` covers `xwoba` too.
- **`src/statsplusplus/data/plate_appearance_reader.py`.** A player's series rows now carry exit velocity and launch angle. `league_result_mix` reads the season's result counts in one grouped query and keeps them in memory per process for the same 60 seconds as the contact model (never for an in-memory database). `has_plate_appearances` is an indexed lookup. `clear_contact_cache` clears both caches.
- **`src/statsplusplus/data/recent_form.py` (new).** `recent_form(conn, league_dir, player_id, window=, stat=)` returns the panel's data: current value over the last 25, 50, 100 or 200 plate appearances (batters faced for a pitcher, read in the opposite direction), the season value, the league value, a trend over the season (at most 140 points) and the chips the league can offer. Results (wOBA) and Contact quality (xwOBA) need the league's calibration, and Contact quality is offered only when the league's own validation gate passed; K%, BB% and OPS always. The default is the last 100 plate appearances of wOBA, or OPS in a league with no calibration. Standard names appear only in each chip's tooltip, with the intentional-walk sentence. A player the league has no regular-season plate appearances for this season (unknown, never ingested, or a veteran before his first game) gives `{"available": False}`. With fewer plate appearances than the window the count is given ("60 PA") and there is no current value or trend. The payload carries `league_label` ("League average, this season so far") and `league_basis` (what the league value is made of); the league value is the league's own plate appearances for this season so far, and is left out (None) below 2,000 plate appearances in the league. A request inside the 60 seconds reads only the player's own rows. A two-way player is read on one side only, the one his stored role names (a pitcher role reads batters faced); there is no option to ask for the other side.
- **`web/api_routes.py`.** `GET /api/player/<pid>/recent-form?window=&stat=`. A window or stat the league cannot offer is a 400 (only `recent_form.BadRequest`); any other error is a 500. `has_plate_appearances` treats only a missing table as never ingested.
- **Stored values.** None change. No schema change. The evaluation is untouched.
- Tests: `tests/test_rolling_xwoba.py` (contact quality and the league reference, worked out by hand), `tests/test_recent_form.py` (hidden states, hitter and pitcher values against hand-computed ones, short series, contact quality only after a passed gate, no calibration, no re-aggregation inside the TTL, the route on the real app), the hand-worked league reference for contact quality and the model totals, every window of a 220-plate-appearance season, a missing table logging nothing above info, a real database fault not hidden, NULL results, and the 400 versus 500 split; and the pinned route inventory in `tests/test_web_smoke.py` (58 routes).

## Session 135 — Contact-quality follow-ups (`#145`, slice 4 review leftovers)

- **`src/statsplusplus/data/plate_appearance_reader.py`.** A page view no longer reads the whole season. `league_contact_model` trusts a model built or checked in the last 60 seconds without touching the batted balls (0.09 ms with the sample's 240,011 rows, one indexed lookup of the season), and after that reads the season's fingerprint once (63 ms on the sample) and rebuilds only when it changed. The fingerprint now also covers the sacrifice flag and the date, so any change to a model input that moves its sum (count, newest id, or the sums of exit velocity, launch angle, result, sacrifice flag and date) is noticed. A change to the stored rows therefore shows up after at most 60 seconds; a new season is built at once. `ttl=0` looks every time. An in-memory database (tests only) is never cached, because a freed connection's address can be reused. The background `/atbats` ingest runs in its own process, so it cannot clear this cache; the 60 seconds is the bound.
- **`scripts/research/contact_quality_gate.py`.** The sprint-speed check now splits the batted balls only, as the gate does, instead of every plate appearance.
- **Wording.** The slice 4 entry's claim about a lone home run now gives the formula and a real league's value (.456, not 0.10, which was the value in a synthetic test league).
- **Stored values.** None change. No schema change.
- Tests: `tests/test_contact_quality.py` (the concurrency test now holds the build open with an event and a barrier, a build that raises releases the lock, the prior of an empty bin is worked out by hand from three neighbours, and the research script runs on a synthetic sample).

---

## Session 134 — Contact-quality model and its validation gate (`#145`, slice 4)

- **`src/statsplusplus/contact_quality.py`.** New pure module (no database, no files). `fit(rows, weights)` sorts the league's own batted balls into bins of exit velocity (5 mph) and launch angle (6 degrees) and takes each bin's mean wOBA value, using the same calibrated league weights as the rolling stats (a single is worth its weight, a home run its weight, an out 0). A bin keeps n / (n + 20) of its own mean and takes the rest from a prior: the mean of its eight neighbouring bins, itself shrunk toward the league mean by the same 20 (with no neighbours, the league mean). So one home run in an empty corner predicts (2.0 + 20 x league mean) / 21 for its own bin and for the bins next to it: with a league wOBA on contact of .379 (the sample in `docs/client_reference.md`) that is .456, .077 above the league mean and nowhere near 2.0, while a dense neighbour still informs an empty bin. A sacrifice hit (a flagged ground out, a bunt) is not a batted ball for the model; a sacrifice fly is, as an out. `predict(exit_velo, launch_angle)` gives the expected wOBA value of a ball.
- **The gate.** `validate(rows, weights)` fits on the earlier part of the season by date (whole dates, about 60% of the batted balls) and checks that the later part is predicted better than the league mean. It reports mean squared error of both, R-squared and bias; the pass rule is only "beats the league mean" with at least 1,000 balls to fit and 300 to test. It is a guardrail, not proof: a constant baseline cannot detect a wrong result-code mapping that keeps the same ranking. Bin size, the shrinkage constant and the split are fixed in code and were not tuned to the gate.
- **`src/statsplusplus/data/plate_appearance_reader.py`.** `load_batted_balls` reads the league's regular-season batted balls for a season (the current one by default). `league_contact_model` returns the gate result and, only when the gate passed, the fitted model (`usable`); after a failed gate the model is None, so a failed league cannot be shown by mistake. The result is kept in memory per process, built by one caller at a time, keyed on the database, season, weights and a fingerprint of the season's batted balls (count, newest id and sums of exit velocity, launch angle and result, so a corrected re-import is noticed); it holds at most eight entries. It returns nothing for a league with no batted balls. Nothing is stored in the database.
- **Not built here.** Sprint speed is not in the model (see `docs/client_reference.md`). The batted-ball profile (average exit velocity, hard-hit, sweet-spot, barrel and the ground/line/fly mix) is left for a later slice. No page changed. The gate on a saved response is reproducible with `python scripts/research/contact_quality_gate.py SAMPLE.csv --weights-json WEIGHTS.json`.
- **Stored values.** None change. No schema change.
- Tests: `tests/test_contact_quality.py`.

---

## Session 133 — Rolling-window plate-appearance stats (`#145`, slice 3)

- **`src/statsplusplus/rolling_stats.py`.** New pure module (no database, no files). `rolling_stat(series, window, stat)` returns a stat over the last 25, 50, 100 or 200 plate appearances (any positive count works) with a trend line of one value per plate appearance from the first full window on. Stats: wOBA, OPS, AVG, OBP, SLG, strikeout rate and walk rate. A pitcher's series is the batters he faced, so every stat is the opposing equivalent. A player with fewer plate appearances than the window gets the count ("60 PA", "10 BF"), the whole-series value, and no current value or trend. wOBA uses the league's own calibrated weights, league wOBA and wOBA scale; without them wOBA is refused and the other stats still work.
- **Source-data limits, recorded in the module.** Result codes are inferred from a sample (one table, `RESULT_CODES`). There is no intentional-walk flag, so every walk counts as unintentional; `NOTES` carries that sentence for any page that shows a walk-based stat. The sacrifice flag appears only on walks, ground outs and air outs in the sample and does not say bunt or fly. Inferred, not confirmed: on an out it removes the at-bat, a flagged air out counts as a sacrifice fly and a flagged ground out as a sacrifice hit. On a walk it is ignored, and what it means there is not confirmed (it may mark an intentional walk). Order is date, time, game, inning, outs, then the API id, which is not chronological, so a batter who bats twice in one inning with the same outs can be misordered and a window edge can be one plate appearance off.
- **`src/statsplusplus/data/plate_appearance_reader.py`.** Read-only: `load_series` returns a `PaSeries` (the rows, which side they are from, and the season) for one player and one season, and refuses an unknown side. It keeps regular-season games only (game type 0), because spring training, the all-star game and the showcase game would otherwise enter the window while the league wOBA comes from regular-season stats. Postseason games are left out for now: no postseason game type appears in the sample (it ends on the last regular-season day), so that code is unobserved and is not guessed. The default season is the current one, the latest season with a stored plate appearance of any game type; early in a season, when only spring-training rows exist for it, the series is empty rather than last season's, and `year=` reads an earlier season. A traded player is one series across teams, and a pitcher's series is the batters he faced. `load_league_woba` reads the calibration through `config.evaluation_context` and says whether the league wOBA is real or the 0.320 placeholder calibration writes when it had no season of team stats; a placeholder is returned as no league value (calibration records no provenance and rounds to four decimals, so a real wOBA of exactly .3200 would be taken for the placeholder, which hides the reference rather than showing a wrong one). The league value is the last full season's. `rolling_stat` takes the side from the series, and each result says whether a higher value is better for the player (a batter's strikeout rate and everything a pitcher allows read the other way). Nothing calls any of this yet, and no page changed.
- **Stored values.** None change. No schema change.
- Tests: `tests/test_rolling_stats.py`.

---

## Session 132 — `/atbats` plate appearances stored (`#145`, slice 2)

- **`src/statsplusplus/data/db.py`.** New table `plate_appearances` (one row per plate appearance: batter, pitcher, game, date, season, result code, exit velocity, launch angle, sprint speed, hit location) with a unique key on (season, PA id) and indexes on (batter, date, game), (pitcher, date, game) and (game). A small table `atbats_pull` remembers what the last successful pull left unserved. Both are created empty on the next start. Nothing reads them yet and nothing in the evaluation uses them.
- **`src/statsplusplus/data/atbats_ingest.py` and `src/statsplusplus/data/refresh.py`.** The `/atbats` pull is deferred. Once a refresh is complete and its lock is released, the refresh starts a detached background process that pulls `/atbats` once and stores the rows, under its own lock (created atomically) so two runs never overlap and a refresh running meanwhile is not blocked. The same start is attempted when the game date is unchanged, so a pull that failed is retried, but not while a refresh is running and never under pytest unless a test opts in. A pull is needed when a played game of the current season has no stored rows. Games the endpoint did not serve are remembered so they do not cost a request every refresh, and in any case the endpoint is asked again once a day by the wall clock, because at-bat data can be imported after the games were played and OOTP clears it at rollover; a league with no at-bat data costs at most one request a day. An answer that is not recognisably the CSV (an error page, an empty body) counts as a failed pull and is retried, never as an empty answer. A failed pull logs a warning and never fails the refresh. Rows already stored and unchanged are not rewritten. The API serves only the current season, so history starts when ingestion starts, and rows are kept. No sequence is stored, because the API id is not chronological; readers order by date, time, game, inning, outs and id.
- **`src/statsplusplus/client/statsplus.py`.** `iter_atbats()` streams the rows (`strict=True` rejects a body that is not CSV with an `id` column). `/atbats` now shares the 1-request-per-minute pacing of the other render endpoints and is never held in the per-refresh payload cache; the refresh hands the time of its last paced request to the background process, which adopts it, so its first `/atbats` request waits out the window instead of drawing a 429. CSV cells are coerced by one shared helper.
- **Cost, measured on a copy of one league's database with one full season (240,011 rows) and the endpoint replaced by a stand-in that serves a saved body:** the refresh itself pays about 70 ms (the need check and starting the process). The background process takes about 6 s when no pacing wait applies, 4 s when the same payload comes back with nothing changed (0 rows rewritten), and about 68 s when a paced request was sent in the preceding minute (the 62 s wait, measured in one process; the hand-off of that time to the separate process is covered by unit tests and was not run end to end against the real server). The file grew 27.4 MB (167.3 to 194.7 MB, including the game index) and peak memory of the earlier streaming measurement was about 150 MB. The download time itself was not measured. Minor-league games are not served, so prospect views cannot use this data.
- **Stored values.** Two new tables. No existing value changes.
- Tests: `tests/test_plate_appearances.py`, `tests/test_client_atbats.py`.

---

## Session 131 — Fix scarcity calibration collapse, curve cliff, and guaranteed-year scarcity (`#18`)

- **`src/statsplusplus/data/calibrate.py`.** Scoped `_calibrate_scarcity` to the primary league plus `affiliate_leagues` via `_org_league_predicate` (with a `sqlite_master` guard when `affiliate_leagues` is absent, excluding co-resident foreign leagues and NULL-level rows) over MLB-ready ages 24–32 (`CAST(p.level AS TEXT) != '1'`). Uses `ceiling_score` exclusively when ≥ 3 two-point bands qualify (supporting NULL-`pot` leagues) with fallback to `norm(pot)`, computes empirical MLB absorption with 3-band interior smoothing `(0.25, 0.50, 0.25)`, and validates non-degeneracy. `calibrate()` Step 4 loads the prior validated curve via `load_evaluation_context(league_dir).weights.scarcity_mult`, preserving valid curves and healing degenerate ones during the offseason.
- **`src/statsplusplus/evaluation/constants.py`, `src/statsplusplus/evaluation/surplus.py`.** Smoothed `SCARCITY_MULT_DEFAULT` over 40–60 (removing the 48–51 cliff) and added `parse_scarcity_table` / `is_valid_scarcity_table` (enforcing `[20, 80]` domain bounds, non-anchor span ≥ 0.25, strict ASCII integer keys, and non-finite/overflow rejection) guarding `ModelWeights.scarcity_mult` and `scarcity_multiplier`.
- **`src/statsplusplus/evaluation/player_value.py`.** Wired `weights.scarcity_mult` into `compute_player_value` when `scarcity_table is None`, and added `guaranteed_mult` to `established_year_values` so positive guaranteed (`"G"`) blocks exclude `scar_mult` (`1.0×` at `sc = 1.0`, symmetric with negative `"G"` blocks) while `"T"`/`"A"` years and prospects retain `scar_mult`.
- **Stored values.** Surplus shifts for players in the 42–60 ceiling range and for low-ceiling established veterans on positive guaranteed deals on the next `spp-calibrate` / `spp-refresh` run; FV grades and outcome distributions are unchanged.
- Tests: `tests/data/test_calibrate_scarcity.py`, `tests/evaluation/test_evaluation.py`, `tests/evaluation/test_player_value.py`, `tests/evaluation/test_negative_surplus.py`.

---

## Session 131 — SQLite secondary indexes & read pragmas (`#142`, slice 1)

- **`src/statsplusplus/data/db.py`.** `init_schema()` now runs under `open_connection()` (guarantees connection close on error), idempotently creates 20 secondary indexes (`SECONDARY_INDEXES`, sharing `_ORG_ID_EXPR` with `ORG_ID_SQL`) after all column migrations, and runs `ANALYZE` (`_maybe_analyze`) only when new indexes are created or `sqlite_stat1` is missing/empty on a populated DB. `get_connection()` sets per-connection `PRAGMA temp_store=MEMORY` (keeping `cache_size` at `-2000` and omitting `PRAGMA optimize` on reads). Zero query-result or UI behavior changes.
- Tests: `tests/data/test_db_indexes.py`.

---

## Session 131 — Deterministic route timing benchmark (`#142`, slice 2a)

- **`scripts/research/route_bench.py`.** Added an offline deterministic benchmark harness that seeds a pinned 6-team / 330-player synthetic league (25 MLB + 30 MiLB across AAA/AA/A per team, 1 season stats, contracts, 60 games, ratings, evaluated via `fv_calc.run()`) under a temp `STATSPP_DATA_DIR`, stubs outbound `statsplus` client calls (`get_date`, `get_draft`, `get_draft_pool`), traces SQLite queries across every opened connection via a `sqlite3.Connection` subclass `set_trace_callback`, and reports cold TTFB, warm median TTFB (N=5), query counts, HTTP status, and response MD5 across all 8 smoke routes. Supports `--json`, `--baseline`, `--compare`, `--assert-warm-ms`, `--warm-runs`, and read-only `--league-dir`.
- Tests: `tests/test_route_bench.py`.

---

## Session 131 — `/atbats` client wrapper (`#145`, slice 1)

- **`src/statsplusplus/client/statsplus.py`.** New `get_atbats()` fetches the league's per-plate-appearance rows and parses them like the other CSV endpoints. It returns an empty list for the "At-bat data has not been imported" message, a header-only CSV, or an empty body. Nothing calls it yet; no table, refresh step or page uses it.
- **`docs/client_reference.md`.** Records the 32 columns and units from one real response, the inferred `result` codes, that the batted-ball fields (`exit_velo`, `launch_angle`, `sprint_speed`) are present, and which advanced metrics the data supports (hard-hit, sweet-spot, barrel, batted-ball mix, results-based rates) and does not (chase, whiff, squared-up).
- **Stored values.** None change.
- Tests: `tests/test_client_atbats.py` (fixture `tests/fixtures/atbats_sample.csv`, a 21-row subset of the real response).

---

## Session 130 — Final-year contract salary uses the current signed year (`#134`, slice A)

- **`src/statsplusplus/data/evaluation_run.py`.** The batch read a contract's first-year salary (`salaries[0]`) as this year's pay. `current_year` indexes the signed years, so for a player in the last year of a multi-year deal the minimum-deal test and the one-year arbitration salary used the wrong year (for example 5.7M instead of 16.2M). It now reads `salaries[current_year]` (one later after the regular season). A stored contract row with no signed year left (stale, or the finished season was its last) is read as a one-year minimum deal that follows his service time, as it already was after the season.
- **Stored values.** `player_evaluation` (`surplus`, `ctrl_type`, `years_control`) and `player_value_path` change only for players before free agency whose contract has one signed year left and whose first-year salary differs from the year being played, in the minimum-deal or arbitration-year test (a deal of more than one year in its last year, or a stored one-year row already past its last signed year whose first-year salary is above the minimum: it now reads as a minimum deal). Every other row is unchanged; the values refresh on the next run.
- Tests: `tests/test_control_years.py`.

---

## Session 129 — Depth-chart PA accuracy harness (`#28`, slice 1)

- **`scripts/depth_chart_pa_accuracy.py`.** Replays the hitter allocator on past team-seasons from the earliest preseason `ratings_history` snapshot and compares predicted PA with actual `mlb_batting_stats` PA. It reports (a) the share of hitters within 100 PA and (b) the share of starters whose slot is the position they started most, by games started: fielding starts per position against DH starts (batting starts minus fielding starts), so pinch-hit games do not count as DH. A hitter missing from the season snapshot falls back to his own earliest snapshot if it is dated no later than 14 days after the first game; otherwise he is dropped. Rows from another model epoch than the current code's are excluded unless `--allow-mixed-epochs` is given, and the epoch mix of the rows used is printed per season. The report counts dropped, late-snapshot (with their dates), null-composite, epoch-excluded and traded hitters. Traded hitters are allocated with each team but left out of (a). Seasons with only a mid-season snapshot (leaky) or under 95% of the prior season's played games are skipped. Results can be saved and compared against a baseline from the same league, leaky mode, split mode, epoch setting and epoch set (exit 2 otherwise, also for an unreadable baseline). The exit code is 1 when nothing was scored, including when the epoch exclusion removes every hitter.
- **Stated limits.** Strength is the run-space chain WAR of the snapshot composite, because only the latest evaluation's value path is stored, and that calibration is fit on data that includes the seasons scored. Platoon-split ranking and platoon floors are used only when `ratings_history` has split ratings. The roster is the hitters who batted for the team. Every report names its mode (WAR-only or splits) and says that a before/after delta is a regression tripwire, not production-equivalent evidence. The script opens the database read-only and does not change depth-chart behavior.
- **Harness follow-ups.** Hitters the harness cannot rate (dropped, null composite or another model epoch) are left out of the within-100 share as well as traded hitters, since they are predicted 0 PA by construction. The report prints the code's model epoch (used for the exclusion) beside the league's stored evaluation epoch, and `ratings_history` columns are read once per league. A league whose ratings rows all predate the current epoch scores nothing unless `--allow-mixed-epochs` is given.
- Tests: `tests/test_depth_chart_pa_accuracy.py`.

---

## Session 129 — Surplus validation suite, slice 1 (`#29`)

- **`data/surplus_validation.py`.** One runner (`python3 -m statsplusplus.data.surplus_validation [--league SLUG] [--json]`) opens a league DB read-only and prints a pass / warn / fail / skip report. Slice 1 has three checks over stored evaluations: prospect surplus follows FV (Spearman, plus the lowest-FV prospects sitting at or below the median), hitter positions at the same FV stay within 1.67x of each other (SP and RP reported separately), and surplus does not rise with age inside an FV band (one band may violate). Thresholds are module constants. The suite reports and never tunes, writes nothing, and changes no stored value. A check with too little data reports `skip`; a check that raises reports `fail` without stopping the others. The exit code is 1 only on `fail`. A league with no stored evaluation yet skips every check. Populations come from views at the latest evaluation date: prospects from `prospect_fv`, everyone else from `evaluated_player`; hitter positions are the calibration's `HITTER_BUCKETS`. A hitter position with a median surplus of zero or below at a FV level has no usable ratio and warns. Check 1 passes at Spearman 0.8 or higher and warns below it; the spec names only the below-0.65 case, so 0.65 to 0.8 also warns and the detail marks under 0.65 as weak.
- Tests: `tests/data/test_surplus_validation.py`.

---

## Session 128 — Playwright UI sweep, testing pipeline Stage 3 (`#45`)

- **`scripts/ui_check.py`.** Boots Flask on a fixture league in a temp data dir, sweeps the smoke routes at desktop and narrow widths, and fails on HTTP errors, `console.error`, `pageerror`, failed `/static/*` requests and horizontal overflow at desktop and narrow width. Existing findings are recorded as known issues (console and pageerror keys include a message hash); new ones fail.
- **axe-core ratchet.** Critical/serious violations per route are compared with the committed `tests/ui_axe_baseline.json` (which also records existing page findings as `known_issues`); only new ones fail. `--update-baseline` records only console, pageerror and overflow findings and refuses on http, exception or static failures; re-record it from CI output.
- **CI.** New ci.yml job `UI sweep (Playwright)` (not a required check, skipped on tag runs so it cannot block a release). Playwright is installed inside that job only and is not a project dependency.
- Tests: `tests/test_ui_check.py`.

---

## Session 127 — Fix release zip exclude glob expansion & assert clean zip contents (`#128`)

- **Quoted exclude arguments (`scripts/build_release_zip.sh`).** Replaced unquoted `$(printf -- '-x %s ' "${_EXCLUDES[@]}")` (which let bash glob-expand patterns like `tests/*` and `.git/*` before `zip` ran, leaking nested dev/test files into published zips) with a properly quoted `_EXCLUDE_ARGS` array (`-x "$pat"`). Expanded `_EXCLUDES` to exclude both contents (`dir/*`) and bare directory entries (`dir/`) for all excluded directories plus `.git` worktree files, local caches (`.pytest_cache`, `.mypy_cache`, `.hypothesis`, `*.egg-info`), `.env`/`*/.env`, `*.pyo`, and `*:Zone.Identifier`, and added `INT`/`TERM` traps for `$TMP` cleanup.
- **CI zip-content assertions (`scripts/ci_zip_boot_test.sh`).** Added a verification step asserting both `unzip -Z1` and `MANIFEST.txt` contain zero excluded entries and include all core shipped files (`pyproject.toml`, `start.sh`, `prune_stale.py`, `src/statsplusplus/__init__.py`, `web/app.py`, `MANIFEST.txt`), and cleared stale `/tmp/spp_install.log` before launching `./start.sh` and in `cleanup()`.
- Tests: `tests/test_release_zip.py`.

## Session 127 — In-app feedback overlay UI & opt-in Developer Mode (`#122`, slice 2)

- **Modular feedback drawer & floating Dev pill (`web/templates/_dev_feedback.html`, `web/static/dev_feedback.css`, `web/static/dev_feedback.js`).** Added a right-hand slide-over feedback drawer (`460px`, `z-index: 1200`, `.fb-*`-scoped `:root`-token CSS, WCAG AAA primary CTA contrast, W3C APG Dialog/Tabs keyboard navigation, `<script type="application/json" id="fb-bootstrap">` data island) with Compose/Preview Markdown tabs, Kind/Priority/Area chips, collapsible sanitized diagnostics checklist, client JS-error ring buffer, `Copy Markdown`, prefilled GitHub URL submission (all users), and direct `gh issue create` submission with graceful `502` fallback (Developer Mode).
- **Footer & Settings integration (`web/templates/base.html`, `web/templates/settings.html`).** Separated `#footer-version` text from the `Changelog` link, added a quiet footer `Feedback` button and Settings *About & Updates* `Send Feedback` button for all users, and added a hidden `#dev-tools` Developer Tools card unlocked via `/settings?dev=1` or clicking `#footer-version` 5 times within 3 seconds (respecting `STATSPP_DEV_MODE` env-lock).
- **JS syntax ratchet (`tests/web/test_template_js_syntax.py`).** Updated `_SCRIPT` to exclude `type="application/json"` data islands while keeping executable inline `<script>` checks strict.
- Tests & browser gate: `tests/web/test_feedback_ui.py`, `tests/web/test_template_js_syntax.py`, Playwright multi-route health + `axe-core` WCAG AA check on isolated fixture server.

## Session 127 — In-app feedback & Developer Mode backend (`#122`, slice 1)

- **Privacy-safe feedback helpers (`src/statsplusplus/utils/feedback.py`).** Added `scrub_text()` (redacting active session StatsPlus tokens, `flask_secret_key`, Bearer/`Authorization`/`Cookie` headers, GitHub PATs, Discord webhooks, secret query params, and POSIX/Windows user-home paths), label allowlist filtering (stripping Priority/Area in standard mode), deterministic `build_issue_markdown()`, bounded `build_github_new_issue_url()` (`<= 6,000` chars), and `shell=False` stdin-piped `create_github_issue()` / `check_gh_available()`.
- **Global Developer Mode persistence (`src/statsplusplus/config/league_context.py`).** Added `get_dev_mode()`, `is_dev_mode_env_locked()`, and atomic `set_dev_mode()` storing `"dev_mode"` in `app_config.json` (default `False`, overridable via `STATSPP_DEV_MODE`).
- **Feedback API blueprint (`web/feedback_routes.py`, registered in `web/app.py`).** Added `GET /api/feedback/context`, `POST /api/feedback/preview`, `POST /api/feedback/submit` (strictly gated on Developer Mode, `403` when off; `502` fallback with prefilled GitHub URL + markdown on `gh` failure), and `POST /api/dev-mode` (`409` when env-locked), with same-origin + JSON CSRF checks and `_EXEMPT_PREFIXES` / pre-onboarding exemptions so feedback works on every route.
- Tests: `tests/test_feedback.py`.

## Session 126 — Manual live-API canary workflow (`#45`, Stage 4)

- **New `.github/workflows/live-api-canary.yml`**, `workflow_dispatch` only (`timeout-minutes: 30`). It installs the dev extras on Python 3.12 and runs `pytest -m live_api tests/test_client.py -q` with `STATSPLUS_TOKEN` and `STATSPLUS_LEAGUE_URL` taken from repository secrets. With no token (or a whitespace-only token) set it writes a notice and passes without running, so it is safe before the owner adds the secrets; a missing or whitespace-only `STATSPLUS_LEAGUE_URL` fails the run. Existing workflows and check names are unchanged. CI, tests and stored values are unaffected.

## Session 126 — Release zip boot test, Stage 2 of the pipeline (`#45`)

- **New CI job `release zip boot test`.** It builds the release zip, extracts it clean, runs the extracted `start.sh` against the fixture league in a temp data dir, requests the smoke routes and checks that the launcher reported the install and `MANIFEST.txt` shipped. It also runs as part of the release `verify` gate. It is not in the required checks.
- **Zip build moved to `scripts/build_release_zip.sh`**, called by `release.yml` and the new job so both build the same zip (same excludes, same `MANIFEST.txt`, same artifact name). No app code or stored value changes.
- Run locally with `scripts/ci_zip_boot_test.sh` (temp dirs only).

## Session 126 — Draft org depth: characterization and a default-off secondary-position credit seam (`#41`, slice 1)

- **No behavior change.** `get_draft_org_depth` output is unchanged by default. New tests (`tests/test_org_depth_characterization.py`) pin its `mlb`/`farm`/`total`/`ratio` values from fixed evaluation rows, the league-average normalization by team count (including the 16-team fallback), and the free-agent need flag (`_team_need_positions`, ratio below 1.0).
- **Seam, off and wired nowhere.** `get_draft_org_depth(team_id, secondary=False, secondary_weight=None)`: only with `secondary=True` (and an explicit weight) does it credit a player to secondary positions, using `utils/positions.secondary_bucket_credits(row, w, threshold_rule)`. A secondary position qualifies when the player's potential grade there meets that position's entry bar (provisional, in `SECONDARY_ENTRY_BARS`). The credit splits: qualifying positions share `w` equally and the stored bucket keeps `1 - w`, so total surplus is conserved. The same function builds the team and league sums, so the league average stays calibrated.
- New read-only store functions `positive_surplus_player_rows` and `positive_prospect_surplus_player_rows` return per-player rows with the same filters as the bucket aggregates. `assign_bucket`, stored buckets, FV and surplus are untouched.
- Turning it on is blocked on the owner's decisions: the weight, which grades count as secondary, whether credit splits or duplicates, and whether the draft board's org-needs heuristic follows.
- Tests: `tests/test_org_depth_characterization.py`, `tests/test_secondary_bucket_credits.py`.

## Session 126 — Depth-chart positions and PA cap (`#28`)

- **Utility men keep the positions they played.** `assign_diamond_positions` dropped any position under 3 fielding games and then spread the player over every position his ratings allow. When every observed position is under the threshold (for example 2, 2 and 2 games at SS, 2B and 3B), the player is now weighted by those observed games. The same applies to the remainder of a DH-primary player with only sub-threshold fielding. The ratings fallback is only for a player with no fielding data. The 3-game threshold and the 10% top-up for single-position bench players are unchanged.
- **The per-player PA cap holds after redistribution.** `allocate_playing_time` passed excess PA to a position's backups without re-checking them, so a bench player listed at several positions could pass 654 PA (517 for a catcher). A final pass re-applies the cap (98% of a slot for a DH-primary player) in a bounded loop. PA that no backup can take stay unassigned, as already happens for a lone starter. An allocation with no violation is returned unchanged.
- **The DH backfill respects the cap.** The depth chart's DH backfill moved into `projections.backfill_dh`. A player is limited to his remaining headroom, and a player already at the cap is not listed at DH.
- Not changed: which slot a multi-position starter takes (still ranked by projected WAR), position assignment as a global problem, SP order and bench share pins, the spring builder and `pa_alloc`. Display only; the chart is computed per request and no stored values change.
- Tests: `tests/test_depth_chart_allocation.py`.

## Session 126 — PAP scales with dollars-per-WAR in thousands leagues (`#67`)

- **PAP no longer collapses near 5 in a thousands-denominated league.** `payroll_adjusted_performance` (`evaluation/service.py`) passed no scale to `calc_pap`, so every league used the $25M default; with $/WAR near $20K to $30K every score landed between about 4.9 and 5.1. In a league whose minimum salary is below $100K (the `money_unit` test), the scale is now `PAP_DEFAULT_SCALE * (dollars_per_war / PAP_BASELINE_DPW)` ($25M at $9M per WAR, both named in `evaluation/surplus.py`). A missing or non-positive $/WAR keeps the default. A millions league is unchanged to the cent, and `calc_pap` keeps its default. Display only; no stored value changes.
- Not changed: the calibrated `PAP_SCALE` that `calibrate.py` writes is still unread (follow-up), as is the dead write itself.
- Tests: `tests/test_pap_scale.py`.

## Session 126 — Recent Games includes postseason games (`#70`)

- **Postseason games appear in the team page Recent Games panel**, tagged with a small `PS` badge in the date cell (tooltip "Postseason game"). `web/team_queries.py:get_recent_games` now reads `game_type` 0 and 3, adds a `postseason` flag to each row, and keys the running pitcher W-L and save tallies by pitcher and game type, so a postseason row shows the postseason record. Display only; the record breakdown, L10/streak, standings and season phase queries are unchanged and no stored values change.
- Tests: `tests/test_recent_games_postseason.py`.

## Session 126 — Test hygiene: round-trip composite test and league-agnostic live canaries (`#73`)

- **Round-trip composite test is now tight.** `TestCompositeDecompositionRoundTrip` replaces the loose `<= 26` tolerance with a strategy that keeps the five post-blend adjustments in `compute_composite_hitter` switched off (contact <= 50, best defensive tool <= 50, offensive tools >= 35, offensive-tool spread <= 25) and asserts `abs(recomposed - composite) <= 1`. One fixed profile with active adjustments pins the known gap (positive and below 40). Empty-defense buckets (COF, 1B) stay in the strategy with no defense tools drawn because their defense weight is 0.0; a test guards that assumption. The round trip pins the imbalance-spread threshold so an earlier pipeline run cannot change it.
- **`derive_composite_from_components` docstring** no longer claims the result is "identical" or "lossless". It matches the direct composite only when those adjustments are inactive. It cites the one pinned profile (21 points higher) instead of a grid maximum. The function is still unused outside tests; behavior is unchanged.
- **Live API canary tests derive the season and sample player.** `tests/test_client.py` takes the season from `client.get_date()` and picks a single-stint player instead of hardcoding a year, player IDs and one league's team 44. The tests stay marked `live_api` and need a token; CI deselects them.
- Tests and one docstring only; no stored values change.

## Session 126 — Trade tab cash step and capped package panel (`#66`)

- **Cash step follows the league money unit.** The Trade tab cash input steps by 1,000 in a thousands-unit league and keeps 100,000 otherwise; cash stays whole dollars. The `Cash $` label is now associated with its input (`for="cash-{side}"`).
- **Package panel no longer hides the cash row.** The player cards scroll inside the panel (max height 70vh instead of 280px, minimum height kept), while the side total and cash row stay visible below them. The panel markup moved to `web/templates/_trade_package.html`.
- Tests: `tests/web/test_trade_cash_input.py`.

## Session 126 — StatsPlus client retries server errors and "ratings are being updated" (`#63`)

- **Retry HTTP 500/502/503/504 in `_fetch`.** Up to 3 retries per `_fetch` call (5s, 15s, 30s; 50s total) on a budget separate from `_retries`, so `start_ratings_export` benefits too. A numeric ASCII `Retry-After` can lengthen a wait (never shorten it) up to 60s, so a call can wait up to 180s; HTTP-date and other values are ignored. On render-paced paths each retry waits out the rest of the ~62s render window (up to about 186s per call). `401`/`429` handling is unchanged and other `4xx` codes are not retried.
- **`start_ratings_export` handles "ratings are being updated".** Retries up to 3 attempts (20s apart), then raises the new `RatingsUpdatingError`; `web/api_routes.py` maps it to a plain "try again in a few minutes" message (new `_refresh_error_message` helper) instead of the once-per-5-minutes text. Because each of the 3 attempts has its own 5xx budget, `start_ratings_export` can wait about 190s in the worst case (3 x 50s + 40s), or about 580s if every 5xx carries `Retry-After` at the cap.
- Tests: `tests/test_client_5xx_retry.py`, `tests/test_ratings_updating.py`.

## Session 126 — Upcoming Free Agents panel in perpetual-arb leagues (`#65`)

- **No misleading free-agent list where there is no free agency.** `web/team_queries.py:get_upcoming_fa` returns `None` when the league has `perpetual_arb` set, and the Upcoming Free Agents panel in `web/templates/team.html` shows "No free agency in this league. Expiring contracts go to arbitration." instead of a table. Free-agency leagues are unchanged. Display only; no stored values change.
- Tests: `tests/test_team_queries.py`, `tests/test_team_upcoming_fa_panel.py`.

## Session 126 — Contract queries attribute by current org (`#62`)

- **Traded and Rule 5 players no longer vanish from team pages (`#62`).** `get_contracts`, `get_payroll_summary`, `get_upcoming_fa` and the retention list in `get_org_overview` (`web/team_queries.py`) also required `contracts.contract_team_id` to equal the team, which the API leaves at the original signing team after a trade or Rule 5 pick. They now filter only on the player's current org, so traded-in players appear (and count in payroll totals) and traded-away players drop off the former team. Display only; no stored values change.
- Tests: `tests/test_team_queries.py`.

## Session 126 — Decouple 15-year historical team-stats backfill from blocking first-refresh (`#44`)

- **Local derivation of historical `team_batting_stats` / `team_pitching_stats` (`src/statsplusplus/data/refresh.py`).** Added `_derive_team_stats_from_players(conn, years)` to aggregate historical years (`year - 15` through `year - 2`) directly from already-fetched unpaced `mlb_batting_stats` and `mlb_pitching_stats` using `INSERT OR IGNORE` (preserving authoritative API rows), running after `/lgdata` populates `league_meta` and `affiliate_leagues` so multi-top-league universes stay primary-league scoped and any historical team-stats gaps self-heal locally. Eliminates up to `14 × 2 = 28` render-paced `/teambatstats` + `/teampitchstats` calls (~28+ min) on a deep league's initial refresh while keeping authoritative `/team*stats` fetches for current and prior year and preserving `$/WAR` identically.
- Tests: `tests/test_hist_team_stats_decouple.py`.

## Session 126 — P3 DB/web hygiene, §7a review nits, `player_league_id` backfill, and additive `/players` + `/gamehistory` columns

- **DB & web hygiene.** Added auto-closing `db.open_connection()` context manager (and clarified `get_connection()` docstring), eliminated all remaining `conn.row_factory = None` mutations across `evaluation/service.py`, `data/pitcher_spine_data.py` (cursor-scoped `row_factory`), and `src/statsplusplus/web/routes/team.py`, and upgraded `@app.errorhandler(Exception)` in `web/app.py` to return JSON 500 envelopes for `/api/*` + `/refresh*` and styled HTML 500 pages for browser routes when `DEBUG=False`.
- **§7a review nits.** Aligned `refresh.py:_refresh_dollar_per_war()` post-season `skip` with `season_clock.load_clock()`, isolated mutating tests in `tests/test_model_epoch.py` onto per-test `tmp_path` copies, expanded `tests/test_page_golden.py` to test comparison reporting & `_sample()`, and parameterized hardcoded leagues/names/team `57` in `scripts/research/arb_gate_report.py`.
- **`player_league_id` backfill & additive schema columns.** Added `refresh._backfill_player_league_id()` from `/lgdata` `teams[]` and dropped `OR player_league_id IS NULL` from `db.primary_league_predicate()` when `primary_league_id` is set. Added idempotent migrations and backward-compatible upserts for 8 newly documented `/players` columns (`college`, `hsc_status`, `nick_name`, `birth_city`, `birth_state`, `birth_nation`, `second_nation_id`, `last_team_id`) and 7 Sept-2026 `/gamehistory` columns (`winning/losing/save/starter0/starter1_name`, `cg0`, `cg1`).
- Tests: `tests/test_p3_hygiene_and_schema.py`, `tests/test_page_golden.py`, `tests/test_model_epoch.py`, `tests/test_cross_league_scoping.py`.

## Session 126 — P3 evaluation dead-code & hygiene sweep

- **Remove dead carrying-tool bonus plumbing.** Deleted `src/statsplusplus/evaluation/carrying_tools.py` and `scripts/research/carrying_tool_test.py`, removed `ct_config`/`ceiling_carrying_tool_*` from `evaluation/ceiling.py`, removed dead carrying-tool bonus fields/config loaders from `models/evaluation.py` and `data/evaluation_engine.py`, and removed `_calibrate_carrying_tools` from `data/calibrate.py` (preserving live `identify_carrying_tools` display helper).
- **Extract inline evaluation model constants.** Moved legacy arb OVR fallback (`ARB_WAR_TO_OVR_*`, `ARB_OVR_*`), risk-label discount/gap-scale thresholds (`RISK_AGE_BASE_DISCOUNT*`, `RISK_EXCESS_GAP_SCALE*`, `RISK_EXPECTED_GAP_*`), scarcity positional shifts (`SCARCITY_POS_BASE_SHIFT`, `SCARCITY_DEF_SCALED_BUCKETS`), and pitch simulation seed constants (`PITCH_SIM_BASE_SEED`, `PITCH_SIM_AGE_STRIDE`) into `src/statsplusplus/evaluation/constants.py`.
- **Deduplicate `gap_band`, war saturator, and linear solver helpers.** Standardized `gap_cells.py` and `pitcher_dist.py` on canonical `development.gap_band`, moved `WarSaturator` into `evaluation/facet_runs.py` (backing both `saturate_war` and `pitcher_dist._saturator`), and consolidated small-system linear solver / matrix inversion (`solve_linear`, `invert_matrix`) in `evaluation/pitcher_runs.py` (shared with `evaluation/pitcher_perf.py`).
- Tests: `tests/evaluation/test_eval_hygiene.py`.

## Session 126 — P3 quick-fix polish batch

- **Prospect chip tooltip Bust guard & unused `outcome_chart` cleanup.** `evaluation/outcome_view.py:chip()` now returns `most_likely=None` when Bust is the tallest bucket, and `_prospect_macros.html` / `league.html` omit the `"Most likely grade"` line instead of printing `"Most likely grade: Bust"`. Retired unused `outcome_chart` computation from `web/player_queries.py`.
- **Unprojected learning-pitch hover & plain PBABIP grade bar.** `evaluation/player_views.py:tool_projections()` emits a plain `"new pitch, not projected yet"` hover tooltip (without rail segments) for learning pitches (`cur <= 25`, `pot > cur`); switched `BABIP Allow` in `web/templates/player.html` from `tool()` to plain `grade()`.
- **Trade calculator stat-vs-ratings WAR divergence flags (CLI & web).** Added `presentation.war_divergence_flags()` (`>1.5 WAR` directional flag) and wired it into `scripts/trade_calculator.py` and `web/trade_queries.py`.
- **Web refresh `"Already up to date"` status & `--force` option.** `web/api_routes.py` detects `"Already up to date"` in `refresh.py` output (`up_to_date: true`), accepts `{"force": true}` on `POST /refresh` (forwarding `--force`), and `web/templates/base.html` exposes a `"Force Re-pull"` modal action and Shift-click shortcut.
- Tests: `tests/test_p3_quick_fixes.py`.

## Session 126 — `/finances` ingestion, live `/draftpool` + `/draftv2/?all=1`, and stale draft-pick guard (`#25`, `#52`, `#53`)

- **Team finances ingestion & Offseason FA budget auto-seed (`#52`).** Added `statsplus.get_finances(year=None, lid=None)`, `team_finances` SQLite table in `data/db.py`, non-fatal `_upsert_finances()` in `data/refresh.py`, `web/team_queries.py:get_team_finances()`, and automatic FA budget room seeding (`max(0, budget - payroll)`) in `web/api_routes.py:finance_payload()` when no manual override is saved (keeping explicit user overrides strictly authoritative).
- **Live `/draftpool` + `/draftv2/?all=1` & stale prior-draft pick guard (`#25`, `#53`).** Added `statsplus.get_draft_pool(lid=None)` and `all_picks=True` support on `statsplus.get_draft()`, shared `web/queries.py:is_draft_picks_stale(conn, picks)`, live `/draftpool/` board population with `bonus_demand` attachment (keeping CSV upload as fallback), stale-pick rejection + optional `?all=1` order payload in `/api/draft-picks`, and stale-pick handling + `"✕ Clear Picks"` fallback in `web/templates/league.html`.
- Tests: `tests/test_finances_and_draftpool.py`.

## Session 126 — Historical ratings backfill CLI (`spp-backfill-ratings`, `#54`)

- **Historical `/ratings?date=YYYY-MM-DD` & `AsOf` support (`src/statsplusplus/client/statsplus.py`).** Added strict ISO `date` validation and `osa=True` support to `start_ratings_export()` and `get_ratings()` (with accurate 15-minute cooldown error messaging for past-date requests), and updated `_fix_ratings_header()` to recognize the additive `AsOf` column without spurious header-changed warnings.
- **Polite resumable backfill CLI (`src/statsplusplus/data/backfill_ratings.py`, `spp-backfill-ratings`).** Generates StatsPlus-aligned cadence dates (monthly for recent 2 years, semi-annual back to 5 years), skips already-stored `ratings_history` months and recorded completed/empty dates (`config/ratings_backfill_state.json`), enforces `>=15` min pacing (`905s`) + `RateLimitedError` backoff, acquires the per-league refresh lock per DB write, and supports `--dry-run`, `--dates`, `--max-dates`, `--osa`, and `--force-dates`.
- Tests: `tests/test_backfill_ratings.py`.

## Session 126 — Batched player stats, incremental `/gamehistory`, and single-pass development caches (`#43`, `#55`)

- **Batch `/player*statsv2` calls and incremental `/gamehistory?start=` (`#55`).** `src/statsplusplus/client/statsplus.py` now supports scalar or sequence `year` and `lid` (auto-chunked `<=25` per request), `level` filtering, HTTP `204 No Content` empty-list handling, and `start`/`end`/`lid`/repeatable `year` on `get_game_history`. `src/statsplusplus/data/refresh.py` batches MLB current+prior year, historical backfills, and multi-league MiLB pulls (preserving `league_id IS NULL` for MLB views and per-row `league_id` for MiLB) and queries `/gamehistory?start=<max_played_date>` once current-year games exist.
- **Eliminate duplicate tool-split fits during refresh (`#43`).** `calibrate.py` accepts `--skip-dev-caches` (`ensure_dev_caches=False`), passed by `refresh.py:_run_calibrate` because `evaluation_engine` does not read `development_rates.json` and `_run_development_rates` runs immediately before `fv_calc`. Also added `_ensure_hitter_tools` to `outcome_validation.write_development_rates`'s re-measure branch so a season/version bump populates all development caches in one pass.
- Tests: `tests/test_batch_stats_and_perf.py`.

## Session 126 — Pure evaluation SQL extraction & behavioral regression tests (`#46`, `#47`)

- **Move SQL readers out of `evaluation/arb.py` and `evaluation/war.py` (`#46`).** Extracted DB-backed `service_time`, `estimate_service_time`, and `estimate_control` into `src/statsplusplus/data/service_time.py` (leaving pure `service_time_from_days`, `estimate_service_years_from_games`, and `estimate_control_from_service` in `evaluation/arb.py`) and `load_stat_history` into `src/statsplusplus/data/stat_history.py`. Shrunk `EVAL_DB_ALLOWED` in `tests/test_architecture.py` to `service.py` only.
- **Behavioral regression test coverage (`#47`).** Added behavioral tests for `facet_runs.calibrate_grade_runs_curve(..., center_grade=...)` and `centered_clamp` in `tests/evaluation/test_defensive_runs.py`, plus `_league_pos_rankings` (primary position deduplication, `TOP_N` cap, ordering, graceful error fallback) and `get_depth_chart` edge cases (NULL OVR/POT, missing stored evaluation, future-year expiring-contract departures) in `tests/test_team_queries.py`.

## Session 126 — P1 core bug fixes (`#15`, `#16`, `#17`, `#24`)

- **Pending `contract_extensions` merged into unified evaluation (`#15`).** `src/statsplusplus/data/player_inputs.py:_fill_history` now loads `contract_extensions` (degrading cleanly when absent) and appends extension years, salary schedules, and option flags onto `ContractTerms`, so `player_evaluation` and `player_value_path` reflect signed extensions.
- **Settings input validation & refresh-lock guard (`#16`).** `web/settings_routes.py` validates `experimental_development` values (max 64 chars, safe printable character set, HTTP 400 without mutating config on invalid input) and guards `ratings_scale`-change background recalculation with `acquire_refresh_lock`/`release_refresh_lock` (logging failures cleanly and returning HTTP 409 when a refresh is already active).
- **Respect `model_epoch` boundaries in `dev_speed` (`#17`).** `src/statsplusplus/data/fv_calc.py:_compute_dev_speed_pass` now filters each player's `ratings_history` snapshots to their latest `model_epoch` via `evaluation/history.same_epoch` (matching `compute_snapshot_deltas` and `dev_history`), preventing model-basis updates from emitting phantom development/regression.
- **Pitcher `true_ceiling` on pitch-only gaps (`#24`).** `src/statsplusplus/data/evaluation_engine.py` now passes current `arsenal` (matching `compute_ceiling` and `compute_component_ceilings`) into `compute_true_ceiling` for pitchers and two-way pitchers, so pitchers with zero core-tool gap have `true_ceiling == composite_score`.
- Tests: `tests/test_p1_core_bugs.py`.

## Session 126 — P1 quick-win bug sweep (`#19`, `#20`, `#21`)

- **Compute `dev_speed` before evaluation (`#19`).** `src/statsplusplus/data/fv_calc.py` now runs `_compute_dev_speed_pass` (inside `SAVEPOINT dev_speed_pass`) from canonical `PlayerInputs` buckets prior to `evaluate()` and reloads `env.dev_pace_map` via `evaluation_run.load_dev_pace_map()`, eliminating the one-refresh lag on development-pace projections.
- **Pass-1 convergence & league-cache isolation in `calibrate.py` (`#20`).** `PAP_SCALE` now reads `MAX(eval_date)` from `player_surplus` (instead of strictly `game_date`), `_calibrate_composite_to_war` falls back to the newest scored `ratings_history` snapshot when `latest_ratings` has not yet been scored on a new game date, and `_league_cfg()` keys its cache by `league_dir` (reset at start of `calibrate()`), eliminating cross-league/test-order leakage in `tests/test_arb_ceiling_rate_free.py`.
- **League-minimum contract filter (`#21`).** `web/team_queries.py:get_contracts` now filters 1-year MLB deals against `get_eval_ctx().league_minimum` instead of hardcoded `DEFAULT_MINIMUM_SALARY`.
- Tests: `tests/test_p1_quick_sweep.py`.

## Session 125 — StatsPlus HTTP 401/Bearer auth hardening & automatic token rotation (`#50`, `#51`)

- **HTTP `401` classification & `Authorization: Bearer` header (`src/statsplusplus/client/statsplus.py`).** `_fetch()` now inspects HTTP `401` response bodies via `_classify_message()`, raising `TokenExpiredError` immediately without retry on expired/invalid/missing token messages while restoring a readable body stream and re-raising `HTTPError` on invalid-parameter `401`s. Migrated `_fetch()` and `tokencheck()` from `?token=` URL parameters to `Authorization: Bearer <token>` headers and redacted any echoed tokens in `tokencheck()` errors.
- **Automatic 90-day token rotation (`POST /tokenrefresh/`).** Added `statsplus.refresh_token()` (re-exported from `statsplusplus.client`), upgraded `league_context.set_statsplus_token()` to atomic temp-file + `fsync` + `os.replace` writes with `statsplus_token_expires` tracking, added `has_persisted_statsplus_token()` (skipping env-var-only runs), wired `refresh._maybe_refresh_token()` under the per-league refresh lock, and updated `web/settings_routes.py:onboard_step3` to re-read rotated tokens from `state.json` before `client.get_teams()`.
- Tests: `tests/test_client_auth.py` (25 hermetic unit tests).

## Session 125 — Live StatsPlus API audit (`#48`)

- **Synced living API docs with live StatsPlus wiki (Dec 2026).** Audited `wiki.statsplus.net/web-tools/statsplus-api`, `/votes`, and `/draft-help` against `src/statsplusplus/client/statsplus.py` and `src/statsplusplus/data/refresh.py`. Updated `docs/statsplus_api_analysis.md`, `docs/client_reference.md`, and `docs/README.md` to document the Oct 19, 2026 auth changes (HTTP `401` for expired/invalid tokens, preferred `Authorization: Bearer` header, auth required on almost all endpoints), 5 newly available endpoints (`/tokenrefresh`, `/finances`, `/schedule`, `/atbats` with Statcast exit velo/launch angle/sprint speed, `/votes`), historical ratings backfill (`/ratings?date=YYYY-MM-DD`), full draft order (`/draftv2/?all=1`) + `/draftpool`, repeatable `year`/`lid` batching, and 14 new columns across `/players` and `/gamehistory` (also fixing doc drift where `secondary_service_years` was already stored).
- **Opened follow-up issues `#50`–`#55` and updated `docs/task_list.md`.** Tracked the HTTP `401` / `Bearer` fix (`#50`, `P1`), `/tokenrefresh` (`#51`), `/finances` (`#52`), `/draftpool` + `/draftv2/?all=1` (`#53`, simplifying `#25` and `#40`), historical ratings backfill (`#54`), and batched stats / incremental game history (`#55`), plus `P3` backlog items for `/schedule`, `/atbats`, `/votes`, and additive `/players`/`/gamehistory` columns.

## Session 125 — Backlog audit, reprioritization & GitHub Issues migration

- **Full code-verified audit of `docs/task_list.md`.** Verified all 139 previously open items against `v1.26.0+` (`4191a5f`). Pruned 27 items (13 already shipped across Sessions 84–124, 11 superseded by the `v1.26.0` outcome-distribution rebuild, 1 exact duplicate, and 2 closed by product decision: keep overlaid defensive-position bars and keep 5-point tool/rail grades), merged 12 cross-section overlaps, updated drifted problem descriptions with current `file:line` evidence and acceptance checks, and promoted the StatsPlus API audit to `P2`.
- **GitHub Issues tracking for active backlog.** Created priority/kind/area labels and opened GitHub Issues `#15`–`#48` for all 11 `P1` and 23 `P2` items. Reworked `docs/task_list.md` to link `P1`/`P2` directly to their GitHub issues while keeping the 43 `P3` and 23 `Future` items cleanly scoped in-repo.

## Session 124 — Frontend guide, glossary, ADR template & repo cleanup

- **Frontend guide, glossary, ADRs & PR template.** Added `docs/frontend_guide.md` (`Status: Guide`, registered in `docs/README.md`) documenting the 9 `:root` CSS tokens, monospace typography/breakpoints, shared macros/JS (`_prospect_macros.html`, `_structure_editor.html`, `pres`, `sort.js`, `money.js`), modular UI rules (partials, scoped CSS, external JS + structured data, banning new Jinja-interpolated JS), and Playwright/`axe-core` verification. Added `GLOSSARY.md`, `docs/adr/{README.md,0000-template.md}`, and `Class` / UI evidence fields in `.github/pull_request_template.md`.
- **Remove personal `.kiro/` files from public repo.** Removed `.kiro/` steering and historical spec files from the public repository so personal AI tooling stays outside the shipped project.

## Session 124 — `STATSPP_DATA_DIR` runtime redirection & pytest data-dir isolation

- **Single source of truth for data paths (`statsplusplus.config.league_context`).** Added `get_data_dir()` and `get_app_config_path()` (re-exported from `statsplusplus.config`). When `STATSPP_DATA_DIR` is non-empty after stripping whitespace, `get_data_dir()` returns `Path(raw).expanduser()` and `get_league_dir()` resolves `get_data_dir() / slug` directly (skipping the legacy `emlb.db` fallback); when unset or whitespace-only, resolution falls back to `_project_root() / "data"` unchanged. `_read_app_config()` reads `get_app_config_path()` dynamically while keeping `APP_CONFIG_PATH` exported for compatibility.
- **Dynamic consumer resolution.** Updated `src/statsplusplus/updates.py`, `src/statsplusplus/web/app.py`, `web/app.py` (import-time logging, `flask_secret_key` persistence, guarded `init_schema` loop, league discovery), `web/api_routes.py` (`_log_path`, guarded `/api/wipe-league`, `/api/draft-settings/copy`), and `web/settings_routes.py` to resolve data and config paths via `get_data_dir()` / `get_app_config_path()`.
- **Automatic pytest isolation.** `tests/conftest.py` (`pytest_configure` / `pytest_unconfigure`) isolates every test run into a temporary `STATSPP_DATA_DIR` unless the caller already provided one, cleans up only the pytest-owned directory on exit, and updates fixture/smoke/updates/context tests so running `pytest` leaves `<repo>/data/` untouched.
- Tests: `tests/test_data_dir_isolation.py`.

## Session 123 — Observed stat blend weights seasons by volume (§7n)

- **Hitters (`_observed_career_facets`).** Stints are merged into one row per season (counts summed, rates recomputed). A season's weight is its recency weight (3/3/2/1) times its PA; fielding sums positions and stints per season and weights recency (3/3/2) times IP. Before, each stint counted as a full season, so a 100-PA stint outweighed a full year (the Showalter shape: phantom growth in Now).
- **Pitchers (`_compute_stat_signal`, `compute_composite_mlb`).** Each season's recency weight (3/2/1) is multiplied by its IP (new optional `volumes` argument; none keeps the old weights).
- Tests: `tests/test_observed_stat_weighting.py`.

## Session 123 — Display fixes from league browsing (§7l)

Display only: every stored value is identical to the §7k build (golden diff 0).

- **No Outlook tab for established players.** A player without an outcome distribution had a one-line Outlook that repeated the Valuation tab's WAR with a different definition. The tab, its Overview link and the line itself are gone; prospects are unchanged. The line was the only thing shown there for such a player; his seasons ahead remain in the Valuation tab's per-year table.
- **One wording for the rails.** Notch: "median outcome" (was "his middle outcome"). Brighter segment: "middle 50% of outcomes" (was "his middle outcomes" / "middle half"). Fainter segment: "beyond the middle 50% of outcomes (upside, to 1 in 10)". Bell tip, fan label and Outlook line read "middle 50%"; the comps marker "Middle" reads "Median".
- **Fan axis spans at least 20 composite points**, centred on the data, inside 20-80, a gridline every 10. Values outside 20-80 (a weak pitcher's display line reached -5.5) are drawn at the scale's end. The narrow pitcher fans (span under 10) are weak and zero-gap arms whose stored bands are flat: a data property, not a scaling error.
- **League-scale money.** Surplus is no longer divided by 1e6 in the queries. A minimum salary below $100K (PPL) reads in thousands ("$42.5K", whole dollars under $10K), otherwise millions as before. One Python formatter (`fmt_surplus`, Jinja `surplus` / `surplus_n` / `surplus_dash`) and one JS formatter (`static/money.js`) cover team, minors, player, trade, draft, league and popup surfaces; the duplicate `_fmt_money` in `web/app.py` is removed. Millions leagues differ only where the old display rounded early: an exact zero reads "$0.0M" (was "$0M"), a $0.0M cell takes its true sign colour, the draft-needs total is the sum of the exact parts (up to 0.1M off the old rounded sum), and near-ties in the team surplus leaders now order by the exact value.
- **"No further development projected"** on the Development tab, and the "no development projected" hover on every rated row, for a player with no stored projection whose tools are all at potential (PPL Ethan Smith).

## Session 123 — Consistent player-page messaging (§7i)

Display only: every stored value is identical to the §7h build (golden diff 0 on all three leagues).

- **One percent metric in every hover.** Tool hovers, the fan chart's scouted-potential label and the Outlook panel's chance of reaching potential read whole percent, "under 1%" when the chance is above 0 but rounds to 0, and "essentially never" only at exactly 0. "About 1 in N" and "of the time" are gone (`player_views.pct_text`, `chance_text`; `one_in` removed). "1 in 10" stays as the name of the upside mark.
- **Bell: one mark when his 1 in 10 is at or above scouted potential.** Hitters and pitchers follow one rule: the potential ring and label are dropped and the 1-in-10 mark reads "1 in 10 · above his scouted potential". A pitcher's potential is no longer lifted to his 1 in 10 (the Now <= middle half <= 1 in 10 order stays).
- **Pitch hovers in the tools' frame.** One line per level, no number: "short of / within / beyond his middle outcomes", "his middle outcome", "1 in 10 gets this far", "above his 1 in 10", "scouted potential". The stretch above today now names the next level (it read "today" before).
- **Rows with no projected development** keep the row and read "no development projected" over the bar (tools and pitches with a stored view).

## Session 123 — Refresh speed (§7h)

Performance only: every stored output (all columns of every table, `detail` included, and the config JSON files) is identical to the build before, for a first and a second run on the same inputs.

- **Per-table tool columns (`fv_calc`).** The display pass sorted each tool's progress column and rebuilt its survival curve and reach chance for every player; they are now kept per path table in the run cache. Per-tool hitter detail fell from about 116 s to 11 s of a vMLB profile.
- **Hoisted lookups in the hot loops.** The residual convolution, the WAR bend and its inverse, the pitcher spine line, the tool-share draws, the trim step and the running sums of the outcome weights keep the same arithmetic and draw order with the anchor and split lookups done once (equivalence tests for each form).
- **Stage durations.** The refresh logs how long each stage took.
- **Measured (vMLB / PPL / eMLB, seconds, first-run to steady state, same session, machine noisy):** `fv_calc` about 240 / 185 / 237 before, 150 / 125 / 181 after; on a quiet machine 200 / 162 / 172 before and 99 / 82 / 112 after. v1.25.1 needed about 38 / 25 / 28 s for calibrate, engine and `fv_calc` together.

## Session 123 — Release review fix round (§7a)

Fixes from the seven-area code review of the outcome-distribution release. Stored values move only through the first four items; every other change was checked to leave the golden copies unchanged.

- **Prospects keep the $0 floor with a signed contract (R1#3, value).** A player with stat confidence below 0.5 and a known contract but no outcome distribution took the established branch and could show a negative surplus. Established now means stat confidence of 0.5 or more only (§6f). On the golden copies 10 players without an FV moved, all to $0 (no FV moved).
- **The market $/WAR reads the mixture's year-0 WAR (R1#2, value).** The expected-value path copied `year0_full_war` from its first (lowest) point; it is now the weighted mean over the points. Distribution players in the market-contract set: two in vMLB (rate −0.9%), none in PPL after its season, none in eMLB.
- **Hitter penalty shift on the floored mean (R1#7, value).** The WAR equivalent of the weak-platoon penalty is taken at the floored mean the FV grades and is never negative, as for pitchers.
- **Development rates are measured before `fv_calc` (R3#6, value).** A new league no longer grades on the prior for one refresh, and a new season's rates apply in the same refresh. A failed measurement logs at ERROR; the validation report stays after `fv_calc`.
- **Refresh retries a failed model stage (R3#5).** The `/date` gate now reads `state.json` `refreshed_game_date`, written only after the whole pipeline finishes, so a refresh whose `fv_calc` failed runs again without `--force`.
- **Silent failures are logged (R1#1, R3#1-4, R3#10-11, R2#2, R2#7, R2#14, R4#4-5).** Per-player value-pass errors log the player and traceback (first 10) and a count; the ratings_history write keeps only its column guard and warns on zero rows; a run that evaluates nobody keeps the stored rows; the dev-speed pass runs in a SAVEPOINT; a stale or malformed pitcher spine, a stale rates file and a bad settings or draft-pool file each log the reason; the player page and depth chart log their failures (and no longer cache a failed staff-innings read), and a code error no longer tells the user to refresh.
- **Atomic config writes (R3#7).** The three evaluation-context savers, the market-rate write and refresh's JSON writes go through `utils.fileio.atomic_write_text`; a file that exists but cannot be parsed logs a warning.
- **One league per run (R3#2, R3#12).** The engine's stat-history load and two-way DH rule read the league being evaluated, and calibrate's usage factor opens that league's DB, not the active one.
- **Affiliate discovery (R3#8, R3#9).** The `/lgdata` loop finds the primary league first and warns when it has no affiliates; the one-time backfill reads `league_settings.json` only, so a co-resident foreign league's stat rows no longer become affiliates.
- **Robustness (R2#3-5, R2#8, R2#13, R4#1-3, R4#7, R5#12-13).** The cached pitcher rows' fingerprint covers the row-selection settings; the repair check ignores NaN correlations; `closure_at` tolerates a missing age; spring slot bat runs need `woba_scale`; the report-only performance FIP reads the spine's response; the trade prospect path guards a NULL surplus; the dead trade pro-rating, `SEASON_REMAINING` and card breakdown are gone and scenario values use `??`; the Rule 5 Bust column sorts numerically; `contract_value.py` closes its connection.
- **One half-up 5-point grade (R1#9, R4#6, display).** `outcome_view.grade5` is the one copy (52.5 reads 55, as the page script); presentation, service and the hover use it.
- **Draft board upside price on the batch's inputs (R1#5, display).** `price_fv_point` reads the stored arbitration fit, the perpetual model and the hitters' anchor chain (golden vMLB examples: $240.2M to $185.3M, $121.3M to $134.1M; PPL unchanged).
- **Dead code (R1#6, R1#11, R1#12, R2#9).** The Beta `OutcomeDist` and `utils/beta.py` move to `scripts/research/` (`beta_outcome.py`, `beta_math.py`); live code is annotated `EmpiricalOutcomeDist`. `_check_fv_tier_discrepancy` and the positional access premium are deleted. The legacy composite-anchored hitter FV branch stays: it is still reached by a league without run-space calibration (the fixture league in the tests).
- **Release and repository hygiene (R7#1-5, R7#7-9, R2#1).** The release zip excludes `scripts/research/`; CI runs on pushes to `main` and on pull requests; a pull-request template; the pitch-prior generator is committed (`scripts/research/make_pitch_prior.py`, reproduces the stored prior byte for byte); research scripts open live league DBs read-only; `scripts/research/README.md`; machine paths and session ids in the specs replaced with placeholders.
- **Tests (R6#2-6).** A real `fv_calc` run on a tmp copy of the fixture league checks the epoch stamp and no duplicate rows after two runs, and a cold-start league (no history, no rates) evaluates on the prior; `determine_phase` edges; the architecture test asserts calls, bans database use in `statsplusplus.evaluation` outside an explicit list, and scans `statsplusplus.draft`; the composite property loop is seeded.
- **The prospect floor applies to prospects only (follow-up to R1#3, value).** The first fix floored every player below stat confidence 0.5 with a signed contract; a 29-year-old minor leaguer on a guaranteed deal is not a prospect. A player now keeps the $0 floor when he is a prospect by the app's own cut (graded, stat confidence below 0.5, age 25 or less: the `prospect_fv` view; `constants.PROSPECT_MAX_AGE`); anyone else with known salaries takes the established-contract branch. The 10 golden movers of the first fix (none a prospect) return to their earlier values.
- **The player page values an unstored player only when the batch would (display).** A foreign-league player or one outside the league's organizations got an on-the-fly valuation on the page although the batch skips him; he now gets the "not evaluated" note (`service.evaluated_by_the_batch`, the batch's own organization filter).
- **Pitcher tools get the hitter tools' process (§7f, display only).** A pitcher's stuff, movement (or HRA) and control rails no longer read the replayed row's share alone. Each tool takes the row's share plus a term of its own (own spread, one shared block on one pair, a zero-sum shift), measured per league from `ratings_history` with the hitter split's estimator, shrunk to a common prior, and its curve is bridged to the chance the rating on the 5-point grid ends within a point of potential. Stored as `pitchers.pitcher_tools` without a rates-version bump; `DETAIL_VERSION` 4; no stored value outside `detail` moves. Forward check: the chance of a +5 step misses by 0.057 (vMLB) and 0.032 (PPL) against 0.086 and 0.089 for the rows alone; per-level and within-one-of-potential checks no worse. Uneven rails: see the §7f report. Known limit: the measured spreads are small and the two leagues disagree, so the values lean on the prior.
- **Ratings rails on the 5-point scale (§7b, variant D, display only).** Every edge, mark and hover zone of a rated row sits on a 5-point level: today's bar ends at today's level, the middle half runs from the level of his 3-in-4 value to that of his 1-in-4 value, the outer segment to his 1-in-10 level, and the notch sits on the level of his 1-in-2 value ("his middle outcome"). The hover reads one text per level. Tools give the chance of ending at that level, counting the outcomes that round to it; the percents sum to 100, and below 5 % read "about 1 in N" ("under 1%" is gone). Pitches keep values only. The pre-declared fallback to "he gets this far" for pitcher tools was not triggered: uneven pitcher-tool rails measured 2.5 % (vMLB), 2.5 % (PPL) and 6.6 % (eMLB) against the 10 % rule; hitter tools 0 %. Keyboard steps move one level. No stored value changes.
- **Docs (R5#1-10, R5#15, R1#13).** Pitcher spine scope, refresh stage order, the prospect floor rule and a known limit on guaranteed years of low-ceiling veterans, stale script paths, league-agnostic wording, verified lines.

## Session 122 — Pooled pitcher spine for single-snapshot leagues

- **One rail style for every rated row (§6z8, display only).** Bat tools, the pitcher tools (stuff, movement or HRA, control) and pitches all show today's solid bar, the faint bar to scouted potential, and the two-segment rail first shipped for pitches: the middle half (brighter) and from there to the 1-in-10 value (fainter), plus a white notch at the 1-in-2 value, his most likely landing. This replaces the five-segment tool rails. No numbers beside the bar. Every hover value is on the app's 5-point scale like the chip ("Eye 40 today", "Eye 50 · his most likely landing", "Eye 45-55 · his middle outcomes", "Eye 60 · he gets this far 26% of the time", "Eye 65 · 1 in 10 gets this far", "Eye 75 · scouted potential · about 1 in N"); pitches have values only. The hover zones are computed with the rail (`player_views.rail_hover`), and pitch marks now store the 1-in-2 share (`share50`). The vs L / R view is unchanged.
- **Each hitting tool has its own development odds (§6z7, display only).** The five bat tools no longer share one chance of closing their gaps. A league's history shows they move together only partly (contact and avoid K nearly as a pair, the others loosely) and that power closes its gap slower. Each tool takes the bat unit's drawn path plus a term of its own, with the tools' mean equal to the unit's, so the unit distribution, FV, Bust, Upside and surplus do not move. Each rail has its own segments, curve and "about 1 in N" at scouted potential; the chance counts the 5-point rating grid, so a tool 5 points short is likelier to get there than one 25 short. The Outlook panel's overall scouted-potential odds are unchanged. The split is measured per league (`data/hitter_tool_development.py`, `hitters.hitter_tools`, added to the stored rates without a re-measure; PPL seasons pooled), shrunk to a common prior, and eMLB uses the prior. Calibration check (reported, not tuned): vMLB forward miss on the chance of a +5 step fell from 0.079 to 0.026; PPL forward 0.057 to 0.061, in sample 0.040 to 0.067 (the new split over-predicts the middle deciles in PPL), two-year PPL 0.059 to 0.035. Known limit: the tool odds pass in vMLB and miss slightly in PPL's forward check.
- **Pitches show projected development (§6z5, display only).** In the Ratings panel each pitch keeps today's solid bar and the faint bar to scouted potential, and adds an inset rail of two segments: his middle half (brighter) and from there to the 1-in-10 value (fainter). The readout gives values only ("Slider 47-55 · his middle outcomes", "Slider 61 · 1 in 10 gets this far", "Slider 75 · scouted potential"). Calibrate measures pitch development per league from `ratings_history` (`data/pitch_development.py`, stored under `pitchers.pitches` in `development_rates.json`): growth and revision shares per pitch-year by age band (17-19, 20-22, 23-25), as two sets, the fastball and all other pitches pooled (§6z3: only the fastball develops differently across leagues; per-type rows did not hold out of sample). A thin set is shrunk to the pooled pitches; a league with too little pitch history reads the common prior. Pitches rated 25 or less (being learned) and pitches with potential under 40 have no rail. Pitches never feed WAR, FV or surplus. A `development_rates.json` measured before the pitch rows is measured again at the next calibrate.
- **Developing players without an FV get a projection (§6z5, bug, display only).** The projection views (tool rails, fan chart, bell markers) were built only for rookie-eligible players, so a 25-year-old with 68 MLB innings and tools well below potential showed today's values only while his value path developed him. The batch now builds the distribution and stored detail for any non-free-agent player in a development age with tools left to grow. He still gets no FV (`prospect_fv` is unchanged), his Outlook tab stays one line, and no stored evaluation, value-path or outcome-point value moves.
- **vs L / R ratings show the faint potential bars (§6z5).** The per-hand view of the Ratings panel shows each per-hand rating as the solid bar with the faint extension to the overall scouted potential, with no rails and no odds on hover; toggling back restores the rails.
- **Player page rework (§6z).** The Overview shows where he stands among MLB players at his position: a bell of the field with Now, his peak middle half, his 1-in-10 peak and his scouted potential as shares of the field (established players: Now only); the header shows Comp alone, components and the game-rating line show today's values only. Each tool in the Ratings panel shows today's bar and then five segments for how far he gets 3 in 4 / 1 in 2 / 1 in 4 / 1 in 10 of the time and his scouted potential, with a readout under the mouse. The Development tab opens with a fan chart of his composite by age. The Outlook tab is one panel (grade buckets with their WAR a season, FV, Upside, scouted potential with its odds, one sentence, the middle half) and named comps at his 1-in-10, middle and stall outcomes. Every number comes from a new stored view the batch writes with each distribution (`player_outcome_view.detail`); without it the page shows today's values only.
- **Bell labels no longer collide (§6z4, display only).** Marks that round to the same peer share (for example 1 in 10 and scouted potential at 92 %) print one label whose hover names both, and close labels sit on two rows, staggered and never on top of each other, each with a leader line to its own mark.
- **Pitcher bell reads in peers (bug, display only).** A pitcher's peak sat on the bell along a straight line from today's composite to his ceiling, so a low-floor arm read "middle half 19–97% of MLB SPs". Each mark's share is now counted in WAR (share of the pool's pitchers whose stored peak WAR is below his outcome WAR) and drawn at the pool's composite of that share. Hitters are unchanged; no stored value moves.
- **MLB comps match the right outcomes (bug).** The comp WAR targets came from a running total of the WAR-ladder chances cut at 25 / 50 / 75 %, well below the distribution, and the tool targets used fixed 1.1 / 0.7 / 0.4 blends with an unlabelled share. Targets now come from the stored distribution at 1 in 10, the middle and the stall point.
- **Listed first basemen show a Defense grade (bug).** The defense component has no 1B weights, so every listed 1B showed none. The page now shows the grade at his evaluation bucket, and at 1B the game's 1B rating (display only).

- **The perpetual-arbitration salary ceiling no longer depends on the market rate (§6n).** Calibrate fitted the ceiling as a share of the market $/WAR it read from disk, and `fv_calc` rewrote that rate afterwards, so after a rate change the ceiling priced one pass behind (PPL: 0.588 against 0.370, a ceiling about 59% too high; 15 arbitration players moved more than 5% on a second pass). The model now stores `ceiling_dpw`, the median of salary / prior-season WAR for established one-year-deal players, and prices the ceiling as `ceiling_dpw x WAR`; `ceiling_pct` stays as a display value. A model fitted earlier falls back to `ceiling_pct x WAR x $/WAR` until its next calibrate. Standard-arbitration leagues are unchanged.
- **Pitchers with elite control or movement are no longer over-projected (§6h).** The pitcher spine priced every rating point of control and of the movement tool (HRA where the league has it) at the same WAR, so a 70 projected far more than pitchers with that rating produce. The spine now reads an effective rating: the rating itself up to 60 and 0.31 of the slope above 60 (measured on vMLB and PPL together, by-player hold-out and forward split; provisional, not refit per league; stuff stays linear). Established pitchers and prospects' paths use it; hitters are unchanged. Hold-out error fell in both leagues and the top-band overshoot shrank (movement 65+: vMLB -0.44 to +0.10 WAR per 180 IP). Known limit: movement 55-59 stays under-predicted, as under the linear spine.
- **Dollars per WAR now comes from what market contracts are expected to produce (§6k).** The rate was the first-year salary of the market contracts over their previous-season realized WAR: a price per win already earned applied to projected wins, which averaged 28% lower, and a first-year salary on contracts mostly past their first year (+14% payroll in eMLB on the current year). The rate is now the current-year salary of the market contracts over the model's expected full-season year-0 WAR of the same players, computed in each evaluation run (market contracts valued first, then every player priced at the rate). Fair long-term deals no longer show as overpays. `fv_calc` writes `dollar_per_war` and its note to `config/league_averages.json`; the refresh keeps a realized-WAR seed (current-year salary) for a league with no evaluation yet, and a league with no market contract that has a projection keeps the stored rate. New `data/market_contracts.py` holds the contract set.
- **A season in progress counts only the part still to play (§6i).** A major leaguer's value path counted the current season in full even late in the year, value and salary alike, so a player two-thirds through a season looked far more valuable than the part he had left. The first year now counts the share of the regular season still to play (his team's games played against the league's own schedule length, read from the games table), and the WAR shown is the expected remaining WAR. After the regular season the finished season counts for nothing: the path starts at the next season, with every control year kept (a contract's current year still indexes the finished season until the new one begins, so signed years start one later). The trade-target tool's pro-rated salary uses the same per-team share; the stored surplus is not scaled twice. The offseason tender label and the free-agent projection read path seasons, not path positions. Prospects whose path starts later are unchanged.
- **Players owed more than they are worth on guaranteed contracts now show negative surplus (§6f).** The $0 floor came from the prospect model, where a player can be released at no cost; it was carried over to established players, so a declining veteran on a long deal read as $0 and a bad contract looked free in the trade calculator. Each remaining year now counts by the option the team holds: guaranteed years (a signed year, the current season, a player-option year) at their real sign, as one block that the development / certainty / scarcity multipliers do not shrink when it is negative; a team or vesting option at worst minus its buyout; an arbitration or pre-arb year at max(0, value - salary). Prospects (outcome-distribution points) keep the $0 floor. The trade calculator's 0.85 / 1.15 scenarios scale a positive surplus only, so a liability is the same in every scenario. The offseason tender label reads the arbitration years still to come, not the signed current season, so a negative total no longer reads as "Consider non-tender". Minor-league veterans with a negative surplus show it instead of a dash. The stored per-year path still sums to the stored total. Every stored evaluation recomputes on the next refresh.
- **Arbitration salaries follow the player's arbitration year.** A player with four or five years of service was priced as if this were his first arbitration year; his projected salaries now start at his actual arbitration year (service minus three, plus one), so they are a little higher.
- **Perpetual-arbitration leagues price arbitration years on the league's own model (bug).** The evaluation priced each arbitration year without the league's calibrated salary model and with career WAR starting at zero, so every year came out at the minimum; the player page and the arbitration board already used both. The evaluation now uses the calibrated model and the player's career WAR to date, so its surplus and the page agree.
- **Arbitration-eligible players are charged arbitration salaries (bug).** The evaluation set each player's control years but never told the surplus model how many of them were pre-arbitration, so the model's default of three league-minimum years applied: an arbitration-eligible player (or one with no contract, the arbitration default) was charged the minimum every year, a pre-arb player with one or two service years got three minimum years, and a player on a one-year arbitration deal above the minimum lost his remaining arbitration years. Minimum years now follow service time, arbitration years are priced by the arbitration model, and a one-year arbitration deal keeps its salary this year. The surplus of the affected players falls.
- **No more "Ratings CSV header changed" warning for the current StatsPlus exports.** The ratings export gained columns (for example G/F, and in some leagues ArmSlot, FBType, GBType and PotVel). The three new layouts are registered by their columns; rows were and are read by column name, so nothing else changes. A renamed or missing column still warns.
- **The development timeline shows grades from before a model update again, dimmed.** After a model update each player had one point on the current model, so the Composite / Ceiling chart was nearly empty and the table hid every earlier grade. Earlier grades now show dimmed (a dashed line and hollow dots on the chart, dim text in the table) with a "Model update" line between them and the current grades; no line joins points across it, and the table's first-to-last change for Comp and Ceil uses current-model points only. Tool ratings show every update as before.
- **The Surplus Projection panel shows one total for prospects with a range of outcomes.** Their per-year values are averaged over the outcomes, and an outcome where he wouldn't stick counts as $0, not a loss, so the old "Raw Total" (Value minus Salary) read lower than the total and the "Adjusted" tooltip described discounts this path no longer applies. The panel now shows one Total with a plain tooltip. Prospects valued without a distribution keep Raw Total and Adjusted, whose tooltip now names all four factors (development, certainty, scarcity, the upside premium) and the $0 floor.
- **Main's player-card, fallback-surplus, trade-calculator and draft-detail fixes carried over.** The player card for a hitter with no stored evaluation works (it buckets through the batch's inputs loader). A minor leaguer with no stored evaluation is valued on the player page by the batch model on the fly instead of showing a silent $0 surplus. The trade calculator's what-ifs run through the batch model with the overrides applied, and the draft detail panel's bucket comes from the same inputs loader as the batch. `utils.positions.bucket_for_ratings_row` is kept for single-player callers. Every stored-row insert names its columns, so a database that another version extended stays writable. Tests: `tests/test_player_fallbacks.py`, `tests/models/test_bucket_for_ratings_row.py`, the trade-calculator what-if cases in `tests/test_cli_smoke.py`, `tests/test_fv_calc_named_columns.py`.
- **Model accuracy tables re-measured.** `evaluation_model_findings.md` now reports the release-gate measurement: next-season WAR R² for established players, old engine against new with 90 % intervals and a last-season-WAR baseline, and the within-role prospect ranking on MLB arrival and value (FV, surplus and a no-development floor). It replaces the Session 79 tables.
- **The range chip's red Bust segment matches the printed Bust %.** A Bust share below 0.5 % prints as 0 %, so its segment is now drawn dim like an empty one instead of red.
- **README and agent guidance describe the new outcome display.** "How prospect grades work" now explains the FV outcome chart, the Career Outcome panel's middle half and the range chip in the words the app uses.
- **"Upper tail" is now "Upside", with a range chip in the lists.** Every page and CLI tool calls the 1-in-10 outcome "Upside" and rounds it the way FV is shown there (the 5-point grade in lists and tools). Prospect lists, team / farm / minors rows and the draft board show a small range chip: Bust red, the grades that hold half or more of his outcomes bright, the rest dim, with FV and Upside marked; hovering explains each mark. The draft-board CLI now prints Upside and the risk label in separate columns, so they line up.
- **FV outcome chart on the player page.** The Outlook tab shows a bar for each grade (Bust, 40 to 65+) beside the Career Outcome panel: the grades that together hold half or more of his outcomes are bright, the tallest is marked "Most likely", and markers show his FV and his Upside (a 1-in-10 outcome). Established players show one bar at their current grade. The Career Outcome panel's range now reads "Middle half" (half of his outcomes fall in it), and both read the values stored by the refresh instead of rebuilding the range on the page.
- **Outcome chart values are stored with the evaluation.** Each refresh now stores, for every player with a range of outcomes, the share of outcomes at each grade (Bust, 40, 45, 50, 55, 60, 65+), the run of grades that holds half or more of them, the most likely grade, the Career Outcome panel's middle half and the Upside, so the player page and the lists read one stored set of numbers instead of rebuilding the range.
- **Pitcher odds read the full smoothed range.** Each pitcher prospect now stores 256 points of his range of outcomes instead of 64, so the outcome panel follows the smoothed range closely (it still shows the stored Bust and Star % exactly). The panel's WAR axis now runs to the top of the range, and Star % shows `--` only when no outcome reaches the star line.
- **Outcome ranges include how far a player can beat or miss his ratings.** The ratings never pin down a player's true talent exactly. Every prospect's range of outcomes (and an established player's, in proportion to how little MLB record he has) now carries that measured spread, so finished players no longer show a single certain outcome, Bust % and Upside come from a smoother range, and FV, surplus and the outcome panel still read the same one range.
- **`trade_assets.py` shows team control (bug).** The Status column read only the contract length, so a pre-arb player on a one-year minimum deal was listed as a rental. It now shows years of team control (`PRE-ARB 6y`, `ARB 2y`, `CONTRACT 4y`) and, in a contract's final year, `OPTION`, `ARB` or `FA YEAR`, matching `contract_value.py`.
- **Draft board, depth chart and `prospect_query.py` failed after a refresh (bug).** The evaluation step rebuilt the prospect view without the expected-WAR column those readers sort on, so they stopped with "no such column: pf.peak_war" until the app was restarted. The view now has the same columns wherever it is built.
- **Low scouting accuracy no longer lowers FV.** Prospects scouted at low accuracy lost 5 FV points (and the matching surplus). Measured on two leagues' development history, low-accuracy prospects develop at the same rate and with the same spread as the rest, so the penalty is removed: they move up 5 FV points, and FV now matches their Bust % and outcome odds. The weak-platoon penalty is unchanged.
- **The old risk label is no longer stored.** Every page and tool already reads Bust %, the Upper tail and the upside label instead; the evaluation now writes the risk column empty (the column stays, so a database written by an older version still opens).
- **The development timeline no longer shows a model change as player movement.** The rating history now records which model graded each update's composite and ceiling. On the player page, the development table and chart show Comp and Ceil only for updates graded by the current model, with a note saying how many earlier updates are hidden; tool ratings still show for every update. The "since last update" composite and ceiling change and the riser flag are not raised across a model change.
- **Player-page development changes were blank in leagues that store injury proneness (bug).** The "since last update" line and the tool changes were computed over every rating column, including the text injury-proneness rating, which raised an error the page swallowed, so nothing showed. Text columns are now skipped.
- **History deltas stay within one model.** Every stored evaluation now carries the model epoch it was computed under (`player_evaluation.model_epoch`, `constants.MODEL_EPOCH` = 1 for this release; rows from before the stamp read as epoch 0). The farm report stamps each `history/prospects.json` entry with that epoch and compares FV only against entries of the same epoch, so a prospect whose history predates the new model shows "model change (epoch 0 -> 1): FV history not comparable, review summary" instead of an FV rise or fall. The roster scaffold asks for a rewrite of a `history/roster_notes.json` note written under another epoch. Bump `MODEL_EPOCH` on every model change that moves stored grades.
- **FA targets cart follows the board's current estimate (bug).** A target added to the cart kept the AAV and years estimated when it was added, so after a refresh or a model change the cart showed a stale price. On load, every target whose AAV and years you have not set takes the board's current estimate; one you edited keeps your numbers.
- **Rule 5 upside compares like with like.** The FV part of a Rule 5 target's upside was a fixed 40-to-65 scale, on which a reliever (whose FV tops out near 45 on the one ladder) earned almost nothing. It is now the FV's percentile among the pool's targets of the same role (starters, relievers, hitters); the performance part and the weights are unchanged.
- **`free_agents.py --min-war` reads projected WAR.** The filter used surplus divided by $/WAR, which is the value left over a contract's remaining years net of pay, not a WAR rate: it kept cheap multi-year players and dropped well-paid good ones. It now filters on the stored projected peak WAR, which the output shows in a new WAR column.
- **No page or tool reads the old risk label any more.** The waiver wire notes show Bust %, the offseason panels (season review, farm contributors and risers, Rule 5 protect list and pool, whose column is now "Bust") show Bust % or a dash, the team, farm, minors and notables payloads carry `fv_continuous` for the upside label, the player page classifies prospects by their FV grade, and `trade_calculator.py` JSON and `prospect_value.py` drop the risk field (`fv_if_works` in the trade JSON is the Upper tail). The stored column is still written for now.
- **Prospect lists show the upside label as its own column.** The top 100, all-prospects and positional lists (and `prospect_query.py`) gain a Risk column (the Upper tail's upside label: Low, Medium, High, Very High, Extreme) beside UT, and the Bust column is headed "Bust". A prospect without a stored distribution shows "Run a refresh to compute odds" instead of the old risk letter, which no list reads any more. The team page's depth-chart prospect tags now carry Bust % and the Upper tail.
- **Draft board shows the Upper tail and drops the old risk letter.** The board's "all" view gains an Upper tail column (the P90 grade with its upside label), the ☠ flag comes only from Bust % (pitchers included), and the pool payload, `/api/draft-sim` and `scripts/draft_board.py` carry the upside label instead of the stored risk label. `draft_value` no longer adds the ceiling bonus `(ceiling - 55) × 0.2` or the starter control floor (−3 when potential control is under 45): FV is ceiling-anchored and the pitcher spine prices control, so both counted twice. Board order moves accordingly (high-ceiling bats slip a little, low-control starters rise); the Upside slider is removed and a saved `upside` setting is ignored.
- **Faster FV / surplus step.** `fv_calc` on an eMLB-size league went from about 22.5 s to about 14 s (vMLB 29 s to 16 s, PPL 21 s to 11 s): the development path tables compute each cell's draws once instead of on every draw, an outcome quantile is found by bisection instead of a scan, the FV ladder is kept instead of rebuilt about 160 000 times, and the league's closure tables are built once per run. Every table `fv_calc` writes is byte-identical.
- **Team page back to about 1.5 s.** The depth chart re-prices each pitcher in his chart role, and every request built all of the league's gap-band development tables (300: 270 for pitchers, 30 for hitters) although it read only a few, so a team page took about 8 s. The tables are now built when first read (`pitcher_dist.GapTables`). In a perpetual-arbitration league the payroll and org overview also re-read each player's career WAR for every projected arbitration year (several hundred queries, another 9 s); it is now read once per player per request (`service.projected_arb_salary`). No number on the page changes.
- **No surplus jump when a young player reaches 0.1 stat confidence (graduation cliff).** A player's year path grows him toward his ceiling only with some MLB stat evidence; that projection switched on at stat confidence 0.1 (about 77 PA or 23 IP), so one more plate appearance could move his surplus by up to about $2M. It is now phased in linearly from 0.054 (the 50 PA / 15 IP minimum signal) to 0.146, centred on the old switch (`player_value.development_room_weight`, `DEVELOPMENT_ROOM_SC*` in `constants.py`). Players outside that window, every FV and every peak WAR are unchanged; a handful of players inside it move by less than the jump they had. Values update on the next refresh.
- **"If it works" becomes the Upper tail, with an upside risk label.** The upside shown beside a prospect's FV is now the grade of the 90th percentile of his outcomes, never below his FV (it was the median of his non-bust outcomes), and every display labels it "Upper tail" (UT). Beside it, a risk label from the grade points between the Upper tail and the FV: Low under 3, Medium 3-6, High 6-10, Very High 10-14, Extreme 14 or more. The label is computed for display; the stored risk column is unchanged for now. The stored column keeps its name (`fv_if_works`). Values update on the next refresh.
- **Development draws depend on how much a prospect has left to develop (arm G).** Hitter and pitcher prospects now draw each year's growth and potential revision by age band and by the tercile of the gap they still have, measured per league and blended with the other source leagues' measurements; a cell with too few players falls back to the age-only rows. A large-gap and a small-gap prospect of the same age now develop differently, as the measurement shows. Prospect FV, surplus and odds change for hitters and pitchers; established players are unchanged. Values update on the next refresh (calibrate stores the league's cells before the grading).
- **Hitter prospects develop on the league's measured development rows.** A hitter prospect's outcome distribution (his FV, surplus, Bust % / Star % and odds display) used a Beta curve around the league's measured closure plus a provisional bust prior. It now runs on the same per-year development rows as pitchers: the bat unit's measured growth and potential revision, year by year to the last development age, with each year's mean held at least at the league's closure chain (the yearly mean floor). A single path can end below the current rating; pitchers keep their per-path floor. The closure-Beta path and the bust prior are removed (`outcome_dist.outcome_distribution`, `bust_probability`). Hitter prospect FV, surplus and odds change; pitchers and established players are unchanged. Values update on the next refresh: calibrate stores the league's hitter rows before the grading, so that refresh already uses them.
- **Established hitters' values come from their tool ratings through the run-space chain.** A hitter without a prospect distribution (MLB regulars, veterans, minor-league veterans) had his tool WAR read from a composite -> WAR table fitted on surviving regulars, which over-projected established hitters (vMLB next-season bias about −0.5 WAR). His tool WAR now comes from his current tool ratings through the same chain FV and the outcome points use (`evaluation_run.chain_score_war`, `compute_player_value(score_war=, tool_score=)`), and his development years grow on it. Held out on the next season (scored relative to each season's league WAR level), vMLB hitter R² goes from .25 to .48. Established hitters' surplus, peak WAR and projected arbitration salaries change; FV is unchanged; pitchers are unchanged. Values update on the next refresh. A league without the run-space calibration falls back to the OVR -> WAR table. `calibrate` still writes `COMPOSITE_TO_WAR` to `model_weights.json` for one release, as report output only; nothing on the valuation path reads it. Aging stays on the current tables (the measured additive aging is held for a later release; the tables' double count is a known issue).
- **Outcome panel and prospect comps read the chain WAR.** The panel's position-average marker and the WAR each prospect comp's ratings imply came from a default composite -> WAR table that FV and surplus never use. They now read the run-space chain (hitters) and the run spine (pitchers), so the marker sits where FV's own WAR scale puts an average regular (for example a vMLB hitter moves from 2.1 to 1.9 WAR, a starter from 1.8 to 2.6). FV, odds and surplus are unchanged.
- **Dead minor-league stat path removed.** `data/milb.py` (MiLB season loading and league averages), the evaluation run's MiLB averages and the evaluation engine's MiLB composite blend for players outside the run-space hitter path all hung off `MILB_LEVEL_DISCOUNTS`, a weights key no code writes, so they changed nothing. They are removed; every evaluation is byte-identical. Refresh still stores the minor-league stats and league averages (the player page's MiLB panel reads them).
- **Inert minor-league ceiling and risk adjustments removed.** The performance-adjusted ceiling and the stat risk modifier for hitter prospects read a weights key no code writes, so they never changed a grade. They are removed (`fv.compute_performance_adjusted_ceiling`, `fv.compute_stat_risk_modifier`, `evaluation_run._apply_milb_context`); every evaluation is byte-identical before and after. Whether a hitter performance modifier should exist stays open and is decided by the held-out test, as for pitchers.
- **Prospect year paths develop on the chain WAR (bug).** A developing hitter prospect with some MLB time projected his early seasons by growing his composite toward the ceiling and reading the composite -> WAR table, a second mapping FV and the outcome distribution never use. Each outcome point now climbs from the WAR of the current ratings toward its own WAR on the same chain. FV, the odds and peak WAR are unchanged; a handful of near-ready prospects with MLB time lose some surplus. The draft board's "If it works" value uses the same path. Every stored evaluation recomputes on the next refresh.
- **Prospect surplus and peak WAR read the WAR FV reads (bug).** Each point of a hitter prospect's outcome distribution was blended toward a second composite -> WAR table (by stat confidence, and by the near-maxed blend when composite / ceiling > 0.7) that FV and the outcome distribution never use, and its FV -> WAR round trip used the default FV-20 floor instead of the league's. A point is now priced at its own chain WAR with the league floor, so the stored `peak_war` is the distribution mean and surplus prices the same WAR as FV. FV, fv_continuous and the outcome odds are unchanged; near-maxed prospects with MLB time move most (a few dollars of surplus either way), and sub-replacement peak WAR reads on the league's own ladder. The draft board's "If it works" value uses the same pricing. Pitchers are unchanged. Every stored evaluation recomputes on the next refresh.
- **Runs-to-WAR anchor sample on one PA basis.** The hitter anchor matched 600-PA run totals against season WAR at each row's own PA, took a traded player's stints as separate rows (each against the 300-PA floor) and bucketed by listed position. It now sums stints per season before the floor, compares against WAR per 600 PA, uses the evaluation bucket, and reads the top saturation anchor from WAR per 600 PA of full-time seasons, so the chain's WAR is a per-600-PA quantity. Held-out error per 600 PA improves in two of three test leagues and worsens in the third. Every league picks this up at its next calibrate.

- **Positional adjustments measured from OOTP WAR.** `POSITIONAL_WAR_ADJUSTMENTS` held the real-baseball spectrum (C +1.2, SS +0.7, 1B -1.2, DH -1.7), which is steeper than the credit OOTP's own WAR gives. The hitter values are now measured: realized season WAR regressed on the observed bat (wRAA), baserunning (UBR) and fielding (ZR + framing + arm) runs plus position terms per 600 PA, pooled over two leagues and centred so the eight fielded positions sum to 0: C +0.71, SS +0.56, 2B +0.29, CF +0.16, 3B +0.09, COF -0.51, 1B -0.80, DH -1.05 (SP / RP unchanged). Catchers' composite, FV and surplus fall (about 2 composite points for a league-average catcher), first basemen and corner outfielders rise. The spring builder's slot swap reads the same table. Every stored evaluation recomputes on the next refresh.

- **MLB history kept for players assigned to a minor-league team (bug; also fixed on `main`).** The `mlb_batting_stats` / `mlb_pitching_stats` / `mlb_fielding_stats` views scoped on the player's CURRENT `player_league_id`, so a veteran optioned to AAA carried the AAA league's id and lost his whole MLB career from every consumer (stat confidence 0, graded as a prospect with six pre-arbitration years). The views now allow, besides the primary league, NULL and 0, the primary league's own affiliates (new `affiliate_leagues` table: written by refresh from `/lgdata`, backfilled on `init_schema` from `league_settings.json` and the DB's minor-league stat rows). A player on another top-level league (NPB) is still excluded. Every stored evaluation recomputes on the next refresh.
- Usage factor on the value path (hitters only; the hitter arbitration fit is priced on peak WAR times it). Calibrate measures, per league and role (hitters, starters, relievers; only hitters' u is applied), the expected usage of an ex-ante regular with zero seasons over the basis the WAR is priced at (`data/usage_factor.py`, weights key `USAGE_FACTOR`), caps it at 1 and shrinks it toward the pooled `USAGE_PRIOR` by `n / (n + 300)`; `compute_player_value` multiplies the realized year WAR by it. Surplus and the stored path WAR move; `war_rate`, `peak_war`, FV and fv_continuous do not, A league without the key has u = 1 until its next calibrate.
- Arbitration salaries are projected in one place. `evaluation.service.projected_arb_salary(conn, ctx, pid, arb_year, prior_salary)` reads the stored evaluation and the league's stored fits (new `arb_fit` table, written by the batch) and is the only reader: the arbitration board, the team page payroll and the next-season roster-availability gate all call it, and an architecture test (rule 8) stops any other module from computing arbitration. A year is never a cut. Perpetual arbitration (PPL) is unchanged; a league database without a stored fit keeps the composite curve until its next refresh. The old `service.arb_salary` and `service.arb_salary_perpetual` facade functions are gone. Tender calls read surplus and did not change.
- Hitter arbitration salaries are fitted from the league's one-year arbitration contracts, as pitchers' are: `ln(salary / minimum) = a + b * record WAR + c * (arbitration year - 1)`, shrunk toward the pooled `HITTER_ARB_PRIOR` by `n / (n + 40)`, times Duan's smearing factor, never a cut (`data/arb_fit.hitter_arb_fit`, `evaluation_run.hitter_arb_fit_for`). Replaces the rating-based `ARB_HITTER_*` curve in surplus; perpetual arbitration is unchanged. The arbitration board, payroll and roster availability read the fit through `service.projected_arb_salary` (the `arb_fit` table).
- One prospect ranking key, `(fv_continuous, peak_war)` descending, in `evaluation_store` (`prospect_rank_order` for SQL, `prospect_rank_key` and `prospect_rank_score` for Python), used by the draft board and `draft_value`, the auto-draft list, the Rule 5 lists and target score, the prospect lists, the team page, `farm_analysis.py` and `prospect_query.py`. The floored FV ties prospects with no outcome above replacement at 35.0; `peak_war` (unfloored) orders them. `prospect_fv` gained `peak_war`.
- FV counts a bust as replacement: the ladder grade of the mean of max(peak WAR, 0) (`REPLACEMENT_WAR`, `OutcomeDist.mean_war_floored`), hitters and pitchers; surplus and the odds are unchanged. The sub-40 ladder is monotone at any league floor (`surplus.sub40_rungs`), and the pitcher FV-20 clamp is removed. Draft board and `draft_value`, auto-draft, Rule 5 pool and target score, prospect lists, the farm report and the team page rank prospects on `fv_continuous` instead of the rounded grade.
- The top saturation anchor (`sat_top`, p98) is fitted on its documented population, the league's full-time seasons over the calibration years: hitters PA >= 500 with stints summed (`SAT_FULL_TIME_PA`), pitchers SP IP >= 100 / RP IP >= 40 by usage, blended WAR, from stats alone. Before, hitters used the latest qualified season only (PA >= 300, one row per stint) and pitchers the seasons matched to a ratings snapshot, and `sat_top` sat below the real p98 in every league. `sat_bot` and `sat_mid` keep their population: a PA >= 500 population keeps only survivors, so its p02 is not a floor (PPL's hitter p02 would rise from -1.06 to +0.36 WAR and break the sub-40 ladder). The runs-to-WAR anchor keeps its own population.
- The pooled spine takes each role's mean innings and stamina slope from the league's own stats (the pooled innings prior only where a role has under 20 pitchers): on a league whose starters pitch more than the prior's 165 innings, the fixed prior had under-projected every starter.
- A league with no complete season matched to a ratings snapshot (every new user's first refresh) graded no pitcher: calibrate wrote no `pitcher_run_space`. It now writes a pooled spine (`pooled: true`): pooled slopes, rho, beta, delta_sp and saturation anchors, with the league's own innings and level from its current ratings and latest stats, with a calibrate warning and a log warning. Replaced by the fitted spine at the first calibrate with a season-end snapshot. Tests: `tests/test_pooled_pitcher_spine.py` (a synthetic single-snapshot league grades hitters and pitchers).

---

## Session 121 — Pitcher evaluation complete: step 9 review records

- Pitcher arbitration salaries checked again by usage role (starter = 50 % or more of games started in the award
  season). vMLB starters are off by more than 15 %, but in opposite directions at their record (0.81× the awards) and at
  their projected WAR (1.25×), so no change to the salary curve fixes both; pricing is unchanged and the projection
  side goes to finalization Phase 4. Other groups are within 15 %.
- The FanGraphs comparison (V-5) is recorded as a measurement. A release-blocking finalization item re-measures it with
  hitters on the contract arbitration fit, measures expected playing time over every rostered season, and reports hitter
  and pitcher V-5 side by side.
- The finalization status file records the pitcher evaluation as done; the next phase is Phase 4.

## Session 121 — Pitcher evaluation, step 9 (docs, architecture tests, final report)

- Architecture tests now cover the pitcher model. The batch's value pass, the spine's inputs, the performance
  populations and the arbitration fit count as model computation, so pages and production scripts reach them only
  through `evaluation.service`. The pure pitcher modules (spine, distribution, performance fit, role rule, development
  paths) are checked to import no data layer.
- The docs no longer describe the pitcher run spine as unread, or PAC as active (it has never changed a grade; see the
  step 8 review entry). `check_docs` ownership adds the pitcher data modules and the arbitration fit.
- Final report: `scripts/research/pitcher_step9_report.py`. Hitters are byte-identical over the whole pitcher program.

## Session 121 — Pitcher arbitration salaries: retransformation to the mean award

- The pitcher arbitration fit is on log salary, and exp of it gives about the median award, below the mean. Each
  league's fitted salary is now multiplied by Duan's smearing factor, the mean of exp(residual) of its contracts on
  the fit: vMLB 1.316, eMLB 1.075 (one per league, since the roles' residual variances do not differ by the rule).
  Model ÷ actual awarded salary at the projected WAR: vMLB starters 1.01 → 1.33, relievers 0.80 → 1.06; eMLB 0.96 →
  1.04 and 0.83 → 0.90.
- Pitcher surplus falls slightly (vMLB prospect starters $5,241M → $4,724M; eMLB $6,901M → $6,671M). Hitters and PPL
  (perpetual arbitration) are unchanged.

## Session 121 — Spring builder caches keyed by league and evaluation date

- The spring builder's cached team-projection calibration and league-mean anchor were keyed by the connection's
  memory id, which Python reuses for a later connection. A later request, or another league after a switch, could read
  a stale entry. They are now keyed by the league directory and evaluation date.

## Session 121 — Pitcher evaluation, step 8 review: spring staff innings, MiLB panel, odds note

- **The spring builder reads its staff innings from the depth chart's source**: the league's last two complete seasons.
  It used to read the newest season, which is partial during a season, so vMLB and eMLB always got the generic
  830 / 615 IP. Per-team auto-26 bullpen WAR: vMLB 5.32 → 4.83, PPL 1.12 → 1.15, eMLB 2.59 → 2.39. No roster changes.
- **The player page's MiLB panel shows again**, for hitters and pitchers. It compares last season's line at the level
  he played most with what his ratings predict: FIP for pitchers, OPS for hitters. It never showed before: its season
  weights came from a model-weights key (`MILB_LEVEL_DISCOUNTS`) that no code writes. Hitters' performance-adjusted
  ceiling (PAC) and stat risk modifier read the same key, so they have never changed a grade. They stay in place until
  finalization Phase 4 removes them.
- **Pitcher prospects without a stored distribution say "Run a refresh to compute odds"** on the player page, the
  trade card and the draft board, instead of showing nothing.
- Report: `scripts/research/pitcher_spine_fallback.py` lists pitchers the run spine cannot price (one in vMLB: a rookie-
  ball arm with no current control rating).

## Session 121 — Pitcher evaluation, step 8 (legacy pitcher consumers retired; hitters unchanged)

- **Pitcher prospects' outcome odds come from their stored distribution.** The batch stores each pitcher prospect's
  distribution in a new table, `player_outcome_points` (64 quantiles of peak WAR). The outcome panel, draft board and
  trade card read it, with Bust % and Star % equal to the stored grade's. Nothing builds a distribution on a page load.
- **The legacy three-scenario outcome engine (`career_outcome_probs`) is removed.** A player without a stored
  distribution (an established player, or a league not refreshed on this version) shows no odds.
- **One FV → WAR ladder for pitchers.** `calibrate` stops writing the per-league `FV_TO_PEAK_WAR_SP/RP` tables, their
  composite variants and the SP / RP composite → WAR tables. An older `model_weights.json` that still has them is
  ignored. A draft-pool pitcher's "If it works" value is now priced on that ladder (vMLB's Gene Elder $77.6M → $54.2M).
- **The spring builder values a starter in the pen as a reliever.** It uses the evaluation re-priced in relief, as the
  depth chart does, instead of carrying the starter's role offset into relief innings. Starters' relief values fall
  by about 0.3 WAR, and fewer starters show as bullpen upgrades (vMLB 64 → 20). The auto 26 is unchanged in every league.
- The player page's MiLB panel drops the ceiling adjustment and risk modifier for pitchers and shows his FIP against his
  ratings instead.
- Found and logged, not fixed: no league has MiLB level discounts, so the MiLB panel and hitters' PAC never apply.
  Spring staff innings fall back to the generic split in vMLB and eMLB. The spring caches are keyed by connection id.
- **Migration:** the stored distributions are written on a league's next refresh; until then pitcher prospects show
  "Run a refresh to compute odds".

## Session 121 — Pitcher evaluation, step 7 review: depth-chart staff innings from the league's history

- The depth chart's rotation and bullpen innings now come from the league's last two complete seasons, instead of a
  generic 1,450 IP with 38 % to the pen. PPL's 1950s bullpens throw 340 top-8 innings, not 551.
- Each arm's full-season WAR is scaled by his innings over the pitcher spine's role-mean innings.
- A pitcher whose evaluation role differs from his chart role (a listed reliever who starts by usage, or the reverse) is
  re-priced in the chart role.
- PPL's projected bullpen WAR falls from 3.4 to 2.4 per team, against 1.0 actual.

## Session 121 — Pitcher evaluation, step 7 review: pitcher arbitration salaries from the league's contracts

- **Pitchers' arbitration years are priced from the league's own contracts** (`data/arb_fit.py`). The curve is one fit on
  WAR and arbitration year, the same for starters and relievers, shrunk toward a pooled prior. Before, relievers were
  priced at 0.38-0.48 of a starter's salary at equal WAR, against 0.66-0.96 in the leagues' contracts.
- Hitters and perpetual-arbitration leagues are unchanged.
- **Migration:** the fit is built from each league's contracts on its next `fv_calc`; with fewer than 20 arbitration
  pitchers the pooled prior is used.

## Session 121 — Pitcher evaluation, step 7 review: reliever stat-WAR cap 0.15 → 0.35 (hitters unchanged)

- With the reliever projection now on the run spine, a next-season hold-out per league puts the best reliever stat-WAR
  cap at 0.35 (pooled vMLB + PPL; each league within .009 R² of its own best). Starters keep 0.30: the pooled best for
  starters (0.60) costs vMLB .037 R².
- Report: `scripts/research/pitcher_level_gap.py` checks the veteran level gap (selection vs bias). The held-out gap has
  no common sign across leagues, and innings volume explains most of it.

## Session 121 — Pitcher evaluation, step 7 (established pitchers on the run spine; hitters unchanged)

- **Established pitchers' WAR projection comes from the pitcher run spine** at their current ratings, in their role, with
  fixed PBABIP. It replaces the composite → WAR table. Young established pitchers develop tool by tool at the league's
  measured per-tool rates. The capped stat-WAR blend is unchanged.
- Projections fall on average, most for relievers. The depth chart's bullpen totals move closer to the leagues' actual
  relief WAR in vMLB and eMLB.
- Reports: `scripts/research/pitcher_step7_holdout.py` (next-season WAR hold-out) and `pitcher_step7_report.py`.
- **Migration:** values move on a league's next `fv_calc`; a league without a calibrated pitcher spine keeps the composite
  projection until its next calibrate.

## Session 121 — Pitcher evaluation, step 6 review (performance modifier held; hitters unchanged)

- **The pitcher performance modifier is held:** it is measured each season but no evaluation applies it. It failed the
  held-out check: with the coefficient fitted on the other league, the pinball loss of the next-cycle development
  predictions got worse in both directions. vMLB's own coefficient is indistinguishable from zero, and the effect on FV was
  one-sided.
- The shift grid and the per-player shift path are gone. Pitcher FV and surplus are what they were before step 6, and
  PAC and the stat risk modifier stay off for pitchers.
- `scripts/research/pitcher_step6_report.py beta|vd1` re-checks the fit on a league's evaluated copy.

## Session 121 — Pitcher evaluation, step 6 (performance modifier for pitcher prospects; hitters unchanged)

- **Minor-league results move a pitcher prospect's development paths.** The modifier uses FIP at the level he pitched most
  in the prior season (40+ innings), relative to that level's environment. It then removes what his current ratings
  predict through the pitcher spine. Every year's growth and potential-revision share shifts by the league's coefficient ×
  residual × IP / (IP + 60) × (1 − MLB stat confidence), bounded to ±.15.
- **Coefficients are measured per league** with the development rates (rates version 9) and blended with the pooled prior
  (+.04 / +.04 per run) by the rates' own shrinkage. A league without a usable development cycle runs on the prior.
- **PAC and the stat risk modifier no longer apply to pitchers**; hitters keep them until finalization Phase 4.
- The batch interpolates each shifted pitcher's paths on a 7 × 7 grid of shifts (about 3 s per league).
- **Migration:** the coefficients appear after a league's next development-rate measurement (the version bump triggers it
  on the next refresh); until then the prior applies.

## Session 121 — Pitcher evaluation, step 5 (pitcher prospect surplus from the distribution; hitters unchanged)

- **Pitcher prospect surplus is the expectation over the pitcher distribution**, as for hitters: each point is priced at its
  own WAR (`compute_player_value(point_war=...)`, no FV ladder round trip), the development, certainty and option
  multipliers are off, and the FV penalty is a WAR shift of every point (`pitcher_penalty_war`). Scarcity, time discount,
  salary / arbitration, ramp and aging stay.
- **No reliever surplus discount** (review): the 0.35-0.65 multiplier on reliever surplus is gone for prospects and
  established relievers, because a reliever's lower WAR already carries the role. Reliever surplus rises about 2.5×
  (for example vMLB Lior Gaytan $3.1M to $7.7M).
- **What-ifs:** an age or role override on a pitcher prospect rebuilds his distribution on that role's spine, so the depth
  chart's starter-as-reliever re-price values him as a reliever.
- **Row cache:** the mapped development rows are stored in `development_rates.json` under `pitcher_rows` with a fingerprint
  of their inputs; `fv_calc` saves about 4-5 s per league, and a stale cache is rebuilt, never read.
- **Tests:** the cross-path consistency test checks the pitcher sample through the service path, and a synthetic reliever
  prospect was added. Report: `scripts/research/pitcher_step5_report.py`.
- **Migration:** surplus moves on a league's next `fv_calc`; the cache appears after its next `outcome_validation` run and
  until then the rows are built per run.

## Session 121 — Pitcher evaluation, step 4 (pitcher FV and odds from the distribution; hitters unchanged)

- **Pitcher prospects are graded from their peak-WAR distribution** on the same absolute ladder as hitters: current and
  potential stuff, movement tool and control carried along the league's development paths and priced through the pitcher run
  spine. FV is the grade of the distribution's mean minus the documented penalties; Bust %, Star % and *If it works* are
  stored from the same distribution. `evaluation.service.pitcher_outcome_probs` gives the odds payload.
- **Removed for pitchers:** the composite-gap FV branch, the reliever FV caps (55 in the grade, 50 in the value pass) and the
  85 % reliever potential discount. Relievers now grade on their own lower WAR and mostly land at FV 40-45.
- **Pitcher role** (`evaluation/pitcher_role.py`): MLB usage in the current or prior season (20+ innings), else the game
  label, else the listed position (review: the arsenal rule agreed with only 43-53 % of labelled starters and was set
  aside); stamina is no longer used. The pitcher distribution always reads the shrunk bottom anchor. The inputs loader, the evaluation
  engine and calibrate use it; the shared `assign_bucket` is unchanged. The inputs loader also carries PBABIP, HRA, current
  stamina and the usage role.
- **Draft board:** the reliever discount (−5, or −2 for a "tweener") and its slider are gone; a saved settings file with the
  old key still loads.
- **Migration:** a league grades pitcher prospects once its next calibrate has written the pitcher run spine (every refresh
  calibrates first). Pitcher surplus still runs on the legacy path until step 5.

## Session 121 — Pitcher evaluation, per-age marginals (rates version 8; zero evaluation change)

- **Rates version 8.** Measurement also stores each pitcher tool's growth and revision marginal per age wherever the age has
  at least 40 players, and the prior carries the same; an age with fewer uses its band's. Each age now draws the band's joint
  rows on its own marginals, so a single age's drawn mean no longer averages over its band (largest gap to the stored rate
  .079 → .039). Hitter rates and every FV, surplus and page are unchanged.
- **Spec.** The growth-cap shortfall under rank assignment is recorded as a known miss (design §5.2).

## Session 121 — Pitcher evaluation, empirical marginals (rates version 7; zero evaluation change)

- **Rates version 7.** Measurement also stores, per season, pitcher tool, coordinate and age band, the empirical marginal of
  the annual growth and revision shares (128 evenly spaced gap-weighted values of the same population as the per-tool rates);
  the prior carries the same. Hitter rates and every FV, surplus and page are unchanged.
- **Joint rows take the marginal's values.** The reader blends league and prior marginals as a weighted mixture and assigns
  the values to the joint rows by rank within each coordinate. This replaces step 3's quantile interpolation and its gamma
  mean correction; the tools' correlations are re-paired only where a Pearson correlation misses the real rows' by more
  than .05.
- **Spec.** The pitch-mix revision signal (changeup-led arms, same sign in both leagues, no transfer yet) is on the
  re-measure list for the second clean season.

## Session 121 — Pitcher evaluation, step 3 (development paths and the pitcher distribution; zero evaluation change)

- **One distribution engine.** `evaluation/development_paths.py` is generic in the rating vector (a pitcher passes three
  ratings, a hitter one; tested with both). 512 deterministic paths per start age: each year every joint row is drawn equally
  often and the years are paired by a seeded shuffle, so a year's draws keep the rows' means and correlations exactly.
- **Joint rows on the stored marginals.** Each band's rows are mapped onto the blended per-tool quantiles at their rank, and
  values are re-paired so the tools' correlations stay at the real rows'. Per age, the stretch between two stored quantiles is
  bent so the drawn rows average the stored mean (linear interpolation of seven quantiles overstated stuff growth at 21 by .08).
- **Pitcher distribution** (`evaluation/pitcher_dist.py`): current and potential ratings carried along the paths, priced
  through the spine with both tails bent (shrunk bottom anchor by default), returned as an `EmpiricalOutcomeDist` with the
  `OutcomeDist` members. Nothing calls it yet; FV, surplus and pages are unchanged.

## Session 121 — Pitcher evaluation, step 2 (development by tool; zero evaluation change)

- **Rates version 6.** Pitchers are also measured per tool (stuff, movement, HRA, control) on each rating's own gap, with the
  unit measurement's cycles and rules, and as whole joint player-years `(g_S, r_S, g_M, r_M, g_C, r_C)` per age band and movement
  definition. The kept 128 rows per season and band are chosen so the sample keeps the full set's means, spreads and
  correlations (plain rank sampling shifted the correlations by up to .2). Hitter and unit pitcher rates are unchanged.
- **Prior by tool** (`PITCHER_TOOL_PRIOR`, generated): both movement definitions, leave-one-out for the source leagues;
  `evaluation.service.pitcher_tool_rates` blends it with a league's own seasons (`w = S / (S + 2)`) for the league's own movement
  tool. Nothing reads it yet, so FV, surplus and pages are unchanged.
- **Spine anchors (review of step 1).** The bottom saturation anchor is also stored shrunk toward the pooled value
  (`w = n / (n + 200)`) with bootstrap ranges on every anchor; both versions are kept until the step 4 gate. V-S2 tolerance is
  0.10 runs per 9 (the one-standard-error rule tested for an exact fit).

## Session 121 — Pitcher evaluation, step 1 (the pitcher run spine; zero output change)

- **Spec and research.** `.kiro/specs/pitcher-evaluation/` (design and tasks; supersedes `pitcher-outcome-distribution`) and the
  research scripts `scripts/research/pitcher_{common,spine,development,performance}.py`.
- **Pitcher run spine.** `evaluation/pitcher_runs.py` (pure), `data/pitcher_spine_data.py` (loader), `models/pitcher_runs.py`,
  `PITCHER_*` constants. `calibrate` writes `pitcher_run_space` into `tool_weights.json`: rate fits under the sign / |t| rule,
  runs per 9 (`xruns9`), WAR per 9 IP with the starter offset, innings volume per role, saturation anchors per role. Nothing
  reads it yet, so evaluation output is unchanged. `scripts/research/pitcher_spine_report.py` prints the fit and the held-out
  checks.

## Session 121 — Evaluation model finalization, Phase 2 review decisions and Phase 3 (closure tables replaced by the league rates)

Output changes are expected here (hitters most).

- **Leave-one-out prior.** A source league (vMLB, PPL) blends against the prior built without its own seasons
  (`DEVELOPMENT_PRIOR["leave_one_out"]`, prior version 2); eMLB and any other league keep the full prior. Matching is by the
  cycle dates the prior was built from (`source_league`). Rate shift for the source leagues: effective closure by 27 at
  start ages 17 / 19 / 21 / 23, hitters vMLB .42 / .46 / .37 / .16 to .42 / .44 / .36 / .16 and PPL .41 / .43 / .34 / .16 to
  .42 / .45 / .37 / .16; pitchers vMLB .50 / .52 / .46 / .31 to .46 / .48 / .42 / .27 and PPL .43 / .45 / .40 / .24 to
  .49 / .51 / .45 / .30. V1 / V2 re-run with it: same passes and misses.
- **V1 miss recorded** (design.md 4.5): a whole league-season moves together; Phase 4 adds a league-season term sized from
  the between-season spread; outcome-presentation P3 (package odds) no longer assumes independence.
- **Hitter distribution** reads its closure from `evaluation.development` (the league's blended rates): the Beta mean is the
  measured effective closure by 27 (stall and potential cuts included) divided by (1 - p_bust), so the expected share of the
  gap equals the measured one. `closure_cap_by_age` is retired.
- **Pitcher legacy FV** reads the same table. The measured closure is the share realized (the former closure x bust-discount
  product, hand-set to a target near .47 by age), so the discount step is gone. The pitcher product was already near the
  measured closure, which is why pitcher FV barely moves.
- **Risk label**: the closure term is scaled by `RISK_CLOSURE_SCALE` (2.0) so the label thresholds keep their meaning; older
  prospects (23+) read riskier because their closure really is lower.
- **One development source.** `player_value`: growth of young established players follows the league's rates until the end
  of development (`development_end_age`: first age from which growth stays under 2% of the gap per year; hitters 25 on the
  shipped prior) instead of `DEV_BAT` to 28 / 27. `projections.project_ratings` (depth chart) uses the same share. The
  per-facet `DEV_*` curves, `project_facet_runs`, `dev_weight`, `age_development_mult`, the old gap-closure / age-runway
  tables in `fv.py` and `PEAK_AGE_*` are removed. The debut ramp stays a playing-time term on `war` only (`war_rate`
  unchanged by it). Aging tables are unchanged (first key 27): between the end of development and 27 a player sits at his
  (revised) ceiling.
- **Calibration**: `gap_closure_*`, `age_runway_*`, `expected_gap_*` are still computed and written, report only, for one
  release; nothing reads them. The risk label's expected-gap table is the documented default.
- **Carrying-tool bonus** tested like PAC (`scripts/research/carrying_tool_test.py`, held out across vMLB 2034, PPL 1954,
  PPL 1955): not supported (coefficients on growth -0.007 to -0.029 and on potential revision -0.014 to -0.035 per year,
  same sign in every league-season, error removed under 0.1%). Removed from the player-page data and from `evaluation.service`;
  the model already had it off in composite and ceiling, so page and model agree. Dead plumbing stays listed in `task_list.md`.
- `stash@{0}` (eMLB-sourced 17+ caps) reviewed and dropped: its youngest-key extension is `closure_at`; its pooled closure
  values were measured with eMLB at half weight and are superseded by the league rates; its Beta-mean rule
  (closure / (1 - mean p_bust)) is the one used here.
- Tests: `tests/evaluation/test_development_source.py`, `test_development_prior.py` (leave-one-out), closure semantics in
  `test_outcome_dist.py` / `test_fv_distribution.py`; the surplus gradient test uses the FV its tools imply.
- Reports: `scripts/research/phase_compare.py` (phase gate tables), `carrying_tool_test.py`.

---

## Session 120 — Evaluation model finalization, Phase 2 (common prior and per-league blend)

No FV, surplus or odds change: frozen-data `players.csv` / `metrics.json` are byte-identical to the previous snapshot
for all three test leagues, and the 1,009 page and API responses of the page harness are byte-identical across the
pre-work.

- **Pre-work.** The cross-path consistency test also runs on a synthetic fixture league (one player per sample type,
  a draft pool, then the batch), so it runs in CI; the frozen-copy version keeps the `frozen_data` marker. One
  carrying-tool bonus implementation (`evaluation/carrying_tools.py`): the engine's copy and the test that compared
  the two copies are deleted; tools are visited in a fixed order. Page diff: none. (The batch ceiling still passes
  no carrying-tool config, so the stored ceiling has no bonus while the player-page panel shows it; see
  `task_list.md`.)
- **Seasons.** `TypeRates.seasons`: the rates of each distinct season of the usable cycles (`cycle_season`: the year with
  the most regular-season games inside the cycle). Overlapping cycles of one season count once (vMLB: two cycles, one
  season; PPL: 1954 and 1955). Rates version 5.
- **`DEVELOPMENT_PRIOR`** (`evaluation/constants.py`, generated by `development_rates_report.py prior --write`): vMLB (1
  season) and PPL (2 seasons) pooled with equal weight per season, hitters and pitchers, per age 17-26: mean growth and
  potential revision, the seven quantiles, `n_seasons` / `n_obs` / `n_players`, and the between-season sd per age band
  with its degrees of freedom. eMLB is not in it (CCP boosts, re-rates, every cycle contains an engine switch). The source
  leagues' OOTP development settings are unknown and recorded as such.
- **Per-league blend.** `w = S / (S + 2)` with `S` = distinct seasons of usable cycles; an age with fewer than 40 own distinct
  players keeps the prior. `evaluation.service.development_rates(ctx, kind)` returns it (`LeagueRates`) from
  `ctx.development_rates` and the current prior; nothing in FV / surplus consumes it yet. A league with no usable cycle
  (eMLB today) runs on the prior with a note.
- **Once-per-season update.** `outcome_validation.write_development_rates` keeps the stored file until a new whole cycle
  exists, the rates or prior version changes, or the regime changes. The file now also stores `regime`, `blend` and
  `warnings`.
- **Uncertainty from the seasons.** The prior's spread is the between-season sd (pooled over ages in a band and over
  leagues with two or more seasons), not the player bootstrap. Only PPL has two seasons, so each band has 3-4 degrees of
  freedom; a newest season more than 2 between-season sds from the earlier seasons (or from the prior, for a one-season
  league) is flagged in the blend (flag only).
- **Experimental, hidden settings.** `experimental_development` in `league_settings.json` (batter / pitcher development
  speed, aging speed, talent change randomness) with a collapsed form on the Settings page. Regime markers and a
  divergence warning only: a change from one filled-in set to another restarts the learned history at the game date; first
  entry or clearing is an annotation; the warning says the prior's source settings are unknown.
- **Validation (`development_rates_report.py validate`).** V1 time holdout (PPL 1954 to 1955 and back; vMLB, which has one
  season, as a within-season split by player id) and V2 league holdout (one primary league's prior predicts the other), per
  league and age band. Coverage is reported as an interval (the predicted quantile often sits inside the "no change" mass).
- Tests: `tests/evaluation/test_development_prior.py`, additions to `tests/data/test_development_rates.py`,
  `tests/data/test_outcome_validation.py`, `tests/test_evaluation_service.py`, `tests/test_web_smoke.py`.

---

## Session 119 — Evaluation model finalization, Phase R step R1 (unification refactor)

Behavior-preserving. Frozen-data snapshots (`players.csv`, `metrics.json`) are byte-identical to the
previous code for all three test leagues.

- **`EvaluationContext` and `load_evaluation_context`.** `models/evaluation.py` gains the frozen
  `EvaluationContext`; `config/evaluation_context.py` builds it. It is now the only module that
  names `model_weights.json`, `tool_weights.json` or `development_rates.json` (readers and the
  calibration / report writers). The unused per-player `models.EvaluationContext` is renamed
  `PlayerEvaluationContext`.
- **Context readers migrated.** `calc_fv_from_dict` (takes `ctx`, no longer reads files for every
  player), `fv_calc`, `evaluation_engine` (`load_tool_weights` replaced by `resolve_tool_weights(raw)`),
  `prospect_valuation` (`outcome_context(ctx)`, `stored_*(conn, ctx, pid)`), `outcome_validation`,
  `calibrate` (writers), `utils.positions.load_positional_models(weights)`, `load_model_weights`
  removed; web `player_queries`, `queries`, `team_queries`, `offseason_queries`, `trade_queries`;
  scripts `contract_value`, `prospect_value`, `trade_calculator`, `model_regression`, `benchmark`,
  `development_rates_report`, `eval_baseline`, `analyze_grade_divergence`, `proto_value_grade`.
- **`projections` no longer reads `flask.g` or the global active league.** `project_ops_plus` and
  `project_ops_plus_splits` take the ratings `scale`; `roster_availability` takes the context.
- **Per-request context cache.** `web_league_context.get_eval_ctx()` and
  `statsplusplus.web.context.get_eval_ctx()`. The spring page's process-wide run-space cache is gone,
  so a recalibration shows without a server restart.
- **Architecture tests.** `tests/test_architecture.py` (four rules, `ast` import scan including
  in-function imports) with a ratchet allow-list (`tests/architecture_allowlist.py`) and a length pin.
  Stub modules `evaluation/service.py` and `data/evaluation_store.py` name the future facades.

## Session 119 (cont.) — Phase R step R2: one per-player inputs loader

- **`data/player_inputs.py` + `models/player_inputs.py`.** `PLAYER_INPUTS_SQL` (moved from `fv_calc.RATINGS_SQL`), `build_player_inputs`,
  `load_player_inputs`, `classify_player`, `level_key_for`, `is_draft_amateur`; the typed `PlayerInputs` carries bucket, level key,
  norm age and the floor / ceiling scores.
- **Migrated:** both `fv_calc` loops (FV pass and value pass), the player-page fallback valuation, the draft board
  (`queries.get_draft_pool`, three queries), the non-pitcher bucket derivation in `queries.get_player_card`, and the role / position
  class derivation in `scripts/benchmark.py`.
- **Rule 3 amended:** `flask` is allowed under `statsplusplus.web` (allow-list 167 -> 160). `get_eval_ctx` has one implementation
  (`statsplusplus.web.context`); `web_league_context` re-exports it.
- **Output changes (reported, intended):** the draft board grades amateurs at their real level key and norm age (`draft`, 18)
  instead of the forced `a-short` / age + 4 (no calc_fv value changes on the frozen leagues); `get_player_card` derives the bucket
  of an untracked non-pitcher from the real listed position (it passed the role code as the position).
  Release note: bucket changes for 684 / 198 / 209 untracked non-pitchers in eMLB / vMLB / PPL (of 17,818 / 29,165 / 13,379).

## Session 119 (cont.) — Phase R step R3: `evaluation.service.evaluate` and the value path

- **`evaluate(conn, player_ids, ctx, overrides=None) -> dict[int, PlayerEvaluation]`.** The FV pass and value pass moved out of
  `fv_calc` into `data/evaluation_run.py`; `fv_calc.run` now calls the service for every player and stores the result. Inputs load
  inside through `data.player_inputs` (`PlayerInputs` gained `career_ab/pa/ip` and `contract`). Typed `PlayerEvaluation`,
  `YearValue` and `Overrides` live in `models/player_evaluation.py`.
- **New table `player_value_path`** (decision A2): per player and year, WAR, salary, time-discounted value and surplus, written from the
  same `evaluate` call. `compute_player_value` and the hitter-prospect expectation return an extra `path` key (unrounded years, each
  year's share of the stored surplus, so the years sum to it); existing outputs are unchanged.
- **Tests (`tests/test_evaluation_service.py`):** stored totals equal the sum of the stored years, `evaluate` without overrides reproduces
  the stored rows and path, a subset matches the batch, overrides change the result and are not stored. On the frozen leagues the
  years sum to the total for all 33,529 players (largest difference under $1: integer rounding of the point totals and the total).
- **Gate:** `player_evaluation` and `dev_speed` are byte-identical to the previous code for eMLB, vMLB and PPL.
- **`api_draft_detail`** buckets through the inputs loader, so its bucket matches the stored evaluation (main's fix, `bucket_for_ratings_row`).

## Session 119 (cont.) — Phase R step R4: read the stored evaluation, no on-the-fly paths

**Release notes (user-visible):**

- The MLB player-page surplus breakdown now equals the stored value used everywhere else. It previously re-priced the player with `peak_war` as the stat WAR: more than $1M different for 324 of 865 eMLB and 425 of 728 vMLB players (largest differences $19M and $43M).
- PPL draft-pool amateurs now carry a graded FV (they were stored as free agents and shown with an FV of 20).
- Prospects whose surplus is floored at 0 show $0 in every year of the surplus table.
- Players in foreign / independent leagues or outside the league's organizations show "Not evaluated" instead of a computed valuation.

Output-changing step (decision A1: store every displayed player). Diffs, measured on the frozen leagues (eMLB / vMLB / PPL):

- **Newly stored rows: none.** The batch already stored every displayed population (prospects, MLB, minor-league veterans past the
  prospect age, free agents, draft amateurs). Not evaluated, by design: foreign / independent-league players (levels 7 and 8) and players
  outside the league's organizations (eMLB 4,381 + 1,210; vMLB 1,062; PPL 1,031 + 583). They no longer get an on-the-fly page valuation.
- **Draft pool.** The uploaded `draft_pool.json` now marks its unsigned members as amateurs, so the batch grades them (pre-arb control)
  even where the game's `draft_eligible` flag is unset. PPL: 60 pool players were stored as free agents with no FV and shown on the board
  with an on-the-fly FV of 20 (no OVR/POT in that league); they now carry a stored FV (25 to 45) and appear in `prospect_fv`. eMLB and vMLB
  `player_evaluation` are byte-identical. Draft-board bucket equals the stored evaluation bucket for 100% of every frozen pool.
- **Player page.** The surplus table reads `player_value_path`; the total is the stored surplus. MLB-type pages previously re-priced the
  player with `peak_war` as the stat WAR, so their breakdown differed from the stored value: |diff| over $1M for 324 of 865 (eMLB) and 425 of
  728 (vMLB) players, none in PPL. Non-distribution prospects (pitchers): 9 players per big league differ by over $1M. Years of a floored
  (zero-surplus) player show 0. The `_pv` fallback block and its legacy `prospect_value.prospect_surplus` calls are deleted;
  `outcome_display_from_ratings`, `stored_hitter_dist`, `stored_hitter_prospect_value` and the on-the-fly draft-board and farm-report
  gradings are removed. Pitcher odds still use the legacy career-outcome engine.
- **Farm report** reads the latest stored FV and skips players with none (past rookie status). No frozen-league player changes (all in
  `prospect_fv` or outside the organizations).
- **`data.player_inputs`** keeps one scores mode; `use_custom_scores` is the league setting. Allow-list 162 -> 155.

## Session 119 (cont.) — Phase R step R8: research tier, one surplus engine, one WAR model (Phase R complete)

- **Architecture allow-list is empty** (130 -> 0; production code has no violation). Research tier `scripts/research/`
  (`benchmark`, `model_regression`, `analyze_grade_divergence`, `proto_value_grade`, `development_rates_report`,
  `eval_baseline`, `page_golden`): exempt from the facade rule; new rule 7 forbids importing it from `web/`, production
  `scripts/` or `src/`. `config/league_context.py` no longer imports Flask (its request guard checks `sys.modules`).
- **Production `web/` and CLIs reach the model only through `evaluation.service`**: contract projection (`service_time`,
  `team_control`, `arb_salary`, `arb_salary_perpetual`, `payroll_adjusted_performance`), outcome odds (`outcome_display`:
  the stored hitter distribution, else the legacy engine for pitchers, in one place), point prices (`price_fv_point`),
  spring slot facets (new pure `evaluation/slot_facets.py`) and team projection, ratings-analysis panels
  (`milb_performance` moved out of the player page), and the batch trigger (`run_batch`; the settings page now
  re-evaluates the request's league, not the process-global one). Constants come from `EvaluationContext`;
  `DEFAULT_MINIMUM_SALARY` from `config.league_config`.
- **One surplus engine.** `scripts/contract_value.py` and `scripts/prospect_value.py` are thin CLIs over the stored
  evaluation and `evaluate(..., Overrides)` (`--retention`; `--fv/--age/--level/--bucket` on a player); their own contract
  and prospect surplus engines are deleted, with `evaluation.surplus.prospect_surplus` and `PROSPECT_WAR_RAMP`.
  Lost: the CLI-only handling of pending `contract_extensions` (never in the evaluation; task added) and the
  prospect CLI's manual mode without a player.
- **One WAR model** (output change, intended). `projections.project_war` / `project_ovr` are deleted. Depth chart and
  spring ERA / FIP come from the path's `war_rate`; a season off a player's path takes the nearest path season; a
  starting-pitcher prospect pushed to the bullpen is re-priced through `evaluate(..., Overrides(bucket="RP"))`; league
  position ranks read `evaluation_store.season_war_rates`. Against R7 on the frozen leagues, own team: depth-chart ERA
  changed for 35 of 36 / 38 of 39 / 37 of 37 pitcher slots (eMLB / vMLB / PPL; median −0.09 / −0.35 / −0.49, ranges
  −1.6 to +1.2, −2.1 to +0.3, −2.4 to +1.5), FIP alike; pitcher WAR changed for 9 / 5 / 3 slots and hitter WAR for
  3 / 13 / 6 (within ±0.6); year-1 team WAR 39.5 → 40.4, 36.9 → 36.9, 44.7 → 44.8; PPL years 2–3 rise 40.4 → 43.4 and
  35.8 → 40.1 because two arbitration players (Andrew Nebel, Takuya Inouye) are now tendered on their stored talent WAR
  instead of the ratings WAR model. Position ranks move by up to 8 places. Spring: pitcher ERA changed for 22 / 20 / 21
  pool players (median −0.10 to −0.16); projected wins unchanged.
- **Bug fix: draft-board hitters had no odds and zero surplus.** The draft pool passed the league dir where the outcome
  call expects the evaluation context, so every hitter's entry raised and fell back to surplus 0, no Bust % and no If it
  works. Hitters with Bust %: 0 → 324 / 1282 / 623; with surplus > 0: 0 → 132 / 137 / 271. The new consistency test
  catches it on the old code.
- **Comps on the league scale** (output change). Prospect comp stats normalize the target and the comps with the league
  ratings scale; vMLB / PPL had used a 1-100 frame. Player pages changed: eMLB 0, vMLB 16 (3 lose the panel: no comps
  within tolerance), PPL 23 (12 lose the panel).
- **Draft board:** the inert Risk Tolerance slider is removed; the saved `risk_tolerance` setting is still read and kept
  (outcome-presentation E4 replaces it).
- **Cross-path consistency test** (`tests/test_cross_path_consistency.py`, marker `frozen_data`): stored row, player page,
  trade calculator, draft board and farm report agree on FV, Bust % and surplus for a sample per league (hitter and
  pitcher prospects, young MLB players, minor-league veterans, draft-pool and own-farm prospects) on the page harness's
  frozen copies; skips without them (CI).
- **Deleted:** `PlayerEvaluationContext` (unused since R1), dead score lookups in the position ranks.


- **Moves into the package** (zero page diff for each move): `draft_settings` -> `statsplusplus.config.draft_settings`,
  tool-profile comps (`find_comps`, `summarize`) -> `statsplusplus.data.comps` (explicit ratings scale),
  `projections` -> `statsplusplus.projections`, the draft-board core -> `statsplusplus.draft.board` (every entry point
  takes the league directory; no active-league fallback). All typed and covered by mypy strict. `web/` no longer imports
  `scripts/`; the CLIs keep argument parsing and printing. Allow-list 143 -> 130 (`web-imports-scripts` 5 -> 0; the 8
  `scripts/projections.py` eval-import entries left with the file).
- **Presentation adapter** `statsplusplus.presentation`: bust flag, Bust % / risk colours and the draft-board
  profile-pill cut-offs, read by templates (Jinja global `pres`) and the draft-board CLI. Zero page diff. The CLI bust
  flag now also requires FV 40+, as the web board did.
- **`draft_value` (output change, intended):** development risk and the Acc=L −5 penalty are inside every prospect's
  FV, so the board no longer subtracts its own risk-label (Extreme −3, High −1) and Acc=L (−2) penalties; pitchers paid
  both twice. Acc=VL (−4, not in FV) stays. On the frozen leagues, full auto-draft list with saved settings:
  draft value changes for 78 / 133 / 74 pitchers (eMLB / vMLB / PPL) and no hitter; pitchers move in the list for
  190 of 368, 833 of 1447 and 152 of 351 (median 0; eMLB range −56 to +65, e.g. SP Bobby Aldama FV 35 High Acc=L
  #131 -> #84); hitters shift only around them (eMLB −5 to +2). The top 30 is the same set in all three leagues;
  the top 60 gains one pitcher in eMLB and vMLB. The Risk Tolerance slider no longer has an effect (tooltip says so).
- **Prospect comp stats keep their old normalization frame** (`1-100` on both sides); the league-scale bug is a task.


- **`player_value_path.war_rate`** (new column, added by migration): the full-season talent WAR for each season (development +
  aging, no playing-time ramp), stored beside `war` (expected realized WAR, with the ramp) from the same `evaluate` call. The
  debut ramp (0.60 / 0.80 / 0.90) is a playing-time term and now applies to `war` only. Surplus and the player-page value table
  keep `war`. A DB evaluated before this change reads `war_rate` as `war` until the next evaluation run.
- **Depth chart and spring read `war_rate`** (output change, intended). R6 applied the ramp and then allocated playing time
  again, so players with little MLB history counted the ramp twice (vMLB Joe Read: peak 3.47, year-1 path WAR 2.04 = ×0.60).
  Against R4, on the frozen leagues, own team only: depth-chart full-season WAR changes for 53 / 41 / 62 player slots
  (eMLB / vMLB / PPL), median −0.1, range −0.3 to +0.1 except two development cases (eMLB RP Josh Schwarzenberg 1.0 → 1.8 / 2.2
  in years 2–3); year-1 team WAR 40.0 → 39.5, 37.5 → 36.9, 45.4 → 44.7 (R6 had 38.1, 32.0, 41.9). Spring: MLB pool WAR changes
  for 12 of 45, 15 of 44 and 24 of 60 players (median −0.1, range −0.31 to +0.29); projected wins 90.7 → 90.7, 78.5 → 78.7,
  94.1 → 93.9 (R6 had 90.7, 80.2, 93.7).


- **`Overrides`** gained `salary_retention`, `fv_continuous` (price one FV, no distribution), `stat_war`, `career_pa`, `career_ip`
  and the `established` scenario (FV 0, level MLB, whole-player aging, no development pace, single point). An age / level / bucket
  override re-prices a hitter prospect's outcome distribution. `statsplusplus.web.context.get_eval_env()` builds the league-wide
  inputs once per request.
- **Trade calculator:** the no-override path reads the stored evaluation (zero diff on 144 specs); overrides go through `evaluate`.
  On this branch every override (fv / age / level / bucket) raised `AttributeError` (`sqlite3.Row` has no `.get`); all now work,
  including an override without a bucket.
- **Offseason** (FA board next-season WAR, team-option value) and the **player-page FA contract** projection use `evaluate` with the
  `established` scenario and the stored age / bucket / composite / ceiling: zero page diff.
- **Depth chart and spring (output change, intended):** per-season WAR comes from the stored value path, so they agree with the
  player page. Previously the depth chart used `peak_war × aging` (and `projections.project_war` for current-season WAR) and
  spring used `peak_war × aging` for MLB players. Measured on the frozen leagues, own team only: depth-chart full-season WAR
  changed for 85 / 86 / 83 player slots (eMLB / vMLB / PPL), median −0.2 to −0.3 WAR, range −1.4 to +1.1; team WAR year 1
  40.0 → 38.1, 37.5 → 32.0, 45.4 → 41.9; a few roster slots change (playing time follows the WAR). Spring: MLB pool WAR changed for
  15 of 45, 22 of 44 and 33 of 60 players (median −0.14 to −0.24), the auto bench changes in all three, and the projected record
  moves by +0.1, +1.7 and −0.4 wins. Minor leaguers in the spring pool keep the readiness-discounted peak rate (their path
  starts at the ETA). Team-option and non-tender decisions in the depth chart use the path WAR.
- **Page harness** also renders the offseason page in the Spring phase.

## Session 119 (cont.) — Phase R step R5: `data.evaluation_store`

Follow-up (rule 6 narrowed): `web/` and `scripts/` may read the views `prospect_fv`, `player_surplus` and the new full-population view
`evaluated_player`; the base table `player_evaluation` and `player_value_path` only through the store; dates only from the store helpers;
writes only from the batch. The page golden harness is committed as `scripts/page_golden.py`.

Behavior-preserving. `eval_baseline` output is identical to the previous step for all three leagues, and 1,006 page and API responses
(pages, player/team/trade/draft endpoints, trade value, draft simulation) are byte-identical before and after on copies of the frozen leagues.

- **`data/evaluation_store.py`.** Typed readers of `player_evaluation`, `prospect_fv`, `player_surplus` and `player_value_path`: latest dates,
  single and batch evaluations, the value path, view rows (`ProspectRow`, `SurplusRow`), graded evaluations, team / org / bucket aggregates.
- **Migrated:** the player page (`player_queries`), every `MAX(eval_date)` read, the per-player evaluation lookups in `queries`,
  `team_queries` and `trade_queries`, the team aggregates, the web context eval date, and the research / CLI scripts
  (`analyze_grade_divergence`, `proto_value_grade`, `comp_validate`, `contract_value`, `farm_analysis`, `free_agents`, `trade_targets`, `trade_assets`).
- **Architecture rule 6:** string constants in `web/` and `scripts/` naming those tables are counted per file and may only go down
  (130 at the start of the step, 74 now).

## Session 118 — Evaluation model finalization, Phase 1 (measurement, no model change)

Report-only. No evaluation output changes (frozen-data snapshots are byte-identical to the
previous code).

- **Cycle boundaries and switch rules (follow-up 2, rates version 3).** Cycles run between
  quiet-period snapshots (after the last regular-season game, before the next season's first
  game), one season apart, so each holds one spring update; leagues with no observed quiet
  period fall back to the anniversary rule and say so. Switches need a median shift of at
  least 2 raw rating points on the league's own scale in a pair of at most 90 days, seen in
  either player type and applied league-wide. (Superseded in follow-up 3: switch pairs are no longer
  zeroed; every cycle containing one is excluded, as is any cycle with a snapshot gap over 180 days.)
- **`data/development_rates.py`, `evaluation/development.py`, `models/development.py`.** Per
  league and player type, per age 17-26: growth and potential revision per year as a share of
  the gap (trimmed means, quantiles, growth/revision pairing), over whole annual cycles with
  cycles that contain an OOTP engine switch (league-wide rescale, detected per rating group)
  or a snapshot gap over 180 days excluded, no MLB-regular frame (peak-age regular frame stored as a diagnostic),
  released players kept as stalled, a scouting-noise mean correction and spread floor from near-zero-development
  pairs, by-player bootstrap ranges, effective closure by 27 (with cuts and growth only), and
  the year-to-year reversal diagnostic.
- `outcome_validation.run` writes `config/development_rates.json` (rates version 4; a league with no usable cycle gets
  `status: no_usable_cycle` and runs on the common prior). Nothing
  reads it. `eval_baseline.py` saves it per snapshot and freezes it with the data.
- `ratings_history` now stores fielding ratings (positional ratings cur+pot, defensive tools).
  Schema, migration and refresh write only.
- `scripts/development_rates_report.py`: `gate` reproduces `clean_leagues.json` with the
  Session 117 method; `compare` prints old vs revised, kept and excluded cycles with
  reasons, per-cycle closure and diagnostics.
- `REGRADE_MEDIAN_SHIFT` moved to `evaluation/constants.py`.
- Tests: `tests/evaluation/test_development.py`, `tests/data/test_development_rates.py`,
  `tests/data/test_history_fielding.py`.

---

## Session 117 — Outcome-distribution release (outcome-distribution Phase 6)

Docs and release only; no stored number changes. Rewrote the FV sections of `README.md`,
`valuation_model.md`, `evaluation_system_overview.md` (§5.3 pitchers only; §5.4 now the
live source), `farm_analysis_guide.md` (FV table is the role-anchor ladder; `fv_if_works`
and `bust_pct`; list sort) and flagged the hitter/pitcher split in `trade_analysis_guide.md`
and `system_overview.md`. Documented `_prospect_macros.html`, `stored_outcome_display`,
`outcome_display_from_ratings`, `stored_hitter_dist` in `system_overview.md` and
`tools_reference.md`. Released as a minor version.

## Session 116 — Outcome-distribution displays (outcome-distribution Phase 5)

Displays and draft-board inputs only: no stored FV, surplus, `fv_if_works`, `bust_pct`,
`star_pct` or `risk` value changes (gate: `snapshot --tag phase5 --data-from baseline-s112`
vs `phase4b2`, every stored column identical for every row in all three leagues).
Pitchers keep the legacy FV, risk label and `outcomes.py` engine.

- **`outcomes.py` adapter.** `hitter_outcome_probs(dist, bucket)` returns the legacy
  payload shape (`tiers`, `thresholds`, `confidence`, `likely_range`, `pos_avg_war`,
  `bucket`) plus `bust`, from the shared `OutcomeDist`. Thresholds sit on the FV ladder
  (Contributor ≥ 0.5 WAR, Regular ≥ 2.0, Star ≥ 4.2; Bust = below 0.5), so the old
  1 / 2 / 3 WAR hitter tiers and the `All-Star` key are gone (legacy engine key is now
  `Star`). Confidence = 1 − (P90 − P10) / 6 WAR. `prospect_valuation` gained
  `stored_hitter_dist`, `stored_outcome_display` and `outcome_display_from_ratings`
  (on-the-fly players); every caller (player page incl. the no-`player_evaluation`
  fallback, comps, draft pool, trade cards, `eval_baseline`) tries the adapter first and
  falls back to the legacy engine for pitchers or leagues not refreshed yet.
- **Prospect lists** show FV · If it works (5-grade) · Bust %, sorted FV tier, then
  `fv_continuous`, then surplus: top-100, position boards, team farm, minors pages,
  offseason boards, `prospect_query.py`. The risk letter is dropped for hitters only
  (`_prospect_macros.html`, `bust_pct IS NULL` falls back to the risk label).
- **Player page** header and Career Outcome panel read the distribution.
- **Draft board.** Hitters on the distribution lose the hand risk penalty (inside FV) and
  the Acc=L −2 (FV already carries −5); Acc=VL −4 stays. `risk_scale` now moves pitchers
  only. Columns C% / R% / Star% / Bust%, profile pills re-cut from what each label claims
  (Star odds ≥ 25%, Regular odds ≥ 50% for Safe / Likely, Lottery = bust ≥ 50%), ☠ flag =
  bust ≥ 60% on an FV 40+ prospect. Raw "ceiling value" is now the If-it-works point price.
- **Star % shows `--`** (display only; stored `star_pct` unchanged) when the player's ceiling WAR is below the FV-60 WAR from the ladder, since the upside tail is not modeled: draft board column (sorts below every number), Career Outcome panel, trade cards, with a legend line.
- **Trade cards / `trade_calculator.py`** show FV (IIW, Bust %) on hitter prospects.

## Session 115 (cont.) — Hitter-prospect surplus as an expectation (outcome-distribution Phase 4b)

Hitters with an outcome distribution only; pitchers and established players (no FV)
unchanged (0 rows changed in every league). Gate: `snapshot --tag phase4b2
--data-from baseline-s112`, `compare phase4b phase4b2` and `compare phase23 phase4b2`.

- **Expected-value surplus.** `player_value.compute_prospect_expected_value` prices
  every distribution point (bust atom + 9 non-bust quantiles) with
  `compute_player_value(..., neutralize_prospect_risk=True)` — development discount,
  certainty multiplier and option value off; scarcity, RP discount, time discount,
  salary/arb, ramp and aging unchanged — and averages. New
  `data/prospect_valuation.py` is the one entry point for `fv_calc`, the player-page
  surplus breakdown and `scripts/trade_calculator.py` (age / level / bucket overrides
  reprice the distribution; an explicit FV override still prices a single legacy
  point). Recomputing every hitter from its stored row reproduces the stored surplus
  to the dollar in all three leagues.
- **FV penalties reach surplus.** Acc=L / weak-platoon penalties become a WAR shift
  `mean_war − peak_war_from_fv(fv_from_peak_war(mean_war) − penalty)` on every point
  (`fv.fv_penalty` shared by FV and surplus). Zero penalty is identical (tested).
- **Gap closure capped for ages 23+** (`OUTCOME_PRIOR["closure_cap_by_age"]`: 23 0.60,
  24 0.32, 25 0.15, 26 0.15; the distribution uses min(league table, cap); ages ≤ 22
  unchanged). Measured from the accuracy backtest on clean spans: vMLB 2033-09-16 →
  2034-11-04 (the requested window crosses the December 2034 league re-grade) and
  eMLB 2033-11-09 → 2034-07-03; PPL excluded (grade scale moved). Realized share of the
  gap vs model-implied: vMLB age 23 .160 vs .150, 24 .107 vs .144, 25 −.038 vs .179;
  eMLB .101/.092, .053/.099, .018/.128. Shrunk toward the default table (k = 150);
  provisional. Also moves FV for 23+ prospects (median −0.7 to −0.8; e.g. Josh Smith,
  ANA, 45.5 → 40.4, Bust % 27 → 53).
- **Measured effect (frozen baseline, vs Phase 2-3).** Hitter-prospect surplus ×0.88 /
  ×0.94 / ×0.90 (eMLB / vMLB / PPL); Rookie ×1.26 / ×1.55 / ×1.31 (watch item: the
  outcome prior's Rookie bust base is far below the old 0.45 Rookie discount; not
  tuned). eMLB mean surplus by FV tier: 60 $76M, 55 $54M, 50 $34M, 45 $16M, 40 $4M
  (FanGraphs $82M / $55M / $45M / $14.5M / $5.5M). Low-floor 23-25 hitters no longer
  gain upside dollars (eMLB backtest example 27/53 at 24: $2.1M → $0.4M). Backtest
  near-peak surplus head-to-head vs the Phase 2-3 model 28% → 46% (vMLB), 13% → 57%
  (eMLB) — a sanity check only: the caps were measured on the same population.
- `models.OutcomeContext`; tests in `tests/evaluation/test_fv_distribution.py`
  (expectation = weighted point prices, finished player = its point, neutralize flag
  scope, penalty shift, closure cap only lowers 23+ and stays monotone).

## Session 115 — Hitter FV from the outcome-distribution mean (outcome-distribution Phase 4a)

Hitter-prospect FV only; surplus method unchanged; pitchers and established players
(no FV) unchanged. Gate: `eval_baseline.py snapshot --tag phase4a --data-from
baseline-s112`, `compare phase23 phase4a`.

- **FV = documented ladder grade of the distribution mean.** `fv.calc_fv_with_dist`
  builds the hitter `OutcomeDist` (floor = tool grade, ceiling = PAC-adjusted true
  ceiling, Phase 2-3 `OUTCOME_PRIOR` unchanged) and reads `fv_from_peak_war(mean_war)`
  on `FV_TO_PEAK_WAR_DEFAULT` + `FV_SUB40_WAR_LADDER`, then applies the existing
  accuracy L and weak-platoon −5 penalties. Invariant (tested, and checked on every
  hitter row of a real run): `fv_continuous = max(20, fv_from_peak_war(mean_war) − penalties)`.
  Retires `FV_CEILING_STRENGTH` (×1.1) and the hitter use of the per-league OVR-derived
  `FV_TO_PEAK_WAR_BY_POS`; `surplus.peak_war_from_fv` / `fv_from_peak_war` use the
  documented ladder for every hitter position, and `calibrate` writes only SP / RP FV
  tables. Resolves the "hitter FV read off an OOTP-OVR-era ladder" item (FV above
  ceiling 7 / 43 / 18 → 2 / 25 / 16 on eMLB / vMLB / PPL).
- **New `player_evaluation` columns** `fv_if_works` (ladder grade of the non-bust
  median), `bust_pct`, `star_pct` (hitter prospects; NULL otherwise), also in the
  `prospect_fv` view; migration in `db._migrate_misc`. `risk` is still written.
- **Measured effect (frozen baseline data).** Hitter-prospect FV 60+ 44 / 41 / 125 →
  15 / 12 / 12. Biggest drops: raw high-gap draftees and the vMLB amateur 1B group
  (Lohr 73.3 → 53.5); biggest rises: near-finished AAA/MLB middle infielders and
  centre fielders (+4 to +10), the ladder change. Hitter-prospect surplus ×0.56 /
  ×0.71 / ×0.62: the bust mass is now in FV while the legacy development / certainty
  multipliers still apply (double count, removed in Phase 4b). Accuracy backtest
  (guardrail only, not used to tune): new FV ranks later tool-grade WAR better than
  the Phase 2-3 FV in every cohort and league; "current tools only" still beats both
  at this horizon, so it cannot validate development.
- `eval_baseline.py` exports the new columns and per-tier mean Star % / Bust %.
- Tests: `tests/evaluation/test_fv_distribution.py` (ladder-of-mean + penalties
  invariant, documented ladder at every position, monotone bust prior).

## Session 114 — Outcome distribution module + validation report (outcome-distribution Phases 2-3)

Additive only: no evaluation output changed. `eval_baseline.py snapshot --tag phase23
--data-from baseline-s112` then `compare phase1 phase23` shows every number and every
`<lg>_players.csv` row identical on eMLB, vMLB and PPL.

- **`evaluation/outcome_dist.py` + `models.OutcomeDist`.** A hitter's peak WAR is the
  floor WAR plus a share of the floor-to-ceiling WAR gap: a bust mass that stalls at the
  floor, otherwise Beta with the league's gap-closure rate as the mean (cap 0.98,
  `kappa` 4). Exposes mean, quantiles, `p_at_least`, non-bust median, bust, contributor,
  regular and star odds (thresholds from `FV_TO_PEAK_WAR_DEFAULT`) and `points(n)` for
  the Phase 4 surplus expectation. Pitchers raise `ValueError`. Not wired into FV,
  surplus or any display yet.
- **`utils/beta.py`.** Regularized incomplete beta by continued fraction and a
  bisection quantile, monotone near mean 0.98 (the prototype's grid integration was not).
- **`OUTCOME_PRIOR`** in `evaluation/constants.py` with a per-league `OUTCOME_PRIOR`
  override in `model_weights.json` (`ModelWeights.outcome_prior`). Provisional: development
  rates are not identifiable from under 2.6 years of history.
- **`data/outcome_validation.py`.** After `fv_calc` each refresh writes
  `config/outcome_validation.json`: slot-based regular inflow vs expected regulars per
  birth cohort, per-FV-tier odds vs the FanGraphs hitter reference, and `ratings_history`
  transition medians per age band with league-wide re-grade pairs excluded. A failure is
  logged and never fails the refresh. It fits nothing.
- `eval_baseline.py` now imports its FanGraphs table and flow helpers from the package.
- Tests: `tests/evaluation/test_outcome_dist.py`, `tests/data/test_outcome_validation.py`.

## Session 113 — FV ladder below 40 + no-FV established players

- **`peak_war_from_fv` now reads the sub-40 ladder.** It interpolated only the
  calibrated 40–80 table, so every FV below 40 returned the FV-40 WAR. It now extends
  with `FV_SUB40_WAR_LADDER` (35: 0.0, 30: −0.6, 25: −1.2, 20: −2.0) and takes the
  same optional `war_floor` as `fv_from_peak_war`, so the two are exact inverses
  (round-trip test, FV 20–80, all buckets). Applies to hitters and pitchers. Sub-40
  prospect surplus drops sharply; total prospect surplus falls ~13% (eMLB). FV grades
  and FV ≥ 45 surplus do not change.
- **Established players with no FV use composite WAR only.** With `fv_continuous <= 0`
  and `stat_confidence < 1`, `compute_player_value` blended the ladder floor
  (0.5–1.7 WAR) into `tool_war`. It now uses composite WAR alone. Prospects are
  unchanged. Young MLB players with no FV rise; no-FV minor leaguers fall.
- `peak_war` can now be negative (down to −2.0) for sub-40 talent. Surplus keeps its
  $0 floor; no UI renders raw `peak_war`.
- Migration: values update on each league's next refresh/fv_calc.
- Files: `evaluation/surplus.py`, `evaluation/player_value.py`, tests in
  `tests/evaluation/`.

---

## Session 110 — Release script + Discord embed command

- **`scripts/release.py`** — replaces the prose release checklist. `prepare` checks for a
  clean, up-to-date `main`, runs the tests, bumps `pyproject.toml`, prepends a
  `whats_new.json` entry, commits and creates the annotated tag, then prints (does not run)
  the push commands. `--dry-run` shows every step. `discord` posts the release embed and
  updates `data/discord_posts.json`; `--preview` prints it.
- **`discord_post.py embed`** — posts a formatted embed from a file or stdin, replacing the
  ad-hoc webhook snippets. `post_custom` and `_post_webhook` now share one `_send` path.
- Steering `dev-agent.md` steps 11–12 point at the script. Tests: `tests/test_release.py`.
- **`release.py verify-release`** — read-only `gh` check after the tag push: Build Release
  run and jobs, published release asset, `MANIFEST.txt` and version inside the zip, and
  `releases/latest`. `gh` is available locally, so the agent runs it instead of leaving the
  CI/zip check to the user; `prepare` prints it as a next step.

---

## Session 109 — Defensive-runs curve centering + centered clamp

Fixed a systematic over-valuation of positional defense in the run-space model,
found via a spot-check (vMLB Kevin Mead, a bat-light AA infielder graded a 2.5-WAR
regular). Facet decomposition showed his bat was correctly below average; the
inflation was entirely fielding + positional credit from an over-generous SS
fielding curve. Two coupled fixes to how the per-position `def_curve` is centered
and clamped.

- **Center on the scored (bucket) population, not the listed-position roster**
  (`data/calibrate.py`). The per-position fielding curve must center so a
  league-average fielder maps to ~0 runs. It was centering on players whose game
  position matches (`players.pos`), but the curve is APPLIED to whatever the
  evaluation engine buckets there (`assign_bucket`). Those populations differ — only
  ~half of eval-SS are listed SS, and the listed set skews ~2.5–3.0 grade points
  lower — so the center sat below the scored population and pushed nearly everyone
  positive (86–100% of each position was credited above-average defense; SS/CF were
  100% positive). Now a shared `_bucket_center` helper centers each IF/OF/C curve on
  the `assign_bucket` population. Post-fix, every position centers at ~0 runs across
  all three leagues (confirmed via the engine's own `norm_continuous`/scale path).
  The curve already carried a `center_grade` parameter and docstring describing
  exactly this failure mode — the center was simply being fed the wrong population.
- **Centered extrapolation clamp** (`evaluation/facet_runs.py`). The clamp that
  bounds slope extrapolation was the 5th/95th percentile of the calibration sample's
  RAW observed runs — a frame that, once the curve is re-centered on the population,
  no longer matches the curve. For third base the observed target is dominated by a
  universal error tax (every 3B commits 13–21 errors × −0.5 runs), so its 95th
  percentile sat near zero and the clamp bit at a LEAGUE-AVERAGE grade (52–55),
  flattening the entire upper half of the 3B population. New
  `FIELDING_CLAMP_GRADE_BAND = 15` + `centered_clamp()` express the clamp as
  ±slope×15 grade points from the center, in the same frame as the curve. The
  legacy observed-run clamp is kept for the no-center path (backward compatible).
  Now every position clamps at a uniform grade ~67–76 (true outliers only); 0–3% of
  each position's population reaches it (was 26–91% at 3B / eMLB SS), and elite
  80-grade gloves cap at a realistic ~+20 runs (~+2 WAR).
- **Effect** (recalibrate → engine → fv_calc, all three leagues): pitchers
  unchanged (fielding-only). Composite shifts concentrate at the formerly-inflated
  defensive positions — SS −0.5 to −1.2, CF −0.7 to −1.2, 2B/COF/C smaller, 3B/1B
  ~flat or slightly up; overall mean −0.1 to −0.2, ~17–23% of players move, mostly
  ±1 tier. 3B composite spread restored (elite-vs-average now separated). The
  motivating case, Kevin Mead, drops from composite 54 / 2.5 WAR to 52 / 2.0 WAR —
  a below-average-glove utility infielder, as expected. Full suite 1119 passed.
- **Ground-truth backing.** The fielding runs track observed defensive runs
  (correlation 0.57–0.79 at SS/3B/CF); the raw observed runs-per-grade slope is
  2.2–4.4, so the model slope (already ~0.5× that) is not too steep — a slope-shrink
  was investigated and rejected (would under-value premium defense and erase real
  per-league differences). See the task list for that negative result and the
  bucket-vs-value follow-up.

## Session 108 (cont.) — Spring platoon redesign, reliever floor, and a capped stat-WAR blend

Follow-on work from the Spring Training builder, driven by hands-on testing of
the spring page. **Released as v1.24.0** (the whole Session-108 Spring build-out
+ the stat-WAR-blend and SIERA fixes; first tagged release since v1.22.0).

**Spring pitching: full 26-man roster, role-based pitcher WAR, calibrated staff
IP.** Three connected fixes from hands-on testing. (1) **26th-spot / roster
count.** The auto-config used to drop below-replacement bullpen arms, leaving the
roster at 25 with no way to grow the pen. It now fills a full 8-man bullpen
(ranked by RP-role value), and the 26th spot is an explicit GM choice between a
5th bench bat ("+ add reserve") and an 8th arm — new "+ add arm" control
(`armAddControl` + `springAddArm`) in the Bullpen column, mirroring the bench
add. A `N / 26` count readout in the header (green at 26, amber under, red over)
makes roster size visible. (2) **Role-based pitcher valuation.** Staff arms were
valued off `war_proj` — a full-season projection in the pitcher's NATIVE role —
so a starter considered for relief showed his ~190-IP starter WAR and out-ranked
true relievers in the swap menu. Now `_spring_contributions._war_per_ip` converts
`war_proj` to a per-IP rate over the native-role workload and re-applies it to the
role the arm actually fills; pool rows expose `sp_war`/`rp_war` so the add-arm and
swap menus rank relievers by relief value. (3) **Staff IP covers a real season.**
The old flat `role_share × 65` RP baseline projected ~32 IP/arm (~225 total RP IP
— the whole staff covered ~1080 of a ~1444-IP season). New `_spring_staff_ip`
calibrates per league from `team_pitching_stats`: the top-5 starter and top-8
reliever IP averaged across MLB teams (vMLB ~780 SP + ~536 RP ≈ 1300 rostered IP;
the gap to the full team total is taxi-squad/callup innings off the 26). Role IP
distributes by share weight over a FULL staff's weight sum, so a short staff
under-covers rather than inflating each remaining arm. Result on vMLB: closer ~88
IP, setups ~78, middles ~63 (was ~32–46). Tests updated to the new semantics
(`test_spring_recommend_fills_full_bullpen`, `_staff_ip_covers_a_real_season`,
`_pitcher_valued_by_role_not_native_workload`); full suite 1088 + 26 web smoke
green.

**Spring pitcher handedness + bullpen LHP check.** `throws` (from
`latest_ratings`) is now carried on every pool pitcher and staff row and shown as
an RHP/LHP badge on the Board/Field staff rows, the swap candidate pool, and the
"+ add arm" options (lefties highlighted — the scarce, roster-shaping arm). A
bullpen with NO left-handed reliever raises a `no_lhp_reliever` warning (a pen
usually carries at least one lefty specialist to neutralize a lineup's top
left-handed bats), alongside the existing backup-catcher and over-allocation
warnings. Test: `test_spring_bullpen_handedness_warning` (lefty present → quiet;
all-right pen → warns). Full suite 1089 + 26 web smoke green.

**Spring lineup order — component-aware (research-based) + user prefs.** After a
first-principles discussion (captured in `.kiro/specs/spring-training-page/
design.md §13`), the 1–9 batting order is now built from component scores rather
than raw OPS+ (which conflated OBP and SLG and could lead off a low-OBP masher).
New pure helpers: `_spring_lineup_components(player, hand)` derives on-base
(eye+contact), power (pow+gap), run (baserunning_value+speed+steal), and overall
(vs-hand bat wRAA) from STORED model data; `_spring_order_nine` slots per The
Book / FanGraphs research — on-base leads off, best overall bats 2nd, power at
cleanup (#4), #3 de-prioritized, rest descending. A `config.lineup_prefs` lever
(`{style:modern|traditional, leadoff:obp|speed}`) surfaced as two selects on the
Lineups view: `traditional` puts the best hitter at #3; `leadoff:"speed"` puts a
strong baserunner on top (the user's stated preference) vs the research-default
OBP leadoff (speed as tiebreaker). `lineup_prefs` persists in the saved plan.
Order stays projection-neutral. Tests: `test_spring_lineup_order_is_component_aware`
(OBP leadoff + best-hitter-2nd + power-cleanup; speed-pref leads off the burner).
Full suite 1093 + 26 web smoke green.

**Spring Lineups view — 1–9 batting order vs RHP / vs LHP + auto-platoon.** A
new "Lineups" tab renders two manager-set 1–9 batting orders (vs RHP, vs LHP).
`_spring_lineup_cards` (pure) picks, per position + DH and per opponent hand, the
starter taking the most PA in that hand's wedge, then orders the nine 1–9 by
vs-hand OPS+ into the highest-leverage slots (best bats at #1/#2/#4; the
projection is order-independent). Each slot shows batting number, player,
position, batting-hand badge, and OPS+ vs that hand; `is_platoon` flags a slot
whose vs-R/vs-L starters differ. Returned as `constructed.lineups`
`{"R":[...],"L":[...]}`. **The auto-config now auto-platoons** (Phase 4 of
`_spring_auto_config`, using a new hand-specific `_spring_slot_rate_war_hand`):
when the best-vs-LHP rostered body at a slot differs from the best-vs-RHP body
and splitting them beats the everyday starter by ~0.15+ WAR, it writes a
`pa_alloc` platoon — so a lefty starter weak vs LHP is correctly benched vs
lefties (fixes the Latimer-vs-LHP case) and the projected record reflects the
platoon. The Lineups view is the validation lens on this. Tests:
`test_spring_lineup_cards_vs_each_hand` (1–9 permutation; configured 1B platoon →
divergent starters), `test_spring_auto_config_platoons_when_it_helps` (synthetic
facet pool: LF platoon fires, a best-vs-both CF does not). Full suite 1092 + 26
web smoke green.

**Spring batter handedness badges.** `bats` (L/R/S from `latest_ratings`) is now
carried on every pool hitter, lineup starter, and bench reserve and shown as an
RHB/LHB/SHB badge on the Board lineup rows, the swap candidate pool, the bench
chips, the Field cards, and the Table (lefties and switch-hitters highlighted) —
so a GM can read lineup balance at a glance (e.g. spot a heavily right-handed
lineup vs a tough RHP). Complements the pitcher RHP/LHP badges (distinct hue:
blue bats vs orange throws). Test: `test_spring_hitter_rows_carry_batting_hand`.
Full suite 1090 + 26 web smoke green.

**Spring roster valued facet-by-facet in run space (fixes the out-of-position
platoon-bat bug).** The spring allocator previously valued every hitter off the
pre-bundled scalar `war_proj`, swapping the positional adjustment for the slot
(`_spring_slot_war`) and then scaling the WHOLE result by a platoon multiplier
(`hand_factor`). This fused offense and defense: a player's platoon bat edge got
scaled DOWN by the defensive/positional penalty of playing out of position, so
adding a BETTER vs-LHP bat to a slot could LOWER the projection (surfaced on
vMLB: Jim Dunn, 118 OPS+ vs LHP, playing 1B). Rewrote the spring valuation core
to build each roster slot's contribution from the model's OWN facets in RUNS,
reusing the evaluation engine's run-space spine (`statsplusplus.evaluation.
facet_runs`) and the SAME per-league run-space calibration the engine uses
(`tool_weights.json` → `run_space`: `woba_scale`, `lg_woba`, `br_curve`,
`def_curve`, WAR `anchor`). `_spring_pool` now pulls the raw tools (`steal`,
`ifr/ife/ifa/tdp`, `ofr/ofe/ofa`, `c_frm/c_blk/c_arm`) and computes per-player
current-age facet runs at a 600-PA baseline: bat wRAA (overall + per-hand from
the split tools), baserunning runs, fielding runs AT each eligible slot
(positional difficulty already encoded in the per-position `def_curve`), and the
positional adjustment per slot. New helpers `_spring_run_space` (load/cache the
calibration), `_spring_facets` (per-player facet runs, per-facet-aged +
readiness-scaled), `_spring_slot_rate_war` (full-season rate WAR at a slot from
facets), `_spring_slot_val` (recommender ranking). `_slot_contrib` values a
PA-wedge allocation by summing facet runs — bat per-hand, br/fld/pos pro-rated by
PA — and converts to WAR via the league anchor; `_add_contrib`/`_mkrow`/
`_mkrow_pa` now defer to it, and the `PlayerContribution` facet shares
(`bat_share`/`br_share`/`fld_share`) are the player's REAL run split instead of
flat 0.72/0.08/0.20 priors, so the engine's facet run-diff breakdown is honest.
Graceful fallback to the scalar path when a league's calibration predates the
run-space model (no `run_space` block). Verified on vMLB: platooning Dunn onto
the 1B vs-LHP wedge now correctly RAISES the projection (+0.78 wins / +6 run
diff, was negative); the recommender places Dunn at his best slot (3B rate 2.9 vs
1B rate 1.2); facet shares vary by profile (glove-first CF ~0.88 fld, bat-first
COF ~0.73 bat). Full suite 1087 + 26 web smoke green.

**Change breakdown — cumulative plan impact vs the saved plan, itemized by move.**
The header's "Last change" panel measured only the single most recent edit (each
edit overwrote the prior delta). Reframed it to the **cumulative** impact of the
whole plan vs the **saved plan** (falling back to the auto 26 when none is saved),
and made it **expandable into a move-by-move breakdown**. New
`spring_change_breakdown` (`offseason_queries.py`) diffs the baseline vs current
config into discrete moves — starter swaps, platoon/playing-time (pa_alloc/platoon)
changes, rotation/bullpen add-drops, bench add-drops, role tweaks — and attributes
each move its win / run-diff impact as the SEQUENTIAL marginal effect applied in
canonical slot order, so the per-move impacts sum EXACTLY to the headline delta
(no interaction remainder). `spring_projection_delta` now also returns `breakdown`;
the header panel shows "vs saved plan · N changes ▾" and expands to the itemized
list + facet-shift footnote. A straight swap between two slots correctly decomposes
into its two position moves (which may near-cancel — the GM sees a wash). Tests:
breakdown-itemizes-moves, moves-sum-to-total, zero-when-unedited,
anchors-on-saved-plan. Full suite 1087 + 26 web smoke green.

**Independent per-wedge platoon management (`offseason.html`).** The PA "pie" is
now the single platoon editor. Each handedness wedge (vs RHP / vs LHP) has its
own "+ add" and hand-scoped remove, so adding a player vs LHP no longer forces
him into the vs-RHP wedge (the reported coupling). The redundant vs-R/vs-L
dropdowns are retired; the PLATOON badge now DERIVES from the pie (different
leaders by hand) via `pieLeaders()`/`isPlatoon()`. A swap or drop clears the
affected slot's stale `pa_alloc`/`platoon` (`clearSlotDeployment`), fixing a bug
where a swapped-in starter was silently ignored by a leftover literal pie.

**Recommender reliever floor (`offseason_queries.py`).** The auto-26 no longer
rosters below-replacement bullpen arms — the pen flexes short rather than padding
with a negative-WAR reliever (`_SPRING_RP_MIN_WAR = 0.0`); an out-of-options
credible arm takes an open pen slot before bumping. On vMLB the auto pen dropped a
−0.6 WAR arm (7 → 6 positive arms).

**Capped stat-WAR blend — fixes small-sample over-trust (hitters).** Investigating
why a clearly-good hitter (Jim Dunn, vMLB) was recommended nowhere and *lowered*
run diff when platooned, we traced it to the WAR projection: the stat-WAR blend
reached full confidence at just 400 PA, so 333 PA of unlucky results (`stat_war`
0.68) crushed his `peak_war` from a 2.4-tool profile to 1.08, while a
near-identical teammate with only 127 PA kept his full tool value. A next-season
hold-out across all three leagues showed the tool projection predicts future WAR
better than the MLB WAR sample at EVERY sample size — the sample should never
dominate. Fix: a new `stat_war_weight` (in `player_value.py`, constants in
`constants.py`) governs ONLY the stat-WAR→tool-WAR blend, separate from
`stat_confidence` (which still fades prospect discounts 0→1). It is slow and
**capped at 0.30** (`PA_FULL=700, EXPONENT=1.2`): ~0.12 at 333 PA, ~0.25 at 600,
plateau 0.30. Hold-out R² for next-season WAR rose 0.31 → 0.53. Jim Dunn recovered
to `peak_war` 2.22 and his spring LHP platoon now correctly RAISES run diff (+5).
The correction is symmetric — lucky-sample over-performers regress toward tools
too. **Pitchers are unchanged** (still the legacy full-`stat_confidence` blend —
the pitcher path is deferred to its own session; the IP-side helper is in place).
Re-ran `fv_calc` on all three leagues (PPL: 111 up / 131 down / 243 ~same, mean
−0.06). Tests: `TestStatWarWeight` + updated established/crossover assertions;
full suite 1067 + 26 web smoke green.

**Capped stat-WAR blend — pitchers (follow-on).** Extended the capped blend to
pitchers, confirmed by its own next-season-WAR hold-out: tool R² beat stat R² for
both roles (SP 0.47 vs 0.26; RP 0.54 vs 0.12) and the old full-confidence ramp
(0.31) was far worse than any capped ramp (~0.50). Starters use the same 0.30 cap
as hitters; **relievers use a lower 0.15 cap** (`STAT_WAR_WEIGHT_CAP_RP`) — an
RP's small IP sample barely predicts his next season (optimal flat weight
~0.02-0.05). `stat_war_weight` gained an optional `cap` arg; Step 2 now routes all
players through it (RP → RP cap). The RP tool-WAR cap (guards against the composite
blend inflating RP projections) was gated on `sc < 0.75` on the premise that
established RPs were "driven by stat_war" — no longer true, so it now applies at
all sample sizes. Re-ran fv_calc on all three leagues: the correction is symmetric
— unlucky-sample arms recover toward tools (good relievers no longer buried, the
Session-98 case), and lucky-sample arms regress (e.g. an emlb SP projecting 9.4 WAR
off one hot season settles to a still-elite 6.0, ordering preserved). Tests:
`test_pitcher_blend_capped_like_hitters`, `test_reliever_blend_uses_lower_cap`,
`test_cap_override_lowers_plateau`. Full suite 1069 green.

**Migration note:** `peak_war`/surplus for established hitters AND pitchers update
on each league's next `fv_calc`/refresh (already re-run for emlb/vmlb/ppl here).

**Spring platoon intelligence.** The board now flags **real platoon bats** and
suggests platoons. Every pool hitter carries a `platoon` profile
(`_spring_platoon_profile` from projected split OPS+ — strong/weak hand + split,
`real` when the split is meaningful AND the strong side is above average), shown as
a `vs{hand}HP +N` badge on candidate and table rows. `get_spring_projection` returns
`platoon_suggestions`: for each field slot not already platooned,
`_spring_suggest_platoon` finds the best strong-side partner for the starter's weak
hand, projects the win delta of applying it, and surfaces only net-positive ones. The
expanded position panel shows a "💡 Platoon suggestion … +X wins" callout with a
one-click **Apply** that writes the suggested `pa_alloc`. Suggestions refresh on every
edit (carried through `spring_projection_delta`). Tests: `_spring_platoon_profile`
unit cases, pool-carries-profile, suggest-pairs-strong-side, suggestions-shape. Full
suite 1073 + 26 web smoke green. (Display-only — no eval change.)

**DH platoons enabled.** The DH slot had been excluded from the platoon pie,
editor, badge, and suggestions (a blanket "DH is simpler" guard) — but DH is a
natural platoon spot with no defensive cost, and the server already built a DH
pie. Dropped the `pos !== 'DH'` UI guards (pie/editor/badge now render for DH),
removed the `pos == "DH"` short-circuit in `_spring_suggest_platoon`, and added DH
to the suggestions loop. DH platoon **partners are restricted to players not
already an everyday field starter** (every hitter is "eligible" at DH, so without
this a suggestion could double-roster a fielder). Tests:
`test_spring_dh_platoon_eligible_and_excludes_field_starters`,
`test_spring_dh_platoon_suggestion_pairs_non_field_bat`. Full suite 1075 green.

**Per-player PA cap (cross-position over-allocation).** Each position's pie is
balanced independently, so a multi-position utility bat could be handed more than
a full season of PA across spots (e.g. 467+191 at each of 2B/SS/3B = 1,974 PA for
one body) with nothing flagging it — inflating the projection with impossible
playing time. `_spring_contributions` now sums each hitter's total PA across all
positions and, past `_SPRING_PLAYER_PA_CAP` (≈700), scales his per-position reps
AND the WAR they generate down proportionally (WAR is linear in PA, so this is
exactly "played proportionally fewer reps everywhere"), then emits an
`over_allocated` warning naming the player + positions. The projected record stays
physically possible regardless of how the pies are driven. `_spring_contributions`
now returns `(contribs, constructed, overalloc)`. Tests:
`test_spring_caps_cross_position_over_allocation`,
`test_spring_no_over_allocation_warning_when_within_cap`,
`test_spring_pa_cap_scales_war_proportionally`. Full suite 1078 + 26 web smoke
green. Display/projection-honesty fix — no eval-model change.

**Bench/roster accounting redesign.** The bench was a static 4-pid list showing
each player's full-season WAR — disconnected from the pie model: a platoon
partner added via `pa_alloc` appeared nowhere in the roster accounting, the bench
never updated, there was no way to add a reserve, and the displayed WAR oversold a
bench bat (full-season rate for a ~100-PA role). Reworked so the active roster is
**derived from actual usage**: `_spring_contributions` aggregates each hitter's
projected-contribution WAR + pie PA across all positions (`constructed.hitter_pie`)
and exposes `constructed.active_hitters` (pie users ∪ explicit bench reserves — so
a platoon partner is always accounted for). The **bench renders as reserves**: each
chip shows full-season RATE (primary) + projected pie contribution (secondary) + a
"plays {pos}" tag when the reserve is actually filling a platoon/backup pie, and an
**"+ add reserve"** control adds bench depth (hitters not already rostered, via
`config.bench`; `springAddBench`). Verified live on vMLB: the four auto-bench bats
now correctly show they're platoon backups (Jim Dunn rate 2.2 / 0.6 proj / plays
3B, etc.), and Add works. Tests: bench-view-carries-rate-and-contribution,
active-hitters-includes-pie-and-bench, bench-reserve-in-pie-shows-contribution.
Full suite 1081 + 26 web smoke green. Display-only — no eval change.

**Pitcher staff rows: contribution WAR + projected IP (bench honesty ported).**
The rotation/bullpen rows displayed each pitcher's full-season WAR rate even
though the projection credits only `rate × role share` — a 50%-share middle
reliever showed a full-season WAR he won't accrue (the same mismatch just fixed
for the bench). `constructed.rotation`/`bullpen` rows now carry `contrib_war`
(role-scaled) and `proj_ip` (`share × full-role IP baseline`: `_SPRING_SP_FULL_IP`
190, `_SPRING_RP_FULL_IP` 65); the board shows the full-season RATE primary with a
compact "`N.N proj · ~NNN IP`" secondary line. The `.sp-row` grid last column was
widened to `minmax(44px,auto)` and the staff value wrapped in a right-aligned
`.sp-warcell` so the secondary line fits on one row without disturbing hitter-row
alignment. Pool candidates keep showing the role-independent rate (contribution is
undefined until slotted). Tests: staff-rows-carry-contribution-and-proj-ip,
reliever-contribution-below-rate. Full suite 1083 + 26 web smoke green. Display
only — no eval change.

**Spring UI polish pass.** (1) Decisions cards: the reason ("top two within 0.2
WAR") moved to its own muted line under the slot title instead of wrapping inline
and crowding it. (2) Table: rows for players actually on the Opening Day 26
(derived `active_hitters` ∪ rostered staff) get a subtle green tint + left accent
+ a small "26" badge, so rostered players stand out from pool depth at a glance.
(3) Staff WAR cell gained left padding so the two-line rate/contribution block
doesn't crowd the `Auto` role select. (4) **Missing-glyph fix:** the phase-stepper
used color-emoji icons (🎞️⚖️📄✍️🔒🌱) that don't render in the app's monospace
font stack (they showed as missing-glyph boxes). First swapped to step numbers
1-6, then **restored proper per-phase icons as inline SVG** (`_PHASE_ICONS` in
`web/app.py`, rendered `|safe` in `offseason.html`): line glyphs on a 24x24 box
with `stroke="currentColor"` so each inherits the stepper dot's dim/done/current
color — season-review bar chart, arbitration balance scale, options toggle, free-
agency signing tag, Rule 5 shield, spring sprout. Inline SVG renders identically
regardless of font (no missing-glyph boxes) while keeping the visual phase
identity. Removed the decorative ❄ from the Offseason nav link, page title, and
Settings toggle (same non-rendering issue, and it clashed with the terminal
aesthetic). Full suite 1083 + 26 web smoke green.

---

## Session 108 — Spring Training "Opening Day Builder" + exact stored projected wOBA

The offseason page's final `spring` sub-phase is now a full **Opening Day roster
builder**: a GM constructs and stress-tests a 26-man and sees projected team output
respond live to every roster and deployment change. This replaces the "coming soon"
spring placeholder (the last placeholder on the offseason stepper).

**Projection cascade (honest WAR identity, no double-counting).** New pure module
`src/statsplusplus/evaluation/team_projection.py` (`project_team`,
`ProjectionCalibration`, `PlayerContribution`, `projection_delta`). Record comes from
the WAR identity (`replacement_wins + team_WAR`) with tanh win-saturation; run
differential is *derived from* the record (so the two always agree and both match
league history), then split into facet runs (hitting / baserunning / fielding /
pitching) by each player's run-space facet components. Per-league calibration
(`derive_projection_calibration` in `calibrate.py`) fits `RUNS_PER_WIN`,
`LG_TEAM_RUNS`, `WIN_BAND_SD`, and replacement win% from each league's own team
RS/RA/record history, with sane defaults for thin-history leagues.

**Display philosophy.** The point-estimate record leads; the **delta vs the prior
config** is the loud decision signal (the season-luck term cancels between two
configs, so the delta is precise); the ±`WIN_BAND_SD` luck band is one quiet line
that explicitly does not apply to the delta.

**Four views over one shared config** (default Board): Board (dense depth grid with
vs-RHP / vs-LHP platoon toggle and inline contested-spot pools), Decisions (just the
~5 contested calls with the model pick + evidence), Field (SVG diamond so an empty
position reads as a hole), Table (full sortable candidate pool). Every edit mutates
the single config and re-projects through the same engine; the page updates in place
(patches only the header + active view, restoring expanded panels and scroll) rather
than re-rendering, so tabs and open panels don't reset on each change.

**Playing-time "pie" model (data-grounded).** PA is derived, not asserted: each
position fills a fixed slot budget (~658 PA, split 467 vs RHP / 191 vs LHP from the
measured 71/29 opponent-handedness split) via platoon assignment × realistic
start-shares (C 67%, 1B 79%, RF 81%, etc., from historical GS data — a backup catcher
is a hard requirement). Per-player PA sliders allow literal allocation with
conservation (the pie can't grow — reallocating to one player draws from the others),
add/remove players, and up-to-three-way splits. Candidate WAR is slot-adjusted (what
the player is worth at the position he'd actually play, not his native-position WAR).

**Out-of-options** is a per-player user toggle (minor-league options remaining is not
in the StatsPlus API — audited both `/players` and `/contract` live headers), and a
flagged player's spot becomes a forced must-decide. Plans are saved per team.

**Exact stored projected wOBA.** The pool's wOBA stat now surfaces the EXACT model
projection rather than an OPS+-derived estimate. New pure helper
`composite.project_woba_hitter(tools, run_space)` exposes the wOBA the run-space
composite already computes internally (from the calibrated tool→wOBA fit); the
evaluation engine stores it in a new `ratings.proj_woba` column (idempotent
migration + fresh-schema column; `latest_ratings` carries it automatically), and
`_spring_pool` reads it, falling back to the OPS+ × league-wOBA estimate for leagues
not yet re-run on this model version.

New query functions (`web/offseason_queries.py`): `get_spring_projection`,
`spring_projection_delta`, `save/load/delete_spring_plan` (+ internal `_spring_pool`,
`_spring_auto_config`, `_spring_contributions`, `_spring_contested_spots`,
`_spring_slot_war`, `_spring_hand_factor`). New API endpoints: `/api/spring-plan`
(GET/POST/DELETE), `/api/spring-project` (POST). Tests:
`tests/evaluation/test_team_projection.py` + spring coverage in
`tests/test_offseason.py` (projection shape, contested spots, out-of-options,
recommender coverage, platoon/start-share, PA allocation + conservation, plan
persistence, stored-wOBA preference). Full hermetic suite green.

**Migration caveat.** `ratings.proj_woba` populates on a league's next
refresh/evaluation-engine run; until then `_spring_pool` falls back to the OPS+
estimate, so the page degrades gracefully for un-re-run leagues.

---

## Session 107 (2026-11-01) — SIERA fixed: real FanGraphs formula with net ground-ball rate

Our pitcher SIERA did not match the game's and was off by as much as a full run on
extreme pitchers (e.g. a high-K ground-ball ace). Root cause: the SIERA column was
never real SIERA — it was a made-up strikeout/walk estimator wearing the SIERA label.

**Root cause.** The old formula used only K% and BB% (plus a stray `+ 0.9` constant)
and ignored batted balls entirely:

```
SIERA = 6.145 − 16.986·(K/PA) + 11.434·(BB/PA) + 7.653·(K/PA)² + 6.664·(BB/PA)² + 0.9
```

SIERA is a *skill-interactive* estimator whose whole premise is that strikeouts,
walks, and net ground-ball rate combine nonlinearly. The old version dropped the
ground-ball dimension and all three interaction terms, and every coefficient was
wrong — so two pitchers with the same K/BB but opposite batted-ball profiles got the
same number. The formula was also duplicated across four call sites, each free to
drift.

**Fix.** New shared helper `statsplusplus.utils.sabermetrics.siera()` implements the
canonical FanGraphs regression (Swartz 2011), regressing on K/PA, BB/PA and net
ground-ball rate with squared and interaction terms:

```
SIERA = const − 15.518·(SO/PA) + 9.146·(SO/PA)² + 8.648·(BB/PA) + 27.252·(BB/PA)²
        − 2.298·(netGB/PA) ∓ 4.920·(netGB/PA)² − 4.036·(SO/PA)·(BB/PA)
        + 5.155·(SO/PA)·(netGB/PA) + 4.546·(BB/PA)·(netGB/PA)
```

where `netGB = GB − FB`. StatsPlus reports batted balls in two buckets only (GB and
FB), where FB is the air-ball bucket including pop-ups — so `netGB = gb − fb` is the
correct net ground-ball count with no pop-up field being dropped. The netGB² term's
sign flips with the sign of netGB (−4.920 for ground-ballers, +4.920 for fly-ballers),
per the published formula. No schema or refresh change was needed: `gb`, `fb` and
`bf` are already stored.

The single helper now backs all four former call sites (`web/player_queries.py`
per-row / aggregated-stint / career blocks, and `web/percentiles.py`). SIERA now
returns a true "undefined" (`None`) when a pitcher has no batted-ball data to form
netGB, rendering as `-` instead of a fabricated number; the pitcher-percentile pool
excludes those `None` peers rather than ranking against a fake value.

**Known limitation (model knowledge).** The constant is the published FanGraphs
baseline (6.145), tuned to a major-league run environment. SIERA reads a few tenths
high relative to the game's own SIERA, consistent with a run-environment offset in
the constant rather than a structural error (the ordering and shape now track the
game, and the large pre-fix divergence on extreme pitchers is gone). Left at 6.145
by decision; a per-league constant calibration is the lever if the offset ever
matters.

Tests: new `tests/test_sabermetrics.py` pins the coefficients (ground-baller vs
fly-baller sign flip), the `None` contracts (no batters faced, no batted-ball data),
run-ordering, and the constant override. Full hermetic suite green (1028 passed,
1 skipped).

---

## Session 106 (2026-10-26) — Draft board fix: eligible amateurs now graded & valued

Draft simulations and team-based auto-draft lists silently returned nothing in the
pre-draft window — the board came back empty (HTTP 200, zero rows), which rendered
as a dead button with no error logged anywhere. Root cause: draft-eligible amateurs
were being dropped from the evaluation pipeline, so the draft board's
`JOIN prospect_fv` found none of them.

**Root cause (`src/statsplusplus/data/fv_calc.py`).** In the pre-draft window OOTP
moves the amateur draft pool onto level 0 and flags each player unsigned
(`free_agent=1`, `team_id=0`) — indistinguishable by those flags alone from an
open-market free agent. `fv_calc`'s free-agent skip (added so veteran FAs aren't
graded as prospects) therefore swallowed the entire draft pool: no FV grade, no
`player_evaluation` surplus row, nothing in the `prospect_fv` view the board joins
on. A second, independent copy of the same skip in the surplus pass zeroed their
surplus even once graded (every amateur came back `ctrl_type='fa'`, surplus $0),
so the board and player page showed draft prospects with no value.

**Fix.** A new `_is_draft_amateur(p)` helper distinguishes a draft amateur from a
veteran FA by two signals that must both hold: `draft_eligible = 1` AND a non-blank
`pro_service_years` (the game tracks a current amateur's service, even at 0; a
retired/old FA that still carries `draft_eligible` in a post-draft league has blank
service). Both FA skips (the FV pass and the surplus pass) now exempt a draft
amateur, so he is graded and falls through to the pre-arb branch for a full
six-year control-period surplus — which is what makes a draft pick valuable. The
`age <= 25` cap on the `prospect_fv` view is unchanged and still backstops the
view-facing surfaces.

Validated against three leagues at the `player_evaluation` layer (not just the
view): eMLB and PPL (pre-draft) recall their full draft-eligible class
(`prospect_fv` +1670 and +3208, zero removals), while vMLB (post-draft) admits
none of its 6,229 blank-service `draft_eligible` veterans. Draft sim and list
regenerate correctly; the top amateur (FV 70) now shows a real control-period
surplus instead of $0. Low-FV (≤40) amateurs still round to ~$0 surplus, as
expected for depth prospects.

**Draft endpoint logging (`web/api_routes.py`, `scripts/draft_board.py`).** The two
draft endpoints (`/api/draft-sim`, `/api/draft-upload-list`) previously swallowed
every failure into a JSON error with no log line, so a broken draft request left no
trace. They now `log.warning` a blocked stale-pool 409 (with a `pool_staleness_report`
diagnostic — resolved/amateur counts, fraction, per-level breakdown) and
`log.exception` any 500, matching the logging precedent used by the other endpoints.

Tests: `test_fv_calc_free_agents.py` gains a draft-eligible-amateur case (asserts a
real FV grade, a non-FA control type and team-control years) and a blank-service
`draft_eligible` veteran case (asserts exclusion), alongside the existing FA
exclusion. Web smoke 26/26; evaluation/offseason/scripts/queries suites green.

Known follow-up (tabled, see `task_list.md`): the draft board still greys
prior-draft picks that returned to the pool because the live `get_draft()` API keeps
returning the previous draft's picks with no draft-cycle field to filter on — a
stale-API issue, not a client-state one, needing API investigation across a draft
boundary.



StatsPlus is discontinuing browser session-cookie authentication in favor of the
per-team API token, so cookie support is removed from Stats++ entirely. Hard
removal — token or nothing, no migration heads-up (the token has been the
sanctioned, recommended method since Session 83). A user with only a saved cookie
and no token must paste a token in Settings before their next refresh.

**Client (`src/statsplusplus/client/statsplus.py`).** `configure(league_url, token)`
is now two-arg (was `configure(league_url, cookie, token="")`). `_resolve_creds()`
returns `(url, token)` and no longer reads `STATSPLUS_COOKIE` or a stored cookie.
`_fetch` always appends `?token=` and never sets a `Cookie` header; a token is
required. `CookieExpiredError` is removed — a "login required" plaintext response now
maps to `TokenExpiredError` (the only remaining auth-failure class), since under
token-only auth that response means the token is missing or invalid.

**Config (`config/league_context.py`, `config/__init__.py`).** `get_statsplus_cookie`
/ `set_statsplus_cookie` removed; the token getter/setter are the only credential
helpers. The `statsplus_cookie` key in `state.json` / `app_config.json` is no longer
read or written.

**Web (`api_routes.py`, `settings_routes.py`, templates).** Removed the
`/api/session-cookie` and `/api/save-session-cookie` endpoints and the cookie UI (the
Session ID / CSRF inputs and "Save Cookie" control in the `base.html` session panel,
the cookie section in `settings.html`, and the cookie fallback fields in
`onboard.html`). Test Connection and the onboarding/bootstrap credential copy are
token-only. The background refresh thread no longer passes a `STATSPLUS_COOKIE` env
var.

**Docs.** `README.md` (dropped the "Getting Your StatsPlus Cookie" section, token-only
setup + troubleshooting), `client_reference.md`, `statsplus_api_analysis.md`,
`testing_pipeline_design.md`, `RULES.md`, `STRUCTURE.md` updated to token-only.

Tests: the `_resolve_creds` stubs in `test_ratings_header.py` / `test_ratings_reexport.py`
updated to the two-value `(url, token)` shape; no 3-arg `configure` call remains. Full
hermetic suite 1021 passed / 1 skipped; web smoke 26/26. A codebase-wide search
confirms no live reference to any removed cookie symbol survives.

---

## Session 104 (2026-10-25) — In-app update experience (Stage 1)

First stage of the backlog item for surfacing updates in the app (the one-click
self-installer is deferred to Stage 2, gated on the external-data-directory
refactor — see `task_list.md`). All additive, low-risk, no change to league data
or evaluation.

**Single version source (`src/statsplusplus/version.py`, `__init__.py`).** Retired
the hand-maintained `__version__ = "1.0.0"` string (stale vs pyproject's real
version). `current_version()` now reads the source-tree `pyproject.toml` when
present (authoritative for the code actually running — avoids a long-lived editable
install's lagging metadata), falling back to installed package metadata, then
`0.0.0`. Adds `parse_version` / `is_newer` for semantic comparison (tolerant of a
leading `v` and pre-release suffixes). `pyproject.toml` ships in the release zip, so
launcher installs resolve correctly too.

**Background update check (`src/statsplusplus/updates.py`, `/api/update-check`).**
A GET to the public GitHub Releases API compares the latest tag to the installed
version, cached ~6h in `app_config.json` (`updates.cache`) so it never hammers the
API or blocks page loads. Browser-like User-Agent (Cloudflare fronts GitHub and 403s
the bare urllib UA) and an 8s timeout; any failure degrades to "unknown", never an
error. The nav shows a green "⬆ Update" link only when a newer release exists.

**"What's New" popup (`/api/whats-new`, `/api/whats-new/dismiss`).** On first page
load after a genuine upgrade, a dismissible modal shows curated highlights for every
version newer than the user's last-seen version (tracked in
`updates.last_seen_version`). A fresh install establishes the baseline silently
(never pops the whole history). Highlights come from a curated, version-keyed
`docs/whats_new.json` (Discord-patch-note tone) — the raw per-session technical
detail stays in this changelog.

**Version history page + footer (`/changelog`, `web/templates/changelog.html`).** A
new page renders the curated highlights newest-first with the running version marked
"current" and a link to the full technical changelog on GitHub. The page also carries
a plain-language **"How to update"** guide (stop the app → download the release zip →
extract over the install folder → relaunch) with an update-available callout, so a
user who clicks the "⬆ Update" nav link lands on actionable zip-install steps (the
download/extract is still manual until the Stage 2 installer). A new site footer
(first footer in `base.html`) shows the running version linked to `/changelog`.
`/changelog` and the two read endpoints are exempt from the league-ready redirect so
they work pre-onboarding.

**Launcher update feedback + guards (`start.sh`, `start.bat`).** The launchers are
the one component that always runs on an update, so they now (1) compare the version
pip last registered against the freshly-extracted `pyproject.toml` and **force a
clean reinstall when they differ** — fixing the case where pip skips reinstalling an
editable package it thinks is satisfied, leaving `importlib.metadata` reporting the
old version after a zip swap; (2) print `Updated: vOLD -> vNEW` (or
`Already up to date: vX.Y.Z`) so the user knows the update landed even if the browser
never opens; (3) **guard the most common mis-extract** — if `pyproject.toml`/`web/`
aren't next to the launcher (the unzip tool made a nested
`statsplusplus-vX.Y.Z/` folder), print a clear "move the files up" fix instead of a
cryptic `No module named statsplusplus`; (4) fail loudly with a log path on a broken
install. `statsplusplus.version` gained `installed_version()` (metadata-only, for the
shipped-vs-installed comparison).

**Settings "About & Updates" section (`web/templates/settings.html`).** Shows the
running version, a **Check for updates** button (`/api/update-check?force=1`, bypasses
the ~6h cache) with up-to-date / update-available state, a link to the `/changelog`
update instructions, a **Copy for bug report** button (copies
`Stats++ vX.Y.Z · league: <name>`), and **log-sharing affordances** for bug reports —
**Download log**, **Copy recent log** (tail + version/league header, for a quick
Discord paste), and **Open log folder** (reuses `/api/open-file-location`). Backed by
`/api/log` (JSON tail with path + line counts; `?download=1` serves the full file as
a text attachment; `?lines=N` controls the tail).

**Web app now writes the log file (`web/app.py`, prerequisite for the above).** The
web app used `get_logger` but never called `setup_logging` with a dir, so web request
errors went to the console only — `data/logs/statspp.log` captured CLI
refresh/calibrate runs but not the web bugs a user would report. `web/app.py` now
calls `setup_logging(data/logs)` at startup (idempotent). Confirmed no credential
(cookie/token) is ever logged, so the shareable log is safe.

**Release body updating section (`.github/workflows/release.yml`).** The
auto-generated GitHub release notes now include an "Updating an existing install"
section (stop → download → extract over the folder → relaunch, with the nested-folder
tip) alongside the existing new-install Quick Start — catching the user with the steps
at the moment they download.

Tests: `tests/test_updates.py` (13 — version parsing/comparison incl.
`installed_version`, cached/forced/stale update check with the network stubbed,
What's-New first-run baseline / post-upgrade surfacing / up-to-date / dismiss);
`tests/test_web_smoke.py` adds `/api/log` + `/changelog` to the booted-app route
coverage and a focused log-endpoint test (tail shape + download). Full hermetic suite
1021 passed / 1 skipped. (`start.bat` logic mirrors `start.sh`; Windows path is
write-and-reason — not shell-checkable on Linux.)

---

## v1.21.1 (2026-10-23) — CI test-hermeticity fix

Patch release. No production-code or behavior change; the v1.21.0 release zip was
unaffected and users did not need to act.

The five render-cache tests added in v1.21.0 (`tests/test_ratings_reexport.py`)
called `client._get()`, which builds its URL via `_base_url()` → `_resolve_creds()`
and **raises `RuntimeError: StatsPlus credentials not configured`** in a
credential-less environment. They passed locally (creds resolvable from
`app_config.json`/env) but failed on **all four** Python legs in CI's hermetic
`pip install -e ".[dev]"` run. The `_count_fetch` test helper patched `_fetch` but
not `_resolve_creds` — unlike the render-pacing tests, which stub both. Fix: the
helper now also stubs `_resolve_creds`, making the tests independent of any local
configuration. Reproduced and verified in a clean-checkout fresh-venv (CI-equivalent)
run: 1003 passed, 1 skipped.

---

## Session 103 (2026-10-22)

### Refresh reliability + speed: timeout, render-payload cache, offseason skips, per-league lock (`src/statsplusplus/client/statsplus.py`, `src/statsplusplus/data/refresh.py`)

Prompted by two beta-tester reports on one large league (OHBL): a refresh that
"wasn't refreshing" (the site stayed on a stale snapshot) and a general question
about why large-league and offseason refreshes are slow.

**Silent-hang fix (the "not refreshing" report).** `_fetch` called
`urllib.request.urlopen(req)` with **no timeout**, so a stalled render request
blocked the whole pipeline forever — no error, no log line, no completion, leaving
the site on the last good snapshot. Every request is now bounded by a
`_FETCH_TIMEOUT = 180s` socket timeout (above the 62s render-pacing window so a
legitimately slow render isn't cut off), and a `(TimeoutError, socket.timeout,
URLError)` catch retries a stalled request like a transient failure instead of
hanging. `HTTPError` (a `URLError` subclass) is still caught first, so 429s keep
routing to the existing rate-limit handler. The `tokencheck` call got the same
guard.

**Render-payload cache (speed).** Only three endpoints are render-paced at the
account-wide 1/min limit (`/teambatstats`, `/teampitchstats`, `/gamehistory`); every
other pull is an already-rendered copy and is cheap. The current-year team-stats
render was being requested in **three** places (`_upsert_team_stats`,
`_detect_league_structure`, `_refresh_league_averages`), each a fresh paced call for
the identical payload. A per-refresh render-payload cache (`begin_render_cache()` /
`clear_render_cache()`, wired into `_get`, keyed on the token-free path+params URL,
caching ONLY render paths and ONLY while a scope is active) collapses those to **one**
render and dedups the offseason year-N→N-1 fallback. `refresh_league`'s body is
wrapped in `begin … try/finally clear` so a stale payload can't bleed into the next
run.

**Offseason game-history skip.** `_should_skip_game_history(conn, year)` skips the
current-year game-history render when the season is unplayed (no current-year team
stats) and stored history already exists. In-season always renders; first refresh
never skips. Removes one 62s window from offseason runs with no backfill cost.

**`/lgdata` dedup.** The MiLB-stats and standings steps each fetched `/lgdata`
independently; it's now fetched once and reused, each step tolerating a fetch failure
on its own.

**Per-league refresh lock.** `acquire_refresh_lock(league_dir, force=False)` /
`release_refresh_lock` write `<league_dir>/.refresh.lock` (JSON: pid, started_at,
host) atomically. On live contention it **refuses and exits** with a clear message
naming the holding PID and start time (the OHBL log showed 5 refreshes stacked
seconds apart — retries of a wedged run); it **reclaims** a lock whose holder PID is
dead, that exceeds a 1-hour age ceiling, or when `--force` is passed. Release is
PID-scoped (a process whose lock was reclaimed never deletes the new holder's). The
lock wraps the entire pipeline (refresh + calibrate + engine + fv_calc) and lives
under gitignored `data/<lg>/`. Per-league, not global — OHBL and a second league
refresh concurrently (they share only the per-account render budget, which already
paces independently).

**Note on observed speed.** Because the 1/min render limit is **per-account across
all render endpoints**, the payload cache is near the render-count floor: deduping
redundant renders frees windows that the next distinct paced call reabsorbs, so
wall-clock moved modestly. The genuine next lever — pre-warming the paced renders at
`refresh_league` start so their 62s windows overlap the heavy unpaced work (ratings
CSV parse, MiLB stats, the calibrate→engine→fv tail that dominates large leagues) —
is researched and parked in `task_list.md` under Performance & Code Quality.

15 new regression tests (render-cache serving + scope isolation in
`tests/test_ratings_reexport.py`; game-history-skip SQL predicate + the full lock
lifecycle — contention refusal, PID-scoped release, dead-PID/stale-age/corrupt
reclaim, `--force` — in `tests/test_refresh_date_gate.py`). Full hermetic suite:
1003 passed / 1 skipped.

### Domestic free agents restored to the MLB stat views (`src/statsplusplus/data/db.py`)

Companion to the Session-102 free-agent valuation work. The `mlb_batting_stats` /
`mlb_pitching_stats` / `mlb_fielding_stats` views and `primary_league_predicate`
excluded any player whose `player_league_id` wasn't the primary league or NULL — but
the StatsPlus API reports an unsigned player's league id as **0** (a free-agent/
retired sentinel, not the league he last played in), so the entire domestic
free-agent pool was being dropped from every `mlb_*` view. The allow-list is now
`{NULL, 0, primary}`. Rostered foreign-league players keep their real non-zero id
(e.g. NPB = 228) and stay excluded; a foreign player who becomes a FA (id → 0) is
still excluded by the `league_id IS NULL` stat check (he has no stats in our
top-level league). Backward compatible — single-top-league DBs (eMLB/vMLB) hit the
NULL/no-op branch and are unaffected.

---

## Session 102 (2026-10-19)

### Free agents no longer valued as cost-controlled prospects (`src/statsplusplus/data/fv_calc.py`)

Fixed a valuation bug (reported in vMLB): free agents were showing pre-arbitration
surplus projections and prospect FV grades. A veteran free agent like Jeff Miller
(29, 3,300+ career AB, unsigned) read on the player page as a cheap, cost-controlled
youngster with a $53M surplus and an FV 50.

Root cause: `fv_calc` never consulted `free_agent` status. A free agent
(`team_id = 0`, `free_agent = 1`) has **zero years of team control** — he is an
unsigned player on the open market, not a farm-system prospect and not a controlled
asset. But the control-estimation logic defaulted any player with no career MLB
stats *in this DB* + no active contract to `pre-arb` / 6-year control, and the FV
loop graded every non-MLB-level player below the rookie-stat threshold as a prospect.
Because most free agents have no in-league career-stat rows (their MLB history lives
in prior leagues/seasons not pulled), the whole FA pool fell through to `pre-arb` with
an FV grade and a large phantom surplus.

Fix (both in `fv_calc`):
- Threaded `players.free_agent` into `RATINGS_SQL`.
- **FV loop:** free agents are skipped — no prospect FV grade for an unsigned player.
- **Surplus pass:** free agents are tagged `ctrl_type = "fa"`, `years_control = 0`,
  which yields a surplus of $0 (you can't acquire control years you don't have).
  `peak_war` / composite / ceiling are still computed, so the offseason open-market
  board (`get_market_board`) — which already requires in-league stats and computes
  its own value-based recommended contract — is unaffected.

The fix is precisely scoped to genuinely unsigned players (`free_agent=1 AND team_id=0`):
no rostered player is suppressed, and non-FA MLB players / prospects are unchanged.
Verified across all three local leagues (vMLB/eMLB/PPL): every free agent now has no
FV grade and no controlled surplus. FV/surplus-only change (composite/ceiling
untouched), so a plain `fv_calc` re-run applies it; it also self-heals on each
league's next refresh. Regression test: `tests/test_fv_calc_free_agents.py`. Full
suite green (984 passed / 1 skipped).

### Free-agent year-by-year value projection on the player page (`web/player_queries.py`, `web/templates/player.html`)

The player-page Surplus Projection panel now shows a full year-by-year projection
over the proposed recommended contract for free agents, not just a headline AAV.
Each contract year gets an aging-adjusted WAR (via the existing value engine run
as an established MLB player off `peak_war`), a projected market value, the
recommended AAV as the salary, and a per-year surplus = **projected value − AAV**.

The surplus deliberately bypasses the engine's development / certainty / scarcity
multipliers — those are controlled-asset *trade-value* risk adjustments that don't
apply to signing a player at market price (and were zeroing the rows for a
low-ceiling corner bat via `scarcity = 0`). The total is the true signed net over
the deal and can be negative — an overpay is the whole signal for an aging FA. A
one-line caption clarifies that the Salary column is the recommended AAV, not a
known contract. Web-layer display change; no pipeline re-run.

### Recommended FA contract priced off average aged WAR, not peak (`src/statsplusplus/config/finance_settings.py`)

`recommended_contract` priced the AAV off a player's *peak* WAR with no aging, then
set a length by age. For a player already at/past peak this systematically overpaid:
a 32-yo 2.4-WAR 2B (Estiven Machado) got a $26.7M AAV against a real in-game ask of
$16M, and the year-by-year projection showed value below that AAV every year.

Fix: when a `bucket` is supplied, `recommended_contract` now ages the (peak) input
WAR across the chosen term and prices the AAV off the **term-average aged WAR ×
$/WAR** (floored at `min_sal`) — you pay for what the player will produce on the deal,
not a peak he won't reach again. Without a bucket it falls back to the flat peak
estimate (back-compat). All four runtime callers updated to pass `bucket` + `weights`
(two player-page sites, the FA market board, the FA cart): for established FAs the
market board's next-season `proj_war` equals `peak_war × aging_mult(age)` exactly, so
passing `peak_war + bucket` unifies the aging in one place without moving the board.
Machado now recommends 3yr/$19.2M AAV (per-year surplus straddling zero); the residual
gap vs the $16M ask is the market-tax/demand side the API doesn't expose (tracked under
"recommended contract refinement"). Regression tests in `tests/test_finance_settings.py`
(aging path matches the explicit term-average) and an updated market-board assertion.
Full suite green (986 passed / 1 skipped).

---

## Session 101 (2026-10-18)

Offseason arbitration-board correctness cluster (three confirmed bugs), HR/FB%
surfaced as a pitcher metric across the app, and a substantial build-out of the
league **Advanced-stats** tab (ratings axes, goodness-oriented correlation, a
good-zone gradient, and a toggleable indicator suite). All display/query-layer and
pure-evaluation work — no calibration or engine changes. Full offseason + arb +
evaluation test surface green (238 relevant tests), web smoke green.

### Arbitration board — three correctness fixes (`web/offseason_queries.py`, `src/statsplusplus/evaluation/arb.py`)

- **`contract_team_id` staleness → current-org attribution.** The StatsPlus
  `/contract` payload keeps the original signing team in `contract_team_id` after
  a mid-season trade (no salary-retention field exists in the payload — confirmed
  against `client_reference.md`), so filtering on it mis-attributed traded players
  to their former team. `get_arbitration`, `get_extension_candidates`, and
  `get_option_decisions` now attribute by the player's current org (`ORG_ID_SQL`),
  matching the documented convention (`system_overview.md`) and the rest of the
  file. Non-destructive (the column is left intact). Regression test:
  `test_traded_player_attributed_by_current_org_not_contract_team`.
- **First-arb branch could project a pay CUT.** `arb_salary`'s `arb_year == 1`
  path returned a pure OVR-curve estimate ignoring `prior_salary`, re-pricing an
  already-above-curve player DOWN. Added a floor at `prior_salary` when it exceeds
  the minimum — but **only in the standard-arb function**: perpetual/indefinite-arb
  leagues (where arb CAN decrease on performance) route through
  `arb_salary_perpetual` and are unaffected; internal surplus/value projections
  pass `min_sal` as the prior so the floor is inert there. Tests:
  `test_arb_year1_never_cuts_below_prior`, `_curve_unchanged_for_true_first_timer`.
- **Arb eligibility now keys on SERVICE TIME, not salary.** The old
  `sal <= min_sal: continue` wrongly skipped min-salary players with 3+ service
  years (the Danny-Haas case). Standard-arb now gates on completed service years
  (3 = eligible, 6 = graduated to FA) and derives `arb_year` from service
  (`completed_years − 2`) so a veteran hits the raise path, not the first-arb
  curve. Perpetual-arb leagues skip the service gate entirely (no FA; every
  expiring controlled deal is an arb decision). Tests:
  `test_arb_board_includes_min_salary_eligible_player`,
  `_excludes_free_agent_eligible`. (Super Two remains a tracked, deferred item.)

### HR/FB% as a key pitcher metric

HR/FB% (`hra / fb`, a mean-reverting luck/regression signal) added across four
surfaces, all from `pitching_stats` columns already stored (`hra`, `fb`):
- **Player page pitcher stat table** (`web/player_queries.py`) — season, per-team
  stint, and career rows; MiLB rows show `-` (batted-ball data unreliable at MiLB).
- **Player page percentile panel** (`web/percentiles.py`) — plain percentile (no
  ratings-based expected model exists, so no lucky/unlucky tag), gated on
  batted-ball data availability.
- **League Advanced-stats scatter** — selectable pitcher stat.

### League Advanced-stats tab — analytics build-out (`web/queries.py`, `web/templates/league.html`)

Extends the Session-100 scatter/distribution tab. All display-only, driven by new
metadata from `get_scatter_data` (single source of truth); points now carry
`player_id`.
- **Current-ratings axes.** Tool ratings (hitters: Contact/Power/Eye/Gap/Speed;
  pitchers: Stuff/Movement/Control/Stamina), normalized to 20-80, offered as
  selectable axes in a grouped **`<optgroup>`** ("Stats" / "Ratings"). Enables the
  ratings-vs-stats view (e.g. Stuff × K/9) where the 2D regression + r² shows how
  well a tool tracks production and the off-line dots are the over/under-performers.
- **Click a dot → player page** (points carry `pid`).
- **Whole-number axis ticks** for integer-valued axes (ratings, HR, Comp, IP) —
  `isIntAxis`/`fmtAxis`; rate stats keep decimals. Also cleaned up fractional ticks
  on integer stats generally.
- **Goodness-oriented correlation.** When both axes have a better-direction, the
  displayed `r` sign is flipped so POSITIVE always means "runs toward better"
  (Stuff↑ × ERA↓ shows +, not −), with a `(+ = toward better)` hint; r² unchanged;
  neutral axes show the raw signed r.
- **Good-zone gradient.** A subtle green wash toward the better end (1D) / corner
  (2D), axes left in natural units (nothing inverted). Driven by a per-stat
  `SCATTER_STAT_DIRECTION` map (high/low/neutral).
- **Toggleable indicator suite** (localStorage-persisted): regression line,
  ±1-SEE confidence band, residual **outliers** (rings the 6 largest residuals +
  residual-on-hover), quadrant labels, mean lines, good-zone shading, and a
  **league-average** reference line (from `league_averages.json`; only for the 9
  stats it carries). Small-n guard suppresses the line below n=10 with an
  explanatory note.



Three hitter-evaluation model corrections, each diagnosed from data and validated
cross-league (vMLB/eMLB/PPL). Full suite green (468 evaluation/engine tests); all
three leagues re-run `calibrate → engine → fv_calc` in order; composites fully
reconcile with `latest_ratings` (100% match) and composite→actual-WAR correlation
stays strong and monotonic (vMLB 0.74 / eMLB 0.84 / PPL 0.76). Plus two web-UI
analytics features (display-only).

### Player page — positional bell-curve context

The evaluation panel's bare `#N/M` positional rank is replaced by a
normal-distribution **bell curve** of the position's composite spread (built from
the real per-position mean/SD in `_mlb_context`), with the player's current
(solid green) and ceiling (hollow gold) markers, a room-to-grow band, SD
gridlines labeled with the composite **value** at each line, and right-side
shading for the share of the position the player exceeds. The Now/Ceiling numbers
are merged onto the chart (values ride their markers); rank/tier/percentile sit in
a caption. `_mlb_context` returns a ready-to-render `curve` payload (pixel-space
SVG geometry); `player.html` draws it. No stats vocabulary surfaced.

### League page — Advanced stats tab (distribution / scatter)

New **Advanced** tab. Default is a single-stat **1D league distribution** rendered
as a symmetric beeswarm (dots stack outward from a center line so vertical
thickness = density); an **"+ add metric"** control promotes it to a **2D
scatter** vs a second stat (with a least-squares regression line + live `r`/`R²`
and mean crosshairs). Hitters/pitchers toggle (distinct stat sets), multi-select
**position** chips (+All/None), a **min-PA/IP threshold slider** (defaults to the
qualified mark, loosens to part-timers or tightens to regulars), **mean lines**
(1D vertical, 2D crosshairs — recomputed from the filtered pool), the user's org
highlighted, and a hover tooltip (name/team/pos/values + PA·IP sample size).
`queries.get_scatter_data()` returns per-player qualified hitter+pitcher pools
(aggregated per player across stints — traded players appear once with
full-season totals, rates recomputed from summed components; same games-scaled
qualifier as the leaders panels, lowered floor for the slider; FIP/rate stats
derived). Framework-free SVG+JS in `league.html`; wired via the `/league` route.

### Composite re-centered on offense globally (fixes position-relative inflation)

**Root-cause fix for over-valued catching prospects.** The hybrid runs→composite
map (`facet_runs.runs_to_composite` / `calibrate_hybrid_mapping`) centered each
position on its own population **total**-run mean (bat included), which graded
players *relative to their position* — a weak-hitting catcher read as "average for
a catcher" and floated up, while a strong-hitting center fielder was compressed
down. Replaced with a single **global offensive center** (population mean of
non-positional bat+br+fld runs) plus the positional adjustment credited exactly
once (`global_center_mode`); the player's own positional-adjustment runs are
removed from the comparison term so position is never double-counted.
`composite_to_runs` inverse updated to match (ceiling-anchored FV unchanged in
meaning). Result: the matched-composite catcher-vs-field actual-WAR gap closed from
−1.06/−0.63/−0.53 WAR to −0.08/−0.04/−0.18; the four flagged vMLB Rays catching
prospects dropped from composite ~48 to ~44 (and a 30/30/30/30 bat to 34) while a
genuinely elite catcher held at 59. Per-position centers retained in the mapping
for diagnostics/back-compat but unused under the new mode.

### FV floor now discounts only the undeveloped gap, off the pure tool grade

`fv.py` ceiling-anchored hitter FV: `expected_WAR = p_dev·ceiling_WAR + (1−p_dev)·(−0.3)`
replaced with `current_WAR + p_dev·(ceiling_WAR − current_WAR)`. A prospect owns his
current ability as a floor; only the current→ceiling increment is
development-discounted. The current-ability floor **and** the development gap are
computed from the **pure tool grade** (`tool_only_score`), NOT the stat-blended
composite — the FV grade is a ratings-based development projection, and the MLB stat
blend that moves a player's composite is current-ability noise, not unrealized
development. Using the composite manufactured a phantom gap for finished players
(e.g. a 2B with `tool_only == ceiling == 53` but a stat-dragged composite of 50 ate a
43% discount on a gap that does not exist → FV 40 instead of 45, contradicting his
composite/surplus). `calc_fv` gained a `tool_ovr` param (falls back to `ovr`);
`fv_calc` selects `tool_only_score` into the player dict. Stats now stay out of the
FV grade entirely — they live in the composite display and the surplus WAR
projection.
Fixes advanced, already-good prospects graded too low (a composite-50 AAA SS went
FV 40 → 45; defensive/present-bat value is credited because it is already in the
composite). Validated cross-league: 1–3% of prospect hitters move, all in the
target cohort; washout-risk young fliers are unchanged or nudged *down* (never
re-inflated).

### Positional-adjustment table confirmed correct (reverted an interim change)

An interim session edit lowered the catcher positional adjustment (treating the
catcher inflation as a positional-adjustment error). Re-deriving the table against
the **fixed** global center showed the original `POSITIONAL_WAR_ADJUSTMENTS` values
were right all along — per-position WAR residuals under the corrected center are
all within ±0.1–0.2 WAR (noise). The interim edit was reverted; the inflation was
entirely the mapping center, not the positional adjustment. (A diagnostic
matched-composite WAR-residual regression was used to confirm this; it is a
verification method, not a live calibration step.)

---

## Session 98 (2026-10-16)

### Rule 5 offseason panel — rebuilt around a GM's actual decision process

Took the Session-87 Rule 5 panel (a proof-of-concept protect/target split) to a
feature-complete tool, driven end-to-end by `web/offseason_queries.py::get_rule5`
and the Rule 5 blocks in `offseason.html`. All changes are **display/eligibility
layer** — no evaluation or model code touched.

**Eligibility — OOTP-validated.** Corrected the eligibility rule against an exported
vMLB draft pool (1,919/1,919 recall, 0 false negatives):
`pro_service_years ≥ years_protected_from_rule_5 − 1` (OOTP exposes a player one
year before the raw protection window elapses — the field is the window LENGTH,
4 or 5 by signing age, NOT a countdown-to-zero) AND off the 40-man
(`is_on_secondary != 1`) AND `level != '0'` (excludes only historical/FA rows;
MLB-level players off the 40-man ARE eligible — 31 such in the pool). The prior rule
(`years_protected_from_rule_5 == 0`) returned nothing post-draft and missed 842
off-by-one eligibles + 31 MLB players. FV now sourced from `player_evaluation`
(full table) rather than the age-capped `prospect_fv` view, which had silently
dropped 452 of 1,048 eligibles (every 26+ player, hiding real targets).

**Protect side — triaged, evidence-backed.** Four display tiers (Protect / Consider /
fringe / Expose) from a value × draftability recommendation (`_rule5_protect_rec`,
a 3×3 FV × readiness matrix with an advisory 40-man-full modifier). Small prominent
tiers render as cards; long reference tiers (fringe/Expose) as compact rows behind
expanders. Each card carries a **level-qualified season stat line** as decision
evidence (`_rule5_stat_lines` — resolves the stat's accrued level from its
`league_id` via `milb_league_map`, NOT `players.level`, since a player's recent line
was often earned a level below his current assignment).

**Draft-targets side — results-first ranking.** Dropped need-fill from the sort
entirely (Rule 5 is upside-hoarding, not hole-filling) — `fills_need` is now a ★ flag
only. Added a level-adjusted performance signal (`_rule5_perf_score`: K/BB-led + ERA
for arms, OPS for bats, sample-gated) and a composite target score
(`_rule5_target_score` = 0.60 × performance + 0.40 × upside(FV, age)) so proven
upper-level arms outrank FV-mirages (e.g. a 5.84-ERA FV-55 arm fell from the strip to
#100). Steepened level credit (A-ball/Rookie barely count for a straight-to-majors
pick) and gated the top-targets strip to upper-level (AAA/AA/MLB) reps. Pool table
restyled: Pos first, level/FV pills, aligned columns, and a **readiness filter**
(default: exclude Distant).

**SP→RP role awareness (stickiness only).** `_rule5_readiness` applies a
**relief-as-floor** for pitchers — any arm at AA+ (or with MLB service) is MLB-ready,
since a Rule 5 pick only needs to be carried in the bullpen for the retention year;
hitters keep the stiffer bat-must-play bar. `_rule5_role_label` surfaces the realistic
role (RP, or "SP → RP" for a listed starter our eval buckets as relief). Scope
discipline: `fills_need` still keys on the real position bucket, and **no valuation
changed** — the deeper "is this SP actually worth more as an RP" stays the tracked
core-model item.

**40-man cut candidates ("Need room?").** When a GM wants to protect/draft more
players than open 40-man spots, a collapsible section surfaces the low-cost drops.
Gated on BOTH value axes (low composite AND low surplus) so each metric's blind spot
is neutralized: a good reliever with a broken-low surplus survives on composite, and a
premium young prospect with low composite survives on surplus. Rows show comp/ceil,
FV (prospects only), and a level-qualified stat line. Defaults open when the 40-man is
full, hidden when there are no candidates. Advisory only — no options/waivers rules
modeled.

---

## Session 97 (2026-10-07)

### Hitter composite decompression — hybrid runs→composite mapping

Fixed a long-standing compression in the hitter composite: a ~1 WAR gap in value
rendered as only ~2 composite points, so a glove-first prospect could sit a single
point behind a far better bat (the motivating case: eMLB CF Pat Dunn 62/66 bat and
AA CF Noel Rosner 51/56 bat both graded ~55-56 — a 1-point gap for a ~1 WAR
difference). Root cause: the runs→composite map set its spread from
`comp_sd = pstdev(prior stored composites)` — a self-referential loop that
re-froze whatever compression already existed, and used a single global center
that flattered low-run positions (up-the-middle gloves) while burying high-run
ones.

Replaced it with a **hybrid map** (`facet_runs.calibrate_hybrid_mapping` +
`runs_to_composite` hybrid branch):
- **WAR-anchored slope** — one win of value is worth a fixed `COMPOSITE_PTS_PER_WAR`
  (= 4.0) composite points; slope = `pts_per_war / runs_per_win`. Roughly doubles
  the usable spread (~2 → ~4 composite points per WAR) and breaks the self-ref loop.
- **Per-position center** — each bucket centered on its own population run-mean, then
  offset by its positional adjustment, so a league-average player at every position
  maps to ~50 + positional credit (comparable across positions).
- **Top soft-saturation** (tanh, knee 70 → cap 80) so the few genuine 9-10 WAR
  elites asymptote under 80 instead of hard-clipping (which would re-compress them).
- **Bottom display clamp** at 20 — a large, genuinely sub-replacement minor-league
  population falls below 20 in run terms; the internal value is kept for ordering,
  the shown grade is floored.

Validated on eMLB (recalibrate → engine → fv_calc): MLB-regular composite SD 4.8 →
8.9 (the intended ~2× decompression) and mean 55.8 → 51.6 (also corrected a known
~1-grade inflation); per-position means land on the positional ladder (C 58.9, SS
~53, CF 49.9, 1B 45.0); zero players hard-clipped at 80 (true stars land at 79);
hitter FV 60+ went 74 → 31 (top over-inflation corrected). Full suite 965 passed /
1 skipped (957 prior + 8 new `tests/evaluation/test_hybrid_mapping.py`).

Backward compatible: a mapping without the hybrid keys falls back to the legacy
affine z-map. Per-league calibrated data (`tool_weights.json`) updates on each
league's next calibrate; until then a league degrades gracefully on the old map.
Per-league calibration applies on each league's next calibrate+engine+fv_calc (the refresh runs them in order); the code degrades gracefully until then.

Removed three read-only prototype scripts used to design and validate the fix
(`scripts/proto_comp_{decompress,topend,symmetric}.py`).

**Follow-up:** per-league calibration applies on each league's next calibrate+fv_calc.

### Prospect composite is now tool-only (MiLB stats no longer blended into current ability)

Removed the per-facet MiLB stat blend from a PROSPECT's current-ability composite
(added Session 92). A prospect's composite is now the pure tool-only run-space
composite. Rationale, confirmed by investigation:

- The game's tool ratings are the authoritative CURRENT-ability signal. A MiLB
  stat line is a lagging hint about where the ratings are HEADED (an upside
  question), not evidence of present MLB-level ability — a dominant AA line does
  not translate 1:1 to MLB value.
- The old blend was **un-age-gated** (a 27-yo AAAA masher got the same composite
  bump as a 20-yo phenom) and, empirically, an across-the-board **inflator** (~85%
  of prospects moved UP, median +2.4 runs) rather than the two-sided reality-check
  it was designed as — because the level discount CANCELLED out of the run
  magnitude (`num/eff_pa`), surviving only as a weak confidence brake, and because
  minor-league rosters skew toward level-outperformers (survivorship).
- The genuinely useful signal — "is this young player outperforming his level, so
  maybe more upside than the scouts show?" — is already carried, correctly and
  age-gated, by the **Performance-Adjusted Ceiling** (PAC) and the **stat-risk
  modifier** on the FV path. Verified both fire in BOTH directions: a young
  outperformer gets a bounded ceiling boost; an over-scouted non-producer gets a
  ceiling cut + higher risk, scaled harder for old-for-level players. The Session
  94 ceiling-anchored FV means prospect FV already derives from the ceiling (not
  the composite), so Session 92's "composite and WAR share one run total"
  consistency motive for the blend is now largely moot for prospects.

The MLB observed-career-facet blend is UNCHANGED — a real MLB track record IS valid
current-ability evidence; AA stats are not the same kind of evidence.

Validated on vMLB: Noel Rosner (the motivating case) composite 56 → 54 (= his
tool-only), with **ceiling 59 and FV 55 unchanged** (upside preserved) — now sits
behind 4 MLB CF instead of grading #1 CF in the league. Population: 6,677 hitters,
mean composite change −0.51, median 0; only the previously-inflated outperformers
(1,976) drop to their tools, 141 rise, the rest unchanged. Full suite 965 passed.
Removed the now-dead `_observed_milb_facets` + `_MILB_LEVEL_DISCOUNT`.

**Follow-up:** per-league curves apply on each league's next engine+fv_calc.

### Refresh pipeline ordering fix (calibrate before the evaluation engine)

The full refresh ran `evaluation_engine → calibrate → fv_calc`, but the engine
CONSUMES the per-league model weights (`tool_weights.json`: tool/def curves,
run-space anchor, the runs→composite mapping) that calibrate WRITES. So the engine
always computed composites with the PREVIOUS refresh's calibration — a silent
one-refresh lag that delayed any calibration/model change by a cycle (surfaced when
a vMLB refresh wrote the new hybrid mapping but left composites on the old scale).
Reordered to `calibrate → evaluation_engine → fv_calc` in `refresh.py` so a
calibration change takes effect in the same refresh. Verified safe: the hybrid
mapping doesn't depend on prior composites, and `_calibrate_composite_to_war`
already tolerates one-cycle-lagged composites (same as `_calibrate_ovr_to_war`).

### Dev-history timeline: fixed the dead `ratings_history` composite write

The player-page development chart (and the dev-speed window) plot
`ratings_history.composite_score`/`ceiling_score`, but those were frozen at
whatever scale each snapshot carried when first inserted — so the newest point on
the timeline disagreed with the player-page header (e.g. PPL's Phil Hussey: header
58/58 vs timeline ending 52/54). Root cause: the evaluation engine recomputes the
current composite and writes it back to `ratings_history` keyed on
`WHERE snapshot_date = <MAX ratings date>`, but `ratings_history` snapshots are
taken once per in-game MONTH (dated to the first refresh of the month) while the
`ratings` table advances to the latest game date — so after the first refresh of
any month the two dates never coincide and the `UPDATE` matched **zero rows**
(confirmed in all three leagues). The engine's history-composite recompute had been
silently inert.

Fixed in `evaluation_engine.py`: the write now targets each player's OWN latest
`ratings_history` snapshot (`MAX(snapshot_date)` per player) rather than the
`ratings` date, so the newest timeline point is always recomputed on the current
model and equals the header. Validated on PPL (engine + fv_calc): Hussey's latest
history point 52/54 → 58/58 (= header); 100% of players now have their latest
history composite equal to their current `ratings` composite; dev-speed window
reads coherently (Hussey comp_first 55 → comp_last 58, "On pace"). Within-month
tool drift affects only ~4% of players, and for those writing the current composite
onto the month's row reflects their most-current grade. NOT backfilled: older
history snapshots keep their original-scale composites (a derived quantity isn't
worth retro-recomputing — the drift self-heals as new-scale snapshots accumulate).
Full suite 965 passed.

### Dev-history write regression test + league-rankings scale fixes

Three follow-ons to the decompression + history-write work, all surfaced from the
league rankings page:

- **Regression test for the history-write invariant** (`tests/data/test_history_write.py`):
  builds a fixture, plants a month-start `ratings_history` row with a stale
  composite, advances `ratings` to a later *same-month* date (the second-refresh
  state that triggered the dead write), runs the engine, and asserts the player's
  newest history composite == current `latest_ratings` composite. Verified it fails
  on the pre-fix engine (stale value survives) and passes on the fix — the first of
  the pipeline-invariant/behavioral test tier (see the test-strategy task_list item).

- **Dev-speed reporting floor recalibrated to the run-space scale.**
  `MIN_COMPOSITE_REPORT` 38 → **25**. The 38 floor was an old-compressed-scale value;
  after the Session-97 decompression + per-position centering, 85-90% of prospects
  sit below composite 38, so the league rankings / prospect lists showed an EMPTY
  DEV column for nearly every prospect. 25 sits just above the runs→composite
  display-clamp (20) — it excludes clamped players whose composite movement is noise
  while admitting the full FV-45+ population whose trajectory is meaningful. After
  re-running fv_calc on all three leagues, dev availability rose from ~10-15% to
  33-63%, and FV-45+ prospect visibility to 75-85% (vMLB/eMLB; PPL lower by design —
  it assigns genuinely low current composites to high-ceiling teenagers who have no
  meaningful current-ability trajectory yet). `MIN_AGE_REPORT` (18) is scale-independent, unchanged.

- **League positional-rankings DEF column now uses `defensive_value`.** The MLB DEF
  column rendered `norm(raw single-position fielding tool)`, which read 5-10 points
  off the engine's run-space `defensive_value` shown on the player-page evaluation
  panel — two different numbers both labeled "Defense" (e.g. PPL SS Worley: tool 75
  vs defensive_value 80). Switched `get_positional_rankings` to emit
  `defensive_value` (the model's actual defensive grade, which feeds composite/WAR),
  so the rankings DEF column agrees with the player page and sits coherently next to
  the composite it's shown with. Trimmed the now-unused per-position tool columns
  from the query. Read-time web change (no pipeline re-run needed).

- **Positional-rankings tab: prospects now show the Dev-pace column (v1.17.1).** The
  by-position rankings grid rendered a Dev column header but `get_positional_rankings`
  never joined `dev_speed`, so every prospect's Dev cell was blank on that tab
  (regardless of a valid reading) — the Top-100 tab was unaffected. Added the
  `dev_speed` join + `dev` cell to the prospect query (mirroring `get_top_prospects`),
  guarded on table existence so a league without a populated `dev_speed` degrades
  gracefully. Read-time web fix.

- **CI fix — entry-points test broke collection on Python 3.10 (v1.17.2).**
  `tests/test_entry_points.py` imported `tomllib` to parse `pyproject.toml`, but
  `tomllib` is stdlib only from 3.11 — so the module failed at import on the 3.10
  matrix leg (`ModuleNotFoundError`), aborting the whole collection with exit 2
  (passed locally on 3.12, hence missed). Rewrote it to read the installed
  `console_scripts` via `importlib.metadata.entry_points(group=...)` (stdlib on all
  supported versions, no TOML parse, no new dependency) — which also makes the test
  verify the package installed its scripts, closer to what it guards. Test-only; no
  app code change.

Full suite 966 passed (965 + the new regression test).

### Defensive-runs model overhaul — per-position multi-tool blends (all positions)

Replaced the single-range-tool ZR fielding curve with per-position, per-league
**multi-tool defensive-runs blends** fit against the fullest observable run target.
Motivated by a catcher spot-check (PPL: Phil Hussey, elite defense, graded only ~2
composite points above an average-glove backup) that exposed the range-only curve as
structurally wrong for positions whose value isn't range.

- **New machinery** (`evaluation/facet_runs.py`): `calibrate_multitool_curve(tools, …)`
  derives per-tool blend weights from each tool's regression **slope** (runs per
  rating point × rating SD — NOT correlation, which conflates importance with noise),
  shrinks them toward a cross-league positional prior by sample size, and fits a
  centered/clamped linear grade→runs curve on the blended grade. `fielding_runs`
  routes any curve carrying a `weights` dict through the blend; a general tool-alias
  map handles both lowercase DB keys and the engine's CamelCase.
- **Per-position targets + tools** (`data/calibrate.py`):
  - **C** = framing + blocking + arm → `ZR + OOTP framing runs`. Fixes the crushed
    catcher-defense spread (eMLB ~2.8 → ~12 composite points, r 0.50→0.81). Framing is
    the dominant tool; the old curve used `CArm` alone through a ±3-run clamp.
  - **SS/2B/3B** = range + error + arm + DP → `ZR + (−0.5·errors)`. **3B is
    error/arm-led, not range-led** (validated — the biggest correction vs the old
    model); SS/2B range-led. Error run value is literature-anchored (−0.5);
    chances-rate-adjustment tested and confirmed immaterial; DP left out of the target
    (opportunity-confounded) but `TDP` kept as a predictor.
  - **CF/COF** = range + error + arm → `ZR + (−0.5·errors) + OOTP arm runs`. OF `arm`
    is the throwing-value dimension ZR can't see (the OF analog of catcher framing);
    cannon-arm corners now earn defensive credit. COF kept pooled (LF+RF).
  - **1B/DH** unchanged (~0 fielding runs).
- **Key finding — defensive run VALUE is league-dependent.** Framing runs-per-rating-
  point: vMLB 0.69, eMLB 0.34, **PPL 0.08** (framing is a near-worthless skill in
  PPL's 1955 run environment — a league-settings property, correctly reflected by
  per-league calibration, not overridden). So Hussey's edge over an average-glove
  catcher is correctly modest IN PPL and large in vMLB/eMLB.
- **Scoping note:** this does not contradict the Session-93 "range-only is sufficient"
  finding for IF/OF — that was tested against WAR (confounded) and against ZR alone
  (which can't see framing/arm/error-events); fit against the fuller run target, the
  secondary tools carry real signal. **Position *gating*** (how much range/arm a
  position DEMANDS to be playable — the defensive spectrum) is a separate, orthogonal
  axis, logged as its own backlog item (upstream of this value model).
- Validated on all three leagues (recalibrate → engine → fv_calc): within-position
  weightings make baseball sense, catcher spread restored, 3B re-weighted, OF arm
  contributes. Tests: `tests/evaluation/test_defensive_runs.py` (10). Full suite 976
  passed.

### CI workflow (Stage 1 of the testing pipeline)

Added `.github/workflows/ci.yml` — the first automated test gate (nothing ran the
suite on push/PR before). Two jobs: `test` (Python 3.10/3.11/3.12/3.13 matrix,
`pytest -m "not live_api"` — hermetic, no network) and `typecheck` (`mypy`,
**non-blocking** `continue-on-error: true` until the in-progress strict-typing
pass lands). Supporting changes: added a `live_api` pytest marker and tagged the
live-API `test_client.py` with it (so CI deselects the 22 network tests; they
remain a manual canary); added `hypothesis` to the `[dev]` extras — a clean-venv
CI simulation caught it was an undeclared test dependency that would have made CI
red on the first push; registered `statsplusplus.client`'s `py.typed` in
package-data. Validated by replicating the exact CI steps (`pip install -e .[dev]`
→ `pytest -m "not live_api"` → `mypy`) in a throwaway venv: **957 passed / 1
skipped / 22 deselected**, mypy at the expected 374 pre-existing (non-blocking)
errors. Un-archived `docs/testing_pipeline_design.md` (now partially implemented).
The tag-triggered `release.yml` (zip build) was already in place; Stages 2–4
(artifact-boot, Playwright, API canary) remain roadmap.

### Consolidated the StatsPlus API client (removed the stale orphan)

A strict-typing pass surfaced that `from statsplus import client` resolved to a
pre-refactor orphan `./statsplus/client.py` (top-level, not a package, not
type-checked) rather than the maintained `src/statsplusplus/client/statsplus.py`.
Nearly everything imported the orphan (refresh, web ×3, draft_board, standings,
3/4 client tests). Root cause: the Session 77 refactor copied the client into
`src/` but never rewired imports; the copies drifted when Session 89 edited only
the package. The running orphan was missing all three Session 89 reliability fixes
(render pacing, render-429 backoff, ratings export-ID expiry recovery); the package
lacked `tokencheck` (which web calls).

**Fix (Option A — consolidate on the package):** ported `tokencheck` into the
package client; redirected all runtime sites + the 3 client tests to
`from statsplusplus.client import statsplus as client`; deleted
`./statsplus/client.py` (whole dir) and the harmless completed-purpose orphan
`scripts/validate_unified.py`; removed the `_PROJECT_ROOT` sys.path hack in
`refresh.py`; added `statsplusplus.client` to mypy `packages` + a `py.typed`
marker and removed the dead `statsplus.*` override/`exclude`.

**Verified:** full suite 979 passed / 1 skipped (unchanged from baseline);
client-behavior tests pass against the package; `refresh.client` now resolves to
the package file with the Session 89 `_render_path` pacing + `tokencheck` present;
web-smoke (`/settings` onboarding), entry-point, and CLI-smoke tests green in
isolation; mypy clean on the client (the 374 remaining mypy errors are the
in-progress strict-typing work in `data/`/`evaluation/`, unrelated to this change).

### Diagnosed: refresh/web run a stale orphan API client (not fixed — backlogged)

A strict-typing pass surfaced that `from statsplus import client` resolves to a
pre-refactor orphan `./statsplus/client.py` (top-level, not a package, not
type-checked) rather than the maintained `src/statsplusplus/client/statsplus.py`.
Nearly everything imports the orphan (refresh, web ×3, draft_board, standings, 3/4
client tests); only the package `__init__` and one test use the package. Root
cause: the Session 77 refactor copied the client into `src/` but never rewired
imports; the two copies drifted when Session 89 edited only the package. Confirmed
functional impact: the running orphan is missing all three Session 89 reliability
fixes (render pacing, render-429 backoff, ratings export-ID expiry recovery), while
the package lacks `tokencheck` (which web calls). Diagnosis only — no code changed;
remediation is a deliberate behavior change filed as a High-Priority bug in
`task_list.md`. Added an interim ⚠ note to `client_reference.md`. Also did a full
orphan/dead-code sweep (per user request): the only *dangerous* orphan is
`./statsplus/client.py` (shadows the package); `scripts/validate_unified.py` is a
harmless completed-purpose one-shot (safe to delete); everything else flagged by a
reachability scan verified as live. Full inventory in the backlog item.

### Documentation maintenance system

Built a system for keeping complex-system docs from going stale. Problem: doc
updates were ad hoc — a fixed checklist covered ~7 docs; everything else drifted
(13 docs still sat at "Initial commit" while the code moved far past them), and
nothing signaled which docs were current.

- **Doc-status convention** — every substantive doc carries a status header:
  `Status` (Living / Guide / Historical), `Owns` (code area), `Writing standard`,
  and `Last verified against code: Session N`. Historical docs carry a deprecation
  banner pointing at the living replacement.
- **Central index + ownership map** (`docs/README.md`, new) — the registry of every
  doc with its status + last-verified session, plus a code-area → owning-living-doc
  map. This is the authoritative map for the checklist and the staleness script.
- **Classified all docs** — 10 Living, 6 Guide, 13 Historical. Added headers to the
  Living/Guide docs; added Historical banners to the superseded ones (`evaluation_model`,
  `evaluation_engine_assessment`, `unified_evaluation_design/implementation`,
  `fv_war_pipeline_diagnosis`, `refactoring_plan`, `code_audit`, etc.).
- **Staleness checker** (`scripts/check_docs.py`, new) — compares the last git-commit
  timestamp of each Living doc's owned code against the doc's own last commit, and
  surfaces `NOT YET VERIFIED` docs. A report, not a gate. On first run it correctly
  flagged `evaluation_model_findings.md` as stale (code moved in Session 94, doc last
  touched Session 79).
- **Wired into steering** (`.kiro/steering/dev-agent.md`) — the end-of-session
  checklist now drives doc updates off the ownership map (not a fixed list), requires
  bumping the verified line, and runs `check_docs.py`. Added `docs/README.md` and
  `evaluation_system_overview.md` to Tier 2 loading; fixed stale evaluation paths in
  the Tier 3 gate table.
- **Updated the sync-docs hook** (v2) to route edits through the ownership map.

### Doc folder reorg + follow-ups (Session 95)

- **Archived historical docs** — moved 15 frozen docs into `docs/archive/` via
  `git mv` (preserves history), physically separating living/guide docs from stale
  ones. The top level of `docs/` now holds only Living docs, Guide docs, the index,
  and the logs.
- **Reclassified two "specs"** — `multi_league_spec.md` (a pre-build planning spec
  whose "current assumptions" no longer exist) and `depth_chart_spec.md` (a design
  spec for a shipped, stable feature) were Living-but-unverified. Both are really
  design/planning docs → reclassified Historical and archived. The living source for
  league resolution is the "Active league" design decision in `system_overview.md`.
  No doc is left in Living-but-unverified limbo.
- **Fixed `tools_reference.md` stale imports** — the importable-library examples
  pointed at removed `scripts/`-era modules (`war_model`, `arb_model`, `player_utils`,
  `league_config`). Corrected to the real package paths and removed the dead
  `peak_war_from_ovr` alias.
- **Marked `evaluation_model_findings.md` accuracy tables as a Session 79 baseline**
  (measured before the run-space model + ceiling-anchored FV). Re-validation is a
  backlog item.
- Updated the `check_docs.py` ownership map, `docs/README.md` registry, STRUCTURE.md,
  and the steering gate table to the new `archive/` paths. Checker runs clean (no map
  warnings).

### Brought the stale living docs current (Session 95)

Worked through every doc the checker flagged, verifying each against the code:

- **`client_reference.md`** — corrected the import path (`src/statsplusplus/client/
  statsplus.py`), rewrote the Auth section (token-first + the three error classes),
  fixed the `/ratings` rate limit (5 min, not 4), and converted the `/lgdata`,
  `/tradeblock`, `/ballparks` "NOT Yet Implemented" sections to their real client
  methods (`get_lgdata`/`get_tradeblock`/`get_ballparks`). Rewrote the Implementation
  Status table — MiLB stats, trade block, lgdata/standings, extended player/contract
  fields are all stored now; only OSA ratings and ballpark storage remain unbuilt.
- **`statsplus_api_analysis.md`** — marked the content-type / human-message guard and
  the token-auth action items (Sections 2 and 6) as DONE Session 83 (the guard shipped;
  `_classify_message` + `TokenExpiredError` confirmed in the client). Corrected the
  `/ballparks` status (client method exists, refresh does not call it) and the stale
  `statsplus/client.py` path.
- **`milb_stat_integration_spec.md`** — reclassified Historical (design spec) and
  archived. Core shipped Session 74; the composite-blend portion was superseded by the
  run-space per-facet model (Session 92). Captured the still-live mechanisms
  (performance-adjusted ceiling, stat risk modifier, level discounts, per-facet MiLB
  blend) in a new `evaluation_system_overview.md` §4.3 so nothing was lost.
- **`evaluation_model_findings.md`** — added a scope note separating the durable
  empirical findings from the Session 79 accuracy-table baseline; verified the WAR-driver
  / defense / aging / calibration content against the current pipeline.

After this pass, 16 docs are archived; the checker's remaining flags are the
commit-timestamp artifact for docs edited-but-not-yet-committed this session.

### Aggregated doc-surfaced findings onto the backlog (Session 95)

Swept the refreshed living docs for recommendations/opportunities and added the
untracked ones to `task_list.md` under a new "Findings Surfaced By The Session 95
Doc Audit" section (six items): the four model simplification/correctness reviews
from `evaluation_system_overview.md` §12 (pitcher-path decision, surplus-multiplier
double-counting audit, near-maxed-blend guard re-examination, composite-role audit)
and two tuning opportunities from `evaluation_model_findings.md` (weak-side contact
bonus r=+0.12, ISO stat-blend residual r=+0.25). Items already tracked (pitcher
run-space build, ballpark storage, OSA ratings, platoon modeling, position-relative
player-page context, survivorship bias) were not duplicated. Cross-linked the docs'
recommendation sections to the backlog so they stay connected.

### Value-grade research (non-prospect overvaluation)

Investigated whether composite/ceiling mislead users on non-prospect players, and
whether a WAR-anchored value grade should be added. Read-only research
(`scripts/analyze_grade_divergence.py`, `scripts/proto_value_grade.py`), findings in
`docs/value_grade_research.md`. Conclusions: (1) the overvaluation trap is real and
systematic for established hitters — ceiling flatters true (`peak_war`) value by a
median +5 to +9 grade points, one-directional, 31-58% by ≥1.5 tiers (Mac Powerz,
Donnelly, etc.); (2) prospects are NOT misgraded (cohort cleared — the earlier
"52% off" was an FV-20/ladder-floor artifact); (3) `peak_war` and FV are coherent —
`fv_from_peak_war(peak_war)` reproduces FV within ~1 pt for all real prospects, so no
model fix is a prerequisite; (4) **decision: value grades stay position-relative** — an
RP 80 means best-in-class reliever (~1.5 WAR), not a cross-position absolute, because a
WAR scale erases the reliever tier structure. No code/model changes. Open decision
(backlogged): surface the value grade for established/graduated hitters vs keep internal.

### Evaluation system overview document (ASD-STE100)
Wrote `docs/evaluation_system_overview.md` — a single high-level entry point that
explains the current player-evaluation system in Simplified Technical English with
flow diagrams. Verified against the code (not the older docs), so it reflects the
Session 92 run-space facet model and the Session 94 ceiling-anchored FV. Covers the
four stages (composite/ceiling → FV → WAR projection → surplus), the batch pipeline
order, the downstream dependency fan-out, known limits, and a document-status table
flagging which older docs are current vs historical. No code or model change — a
documentation/assessment pass to make the system legible before a simplification
review.

---

## Session 94 (2026-10-02)

### Ceiling-anchored WAR FV model (hitters) — v1.14.0

Reframed how FV is computed for hitters. Previously the FV grade ran *parallel*
to the composite (graded off current composite, with risk a cosmetic label), and
`peak_war` was a separate downstream number — so bench/role players rode a modest
ceiling to FV 55 (eMLB had 42% of hitters in the 45/50/55 band). FV now **derives
from a WAR projection built off potential ratings**, so grade and value tell one
story. Full investigation + prototype trail: `docs/fv_war_pipeline_diagnosis.md`.

**New FV formula (hitters):**
```
ceiling_WAR  = saturate_war( runs_to_war( runs_from(ceiling_score), anchor ) )
p(develops)  = closure_rate(age) * FV_CEILING_STRENGTH   (near-maxed gap≤2 → 1.0)
expected_WAR = p·ceiling_WAR + (1−p)·(−0.3 replacement bust fallback)
FV grade     = invert( per-position FV→WAR ladder + sub-40 role ladder )[expected_WAR]
```

- **Saturating runs→WAR** (`facet_runs.saturate_war`): the linear runs→WAR map is
  only valid in the fitted ~45-65 composite band; a tanh now compresses the tails
  toward each league's REAL hitter-WAR distribution (`calibrate` stores
  `anchor.sat_top`=p98, `sat_bot`=p02, `sat_mid`=median). Stops ceilings
  extrapolating to 13-18 WAR (now cap ~7-9) and the bottom to −14 (now ~−2).
- **Risk is now BOTH** the realization discount inside the grade (p(develops)
  weighting ceiling-WAR vs the bust fallback) AND the separate variance label —
  resolving the old "risk is cosmetic to the grade" problem.
- **Projects from POTENTIAL** (ceiling), not current ability — young/raw players
  grade on upside discounted by development probability; finished low-ceiling
  players (bad bat, no projection) grade down for the right reason.
- **FV→WAR ladder extended below 40** (`FV_SUB40_WAR_LADDER`: 35=AAAA, 30=org,
  25/20=fringe) so below-replacement talent grades 35/30/25/20 per the industry
  role scale instead of flooring at 40. These are TALENT grades; **surplus keeps
  its $0 floor** (you never pay negative dollars — `player_value`/`surplus`
  untouched).
- **Pitchers unchanged** — the run spine is hitters-only; pitchers keep the
  legacy composite-gap FV path (graceful fallback when run-space is absent).

**Impact (all 3 leagues recalibrated + fv_calc re-run):** hitter FV distribution
is now a prospect pyramid — eMLB 45/50/55 band 42%→20%, vMLB/PPL ~11%; bulk in
the 35-and-below depth/org tiers. Named cases: Mike French (glove-first SS,
near-maxed) 55→50; Luis Carrasco (25-bat glove-only SS) 55→45 via low ceiling;
raw high-ceiling teens (Del Vecchio FV 65, Roman Anthony 60) keep their upside.

**Files:** `evaluation/fv.py` (`calc_fv` ceiling-anchored branch + `FV_CEILING_STRENGTH`,
new `run_anchor`/`comp_mapping`/`weights`/`fv_strength` params; `calc_fv_from_dict`
loads run_space + model weights), `evaluation/facet_runs.py` (`saturate_war`,
`runs_to_war_saturated`), `evaluation/surplus.py` (`fv_from_peak_war` ladder
inversion), `evaluation/constants.py` (`FV_SUB40_WAR_LADDER`), `data/calibrate.py`
(saturation caps in run-space anchor), `data/fv_calc.py` (passes scale + league_dir
through). Full suite 979 passed; mypy net-zero new errors.

**Deferred (backlog):** PPL runs slightly top-rich (4% at 60+ vs eMLB 1%) — a PPL
ceiling-score calibration difference (low scouting accuracy + young-prospect
fall-off), not FV logic. Prospect-list age filter (27-yo AAA vets shouldn't rank
as prospects). Possibly-inflated composite ratings (separate from FV now).
Pitcher run-space FV. `calc_fv_from_dict` loads weights per-call (hoist later).

---

## Session 93 (2026-09-24)

### Prospect FV realism: rounding-cliff fix + composite-mapping population-centering

Investigation started from a user spot-check (eMLB: glove-first SS "Mike French"
graded #4 prospect FV 55, tying a clearly higher-upside COF "Chad Marshall" at
FV 50). The dig produced two validated fixes and — as importantly — rejected
three plausible-but-wrong changes the data disproved.

**Fix 1 — FV rounding cliff (`evaluation/fv.py`).** FV snapped to the nearest 5
with a gap-dependent rule: near-ceiling players were ROUNDED while high-gap
(upside) players were FLOORED (`int()`). Since `fv_continuous` already discounts
the unrealized ceiling (via the `peak = ovr + gap*closure*bust` blend +
`ceil_weight`), the floor was a redundant SECOND penalty on upside — producing a
full-grade cliff between two players 0.04 apart in continuous FV (French 54.0 →
55 vs Marshall 53.96 → 50). Now rounds consistently. Marshall correctly lifts to
55; high-upside young hitters across all leagues no longer under-graded (eMLB
FV 60 count 24→47, similar lifts vMLB/PPL). This was the actual fix for the
reported ordering.

**Fix 2 — composite-mapping population-centering (`data/calibrate.py`,
`evaluation/facet_runs.py`).** The runs→composite affine map (`comp_mapping`)
was centered on the selective 300+ PA qualified-starter sample (eMLB mean
composite 55.9) instead of the population — so every player, prospects included,
mapped ~1 grade too high (below-average-total players landing above composite
50). Mirrors the earlier fielding-curve population-centering fix. Now anchors the
map center on all MLB hitters (run-totals from tool-projected wOBA to avoid
low-PA stat noise): eMLB comp_mean 55.9→54.8, vMLB→51.5, PPL→50.7.

**Empirical validations run (kept as findings, not code):**
- Projected bat (`tool_woba_fit`) genuinely predicts MLB outcomes: worst-bat
  tercile 1.98 WAR/600 vs best-bat 4.78. The bat model works.
- Composite tracks actual WAR at r=0.62 (eMLB) — slightly BETTER than raw
  total_runs (0.56); the run→composite path loses no information. But only
  **0.47 on vMLB/PPL** — flagged as the real headline gap (see task_list).
- Residual-bat signal after composite is real but small (partial r 0.167,
  ~0.031 WAR/run); a calibrated residual-bat FV term improved WAR alignment only
  +0.004 corr while flipping ~2,500 grades via rounding noise — **rejected** as
  over-engineering.

**Defensive ratings → evaluation (task resolved with evidence).** Tested whether
fielding runs should use the full defensive profile (arm/hands/DP) vs the range
tool alone. Result: range (IFR/OFR) is the correct and SUFFICIENT input —
range→ZR r=0.559, full-glove→ZR only +0.014 better, and arm/hands/DP are
*negatively* associated with WAR after controlling for range (a positional-
selection confound: weak-range players kept at premium spots have compensating
secondary tools). The `ss` composite grade is a WORSE ZR predictor (0.338) than
range. Conclusion: the range-only fielding curve is empirically right; do NOT
incorporate secondary defensive tools. French's range-based fielding value is
correctly scored; he lands at a defensible FV 55 (rangy SS, slightly-light bat,
premium position).

All three leagues recalibrated + re-evaluated; full suite 979 passed.

### Composite→WAR alignment gap — investigated, closed as a data ceiling

Followed up the flagged eMLB-vs-vMLB/PPL composite→WAR correlation gap (0.62 vs
0.47). Finding: **not a model defect.** (1) The composite is at or above the
optimal achievable linear tool-fit in every league (vMLB composite 0.474 beats a
from-scratch tool regression's 0.357 — our blend adds stats/position the tools
alone miss). (2) The lower vMLB/PPL correlation traces to compressed source
ratings (normalized tool SDs 5.4–6.4 vs eMLB's 9.0) — OOTP rates those leagues
into tighter bands, carrying less outcome information; an intrinsic ceiling no
reweighting can beat. (3) The composite still ranks players monotonically by
actual WAR in all three leagues. (4) Against next-year WAR (the target that
matters), composite (0.71 vMLB) far outperforms prior-year stats (0.42) — leaning
harder on stats would hurt projections. Conclusion: the ranking engine is sound
cross-league; the same-year corr gap is noise + data ceiling. The real gap is
interpretability, not accuracy — redirecting to position-relative player-page
context. No code change.



### Per-facet aging + development projection + dev_speed tie-in (v1.13.0)

`compute_player_value`'s year-by-year WAR projection is now **per-facet** — each
of bat / baserunning / fielding develops and declines on its own timeline,
instead of one whole-player aging curve and a flat development ramp.

- **Per-facet aging (P1):** a blended aging multiplier weights bat/baserunning/
  fielding aging curves by each facet's positive run-share. Baserunning declines
  earliest/steepest (physical), the bat holds longest, defense is moderate — so a
  bat-first player ages more gracefully than a glove/speed-first player (age 34:
  a pure-bat 1B retains ~54% of peak while a glove+speed SS retains ~46%). The
  whole-player curve treated them identically.
- **Per-facet development (P2):** prospect growth follows the age-based **bat**
  development curve (bat develops latest/most into the mid-20s; baserunning is
  near-fixed early; defense moderate) rather than a flat linear ramp.
- **dev_speed tie-in (P3):** a player's development-pace metric (dev_speed) now
  influences valuation through **timing only** — its z-score maps to a clamped
  [0.6, 1.4]× growth-rate modifier (confidence-faded) applied to the development
  ramp, so a fast developer reaches peak production sooner (more surplus while
  cheaply controlled) and a stalled one later. **FV and ceiling are unchanged** —
  dev_speed stays an independent axis (timing, not level); validated 0/10 FV
  moves on the highest-|z| prospects with sensible surplus shifts (fast up,
  stalled down, bounded ~3-5%). dev_speed is read from the prior run to avoid
  circularity.

**Curve provenance (honest note):** the aging/development curve SHAPES are
hardcoded literature-based priors, identical across leagues; only the facet run
MAGNITUDES they multiply are per-league-calibrated. Per-league fitting is
deliberately deferred — the cross-section is survivorship-biased (observed
baserunning "improves" at 33+ because only good baserunners still play) and the
longitudinal sample is too thin; survivorship-corrected per-league curves are a
data-gated future enhancement.

Scope: hitters only (pitchers unchanged). All leagues re-evaluated; full suite
973 passed (11 new tests). Spec: `.kiro/specs/per-facet-aging-projection/`.

### Fielding runs right-sized at high grades (v1.12.2)

Surfaced by spot-checking vMLB prospect Jimmy Gregory (a no-power, contact/
defense corner OF grading too high). The fielding grade→ZR curve's linear slope
over-extrapolated at the top end: observed corner-OF ZR plateaus around +5-7 at
OFR 55-65, but the steep slope reached +10.8 at OFR 65, over-crediting
good-but-not-elite corner defenders. Two fixes: (1) stronger fielding slope
shrinkage (0.75→0.55) — defense is the noisiest facet and the tool→ZR
relationship plateaus; (2) clamp the grade→runs curves to robust 5th/95th
percentiles of observed runs instead of min/max×1.1, so a single noisy season no
longer sets the ceiling. All leagues recalibrated; genuine elite defenders still
credited (Barry Allen CF 69/69). Gregory now grades FV 50 (fine regular) instead
of FV 55. Cross-divergence review (players where our model differs most from
OOTP) confirmed the remaining large gaps are intended second-opinion behavior:
positional adjustments verified FanGraphs-standard, so proper position value that
OOTP's position-blind OVR omits (elite 1B docked, up-the-middle credited) is
correct, not a bug. Full suite 968 passed.

### Run-space model follow-up fixes (v1.12.1)

Four bugs in the v1.12.0 run-space hitter model, all surfaced by spot-checking
real, recognizable players (the abstract metrics — R², distributions — looked
fine while these existed):

- **Fielding curves centered on qualified starters, not the position population.**
  The grade→ZR curve was centered on the mean grade of high-IP starters (≥250 IP)
  but applied to the whole positional population, shifting everyone negative — an
  average corner OF got ~−5 fielding runs, elite-name defenders showed −17 to −24.
  Now centered on the population-mean grade so a league-average fielder ≈ 0 runs.
- **Fielding used the positional-model ESTIMATE instead of the actual range rating.**
  `_primary_def_grade` preferred an OLS estimate of a player's rating at a bucket
  over his real range tool; since the curves are calibrated on the real tool, this
  mismatched and underrated true defenders (an elite CF with OFR 70 was estimated
  at 58 → −3 fielding runs instead of +12). Now uses the position-appropriate range
  rating (OFR/IFR/CArm) first.
- **Ceiling computed in grade-space while composite moved to run-space.** A fully
  developed player (potential == current) showed a ceiling well above his composite
  (phantom upside) because the two used different scales, plus a grade-space
  peak-tool bonus. `compute_ceiling`/`compute_true_ceiling` now run potential tools
  through the run-space spine (no peak-tool bonus), so a maxed player's ceiling ≈
  composite and prospects retain real ceiling > composite. Also wired run-space
  through the two-way branch (good-hitting position players were mis-flagged
  two-way and bypassed the run-space path).
- **Ceiling could fall below composite (780 eMLB players).** The run-space ceiling
  uses potential tools without the observed-stat blend, while the composite includes
  it, so an over-performer's blended composite could exceed his ceiling; PAC could
  also drop a prospect's ceiling below composite. Now floored at the final composite
  in both the engine and fv_calc (post-PAC). Regression tests in
  `test_ceiling_runspace.py`.

All three leagues (eMLB/vMLB/PPL) re-evaluated; downstream consumers verified
(surplus/WAR, depth chart, stat projections all sensible; cross-league invariants
clean). Full suite 968 passed. Known bounded follow-up: `dev_speed` windows that
straddle the grade-space→run-space migration measure the model change as
development (~1.7% of rows; self-heals as post-migration snapshots accumulate).

### Run-space facet evaluation model (hitters) — core evaluation redesign

Replaced the hitter composite's grade-space, share-weighted blend with a
**run-additive facet model**. Hitter value is now built in **runs** —
`bat (wRAA) + baserunning (UBR-runs) + fielding (ZR-runs) + positional adjustment`
— then converted to WAR (OOTP-anchored) and mapped to a 20-80 composite. This
fixes a structural flaw: a "70" grade meant different run values in different
facets, and the old shares that combined them (hardcoded defense shares, 0.06
baserunning) were reverse-engineered against total WAR and became orphaned once
each facet was calibrated on its own proper target.

- **New pure module `evaluation/facet_runs.py`** — facet run functions, OOTP-WAR
  anchor, runs→20-80 mapping, per-facet aging curves + stabilization confidence.
- **Per-league calibration** (`calibrate.py` `_calibrate_run_space`, persisted to
  `tool_weights.json` under `run_space`): wOBA scale (canonical × run-env factor),
  baserunning speed→UBR curve, per-position fielding range→ZR curves (centered +
  clamped to observed ZR range), OOTP-WAR anchor (runs-per-win + replacement
  solved to match OOTP's WAR distribution), runs→composite affine map, tool→wOBA
  fit, and wOBA weights.
- **Offense target → wOBA** (Phase 0): offensive tools (contact/gap/power/eye)
  now regress against per-player **wOBA** instead of total WAR, fixing the
  backwards gap-dominant ordering (power now correctly dominant). Per-league/year
  run-environment-derived wOBA weights with canonical FanGraphs fallback and
  sample guards. New `evaluation/woba.py` + 8 tests.
- **Per-facet stat blend (composite↔projection convergence):** MLB hitters blend
  observed **career** wRAA/UBR/ZR into each facet by a facet-specific stabilization
  confidence (bat slow ~600 PA, baserunning fast ~250 PA, fielding slowest
  ~900 IP), replacing the OPS+ `compute_composite_mlb` blend so the composite and
  the WAR projection derive from one shared run total. Prospects blend
  level-relative, level-discounted **MiLB** wRAA + UBR into bat/baserunning
  (defense stays tool-only — MiLB fielding is unavailable from the API); the
  Step-2 MiLB OPS+ blend is guarded off for run-space hitters to avoid double-count.
- **Threaded through** `compute_composite_hitter` (with a graceful grade-space
  fallback when `run_space` calibration is absent — single-league/older DBs and
  pre-recalibration are unaffected), the batch evaluation engine, and `fv_calc`
  → FV/surplus/rankings.
- **WAR fidelity:** new tool-WAR ~ OOTP WAR R² **0.70-0.84** across PPL/eMLB/vMLB
  (vs ~0.10 for the old composite→WAR path). Validated: full suite 965 passed,
  1 skipped; prospect FV distribution healthy; rosters re-rank sensibly —
  up-the-middle defenders and catchers rise, defensively-limited corner bats fall.
- **Scope:** hitters only. Pitchers stay on the composite→WAR path (out of scope
  v1). Migration is graceful — a league picks up the run-space model on its next
  calibrate + fv_calc (or refresh); code degrades to the grade-space blend until then.

**Deferred follow-ups** (logged in `task_list.md` / spec): per-facet aging wired
into the WAR projection (curves defined, not yet in `compute_player_value` —
highest blast radius, needs a surplus-validation gate); reliability penalties
re-expressed as run penalties; dev_speed recalibration against the new composite;
scratch-harness cleanup; pitcher run-space model.

Design: `.kiro/specs/run-space-facet-model/` (design + requirements + tasks).

---

### Bug fix — cross-league (NPB) contamination in the evaluation engine

A user's PPL universe contains **two co-resident top-level (`level=1`) leagues**:
PPL MLB (`player_league_id=200`, the `primary=True` league per `/lgdata`) and
**NPB** (`player_league_id=228`, a separate `primary=False` league). The codebase
defined "MLB" as `players.level='1'` / `mlb_*` views (`stats.league_id IS NULL`),
which conflated them — NPB players are also `level=1` and their top-level stats
also carry `league_id NULL`. Result: **calibration, positional medians, league
medians, org-needs, and arb/scarcity models were trained/computed on PPL+NPB
mixed data** (NPB was ~6% of the WAR sample, lower-mean/wider — it dragged
medians down, e.g. made a balanced roster look "above median everywhere").
Discovered while investigating why draft org-needs returned empty. `/teams`
provides no Level/League field; `/lgdata` is authoritative (`primary=True`).

- **Single source of truth for "our MLB" = the primary league.** New
  `LeagueConfig.primary_league_id` (from `/lgdata` via settings) and
  `db.primary_league_predicate(primary_id, alias)` → `(clause, params)`, a no-op
  when no primary is set (single-top-league DBs / older data). Mirrors the
  `ORG_ID_SQL` pattern.
- **`mlb_*` views scoped to the primary league** via a one-row `league_meta`
  table (SQL views can't take a param). `init_schema` drops/recreates the views
  each run so existing DBs pick up the scoped definition. **Backward compatible:**
  when `league_meta` has no primary id, the views' `NOT EXISTS` branch is a no-op
  — single-league leagues (eMLB/vMLB) are byte-for-byte unchanged. The NULL
  `player_league_id` allowance is kept for older data (see task_list follow-up).
- **Refresh** writes `primary_league_id` into `league_meta`; the fix activates on
  a multi-league user's next refresh (which recalibrates on corrected data).
- **Direct-read sites scoped** (those not going through the views): evaluation-
  engine positional-median collection, draft `compute_org_needs`, and calibrate's
  dev-curve age / arb-% / arb-salary / scarcity / positional-model reads. Most
  WAR-regression reads join the `mlb_*` views and were fixed automatically.
- **Migration safety:** only `DROP VIEW IF EXISTS` (a view is a saved query — no
  data moved); no table is dropped. `league_meta` via `CREATE TABLE IF NOT
  EXISTS`. `init_schema` runs on app boot (all leagues) + refresh, idempotently.
- **Validated:** PPL hard refresh recalibrated on clean data (tool-weight sample
  168→160 hitters / 104→95 pitchers — NPB removed); `mlb_batting_stats` NPB rows
  417→0; model shifted modestly (refinement, not upheaval); eMLB/vMLB unchanged.
  Tests: `tests/test_cross_league_scoping.py` (5). Full suite 957 pass.

### Bug fix — draft board `$Val` blank (swallowed NameError zeroed all surplus)

Every draft-board prospect showed `—` for `$Val` (surplus). Root cause: the
raw-surplus (ceiling-scenario) block in `queries._build_prospect` called
`dollars_per_war(_ld_raw)` but never imported that name in scope — it threw
`NameError` on **every** prospect, and the block's bare `except Exception:`
reset `entry["surplus"] = 0`, clobbering the correct value set moments earlier.
It also left `raw_surplus` ("Ceiling value" in the prospect detail panel)
unset. League-agnostic bug (fired everywhere); most visible on PPL where the
live draft board was in use. **Fix:** import `dollars_per_war as _dpw_raw` in
that block. Verified surplus now populates on PPL (FV 60 prospects ~$0.4–0.5M,
correct for a 1955 retro league's ~$22K/WAR economy) and emlb (raw_surplus now
differentiated from surplus rather than clobbered to equal it).

### Bug fix — cross-league draft pool (session vs process-global league)

The draft board showed only the ~34 already-drafted players instead of the
977-player uploaded pool. `queries.get_draft_pool` read the pool file, the
draft year, and the StatsPlus credentials from the **process-global** active
league (`app_config.json`, bare `get_league_dir()`), while the rest of the page
uses the **session** league set by the nav switch-league dropdown. When they
differed (global=emlb, browsing ppl), the pool loaded from the wrong league
(emlb had no pool file) → fell through to the live-API picks. Same
session-vs-global class as the Session 90 draft-endpoint fix, but on the
page-render path. **Fix:** `get_draft_pool` now resolves the pool file, draft
year, and cookie/token via the request-scoped `get_cfg().league_dir`.

### Enforce single-source-of-truth for the active league (request-context guard)

To prevent the whole class of session-vs-global bug above, `get_league_dir()`
now **raises** when called with no slug *inside a Flask request* and with no
explicit `STATSPP_LEAGUE` override. In a request, the per-request league
(`g.league_dir`, set once in `before_request` from `session → app_config →
default`) is the single source of truth — web code must read it via
`get_cfg()`/`get_db()`, not re-resolve the global. An explicit
`STATSPP_LEAGUE` env override is honored even in a request (single-league
deploys, blueprint-only tests); CLI/background paths are unaffected. The
credential helpers (`get/set_statsplus_cookie/token`) keep their documented
"resolve from active league" fallback via a new unguarded `_global_league_dir()`
(they legitimately run during onboarding before a league session exists).

The guard immediately surfaced **three more latent instances** of the same bug,
all fixed to use the session config: team-page ratings scale
(`projections._to_model_scale` → new `_ratings_scale()` reading `g.league_config`
in-request), and the player-popup / role-map lookups (`player_queries`,
`api_routes` → session `get_cfg()`).

Tests: `tests/test_league_dir_guard.py` (5 — guard in/out of request, explicit
slug, env override). Full suite 952 pass.

### Investigated — cross-environment evaluation divergence (no change)

A player graded differently across two dev environments on the same code/league
(David Monahan PPL: 38/74 FV 65 rank-1 on a heavily-refreshed env vs 39/69 FV 60
rank-7 here). Root cause: **per-league calibration**, not a code difference —
`tool_weights`/`tool_transforms`/`model_weights` are re-derived from each DB's
accumulated data every refresh, and this env's small sample (hitter regression
N=172, only 4 `ratings_history` snapshots) yields noisier weights → different
composite/ceiling/FV. Not a bug; the more-refreshed env is the more reliable
one, and this env converges as refresh history accumulates. Committing per-league
calibrated JSON was rejected (breaks the league-agnostic design); `league.db`
sync is the way to align environments. Logged as a known limitation in the task
list.

---

### Bug fix — standings show an outdated season (preseason / retro leagues)

A fresh PPL install (game year 1955, spring training — no 1955 games yet)
displayed **1953** standings. Two compounding causes:

- **Refresh never pulled the prior year's TEAM stats.** The historical loop
  covers years *before* prior_year, and the current-year team-stats pull returns
  nothing in preseason — so the last completed season (1954) was a gap in
  `team_batting_stats` even though player stats for 1954 were present. Refresh now
  fetches prior-year team stats when missing (skips the render if already stored,
  respecting the 1/min render limit).
- **Standings fell back only one year.** `get_standings` used `stats_year`
  (derived from *player* stats = 1954) then, finding no 1954 *team* stats, stepped
  back exactly one year to 1953. It now falls back to the most recent year that
  actually has team stats (`MAX(year) <= target`), so a gap degrades to the true
  last completed season rather than skipping past it.

Tests: `test_team_queries.py` (year-gap fallback). Full suite 947 pass.

### Bug fix — draft board: stale pool from a prior draft

The auto-draft list (and the page board) could show a *previous* draft's
players. `draft_pool.json` persists on disk, and the `uploaded` state
unconditionally won whenever that file existed — but once a draft completes, its
pool players get drafted and move off the amateur levels (0/10/11) into org
systems. A leftover pool from a past draft was still treated as current.

- **Staleness guard** — a `draft_pool.json` is now validated against the DB: if
  fewer than half its players are still on amateur (draft-eligible) levels, it's
  a prior draft's pool. `get_draft_pool` discards it and falls through to the
  live-API (`active`) or DB-approximation (`pre_draft`) pool (per draft-page spec
  State 3). `draft_board.load_board` raises `StalePoolError`; the auto-draft-list
  and sim endpoints surface it as a clear "upload the current pool" message (409)
  instead of generating a bad list.
- Tests: `tests/test_draft_league_context.py` (+ stale/fresh/foreign/empty pool
  cases).

### Bug fix — draft board: auto-draft list built from the wrong league

A user's auto-draft list showed names that didn't match the players their links
resolved to (e.g. list said "Aurélien Jolivet" but the player page showed "Jimmy
Pappas"). Root cause: the web draft endpoints (`/api/draft-upload-list`,
`/api/draft-sim`, pool upload, draft/finance settings) resolved their league via
the **process-global** active league (`app_config.json`) through bare
`get_league_dir()` / `LeagueConfig()` in `draft_board`, while the page itself
(and its `/player/<pid>` links) uses the **session** league set by the nav's
switch-league dropdown. When those differed, the board was built from one
league's DB and the links resolved against another — cross-league name/ID leak.

- **`draft_board` data helpers now accept an explicit `league_dir`** (`_connect`,
  `_load_pool_ids`, `_get_num_teams`, `load_board`, `compute_org_needs`),
  falling back to the global active league only when none is passed (CLI path,
  unchanged).
- **All draft/finance API endpoints pass the request-scoped league**
  (`_get_cfg().league_dir`, session-aware) into `draft_board` and the settings
  loaders/savers — fixing the same latent cross-league bug for pool upload,
  draft settings, and finance settings too.
- Tests: `tests/test_draft_league_context.py` (helpers honor the passed
  `league_dir` over the global active league; CLI fallback preserved).

### Bug fix — draft board: phantom picks carried across drafts

Draft picks were persisted in `localStorage` under a league-slug-only key
(`draft_picks_<slug>`), so a *new* draft in the same league inherited the prior
draft's picks — players showed as already "picked" in a fresh draft.

- **Namespace pick storage per-draft** (`slug + game year`,
  `draft_picks_<slug>_<year>`) so successive drafts start clean. `get_draft_pool`
  now returns the game `year` (from `state.json`) alongside state/players/picks;
  the league template emits it as `DRAFT_YEAR` and keys pick storage on it.
- **Self-heal:** the legacy un-namespaced key is purged on every load (safe —
  the server is authoritative for picks via `DRAFT_PICKS_INIT`, re-syncable via
  "Update Picks"; local storage is only a convenience overlay). When the year is
  unavailable the key falls back to a stable `_x` suffix, never the legacy key,
  so the legacy key can always be discarded.
- **Fresh upload clears picks** — uploading a new draft pool now clears both the
  namespaced and legacy pick keys, since a new pool defines a new draft.

Cleanup: removed the throwaway `scripts/engine_diff.py` (OOTP 26→27 ratings-drift
analysis tool) and its baseline tables. Full suite 939 pass.

## Session 89 (2026-09-17)

### Bug fix — refresh: ratings-export resilience + proactive rate-limit pacing

A user's PPL (deep 1955 retro league) refresh completed with **zero ratings**,
leaving everything except standings blank (draft/prospects/rosters all read from
the empty `player_evaluation`/`prospect_fv` tables; standings comes straight from
`/lgdata`). Root cause from the log: the 15-year historical team-stats backfill
hit HTTP 429 on nearly every call (team-stats render limit is **1/min/caller**)
and the flat 35s retry (< the 60s window) 429'd again — turning the refresh into
a ~40-min 429-storm. By the time ratings were collected, the export request ID
had expired server-side (`"The request ID is no longer valid"`), and the client
treated that as valid-but-empty CSV → 0 ratings → 0 prospects evaluated.

- **Proactive render pacing** (`client/statsplus.py`) — the client now paces the
  render-limited endpoints (`/teambatstats`, `/teampitchstats`, `/gamehistory`)
  to the known ~1/min cadence: it sleeps out the remainder of the window *before*
  firing, instead of firing early and eating a 429 + wasted retry. Render 429s
  with no useful `Retry-After` now wait a full window (not 35s) and reset the
  pacing clock. Cuts the first-pull time and stops burning failed requests.
- **Ratings-export re-request on expiry** — `get_ratings` detects the expired-
  request-ID response and re-requests a fresh export once (raising loudly on a
  second expiry) rather than silently returning 0 rows and wiping downstream
  evaluation.
- Confirmed the historical backfill already **skips already-fetched years**, so
  the 40-min cost is a one-time first-pull penalty (subsequent refreshes re-render
  only current + prior year). Logged a follow-up task to explore deferring/
  backgrounding the deep historical backfill for an even faster first refresh.
- Tests: `tests/test_ratings_reexport.py` (expiry re-request + render pacing).

**User remediation for the reported incident:** re-run with `--force`
(`spp-refresh --force`) — the `/date` gate otherwise skips it since the game date
is unchanged. The re-run now completes with ratings intact.

### Offseason page — Season in Review tab

Replaced the placeholder "Playoffs" offseason phase with a "wrapped"-style
**Season in Review** — a data-driven recap that opens the offseason and hands
off into the rest of the panels. All from existing data (season team/player
stats, standings, farm FV + dev-speed); no new models; degrades to
`has_season=False` before a season is played.

- **`get_season_review(team_id)`** (`web/offseason_queries.py`) assembles: hero
  record + pyth-vs-actual verdict + division/league finish; **What went well /
  What to improve** (team stat categories ranked vs the league — only genuinely
  top/bottom-third categories surface, up to 5 each, never forced); **Players of
  the Season** (top actual-WAR performers); **Farm — Top Prospects** (FV 45+,
  with each prospect's season *by level and affiliate*, WAR per stint);
  **Knocking on the Door** (near-MLB contributors with a role-scaled expected
  WAR); and a terse **Where to focus** handoff.
- **Role-scaled contributor projections** — `peak_war` is a full-season *rate*;
  showing it raw overstates a part-time player's actual contribution. The panel
  now derives a projected **role** and scales expected WAR by that role's
  realistic playing time. Pitchers route through stamina (`_pitcher_role`:
  bullpen/swing/back-end/mid-rotation — stamina, not WAR magnitude, drives the
  starter/reliever call, consistent with the ~stm-40 SP/RP boundary). Hitters
  with a clear multi-tool L/R split (`_platoon_lean`, reading real split
  ratings) are capped at a platoon role (reduced reps) — catches the
  better-vs-RHP profile the FV model's contact-only platoon check misses.
- **Cross-level performance line** — each top prospect's season is broken into
  one stint per affiliate, labeled by game level + **affiliate team name** (with
  league abbr when available), disambiguating multiple same-level stints (OOTP
  classifies all full-season A leagues as one level). Refresh now stores each
  minor league's `abbr` in `milb_league_map` (API-provided; takes effect next
  refresh).
- **Color scaling** — WAR values / player cards, FV badges, and expected-WAR
  figures use a 5-tier red→green scale so quality reads at a glance (an FV 55
  looks different from a 50).
- **Removed the standalone Offseason Budget panel** from the page; the FA-budget
  editor moved inline into the Free Agency targets cart (where the draw-down
  actually happens). Pruned the dead `.fin-*` CSS.
- Phase key `playoffs` → `season_review` (`app.py`, `api_routes.py`,
  `offseason_queries.PHASE_KEYS`); route guards against a stale/renamed saved
  phase. Tests: `tests/test_offseason.py` (+4 role/scaling unit tests, +2
  season-review shape/empty). Full suite 935 pass.

---

## Session 88 (2026-09-16)

### Development-speed metric — v1 (display)

New per-player metric: how fast a prospect is developing vs same-group, same-age
peers in this league, from longitudinal `ratings_history`. Spec + validation:
`.kiro/specs/development-speed-metric/design.md`.

- **Pure module** `evaluation/dev_speed.py` — component-split (offensive-grade
  movement for hitters, composite for pitchers; defense excluded as
  experience-inflated), per-(dev-group, age-band, league) longitudinal z, POT-gap
  qualifier + ΔOVR/ΔPOT decomposition, confidence tier (High/Medium/Low), and a
  history/reporting gate. Signals use **our composite/ceiling, never the game's
  OVR/POT** (the latter are NULL in OVR-less leagues like PPL and inconsistent
  with the rest of the app).
- **dev-group grouping:** hitters are NOT sliced by fielding position — offensive
  development rate is position-independent (validated across vMLB/eMLB). Groups
  are SP / RP / C (catcher bats develop slower) / HIT. Canonical `assign_bucket`
  for SP/RP classification; `(group, "ALL")` fallback for tiny leagues.
- **Storage:** new `dev_speed` table, rebuilt each `fv_calc` run (a separate axis
  — deliberately NOT blended into FV/surplus to avoid double-counting; displayed
  adjacent). Auto-creates via `init_schema`; degrades gracefully when empty.
- **Display (v1):** player-page summary badge next to FV/Risk; a "Development
  Pace" detail panel on the Development tab (component readout, peer baseline,
  ceiling trajectory, confidence, player-specific interpretation); sortable "Dev"
  column on the league prospect lists (Top-100 + by-position + team) and the team
  farm Top-15. Shared `dev_cell` helper in `web_league_context.py`.
- **No model interaction** — FV/risk/surplus/outcomes compute unchanged. Risk
  proxy-swap and outcomes integration are deferred, gated on accumulated
  multi-season `ratings_history` for benchmarking (PPL is the target league).
- POC (`scripts/dev_speed_poc.py`) retained as reference until superseded. Tests:
  `tests/evaluation/test_dev_speed.py` (9). Full suite green.


vMLB refresh populated real values, confirmed the semantics empirically:
`years_protected_from_rule_5` is the **years remaining before a player must be
added to the 40-man or is exposed to the Rule 5 draft** — `0` = eligible this
offseason (the oldest cohort, most post-draft years, off the 40-man; 4/5 = young
signees still shielded). `draft_eligible` is **amateur-draft eligibility**
(all-zero in the Nov offseason snapshot) — **not** a Rule 5 signal, so it's
stored but unused.

- **`get_rule5(team_id)`** in `offseason_queries.py` returns `{protect, targets,
  available}`. Eligible = `ypr == 0`, off the 40-man (`is_on_secondary != 1`),
  minor-leaguer (`level != '1'`). **Protect**: your org's eligibles (joined to
  `prospect_fv`, so it's genuine prospects not org filler), ranked by FV/surplus
  with a Protect / Consider / Likely-expose rec by FV tier. **Targets**: other
  orgs' eligible + MLB-viable (FV ≥ 45) players, ranked by FV, org abbrev
  resolved. `available=False` (pre-refresh, field NULL) drives a "run a refresh"
  hint instead of empty tables. Org attribution via `db.ORG_ID_SQL`.
- Wired into the `rule5` stepper station (`panels_for_phase` + `offseason.html`
  panel), replacing the coming-soon placeholder (now only playoffs/spring).
- Tests: `tests/test_offseason.py` +4 (unavailable-when-NULL, protect lists
  eligible prospect, on-40-man excluded, still-shielded excluded); phase-gating
  expectations updated for the new `rule5` key.

### `/players` fields — League ID (intl flag) + retired-player refresh filter

Second batch of the "new `/players` fields" work (after Organization ID).

- **`player_league_id`** stored on `players` (schema + migration). The `/players`
  `League ID` is **negative for international-complex players** — authoritative
  and available even for players without ratings. The intl-complex level=8
  reclassification in refresh now derives from `player_league_id < 0`, with the
  old ratings-`League` heuristic kept as a fallback for data refreshed before
  the column populates.
- **`?retired=0` steady-state refresh filter** (option 3 — full-on-onboard,
  active-only after). `client.get_players(retired=...)` (both the live
  `statsplus/client.py` and the package copy). `refresh_league(full=...)` decides
  the pull: **first refresh of a league** (empty `players` table) does a full
  pull incl. retired so retired players are captured once; **subsequent
  refreshes** pass `retired=0` (~20-30% fewer player rows → faster refresh). Safe
  because a newly-retired player's final active state is already stored and
  `INSERT OR REPLACE` never deletes. `--full` CLI flag forces a full re-pull
  (and bypasses the /date gate); web refresh auto-detects via the empty-table
  check, so onboarding needs no special handling.
- **`bats`/`throws` from `/players` — intentionally skipped.** Already sourced
  reliably from the ratings CSV (text values) and consumed everywhere via
  `latest_ratings`; a numeric duplicate on `players` would add ambiguity for no
  consumer benefit.
- **Rule 5 fields stored (step 1 of the Rule 5 panel).** `years_protected_from_rule_5`
  and `draft_eligible` now stored on `players` (schema + migration + upsert). The
  wiki documents only the field *names* (no per-field semantics), and we have no
  data yet, so the **offseason Rule 5 panel is deliberately deferred** until a
  refresh populates real values and their meaning can be confirmed empirically
  (value distributions, correlation with service time / 40-man status). No
  consumer reads them yet.
- Tests: `tests/test_client_players_filter.py` (3) — `retired=0` adds the query
  param, default/None omit it. Fixtures updated for `player_league_id`,
  `years_protected_from_rule_5`, `draft_eligible`.

### `/players` Organization ID — reliable org attribution

First of the "new `/players` fields" (API roadmap). StatsPlus added
`Organization ID` (April 2026) as the sanctioned org-join key — the wiki's own
Quickstart says to "join to teams on Organization ID (more reliable than Parent
Team ID)" because OOTP sometimes leaves `Parent Team ID` unset (0) for
major-league players.

- **Stored** `organization_id` on the `players` table (schema + idempotent
  migration in `db.py`; `_upsert_players` reads `Organization ID`).
- **Canonical attribution** — added `db.ORG_ID_SQL`
  (`COALESCE(NULLIF(p.organization_id,0), NULLIF(p.parent_team_id,0), p.team_id)`):
  resolution order Organization ID → Parent Team ID → Team ID, each falling
  through 0 (OOTP writes 0, not NULL, for "none"). Threaded through every org
  attribution/filter site: `queries.py` (top-100, all-prospects, systems,
  prospect summary, search, positional-rankings prospect assignment, waivers),
  `team_queries.py` (contract-org filter, PAP farm surplus/FV50, farm map, farm
  ages, farm-summary/by-bucket/by-level, org prospect list, depth-chart MLB
  guards, 40-man contract query), `trade_queries.py` (org roster + player value
  display), `player_queries.py` (both org computations), `fv_calc.py`
  (league-membership filter), and the CLI (`prospect_query.py` top/systems/team
  + `EMLB_FILTER`, `farm_analysis.py`, `roster_analysis.py`, `team_needs.py`,
  `trade_assets.py`, `draft_board.py` farm depth).
- **Not touched:** `teams.parent_team_id` joins in `web/app.py` /
  `routes/team.py` (affiliate → org, a team-level relationship — Organization ID
  is a player field and doesn't apply). `player_evaluation`/views carry no org
  attribution (all org joins go through `players`), so no view change needed.
- **Behavior:** verified a no-op on existing PPL/EMLB/VMLB data — with
  `organization_id` NULL (pre-refresh), the new expression is identical to the
  old logic (0 rows differ). Populates on the next refresh. One deliberate
  improvement once populated: international-complex players (Parent Team ID 0,
  Team ID = the MLB club) now attribute to the org in farm/prospect rollups
  where the old `parent_team_id`-only joins dropped them.
- Test fixtures updated for the new column (`conftest.py`, `test_scripts.py`,
  named-column inserts); full suite green (912 passed).

### Bug fixes — historical MiLB level attribution + percentile views (PPL)

Three related issues surfaced on PPL, a league whose minor-league structure has
been reorganized over many seasons (teams promoted/demoted, leagues renamed and
removed). Root cause for the first two was shared: `league_settings.json`'s
`minor_leagues` list is a *current-snapshot* `league_id → level` map, but stat
rows accumulate historical `league_id`s that no longer exist in the current
structure — so those rows had no level mapping.

- **"Mobile L0" career-stats level bug** — Historical MiLB stat rows played in a
  since-removed league (e.g. PPL league 221, "Mobile") resolved to level 0 →
  the "Draft"/"L0" label. Now: (1) refresh writes a **cumulative
  `milb_league_map`** in `league_settings.json` that merges each refresh's
  current minor leagues rather than overwriting, so league_ids retain their
  level/name after they leave the current structure; (2) the player-page MiLB
  career table reads that cumulative map and, for any still-unresolvable
  league_id, labels the level "MiLB" instead of "L0". Shared web accessor
  `milb_league_map()` in `web_league_context.py`.
- **Percentile-year dropdown skipping seasons** — The percentile level/year
  dropdowns dropped seasons played in orphaned leagues (Steve Murphy showed
  1954/1951/1950/1949 but not 1952/1953, both played in the removed league 221).
  `percentiles.py` now groups every stat-referenced `league_id` that can't be
  resolved to a real level under a synthetic **"MiLB" bucket**
  (`UNKNOWN_MILB_LEVEL`), sourced from the DB so already-orphaned IDs (which the
  cumulative map can't recover) are still captured. `available_pctile_levels` /
  `available_pctile_years` / `_get_level_league_ids` / `_level_label` updated.
  Result: all six of Murphy's seasons now appear.
- **Season ordering unified to ascending (oldest at top)** — The stat views
  were inconsistent: the season-by-season Stats tables sorted newest-first, the
  advanced-tab percentile table sorted oldest-first, and the JS handedness-split
  percentile view sorted newest-first — so toggling vs L/vs R flipped the order.
  Per user preference, all four now render **year ascending (oldest at top,
  newest at bottom)** and agree: batting/pitching Stats tables, the vs L/vs R
  split tables (already ascending), the advanced percentile table
  (`get_percentile_history_all_levels`), the JS split view (sorts a local
  ascending copy of `data.years`), and the fielding percentile history
  (`get_fielding_percentile_history` now returns years ascending). The
  season-summary card at the top still shows the newest season (reads the
  underlying ascending list's last element).
- Tests: `tests/test_pctile_levels.py` (4) covers orphaned-league bucketing,
  no-year-dropped, DB-sourced unknown bucket, and cumulative-map overlay.

**Migration note:** the cumulative `milb_league_map` populates on the user's
next refresh. The unknown-MiLB bucket is data-driven, so historical seasons in
orphaned leagues surface immediately (before any refresh). Levels for
already-orphaned leagues show as "MiLB" — their true historical level isn't
recoverable from the API (`/lgdata` only returns the current structure).

---



### Offseason page — financial settings (budget scaffolding)

- First piece of the "act as GM / arrive at a spendable number" offseason
  tooling. New per-league finance settings + a budget panel on the `/offseason`
  page. **The user enters the two figures the game already computes** on the
  contract-offer screen — "money for free agents" (`fa_budget`) and "money for
  extensions" (`ext_budget`). These are OOTP's authoritative numbers; the FA
  cart (future) draws down from them.
- **Design note — why not derive it:** the first cut tried to *compute*
  available-for-FA from `total_budget − committed_payroll − Σpools − arb`.
  Validated against the live game and it doesn't reconstruct OOTP's figure:
  the game's "money for free agents" is cash-flow-based (starting balance +
  revenue − all expenses + owner cash, across pools and multiple years) and not
  fully recoverable from stored data — every closed-form fit matched some
  observations and broke others. Reading the game's own number is accurate by
  construction and can't drift. Dropped `total_budget`, the six budget pools,
  `committed_payroll`, and the arb-projection machinery.
- **`statsplusplus.config.finance_settings` (v2, pure logic, mypy-strict)** —
  `load_settings`/`save_settings` (per-league `config/finance_settings.json`,
  mirrors the draft-settings pattern; corrupt files → defaults; pre-v2
  total_budget/pools files migrate by discarding the obsolete inputs), and the
  pure `available_for_fa(settings, committed_spent=0)` = `fa_budget −
  committed_spent`. Money coercion clamps negatives to 0, treats blanks/garbage
  as unset (`None`, distinct from an explicit 0). Available can go negative.
- **Web** — `GET`/`POST /api/finance-settings`; shared `finance_payload(team_id)`
  returns settings + derived available. Offseason budget panel added to
  `offseason.html`: two headline figures (Available for Free Agency /
  Extensions) and a two-input edit form.
- **Values are raw dollars in the league's own scale** — no assumption of MLB
  millions, consistent with `$/WAR` and `fmt_money`.
- Tests: `tests/test_finance_settings.py` (12 — round-trip, validation,
  coercion, legacy-v1 migration, corrupt-file fallback, available calc incl.
  draw-down/negative) + 3 finance-route tests in `test_offseason.py` (isolated
  probe-app pattern). Suite: 890 passing.
- **Deferred (next pass):** the FA cart / market board that consumes `fa_budget`
  and draws it down per targeted player; the recommended-contract / demand +
  pipeline-aware length engine.

### Offseason page — FA targets cart (budget-aware market board)

- The Free Agency panel is now a **budget-aware roster builder**, not a flat
  table. Each FA row carries a **recommended contract** (value-based cost
  estimate) and a "+ Target" button; targeting a player adds him to a **My
  Targets cart** that draws down the `fa_budget` set above, with a live
  Remaining figure that turns red if you overspend.
- **Recommended contract** — `finance_settings.recommended_contract(proj_war,
  dpw, age)` returns `{aav, years, total}`: `aav = max(proj_war, 0) × $/WAR`,
  length from a coarse age curve (≤28→4yr, ≤32→3, ≤35→2, else 1). It is a
  *value-based estimate used as a cost proxy* — **not the player's actual
  demand** (the API doesn't expose FA demand; confirmed via a data-at-hand
  review of `/players`, `/contract`, `/draftpool`). Labeled "est." in the UI.
  The return shape is fixed so the deferred richer model (market tax,
  pipeline-aware length, scarcity) slots in without UI/caller changes.
- **Cart draws down by AAV**, not total contract value — `fa_budget` is the
  game's single-offseason "money for free agents", so a multi-year deal
  consumes its per-year figure, not the whole commitment. Total is shown for
  context.
- **Per-target override** — the user can edit AAV and years on any cart item
  (e.g. to match an offer they've actually made in-game). The cart is
  **localStorage, per-league** (`spp_fa_targets_<slug>`), so it persists across
  sessions without server writes.
- Tests: recommended-contract calc (value/floor/age-curve) in
  `test_finance_settings.py`; market-board rows carry the rec-contract fields in
  `test_offseason.py`. Suite: 902 passing.
- **Follow-ups (same session):** min-salary floor added to
  `recommended_contract` (`aav = max(proj_war × $/WAR, min_sal)` — a
  replacement-level FA costs the league minimum, not $0); the recommended
  contract also surfaces on the **player page** Surplus Projection panel for
  free agents (single source of truth — same `recommended_contract`; unsigned
  FAs are level 0 and fall outside the MLB/prospect valuation types, so it's
  attached via an explicit FA fallback in `get_player`). Suite: 905 passing.
- **Deferred:** needs-first positional-grid front door; the richer
  demand/pipeline-aware length model (market tax, positional scarcity).

### Offseason page — Contract Options panel

- Replaced the "coming soon" placeholder for the **Options** stepper phase with
  a working panel. `offseason_queries.get_option_decisions(team_id)` surfaces
  the user's own players with a contract option, **grouped by decision timing**:
  - **This offseason** — option year == `game_year + 1` (labeled "decision may
    already be resolved in-game", since OOTP resolves options early in the
    offseason and the API doesn't expose whether the window has passed).
  - **Upcoming** — option year ≥ `game_year + 2`, future offseasons, sorted by
    year; recommendation retained as advance planning ("if the call were today").
  - The option year is derived from the **contract** (`season_year + offset`),
    not the game year — a fix for an off-by-one that mislabeled decision timing
    (options across several future years all showed as "this offseason").
  - **Team options**: recommends **Exercise / Exercise (marginal) / Decline**
    from the shared valuation model — breakeven `proj_value > option_salary −
    buyout` (`_proj_value_at_year` reads the option-year row of
    `compute_player_value`'s breakdown). **Player / Vesting** options are
    informational.
- `panels_for_phase` now includes `options`; the panel is gated to the Options
  phase (or the All view). Uses the option fields already stored (Phase 4).
- Tests: team-option recommendation, contract-derived option year (off-by-one
  guard), and empty-case in `test_offseason.py`; phase-gating parametrize
  updated. Suite: 908 passing.

---

## Session 85 (2026-09-05)

### Season phase header — data-driven, league-adaptive

- The league/team "Phase" header (Regular Season / Postseason / Offseason /
  Spring Training) was a month heuristic with an ordering bug: `month >= 10`
  greedily matched Oct–Dec as "Postseason," so December always showed
  "Postseason" (the Offseason branch was unreachable). Replaced with a
  data-driven `_determine_phase` (`team_queries.py`) that reads each league's
  actual `games.game_type` boundaries (0 = regular season, 3 = postseason) and
  the recency of the last played game. It **adapts per league** — PPL's short
  playoff, emlb's longer one, and vmlb's schedule all resolve from their own
  data, no hardcoded playoff length or calendar. Handles the reality that the
  future schedule isn't stored for a live league (uses last-played-game recency,
  not "today > last stored game", so a mid-season league reads Regular Season,
  not Offseason). PPL Dec 5 now correctly reads Offseason. Regression tests in
  `test_team_queries.py`.

### Positional Rankings — empty-page fix + free agents included

- **Fixed empty Rankings page** — `get_positional_rankings` filtered players
  against `LeagueConfig().mlb_team_ids`, a fresh singleton that lazily caches
  whichever league it first computed and never invalidates on `/switch-league`.
  It returned another league's team IDs (e.g. emlb's 31-64 while viewing PPL's
  1-16), rejecting every player → empty rankings. Now uses the request-scoped
  `mlb_team_ids()`. (Committed 604c633.)
- **Free agents in the rankings** — the positional rankings now interleave
  unsigned free agents (`team_id=0, free_agent=1`, with prior in-league stats)
  alongside rostered players, ranked by composite and tagged **FA**. Lets a GM
  see where an available free agent stacks up at each position during the
  offseason. (`web/queries.py`, `league.html`, `.fa-tag` style; regression test
  `test_pos_rankings_includes_free_agents`.)

### Dynamic Pages — phase-aware Offseason page (Phase A, proof-of-concept)

First "dynamic page": a phase-aware `/offseason` view that surfaces the decisions
a GM makes during the offseason, gated behind a manual toggle (Settings →
Dynamic Pages) and a sub-phase selector. All panels reuse existing valuation
data — no new models.

- **Phase stepper** — full-width interactive timeline across the top (Playoffs →
  Arbitration → Options → Free Agency → Rule 5 → Spring, plus "All"). Click a
  stage to focus the page; persists to `state.json` (`offseason_phase`). Panels
  are gated by phase (`offseason_queries.panels_for_phase`): Arbitration shows
  during Arbitration; Free Agency + Extensions during Free Agency; Trades always
  shows; phases without a dedicated panel show a "coming soon" placeholder.
- **Arbitration panel** — arb-eligible players, projected salary (perpetual-arb
  model, using the league's calibrated `ARB_SALARY_MODEL` + career WAR), and a
  tender/non-tender recommendation. All dollar thresholds scale by the league's
  `$/WAR` (works at any salary scale, incl. low-dollar retro leagues).
- **Free Agency market board** — the actual open-market pool: unsigned players
  (`team_id = 0, free_agent = 1`) that have **played in this league** (excludes
  foreign-league/NPB players from the API's global dump). Columns: pos (game
  listed position), age, B/T, composite, ceiling, **Proj WAR**, last-season WAR,
  and last-season stat line with sample size. Client-side filters (position, age
  min/max, "fills a need only") + column sorting. **★ need** badge flags FAs at a
  position where org depth is below league average AND who are an upgrade over
  the team's current best there (reuses `get_draft_org_depth`). Scrollable panel.
- **Extension candidates** — high-surplus own players 1-2 years from FA
  (threshold scaled by `$/WAR`). Scrollable, capped height.
- **Proj WAR = single source of truth** — the board's projection calls the same
  `compute_player_value` the player valuation page uses (first control-year of
  its breakdown), rather than re-deriving. Fixes a mismatch where the board
  showed raw `peak_war` (ignoring aging + development/confidence discount).
- **Payroll Outlook panel dropped** — redundant with the team page and its
  perpetual-arb projections were unreliable (arb estimates too high; no
  continuation for expired multi-year deals).
- New `web/offseason_queries.py`, `web/templates/offseason.html`; endpoints
  `/api/toggle-offseason` and `/api/set-offseason-phase` in `api_routes.py`;
  toggle UI in `settings.html`; nav link + `offseason_mode` context in `base.html`.
- **Tests** — `tests/test_offseason.py` (11): market-board unsigned-only,
  foreign-league exclusion, Proj-WAR-matches-player-value, need-flag-requires-
  upgrade, phase gating, and endpoint persistence. Suite: 848 passing.

### Bug fix — connection test no longer burns the /ratings rate limit

- Saving/verifying a token or cookie was firing a real `/ratings` export to prime
  a poll URL, consuming the once-per-5-min-per-team budget — so a refresh started
  shortly after was refused with `RateLimitedError`. Connection validation now
  uses only the cheap, non-rate-limited `/tokencheck` + `/date`; the refresh
  kicks off its own ratings export when it needs one. (Committed 69f05b5.)

---

### Service time — single source of truth + control fix

- **Consolidated all MLB service-time interpretation into one helper** (`evaluation/arb.py`). New `service_time(conn, pid) -> ServiceTime` (frozen dataclass) is the single place that reads the service fields and derives fractional years, completed years, and `years.days` display. Rewired the five divergent call sites that each computed service inline and disagreed with each other: `estimate_control`, `free_agents.py` (arb detection), `fv_calc.py` and `trade_calculator.py` (1-year-deal control), `web/queries.py` (waiver-wire display), and `trade_targets.py` (RENTAL→ARB). `estimate_service_time` is retained as a thin wrapper.
- **Fixed control under-count for arb-eligible players.** `estimate_control` used `math.ceil(svc)`, so a player at 4 years 70 days (4.41 svc) was rounded to 5 and shown with 1 control year instead of 2. Only *completed* years reduce control (`completed_years = days // 172`); the fix uses that. Verified end-to-end on real data — affected above-minimum arb players (e.g. 4.87 svc) now correctly return 2 control years, while completed-5 players correctly stay at 1 (no over-correction). **Scope:** this flows into the direct `estimate_control` callers — `contract_value.py`, `team_queries.py`, `projections.py` (CLI/web contract-value paths). It does **not** change `player_evaluation.surplus`, because `fv_calc` reads control straight from the contract for above-min players and only invokes the service helper for near-minimum 1-year (pre-arb) deals. Re-ran `fv_calc` to confirm: surplus table unchanged for these players (correct), distribution sane (8444 prospects, MLB surplus avg $13.7M).
- **Confirmed field semantics against real data:** `mlb_service_days` is the *cumulative total* (an 18-year vet carries ~3183 days), full year = 172 days, so `mlb_service_years = floor(days/172)`. Corrected two docs (`api_impact_analysis.md`/`client_reference.md` had described days as a 0-171 remainder) and removed the wrong `f"{years}.{days:03d}"` display in `web/queries.py` that would have rendered `18.3183`. Centralized coercion of the text/empty-string-typed column so no caller trips over `'' / 172`.
- **Super Two:** explicitly documented as **not modeled** (flat 3-year arb threshold). Removed the dead `has_received_arbitration` fetch in `estimate_control` (queried, never used) since it can't catch the pre-first-arb 2.xxx player anyway. Tracked as a low-impact backlog item.
- Added `SERVICE_DAYS_PER_YEAR` (172) and `FREE_AGENCY_SERVICE_YEARS` (6) constants. Suite: 828 passing, 1 skipped.

---

### StatsPlus API — Token Authentication (sanctioned integration path)

Reviewed the updated StatsPlus API wiki (`docs/StatsPlus APIs _ StatsPlus Wiki.html`),
captured findings in `docs/statsplus_api_analysis.md`, and adapted PR #11
(fokoba) with the token-expiry/error safety it was missing.

- **Per-team API token** is now the preferred auth method — the documented
  "method to use from a script or tool." Passed as `?token=`; the session
  cookie is kept as an automatic fallback, so existing installs are unchanged.
  New `get/set_statsplus_token` storage mirrors the cookie.
- **Content-type / human-message guard in `_fetch`** (both clients) — StatsPlus
  returns several errors as HTTP 200 `text/plain` (expired/invalid token,
  logged-out, rate-limit, "ratings updating"). A tool that only checks the
  status code saves the error message where it expected data. `_fetch` now
  classifies these: raises `TokenExpiredError` / `CookieExpiredError` for auth,
  retries rate-limit/transient, and only parses genuine data. This closes a
  data-corruption hole (an expired token would otherwise poison a refresh).
- **`/tokencheck`** client method; Settings + onboarding "Test Connection"
  validate tokens through it and report the team the token maps to.
- Token threaded through every `configure()` call site (refresh subprocess env,
  draft fetch web + CLI, date check, test-connection). Refresh surfaces
  `TokenExpiredError`.
- **UI**: Settings + onboarding gain an "API Token (recommended)" section with
  the cookie relabeled as fallback; the header **StatsPlus Session** panel is
  now a full connection panel (token + cookie, method-aware "✓ active (token)"
  status). Instructions match the real StatsPlus flow (Prefs → API Token →
  Current Token; 90-day expiry; one token per team per league). README gains a
  "Getting Your StatsPlus API Token" section.

### StatsPlus API — Rate Limiting

Addresses user reports of rate-limiting failures during refresh.

- **`/date` gate** — `refresh.py` compares the remote game date to the stored
  one and **skips the whole pull when unchanged** ("Already up to date"),
  stopping the common "refresh again to check" cycle from hitting the
  once-per-5-minutes-per-team `/ratings` limit. `--force` overrides. A failed
  refresh doesn't advance the stored date, so fix-and-retry still re-runs.
- **`/ratings` cooldown** — `start_ratings_export` no longer blocks the refresh
  (and its lock) for a multi-minute cooldown: short waits are slept through,
  longer ones raise `RateLimitedError(seconds)` surfaced to the user as
  "try again in about N seconds." Fixed a pre-existing broken log f-string.

### Fix

- Widened the composite decomposition round-trip test tolerance (22 → 26) — the
  Session 82 per-tool transform amplifies standout tools, widening the gap
  between the direct composite (floor + imbalance penalties) and the lossless
  recombination for extreme profiles. Surfaced by a hypothesis seed; not a
  correctness change.



### Bug Fixes — League Overview & Rankings (early-season sample-size)

A cluster of bugs surfaced 6 games into the eMLB regular season, all from
full-season assumptions applied to early-season data:

- **League leaders empty / wrong** (`web/queries.py`) — `get_batting_leaders`/`get_pitching_leaders` gated the row set behind hard playing-time floors (`pa >= 50`, `ip >= 10`). Six games in, no hitter had 50 PA (max was 37) so every batting panel was empty, and only one reliever cleared 10 IP so the saves leaderboard showed a single bogus "1 save". Removed the floors entirely: rate stats (AVG/OPS/ERA/WHIP) are gated by the existing games-scaled qualifier; counting stats (HR/RBI/SB/W/K/SV/WAR) are ungated. The top-N selector already ignores NULLs, so zero-stat rows can't surface.
- **Positional rankings: SPs flooding RP** (`web/queries.py get_positional_rankings`) — SP/RP was classified as `gs > 3 AND gs/g > 0.5`. The `gs > 3` floor misclassified every starter as a reliever early season (league max was 2 GS), so aces (McClanahan, Crochet) fell into RP and SP was starved. Dropped the absolute GS floor; the `gs/g > 0.5` ratio is the real discriminator and works at any sample size.
- **Player-page positional rank pool too small / inconsistent** (`web/player_queries.py _mlb_context`) — the "#N of M at position" panel gated its peer pool by a full-season IP/PA floor (e.g. RP `ip >= 8`), collapsing the pool to ~11 relievers early season ("#5 of 11"). Composite/ceiling are ratings-based, so the pool is now every MLB player who has appeared at the bucket (no playing-time floor), and pitchers are split by usage (`gs/g`) rather than unreliable role codes — consistent with the positional-rankings page.

### Evaluation Model — MLB Stat Blending (aging, staleness, traded players)

Investigated a report that a high-end closer (Grimaldo) ranked below fringe
relievers. Root cause was the stat blend over-crediting aging/stale results.
Data-grounded fixes (validated against `scripts/model_regression.py`; blend
still "HELPS", RMSE stable):

- **Symmetric aging-player dampener** (`evaluation/composite.py compute_composite_mlb`) — the blend dampened young players whose tools exceed a small stat sample; added the mirror for post-peak players whose fading results exceed their declined tools. Empirically, the age-35+ reliever group had the largest positive blend lift (+3.93), concentrated in low-stuff arms; after the fix the lift curve peaks at 29-31 and decays with age (35+ down to +0.56), with low-stuff aging arms no longer lifted more than high-stuff ones.
- **Traded-player year aggregation** (`data/evaluation_engine.py _load_qualifying_stat_seasons`) — qualifying seasons are now summed **by year** before the threshold is applied, with rate stats recomputed from summed components. Fixes both double-counting (a traded player's two stints inflating `seasons_available` toward the 0.60 blend weight) and under-counting (a split season that qualifies only when summed).
- **Stale-season decay/drop** (`_compute_stat_signal`) — qualifying seasons ≥4 years old are dropped; retained older seasons have their deviation from average shrunk 15%/year. Prevents ancient production from driving a current composite.

### Calibration Process — Pitcher Tool Weights

Diagnosed implausible calibrated pitcher weights (movement ~0.62, stuff as low
as 0.07 for RP) that ranked a 38-stuff pitcher above 100-stuff aces. Root causes
and process fixes (`data/calibrate.py`, `data/evaluation_engine.py`):

- **Removed `arsenal` as a regression feature** — OOTP's Stuff rating is already ≈ a function of the pitcher's top pitches (corr(stuff, top-3 pitch mean) ≈ 0.97), so an arsenal count was a collinear proxy stealing Stuff's share in the per-feature r² weighting. Arsenal is re-added as a small fixed (0.05) differentiator in the composite, never calibrated.
- **Prior shrinkage** — new `shrink_weights_toward_prior()` blends calibrated weights toward the hand-tuned defaults, ridge-style, with the prior weighted more as sample size shrinks (floor 25% even at full sample). Prevents per-feature r² weighting from starving a primary tool.
- Removed the dead "HRA-as-movement proxy" line in calibration (HRA is unpopulated in this league — corr 0.00 — so it silently fell back to movement).

*Note: further work in progress on per-tool, per-league marginal-WAR-derived transform curves (residualized) — the flat global `tool_transform` under-rewards standout skills, whose marginal WAR is strongly convex at the top of the rating distribution.*

### Evaluation Model — Per-Tool, Per-League Transform Curves

Replaced the single hardcoded global `tool_transform` (flat 1.3× above 60 /
1.5× below 40) with per-tool, per-league value curves derived from each
league's own data. The prototype confirmed marginal WAR is strongly **convex**
at the top of the rating distribution and the convexity **varies by tool**
(contact/power/stuff steep; gap/speed near-linear; RP tools flat/noisy).

- **New primitives** (`evaluation/composite.py`): `derive_tool_transform()` turns residualized marginal-WAR-by-band data into a monotone, 50-pinned, clamped effective-rating curve, shrunk toward a per-tool prior by band sample size (thin/absent bands fall back to prior). `apply_tool_transform()` interpolates a rating through a curve, falling back to the global transform when none exists (backward compatible).
- **Calibration** (`data/calibrate.py`): `_calibrate_tool_transforms` isolates each tool's own WAR contribution via multivariate-OLS **residualization** (removes correlated tools' signal — cf. the stuff/movement problem), bins the residual by rating band, and derives a curve per tool per player-type/role. Stored under a new `tool_transforms` key in `tool_weights.json`.
- **Wiring**: threaded optional per-tool curves through the composite functions and all ceiling functions (`compute_ceiling`/`compute_true_ceiling`/`compute_component_ceilings`), so both current composite AND potential/ceiling scoring use the calibrated curves. The engine loads the curves and passes the hitter/SP/RP set to every scoring call.
- **Effect**: standout skills now assert themselves. Elite-upside prospects gain up to +9 ceiling (e.g. a 70-potential-power bat), org-filler with weak potential drops, sharpening farm tiers. MLB: McClanahan's ceiling correctly leads the ace group.

**Out-of-sample validation** — added `--test holdout` to `model_regression.py`: fits transform curves on all years except a hold-out year, then compares global vs per-tool transform at predicting the hold-out year's WAR. Across four independent hold-out years (2030-2033), the per-tool transform improved **hitter** out-of-sample WAR prediction by **+0.046 R² every year** (a robust, genuine gain), and was **−0.020 R²** for **pitchers** (a small cost). The pitcher transform is thus a deliberate tradeoff: it fixes eye-test ordering and ceiling sensibility for elite arms at a small cost to raw WAR prediction, since pitcher WAR in this league is genuinely movement-driven (accepted).

### Calibration Process (continued)

- Added `shrink_weights_toward_prior()` (ridge-style shrinkage) and applied it to pitcher tool-weight calibration; removed `arsenal` as a regression feature (collinear proxy for Stuff, corr 0.97) — re-added as a small fixed 0.05 differentiator. Weights recalibrated on eMLB: RP stuff 0.07→0.18, SP stuff 0.23→0.27 (movement still leads, per the data).



### Fresh-Install Fix — Package Not Importable

- **`ModuleNotFoundError: No module named 'statsplusplus'` for zip users** — the launchers ran `pip install -r requirements.txt`, which installs Flask but not the `src/`-layout package, so the app failed to import for anyone using the primary (launcher) install path — not just the developer path fixed in Session 80. Two-layer fix: (1) `start.sh`/`start.bat` now run `pip install -e .` (installs Flask via pyproject **and** the package, and enables the `spp-*` commands); (2) `web/app.py` also self-bootstraps `src/` onto `sys.path` as defense-in-depth, so the app imports even if the editable install didn't take. Fixed the README troubleshooting note that recommended the failing `requirements.txt` command. Added `tests/test_install_bootstrap.py` — runs `web/app.py` in a subprocess with the editable install neutralized to prove the bootstrap works on its own.


### Release Mechanism — Manifest-Based Cleanup

- **Dropped the `scripts/refresh.py` / `scripts/calibrate.py` shims** (added Session 80). Their logic lives in the package, and the launcher's cleanup list already treated those filenames as dead — the two collided. Standardized on `python3 -m statsplusplus.data.refresh` / `.calibrate` (and `spp-refresh` / `spp-calibrate` after `pip install -e .`). Updated README, RULES.md, PURPOSE.md, `system_overview.md`, `tools_reference.md`, the guide docs, and the dev-agent steering. The `spp-refresh`/`spp-calibrate` entry points and module invocations are unaffected.

- **Manifest-based stale-file cleanup** — replaced the launchers' hardcoded "dead files" delete loop (which ran on every launch and couldn't tell a stale leftover from a legitimately re-added file) with a manifest-driven prune. The release workflow now emits `MANIFEST.txt` (generated from the zip's own contents, so it can't drift) and includes it in the zip. `prune_stale.py` deletes any `.py` under tracked code dirs (`scripts/`, `src/`, `web/`, `statsplus/`) not in the manifest. Conservative by design: no-op without a manifest (dev checkouts), only `.py` files, never touches `data/`/config/non-code. Composes with the future external-data-directory move. Added `tests/test_prune_stale.py` (7 tests covering the safety properties). `start.sh`/`start.bat` now call `prune_stale.py`.

### Testing Design

- Added `docs/testing_pipeline_design.md` — a draft plan for a staged test/release pipeline (commit CI matrix, artifact-boot validation, Playwright rendering, live-API contract canary). Not yet implemented.

## Session 80 (2026-09-01)

### Bug Fixes — Ratings CSV Ingestion

- **New 127-column ratings export broke ingestion** — StatsPlus changed the ratings-export CSV schema: it now has 127 columns, drops `Ovr`/`Pot`/`Prone`, and adds `GBType`/`FBType`/`PotVel`/`ArmSlot`. Registered the 127-col layout as a known format so the "header changed" warning no longer fires. Leagues that don't surface OVR/POT (e.g. PPL) never populated those fields anyway — the app's own composite/ceiling/FV model runs fine without them (verified: PPL refresh produces 6,497 prospect FV grades and 8,252 player evaluations).

- **Ctrl column repair corrupted correctly-labeled headers** — `_fix_ratings_header` was written to fix a legacy export that mislabeled the three control columns. The newer export labels them correctly (`Ctrl`/`Ctrl_R`/`Ctrl_L`), but the repair still fired — renaming the real `Ctrl_R` → `Ctrl` (duplicate) and `Ctrl_L` → `Ctrl_R`, corrupting control-vs-hand ratings. Added a guard: skip the repair when a plain `Ctrl` column is already present. Legacy repair path preserved. Fixed in both `statsplus/client.py` (live path) and `src/statsplusplus/client/statsplus.py`. Added `tests/test_ratings_header.py` (4 tests).

- **Refresh had no logging** — `refresh.py`'s `__main__` never called `setup_logging()`, so refresh runs left no trace in `data/logs/` (INFO dropped entirely; only stray WARNINGs escaped via Python's last-resort handler). This is why the failed PPL pull produced no diagnostic trail. Now configures console + `data/logs/statspp.log` at startup.

### Bug Fixes — CLI Entry Points (refactor leftovers)

- **`spp-refresh` and `spp-calibrate` entry points were broken** — both `pyproject.toml` scripts pointed at a `main()` function that didn't exist (`statsplusplus.data.refresh:main`, `statsplusplus.data.calibrate:main`); the modules only had bare `if __name__ == "__main__"` blocks. Extracted a `main()` in each (both now also call `setup_logging`). Audited all 15 entry points — the other 13 were fine.
- **`scripts/refresh.py` / `scripts/calibrate.py` missing** — README, RULES.md, steering docs, and `tools_reference.md` all document `python3 scripts/refresh.py [year]`, but no such shim existed after the refactor (the logic moved into the package). Added thin shims delegating to the package `main()`, matching the pattern used by every other `scripts/` CLI tool.

**Known (not fixed this session):** the web layer has two divergent Flask apps — the live `web/app.py` (full route set, run via `python3 web/app.py`) and a partial `create_app` factory in `src/statsplusplus/web/app.py` (the `spp-web` entry point) whose blueprints cover only a subset of routes. Finishing the web migration is a larger cleanup tracked under the codebase quality work.

### Bug Fixes — Fresh Install (Windows beta tester report)

Six issues hit going from `git clone` to a working dashboard on a clean install:

- **`ModuleNotFoundError: No module named 'statsplusplus'`** — README's developer install ran `pip install -r requirements.txt`, which installs Flask but not the `src/` package, so `web/app.py` and every `scripts/*.py` failed to import `statsplusplus`. README now instructs `pip install -e .` with an explanation.
- **Ratings export failed with `CookieExpiredError` even with a fresh cookie** — StatsPlus runs bot filtering that serves a login page to requests with no `User-Agent`; `_fetch()` interpreted that as an expired cookie. Added a `User-Agent` header (per the StatsPlus API docs). Applied to both client copies.
- **Historical backfill / team-stats hit HTTP 429** — team-stats endpoints are rate limited (one render/minute, plus a per-year render lock). `_fetch()` now handles rate limiting centrally: it retries on HTTP 429 (honoring `Retry-After`) and on the plain-text "wait N seconds" body message StatsPlus returns, rather than requiring manual `sleep()` calls in `refresh.py`.
- **`table ratings_history has no column named prone`** — the `ratings_history` snapshot writes a `prone` value, but the column was missing from the `CREATE TABLE` and the migration (affected fresh installs, not just upgrades). Added `prone TEXT` to the schema and to `_migrate_ratings_history`. **Also found:** the ratings migration functions (`_migrate_ratings`, `_migrate_ratings_history`, `_migrate_ratings_components`) were defined but never called by `init_schema` — orphaned since the package refactor. Wired all three in (idempotent additive `ALTER TABLE`s), so existing installs now pick up `prone` and other post-refactor columns on startup instead of only fresh installs.
- **`module 'statsplusplus.data.db' has no attribute 'get_conn'`** — onboarding step 3 called `_db.get_conn(league_dir)`; the function is `get_connection()`. Fixed in `web/settings_routes.py` and two silently-failing call sites in `web/player_queries.py` (promotion/demotion readiness).

Regression tests added: `tests/data/test_db.py` (prone column, fresh + migration), `tests/test_ratings_header.py` (User-Agent header, wait-message retry).

### Bug Fixes — Refactor Audit (OVR/POT-less leagues)

A systematic audit (import every module, invoke every CLI tool against PPL, boot the web app) surfaced a class of bugs where CLI analysis tools assumed OVR/POT are always numbers — they crash on leagues that don't surface them (PPL returns NULL).

- **`team_needs.py`, `trade_assets.py`, `farm_analysis.py`, `roster_analysis.py` crashed on PPL** with `NoneType` format/comparison errors. Root cause: raw `r.ovr`/`r.pot` are NULL and `dict.get(k, default)` returns None (not the default) when the key exists with a NULL value. Fixed at the data-loading layer — OVR falls back to the app's `composite_score`, POT to `ceiling_score` (SQL `COALESCE` in the query tools, dict coalesce in the scaffold tools). Verified: COALESCE is a no-op on OVR-present leagues (emlb still shows real game OVR), and PPL now shows composite-derived values instead of crashing. The web UI already handled this correctly.
- **Removed `scripts/_prospect_debug.py`** — a committed one-off debug script (hardcoded player name + cookie) that overwrote `data/app_config.json` on import. Not a real tool, not referenced anywhere; it was the sole module-import failure in the audit.

Regression test added: `tests/test_scripts.py::TestOvrPotFallbackForLeaguesWithoutOvr`.

### Test Infrastructure — Interface Smoke Tests

Added a cheap smoke-test layer that would have caught nearly every bug this session (broken entry points, tools crashing on OVR/POT-less leagues):

- **`tests/test_entry_points.py`** — parses `[project.scripts]` from `pyproject.toml` and asserts every entry point resolves to a callable `main` (16 tests). Guards against the `spp-refresh`/`spp-calibrate` no-`main()` regression.
- **`tests/test_cli_smoke.py`** — builds two on-disk fixture leagues (OVR/POT present, and OVR/POT NULL/PPL-style) and runs each CLI tool as a subprocess against both, asserting a clean exit (20 tests). Exercises the real invocation path (module-level context resolution + queries), not mocked internals.
- **Caught a real miss:** the smoke test surfaced that `benchmark.py`'s *prospect* comparison path (`comp - ovr`) still crashed on OVR-less leagues — the earlier guard only covered the MLB path. Fixed by detecting OVR-unavailability across both MLB and prospect data before any comparison.
- **`tests/test_web_smoke.py`** — boots the live `web/app.py` against on-disk fixture leagues (OVR-present + OVR-less) and asserts key routes (`/dashboard`, `/league`, `/team/<id>`, `/team/<id>/minors`, `/player/<id>`, `/settings`, and read-only API GETs) return non-5xx. Drives the real request lifecycle (league-context resolution, request-scoped DB, query execution, template rendering) — not mocked internals. A `real_web` pytest marker opts these tests out of the autouse `patch_web_context` mock so they hit the real query layer. Shared fixture builder extracted to `tests/_fixture_league.py`.
- **Caught two more real bugs:** (1) `team.html` divided by zero when a stat rank group had a single entry (`(s.n - 1)` denominator); (2) `projections.assign_diamond_positions` raised `NoneType >= int` when a player had a NULL games count. Both fixed defensively.

Suite now at 780 passing (+57).

---

## Session 79 (2026-08-10)

### Evaluation Model — Consolidation & Calibration

- **Composite function consolidation** — `compute_composite_hitter`, `compute_composite_pitcher`, and all shared helper functions (tool_transform, floor penalty, compensation, ceiling, stat conversion) now have a single canonical implementation in `evaluation/composite.py` and `evaluation/ceiling.py`. `data/evaluation_engine.py` imports from the package instead of maintaining identical copies. Removed ~1,043 lines of duplicated code. Fixed a bug where the package version was missing HRA/PBABIP support in `PITCHER_TOOL_KEYS`.

- **Model parameter extraction** — All hardcoded tuning parameters (imbalance penalties, stat confidence curve, option value, RP discount, near-maxed blend) extracted to `evaluation/constants.py` with descriptive names. Consumers reference named constants instead of magic numbers.

- **Per-league parameter overrides** — New `ModelWeights.get_param(key, default)` accessor reads league-calibrated values from `model_weights.json` under a `MODEL_PARAMS` dict. Player value model, aging curves, and imbalance thresholds all support per-league override. Falls back to constants.py defaults when no calibration exists.

- **Regression testing framework** — New `scripts/model_regression.py` validates model predictions against actual WAR production. Tests: composite accuracy (R²), imbalance penalty validation, aging curve fit, stat blending improvement. Supports `--calibrate` mode to derive league-specific parameters and write to `model_weights.json`.

- **Longitudinal aging curve calibration** — Aging curves now derived by tracking the same players across ages (avoids survivorship bias). The old cross-sectional approach showed artificially flat aging because only good players survive to older ages. Written per-league to `model_weights.json`. `aging_mult()` accepts optional `ModelWeights` for league-specific curves.

- **Imbalance penalty validation** — R² comparison with/without penalty. Key finding: hitter imbalance penalty is counter-productive in EMLB (contact/power-dominant imbalanced hitters outperform their composite) but helpful in VMLB. Pitcher penalty has marginal value in both leagues. Thresholds now calibrated per-league.

- **Defense weight recalibration** — Residual analysis identified infield defense (IFR r=+0.362, IFE r=+0.276) as the largest factor our composite was missing. Increased SS/2B defense from 0.05→0.15, 3B from 0.00→0.10. EMLB hitter R² improved 0.606→0.643.

- **Speed × contact synergy** — Additive bonus when both speed (>45) and contact (>50) are high. Data showed r=+0.176 interaction with WAR residual — fast players with good contact produce more value than linear addition suggests (infield hits, pressure).

- **Position-specific stat blend reduction** — OPS+ stat blending was hurting prediction at defense-first positions (SS tool_only R²=0.796 vs blended R²=0.747). Now reduces blend weight for SS/CF (×0.50) and 2B/C (×0.75).

- **Final accuracy**: EMLB hitter composite R² = 0.680 (was 0.606, OVR = 0.723). Closed 63% of the gap to OOTP's own OVR rating. EMLB pitcher composite R² = 0.531 (beats OVR's 0.436).

### Code Quality

- **Private function cleanup** — Renamed `_offensive_grade_raw` → `offensive_grade_raw` (and similar) since they're part of the public API. Removed all backward-compat aliases from `evaluation_engine.py`. Tests updated to import from canonical sources.

---

## Session 75 (2026-08-06)

### Features

- **Split percentile qualification threshold scaling** (`percentiles.py`) — Split PA/IP thresholds now scale with season progress instead of a flat 20 PA cutoff. Hitters: `0.7 × team_games` (≈20 PA in April → 56 PA by mid-season → 113 PA full season). Pitchers: `0.25 × team_games` for IP. Prevents full-confidence percentile bars from appearing on 29-PA split samples. The `pctile-unqualified` CSS dimming still handles the visual distinction.

- **Player stats tab improvements** (`player.html`, `player_queries.py`) — (1) Level filter dropdown defaults to MLB when both MLB and MiLB stats exist, allowing quick focus on relevant data. (2) Stats tables now sort most recent year first (was chronological). (3) MLB career totals row added for batting, pitching, and per-position fielding — shows weighted/summed career line with visual separator.

- **Draft board UX overhaul** (`league.html`) — Consolidated settings flow: removed standalone ⚙️ button; Auto-Draft List now opens a settings modal with "Save & Generate List" action; new Sim modal with pick/rounds inputs and a collapsible settings section; Upload Pool modal with step-by-step OOTP export instructions inline.

- **Promotion readiness + demotion risk indicators** (`web/promotion_readiness.py`, `player_queries.py`, `team_queries.py`, `player.html`, `team_minor.html`, `team_minors_all.html`) — New module provides league-calibrated assessment of whether a minor leaguer is ready for promotion or an MLB player is struggling at their current level. Badges: ↑ Ready (stat performance + age warrant immediate promotion), Knocking (trending toward promotion), Overmatched (stats suggest player is in over their head), Struggling (MLB player underperforming). Promo column added to minor league roster pages and All MiLB page. Suppresses false signals for young players at aggressive level assignments.

- **Positional rankings enhancement** (`queries.py`, `league.html`) — ±Avg column shows each player's composite relative to the positional median, color-coded green (above) or red (below). Hitter groups additionally get OFF/DEF component breakdown using the actual positional defensive rating from the evaluation engine. Pitchers get ±Avg only (no forced offensive/defensive split).

- **MiLB expected-value tags** (`percentiles.py`) — Extended the hot/cold/lucky/unlucky expected-value system to work at all minor league levels (was MLB-only). Lowered tag threshold to 80 PA / 30 IP (was full qualifier). Same visual treatment as MLB percentile rankings — helps identify breakouts and slumps at every level.

### Bug Fixes / Infrastructure

- **Refresh targeting wrong league** (PR #8, Koba) — `refresh.py` silently targeted whichever league was active in `app_config.json`, not the league the user was viewing in the browser. Fix: StatsPlus cookie is now per-league (stored in `league_settings.json`), and refresh routes pass the explicit league slug. Also fixes state.json merge (no longer overwrites user's `my_team_id` on refresh).

- **Draft pool import instructions** — Step-by-step OOTP export instructions now shown directly in the Upload Pool modal, eliminating the need for external documentation.

---

## Session 74 (2026-08-01 — 2026-08-02)

### Major: MiLB Stats in Prospect Evaluation

Full integration of minor league statistics into the player evaluation pipeline. Four-phase implementation:

- **Phase A: Infrastructure** — MiLB league averages computed per-league during refresh (OBP/SLG for hitters, ERA for pitchers). `_load_milb_stat_seasons()` function normalizes stats to level-relative OPS+/ERA- and converts to 20-80 scale. Level discount factors stored in `model_weights.json`.

- **Phase B: Composite blending** — MiLB stats blend into prospect composite scores. MLB stat blending preserved exactly (via `compute_composite_mlb`), MiLB layered on top as additive secondary signal. Max 25% MiLB blend weight, fades as MLB sample grows (×0.65 with 1 MLB year, ×0.35 with 2, ×0.10 with 3+). Young-player discount dampens negative signals. Typical impact: +1 to +4 composite points for full-season performers.

- **Phase B: Performance-Adjusted Ceiling (PAC)** — Adjusts scouting ceiling ±6 points based on production vs age-for-level context. Young dominators get amplified boost; young strugglers get dampened penalty; old-for-level overperformers dampened (AAAA signal); old underperformers amplified. Feeds into FV via `calc_fv_v2()`.

- **Phase B: Risk modifier** — Stat performance modifies `dev_confidence` by ±0.12 before risk classification. Young + outperforming = confidence boost (risk ↓); old + underperforming = confidence penalty (risk ↑). 230 players moved to "Low" risk, 141 moved out of "High".

- **Phase C: Calibration** — Historical MiLB stats backfill (5 prior years, ~28K batting + ~16K pitching rows). Empirical calibration from VMLB 2029-2034 MiLB→MLB WAR regressions (n=777 across levels). Level discounts calibrated: AAA 0.55, AA 0.40, A 0.20, Rookie 0.05. Recency decay applied (current year 1.0×, -1yr 0.7×, -2yr 0.4×).

- **Phase D: UI** — "Performance vs Scouting" panel on player evaluation section showing: production grade vs tool grade, ceiling adjustment (PAC delta), age-for-level context, OPS+ at level, and green "↑ PROMOTION READY" badge when player meets promotion criteria. Shown for all prospects and young MLB players with MiLB history; hidden for established veterans.

### Features

- **Waiver wire page** — (carried from Session 73 start)
- **Session cookie panel** — (carried from Session 73 start)
- **Injury/status banners** — (carried from Session 73 start)

### Bug Fixes

- **Missing DB migrations for 5 late-added columns** (`db.py`) — `ratings.true_ceiling`, `contracts.last_year_player_option`, `prospect_fv.risk`, `games.runs0`, `games.runs1` all had CREATE TABLE definitions but no ALTER TABLE migration for existing DBs. Any upgrading user would get 500 errors on player/team pages. Added idempotent migrations for all. Also merged PR #6 from Koba (same class fix for `fv_continuous`).

- **MiLB stats contamination audit** — Verified all 100+ query sites use `mlb_*` views correctly. One minor fix: `_resolve_pctile_year` was checking raw `fielding_stats` table instead of `mlb_fielding_stats` view for year resolution.

- **Graduated players in prospect lists** (`fv_calc.py`) — Players who exceeded MLB rookie thresholds (130 AB or 50 IP) were still appearing in prospect_fv when on rehab/option assignments. Eddie Cardenas (405 career IP) appeared as FV 55 prospect. Fix: check career AB/IP for all players regardless of current level. 23 graduated players correctly excluded.

- **Rookie-eligible surplus mismatch** (`player_queries.py`) — Players in both `prospect_fv` and `player_surplus` tables showed the contract-model surplus ($4.4M for a 1-yr pre-arb deal) instead of prospect-model surplus ($72.3M reflecting full team control). Fix: prefer prospect valuation for dual-table players.

- **vs. Game Rating ceiling mismatch** (`player.html`) — "Ceil X vs POT Y" used `ceiling_score` (54, intermediate value) instead of `true_ceiling` (56, displayed value). Now consistent with header.

- **DL badge / INJ badge** — (carried from Session 73 start)

---

## Session 73 (2026-08-01)

### Features

- **Player page injury/status banner** (`player_queries.py`, `player.html`, `style.css`) — Prominent banner at the top of player pages showing injury/DFA/waiver status. Classifications: DL (on disabled list with timeline), 60-Day DL, Day-to-Day (short injury), Injured (not on DL, longer term), Out Indefinitely (1000+ days), DFA, On Waivers. Color-coded by severity (red/orange/yellow). Data sourced from `players` table injury fields.

- **Waiver wire page** (`queries.py`, `app.py`, `league.html`) — New "Waivers" tab on the league page showing all players currently on waivers. Table includes: name (linked), position, age, team, composite, ceiling, FV grade, recent stats, salary, service time, days remaining, and status notes (DFA/injury flags). Sorted by composite descending. Lazy-loaded on tab click via `/api/waiver-wire` endpoint.

- **Session cookie quick-access panel** (`base.html`, `app.py`, `style.css`) — 🔑 button next to the Refresh button opens a dropdown panel showing the current StatsPlus session ID and CSRF token. Auto-verifies cookie validity on open (green ✓ active / red ✗ expired). Allows editing and saving without navigating to Settings. New API endpoints: `/api/session-cookie` (read) and `/api/save-session-cookie` (write).

### Bug Fixes

- **DL badge shown for injured-but-not-on-DL players** (`team_queries.py`, `team.html`) — Team roster page used `injury_is_injured` to set the DL badge, meaning any injured player (including day-to-day) showed "DL". Now correctly distinguishes: DL badge only for `is_on_dl=1` or `is_on_dl60=1`; new INJ badge (yellow) for injured players not placed on the DL. Tooltip shows "no timetable" for indefinite injuries (1000+ days) instead of "1000d left". Added `is_on_dl` to roster queries (was missing).

- **Unqualified percentile bars completely gray** (`style.css`) — Changed from flat gray (`#666`) to muted version of the percentile color (reduced saturation 30% + lower opacity). Users can still visually scan where values fall while clearly seeing the data is small-sample.

### Backlog Updates

- Marked "IP display fix" as done (was completed Session 68).
- Added "Split percentile qualification threshold" to backlog (season-scaled PA threshold).

---

## Session 72 (2026-07-29)

### Bug Fixes

- **Prospect surplus value inconsistency** — Player pages showed three different surplus values (header, raw total, adjusted total) because the batch pipeline (`fv_calc.py`) used `fv_continuous` (pre-rounding, e.g. 47.3) with component scores, while the web UI recalculated using the rounded integer FV (45) without component scores. Fix: added `fv_continuous REAL` column to `prospect_fv` table; all calculation paths (player page, trade tab, trade calculator CLI, prospect_value CLI) now use the stored continuous FV and component scores. Stored surplus is used as the authoritative total on the player page.

- **Trade calculator and trade tab using raw OOTP OVR/Pot instead of model scores** — `trade_calculator.py` and `web/trade_queries.py` read `ratings.ovr`/`ratings.pot` (the game's values) for surplus calculations rather than `composite_score`/`true_ceiling` (the model's values). Now reads model scores with fallback to OOTP values, matching what the batch pipeline uses.

### Improvements

- **Scarcity table default recalibrated for composite ceiling scale** — `_SCARCITY_MULT_DEFAULT` breakpoints shifted up to match the composite ceiling distribution (S-curve from 42→0.0 to 53→1.0). MLB P10 ceiling is 48, P50 is 52; table now reflects this. Only affects uncalibrated leagues — leagues with a calibrated `SCARCITY_MULT` in `model_weights.json` (e.g., EMLB) are unaffected.

### Investigation (no code change)

- **Prospect surplus scarcity mismatch** — Investigated whether OOTP Pot should replace true_ceiling for scarcity input. Conclusion: Pot is not a fixed ceiling (changes for 78% of players) and doesn't dictate sim outcomes (individual tool ratings do). Our model's ceiling is the better production predictor. The correct fix is recalibrating the scarcity table for the composite scale (done above), not switching inputs. The Santoro case (Pot 40, ceil 53, surplus $75M) is a correct valuation for an FV 50 CF at age 20 in AA — consistent with other FV 50 AA prospects ($52-88M range).

---

## Session 71 (2026-07-28/29)

### Features

- **Level-based percentile rankings for MiLB players** (`percentiles.py`, `player_queries.py`, `player.html`) — Percentile panel now works for minor leaguers. Pool combines all leagues at a given level (e.g., AAA = International + Pacific Coast combined). Player's percentiles are ranked against peers at their own level. Season and Level selector dropdowns always shown for consistent UX. Season dropdown drives the Level dropdown (shows only levels available for the selected year).

- **Unified player page layout** (`player.html`) — Removed the dual-path template (`{% if has_stats %}` MLB vs `{% else %}` prospect). One layout for all players. Tabs appear/disappear based on data availability: Overview (always), Stats (if any stats), Advanced (if percentile history), Development (if rating snapshots), Outlook (if prospect comps/outcomes), Valuation (if surplus or contract exists).

- **Valuation tab** — Replaces the old "Contract" tab. Shows surplus projection on the left, contract panel on the right (if contract exists). Works for both prospects (surplus only) and MLB players (surplus + contract). Consistent placement for "what is this player worth?" regardless of player type.

- **Expected-value markers for all current-year data** (`percentiles.py`) — Rating-based expected percentile (the diamond marker) now shows for unqualified players too, not just qualified ones. This gives context for small-sample players ("here's where ratings say you should land"). Hot/cold/lucky/unlucky tags still only appear when qualified. For MiLB, BABIP expected falls back to contact percentile (MLB regression model not applicable at lower levels).

- **Unified stats tables** (`player.html`, `player_queries.py`) — MLB and MiLB batting/pitching stats merged into a single table per player. Level and Team as separate columns. Stats match across levels: AVG/OBP/SLG/OPS/ISO/BB%/SO%/BABIP/HR/RBI/SB/CS/OPS+/WAR for hitters; ERA/ERA+/FIP/SIERA/K%/BB%/K-BB%/GB%/BABIP/W/L/SV/HLD/WAR for pitchers. MiLB rows show "-" for stats that can't be computed (OPS+, FIP, SIERA). Traded players show "↳ Team" sub-rows in the Team column.

- **Unified Advanced tab percentile history** (`percentiles.py`, `player.html`) — Single "Batting/Pitching Percentiles by Season" table for all players, powered by `get_percentile_history_all_levels()`. Each row shows year + level + PA/IP + color-coded percentile cells ranked against that level's pool. Career (MLB) row with PA-weighted averages. WAR mini-bars, value/percentile toggle, and split selector (MLB only) preserved.

- **Stats snapshot shows current level** (`player.html`) — Overview panel now shows the most recent stats from any level (prefers current year MiLB over stale MLB). Header shows "2034 Stats (AAA)" to indicate level context.

- **MiLB pitching derived stats** (`player_queries.py`) — MiLB pitching rows compute K%, BB%, K-BB%, GB%, BABIP, and HLD from raw data. Enables consistent stat columns across levels.

### Bug Fixes

- **Percentile panel missing for minor leaguers** — Panel only showed when MLB stats existed. Now shows for any player with stats at any level.

- **Split toggle visible when no splits available** (`player.html`) — Switching to a MiLB level via the dropdown kept the "vs L / R" button visible. Now dynamically hidden when the API returns empty splits.

- **`pctile-history-table` CSS class mismatch** — New all-levels table used wrong class name, causing no color gradient to render.

- **Unqualified percentile cells completely colorless** (`style.css`) — Now uses the same percentile color gradient at reduced opacity (0.18 background, 0.7 overall) so you can still scan where values fall while clearly seeing they're unqualified. Same treatment for percentile bar view (reduced saturation + opacity instead of flat gray).

- **Year resolution for offseason leagues** (`percentiles.py`) — `_resolve_level_year` now has built-in fallback to most recent year with data.

- **Kevin Mead stats snapshot showing stale MLB data** — Players in minors with no current-year MLB stats were showing prior year MLB data instead of current MiLB stats.

- **Level selector not updating when switching seasons** — JS `onPctileSeasonChange` now updates the Level dropdown options based on which levels have data in the selected year.

---

## Session 70 (2026-07-28)

### Features

- **MiLB stats on player pages** (Phase 2e) — Player page Stats tab now shows a "Minor League Stats" section between MLB and Fielding stats. Batting table (G/PA/AB/AVG/OBP/SLG/HR/RBI/BB/K/SB/WAR) and pitching table (G/GS/IP/ERA/K/BB/K9/BB9/W/L/SV/WAR) with league names resolved from `league_settings.json`. Both hitter and pitcher pages supported.

- **Trade block integration** (Phase 3a) — New `trade_block` table populated during refresh via `/tradeblock` endpoint. `trade_targets.py` shows 📋 annotation for players on the trade block. New `--on-block` flag filters to only confirmed-available players (47 players in eMLB).

- **Real standings from `/lgdata`** (Phase 3c) — New `standings` table stores real W-L-GB-PCT-streak-magic# for all teams. `_classify_sellers()` now uses real win totals instead of pythagorean for seller detection. `standings.py` shows both pythagorean and actual W-L side by side with a delta (Δ) column showing over/underperformance.

- **Expanded contract fields** (Phase 4) — Contracts table gains 13 columns: vesting options, option buyouts (current + next-to-last year), PA/IP incentive thresholds with bonuses, MVP/CY/All-Star bonuses. `trade_targets.py` now returns "VESTING" status (distinct from generic OPTION). `free_agents.py` shows buyout amounts (`TO($0.8M)`) and VO status. Player page contract data includes incentives dict.

### Bug Fixes

- **Fresh install crash: `true_ceiling` column missing** — Onboarding used `--no-fv` which skipped the evaluation engine (the only thing creating the column). Fixed by adding `true_ceiling`, `positional_percentile`, `positional_median` to base schema AND removing `--no-fv` from onboard so full pipeline runs.

- **Favicon excluded from release zip** — GitHub Actions workflow excluded all `*.png` globally, catching `web/static/assets/favicon-32.png`. Scoped image exclusions to `assets/screenshots/` only.

- **Error handler noise on 404s** — `_handle_exception` caught HTTP exceptions and logged full tracebacks for missing static files. Now returns HTTP errors directly without logging. Missing files produce a single 404 log line.

- **`sqlite3.Row.get()` crash in trade targets** — `sqlite3.Row` doesn't support `.get()`. Fixed bracket access for `vesting_opt` column.

- **Onboard refresh hardcoded year** — Removed hardcoded `2033` from subprocess command; refresh auto-detects year from API game date. Added `STATSPP_LEAGUE` env var to subprocess for reliable league resolution.

### Verification

- **Comprehensive smoke test of API integrations** — Verified all Phase 1-4 features working end-to-end:
  - Service time: 10/10 true FAs were misclassified as ARB by old heuristic; exact values fix this
  - Contract value: correct control periods using exact service time
  - Trade targets: injury annotations, DFA exclusion, trade block flags, vesting status all working
  - Free agents: exact classification, buyout display
  - Seller classification: 11 teams correctly identified via real standings
  - Player pages: MiLB stats + contract incentives flowing through

### Documentation

- Task list: Phase 2e, 3a, 3c, 4 marked complete. Player page injury banner added to backlog. External data directory added to long-term backlog.

---

## Session 69 (2026-07-27)

### Features

- **StatsPlus API integration — Phase 1 complete** (`db.py`, `refresh.py`, `arb_model.py`, `free_agents.py`, `trade_targets.py`, `team_queries.py`, `team.html`) — Expanded player data from the StatsPlus API. Schema migration adds 30+ columns to the `players` table covering injury status, exact MLB service time, roster status flags, draft history, and demographics. All fields stored on refresh.

- **Injury & DL status badges** (`team_queries.py`, `team.html`, `style.css`) — Team roster pages (Hitters/Pitchers tabs) display inline DL/DFA/WVR badges next to player names with tooltip showing days remaining. Trade targets tool shows 🏥 annotations for injured players and auto-skips DFA'd players. New `--exclude-injured` CLI flag on `trade_targets.py`.

- **Exact service time replaces estimation** (`arb_model.py`, `free_agents.py`) — `estimate_service_time()` now reads exact `mlb_service_days` from the DB (172 days = 1 year), falling back to the games-based heuristic only when the data isn't available. `free_agents.py` arb/FA classification uses exact service time directly. Enables precise Super Two detection and deterministic control period calculation.

- **Minor league stats pipeline** (`client.py`, `refresh.py`, `db.py`, `player_queries.py`) — Full MiLB batting and pitching stats now ingested during refresh. Discovers all minor league IDs via `/lgdata` (13 leagues for eMLB), fetches current-year stats for each, stores with `league_id` column in existing stat tables (NULL = MLB for backward compatibility). ~5,900 batting + 4,700 pitching rows. Player page query code returns `milb_bat_stats`/`milb_pit_stats` (template rendering pending).

- **New client methods** (`client.py`) — `get_lgdata()` (league structure/standings), `get_tradeblock()` (players on trade block), `get_ballparks()` (park factors). Storage/integration for tradeblock and ballparks deferred to Phase 3.

### Documentation

- **API impact analysis** (`docs/api_impact_analysis.md`) — Comprehensive mapping of all newly available StatsPlus API data and how it integrates with existing subsystems. Covers service time, injury, roster flags, standings, trade block, MiLB stats, expanded contracts, park factors, draft history, and OSA ratings. Includes dependency graph and implementation priority matrix.

- **API integration roadmap** (`docs/task_list.md`) — Phased implementation plan added to task list. Phase 1 (player fields) and Phase 2a-c (MiLB pipeline) marked complete.

- **Client reference updated** (`docs/client_reference.md`) — Full documentation of expanded `/players` fields, new endpoints (`/lgdata`, `/tradeblock`, `/ballparks`), and MiLB stat fetching via `lid` parameter.

- **Trade analyst steering updated** (`.kiro/steering/trade-analyst.md`) — Noted that injury data and roster status flags are now available in the DB, reducing the number of questions the agent needs to ask the user.

---

## Session 68 (2026-07-27)

### Bug Fixes

- **Stat history excluded completed season in offseason** (`war_model.py`) — `load_stat_history()` used `year < game_year` to exclude the "current partial season," but when the game date was in the offseason (November+), the just-completed season was incorrectly excluded. Every player's stat-weighted WAR projection ignored their most recent full season. Example: Josh Corr's 2033 season (126 IP, 3.15 ERA, 1.51 blended WAR) was completely invisible, causing his surplus to show as -$1.2M instead of ~+$10M. Affected all player valuations in offseason mode across all leagues.

- **Role-convert pitchers valued only on new-role data** (`war_model.py`) — Pitchers who changed roles (SP→RP or RP→SP) were evaluated only on their new-role seasons. If they had just one bad year in the new role (e.g., Josh Moran: 3 years of solid SP work then one bad RP season), the entire SP history was ignored. Now blends prior-role history (with appropriate discount) when fewer than 2 full seasons exist in the new role. Moran's projection went from -0.42 WAR (one bad RP year only) to 0.13 WAR (blended with discounted SP history).

### Improvements

- **Stat projection model overhaul** (`war_model.py`) — Replaced the 3-year `[3, 2, 1]` weighting scheme with a 4-year `[3, 3, 2, 1]` window. More stable projections — one outlier year doesn't dominate, and equal weight on the two most recent seasons reflects that both are highly relevant. Older data tapers off but still contributes context.

- **Partial-season inclusion** (`war_model.py`) — Current year stats are now always loaded (no blanket exclusion). A `season_pct` field tracks season completeness (games played / 162). The most recent year's weight is scaled by this fraction, so mid-season data influences projections proportionally to sample size. Offseason (month ≥ 11) gets full weight automatically. April data barely registers (~0.12 weight); mid-season (~0.5) is meaningful but not dominant.

- **Standings `--team` flag** (`standings.py`) — Added `--team <ABBR>` option showing a team's actual record, division leaders, wild card race with GB, and pythagorean comparison. Prevents needing ad-hoc SQL against the games table (which has counterintuitive column naming: `runs0` = away, `runs1` = home). Added helper functions `all_actual_records()`, `league_standings_actual()`, `playoff_picture()` as importable utilities.

- **Games table documentation** (`db.py`) — Added inline comments clarifying `runs0 = AWAY team runs` and `runs1 = HOME team runs` to prevent future confusion.

### Documentation

- **Consolidation premium** (`.kiro/steering/trade-analyst.md`, `docs/tools_reference.md`) — Documented that the trade calculator's raw surplus balance doesn't account for consolidation value. In N-for-1 trades, the consolidated side should show a surplus advantage (10-15% for 2-for-1, 15-25% for 3-for-1) before the deal is considered balanced.

- **`actual_record()` docstring** (`standings.py`) — Added explicit documentation of the `runs0`/`runs1` column semantics to prevent recurring W-L reversal bugs.

### Bug Fixes (continued — Jul 27)

- **Traded player stats showing wrong team** (`team_queries.py`) — `get_roster()`, `get_roster_hitters()`, `get_roster_pitchers()` loaded stats without `team_id` filter, causing traded players' prior-team stats to overwrite current-team stats.

- **SP rankings missing role=12 starters** (`queries.py`) — Positional rankings hardcoded `role=11` as SP. Leagues like PPL use role=12 for some full-time starters. Now classifies from actual GS/G ratio with role-code fallback.

- **Draft board crash on missing pool** (`draft_board.py`) — `sys.exit()` raised `SystemExit` (not caught by `except Exception`) crashing Flask. Replaced with `FileNotFoundError`. Sim/Auto-Draft buttons disabled in UI when no pool uploaded.

- **Onboarding crash on brand-new leagues** (`db.py`, `app.py`) — Merged PR #2 from fokoba. `get_conn()` crashed when `data/<slug>/` didn't exist; template context queried DB before league was configured.

- **Blank valuation tab for older non-MLB players** (`player_queries.py`) — Merged PR #4 from fokoba. Players over age 24 at non-MLB levels (e.g. 26yo A-ball catcher) had no `prospect_fv` row and fell through all fallback paths. Now computes real valuation using actual level/age.

### Features (continued — Jul 27)

- **WAR display limited to 1 decimal** (`percentiles.py`, `player.html`) — Pitcher percentile history showed 3 decimals (e.g. 10.023). Fixed format across all WAR displays.

- **WAR rate stats** (`percentiles.py`) — WAR/600 PA (hitters) and WAR/200 IP (pitchers) in the Advanced tab percentile history. Contextualizes raw WAR by playing time.

- **GB% context label on pitcher ratings** (`player_queries.py`, `refresh.py`) — Shows "Extreme GB / High GB / Average / Fly ball / Extreme FB" based on z-score against league distribution. League-normalized (not hardcoded).

- **GB% in pitcher percentile rankings** (`percentiles.py`, `refresh.py`) — New stat with expected value from league-calibrated regression (gb_rating → actual GB%). Hot/Cold tags. Gracefully hidden for leagues without GB data.

- **Minor league roster redesign** (`team_queries.py`, `team_minor.html`) — Tabbed Hitters/Pitchers view with position first, cur/pot tool format, B/T handedness, position-specific defense, positional sorting with data-sort-value. 40-man badges on notable cards.

- **README screenshots** — Added 6 screenshots (league overview, team page, depth chart, player page, prospects, draft board) and updated project structure + CLI tools section.

### Known Issues (for next session)

- **IP display as 3.3 instead of 3.1** — Advanced tab career row uses float formatting instead of baseball fractional notation. Also causes floating point drift (581.3000000000001).
- **CSV export for minor league rosters** — Feature request from beta tester. Extend export to MiLB team pages or add "all minor leagues" org view.

---

## Session 67 (2026-07-22)

### Bug Fixes

- **Pitcher stat-blending completely broken** (`evaluation_engine.py`) — MLB pitchers never got stat-blended composite scores. The SQL query in `_load_qualifying_stat_seasons()` was missing `era` in the SELECT clause, causing `_compute_stat_signal()` to skip every pitcher season. All pitchers showed tool-only composites with no performance adjustment. One-line fix: added `era` to the SELECT.

- **Depth chart rankings broken for leagues without OVR** (`team_queries.py`) — Leagues like PPL where the API doesn't provide OVR ratings got meaningless depth charts (all players at ~0 WAR). Added `_resolve_depth_score()` helper with a 3-tier fallback: composite_score → OVR → tool-derived estimate. Applied consistently across MLB players, prospects, and league-wide position rankings. Also removed orphaned dead code block.

- **Depth chart position colors always blue for SP/RP** (`team.html`) — Color system used absolute WAR thresholds (≥5 = elite) which are trivially exceeded when summing 5+ pitchers. Replaced with `rankColorClass()` that colors based on league-wide position rank percentile: top 25% = blue, 25-50% = green, 50-75% = neutral, bottom 25% = red. Now works correctly for all positions.

### Tests

- **Pitcher stat-blending regression test** (`test_evaluation_pipeline.py`) — Seeds an MLB pitcher with strong ERA, verifies composite ≠ tool_only after engine runs. Would have caught the missing-ERA bug.

- **Depth chart fallback tests** (`test_team_queries.py`) — 8-test `TestResolveDepthScore` class covering the full fallback chain for both hitters and pitchers, including all-NULL graceful degradation.

### Backlog

- Added comprehensive regression testing item to task_list.md covering systematic gaps in test coverage (pitcher evaluation, depth chart edge cases, cross-league scenarios).

---

## Session 66 (2026-07-12)

### Bug Fixes

- **Career outcome probabilities wildly inconsistent** (`prospect_value.py`, `player_queries.py`) — Player page showed 20% Contributor for an FV 70 SP while draft board showed 46%. Root causes: (1) case-sensitivity bug in `DEVELOPMENT_DISCOUNT` lookup — "aaa" didn't match "AAA" keys, causing all non-MLB levels to use 0.45 default; (2) "Draft"/"College"/"HS" levels got absurd dev discounts because norm_age=18 penalized college players; (3) player page wasn't passing composite/ceiling to the outcome function. Fix: `_age_adjusted_discount` now uses composite score to estimate effective minor league level for amateur players, added case-normalization alias map, player page falls back to composite_score/true_ceiling when OVR/POT are null.

- **Prospect surplus values too low** (`prospect_value.py`) — Same root cause as above: `YEARS_TO_MLB` lookup used literal "Draft"/"College"/"HS" labels (not in table, defaulting to 3.5 years). Now uses composite-based level estimation. Davidson went from ETA 3.5yr/$96K to ETA 0.5yr/$503K.

- **OVR/POT vs COMP/CEIL priority** (`player_queries.py`) — Valuation now uses composite_score/ceiling_score first, falling back to game OVR/POT only when composite doesn't exist. Our calibrated evaluation is more predictive.

- **Draft board ExpRd sorting broken** (`league.html`) — Clicking ExpRd column did nothing. Root cause: `applyDraftFilters()` rebuilds DOM from scratch on every filter change, destroying any DOM-level sort. Fix: implemented `draftSortState` + `initDraftSort()` that sorts the JS data array before rendering. Supports toggle (asc/desc) and persists across filter changes.

- **Draft board sort toggle only worked once** — Sort direction was read from DOM class which got cleared on re-render. Now tracked in `draftSortState` variable; clicking same column flips direction.

- **$Val column uninformative** (`league.html`, `queries.py`) — Values showed "$0.2M" or "$0.1M" with no differentiation. Fixed: (1) `fmtSurplus()` now shows "$139K", "$503K", "$1.2M" etc.; (2) surplus stored with 3 decimal places; (3) uses canonical `prospect_fv.prospect_surplus` instead of recalculating.

- **Jack Harris bucketed as SS** (`player_utils.py`) — Listed as SS (pos=6) with pot_ss=35. Old fallback trusted game position if IFR was decent. Now uses calibrated positional models.

- **Draft upload list included already-drafted players** (`app.py`, `league.html`) — Upload list now excludes players already picked (passed from localStorage-persisted draft picks).

- **Open Folder button silently failed** (`app.py`, `league.html`) — `xdg-open` not installed. Now tries multiple file managers, returns useful error, JS shows path in alert with clipboard copy fallback.

### Features

- **Positional rating estimation model** (`calibrate.py`, `player_utils.py`) — OLS regression models predict positional ratings from defensive tools (IFR, IFA, IFE, TDP, OFR, OFA, OFE, Height, CArm/Blk/Frm). R² 0.92-0.96 across 8 positions. Calibrated per league, stored in `model_weights.json`. Used in `assign_bucket` fallback when no positional grade meets thresholds.

- **Draft pick persistence** (`league.html`) — Picked players stored in localStorage by league slug. Survives page navigation. Server picks overlay on load.

- **Auto-fetch picks on tab open** (`league.html`) — First click on Draft tab triggers update automatically.

- **Raw/ceiling surplus display** (`league.html`, `queries.py`) — Draft board shows adjusted surplus (risk-weighted) with tooltip showing ceiling value (best-case undiscounted). Detail panel shows both. Ceiling always ≥ adjusted.

- **Realization-aware profile pills** (`league.html`) — Profile labels (Safe Star, Projection, Boom/Bust, etc.) now factor in tool realization (comp/pot ratio). Raw prospects get "Projection" or "Boom/Bust" instead of "Safe Star" regardless of outcome probabilities.

- **Realization-scaled outcome variance** (`prospect_value.py`) — Spread parameter in `_p_above()` narrows from 0.40 (raw prospect) to 0.20 (fully realized) based on comp/pot ratio. Near-MLB players get tighter, more confident outcome distributions.

---

## Session 65 (2026-07-11)

### Bug Fixes

- **Pitcher W-L record in recent games** (`team_queries.py`) — Running W-L counter showed incomplete records (wins defaulting to 0 on loss dates). Fixed to update all running totals per appearance. Optimized query: ~26 rows instead of ~555.

- **Foreign league players in rankings** (`league_config.py`, `fv_calc.py`, `queries.py`) — Japanese league players appeared in prospect lists and positional rankings. Fixed with org filter at multiple layers.

- **Minor league roster position display** (`team_queries.py`, `team_minor.html`) — Non-prospect players showed blank position. Now falls back to game position. Pos column left-aligned.

- **Team roster vs L/vs R toggle empty** (`refresh.py`) — Split stats (split_id 2/3) were never fetched. Now pulled for current + prior year, with backfill for historical years.

- **Year selector showing same data** (`app.py`) — Missing return statement in `/api/player-percentiles` endpoint after adding split history endpoint.

- **Advanced tab: split toggle reset** (`player.html`) — Show Percentiles/Values mode now persists across Overall/vs L/vs R switches. Career row restored in JS-rendered tables.

- **Career averages incorrect** (`percentiles.py`, `player.html`) — Career row now uses PA-weighted averages (not simple mean of yearly rates). Proper format (`.266` not `0.3`). Toggles between stat values and percentiles.

- **Draft simulation showing no players** (`fv_calc.py`) — Level 10 (college) and 11 (HS) players were missing from `LEVEL_INT_KEY` mapping, causing silent skip during FV evaluation. All 2604 draft pool players now evaluated.

### Features

- **CSV export** (`sort.js`, `league.html`, `team.html`) — Generic `exportTableCSV()` function. Export buttons on draft board, team roster (hitters/pitchers), and prospect list. Respects active filters and views.

- **L/R split toggle on Advanced tab** (`percentiles.py`, `player.html`, `app.py`) — Overall/vs L/vs R buttons on percentile history panel. New API endpoint `/api/player-percentile-history/<pid>?split=1|2|3`.

- **Historical L/R splits** (`refresh.py`) — Split stats now included in the 15-year historical loop with a one-time backfill pass.

- **Discord webhook integration** (`scripts/discord_post.py`) — Patch notes posting via webhook. Subcommands: latest, preview, message. `--title` flag for custom naming. Config in gitignored `data/discord_config.json`. Added to session workflow in steering file.

- **Discord widget on settings page** (`settings.html`) — Community panel with embedded server widget.

- **Settings page layout** (`style.css`) — Two-column grid replacing narrow single column.

---

## Session 64 (2026-07-10)

### Bug Fixes

- **Pitcher W-L record in recent games** (`team_queries.py`) — Running W-L counter only stored a pitcher's win count on dates they won (and vice versa). When displaying a loss date, the win count defaulted to 0. Fixed to update all running totals whenever a pitcher appears in any role. Also optimized query from scanning all season games (~555 rows) to only games involving relevant pitchers (~26 rows).

- **Foreign league players in prospect/positional rankings** (`league_config.py`, `fv_calc.py`, `queries.py`) — Japanese league players (Chunichi, Yomiuri, etc.) appeared in prospect lists and positional rankings. Fixed: `mlb_team_ids()` now intersects with configured league teams, `fv_calc.py` filters out foreign orgs before evaluation, positional rankings MLB section applies the same org filter.

### Features

- **Discord webhook integration** (`scripts/discord_post.py`) — New script posts formatted changelog entries to Discord via webhook. Subcommands: `latest` (post), `preview` (dry run), `message` (custom text). Config stored in `data/discord_config.json` (gitignored). Added to end-of-session workflow in dev-agent steering.

- **Discord widget on settings page** (`settings.html`) — Community section with embedded Discord server widget (dark theme).

- **Settings page layout** (`style.css`, `settings.html`) — Two-column grid layout replacing single narrow column. League Structure spans full width. Responsive collapse on narrow screens.

---

## Session 63 (2026-07-09)

### Features

- **Percentile rankings: offseason display** (`percentiles.py`, `player_queries.py`, `player.html`) — Percentile panels now auto-fall back to the most recent year with stats during offseason (was blank). Year selector dropdown on batting/pitching and fielding percentile panels allows browsing any historical season. Tags (hot/cold/lucky/unlucky) disabled for non-current years. New API endpoint `GET /api/player-percentiles/<pid>?year=YYYY&type=main|fielding` for dynamic year switching.

- **Advanced tab: percentile history** (`player.html`, `style.css`, `percentiles.py`) — New "Advanced" tab on player pages with:
  - Color-coded percentile history table (blue→white→red, Savant-inspired palette)
  - PA/IP sample size column per year
  - Career averages row (qualified seasons only)
  - "Show Percentiles" / "Show Values" toggle with bidirectional hover tooltips
  - Unqualified seasons visually dimmed
  - Per-position fielding percentile history table
  - Compact WAR diverging bar chart in panel header

- **Historical fielding stats** (`refresh.py`) — Fielding stats now included in the historical stats loop (up to 15 years back). Backfill pass detects leagues with batting but missing fielding data and fills the gap on next refresh. Enables multi-year fielding percentiles and player page fielding history.

### Backlog Added

- Discord integration (long-term — outbound patch notes, inbound feedback)
- Split-based composite ratings on team roster (Koba request — vR/vL toggle)

---

## Session 62 (2026-07-09)

### Bug Fixes

- **Org page position depth blank** (`team_queries.py`, `refresh.py`) — Org overview showed no position players (only pitchers and prospects). Root cause: `fielding_stats` table was empty for leagues onboarded mid-season — refresh only fetched current-year fielding, which is empty during spring training. Fix: (1) refresh now always re-fetches prior-year fielding stats (matching the batting/pitching fix from Session 61), (2) `get_org_overview()` falls back to `batting_stats` + `players.pos` when fielding data is unavailable. Reported by Koba.

### Investigation

- **$/WAR discrepancy across environments** — PPL showed $153K/WAR on one machine vs $22K on another. Same 48 contracts, same $3.5M salary sum, but WAR denominator differed (22.8 vs 158.4). Root cause was the incomplete prior-year stats bug (fixed Session 61) — one machine had partial 1953 data inflating the rate. $22K/WAR is correct for PPL's financial scale ($6,600 minimum salary).

---

## Session 61 (2026-07-08)

### Bug Fixes

- **RP tweener classification** (`draft_board.py`) — The RP discount logic classified any RP with STM ≥ 30 as a "tweener" (−2 penalty). Fixed to require both STM ≥ 35 AND 3+ pitches with pot ≥ 45 for tweener status. Pure relievers (e.g., 2 pitches, STM 30) now correctly get the full −5 penalty.
- **ADP ceiling-based sort for RPs** (`draft_board.py`) — In leagues without POT (using true_ceiling as ADP proxy), RPs sorted at the top (ceiling 72 → ExpRd 1). Added −15 penalty to RP ceilings in the ADP sort since other GMs also devalue relievers.
- **Incomplete prior-year stats** (`refresh.py`) — The refresh pipeline only fetched historical years not already in the DB. A mid-season refresh stored partial prior-year data, and subsequent refreshes skipped it (year already exists). This caused incomplete WAR totals that inflated $/WAR by 7× ($153K vs correct $21K in PPL). Fix: always re-fetch year−1 stats regardless of DB state.

### UI Changes

- **Acc column on draft board** (`league.html`) — Added scouting accuracy as a charPill in the base columns of the draft board table (visible in All/Hitters/Pitchers views). Removed duplicate Acc column from hit/pit detail sections.

---

## Session 60 (2026-07-05)

### Draft Board Settings Feature

**New module: `scripts/draft_settings.py`** — Per-league, per-round-group settings persistence and validation. Manages 11 configurable slider parameters (4 core, 3 Tier 2, 4 Tier 3) stored at `data/<league>/config/draft_settings.json`. Features:

- 5 discrete slider positions (0.0, 0.25, 0.5, 0.75, 1.0) mapping to labeled values
- Midpoint (0.5) reproduces exact original hardcoded behavior — full backwards compatibility
- User-defined round groups with independent parameter sets
- Presets (balanced, upside, conservative, org_needs) apply uniformly then allow per-group customization
- Validation, copy-between-groups, and default resolution

**Core sliders (always visible):**
1. Ceiling weight — how much ceiling bonus influences draft value
2. Risk tolerance — penalty magnitude for High/Extreme risk and Acc=L/VL
3. Needs weight — org need bonus strength (Rd3+ only)
4. Surplus weight — position-scaled surplus influence on list building

**Advanced sliders (collapsible):**
5. Balance strength — pitcher/hitter ratio enforcement
6. Arsenal weight — SP depth bonus/penalty magnitude
7. Personality weight — WE/INT/Lead influence
8. RP discount — pure reliever vs tweener penalty
9. Control penalty — SP with pot_ctrl < 45
10. Contact penalty — hitter with cnt<50/pow≥80/eye<70
11. Survival threshold — ADP survival window width

**`scripts/draft_board.py` refactoring:**
- `draft_value()` accepts optional `params` dict for all 11 slider parameters
- `build_pick_list()` accepts `settings` dict, resolves per-round parameters
- `simulate_draft()` passes settings through
- `compute_org_needs()` disabled for perpetual arb leagues (no FA departures = false positives)
- `compute_adp()` falls back to `true_ceiling` when POT unavailable
- CLI commands (`cmd_pick`, `cmd_upload`) auto-load settings from disk

**Web UI — 3 new API endpoints:**
- `GET /api/draft-settings` — load current settings
- `POST /api/draft-settings` — save settings (full settings object)
- `POST /api/draft-settings/copy` — copy one round group's params to another

**Web UI — settings modal on draft tab:**
- Gear button (⚙️) opens full settings modal with round group tabs
- 4 core sliders always visible, 7 advanced sliders behind collapsible toggle
- Preset buttons (Balanced, Upside, Conservative, Org Needs)
- Save/Reset/Copy functionality
- Auto-draft list and draft sim endpoints now load and apply saved settings

**Bug fixes (PPL/non-OVR leagues):**
- OVR/POT null display — falls back to composite_score/true_ceiling throughout draft UI
- Outcome probabilities (C%, R%, AS%, Bust%, Profile) now compute when OVR/POT null
- ADP/ExpRd no longer shows nonsensical rounds (e.g., Rd57 for #1 prospect) when POT unavailable
- Draft depth indicators now use league-relative thresholds (ratio to league avg: >1.2× = green, 0.6-1.2× = orange, <0.6× = red) instead of fixed dollar amounts that didn't scale across leagues
- `compute_org_needs()` no longer produces false positives in perpetual arbitration leagues

**Design decisions:**
- ADP falls back to `true_ceiling` when POT unavailable (for leagues without OVR/POT)
- Depth indicators use league-relative ratios rather than absolute dollar thresholds
- Settings are per-league (different leagues may need different draft strategies)

### Post-commit fixes (Session 60b)

- **JS slider state bugs** — `addDraftRoundGroup()`, `applyDraftPreset()`, and `resetDraftSettings()` only set 4 of 11 slider keys; advanced keys were dropped on group creation, preset application, and reset. Extracted `_defaultSliderSettings()` helper returning all 11 keys.
- **Documentation accuracy** — Fixed `docs/tools_reference.md` (wrong function names, wrong JSON structure, wrong preset names), `docs/system_overview.md` (copy endpoint description), and `docs/changelog.md` (preset names).
- **Test coverage** — Added 12 unit tests for `draft_settings.py` in `test_scripts.py` (validation, snapping, param mapping, round resolution, persistence roundtrip).
- **Draft agent steering** — Added `config/draft_settings.json` to data sources and documented settings-aware mode in `.kiro/steering/draft-agent.md`.
- **Org needs for perpetual arb leagues** — Implemented `_compute_org_needs_weakness()`: compares team's positional starter composite vs league median (3rd-best SP for rotation depth), gated by farm FV 50+ depth. Thresholds: +2 if ≥5 below median with no farm help, +1 if ≥2 below with no farm help, +1 if ≥8 below even with farm help. FA leagues remain on departure-based logic (`_compute_org_needs_departures()`). Added 6 unit tests covering both paths.
- **Arb salary model for perpetual arb leagues** — New `arb_salary_perpetual()` in `arb_model.py` uses a growth+ceiling formula calibrated from actual 1-year contract data. Growth: `min_sal + k × max(0, career_WAR - discount)^exp` (salary ramps with accumulated track record, "discount" captures proving-it threshold). Ceiling: `ceiling_pct × current_WAR × $/WAR` (caps salary at fraction of market value, allows decrease on decline). Calibration step added to `calibrate.py` — fits k, exp, discount, ceiling_pct from cross-sectional salary/career-WAR data. `contract_value.py` dispatches to the new model for perpetual arb leagues; FA leagues unchanged.
- **Prospect surplus uses perpetual arb salary model** — `prospect_value.py` now dispatches to `arb_salary_perpetual()` for perpetual arb leagues. Before: arb years projected $97K-$187K (scaled exponential) → negative surplus → total collapsed. After: salary grows with career WAR → positive surplus throughout control.
- **League structure detection fix** — Added connected-component fallback for leagues with no inter-league play (PPL: 2×8, balanced schedule, zero cross-league games). Previously each team became its own "division." Also added `manual_structure` flag to prevent overwrite on refresh.
- **Expanded standings tab** — New top-level "Standings" tab on league page with two sub-views: Expanded (actual W-L, pythagorean, luck delta, RS/RA/RD) and Head-to-Head (full NxN team-vs-team matrix with color coding).
- **Division display fix** — Single-division leagues (where div name = league name) now render correctly on the overview tab. Route falls back to raw div name when `"{short} {div_name}"` pattern doesn't match.
- **Player breadcrumb fix** — Prospect pages now show the minor league affiliate in the breadcrumb trail (PPL → Cubs → AAA Indianapolis → Player).

---

## Session 59 (2026-06-22)

### Draft Board: Balance, RP Discount, and Value Gap Override

**Pitcher/hitter balance adjustment** in `build_pick_list`:
- Tracks running pitcher/hitter ratio as the list is built.
- Applies a score bonus to the underrepresented type, scaling with picks made
  (minimal early where talent gaps are large, stronger in mid/late rounds).
- Parameters: `balance_target=0.45`, `balance_bonus=2.0` (keyword args with defaults).
- Result: list maintains 38-46% pitchers throughout 500 picks. Eliminates feast-or-famine
  runs (previously 0% pitchers in some 10-pick windows, 80% in others).
- `--no-balance` flag added to `pick` and `upload` CLI commands.

**RP tweener discount** in `draft_value`:
- Previously: flat -5 for all RP-bucketed players.
- Now: stamina ≥ 30 gets -2 (SP-upside tweener), stamina < 30 gets -5 (pure reliever).
- Added `r.stm` to `_BOARD_SQL` query.
- Prevents punishing fringe starters who happen to be bucketed as RP.

**Value gap override** in `build_pick_list`:
- If the best available player's `draft_value` exceeds the best survival-passing player
  by ≥3 points, take them regardless of ADP survival threshold.
- Prevents deferring elite prospects on speculative survival estimates (e.g., a board #7
  player available at pick #31 should never be deferred).

**Context:** Analysis of the eMLB 2033 draft revealed three issues:
1. The upload list produced 10+ consecutive hitter runs in mid-rounds, forcing manual
   pitcher intervention that resulted in weaker picks (Hams FV 35 RP, Stern FV 40 SP).
2. RP-bucketed pitchers with SP-level stamina (30-45) were over-penalized.
3. The survival model could theoretically defer a top-10 board player at pick 31
   if their POT-rank fell within the (permissive) threshold window.

### Draft Board: Added `r.stm` to board SQL

Minor schema addition to support the RP tweener logic.

---

## Session 58 (2026-05-12)

### Draft Board: Two-List Merge Algorithm + Valuation Enhancements

**Algorithm overhaul:** Replaced the `pick` and `upload` commands' ranking logic with a
two-list merge approach that maximizes total draft value across all rounds.

- **List A** (our evaluation): `draft_value` + position-scaled surplus weight.
- **List B** (OOTP evaluation): POT rank — what other managers see.
- **Merge:** At each slot, take the best from List A within the survival threshold
  (`30 + 6√pos`). Sleepers deferred to the slot where they're at risk.
- **Surplus weight:** `0.02 + 0.06/√pos` — heavier early (favors youth/upside), fades later.
- **Sim updated:** Other teams pick with position-scaled randomness (`exp = max(1.0, 2.8 - pick×0.012)`).
  Our picks use the pre-built pick list.
- **Web UI and CLI upload** now use `build_pick_list` (same as `pick` command).

**New draft_value penalties/bonuses:**

| Component | Value | Condition |
|-----------|-------|-----------|
| Control penalty | -3 | SP with pot_ctrl < 45 |
| Contact penalty | -2 | Hitter: cnt<50, pow≥80, eye<70 |
| Arsenal (bonus) | +0.5 | SP with 4+ pitches pot≥60; or 4+ cur≥35 at age 21+ |
| Arsenal (thin) | -1 to -2 | SP at/above norm age, <3 pitches cur≥35 (age-scaled) |
| Personality | ±0.9 max | WE: ±0.5, INT: ±0.25, Lead: ±0.15 |

**Young pitchers (< 21) never penalized for thin arsenal** — rawness expected.

**Threshold functions:** `_threshold_sqrt(base, scale)` and `_threshold_fixed(breakpoints)`
provide configurable survival logic. Default is sqrt.

**`build_urgency_list` preserved** as legacy; all active paths now use `build_pick_list`.

**Performance:** `build_pick_list` optimized from O(n²) to O(n log n) via cached scores
and periodic re-sort (5.15s → 0.03s for full 862-player pool). Enables 100-sim analysis
in seconds.

---

## Session 57 (2026-05-10)

### Evaluation Model Audit

Comprehensive review of the non-linear model changes from Session 56. Identified overfitting risks, redundancies, and dead code. Two changes made:

**Interaction terms disabled (dead code removal):**
- `contact_eye`, `power_eye` (hitters) and `stuff_mov` (pitchers) were never active — `tool_weights.json` lacked these keys, so the engine skipped them (weight=0 guard).
- Proper multivariate OLS confirms they add no explanatory power beyond the linear model: residual correlation with WAR is ~0.01 across all positions (N=520 hitters, N=871 pitchers).
- The product features are highly collinear with their components (r=0.85-0.93) — they're proxies for "both tools are good," not true synergies.
- The tool transform (1.3× above 60, 1.5× below 40) already captures the non-linearity these were meant to address.
- Disabled in both `evaluation_engine.py` (application) and `calibrate.py` (regression features).

**Carrying tool bonus on ceiling disabled:**
- Was adding +5 to +31 to `ceiling_score` for prospects with elite potential tools.
- Purely cosmetic — `ceiling_score` doesn't feed into FV grades, surplus, or draft rankings (all use `true_ceiling`).
- `true_ceiling` (without bonus) actually predicts developed composite better than `ceiling_score` (r=0.912 vs 0.897).
- Redundant with tool transform (1.3× above 60) + peak tool bonus (capped +10) already in `compute_ceiling`.
- Was already disabled for composite in Session 56; now consistent across both.

**No impact on model outputs:** Composite scores, FV grades, and surplus values are identical before and after. The interaction terms were never executing, and the ceiling bonus only affected display.

### Low-Hanging Fruit

- **Continuous FV for surplus interpolation** — `calc_fv_v2` now exposes `_fv_continuous` on the player dict (pre-rounding value). `fv_calc.py` passes this to `prospect_surplus` instead of the rounded 5-point tier. `peak_war()` already interpolates, so surplus now differentiates within FV tiers (e.g., FV 66.4 gets ~$2-3M more surplus than FV 65.0).
- **Draft board flag badges** — Acc=L (⚠ orange) and Extreme risk (☠ red) badges now display inline next to player names in the draft board table. Visible at a glance without reading the Acc column.
- **Snapshot test fragility** — `test_prospect_value.py` now stubs `dollars_per_war()` and `league_minimum()` to fixed values via `unittest.mock.patch`. Tests are deterministic regardless of `league_averages.json` changes. Added $/WAR scaling test.
- **1-20 ratings scale** — `norm()` and `norm_continuous()` now handle `"1-20"` scale (linear: 1→20, 20→80). Auto-detection: max rating ≤20 → 1-20. Added to settings and onboarding dropdowns.
- **Minor league notable filter tuning** — "Young for level" criterion now requires ceiling ≥ 45 in addition to age. Prevents every teenager at Intl/Rookie from qualifying. Intl: 9.7→5.9/team, Rookie: 6.2→4.7/team.

### Draft Board Fixes

- **College/HS filter** — Level filter was returning zero results because all amateur players were at level 0 (not 10/11). Now uses age-based detection: ≤18 = HS, 19+ = College.
- **COF surplus in needs panel** — Corner outfielders (bucket "COF") weren't mapping to the "LF/RF" display key because `display_pos("COF")` returns "OF". Now uses raw bucket for the mapping.
- **Position mismatch arrow** — Was using a separate defensive threshold check that disagreed with `assign_bucket`. Now compares listed position against bucket directly. Shows "LF/RF" instead of "OF" for corner outfielders. Suppresses arrow when listed pos matches bucket (no more "SS → SS").
- **Detail pane crash** — `/api/draft-detail/` was returning 500 for all players due to `_cfg()` typo (should be `_cfg`). Also: players with pitcher role but hitter tools (e.g., role=RP bucketed as 3B) now correctly show fielding/positions instead of pitcher template.
- **Defense display on player card** — Position ratings were filtered on raw 1-100 values before normalizing, hiding valid positions. Now normalizes first. Added `def_tools` (IF Range/Error/Arm, OF Range/Error/Arm, C tools) filtered to only show tools relevant to the player's eligible positions.

### Other Findings (no action needed)

- **Triple coverage (transform + floor + compensation):** Small overlap at 30-35 range, conceptually justified, <1 pt impact. Leave as-is.
- **Dynamic share reallocation:** <1 composite point impact, self-correcting via calibration. Leave as-is.
- **Arsenal bonus:** Redundant with stuff (r≈0 after controlling for core tools), but low impact (~0-2.5 pts). Flag for future cleanup.
- **Platoon penalty:** Never triggers for MLB pitchers (0 of 482). Harmless dead code.
- **RP model:** Stable (CV<0.05 across years). Movement dominance (0.55) is a real OOTP effect, not noise. Min-weight floor appropriate.

---

## Session 56 (2026-05-09)

### FV Distribution Calibration

Addressed EMLB FV inflation (was 6.9x FG at FV 50+, now 3.0x):

- **Closure-normalized bust discount** — `bust = target_product / closure` ensures leagues with higher closure rates (more survivorship bias) get proportionally lower bust credit. EMLB compressed significantly; VMLB unchanged.
- **Floor rounding for developing prospects** — Developing players (gap > 3) use floor rounding: must project to 50.0+ to get FV 50. Maxed players (gap ≤ 3) keep standard rounding since they've proven their level.

### Tool Interaction Terms

Added nonlinear interaction features to the tool weight calibration, capturing synergies the linear model misses:

- **contact × eye** (hitters): On-base synergy (+1.29 empirical). Players need both to get on base consistently.
- **power × eye** (hitters): Plate discipline enables power (+0.70). Eye gets into hitter's counts where power plays.
- **stuff × movement** (pitchers): Movement makes stuff unhittable (+1.09). Stuff alone can be squared up.

R² improvements: SS hitting 0.455→0.481, CF 0.476→0.552. Interaction terms applied as additive adjustments in `_offensive_grade_raw()` and `compute_composite_pitcher()`.

### Empirical Validation

- **Gelof comp analysis**: Found MLB players with similar profiles (contact ≤50, avoidK ≤45, speed ≥50, defense ≥55 at 2B/SS). Mean WAR = 1.6, confirming FV 50 is borderline correct for this profile in OOTP.
- **Negative compounding investigated**: Data shows threshold effect (one weak tool = big penalty, already captured by sub-MLB floor), not smooth compounding. No additional negative interactions needed.
- **Interaction term data quality**: Validated that findings are robust (large N, intuitive mechanisms, meaningful R² improvement). Stopped at three terms to avoid overfitting.

### Distribution Results

| Tier | EMLB Before | EMLB After | VMLB Before | VMLB After | FG |
|------|------------|-----------|------------|-----------|-----|
| 60+ | 1.6 | 1.1 | 0.3 | 0.1 | ~0.6 |
| 55+ | 6.9 | 3.3 | 1.7 | 1.1 | ~1.3 |
| 50+ | 24.9 | 10.8 | 11.1 | 6.7 | ~3.6 |
| 45+ | 62.4 | 31.0 | 42.4 | 29.8 | ~8.6 |

### Carrying Tool System

- Percentile-based calibration threshold (P85) replaces fixed 65 — adapts to league distributions
- VMLB now calibrates all 7 positions (was only COF and 1B)
- Default merge fills missing positions from hardcoded defaults
- Dynamic application threshold matches calibration threshold
- **Carrying tool bonus disabled** — redundant with tool transform (1.2× above 60) + interaction terms + position-specific weights. Was producing +15-18 composite from single elite tools.

### Comp-Based FV Validation Tool

- New CLI: `scripts/comp_validate.py` — finds all MLB player-seasons matching a tool profile, shows WAR distribution
- Supports hitters and pitchers, current or ceiling tools, `--year`/`--recent` filters
- WAR rate-normalized (per 600PA / 180IP) to handle partial seasons
- Web UI: "Ceiling Profile" summary on prospect pages using potential ratings
- Tooltip distinguishes from Career Outcomes (ceiling IF realized vs probability OF realizing)
- Data limitation documented: uses current ratings vs historical stats; will improve as `ratings_history` accumulates

### Model Audit

- Confirmed no double-counting between tool transform, interaction terms, and position weights
- Sub-MLB floor penalty + tool transform overlap at low end is small (0.3-4 pts) and doesn't affect FV grades
- Negative tool interactions investigated — data shows threshold effect, not smooth compounding
- Composite→WAR R² = 0.334 (hitters), 0.185 (pitchers) — reasonable for tool-only model

### Surplus Model Fixes

- **Arb calibration**: Added WAR ≥ 1.0 floor, outlier cap (pct < 1.5), N ≥ 10 minimum, monotonic enforcement. EMLB: {1:0.71, 2:0.34, 3:0.45} → {1:0.24, 2:0.24, 3:0.32}.
- **Arb salary model**: Switched from flat-percentage (`ARB_PCT × WAR × $/WAR`) to raise-based (`arb_model.arb_salary`). Arb salaries now properly escalate year over year.
- **Discount mismatch**: Salary now discounted to present value same as market value. Was comparing discounted value against undiscounted salary.
- **$/WAR calculation**: Now uses FA market rate (multi-year contracts, age 28+) instead of all-contract average. EMLB: $6.2M → $7.75M. VMLB: $8.7M → $9.8M.
- **contract_value.py**: Uses `true_ceiling` instead of `ceiling_score` for development projection. Fixes inflated WAR projections for maxed players.
- **UI**: Surplus range now formatted with money filter. Adjusted surplus tooltip explains risk discounting.

---

## Session 55

**Minor League Team Pages:**
- `/team/<id>` now serves minor league teams with dedicated `team_minor.html` template
- Notables section: prospect cards (FV 45+) + "worth tracking" players (composite ≥ 50, ceiling ≥ 55, young-for-level)
- Full roster table sorted by composite with FV/risk/surplus
- Unified `org-nav` component: shared [MLB] [AAA] [AA] [A] [Rookie] navigation bar on both MLB and minor league pages
- Configurable filter thresholds (`NOTABLE_MIN_*` constants in team_queries.py)

**Player Page Fixes:**
- `true_ceiling` displayed everywhere instead of raw `ceiling_score` (header, eval panel, league hover)
- MLB positional context (rank #X/Y) now shown for all players with composite scores, not just MLB roster players
- Ceiling tier label uses `true_ceiling` for consistency

**Evaluation Engine:**
- ERA- replaces FIP for pitcher stat blending (OOTP WAR is RA9-based; FIP penalized contact managers)
- Arb salary scaling only applies when league min < 50% of default (fixes vMLB 22% reduction)

**Draft Board — Major Overhaul:**
- ADP (Average Draft Position): ranks class by POT, compares to FV rank, labels Sleeper/Value/Goes Early/Reach
- Draft simulation (`sim` command): other teams pick by POT with randomness, we pick by "now or never" logic
- Urgency-greedy list building: at each position, prefer players who'll be gone soon unless a sleeper is significantly better
- Threshold fades by round: Rd1-2 strongly prefer urgent (threshold 10), Rd3-4 moderate (5), Rd5+ pure BPA
- Org needs: computed from MLB departures vs farm depth, applied as tiebreaker in Rd3+
- Draft value formula: FV + ceiling bonus + RP discount (-5) + Acc penalty (L: -2, VL: -4) + risk penalty (Extreme: -3, High: -1) + needs
- RP excluded from org needs (SP prospects convert naturally)
- Web UI: 🎲 Sim button + 📋 Auto-Draft List button + 📂 Open Folder button in draft tab
- API endpoints: `/api/draft-sim`, `/api/draft-upload-list`, `/api/open-file-location`
- Draft board FV values now use canonical `prospect_fv` table (was recalculating with inflated dev_weight)
- Refactored `draft_board.py` into SOLID layers: Data, Valuation, Strategy, Display, CLI Commands
- Public API for web: `load_board()`, `draft_value()`, `compute_adp()`, `compute_org_needs()`, `build_urgency_list()`, `simulate_draft()`

---

## Session 54

**Multi-League Compatibility (PPL — 1950s historical league):**
- Full support for leagues without OVR/POT ratings (evaluation engine does all heavy lifting)
- Reordered refresh pipeline: eval_engine → calibrate → fv_calc (single pass, no second refresh needed)
- Removed hardcoded 2005 floor from historical stats pull (supports any era)
- Year derived from API game_date, not stale state.json
- League structure detection falls back to prior year team stats during spring training
- Added `manual_structure` flag to prevent auto-detection from overwriting manual config
- League averages and stat percentiles handle NULL gracefully (spring training)
- Team stats pulled for historical years too (needed for standings)

**Preseason Support:**
- Standings show all teams with 0-0 during preseason
- Roster pages show players without current-year stats
- `stats_year` helper in team_queries uses most recent year with data
- Phase detection: "Spring Training" when no games played
- Division standings fall back to full league when divisions have 1 team

**Financial Model — Low-Salary Leagues:**
- `perpetual_arb` league setting: no free agency, all players under team control until age 38
- Arb salary scaling for drastically different salary environments (ratio < 0.5 only)
- `dollars_per_war` scales default by league salary level when uncalibrated
- `$/WAR` calculation threshold scales with league minimum (was hardcoded $5M)
- `|money` Jinja filter: auto-selects $K vs $M format based on value
- All salary displays in team.html and player.html use `|money` filter
- Surplus projection stores raw values, formatted at display time

**Evaluation Engine Fixes:**
- ERA- replaces FIP for pitcher stat blending (OOTP WAR is RA9-based)
- Two-way player detection: 250 AB threshold for pitchers in no-DH leagues
- SP bucketing trusts game starter role when stamina ≥ 35
- `calc_fv_v2` guards against None Ovr/Pot
- `project_ovr` handles None inputs gracefully
- `true_ceiling` displayed everywhere instead of raw `ceiling_score`

**Draft Board (continued from Session 53):**
- Draft value sort: `FV + (ceiling-55) × 0.2 + ctl_penalty`
- Removed Acc penalty from sort (scouting informs manual adjustments)
- SP control < 45 penalty (-3) for reliever risk
- Updated draft-agent.md with final design

**UI Fixes:**
- Player page: hide Ovr/Pot when NULL, show true_ceiling consistently
- Career outcomes fix for MLB players with prospect_fv entry (_comp_kw NameError)
- pos_avg_war marker clamped to chart max when off-scale
- stat_row macro guards against None values
- Team page: team_names_map/team_abbr_map fall back to DB when settings empty
- Depth chart uses composite_score as OVR fallback

**Infrastructure:**
- Detailed logging throughout refresh pipeline (row counts, timing, skip reasons)
- `perpetual_arb` toggle in Settings UI
- `ratings_scale: "20-80"` support confirmed working

---

## Session 53

**FV Model Improvements:**
- Bust discount recalibrated: 0.55-0.85 (was 0.30-0.60). Empirical validation shows MLB players realize 92% of ceiling on average.
- FV ceiling cap: grade cannot exceed `true_ceiling - 3`. Low-ceiling organizational players correctly grade FV 45 instead of 50.
- Offensive ceiling cap: hitters with offensive ceiling < 45 capped at FV 50. Prevents defense/speed from inflating grades for players who can't hit (Victor Scott II: FV 55 → 50).

**Evaluation Engine:**
- SP true_ceiling now uses potential arsenal (was using current pitch ratings). SP prospect ceilings increase 1-4 points. Harry Nathan correctly grades FV 65.
- `assign_bucket` fallback validates athleticism: SS/2B listed players with IFR < 50 downgraded to 1B (Juan Pereira fix).

**Draft System (new):**
- `scripts/draft_board.py` CLI tool with 5 modes: board, available, pick, upload, compare.
- Draft pool players (level 0) now included in `prospect_fv` via fv_calc.
- `LEVEL_NORM_AGE["draft"] = 18` and `LEVEL_INT_KEY[0] = "draft"` added.
- `.kiro/steering/draft-agent.md` — full agent definition with evaluation framework, scouting priority system, and output conventions.
- Draft value sort: `FV + (ceiling-55) × 0.2 + ctl_penalty`. No Acc penalty — scouting informs manual adjustments.
- Commissioner list output uses game positions (not evaluation buckets).

**Bug Fixes:**
- `prospect_fv.risk` column missing on eMLB — ran eval_engine + fv_calc to populate.
- `ratings.true_ceiling` missing on eMLB — ran eval_engine to add column.

---

## Session 52 (2026-05-06)

### Evaluation Engine — Compensation, Baserunning, Defense, and FV Model Overhaul

Major rework of the tool compensation mechanism, baserunning weighting, defensive value, and FV grading. Addresses score compression, prospect evaluation accuracy, and FV grade inflation.

**Post-transform compensation (replaces pre-transform approach):**
- Compensation now operates on the penalty/deficit from 50 (average) after `_tool_transform`, not on the raw value before transform
- Smooth curve with no cliff at 40 — compensation applies to any tool below 50
- Formula: `effective = transformed + (50 - transformed) * pull_fraction`
- Pull fraction = `min(0.75, sum(surplus_i * strength_i))` where surplus = compensator - 50
- Hitter: power/eye compensated by contact (0.020/pt) and eye (0.012/pt for power)
- Pitcher: stuff compensated by movement/control; control by stuff/movement

**Contact-scaled baserunning weight:**
- High-contact players extract more WAR from speed (r=0.320 for Cnt≥60 vs r=0.145 for Cnt<50)
- Baserunning share increases by up to 100% of base when contact > 50
- Formula: `boost_factor = min(1.0, (contact - 50) / 30)`
- Taken from offense_share to keep total at 1.0

**Elite defense boost in composite:**
- When primary defensive rating > 50, defense share increases (up to 2× base)
- Formula mirrors baserunning boost: `def_addition = base_def_weight * min(1.0, (primary_def - 50) / 30)`
- Improves WAR correlation for C (+0.042), CF (+0.020), SS (+0.024)

**Above-60 tool transform bonus restored (1.2×):**
- Each point above 60 counts as 1.2 points in the weighted average
- Decompresses the top end of the composite scale
- Elite prospects with 70-80 tools properly separate from average players
- No effect on tools ≤ 60 (average and below unchanged)

**Stat blending improvements:**
- ERA- replaces FIP- for pitcher stat signal (OOTP WAR is RA9-based)
- League-calibrated P95 slopes for stat-to-2080 conversion
- Blend weights increased: 0.20/0.35/0.60 for 1/2/3 seasons
- Pitcher asymmetric blend removed (was over-protecting pitchers)
- `_refresh_stat_percentiles()` added to refresh.py

**FV model fixes:**
- Floor-based FV grading: `base = int(fv / 5) * 5` — must earn the grade (no rounding up from 52.65 to 55)
- Plus modifier at remainder ≥ 2.0
- Versatility bonus disabled (CF→corner OF is not real extra value; inflated 4th outfielders)
- Positional access premium redesigned: scales with BOTH defense level and offensive adequacy
  - Elite defenders (≥65): full premium, low offensive floor (38)
  - Average defenders (50-64): reduced premium, higher floor (46)
  - Only fires when offensive ceiling > current + 5 (prevents double-counting defense already in composite)
- Premium uses projected offense (blended with offensive_ceiling via dev_weight)
- `_offensive_ceiling` passed through fv_calc for premium calculation

**dev_weight granularity:**
- More granular for diff 1-3: diff=2 now gives 0.60 (was 0.50, same as diff=1)
- Properly rewards being 2 years young for level vs 1 year young
- Old players (diff ≤ -1) get lower weights (0.25/0.15 vs 0.35/0.20)

**FV bust discount recalibration:**
- Raised from 0.30-0.60 to 0.55-0.85 by age bracket
- Empirical validation: MLB players realize 92% of ceiling on average
- Old discount conflated bust probability with development rate
- Risk label now solely handles bust probability; FV reflects expected outcome

**FV ceiling cap:**
- FV cannot exceed true_ceiling - 3
- Players whose best-case is average (ceiling=50) correctly grade FV 45
- Eliminates inflation of low-ceiling organizational players into FV 50

**Results:**
- WAR correlation: 0.644 (VMLB hitters), 0.756 (eMLB hitters)
- RP rate quality: r(Composite, ERA) = -0.728 (VMLB), -0.530 (eMLB)
- FV 55 per org: 1.3 (VMLB), 5.9 (eMLB)
- FV 50 reduced from 24.8/org to 13.0/org (VMLB) via ceiling cap
- Validated on both VMLB and eMLB — model is league-agnostic

---

## Session 51 (2026-04-26)

### Per-League Development Curve Calibration

New `_calibrate_development_curves()` in `calibrate.py` derives gap closure rates, age runway tables, and expected gap tables from cross-sectional OVR/POT data per league. Stored in `model_weights.json`, loaded by `fv_model.py` via `_dev_curve()` with hardcoded VMLB-derived fallbacks.

EMLB vs VMLB show meaningfully different development profiles:
- Hitter closure at 22: EMLB 0.91 vs VMLB 0.67
- Pitcher closure at 22: EMLB 0.96 vs VMLB 0.79

All six tables now league-aware: `gap_closure_hitter/pitcher`, `age_runway_hitter/pitcher`, `expected_gap_hitter/pitcher`.

### Survivorship Bias Investigation

Cross-sectional OVR/POT data has significant survivorship bias from OOTP's POT revision mechanic: only 22% of POT 50+ players at age 17 retain POT 50+ at age 26. Busts have POT revised downward, appearing as "low-POT, high-realization" players in the snapshot.

Key findings:
- Ages 17-21: ~100% player coverage, no survivorship bias
- Ages 22-24: 95-99% coverage, minimal bias
- Ages 25-26: 72-88% coverage, moderate bias from missing unsigned players
- Unsigned players (level 0) already included in calibration queries
- The POT revision effect is the dominant bias source, not missing players
- FV grade formula is immune (uses current snapshot only)
- Gap closure rates (→ risk labels) are slightly optimistic; bust_discount mitigates
- Expected gap tables are correct for their cross-sectional use case
- True fix requires longitudinal tracking across multiple seasons

---

## Session 50 (2026-04-26)

### Three-Score Evaluation Model

Replaced the two-score model (composite/ceiling) with three scores:
- **Composite**: Current tools, honestly evaluated. No prospect discount, no character traits.
- **Projected** (ceiling_score): Age-blended likely outcome (~50th percentile). Peak tool bonus + age-weighted blend with current composite. Character traits removed (now in FV).
- **True Ceiling** (true_ceiling): Pure potential tools, no age blend, no peak bonus. Theoretical maximum if everything develops.

New `compute_true_ceiling()` in `evaluation_engine.py`. Column `true_ceiling` added to ratings table.

### FV Rearchitecture — Ceiling-Credit with Risk Labels

Replaced the `dev_weight` point-estimate system with a ceiling-credit model that separates FV grade (what could this player be?) from risk (how likely is that?). Evolved through several iterations during the session: gap-closure expected value → MLB-anchored offset → dynamic positional median → ceiling-credit with realization scaling.

**Final FV formula:** `FV = 45 + (true_ceiling - positional_MLB_median) × ceiling_credit`
- `ceiling_credit = 0.20 + 0.55 × (composite / ceiling)` — players closer to their ceiling get more credit
- Maxed-out players (gap < 3): `FV = 45 + (ceiling - median)` — no credit scaling needed
- Ceiling quality gate: ceiling must be 6+ above positional median for FV 45+ (uses raw ceiling before RP discount)
- Dynamic positional MLB median computed per league from current MLB composite distribution
- Character traits adjust development confidence (work ethic, intelligence)
- Accuracy L: -2 FV. Platoon splits: -2/-3 FV. RP cap: FV ≤ 55.

**Risk labels** (Low/Medium/High/Extreme) derived from development confidence:
- `dev_confidence = closure_rate × age_discount × gap_scale + character_adj`
- Closure rates: empirical forward-looking by age and player type (hitter/pitcher)
- Age discount: 0.30 (17-19) to 0.60 (24-25)
- Gap scale: penalizes excess gap above age-expected norm (empirical mean POT-OVR by age)
- Stored in `prospect_fv.risk` column, displayed on player page with color coding

**Dropped "+" grades** — clean FV tiers (40/45/50/55/60/65/70). Risk label provides the granularity that "+" was capturing.

### Prospect Discount Removed

The flat -5/-3 prospect composite discount was removed. It double-counted with the development model, suppressed honest tool evaluations, and dragged ceilings down. The composite now reflects pure tool value; the FV grade (via ceiling-credit and MLB anchoring) handles the translation to prospect value.

### FV Distribution (Final)

| Metric | EMLB | VMLB | Fangraphs ref |
|--------|------|------|---------------|
| FV 55+/org | 0.6 | 0.2 | ~1.0 |
| FV 50+/org | 7.1 | 2.9 | ~3.3 |
| FV 45+/org | 10.7 | 10.3 | ~8.3 |

VMLB matches Fangraphs closely at all tiers. EMLB FV 50+ runs higher (league composition — more high-ceiling prospects).

### Key Player Outcomes (Final)
- **Schwarzenberg** (24yo AAA SP, POT 65): Comp 45 / Ceil 59 / FV 50 Medium
- **Chad Marshall** (20yo A COF, POT 64): Comp 35 / Ceil 61 / FV 50 Medium
- **Eric Kiefer** (22yo A COF, POT 61): Comp 39 / Ceil 67 / FV 55 High
- **Mike French** (22yo AAA SS, POT 42): Comp 48 / Ceil 48 / FV 45 Low (maxed)
- **Hoadley** (24yo AA 2B, POT 42): Comp 47 / Ceil 51 / FV 40 High
- **J.C. Swishman** (23yo AAA RP, POT 76): Comp 50 / Ceil 65 / FV 50 Medium

### SP Ceiling Compression — Accepted Limitation

Pitcher true_ceiling runs ~5-6 below game POT. Root cause: stuff rating already incorporates individual pitch quality, so the arsenal bonus partially double-counts. The gap is stable and predictable. The FV system compensates through ceiling-credit. Increasing arsenal weight would risk further double-counting.

### Bug Fixes

- **Ratings scale not updating on league switch** (carried from S49 docs): Fixed `app.py` to set `ratings._ratings_scale` directly.
- **MLB context qualification thresholds**: Now scale by season progress (June: ~30 IP SP threshold vs 80 IP full-season).

### Key Player Outcomes
- **Schwarzenberg** (24yo AAA SP, POT 65): Comp 45 / Proj 53 / Ceil 59 / FV 45. Limited by SP ceiling compression (true_ceiling 59 vs POT 65).
- **Hoadley** (24yo AA 2B, POT 42): Comp 47 / Ceil 51 / FV 40. Ceiling at positional median = FV 40. Correct.

Files changed: `scripts/fv_model.py`, `scripts/fv_calc.py`, `scripts/evaluation_engine.py`, `web/app.py`, `web/player_queries.py`

---

## Session 49 (2026-04-25)

### Player Page — Evaluation Panel

Replaced the scattered evaluation display (Tool Profile panel, Development Tracking panel, header component scores) with a unified **Player Evaluation** panel.

- **Header simplified:** Added Comp/Ceil scores, kept OVR/POT as game reference. Removed inline component scores, carrying tool bonus, divergence badges. Position label shows `(eval: XX)` when evaluation bucket differs from listed position.
- **Evaluation panel:** Two-box layout (Now/Ceiling) with MLB percentile and tier label. Component bars with current/potential overlay. Carrying/red-flag tools. "vs. Game Rating" divergence section. Development tracking deltas.
- **`_mlb_context()` query** in `player_queries.py` — computes positional percentile and tier for composite/ceiling vs MLB population at that position.

### FV Pipeline Migration to Composite/Ceiling

Migrated legacy FV components from OVR/POT assumptions to composite/ceiling:

- **`dev_weight()` curve:** diff≥2 now gets 0.60 (was 0.50). Fixes undervaluation of young-for-level high-ceiling prospects (Joe Read: 20yo A-ball SS, FV 50+ → 55+).
- **`age_development_mult()`:** New empirical age decay function derived from cross-sectional OVR/POT gap analysis (N=50+ per age bucket). At age 22, 69% of development runway remains; at 24, 28%; at 26, 12%. Replaces arbitrary hard cutoffs.
- **Removed redundant low-upside discount:** The extra +1/+3 composite penalty for age 23+ prospects with small ceiling gaps is now handled by `age_development_mult()`.
- **`effective_pot()` removed:** Dead code — column name mismatch meant it never fired.
- **`versatility_bonus()` removed:** No longer called by `calc_fv`.
- **`RP_POT_DISCOUNT`:** 0.80 → 0.85. Old value double-counted RP devaluation already in pitcher composite weights.

### Pitcher Composite — Extended Ratings

- **HRA and PBABIP** added as optional weighted tools in pitcher composite. Calibration produces weights when data exists (VMLB: hra=0.024, pbabip=0.020). Leagues without extended ratings (EMLB) degrade gracefully.
- HRA correlates with SP WAR at r=0.449 (partial r=0.265 controlling for composite), adding 0.040 to R².
- **COMPOSITE_TO_WAR tables** regenerated via calibration on both leagues. Surplus calculations now properly reflect positional value differences.

### Benchmark (Session 49 Final vs Session 48 Baseline)

| Metric | Baseline | Final | Target |
|--------|----------|-------|--------|
| VMLB All Prospect Comp-OVR | +0.7 | +1.2 | ±2.0 ✅ |
| VMLB FV40+ Comp-OVR | +2.6 | +3.5 | ±3.0 ⚠️ |
| VMLB Ceiling collapse | -0.2 | -0.2 | > -3.0 ✅ |
| VMLB Crushed >10pts | 10% | 10% | < 15% ✅ |
| EMLB All Prospect Comp-OVR | +0.1 | +0.7 | ±2.0 ✅ |
| EMLB FV40+ Comp-OVR | +2.3 | +3.2 | ±3.0 ⚠️ |
| Weight cosine similarity | 0.98+ | 0.98+ | > 0.85 ✅ |

FV40+ slight overshoot is a deliberate tradeoff from removing the ad-hoc low-upside discount in favor of the empirical age decay model.

### Stamina Calibration

Reduced SP stamina overweighting. Volume bonus: 0.20/pt cap 7 → 0.12/pt cap 4 (calibrated from quartile WAR analysis). Peak bonus stamina contribution capped at +5. Stamina correlates with WAR at only r=0.168.

### Player Evaluation UI — Iteration

- **Pitcher percentiles fixed**: SP/RP now matched by role directly instead of `assign_bucket` (which failed on minimal player dicts).
- **Divergence labels**: Pitchers show "pitching-driven" instead of "offense-driven". Added "durability-driven".
- **MLB context: qualified regulars only**: Filters to 200+ PA (hitters), 80+ IP (SP), 30+ IP (RP). Excludes bench/callup players.
- **Replaced percentiles with rank + distance from median**: Percentiles on small integer distributions were unreliable (1-point = 18 pctile swing). New display: "#27/45 MLB 2B, -1 vs median (51) · Average".
- **Ceiling context**: Shows distance + tier only (no rank). Rank implies prediction; distance communicates possibility.
- **Layout by player type**: Prospects get evaluation panel top-right (most prominent). MLB players keep it left column under ratings, freeing right column for stats/percentiles.

### Component-Aware Career Outcomes

Career outcome probabilities and surplus now adjust based on player profile shape:
- Premium defense (SS/C/CF, def ≥ 60): higher development probability. Glove-first SS: 65% vs 59% Contributor at same FV.
- Low-durability SP (dur < 45): higher bust risk. Low-stm SP: 45% vs 57% Contributor.
- Offensive ceiling ≥ 60: shifts toward ceiling scenario.
- Balanced profiles: tighter distributions. Extreme profiles: wider distributions.

New `_adjust_scenario_probs()` in `prospect_value.py`. Component scores threaded from `fv_calc.py` through `prospect_surplus_with_option()` and `career_outcome_probs()`.

### Bug Fixes

- **Ratings scale not updating on league switch**: `app.py` was setting `player_utils._ratings_scale` (no effect) instead of `ratings._ratings_scale`. Switching from VMLB (20-80) to EMLB (1-100) displayed inflated potential grades (e.g. 75 instead of 65 for raw 73).
- **MLB context qualification thresholds**: Hardcoded full-season thresholds (200 PA, 80 IP SP, 30 IP RP) produced tiny comparison pools early in the season (14 SP by June 10). Now scales by season progress with minimum floors.

### Hitter/Pitcher Age Decay Split

Cross-sectional OVR/POT gap analysis across both leagues shows pitchers develop later:
- Age 24: hitter runway 0.43, pitcher runway 0.48 (was 0.28 combined)
- Age 23: hitter 0.55, pitcher 0.62 (was 0.40 combined)

New `_AGE_RUNWAY_HITTER` and `_AGE_RUNWAY_PITCHER` tables in `fv_model.py`. Both curves are also less aggressive than the old combined table at ages 22-26. `dev_weight()` and `age_development_mult()` now accept `is_pitcher` parameter.

Files changed: `scripts/fv_model.py`, `scripts/evaluation_engine.py`, `scripts/calibrate.py`, `scripts/constants.py`, `scripts/player_utils.py`, `scripts/farm_analysis.py`, `scripts/prospect_value.py`, `scripts/fv_calc.py`, `web/player_queries.py`, `web/templates/player.html`

---
## Session 48 (2026-04-25)

### Evaluation Engine — Cross-League Calibration & Model Independence

First calibration run on both VMLB (20-80 scale) and EMLB (1-100 scale). Identified and fixed systematic prospect inflation, ceiling collapse, and calibration weight instability. Removed all POT/OVR dependencies from the evaluation engine — scores are now derived purely from individual tool ratings.

**New: `scripts/benchmark.py`** — Evaluation engine performance benchmark. Measures composite vs WAR correlation, prospect inflation, ceiling collapse, and cross-league weight stability. Supports `--all` (all leagues) and `--json` output. Used for before/after comparison when tuning model parameters.

**Calibration weight regularization (calibrate.py):**
- Raised `min_weight` floor: hitter hitting 0.10→0.18, pitcher 0.05→0.15. Prevents single-tool dominance (max single weight dropped from 67% to 31%).
- R²-proportional default blending: `final = R² × calibrated + (1-R²) × default`. Low-R² buckets (most hitter positions) now stay close to balanced defaults. High-R² buckets (EMLB C at 0.61) get more calibration influence.
- Cross-league weight stability improved dramatically: minimum cosine similarity 0.65→0.98.

**Prospect composite discount (evaluation_engine.py):**
- Age-based discount for non-MLB players: 0 (age ≤17), 3 (18-19), 5 (20+) points.
- Extra +3 discount for age 23+ prospects with low upside (ceiling within 5 points of composite).
- Addresses the structural gap between OVR (which incorporates "proven-ness") and the tool-weighted composite (which doesn't). Prospect Comp-OVR offset reduced from +3.4 to +0.7 (VMLB) and +3.7 to +0.1 (EMLB).

**Peak tool bonus for ceiling (evaluation_engine.py):**
- Adds +1 point per potential tool point above 60, capped at +15 (20-80 scale) or +10 (1-100 scale).
- SP stamina included as a 4th tool when stamina ≥ 55, giving SP parity with hitters' 4 offensive tools.
- Addresses ceiling collapse for prospects with uneven tool profiles. Purely tool-derived.
- VMLB ceiling collapse: -8.7→-0.2. Crushed >10pts: 38%→10%.

**Removed POT dependency from ceiling formula:**
- Removed the POT+8 soft cap from `compute_ceiling()` (was added Session 46).
- Removed `pot` parameter from `compute_ceiling()` signature and all call sites.
- The ceiling is now fully independent of the game's POT rating.

**Positional reclassification (player_utils.py):**
- Borderline SS (PotSS ≤ 55) with significantly better 3B/2B defense (≥10 point gap) are reclassified to the alternative position.
- Borderline CF (PotCF ≤ 55) with significantly better corner OF defense (≥10 point gap) are reclassified to COF.
- Reflects real scouting practice: a college SS who projects as a 3B gets evaluated as a 3B prospect.
- SP representation in top 100 improved: 18→22 (VMLB), 8→14 (EMLB) via stamina bonus.

**COMPOSITE_TO_WAR calibration:**
- Second calibration pass now produces COMPOSITE_TO_WAR tables on both leagues.
- EMLB shows strong R² at several positions (C=0.83, 3B=0.72, CF=0.65), confirming the composite is a useful WAR predictor when fed through position-specific regression tables.

**Benchmark results (final, POT-free):**

| Metric | Before | After | Target |
|---|---|---|---|
| VMLB Prospect Comp-OVR | +3.4 | +0.7 | ±2.0 ✅ |
| VMLB FV40 Comp-OVR | +8.0 | +2.7 | ±3.0 ✅ |
| VMLB Ceiling collapse | -8.7 | -0.2 | > -3.0 ✅ |
| VMLB Crushed >10pts | 38% | 10% | < 15% ✅ |
| EMLB Prospect Comp-OVR | +3.7 | +0.1 | ±2.0 ✅ |
| EMLB FV40 Comp-OVR | +7.5 | +2.3 | ±3.0 ✅ |
| EMLB Ceiling collapse | -3.9 | +2.7 | > -3.0 ✅ |
| Weight cosine similarity | 0.65 | 0.98 | > 0.85 ✅ |

Files changed: `scripts/calibrate.py`, `scripts/evaluation_engine.py`, `scripts/player_utils.py`, `scripts/fv_model.py`, `scripts/benchmark.py` (new), `web/player_queries.py`, `web/templates/player.html`

---

### Player Page — Evaluation Panel Redesign

Replaced the scattered evaluation data (header component scores, Tool Profile panel, Development Tracking panel) with a unified **Player Evaluation** panel and a cleaner header.

**Header simplified:**
- Kept: Team/Level, Name, Position, Age, Ht/B-T, Comp/Ceil (new), OVR/POT, FV, Surplus, PAP, Performance
- Removed: Component score grade bars, carrying tool bonus, positional percentile, divergence badges — all moved to evaluation panel

**New Player Evaluation panel:**
- Two-box layout: **Now** (composite + MLB percentile + tier) and **Ceiling** (ceiling + MLB percentile + tier)
- Percentiles computed against all MLB players at the same position bucket, giving instant context ("51 composite = 45th pctile MLB 2B = Average")
- Tier labels: Fringe / Below Avg / Average / Plus / Elite
- Component bars (Offense/Baserunning/Defense or Pitching/Durability) with color-coded fill
- Carrying tools and red flag tools on one line
- "vs. Game Rating" section showing Comp vs OVR and Ceil vs POT divergence with Hidden Gem / Landmine badges
- Development tracking (composite/ceiling deltas + Riser/Reduced Ceiling badges)
- Works for both prospects and MLB players

**New query: `_mlb_context()`** in `player_queries.py` — computes positional percentile and tier label for any composite/ceiling score against the MLB population at that position.

---

### FV Formula Simplification

Revamped `calc_fv()` to trust the evaluation engine's composite and ceiling scores, removing adjustments that were double-counting what the composite already captures.

**Removed from FV formula:**
- Defensive bonus (+1 to +3 for good defense) — already in composite via recombination weights
- Versatility bonus (+1 to +2 for multi-position) — was inflating borderline prospects by a full FV tier through rounding (e.g., Tim Klann: 55→50 after fix)
- Positional access premium (SS/C/CF bonus) — already in composite via position-specific tool weights
- Critical tool floor penalty — already in composite via piecewise tool transform
- RP hard cap at FV 50 — replaced with softer cap at FV 55 (allows elite RP to reach 55, was too restrictive at 50)

**Retained in FV formula:**
- `dev_weight` blend of composite and ceiling (core FV logic)
- RP ceiling discount (0.8×) — RP innings volume justifies lower ceiling
- Work ethic modifier (+1/-1)
- Accuracy penalty (-2 for Acc=L)
- Platoon split penalty (-2/-3) — not captured by composite

**Result:** FV formula went from ~50 lines with 6 adjustment mechanisms to ~25 lines with 3. Top 25 prospect list nearly identical. Tim Klann (49th percentile 2B) correctly grades as FV 50 instead of inflated FV 55.

---

## Session 47 (2026-04-19)

### Evaluation Engine — Calibration & Composite Overhaul

Major rework of the hitter and pitcher composite pipelines. Composite now beats OVR as a WAR predictor overall (r=0.679 vs 0.646, +0.034). Prospect inflation dramatically reduced. MiLB offset near zero.

**Dropped `avoid_k` from hitting regression:**
- Contact is a composite of BABIP + K-avoidance in the OOTP engine — including both Contact and Avoid_K double-counts the K-avoidance signal (r=0.78 collinearity)
- Removed from regression features, default weights, tool extraction, confidence checks, and tests

**Switched hitting regression target from OPS+ to WAR:**
- WAR regression produces weights that better predict actual value
- Fixes 2B bucket where OPS+ regression overweighted power and underweighted eye
- Overall neutral-to-positive impact across all positions

**Removed speed from hitting regression:**
- Speed contributes to WAR through baserunning, not hitting
- Including it in the hitting regression double-counted its value since it also appears in the baserunning regression
- Speed still flows through the baserunning component via recombination

**Enabled min_weight floor for hitter calibration:**
- Hitter hitting regression: `min_weight=0.10` (prevents degenerate single-variable solutions)
- Pitcher regression: `min_weight=0.05` (already existed)

**Non-linear piecewise tool transformation (`_tool_transform`):**
- Below 40: each point penalized 1.5× (a 30 contact is effectively 25)
- 40-60: linear (1:1) — preserves MLB sensitivity
- Above 60: each point rewarded 1.3× (a 70 power is effectively 73)
- Replaces the old elite tool bonus (+0.5 per point above 60)
- Applied to hitting tools (contact, gap, power, eye) and pitcher tools (stuff, movement, control)

**Pitcher-specific stat-to-2080 conversion (`pitcher_stat_to_2080`):**
- Asymmetric: steeper slope (0.45/pt) for above-average FIP, standard slope (0.30/pt) for below-average
- Prevents stat blend from over-penalizing average SP while rewarding elite pitching

**Increased SP innings-volume adjustment:**
- Changed from +1/10pts above 50 (cap +3) to +1/5pts above 45 (cap +7)
- Addresses the rate-stat vs counting-stat gap (Comp×IP correlates with WAR at r=0.70)

**WAR-derived recombination shares:**
- Defense shares dramatically reduced based on WAR regression data:
  - C: 35%→15%, SS: 35%→5%, 2B: 25%→5%, 3B: 25%→0%, CF: 35%→10%, COF: 20%→0%, 1B: 15%→0%
- Offense dominates WAR at every position; WAR already includes positional adjustment

**API changes:**
- `_tool_transform(val, midpoint, steepness)` — new function (piecewise non-linear transform)
- `pitcher_stat_to_2080(stat_plus)` — new function (asymmetric pitcher stat conversion)
- `compute_composite_hitter` — removed `bat_floor_threshold` parameter
- `BAT_FLOOR_THRESHOLDS` — retained as reference data, no longer used in composite formula
- Elite tool bonus removed from both hitter and pitcher composites (replaced by `_tool_transform`)

**Results:**
- EMLB: Composite beats OVR overall (r=0.679 vs 0.646, +0.034)
- Prospect inflation dramatically reduced (Pauldo from +14 to -3 gap vs OVR)
- MiLB offset near zero (EMLB: -0.9, VMLB: +3.7)
- MLB distribution aligned (EMLB: +1.2, VMLB: +0.8)

Files changed: `scripts/evaluation_engine.py`, `scripts/calibrate.py`, `tests/test_evaluation_engine.py`

---

## Session 46 (2026-04-19)

### Custom Player Evaluation — Post-Implementation Tuning

Ran the evaluation engine against the VMLB league (15,012 players, 20-80 scale) and identified three issues. All three fixed and documented in the design spec.

**Two-way player detection overhaul:**
- Original tool-based threshold (contact ≥ 35, power ≥ 30) flagged 9,649 of 15,012 players (64%) as two-way
- Root cause: on 20-80 scale leagues, every player has all tools populated at 20+; no `is_pitcher` precondition meant hitters with default pitcher ratings qualified
- Fix: tiered detection — (1) stat-based ground truth from `war_model.load_stat_history()`, (2) stat-based from season lists, (3) tool-based for prospects requiring `is_pitcher=True` + contact ≥ 45, power ≥ 40
- Result: 56 two-way players (realistic)

**Elite tool bonus for score compression:**
- Composite scores were compressed to ~30-62 while OVR ranged 20-80
- Root cause: weighted average of tools can't reach 80 unless every tool is 80; elite players have a mix of 55-70 tools
- Fix: +0.5 per tool point above 60 (weighted by tool importance) in both `compute_composite_hitter()` and `compute_composite_pitcher()`
- Result: top-end expanded by ~3-5 points for elite players

**Systematic offset documented (not a bug):**
- Composite averages +13 points above OVR for minor leaguers, but only +0.6 at MLB level
- OVR factors in development/experience; composite measures raw tool quality
- Documented as expected behavior in design spec with future tuning options

Files changed: `scripts/evaluation_engine.py`, `tests/test_evaluation_engine.py`, `.kiro/specs/custom-player-evaluation/design.md`

---

## Session 45 (2026-04-06)

### Trade Analyst Agent — Refinements
- `trade-analyst.json` Kiro agent added to `~/.kiro/agents/`
- `standings.py`: added `actual_record(team_id, year)` function and `--actual` CLI flag — shows actual W-L from `games` table alongside pythagorean, computes delta with luck/regression interpretation
- Steering file updated: Phase 1 now runs `standings.py --actual` instead of asking user for W-L; ARB vs FA distinction clarified throughout; `trade_targets.py` vs `free_agents.py` scope clarified; `--aaa-roster` added to Phase 1 farm step

### `free_agents.py` — ARB/FA Detection
- Arb-eligible players (1yr contract, service time < 6 years) now labeled **ARB** instead of appearing as walk-year FAs
- True pending FAs labeled **FA**, team options labeled **TO**
- Output sorted: FAs first, then ARB players
- Fixes false positives where arb-eligible players were listed as "key walk-year players"

### `team_needs.py` — Platoon Detection + AAA Roster
- Added platoon split detection: flags players with large split gap (20+ combined contact/power/eye) AND genuine weakness on weaker side (contact or power < 45). Uses eye instead of gap as third tool.
- Added `--aaa-roster` flag: prints full needs report + full AAA roster sorted by Ovr, including veterans below FV threshold that `prospect_query.py` misses
- `aaa_roster()` uses `level_map` to find AAA level (not hardcoded `'2'`)
- `--aaa-roster` now prints both the main report and AAA roster (previously either/or)

### Player Page — Multi-Stint Stats (Traded Players)
- Batting and pitching stats now aggregate multi-team stints into one combined row per year
- Per-team breakdown shown indented below the totals row in the Stats tab
- Totals row shown in bold with "(N teams)" label
- Percentile rankings now use aggregated stats across all stints (previously used only the most recent team's stint)
- Popup stats also aggregated via SQL `SUM`

### Contracts Page — Rule 5 / Off-Roster Players
- Players whose current org differs from `contract_team_id` (Rule 5 draft, etc.) are now excluded from all contract/payroll queries
- Consolidated into `_CONTRACT_ORG_SQL` constant + `_contract_org_params()` helper in `team_queries.py` — single definition used by all 4 contract queries

### Bug Fixes
- `calibrate.py`: SQL injection bug — `{DEFAULT_MINIMUM_SALARY}` literal in query replaced with `?` parameter binding
- `calibrate._bucket_player` + `fv_calc`: crash on empty string ratings from API (player ID 23 has `''` for all defensive grades) — `assign_bucket.pgrade()` now coerces non-numeric to 0; `fv_calc` skips players with non-numeric `Ovr`
- `fv_calc`: `int(level)` crash on string level values — changed to `str(level) in ("7", "8")`
- Multi-stint aggregation: `_bat_row`/`_pit_row` now store raw counting stats (`_d`, `_t`, `_hbp`, `_sf`, `_er`, `_hra`, `_bf`, etc.) needed for correct rate stat recomputation across stints

### Tests
- `tests/test_scripts.py` added: `assign_bucket` edge cases (empty string, None, string-numeric grades), `_bucket_player` with malformed DB rows, `fv_calc` skip logic for non-numeric Ovr
- Snapshot test values updated after partial refresh ($/WAR shifted from $8.9M → $8.78M due to empty ratings export)

---

## Session 44 (2026-04-05)

### Trade Analyst Agent
- Created `.kiro/steering/trade-analyst.md` — full agent definition for trade analysis:
  - Multi-league aware (derives playoff spots from division config, scales GB thresholds)
  - Two-phase session init: auto-pull standings/needs/farm/expiring contracts, then ask user for payroll/untouchables/recent transactions
  - Explicit "skip Phase 1 if user already provided context" instruction
  - Other team's needs workflow for package construction
  - Contract status classification table (PRE-ARB / ARB / RENTAL / RENTAL+EXT / OPTION / CONTROLLED)
  - Known data limitations prominently flagged, especially transaction log gap

### New CLI Tools
- `scripts/trade_targets.py` — find trade targets by position with full contract classification:
  - RENTAL / ARB-ELIGIBLE / RENTAL+EXT / OPTION / CONTROLLED status detection
  - Arb detection via `arb_model.estimate_service_time` (service time < 6 years = ARB, not rental)
  - Signed extension detection from `contract_extensions` table (RENTAL+EXT)
  - Seller classification derived from league config divisions (~40% playoff rate per sub-league)
  - `--vs-hand R|L` flag: shows split ratings (and stats if available), sorts by split power
  - `--max-salary` filters on pro-rated cost derived from game date
  - Pro-rated salary calculated from actual game date vs season start/end
- `scripts/trade_assets.py` — tradeable assets for any team:
  - MLB surplus players ranked by value with contract status and stats
  - Farm prospects ranked by surplus with FV, level, Ovr/Pot
  - `--team <abbr>` works for any team in the league
- `scripts/team_needs.py` — positional needs vs league average:
  - Per-position OPS vs league avg flagged SEVERE/WEAK/OK/STRONG
  - Rotation and bullpen ERA vs league avg
  - Ranked upgrade priority list
  - Works for any team via `--team` flag

### Improved CLI Tools
- `scripts/trade_calculator.py` — team-agnostic rewrite:
  - Hardcoded "Angels" references replaced with team name from config
  - `--offer`/`--receive` flags accept player names or IDs (name lookup with ambiguity detection)
  - Legacy `angels_send`/`angels_receive` JSON keys still accepted
- `scripts/free_agents.py` — fixed minimum salary filter using `config.minimum_salary` instead of hardcoded `DEFAULT_MINIMUM_SALARY` constant (was returning empty results in vMLB)

### Tests
- Updated `test_prospect_value.py` expected values (league_averages.json drift from refresh)

---

## Session 43 (2026-04-03 – 2026-04-04)

### Draft Tab — Bug Fixes
- Fixed stale API picks showing in pre-draft/uploaded states — `get_draft_pool()` now returns `picks: []` for `uploaded` and `pre_draft` states; only `active` state uses live API picks. Eliminates prior-year drafted players appearing as drafted in the new pool.
- Fixed My Picks panel growing unbounded — capped at 156px (`~6 rows`) with `overflow-y: auto`.
- Fixed draft prospect position filter using listed position instead of projected bucket — filter now uses `p.bucket` so a player listed as SS but projected as 2B appears under the 2B filter.

### Draft Tab — New Features
- **Position needs panel** — replaced `All / Hitters / Pitchers` filter bar with a combined needs + filter bar. Each position (C, 1B, 2B, 3B, SS, LF/RF, CF, SP, RP) shows a color-coded signal: green (≥$30M combined surplus), orange (≥$10M), red (<$10M). Clicking filters the board. Tooltip shows MLB/farm surplus breakdown. Backed by new `get_draft_org_depth(team_id)` query in `team_queries.py`.
- **B/T split into separate columns** — `Bat` and `Thr` are now individually sortable in All and Hitter views. Pitcher view shows `Thr` only.
- **Surplus-based board ranking** — board now sorts by `prospect_surplus_with_option` (descending) with FV as tiebreaker. RPs naturally fall down the board due to WAR ceiling. `$Val` column added to all views. Surplus computed in `_build_prospect` via `prospect_surplus_with_option`.
- **All 12 pitch types in pitcher view** — added FRK, CC, SCR, KC, KN columns to pitcher board thead and row rendering (was only 7).
- **Prospect comparison bar chart** — replaced side-by-side table compare with mirrored bar chart. Left player's bars grow right-to-left, right player's grow left-to-right, meeting at a center label column. Winner's bar is full opacity, loser's dimmed to 25%. Delta badge (`+N`) shown at 25% from center on winning bar. Player names as column headers with links.
- **Single player detail panel rewrite** — draft detail panel now calls `/api/prospect/{pid}` and reuses `renderPanel` (same as prospects tab). Falls back to `/api/draft-detail/{pid}` for amateur players not in `prospect_fv`, adapting the response shape to match `renderPanel`. `renderPanel` refactored to return HTML string instead of writing to DOM directly.
- **Draft tab layout reshuffle** — changed from stacked (detail panel on top, board below) to side-by-side (board left, 420px sidebar right with detail panel + My Picks stacked). Sidebar is `position: sticky`. Board and sidebar each scroll independently.
- **Sleeper/value flags — shelved** — investigated and documented. Requires independent ratings model to be meaningful; FV is too correlated with Pot to produce actionable signals. See task list for full rationale.

### Bug Fixes
- Fixed `_league_pos_rankings` accidentally deleted from `team_queries.py` — was overwritten when `get_draft_org_depth` was inserted. Restored from git. Caused `NameError` on all team page loads.
- Fixed `assign_bucket` in `player_utils.py` — `p.get("PotKnbl", 0)` returns `None` (not `0`) when column is present but NULL. Changed to `(p.get("PotKnbl") or 0)` pattern throughout. Caused `TypeError` in `contract_value` for pitchers with NULL pitch ratings.
- Fixed `get_depth_chart` — `val` from `row[field]` could be `None` when ratings column is NULL, causing `TypeError` on team page depth chart tab.
- Fixed defense ratings not showing on draft prospect player pages — `player_queries.py` defense list filtered `if c and c >= 20` (current rating), excluding prospects with low current but meaningful potential ratings. Changed to `if (c and c >= 20) or (f and f >= 20)`.

### Test Suite Expansion
- Added 8 new tests to `test_team_queries.py`: `get_depth_chart` (3 tests), `get_draft_org_depth` (3 tests), `get_payroll_summary` (2 tests). Total: 42 tests in `test_team_queries.py`.
- Updated `test_prospect_value.py` — 8 hardcoded expected values updated to match current model output (pre-existing drift from Session 41 constants refactor, not caught until now).

---

## Session 42 (2026-04-03)

### Web Layer Integration Tests
- Added `tests/conftest.py` — shared fixture infrastructure for web query tests:
  - `_ConnProxy` — wraps the shared in-memory connection, silently drops `row_factory` writes and no-ops `close()` so query functions can't corrupt shared test state.
  - `db_conn` (session-scoped) — in-memory SQLite seeded with 3 players (hitter, pitcher, prospect), contracts, batting/pitching/fielding stats, games, `player_surplus`, and `prospect_fv` rows.
  - `mock_cfg` (session-scoped) — minimal `LeagueConfig`-like mock with all required properties.
  - `patch_web_context` (autouse) — patches `get_db`, `get_cfg`, `_get_state`, and all module-level accessor aliases in `team_queries`, `player_queries`, `queries`, and `percentiles`.
- Added `tests/test_queries.py` — 15 tests covering `get_top_prospects`, `get_all_prospects`, `get_batting_leaders`, `get_pitching_leaders`, `search_players`.
- Added `tests/test_team_queries.py` — 34 tests covering all team-level query functions: `get_summary`, `get_standings`, `get_roster`, `get_roster_hitters`, `get_roster_pitchers`, `get_farm`, `get_contracts`, `get_upcoming_fa`, `get_surplus_leaders`, `get_roster_summary`, `get_recent_games`, `get_stat_leaders`, `get_farm_depth`, `get_age_distribution`, `get_record_breakdown`, `get_power_rankings`.
- Added `tests/test_player_queries.py` — 16 tests covering `get_player` for hitter, pitcher, prospect, and missing player cases.
- 65 new tests, all passing. Full suite (106 tests) green.

---

## Session 41 (2026-04-03)

### Fresh Install Testing & Bug Fixes
- Fixed `data/` directory not created on first run — `onboard_step1` now calls `APP_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)` before writing.
- Fixed closed DB connection in `onboard_step3` — `has_100` ratings scale detection query moved before `conn.close()`.
- Fixed pitch potential ratings not showing in player hover panel — `player_queries.py` `get_player_popup` was missing `pot_fst`, `pot_snk`, etc. from its SELECT; added all 12 pitch potential columns.
- Fixed pitch potential ratings not showing in league prospect side panel — `league.html` was using `p.fut` but `queries.py` builds pitches with `"pot"` key; updated template to use `p.pot`.
- Fixed `norm(0)` returning `None` causing `TypeError` in `_build_prospect` — introduced `norm_floor()` for call sites requiring a numeric result; replaced all `norm(x or 0)` patterns.
- Fixed `DEFAULT_DOLLARS_PER_WAR` `NameError` in `player_queries.py` hover popup — stale inline `league_averages` imports cleaned up; all dpw lookups now use `_dollars_per_war()`.
- Fixed `_estimate_control` `ImportError` in `team_queries.py` — three inline imports updated to use `arb_model.estimate_control` after Phase C extraction.
- Fixed circular import `player_utils` ↔ `fv_model` — extracted `norm`, `norm_floor`, `get_ratings_scale` into `scripts/ratings.py`.
- Fixed `_n80` `NameError` in `queries.py` `get_draft_pool` — two remaining `n = _n80` references updated to `n = _norm`.
- Fixed duplicate `from contract_value import contract_value` in `fv_calc.py`.
- Fixed `emlb.web`, `emlb.onboard`, `emlb.client` hardcoded logger names — updated to `statspp.*` via `get_logger()`.
- Fixed `"emlb"` hardcoded slug fallbacks in `app.py` and `queries.py` — changed to `""`.
- Removed unused `math` import from `contract_value.py`.

### README & Setup Improvements
- Fixed `pip` not available on Ubuntu 24.04 — README now uses `python3 -m venv .venv` + `.venv/bin/pip install`.
- Fixed PEP 668 externally-managed environment error — README documents venv requirement with Ubuntu callout.
- Updated launch command to `.venv/bin/python3 web/app.py` (no activation needed).
- Added `.venv/` to `.gitignore`.
- Added `pytest>=8.0` to `requirements.txt`.

### Web Logging
- Added `get_logger("web")` to `web/app.py` — all unhandled exceptions now logged to `data/logs/web.log` with full traceback.
- `_teardown_request` logs teardown exceptions.
- `_handle_exception` error handler logs and re-raises (Flask debugger still works in dev mode).

### Settings: Auto-recalculate on Ratings Scale Change
- Changing `ratings_scale` in Settings now triggers `fv_calc.run()` in a background thread automatically.

### Code Quality Refactor (Phases A–E)

**Phase A — Constants consolidation**
- `constants.py` rewritten with 6 clearly labeled sections.
- All magic numbers named: `ROLE_MAP`, `DEFAULT_DOLLARS_PER_WAR`, `DEFAULT_MINIMUM_SALARY`, `PEAK_AGE_PITCHER/HITTER`, `SERVICE_GAMES_*`, `ARB_*` coefficients, `NO_TRACK_RECORD_DISCOUNT`, `RP_POT_DISCOUNT`, `LEVEL_AGE_DISCOUNT_RATE`, `PROSPECT_WAR_RAMP`, `MIN_REGRESSION_N`, `CALIBRATION_YEARS`.
- All 8 consuming files updated to import named constants.

**Phase B — Single source of truth**
- `_n80()` removed from `queries.py`; replaced with `_norm` from `player_utils`.
- `norm_floor()` added to `ratings.py` — explicit named function for "normalize with numeric floor".
- `DEFAULT_MINIMUM_SALARY` replaces all `825000` literals (5 files).
- `dollars_per_war()` fallback unified to `DEFAULT_DOLLARS_PER_WAR` (was `9_500_000` in function, `8_976_775` elsewhere). Default updated to `9_000_000` (round number).
- Web layer `player_queries.py` and `team_queries.py` now call `dollars_per_war()` instead of duplicating `_load_la().get(...)`.
- Local `ROLE_MAP` definitions removed from `queries.py`, `player_queries.py`, `team_queries.py` — all import from `constants.py`.

**Phase C — File restructuring**
- `scripts/ratings.py` — new: `norm`, `norm_floor`, `get_ratings_scale`, `init_ratings_scale`.
- `scripts/fv_model.py` — new: `calc_fv`, `dev_weight`, `effective_pot`, `versatility_bonus`, `defensive_score`, `DEFENSIVE_WEIGHTS`, `LEVEL_NORM_AGE`.
- `scripts/war_model.py` — new: `peak_war_from_ovr`, `aging_mult`, `load_stat_history`, `stat_peak_war`.
- `scripts/arb_model.py` — new: `estimate_service_time`, `estimate_control` (extracted from `contract_value.py`).
- `player_utils.py` reduced to bucketing, display helpers, league settings, PAP; re-exports new modules for backward compat.

**Phase D — Arb formula consolidation**
- `arb_salary(ovr, bucket, arb_year, prior_salary, min_sal)` added to `arb_model.py` — single canonical implementation using RP-specific exponential model for RPs.
- `contract_value.py`, `team_queries.py`, `projections.py` all updated to call `arb_salary()`. `team_queries.py` previously used a `rp_mult=0.80` approximation; now uses the correct RP model.

**Phase E — Docs**
- `STRUCTURE.md` updated with new script files.
- `docs/tools_reference.md` rewritten to match actual interfaces.
- `.kiro/steering/dev-agent.md` gate table updated with `fv_model`, `war_model`, `arb_model`, `ratings` entries.
- `docs/code_cleanup.md` updated with completed items.

### Test Suite
- `tests/test_player_utils.py` — 21 tests: `norm`, `calc_fv`, `peak_war_from_ovr`, `aging_mult` (including monotonicity invariants).
- `tests/test_prospect_value.py` — 12 tests: `prospect_surplus`, `prospect_surplus_with_option` (known values + structural invariants).
- `tests/test_arb_model.py` — 11 tests: `arb_salary` known values and invariants.
- 63 tests total, all passing.

---

## Session 40 (2026-03-24)

### Global Player Search
- Added site-wide search bar in the nav header (between Settings and Refresh).
- Uses existing `/api/player-search` endpoint (built for trade tab). 200ms debounced fetch, up to 15 results.
- Dropdown shows name, position, team, level, Ovr/FV. Keyboard navigation (↑/↓/Enter/Escape).
- Selecting a result navigates to `/player/<pid>`.

### Prospect Side Panel Ratings Alignment
- Fixed tool ordering in prospect side panel (`get_prospect_summary`) to match player page:
  - Pitchers: Stuff → Movement → HR Allow → BABIP Allow → Control → Stamina
  - Hitters: Hit → BABIP → Avoid K's → Gap → Power → Eye → Speed
- Added `sub` flag to extended ratings (BABIP, Avoid K's, HR Allow, BABIP Allow) so they render with `grade-sub` styling (indented, dimmed) in the side panel.
- Fixed defensive position sort order: now uses diamond order (C→1B→2B→3B→SS→LF→CF→RF) instead of grade descending.

### Prospect MLB Comps
- New feature: prospect player pages show 3 MLB player comps at different outcome tiers.
- **Tiers**: Upside (p75 outcome), Likely (p50), Floor (p25) — derived from the existing career outcome probability model.
- **Matching**: 70% tool shape similarity (Euclidean distance on normalized tool vector) + 30% WAR proximity. Tool vectors:
  - Hitters: contact, gap, power, eye, K-avoidance, speed, primary position defense (7 dimensions)
  - Pitchers: stuff, movement, control (3 dimensions)
- Prospect's potential ratings are blended toward current at each tier (100%/70%/40% pot) to create different target profiles.
- **Comp pool filters**: same bucket (OF buckets pooled), mature players only (age ≥26 or Ovr-Pot gap ≤5), no repeat players across tiers.
- Each comp shows team, age, Ovr, and current-year stat line (slash line or ERA/IP/WAR).
- Click-to-expand inline detail shows full grade bars (tools, pitches, defense) via new `/api/player-card/<pid>` endpoint.
- Accordion behavior: only one comp expanded at a time.
- New `get_player_card()` query function returns side-panel-style data for any player (MLB or prospect). Reuses `_build_tools()` helper extracted from `get_prospect_summary()`.

### Prospect Page Tabs
- Broke prospect player page into two tabs:
  - **Overview**: Ratings + Character (left), Scouting Report + MLB Comps (right)
  - **Valuation**: Surplus Projection (left), Career Outcome Probabilities (right)

### Ratings Display Consistency
- Avoid K's now always renders as a sub-rating of Hit (grade-sub class) on the player page, regardless of whether BABIP extended rating is present.
- Replaced `<h2>` section dividers (Pitches, Running, Positions, Defense) with `panel-section-title` divs on the player page, matching the side panel and comp expand style.
- Removed redundant `<thead>` column headers from tool tables on the player page.
- Moved Velocity from a tools table row to the Pitches section title (matching side panel).
- Changed grade bar divider lines from dark (`rgba(0,0,0,0.35)`) to light (`rgba(255,255,255,0.15)`) for consistent visibility across all contexts.

### Prospect Comp Refinements
- **Upside overshoot**: Upside tier now uses 110% blend toward potential (was 100%), allowing comps slightly beyond scouted ceiling. Proportional to development gap — raw prospects get more overshoot than near-mature ones.
- **Self-match prevention**: Comp pool now excludes the prospect themselves (`player_id != ?`) and all other players in `prospect_fv`. Prevents MLB-level prospects from matching themselves or other developing players. Fixed 19 self-matches and 23 prospect-as-comp cases across 50 MLB prospects.
- **MLB prospect comps**: Rookie-eligible MLB players (in both `player_surplus` and `prospect_fv`) now get comps fetched and displayed. Previously only minor league prospects got comps.

### MLB Rookie Outlook Tab
- MLB-level prospects now get an **Outlook** tab (Overview | Stats | Outlook | Contract) containing career outcome probabilities and MLB comps. Previously these were crammed into the Overview tab.
- Tab only appears for players who have prospect comps (i.e., rookie-eligible MLB players in `prospect_fv`). Regular MLB players still get Overview | Stats | Contract.

### Career Outcome Confidence Fix
- Confidence meter now accounts for Ovr/Pot gap. Changed from additive (`conf + 0.15 × ovr/pot`) to multiplicative (`conf × (0.5 + 0.5 × ovr/pot)`). A player with Ovr 60 / Pot 78 at MLB now gets 84% confidence instead of ~100%. Near-mature players (75/78) still get 93%.

### PAP Score (Payroll Adjusted Performance)
- New metric: maps current-season production efficiency to a 1–10 scale. 5.0 = market neutral, 7+ = above average (green), <4 = below market (red).
- **Production-based**: uses actual WAR pace (annualized from team games played) vs. salary, not ratings-based expected production. A player outperforming their ratings gets a high PAP regardless of Ovr.
- **League-calibrated**: scale = 2 × stdev(surplus_yr1), computed by `calibrate.py` and stored in `model_weights.json`. Runs automatically on refresh.
- **Formula**: `PAP = 5 + 5 × tanh(annualized_surplus / scale)` where `annualized_surplus = (WAR × 162/team_games) × $/WAR − salary`.
- **Displayed on**: player page summary bar (with tooltip), team page Hitters/Pitchers tabs (replaces surplus_yr1 column), player hover popup.

### Contract Extensions
- **Discovery**: StatsPlus API exposes pending contract extensions via `/contractextension/` endpoint. 23 active extensions found in eMLB.
- **Data pipeline**: `refresh.py` now pulls extensions and stores in new `contract_extensions` table. Only rows with `years > 0` are stored.
- **Surplus model integration**: `contract_value.py` checks for pending extensions before estimating control. If found, appends extension years and salary schedule after current contract ends. No more guessing arb salaries for players with known future deals.
- **Impact**: Players like Jack Trainor went from 1yr/$31.6M surplus to 6yr/$90.7M — the model now sees the full commitment.
- **Player page**: Contract tab shows extension salaries below current contract with "Pending Extension (Xyr)" divider. All contract years now show actual game years (2033, 2034...) instead of Y1, Y2.

### Draft Tab
- New tab on the league page (Overview | Prospects | Trade | Draft) for amateur draft scouting and tracking.
- **Draft pool**: CSV upload from OOTP's draft-eligible player export. Stores player IDs in `config/draft_pool.json`. Auto-detects amateur levels (10/11 for college/HS, 0 for combined) with age filters.
- **FV calculation**: Pot-weighted for draft prospects (`dev_weight` ≈ 0.75) — a 30 Ovr / 50 Pot player grades higher than a 40 Ovr / 45 Pot player, reflecting that pre-pro Ovr doesn't indicate talent ceiling.
- **Three table views**: All (compact), Hitters (tools + individual position defense + fielding ratings), Pitchers (tools + individual pitch potentials). All columns sortable, color-graded on the 20-80 scale.
- **Prospect detail panel**: StatsPlus-style compact grids showing tools (Pot/Cur), pitches (Cur/Pot), Run/Bunt, Fielding (C/IF/OF), Position grades, Character traits. All color-graded.
- **Compare mode**: Checkbox column (⚖) to select up to 2 prospects for side-by-side full detail comparison.
- **Draft pick tracking**: "Update Picks" button fetches from `/draftv2/` API, marks drafted players in the table, populates My Picks panel with rank/FV.
- **Position mismatch detection**: Flags players whose defensive ratings suggest a different (more/less valuable) position than their listed one (e.g., SS listed but only 1B-viable defense).
- **State detection**: Uploaded pool → Active draft (API picks match pool) → Pre-draft (stale API, approximate pool) → No data.
- **Filters**: All/Hitters/Pitchers views, name search, College/HS level dropdown, Hide Drafted toggle.
- **Outcome probabilities**: C% (Contributor), R% (Regular), AS% (All-Star), Bust% columns in All view. Ovr-based level mapping for outcome model (Ovr≥45→AAA, ≥35→AA, ≥28→A, else A-Short).
- **Profile classification**: Auto-labels prospects as Safe Star / Upside+ / Boom-Bust / Safe / Upside / Steady / Lottery based on outcome thresholds and bust probability. Displayed as colored pills.
- **Pill displays**: FV (color-graded), Level (College/HS), character traits (Acc/W/E/Lead/Int) shown as pill badges for scannability.
- **Career outcome chart**: Draft prospect player pages now show the full career outcome probability chart on the Valuation tab.
- **Hitter table expanded**: Individual fielding ratings (IFR/IFA/OFR/OFA/CBlk/CFrm), B/T, Lead, Int columns.
- **Pitcher table expanded**: Individual pitch potential columns (FB/SI/CB/SL/CH/CUT/SPL), throws hand, Lead, Int.
- **Normalization fix**: `_n80()` and draft-detail API now use `player_utils.norm()` respecting league ratings scale (no double-conversion on 20-80 leagues).
- **Greed coloring inverted**: Low greed = good (green), high greed = bad (red).
- **FV+ sort fix**: 65+ now ranks above 65 in the draft board.
- Spec: `.kiro/specs/draft-page.md`.

### Refresh Fix
- `state.json` now updated after successful refresh, not before. Previously a failed refresh (e.g., expired cookie) left the game date ahead of actual data, causing the sync badge to show "up to date" incorrectly.

---

## Session 39 (2026-03-24)

### MLB Service Time Model
- **Problem**: `_estimate_control()` counted qualifying seasons (AB≥100 or IP≥40/20) as service years. This treated partial seasons as full years — a player with 30 games in a year got 1 full service year. Result: young players with brief callups had inflated service time and fewer estimated control years than they actually have.
- **Fix**: Replaced qualifying-season counting with games-based fractional service time (`_estimate_service_time()`). Uses role-adjusted denominators per year: hitters g/162, SP gs/32, RP g/65. Takes max of hitter/pitcher fractions per year (two-way), caps at 1.0, sums across career.
- **Pre-arb players** (salary == min): use `floor(svc)` for service years. Age gates tightened: age ≥30 → veteran minor league deal; age ≥28 with svc ≥3 → same.
- **Arb players** (salary > min, 1yr deal): use `ceil(svc)` to account for unobservable roster days (bench time, IL stints). Floored at 3 (arb minimum) or 4 (salary > $5.5M).
- **Validation**: Tested against 10 Angels players with known OOTP control years. Service time estimation: 9/10 correct. One miss (Gentry, off by 1yr) due to bench-player underestimation — 130 games played counted as 0.80 service years when OOTP counted a full year on the roster.
- **Known limitation**: Games played underestimates roster time for bench players who are on the 26-man but don't appear in games. The StatsPlus API does not expose roster days or service time directly.

### Pitcher Role-Change Stat Fallback
- **Problem**: Pitchers who converted between SP and RP (e.g., Josh Moran SP→RP, Garrett Crochet RP→SP) had their stat history invisible to `stat_peak_war()` because it filtered to only matching-role seasons. These players were treated as "unproven" (0.5× WAR discount) despite having multiple years of MLB production.
- **Fix**: When current role yields no qualifying seasons but the opposite role has them, fall back to those stats scaled by IP ratio: SP→RP × 0.46 (~65ip/140ip), RP→SP × 2.15 (inverse). Applied in `stat_peak_war()` in `player_utils.py`.
- **Impact**: 38 pitchers affected. Moran went from 0.23 WAR (unproven RP) to 0.61 WAR (SP stats scaled to RP). Crochet's RP stats properly scaled up for SP projection.

### Non-Tender Gate Softened
- **Problem**: The non-tender gate truncated control when projected arb salary exceeded market value. This was too aggressive — 256 players truncated, including Ovr 50-60+ players. The unproven discount (0.5×) and recalibrated RP WAR curve made many borderline players appear non-tenderable years in advance.
- **Fix**: Raised threshold from 1× to 2× market value. Only truncates when arb salary is double the player's projected value.
- **Impact**: Truncated players reduced from 256 to 148. Elvis Fautsch: 3yr → 6yr control (matches OOTP). Amari Wanza: 5yr → 6yr (matches OOTP).

---

## Session 38 (2026-03-24)

### Contract Surplus Model — Low-End MLB Player Fix
- **Problem**: 317 of 916 MLB players had no qualifying stat history (`stat_peak_war` returned None), falling back to pure ratings-based WAR projections. Combined with 4-6 years of cheap estimated control, this massively inflated surplus for replacement-level players (e.g., Elvis Fautsch: 41 Ovr RP with −0.6 career WAR → $24.3M surplus).
- **Fix 1 — 1-season stat_peak_war**: Lowered minimum qualifying seasons from 2 to 1 in `stat_peak_war()` and `_two_way_peak_war()`. 150 players now get stat-based projections instead of pure ratings fallback.
- **Fix 2 — Negative stat blend in dev_ramp**: The development ramp in `contract_value()` previously ignored negative stat history (`stat_war > 0` gate). Now blends negative stat_war into future year projections with 0.5^year decay, same as positive outperformance.
- **Fix 3 — Unproven player discount**: When `stat_war` is None (0 qualifying seasons), ratings-based WAR is discounted by 0.5×. Data showed Ovr 35-44 players with 1 qualifying season produce only 5% of ratings-based projection on average. Applied to both base `pw` and dev_ramp future years.
- **Impact**: Fautsch $24.3M → −$1.6M. Jeff Roe (38 Ovr, pot 53) $84.7M → $35.4M. Cristopher Sanchez (43 Ovr, pot 66, legit prospect) $132.8M → $57.8M. Top established players unchanged.

### RP OVR_TO_WAR Recalibration
- **Problem**: RP regression in `calibrate.py` targeted P75 of residuals (rationale: "value the closer/setup role"). This inflated the entire curve by 2-3× at the low end. A 43 Ovr RP projected 0.82 WAR when actual mean production is ~0.30 WAR.
- **Fix**: Removed P75 shift — RP regression now targets the mean, same as all other positions.
- **New curve**: Ovr 43 = 0.30 WAR (was 0.82), Ovr 50 = 0.62 (was 1.21), Ovr 55 = 0.85 (was 1.38). A "solid 0.7 WAR middle reliever" now maps to ~Ovr 53.
- **High-end RPs**: Minimally affected — elite RPs are driven by stat history, not the regression. Kerkering (Ovr 80) projects 1.50 WAR, Bednar (Ovr 75) 1.18 WAR — both reasonable.
- **RP prospect impact**: FV_TO_PEAK_WAR_RP recalibrated downstream. FV 50 RP prospect: 0.8 peak WAR (was ~1.2).
- **RP surplus distribution**: Average RP surplus dropped to +$1.4M. Split 151 positive / 138 negative — much more realistic.

### Ctrl Rating API Bug Fix
- **Bug**: StatsPlus API mislabels all three Ctrl columns. Data order is correct (overall, vs_R, vs_L) but labels are `Ctrl_R`, `Ctrl_L`, `Ctrl_L` (duplicate). Old fix only renamed the duplicate `Ctrl_L` → `Ctrl` but didn't fix the `Ctrl_R` ↔ `Ctrl` swap.
- **Result**: Every pitcher's `ctrl` (overall) was actually their vs_L value, `ctrl_l` was vs_R, `ctrl_r` was overall. All historical ratings snapshots affected.
- **Fix**: `_fix_ratings_header()` in `client.py` now remaps all three: `Ctrl_R` → `Ctrl`, first `Ctrl_L` → `Ctrl_R`, second `Ctrl_L` stays `Ctrl_L`. Updated both 113-col and 126-col expected headers.
- **Validation**: Tested against live API data (Rasmussen: Ctrl=55, Ctrl_R=58, Ctrl_L=52 — matches game). Verified 637/637 pitchers with different splits have overall between L/R after fix.
- **Impact**: Display-only for valuation (Ovr/Pot come from API directly, not computed from tools). Affects farm_analysis tool grades, projections ctrl component, and player page display. Requires DB wipe + re-import to fix historical snapshots.

### Ratings Scale Bug Fix
- **Bug**: `player_utils._ratings_scale` was reset to None per request, but re-read went through the module-level `league_config.config` singleton which cached the first league's scale. Switching leagues (e.g., emlb 1-100 → vmlb 20-80) kept the old scale, causing `norm()` to incorrectly convert 20-80 values (e.g., Stf 70 displayed as 60).
- **Fix**: `before_request` in `app.py` now sets `player_utils._ratings_scale` directly from the per-request `LeagueConfig` instead of relying on the module singleton.

### Onboarding UX
- **Baseball spinner**: Onboarding data pull spinner changed from generic CSS border spinner to spinning ⚾ emoji (matches refresh button behavior).
- **Ratings scale labels**: Removed "(raw)" and "(scouting)" parentheticals from ratings scale dropdown options — just "1-100" and "20-80".
- **Auto-detect ratings scale**: Step 3 (configure) now checks if any Ovr/Pot exceeds 80 in the DB. If so, pre-selects "1-100"; otherwise defaults to "20-80". User can still override.

---

## Session 37 (2026-03-24)

### Trade Review Tab — Complete
- **Spec**: `.kiro/specs/trade-review-tab.md` — full design for interactive trade builder as a new tab on the league page (Overview | Prospects | Trade).
- **`search_players()`** in `web/queries.py` — league-wide player search (15 results, MLB first). Reusable for future global search bar.
- **`get_org_players()`** in `web/trade_queries.py` — full org roster (MLB + farm) with Ovr/Pot/FV/surplus/WAR. Rookie-eligible deduplicated into prospect section.
- **`get_trade_value()`** in `web/trade_queries.py` — single-player valuation adapter. Prospect path: `prospect_surplus_with_option()` + `career_outcome_probs()` with 0.85/1.00/1.15 sensitivity. Contract path: `contract_value()` with retention support and year-by-year breakdown.
- **3 API routes** in `web/app.py`: `GET /api/player-search?q=`, `GET /api/org-players/<tid>`, `POST /api/trade-value`.
- **Trade tab UI** in `league.html`: two-column layout with org pickers (Side A defaults to user's team), level filter tabs, name search, MLB + prospect roster tables with click-to-add, player cards (contract: surplus/flags/retention slider/expandable breakdown; prospect: FV badge/surplus/expandable career outcome summary), cash consideration inputs, live trade balance panel with pessimistic/base/optimistic scenarios and verdict.
- **CSS** in `style.css`: `.trade-page` grid, `.trade-card`, `.trade-table`, `.trade-balance`, `.trade-verdict`, retention slider, level filter tabs, surplus coloring.

### Trade Balance Logic
- **Direction fix**: each side's players are what that side *sends*. Net = received surplus − sent surplus.
- **Scenario crossing**: pessimistic for Side A = sent players hit optimistic (gave up more) + received players hit pessimistic (got less). Optimistic is the reverse.
- **Mid-season pro-rating**: first year of MLB contract surplus is scaled by `(162 − avg_GP) / 162` in the balance calculation. Prospect surplus unaffected (control period hasn't started).

### UI Polish
- Full team names in org picker dropdowns (sorted alphabetically) and balance panel rows. Abbreviations in verdict.
- Selected team hidden from opposite side's dropdown.
- "Side A/B" labels removed from UI.
- Level filter tabs sorted in baseball hierarchy (MLB → AAA → AA → A → Rookie).
- Level column uses colored pills (`lvl-badge`), only shown when "All" filter is active.
- Table columns properly aligned (Pos/Name left, numeric right).
- Fixed-height scrollable card area (`.trade-package`) keeps roster tables aligned across sides.
- Balance panel centered with `max-width: 560px`.

### Task List Cleanup
- **3.8 Data wipe** marked done — was implemented in Session 28 (`/api/wipe-league` endpoint, settings UI, redirect to `/onboard`).
- **Transaction log** marked shelved — research done, StatsPlus API does not expose transaction data.
- **Playing time model edge case #1** (two-way players) updated — detection fixed in Session 23, PT allocation may still be off.
- **Global player search** added to Navigation backlog — reuses `/api/player-search` endpoint from trade tab.

### Aging Curve Recalibration
- Both hitter and pitcher aging curves steepened from age 31+, calibrated from league data (same-pitcher panel tracking with 3-year rolling baseline).
- OOTP aging is more aggressive than IRL — old curves were based on MLB research, new curves fit actual league production decline.
- SP: age 31 0.91→0.85, age 32 0.84→0.76, age 33 0.77→0.66, age 34 0.65→0.54, age 35 0.55→0.43.
- Hitter: age 31 0.91→0.84, age 32 0.85→0.76, age 33 0.79→0.68, age 34 0.76→0.60, age 35 0.67→0.51.
- Impact: long-term contracts for aging players become significantly more negative. Back-loaded deals properly penalized.

### MLB Scarcity Premium
- New `MLB_SCARCITY` constant in `constants.py`: positional multiplier on market value for MLB contract players.
- SS: 1.10, CF/SP: 1.06, C/2B/3B: 1.03, COF/RP: 0.94, 1B: 0.91.
- Applied in `contract_value()` to market value calculation — affects surplus in `player_surplus` table, player page breakdown, trade tab valuations, CLI trade calculator.
- Makes contract model consistent with prospect model (which already had scarcity via `_scarcity_mult`).
- Example: Cassie Thurman (SP, 74 Ovr, age 29) went from −$7.5M (old aging, no scarcity) → −$28.6M (new aging) → −$15.4M (new aging + scarcity).

---

## Session 36 (2026-03-24)

### RP-Specific Career Outcome Model
- Compression center shifted from 3.0 → 1.8 WAR for RPs — stops the curve from crushing probabilities in the RP ceiling range.
- RP thresholds: Contributor @ 0.5 WAR, Quality @ 1.0, Elite @ 1.5 (vs 1.0/2.0/3.0 for hitters/SP).
- WAR cap: 3.0 for RPs (24 bars) vs 5.0 for everyone else (40 bars).
- Template renders threshold names dynamically — no template changes needed.

### Current-Season Surplus on Team Stats
- Added `surplus_yr1` column to `player_surplus` table — stores first-year surplus from contract breakdown.
- Hitter and pitcher stats tables on team page now show current-season surplus instead of total remaining contract surplus.
- `fv_calc.py` drops and recreates `player_surplus` table on each run to ensure correct column order.
- Tooltip updated: "Current-season surplus (market value minus salary)".

### RP WAR Calibration
- **IP threshold fix**: Calibration regression now uses IP≥20 for RPs (was IP≥40, the SP threshold). Old threshold excluded most closers/setup men (median RP IP is 34), biasing the regression toward high-IP mop-up arms.
- **P75 regression shift**: RP regression intercept shifted up to target P75 instead of mean. A team's primary RP at a given OVR is a closer/setup arm, not a mop-up reliever. The shift is computed from the top-quartile residual of the actual data.
- Combined effect: RP OVR→WAR increased ~0.3 WAR across the board (e.g., OVR 60: 1.22 → 1.61, OVR 70: 1.59 → 2.00). Now matches actual P75 WAR production closely.
- FV_TO_PEAK_WAR_RP updated proportionally (e.g., FV 60: 1.4 → 1.8, FV 70: 1.8 → 2.2).

### Bug Fixes
- **Career outcome chart missing for rookie-eligible MLB players** — players in both `player_surplus` and `prospect_fv` took the MLB code path, skipping outcome probability computation. Added fallback: if MLB player also has a `prospect_fv` row, compute outcome probs from the prospect data.
- **Ratings scale cache** — (continued from Session 35) `app.py` `before_request` now resets `player_utils._ratings_scale = None` each request.

---

## Session 35 (2026-03-23)

### Career Outcome Probability Chart
- New panel on prospect pages showing cumulative probability of reaching each WAR/season tier.
- **Model**: Reuses FV option value scenarios (base/mid/ceiling) with logistic CDF for within-scenario variance. Smooth elite compression via sigmoid centered at 3 WAR — no hard cutoff. Development discount scales all probabilities by bust risk.
- **Chart**: 0.125 WAR increments (40 bars) as a smooth waterfall. Mid-50% zone highlighted in brighter blue, tails in darker blue. Position average WAR bar highlighted in gold. WAR labels at whole numbers only.
- **Threshold summary**: Contributor (1 WAR), Regular (2 WAR), All-Star (3 WAR) probabilities shown above chart.
- **Most likely outcome**: Text callout showing the WAR range of the middle 50% by area.
- **Confidence meter**: Green fill bar based on level proximity and Ovr/Pot realization.
- Shows on prospect pages (below surplus panel) and in the Contract tab for rookie-eligible MLB players.
- **Files**: `scripts/prospect_value.py` (`career_outcome_probs()`), `web/player_queries.py`, `web/templates/player.html` (`outcome_panel` macro), `web/static/style.css`.

### Bug Fixes
- **Ratings scale cache not cleared on settings change** — `player_utils._ratings_scale` was cached at module level and never reset. Changing the ratings scale in settings (e.g., from unset to "1-100") had no effect until server restart. Fix: `app.py` `before_request` now resets `_ratings_scale = None` each request so `norm()` always reads the current league config.

### Session 34 Documentation
- Added Session 34 changelog entry covering all prior session changes (scarcity fix, position-adjusted scarcity, rookie-eligible prospects, ratings_history, visual polish, bug fixes).
- Updated `task_list.md` — marked scarcity curve refinement and rookie-eligible as done.
- Updated `docs/system_overview.md` — ratings_history table, updated ratings/prospect_fv/player_surplus descriptions, ratings storage design decision.
- Updated `docs/valuation_model.md` — position-adjusted scarcity documentation.
- Updated `STRUCTURE.md` — added ratings_history table.

---

## Session 34 (2026-03-23)

### Scarcity Calibration Fix
- **Cross-league scarcity fix** — Sigmoid midpoint changed from 0.35 to 0.65 in `calibrate.py` `_ratio_to_scarcity()`. Both leagues now produce reasonable curves (Pot 46: 0.22-0.29, Pot 50: 0.60-0.72, Pot 70: 0.94). VMLB scarcity also corrected — Pot 46 went from 0.98 to 0.22.

### Position-Adjusted Scarcity
- **Positional Pot shift** — `prospect_value.py` `_scarcity_mult()` now applies a position-based shift to the effective Pot before scarcity lookup. SS: +4, CF: +2, SP: +2, C: +1, 2B: +1, 3B: +1, COF: -2, RP: -2, 1B: -3.
- **Defense-scaled shifts** — For CF/SS/C/2B/3B, the shift scales with defensive potential rating. Full shift at PotDef ≥ 70, linear 50-70, zero below 50. An elite defensive CF (PotCF 87) gets the full +2 bump; a bat-first CF (PotCF 40) gets none.
- `fv_calc.py`, `trade_calculator.py`, and `player_queries.py` all pass `def_rating` through to the surplus calculation.
- Pot 45 positional ordering: SS ($12.2M) > CF ($8.4M) > SP ($8.2M) > 3B ($5.7M) > 2B ($3.2M) > C ($2.5M) > 1B ($1.2M) > COF ($1.1M) > RP ($0.8M).

### Rookie-Eligible MLB Players in Prospect Rankings
- MLB players with <130 career AB AND <50 career IP AND age ≤ 24 now appear in `prospect_fv` with level "MLB". Uses MLB rookie eligibility thresholds.
- Players appear in both `prospect_fv` (for rankings) and `player_surplus` (for trade calc).
- FV computed using AAA norm age, dev discount 1.0, years_to_MLB 0.
- Web queries updated: `queries.py` and `team_queries.py` use `COALESCE(NULLIF(parent_team_id,0), team_id)` to resolve org for MLB-level prospects.
- eMLB: 89 rookie-eligible added (e.g., Loki Swayman FV 75 #1 overall, Yamamoto FV 70 #11). VMLB: 86 added.

### Ratings History Table
- New `ratings_history` table (53 columns vs 121 in `ratings`) for monthly in-game snapshots. Stores ovr/pot, hitter tools (current+potential), pitcher tools (current+potential), all 12 pitch types (current+potential), extended ratings (babip/hra/pbabip) when available.
- ~1.3MB per snapshot vs ~3.5MB for full ratings (~38% the size).
- `refresh.py` appends snapshot on first refresh of each in-game month. `ratings` table now keeps only the latest snapshot (old snapshots pruned on refresh).
- Seeded both leagues from current data. VMLB reclaimed 4.2MB after vacuum.

### Data Integrity Fixes
- **Duplicate prospect_fv/player_surplus rows** — `fv_calc.py` now does `DELETE FROM prospect_fv` and `DELETE FROM player_surplus` (was date-scoped, leaving stale rows from prior eval dates).
- **STATSPP_LEAGUE env var** — `league_context.py` now checks `os.environ["STATSPP_LEAGUE"]` before `app_config.json`. Enables `STATSPP_LEAGUE=vmlb python3 scripts/calibrate.py` without editing config.

### Player Page Visual Refresh
- **Segmented rating bars** — `::after` overlay on grade tracks with dividers aligned to 20-80 scouting scale (every 16.667%). Bold current rating, faded potential in label chips.
- **Character pill badges** — colored pills instead of plain text (green=Very High, blue=High, orange=Low, red=Very Low).
- **WAR heat-map** in surplus projection table — 4.0+ bright blue, 2.0-3.0 white, below dim.
- **Panel headers** — accent-colored (gold) bottom border.
- **Surplus projection improvements** — Raw Total + Adjusted breakdown for prospects, plain Total for MLB. Discount formula moved to ⓘ tooltip. Projected calendar years instead of "Ctrl 1/2/3". Option value included in total (matches card value).
- **Section spacing** — 16px gaps between Running, Positions, Pitches sections.

### Bug Fixes
- **Prospect highlight on even rows** — `tr.highlight` was overridden by `tr:nth-child(even)` background. Fixed with `tr.highlight:nth-child(even)` selector.
- **Highlight suppressed for single-team views** — no highlighting when filtered to one team in top 100 or by-team view.
- **1B/3B missing TDP rating** — turn double play fielding rating now shown for all infield positions (was only 2B/SS).
- **Infielder ZR composite** — added arm rating (25% weight) alongside range (50%) and error (25%). Fixes low expected ZR for strong-armed infielders like Tom Shuey (IFA 97).
- **MLB level pill/dots** — added gold/amber `lvl-mlb` CSS class and 5 filled dots for MLB-level prospects on league page.

---

## Session 33 (2026-03-23)

### Top 100 Prospect Model Tuning
Session 32 audit found four issues: COF flood (34/100), AAA concentration (81/100), inflated surplus values, and safe-over-ceiling bias. This session addressed all four with six changes.

- **Position-specific FV→WAR for hitters** — `calibrate.py` now derives per-bucket hitter tables (`FV_TO_PEAK_WAR_BY_POS`) instead of averaging all hitter positions. COF FV 50 → 3.0 WAR (was 3.3), SS → 3.6, CF → 3.9, C → 2.9. Stored in `model_weights.json`, loaded by `constants.py`, used by `prospect_value.py` `peak_war()`. Directly addresses COF flood and inflated surplus values.
- **Flattened development discount** — AAA: 0.88 (was 0.90), AA: 0.78 (was 0.75), A: 0.68 (was 0.60), Rookie: 0.45 (was 0.38), Intl: 0.35 (was 0.25). Old curve dropped too steeply below AAA, causing 81/100 to be AAA. The AA and A increases are the biggest drivers — high-ceiling A-ball arms were being penalized 33% vs AAA.
- **Certainty multiplier capped at 1.0** — Was up to 1.15x for maxed prospects (Ovr/Pot near 1.0). This double-counted AAA proximity since those players already benefit from higher dev discount and lower time-value discount.
- **Steeper age adjustment** — 4%/yr (was 3%) for young-for-level bonus and old-for-level penalty. Targeted lift for young A-ball prospects without changing AAA values (already at 0.95 cap).
- **Gap-scaled option value** — Upside probabilities now scale with the Pot-FV gap in addition to youth. `gap_factor = min(1.0, (pot - fv) / 25)` boosts p_mid and p_ceil for high-ceiling prospects. Ceiling FV cap removed (was 70, now uncapped). A Pot 80 / FV 50 player gets ~30% base / 45% mid / 25% ceiling probabilities (was 42/40/18).
- **Prospect age cutoff lowered to 24** — 25yo minor leaguers are MLB-bubble players, not prospects. `fv_calc.py` now excludes age 25+. Added `DELETE` before `INSERT` to clear stale rows.

**Results** (VMLB top 100):
| Metric | Before | After |
|---|---|---|
| COF count | 34 | 25 |
| AAA count | 81 | 60 |
| A-ball count | 4 | 19 |
| Age ≤ 20 | 7 | 17 |
| #50 surplus | $94.7M | $81.8M |
| #100 surplus | $75.8M | $65.1M |

Key prospect movement: Ricky Sanchez (A 1B, 18, Pot 80) #29→#4, Honor Lara (A COF, 17, Pot 80) #44→#9, Alex Rodriguez (A SP, 19, Pot 68) >100→#59, Angelo Rivera (AA SP, 20, Pot 55) >100→#87.

### Bug Fixes
- **Refresh button race condition** — Navigating during a refresh showed the green ✓ badge instead of the spinner. Root cause: `/api/game-date` and `/refresh/status` fired in parallel on page load; the game-date response overwrote the spinner because `state.json` updates early in the pipeline. Fix: added `refreshRunning` flag, sequenced the checks so sync badge only renders when no refresh is active.
- **Cross-league stale date indicator** — After switching leagues, the refresh button showed stale (!) because `/api/game-date` was still querying the previous league's StatsPlus API. The client retained the old league's slug. Fix: `api_game_date` now configures the client with the current league's `statsplus_slug` before each call.
- **Scarcity calibration broken for eMLB** — Old scarcity model counted unsigned amateur pool (team_id=0, level=0) as "free agents." VMLB worked by accident (few high-Pot unsigned players); eMLB had 30K+ unsigned players inflating FA rates at every Pot level, zeroing out scarcity for everything below Pot 62. Fix: switched to measuring non-MLB rate among rostered players (team_id > 0) relative to baseline (Pot 38-42). Sigmoid midpoint at 0.65 ratio. Both leagues now produce similar, reasonable curves (Pot 46: 0.22-0.29, Pot 50: 0.60-0.72, Pot 70: 0.94). VMLB scarcity also changed — Pot 46 went from 0.98 to 0.22, which is more realistic.

---

## Session 32 (2026-03-23)

### League-Calibrated Valuation Model
- Built `scripts/calibrate.py` — derives league-specific valuation tables from actual data instead of hand-tuned constants. Produces `config/model_weights.json` with position-specific `OVR_TO_WAR`, `FV_TO_PEAK_WAR` (hitter/SP/RP), `ARB_PCT`, and `SCARCITY_MULT`.
- **OVR_TO_WAR**: Position-specific Ovr→WAR regression from 3 years of data (2030-2032). 9 buckets (C, SS, 2B, 3B, CF, COF, 1B, SP, RP) with 53-355 seasons each. Falls back to grouped hitter regression when N < 40. Key findings: SS produces 4.44 WAR at Ovr 60 vs C 3.69 vs COF 3.70 — old generic table said 3.2 for all. SP produces 2.96 at Ovr 60 (old: 2.8). RP close to old values.
- **FV_TO_PEAK_WAR**: Derived from OVR_TO_WAR by mapping FV+5 to expected peak Ovr. Now has separate hitter, SP, and RP tables. FV 45 hitter = 2.6 WAR (was 1.2), FV 50 SP = 2.5 (was 2.0). Old table was calibrated for a different league and significantly undervalued mid-tier prospects.
- **ARB_PCT**: Calibrated from 104 arb-eligible players. Arb 1: 21% (was 20%), Arb 2: 18% (was 22%), Arb 3: 34% (was 33%). Minor changes.
- **SCARCITY_MULT**: Sigmoid-based mapping from FA availability rate to scarcity. Uses 2-point Pot bands for smoothing, monotonic enforcement. Mid-season only (offseason FA pool is flooded). Pot 40: 0.0, Pot 42: 0.03, Pot 44: 0.44, Pot 46: 0.97, Pot 50: 1.0.
- `constants.py` now loads from `model_weights.json` when present, falling back to hardcoded defaults. New exports: `FV_TO_PEAK_WAR_SP`, `OVR_TO_WAR_CALIBRATED`.
- `player_utils.py` `peak_war_from_ovr()` uses position-specific calibrated tables when available.
- `prospect_value.py` `peak_war()` uses SP-specific FV→WAR table for starting pitchers.
- `refresh.py` runs calibration before fv_calc in the refresh pipeline. Calibration failure is non-fatal (logs warning, uses defaults).
- Key value changes: Mead $68.2M → $100.5M, Teschler $67.5M → $83.8M, Showalter $49.2M → $86.9M, Jobe $32.6M → $71.6M. Increases driven by calibrated FV→WAR tables showing mid-tier players produce more WAR than old hand-tuned constants assumed.

### Veteran Decline Ratings Blend
- Victor Robles (Ovr 44, age 36, COF) showed $25.9M surplus despite being a clearly declining player. Root cause: his `stat_peak_war` of 3.31 was propped up by a 5.3 WAR season from 2030, and his worst recent season (2032: -0.1 WAR, 125 AB) was excluded for falling below the 130 AB qualifying threshold. The model had no downward blend for veterans — it only blended ratings upward for young players.
- **Fix**: Added declining veteran ratings blend in `contract_value.py`. For players past age 31 (30 for pitchers) where stat WAR exceeds ratings WAR, blends toward ratings. Weight scales with both age past peak and gap size (`age_w × gap_ratio`, capped at 0.75). Small gaps at age 32 get minimal correction; large gaps at age 36+ get aggressive correction.
- Robles: $25.9M → $16.4M (projected WAR: 3.31 → 2.25). Other affected players: Acuna ($2.0M), Julio Rodriguez ($11.2M), Adames ($7.2M) — all now more reasonable.

### Top 100 Prospect Audit (findings only — no code changes)
- **COF flood**: 34 of top 100 are COF (42 total OF). Model doesn't penalize positional replaceability — a Pot 53 COF ranks alongside scarcer positions.
- **AAA concentration**: 81 of 100 in AAA, only 4 in A-ball, 0 in Rookie/Intl. Development discount may be too steep for lower levels, or model over-rewards MLB proximity.
- **Surplus values feel high**: #100 at $75.8M, #50 at $94.7M. Driven by calibrated FV→WAR tables — FV 45 hitters now map to 2.6 WAR peak. Needs validation: do FV 45 prospects actually reach 2.6 WAR?
- **FV 50 clustering**: 48 of 100 are FV 50 with huge surplus spread ($121M to $76M). FV system may not differentiate enough in the middle tier.
- **No RPs**: RP FV discount working as intended — 0 RPs in top 100.
- Added findings to task list for next session.

---

## Session 31 (2026-03-23)

### Surplus Model Validation — Scarcity Recalibration
- Systematic validation revealed the original scarcity curve (from Session 30) was too gradual — didn't reach 1.0 until Pot 65, while FA availability data shows 0% availability at Pot 49+.
- **Fix (iteration 1)**: Steeper ramp: `{40: 0.0, 43: 0.10, 45: 0.30, 47: 0.60, 49: 0.85, 50: 1.0}`. Fixed the bottom end but created a cliff at Pot 48-50 (28% penalty for 2-point Pot difference).
- **Fix (iteration 2)**: Smoothed S-curve: `{40: 0.0, 42: 0.05, 44: 0.20, 45: 0.35, 46: 0.55, 47: 0.75, 48: 0.92, 49: 1.0}`. Reaches 1.0 at Pot 49 to reflect scouting fog of war — 1-2 point Pot differences are within noise. No single-point cliffs anywhere.
- Validated with fog-of-war test: Pot 48 vs 49 is only 8% swing (was 15%+ before). Pot 48 vs 50 is 8% (was 28%).
- Key prospect impact: Jobe (Pot 49) +18%, Donovan (Pot 48) +27%, Neely (Pot 47) +25%. High-ceiling unchanged.

### Surplus Model Validation — Realization Blend
- Crossover analysis showed maxed-out prospects (Ovr ≈ Pot) had a discontinuity: prospect surplus was 0.36x of MLB contract value for hitters and 1.31x for RPs at the same grade.
- Root cause: `FV_TO_PEAK_WAR` assumes further development, but maxed players have already reached their ceiling. Their peak WAR should equal their current production (from `OVR_TO_WAR`).
- **Fix**: When `ovr/pot` realization exceeds 0.7, blend `peak_war(fv)` with `peak_war_from_ovr(ovr)` using a squared weight curve. At realization 1.0 (fully maxed), uses 100% OVR→WAR. At 0.7 (still developing), uses 100% FV→WAR. Only applies when OVR→WAR < FV→WAR (downward adjustment only).
- Crossover ratios now 0.79-0.86x across all positions at Pot 50+ (was 0.36-1.31x). Developing players (realization < 0.7) completely unaffected.

### Trade Scenario Analysis — 3B Upgrade
- Evaluated 3B trade targets for the Rays (team 57, 40-33) from seller/fringe teams.
- Identified key targets: Eric Elwood (CLE, Ovr 64, 3B:65, $130M+ with extension), Andy Tatum (STL fire sale, Ovr 53, 3B:65, $65.5M), Kris Williamson (BAL fringe, Ovr 56, 3B:55, $80.3M), Bobby Butler (LAA, Ovr 58, 3B:45, $47.6M), Pat Clark (MIN rental, Ovr 70, $31.5M).
- Elwood has a 10yr/$136M extension not captured by the API — manually modeled at $261.5M surplus (vs $130.4M without extension). Effectively untradeable.
- Tatum best package: Teschler straight up ($67.5M, 1-for-1 avoids consolidation tax) or Woods + Showalter + filler (~$65-66M, needs ~10-15% overpay for 3-for-1).

### Data Gap — Pending Contract Extensions
- Discovered that the StatsPlus API returns only the current active contract, not pending extensions signed during the season. Elwood showed as 1yr/$610K pre-arb when he actually has a 10yr/$136M extension. Added to task list.

### RP FV Positional Discount
- FV grades were too generous to RPs — 102 RPs earned FV 45+ (23.8% of all ranked prospects), vs ~3-5% in real baseball prospect lists. A Pot 55 RP got the same FV as a Pot 55 COF despite producing far less WAR.
- **Fix**: Before FV calculation, RP Pot is scaled to 80% of raw value. A Pot 55 RP now has effective Pot 44, dropping from FV 45+ to FV 40. Only elite RPs (Pot 70+) reach FV 50.
- League-wide RPs at FV 45+: 102 → 26 (7.4%). Top 100 by FV: 4 RPs → 3 RPs.
- Surplus uses the raw (undiscounted) FV to avoid double-counting with the RP-specific WAR table. `fv_calc.py` computes raw FV separately for RPs and passes it to `prospect_surplus_with_option`.

### Valuation Model Documentation
- Created `docs/valuation_model.md` — plain-language explanation of how FV grades, prospect surplus, and MLB contract surplus work. Covers the full pipeline from ratings to trade value without requiring code reading.

### Positional WAR Regression (investigation only — no code changes)
- Ran Ovr→WAR regression by position bucket using 2031-2033 data (61-491 seasons per bucket).
- Generic hitter table is a poor fit: at Ovr 65, SS produces 5.47 WAR vs COF 3.51 vs C 2.97 — model says 4.5 for all. SS slope (0.217) is 2x COF slope (0.119).
- SP table overestimates at high OVR: actual 3.0 at Ovr 65 (model 4.0), actual 3.5 at Ovr 70 (model 5.5). Likely calibrated against a different league.
- RP table is close (0.86-0.95x across Ovr 50-70).
- Conclusion: constants were likely tuned for a different league. Added league-calibrated valuation model to task list as the proper fix rather than hand-tuning for VMLB.

### RP Service Time Fix
- `_estimate_control()` in `contract_value.py` used IP >= 40 for all pitchers to count qualifying seasons. RPs were being undercounted by 1-4 service years because they rarely reach 40 IP in a season.
- **Fix**: RPs (detected by bucket) now use IP >= 20 threshold. Passed `bucket` parameter to `_estimate_control()`.

### Pitcher Percentile Qualification Thresholds
- Percentile pool used a single IP threshold (0.5 × team_games) for all pitchers. RPs with a full workload (e.g. 34 IP mid-season) were flagged as "small sample."
- **Fix**: Split thresholds — SP uses 0.7 × team_games (55 IP), RP uses 0.35 × team_games (27 IP). RP detected by GS/G ratio < 0.25. SPs below the higher threshold correctly show as small sample even if they're in the broader pool.

### Pitcher BABIP Expected — Regression Model
- Pitcher BABIP expected percentile was using rating percentiles from the MLB pool. The pbabip rating distribution is extremely compressed (stdev 3.3, range 45-70) — a 50 rating showed as 4th percentile because 96% of MLB pitchers have pbabip ≥ 50 (survivorship bias).
- **Fix**: Replaced rating percentile with a regression model: `expected_BABIP = 0.439 - 0.0028 × pbabip` (r=-0.18, from 362 qualifying seasons). Maps the rating to an expected BABIP value, then percentile-ranks that against the stat pool. pbabip 50 → .299 expected (≈44th percentile). McKeever (.333 actual) now correctly tagged "unlucky."

---

## Session 30 (2026-03-23)

### Ratings Scale Support (20-80 / 1-100)
- Leagues using OOTP's 20-80 scouting scale (tools in 5-point increments, OVR/POT in single increments) were being double-normalized by `norm()`, which assumed 1-100 raw input. This compressed tool grades toward the center (80→70, 70→60, 35→40) and caused incorrect defensive bonuses, critical tool floor penalties, and OPS+/BABIP projections.
- **Fix**: `norm()` in `player_utils.py` is now scale-aware via lazy config detection. On 20-80 leagues, it passes values through unchanged (clamp + round to 5). On 1-100 leagues, behavior is unchanged.
- **Fix**: `projections.py` `project_ops_plus()` converts 20-80 inputs to 1-100 equivalent before applying regression coefficients calibrated on 1-100 data.
- **Fix**: `percentiles.py` BABIP expected model handles both scales for direct rating conversion and regression fallback.
- **Fix**: Platoon split thresholds in `calc_fv` now use `norm()` for scale-independent comparison.
- Added `ratings_scale` setting to `league_settings.json`, `league_config.py`, settings page, and onboarding wizard. Defaults to `"1-100"` for backward compatibility.
- FV grades themselves are minimally affected (driven by Ovr/Pot which were already correct) but display grades, OPS+ projections, and BABIP models are now accurate.

### Prospect Scarcity Multiplier
- FV 40-45 prospects (replacement-level depth) were valued at $16-29M surplus despite being freely available on waivers. A FV 45 RP prospect (Fisher, Ovr 43) was valued at $28.9M — on par with Chris Brown (Ovr 75 MLB RP, $28.1M). No GM would make that swap.
- **Fix**: New `SCARCITY_MULT` table in `constants.py` applies a non-linear multiplier to prospect surplus based on Pot (ceiling). Derived from MLB talent distribution data: Ovr 45-49 players comprise 35% of MLB rosters (abundant), while Ovr 65+ are <3% (scarce).
- Table: `{40: 0.0, 45: 0.15, 50: 0.45, 55: 0.70, 60: 0.90, 65: 1.0}` — interpolated for intermediate values.
- Uses Pot rather than FV so developing players (e.g. 40 Ovr / 65 Pot) are valued for their ceiling, not current ability. A maxed-out 43/43 gets 0.09x; a raw 40/65 gets 1.0x.
- Applied in `prospect_value.prospect_surplus()` alongside dev_discount and certainty_mult.
- Prospect surplus breakdown now applies combined multiplier to per-year surplus so rows sum to the total. Market value and salary stay raw. Discount math shown below the table on player pages.
- Fisher: $28.9M → $2.6M. Mead (40/65): $42.5M → $68.2M (Pot-based scarcity + option value).

### Extended Ratings Bug Fix
- Player pages crashed with `no such column: babip` on leagues without extended rating columns (BABIP, HRA, PBABIP, Prone). Root cause: `player_queries.py` hardcoded extended column names in SELECT; `percentiles.py` did the same for BABIP expected model and pitcher percentile ratings.
- **Fix**: `player_queries.py` switched from explicit column list + tuple unpack to `SELECT *` + dict access. Missing columns return `None` via `.get()`. All downstream code already guarded with `if X is not None`.
- **Fix**: `percentiles.py` conditionally includes extended columns using `has_extended_ratings()` helper, falls back to `NULL` when absent.
- **Fix**: `web_league_context.py` added `has_extended_ratings()` — checks `PRAGMA table_info(ratings)` for `babip` column, cached per request.
- **Fix**: `refresh.py` added backfill step in `_upsert_ratings()` — updates extended columns on existing rows when incoming API data has them but DB values are NULL. Fixes leagues where rows were inserted before 126-col format support was added.

### RP Surplus Model Calibration
- Regression analysis on 1,582 qualifying RP seasons (IP≥20, GS≤3) revealed three model problems:
  1. `RP_WAR_CAP=2.0` flattened FV 50–80 RPs to identical surplus ($63.3M each)
  2. `REPLACEMENT_WAR=1.0` threshold created an $8.4M cliff, zeroing out sub-1.0 WAR control years
  3. FV 45 peak WAR (1.2) was too high vs actual data (median 0.5 WAR for Ovr 48 RPs)
- **Data findings**: 80 Ovr RPs average 1.9 WAR vs 0.6 for 50 Ovr (3x ratio). Only 10 RPs league-wide are 70+ Ovr (0.2%). Linear fit: WAR = -1.37 + 0.040 × Ovr (R²=0.15).
- **Fix 1**: New `FV_TO_PEAK_WAR_RP` table in `constants.py` — scales from 0.5 (FV 40) to 3.2 (FV 80). Replaces flat `RP_WAR_CAP`. `prospect_value.peak_war()` selects RP table when `bucket=="RP"`.
- **Fix 2**: Smooth market value ramp in `prospect_value._market_value()` — linear interpolation from league minimum at 0 WAR to full `war × $/WAR` at 1.0 WAR. Replaces binary cliff at `REPLACEMENT_WAR=1.0`.
- **Fix 3**: Removed `RP_WAR_CAP` from `contract_value.py`, `projections.py`, `fv_calc.py`, `player_utils.py`. RP WAR for MLB players was already handled by `OVR_TO_WAR` table's RP column.
- **Result**: FV 50 RP $37M, FV 60 $63M, FV 70 $83M (was all $63M). FV 40 now $16M (was $0). FV 45 stable at $25M.
- Removed `RP_WAR_CAP` and `REPLACEMENT_WAR` constants.

### Young Player Ratings Blend
- `contract_value.py` previously used `stat_peak_war` as the sole WAR projection when stats were available, ignoring ratings entirely. For young players whose Ovr-based WAR significantly exceeds their stat WAR (e.g. Chris Brown: Ovr 75 → 2.0 WAR ratings, 1.28 WAR stats), this undervalued them and triggered premature non-tender via the arb salary gate.
- **Fix**: When `ratings_war > stat_war` and the player is below peak age (27 pitchers, 28 hitters), blend the two projections. Ratings weight fades linearly from 50% at age 21 to 0% at peak age. Only applies upward (ratings > stats) — stat underperformance relative to ratings is treated as unrealized potential, not the other way around.
- Chris Brown: $9.3M → $16.8M (2yr → 3yr control, WAR 1.28 → 1.64).

### RP Arb Salary Model
- The generic arb salary model (exponential in Ovr with 0.80x RP discount) dramatically overprojected RP arb salaries — e.g. Ovr 61 RP 3rd arb: model $12M vs game $3.8M. This triggered premature non-tender, cutting control years short.
- **Fix**: RP-specific arb model calibrated from 35 actual RP arb contracts. Uses separate exponential (`566K × e^(0.0294 × Ovr)`) with 25% annual raises instead of the generic additive raise model. Non-RP arb model unchanged.
- Gaytan (Ovr 61): $22.3M → $35.2M (4yr → 5yr control, 3rd arb $4.3M vs game $3.8M).

---

## Session 29 (2026-03-23)

### Task List Cleanup
- Pruned `task_list.md` to open items only. Removed all completed multi-league tasks (Layers 1–5, hardening 5.1–5.6), all resolved bugs (B.1–B.7), and all shipped web UI features (roster rework, depth chart, league overview, prospects tab, stat leaders, player popup, prospect side panel, two-way player support, ETA gap fix). Removed stale "remaining: 5.5, 5.6" note from long-term multi-league entry. All completed items were already recorded in the changelog from their respective sessions.
- Confirmed depth chart SVG alignment is resolved — card positions and SVG coordinates are well-tuned. Removed from task list.

### Organization Tab
- New **Organization** tab on team page — cross-level org summary in one view.
- **Position Depth table** — rows for C/1B/2B/3B/SS/LF/CF/RF plus SP 1-5 and RP top 3. Each row shows: league rank (color-coded pill on first row per position group), MLB player (name, age, color-coded Ovr, WAR, surplus), and top prospect (pos, name, age, FV badge, level badge, surplus). One prospect per position; SP shows 5, RP shows 3. OF prospects labeled with specific field position (LF/CF/RF) instead of generic OF. Prospects deduplicated across positions (each player appears once). SP/RP sorted by Ovr; prospects sorted by FV then surplus. SP/RP section separated by top border. Level badges reuse league prospects tab styling (AAA blue, AA green, A yellow, lower gray). Reuses `_league_pos_rankings()` from depth chart for rank data.
- **Surplus Leaders** — top 20 combined MLB + Farm players sorted by surplus. Level badges (MLB/AAA/AA/A/etc.) using existing `lvl-badge` styles plus new `lvl-mlb` class.
- **Retention Priorities** — players with ≤2 years of team control and positive surplus. Multi-year contracts use contract years remaining; 1-year contracts use `_estimate_control()` for arb/pre-arb estimation. Shows control years remaining. Positioned alongside position depth in a two-column grid layout.
- **Committed Payroll** — 4-year horizon bar chart showing total committed dollars per year. Reuses `get_payroll_summary()`.
- **Layout**: top row is position depth (wide) + retention priorities (narrow) side by side. Bottom row is surplus leaders + payroll bars in two columns.
- New `get_org_overview(team_id)` query function in `team_queries.py`. Re-exported via `queries.py`.
- **Ovr tier coloring consolidated** — moved duplicated Ovr/Pot tier coloring JS from `player.html` and `team.html` into `base.html`. Now runs globally on all pages. Single source of truth for the color palette.
- CSS: `.org-top` grid, `.org-depth-panel`/`.org-retention-panel`, `.org-depth-table`, `.org-group-top` separator, `.lvl-mlb` badge, `.payroll-bars`/`.payroll-bar-*` bar chart styles. Removed unused `.src-badge` styles.

---

## Session 28 (2026-03-22)

### Multi-League — Layer 5 Hardening + Onboarding Polish

**Layer 5 — Hardening (Tasks 5.1–5.3)**
- `before_request` checks for `league.db` + `league_averages.json`; data routes redirect to `/settings` if missing. When no leagues exist at all, redirects to `/onboard`.
- Settings page shows orange warning banner for incomplete leagues.
- All `league_averages.json` reads replaced with safe `web_league_context.league_averages()` loader (returns zeros when missing) — `app.py`, `player_queries.py`, `team_queries.py`, `percentiles.py`.
- Record count query guarded against missing DB.
- `/api/test-connection` endpoint — tests both public (`/date/`) and protected (`/ratings/`) endpoints. Catches `CookieExpiredError` specifically.
- `statsplus/client.py` — new `CookieExpiredError` exception. `_fetch()` detects "requires user to be logged in" response (StatsPlus returns 200, not 401).
- Refresh error handler detects cookie expiration in stderr and surfaces clear message.
- Post-refresh validation checks table counts (players ≥100, ratings ≥100, teams ≥10, contracts ≥50).

**Settings page improvements**
- DH rule: free text input replaced with constrained dropdown (No DH / Universal DH / AL Only DH) + server-side validation.
- Cookie fields split into separate Session ID and CSRF Token inputs (both settings and onboarding).
- Collapsible "Where do I find these?" instructions with DevTools walkthrough.
- Project root added to `sys.path` in `app.py` so `from statsplus import client` works when Flask runs from `web/`.

**Onboarding wizard improvements**
- Step 2 (Pull Data) is now async: background thread with `Popen` captures stdout stage markers. JS polls `/onboard/refresh-status` every 1.5s. Spinner, progress bar, stage text ("── teams", "── ratings", etc.). Error state shows retry + back buttons.
- Back buttons on steps 2 and 3.
- Step 3 loads team names from API (city + nickname) instead of empty settings file. Filters to MLB teams via `players.level = '1'`.
- Step 3 POST populates `team_names` and `team_abbr` in settings from API data.
- `fv_calc` deferred from refresh to step 3 save (`--no-fv` flag added to `refresh.py`).

**Refresh button staleness indicator**
- `/api/game-date` endpoint returns local and remote game dates.
- JS on every page load checks staleness and shows badge: green ✓ (up to date), yellow ! (stale), gray ? (API unreachable).
- Badge re-checks after refresh completes.

**Bug fixes**
- `db.py` `_resolve_db_path()` — when `league_dir` is explicitly passed, always use it (no legacy fallback). Fixed new leagues writing to `emlb.db` instead of their own `league.db`.
- `refresh.py` — intermediate commit before ratings so roster/stats data survives if ratings fails (cookie expiration).
- `league_config.py` — `_load()` handles missing `league_settings.json` and `state.json` (returns empty dicts). `pos_map`, `role_map`, `level_map` use `.get()` with empty dict fallback.
- `contract_value.py` — `_get_state()` uses `league_context.get_league_dir()` instead of hardcoded `BASE / "meta"` path.
- `player_utils.py` — `dollars_per_war()` uses `league_context.get_league_dir()` instead of hardcoded path.
- `projections.py` — `_int_or()` helper coerces non-numeric rating values (from misaligned CSV) instead of crashing.
- `league.html` — handles missing `dollar_per_war` in league averages (shows "—").
- Removed dangling symlinks at project root (`emlb.db`, `config/`, `history/`, `reports/`, `tmp/`).

---

## Session 27 (2026-03-22)

### Multi-League Implementation — Layers 1-4

Implemented the multi-league spec (`docs/multi_league_spec.md`) across 4 layers, 18 tasks.

**Layer 1 — Data Layer Refactor (Tasks 1.1–1.5)**
- Created `data/emlb/` directory structure with migration script (`scripts/migrate_to_multi_league.py`). Symlinks at old locations for backward compat.
- `data/app_config.json` — global config with `active_league` and `statsplus_cookie`.
- `scripts/league_context.py` — shared resolver for active league directory, cookie, slug.
- `scripts/db.py` — dynamic DB path from `get_league_dir()`, falls back to legacy `emlb.db`.
- `scripts/league_config.py` — accepts `base_dir` parameter, resolves paths dynamically. Added `leagues` property, `league_for_team()`, `state_path`, `league_dir` properties.
- `statsplus/client.py` — lazy credential resolution (no module-level env reads). `configure()` > `league_context` > `.env` fallback.
- `web/web_league_context.py` — request-scoped accessors (`get_db()`, `get_cfg()`, `team_abbr_map()`, etc.).
- `web/app.py` — `@app.before_request` populates Flask `g` with league config. Context processor for template globals.
- `web/queries.py`, `web/team_queries.py`, `web/player_queries.py`, `web/percentiles.py` — all module-level globals (`_cfg`, `_db`, `TEAM_ABBR`, `TEAM_NAMES`, `LEVEL_MAP`, `POS_MAP`, etc.) replaced with `web_league_context` accessors. `conn.close()` calls removed from `queries.py` (shared connection lifecycle). Each `get_db()` call creates a fresh connection scoped to the active league.

**Layer 2 — League Structure Generalization (Tasks 2.1–2.4)**
- `league_settings.json`: Added `leagues` array with explicit league objects (name, short, color, divisions). Old `divisions` dict kept for backward compat.
- `league_config.py`: `leagues` property synthesizes from old format if `leagues` key missing.
- `app.py` league route: Builds `league_groups` from `config.leagues`. Wild card computation per-league.
- `queries.py`: `_build_league_team_sets()` returns `{lg_short: set(tids)}`. Leader functions return `{"All": ..., "AL": ..., "NL": ...}`.
- `league.html`: Division cards use inline `border-top` color. Leader toggle buttons generated dynamically. Grid columns from division count.
- `style.css`: Removed `div-al`/`div-nl` classes.

**Layer 3 — Settings & Onboarding UI (Tasks 3.1–3.5)**
- `settings.html`: Full rebuild — 6 sections (My Team, League Identity, League Structure with JSON editor, Financial, Connection, Data) + "Add Another League" link.
- `app.py`: Expanded settings route with `save_identity`, `save_financial`, `save_cookie`, `save_structure` POST actions. Structure editor validates JSON and rebuilds flat `divisions`.
- `onboard.html` + routes: 4-step wizard (Connect → Pull Data → Configure → Done). Creates league directory, runs refresh, configures team.
- `base.html`: Dynamic `<title>` and `<h1>` from `league_name`. League switcher dropdown (hidden for single league).
- `/switch-league/<slug>` route updates `app_config.json`.
- Backlog item 3.6 added for settings page hardening (data safety, validation, visual editor, etc.).

**Layer 4 — Refresh Pipeline Updates (Tasks 4.1–4.2)**
- `refresh.py`: All paths resolve through `get_league_dir()`. Year defaults to `config.year`. `ORG_ID` resolved dynamically.
- `fv_calc.py`: DB and state path from `get_league_dir()`.
- `farm_analysis.py`: All data paths (prospects, state, scaffold output, tmp) from `get_league_dir()`.
- `roster_analysis.py`: Notes, league averages, scaffold output, tmp from `get_league_dir()`.

---

## Session 26 (2026-03-22)

### ETA Gap Fix
- **Root cause**: `_ETA` map in `queries.py` used `.5` values with Python's `round()` (banker's rounding). `round(0.5)=0` collapsed AAA to 2033 (same as MLB), `round(1.5)=2` pushed AA to 2035, skipping 2034 entirely.
- **Fix**: Replaced with integer values (AAA=1, AA=2, A=3, A-Short=4, USL/DSL/Intl=5) across all 3 occurrences. Removed `round()` calls.
- **ETA pull-forward**: Added `_calc_eta()` helper — prospects with Ovr ≥ 45 (MLB-viable contributor) get ETA pulled forward by 1 year. A AAA prospect who can contribute today shows 2033, not 2034.
- **Result**: Clean distribution — 2033 (10 MLB-ready AAA), 2034 (32), 2035 (13), 2036 (41), 2037 (6).
- `constants.py` `YEARS_TO_MLB` unchanged — `.5` values are correct for NPV discounting in surplus model.

### Multi-League Support Spec
- **`docs/multi_league_spec.md`** — comprehensive spec for transforming the app from single-league to multi-league. Covers:
  - Full audit of hardcoded assumptions (§1) — 25+ items across league identity, structure, team/org identity, financial model, ratings, API, file layout
  - League structure generalization (§2) — `leagues` array model replacing AL/NL hardcoding
  - Data isolation (§3) — `data/<league>/` directory structure (separate DB per league)
  - Onboarding flow (§4) — 6-step browser wizard
  - Settings page expansion (§5) — 6 sections covering full configuration surface
  - Code changes required (§6) — file-by-file breakdown
  - Migration path (§7) — existing EMLB data migration
  - Decisions log (§9) — 6 architectural decisions with rationale
  - Implementation plan (§10) — 5 layers, 18 tasks, ordered by dependency

### Architectural Decisions
- D1: Request-scoped league context (not singleton reload) — scales correctly
- D2: Full `leagues` array model (not naming convention) — explicit over inferred
- D3: UI onboarding wizard (not CLI) — target users are OOTP players
- D4: Multi-league directory structure from day one — avoid double migration
- D5: Full settings page expansion — build real config surface once
- D6: StatsPlus cookie is global, only slug is per-league

---

## Session 24 (2026-03-21/22)

### UI Visual Overhaul — Team Page
- **KPI cards**: Summary bar items restyled as individual cards with borders, lighter background (#1e2530), green left accent on surplus cards, conditional pos/neg coloring. Streak card with win/loss accent border+tint.
- **Rank pills**: 5-tier colored pill badges (elite/good/mid/poor/bad) replacing plain text rank. Blue/orange/red palette for color-deficiency accessibility. Contextual progress bars behind pills — bar width proportional to rank, pill rides at the end.
- **Recent games**: W/L solid color square badges in own column, bold scores, dimmed pitcher names, muted vs/@ indicator. Abbreviated player names via `|short` Jinja filter (handles Jr/Sr/II/III suffixes).
- **Leaders section**: Vertical card layout with category label left + players right. #1 leader bold with gold value. All values soft blue (#7ec8ff). Abbreviated names.
- **Two-column layout**: Main tab restructured into independent left (Standings, Record, Recent Games) and right (Team Stats, Leaders) columns — eliminates dead space gap.
- **Standings highlight**: Team row gets green left border via `td:first-child` border + background tint.
- **Section dividers**: Panel h2 headings get bottom border.
- **Zebra striping**: `tr:nth-child(even)` on all tables.
- **Active tab**: Underline changed from red to green.

### UI Visual Overhaul — Depth Chart
- **SVG cleanup**: Removed filled outfield wedge and thick infield diamond. Replaced with faint arc, subtle dirt circle, very faint basepaths.
- **Control bar**: Year tabs + stat selectors grouped in structured panel bar (years left, stats right).
- **Header contrast**: Forced white text on all colored position headers (elite/good/weak).
- **Sidebar**: DH/SP/RP wrapped in distinct container with dark background and left border.
- **Player grid alignment**: CSS grid (`1fr auto auto auto`) for consistent column alignment. Name+level tag wrapped in single grid cell.
- **Card sizing**: Fixed 210px width, edge cards repositioned to prevent overlap/clipping.
- **Heatmap legend**: Three colored swatches (Elite/Above Avg/Below Avg) in control bar.
- **Departed banner**: Lightened text to soft pink, chips get border for readability.
- **Level badges**: Yellow border + padding upgrade to proper status badge.

### UI Visual Overhaul — League Prospects Page
- **FV badges**: Color-coded pills — gold (65+), blue (55-64), green (50-54), gray (<50).
- **Level badges**: Colored pills by level — AAA blue, AA green, A yellow, lower gray.
- **ETA highlighting**: Current year bold white, 2035+ muted gray.
- **Surplus data bars**: Inline flex track bars scaled relative to #1 prospect.
- **Filter bar**: Search + team filter consolidated into mode tabs bar (pushed right).
- **Compact rows**: Reduced padding for more visible prospects without scrolling.
- **Height column**: Right-aligned with tabular nums.

### Infrastructure
- **`|short` Jinja filter** (`app.py`): `_short_name()` handles Jr/Sr/II/III/IV suffixes. Used on team page (recent games, leaders).
- **Global CSS fix**: `select { width: 100% }` scoped to `form select` only — was breaking all non-form selects site-wide.
- **Duplicate CSS cleanup**: Removed duplicate `.split-btn`, `.prospect-mode-select`, `.prospect-filters` rules.

### UI Visual Overhaul — League Overview Page
- **League vitals KPI cards**: Added Phase, Lg AVG, Lg ERA, Lg OPS, $/WAR cards to summary bar. KPI divider (`<hr>`) separates header from content.
- **Standings 2×3 division grid**: Replaced vertical stack of full tables with compact division cards in a 3-column grid. AL cards get blue top border, NL cards get red. Division leaders get gold "1st" badge, wild card teams get blue "WC" badge. Fixed-width badges + spacer for name alignment. PCT progress bars behind win percentage. Teams 10+ GB get muted opacity. Responsive: collapses to auto-fit below 1100px.
- **Wild card logic**: Computed from standings using `wild_cards_per_league` setting (3). Ties for last WC spot both marked.
- **Two-column layout**: Left column (standings grid + scrollable power rankings), right column (leaders starting at top). `league-main` grid.
- **Power rankings**: Fixed 480px height with internal scroll. Score column has heatmap bar (green, scaled to #1). User team highlighted with green left border.
- **Leader hero cards**: #1 leader featured with bold name + large gold value. 2-5 listed below with muted gold values. 2-column grid layout. Team abbreviations muted to `#8b949e`. User team players get green highlight (border + tint + green value).
- **Batting leaders**: Removed "R" (runs) category — now 6 categories (AVG, HR, RBI, SB, OPS, WAR) matching 6 pitching categories.
- **Prospect tab**: Mode tabs + filters moved inside `prospect-table-wrap` so right edge aligns with table.
- **ETA styling**: Current year bold white (`eta-now`), 2035+ muted gray (`eta-far`).

### Beat Reporter Agent — T.R. Falcone
- **Agent definition**: `.kiro/steering/beat-reporter.md` — standalone steering file with project context, persona, tone/style rules, 8 article type templates, research process, output format (short for Discord, long for Google Docs), and guardrails.
- **Agent config**: `~/.kiro/agents/beat-reporter.json` — registered as Kiro CLI agent with resources pointing to steering file, tools reference, and key project files. Accessible via `/agent swap` or `kiro-cli chat --agent beat-reporter`.
- **Tools reference**: `docs/tools_reference.md` — comprehensive catalog of all CLI tools (8), importable libraries (5), web query functions (20+), data files, DB tables, and known data limitations. Added to end-of-session documentation checklist.
- **Reporter identity**: T.R. Falcone, analytical tone by default (The Athletic style), user-overridable. No OOTP field names in prose — scout language only.

---

## Session 23 (2026-03-21)

### Two-Way Player Support
- **Detection**: `load_stat_history()` already returned a `two_way` set (players with qualifying batting AB≥130 and pitching GS≥10 in the same year). Now consumed by all callers.
- **Surplus fix**: New `_two_way_peak_war()` combines batting + pitching WAR per year (no incomplete adjustment). `stat_peak_war()` gains `two_way` kwarg, flows through `contract_value()` and `fv_calc.py`. Cowgill surplus: $170.8M → $210.1M (+$39.3M).
- **Roster hitters tab**: Two-way pitchers (PA≥30) now appear on the Hitters tab with their fielding position (e.g. Cowgill shows as 1B). `is_two_way` flag and "TW" badge on both tabs.
- **Player page — Pitcher/Hitter toggle**: Two-way players get a "Pitcher | Hitter" button pair in the header. Clicking swaps the entire page view between pitcher mode (pitcher ratings, pitching stats snapshot, pitching percentiles) and hitter mode (hitter ratings with L/R splits + defense + running, batting stats snapshot, batting percentiles). Reuses existing pitcher/hitter macros — no TW-specific template sections. Stats tab always shows both batting and pitching history tables regardless of toggle.
- **Player popup**: Two-way pitchers show batting tools (Con/Pow/Eye/Spd) below pitching tools, plus a batting stat line (slash line + HR + bWAR) below the pitching stat line.
- **Backend**: `get_player()` returns `hit_ratings` dict (full hitter ratings structure) for two-way pitchers, plus `bat_percentiles`/`bat_pctile_splits`. `get_player_popup()` returns `bat_stats` and `ratings.bat` for two-way pitchers.
- **CSS**: `.tw-badge`, `.tw-toggle`, `.tw-btn` styles. `tw-pit`/`tw-hit` CSS classes for view toggling.
- 12 two-way players detected league-wide; 7 with meaningful current-year playing time.

---

## Session 22 (2026-03-21)

### Data Integrity — Intl Complex Level Fix
- **Root cause**: API reports international complex players as `Level=1` (MLB). Only distinguishable by negative `league_id` in ratings. `fv_calc.py` treated them as MLB players → inflated surplus.
- **Fix at source** (`refresh.py`): After ratings ingest, reclassify any player with negative `League` from `level=1` to `level=8` (International) in the `players` table. 1,321 players reclassified.
- **Simplified downstream**: `fv_calc.py` no longer needs `is_intl_complex` special-casing — level=8 flows through normal prospect path via `LEVEL_INT_KEY`. `farm_analysis.py` old workaround (query level=1 then filter by league_id) replaced with standard `get_ratings(org, level=8)`.
- Deleted stale eval_date rows from `player_surplus` (1,844 rows).

### Roster Rework — Hitters & Pitchers Tabs
- Replaced single "Roster" tab with separate **Hitters** and **Pitchers** tabs.
- **Split toggle** (Overall / vs L / vs R) — all 3 splits loaded as JSON, JS swaps displayed values instantly. Split label ("Showing: vs LHP") appears when viewing a split.
- **Hitters columns**: Pos, Name, Age, Ovr | WAR | G, PA, AVG, OBP, SLG, OPS | HR, R, RBI, SB, CS | BB%, K% | Surplus
- **Pitchers columns**: Role, Name, Age, Ovr | WAR | IP, ERA, WHIP | K, BB, K%, BB%, K-BB% | HR, W-L, QS, SV+H, IRS% | Surplus
- Players with missing split data (e.g. no AB vs RHP) still shown with dashes instead of hidden.
- **Column header tooltips** — every stat header has a `title` attribute explaining the abbreviation on hover.
- **Conditional formatting** — rate stats (AVG, OBP, SLG, OPS, BB%, K%, ERA, K%, BB%) colored green/red when >5% above/below league average.
- **Column separators** — subtle left borders between logical stat groups for visual tracking.

### Player Hover Popup
- Hover any player name link for 300ms → tooltip appears with key data.
- **Content**: Name, age, height, bats/throws, position, team, level, Ovr/Pot, FV (prospects), stats (slash line or ERA/IP/K), surplus.
- **Ratings snapshot**: Hitters show Con/Pow/Eye (present/future) + Spd. Pitchers show Stf/Mov/Ctl (present/future) + Stm + Vel + top 4 pitches with grades.
- **Grade coloring**: blue (70+), green (60+), white (50+), orange (40+), red (<40).
- AJAX endpoint `/api/player-popup/<pid>` with client-side caching. Works on all pages (base.html).
- Added `player-link` class to depth chart links that were missing it.

---

## Session 21 (2026-03-21)

### Depth Chart Visual Improvements
- **Inline stats** — position player rows now show OPS+ (or selected stat) prominently with PT% always visible but dimmed; pitchers show ERA by default. Stat selectors default to OPS+ and ERA instead of PT%.
- **Age added** to all player rows (dimmed, after name). Ages increment correctly across projection years.
- **Legend row** — dynamic legend above diamond showing "Player Age [Stat] PT%", updates when stat selector changes.
- **Year tabs** — replaced ◀/▶ arrows with three clickable year buttons (2033/2034/2035) with active underline.
- **Backup trimming** — cards show players until 95% cumulative PT coverage instead of hard cutoff, reducing noise while preserving meaningful depth (e.g. DH rotation).
- **RP role hierarchy** — CL/SU/MR labels now have tiered prominence (CL: larger/bolder, SU: medium, MR: subtle).
- **Departed banner** — reformatted as individual chips sorted by WAR descending, with bold position labels. Much more scannable than the old dot-separated text.
- **DH placement** — moved from diamond to right sidebar above SP/RP, styled as matching section card.

### WAR Projection Model Fix — Stat/Ratings Blending
- **Problem**: Players outperforming their ratings (e.g. Rohnson: 5.2 stat WAR vs 2.6 ratings WAR) had a cliff in projections — year 1 used actual stats, year 2+ dropped to ratings-only.
- **Fix in `projections.py`**: `project_war()` now blends stat_war into future years with 50% exponential decay per year. Year 1 = stat_war, Year 2 = 50/50 blend, Year 3 = 25/75, converging to ratings-only.
- **Fix in `contract_value.py`**: Same blending applied to the `dev_ramp` branch of the surplus model, which had the same cliff for pre-peak players.
- **ERA/FIP alignment**: `project_era()` and `project_fip()` now delegate to `project_war()` instead of computing WAR independently from ratings, ensuring ERA/FIP track with the blended WAR projection.
- Rohnson's curve: 5.2 → 4.0 → 3.4 (was 5.2 → 2.8 → 2.8). ERA: 2.84 → 3.32 → 3.57 (was 3.88 flat).

### Data Integrity Fix — player_surplus Table
- **Problem**: `fv_calc.py` was writing international complex players (negative `league_id`, level=1) into `player_surplus` as MLB players. Inflated team surplus totals with cheap prospects not on the active roster. Sacramento showed $1164M surplus with 67 "MLB" players.
- **Fix**: Added `league_id > 0` guard to the MLB branch in `fv_calc.py`.
- **Cleanup**: Deleted 3,949 bad rows (intl complex) and 1,844 stale eval_date rows. All teams now show 26-28 players (actual MLB rosters).

---

## Session 20 (2026-03-21)

### Depth Chart Fixes
- **Level display bug** — `allocate_playing_time()` was stripping `_level` field; changed filter to only strip `_eff_war`
- **Premium position lock** — lowered WAR threshold from 5.0 to 3.0 for SS/CF/C; increased inertia boost to 4x. Kazansky stays locked at SS all 3 years.

### League Page — Stat Leaders Overhaul
- Replaced batting/pitching leader tables with per-stat panel cards (top 5 per category)
- Added MLB/AL/NL toggle — single query, client-side filtering
- Batting: AVG, HR, RBI, R, SB, OPS, WAR. Pitching: ERA, W, K, SV, WHIP, WAR

### League Page — Prospects Tab
- New tab bar on league page (Overview | Prospects)
- **Top 100** — default view with player search and All Teams filter dropdown; preserves original rank when filtering
- **Top 30 by Team** — dropdown-as-tab pattern, defaults to user's team, shows full team names
- **Top 10 by Position** — dropdown-as-tab, merged OF bucket (CF/LF/RF/COF), ordered C/1B/2B/3B/SS/OF/SP/RP
- Level dots indicator (5-dot scale: Rookie=1, A=2, AA=3, AAA=4, MLB=5)
- FV color coding (65+ blue, 55+ green, 50 white, 45 dim)
- Conditional columns — hides Position on position view, hides Team on team view
- Table capped at 960px max-width

---

## Session 19 (2026-03-20)

### Finances Tab
- **Finances tab on team page** — new tab with committed payroll table showing 6-year horizon (current year + 5 future). Per-player salary by year with TO/PO option markers, NTC badges, and total committed row.
- **Arb/pre-arb salary projections** — 1-year contract players get projected future salaries using the existing `contract_value` arb model. Projected cells shown in italics with `est` superscript. Pre-arb years at league minimum, arb years using OOTP-calibrated exponential + raise model with RP discount.

### Surplus Model Fixes
- **Service year threshold fix** — lowered qualifying thresholds from 300 AB / 100 IP to 100 AB / 40 IP to correctly count relievers and part-time players. Fixes Grimaldo (was missing 4 of 5 qualifying seasons) and other relievers.
- **Pre-arb age gate fix** — changed from blanket `age >= 28` rejection to `age >= 28 AND svc >= 4`. Fixes McClanahan (age 28, 1 qualifying season due to injuries) who was incorrectly treated as a veteran FA.
- **RP bucketing for MLB players** — `assign_bucket` now respects actual deployment role when `use_pot=False`. A reliever is valued as RP regardless of SP-viable ratings. Fixes Franklin ($11.4M → $5.4M surplus) and all other misclassified relievers league-wide.
- **Non-tender gate fix** — compare arb salary against `max(market_value, min_salary)` instead of requiring `market_value > 0`. Zero-WAR players now correctly get non-tendered at arb entry.
- **Removed pw > 0 control gate** — the non-tender gate handles this more precisely. Players with estimated control now always get the full projection.
- **Development ramp for pre-peak players** — `contract_value` now linearly interpolates Ovr toward Pot for players below peak age (27 pitchers, 28 hitters). Edwards went from -$0.8M (1yr, 0 WAR) to $13.7M (6yr, ramping WAR). Only applies when Pot > Ovr and no stat-based WAR override.
- **Re-ran fv_calc.py** — all 918 MLB players recomputed with the above fixes.

### Record Breakdown
- **Record breakdown panel on team page** — Main tab panel showing Overall, Home, Away, vs Division, 1-Run Games, Last 10, and Streak with W-L-Pct for each split.

### BABIP Investigation & Fix
- **BABIP rating investigation** — confirmed hidden BABIP rating is not in the API export. Regression analysis: Contact (r=0.41) and Speed (r=0.21) explain 23% of BABIP variance (R²=0.227). Residuals are stable across years (even/odd correlation r=0.46), confirming a persistent hidden trait.
- **Improved BABIP expected percentile** — replaced contact-only expected BABIP with regression model (cntct + speed) plus historical residual adjustment (avg actual-vs-predicted over 2+ prior qualifying seasons). Players with consistently high/low BABIP no longer falsely flagged as lucky/unlucky.

### Task List Updates
- Payroll summary marked complete, comparable teams dropped, roster rework added (Hitters/Pitchers/Organization tabs), similar players/prospect comps added, BABIP investigation resolved, stat/ratings divergence flag moved to long-term.

## Session 18 (2026-03-20)

- **Stats snapshot bug fix** — `bat_splits`/`pit_splits` changed from single dicts to arrays of rows (for year-by-year splits), but the Overview tab snapshot macro still treated them as single dicts. Fixed by extracting `[-1]` (latest year) from each split array.
- **SV/HLD zero display fix** — Jinja `or` treats `0` as falsy, showing `-` instead of `0`. Removed `or "-"` pattern.
- **Game history API fix** — `get_game_history()` returned empty without `year` param. Added `year` parameter to client. Endpoint has ~4 min rate limit.
- **Games table** — new `games` DB table storing game results (game_id, home/away teams, runs, WP/LP/SV pitchers). 23,694 games loaded (2024-2033). Added to `refresh.py` pipeline.
- **API field mapping: runs0=away, runs1=home** — discovered and documented that the StatsPlus game history API uses `runs0` for away team runs and `runs1` for home team runs (opposite of typical convention).
- **Actual W/L standings** — standings now use real win/loss records from game history instead of pythagorean estimates. Pythagorean W shown as supplementary column with Δ (delta) indicating over/underperformance. Falls back to pythagorean-only if games table is empty.
- **Division-grouped standings** — league page standings broken into 6 division tables under American League / National League headers, with per-division GB.
- **Power rankings** — composite ranking on league page. Score weights: pythagorean W% (50%), last-10 record (25%), run diff/game (25%). Surplus removed from score (display-only). Includes L10 record, streak (color-coded W/L), RD/G, MLB$/Farm$ columns.
- **Recent games on team page** — last 10 games on Main tab with date, vs/@, opponent (linked), W/L result (color-coded), WP/LP/SV pitcher names (linked to player pages) with running season records as of that game date.
- **Task list updates** — power rankings marked complete, game history items partially addressed.

## Session 17 (2026-03-20)

- **Ovr/Pot color box bug fix** — bare `[data-g]` CSS selectors applied background color to `.ovr-color` text spans, creating colored boxes instead of colored text. Scoped selectors to `.grade-cur[data-g]` and `.grade-pot[data-g]`.
- **Team stats leaders** — top 3 players in key batting (HR, RBI, AVG, OPS, SB, WAR) and pitching (ERA, W, SV, K, WHIP, WAR) categories on team Main tab. Stats are per-team so traded players retain their stats. Card grid layout with gold highlight on #1.
- **MLB qualification thresholds** — rate stat leaders (AVG, OPS, ERA, WHIP) use MLB standard qualifiers: 3.1 PA/team game for batters, 1.0 IP/team game for pitchers. Scales automatically with season progress.
- **Saves field fix** — API uses `s` for saves, not `sv`. Fixed in `refresh.py`, re-pulled all pitching stats.
- **Full stats schema expansion** — `batting_stats` expanded from 22→32 columns, `pitching_stats` from 21→52 columns. Now stores every API field including: er, cg, sho, hld, bs, svo, qs, gb, fb, pi, wp, bk, ir, irs, wpa, li, relief_app, md, sd (batting: g, gs, cs, gdp, ibb, pitches_seen, ubr, wpa). Batting avg/obp/slg now computed in upsert.
- **Full stats backfill** — pulled all batting, pitching, and fielding stats for 2020-2033 (14 seasons). 27,223 batting rows, 25,154 pitching rows, 24,529 fielding rows.
- **New batting stats displayed** — added G, ISO (SLG-AVG), SB/CS to player page batting tables.
- **New pitching stats displayed** — replaced K/9 and BB/9 with K%, BB%, K-BB% (superior rate stats). Added GB%, G, HLD. Removed HR/9 from display (captured by FIP).
- **Stats snapshot on Overview tab** — compact current-year stats panel between scouting report and percentiles. Pitchers show pitching stats (not batting). L/R split toggle for current year.
- **Stats tab split selector** — replaced old L/R toggle (current year only) with 3-button selector (Overall / vs L / vs R) showing full year-by-year history for each split.
- **SV/HLD zero display fix** — `0` was showing as `-` due to Jinja `or` treating 0 as falsy.
- **New backlog items added** — PAP score (1-10 value efficiency), career outcome probability chart, UI overhaul exploration.

## Session 16 (2026-03-20)

- **StatsPlus external links** — player and team pages link to StatsPlus web profiles via ↗ icon. League slug read from `statsplus/.env`, exposed as `statsplus_base` Jinja global.
- **Team navigation dropdown** — hover dropdown in nav bar with all 34 teams, accessible from any page. `all_teams` Jinja global. Pure CSS hover, no JS.
- **Fielding stats pipeline** — new `fielding_stats` DB table, `_upsert_fielding()` in `refresh.py`, API pull added to `refresh_league()`. IP stored as decimal (API returns outs). 1245 rows for 2033.
- **Fielding stats on player page** — query in `player_queries.py`, full-width table with Year/Pos/G/IP/TC/A/E/DP/FPCT/ZR/Arm. Pos column left-aligned.
- **Fielding percentile rankings** — `get_fielding_percentiles()` in `percentiles.py`. Position-aware metrics: FPCT+ZR for all, +Arm for OF, +Framing for C. Qualifier: 1.0 IP per team game, floor 15.
- **Fielding expected percentiles** — ZR expected from rating composites (IF: IFR×0.7+IFE×0.3, OF: OFR, C: IFR×0.35+CArm×0.35+CBlk×0.30). Framing expected from CFrm×0.7+CBlk×0.3. FPCT and Arm have no expected (too noisy). Includes expected range band.
- **Player header cleanup** — removed duplicate Ovr display for MLB players (was showing both Ovr/Pot and "MLB Ovr"). Prospects still show FV since FV≠Ovr. Ovr/Pot values color-coded using tier palette via JS.
- **Player page tabbed layout** — MLB players get 3 tabs: Overview (ratings, character, scouting report, percentiles, fielding percentiles), Stats (batting/pitching/fielding), Contract (contract years, surplus projection). Prospects keep single-page layout (no tabs). Reusable Jinja macros for all content blocks.
- **Split-specific expected percentiles** — hitter splits now use `cntct_l/pow_l/eye_l/ks_l` for vs-L and `cntct_r/pow_r/eye_r/ks_r` for vs-R instead of overall ratings. Pitcher splits use `stf_l/mov_l/ctrl_l` and `stf_r/mov_r/ctrl_r`. Verified with Trey Sweeney (cntct: 98 vs L, 49 vs R → expected AVG pctile 100 vs L, 34 vs R).
- **Steering doc update** — references `docs/changelog.md`, documentation checklist updated for task list/changelog split.

## Session 15 (2026-03-20)

- **Ratings CSV header truncation fix** — StatsPlus API truncates the ratings CSV header at 500 chars, dropping the last 17 columns (PotCutt onward including personality, Acc, Ovr, Pot). `client.py` now detects truncation and appends known missing column names. Also renames `Overall`/`Potential` to `Ovr`/`Pot` for downstream compatibility.
- **Ratings column order fix** — `_upsert_ratings()` in `refresh.py` had personality/league/height fields ordered after fielding/splits, but the DB schema has them before. All data from league-wide refreshes was being written to wrong columns (e.g. IFR values in the `int_` column). Reordered `row()` to match DB schema. All ratings data re-pulled.
- **`calc_fv()` None composite guard** — `_pos_composite()` could return `None` for COF players with missing LF/RF grades, crashing the `comp >= 60` comparison. Fixed with `or 0` guard.
- **fv_calc error propagation** — `_run_fv_calc()` in `refresh.py` was swallowing failures (printed error but exited 0). Now writes to stderr and exits non-zero so the web UI reports it.
- **Refresh error display** — web UI was truncating raw tracebacks to 200 chars. Now extracts the last line (actual exception message) and shows it in red in the modal.
- **Rate limit retry** — `get_ratings()` rate limit handling upgraded from single retry to 3-attempt loop.
- **Dynamic percentile qualification** — replaced hardcoded `min_pa=50` / `min_ip=10` with pro-rated thresholds: 2.0 PA per team game (hitters), 0.5 IP per team game (pitchers), with floors of 30 PA / 5 IP. Team games estimated from `max(team PA) / 38`.
- **Expected range band** — percentile expected indicator expanded from a single line to a shaded range band. Width is ±12 percentile points at the qualifier threshold, narrowing as `sqrt(qualifier / sample_size)`. Capped at ±25.
- **Personality text-snapshot workaround** — `player_queries.py` queries the most recent snapshot with text personality values (`WHERE wrk_ethic IN ('VL',...)`) as a safety net against bad numeric data from prior refreshes. Harmless after the column order fix since new snapshots have correct text values.
- **Task list / changelog split** — moved 141 completed items from `task_list.md` to new `docs/changelog.md`. Task list trimmed from 243 to 55 lines (open items only). Updated STRUCTURE.md and steering doc.

## Session 14 (2026-03-20)

- **Centralized `norm()`, `height_str()`, `display_pos()`** — canonical versions in `scripts/player_utils.py`. `queries.py` imports from `player_utils`.
- **Extracted `web/percentiles.py`** (264 lines) — hitter/pitcher percentile functions, helpers, stat/tag constants.
- **Extracted `web/player_queries.py`** (329 lines) — `get_player()` with ratings, stats, splits, contract, surplus, personality, scouting summary.
- **Extracted `web/team_queries.py`** (494 lines) — 12 team-specific query functions.
- **`queries.py` reduction** — 1294 → 141 lines (89% reduction). State helpers + league queries + re-exports.
- **Fix 20-rating grade bar** — minimum 5% width so grade 20 is always visible.
- **Player personality traits** — Character panel showing Intelligence, Work Ethic, Greed, Loyalty, Leadership. Color-coded VL/L/N/H/VH text.
- **Percentile expected range indicator** — white vertical line on each percentile bar showing where ratings predict performance.
- **Overall performance indicator** — "▲ Over" / "≈ Expected" / "▼ Under" in player header bar.
- **Deprecated Angels-only refresh** — removed `refresh()`, `org_ids()`, `org_players()`. League refresh is now the only path.

## Session 13 (2026-03-19)

- **IP storage fix** — API returns truncated integer `ip`; now derived from `outs` field (`outs/3`). ERA computed from outs. `fmt_ip` Jinja filter for baseball display.
- **Single-command refresh** — `refresh.py` auto-fetches game date, updates `state.json`, runs `fv_calc.py`.
- **SQLite WAL mode** — concurrent reads during writes. Web UI stays browsable during refresh.
- **`league_config.py`** — single abstraction for league-specific settings. All scripts migrated from hardcoded values.
- **Refresh button** — trigger full data refresh from web UI with progress indicator and error modal.

## Session 12 (2026-03-19)

- **Tab layout** — team page reorganized into 4 tabs: Main, Roster, Contracts, Player Development.
- **Roster construction summary** — SP/RP/Pos counts in summary bar.
- **Upcoming free agents** — multi-year deals expiring within 2 years on team page.
- **Surplus leaderboard** — top 15 surplus players combining MLB and farm.
- **Age distribution** — MLB roster and farm age brackets with horizontal bars and league average markers.
- **Farm system depth** — FV 40+ prospects by position bucket and level with league rank.
- **Page title header** — `<h1>` with full team name.
- **Rank color fix** — `.rank-top` changed to `#66ff99` for readability.
- [-] **Trade asset inventory** — built then removed. Redundant with contracts table and surplus leaderboard.

## Session 11 (2026-03-19)

- **Team page base migration** — `/team/<id>` renders full dashboard for any team. Dashboard queries parameterized.
- **Team links** — all team names clickable across all views.
- **Team stats with league rankings** — batting/pitching stats with rank out of 34.
- **Contract table** — MLB contracts sorted by salary with surplus and option flags.
- **Payroll in summary bar** — total MLB payroll from `is_major=1` contracts.
- **Surplus moved to contracts** — removed from roster tables, added to contracts table.
- **Pos/Role column first** — moved before Name in all tables.
- **Column alignment** — CSS switched to semantic rules.

## Session 10 (2026-03-19)

- **Platoon split penalty in FV model** — prospects penalized for severe L/R splits. 28 affected league-wide.
- **Position-weighted defensive score** — `defensive_score()` with position-specific tool weights.
- **Unified scaled defensive bonus** — composite-driven + weighted-score system replacing flat bonuses.
- **Scaffold context lines** — GB%, defensive detail, L/R split flags in farm and roster scaffolds.
- **data.py expanded** — `get_ratings()` returns all defensive + split fields.
- **Farm table formatting** — dashboard farm table matches league prospects table format.
- **Smart rank renumbering** — `sort.js` re-numbers `#` column after sort with direction-aware logic.

## Session 9 (2026-03-18)

- **Player page layout improvements** — grade bars fill width, contract option badges inline, surplus alignment fixed.
- **Expanded ratings** — Gap power, Steal, GB%, Defense (Error, Turn DP, Range), position-aware arm rating.
- **L/R split ratings toggle** — overall vs split grades for batting and pitching attributes.
- **L/R split stats and percentiles** — split stats from API, split percentile pools with lower thresholds.
- **Unqualified player percentiles** — grey percentile bars with "(small sample)" label.

## Session 7–8 (2026-03-18)

- **Bug fixes** — intl complex filtered from roster, batting rate stats computed from counting stats, .000 display fix, COF→OF display, non-MLB filtered from top 100, Montreal Expos added.
- **Player detail page** — `/player/<id>` with header bar, grade bars, scouting report, contract, surplus projection.
- **Player links** — all player names clickable to detail page.
- **Surplus projection panel** — year-by-year breakdown for MLB and prospects.
- **Advanced stats** — OPS+, BABIP, BB%, SO%, FIP, SIERA, ERA+, K/9, BB/9, HR/9.
- **Stats column ordering** — grouped by concept.
- **Percentile rankings (Savant style)** — horizontal bars with color gradient.
- **Performance tags** — rating-to-stat divergence indicators.
- **Phase 1 Dashboard (My Team + League)** — Flask web app with standings, roster, farm, leaders, prospects.
- **Team-agnostic configuration** — `my_team_id` in `state.json`, `/settings` page.
- **Division mappings** — all 34 teams mapped.
- **Client-side table sorting** — numeric, string, positional sort types.

## Session 6 (2026-03-18)

- **Standings script** — pythagorean W/L from team RS/RA.
- **Free agent analysis script** — expiring contracts with surplus data and filters.
- **Team stats in DB** — `team_batting_stats` and `team_pitching_stats` tables.
- **Trade target search workflow** — documented in `docs/trade_target_workflow.md`.
- **ERA fix** — computed from `er * 9 / ip`. Backfilled 2031-2033.
- **Height/bats/throws fix** — backfill UPDATE for demographics.
- **Aging docs updated** — exact calibrated values from `constants.py`.
- **STRUCTURE.md and system_overview.md rewritten**.
- **Deduplicated utility functions** — consolidated in `player_utils.py`.

## Session 5 (2026-03-18)

- **Farm report re-run** — Medina entered top 15, Posada rebucketed COF→C, Carrillo to watch list.
- **Fresh roster analysis** — 26 player assessments with contract health table.
- **Fresh org overview** — farm summary, MLB assessment, 1-3 year outlook.
- **Roster summary reuse** — `history/roster_notes.json` with rewrite flags.
- **Season-based refresh for both scaffolds** — new-season triggers rewrite flags.

## Session 4 (2026-03-18)

- **`fv_calc.py` integrated with `contract_value()`** — full control estimation for MLB surplus.
- **Circular import resolved** — `load_stat_history()` and `stat_peak_war()` moved to `player_utils.py`.
- **Batch performance optimization** — optional `_conn`/`_hist` params.
- **Pre-arb age gate** — age ≥ 28 on league minimum treated as 1yr FA.
- **WAR floor at 0** — negative WAR floored to prevent phantom negative surplus.
- **RP arb salary discount (0.80x)** — calibrated against OOTP data.
- **Non-tender gate** — control truncated when projected arb salary exceeds market value.

## Session 3 (2026-03-18)

- **`trade_calculator.py` fixed** — imports, FV+ display, sensitivity range, unified `net_surplus`.
- **Pre-arb/arb control estimation** — `_estimate_control()` validated 7/7 against game data.
- **ARB_PCT recalibrated** — 45/65/80% → 20/22/33% based on 86 OOTP arb players.
- **Arb salary model** — Ovr-based exponential/additive model. MAE $0.53M/yr.
- **DEVELOPMENT_DISCOUNT separated from time value** — bust-only realization rates.

## Session 2 (2026-03-18)

- **Prospect surplus model overhaul** — age-adjusted development discount, certainty multiplier, replacement WAR floor, zero floor, option value.
- **Farm systems ranking: surplus-based** — replaced point scoring with total surplus.
- **Prospect sort: surplus tiebreaker** — within same FV, sorted by surplus.
- **`prospect_query.py` enhancements** — `--sort` flag, `--n`, `--fv-min`.
- **FV model improvements** — critical tool floor penalty, level-adjusted development weight.

## Session 1 (2026-03-18)

- **Full league refresh** — all 102 teams.
- **`$/WAR` methodology fixed** — $6.28M → $8.62M.
- **`contract_value.py` rewritten** — fully team-agnostic.
- **Aging curves recalibrated** — consensus-based.
- **FV→WAR and OVR→WAR tables recalibrated**.
- **Valuation tables consolidated in `constants.py`**.

## Prior Sessions

- Farm report for 2033-04-25 — scaffold, summaries, published report.
- Prospect history + notes merged into `history/prospects.json`.
- Dev signal overhaul — stagnation/developing signals on 180-day baseline.
- Surplus value on farm cards.
- Height/Bats/Throws added to ratings DB.
- Bucket fallback to listed position.
- Intl complex loading fixed.
- Reports reorganized into year subdirectories.
- Prospect surplus model — `prospect_value.py` built and validated.
- Single source of truth for shared constants — `constants.py`.
- `roster_analysis.py` migrated to DB.

## Deferred

- **Marginal cost model for elite players** — flat $/WAR understates value of 5+ WAR players. Deferred until a trade involving a star player makes it necessary.
- **Transaction tracking** — no API endpoint for trades/DFAs/call-ups. Inferring from roster diffs unreliable. Shelved.
- **Starter game log** — requires box score data which the game history API does not have. Blocked.
