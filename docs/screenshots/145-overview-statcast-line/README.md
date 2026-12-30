# #145 The Overview's one Statcast line

Real-page screenshots from this branch's app (`../145-statcast-tab/src/serve.py`) on a SNAPSHOT copy of a league database that holds one saved `/atbats` season, with `src/shots.py` (Playwright, Chromium). Never live data. `shots/_measurements.json` has the numbers and the page and console errors (none).

| Shot | What it shows |
|---|---|
| `1-hitter-stats-panel-*`, `1-pitcher-stats-panel-*` | The season's Stats panel with its last row: the words (type, strength of contact, a hitter's results chip) and "See Statcast"; `desktop` at 1240 px, `narrow` in the real 390 px window |
| `2-*-whole-overview-desktop` | The whole Overview: no Statcast panel under Recent form |
| `3-under-50-*`, `3-no-statcast-data-*` | A hitter and a pitcher under 50 batted balls, and a player with no Statcast rows: nothing added, no gap (the panel is 107 px, as before) |
| `4-failed-reply-removed-*` | A reply that fails: the row, held while it was on the way, is removed and the panel is back to 107 px |

**390 px and issue #141.** The page is wider than the viewport at 390 px (scroll width 844) on every page of the app because of the header; it is not caused by this line. The panel is about 466 px wide in that window and nothing overflows inside it (`panelOverflow` 0); the hitter's words wrap onto three lines there, with the link on the right.

**Heights.** The row is as tall as its invisible sizer, which carries the longest real phrase of each kind for the player's side, so it never grows when the words arrive and a window resize leaves no stale height. At 1240 px the hitter's row is 51 px (two lines are held: the longest phrases do not fit on one line of the panel, while the real words usually do, so a blank line can show under it) and the pitcher's 29 px; at the real 390 px window 71 px and 50 px. The page is as tall as before at 1240 px (1635 and 1350 px; the 77 px teaser panel is gone). A test fits every combination of real phrases at 1240 px and 390 px.

**Data caveat.** One league, one real season.
