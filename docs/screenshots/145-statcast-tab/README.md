# #145 The Statcast tab: real-page screenshots

Taken from this branch's real app (`src/serve.py`) on a snapshot copy of a league database that holds one saved `/atbats` season, with `src/shots.py` (Playwright, Chromium). Never live data. Prints the page and card widths and any page or console errors: none.

| Shot | What it shows |
|---|---|
| `1-statcast-hitter`, `-pitcher`, `-hitter-over-500-balls`, `-hitter-under-100-balls`, `-pitcher-over-700-balls-as-bins` | The tab: headline, six-class map with a dot per ball (counts per bin over 700), and in the column beside it the hitter's results gauge (none for a pitcher), the class key with the league's ticks, the result key, the legend and Show the numbers. There is no contact ribbon and no barrels strip (trimmed, Session 163) |
| `2-statcast-whole-page-hitter-desktop` | The whole page: header, tab bar with Statcast current, the card |
| `3-key-outs-hidden`, `4-key-only-home-runs`, `5-key-show-all` | The result key: one result deselected, only one selected, everything reselected |
| `6-bins-outs-hidden` | Over 700 balls: bins shaded by the selected results only |
| `7-hover-dot`, `8-hover-class-key`, `9-numbers-open` | Hover tooltips and "Show the numbers" |
| `10-player-page-*-teaser` | The player page after the move: Recent form and the one-line teaser |

Shots 1 to 6 and 10 exist at 1240 px (`-desktop`, cropped to the card except 2 and 10) and at the real 390 px viewport (`-narrow`); 7, 8 and 9 (hover tooltips and the open disclosure) and 2 exist at 1240 px only.

**390 px and issue #141.** The page is wider than the viewport at 390 px (scroll width 844) on every page of the app, because of the header; it is not caused by this tab. The card fits inside its own column (`cardOverflow` 0 in every case). The tab bar is 342 px wide, inside the 390 px window, with 576 px of tabs in it: it scrolls inside itself, and the current tab (Statcast) is centred in the bar (`scrollLeft` 137); at 1240 px the bar is 1192 px and nothing overflows. The numbers are in `shots/_measurements.json`. The narrow shots are the real page, not clipped.

**Data caveat.** The snapshot's earlier season is the real season's first half relabelled, so only the newest season is real data.

**Card height (trim, Session 163).** At 1240 px the card is 713 px tall for a hitter and a pitcher (was 854 and 820 px); at the real 390 px it is 956 to 1076 px (was 1063 to 1176 px). The map is about 610 px of the desktop height. A pitcher's column (class key, result key, legend, numbers: no gauge) is about 283 px tall beside it, so it leaves about 330 px of empty space beside the map; a hitter's column is about 408 px. Numbers: `shots/_measurements.json`.
