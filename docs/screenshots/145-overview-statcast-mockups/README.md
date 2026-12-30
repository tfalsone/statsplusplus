# #145 Overview tab: the Statcast panel folded into an existing panel (mockups, no wiring)

The owner asked to remove the "Statcast" teaser panel from the player page's Overview tab and fold its data into an existing panel. These are real-page mockups: `src/mockups.py` opens the real player page from `serve.py` on a SNAPSHOT copy of league data (never live data), hides the teaser, fetches the real `/api/player/<pid>/batted-balls` payload and builds each option into the existing panel in the browser. Nothing in the app is changed. Players: a hitter (445 PA, 264 batted balls) and a pitcher (225 balls allowed) of the snapshot league.

## Which panel is "the hitter/pitcher profile"?

No Overview panel is called a profile. The Overview has Ratings, Player Evaluation, Character, the season's Stats, Recent form, Percentile Rankings and Fielding Percentiles. The candidates are the **season's Stats panel** ("2034 Stats", the player's headline line) and **Percentile Rankings** (how he compares with the league). Ratings and Player Evaluation are tools and value, not what he did, so I left them out.

## Options

| Option | Where | What is added | Panel height | Page height (desktop, hitter / pitcher) |
|---|---|---|---|---|
| A | "2034 Stats", under the table | The headline words on one line (type of hitter, strength of contact, results against contact for a hitter) and "See Statcast" | 169 px (hitter), 149 px (pitcher), was 107 px | 1635 / 1350 (today 1635 / 1350: the teaser's 77 px is gone and about the same comes back) |
| B | Top of "Percentile Rankings" | The same words, a one-line bar of his six classes (Barrel red first) and "See Statcast" | 503 / 538 px | 1635 / 1350 |
| C | Top of "Percentile Rankings" | The same words and a small map of his balls | 556 / 612 px | 1674 / 1399 |

Screens (`shots/`): `0-today-*` is the page now; `<option>-<who>-panel-desktop` and `-narrow` are the panel at 1240 px and in the real 390 px window (the page is wider than 390 px on every page, issue #141, so the narrow panel is about 466 px wide, with no overflow inside it); `<option>-<who>-whole-overview-desktop` is the whole Overview. `B-under-50-*` and `B-no-statcast-data-*` are the empty states. `_measurements.json` has the numbers and the page and console errors (none).

## States

- **Under 50 batted balls, or no Statcast rows at all:** nothing is added (shots `B-under-50-*`, `B-no-statcast-data-*`: the panel is exactly today's). The tab itself says "30 batted balls so far. Figures show from 50." or "No Statcast data for this player yet.", and the tab bar link stays where it is. (Today the teaser says "Too few batted balls for a read yet"; I would drop that line, since a link to a page with no figures is noise on the Overview.)
- **A pitcher:** no results chip (there is no verdict against his contact for a pitcher); "Average contact allowed" style words. The bar in B is the balls he allowed.
- **A two-way player:** the Stats and Percentile panels have a hitting and a pitching version that a script toggles. The route answers for his main side only, so the words would be for that side. Left as a known gap (the teaser has the same limit).

## Recommendation: A, in the season's Stats panel

- The words are the part that tells the reader something ("Fly-ball hitter, strong contact, results in line with contact"). The B bar only repeats what the tab's class key shows, and the owner just asked to stop repeating it. C's map is too small to read (84 px wide), adds 40 to 60 px and a payload of dots.
- The Stats panel's heading names the season ("2034 Stats") and has no selectors, so the words agree with the heading. In B the Percentile panel has its own season and level menus; the Statcast words would stay on the newest season while the reader changes the menu, which reads as a mismatch unless the block follows the menu (more wiring).
- It sits at the top of the right column, where the teaser was a screen lower, so the link is easier to find, and the page is no taller than today.

## What A needs (cost: one small PR, about the size of the teaser)

- **Route:** none new. `GET /api/player/<pid>/batted-balls?brief=1` already answers with the headline (type, quality, tone). A also needs the results chip's `kind` and `word` for a hitter; that is one more key in the brief reply (the league's results histogram it needs is already cached per season; no ball is read). B would also need his six class shares (reads his balls: one indexed lookup) and the league's; C the dots (about 18 KB).
- **Template:** remove `_statcast_teaser.html`, `statcast_teaser.js` and the `.sc-teaser` rules; in `player.html`'s hitter and pitcher stats snapshot macros add one empty hidden row (`data-endpoint` as the teaser has now, holding its height while the reply is on the way, as the teaser does) and a small script (`statcast_overview.js`, about 40 lines, `textContent` only) that fills it or removes it. Load `batted_balls.css` for the headline classes (`.bbc-head`, `.bbc-q`, `.bbc-chip`), or move the three rules and the `--bbc-class-barrel` token to a file the player page already loads (B and C need the token for the class colours; A does not).
- **Tests:** the teaser tests become tests of the row (the words, the link, hidden under 50 balls and with no rows, the held height, no layout shift); the brief reply's key set; no teaser element. Docs: the Overview's panel list, the route row.
- **a11y:** the words are real text (the quality phrase's colour is the card's tested 4.5:1 scale); the link is plain text "See Statcast" with an `aria-label` naming the player ("See Statcast for Luke Raley") so a list of links is not a list of identical words; nothing is hover-only. B's bar would be a `role="img"` with the six shares in its label and the class colours (3.7:1 or better against the surface, tested) as non-text contrast.
- **Risk:** the empty row must not make the panel jump when the reply is empty; it holds a one-line height and is removed with no gap when there is nothing to show (same pattern as the teaser, which has a test for it).

## Not done / not checked

- No wiring, no route change, no PR (as asked). The mockups are built in the browser from the real payload with a throwaway script; the real markup, tests and a11y check come with the build.
- One league and one season; no touch, Safari, Firefox or screen-reader testing; the 390 px page overflow is #141.
- B and C are not checked for the Percentile panel's two-way and "vs L / R" states.
