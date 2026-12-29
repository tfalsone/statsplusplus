# #145 Player-page batted-ball profile: visual concepts (mockups, nothing wired)

Real-data mockups of a block for the player page: for a hitter his batted balls, for a pitcher the balls he allowed. It answers three
questions at a glance: what kind of contact does he make, how good is it, and is it luck? Numbers appear only on hover (as on the
Recent form chart: pointer only, no click and no keys) and in a text summary for screen readers; at most two headline phrases and one
verdict word are visible. Red is better and blue is worse (the percentile rankings' gradient); a pitcher's directions are flipped.

The player page is the app's real page on a snapshot copy of league data (never live data); each concept is built from the snapshot's
aggregate (`batted_ball_season`, `batted_ball_league_season`), his balls and the league's cached contact model, and injected into the
page in the browser. `src/` has the scripts (`mock.py`, `visuals.py`, `mock_data.py`, `prep_snapshot.py`, `serve_preview.py`,
`cost.py`, `bbp.css`); nothing in the app changes.

## Read this first

- **Stand-in seasons are layout only.** The sample has one real season of plate appearances. The earlier season (2033 in the shots
  named `...states...` and the one with the season menu) is the first half of the real season relabelled in the snapshot copy; the
  second earlier season (2032) is that again with the contact-model figures removed, the way the builder leaves a season whose gate
  failed. None of those numbers are real data for those years.
- **The page's overview does not stack at 390 px** (existing: its two columns stay side by side and the page is 844 px wide on every
  route, recorded in `tests/ui_axe_baseline.json`). So the 390 px shots show the card at 342 px wide, the width a stacked column would
  give it, cropped to 390 px.
- Hover shots (`hover-*`) show the tooltip a real build would give; the others show what is visible without hovering.

## The concepts

| File prefix | Concept | What it shows |
|---|---|---|
| `c1-fingerprint` | Contact fingerprint | Launch angle by exit velocity on the contact model's own bins. His balls are dots; the solid outline holds half of them; the dashed outline is where the league's contact lands; the wash is quality (red better, blue worse); gold outlines the barrel zone; the faint band is the sweet spot; the dotted line is the hard-hit speed. |
| `c2-ribbon` | Contact ribbon | Ground, line, fly and pop as one bar sized by his share, the league's shape as triangles, each segment tinted by how good his contact of that kind is against the league's, the barrels as a gold slice. |
| `c3-luck-gauge` | Luck gauge | One track from unlucky to lucky: the grey bars are how the league's players run, the marker is him, and one verdict word. Hover for what he produced against what his contact should have produced. |
| `c4-merged-card` | Merged card (recommended) | The headline (two phrases and a verdict chip), the fingerprint, and the luck gauge under it. |
| `b0-baseline-rows` | Baseline | Four compact rows inside the percentile rankings panel, in the panel's own bar style. For comparison only. |

Other files: `states-<concept>-*` stack the states (below the minimum: "N batted balls so far" and no figures; a season with no contact
model: the figures that do not need it, nothing in place of the rest; hitter and pitcher), `hidden-no-rows-*` is the page for a player
with no aggregate rows (and, the same, a league with no aggregates): no block and no error, `placement-*` show where the block sits.

## Recommendation, placement, data, cost

See `FINDINGS.md`.
