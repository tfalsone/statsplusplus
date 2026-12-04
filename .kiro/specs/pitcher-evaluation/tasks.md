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
- [ ] 1 Spine: `evaluation/pitcher_runs.py`, `calibrate` writes `pitcher_run_space` (movement tool, per-league rate fits with the sign / t rule, league constants h, x9, q, ρ, β, δ_SP, intercept, IP volume and stamina slope, `sat` anchors per league and role fit with the hitter-anchor filters, standard errors); `xruns9` written out per design §4.2 (HBP as a walk at the league constant; BABIP term ρ·9·q·(BABIP^ − BABIP_lg) at weight ½); `saturate_war` (the hitters' function) on both ends for path WAR, linear spine kept for ranking and floor / ceiling; report `pitcher_spine_report`; tests (monotone, no clamp, role offset, both tails bend, league without HRA / PBABIP). Gate: V-S1 including the spine vs direct-fit comparison (within .02, else report), V-S2; zero diff everywhere.
- [ ] 2 Development measurement: per-tool pitcher rates and the joint triple sample in `data/development_rates.py` / `models/development.py`; prior extension (leave-one-out for vMLB and PPL) storing **both** movement definitions (`hra` and `movement`), selected per league by `pitcher_run_space.movement_tool` (eMLB runs on the movement-rating rates); `evaluation.service` reader; rates version +1. Gate: V-D1 coverage per tool; zero diff on evaluation output.
- [ ] 3 Distribution: `evaluation/development_paths.py` (generic in the rating vector, deterministic, joint draws, per-age `F` / `M` path tables, pure Python, no numpy dependency), `evaluation/pitcher_dist.py` (saturated path WAR, `OutcomeDist` interface), invariants (FV non-decreasing in floor, ceiling and each tool; weights sum to 1; PBABIP fixed) and a **1-rating (hitter-shaped) vector test** so Phase 4 needs no change to the core. Gate: V-D2; wall time per league for the distribution step; full `fv_calc` must not more than double on any league (else reduce N or reuse paths per (age, gap) bin and report the accuracy cost); prototype report on frozen data, no consumer.
- [ ] 4 Pitcher FV and odds: prospects from the distribution on the absolute ladder (D9); evaluation bucket from the new `pitcher_role` (option a: used by `player_inputs`, the engine, `fv_calc`, the batch calibrate; shared `assign_bucket` unchanged; its direct callers move in finalization Phase 5); penalties as WAR shifts; `player_inputs` fields (PBABIP, HRA, stamina, usage role); remove the legacy pitcher `calc_fv` branch, RP cap 55, `RP_POT_DISCOUNT`; remove the draft-board relief discount (−5 / −2 tweener, `rp_discount` setting and slider; old settings files still load); `pitcher_outcome_probs` in `evaluation.service`. Gate: V-P tier counts, FV moves, RP FV distribution, RP Bust % / Star % distributions with named closers (Bust definition unchanged; note to `outcome-presentation` on role-relative expectations), V-P tails (mass and mean WAR below `sat_bot`, hitters and pitchers side by side per league), bucket flips SP → RP / RP → SP with named examples and the pages that change, draft-board order change (top 50 and RP positions moved, per league), TB / CHC / ANA spot checks, role-fallback agreement.
- [ ] 5 Prospect surplus = expectation over the distribution (legacy multiplier stack retired for pitchers). Gate: surplus by tier, hitter : pitcher ratio at equal FV, RP surplus by tier (R2).
- [ ] 6 Performance modifier (D8 for pitchers); PAC and stat risk removed for pitchers. Gate: V-D1 with vs without; spot checks (young outperformers, old underperformers).
- [ ] 7 Established pitchers: spine `tool_war`, per-league stat-WAR weight hold-out (R5), per-tool young development; depth chart and spring read `war_rate`. Gate: next-season WAR hold-out, diff of depth chart and spring pages.
- [ ] 8 Retire `career_outcome_probs`, the pitcher outcome panel / comps / trade-card consumers and `prospect_value.py` pitcher path; remove per-league `FV_TO_PEAK_WAR_SP/RP` and the composite → WAR clamp tables from the calibrated output (graceful degradation until a league's next calibrate). Gate: page golden.
- [ ] 9 Docs (owning Living docs per `docs/README.md` §2, verified lines, changelog, task list), architecture tests, cross-path consistency test for the pitcher sample, final report (V-P, V-5).

## After this session
- [ ] **Release-blocking:** Phase 4 of `evaluation-model-finalization` moves hitters off the Beta model onto `development_paths.py` (shape fix, league-season term, "If it works" per R1); the release does not ship two distribution engines. The core stays generic from step 3 on.
- [ ] `outcome-presentation`: changeup development finding as a display item.
- [ ] Re-measure spine and development when a second clean season exists (eMLB first usable cycle).
