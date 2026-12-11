# Evaluation Model Finalization — Measured, Per-League Development Rates

Status: DRAFT (Session 117). Core-model change: run each phase in its own session from a
clean tree, with frozen-data before/after validation (`scripts/research/eval_baseline.py`).
Supersedes the development-rate parts of `outcome-distribution` (§0 item 2, §9.8 "prior,
not fit", `OUTCOME_PRIOR` bust mass / kappa / `closure_cap_by_age`) and the cross-sectional
closure tables in `data/calibrate.py`. Keeps that spec's structure (one FV ladder, FV = mean
of an outcome distribution, surplus = expectation over it, shared outcome vocabulary).

## 1. Purpose

The hitter outcome-distribution work (local commits `b44119c`..`e4f5eb8`) fixed the model's
structure but left the numbers that set FV and surplus levels as a hand-set prior. Session
117 measured those numbers directly from ratings history. The model is too optimistic about
development at every age, for hitters and pitchers, and its outcome shape is wrong. This
spec records the gaps, the evidence, and a staged plan to replace the prior with measured,
per-league development rates that start from a common set and adjust to each league.

FV meaning is unchanged: risk-adjusted **peak per-season WAR** on the documented ladder
(decided Session 117; research in `docs/task_list.md`). Value over the rookie contract lives
in surplus, which inherits the same distribution, so fixing development fixes both.

## 2. Evidence base

### 2.1 Sources and why eMLB is excluded from the common prior

| League | Clean span (no league-wide re-grade inside) | Use |
|---|---|---|
| vMLB | 2033-09-16 → 2034-11-04 (1.13 y) | Primary |
| PPL | 1954-02-08 → 1955-11-19 (1.78 y) | Primary |
| eMLB | 2033-11-09 → 2034-07-03 (0.65 y) | Reference only |

- **eMLB** has rating changes outside the game's development model: community-created-player
  (CCP) boosts bought with real-life actions, and re-rates of real players. Its potential
  changes are erratic (−80%/yr of the gap in one month, +41%/yr in another). No closure table
  can model these, so eMLB data does not feed rates.
- **PPL** start moved from 1953-04 to 1954-02: 1953-05 → 1954-02 carries a +1.25-point
  league-wide shift in current ratings. PPL also imports historical players (95 hitters
  appeared above the regular line in spring 1954, ages 19–39), so its regular stock is not
  prospect supply.
- **vMLB** re-grades between 2034-11-04 and 2034-12-09 (median current −1.25 points).
- Re-grade detection: median change of the four hitting tools across all hitters
  ≥ `REGRADE_MEDIAN_SHIFT` (0.5 points, `data/outcome_validation.py`).
- The §2.3–2.5 numbers below EXCLUDE re-grades (the Session 117 research method). D3 reverses
  that: the Phase 1 measurement includes re-grades relative to the MLB-regular frame (§4.1),
  and eMLB's own history feeds its learned rates (not the common prior). Expect the re-measured
  rates to come out lower than §2.3–2.4.

### 2.2 Method

Unit: batting-tool wOBA (contact, gap, power, eye through the league's linear
`tool_woba_fit`, the same fit at both dates). Pitchers: mean of stuff, movement, control
(20-80). Population defined at t0 so graduates stay in: age 17–25 from `date_of_birth`,
< 250 MLB PA before t0's season, gap ≥ 0.010 wOBA (pitchers ≥ 3 points).

- growth/yr = Σ(current₁ − current₀) / Σ gap₀ / years
- ceiling change/yr = Σ(potential₁ − potential₀) / Σ gap₀ / years
- Effective closure by 27 (stall included): chain the per-age rates from the start age
  through 25, `gap ← gap × (1 − growth − cut)`, `total += growth × gap`.

Known bias in the §2.3–2.5 numbers (found in the final review, R-C1): the population
requires a t1 snapshot, so players released between t0 and t1 drop out. vMLB loses 2.8% of
the t0 pool, PPL 9.8%, almost all released to free agency; in PPL they had lower ceilings
(.274 vs .317 bat wOBA). The published rates are therefore somewhat optimistic.

Scripts (gitignored scratch): `data/emlb/tmp/acc/clean_leagues.py` (primary),
`closure_young.py`, `closure_all_derive.py`, `closure_by_tool.py`, `pertool_proto.py`,
`crossing_check.py`. Results in `data/baselines/clean_leagues.json` and siblings.

### 2.3 Hitter development (primary leagues)

| Age at t0 | vMLB growth / ceiling Δ per yr | PPL growth / ceiling Δ per yr | vMLB ceiling cut ≥ 25% of gap | PPL ceiling cut ≥ 25% | Raise ≥ 25% (v / P) |
|---|---|---|---|---|---|
| 17 | +.014 / −.058 | +.036 / −.057 | 5% | 13% | 1% / 0% |
| 18 | +.045 / −.089 | +.083 / −.077 | 11% | 23% | 0% / 0% |
| 19 | +.122 / −.089 | +.119 / −.075 | 15% | 22% | 2% / 2% |
| 20 | +.158 / −.073 | +.127 / −.068 | 12% | 24% | 2% / 4% |
| 21 | +.167 / −.059 | +.143 / −.084 | 18% | 34% | 6% / 10% |
| 22 | +.168 / −.098 | +.138 / −.089 | 28% | 40% | 9% / 14% |
| 23 | +.127 / −.093 | +.092 / −.080 | 27% | 39% | 9% / 15% |
| 24 | +.070 / −.108 | +.031 / −.176 | 32% | 59% | 10% / 10% |
| 25 | −.033 / −.349 | −.004 / −.351 | 57% | 81% | 3% / 4% |

