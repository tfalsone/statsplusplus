# #145: "Expected from his ratings" on the Recent form chart (investigation and mockups)

Investigation and mockups only. No production code, route, table or PR. Everything here reads **snapshot copies** of two leagues
(sqlite backup API, source opened read-only; the app was served on a copy). League A rates on a 1-100 scale, league B on 20-80;
each has one full regular season of ingested at-bats (League A: 313k regular-season plate appearances, 643 batters; League B: 179k).
Rates below are fractions (`.0535` is 5.35 points of K%).

## The answer in six lines

1. **Ratings predict the repeatable part of most panel stats well.** Out of sample, on held-out players, ratings explain 0.45 to 0.69 of the spread in
   hitters' wOBA, 0.65 to 0.80 of xwOBA, 0.72 to 0.84 of K% and BB%. For pitchers K% (0.74 to 0.76), K-BB% (0.65 to 0.66) and BB% (0.46 to 0.55) are good,
   wOBA against (0.24 to 0.34), xwOBA against (0.31 to 0.44) and FIP (0.35 to 0.40) are weak.
2. **The honest band is wide.** Sampling noise alone moves a 100-PA wOBA by about 0.05 to 0.065 (1 spread). The ratings only move the centre by about
   0.04. So the band says "nothing unusual" most of the time, and the useful signal is the centre line and the rare excursion.
3. **The noise must be counted per game, not per plate appearance.** Counting each PA as an independent draw makes the band too narrow: ±1 spread then covers
   only 56 to 60% of real rolling values. Counting each game's PAs as one draw (they share the opposing pitcher and park) gives 68%, 80% and 90% at ±1, ±1.28
   and ±1.64 spread, on both leagues, at every window.
4. **A flat line at the player's current ratings is enough.** Ratings move very little within a season (RMS change in expected wOBA 0.006 to 0.008, against a
   window spread of 0.05 to 0.065). Stepping the line with monthly rating snapshots does not predict the rolling values better.
5. **Recommend E1** (soft neutral band, thin centre line, small "Ratings" label at the right edge), default on, with a "Hide" button. Hide the band under a 50-PA window, as the
   verdict already is.
