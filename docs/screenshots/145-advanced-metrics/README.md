# #145 Advanced tab: batted-ball metrics and the season stepper (real page)

Screenshots of the wired page (placement C, the stepper above the chart) at a 1240 px desktop viewport and a 390 px viewport, taken with
Playwright (Chromium) against a preview server on a snapshot copy of league data (never live data). `src/shots.py` takes them:
`PREVIEW_URL=http://127.0.0.1:<port> python shots.py <output dir>`.

**The 390 px shots are of the real, unmodified page** (no injected CSS), cropped to 390 px wide. The page itself is wider than the
viewport on every route (known and separate, recorded in `tests/ui_axe_baseline.json`); the Advanced panel is 342 px wide and fits it.
The chart keeps a 700 px drawing and scrolls sideways inside its own box at that width, so its type stays at its drawn size.

**Layout only for the earlier season.** The sample holds one season of plate appearances. Its earlier season (2033 in the files named
`2-`, `3-` and `9-`) is a stand-in: the first half of the real season relabelled in the snapshot copy, so the numbers are not real
two-season data. The stat lines shown with it belong to different balls. Nothing here says anything about a real 2033.

| File | Shows |
|---|---|
| `1-default-2034-hard-hit-*` | Default season, Hard-hit % (league's top quarter), slider "min 50 batted balls", no league line, plain description |
| `2-earlier-season-2033-standin-hard-hit-*` | One step earlier: the "as of now" note appears |
| `3-scatter-exit-velo-vs-ops-2033-standin-*` | A batted-ball metric against an existing stat, good-zone shading, r sign |
| `4-scatter-barrel-vs-luck-gap-2034-*` | Barrel % against the luck gap (neutral), round ticks with 0 |
| `5-pitchers-hard-hit-allowed-2034-*` | Pitchers: lower is better, shading on the left |
| `6-hitters-xwoba-ticks-2034-*` | xwOBA ticks |
| `7-keyboard-focus-on-stepper-*` | Keyboard focus ring on the stepper (reached with Shift+Tab) |
| `8-failed-request-keeps-2034-with-try-again-*` | A failed request: the shown season stays, focus is on Try again |
| `9-after-try-again-2033-standin-*` | After Try again: the season loaded |
