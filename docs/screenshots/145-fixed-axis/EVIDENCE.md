# #145 fixed y axis: what the band looks like on one range, at today's width and a narrower mockup

Shipped in this PR: one y range per player and stat (`axis` on the Recent form reply), the band at ± 1 spread (`BAND_Z = 1.0`).
NOT shipped: the narrower "middle half" band (`BAND_Z = 0.674`). The `MOCKUP-z0674` captures come from a throwaway server
with the constant patched (`src/serve.py PORT 0.674`); they are here only so the owner can decide on narrowing after seeing the
fixed scale.

Data: a copy of one full-season league (never live data). Script: `src/shoot.py`; numbers: `measure.json` (no ids, no names).

## The band's share of the plot (band height over plot height, 1240 px)

"Before" is each window fitted to itself (the axis as on main); "fixed" is this PR's one range.

| case | stat | before, z 1.0 (200 / 100 / 50) | fixed, z 1.0 | before, z 0.674 | fixed, z 0.674 |
|---|---|---|---|---|---|
| hitter 1 | wOBA | .59 / .52 / .38 | .19 / .27 / .38 | .40 / .35 / .26 | .13 / .18 / .26 |
| hitter 2 | wOBA | .46 / .52 / .33 | .17 / .23 / .33 | .31 / .35 / .22 | .11 / .16 / .22 |
| hitter 3 | wOBA | .39 / .37 / .38 | .19 / .27 / .38 | .26 / .25 / .26 | .13 / .18 / .26 |
| pitcher 1 | K% (strong) | .31 / .40 / .28 | .14 / .20 / .28 | .21 / .27 / .19 | .10 / .14 / .19 |
| pitcher 1 | wOBA against (weak) | .45 / .45 / .39 | .19 / .27 / .39 | .30 / .30 / .26 | .13 / .18 / .26 |
| pitcher 2 | K% (strong) | .55 / .38 / .33 | .17 / .24 / .33 | .37 / .25 / .22 | .12 / .16 / .22 |
| pitcher 2 | wOBA against (weak) | .33 / .28 / .33 | .17 / .24 / .33 | .22 / .19 / .23 | .12 / .16 / .23 |

What it shows:
- **Before**, the band's share falls or wanders from 200 to 50 although the band widens in stat units: the axis is fitted to each
  window's line, and the 50 line wanders about three times as far as the 200 line.
- **Fixed**, the share rises from 200 to 50 in every case (about twice as wide at 50 as at 200): the band reads as wider when
  the sample is smaller, as the statistics say. At 50 the share is unchanged (the 50 window's wander sets the range).
- **At 0.674** every share is about two thirds of the ± 1 one. With the fixed axis the band at 200 becomes a thin strip (about
  a tenth to an eighth of the plot) and about a quarter at 50. A narrower band would flag more windows as outside for an average
  player (about half the time by construction, against about a third today): "outside" would mean "unusual for half of players
  with his ratings", not proven over- or under-performance.

## Captures

- `hitter-1-shipped-z1-w{200,100,50}-{desktop,real-390}.png`: the shipped fixed axis.
- `hitter-1-MOCKUP-z0674-w{200,100,50}-{desktop,real-390}.png`: the same with the narrower band (mockup).
- `hitter-1-before-auto-axis-w{200,100,50}-desktop.png`: the axis as on main.
- `pitcher-1-k-pct-*` (strong) and `pitcher-1-woba-against-*` (weak, lighter and dashed): shipped and mockup, both widths.

`real-390` is the real page in a 390 px window, which overflows to about 828 px on every route (known issue #141); the capture is
the panel as laid out there.
