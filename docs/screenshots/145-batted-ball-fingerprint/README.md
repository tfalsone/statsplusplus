# #145 Player-page batted-ball card (card 3 of 3): the contact fingerprint, real-page screenshots

Real player page with the card, taken with Playwright (Chromium) against a preview server on a snapshot copy of league data (never live data). The
set is the card-2 set (`../145-batted-ball-card/src/shots.py` takes it; `src/fingerprint_hover.py` here takes the two `2-...-hover-fingerprint-*`
shots: `PREVIEW_URL=... HITTER=<id> PITCHER=<id> python fingerprint_hover.py <out dir>`) re-taken with the fingerprint on the left of the ribbon and gauge.

**The 390 px shots are of the real page at a 390 px viewport, not clipped or restyled.** The player page's overview columns do not stack at that width
and the page is wider than the viewport (issue #141), so the shots show the part of the card the viewport reaches after the page is scrolled sideways.
They do not show the card fitting a 390 px screen. Inside its own panel the card stacks to one column when it is narrower than about 520 px.

**Layout only for the earlier seasons.** The sample holds one real season of plate appearances. The 2033 and 2032 in the sample are stand-ins made in the
snapshot copy (a relabelled half season, and that with the contact-model figures removed). The 2032 stand-in has aggregate rows but no plate
appearances behind them, so `6-` has no fingerprint (no balls to bin); the browser test for a season whose gate failed, which does have balls, checks
that the fingerprint then shows his bubbles and his outline only, with no league shading, no dashed outline and no "Shading" legend line.

Re-taken after review round 1: the map shows the contact model's own bins inside its window (balls outside it are counted in the disclosure as "Balls off the map", 26 of the hitter's 114 and 80 of the pitcher's 360 here, mostly pop-ups over 66 degrees and balls under 50 mph), both outlines hold the densest half of their raw balls by one rule, and the wash is the card's grey-centred red and blue around the league's value per ball. Re-taken after card 2's review round 3 (black or white ribbon labels, the gauge tooltip under the gauge). Before that, round 2 (label contrast, the barrel strip from the ribbon's edge, thin league cells said plainly). Card height on a desktop (1240 px wide window): 382 px for the hitter (the limit asked for is about 480 px).

| File | Shows |
|---|---|
| `1-<hitter or pitcher>-default-*` | The card as it opens, fingerprint at the left. The pitcher's shading is the hitter's flipped: the same region is blue for a pitcher where it is red for a hitter |
| `2-...-hover-ribbon-*`, `2-...-hover-fingerprint-*`, `3-...-hover-gauge-*` | The tooltips (pointer only) |
| `4-...-numbers-open-*` | The disclosure open, with the "Middle half of his balls" row |
| `5-`, `6-`, `7-`, `8-` | Under 50 balls, a season without a contact model, placement on the page, a player with no rows |