Effective closure by 27 (stall included), measured vs the committed model:

| Start age | vMLB with cuts | PPL with cuts | vMLB growth only | PPL growth only | Model (committed, vMLB / PPL) | eMLB with cuts (ref) |
|---|---|---|---|---|---|---|
| 17–18 | .45–.47 | .44 | .60–.61 | .54–.56 | .71–.72 / .69 | .56–.57 |
| 19–20 | .47–.49 | .38–.43 | .53–.58 | .43–.50 | .69–.71 / .67 | .54–.55 |
| 21 | .40 | .32 | .44 | .35 | .68 / .65 | .47 |
| 22 | .30 | .23 | .32 | .24 | .66 / .59 | .36 |
| 23 | .18 | .12 | .19 | .12 | .53 / .44 | .24 |
| 24 | .07 | .03 | .07 | .03 | .31 / .30 | .10 |
| 25 | .00 | .00 | .00 | .00 | .15 / .14 | .03 |

Spread (share of gap closed in the window, P25 / P50 / P75), age 21: vMLB .00 / .18 / .34,
PPL .09 / .25 / .43. The model's Beta (mean .84, κ 4) over the same window implies
.10 / .15 / .17 for vMLB.

### 2.4 Pitcher development

Effective closure with cuts / growth only (stuff, movement, control):

| Age | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 |
|---|---|---|---|---|---|---|---|---|---|
| vMLB | .55/.64 | .57/.63 | .56/.61 | .53/.56 | .48/.49 | .43/.43 | .34/.34 | .24/.24 | .16/.16 |
| PPL | .47/.59 | .48/.57 | .47/.53 | .45/.49 | .40/.42 | .32/.33 | .21/.22 | .12/.13 | .04/.04 |
| Pitcher table in use (vMLB calibrated) | .88 | .88 | .87 | .85 | .82 | .80 | .73 | .63 | .49 |

### 2.5 Other measurements

| Finding | vMLB | PPL | eMLB (ref) |
|---|---|---|---|
| Stall persistence: P(no growth yr 2 \| none yr 1) vs P(no growth yr 2 \| grew yr 1), same in-season stretch | 84% vs 64% (weak: late-season windows) | 55% vs 33% | 60% vs 42% |
| Latest-developing tools | eye, gap | contact | eye |
| Per-tool vs single bat-wOBA closure, out-of-league prediction of window gain (r) | — | — | .34–.40 both ways, no difference |
| Accuracy: growth / ceiling Δ per yr, ages 18–23, L vs A vs H/VH | .11/−.12, .12/−.11, .15–.18/−.08 | not run | .11/−.13, .14/−.10, .17–.19/−.01–.03 |
| Regular stock at/above the bat line over the span | 180 → 157, swings to 199 at offseason/spring rating updates; no entrants | 101 → 196 by imports, then 190 → 160 | 154–164 |
| Hitters crossing up into the regular line | 20.3/yr (3.5 from well below) | 12.9/yr (6.8) | 27.9/yr (7.7) |

### 2.6 Re-grades and the eMLB crowd-out (Session 117, D3)

> **Correction (Session 117, after Phase 1):** both re-grades below are **OOTP engine switches**,
> not development or a boost crowd-out. Signature: a near-universal pitcher stuff drop
> (eMLB 2033-09 → 11: stuff −5.4 current / −3.0 potential, movement / control −1 to −2;
> vMLB 2034-11 → 12: stuff −5.0 current and potential, movement / control 0), with hitting
> tools −1.25 to −1.95. Each league has exactly one such event in its history (vMLB's 2033
> offseason had none), so they are not annual. The band table is evidence of a rating rescale
> and is retracted as support for the crowd-out hypothesis. Still valid: eMLB in-season
> development of normal prospects is not suppressed, and its top end is far higher.

Matched Nov → Jul windows, hitters 17–27 with a gap: development is not more concentrated in
eMLB (top 1% / top 5% of gainers take 6.4% / 23.2% of all growth vs vMLB 7.2% / 27.0%, PPL
7.8% / 28.5%), and normal eMLB prospects grow at least as fast (bottom-95% median share of gap
+.038 vs .000). The top end is far higher in eMLB: top-5 MLB regulars sit +101 wOBA×1000 above
the median regular (vMLB +48, PPL +59), consistent with boosted / re-rated stars.

League-wide re-grades are where ordinary players lose ground (median change, wOBA×1000,
current / potential, by starting current band):

| Band | eMLB 2033-09-05 → 2033-11-09 | vMLB 2034-11-04 → 2034-12-09 |
|---|---|---|
| Bottom half | −6.1 / −11.1 | −2.6 / −14.6 |
| 50–80% | −9.3 / −7.8 | −2.8 / −5.4 |
| 80–95% | −7.3 / −5.1 | −2.8 / −2.6 |
| 95–99% | −0.6 / +0.8 | .0 / .0 |
| Top 1% | +2.6 / +3.0 | +7.9 / +2.8 |
| Prospects ≤ 23 with a gap | −6.6 / −10.0 | −2.6 / −12.3 |

