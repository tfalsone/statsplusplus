# Tools Reference

> **Status:** Living · **Owns:** CLI tools, importable query functions, data sources
> **Writing standard:** prose · **Last verified against code:** Session 180 (`get_player(pid, include_pctile_history=True)` + indexed `has_pctile_history` (`ab>0`/`ip>0`), `#142` slice 4b-3, review fix round 2); Session 179 (`routes/pages.py:load_offseason_panels` phase-only `/offseason` SSR gating and `GET /api/offseason/phase/<phase>` cached partial HTML route in `web/api_routes.py`, `#142` slice 4c-1); Session 177 (`GET /api/player-percentile-history/<pid>` `LeagueCache`-backed `?format=html` & `_player_advanced.html` partial, `#142` slice 4b-2, review fix round 1); Session 165 (`scripts/research/expected_band_coverage.py` prints the weak flag, the coverage gate with its players per window and the band's width against the league's spread as a diagnostic, #145); Session 164 (`scripts/ui_check.py`: the player page's Statcast line replaces the teaser in the sweep's description, `#145`); Session 163 (the trimmed batted-ball card: no contact ribbon (ground, line, fly, pop) and no barrels strip, so `data/batted_ball_profile.py` sends no `mix` or `summary` and no longer takes `league_dir`, and `data/plate_appearance_reader.LeagueContact` no longer carries `class_values`; the map's column holds the gauge, the class key, the result key, the legend and the numbers, `#145`); Session 161 (review round 2 of #197: `scripts/research/class_shares.py` reuses the reader's own batted-ball filter and season; `scripts/ui_check.py` visits `/player/100/statcast` and builds the fixture league's batted-ball aggregate, `#145` Statcast slice 2); Session 160 (review round 2: `scripts/research/class_shares.py` reuses the reader's own batted-ball filter and season; review round 1: `scripts/research/class_shares.py` reads the aggregate's own batted-ball filter and says so when a side has no hitter or pitcher over the minimum; `scripts/research/class_shares.py`, the league's share of batted balls in each of the six classes and the barrel-sanity flag, `#145` Statcast slice 1); Session 156 (latest-`eval_date` scoping via `evaluation_store.latest_{prospect,surplus}_date` across `web/queries.py` and `web/team_queries.py`, `#142` slice 2e); Session 153 (`evaluation_store.outcome_view_cols` / `get_outcome_view(cols=...)`, batched `get_draft_pool` views, request-memoized `get_payroll_summary` / `_league_pos_rankings`, per-pid `get_path` cache in `get_depth_chart`, and `get_affiliates` `level_num`, `#142` slice 2d); Session 149 (`scripts/ui_check.py`: the sweep fixture has plate appearances, `#145`); Session 144 (`web/queries.py` `get_scatter_data(yr=None, season=None)`, `#145`); Session 135 (`scripts/research/contact_quality_gate.py`, `#145` contact-quality follow-ups); Session 131 (`scripts/research/route_bench.py`, `#142` slice 2a, review fix round 1); Session 159 (`scripts/research/expected_band_coverage.py`: held-out coverage of the Recent form ratings band, `#145` slice 1); Session 156 (latest-`eval_date` scoping via `evaluation_store.latest_{prospect,surplus}_date` across `web/queries.py` and `web/team_queries.py`, `#142` slice 2e); Session 153 (`evaluation_store.outcome_view_cols` / `get_outcome_view(cols=...)`, batched `get_draft_pool` views, request-memoized `get_payroll_summary` / `_league_pos_rankings`, per-pid `get_path` cache in `get_depth_chart`, and `get_affiliates` `level_num`, `#142` slice 2d); Session 149 (`scripts/ui_check.py`: the sweep fixture has plate appearances, `#145`); Session 144 (`web/queries.py` `get_scatter_data(yr=None, season=None)`, `#145`); Session 135 (`scripts/research/contact_quality_gate.py`, `#145` contact-quality follow-ups); Session 131 (`scripts/research/route_bench.py`, `#142` slice 2a, review fix round 1)

Quick-reference catalog of all CLI tools, importable libraries, and data sources available
in the EMLB analytics platform. Intended for agent context — keeps tool discovery out of
the conversation window.

**Maintenance rule:** Update this file whenever a script, query function, or data source
is added, removed, or has its interface changed. This is enforced by the end-of-session
documentation checklist in `.kiro/steering/dev-agent.md`.

---

## CLI Tools

All scripts run from the project root: `cd ~/statsplusplus`

### `spp-backfill-ratings` (`src/statsplusplus/data/backfill_ratings.py`)

Politely backfills 5+ years of historical `ratings_history` snapshots via `/ratings?date=YYYY-MM-DD`
(15-minute pacing, resumable via `config/ratings_backfill_state.json`, idempotent across runs).

```bash
spp-backfill-ratings [--years 5] [--recent-years 2] [--dates 2031-07-01,2032-01-01] [--max-dates 4] [--osa] [--dry-run]
```

### `scripts/standings.py`

League-wide standings with pythagorean expected records.

```bash
python3 scripts/standings.py [--year 2033] [--actual]
python3 scripts/standings.py --team ANA              # Team-specific: actual record + playoff picture
```

Output: Ranked table of all teams — W, L, Pct, GB, RS, RA, Diff. User's team marked with `◄`.
`--actual` adds actual W-L from `games` table alongside pythagorean and shows the delta with
luck/regression interpretation (Pyth >> actual = bullpen drag; Pyth << actual = regression risk).

`--team <ABBR>` shows a single team's actual record, division leaders, wild card race with GB
from the last WC spot, and pythagorean comparison. Preferred over ad-hoc SQL for record lookups.

Importable: `actual_record(team_id, year)` returns `(w, l)` from the `games` table.
`all_actual_records(year)` returns `{team_id: (w, l)}` for all teams.
`league_standings_actual(year, league_name)` returns sorted standings for a league.
`playoff_picture(year, team_id)` returns formatted string with division leaders + WC race.

### `scripts/prospect_query.py`

League-wide prospect rankings and farm system comparisons. Columns FV, Upside (on FV's 5-point grade), Risk (the
upside label) and Bust for prospects graded from an outcome distribution.

```bash
# Top prospects league-wide (filterable)
python3 scripts/prospect_query.py top [--n 20] [--bucket SP] [--age-max 22] [--fv-min 50] [--level AA] [--sort {fv,surplus}]

# Farm system rankings (total surplus, FV tier counts)
python3 scripts/prospect_query.py systems [--n 10]

# Single team's prospect list
python3 scripts/prospect_query.py team "Anaheim" [--n 15] [--fv-min 40] [--sort {fv,surplus}]
```

Output: Ranked prospect tables with FV, surplus, level, position, age. Systems view
shows aggregate farm value with tier breakdowns.

### `scripts/contract_value.py`

Contract surplus breakdown for any evaluated player: a thin CLI over the stored evaluation (R8; it had its own surplus
engine before).

```bash
python3 scripts/contract_value.py <player_id or "player name"> [--retention 0.25]
```

Output: peak WAR (tools / stats), control type and years, contract flags (NTC, options), the stored per-year value path
(season, age, WAR, salary, value, surplus) and the stored total. `--retention` re-prices through
`evaluate(..., Overrides(salary_retention=...))`, the trade calculator's what-if path.

### `scripts/prospect_value.py`

Prospect value: a thin CLI over the stored evaluation (R8; it had its own surplus and option-value engine before).

```bash
python3 scripts/prospect_value.py --player <id>                          # stored FV, Upside, Bust %, Star %, surplus, path
python3 scripts/prospect_value.py --player <id> --fv 55 --level AA       # what-if through evaluate(..., Overrides)
```

The old manual mode without a player (`--fv --age --level --bucket` only) is gone; a what-if always starts from a player.

### `scripts/trade_calculator.py`

Trade surplus balance calculator. Accepts player names or IDs.

```bash
# Simple interface
python3 scripts/trade_calculator.py --offer "Jeff Hudson,Pat Showalter" --receive "Greg Brewer"
python3 scripts/trade_calculator.py --offer 62201,201 --receive 59877

# Full JSON (for salary retention or prospect overrides)
python3 scripts/trade_calculator.py --trade '{"my_team_send": [...], "my_team_receive": [...]}'
```

Output: Per-player surplus breakdown (pessimistic/base/optimistic), net surplus for each side,
verdict. The scenarios scale a positive surplus only (`surplus.scenario_surplus`); a player owed more than he is worth (negative surplus on guaranteed money) counts the same in all three, so moving a bad contract needs a sweetener. Each player's JSON carries `fv`, `fv_display`, `bust_pct` and `fv_if_works` (Upside: the P90 grade of the
outcome distribution, never below FV); the stored risk label is no longer sent (Phase 5). Team name derived from `config/state.json`. Legacy `angels_send`/`angels_receive` keys
still accepted.

Trade package surplus balance evaluator.

```bash
python3 scripts/trade_calculator.py --trade '{"side_a": [{"type":"mlb","id":232}], "side_b": [{"type":"prospect","id":12345}]}'
```

Output: Surplus balance between two trade packages with sensitivity ranges.

**Note on N-for-1 trades:** The calculator reports raw surplus balance but does not
account for the consolidation premium. When one side sends fewer, higher-value players,
the consolidated side should show a surplus advantage of ~15-25% (for 3-for-1) to be
truly balanced. A "even" result on the calculator in a 3-for-1 likely means the team
sending one player is being shortchanged.

### `scripts/team_needs.py`

Positional needs analysis — production vs league average, upgrade priorities.

```bash
python3 scripts/team_needs.py                  # My team
python3 scripts/team_needs.py --team MIN       # Any team
python3 scripts/team_needs.py --aaa-roster     # Needs report + full AAA roster
```

Output: Per-position OPS vs league average (flagged SEVERE/WEAK/OK/STRONG), rotation and
bullpen ERA vs league average, ranked upgrade priority list with platoon flags where applicable.
`--aaa-roster` appends full AAA roster sorted by Ovr — includes veterans below FV threshold
that `prospect_query.py` misses. Designed for trade analyst session initialization.

### `scripts/depth_chart_pa_accuracy.py`

Depth-chart accuracy harness. Replays the hitter playing-time allocator on past team-seasons and compares predicted PA with actual PA.

```bash
python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/<league>                 # run on a snapshot copy
python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/<league> --out base.json  # save a baseline
python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/<league> --baseline base.json
python3 scripts/depth_chart_pa_accuracy.py --league-dir /tmp/snap/<league> --allow-mixed-epochs   # also score rows from another model epoch
```

Output: per season, the share of hitters within 100 PA of actual and the share of starters whose slot is the position they started most (by games started: DH starts are batting starts minus fielding starts), with counts of dropped hitters (no ratings snapshot by 14 days after the first game), late-snapshot hitters (on their own later snapshot; dates printed), null-composite hitters, epoch-excluded hitters and traded hitters (left out of the PA share), and the model-epoch mix of the rows used. Ratings come from the earliest `ratings_history` snapshot of each season. Rows from another model epoch than the code's (`constants.MODEL_EPOCH`) are excluded unless `--allow-mixed-epochs` is given; when that leaves nothing to score the report says so and exits 1. The report prints both the code's epoch, which the exclusion uses, and the league's stored evaluation epoch. A league whose `ratings_history` rows were all written under an earlier epoch (NULL counts as 0) scores nothing by default, so a before/after on such a league needs `--allow-mixed-epochs`, which mixes old-epoch composites with today's calibration. Hitters left out of the ratings (dropped, null composite, other epoch) are left out of the PA share as well as the traded ones. Seasons whose earliest snapshot is mid-season (skipped unless `--include-leaky`) or with under 95% of the prior season's played games are not scored. `--baseline` must come from the same league, leaky mode, split mode, epoch setting and epoch set; a mismatch or an unreadable baseline exits 2. Each report names its mode (`mode: WAR-only (no split ratings available)` or splits) and states that a before/after delta here is a regression tripwire, not production-equivalent evidence: the page ranks on platoon splits and the stored value-path WAR. It ends with its limits: strength is chain WAR of the snapshot composite, from a calibration fit on data that includes the scored seasons; platoon splits are used only when `ratings_history` has split ratings; the roster is the hitters who batted for the team. Opens the database read-only; run it on a snapshot copy, never the live `data/` directory.

### `scripts/trade_assets.py`

Tradeable assets viewer — shows what a team can offer in a trade (MLB surplus players + farm prospects).

```bash
python3 scripts/trade_assets.py                    # My team's assets
python3 scripts/trade_assets.py --team MIN         # Another team's assets
python3 scripts/trade_assets.py --bucket SP        # Filter by position
python3 scripts/trade_assets.py --min-surplus 10   # Min surplus value ($M)
python3 scripts/trade_assets.py --prospects-only
python3 scripts/trade_assets.py --mlb-only
```

Output: MLB players ranked by surplus (with team-control status, salary, stats) and farm prospects
ranked by surplus (with FV, level, Ovr/Pot). Complements `trade_targets.py` for package construction.
Status is team control, from the stored evaluation (the `ctrl_type` / `years_control` that `contract_value.py`
prints): `PRE-ARB ny`, `ARB ny`, `CONTRACT ny` (a multi-year deal), and in a contract's final year `OPTION`, `ARB`
(fewer than six service years: another year of control) or `FA YEAR` (a true rental); `+EXT$xM` marks a signed
extension. A pre-arb player on a one-year minimum deal reads `PRE-ARB`, not a rental.

### `scripts/trade_targets.py`

Trade target finder — MLB players by position with contract status and seller classification.

```bash
python3 scripts/trade_targets.py --bucket COF           # All OF trade targets (rentals/options)
python3 scripts/trade_targets.py --bucket SP --min-ovr 58
python3 scripts/trade_targets.py --bucket 3B --sellers-only
python3 scripts/trade_targets.py --bucket COF --include-controlled  # Include multi-year players
python3 scripts/trade_targets.py --bucket SS --max-salary 10        # Max pro-rated salary ($M)
python3 scripts/trade_targets.py --bucket SP --exclude-injured      # Hide injured players
python3 scripts/trade_targets.py --bucket C --vs-hand R             # Sort by vs-RHP splits
```

Output: Ranked target list grouped by contract status (RENTAL / OPTION / CONTROLLED). Shows
OVR/Pot, team, pro-rated (share of the season still to play per team, `data.season_clock`; the stored surplus is already the remaining value and is not scaled again) and full salary, surplus value, production stats, CF grade for OF.
Seller teams (>8 GB from last playoff spot) flagged with `SELL`. Injured players annotated
with 🏥 and DL days remaining. DFA'd players excluded automatically.



### `scripts/free_agents.py`

Upcoming free agent class analysis.

```bash
# My team's expiring contracts
python3 scripts/free_agents.py --my-team

# League-wide by position
python3 scripts/free_agents.py [--bucket SP] [--min-war 2.0] [--years 1]
```

