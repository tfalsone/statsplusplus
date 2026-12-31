# StatsPlus API — Wiki Analysis & Coverage Matrix

> **Status:** Living · **Owns:** API endpoint coverage and field usage (`src/statsplusplus/client/`, `src/statsplusplus/data/refresh.py`)
> **Writing standard:** prose · **Last verified against code:** Session 174 (`/atbats` ids are not stable across pulls, so each complete pull is authoritative for its seasons, `#217`); Session 173 (read against `data/refresh.py` after the aggregate unit check before the at-bats spawn decision, which touches no endpoint or field, `#145`); Session 132 (`/atbats` stored into `plate_appearances`, `#145` slice 2, strict reads and pacing hand-off)

Analysis of the live StatsPlus API documentation compared against `src/statsplusplus/client/statsplus.py` and `src/statsplusplus/data/refresh.py`. Captures authentication, status codes, rate limits, caching, full endpoint coverage, field-level gaps, and tracked follow-ups.

Sources audited (2026-12-17):
- https://wiki.statsplus.net/web-tools/statsplus-api
- https://wiki.statsplus.net/web-tools/statsplus-api/votes
- https://wiki.statsplus.net/web-tools/draft-help

---

## 1. Authentication & Protocol Changes (Effective `2026-10-19`)

Since **2026-10-19**, almost all StatsPlus API requests require caller identification via a per-team **API token** (found on the league Preferences page; valid 90 days for one team in one league) or a logged-in browser session. Stats++ uses **token-only auth** (session cookies were removed in Session 101).

### Passing the token
- **Preferred:** HTTP header `Authorization: Bearer <token>` (keeps the token out of URLs, logs, and tracebacks).
- **Fallback:** URL query parameter `?token=<token>` (for spreadsheets/BI tools that cannot send headers).
- **Current client status (shipped Session 125, `#50`):** `_fetch()`, `tokencheck()`, and `refresh_token()` send `Authorization: Bearer <token>` headers and never append `?token=` to URLs.

### Which endpoints require auth (live contract since `2026-10-19`)

| Endpoint | Requirement |
|---|---|
| `/date` | Nothing |
| `/tokencheck`, `/tokenrefresh` | The token to check or replace |
| `/ratings?osa=1` (and its `/mycsv`) | Nothing — anonymous requests limited to 1 / 15 min / IP (token requests get the 5-min / team limit) |
| `/atbats`, `/votes`, `/ratings?date=YYYY-MM-DD` | **Token only** — browser session is not accepted |
| Everything else | Token or browser session |

### Token lifecycle & programmatic rotation (`/tokenrefresh`)
- **90-day expiry:** Expired tokens return `API token has expired. Tokens are valid for 90 days; log in on the website to refresh your token.` Unknown tokens return `Invalid or unknown API token`.
- **Breaking status-code change (`2026-10-19`, handled Session 125, `#50`):** Both expired and unknown tokens return **HTTP `401` plain text** (not HTTP `200`). `_fetch()` inspects `401` bodies via `_classify_message()`, raising `TokenExpiredError` on auth messages while restoring the body stream and re-raising `HTTPError` on invalid-parameter `401`s (never retrying either).
- **`/tokencheck`:** Sent with `Authorization: Bearer`. Returns team ID (plain text, HTTP `200`), or HTTP `400`/`401` (`Invalid Token` / `Token expired`), with any echoed token redacted in returned error strings. Used by Settings "Test Connection".
- **`POST /tokenrefresh/` (shipped Session 125, `#51`):** Replaces a still-valid token with a new 90-day token (`GET` returns `405`). Returns JSON `{"token", "expires", "rotated"}`. Tokens under 7 days old come back unchanged (`rotated: false`, zero disk writes). `refresh.py:_maybe_refresh_token()` invokes `client.refresh_token()` under the per-league refresh lock (skipping env-var-only runs) and persists rotated tokens atomically via `set_statsplus_token()` (temp file + `fsync` + `os.replace`); `web/settings_routes.py:onboard_step3` re-reads `state.json` before calling `client.get_teams()`.

---

## 2. Error Handling, Status Codes & Content-Types