Stars hold while everyone else drops, in both leagues; eMLB's drop for good-but-not-elite
players is ~3× vMLB's (Thomas's crowd-out hypothesis: the engine re-normalizes around the
boosted top end). A 0.010–0.012 potential cut is ~15–25% of a typical prospect's gap, about a
year of growth. Uncertainty: one re-grade observed per league; PPL's one offseason shift
(1953-05 → 1954-02) went the other way (+1.25 on current).

### 2.7 Are ceiling cuts real? (Session 117, D4)

Two consecutive windows per primary league (vMLB 2033-09 → 2034-03 → 2034-11, PPL
1954-02 → 1954-12 → 1955-11), hitters 17–23, potential change as a share of the starting gap:

| Window-1 change | vMLB window-2 potential (baseline −.087) | PPL window-2 potential (baseline −.067) | Window-2 growth vMLB / PPL |
|---|---|---|---|
| Cut ≥ 25% (mean −.48 / −.42) | +.016 | −.145 | .057 / .048 |
| Cut 10–25% | −.048 | −.134 | .049 / .085 |
| Flat | −.087 | −.067 | .093 / .112 |
| Raised ≥ 10% (mean +.28 / +.27) | −.169 | −.025 | .113 / .184 |

Big cuts mostly stick (vMLB recovers ~20% relative to baseline; PPL keeps falling). A cut
predicts slower later growth (about half), which noise would not. The spread of potential
changes is not wider for Acc=L (vMLB sd .134 vs .176–.216 for other bands), so scout
noise is not the driver.

### 2.8 Performance relative to ratings (Session 117, D8)

Hitter and pitcher prospects (17–25) at a clean cycle start with >= 150 MiLB PA (pitchers >= 40 IP)
at one level the season before; outcomes are next-cycle growth and potential change as shares of
the gap; predictors: performance above what current tools predict (hitters OPS, pitchers FIP, both
level-relative), young-for-level (level norm age − age), controls age / gap / current ratings.
Scripts: `data/emlb/tmp/acc/perf_dev.py`, `perf_dev2.py` (scratch).

| | vMLB 2033 | PPL 1953 | PPL 1954 |
|---|---|---|---|
| Hitters, per +.100 OPS above ratings: growth / ceiling | +.049±.011 / +.047±.013 | +.035±.012 / +.024±.016 | +.039±.009 / +.027±.013 |
| Pitchers, per run of FIP better: growth / ceiling | +.036±.011 / +.019±.013 | +.019±.016 / +.038±.022 | +.062±.012 / +.060±.015 |
| Young-for-level (beyond age): hitters / pitchers growth | −.005 / **+.018±.006** | +.005 / −.001 | +.003 / +.007 |

- Same sign in every league-season and player type; held out (fit on one league-season, score the
  other two, errors centred per season) it removes error in 11 of 12 fits, but by under 1.5%.
- No interaction with age-for-level (hitters and pitchers), so PAC's age asymmetry (more credit for
  young outperformers, more penalty for old underperformers) is not supported: a PAC-shaped transform
  of the same signal scores no better than linear (−0.31 to +0.11 points of error removed).
- The effect is as large on growth as on the ceiling; PAC moves only the ceiling. PAC's size is
  plausible (each PAC point shows up as +0.18 to +0.51 ceiling points within a year).
- Mechanism is probably scouts' current ratings catching up, not engine development; either way it
  predicts what the league's ratings will say.

## 3. Gaps and errors in the current model

