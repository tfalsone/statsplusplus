# Shared Outcome Distribution — Tasks (final plan, Session 112)

Decisions: `design.md` §0. Research trail: §1–§10. Harness: `data/emlb/tmp/outcome_proto/`
(gitignored; `proto.py`, `compfv.py`, `compare.py`, `mock_tiers.py`, `spot.py`).

Pre-req: clean tree on `main`; a separate session (core-model change rule).

**Baseline (done, Session 112):** `data/baselines/baseline-s112/` — production pipeline
at `feba5fe` on frozen copies of eMLB / vMLB / PPL (reproducible byte-for-byte). After
each phase: `python3 scripts/eval_baseline.py snapshot --tag <phase> --data-from baseline-s112`
then `python3 scripts/eval_baseline.py compare baseline-s112 <phase>`.

## Phase 0 — End-to-end prototype gate (read-only, go/no-go)
- [x] One harness variant combining: role-anchored composite-scale FV, provisional bust prior (half strength), FV = mean, If it works = non-bust median, Bust %, expectation surplus. Real `fv_calc` on sqlite-backup copies of eMLB/vMLB/PPL. (`compfv.py final`)
- [x] Report vs production: hitter tier counts, FV change by age/level/old-FV, surplus by level, top-100 churn, named players (ANA farm, league top 15, Lohr, Medina, Zinn, Pfaff). (`phase0.py`; results design §11)
- [x] Flow report (slot-based) for the record — not a fit target.
- [x] Thomas spot-checks and signs off — **signed off Session 112** on: documented FV→WAR ladder (§0 item 1; percentile anchors dropped), half-strength provisional bust prior, FV = mean, If it works = non-bust median, Bust = peak below FV 40, Star = FV 60+, thresholds on the ladder (§0 item 7), FanGraphs table as external sanity check (§12). Watch item carried into Phase 4: Rookie/Draft surplus ×1.3 (§11 item 2).

## Phase 1 — Independent bug fixes (own commit, own diff) — released alone as v1.25.1
- [x] `surplus.peak_war_from_fv`: extend with `FV_SUB40_WAR_LADDER` (exact inverse of `fv_from_peak_war`).
- [x] `player_value`: established players with fv_continuous = 0 use composite WAR only (no ladder-floor blend).
- [x] git-stash baseline → real pipeline → diff (pitchers + sub-40 rows move; FV ≥ 45 unchanged).

## Phase 2 — Pure modules + tests
- [x] `evaluation/outcome_dist.py`: `OutcomeDist` (dataclass in `statsplusplus.models`) with mean / quantile / p_at_least / non-bust median / bust %; `outcome_distribution(floor_score, ceiling_score, age, level, bucket, sc, params, mapping)`.
- [x] FV grading: one documented ladder (`FV_TO_PEAK_WAR_DEFAULT` + `FV_SUB40_WAR_LADDER`, exact inverse both ways) for hitters; no per-league anchors. (Done in Phase 1; Phase 2 adds a ladder round-trip test.)
- [x] Pure-math tests: monotone p_at_least, support in [floor, ceiling], finished player = point mass, FV ≤ role(ceiling), no near-p=1 glitch (closed-form/regularized beta, no scipy).

## Phase 3 — Calibration outputs
- [x] Provisional prior params (`OUTCOME_PRIOR`) in `evaluation/constants.py`, per-league override in `model_weights.json`. (Retiring `FV_TO_PEAK_WAR_BY_POS` for hitters moved to Phase 4 — it changes FV, and Phases 2–3 must be zero-diff.)
- [x] Validation report written each refresh (flow + tiers vs FanGraphs + transitions), no auto-fit: `data/outcome_validation.py` -> `config/outcome_validation.json`, run after fv_calc in `refresh.main`.

## Phase 4 — rebuilt as small, separately validated steps (Session 115)
The first full Phase 4 attempt (FV + expected surplus + upside tail + retuned bust prior in
one change) is preserved on branch `wip/phase4-full` (`7c681e3`, not for main). The
accuracy backtest cannot judge development (current tools alone win every cohort at a
0.7-2.6 y horizon), so it is a guardrail only, always reported beside floor-only, and no
parameter is tuned toward it.

### Phase 4a — FV only (hitter prospects) — done Session 115
- [x] FV = documented-ladder grade (`FV_TO_PEAK_WAR_DEFAULT` + sub-40) of the distribution MEAN WAR; retire `FV_CEILING_STRENGTH` and the hitter use of `FV_TO_PEAK_WAR_BY_POS`; `calibrate` stops writing hitter FV tables (keeps SP/RP).
- [x] No upside tail; bust prior = the Phase 2-3 `OUTCOME_PRIOR`, monotone by level (tested).
- [x] Accuracy L / weak-platoon −5 penalties applied after the mean grade. Invariant: `fv_continuous = max(20, fv_from_peak_war(mean_war) − penalties)` (unit-tested; checked on every hitter row of a real run).
- [x] `fv_if_works` / `bust_pct` / `star_pct` columns (+ `prospect_fv` view, migration); `risk` still written.
- [x] Surplus method unchanged (moves only through FV: hitter-prospect surplus ×0.56 / ×0.71 / ×0.62, the bust double count fixed in 4b). Pitchers and no-FV established players: 0 rows changed.
- [x] Gate `compare phase23 phase4a`: FV 60+ 15 / 12 / 12 (Phase 0 sign-off ~17 / 17 / 28; the gap is mostly the restored penalties), FV>ceiling 7/43/18 → 2/25/16, ANA spot check, top movers, backtest guardrail. Approved by Thomas.

