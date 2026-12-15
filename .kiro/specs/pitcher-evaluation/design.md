# Pitcher Evaluation — One Model for Hitters and Pitchers

Status: SPEC (Phase B of the pitcher-evaluation session; Phase A research reviewed and approved by Thomas, decisions
recorded in §3). Supersedes `.kiro/specs/pitcher-outcome-distribution/` (its blocker, the composite→WAR clamp below 40,
is resolved by the run spine in §4). Release blocker G7 of `evaluation-model-finalization/design.md`. Core-model change:
small separately gated steps (§10), hitters byte-identical throughout, no push.

## 1. Why

Pitchers are still on the legacy path while hitters moved to a run-space spine, measured development rates and an
outcome distribution:

| | Hitters (today) | Pitchers (today) |
|---|---|---|
| Ratings → WAR | tool → wOBA → runs → WAR, per league, linear, no floor | grade-space composite → per-league table at composite 40–80, **clamped below 40** (93–97 % of pitcher prospects sit below 40) |
| FV | ladder grade of the mean of a peak-WAR distribution (D9) | `current + p_dev × gap` read off per-role OVR-era `FV_TO_PEAK_WAR_SP/RP` tables, RP cap 55, RP potential discount 0.85 |
| Development | measured league rates (Phase 3) | closure table swap only (Phase 3); no per-tool development |
| Surplus | expectation over the distribution; dev / certainty / option multipliers neutralized | legacy multiplier stack (dev × certainty × option × scarcity × RP discount) |
| Odds | Bust % / If it works / Star % from the distribution | `outcomes.career_outcome_probs` (3-scenario engine) |

Result: two valuation models in one release (eMLB hitter : pitcher prospect surplus 0.60 after Phase 3), the sub-40
clamp values a bust-outcome pitcher as a usable starter, and displays mix two vocabularies. This spec gives pitchers
the same machinery and the same FV definition.

## 2. Evidence (Phase A, frozen `baseline-s112`, read-only)

Scripts: `scripts/research/pitcher_common.py`, `pitcher_spine.py`, `pitcher_development.py`, `pitcher_performance.py`
(committed with this spec). League-seasons with an end-of-season ratings snapshot and a full MLB season: vMLB 2033 and
2034, PPL 1954 and 1955 (primary), eMLB 2033 (reference). Pitcher-season = MLB stats of the year (≥ 100 BF) with the
ratings of the end-of-season snapshot. Usage role: GS ≥ 50 % of G.

### 2.1 Ratings predict the run components

WLS, weights = BF, coefficient = percentage points of the rate per rating point (20–80), standard error in brackets:

| Outcome | Driver | vMLB 2033 | vMLB 2034 | PPL 1954 | PPL 1955 | eMLB 2033 | R² (range) |
|---|---|---|---|---|---|---|---|
| K % | stuff | +.448 (.017) | +.455 (.016) | +.288 (.016) | +.334 (.018) | +.424 (.015) | .66–.71 |
| K % | control | +.090 | +.086 | +.072 | +.082 | +.063 | |
| K % | movement | +.017 (n.s.) | +.011 (n.s.) | +.007 (n.s.) | +.030 (n.s.) | −.030 (n.s.) | |
| BB % | control | −.267 (.016) | −.278 (.014) | −.250 (.020) | −.239 (.019) | −.226 (.011) | .48–.55 |
| HR % | movement | −.098 (.010) | −.115 (.010) | −.090 (.011) | −.093 (.011) | −.112 (.008) | .23–.33 |
| BABIP | PBABIP rating (vMLB, PPL) | −.208 (.055) | −.141 (.046) | −.083 (.045) | −.111 (.044) | not in league | .03–.04 |

Sign stability: every term above has the same sign in all league-seasons that carry it. Only the K slope differs by
environment (PPL is lower), so the spine is calibrated per league, as for hitters.

- **Movement is HRA.** movement ≈ 0.83·HRA + 0.17·PBABIP (R² .93–.94); the engine already uses HRA as the movement tool
  when the league has it (`_extract_pitcher_tools`). HRA beside movement adds nothing consistent.
- **Stuff is mostly derived from the pitches.** stuff ≈ 0.47·best + 0.39·second + 0.04·third pitch (R² .88–.94; velocity
  adds ≤ .02). Pitch ratings are not an independent signal for stuff.
- **Arsenal depth adds nothing for runs.** Beyond stuff / movement / control, number of pitches ≥ 45, best pitch, third
  and fourth pitch: K % shows +.04 to +.06 per point for the best pitch (held-out R² gain +.018 on K %) but FIP and RA9
  gain ≤ +.005. Velocity and stamina show no rate effect (velocity tested only where the latest snapshot matches the
  season snapshot: 47–161 pitchers per league-season).
- **Linear below the MLB range.** Within-environment slopes on 2,700–3,600 MiLB pitcher-seasons per league match MLB:
  K~stuff +.43 to +.49 (MLB +.28 to +.46), BB~control −.26 to −.28 (MLB −.23 to −.28), HR~movement −.07 to −.09 (MLB
  −.07 to −.11); MiLB stuff p5–p95 is 25–50. Quadratic terms are small and inconsistent in size (BB~control convex
  +.1 to +.9 per 100 pt²), so none enters the spine. PPL's MLB K slope is lower than its MiLB slope, so the
  calibration uses MLB pitcher-seasons only, per league, like hitters.

### 2.2 From components to WAR

- The `war` column is FIP-based (slope −.11 to −.127 WAR per 9 IP per run of FIP, R² .79–.89); `ra9war` is RA9-based
  (slope −.10 to −.107, R² .82–.89). The app's pitcher WAR is their mean, so BABIP talent counts at half weight.
- **Starter offset:** at equal FIP or RA9, starters get +.046 to +.057 blended WAR per 9 IP (+.049 to +.064 on `war`,
  +.060 to +.071 on `ra9war`), in all five league-seasons. This is WAR accounting (role replacement level), not a rate
  effect.

Held-out R² of blended WAR per 9 IP (fit on the other seasons of the same league, slopes only; cross-league training in
brackets), 4 primary league-seasons, mean:

| Inputs | Mean R² | vMLB 2033 | vMLB 2034 | PPL 1954 | PPL 1955 |
|---|---|---|---|---|---|
| stuff + movement + control | .368 | .349 [.346] | .255 [.242] | .415 [.413] | .453 [.465] |
| + PBABIP | .384 | .367 | .270 | .415 | .483 |
| + role (SP) | .431 | .411 | .314 | .500 | .500 |
| + PBABIP + role | **.438** | .423 [.403] | .324 [.301] | .488 [.481] | .515 [.530] |
| + best pitch | .423 | .429 | .335 | .448 | .477 |
| + pitch count | .442 | .429 | .327 | .494 | .517 |

Legacy tool-only composite → linear: .32–.41 (same as plain tools). The legacy problem is the sub-40 clamp and the
missing role/PBABIP terms, not MLB-range accuracy. Slopes transfer across leagues almost unchanged (bracketed numbers).
R² ceilings near .45 are single-season noise.

**Two numbers for the BABIP term and HBP** (same pitcher-seasons): regressing RA9 on FIP (per 9) and hits on balls in
play per 9 gives the FIP coefficient .81–.99 and **ρ = .48–.57 runs per hit on a ball in play** (se .02–.04; vMLB .51 /
.49, PPL .56 / .57, eMLB .48). HBP is .5–1.1 % of BF and unrelated to control (slope −.008 to +.004 pp per point, none
significant), so it is a league constant, not a rating-driven rate. League means: BF/IP 4.28–4.38, BIP/IP 2.75–3.32,
BABIP .271–.299.

**Tails of the WAR range (for §4.5).** Blended season WAR of full-time pitchers (SP: GS ≥ 50 % of G and IP ≥ 100; RP:
IP ≥ 40) and what the linear spine says for the bottom of the ratings:

| League-season | SP n | SP p02 / p50 / p98 | RP n | RP p02 / p50 / p98 | Linear spine, all tools 30: SP at 160 IP / RP at 60 IP | All tools 40 |
|---|---|---|---|---|---|---|
| vMLB 2033 | 115 | −0.41 / 2.64 / 5.36 | 175 | −1.58 / 0.55 / 2.89 | −3.99 / −1.86 | −0.88 / −0.69 |
| vMLB 2034 | 128 | −0.33 / 2.11 / 6.02 | 197 | −1.12 / 0.63 / 3.14 | −2.88 / −1.42 | −0.41 / −0.49 |
| PPL 1954 | 60 | −0.40 / 3.08 / 9.10 | 50 | −1.21 / 0.41 / 3.37 | −2.57 / −1.43 | −0.13 / −0.51 |
| PPL 1955 | 65 | −1.38 / 3.12 / 10.84 | 58 | −1.78 / 0.44 / 2.37 | −3.18 / −1.66 | −0.41 / −0.62 |
| eMLB 2033 | 146 | −0.27 / 2.44 / 7.49 | 204 | −1.22 / 0.36 / 2.72 | −2.57 / −1.42 | −0.36 / −0.59 |

A stuff-30 starter at full innings is −2.6 to −4.0 WAR on the linear spine against a full-time p02 of −0.3 to −1.4
(survivors only, but no team gives that pitcher 160 innings). The bottom must bend as it does for hitters.

### 2.3 Role

Residual K %, BB %, HR %, RA9 by usage role and number of pitches ≥ 45 (after the pooled rating fit): K % within ±0.5 pp
with no consistent sign (no relief stuff effect, including RPs with 0–2 pitches); BB % about +0.3 pp for RPs in vMLB,
PPL and eMLB; HR % and RA9 inconsistent. Role changes volume and the WAR offset, not the rates.

IP per MLB pitcher (GS ≥ 10 for starters), by league-season:

| | SP mean IP | SP IP per stamina point | RP mean IP | RP IP per stamina point |
|---|---|---|---|---|
| vMLB 2033 / 2034 | 165 / 158 | +.88 (.35) / +.86 (.29) | 66 / 65 | +.54 (.15) / +.75 (.12) |
| PPL 1954 / 1955 | 192 / 201 | +1.85 (.71) / +.57 (.65) | 60 / 55 | +.87 (.30) / +.55 (.24) |
| eMLB 2033 | 165 | +.68 (.28) | 69 | +.84 (.14) |

Quality adds IP (about ±6–12 IP per standard deviation) but is not modelled (decision 5). Role is not a stamina threshold:
vMLB starters run with stamina as low as 35 (share of starters by stamina: 6 % below 40, 31 % at 40–45, 44–64 % above).

### 2.4 Development by tool and pitch

