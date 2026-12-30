# #145 Player-page batted-ball card (card 2 of 3): real-page screenshots

Screenshots of the real player page with the card built in, taken with Playwright (Chromium) against a preview server on a snapshot copy of league
data (never live data). `src/shots.py` takes them: `PREVIEW_URL=http://127.0.0.1:<port> python shots.py <output dir>`; `src/serve_preview.py` serves a
checkout's app on a snapshot copy; `src/prep_snapshot.py` adds the layout-only stand-in season.

**The 390 px shots are of the real page at a 390 px viewport, not clipped or restyled.** The player page's two overview columns do not stack at that
width and the page is wider than the viewport (issue #141; `tests/ui_axe_baseline.json` records it for every route). The card's own panel is as wide as
its column (456 px in the sample at a 390 px viewport), so these shots show the part of it the viewport reaches after the page is scrolled sideways to the
card, with whatever the page shows around it. They do not show the card fitting a 390 px screen; that needs the page's layout fixed (#141).

**Layout only for the earlier seasons.** The sample holds one season of plate appearances. The 2033 in the shots named `5-` is the first half of the real
season relabelled in the snapshot copy; the 2032 in `6-` is that with the contact-model figures removed, as the builder leaves a season whose gate failed.
None of those numbers are real data for those years.

Re-taken after review round 3 (black or white ribbon labels, the gauge tooltip under the gauge, a shorter legend). Round 2 brought (labels and the chip at 4.5:1 or more, the barrel strip from the ribbon's left edge, the gauge tooltip above the pointer). Round 1 brought (grey-centred red and blue quality, neutral luck with "produced" and "deserved" on the gauge, barrels on their own row under the ribbon). Desktop card height: 380 px.

| File | Shows |
|---|---|
| `1-<hitter or pitcher>-default-*` | The card as it opens: headline, ribbon, luck gauge, legend, a collapsed "Show the numbers" |
| `2-...-hover-ribbon-*`, `3-...-hover-gauge-*` | The tooltips (pointer only) |
| `4-...-numbers-open-*` | The disclosure open: every exact figure in plain labels |
| `5-hitter-below-fifty-balls-*` | Under 50 batted balls: the count only |
| `6-hitter-season-without-contact-model-*` | A season whose gate failed: a grey ribbon, no gauge or quality phrase |
| `7-placement-desktop.png` | Where it sits: after Recent form, before Percentile Rankings |
| `8-no-rows-*` | A player with no aggregate rows: no card and no error |
