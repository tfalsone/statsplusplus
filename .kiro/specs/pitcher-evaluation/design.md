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
2. eMLB: no usable development cycle (it runs on the prior) and no HRA / PBABIP ratings (its spine drops those terms).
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

1. **Rate fits** (WLS, weights = BF, on 20–80 ratings, linear, no interactions):
   `K% = a + b_S·S + b_C·C`, `BB% = a + b_C·C`, `HR% = a + b_M·M`, `BABIP = a + b_P·P` (S stuff, M movement tool = HRA
   if present else movement, C control, P PBABIP). A term enters only if its sign is the same in every fitting
   league-season and its pooled |t| > 2; the K~control and HR~control terms are tested by that rule, nothing else is
   added (arsenal, velocity, stamina and the quadratic BB term failed or were not evidenced, §2.1). Leagues without P or HRA fit without them.
2. **Runs per 9:** `xruns9 = ((13·HR% + 3·BB% − 2·K%) · BF/IP) + w_B·BABIP-term`, FIP weights, scaled so league
   `xruns9` averages the league's FIP run environment, with BABIP counted at weight ½ (the blend's `ra9war` half).
   `BF/IP` is the league's.
3. **WAR per 9 IP:** `war9 = −β·(xruns9 − league_mean) + δ_role`, β and δ_SP fit per league on the same pitcher-seasons
   (β = .11–.127 in Phase A, δ_SP = +.046 to +.057 blended; shrunk toward those pooled values when a league has < 2
   seasons). δ_RP = 0 by definition: the starter offset is the difference.
4. **IP volume:** `IP = IP_role(league) + s_role · (stamina − mean stamina of the role's MLB pitchers)`, `s_role`
   the measured slope (SP about +.9, RP about +.7 IP per point, shrunk toward the pooled value). No quality term (P5).
5. **Peak WAR** = `war9 · IP / 9`. No clamp: the map is linear down to the lowest MiLB ratings (§2.1). Saturation at the
   top follows the hitter `saturate_war` convention (one shared function).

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

### 5.2 The distribution (shared machinery)

New pure core `evaluation/development_paths.py`, generic in the rating vector: for each year from the player's age to the
end of development (`development_end_age`), draw a joint triple from the age's sample, update each tool's remaining gap
(`cur += growth · gap`, `pot += revision · gap`, current capped by potential), carry the tools to the peak, and return
weighted paths. Draws are deterministic (a fixed low-discrepancy index over the weighted triples, N = 512 paths), so
results are reproducible. Years are independent by default (D4: add measured reversal only if V1 shows independent years
mispredict). Phase 4 reuses this core for hitters.

`evaluation/pitcher_dist.py` maps each path's (stuff, movement, control) with the player's fixed PBABIP through the
spine (§4) to peak WAR and returns the existing `OutcomeDist` interface (`mean_war`, `p_at_least`, `quantile`,
`points`), so surplus pricing and every consumer are unchanged in shape. The floor / ceiling are the tool-grade pitcher
spine WAR of current and potential ratings (never stat-affected, Session 102). Prospect-only: established players with
MLB stat confidence use the player-value path (§7.3). Level / age context fades only what remains to be developed, as
for hitters.

### 5.3 Performance modifier (P4)

`perf = −(FIP − environment mean FIP)` at the level the pitcher pitched most (≥ 40 IP, prior season), residualized on
current ratings through the league spine (expected FIP from the ratings), clamped to ±2.5 runs. Shift to each tool's
growth and revision share: `Δ = β · resid · IP / (IP + IP₀) · (1 − stat_confidence)`, β pooled prior +.04 growth /
+.04 revision per run, learned per league under the same shrinkage, `IP₀ = 60`, total shift bounded to ±.15 per year.
Linear, symmetric, same for all ages. `compute_performance_adjusted_ceiling` (PAC) and `compute_stat_risk_modifier` are
not used for pitchers. Built as its own gated step (§10 step 6) after the base distribution, so its effect is reported on
its own.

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
absolute ladder.

### 7.2 Role assignment

`bucket` = SP / RP from the game role label (11 = starter, 12 / 13 = reliever / closer) for prospects and, for pitchers
with MLB IP in the current or prior season (≥ 20), from usage (GS ≥ 50 % of G). `assign_bucket`'s stamina and viable-pitch
rules (`stm < 30`, fewer than three pitches ≥ 45) are removed for pitchers. A pitcher without a label or usage (draft
pool, free agents) is SP iff he has at least three pitches with potential ≥ 45 (arsenal, not stamina); the build step
checks that fallback against the labelled population (Phase A: SP n45 mean 3.0–3.8, RP 2.3–2.8) and reports agreement.

### 7.3 Established pitchers (`compute_player_value`)

`tool_war` for MLB pitchers comes from the spine (no clamp, PBABIP and role included); young established pitchers
develop through the same per-tool rates (Phase 3 single development source). The stat-WAR blend weight for pitchers is
not assumed equal to the hitters' cap: a next-season-WAR hold-out per league (as for hitters in Session 108) decides the
weight; until that step runs, pitchers keep the current weight. Depth chart and spring read `war_rate` from the stored
value path, so they follow automatically; their diff is reported.

## 8. Odds and consumers

- `evaluation.service` exposes the pitcher distribution and odds (`pitcher_outcome_probs` beside `hitter_outcome_probs`):
  Bust % = P(peak < FV-40 WAR); Star % = P(peak ≥ FV-60 WAR) (same definitions as hitters); If it works per the R-C3
  decision (§11).
