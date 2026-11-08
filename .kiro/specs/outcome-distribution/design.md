# Shared Outcome Distribution — Design

Status: PLAN FINAL, Phase 0 SIGNED OFF (Session 112); Phase 1 not started. Core-model change: run in its own
session, from a clean tree, with cross-league before/after validation.

## 0. Final plan (read this first; §1–§10 are the research trail)

**What FV means.** Composite = ability now; ceiling = ability if every tool develops.
FV does not repeat them. FV is the **risk-adjusted value grade** used for prospect
lists and trades (FanGraphs-style 5-point tiers), shown with two explainers:
*If it works* (the outcome if he develops) and *Bust %* (chance he never becomes a
big-league part-timer). Bust % replaces the Low/Medium/High/Extreme risk labels.

**Decisions (hitter prospects, v1).**
1. **One FV definition — the documented one.** FV is the expected MLB role in
   peak WAR/season, per the existing role table (`farm_analysis_guide.md`; code
   `FV_TO_PEAK_WAR_DEFAULT` + `FV_SUB40_WAR_LADDER`): 40 bench (~0.5), 45 low-end
   regular/platoon (~1.2), 50 average everyday player (~2.0), 55 above-average
   regular (~2.9), 60 All-Star caliber (~4.2), 65 perennial All-Star (~5.5), 70 top-10
   (~7.0). The outcome's WAR comes from the run-space mapping (positional value
   already included), so one absolute ladder serves every position. Retires the
   per-league, per-position OOTP-OVR-derived `FV_TO_PEAK_WAR_BY_POS` ladders for
   hitters (the source of Lohr's FV 73 over a 61 ceiling). The percentile role
   anchors tried in §10–§11 are dropped (they were a session invention that
   contradicted the documented table). FV and ceiling are on different scales
   (absolute WAR role vs position-relative composite); FV > ceiling only occurs at
   org-filler level (ceiling ~22–25, ≤ 7 points) from the saturation floor.
2. **Outcome distribution** (pure module) between floor (tool grade) and ceiling:
   bust mass (stall at the floor) + non-bust realized share of the gap
   ~ Beta(mean = the league's calibrated gap-closure table, κ = 4). The ×1.1 upside
   knob is retired. **Upside tail (Thomas, Session 114, added for Phase 4; §13):**
   in the non-bust branch the ceiling itself can rise — the outcome is read against
   ceiling_WAR + U, U ≥ 0, sized from the league's observed rate and size of
   potential gains (upside half only: potential falls are already in closure < 1
   and the bust mass). Bust probability is a **documented provisional prior**
   (the "half strength" setting that passed spot checks): level base
   (Draft/Rookie .225, A-short .20, A .175, AA .125, AAA .075, MLB .025)
   + .015 per year older than the level norm, × min(1, gap/15), × (1 − stat_confidence).
3. **Statistics of one object.** FV = ladder grade of the distribution's MEAN WAR.
   If it works = ladder grade of the non-bust median. Bust % = P(peak below the
   FV-40 bench role) — proposed; adjustable. Ranking: FV tier, then continuous FV.

   Phase 0 tiers on the documented ladder (hitter prospects, prod → final):
   FV 60+ eMLB 44 → 17, vMLB 37 → 17, PPL 125 → 28; FV 55 68 → 63 / 46 → 86 /
   238 → 189. ANA: Del Vecchio 57.4, Palmeiro 55.0, Marshall 51.0, Kiefer 49.7;
   Lohr 55.4 (ceiling 61).
4. **Surplus = expectation** over the same distribution (each outcome priced by the
   real surplus model, release floor at zero). Removes the prospect
   `age_adjusted_discount`, `certainty_multiplier` and `option_mult` (the
   distribution owns risk and upside). Keeps scarcity, RP discount, time discount,
   salary/arb model, ramp and aging. Ships together with decision 2 (removing the
   multipliers alone inflates prospect surplus ×1.3, §5.1).
5. **Bug fixes riding along:** `peak_war_from_fv` sub-40 clamp (pitchers still use
   the ladder); established hitters with no FV but stat_confidence < 1 blending the
   ladder floor into tool_war (use composite WAR only); the legacy
   `surplus.prospect_surplus` path; `outcomes.py`'s separate engine (becomes an
   adapter over the distribution).
6. **Validation, not auto-fit.** Each refresh writes a report: slot-based population
   flow (§9.5) and ratings_history transition stats (§9.6–9.7). Development rates are
   NOT fitted from them until ≥ 3–4 full seasons of snapshots exist (§9.8: not
   identifiable yet; results swing FV 35 ↔ 60 by choice of target).

7. **One outcome vocabulary, on the FV ladder** (Thomas, Session 112). Every
   odds display — prospect lists, player page, Career Outcome panel, draft board
   C% / R% / AS% / Bust% columns and profile pills, trade cards — reads the same
   distribution with the same thresholds:

   | Label | Threshold (peak WAR/season) | FV ladder |
   |---|---|---|
   | Contributor | ≥ 0.5 | FV 40+ |
   | Regular | ≥ 2.0 | FV 50+ |
   | Star (All-Star) | ≥ 4.2 | FV 60+ |
   | Bust | < 0.5 | below FV 40 |

   Thresholds are read from the ladder constants (`FV_TO_PEAK_WAR_DEFAULT`), not
   hard-coded, so they move with it. Replaces `outcomes.py`'s 1 / 2 / 3 WAR hitter
   tiers. Expected effect on the draft board: Bust% falls (bar 1.0 → 0.5 WAR), AS%
   falls (bar 3.0 → 4.2 WAR); the profile-pill cutoffs (25 / 40 / 50 %) are re-tuned
   against the new numbers. Pitchers in v1 keep the legacy engine and its RP tiers
   (0.5 / 1.0 / 1.5) until they move onto the distribution.

**Out of scope v1.** Pitchers (keep legacy FV + risk label until a pitcher run-spine
gives them a real WAR floor, §9.2); a calibrated development model (§9.8);
draft-board percentile lever (follow-up: rank by distribution percentile instead of
hand-tuned `draft_value` risk/ceiling terms).

**Not yet measured — Phase 0 gate.** The exact combination above (role scale +
provisional prior + mean FV + expectation surplus) has not been run end-to-end; the
prototypes ran its pieces separately. It must pass the Phase 0 harness run and a
spot check before any code is written.

## 1. Problem

One player gets three development-risk stories from three engines that share no code:

| Engine | Where | Risk mechanism | Inputs |
|---|---|---|---|
| FV grade | `evaluation/fv.py` ceiling-anchored path | `p_dev` = age closure rate × 1.1 on the tool→ceiling WAR gap. **No bust mass.** | tool_only, true_ceiling, run-space WAR |
| Surplus | `evaluation/player_value.py` Step 4 | `age_adjusted_discount(level, age)` × `certainty_multiplier(composite, ceiling)` applied ON TOP of the FV-derived WAR | composite, ceiling, level |
| Career Outcome panel | `evaluation/outcomes.py` | 3 hand-tuned scenarios (base/mid/ceil) + logistic CDF + `age_adjusted_discount` | OOTP raw `ovr`/`pot`, `ceiling_fv = pot − 5`; called without calibrated weights |

Observed eMLB disagreement (Session 112):

| Player | FV-model expected WAR | Panel P(≥3 WAR) | Panel "most likely" |
|---|---|---|---|
| Josh Smith (24, AA) | 1.78 | 8% | 0.5–1.75 |
| H. Alicea (21, AA) | 3.79 | 29% | 0.75–2.25 |
| R. Del Vecchio (20, A) | 4.74 | 38% | 0.9–2.9 |

Spreading the FV model's own `p_dev` into a distribution (mockup) matches the stored
`peak_war` mean exactly but gives implausible shapes for young players (Del Vecchio
73% ≥4 WAR, Alicea 85% ≥3 WAR) because `p_dev` ≈ 0.92–0.96 at age 20–21 and nothing
models a bust. The realistic-looking bust risk currently lives only in surplus and the
panel, as separate un-calibrated discounts. Result: FV, surplus and the panel cannot
tell the same story (violates the "composite/ceiling/surplus/FV agree" principle).

## 2. Goal

One pure, per-league-calibrated distribution of a player's peak WAR. FV, surplus,
the Career Outcome panel, the bell curve, the draft board and the trade cards all
read from it, so they agree by construction.

Non-goals (v1): changing how composite/ceiling are computed; changing the run-space
WAR mapping; MLB-established players (they keep the stat-blended path; distribution
collapses to a point when gap ≈ 0).

## 3. Model

Pure module `src/statsplusplus/evaluation/outcome_dist.py` (no DB, no I/O):

```
outcome_distribution(floor_war, ceiling_war, age, level, bucket, params) -> OutcomeDist
```

- `floor_war`  = WAR of the pure tool grade (owned ability, Session 102 principle).
- `ceiling_war` = WAR of true_ceiling (run-space for hitters).
- Realized gap fraction `F` is a two-part mixture:
  - with prob `p_bust(age, level, bucket)`: `F ~ Beta` concentrated near 0
    (stalls at/near the floor; see decision D1 for below-floor outcomes);
  - else: `F ~ Beta(mean = m(age), concentration = κ)`.
- Peak WAR `= floor_war + F × (ceiling_war − floor_war)`.

`OutcomeDist` exposes: `mean`, `quantile(q)`, `p_at_least(war)`, `likely_range`
(P25–P75), and the tier thresholds the panel shows (Contributor/Regular/All-Star;
RP tiers). Gap ≤ 2 grade points → point mass at floor (finished player).

Invariants (tested):
1. `p_at_least` is monotone non-increasing in WAR.
2. Support is within [floor_war (or D1 lower bound), ceiling_war].
3. `fv_from_peak_war(dist.median)` IS the FV grade (the likely outcome); surplus is
   the EXPECTATION over the same distribution. Revised Session 112 after spot checks:
   FV = mean failed the eye test (top prospects −5 to −8 FV, bust tail dragging the
   grade); FV = median moves them only −1.5 to −2.5 while the bust risk is priced in
   surplus and shown in the outcome panel. One object, two statistics, no second path.
4. Finished player → all quantiles equal floor.
5. No numeric glitch near p→1 (the mockup's midpoint-integration P(≥1) < P(≥2) bug):
   use a closed-form/regularized-incomplete-beta implementation, no scipy (not a dep).

## 4. Calibration (`data/calibrate.py`)

Per league, persisted in `model_weights.json` under `outcome_dist`:
`m(age)` (closure mean, replaces `gap_closure_hitter`), `p_bust(age, level)`, `κ`.

Data reality (measured Session 112):
- `ratings_history` spans ≤2.6 years (PPL 2.6, vMLB 1.7, eMLB 1.1) — no league has
  observed a prospect reach peak.
- eMLB has a league-wide re-grade between 2033-09-05 and 2033-11-09: median young-
  hitter current tools −3, 80% declined. That is an artifact, not development.
- vMLB is 20-80 scale: coarse steps, most snapshot pairs show zero change.

Therefore calibration = **per-year hazard model, compounded to peak**:
1. Detect artifact snapshot pairs (league-wide median current-tool delta for age ≤23
   below a threshold, e.g. ≤ −2 raw) and exclude them.
2. From clean consecutive pairs, estimate per-year: gap-closure distribution and
   potential-drift distribution, by age band.
3. Compound year-by-year to age 27 → implied `m(age)`, `p_bust(age)`, `κ`.
4. Blend with a documented prior (D2) by sample size; history-poor leagues lean on
   the prior. Re-derived each refresh as history accumulates.

## 5. Consumers and migration

| Consumer | Change |
|---|---|
| `fv.py` ceiling-anchored hitter path | `expected_war` ← `dist.mean`. Drops `FV_CEILING_STRENGTH` (upside-friendliness becomes a calibrated parameter, not a hand knob). |
| `player_value.py` Steps 4–6 | Surplus becomes an EXPECTATION over the distribution: year-by-year surplus is computed at each outcome quantile (a bust year floors at release, i.e. surplus ≥ 0 per year, as the existing `max(0, war)` / `max(0, total)` do) and averaged. This replaces THREE multipliers that each approximate a piece of it: `age_adjusted_discount` (bust risk), `certainty_multiplier` (realization risk) and `option_mult` (upside convexity, up to +30%). KEPT unchanged: `scarcity_mult` (positional market), RP discount, `PROSPECT_DISCOUNT_RATE` time value, salary model, ramp/aging, stat_confidence fading (established players → point mass). Folds in the "surplus multiplier stack" audit item. Scope: D4. |
| `surplus.prospect_surplus` / `prospect_surplus_with_option` (legacy) | A FOURTH surplus path, still used by the player-page fallback branch (`player_queries.py` ~1671, prospect with no `player_evaluation` row) and `scripts/prospect_value.py`. Route both through `compute_player_value` or delete; do not leave a parallel engine. |
| `outcomes.py` | Replaced by a thin adapter over `OutcomeDist` (same return shape: `tiers`, `thresholds`, `likely_range`, `confidence`) so templates don't change in the first pass. Removes `ceiling_fv` and OOTP `ovr/pot` inputs. |
| `web/player_queries.py`, `web/queries.py` (prospect list, draft pool), `web/trade_queries.py`, `scripts/prospect_value.py` | Call the adapter; pass composite/tool/ceiling, not OOTP ovr/pot. |
| Draft board `contrib_pct` sort (`league.html`) | Reads adapter thresholds — values shift. |
| Player-page bell curve | Add a likely-range (P25–P75) bracket on the composite axis, mapped back via the inverse WAR mapping. |
| Pitchers | D3. |

Expected population movement: young high-gap prospects' FV goes DOWN (bust mass
added where today there is none); advanced near-maxed prospects roughly unchanged.
Must be measured before shipping (Section 6), not assumed.

### 5.1 Measured blast radius of the surplus edit alone (Session 112)

`data/emlb/tmp/surplus_blast.py`: removes only dev × certainty from stored surplus
(exact for the multiplicative part; option value and FV held fixed). Prospect
surplus would rise ×1.33 (eMLB), ×1.28 (vMLB), ×1.40 (PPL); Rookie-level ×2.2–2.4,
AAA ×1.08, MLB ×1.03–1.05. Top-100 surplus churn 15–25. So removing the
multipliers is NOT safe on its own: it is only correct together with the
distribution's bust mass lowering expected WAR. Phase 3 and Phase 4 must ship
together, and the net (not either half) is what gets validated.

## 6. Validation (gates)

1. **Baseline via git-stash**, run the real pipeline (calibrate → engine → fv_calc)
   on eMLB / vMLB / PPL before and after; diff `player_evaluation` tables. No
   hand-rolled re-implementation of the gates.
2. Report per league: FV distribution (counts per grade), FV movement by age band
   and level, surplus movement, top-100 churn, and a named-player table
   (Smith, Alicea, Del Vecchio, Marshall + top-10 of each league).
3. **Agreement check:** panel thresholds and `likely_range` are derived from the
   same object as FV; assert `fv_from_peak_war(mean) == fv_continuous` for all rows.
4. **Hold-out:** predicted 1-year closure / drift distribution vs observed on the
   most recent clean snapshot pair (held out of calibration): calibration curve +
   Brier score, per league.
5. Safety direction: confirm which cohorts move and in which direction match the
   intent (young high-gap DOWN, finished players ~0) before sign-off.

## 7. Decisions needed from Thomas (before Phase 1)

- **D1 Bust floor.** Bust = stall at the current tool floor (consistent with "keep the
  floor of tools that already exist"), or allow below-floor outcomes (potential
  collapse, which the history shows happens)? Recommendation: floor-bounded in v1;
  potential drift handled as a lower realized `F`, not negative.
- **D2 Prior.** With <3 years of history, the long-run shape needs a prior:
  (a) hazard compounding from history only, (b) a fixed industry-style prior
  (e.g. share of FV 50/55/60 prospects who become regulars), blended by sample size.
  Recommendation: (b) blended, documented as an assumption until history matures.
- **D3 Pitchers.** Include in v1 using composite/ceiling WAR (`peak_war_from_score`)
  as floor/ceiling, or hitters-only v1? Recommendation: include via the same
  distribution so the panel is consistent for all prospects; pitcher WAR mapping
  stays the legacy one.
- **D4 Surplus scope.** Replace prospect `dev_discount`/`certainty` with the
  distribution in v1 (bigger, cleaner), or leave surplus untouched in v1 and only
  unify FV + displays? Recommendation: replace — otherwise surplus keeps a third
  risk story.

## 8. Research artifacts (gitignored, from Session 112)

`data/emlb/tmp/devspread.py` (per-age closure/drift), `raw_delta.py` (snapshot
artifact detection), `likelihood_mockup.py` (+ `.html`), `ceiling_likelihood_mockup.html`.

## 9. Prototype results (Session 112)

Harness: `data/emlb/tmp/outcome_proto/proto.py` (+ `compare.py`). Runs the REAL
`fv_calc` on sqlite-backup copies of each league, variants differing only by the
patch. Priors (uncalibrated): bust base by level (Draft/Rookie .45, A .35, AA .25,
AAA .15) +.03/yr over level norm age, × min(1, gap/15), faded by (1−sc); bust =
stall at floor; non-bust F ~ Beta(closure(age), κ=4); FV = fv_from_peak_war(mean);
surplus = mean of real compute_player_value over 10 distribution points with
dev/certainty/option neutralized.

Pre-existing bug found (fix independently): `surplus.peak_war_from_fv` clamps every
FV < 40 to the FV-40 WAR (COF 0.5, SP 1.4), while `fv_from_peak_war` handles the
sub-40 ladder. 6,536 of 8,495 eMLB prospects are valued as FV 40 in surplus.
Fixing it alone: prospect surplus ×0.87 eMLB / ×0.85 vMLB / ×0.94 PPL (FV ≤35
surplus eMLB $3.7B → $68M). All comparisons below are vs this fixed baseline.

Hitters (eMLB; vMLB/PPL same direction, larger at full prior):

| Variant | FV60+ count | old-FV-60 median ΔFV | old-FV-45 ΔFV | hitter surplus |
|---|---|---|---|---|
| baseline | 69 | — | — | — |
| no bust (drop ×1.1, expectation) | — | −2.3 | −1.2 | ×1.08–1.25 |
| half prior | 28 | −5.0 | −2.6 | ×0.97 |
| full prior | 13 | −8.0 | −3.9 | ×0.79 |

Direction matches intent: near-finished (gap ≤5) ΔFV 0; AAA ≈ 0; high-ceiling
young prospects drop most (Del Vecchio 62.5 → 56.1 half / 54.2 full). Magnitude
is set almost entirely by the bust prior (PPL full prior: old FV 60 −15.8).

Not ready:
- Pitchers: the score→WAR table floors at ~0.86 WAR for any composite ≲41, so a
  pitcher "bust" still projects as a ~0.9-WAR starter; pitcher surplus rises ×1.6–1.8.
  Needs a real pitcher floor mapping first (D3 → hitters-only v1).
- Low-end convexity: expectation with a release floor gives FV ≤35 prospects real
  upside value (eMLB $68M → $4.8B; ~300 players > $5M). Economically the right shape,
  but its size depends on the upper-tail width (κ, closure), which is uncalibrated.

### 9.1 Spot checks (Session 112, eMLB hitters, half prior)

Quantile FV (P10/P25/MED/P75/P90) vs current FV: Del Vecchio 62.5 → 28/54/**60**/63/64
(mean 56.0); Alicea 57.4 → 44/52/**56**/58/59; Palmeiro 53.7 → 29/48/**52**/54/54;
Marshall 54.1 → 27/47/**52**/55/56; Strayer (AAA) 52.1 → 46/49/**51**/53/54; Zinn (AAA,
near-finished) 62.0 → 60/61/62/63/63. Current FV already sits at roughly the median
("if he develops normally"); the mean is pulled down by the bust tail. Population,
half prior, median ΔFV with FV = median vs FV = mean: old FV 60 −1.9 vs −6.8 (eMLB),
−2.4 vs −7.8 (vMLB), −1.6 vs −5.8 (PPL). Decision: FV = median (§3 invariant 3).

Open eye-test question: raw draftees with composite ~20 and ceiling 62–65 carry FV
63–64 today (e.g. Sean Carthon 18 Draft, Jean-Claude Prat 16 A); their median also
stays ~60–62. FV = median does not fix any over-rating there; that is the closure
table / 1.1 factor at ages 15–18, a separate calibration question.
Quirk: old FV 20 rows move +4.7 (eMLB), likely the floor/tool-vs-composite or
sat_bot edge; check before shipping.

### 9.2 Rerun with FV = median, hitters-only, half prior (Session 112)

Pitchers left on the production path. vs the sub-40-fixed baseline, hitters:

| | eMLB | vMLB | PPL |
|---|---|---|---|
| old FV 60 median ΔFV / surplus | −1.9 / ×0.88 | −2.4 / ×0.83 | −1.6 / ×0.87 |
| old FV 50 | −1.4 / ×0.94 | −1.6 / ×1.00 | −1.3 / ×1.06 |
| old FV 40 | −0.7 / ×1.23 | −0.3 / ×1.12 | −0.7 / ×1.28 |
| gap ≤5 ΔFV | 0.0 | 0.0 | 0.0 |
| total hitter prospect surplus | ×0.97 | ×1.02 | ×1.00 |
| top-100 surplus churn | 13 | 11 | 39 (tiny $ scale, near-ties) |

Harness bugs fixed during the rerun: FV must be read directly off the median WAR
(not round-tripped through compute_player_value, whose near-maxed blend shifted it:
Zinn 62.0 → 59.3 before the fix, 61.8 after); near-finished point mass keeps its FV
(Pfaff 56.9 → 52.1 before, unchanged after).

Largest drops to eyeball: eMLB 25-year-olds in A-ball with ~33/50 (FV 40 → 33);
vMLB amateurs (HS/College/Rookie) with very high current FV (Jeff Lohr 15 HS 32/61
FV 73.3 → 67.7 — current FV exceeds the stored ceiling, a pre-existing anomaly worth
its own look); PPL 22–23-year-olds at A/AA with ~20-point gaps (FV ~51 → ~45, 16% of
PPL old-FV-50).

### 9.3 Composite-scale FV prototype + population-flow check (Session 112)

`compfv.py`: real fv_calc with hitter FV read on the composite scale (composite
whose run-space WAR equals FV's expected WAR) and the inverse used for surplus's
FV→WAR. `cproto` = that plus the median/half-bust distribution. Pitchers and
established players: 0 rows changed. FV > ceiling: 8 / 43 / 19 → 0.

Scale fix alone vs production (hitters): FV moves up (+1 to +3 at FV 55–60, +4 to
+10 at FV 40–50; vMLB 1B down — Lohr 73.3 → 58.5 in cproto). Surplus unchanged at
FV 45+ (×0.99–1.05); FV ≤40 surplus drops (sub-40 clamp removed). Top-100 churn 2–11.

Population-flow check (the real finding). Per birth-year cohort, MLB hitters aged
26–30 with composite ≥ 50 ≈ 25 (eMLB) / 15 (vMLB) / 13 (PPL) per age-year. Hitter
prospects whose MEDIAN projected peak is ≥ 50, per age-year (ages 17–23):

| | eMLB | vMLB | PPL |
|---|---|---|---|
| production FV | 23–57 | 8–22 | 11–148 |
| composite-scale FV | 59–145 | 37–118 | 39–209 |
| + distribution (cproto) | 61–125 | 31–102 | 34–215 |

On an honest scale the model expects 3–7× more average-or-better regulars per
cohort than the leagues actually produce. The old OVR ladder's built-in FV+5
offset was masking this. Root cause: development expectations (gap closure
~0.8–0.9 at ages 17–21, ×1.1) assume most of the ceiling is realized.

Consequence for D2: calibrate closure / bust per league by POPULATION FLOW — fit
so that, per birth cohort, Σ P(peak ≥ X) over prospects matches MLB hitters per
age-year at ≥ X (X = 45/50/55/60). Uses only current data (no multi-year history
needed) and is league-specific by construction. Replaces the hand prior.

### 9.4 Population-flow calibration prototype (Session 112)

`flowfit.py` grid-fits closure scale S, bust multiplier B and spread κ per league so
that, per birth cohort (hitter prospects 18–21), Σ P(peak ≥ X) matches MLB hitters
aged 26–30 per age-year at tool-only grade ≥ X (X = 45/50/55/60). Targets use the
TOOL-ONLY grade (FV is a ratings projection; MLB composite carries a stat blend).

| per age-year (≥45/≥50/≥55/≥60) | eMLB | vMLB | PPL |
|---|---|---|---|
| MLB actual (tool-only) | 48 / 29 / 14 / 8.8 | 34 / 19 / 5.2 / 1.0 | 29 / 19 / 8.0 / 3.4 |
| production-like model | 147 / 62 / 20 / 6.2 | 113 / 46 / 10 / 1.6 | 119 / 54 / 19 / 6.9 |
| fitted | 67 / 32 / 11 / 4.0 | 43 / 19 / 4.7 / 0.8 | 44 / 21 / 7.5 / 2.5 |
| fit (S, B, κ) | 1.2, 1.5, 8 | 1.2, 2.0, 1 | 1.1, 1.5, 1 |

Read-outs:
- Fits are boom-or-bust: if a prospect develops he realizes ~all of the ceiling
  (S at the grid edge, closure capped 0.98); the lever is bust probability
  (fitted median by level: Draft/Rookie 0.63–0.78, A 0.35–0.38, AA 0.18–0.20, AAA 0.05).
  Weakly identified (4 thresholds, cross-sectional): S and κ trade off.
- eMLB cannot be fitted at the top: only 11.8 prospects per cohort have ceiling ≥ 60
  vs 8.8 MLB hitters per age-year at ≥ 60 → top ceilings must realize ~75% while the
  45-tier realizes ~35%. Either star potentials are under-scouted / rise over time, or
  realization depends on ceiling level. The hand-shaped bust formula can't express it.
- Pipeline run (`cflow`): surplus (expectation) is smooth and sensible — total hitter
  prospect surplus ×0.74 / ×0.64 / ×0.60; Draft/Rookie ×0.16–0.70, AAA/MLB ×0.9–1.1.
- **FV = median breaks under a calibrated boom/bust distribution**: when p_bust ≥ 0.5
  the median lands on the floor (vMLB Danny Medina 68.1 → 30.0, PPL old-FV-60 median
  −38), else near the ceiling (Del Vecchio 62.5 → 62.8). A cliff, not a grade.

Revised recommendation for the FV statistic: FV = outcome IF HE DEVELOPS (median of
the non-bust part, on the composite scale — ≈ today's FV), published WITH an explicit
bust probability as the risk dimension; surplus and the outcome panel use the full
calibrated distribution. This is the industry FV + risk pairing, keeps FV on the
ratings scale the user reads, and puts the calibrated bust rate where it is honest.
Supersedes §3 invariant 3 (median) pending sign-off.

## 10. FV definition — DECIDED (Session 112, Thomas)

Composite (now) and ceiling (if every tool develops) already describe the player;
FV must not rehash them. FV's job is VALUATION — top-prospect lists and trades.

- **FV = risk-adjusted value grade** (FanGraphs-style): the expected peak outcome
  over the calibrated outcome distribution (bust mass included), expressed on a
  20-80 **role scale anchored to the league's own MLB population**, in 5-point tiers.
  Prospect lists group and sort by FV tier (then by the continuous value).
- **Shown with it, to explain the grade:** *If it works* (the non-bust median
  outcome on the same role scale — the "raw value") and *Bust %* (calibrated).
- **Trades** price surplus = expectation over the same distribution (unchanged §5).
- Supersedes §3 invariant 3 (median) and the §9.4 "FV if he develops" proposal:
  invariant 3 is now `role_fv(composite_scale(dist.mean)) == FV`.

Role anchors (per league, recalibrated each refresh; hitters, tool-only grade of
MLB batters in the last full season): 40 = part-timer (100–300 PA) p25, 45 =
part-timer median, 50 = everyday-regular (400+ PA) median, 55 / 60 / 65 / 70 =
regular p75 / p90 / p97 / p99.5. Measured: eMLB 45→40, 48→45, 52→50, 57→55, 65→60,
72→65, 77→70; vMLB 46/48/53/56/59/62/66; PPL 47/49/54/59/62/67/76. Fixes the
"28-year-old AAA filler at composite 48 = FV 50" problem (now FV 45 = part-timer).

Mock (`mock_tiers.py`, flow-fit params, prospect_fv population only):

| hitter tiers today → new | 65+ | 60 | 55 | 50 | 45 |
|---|---|---|---|---|---|
| eMLB | 9 → 1 | 35 → 3 | 68 → 30 | 189 → 115 | 457 → 272 |
| vMLB | 13 → 3 | 24 → 9 | 46 → 33 | 80 → 141 | 196 → 316 |
| PPL | 11 → 0 | 114 → 0 | 238 → 5 | 213 → 42 | 270 → 112 |

Open before implementation:
1. Top tiers look too thin (PPL has no FV 60; eMLB 4 at 60+). Causes to separate:
   the hand-shaped bust formula (only its multiplier was fitted), the eMLB
   star-supply gap (§9.4), and boom/bust mean compression. Calibrate tier
   COUNTS against the population flow per tier, not just the four thresholds.
2. *If it works* is on the role scale while ceiling is on the composite scale — they
   can read inconsistently (vMLB Sandy Jasso: if-it-works 69 vs ceiling 66). Either
   show ceiling on the role scale in prospect views or label the scales.
3. Pitchers: needs the pitcher run-spine (or a pitcher role-anchor on the legacy
   composite) before they can join.
4. Old risk labels (Low/Med/High/Extreme) are replaced by Bust %.

### 9.5 eMLB star-supply gap — diagnosed (Session 112)

Not a model flaw: a legacy cohort. eMLB MLB hitters with tool grade ≥ 60 cluster at
ages 26–31 (9.3 and 6.7 per age-year vs 1.7 at 23–25). 45 of the 48 stars aged 26–31
came from the 2022–2027 draft classes, which are dense with custom-created players
(novelty names: Trevor Gretzky, Barry Bonds Jr., Red Ditt 78/79, Rob Deer Jr., Layne
Staley…). The 2025 class alone: 212 drafted hitters, 16 now ≥ 60. Classes 2028–2033
are 2.5–3× larger yet have realized 1–2 stars each so far, and their CURRENT star
ceilings (true_ceiling ≥ 60: 3–25 per class) look like a normal generated pipeline.
Ceiling-drift test inconclusive (ratings_history stores only the age-blended ceiling;
net flow is out of the ≥ 60 band, not in), so "potentials rise" is not supported.
vMLB shows the mirror image (star bulge at 23–25), PPL a normal curve.

Implication: "MLB hitters per age-year at ages 26–30" is not a steady-state supply
rate in leagues with cohort waves. Calibration targets must be robust to bulges:
- **Slot-based targets (recommended):** per cohort, expected new players reaching a
  role tier ≈ (league MLB slots at that tier) / (mean tenure at that tier). Slots come
  from the role anchors (§10: e.g. tier ≥ 50 = top half of everyday regulars =
  teams × lineup slots × 0.5), tenure from the league's own stat history (seasons
  per player at ≥ tier). League-agnostic, independent of which ages happen to hold
  today's stars.
- Fallback: average the per-age-year counts over a wider age window (24–32) to damp
  waves, and flag leagues whose age profile is lumpy.

### 9.6 Bust-curve shape refit — the discrete-bust structure is wrong (Session 112)

`bustfit.py` measured bust as an observable EVENT (released unsigned, or potential
collapse ≥ half the gap AND ≥ .015 wOBA) over one long clean span per league, by
level × age-vs-norm × gap. Result: events are rare and the fitted shape is unstable —
eMLB ~0.1%/yr (0.65-yr window; few releases recorded), vMLB 9%/yr, PPL 6%/yr; age
effect ×0.98 (vMLB) vs ×1.56 (PPL) odds/yr, gap effect ×0.36 vs ×0.93. Not a usable
curve, and nowhere near the 40–78% bust the §9.4 flow fit implied.

`gapflow.py` shows why: OOTP prospects don't bust in a step, the gap closes slowly
from both ends. Hitters ≤ 21 with real gaps, per year as share of the starting gap:

| | closed from below (current ↑) median [p10, p90] | eroded from above (potential ↓) median [p10, p90] |
|---|---|---|
| PPL (2.6 y) | +0.05 [−0.01, +0.20] | +0.04 [−0.04, +0.16] |
| vMLB (1.6 y) | +0.00 [−0.08, +0.20] | +0.19 [+0.02, +0.36] |
| eMLB (0.6 y) | +0.04 [−0.01, +0.26] | +0.00 [−0.11, +0.20] |

Median current-tool growth is ~0–5% of the gap per year with a long right tail (the
p90 developers close 20–26%/yr); potential erosion is strongly league-specific
(vMLB 19%/yr median). Over the years to peak, the typical prospect meets well below
his ceiling, a minority runs most of the way. The §9.4 "develop fully or bust" fit
was an artifact of forcing that shape (and of eMLB's distorted target, §9.5).

Revised model structure (replaces the mixture in §3):
- Per league, per age band: empirical joint distribution of yearly (current growth,
  potential erosion) as shares of the remaining gap, from clean snapshot spans.
- Simulate each prospect year by year to peak age (Monte Carlo or quantile
  convolution); peak = where current meets potential, or current at peak age.
- Outcome distribution = simulated peaks. FV = role-scaled mean (§10). *If it works* =
  e.g. P75 of the peak (or median of the top half). **Bust % = P(peak below a big-league
  role)**, e.g. below the FV 45 (part-timer) anchor — a defined outcome, not a fitted knob.
- Validate (not fit) against slot-based population flow (§9.5).
Caveats: windows are short (0.6–2.6 y) and seasonal (OOTP development is not uniform
through the year); eMLB's clean window starts after the 2033 re-grade. Rates should be
re-derived each refresh and get better as history accumulates.

### 9.7 Development-simulation prototype — fails the population check (Session 112)

`sim.py`: per league, bootstrap yearly (current growth, potential erosion) pairs by
age band from one clean ratings_history span; simulate each hitter prospect to age 27;
FV = role grade of mean peak WAR, If it works = P75, Bust % = P(peak < median part-timer).

Spot check (ANA): far harsher than any earlier variant — Del Vecchio FV 50 (32% bust),
Palmeiro 50, Marshall 45 (66%), Kiefer 40 (85%), Josh Smith 35 (95%). League tiers
today → sim: eMLB FV 50+ 300 → 46; vMLB 161 → 51; PPL 576 → 8.

Population check (expected hitters per cohort, ages 18–21, reaching the median-regular
grade vs MLB hitters per age-year at 26–30 at that grade): eMLB 11.5 vs 21.8, vMLB
1.2 vs 10.8, PPL 1.5 vs 9.2. The simulation produces 2–9× too FEW regulars — the
measured transitions cannot have produced the players who are in the majors now.
(The production model is 3–7× too MANY, §9.3.) Likely biases in the transition data:
short, seasonal windows (0.65–2.6 y; development in OOTP is not uniform through the
year), scout re-evaluation noise read as potential erosion (vMLB teens: median
potential −20% of gap/yr), and one-sided annualizing of short-window moves.

Resolution: use each source for what it measures well.
- **Shape from micro data:** relative development rates by age band / level / gap,
  and the spread, from ratings_history transitions.
- **Level from macro data:** one per-league development multiplier fitted so the
  simulated per-cohort supply matches the slot-based population target (§9.5).
- Validate on held-out spans as history grows; re-fit every refresh.

### 9.8 Hybrid shape + level prototype (Session 112) — not identifiable yet

`hybrid.py`: transitions from sim.py for shape; one per-league multiplier m
(growth × m, erosion ÷ m) fitted so per-cohort supply (prospects 18–21) matches a
slot-based inflow = MLB hitters at ≥ median-regular grade ÷ mean seasons as an
everyday regular (400+ PA).

| | target inflow/yr (old age-snapshot) | raw supply | fitted m | supply |
|---|---|---|---|---|
| eMLB | 41.2 (21.8) | 10.9 | 2.54 | 41.5 |
| vMLB | 38.7 (10.8) | 1.0 | 8.00 (grid edge) | 23.6 — cannot reach |
| PPL | 24.9 (9.2) | 1.4 | 3.52 | 24.9 |

Outcome fails the eye test the other way: scaling a near-zero-median, long-tailed
growth distribution ×2.5–8 and compounding over 6–11 years makes teenagers
near-certain (eMLB 16–18-year-olds with 21–41 now / 64–71 ceiling: bust 1–6%,
FV ~58–62; vMLB 15-year-old HS players FV 70). The slot target itself is uncertain
by ~2× (grade-vs-tenure mismatch; prospects 18–21 are not the only supply source).

Conclusion across §9.4–9.8: with ≤ 2.6 years of rating history, development
dynamics are NOT identifiable — results swing from 35 to 60 FV for the same
young player depending on which defensible target/shape is used. What IS robust
and data-independent:
1. Composite/role-scale FV (no FV above ceiling; one scale; §9.3, §10).
2. The sub-40 `peak_war_from_fv` clamp fix.
3. Surplus as an expectation over an outcome distribution (structure, §5).
4. FV definition: risk-adjusted value tier + If it works + Bust % (§10).
The development rates feeding the distribution should, for now, be an explicit,
documented PRIOR (production closure tables plus a moderate bust mass — the
"half prior" that passed spot checks), flagged provisional, with the population-
flow and transition checks recomputed every refresh as a validation report until
history is long enough to calibrate (target ≥ 3–4 full seasons of snapshots).

## 11. Phase 0 gate run (Session 112)

`compfv.py final` (real fv_calc, DB copies) + `phase0.py` report. Hitter prospects
in the prospect_fv population; production on the same data as baseline.

| | eMLB | vMLB | PPL |
|---|---|---|---|
| FV 60+ prod → final | 44 → 3 | 37 → 22 | 125 → 0 |
| FV 55 / 50 prod → final | 68→61 / 189→226 | 46→54 / 80→205 | 238→28 / 213→236 |
| median FV change, old FV 60 / 50 / 40 | −6.2 / −1.8 / +0.6 | −4.6 / +0.4 / +4.5 | −9.3 / −6.3 / −3.3 |
| hitter prospect surplus | ×0.93 | ×0.87 | ×0.98 |
| Rookie-level surplus | ×1.29 | ×1.27 | ×1.37 |
| top-100 surplus churn | 13 | 10 | 39 (tiny $) |
| flow: expected regulars/cohort vs slot inflow | 32.5 vs 41.2 | 15.6 vs 38.7 | 18.1 vs 24.9 |

ANA (eMLB) top: Del Vecchio FV 55 (if it works 58.7, bust 15%), Palmeiro 55 (56.2,
14%), Marshall 50, Kiefer 50, Kaplan 50, Smith 45 (47.8, 40%), Wood 45. Lohr (vMLB)
73.3 → 55; Zinn 62.0 → 60.5; Pfaff unchanged tier. Flow now 0.4–0.8× the slot target
(production was 1.5–3× over); the slot target itself is uncertain ~2×.

Open for sign-off:
1. Top tiers thin, worst in PPL (0 at FV 60) and eMLB (3). Two levers: the top role
   anchors (60 = regular p90 is steep; eMLB's p90 is inflated by the custom-player
   cohort, §9.5 — composite 65 vs vMLB 59) and young players' mean being pulled under
   the if-it-works line by bust mass. Candidate: anchor 60 at regular p85 and/or
   compute anchors from the league's steady-state regulars rather than the snapshot.
2. Rookie-level surplus rises ×1.3 (expectation convexity + dropping the 0.45 level
   discount) while the population checks suggested low-level bust should be higher,
   not lower. Watch item; may want a higher Rookie/Draft bust base.
3. PPL moves most (production was the most inflated there, §9.3).

## 12. External baseline: FanGraphs prospect valuation (Session 112)

Source: Ben Clemens, "Introducing an Updated Method for Prospect Valuation" and
"The Details of Our New Prospect Valuation Methodology" (FanGraphs, July 2026;
builds on Craig Edwards 2018, Wang, McKinney, Creagh, DiMiceli, Zimmerman).
Method: BA/FG Top-100 prospects 2005–2018 converted to FV tiers; WAR accrued in
team-control years; busts are KEPT as zero-WAR, zero-surplus rows (no exclusion,
no bust threshold). Per FV tier they publish three outcomes, all expectations
over hits and busts:

| FV | Hitter surplus | Hitter control WAR | Hitter star odds | Pitcher surplus | Pitcher star odds |
|---|---|---|---|---|---|
| 70 | $195M | 27.5 | 87.5% | $195M | 87.5% |
| 65 | $95M | 13.5 | 40% | $95M | 40% |
| 60 | $82M | 12.5 | 33% | $70M | 21% |
| 55 | $55M | 8 | 17.5% | $45M | 7% |
| 50 | $45M | 7 | 13.5% | $33.5M | 7% |
| 45+ | $18.5M | 3.2 | 6% | $15M | 3% |
| 45 | $14.5M | 2.5 | 3.5% | $9.5M | 1.5% |
| 40+ | $8M | 1.2 | 1.8% | $7M | 1% |
| 40 | $5.5M | 0.75 | 0.8% | $4M | 0.4% |
| 35+ | $2M | 0.3 | 0.4% | $1.5M | 0.4% |

Star = two or more 4+ WAR seasons during team control. $/WAR is non-linear
(~$7M at 0–1 WAR, $8.5M at 1–2, $13M above 2).

Implications:
- Confirms §0: FV tier carries an EXPECTED value that already includes busts
  (FV = mean; surplus = expectation with a zero floor). FanGraphs defines no bust
  threshold; their headline odds metric is the UPSIDE one (star odds).
- Display recommendation: **Star odds** = P(peak ≥ FV-60 / ~4 WAR) as the primary
  odds number (matches FanGraphs), plus **Bust %** = P(peak < FV 40, i.e. no
  meaningful MLB role ~0.5 WAR) — the closest analogue to FanGraphs' zero-WAR rows.
- External sanity target (not a fit): per-tier star odds from our distribution vs
  the hitter column above; per-tier surplus in a league with $/WAR near MLB's.
  Prototype eMLB (~$7M/WAR) already lands near it: FV 45 Smith $16.4M / Wood $14.5M
  vs FG $14.5M; Del Vecchio (FV ~57) $67.8M vs FG 55–60 $55–82M.

## 13. Upside tail — measured, specified for Phase 4 (Session 114)

**Why.** The Phase 2–3 validation report showed the distribution is hard-capped at
the ceiling, so Star % (peak ≥ FV-60 WAR) is structurally 0 for anyone whose ceiling
is below FV 60: eMLB current-FV 55 / 50 / 45 hitters 6% / 0.5% / 0% vs FanGraphs
star odds 17.5% / 13.5% / 3.5% (different event — two 4-WAR seasons in control —
so directional only). FanGraphs notes "talent levels aren't stationary": players
get upgraded. OOTP potentials also rise.

**Measured** (`data/emlb/tmp/outcome_proto/uptail.py`; potential = tool-wOBA of the
potential hitting tools, change converted to peak WAR per 600 PA; one clean span per
league, eMLB after the 2033 re-grade). Share of hitters whose potential rose by
≥ 0.25 peak WAR per year, and rise size among risers:

| age | eMLB (0.65 y) | vMLB (1.55 y) | PPL (2.61 y) |
|---|---|---|---|
| ≤ 19 | 31%, median +0.43 (p90 +0.96) | 10%, +1.91 (p90 +4.36)* | 12%, +0.38 (p90 +0.78) |
| 20–21 | 21%, +0.41 (+0.84) | 6.5%, +0.42 (+0.92) | 14%, +0.46 (+0.67) |
| 22–23 | 17%, +0.41 (+0.92) | 7%, +0.43 (+0.87) | 12%, +0.45 (+0.77) |
| 24–25 | 7.5%, +0.44 (+0.78) | 2%, +0.42 (+0.51) | 3.5%, +0.29 (+0.47) |

Falls (≤ −0.25 WAR/yr) are more common everywhere (33–83%) — partly scouting
re-evaluation noise; they are NOT re-applied (already in closure/bust).
*vMLB ≤ 19 sizes are amateur scouting reveals (draftees' potentials re-rated on
signing); clamp per-year rise size at the band's p90 of the pooled other bands.

**Model (Phase 4).** Non-bust branch only:
- Per remaining development year (age → 27), a rise occurs with the league's
  per-age-band rate r_b; its size is drawn from that band's empirical riser sizes
  (clamped, above). Total U = sum of rises, capped at +2.0 peak WAR.
- Outcome WAR = floor_WAR + F × (ceiling_WAR + U − floor_WAR). Bust branch unchanged.
- Implementation: precompute per league a small discrete distribution of U by
  starting age (e.g. 9 quantiles, Monte-Carlo or convolution at calibrate time) and
  mix it into `OutcomeDist` (points(n) carries the joint F × U grid).
- Provisional like the bust prior: `OUTCOME_PRIOR.upside` defaults when a league has
  too little history (r: ≤ 21 0.15/yr, 22–23 0.10, 24–25 0.04; size median 0.4,
  p90 0.9); league-measured values from `outcome_validation` transitions once the
  clean span is ≥ 1 season. Measured, not fitted to FanGraphs.

**Effects to verify in Phase 4** (gate, before commit): Star % by current-FV tier vs
§12 (should rise for FV 45–55, roughly unchanged at 60+); If it works and FV move up
modestly for young high-gap prospects; surplus up for young players (expectation
convexity) — re-check the §11 Rookie/Draft ×1.3 watch item with the tail on; FV
still ≤ role(ceiling + cap).

## 14. Pre-spec vs final: surplus ranking result explained (Session 116)

Backtest `acc-pre` (`feba5fe`) vs `acc-final` (`9253532`) on the as-of data: hitter FV
ranks better in every league and cohort, but overall surplus Spearman fell in vMLB
(.512 → .469) and eMLB (.344 → .293) while rising in PPL (.268 → .313).
`data/emlb/tmp/acc/surp_rank.py` decomposes it:

| | vMLB | PPL | eMLB |
|---|---|---|---|
| share at exactly $0, old → new | 62.6% → 66.5% | 42.8% → 42.8% | 59.6% → 70.6% |
| within age × level surplus ρ, old / new | .608 / .604 | .561 / .567 | .477 / .475 |
| within age × level FV ρ, old / new | .708 / .738 | .614 / .644 | .650 / .695 |
| players old valued, new zeroes: n, mean old $, realized O1 | 206, $0.9M, −0.31 | 0 | 444, $0.6M, −0.85 |
| realized O1 of players both models zero | −0.83 | −0.81 | −1.14 |
| both > $0: surplus ρ old / new | .152 / .138 | .009 / .140 | .177 / .125 |

Reading: (1) Among comparable players (same age and level) surplus ranking is
unchanged and FV ranking improved. (2) The overall drop is mostly the $0 boundary:
the pre-spec sub-40 clamp gave marginal filler $0.6–0.9M; the final model zeroes them.
They realized below replacement (economically $0 is right) but above the deep-zero
group, so zeroing them costs rank correlation without costing value. (3) The rest is
age composition: surplus correctly pays for youth and control, and a 0.7–1.6-year
horizon cannot observe young players' payoff. Conclusion: no evidence the surplus
model got worse; its gain is level calibration (per-tier $ closer to FanGraphs §12),
not ranking. Backtest going forward should report within-stratum ρ and exclude the
sub-replacement zero boundary from surplus ranking metrics.
