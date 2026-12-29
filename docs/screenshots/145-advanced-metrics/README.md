# #145 Advanced tab: batted-ball metrics and the season stepper (real page)

Screenshots of the wired page (placement C, the stepper above the chart), desktop and exactly 390 px wide, taken with Playwright
(Chromium) against a preview server on a snapshot copy of a league (never live data). `src/` holds the scripts that took them.

**Layout only for the earlier season.** The sample league holds one season of plate appearances. Its previous season (2033 in the
files named `2-...` and `3-...`) is a stand-in: the first half of the real season relabelled as 2033 in the snapshot copy, so the
numbers are not real two-season data. The stat lines (OPS and so on) shown with it are the snapshot's own 2033 stat line, which belongs
to different balls. Nothing here says anything about a real 2033.

At 390 px the page itself is 844 px wide (a known overflow on every route, recorded in `tests/ui_axe_baseline.json`), so the narrow
shots clip the Advanced panel to 374 px with injected CSS. The chart's own scaling at that width is unchanged by this PR.

| File | Shows |
|---|---|
| `1-default-2034-hard-hit-*` | Default season, Hard-hit %, slider "min 50 batted balls", no league line, plain description |
| `2-season-2033-standin-hard-hit-*` | One step earlier (stand-in season) |
| `3-scatter-exit-velo-vs-ops-2033-standin-*` | A batted-ball metric against an existing stat, good-zone shading, r sign |
| `4-scatter-barrel-vs-gap-2034-*` | Barrel % against the wOBA minus xwOBA gap (neutral) |
| `5-pitchers-hard-hit-allowed-2034-*` | Pitchers: lower is better, shading on the left |
| `6-hitters-xwoba-ticks-2034-*` | xwOBA ticks in three decimals |
| `7-focus-on-stepper-*` | Keyboard focus ring on the stepper |
| `8-error-keeps-2034-with-try-again-*` | A failed request: the shown season stays and Try again appears |
