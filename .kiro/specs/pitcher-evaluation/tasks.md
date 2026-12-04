# Pitcher Evaluation — Tasks

Design: `design.md`. Release blocker G7 of `evaluation-model-finalization`. Each step is its own commit that passes the
full suite on its own (allow-list edits in the same commit), plus `mypy` and `check_docs`; frozen-data
`eval_baseline snapshot --data-from baseline-s112` compared with the previous step; `scripts/research/page_golden.py`
diff; hitters byte-identical (V-F); a gate report (tables plus decisions), then stop for Thomas's approval. No push, no
rebase onto main, no app or migrations against live data.

## Phase A — Research (done, reviewed)
- [x] Pitcher run spine, role, per-tool and per-pitch development, performance modifier on frozen vMLB / PPL (eMLB reference); `scripts/research/pitcher_{common,spine,development,performance}.py`.
- [x] Thomas's decisions P1–P7 (`design.md` §3).

## Phase B — Spec
- [x] `design.md`, this file; `pitcher-outcome-distribution` marked superseded.

## Phase C — Build
- [ ] 1 Spine: `evaluation/pitcher_runs.py`, `calibrate` writes `pitcher_run_space` (per-league rate fits with the sign / t rule, β, δ_SP, IP volume and stamina slope, standard errors); `development_rates_report`-style report `pitcher_spine_report`; tests (monotone, no clamp, role offset, league without HRA / PBABIP). Gate: V-S1, V-S2; zero diff everywhere.
- [ ] 2 Development measurement: per-tool pitcher rates and the joint triple sample in `data/development_rates.py` / `models/development.py`, prior extension (leave-one-out for vMLB and PPL), `evaluation.service` reader, rates version +1. Gate: V-D1 coverage per tool; zero diff on evaluation output.
- [ ] 3 Distribution: `evaluation/development_paths.py` (generic, deterministic, joint draws), `evaluation/pitcher_dist.py` (`OutcomeDist` interface), invariants (FV non-decreasing in floor, ceiling and each tool; weights sum to 1; PBABIP fixed). Gate: V-D2; prototype report on frozen data, no consumer.
- [ ] 4 Pitcher FV and odds: prospects from the distribution on the absolute ladder (D9); `bucket` from role label / usage and the arsenal fallback (§7.2); penalties as WAR shifts; `player_inputs` fields (PBABIP, HRA, stamina, usage role); remove the legacy pitcher `calc_fv` branch, RP cap 55, `RP_POT_DISCOUNT`; `pitcher_outcome_probs` in `evaluation.service`. Gate: V-P tier counts, FV moves, RP FV distribution and named closers, TB / CHC / ANA spot checks, role-fallback agreement.
- [ ] 5 Prospect surplus = expectation over the distribution (legacy multiplier stack retired for pitchers). Gate: surplus by tier, hitter : pitcher ratio at equal FV, RP surplus by tier (R2).
- [ ] 6 Performance modifier (D8 for pitchers); PAC and stat risk removed for pitchers. Gate: V-D1 with vs without; spot checks (young outperformers, old underperformers).
- [ ] 7 Established pitchers: spine `tool_war`, per-league stat-WAR weight hold-out (R5), per-tool young development; depth chart and spring read `war_rate`. Gate: next-season WAR hold-out, diff of depth chart and spring pages.
- [ ] 8 Retire `career_outcome_probs`, the pitcher outcome panel / comps / trade-card consumers and `prospect_value.py` pitcher path; remove per-league `FV_TO_PEAK_WAR_SP/RP` and the composite → WAR clamp tables from the calibrated output (graceful degradation until a league's next calibrate). Gate: page golden.
- [ ] 9 Docs (owning Living docs per `docs/README.md` §2, verified lines, changelog, task list), architecture tests, cross-path consistency test for the pitcher sample, final report (V-P, V-5).

## After this session
- [ ] Phase 4 of `evaluation-model-finalization` reuses `development_paths.py` for hitters (shape fix, league-season term, "If it works" per R1).
- [ ] `outcome-presentation`: changeup development finding as a display item.
- [ ] Re-measure spine and development when a second clean season exists (eMLB first usable cycle).
