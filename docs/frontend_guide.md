# Frontend Design & Maintainability Guide

> **Status:** Guide · **Writing standard:** prose · **Last verified against code:** Session 159 (review round 1: the card's gauge renamed and hitter-only, the ribbon's barrel strip the Barrel red, `#145` Statcast slice 1); Session 154 (review round 2: the card keeps its space while the first reply loads (`bbc-wait`), thin league cells said plainly; review round 1: the map's container rule, grey-centred wash, "115+ mph" top bin and one outline rule; `batted_balls.js`, `batted_balls.css`: the contact fingerprint on the batted-ball card, `#145`); Session 152 (review round 2: labels white or black by contrast (round 3), the gauge tip under the gauge, the chip in `--text`, barrels from the ribbon's edge, the gauge tip above the pointer; review round 1: grey-centred red and blue quality from the Recent form values, neutral luck, barrels on their own row, focus after Try again, the `bbc-sr` live region; `_batted_balls.html`, `batted_balls.css`, `batted_balls.js`: the player page's batted-ball card, `#145`); Session 150 (`recent_form.js`, `recent_form.css`: all colour in the Recent form panel is against the league average, not the player's own season, `#145`); Session 149 (`_recent_form.html` panel: a pitcher's title and menu read "wOBA against", "xwOBA against" and FIP, `recent_form.js`: a pitcher's hover line reads "Through Aug 13" (`dateShort`) and a window in which no point has a value says so in one line instead of drawing a chart, the sweep's fixture carries plate appearances, `#145`); Session 147 (`recent_form.js`: the `era` format, two decimals, for a pitcher's FIP, `#145`); Session 146 (`_advanced_season.html`, `advanced_season.css`, `advanced_season.js`: the Advanced tab's season stepper, `#145`); Session 145 (`recent_form.js`, `recent_form.css`: a pitcher's chart is placed by batters faced, the strip's hint line wraps inside the strip, a stat no longer offered falls back keeping the window, `#145`); Session 142 (`recent_form.js`, `recent_form.css`: field-by-field memory, the window strip in the flow, one point per game day, blue verdict text 73%, disabled windows, markers under 40 points, `#145`); Session 141 (`recent_form.css`, `recent_form.js`: hot is red and cold is blue, `#145`); Session 140 (`_recent_form.html`, `recent_form.js`, `recent_form.css`: title as the control, card menus, hover-only chart, `#145` v2); Session 137 (`_recent_form.html`, `recent_form.js`, `recent_form.css`, `#145`); Session 128
> Design tokens, shared templates/macros, modular UI architecture rules, and browser verification workflow. Verify when UI tokens, shared primitives, or frontend standards change.

## 1. Stack & Layout Shell

- **Stack:** Flask + Jinja2 server-rendered templates (`web/templates/`), vanilla CSS (`web/static/style.css`, scoped feature stylesheets such as `web/static/dev_feedback.css`), vanilla JS (`web/static/*.js`). No CSS or JS frameworks.
- **Layout shell:** Every page extends `web/templates/base.html`, which renders the dark-theme header/nav (league switcher, My Team, Teams dropdown, League, optional Offseason, Settings, Update badge, global player search, Refresh button, StatsPlus session panel), footer (separated `#footer-version` text, `Changelog` link, and `Feedback` button), includes `_dev_feedback.html`, injects `window.MONEY_UNIT`, and loads `/static/style.css`, `/static/dev_feedback.css`, `/static/money.js`, `/static/sort.js` (`defer`), and `/static/dev_feedback.js` (`defer`).
- **Read-only web boundary:** Routes read through `web/*_queries.py` (`queries.py`, `team_queries.py`, `player_queries.py`, `percentiles.py`, `trade_queries.py`, `offseason_queries.py`) and never embed business logic or direct DB writes in templates/routes.

---

## 2. Design Tokens (`web/static/style.css`)

Single source of truth for theme colors lives in `:root` at `web/static/style.css:1-11`:

| Token | Hex | Role |
|---|---|---|
| `--bg` | `#1a1a2e` | Primary page canvas and input/dropdown backgrounds |
| `--surface` | `#16213e` | Header, cards, panels, modals |
| `--border` | `#0f3460` | Dividers, table borders, control outlines |
| `--text` | `#e0e0e0` | Primary foreground text and default links |
| `--text-dim` | `#8a8a9a` | Secondary metadata, dim labels, placeholders, nav links |
| `--accent` | `#e94560` | Brand `++` mark, primary CTA highlights, focus accents |
| `--highlight` | `#0f3460` | Active row / hover / selected-state surface highlight |
| `--green` | `#4ecca3` | Positive surplus, link hover, favorable signals |
| `--red` | `#e94560` | Negative surplus, alerts, unfavorable signals |

**Token rules:**
- Always reference these custom properties (`var(--surface)`, `var(--text-dim)`, etc.) in new CSS. Do not hardcode raw hex/rgb theme colors in feature CSS or inline `style="..."` attributes.
- **Data-visualization exception:** Outcome and risk color ramps (Bust % bands `#4caf50` / `#ffc107` / `#ff9800` / `#f44336` and Risk label colors) live in `src/statsplusplus/presentation.py` (`BUST_COLOR_BANDS`, `RISK_COLORS`), while league division palette dots live in `web/templates/_structure_editor.html` (`COLORS`) — avoid scattering ad-hoc hex colors across templates.
- Use `--text-dim` for muted text (note: legacy `.form-grid label` references undefined `--dim`; do not copy that typo).

---

## 3. Typography, Alignment & Responsive Breakpoints

- **Font stack:** `"SF Mono", "Consolas", "Monaco", monospace` at `13px`, `line-height: 1.5` (`body` in `web/static/style.css`).
- **Table & dashboard ergonomics:**
  - Left-align text columns (Name, Team, Pos, Role); right-align numeric columns.
  - Use `font-variant-numeric: tabular-nums` on new numeric tables and metric readouts.
  - Reserve `--green`, `--red`, and `--accent` for meaningful signals (e.g., positive/negative surplus), not decoration.
  - Do not rely solely on hover-only `title=` attributes for critical new UI context; prefer accessible disclosures or visible labels.
- **Existing responsive breakpoints (`web/static/style.css`):**
  - `@media (max-width: 1100px)` — collapses `.league-main` to 1 column and wraps `.standings-grid` with `repeat(auto-fit, minmax(200px, 1fr))`.
  - `@media (max-width: 800px)` — stacks `.dc-layout` / `.dc-sidebar` vertically and collapses `.settings-page` to 1 column.
  - Prefer intrinsic responsive CSS (`grid-template-columns: repeat(auto-fit, minmax(...))`, `flex-wrap`) in new panels over fragile magic pixel breakpoints.

---

## 4. Shared Macros, Partials, Presentation Adapter & JS

### Jinja Macros & Partials (`web/templates/`)
- **`_prospect_macros.html`** — shared prospect outcome display primitives:
  - `grade5(v)` — delegates to `pres.grade5(v)` (half-up 5-point rounding).
  - `bust_color(b)` — delegates to `pres.bust_color(b)`.
  - `risk_tag(p, word=False)` — renders compact `"18% bust"` or full `"Upside 60 High · 18% bust"` (or `"Run a refresh to compute odds"` when `bust_pct` is absent).
  - `if_works(p)` — renders `"Upside <grade5>"` with risk-band tooltip.
  - `chip(p)` — renders the 7-cell outcome range chip (Chip C: Bust + 40–65+ cells, FV diamond, Upside tick, run label) from stored `p.chip`.
- **`_structure_editor.html`** — reusable interactive league/division drag-and-drop editor included by `settings.html` and `onboard.html` (expects `leagues`, `all_mlb_teams`, optional `cfg`). *Legacy note:* its inline `<script>` uses Jinja `| tojson`; do not copy that inline-script pattern for new partials.
- **`_recent_form.html`** — the player page's "Recent form" panel shell (`#145`), included by `player.html` after the stats snapshot only when the player has stored plate appearances (`show_recent_form`). It is an empty `hidden` section carrying `data-endpoint` (from `url_for`), a title span and a `?` disclosure; no number and no inline script. Paired with scoped `web/static/recent_form.css` (`.rf-*`, `:root` tokens only) and external `web/static/recent_form.js`, which fetches `/api/player/<pid>/recent-form` and builds the title "100 PAs Rolling wOBA" ("BF" for a pitcher, whose stats read "wOBA against", "xwOBA against", FIP, K-BB%, K% and BB%; "BF = batters faced" is the tooltip on the unit), where the number and the stat name are the controls: each opens a `role="menu"` of `menuitemradio` items (a strip of the four windows opening in the flow under the title (it pushes the summary line and chart down and never covers them), one greyed and struck through, unselectable and explained in its own label and by the line under the strip when it would give fewer than 30 game days (a pitcher's: when he has faced fewer than the window plus 30 batters; the line under the strip comes from the reply's `window_hint` ("Greyed out: a window opens 30 batters after its size." for a pitcher; it wraps inside the strip so the windows never move), and a pitcher's points are placed by batters faced, a hitter's by date); cards grouped from the route's `stats`, each with its `cards` value, own small trend and one-line description), with a roving tab stop, arrows, Home and End, Enter or Space to choose, Esc to close with focus back on the control, and Tab or an outside click to close. The chart is plain SVG with a labelled y axis, dashed gridlines, no x labels, a dashed "Lg avg" line and a line coloured by the verdict's own rule and the same reference, the league average (each stretch against the dashed league line, which is the grey centre of the scale, with the verdict's band and direction: grey inside the band, red when better than the league and blue when worse, like the percentile rankings; never against the player's own season, so a player above the league all season never shows blue, in four panel-scoped `--rf-hot-*`/`--rf-cold-*` tokens with the same hue and saturation as `.pctile-*` and the lightness WCAG needs; all grey with no verdict or no league average; colour never the only signal); it answers the pointer only (a guide, a dot and a bordered tooltip whose date line is "Last PA: Aug 13th" for a hitter and "Through Aug 13" for a pitcher; a touch, a click, a key or Esc does nothing) and is a `role="img"` with a text label. The script patches only this panel on a choice (the page, scroll position and open panels stay), marks the title at once and asks for the whole choice (the newest reply wins), rolls the title back and offers Try again for the failed choice on an error (the menus keep working), remembers the window and stat under the `statspp.recentForm` localStorage key (default last 100 PA, wOBA), and stays hidden only while a first reply is pending or when the route has nothing to show (a first-load failure shows the error with Try again). The `.rf.panel` rule lets the menus hang below the title (the shared `.panel` scrolls sideways, which would clip them); control edges use `--text-dim` for 3:1 against the panel. Its browser behaviour is covered by `tests/test_recent_form_browser.py` (Playwright, skipped where it is not installed). Screenshots: `docs/screenshots/145-recent-form-v2/`; the pitcher panel's are in `docs/screenshots/145-pitcher-form-prod/` (desktop, and the panel in a forced 374 px column: the page itself overflows at a 390 px window, known issue `#141`, so they do not show that the page fits a phone).
- **`_advanced_season.html`** — the league Advanced tab's season stepper (`#145`), included by `league.html` inside the Advanced `.panel` above `#advanced-status` and `#advanced-content`. A `<div class="advs" hidden>` carrying `data-endpoint` (`url_for('api.api_league_advanced')`), earlier and later buttons around the year, a note ("Ratings, Comp and Surplus are as of now.", shown only while an earlier season is on the chart), a season-level info line, a status line, and a visually hidden live region (no SSR `#advs-seasons` island). It stays `hidden` on SSR and is initialized via `window.AdvSeason.init(data)` (with `cancel()` on reload) when `/api/league/scatter` mounts (shown when two or more seasons exist). Scoped `web/static/advanced_season.css` (`.advs*`, tokens only; its link and script tags use `url_for('static', ...)`) and external `web/static/advanced_season.js`, which asks `/api/league/advanced?season=` for one season, marks the bar `aria-busy` and hands the reply to the chart's `window.AdvChart.apply` (defined in `league.html`'s legacy inline script) so the tab, its filters and the chosen metrics stay. The buttons use `aria-disabled`, never `disabled`, so the pressed one keeps focus while loading; focus returns to it (or to the other button at the end of the list), and a failed request puts focus on Try again, which hands it back. The newest request wins. The chart is drawn at its box's width (700 to 1000 px) and, in a box narrower than 700 px, scrolls sideways inside it so axis type stays at its drawn 11 to 14 px; ticks are round. Covered by `tests/test_advanced_batted_ball_browser.py` (Playwright, skipped where it is not installed). Screenshots: `docs/screenshots/145-advanced-metrics/`.
- **`_batted_balls.html`** — the player page's batted-ball card (`#145`), included by `player.html` after the Recent form panel only when the player has aggregate rows on his side (`show_batted_balls`). An empty `hidden` `<section class="panel bbc">` carrying `data-endpoint` (from `url_for`), the title, a native season `select` (hidden when there is one season), the batted-ball count, a body and a `role="status"` line; no number and no inline script. Paired with scoped `web/static/batted_balls.css` (`.bbc-*`, `:root` tokens, plus `--bbc-better` and `--bbc-worse`, the Recent form panel's red and blue on a grey centre, and the Barrel class's red for the ribbon's barrel strip and gold for the grid map's barrel zone; the results gap is neutral) and external `web/static/batted_balls.js`, which fetches `/api/player/<pid>/batted-balls` and draws, with `textContent` and `setAttribute` only: the headline (two phrases and a neutral chip "Results ahead of / behind / in line with contact" for a hitter), the contact ribbon (ground balls, line drives, fly balls and popups, the league's shape as triangles, a red-better and blue-worse tint per kind, a gold barrel slice), the contact fingerprint (exit velocity by launch angle on the contact model's bins, left of the ribbon and gauge: his balls as bubbles, a solid outline for the densest half of them, a dashed one for the league's (one rule), gold for barrels, a grey-centred red-better blue-worse wash around the league's value per ball, flipped for a pitcher and explained once in the legend under the figure, a hover tooltip per cell), the results gauge for a hitter only (a ring for what his contact should have produced on a track from "behind" through "contact quality" to "ahead", a dot for what it produced, a grey histogram of the league's players) and a collapsed `details` "Show the numbers" holding every exact figure in plain labels with the standard name as the tooltip. Each figure is a `role="img"` with a text summary and answers the pointer only (a tooltip; a touch, a click or a key does nothing), as on the Recent form chart. A season change patches the card in place (an open disclosure stays open) and a failed one keeps the shown season and offers Try again with focus on it; a failed first load, no aggregates and no rows leave it hidden without a message. Browser behaviour is covered by `tests/test_batted_ball_card_browser.py` (Playwright, skipped where it is not installed). Screenshots: `docs/screenshots/145-batted-ball-card/`.
- **`_dev_feedback.html`** — global in-app feedback slide-over drawer + opt-in Developer Mode floating pill included by `base.html` (safe with `dev_mode|default(false)`), paired with scoped `web/static/dev_feedback.css` (`.fb-*` tokens only) and external `web/static/dev_feedback.js` reading `#fb-bootstrap` (`<script type="application/json">`).

