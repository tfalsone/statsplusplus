# Pitcher Outcome Distribution — Design

> **SUPERSEDED (Session 121)** by `.kiro/specs/pitcher-evaluation/` (design.md, tasks.md). Kept for history. Its blocker
> (the composite → WAR clamp below 40) is resolved by the pitcher run spine; its D1–D7 are replaced by decisions P1–P7
> there (one absolute FV ladder, per-tool joint development, spine-based WAR, surplus as an expectation).

Status: PLANNED (Session 116), not started. Core-model change: own sessions, clean
tree, before/after against frozen snapshots. Extends `outcome-distribution` (hitters,
committed through `4022176`) to SP and RP prospects. The hitter release is held until
this ships; both go out together.

## 1. Why

Hitter prospects now get FV = ladder grade of the outcome-distribution mean, surplus =
expectation over the same distribution, and If it works / Bust % / Star %. Pitchers are
still on the legacy path: FV = `current + p_dev × gap` read off the per-league OVR-era
`FV_TO_PEAK_WAR_SP/RP` ladders, surplus = legacy multiplier stack (dev × certainty ×
option × scarcity × RP discount), odds from the old `outcomes.py` engine, a risk label.

Consequences today (snapshot `final`, Session 116):
- Hitter and pitcher prospects are valued by different models, so trade comparisons
  across them are inconsistent. eMLB hitter : pitcher prospect surplus went 1.4 → 1.7
  over the hitter spec.
- Phase 1's sub-40 fix collapsed low-level pitcher surplus (eMLB Rookie pitchers
  $358M → $32M) with nothing replacing the risk logic.
- Displays mix two vocabularies (hitters: Bust % / Star %; pitchers: risk letter).

## 2. The blocker: pitcher score → WAR has no floor

Pitcher composite → WAR comes from per-league linear MLB regressions tabulated only at
composite 40–80 (`COMPOSITE_TO_WAR` SP/RP); below 40 it clamps (eMLB SP 0.86 WAR,
vMLB 0.69, PPL 0.20). Measured (Session 116):

| | eMLB | vMLB | PPL |
|---|---|---|---|
| pitcher prospects with current tools < 40 | 97% | 97% | 93% |
| pitcher prospects with ceiling < 40 | 46% | 76% | 29% |
| MLB SP current-tool p10 / median (2 seasons) | 46 / 52 | 44 / 50 | 43 / 48 |
| MLB RP current-tool p10 / median | 42 / 48 | 42 / 49 | 44 / 50 |
| MLB pitchers with tools < 40 | 0–5% | 1–5% | 2–3% |
| mean WAR of MLB RPs with tools < 42 | −0.36 (n 17) | −0.30 (n 17) | −1.39 (n 3) |

A pitcher below ~40 has no MLB role, yet the clamp values his floor (the bust outcome)
as a usable starter. A distribution built on this mapping is meaningless (the
outcome-distribution §9.2 prototype found exactly this). **Fix the mapping first.**

## 3. Decisions (proposed; Thomas to confirm before Phase 1)

- **D1 Sub-40 mapping.** Extend each league's pitcher regression line below 40 down to
  the composite where it reaches 0 WAR, then continue with the documented sub-40 role
  ladder's slope (`FV_SUB40_WAR_LADDER`: 35 = 0.0 … 20 = −2.0 for the FV↔WAR side;
  for score→WAR use the same per-point slope), floored at the league's `sat_bot`.
  Measured anchors (MLB RPs < 42 ≈ −0.3) are a check, not a fit (n is tiny).
  Calibrate writes the extended table; `peak_war_from_score` reads it. Pure,
  monotone, continuous at 40.
- **D2 One FV ladder per role, documented.** SP FV↔WAR on `FV_TO_PEAK_WAR_DEFAULT` +
  sub-40 ladder (same as hitters: FV 60 = 4.2 WAR = an FV 60). RP on
  `FV_TO_PEAK_WAR_RP_DEFAULT` + its sub-40 extension. Retire the per-league
  OVR-era `FV_TO_PEAK_WAR_SP/RP` tables. Keep the RP FV cap at 50 and
  `RP_POT_DISCOUNT` as production applies them.
- **D3 Role: value in the assigned bucket (v1).** SP prospects are valued as SP, RP as
  RP, as `assign_bucket` decides today. SP→RP conversion is the classic pitcher bust
  mode, but its rate is not measurable from ≤ 2.6 years of history; model it later as
  an explicit outcome branch (deferred, §7). Avoids stacking an unmeasured mechanism
  (lesson from hitter Phase 4).
- **D4 Pitcher bust prior: measured relative to hitters, provisional.** Start from the
  committed hitter `OUTCOME_PRIOR` structure (half strength, monotone by level). Scale
  the level bases by the measured ratio of pitcher to hitter potential erosion in
  `ratings_history` (Phase 0; clean spans, re-grade pairs excluded). No tuning toward
  tier counts, FanGraphs or the backtest. Document as provisional; per-league override.
- **D5 Penalties as production applies them.** Existing pitcher FV adjustments (Acc,
  platoon/stuff split, RP cap/discount) apply after the distribution-mean FV and, as
  for hitters, shift every distribution point's WAR so surplus follows FV.
- **D6 Surplus = expectation.** Same as hitters: price each distribution point, with
  prospect dev / certainty / option neutralized. **Keep** scarcity, time discount,
  salary/arb, ramp/aging and the RP surplus discount (a market effect, not a
  development risk).
- **D7 No upside tail** (deferred for hitters too).

## 4. External reference (FanGraphs, Clemens July 2026; design outcome-distribution §12)

Pitcher column per FV: 60 $70M / 21% star, 55 $45M / 7%, 50 $33.5M / 7%, 45 $9.5M /
1.5%, 40 $4M / 0.4%. Hitter-to-pitcher surplus ratio at equal FV: 1.17 (60), 1.22 (55),
1.34 (50), 1.53 (45). Sanity check only, not a fit target.

## 5. Gates (every model phase)

- `scripts/eval_baseline.py snapshot --tag <phase> --data-from baseline-s112`, compare
  vs the previous phase AND vs `final` (current hitter model, pre-pitcher).
- Hitters and established players: zero rows changed (all pitcher phases).
- Pitcher tier counts per league; FV > ceiling count (must not rise).
- Spot check ANA pitchers: Joe Dale, George Soriano, Eury Perez, Bob Schoeff, Bubba
  Damron, Jim Hamm, Pete Starks — FV, If it works, Bust %, surplus.
- Pitcher surplus by level and FV tier vs §4; hitter : pitcher ratio at equal FV.
- Backtest (`data/emlb/tmp/acc/`) as a guardrail only: floor-only row, within age ×
  level ρ (outcome-distribution §14), $0 boundary excluded; no parameter fitted to it.
- Stop for Thomas's approval before each commit.

## 6. Out of scope (v1)

Pitcher run-space spine (FIP / RA9 run components) — the composite stays grade-space;
two-way players (keep current handling); injury/`prone` in the bust prior.

## 7. Deferred

SP→RP conversion branch (needs multi-season role history); upside tail (both roles);
injury-prone bust adjustment; pitcher run-space spine.