Output: Players approaching free agency with age, position, projected peak WAR (the stored evaluation's `peak_war`),
salary, surplus, and status. `--min-war` filters on that peak WAR (until Phase 5 it used surplus / $/WAR, which mixed
contract length and pay into a WAR filter). Status:
- **FA** — true walk-year, hits free agency after this season
- **ARB** — arb-eligible (service time < 6 years), another year of team control after this season
- **TO** — team option exists

FAs sorted before ARB players. Use status column to distinguish true rentals from arb-eligible
players who carry a future salary obligation.

### `scripts/farm_analysis.py`

Generates the Angels farm system scaffold for report writing.

```bash
python3 scripts/farm_analysis.py
```

Output: Writes `tmp/farm_scaffold_<date>.md` — ranked prospect cards with grade tables,
FV history, development signals, and rewrite flags. **Read the scaffold, don't read the
script source.**
FV movement compares only `history/prospects.json` entries of the stored evaluation's model epoch; each new entry is stamped `model_epoch`, and a history from another epoch shows "model change (epoch a -> b)".

### `scripts/roster_analysis.py`

Generates the Angels MLB roster scaffold for report writing.

```bash
python3 scripts/roster_analysis.py
```

Output: Writes `tmp/roster_scaffold_<date>.md` — player cards with stat lines, ratings,
contract info, surplus, and summary rewrite flags (including "model change (epoch a -> b)" for a
`roster_notes.json` note written under another model epoch).

### `scripts/draft_board.py`

Draft board analysis, simulation, and auto-draft list generation. CLI commands
auto-load per-round-group settings from `config/draft_settings.json` (see `statsplusplus.config.draft_settings`).
The core (pool loading, `draft_value`, ADP, org needs, pick lists, simulation) lives in `statsplusplus.draft.board`
(Phase R step R7); the script keeps argument parsing, printing and the live-API taken-picks fetch.

```bash
python3 scripts/draft_board.py board [--top 30]           # Full ranked board (FV sort)
python3 scripts/draft_board.py available [--top 30]       # Board minus taken players
python3 scripts/draft_board.py pick N [--no-balance]      # Two-list merge ranked list for N players
python3 scripts/draft_board.py upload [--top 500] [--no-balance]  # Generate auto-draft file (--top max 3000)
python3 scripts/draft_board.py compare "Name1" "Name2"    # Side-by-side comparison
python3 scripts/draft_board.py sim PICK [--rounds 7] [--seed S]  # Draft simulation
```

Draft value formula: `FV + Acc(VL:-4) + contact(-2 if cnt<50,pow≥80,eye<70) + arsenal(-2 to +1, SP) + personality(±0.9) + needs(Rd3+)`
(FV = the continuous FV with peak WAR as the tie-break). The ceiling bonus `(ceiling-55)×0.2` and the SP `pot_ctrl < 45` −3
were removed in finalization Phase 5: FV is ceiling-anchored and carries the outcome distribution, and the pitcher spine prices
control (`ctl<45` stays as a CLI flag only). The CLI shows Upside on FV's 5-point grade and the risk label in its own column (`Upside` / `Risk`, e.g. `60` / `Med`) where it showed
the stored risk label, and flags `BUST{n}%` for hitters and pitchers (Bust >= 60 % on FV 40+).
Development risk is inside every prospect's FV, so `draft_value` adds no risk-label penalty (Phase R step R7), and
scouting accuracy L carries no penalty anywhere (finalization §5h: no measured effect on development, §5b).
No reliever discount: on the absolute FV ladder a reliever's FV already carries the role (pitcher evaluation step 4 removed the −5 / −2 "tweener" block and the `rp_discount` slider; a saved settings file with the key still loads and the key is dropped).
ADP computed from POT rank. `pick` and `upload` commands use two-list merge: List A (our draft_value + position-scaled surplus weight `0.02+0.06/√pos`) vs List B (POT rank),
deferring sleepers beyond survival threshold (default: `30 + 6√pos`, configurable via `_threshold_sqrt` or `_threshold_fixed`).
Value gap override: if the best available player's draft_value exceeds the best survival-passing player by ≥3 points, take them regardless of ADP.
Balance adjustment (default on): tracks running pitcher/hitter ratio and applies a small bonus to the underrepresented type (target 45%, bonus 2.0). Disable with `--no-balance`.
Sim uses randomized other-team picks (window `8+pick×0.15`, exponent `max(1.0, 2.8 - pick×0.018)`).

Importable from `statsplusplus.draft.board` (every entry point takes the league directory; no active-league
fallback): `load_board(league_dir)`, `draft_value()`, `compute_adp(rows, num_teams)`, `compute_org_needs(conn, league_dir)`,
`build_pick_list()`, `build_urgency_list()`, `simulate_draft()`.

`compute_org_needs(conn, league_dir)` auto-detects league type: FA leagues use departure-based needs
(players leaving with thin farm depth); perpetual arb leagues use weakness-based needs
(starter composite below league median with no FV 50+ farm replacement).

### `statsplusplus.config.draft_settings`

Draft board settings persistence and validation. Manages per-league, per-round-group
slider configurations that control `draft_value()` and `build_pick_list()` behavior.

```python
from pathlib import Path
from statsplusplus.config.draft_settings import load_settings, save_settings, copy_settings, map_to_params, resolve_for_round

league_dir = Path("data/emlb")
settings = load_settings(league_dir)              # Load from config/draft_settings.json (or defaults)
save_settings(league_dir, settings)               # Validate and persist to disk
params = resolve_for_round(settings, round_num=3) # Resolve mapped internal parameters for round 3
raw_params = map_to_params({"upside": 0.75, "risk_tolerance": 0.5, ...})  # Manual slider→param mapping
copy_settings(Path("data/vmlb"), league_dir)      # Copy settings between leagues
```

**Settings structure:**
```json
{
  "version": 1,
  "round_groups": [
    {"start": 1, "end": 3, "settings": {"upside": 0.5, "risk_tolerance": 0.5, ...}},
    {"start": 4, "end": null, "settings": {"upside": 0.5, "risk_tolerance": 0.5, ...}}
  ],
  "active_preset": "balanced"
}
```

The last round group must have `"end": null` (catch-all). Validation enforces no overlaps,
proper ordering, and snaps slider values to the nearest discrete position.

**Slider parameters** (all 0.0–1.0, midpoint 0.5 = original hardcoded behavior; `upside` and `risk_tolerance` are kept in stored files and read by nothing):

| Slider | Setting key | Internal param | 0.0 | 0.5 (default) | 1.0 |
|--------|-------------|----------------|-----|----------------|-----|
| (Upside vs Safety, slider removed in Phase 5) | `upside` | (none) | saved setting kept; no effect (no ceiling bonus) | | |
| (Risk Tolerance, slider removed in R8) | `risk_tolerance` | `risk_scale` | saved setting kept; no effect (risk is inside FV) | | |
| Pitcher/Hitter Mix | `balance` | `balance_target` | 25% pitcher target | 45% (standard) | 65% pitcher target |
| Organizational Need | `need` | `need_scale` | No needs bonus | 1.5× | 3× needs bonus |
| Scouting Accuracy | `acc_penalty` | `acc_scale` | 2× Acc=VL penalty | 1× (standard) | 0× (ignore Acc=VL) |
| Survival Strategy | `survival` | `survival_base/scale` | Tight (grab early) | 30+6√pos | Wide (let them fall) |
| Personality Weight | `personality` | `personality_scale` | No personality | 1× (standard) | 2× personality |
| Arsenal Penalty | `arsenal` | `arsenal_scale` | No arsenal adj | 1× (standard) | 2× arsenal |
| Contact Floor | `contact_floor` | `contact_floor_scale` | No cnt penalty | 1× (standard) | 2× contact penalty |
| Balance Enforcement | `balance_strength` | `balance_bonus` | No balance | 2.0 (standard) | 4.0 (aggressive) |

**Presets:** `balanced` (all 0.5, need 0.25 early), `upside` (need 0, acc 0.25, contact floor 0.25),
`conservative` (acc 0.75, survival 0.25, personality 0.75, arsenal 0.75, contact floor 0.75),
`org_needs` (need 1.0, everything else 0.5).

**Web API endpoints:**
- `GET /api/draft-settings` — returns current settings JSON + preset definitions
- `POST /api/draft-settings` — saves settings (body: `{settings: <full settings object>}`)
- `POST /api/draft-settings/copy` — copies settings from another league (body: `{from_league: "<slug>"}`)

Importable: `load_settings(league_dir)`, `save_settings(league_dir, settings)`,
`copy_settings(from_dir, to_dir)`, `map_to_params(normalized)`, `resolve_for_round(settings, round_num)`,
`PRESETS`, `SETTING_KEYS`, `DEFAULT_SETTINGS`, `DEFAULT_PARAMS`.

### `statsplusplus.data.refresh`

Data pipeline — pulls all data from StatsPlus API into the DB. Runs calibration
and FV/surplus computation automatically after data pull.

```bash
python3 -m statsplusplus.data.refresh [year]                    # Full refresh, all teams
python3 -m statsplusplus.data.refresh state <game_date> [year]  # Manual state override
spp-refresh [year]                                              # (after pip install -e .)
```

Flags (any order, before the optional year): `--force` bypasses the `/date` gate
(re-pull even if the game date is unchanged); `--full` forces a full player pull
including retired players (the first refresh of a league is full automatically;
steady-state refreshes pull `?retired=0` for speed, and `--full` also implies
`--force`); `--no-fv` skips the FV/surplus computation. The gate compares against
`state.json` `refreshed_game_date`, which is set only when the whole pipeline finished
(pull, calibrate, engine, development rates, `fv_calc`; or the pull alone with
`--no-fv`), so a refresh whose model stages failed runs again without `--force`. Stage
order: pull, calibrate, evaluation engine, development rates
(`outcome_validation.write_development_rates`), `fv_calc`, the validation report.
The `/lgdata` affiliates are the level 2-6 leagues whose parent is the primary league
(found first, so the list order does not matter); a primary league with none logs a
warning.

**Do not run during article writing.** Only run when the game date has advanced.

### `scripts/build_release_zip.sh` and `scripts/ci_zip_boot_test.sh`

`build_release_zip.sh <output.zip>` builds the release zip (passing `_EXCLUDES` via a
quoted `-x "$pat"` argument array so bash never glob-expands exclude patterns, excluding both
`dir/*` and bare `dir/` entries for dev/cache dirs, trapping `EXIT`/`INT`/`TERM` for temp
cleanup, and generating `MANIFEST.txt` from the zip's own contents). `release.yml` and the CI
job `release zip boot test` both call it. `ci_zip_boot_test.sh` builds that zip, extracts it
into a temp dir, asserts both `unzip -Z1` and `MANIFEST.txt` contain zero excluded entries and
include all core shipped files, clears stale `/tmp/spp_install.log` before launching and on
cleanup, runs the extracted `start.sh` against a fixture league in a temp `STATSPP_DATA_DIR`,
requests the `tests/test_web_smoke.py` routes, prints launcher and `/tmp/spp_install.log`
tails on failure, and kills the process group on `EXIT`/`INT`/`TERM`. Needs `zip`, `unzip`,
`curl`, network and a free port 5001 (`BOOT_TEST_PORT` overrides it in the throwaway copy;
`PYTHON` picks the interpreter, which needs pytest).

### `scripts/ui_check.py`

Playwright UI sweep (testing pipeline Stage 3, CI job `UI sweep (Playwright)`). Builds the
fixture league in a temp `STATSPP_DATA_DIR`, boots Flask on port 5055 (`UI_CHECK_PORT`),
visits the smoke routes at 1280x800 and 390x844, and checks status, `console.error`,
`pageerror`, failed `/static/*` requests, horizontal overflow (desktop and narrow;
existing offenders are known issues, a new one fails) and axe-core critical/serious violations against `tests/ui_axe_baseline.json`. The fixture league also gets plate appearances and the wOBA calibration (`tests/_fixture_league.py` `seed_plate_appearances`), so the player page's Recent form panel is on `/player/100` (`#145`); its batted-ball aggregate is built too, so the Statcast tab (`/player/100/statcast`) and the player page's teaser are on the sweep (`#145`). Playwright is
not a project dependency: `pip install playwright && python -m playwright install chromium`.

```bash
PYTHONPATH=src python3 scripts/ui_check.py                    # sweep, fail on anything new
PYTHONPATH=src python3 scripts/ui_check.py --update-baseline  # re-record axe counts + known issues (refuses on http/exception/static)
python3 scripts/ui_check.py --skip                            # exit 0 (also UI_CHECK_SKIP=1)
```

Re-record the baseline from CI output, not locally: geometry rules such as `target-size` differ between a local machine and CI. `UI_CHECK_SETTLE_MS` (default 1500) is the wait after load before axe; `UI_CHECK_AXE_DETAIL=1` prints affected selectors. `UI_CHECK_AXE_JS=<path to axe.min.js>` skips the `npm pack axe-core@<pin>` fetch. Never run it
against a real league: it only uses the temp fixture.

### `scripts/research/class_shares.py`

The barrel-sanity gate for the Statcast page's six ball classes (`#145`). Read-only, on a copy of a league database that holds ingested `/atbats` rows (never the live one): prints a season's exit-velocity scale (it reads the same batted balls as the aggregate, and says so rather than failing when a season or a side has none), the share of batted balls in each class with its outcome mix and wOBA on contact (with `--weights-json`), the spread of the barrel share across hitters and pitchers with at least `--min-balls` balls, and flags a league whose barrel share is above `ball_classes.BARREL_SHARE_FLAG` (exit code 1: the owner calibrates the cutoff; nothing is tuned here).

```bash
python3 scripts/research/class_shares.py --db COPY/league.db --weights-json COPY/config/tool_weights.json --season 2034
```

### `scripts/research/benchmark.py`

Evaluation engine performance benchmark. Measures composite vs WAR correlation by
position bucket, prospect inflation by level/age, ceiling collapse for high-upside
young prospects, and cross-league weight stability.

```bash
python3 scripts/research/benchmark.py              # Active league
python3 scripts/research/benchmark.py --all        # All leagues side-by-side
python3 scripts/research/benchmark.py --json       # Machine-readable output
STATSPP_LEAGUE=emlb python3 scripts/research/benchmark.py  # Specific league
```

### `scripts/research/contact_quality_gate.py`

Reproduces the contact-quality validation gate (`#145` slice 4) on a saved `/atbats` response: fits
`statsplusplus.contact_quality` on the earlier part of the regular season by date, tests it on the later part, and prints
the gate, the league's wOBA on contact, the bin counts and the sprint-speed check. The sprint-speed check uses batted
balls only, the same rows as the gate. Reads two files and sends no request;
nothing is stored.

```bash
python3 scripts/research/contact_quality_gate.py SAMPLE.csv --weights-json WEIGHTS.json
```

### `scripts/research/expected_band_coverage.py`

Held-out coverage of the Recent form ratings band (`#145`), with the production module `data/expected_form.py`, on a COPY
of a league directory (`league.db` and `config/`, read-only; never live data). For each stat that has a band it prints the
league's out-of-fold R-squared, whether the band is weak (R-squared under 0.40, still shown) and the coverage gate's verdict, how long the fit took, and the share of rolling values
(windows of 50, 100 and 200 plate appearances or batters faced) that land inside the band, over players whose own season was
not in the fold that made their line, with the players behind each window, both as the module judges it (whole games) and on the chart's exact windows. The aim is about two in three. It also prints the band against the league's own spread of rolling values, as a diagnostic (no rule hides a band by it). Writes nothing.

```bash
python3 scripts/research/expected_band_coverage.py PATH/TO/LEAGUE_COPY
```

### `scripts/research/eval_baseline.py`

Before/after evaluation snapshots for model changes. `snapshot` freezes each
league's `league.db` + config (sqlite backup) into `data/baselines/<tag>/frozen/`,
runs the current code's pipeline (calibrate → evaluation engine → fv_calc) on a
working copy, and exports `<lg>_players.csv` (every player-evaluation row, including
`fv_if_works` / `bust_pct` / `star_pct`, plus Career Outcome odds) and `<lg>_metrics.json` (FV tier counts, surplus by level and
tier, FV-above-ceiling count, outcome odds by tier, mean Star % / Bust % by tier when
the distribution columns exist, population-flow check,
established-player totals, top lists, my-org list). `--data-from <tag>` reruns on an
earlier snapshot's frozen data, so a diff isolates code changes. `compare` prints
metric deltas, FanGraphs per-tier reference values, largest FV movers and the
my-org table. Live league data is never written: the run is pinned to the copy and
aborts if any write resolves outside it. The run also saves `<lg>_development_rates.json`
in the tag directory and, if the frozen data has none, freezes it into the frozen
`config/` so later runs read the same rates (R-E1).

```bash
python3 scripts/research/eval_baseline.py snapshot --tag before
python3 scripts/research/eval_baseline.py snapshot --tag after --data-from before
python3 scripts/research/eval_baseline.py compare before after [--leagues emlb]
```

### `scripts/research/scorecard_build.py` and `scorecard_score.py`

The old-engine vs new-engine scorecard (finalization Phase 4 checkpoint and Phase 5 release gate). `scorecard_build.py`
runs ONE engine's calibrate → evaluation engine → fv_calc on copies of the as-of frozen leagues
(`data/baselines/asof/frozen`), from that engine's own code root (`git archive` of `main` for the old engine, of the branch
for the new one; `PYTHONPATH=<root>/src`, and it refuses to run if `statsplusplus` resolves outside the root). For vMLB and
PPL it swaps the development prior for its leave-one-out prior, so the as-of run is out of sample; it records the first
three projected years' WAR per player of the old engine (which stores no value path). `scorecard_score.py` is read-only: it
scores both runs against the following season (`data/baselines/baseline-s112/frozen`) and writes
`data/baselines/scorecard/report.md` (`--new <dir>` picks the new engine's run): established players (next-season WAR R², bias, by stat-confidence band), prospects
(Spearman of FV, surplus and the floor-only composite with share of gap closed and MLB arrival), calibration of the new
engine's development distribution, hitter : pitcher consistency, the pitcher role / age split, the top-end cohort and
relievers. Reports only; nothing is tuned toward it. **Caveat (STATUS 3ll / 3mm, printed in every report as `ASOF_CAVEAT`):**
the as-of copies were rebuilt from `ratings_history`, which held no fielding then, so the as-of prospect evaluations used
fielding ratings and listed positions from 1.5-2.6 seasons later; the hitter prospect results (sections 2, C, A) carry this
bias, and a clean rebuild needs a real earlier fielding snapshot (stored from 2035-07-20 vMLB / 1956-05-21 PPL on). Calibration cells are coverage RANGES (realized shares tie at "no change"); the level
is met when it lies inside the range. `scorecard_insample.py` re-scores vMLB's calibration with the outcome rebuilt as the rates measure it, one
difference at a time, plus the per-age quantiles of the scored observations themselves (calibrated by construction) as the metric's own check.

### `scripts/research/gate4_*.py` (Phase 4 gate, finalization STATUS 4a)

Report-only gate on a committed build, run from a clean `git archive` root (`PYTHONPATH=<root>/src`). `gate4_build.py` is
`scorecard_build.py` with leave-one-out swaps for the development package's priors (`HITTER_ROW_PRIOR` ages / marginals / joint, and
`data.gap_cells.prior_source` pinned so the gap cells come from the other primary league); `gate4_post.py` runs the refresh's next step
on those copies (`outcome_validation.run`, which stores the rates, rows and gap cells, then fv_calc) under the same priors.
`gate4_coverage.py --engine final|before` collects held-out one-year PIT intervals of growth and potential (the final code's first-year
path draws by age and gap tercile, or the old `dev_coverage.py` run unmodified from the old root) and `--report F B` writes the table by
age and gap band with the 6-14 % tail rule. `gate4_spot.py` writes the spot-check tables (TB top 10, named list, raw archetype, item-1
movers) from golden copies; `gate4_snapshot.py` copies a golden copy into `<root>/data` and `gate4_display.py` renders the archive's
pages through Flask's test client on that snapshot only (player page, prospect lists, farm page, draft-detail) and scans for "If it
works" and stored-risk readers.

    PYTHONPATH=<root>/src python3 scripts/research/gate4_build.py --asof data/baselines/asof/frozen --data <out>/data --root <root>
    PYTHONPATH=<root>/src python3 scripts/research/gate4_post.py --data <out>/data
    PYTHONPATH=<root>/src python3 scripts/research/gate4_coverage.py --engine final --out F.json
    python3 scripts/research/gate4_coverage.py --report F.json B.json --out gate4_v1.md
    python3 scripts/research/gate4_spot.py --final golden-final --before golden-ww-head --pre1 golden-ww-pre --out F
    PYTHONPATH=<root>/src python3 scripts/research/gate4_display.py --root data/baselines/gate4/root --out F

### `scripts/research/gate4b_score.py` and `gate4b_pitchers.py` (finalization STATUS 4b)

`gate4b_score.py` is `scorecard_score.py` with season-level scoring of the established players (every realized WAR x L(ref) /
L(scored season), STATUS 3uu, via `aging_gate2.league_levels` / `season_factor`) and the paired bootstrap 90 % CI of R²(new) - R²(old)
per league and role; every other section is unchanged. `gate4b_pitchers.py` is the pitcher development review on the same as-of runs:
the deficit by role and age, each engine step's rank correlation with the outcomes (ranking key, peak_war, the spine at current and at
potential from the stored outcome points, the development expectation, the old composite / ceiling), the gap dependence of the joint
rows against each league's own observations (`GAP_CELL_PRIOR`), per-tool and per-level cells, eMLB's revision upper tail against the
prior, a held-out pinball test of a per-league gap term, and the hitter : pitcher surplus decomposition at equal FV from the stored value
paths. Both read only; run from a clean archive root with `PYTHONPATH=<root>/src`.

    PYTHONPATH=<root>/src python3 scripts/research/gate4b_score.py --new gate4basof --out F
    PYTHONPATH=<root>/src python3 scripts/research/gate4b_pitchers.py --new gate4basof --out F [--sections A B a b c d S]

### `scripts/research/phase5_modifiers.py` (finalization STATUS 5b)