### Jinja Globals & Filters (`src/statsplusplus/web/app.py`)
- **Global `pres`** (`src/statsplusplus/presentation.py`) — single adapter shared by web templates and CLI tools for display thresholds and labels (`grade5`, `bust_flag`, `bust_color`, `risk_color`, `upside_risk`, `BUST_FLAG_*`, `PROFILE_*` draft pill cutoffs).
- **Filters:** `fmt_ip` (true decimal innings → `33.1`), `short` (`F. Last`), `money` (scale-free `$1.2M` / `$150K` / `$825`), `surplus` / `surplus_dash` / `surplus_n` (league-unit aware via `money_unit`).

### Shared Client-Side JS (`web/static/`)
- **`sort.js`** — binds click sorting to `th[data-sort]` (`num`, `pos`, or text), reads `data-sort-value` and `data-sort-best="low"`, smartly renumbers a leading `#` rank column, exposes `initSort(table)` for dynamically replaced `<thead>` elements, and provides `exportTableCSV(tableId, filename)`.
- **`money.js`** — reads `window.MONEY_UNIT` (`"M"` or `"K"`, set by `base.html`) and exposes `spFmtMoney`, `spFmtUnit`, `spFmtSigned`, and `spFmtDraft`, mirroring `statsplusplus.utils.formatting`.
- **`dev_feedback.js`** — powers the global feedback drawer, client JS-error ring buffer, W3C APG Dialog/Tabs keyboard controls, 5-click `#footer-version` Developer Tools unlock, and Settings Developer Mode toggle (`POST /api/dev-mode`).

