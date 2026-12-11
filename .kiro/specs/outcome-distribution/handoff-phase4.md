# Handoff — Outcome distribution Phase 4 (FV + surplus switch-over, hitters)

Project: `/home/thomas/projects/statsplusplus`. Work in this checkout (league data and
baselines live in gitignored `data/`; a git worktree will not have them).

Read first: `design.md` §0 (decisions 1–7), §5 / §5.1, §11, §12, §13; `tasks.md`
Phase 4 and the Baseline note; Tier 1 docs per the dev-agent steering. This is the
core-model change the whole spec builds to. Phases 1–3 are committed (`d69d506`,
`e1b0cc0`, `34ae177`).

## What exists (Phases 1–3)

- `evaluation/outcome_dist.py`: `outcome_distribution(...)`, `bust_probability`,
  `score_to_war`; `models/outcome.py` `OutcomeDist` (floor/ceiling WAR, bust_mass,
  closure_mean, κ, ladder thresholds; mean, quantiles, p_at_least, star/regular/
  bust probs, points(n)). Not wired into any value yet.
- `OUTCOME_PRIOR` in `evaluation/constants.py` + `ModelWeights` override.
- `data/outcome_validation.py` report (`config/outcome_validation.json`), run in
  `refresh.main` after fv_calc. It never feeds a value — keep it that way.
- `scripts/eval_baseline.py` captures the report into snapshots
  (`<lg>_outcome_validation.json`). That change may still be uncommitted — commit
  it together with the spec edits first (Step 0).

## Step 0 (I am asking for this commit)

Commit on main, staging by name: `scripts/eval_baseline.py`,
`.kiro/specs/outcome-distribution/design.md`, `tasks.md`, `handoff-phase4.md`.
Message: "Spec: Phase 4 upside tail + handoff; eval_baseline captures validation report".

## Phase 4 scope (hitter prospects only; one commit after the gate)

1. **Upside tail** (design §13), in the pure module.
   - Non-bust outcomes read against ceiling_WAR + U, U ≥ 0, total cap +2.0 WAR.
   - U = sum of yearly rises from current age to 27: per age band (≤19, 20–21,
     22–23, 24–25; none ≥ 26) a rise occurs at rate r_b with size drawn from that
     band's riser sizes, clamped per year at the pooled p90 of the other bands
     (vMLB ≤19 sizes are scouting reveals).
   - Rates/sizes are a CALIBRATION output, not read from the validation report:
     `calibrate.py` measures them from `ratings_history` (clean span, re-grade
     pairs excluded, same method as `outcome_validation` transitions and
     `data/emlb/tmp/outcome_proto/uptail.py`) and writes
     `OUTCOME_PRIOR.upside` into `model_weights.json` when the clean span is
     ≥ 1 season; otherwise the constants defaults apply (r: ≤21 0.15, 22–23 0.10,
     24–25 0.04 per year; sizes median 0.4, p90 0.9). Today that means eMLB
     (0.65-y clean span) uses defaults; vMLB and PPL are measured.
   - Precompute a small discrete U distribution per starting age; `points(n)`
     returns the joint (bust, F × U) grid; `mean_war`, quantiles, star/regular/bust
     probs include the tail. Tail off ⇒ results identical to the Phase 2 module.
2. **FV** (`fv.py` ceiling-anchored hitter path): fv_continuous =
   `fv_from_peak_war(dist.mean_war)` on the documented ladder
   (`FV_TO_PEAK_WAR_DEFAULT` + sub-40). Retire `FV_CEILING_STRENGTH` and the hitter
   use of `FV_TO_PEAK_WAR_BY_POS`; `calibrate` stops writing hitter BY_POS tables
   (keep SP/RP). Keep the existing integer tier / `fv_str` rounding conventions.
   Floor = `tool_only_score`, ceiling = the PAC-adjusted true ceiling fv_calc uses
   today.
3. **Surplus** (`player_value.py`, hitter prospects only): surplus = Σ weight ×
   compute_player_value at each distribution point (fv_continuous set to the
   point's ladder FV), with prospect `age_adjusted_discount`, `certainty_multiplier`
   and `option_mult` neutralized for those calls; scarcity, RP discount, time
   discount, salary/arb, ramp and aging unchanged. Reference implementation:
   `data/emlb/tmp/outcome_proto/proto.py` `make_wrapper` (gitignored; read, do not
   import). **Pitchers keep the full legacy stack** (they have no distribution yet;
   removing their multipliers would leave them with no risk at all). Established
   players unchanged.
4. **Schema**: `player_evaluation` (+ `prospect_fv` view) gain `fv_if_works`
   (ladder FV of the non-bust median), `bust_pct`, `star_pct`; migration in `db.py`;
   `risk` stays populated for pitchers, NULL for hitter prospects (Phase 5 changes
   displays). Update `scripts/eval_baseline.py` export to include the new columns.
5. **Legacy path**: route `surplus.prospect_surplus` / `prospect_surplus_with_option`
   callers (player-page fallback in `web/player_queries.py`, `scripts/prospect_value.py`)
   through the new path, or remove them if unreachable.

Do NOT touch Phase 5 consumers (lists, player page, outcomes.py adapter, draft
board, trade cards) beyond what keeps them working with the new columns.

## Gate (required before commit — report to me)

```
.venv/bin/python scripts/eval_baseline.py snapshot --tag phase4 --data-from baseline-s112
.venv/bin/python scripts/eval_baseline.py compare baseline-s112 phase4   # net effect of the spec
.venv/bin/python scripts/eval_baseline.py compare phase23 phase4         # this phase
```

Check against design §11 / §12 / §13:
- hitter tier counts per league (Phase 0 on the documented ladder: FV 60+ eMLB ≈17,
  vMLB ≈17, PPL ≈28 before the tail — the tail should add some);
- ANA (eMLB team 44) farm spot check: Del Vecchio, Palmeiro, Marshall, Kiefer,
  Josh Smith (id 56307), James Wood — FV, If it works, Bust %, Star %, surplus;
- Star % by current-FV tier vs FanGraphs (should rise for FV 45–55, ~unchanged 60+);
- Rookie/Draft hitter surplus watch item (was ×1.3);
- pitchers and established players: zero change vs phase23;
- invariant: fv_continuous == fv_from_peak_war(mean_war) and
  ≤ fv_from_peak_war(ceiling_war + 2.0) for every hitter prospect.

Never run refresh.py; never run the pipeline against `data/<league>` directly.
I am asking you to run the full non-live test suite and mypy; update tests that
encoded the old FV formula or multiplier stack; add the pipeline-invariant test.

## Docs and commit

End-of-session checklist: `valuation_model.md`, `evaluation_system_overview.md`
(FV and surplus sections rewritten to the new definition), `system_overview.md`
(new columns), `tools_reference.md`, `README.md` FV section, changelog, task_list,
tick Phase 4 in `tasks.md`, `scripts/check_docs.py`. Commit on main with specific
files staged, only after I approve the gate report. Do not push.