| # | Gap | Evidence | Consequence |
|---|---|---|---|
| G1 | Development closure too high at every age, hitters and pitchers | §2.3–2.4: model .65–.72 vs measured .38–.49 at 17–20, .44–.53 vs .12–.18 at 23 | Young-prospect FV 5–10 points high; If it works / Regular % / Star % far too high; surplus inflated |
| G2 | `calibrate._calibrate_development_curves` is cross-sectional OVR/POT realization, biased upward by POT cuts relabelling failures as "realized", and unshrunk at ages ≤ 20 | Its own comment; §2.3 | The source of G1 for both hitters and pitchers |
| G3 | Committed 23+ caps (.60/.32/.15) measured with eMLB at half weight and a straight-line path to 27 | Measured 23 .12–.18, 24 .03–.07 | Older prospects overvalued (Kiefer, Kaplan, Josh Smith types) |
| G4 | No ceiling-revision outcome: the ceiling is fixed | 5–59% of prospects per age lose ≥ 25% of their gap in potential within about a year; 0–15% gain ≥ 25% | Partial failure cannot happen; Bust % only counts a full stall; upside above the ceiling cannot happen |
| G5 | Stall point mass (bust_base .225 Draft/Rookie → .025 MLB) is a hand-set prior | Stalls are sticky but not permanent (§2.5) | Wrong shape; two-humped outcomes ("stall or reach the ceiling") |
| G6 | Spread too narrow (κ 4) | §2.3 spread: P25–P75 of 0–.34 vs .10–.17 | Odds displays overconfident |
| G7 | Pitchers priced by a different model than hitters (corrected after Phase 3) | Pitcher FV never depended on the closure table: the legacy formula multiplied closure by a bust factor of target / closure, so the product was the hand-set target (~.47), close to the measured .46; pitcher FV barely moved in Phase 3 (eMLB FV 60+ 18 → 17). The real gap is the model: pitchers have no run spine (composite → WAR table clamps below 40) and pitcher surplus keeps the legacy multiplier stack while hitter surplus is the expectation over the distribution (eMLB hitter / pitcher prospect surplus ratio 0.60 after Phase 3) | Two surplus models in one release; resolved by the pitcher-evaluation session before Phase 4 (release blocker) |
| G8 | Scouting accuracy handled as a flat −5 FV on Acc=L only | §2.5: Acc=A develops like L | A-accuracy prospects overvalued, L penalty arbitrary |
| G9 | One global development table for every league, no league settings | PPL closes less than vMLB at every age; leagues set Batter/Pitcher Development Speed, Aging Speed and Talent Change Randomness (`docs/ootp/aging_and_development.md`) | League-specific development is invisible to the model |
| G10 | Validation targets cannot detect level errors | Flow guardrail invalid in all three leagues (§2.5: imports, no steady state, CCPs); tier-$ vs FanGraphs unchanged ($33.6M → $33.3M at FV50) while FV60+ fell 15 → 2; FV–ceiling rank ρ .92–.97 in every version | Earlier phases were "validated" on checks that could not see this |
| G11 | Development is seasonal (offseason and spring rating steps, little late-season growth) | Sub-window rates in vMLB/PPL; offseason pairs near zero | Windows that do not cover a full annual cycle bias every rate |
| G12 | eMLB boosts / re-rates are not predictable per player | §2.1, §2.6 | eMLB values remain approximate for boosted players; its league-level crowd-out is learned (D3) |
| G14 | Released players drop out of the measurement | §2.2: 2.8% (vMLB) / 9.8% (PPL) of the pool, lower ceilings | Rates biased up (busts missing) |
| G15 | Two more development models outside this spec | `player_value.py` grows young MLB players (stat_confidence > 0.1) toward their full ceiling by 28 (27 pitchers) on the hand-set `DEV_BAT` curve, plus the hand-set `_UNIFIED_WAR_RAMP` debut ramp; `calibrate.py` `age_runway` / `expected_gap` (same cross-sectional bias as G2) feed `fv.py`; `outcomes.py` keeps the legacy 3-scenario engine for pitchers | Young established players over-projected; value jumps at graduation; three development stories |
| G16 | Several consumers recompute FV / distribution / surplus on the fly | §7.3 | The same player can show different FV / Bust % / surplus on different pages |
| G17 | PAC shape unsupported | §2.8: age multipliers add nothing; effect is on growth as well as the ceiling | Ceiling-only, age-shaped bump mis-attributes a real but small performance signal |
| G13 | ~~Re-grades excluded from development measurement~~ Superseded: the re-grades are engine switches (§2.6 correction), handled by neutralizing the switch pair (§4.1, revised D3) | §2.6 | — |

Rejected alternatives (keep out of the model):
- **Per-tool closure.** No predictive gain out of league (§2.5), and the late-developing tool
  differs by league (eye/gap in vMLB, contact in PPL).
- **Flow-matched development level** (spec §9.8 hybrid). Its target is invalid in every
  league (G10).
- **Growth-only closure (ignore ceiling cuts as noise).** In vMLB and PPL cuts arrive steadily
  through the season plus spring steps, unlike eMLB's erratic pattern; they behave like engine
  potential erosion. Kept as a sensitivity, not the default.

Kept from the current model (the devil's-advocate pass found these sound): one documented FV
ladder; FV = distribution mean; surplus = expectation over the distribution with the dev /
certainty / option multipliers removed; the sub-40 `peak_war_from_fv` fix (pitcher surplus
−19–28% was correct: FV-35 arms had been valued at $17–30M); shared outcome vocabulary on the
ladder; the `init_schema` migration-order fix (`e4f5eb8`).

## 4. Target design

### 4.1 Development rates as a measured object

A league's development rates are, per player type (hitter, pitcher) and age 17–26:
- `growth[a]`: distribution of yearly current-rating growth as a share of the gap
  (quantiles, not just the mean),
- `revision[a]`: distribution of yearly potential change as a share of the gap
  (negative = cut, positive = raise),
- the joint pairing of the two (players who grow are less often cut; measured, not assumed),
- a rating-noise floor (variance of changes over short pairs with ~zero development,
  e.g. vMLB 2033-10 → 2033-11, growth .005/yr), subtracted from the dispersion.

Measured over whole annual cycles (or sub-windows summed over a cycle) so seasonality
cancels (G11). **Cycles containing an engine switch are excluded (D3, second revision).** A
snapshot pair whose league-wide median change in any rating group (hitting tools; pitcher
stuff, movement, control; current or potential) is at least **2 raw rating points** on the
league's own scale, on a pair of **90 days or less**, is an OOTP engine switch (a rating
rescale). A switch seen in either player type marks the pair for both. Every cycle containing a
switch is excluded from the rates; switches are recorded in `development_rates.json` and the
validation report. **Cycles with any snapshot gap over 180 days are excluded as unobservable**
(a switch cannot be detected inside a gap that long; PPL 1953-05 → 1954-02, 280 days). A league
with no usable cycle runs on the common prior (R-E3) and the report says so (eMLB until it
completes a clean season). Why not neutralize (zero the switch pair, the first revision): the
2034 vMLB switch pair also carried the winter development step (young hitters' current fell 2–4
points less than veterans', potential −12.7 vs −5 to −6, wOBA×1000), and the rescale differs by
age and level, so neither zeroing nor subtracting a rescale is unbiased; neutralizing put vMLB
hitters .04–.07 (pitchers ~.11) below the two clean cycles. No MLB-regular frame is
applied (it existed only to absorb re-grades and adds aging bias); a peak-age-regular frame is
reported as a diagnostic only. **Released players stay in the measurement (R-C1):** a player released before the end of a
cycle counts as stalled at his last snapshot (no growth, no further revision) for the rest of
the cycle; his gap stays in the denominators. **Scouting-noise mean correction (R-I1):** the
average change across adjacent snapshot pairs with near-zero development, by gap band, is
subtracted from growth (players scouted too low at t0 'grow' when the noise corrects).
Means are computed with the top 1% of gainers per age trimmed, so a
handful of extreme jumps (boosts, re-rates, one-off breakouts) cannot move them; the full
spread still feeds the outcome shape.

### 4.2 Common prior plus per-league adjustment

```
league_rates = blend( prior × settings_adjustment , league_observed , w )
w = S / (S + S0)
```
- **Common prior** (`DEVELOPMENT_PRIOR`, `evaluation/constants.py`): pooled vMLB + PPL
  measurement, documented with spans and n. Replaces `GAP_CLOSURE_*_DEFAULT`,
  `OUTCOME_PRIOR["closure_cap_by_age"]`, `bust_base` and `kappa`.
- **No settings adjustment by default (D2).** OOTP's development settings (Batter / Pitcher
  Development Speed, Aging Speed, Talent Change Randomness) are not in the StatsPlus API and
  users may not know them, so the model works without them: league differences come only
  from the league's own learned history (`w`). An **experimental, hidden** Settings section
  may record them; when filled in they are used only as regime markers (D1 restart) and to
  flag a league whose settings differ from the prior's source leagues. They are never
  applied as rate multipliers until their effect size is measured across leagues.
