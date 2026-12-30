# #145 Batted-ball card: three radial mockups of the map (no production change)

The owner asked for a radial chart like Baseball Savant's "Exit Velocity & Launch Angle Breakdown" instead of the card's grid map. These
mockups swap the grid map for one of three radial versions inside the real, merged card on the real player page. The headline, ribbon, luck
gauge and "Show the numbers" are kept. Nothing in the app is changed: `src/serve_radial.py` serves this checkout's app and swaps the map's
drawing at serve time. It adds the balls, the zones and one numbers row to the route's reply in that process only.

**How the shots were taken.** `src/serve_radial.py` runs on a snapshot copy of league data (never live data). The variant is picked with the
`bbv` cookie (R1, R2 or R3). `src/radial_shots.py` takes the shots with Playwright (Chromium). Both scripts take the address, players and
seasons as environment settings; their docstrings give the usage.

**The 390 px shots** are the real page at a 390 px viewport, not clipped or restyled. The player page does not stack its columns at that width
and the page is wider than the viewport (issue #141). The shots show what the viewport reaches after scrolling to the card; they do not show
the card fitting.

**Layout-only seasons.** The sample holds one real season of plate appearances. The second season (`4-`, under 50 balls) is the real season's
first half relabelled. The season whose contact model failed (`5-`) has aggregate rows but no plate appearances, so its dots are borrowed
from the relabelled season, and the chart says so ("layout-only: … balls"). None of those numbers are real data for those years.

## How to read the chart

The chart follows Savant's layout:
- The batter is at the centre on the left, shown as a small home-plate mark.
- The angle is launch angle: up is in the air, the middle line is 0 degrees, down is into the ground.
- The radius is exit velocity: 0 at the centre, 120 mph at the rim.
- The lowest bin of the contact model holds every ball under 45 mph, which gives Savant's soft inner disc.
- Thin guide lines sit at 0 and 45 degrees.
- The only words on the chart are "in the air", "on the ground" and "120 mph". There are no degree numbers; the numbers are in the hover
  and in "Show the numbers".
- The league's zones come from the cached contact model's own bins (5 mph by 6 degrees), drawn as polar wedges.

## The three versions

| | R1 Savant-faithful | R2 density | R3 hybrid |
|---|---|---|---|
| What is drawn | One dot per ball, coloured by what it became (single orange, double purple, triple amber, home run magenta, out grey, sacrifice fly brown), over the league's damage zones (one teal, stronger = more damage than an average ball), with a gold barrel outline | His balls binned on the model's wedges: teal where his share is above the league's, grey where it is below, no dots. Plus the gold barrel outline and a dashed line around the league's densest half | R1's zones and small see-through outcome dots, a solid line around the densest half of his balls, and a dotted arc at the league's middle exit velocity |
| What a first-time GM sees in 3 seconds | Where his hits went (the magenta home runs sit in the barrel zone) and where his outs piled up. It reads like Savant | A speckle of teal and grey wedges; you have to read the legend to understand it | Busy: dots, two outlines and an arc compete with each other |
| 100 balls (`1-hitter`, 114) | Clear | Mostly 0 or 1 ball per wedge, so it is noise | Clear, but a little busy |
| 600 balls (`1-hitter-many-balls`, 552) | Dense in the line-drive band, but each outcome is still visible. Dots shrink to 2.2 units with slight transparency above 200 balls | At its best: it shows the shape and does not overplot | Dots fade into a haze, so the outline carries the chart |
| Pitcher (balls allowed) | Same chart, no colour flip: teal is the contact that does the most damage for both a hitter and a pitcher | Same | Same |
| Hover | Dot: "Double allowed: 93 mph at 24 degrees, Aug 13." Wedge under the dots: the league's share and value there | Wedge: "50 to 55 mph, -54 to -48 degrees: 1 of his balls (0.9%); the league puts 0.3% here." | Dot as R1; arc: the league's and his middle exit velocity |
| Legend | Outcome colours once, beside the chart (only the outcomes he has), plus one sentence under the card | Three swatches beside the chart, plus one sentence | Outcome colours once, plus one longer sentence |
| Season whose model failed (`5-`) | Dots only, no zones | Wedges shaded by his own share | Dots and his outline |
| Desktop card height | 457 px (hitter), 474 px (pitcher) | 457 / 474 px | 474 / 474 px |

Under 50 balls (`all-4-`) and no rows (`all-6-`) look the same in every version, because there is no map.

The text summary (`role="img"`) for every version is "Where 114 balls he hit landed, by exit velocity and launch angle: 31 singles, 9
doubles, …", followed by his and the league's middle exit velocity. "Show the numbers" gains a "What the balls became" row (outcome counts).

## Recommendation: R1

- It is the chart Thomas pointed to, and a GM reads it in seconds.
- It is the only version that shows results. With the teal damage zones under the dots, it explains the luck gauge: grey outs inside the
  strong teal are bad luck, and orange singles in the pale zones are good luck. That makes the card's three questions connect, not compete:
  - what kind of contact (the ribbon);
  - how good it is (the headline and the map's teal);
  - whether it is luck (the gauge, with the map showing why).
- Keep R2 as the fallback above about 700 balls, which happens for a full-season workhorse pitcher (723 in the sample). Alternatively, shrink
  the dots further there.
- Drop R3, because it puts too many layers on a 250-unit chart.
- Remove the grid map's "middle half" outline and the old red-and-blue wash, which the radial replaces.

## The card's colour language, said once

- **The ribbon and the headline judge:** red is better than the league and blue is worse, flipped for a pitcher.
- **The map does not judge.** Its dots are categorical (what happened). Its teal means "contact that does damage" and is the same for a
  hitter and a pitcher, so the red/blue flip problem of the grid map is gone.
- **Gold means barrels** on both the ribbon and the map.

The outcome colours should **not** replace the ribbon's tint. They answer a different question: what happened to each ball, against how good
the contact was. Three colour clashes need care before building:
- A triple's amber sits near the barrel gold. Triples are about 0.5% of balls; an amber fill with a dark stroke against a gold *outline*
  works, but it is close.
- A single's orange and a home run's magenta sit near the ribbon's "better" red.
- The outcome colours are new fixed data-viz colours, so the card's CSS allow-list and contrast checks need them added.

## Payload and cost (measured on the sample, loopback, warm model, median of 4)

Each ball is `[exit velocity, launch angle, outcome, date]`, about 23 bytes of JSON.

| Player | Balls | Ball list | League zones (all 332 model bins) | Route time |
|---|---|---|---|---|
| Hitter | 114 | 2.6 KB | 5.0 KB | 22 ms |
| Hitter | 552 | 12.8 KB | 5.0 KB | 28 ms |
| Pitcher | 360 | 8.3 KB | 5.0 KB | 26 ms |
| Pitcher | 723 | 16.6 KB | 5.0 KB | 32 ms |

- Sending integer exit velocity and a day-of-season number instead of the date string cuts the ball list to about 15 bytes a ball.
- The grid map it replaces is about 3.9 KB.
- His balls come from the same indexed lookup the card already makes for the ribbon tint (adding the result, sacrifice flag and date
  columns).
- The zones, barrels and league median come from the cached contact model (`bin_counts`, `bin_value`), so they add no query.
- R2 needs only his binned counts (about 1 to 2 KB), not every ball.

**Cost to build R1:**
- Data: about a day. `_his_balls` would return the result and date, and the zones cover every bin instead of the grid's window.
- Drawing and tooltips: about a day.
- Tests, screenshots and docs: about a day.
- One open decision: whether to keep the over-700 fallback.