---

## 5. Modular UI Rules for New Features

Every non-trivial UI addition must follow these architectural rules so new panels stay maintainable and never break sibling pages:

1. **Mockups before code:** For any change with open visual or interaction choices, prototype 2–3 self-contained HTML mockup options using the real `:root` tokens above before editing templates. Define all applicable UI states up front: **populated** (including dense/long-name edge cases), **empty**, **loading/pending**, **error/degraded** (missing extended ratings or unrefreshed league), **narrow viewport**, and **keyboard/focus** (`Tab` order, visible focus indicator, `Escape` closes modals/popovers).
2. **Partials & macros over mega-templates:** Do not dump new UI features into existing large page templates (`league.html`, `offseason.html`, `player.html`, `team.html`). Extract focused Jinja partials (`web/templates/_<feature>.html`) or macros with explicit inputs.
3. **Scoped CSS (no global cascade leaks):** Never add unprefixed element or generic class overrides (e.g., `.card`, `table td`, `.btn`) that alter unrelated pages. Prefix all new feature classes (e.g., `.pf-table`, `.pf-toolbar`), wrap new feature stylesheets in CSS `@layer` where helpful, and prefer separate `web/static/<feature>.css` files over growing `style.css`.
4. **External JS + structured data (no new Jinja-interpolated JS):** Place new JavaScript in external files under `web/static/`. **Never interpolate `{{ ... }}` inside executable `<script>` blocks** in new code — pass server data cleanly via:
   - `<script type="application/json" id="...">` data islands parsed with `JSON.parse`, OR
   - `data-*` attributes on DOM elements, OR
   - JSON API endpoints under `web/api_routes.py`.
   Existing legacy inline `<script>` blocks are syntax-checked by `tests/web/test_template_js_syntax.py` (`node --check`), which excludes `type="application/json"` data islands and must remain green and shrink-only.
