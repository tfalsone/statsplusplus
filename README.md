# Stats++

An assistant GM dashboard for [OOTP Baseball](https://www.ootpdevelopments.com/) leagues managed through [StatsPlus](https://statsplus.net/). Pulls live league data from the StatsPlus API and presents it as an interactive local web dashboard with ratings, percentiles, prospect rankings, contract analysis, and more.

![Python](https://img.shields.io/badge/python-3.10+-blue) ![Flask](https://img.shields.io/badge/flask-web_ui-green) ![SQLite](https://img.shields.io/badge/sqlite-storage-orange)

## Features

- **League overview** — Standings, stat leaders, power rankings, league-wide averages
- **Team pages** — Roster, depth chart, farm system, contracts, payroll breakdown, upcoming free agents
- **Player pages** — Ratings with grade bars, batting/pitching splits, percentile rankings with expected-value tags (hot/cold/lucky/unlucky)
- **Prospect system** — Top 100, by-team and by-position views, FV grades with Upside, the risk label and Bust %, surplus values, scouting panel with tools and pitch repertoire
- **Player evaluation engine** — Independent tool-weighted composites, ceiling scores, and FV grades computed from raw ratings (not the game's OVR/POT)
- **Multi-league support** — Manage multiple OOTP leagues from one install, switch between them in the nav
- **League-calibrated models** — Tool weights, WAR curves, development curves, and financial tables derived from each league's own data
- **Extended ratings** — BABIP, HR Avoidance, PBABIP, Injury Proneness (when the league's OOTP version provides them)
- **One-click refresh** — Pull latest game data from StatsPlus without leaving the browser
- **CSV export** — Export any table (draft board, roster, prospects) as CSV for external analysis
- **Discord integration** — Automated patch notes posting to a Discord server for development updates
- **CLI analysis tools** — Roster scaffolds, farm reports, prospect rankings, free agent analysis, trade calculator

## Screenshots

### League Overview
Division standings, power rankings with surplus values, and league-wide stat leaders at a glance.

![League Overview](assets/screenshots/league-overview.png)

### Team Page
Standings context, team batting/pitching stats with league rank, record breakdown, and recent games.

![Team Overview](assets/screenshots/team-overview.png)

### Depth Chart
3-year roster projection with WAR-based playing time allocation, league rank coloring, and prospect pipeline integration.

![Depth Chart](assets/screenshots/depth-chart.png)

### Player Page
Ratings with grade bars, current-year stats, and Baseball Savant-style percentile rankings with expected-value tags (Hot/Cold/Lucky/Unlucky).

![Player Page](assets/screenshots/player-page.png)

### Prospect Rankings
League-wide Top 100 with FV grades (Upside, risk label, Bust %), composite scores, and surplus values. Filter by team or position.

![Prospects](assets/screenshots/prospects.png)

### Draft Board
Full draft pool with position filters, tool thresholds, simulation, auto-draft list generation, and ADP-based value labels.

![Draft Board](assets/screenshots/draft-board.png)

## Prerequisites

- Python 3.10+
- A [StatsPlus](https://statsplus.net/) league with API access
- Your StatsPlus API token (see [Getting Your StatsPlus API Token](#getting-your-statsplus-api-token) below)

## Quick Start

### Option A: Download (recommended for most users)

1. Download the latest release from the [Releases page](../../releases)
2. Extract the zip to a folder
3. Run the launcher:
   - **Windows:** Double-click `start.bat`
   - **Mac/Linux:** Open a terminal in the folder and run `./start.sh`
4. Your browser will open to the onboarding wizard

The launcher handles Python environment setup and dependency installation automatically. You just need [Python 3.10+](https://www.python.org/downloads/) installed.

### Option B: Clone and install (for developers)

```bash
git clone <repo-url> statsplusplus
cd statsplusplus
python3 -m venv .venv
.venv/bin/pip install -e .
```

This installs the `statsplusplus` package (a `src/` layout) in editable mode
along with its dependencies. The editable install is required — running
`web/app.py` or any `scripts/*.py` tool imports the `statsplusplus` package,
which is not on `sys.path` without it. (`pip install -r requirements.txt` alone
installs Flask but not the package, and you'll hit
`ModuleNotFoundError: No module named 'statsplusplus'`.)

The editable install from a source checkout or release zip is the only supported
install (`start.sh` / `start.bat` do it for you). Installing a built wheel is not
supported yet: the `spp-*` command-line tools delegate to files under `scripts/`,
which a wheel does not contain. Wheel support is tracked in
[#143](https://github.com/tfalsone/statsplusplus/issues/143).

The only dependency is Flask. Everything else uses the Python standard library.

> **Note for Ubuntu 24.04+ / Debian users:** The system Python is externally managed (PEP 668) and `pip install` will be blocked without a virtual environment. The `python3 -m venv` step above handles this. If `python3 -m venv` fails, install the venv package first: `sudo apt install python3-full`.

### 2. Launch the web UI

```bash
.venv/bin/python3 web/app.py
```

The server starts on `http://localhost:5001`. You'll be redirected to the onboarding wizard on first visit.

### 3. Onboard a league

The wizard walks you through:

1. **Connect** — Paste your StatsPlus API token and league slug (e.g. `emlb`, `vmlb`)
2. **Configure** — Select your team, confirm league structure (divisions auto-detected)
3. **Refresh** — Pull all league data (rosters, stats, ratings, contracts). Takes 2-3 minutes.

Once complete, the dashboard is fully populated.

### 4. Add more leagues

Go to **Settings → Add League** and repeat the onboarding process. Switch between leagues via the dropdown in the nav bar.

## Project Structure

```
statsplusplus/
├── src/statsplusplus/      # Core package (typed, tested, mypy-strict)
│   ├── models/                 # Typed dataclasses — contracts between layers
│   ├── evaluation/             # Pure computation (composite, FV, WAR, surplus)
│   ├── config/                 # League context resolution, ratings normalization
│   ├── client/                 # StatsPlus API client
│   ├── data/                   # DB schema, pipelines (evaluation, refresh, calibrate, fv_calc)
│   ├── web/                    # Flask app factory, request-scoped context
│   ├── cli/                    # CLI entry points (spp-* commands)
│   └── utils/                  # Formatting, positions, logging
│
├── web/                    # Flask web application
│   ├── app.py                  # Core routes (team, league, player) + middleware
│   ├── settings_routes.py      # Settings/onboarding blueprint
│   ├── api_routes.py           # API/refresh blueprint
│   ├── web_league_context.py   # Per-request DB connection (shared, scoped)
│   ├── queries.py              # League-wide queries
│   ├── team_queries.py         # Team-specific queries
│   ├── player_queries.py       # Player page data
│   ├── templates/              # Jinja2 templates
│   └── static/                 # CSS, JS, favicon assets
│
├── scripts/                # CLI tools (import from package)
│   ├── draft_board.py          # CLI: Draft board, simulation, auto-draft
│   ├── trade_calculator.py     # CLI: Trade surplus balance calculator
│   ├── trade_targets.py        # CLI: Trade target finder by position
│   ├── contract_value.py       # MLB player surplus calculation
│   ├── prospect_value.py       # Prospect surplus calculation
│   └── ...                     # Additional CLI tools (see CLI Tools below)
│
├── data/                   # Runtime data (gitignored)
│   ├── app_config.json         # Active league, API token
│   └── <league>/               # Per-league: league.db, config/, history/, reports/
│
└── docs/                   # Design docs, analysis guides, changelog
```

## Data Flow

```
StatsPlus API → client.py → refresh.py → league.db (SQLite)
                                              ↓
                                     web/app.py (Flask)
                                              ↓
                                        Browser UI
```

`refresh.py` handles the full pipeline: fetches rosters, batting/pitching/fielding stats, ratings, contracts, and team stats for all teams in the league, then computes league averages and runs FV/surplus calculations. The web layer reads from SQLite only.

## Player Evaluation Model

Stats++ builds its own player evaluation independent of the game's OVR/POT ratings. This gives you a second opinion grounded in tool analysis and league-calibrated data.

### Composite Score (20-80 scale)

Every player gets a **composite score** — a tool-weighted assessment of their current ability. For hitters, this combines offensive tools (contact, gap, power, eye, K-rate), baserunning (speed, steal), and defense (position-specific weights). For pitchers, it combines stuff, movement, control, and arsenal depth/quality.

The composite is the same methodology for prospects and MLB players, providing a unified basis for comparison across the prospect/MLB threshold. MLB players additionally get a **stat-blended score** that incorporates recent performance (OPS+, ERA/FIP), shown alongside the pure tool score on player pages.

Tools below the MLB floor (35 on the 20-80 scale) receive an additional penalty — empirical analysis shows MLB hitters with a sub-35 tool underperform their OVR by ~0.3-0.5 WAR per season.

### How prospect grades work

Stats++ does not give a prospect one guess. It builds a range of outcomes for him, from his current tools to his
ceiling, using how players in your own league have actually developed, and reads every number below from that same
range. Hitters and pitchers are graded the same way, on the same scale.

- **FV (Future Value)** is his expected grade, counting the chance he doesn't make it. It sits on the standard 20-80
  scale in 5-point steps, and every grade is one role on a single ladder for every position: 40 bench (about 0.5 WAR
  a season at his peak), 45 platoon or low-end regular (1.2), 50 average regular (2.0), 55 above-average regular
  (2.9), 60 All-Star caliber (4.2), 65 perennial All-Star (5.5), 70 (7.0). A reliever's lower FV is his role, not a
  discount.
- **Upside** is a 1-in-10 outcome: there is a 1-in-10 chance he reaches this grade or better. It is never below his
  FV.
- **The risk label** (Low, Medium, High, Very High, Extreme) says how far his Upside sits above his FV, that is, how
  wide his range of outcomes is. A High-risk prospect is not a worse prospect; his outcomes are just more spread out.
- **Bust %** is the chance he never becomes a regular (his peak lands below the FV 40 role). **Star %** is the chance
  he reaches the FV 60 role.
- **The Outlook tab** on the player page shows the whole range as bars, one per grade with its WAR a season: Bust
  (red), 40, 45, 50, 55, 60 and 65+. The fewest neighbouring grades that together hold half or more of his outcomes
  are bright and the rest are dim. A white diamond marks his FV ("His expected grade, counting the chance he doesn't
  make it"), a gold tick his Upside ("1 in 10 chance he reaches this grade or better") and a faint ring his scouted
  potential with its odds. One sentence reads the same bars ("35% solid regular (50) or better · 10% star (60+) · 30%
  never a regular"), and "Middle half: x-y WAR a season" is the WAR range half of his outcomes fall in. Below it, MLB
  comps for his 1-in-10, middle and stall outcomes. An established player gets one line ("Projects about 2.1 WAR a
  season through age 30").
- **The Overview** places him among MLB players at his position (a bell of the field: Now, his peak middle half, his
  1-in-10 peak and his scouted potential, as shares of the field), and each tool shows today's bar then how far he
  gets 3 in 4, 1 in 2, 1 in 4 and 1 in 10 of the time. **The Development tab** shows his composite by age as a fan
  chart out to his peak.
- **The range chip** on prospect lists, team and minor-league rows and the draft board is the same chart in one small
  bar: Bust red, the half-or-more grades bright, the rest dim, with FV and Upside marked; hover it for the wording.
  Lists show FV and Upside on the 5-point grade.

Scouting accuracy does not change FV: low-accuracy prospects develop like everyone else in the leagues we measured,
so a low-accuracy rating is shown as a less certain read, not a lower grade. FV is a ratings projection; minor-league
stats are shown beside it as context and do not move it.

**After an update to the model**, every league's grades change on its next refresh. Stored history (the development
timeline, farm-report history) records which model graded it, so a change across an update is shown as a model change,
not as the player rising or falling.

### Surplus Value

Every player — prospect and MLB — has a **surplus value** in dollars. This is the difference between projected on-field value and salary cost over remaining team control. Surplus is the currency of trades: a fair trade has roughly equal surplus on both sides.

For prospects (hitters and pitchers), surplus projects six years of team control and is the expected value over the same outcome range that produces FV (the bust case included), so FV and surplus cannot disagree. For MLB players, surplus uses a blend of stat-based and ratings-based WAR projections against actual contract costs.

### League Calibration

All model parameters are derived from each league's own data during calibration:

- **Tool weights** — Per-position regression of tool ratings against WAR
- **Run values** — how many runs each tool is worth in your league, turned into WAR for hitters and pitchers
- **Development rates** — measured from your league's rating history (per age, per season) and blended with a common starting set; gap closure and the end of development come from them
- **Financial tables** — Arbitration percentages, scarcity multipliers, years-to-MLB by level

This means the model adapts to each league's settings (development speed, aging, financial structure) rather than using one-size-fits-all assumptions.

For full model details, see `docs/valuation_model.md`.

## CLI Tools

All scripts operate on the active league (set in `data/app_config.json` or via the web UI).

```bash
# Full league refresh
python3 -m statsplusplus.data.refresh [year]   # or: spp-refresh [year]

# Generate analysis scaffolds for your team
python3 scripts/roster_analysis.py
python3 scripts/farm_analysis.py

# League-wide queries
python3 scripts/prospect_query.py
python3 scripts/free_agents.py
python3 scripts/standings.py
python3 scripts/standings.py --team ANA    # Team-specific playoff picture

# Trade evaluation
python3 scripts/trade_targets.py --bucket SP
python3 scripts/trade_assets.py --team ANA
python3 scripts/team_needs.py --team ANA
python3 scripts/trade_calculator.py --trade '<json>'

# Draft
python3 scripts/draft_board.py pick 6      # Pre-draft ranked list for pick #6
python3 scripts/draft_board.py upload      # Generate auto-draft file
python3 scripts/draft_board.py sim 6       # Simulate draft from pick #6
```

After `pip install -e .`, short commands are also available (editable installs
only; see [#143](https://github.com/tfalsone/statsplusplus/issues/143) for wheel support):

```bash
spp-standings --actual
spp-targets --bucket SP --sellers-only
spp-needs --team ANA
spp-draft pick 6
spp-trade --offer '...' --receive '...'
spp-fa --my-team
spp-prospects team ANA --n 20
```

## Configuration

League data lives in `data/<league>/config/`:

- **`state.json`** — Current game date and year
- **`league_settings.json`** — Team names/abbreviations, role/position maps, division structure, minimum salary, DH rules
- **`league_averages.json`** — Computed batting/pitching averages and $/WAR

Global config in `data/app_config.json`:

- **`active_league`** — Which league slug is currently selected
- **`statsplus_token`** — Per-team API token for API access

## Tech Stack

- **Backend**: Python, Flask, SQLite
- **Frontend**: Server-rendered Jinja2 templates, vanilla JS, CSS custom properties (dark theme)
- **Data source**: StatsPlus REST API (CSV exports for ratings)
- **No external JS frameworks** — lightweight, fast, works offline after refresh

## License

MIT License. See [LICENSE](LICENSE) for details.

## Getting Your StatsPlus API Token

Authenticate with a StatsPlus **API token** — the [sanctioned method for tools](https://wiki.statsplus.net/web-tools/statsplus-api) and the only supported authentication method (StatsPlus discontinued session-cookie auth). To get yours:

1. Log in to [statsplus.net](https://statsplus.net/) and make sure you're linked to your team in the league.
2. Click **Prefs** (top-right of the page, next to Logout) to open your User Settings page.
3. In the **API Token** box, copy the **Current Token** (a 36-character value).
4. Paste it into the onboarding wizard, or Settings → Connection → API Token.

A token is valid for **one team in one league** — set it separately for each league you manage. Tokens **expire 90 days** after creation; if refreshes start failing with a token error, log in on StatsPlus to refresh your token and paste the new one. The token is stored locally and only sent to the StatsPlus API.

## Troubleshooting

**"No module named flask"** — Run `.venv/bin/pip install -e .` from the project root.

**"No module named 'statsplusplus'"** — The package isn't installed. Run `.venv/bin/pip install -e .` from the project root (`pip install -r requirements.txt` alone installs Flask but not the package). The launcher (`start.sh`/`start.bat`) does this automatically.

**Refresh fails or times out** — The StatsPlus API can be slow. Ratings exports in particular may take 45+ seconds. The refresh will retry automatically. If it consistently fails, check that your API token is still valid (tokens expire 90 days after creation).

**Empty data after refresh** — Some StatsPlus leagues don't expose minor league stats via the API. MLB-level stats should always populate. Check the DB validation counts in the Settings page.

**Port already in use** — The default port is 5001. If it's taken, edit the `app.run()` call in `web/app.py`.