The four development modifiers deferred from Phase 4, report only: the hitter MiLB performance modifier (D8, level-relative OPS
residual on the bat unit, faded by stat confidence), scouting accuracy as a measured modifier (against the flat Acc=L FV penalty),
hitter selection growth for a qualifying (>= 150 PA) MiLB line, and the R-I2 diagnostics (work ethic, intelligence, prior playing time,
pitcher injury proneness, age-for-level). Observations come from `development_rates.collect`; each covariate is tested by the held-out
pinball loss over P10 / P50 / P90 (fit vMLB score PPL and the reverse) against age band x gap band cells, with a player bootstrap 90 %
CI of its effect per league. eMLB reported, never read. Reads the frozen golden copy only; run from a clean archive root.

    PYTHONPATH=<root>/src python3 scripts/research/phase5_modifiers.py --golden golden-final --out F

### `scripts/research/saturation_population_report.py` and `saturation_gate_report.py`

`saturation_population_report.py` (read-only) replicates the population each saturation anchor was fitted on and varies one difference at a
time (seasons, PA / IP threshold, stints, ratings requirement) against the documented one. `saturation_gate_report.py --before <tag> --after <tag>`
compares two evaluated copies (`pitcher_step4_prepare.py prepare --tag <tag>`): anchors, how many stored evaluations changed by column and group,
the high-ceiling cohort, the ten biggest FV movers and named cases, hitter : pitcher surplus at equal FV, and FV 50+ / 60+ counts.

`saturation_decompose.py --before <tag> --after <tag> --out <tag> --restore bot mid top` copies an evaluated copy, puts the named anchors back to their
before value and re-runs fv_calc, so a change of the anchor population can be split by anchor. `fv_floor_report.py` (report only) applies a floor to every
prospect's stored outcome points and reports tier counts, moves by tier and Bust % band, the high-ceiling cohort and the named cases.

### `scripts/research/star_shortfall.py`, `potential_change.py`

Report-only item 8 tools. `star_shortfall.py --asof-data DIR --now-tag T --out F [--json F2]` takes the first-time stars of the later history who were in the prospect sub-pool at an as-of snapshot (as-of copies built with the current code), classifies them by the chain WAR of their potential ratings (A >= 4.2, B below), decomposes A's gap to the stored path by stage, and reports B's potential change per tool. `potential_change.py measure --tag T --out F --json F2` measures the one-year potential change per tool from the league's annual ratings-history cycles (splits by age, group, potential band, Acc; cross-tool correlation; D1 shrinkage weights); `reconstruct --tag T --transitions F2 --gate-json G --out F3` applies the measured process year by year to the prospect sub-pool (both / mean only / spread only) and reports Star %, FV and peak shifts and the gate.

### `scripts/research/gate_fix_check.py`

Report-only. `gate_fix_check.py --tag T --old-dir DIR [--names ...] --out F` compares Star % of established MLB players with peak_war >= 4.2 under the current `star_check_gate.py` reconstruction and an older copy of it (no residual). `star_check_gate.py` now centres every established-player branch on `peak_war` and prints (and with `--json` writes) the definition (ii) split by sub-pool: prospects and young MLB (with and without the residual) against T(K) and against their share-adjusted targets.

### `scripts/research/anchor_sample_fix.py`, `residual_spread.py`, `mlb_star_top20.py`

Report-only anchor study tools. `anchor_sample_fix.py --tag T --out F` rebuilds the runs -> WAR anchor sample with three switchable corrections added cumulatively (S1 WAR per 600 PA, S2 stints summed, S3 evaluation bucket) and reports spread-matched, OLS and reverse-regression runs per win, replacement runs and the sample's saturation anchors. `residual_spread.py --tag T --dumps DIR --out F [--json F2]` measures the residual of realized WAR around the chain (hitters, per 600 PA) and the spine (starters), per season and per player, removes season noise and writes the talent residual SD per league for `star_check_gate.py --residual-json` (new option: an independent normal residual at peak for young MLB players). `mlb_star_top20.py --tag T --residual-json F --out F2` lists Star % of the top 20 MLB hitters and starters without and with that residual. `pos_prototype_report.py --per600` scores against realized WAR per 600 PA and reports the realized-on-chain slope.

### `scripts/research/anchor_study.py`, `pos_named_players.py`

Report-only. `anchor_study.py --tag T --dumps DIR --out F` rebuilds the runs -> WAR anchor's own sample (as calibrate builds it) and compares the spread-matched runs per win with the OLS slope of season WAR on the run totals (se, r), and repeats it on the chain's tool-only totals per season and averaged per player. `pos_named_players.py --dumps DIR --before A --after B [--league L --org N --pid ...] --out F` prints named before / after rows (composite, ceiling, FV, fv_continuous, peak_war, surplus, prospect rank) for one organization's top 10 hitting prospects and named players, the top 15 catchers per league, the top 1B / COF / DH-listed risers, and catchers' league-wide FV counts. `positional_table.py --seasons 2` re-measures the table on the last two seasons (the held-out check); `pos_prototype_report.py --arms A B ...` compares any list of arms against the first.

### `scripts/research/knee_fit.py`, `pos_prototype_dump.py`, `pos_prototype_report.py`, `pos_curve_table.py`

Report-only positional prototype tools. `knee_fit.py --tag T --out F [--json F2]` fits the plateau-aware fielding curve's shared knee on the calibration samples (SSE over a pre-set grid, per league and pooled) and the in-band slopes with their pooled priors. `pos_prototype_dump.py --tag T --league L --out F.json` is run from an arm's code tree and dumps each hitter's captured facet runs, chain WAR, stored grades and the realized hitter-seasons. `pos_prototype_report.py --dumps DIR [--gate DIR] --out F` compares the dumps of golden-i5 and arms T / F / TF (population error, band and per-position calibration, anchor, top-20 lists, distributions, DH-listed players, fielding-run movers, star gate). `pos_curve_table.py --dumps DIR --out F` tabulates the fielding curves before and after.

### `scripts/research/fielding_diag.py`

Report-only fielding diagnostics. `errors --tag T --out F` adds season errors as a separate regressor to the `positional_table.py` regression (runs per error, bootstrap se). `plateau --tag T --out F` bins the calibration sample's observed fielding runs by the curve's grade relative to its centre and compares the slope inside and beyond 7.5 grade points with the stored slope. `onchain --tag T --league L --out F` regresses realized fielding runs per 162 games on the chain's fielding runs per position (captured from the engine run of the tree it is started from) and reports the share of each bucket's population at a clamp bound.

### `scripts/research/positional_table.py`

Report-only. `positional_table.py --tag T --out F [--json F2]` measures OOTP's positional adjustment from realized WAR: realized season WAR on observed bat (wRAA), baserunning (UBR) and fielding runs plus position terms scaled by PA / 600, per league and pooled over vMLB + PPL, centred so the eight fielded positions sum to 0 (the `POSITIONAL_WAR_ADJUSTMENTS` convention), with bootstrap standard errors over players and three fielding definitions (ZR + framing + arm, chain-consistent, ZR only).

### `scripts/research/catcher_report.py`, `catcher_steps.py`, `star_check_gate.py`

Report-only. `catcher_report.py --league L --step N --out F` (steps in `catcher_steps.py`): 1 workload (PA, games, started, catcher band gap per season / 600 PA / 162 games), 2 OOTP's implied positional runs (realized runs on observed bat, UBR and fielding plus season-position dummies), 3 catcher defense composition (realized catcher fielding runs on the catcher ratings and on the chain, and the split of the C value), 4 one scale factor on fielding + positional scored leave-one-season-out. `star_check_gate.py --tag T --out F` is the item 7 star check under three star definitions (single season, 3-season mean, 2 of 3), with and without a left-censoring filter, young MLB starters scored with the pitcher outcome distribution, and a horizon-matched expected value.

### `scripts/research/positional_reconcile.py`, `sp_innings_quality.py`, `star_check_pool.py`

Report-only follow-ups to the star diagnostic. `positional_reconcile.py --tag T --leagues L --out F` runs the component regression of realized runs three ways (plain, position fixed effects, fielding + positional combined), the fielding-positional correlation, the matched-composite residual per position, the position-credit audit and C / SS band calibration. `sp_innings_quality.py --tag T --out F` fits starting-pitcher innings on per-9 quality and a candidate (spread scale and innings slope fitted together) and scores it on the leave-one-season-out next-season hold-out of `pitcher_step7_holdout.py` (MAE, star gap, band calibration). `star_check_pool.py --tag T --out F` is the item 7 star check against a check pool of prospects plus young MLB players, with the target `T(K)` from the share of first-time stars in the pool k seasons before breakout, next to the old check's ratio.

### `scripts/research/star_chain_diagnostic.py`, `star_path_diagnostic.py`, `star_lead_check.py`, `regulars_chain_stages.py`

Report-only star diagnostics (Phase 4). `star_chain_diagnostic.py --tag T --chain-tag T2` runs current ratings of true-talent stars through the anchor chain and stored tool_war / peak_war, with held-out and slope-by-band tables. `star_path_diagnostic.py --asof-run R` reports the as-of ratings path and FV / Star % of today's stars. `star_lead_check.py` measures pool eligibility k seasons before a first star year. `regulars_chain_stages.py` prints the stage-by-stage WAR table by PA tier.

### `scripts/research/item5_report.py`, `star_check.py` and `scorecard_shift_gate.py`

`item5_report.py --before A --after B` compares two evaluated copies around the mlb_* view fix: players the old scope hid (assigned to an affiliate, with MLB stat rows), the prospect pool (size, leavers, FV >= 50 / 55 / 60, top 25), and the affected veterans' stat confidence, control years and surplus. `star_check.py --tag T [--tag T2 ...]` is the star calibration check (Phase 4 item 7): stock, stay, inflow and through-pool share of true-talent stars from the first tag's history, against the expected stars (sum of Star %) of each tag's prospect pool over a stated horizon. `scorecard_shift_gate.py --runs R0 R1 ...` scores as-of scorecard runs on the value path's year-one WAR in both sections, raw and after removing the scored season's league-wide level shift by role (reference = the first run), with a pass / fail per hitter row. `anchor_reproduction.py`, `positional_check.py` and the harness (`eval_baseline._run_pipeline`, `scorecard_build`) now call `init_schema` before calibrate, as refresh does.

### `scripts/research/playing_time_report.py` and `page_golden_fields.py`

`playing_time_report.py --data <tag>` measures plate appearances and innings over all rostered player-seasons (tier by the prior season, age band, zero seasons bridged, against the pricing basis) and the projected-vs-record WAR gap of the arbitration sample. `page_golden_fields.py A.json B.json dirA dirB` lists which fields differ between two `page_golden.py run --bodies-dir` dumps (JSON by field path with list members matched by id, HTML as masked line text), to show that a change moved surplus and nothing else.

`scorecard_usage_gate.py --before A --after B` scores two runs of the new engine on the scorecard's established hitters / pitchers and on every MLB-level player with a projection (zero seasons included), bias and R² per league and role. `usage_aging_check.py --data <tag>` compares playing time, rate and WAR per season by age with the fitted aging curve (does the curve already carry the usage decline). `anchor_reproduction.py --tag <tag>` (or `--root <as-of data dir>`) runs the engine on a scratch copy with `compute_composite_hitter` wrapped and prints every hitter stage (facet runs, run total, `runs_to_war`, `saturate_war`, composite, the composite round trip, `tool_war`, `peak_war`) for the anchor population beside realized WAR, plus the pitcher spine against realized WAR. `positional_check.py --tag <tag>` gives realized WAR minus the anchor chain by position for the last three complete seasons, raw and relative to the league's overall mean, with the seasonal noise and the same-sign-in-all-leagues test. `pitcher_gap_report.py --tag <tag>` sets the pitcher spine against realized WAR by season (saturation undone, innings, weighted and flat rates). `correction_picture.py --before A --after B` compares two evaluated copies hitter by hitter (FV tiers, the 65+ ceiling cohort, established-hitter WAR bands, movers). `hitter_tier_diagnostic.py --run <tag>` splits the established-hitter gap by prior-PA tier and age into a rate part and a usage part (existing and zero-season populations) and checks the runs-to-WAR anchor season against the scored season. `hitter_overprojection_report.py --run <tag>` splits the established-hitter over-projection into tools, record, blend and path multiplier by stat-confidence band and age.

### `scripts/research/arb_consumer_report.py`

`python3 scripts/research/arb_consumer_report.py --tags A B C --out F` compares the arbitration board (every club) and the team page payroll across frozen baseline copies, through the real query functions with the database patched to each copy.

### `scripts/research/hitter_arb_fit.py`, `arb_award_check.py` and `arb_gate_report.py`

`hitter_arb_fit.py` fits hitter arbitration salaries per standard league and pooled, tests position terms by the sign / |t| rule and prints the
pooled prior and Duan factors. `arb_award_check.py` compares model and awarded salary by league, WAR band and arbitration year (pitchers: the fit and
the old curve; hitters: the fit at record and projected WAR and the old curve). `arb_gate_report.py --before <tag> --after <tag>` compares two evaluated
copies: surplus by FV tier and by WAR band, hitter : pitcher ratio at equal FV, pitcher share of prospect surplus beside the MLB WAR share, V-5 and the named cases.

### `scripts/research/top_end_check.py`