- **League observed:** the same measurement on the league's own history, re-grades included.
  Every league learns, eMLB included (D3); there is no per-league toggle and no CCP list. The
  prior is built from vMLB + PPL only, so eMLB's boost economy does not leak into other leagues.
- **Weight by seasons, not player-years.** Per-age samples are already large (hundreds of
  player-years); the uncertainty is between seasons (seasonality, re-grades, scouting
  changes). `S` = full annual cycles of clean history, `S0` = 2 (one season → one third,
  four seasons → two thirds).
- **Update cadence:** recomputed once per completed season (when a new full cycle exists),
  not every refresh, so FV does not move between refreshes for rate reasons. Stored in
  `config/development_rates.json` with the inputs and `w`. The validation report records
  each update with before/after rates.
- **Safeguards (D1, revised by D3):** whole annual cycles only (each cycle contains its
  re-grade); the learned history restarts only after a change in the experimental settings
  fields when they are filled in; any age below a minimum sample uses the prior rate for
  that age.
  Without settings, a commissioner's settings change is not detected directly: the report
  flags a season whose rates differ from the learned rates by more than the measured
  season-to-season spread (flag only, no automatic restart).

### 4.3 Outcome distribution from the rates

Replace the stall mass + Beta(closure, κ) with the distribution implied by the rates:
- For a player at age a with floor (tool grade) and ceiling, run the yearly growth and
  revision distributions forward to age 27 (deterministic quantile convolution or a fixed
  stratified path set, no random draws, so results are reproducible).
- Peak = current rating at 27, capped by the revised potential. Map to WAR through the
  existing run-space spine (hitters) or the pitcher WAR path.
- Represent the result as weighted points, the same interface `OutcomeDist.points()`
  exposes today, so surplus pricing (`data/prospect_valuation.py`) is unchanged.
- FV = ladder grade of the mean. **If it works must be redefined (R-C3):** with no stall mass
  there is no 'non-bust' subset; decide before Phase 4 between the median of outcomes at or
  above the FV-40 WAR and a fixed upper quantile (e.g. P75).
- FV = mean was signed off in Session 112 with a narrow distribution; with the wider measured
  shape the mean falls further below the typical outcome. Reconfirm at the Phase 4 spot
  checks (R-I6).
- Odds:
  Bust % = P(peak < FV-40 WAR); Star % = P(peak ≥ FV-60 WAR). A Star % above 0 is possible
  below a 60 ceiling through measured potential raises (G4).
- **Performance modifier (D8), replacing PAC:** the yearly growth and potential-revision rates are
  shifted linearly by the player's performance above what his current ratings predict (hitters:
  level-relative OPS residual; pitchers: level-relative FIP residual), symmetric, no age multipliers,
  bounded, sample-weighted (MiLB PA / IP), and faded as the player's MLB stat confidence rises.
  Starting coefficients pooled from vMLB + PPL by season (hitters ≈ +.04 growth / +.03 ceiling per
  +.100 OPS; pitchers ≈ +.04 / +.04 per run of FIP), learned per league under D1 with the same
  shrinkage. PAC (`compute_performance_adjusted_ceiling`) is removed from FV, surplus and odds; the
  separate stat risk modifier is re-tested the same way before it is kept. Young-for-level is not a
  modifier (no evidence beyond age); re-test for pitchers when more seasons exist.
