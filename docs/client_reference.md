# StatsPlus Client Reference

> **Status:** Living · **Owns:** StatsPlus API client and stored fields (`src/statsplusplus/client/`, `src/statsplusplus/data/refresh.py`)
> **Writing standard:** prose · **Last verified against code:** Session 174 (each complete `/atbats` pull replaces the stored rows of its seasons, `data/atbats_ingest.py`, `#217`); Session 173 (the aggregate of a season built in another exit-velocity unit is rebuilt on first need, `data/batted_ball_aggregate.py`, `#145`); Session 172 (the exit-velocity unit per league, `exit_velo_unit.py`, `#145`); Session 146 (the innings and league constant behind a pitcher's FIP, `data/pitcher_outs.py`, `#145`); Session 132 (`/atbats` ingest, `#145` slice 2)

Python API client at `src/statsplusplus/client/statsplus.py`. Credentials resolved
from league context (`data/app_config.json` → per-league `state.json`) or explicit
`configure()`. All methods return parsed data (list of dicts, or dict) and raise on error.

Import: `from statsplusplus.client import statsplus` (then call `statsplus.get_players()`),
or import specific helpers: `from statsplusplus.client.statsplus import get_players`.
The package `__init__` re-exports `configure`, `refresh_token`, `TokenExpiredError`, `RateLimitedError`, and `RatingsUpdatingError`.

Wiki source: https://wiki.statsplus.net/web-tools/statsplus-api (audited 2026-12-17)

---

## Authentication

The per-team **API token** is the only supported auth method — StatsPlus
discontinued session-cookie authentication. `configure(league_url, token)` sets it
explicitly; `_resolve_creds()` otherwise resolves it from league context.

**Team token** — per-team API token from the league's User Settings (Prefs) page on StatsPlus. Valid for one team in one league; expires 90 days after creation. Sent as `Authorization: Bearer <token>` on all requests (`_fetch`, `tokencheck`, `refresh_token`), keeping tokens out of URLs and logs. Stored per league in `state.json` (`statsplus_token`, plus optional `statsplus_token_expires`), with a global `app_config.json` fallback.

**Automatic rotation (`refresh_token`):** At the start of every locked refresh run (when a persisted token exists on disk), `refresh.py:_maybe_refresh_token()` calls `POST /tokenrefresh/`. Tokens under 7 days old return unchanged (`rotated: false`, zero disk writes); older tokens rotate automatically and are persisted atomically via temp file + `fsync` + `os.replace` before subsequent API calls.

**HTTP `401` handling:** `_fetch` inspects HTTP `401` response bodies via `_classify_message()` — auth failures raise `TokenExpiredError` immediately without retry, while invalid-parameter `401`s restore the response body stream and re-raise `HTTPError`.

**HTTP `5xx` handling:** `_fetch` retries `500`/`502`/`503`/`504` up to 3 times per `_fetch` call (waits 5s, 15s, 30s; 50s total). A numeric ASCII `Retry-After` can lengthen a wait, never shorten it, capped at 60s (so up to 180s per call); HTTP-date and other values are ignored. On render-paced paths each retry waits at least the remainder of the ~62s render window (up to about 186s per call). This budget is per call, not per caller, and is separate from `_retries`, so it also applies to calls that pass `_retries=0`. The response body is never inspected, the `401` and `429` handling is unchanged, and other `4xx` codes are not retried. The retry restamps the render window. After the last retry the `HTTPError` is raised.

**Error classes** (raised by `_fetch` via a content-type / human-message guard, and
re-exported from `statsplusplus.client`):

| Exception | Meaning |
|---|---|
| `TokenExpiredError` | The token is missing, invalid, or past its 90-day life (also raised for a "login required" response, since cookie auth is gone). Refresh it on the site. |
| `RateLimitedError` | A rate-limited endpoint (`/ratings`) is in cooldown. Carries the seconds to wait. |
| `RatingsUpdatingError` | `/ratings` kept answering "ratings are being updated" after 3 attempts about 20s apart (`start_ratings_export`). Not a rate limit; retry later. |

---

## Roster & Teams

### `get_players(retired=None) -> list[dict]`
All players across all orgs and levels. Pass `retired=0` to exclude retired
players (documented July 2026). Refresh does a **full pull on the first refresh
of a league** (captures retired players once) then `retired=0` on subsequent
refreshes for speed; `--full` forces a full re-pull.

**Core fields:**
`ID`, `First Name`, `Last Name`, `Team ID`, `Parent Team ID`, `Level`, `Pos`, `Role`, `Age`, `Retired`

**Extended fields (added April/July 2026).** Most are stored on the `players`
table (see the DB-column notes below); a few are available but intentionally not
stored (marked *not stored*).

| Field | Type | Description |
|---|---|---|
| `Organization ID` | int | Reliable org assignment (sometimes `Parent Team ID` is unset for MLB teams). **Stored as `organization_id`; canonical org key via `db.ORG_ID_SQL` (Organization ID → Parent Team ID → Team ID).** |
| `League ID` | int | Negative for international-complex players. **Stored as `player_league_id`; drives the level=8 intl reclassification.** |
| `date_of_birth` | str | Player DOB |
| `height` | int | Player height (*not stored on players — sourced from ratings*) |
| `weight` | int | Player weight |
| `bats` | int | Batting hand, numeric 1=R/2=L/3=S (*not stored — handedness sourced from ratings*) |
| `throws` | int | Throwing hand (*not stored — sourced from ratings*) |
| `draft_year` | int | Year drafted |
| `draft_round` | int | Round drafted |
| `draft_supplemental` | int | Supplemental pick flag (*not stored*) |
| `draft_pick` | int | Pick within round |
| `draft_overall_pick` | int | Overall pick number |
| `draft_team_id` | int | Team that drafted the player |
| `draft_league_id` | int | League ID at time of draft (*not stored*) |
| `hall_of_fame` | int | HOF flag (*not stored*) |
| `inducted` | int | HOF induction year (*not stored*) |
| `uniform_number` | int | Jersey number |
| `is_active` | int | Active roster flag |
| `is_on_secondary` | int | On secondary (e.g., taxi squad) |
| `is_on_waivers` | int | Currently on waivers |
| `designated_for_assignment` | int | DFA'd |
| `is_on_dl` | int | On disabled list (short-term) |
| `is_on_dl60` | int | On 60-day DL |
| `dl_days_this_year` | int | Days spent on DL this season |
| `mlb_service_years` | int | MLB service — completed full years (= floor(days/172)) |
| `mlb_service_days` | int | MLB service — **cumulative total days** (full year = 172 days) |
| `mlb_service_days_this_year` | int | MLB service days accrued this season |
| `pro_service_years` | int | Professional service — completed full years |
| `pro_service_days` | int | Professional service — cumulative total days |
| `pro_service_days_this_year` | int | Pro service days this season (*not stored*) |
| `secondary_service_years` | int | Secondary (MiLB) service — completed full years |
| `secondary_service_days` | int | Secondary service — cumulative total days (*not stored*) |
| `secondary_service_days_this_year` | int | Secondary service days this season (*not stored*) |
| `days_on_waivers` | int | Days spent on waivers |
| `days_on_waivers_left` | int | Days remaining on waivers |
| `has_received_arbitration` | int | Has been offered arbitration |
| `was_traded` | int | Traded this season flag |
| `free_agent` | int | Free agent flag |
| `nation_id` | int | Nationality ID |
| `last_team_id` | int | Previous team (before trade/FA) |
| `years_protected_from_rule_5` | int | Years before must-protect / Rule 5 exposure. **0 = eligible this offseason** (confirmed vs vMLB data); 4/5 = young signees still shielded. Consumed by the offseason Rule 5 panel (`get_rule5`). |
| `draft_eligible` | int | Amateur-draft eligibility flag (confirmed — dormant outside the pre-draft window; NOT a Rule 5 signal) |
| `injury_is_injured` | int | **Currently injured** |
| `injury_dl_left` | int | Days left on DL |
| `injury_left` | int | Days until fully healthy |
| `college` | str | College name |
| `hsc_status` | int | OOTP HS/college status code |
| `nick_name` | str | Player nickname |
| `birth_city`, `birth_state`, `birth_nation`, `second_nation_id` | str/int | Player birth/nationality info |

Level values: 1=ML, 2=AAA, 3=AA, 4=A, 5=Short-A, 6=Rookie, 7=Indy, 8=International, 10=College, 11=High School

```python
roster = client.get_players()
angels_ml = [p for p in roster if p["Parent Team ID"] == 44 and p["Level"] == 1]

# Injured players
injured = [p for p in roster if p.get("injury_is_injured") == 1]

# DFA'd players
dfa = [p for p in roster if p.get("designated_for_assignment") == 1]
```

### `get_teams() -> list[dict]`
Team ID ↔ name mapping for all teams.

Key fields: `ID`, `Name`, `Nickname`, `Parent Team ID`

---

## Game Info

### `get_date() -> str`
Current game date as a string, e.g. `"2033-04-22"`.

### `get_exports() -> dict`
Export status for the last 10 game dates. Returns a dict with `current_date` and one
key per game date mapping to a list of team IDs with valid exports.

```python
exports = client.get_exports()
print(exports["current_date"])   # "2033-04-22"
print(exports["2033-04-22"])     # [44, 12, 7, ...]
```

### `get_game_history(year=None, start=None, end=None, lid=None) -> list[dict]`
All major league games since the league started. Includes score, starters, W/L/S pitchers, date, game type. Supports repeatable `year`/`lid` (chunked `<=25`) and ISO date filters `start`/`end` (`refresh.py` passes `start=<max_played_date>` for incremental in-season pulls).

Key fields: `game_id`, `league_id`, `home_team`, `away_team`, `attendance`, `date`, `time`,
`game_type`, `played`, `dh`, `innings`, `runs0`, `runs1`, `hits0`, `hits1`, `errors0`, `errors1`,
`winning_pitcher`, `losing_pitcher`, `save_pitcher`, `starter0`, `starter1`, `cup`.
*(Added Sept 2026 on API and stored in `games`: `winning_pitcher_name`, `losing_pitcher_name`, `save_pitcher_name`, `starter0_name`, `starter1_name`, `cg0`, `cg1`.)*

---

## Player Stats

All three stat methods share the same optional parameters:

| Param | Type | Description |
|---|---|---|
| `year` | int \| Sequence[int] | Season year(s). Defaults to current year (all years if `pid` also set). **Repeatable (auto-chunked `<=25`).** |
| `pid` | int | Single player ID. Omit for all players |
| `split` | int | 1=Overall, 2=vsL, 3=vsR, 19=Spring Training, 21=Playoffs. Omit for all splits |
| `lid` | int \| Sequence[int] | League ID filter(s). Defaults to primary top-level league. **Repeatable (auto-chunked `<=25`).** |
| `level` | int | Level code filter (`1`=MLB .. `11`=HS) |

**Important:** The `lid` parameter enables **minor league stats**. Pass the appropriate
league ID to get stats for that level:

| Level | League IDs (eMLB) |
|---|---|
| MLB | 150 |
| AAA | 151, 152 |
| AA | 153, 154, 155 |
| A | 156, 157, 158, 159, 160 |
| Rookie | 165 |

League IDs are league-specific. Use `/lgdata` to discover the full hierarchy for any league.
Multiple `lid` params can be combined: `?lid=151&lid=152` returns both AAA leagues.

### `get_player_batting_stats(...) -> list[dict]`
Player batting stat lines. Each row is one player+year+split combination.

Key fields: `player_id`, `year`, `team_id`, `league_id`, `level_id`, `split_id`,
`ab`, `h`, `d`, `t`, `hr`, `r`, `rbi`, `sb`, `cs`, `bb`, `k`, `pa`, `pitches_seen`,
`g`, `gs`, `ibb`, `gdp`, `sh`, `sf`, `hp`, `ci`, `wpa`, `stint`, `ubr`, `war`

```python
# MLB stats (scalar or repeatable year/lid sequence, chunked <= 25 per request)
stats = client.get_player_batting_stats(year=[2032, 2033], split=1)

# MiLB stats across multiple leagues in one request (supports level= filter too)
milb_stats = client.get_player_batting_stats(year=2033, split=1, lid=[151, 152])
```

### `get_player_pitching_stats(...) -> list[dict]`
Player pitching stat lines.

Key fields: `player_id`, `year`, `team_id`, `league_id`, `level_id`, `split_id`,
`outs`, `ab`, `tb`, `ha`, `k`, `bf`, `rs`, `bb`, `r`, `er`, `gb`, `fb`, `pi`,
`g`, `gs`, `w`, `l`, `s`, `sa`, `da`, `sh`, `sf`, `ta`, `hra`, `bk`, `ci`, `iw`, `wp`, `hp`,
`gf`, `dp`, `qs`, `svo`, `bs`, `ra`, `cg`, `sho`, `sb`, `cs`, `hld`, `ir`, `irs`,
`wpa`, `li`, `stint`, `sd`, `md`, `war`, `ra9war`

### `get_player_fielding_stats(...) -> list[dict]`
Player fielding stats by position. No splits — `split` param is ignored.
Supports repeatable `year` and `lid` (auto-chunked `<=25`), `pid`, and `level` parameters.

Key fields: `player_id`, `year`, `team_id`, `league_id`, `level_id`, `position`,
`tc`, `a`, `po`, `er`, `ip`, `g`, `gs`, `e`, `dp`, `tp`, `pb`, `sba`, `rto`, `ipf`, `plays`, `plays_bas`

**Note:** Minor league fielding returns data via `lid` parameter (confirmed working for AAA/AA).

---

## Team Stats

### `get_team_batting_stats(year: int = None, split: int = None) -> list[dict]`
Team batting stats for major league teams. Split values: 1=Overall, 2=vsL, 3=vsR.

### `get_team_pitching_stats(year: int = None, split: int = None) -> list[dict]`
Team pitching stats for major league teams.

```python
team_bat = client.get_team_batting_stats(year=2033, split=1)
angels_bat = next(r for r in team_bat if r.get("tid") == 44)
```

---

## Contracts

### `get_contracts() -> list[dict]`
All current active contracts across the league, including farm players.

**Currently stored fields:**
`player_id`, `team_id`, `contract_team_id`, `is_major`, `season_year`,
`salary0`–`salary14`, `years`, `current_year`, `no_trade`,
`last_year_team_option`, `last_year_player_option`

**Additional fields (stored since Session 70 — option/vesting + incentives):**

| Field | Description |
|---|---|
| `league_id` | Contract league context |
| `last_year_vesting_option` | Vesting option in final year |
| `next_last_year_team_option` | Team option in penultimate year |
| `next_last_year_player_option` | Player option in penultimate year |
| `next_last_year_vesting_option` | Vesting option in penultimate year |
| `contract_league_id` | League where contract was signed |
| `minimum_pa` | PA threshold for incentive |
| `minimum_pa_bonus` | Bonus if PA threshold met |
| `minimum_ip` | IP threshold for incentive |
| `minimum_ip_bonus` | Bonus if IP threshold met |
| `mvp_bonus` | MVP award bonus |
| `cyyoung_bonus` | Cy Young award bonus |
| `allstar_bonus` | All-Star selection bonus |
| `next_last_year_option_buyout` | Buyout for penultimate year option |
| `last_year_option_buyout` | Buyout for final year option |

### `get_contract_extensions() -> list[dict]`
Signed extensions that take effect in future seasons. Same schema as contracts. May be empty.

---

## Ratings

### `get_ratings(player_ids=None, poll_url=None, skip_initial_wait=False, date=None, osa=False) -> list[dict]`
Ratings for all active players (scouted if the league uses scouts, otherwise OSA).
Current `/ratings` is rate-limited to **once per 5 minutes per team**; historical
`/ratings?date=YYYY-MM-DD` renders are limited to **once per 15 minutes per team** and
include an additive `AsOf` column plus retired players active on that date. Short cooldowns
are slept through; longer ones raise `RateLimitedError` (carrying the seconds to wait).
A "ratings are being updated" reply is retried up to 3 attempts (20s apart), then raises
`RatingsUpdatingError`. Each attempt has its own 5xx budget, so the worst case is about
190s of waiting (3 x 50s + 40s), or about 580s if every 5xx carries `Retry-After` at the
60s cap. Pass `osa=True` to request OSA ratings (`&osa=1`).

- `player_ids` — optional filter to specific player IDs (full job still runs, filtered client-side)
- `poll_url` — pass a previously returned poll URL to skip job startup
- `skip_initial_wait` — skip the first poll delay when the export is already warm
- `date` — optional `YYYY-MM-DD` historical snapshot date (`&date=YYYY-MM-DD`, token-only, 1 render / 15 min / team, up to 5+ years back; includes retired players and additive `AsOf` column; also driven by `spp-backfill-ratings`, `#54`)
- `osa` — pass `osa=True` (`&osa=1`) to request OSA ratings instead of scouted ratings

The endpoint is async: the initial request returns a poll URL; the client polls until CSV is ready.
Export takes at least 30 seconds; client handles retries automatically (up to ~5 minutes).

**International complex players** have a negative `League` field (e.g. `-150`).

Key fields: `ID`, `Name`, `Team`, `Pos`, `Ovr`, `Pot`, plus per-attribute ratings.

Two known column formats:
- **113-column** — older OOTP versions
- **126-column** — adds BABIP, HRA, PBABIP splits + PotBABIP/PotHRA/PotPBABIP + Prone
- **127-column** — adds GBType, FBType, PotVel, ArmSlot; no Ovr / Pot / Prone (PPL-style)
- **118 / 128 / 131-column** (exports since 2026-12) — the 113 layout plus ArmSlot, FBType, G/F, GBType, PotVel; the
  127 layout plus G/F; the 127 layout plus G/F, Ovr, Pot, Prone. Known by column set (`_RATINGS_KNOWN_SETS`), since rows
  are read by name; any other header logs "Ratings CSV header changed"

Overall/Potential are stored as `(stars × 2)`, e.g. 3.5 stars = `7`.

The API has a known bug: mislabels Ctrl columns (Ctrl_R → Ctrl, first Ctrl_L → Ctrl_R).
Client's `_fix_ratings_header()` corrects this automatically and recognizes the additive
`AsOf` column on historical `/ratings?date=` exports without spurious warnings.

### `start_ratings_export(date: str = None, osa: bool = False) -> str`
Kick off the ratings export and return the poll URL without waiting. Validates `date`
as `YYYY-MM-DD` when provided. Used by `refresh.py` and `spp-backfill-ratings` (`#54`).

---

## League Structure

### `get_lgdata() -> dict`

Returns a single JSON structure with complete league hierarchy and current standings.
Used by refresh to discover the MiLB league IDs and to store real W-L-GB standings.

**Top-level keys:** `leagues`, `subleagues`, `divisions`, `teams`, `standings`

```python
from statsplusplus.client import statsplus
data = statsplus.get_lgdata()
```

| Key | Fields |
|---|---|
| `leagues[]` | `league_id`, `name`, `abbr`, `level`, `state`, `parent_league_id`, `primary_league` |
| `subleagues[]` | `league_id`, `sub_league_id`, `name`, `abbr`, `designated_hitter` |
| `divisions[]` | `division_id`, `league_id`, `sub_league_id`, `name` |
| `teams[]` | `team_id`, `name`, `nickname`, `abbr`, `league_id`, `sub_league_id`, `division_id`, `parent_team_id`, `level` |
| `standings[]` | `team_id`, `g`, `w`, `l`, `t`, `pos`, `pct`, `gb`, `streak`, `magic_number` |

**League state values:** 0=Preseason, 1=Spring Training, 2=Regular Season, 3=Playoffs, 4=Offseason

**Key uses (implemented):**
- Division detection and league hierarchy (authoritative source)
- Real W-L standings stored in the `standings` table (vs pythagorean-only)
- Minor league structure discovery — refresh reads `leagues[]` to find the MiLB
  league IDs under the primary league, then pulls MiLB stats per `lid`
- `primary_league` flag drives `league_meta.primary_league_id` (MLB-scoping)
- DH rule detection per subleague

---

## Trade Block

### `get_tradeblock() -> dict`

Returns `{"player_ids": [...]}` — all player IDs currently on the trade block.
Requires a valid API token. Refresh stores these in the
`trade_block` table each run.

```python
from statsplusplus.client import statsplus
data = statsplus.get_tradeblock()   # {"player_ids": [20394, 25681, ...]}
```

**Key uses (implemented):**
- `trade_targets.py` shows a 📋 annotation and `--on-block` filters to these players

---

## Ballparks

### `get_ballparks(lid: int = None) -> dict`

Returns OOTP park factors, capacity, stadium type, and surface for all ballparks.
Optional `lid` filters to one league. **Client method exists; not yet called by
refresh / not stored.** (Park-adjusted projections are a backlog item.)

```python
from statsplusplus.client import statsplus
data = statsplus.get_ballparks()
```

Response structure:
```json
{
  "league_id": 0,
  "ballparks": [
    {
      "team_id": 44,
      "league_id": 150,
      "park_id": 25,
      "name": "Anaheim",
      "nickname": "Angels",
      "display_name": "Anaheim Angels",
      "abbr": "ANA",
      "avg_r": 0.96,
      "avg_l": 0.97,
      "avg": 0.9635,
      "d": 0.96,
      "t": 0.71,
      "hr_r": 1.03,
      "hr_l": 1.12,
      "hr": 1.0615,
      "capacity": 46000,
      "stadium_type": "Outdoor",
      "surface": "Grass"
    }
  ]
}
```

**Key uses:**
- Park-adjusted projections and stat normalization
- Context for player evaluation (pitcher-friendly vs hitter-friendly)
- Display on team pages

---

## Draft

### `get_draft(lid: int = None, all_picks: bool = False) -> list[dict]`
Current draft status — players picked so far, or full draft order including unmade/traded slots when `all_picks=True` (`?all=1`).

Key fields: `ID`, `Round`, `Pick In Round`, `Supp`, `Overall`, `Player Name`, `Team`,
`Team ID`, `Position`, `Age`, `College`, `Auto Pick`, `Time (UTC)`

### `get_draft_pool(lid: int = None) -> list[dict]`
Remaining undrafted players in the active draft pool (`ID`/`Name`, plus signing `Demand` when authenticated with a team token on demand-enabled leagues). Drives `web/queries.py:get_draft_pool()` and `src/statsplusplus/draft/board.py:load_board()` automatically without manual CSV uploads (`#53`).

---

## Finances

### `get_finances(year: int = None, lid: int = None) -> list[dict]`
Authoritative OOTP team finances (`team_id`, `year`, `payroll`, `budget`, `cash`, revenues, expenses, `market`, `fan_loyalty`, `fan_interest`, `ticket_price`, `attendance`). Stored non-fatally into `team_finances` by `refresh.py` (`#52`).

---

## At-bats

### `iter_atbats()` and `get_atbats() -> list[dict]`
Current-season per-plate-appearance play-by-play from `/atbats/` (token only, about 1 request per 60 s per team). `iter_atbats()` yields the rows one at a time and is what `data/atbats_ingest.py` uses; `get_atbats()` returns the same rows as a list. `/atbats` shares the render pacing window with the other 1-per-minute endpoints (`_RENDER_PATHS`) and its payload is never memoized by the per-refresh render cache. `refresh.py:main` starts a detached background process (`python -m statsplusplus.data.atbats_ingest`) once the refresh is complete and its lock is released, and that process stores the rows into `plate_appearances` under its own lock (`#145`); the pull never delays a refresh. The refresh passes the time of its last paced request to the process so the first `/atbats` request waits out the 62 s window. `iter_atbats(strict=True)` raises for a body that is neither the "not imported" message nor CSV with an `id` column, so an error page or empty body is not mistaken for an empty answer. Both return no rows (`[]`) for the "At-bat data has not been imported" message, a header-only CSV, or an empty body. The response is `text/plain` CSV.

**Sample (one real response, one league with imported data, requested once with no parameters).** The figures below were observed in one full response and cannot be reproduced from the 21-row test fixture: 240,011 rows, 25.1 MB, one full season (spring training through the last regular-season day) for the whole league in a single response. `id` is unique per row. One league id appeared, so the sample covers only the main league. Expect a full-season pull of tens of MB per league, and no incremental filter is known, so fetch it at most once per refresh. The body is held as one string (about 25 MB here) and `iter_atbats()` parses it row by row; the ingest stored the whole sample with a process peak of about 150 MB, where `get_atbats()` would build all 240,011 dicts at once and is meant for small pulls and tests.

**Columns (32), in response order.** Types and units are read from the sample. Codes marked *inferred* are not documented by the API; they come from how the sample's counts, exit velocity, launch angle and RBI behave per code.

| Column | Meaning |
|---|---|
| `id` | PA id, unique per row. It is not chronological (not increasing with date or inning) and the sample's ids run to about 478,000 for 240,011 rows, so the id space is wider than the rows served. Ids are not stable across pulls: after an at-bat import the same plate appearances can come back under different ids, and an old id can name a different plate appearance. Do not use `id` to recognise a plate appearance between two pulls; each complete pull is authoritative for the seasons it contains (see `plate_appearances` in `docs/system_overview.md`); a response that lacks stored plate appearances is treated as partial and changes nothing unless the operator sets `STATSPP_ATBATS_REPLACE=1` for one run (never exported). Whether ids repeat after a rollover has not been observed (only one season was sampled); the stored key includes the season as a precaution. There is no stored sequence: order a player's rows by date, time, game id, inning, outs and id, which cannot order a batter who bats twice in one inning exactly (602 such batter-innings in the sample) |
| `player_id`, `pitcher_id` | Batter and pitcher player ids |
| `team_id` | Batter's team id. See "Minor-league PAs" below: 64 distinct values, 34 of them major-league clubs |
| `game_id`, `league_id` | Game id and league id |
| `date` | ISO date of the game |
| `time` | Game start time as `HHMM`. `get_atbats()` parses it as an int like every numeric CSV column, so a morning time loses its leading zero (`0905` reads as `905`); no sample value was below 1000 |
| `game_type` | Game type code (inferred from dates): `0` regular season (2,645 games, opening day to the last day), `2` spring training (480 games before opening day), `4` and `8` one-day games in mid-July (80 and 89 PAs, an all-star and a showcase game). The rolling-stat reader keeps `0` only. No postseason game type appears in the sample (it ends on the last regular-season day), so the postseason code is unobserved and postseason PAs are left out for now |
| `home_team` | Home team id |
| `inning`, `outs`, `spot` | Inning, outs before the PA, batting-order slot 1 to 9 |
| `balls`, `strikes` | Count when the PA ended (not a pitch sequence) |
| `result` | PA outcome code, below |
| `sac`, `pinch` | 0/1 flags: sacrifice, pinch hitter. In the sample `sac` is 1 on results `2` (605 walks), `4` (689) and `5` (1,631) only, never on a hit or strikeout. Its meaning on a walk is not confirmed (it may mark an intentional walk); the sacrifice-fly and sacrifice-hit reading on outs is inferred |
| `base1`, `base2`, `base3` | 0/1 runner on each base before the PA |
| `close` | 0/1 close-game flag |
| `run_diff` | Score difference (signed integer) |
| `rbi`, `r`, `sb`, `cs` | RBI on the PA, batter scored, steals, caught stealing |
| `hit_loc` | Integer 0 to 138 (101 distinct values); it is non-zero on strikeouts too, so it is not a batted-ball-only field. For a ball in play it is an index of the game's own list of location squares, in the game's own order (see "Hit location" below) |
| `hit_xy` | Single integer 0 to 255. It is not a field location (tested inside one park and across leagues: it does not place a ball on the field) and is not used. 255 on 32% of rows, including nearly every strikeout and 382 batted balls |
| `exit_velo` | Exit velocity (float; 0.0 when there is no batted ball). **The unit can differ by league.** Most leagues send mph (1st to 99th percentile 46 to 116, maximum 126.8). A league whose export is metric sends km/h: whole numbers, mean about 142, a floor at exactly 70 and a cap near 180 (43.5 and 112 mph once converted). Stored values are never changed; every reader converts to mph once at read time (`exit_velo_unit.py`, `plate_appearance_reader.league_ev_unit`). The unit is detected (the median of the first 2,000 stored batted balls, in season and `pa_id` order, above 120 means km/h; under 300 batted balls it is always mph) or set by hand with `exit_velo_unit` (`"mph"` or `"kmh"`, any other value means detect) in the league's `config/league_settings.json`, which wins over detection and takes effect without a restart. It is one unit for the whole league: a league that changed unit part-way through its stored history is read in its current unit throughout (a known limit). A change of unit (an edit, or a league crossing 300 balls) makes the first read of the Statcast card, the Advanced tab's batted-ball metrics or the player-page flags rebuild that season's aggregate from the stored rows (no pull needed); a season whose rebuild fails stays hidden. The floor and cap are read as they are; no correction is made for them |
| `launch_angle` | Launch angle in degrees, integer, -75 to 88; 0 when there is no batted ball (1,470 batted balls also read exactly 0) |
| `sprint_speed` | Batter's sprint speed in ft/s, integer 25 to 33; 0 when there is no batted ball |

**`result` codes (inferred):** `1` strikeout, `2` walk, `4` ground-ball out, `5` air out (fly or line), `6` single, `7` double, `8` triple, `9` home run, `10` hit by pitch, `11` rare (40 rows, probably interference). Evidence: `1` always has 2 strikes and no batted ball; `2` has 3 balls on 97% of rows; `4` averages launch angle -28 and `5` +44; `6` to `9` have rising exit velocity (89, 97, 98, 106 mph) and RBI (0.2, 0.4, 0.6, 1.6); `10` and `11` have no batted ball. Confirm against the game's own box score before relying on `10` and `11`.

**Statcast-style fields: present.** `exit_velo`, `launch_angle` and `sprint_speed` are filled on all 162,448 batted balls (every result code `4` to `9`, plus 6 of 20,845 walks), and zero otherwise. That is enough for an exit-velocity / launch-angle expected-wOBA model and for hard-hit, sweet-spot and barrel rates. A sample from an older OOTP version may lack them; check the columns before use.

**Minor-league PAs: the endpoint serves major-league games, plus one exhibition game.** In the sample, 34 team ids carry 239,922 of the 240,011 rows, spring training included. They are the 30 standard major-league clubs and 4 more level-1 clubs with no parent, each with a full season of about 7,000 PAs. The other 30 distinct `team_id` values (64 minus 34) appear only in one `game_type` 8 game with 89 PAs. Each of those team ids has a parent club, and 28 of its 30 batters were at levels 2 to 6 when the sample was taken (2 at level 1). There is no minor-league regular-season play-by-play, so prospect and Rule 5 views cannot use `/atbats`. The 36 `home_team` values are the 34 clubs plus the home side of that game and of one `game_type` 4 game (80 PAs, one day in mid-July, with major-league team ids). Game-type meanings are inferred from dates and team ids: `0` regular season, `2` spring training, `4` an all-star-style game, `8` a minor-league showcase game.

**Contact-quality check on this sample (one league, one full regular season, `#145` slice 4).** 137,644 regular-season batted balls (the 162,448 above include spring training and the two one-day games). Fitting `contact_quality` on the earlier 60% by date (83,069 balls) and predicting the later 40% (54,575): mean squared error 0.213 against 0.344 for the league mean, R-squared 0.380, bias +0.0003 (predicted minus actual wOBA value per ball). The league's wOBA on contact is .379; 352 bins are populated and 78 of them have fewer than 20 balls. Parameters were fixed before the run and not tuned. The gate is a guardrail: a constant baseline cannot detect a wrong result-code mapping that keeps the same ranking. Sprint speed was checked and left out: for ground balls on the later part (22,925), the residual of the model against sprint speed has a slope of 0.003 wOBA per ft/s and an R-squared of 0.0002. Reproduce with `python scripts/research/contact_quality_gate.py SAMPLE.csv --weights-json WEIGHTS.json` (a saved `/atbats` response and a JSON file holding the league's wOBA weights).

