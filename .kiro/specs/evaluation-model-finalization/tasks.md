# Evaluation Model Finalization — Tasks

Design: `design.md`. Each phase is its own session, starts from a clean tree, ends with a
frozen-data snapshot (`python3 scripts/research/eval_baseline.py snapshot --tag <phase> --data-from
baseline-s112`), a compare against the previous phase, a short gate report (tables plus the
decisions needed), and a stop for Thomas's approval. Never tune toward the backtest. Never
run the app or migrations against live league data.

## Phase 0 — Housekeeping and decisions
- [x] Thomas answers D1–D7 (`design.md` §5). D1 decided (B + safeguards); D2 decided (no settings by default, experimental hidden fields); D3 decided (A: every league learns, re-grades included frame-relative, no toggle; D1 re-grade restart reversed); D4 decided (A: cuts are real erosion, reversal checked in Phase 1); D5 decided (C: Phase 1 fix released alone as v1.25.1, the rest on `model/outcome-distribution`); D6 decided (TB, CHC, ANA + 10 biggest movers per league); D7 decided (keep the caps stashed as a reference).
- [x] D7: the uncommitted 17+ caps are stashed (`stash@{0}`), kept as a reference, not applied.
- [x] Commit this spec, the pitcher spec drafts and the `task_list.md` notes (on `model/outcome-distribution`).
- [x] Rebase `model/outcome-distribution` onto `main` after v1.25.1 (drop the duplicated Phase 1 commit `d69d506`).

## Phase 1 — Measurement module (read-only, zero model change)
- [x] `src/statsplusplus/data/development_rates.py`: per league, per player type, per age 17–26 — growth and potential-revision quantiles, their joint pairing, n, years; whole annual cycles **with re-grades included**, every change measured relative to the MLB-regular frame (median change of 400+ PA regulars over the same pair), top-1% gainers per age trimmed from means; rating-noise floor from near-zero-development pairs.
- [x] Released players kept in the measurement as stalled at their last snapshot (R-C1); scouting-noise mean correction by gap band (R-I1).
- [x] Bootstrap confidence ranges on every rate (R-I5); cycle boundaries per R-E4.
- [x] Pure pieces (chain / effective closure, noise deconvolution) in `evaluation/`, with unit tests on synthetic data.
- [x] Diagnostics (report only, D4): growth-only closure beside the default (cuts as real erosion); year-to-year reversal of potential changes (window-1 change vs window-2 change by band, as in `design.md` §2.7).
- [x] Write `config/development_rates.json` from `outcome_validation.run` (report only; nothing reads it yet), with a rates version; `eval_baseline.py` freezes it with the data (R-E1).
- [x] Start storing fielding ratings in `ratings_history` (R-I3; schema + refresh only, nothing reads them yet).
- [x] Gate: with re-grades excluded and no frame adjustment, reproduces `data/baselines/clean_leagues.json` (vMLB, PPL) within rounding; then report the D3 method (re-grades included, frame-relative, trimmed) per league, eMLB included, side by side.

- [x] Revised D3 (follow-up): detect engine switches per rating group (hitting tools; pitcher stuff / movement / control; current and potential) and neutralize the switch pair (zero development, chain the rest); record switches in `development_rates.json`; remove the MLB-regular frame from the default (peak-age-regular frame as a diagnostic).
- [x] Re-run the comparison: old method, revised default, and the "exclude cycles containing a switch" sensitivity; per-cycle closure table for every age (hitters and pitchers); run the full hermetic test suite in the worktree.

- [x] Second follow-up: quiet-period cycle boundaries (revised R-E4); switch threshold of 2 raw points on the league scale; detection only on pairs ≤ 90 days, longer shifted pairs exclude their cycles. Re-run old | default | excl and the per-cycle tables; full suite, mypy, check_docs.

- [x] Third follow-up (D3 second revision): exclude cycles containing an engine switch (instead of neutralizing); exclude cycles with any snapshot gap > 180 days; a league with no usable cycle runs on the prior with a report note. Re-run and confirm vMLB / PPL match the clean cycles; full suite, mypy, check_docs.