- Retire `evaluation/outcomes.career_outcome_probs` and its pitcher consumers: the pitcher outcome panel, prospect comps,
  trade cards and `scripts/prospect_value.py`; the legacy 3-scenario engine, `_adjust_scenario_probs` and the risk-label
  path for pitchers go. Stored columns (`bust_pct`, `star_pct`, `fv_if_works`), `player_value_path`, `prospect_fv` /
  `player_surplus` views and every reader keep their shape.
- `draft_value` stops re-applying risk and Acc=L to pitchers (already true for hitters after R7).
- Player inputs (`data.player_inputs`) gain PBABIP, HRA, current stamina and the usage role; the cross-path consistency
  test covers a pitcher sample per league (prospect SP, prospect RP, a young established SP, an established RP, a
  draft-pool arm).

## 9. Validation

| Check | Pass rule (decided before running) |
|---|---|
| V-S1 Spine held-out slopes | Fit on the other league-seasons of the league and on the other league: held-out WAR/9 R² within .03 of the Phase A table (mean .44); no sign change of any retained term |
| V-S2 No-clamp check | Spine WAR is monotone in every tool across 20–80; MiLB pitcher-seasons (rating range 20–50) mean realized runs within one standard error of the spine's prediction by rating band |
| V-D1 Development coverage | As Phase 2 V1/V2, per tool: predicted P10 / P50 / P90 of window growth and revision cover 10 / 50 / 90 % ± 5 (V1) and ± 10 (V2) |
| V-D2 Joint structure | The correlation of (stuff, movement, control) growth shares in the drawn paths equals the measured correlation within .05 |
| V-F Hitters | `eval_baseline` compare: every hitter row (FV, odds, surplus, value path) byte-identical at every step |
| V-P Pitcher report | Tier counts per league before / after, FV moves (largest 10 per league), hitter : pitcher prospect surplus ratio at equal FV, TB (vMLB), CHC (PPL), ANA (eMLB) pitcher spot checks incl. relievers, named closers, RP FV distribution, FV non-decreasing in each tool and in ceiling (R-E5), no FV above the ceiling grade |
| V-5 Context | Per-tier pitcher surplus vs FanGraphs (Clemens 2026; report only) |

The backtest remains a guardrail only (floor-only row beside it); no parameter is tuned toward it, tier counts or
FanGraphs.

## 10. Build plan (Phase C, small gated steps)

Every step: its own commit passing the full suite on its own, `mypy`, `check_docs`; `eval_baseline snapshot` with
`--data-from baseline-s112` compared with the previous step; `scripts/research/page_golden.py` diff; hitters
byte-identical; report allow-list size (architecture rules), changed rows, then stop. No push, no rebase onto main.

| Step | Change | Output change |
|---|---|---|
| 1 | `pitcher_runs.py` + `calibrate` writes `pitcher_run_space` (rates, β, δ_SP, IP volume, standard errors); report script; unit tests | none (nothing reads it) |
| 2 | Per-tool joint development measurement and prior (`development_rates.py`, `models/development.py`, `DEVELOPMENT_PRIOR` pitcher extension, rates version +1, service reader) | none |
| 3 | `development_paths.py` + `pitcher_dist.py`; invariants; prototype report on frozen data (no consumer) | none |
| 4 | Pitcher prospect FV and odds from the distribution on the absolute ladder; role bucket (§7.2); penalties as WAR shifts; `player_inputs` fields; legacy pitcher `calc_fv` branch, RP cap and `RP_POT_DISCOUNT` removed | pitcher FV, odds (reported) |
| 5 | Prospect surplus = expectation; legacy multiplier stack removed for pitchers | pitcher surplus (reported with the hitter : pitcher ratio) |
| 6 | Performance modifier (P4): V1 coverage with and without; PAC / stat risk removed for pitchers | pitcher prospects with MiLB stats (reported) |
| 7 | Established pitchers: spine `tool_war`, per-league stat-weight hold-out, per-tool young development; depth chart / spring diff | established pitcher WAR, surplus, depth chart (reported) |
| 8 | Retire `career_outcome_probs`, pitcher outcome panel / comps / trade-card consumers, `prospect_value.py` pitcher path, per-league `FV_TO_PEAK_WAR_SP/RP` and clamp tables; migrations degrade gracefully | display only |
| 9 | Docs (`evaluation_system_overview.md`, `valuation_model.md`, `tools_reference.md`, `system_overview.md`, changelog, task list), architecture and cross-path consistency tests for pitchers, final report | none |

Phase 4 of the finalization plan (shape fix for hitters) then reuses `development_paths.py`.

## 11. Recommended details for review

| # | Item | Recommendation |
|---|---|---|
| R1 | "If it works" with no stall mass (R-C3) | median of the outcomes at or above the FV-40 WAR (the typical good outcome); the same definition for hitters in Phase 4 |
| R2 | RP surplus discount | keep at step 5, report the reliever surplus by tier; drop it only if the report shows double counting with the lower RP WAR |
| R3 | Accuracy / platoon penalties for pitchers | unchanged (not measured for pitchers); measured in the Phase 4 diagnostics |
| R4 | Draft-pool role | label if present, else arsenal rule (§7.2) |
| R5 | Stat-WAR weight for established pitchers | decided by the per-league hold-out at step 7 |
| R6 | League-season term | not in this spec; Phase 4 adds it to the shared core for both player types |

## 12. Out of scope

SP→RP conversion branch (needs multi-season role history); pitch-level development; stamina development; velocity,
platoon-split and hold effects (limited data, §2.6); two-way players (current handling); injury / prone in the bust
prior; upside tail beyond the measured potential raises.
