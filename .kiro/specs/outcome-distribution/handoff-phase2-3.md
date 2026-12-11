# Handoff — Outcome distribution Phases 2 + 3

Project: `/home/thomas/projects/statsplusplus`. Work in this checkout (league data and
baselines live in gitignored `data/`; a git worktree will not have them).

Read first: `design.md` §0 (decisions 1–7) and §12; `tasks.md` Phases 2–3 and the
Baseline note at the top; Tier 1 docs per the dev-agent steering. Phase 1 is done
(`b44119c`, `d69d506`): `peak_war_from_fv` and `fv_from_peak_war` are exact inverses
including the sub-40 ladder.

**Hard rule:** nothing that feeds `player_evaluation`, `prospect_fv`, composites, FV,
surplus or any web display may change. Phases 2–3 only ADD code, constants and a
report. Phase 4 (wiring FV/surplus to the distribution, retiring the hitter
`FV_TO_PEAK_WAR_BY_POS` ladder) is a later session — do not start it.

## Phase 2 — pure module (no I/O, no DB)

- New `src/statsplusplus/evaluation/outcome_dist.py`; `OutcomeDist` dataclass in
  `statsplusplus.models`.
- `outcome_distribution(floor_score, ceiling_score, age, level, bucket,
  stat_confidence, params, comp_mapping, run_anchor) -> OutcomeDist`.
  `floor_score` = pure tool grade (`tool_only_score`), `ceiling_score` = true ceiling
  (both composite scale). Score → peak WAR via the run-space spine per bucket:
  `saturate_war(runs_to_war(composite_to_runs(score, comp_mapping, bucket), run_anchor), run_anchor)`.
  Hitters only in v1; SP/RP raise a clear "not supported" error.
- Model (decision 2): realized share F of the floor→ceiling WAR gap.
  - With probability `p_bust`, F = 0 (stall at the floor).
  - Otherwise F ~ Beta(mean = gap-closure rate for age, κ = 4). Closure table =
    the league's `gap_closure_hitter` from `model_weights.json`, else
    `GAP_CLOSURE_HITTER_DEFAULT`. No ×1.1 `FV_CEILING_STRENGTH`. Mean capped at 0.98.
  - `p_bust` = level base (Draft / Rookie / USL / DSL .225, A-Short .20, A .175,
    AA .125, AAA .075, MLB .025) + .015 per year older than `LEVEL_NORM_AGE`,
    clamped to [0, 0.425], × min(1, gap / 15) × (1 − stat_confidence),
    gap = ceiling_score − floor_score.
  - Gap ≤ 2 (or ceiling WAR ≤ floor WAR) → point mass at the floor WAR.
- `OutcomeDist` exposes: `mean_war`, `quantile(q)`, `p_at_least(war)`,
  `nonbust_median_war`, `bust_prob` (peak < FV-40 WAR), `star_prob` (peak ≥ FV-60
  WAR), contributor (FV 40) and regular (FV 50) probs, and `points(n)` → list of
  (weight, war) = bust mass + n Beta mid-quantiles (Phase 4 prices surplus as the
  expectation over these). All thresholds read from `FV_TO_PEAK_WAR_DEFAULT`
  (40 = 0.5, 50 = 2.0, 60 = 4.2), never hard-coded (decision 7).
- Beta math without scipy: regularized incomplete beta by continued fraction
  (betacf) + `lgamma`; quantile by bisection. Must be monotone and stable near
  mean 0.98 (the prototype's grid integration gave P(≥1) < P(≥2) there — don't copy it).
- Reference prototype (gitignored, read-only, do not import):
  `data/emlb/tmp/outcome_proto/proto.py` (bust formula, quantiles) and `phase0.py`.
  Its `BUST_BASE × BUST_MULT 0.5` is the prior above.
- Tests `tests/evaluation/test_outcome_dist.py`: p_at_least monotone non-increasing;
  support within [floor WAR, ceiling WAR]; finished player = point mass; mean of
  `points(n)` ≈ `mean_war`; bust/star in [0, 1] and consistent with p_at_least;
  stat_confidence 1 → no bust mass; incomplete-beta CDF matches known values; no
  glitch near mean 0.98.

## Phase 3 — prior constants + validation report

- `OUTCOME_PRIOR` in `evaluation/constants.py` (κ, level bust bases, age slope,
  gap-full 15, cap), per-league override via `model_weights.json` key
  `OUTCOME_PRIOR` through `ModelWeights`. Documented as PROVISIONAL (design §9.8:
  development rates not identifiable from ≤ 2.6 years of history).
- Validation report, computed each refresh, never used to fit anything. After
  fv_calc write per-league JSON (proposed `data/<league>/config/outcome_validation.json`;
  check RULES.md storage layout and pick the right home):
  - slot-based regular inflow per year (MLB hitters ≥ median-regular tool grade ÷
    mean seasons as an everyday regular, 400+ PA);
  - expected regulars per birth cohort (hitter prospects 18–21, from the new
    distribution's regular prob);
  - per-tier mean star_prob vs the FanGraphs hitter reference (design §12);
  - ratings_history transition medians (current growth / potential erosion per age
    band), league-wide re-grade snapshot pairs excluded.
  Reference logic: `scripts/eval_baseline.py` (`_metrics`, `_regular_tenure`) and
  `data/emlb/tmp/outcome_proto/gapflow.py`. A report failure must never fail a
  refresh (log and continue).

## Validation (required)

```
.venv/bin/python scripts/eval_baseline.py snapshot --tag phase23 --data-from baseline-s112
.venv/bin/python scripts/eval_baseline.py compare phase1 phase23
```

Every number must be identical to `phase1` (only new files may appear). Do not run
refresh.py; never run the pipeline against `data/<league>` directly. Run the new
tests, the existing evaluation tests and mypy (new modules in mypy scope, passing).

## Docs and commit

End-of-session checklist: `evaluation_system_overview.md` (new module, marked not
yet wired), `tools_reference.md`, `system_overview.md` (new report file),
`STRUCTURE.md`, changelog, task_list, tick Phases 2–3 in `tasks.md`,
`scripts/check_docs.py`. Commit on main staging specific files; do not push.
Report the zero-diff compare result.
