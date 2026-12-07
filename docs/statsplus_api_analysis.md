# StatsPlus API — Wiki Analysis & Action Items

> **Status:** Living · **Owns:** API endpoint coverage and field usage (`src/statsplusplus/client/`, `src/statsplusplus/data/refresh.py`)
> **Writing standard:** prose · **Last verified against code:** Session 122 (affiliate league ids stored from /lgdata; no client change)

Analysis of the updated StatsPlus API wiki (saved at
`docs/StatsPlus APIs _ StatsPlus Wiki.html`). Captures the authentication,
error-handling, rate-limit, and caching behavior the wiki documents, and how
Stats++ adapts. The token-auth and content-type-guard work (originally tracked as
PR #11) shipped in Session 83; the action items below are annotated with status.

Source: https://wiki.statsplus.net/web-tools/statsplus-api

---

## 1. Authentication

Two interchangeable ways to identify as a team:

- **Browser session** — logged in at `statsplus.net/LGURL` and linked to a team,
  visiting the API URL in the same browser. (This is what our current
  cookie-scraping approach mimics.)
- **API token** — `?token=XXXX` query param. **"This is the method to use from a
  script or tool."** Per-team, per-league, found on the league Preferences page.

Stats++ is a script/tool, so the **token is the sanctioned path**; the cookie is
the browser-session emulation. This confirms the premise of PR #11.

> **Update (Session 101):** StatsPlus discontinued session-cookie authentication,
> so Stats++ is now **token-only** — the client no longer resolves, stores, or
> sends a cookie. The browser-session description above is retained for context,
> but the only path the client exercises is `?token=`. Any "login required"
> response is treated as a missing/invalid token.

### Which endpoints require auth (everything else is open)

| Endpoint | Auth required? |
|---|---|
| `/ratings`, `/mycsv` | Yes — except `?osa=1` (open to anyone) |
| `/gamehistory` | Yes |
| `/tradeblock` | Yes |
| `/draftpool` | Only to include the demand column |
| everything else | No |

So auth failures can only surface on these endpoints. `/ratings` is the one that
matters most for us (refresh depends on it).

### Token lifecycle — the critical gap

- **Tokens expire after 90 days.** On expiry the API returns the plain-text
  `API token has expired...` **with HTTP 200** (not an error status).
- An unknown/invalid token returns `Invalid or unknown API token`, also **HTTP 200**.
- The wiki explicitly warns: *"A tool that stores a token should expect to be
  told to refresh it, and should show that message to the user rather than
  treating it as a network failure."*
- Refresh path: the user logs in on the website to get a fresh token.

### `/tokencheck` — the validation endpoint

`https://statsplus.net/LGURL/api/tokencheck/?token=TOKEN`

- Success → returns the **team ID** as plain text (HTTP 200).
- Unknown token / not 36 chars → **HTTP 400** `Invalid Token`.
- Older than 90 days → **HTTP 400** `Token expired`.

Note `/tokencheck` uses proper HTTP 400 error statuses (unlike the data
endpoints, which bury errors in HTTP-200 text). This makes it the clean,
documented way for a tool to validate its token and discover which team it maps
to. Ideal backing for a Settings "Test Connection".

---

## 2. Error handling — HTTP-200-with-plaintext trap (affects cookie AND token)

**This is the highest-value finding, and it affects our current code today, not
just the token PR.**

> "Some errors are returned as HTTP 200 with a plain text body. A tool that only
> checks the status code will save an error message into the file where it
> expected a CSV. Before parsing a response, check that the **Content-Type** is
> what you expected — `text/csv` or `application/json` for real data. Anything
> answered as `text/plain` when you asked for data is a message for a human."

HTTP-200 plain-text "human messages" include:

- `Request too soon, wait N seconds before requesting again` (rate limit)
- `This API requires user to be logged in...` (now treated as a **missing/invalid token**, since cookie auth is gone)
- `Invalid or unknown API token`
- `API token has expired...`
- `Ratings are not published for this league`
- `The ratings are being updated, please try again in a few minutes`
- `Request ID ... still in progress, check back soon`

**Robust defense:** a single content-type / body check in the client's `_fetch`.
If we requested data but got `text/plain` (a human message), do not parse it as
data — surface it (retry for the rate-limit/in-progress cases; raise a clear,
user-facing "refresh your token/cookie" error for the auth cases). One guard
covers token expiry, cookie logout, ratings-not-published, and rate limits
uniformly. This is cleaner than string-matching each message.

**Status (implemented Session 83):** `_fetch` now uses the content-type guard the
wiki recommends. After each response it checks the Content-Type: a `text/csv` or
JSON body is parsed as data; anything else is passed to `_classify_message`, which
branches on the human message:

- auth — `API token has expired` / `Invalid or unknown API token` → raise `TokenExpiredError`;
  `requires user to be logged in` → raise `CookieExpiredError`.
- rate-limit — `wait N seconds` → retry after the stated wait.
- transient — `ratings are being updated` → retry.
- anything else → treated as data (the ratings-poll "still in progress" body is
  left for the poll loop).

This replaced the earlier brittle string-match-only approach and covers both the
cookie and token paths. The remaining non-fatal messages (`Ratings are not
published for this league`) fall through as data and surface downstream.

### Status codes

| Code | Meaning |
|---|---|
| 200 | Success — **but check Content-Type** (see trap above) |
| 204 | No data for this request (e.g. a stats year with no rows) |
| 400 | Too many repeated `year`/`lid` (max 25), or bad token on `/tokencheck` |
| 401 | Invalid parameter value (`year`/`lid`/`pid`/`split`/`retired`) — a bad request, NOT auth. Treat 400/401 the same: request is wrong, retrying won't help |
| 404 | No such endpoint |
| 405 | Wrong HTTP method, or endpoint not enabled for this league (`/exports`) |
| 429 | Team-stats render rate limit (see Rate limits) |

---

## 3. Rate limits

| Endpoint | Limit | Refusal |
|---|---|---|
| `/ratings` (session or token) | 1 request / 5 min / team | HTTP **200** plaintext `Request too soon, wait N seconds...` |
| `/ratings?osa=1` (anonymous) | 1 / 15 min / IP | same |
| `/gamehistory` | 1 / 5 min / team | same |
| `/teambatstats`, `/teampitchstats` | 1 render/min/caller + 30s per-year lock while rendering | HTTP **429** |

- Collecting an already-rendered copy costs nothing and never counts — only the
  render counts.
- The wait time is included in the message, so a tool can sleep exactly that long.
- **Note the inconsistency:** `/ratings` refusals are HTTP-200 plaintext; team
  stats refusals are HTTP-429. Our `_fetch` handles both today (200-body regex +
  429 retry), but this should be validated against the content-type guard above.
- **Proactive pacing (Session 89):** `_fetch` now paces the render-limited
  endpoints (`/teambatstats`, `/teampitchstats`, `/gamehistory`) to the ~1/min
  render cadence — it sleeps out the remaining window *before* firing rather than
  firing early and eating a 429 + retry. This was a real problem on deep retro
  leagues: a 15-year first-refresh backfill 429-stormed for ~40 min (the flat 35s
  retry is shorter than the 60s window, so it re-429'd), which let the ratings
  export request ID expire. `get_ratings` also now re-requests a fresh export on
  an expired request ID instead of returning 0 rows.

---

## 4. Best practices — `/date`-driven caching (optimization opportunity)

- **Poll `/date`** (returns just the game date as plain text) to decide whether
  anything else is worth re-fetching. These endpoints only change when the game
  date changes: `teams, players, date, contract, gamehistory, teamstats,
  playerstats, ballparks, lgdata, ratings`.
- `draft`, `exports`, `tradeblock` may change at any time.
- **No conditional GET** — no ETag/Last-Modified, so a re-request always
  transfers the whole body. `/date` is the cheap poll that gates the expensive
  fetches.
- Leagues sim a few times a week, rarely more than once a day — no point polling
  more than hourly.
- Send a **real User-Agent** identifying the tool (site has bot filtering; we
  already do this).

**Current state:** refresh is idempotent on the same game date, but still does
full fetches. Opportunity: short-circuit a refresh (or skip specific endpoint
pulls) when `/date` hasn't advanced since the last successful refresh —
meaningful because there's no conditional GET.

---

## 5. General API contract notes

- Endpoint pattern: `https://statsplus.net/LGURL/api/APINAME`.
- **Use column headers, never column count/order** — the wiki explicitly warns
  against positional parsing. (Relevant: our ratings-CSV handling registers
  formats by header, which is aligned; keep it that way.)
- Backwards compatibility is attempted but not guaranteed.
- `year`/`lid` repeated params capped at **25** (HTTP 400 if exceeded).

---

## 6. Action items

Ordered by priority. (Most shipped in Session 83 with the token-auth work.)

### High — makes token auth (and cookie auth) safe
1. ~~**Content-type / human-message guard in `_fetch`**~~ **DONE Session 83.**
   `_fetch` checks Content-Type and routes non-data bodies through
   `_classify_message` → retry (rate-limit/transient) or raise
   (`TokenExpiredError` / `CookieExpiredError`). One guard, both auth paths.
2. ~~**Token-expiry surfacing**~~ **DONE Session 83.** `TokenExpiredError` carries
   a user-facing "log in on the site to refresh it" message, shown in the web UI
   and CLI rather than a generic failure.

### Medium — quality of the token integration
3. ~~**Back the token "Test Connection" with `/tokencheck`**~~ **DONE Session 83.**
4. ~~**Onboarding token option**~~ **DONE Session 83** — the token is offered in
   onboarding and Settings as the preferred auth method.

### Lower — optimization / roadmap
5. ~~**`/date`-gated refresh**~~ **DONE Session 83.** Refresh skips redundant pulls
   when the game date is unchanged; `--force` overrides. (A per-endpoint cache
   extension remains a lower-priority backlog item.)
6. **`osa=1` anonymous ratings** — still open. Ties into the OSA-ratings task;
   note the 15-min/IP anonymous limit and that it needs no auth.

---

## 7. Endpoint coverage & untapped-data opportunities (Session 83 first pass)

Comparison of the wiki's documented endpoints against what the client actually
consumes (`src/statsplusplus/client/statsplus.py`). Deeper field-level audit is a
tracked recurring task (`docs/task_list.md` — "StatsPlus API doc-diff review").

### Endpoints we already consume
`/teams`, `/players`, `/date`, `/contract`, `/contractextension`, `/exports`,
`/gamehistory`, `/teambatstats`, `/teampitchstats`, `/playerbatstatsv2`,
`/playerpitchstatsv2`, `/playerfieldstatsv2`, `/draftv2`, `/tradeblock`,
`/lgdata`, plus `/ratings` and `/tokencheck`. (`/ballparks` is wrapped in the
client but not yet consumed by refresh — see below.)

### Documented but NOT consumed — opportunities
- **`/ballparks` park factors (client method exists, not called by refresh).**
  `get_ballparks()` is wrapped in the client but refresh does not call it and the
  payload is not stored. Fields: `avg_r`, `avg_l`, `avg`, `d` (doubles),
  `t` (triples), `hr_r`, `hr_l`, `hr`, plus `capacity`, `stadium_type`,
  `surface`. **Opportunity:** park-adjusted offensive stats and HR normalization
  (a big HR park inflates raw power output); handedness-split HR factors
  (`hr_r`/`hr_l`) could refine platoon/park value. Accepts a `lid` for minor
  leagues too. *(Tracked: API Roadmap Phase 3b — park factors.)*
- **`/draftpool` demand column.** Adding `?token=` to `/draftpool` returns each
  prospect's **bonus demand** (as loaded when the draft started). **Opportunity:**
  factor demand into draft value (over-slot demand reduces attractiveness;
  under-slot creates value) and auto-draft list generation. *(Tracked in the
  Draft Tab backlog: "Bonus demand display + draft value integration.")*
- **`/ratings?osa=1`** — anonymous OSA (scout-independent) ratings; enables
  scouted-vs-OSA divergence analysis. *(Tracked as its own task.)*

### Field-level audit (Session 83 quick pass)

Diffed the wiki's documented columns against what `refresh.py` upserts store.

**`/contract` — fully covered.** All OOTP26 columns present, including the
option/vesting fields, buyouts, `minimum_pa/ip` + bonuses, `mvp/cyyoung/allstar`
bonuses, `no_trade`, `is_major` (Phase 4, complete).

**stat endpoints (`*statsv2`) — no new columns flagged** in the quick pass; the
format tracks OOTP's own stat table dumps. A deeper pass could confirm we store
every advanced column, but nothing jumped out as newly-added.

**`/players` — several documented fields NOT stored (the real gap).** The wiki
notes that in **April 2026** `Organization ID` + `League ID` were added, and
"all the fields after Organization ID" were added to expose as much per-player
info as possible; **July 2026** added the `?retired=0/1` filter. We store the
Phase-1 (Session 69) subset but not these:

| Field | Why it may matter |
|---|---|
| ~~`Organization ID`~~ **(DONE Session 87)** | Stored + used as the canonical org key (`db.ORG_ID_SQL`, Organization ID → Parent Team ID → Team ID). OOTP sometimes leaves Parent Team ID unset for MLB teams but sets Org ID; the wiki Quickstart recommends joining teams on it. |
| ~~`League ID` (on player row)~~ **(DONE Session 87)** | Stored as `player_league_id`; **negative for international-complex players** — now drives the level=8 intl reclassification (was a ratings-`League` heuristic). (`League ID`/`Team ID` = **0** means free agent/retired — distinct from the negative intl case.) |
| ~~`Retired` + `?retired=0`~~ **(DONE Session 87)** | `?retired=0` on steady-state refreshes (full pull only on first refresh / `--full`). ~20-30% fewer player rows. |
| ~~`bats`/`throws` (now on /players)~~ **(SKIPPED Session 87)** | Redundant with the ratings source consumed everywhere via `latest_ratings`. |
| `secondary_service_*`, `pro_service_days_this_year` | Finer service-time tracking (secondary/40-man nuance). |
| ~~`years_protected_from_rule_5`, `draft_eligible`~~ **(DONE Session 87)** | Stored; semantics confirmed vs vMLB data — `ypr 0` = Rule 5-eligible this offseason, `draft_eligible` = amateur-draft (dormant, not Rule 5). Consumed by the offseason Rule 5 panel (`get_rule5`). |
| `last_team_id` | Prior team (recently released/traded context). |
| `hall_of_fame`, `inducted`, `draft_supplemental`, `draft_league_id` | Lower value; historical/completeness. |

**Recommended for a deeper session (in rough priority):**
1. ~~`Organization ID` — fix org attribution where Parent Team ID is unset.~~ **DONE Session 87.**
2. ~~`?retired=0` refresh filter — a cheap refresh-speed win.~~ **DONE Session 87** (full pull on first refresh / `--full`, active-only after).
3. ~~`League ID` negative flag — clean intl-player identification.~~ **DONE Session 87** (`player_league_id`, drives level=8 reclassification).
4. ~~`bats`/`throws` from `/players`.~~ **SKIPPED Session 87** — redundant with the ratings source.
5. ~~Rule-5 / draft-eligible fields — feed roster/protection tooling.~~ **DONE Session 87** — stored, semantics confirmed vs vMLB, and consumed by the offseason Rule 5 panel.

These are additive schema columns + `_upsert_players` field reads (same shape as
the Phase-1 work), plus one refresh query-param change for `?retired=0`.