### HTTP-200 plain-text trap
Data endpoints still return human-readable status/error messages as **HTTP `200` `text/plain`**, including:
- `Request too soon, wait N seconds before requesting again` / `Past date requests are limited to one every 15 minutes, wait N seconds` / `Request too soon, 10 requests per minute allowed - wait N seconds...`
- `Ratings are not published for this league`
- `The ratings are being updated, please try again in a few minutes` (`start_ratings_export` retries 3 attempts about 20s apart, then raises `RatingsUpdatingError`; `_fetch` also retries HTTP `500`/`502`/`503`/`504` up to 3 times, see `client_reference.md`)
- `Request ID ... still in progress, check back soon`
- `Finances are not enabled for this league` (`/finances`)
- `At-bat data has not been imported for this league yet...` (`/atbats`)
- `Voting is still open for YYYY...` (`/votes`)

`_fetch` checks `Content-Type` and routes non-`text/csv`, non-JSON bodies through `_classify_message()`. **Note:** several CSV endpoints (`/teams`, `/players`, `/contract`, `/contractextension`, `/atbats`, `/player*statsv2`) intentionally serve CSV data with `Content-Type: text/plain`, so `_classify_message()` must recognize human error strings explicitly and let unrecognized bodies fall through as CSV.

### Status codes

| Code | Meaning |
|---|---|
| `200` | Success — **check Content-Type & body** for human messages |
| `204` | No data for this request (e.g., stats year with no rows). Note: `/finances`, `/gamehistory`, and `/atbats` return a header-only CSV instead of `204`; `/votes` returns `{"award": ..., "results": []}` |
| `400` | Too many repeated `year`/`lid` values (max 25, or >50 league×season pairs on `/votes`), malformed date/year on `/gamehistory`, or bad/expired token on `/tokencheck` |
| `401` | **Missing, unknown, or expired token** OR **invalid parameter value** (`year`, `lid`, `pid`, `split`, `retired`, `level`, `award`, `gametype`). The plain-text body states which. Retrying the same request will not help |
| `404` | No such API endpoint |
| `405` | Wrong HTTP method (e.g. `GET /tokenrefresh`), or endpoint not enabled for this league (`/exports`) |
| `429` | Team-stats render rate limit |

### Content-Types by endpoint

| Endpoints | Content-Type | Notes |
|---|---|---|
| `/teams`, `/players`, `/contract`, `/contractextension`, `/atbats` | `text/plain; charset=utf-8` | Streamed CSV (`Content-Disposition: inline`) |
| `/playerbatstatsv2`, `/playerpitchstatsv2`, `/playerfieldstatsv2` | `text/plain` | CSV body |
| `/gamehistory`, `/schedule`, `/teambatstats`, `/teampitchstats`, `/mycsv`, `/finances` | `text/csv` | `/finances` inline; others attachment |
| `/exports`, `/lgdata`, `/ballparks`, `/tradeblock`, `/votes`, `/tokenrefresh` | `application/json` | JSON |
| `/date`, `/tokencheck`, `/draftpool` | `text/plain` | Plain text / CSV (`/draftpool`) |

---

## 3. Rate Limits

| Endpoint | Limit | Refusal |
|---|---|---|
| `/ratings` (session or token, incl. authenticated `?osa=1`) | 1 request / 5 min / team | HTTP `200` plain text `Request too soon, wait N seconds...` |
| `/ratings?date=YYYY-MM-DD` (token-only) | 1 past-date render / 15 min / team (on top of 5-min limit; 30-min cache for repeated date) | HTTP `200` plain text `Past date requests are limited to one every 15 minutes, wait N seconds` |
| `/ratings?osa=1` (anonymous) | 1 request / 15 min / IP | HTTP `200` plain text |
| `/gamehistory` | 1 request / 5 min / team | HTTP `200` plain text |
| `/teambatstats`, `/teampitchstats` | 1 render / min / caller + 30s per-year lock while rendering | HTTP `429` |
| `/atbats` (token-only) | 1 request / 60s / team | HTTP `200` plain text |
| `/votes` (token-only) | 10 requests / min / team | HTTP `200` plain text |

- Collecting an already-rendered copy costs nothing and does not count against render limits.
- `_fetch` proactively paces `/teambatstats`, `/teampitchstats`, and `/gamehistory` (`_RENDER_MIN_INTERVAL = 62.0`) and memoizes identical render URLs within a refresh (`begin_render_cache` / `clear_render_cache`).

---

## 4. Caching & Best Practices