## Phase R — Unification refactor (behavior-preserving; `architecture.md`)
Each step its own commit; frozen-data `eval_baseline` output byte-identical to the previous step unless the step is marked as changing output (then a report).
- [x] Thomas decides A1–A4 (`architecture.md` §7). A1 store every displayed player; A2 store the value path; A3 order 1 → R → 2 → 3; A4 ratchet from R1.
- [x] R1 architecture tests (four §5 rules, `ast` import scan) with an allow-list of today's violations and a length pin (A4); every later R step shrinks it.
- [x] R1 `EvaluationContext` + `load_evaluation_context` (slot for `development_rates.json`, filled in Phase 2); migrate every context reader (zero diff). Gate passed: `r1-before` vs `r1-after` byte-identical for eMLB, vMLB and PPL.
- [x] R2 `PlayerInputs` + loader; migrate `RATINGS_SQL` copies and hand-built input dicts (zero diff except the draft-pool norm-age workaround, reported).
- [x] R3 `evaluation.service.evaluate` wrapping today's paths; `fv_calc` calls it and writes `player_value_path` (A2); tests: totals = sum of years, no-override `evaluate` reproduces the stored path (zero diff on existing outputs).
- [x] R4 Exit check: only the `batch` scores mode of `data.player_inputs` remains (`composite` / `legacy` modes and `PlayerInputs.to_dict(level_default)` deleted with the on-the-fly paths); diffs reported. Keep main's fixed behavior when replacing the player-page fallback (real surplus from the unified model, as `_prospect_surplus_detail` on main) and `get_player_card` (works for an untracked hitter).
- [x] R4 Batch coverage for every displayed population; remove on-the-fly FV / odds / surplus paths (reported diff).
- [x] R5 `data.evaluation_store`; typed readers, rule 6 ratchet (130 -> 74 table-naming constants); dates, single/batch lookups, aggregates and scripts migrated (zero diff). Remaining: page queries driven by the views and joined to players / ratings / stats (list queries) and `LEFT JOIN player_surplus` decorations in roster queries; they move when R6/R7 replace those page paths, or by a decision to move list SQL verbatim into the store.
- [x] R6 The trade calculator slow path moves onto `evaluate(..., overrides)` and keeps main's fixed behavior: an override without a bucket works (bucket from the stored evaluation or the inputs loader), and no `sqlite3.Row.get` / lowercase `pot_*` keys (regression intent: `tests/test_cli_smoke.py` override case on main).
- [x] R6 (done, Session 119) trade calculator, offseason, FA contract what-if through `evaluate(..., Overrides)` (zero diff); depth chart and spring read the stored value path (diff reported in the changelog). `projections.project_war` / `project_ovr` remain only as fallbacks for players without a stored path and inside `project_era` / `project_fip` (R8 deletes the dead parts).
- [x] R6 What-ifs through `evaluate(..., overrides)`: trade calculator, offseason, depth chart, spring (depth chart / spring diff reported).
- [x] R6 follow-up (Session 119): `player_value_path.war_rate` (full-season talent WAR, no playing-time ramp) beside `war`; depth chart and spring read `war_rate`, surplus and the player-page value table keep `war` (diff vs R4 reported).
- [x] R7 / R8 `project_war` / `project_ovr` deleted; `project_era` / `project_fip` take the path WAR (R8).
- [x] R7 Move `projections`, `draft_settings`, `draft_board` core (and the comps used by the player page) into the package; one presentation adapter (`statsplusplus.presentation`); `draft_value` stops re-applying risk / Acc=L (pitcher order change reported in the changelog).
- [x] R8 (Session 119) Allow-list empty for production (130 -> 0) with the research tier `scripts/research/` declared and enforced (rule 7); production web / CLIs on `evaluation.service`; legacy CLIs thin over the store and `evaluate`; one WAR model (`project_war` / `project_ovr` deleted, ERA/FIP from `war_rate`); legacy `prospect_surplus` deleted; comps scale fix; cross-path consistency test. Diffs in the changelog. **Phase R complete.**