**Innings for a pitcher's FIP (`#145`, `data/pitcher_outs.py`).** The stored table keeps the `outs` before each plate appearance, not the outs made on it, and no base state or runs. A pitcher's outs are derived: within a half-inning (game, inning, batting team) the PAs are grouped by their outs before, and the gap to the next group is the outs made, given to the group's last out-type PA (result 1, 4 or 5), so double plays and runners caught stealing count and a batter who reaches on a fielder's choice does not. The last group of a half-inning is closed at 3 outs. Two attributions the data cannot settle: a dropped third strike (the batter reaches, the result is still a strikeout) leaves the group's one out on its last out-type play, and an out made on the bases after a pitching change goes to the group's last PA, whoever was pitching; the half-inning's total is right and the credited pitcher can be off by one out. In a game's last inning an early end (a walk-off) cannot be told from a half-inning that ended, so the last group there is closed at 3 only when its last PA is an out, and a runner's out for the last out of that inning can be missed. Checked against the stored pitching lines of one league: the batters faced matched exactly for all 522 pitchers with a line, and the derived outs were 0.55% low in total (139,214 against 139,991), 2.0 outs per pitcher on average and 15 at most, correlation 0.9999. Counting only the batter's own outs was 2.6% low and 7.1 outs per pitcher off, so it is not used. FIP's constant comes from the league's own stored pitching lines (`mlb_pitching_stats`, overall split): its earned run average minus its raw FIP over the STORED innings, so the league's FIP over stored innings equals its ERA; a pitcher's innings are derived and about 0.55% low, so a league-average pitcher's FIP is close to the league ERA and not exactly it. No external table. A league with no stored pitching lines, or fewer than 3,000 stored outs, does not get FIP, and a rolling window holding fewer than 12 outs has no FIP value.

