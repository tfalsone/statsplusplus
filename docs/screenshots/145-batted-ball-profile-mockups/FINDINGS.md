# Batted-ball profile: findings and recommendation

## What a first-time GM gets in three seconds

| Concept | Three-second read | Where it is weaker |
|---|---|---|
| Fingerprint | "Where does his contact land, and is that the good (red) part?" The solid shape against the dashed league shape shows type and quality at once; two words say it in text ("Ground-ball hitter", "Average contact"). | Needs a moment to learn the map; the quality wash is subtle for a hitter with a thin season. |
| Ribbon | "How many ground balls, line drives, fly balls, pops, and are they better or worse than the league's?" Almost no learning. | Says little about how hard the ball is hit; the colour needs the per-kind league values (below). |
| Luck gauge | "Running unlucky" and a marker on a bar: the fastest of the four. | Answers only the third question. |
| Merged card | The two phrases answer type and quality, the chip answers luck, the map shows why. | The tallest block (about 250 px of figure plus 70 px of gauge). |
| Baseline rows | A familiar bar list. | Numbers to parse, no shape, no luck except a tag; the owner's steer is away from this. |

## Recommendation

Build the **merged card**: a headline of two phrases and a verdict chip, the fingerprint, the luck gauge. Build it in two slices so the
first costs almost nothing:

1. Headline, ribbon (neutral tint) and luck gauge, from the aggregate tables alone (no raw rows).
2. The fingerprint, from his raw balls and the league's cached contact model.

The ribbon is the fallback if the fingerprint is declined: it shares slice 1 and reads fastest of the shape concepts.

## Where it sits

The Overview tab's right column of `web/templates/player.html`, between the Recent form panel and the Percentile Rankings panel (see
`placement-c4-merged-card-desktop.png`): Recent form is "how is he hitting lately", this is "what kind of contact does he make", the
rankings are "how does it rank". It is a new partial (`_batted_balls.html`) with scoped `batted_balls.css` and external
`batted_balls.js`, shown only when the league has aggregates and the player has rows for a season, hidden without an error otherwise
(the pattern of `_recent_form.html` in `docs/frontend_guide.md`). The mockup figures are plain SVG built from numbers (no library); a
real build would do it in JavaScript from the route's payload, or render the SVG on the server.

## Season control

The block has its own season menu in its heading, styled like the percentile panel's (`.pctile-year-select`), listing the seasons in
which the player has aggregate rows, newest first, and hidden when there is one. The percentile panel's menu is not reused: it lists
the years of the `batting_stats` table and the level, and re-renders rows from `/api/player-percentiles/<pid>` (its year and level
rules, and its splits, do not apply here). Following that menu could be added later with one event.

## Minimum, states

- Fewer than 50 batted balls (a fixed constant, as the Advanced tab's slider default): the heading and "N batted balls so far. Figures
  show from 50." and nothing else.
- A season whose contact model failed its gate (`gate_passed` 0): no wash, no league outline, no barrel zone (fingerprint shows his
  dots, his outline, the sweet-spot band and the hard-hit line), no ribbon tint, and the luck gauge is replaced by one plain sentence.
- No aggregate rows or no aggregates: nothing is rendered.

## Data each concept needs

`batted_ball_season` holds counts and sums per player, side and season; `batted_ball_league_season` holds the league's shares and cuts.

| Concept | From the aggregate tables alone | Needs more |
|---|---|---|
| Luck gauge | Yes: `sum_woba`, `sum_xwoba`, `bip`, the league's `lg_woba_con`; the grey bars are one query over the season's rows with at least 50 batted balls (9.5 ms measured). | Nothing. |
| Ribbon, shape and barrels | Yes: the four class counts, the league's shares, `barrel_n`. | Nothing. |
| Ribbon, tint by quality of each kind | No: it needs his expected value per class and the league's. | His per class from his balls (below). The league's per class is 4 numbers per season: add them to the cached contact model's build (it already walks every ball), or a few columns on `batted_ball_league_season` (a `db.py` change, owner merges). |
| Fingerprint | No: the table has no exit-velocity-by-launch-angle distribution. | **A new route that bins one player's balls on demand** (no new table): his balls are one indexed lookup of `plate_appearances` by batter or pitcher and season, **0.4 to 0.6 ms for 114 balls and 1.6 ms for 360** on the 204k-row sample season. The league's shape and quality are the contact model's own cells, already cached by `league_contact_model` (352 cells): **about 1.0 s cold** (a rebuild from every batted ball of the season, once per process per change of the data, and shared with the Recent form panel's cache) and **0.07 ms warm**. |

Payload for the fingerprint: his balls (114 balls, two numbers each) plus the league's cells (352) is **about 8.9 KB** as JSON; binning his
balls to the model's grid on the server cuts it to about 2 KB. The luck gauge adds the 24 bars. The whole route (his balls, the cached
model, the aggregate rows, the cohort) is a few milliseconds warm. (`src/cost.py` measures these on a snapshot copy.)

Proposed route: `GET /api/player/<pid>/batted-balls?season=<year>`, in `web/api_routes.py` next to the Recent form route, reading
through a new `data/batted_ball_profile.py` that reuses `season_totals_by_player` and `plate_appearance_reader`. For no aggregates or no rows the
route returns an empty payload and the block stays hidden.

## Accessibility

- Every figure is a `role="img"` with a full text summary (type, quality, the figures and the league's, the luck sentence) in its
  `aria-label` and a visually hidden paragraph; nothing is only on hover.
- Hover details are pointer only, as on the Recent form chart. A keyboard user and a screen reader get the same numbers from the
  summary; a collapsed "Show the numbers" disclosure with a small table could carry them for sighted keyboard users (progressive
  disclosure, closed by default); not mocked.
- Colour is never the only signal: the headline words and the verdict chip say it, and the ribbon's segments are labelled.
- Contrast: figure text is 10 SVG units in a 300-unit drawing capped at 380 px wide, so it prints at 10 to 13 px; the chips reuse the
  BABIP tags' colours (text on a 20% tint, as the page does today).

## Mobile

The figures are responsive SVG (a viewBox), capped at 380 px wide and centred, so they fill a 342 px card. The page's own overview
does not stack at 390 px (existing); the screenshots show the card at 342 px. The merged card is about 500 px tall there.

## Implementation cost

| Piece | Size | Notes |
|---|---|---|
| Luck gauge + headline + ribbon (slice 1) | small | One route reading the aggregate tables; a partial, a stylesheet, a script drawing three SVGs; tests: the payload against hand-computed values, the states, the page shell. |
| Fingerprint (slice 2) | medium | The binning route, the contour and the tooltips; the contour and smoothing are about 40 lines; a mockup script exists to port. |
| Per-class league values for the ribbon tint | small | Inside the cached model's build, or three columns on the league table (owner merges). |
| Baseline rows (not recommended) | small to medium | Extend the two percentile functions and the front end's row builder (label suffixes, the tag column), MLB level only. |