Top-end value check (finalization Phase 4 step 2; report only, read-only). On evaluated copies of the frozen leagues
(`pitcher_step4_prepare.py prepare --tag <tag>`; default tag `golden-topend`) it reports: surplus by FV tier and Star % band as a ratio to
FV 50 beside the FanGraphs hitter table; the cohort's FV with the mean, with busts floored at 0 WAR and the If-it-works grade; the top saturation
bend (`sat_top` against the league's real top seasons, cohort FV without the bend); the prospect time discount and the salary share from the stored
value paths; the $ per WAR the league's own contracts pay by WAR band; and the draft-boundary potential cut applied to 17-19-year-old hitters.
Writes `data/baselines/<tag>/top_end_report.md`. Nothing is tuned toward it.

### `scripts/research/star_trace.py`

Star trace-back (finalization STATUS 3jj; report only, frozen copies). `--gold <golden tag>` supplies stats, players and ratings (stats are identical
across golden copies); `--head-asof` / `--rows-asof` name the as-of builds under `scorecard/<tag>/root/data/<lg>` whose stored evaluations are read
through `evaluation_store`. Sections: `cards` (stars = definition (ii) at the latest complete season, age <= 27, and young regulars with mean WAR 2.0-4.2;
one line per player in `data/baselines/startrace/<lg>_paths.md`: acquisition, first age and seasons per level, best level-qualified line per level
against the level-league-year average, MLB debut, first qualified season, personality, ratings snapshots, stored model view; `counts.md`), `signals`
(entry cohort, P(star) and P(star or regular) by signal band with Wilson intervals and lift against the cohort base rate, hold-out in both directions
between leagues by log loss, add-over-baseline test; `signals.md`, `holding.json`) and `model` (stored FV, fv_continuous, Star %, If it works and rank
of the stars at the as-of snapshot beside same-tier non-stars, and the nearest star analogues of a named prospect; `model_view.md`). Nothing is tuned.

### `scripts/research/star_slots.py`

Draft slot as a calibration yardstick for the top end (finalization STATUS 3jj round 2; report only, frozen copies; imports `star_trace.py`).
Sections: `realized` (slot bands 1-5, 6-15, 16-30, 31-60, 61-150, 151-300, 301+; stars and star-or-regular by 27 per band with players observed
through 27 / 25 / 23, the rate among those observed through 27 and a survival estimate with bootstrap CIs; `slots_realized.md`), `model` (the stored
evaluation of recent picks that have an entry ratings snapshot, on `--head` (closure-Beta) and `--rows` (row engine) copies: mean P(talent-peak WAR
>= 4.2 / 2.0) from each outcome distribution, FV, If it works, Star %, the ratio realized / model with a CI, expected stars per draft class, the
pre-declared reading and the place of a named prospect; `slots_model.md`) and `inside` (stars against non-stars inside slots 1-30; `slots_inside.md`).
The row engine needs the wip code: run with `STAR_SRC=<wip src>`. Nothing is tuned. Since STATUS 3kk, both scripts count a draftee
only when the drafting team belongs to a primary-league organization (`star_trace.primary_orgs`): co-resident leagues (Cuba, Mexico,
South Africa in eMLB; NPB in PPL) run their own drafts with their own pick 1.

### `scripts/research/potential_study.py`

Where top-end potentials go (finalization STATUS 3kk Steps 2-5; report only, frozen copies; ratings through
`development_rates._History` with the D3 exclusions; the game's own overall / potential columns are not used). Sections, one file each
under `--out-dir`: `drift` (established MLB players 26-31 with >= 400 PA / 100 IP in both seasons: change in current and potential per
tool and in the type's unit over adjacent snapshot pairs and one-year cycles, by age 24-33 to separate aging from a scale drift; the
league-wide mean potential by age 18-24 per snapshot; the hitter revision rows re-measured with the MLB-regular frame subtracted and
Griffin's projected potential at 27 under each), `profile` (players by age 18-30 with potential / current >= 55 / 60 / 65 / 70 in
mean-tool points per snapshot, the age-23-25 high potentials split into already high, raised and later entrants, and the composite
scale at the latest snapshot), `raises` (P(potential raised >= 3) and the mean change by one-year growth band x starting gap; PPL
cross-year), `boundary` (draftees of the last two drafts: per-step potential change against age-matched undrafted prospects, the
largest excess step, the post-step yearly revision against the chained rate, by slot band).

    python3 scripts/research/potential_study.py --gold golden-pos-H2 --out-dir F [--sections drift profile raises boundary]

### `scripts/research/defense_development.py`

Defensive development (finalization STATUS 3ll Steps 1-2; report only, frozen copies; stored evaluations through `evaluation_store`).
Sections: `provenance` (whether the as-of and baseline-s112 frozen copies hold two fielding observations: per league the as-of copy's
ratings date against its last game, the players with all ten fielding tools identical at both dates, the hitting tools identical,
listed positions changed, and fielding columns in `ratings_history`; `provenance.md`) and `facets` (on `--gold`: run totals split into
bat, baserunning, fielding and positional runs for today's tool composite >= 60 hitters aged 25-30 and the cohorts 18-21 at full
realization, with the recompute checked against the stored scores; the cross-sectional fielding rise 17-18 -> 25-27 by bucket; that
rise applied as an UPPER BOUND to the young ceilings, with the counts reaching 60 / 65 at full realization and projected at 27 on the
stored closure-Beta distributions; the named prospects' rebuilt fv_continuous and Star % before and after; `facets.md`).

    python3 scripts/research/defense_development.py --gold golden-pos-H2 --out-dir D [--sections provenance facets]

### `scripts/research/persistence_study.py`

Year-to-year persistence of development and the unblended-ceiling potential bands (finalization STATUS 3ll Step 3; report only, frozen
copies; ratings through `development_rates._History` with the D3 exclusions). Sections: `persist` (Spearman rank correlation of a
player's growth share and of his revision share in one window with the next, adjacent windows sharing a snapshot and separated windows
not, by age band and unblended potential band; PPL windows >= 180 days, vMLB half-year chains >= 150 days; `persist.md`), `spread`
(paths from the clean one-year rows with the growth rank carried at the measured rho against independent years, marginals unchanged:
F and the composite at 27 for a 65+ prospect; `spread.md`) and `bands` (the §3ii Step 2 growth / revision shares by potential band on
the stored age-blended `ceiling_score` and on the unblended ceiling recomputed at the cycle start; `bands.md`). Research scripts band
by the unblended ceiling (the engines' `true_ceiling`), not by `ceiling_score`.

    python3 scripts/research/persistence_study.py --gold golden-pos-H2 --out-dir D [--sections persist spread bands]

### `scripts/research/archetype_signals.py`

Advancement and elite-tool signals for development (finalization STATUS 3rr Step 1; report only, one golden copy per league, `mode=ro`;
ratings through `development_rates._History` with the D3 exclusions). One-year windows of prospects 17-22 with a positive gap: growth and
revision shares by age band x advancement band (percentile of the tool score among same-age players; < 50, 50-75, 75-90, 90+) and by
ceiling band x elite tool (max single-tool potential >= 70), with 90% CIs by player; and a vMLB <-> PPL hold-out (pinball loss at P10 / P50 /
P90, both directions) of age-only, gap-tercile, advancement, elite-tool and combined cell models. eMLB has no clean one-year window and is
empty. The prototype for the conditioning (archetype grid, `archetype_grid.py`) lives on `wip/archetype-rows`.

    python3 scripts/research/archetype_signals.py --gold golden-hp5 --out F

### `scripts/research/defense_longitudinal.py`

Defensive development measured on the same players (finalization STATUS 3mm Step 2; report only). Pairs the frozen baseline-s112
latest ratings with read-only snapshot copies of the live leagues at a later date (frozen copies under `data/baselines/`, tags set in the script), whose
ratings carry fielding. Writes `switch.md` (the D3 switch rule on the later copy's history and the median rule on the pair for every
fielding and hitting tool, all players and 28-33) and `long.md` (annualised change per fielding tool and starting-age band for
all hitters with and without released players, the same-position group and one position, the dependence on the starting rating,
development against the cross-sectional rise per position, and the pre-declared gate for the defense prototype).

    python3 scripts/research/defense_longitudinal.py --out-dir D

### `scripts/research/aging_study.py`

Ratings aging against WAR aging (finalization STATUS 3mm Step 4; report only, golden copy). Within-player realized MLB WAR rate by
age 24-33 over the player's own 25-26 rate (hitters per 600 PA, pitchers per role innings) three ways (survivors only, drop-outs at
replacement, delta method), the model's aging tables rebased to 25-26 (`AGING_HITTER` / `AGING_PITCHER`, the hitter facet curves
and the established hitters' blend), the bat-rating decline through the chain, and the estimated change of established players'
stored value paths if aging followed the measured curve (not built). Writes `aging.md`.

    python3 scripts/research/aging_study.py --gold golden-pos-H2 --out-dir D

### `scripts/research/aging_curves.py`

Per-facet aging curves measured from ratings, within player (finalization STATUS 3nn Step 1; report and prototype input).
Established MLB players 24-34 (stalled when they have no rating row at the window end); bat (tool -> wOBA fit) and baserunning
(speed curve) runs per 600 PA and the pitcher tools over the clean one-year cycles, fielding runs over the §3mm frozen / live
snapshot pair; pooled vMLB + PPL with the D1 blend per league, eMLB pooled, leave-one-out for the as-of copies; peak age per
facet; multipliers per facet, the whole-hitter curve (1 + cumulative facet run change / (reference WAR x runs per win)) and
the pitcher role curves through the spine. Writes `aging_curves.md`, `curves/<league>.json` and `curves_loo/<league>.json`
(the `config/aging_curves.json` the `wip/aging-curves` prototype reads).

    python3 scripts/research/aging_curves.py --gold golden-pos-H2 --out-dir D

### `scripts/research/aging_gate.py`

The aging prototype's report and pre-declared rule (STATUS 3nn Step 2; report only). Golden arms (FV changes, surplus totals
for MLB and prospects, the 20 largest movers, the named list, mean team WAR from the stored path, arbitration-eligible path
salaries) and as-of arms (held-out next-season WAR R² and bias by role and age band through `scorecard_score`'s established
rows; the §3a as-of caveat applies).

    python3 scripts/research/aging_gate.py --golden golden-agH golden-agC golden-agA --asof agH agC agA --out F

Since STATUS 3oo the rule skips cells with fewer than 15 players (reported, not read) and the arbitration section covers every
pre-arbitration and arbitration path (count of paths whose projected salaries differ, top 20 by the largest projected award).

### `scripts/research/overprojection.py`

Established-player over-projection (finalization STATUS 3oo Step 1; report only, as-of copies with the §3a caveat). Next-season
WAR against the HEAD path, tool_war, stat_war, the blend and arm C, by role and age band; the miss split into usage (realized
PA / IP share against the usage factor) and rate, and within rate the realized ratings change to the scored season's midseason
snapshot and HEAD's built-in aging change; held-out tests vMLB <-> PPL for the ratings lag, a stat weight per band and usage by
age.

    python3 scripts/research/overprojection.py --head agH --armc agC --curves-loo data/baselines/aging3nn/curves_loo --out F

`--ppl-year 1954` (or 1955) scores PPL on that season from the 1953-04 as-of copy (STATUS 3pp; players with a stored path year
in that season only).

### `scripts/research/aging_gate2.py`

Item 1 + additive aging, held out over several horizons (finalization STATUS 3pp; report only). As-of arms scored on vMLB 2034,
PPL 1953 / 1954 / 1955 and eMLB 2034 (reference) from the captured per-year WAR (`year1_war.json`, the control period extended to
three years), bias and R² by role and age band (n < 15 reported, not read); the STATUS 3pp rule (a)-(e) per arm against the first;
V-5 (hitter : pitcher prospect surplus at equal FV) and the golden effects through `aging_gate.golden`.

    python3 scripts/research/aging_gate2.py --asof agH agR agRA --golden golden-agH golden-agR golden-agRA --out F

`--rule qq` applies the STATUS 3qq rule instead: hitter cells only for (a)-(c) and (e), PPL 1953 readable under (b) and (e),
and (f) pitchers byte-identical between the arms' golden copies (`golden_pitchers_identical`, with the held-out pitcher maximum
difference reported).

`--rule uu` (STATUS 3uu) applies the same conditions to season-level scoring: every realized WAR (every arm, league, season,
role) is multiplied by L(ref) / L(scored season), where L is the league's WAR per 600 PA (hitters, all MLB batting lines) or per
9 IP (pitchers, blended WAR) in the later frozen copy and ref is the as-of state year - 1. The stored predictions are reused.
Each failing cell is listed with its n and the 90% CI of its R² difference against H (`r2_diff_ci`, paired bootstrap over
players). `league_levels(lg)` and `season_factor(...)` expose the levels and factors.

### `scripts/research/pitcher_aging_spine.py`

Pitcher spine aging re-measured within player (finalization STATUS 3uu Step 3; report only). Over a golden copy's clean one-year
ratings cycles (`aging_curves.Lg`), for established pitchers aged 24-34 by role (SP when GS / G >= .5 the season before):
the yearly change of stuff / movement / control / stamina, of the spine's WAR per 9 IP (`pitcher_runs.war9`, shown per role
season) and of the spine season WAR (`pitcher_runs.peak_war`); stalled players change 0. Beside them: the applied additive
curve (golden and leave-one-out curve files) through the spine, the survivors' realized WAR change, the gap (realized -
spine), and the spine residual before and after. 90% bootstrap CIs.

    python3 scripts/research/pitcher_aging_spine.py --gold golden-agH --curves data/baselines/aging3nn/curves --out F

### `scripts/research/stat_weight_within.py`

The PPL regulars' mechanism check and the stat weight measured within each league (finalization STATUS 3tt; report only).
Step 1: scored regulars' (prior-season PA >= 450) per-600 residual and season bias by the as-of ratings' Acc and by tercile of
the prior-season OPS+ and of stat - tool WAR, with 90% bootstrap CIs. Step 2: the cap of `player_value.stat_war_weight` (ramp
kept) fitted per scored season (vMLB 2034; PPL 1953 / 1954 / 1955 from the 1953-04 as-of copy; eMLB reference), held out across
PPL seasons (every ordered pair) and by 5-fold cross-validation over vMLB players, D1-shrunk (w = S / (S + 2)) toward the
pooled fit; the adoption rule is in the module header.

    python3 scripts/research/stat_weight_within.py --arm agR --out F [--json F2]

### `scripts/research/prior_pa_diag.py`

Diagnosis of the PPL 1953 hitter miss (finalization STATUS 3qq; report only). Per arm, the over-projection decomposition (STATUS 3oo)
for PPL 1953 and vMLB 2034 hitters by age band and by prior-season PA tier (< 300, 300-449, 450+): realized vs chain WAR per 600 PA
and realized share vs usage u. Then three candidates, each estimated per league with bootstrap CIs and held out both ways
(fit on one league, score on the other): (a) stat weight per band, (b) prior PA or a 2-season PA mean as a predictor of the per-600
residual, (c) usage factors by PA tier. A candidate passes only if held-out loss improves both ways and the two leagues' estimates
agree within their CIs.

    python3 scripts/research/prior_pa_diag.py --arms agH agR --out F

### `statsplusplus.data.development_rates` and `scripts/research/development_rates_report.py`

Measurement of prospect development from `ratings_history` (Phases 1-2 of
`.kiro/specs/evaluation-model-finalization`). Nothing in the FV / surplus path reads the rates yet (Phase 3).
`measure_league(conn, scale=, woba_fit=, game_date=, n_boot=, regime=)` returns a `DevelopmentRates`
(hitters: batting-tool wOBA from the league `tool_woba_fit`; pitchers: mean of stuff,
movement, control). `measure_type(conn, kind, scale=, woba_fit=, spec=, cycles=, n_boot=)`
measures one type. Cycles default to `quiet_cycles(conn, dates)`: snapshots between a
complete season's last regular-season game and the next season's first game (where the
spring rating update lands), one season apart (within 60 days of one year), so each cycle
holds one spring update and one summer. A league with no observed quiet period falls back to
`annual_cycles(dates)` (first snapshot on or after the same date a year later) and the result
carries `cycle_rule` and a note. Per age 17-26 it
reports trimmed mean growth and potential revision as a share of the gap per year,
quantiles, the growth/revision pairing, released-player counts and bootstrap ranges, plus
effective closure by 27 (with cuts and growth-only; also per cycle), the scouting-noise
estimate and the year-to-year reversal table. Engine switches (a snapshot pair whose
league-wide median change in any rating group, current or potential, reaches
`SWITCH_MIN_RAW_POINTS` raw rating points on the league's own scale; hitting tools as one
group, pitcher stuff / movement / control separately; seen in either player type, applied to
both via `league_switch_pairs`, pairs of at most `SWITCH_MAX_DAYS` days only) are recorded
under `switches`. Cycles that cannot be measured are excluded, not repaired, and listed under
`excluded_cycles` with the reason: a cycle that contains a switch (a rescale that differs by age
and level, mixed with development) or a snapshot gap over `UNOBSERVABLE_GAP_DAYS` (a switch could
hide in it). A league left with no cycle gets `status = "no_usable_cycle"`, a `status_reason` and
no rates: it runs on the common prior (R-E3). No MLB-regular frame is applied by default; the
median change of peak-age (27-28) regulars is stored per cycle as a diagnostic. Released players
stay in as stalled. `MeasureSpec.legacy()` (no exclusions) is the Session 117 research method.
`collect(...)` returns the usable cycles and their observations before they become rates (the validation
reuses it); `measure_type` builds on it.

**Seasons, prior, blend (Phase 2).** `TypeRates.seasons` holds the rates of each distinct *season* of the usable
cycles (`cycle_season`: the year with the most regular-season games inside the cycle), so overlapping cycles
of one season count once (vMLB: two cycles, one season; PPL: 1954 and 1955). `DEVELOPMENT_PRIOR`
(`evaluation/constants.py`, generated by `development_rates_report.py prior --write`) pools the vMLB and PPL
seasons with equal weight per season: per-age mean growth and potential revision, the seven quantiles, and the
between-season sd per age band (17-19, 20-22, 23-26) with its degrees of freedom. A league's own seasons blend
with it at `w = S / (S + DEVELOPMENT_BLEND_S0)` (`S0 = 2`, `S` = seasons); an age with fewer than
`DEVELOPMENT_MIN_PLAYERS` own distinct players keeps the prior. `evaluation.service.development_rates(ctx, kind)`
returns the resulting `LeagueRates` (`blended` or `prior_only`, per-age `BlendedAge`, the prior's spread, season-break
flags and notes) from `ctx.development_rates` and the current prior, so a new prior applies without a new
measurement. A newest season whose band-mean growth is more than `DEVELOPMENT_BREAK_SDS` between-season sds
from the earlier seasons (or from the prior, for a one-season league) is flagged; the flag changes nothing. The
spread comes from the seasons, never from the player bootstrap (overlapping cycles make that too narrow); a band
without two seasons of any league has `dof = 0` and no estimate.

**One development source (Phase 3).** `evaluation/development.py`: `closure_by_age`, `closure_at`, `closure_between(ages, from, to)` (share of the gap at `from` closed before `to`), `development_end_age` (first age from which growth stays below `DEVELOPMENT_END_GROWTH`, hitters 25) and `development_ages(raw, kind)` / `development_closure(raw, kind)`; `evaluation.service.development_ages(ctx, kind)`. Readers: the hitter outcome distribution and the pitcher legacy FV (closure), the risk label (closure × `RISK_CLOSURE_SCALE`), `player_value.compute_player_value(development_rates=)` (growth of young established players until the end of development), and `projections.project_ratings(..., development=)` (depth chart).

**Hitter tool split (§6z7; no rates-version bump).** `data/hitter_tool_development.measure_hitter_tools(conn, scale=, cycles=, seasons=, rates_raw=)` builds one player-year per hitter and season (prospects aged 17-27, tools with a gap of 3 or more, the cycle with most tools) and passes it to `evaluation.hitter_tool_split.measure`; `measure_league` stores the result as `hitters.hitter_tools` (`{}` without a sample), and `outcome_validation._ensure_hitter_tools` (run by calibrate) adds it to a current file that has none, leaving the rest of the file and the `pitcher_rows` / `gap_revision` fingerprints unchanged. Readers: `hitter_tool_split.split_of(raw)` (stored split or the common prior), `outcome_detail.hitter_tool_detail`. Display only.