5. **Accessible patterns:** Follow W3C WAI-ARIA APG and WCAG 2.1/2.2 AA (≥ 4.5:1 normal text contrast, ≥ 3:1 large text & UI controls, semantic landmarks, keyboard-operable controls).

---

## 6. Verification Gate (Playwright + `axe-core` + Golden Check)

Unit tests alone do not prove layouts render cleanly, JS mounts without runtime errors, or sibling pages remain intact. For any UI or shared-layout/style/route change:

1. **Isolated fixture server:** Boot `flask --app web/app.py run --host 127.0.0.1 --port 5055` (note `python3 web/app.py` hardcodes port `5001`) backed strictly by a fixture or test database (via `STATSPP_DATA_DIR`) — **never** live `data/<league>/league.db`.
2. **Multi-route Playwright health sweep:** Visit every changed route **plus** the core smoke routes (`/`, `/league`, `/team/1`, `/team/1/minors`, `/player/100`, `/offseason`, `/settings`, `/changelog`) and assert:
   - HTTP status `< 400`
   - Zero `console.error` messages and zero uncaught `pageerror` exceptions
   - Zero failed local static asset requests (`/static/*`)
   - No unintended document-level horizontal overflow at desktop and narrow widths
   `python3 scripts/ui_check.py` runs steps 1-3 for the smoke routes (needs Playwright; see `docs/testing_pipeline_design.md` Stage 3). Re-record its baseline with `--update-baseline` after fixing pages, from CI output rather than a local run (geometry-dependent axe counts differ).
3. **Accessibility (`axe-core`) ratchet:** Run `axe-core` WCAG AA checks across visited routes and assert **zero new `critical` or `serious` violations**.
4. **Visual evidence & golden gate:** Capture and visually inspect screenshots (≤ 2000px edge) covering key states (plus recordings/state frames for hover/focus/multi-step flows). For refactors that should not alter untouched pages, run `python3 scripts/research/page_golden.py` against frozen copies and report the diff.