6. **Stats that get it:** hitters wOBA, xwOBA, OPS, K%, BB%; pitchers K%, BB%, K-BB%. Not: pitcher wOBA against, xwOBA against, FIP (gated off by the league's own fit; see Q2).

## Q1. What ratings -> stat mappings already exist

| Stat | Existing mapping | Kind |
|---|---|---|
| Hitter wOBA | `tool_woba_fit` (`calibrate.py`, `composite.project_woba_hitter`; stored per player as `ratings.proj_woba`): linear in contact, gap, power, eye, refit by every calibration on the league's MLB hitters (PA >= 300) | league-calibrated, exact |
| Hitter OPS, K%, BB%, HR rate | none. `web/percentiles.py` `HITTER_TAG_MAP` only pairs a stat with one rating to flag hot/cold by percentile; no value mapping | none (heuristic tags) |
| Hitter BABIP | `percentiles._babip_expected`: BABIP rating or a fixed `.2276 + .001178 contact + .000228 speed` from 1,311 historical player-seasons | heuristic, fixed constants |
| Pitcher K%, BB%, HR%, BABIP, FIP-style | `evaluation/pitcher_runs.py`: per-league rate fits (weights = BF, season fixed effects, a term stays only if its sign is stable and pooled |t| > 2) feeding `xruns9` | league-calibrated, exact, but built for WAR; rates not exposed per player |
| Pitcher wOBA against, K-BB%, xwOBA | none | none |

`tool_woba_fit` applied as it stands (no refit) against the observed season wOBA: league A r 0.82, R-squared 0.67 against the league-mean floor, bias +0.0004 (a
cross-validated refit with strikeout rating added gets 0.69). League B r 0.67, R-squared 0.41, bias +0.007 (refit 0.45). So the stored fit is usable for wOBA as is;
the other stats need a small per-league fit of the same kind (weighted least squares, 1 to 5 ratings, below).

## Q2. How well do ratings predict each stat (out of sample)

5-fold by player (a player is never in his own fit); weighted least squares, weights 1 / (sampling variance + residual talent variance); hitters >= 300 PA,
pitchers >= 200 BF. "Floor" is the league mean from the training folds. "Repeatable share" is the split-half reliability of the season rate (odd games against even games, Spearman-Brown), the most any
ratings model can explain. Ratings used: hitters contact, gap, power, eye, strikeout-avoidance (wOBA, xwOBA, OPS), the one matching rating for K%, BB%, HR%;
pitchers stuff, movement, control. Adding speed, BABIP and pitcher stamina and role changed R-squared by under 0.02 in most rows. Exceptions: hitter xwOBA, where strikeout avoidance matters (0.55 to 0.65 in league B, so it is in the set), and HR rates (up to +0.04).

See `results/league-a_predict.json`, `results/league-b_predict.json` for every row, set and decile. Tables (core set):

Tables are fractions; `k`, `bb`, `hr`, `kbb` are shares of PA (BF), `fipc` is FIP's core per batter faced.

### League A: season 2034, ratings scale 1-100

| side | stat | players | league mean | SD between players | ratings R2 (out of sample) | r | slope | RMSE model / floor | repeatable share (split-half) | residual talent SD |
|---|---|---|---|---|---|---|---|---|---|---|
| batter | woba | 403 | 0.3267 | 0.0476 | 0.69 | 0.81 | 0.99 | 0.0266 / 0.0477 | 0.68 | 0.0104 |
| batter | xwoba | 403 | 0.3257 | 0.0409 | 0.80 | 0.88 | 0.99 | 0.0185 / 0.0410 | 0.82 | 0.0086 |
| batter | ops | 403 | 0.7564 | 0.1205 | 0.68 | 0.81 | 0.99 | 0.0678 / 0.1207 | 0.68 | 0.0266 |
| batter | k | 403 | 0.2224 | 0.0529 | 0.84 | 0.91 | 1.01 | 0.0215 / 0.0530 | 0.84 | 0.0076 |
| batter | bb | 403 | 0.0873 | 0.0281 | 0.72 | 0.85 | 0.95 | 0.0149 / 0.0282 | 0.75 | 0.0049 |
| batter | hr | 403 | 0.0330 | 0.0164 | 0.45 | 0.78 | 1.11 | 0.0122 / 0.0165 | 0.66 | 0.0083 |
| batter | babip | 403 | 0.3045 | 0.0358 | 0.21 | 0.39 | 0.99 | 0.0320 / 0.0359 | 0.29 | 0.0171 |
| pitcher | woba | 457 | 0.3204 | 0.0331 | 0.34 | 0.52 | 0.98 | 0.0270 / 0.0332 | 0.43 | 0.0103 |
| pitcher | xwoba | 457 | 0.3208 | 0.0246 | 0.44 | 0.56 | 0.98 | 0.0184 / 0.0246 | 0.47 | 0.0077 |
| pitcher | k | 457 | 0.2265 | 0.0440 | 0.74 | 0.81 | 1.00 | 0.0226 / 0.0442 | 0.70 | 0.0110 |
| pitcher | bb | 457 | 0.0853 | 0.0243 | 0.55 | 0.71 | 1.05 | 0.0163 / 0.0244 | 0.62 | 0.0098 |
| pitcher | hr | 457 | 0.0315 | 0.0111 | 0.22 | 0.56 | 1.12 | 0.0098 / 0.0111 | 0.38 | 0.0043 |
| pitcher | kbb | 457 | 0.1412 | 0.0521 | 0.65 | 0.73 | 1.00 | 0.0310 / 0.0523 | 0.61 | 0.0185 |
| pitcher | fipc | 457 | 0.2430 | 0.1848 | 0.40 | 0.58 | 1.02 | 0.1431 / 0.1854 | 0.46 | 0.0664 |

Band at +/-1 spread, typical player (sampling SD of the window; combined with residual talent), coverage of held-out rolling values

| side | stat | w25 | w50 | w100 | w200 | covered at +/-1 (w50/100/200) | at +/-1.28 | at +/-1.64 |
|---|---|---|---|---|---|---|---|---|
| batter | woba | 0.1311 | 0.0929 | 0.0660 | 0.0471 | 0.68/0.68/0.69 | 0.80/0.80/0.79 | 0.90/0.90/0.89 |
| batter | xwoba | 0.0884 | 0.0628 | 0.0447 | 0.0321 | 0.68/0.67/0.67 | 0.79/0.80/0.79 | 0.90/0.90/0.89 |
| batter | ops | 0.3329 | 0.2360 | 0.1677 | 0.1198 | 0.68/0.68/0.68 | 0.80/0.80/0.79 | 0.90/0.90/0.89 |
| batter | k | 0.1062 | 0.0753 | 0.0535 | 0.0381 | 0.68/0.67/0.67 | 0.79/0.79/0.79 | 0.90/0.89/0.90 |
| batter | bb | 0.0701 | 0.0497 | 0.0353 | 0.0251 | 0.67/0.68/0.68 | 0.80/0.80/0.79 | 0.91/0.89/0.89 |
| batter | hr | 0.0441 | 0.0317 | 0.0231 | 0.0173 | 0.73/0.70/0.70 | 0.84/0.81/0.81 | 0.92/0.91/0.91 |
| pitcher | woba | 0.1302 | 0.0923 | 0.0656 | 0.0469 | 0.67/0.68/0.68 | 0.80/0.80/0.80 | 0.90/0.90/0.90 |
| pitcher | xwoba | 0.0901 | 0.0639 | 0.0455 | 0.0325 | 0.67/0.66/0.66 | 0.79/0.79/0.78 | 0.89/0.90/0.89 |
| pitcher | k | 0.1059 | 0.0752 | 0.0537 | 0.0387 | 0.67/0.67/0.66 | 0.79/0.79/0.79 | 0.90/0.89/0.90 |
| pitcher | bb | 0.0701 | 0.0500 | 0.0360 | 0.0263 | 0.67/0.67/0.67 | 0.79/0.79/0.79 | 0.90/0.89/0.90 |
| pitcher | hr | 0.0434 | 0.0308 | 0.0220 | 0.0158 | 0.69/0.66/0.68 | 0.84/0.79/0.78 | 0.91/0.90/0.90 |
| pitcher | kbb | 0.1370 | 0.0977 | 0.0702 | 0.0512 | 0.68/0.67/0.67 | 0.79/0.79/0.79 | 0.90/0.89/0.90 |
| pitcher | fipc | 0.6516 | 0.4627 | 0.3298 | 0.2370 | 0.68/0.67/0.68 | 0.80/0.80/0.79 | 0.90/0.90/0.90 |

### League B: season 2035, ratings scale 20-80

| side | stat | players | league mean | SD between players | ratings R2 (out of sample) | r | slope | RMSE model / floor | repeatable share (split-half) | residual talent SD |
|---|---|---|---|---|---|---|---|---|---|---|
| batter | woba | 291 | 0.3265 | 0.0360 | 0.45 | 0.67 | 0.98 | 0.0268 / 0.0360 | 0.59 | 0.0146 |
| batter | xwoba | 291 | 0.3257 | 0.0327 | 0.65 | 0.81 | 0.97 | 0.0193 / 0.0327 | 0.80 | 0.0113 |
| batter | ops | 291 | 0.7589 | 0.0928 | 0.45 | 0.68 | 0.98 | 0.0686 / 0.0928 | 0.59 | 0.0377 |
| batter | k | 291 | 0.2136 | 0.0578 | 0.82 | 0.91 | 1.02 | 0.0243 / 0.0580 | 0.90 | 0.0159 |
| batter | bb | 291 | 0.0862 | 0.0253 | 0.72 | 0.85 | 0.93 | 0.0135 / 0.0254 | 0.75 | 0.0059 |
| batter | hr | 291 | 0.0335 | 0.0163 | 0.63 | 0.79 | 1.04 | 0.0100 / 0.0163 | 0.78 | 0.0064 |
| batter | babip | 291 | 0.2986 | 0.0307 | 0.25 | 0.49 | 0.94 | 0.0267 / 0.0307 | 0.28 | 0.0100 |
| pitcher | woba | 356 | 0.3189 | 0.0321 | 0.24 | 0.49 | 0.93 | 0.0280 / 0.0321 | 0.44 | 0.0148 |
| pitcher | xwoba | 356 | 0.3196 | 0.0228 | 0.31 | 0.55 | 0.96 | 0.0189 / 0.0228 | 0.49 | 0.0104 |
| pitcher | k | 356 | 0.2178 | 0.0455 | 0.76 | 0.87 | 0.98 | 0.0222 / 0.0456 | 0.80 | 0.0109 |
| pitcher | bb | 356 | 0.0837 | 0.0213 | 0.46 | 0.68 | 1.05 | 0.0156 / 0.0213 | 0.57 | 0.0100 |
| pitcher | hr | 356 | 0.0316 | 0.0117 | 0.31 | 0.57 | 1.05 | 0.0098 / 0.0117 | 0.50 | 0.0057 |
| pitcher | kbb | 356 | 0.1340 | 0.0489 | 0.66 | 0.81 | 0.98 | 0.0284 / 0.0489 | 0.72 | 0.0146 |
| pitcher | fipc | 356 | 0.2596 | 0.1767 | 0.35 | 0.58 | 0.99 | 0.1436 / 0.1776 | 0.51 | 0.0804 |
| pitcher | babip | 356 | 0.2954 | 0.0296 | 0.02 | 0.12 | 0.84 | 0.0295 / 0.0298 | 0.24 | 0.0150 |

Band at +/-1 spread, typical player (sampling SD of the window; combined with residual talent), coverage of held-out rolling values

| side | stat | w25 | w50 | w100 | w200 | covered at +/-1 (w50/100/200) | at +/-1.28 | at +/-1.64 |
|---|---|---|---|---|---|---|---|---|
| batter | woba | 0.1048 | 0.0748 | 0.0537 | 0.0392 | 0.68/0.68/0.68 | 0.80/0.80/0.80 | 0.90/0.90/0.90 |
| batter | xwoba | 0.0713 | 0.0510 | 0.0368 | 0.0270 | 0.68/0.68/0.67 | 0.80/0.79/0.79 | 0.90/0.89/0.89 |
| batter | ops | 0.2682 | 0.1913 | 0.1375 | 0.1004 | 0.68/0.68/0.69 | 0.80/0.80/0.80 | 0.90/0.90/0.90 |
| batter | k | 0.0838 | 0.0602 | 0.0439 | 0.0329 | 0.68/0.67/0.65 | 0.80/0.79/0.77 | 0.90/0.89/0.88 |
| batter | bb | 0.0552 | 0.0392 | 0.0280 | 0.0202 | 0.68/0.68/0.68 | 0.80/0.79/0.79 | 0.90/0.90/0.90 |
| batter | hr | 0.0359 | 0.0258 | 0.0188 | 0.0140 | 0.68/0.69/0.69 | 0.80/0.81/0.81 | 0.92/0.91/0.91 |
| pitcher | woba | 0.1027 | 0.0733 | 0.0527 | 0.0385 | 0.67/0.67/0.67 | 0.79/0.79/0.79 | 0.89/0.89/0.89 |
| pitcher | xwoba | 0.0698 | 0.0498 | 0.0359 | 0.0263 | 0.67/0.67/0.68 | 0.79/0.79/0.80 | 0.89/0.89/0.89 |
| pitcher | k | 0.0850 | 0.0605 | 0.0434 | 0.0315 | 0.67/0.68/0.69 | 0.80/0.80/0.81 | 0.90/0.90/0.90 |
| pitcher | bb | 0.0548 | 0.0394 | 0.0287 | 0.0215 | 0.68/0.68/0.70 | 0.79/0.81/0.81 | 0.90/0.91/0.91 |
| pitcher | hr | 0.0339 | 0.0243 | 0.0176 | 0.0131 | 0.66/0.68/0.67 | 0.80/0.80/0.80 | 0.91/0.90/0.91 |
| pitcher | kbb | 0.1084 | 0.0772 | 0.0555 | 0.0404 | 0.68/0.67/0.69 | 0.80/0.80/0.80 | 0.90/0.90/0.89 |
| pitcher | fipc | 0.5205 | 0.3716 | 0.2678 | 0.1963 | 0.68/0.68/0.68 | 0.80/0.80/0.80 | 0.90/0.90/0.90 |


Reading it:
- K%, BB% (both sides), hitter wOBA/xwOBA/OPS: R-squared sits at or near the repeatable share. The ratings explain nearly all of what is repeatable. Calibration slope 0.93 to 1.05: no
  systematic over- or under-statement. Bias by predicted decile stays within the noise (`deciles` in the JSON).
- League B's lower hitter wOBA R-squared (0.45 against its repeatable 0.59) goes with its coarse ratings (20-80 grades, 12 distinct contact values
  against 92 on the 1-100 league). A coarser scale loses information the ratings had.