**Update cadence and regime.** `outcome_validation.write_development_rates` rewrites
`config/development_rates.json` once per completed season, not on every refresh: `is_current(conn, stored, regime)`
holds while the file has the current rates version and prior version, was measured under the same regime, and
accounts for every whole cycle the history holds (`candidate_cycles` vs `recorded_cycles`). The file also stores
`regime` (`{settings, since}`), `blend` (each type's `LeagueRates` as of that update) and `warnings`. The
experimental, hidden Settings section ("Experimental: league development settings", `experimental_development`
in `league_settings.json`: `batter_development_speed`, `pitcher_development_speed`, `aging_speed`,
`talent_change_randomness`) is never a rate multiplier: a change from one filled-in set to a different one restarts
the learned history at the game date (`resolve_regime`; cycles starting earlier are excluded with the reason),
first entry or clearing is an annotation only, and `settings_warnings` says that the prior's source leagues'
settings are unknown (or flags a divergence when the prior records them). A league with no usable cycle (eMLB
today) runs on the prior with a note.

Pure pieces: `evaluation/development.py` (`rates_by_age`, `effective_closure`, `estimate_noise`, `shrink_spread`,
`bootstrap_ranges`, `reversal_table`, `season_age_rates`, `pool_seasons`, `between_season_spread`, `blend_league`,
`season_break_flags`, `league_rates`, `resolve_regime`, `settings_warnings`, `quantile_coverage`); types in
`models/development.py`.

**Pitcher rates by tool (rates version 6; marginals added in 7).** `data.development_rates.measure_pitcher_tools` measures each pitcher rating
(stuff, movement, HRA, control; HRA is `status = "absent"` in a league without the rating) on its own gap over the cycles the
unit measurement kept, with the same exclusions, released-as-stalled rule, noise correction and trim, and keeps whole
player-years as joint rows `(g_S, r_S, g_M, r_M, g_C, r_C)` (annual shares of each tool's own gap; only player-years whose
three tools all had a gap of at least 3 points) per age band (17-19, 20-22, 23-24, 25-26) and movement definition (`hra`,
`movement`). The kept rows are `PITCHER_JOINT_N` (128) real player-years chosen by `evaluation.development_tools.select_rows`:
equal-weight strata of the summed growth, then swaps that hold the sample's means, spreads and all pairwise correlations to
the full set's (the correlations of rank sampling alone drift by up to .2). Stored under `pitchers.tools` and
`pitchers.joint` of `development_rates.json`. The prior is `PITCHER_TOOL_PRIOR` in `evaluation/development_prior_tools.py`
(generated by `pitcher_tool_rates_report.py prior --write`: both movement definitions, leave-one-out for vMLB and PPL).
`evaluation.service.pitcher_tool_rates(ctx)` returns the league's blended per-tool rates and joint samples for its own
movement tool (`pitcher_run_space.movement_tool`).
```bash
python3 scripts/research/pitcher_tool_rates_report.py prior [--write]   # the pooled prior by tool and the joint samples (--write regenerates development_prior_tools.py)
python3 scripts/research/pitcher_tool_rates_report.py validate   # V-D1: coverage of the predicted per-age quantiles, per tool (V1 time, V2 league holdout)
python3 scripts/research/pitcher_tool_rates_report.py corr       # V-D2: measured correlation of stuff / movement / control growth per league and band, and the kept sample's match
python3 scripts/research/pitcher_tool_rates_report.py league --baseline <snapshot>   # the rates each league runs on through the service reader
```

**Pitcher outcome distribution (step 3; pitcher FV and odds read it since step 4).** Rates version 7 stores, per season, tool, coordinate and age
band, an empirical marginal under `pitchers.tools.<tool>.marginals` (`data.development_rates.season_marginals`: 128 evenly
spaced gap-weighted values of the per-tool rates' population; the prior carries the same under `marginals`). Rates version 8
adds an entry per age (`age` set) where the age has at least 40 kept players; the prior keys those by the age (`"17"` …
`"26"`). The reader mixes the league's and the prior's marginals by `w` (`mix_marginals`) and gives each coordinate of the
band's joint rows those values in the rows' rank order (`assign_by_rank`); values are re-paired (`restore_dependence`) only
where a Pearson correlation then misses the real rows' by more than `REPAIR_MISS` (.05). It does this per band
(`PitcherToolRates.joint`) and per age on the age's marginals, the band's where an age has none (`joint_age`,
`age_source`). `evaluation/pitcher_dist.rows_for_age` returns the age's rows. `evaluation/development_paths.py` (generic in the rating vector) builds 512 deterministic paths
per start age (every row drawn equally often each year, years paired by a seeded shuffle) and folds them into per-path
progress `F` (bounded to [0, 1]; `path_floor=False` bounds it above only). The machinery is shared by both player types
(finalization STATUS 3yy): `development_tools.rating_rates(node, prior, slots, joint_key, kind, ...)` /
`rating_ages(...)` read any type's stored node (`pitcher_tool_rates` / `pitcher_tool_ages` are the pitcher calls),
`development_rates.joint_rows(*ratings)` and `tool_rates_from_obs(..., tools_list=, joint_defs=)` measure any rating set, and
`pitcher_dist.rows_by_age_of(rates)` / `tables_from_rows(rows_by_age, path_floor=)` build the tables from any type's rows. `pitcher_dist.pitcher_outcome` takes a pitcher's current and potential stuff / movement /
control and fixed PBABIP through the spine to an `EmpiricalOutcomeDist` (`models/outcome.py`, the `OutcomeDist` members).
Service: `pitcher_run_space`, `pitcher_path_tables`, `pitcher_outcome` (shrunk bottom anchor by default, `bottom="league"`).

**Row cache (step 5).** `evaluation/development_tools.py`: `rows_fingerprint(pitchers_node, prior, movement_tool, params)` (sha1 over
the inputs of the mapped rows), `rows_cache(rates, fingerprint)` (the rows as JSON-ready lists) and `rates_from_cache(cache)` (the reverse).
`evaluation.service.pitcher_rows_fingerprint(ctx)` / `pitcher_rows_cache(ctx)` give the league's; `outcome_validation`
writes the cache to `development_rates.json` under `pitcher_rows`, and `pitcher_path_tables` reads it when the fingerprint
matches (else rebuilds the rows). Established pitchers (step 7): `pitcher_runs.war_path(space, cur=, pot=, pbabip=, sp=,
stamina=, age=, tool_ages=)` gives a `models.pitcher_runs.PitcherWarPath` (`now`, `gap`, `at(age)`), which
`compute_player_value(pitcher_war=...)` reads in place of the composite → WAR table. `development_tools.pitcher_tool_ages`
/ `service.pitcher_tool_ages(ctx)` return the per-tool blended rates without the joint rows, and
`evaluation_run.established_war_path` builds the path for the batch and the service path. Pitcher prospect surplus: `data.prospect_valuation.expected_prospect_value` prices the
points at their own WAR (`compute_prospect_expected_value(price_point_war=True)`, `compute_player_value(point_war=...)`),
penalty shift `pitcher_penalty_war(dist, penalty, war_floor)`.

**Performance modifier (step 6; held: measured and reported, applied by no evaluation).** `evaluation/pitcher_perf.py` (pure):
`fip_core`, `expected_fip_core(space, tools)`, `residuals(perf, xperf)`, `wls`, `PerfBeta` / `blend_beta(seasons, s0)`,
`perf_shift(resid, ip, stat_confidence, beta)`. `data/pitcher_perf_data.py`: `levels_of(settings)`, `perf_season(conn, year)`,
`performance_population(conn, season, levels, space, ratings)` (`PerfObs` per pitcher), `current_ratings(conn, movement_tool,
scale)`. `data/hitter_perf_data.py` (display only, the MiLB panel): `hitter_performance_population(conn, season, levels)`
(`HitterPerfObs` per hitter: at least `HITTER_PERF_MIN_PA` at the level batted most, under `HITTER_PERF_SAMPLE_MAX_MLB_PA`
MLB PA). Measurement: `development_rates.measure_pitcher_performance(...)` (`PerfSeason` rows; `measure_league(...,
pitcher_space=, milb_levels=)`). Service: `pitcher_drawn_rates(ctx)` (the rows the paths draw), `pitcher_perf_beta(ctx)`.
```bash
python3 scripts/research/pitcher_dist_report.py mapping|vd1|vd2|proto|timing|means [--rates <snapshot>]   # step 3 gate tables on frozen data (report only; means = drawn means vs marginals and stored band rates)
python3 scripts/research/pitcher_ceiling_lookback.py all   # MLB seasons at >= 2 WAR traced back to their earliest prospect snapshot (ceiling then, later potential raises, origin), prospect potentials vs MLB ratings, relievers' prospect usage (report only)
python3 scripts/research/pitcher_step4_prepare.py prepare|board --tag <tag>   # evaluated copies of the frozen leagues with the running tree's code (run from an old checkout for the before side), fv_calc timing (with and without the row cache), draft board order
python3 scripts/research/pitcher_step7_holdout.py [--data <tag>] [--min-ip N]   # step 7: next-season WAR hold-out of established pitchers (spine fitted without the target season), R^2 of tool / stat / blend, the best stat-WAR cap per league, role and career-IP band, R^2 at caps 0.15-0.75 and each league's loss at the pooled best
python3 scripts/research/arb_award_check.py [--data <tag>] [--role bucket|usage]   # model vs actual awarded arbitration salary ($), pitchers (fit at record / projected WAR, old curve) and hitters (ARB_HITTER_*), by WAR band and arbitration year; --role usage groups pitchers by GS >= 50 % of G in the award season
python3 scripts/research/pitcher_bullpen_ip.py [--data <tag>]   # step 7 review: actual team / relief / top-8 relief innings and relief WAR per 9 per league, against the depth chart's staff innings and the spine's role-mean IP
python3 scripts/research/pitcher_arb_fit.py [--data <tag>]   # step 7 review: pitcher arbitration salary fits per league (record and projected WAR, with / without a reliever term, t), the pooled prior, PPL's role check
python3 scripts/research/pitcher_level_gap.py [--data <tag>]   # step 7 review: mean (actual - spine) WAR by stat-confidence band in-sample and held out; veterans' held-out gap with the saturation, IP volume, intercept weighting or BF sample swapped; the P5 quality-innings test (pass / fail)
python3 scripts/research/pitcher_step7_report.py all|established|perwar|arb|bullpen|share [--old <snapshot>] [--new <snapshot>] [--data <tag>] [--data-old <tag>]   # step 7 gate: established pitcher tool / peak WAR and surplus before / after, surplus per WAR SP vs RP by band, arbitration curve vs league salaries, depth-chart bullpen WAR vs actual relief WAR, pitcher share
python3 scripts/research/pitcher_step8_spring.py run --code-root <root> --data <tag> --out <json> | compare <old.json> <new.json>   # step 8 gate: spring auto-26 rotation / bullpen WAR per team, auto-26 changes, starters into the pen and the swap menu's relief values (one process per league)
python3 scripts/research/pitcher_spine_fallback.py [--data <tag>]   # pitchers with a missing spine rating per league (composite fallback; minor leaguers also get no FV), and which rating
python3 scripts/research/pitcher_step9_report.py vp|v5|all [--old golden-pe5o] [--new <tag>]   # step 9 final report: V-P (tiers, FV moves, relievers, spot checks, invariants, hitter : pitcher ratio) and V-5 (surplus per FV tier vs FanGraphs)
python3 scripts/research/pitcher_step6_report.py all|beta|vd1|timing [--old <tag>] [--new <tag>]   # held performance modifier: fitted coefficients per league and season, V-D1 with / without the shift (held out by league; coverage, pinball loss, bias by residual group), fv_calc timing
python3 scripts/research/pitcher_rp_discount_report.py [--old <snapshot>] [--new <snapshot>] [--ctx <tag>]   # step 5 review: reliever prospect and established surplus before / after removing the RP surplus discount, surplus per peak WAR SP vs RP at equal WAR, scarcity's role shift
python3 scripts/research/pitcher_step5_report.py all|tiers|ratio|rp|spot|points|trade|timing [--old <tag>] [--new <tag>]   # step 5 gate: pitcher prospect surplus by tier and role before / after, hitter : pitcher ratio at equal FV, surplus split vs MLB WAR split, RP discount on / off, spot checks, trade calculator and trade card vs stored, timing
python3 scripts/research/pitcher_step4_report.py all [--old <tag>] [--new <tag>]   # step 4 gate: tiers, FV moves, bottom anchors, penalties, relievers, spot checks, role flips, draft board, tails, invariants, surplus attribution, timing
python3 scripts/research/draft_boundary_revision.py   # potential change of draftees across the draft boundary vs professionals of the same age over the same snapshots
python3 scripts/research/pitcher_level_check.py all [--rates <snapshot>] [--hitters <snapshot>]   # FV >= 50 / 45 by level (hitters, SP, RP), prospect potentials vs MLB ratings by level, near-ready floor WAR vs established MLB, near-ready FV with spine parts pooled or swapped (report only)
python3 scripts/research/pitcher_imbalance_report.py all [--rates <snapshot>] [--hitters <snapshot>]   # hitter : pitcher FV >= 50 imbalance split into ceiling, development, role / IP, anchor and MLB-WAR parts (report only)
python3 scripts/research/pitch_mix_test.py   # does the pitch mix change stuff development beyond the stuff rate (held out by league; sub-groups by pitch type)
```

```bash
python3 scripts/research/development_rates_report.py gate      # legacy method vs data/baselines/clean_leagues.json
python3 scripts/research/development_rates_report.py compare   # old vs revised default vs exclude-switch-cycles, per-cycle closure, diagnostics (frozen data, read-only)
python3 scripts/research/development_rates_report.py prior [--write]   # pool vMLB + PPL seasons into DEVELOPMENT_PRIOR (--write patches constants.py)
python3 scripts/research/development_rates_report.py validate [--detail]   # V1 time / V2 league holdout coverage of the predicted quantiles
python3 scripts/research/development_rates_report.py league --baseline p2-after   # the blended rates each league runs on
python3 scripts/research/pitcher_spine.py [coef|ext|heldout|arsenal|war|variants|milb]   # pitcher ratings -> K / BB / HR / BABIP / WAR per 9 IP, held out across league-seasons (frozen data, read-only)
python3 scripts/research/pitcher_development.py [bands|perleague|closure|age|predict|pitchcomp]   # pitcher development per tool and per pitch in the Phase 1-2 framework
python3 scripts/research/pitcher_spine_report.py [fit|vs1|vs2|tails|all]   # the production pitcher run spine on the frozen leagues: calibrated terms, V-S1 held-out R2 vs a direct fit, V-S2 no-clamp bands (pass: within 0.10 runs/9), anchors with bootstrap ranges, tails vs the bottom anchor (league and shrunk)
python3 scripts/research/pitcher_performance.py   # MiLB FIP above the ratings vs next-cycle growth and potential change (D8 for pitchers)
python3 scripts/research/phase_compare.py p2-after p3-after   # phase gate tables: tiers, FV moves by age / level, surplus by level, hitter / pitcher ratio, farm, biggest movers
python3 scripts/research/usage_basis_gate.py --before new14 --after new15 --golden-before golden-pos-Sc --golden-after golden-pos-U   # usage-factor change gate: held-out value-path WAR MAE / bias / band calibration (all and per position), u by prior-PA tier, stored tiered or transition u (projected by year 1-6), surplus totals, arbitration fit and top-20 salaries, named players, FV-unchanged check, the list of bands worsening by more than 0.3 WAR with their direction (report only)
python3 scripts/research/dev_coverage.py [--golden golden-pos-Sc]   # PIT coverage of realized one-year development against the model's own prediction (hitters: outcome distribution read through the one-year closure; pitchers: the joint rows), held out by league (leave-one-out prior) and as run, splits by age / level / Acc, realized vs implied one-year closure (report only)
python3 scripts/research/display_chain_moves.py [--golden golden-pos-H2] [--out F]   # display readers before (composite -> WAR table) and after (chain WAR): the outcome panel's position-average marker per bucket, prospect comps' WAR for named and sample players (report only)
python3 scripts/research/fv_age_bands.py --head golden-pos-H2 --new golden-hp5 --out F   # hitter prospect FV effect by age band (n, mean fv_continuous change, rounded FV up / down, 10 largest moves per band) and the age histogram of the 20 largest risers / fallers (report only)
python3 scripts/research/arm_compare.py --head golden-pos-H2 --base golden-hp5 --arm golden-hp5g --out F   # base configuration vs a research arm: pitcher prospects whose rounded FV moves a full tier (listed), hitter moves by age band, FV 50+ full-tier drops vs HEAD for hitters and pitchers (report only; the mean floor, gap-revision arm and its coverage scripts mean_floor_check.py, gap_revision_prepare.py, potential_coverage.py live on wip/hitter-dev-paths)
python3 scripts/research/eye_test.py --old golden-pos-H2 --new golden-hp3 [--arm golden-hp5g] [--out F] [--my-org-all] [--ceilings 70]   # eye-test file (--arm adds an arm fv_continuous / FV / Star % column block) for a hitter model change (default <new>/eye_test.md): old -> new per player (age, level, position, current / potential, FV, fv_continuous, If it works, Star %, Bust %, peak_war, surplus) for my organization's top 10 hitter prospects + named players, the top 20 per league with old / new rank, every FV 50+ full-tier drop, the 10 largest risers, optionally every prospect with potential >= --ceilings, and the count of prospects whose If it works is below fv_continuous (report only)
python3 scripts/research/gap_scaling.py [--golden golden-pos-H2] --out F   # does one-year development scale with the remaining gap: per league, player type (hitters' bat unit; pitchers' stuff / movement tool / control) and age band, OLS with age fixed effects of the absolute and the share-of-gap annual change in current and potential on the starting gap, bootstrap CIs over players, absolute slope / mean share ratio (1 = proportional, 0 = constant absolute), noise models (report only)
python3 scripts/research/iiw_age_report.py --head golden-pos-H2 --before golden-hp3 --after golden-hp4 --out F   # hitter prospects 19-22 before / after a development change (n, mean fv_continuous change, 10 largest moves), age histogram of the 20 largest risers / fallers vs HEAD, and If it works floor-binding shares, mean If it works - FV by tier and rows below FV (report only)
python3 scripts/research/ceiling_ablation.py --tags golden-pos-H2 golden-hp3 golden-hp4 [--min-ceiling 70] --out F   # every prospect with potential >= the minimum (and Curry, Teeple, Nance) across copies: fv_continuous, FV, If it works, Star %, Bust % (report only)
python3 scripts/research/row_match_fv_effect.py --unmatched golden-hp2 --matched golden-hp3 [--out F]   # FV effect of the hitter rows' 23+ closure match alone: hitter prospects 23-25, n and mean FV / fv_continuous by age, the 10 largest moves per league (report only; the copies come from wip/hitter-dev-paths, where row_match_check.py, row_closure_recon.py, hitter_paths_report.py --blended and iiw_quantiles.py (If it works at P75 / P80 / P90 from rebuilt distributions) also live)
python3 scripts/research/eval_baseline_movers.py eb-S eb-I6 [--n 20] [--out F]   # per-player before / after of two eval_baseline snapshots: FV columns differing, prospect surplus totals, largest peak_war / surplus movers, named players (report only)
python3 scripts/research/horizon_test.py [--golden golden-pos-I6]   # do rating changes accumulate or average out: Var(two periods) / Var(one period) and the autocorrelation of consecutive periods per tool and development unit, bootstrap CIs over players (report only)
python3 scripts/research/fv_peak_divergence.py [--golden golden-pos-Sc]   # item 6: fv_from_peak_war(peak_war) vs fv_continuous, decomposed into floor / quadrature / ladder round trip / stat-confidence lerp / near-maxed blend / stat blend, by tier, named and top 20 (report only)
```

`validate` reports, per player type and age band, how many of six coverage cells (growth / revision x P10 / P50 / P90 of
the predicted per-age quantiles) meet the tolerance (V1 +-5 points, V2 +-10). Coverage is an interval, not a point:
`[share strictly below, share at or below]` the predicted quantile (ties within `COVERAGE_TIE` count only in the upper
bound), because the quantile often falls inside the "no change" mass of young players; the nominal level has to lie within
the tolerance of that interval. vMLB has one season, so its V1 is a within-season split by player id.

### `statsplusplus.evaluation.outcome_dist`

Pure hitter peak-WAR distribution on the league's development paths (finalization STATUS 3yy; the closure-Beta path is
removed). Hitter-prospect FV is the ladder grade of its floored mean; `fv_calc` stores `fv_if_works` / `bust_pct` /
`star_pct` from it, and hitter-prospect surplus is its expectation (`data.prospect_valuation`).

- `hitter_outcome(floor_score, ceiling_score, age, bucket, paths, params, comp_mapping, run_anchor) -> EmpiricalOutcomeDist`:
  the one builder (FV grade, surplus, odds display, what-ifs, validation report). `paths` are the league's path tables
  (`service.hitter_path_tables(ctx)`, built once per context in `ctx.memo`; `service.default_hitter_path_tables()` for
  the common prior alone; `service.hitter_tables_from(development_rates)` returns the tables and the yearly mean floor's
  shift per age). `params` is `ModelWeights.outcome_prior` (`gap_point_mass`).
- `hitter_path_outcome(floor_score, ceiling_score, bucket, table, params, comp_mapping, run_anchor)` (one table; SP and RP
  raise `ValueError`) and `score_to_war(score, bucket, comp_mapping, run_anchor)`.
- `EmpiricalOutcomeDist` / `OutcomeDist` (`statsplusplus.models`): `mean_war`, `quantile(q)`, `p_at_least(war)`,
  `nonbust_median_war`, `bust_prob`, `contributor_prob`, `regular_prob`, `star_prob`, `points(n)` -> `[(weight, war)]`.
- Rows: `development_rates.hitter_rows(conn, scale=, woba_fit=, cycles=, switch_pairs=)` measures the bat unit on the
  shared machinery (`measure_league` stores them under `hitters.tools` / `hitters.joint`); `service.hitter_row_rates(ctx)`
  blends them with `HITTER_ROW_PRIOR` (`evaluation/development_prior_hitters.py`, generated by
  `python3 scripts/research/hitter_row_prior.py [--baseline baseline-s112] [--write]`, leave-one-out for vMLB and PPL);
  `pitcher_dist.mean_floor_rows(rows_by_age, growth, revision)` applies the yearly mean floor.
  `outcome_validation.ensure_development_caches(league_dir)` (called by calibrate) stores the pitcher rows, the
  hitter rows and the gap cells when missing or stale.
- Arm G gap cells (both types): `data.gap_cells.measure_obs(conn, raw, scale=, woba_fit=, movement_tool=)` (the league's
  trimmed observations per rating and its measured seasons per type), `gap_cells(conn, raw, scale=, woba_fit=,
  tool_weights=)` (the `gap_revision` node with its fingerprint), `cells_current(...)`, `prior_source(raw, prior)`;
  `evaluation.gap_cells.build_cells(own, prior, edges, w, val=3|5)`, `gap_cells_node(own, seasons, prior, source)`,
  `pack_obs` / `unpack_obs` (the prior's exact compressed observations); `GAP_CELL_PRIOR`
  (`evaluation/development_prior_cells.py`, generated by `python3 scripts/research/gap_cell_prior.py [--from golden-hp5]
  --write`); `pitcher_dist.gap_revision_tables(rows_by_age, arm, path_floor=, shifts=)` -> `GapTables` and
  `table_for(tables, age, gaps)`.
- The earlier Beta form of the distribution (`OutcomeDist`) and its math (`beta_cdf`, `beta_ppf`) are research-only since §7a: `scripts/research/beta_outcome.py`, `scripts/research/beta_math.py`. The product reads `models.outcome.EmpiricalOutcomeDist`.

### `statsplusplus.config.evaluation_context`

The one loader of league-level evaluation inputs (Phase R, step R1).

- `load_evaluation_context(league_dir) -> EvaluationContext` (`statsplusplus.models.evaluation`, frozen): `weights` (`ModelWeights`
  from `model_weights.json`), `tool_weights` (raw `tool_weights.json`, None when missing or unreadable), `run_space` (property),
  `ratings_scale`, `dollars_per_war`, `league_minimum`, `perpetual_arb`, `finance` (`finance_settings.json`), `development_rates`
  (`development_rates.json`: per-season rates, blend, regime; read through `evaluation.service.development_rates`),
  `experimental_development` (the hidden development settings, regime markers only).
- `save_model_weights`, `save_tool_weights`, `save_development_rates`: the writers used by calibration and the validation report.
- Web: `web_league_context.get_eval_ctx()` (and `statsplusplus.web.context.get_eval_ctx()`) cache it once per request on `g`. CLI
  entry points load it once. The batch steps (`evaluation_engine.run`, `fv_calc.run`, `outcome_validation.run`) each load it on entry,
  because `calibrate` rewrites the weights between steps.
- `tests/test_architecture.py` enforces that no other module names those three files.

### `statsplusplus.evaluation.service`

The evaluation facade (Phase R, step R3). One call runs the model for any set of players.

- `evaluate(conn, player_ids, ctx, overrides=None, *, env=None) -> dict[int, PlayerEvaluation]`. `player_ids=None` evaluates every
  rated player in the league's organizations (the batch). Inputs load internally through `data.player_inputs` (with career totals
  and contract). Players the model cannot value are absent from the result.
- `build_env(conn, ctx)`: the league-wide inputs (stat history, MiLB averages, dev-speed pace map, game date). Pass it back as
  `env=` when calling `evaluate` in a loop.
- `PlayerEvaluation` (`statsplusplus.models.player_evaluation`): one `player_evaluation` row (`to_row()`) plus `path: list[YearValue]`
  (`year_index, season, age, war, salary, value, surplus, war_rate`; `war` with the playing-time ramp, `war_rate` without; `path_rows()` gives the `player_value_path` tuples).
- `Overrides(composite, ceiling, age, level, bucket, years_control, salaries, salary_retention, fv_continuous, stat_war, career_pa,
  career_ip, established)`: what-ifs applied to the value pass only (an age / level / bucket override re-prices a hitter prospect's
  outcome distribution; `fv_continuous` prices one FV; `salaries=()` means no known schedule; `established` prices an established MLB
  player from `stat_war`). An evaluation with overrides is never stored. Web callers pass `env=get_eval_env()` (built once per request).
- Callers: `scripts/trade_calculator.py` (overrides), offseason FA board / team-option value and the player-page FA contract
  projection (`established`). The depth chart and the spring builder read the stored value path.
- `fv_calc.run` calls `evaluate(conn, None, ctx)` and stores the result in `player_evaluation` and `player_value_path`, then runs the
  dev-speed pass and rebuilds the legacy views. `evaluate` with no overrides reproduces the stored rows and path (tested).

Since R8 the service is also the only way `web/` and production `scripts/` reach the rest of the model (architecture rule 1);
each function below delegates to the module named, so a model change swaps in one place:

| Group | Functions |
|---|---|
| Batch | `run_batch(league_dir)` (`fv_calc.run`; the settings page's re-evaluation after a ratings-scale change) |
| Contract projection | `service_time(conn, pid)`, `team_control(conn, ctx, pid, age, salary, bucket=None)` (`data.service_time.estimate_control` with the league minimum and arbitration type from `ctx`), `projected_arb_salary(conn, ctx, pid, arb_year, prior_salary)` (the one arbitration salary reader: the stored league fit on stored peak WAR, never below the prior salary; the composite curve without a stored fit; the perpetual model in perpetual leagues), `payroll_adjusted_performance(ctx, war, salary, team_games)` |
| Outcome odds, point prices | `outcome_display(conn, ctx, pid, *, fv, age, level, bucket, ...)` (the Career Outcome panel payload stored with the outcome view, `player_outcome_view`, plus the position-average marker; None without one; the other arguments are ignored), `outcome_chart(view, fv_continuous)` / `current_grade_chart(peak_war)` (pure helpers; player page retired `outcome_chart` in favor of `outlook_panel`), `outcome_chip(view, fv_continuous, fv_grade)` (the list chip), `grade5(value)` (the app's 5-point grade, half up: one copy in `outcome_view.grade5`, also behind `presentation.grade5` and the hover's `player_views.g5`), `hitter_outcome_probs(dist, bucket, ctx=None)` / `pitcher_outcome_probs(dist, bucket, ctx=None)` (the odds payload of a distribution; same definitions; with `ctx` the position-average marker), `price_fv_point(ctx, fv, ..., conn=None)` (the draft board's upside value; with `conn` it prices arbitration on the stored `arb_fit`, as the batch, plus the perpetual model and the hitters' anchor chain), `aging_multiplier(ctx, age, bucket)`, `chain_war_of_score(ctx, score, bucket)` (a hitter's chain WAR at a composite score; None for pitchers or without run-space calibration), `position_average_war(ctx, bucket)` (the panel's marker: the chain at 52, pitchers the spine at 52 tools), `comp_war(ctx, ev)` (a prospect comp's ratings WAR: hitters the chain, pitchers the stored spine tool WAR) |
| Player-page projection displays (§6z) | `peer_bell(pool, now, *, bucket, detail, potential, war_pool=None)` (pitchers pass the pool's peak WAR), `tool_projections(detail, tools)` (keys `stuff` / `movement` / `hra` / `control` for the tools, `pitch:<column>` for the pitch rails of §6z5; since §7b every edge on a 5-point level, `rail_geometry`, and one hover text per level, `rail_hover`, with per-level odds from `level_odds` + `round_to_100`), `fan_chart(history, *, age, now, bucket, pos_avg, detail, potential, aging)`, `outlook_panel(view, fv_continuous, fv_grade=None)`, `no_development_rails(tools)`, `aging_composites(ctx, path, bucket)`, `comp_markers(picks)`, `pct_text(p)` (whole percent, "under 1%", "essentially never"; the one odds form of §7i) (all from the stored outcome view's `detail` or value path, `evaluation/player_views.py`), `display_defensive_value(row, bucket, scale)` (the display Defense grade of a listed first baseman) |
| Roster what-ifs | `slot_facet_runs(ctx, raw, eligible, slot_def_bucket, *, age, readiness, pa, lg_woba)` (`evaluation.slot_facets`), `projection_calibration(conn, pyth_exp)`, `project_team(contribs, calib)`, `player_contribution(...)` |
| Ratings analysis | `player_inputs(conn, role_map, ids, **kw)` (pitchers: bucket from `pitcher_role`: usage, else label, else listed position; plus `usage_role`, `role_source`, `stamina`, `pbabip`, `hra`, `pot_hra`), `divergence(score, reference, components)`, `tool_profile(tools, composite, is_pitcher, arsenal)`, `combined_value(a, b)`, `snapshot_deltas(cur, prev)`, `milb_performance(conn, ctx, pid, *, is_pitcher)` (the player page's MiLB panel: prior-season line at the level played most vs what the ratings predict, `{metric FIP|OPS, resid, sample, sample_unit, level, level_name, season}`; no level discount table; None without a qualifying line), `pitcher_performance(conn, ctx, pid)` (prior-season `PerfObs`: FIP vs his level and the residual on the spine's prediction from his ratings), `hitter_performance(conn, ctx, pid)` (prior-season `HitterPerfObs`: OPS above his level, residualized on the ratings' projected wOBA), `odds_refresh_note(conn, pid)` ("Run a refresh to compute odds" for a graded pitcher prospect without a stored distribution, else None) |

### `scripts/research/page_golden.py`

Before / after proof that a refactor changed no page. Hashes every response of the Flask app (about 1,000 GET and POST requests per
three leagues: dashboard, league, offseason, team and minors pages, player pages and the `api/*` endpoints for a sample of about 60 players,
trade value, draft simulation) using the test client on copies of frozen baseline leagues.

- `prepare --from <baseline-tag> --out <tag>`: copies `data/baselines/<tag>/frozen/<league>` to `data/baselines/<out>/<league>` and evaluates
  them with this tree's `fv_calc` (stored evaluations and value paths).
- `run --code-root <checkout> --data <tag> --out result.json [--bodies-dir DIR]`: runs the app of that code root (an old commit via `git archive`
  or a copy of this tree) on `_g_<league>` copies of the data. Only paths under `data/baselines/` are accepted as data, and a code root that holds a
  real league directory is refused; `data/<league>/` is never read or written.
- `compare a.json b.json`: lists differing responses; exit 1 when any differ.
- Live-API endpoints (`/api/draft-picks`) are excluded. Offseason mode is switched on in the copies so the offseason page renders,
  and the offseason page is rendered once more in the Spring phase (Opening Day builder).

The cross-path consistency test (`tests/test_cross_path_consistency.py`, marker `frozen_data`) uses the same frozen copies
(`data/baselines/$STATSPP_GOLDEN`, default `golden-data`) and skips when they are absent.

### `scripts/research/route_bench.py`

Offline deterministic route timing (full buffered response latency via Flask `test_client()`), all-connection SQLite query-count, and response MD5 parity benchmark across the 8 smoke routes (`/`, `/league`, `/team/1`, `/team/1/minors`, `/player/100`, `/offseason`, `/settings`, `/changelog`). Seeds a pinned 6-team / 330-player (150 MLB + 180 MiLB across AAA/AA/A, 60 games, evaluated via `fv_calc.run()`) synthetic league under a temp `STATSPP_DATA_DIR`, stubs outbound `statsplus` client calls (`get_date` from `state.json`, `get_draft`, `get_draft_pool`), and traces every opened SQLite connection via a `sqlite3.Connection` subclass calling `set_trace_callback` (falling back to attaching the callback on custom connection factories).

```bash
python3 scripts/research/route_bench.py [--json] [--baseline PATH] [--compare PATH] [--assert-warm-ms MS] [--league-dir DIR] [--warm-runs 5]
```

Exits 1 if any warm request drifts from the cold `(status, md5)` (`warm_match: false`), if `--compare` detects HTTP status/MD5 drift (or invalid baseline JSON), or if `--assert-warm-ms` is exceeded; `--league-dir` copies `league.db*` and `config/` into the temp dir so the source directory is never mutated.

### `statsplusplus.data.evaluation_store`

Typed readers of the stored evaluation (Phase R, step R5). The only module outside the batch that should name
`player_evaluation`, `prospect_fv`, `player_surplus` and `player_value_path`. Every reader takes `eval_date=None` for the latest.

- Dates: `latest_evaluation_date(conn)`, `latest_prospect_date(conn)`, `latest_surplus_date(conn)`.
- Model epoch: `stored_model_epoch(conn) -> int` (`player_evaluation.model_epoch`; 0 when unstamped or the column is missing). `evaluation.service`: `model_epoch()`, `history_entry_epoch(entry)`, `history_same_epoch(entries, epoch)`, `model_change_note(a, b)`.
- Single and batch: `get_evaluation(conn, pid, eval_date=None) -> PlayerEvaluation | None`, `get_evaluations(conn, ids, eval_date=None) -> dict`,
  `get_path(conn, pid, eval_date=None) -> list[YearValue]`, `season_war_rates(conn, season, eval_date=None) -> {pid: war_rate}` (nearest path season), `get_prospect(...) -> ProspectRow | None`, `get_surplus(...) -> SurplusRow | None`,
  `get_graded_evaluation(conn, pid)`, `graded_evaluations(conn, eval_date=None) -> dict`, `stored_bucket(conn, pid)`, `evaluation_buckets(conn) -> {pid: bucket}` (latest date; the anchor sample's bucket), `peak_wars(conn, ids) -> {pid: peak_war}` (latest date; the pitcher bell's peer pool),
  `outcome_view_cols(conn) -> str`, `get_outcome_view(conn, pid, cols=None) -> OutcomeView | None` / `get_outcome_views(conn, ids) -> {pid: OutcomeView}` (the stored FV chart / chip / Career Outcome panel view, `player_outcome_view`; `models.outcome.OutcomeView`; the single-player reader also returns the §6z projection views in `OutcomeView.detail` unless `cols` omits it, the list reader leaves them out),
  `get_outcome_points(conn, pid) -> (floor, ceiling, [mid-quantiles]) | None` (a pitcher prospect's stored distribution, `player_outcome_points`),
  `get_arb_fit(conn, kind) -> ArbFit | None` (`kind` `pitcher` or `hitter`; the stored arbitration fit, `arb_fit`).
- Lists and aggregates: `rookie_eligible_ids`, `evaluation_records` (column-name dicts for research scripts), `team_surplus_total`,
  `org_prospect_surplus_total`, `org_prospect_count`, `surplus_by_team`, `prospect_surplus_by_org`, `positive_surplus_by_bucket`,
  `positive_prospect_surplus_by_bucket`, and the per-player rows behind the last two, `positive_surplus_player_rows` and
  `positive_prospect_surplus_player_rows` (dicts with `player_id`, `bucket`, `surplus` and the `pot_*` position grades; used only by the default-off secondary credit).
- The prospect ranking key, defined only here: `prospect_rank_order(alias='', fv_expr=None)` (SQL `ORDER BY` fragment), `prospect_rank_key(fv_continuous, peak_war)` (ascending Python sort key), `prospect_rank_score(...)` (one number). Order is `(fv_continuous, peak_war)` descending; `peak_war` is the unfloored expected peak WAR, so it orders the prospects the floored FV ties at 35.
- `tests/test_architecture.py` rule 6 counts the string constants in `web/` and `scripts/` that still name those tables (a ratchet that only
  goes down; today's counts are in `tests/architecture_allowlist.py`).

### `statsplusplus.data.comps`

`find_comps(conn, target_tools, bucket, scale, tolerance=10, min_pa=200, min_year=None, max_year=None)`: MLB
player-seasons whose current ratings (normalized to 20-80 with the league `scale`) lie within `tolerance` of a
20-80 target profile; WAR per 600 PA / 180 IP. `summarize(comps)` gives n, mean, median, p25, p75, min, max.
Used by `web/queries.get_prospect_comps` (the 1-in-10 line, target and comps on the league scale, `get_eval_ctx().ratings_scale`) and the `scripts/comp_validate.py` CLI.

### `statsplusplus.presentation`

The one presentation adapter (Phase R step R7): display thresholds and labels for evaluation outputs. Templates read
it as the Jinja global `pres` (registered in `src/statsplusplus/web/app.py`); CLI tools import it. Constants: `BUST_FLAG_PCT` /
`BUST_FLAG_MIN_FV` (draft-board and CLI bust flag), `BUST_COLOR_BANDS`, `RISK_COLORS`, `UPSIDE_RISK_BANDS`, the `PROFILE_*` cut-offs of the
draft-board profile pill (hitter and legacy-pitcher variants). Functions: `bust_flag(bust_pct, fv)`,
`bust_color(bust_pct)`, `risk_color(risk)`, `upside_risk(upper_tail, fv_continuous)` (the upside risk label: the band of Upside − fv_continuous, Low < 3 ≤ Medium < 6 ≤ High < 10 ≤ Very High < 14 ≤ Extreme; None without a distribution; display only). Model thresholds (FV ladder, outcome tiers) stay in the model.

### `statsplusplus.projections`

Pure helpers for the depth chart and spring page (moved from `scripts/projections.py` in Phase R step R7):
`assign_diamond_positions` (a player whose every observed position is under the 3-game threshold is weighted by the games he did play; the ratings fallback is for players with no fielding data), `viable_positions`, `identify_dh_candidates`, `allocate_playing_time` (its last pass re-applies the per-player PA cap of 654, 517 for a catcher, 98% of a slot for a DH-primary player after backups take redistributed PA; a bounded loop), `backfill_dh(pos_result, team_pa=None)` (the DH time the primary DH leaves open, limited to each player's headroom under the same cap; the depth chart calls it),
`allocate_pitcher_time(sp, rp, team_ip=None, staff_ip=None)` (`staff_ip` = (rotation IP, bullpen IP) from the league's
history replaces the generic 62 / 38 split; the depth chart passes `team_queries._depth_chart_staff_ip`), `roster_availability(players, ctx, year_offsets)` (team-option / non-tender decisions from
`war_by_offset`, the stored value path's `war_rate`), `project_ops_plus` / `project_ops_plus_splits` (ratings -> OPS+,
explicit ratings scale), `project_era` / `project_fip`, `project_ratings`, `POS_THRESHOLDS`, `LEVEL_DISCOUNT`.
`project_era(war, bucket, lg_era)` / `project_fip(war, bucket, lg_fip)` convert a full-season WAR (the stored path's `war_rate`) to ERA / FIP; there is no WAR model here (`project_war` / `project_ovr` were removed in R8). `roster_availability` takes a missing offset's WAR from the nearest `war_by_offset`, else `war_proj`.

### `statsplusplus.data.player_inputs`

The one loader of per-player model inputs (Phase R, step R2). `fv_calc`, the player page fallback, the draft board and
`get_player_card` build their inputs here.

- `PLAYER_INPUTS_SQL`: the single ratings query (latest snapshot per player, aliased column names).
- `build_player_inputs(row, role_map, use_custom_scores=True) -> PlayerInputs | None` (`statsplusplus.models.player_inputs`): role class,
  bucket, `level_key` / `norm_age` (MLB grades at the `aaa` norm), `composite` / `ceiling` (value pass), `fv_floor` / `fv_ceiling`
  (what the FV grade reads). `use_custom_scores` is the league setting: True reads the app's composite / ceiling (primary and
  secondary combined, component extras), False the raw OOTP `Ovr` / `Pot`. None for a malformed rating.
- `load_player_inputs(conn, role_map, player_ids=None, use_custom_scores=True, extra_select="", where="", suffix="", with_history=False)`: query plus builder; `with_history` adds the MLB career totals (`career_ab`, `career_pa`, `career_ip`) and the `contract` (`ContractTerms`).
- `PlayerInputs.to_dict()`: the legacy mutable dict `calc_fv_from_dict` reads.
- `classify_player(row, role_map) -> (role, pos, is_pitcher)`, `level_key_for(level)`, `is_draft_amateur(row)`, `LEVEL_INT_KEY`, `LEVEL_INT_LABEL`.

### `statsplusplus.data.prospect_valuation`

Hitter-prospect surplus as an expectation over the outcome distribution (Phase 4b).
One path for `fv_calc`, the player-page surplus breakdown and `scripts/trade_calculator.py`.

- `outcome_context(eval_ctx) -> OutcomeContext | None` (prior, run-space mapping, closure table, WAR floor; `eval_ctx` is the league `EvaluationContext`).
- `prospect_dist(ctx, tool_only, ceiling, age, level, bucket, career_pa, career_ip) -> OutcomeDist` (same inputs as the FV grade; `level` accepts `player_evaluation` labels).
- `expected_prospect_value(dist, ctx, penalty=0.0, **compute_player_value_kwargs)` — per-point pricing with dev / certainty / option off; `penalty` (FV points) becomes a WAR shift on every point (`penalty_war`).
- `ratings_penalty(acc, contact_l, contact_r, scale)`, `facet_runs_from_grades(...)`, `dev_pace_for(z, confidence)`.
- `evaluation.player_value.compute_prospect_expected_value(dist, war_floor, n_points=9, war_shift=0.0, **kw)` and `compute_player_value(..., neutralize_prospect_risk=False)`.

### `statsplusplus.data.outcome_validation`

`run(league_dir)` writes `config/outcome_validation.json` after `fv_calc` in every
refresh. It logs and ignores any error. `build_report(league_dir)` returns the same
dict without writing. Sections: `flow` (slot-based regular inflow, expected regulars per
18-21 birth cohort), `tiers` (per-FV mean star, regular and bust odds vs FanGraphs),
`transitions` (current-tool growth and potential-tool erosion per age band, with
league-wide re-grade snapshot pairs excluded). It is a check only and never fits a value.
`eval_baseline.py` imports `FG_HITTER`, `median_regular_grade` and `regular_tenure` from it.

### `statsplusplus.data.calibrate`

Derives league-specific valuation tables and tool weights from actual data. Produces
`config/model_weights.json` (OVR→WAR, COMPOSITE→WAR, FV→WAR, arb, scarcity) and
`config/tool_weights.json` (component-level regression weights per position). Runs
automatically during refresh.

```bash
python3 -m statsplusplus.data.calibrate            # Write model_weights.json + tool_weights.json
python3 -m statsplusplus.data.calibrate --dry-run  # Show results without writing
spp-calibrate                                      # (after pip install -e .)
```

Single-pass execution during refresh (before `evaluation_engine` and `fv_calc`):
- Tool weight regression (hitting→WAR, baserunning→SB metrics, fielding→ZR, pitching→FIP), OVR_TO_WAR, PAP_SCALE (reading the latest stored `player_surplus` `eval_date`), and COMPOSITE_TO_WAR (reading `latest_ratings` or falling back to the newest scored `ratings_history` snapshot when `latest_ratings` has not been scored yet on a new game date; report output only since item 1 — the value path does not read it). Hitting regression uses WAR as target (not OPS+) and excludes `avoid_k` (collinear with contact) and `speed` (contributes via baserunning only). Min weight floor: 0.18 for hitters, 0.15 for pitchers. Calibrated weights are blended with defaults proportional to R² (`final = R² × calibrated + (1-R²) × default`).

---

## Research tier (`scripts/research/`)

Model research, calibration and validation tools: `benchmark.py`, `model_regression.py`, `analyze_grade_divergence.py`,
`proto_value_grade.py`, `development_rates_report.py`, `eval_baseline.py`, `page_golden.py`, `route_bench.py` (each documented in its own
section). They may import model internals (exempt from architecture rule 1); nothing in `web/`, production `scripts/` or
`src/` may import them (rule 7, `tests/test_architecture.py`). Run them from the project root as
`python3 scripts/research/<tool>.py`.

Surplus checks across a league DB run from the package instead: `python3 -m statsplusplus.data.surplus_validation [--league SLUG | --league-dir PATH] [--json]` prints a pass / warn / fail / skip report (prospects, cross-position, age at fixed FV), opens the DB read-only and exits 1 only on `fail`.

## Developer Tools

### `scripts/check_docs.py`

Documentation staleness checker. Flags Living docs whose owned code changed after
the doc was last touched, and docs marked `NOT YET VERIFIED`.

```bash
python3 scripts/check_docs.py            # report stale living docs
python3 scripts/check_docs.py --all      # also list up-to-date docs
python3 scripts/check_docs.py --strict   # exit 1 if any doc is stale
```

Uses git commit timestamps as the signal and the doc status header as the
human-readable one. The ownership map (`DOC_OWNERSHIP`) mirrors `docs/README.md` §2.
Without `--strict` it is a report; CI runs it with `--strict` (the `docs` job) and fails
on drift. A human decides whether a flagged doc actually drifted, then bumps its verified line.

### `scripts/release.py`

Release helper (stdlib only). Notes file format: `# Title` line, then `- bullet` lines.

```bash
python3 scripts/release.py prepare --bump minor --notes-file notes.md --dry-run   # show every action
python3 scripts/release.py prepare --bump minor --notes-file notes.md             # pytest+mypy+check_docs, bump, whats_new, commit, tag
python3 scripts/release.py discord --notes-file notes.md --preview                # show the embed
python3 scripts/release.py discord --notes-file notes.md                          # post + update data/discord_posts.json
python3 scripts/release.py verify-release [--tag vX.Y.Z] [--timeout 1200] [--poll 20]  # read-only gh check after the tag push
```

`prepare` refuses a dirty tree, a branch other than
`--branch` (default `main`), a branch behind `origin`, or an existing tag. It never pushes;
it prints the push commands. Before changing anything it runs `pytest -m 'not live_api' -q`,
`mypy` and `scripts/check_docs.py --strict`; a failure aborts with no commit or tag. `--skip-checks`
(alias `--skip-tests`) skips all three; the release `verify` job still gates the tag.
`--title` overrides the notes title.
`data/discord_posts.json` is local, untracked state (covered by the `/data/` ignore rule).

`verify-release` (stdlib + the `gh` CLI, read-only; tag defaults to `v<pyproject version>`)
checks `gh auth status`, polls the `release.yml` run for the tag until it completes
(`--timeout`/`--poll`), lists each job's conclusion, then confirms the release is published
(not draft/prerelease) with `statsplusplus-<tag>.zip`, downloads it to a temp dir to check
`MANIFEST.txt` and the zip's `pyproject.toml` version, and checks `releases/latest` is the
tag (the in-app updater reads it). Prints a PASS/FAIL summary. Exit codes: 0 pass, 1 failed
check (failed jobs + `gh run view <id> --log-failed` hint printed), 2 `gh` missing or not
authenticated, 3 timed out. `prepare` prints it as a next step.

### `scripts/discord_post.py`

Discord webhook poster (`data/discord_config.json` holds the webhook URL).

```bash
python3 scripts/discord_post.py embed --title T --body-file F [--preview]   # formatted embed; body from stdin if no file
python3 scripts/discord_post.py message "text"                             # plain message
python3 scripts/discord_post.py latest|preview [--title T]                 # latest changelog session (truncates)
```

`build_embed(title, body)` rejects text over Discord's limits instead of truncating it.

---

## Importable Libraries

These scripts double as importable modules. Use from Python when you need structured
data rather than CLI text output.

### `evaluation_engine`

Custom player evaluation — computes Composite_Score, Ceiling_Score, and Tool_Only_Score
from individual tool ratings. All computation functions are pure (no side effects).
The `run()` entry point is the only function with DB access.

```python
from evaluation_engine import (
    compute_composite_hitter,   # Hitter score from tool ratings + positional weights
    compute_composite_pitcher,  # Pitcher score from tool ratings + arsenal + stamina
    compute_composite_mlb,      # Stat-blended score for MLB players
    compute_ceiling,            # Ceiling score from potential tool ratings
    compute_tool_only_score,    # Pre-stat-blend score (for divergence detection)
    compute_offensive_grade,    # Offensive component (contact/gap/power/eye only)
    compute_baserunning_value,  # Baserunning component (speed/steal/stl_rt)
    compute_defensive_value,    # Defensive component (positional defensive tools)
    compute_durability_score,   # Durability component (SP stamina)
    compute_component_ceilings, # Component-level ceilings from potential tools
    derive_composite_from_components,  # Recombine raw components; matches the direct composite only when its post-blend adjustments are inactive
    stat_to_2080,               # Convert league-normalized stat (OPS+) to 20-80 scale
    pitcher_stat_to_2080,       # Asymmetric pitcher stat conversion (steeper above-avg slope)
    _tool_transform,            # Non-linear piecewise tool transformation (exported for tests)
    detect_divergence,          # Compare tool_only_score vs OVR → hidden_gem/landmine/agreement
    classify_archetype,         # Tool profile archetype (contact-first, power-over-hit, etc.)
    identify_carrying_tools,    # Tools rated 15+ above composite
    identify_red_flag_tools,    # Tools rated 15+ below composite
    compute_snapshot_deltas,    # Tool-level deltas between two rating snapshots (riser/reduced ceiling flags;
                                #   model-score deltas 0 and model_change=(a, b) across a model_epoch boundary)
    is_two_way_player,          # Detect two-way players (both hitting + pitching tools)
    compute_two_way_scores,     # Dual scoring for two-way players
    compute_combined_value,     # Combined value from primary + secondary role scores
    derive_tool_weights,        # Per-feature r² regression for tool weight derivation
    normalize_coefficients,     # Clamp negatives, normalize to sum 1.0, optional min_weight floor
    recombine_component_weights,# Merge hitting/baserunning/fielding weights by position
    resolve_tool_weights,       # Validated tool weights from EvaluationContext.tool_weights (or defaults)
    validate_tool_weights,      # Validate a tool-weights config dict (weight sums, types)
    run,                        # Batch pipeline: compute all scores, write to DB
)
```

Pipeline integration: runs after `calibrate.py` and before `fv_calc.py`.
Scores are written to `ratings` table (`composite_score`, `ceiling_score`, `tool_only_score`,
`secondary_composite`, `offensive_grade`, `baserunning_value`, `defensive_value`,
`durability_score`, `offensive_ceiling`) and `ratings_history` for development tracking.

### `ratings`

Rating normalization — the foundation for all tool grade display and model inputs.

```python
from ratings import norm, norm_floor, get_ratings_scale, init_ratings_scale
norm(75)              # → 65 (1-100 scale) or 75 (20-80 scale)
norm_floor(0)         # → 20 (floor for numeric comparisons)
get_ratings_scale()   # → '1-100' or '20-80'
```

### `fv_model`

Prospect FV grade calculation. Closure from the league's measured development rates, MLB-anchored grading.

```python
from statsplusplus.evaluation.fv import calc_fv_from_dict
# player_dict needs: Ovr (composite), Pot (true_ceiling/ceiling), Age, _bucket,
#   _norm_age, _is_pitcher, WrkEthic, Int (+ split tools for platoon penalty)
fv_grade, risk = calc_fv_from_dict(player_dict, scale="1-100", ctx=eval_ctx)  # ctx: EvaluationContext, None = built-in defaults
# Hitters (Session 115): grade of the outcome-distribution MEAN —
#   dist = outcome_dist.hitter_outcome(tool grade, ceiling, age, bucket, paths, ...)  # the league's development paths
#   FV   = documented FV→WAR ladder⁻¹(dist.mean_war) − weak-platoon penalty
#   sets player_dict["_fv_continuous"] and player_dict["_outcome_dist"] (OutcomeDist)
# calc_fv_with_dist(...) returns (fv_grade, risk, fv_continuous, dist).
# Pitchers: legacy composite-gap path (dist None). Needs run-space anchor +
# comp_mapping from tool_weights.json (loaded via league_dir); falls back to the
# composite path without.
```

### `war_model`

WAR projection and stat history loading.

```python
from statsplusplus.evaluation.war import peak_war_from_score, aging_mult, stat_peak_war
peak_war_from_score(60, 'SS')         # → float (uses COMPOSITE_TO_WAR when available, falls back to OVR_TO_WAR; research readers only)
peak_war_from_score(60, 'SS', w, composite_table=False)   # the valuation path's fallback: OVR_TO_WAR / default table only
# Hitters' tool WAR on the value path: compute_player_value(score_war=evaluation_run.chain_score_war(ctx, bucket), tool_score=tool_only)
aging_mult(33, 'SP')                  # → float (multiplier on peak WAR)
war = stat_peak_war(pid, 'SP', bat_hist, pit_hist)
```

`statsplusplus.data.stat_history.load_stat_history` includes the current year's stats with a `season_pct` field
(games_played / 162). Offseason game dates (month ≥ 11) get season_pct = 1.0.
Mid-season dates get proportional completion.

`stat_peak_war` uses 4-year weighted average `[3, 3, 2, 1]` with the most recent
year's weight scaled by `season_pct`. Handles SP↔RP role converts by blending
prior-role history (discounted) with new-role data when < 2 full new-role seasons exist.

### `arb_model`

Arb salary estimation and service time calculation. Service time now reads exact
values from the `players` table (`mlb_service_days / 172.0`), falling back to the
games-based heuristic when the data isn't available (pre-Phase 1 leagues).

```python
from statsplusplus.evaluation.arb import arb_salary, arb_salary_perpetual
from statsplusplus.data.service_time import service_time, estimate_service_time, estimate_control

# FA leagues: exponential base + raise model
arb_salary(60, 'SS', arb_year=1, prior_salary=825000, min_sal=825000)  # → int

# Pitchers in standard-arbitration leagues (step 7 review): the league's contract fit
from statsplusplus.data.arb_fit import pitcher_arb_fit   # (conn, pit_hist, two_way, min_sal, perpetual) -> ArbFit | None
# models.arb.ArbFit(a, b, c, n, w, smear_sp=1.0, smear_rp=1.0).salary(war, arb_year, min_sal, bucket="RP");
# arb_fit.smearing(sample, a, b, c) -> (SP, RP) Duan factors; compute_player_value(arb_fit=...) prices pitchers' arb years
# Perpetual arb leagues: growth + ceiling model (calibrated from model_weights.json)
arb_salary_perpetual(age=26, projected_war=4.0, dpw=21743, min_sal=6600,
                     career_war=12.0, model=None)  # → int

svc = estimate_service_time(conn, player_id)                            # → float (years, exact from DB)
ctrl, sals, pre_arb = estimate_control(conn, player_id, age, salary)   # → (int, list, int) or (None,None,None)
```

### Outcome odds display

`statsplusplus.evaluation.outcomes.hitter_outcome_probs(dist, bucket, pos_avg_war=None)` / `pitcher_outcome_probs(dist, bucket, pos_avg_war=None)` adapt an
`OutcomeDist` to the odds payload (thresholds `Contributor` / `Regular` / `Star` on the FV ladder, plus `bust`);
`statsplusplus.data.prospect_valuation.stored_outcome_display(conn, eval_ctx, pid)` returns the payload the batch stored
in `player_outcome_view` (computed from the full distribution, hitters and pitchers; never a page-time build), plus the
position-average marker. None for established players and unrefreshed leagues (no
panel; the legacy `career_outcome_probs` engine was retired at pitcher evaluation step 8).
The player page, draft board and farm report read the stored evaluation only (no on-the-fly FV, odds or surplus for hitters).
Star odds show `--` when the ceiling WAR is below the
FV-60 WAR. Web lists render FV, Upside and Bust % through the shared `web/templates/_prospect_macros.html`
(`risk_tag`, `if_works`); a NULL `bust_pct` (league not refreshed on the model) shows "Run a refresh to compute odds"; the
stored risk label is not read. The top 100, all-prospects and positional lists add a Risk column (the upside label,
`presentation.upside_risk`) between Upside and Bust, and chip C (the `Range` column; `pm.chip`, `chipHTML`) after Bust; the column formerly headed "Bust / Risk" is "Bust".

### `utils.positions` / `utils.formatting` (shared utilities)

Bucketing, display helpers, and formatting. (Session 77 refactor: the old
`player_utils` grab-bag was split into `statsplusplus.utils.*` and
`statsplusplus.evaluation.*`.)

```python
from statsplusplus.utils.positions import (
    assign_bucket,    # Determine positional bucket from ratings dict
    bucket_for_ratings_row,  # Bucket for one fv_calc.RATINGS_SQL row (single-player paths)
    display_pos,      # Convert bucket to display string (COF → OF)
    secondary_bucket_credits,  # {bucket: weight} split credit to secondary positions (default-off seam, `#41`)
    PITCH_FIELDS,     # Pitch rating field names
)
from statsplusplus.utils.formatting import (
    height_str,       # cm → feet/inches string
    fmt_table,        # Format markdown table row
    fmt_money, fmt_ip,
    money_unit, fmt_surplus, fmt_surplus_num, fmt_surplus_or_dash,   # league-scale surplus display (§7l)
)
from statsplusplus.evaluation.surplus import calc_pap   # PAP score
```

### `config.league_config`

Single source of truth for league settings. `LeagueConfig` takes an explicit
`league_dir`; the `$/WAR` and minimum-salary helpers are module functions that
take a `league_dir` (no global state).

```python
from statsplusplus.config.league_config import (
    LeagueConfig, dollars_per_war, league_minimum,
)
cfg = LeagueConfig(league_dir)
cfg.my_team_id        # int
cfg.year              # int
cfg.team_abbr(44)     # str e.g. "ANA"
cfg.team_name(44)     # str e.g. "Anaheim Angels"
cfg.ratings_scale     # "1-100" or "20-80"
dollars_per_war(league_dir)   # int — current $/WAR
league_minimum(league_dir)    # int — league minimum salary
```

### `constants`

Named constants for all model levers. Sections:
- **Shared identifiers**: `PITCH_FIELDS`, `ROLE_MAP`, `DEFAULT_DOLLARS_PER_WAR`, `DEFAULT_MINIMUM_SALARY`, `PEAK_AGE_PITCHER/HITTER`, `SERVICE_GAMES_*`
- **Prospect model**: `ARB_PCT`, `FV_TO_PEAK_WAR*`, `DEVELOPMENT_DISCOUNT`, `YEARS_TO_MLB`, `PROSPECT_DISCOUNT_RATE`, `LEVEL_AGE_DISCOUNT_RATE`, `NO_TRACK_RECORD_DISCOUNT`, `SCARCITY_MULT`, `MIN_REGRESSION_N`, `CALIBRATION_YEARS`
- **MLB contract model**: `MLB_SCARCITY`, `ARB_HITTER_BASE/EXP`, `ARB_RP_BASE/EXP`, `ARB_RAISE_*`, `ARB_DEEP_SALARY_THRESHOLD`
- **WAR tables**: `OVR_TO_WAR`, `OVR_TO_WAR_CALIBRATED`
- **Aging curves**: `AGING_HITTER`, `AGING_PITCHER`

---

## Web Query Functions

These are in `web/queries.py`, `web/team_queries.py`, `web/player_queries.py`, and `web/trade_queries.py`.
Import with `sys.path.insert(0, 'web')`. All are read-only against the DB.

### League-Level (`queries.py`)

| Function | Returns |
|---|---|
| `get_state()` | `{game_date, year, my_team_id}` |
| `get_my_team_id()` | int |
| `get_my_team_abbr()` | str (e.g. "ANA") |
| `get_top_prospects(n)` | List of top N prospects league-wide |
| `get_all_prospects()` | All FV≥40 prospects with ratings |
| `get_prospect_summary(pid)` | Full prospect detail for side panel |
| `get_batting_leaders(year)` | Top 5 per stat, MLB/AL/NL. Rate stats (AVG/OPS) use a games-scaled qualifier; counting stats ungated |
| `get_pitching_leaders(year)` | Top 5 per stat, MLB/AL/NL. Rate stats (ERA/WHIP) use a games-scaled qualifier; counting stats ungated |
| `search_players(query)` | Up to 15 matching players (MLB + prospects) across all orgs |
| `get_prospect_comps(pid)` | MLB comps at the stored outcome points 1 in 10 / Middle / If he stalls (§6z): `{markers, picks, summary_war, summary_n}`; WAR targets are the stored distribution's WAR there, tool targets today + share x gap; None without a stored projection view. Replaces the old 3-tier blend and `get_prospect_comp_stats` |
| `get_player_card(pid)` | Side-panel-style data for any player (tools, pitches, defense, stats) |
| `get_draft_pool()` | Draft board: state detection (`uploaded` / `live_pool` / `active` / `pre_draft`), live `/draftpool/` population with `bonus_demand` attachment, stale prior-draft pick filtering, surplus-ranked pool (stored surplus), outcome probabilities (`service.outcome_display`), `$Val` per player (`service.price_fv_point`) |
| `is_draft_picks_stale(conn, picks)` | Shared staleness check for `/draftv2/` picks used by `get_draft_pool()` and `/api/draft-picks`; resolves org membership across `organization_id`/`parent_team_id`/`team_id` and ignores unknown IDs |

### Team-Level (`team_queries.py`)

| Function | Returns |
|---|---|
| `get_summary(team_id)` | KPI summary — game date, surplus, FV50 count |
| `get_standings()` | All teams — W/L, pct, RS/RA, pythagorean, division |
| `get_division_standings(team_id)` | Division-only standings for a team |
| `get_power_rankings()` | Composite rankings — pyth, L10, RD/G, surplus |
| `get_head_to_head_matrix(year)` | Full NxN team-vs-team W-L matrix for a season |
| `get_scatter_data(yr=None, season=None)` | Per-player qualified hitter+pitcher pools for the league Advanced tab (1D distribution / 2D scatter). Aggregated per player across stints; stat sets + current-rating sets (normalized 20-80) + per-player `pid` + PA/IP + position + my-org flag; a `direction` map (high/low/neutral per axis, for the good-zone gradient + goodness-oriented r) and an `lgavg` map (league-average per stat); with batted-ball aggregates, a `season` (default the newest stat season; the existing stats follow it where the stat tables have the year) plus the batted-ball metrics, `decimals`, `descriptions` and a `bb` block (`web/batted_ball_queries.py`); same games-scaled qualifier as the leaders (lowered floor for the client threshold slider) |
| `get_roster(team_id)` | Full MLB roster with ratings, contract, surplus |
| `get_roster_hitters(team_id)` | Hitters with full stat lines and ratings |
| `get_roster_pitchers(team_id)` | Pitchers with full stat lines and ratings |
| `get_farm(team_id)` | Minor league prospects with FV, level, surplus |
| `get_team_stats(team_id)` | Team batting/pitching aggregates with league ranks |
| `get_contracts(team_id)` | All contracts with year-by-year salaries |
| `get_payroll_summary(team_id)` | Payroll breakdown by category |
| `get_team_finances(team_id, year=None)` | Stored `team_finances` row for a team (latest available year when `year` omitted); degrades cleanly to `None` when the table is absent |
| `get_upcoming_fa(team_id)` | Players approaching free agency; `None` in a perpetual-arb league (no free agency) |
| `get_surplus_leaders(team_id)` | Top surplus contributors (MLB + farm) |
| `get_age_distribution(team_id)` | Roster age breakdown |
| `get_record_breakdown(team_id)` | W/L by month, home/away, vs division, etc. |
| `get_recent_games(team_id, n)` | Last N games (regular season and postseason) with scores, pitchers, opponents; each row has a `postseason` flag and pitcher records are tallied per game type |
| `get_stat_leaders(team_id)` | Team-internal stat leaders by category |
| `get_depth_chart(team_id)` | Positional depth with WAR projections |
| `get_draft_org_depth(team_id, secondary=False, secondary_weight=None)` | Per-position positive surplus totals (MLB + farm split) for draft needs panel. Returns `{pos: {mlb, farm, total, ratio}}` in $M. `secondary=True` (no caller sets it) also credits a player to the secondary positions his potential grades qualify for, splitting his surplus with the explicit `secondary_weight`; team and league sums use the same credit. |
| `get_org_overview(team_id)` | Cross-level org summary: position depth, surplus leaders, retention priorities, payroll shape |
| `get_farm_depth(team_id)` | Farm system depth by positional bucket |
| `get_affiliates(team_id)` | List of minor league affiliates for an MLB team (`team_id`, `name`, `level`, `level_num`) |
| `get_minor_league_team(team_id)` | Minor league team info: name, level, parent org, sibling affiliates |
| `get_minor_league_roster(team_id)` | Full roster sorted by composite with FV/risk/surplus |
| `get_minor_league_notables(team_id)` | Notable players: FV 45+, composite 50+, ceiling 55+, or young-for-level |

### Player-Level (`player_queries.py`)

| Function | Returns |
|---|---|
| `get_player(pid, include_pctile_history=True)` | Full player detail — bio, ratings, stats, contract, surplus, splits, percentiles, evaluation panel data (composite/ceiling with MLB context), development-speed metric (`dev_speed` — pace vs peers), and `has_pctile_history` bool. Passing `include_pctile_history=False` (used by `/player/<pid>` SSR) skips the 3 multi-year percentile history loaders and sets `has_pctile_history` via a single indexed `EXISTS` check against `latest_ratings` + `mlb_*` / MiLB stats (`ab>0`/`ip>0`) / `mlb_fielding_stats`. A failure in the valuation / outcome block is logged (`statspp` logger, with traceback) and leaves the valuation empty without the refresh note |
| `get_player_popup(pid)` | Lightweight popup data — bio, key ratings, current stats, surplus |
| `_mlb_context(conn, bucket, composite, ceiling)` | MLB percentile + tier label for composite and ceiling vs all MLB players at the position |
| `GET /api/player-percentile-history/<pid>` (`web/api_routes.py`) | `LeagueCache`-backed (`("player_pctile_history", pid, split_id, fmt)`) percentile history (`?split=1\|2\|3`, `?format=json\|html`; 400 on invalid `format` or `split`). Default JSON returns MLB split dict (`copy_value=True`, 404 if missing/no data); `?format=html` returns `text/html; charset=utf-8` rendered from `_player_advanced.html` (zero `<script>`/`<style>` blocks; `split=1` all-levels, `split=2\|3` MLB-split rows with split switcher preserved on empty split; 404 if unknown player; `.lt-empty` if no history). |

### Trade-Level (`trade_queries.py`)

| Function | Returns |
|---|---|
| `get_org_players(team_id)` | Full org roster (MLB + farm) with Ovr/Pot/FV/surplus/WAR for trade tab |
| `get_trade_value(player_id, retention_pct)` | Single-player valuation — contract breakdown or prospect surplus + career outcomes |

### Offseason (`offseason_queries.py`)

Data for the phase-aware `/offseason` page. `panels_for_phase(phase)` drives
`routes/pages.py:load_offseason_panels(tid, phase)` so SSR and
`GET /api/offseason/phase/<phase>` (cached in `LeagueCache`, `400` for `"spring"`
or unknown phases) compute only the active phase's loaders (`spring` only when
`phase == "spring"`, `finance` only when `show["free_agency"]`); all reuse
existing valuation data.

| Function | Returns |
|---|---|
| `get_arbitration(team_id)` | Arb-eligible own players — projected salary + tender/non-tender rec |
| `get_market_board(team_id)` | Unsigned + league-played free agents with Proj WAR / recommended contract |
| `get_extension_candidates(team_id)` | High-surplus own players 1–2 years from free agency |
| `get_option_decisions(team_id)` | Team/player/vesting option decisions (exercise/decline rec) |
| `get_rule5(team_id)` | `{eligible?, forty_man{count,cap,open,full,cut_candidates}, draft_pos, protect, protect_tiers, targets}` — OOTP-validated eligibility (`pro_service_years ≥ years_protected_from_rule_5 − 1`, off-40-man, MLB-off-40man eligible). Protect side (triaged tiers, level-qualified stat lines, SP→RP readiness) + results-first draft targets (`_rule5_target_score`, need-fill as ★ flag) + both-axes 40-man cut candidates. |
| `get_spring_projection(team_id, config=None, out_of_options=None)` | Spring Opening Day builder. Returns `{projection (record/run-diff/facet-run cascade + band), constructed, config, pool, contested, must_expose, warnings}`. `config=None` → auto "recommend my 26". Pool hitters carry a `stats` dict incl. exact stored `woba` (from `ratings.proj_woba`), `def`, `bsr`, a slot-adjusted `slot_war` map, and a `platoon` profile (strong/weak hand + split; `real` flag). Also returns `platoon_suggestions` — net-positive strong-side-partner pairings per hitter slot (field + DH) with the win delta (`_spring_platoon_profile`, `_spring_suggest_platoon`). `warnings` carries `no_backup_catcher`, `over_allocated` (a utility bat handed >~700 PA across positions — reps + WAR scaled down proportionally), and `no_lhp_reliever` (bullpen with no left-hander). Pool players carry `bats` (L/R/S) and pitchers `throws` (L/R) for the handedness badges. `_spring_contributions(pool, config, staff_ip=None)` returns `(contribs, constructed, overalloc)`. `constructed` carries `active_hitters` (derived 26-man = pie users ∪ bench reserves), `hitter_pie` (per-pid contribution-WAR / PA / positions), and `lineups` (`{"R":[...],"L":[...]}` — projected 1–9 batting order vs each opponent hand from the PA pie, via `_spring_lineup_cards`; each slot `{order,pos,pid,name,bats,ops,is_platoon}`, ordered 1–9 by COMPONENT — on-base (eye+contact) leads off, best overall bat 2nd, power (pow+gap) at cleanup — per `_spring_lineup_components`/`_spring_order_nine`; `config.lineup_prefs{style,leadoff}` biases it; order is projection-neutral). The auto-config auto-platoons (Phase 4: `_spring_slot_rate_war_hand` picks the best body vs each hand; writes a `pa_alloc` when splitting beats the everyday starter by ~0.15+ WAR). `constructed.bench` reserves carry `war` (full-season rate), `contrib_war`, `pie_pa`, `in_pie`, `bats`. `constructed.rotation`/`bullpen` arms are valued by the ROLE they fill (`_war_per_ip(pid, role)` on the pool's role WAR): `war` (per-full-slot role-valued rate), `contrib_war` (calibrated role-IP contribution), `proj_ip`, `throws`. Staff IP is per-league calibrated (`_spring_staff_ip` — the depth chart's `_depth_chart_staff_ip`: last two complete seasons, starters' innings and the top-8 relievers'). The auto roster fills a full 8-man bullpen; the 26th spot is a GM choice (bench bat vs 8th arm, added client-side via `config.bench` / `config.bullpen`). |
| `spring_projection_delta(team_id, config, baseline=None)` | Re-project a config and return the signed delta vs `baseline` (auto if None) — the precise comparison signal the edit UI reads. Also returns `breakdown` (the cumulative-vs-saved-plan move list, see below). |
| `spring_change_breakdown(team_id, config, baseline=None)` | Cumulative impact of the whole plan vs a baseline (explicit > saved plan > auto 26), itemized into discrete moves. Returns `{projection, baseline, baseline_label, delta, changes:[{label,kind,slot,wins,run_diff}], n_changes}`. Per-move impact is the SEQUENTIAL marginal effect (canonical slot order), so moves sum exactly to the headline delta. |
| `save_spring_plan / load_spring_plan / delete_spring_plan(team_id, ...)` | Persist/compare per-team Opening Day plans in `config/spring_plans.json` (load reconciles vanished players → `dropped`/`stale`). |

**Spring projection engine (pure):** `statsplusplus.evaluation.team_projection` —
`project_team(contribs, calib)`, `ProjectionCalibration`, `PlayerContribution`,
`projection_delta`. Per-league constants via `calibrate.derive_projection_calibration`.

---

## Data Files (Read-Only Context)

| File | Contents |
|---|---|
| `config/state.json` | Current game date, year, my_team_id |
| `config/league_settings.json` | Division structure, team maps, rating thresholds |
| `config/league_averages.json` | League-wide batting/pitching averages, $/WAR (market rate written by `fv_calc`; refresh writes a seed) |
| `config/model_weights.json` | Calibrated valuation tables (OVR_TO_WAR, COMPOSITE_TO_WAR, FV, ARB, scarcity) |
| `config/tool_weights.json` | Per-league calibrated tool weights from component regression (hitting→WAR, baserunning→SB, fielding→ZR, pitching→FIP). Source: `calibrated` or `default`. Includes R² and sample size per bucket. Hitting regression excludes `avoid_k` and `speed`. |
| `history/prospects.json` | Scouting summaries + FV history by player_id |
| `history/roster_notes.json` | MLB player summaries by player_id |
| `reports/<year>/*.md` | Published farm reports, roster analyses, org overviews |

---

## DB Tables (league.db)

All accessed via the query functions above. Direct SQL is rarely needed.

| Table | Key Contents |
|---|---|
| `players` | All players — name, age, team, level, position, role |
| `teams` | Team ID → name mapping |
| `ratings` | Scouting ratings — all attributes, L/R splits, defensive tools |
| `contracts` | Active contracts — salary schedule, options, NTC |
| `batting_stats` | MLB batting by player/year/split |
| `pitching_stats` | MLB pitching by player/year/split |
| `team_batting_stats` | Team-level batting aggregates |
| `team_pitching_stats` | Team-level pitching aggregates |
| `fielding_stats` | Fielding by player/position |
| `games` | Game results — scores, WP/LP/SV, dates |
| `prospect_fv` | FV grades for all non-MLB prospects |
| `player_surplus` | Surplus value for all MLB players |
| `dev_speed` | Development-speed metric per player (pace vs peers; separate axis, not blended into FV/surplus) |

---

## Known Data Limitations

- **Minor league stats** — Stored (Session 74). Batting/pitching/fielding for all
  minor league levels via the `lid` parameter, with `league_id` set on the rows;
  integrated into the evaluation/FV pipeline. Historical MiLB seasons in
  reorganized/removed leagues resolve level via the cumulative `milb_league_map`.
- **No play-by-play or box scores** — game results include final score and pitchers only.
- **Injury data** — Stored (Session 69): `injury_is_injured`, `injury_dl_left`,
  `injury_left`, `is_on_dl`, `is_on_dl60`, `dl_days_this_year`. Surfaced as roster
  badges and trade-target annotations.
- **Roster status flags** — Stored (Session 69): `designated_for_assignment`,
  `is_on_waivers`, `was_traded`, `free_agent`, etc. Note: only current *state* is
  stored, not transaction *history* — moves between refreshes aren't captured.
- **Org attribution** — uses `Organization ID` (Session 87) via `db.ORG_ID_SQL`
  (Organization ID → Parent Team ID → Team ID), more reliable than parent-team alone.
- **Retired players** — captured on the first (full) refresh of a league; steady-state
  refreshes pull active players only (`?retired=0`), so a freshly-onboarded league has
  full history but ongoing refreshes don't re-pull the retired universe.
- **Ratings are scouted** — accuracy varies by scout quality. `Acc` field indicates
  reliability (VH/H/A/L). Only mention low accuracy when `Acc = L`.

**Pitcher tool split (§7f; no rates-version bump).** `data/pitcher_tool_development.measure_pitcher_tools(conn, scale=, movement_tool=, cycles=, seasons=, rows=)` builds one player-year per pitcher and season (aged 17-27, a gap of 3 or more in stuff, the league's movement tool and control, the earliest cycle) and passes it with the joint rows the league's pitcher paths draw (`pitcher_dist.rows_by_age_of`) to `evaluation.pitcher_tool_split.measure`; `outcome_validation._ensure_pitcher_tools` (last step of each ensure chain, wrapped by `_try_pitcher_tools` so a failure is logged and never skips the grading caches) stores the result as `pitchers.pitcher_tools` (`{}` without a sample). `rows_fingerprint` ignores the key. Readers: `pitcher_tool_split.split_of(raw)` (stored split or the common prior), `outcome_detail.pitcher_detail(..., split=, step=)`. Display only. Generator of the common prior and the forward calibration: `scripts/research/make_pitcher_tool_prior.py <prior|check> <base>` (frozen copies, read through `load_evaluation_context`, databases `mode=ro`; prints, writes nothing in the repo).