Cycles: vMLB 2033-10-04 → 2034-10-07 and 2033-11-13 → 2034-11-04 (one season, label 2034; the 2034-03-17 cycle is excluded
by the 2034-11 → 12 engine switch); PPL four cycles in seasons 1954 and 1955 (1953-04 → 1954-03 excluded: 280-day gap).
eMLB has no usable cycle. Quiet-period cycles, released players kept, noise-corrected, top 1 % gainers trimmed, bootstrap
ranges on every rate in the script output. Rates are shares of the rating's own gap per year, pooled vMLB + PPL:

| Rating | Growth 17–19 | 20–22 | 23–24 | 25–26 | Revision 17–19 | 20–22 | 23–24 | 25–26 | Closure by 27 from 19 (cuts / growth only) |
|---|---|---|---|---|---|---|---|---|---|
| Stuff | +.076 | +.175 | +.147 | +.073 | −.033 | −.028 | −.062 | −.325 | .65 / .70 |
| Movement | +.036 | +.096 | +.103 | +.095 | −.057 | −.052 | −.068 | −.318 | .44 / .55 |
| HRA | +.023 | +.091 | +.118 | +.104 | −.058 | −.060 | −.065 | −.287 | .44 / .56 |
| Control | +.019 | +.096 | +.095 | +.110 | −.088 | −.068 | −.079 | −.282 | .41 / .55 |
| PBABIP | +.050 | +.211 | +.419 | +.409 | −.276 | −.504 | −.477 | −.474 | n ≤ 303 beyond 19 (see below) |
| Unit (mean of three) | +.045 | +.123 | +.110 | +.068 | −.055 | −.039 | −.044 | −.280 | .50 / .57 |
| Fastball | +.106 | +.186 | +.140 | +.091 | −.014 | −.023 | −.097 | −.271 | .68 / .74 |
| Sinker | +.062 | +.144 | +.129 | +.087 | −.029 | −.027 | −.034 | −.262 | .60 / .65 |
| Slider | +.078 | +.131 | +.119 | +.083 | −.020 | −.014 | −.039 | −.246 | .60 / .64 |
| Curveball | +.052 | +.132 | +.095 | +.055 | −.032 | −.016 | +.005 | −.288 | .54 / .58 |
| Changeup | +.007 | +.070 | +.083 | +.016 | −.033 | −.023 | −.018 | −.283 | .35 / .38 |
| Splitter | +.051 | +.123 | +.116 | +.134 | −.043 | −.013 | −.012 | −.205 | .59 / .65 |
| Cutter | +.056 | +.162 | +.116 | +.109 | −.022 | +.007 | −.010 | −.232 | .64 / .67 |
| Other pitches (best of 5) | +.060 | +.108 | +.100 | +.083 | −.029 | −.021 | −.007 | −.233 | .54 / .59 |

- The planning-session first look is confirmed: changeup +.007 / +.070 vs fastball +.106 / +.186 at 17–19 / 20–22; pitch
  potentials are stable until 23–24 and fall to the current level at 25–26 (the hitter age-25 pattern).
- Signs and ordering agree across the two leagues (per-league table in the script output); PPL runs slower than vMLB
  at 20–24 for movement, HRA and control.
- **PBABIP does not develop** (n 3,495 at 17–19, 303 at 20–22: almost no pitcher has a gap of 3+ points later). Treated as fixed (decision 1).
- **Per-tool beats the unit rate on mean error, not RMSE.** Held out by league (rates from the other league, players
  17–24, change in current rating, mean error of observed minus predicted growth in points):

  | | stuff | HRA | control |
  |---|---|---|---|
  | unit rate applied to the tool's gap, scored vMLB / PPL | +0.73 / +0.35 | +0.01 / −0.63 | −0.01 / −0.57 |
  | tool's own rate, scored vMLB / PPL | +0.27 / −0.14 | +0.42 / −0.26 | +0.30 / −0.23 |
  | mean observed growth, vMLB / PPL | +1.56 / +1.49 | +1.12 / +0.78 | +0.90 / +0.64 |

  RMSE differs by ≤ 3 % between the two (stuff 2.884 vs 2.980 vMLB, 3.000 vs 2.964 PPL; no-development baseline 3.366 / 3.291).
  The unit rate under-predicts stuff growth by half its mean and over-predicts control and HRA in PPL: the tools differ
  in how fast they close and feed different run components (K, HR, BB), so FV and surplus need the per-tool rates.
- **Pitch mix does not change stuff development beyond the stuff rate (research check after step 3,
  `scripts/research/pitch_mix_test.py`).** Feature: the stuff-gap-weighted mix of the pitchers' top-three pitch rates minus the
  stuff rate (weights .47 / .39 / .04 on each pitch's potential gap), age-band controls, weights = stuff gap; pass rule decided
  before running (same sign in both leagues, pooled |t| > 2, held-out error reduced both ways). Growth: vMLB +.25 (t 1.6), PPL
  −.04 (t −0.5), pooled +.23 (t 3.4); held-out error removed −0.01 % / +0.00 %: **fails** (sign differs). Revision: +.80 (t
  2.9), +1.96 (t 7.8), pooled +1.41 (t 5.9), the same sign, but held-out error removed +0.03 % / −0.15 %: **fails** (no
  out-of-league gain). Sub-group of pitchers whose top-two-pitch potential gap is ≥ 50 % changeup (n 4311 / 2063 / 653 / 288
  by band): stuff growth .070 vs .081 at 17–19 and .161 vs .180 at 20–22, big potential cuts .21 vs .16 at 20–22, the same or
  better at 23–26; medians and stall shares match the rest. No model change; the changeup finding stays an
  `outcome-presentation` display item.
- **Per-pitch rates add nothing beyond per-tool rates.** Predicting the stuff change from per-pitch rates (each pitch
  moves by its own rate, stuff re-derived from the top 3 pitches) gives RMSE 3.163 (vMLB) / 3.062 (PPL) against 2.885 /
  3.029 for the stuff rate and 2.985 / 2.999 for the average of the two. Pitches stay display and arsenal inputs; the
  changeup finding goes to `outcome-presentation` as a display item.

### 2.5 Performance relative to ratings (D8)

Pitcher prospects aged 17–25, gap ≥ 3, < 50 MLB IP, ≥ 40 MiLB IP at one level the season before a clean cycle
(vMLB 2033 n 959, PPL 1953 n 352, PPL 1954 n 522). perf = −(FIP − environment mean FIP) in runs per 9; resid = perf minus its
regression on current ratings (sd .75–1.0 runs). Outcomes: next-cycle growth and potential change as shares of the gap.

| League-season | Growth per run of FIP | Potential per run | Young-for-level (growth) | resid × young (growth / potential) |
|---|---|---|---|---|
| vMLB 2033 | +.039 (.012) | +.018 (.014) | +.021 (.006) | +.001 / +.005 |
| PPL 1953 | +.022 (.016) | +.045 (.022) | −.000 (.014) | −.006 / +.002 |
| PPL 1954 | +.065 (.012) | +.064 (.015) | +.013 (.008) | −.006 / −.009 |

Same sign in 6 of 6 fits; held-out error removed +0.3 to +1.6 % (growth), −0.05 to +0.6 % (potential); no age shaping.
Same conclusion as hitters (D8): real, small, linear, symmetric.

### 2.6 Evidence limits (carried into the build)

1. About three league-seasons of ratings: spine slopes rest on four primary league-seasons, development on vMLB (one
   season) and PPL (two). Rates are priors, shrunk by the Phase 2 blend.
2. eMLB: no usable development cycle (it runs on the prior) and no HRA / PBABIP ratings (its spine drops those terms,
   and its movement tool is the movement rating). Its movement development therefore comes from the movement-rating
   rates measured in vMLB and PPL, not the HRA rates (§5.1).
3. Velocity, platoon splits and hold exist only in the latest snapshot (`ratings`), so they were tested only where the
   three core tools had not changed since the season snapshot (vMLB 2034: 72 pitchers, PPL 1955: 161). No effect found;
   not in the model.
4. `ratings_history` has no potential stamina: stamina enters IP volume at its current value and is held flat over
   development. Whether stamina develops is unmeasured.
5. WAR/9 R² is capped near .45 by single-season noise; spine coefficients are validated by held-out slope transfer, not
   by R².
6. PPL's MLB K slope is lower than its MiLB slope (.28–.33 vs .45–.49); the per-league MLB fit is used.
7. Re-grades are engine switches (Phase 1); the spine uses season-end snapshots before the switches (vMLB 2034-10-07,
   PPL 1954-11-08 / 1955-10-09, eMLB 2033-09-05).
8. Pitch-level and two-way considerations are out of scope (§12).
9. Pitch mix and potential revision (`pitch_mix_test.py`, 6413f03): changeup-led arms take more large potential cuts at
   20–22, same sign in both leagues (in-league t 2.9 / 7.8), but the effect does not transfer between leagues. Not in the
   model; retest for pitch-mix effects on potential revision when a second clean season exists.
10. vMLB hitter : pitcher FV gap (step 3 review; `pitcher_imbalance_report.py`, `pitcher_ceiling_lookback.py`,
    `pitcher_level_check.py`): no spine change. Of the MLB seasons at 2+ WAR that came through the prospect pool, the
    pitchers were already visible at a 2-WAR ceiling (vMLB 81 %, PPL 97 %, hitters 76 %), and a raise beyond gap-scaled
    revision created that ceiling once in each league. The gap sits in near-ready players (AAA and MLB-level rookies: vMLB
    69 of the 100 FV 50+ hitters against 8 pitchers), and in their current ratings (vMLB near-ready starters 40 / 40 / 40 at
    the median against MLB pitchers' 45 / 50 / 50); no single spine part moves the count by more than three. At FV 45+ the
    near-ready gap is modest (hitters 43 %, starters 32 % of their near-ready pools); the FV 50 line amplifies it, because
    the near-ready starters cluster just under it. The lookback window is short (79 % of vMLB's 2+ WAR starter seasons
    belong to pitchers established before history begins); re-run it when the history is longer.
11. Potential revision across the draft boundary (step 4 report, `draft_boundary_revision.py`, report only): draftees aged
    17–19 lose more potential between the last pre-draft and the first post-draft snapshot than professionals of the same
    age over the same snapshots, for both player types (PPL pitchers −1.1 to −1.6 points per tool, hitters −1.3 to −2.3;
    vMLB pitchers stuff −0.9 and control −0.6, hitters gap −1.4 and eye −1.0; the share cut by 5+ about doubles). At 20–22
    the difference is small and mixed; eMLB ratings barely move in either group. A level effect for both player types:
    for Phase 4 (league-season and level terms), not this spec.
12. Pitcher share of prospect surplus (step 5 report, accepted as a measurement at the step 5 review): vMLB pitchers hold
    17.0 % of prospect surplus against 43.4 % of MLB WAR (PPL 36.3 % vs 45.4 %, eMLB 40.8 % vs 42.7 %; with the RP
    surplus discount, before its removal). It is the item 10 finding in dollars: vMLB's near-ready starters carry current
    ratings below MLB pitchers', so few reach the FV 50+ tiers where most surplus sits, while the prospect pool feeds the
    future good pitchers it shows. Not tuned. The share is re-reported after step 6 (performance modifier) and step 7
    (established pitchers). After the RP surplus discount was removed it is 19.4 % (PPL 37.2 %, eMLB 42.0 %); step 6
    left it unchanged (the modifier is held).
13. Performance modifier held (step 6 review, §5.3): it failed V-D1 held out by league (pinball loss worse in both
    directions), vMLB's own coefficient is +.011 (se .011), and its effect on FV is one-sided. Measured each season,
    not applied. For hitters, D8 must pass the same held-out pinball test before it replaces PAC (finalization Phase 4).
14. Selection growth (step 6 report, not modelled): pitchers with a qualifying minor-league line (≥ 40 IP at one level)
    grow .07–.16 of the gap a year more than the drawn rows' mean in vMLB, whatever their residual (stuff +.067 to
    +.086, movement +.116 to +.157, control +.131 to +.164; PPL smaller, −.01 to +.11). A pitcher who gets innings is a
    pitcher his organization develops: a selection / playing-time effect, not a performance one. Phase 4 checks whether
    hitters with a qualifying line show the same.
15. Reliever arbitration term (step 7 review C): at equal WAR record, vMLB's arbitration awards pay relievers less than
    starters (ln-salary term −.426, t −3.4). eMLB's run the other way (+.215, t 1.5). This is league-specific and not
    modelled: one curve serves both roles. Against the awarded salaries, the fit priced at the projected WAR pays vMLB
    starters 1.01 of actual and relievers 0.80; eMLB 0.96 / 0.83 (`scripts/research/arb_award_check.py`).
16. PPL bullpen (step 7 review D, accepted at 2.36× actual relief WAR): the per-arm held-out reliever projection is
    unbiased in PPL (veterans +0.06). The gap is PPL's relief usage: 26 % of innings, spread over weaker arms (10 used a
    team), against the depth chart's best-projected eight.