- **Poll `/date` first** (no conditional `ETag`/`Last-Modified` headers exist). These endpoints only change when the in-game date changes: `teams`, `players`, `date`, `contract`, `gamehistory`, `schedule`, `teamstats`, `playerstats`, `ballparks`, `lgdata`, `ratings`, `finances`.
- `draft`, `exports`, and `tradeblock` can change at any time.
- Always parse by column header name, never column count or position.
- Send an identifying `User-Agent` (bot filtering is active; `statsplus.py` sends `statsplusplus/1.0`).
- Repeated `year`/`lid` parameters are capped at **25** per request (HTTP `400` if exceeded).

---

## 5. Full Endpoint Coverage Matrix (20 Documented Endpoints)

| Endpoint | Client Method (`statsplus.py`) | Consumed by Refresh / App | Gap / Opportunity & Tracking |
|---|---|---|---|
| `/date` | `get_date()` | Refresh gate | Current (note: requires no auth per wiki) |
| `/tokencheck` | `tokencheck()` | Settings Test Connection | Current (`Authorization: Bearer`, token redaction) |
| `/tokenrefresh` | `refresh_token()` | `refresh.py` locked auto-rotation (`state.json`) | Shipped Session 125 (`#51`) |
| `/teams` | `get_teams()` | `teams` table | Current |
| `/players` | `get_players(retired=...)` | `players` table | Core + extended + 8 newly documented cols (`college`, `hsc_status`, `nick_name`, `birth_*`, `second_nation_id`, `last_team_id`) stored |
| `/contract` | `get_contracts()` | `contracts` table | Fully covered |
| `/contractextension` | `get_contract_extensions()` | `contract_extensions` table | Stored and merged into `player_inputs` / unified evaluation (`#15`) |
| `/lgdata` | `get_lgdata()` | `standings`, `league_meta`, MiLB IDs | Current |
| `/exports` | `get_exports()` | Not stored | Admin/commish utility; low priority |
| `/gamehistory` | `get_game_history(year=..., start=..., end=..., lid=...)` | `games` table | Incremental `start=`, repeatable `year`, and Sept-2026 cols (`*_name`, `cg0`/`cg1`) stored |
| `/schedule` | — | — | **NEW:** Full current-season played + remaining schedule (`lid`, `all=1`, `tid`, `start`, `end`). Unlocks Strength of Schedule & season-phase detection (`P3` in `task_list.md`) |
| `/teambatstats` | `get_team_batting_stats()` | `team_batting_stats` | Render-paced 1/min; fetched only for current & prior year (`hist_years` derived locally from `mlb_batting_stats`, `#44`) |
| `/teampitchstats` | `get_team_pitching_stats()` | `team_pitching_stats` | Same (`#44`) |
| `/playerbatstatsv2` | `get_player_batting_stats()` | `batting_stats` | Repeatable `year`/`lid` (chunked `<=25`), `level=`, HTTP `204` shipped (`#55`) |
| `/playerpitchstatsv2` | `get_player_pitching_stats()` | `pitching_stats` | Same (`#55`) |
| `/playerfieldstatsv2` | `get_player_fielding_stats()` | `fielding_stats` | Same (`#55`) |
| `/finances` | `get_finances()` | `team_finances` table | Shipped (`#52`): non-fatal refresh upsert + Offseason FA budget auto-seed (manual override preserved) |
| `/atbats` | `iter_atbats()` / `get_atbats()` | `plate_appearances` | Shipped (`#145`): per-PA rows with `exit_velo`, `launch_angle`, `sprint_speed`, `hit_loc`, `hit_xy`. Current season only, major-league games only (plus one exhibition game in the sample), whole league in one response (about 25 MB for a full season), paced with the 1-per-minute render window (the refresh hands its last paced-request time to the background ingest). `iter_atbats(strict=True)` treats a non-CSV body (error page, empty body) as a failed request. The `id` column is not stable across pulls (an import can renumber it), so each complete pull replaces the stored rows of the seasons it contains, unless it lacks stored plate appearances, in which case nothing is written (`#217`; operator override `STATSPP_ATBATS_REPLACE=1`). Columns and units in `client_reference.md` |
| `/votes` | — | — | **NEW:** Multi-year GM award ballots (`allstar`, `gg`, `ss`, `mvp`, `cy`, `rookie`, `reliever`, `gm`, `hof`). Token-only (`P3` in `task_list.md`) |
| `/draftv2` | `get_draft(lid=..., all_picks=...)` | Draft board / API | Shipped (`#53`, `#25`): `?all=1` full order + shared stale prior-draft pick filtering |
| `/draftpool` | `get_draft_pool(lid=...)` | Live draft board | Shipped (`#53`): live undrafted pool + bonus demands (CSV upload fallback kept) |
| `/tradeblock` | `get_tradeblock()` | `trade_block` table | Current |
| `/ballparks` | `get_ballparks(lid=...)` | Not stored | Client wrapper exists; storage & team-page display tracked in `task_list.md` (`P3`) |
| `/ratings` (+`/mycsv`) | `start_ratings_export(date=..., osa=...)`, `get_ratings(date=..., osa=...)` | `ratings`, `ratings_history` | Shipped (`#54`): `?date=YYYY-MM-DD` backfill + `AsOf` header repair + polite `spp-backfill-ratings` CLI; `&osa=1` exposed |

