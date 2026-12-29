# Recent form: wOBA against OPS, and a choppy line (#145 owner feedback, 2026-12-29)

Mockups and measurements only. Nothing here is wired into the app. Data: the saved `/atbats` sample (240,011 rows) ingested into a
snapshot copy of a league DB, read through `recent_form()` and `rolling_stats`; the scripts are in `src/`.

## Item 2. "wOBA and OPS look almost the same": expected, not a bug

**Bug check first.** Each stat is its own `rolling_stat` call (`rolled(key)` in `data/recent_form.py`); the card, the chart payload and the
JS look the stat up by key. `test_every_card_equals_the_same_stat_asked_for_on_its_own` asserts the card equals the series asked for on its
own for ops, xwoba and bb_pct (hitter and pitcher). On the sample, hitter 49885 at 100 PA: wOBA now .425 (series starts .261), OPS now .984
(series starts .517). Different numbers, different units.

**Measured** (331 hitters with 300+ PA, rolling series over the whole season):

| window | corr of the two series, median | 10th percentile | lowest | corr of point-to-point changes, median | OPS range / wOBA range, median |
|---|---|---|---|---|---|
| 25 | 0.996 | 0.993 | 0.975 | 0.994 | 2.51 |
| 50 | 0.996 | 0.993 | 0.945 | 0.996 | 2.54 |
| 100 | 0.997 | 0.991 | 0.908 | 0.996 | 2.53 |
| 200 | 0.998 | 0.990 | 0.889 | 0.997 | 2.54 |

Against other stats (window 100, same hitters): wOBA vs OBP median r 0.919 (10th pct 0.743), vs SLG 0.955 (0.872), vs AVG 0.915 (0.776),
vs BB% 0.216, vs K% -0.369. So the two are close to one number, and the other menu stats are not.

**Where they differ most** (window 100, lowest correlation): pid 51125 (r 0.908): 386 PA, 34 walks, 63 singles, 0 home runs. pid 48793
(0.953), pid 27582 (0.964). They are hitters whose value is walks and singles with no power: wOBA gives a walk .678 and a single .873, OPS
counts a single in both OBP and SLG and a walk only in OBP, so the two weigh walks against singles differently. Home-run-heavy and
strikeout-heavy stretches move both the same way.

**Why the charts look identical.** Both are weighted counts of the same outcomes, so rolling charts of the two track at r ~ 0.997. The y axis
fits each series' own range, and OPS moves about 2.5 times as much as wOBA, so the drawn shapes coincide even though the axis numbers differ.

**Proposal (not built).**
- OPS: keep it only if GMs want the familiar number; it adds no shape. If the menu should hold different views, AVG, OBP or SLG each differ more
  (r 0.92 to 0.96, 10th percentile 0.74 to 0.87) and already exist in `rolling_stats` (`STATS`). Recommend swapping OPS for OBP or keeping it
  as the one familiar number, not both OPS and wOBA as the first two cards.
- Axis: do not share one scale across stats (the units differ). The y axis already names the stat and shows its ticks; if the sameness still
  reads as a bug, show the two series' tick numbers more prominently, not a shared axis.

## Item 3. Choppy lines for a hitter with few plate appearances

Used **Ronald Acuna Jr.** (player 232 in this league; 200 PA in the sample, so the 100 window has 101 points and the 50 window 151, thinned to
140) and a 124 PA hitter, "Red Ditt" (pid 45025; 25 points at the 100 window), for the short-series case.

**What actually makes the line choppy** (found while measuring): the chart's x is the date, and a hitter has about 4 plate appearances a game, so
every game day gives about 4 points on one x. Acuna's 50-window series has 140 points on only 45 dates (up to 6 on one date); Red Ditt's 25 points
fall on 6 dates. Points on one x draw as vertical stalks, which is most of the jagged look in the "Before" panels. Smoothing the curve or the data
does not remove that, because the stalks are still on one x.

Options prototyped (`acuna-desktop.png`, `short-series-desktop.png`, narrow versions at 390 px wide, `*-smoothing-hover-desktop.png`):

| option | what it does | numbers (Acuna, window 50 unless stated) | honesty cost |
|---|---|---|---|
| (a) monotone cubic through the points | curve only, no data change, tooltip exact | does not remove the stalks | none for values; a curve between points that were not measured |
| (b) 5-point centred average of the drawn line, raw faint underneath | mean step per point 0.0101 to 0.0054 (46% smoother); window 100: 0.0045 to 0.0028 (37%) | drawn end differs from the exact NOW by median 0.012, 90th pct 0.028, max 0.069 across 383 hitters; after a late swing of 0.21 the smoothed line ends 0.046 short of the true NOW (pid 48523) | hides a real recent swing, shifts turning points, the NOW dot must be drawn from the raw value |
| (c) adaptive: no thinning below 140 points, markers under ~40 points, grey out windows with fewer than 30 points (default the longest window that gives 30+) | Red Ditt: 100 and 200 greyed (25 and 0 points), default becomes 50 (75 points); Acuna: 200 greyed (1 point), 100 stays | none | none; it declines to draw a trend the data cannot support |
| (d) one point per game day (the window ending on that day's last plate appearance) | Acuna 50 window: 140 points to 45; 100 window: 101 to 29; Red Ditt 100 window: 25 to 6 | removes every stalk; values and the NOW point stay exact; tooltip "Last PA" is that day's last PA | fewer points (the within-day steps are not drawn); mean step per point rises (0.0101 to 0.0168) only because each step now spans a game |

**Recommendation.** (d) plus (c): (d) fixes the cause without changing a single value, and (c) stops the chart claiming a trend over a handful of
points (markers when under ~40 points, windows greyed out or defaulted by how many points they give). Not (b): it moves the drawn end away from the
NOW value by up to 0.07 and flattens exactly the recent swing the panel exists to show. (a) is cosmetic and optional on top of (d). Keep the NOW dot,
the tooltip and the summary line on the exact numbers in every case.