- Accuracy enters as a rate modifier measured by accuracy band (L, A vs H, VH) on the
  holdout, replacing the flat −5 (G8), only if the holdout supports it.

### 4.4 Pitchers

Pitchers share the measurement and the prior from step one. In the first release they keep
their legacy FV path but read their closure from the new rates (a table swap in
`calc_fv`), so hitter and pitcher levels move together (G7). Moving pitchers onto the full
distribution stays in `pitcher-outcome-distribution`, now unblocked on rates.

### 4.5 Validation (replaces the old guardrails)

| Check | What it tests | Pass rule (decided before running) |
|---|---|---|
| V1 Time holdout | Rates from one year predict the next year's transitions in the same league (PPL 1954 → 1955; vMLB pre/post re-grade halves) | Predicted P10 / P50 / P90 of window gains cover 10 / 50 / 90% ± 5 points; mean gain within its CI |
| V2 League holdout | Prior from one primary league, settings-adjusted, predicts the other | Same coverage rule, wider tolerance (± 10) |
| V3 Spot checks | TB (vMLB), CHC (PPL), ANA (eMLB) farms + the 10 biggest FV movers per league (D6) | Thomas signs off |
| V4 Realized debut value | Expected team-control WAR vs realized for debut classes | Report only until ≥ 3 seasons of history |
| V5 Surplus level | Per-tier mean surplus vs FanGraphs (Clemens 2026) | Directional context only |

**Phase 2 result (Session 120) and decision.** V1 passes for PPL 1954 -> 1955 (blend) and the vMLB within-season split-half,
and V2 passes in both directions; PPL 1955 -> 1954 misses for hitters at ages 17-22 (potential-cut P10, growth P50 / P90):
1954 was a slow-development season (growth lower by .04-.06 at ages 20-23, fewer potential cuts). **Accepted as real
season-to-season variance (Thomas), not tuned away.** Consequences:
- A whole league-season moves together. Prospects of one league are not independent draws within a season: the season's
  growth and revision shift every player's rates at once.
- Phase 4's distribution adds a **league-season term** sized from the between-season spread (`DEVELOPMENT_PRIOR` spread,
  per age band), so the outcome distribution is wider than the player-level spread alone and its P10 / P50 / P90 are
  checked against season-level misses like this one.
- Outcome-presentation P3 (package / pipeline odds) must **not assume independence** across a league's prospects within a
  season: the combination function takes the shared league-season term into account.
- The mean-within-CI part of V1 is circular for PPL (one season pair estimates the spread it is judged by); it becomes
  testable when a second league has two seasons.

Retired as pass/fail: the flow guardrail (kept in the report as context with its documented
limits), FV rank correlation against later ratings (`acc_report`), and tier-$ matching.
The backtest stays a guardrail and is never tuned toward.

## 5. Decisions needed from Thomas