---

## 6. Field-Level Audit (Existing Endpoints)

### `/players`
Phase 1 (Session 69) and Session 87 (`Organization ID`, `League ID`, `?retired=0`, `years_protected_from_rule_5`, `draft_eligible`) are stored in `refresh.py:_upsert_players` (`L40-96`), along with `secondary_service_years` (`L50`).

Fields documented on the live wiki that are **not stored** on `players`:

| Field(s) | Notes |
|---|---|
| `pro_service_days_this_year`, `secondary_service_days`, `secondary_service_days_this_year` | Finer MiLB/40-man service granularity (`secondary_service_years` is already stored). |
| `bats`, `throws`, `height` | Intentionally skipped on `players` — sourced from `latest_ratings`. |
| `hall_of_fame`, `inducted`, `draft_supplemental`, `draft_league_id` | Lower-priority historical metadata. |

### `/gamehistory`
Sept-2026 columns (`winning_pitcher_name`, `losing_pitcher_name`, `save_pitcher_name`, `starter0_name`, `starter1_name`, `cg0`, `cg1`) are migrated and stored in `games` (null-safe on older CSVs). Query filters `start`, `end`, `lid`, and repeatable `year` are supported in `get_game_history()` and used for incremental refreshes (`#55`).

### `/contract` & `/contractextension`
All OOTP26 columns are stored, and pending `contract_extensions` are merged onto `ContractTerms` during evaluation (`#15`).

### `/ratings`
Past-date requests (`?date=YYYY-MM-DD`) include an extra `AsOf` column showing when each player's ratings were last recorded, and include retired players who were active on that date. Wiki also updates max export poll guidance from ~5 min to ~15 min.

---

## 7. Action Items (Post-Dec 2026 Audit)

- **Shipped (Session 83 / 87 / 89 / 101 / 125 / 126):** Token-only auth (`Authorization: Bearer`), HTTP `401` auth vs invalid-param handling (`#50`), automatic `POST /tokenrefresh/` rotation with atomic `state.json` persistence (`#51`), `/finances` ingestion & Offseason FA budget auto-seed (`#52`), `/draftpool` + `/draftv2/?all=1` + stale pick guard (`#25`/`#53`), historical `/ratings?date=YYYY-MM-DD` + `AsOf` + polite `spp-backfill-ratings` CLI (`#54`), batched repeatable `year`/`lid` `/player*statsv2` calls + HTTP `204` handling + incremental `/gamehistory?start=` (`#55`), Content-Type guard, `/tokencheck` Test Connection, `/date`-gated refresh, proactive render pacing + intra-refresh render cache, `/players` `?retired=0` + `Organization ID` + `League ID` + Rule 5 columns.
- **Active GitHub Issues:** All `P1`/`P2` API roadmap issues (`#50`–`#55`) shipped! Remaining API enhancements (`/schedule`, `/atbats`, `/votes`, additive `/players`/`/gamehistory` columns) are tracked under `P3` in `docs/task_list.md`.
- **`P3` Backlog (`docs/task_list.md`):** `/schedule`, `/atbats` (Statcast/splits), `/votes` (awards/HOF), `/ballparks` storage, `/ratings?osa=1`, and additive `/players` + `/gamehistory` fields.