- Weak: pitcher wOBA against (0.24 to 0.34). It is driven by balls in play, and the pitcher BABIP rating, where the export has it (league B), explains nothing (R-squared 0.02). League A's
  export has no BABIP, HR-avoid or pBABIP rating at all (older export), so the `available()` check in `xlib.py` drops them.
- **Gate:** show the expectation for a stat only when its out-of-sample R-squared on the league's own fit is >= 0.40 (a league-internal gate like the contact-quality gate).
  With it: league A hides only pitcher wOBA against (0.34); xwOBA against (0.44) and FIP (0.40) just pass. League B hides all three (0.24, 0.31, 0.35). Every hitter stat and pitcher K%, BB%, K-BB% pass in both leagues (pitcher BB% 0.46 in B is the closest call; `results/league-*_recipe.txt`).
  Fixed list plus gate keeps a league from showing a stat its ratings cannot explain.
- Backtest discipline: nothing was tuned toward these numbers. Parameters (5 folds, 0.40 gate, minimum samples) were fixed before the runs; the floor-only baseline is the "RMSE floor" column.

## Q3. Do ratings change during the season, and which snapshot drives the line

History: monthly snapshots (13 in league A, 21 in B over about 1.5 years, 6 to 8 inside a season). `drift.py`:

| | league A | league B |
|---|---|---|
| RMS change of expected wOBA, first to last snapshot of the season | 0.0058 | 0.0083 |
| ... of expected K% | 0.0071 | 0.0090 |
| share of hitters whose expected wOBA moves more than half a window spread (100 PA) | 0.00 | 0.00 |
| mean squared distance of rolling wOBA to: season-mean ratings / first snapshot / last snapshot / step with the snapshot in force | .004563 / .004595 / .004560 / .004562 | .002893 / .002964 / .002870 / .002904 |