| # | Decision | Recommendation |
|---|---|---|
| D1 | Per-league rates learned from the league's own history | **DECIDED (Thomas, Session 117): option B.** Learn once per completed season, `w = S/(S+2)`, shrunk toward the common prior. Safeguards: (1) whole annual cycles only; (2) restart the learned history after a league settings change (the re-grade restart was reversed by D3); (3) per-age minimum sample, below it that age uses the prior. Rejected: A (one global set, misses PPL's .05–.10 lower closure), C (every refresh: seasonal bias, FV churn), D (measure once and freeze: manual, goes stale). Evidence: PPL season 1 vs season 2 effective closure 17/19/21/23 = .42/.41/.31/.15 vs .46/.49/.45/.27 (season 2 is a 0.73 y partial year), so a single season is noisy |
| D2 | League OOTP development settings | **DECIDED (Thomas, Session 117): proceed without them by default.** Users may not have access to or know them. Optional experimental, hidden Settings fields; when filled, regime markers and divergence warnings only, never multipliers until an effect size is measured. The common prior is documented as "vMLB + PPL at their (unknown) settings" |
| D3 | How eMLB (CCP boosts, re-rates) gets its rates, and how re-grades are handled | **REVISED TWICE (Thomas, Session 117, after Phase 1 follow-ups).** No toggle, no CCP list; prior from vMLB + PPL only; every league, eMLB included, learns under D1; top-1% gainers trimmed from means; no MLB-regular frame (aging bias; peak-age frame diagnostic only). The league-wide re-grades are **OOTP engine switches** (§2.6 correction): detected on pairs ≤ 90 days with a median shift ≥ 2 raw points in any rating group, applied to both player types; **cycles containing a switch are excluded**, as are cycles with any snapshot gap > 180 days (unobservable). A league with no usable cycle runs on the prior (R-E3). Superseded: (1) re-grades included with an all-regular frame (rested on the retracted crowd-out reading); (2) neutralizing the switch pair (the switch pair also carried the winter development step and the rescale is not uniform: −.04 to −.07 bias for vMLB hitters, ~−.11 pitchers). Rejected: subtracting an estimated rescale (the per-player rescale is unknowable). Expected: vMLB hitters ≈ .44 / .49 / .40 / .16 at 17 / 19 / 21 / 23, pitchers ≈ .57 / .60 / .53 / .39; PPL hitters ≈ .40 at 17 |
| D4 | Are ceiling cuts real erosion or scouting noise | **DECIDED (Thomas, Session 117): option A.** Cuts count as real erosion, modelled jointly with growth (cut players grow slower); growth-only closure reported beside it as a sensitivity. Year-to-year reversal measured in Phase 1 as a diagnostic; added to the model (option C) only if V1 shows independent years mispredict. Evidence §2.7. Rejected: B (noise: contradicted by the reversal test and the cut→slower-growth link), C now (one window pair per league is too little to fit a cross-year link) |
| D5 | The unpushed outcome-distribution commits | **DECIDED (Thomas, Session 117): option C.** Release the independent Phase 1 fix (sub-40 `peak_war_from_fv`, no-FV established players) now as v1.25.1 from `main` (origin + that commit); the outcome-distribution commits, the migration fix and this spec live on branch `model/outcome-distribution`, rebased on `main` as needed, and ship together as one minor release after Phase 5. Rejected: A (hold all: known $17–30M filler-arm overvaluation stays in the released app for weeks; blocks `main`), B (release all: publishes odds and FV known to be too optimistic) |
| D6 | Spot-check orgs | **DECIDED (Thomas, Session 117):** vMLB Tampa Bay (TB), PPL Chicago Cubs (CHC) and eMLB Los Angeles Angels (ANA, kept even though eMLB rates are learned with boosts in them), plus the 10 biggest FV movers per league at every gate (covers extreme cases a single farm may lack) |
| D7 | The eMLB-sourced 17+ closure caps | **DECIDED (Thomas, Session 117): keep stashed as a reference** (`stash@{0}`, "D7 pending: eMLB-sourced 17+ closure caps": `constants.py` caps 17–26, `closure_cap_for_age` youngest-key extension, test update). Not applied anywhere. Reviewed for reusable pieces in Phase 3, then dropped once Phase 3 lands |
| D8 | MiLB performance in development | **DECIDED (Thomas, Session 117): replace PAC with the measured, symmetric performance modifier on growth and potential revision (§4.3, §2.8).** Accepted as grounded and bounded under the Session 102 principle (stats enter only through measured development rates, not as a direct grade adjustment). Rejected: keep PAC (shape unsupported), drop performance entirely (loses a consistent, if small, signal) |
| D9 | What FV means (re-examined after Phase 3) | **DECIDED (Thomas, Session 117): keep A** — FV = ladder grade of the expected peak WAR (risk-adjusted), on the documented role ladder. Tested on the frozen leagues against B (median) and C (expected value on a realized-value ladder from Clemens 2026 control WAR by tier): the median is LOWER than the mean (outcomes are right-skewed), so B is harsher, not closer to scouting convention; C over-grades sure players (finished 52/52 SS → 59.5) and overshoots vMLB / PPL 3–9× at the top. A on the Phase 4 prototype shape matches an approximate FanGraphs-like tier spread at 45–55 in vMLB and PPL; eMLB runs low at every tier while it has no usable season of its own (prior only) — re-check after its first clean season, do not tune. The thin 60+ tier is the honest top tail; upside is shown beside FV (If it works, Star %, outcome-presentation). Script: `data/emlb/tmp/acc/fv_options.py` |

## 6. Expected impact (frozen data, measured rates with cuts, model shape unchanged)

| | vMLB | PPL |
|---|---|---|
| Expected regulars per cohort (prospects 18–21), committed model → measured | 22.4 → 9.1 (growth only 13.5) | 39.9 → 13.1 (19.1) |

eMLB with the eMLB-sourced 17+ caps already showed FV 60+ hitter prospects 15 → 2 and hitter
prospect surplus −54%; the vMLB/PPL-sourced rates are lower still. The shape change (§4.3)
widens the outcomes and restores some top-end mass through potential raises, which partly
offsets the mean drop at the top. Final numbers come from Phase 4–5 runs, not this estimate.

## 7. Final review findings (Session 117, before Phase 1)

The software design that removes duplicated evaluation logic (the root cause of G15 / G16)
is in `architecture.md` (Phase R).

A skeptical engineering and baseball-analyst review of the finalized spec. All findings are
adopted (Thomas, Session 117). Each maps to a task in `tasks.md`.

### 7.1 Critical (change numbers or scope)

| # | Finding | Evidence | Resolution |
|---|---|---|---|
| R-C1 | Released players drop out of the measurement | 2.8% (vMLB) / 9.8% (PPL) of the t0 pool missing at t1, nearly all released to FA; PPL ceilings .274 vs .317 for those who stayed | Count a release as an outcome: stalled at the last snapshot, gap kept in the totals (§4.1) |
| R-C2 | Two more development models outside the spec (G15) | `player_value.py` growth to full ceiling by 28 / 27 on `DEV_BAT` for young MLB players; `_UNIFIED_WAR_RAMP`; `calibrate.py` `age_runway` / `expected_gap`; `outcomes.py` pitcher scenarios | One source: `development_rates.json` feeds all of them. Phase 3 replaces the `player_value` growth projection and retires `age_runway` / `expected_gap`; the debut ramp is measured or documented as a playing-time assumption, not development. **R6 follow-up (Session 119): the ramp is now explicitly a playing-time term on `war` only.** `player_value_path` stores two per-year figures from the same `evaluate` call: `war` (expected realized WAR, with the ramp; surplus and the player-page value table use it) and `war_rate` (full-season talent WAR for that season: development + aging, no ramp; the depth chart and spring, which allocate playing time themselves, use it) |
| R-C3 | "If it works" undefined once the stall mass is removed | §4.3 | Define before Phase 4 (median of outcomes ≥ FV-40 WAR, or P75) |

