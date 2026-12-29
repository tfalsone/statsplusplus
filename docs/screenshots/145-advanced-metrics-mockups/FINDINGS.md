# #145 Advanced tab: batted-ball metrics and season selector (mockups)

Mockups only. Nothing is wired. Screenshots are desktop and exactly 390 px wide.

## Stand-in season
The eMLB sample holds one season (2034). Files marked `2033-standin` use a snapshot copy where games before 2034-06-30 were relabelled 2033. That copy is for layout only and the numbers are not real two-season data. Existing metrics were not re-derived for the stand-in.

## Season control placements
- A: select beside the Hitters/Pitchers switch (`season-a-*`). Most discoverable, cheapest on mobile.
- B: chip row under the controls, with the note "batted-ball data since 2033" (`season-b-*`). Shows which seasons exist at a glance.
- C: stepper above the chart, with the note "Ratings, Comp and Surplus are as of now" (`season-c-*`). Best place for an over-time link, but takes more room.

Recommendation: A, or B if the owner wants the "since" note. Default is the latest season. The control is hidden when the aggregate holds one season.

## Which metrics follow the selector
Existing stats follow it where `mlb_batting_stats` has that year. Ratings, Comp and Surplus are current-only, so they are greyed or noted when a past season is selected.

## Behaviour choices
- Slider becomes "min batted balls" (default 50) for batted-ball metrics. The mockup still shows the min PA slider.
- Ticks for % and mph metrics use 1 decimal. The current `fmtAxis` gives ticks like 1.714 and 25.85.
- Directions: wOBA minus xwOBA gap is neutral. GB% and FB% are neutral for hitters. For pitchers, hard-hit and exit velocity are low-better, and GB% is high-better.
- Metrics hide when the league has no aggregates. League average comes from `batted_ball_league_season`.

## Over time (proposed, not built)
A trend in the point tooltip or a side panel, drawn from `batted_ball_season` rows per year. It needs two or more seasons to be meaningful, so build it after real multi-season data exists.

## Files
- `season-{a,b,c}-1d-hard-hit-*`, `scatter-ev-vs-ops-*`, `scatter-barrel-vs-gap-*`, `pitcher-hard-hit-allowed-*`
- `src/` holds the generating scripts.