The flat line at the latest ratings is the best or tied in every row and the step line never wins by more than 1%. Use **one flat line at the current ratings** (`latest_ratings`). It needs no
`ratings_history` read. A few players do move (a hitter's expected K% fell 4.9 points over the year); the mockup `hitter-ratings-changed-*` shows that case stepped and flat.
The step version is not recommended: it costs a history read per request and the data does not support it.

## Q4. The noise band

Window = last w plate appearances (BF). Sampling spread = delta method on the stat's own numerator and denominator (wOBA weights, K/BB/HR counts) with each game's PAs as one
draw. Band = expected ± sqrt(sampling² + residual talent²). The residual talent SD is small (hitter wOBA 0.010 to 0.015, K% 0.008 to 0.016).

Typical half-width at ±1 spread (league A / league B), and share of held-out rolling values inside it (50 / 100 / 200 PA):

| stat | w25 | w50 | w100 | w200 | inside |
|---|---|---|---|---|---|
| hitter wOBA | .131 / .105 | .093 / .075 | .066 / .054 | .047 / .039 | 0.68, 0.68, 0.69 / 0.68, 0.68, 0.68 |
| hitter xwOBA | .088 / .071 | .063 / .051 | .045 / .037 | .032 / .027 | 0.68, 0.67, 0.67 / 0.68, 0.68, 0.67 |
| hitter K% (points) | 10.6 / 8.4 | 7.5 / 6.0 | 5.4 / 4.4 | 3.8 / 3.3 | 0.68, 0.67, 0.67 / 0.68, 0.67, 0.65 |
| hitter BB% | 7.0 / 5.5 | 5.0 / 3.9 | 3.5 / 2.8 | 2.5 / 2.0 | 0.67, 0.68, 0.68 / 0.68, 0.68, 0.68 |
| pitcher K% | 10.6 / 8.5 | 7.5 / 6.1 | 5.4 / 4.3 | 3.9 / 3.2 | 0.67, 0.67, 0.66 / 0.67, 0.68, 0.69 |
| pitcher BB% | 7.0 / 5.5 | 5.0 / 3.9 | 3.6 / 2.9 | 2.6 / 2.2 | 0.67, 0.67, 0.67 / 0.68, 0.68, 0.70 |
| pitcher K-BB% | 13.7 / 10.8 | 9.8 / 7.7 | 7.0 / 5.6 | 5.1 / 4.0 | 0.68, 0.67, 0.67 / 0.68, 0.67, 0.69 |

(Full tables, including ±1.28 and ±1.64 and every stat, are printed by `summarize.py` from `results/*.json`.)

Honesty checks:
- With every PA counted as independent, the same band covers 56 to 60% (not 68%) and the observed spread of non-overlapping windows is 1.65 to 1.8 times the independent-PA variance, at every
  window size. Shuffling a player's plate appearances at random gives 0.97 to 1.03; shuffling whole games keeps 1.63. So the excess is within-game clustering, not streaks or drift (lag-1 autocorrelation of 50-PA K% windows is -0.05).
- The production recipe (`expected_payload.py`: the per-PA variance as a straight line in the expected value, fitted over the league's players, instead of each player's own variance) covers
  66 to 70% at ±1 in both leagues for every shown stat (`results/league-*_recipe.txt`).
- Width: at 25 PA the band is ±.13 wOBA, wider than the chart's whole range, so it is not drawn under 50 PA (same floor as the verdict). At 100 PA it is wide (±.066 wOBA, ±5.4 K points) but the
  centre line spreads players by about ±.04 wOBA and ±4.8 K points, so the line is informative and the band says when a gap is normal. At 200 PA hitter wOBA is ±.047.
- Recommended spread: **±1 (about two windows in three)**. ±1.28 (four in five) reads as "usual" more safely but the band then covers 60 to 80% of the plot at 100 PA. Both are one constant in the recipe.
- The band is not noise that averages out: the residual-talent part (0.010 to 0.016) is persistent for a player, so a player can sit off his expected value all year. That is the useful reading: the ratings are a good guide, not a guarantee.

## Q5. Interaction with the league colour and the sentence

- Keep colour league-relative (red better, blue worse, grey centre) exactly as it is. The band and its label are neutral grey, never red or blue, so they cannot read as a second verdict.
- The two references answer different questions: the dashed league line says "compared with everyone", the band says "compared with what his ratings predict". The mockups show the case where they disagree (a hitter
  above the league average but below his ratings band, `hitter-below-*`).
- Sentence: optional, **uncoloured**, one short phrase added after the league verdict: "in line with his ratings" (inside the band), "ahead of his ratings" or "behind his ratings" (outside, by the stat's direction). It restates nothing the league sentence says (`hitter-*-E1-sentence-desktop.png`). Recommend leaving it out of v1: the chart already
  shows it, and the sentence has to be a verdict at ±1 spread, which is a coin-flip line for one in three players.
- No clutter: one legend line under the chart, once ("Shaded: where players with his ratings usually land."); the numbers live in the hover ("Expected from his ratings: .272 (usual range .210-.335)").

## Q6. Park, league level, handedness, position

League-internal, nothing external. The map is fitted on each league's own players, so league wOBA level is built in (the intercept). On the same hitters, the mean residual by position is within about 1.5 standard errors of zero (largest +0.007 for one position, n=51,
SE 0.004); by batting hand within 2.4 SE (switch hitters +0.009, n=47, one league, not in the other). Park: the residual of every PA against its batter's expectation, by home park, has an RMS of 0.014 (30 to 34 parks), about 0.010 to 0.012 of which is the sampling
noise those samples would give anyway (a rough estimate; the noise figure in `league-*_ctx.json` is a back-of-envelope, not a fitted number), so a real park effect, if any, is at most about 0.005 to 0.01 wOBA, against a 100-PA window spread of 0.05 to 0.065. Not worth modelling in v1. The data does not support
handedness or position terms. The existing xwOBA model and the league's per-league fit already carry level; do not add either.

## Q7. Traps and limits

- **Scouted ratings.** `/ratings` returns scouted ratings if the league uses scouts, otherwise the game's own; `osa=1` forces the latter (`docs/client_reference.md`). The stored value does not say which. The out-of-sample fits above pass either way (a scouting error would show up as a lower R-squared), but a league with fuzzed ratings for other teams gets a noisier expectation for those players. Not measurable from the stored data. Wording must not promise "true talent": say "Expected from his ratings".
- **Different scales.** Both scales work through `norm_continuous`; a coarser (20-80) scale lowers R-squared (hitter wOBA 0.45 against 0.69), which the gate handles.
- **Export differences.** League A's export has no BABIP, HR-avoid or pBABIP ratings (all null); the code must use `available()` rather than assume columns exist.
- **Pitchers.** Starters and relievers mix: the fit adds a starter flag and stamina in the "all" set with no gain (< 0.01). A reliever's wOBA is a few hundred BF over several outings; keep the stat list to K%, BB%, K-BB%.
- **BABIP-driven stats.** wOBA against, xwOBA against (partly), FIP for pitchers and hitter BABIP depend on defence, park, luck: R-squared 0.02 to 0.35, hidden by the gate. Hitter BABIP is not on the panel.
- **Two-way players.** 11 hitters in league A and 2 in B have >= 100 PA and >= 100 BF: the expectation is per side, from that side's ratings, no special case.
- **In-sample xwOBA model.** The contact model is fitted on the same season's balls (as the panel does today), a small optimism in xwOBA's R-squared; not separable here.
- **Catcher and defence effects.** Not in these stats (bat only); nothing to adjust.
- **FIP.** The expectation is for FIP's per-batter core, converted with the league's batters per inning and the existing constant; window FIP uses outs, so a window with few outs differs. Pitcher FIP is hidden by the gate anyway.
- **Game-ID quirk in the snapshot:** at-bat rows carry a short game id, the games table a long one (ends with it); the park check joins on the last six digits plus the date. Check before any production join.
- **A page fault met while picking mockup subjects:** the player page returned HTTP 500 ("'dict object' has no attribute 'stuff'") for at least one hitter in the league A snapshot. Not investigated, not related to this work (skipped as a subject); worth a separate issue.

## Recommendation

**E1: band + thin centre line + "Ratings" label at the right edge; neutral grey; hover tooltip adds the numbers; legend once; on by default; a small Hide/Show toggle.**

| Part | Choice |
|---|---|
| Legend (once, under the chart) | "Shaded: where players with his ratings usually land." |
| Hover line | "Expected from his ratings: .361 (usual range .338-.384)" |
| Right-edge label | "Ratings" |
| Range | expected ± 1 spread (about two windows in three); a window under 50 draws nothing |
| Toggle | "Hide" / "Show" next to the legend; remembered with the panel's other choices (localStorage) |
| Sentence | not in v1 (kept as an option) |
| Stats | hitters wOBA, xwOBA, OPS, K%, BB%; pitchers K%, BB%, K-BB%; others hidden silently (no message, same "hide, don't disable" rule as xwOBA) |
| Gate | league's own out-of-sample R-squared >= 0.40 |
| Line | flat at the current ratings |

Why E1 over E2 and E3: E2 (band only, short bars outside it) relies on small bars that read as chart junk next to the red/blue line, and has no number for the centre. E3 (right-edge whisker and dotted line) is the quietest but puts the range where the latest points are, hides it from older stretches and is harder to read at 374 px. E1 has the most direct reading (line inside shade = nothing unusual) and the centre value for the tooltip. Concern: at 100 PA the band spans a large part of the plot (see below); the y-axis range includes the centre line but not the band, so the band is clipped at the plot's edge (visible in the K% mockup).

## What a production version needs

- **Route:** add `expected: {value, half, shown}` (panel units) to the `recent_form` payload; compute in a new pure module (`data/expected_form.py`): season ratings -> fit -> value, half-width from the window. The fit is a league-level object: weighted least squares over about 400 players, five 1-D folds not needed in production (out-of-fold is for the check only). Cost: one grouped read of the season's per-player totals plus latest ratings; cache like the contact model (`CONTACT_TTL`) in memory per process. Per request the player's own work is trivial (no per-player game clustering needed: the line variance form is league-level).
- **New table / db.py:** none. Nothing is stored. No `needs_human` path is touched (db.py, constants.py unchanged). If the fit were ever persisted it would live in calibration (`tool_weights.json`) and that would touch `calibrate.py`, not `db.py`.
- **Slices:** (1) pure module + tests: fit, per-PA variance by game cluster, gate, with the held-out coverage check as a guardrail test on a fixture (~350 lines); (2) payload fields on the route, hidden states and bad-data cases (~200); (3) JS/CSS drawing for E1, legend, hover line, toggle, narrow layout, axe check (~250); (4) docs and changelog (~60). About four PRs, each under the 400-line limit. Sentence variant: optional fifth, ~60 lines.
- **Open decisions for the owner:** ±1 spread (two in three) or ±1.28 (four in five); show or not show the sentence; whether pitcher xwOBA against and FIP should appear in leagues where the gate passes (the plan above shows a stat only if it passes the gate and is on the fixed list, so they currently do not; league A would pass both at 0.40 to 0.44).

## Files

- `league-a/*.png`: all mockups on league A (hitter: Bill Hickok in line, Jesse Donahue above, Maddox Balcome below; pitcher K%: Orion Kerkering in line, Josh Spalding above, Sonny Powell below; hidden state: a pitcher's wOBA against; ratings changed: Alec Burleson K%). Names are players of the copied league. Naming: `<hitter|pitcher>-<state>-<E1|E2|E3>-<desktop|forced-374-column>.png`, plus `-hover-`, `-sentence-`, `-off-`, `ratings-changed` (stepped band) and `-flat` (same player, flat line), and `hitter-above-E1-real-390.png`.
  `forced-374-column` forces the panel into a 374 px column, a 390 px capture. It is not the page at phone width. `real-390` is the real page in a 390 px window: it is 828 px wide (known overflow, #141), the capture is the panel as laid out.
- `mock/recent_form_expected.js`: production `recent_form.js` with the drawing patched in (built by `src/make_mock_js.py`; fails if the production file moves its anchors). Mockup only.
- `src/`: `snapshot.py` (copy a league), `xlib.py` (loading, regression), `predict_stats.py` (Q1-Q2), `band.py` (Q3-Q4 coverage), `drift.py` (Q3), `context.py` (Q1/Q6), `expected_payload.py` (recipe and its coverage check), `shoot.py` (screenshots), `summarize.py` (tables from `results/*.json`).
- `results/`: JSON of every run and the recipe coverage text.

## Reproduce

```
python src/snapshot.py <league.db> <scratch dir>            # a copy, read-only source
python src/predict_stats.py <scratch dir> out_predict.json
python src/band.py <scratch dir> out_band.json
python src/drift.py <scratch dir> out_drift.json
python src/context.py <scratch dir> out_ctx.json
python src/expected_payload.py <scratch dir>                 # recipe coverage
python src/make_mock_js.py mock/recent_form_expected.js
# serve the app on a COPY of the data (STATSPP_DATA_DIR, STATSPP_LEAGUE), then:
python src/shoot.py http://127.0.0.1:<port> <scratch dir> <out dir>
```

Not done / not checked: see the report that accompanied this branch.