17. MiLB level discounts never written (step 8 review). PAC, the stat risk modifier and the player page's MiLB panel
    weight each minor-league season by `MILB_LEVEL_DISCOUNTS` from `model_weights.json`, default `{}`. No code has ever
    written that key (`git log -S MILB_LEVEL_DISCOUNTS`: only readers, from f0537e6 on 2026-08-01; that commit put the
    values into the league data files by hand, and `calibrate`, which rewrites `model_weights.json` whole on every
    refresh, dropped them). No stored league file carries it (79 copies under `data/`, the oldest from 2026-11-04).
    Checked on frozen copies (baseline-s112), main (58031ea) and this branch alike: PAC and the stat risk modifier
    change no prospect, and the panel shows for 0 of 6 hitter prospects with a 150+ AB minor-league season in PPL and
    eMLB; with the archived spec's discounts injected, 708-742 PPL and 1,207-1,234 eMLB hitter prospects change and
    the panel shows for 6 of 6. vMLB is inert either way (no minor-league averages in its settings). So D8 is "add a
    performance modifier or not", not "replace PAC"; removing the PAC / stat-risk path is a no-op to confirm with
    eval_baseline (finalization Phase 4). The panel now shows the performance-vs-ratings line at the level played
    most in the prior season (FIP for pitchers, OPS for hitters; `service.milb_performance`), which needs no discount
    table. The discounts are not written.

## 3. Decisions (approved by Thomas after Phase A)

| # | Decision |
|---|---|
| P1 | **Spine inputs:** stuff, movement (HRA where the league has it, else the movement rating), control, PBABIP. PBABIP is **fixed** (no development; it enters floor and ceiling at the same value). A league without HRA / PBABIP drops those terms in its own fit (eMLB). |
| P2 | **Role:** the assigned bucket from the role label and usage (GS ≥ 50 % of G); never a stamina threshold. One rate spine for SP and RP; role sets IP volume and the +0.055 WAR/9 starter offset. No relief stuff boost (none measured). SP→RP conversion stays deferred. |
| P3 | **Development:** per-tool rates (stuff / movement / control) under the Phase 2 blend and leave-one-out prior, **drawn jointly** per player-year as empirical (stuff, movement, control) triples, so the correlation between tools survives into the distribution. Pitches stay display / arsenal inputs; the changeup finding goes to `outcome-presentation`. |
| P4 | **Performance modifier (D8):** linear, symmetric on growth and potential revision, pooled prior about +.04 / +.04 per run of FIP, shrunk and IP-weighted, no age shaping. |
| P5 | **IP volume:** league role mean + measured stamina slope; no quality-dependent IP; current stamina only (limit recorded, §2.6). |
| P6 | Evidence limits carried into the spec (§2.6). |
| P7 | **One absolute FV ladder** for hitters and pitchers (D9: FV 50 = 2.0 WAR, same Regular / Star thresholds), replacing the per-role calibrated SP / RP FV tables and the RP cap of 55. Relievers grade lower naturally. Value grades for relievers stay position-relative (Session 95); this changes FV only. |

Recommended by this spec, for review (§11): R-C3 "If it works" definition, RP surplus discount, accuracy / platoon penalties
unchanged, draft-pool role fallback, established-pitcher stat-WAR weight.

## 4. The run spine

Pure module `evaluation/pitcher_runs.py` (no I/O). Per league, from MLB pitcher-seasons (BF ≥ 100, season-end snapshot,
usage role) — written by `calibrate` into `tool_weights.json` under `pitcher_run_space`:

0. **Movement tool.** `movement_tool` ∈ {`hra`, `movement`}, recorded in `pitcher_run_space`: `hra` when the league
   carries the HRA rating (vMLB, PPL), else `movement` (eMLB). M below is that tool, in the spine, the development rates
   (§5.1) and the inputs loader.
1. **Rate fits** (WLS, weights = BF, on 20–80 ratings, linear, no interactions):
   `K% = a + b_S·S + b_C·C`, `BB% = a + b_C·C`, `HR% = a + b_M·M`, `BABIP = a + b_P·P` (S stuff, M movement tool, C
   control, P PBABIP). A term enters only if its sign is the same in every fitting league-season and its pooled |t| > 2;
   the K~control and HR~control terms are tested by that rule, nothing else is added (arsenal, velocity, stamina and
   the quadratic BB term failed or were not evidenced, §2.1). Leagues without P fit without it. HBP is not a fitted
   rate: `h = HBP/BF` is the league's mean over the fitted pitcher-seasons.
2. **Runs per 9 (`xruns9`).** With `x9 = BF/IP` the league's batters faced per inning over the fitted pitcher-seasons
   (4.28–4.38 in Phase A), `q = BIP/IP` its balls in play per inning (2.75–3.32), `BIP = AB − K − HR + SF` as in
   BABIP, and the predicted rates `K̂, B̂B, ĤR, BABIP^` from step 1:

   ```
   fip9   = (13·ĤR + 3·(B̂B + h) − 2·K̂) · x9              # FIP weights; HBP counts as a walk, at the league constant h
   babip9 = ρ · 9 · q · (BABIP^ − BABIP_lg)               # extra hits on balls in play, per 9 IP, times runs per such hit
   xruns9 = fip9 + ½ · babip9 − league_mean(fip9 + ½ · babip9)
   ```
   `ρ` (runs per hit on a ball in play, .48–.57 in Phase A) is fit per league by the RA9 regression of §2.2 and shrunk
   toward .52 when its standard error exceeds .05. The ½ is the blend: the app's pitcher WAR is the mean of `war`
   (FIP-based, ignores BABIP) and `ra9war` (RA9-based, counts it), so BABIP talent enters at half weight. A league
   without a PBABIP rating has `babip9 = 0`. The constant h and the league means are recorded in `pitcher_run_space`.
3. **WAR per 9 IP:** `war9 = −β·xruns9 + δ_role + c`, β, δ_SP and the intercept c fit per league on the same
   pitcher-seasons (β = .11–.127 in Phase A, δ_SP = +.046 to +.057 blended; shrunk toward those pooled values when a
   league has < 2 seasons). δ_RP = 0 by definition: the starter offset is the difference.
4. **IP volume:** `IP = IP_role(league) + s_role · (stamina − mean stamina of the role's MLB pitchers)`, `s_role`
   the measured slope (SP about +.9, RP about +.7 IP per point, shrunk toward the pooled value). No quality term (P5).