### 7.2 Important (design items and diagnostics)

| # | Finding | Resolution |
|---|---|---|
| R-I1 | Scouting noise at t0 biases mean growth (noisy-low current 'grows' when corrected); the noise floor fixes only the spread | Mean correction by gap band from near-zero-development pairs (§4.1). Option: store OSA ratings (`/ratings?osa=1`, anonymous, ~1 per 15 min) and measure on them; separate decision |
| R-I2 | Known OOTP development drivers untested: work ethic, MiLB playing time, injuries (pitchers), age-for-level | Phase 4 diagnostics, each tested like accuracy; kept only if V1 supports it |
| R-I3 | Batting-tool closure applied to the whole composite gap (glove included); fielding not in `ratings_history` | Start storing fielding ratings in `ratings_history` in Phase 1 so history accumulates; state the limitation until then |
| R-I4 | Development and aging ages disagree: rates run to 27, measured growth ends ~25, `player_value` peaks at 28, aging curves start at 27 | One documented end of development, derived from the measured rates; aging curves start there |
| R-I5 | One to two seasons of evidence | Bootstrap (by player) confidence ranges on every rate in `development_rates.json` and the report; V1 / V2 pass rules stated per age band and pooled |
| R-I6 | FV = mean signed off with a narrow distribution | Reconfirm at the Phase 4 spot checks |

### 7.3 Consumer integration (G16)

| Kind | Consumers | Requirement |
|---|---|---|
| Read stored values | prospect lists / team farm (`web/queries.py`, `web/team_queries.py`), Rule 5 / arb (`web/offseason_queries.py`), trade tab (`web/trade_queries.py`), player page main path, `scripts/prospect_query.py`, web draft board (`league.html`) | Correct after a refresh; audit labels and thresholds |
| Recompute FV on the fly | player page for minor leaguers without a `prospect_fv` row (`web/player_queries.py` ~1650); draft-pool fallback with forced `_norm_age` / `_level` (`web/queries.py` ~1220); `scripts/farm_analysis.py` | Route through one shared league evaluation context (same rates, weights, run-space); remove the forced norm-age workaround |
| Recompute distribution / surplus | `scripts/trade_calculator.py` (`prospect_dist`); `compute_player_value` calls in `web/player_queries.py` (~1493, ~1584, ~2182); `outcomes.py` pitcher panel | Same shared context; pitcher panel reads the new rates |
| Own risk logic | `scripts/draft_board.py` `draft_value` (risk / accuracy penalties still applied to pitchers on top of a risk-adjusted FV), `BUST≥60%` flag, profile pills | Remove double counting; re-tune cut-offs on the new odds |
| Still on risk labels | waiver wire, draft-sim output (tracked in `task_list.md`) | Migrate to Bust % in the same release |
| Agent / docs text | `.kiro/steering/draft-agent.md` (`draft_value` formula with risk penalties), `.kiro/steering/trade-analyst.md`, user docs | Update in the same release |

**Consistency test (required):** for a sample of players per league (prospects, a graduated
young MLB player, a minor-league veteran without a `prospect_fv` row, a draft-pool player),
every path (stored row, player page, trade calculator, draft board, farm report) returns the
same FV, Bust % and surplus.

### 7.4 Engineering requirements

| # | Requirement |
|---|---|
| R-E1 | Gate snapshots read a frozen `development_rates.json` (copied with the frozen data), never relearn from history; each evaluation run records the rates version |
| R-E2 | Performance budget: `fv_calc` ≤ 2× its current runtime (~7.6 s eMLB) with the year-by-year distribution |
| R-E3 | Cold start: new league or < 1 cycle of history runs on the prior (`w = 0`) with a report note; slow calendars (PPL) handled by the cycle rule; also a league whose only cycles contain an engine switch or an unobservable gap (eMLB as of Session 117) |
| R-E4 | **Revised (Session 117, after Phase 1 follow-up):** a whole annual cycle runs between two snapshots in the league's **quiet period**, the stretch after the regular season's last game (from the `games` table) and before the next spring rating update, one season apart. Each cycle then contains exactly one spring update and one summer. The original rule (snapshot → first snapshot on or after the same date a year later) let a cycle starting just before one spring end just after the next and count two spring updates (vMLB 2034-03-17 → 2035-04-06: closure at 17 .18 vs .43–.44 for the other cycles; veteran declines of −3.0 and −1.7 grade points in the two spring pairs). Leagues with no observed quiet period yet fall back to the old rule and the report says so |
| R-E5 | Invariant tests: FV non-decreasing in ceiling and in floor; hitter / pitcher levels on one scale; plus the §7.3 consistency test |


## Saturation anchors (Session 122)

`sat_top` is the p98 of the league's full-time WAR seasons (hitters PA >= 500, stints summed, over the calibration years; pitchers SP IP >= 100 / RP IP >= 40 by usage, blended WAR). `sat_bot` and `sat_mid` stay on the previous population (hitters: the latest qualified season, PA >= 300; pitchers: the seasons of the spine fit). A PA >= 500 population keeps only survivors: PPL's hitter p02 would be +0.36 WAR against -1.06, which is not a floor and breaks the sub-40 ladder. Evidence: STATUS.md 3d.
