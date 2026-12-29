# #145 Recent form for pitchers: findings, proposal and mockups

Findings and mockups only. No production code is changed, nothing is wired, no PR. Branch `wf/145-pitcher-form-mockups`, cut from origin/main af89323 (PR #177).
All numbers come from a snapshot copy of one league database (never live data) with one full regular season of `/atbats` (202,868 regular-season PAs against pitchers). Reproduce with the scripts in `src/` (see the end).

## 1. Reproduction: why a starter cannot select any window

Garrett Crochet, pid 48899, role 11: 671 batters faced (BF), 163 IP, 28 starts on 28 game days (stored line: 671 BF, 163.0 IP, 489 outs; our BF count matches it exactly).
`recent_form(conn, league_dir, 48899)` returns:

| window | points (game days a window ends on) | available | reason shown |
|---|---|---|---|
| 25 | 27 | no | needs about 72 more BF |
| 50 | 26 | no | needs about 96 more BF |
| 100 | 24 | no | needs about 144 more BF |
| 200 | 21 | no | needs about 216 more BF |

`default_window` is 25 (the smallest, because none is available), and 25 is itself greyed in the menu. The panel opens on a 25-BF window ("`.515 now`, Too few to call hot or cold") with a noisy 27-point line. Screenshots: `starter-before-*.png`.

Hypothesis confirmed. PR #177 gives one point per game day and offers a window from 30 points. A starter pitches about once in five days and faces a median 22.4 BF per start, so 28 starts is at most 28 points, and subtracting the days spent filling the window leaves 21 to 27. Even the smallest window misses 30. The reason text is also misleading: "72 more BF" is about three more starts, not a quick fix.

Points per window, same rule, other players in the same sample:

| player | BF / game days | 25 | 50 | 100 | 200 |
|---|---|---|---|---|---|
| Crochet (SP) | 671 / 28 | 27 no | 26 no | 24 no | 21 no |
| SP with 800 BF (pid 47641) | 800 / 32 | 32 yes | 30 yes | 28 no | 25 no |
| RP (pid 622) | 283 / 33 | 32 yes | 30 yes | 22 no | 8 no |
| RP (pid 19333) | 273 / 54 | 51 yes | 47 yes | 38 yes | 21 no |
| hitter, 641 PA / 143 days | | 137 yes | 132 yes | 121 yes | 98 yes |

Share of players with the window offered today (30 points), of those with at least 25 BF or PA:

| group | n | 25 | 50 | 100 | 200 |
|---|---|---|---|---|---|
| starters (role 11) | 232 | 111 (48%) | 72 (31%) | 24 (10%) | 7 (3%) |
| relievers (role 12) | 291 | 191 (66%) | 171 (59%) | 110 (38%) | 27 (9%) |
| closers (role 13) | 31 | 27 | 27 | 24 | 7 |
| hitters | 586 | 481 (82%) | 454 (77%) | 397 (68%) | 330 (56%) |

A median starter has 641 BF over about 29 starts, so the one-per-game-day rule fits hitters (4 PA a game, a point every game) and fails starters (22 BF a game, a point every five days). Relievers are in between: 6.1 BF per appearance, so a 100-BF window needs many appearances to fill.

Side and wording checks (`recent_form._side`): roles 11, 12 and 13 are pitchers and everyone else is a batter. In the sample 1,076 of 203,944 PAs (0.5%) were against a pitcher with role 0 (3 position players pitching). Those players get the batter panel only, so those innings are invisible. That is acceptable and needs no change. A starter's own batting PAs (if the league has no DH) are likewise not shown on the pitcher panel. The unit is `BF` in the title ("200 BF Rolling wOBA") with the tooltip "BF = batters faced"; the owner's heading uses "PAs", so "BF" is the pitcher form of the same wording.

The stalk problem: with x = date and one point per BF, a start's 22 points share one x and draw as a vertical stalk (that is why PR #177 collapsed hitters to one point per day). For a starter the collapse then leaves only about 28 points. Option (a) removes the stalk without removing the points by making x the BF ordinal: consecutive BF are one step apart, so no two points share an x.

## 2. Design options (before and after screenshots, desktop and exactly 390 px)

Pages are in `mockups/` (open from disk; they use the app's `style.css` and the production panel markup). The prototype JS/CSS are copies in `src/proto/` with a few marked `PROTOTYPE` edits. Screenshots are `starter-*`, `reliever-*`, `reliever-short-*` in this folder.

| | (a) per BF, x = BF ordinal | (b) per appearance, x = date | (c) = (a) plus appearance ticks |
|---|---|---|---|
| points, starter 200 BF | 140 (thinned from 472) | 21 | 140 |
| availability rule | total BF >= window + 30 | >= 15 appearances with a full window | same as (a) |
| Crochet windows offered | 25, 50, 100, 200 | 25, 50, 100, 200 | 25, 50, 100, 200 |
| default window | 200 | 200 (21 dots) | 200 |
| RP pid 622 (283 BF), offered; default | 25, 50, 100, 200; 200 (84 points) | 25, 50, 100 (200 has 8 appearances); 100 (22 dots) | same as (a) |
| starters offered 25 / 50 / 100 / 200 (of 232) | 218 / 207 / 194 / 171 | 176 / 173 / 165 / 150 | same as (a) |
| relievers offered 25 / 50 / 100 / 200 (of 291) | 271 / 256 / 235 / 166 | 242 / 233 / 212 / 106 | same as (a) |
| reads as | a smooth line, the same look as a hitter's | a coarse line of dots, gaps where he did not pitch | (a) plus 28 small ticks for 28 starts |
| tooltip | value, date of the last BF, `BF 264-463` | value, appearance date, BF range | same as (a) |
| cost | s | s | m (extra drawing, dense at 390 px) |

Why (a) over (b): a starter's line in (b) has 21 to 28 dots and the "window of 200 BF" is drawn only once per start, so the user sees 5-day steps and any injury gap as a long straight segment (see `starter-b-hover-desktop.png`). In (a) each step is one batter, so the line reads like the hitter panel and shows when inside a start the run began. (a) also offers more windows to more pitchers (194 vs 165 starters can pick 100).
Why not (c): the ticks answer "which starts are these", which the hover already answers with a date. At 390 px, 28 ticks under 140 points add clutter for little (`starter-c-*-narrow.png`). They are a cheap later add-on, not a launch need.

The x axis rule differs from hitters on purpose: hitters stay on the date with one point per game day (PR #177: they play almost daily, so date and ordinal agree and the day gaps are real information). Pitchers use BF ordinal because 22 BF share a date. The two rules can be unified later by moving hitters to PA ordinal, but that changes a shipped panel and is out of scope here. No x labels in either (owner decision); the hover shows the date.

For a reliever (1 to 4 BF per appearance, median 6.1) both rules coincide at the small end: (a) gives 1 point per BF, which is also about one per appearance, and (b) gives 33 to 54 dots. (a) works for both with a single rule. Windows: a reliever with 273 BF sees all four windows under (a) (273 >= 230).

Default window under (a): the longest offered window (200 for Crochet), the same rule as today. A pitcher with under 55 BF is offered 25 only.

## 3. Pitcher stats

League-internal throughout: wOBA weights and the contact model are the league's own (as in production); nothing external. Results are from 279 pitchers with 300 or more BF (165 starters, 114 relievers), cut into non-overlapping 100-BF windows (the brief said about 80; all 279 were used).

### What is derivable from the plate_appearances columns

| stat | derivable | how | note |
|---|---|---|---|
| wOBA against | yes | result codes and league weights | as the batter panel does, walks include intentional ones |
| xwOBA against | yes | existing contact model | |
| K%, BB%, K-BB% | yes | result codes | per BF |
| HR% (HR per BF) | yes | result 9 | |
| HR per fly ball | yes | fly ball = launch angle 25 degrees or more among balls in play | 95.7% of home runs have 25 degrees or more; league 12.6% |
| GB% | yes | ground ball = launch angle under 10 degrees among balls in play | 99.6% of result-4 outs are under 10 degrees, 99.7% of result-5 outs are 10 or more; correlation with the stored ground-ball share per pitcher 0.86 |
| hard-hit % allowed | yes | exit velocity 95 mph or more among balls in play (a convention, not tuned) | league 28.5% |
| FIP | yes | needs innings: derived from `outs` (below); constant from the league's own totals | |
| SIERA | no | see below | |
| OPS against | yes | | redundant with wOBA |

Base state, runs and strikes are not usable: the table stores only the outs before each PA, not base state or runs scored by the pitcher, so runs allowed, ERA and "inherited runners" cannot be derived per window. (`balls`, `strikes`, base state and `rbi` are in the API response but the stored table does not keep them.)

### Outs and FIP accuracy

Outs recorded per PA: group a half-inning's PAs by (game, inning, batting team), order by outs before the PA, and give the gap to the next group's outs (3 for the last group, unless it is the game's last half-inning and ended on a non-out PA) to the last out-type PA in the group (any PA if none). This counts double plays, caught stealing and pickoffs, and does not count a batter who reached on a fielder's choice or error as an out. Against the stored pitching lines for 522 pitchers whose BF matched exactly:

| measure | result |
|---|---|
| BF total, ours vs stored | 201,340 vs 201,340, exact for all 522 |
| outs total, derived vs stored | 139,214 vs 139,991 (0.55% low) |
| per-pitcher error | mean absolute 2.0 outs (0.7 IP), maximum 15 outs; 168 exact, 423 within 3 outs |
| correlation with stored outs | 0.9999 |
| naive "outs = strikeouts + ground and air outs" | 136,350 total (2.6% low), mean absolute error 7.1 outs per pitcher; double plays and runner outs are missing, so not good enough |

Where it misses: the game's final half-inning when the game ended early, and a pitching change between PAs with equal outs (the out can land on the neighbouring pitcher). About 0.4% of innings in a full season.

FIP constant: league ERA from the stored pitching lines (earned runs times 27 over outs, 4.42 in this sample) minus the league's raw FIP (from the same PAs and derived outs, 1.11) gives cFIP 3.31. This is the standard definition, so the stat is FIP. Two variants:

| variant | formula | season correlation with stored ERA (372 pitchers, 150+ outs) |
|---|---|---|
| FIP, derived outs | (13 HR + 3 (BB+HBP) - 2 K) / IP + cFIP | 0.729 |
| FIP from the stored counts (benchmark) | same, stored HR/BB/HBP/K/outs | 0.731 |
| per-BF scaled FIP (no innings: league outs per BF 0.691 in place of the window's own) | | 0.710 |
| wOBA against (season) | | 0.876 |
| xwOBA against (season) | | 0.666 |
| K-BB% | | -0.440 |

Derived-outs FIP differs from the benchmark by 0.011 runs on average. The per-BF variant tracks it within 0.02 in correlation, so it is a valid fallback where outs are suspect, but derived outs are accurate enough, so use FIP proper. Intentional walks are in BB (no flag), as in the batter stats.

### SIERA: do not offer

SIERA is a regression fitted on MLB data (coefficients on K, BB and net ground balls and their interactions). The project's rule is league-internal only. I tried a league-internal fit: weighted least squares of ER per 27 outs on the SIERA terms (K/BF, BB/BF, net GB/BF, squares and interactions, plus HR/BF), fitted on 180 pitchers (even ids) and scored on 192 (odd ids):

| predictor of season ERA | holdout R-squared |
|---|---|
| wOBA against (refit linear) | 0.764 |
| FIP (as is) | 0.494 |
| FIP (refit linear) | 0.495 |
| league-internal SIERA-style fit (11 terms) | 0.437 |
| K, BB, net GB only | 0.164 |
| the project's published-coefficient SIERA (existing `siera()`, stored GB/FB) | 0.095 |

The fit does not beat FIP out of sample and needs more parameters, so SIERA fails the holdout. Recommendation: do not offer it. (The existing player-page SIERA keeps its published coefficients; this panel should not show a second, different SIERA.)

### Stability at 100 BF (279 pitchers)

Three correlations per stat, over non-overlapping 100-BF windows: with wOBA against in the same window (does it describe results), with wOBA against in the next window (does it predict), and with itself in the next window (does it persist, so it is signal rather than noise). All pitchers; starters and relievers are in `pitcher_analysis.json` and agree (relievers lower).

| stat | r, same-window wOBA | r, next-window wOBA | r with itself next window |
|---|---|---|---|
| wOBA against | 1.00 | 0.17 | 0.17 |
| xwOBA against | 0.71 | 0.15 | 0.20 |
| OPS against | 1.00 (0.997) | 0.16 | 0.16 |
| FIP | 0.75 | 0.16 | 0.19 |
| FIP, per-BF variant | 0.73 | 0.16 | 0.19 |
| K% | -0.41 | -0.21 | 0.46 |
| K-BB% | -0.44 | -0.21 | 0.40 |
| BB% | 0.23 | 0.09 | 0.28 |
| GB% | -0.22 | -0.01 | 0.15 |
| HR% | 0.59 | 0.06 | 0.12 |
| HR per fly ball | 0.55 | 0.04 | 0.09 |
| hard-hit % allowed | 0.26 | -0.03 | 0.01 |

Reading: a 100-BF window of wOBA against is mostly luck (0.17 next window). K% and K-BB% are the only stats that both persist (0.46, 0.40) and predict next-window results better than the result stat itself (-0.21 vs 0.17). xwOBA persists a little more than wOBA (0.20 vs 0.17). HR%, HR per fly ball and hard-hit % are noise at this size (0.01 to 0.12 persistence, about 0 prediction); FIP already contains the home runs. OPS adds nothing to wOBA (0.997 same-window). GB% persists weakly (0.15) and does not predict wOBA, so it is a style description, not a form signal.

Spread at 100 BF (mean, standard deviation across windows): wOBA .320 and .056, xwOBA .321 and .040, FIP 4.36 and 1.32, K% 22.5 and 5.8, BB% 8.3 and 3.4, K-BB% 14.3 and 7.1, GB% 42.1 and 6.6. The existing hot/cold margin for batters is about 0.6 standard deviations of the stat at 100 PA (wOBA .035 of .056). For the pitcher menu the provisional margins at 100 BF are wOBA .035, xwOBA .025, FIP 0.8, K-BB% 4.5, K% 3.5, BB% 2.0, GB% 4.0 (they narrow with the square root of the window, as today). These are a starting rule of thumb to confirm with the owner, not fitted values.

### Recommended pitcher menu

Direction is for the pitcher. Labels use the real names; "against" is on the two result stats only. Groups follow the existing panel.

| group | stat | one-line description | better |
|---|---|---|---|
| Results | wOBA against | How much each batter he faced was worth to his team. | lower |
| Expected | xwOBA against | The same, but each ball in play is valued by how hard and at what angle it was hit. | lower |
| Expected | FIP | Runs per 9 innings he should have allowed, judged only by strikeouts, walks, hit batters and home runs. | lower |
| Strikeouts and walks | K-BB% | Share of batters faced that strike out, minus the share that walk. | higher |
| Strikeouts and walks | K% | Share of batters faced that strike out. | higher |
| Strikeouts and walks | BB% | Share of batters faced that walk. | lower |
| Contact | GB% | Share of balls in play hit on the ground. | higher |

Drop: OPS against (0.997 with wOBA), HR% and HR per fly ball (noise, and in FIP), hard-hit % allowed (no persistence), SIERA (fails the holdout). FIP is hidden, not greyed, in a league with no stored pitching lines or no calibrated league ERA, as xwOBA is today. The panel menu with 7 cards is tall (about 700 px on desktop, `starter-a-stat-menu-desktop.png`); at 390 px it scrolls. If that is too long, GB% is the first card to cut (weakest evidence) and K% could be folded into K-BB%.

## 4. Mockups

`mockups/<player>-<option>.html` with screenshots `<player>-<option>-<state>-<desktop|narrow>.png` (narrow is exactly 390 px wide, asserted when written). Player: `starter` (pid 48899), `reliever` (pid 19333, 273 BF), `reliever-short` (pid 622, 283 BF). Option: `before` (production today), `a`, `b`, `c`. State: `default`, `hover`, `window-menu`, `stat-menu`, `fip-hover`. The stat cards and sparklines are in `starter-a-stat-menu-*` and `reliever-a-stat-menu-*`. Colour follows the panel (red better, blue worse, flipped for a pitcher: a low wOBA against is red).

## 5. Needs-human paths and implementation plan

Paths touched by an implementation: `src/statsplusplus/data/recent_form.py`, `src/statsplusplus/rolling_stats.py`, `src/statsplusplus/data/plate_appearance_reader.py`, `web/static/recent_form.js`, `web/static/recent_form.css`, tests, `docs/` and `CHANGELOG`. None is a needs_human path: no `db.py` change (the existing `ix_plate_appearances_game` index serves the outs read: 28 games, 2,058 PAs in 60 ms for a starter), no `constants.py`, no workflow, no stored-value change. FIP's constant is read from the stored pitching lines at request time (a cached aggregate, like the league mix).

Slices, each green on its own:

| slice | content | size |
|---|---|---|
| 1 | Pitcher windows and axis: availability total BF >= window + 30 for pitchers, one point per BF thinned to 140, `x: "bf"` in the payload, the chart positions by `pa` when `x == "bf"`, reason text "needs N more BF", tests for starters and relievers, hitters unchanged | about 250 lines |
| 2 | Pitcher stats: `k_minus_bb`, `gb_pct`, `fip` in `rolling_stats`; derived outs (`plate_appearance_reader.load_pitcher_outs`, reading the pitcher's games); league ERA and cFIP; per-side stat menu and descriptions; provisional hot/cold margins; tests with a fixed outs fixture and an accuracy test against the stored lines | about 380 lines |
| 3 | UI and docs: "against" labels, FIP's two-decimal format, pitcher menu groups, `scripts/ui_check.py` coverage for a starter and a reliever, `client_reference.md` and changelog | about 200 lines |

Decisions for the owner: (1) option (a) for the axis; (2) the 7-stat menu, in particular whether to keep GB%; (3) "BF" or "batters faced" in the heading; (4) whether to offer the hitters the same BF-style ordinal axis later.

## Reproduce

Scripts in `src/` (all read a snapshot copy, never live data): `analyze.py SNAPSHOT_LEAGUE_DIR OUT_DIR` (every number above, written to `pitcher_analysis.json`), `extras.py SNAPSHOT_LEAGUE_DIR`, `proto_payload.py SNAPSHOT_LEAGUE_DIR OUT_DIR PID...` then `render.py PAYLOAD_DIR docs/screenshots/145-pitcher-form` with a Python that has Playwright. The snapshot is a sqlite backup copy of a league database (including the ingested `/atbats` sample).