### Phase 4b — expected-value surplus (hitter prospects) — done Session 115
- [x] Hitter-prospect surplus = expectation over the no-tail distribution points, prospect dev / certainty / option multipliers neutralized; pitchers keep the legacy stack (`data/prospect_valuation.py`, `player_value.compute_prospect_expected_value`).
- [x] On-the-fly callers (player-page surplus breakdown, `scripts/trade_calculator.py`) use the same function; stored vs recomputed surplus identical for every hitter in all three leagues. `web/queries.py`'s only on-the-fly call is the draft pool's ceiling-scenario figure (Phase 5).
- [x] FV penalties reach surplus as a WAR shift on every point (zero penalty identical).
- [x] Gap-closure caps for ages 23+ measured from the backtest (vMLB clean span to 2034-11-04, eMLB secondary, PPL excluded), shrunk toward the default table, in `OUTCOME_PRIOR["closure_cap_by_age"]`.
- [x] Gate `compare phase4b phase4b2` / `compare phase23 phase4b2`, approved by Thomas. Near-peak backtest improvement recorded as a sanity check only (in-sample).

### Phase 4c — cleanup
- [ ] Remove the dead legacy `surplus.prospect_surplus` path; make `scripts/prospect_value.py` a thin CLI (if still dead after 4b).

### Deferred (do not build yet)
- [ ] Upside tail (design §13; prototype on `wip/phase4-full`) and any bust-prior tuning — until 3-4 full seasons of `ratings_history` exist.
- [ ] Make the accuracy backtest (as-of copy + old/new snapshots + `acc_report`) a permanent `scripts/` tool.
- [ ] Model scouting accuracy L as wider outcome uncertainty (lower kappa / wider spread) instead of a −5 FV mean shift (4b converts the penalty to a WAR shift on every point so FV and surplus agree).
- [ ] Re-measure `OUTCOME_PRIOR.closure_cap_by_age` (ages 23+) when ratings history grows; note the vMLB backtest window 2033-09 → 2035-04 crosses the 2034-12 league re-grade.

## Phase 5 — Consumers
- [x] Prospect lists (team farm, league top-100, offseason boards, `prospect_query`): group/sort by FV tier then continuous FV; columns FV · If it works · Bust %; drop risk label for hitters.
- [x] Player page: FV, If it works, Bust %; Career Outcome panel reads the distribution (`outcomes.py` → adapter, same return shape; drop `ceiling_fv` and OOTP ovr/pot inputs).
- [x] `draft_board.draft_value`: drop the hand risk penalty for hitters (risk now inside FV); keep other terms. Percentile lever = follow-up.
- [x] Outcome thresholds on the FV ladder (design §0 item 7): Contributor ≥ FV 40 WAR, Regular ≥ FV 50, Star ≥ FV 60, Bust < FV 40 — derived from `FV_TO_PEAK_WAR_DEFAULT`, used by the `outcomes.py` adapter so every consumer gets them. Rename AS% → Star% in the draft board.
- [x] Re-tune draft-board profile pills (`profilePill` in `league.html`: Safe Star / Boom/Bust / Upside / Lottery …) against the new C/R/Star/Bust numbers; spot-check pill counts per league before and after.
- [x] Trade calculator / trade assets: surplus already flows through; show FV · If it works · Bust % on prospect rows.
- [x] Gate `snapshot --tag phase5 --data-from baseline-s112`: stored evaluation columns identical to `phase4b2`; adapter Bust / Star = stored `bust_pct` / `star_pct` for every hitter prospect. Awaiting approval to commit.

## Phase 6 — Docs / release
- [ ] Rewrite the FV sections of `README.md`, `valuation_model.md`, `evaluation_system_overview.md`, `farm_analysis_guide.md` (FV table → role anchors), `tools_reference.md`, `system_overview.md`; changelog + task_list; `check_docs.py`.
- [ ] Minor version bump; migration note: hitter FV/surplus update on each league's next refresh; pitchers unchanged in v1.

## Later
- [ ] Pitchers onto the same model once a pitcher run-spine exists.
- [ ] Calibrate development rates from ratings_history once ≥ 3–4 full seasons are stored (§9.8).
- [ ] Draft board: rank by distribution percentile (safe / neutral / upside).