**Hit location (`hit_loc`), and what it can and cannot show (`#145`, `hit_zones.py`).** For a ball in play `hit_loc` is an integer index over a list of location squares of the Project Scoresheet kind (the list is the game's own, in the game's own order: it is not fielder-number order and it does not match the published diagram's 68 named zones one for one). The code space is built from mirrored blocks, which is how it was decoded: a code and its mirror partner have near-identical class mix, launch angle and exit velocity (offset 16 in the infield, 13, 4 and 21 in the outfield), the blocks' left-to-right order follows each batter's pull tendency in two leagues and both batting sides, and the infield codes line up with fielders' team putouts. What the table in `hit_zones.py` draws: six lateral outfield blocks, each with four depth rings that are an order (shallow to deep) and not feet; two down-the-line squares; eight equal home-run wedges beyond the fence (codes 98 to 105, left to right); four infield fielder lanes (third base, shortstop, second base, first base); and two side cells for balls through the infield (a ground ball that got through is scored at the infield square it went through). Codes in no cell (weak contact near the plate and mound, pop-ups, wall balls, foul flies, and codes whose landing could not be told: 87, and 12 and 28, a mirror pair of mostly high-arc fly balls with no side lean and no fielder) are not drawn and are in no share. Hands: `ratings.bats` is stored as the letters R, L and S (switch) and `ratings.throws` as R and L in every league checked (three leagues). Limits: a zone is a square of the game's list, not a landing spot or a distance; the depth order inside a block comes from class mix, launch angle and modelled carry and was not checked against a chart; the order of the two centre blocks rests on a weaker signal than the others; a ball has no per-ball position to check. The decode was derived from the game's own spray charts and team fielding totals and replicated in a second league; it was not run on a league whose exit velocity is in km/h.

**Which "probably not" metrics the sample supports:**

| Metric | Supported | Why |
|---|---|---|
| Chase rate | No | No pitch location, swing or take per pitch; only the final count |
| Whiff rate | No | No per-pitch swing or miss result; `result` `1` is only the strikeout |
| Squared-up rate | No | Needs bat speed and pitch speed; neither column exists |
| Hard-hit, sweet-spot, barrel, batted-ball mix, spray, sprint speed | Yes | `exit_velo`, `launch_angle`, `hit_xy`, `sprint_speed` (spray: `hit_loc` only, see "Hit location"; `hit_xy` is not a location) |
| K%, BB%, wOBA and OPS from results | Yes | `result` codes above (traded players are one `player_id` across teams) |

---

## Notes

### What IS Available via API
- ✅ Minor league stats (batting, pitching, fielding) — via `lid` parameter
- ✅ Injury status — via expanded `/players` fields
- ✅ Service time (exact years + days) — via expanded `/players` fields
- ✅ DFA/waiver status — via expanded `/players` fields
- ✅ Trade block — via `/tradeblock` endpoint
- ✅ Real standings (W-L-GB) — via `/lgdata` endpoint
- ✅ Park factors — via `/ballparks` endpoint
- ✅ Full league hierarchy (minor league IDs) — via `/lgdata` endpoint
- ✅ Draft history — via `/players` draft fields; live pool + bonus demand via `/draftpool`; full upcoming order via `/draftv2/?all=1`
- ✅ Contract incentives/options — via expanded `/contract` fields
- ✅ OSA ratings (`&osa=1`) and **5+ year historical ratings snapshots** (`&date=YYYY-MM-DD`) — via `/ratings`
- ✅ Programmatic token rotation — via `POST /tokenrefresh/`
- ✅ Team finances (budget, payroll, cash, revenue, expenses, market, fan loyalty/interest, attendance) — via `/finances`
- ✅ Current-season full schedule (played + remaining, incl. MiLB via `all=1`) — via `/schedule`
- ✅ Per-PA play-by-play & Statcast metrics (`exit_velo`, `launch_angle`, `sprint_speed` on OOTP27+, `hit_xy`, splits, BvP; current season only) — via `/atbats`
- ✅ GM award & Hall of Fame voting ballots — via `/votes`

### What is NOT Available
- ❌ Transaction log / trade history
- ❌ Traditional multi-season box scores (current-season PA-level play-by-play is available via `/atbats`)
- ❌ Morale / chemistry data
- ❌ Scouting reports (text-based)
- ❌ Minor league game history (current-season MiLB schedule is available via `/schedule?all=1`)

### Implementation Status

| Endpoint | Client Method | Stored in DB | Used by Refresh |
|---|---|---|---|
| `/players` (core + extended fields) | `get_players()` | ✅ (most — see field table) | ✅ |
| `/teams` | `get_teams()` | ✅ | ✅ |
| `/date` | `get_date()` | ✅ | ✅ |
| `/tokencheck` | `tokencheck()` | — | Settings |
| `/tokenrefresh` | `refresh_token()` | ✅ (`state.json`) | ✅ (locked auto-rotation) |
| `/exports` | `get_exports()` | ❌ | ❌ |
| `/gamehistory` | `get_game_history()` | ✅ | ✅ |
| `/schedule` | — | ❌ | ❌ (`P3`) |
| `/playerbatstatsv2` (MLB & MiLB) | `get_player_batting_stats()` | ✅ | ✅ |
| `/playerpitchstatsv2` (MLB & MiLB) | `get_player_pitching_stats()` | ✅ | ✅ |
| `/playerfieldstatsv2` (MLB & MiLB) | `get_player_fielding_stats()` | ✅ | ✅ |
| `/teambatstats` | `get_team_batting_stats()` | ✅ | ✅ |
| `/teampitchstats` | `get_team_pitching_stats()` | ✅ | ✅ |
| `/contract` (core + incentives/options) | `get_contracts()` | ✅ | ✅ |
| `/contractextension` | `get_contract_extensions()` | ✅ | ✅ |
| `/finances` | `get_finances()` | ✅ (`team_finances`) | ✅ (non-fatal, `#52`) |
| `/atbats` | `iter_atbats()` / `get_atbats()` | ✅ (`plate_appearances`) | ✅ (background, non-fatal, `#145`) |
| `/votes` | — | ❌ | ❌ (`P3`) |
| `/ratings` (current scouted) | `get_ratings()` | ✅ | ✅ |
| `/ratings` (OSA `&osa=1` / past `&date=`) | `get_ratings(date=..., osa=...)` | ✅ (`ratings_history` via `spp-backfill-ratings`) | CLI (`#54`) |
| `/draftv2` (`?all=1`) | `get_draft(all_picks=...)` | — (draft-pool & `/api/draft-picks`) | ✅ (live draft flow, `#53`) |
| `/draftpool` | `get_draft_pool()` | — (live draft board + demands) | ✅ (live draft flow, `#53`) |
| `/tradeblock` | `get_tradeblock()` | ✅ (`trade_block`) | ✅ |
| `/lgdata` | `get_lgdata()` | ✅ (`standings`, `league_meta`, settings) | ✅ |
| `/ballparks` | `get_ballparks()` | ❌ | ❌ (`P3`) |

See `docs/statsplus_api_analysis.md` and `docs/task_list.md` for remaining `P3` API backlog items (`/schedule`, `/atbats`, `/votes`, additive columns).
