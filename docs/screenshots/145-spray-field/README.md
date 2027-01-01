# #145 The zone field card: real-page screenshots

Taken from this branch's real app (`src/serve.py`) on a synthetic fixture league (made-up players, made-up locations that lean pull or oppo), with `src/shots.py` (Playwright, Chromium). No real data. `src/axe.py` runs axe-core on the card and the toggle.

| Shot | What it shows |
|---|---|
| `1-field-hitter-right-handed` | A right-handed hitter: 645 balls against each hand |
| `1-field-hitter-left-handed` | A left-handed hitter: Oppo on the left and Pull on the right; the hand with no balls draws neutral and says "No batted balls in this matchup yet" |
| `1-field-hitter-early-season-25-balls` | 14 and 11 balls: cells faded toward the league, none saturated |
| `1-field-pitcher` | A pitcher: Left, Center, Right, one field per batter side |
| `2-toggle-vs-LHP-dims-the-other-field`, `3-toggle-vs-LHP-batted-ball-card` | The toggle: the other field dimmed, the batted-ball card's map and figures limited to that hand, with its one-line note |
| `4-hover-a-cell` | The tooltip: real counts and the league's share |
| `5-whole-page-hitter-desktop` | The whole page |
| `6-early-season-card-vs-all-keeps-its-floor`, `7-early-season-card-vs-RHP-draws-what-it-has` | A 25-ball hitter: the season card keeps its "so far" sentence; vs RHP draws the map and the key from his 11 balls, with no headline |

Desktop at 1240 px (cropped to the card) and the real 390 px viewport. `shots/_measurements.json`: no page or console errors; the card has no overflow at either width (the page itself is 844 px wide at 390 px on every page, issue #141). axe-core: zero critical or serious violations on the card and toggle for a hitter, a pitcher and a 25-ball hitter at both widths.