## Phase 2 — Common prior and per-league blend (zero FV change)
Pre-work (done): the cross-path consistency test also runs on the synthetic fixture league in CI; one carrying-tool bonus implementation in `evaluation/carrying_tools.py` (page golden 1,009 / 1,009 byte-identical); `projections.project_ratings` added to Phase 3.
- [x] `DEVELOPMENT_PRIOR` in `evaluation/constants.py`: pooled vMLB + PPL, generated by `development_rates_report.py prior --write`, documented spans, `n`, method, source settings recorded as unknown.
- [x] Prior and blend load through `EvaluationContext` (`development_rates`, `experimental_development`); `evaluation.service.development_rates(ctx, kind)` computes the blend from the stored per-season rates and the current prior, no loader of its own (A3).
- [x] Count evidence by **season**: `cycle_season` labels each cycle by the year with the most regular-season games inside it; `TypeRates.seasons` pools overlapping cycles; the prior weights every season equally (vMLB 1 season, PPL 2).
- [x] Uncertainty from the between-season spread (`between_season_spread`, per age band, pooled over ages and leagues with two or more seasons; PPL is the only one today, so 3-4 degrees of freedom per band), not the player bootstrap.
- [x] Blend `w = S / (S + 2)`; once-per-season update (`is_current`: rates version, prior version, regime, every whole cycle recorded); safeguards: whole quiet-period cycles, engine-switch and over-180-day-gap cycles excluded, restart only on a change between two filled-in experimental sets, per-age minimum of 40 own distinct players (else the prior), season-break flag (newest season vs earlier seasons or the prior, flag only).
- [x] Experimental, hidden Settings fields (`experimental_development`): regime markers and divergence warning only.
- [x] Cold start: no usable cycle (eMLB today) runs on the prior with a note.
- [x] Gate: V1 and V2 coverage on the blended rates, per league and age band (`development_rates_report.py validate`); full suite, mypy, check_docs; `eval_baseline` `p2-after` byte-identical to `r8-after`.
- Decisions taken while building (for Thomas's review): V1 for vMLB is a within-season split by player id (one season only); coverage is an interval because the quantiles often sit in the "no change" mass; the PPL mean-within-CI test is circular (one season pair estimates the spread it is judged by); the prior includes PPL's own seasons, so V1 uses a leakage-free prior (vMLB plus the training season only).

## Phase 3 — Mean fix: replace closure tables (hitters and pitchers together)
Phase 2 review decisions applied first: V1 miss recorded (league-season term in Phase 4, non-independent package odds in outcome-presentation); leave-one-out prior for the source leagues.
- [x] Hitter distribution reads its closure mean from the league rates (`closure / (1 - p_bust)`); `closure_cap_by_age` retired; `calibrate`'s `gap_closure_*` stay as report output for one release.
- [x] Pitcher legacy `calc_fv` reads the same rates (table swap; the bust-discount step is gone because the measured closure already includes stalls).
- [x] One development source (R-C2): `player_value` growth of young established players and `projections.project_ratings` read the rates; `calibrate` `age_runway` / `expected_gap` no longer read (report only); `_UNIFIED_WAR_RAMP` stays a playing-time term on `war` only.
- [x] One documented end of development from the measured rates (`development_end_age`, hitters 25); aging tables unchanged, so between the end of development and age 27 the player sits at his ceiling (see decision in the Phase 3 report).
- [x] `projections.project_ratings` reads the single development model.
- [x] Carrying-tool bonus tested like PAC: not supported; removed from the page data (model already off).
- [x] `stash@{0}` reviewed and dropped.
- [x] Gate: frozen-data compare vs `p2-after` (`phase_compare.py p2-after p3-after`), page harness summary, full suite, mypy, check_docs.

## Pitcher evaluation (own session, before Phase 4; release blocker, G7)
- [x] Research (Phase A, reviewed) and spec (Phase B) done: `.kiro/specs/pitcher-evaluation/` (design.md, tasks.md; supersedes `pitcher-outcome-distribution`). Build steps 1-9 are in its tasks.md.
- [ ] Research -> spec (`.kiro/specs/pitcher-evaluation/`, supersedes `pitcher-outcome-distribution`) -> build: pitcher run spine, development by component and pitch, distribution, FV per D9, surplus as an expectation, consumers via `evaluation.service`. Hitters byte-identical throughout.

## Phase 4 — Shape fix: outcome distribution from the rates

**Order (Thomas, after the live-data preview of the finished pitcher work).** The preview, `main` code vs this branch on copies of the live leagues (`data/<lg>/tmp/eval_before_after.md`), showed three open questions. The rest of Phase 4 changes the top of the distribution again, so they are answered first, one gated step each:
1. **Checkpoint scorecard (done, Session 122; STATUS.md §3a):** run the Phase 5 head-to-head scorecard now (`main` vs this branch on as-of data, scored on the next season), with three questions added. Do the high-ceiling young prospects (ceiling ≥ 65, age ≤ 21) progress more than the new FV implies? Are established relievers under-projected (mean peak WAR fell 1.17 → 0.54 vMLB, 0.89 → 0.25 eMLB)? Does the middle-tier deflation rank prospects better than `main`, with the floor-only baseline beside both? Report only. If relievers are confirmed under-projected, a reliever fix goes before item 2.
2. **Top-end value check** (the item below; value side only, development speed is dropped as a candidate after question A) decides the FV definition (mean, or busts counted at replacement level) before hitters move onto paths.
3. **Hitter arbitration fit** (the release-blocking item below).
4. The remaining items. The team page is 6.3 s on this branch against 1.0 s on `main` (the depth chart re-prices each pitcher in its chart role); bring it back under the performance budget (R-E2) without dropping the re-pricing.

Kept as they are: the measured development rates, the pitcher spine and the middle-tier deflation (`main` graded 14 % of PPL hitter prospects FV 50+).
- [ ] Decide the If it works definition before coding (R-C3).
- [ ] Replace stall mass + Beta with the convolved growth × revision distribution (`design.md` §4.3), exposed through the same `OutcomeDist` interface (`mean_war`, `p_at_least`, `quantile`, `points`).
- [ ] Bust % / If it works / Star % from the new object; Star % possible below a 60 ceiling via potential raises.
- [ ] Accuracy as a measured rate modifier (L, A vs H, VH) if V1 supports it; otherwise keep the −5 and record why.
- [ ] **PAC has been inactive (pitcher spec §2.6 item 17):** `MILB_LEVEL_DISCOUNTS` is read but never written, so PAC and the stat risk modifier change no prospect in any league, on main too. D8 is therefore "add a performance modifier or not", not "replace PAC". First remove the PAC / stat-risk path (`compute_performance_adjusted_ceiling`, `compute_stat_risk_modifier`, `_apply_milb_context`) and confirm with `eval_baseline` that it is a no-op (every row byte-identical). The discounts are not written.
- [ ] Performance modifier, add or not (D8, was "replaces PAC"): measured in the development-rates module per league (pooled vMLB + PPL by season as the prior), linear, symmetric, bounded, sample-weighted, faded by MLB stat confidence; growth and potential revision both shifted. Remove `compute_performance_adjusted_ceiling` from FV, surplus and odds paths (one place, `evaluation.service`). Re-test `compute_stat_risk_modifier` the same way; keep or remove on the evidence. Gate: V1 coverage with vs without the modifier; spot checks incl. young outperformers and old underperformers. **It replaces PAC only if it passes the held-out pinball test that the pitcher modifier failed** (pitcher spec §5.3, step 6 review): β fitted on the other league, pinball loss over P10 / P50 / P90 of the realized next-cycle shares, and mean bias by residual group. It must improve the loss in both directions; otherwise hold it, as for pitchers. Report whether the effect on FV is one-sided (paths bounded below at current ratings). If it is enabled, shifted paths are an exact per-player rebuild, not a grid.
- [ ] **Release-blocking (G7, one surplus model): hitter arbitration fit.** Hitters still use `ARB_HITTER_*`, an exponential in a WAR-derived rating; pitchers moved to a per-league contract fit at the pitcher step 7 review (`data/arb_fit.py`). Measured against awarded salaries (`scripts/research/arb_award_check.py`, one-year arbitration contracts, 3-5 service years), the hitter curve pays vMLB hitters 1.44× actual and eMLB 2.31× (1.2-3.9× by WAR band and year), so hitter surplus is understated against pitchers'. After the pitcher fit, the hitter : SP prospect surplus ratio at FV 50 is vMLB 0.91 and eMLB 0.78, and eMLB pitchers hold 59 % of prospect surplus against 43 % of MLB WAR. Fit hitters the same way (ln(salary / minimum) on the WAR record and arbitration year, shrunk toward a pooled prior, any position term only by the sign / |t| rule), and report surplus moves and the hitter : pitcher ratio.
- [ ] **Release-blocking: V-5 and playing time, after the hitter arbitration fit** (pitcher spec §9 final report and §7.3 step 9 review). Do not tune toward FanGraphs. (a) Re-measure V-5 (prospect surplus per FV tier vs FanGraphs, Clemens 2026) and the hitter : pitcher surplus ratio at equal FV once hitters are on the contract fit; at the pitcher program's end pitchers ran $18.8–21.3M at FV 45 and $67–78M at FV 55 (scaled to $8M/WAR) against FanGraphs' $9.5M / $45M, and pitcher : hitter at equal FV 0.82–1.41 against FanGraphs' 0.66–0.82. (b) Measure expected innings and plate appearances over all rostered player-seasons, zero and injured seasons included (not only BF ≥ 100 / full-time seasons), for pitchers and hitters, and report how much that lowers expected WAR by role and age; this also covers the vMLB starter arbitration gap at the projected WAR (1.25× actual by usage role). (c) Report hitter V-5 beside pitcher V-5.
- [ ] Selection growth (pitcher spec §2.6 item 14): pitchers with a qualifying minor-league line grow .07–.16 of the gap a year more than the drawn rows' mean in vMLB, whatever their results. Check whether hitters with a qualifying line (≥ 150 PA) show the same. Report only; it is not modelled.
- [ ] Graduation cliff: surplus drops when stat confidence crosses 0.1 (switch to the composite-based projection); make the hand-off continuous, report the diff.
- [ ] eMLB runs low at every FV tier while it is prior-only (D9 test): re-check after its first clean quiet-period season; do not tune.
- [ ] League-season term (Phase 2 decision): add a shared league-season shift to growth and potential revision, sized from the between-season spread of `DEVELOPMENT_PRIOR` (per age band), so a whole league-season moves together; re-run V1 (PPL 1955 -> 1954 hitters ages 17-22 is the case it must cover).
- [ ] If V1 shows independent years mispredict (D4), add the measured cross-year reversal to the convolution.
- [ ] Diagnostics (R-I2): work ethic, MiLB playing time, injuries (pitchers), age-for-level as rate modifiers; keep only if V1 supports. **Planning-session screen** (frozen baseline-s112, clean cycles vMLB 2033-10 → 2034-10 and PPL 1954 / 1955; players 17–24 with a tool gap ≥ 3, released players left out; each candidate added alone to age; out-of-league test transfers the slope only; script `data/vmlb/tmp/dev_drivers.py` in the main checkout, to move into `scripts/research/`). Per-cycle share of the gap, vMLB / PPL:

  | Candidate | Hitters, growth | Pitchers, growth | Potential revision | Screen |
  |---|---|---|---|---|
  | Gap size | −.004 / −.002 per point (t −5.1 / −3.4) | none | hitters +.007 / +.001 | Larger gaps do **not** close faster (the gap-share rate already gives more points to bigger gaps; hitters close slightly less). No speed-up for high ceilings |
  | Potential level | +.0015 / +.0003 | inconsistent | **hitters −.007 / −.003 (t −10 / −7); pitchers −.004 / −.004 (t −6 / −8)**, held out better both ways for pitchers | Higher potentials are cut more than the flat revision rates assume. Candidate rate modifier on revision; feed into the top-end value check |
  | MiLB playing time (log PA / BF) | +.022 / +.012 (t 16 / 12), held out better both ways | +.018 / +.010 (t 14 / 8), better both ways | none | Strongest, but measured in the same season as the growth (partly consequence). Re-test with the **prior** season's playing time before use |
  | Young for level (years under the level's median age) | +.019 / +.010 (t 5 / 5), better both ways | +.022 / +.010 (t 6 / 4), better one way | none | Passes for hitters; pitchers borderline |
  | Work ethic (H / N / L) | +.013 / +.010 per step (t 2.4 / 2.5), better both ways | vMLB +.026 (t 5), PPL ≈ 0 | none | Passes for hitters (high vs low ≈ +.025 a year, about a sixth of mean growth); pitchers fail |
  | Intelligence, scouting accuracy | signs flip | signs flip | small | Fail |
  | Injury proneness | — | — | — | Not testable (not rated in PPL); injury history not stored |

  Build step: for each passing candidate (prior-season playing time, young for level, work ethic for hitters, potential level on revision), run the held-out V1 pinball test used for the performance modifier (fit on one league, score the other, both directions) and keep it only if it improves in both. Modifiers act on the growth / revision shares as an exact per-player path rebuild, not a grid.
- [ ] Performance within budget (R-E2); invariant tests (R-E5).
- [ ] Spot checks reconfirm FV = mean with the wider distribution (R-I6).
- [ ] **Top-end value check (report only, before any change).** Thomas's case: eMLB Konnor Griffin (18, draft SS, 41 / 71, FV 52.5, If it works 56.6, Star 22 %, Bust 24 %, $46.6M) vs Mike French (23, MLB SS, 52 / 52, FV 50.0, $38.0M); no GM would trade Griffin for French, yet the model puts them 23 % apart. Measure, per league, for prospects with Star % ≥ 20 or ceiling ≥ 65 (hitters and pitchers):
  - Surplus by FV and by Star % next to published prospect-value research (FanGraphs surplus-by-FV tables, Clemens 2026), reported as a ratio to FV 50; the research is context, not a target.
  - How much each compressing part costs the top end, with the part swapped out in turn: FV as the mean (vs the If it works / median grade), linear $/WAR (vs a star premium per WAR), the top saturation bend (`sat_top` at p98 vs the league's real top full-time WAR seasons), the prospect time discount (5 %/yr), and arbitration absorbing star surplus.
  - Bust % for 18–19-year-old amateurs vs the draft-boundary revision finding (pitcher spec §2.6 item 11): is the bust branch optimistic for draftees?
  - FV = mean vs a bust branch floored at replacement level (FV counts a bust's negative WAR; surplus floors it at zero). Report the FV moves for high-variance prospects.
  Then Thomas decides between a star premium, a change to the top bend or FV definition, or leaving the gap to the trade layer. Do not tune toward trade behaviour or the research tables; the Phase 5 scorecard and later realized debut-class value (V4) are the evidence.
- [ ] Storage for `outcome-presentation` (its Step 1): `player_outcome_points`, likely-low / likely-high bands on `player_value_path`, `player_outcome_drivers`, outcome-summary history; typed store readers.
- [ ] Sub-40 ladder below the league floor: FV 20 sits at the league's hitter `sat_bot` (vMLB −1.00, PPL −1.06) and FV 25 at −1.2 WAR, so `fv_from_peak_war` / `peak_war_from_fv` run backwards between FV 20 and 25 below the floor. Fix both functions for both player types (monotone at any floor), report the hitter diff (penalized hitters' surplus points pass through the kink), and remove the pitcher FV-20 clamp in `evaluation/fv.py` (a workaround from pitcher-evaluation step 4, design §5.2).
- [ ] Gate: V1 coverage of predicted vs realized window outcomes; spot checks; display check on snapshot copies.

## Phase 5 — Surplus, displays, docs, release
- [ ] Confirm surplus pricing unchanged in code; report per-tier surplus vs FanGraphs (V5, context).
- [ ] Re-tune display cut-offs that depended on the old odds (draft-board pills, profile labels, `BUST≥60%` flag).
- [ ] Risk labels read riskier at 23+ after Phase 3 (closure scale x2): retire them for hitters here; pitchers once pitcher odds move to the distribution.
- [ ] Consumer audit (§7.3): grep every reader and recompute path; remove `draft_value` risk / accuracy double counting for pitchers; migrate waiver wire and draft-sim off the risk label; pitcher career-outcome panel on the new rates.
- [ ] **Downstream systems not covered above** (planning review after pitcher step 7). Each gets a before / after report on snapshot copies; fix where noted, otherwise confirm and record.
  - **History discontinuity:** stamp every stored snapshot (`history/prospects.json` FV history, `history/roster_notes.json`, outcome-summary history, farm-report risers / fallers, beat-reporter inputs, the outcome-presentation E8 feed) with a model version; comparisons run only within a version, or the release boundary is labelled as a model change, so the release is not read as every prospect moving.
  - **Rule 5 ranking:** `_rule5_target_score` normalizes FV over 40–65, and relievers now top out near FV 45, so reliever upside collapses to about 0. Re-run the vMLB Rule 5 board and check it against Thomas's named targets (Kieffer, Fruin, Toole, Alaimo, Nitz, Steve Brown); if relievers fall out for that reason alone, normalize upside within role or on Star %. Cut candidates read established-reliever surplus, which moved at pitcher steps 7 and C: re-check them too.
  - **Untested league shapes:** fixture leagues for a 1–20 ratings scale, a league with no minor-league stats (the Red Rock case), a first refresh with a single ratings snapshot (the pooled pitcher spine now grades its pitchers; fixture test `tests/test_pooled_pitcher_spine.py`), and a league without HRA / PBABIP; the pitcher spine, development rates and joint rows fall back to the pooled values and nothing raises. Add calibrate + fv_calc wall time on the largest available league (OHBL scale) to the release gate.
  - **Free-agent market board and FA targets cart:** `recommended_contract` reprices every free-agent pitcher (spine, role, stat-WAR caps). Report the AAV moves. The cart stores AAV in localStorage at add time: refresh stored targets on load or mark them as priced under the previous model.
  - **Arbitration board and extension candidates:** tender recommendations and extension values move with reliever WAR and the pitcher arbitration fit; report the changed recommendations per league.
  - **Development speed** (`dev_speed`): buckets pitchers with the legacy stamina rule; switch it to `pitcher_role` so its starter / reliever baselines match the evaluation, and report the moves.
  - **Team projection** (spring standings, `evaluation/team_projection.py`): its per-league calibration anchors on stored WAR; re-derive after recalibration and include it in the head-to-head scorecard.
  - **CLI tools used by the agents** (`trade_targets.py`, `trade_assets.py`, `free_agents.py`, `prospect_query.py`, `farm_analysis.py`, `draft_board.py`): replace risk-label columns with Bust % / Star % / If it works, and update the draft-value formula in `.kiro/steering/draft-agent.md` (risk, accuracy and RP terms) to what the code now does.
  - **Value-grade research:** re-run on the new pitcher WAR before any value-grade display ships.
- [ ] Cross-path consistency test (§7.3): stored row, player page, trade calculator, draft board and farm report agree on FV, Bust % and surplus for a sample per league.
- [ ] Update `.kiro/steering/draft-agent.md`, `.kiro/steering/trade-analyst.md` and user docs in the same release.
- [ ] Docs: `evaluation_system_overview.md`, `valuation_model.md`, `system_overview.md`, `tools_reference.md`, changelog; validation report sections renamed (flow = context).
- [ ] Carry `main`'s `f38bd0c` onto the branch's writers: `player_evaluation` (and every table the batch writes) is inserted with named columns, so a DB written by a newer or older version stays writable. The live DBs already hold 25 columns from pre-rebase branch code (written 2026-12-03, when local `main` pointed at `feba5fe`), and `main`'s positional 22-value insert failed on them.
- [ ] **Head-to-head scorecard, old engine vs new (release gate; also run as the Phase 4 checkpoint).** Run the pre-program engine (the commit before `evaluation-model-finalization` Phase 1) and the final branch on the same as-of frozen data (ratings and stats through the end of 2033 for vMLB and eMLB, 1954 for PPL; `data/baselines/asof` or a rebuilt as-of copy) and score both against the following season. Scripts in `scripts/research/`; report only, nothing tuned toward it; the floor-only baseline beside every prospect row.
  - Established players (hitters, SP, RP separately): next-season WAR R², mean bias (actual − projected) and bias by stat-confidence band.
  - Prospects: rank correlation of FV and of surplus with the following season's rating change (current → potential progress) and with MLB arrival, old vs new vs floor-only.
  - Calibration (new engine only; the old one has no ranges): share of realized next-season outcomes inside the predicted P10–P90 and below P50, per tool for pitchers and per rating group for hitters.
  - Consistency: hitter : pitcher surplus ratio at equal FV, and the pitcher share of prospect surplus next to the pitcher share of MLB WAR, old vs new.
  - Pass rule, stated before running: the new engine is no worse than the old on established-player R² in any league and role (within .02), better or equal on prospect rank correlation in vMLB and PPL, and calibrated within ±10 points. A fail blocks the release and is reported to Thomas with the cause; eMLB is reported as reference.
  - Publish the summary in the release notes and `evaluation_model_findings.md` (replacing the Session 79 baseline tables).
- [ ] Release with the held outcome-distribution commits (D5); notes state that each league's rates update once per completed season, starting from a common set, and that pitcher prospects show "Run a refresh to compute odds" until their league's next refresh stores their distribution (pitcher evaluation step 8).

## Later
- [ ] Pitchers onto the full distribution (`pitcher-outcome-distribution`, now unblocked on rates).
- [ ] V4 realized debut-class value once ≥ 3 seasons of history exist.
- [ ] Measure defensive development once fielding history covers a full cycle (storage starts in Phase 1, R-I3).
- [ ] Optional: store OSA ratings and measure development on them (R-I1).