5. **Linear WAR and its tails.** `war_lin = war9 · IP / 9` is linear in the ratings all the way down (§2.1) and is used
   for ranking and for the floor and ceiling WAR (tool grade of current and potential ratings). The value tails bend at
   both ends with the **same** `saturate_war` function the hitters use (`evaluation/facet_runs.py`: tanh toward `sat_top`
   above `sat_mid`, toward `sat_bot` below it, centre and slope preserved): every distribution path's peak WAR is
   `saturate_war(war_lin, anchor_role)` before FV, odds and surplus read it. Anchors `sat_bot` / `sat_mid` / `sat_top`
   (p02 / median / p98) are fit **per league and per role** from MLB pitcher-seasons with the filters of the hitter
   anchors (full-time role players over the calibration years; SP: GS ≥ 50 % of G and IP ≥ 100, RP: IP ≥ 40; blended
   WAR) and written under `pitcher_run_space.sat.SP` / `.RP`, each with a bootstrap 5–95 % range (400 resamples,
   fixed seed). A role with fewer than 40 pitcher-seasons uses the **pooled** values (constants `PITCHER_SAT_POOLED`:
   p02 / median / p98 over all full-time pitcher-seasons of the role in the five Phase A league-seasons, SP n 514 and RP
   n 684: SP −0.34 / 2.55 / 8.05, RP −1.40 / 0.53 / 2.84).

   **Shrunk bottom anchor (step 1 review).** The p02 rests on 2–7 pitchers per role, and its bootstrap sd is .19 / .87 /
   .37 (SP: vMLB / PPL / eMLB) and .25 / .28 / .16 (RP), as large as the spread between leagues. So `sat_bot` is also
   stored shrunk toward the pooled value: `sat_bot_shrunk = w · league + (1 − w) · pooled`, `w = n_role / (n_role + k)`,
   **k = 200** (`PITCHER_SAT_SHRINK_K`; w .35–.65 at the observed role samples of 108–372). Same treatment for SP and RP.
   Both versions stay in `pitcher_run_space.sat` (`sat_bot`, `sat_bot_shrunk`, `sat_bot_w`, `sat_bot_pooled`) and
   `anchor_of(space, sp, bottom)` serves either. **Decision (step 4 gate): the shrunk bottom anchor.** On the frozen
   leagues the two differ only for PPL starters (FV 50+ 92 vs 88, surplus $27.5M vs $24.5M; PPL's own SP p02 is −1.25 on
   a small sample against −0.69 shrunk). The evaluation always reads the shrunk anchor (`anchor_of`'s default); the
   league's own stays in `pitcher_run_space.sat` for reports only. The median and the top anchor stay
   per league. Limit: the pooled value contains the league's own seasons; leaving the league out moves the pooled
   bottom by at most .07 (SP) / .14 (RP). The one absolute FV ladder keeps its FV-20 floor from the league's hitter
   `sat_bot` (`war_floor`); only value paths use the pitcher anchors.

`calibrate` also writes the fitted coefficients' standard errors and the number of pitcher-seasons so the report can
flag a thin league. The legacy `COMPOSITE_TO_WAR` SP / RP tables and the per-league `FV_TO_PEAK_WAR_SP/RP` tables are
retired for FV and surplus (migration: code degrades to the pooled spine until a league's next calibrate, as hitters did).

## 5. Development and the outcome distribution

### 5.1 Measurement (extends `data/development_rates.py`, rates version +1)

Per league, pitcher rates are measured per tool (stuff, movement tool, control) with the same cycles, exclusions,
released-as-stalled rule, noise correction and trim as the unit rate. The stored per-season rates gain, per age, the
three tools' growth and revision (shares of the tool's own gap per year) and an **empirical joint sample**: for each
age band, a deterministic stratified set of at most 256 (growth_S, rev_S, growth_M, rev_M, growth_C, rev_C) triples
taken from observed player-years (sorted by the sum of the three growth shares, evenly spaced). Phase 2 blending applies
to the weights: league and leave-one-out-prior triples are pooled with weights `w` and `1 − w`
(`w = S / (S + 2)`), the same once-per-season update and per-age minimum of 40 players. PBABIP has no rates (P1).
The pooled unit rate stays in the file for the report and the V1 comparison.

**Two movement definitions in the prior.** `DEVELOPMENT_PRIOR` stores the pitcher rates and joint triples for **both**
movement tools, each measured in vMLB and PPL (both leagues carry both columns): `hra` and `movement`. They differ
(growth at 17–19 / 20–22: movement +.036 / +.096, HRA +.023 / +.091; §2.4), so a league uses the definition of its own
`pitcher_run_space.movement_tool`: vMLB and PPL use `hra` (leave-one-out: each from the other's), eMLB uses `movement`
(it has no HRA rating and runs entirely on the pooled vMLB + PPL movement-rating rates until it completes a clean
season, when its own movement-rating rates are blended in as usual). A league's own measured rates are always for the
tool it uses. Stuff and control have one definition.

### 5.2 The distribution (shared machinery)

**Joint rows on empirical marginals (rates version 7; replaces step 3's quantile + gamma mapping).** Measurement stores,
per league, season, tool, coordinate (growth / revision) and age band, the **empirical marginal**: 128 evenly spaced values
(the value at cumulative weight `(i + 0.5) / 128`) of the annual shares of the full per-tool population (the stored per-tool
rates' population: per age the top `trim_top` of growth shares dropped, weighted by each observation's gap, so the marginal
averages the band's gap-weighted rate). The prior stores the same per source league and pooled. The reader mixes the league's
seasons (weight `w`, shared equally) with the prior's marginal (`1 − w`) as a weighted mixture and assigns its values to the
band's blended joint rows in the rows' rank order within each coordinate (ties broken in a fixed per-coordinate order), so
the rank correlations are kept by construction and each coordinate's values are the marginal's exactly; growth ≤ 1 + revision.
No gamma bend and no quantile interpolation. `restore_dependence` (re-pairing within each coordinate) runs only for a band
where a drawn Pearson correlation then misses the real rows' by more than .05 (`REPAIR_MISS`); on the frozen leagues that is
11 of 12 band-league cells (largest miss before re-pairing .149).

**Per-age marginals (rates version 8; step 3 review).** One marginal per band left single ages up to .08 from their own
stored rate (stuff growth at 19). Measurement now also stores a marginal per season, tool, coordinate and **age**, where the
age has at least 40 kept players; an age with fewer uses its band's marginal (in each season and in the prior, which carries
an age entry only where a source season had one). The reader gives each age the band's joint rows on that age's blended
marginals (same rank assignment, same re-pairing rule), and paths draw the age's rows. On the frozen leagues every age of
vMLB and PPL has its own marginal (smallest age population 49, vMLB control); the worst single-age gap to the stored blended
rate drops from .079 to .039.

**Grading floor (step 4).** FV 20 sits at the league's hitter `sat_bot` (vMLB −1.00, PPL −1.06, eMLB −1.44). Where that
floor is above the sub-40 ladder's FV-25 WAR (−1.2), `fv_from_peak_war` runs backwards below the floor. Hitters never get
there (their saturated WAR stays above `sat_bot`); relievers can (their own bottom anchor is −1.3 to −1.5), so the pitcher
grade clamps the distribution mean at the floor before the ladder (a mean at or below it is FV 20). The shared function is
not changed at this step: its inverse (`peak_war_from_fv`) has the same kink between FV 20 and 25, and the hitters' penalty
shift prices points through it, so changing it would move hitter surplus (V-F). Recorded for Phase 4.

**Known miss: the growth cap under rank assignment (accepted, step 3 review).** Rank assignment pairs high growth values with
deep cuts that never occur together in the real rows; the cap `growth ≤ 1 + revision` then trims them, so drawn growth sits
below its marginal at the oldest ages, where growth is small and cuts are large. Rates version 7: vMLB control growth at
25–26 drew .015 below the own-rate band rate (gate .012), accepted as known. Rates version 8 (per age): the own-rate gaps are
within .012 except growth at 24–26 (vMLB movement .032 at 24, stuff .015 at 25, control .017 at 25; PPL stuff .022 at 25,
control .017 at 26). The marginals themselves are within .011 of the rates; every excess is the cap. **Accepted as known
(review of rates version 8):** the growth shortfall at 24–26, up to .032; no cap-aware assignment is built.

New pure core `evaluation/development_paths.py`, **generic in the rating vector** (a pitcher passes 3 tools, a hitter
Phase 4 passes one bat unit or four tools; nothing in the core names a tool): for each year from the player's age to the
end of development (`development_end_age`), draw a joint tuple of (growth, revision) shares from the age's sample and
update each rating's remaining gap. With shares of the gap at the start of the year, the gap multiplies by
`1 + r − g` each year and the current rating gains `g · gap`, so after the last year

```
peak_cur_t  =  cur0_t + gap0_t · F_t,path        F_t,path = Σ_y g_y · Π_{j<y}(1 + r_j − g_j)     (per year, g clamped to 1 + r)
peak_pot_t  =  pot0_t − gap0_t · (1 − M_t,path)  M_t,path = Π_y (1 + r_y − g_y)
```

`F` and `M` depend only on the age, the league's rates and the path, not on the player's ratings or gaps. They are
computed once per league and start age (N paths, deterministic: a fixed low-discrepancy index over the weighted
tuples, N = 512 to start), so a player costs N multiply-adds per tool plus the spine, and results are reproducible.
Ratings are bounded to 20–80 after the update. Years are independent by default (D4: add measured reversal only if V1
shows independent years mispredict). **Phase 4 moves hitters onto this core (release-blocking, §10): the core must
need no change for it.**

`evaluation/pitcher_dist.py` maps each path's (stuff, movement, control) with the player's fixed PBABIP through the
spine (§4) to `war_lin`, applies `saturate_war(war_lin, anchor_role)` (both ends bend, §4.5) to get the path's peak WAR,
and returns the existing `OutcomeDist` interface (`mean_war`, `p_at_least`, `quantile`, `points`), so surplus pricing
and every consumer are unchanged in shape. The floor / ceiling are the linear tool-grade pitcher spine WAR of current
and potential ratings (never stat-affected, Session 102; ranking and display use them unsaturated). Prospect-only:
established players with MLB stat confidence use the player-value path (§7.3). Level / age context fades only what
remains to be developed, as for hitters.

**Performance modifier and the tables (step 6; superseded: the modifier is held and the grid removed, §5.3).** The
modifier (§5.3) shifts a player's growth and revision shares by
`Δ_g`, `Δ_r` (each up to ±.15 a year), so one `F` / `M` table per age no longer serves every player. Step 6 builds
`F` and `M` per age on a grid of `Δ_g × Δ_r` (about 7 × 7 from −.15 to +.15) and interpolates per player (bilinear).
The step reports the interpolation error against an exact per-player rebuild on 200 sampled prospects per league: mean
WAR and P(peak ≥ FV-50 WAR); pass if within 0.02 WAR and 0.5 pp. The 2× `fv_calc` gate applies at step 6 as well.

**Runtime.** The factorization makes the per-player cost N × (3 multiply-adds + one spine + one `tanh`). Measured in
pure Python on this machine: 3,000 prospects × 512 paths = 0.29 s (256 paths 0.14 s), against `fv_calc`'s ~8 s on
eMLB. The project's runtime dependency is Flask only (`requirements.txt`, the launcher install), so the core is pure
Python; numpy is not added to the install. The gate (§10 step 3) still reports wall time per league and fails if the
whole `fv_calc` more than doubles on any league; the fallback is a smaller N (accuracy cost reported against N = 512).

### 5.3 Performance modifier (P4)

`perf = −(FIP − environment mean FIP)` at the level the pitcher pitched most (≥ 40 IP, prior season), residualized on
current ratings through the league spine (expected FIP from the ratings), clamped to ±2.5 runs. Shift to each tool's
growth and revision share: `Δ = β · resid · IP / (IP + IP₀) · (1 − stat_confidence)`, β pooled prior +.04 growth /
+.04 revision per run, learned per league under the same shrinkage, `IP₀ = 60`, total shift bounded to ±.15 per year.
Linear, symmetric, same for all ages. `compute_performance_adjusted_ceiling` (PAC) and `compute_stat_risk_modifier` are
not used for pitchers. Built as its own gated step (§10 step 6) after the base distribution, so its effect is reported on
its own.

**As built (step 6).** `evaluation/pitcher_perf.py` (pure: FIP core, residual fit, `perf_shift`, `blend_beta`) and
`data/pitcher_perf_data.py` (the population: every pitcher with a ≥ 40 IP line at his most-pitched MiLB level, under 50
MLB IP through that season; environment FIP = the IP-weighted FIP of all of that league's pitchers). The residual is
perf minus its least-squares fit on the spine's FIP core from the ratings (`expected_fip_core`: the spine's K / BB / HR
rate fits), fitted over that whole population, so the service path and the batch get the same residual for a player.
The prior season is the current year once it holds at least 90 % of the median earlier season's regular-season games,
else the year before. Measurement (rates version 9, `development_rates.measure_pitcher_performance`): per season, the
cycle that follows it, prospects 17–25 with all three tools observed and a mean gap ≥ 3; growth and revision as the
summed change over the summed gap, per year; least squares on age, gap, current, young-for-level and the residual.
β = the league's seasons (each ≥ 60 prospects, inverse-variance pooled) blended with the prior by `s / (s + 2)`.
The shift was applied to every year of the path (the design's reading: yearly rates shifted), interpolated on a 7 × 7
grid (since removed, see below). Measured on the frozen leagues: vMLB 2033 n 642, growth +.011 (.011), revision +.004 (.012); PPL
1953 n 285, +.013 / +.058; PPL 1954 n 452, +.049 / +.046; eMLB has no usable cycle and runs on the prior. Blended: vMLB
+.030 / +.028 (w .33), PPL +.038 / +.045 (w .50). The residualization does not change the fit (on the same sample, the
residual on the spine and the residual on the mean current rating give identical coefficients, correlation 1.00); vMLB's
coefficient is below Phase A's (+.039 / +.018, n 959) because the sample is the development rates' (every tool with its
own minimum gap, noise-corrected shares), not Phase A's mean-gap sample.

**HELD at the step 6 review (Thomas).** No evaluation applies the shift. The modifier failed the rule PAC and the
carrying-tool bonus failed: it must predict better out of sample.

| Check (frozen leagues) | Result |
|---|---|
| V-D1 held out by league (β fitted on the other league), pinball loss over P10 / P50 / P90 | worse in both directions: vMLB (PPL's β +.036 / +.050) −1.8 to −2.5 % growth, −2.8 to −4.9 % revision; PPL (vMLB's β +.011 / +.004) −0.6 to −1.1 % / −0.2 % |
| Mean bias by residual group, vMLB | stuff improves; movement and control overshoot (underperformers: control revision +.034 → +.065) |
| vMLB's own coefficient | +.011 (se .011), indistinguishable from 0 |
| Effect on FV | one-sided: at abs(resid) ≥ 1.5, PPL outperformers +1.73 continuous FV, underperformers −0.94 (paths cannot end below current ratings, so the downside is cut off) |

Kept: the measurement (rates version 9, `pitchers.performance` per season) and the report
(`scripts/research/pitcher_step6_report.py beta|vd1`), so the fit is re-measured each season and re-checked. Removed: the
7 × 7 grid and the per-player shift in the batch and the service path; pitcher FV and surplus are the step 5 review's.
PAC and the stat risk modifier stay removed for pitchers. If the modifier is enabled later, it must pass the same held-out
pinball test, and a shifted player's paths are an exact per-player rebuild of his path table (about 4 ms a player), not
an interpolation grid (the grid missed the 0.5 pp gate on knife-edge players and added about 3 s to every live call).

## 6. FV on one absolute ladder (P7)

FV for a pitcher prospect = ladder grade of the mean peak WAR of the distribution on `FV_TO_PEAK_WAR_DEFAULT` (50 = 2.0,
55 = 2.9, 60 = 4.2, 45 = 1.2, 40 = 0.5, sub-40 `FV_SUB40_WAR_LADDER`), the same function and the same Regular / Star
thresholds as hitters. Retired for pitchers: `FV_TO_PEAK_WAR_RP_DEFAULT` and the per-league `FV_TO_PEAK_WAR_SP/RP`
tables, the RP FV cap of 55, `RP_POT_DISCOUNT`, the `calc_fv` pitcher branch (current + p_dev × gap). A reliever's
peak WAR (about 1.0–2.0 for a premium arm at 60–70 IP) grades 40–50 on this ladder; value grades for relievers stay
position-relative (Session 95). Accuracy and platoon-split penalties are applied as today (`fv_penalty`) and, as for
hitters, converted to a WAR shift of every distribution point so surplus follows FV
(`pen_war = mean_war − peak_war_from_fv(fv_from_peak_war(mean_war) − penalty)`; zero penalty is identical to the
unpenalized value). Expected effect, to be measured at the gate: the SP FV distribution moves with the measured
per-tool closure (stuff high, control low), and the RP FV distribution shifts down; both are reported, with named closers.

## 7. Surplus, established pitchers, role

### 7.1 Prospect surplus = expectation over the distribution

Price each distribution point with the per-year value path (ramp, aging, `$/WAR`, salary / arbitration, time
discount, scarcity), weighted by the point weights. The prospect development, certainty and option multipliers are
neutralized for pitchers exactly as for hitters (`expected_prospect_value`). Kept: scarcity, time discount,
salary / arbitration, playing-time ramp, aging curves. **RP surplus discount** (`RP_DISCOUNT_*`, a market effect on
reliever WAR) stays in this step and is reported as a decision (§11) because relievers now also carry lower WAR on the
absolute ladder. **Removed at the step 5 review (R2)** for every pitcher, prospect and established: on the absolute ladder
and the reliever spine the multiplier counted the role twice. With it gone, at equal peak WAR a reliever carries more
surplus than a starter, because the arbitration salary model projects reliever salaries at a third to a half of a
starter's; scarcity's ceiling shift (SP +2, RP −2) is the other remaining role term (it binds only in PPL, RP : SP
scarcity .78). Both are reported, not changed (`scripts/research/pitcher_rp_discount_report.py`).

**As built (step 5).** A pitcher's distribution points are priced at their own WAR: `compute_player_value(point_war=...)`
takes the point as the peak WAR and skips the FV ladder, the composite blend, the near-maxed blend, the RP tool-WAR cap and
the composite development projection (`compute_prospect_expected_value(price_point_war=True)`). Routing points through the
FV ladder and back was rejected: the per-role ladders do not invert the absolute ladder, so the round trip would move
every point. Per-year WAR is floored at 0, as for hitters. The FV penalty is a WAR shift of every point,
`pitcher_penalty_war` on the absolute ladder with the distribution mean clamped at the grading floor (§5.2), never
negative. A what-if that changes a pitcher
prospect's age or role (`Overrides(age=…)`, `Overrides(bucket=…)`; the depth chart re-prices a starter prospect as a
reliever) rebuilds the distribution on that role's spine; pricing the starter's distribution under the RP bucket would
value him as a starter.

**Row cache.** The mapped joint rows (§5.2) cost about 4–5 s per league to rebuild. Measurement stores them in
`development_rates.json` under `pitcher_rows` with a fingerprint (sha1 over the pitchers node, the prior, the movement
tool, the reader parameters and `MARGINAL_N` / `REPAIR_MISS` / rounding); `service.pitcher_path_tables` reads them when the
fingerprint matches the league's current inputs and rebuilds them otherwise (a stale cache is ignored, never read).
`outcome_validation` writes the cache, also when the rates themselves are current.

### 7.2 Role assignment

`bucket` = SP / RP from the game role label (11 = starter, 12 / 13 = reliever / closer) for prospects and, for pitchers
with MLB IP in the current or prior season (≥ 20), from usage (GS ≥ 50 % of G). The stamina and viable-pitch rules
(`stm < 30`, fewer than three pitches ≥ 45) are not used. A pitcher without a label or usage falls back to the game's
listed position (a listed pitcher is SP with the starter role code, else RP), else SP; the batch logs how many took the
fallback (none on the frozen leagues, where every pitcher has a label).

**Arsenal fallback set aside (step 4 review).** The designed fallback (SP iff three or more pitches with potential ≥ 45)
was checked against the labelled prospects: it agrees with only 43–53 % of labelled starters (vMLB 780 of 1817, PPL 692
of 1601, eMLB 1280 of 2431) and 69–88 % of labelled relievers, so it would send about half of unlabelled starters to the
bullpen. Removed from `pitcher_role`.

**Scope: option (a) for this phase.** A new pure function `pitcher_role(label, usage, position, role_code)` (in `evaluation/`,
typed, no I/O) replaces the evaluation bucket for pitchers only. It is called by the batch that produces the stored
evaluation: `data/player_inputs.py` (the one inputs loader), `data/evaluation_engine.py` (composite / ceiling role
weights), `data/fv_calc.py` and the pitcher branch of `data/calibrate.py` (`_bucket_player`, which only feeds the legacy
tables that step 8 retires). The shared `utils/positions.assign_bucket` is **unchanged**. Effects, stated up front:

- **Changes at step 4 automatically** (they read the stored bucket or the stored FV / surplus): the `prospect_fv` and
  `player_surplus` views and everything built on them (farm and prospect pages, Top 100, draft board and its web
  settings, trade targets and assets, depth chart and spring roster builders reading the stored evaluation, Rule 5 and
  arbitration pages), and the two paths that already take the bucket from the inputs loader or the stored row: the
  draft-detail route (`web/api_routes.py`, through `player_inputs`) and the player card / page header
  (`web/player_queries.py`, the stored evaluation row). They are listed as **changed pages** in the step 4 report.
- **Keeps the legacy bucket until finalization Phase 5 (consumer audit)**, which switches them to the new role:
  `web/offseason_queries.py` (Rule 5 / spring readiness; its comment on `assign_bucket` rerouting low-stamina SPs to RP),
  `scripts/farm_analysis.py`, `scripts/comp_validate.py`; research tools are exempt. The MLB rank pool
  (`web/player_queries._mlb_context`) already splits pitchers by usage and stays as is. Until Phase 5 those few
  consumers can show a bucket that differs from the stored evaluation; the cross-path consistency test names that
  exclusion.
- Step 4 reports, per league: bucket flips SP → RP and RP → SP with named examples, the count of pitchers whose label
  disagrees with the old rule (stamina / viable pitches), and the pages whose output changes.

(b), changing the shared `assign_bucket`, was rejected for this phase: it moves every consumer in one commit, which the
step gates cannot separate.

### 7.3 Established pitchers (`compute_player_value`)

`tool_war` for MLB pitchers comes from the spine (no clamp, PBABIP and role included); young established pitchers
develop through the same per-tool rates (Phase 3 single development source). The stat-WAR blend weight for pitchers is
not assumed equal to the hitters' cap: a next-season-WAR hold-out per league (as for hitters in Session 108) decides the
weight; until that step runs, pitchers keep the current weight. Depth chart and spring read `war_rate` from the stored
value path, so they follow automatically; their diff is reported. Both re-price an arm in his other role through
`evaluate` with a bucket override (depth chart: step 7 review; spring: step 8).

**As built (step 7).** `pitcher_runs.war_path` gives an established pitcher (no prospect distribution) his saturated spine
WAR at current ratings in his role (`now`), and at each later age with every tool's gap closed by
`closure_between(per-tool blended rates)` (`development_tools.pitcher_tool_ages`, no joint rows). `compute_player_value
(pitcher_war=...)` uses `now` in place of the composite → WAR table and `at(age)` in place of the composite growth, under
the same development gate and weight (gap = the mean tool gap). A composite what-if, or a missing spine rating, keeps the
composite projection.

Measured on the frozen leagues (eval_baseline vs the step 6 review; hitters byte-identical):

| | vMLB | PPL | eMLB |
|---|---|---|---|
| Mean tool WAR, established SP (composite → spine) | 2.24 → 1.97 | 3.19 → 2.63 | 2.26 → 2.13 |
| Mean tool WAR, established RP | 0.64 → 0.42 | 0.43 → 0.30 | 0.43 → 0.19 |
| Veterans (stat confidence ≥ .9): mean stat WAR SP / RP | 2.33 / 0.61 | 3.26 / 0.40 | 2.33 / 0.39 |
| Veterans: spine tool WAR SP / RP | 2.09 / 0.45 | 2.78 / 0.36 | 2.17 / 0.21 |

The spine runs below the veterans' own WAR, by 0.1–0.5 for starters and 0.04–0.18 for relievers. Innings do not
explain it (veterans throw about the role mean). The pitcher composite blended MLB stats into the old tool WAR, which
the spine does not, and veterans are a survivor sample. Not tuned.

**R5 hold-out** (`scripts/research/pitcher_step7_holdout.py`): next-season WAR, spine fitted without the target season,
pitchers with ≥ 30 IP in the target season. One target season per league (vMLB 2034, PPL 1955; eMLB has no consecutive
snapshot seasons).

| League, role | n | tool R² | stat R² | blend at current cap | best cap |
|---|---|---|---|---|---|
| vMLB SP | 123 | .247 | .054 | .261 (0.30) | 0.25 (.262) |
| vMLB RP | 162 | .082 | −.018 | .105 (0.15) | 0.45 (.122) |
| PPL SP | 74 | .413 | .560 | .521 (0.30) | 0.75 (.582) |
| PPL RP | 51 | .304 | .020 | .318 (0.15) | 0.20 (.319) |
| pooled SP | 197 | .378 | .404 | .450 (0.30) | 0.60 (.471) |
| pooled RP | 213 | .154 | .023 | .175 (0.15) | 0.35 (.185) |

The old composite projection cannot be run on the hold-out, because composites are not stored historically.

**Step 7 review, A: veteran level gap** (`scripts/research/pitcher_level_gap.py`). Mean (actual − spine) WAR for
veterans (stat confidence ≥ .9), with the spine fitted on every season (in-sample) and on the next season held out:

| League, role | In-sample (n) | Held out (n) | Held out with actual IP | No saturation | Count-weighted intercept | BF ≥ 300 |
|---|---|---|---|---|---|---|
| vMLB SP | +0.10 (260) | −0.42 (112) | −0.30 | −0.43 | −0.35 | −0.48 |
| vMLB RP | +0.05 (328) | +0.16 (128) | +0.08 | +0.15 | +0.19 | −0.06 |
| PPL SP | +0.39 (139) | +0.44 (63) | +0.10 | +0.47 | +0.66 | +0.38 |
| PPL RP | +0.12 (100) | +0.06 (37) | +0.02 | +0.06 | +0.14 | −0.12 |
| eMLB SP / RP | +0.16 / +0.04 | no consecutive seasons | | | | |

The held-out gap has no common sign: vMLB veteran starters are over-projected (−0.42) and PPL's are under-projected
(+0.44). The saturation, the intercept weighting and the BF sample do not explain it. Innings volume explains most of
it: with the target season's actual innings the PPL gaps fall to +0.10 / +0.02 and vMLB relievers' to +0.08. Veterans who
pitch the next season throw more innings than the role mean (no quality-dependent IP, P5). vMLB's starter gap, which
remains −0.30, is a decline the T−1 ratings do not see (no aging in the held-out prediction). There is no spine bias to
fix in the rates, the saturation or the intercept. Quality-dependent IP is the candidate, and it would reverse P5. Report
only. **Accepted at the review** as innings volume plus selection.

P5 test (report only; `pitcher_level_gap.py`, quality slope fitted per league and role on the training seasons, shrunk
toward Phase A's 9 IP per SD by n / (n + 100)). Pass rule, fixed before running: it narrows |held-out gap| for both roles
in vMLB and PPL and flips no sign.

| League, role | Own slope (IP per SD) | Shrunk slope | Held-out gap without → with |
|---|---|---|---|
| vMLB SP | +18.5 | +14.5 | −0.417 → −0.473 (wider) |
| vMLB RP | +0.3 | +3.2 | +0.161 → +0.137 |
| PPL SP | +54.9 | +29.4 | +0.439 → +0.212 |
| PPL RP | +1.6 | +6.0 | +0.062 → +0.013 |

**FAIL**: vMLB starters, already projected too high, widen. P5 stands until Thomas decides.

**Step 7 review, B: stat-WAR caps.** R² of next-season WAR at fixed caps, with the spine fitted without the target
season:

| League, role | 0.15 | 0.30 | 0.45 | 0.60 | 0.75 | Own best | Loss at the pooled best |
|---|---|---|---|---|---|---|---|
| vMLB SP | .260 | .261 | .249 | .225 | .189 | 0.25 (.262) | .037 at 0.60 |
| PPL SP | .474 | .521 | .554 | .575 | .582 | 0.75 (.582) | .007 at 0.60 |
| vMLB RP | .105 | .118 | .122 | .116 | .101 | 0.45 (.122) | .001 at 0.35 |
| PPL RP | .318 | .315 | .294 | .255 | .198 | 0.20 (.319) | .009 at 0.35 |

The rule was applied per role: adopt the pooled best when every league loses ≤ .02 R² there. Relievers move to 0.35.
Starters stay at 0.30, because vMLB loses .037 at the pooled 0.60.

**Step 7 review, C: reliever arbitration.** The old reliever curve was one fit on 35 contracts against the game's
overall rating (shared by every league). The projection fed it a WAR-derived rating, so at equal WAR it paid relievers
0.38–0.48 of a starter's salary; the leagues' contracts pay 0.66–0.96. Now `data/arb_fit.py` fits each standard-arbitration
league's pitchers: one-year contracts of the newest contract season, 3–5 service years, `ln(salary / minimum) = a + b·WAR
+ c·(arb year − 1)` on the weighted MLB WAR record (`scripts/research/pitcher_arb_fit.py`).

| League | n (RP) | b per WAR (t) | c per year (t) | Reliever term (t) |
|---|---|---|---|---|
| vMLB | 95 (63) | +.557 (7.7) | +.356 (4.2) | −.426 (−3.4) |
| eMLB | 117 (70) | +.417 (8.2) | +.537 (7.6) | +.215 (1.5) |

The reliever term changes sign between the leagues, so it is dropped: one curve for both roles. Each league's fit shrinks
toward the pooled prior (a .720, b .382, c .406; n 212) by n / (n + 40). vMLB ends at w .71 (a .888, b .527, c .419) and
eMLB at w .75 (a .439, b .372, c .484). First-arbitration salary at 1.5 WAR: vMLB $3.6M (old SP $5.3M, RP $2.3M), eMLB
$2.3M. The fit uses the record WAR, which is what an award follows, and the projection supplies the expected record. On
the projected (stored) WAR the fit is weaker (R² .47 / .52 vs .57 / .55), and its reliever term fails in vMLB (t 1.2).
Hitters stay on `ARB_HITTER_*` (finalization Phase 4). PPL's perpetual model prices on WAR and career WAR only (RP : SP =
1.00 by construction). PPL's one-year contracts pay relievers more than starters above 1 WAR (2.18 at 1–2 WAR, n 12 / 4;
3.73 at 2+, n 29 / 2), so the perpetual path has no reliever discount to remove.

**Step 8 review, fix a: retransformation.** exp of the log fit returns about the median award, below the mean (model ÷
actual 0.60 for vMLB starters at the record WAR). The salary is now the fit times Duan's smearing factor, the mean of
exp(residual) of the league's contracts on its (shrunk) fit. Rule, set before measuring: one factor per league unless
both roles have 20+ contracts and their residual variances differ by more than 1.5× either way; a league under 20
contracts takes the pooled 1.184. Role here is the latest MLB season (10+ starts = SP), the same record the fit uses.
vMLB: factor 1.316 (n 96, of them 4 starters by that rule, so no role split; variance ratio 1.71); eMLB: 1.075 (n 117,
40 starters, variance ratio 0.99). Model ÷ actual awarded salary, totals (`scripts/research/arb_award_check.py`,
golden-pe13n data; role = evaluation bucket):

| League, role | n | Fit at record WAR before → after | Fit at projected WAR before → after |
|---|---|---|---|
| vMLB SP | 32 | 0.60 → 0.79 | 1.01 → 1.33 |
| vMLB RP | 63 | 0.88 → 1.16 | 0.80 → 1.06 |
| eMLB SP | 47 | 0.95 → 1.02 | 0.96 → 1.04 |
| eMLB RP | 70 | 0.88 → 0.95 | 0.83 → 0.90 |

The vMLB starter gap at the record WAR is not a retransformation effect: vMLB's starters by evaluation bucket are
mostly relievers by their MLB seasons' starts (28 of 32 under 10 starts; eMLB 10 of 47), so their record is a relief
record, while their awards are a starter's. Surplus
pricing feeds the projected WAR, where vMLB starters now run 1.33× actual. Surplus after (golden-pe13n → golden-pe14n,
$M): vMLB MLB SP 7,789 → 7,594, RP 2,140 → 2,031, prospect SP 5,241 → 4,724, RP 1,175 → 997; eMLB MLB SP 2,813 → 2,798,
RP 524 → 514, prospect SP 6,901 → 6,671, RP 287 → 268; PPL (perpetual) and every hitter unchanged. Pitcher share of
prospect surplus: vMLB 22.2 → 20.2 %, eMLB 59.4 → 58.5 %, PPL 37.2 %. Hitter : SP at FV 50 / 55: vMLB 0.91 / 0.99 →
0.98 / 1.08, eMLB 0.78 / 0.84 → 0.80 / 0.85, PPL 0.95 / 0.85.

**Step 9 review: the same check by usage role** (`arb_award_check.py --role usage`, golden-pe14n; SP when GS ≥ 50 % of G
in the award season's MLB line, else the season before). Rule, set before running: change pricing only if a usage-role
group is off by more than 15 % in total with n ≥ 20.

| League, usage role | n | Actual $M | Fit at record WAR ($M, ÷ actual) | Fit at projected WAR ($M, ÷ actual) |
|---|---|---|---|---|
| vMLB SP | 33 | 241.4 | 194.8 (0.81) | 301.0 (1.25) |
| vMLB RP | 62 | 213.8 | 246.8 (1.15) | 242.6 (1.13) |
| eMLB SP | 43 | 254.0 | 251.3 (0.99) | 254.4 (1.00) |
| eMLB RP | 74 | 183.0 | 180.5 (0.99) | 173.5 (0.95) |

vMLB starters exceed 15 % in both columns, in opposite directions: the curve under-pays them at their record (0.81, the
vMLB reliever term of §2.6 item 15, league-specific and not modelled) and over-pays them at the projected WAR (1.25),
because their projected WAR is above their record. A salary-curve change moves both columns the same way, so one that
closes the record gap widens the projected one, and the reverse; none fixes both. The rule allows a change, it does not
require one; pricing is unchanged. The projected-side gap is a projection-versus-record question for finalization
Phase 4 (expected innings over all rostered seasons, tasks.md). vMLB relievers are at 1.15 / 1.13, within 15 %. Band-by-
year tables: `arb_award_check.py --role usage`.

**Step 7 review, D: the depth chart's bullpen** (`scripts/research/pitcher_bullpen_ip.py`; display layer). The chart gave
every league 1,450 IP with 38 % to the pen over 8 arms (69 IP each), and scaled each arm's full-season WAR by IP / 70.
PPL's 1950s staffs throw 1,380 IP, 26 % in relief, and the top 8 relievers 340 IP (42 an arm). vMLB and eMLB fit the
generic numbers (558 / 567 top-8 relief IP). Listed relievers whose evaluation bucket is SP (starters by usage) kept a
starter's full-season WAR, which is priced at starter innings with the starter offset, and filled their relief innings
at that rate. Fixed in the chart:
- staff innings from the league's last two complete seasons (starters' IP, top-8 relievers' IP);
- each arm's WAR scaled by his innings over the spine's role-mean IP (the innings his full-season WAR is priced at);
- a pitcher whose evaluation bucket differs from the chart role re-priced through the bucket override, as prospects
  already were.

| League | Projected bullpen WAR per team before → after | Of it: established SP in the pen | Actual relief WAR | Ratio after |
|---|---|---|---|---|
| vMLB | 4.42 → 4.11 | 0.82 → 0.36 | 3.70 | 1.11 |
| PPL | 3.38 → 2.38 | 0.84 → 0.28 | 1.01 | 2.36 |
| eMLB | 2.15 → 2.08 | 0.21 → 0.04 | 2.12 | 0.98 |

PPL stays at 2.36×. Its established relievers alone project 1.43 a team against 1.01 actual for the whole pen. The
chart gives the innings to the eight best-projected arms, while the actual pen's WAR includes every reliever used. That
remainder is the projection (PPL's reliever level on the spine), not the allocation.

## 8. Odds and consumers

- `evaluation.service` exposes the pitcher distribution and odds (`pitcher_outcome_probs` beside `hitter_outcome_probs`):
  Bust % = P(peak < FV-40 WAR); Star % = P(peak ≥ FV-60 WAR) (same definitions as hitters); If it works per the R-C3
  decision (§11).
- Retire `evaluation/outcomes.career_outcome_probs` and its pitcher consumers: the pitcher outcome panel, prospect comps,
  trade cards and `scripts/prospect_value.py`; the legacy 3-scenario engine, `_adjust_scenario_probs` and the risk-label
  path for pitchers go. **Decision (step 4 review):** the pitcher outcome panel reads the stored odds and rows (step 8),
  never a live distribution build (the rates reader and path tables cost seconds per league). Stored columns (`bust_pct`, `star_pct`, `fv_if_works`), `player_value_path`, `prospect_fv` /
  `player_surplus` views and every reader keep their shape.
- `draft_value` stops re-applying risk and Acc=L to pitchers (already true for hitters after R7).
- **Draft-board relief discount.** `draft/board.py` `draft_value` subtracts a fixed role discount from every RP (−5, or
  −2 for a "tweener" with stamina ≥ 35 and three pitches ≥ 45), scaled by `rp_discount_scale` from the draft settings.
  On the absolute ladder a reliever's FV already carries the role, so the discount counts it twice (and the tweener
  test is a stamina threshold, against P2). Step 4 removes the whole block, the `rp_discount` slider and its scale
  (`config/draft_settings.py`, the web modal); a stored `draft_settings.json` that still contains the key loads and the
  key is ignored. Step 4 reports the draft-board order change per league's pool: the top 50 before / after and the RP
  positions that moved.
- Player inputs (`data.player_inputs`) gain PBABIP, HRA, current stamina and the usage role; the cross-path consistency
  test covers a pitcher sample per league (prospect SP, prospect RP, a young established SP, an established RP, a
  draft-pool arm).

**Step 8 as built.**
- **Stored pitcher distribution.** The batch stores each pitcher prospect's distribution in `player_outcome_points`
  (floor, ceiling and `OUTCOME_POINTS_N` = 64 equal-weight mid-quantiles of peak WAR, JSON), written with
  `player_evaluation` and cleared each run. `stored_outcome_display` builds `pitcher_outcome_probs` from it and sets
  Bust % and Star % to the stored `bust_pct` / `star_pct`, so the panel matches the stored grade exactly; the 64 points
  only shape the bars (mean within .05 WAR of the full distribution in the cross-path test).
- **Legacy engine removed.** `career_outcome_probs`, `_adjust_scenario_probs` and `ceiling_fv` are deleted.
  `service.outcome_display` reads the stored evaluation only and returns None without a stored distribution
  (established players, a league not yet refreshed on this code): no outcome panel, no prospect comps, no trade-card
  odds until the next refresh. `scripts/prospect_value.py` already printed the stored evaluation only; it has no pitcher
  path left to remove.
- **One FV ladder.** `peak_war_from_fv` uses `FV_TO_PEAK_WAR_DEFAULT` for every bucket; `FV_TO_PEAK_WAR_RP_DEFAULT` is
  deleted. `calibrate` no longer derives or writes `FV_TO_PEAK_WAR_SP/RP`, `FV_TO_PEAK_WAR_COMPOSITE_SP/RP` or the SP /
  RP `COMPOSITE_TO_WAR` tables; `ModelWeights` ignores them in an older `model_weights.json` (graceful degradation: no
  output reads them after steps 4–7, so a stale file changes nothing).
- **No-run-space league.** A pitcher prospect is priced from his distribution even when the league has no hitter
  run-space calibration (no WAR floor then). Before, that case fell back to the FV ladder with the RP table; with the
  table gone it would have priced a reliever re-price at the absolute FV-50 cap. No production league is in this case
  (all three have run-space calibration); the synthetic test league is.
- **MiLB panel.** Step 8 dropped PAC and the stat risk modifier from the pitcher panel and added the FIP residual. Found
  at this step: the panel never showed in any league, because its season weights came from `MILB_LEVEL_DISCOUNTS`,
  which no code writes (§2.6 item 17). Step 8 review: `milb_performance` now returns only the prior-season line at the
  level played most against what the ratings predict, residualized over the league's population (pitchers: FIP,
  `pitcher_performance`, runs per 9; hitters: OPS above the level, residualized on the ratings' projected wOBA,
  `data/hitter_perf_data.py`, OPS points; at least 40 IP / 150 PA, under 50 MLB IP / 130 MLB PA). One level and one
  season need no discount table. Display only ("not in his grade"). On golden-pe13n the panel shows on 26 of 36
  sampled prospect pages (the rest have no qualifying prior-season line).
- **No stored distribution.** A graded pitcher prospect without `player_outcome_points` (a league evaluated before this
  step) shows "Run a refresh to compute odds" (`service.odds_refresh_note`): the player page's outcome panel, the
  trade card, and the draft board's Bust cell (as its tooltip).
- **Spring staff innings (step 8 review).** `_spring_staff_ip` reads the depth chart's `_depth_chart_staff_ip` (last two
  complete seasons; rotation = innings of pitchers used as starters, bullpen = the top-8 relievers), one source for
  both builders; the generic 830 / 615 only without that history. The old reader took the newest season, which
  in-season is partial, so vMLB and eMLB always fell back.
- **Spring re-price.** The spring builder's pitcher role value (`sp_war` / `rp_war`, `_spring_role_war`) uses one
  pitcher-role valuation: the native role is the arm's own `war_proj`; the other role is `service.evaluate` with a
  bucket override (the spine's role-specific WAR per 9, `war9(..., sp=False)` for relief, and role innings), as the
  depth chart re-prices. Both are scaled from the spine's role-mean innings to a full spring slot (`sp_total_ip / 5`,
  `rp_total_ip / 8`). `_spring_contributions._war_per_ip(pid, role)` applies the role value per inning. The old formula
  (`war_proj / native_full_ip × role IP`) carried δ_SP into relief innings and priced the native role at the spring
  slot's innings as if `war_proj` were priced there (it is priced at the spine's role innings). The league-mean anchor
  (`_spring_league_mean_war`, 30–34 pools per page) skips the other-role re-price (`other_role=False`): its auto 26 puts
  starters in the rotation and relievers in the pen only. Spring page time 0.4 → 0.5 s per team.
- **Step 8 gate (spring diff, `scripts/research/pitcher_step8_spring.py`, golden-pe11n at 754bfa2 vs golden-pe13n).**
  Mean per team, auto 26, contribution WAR: rotation vMLB 10.17 → 10.47, PPL 8.21 → 8.06, eMLB 10.92 → 10.99; bullpen
  vMLB 4.60 → 5.32, PPL 1.55 → 1.12, eMLB 2.36 → 2.59. All of it is the innings scaling (spring slot / spine role-mean
  innings: SP 1.03 / 0.98 / 1.01, RP 1.16 / 0.71 / 1.09), because the auto 26 rosters only native roles; vMLB's and
  eMLB's spring innings are the generic fallback (task list). No auto-26 player changes in any league. Starters valued as
  relievers (the swap menu): mean `rp_war` 0.27 → −0.05 (vMLB), 0.25 → 0.04 (PPL), 0.31 → −0.01 (eMLB); starters that
  beat the auto pen's last arm in relief: 64 → 20 (vMLB), 58 → 22 (PPL), 74 → 26 (eMLB).

## 9. Validation

| Check | Pass rule (decided before running) |
|---|---|
| V-S1 Spine held-out slopes | Fit on the other league-seasons of the league and on the other league: held-out WAR/9 R² within .03 of the Phase A table (mean .44); no sign change of any retained term. **Rate-layer check:** the same held-out R² of the full spine (rates → `xruns9` → `war9`) is compared with a direct linear WAR/9 fit on the same ratings plus role (stuff, movement tool, control, PBABIP, SP; Phase A .438); pass rule: the spine is within .02 of the direct fit. A shortfall means the rate layer is losing signal; it is reported, not tuned away |
| V-S2 No-clamp check | Spine WAR is monotone in every tool across 20–80; MiLB pitcher-seasons (rating range 20–50): per rating band (mean of stuff, movement tool, control), \|realized − spine\| ≤ **0.10 runs per 9** within each stats league. **Rule change recorded (step 1 review):** the pre-declared rule was "within one standard error". It failed (13 of 28 band cells), and the reason is the test, not the spine: the standard errors are .02–.05 runs/9 at n of 300–800 per cell, so one standard error tests for an exact fit. 0.10 runs/9 is about 0.2 WAR over 160 IP. **Known misses** (the five cells over 0.10; the spine is not changed for them): PPL 1954 band 20–30 (+.30, realized worse than the spine; the low end of PPL, see evidence limit 6), vMLB 2033 band 50+ (+.26, n 59), eMLB band 45–50 (−.11), PPL 1954 band 40–45 (−.10), vMLB 2034 band 50+ (+.13). |
| V-D1 Development coverage | As Phase 2 V1/V2, per tool: predicted P10 / P50 / P90 of window growth and revision cover 10 / 50 / 90 % ± 5 (V1) and ± 10 (V2). **Known misses (step 2 review, accepted):** control's blend covers worse than its own season (V1 63/72 vs 69/72; V2 51/54) because vMLB has one season (w = .33) and its leave-one-out prior is PPL alone, whose control grows more slowly at 23–26 (.07 vs .13–.21; Phase A already found PPL slower at 20–24). This is a league-season difference for Phase 4's league-season term; no investigation now. From step 3 on, V-D1 is also run on the drawn rows (what a path draws each year) |
| V-D2 Joint structure | The correlation of (stuff, movement, control) growth shares in the drawn paths equals the target within .05. Target (step 3): the correlation of the blended real rows the league runs on (own seasons with weight w, the leave-one-out prior with 1 − w); the league's own step 2 table is reported beside it |
| V-F Hitters | `eval_baseline` compare: every hitter row (FV, odds, surplus, value path) byte-identical at every step |
| V-P Pitcher report | Tier counts per league before / after, FV moves (largest 10 per league), hitter : pitcher prospect surplus ratio at equal FV, TB (vMLB), CHC (PPL), ANA (eMLB) pitcher spot checks incl. relievers, named closers, RP FV distribution, FV non-decreasing in each tool and in ceiling (R-E5), no FV above the ceiling grade |
| V-P tails | Per league, hitters and pitchers (SP, RP) side by side: the share of distribution mass whose **linear** WAR is below the bottom anchor `sat_bot`, and the mean WAR of that mass before and after `saturate_war`, plus the mean WAR of the whole prospect distribution with and without the bottom bend (hitter figures from the same mixture with unsaturated endpoints). Read: the bottom bend must act on both player types in comparable proportion; a pitcher share far above the hitter share is reported |
| V-P relievers | Per league: RP Bust % and Star % distributions (percentiles and counts by FV tier) with named closers. Bust = P(peak < 0.5 WAR) is not changed: on the absolute ladder many useful middle relievers count as busts, which follows from P7 and is intended. Note carried to `outcome-presentation`: the panel must explain role-relative expectations for relievers (a reliever's Bust % is against the absolute WAR floor, not the role) |
| V-P draft board | Draft-board order change per league's pool after the relief discount is removed (top 50 before / after, RP positions moved) |
| V-P anchors | FV and surplus of pitcher prospects with the league's own bottom anchor and with the shrunk one, side by side per league and role (tier counts, FV moves, surplus by level); the final choice between the two is made at this gate |
| V-P PPL low end | PPL pitcher prospects with stuff or control below 30: the spine predicts about 0.3 runs/9 better than they realize (V-S2 known miss, PPL 1954 band 20–30). Spot-check list with floor WAR, FV, Bust % and surplus; no change to the spine |
| V-P roles | Bucket flips per league (SP → RP, RP → SP) with named examples; pages whose output changes (§7.2) |
| V-5 Context | Per-tier pitcher surplus vs FanGraphs (Clemens 2026; report only) |

The backtest remains a guardrail only (floor-only row beside it); no parameter is tuned toward it, tier counts or
FanGraphs.

**Final report (step 9; `scripts/research/pitcher_step9_report.py all`, golden-pe5o, the code before step 4, →
golden-pe14n).**
- V-F: hitters byte-identical over the whole program (eval_baseline pe1-after → pe14-after, all three leagues).
- Pitcher prospects at FV 50+: vMLB SP 41 → 17, RP 9 → 0; PPL SP 136 → 92, RP 21 → 0; eMLB SP 90 → 26, RP 3 → 0. The
  largest moves up are near-replacement arms leaving the old FV-20 floor (20 → 35); the largest moves down are
  relievers off the old RP ladder and starters re-bucketed to RP by usage (§7.2).
- Relievers: 4 / 2 / 1 RP prospects at FV 45, none above; median Bust % 100 at FV ≤ 40 (the absolute 0.5 WAR floor,
  §9 V-P relievers); Star % 0 throughout. Best named closers grade 40–45.
- Invariants: 1,800 one-point tool checks per league, FV fell 0 times; no FV above the ceiling grade.
- Hitter : SP prospect surplus at FV 50 / 55: vMLB 0.98 / 1.08, PPL 0.95 / 0.85, eMLB 0.80 / 0.85. Pitcher share of
  prospect surplus before → after: vMLB 31.5 → 20.2 %, PPL 39.2 → 37.2 %, eMLB 63.2 → 58.5 % (MLB WAR share 43.4 /
  45.4 / 42.7 %).
- V-5 (report only; surplus scaled to $8M/WAR): pitchers at FV 45 / 50 / 55 run $18.8M / $41.9M / $67.4M (vMLB),
  $20.8M / $44.1M / $77.2M (PPL), $21.3M / $42.4M / $78.1M (eMLB) against FanGraphs' $9.5M / $33.5M / $45M. Pitcher :
  hitter surplus at equal FV is 0.89–0.94 in vMLB, 0.82–1.30 in PPL and 1.17–1.41 in eMLB, against FanGraphs' 0.66–0.82.
  So against FanGraphs our pitcher prospects are valued high relative to hitters, most in eMLB; in vMLB and eMLB the gap
  is larger at FV 45 than at 55 (PPL the reverse). **Recorded as a measurement (step 9 review); no parameter is tuned
  toward it.** Re-measured in finalization Phase 4 once hitters are on the contract arbitration fit, with expected
  innings / PA over all rostered seasons and hitter V-5 beside pitcher V-5 (finalization tasks.md Phase 4).

## 10. Build plan (Phase C, small gated steps)

Every step: its own commit passing the full suite on its own, `mypy`, `check_docs`; `eval_baseline snapshot` with
`--data-from baseline-s112` compared with the previous step; `scripts/research/page_golden.py` diff; hitters
byte-identical; report allow-list size (architecture rules), changed rows, then stop. No push, no rebase onto main.

| Step | Change | Output change |
|---|---|---|
| 1 | `pitcher_runs.py` + `calibrate` writes `pitcher_run_space` (movement tool, rate fits, h, x9, q, ρ, β, δ_SP, c, IP volume, `sat` anchors per role, standard errors); report script; unit tests; V-S1 incl. the direct-fit comparison | none (nothing reads it) |
| 2 | Per-tool joint development measurement and prior (`development_rates.py`, `models/development.py`, `DEVELOPMENT_PRIOR` pitcher extension with both movement definitions, rates version +1, service reader selecting by `movement_tool`) | none |
| 3 | `development_paths.py` (generic, `F` / `M` tables per age) + `pitcher_dist.py` (saturated path WAR); invariants incl. a 1-rating (hitter-shaped) vector test; prototype report on frozen data (no consumer); wall time per league for the distribution step; gate fails if the full `fv_calc` more than doubles on any league (then reduce N or reuse paths per (age, gap) bin and report the accuracy cost) | none |
| 4 | Pitcher prospect FV and odds from the distribution on the absolute ladder; `pitcher_role` for the evaluation bucket (§7.2, option a); penalties as WAR shifts; `player_inputs` fields; legacy pitcher `calc_fv` branch, RP cap and `RP_POT_DISCOUNT` removed; draft-board relief discount removed (§8); reports: bucket flips, draft-board order, RP Bust % / Star % with named closers, V-P tails | pitcher FV, odds, draft order (reported) |
| 5 | Prospect surplus = expectation; legacy multiplier stack removed for pitchers | pitcher surplus (reported with the hitter : pitcher ratio) |
| 6 | Performance modifier (P4): `F` / `M` grid over (Δ growth, Δ revision) with interpolation, error vs exact rebuild on 200 prospects per league (≤ 0.02 WAR, ≤ 0.5 pp), 2× `fv_calc` gate; V1 coverage with and without; PAC / stat risk removed for pitchers | pitcher prospects with MiLB stats (reported) |
| 7 | Established pitchers: spine `tool_war`, per-league stat-weight hold-out, per-tool young development; depth chart / spring diff | established pitcher WAR, surplus, depth chart (reported) |
| 8 | Retire `career_outcome_probs`, pitcher outcome panel / comps / trade-card consumers, `prospect_value.py` pitcher path, per-league `FV_TO_PEAK_WAR_SP/RP` and clamp tables; migrations degrade gracefully; spring pitcher re-price onto the spine (§8, step 8 as built) | display; spring rotation / bullpen WAR (reported) |
| 9 | Docs (`evaluation_system_overview.md`, `valuation_model.md`, `tools_reference.md`, `system_overview.md`, changelog, task list), architecture and cross-path consistency tests for pitchers, final report | none |

**Release-blocking requirement.** Phase 4 of the finalization plan (shape fix for hitters) moves hitters off the
stall-mass + Beta model onto `development_paths.py`; the release does not ship two distribution engines. The core stays
generic in the rating vector from step 3 on, and step 3's tests include a 1-rating (hitter-shaped) vector, so Phase 4
changes the hitter adapter and the rates it reads, not the core.

## 11. Recommended details for review

| # | Item | Recommendation |
|---|---|---|
| R1 | "If it works" with no stall mass (R-C3) | median of the outcomes at or above the FV-40 WAR (the typical good outcome); the same definition for hitters in Phase 4 |
| R2 | RP surplus discount | keep at step 5, report the reliever surplus by tier; drop it only if the report shows double counting with the lower RP WAR. **Step 5 report:** the discount cuts reliever prospect surplus to 0.38–0.40 of its undiscounted value in every league (vMLB $517.7M vs $1,311.7M); **Decided at the step 5 review: dropped** for all pitchers (double counting) |
| R3 | Accuracy / platoon penalties for pitchers | unchanged (not measured for pitchers); measured in the Phase 4 diagnostics |
| R4 | Draft-pool role | label if present, else the listed position (§7.2; the arsenal rule was set aside at the step 4 review) |
| R5 | Stat-WAR weight for established pitchers | decided by the per-league hold-out at step 7 |
| R6 | League-season term | not in this spec; Phase 4 adds it to the shared core for both player types |
| R7 | Vectorized (numpy) draws | not adopted (not a project dependency); the path tables `F` / `M` per age make the per-player cost 0.29 s per 3,000 prospects at N = 512 in pure Python (§5.2); the 2x `fv_calc` gate stays |

## 12. Out of scope

SP→RP conversion branch (needs multi-season role history); pitch-level development; stamina development; velocity,
platoon-split and hold effects (limited data, §2.6); two-way players (current handling); injury / prone in the bust
prior; upside tail beyond the measured potential raises.
