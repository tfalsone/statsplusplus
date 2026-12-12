# Evaluation Model Finalization — Program Status and Handoff

Living handoff for the planning session and every dev session. Read this first, then `design.md`
(model, decisions D1–D9), `architecture.md` (software design, A1–A5, rules 1–7) and `tasks.md`.
Last updated: Session 122 (star chain diagnostic done, §3u; item 5 built `00023a7` / `main` `39e03c9`; items 1 / 1 + 2 re-run on fixed data and held; star check failed by 25–50× in vMLB / eMLB, §3t). **Now running (Phase 4 session): the report-only star-chain diagnostic** (`scripts/research/star_chain_diagnostic.py`): A, can the anchor chain reach today's true stars from their own current ratings, and is the realized-on-chain slope above 1 (would also explain PPL regulars 4.06 realized vs 3.19 priced per 600 PA); B, the ratings path of today's stars as prospects (potentials then vs now, share later raised). **Rule set before running:** chain mean below realized by > 0.5 WAR for stars, or slope > 1.15 in 2+ leagues → next is the top-end mapping fix, then re-run item 7 and the PPL gate; otherwise → item 8 (measured potential raises). Held until then: items 1 / 1 + 2, the SS (and C) positional change, expected PA by tier. Order and reasons at the top of tasks.md Phase 4; planning decisions from this round in §4.

## 1. Where the work lives

| What | Where |
|---|---|
| Branch | `model/outcome-distribution` (local only, never pushed), rebased on `main` after v1.25.1 |
| Worktree used by every dev session | `/home/thomas/projects/statsplusplus-wt-finalize` |
| Main checkout | `/home/thomas/projects/statsplusplus` on `main`. Thomas runs the web app from it with auto-reload: **never switch branches there** (a branch switch reloads the app, which migrates live league DBs). Edits to `.py` on `main` also reload it |
| Frozen data for all gates | `data/baselines/` (gitignored). Primary frozen copies: `baseline-s112/frozen/{emlb,vmlb,ppl}`. Phase snapshots: `p2-after`, `p3-after`, `r8-after`, … Only `data/baselines` is symlinked into the worktree; never open `data/<league>/` live DBs for writing |
| Gate tools (research tier) | `scripts/research/eval_baseline.py` (snapshot / compare), `scripts/research/page_golden.py` (page / API harness on frozen copies), `scripts/research/phase_compare.py` |
| Planning-session scratch research (gitignored) | `data/emlb/tmp/acc/`: `clean_leagues.py`, `closure_young.py`, `closure_by_tool.py`, `pertool_proto.py`, `crossing_check.py`, `perf_dev.py`, `perf_dev2.py`, `fv_options.py`; results in `data/baselines/*.json` |
| Dev session transcripts | Phase 1: `dashboard_chat-31-1796310180`; Phase R: `dashboard_chat-32-1796322952`; Phase 2–3: `dashboard_chat-34-1796351185`; Pitcher: `dashboard_chat-35-1796358949`; Phase 4: `dashboard_chat-40-1796539096` |
| Live-data preview copies (gitignored, read-only copies of live leagues, tokens stripped) | `/home/thomas/projects/spp-preview/{before,after,now}` (`main` code / branch at `0732086` / branch at `8ab1fe1`, vMLB only for `now`); runner `run_preview.py <root> <port>` (5059 / 5058); before/after reports `data/<lg>/tmp/eval_before_after.md` in the main checkout; development-driver screen `data/vmlb/tmp/dev_drivers.py` |

## 2. Phase status

| Phase | Status | Key outcome |
|---|---|---|
| 0 Decisions | Done | D1–D7, then D8 (PAC → measured performance modifier), D9 (FV = expected peak WAR on the role ladder) |
| 1 Measurement | Done | `data/development_rates.py`; quiet-period cycles; engine-switch and >180-day-gap cycles excluded; released players kept as stalled; bootstrap ranges |
| R Unification refactor | Done | One `EvaluationContext`, one `PlayerInputs` loader, `evaluation.service.evaluate`, `player_value_path` (+ `war_rate`), `evaluation_store`, store-every-displayed-player, research tier, allow-list 0, cross-path consistency test (CI fixture + frozen copies) |
| 2 Prior + blend | Done | `DEVELOPMENT_PRIOR` (vMLB + PPL, per season), leave-one-out for source leagues, `w = S/(S+2)`, eMLB prior-only (no usable cycle) |
| 3 Mean fix | Done | Closure from league rates (hitters + pitcher legacy FV); one development source; carrying-tool bonus tested and removed; hitter FV fell (eMLB FV 60+ 13 → 1); eMLB hitter / pitcher prospect surplus ratio 1.67 → 0.60 |
| Pitcher evaluation | **Done** (Session 121, steps 1–9 and reviews; §3) | Pitchers on the same evaluation and surplus model as hitters: run spine, per-tool joint development paths, FV on the one absolute ladder, surplus as the expectation over the distribution, established pitchers on the spine, contract-fit arbitration. Hitters byte-identical over the whole program |
| 4 Shape fix | **Next** | Distribution from yearly growth × revision for hitters AND pitchers; league-season term; performance modifier (D8); outcome-presentation storage. **Release blocker:** hitters move onto the pitcher session's `development_paths.py` here, so the release ships one distribution engine (the Beta hitter model and the path model must not both ship) |
| 5 Displays, audit, docs, release | Not started | One minor release with everything on the branch. **Release gate:** head-to-head scorecard, old engine vs new on as-of frozen data scored against the next season (tasks.md Phase 5) |
| outcome-presentation spec | Drafted (`.kiro/specs/outcome-presentation/`) | Build after Phase 4; its storage step is inside Phase 4 |

## 3. Pitcher evaluation (done, Session 121)

Spec and full record: `.kiro/specs/pitcher-evaluation/design.md` (decisions §3, evidence limits §2.6, step results in
§4–§9) and `tasks.md`. Final report: `scripts/research/pitcher_step9_report.py all` (V-P, V-5).

**Commits** (branch `model/outcome-distribution`): spec `45cd825`, `82496fb`, `dcc6001`; step 1 `331b6b6`, `b00f82e`,
`a008a39`; step 2 `1522aed`; step 3 `c66db28`, `7809598`, `90f2c56` (research `6413f03`, `343281d`, `42d5f84`, `44c25e6`);
step 4 `6db1fee`, review `be29b2d`, `7728ba4`; step 5 `7a2242e`, review `b5cabfd`; step 6 `b3b261d`, review `2840693`;
step 7 `a606ee5`, review `d04faf7`, `df28add`, `a0faf42`, `754bfa2`; step 8 `455f5f4`, review `276e7d8`, `a250ee6`,
`b82fe58`; step 9 `b681ac5`; this record.

**Decisions P1–P7** (Phase A, approved; design §3):
1. P1 Spine inputs: stuff, movement (HRA where the league has it), control, PBABIP (fixed, no development); a league
   without HRA / PBABIP drops those terms.
2. P2 Role: bucket from usage (GS ≥ 50 % of G), else the game label, else the listed position; never stamina. One rate
   spine for SP and RP; the role sets innings and the starter offset δ_SP.
3. P3 Development: per-tool rates drawn jointly per player-year (empirical rows on 512 balanced paths,
   `evaluation/development_paths.py`, generic in the rating vector so hitters can move onto it in Phase 4).
4. P4 Performance modifier (D8 for pitchers): built and measured each season, **held** (failed V-D1 held out by league).
5. P5 Innings: league role mean + stamina slope; no quality-dependent innings (the step 7 review test failed, the vMLB
   starter gap widened).
6. P6 Evidence limits carried in design §2.6 (items 1–17).
7. P7 One absolute FV ladder for hitters and pitchers (D9); per-league SP / RP FV tables, the RP cap 55 and the RP
   potential discount retired.

**Review decisions** (short index; design sections in brackets):
- Step 1: V-S2 tolerance 0.10 runs / 9; the bottom saturation anchor shrunk toward the pooled value (§4).
- Step 4: shrunk bottom anchor only; listed-position role fallback; draft-board relief discount removed (§8).
- Step 5: prospect surplus = expectation over the distribution; RP surplus discount dropped for all pitchers (§7.1).
- Step 6: performance modifier held, PAC and stat risk removed for pitchers (§5.3).
- Step 7: established pitchers on the spine; reliever stat-WAR cap 0.15 → 0.35, starters 0.30 (R5 hold-out);
  arbitration from each league's contracts, one curve for both roles, the vMLB reliever term recorded not modelled;
  depth chart staff innings from the last two complete seasons, role re-price by evaluation bucket; PPL bullpen at
  2.36× actual accepted (§7.3, §2.6 items 15–16).
- Step 8: pitcher prospects' distribution stored (`player_outcome_points`), legacy outcome engine and pitcher FV / clamp
  tables retired; spring pitcher re-price onto the spine, both roles scaled to the slot's innings (§8).
- Step 8 review: spring staff innings from the depth chart's source; MiLB discounts never written, so PAC / stat risk
  are inert on main too and are not written now (§2.6 item 17); MiLB panel rebuilt on the performance-vs-ratings line;
  "Run a refresh to compute odds" where a pitcher has no stored distribution; spring caches keyed by league and
  evaluation date; arbitration smearing (Duan) per league, kept (§7.3).
- Step 9 review: arbitration re-cut by usage role, no pricing change (vMLB starters off in opposite directions at the
  record and the projected WAR; §7.3); V-5 recorded as a measurement, not tuned (§9).

**Carried to Phase 4** (finalization tasks.md): hitters onto `development_paths.py` (release-blocking, one distribution
engine); hitter arbitration fit (release-blocking); V-5 / hitter : pitcher ratio / expected playing time over all
rostered seasons (release-blocking, after the hitter fit); remove the inert PAC / stat-risk path (an `eval_baseline`
no-op check) and D8 as "add a performance modifier or not", gated by the held-out pinball test; shared sub-40 ladder fix
and removal of the pitcher FV-20 clamp; selection growth check for hitters; level term for draftees; the league-season term.

## 3a. Checkpoint scorecard (Session 122, `scripts/research/scorecard_{build,score}.py`, report `data/baselines/scorecard/report.md`)

Old = `main` f38bd0c, new = this branch, each built in its own code root and data copies from `data/baselines/asof/frozen`, scored on
`data/baselines/baseline-s112/frozen` (vMLB 2034, PPL 1953, eMLB 2034 partial and rescaled). The as-of copies run the new engine on the
leave-one-out development prior (vMLB: PPL seasons only; PPL: vMLB only; eMLB: full prior). PPL has one as-of snapshot: its 1953-04-10 -> 1954-03-08
window is excluded (280-day gap), so PPL prospects are scored on MLB arrival only. Decisions (Thomas, Session 122):

> **Caveat (§3ll / §3mm):** the as-of prospect evaluations used fielding ratings and listed positions from 1.5-2.6 seasons later (the as-of copies were rebuilt from `ratings_history`, which held no fielding then). Every prospect-section result of the scorecard and of the guardrail runs built on as-of copies (section 2, C, A; hitters) carries this bias. A clean rebuild needs a real earlier fielding snapshot, available from 2035-07-20 (vMLB) / 1956-05-21 (PPL) on.


- **Relievers (question B): no fix.** The new engine is close on established relievers (next-season actual / old projection / new projection:
  vMLB 0.67 / 1.25 / 0.55, eMLB 0.43 / 1.22 / 0.36, PPL 0.54 / 1.80 / 0.54); the old engine was about 2x high. Top-end development (question A): the
  high-ceiling young cohort realized 0.62-0.94 of expected development, so development speed is not a top-end candidate; the top-end value check
  (tasks.md Phase 4) tests only the value side (FV as the mean vs busts at replacement, linear $/WAR vs a star premium, the top saturation bend, the
  time discount, arbitration).
- **PPL as-of:** accepted with its limits; no PPL-1954 build.
- **Single-snapshot leagues** got no pitcher FV (release blocker): fixed in `b188f98` (pooled pitcher spine, `pitcher_run_space.pooled`).
  PPL rows with the fallback: established SP R^2 .429 (old .490, was .299 without a spine), bias +0.51 (was +1.10); SP still misses the .02 rule. The
  pooled spine takes the pooled innings prior (SP 165); PPL's own SP mean is 215 (last complete season), and scaling by that ratio alone gives R^2 .506,
  bias -0.31 (diagnostic, not applied). Open decision: take each role's mean innings from the league's stats in the fallback (needs no ratings).
- **Pitcher prospect ranking: the Session 122 rule is not met** (report section D; label = the leagues' role_map: 11 starter, 12 reliever, 13 closer).
  The new engine's bucket equals the game label (label starters are SP 99.6 % in vMLB, 99.9 % in eMLB; label relievers and closers are RP 100 % / 99.9 %),
  so the by-label and by-new-bucket cuts are the same. Within role, new minus old FV: vMLB is within .02 except SP 22-25 (gap closed -.037, n 229;
  arrival -.021); eMLB is worse for SP (gap closed -.027 all ages, -.047 at 22-25) and RP (-.043 all, -.054 at <= 21, -.031 at 22-25); eMLB arrival is
  within .02 everywhere. The old engine's bucket puts 33 % (vMLB) / 21 % (eMLB) of label relievers in SP, so the "old bucket" cuts compare different people.
  (An earlier version of this section counted role 12 as a starter and reported a role-assignment artifact; that was a bug in the split.)
  Cause evidence (nothing tuned; corrected after the role fix): (1) role assignment is not a cause (bucket = label); (2) the ladder is not it: FV
  and the peak-WAR expectation it comes from rank the same (vMLB SP gap closed .186 vs .188; eMLB .081 vs .081); (3) vMLB: the new FV is at or above
  the old within each role (SP gap closed .186 vs .169, RP .183 vs .174; arrival .245 vs .255 and .302 vs .285) and the floor-only composite is a
  little above both (.195, .206), so vMLB shows no loss from the development layer except SP 22-25; (4) eMLB: new is below old on gap closed (SP
  .081 vs .108, RP .093 vs .135), and the floor is not above them there (SP .030, RP .101), because in eMLB the share of gap closed rises with gap
  size (rank correlation of gap with gap closed +.15 SP, +.06 RP) while in vMLB it falls (-.08, -.06); the old FV leaned more on the ceiling
  (ceiling .118 / .107 vs new .081 / .093). eMLB has CCP boosts and re-rates (reference only for development), so the miss is eMLB-specific
  development behaviour, not a model-wide pitcher failure. Calibration is §3b.

## 3b. Scorecard calibration check (Session 122, `scripts/research/scorecard_insample.py`, report `data/baselines/scorecard/insample.md`)

The first calibration table scored "share below the predicted P50" as the midpoint of the coverage range. Realized shares tie at "no
change", so a quantile inside that mass has a RANGE of coverages (vMLB stuff growth P50: 4 %-68 %), and the midpoint (36 %) read as under-prediction.
The in-sample check shows it: the per-age quantiles measured from the very observations scored ("pure") have a range that contains the level at every
quantile (largest miss 0.0 %). Scored as ranges (level inside the range, miss within 10 points):

| league | hitters | pitcher stuff | pitcher movement | pitcher control |
|---|---|---|---|---|
| vMLB, leave-one-out prior (PPL only) | 5.5 % ok | 3.5 % ok | 4.2 % ok | 0.8 % ok |
| vMLB, own rates blended in (weight 1/3, one learned season) | - | 3.4 % ok | 2.3 % ok | 0.4 % ok |
| eMLB (full prior) | 6.9 % ok | 6.3 % ok | 18.0 % **miss** | 19.6 % **miss** |

The eMLB misses are the upper tail of the potential revision (realized P90 coverage 60-72 % against 90 %): potentials rise more than the vMLB + PPL
prior predicts, which fits eMLB's re-rates and CCP boosts (reference league). Of the differences between the scorecard's outcome and the rates' measurement, noise correction on or off and released players kept or dropped
move a coverage by 0.5 points or less; adding the second 2034 cycle or starting the window at the as-of date (09-16 instead of 10-04) moves a pitcher
revision coverage by up to 7 points, and every league / tool stays inside the 10-point rule except eMLB's. The "pitcher growth under-predicted" reading in the first scorecard report was the midpoint artifact, not a miscalibration.

## 3c. Top-end value check (Session 122, `scripts/research/top_end_check.py`, report `data/baselines/golden-topend/top_end_report.md`)

Value side only, report only, on evaluated copies of the frozen leagues (`pitcher_step4_prepare.py prepare --tag golden-topend`, HEAD code). Cohort =
Star % >= 20 or ceiling >= 65. The named case reproduces (eMLB Griffin 18, 41 / 71: FV 52.5, If it works 56.6, Star 22 %, Bust 24 %, $46.6M; French 23, 52 / 52:
FV 50.0, $38.0M; surplus ratio 1.23 at +2.5 FV).

| part swapped out | cost to the top end (cohort, hitters unless noted) |
|---|---|
| FV as the mean vs busts floored at 0 WAR | FV +0.4 vMLB, +0.5 eMLB, +0.8 PPL; Griffin +0.4 (If it works +4.1); pitchers +0.0 to +1.9, largest for Bust >= 50 % (+1.5 to +1.9) |
| Top saturation bend | cohort FV +2.7 vMLB (5 of 15 move >= 2.5), +0.7 eMLB (0 of 15), +1.9 PPL (11 of 52). `sat_top` sits below the real p98 of all stored full-time seasons in every league (6.01 vs 6.83, 8.58 vs 8.98, 7.22 vs 8.74) |
| Prospect time discount (5 % a year) | cohort : FV 50 surplus 1.13 -> 1.19 vMLB, 1.17 -> 1.21 eMLB, 1.02 -> 1.09 PPL (hitters) |
| Arbitration absorbing star surplus | none: salary as a share of market value is equal for the cohort and FV 50 (0.29 / 0.29, 0.53 / 0.52, 0.27 / 0.27) |
| Linear $/WAR vs a star premium | no premium in the leagues' own contracts (6+ service years): eMLB $ per WAR falls to 0.61x (3-5 WAR) and 0.67x (5+) of the 1.5-3 band; vMLB 3-5 WAR 1.09x (n 9, 5+ n 3); PPL has no dollar scale |
| Draft boundary (potential cut 1.8 points) | FV -0.9 to -1.1 for amateurs and for same-age org prospects alike (ceiling >= 60), Bust % +1 to +3 points |

Surplus ratio to FV 50 on the model ladder: FV 40 0.13-0.28, FV 45 0.45-0.62, FV 55 1.45-2.04 (FanGraphs 0.12, 0.32, 1.22); FV 60+ holds 0-2 prospects per
league, so the top tiers cannot be read from surplus at all. Reading: nothing in the price side (premium, discount, arbitration) compresses the top end;
the FV definition moves it by under 1 point for hitters; the saturation anchor is the one part that moves the cohort by 2 or more FV in two leagues.
Decision pending (Thomas): leave it to the trade layer, change the top bend (what population `sat_top` is taken from), or change the FV definition.

## 3d. Step 2a: saturation anchors on their documented population (Session 122; commit `681c959`; reports `data/baselines/golden-sat/saturation_gate.md`, `golden-sat-top/saturation_gate.md`, `golden-topend/saturation_population.md`)

**Why the anchors sat below the real p98.** Hitters were fitted on the latest complete season only (game year - 1), PA >= 300, one row per stint, players with
ratings; the "real" p98 above used every stored season at PA >= 500 with stints summed. Pitchers were already fitted on the documented filters (SP
GS >= 50 % of G and IP >= 100, RP IP >= 40, blended WAR); only the seasons differed (those matched to a ratings snapshot: two in vMLB and PPL, one in eMLB; the
ratings requirement itself changed nothing). Fitted now on full-time seasons over the calibration years (hitters PA >= 500, stints summed, `SAT_FULL_TIME_PA`;
pitchers from stats alone; the runs-to-WAR anchor keeps its own population):

| league | hitters bot / mid / top before | after | SP bot / mid / top before | after | RP before | after |
|---|---|---|---|---|---|---|
| vMLB | -1.00 / 2.01 / 6.01 | -1.17 / 2.43 / 6.21 | -0.34 / 2.39 / 5.96 | -0.33 / 2.45 / 5.91 | -1.49 / 0.60 / 2.89 | -1.52 / 0.57 / 3.00 |
| eMLB | -1.44 / 1.90 / 8.58 | -0.75 / 2.75 / 9.80 | -0.31 / 2.44 / 7.49 | -0.22 / 2.53 / 7.20 | -1.31 / 0.36 / 2.72 | -1.37 / 0.37 / 2.62 |
| PPL | -1.06 / 2.35 / 7.22 | **+0.36** / 3.44 / 7.52 | -0.69 / 3.08 / 10.25 | -0.58 / 3.02 / 11.81 | -1.38 / 0.44 / 2.65 | -1.32 / 0.32 / 2.95 |

**Gate.** Scorecard (as-of rebuild, established next-season WAR): every role and league within .002 of R^2 before and the bias unchanged (hitters, SP, RP;
e.g. vMLB hitters .300 / .300, PPL SP .469 / .469). Prospect rank correlations move by .00-.02 (eMLB pitchers gap closed -.043 -> -.062, vMLB pitchers
+.009). Tests: 1,489 pass in both orders, mypy and `check_docs --strict` clean. page_golden on the two evaluated copies with the same code: 330 of ~950 responses
differ (api 246, player 69, team 6, league 3, offseason 6), all data-driven.

**What moved (the finding).** The change is two different changes:

| | top only (`sat_top`; bot and mid restored) | as built (all three on the documented population) |
|---|---|---|
| rows with any change in FV, peak WAR or surplus (vMLB / eMLB / PPL) | 757 / 1,018 / 1,281 of 14,099 / 11,051 / 8,379 | 12,367 / 9,536 / 7,228 |
| largest peak-WAR move | under 0.1 WAR | over 0.5 WAR for 4 / 1,648 / 3,473 rows |
| rows with FV moved by 2.5 or more | 0 / 0 / 0 | 91 / 4,818 / 5,644 |
| high-ceiling cohort, hitters, FV | vMLB 49.8 -> 49.9, eMLB 48.7 -> 48.9, PPL 44.7 -> 44.9 | 49.8 -> 50.2, 48.7 -> 50.6, 44.7 -> 48.9 |
| Griffin / Curry / Nance / Sampayo FV | 52.5 -> 52.9 / 56.7 -> 56.9 / 55.3 -> 55.5 / 52.7 -> 52.7 | 52.5 -> 54.5 / 56.7 -> 57.0 / 55.3 -> 55.7 / 52.7 -> 52.8 |
| FV 50+ hitter prospects (vMLB / eMLB / PPL) | 83 -> 83 / 15 -> 16 / 94 -> 94 | 83 -> 85 / 15 -> 37 / 94 -> **341** |
| hitter : pitcher surplus ratio at FV 40 / 45 / 50 / 55 | unchanged (vMLB .92 / 1.03 / 1.01 / 1.05) | PPL FV 40 1.20 -> 0.14, eMLB FV 40 .58 -> .39 |

The top-tail correction is small: documented `sat_top` moves the cohort by 0.1-0.4 FV. The large moves come from `sat_bot` and `sat_mid` on a PA >= 500
population, which keeps only survivors (PPL's hitter p02 rises from -1.06 to +0.36 WAR, its median by 1.1). A bottom anchor above the FV-25 rung of the sub-40
ladder (-1.2) makes the ladder run backwards, and the pitchers' FV ladder reads the hitters' floor, so PPL pitchers fall by 7 FV (FV 38 -> 20 for players at +0.3 WAR).
It is the ladder defect that 2b fixes, exposed by a bottom anchor that is no longer a real floor.

**Decision (Thomas) and the amended step.** Top only. `sat_top` is fitted on the documented full-time population (hitters PA >= 500 with stints summed over the 3 calibration
years; pitchers SP IP >= 100 / RP IP >= 40 by usage, stats only); `sat_bot` and `sat_mid` stay on their previous population (hitters: the latest qualified season, PA >= 300;
pitchers: the fitted seasons). **PA >= 500 is a survivor population and unfit for the bottom anchor** (it lifts PPL's hitter p02 from -1.06 to +0.36 WAR and the median by 1.1, which
breaks the sub-40 ladder). The top-end investigation is closed: development speed (scorecard A), contracts (no star premium), arbitration (salary share equal), the time discount
(about 5 % of the ratio) and the anchor (0.1-0.4 FV) were all checked, and the remaining Griffin / French gap is supported by the model; the planned display fix (If it works and
Star % beside FV, a "50+" marker) handles it. The "as built" column above is the superseded all-three version (`681c959`); the top-only column is what ships.

## 3e. Step 2b report: FV with busts floored at replacement (Session 122; report only; `scripts/research/fv_floor_report.py`, `golden-topend/fv_floor_report.md`)

On the stored outcome points of every prospect (HEAD before 2a), FV = ladder grade of the mean of max(point, 0) WAR. Tier counts before -> after, prospects:

| league | type | FV <= 30 | 35 | 40 | 45 | 50+ | 60+ |
|---|---|---|---|---|---|---|---|
| vMLB | hitters | 3,992 -> 214 | 839 -> 4,483 | 562 -> 663 | 236 -> 265 | 83 -> 87 | 1 -> 1 |
| vMLB | pitchers | 3,612 -> 62 | 1,345 -> 4,873 | 206 -> 228 | 66 -> 66 | 11 -> 11 | 0 -> 0 |
| eMLB | hitters | 3,183 -> 525 | 723 -> 3,164 | 353 -> 532 | 131 -> 162 | 15 -> 22 | 1 -> 1 |
| eMLB | pitchers | 1,604 -> 446 | 1,745 -> 2,867 | 510 -> 546 | 126 -> 126 | 25 -> 25 | 0 -> 0 |
| PPL | hitters | 2,116 -> 425 | 875 -> 2,301 | 594 -> 758 | 332 -> 405 | 94 -> 122 | 0 -> 0 |
| PPL | pitchers | 1,143 -> 209 | 793 -> 1,625 | 336 -> 429 | 194 -> 198 | 87 -> 92 | 2 -> 2 |

Mean move by Bust % band (vMLB hitters / pitchers): under 10 %: +0.0 / +0.0; 10-30 %: +0.2 / +0.0; 30-50 %: +1.0 / +0.1; 50 % and over: +7.9 / +9.0 (almost all of it
FV <= 30 prospects landing on 35). By stored tier: FV 50: +0.1 / +0.0; FV 55+: +0.0. High-ceiling cohort FV: vMLB hitters 49.8 -> 50.2, eMLB 48.7 -> 49.3, PPL 47.3 -> 48.2
(FV 50+ 6 -> 10 in eMLB, 27 -> 31 in PPL). Named: Griffin 52.5 -> 52.9 (tier 50 -> 55, the rounding boundary is 52.5), Curry 56.7 -> 56.7, Nance 55.3 -> 55.3, Sampayo 52.7 -> 52.7.
Because a floored mean cannot fall below the ladder grade of 0 WAR (FV 35), the grades 20-30 disappear: every prospect whose points all sit at or below replacement becomes
FV 35. A floor at -0.6 WAR (the FV-30 role) keeps a 30 and is in the report as a sensitivity. The sub-40 ladder is non-monotone today in vMLB (hitter `sat_bot` -1.0) and PPL (-1.06);
eMLB (-1.44) is monotone. Decision (Thomas): the floor level (0 WAR drops grades 20-30; -0.6 keeps 30), then build with the ladder fix.

## 3f. Step 2b built: FV counts a bust as replacement (Session 122; commit `503f956`; reports `data/baselines/golden-2b/saturation_gate.md`, `scorecard/gate2b_after.md`)

FV = ladder grade of the mean of max(peak point, 0) (`REPLACEMENT_WAR`, `OutcomeDist.mean_war_floored`, exact for the Beta; `EmpiricalOutcomeDist` for pitchers); surplus and the odds are
unchanged. The sub-40 ladder is monotone at any floor (`surplus.sub40_rungs`: rungs pushed up in order, step 0.05 WAR; floors under -1.2 keep the documented rungs); the pitcher FV-20 clamp
is gone. 2a gate on the amended commit (`a1324f4`): top-only, byte-identical to the top-only decomposition (0 differences in every league).

**FV tiers (prospects, stat confidence < 0.5), before -> after (<= 30 | 35 | 40 | 45 | 50+ | 60+):**

| league | type | <= 30 | 35 | 40 | 45 | 50+ | 60+ |
|---|---|---|---|---|---|---|---|
| vMLB | hitters | 5,073 -> 1,422 | 839 -> 4,355 | 562 -> 663 | 236 -> 264 | 83 -> 89 | 1 -> 1 |
| vMLB | pitchers | 4,578 -> 1,072 | 1,345 -> 4,829 | 206 -> 228 | 66 -> 66 | 11 -> 11 | 0 -> 0 |
| eMLB | hitters | 3,923 -> 1,309 | 723 -> 3,115 | 353 -> 535 | 130 -> 164 | 16 -> 22 | 1 -> 1 |
| eMLB | pitchers | 2,371 -> 1,213 | 1,745 -> 2,867 | 510 -> 546 | 126 -> 126 | 25 -> 25 | 0 -> 0 |
| PPL | hitters | 2,846 -> 1,171 | 875 -> 2,282 | 594 -> 759 | 332 -> 404 | 94 -> 125 | 0 -> 0 |
| PPL | pitchers | 1,634 -> 728 | 793 -> 1,597 | 336 -> 429 | 194 -> 198 | 87 -> 92 | 2 -> 2 |

Mean FV move by Bust % band (< 10 | 10-30 | 30-50 | >= 50): vMLB hitters +0.00 / +0.24 / +1.05 / +7.82, pitchers +0.00 / +0.00 / +0.07 / +8.94; eMLB hitters +0.00 / +0.40 / +1.70 / +6.49, pitchers +0.00 / +0.00 / +0.02 /
+2.71; PPL hitters +0.00 / +0.77 / +1.44 / +5.17, pitchers +0.00 / +0.02 / +0.21 / +3.97. High-ceiling cohort FV (hitters / pitchers): vMLB 49.9 -> 50.3 / 43.0 -> 43.8, eMLB 48.9 -> 49.5 /
46.3 -> 46.5, PPL 44.9 -> 45.7 / 43.3 -> 44.1. Named: Curry 56.9 -> 56.9, Nance 55.5 -> 55.5, Sampayo 52.7 -> 52.7, Griffin 52.9 -> 53.3. Established players: FV moves by 0.0-0.1 on average (5 rows or fewer per
league). Surplus: unchanged except 1 vMLB, 0 eMLB and 119 PPL prospect rows, by at most $1.7k (a negative-WAR point re-priced through the new rungs). Hitter : pitcher surplus ratio at FV 40 / 45 / 50 / 55:
vMLB .80 / 1.03 / 1.01 / 1.05 (before .92 / 1.03 / 1.01 / 1.05), eMLB .46 / .62 / .75 / .84 (.59 / .65 / .73 / .84), PPL .95 / 1.05 / .90 / .74 (1.20 / 1.06 / .91 / .73); only the FV 40 cell moves (hitters now
enter it from below with little surplus).

**Scorecard.** Established players: R^2 and bias identical in all nine league-role cells (largest move eMLB SP .395 -> .392). Prospect rank correlation of FV (before -> after):
vMLB hitters gap closed .116 -> .075, arrival .231 -> .230; eMLB hitters .195 -> .151, .208 -> .186; PPL hitters arrival .212 -> .207; pitchers vMLB .091 -> .110, .245 -> .251; eMLB -.043 -> -.021, .101 -> .098;
PPL .188 -> .177. **The hitter gap-closed rows drop by more than .04: the "must not drop" gate fails as built.** Cause: 1,343 of 3,399 vMLB hitter prospects (1,759 of 3,675 eMLB) now sit at exactly FV 35.0, so the rank among
them is lost. The stored `peak_war` (the plain mean, negative for scrubs) separates them; FV with `peak_war` as the tie-break gives vMLB hitters gap closed .104 / arrival .225 and eMLB .185 / .194
(within .015 of before), pitchers about equal to the floored FV. Decision (Thomas): rank prospects by `(fv_continuous, peak_war)` in the consumers below, or accept the ties.

**Consumers that rank prospects now sort on `fv_continuous`** (the rounded grade ties many prospects below 35 and, after the floor, `fv_continuous` still ties the ones at exactly 35): draft board SQL and `draft_value`
(`src/statsplusplus/draft/board.py`; the draft-board page, the auto-draft upload list and the draft sim read these), the web draft board page (`web/queries.py`, three sorts) and the top-prospects lists (two queries), team
org prospects (`web/team_queries.py`, three queries), offseason farm and rising lists and the Rule 5 protect and target lists plus `_rule5_target_score` (`web/offseason_queries.py`), `scripts/farm_analysis.py` top-15 ranking.
Already on `fv_continuous`: `scripts/prospect_query.py`. Sorts on surplus, not FV: `scripts/trade_assets.py`. page_golden (same code, before / after data): 24 of 946 responses differ (api 10, team 6, league 3, offseason 5),
all prospect lists and draft pages.

## 3g. The prospect ranking key (Session 122)

Decision (Thomas): every consumer ranks prospects by `(fv_continuous, peak_war)` descending, defined once in `data/evaluation_store.py` (`prospect_rank_order` SQL fragment, `prospect_rank_key`, `prospect_rank_score`);
the `prospect_fv` view carries `peak_war`. Consumers: `draft/board.py` (SQL and `draft_value`), `web/queries.py` (three draft-board sorts, two top-prospect queries), `web/team_queries.py` (farm list and sort, org
prospects, roster list), `web/offseason_queries.py` (farm, rising, Rule 5 protect and target lists, `_rule5_target_score`), `scripts/farm_analysis.py`, `scripts/prospect_query.py`. Gate, Spearman of the key with the later
outcome, before -> after (rule: not below before - .02): vMLB hitters gap closed .116 -> .104, arrival .231 -> .225; vMLB pitchers .097 -> .119, .244 -> .241; eMLB hitters .195 -> .185, .208 -> .194; eMLB pitchers -.043 -> -.022,
.101 -> .102; PPL hitters arrival .213 -> .208, pitchers .188 -> .179; all pass. Release checklist item added in tasks.md Phase 5 (fold `681c959` into `a1324f4`).

## 3h. Hitter arbitration fit (Session 122; commit `f641e27`; report `data/baselines/golden-hfit/arb_gate.md`, `scorecard/gate_hfit.md`)

Hitters use the pitcher form: ln(salary / minimum) on record WAR and arbitration year, shrunk `n/(n+40)` toward a pooled prior (vMLB + eMLB, n 202, R2 .588), Duan smearing prior 1.109. No position term (pooled |t| 1.4 and 1.6 fail the rule). PPL perpetual keeps `arb_salary_perpetual`.
Model : actual awarded salary, hitters, old curve -> fit at record WAR -> fit at projected WAR: vMLB 1.44 -> 1.03 -> 1.00; eMLB 2.31 -> 1.06 -> 1.23 (eMLB low-WAR bands run 1.2-1.7x at projected WAR).
Hitter : pitcher prospect surplus at equal FV, vMLB (before -> after): FV 45 1.03 -> 1.27, FV 50 1.01 -> 1.14, FV 55 1.05 -> 1.13; eMLB: FV 45 .62 -> 1.09, FV 50 .75 -> 1.02, FV 55 .84 -> 1.00. Pitcher share of prospect surplus vs MLB WAR share: vMLB 23.0 % -> 19.3 % (42.8 %); eMLB 63.2 % -> 46.9 % (42.1 %).
V-5 scaled to $8M/WAR, hitters / pitchers (FanGraphs 14.5 / 9.5, 45 / ?, 55 / 45): vMLB FV 45 22.6 / 17.8, FV 55 77.9 / 68.8; eMLB FV 45 22.1 / 20.4, FV 55 80.3 / 80.2. Scorecard FV columns unchanged; established R2 unchanged; page_golden 161 of 946 responses differ (surplus values only).
Follow-ups not done: arbitration board (`web/offseason_queries.py`), payroll (`projections.py`, `web/team_queries.py`) still use the old `arb_salary` curve.

Decisions (Thomas): the eMLB projected-WAR overshoot (1.23x) is accepted (exact at record WAR; the projected-vs-record gap belongs to the playing-time item, as does vMLB SP 1.25x); the vMLB hitter : pitcher ratio of 1.13-1.27 at equal FV is accepted (FanGraphs values pitcher prospects at .66-.82 of hitters).
Page golden, `golden-2b` vs `golden-hfit` (`scripts/research/page_golden_fields.py`, both runs sequential on one code root): 161 hashes differ, 154 paired. JSON: only surplus fields, plus order changes where a list sorts by surplus (`/api/org-players`, draft upload preview: 3 of 30 moved in vMLB, 6 in eMLB, max shift 2, same members, FV strings and positions unchanged, `/api/draft-sim` picks' surplus). HTML: dollar amounts only (league, team, player pages), plus one Rule 5 cut-candidate dropping off the offseason page (a surplus-ranked list). No FV, odds or other hitter field moved. The 7 unpaired responses are sampled players that differ between the data sets.

## 3i. Arbitration consumers on the fit (Session 122)

One reader, `evaluation.service.projected_arb_salary` (stored evaluation + stored `arb_fit` table, floor at the prior salary, perpetual unchanged, composite curve without a stored fit). Callers: `web/offseason_queries.get_arbitration`, `web/team_queries.get_payroll_summary`, `projections.roster_availability` (through `arb_salary_fn`, supplied by the team page). Architecture rule 8 forbids every other module outside `evaluation` and the evaluation data modules from importing or calling `arb_salary`, `arb_salary_perpetual` or `ArbFit`. Extension candidates and the FA recommended contract price no arbitration year (surplus only; a free agent has no arbitration schedule); the CLI tools label ARB status and price nothing. Report: `data/baselines/golden-arbc/arb_consumers.md` (`scripts/research/arb_consumer_report.py`).
Board, total projected salary of players on both boards, old curve -> fit (hitters / SP / RP, $M): vMLB 900 -> 803 / 297 -> 349 / 142 -> 278 (current salaries 713 / 232 / 223); eMLB 605 -> 518 / 384 -> 315 / 165 -> 223 (388 / 259 / 195); PPL unchanged. Tender calls: 0 changes in all three leagues (the call reads surplus, which moved with the hitter fit but not across a tier boundary). Team page payroll (my team): vMLB 2036-2040 109.99 / 126.77 / 148.21 / 175.64 / 152.35 -> 118.57 / 144.57 / 165.85 / 182.05 / 162.33; eMLB 2035-2039 246.60 / 248.53 / 228.96 / 256.71 / 269.93 -> 241.13 / 245.96 / 215.31 / 228.26 / 236.99; PPL unchanged.

## 3j. Playing time over all rostered player-seasons (Session 122, report only; `scripts/research/playing_time_report.py`, `golden-arbc/playing_time.md`)

See the table in the Phase 4 playing-time item of tasks.md for the measured shares and the proposal.

## 3k. Usage factor on the value path (Session 122; built, gate NOT met in the existing scorecard section; reports `golden-usage/arb_gate.md`, `golden-usage/aging_usage.md`, `scorecard/gate_usage.md`, `scorecard/hitter_overprojection.md`)

`data/usage_factor.py`: u = expected usage of an ex-ante regular with zero seasons / priced basis, per league and role (H, SP, RP), capped at 1, flat in age and tier, measured by calibrate over the last 8 complete seasons, shrunk toward `USAGE_PRIOR` (H .94, SP .86, RP .94, the mean of the three frozen leagues' raw values) by n / (n + 300) (`USAGE_SHRINK_K`). `compute_player_value` multiplies the realized year WAR by it; `war_rate`, `peak_war`, FV, fv_continuous, odds, `fv_if_works`, `tool_war`, `stat_war` are byte-identical (0 differences in 14,099 / 11,051 / 8,379 rows; only `surplus` moves, in 2,794 / 3,333 / 3,650). A league without the weights key has u = 1 until its next calibrate.
League values (after shrinkage, u): vMLB H .916 SP .868 RP .914; eMLB .960 / .874 / .916; PPL .943 / .839 / .980.
Gate (as-of leagues, new7 -> new8, value-path year-one WAR), existing section, bias toward 0 and R2 within .01: vMLB H yes (-.66 -> -.42, R2 +.075), vMLB SP no (-.09 -> +.26, R2 -.040), vMLB RP no (+.16 -> +.22), eMLB H yes (-.41 -> -.28), eMLB SP no (+.32 -> +.63, R2 -.080), PPL H no (-.10 -> +.24), PPL SP no (-.08 -> +.54, R2 -.078). New section 1b (zero and low-usage seasons included): hitters pass in all three leagues, vMLB SP and PPL SP bias toward 0 (PPL SP R2 -.035), eMLB SP and RP fail (SP -.04 -> +.21). The existing section conditions on having played 130 PA / 30 IP, which u (zeros included) does not describe; the pitchers' priced basis is already a players-who-played mean.
Double-count check (`usage_aging_check.py`): the fitted aging curves track WAR per season (rate x usage) more closely than the rate alone for hitters in vMLB and PPL and tie in eMLB (mean |gap| over ages 28+: vMLB .09 vs .16, PPL .05 vs .12, eMLB .15 vs .14), so the usage decline of older hitters is already in the curve; no age term is built.
As measured: arbitration at projected WAR is unchanged by construction (the fit prices peak_war): vMLB SP 1.25x, eMLB hitters 1.23x; with the fit fed u x peak it would be 1.07x and 1.18x. V-5 hitters / pitchers ($M at $8M per WAR, FV 45 / 50 / 55), vMLB: 20.2 / 43.8 / 70.1 and 14.7 / 35.2 / 55.9 (FanGraphs 14.5 / 45 / 55 and 9.5 / n/a / 45); eMLB: 20.9 / 40.2 / 76.1 and 16.9 / 34.8 / 67.2. Hitter : pitcher ratio at equal FV 45 / 50 / 55: vMLB 1.38 / 1.24 / 1.25 (was 1.27 / 1.14 / 1.13), eMLB 1.24 / 1.15 / 1.13 (1.09 / 1.02 / 1.00), PPL 1.19 / 1.03 / .83. Pitcher share of prospect surplus: vMLB 19.3 -> 18.0 % (MLB WAR share 42.8 %), eMLB 46.9 -> 43.5 % (42.1 %), PPL 42.8 -> 39.9 % (44.5 %). Tender calls: 9 / 6 / 5 players move from Tender to Tender (marginal) in vMLB / eMLB / PPL; projected arbitration salaries do not move.

## 3l. Residual established-hitter over-projection (Session 122, report only)

Established hitters with stat confidence >= .95, mean WAR (actual / tool_war / stat_war / peak_war / value-path year one): vMLB 1.81 / 3.02 / 2.49 / 2.88 / 2.30; eMLB 2.26 / 3.10 / 2.60 / 2.96 / 2.42; PPL 3.03 / 3.64 / 2.63 / 3.35 / 2.66. The tools run 0.6-1.2 WAR above the actual; the record 0.7 (vMLB) and 0.35 (eMLB) above, and 0.4 below in PPL. The blend sits within .15-.3 of the tools, so the capped stat weight keeps most of the tool excess. Where the record and the tools disagree by 1+ WAR the record is the better predictor (record below tools: actual - stat -.34 / -.21 against actual - tool -1.91 / -1.74 in vMLB / eMLB). Aging: the path multiplier is -.4 to -.7 up to age 31 and -1.3 to -1.4 at 32+; actual - proj at 32+ is -.41 / -.44 (vMLB / eMLB, the path still under-ages them) and +1.03 in PPL; ages 26-28 in vMLB carry -.98 that aging does not explain (the record regresses). Reading: tools level and the stat-weight cap, not aging, with a small under-ageing residual at 32+. Nothing changed.

## 3m. Usage factor: hitters only; arbitration fit on usage-scaled WAR; hitter diagnostic (Session 122; reports `golden-u2/arb_gate.md`, `golden-u2/arb_consumers.md`, `scorecard/hitter_tier_diagnostic.md`)

Decisions (Thomas): one mechanism; u = 1 for SP and RP (`USAGE_APPLIED = ("H",)`; the pitchers' u is still measured and stored as evidence). Reason, to revisit after the residual-hitter diagnostic (item 3): the pitcher basis (starters with 10+ GS, relievers with 20+ IP) already averages pitchers who pitched, and in the zero-season scorecard section the pitcher results are mixed (PPL SP R2 -.035; eMLB's partial season distorts zero seasons). Hitters pass that section in all three leagues.
Pitchers are back at their pre-factor values: 0 surplus differences in 6,750 / 5,322 / 3,279 pitchers (totals $14,322M / $10,064M / $44M, unchanged); FV, fv_continuous, peak_war, composite, ceiling, tool_war, stat_war, odds, fv_if_works, years_control identical for every player in the three leagues. Hitter surplus sums: vMLB $44,057M -> $39,711M, eMLB $16,097M -> $15,213M, PPL $76M -> $71M.
The hitter arbitration fit is priced on `peak_war x u` (batch and `service.projected_arb_salary`). Model vs actual awarded salary at projected WAR, hitters: vMLB 1.00x -> 0.93x, eMLB 1.23x -> 1.18x (record WAR 1.03x / 1.06x unchanged); pitchers unchanged (vMLB SP 1.25x, eMLB SP 1.00x).

## 3n. Residual established-hitter over-projection by playing-time tier: rate or usage? (Session 122, report only; `scripts/research/hitter_tier_diagnostic.py`, `scorecard/hitter_tier_diagnostic.md`)

The gap `actual - war_rate` (talent at the priced usage) splits exactly into a rate part ((actual rate - priced rate) x PA realized / 600) and a usage part (priced rate x (PA realized - basis) / 600). Tier = PA in the season before the scored one.
Existing section (established hitters), gap = rate + usage, WAR: vMLB -0.69 = -0.42 + -0.27, eMLB -0.49 = -0.25 + -0.24, PPL -0.24 = +0.06 + -0.30.
By tier: 450+ (95 / 153 / 67 hitters) plays 0.98 / 1.00 / 1.12 of the basis, so its usage part is -0.06 / +0.01 / +0.40 and the whole gap is rate: vMLB -0.70 = -0.65 + -0.06 (actual 2.32 against 3.04 priced WAR per 600 PA, -24 %), eMLB -0.37 = -0.38 + 0.01 (2.83 against 3.25, -13 %). PPL's regulars are under-projected (+0.50). Tiers 250-449 and under 250 play 0.57-0.79 and 0.49-0.68 of the basis; their gap is mostly usage (250-449: usage -0.50 vMLB, -0.36 eMLB, rate -0.23 / -0.30; under 250: usage -0.55 / -0.56, rate +0.03 / -0.41).
Zero-season section (every MLB-level hitter): usage dominates in aggregate (-0.92 / -0.70 / -1.16: the bench plays 0.10-0.16 of the basis) and the aggregate rate part is positive (+0.13 / +0.25 / +0.36, low-usage hitters out-produce their priced rate per PA); the regulars' tier still shows rate -0.53 (vMLB) and usage -0.20.
Conclusion: the 0.6-1.2 WAR gap to the tools that the established-hitter scorecard measures (mostly regulars) is RATE, not usage. Usage explains the part-time and bench tiers and the zero-season section. Mapping check (hitters with PA >= 300 in the anchor season, the calibrate population): the stored tools-only WAR per 600 PA already exceeds the realized rate in the anchor season itself, -0.65 / -0.68 / -0.87 WAR per 600 PA (vMLB / eMLB / PPL; mean tool_war 2.87 / 2.91 / 3.65 against mean WAR 2.32 / 2.31 / 2.96 for the same hitters), although the anchor equates the run-total WAR mean and spread with those hitters' WAR; the scored season adds -0.40 (vMLB), -0.15 (eMLB) and +0.38 (PPL) beyond that. League WAR per 600 PA of PA >= 300 hitters is stable in vMLB (2.03-2.29 over 8 seasons), swings 2.41-3.14 in eMLB and 2.70-3.46 in PPL. So the level offset enters between the anchored run total and the stored tool_war (the composite-to-WAR step, the saturation bend, the positional term, or ratings measured a year after the anchor season), and part of it is out-of-sample selection (established hitters regress); it is not playing time.
Proposed next steps (nothing built): (1) reproduce the anchor calculation for the anchor-season hitters (run total -> `runs_to_war` at 600 PA) and set it beside the stored `tool_war` and `peak_war` to find the step that adds the +0.55-0.69 WAR; (2) if usage by tier is wanted, an expected-PA input by prior-PA tier (measured E[PA] / basis: 450+ .92-1.12, 250-449 .57-.79, under 250 .10-.68, per league, shrunk like the factor) applied to the realized year WAR, with the gate: zero-season section bias toward 0 within tiers and R2 not worse than -.01 in both sections, the 450+ tier unchanged.

## 3o. Anchor-to-tool_war reproduction (Session 122, report only; `scripts/research/anchor_reproduction.py`, `golden-u2/anchor_reproduction.md`, `scorecard/anchor_reproduction_asof.md`)

Chain for the anchor population (hitters with 300+ PA in the anchor season; mean WAR; golden-u2 = ratings a few months after the anchor season, as-of = ratings a year after), vMLB / eMLB / PPL:
realized 2.07 / 2.16 / 2.51 (as-of 2.18 / 2.22 / 2.96); runs_to_war(run total) 1.88 / 1.93 / 2.09 (1.85 / 1.90 / 3.12); saturate_war +0.03 / +0.02 / +0.06; composite round trip (composite -> composite_to_runs -> runs_to_war -> saturate) 1.90 / 1.95 / 2.14, i.e. -0.01 / 0.00 / -0.00 against the saturated total; stored tool_war 2.35 / 2.51 / 3.09 (as-of 2.76 / 2.85 / 3.65); peak_war 2.30 / 2.39 / 2.93 (-0.04 / -0.12 / -0.16 from the stat blend).
The +0.44 / +0.56 / +0.94 WAR (as-of +0.84 / +0.94 / +0.53) enters at ONE stage: the COMPOSITE_TO_WAR table, composite -> tool_war. Everything before it reproduces the anchor: the round trip is an identity, the saturation bend moves the mean by 0.02-0.06, the positional term is counted once (`global_center_mode` is on in all three leagues: the position's runs are removed before the composite centre and credited once as points; the run total carries it once), and the anchor equates the TOOLS-ONLY run total with realized WAR (tools-only total in WAR 2.10 / 2.31 / 2.84 against 2.07 / 2.16 / 2.51).
Why the table is higher: it is a regression of WAR on the composite fitted on AB >= 300 seasons of the last three years of players who are MLB-level NOW (survivors), mean WAR 2.34 / 2.62 / 3.21, with ratings and composites of today. The anchor pool is one season of everyone with 300+ PA (2.07 / 2.16 / 2.51). The table reproduces its own population (mean table(stored composite) 2.34 / 2.63 / 3.23 against 2.34 / 2.62 / 3.21 golden-u2; the as-of copies show gaps of +0.21 / +0.04 / +0.61 because their composites were rebuilt after the table was fitted). So the table and the anchor are two calibrations of the same mapping on different populations; the table's is the higher.
Also found: the engine's run total blends each MLB hitter's observed career facets with his tools; it is 2.2 (vMLB), 3.5 (eMLB) and 7.4 (PPL) runs BELOW the tools-only total for these hitters (about -0.2 / -0.4 / -0.7 WAR), the opposite sign of the table step. By bucket the chain misses realized WAR by position (vMLB realized - chain: 1B +0.53, CF +0.50, COF +0.32, SS +0.22, 3B +0.17, 2B -0.12, C -0.29; PPL COF +0.78, 2B +0.52), so the positional run values (1B -11.6 runs, C +11.6) do not match OOTP's WAR.
Which WAR and PA scaling: the anchor (runs total at 600 PA -> raw `war` of PA >= 300 hitters in the anchor season, unscaled), the table (raw per-row `war`, AB >= 300, three seasons) and the scorecard (raw season WAR; only eMLB's partial season is rescaled to 600 PA) are all raw WAR at about 540 PA; per 600 PA every WAR above is x1.10 (x1.11 eMLB, x1.15 PPL). No unit mismatch.
Pitchers (fitting season; spine tool_war vs realized WAR, mean): vMLB SP 2.04 vs 2.22 (-0.18), RP 0.39 vs 0.53 (-0.14); eMLB SP 2.32 vs 2.72 (-0.40), RP 0.20 vs 0.43 (-0.22); PPL SP 2.85 vs 3.29 (-0.43), RP 0.30 vs 0.53 (-0.22); per 9 IP SP 0.11 / 0.13 / 0.13 against 0.13 / 0.15 / 0.15. The spine runs BELOW realized in the fitting season (opposite sign to the hitters).

## 3p. Proposed correction on copies: hitters' composite -> WAR from the anchor chain (Session 122, NOT BUILT in the branch; experimental root `scorecard/rootX`, copies `golden-fix`, as-of `scorecard/new9`; `golden-fix/picture.md`, `scorecard/gate_fix.md`)

Experiment: in calibrate, replace each hitter bucket's COMPOSITE_TO_WAR regression table with `runs_to_war_saturated(composite_to_runs(c, mapping, bucket), anchor)` at the same nine composite points.
FV: 0 of 5,784 / 4,442 / 4,092 graded hitters change FV or fv_continuous; FV >= 50 / 55 / 60 counts unchanged (vMLB 119 / 26 / 2, eMLB 26 / 7 / 1, PPL 148 / 19 / 0); the ceiling-65+ cohort is unchanged in FV (peak_war 1.99, 1.89 -> 1.88, 1.57). Pitchers: 0 differences. Prospects' mean peak_war and surplus move by 0.01 (vMLB hitters $3.74M -> $3.67M).
Established hitters (golden): tool_war falls by 0.3-0.9 WAR (vMLB bands 0.56 / 1.56 / 2.65 / 4.09 -> 0.24 / 1.16 / 2.29 / 3.71; eMLB 0.49 / 1.61 / 2.75 / 5.38 -> 0.05 / 1.09 / 2.19 / 4.91; PPL 0.48 / 1.64 / 2.86 / 4.54 -> 0.14 / 1.00 / 1.96 / 3.79), surplus by 8-15 % (vMLB 2-3.5 WAR band $60.4M -> $54.2M). The largest movers are first basemen (Wines 2.37 -> 1.49, Thomas 3.38 -> 2.25) and draftees.
Scorecard, hitters (usage-factor build new8 -> new9; pitchers are the pre-factor values in new9 by construction): existing section vMLB bias -0.42 -> -0.01, R2 .375 -> .447; eMLB -0.28 -> +0.23, R2 .507 -> .518; PPL +0.24 -> +0.51, R2 .386 -> .332 (FAILS bias and R2). Zero-season section: vMLB -0.56 -> -0.25, R2 +.102; eMLB -0.33 -> +0.03, +.032; PPL -0.31 -> -0.13, +.000. Against the original scorecard (-0.66 / -0.41 / -0.12): vMLB -0.01, eMLB +0.23, PPL +0.51.
Arbitration at projected WAR, hitters: vMLB 0.93x -> 0.84x, eMLB 1.18x -> 1.04x. Hitter : pitcher prospect ratio at equal FV 45 / 50 / 55: vMLB 1.14 / 1.03 / 1.03 -> 1.11 / 1.01 / 1.03, eMLB 1.04 / 0.97 / 0.96 -> 1.02 / 0.96 / 0.95. V-5 hitters FV 45 / 50 / 55: vMLB 20.4 / 44.3 / 71.1 -> 19.8 / 43.4 / 70.8, eMLB 21.1 / 40.6 / 77.1 -> 20.8 / 40.2 / 76.5 (pitchers unchanged).
Spot checks (surplus $M): Rosner 125.6 -> 122.8, Dunn 91.7 -> 73.3 (peak 2.00 -> 1.63), Read 118.5 -> 114.3, Curry 136.5 -> 136.5, Nance 109.2 -> 109.2, French 47.5 -> 45.9, Griffin 52.8 -> 52.8, Wimberly and Cardenas unchanged.
Reading: the anchor chain fixes the established-hitter level in vMLB and most of eMLB, but it overcorrects PPL and eMLB, and the anchor is ONE season (PPL's league WAR per 600 PA ranges 2.70-3.46 across seasons, the anchor season 1954 sits at 2.83 while the scored 1953 is 3.46). Also the chain carries the model's own positional run values, which miss realized WAR by position.

## 3q. Retire the hitter COMPOSITE_TO_WAR table, pool the anchor over three seasons: trial on copies (Session 122, NOT BUILT; experimental roots `scorecard/rootX` (item 1), `rootXY` (items 1 + 2); copies `golden-fix`, `golden-fix2`; as-of `scorecard/new9`, `new10`; reports `golden-fix2/picture.md`, `scorecard/gate_fix.md`, `gate_fix2.md`, `golden-fix2/positional.md`, `golden-u2/pitcher_gap.md`, `scorecard/hitter_tier_diagnostic_new10.md`)

Item 1 = hitter tool_war through `runs_to_war_saturated(composite_to_runs(...))`. Item 2 = the runs-to-WAR anchor (and its sat_bot / sat_mid) pooled over the last three complete seasons of the same 300+ PA population, seasons weighted by qualified PA, a league with fewer seasons uses the ones it has (seasons used: vMLB 2032-34, eMLB 2031-33, PPL 1952-54). Anchor, single season -> pooled: vMLB runs per win 9.68 -> 9.21, replacement runs 15.38 -> 15.70, sat_bot -1.00 -> -1.05, sat_mid 2.01 -> 1.99; eMLB 9.21 -> 9.10, 14.28 -> 15.33, -1.44 -> -1.30, 1.90 -> 1.95; PPL 9.87 -> 9.55, 11.58 -> 14.30, -1.06 -> -0.74, 2.35 -> 2.70.
FV: item 1 alone changes no FV or fv_continuous. Items 1 + 2: hitter FV >= 45 / 50 / 55 / 60 counts vMLB 404 / 119 / 26 / 2 -> 463 / 149 / 29 / 5, eMLB 200 / 26 / 7 / 1 -> 268 / 44 / 8 / 2, PPL 572 / 148 / 19 / 0 -> 822 / 262 / 44 / 2; hitters whose FV grade changes 152 / 235 / 831; ceiling-65+ cohort mean fv_continuous 50.11 -> 50.37, 49.52 -> 50.17, 48.36 -> 49.87. Pitchers: FV and fv_continuous unchanged; the peak WAR of floor-level pitcher prospects moves by at most .05 / .12 / .32 (the sub-40 ladder reads the hitters' bottom anchor), surplus differs for 1 / 0 / 59 pitchers by dollars.
Scorecard hitters (new8 -> new9 item 1 / new10 items 1 + 2; bias = actual - projected; gate: bias toward 0 and R2 not worse than -.01), existing section: vMLB -0.42 -> -0.01 (R2 +.072) / -0.07 (+.078); eMLB -0.28 -> +0.23 (+.011) / -0.01 (+.018); PPL +0.24 -> +0.51 (-.054) / +0.84 (-.144) FAIL both. Zero-season section: vMLB -0.56 -> -0.25 / -0.31 (R2 +.102 / +.090); eMLB -0.33 -> +0.03 / -0.19 (+.032 / +.023); PPL -0.31 -> -0.13 (0) / +0.15 (0), both toward 0. Pitchers are the pre-factor values in both. PPL fails the existing section because its scored season (1953) is a high-level year: league WAR per 600 PA of 300+ PA hitters 1948-1955 is 2.98, 2.93, 2.70, 2.85, 3.09, 3.46, 2.83, 2.91, so every anchor built from earlier seasons (pooled 1950-52: about 2.88) projects it low, and the survivor table that the trial retires happened to sit higher (eMLB moves 2.41-3.14, vMLB only 2.03-2.29).
Prospect rank correlations (FV and surplus, hitters and all, new8 -> new10): no row falls more than .016 (worst: eMLB amateur share of gap closed FV -.162 -> -.178; vMLB amateur tool grade FV .043 -> .034); rule (>= before - .02) holds in every row, item 1 alone included.
Arbitration at projected WAR, hitters (golden-u2 / item 1 / items 1 + 2): vMLB 0.93x / 0.84x / 0.86x, eMLB 1.18x / 1.04x / 1.07x. Hitter : pitcher prospect surplus at FV 45 / 50 / 55: vMLB 1.14 / 1.03 / 1.03 -> 1.11 / 1.01 / 1.03 (item 1) -> 0.98 / 0.95 / 1.05 (1 + 2); eMLB 1.04 / 0.97 / 0.96 -> 1.02 / 0.96 / 0.95 -> 0.89 / 0.86 / 0.88; PPL 0.98 / 0.84 / 0.69 -> 0.87 / 0.81 / 0.68. Hitter V-5 at $8M/WAR, FV 45 / 50 / 55: vMLB 20.4 / 44.3 / 71.1 -> 19.8 / 43.4 / 70.8 -> 20.8 / 45.6 / 75.0; eMLB 21.1 / 40.6 / 77.1 -> 20.8 / 40.2 / 76.5 -> 22.9 / 42.6 / 79.9 (pitchers 17.8 / 42.9 / 68.8 and 20.4 / 41.8 / 80.2, unchanged). Pitcher share of prospect surplus (1 + 2): vMLB 21.0 -> 20.5 %, eMLB 48.2 -> 45.1 %, PPL 44.4 -> 38.0 %.
Spot checks, surplus $M (golden-u2 -> item 1 -> items 1 + 2): Griffin 52.8 -> 52.8 -> 55.7, French 47.5 -> 45.9 -> 49.3, Curry 136.5 -> 136.5 -> 140.6, Nance 109.2 -> 109.2 -> 113.2, Read 118.5 -> 114.3 -> 121.2, Rosner 125.6 -> 122.8 -> 127.0, Dunn 91.7 -> 73.3 -> 78.0 (peak WAR 2.00 -> 1.63 -> 1.73); Wimberly and Cardenas unchanged.
Item 3 (positional run values on the pooled anchor, `positional_check.py`; realized WAR minus the chain from the observed-wOBA bat runs plus the tool baserunning, fielding and positional runs; mean WAR vMLB / eMLB / PPL, seasonal noise in brackets): C -0.35 (.24) / -0.85 (.10) / -0.39 (.23); SS -0.22 (.15) / -0.31 (.14) / -1.27 (.35); 2B -0.49 (.20) / -0.48 (.41) / -0.24 (.39); COF +0.17 (.15) / +0.33 (.59) / +0.37 (.32); CF -0.23 (.08) / -0.16 (.26) / +0.61 (.50); 1B +0.49 (.05) / +0.66 (.48) / n too small; 3B about 0. Same sign in all three leagues and above the noise in each: C and SS only (the chain over-values them: -3.2 / -7.7 / -3.7 runs and -2.0 / -2.8 / -12.1 runs). 2B and COF carry the same sign everywhere but are inside the noise in PPL; 1B lacks PPL data. The Session 103 positional change (catcher +1.2 -> +0.70 WAR) was reverted once the centre double-count was found; the present chain removes the position's runs from the offensive centre (`global_center_mode`), so the C result is measured without that double count and points the same way (a catcher over-credit of 0.35-0.85 WAR). The residual is the joint position + fielding-curve term, not the positional constant alone.
Item 4 (pitchers, `pitcher_gap_report.py`): the spine's deficit against realized WAR grows with the distance between the season and the ratings snapshot and is small in the newest season: vMLB SP -0.18 (2034), -0.67 (2033), -0.59 (2032); RP -0.14 / -0.27 / -0.47; eMLB SP -0.40 / -0.26 / -0.34; PPL SP -0.43 / -0.76 / -1.36. Saturation is not the cause (linear against saturated tool_war differs by at most 0.07), innings are not (realized IP is 0.95-1.19 of the role mean for starters, 0.98-1.35 for relievers, higher in older seasons than in the seasons the innings mean was fitted on), and the intercept's innings weighting explains only part of the rate gap (weighted rate .126 against flat .121 in vMLB 2034, spine .114). What is left is consistent with the snapshot (not isolated by a separate test): the ratings are today's, the performance is earlier seasons', ratings change with age and only pitchers still rated remain, so an older season sits above what today's ratings imply; the fitting season is the one closest to its snapshot. The sample is also conditioned on the realized innings (starters with 10+ GS, relievers with 20+ IP), which keeps the pitchers who were effective enough to keep pitching, while the next-season scorecard projects from a snapshot taken before the season, so its bias is near zero. No change.
Item 5 (tier usage after items 1 + 2, `hitter_tier_diagnostic.py --run new10`): the existing-section gap splits into rate -0.06 / +0.01 / +0.71 and usage -0.23 / -0.21 / -0.22 (vMLB / eMLB / PPL); regulars (prior PA 450+) play 0.98 / 1.00 / 1.12 of the basis and their gap is -0.28 / -0.09 / +1.19, mostly rate in vMLB and PPL; the lower tiers are usage: 250-449 plays 0.79 / 0.75 / 0.69 (zero-season section 0.57 / 0.69 / 0.59) with usage part -0.41 / -0.29 / -0.53, under 250 plays 0.68 / 0.49 / 0.70 (0.10 / 0.08 / 0.16 with the zero seasons) with usage -0.45 / -0.40 / -0.46. After the mapping fix the remaining over-projection in vMLB and eMLB is usage, by tier: an expected-PA input by prior-PA tier is warranted; the flat hitter factor (fitted on regulars) would be replaced by it.

## 3r. Item 5 built: the mlb_* views keep the MLB history of a player assigned to an affiliate (Session 122; branch commit `00023a7`, `main` commit `39e03c9` local only; harness fix `543ba85`; reports `golden-i5/item5.md`, `golden-i5/arb_gate.md`)

Fix: the three views admit, besides the primary league, NULL and 0, the primary league's affiliates (`affiliate_leagues`, written by refresh from `/lgdata`, backfilled on `init_schema` from `league_settings.json` and the minor-league stat rows). `main` carries the same patch plus the `ratings_history` fielding columns (`9991185`) in one local commit (suite 1167 passed both orders, mypy and `check_docs --strict` clean; not pushed). Regression tests: Gorski-shaped (affiliate id, MLB rows in all three views, minor-league row out), NPB-shaped (other top-level league and a non-affiliate id stay out), free agents kept, backfill from settings and from stat rows, no scoping without a primary; the Gorski test fails on the old views.
Harness correction found on the way: `calibrate` and the engine do not call `init_schema` (only `fv_calc` does), so a frozen copy's first pipeline run calibrated on the old stored views. `eval_baseline._run_pipeline` and `scorecard_build` now call `init_schema` first, as refresh does; every number below is from that corrected run. (The earlier trial numbers in 3q came from the old views and are superseded.)
Frozen copies (vMLB / eMLB / PPL): players the old scope hid: hitters 181 / 281 / 159 (99 / 139 / 50 with 600+ MLB PA), pitchers 187 / 246 / 121. The live leagues hold more (the planning counts were 231 / 355 / 357 hitters); Gorski himself is at MLB in the frozen copy, so his case is covered by the fixture, not by these copies.
Prospect pool (before -> after): size 10,265 -> 10,218 / 7,465 -> 7,442 / 6,027 -> 6,017 (47 / 23 / 10 leave, none enter); hitters FV >= 50 / 55 / 60: vMLB 106 / 24 / 2 -> 86 / 18 / 1, eMLB 24 / 7 / 1 -> 22 / 7 / 1, PPL 101 / 9 / 0 -> 100 / 7 / 0; pitchers vMLB 10 / 4 / 0 -> 7 / 3 / 0, eMLB 21 / 3 / 0 -> 15 / 2 / 0, PPL 80 / 22 / 3 -> 76 / 20 / 2. Veterans hidden before who were graded prospects: 181 -> 60, 281 -> 97, 159 -> 84 (hitters), 187 -> 40, 246 -> 79, 121 -> 53 (pitchers); the 600+ PA hitters: 99 -> 0, 139 -> 0, 50 -> 0. Control years of the affected hitters 6.0 -> 4.3 / 4.4 / 4.6 (600+ PA: 3.1 / 3.0 / 2.6); stat confidence 0.00 -> 0.60 / 0.57 / 0.39 (600+ PA: 0.97). Surplus (mean, $M): vMLB hitters 15.2 -> 17.0, pitchers 5.0 -> 3.1; eMLB hitters 2.6 -> 5.2, pitchers 3.7 -> 1.9; the median hitter rises (2.1 -> 3.8, 0.0 -> 0.7). The vMLB top 25 loses Shamblin (#2) and Lopresti (#9); Davis stays #2 at FV 57.3 with stat confidence 0.10.
What moved in the calibrations (frozen copies): the hitters' anchor (vMLB runs per win 9.68 -> 9.80, replacement 15.38 -> 14.04, sat_bot -1.00 -> -1.15, sat_mid 2.01 -> 1.92; eMLB replacement 14.28 -> 12.05, sat_mid 1.90 -> 1.55; PPL replacement 11.58 -> 10.21), the usage factor (hitters .911 / .964 / .944 -> .920 / .957 / .942, starters .871 / .878 / .828 -> .862 / .864 / .801, relievers .909 / .912 / 1.000 -> .911 / .903 / .992), the pitcher spine (vMLB starter innings 161.5 -> 155.8, saturation mid 2.39 -> 2.14, n 243 -> 269; eMLB mid 2.44 -> 2.30), the arbitration fits within .02 on every coefficient.
Pages: 463 paired responses differ (the rest are players sampled in one copy only): composite, ceiling, FV, surplus and the outcome fields on the player, prospect, trade-value and draft-board JSON; the league, team and offseason pages (farm and Rule 5 lists, depth, payroll dollars). Not a surplus-only change, by design: the evaluation itself moves.

## 3s. Items 1 and 1 + 2 on the fixed data, shift-adjusted gate (Session 122, NOT BUILT; roots `scorecard/root_t1`, `root_t12`; copies `golden-i5` (current build), `golden-i5-t1` (item 1), `golden-i5-t12` (items 1 + 2); as-of `new11`, `new12`, `new13`; reports `scorecard/gate_shift_i5.md`, `golden-i5-t*/picture.md`, `golden-i5-t*/arb_gate.md`, `golden-i5*/anchor_reproduction.md`, `scorecard/hitter_tier_new1*.md`, `golden-i5*/positional.md`)

Gate rule (Thomas): items 1 + 2 must pass on the shift-adjusted numbers in every league, PPL included (bias toward 0, R2 not worse than -.01). Shift (`scorecard_shift_gate.py`): the change in the league's realized WAR per PA (hitters) or IP (starters, relievers) between the as-of season and the scored season over the role's qualified player-seasons; adjusted actual = actual - shift x the player's own playing time. Shift, hitters per 600 PA: vMLB +0.001, eMLB -0.118, PPL +0.368 (starters per 100 IP -0.095 / -0.077 / -0.011; relievers +0.012 / -0.001 / -0.822).
Hitters, existing section (bias = actual - projected; raw, then shift-adjusted; R2 raw / adjusted): current build vMLB -0.46, -0.47 (.362 / .361); eMLB -0.45, -0.33 (.495 / .505); PPL +0.14, -0.15 (.395 / .395). Item 1: vMLB +0.00, -0.00 (.449 / .449) pass; eMLB +0.23, +0.35 (.520 / .513) FAIL (bias); PPL +0.52, +0.23 (.330 / .377) FAIL. Items 1 + 2: vMLB -0.06, -0.06 (.451 / .451) pass; eMLB -0.03, +0.08 (.527 / .527) pass; PPL +0.82, +0.53 (.245 / .326) FAIL both (bias away from 0, R2 -.069). Zero-season section (every MLB-level player): all three leagues pass for both options (items 1 + 2 adjusted bias vMLB -0.74 -> -0.31, eMLB -0.49 -> -0.09, PPL -0.65 -> -0.05; R2 +.196 / +.060 / +.139). Pitcher rows are identical in all three runs (the trials change hitters only).
Result: items 1 + 2 DO NOT pass the gate in PPL's existing section on the shift-adjusted numbers, and item 1 alone fails eMLB and PPL. The PPL cause is the regulars: hitters with 450+ PA the year before play 4.06 WAR per 600 PA against a priced 3.19 (items 1 + 2; rate part +0.84, usage +0.34 of a +1.18 WAR gap), where the survivor table had them at 4.09 (gap +0.41). After the 1953 level shift (+0.37 per 600 PA, about +0.36 WAR at their usage) the regulars still out-produce the chain by about +0.8 WAR. The chain is exact on the anchor seasons (PPL 2.43 against 2.48 realized) but PPL's established regulars out-hit the tool-based projection; the retired table had absorbed that selection effect (a regression on the survivors).
Anchor reproduction on the fixed data (hitters; vMLB / eMLB / PPL; golden copies, anchor season 2034 / 2033 / 1954, then the as-of copies in brackets): realized WAR 1.94 / 1.99 / 2.48 (2.04 / 2.00 / 2.71); chain at the single-season anchor 1.79 / 1.79 / 2.07 (1.69 / 1.69 / 2.82); the step into `tool_war` (the table) +0.62 / +0.95 / +1.13 (+0.96 / +1.27 / +0.76); the table predicts +0.17 / +0.35 / +0.22 above its own population (a lag: calibrate fits it on the previous run's composites). Items 1 + 2: chain 1.92 / 1.95 / 2.43 (1.87 / 2.20 / 2.31, as-of), the step into `tool_war` +0.01 / +0.03 / +0.01 (+0.01 / +0.02 / +0.02). Pitchers: unchanged by the trials.
FV (golden-i5 -> items 1 + 2; item 1 alone changes no FV): hitters FV >= 50 / 55 / 60: vMLB 93 / 20 / 1 -> 116 / 24 / 2, eMLB 22 / 7 / 1 -> 35 / 8 / 2, PPL 127 / 13 / 0 -> 225 / 34 / 2; FV changes for 123 / 203 / 757 hitters; ceiling-65+ cohort mean fv_continuous 49.60 -> 49.79 (n 19), 46.59 -> 47.38 (n 36), 48.21 -> 49.57 (n 65). Pitchers: FV unchanged; the peak WAR of floor-level pitcher prospects moves in 66 / 118 / 225 rows (the hitters' sub-40 bottom anchor).
Prospect rank correlations (FV and surplus, against the current build): no row falls more than .012 (items 1 + 2) or .006 (item 1); rule holds.
Arbitration at projected WAR, hitters: vMLB 0.97x -> 0.84x (item 1) / 0.86x (1 + 2); eMLB 1.30x -> 1.02x / 1.08x; vMLB starters 1.15x, eMLB starters 0.98x unchanged. Hitter : pitcher prospect surplus at FV 45 / 50 / 55: vMLB 0.86 / 0.96 / 1.06 -> 0.82 / 0.94 / 1.05 -> 0.82 / 0.89 / 1.05; eMLB 0.89 / 0.88 / 0.83 -> 0.86 / 0.88 / 0.82 -> 0.89 / 0.86 / 0.77; PPL 1.09 / 0.84 / 0.71 -> 1.07 / 0.83 / 0.71 -> 0.95 / 0.77 / 0.71. V-5 hitters $M at $8M per WAR FV 45 / 50 / 55 (pitchers 24.8 / 51.7 / 69.0 vMLB, 25.2 / 47.0 / 89.5 eMLB; FanGraphs 14.5 / 45 / 55 and 9.5 / - / 45): vMLB 21.2 / 49.7 / 73.4 -> 20.3 / 48.5 / 72.3 -> 21.2 / 51.2 / 75.3; eMLB 22.5 / 41.6 / 74.5 -> 21.8 / 41.2 / 73.3 -> 25.1 / 45.0 / 77.6. Pitcher share of prospect surplus: vMLB 15.9 % -> 16.5 / 15.8 % (MLB WAR 42.8 %), eMLB 40.5 -> 41.4 / 36.5 % (42.7 %), PPL 41.7 -> 42.2 / 35.7 % (45.5 %).
Spot checks, surplus $M (golden-i5 -> item 1 -> items 1 + 2): Griffin 55.6 -> 55.6 -> 58.0, French 46.2 -> 43.3 -> 47.6, Curry 139.0 -> 139.0 -> 142.5, Nance 104.6 -> 104.6 -> 107.8, Read 114.9 -> 109.6 -> 113.3, Rosner 120.7 -> 116.1 -> 128.8, Dunn 101.4 -> 76.4 -> 80.5 (peak WAR 2.18 -> 1.68 -> 1.76), Wimberly and Cardenas 91.8 unchanged.
Tier usage (items 1 + 2, `hitter_tier_new13.md`): the existing-section gap splits rate -0.06 / -0.04 / +0.69 and usage -0.22 / -0.18 / -0.21 (vMLB / eMLB / PPL); regulars (prior PA 450+) play 0.98 / 1.02 / 1.13 of the basis with rate -0.22 / -0.17 / +0.84; 250-449 plays .79 / .77 / .69 (zero-season section .57 / .71 / .59), under 250 plays .68 / .50 / .70 (.12 / .11 / .16), their gap is usage. Expected PA by tier waits for the mapping decision, as instructed.
Positional residuals (items 1 + 2 chain, `golden-i5-t12/positional.md`; realized minus chain WAR; seasonal noise in brackets): raw candidates C and SS (same sign in all three leagues, above the noise in each: C -0.35 / -0.84 / -0.38, SS -0.22 / -0.34 / -1.22); relative to the league's own overall mean (-0.05 / -0.14 / -0.19, the anchor's level) only SS holds (-0.17 (.15) / -0.19 (.14) / -1.03 (.35)); C is -0.29 / -0.69 / -0.19 (PPL inside its .22 noise). On the current build's chain neither holds raw (the chain level differs). COF is positive everywhere (+0.24 / +0.46 / +0.60) but inside the noise in eMLB (.55); 1B is +0.49 / +0.82 (PPL n 14). The Session 103 catcher change (+1.2 -> +0.70) was reverted once the centre double-count was found; this residual is measured with `global_center_mode`, so it is free of that double count.

## 3t. Star calibration check, Phase 4 item 7 (Session 122, report only; `scripts/research/star_check.py`, `golden-i5/star_check.md`)

Rule set before running: a true-talent star is qualified in t with at least two qualified seasons in t-2..t and mean WAR >= 4.2 (hitters 300+ PA, pitchers 100+ IP); pass = expected stars in the pool within +-30 % of first-time inflow x through-pool share x H, H = 8 seasons; each prospect placed `lead` = max(1, median age at first star - age) seasons ahead.
The league (stock / stay / first-time stars per season; vMLB, eMLB, PPL): hitters 28.8 / 52.3 / 22.3 stars per season, stay 3.1 / 5.7 / 4.6 seasons, inflow 7.2 / 9.1 / 6.5 per season; pitchers 7.9 / 9.5 / 15.5, 2.4 / 3.2 / 5.7 seasons, 3.1 / 3.3 / 3.9 per season (replacement S x (1 - h) 9.4 / 9.2 / 4.9 and 3.2 / 3.0 / 2.7 agrees with the observed inflow). Median age at first star 24 (hitters), 25-26 (pitchers). Through the pool (debut at 25 or younger, inside the history): 0.95 / 0.99 / 0.99 of the hitters and 0.92 / 1.00 / 0.98 of the pitchers; this measure is weak (nearly every MLB debut is at 25 or younger) and says only that stars are not late external arrivals.
Expected stars in the pool within H = 8 against the need (inflow x share x 8): current build vMLB hitters 1.06 against 55.0 (ratio .02), pitchers 0.47 against 23.1 (.02); eMLB hitters 2.27 against 71.9 (.03), pitchers 1.00 against 26.5 (.04); PPL hitters 6.66 against 51.1 (.13), pitchers 9.78 against 30.4 (.32). All FAIL; the whole pool (any horizon) expects 1.44 / 2.29 / 9.33 hitter and 0.74 / 1.14 / 15.33 pitcher stars. Items 1 + 2 move the hitters' expected stars (within H) to 1.25 / 2.86 / 10.89 (+18 %, +26 %, +64 %; ratios .02 / .04 / .21), pitchers unchanged, item 1 alone nothing. Pooling moves the pool toward the measured inflow, but by a fraction of the gap: the hitters' need is 52 / 32 / 7.7 times the pool's expectation (vMLB / eMLB / PPL) on the current build and 44 / 25 / 4.7 times with items 1 + 2, and the pitchers' (unchanged) 49 / 26 / 3.1. The +25-77 % in FV >= 50 counts buys +18-64 % expected stars. The top tail is too thin in absolute terms; neither option closes it.

## 4. Decisions made in the planning session (short index; full text in design.md §5 / architecture.md §7)

- D1 per-league learning once per season, `w = S/(S+2)`, S = distinct seasons; D2 no OOTP settings by default
  (experimental collapsed fields, markers only); D3 (revised twice) every league learns, engine-switch cycles and
  >180-day gaps excluded, no frame, prior from vMLB + PPL; D4 ceiling cuts are real erosion; D5 Phase 1 fix released
  alone (v1.25.1), the rest ships together; D6 spot checks TB (vMLB), CHC (PPL), ANA (eMLB) + 10 biggest movers;
  D7 17+ caps stash reviewed and dropped in Phase 3; D8 PAC → measured symmetric performance modifier; D9 FV = expected
  peak WAR on the role ladder (median and realized-value ladder tested and rejected).
- **Session 122 planning-session decisions (after pitcher evaluation):**
  - Phase 4 order: checkpoint scorecard → top-end value check → hitter arbitration fit → item 5 (MLB-history bug) → re-runs → star check → mapping or item 8. The live-data preview showed `main` badly inflated (PPL 14 % of hitter prospects FV 50+), so the middle-tier deflation, measured rates and pitcher spine are kept.
  - Top end: development speed, a star premium in contracts, arbitration share and `sat_top` were each tested and do not explain the Griffin / French gap; `sat_top` fitted top-only (`a1324f4`); busts count as replacement in FV (`503f956`) with ranking key `(fv_continuous, peak_war)`; the remaining gap is a display matter (If it works, Star %, "50+").
  - One arbitration reader through `evaluation.service`; hitters and pitchers on per-league contract fits with Duan smearing; usage factor on hitters only (pitchers u = 1 on the evidence).
  - Hitter tool_war goes through the anchor chain, not the survivor `COMPOSITE_TO_WAR` table (retirement approved in principle; build held behind the star diagnostic).
  - Development drivers (planning screen, tasks.md diagnostics item): larger gaps do not close faster; higher potentials are cut more; prior-season playing time, young-for-level and hitter work ethic are candidates for the held-out V1 test.
  - Davis vs Nance: real-world lists rank Nance first; the model's linear WAR value is kept neutral, and the upside preference lives in the outcome-presentation risk-appetite toggle (expected value default, upside-weighted on request) plus an If it works that never reads below FV. Catcher defense does not develop in the model; fielding history now stored on `main` too so it can be measured.
  - Gorski exposed item 5; with it fixed, the pool still expects ~1–3 % of the stars the league needs (vMLB / eMLB), so the top-tail calibration is the open model question.
- A1 store every displayed player (foreign / out-of-org: "Not evaluated" note); A2 store the per-year value path,
  what-ifs recompute through `evaluate(..., Overrides)`; A3 order 1 → R → 2 → 3; A4 ratchet allow-list (now 0);
  A5 rule 6 narrowed (views allowed; base table via store; dates via store; writes only from the batch).

## 5. Open items not yet in a phase task (tracked here and in tasks.md / docs/task_list.md)

| Item | Where tracked | Note |
|---|---|---|
| Graduation cliff: surplus drops when stat confidence crosses 0.1 (switch to the composite-based projection) | tasks.md Phase 4 | Make it continuous |
| Aging tables start at 27, development ends at 25 (hitters) | docs/task_list.md | Calibrate aging from data, own scoped task |
| eMLB tiers run low while it is prior-only | tasks.md Phase 4 | Re-check after eMLB's first clean quiet-period season; do not tune |
| Risk labels read riskier at 23+ after Phase 3 (scale ×2) | tasks.md Phase 5 | Retired for hitters in Phase 5; pitchers once pitcher odds move |
| Comps panel lost on 3 vMLB / 12 PPL pages after the scale fix | docs/task_list.md | Express the match tolerance in grade points |
| Pending contract extensions not valued | docs/task_list.md | Fold into the contract projection |
| Changeup slow-development display | outcome-presentation tasks | From pitcher Phase A |
| Sub-40 ladder non-monotone below the league floor (FV 20 at `sat_bot`, FV 25 at −1.2 WAR) | tasks.md Phase 4 | Fix `fv_from_peak_war` / `peak_war_from_fv` for both player types; remove the pitcher FV-20 clamp (pitcher-evaluation step 4) |
| Hitter arbitration fit (release-blocking): the hitter curve pays 1.44× (vMLB) / 2.31× (eMLB) the awarded salaries | tasks.md Phase 4 | Pitchers use the per-league contract fit since pitcher step 7 review C; hitters must move before release (one surplus model) |
| D8 for hitters must pass a held-out pinball test before it replaces PAC | tasks.md Phase 4 | The pitcher modifier failed it and is held (pitcher spec §5.3); the same V-D1 test (β fitted on the other league, pinball loss over P10 / P50 / P90, bias by residual group) gates the hitter modifier |
| Selection growth: prospects with a qualifying MiLB line grow more than the rows' mean regardless of results | tasks.md Phase 4 | Pitchers +.07 to +.16 a year in vMLB (pitcher spec §2.6 item 14); check hitters, not modelled |
| PAC and the stat risk modifier are inert (no code writes `MILB_LEVEL_DISCOUNTS`) | tasks.md Phase 4 | Remove the path after an `eval_baseline` no-op check; D8 becomes "add a performance modifier or not" (pitcher spec §2.6 item 17) |
| Top-tail star calibration (pool expects ~1–3 % of needed stars in vMLB / eMLB) | tasks.md Phase 4 items 7–8 | Star-chain diagnostic decides mapping fix vs measured potential raises |
| Items 1 / 1 + 2 (retire hitter `COMPOSITE_TO_WAR`, pooled anchor) held | tasks.md Phase 4, STATUS §3s | Fail the shift-adjusted gate in PPL (and eMLB for item 1 alone); decide after the star diagnostic |
| SS positional over-credit (C relative-to-league inside noise in PPL) | STATUS §3s | Test SS alone after the mapping decision; Session 103's catcher change was reverted once the centre double-count was found |
| Expected PA by prior-PA tier (replaces the flat hitter usage factor) | STATUS §3n / §3s | After the mapping decision |
| If it works below FV for two-humped distributions (Serrano 47.2 vs 44.7) | outcome-presentation tasks | Redefine as an upper outcome, never below FV |
| V-5 and expected playing time | tasks.md Phase 4 (release-blocking, after the hitter arbitration fit) | Pitcher prospects run high vs FanGraphs relative to hitters; re-measure, include zero / injured seasons, hitter V-5 beside pitcher V-5; do not tune |

## 6. `main` state (released code)

- v1.25.1 released (Phase 1 sub-40 fix). `main` has **4 unpushed fix commits** after it, intended for the next release
  (Thomas chose "patch on main, ship with the next release"): `408bf2e` player card NameError + fallback surplus,
  `5f4557c` docs, `12a8d76` trade-calculator what-if crash + draft-detail bucket (`utils.positions.bucket_for_ratings_row`),
  `58031ea` docs, and **`f38bd0c` fv_calc named-column insert** (the live DBs hold a 25-column `player_evaluation`
  from pre-rebase branch code, so `main`'s next refresh failed at fv_calc; verified on a copy of live vMLB). The
  live apps therefore still show pre-rebase branch values until the next refresh. Optional: ship as v1.25.2 before
  the model release; `f38bd0c` makes that worthwhile for anyone who ran a pre-release build.
- **`39e03c9` (local, Thomas pushes):** the item-5 fix on `main` (`mlb_*` views keep affiliates' MLB history via the
  `affiliate_leagues` table; Gorski- and NPB-shaped tests) plus the fielding-history storage port (`ratings_history`
  fielding columns, nothing reads them), so live leagues start accumulating defensive history.
- **`a605d59` (local branch `fix/snapshot-deltas-text` on `39e03c9`; reaches `main` only through the release flow
  with the other unpushed `main` commits, §5j):** the
  player page's development deltas skip text rating columns. The text `prone` column raised in `compute_snapshot_deltas`
  and the page showed no "since last update" line or tool changes in any league that stores it (every vMLB player).
  The branch carries the same fix inside the timeline-epoch commit `e8b4a5e`.
- **Spring caches keyed by `id(conn)` on main** (`web/offseason_queries.py`: calibration, staff innings, league-mean
  WAR): Thomas patches them on `main` separately. The branch keys them by league and evaluation date (`a250ee6`).
- **The MiLB panel is blank in every league on main** (its season weights read `MILB_LEVEL_DISCOUNTS`, never written).
  Left as is on `main`; the branch's rebuilt panel (performance vs ratings, no discount table, `276e7d8`) ships with the
  release.
- At release the branch is rebased on `main`; conflicts in the paths Phase R rewrote resolve in favor of the branch,
  which already keeps the fixed behavior (consistency and regression tests cover it).

## 7. Working rules that apply to every session

- Never tune toward the backtest or tier counts; backtest is a guardrail, report floor-only beside it.
- vMLB and PPL are primary for development evidence; eMLB (CCP boosts, re-rates, a 2033 engine switch) is reference only.
- Engine switches (signature: league-wide pitcher stuff drop ~5) are regime breaks, never development.
- Every commit passes the suite on its own; no push; Thomas approves releases.
- Gates: `eval_baseline` byte-identical where the step is behavior-preserving; page harness diffs reported by population.
- Never start the app or run app-importing tests against live data; worktree tests are isolated
  (`test_install_bootstrap` fails in a worktree by design).

## 3u. Star chain diagnostic, A and B (Session 122, report only; `golden-i5/star_chain_diagnostic_<lg>.md`, `star_path.md`, `star_lead.md`)

Part A, hitter stars (mean qualified WAR >= 4.2 over the last three seasons), current ratings through the anchor chain. Values are WAR per qualified season.

| | vMLB | eMLB | PPL |
|---|---|---|---|
| Stars (n) | 17 | 44 | 23 |
| Realized | 5.03 | 6.44 | 5.24 |
| Chain, saturated / unsaturated | 3.07 / 3.28 | 5.05 / 5.47 | 4.70 / 5.10 |
| Stored tool_war / peak_war | 4.40 / 4.58 | 6.23 / 6.13 | 4.89 / 4.96 |
| Stars the chain puts >= 4.2 (sat) | 3 | 34 | 17 |
| Held-out stars (t-3..t-1 scored on t): chain gap, sat | -0.49 | -0.82 | -0.34 |
| Whole-population slope, sat / unsat | 0.88 / 0.79 | 1.09 / 0.98 | 0.96 / 0.84 |
| Top-band slope (chain >= 3), sat / unsat | 1.21 / 0.91 | 1.56 / 1.18 | 1.38 / 0.98 |

The in-cohort gap is inflated by selection on realized WAR; the held-out gap is the fair one. Top-band slopes above 1 come from `saturate_war`. The positional component is overstated (realized-on-tool coefficient 0.24 / 0.42 / 0.54). PPL regulars (450+ PA): realized 3.92, chain 3.03; the chain is calibrated for all PPL hitters (+0.01), so the regular-tier gap is selection on usage, and the table (+1.0 over chain) fit it by accident. Pitchers: held-out SP spine gap -0.98 / -0.96 / -2.98 (PPL driven by innings: aces throw more than the role mean).

Part B: no star was in the prospect pool or non-MLB and <= 25 at the as-of date in vMLB or eMLB (young stars were MLB-level and unscored). PPL had 2 hitter and 4 pitcher stars in the pool (FV about 60, Star % 44-50). ratings_history is only 1.7-2.6 years deep, so potential raises over a star-making horizon cannot be measured. `star_lead_check`: 36-57% of first-time hitter stars are pool-eligible one season before, 80-88% three seasons before.

Rule applied: clause 1 triggers literally on the star cohort, 1 of 3 leagues on held-out; clause 2 triggers on top-band slope in all three, not on the whole population. Next step by the rule: top-end mapping fix (`saturate_war` top, positional component), then item 7 and the PPL gate. Caveat: the compression is 0.2-0.8 WAR and cannot explain a 5-50x star shortfall.

## 3v. Star diagnostic follow-up: saturate_war override, positional reconciliation, SP innings, redefined star check (Session 122, report only)

Reports: `golden-i5/positional_reconcile_<lg>.md`, `sp_innings_quality.md`, `star_check_pool.md`; the §3u inputs are `star_chain_diagnostic_<lg>.md`, `star_path.md`, `star_lead.md`. Full suite on the branch with these scripts and docs: 1524 passed, 1 skipped in both orders; architecture test, mypy and `check_docs --strict` pass.

**Override of the §3u rule outcome (Thomas).** The pre-set rule fired on the top-band slope (chain >= 3.0: saturated 1.21 / 1.56 / 1.38). `saturate_war` stays unchanged. The slope groups on the chain's own prediction against the realized outcome, and the band calibration in the same report is the cleaner test: realized - chain at chain >= 4 is +0.05 (vMLB) and -0.11 (PPL); without the bend the chain would over-predict by 0.36 and 0.47. eMLB (+0.56) is reference only. The vMLB top slope of 1.21 has a standard error of 0.32. The rule was flawed because it used a slope, which is sensitive to selection and to the few points at the top, instead of the band calibration. Future rules of this kind use the band calibration.

### Report A: positional reconciliation (hitters, anchor season, PA >= 300)

| league | (a) positional coefficient (se) | (b) with position fixed effects: slope of bucket intercepts on credited runs (se), 95 % CI | (c) fielding + positional as one term (se) | corr(fielding, positional) |
|---|---|---|---|---|
| vMLB | 0.24 (0.12) | 0.31 (0.09), 0.09 to 0.53 | 0.61 (0.08) | +0.45 |
| eMLB | 0.43 (0.12) | 0.46 (0.14), 0.09 to 0.84 | 0.76 (0.07) | +0.45 |
| PPL | 0.53 (0.19) | 0.51 (0.30), -0.27 to 1.29 | 0.57 (0.09) | +0.33 |

The positional runs are a constant per bucket, so with fixed effects the term is not separately estimable; the identified quantity is the slope of the 7 bucket intercepts on the credited positional runs (5 df). Matched-composite residual (realized season WAR minus the position-blind composite line, WAR; t in brackets): C -0.52 (-2.7) / -0.28 (-1.5) / -0.28 (-1.9) and SS +0.06 / +0.01 / -0.40 (-1.6) for vMLB / eMLB / PPL; 2B -0.32 / -0.33 / -0.16; CF +0.36 / +0.13 / +0.90; 1B +0.28 / +0.20 / -0.18. Band calibration (realized - chain, WAR): C all -0.81 (se .19) / -0.56 (.22) / -0.57 (.21), SS all -0.17 (.20) / -0.26 (.15) / -0.96 (.26); the over-prediction sits in the middle band for both positions (C 1.5-3: -1.34 / -1.12 / n 6 -0.30; SS 1.5-3: -0.97 / -0.37 / -1.93).

Audit: positional runs enter the chain once (bat + baserunning + fielding + positional, exact to 1e-9), the anchor fit once (same total, but built at 9.5 runs per win while the chain uses the fitted 9.80 / 9.24 / 9.90, a +3.1 % / -2.7 % / +4.2 % scale difference), the composite map once (`pos_pts`, own runs removed before the global centre). OOTP WAR holds one adjustment. No double credit found. The regression slope of realized runs on the tool total is 0.79 / 0.98 / 0.86, so the spread-matching rule over-scales runs to WAR in vMLB and PPL.

**Rule outcome (set before running): no positional change.** (a) fails: the fixed-effects slope is below 0.7 with a CI excluding 1.0 in vMLB (0.31) but not in PPL (0.51, CI -0.27 to 1.29, 5-39 hitters per bucket). (b) is partial: C is over-credited with the same sign in all three leagues, SS only in PPL. The shortfall is in fielding + positional combined (0.57-0.76 in all three), which the data cannot split between the two terms.

### Report B: starting-pitcher innings against quality

| league | SP seasons | innings on per-9 quality: slope (se), R2 | one SD of quality moves innings by | quintile 1 to 5 innings | quadratic term |
|---|---|---|---|---|---|
| vMLB | 308 (2 seasons) | 231 (42), 0.09 | 12 | 134 / 157 / 163 / 153 / 172 | concave |
| eMLB | 166 (1 season) | 196 (38), 0.14 | 12 | 143 / 149 / 160 / 175 / 178 | concave |
| PPL | 159 (2 seasons) | 787 (76), 0.41 | 47 | 134 / 163 / 182 / 218 / 270 | concave, mild |

Candidate fitted together on the training seasons (grid c 0.5-2.0, b -10..200), scored on the held-out population (spine refitted without the target season, SP of T-1 with GS >= 10, target IP >= 30):

| league | target season(s) | n | fitted c, b | MAE current -> candidate | star gap (pred - realized) current -> candidate | worst band shift in |bias| |
|---|---|---|---|---|---|---|
| vMLB | 2034 | 128 | 1.20, 50 | 1.266 -> 1.258 (-0.008) | -1.14 -> -0.93 | +0.93 (band 3-4) |
| PPL | 1955 | 72 | 1.60, 200 | 1.778 -> 1.542 (-0.235) | -3.10 -> -1.93 | 0.00 |
| eMLB | none (one snapshot season) | - | - | not testable | - | - |

At target IP >= 100: vMLB 1.155 -> 1.152 (+0.27 worst band), PPL 1.732 -> 1.512 (+0.20). The data ask for a wider per-9 spread (c > 1), not a narrower one, in the same-season fit; the innings slope is a PPL effect (47 innings per SD against 12).

**Rule outcome: not passed.** vMLB shows no improvement (MAE -0.008, within noise for one target season of 128 pitchers) and a band moves by 0.93 at IP >= 30; eMLB cannot be tested on this history. PPL improves. The held-out test has one target season per league, each trained on one other season.

### Report C: redefined star check (guardrail)

Star definition unchanged from item 7 (mean WAR of the qualified seasons in t-2..t >= 4.2, >= 2 qualified, qualified in t; hitters 300+ PA, pitchers 100+ IP). Check pool = prospect pool (stat confidence < .5, FV graded, age <= 25) plus young MLB (MLB level, age <= 25, no stored Star %, not already a star of the history). Star % of a young MLB hitter: his outcome distribution rebuilt from the stored inputs with the Beta mean set so the mean peak WAR equals `peak_war`; young MLB starter: 1 if `peak_war` >= 4.2. T(K) = first-time stars per season x sum_{k<=K} s_k, s_k from the check pool (age <= 25 at f-k).

| league | type | first-time stars / season | T(3) / T(4) / T(5) | expected: prospects / young MLB / both | ratio both vs T(3) / T(4) / T(5) | old check ratio |
|---|---|---|---|---|---|---|
| vMLB | hitters | 7.2 | 19.0 / 25.7 / 32.6 | 1.44 / 4.76 / 6.20 | 0.33 / 0.24 / 0.19 | 0.02 |
| vMLB | starters | 3.1 | 7.0 / 9.9 / 12.8 | 0.74 / 0.00 / 0.74 | 0.11 / 0.07 / 0.06 | 0.02 |
| eMLB | hitters | 9.1 | 25.6 / 34.6 / 43.6 | 2.29 / 6.11 / 8.40 | 0.33 / 0.24 / 0.19 | 0.03 |
| eMLB | starters | 3.3 | 7.9 / 11.1 / 14.4 | 1.14 / 0.00 / 1.14 | 0.14 / 0.10 / 0.08 | 0.04 |
| PPL | hitters | 6.5 | 16.3 / 22.8 / 29.3 | 9.33 / 6.75 / 16.08 | 0.98 / 0.71 / 0.55 | 0.13 |
| PPL | starters | 3.9 | 10.4 / 14.2 / 17.9 | 15.33 / 0.00 / 15.33 | 1.48 / 1.08 / 0.85 | 0.32 |

The expected stars are the whole Star % of the pool (not limited to K seasons), so the ratios against T(K) slightly favor the pool. In vMLB and eMLB the ratio is still 0.06-0.33; PPL is near 1 for hitters at K = 3 and above 1 for starters. s_k of the new pool is 0.65-0.97 for k = 1..5 in every league and type (old pool 0.32-0.93). The old check's ratio (pool within H = 8 against inflow x through-pool share x 8) is shown for comparison.

## 3w. Catchers (Report D) and corrected star-check gate (Report E) (Session 122, report only)

Reports: `golden-i5/catcher_report_<lg>.md`, `star_check_gate.md` (scripts `catcher_report.py`, `catcher_steps.py`, `star_check_gate.py`). Nothing built; no constants changed.

**Records from the review of 9ccff25.**
- Report A condition (a) could not be measured. With position fixed effects the positional term is collinear with the bucket dummies (it is a constant per bucket), so its 5-degree-of-freedom CI tells us nothing. The flaw was in the rule, not the data. The identifiable finding: fielding + positional combined is overstated (0.61 +/- .08 vMLB, 0.76 +/- .07 eMLB, 0.57 +/- .09 PPL). Catchers are over-predicted in all three leagues (C band -0.81 / -0.56 / -0.57 per qualified season).
- Innings term held until each league has at least 2 target seasons. Any future innings term is a per-league fit: PPL's quintile range of 134 -> 270 IP looks era-specific (vMLB 134 -> 172, eMLB 143 -> 178).

### Report D, step 1: workload

| league | C PA per season (others) | C games started (others) | C band gap per qualified season, all C (se, t) | per 600 PA | per 162 games | other buckets per 600 PA |
|---|---|---|---|---|---|---|
| vMLB | 448 (550) | 111 (128) | -0.81 (.19, -4.3) | -0.40 (.26, -1.5) | -0.25 (.29, -0.9) | +0.13 (.09) |
| eMLB | 473 (543) | 113 (126) | -0.56 (.22, -2.6) | -0.05 (.26, -0.2) | +0.33 (.32, +1.0) | -0.07 (.09) |
| PPL | 447 (531) | 105 (121) | -0.57 (.21, -2.7) | +0.01 (.26, +0.0) | +0.12 (.26, +0.5) | 0.00 (.14) |

Neither the chain nor the stored path is position-aware: the chain prices every hitter at 600 PA of bat with full-season baserunning, fielding (the catcher curve is scaled to 162 games) and positional credit; the stored path multiplies realized year WAR by one hitter usage factor. Rule (C miss per 600 PA below 0.3 in both vMLB and PPL): PPL passes (+0.01); vMLB is -0.40 and fails by the point estimate, although its se is 0.26 (not distinguishable from 0 or from -0.3) and its per-162-game miss is -0.25. By the literal rule the miss survives step 1 and steps 2-4 were run. Most of the per-season miss (-0.81 / -0.56 / -0.57) is workload; a position-aware expected PA would remove it from the value path.

### Report D, step 2: OOTP's implied positional runs (realized runs on observed bat, UBR and fielding + position dummies; relative to the weighted mean, runs, se in brackets)

| position | vMLB implied (credited) | PPL implied (credited) | eMLB implied (credited) |
|---|---|---|---|
| C | +3.73 (.71) (+12.40) | +3.86 (.99) (+12.03) | +3.15 (.59) (+11.70) |
| SS | +5.07 (.70) (+7.50) | +5.28 (.95) (+7.08) | +6.66 (.59) (+7.07) |
| 2B | +3.78 (.63) (+3.58) | +3.23 (.94) (+3.12) | +1.49 (.54) (+3.38) |
| 3B | +1.59 (.63) (+2.60) | +1.59 (.90) (+2.13) | +1.97 (.57) (+2.45) |
| CF | +2.72 (.66) (+3.09) | +1.86 (.95) (+2.62) | +3.57 (.59) (+2.92) |
| COF | -3.62 (.40) (-6.21) | -4.27 (.59) (-6.78) | -3.41 (.34) (-5.86) |
| 1B | -6.65 (.59) (-11.11) | -6.41 (.94) (-11.74) | -6.67 (.51) (-10.48) |

Fielding = ZR + framing + arm. With ZR only the implied C is +7.46 / +3.78 / +4.85 runs, still 4.9-8.3 runs below the credit. The implied value of C is +0.34 to +0.39 WAR (+0.38 to +0.76 with ZR only) against +1.20 credited, a gap of -8.2 to -8.7 runs (about -0.85 WAR) in all three leagues, each more than 8 se. 1B (+2.5 to +5.3 runs above the implied) and COF (+2.5 to +3.3) are credited more negative than OOTP's implied value; SS, 2B, 3B and CF are within about 2 runs.

### Report D, step 3: catcher defense composition

| league | realized framing + ZR on the chain's catcher fielding runs (se) | SD realized / chain (runs) | framing / blocking / arm rating coefficients (runs per point) | chain C - other: positional | realized C - other: remainder |
|---|---|---|---|---|---|
| vMLB | 2.11 (.22) | 8.83 / 3.30 | .63 (.13) / .37 (.14) / -.05 (.08) | +14.10 | +4.35 |
| eMLB | 2.26 (.20) | 8.53 / 3.04 | .94 (.18) / .18 (.18) / -.07 (.07) | +11.10 | +4.77 |
| PPL | 1.82 (.31) | 3.94 / 1.53 | .21 (.14) / .17 (.16) / .03 (.06) | +12.27 | +4.64 |

Catcher ratings do not over-convert to fielding runs: the chain's catcher fielding spread is less than half the realized spread (coefficient 1.8-2.3 on the chain; the arm rating carries no runs in the export). The chain's C advantage over other buckets is +11 to +14 runs positional against a realized remainder of +4.4 to +4.8; bat (-11.2 / -6.9 / -0.3 chain vs -11.6 / -9.8 / -0.8 realized) and baserunning agree, and fielding is under-credited (+1.3 vs +2.4 vMLB). Mechanism found: the C positional credit is above OOTP's implied value.

### Report D, step 4: one scale s on fielding + positional (centred on its training mean; fitted on two of three seasons, scored on the third; chain at current ratings; n 838 / 382 / 914)

| league | s (bootstrap se) | MAE before -> after (P50 pinball = MAE/2) | worst all-hitter band shift in the abs gap | C gap before -> after | SS gap before -> after |
|---|---|---|---|---|---|
| vMLB | 0.65 (.06) | 1.179 -> 1.162 (0.589 -> 0.581) | +0.20 | -0.31 -> +0.11 | 0.00 -> +0.43 |
| PPL | 0.50 (.06) | 1.253 -> 1.185 (0.626 -> 0.593) | +0.18 | -0.61 -> -0.36 | -0.86 -> -0.13 |
| eMLB | 0.60 (.05) | 1.256 -> 1.245 | +0.20 | -0.35 -> +0.08 | -0.10 -> +0.25 |

Rule: (a) passes (improves in vMLB and PPL, does not worsen in eMLB); (b) passes on the all-hitter bands (+0.20 / +0.18 / +0.20), but vMLB SS moves from 0.00 to +0.43; (c) fails: the C gap shrinks by 64 % in vMLB and 41 % in PPL (needs half in both). The C remainder is -0.36 in PPL (vMLB +0.11, eMLB +0.08). The scale is a per-season-WAR test, so it also absorbs C's lower workload.

**Proposal (mechanism from D2; not built): lower the C positional credit by about 0.85 WAR, from +1.20 to about +0.35 (+0.35 to +0.7 depending on whether framing counts as OOTP fielding), about -3.4 composite points for catchers. 1B (credit -1.20, implied about -0.7) and COF (-0.70, implied about -0.45) show the same direction; they are listed, not proposed.** Cautions: Session 103 reverted an earlier C recalibration (+0.70) because the catcher over-credit then was the per-position-centre double count; this evidence is independent of the composite (observed components on realized runs, golden-i5 with the centre fix in place), but the same re-check applies. Workload accounts for about 1.8 of the 8 runs (C plays about 15 % fewer games).

### Report E: star-check gate definitions (golden-i5; Star definitions as in the script header)

The item 7 rule already was the 3-season mean (ii); the 9ccff25 table is the (ii) row. (i) is new. Stats history: complete seasons 2018-2034 (vMLB), 2018-2033 (eMLB), 1938-1955 (PPL); the first three are burn-in. The outcome distribution is a peak-talent distribution (Star % = P(peak >= 4.2 WAR)), so (ii) and (iii) are the comparable definitions; (i) counts seasons of noise. Star % was not re-weighted. The censoring filter (three prior non-star or pre-debut seasons) drops 0-3 breakouts per league and type and changes no ratio.

Single-season stars that never become stars under (ii) / (iii): vMLB hitters 45 % / 49 %, starters 60 % / 63 %; eMLB 37 % / 40 %, 58 % / 61 %; PPL 40 % / 49 %, 37 % / 46 %.

Ratio of expected (prospects + young MLB, not already stars) to T(3) / T(4) / T(5), then horizon-matched (pool members whose age lead to the median age at first star is within K seasons):

| league | type | definition | first-time stars / season | T(4) | expected (prospects / young MLB) | ratio vs T(3) / T(4) / T(5) | horizon-matched ratio |
|---|---|---|---|---|---|---|---|
| vMLB | hitters | (i) | 13.8 | 51.6 | 1.44 / 3.00 | 0.12 / 0.09 / 0.07 | 0.08 / 0.07 / 0.06 |
| vMLB | hitters | (ii) | 7.2 | 25.7 | 1.44 / 4.76 | 0.33 / 0.24 / 0.19 | 0.25 / 0.19 / 0.17 |
| vMLB | hitters | (iii) | 6.5 | 23.1 | 1.44 / 4.76 | 0.37 / 0.27 / 0.21 | 0.28 / 0.22 / 0.18 |
| vMLB | starters | (ii) | 3.1 | 9.9 | 0.74 / 0.42 | 0.17 / 0.12 / 0.09 | 0.06 / 0.07 / 0.07 |
| vMLB | starters | (iii) | 2.9 | 8.7 | 0.74 / 0.42 | 0.19 / 0.13 / 0.10 | 0.07 / 0.08 / 0.08 |
| PPL | hitters | (ii) | 6.5 | 22.8 | 9.33 / 6.75 | 0.98 / 0.71 / 0.55 | 0.41 / 0.36 / 0.31 |
| PPL | hitters | (iii) | 5.5 | 19.0 | 9.33 / 7.75 | 1.26 / 0.90 / 0.70 | 0.57 / 0.48 / 0.41 |
| PPL | starters | (ii) | 3.9 | 14.2 | 15.33 / 0.87 | 1.56 / 1.14 / 0.90 | 0.27 / 0.30 / 0.28 |
| PPL | starters | (iii) | 3.5 | 12.1 | 15.33 / 0.56 | 1.79 / 1.31 / 1.03 | 0.28 / 0.32 / 0.31 |
| eMLB (reference) | hitters / starters | (ii) | 9.1 / 3.3 | 34.6 / 11.1 | 2.29 / 6.11; 1.14 / 0.52 | 0.33 / 0.24 / 0.19; 0.21 / 0.15 / 0.12 | 0.29 / 0.22 / 0.19; 0.08 / 0.08 / 0.08 |

Old item 7 ratio (pool within H = 8 against all first-time stars x through-pool share x 8): vMLB 0.02 / 0.02, eMLB 0.03 / 0.04, PPL 0.13 / 0.32 (hitters / starters). Young MLB starters scored with the pitcher outcome distribution (mean pinned to peak_war) expect 2.42 / 3.52 / 2.24 stars (vMLB / eMLB / PPL) against 2.00 / 3.00 / 2.00 from the 0/1 step, before removing players who are already stars. The unmatched expected (whole-pool Star %) counts stars that arrive after K seasons and so favours the model; the matched version uses the age lead, not the stored development timing (neither distribution stores timing).

**Recommended gate for item 8: definition (ii), no censoring filter (it changes nothing; keep it as a reported check), the horizon-matched expected value against T(4), vMLB and PPL as the primary leagues.** (ii) is the item 7 definition (continuity with the old ratio), averages season noise out, and is a talent quantity like Star %. T(4) sits in the middle of the median 2-4 seasons from debut to first star. Current values on that gate: vMLB hitters 0.19, starters 0.07; PPL hitters 0.36, starters 0.30. The gate is a guardrail, not a fit target.

## 3x. Positional table measured from OOTP WAR: Steps 0-1, stopped at the consistency rule (Session 122, report only; `scripts/research/positional_table.py`, `golden-i5/positional_table.md`)

**Decisions recorded (review of d85f266).** The catcher-only cut (-0.85 WAR) is rejected. Report D step 2 showed the whole positional table is steeper than OOTP's own credit (implied / credited: C 0.30, SS 0.70, 1B 0.57, COF 0.61; 2B, 3B, CF within about 2 runs), agreeing across leagues. `POSITIONAL_WAR_ADJUSTMENTS` holds the real-baseball spectrum, not this engine's; the plan is to replace its values with ones measured from OOTP WAR, keeping one structural table across leagues. This supersedes the held C / SS item. Catcher defense is under-spread (realized on chain 2.11 / 2.26 / 1.82); the positional and catcher-fielding fixes go together. Expected PA by tier stays held. Star gate approved: definition (ii), horizon-matched, against T(4), vMLB and PPL primary; a direction check, not a target: item 8 must move the ratio toward 1 in both primary leagues and never above about 1.2, and nothing is fitted to it.

**Why Session 103 found the old table correct (keep this next to any change, so it is not reverted again).** The Session 103 matched-composite test residualized realized WAR on the composite, and the composite already contains the positional credit (`pos_pts`), so a credit that is too steep is partly absorbed by the composite line instead of showing as a residual. It also ran on the pre-item-5 `mlb_*` views, which dropped the MLB history of players assigned to an affiliate (the Gorski bug, fixed in item 5). The observed-components regression (realized WAR on observed bat, baserunning and fielding runs plus position terms) does not pass through the composite and is the direct measure.

### Step 0: basis

Report D step 2's intercepts were per qualified season (mean 506-537 PA by league), centred on the hitter-season-weighted mean. The chain's basis is a full season of 600 PA: `facet_runs.total_runs` adds `positional_adj_runs` (table value x runs per win) to a 600-PA bat total and full-season baserunning and fielding. `POSITIONAL_WAR_ADJUSTMENTS` is centred so the eight fielded positions sum to about 0 (C, 1B, 2B, 3B, SS, CF and COF twice for LF and RF; the current table sums to +0.05); DH sits relative to that zero; SP / RP are not hitter positions. The refit below keeps both: the position terms are multiplied by PA / 600 (so they are per 600 PA, replacement level included, with no common intercept), then centred with the same eight-position weights. Primary position = most innings fielded; DH when the player fielded in fewer than half of his batting games.

### Step 1: measured table (WAR per 600 PA; bootstrap se over players, 200 draws)

Hitter-seasons with 300+ PA, last three complete seasons: vMLB 878 (DH 121), PPL 394 (DH 8), eMLB 930 (DH 126).

| position | current | ZR + framing + arm: pooled (se) | vMLB | PPL | eMLB (ref) | chain-consistent fielding: pooled | vMLB | PPL | ZR only: pooled | vMLB | PPL |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C | +1.20 | +0.71 (.07) | +0.73 | +0.70 | +0.72 | +0.37 (.08) | +0.46 | +0.18 | +1.03 (.10) | +1.21 | +0.70 |
| SS | +0.70 | +0.56 (.07) | +0.55 | +0.58 | +0.58 | +1.03 (.08) | +0.95 | +1.22 | +0.48 (.07) | +0.44 | +0.55 |
| 2B | +0.30 | +0.29 (.06) | +0.30 | +0.27 | +0.19 | +0.44 (.06) | +0.40 | +0.56 | +0.22 (.06) | +0.21 | +0.24 |
| 3B | +0.20 | +0.09 (.05) | +0.12 | +0.04 | +0.06 | +0.37 (.05) | +0.40 | +0.31 | +0.03 (.05) | +0.03 | +0.02 |
| CF | +0.25 | +0.16 (.06) | +0.18 | +0.10 | +0.31 | -0.04 (.06) | +0.00 | -0.13 | +0.07 (.07) | +0.08 | +0.06 |
| COF | -0.70 | -0.51 (.04) | -0.50 | -0.52 | -0.51 | -0.70 (.05) | -0.67 | -0.79 | -0.48 (.05) | -0.51 | -0.45 |
| 1B | -1.20 | -0.80 (.07) | -0.87 | -0.64 | -0.83 | -0.78 (.07) | -0.88 | -0.57 | -0.86 (.08) | -0.95 | -0.67 |
| DH | -1.70 | -1.01 (.07) | -1.05 | -0.10 (n 8) | -0.84 | -1.21 (.08) | -1.26 | -0.09 | -1.04 (.08) | -1.09 | -0.02 |

Consistency rule (vMLB and PPL within 2 pooled se), |vMLB - PPL| / pooled se:

| definition | C | SS | 2B | 3B | CF | COF | 1B | DH | positions failing |
|---|---|---|---|---|---|---|---|---|---|
| ZR + framing + arm | 0.4 | 0.5 | 0.6 | 1.5 | 1.4 | 0.4 | 3.1 | 13.3 | 1B (DH unmeasured in PPL) |
| chain-consistent | 3.5 | 3.5 | 2.7 | 1.7 | 2.2 | 2.6 | 4.1 | 15.1 | six of seven fielded positions |
| ZR only | 5.0 | 1.5 | 0.5 | 0.1 | 0.3 | 1.2 | 3.7 | 13.8 | C, 1B |

Against the se of the difference (sqrt(se_vMLB^2 + se_PPL^2)) instead: ZR + framing + arm 1B 1.7 (all others <= 0.7); chain-consistent C 2.0, 1B 2.3, SS 1.9; ZR only C 3.2, 1B 2.2.

**Rule outcome: stop after Step 1.** Under every definition at least one position disagrees: 1B in all three (vMLB -0.87 to -0.95, PPL -0.57 to -0.67). DH cannot be measured in PPL (8 seasons; no DH in that era) and would keep its current value (-1.70) under the rule; vMLB measures -1.05 to -1.26. The prototype would use ZR + framing + arm: it is the only definition under which C, SS, 2B, 3B, CF and COF agree across leagues, and OOTP's catcher framing runs are a fielding component the chain's catcher curve is fitted on. The chain-consistent definition (ZR - 0.5 x errors, framing for C, arm for OF) moves SS up and C down and disagrees across leagues, which suggests the -0.5 x errors term double-counts errors that ZR already holds (to be checked in Step 2 if approved). Component slopes in the pooled fit: bat 0.89 / 0.93, baserunning 1.45 / 1.24, fielding 0.94 / 0.84 (vMLB / PPL, ZR + framing + arm).

Noted while reading the code, not Step 2 (nothing run or changed): the catcher curve's slope is the OLS slope times a flat `shrink=0.6` (`calibrate_multitool_curve` -> `calibrate_grade_runs_curve`), independent of sample size; the infield and outfield curves use `shrink=0.55`. A flat 0.6 accounts for a factor of 1.67 of the 1.8-2.3 under-spread. The clamp is +/-15 grade points x slope (vMLB +/-9.8 runs, PPL +/-3.6). If this is the cause, it is not catcher-only.

Steps 2-4 not run. No root, copy or patch was made; nothing in `src/` changed.

### 3x, continued: rule correction, the table, Step 2 (stopped at 2b)

**Consistency rule corrected after the data were seen.** The rule compared |vMLB - PPL| with the pooled se, which is about half the se of the difference, so it was about twice as strict as intended. The statistic is now the se of the difference, sqrt(se_vMLB^2 + se_PPL^2); the 2-se bar is unchanged. Under it ZR + framing + arm passes at every position (1B 1.7, others <= 0.7).

**Measured table (WAR per 600 PA, fielding = ZR + framing + arm, pooled vMLB + PPL, eight-position centring), used as measured:** C +0.71, SS +0.56, 2B +0.29, 3B +0.09, CF +0.16, COF -0.51, 1B -0.80, DH -1.05 (vMLB measurement; PPL has 8 DH seasons; eMLB -0.84 reference). SP / RP unchanged. Catcher 162-game scaling of the catcher target stays with the held expected-PA-by-tier item.

**2a. Errors as a separate regressor** (Step 1 regression, fielding = ZR + framing + arm; runs per error; bootstrap se over players):

| league | n | runs per error (se) | z vs 0 | z vs -0.5 |
|---|---|---|---|---|
| vMLB | 878 | +0.05 (.09) | +0.6 | +6.0 |
| PPL | 394 | -0.05 (.07) | -0.8 | +7.0 |
| eMLB (ref) | 930 | +0.11 (.06) | +1.8 | +9.9 |

Rule outcome: within 2 se of 0 in vMLB and PPL, so ZR already contains errors. Decision: drop the `ERROR_RUN x e` term from the infield and outfield targets (`calibrate.py` lines with `ERROR_RUN`), so the targets become ZR (IF), ZR + arm (OF), framing + ZR (C). Not built (Step 2 stopped at 2b).

**2b. Flat shrink: rationale and test.** The flat `shrink` came in with `2efad4a` (v1.12.2, "right-size fielding runs at high grades"): 0.75 -> 0.55 because "defense is the noisiest facet and the tool -> ZR relationship plateaus" (corner-OF ZR flat at about +5 to +7 above OFR 55-65), together with a robust-percentile clamp. `e1f0fa5` (v1.17.0, multi-tool curves) kept 0.55 for IF / OF and set 0.6 for C. The Session 109 changelog notes the raw observed runs-per-grade slope was 2.2-4.4 against a model slope of about half that, and that a further shrink was rejected.

Two findings stop 2b under its rule:
1. **The prior shrink does not cover the slope.** `calibrate_multitool_curve`'s sample-size shrink (`prior_strength`) acts on the tool blend WEIGHTS only. `calibrate_grade_runs_curve` takes `prior_slope` but does not use it in the fit (only `_linear_curve` uses it as a no-curve fallback). The flat `shrink` is the only regularisation of the slope. Setting it to 1.0 leaves raw OLS slopes on samples as thin as n 9-17 (PPL 3B 9, PPL 2B 11, eMLB 2B 12, vMLB 3B / 2B 17).
2. **The plateau is real in part of the data.** Calibration sample, observed runs per 162 games against the curve's grade relative to its centre:

| league | position | n | OLS slope within +/-7.5 grade (se) | OLS slope beyond +/-7.5 (se) | stored slope |
|---|---|---|---|---|---|
| vMLB | C | 78 | 0.80 (.35) | 0.91 (.18) | 0.65 |
| vMLB | SS | 31 | 0.86 (.73) | 1.61 (.57) | 1.55 |
| vMLB | 2B | 24 | 3.05 (.94) | 0.80 (.65) | 1.26 |
| vMLB | 3B | 34 | 0.63 (.24) | -1.02 (1.49) | 0.50 |
| vMLB | CF | 81 | 3.86 (.55) | 0.63 (.39) | 1.67 |
| vMLB | COF | 144 | 1.78 (.20) | 1.39 (.14) | 0.75 |
| PPL | C | 41 | 1.37 (.38) | 0.31 (.08) | 0.24 |
| PPL | CF | 38 | 0.89 (1.19) | 0.46 (.65) | 1.06 |
| PPL | COF | 60 | 2.83 (1.01) | 2.11 (.28) | 1.11 |
| eMLB | C | 88 | 1.31 (.33) | 1.24 (.12) | 0.64 |
| eMLB | COF | 132 | 1.92 (.22) | 0.07 (.25) | 0.85 |

(PPL infield samples are under 20 seasons at 400+ IP.) The slope flattens beyond 7.5 grade points in vMLB 2B / CF, PPL C and eMLB COF / 3B, and not in vMLB C / SS / COF or eMLB C. A flat multiplier lowers the slope inside the range as well, where the stored slope is below the observed one in most cells; the centred clamp (+/-15 grade points) starts beyond where the flattening begins.

**2c. Realized fielding runs per 162 games on the chain's fielding runs, golden-i5 (before; diagnostic only):**

| position | vMLB coef (se), n | PPL coef (se), n | eMLB coef (se), n | population at a clamp bound vMLB / PPL / eMLB |
|---|---|---|---|---|
| C | 1.85 (.18), 78 | 2.50 (.43), 39 | 2.15 (.17), 85 | 5.9 % / 1.9 % / 5.9 % |
| SS | 1.64 (.26), 26 | 2.22 (.26), 15 | 1.71 (.18), 52 | 3.1 % / 6.2 % / 3.8 % |
| 2B | 2.18 (.60), 14 | - (5) | - (5) | 1.0 % / 0.9 % / 1.1 % |
| 3B | 0.56 (.25), 24 | - (2) | 0.72 (1.00), 14 | 0.2 % / 0.8 % / 1.0 % |
| CF | 1.03 (.21), 40 | 0.75 (.60), 20 | 2.05 (.24), 74 | 6.1 % / 16.7 % / 3.6 % |
| COF | 1.99 (.17), 127 | 1.43 (.29), 53 | 1.99 (.24), 74 | 1.7 % / 1.5 % / 2.0 % |

The under-spread is not catcher-only: C, SS, 2B and COF are near 2 in vMLB; 3B is under 1. Steps 2c-after, 3 and 4 not run; no root, copy or patch made.

### 3x, continued: plateau-aware fielding curve and the three-arm prototype (reports `golden-i5/knee_fit.md`, `golden-pos-F/curves.md`, `golden-pos-*/fielding_onchain.md`, `golden-pos-TF/pos_prototype_report.md`; patches `golden-pos-T/prototype_T.patch`, `golden-pos-TF/prototype_TF.patch`)

**Premise correction (Step 2b).** The brief assumed the sample-size prior shrink regularised the fielding slope. It does not: `calibrate_multitool_curve`'s prior shrink (`prior_strength`) acts only on the tool-blend weights, and `calibrate_grade_runs_curve` ignores its `prior_slope` argument in the fit. The flat `shrink` was the slope's only regularisation.

**Decisions (review of ab43013).** Drop the `ERROR_RUN x e` term (targets: ZR for IF, ZR + arm for OF, framing + ZR for C). Replace the flat fielding shrink with a plateau-aware curve and a sample-size slope shrink (F1-F3). Build Arm T as an ablation.

**Mechanism.** Copies built from the `baseline-s112` frozen leagues by the item 1 / 1 + 2 trial mechanism: a code root under `scorecard/` running `pitcher_step4_prepare.py prepare`. An unmodified root (`root_check` -> `golden-i5-chk`) reproduces `golden-i5` exactly (0 rows differ in composite / FV / peak_war, surplus identical, all three leagues). Roots: `root_posT` (table only), `root_posF` (Step F only), `root_posTF` (both). Nothing in this branch's `src/` changed.

**F1. Shared knee** (calibration samples, targets after 2a, runs = a + b x clip(grade - centre, -k, k) per league and position):

| knee | vMLB SSE | PPL SSE | pooled | eMLB (ref) |
|---|---|---|---|---|
| 5 | 14399 | 14953 | 29352 | 19252 |
| 7.5 | 13373 | 11824 | 25198 | 14243 |
| 10 | 13143 | 9660 | 22803 | 12860 |
| 12.5 | 13173 | 9108 | 22281 | 12862 |
| 15 | 13270 | 9324 | 22595 | 12801 |

Pooled best 12.5; vMLB 10, PPL 12.5 (both within one grid step): the rule holds, knee = 12.5. Per position the best knee varies (CF 5, 3B 10, COF 10, SS 12.5, C 15, 2B 15).

**F2-F3. In-band slopes and the plateau clamp** (prototype: `facet_runs.fit_fielding_slope`, `FIELDING_PRIOR_SLOPE_BY_POS`, `FIELDING_CLAMP_GRADE_BAND = 12.5` read only by `centered_clamp` / `calibrate_grade_runs_curve` and so only by the fielding curves; the baserunning curve has no centre and keeps its percentile clamp). Priors (pooled vMLB + PPL in-band slope): C 1.01, SS 2.99, 2B 2.17, 3B 1.12, CF 2.77, COF 1.61 runs per grade point.

**F4. Curves before -> after (golden-i5 -> F):**

| league | position | slope | w own (n in band) | clamp, runs | population at a clamp bound | realized-on-chain coefficient (se) |
|---|---|---|---|---|---|---|
| vMLB | C | 0.65 -> 1.17 | .45 (33) | 9.8 -> 14.6 | 5.9 % -> 12.6 % | 1.85 (.18) -> 1.17 (.12) |
| vMLB | SS | 1.55 -> 2.94 | .27 (15) | 23.3 -> 36.8 | 3.1 % -> 11.0 % | 1.64 (.26) -> 0.95 (.15) |
| vMLB | 2B | 1.26 -> 2.19 | .30 (17) | 18.8 -> 27.3 | 1.0 % -> 3.7 % | 2.18 (.60) -> 1.25 (.34) |
| vMLB | 3B | 0.50 -> 1.05 | .30 (17) | 7.4 -> 13.2 | 0.2 % -> 2.5 % | 0.56 (.25) -> 0.33 (.14) |
| vMLB | CF | 1.67 -> 3.30 | .55 (48) | 25.0 -> 41.2 | 6.1 % -> 12.2 % | 1.03 (.21) -> 0.66 (.12) |
| vMLB | COF | 0.75 -> 1.53 | .70 (93) | 11.3 -> 19.1 | 1.7 % -> 4.5 % | 1.99 (.17) -> 0.97 (.08) |
| PPL | C | 0.24 -> 0.85 | .30 (17) | 3.6 -> 10.6 | 1.9 % -> 6.2 % | 2.50 (.43) -> 0.85 (.14) |
| PPL | SS | 2.00 -> 3.69 | .18 (9) | 30.0 -> 46.1 | 6.2 % -> 13.7 % | 2.22 (.26) -> 1.56 (.15) |
| PPL | CF | 1.06 -> 2.59 | .39 (26) | 15.8 -> 32.4 | 16.7 % -> 25.5 % | 0.75 (.60) -> 0.48 (.32) |
| PPL | COF | 1.11 -> 1.73 | .49 (38) | 16.6 -> 21.7 | 1.5 % -> 3.6 % | 1.43 (.29) -> 0.95 (.19) |
| eMLB | C / SS / CF / COF | 0.64 / 1.35 / 1.18 / 0.85 -> 1.04 / 3.01 / 2.50 / 1.77 | | | | 2.15 / 1.71 / 2.05 / 1.99 -> 1.42 / 0.87 / 1.10 / 1.02 |

The elite-glove cap moves by more than 5 runs at 16 of 18 position-league cells (largest: eMLB 2B +18.2, eMLB SS +17.4, PPL CF +16.6, vMLB CF +16.2, PPL SS +16.1); C moves +4.8 (vMLB), +7.0 (PPL), +3.4 (eMLB). The clamp binds on 2.5-25.5 % of the population (PPL CF 25.5 %).

### Step 4: golden-i5 vs T vs F vs TF

Population error, chain WAR at current ratings against realized WAR, hitter-seasons 300+ PA. Season t-2 is outside calibrate's windows (anchor on t, curves on t-1..t); the positional table was measured on t-2..t, so t-2 is held out of the per-league calibration but not of the table. A season-by-season refit of calibrate was not run.

| league | season | n | MAE i5 | T | F | TF |
|---|---|---|---|---|---|---|
| vMLB | 2032 (held out) | 266 | 1.307 | 1.295 | 1.333 | 1.313 |
| vMLB | 2032-34 | 838 | 1.179 | 1.155 | 1.223 | 1.184 |
| PPL | 1953 (held out) | 119 | 1.363 | 1.312 | 1.468 | 1.404 |
| PPL | 1953-55 | 382 | 1.253 | 1.210 | 1.361 | 1.308 |
| eMLB | 2031 (held out) | 292 | 1.581 | 1.545 | 1.766 | 1.734 |
| eMLB | 2031-33 | 914 | 1.256 | 1.225 | 1.380 | 1.345 |

Anchor (runs per win / replacement runs; sat_mid and sat_top unchanged): vMLB 9.80 / 14.0 -> T 9.68 / 13.5, F 10.73 / 12.1, TF 10.51 / 11.3; PPL 9.90 / 10.2 -> 9.86 / 10.1, 11.24 / 7.7, 11.08 / 7.3; eMLB 9.24 / 12.1 -> 8.93 / 11.3, 10.36 / 8.1, 10.01 / 7.2.

Rule inputs (per-position bands < 1.5 / 1.5-3 / >= 3 / all, seasons t-2..t):

| arm | league | worst all-hitter band abs-gap change | worst position band abs-gap change | abs gap, all: C / 1B / COF (i5 -> arm) |
|---|---|---|---|---|
| T | vMLB | +0.06 | +0.27 | 0.31 -> 0.17 / 0.97 -> 0.67 / 0.62 -> 0.49 |
| T | PPL | +0.01 | +0.25 | 0.61 -> 0.14 / 0.63 -> 0.44 / 0.43 -> 0.26 |
| T | eMLB | +0.14 | +0.47 | 0.35 -> 0.09 / 1.00 -> 0.67 / 0.70 -> 0.56 |
| F | vMLB | +0.30 | +0.72 | 0.31 -> 0.38 / 0.97 -> 1.24 / 0.62 -> 0.76 |
| F | PPL | +0.45 | +0.74 | 0.61 -> 0.66 / 0.63 -> 1.07 / 0.43 -> 0.65 |
| TF | vMLB | +0.19 | +1.27 | 0.31 -> 0.11 / 0.97 -> 0.96 / 0.62 -> 0.63 |
| TF | PPL | +0.35 | +0.55 | 0.61 -> 0.18 / 0.63 -> 0.93 / 0.43 -> 0.48 |
| TF | eMLB | +0.27 | +1.18 | 0.35 -> 0.33 / 1.00 -> 1.20 / 0.70 -> 0.91 |

**Rule outcome for TF: FAILS** (a) (held-out MAE worsens in vMLB 1.307 -> 1.313 and PPL 1.363 -> 1.404, and in eMLB), (b) (PPL all-hitter band +0.35) and (c) (position bands worsen by up to 1.27; 1B and COF gaps do not shrink in either league). (d) holds. **T alone passes (a)-(c)** in vMLB and PPL (eMLB, reference: error improves, one position band worsens by 0.47). **F alone fails** all three.

Why F hurts: the fielding curve now converts ratings to fielding runs at about the right rate (realized-on-chain near 1 at C, SS, 2B, COF), but the runs -> WAR anchor matches the SD of the run total to the SD of OOTP WAR. Wider fielding spread raises runs per win (9.80 -> 10.73 vMLB, 9.90 -> 11.24 PPL), which shrinks the WAR of every run, the bat's included, and the fielding gain does not reach WAR. This is the spread-matching rule found over-scaled in §3u (realized runs on the tool total 0.79 / 0.98 / 0.86): the anchor, not the fielding curve, is the binding constraint.

Other Step 4 items (full tables in `pos_prototype_report.md`):
- FV 50+ / 55+ / 60+ hitter prospects, i5 -> T -> F -> TF: vMLB 93 / 20 / 1 -> 82 / 16 / 1 -> 102 / 23 / 2 -> 85 / 16 / 0; PPL 127 / 13 / 0 -> 117 / 11 / 0 -> 98 / 18 / 2 -> 88 / 16 / 2; eMLB 22 / 7 / 1 -> 21 / 7 / 1 -> 28 / 9 / 2 -> 24 / 9 / 1. Under T, catchers at FV 50+ fall 24 -> 8 (vMLB), 16 -> 4 (PPL), 6 -> 3 (eMLB); 1B and COF rise. Top-100 hitter prospects, catchers: 26 -> 11 (vMLB), 10 -> 3 (PPL).
- Top-20 lists at C, SS, 1B, COF (prospects): FV tier moves under T up 9 / down 21 (vMLB), up 6 / down 15 (PPL), up 5 / down 10 (eMLB); under TF down 26 / 34 / 37.
- Star gate (definition (ii), horizon-matched, T(4)): hitters vMLB 0.19 -> T 0.20, F 0.36, TF 0.20; PPL 0.36 -> 0.36, 0.23, 0.23; starters unchanged (0.07 / 0.30).
- DH-listed players are bucketed 1B by the evaluation (no DH bucket exists); the DH table value is read only by the spring builder's slot swap (`web/offseason_queries._spring_slot_war`) and `slot_facets`.
- Consumers: every reader of `POSITIONAL_WAR_ADJUSTMENTS` goes through `facet_runs.positional_adj_runs` or the composite mapping (`runs_to_composite` / `composite_to_runs`), except `web/offseason_queries._spring_slot_war` (reads the table directly for the native-vs-slot swap; its docstring quotes the old values) and the unused import in `evaluation/player_value.py`. The trade calculator and the depth chart read stored evaluations. All pick up the new values with no code change.

## 3y. Positional table committed; error-term arm; anchor spread-rule study (Session 122; commits `64280a9`, `7a0c344`, `173eb3b`; reports `golden-i5/positional_table_t1t.md`, `golden-pos-Tho/pos_prototype_report.md`, `golden-pos-T/{named_players,anchor_study,positional_reconcile}.md`, `golden-pos-T/eval_baseline_compare.txt`, `golden-pos-TE/fielding_onchain.md`, `golden-pos-Freg/pos_prototype_report.md`)

**Decisions (review of b80a942).** Arm T approved conditional on a true held-out check. Arm F held: the runs -> WAR anchor matches spreads, so widening any component raises runs per win (vMLB 9.80 -> 10.73, PPL 9.90 -> 11.24) and devalues every run, the bat's included (the §3u spread-rule issue). The planning prediction for the fielding curve was wrong: the knee was expected near 7.5 with the elite caps unchanged; it measured 12.5 and the caps rose by up to 18 runs. Expected PA by tier and item 8 stay held.

**Held-out note corrected.** In PPL the season called "held out of calibrate" in §3x (1953) is inside calibrate's fielding-curve window: PPL's calibrate year is 1954 (state year 1955), so the curves use 1953-1954 and the anchor 1954. vMLB (2032) and eMLB (2031) t-2 seasons are outside both windows. Every arm shares the same calibrate inputs, so the comparison between arms stands; the T-ho check below holds the TABLE out of 1953 in every league.

### Step 1: held-out check of the table

Table re-measured on t-1..t only (same method; pooled vMLB + PPL; DH from vMLB), against the §3x table (t-2..t):

| position | §3x (t-2..t) | t-1..t only (se) | vMLB | PPL |
|---|---|---|---|---|
| C | +0.71 | +0.77 (.08) | +0.74 | +0.86 |
| SS | +0.56 | +0.56 (.08) | +0.56 | +0.56 |
| 2B | +0.29 | +0.33 (.06) | +0.32 | +0.34 |
| 3B | +0.09 | +0.12 (.05) | +0.11 | +0.12 |
| CF | +0.16 | +0.14 (.07) | +0.18 | +0.07 |
| COF | -0.51 | -0.52 (.05) | -0.50 | -0.56 |
| 1B | -0.80 | -0.89 (.08) | -0.91 | -0.83 |
| DH | -1.05 | -1.07 (vMLB) | -1.07 | -0.02 (n 8) |

Arm T-ho (`root_posTho`, the t-1..t table, real pipeline) scored on t-2 against golden-i5:

| league | held-out MAE i5 -> T-ho (T) | worst all-hitter band abs-gap change | worst position band abs-gap change | abs gap all: C / 1B / COF |
|---|---|---|---|---|
| vMLB | 1.307 -> 1.296 (1.295) | +0.07 | +0.27 | 0.31 -> 0.11 / 0.97 -> 0.74 / 0.62 -> 0.49 |
| PPL | 1.363 -> 1.318 (1.312) | -0.00 | +0.25 | 0.61 -> 0.20 / 0.63 -> 0.49 / 0.43 -> 0.27 |
| eMLB (ref) | 1.581 -> 1.549 (1.545) | +0.08 | +0.42 | 0.35 -> 0.03 / 1.00 -> 0.75 / 0.70 -> 0.56 |

**Outcome: T-ho meets (a)-(c) in vMLB and PPL; T passes.** The largest position-band worsening is vMLB C below 1.5 chain WAR (+0.06 -> +0.33, n 51, se .18) and PPL 2B 1.5-3 (-0.01 -> +0.27, n 26, se .32).

### Step 2: commits (model/outcome-distribution; each passed the full suite in both orders, mypy and `check_docs --strict`)

| commit | content | suite (forward / reverse) |
|---|---|---|
| `64280a9` | `POSITIONAL_WAR_ADJUSTMENTS` -> the §3x values, comment rewritten (measured from OOTP WAR, cites §3x and the Session 103 note); `_spring_slot_war` docstring; the spring test pinned to the old values (2.09 instead of 1.3); owning docs (`evaluation_system_overview.md` positional-runs paragraph and the C ~53 / 1B ~47 example, `system_overview.md` verified line, README registry, `trade_analysis_guide.md` table) | 1524 / 1524 passed |
| `7a0c344` | `tests/evaluation/test_positional_adjustments.py`: the eight fielded positions sum to about 0 | 1525 / 1525 |
| `173eb3b` | changelog entry | 1525 / 1525 |

The owning docs ride with the code commit because `check_docs` compares commit dates; a code commit without its doc fails `--strict`. Architecture allow-list size: 0. `eval_baseline` on the `baseline-s112` frozen data, pre-change root (`eb-i5`) against HEAD (`eb-T`): pitchers unchanged (tiers identical; surplus $4,693M -> $4,695M in eMLB); hitters move as T did (vMLB hitter prospect surplus $21,935M -> $20,091M, FV 55 tier 17 -> 13; the largest FV drops are catchers, the largest rises 1B / COF / CF).

### Step 3: named players (golden-i5 -> T)

| player | bucket, age, level | composite | ceiling | FV (fv_continuous) | peak_war | surplus $M | prospect rank |
|---|---|---|---|---|---|---|---|
| Rusty Davis (63464) | C 24 AAA | 59 -> 57 | 59 -> 57 | 55 (57.3 -> 55.5) | 3.35 -> 3.02 | 138.6 -> 124.6 | 2 -> 5 |
| Chad Nance (70002) | C 20 College | 49 -> 47 | 71 -> 70 | 55 (54.8 -> 53.0) | 2.87 -> 2.55 | 104.6 -> 92.3 | 7 -> 13 |
| Noel Rosner | CF 22 AAA | 55 -> 55 | 62 -> 62 | 55 (55.3 -> 55.2) | 2.94 -> 2.90 | 120.7 -> 119.3 | 6 -> 6 |
| Joe Read | SS 22 MLB | 54 -> 54 | 61 -> 60 | 55 (54.2 -> 53.7) | 2.71 -> 2.64 | 114.9 -> 111.4 | 13 -> 11 |
| Kevin Mead | SS 25 AAA | 53 -> 52 | 53 -> 52 | 50 (50.5 -> 48.7) | 2.09 -> 1.79 | 75.9 -> 62.3 | 44 -> 70 |
| Victor Vallejos | 1B 19 A | 41 -> 43 | 60 -> 62 | 45 -> 50 (46.9 -> 48.5) | 1.46 -> 1.76 | 52.2 -> 62.0 | 132 -> 81 |
| Jim Musser | C 25 AAA | 49 -> 47 | 51 -> 48 | 45 -> 40 (44.3 -> 40.9) | 1.11 -> 0.63 | 32.3 -> 8.9 | 255 -> 528 |

(TB = organization 57, top 10 hitting prospects; the full list, the top 15 catchers per league and the 1B / COF / DH risers are in `golden-pos-T/named_players.md`.)

| league | catcher prospects FV 50+ | FV 55+ | catchers in the top 100 hitter prospects |
|---|---|---|---|
| vMLB | 24 -> 8 | 6 -> 2 | 26 -> 11 |
| PPL | 16 -> 4 | 0 -> 0 | 10 -> 3 |
| eMLB (ref) | 6 -> 3 | 1 -> 1 | 25 -> 16 |

### Step 4: arm TE (T + error term dropped; flat shrink and the +/-15 clamp unchanged)

| league | held-out MAE i5 / T / TE | worst all-hitter band change (TE vs i5) | worst position band change | anchor runs per win T -> TE |
|---|---|---|---|---|
| vMLB | 1.307 / 1.295 / 1.295 | +0.09 | +0.26 | 9.68 -> 9.67 |
| PPL | 1.363 / 1.312 / 1.303 | +0.07 | +0.32 (2B 1.5-3: -0.01 -> +0.34, n 25, se .31) | 9.86 -> 9.71 |
| eMLB (ref) | 1.581 / 1.545 / 1.540 | +0.09 | +0.45 | 8.93 -> 8.92 |

Realized-on-chain fielding coefficients under TE stay near golden-i5 (vMLB C 1.85 -> 1.85, SS 1.64 -> 1.73, COF 1.99 -> 2.00; PPL C 2.50 -> 2.50, SS 2.22 -> 2.66, COF 1.43 -> 1.62): the flat shrink, not the error term, sets the under-spread. The largest fielding-run moves are about 1 run (clamped SS / COF move from +/-23.3 to +/-22.2). **TE outcome: fails (c) in PPL by 0.02 (one cell, n 25, se .31); does not worsen MAE against T in vMLB or PPL.**

### Step 5: anchor spread-rule study (T build)

1. **The fit.** `calibrate._calibrate_run_space`, sample = `mlb_batting_stats` rows of the calibrate year (state year - 1) with 300+ PA, one row per stint (not summed), pitchers' roles excluded, bucket from the LISTED position. Run total per row = bat runs from the row's OBSERVED wOBA at 600 PA + tool baserunning + tool fielding (current ratings) + positional runs at 9.5 runs per win. Estimator: spread matching (`facet_runs.solve_war_anchor`): runs per win = SD(runs) / SD(season WAR), replacement = mean(WAR) x runs per win - mean(runs). Season WAR is at the row's actual PA while the runs are at 600 PA. `sat_mid` and `sat_bot` = median and p02 of the same sample's WAR; `sat_top` = p98 of full-time (500+ PA, stints summed) seasons over the calibrate years.
2. **Spread matching vs OLS** (season WAR on runs; runs per win = 1 / slope):

| league | sample | n | spread-matched | OLS (se) | r |
|---|---|---|---|---|---|
| vMLB | anchor sample (2034) | 283 | 9.68 (stored; rebuilt 9.682) | 11.56 (.45) | .84 |
| vMLB | chain tool-only total, seasons t-2..t | 838 | 7.62 | 13.23 (.65) | .58 |
| vMLB | same, WAR averaged per player | 416 | 8.82 | 12.93 (.68) | .68 |
| PPL | anchor sample (1954) | 128 | 9.86 (rebuilt 9.857) | 11.80 (.69) | .84 |
| PPL | chain tool-only, seasons | 382 | 8.06 | 12.38 (.74) | .65 |
| PPL | same, per player | 191 | 8.99 | 12.51 (.88) | .72 |
| eMLB (ref) | anchor sample (2033) | 312 | 8.93 | 9.73 (.24) | .92 |

Spread matching = OLS x r: with r below 1 the two disagree by 1 / r. Neither is noise-free: the run total carries rating error (current ratings for past seasons) and season WAR carries season noise; OLS attenuates toward a flatter WAR-per-run slope (higher runs per win), spread matching scales by the WAR spread, which includes the season noise.
3. **Component regression on T** (realized runs on tool components, anchor season; 1.0 = the chain scales it right): positional 0.24 -> 0.32 (se .17) vMLB, 0.53 -> 0.68 (.28) PPL, 0.42 -> 0.61 (.17) eMLB; fielding + positional as one term 0.61 -> 0.77 (.09), 0.57 -> 0.63 (.11), 0.76 -> 0.92 (.08); bat 0.86 / 1.04 / 1.00. T closed about a third to a half of the positional gap.
4. **Arm F-reg** (TF's fielding changes; anchor runs per win and replacement from OLS on the anchor's own sample, in calibrate): runs per win vMLB 12.70 (spread-matched under TF 10.51), PPL 14.23 (11.08), eMLB 11.15 (10.01). Against T:

| league | held-out MAE T -> F-reg | all seasons | worst all-hitter band change | worst position band change | star gate hitters, T(4) T -> F-reg |
|---|---|---|---|---|---|
| vMLB | 1.295 -> 1.278 | 1.155 -> 1.170 | +0.08 | +0.58 | 0.20 -> 0.04 |
| PPL | 1.312 -> 1.411 | 1.210 -> 1.301 | +0.25 | +0.88 | 0.36 -> 0.15 |
| eMLB (ref) | 1.545 -> 1.715 | 1.225 -> 1.340 | +0.30 | +1.38 | 0.22 -> 0.23 |

5. **What a conditional-mean anchor implies.** A higher runs per win shrinks every hitter's WAR toward the replacement offset: hitter prospects FV 50+ / 55+ / 60+ T -> F-reg vMLB 82 / 16 / 1 -> 87 / 16 / 0, PPL 117 / 11 / 0 -> 122 / 18 / 2; the top-100 hitter prospects shift to SS and CF (vMLB CF 8 -> 17; PPL SS 17 -> 30) and away from 1B / COF (PPL 1B 6 -> 0); the star gate falls (vMLB hitters 0.20 -> 0.04, PPL 0.36 -> 0.15), because a regression anchor predicts the conditional mean, which pulls the top toward the middle. Starters unchanged. No decision rule; evidence only.

## 3z. Anchor sample corrections, conditional-mean anchor, residual spread (Session 122, report only; nothing in `src/` changed; roots `scorecard/root_TS`, `root_Treg`; copies `golden-pos-TS`, `golden-pos-Treg`; reports `golden-pos-T/anchor_sample_fix.md`, `golden-pos-Treg/{report_season,report_per600,resid,top20,star_check_gate,star_check_gate_residual,named_players}.md`, `golden-pos-TS/{star_check_gate,named_players}.md`)

**Decisions recorded (review of f34eb68).** T approved as committed. TE (error-term drop) held and bundled with the fielding curve; the 2a definition fix ships with the fielding change. F held until the anchor is settled. No anchor estimator change this round: F-reg mixed the fielding change with the OLS anchor, and the anchor sample has correctness faults.

**Design framing (Thomas).** FV and surplus are linear expected values, so the natural anchor is the conditional mean E[WAR | ratings] (OLS on scouted ratings), and the upside spread belongs in the outcome distribution. Today the anchor carries the spread (spread matching), and established players carry no outcome distribution at all. This study measures whether "conditional-mean anchor + residual spread in the distribution" is coherent and what it does. Thomas decides.

### Step 1: anchor sample corrections (spread-matched estimator, T build; cumulative)

| league | sample | n | r | runs per win | replacement runs | sat_mid | sat_bot |
|---|---|---|---|---|---|---|---|
| vMLB | as calibrate | 283 | .84 | 9.68 | 13.47 | 1.92 | -1.15 |
| vMLB | S1 (WAR per 600 PA) | 283 | .86 | 9.30 | 13.95 | 2.11 | -1.40 |
| vMLB | S1 + S2 (stints summed) | 286 | .86 | 9.32 | 14.07 | 2.15 | -1.40 |
| vMLB | S1 + S2 + S3 (evaluation bucket) | 286 | .86 | 9.57 | 14.20 | 2.15 | -1.40 |
| PPL | as calibrate | 128 | .84 | 9.86 | 10.08 | 2.33 | -1.06 |
| PPL | S1 | 128 | .85 | 9.85 | 12.71 | 2.62 | -1.32 |
| PPL | S1 + S2 | 130 | .86 | 9.80 | 12.46 | 2.61 | -1.39 |
| PPL | S1 + S2 + S3 | 130 | .86 | 10.43 | 12.61 | 2.61 | -1.39 |
| eMLB (ref) | as calibrate -> S1 + S2 + S3 | 312 -> 319 | .92 -> .93 | 8.93 -> 8.98 | 11.31 -> 10.92 | 1.55 -> 1.79 | -1.50 -> -2.25 |

On the S1 + S2 + S3 sample, three estimators (runs per win / replacement runs): vMLB spread 9.57 / 14.20, OLS 11.13 (se .39) / 17.38, reverse regression 8.23 / 11.45; PPL 10.43 / 12.61, 12.16 (.64) / 17.31, 8.94 / 8.57; eMLB 8.98 / 10.92, 9.66 (.21) / 12.29, 8.35 / 9.64. Spread matching sits between OLS and the reverse regression (it is their geometric mean).

S1 moves sat_mid up (vMLB 1.92 -> 2.15, PPL 2.33 -> 2.61) because qualified seasons average about 530 PA; sat_top stays on full-time season WAR (500+ PA), so S1 leaves the saturation anchors on two bases. S3 matters in PPL (runs per win 9.80 -> 10.43). S2 adds 2-7 traded players per league.

### Step 2: arms T-S (sample fix, spread matching) and T-reg (sample fix, OLS), real pipeline, against T

Held-out season windows: vMLB t-2 = 2032 lies outside calibrate (curves 2033-34, anchor 2034); eMLB 2031 outside (curves 2032-33, anchor 2033); PPL 1953 is INSIDE the fielding-curve window (curves 1953-54, anchor 1954). The positional table (T) was measured on t-2..t (validated held-out in §3y).

S1 changes the chain's basis: under T-S and T-reg the chain predicts WAR per 600 PA, under T season WAR at the anchor sample's mean PA (about 530). So realized WAR is scored on both bases; neither is like-for-like for every arm.

| league | basis | held-out MAE T / T-S / T-reg | slope of realized on chain T / T-S / T-reg (se about .04-.06) |
|---|---|---|---|
| vMLB | season WAR | 1.295 / 1.275 / 1.250 | 0.83 / 0.81 / 0.90 |
| vMLB | per 600 PA | 1.360 / 1.335 / 1.303 | 0.81 / 0.80 / 0.89 |
| PPL | season WAR | 1.312 / 1.293 / 1.313 | 0.90 / 0.93 / 1.03 |
| PPL | per 600 PA | 1.343 / 1.316 / 1.306 | 0.82 / 0.85 / 0.93 |
| eMLB (ref) | season WAR | 1.545 / 1.568 / 1.558 | 1.03 / 1.02 / 1.08 |
| eMLB (ref) | per 600 PA | 1.648 / 1.675 / 1.662 | 0.99 / 0.99 / 1.04 |

Anchor (runs per win / replacement): vMLB T 9.68 / 13.5, T-S 9.57 / 14.2, T-reg 11.13 / 17.4; PPL 9.86 / 10.1, 10.43 / 12.6, 12.16 / 17.3; eMLB 8.93 / 11.3, 8.98 / 10.9, 9.66 / 12.3. sat_mid T-S / T-reg 2.15 (vMLB), 2.61 (PPL).

Rule inputs (a)-(c) against T:

| arm | basis | (a) error | (b) worst all-hitter band | (c) worst position band; C / 1B / COF abs gap | outcome |
|---|---|---|---|---|---|
| T-S | season | better vMLB / PPL, worse eMLB (1.545 -> 1.568) | +0.24 / +0.26 / +0.08 | +0.22 / +0.19; PPL C 0.14 -> 0.31 | fails (a) on eMLB and (c) on PPL C |
| T-S | per 600 | better vMLB / PPL, worse eMLB | +0.06 / +0.25 / +0.08 | +0.17 / +0.19; all three shrink in both | fails (a) on eMLB only |
| T-reg | season | better vMLB, PPL equal (1.312 -> 1.313), worse eMLB | +0.47 (vMLB) | +0.19 / +0.34; PPL C 0.14 -> 0.48 | fails (a), (b), (c) |
| T-reg | per 600 | better vMLB / PPL, worse eMLB | +0.43 (vMLB) | +0.05 / +0.29; all three shrink in both | fails (a) on eMLB and (b) on vMLB |

FV 50+ / 55+ / 60+ hitter prospects T / T-S / T-reg: vMLB 82 / 16 / 1, 97 / 18 / 1, 103 / 23 / 1; PPL 117 / 11 / 0, 136 / 15 / 1, 143 / 21 / 0; eMLB 21 / 7 / 1, 14 / 7 / 1, 14 / 6 / 1. Catcher prospects FV 50+: vMLB 8 -> 11 -> 16, PPL 4 -> 8 -> 14. Top-100 hitter prospects shift toward catchers (vMLB 11 / 13 / 16) and in PPL away from CF and 1B (T-reg 2 and 1).

Named (T -> T-reg; composite, FV, fv_continuous, peak_war, surplus $M, prospect rank): Davis 57, 55, 55.5 -> 56.2, 3.02 -> 3.02, 124.6, 5 -> 5; Nance 47 -> 48, 55, 53.0 -> 53.8, 2.55 -> 2.69, 92.3 -> 97.8, 13 -> 12; Rosner 55, 55, 55.2 -> 55.7, 2.90 -> 3.01, 119.3 -> 123.7, 6; Read 54, 55, 53.7 -> 54.4, 2.64 -> 2.75, 111.4 -> 116.2, 11 -> 9; Mead 52, 50, 48.7 -> 49.9, 1.79 -> 1.98, 62.3 -> 69.4, 70 -> 57; Vallejos 43, 50, 48.5 -> 48.3, 1.76 -> 1.72, 62.0 -> 60.3, 81 -> 101; Musser 47 -> 48, 40 -> 45, 40.9 -> 43.7, 0.63 -> 1.02, 8.9 -> 21.1. T-S moves each by less (full lists in `named_players.md`).

### Step 3: residual spread (T-reg build)

1. Residual = realized WAR per 600 PA - chain WAR (T-reg anchor, tool-only, per 600 PA); starters: realized season WAR - stored spine `tool_war`. Season noise removed as in the `residual_spread.py` header (pooled within-player variance = season noise; talent residual variance = variance of the per-player mean minus the mean season-noise share).

| league | type | seasons / players | mean residual | SD per season | SD of per-player mean | season-noise SD | talent residual SD |
|---|---|---|---|---|---|---|---|
| vMLB | hitters | 838 / 416 | +0.26 | 1.47 | 1.23 | 1.27 | 0.72 |
| vMLB | starters | 360 / 168 | +0.75 | 1.42 | 1.14 | 1.29 | 0.58 |
| PPL | hitters | 382 / 191 | +0.10 | 1.56 | 1.30 | 1.38 | 0.70 |
| PPL | starters | 172 / 84 | +0.78 | 2.04 | 1.53 | 1.77 | 0.66 |
| eMLB (ref) | hitters / starters | 914 / 382 | +0.36 / +0.57 | 1.62 / 1.38 | | | 0.66 / 0.45 |

By prediction band the hitter residual SD is flat (1.36-1.71 per season), and the mean falls from about +0.4 at low predictions to about 0 or below at 3-4 WAR. Stat confidence cannot be banded: 99 % of qualified seasons sit at stat confidence >= .8. The mean residual is positive (+0.1 to +0.4 hitters, +0.6 to +0.8 starters): the anchor is fitted on observed-bat run totals while the chain uses the tool-only bat, so the OLS line is not exactly E[WAR | ratings] for the chain's input.

2. **How the established-player distribution is built today.** The app builds none: `evaluation_run` sets `dist = None` for an established player (`ov.established`) and for MLB hitters past the rookie line, and surplus uses `compute_player_value` (no Star %, no outcome panel). The only established-player distribution is the research reconstruction inside the star check (`star_check_gate.py`, young MLB players): hitters get the prospect outcome distribution (floor = tool-only grade, ceiling, Beta over the development gap, bust mass faded by stat confidence) with its Beta mean set so the mean equals `peak_war`; a hitter with no development gap is a point mass at the FLOOR (the tool-only WAR), not at `peak_war`; starters get the pitcher path distribution shifted to `peak_war`. The only spread is development (ceiling minus floor). No ratings -> WAR residual is in it.

3. **Arm T-reg + R.** The talent residual SD (hitters vMLB .72 / PPL .70 / eMLB .66; starters .58 / .66 / .45) is added as an independent normal term at peak to that reconstruction (young MLB players in the gate, and the top-20 table); prospects unchanged. It enters only the research gate, so FV, fv_continuous, peak_war and surplus are identical to T-reg by construction (same copy, no pipeline change). Top 20 MLB players by peak_war, expected stars (sum of Star %) without / with R: vMLB hitters 8.64 / 8.21, starters 7.42 / 7.81; PPL hitters 12.73 / 13.35, starters 14.40 / 13.49. The residual mostly lifts players stuck at 0 % by the floor point mass (vMLB Ben Ford peak 4.90: 0 -> 42 %; Mario Ortiz 4.80: 0 -> 42 %) and pulls certain stars below 100 % (Guerrero Jr. 97 -> 61 %).

4. **Star gate** (definition (ii), horizon-matched against T(4)):

| league | type | T | T-S | T-reg | T-reg + R |
|---|---|---|---|---|---|
| vMLB | hitters | 0.20 | 0.20 | 0.16 | 0.37 |
| vMLB | starters | 0.07 | 0.07 | 0.07 | 0.16 |
| PPL | hitters | 0.36 | 0.34 | 0.23 | 0.32 |
| PPL | starters | 0.30 | 0.30 | 0.30 | 0.32 |
| eMLB (ref) | hitters / starters | 0.22 / 0.08 | 0.22 / 0.08 | 0.21 / 0.08 | 0.21 / 0.11 |

T-reg + R moves the gate closer to 1 than T in vMLB (hitters 0.20 -> 0.37, starters 0.07 -> 0.16) and for PPL starters (0.30 -> 0.32), but not for PPL hitters (0.36 -> 0.32); and T-reg does not meet (a)-(c) on either scoring basis. So the condition "T-reg + R closer to 1 in both primary leagues while T-reg meets (a)-(c)" does not hold.

Reconstruction flaw found: a finished hitter (no development gap) is a point mass at his tool-only floor WAR, not at `peak_war`, so a player whose stats lift `peak_war` above 4.2 reads 0 % (Ford, Ortiz). Every gate number above, T included, carries this.

## 3aa. Anchor decisions, gate reconstruction fix, anchor sample S (Session 122; research only, nothing in `src/` changed; root `scorecard/root_S`, copy `golden-pos-S`; reports `golden-pos-T/{gate_fix_check,star_check_gate_fixed}.md`, `golden-pos-S/{report_per600,report_season,named_players,star_check_gate_fixed}.md`, patch `golden-pos-S/prototype_S.patch`)

**Decisions (Thomas, review of f2d6390).**
- Anchor estimator: spread matching is KEPT for this release. T-reg is not E[WAR | ratings]: the anchor is fitted on run totals with the observed bat (close to an accounting identity with OOTP WAR, r about .85) while the chain feeds the tool-only bat; the +0.26 mean residual is the symptom. A true conditional mean needs a regression on tool-only runs (about 13 runs per win in the chain sample, about 25 % compression) and interacts with the established-player stat blend: recorded as an open design question in `docs/task_list.md`, not a Phase 4 item. Spread matching is the geometric mean of the OLS and the reverse regression (§3z).
- Fielding curve (F) and the error-term drop (TE) are DROPPED from this program (under spread matching the anchor rescales any added fielding spread); one future item in `docs/task_list.md` with the §3x / §3y evidence pointers.
- Established-player outcome distribution: out of scope here; candidate in `.kiro/specs/outcome-presentation/tasks.md` (development + measured ratings -> WAR residual, §3z Step 3).
- Item 8 is gated on the PROSPECT sub-pool of the star check only (it changes prospects only); young MLB is reported apart.
- Expected PA by tier stays held. The starters' +0.75 mean residual is noted with the held innings item; no action.

### Step 1: star-check reconstruction fixed (`star_check_gate.py`; research only)

Branches changed (every branch now centres on `peak_war`):
1. Hitter with no development gap (point mass): was a point mass at the tool-only FLOOR WAR; now at `peak_war`.
2. Hitter Beta branch: the closure mean is clamped to [.02, .98], so the mean missed `peak_war` whenever `peak_war` lies outside the floor..ceiling span; the 200-point discretisation is now shifted so its mean equals `peak_war`.
3. Starter with no ratings row, or a spine rating missing: was dropped from the young-MLB pool; now a point mass at `peak_war`.
Unchanged: a hitter with no run-space calibration or no tool-only grade (already a point at `peak_war`); the starter path distribution (already shifted to `peak_war`). Prospects use their stored Star % and are untouched.

Unit check (established MLB players with `peak_war` >= 4.2, T build, no residual; full list in `gate_fix_check.md`): 29 of 130 change. Every change is from 0 % (or 95-99 %) to 88-100 %: vMLB Mario Ortiz (4.97) 0 -> 100, Greg Brewer (4.50) 0 -> 99, Jeff Hudson (4.45) 0 -> 100, Kyle Miller (4.40) 0 -> 95; PPL Kris Walz (5.16) 0 -> 100, Ben Piechota (5.14) 0 -> 100, Brian Tyre (4.25) 0 -> 90; eMLB Grayson Rowand (4.57) 0 -> 100. Ben Ford is 100 -> 100 on the T build (his 0 % in §3z was on the T-reg copy, where his tool-only floor fell below 4.2).

Gate on T (committed), definition (ii), horizon-matched expected stars, split by sub-pool. T_sub = first-time stars per season x the share of them that sat in that sub-pool k seasons before (prospect sub-pool: age <= 25 and career stat confidence < .5 at f-k; young MLB: age <= 25 and not in the prospect sub-pool). Residual = the §3z talent SD (research only).

| league | type | sub-pool | expected K = 3 / 4 / 5 | ratio vs T(K) | T_sub(K) | ratio vs T_sub(K) |
|---|---|---|---|---|---|---|
| vMLB | hitters | prospects | 0.01 / 0.16 / 0.61 | 0.00 / 0.01 / 0.02 | 14.1 / 20.5 / 27.2 | 0.00 / 0.01 / 0.02 |
| vMLB | hitters | young MLB | 4.96 / 4.96 / 4.96 | 0.26 / 0.19 / 0.15 | 4.9 / 5.2 / 5.5 | 1.02 / 0.95 / 0.91 |
| vMLB | hitters | young MLB + residual | 9.61 | 0.51 / 0.37 / 0.29 | | 1.98 / 1.85 / 1.76 |
| vMLB | starters | prospects | 0.00 / 0.25 / 0.42 | 0.00 / 0.02 / 0.03 | 4.4 / 6.9 / 9.5 | 0.00 / 0.04 / 0.04 |
| vMLB | starters | young MLB | 0.42 | 0.06 / 0.04 / 0.03 | 2.5 / 3.0 / 3.3 | 0.17 / 0.14 / 0.13 |
| vMLB | starters | young MLB + residual | 1.38 | 0.20 / 0.14 / 0.11 | | 0.54 / 0.46 / 0.42 |
| PPL | hitters | prospects | 0.07 / 1.36 / 2.42 | 0.00 / 0.06 / 0.08 | 11.4 / 17.3 / 23.4 | 0.01 / 0.08 / 0.10 |
| PPL | hitters | young MLB | 5.62 / 5.75 / 5.75 | 0.34 / 0.25 / 0.20 | 4.9 / 5.5 / 5.9 | 1.14 / 1.04 / 0.98 |
| PPL | hitters | young MLB + residual | 6.76 | 0.40 / 0.30 / 0.23 | | 1.34 / 1.22 / 1.15 |
| PPL | starters | prospects | 1.90 / 3.33 / 4.22 | 0.18 / 0.24 / 0.24 | 8.0 / 11.5 / 15.1 | 0.24 / 0.29 / 0.28 |
| PPL | starters | young MLB | 0.87 | 0.08 / 0.06 / 0.05 | 2.3 / 2.6 / 2.8 | 0.37 / 0.33 / 0.30 |
| PPL | starters | young MLB + residual | 1.24 | 0.12 / 0.09 / 0.07 | | 0.53 / 0.47 / 0.44 |
| eMLB (ref) | hitters / starters | prospects | 1.50 / 0.40 (K = 4) | 0.04 / 0.04 | 28.3 / 7.6 | 0.05 / 0.05 |

f2d6390 (old reconstruction, all sub-pools together, vs T(4)): hitters vMLB 0.20, PPL 0.36; starters 0.07 / 0.30. The share of first-time stars in the prospect sub-pool k = 1..5 seasons before: vMLB hitters .49 / .65 / .81 / .88 / .93, starters .32 / .49 / .59 / .78 / .84; PPL hitters .36 / .61 / .80 / .91 / .95, starters .55 / .70 / .83 / .91 / .92.

**Item 8 trigger (pre-declared, on the share-adjusted prospect ratio vs T_pro(4)): vMLB hitters 0.01, starters 0.04; PPL hitters 0.08, starters 0.29: below 0.8 in both primary leagues for hitters and starters. Item 8 is next.** The fixed reconstruction makes young MLB hitters close to their own share-adjusted target (0.95 / 1.04 at K = 4); the shortfall is the prospect sub-pool. Horizon-matching is harsh on prospects (lead = median age at first star - age, so most prospects peak after K = 4); their unmatched Star % sums (vMLB hitters 1.44, PPL 9.33) are still far below T_pro(4).

### Step 2: anchor sample S = S1 + S2 + S3 + S4, spread matching (real pipeline, T committed)

S4: `sat_top` = p98 of per-600-PA WAR among stint-summed seasons with 500+ PA (same basis as `sat_mid` / `sat_bot` after S1).

| league | arm | runs per win | replacement runs | sat_bot | sat_mid | sat_top |
|---|---|---|---|---|---|---|
| vMLB | T | 9.68 | 13.47 | -1.15 | 1.92 | 6.19 |
| vMLB | S | 9.57 | 14.20 | -1.40 | 2.15 | 5.81 |
| PPL | T | 9.86 | 10.10 | -1.06 | 2.33 | 7.52 |
| PPL | S | 10.43 | 12.63 | -1.39 | 2.61 | 6.93 |
| eMLB (ref) | T | 8.93 | 11.29 | -1.50 | 1.55 | 9.75 |
| eMLB (ref) | S | 8.98 | 10.90 | -2.25 | 1.79 | 8.60 |

t-2 overlap with calibrate: vMLB 2032 and eMLB 2031 outside every calibrate window; PPL 1953 inside the fielding-curve window (1953-54), outside the anchor season (1954).

Primary scoring basis: realized WAR per 600 PA (declared before the run).

| league | held-out MAE T -> S (per 600) | season basis (secondary) | realized-on-chain slope T -> S (per 600) | worst all-hitter band | worst position band | abs gap C / 1B / COF |
|---|---|---|---|---|---|---|
| vMLB | 1.360 -> 1.335 | 1.295 -> 1.275 | 0.81 -> 0.81 | +0.03 | +0.17 | 0.61 -> 0.53 / 0.58 -> 0.49 / 0.54 -> 0.45 |
| PPL | 1.343 -> 1.318 | 1.312 -> 1.297 | 0.82 -> 0.86 | +0.25 | +0.14 | 0.43 -> 0.26 / 0.65 -> 0.52 / 0.47 -> 0.38 |
| eMLB (ref) | 1.648 -> 1.678 | 1.545 -> 1.572 | 0.99 -> 1.00 | +0.14 | +0.17 | 0.49 -> 0.57 / 0.61 -> 0.67 / 0.58 -> 0.65 |

**Rule outcome: S meets (b) and (c) and the vMLB / PPL half of (a); it fails (a) ONLY because eMLB worsens (per 600 PA 1.648 -> 1.678, season 1.545 -> 1.572). Per the brief: nothing committed, stopped for Thomas.**

Other S effects (T -> S): hitter prospects FV 50+ / 55+ / 60+ vMLB 82 / 16 / 1 -> 96 / 18 / 1, PPL 117 / 11 / 0 -> 131 / 14 / 1, eMLB 21 / 7 / 1 -> 13 / 5 / 1. Catcher prospects FV 50+ vMLB 8 -> 11, PPL 4 -> 8; top-100 hitter prospects: catchers 11 -> 13 (vMLB), 3 -> 5 (PPL); PPL 2B 28 -> 32, COF 29 -> 21. Named (fv_continuous, peak_war, surplus $M, rank): Davis 55.5 -> 55.8, 3.02, 124.6, 5 -> 5; Nance 53.0 -> 53.2, 2.55 -> 2.58, 92.3 -> 93.4, 13 -> 20; Rosner 55.2 -> 55.5, 2.90 -> 2.98, 119.3 -> 122.4, 6; Read 53.7 -> 54.2, 2.64 -> 2.71, 111.4 -> 114.8, 11; Mead 48.7 -> 49.3, 1.79 -> 1.88, 62.3 -> 65.8, 70 -> 66; Vallejos 48.5 -> 48.9, 1.76 -> 1.82, 62.0 -> 64.1, 81; Musser 40.9 -> 41.6, 0.63 -> 0.72, 8.9 -> 10.6, 528 -> 481. No FV tier moves among them. Star gate on S (prospect sub-pool vs T_pro(4)): vMLB hitters 0.01, starters 0.04; PPL 0.08 / 0.29 (unchanged from T).

## 3bb. Anchor sample S committed; star-shortfall decomposition; the potential-change process (Session 122; commits `0d0b841`, `5dc4c67`; reports `golden-pos-Sc/{eval_baseline_compare.txt,shortfall.md,potchg.md,recon.md,star_check_gate_fixed.md}`; as-of copies with the current code `scorecard/new14`)

**Decisions (Thomas, review of bbc4d28).**
- Anchor sample S (S1-S4, spread matching) approved despite the eMLB (a) failure (held-out MAE per 600 PA 1.648 -> 1.678, season basis 1.545 -> 1.572). eMLB is reference only: CCP boosts and re-rates make its ratings -> outcome relationships unreliable. S passes (a) in vMLB and PPL and (b) / (c) everywhere, and fixes three correctness faults (mixed PA basis, partial stints, listed-position bucket). The eMLB result and this reasoning are also in the `calibrate._anchor_sample` docstring.
- Item 8 TRIGGERED (prospect sub-pool vs its share-adjusted T(4): 0.01 / 0.04 vMLB, 0.08 / 0.29 PPL, hitters / starters; the unmatched totals, which favour the model, are also far below target). Horizon matching by peak age is biased against prospects (first-time stars break out at a median 23-26, before peak age), so the trigger rests on the unmatched comparison too.
- Item 8 not built this round. Young MLB starters' low ratio (0.14 / 0.33) goes with the held innings item.

### Step 1: commits

| commit | content | suite forward / reverse |
|---|---|---|
| `0d0b841` | `calibrate._anchor_sample` (stints summed before the 300-PA floor, WAR per 600 PA, evaluation bucket via the new `evaluation_store.evaluation_buckets`, listed position when no evaluation is stored), `_full_time_hitter_wars` per 600 PA (S4); tests `tests/test_anchor_sample.py` (one PA basis, stints summed, evaluation bucket, fallback); `test_saturation_population` pinned values [3.5, 5.0] -> [3.82, 5.0] (3.5 WAR in 550 PA per 600); owning docs (`evaluation_system_overview.md` runs-to-WAR paragraph, `system_overview.md`, `tools_reference.md`, README registry) | 1529 / 1529 passed |
| `5dc4c67` | changelog | 1529 / 1529 |

The committed code reproduces the prototype exactly (a copy built from HEAD, `golden-pos-Sc`, against `golden-pos-S`: identical anchors, 0 of 14,099 / 8,379 / 11,051 evaluations differ). Architecture allow-list: 0. `eval_baseline` on the `baseline-s112` frozen data, pre-S (`eb-T`) -> HEAD (`eb-S`): hitter prospect surplus vMLB $20,091M -> $21,180M, PPL $49M -> $50M (perpetual arbitration), eMLB $7,029M -> $5,992M; pitchers unchanged in every league.

**Open consistency point (not changed, needs a decision):** after S1 the chain's WAR is per 600 PA, but the usage factor (`data/usage_factor.py`) still divides expected usage by the mean PA of the anchor's 300+ PA hitters (about 530), not by 600. The value path therefore applies a usage factor computed against the old basis (hitter u about .92-.96; against 600 PA it would be about .80-.85). This was in place for the S arm that passed the rule.

### Step 2: star-shortfall decomposition

Cohort: first-time stars (definition (ii)) whose first star season lies 1-5 seasons after the as-of snapshot and who were in the prospect sub-pool at that snapshot (as-of copies rebuilt with the current code: vMLB / eMLB as-of season 2033, PPL 1952). The ratings history is too short for this test: every first-time vMLB star after 2033 (4 hitters, 3 pitchers) was already an established MLB player at the snapshot; eMLB has no completed season after its as-of; PPL has 15 hitter and 9 pitcher first-time stars after 1952, of whom 2 and 4 were in the prospect sub-pool.

| league | type | n | A (potential chain WAR >= 4.2) | B |
|---|---|---|---|---|
| vMLB | hitters / pitchers | 0 / 0 | - | - |
| PPL | hitters | 2 | 1 | 1 |
| PPL | pitchers | 4 | 4 | 0 |
| vMLB + PPL pooled | hitters | 2 | 1 | 1 |
| vMLB + PPL pooled | pitchers | 4 | 4 | 0 |

**Rule outcome: no primary cell reaches n = 5 (vMLB has none). The pooled cells are a hitter tie (n 2) and pitchers all A (n 4). Neither "B majority in both primary leagues" nor "A majority in both" can hold: MIXED / undetermined; report and stop for Thomas after Step 3.**

A stages (means; each stage minus the one before), PPL: pitchers (n 4) potential chain WAR 6.08 -> distribution mean -2.16 -> stored peak_war +0.38 -> path best war_rate -0.00 -> path best season WAR -0.01; realized star WAR 5.41. The one A hitter (Jason Reib, FV 65, potential 5.50): distribution mean +0.00, peak -0.05, war_rate -0.11, usage -0.98; realized 4.20. For the four pitchers the gap sits in the development / closure discount of the outcome distribution (potential 6.1 WAR priced at 3.9 on average; realized 5.4). B: the one hitter (Mark Joseph, CF 21, ceiling 56 -> 62): contact +5, power +5, gap -5, eye 0 potential points.

### Step 3: the potential-change process (report only)

1. **Transitions.** The league's annual cycles as `development_rates.collect` keeps them (quiet-period cycles one season apart, 60-day tolerance; engine-switch and over-`UNOBSERVABLE_GAP_DAYS` cycles excluded). vMLB 2 cycles from 1 season (S = 1; the two cycles overlap, so most players appear twice), PPL 4 cycles from 2 seasons (S = 2), eMLB none usable (both cycles excluded). D1 shrinkage w = S / (S + 2): vMLB .33, PPL .50. Players 25 or younger at the cycle start; hitters vMLB 12,079 / PPL 15,563, pitchers 11,008 / 11,078 transitions; 97-99 % are prospects.
2. **One-year change of the potentials (20-80 points; potentials move in steps of about 5).**

| league | type | tool | mean | SD | P(>= +5) | P(>= +10) | P(<= -5) |
|---|---|---|---|---|---|---|---|
| vMLB | hitters | contact / gap / power / eye | -1.22 / -0.26 / -0.80 / -0.56 | 3.15 / 2.95 / 3.16 / 3.39 | 5.4 / 11.3 / 7.9 / 11.2 % | 0.3-0.8 % | 27.4 / 16.3 / 23.0 / 21.6 % |
| PPL | hitters | contact / gap / power / eye | -0.61 / -0.85 / -1.36 / -1.73 | 2.86 / 3.03 / 3.35 / 3.92 | 8.0 / 7.2 / 6.3 / 6.2 % | 0.1-0.4 % | 18.2 / 21.7 / 29.6 / 32.1 % |
| vMLB | pitchers | stuff / movement / control | -0.20 / -0.45 / -0.38 | 3.42 / 4.42 / 3.62 | 13.8 / 18.0 / 13.7 % | 1.2 / 2.7 / 1.1 % | 17.6 / 25.8 / 21.0 % |
| PPL | pitchers | stuff / movement / control | -0.44 / -1.00 / -1.05 | 4.27 / 4.91 / 4.45 | 17.8 / 16.2 / 12.8 % | 1.5 / 2.7 / 1.9 % | 21.3 / 28.9 / 27.9 % |

The mean change is negative for every tool in both leagues: potentials are cut more often than raised. The spread is widest at 19 and younger (hitter SD 3.4-4.2) and for Acc = L (vMLB hitter SD 4.4-5.2), smallest at 24-25. Cross-tool correlation of the changes: hitters +0.17 to +0.27, pitchers +0.10 to +0.16. No consecutive non-overlapping cycle pair exists for the same player in either league, so year-to-year independence cannot be tested. Full splits (age band, group, potential band, Acc) in `potchg.md`.

3. **Reconstruction (research only).** Every prospect of the sub-pool draws a potential path year by year to age 27: each year a joint change vector resampled from the transitions of his age band and group (with probability w from his league, else from the pooled vMLB + PPL set; group pooled when a cell has fewer than 20), potentials capped at 80 and floored at the current rating, 40 draws. Hitters: the ceiling moves by the chain's own mapping (tool -> wOBA fit, runs at 600 PA, composite points per run); pitchers: the spine distribution is rebuilt at the new potentials. Star %, the floored mean (FV) and the mean (peak) are averaged over draws and the shift is applied to the stored values; the baseline is the same pipeline at the unchanged potentials (no FV penalties, so its Star % sum differs slightly from the stored one).

| league | type | mode | Star % sum before -> after | fv_continuous mean change | peak_war mean change | FV 50+ / 55+ before -> after |
|---|---|---|---|---|---|---|
| vMLB | hitters | both | 1.27 -> 0.53 | -0.33 | -0.12 | 40 / 5 -> 35 / 6 |
| vMLB | hitters | mean only / spread only | -> 0.23 / -> 2.51 | -0.51 / +0.31 | -0.17 / +0.06 | |
| vMLB | starters | both | 0.73 -> 0.72 | +0.10 | +0.01 | 5 / 0 -> 5 / 0 |
| PPL | hitters | both | 7.91 -> 2.37 | -1.36 | -0.38 | 26 / 2 -> 14 / 2 |
| PPL | hitters | mean only / spread only | -> 0.63 / -> 16.71 | -1.80 / +0.64 | | |
| PPL | starters | both | 15.32 -> 11.34 | -0.45 | -0.11 | 41 / 12 -> 27 / 5 |
| eMLB (ref) | hitters / starters | both | 1.87 -> 1.34 / 1.14 -> 1.86 | -0.37 / +0.10 | | |

**FV FALLS** for hitters in both primary leagues and for PPL starters: the measured mean change is negative, and it outweighs the spread. The spread alone lifts Star % (vMLB hitters 1.27 -> 2.51, PPL 7.91 -> 16.71), the mean alone cuts it. Gate (prospect sub-pool vs share-adjusted T_pro(4)): unmatched vMLB hitters 0.06 -> 0.03, starters 0.11 -> 0.10; PPL hitters 0.46 -> 0.14, starters 1.33 -> 0.98; horizon-matched vMLB 0.01 -> 0.00 / 0.04 -> 0.04, PPL 0.08 -> 0.03 / 0.29 -> 0.32.

Named (fv_continuous, peak_war, Star %): Nance 53.2 -> 51.4, 2.58 -> 2.26, 13.7 -> 5.0 %; Vallejos 48.9 -> 44.8, 1.82 -> 1.18; Rosner 55.5 -> 55.2; Read 54.2 -> 54.0; Davis, Mead, Musser unchanged (no development gap to move). Top 20 per league in `recon.md`.

4. **Modelling choices and their basis.** Independence across years: assumed (no consecutive non-overlapping pair exists to test it). Joint across tools: whole change vectors are resampled, so the measured cross-tool correlation is kept. Cap at 80 (the scale); floor at the current rating (a potential below the current ability is not a state the ratings take). Peak age 27 for every player. **Double counting:** the outcome distribution's closure table (`development_rates.json`) is the measured effective closure by 27 with potential revisions (cuts and raises) already included, so applying the potential changes again counts them twice; the reconstruction is an upper bound on the effect of adding a potential-change process on top of today's model, not an estimate of it. History depth: one season of cycles in vMLB, two in PPL, none in eMLB.

## 3cc. Usage basis (failed, not committed); development-distribution coverage; item 6 (Session 122; research only, nothing in `src/` changed; as-of copies `scorecard/new14` (HEAD) / `new15` (U); golden copies `golden-pos-Sc` (HEAD) / `golden-pos-U` (U, patch `golden-pos-U/U_candidate.diff`); reports `golden-pos-Sc/{usage_gate,dev_coverage,fv_peak}.md`; scripts `usage_basis_gate.py`, `dev_coverage.py`, `fv_peak_divergence.py`)

### Decisions recorded (Thomas, §3cc)

- **Item 8 as specified (a measured potential-change process) is CLOSED.** Evidence: the §3bb tables. The measured one-year potential changes are net negative for every tool in both primary leagues, so adding them lowers FV, and on top of the closure table, which already holds potential revisions, they are counted twice. Not wired in.
- **The A/B star decomposition is undetermined** (PPL n = 6, vMLB n = 0). The PPL pitcher observation (potential chain 6.08 WAR, distribution mean 2.16 lower, realized 5.41) is recorded **as a lead, not a finding**: the gap sits in the development / closure discount.
- **Item 8 is RETARGETED** to the development-distribution coverage test (Step 2 below). This is the "development diagnostics through the held-out test" item.
- The usage-factor basis mismatch left by S1 is a correctness fix, gated in Step 1.

### Step 1: usage factor on the 600 PA basis (FAILED; nothing committed, edits reverted)

**How u is computed today** (`data/usage_factor.py`, hitters; pitchers stay u = 1, `USAGE_APPLIED = ("H",)`):
- Numerator: mean next-season PA of ex-ante regulars (450+ PA in the prior season; seasons with 20+ IP excluded; a missed season counts as 0 when the player returns later), over the last 8 complete seasons.
- Denominator: mean PA of the last season's 300+ PA hitters (`_ANCHOR_PA`, stints summed): 536.1 vMLB / 534.6 eMLB / 517.7 PPL. This is the "~530".
- Shrink: w = n / (n + 300) toward `USAGE_PRIOR["H"]` = .94, capped at 1. Stored u = .9232 vMLB / .9546 eMLB / .941 PPL.

**Readers of u:**
- `player_value.compute_player_value`: every path year's WAR (`year_war * ramp * aging * u`) and the arbitration salary (`arb_fit.salary(peak_war * u)`).
- `service.projected_arb_salary` (`ev.peak_war * u`): the arbitration board, payroll and roster availability.
- `offseason_queries` reads `path[0].war`, which includes u.
- Spring reads `war_rate` (no u). Trade and depth chart read stored surplus and evaluations.

**Candidate U:**
- u = expected PA ÷ `CHAIN_PA` (600, the chain's per-600 basis since S1), same expected-PA source, same k = 300.
- `USAGE_PRIOR["H"]` moves .94 -> .83, so the shrink target sits on the same basis. This goes slightly beyond "same shrink"; it is needed for consistency.
- Pitchers are unchanged.
- U: u = .8233 vMLB / .8494 eMLB / .8174 PPL.

**Realized usage of ex-ante regulars, next-season PA ÷ 600** (u is one flat value per league; the realized usage is not flat by tier):

| league | prior-season PA 450-549: n, mean, p10, p90 | 550-649 | 650+ |
|---|---|---|---|
| vMLB | 500, .667, .113, 1.047 | 722, .839, .375, 1.103 | 454, .966, .520, 1.170 |
| PPL | 244, .675, .158, 1.053 | 328, .820, .265, 1.113 | 170, .994, .685, 1.172 |
| eMLB (ref) | 546, .705, .213, 1.043 | 719, .847, .372, 1.107 | 484, 1.027, .788, 1.173 |

**Held-out value-path WAR** (scored seasons vMLB 2034, PPL 1953, eMLB 2034; the as-of data end before them and no calibrate window contains them). Pitchers are unchanged (largest change 0.0000 WAR).

| league | section | n | MAE HEAD -> U | bias | worst all-hitter band change | worst position band change |
|---|---|---|---|---|---|---|
| vMLB | 1 (130+ PA) | 152 | 1.160 -> 1.121 (-0.039) | -0.45 -> -0.24 | +0.33 (>= 4, n 12 -> 5) | +0.37 (SS >= 3) |
| vMLB | 1b (all, zeros in) | 262 | 1.139 -> 1.075 (-0.064) | -0.72 -> -0.56 | +0.33 | +1.01 (2B >= 3, n 8 -> 5) |
| PPL | 1 | 139 | 1.264 -> 1.322 (**+0.058**) | +0.14 -> +0.47 | **+0.81** (3-4) | +1.08 (2B >= 3) |
| PPL | 1b | 311 | 1.165 -> 1.108 (-0.057) | -0.54 -> -0.30 | +0.79 (3-4) | +0.90 (2B >= 3) |
| eMLB (ref) | 1 | 222 | 1.682 -> 1.639 (-0.043) | -0.43 -> -0.16 | +0.79 (>= 4) | +0.98 (CF >= 3) |
| eMLB (ref) | 1b | 310 | 1.242 -> 1.176 (-0.066) | -0.54 -> -0.33 | +0.25 | +0.82 (SS >= 3) |

Bands are binned by predicted WAR, so a lower u moves players into lower bands and the top-band n falls. The top-band cells after U are small; the rule is applied as written.

**Rule: FAIL.**
- (a) passes in vMLB but fails in PPL section 1 (+0.058).
- (b) fails in vMLB (+0.33) and in PPL (+0.81).
- (c) fails in both.
- Nothing is committed; the four edited files are reverted to HEAD. The patch is kept at `golden-pos-U/U_candidate.diff`.

**Mechanism.** A lower flat u removes the mean overprojection: bias moves toward 0 and every section-1b MAE improves by about 0.06. But it under-projects the top. Regulars realize .97-1.03 of 600 PA; everyone else realizes .67-.84. One flat factor cannot fit both groups. This is a lead for the held "expected PA by tier" item, not a proposal.

**Other U effects (golden copies):**
- FV / fv_continuous: unchanged (0 differences of 14,099 / 8,379 / 11,051 evaluations).
- The hitter arbitration fit coefficients are unchanged (the fit does not read u).
- Projected arbitration salaries fall through peak_war × u: vMLB top 20 by 0-6%; eMLB up to -19% (Sewer $9.44M -> $7.68M); PPL unchanged (perpetual arbitration).

| league | hitter prospect surplus | MLB hitter surplus |
|---|---|---|
| vMLB | $22,311M -> $19,538M | $16,792M -> $14,540M |
| PPL | $57M -> $49M | $13M -> $11M |
| eMLB (ref) | $6,213M -> $5,403M | $7,914M -> $6,601M |

Named, vMLB surplus $M HEAD -> U; FV and peak_war unchanged:

| player | surplus $M HEAD -> U |
|---|---|
| Davis | 124.6 -> 110.7 |
| Rosner | 122.4 -> 108.7 |
| Read | 114.8 -> 101.8 |
| Nance | 93.4 -> 83.0 |
| Mead | 65.8 -> 57.9 |
| Vallejos | 64.1 -> 56.7 |
| Musser | 10.6 -> 9.2 |

Step 1 was not committed, so no eval_baseline compare was run. The architecture allow-list is 0.

### Step 2: development-distribution coverage (report only; `dev_coverage.py`, `golden-pos-Sc/dev_coverage.md`)

**Population.**
- Prospects as `development_rates.collect` measures them: ages 17-26; hitters with fewer than 250 MLB PA; scouting-noise-corrected growth; released players carried as stalled.
- Cycles: engine-switch cycles and snapshot gaps over the limit are excluded, and the end month must be within one month of the start month.
- vMLB: 2 cycles; 2034-03-17 -> 2035-03-11 is excluded (engine switch). 10,423 hitter observations (5,351 players), 6,160 pitcher player-years.
- PPL: 4 cycles; 1953-04-10 -> 1954-03-08 is excluded (280-day gap). 13,929 hitter observations (3,992 players), 8,539 pitcher player-years.
- eMLB: no usable cycle (not tested).
- Level: the level of the season played during the cycle (most PA or outs). Acc is the current value (no history is stored), so the Acc split is a proxy.

**Prediction.**
- Held-out: each league is predicted by the prior built without its own seasons (leave-one-out, i.e. the other league).
- "As run": the league's blended rates, with its own seasons included (in-sample means).

**How the one-year step is derived:**
- **Hitters, current.** The model's distribution is the outcome distribution: the share of the gap closed by 27 is F = 0 with probability p_bust, else Beta(m, κ = 4), m = closure(age) / (1 - p_bust). It has no yearly process of its own. The value path advances by the mean one-year closure `closure_between(age, age + 1)`.
  - The test keeps each player's draw: the one-year share is X = r · F, r = closure_between(age, age + 1) / closure(age). E[X] is then the value path's one-year mean, and the spread is the outcome distribution's.
  - p_bust uses the start snapshot's ceiling - composite gap, the cycle-season level and stat confidence 0.
  - The unit is the bat-wOBA share of the gap, the unit the closure table is measured in.
- **Hitters, potential.** The outcome distribution holds the ceiling fixed (cuts enter only through the closure mean). The model predicts no one-year change, so no PIT exists.
- **Pitchers.** The model draws one joint row per year (`rows_for_age`): annual (growth, revision) shares of each tool's own gap for stuff, the movement tool (HRA in both leagues) and control. The predicted one-year change of the summed points is Σ g_t · gap_t over the age's rows (current) and Σ r_t · gap_t (potential).

**PIT.** Interval [P(X < x), P(X ≤ x)]; changes within 0.005 of the gap tie. Bin shares spread each interval uniformly. The se is clustered by player (a player appears in up to two overlapping cycles).

**Results, held-out (expected 10 / 40 / 40 / 10, mean PIT .5; se in brackets):**

| league | type | < p10 | p10-p50 | p50-p90 | > p90 | mean PIT |
|---|---|---|---|---|---|---|
| vMLB | hitters current | 30.3 (0.6) | 18.3 | 16.6 | **34.9 (0.6)** | .519 (.005) |
| PPL | hitters current | 36.1 (0.6) | 25.0 | 16.5 | **22.4 (0.5)** | .413 (.005) |
| vMLB | pitchers current | 5.1 (0.4) | 38.9 | 40.9 | 15.2 (0.6) | .559 (.005) |
| PPL | pitchers current | 13.4 (0.5) | 38.5 | 39.5 | 8.6 (0.4) | .477 (.005) |
| vMLB | pitchers potential | 6.1 (0.4) | 37.7 | 42.4 | 13.8 (0.6) | .550 (.005) |
| PPL | pitchers potential | 12.0 (0.5) | 35.3 | 41.1 | 11.7 (0.5) | .506 (.005) |

**As run (in-sample means), share above p90 and mean PIT:**

| type | vMLB > p90 | PPL > p90 | vMLB mean PIT | PPL mean PIT |
|---|---|---|---|---|
| hitters current | 33.1% | 23.7% | .508 | .429 |
| pitchers current | 15.6% | 10.5% | .550 | .500 |
| pitchers potential | 15.6% | 12.7% | .543 | .520 |

**Hitter tails.**
- 14.0% (vMLB) / 11.8% (PPL) of realized one-year shares exceed the model's whole one-year range r: X ≤ r because F ≤ 1.
- 12.2% / 14.4% show a fall in current, which X cannot produce.
- Adding the measured one-observation scouting noise (sd 0.013 / 0.032 of the gap) to X barely changes this: above p90 32.0% / 18.2%. Noise does not explain the tails.
- Age, level and Acc splits are in the report. Every split shows excess in both tails. The smallest top shares are Acc "?" at 19.6% (vMLB) and age 20-21 at 13.1% (PPL).

**Hitter potential.** The model predicts no change. Realized: cut 54.5% / 56.4%, unchanged 27.7% / 27.0%, raised 17.8% / 16.5%. Gap-weighted mean revision -0.090 / -0.077 of the gap per year.

**One-year closure, realized (gap-weighted) ÷ implied** (held-out / as run):

| age | vMLB hitters | PPL hitters | vMLB pitchers | PPL pitchers |
|---|---|---|---|---|
| 19 | 1.44 / 1.27 | 0.75 / 0.88 | 1.63 / 1.41 | 0.75 / 0.90 |
| 20 | 1.38 / 1.23 | 0.76 / 0.87 | 1.58 / 1.40 | 0.75 / 0.88 |
| 21 | 1.41 / 1.25 | 0.76 / 0.88 | 1.39 / 1.31 | 0.90 / 1.00 |
| 22 | 1.36 / 1.23 | 0.77 / 0.88 | 1.27 / 1.19 | 1.00 / 1.08 |
| 23 | 1.17 / 1.13 | 0.97 / 1.01 | 1.92 / 1.47 | 0.73 / 0.91 |

Full tables are in the report; ages 17-18 and 24-26 have small implied means. vMLB develops about 40% faster than the PPL-only prior predicts, and PPL about 25% slower than the vMLB-only prior predicts, for hitters and pitchers alike. This is the between-league difference the blend weight w = S / (S + 2) partly absorbs: the as-run ratios sit closer to 1. The trimmed (top 1%) realized means are 0.003-0.024 below the gap-weighted ones.

**Trigger.**
- **Hitters, current: the share above p90 is 34.9% (vMLB) and 22.4% (PPL), both > 14%. The top spread is mis-sized: TOO NARROW. The next round proposes a measured spread change.**
- The bottom is too narrow as well (< p10 30-36%).
- Caveat: the one-year reading assumes each player's yearly share is a fixed fraction of his final F. Yearly variation that averages out by 27 would also produce wide one-year tails, and no consecutive non-overlapping cycle pair exists to separate the two.
- Lead: pitchers already draw measured joint rows and pass. The hitter measured growth quantiles (`growth_q`) exist in the prior but are not consumed by the outcome distribution.
- Hitters, closure mean: mean PIT .519 / .413. Not both outside .45-.55: not triggered. The two leagues miss in opposite directions (the between-league difference above).
- **Pitchers (current and potential): calibrated on one-year evidence.** The share above p90 is 15.2 / 8.6% and 13.8 / 11.7%, not both outside 6-14%. Mean PIT is .559 / .477 and .550 / .506, not both outside .45-.55.

### Step 3: item 6, Davis FV vs peak_war (report only; `fv_peak_divergence.py`, `golden-pos-Sc/fv_peak.md`)

**The two WAR quantities (hitter prospects):**
- **fv_continuous** = `fv_from_peak_war(E[max(W, REPLACEMENT_WAR = 0)])` minus the penalty points. W is the outcome distribution's peak WAR, on the run spine (composite -> runs -> WAR -> saturate).
- **peak_war** = Σ_i w_i · `compute_player_value(fv_continuous = fv_q_i)["peak_war"]` over `points(9)`. Each point's WAR is:
  1. shifted by the penalty's WAR equivalent;
  2. sent through the ladder and back (`fv_from_peak_war(…, war_floor = sat_bot)` then `peak_war_from_fv(…)` without the floor);
  3. lerped toward `peak_war_from_score(composite)` (the composite -> WAR table, not the run spine) by stat confidence;
  4. blended toward the same table WAR by the near-maxed blend (composite / ceiling > .7, table WAR lower);
  5. blended toward MLB stat_war by the capped stat weight.

The per-point surplus is priced on the same per-point WAR.

**Rebuild check.** fv_continuous is rebuilt exactly from the stored inputs (0.00 in every league). The stored peak_war is rebuilt within 0.02 grade points (resid).

**fv_from_peak_war(peak_war) - fv_continuous, hitters:**

| league | n | mean | p10 | p50 | p90 |
|---|---|---|---|---|---|
| vMLB | 5,663 | -7.78 | -15.00 | -8.08 | -0.11 |
| PPL | 4,017 | -4.43 | -9.25 | -4.20 | -0.04 |
| eMLB | 4,258 | -8.16 | -12.33 | -8.58 | -2.85 |

Pitchers: mean -8.15 / -3.02 / -2.99. The pitcher gap is the floor alone; there is no ladder round trip and no table WAR.

**Mean step, in grade points, by fv_continuous tier** (floor / round trip / stat-confidence lerp / near-maxed):

| tier | vMLB | PPL | eMLB |
|---|---|---|---|
| 35-40 | -7.55 / -1.05 / .00 / .00 | -4.78 / -0.23 / +.01 / .00 | -9.03 / +0.34 / +.02 / .00 |
| 45-50 | -0.40 / -0.02 / +.05 / -.03 | -0.84 / -0.08 / +.04 / .00 | -1.29 / +0.08 / +.09 / -.03 |
| 50-55 | -0.04 / .00 / +.06 / -.03 | -0.20 / .00 / +.15 / .00 | -0.16 / .00 / +.19 / -.07 |
| >= 55 | .00 / .00 / +.02 / -.09 | .00 / .00 / +.11 / .00 | .00 / .00 / .00 / -.04 |

The 9-point quadrature and the stat-WAR blend are ≤ 0.01 on average.

**Worked examples (vMLB):**

| player | case | floored mean | stored peak_war | fv(peak) | fv_continuous | difference and cause |
|---|---|---|---|---|---|---|
| Davis (63464; C 24 AAA, tool = composite = ceiling 57, point mass, sc .10, 77 PA, no penalty) | point mass | 3.11 | 3.02 | 55.46 | 55.81 | -0.35: near-maxed blend -0.33 (realization 1.00, so blend weight 1, table WAR 3.02 replaces the run-spine 3.11), sc lerp -0.04 |
| Rosner (61056; CF 22 AAA, 55 / 62) | realization .89 | 3.04 | 2.98 | 55.31 | 55.52 | -0.22, all near-maxed (table WAR 2.98) |
| Nance (70002; C 20 College, 47 / 70) | realization .67, no blend | 2.57 | 2.58 | 53.22 | 53.18 | +0.04 (quadrature) |

The original item-6 gap (FV 57.3 at peak_war 3.10, §3aa era) is the same mechanism at a larger table-vs-spine gap.

**Verdict, under Thomas's rule (FV, surplus and the outcome panel share one distribution):**
1. **The floor is a designed difference, not a bug.** FV counts a bust as replacement; peak_war is deliberately the unfloored expected WAR, used to break FV-35 ties (`evaluation_store` ranking key; STATUS §3f, rank correlation -.04 without it). Surplus prices each point and floors the total at release, so it agrees with FV's treatment. The floor drives the population-wide divergence (-7.8 / -4.4 / -8.2 means), almost all below FV 45.
2. **The table-WAR blends are a bug.** The stat-confidence lerp and the near-maxed blend pull each distribution point toward `peak_war_from_score(composite)`, a second composite -> WAR mapping that the outcome distribution and FV never read. They also enter surplus.
   - Size, hitters (WAR, nearmax - trip):

     | league | n affected | mean | range | FV ≥ 45: n affected, mean |
     |---|---|---|---|---|
     | vMLB | 253 of 5,663 | -0.002 | -0.095 to +0.268 | 54 of 191, +0.012 |
     | PPL | 74 of 4,017 | +0.101 | -0.038 to +0.446 | 25 of 286, +0.108 |
     | eMLB | 126 of 4,258 | +0.064 | -0.049 to +0.338 | 15 of 49, +0.034 |

   - Minimal fix (not built): skip both blends when the point is priced from a distribution (`neutralize_prospect_risk = True`, already passed by `compute_prospect_expected_value`). The distribution already holds near-maxed and stat information: the gap and p_bust shrink, and the stat confidence fades p_bust.
   - Expected size: FV unchanged; peak_war and surplus move by the WAR changes above. Davis goes 3.02 -> 3.11 (+3% of his peak WAR; surplus moves at least that much, since salary is fixed), Rosner 2.98 -> 3.03.
3. **The round trip is a bug of small consequence.** `peak_war_from_fv` is called without the league `war_floor` that `fv_from_peak_war` used. A point below replacement is re-read on the default sub-40 ladder, scaled by the default floor (-2.0) ÷ the league floor (vMLB -1.4, PPL -1.39, eMLB -2.25).
   - Size: 3,000 / 2,202 / 3,205 hitters affected, mean -0.175 / -0.072 / +0.126 WAR; FV ≥ 45: 6 / 83 / 16, mean ≤ 0.054.
   - It changes only the stored peak_war of sub-replacement outcomes. Those points price at no surplus after the release floor. The ladder is monotone within a league, so the FV-35 tie order is kept.
   - Minimal fix (not built): pass `war_floor` through to `peak_war_from_fv` in the round trip, or price hitter points at their own WAR as pitchers do (`price_point_war`). The second option also changes the hitter year path, so it is not minimal.

## 3dd. Item 6 fixed; horizon test; hitter development on measured rows (prototype); expected PA by tier (failed) (Session 122; commit `d1f9e05`; prototype branch `wip/hitter-dev-paths` `905ef20`; copies `golden-pos-I6` (HEAD after Step 1), `golden-hp2` (prototype), `golden-pos-T4b` (tiered u); as-of `scorecard/new16` (HEAD), `new17b` (tiered u), `hp2asof` (prototype); reports `golden-pos-I6/{eb_I6_compare.txt,movers_I6.md,horizon.md,gate_I6.md,sc_new16.md}`, `golden-hp2/{hitter_paths.md,gate_hp2.md,sc_hp2.md}`, `golden-pos-T4b/{usage_tier_gate.md,tiered_u.diff,usage_tier_measure.py}`)

### Decisions recorded (Thomas, §3dd)

- **Item 6 is a bug.** The stat-confidence and near-maxed blends pulled each outcome point toward `peak_war_from_score(composite)`, a second composite -> WAR mapping that FV and the outcome distribution never use, so surplus priced a different WAR than FV. Fix approved (Step 1). The FV-35 floor gap is designed (§3f) and stays.
- **Usage basis U is rejected.** A flat factor cannot fit 650+ PA hitters (~1.0 of 600) and the rest (.67-.84). The held "expected PA by tier" item is unheld and is the fix (Step 4). HEAD keeps the current basis until then; S passed its gate with it and FV does not read u.
- **Hitter development coverage fails; pitchers pass.** Direction: move hitter development onto the pitcher per-year measured-row machinery (one engine for both), prototype only (Step 3), after the horizon test (Step 2).
- **Closure-mean cross-league divergence** (vMLB ~1.4x, PPL ~0.75x): no action; the D1 per-league rates cover it.

### Step 1: item 6 fix (commit `d1f9e05`)

`compute_player_value`:
- With `neutralize_prospect_risk` (the per-point outcome path, and the draft board's "If it works" price), the tool WAR is the FV's own ladder WAR. No stat-confidence lerp and no near-maxed blend toward the composite -> WAR table apply.
- A new `war_floor` argument passes the league's FV-20 floor to both `peak_war_from_fv` calls (the ladder and the reliever cap). `compute_prospect_expected_value`, `service.price_fv_point` and the batch's single-path call pass it.

Tests (`tests/evaluation/test_outcome_point_war.py`):
- stored peak_war equals the 9-point mean of the distribution (abs .006) and its mean (abs .05);
- FV does not depend on the pricing path;
- the non-neutralized single-path call keeps both blends;
- the round trip fv -> peak_war -> fv is exact at 10 WARs above and below replacement and 3 floors.

Docs are in the same commit, so the commit passes `check_docs --strict`. Full suite both orders (1566 passed), mypy clean. Architecture allow-list: 0.

**eval_baseline `eb-S` (pre-fix) -> `eb-I6` (fix), frozen `baseline-s112`:**

| league | FV / fv_continuous / fv_if_works / Bust % / Star % differing | players moved (all hitters) | hitter prospect surplus $M | pitcher prospect surplus $M | non-prospect surplus $M |
|---|---|---|---|---|---|
| vMLB | 0 / 0 / 0 / 0 / 0 | 3,380 | 21,179.7 -> 21,277.5 (+97.8) | 2,998.5 -> 2,998.5 | 28,704 -> 28,679 |
| PPL | 0 / 0 / 0 / 0 / 0 | 2,358 | 50.1 -> 50.0 | 41.7 -> 41.7 | 30.2 -> 30.1 |
| eMLB (ref) | 0 / 0 / 0 / 0 / 0 | 3,444 | 5,992.5 -> 5,983.3 | 4,694.8 -> 4,694.8 | 12,533 -> 12,510 |

**Movers.**
- **Largest peak_war movers:** FV-30 sub-replacement prospects, whose stored peak_war now reads the league's ladder (vMLB / PPL -2.00 -> -1.40, eMLB -1.99 -> -2.24). Their surplus is 0 before and after.
- **Largest surplus movers:** near-maxed prospects with some MLB time, whose composite-table WAR was above the chain WAR:
  - vMLB: Jeff Smith -$5.7M, Andy Lucas -5.2, Joe Turner -5.0, Elias Fernandez -3.3; Rusty Davis +4.0, Raul de Hoyos +2.7.
  - eMLB: Luis Lemus -3.6, Edgar Montes -3.5, Mike French -3.3.
  - PPL: up to -0.25 WAR, under $0.1M.
- Full lists of 20 per league are in `movers_I6.md`.

**Named (vMLB):**

| player | peak_war | surplus $M |
|---|---|---|
| Davis | 3.02 -> 3.11 | 124.6 -> 128.6 |
| Rosner | 2.98 -> 3.03 | 122.4 -> 124.7 |
| Read | 2.71 -> 2.75 | 114.8 -> 116.4 |
| Nance, Mead, Vallejos, Musser | unchanged | unchanged |

FV is unchanged for every player.

**Observation (not fixed; outside the approved scope).** One more composite-table reader remains on the per-point path: the year-path development projection (`has_development_room`, players with stat confidence > 0.1). It blends each year toward `peak_war_from_score(projected composite)`. It moves the year path, not peak_war.

### Step 2: horizon test (report; `horizon_test.py`, `golden-pos-I6/horizon.md`)

**D3-clean pairs.**
- No D3-clean chain of two consecutive one-year periods exists in any league (n = 0: vMLB's third year crosses the 2034-11 engine switch; PPL's only year-before chain crosses the 280-day gap; eMLB has none).
- So the strict 1-year vs 2-year test cannot run. Two substitutes were run:
  - PPL 1953-04-10 -> 1954-03-08 -> 1955-03-07, first year OUTSIDE D3. The gap pair shows no switch: hitting current median shift +1.25 vs a 2.00 threshold; peak-age regulars' change 0.000. Pitchers +0.00.
  - D3-clean half-year chains (vMLB 2033-10 -> 2034-03 -> 2034-10; PPL 1954-11 -> 1955-05 -> 1955-11).

**Unit.** The development unit of `development_rates`: hitters bat wOBA through the tool fit, pitchers the mean of the three tools. The stored composite is not used, because each snapshot's score was written by the model of its day. On the stored composite, the PPL half-year hitter composite gives rho -0.76 while every tool gives -0.02 to -0.10: an artefact.

| league | chain | type | unit | n | Var(a+b) / Var(one period) [90% CI] | corr(a, b) | reading |
|---|---|---|---|---|---|---|---|
| vMLB | half-year, D3 | hitters | current / potential | 6,397 | 1.90 [1.86, 1.93] / 1.92 [1.89, 1.95] | -0.05 / -0.05 | accumulates |
| vMLB | half-year, D3 | pitchers | current / potential | 5,935 | 1.82 [1.78, 1.86] / 1.90 [1.86, 1.93] | -0.09 / -0.06 | accumulates |
| PPL | year, 1st outside D3 | hitters | current / potential | 3,204 | 2.22 [2.16, 2.28] / 1.78 [1.72, 1.85] | +0.12 / -0.12 | accumulates |
| PPL | year, 1st outside D3 | pitchers | current / potential | 2,274 | 1.82 [1.75, 1.88] / 1.67 [1.60, 1.75] | -0.09 / -0.17 | accumulates |
| PPL | half-year, D3 | hitters | current / potential | 4,349 | 1.95 [1.91, 2.00] / 1.98 [1.93, 2.03] | -0.02 / -0.01 | accumulates |
| PPL | half-year, D3 | pitchers | current / potential | 3,002 | 1.99 [1.93, 2.04] / 2.16 [2.08, 2.23] | -0.01 / +0.08 | accumulates |

Per tool, the ratios are 1.53-2.27 with autocorrelation -0.27 to +0.14 (the report has the tables).

**Reading: changes accumulate (random walk).** Every development-unit CI excludes 1.3. The end-of-development spread from the closure Beta is therefore too narrow as well, not only the yearly path. Independent compounding of yearly rows is supported. Caveat: the strict D3 1-year/2-year n is 0; the year evidence is one PPL chain outside D3, and the D3 evidence is at a half-year horizon.

### Step 3: hitter development on measured per-year rows (prototype, kept as one commit `905ef20` on the local branch `wip/hitter-dev-paths`; nothing on `model/outcome-distribution`)

**What changed (prototype):**
- The hitter closure-Beta draw (stall atom p_bust + Beta(m, κ)) is replaced by the pitchers' path engine. The rows are per player-year (g, r) shares of the bat unit's gap (k = 1), measured with the same code:
  - `development_rates.hitter_rows` -> `tool_rates_from_obs(tools_list=("bat",), joint_defs=…)`;
  - per-season empirical marginals per band and age;
  - a joint sample of 128 rows per band.
- Rows are blended with a pooled vMLB + PPL hitter row prior (`development_prior_hitters.HITTER_ROW_PRIOR`, generated by `hitter_row_prior.py`, with leave-one-out). The per-league D1 weight w = S / (S + 2) is the same as pitchers'.
- The rows are drawn year by year, independently, to the last development age (`build_path_table`). Peak WAR = floor WAR + F (ceiling WAR - floor WAR) per path (`outcome_dist.hitter_path_outcome`, an `EmpiricalOutcomeDist`). FV, surplus, Bust % and Star % read it.
- Independent compounding is used because Step 2 reads accumulation. vMLB's rows come from one season; that is the same as pitchers.

**Shared functions (were pitcher-only):**
- `development_rates.joint_rows` (k ratings) and `tool_rates_from_obs` (rating list and joint definitions);
- `development_tools.rating_ages` / `rating_rates` (generic readers; `pitcher_tool_ages` / `pitcher_tool_rates` are now wrappers; `pitcher_slots`);
- `development_tools._key` (any k; written as a left fold, see the bug below), `correlations` (any k), `_map_rows` (no pairs when k = 1);
- `pitcher_dist.path_tables` / `table_for` (k from the rows), `rows_for_age` and `development_paths.build_path_table` (unchanged).

**New hitter-side code:**
- `development_rates.hitter_rows`, `service.hitter_row_rates`, `service.hitter_path_tables`, `evaluation_run.hitter_paths_for`, `outcome_dist.hitter_path_outcome`;
- the `fv.calc_fv_with_dist(hitter_paths=…)` branch.

**Hitter-only code the prototype makes dead (not deleted in the prototype):**
- the Beta branch of `outcome_dist.outcome_distribution`;
- `outcome_dist.bust_probability`;
- `OUTCOME_PRIOR` `kappa`, `bust_*`, `closure_cap` / `closure_floor`;
- `OutcomeDist` for hitter prospects (the display rebuild `prospect_valuation.prospect_dist` still builds the Beta: not wired in the prototype);
- `development.closure_by_age` as the outcome mean (the value path's development projection still reads `closure_between`).

The stat-confidence fade of p_bust has no analogue: pitchers have none.

**Bug found and fixed in the prototype.** Generalising `_key` with `sum()` changed every pitcher joint sample, because Python 3.12's compensated `sum` rounds differently and reorders ties. Written as a left fold, pitchers are byte-identical.

**Build.** Each frozen `baseline-s112` league gets its hitter rows added to `development_rates.json` (`hitter_paths_prepare.py`; the pitcher node is untouched), then the real pipeline runs (init_schema -> calibrate -> engine -> fv_calc -> validation, plus one fv_calc as the HEAD copies get).

**Coverage, held out** (rows of the prior without the league's own seasons, the §3cc protocol):

| league | HEAD (§3cc) > p90 / < p10 / mean PIT | prototype > p90 (se) | < p10 (se) | mean PIT | as run (own seasons in) > p90 / < p10 / PIT |
|---|---|---|---|---|---|
| vMLB | 34.9 / 30.3 / .519 | **18.9 (0.5)** | 10.7 (0.4) | .529 | 16.8 / 11.1 / .519 |
| PPL | 22.4 / 36.1 / .413 | 7.5 (0.3) | 10.1 (0.3) | .478 | 9.6 / 11.0 / .492 |

**Evaluations (golden-pos-I6 -> golden-hp2):**

| league | pitchers differing | hitter prospect fv_continuous mean | FV 50+ / 55+ / 60+ | hitter prospect surplus $M | fv_c up / down / same | full-tier moves |
|---|---|---|---|---|---|---|
| vMLB | 0 of 6,750 | 35.92 -> 35.92 | 89 / 15 / 1 -> 92 / 16 / 1 | 21,268 -> 20,896 | 881 / 639 / 3,805 | 132 |
| PPL | 0 of 3,279 | 36.83 -> 36.63 | 95 / 7 / 1 -> 79 / 7 / 1 | 51.7 -> 46.6 | 990 / 1,538 / 1,154 | 380 |
| eMLB (ref) | 0 of 5,322 | 35.06 -> 35.14 | 13 / 5 / 1 -> 14 / 6 / 1 | 5,974 -> 6,409 | 1,105 / 576 / 2,222 | 159 |

**Top-100 prospect position mix (HEAD -> prototype):**
- vMLB: C 11 -> 11, SS 13 -> 11, CF 7 -> 8, COF 28 -> 30, SP 8 -> 7 (others unchanged).
- PPL: C 1 -> 3, 2B 13 -> 16, 3B 5 -> 3, COF 15 -> 12, 1B 1 -> 0, SP 56 -> 57.

Per-position tables and the 30 largest moves per league are in `hitter_paths.md`.

**Largest moves.**
- vMLB, up: 23-year-olds with big gaps (Chuck Sorrell COF 40 / 69: FV 40 -> 45, Star % 0.1 -> 5.5). The Beta mean at 23 was near the closure floor; the rows still close gaps at 23.
- PPL, down: draft-age high-ceiling hitters (FV 50 -> 45 by about 1.5 continuous points, Star % roughly halved).

**Named (vMLB, fv_continuous / Star %):**

| player | fv_continuous | Star % |
|---|---|---|
| Nance | 53.2 -> 53.4 | 13.7 -> 9.2 |
| Rosner | 55.5 -> 55.7 | – |
| Read | 54.2 -> 54.4 | – |
| Vallejos | 48.9 -> 48.7 | – (Bust % 16.4 -> 11.3) |
| Davis, Mead, Musser | unchanged (no gap) | – |

**Star gate** (definition (ii), prospect sub-pool, share-adjusted T_sub(4)):

| league | hitters, unmatched | hitters, horizon-matched | starters |
|---|---|---|---|
| vMLB | 0.06 -> 0.06 | 0.01 -> 0.02 | unchanged |
| PPL | 0.46 -> 0.38 | 0.08 -> 0.15 | unchanged |
| eMLB (ref) | – | 0.05 -> 0.08 | unchanged |

**Backtest guardrail** (scorecard section 2, Spearman, hitters; HEAD `new16` -> prototype `hp2asof`, floor-only beside):

| league | pop | outcome | n | FV | floor-only | surplus |
|---|---|---|---|---|---|---|
| vMLB | org | tool grade change | 2,794 | .101 -> .072 | -.021 | .120 -> .078 |
| vMLB | org | share of gap closed | 2,794 | .116 -> .095 | .159 | .102 -> .071 |
| vMLB | org | MLB arrival | 3,355 | .227 -> .230 | .250 | .243 -> .245 |
| vMLB | amateur | share of gap closed | 1,410 | -.038 -> -.026 | .261 | -.045 -> -.035 |
| PPL | org | MLB arrival | 1,301 | .218 -> .222 | .241 | .201 -> .202 |
| eMLB (ref) | org | share of gap closed | 3,019 | .188 -> .170 | .165 | .173 -> .160 |

The pitcher rows are identical. PPL has no progress outcome (the 280-day gap).

**Rule:**
- (a) FAILS: vMLB above p90 is 18.9% (outside 6-14%); PPL 7.5% / 10.1% and vMLB below p10 10.7% pass.
- (b) PASSES: pitchers are byte-identical in all three leagues.
- (c) FAILS in PPL: 23 of 95 HEAD FV 50+ hitter prospects (24.2%) drop a full tier. vMLB is 2 of 89 (2.2%).
- The PPL drops are all 16-20-year-old draft / short-season hitters, ceiling 60-66, fv_continuous 47.5-49.0 -> 46.0-47.4 (about -1.5, crossing the 47.5 rounding line). The list is in `hitter_paths.md` for the eye test.
- The vMLB miss of (a) is the cross-league transfer: vMLB develops about 1.4x the PPL-only prior (§3cc closure table). With its own season in (w = 1/3) it is still 16.8%.

Nothing is committed on `model/outcome-distribution` from this step.

### Step 4: expected PA by tier (FAILED; nothing committed; patch `golden-pos-T4b/tiered_u.diff`)

**Tiers.** By the hitter's MLB PA in the last complete season (stints summed, pitcher seasons of 20+ IP excluded):

| tier | definition and reason |
|---|---|
| 1-299 | bench, call-ups |
| 300-449 | part-time (300 = the anchor floor) |
| 450-599 | the former ex-ante regular threshold up to the basis |
| 600-649 | a full basis season |
| 650+ | full-time |
| none | MLB PA before, none in the prior season |
| rookie | no MLB PA |

- Each tier's raw value = mean next-season PA ÷ 600 over the last 8 complete seasons, zeros included as before, capped at 1. It is shrunk with k = 300 toward its pooled prior, the mean of the three frozen leagues' raw values. I read "pooled-tier value" as the cross-league value of the same tier, as the flat u was shrunk. Shrinking toward the league's all-tier mean would pull the 650+ tier to about .88.
- **Rookie** = next-season PA ÷ 600 of hitters in the season after their debut season (debut after the first stored season). The ramp already covers the debut year (0.60).
- "Last complete season" = the latest season whose MLB PA total reaches 90% of the median earlier season. The first build used `perf_season`, which reads the games table. The as-of copies' games run past their ratings date, so PPL read the empty 1953 season and put every hitter in `none`. That build was discarded.

| tier | vMLB raw (n) | PPL raw (n) | eMLB raw (n) | prior |
|---|---|---|---|---|
| rookie | .553 (672) | .171 (510) | .495 (670) | .406 |
| none | .250 (299) | .068 (597) | .194 (323) | .171 |
| 1-299 | .394 (1,093) | .202 (1,536) | .350 (1,425) | .315 |
| 300-449 | .564 (469) | .556 (259) | .534 (543) | .551 |
| 450-599 | .724 (819) | .698 (374) | .738 (860) | .720 |
| 600-649 | .861 (401) | .872 (198) | .889 (405) | .874 |
| 650+ | .966 (454) | .994 (170) | 1.000 (484) | .987 |

**Held-out value-path WAR (new16 -> new17b) and golden copies (golden-pos-I6 -> golden-pos-T4b):**

| league | section | n | MAE | bias | worst all-hitter band | worst position band |
|---|---|---|---|---|---|---|
| vMLB | 1 (130+ PA) | 152 | 1.159 -> 1.217 (**+0.058**) | -0.45 -> -0.00 | **+0.67** | **+0.68** |
| vMLB | 1b (all, zeros in) | 262 | 1.132 -> 0.943 (-0.190) | -0.72 -> -0.23 | +0.67 | +0.33 |
| PPL | 1 | 139 | 1.265 -> 1.254 (-0.011) | +0.14 -> +0.88 | **+1.24** (2-3) | **+1.06** |
| PPL | 1b | 311 | 1.162 -> 0.762 (-0.401) | -0.53 -> +0.20 | +0.74 | +1.08 |
| eMLB (ref) | 1 | 222 | 1.682 -> 1.599 (-0.083) | -0.43 -> -0.04 | +0.50 | +1.07 |
| eMLB (ref) | 1b | 310 | 1.240 -> 1.037 (-0.204) | -0.54 -> -0.16 | +0.04 | +0.80 |

| league | hitter prospect surplus | MLB hitter surplus |
|---|---|---|
| vMLB | $22,383M -> $10,313M | $16,792M -> $12,133M |
| PPL | $57M -> $14M | $13M -> $7M |
| eMLB (ref) | $6,181M -> $2,437M | $7,914M -> $4,769M |

- FV / fv_continuous: 0 differences in every league.
- The arbitration fit coefficients are unchanged.

**Rule: FAIL.**
- (a) fails in vMLB section 1 (+0.058).
- (b) fails in vMLB (+0.67) and PPL (+1.24).
- (c) fails in both.
- The source edits are reverted. The patch and the measurement script are kept with the copy.

**Mechanism.**
- The all-hitter error falls sharply: section 1b MAE -0.19 / -0.40, bias toward 0. But 130+ PA hitters who were low-tier the year before are now under-projected (PPL 2-3 WAR band gap -0.17 -> +1.41).
- Tiering on last season's PA predicts next season's usage on average but penalises the part-timers who then play.
- The tier also applies to every future year. A prospect with a call-up's 1-299 PA, or none, carries u .2-.4 over his whole path, which is why prospect surplus halves. This is a design question for the next attempt (tier for the next season only, then revert toward the regular value), not a fit.

## 3ee. Year path on the chain; inert PAC removed; row engine reconciled; usage by tier transitions (failed) (Session 122; commits `07b0f0e`, `22427e6`; wip `c92d734`; copies `golden-pos-H2` (HEAD after Steps 1-2), `golden-pos-T5` (transition u); as-of `scorecard/new18h` / `new18t`; reports `eb-Y1/movers_Y1.md`, `golden-hp2/row_recon.md`, `golden-pos-T5/{usage_trans_gate.md,transition_u.diff,test_usage_transitions.py}`)

### Decisions recorded (Thomas, §3ee)

- **Item 6 CLOSED** (`d1f9e05`).
- **Horizon result accepted.** Changes accumulate (Var ratio 1.8-2.2, autocorrelation -0.17 to +0.12). Independent compounding of yearly rows is supported, and the old closure engine's end-of-development spread is too narrow as well. This is recorded as a mechanism for the thin star tail. (Step 3 below qualifies it for the row engine as built: compounding ten independent measured years gives a NARROWER spread of the share closed than the stall atom + Beta(κ 4) at ages 16-20.)
- **Hitter row engine** (`905ef20`): not committed and not yet eye-tested. Rules (a) and (c) stay as written. Step 3 first tests whether the mean drop is a definitional mismatch with the measured closure table.
- **Tiered u (T4b): rejected as built.** The failure is structural: a one-season tier is applied to every future year. Step 4 replaces it with a measured tier-transition projection.

### Step 1: year-path development on the chain (commit `07b0f0e`)

`compute_player_value(floor_war=…)`: a developing outcome point (stat confidence > 0.1, gap left, before the end of development) projects its years from the distribution's floor WAR toward the point's own WAR, by the league closure. The composite -> WAR table is not read. The development gate (start WAR >= 0.6 peak) reads the same floor. `compute_prospect_expected_value` passes `dist.floor_war`; `service.price_fv_point` passes the chain WAR of the composite.

Tests: the year path and peak_war do not move when the composite -> WAR table changes; a lower floor lowers the early years and not peak_war; without the floor the table projection is kept. Docs are in the same commit. The suite passes in both orders (1567), mypy and `check_docs --strict`. Allow-list 0.

**eval_baseline `eb-I6` -> `eb-Y1`:**

| league | FV / fv_continuous / odds / peak_war / risk differing | players moved | hitter prospect surplus $M | pitchers, non-prospects |
|---|---|---|---|---|
| vMLB | 0 / 0 / 0 / 0 / 0 | 6 | 21,277.5 -> 21,250.9 | unchanged |
| PPL | 0 / 0 / 0 / 0 / 0 | 6 | 50.0 -> 49.9 | unchanged |
| eMLB (ref) | 0 / 0 / 0 / 0 / 0 | 8 | 5,983.3 -> 5,950.1 | unchanged |

Rule: PASS (only surplus moves). Every mover is listed (fewer than 20 per league), all down:
- vMLB: Phil Vandegrift -$14.1M, Elias Fernandez -5.2, Mike Rose -2.4, Eric Markum -2.3, Kenneth Sutton -1.4, Steve Sommers -1.2.
- eMLB: Druw Jones -9.7, Chris Hinojosa -6.5, Ben Pugh -6.0, Russell Mathis -5.3, Jamie Kluza -3.0, Rico Washington -1.8, Edgar Montes -0.7.
- PPL: six players, each under $0.1M.

Named (Nance, Davis, Rosner, Read, Mead, Vallejos, Musser): unchanged.

**Remaining readers of `peak_war_from_score` / `COMPOSITE_TO_WAR`:**

| reader | role | intended |
|---|---|---|
| `player_value.compute_player_value` `composite_war` | the established player's tool projection (fv_continuous 0), blended with stat_war by the capped stat weight | yes: the established-player stat blend |
| same, on the single-path call | a prospect without a distribution (a league without run-space calibration, an FV what-if): stat-confidence lerp, near-maxed blend, development projection | yes: no chain exists there |
| `outcomes.hitter_outcome_probs` `pos_avg_war` | the outcome panel's "position average" marker (score 52, default table) | display only, outside the stat blend; could move to the chain |
| `web/queries.get_prospect_comps` (`service.war_from_score`) | MLB comps' WAR for the comp match | display only, outside the stat blend; could move to the chain |
| `calibrate` | writes `COMPOSITE_TO_WAR` | feeds the rows above |

### Step 2: inert PAC / stat-risk removal (commit `22427e6`)

**Removed:** `fv.compute_performance_adjusted_ceiling`, `fv.compute_stat_risk_modifier`, the `stat_risk_modifier` argument of `calc_fv_with_dist` and its `_stat_risk_modifier` key, `evaluation_run._apply_milb_context`, and the `MILB_LEVEL_DISCOUNTS` / `MILB_NORM_AGES` reads of the FV pass. No test exercised them (none removed, none added).

**eval_baseline `eb-Y1` -> `eb-Y2`:** 0 differing rows of 14,099 / 8,379 / 11,051; the metrics files are identical. Rule: PASS.

D8 note added in tasks.md: the hitter performance-modifier question stays open, decided by the held-out pinball test as for pitchers.

**Not removed (out of scope):**
- `data.milb.load_milb_stat_seasons` and `EvalEnv.milb_averages` have no reader left.
- The engine's own MiLB Step 2 blend (`evaluation_engine`, non-run-space players) also reads the never-written `MILB_LEVEL_DISCOUNTS` and is inert.

### Step 3: row engine vs the closure table (wip `c92d734`, `row_closure_recon.py`, `golden-hp2/row_recon.md`)

**Mean share of the gap closed by 27 (production, blended):**

| start age | vMLB (i) closure / (ii) rows / diff | own-league diff [90% CI] | PPL (i) / (ii) / diff | own-league diff [90% CI] |
|---|---|---|---|---|
| 16-17 | .416 / .411 / -.006 | -.002 [-.045, +.038] | .424 / .410 / -.014 | -.005 [-.042, +.031] |
| 18 | .433 / .424 / -.009 | +.006 [-.041, +.036] | .443 / .433 / -.009 | -.003 [-.040, +.033] |
| 19 | .441 / .436 / -.005 | -.026 [-.047, +.031] | .455 / .445 / -.010 | -.044 [-.038, +.022] |
| 20 | .418 / .426 / +.007 | -.002 [-.048, +.046] | .433 / .432 / -.001 | -.013 [-.040, +.042] |
| 21 | .355 / .361 / +.005 | -.015 [-.035, +.067] | .368 / .378 / +.010 | -.011 [-.030, +.048] |
| 22 | .268 / .299 / +.031 | +.048 [-.006, +.106] | .276 / .313 / +.037 | +.032 [-.010, +.077] |
| 23 | .156 / .225 / +.068 | **+.106 [+.043, +.159]** | .158 / .235 / +.077 | **+.058 [+.018, +.106]** |
| 24 | .047 / .143 / +.096 | **+.119 [+.071, +.164]** | .046 / .146 / +.100 | **+.103 [+.056, +.132]** |
| 25 | .000 / .087 / +.087 | **+.083 [+.053, +.120]** | .000 / .084 / +.084 | **+.096 [+.064, +.131]** |

- eMLB (prior only) follows the same pattern: -.002 to +.017 at 16-21, +.039 to +.105 at 22-25.
- n per age: 540-1,745 (vMLB), 854-2,228 (PPL).
- The bootstrap CI is over players (200 resamples). Each resample includes Monte Carlo noise of about ±.03 (128 paths), so a CI can sit off its point estimate (PPL 19).

**Ages 16-21: no mean mismatch** (CI includes 0 everywhere). **Ages 23-25: the row engine closes more** (CI excludes 0).

**Mechanisms (own-league engine, mean share at 23 / 24 / 25; vMLB, then PPL):**

| switch | vMLB | PPL | effect |
|---|---|---|---|
| (i') chain | .159 / .042 / .000 | .159 / .052 / .000 | – |
| (ii') rows as built | .290 / .162 / .078 | .231 / .152 / .098 | – |
| (d) no bound at 0 on a path | .108 / -.082 / -.115 | .115 / -.020 / -.046 | **removes the whole excess** |
| (c) raises ignored | .288 / .162 / .078 | .228 / .149 / .098 | ≤ .003 at 23+; -.02 to -.03 at 16-20 |
| (e) gap-weighted draws | .266 / .159 / .076 | .235 / .146 / .087 | ≤ .03 |
| (a) no top-1% trim | .304 / .176 / .096 | .255 / .169 / .111 | +.015 to +.03 at every age; both sources already trim |

- **(b) frame / re-grade:** none. Both engines read the same `collect` observations (switch and gap exclusions, noise correction).

**Cause: (d), the floor.**
- The closure chain floors the per-age MEAN growth at 0 (`effective_closure`: max(0, growth)). The row engine floors each PATH's progress at 0 ("a path never ends below the current rating").
- From 22 on, the measured mean growth is near or below zero (noise-corrected declines). The chain then counts nothing, while the paths keep the positive draws and cut the negative ones.
- Neither floor is the measured unbounded mean (at 24-25 it is negative). This is a definitional difference in where the floor sits, not a bug in either engine.
- I did not change it on the wip branch:
  - The FV invariant needs a per-path floor.
  - The (c) drops are at ages 16-20, where the means agree, so this change cannot fix them.

**Spread (the real difference at 16-20):**

| league | ages | row engine sd | stall atom + Beta(κ 4) sd, p_bust .25 | stall atom + Beta(κ 4) sd, p_bust 0 |
|---|---|---|---|---|
| vMLB | 16-20 | .23-.25 | .31-.32 | .22 |
| PPL | 16-20 | .23-.26 | .31-.32 | .22 |

- Row-engine p90 is .72-.78, and only 0.6-2.0% of paths close the whole gap.
- At these ages most prospects carry a stall mass of .2-.35, so ten compounded independent years give a narrower end distribution than the hand-set prior. The FV floored mean is convex where the floor WAR is below replacement (tool 20-30 draftees), so the narrower spread lowers FV.

**Ablation** (A rows as built / B rows with each start age's progress shifted additively, then bounded, until its mean equals the closure table / C closure table as now):

| players | fv_continuous A / B / C | FV | Star % A / B / C |
|---|---|---|---|
| the 23 PPL FV-50 → 45 drops (ages 16-20, ceiling 60-66) | 46.0-47.4 / 46.5-47.9 / 47.5-49.0 | 3 of 23 back to 50 under B | 1.4-3.9 / 2.0-3.9 / 0.1-8.6 |
| Nance | 53.4 / 53.2 / 53.2 | 55 / 55 / 55 | 9.2 / 8.6 / 13.7 |
| Vallejos | 48.7 / 48.9 / 48.9 | 50 / 50 / 50 | 0 / 0 / 0 (Bust 11.3 / 10.5 / 16.4) |
| Rosner | 55.7 / 55.5 / 55.5 | 55 | 0 |
| Read | 54.4 / 54.2 / 54.2 | 55 | 0 |
| Davis, Mead, Musser | identical (no gap) | – | – |

- For the 23 drops, matching the mean recovers about 0.4 of the 1.1-1.6 point drop; the rest is the spread.
- vMLB also has two drops (Sean Hodges, Dan Mendez: 47.5-47.6 -> 46.8-47.0, Bust % 29-28 -> 26-18).
- The A column was rebuilt from stored inputs and reproduces the stored fv_continuous exactly.

**vMLB rate check.** Each PPL-only row's growth share is multiplied by vMLB's own trimmed growth over the PPL-only prior's growth at that age (17 1.17, 18 0.82, 19 1.39, 20 1.36, 21 1.39, 22 1.33, 23 1.09, 24 0.86, 25-26 1.00), bounded by 1 + revision:

| rows | > p90 | < p10 | mean PIT |
|---|---|---|---|
| as built | 18.9% | 10.7% | .529 |
| growth scaled | **13.4%** | 10.7% | .500 |

**The spread is calibrated; the vMLB miss of rule (a) is the league's development rate.**

**No definitional fault was found** that explains the young-age FV drops, so the §3dd Step 3 table was not re-run. The drops come from the end-of-development spread (rows narrower than the stall + Beta prior) plus about 0.4 points of mean at 16-20.

### Step 4: usage by measured tier transitions (FAILED; nothing committed; patch `golden-pos-T5/transition_u.diff`)

**Model:**
- **States:** `none` (no line in the last complete season; a hitter with no MLB PA also starts here), `rookie` (the last season was his debut), and the PA bands of T4b.
- **Rows:** per origin state, the next-season state distribution and u = mean next-season PA ÷ 600 (capped at 1), over the last 8 complete seasons, zeros included. A row shrinks toward the pooled three-league row by n / (n + 300). Exits (no later line) are not counted.
- **Projection:** year 1 is the state's u; year t is the state distribution after t − 1 transitions times the states' u.
- **Ramp interaction:** a hitter with no MLB PA gets u = 1 while the debut ramp applies (the ramp alone carries his playing time), then the transitions from `none`. Everyone else gets the projected u in every year (the ramp also applies where stat confidence is low, as the flat u did). This avoids counting playing time twice for prospects.

**Projected u by year (vMLB):**

| state | n | year 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| none | 291 | .213 | .362 | .439 | .482 | .507 | .522 |
| rookie | 671 | .510 | .534 | .539 | .541 | .542 | .542 |
| 1-299 | 679 | .359 | .437 | .481 | .506 | .521 | .530 |
| 300-449 | 377 | .541 | .524 | .529 | .534 | .537 | .539 |
| 450-599 | 712 | .718 | .633 | .591 | .570 | .558 | .552 |
| 600-649 | 363 | .861 | .732 | .654 | .609 | .582 | .566 |
| 650+ | 431 | .972 | .825 | .720 | .651 | .608 | .582 |

PPL converges to about .38-.52 and eMLB to about .48-.59 (tables in the report).

**Held-out (new18h -> new18t) and golden (golden-pos-H2 -> golden-pos-T5):**

| league | section | MAE | bias | worst all-hitter band | worst position band |
|---|---|---|---|---|---|
| vMLB | 1 (130+ PA) | 1.160 -> 1.203 (**+0.043**) | -0.45 -> +0.24 | +0.04 | **+0.85** (CF all) |
| vMLB | 1b | 1.132 -> 0.960 | -0.72 -> -0.12 | -0.15 | +0.68 |
| PPL | 1 | 1.265 -> 1.249 | +0.14 -> +0.87 | **+1.24** (2-3) | **+0.91** |
| PPL | 1b | 1.162 -> 0.793 | -0.53 -> +0.17 | +0.75 | +1.08 |
| eMLB (ref) | 1 | 1.682 -> 1.643 | -0.43 -> +0.24 | +1.28 (>= 4) | +1.72 |
| eMLB (ref) | 1b | 1.240 -> 1.056 | -0.54 -> +0.03 | +0.80 | +1.46 |

**Failing bands:** every one is UNDER-projection after.
- vMLB SS (all bands) and CF.
- PPL all-hitter 2-3 and 3-4; SS, 2B, 3B and COF at 1.5-3 and >= 3.
- eMLB >= 4, and C / SS / CF >= 3.

**Other effects:**
- FV / fv_continuous: 0 differences. Hitter arbitration coefficients unchanged.

| league | hitter prospect surplus | MLB hitter surplus |
|---|---|---|
| vMLB | $22,356M -> $17,617M | $16,792M -> $10,351M |
| PPL | $57M -> $40M | $13M -> $6M |
| eMLB (ref) | $6,148M -> $4,797M | $7,914M -> $4,226M |

| named (vMLB) | surplus $M |
|---|---|
| Davis | 128.6 -> 62.8 |
| Mead | 65.8 -> 26.3 |
| Rosner | 124.7 -> 104.1 |
| Read | 116.4 -> 96.5 |
| Nance | 93.4 -> 76.5 |
| Vallejos | 64.1 -> 52.1 |
| Musser | 10.6 -> 8.5 |

**Rule: FAIL.**
- (a) fails in vMLB section 1.
- (b) fails in PPL.
- (c) fails in vMLB and PPL.
- The source is reverted; the patch and its tests are kept with the copy.

**Mechanism: the chain is quality-blind.**
- Every state converges to the league's pooled usage (.52-.58 vMLB). So a 650+ regular is projected at .58 by year 6, and a good hitter with a cup of coffee is projected as a bench player: Davis (53 + 24 PA in 2033-34) is state `1-299`; Mead (10 PA in 2033, none in 2034) is `none` with MLB PA, so he gets no ramp exemption and starts at u .21.
- Realized usage depends on how good the hitter is. The matrix pools good and bad hitters in the same PA band, so it under-projects every good hitter: all failures are under-projection, concentrated at 1.5+ WAR.
- A next attempt would need the transitions conditioned on talent (e.g. projected WAR band × PA band), not PA alone.

## 3ff. Dead MiLB path removed; display readers on the chain; row engine shipping configuration (rule FAILED, eye test pending); talent-conditioned usage (FAILED, flat u final) (Session 122; commits `1db75bf`, `3297d66`; wip `5fd1ec9` (merge), `967a957` (scripts); copies `golden-hp3` (shipping configuration), `golden-pos-T6` (conditioned u); as-of `scorecard/hp3asof`, `scorecard/new19t`; HEAD comparison copies `golden-pos-H2`, `scorecard/new18h`)

### Decisions recorded (Thomas, §3ff)

- **Correction to the §3ee framing.** The horizon result does NOT show that the old engine's end-of-development spread was too narrow. At ages 16-20 the stall + Beta(κ 4) prior is wider (sd .31) than the compounded measured rows (.23-.26). What was too narrow was the derived one-year step (X = r·F). The rows are the better-evidenced end spread; the stall / Beta shape was never validated at the end.
- **The 23 PPL drops** are a spread effect through FV's replacement floor, not a definitional fault. They go to Thomas's eye test on the shipping configuration (Step 3), not the prototype.
- **Ages 23+:** the closure means come from the measured backtest. The row engine keeps the per-path floor; its 23+ mean is matched to the measured closure, and the rows supply the spread. As built, the closure is `development.development_closure(ctx.development_rates, "hitter")` (DEVELOPMENT_PRIOR blended with the league's own seasons). OUTCOME_PRIOR no longer holds a closure table, because `closure_cap_by_age` was retired.
- **Usage:** one more design (Step 4). If it fails the rule, the flat u is FINAL and the item closes. It failed; the item is closed.

### Step 1: dead MiLB stat path removed (commit `1db75bf`)

Removed `data/milb.py` (`load_milb_stat_seasons`), `EvalEnv.milb_averages`, and the engine's MiLB Step 2 blend with its `MILB_LEVEL_DISCOUNTS` reads (`evaluation_engine._load_milb_stat_seasons` / `_load_milb_averages`). Docs and STRUCTURE.md in the same commit.

eval_baseline `eb-Y2` -> `eb-Y3`: 0 differing rows of 14,099 / 8,379 / 11,051; metrics identical. Rule: PASS.

### Step 2: display readers on the chain WAR (commit `3297d66`; report `golden-pos-H2/display_moves.md`)

- `service.chain_war_of_score`, `position_average_war`, `comp_war` replace `war_from_score`. Hitters read `outcome_dist.score_to_war`; pitchers read the run spine at 52 stuff / movement / control (marker) and the stored spine `tool_war` (comps).
- `outcomes.hitter_outcome_probs` / `pitcher_outcome_probs` take `pos_avg_war`; `prospect_valuation.stored_outcome_display` passes it; `web/queries.get_prospect_comps` uses `comp_war`. Tests `tests/evaluation/test_display_chain.py`.
- eval_baseline `eb-Y3` -> `eb-Y4`: 0 rows differ (FV, fv_continuous, odds, peak_war, surplus byte-identical). Suite 1570 in both orders. Rule: PASS.

**Position-average marker (WAR), before (table at 52) -> after (chain at 52):**

| league | hitters (every position) | SP | RP |
|---|---|---|---|
| vMLB | 2.1 -> 1.9 | 1.8 -> 2.6 | 0.6 -> 0.7 |
| PPL | 2.1 -> 2.3 | 1.8 -> 3.4 | 0.6 -> 0.5 |
| eMLB (ref) | 2.1 -> 1.5 | 1.8 -> 2.2 | 0.6 -> 0.5 |

**Comp WAR, named (vMLB):** Mead 2.08 -> 1.88, Musser 1.40 -> 0.72, Rosner 2.20 -> 2.63, Vallejos 0.68 -> -0.01, Read 2.16 -> 2.38, Davis 2.60 -> 3.11, Nance 1.40 -> 0.72. The 10-player samples per league are in the report.

**Remaining readers of `peak_war_from_score` / `COMPOSITE_TO_WAR` (all intended):** `player_value.compute_player_value` `composite_war` (the established-player projection, and the single-path call without a chain); the single-path development projection in the same function; `calibrate._calibrate_composite_to_war` (writes it); `war.py` (definition); the `surplus.py` re-export; tests.

### Step 3: row engine, shipping configuration (wip branch; nothing committed to the model branch)

**Configuration.** The league's D1-blended rows as the live build reads them; per-path floor kept; from 23 each age's growth is shifted by a constant so the mean share closed by 27 equals the measured closure; ages ≤ 22 unshifted (`service.hitter_path_tables_with_shifts`, `pitcher_dist.match_growth_to_closure`, `HITTER_ROW_MATCH_AGE = 23`). Model code is uncommitted on `wip/hitter-dev-paths`; patch `golden-hp3/row_match_model.diff`.

- Matching runs oldest-first and is bounded by 1 + revision. A target of 0 (ages 25-26) cannot be reached by a constant shift, so positive growth is set to 0 there and declines are kept.
- A path that STARTS before 23 draws the unmatched rows in every year. Applying matched rows inside young paths lowered young means by .03-.06 (`golden-hp3/row_match_spill.md`), which would have re-opened the 16-22 agreement.

**Shifts (growth share of the gap per year):**

| league | 23 | 24 | 25, 26 |
|---|---|---|---|
| vMLB | +0.0348 | -0.1054 | positive growth zeroed |
| PPL | +0.0356 | -0.1401 | positive growth zeroed |
| eMLB (ref) | +0.0491 | -0.1271 | positive growth zeroed |

After matching, every start age 23+ equals the closure exactly (.156 / .047 / 0 / 0 vMLB); 16-22 are unchanged (`golden-hp3/row_match.md`).

**FV effect of the 23+ choice alone** (`golden-hp2` unmatched vs `golden-hp3` matched; hitter prospects 23-25; `golden-hp3/row_match_fv.md`):

| league | n | mean fv_continuous (i) -> (ii) | rounded FV changes | largest moves |
|---|---|---|---|---|
| vMLB | 1,174 | 37.22 -> 37.07 (-0.16) | 34 | Sorrell 43.5 -> 41.2 (45 -> 40), Vargas -2.3, Delgado -1.7 |
| PPL | 722 | 37.62 -> 37.18 (-0.44) | 64 | Howard -3.0 (40 -> 35), Trainor 47.5 -> 44.7 (50 -> 45), McCullough -2.8 |
| eMLB (ref) | 1,095 | 35.69 -> 35.42 (-0.27) | 52 | Ross -4.3, Cardenas -3.6, Dantignac -3.3 |

Every one of the 10 largest moves per league is down: matching removes the per-path floor's 23+ excess.

**§3dd Step 3 table, HEAD (`golden-pos-H2`) -> shipping configuration (`golden-hp3`)** (`golden-hp3/hp3_report.md` held out, `hp3_report_blended.md` on the league's own blended, matched rows):

| league | > p90 held out / blended / vMLB-rate-scaled | < p10 held out / blended / scaled | mean PIT held out / blended | pitchers differing | FV 50+ full-tier drops |
|---|---|---|---|---|---|
| vMLB | **18.9** / **18.5** / 13.4 | 10.7 / 10.7 / 10.7 | .529 / .532 (scaled .500) | 0 of 6,750 | 2 of 89 (2.2%) |
| PPL | 7.5 / 11.5 / – | 10.1 / 10.8 / – | .478 / .509 | 0 of 3,279 | **23 of 95 (24.2%)** |
| eMLB (ref) | – | – | – | 0 of 5,322 | 0 of 13 |

- Hitter prospects (fv_continuous mean, FV 50+): vMLB 35.92 -> 35.88, 89 -> 88; PPL 36.83 -> 36.54, 95 -> 75; eMLB 35.06 -> 35.06, 13 -> 14.
- Hitter prospect surplus: vMLB $21,241M -> $20,357M; PPL $51.6M -> $44.9M; eMLB $5,940M -> $5,854M.
- The 30 largest moves are in the report. In vMLB they are 18-19-year-old HS / Rookie bats down 1.3-1.5 (Kurzman 45.1 -> 43.6); in PPL 17-year-old draftees down about 1.5 and 22-year-old AA / AAA bats up about 1.6 (Rodriguez 40 -> 45).
- The 23 PPL drops are the same players as in the prototype (ages 16-20, ceiling 60-66); the 23+ match does not touch them.

**Star gate** (definition (ii), sub-pool split; hitter prospects, ratio vs T_sub at K = 3 / 4 / 5; `golden-hp3/hp3_star.md`, `H2_star.md`): vMLB 0.00 / 0.01 / 0.02 -> 0.01 / 0.02 / 0.02; PPL 0.01 / 0.08 / 0.10 -> 0.06 / 0.13 / 0.13; eMLB 0.06 / 0.05 / 0.05 -> 0.10 / 0.07 / 0.07. Expected stars (K = 5): 0.59 -> 0.60, 2.25 -> 2.95, 1.81 -> 2.39. Pitchers and young MLB unchanged.

**Guardrail** (scorecard section 2, hitters, Spearman; `new18h` -> `hp3asof`; floor-only is the same in both):

| league | pop | outcome | FV HEAD -> new | floor-only |
|---|---|---|---|---|
| vMLB | org | tool grade change | .101 -> .106 | -.021 |
| vMLB | org | share of gap closed | .116 -> .125 | .159 |
| vMLB | org | MLB arrival | .227 -> .226 | .250 |
| vMLB | amateur | share of gap closed | -.038 -> -.026 | .261 |
| PPL | org | MLB arrival | .218 -> .219 | .241 |
| eMLB (ref) | org | share of gap closed | .188 -> .197 | .165 |

Floor-only still leads FV on gap share and arrival in vMLB and PPL, as at HEAD; the new configuration does not widen the gap anywhere.

**Rule: FAIL.**
- (a) fails in vMLB (> p90 18.9% held out, 18.5% blended). It passes when the rows carry vMLB's own development rate (13.4%). PPL passes.
- (b) passes.
- (c) fails in PPL (24.2%); vMLB passes (2.2%).
- Nothing is committed on the model branch. Eye test: `data/baselines/golden-hp3/eye_test.md` (TB top 10 hitter prospects plus the named players; top 20 per league with old and new rank; every FV 50+ full-tier drop; the 10 largest risers).

### Step 4: usage by talent-conditioned transitions (FAILED; nothing committed; patch `golden-pos-T6/conditioned_u.diff`)

**Model:**
- Matrix: (origin-season PA tier, the T5 states) × (WAR band of that season: < 0.5 / 0.5-1.5 / 1.5-2.5 / 2.5-3.5 / ≥ 3.5) -> next-season PA tier, per league, last 8 complete seasons, zeros included. Each row shrinks toward the pooled three-league row with k = 300. Tier u = mean next-season PA ÷ 600, capped at 1.
- **Band source, measured seasons:** season WAR per 600 PA regressed by PA, `600·war / (pa + 300)`, from the origin season only (never the outcome season). For state `none`, the last earlier season with a line. A cell with fewer than 30 pooled observations backs off to the nearest band of the same state with enough data, lower band first.
- **Value path:** year t uses the band of that year's projected full-season `war_rate`.
- **Prospects:** u = 1 during the debut ramp, then entry as `rookie` × the projected band. A hitter with < 130 MLB PA and a stored distribution uses the same rookie entry.

**Projected u by year, vMLB (band held for six years; all leagues and cells in `golden-pos-T6/usage_cond_gate.md`):**

| state | < 0.5: y1 / y3 / y6 | 0.5-1.5 | 1.5-2.5 | 2.5-3.5 | ≥ 3.5 |
|---|---|---|---|---|---|
| none | .19 / .35 / .38 | .21 / .46 / .52 | .29 / .61 / .68 | .29 / .66 / .80 | .29 / .67 / .84 |
| rookie | .34 / .38 / .39 | .60 / .55 / .54 | .82 / .73 / .70 | .91 / .87 / .85 | .92 / .91 / .90 |
| 1-299 | .31 / .38 / .39 | .39 / .50 / .53 | .49 / .65 / .69 | .49 / .71 / .81 | .49 / .73 / .85 |
| 300-449 | .47 / .40 / .39 | .52 / .52 / .53 | .66 / .68 / .69 | .71 / .79 / .83 | .70 / .81 / .87 |
| 450-599 | .59 / .42 / .39 | .70 / .57 / .54 | .76 / .70 / .70 | .87 / .85 / .85 | .93 / .90 / .89 |
| 600-649 | .69 / .44 / .39 | .83 / .61 / .54 | .87 / .74 / .70 | .98 / .89 / .86 | 1.00 / .94 / .91 |
| 650+ | .78 / .46 / .39 | .90 / .64 / .55 | .98 / .79 / .71 | 1.00 / .91 / .86 | 1.00 / .94 / .90 |

The talent conditioning works as designed: a high-band regular's year-3 u exceeds a low-band regular's (650+, ≥ 3.5 vs < 0.5: .94 vs .46), and a high-band rookie's year-1 u exceeds a low-band rookie's (.92 vs .34).

**Held-out (`new18h` -> `new19t`):**

| league | section | MAE | worst all-hitter band | worst position band |
|---|---|---|---|---|
| vMLB | 1 (130+ PA) | 1.160 -> 1.139 | **+0.31** (≥ 4: -0.27 -> -0.59, over-projected) | **+0.34** (SS < 1.5: +0.13 -> +0.46, under) |
| vMLB | 1b | 1.132 -> 0.997 | **+0.31** (≥ 4, over) | +0.26 |
| PPL | 1 | 1.265 -> 1.147 | +0.26 | +0.20 |
| PPL | 1b | 1.162 -> 0.943 | **+0.54** (3-4: +0.23 -> +0.77, under) | **+0.61** (COF ≥ 3: +0.27 -> +0.88, under) |
| eMLB (ref) | 1 | 1.682 -> 1.604 | +0.16 | +0.91 (2B 1.5-3, under) |
| eMLB (ref) | 1b | 1.240 -> 1.099 | +0.07 | +0.92 (2B 1.5-3, under) |

**Rule: FAIL.**
- (a) passes: MAE improves in every league and section.
- (b) fails in vMLB (≥ 4, +0.31) and PPL (3-4, +0.54).
- (c) fails in vMLB (SS < 1.5, +0.34) and PPL (COF ≥ 3, +0.61).
- The failing bands go both ways: vMLB's top band is now OVER-projected, PPL's 3-4 band and COF ≥ 3 UNDER-projected. Several misses sit within one se of the threshold (vMLB ≥ 4 se .41-.49, n 16), and projected-WAR bands re-sort players between arms; the rule was applied as written.

**Other effects (golden `golden-pos-H2` -> `golden-pos-T6`):** FV / fv_continuous 0 differences in every league; hitter arbitration coefficients unchanged.

| league | hitter prospect surplus | MLB hitter surplus |
|---|---|---|
| vMLB | $22,356M -> $20,669M | $16,792M -> $14,480M |
| PPL | $57M -> $51M | $13M -> $10M |
| eMLB (ref) | $6,148M -> $5,444M | $7,914M -> $6,463M |

| named (vMLB) | surplus $M |
|---|---|
| Davis | 128.6 -> 132.9 (rookie entry, band 2.5-3.5) |
| Mead | 65.8 -> 63.5 (rookie entry, band 1.5-2.5) |
| Rosner | 124.7 -> 128.8 |
| Read | 116.4 -> 118.5 |
| Nance | 93.4 -> 93.9 |
| Vallejos | 64.1 -> 62.7 |
| Musser | 10.6 -> 9.0 |

The §3ee Davis / Mead problem (cup-of-coffee hitters priced as bench players) is fixed by the rookie entry, but the design fails the band rule.

**Closure.** The flat u is final for this release, on the evidence of §3dd (tiered u, T4b), §3ee (PA transitions, T5) and §3ff (talent-conditioned transitions, T6). The expected-PA-by-tier item is closed in tasks.md. The source is reverted; the patch (code, tests, `usage_conditioned_prior.py`, the gate's conditioned table) and the reports are kept with `golden-pos-T6`.

## 3gg. 23+ match by age of year; If it works on P75 floored at FV; row scaling with gap; shipping configuration re-run (rule FAILED, eye test pending) (Session 122; research only on the model branch; wip `da7d08c` (prototype code + scripts, patch `golden-hp4/model.diff`); copies `golden-hp4` (Steps 1-3), `golden-hp3` (§3ff), `golden-pos-H2` (HEAD); as-of `scorecard/hp4asof`; reports in `data/baselines/golden-hp4/`)

### Decisions recorded (Thomas, §3gg)

- **Expected PA by tier CLOSED.** The flat u is final for this release (§3dd-§3ff evidence). It keeps the pre-S1 basis, because U ÷ 600 failed in §3cc; this is the known remaining usage inconsistency.
- **vMLB development rate:** the shipping configuration keeps D1 (w = S/(S+2)). The vMLB rule (a) miss (18.5% on its own blended rows; 13.4% at its full measured rate) is accepted as D1's documented conservatism with one season. Re-check when vMLB has 2+ seasons. The full league rate is not applied.
- **23+ mean match: kept**, but applied by the AGE OF EACH YEAR, not by start age (Step 1). The 20 largest risers in vMLB and PPL were all exactly 22, an artifact of the start-age rule.
- **If it works (R-C3) is decided now (Step 2):** it never reads below FV. The row engine's upper tail had pushed it below FV (Nance 53.2 < 53.4, Schmitt 51.9 < 54.5, Kaden Jones 50.0 < 51.2, Zach Davis 53.8 < 54.0).
- **Eye test deferred** until Steps 1-3 are in.

### Step 1: 23+ match by the age of each year (wip `da7d08c`, `service.hitter_path_tables_with_shifts`)

Every path year at age 23+ now draws the matched rows, whatever the start age; years at 22 and younger draw the rows as measured. The per-age shifts are unchanged (§3ff), because a start age of 23+ only passes through matched years.

**FV effect, hitter prospects aged 19-22 (`golden-hp3` -> `golden-hp4`; `golden-hp4/iiw_age.md`):**

| league | n | mean fv_continuous change (19 / 20 / 21 / 22) | rounded FV changes | largest moves |
|---|---|---|---|---|
| vMLB | 2,835 | -0.13 (-0.09 / -0.13 / -0.12 / -0.16) | 67 | Rosencrance 22 C 43.9 -> 42.3 (45 -> 40), Crockett -1.6, Jasso -1.5 |
| PPL | 1,358 | -0.35 (-0.26 / -0.32 / -0.43 / -0.40) | 109 | Reynolds 22 3B 48.5 -> 46.4 (50 -> 45), Gallagher 21 2B -2.1 (50 -> 45), Hunt -2.1 |
| eMLB (ref) | 1,948 | -0.18 | 66 | Deacon -2.1, Rivera -1.9, Murray -1.8 |

Every one of the 10 largest moves per league is down: the young paths now pass through the matched 23+ years (the §3ff spill of .03-.06 in mean share).

**Age of the 20 largest movers vs HEAD (hitter prospects):**

| league | comparison | risers | fallers |
|---|---|---|---|
| vMLB | HEAD -> §3ff | 22: 19, 23: 1 | 18: 18, 19: 2 |
| vMLB | HEAD -> Step 1 | 23: 20 | 17: 1, 18: 13, 19: 6 |
| PPL | HEAD -> §3ff | 22: 20 | 16: 2, 17: 17, 19: 1 |
| PPL | HEAD -> Step 1 | 23: 20 | 15: 4, 16: 5, 17: 10, 19: 1 |

**Not confirmed: the riser list still concentrates at one age, now 23.** The size and the cause differ from the 22 artifact:
- Mean change vs HEAD by age (vMLB / PPL): 17-21 all down (-0.11 to -1.14), 22 -0.01 / -0.01, 23 +0.05 / +0.13, 24 +0.02 / +0.03, 25 -0.02 / -0.07. Ages 22-24 are the only ones with any riser, so any riser list comes from there.
- The largest risers are fringe bats (FV 36-38, current 30-41) up 0.6-1.2 (vMLB) and 0.6-0.8 (PPL); the §3ff 22-year-old risers moved up to +1.6-2.3.
- At 23 the mean share closed equals the closure exactly (matched). The rise is spread through FV's replacement floor: the rows' spread at 23 is wider than the stall + Beta prior's, which lifts the floored mean of sub-replacement prospects (Bust % falls 3-6 points, peak_war unchanged).

### Step 2: If it works (wip `da7d08c`; `golden-hp4/iiw_quantiles.md`)

**Definition before (stated exactly).** `fv_if_works` = the ladder grade (the position ladder for hitters, the absolute ladder for pitchers; FV 20 at `sat_bot`) of `dist.nonbust_median_war`:
- Hitters on the Beta engine: the median of the Beta part (the stall atom excluded).
- Row-engine hitters and pitchers (`EmpiricalOutcomeDist`): the median of the outcomes at or above the FV-40 WAR, or the floor WAR if none reach it.

FV is the ladder grade of the floored MEAN, E[max(W, replacement)], minus the documented penalties. It can read above If it works in two ways:
- A long upper tail lifts the mean above the median of the non-bust part.
- For a prospect whose outcomes all fall below the FV-40 WAR, If it works is the floor WAR, while FV counts busts as replacement.

Before the change, 4,033 vMLB hitter prospects and 4,382 pitcher prospects read below FV (PPL 1,683 / 1,114).

**Definition built.** If it works = the ladder grade of the outcome distribution's P75 peak WAR (`FV_IF_WORKS_QUANTILE = 0.75`, the whole distribution), floored at the player's fv_continuous. It is the same for hitters and pitchers (`evaluation_run._dist_cols`). Rows below FV: 0 in every league. FV, fv_continuous, odds, peak_war and surplus are unaffected.

**Floor-binding shares** (prospects with a distribution; hitters rebuilt exactly, pitchers from the 64 stored points):

| league | type | all prospects: binds at P75 / P80 / P90 | FV 50+: n, binds at P75 / P80 / P90 | FV 50+ with a gap | FV 50+ without a gap |
|---|---|---|---|---|---|
| vMLB | hitters | 87% / 85% / 80% | 82: **61%** / 61% / 54% | 38: 16% / 16% / 0% | 44: 100% |
| vMLB | pitchers | 93% / 92% / 89% | 7: 0% / 0% / 0% | 7: 0% | – |
| PPL | hitters | 61% / 56% / 45% | 48: 46% / 46% / 38% | 30: 13% / 13% / 0% | 18: 100% |
| PPL | pitchers | 57% / 50% / 39% | 76: 3% / 0% / 0% | 76: 3% | – |
| eMLB (ref) | hitters | 89% / 85% / 75% | 12: 25% / 25% / 25% | 9: 0% | 3: 100% |

**P75 binds for more than 50% of FV 50+ prospects in vMLB (hitters, 61%), so P80 and P90 are reported side by side and the quantile is Thomas's choice.** 44 of the 50 binding vMLB players have no development gap (Davis, Mead, Musser: the distribution is one point, so every quantile equals the floor). No quantile changes them; among FV 50+ hitters with a gap, P75 binds for 6 of 38.

**Mean If it works − fv_continuous by FV tier (P75 / P80 / P90):**

| league | type | < 40 | 40-45 | 45-50 | 50-55 | 55-60 |
|---|---|---|---|---|---|---|
| vMLB | hitters | +0.14 / +0.22 / +0.53 | +1.83 / +2.43 / +4.12 | +1.69 / +2.16 / +3.53 | +0.28 / +0.36 / +0.61 | +0.64 / +0.80 / +1.39 |
| vMLB | pitchers | +0.06 / +0.11 / +0.25 | +1.52 / +2.39 / +3.83 | +2.95 / +4.44 / +6.05 | +2.54 / +3.25 / +4.48 | – |
| PPL | hitters | +0.99 / +1.34 / +2.47 | +3.16 / +4.19 / +6.99 | +3.13 / +4.07 / +6.51 | +1.77 / +2.29 / +3.85 | +0.00 (2) |
| PPL | pitchers | +0.73 / +1.15 / +2.23 | +2.69 / +4.09 / +6.84 | +4.60 / +6.32 / +9.13 | +4.46 / +5.97 / +8.61 | +5.32 / +6.79 / +9.36 |

**Named (fv_continuous; If it works before -> P75 / P80 / P90):**

| player | FV | fv_continuous | before | P75 | P80 | P90 |
|---|---|---|---|---|---|---|
| Nance | 50 | 52.2 | 53.2 | 55.9 | 56.7 | 59.0 |
| Curry | 55 | 56.2 | 56.8 | 58.4 | 58.9 | 60.9 |
| Rosner | 55 | 55.3 | 55.4 | 56.3 | 56.6 | 57.5 |
| Read | 55 | 54.0 | 54.0 | 55.1 | 55.4 | 56.2 |
| Vallejos | 50 | 47.8 | 49.7 | 51.5 | 52.3 | 55.3 |
| Davis, Mead, Musser | 55 / 50 / 40 | 55.8 / 49.3 / 41.6 | = FV | = FV | = FV | = FV |
| Teeple (PPL) | 50 | 49.1 | 52.5 | 54.9 | 56.3 | 59.6 |

### Step 3: row scaling with gap (report; no units fault found; `gap_scaling.py`, `golden-hp4/gap_scaling.md`)

**How the rows are drawn and applied.**
- **Hitters:** one rating, the bat unit (the wOBA of the four hitting tools from the league's tool -> wOBA fit). A row is `(g, r)`: the annual growth of current and the annual revision of potential, each as a SHARE of the gap at the start of the cycle (`joint_rows`: `grow / gap / years`, `cut / gap / years`).
  - The rows are drawn by age band only (the year's age selects the band's rows, `rows_for_age`). Gap size does not enter the draw.
  - Applied multiplicatively on the REMAINING gap (`build_path_table`): progress += g × keep, then keep ×= 1 + r − g. So the absolute change in a year is the share times the gap left.
- **Pitchers:** the same with joint triples (stuff, movement tool, control), each share of that rating's own gap, drawn jointly by age band and applied on each rating's remaining gap.
- The marginals are gap-weighted, so the mean share is Σ change / Σ gap.

**Measured (clean D3 cycles, top 1% of growth shares per age dropped as in the rows; OLS with age fixed effects inside each band; 90% bootstrap CIs over players).** Ratio = absolute slope ÷ mean share: 1 means proportional to the gap, 0 means constant absolute change.

| league | rating | ages | current: mean share / absolute slope / ratio | potential: mean share / ratio |
|---|---|---|---|---|
| vMLB | bat | 17-19 | +.045 / +.046 / **1.03 [0.78, 1.30]** | -.083 / 1.37 [1.14, 1.59] |
| vMLB | bat | 20-22 | +.177 / +.128 / 0.72 [0.64, 0.79] | -.082 / 0.83 [0.67, 0.99] |
| vMLB | bat | 23-24 | +.092 / +.110 / 1.19 [0.75, 1.72] | -.125 / 0.33 [0.08, 0.61] |
| PPL | bat | 17-19 | +.043 / +.067 / 1.56 [1.33, 1.82] | -.061 / **2.51 [2.22, 2.78]** |
| PPL | bat | 20-22 | +.131 / +.085 / 0.65 [0.49, 0.78] | -.085 / 1.13 [0.81, 1.44] |
| PPL | bat | 23-24 | +.092 / +.110 / 1.20 [0.97, 1.47] | -.101 / 0.58 [0.25, 0.89] |
| vMLB | stuff | 17-19 / 20-22 | ratio 1.39 / 1.24 | ratio **6.7 / 9.2** |
| vMLB | hra / control | 20-22 | ratio 1.11 / 0.63 | ratio 2.3 / 0.65 |
| PPL | stuff | 17-19 / 20-22 | ratio 0.92 / 0.23 | ratio **7.3 / 9.2** |
| PPL | hra / control | 20-22 | ratio -0.67 / -0.04 | ratio **5.7 / 3.7** |

At 25-26 the current mean share is near zero or negative, so the ratio is undefined there (full tables in the report). Subtracting the noise model's mean revision by gap band changes no slope by more than 0.01: those means are within ±.003 of zero.

**Reading:**
- **Hitters' growth of current is about proportional to the gap.** The absolute slope is clearly above zero in every band and league. The share slope is small: -0.010 per sd of gap at 20-22 in vMLB, against a mean share of .177. The ratio is 0.65-1.56, never near 0. The rows are measured and applied in share units, which matches. **No units fault for hitters.**
- **Pitchers' growth of current is mixed.** vMLB young pitchers are at or above proportional (stuff 1.24-1.39); PPL 20-22 is close to a constant absolute change (stuff 0.23, hra -0.67, control -0.04). The data do not show one consistent alternative in both primary leagues, so this is not the defined fault, and nothing was changed.
- **Potential cuts grow FASTER than the gap**, which is neither proportional nor constant. Large-gap pitchers lose a larger share of their potential per year (stuff ratio 6.7-9.2 at 17-22 in both leagues; PPL hra and control 3.7-5.7), and so do PPL hitters at 17-19 (2.5).
  - The rows draw the cut share independent of gap, so large-gap players keep too much potential and small-gap players lose too much.
  - This is a conditioning question (rows conditioned on gap as well as age), not a units mismatch. It is reported, not fixed. Pitchers stay byte-identical except If it works.

**Ablation, highest ceilings (potential >= 70; HEAD / row engine §3ff / Steps 1-3; `golden-hp4/ceiling_ablation.md`):**

| player | league | age | current / potential | fv_continuous | FV | If it works | Star % | Bust % |
|---|---|---|---|---|---|---|---|---|
| Bryce Curry | vMLB | 19 | 51 / 76 | 56.8 / 56.7 / 56.2 | 55 / 55 / 55 | 59.1 / 56.8 / 58.4 | 30.7 / 17.2 / 14.6 | 0 / 0 / 0 |
| Chad Nance | vMLB | 20 | 47 / 70 | 53.2 / 53.4 / 52.2 | 55 / 55 / 50 | 56.4 / 53.2 / 55.9 | 13.7 / 9.2 / 6.6 | 0 / 0 / 0 |
| Steve Ewing | vMLB | 15 | 40 / 78 | 51.0 / 50.6 / 49.5 | 50 / 50 / 50 | 53.7 / 51.9 / 54.8 | 12.5 / 5.9 / 4.1 | 22.8 / 14.5 / 18.2 |
| Ethan Roll | vMLB | 16 | 39 / 76 | 50.6 / 50.0 / 48.8 | 50 / 50 / 50 | 53.5 / 51.5 / 54.2 | 11.4 / 5.7 / 3.7 | 24.9 / 16.4 / 20.1 |
| Bobby Teeple | PPL | 17 | 28 / 77 | 52.1 / 50.7 / 49.1 | 50 / 50 / 50 | 55.6 / 52.5 / 54.9 | 21.6 / 12.1 / 8.8 | 27.4 / 19.3 / 26.2 |
| Zach Davis | PPL | 21 | 45 / 71 | 53.7 / 54.0 / 52.2 | 55 / 55 / 50 | 56.9 / 53.8 / 56.5 | 19.8 / 17.4 / 12.5 | 0 / 0 / 0 |
| Bryan Williams (SP) | PPL | 16 | 30 / 80 | 57.5 / 57.5 / 57.5 | 60 / 60 / 60 | 58.6 / 58.6 / 64.9 | 41.8 | 10.2 |

- Every 70+ hitter falls about 1-1.5 points at each step, and Star % roughly halves at the row engine and falls again at Step 1. The row engine's end spread is narrower than the stall + Beta prior's (§3ff correction), and the matched 23+ years now apply to these young paths.
- Pitchers move only in If it works (P75: e.g. Williams 58.6 -> 64.9).

### Step 4: shipping configuration re-run (`golden-hp4`, `scorecard/hp4asof`; reports `golden-hp4/{hp4_report,hp4_report_blended,hp4_star,hp4_score}.md`)

| league | > p90 held out / own-blended | < p10 held out / own-blended | pitchers differing (without fv_if_works) | FV 50+ full-tier drops |
|---|---|---|---|---|
| vMLB | **18.9** / **18.5** | 10.7 / 10.7 | 0 of 6,750 | 8 of 89 (9.0%) |
| PPL | 7.5 / 11.5 | 10.1 / 10.8 | 0 of 3,279 | **50 of 95 (52.6%)** |
| eMLB (ref) | – | – | 0 of 5,322 | 1 of 13 |

- One-year coverage is unchanged from §3ff (the one-year rows of each age are the same; Step 1 changes which rows a multi-year path draws).
- Pitchers: every pitcher prospect's fv_if_works changed by definition (Step 2: 5,086 / 2,431 / 3,822); FV, fv_continuous, odds, peak_war, surplus and risk are byte-identical.
- Hitter prospects: fv_continuous mean 35.92 -> 35.79 (vMLB), 36.83 -> 36.25 (PPL), 35.06 -> 34.94 (eMLB). FV 50+: 89 -> 82, 95 -> 48, 13 -> 12. Surplus $21,241M -> $18,563M, $51.6M -> $38.9M, $5,940M -> $4,948M.
- The 30 largest moves (in the report) are 18-19-year-old HS / Rookie bats down 2.1-2.5 in vMLB (Veith 47.0 -> 44.5) and draftees in PPL. The PPL full-tier drops are ages 15-21.
- **Star gate** (hitter prospects vs T_sub at K = 3 / 4 / 5): vMLB 0.00 / 0.01 / 0.02 (HEAD) -> 0.01 / 0.01 / 0.02; PPL 0.01 / 0.08 / 0.10 -> 0.05 / 0.09 / 0.09. Expected stars (K = 5): 0.59 -> 0.47 and 2.25 -> 2.12.
- **Guardrail** (scorecard section 2, hitters, `new18h` -> `hp4asof`; floor-only unchanged): vMLB org gap closed .116 -> .124 (floor .159), arrival .227 -> .227 (floor .250); vMLB amateur gap closed -.038 -> -.028 (floor .261); PPL org arrival .218 -> .223 (floor .241); eMLB org gap closed .188 -> .193 (floor .165).

**Rule: FAIL.**
- (a) fails in vMLB (18.9% / 18.5%), accepted per the D1 decision above; PPL passes.
- (b) passes (pitchers byte-identical apart from the redefined If it works).
- (c) fails in PPL (52.6%, up from 24.2% in §3ff because the matched 23+ years now apply to the young paths); vMLB passes (9.0%).

**Eye test:** `data/baselines/golden-hp4/eye_test.md` (golden-hp3 format, plus "Highest ceilings: potential 70+", hitters and pitchers). If it works check: 0 rows below fv_continuous in every league. Nothing is committed to `model/outcome-distribution`.

## 3hh. Yearly mean floor replaces the per-path floor and the 23+ match; base configuration re-run; gap-conditioned revision arm (Session 122; research only on the model branch; wip `0fcf314` (prototype code + scripts, patch `golden-hp5/model.diff`); copies `golden-hp5` (base configuration), `golden-hp5g` (base + arm, code root `scorecard/rootHP5G`), `golden-pos-H2` (HEAD); as-of `scorecard/hp5asof`; reports in `data/baselines/golden-hp5/` and `golden-hp5g/`)

### Correction and decisions recorded (Thomas, §3hh)

- **Correction (planning error).** Applying the 23+ match by the age of each year (§3gg Step 1) over-corrected young paths. The §3ee excess at 23-25 is a per-PATH-floor truncation that bites only while a path is near its starting rating. A 17-year-old who reaches 23 is well above his start, so nothing is truncated, which is why the unmatched rows matched the closure table within ±.01 at 16-21. Neither start-age nor year-age matching addresses it. The PPL (c) failure (23 -> 50 drops) and Nance FV 55 -> 50 came from this error.
- **Yearly mean floor** replaces the per-path floor and the 23+ match: each year's draws are shifted so that year's mean growth and mean revision are at least the closure chain's floored values. Individual paths may end below the starting rating (§3cc: 12-14% of hitters lose current rating in a year). The expected rating never falls below current. One rule at every age, no age-specific shift.
- **If it works** = the ladder grade of the outcome distribution's P75 peak WAR, floored at fv_continuous, for hitters and pitchers (§3gg Step 2 as built). The binding trigger counts only players WITH a development gap: a no-gap player has a point distribution and binds at every quantile by construction.
- **Gap-conditioned revisions:** a measured arm, reported separately (Step 3), not in the base configuration.

### Step 1: yearly mean floor (wip `0fcf314`; `golden-hp5/{mean_floor,fv_age_bands}.md`)

**The chain's rule** (`development.effective_closure`, used by `closure_by_age` / `development_closure` on the league's blended rates, `development_ages`): in the year the player is `a`, the chain closes `max(0, growth[a])` of the remaining gap, then shrinks the remaining gap by that and by `max(0, -revision[a])`. A potential raise is not counted (the gap stays where it is).

**The mirror** (`pitcher_dist.mean_floor_rows`, called from `service.hitter_path_tables_with_shifts`): on the rows of age `a`, mean growth >= `max(0, growth[a])` and mean revision >= `min(0, revision[a])` (the chain's counted revision; a mean raise is kept). Each is one constant upward shift of that age's draws. Growth stays capped at `1 + r`, and an age already at or above its floor is untouched.
- Progress is capped at 1 with no lower bound (`build_path_table(path_floor=False)`). Pitchers keep `path_floor=True` and are unchanged.
- The 23+ shift (`match_growth_to_closure`, `HITTER_ROW_MATCH_AGE`) is removed. FV's replacement floor is unchanged.

**Shifts** (share of the gap per year): at ages 17-24 the rows' means are already within .006 of the chain, so the growth shifts are +.0000 to +.0058 and the revision shifts +.0001 to +.0062. At 25-26 the chain's growth is negative and floored at 0: shifts +.023 / +.027 (vMLB), +.023 / +.033 (PPL), +.019 / +.028 (eMLB).

**Closure check (pre-declared): PASS at every start age 16-25 in vMLB and PPL.** Mean share of the gap closed by 27; the CI is the §3ee by-player bootstrap on the league's own evidence, with the own-row Monte Carlo carrying the same mean floor.

| start age | vMLB (i) closure / (ii) rows / diff | own diff [90% CI] | PPL (i) / (ii) / diff | own diff [90% CI] |
|---|---|---|---|---|
| 16 | .416 / .415 / -.002 | n < 40 | .424 / .418 / -.006 | n < 40 |
| 17 | .416 / .415 / -.002 | +.009 [-.032, +.037] | .424 / .418 / -.006 | -.004 [-.024, +.032] |
| 18 | .433 / .432 / -.001 | +.003 [-.026, +.038] | .443 / .442 / -.000 | +.005 [-.022, +.029] |
| 19 | .441 / .440 / -.001 | -.008 [-.044, +.028] | .455 / .446 / -.009 | +.005 [-.025, +.026] |
| 20 | .418 / .422 / +.004 | +.005 [-.057, +.036] | .433 / .427 / -.006 | +.009 [-.037, +.035] |
| 21 | .355 / .341 / -.015 | -.022 [-.072, +.037] | .368 / .366 / -.002 | -.012 [-.042, +.037] |
| 22 | .268 / .265 / -.003 | -.053 [-.092, +.043] | .276 / .272 / -.004 | -.015 [-.056, +.039] |
| 23 | .156 / .156 / -.000 | -.022 [-.082, +.048] | .158 / .159 / +.001 | -.019 [-.056, +.042] |
| 24 | .047 / .049 / +.003 | -.017 [-.072, +.051] | .046 / .048 / +.002 | +.002 [-.050, +.044] |
| 25 | .000 / -.002 / -.002 | -.004 [-.050, +.050] | .000 / .000 / +.000 | +.003 [-.038, +.038] |

eMLB (prior only) follows the same pattern: -.006 to +.012 at every age.

**Decline shares** (a fall = an annual share of the gap below `-COVERAGE_TIE`, the §3cc definition):

| start-age band | vMLB: paths ending below the start / measured one-year share falling / floored rows' one-year share | PPL: same |
|---|---|---|
| 16-18 | 4.7% / 18.9% / 17.6% | 3.6% / 17.4% / 18.0% |
| 19-20 | 6.2% / 5.7% / 5.9% | 6.3% / 6.8% / 5.9% |
| 21-22 | 16.4% / 7.8% / 8.6% | 16.1% / 11.4% / 8.6% |
| 23-25 | 31.6% / 17.2% / 16.9% | 31.2% / 19.1% / 17.2% |
| all | measured 12.2% | measured 14.4% |

The floored rows reproduce the measured one-year fall rate at every band, within 3 points. Paths compound: a path that starts at 23 has 4 draws, each with about a 17% chance to fall, so 31% end below the start; one starting at 17 is pulled back up by the 19-22 growth.

**FV effect by age band vs HEAD (hitter prospects):**

| league | 15-18 | 19-20 | 21-22 | 23-25 |
|---|---|---|---|---|
| vMLB: n, mean change, FV up / down | 1,308, -0.14, 0 / 39 | 1,320, -0.06, 2 / 21 | 1,515, +0.11, 24 / 0 | 1,174, +0.15, 26 / 0 |
| PPL | 1,602, -0.49, 0 / 224 | 675, -0.22, 1 / 35 | 683, +0.34, 47 / 0 | 722, +0.45, 54 / 0 |

- Largest moves: vMLB 15-18 HS bats down 1.1-1.2 (O'Keeffe 39.6 -> 38.4); 21-22 A-ball corner bats up 1.4-1.5 (Borrego 40.0 -> 41.6); 23-25 fringe AA / AAA bats up 2.2-3.7 (Sorrell 23 COF 40 / 69 40.4 -> 44.0, FV 40 -> 45; Ramon Lopez 36.4 -> 39.5).

**Age of the 20 largest movers vs HEAD:**

| league | risers | fallers |
|---|---|---|
| vMLB | 23: 16, 24: 2, 25: 2 | 18: 17, 19: 3 |
| PPL | 22: 1, 23: 9, 24: 9, 25: 1 | 17: 1, 18: 12, 19: 7 |
| eMLB (ref) | 23: 10, 24: 10 | 17: 5, 18: 12, 19: 3 |

**The concentration requirement is NOT met:** the risers sit at 23-24 and the fallers at 18-19.
- This is not the §3gg artifact. The mean share closed equals the closure at every age.
- The cause is the spread, through FV's replacement floor. The rows' spread of the share closed by 27 is narrower than the stall + Beta(κ 4) prior at 17-19 (sd .24-.26 vs .31) and much wider at 23-24 (sd .39-.44 vs about .16 for a Beta with mean .16). FV grades the mean of max(WAR, replacement), which is convex where the floor WAR is below replacement. So with the same mean, the wider spread at 23 lifts sub-replacement prospects (Sorrell: floor WAR -0.43, Bust % 65 -> 54), and the narrower spread at 18 lowers them.
- Both ends are the measured rows against the hand-set prior's shape (the §3ff correction). No rule here selects an age.

### Step 2: base configuration re-run (`golden-hp5`, `scorecard/hp5asof`; `golden-hp5/{hp5_report,hp5_report_blended,hp5_star,hp5_score,iiw_quantiles}.md`)

| league | > p90 held out / own-blended | < p10 held out / own-blended | mean PIT held out / own-blended | pitchers differing (excluding If it works) | FV 50+ full-tier drops |
|---|---|---|---|---|---|
| vMLB | **18.9** / **16.6** | 10.7 / 11.1 | .529 / .503 | 0 of 6,750 | 2 of 89 (2.2%) |
| PPL | 7.5 / 9.3 | 10.1 / 11.4 | .478 / .458 | 0 of 3,279 | **19 of 95 (20.0%)** |
| eMLB (ref) | – | – | – | 0 of 5,322 | 0 of 13 |

- **Coverage:** held-out coverage is unchanged from §3ff (the one-year rows are the leave-one-out prior's, whose means are within .006 of the floor at 17-24). The own-blended rows carry the floor.
- **Pitchers:** every pitcher's fv_if_works changes by definition; FV, fv_continuous, odds, peak_war, surplus and risk are byte-identical.
- **Hitter prospects:** fv_continuous mean 35.92 -> 35.94 (vMLB), 36.83 -> 36.73 (PPL), 35.06 -> 35.17 (eMLB). FV 50+: 89 -> 89, 95 -> 80, 13 -> 14. Surplus $21,241M -> $21,197M, $51.6M -> $48.5M, $5,940M -> $6,596M.
- **The 19 PPL drops** are 16-20-year-old draftees (current 20-30, potential 60-65) moving from 47.5-48.5 to 46.5-47.5, about 1 point across the rounding line (the narrower young-age spread, Step 1). Nance is back at FV 55 (53.5); Curry 55 (56.8); Teeple 50.
- **30 largest moves:** the 23-year-olds of Step 1 (vMLB Sorrell +3.7, Lopez +3.1, Powell +2.8).
- **Star gate** (hitter prospects vs T_sub, K = 3 / 4 / 5): vMLB .00 / .01 / .02 (HEAD) -> .02 / .02 / .03; PPL .01 / .08 / .10 -> .10 / .17 / .15. Starters unchanged.
- **Guardrail** (scorecard section 2, hitters, `new18h` -> `hp5asof`; floor-only unchanged):
  - vMLB org: tool grade change .101 -> .077 (floor -.021), gap closed .116 -> .096 (floor .159), arrival .227 -> .229 (floor .250).
  - vMLB amateur gap closed -.038 -> -.033 (floor .261); PPL org arrival .218 -> .220 (floor .241); eMLB org gap closed .188 -> .174 (floor .165).
  - FV's rank correlation falls in vMLB org progress; floor-only still leads where it led.
- **If it works:** binds for 0 of 48 (vMLB) and 0 of 64 (PPL) FV 50+ hitters WITH a gap; pitchers 0 of 7 and 2 of 76 (P75). Rows with If it works < fv_continuous: 0 in every league.

**Rule: FAIL.**
- (a) fails in vMLB (18.9% held out, 16.6% own-blended), accepted per the §3gg D1 decision; PPL passes.
- (b) passes.
- (c) fails in PPL (20.0%; was 24.2% in §3ff and 52.6% in §3gg); vMLB passes.

### Step 3: gap-conditioned revision arm (report only; flag `DEVELOPMENT_GAP_REVISION_ARM`, off in the base; `gap_revision_prepare.py`, `potential_coverage.py`, `arm_compare.py`; `golden-hp5g/{gap_revision_cells.json,potential_coverage,arm_compare,ceiling_ablation,hp5g_star,hp5g_report_blended}.md`)

**Cells:**
- Potential revision (annual share of the gap) per age band (17-19 / 20-22 / 23-24 / 25-26) x starting-gap band. Measured from the same clean cycles as the rows (top 1% of growth shares per age dropped).
- Gap bands are the tertiles of the pooled vMLB + PPL starting gaps, fixed for every league:
  - hitters: composite gap (ceiling − composite at the cycle start) < 6 / 6-16 / >= 16, representative gaps 2 / 10 / 22;
  - stuff: < 10 / 10-15 / >= 15;
  - movement: < 10 / 10-20 / >= 20;
  - control: < 10 / 10-15 / >= 15 (rating points).
- D1 blend: the league's own observations with weight w = S / (S + 2) (vMLB .33, PPL .50), the other primary league with 1 - w. A source with fewer than 40 distinct players in a cell is dropped; with neither, the age-only row is used (all four ratings' 25-26 / large-gap cell).
- Growth rows are unchanged.
- In a path year, each rating draws the cell quantile at the drawn row's revision rank, from the gap band of its remaining gap (start gap band x keep).

**What the cells show:** large-gap pitchers lose a larger share of potential per year, small-gap pitchers gain (vMLB stuff 17-19: +.41 / +.06 / -.05 by gap band). Hitters' cut share is flat to slightly larger at small gaps.

**Potential coverage (the arm's test; above p90 / below p10 / mean PIT):**

| league | type | held out: base -> arm | as run: base -> arm | result |
|---|---|---|---|---|
| vMLB | hitters | 11.8 / 17.1 / .479 -> 10.4 / 13.9 / .482 | 11.8 / 15.5 / .490 -> 10.8 / 12.8 / .490 | improves |
| vMLB | pitchers | 12.7 / 10.5 / .541 -> 11.1 / 12.1 / .509 | 12.7 / 11.1 / .532 -> 10.8 / 9.9 / .509 | improves |
| PPL | hitters | 9.8 / 9.0 / .495 -> 13.6 / 10.8 / .532 | 11.3 / 9.5 / .514 -> 12.1 / 11.1 / .518 | **worse** |
| PPL | pitchers | 13.3 / 11.3 / .511 -> 10.9 / 10.1 / .503 | 13.4 / 10.3 / .523 -> 11.2 / 9.5 / .509 | improves |

**The arm passes for pitchers (improves in vMLB and PPL) and fails for hitters (worse in PPL).**

**Other effects (base -> arm):**

| league | pitcher prospects: mean fv_continuous change, full-tier moves (up / down) | hitter prospects: mean change by age band | FV 50+ drops vs HEAD, hitters / pitchers: base -> arm |
|---|---|---|---|
| vMLB | +0.01, 13 (10 / 3) | +0.02 / +0.01 / +0.00 / -0.00 | 2 -> 1 / 0 -> 0 |
| PPL | +0.20, 99 (93 / 6) | +0.07 / +0.03 / -0.01 / -0.00 | 19 -> 15 / 0 -> 1 |
| eMLB (ref) | +0.09, 55 (52 / 3) | +0.03 / +0.00 / -0.02 / -0.01 | – |

- The PPL pitcher risers are large-potential draftees (Andy Smith 18 SP 22 / 68 51.8 -> 53.5, FV 50 -> 55; Silverman 22 / 75 45 -> 50), lifted because small remaining gaps late in a path now draw raises.
- **Star gate with the arm** (hitters vs T_sub, K = 3 / 4 / 5): vMLB .02 / .02 / .02, PPL .09 / .14 / .13. PPL starters .24 / .29 / .28 -> .21 / .27 / .26.

**Potential 70+ ablation** (HEAD / base / arm; every 70+ prospect per league in `golden-hp5g/ceiling_ablation.md`):

| player | league | current / potential | fv_continuous | FV | If it works | Star % | Bust % |
|---|---|---|---|---|---|---|---|
| Bryce Curry | vMLB | 51 / 76 | 56.8 / 56.8 / 56.9 | 55 / 55 / 55 | 59.1 / 59.2 / 59.3 | 30.7 / 18.8 / 19.1 | 0 / 1.0 / 1.0 |
| Chad Nance | vMLB | 47 / 70 | 53.2 / 53.5 / 53.4 | 55 / 55 / 55 | 56.4 / 56.9 / 56.8 | 13.7 / 10.0 / 8.6 | 0 / 6.1 / 6.1 |
| Bobby Teeple | PPL | 28 / 77 | 52.1 / 51.3 / 51.6 | 50 / 50 / 50 | 55.6 / 56.4 / 56.6 | 21.6 / 14.3 / 13.9 | 27.4 / 16.6 / 15.8 |
| Steve Ewing | vMLB | 40 / 78 | 51.0 / 50.9 / 51.0 | 50 / 50 / 50 | 53.7 / 56.0 / 56.1 | 12.5 / 6.4 / 7.0 | 22.8 / 13.5 / 12.9 |
| Zach Davis | PPL | 45 / 71 | 53.7 / 54.2 / 54.2 | 55 / 55 / 55 | 56.9 / 58.7 / 58.6 | 19.8 / 19.7 / 19.3 | 0 / 9.0 / 8.8 |
| Bryan Williams (SP) | PPL | 30 / 80 | 57.5 / 57.5 / 58.8 | 60 / 60 / 60 | 58.6 / 64.9 / 66.6 | 41.8 / 41.8 / 43.4 | 10.2 / 10.2 / 9.0 |

| league | 70+ hitters: n, mean fv_continuous HEAD -> base / base -> arm, Star % HEAD / base / arm | 70+ pitchers: same |
|---|---|---|
| vMLB | 8, -0.20 / +0.11, 12.1 / 7.3 / 7.2 | 11, 0.00 / +0.84, 5.9 / 5.9 / 6.4 |
| PPL | 14, -0.40 / +0.29, 18.8 / 12.5 / 12.3 | 31, 0.00 / +1.13, 14.2 / 14.2 / 17.0 |

- No 70+ hitter loses a tier HEAD -> base.
- Star % falls by a third to a half for 70+ hitters: the measured rows reach the top of the gap less often than the stall + Beta prior did. Bust % now can be above 0 for a player whose floor is above the FV-40 WAR (Nance 6.1%), because paths may end below the current rating.

### Step 4: eye test

`data/baselines/golden-hp5/eye_test.md`: HEAD -> base configuration in the golden-hp4 format, with an arm column block (fv_continuous, FV, Star %) on every row, the "Highest ceilings: potential 70+" section (hitters and pitchers), and the If it works check (0 rows below fv_continuous in every league). Nothing is committed to `model/outcome-distribution` apart from research scripts and docs.


## 3jj. Star trace-back (Session 122; report only; script `scripts/research/star_trace.py`; reports in `data/baselines/startrace/`)

> **Downgraded in §3kk (league-evidence amendment): the draft-slot ratios in this section are supporting evidence only.** Their model side leans on eMLB, and the vMLB slot 1-5 cell holds 3 picks. They remain a checked top-end guardrail; no decision rests on them. The slot cohorts were re-run with a primary-league draft filter in §3kk Step 1 (results nearly unchanged).

Thomas's top-end concern: ratings history is 1.5-2.5 years deep, so the 0.433 closure from age 18 compounds one to two seasons of rates over nine years. Stats and draft history are deeper (MiLB stats 2029+ vMLB, 2028+ eMLB, 1949+ PPL; MLB 17+ years; draft fields in `players`). This round traces how today's young stars became stars, against cohort base rates, and checks what the stored model said. It changes no model value. Steps 4 (stationarity) and 5 (Griffin decomposition, definition table) belong to the parallel Griffin session (§3ii).

### Step 1: young stars (definition (ii) at the latest complete season, age <= 27 there)

| league | latest season | stars: hitters / pitchers | young regulars (mean WAR 2.0-4.2): hitters / pitchers |
|---|---|---|---|
| vMLB | 2034 | 14 / 8 | 78 / 31 |
| PPL | 1955 | 8 / 8 | 17 / 9 |
| eMLB (ref) | 2033 | 20 / 6 | 39 / 31 |

Path cards: `data/baselines/startrace/vmlb_paths.md`, `ppl_paths.md`, `emlb_paths.md` (counts in `counts.md`). Every card lists acquisition, first age and seasons per level, the best level-qualified line per level against the level-league-year average, MLB debut, first qualified season, personality, all ratings snapshots and the stored model view. Limits of the data: vMLB and eMLB MiLB stats begin in 2029 / 2028, so stars who debuted earlier have no minor-league line (Gorski, drafted 2030 pick 1, debuted in MLB at 20 with none). Ratings snapshots are 1.5-2.5 years deep and Acc exists only in the latest ratings. Most stars' earliest snapshot is already MLB-level.

### Step 2: signals against cohort base rates

Cohort: drafted (draft year after the first stats year, overall pick known) or undrafted with a first stat row after the first minor-league season; entry age 14-21; at least two seasons before the latest complete season; age >= 24 at that season. Players with no stat row are excluded (a draftee who never played). Outcome: best status at any season at age <= 27. Players aged 24-26 at the end are right-censored, so base rates are lower bounds.

| league | type | n | entry years | drafted | stars | regulars |
|---|---|---|---|---|---|---|
| vMLB | H / P | 2,336 / 988 | 2020-2031 | 96% / 93% | 40 / 10 | 106 / 50 |
| PPL | H / P | 226 / 229 | 1949-1952 | 60% / 48% | 1 / 2 | 1 / 0 |
| eMLB (ref) | H / P | 1,304 / 1,066 | 2019-2030 | 94% / 93% | 60 / 20 | 117 / 65 |

**PPL cannot serve as the hold-out partner.** Its draft record starts in 1949 and its MiLB stats in 1949, so the cohort has 3 stars in total. The PPL pair is run as required but scores almost no positives; the eMLB pair is the operative second test (reference). Coverage of draft information: vMLB 8,583 of 70,095 players carry a draft year (96% of the cohort), PPL 2,745 of 32,084 (drafts 1949-1955 only).

**Draft slot is the strongest signal and the model already holds it only through ratings.** P(star by 27 | overall pick), hitters (S = star, with the base rate 1.7% vMLB / 4.6% eMLB):

| pick band | vMLB n | vMLB S | eMLB n | eMLB S |
|---|---|---|---|---|
| 1-5 | 27 | 44% (12) | 28 | 36% (10) |
| 6-10 | 24 | 17% (4) | 23 | 13% (3) |
| 11-30 | 89 | 7% (6) | 99 | 20% (20) |
| 31-100 | 242 | 2.9% (7) | 263 | 8.0% (21) |
| 101-300 | 730 | 1.2% (9) | 411 | 1.2% (5) |
| 301+ | 1,128 | 0.09% (1) | 406 | 0.25% (1) |
| undrafted | 96 | 1.0% (1) | 74 | 0% (0) |

Pitchers: picks 1-30 star 8.3% (vMLB) / 7.9% (eMLB) against bases 1.0% / 1.9%; picks 1-10 produced 0 of 18 in vMLB and 5 of 31 in eMLB. P(star or regular) for hitters at picks 1-30: 49% / 53% against 6.3% / 13.6%.

**Hold-out** (band table fitted on one league, scored on the other; gain = base-rate log loss minus band-table log loss, positive helps; `signals.md`). A signal holds if the gain is positive both ways.

| signal | outcome | PPL pair | eMLB pair (ref) |
|---|---|---|---|
| draft slot | hitters S and SR | no (PPL has 1 star) | holds, +0.051 / +0.029 (S), +0.130 / +0.092 (SR) |
| draft slot | pitchers S and SR | holds (+0.019 / +0.004; PPL 2 stars) | holds (+0.005 / +0.006; SR +0.049 / +0.052) |
| level-adjusted production at 20 (hitters) | S and SR | holds (n 67 / 234) | holds (+0.085 / +0.034) |
| level-adjusted production at 19 and 21 (hitters) | S, SR | no | holds |
| playing time at 21 (hitters) | S | holds, small | holds, small (+0.018 / +0.005) |
| work ethic (pitchers) | S | holds, +0.0004 | holds, +0.006 / +0.001 |

Production at 20 and 21 is level-qualified: the hitters who were at AA or higher at 20-21 are the signal (vMLB prod20 at AA+: 2 of 6 high and 3 of 8 mid became stars; prod21 hi at AA+: 17% of 53, mid at AA+ 28% of 29; eMLB prod21 high at AA+ 19 of 21), and it overlaps with draft slot and promotion speed (a high pick is promoted fast), so its lift is not independent.

**Added over the baseline (draft band x entry age; held out; eMLB pair operative).** Hitters: production at 19 and 20 add for S; production at 20 and 21 and relative age at 19 and 20 add for SR. Nothing adds for pitchers. Potential and current composite at entry cannot be the baseline: ratings history starts 2033 (vMLB, eMLB) and 1953 (PPL), so no cohort member who has finished developing has an entry snapshot. This is the limit on testing any ratings signal against stars, and it is the same limit as the 1.5-2.5-year closure window.

**The 3 strongest holding signals:** (1) draft slot (not new: the model reads it only through ratings; the tool ratings of top picks are not on file at entry); (2) level-adjusted hitter production at 20-21 at AA or higher (new, stats-based; adds over draft slot in the eMLB pair, not testable in PPL); (3) hitter playing time at 21 (small gain, overlaps with the outcome). Personality and Acc do not hold for hitters; work ethic is a small positive for pitchers (gain under 0.01).

### Step 3: did the model see them coming?

The as-of copies are 1.5-2 seasons before the latest complete season, and definition (ii) needs two qualified MLB seasons, so by construction every vMLB and eMLB star and every regular was already MLB-level at the as-of snapshot: **0 of 22 vMLB stars, 0 of 26 eMLB stars have a prospect-era evaluation** (also 0 of 109 and 70 regulars). The earliest model view of a vMLB or eMLB star is its MLB-level row; the question cannot be answered for those leagues with the data on file. PPL's as-of is 2 seasons earlier:

| PPL | stars with a prospect row | FV >= 55 | FV >= 50 | FV < 45 | mean Star % stars / other prospects |
|---|---|---|---|---|---|
| hitters, HEAD and rows | 2 of 8 | 2 of 2 | 2 of 2 | 0 | 50.0 / 0.8 |
| pitchers, HEAD and rows | 4 of 8 | 4 of 4 | 4 of 4 | 0 | 47.1 / 1.0 |
| young regulars, hitters | 10 of 17 | 9 of 10 | 10 of 10 | 0 | 7.0 / 0.8 |

The six PPL stars with prospect rows were all graded FV 55 or higher and ranked 1, 2, 4, 10, 15 and 20 of their pools; Mark Joseph (FV 58.4) had Star % 0.0 in both builds. Non-star prospects at FV >= 50 are 12% (hitters) and 7% (pitchers) of the pool. With n = 6 this says the model did not miss the stars that were visible; it does not test the top end.

### Griffin's nearest analogues among stars and regulars

Griffin (eMLB 57516) has no stat row: he is a draft-pool prospect, undrafted so far, composite 42 / potential 70 in the golden copy (the stored ceiling score; the brief's 73 was not found in the copy). The cohort evidence for the draft-slot terms: top-5 picks became stars by 27 in 44% (vMLB, 12 of 27) and 36% (eMLB, 10 of 28) of cases among hitters, against the model's Star % of 13.9 for him. The definitions differ (the model's Star % is P(peak WAR >= 4.2); the cohort's is a 3-season mean >= 4.2 by age 27), the cohorts' entry ratings are unknown, and Griffin's draft slot is not yet known, so this is context and not a calibration of his FV.

Nearest star/regular snapshots at age <= 23 (distance on age, current and potential; `model_view.md`): Lonnie Beckwith (PPL, regular, 21, 50/73, drafted round 5), David Moreno (PPL, regular, 21, 50/70), Mike Bachelder (vMLB, regular, 20, 50/59, pick 4), Micah Bozeman (PPL, regular, 22, 47/69, pick 9), Mark Joseph (PPL, star, 22, 47/67, drafted round 17, pick 272, signed at 19), Isaiah Cook (vMLB, regular), Josh Conde (vMLB, regular, 22, 56/76, pick 1), Bobby Willison (vMLB, star, 22, 57/57, pick 9). No star snapshot exists at age 18-19 with a potential of 70 or more, so there is no close analogue for Griffin's age.

### What the evidence says about the top end (no model change)

* Against the objection: draft slot alone separates stars from the cohort by a factor of 5-9 at picks 1-30; top-5 hitter picks reach star in 36-44% of cases, which is above the model's Star % for a top prospect (13.9% for Griffin, 7-19% for the 70+ hitters in the §3hh ablation). The measure differs, but the direction agrees with Thomas.
* For the model: the draft-pick band is a selection on pre-draft ratings, so the cohort rate is not a conditional rate given Griffin's 42 / 70; a 42-current top pick is not the typical top-5 pick.
* The ratings history cannot settle it. The stats and draft record can supply base rates but not the rating at entry.

### Decisions needed

1. Whether a draft-slot term (or the entry ratings of draftees) should enter the evaluation, or whether the draft slot stays a base-rate check only.
2. Whether to rebuild an earlier as-of for vMLB and eMLB: none exists with ratings from before the stars' debuts, so this needs the ratings-history source rather than a new build.
3. Whether the cohort definition (star by 27, 3-season mean) or the model's Star % (peak WAR) should be the common yardstick for the top-end check.

### Round 2: draft slot as an absolute calibration yardstick (script `scripts/research/star_slots.py`; reports `slots_realized.md`, `slots_model.md`, `slots_inside.md` in `data/baselines/startrace/`)

**Decisions (Thomas, after `070dd91`).** Draft slot is NOT a model input: it is the AI teams' scouted reading of the same ratings, so adding it would layer a market signal on the ratings. It is an absolute calibration yardstick for the top end. No earlier ratings source exists, so Step 3's vMLB / eMLB model view is closed as not answerable; the top end is judged on draft-slot base rates and the §3ii stationarity check. Yardstick: definition (ii), star by 27; the model side is P(talent-peak WAR >= 4.2 by 27) from each player's outcome distribution. Griffin's frozen-copy rating is 42 / 70 (OOTP 35 / 72); live is 73.

**Definitional differences (model P against realized rate).** (1) The model is the distribution of talent-peak WAR at the end of development (age 27), one level, no season noise. The realized star is a 3-season mean over qualified seasons (300 PA / 100 IP) at any age <= 27, so it includes luck and playing-time selection. (2) The realized window is every season to 27; the model's is the value at 27. (3) The model's players are the 2033-34 picks (PPL 1953-55) aged 18-22 and evaluated now; the realized ones are the 2020-2031 drafts, whose entry ratings are not on file. (4) Both engines read the same current ratings. (5) The WAR scale is OOTP's for realized and the league anchor for the model. (6) A pick without a distribution (promoted players) counts at his expected peak WAR as a point; a pick without an evaluation row drops out.

**Step 1: realized by slot** (cohort: drafted, age <= 21 at entry, at least one stat row, observed through age >= 21; survival = hazard by age 19-27 among players observed at that age, 90% bootstrap CI; `simple` = rate among players observed through 27). Hitters, star by 27:

| slot | vMLB n / observed 27 | vMLB simple | vMLB survival [CI] | eMLB n / observed 27 | eMLB simple | eMLB survival [CI] |
|---|---|---|---|---|---|---|
| 1-5 | 33 / 12 | 42% (5/12) | 43.4% [28.8-58.5] | 30 / 23 | 43% (10/23) | 34.6% [20.0-50.7] |
| 6-15 | 61 / 26 | 4% (1/26) | 18.2% [10.0-28.0] | 61 / 31 | 26% (8/31) | 16.5% [8.2-27.0] |
| 16-30 | 82 / 33 | 3% (1/33) | 1.5% [0.0-4.2] | 89 / 53 | 23% (12/53) | 21.4% [13.7-29.8] |
| 31-60 | 137 / 56 | 4% (2/56) | 4.3% [1.2-8.6] | 167 / 87 | 11% (10/87) | 9.3% [5.1-13.8] |
| 61-150 | 417 / 165 | 2% (4/165) | 2.9% [1.5-4.7] | 364 / 160 | 6% (9/160) | 3.4% [1.8-5.4] |
| 151-300 | 748 / 335 | 1% (3/335) | 0.7% [0.2-1.3] | 408 / 100 | 3% (3/100) | 1.6% [0.3-3.1] |
| 301+ | 1,473 / 659 | 0.2% | 0.1% [0.0-0.4] | 700 / 98 | 1% | 0.2% [0.0-0.7] |

Star or regular by 27 for hitters in slots 1-5: 73% [60-88] vMLB, 85% [73-96] eMLB; 6-15: 51% and 58%. Pitchers, star by 27: vMLB 1-5 0 of 9 (survival 0%), 6-15 25% [7-43] (n 23), 16-30 and below 0-3%; eMLB 1-5 23% [8.5-39.7] (n 24), 6-15 3%, 16-30 3%, 31-150 6-7%. The vMLB hitter slot 6-15 survival (18%) rests on 1 observed-through-27 star because most of that band is still young; the survival estimate carries the early hazards. PPL: 0 stars observed through 27 in any band (drafts start in 1949), reported in the file and not read.

**Step 2: the model's view of recent picks.** Draft years with an entry ratings snapshot: vMLB 2033, 2034 (771 picks); eMLB 2033, 2034 (749); PPL 1953-55 (788; no OOTP overall, so its grades are composite / ceiling). Entry = earliest snapshot's OOTP overall / potential (older composite rows sit on older model scales).

| league | type | slot | picks (with P) | entry ovr / pot -> now | model mean P(star) HEAD / rows | FV / If it works (rows) | realized survival | ratio HEAD / rows |
|---|---|---|---|---|---|---|---|---|
| vMLB | H | 1-5 | 3 (3) | 28 / 69 -> 34 / 56 | 0.0% / 0.0% | 41.7 / 45.3 | 43.4% | >= 87 / >= 87 |
| vMLB | H | 6-15 | 13 (13) | 31 / 72 -> 34 / 55 | 7.7% / 7.7% | 34.6 / 36.1 | 18.2% | 2.4 / 2.4 |
| eMLB | H | 1-5 | 10 (2) | 30 / 60 -> 33 / 54 | 0.7% / 1.6% | 42.5 / 48.5 | 34.6% | 51 / 22 |
| eMLB | H | 6-15 | 15 (3) | 26 / 50 -> 28 / 48 | 0.0% / 0.0% | 36.7 / 40.3 | 16.5% | >= 33 / >= 33 |
| vMLB | P | 1-5 | 1 (1) | 32 / 75 -> 33 / 52 | 0.0% | 40.0 | 0.0% | 0.0 |
| vMLB | P | 6-15 | 3 (3) | 30 / 65 -> 34 / 48 | 0.0% | 36.7 | 25.1% | >= 50 |
| eMLB | P | 1-5 | 9 (2) | 29 / 62 -> 32 / 57 | 6.2% | 47.5 | 23.1% | 3.7 |
| eMLB | P | 6-15 | 19 (3) | 23 / 50 -> 25 / 46 | 2.1% | 40.0 | 3.4% | 1.7 |

Ratio CIs are in `slots_model.md` (for example vMLB hitters 1-5 [56-116], eMLB hitters 1-5 HEAD [20-87]); a model mean under 0.5% is floored at 0.5% and the ratio is then a lower bound. The pitcher and the eMLB top-slot cells have 1-3 players with a distribution.

**Pre-declared reading.** Hitters, both engines: ratio >= 2 in vMLB (87 and 2.4) and >= 1.5 in eMLB (51 / 22 and 33): **top tail too thin for elite entrants**. Pitchers, both engines (identical): mixed (vMLB 0.0 and >= 50, eMLB 3.7 and 1.7). Read this with the limits: the vMLB 1-5 hitter cell is 3 players; the eMLB top bands have 2-3 evaluated players of 10-15 (8 of 10 and 12 of 15 have no stored evaluation row: the eMLB evaluation covers 684 of the 1,119 players drafted in 2033); the realized cohort's entry ratings are unknown.

**All bands together** (expected stars per draft class; model = sum of P(star) over the recent picks per draft year, realized-equivalent = picks x survival rate per class):

| league | type | model HEAD / rows | realized-equivalent | ratio HEAD / rows |
|---|---|---|---|---|
| vMLB | H | 0.50 / 0.52 | 3.95 | 7.9 / 7.6 |
| eMLB (ref) | H | 0.02 / 0.04 | 5.80 | 244 / 156 |
| PPL | H | 0.05 / 0.14 | 0.67 | 13.6 / 4.9 |
| vMLB | P | 0.00 / 0.00 | 1.10 | >100 |
| eMLB (ref) | P | 0.12 / 0.12 | 2.42 | 21 |
| PPL | P | 0.29 / 0.29 | 1.07 | 3.7 |

The model expects 3.7 to 244 times fewer stars per draft class than the earlier classes produced, in every league and both types. The two engines give nearly the same numbers: the gap is not in the closure shape.

**Where the potential goes.** The recent picks' potential falls between the earliest snapshot and now by 6-17 points for the top bands (vMLB hitters 1-5: 69 -> 56, 6-15: 72 -> 55; eMLB 1-5: 60 -> 54, 6-15: 50 -> 48), and their current potential is what the model develops from. Griffin is pre-draft with potential 72 and has not been through that fall.

**Griffin.** Frozen copy: composite 42 / ceiling 70 (OOTP 35 / 72). HEAD: FV 50, fv_continuous 52.3, If it works 56.1, Star % 20.7 (P(star) 20.9% from the distribution, P(SR) 57.8%); rows: fv_continuous 51.9, If it works 56.5, Star % 13.9 (P(SR) 57.2%). Entry snapshots nearest 35 / 72 among eMLB hitter picks were taken at slots 1, 3, 3, 4, 4, 7, 12, 20, 22, 54, 89, 98 (median 10); their current Star % is 0-1.4% (Roman Anthony 28 / 80 -> 34 / 61, 1.4%). Realized rate for those slots: 35% (1-5), 17% (6-15). So his pre-draft Star % of 14-21% sits between the model's post-draft value for similar picks (about 0-1%) and the realized slot rates (17-35%): which of these his potential becomes after the draft decides what the model will say.

**Step 3: what separates the stars inside slots 1-30** (hitters; difference stars minus non-stars, 90% CI; `slots_inside.md`).

| measure | vMLB (22 stars of 140) | eMLB (33 of 150) |
|---|---|---|
| at AA or higher at 20 | 67% vs 14%: +53 [+19, +87] | 71% vs 8%: +64 [+33, +94] |
| at AA or higher at 21 | 88% vs 59%: +29 [+12, +46] | 100% vs 29%: +71 [+57, +85] |
| production band "hi" at 21 | 59% vs 59%: 0 [-23, +22] | 59% vs 36%: +23 [+1, +46] |
| full-time at 21 | 68% vs 39%: +29 [+11, +47] | 42% vs 14%: +29 [+14, +44] |
| work ethic H | 23% vs 39%: -16 [-33, +1] | 47% vs 35%: +12 [-5, +28] |
| entry age (years) | 19.32 vs 19.64: -0.33 [-0.74, +0.09] | 19.45 vs 19.58: -0.13 [-0.43, +0.17] |
| slots 1-5 share | 55% vs 13%: +42 [+24, +60] | 30% vs 15%: +15 [+1, +29] |

Inside the top 30 the stars are the picks who were promoted fast and played early (AA or higher at 20-21, full-time at 21, same sign in both leagues); production relative to the level, work ethic and entry age do not separate them consistently. Promotion speed and playing time are partly the outcome, so they are context, not a predictor. Pitchers (5 and 6 stars) are too few to read: AA or higher at 21 favors stars in both leagues, work ethic favors them in eMLB (+42 [+5, +79]) and not in vMLB (-16 [-48, +16]).

**Decisions needed.**
1. Whether the potential fall of 6-17 points that top picks show between entry and now (the draft-boundary cut, `draft_boundary_revision.py`) is the source of the gap, since the model develops from the post-cut potential while the realized top picks became stars at 17-43%. This sits with the §3ii potential-revision work.
2. Whether the realized slot rates become a stated calibration target for the top end (as a guardrail, not a fit), given that both engines match each other and miss it by the same factor.
3. Which pre-draft potential should be compared with realized slot rates for players still in the draft pool (Griffin), since no pre-draft potential exists for the realized cohorts.

## 3ii. Top-end objection: Konnor Griffin; closure by potential band; talent stationarity; FV definitions (Session 122; report only; both engines: closure-Beta on `golden-pos-H2`, wip row engine `0fcf314` on `golden-hp5`; script `scripts/research/griffin_top_end.py` on `wip/hitter-dev-paths` (`879d648`); reports in `data/baselines/griffin/top_end/{decomp,bands,station,fvdef}.md`)

### Thomas's objection

eMLB Konnor Griffin (pid 57516, SS, 18, Draft, current 42 / evaluated ceiling 73): FV 51.9, peak_war 2.30, If it works 56.5, Star 13.9 %, Bust 14.3 % (row engine; HEAD: FV 52.3, Star 20.7 %, Bust 25.9 %).
- Full realization is about 6.0 WAR (FV about 67). The model expects about 13 of his 31-point gap (closure from 18 = .433).
- Under mean FV with about .43 closure, no raw prospect can reach FV 60+, so "high-end prospect" requires already being a good player. Thomas: he is "an easy 65+".
- The row-engine commit is held until this is answered.

### Step 1: where Griffin's points go (`decomp.md`)

Composite at 27 = current tool grade + F × (ceiling − current), F = the engine's share of the gap closed. (a) + (b) + (e) is exact: (a) net potential revision, (b) growth shortfall against the revised potential, (e) progress beyond the potential (cap at 1). (c) and (d) are separate views of the same loss.

| engine | mean F | expected composite at 27 | not closed | (a) revision | (b) growth | (e) cap | (c) outcomes < 50: share / points | (d) release-as-stall, vMLB / PPL evidence | stall atom |
|---|---|---|---|---|---|---|---|---|---|
| closure-Beta | .433 | 55.4 | 17.6 | **14.5 (83%)** | 3.1 | 0.0 | 31.0% / 9.1 | -0.1 / -0.3 | 22.5% |
| row engine | .435 | 55.5 | 17.5 | **14.4 (82%)** | 3.1 | 0.0 | 21.7% / 6.1 | -0.1 / -0.3 | - |

- Expected potential falls 73 -> 70.7 (19) -> 66.5 (21) -> 63.8 (23) -> 61.9 (25) -> 58.5 (27); expected current rises 42 -> 49.3 (21) -> 53.9 (23) -> 55.4 (25-27).
- The chain cuts about 7-10% of the remaining gap a year through 24, then 29-33% a year at 25-26, where potential converges on current.
- Release-as-stall is negligible (released players are 0-0.2% of the vMLB 17-21 observations, 0% in PPL above potential 50).
- The 10 highest-ceiling hitter prospects aged ≤ 21 per league show the same split on both engines: (a) is 73-86% of the points not closed, (b) 2.8-6.2 points, (e) ≤ 0.3. Ages 15-21, Acc mostly H / VH in vMLB and eMLB; in PPL 6 of 10 are Acc L.

**Evidence behind the rows at 18-21** (own stored cycles; eMLB has no usable hitter cycle and runs on the prior built from these):

| league | ages 18 / 19 / 20 / 21: observations | players | seasons | players with potential >= 65 at the cycle start |
|---|---|---|---|---|
| vMLB | 994 / 1,003 / 1,448 / 1,745 | 556 / 557 / 802 / 964 | 2034 only | 26 / 7 / 11 / 14 |
| PPL | 1,916 / 1,729 / 1,509 / 1,417 | 909 / 814 / 707 / 655 | 1954, 1955 | 90 / 70 / 57 / 41 |

**Answer to Step 1:** potential revision takes his points, not growth. The 0.43 is 0.43 because the measured potentials are cut every year; growth against the revised potential is close to complete (only 3 points short).

### Step 2: one-year development by starting potential, ages 17-21 (`bands.md`)

Annual shares of the bat-unit gap, gap-weighted (the rows' mean); clean one-year cycles of the D3 measurement; 90% CI by player bootstrap. Band = composite ceiling at the cycle start.

| league | band | n (players) | growth share [90%] | revision share [90%] |
|---|---|---|---|---|
| vMLB | < 50 | 5,844 (3,067) | +.102 [+.098, +.106] | -.070 [-.073, -.065] |
| vMLB | 50-59 | 571 (405) | +.093 [+.083, +.104] | -.134 [-.145, -.120] |
| vMLB | 60-64 | 101 (98) | +.077 [+.060, +.095] | -.106 [-.130, -.082] |
| vMLB | **65+** | 177 (140) | **+.041 [+.029, +.052]** | **-.125 [-.146, -.102]** |
| vMLB | all | 6,693 (3,445) | +.098 | -.079 |
| PPL | < 50 | 6,592 (2,051) | +.074 [+.070, +.078] | -.051 [-.055, -.047] |
| PPL | 50-59 | 941 (443) | +.071 [+.063, +.080] | -.087 [-.098, -.080] |
| PPL | 60-64 | 432 (241) | +.052 [+.042, +.061] | -.093 [-.107, -.083] |
| PPL | **65+** | 834 (335) | **+.033 [+.028, +.039]** | **-.104 [-.113, -.094]** |
| PPL | all | 8,799 (2,690) | +.067 | -.065 |
| eMLB (ref; scorecard window 2033-11-09 -> 2034-07-03) | 65+ | 78 (78) | +.077 [+.062, +.095] | **-.002 [-.019, +.011]** |
| eMLB (ref) | all | 2,678 (2,678) | +.107 | -.037 |

- **65+ by Acc:** vMLB L / VL +.00 / -.03 (13 obs), A / H / VH +.045 / -.134 (164); PPL L / VL +.022 / -.081 (64), A / H / VH +.034 / -.106 (770).
- **Released-as-stalled:** 0% of the 65+ band in every league; removing released players moves the population mean by ≤ .001.
- **Top-1% trim:** drops 0 (vMLB) and 1 (PPL) of the 65+ observations; it lowers the population mean by .003 and leaves the 65+ mean unchanged.

**Reading.** In both primary leagues the 65+ band grows at about half the population's share and is cut harder. The engines draw age-only rows (the population), so for a 65+ prospect they are, if anything, generous, and conditioning on potential would lower Griffin further. The exception is eMLB, Griffin's league: in its one scorecard window (0.65 years, reference only) the 65+ band was not cut at all and grew at about twice the vMLB / PPL rate. eMLB runs on the vMLB + PPL prior, whose 65+ band cuts about 10-13% a year.

> **Corrected in §3ll (band on the unblended ceiling).** The bands above use `ratings_history.ceiling_score`, the age-blended projected score with the peak-tool bonus; the engines develop toward the unblended `true_ceiling`. Re-read on the unblended ceiling recomputed at each cycle start (`persistence_study.py bands`; the stored-score column reproduces this table exactly), the 65+ band is smaller and cut harder: vMLB +.030 / **-.196** [-.256, -.138] (25 players; was +.041 / -.125, 140), PPL +.018 / **-.150** [-.172, -.133] (67; was +.033 / -.104, 335). The reading is unchanged in direction (the 65+ band grows at well under half the population's share and is cut harder) and stronger in size. The other bands move by at most .035. Research scripts band by the unblended ceiling from §3ll on.

### Step 3: talent stationarity (`station.md`)

- **Universe:** rostered players (MLB and minors) of the primary league's organizations.
- **Snapshots:** vMLB 2035-04-13, PPL 1955-11-19, eMLB 2034-07-10.
- **Today:** hitters aged 25-30 with tool composite (`latest_ratings.tool_only_score`) ≥ T, per age-year (count / 6).
- **Projection:** cohort sum of P(composite at 27 ≥ T). Players without a distribution count at their current value.
- **Bound:** the count of cohort players whose potential (evaluated ceiling) reaches T, i.e. full realization.

**Hitters, projected / today per age-year / ratio (bound):**

| league | cohort | n | ≥ 60: beta | ≥ 60: rows | ≥ 65: beta | ≥ 65: rows |
|---|---|---|---|---|---|---|
| vMLB | 18 | 79 | 0.0 / 2.2 / .00 (0) | .00 (0) | 0.0 / 0.3 / .00 (0) | .00 (0) |
| vMLB | 19 | 242 | 0.3 / 2.2 / .12 (7) | .12 | 0.0 / 0.3 / .09 (1) | .08 |
| vMLB | 20 | 323 | 0.0 / 2.2 / .01 (3) | .03 | 0.0 / 0.3 / .00 (0) | .00 |
| vMLB | **21** | 446 | 0.0 / 2.2 / .02 (3) | .07 | 0.0 / 0.3 / **.00** (1) | **.11** |
| PPL | 18 | 136 | 0.2 / 3.0 / .08 (4) | .07 | 0.1 / 1.3 / .05 (1) | .05 |
| PPL | 19 | 172 | 0.1 / 3.0 / .02 (5) | .04 | 0.0 / 1.3 / .00 (0) | .00 |
| PPL | 20 | 183 | 0.0 / 3.0 / .01 (2) | .03 | 0.0 / 1.3 / .00 (1) | .01 |
| PPL | **21** | 174 | 0.2 / 3.0 / .06 (5) | .11 | 0.0 / 1.3 / **.01** (2) | **.05** |
| eMLB (ref) | 21 | 296 | 0.4 / 8.7 / .05 (8) | .08 | 0.0 / 5.2 / .01 (4) | .03 |

At ≥ 70: today 0.0 (vMLB), 0.2 (PPL), 3.2 (eMLB) per age-year; projected ≈ 0 everywhere.

Pitchers (spine WAR ≥ the absolute-ladder WAR of FV 60 = 4.2, cohort 21): projected / today 0.2 / 1.0 (vMLB), 0.4 / 1.2 (PPL), 0.2 / 1.0 (eMLB). The engines are the same for pitchers.

**Caveats:**
- Later draftees and signings join after 18, so cohort 21 is the primary comparison.
- Today's counts are small (vMLB ≥ 65: 0.3 a year).
- The projection develops toward the evaluated ceiling, which is 2.6-3.1 points above `ceiling_score` on average for these cohorts.
- Today's 25-30-year-olds were rated under the same scale snapshot, but they may have been rated under different engine settings when they were 21 (eMLB CCP).

**Pre-declared reading (hitters, cohort 21, ≥ 65):** closure-Beta .00 (vMLB) / .01 (PPL): **top tail too thin in absolute terms**. Row engine .11 / .05: **too thin**.

**What the bound adds:** today's 21-year-olds' potentials cannot supply today's counts even at full realization.
- vMLB: 3 have potential ≥ 60 against 2.2 per age-year today; 1 has ≥ 65 against 0.3.
- PPL: 5 against 3.0 at ≥ 60; 2 against 1.3 at ≥ 65.

No closure below 1 reproduces today's stars from these potentials. So the shortfall sits upstream of closure: in where today's stars' potentials came from (raises after 21, entry after 21, or the rating scale of earlier cohorts). The measured cycles show net cuts in every potential band, so the stars cannot be today's top-potential 21-year-olds developing normally. This is the question of the §3jj star trace-back.

### Step 4: FV definitions (`fvdef.md`; no change)

Rebuild check: the ladder grade of the floored mean minus penalties reproduces every stored fv_continuous on both engines (0 of 5,325 / 3,682 / 3,903 off by > .05). Median and non-bust median carry the FV penalties; P75 is If it works as built (floored at FV).

Cells are closure-Beta / row engine:

| player | league | current / ceiling | FV as now | median outcome | non-bust median | P75 (If it works) | Star % | Bust % |
|---|---|---|---|---|---|---|---|---|
| **Konnor Griffin** | eMLB | 42 / 73 | 52.3 / 51.9 | 52.9 / 51.5 | 56.1 / 53.0 | 59.0 / 56.5 | 20.7 / 13.9 | 25.9 / 14.3 |
| Bryce Curry | vMLB | 51 / 76 | 56.8 / 56.8 | 57.4 / 56.9 | 59.1 / 56.9 | 60.7 / 59.2 | 30.7 / 18.8 | 0.0 / 1.0 |
| Steve Ewing | vMLB | 40 / 78 | 51.0 / 50.9 | 51.2 / 50.5 | 53.7 / 52.2 | 57.2 / 56.0 | 12.5 / 6.4 | 22.8 / 13.5 |
| Chad Nance | vMLB | 47 / 70 | 53.2 / 53.5 | 54.1 / 53.6 | 56.4 / 54.1 | 58.2 / 56.9 | 13.7 / 10.0 | 0.0 / 6.1 |
| Bobby Teeple | PPL | 28 / 77 | 52.1 / 51.3 | 52.0 / 50.7 | 55.6 / 52.9 | 59.1 / 56.4 | 21.6 / 14.3 | 27.4 / 16.6 |
| Zach Davis | PPL | 45 / 71 | 53.7 / 54.2 | 54.0 / 54.7 | 56.8 / 55.1 | 59.0 / 58.7 | 19.8 / 19.7 | 0.0 / 9.0 |
| Leon Carter | eMLB | 53 / 69 | 55.5 / 55.5 | 55.2 / 55.6 | 55.2 / 55.8 | 57.6 / 58.3 | 9.0 / 15.4 | 0.0 / 3.7 |
| Rusty Davis, Mead, Musser | vMLB | no gap | = FV | = FV | = FV | = FV | 0 | 0 |

The 20 highest-ceiling hitter prospects per league and the named list are in the report.

**FV 60+ hitter prospects (grade ≥ 57.5) under each definition, beta / rows:**

| league | FV as now | median | non-bust median | P75 |
|---|---|---|---|---|
| vMLB | 1 / 1 | 1 / 1 | 2 / 1 | 3 / 2 |
| PPL | 1 / 1 | 1 / 1 | 1 / 1 | 16 / 7 |
| eMLB (ref) | 1 / 1 | 1 / 1 | 1 / 1 | 3 / 2 |

No definition short of an upper quantile puts Griffin above 56 on the row engine or 59 on HEAD. Reaching FV 65 needs about 5.5 WAR, at the far end of his distribution (Star % 14-21 is the share above FV 60).

### Decisions needed (Thomas)

1. **The FV definition.**
   - Mean (as now), median, non-bust median and P75 differ by at most about 7 points for Griffin, and none reaches 60.
   - "An easy 65+" corresponds to near-full realization. That is a different quantity from any of the definitions above, unless the development itself changes.
2. **eMLB's own revisions.** Griffin's league shows almost no 65+ potential cuts in its one window, while the prior it runs on cuts about 10-13% a year. The options are a measured eMLB revision term (it needs a usable eMLB hitter cycle) or an explicit statement that eMLB stays on the prior.
3. **What a top-tail correction targets.** Stationarity fails on both engines, and the bound shows the gap lies in the potentials of today's young cohorts, not in closure. Changing closure alone cannot fix it. This waits on the §3jj star trace-back.
4. **The row-engine commit** stays held until 1-3 are decided.

## 3kk. Where the top-end potentials go: evaluation coverage, scale drift, age profile, raises, draft boundary (Session 122; report only, apart from a research-script fix; scripts `scripts/research/potential_study.py` (new) and `star_trace.py` / `star_slots.py` (primary-league draft filter); reports in `data/baselines/potential_study/` and `data/baselines/startrace/primary_draft/`)

### Decisions recorded (Thomas, §3kk)

- **The top-end shortfall is in POTENTIALS**, not in development speed or the shape of closure.
  - Griffin's lost points are 83% projected potential cuts (73 -> 58.5).
  - The 65+ band is cut 10-13% of the gap a year (vMLB, PPL).
  - Today's 21-year-olds cannot produce today's stars even at full realization (vMLB: 3 of 446 with potential ≥ 60 vs 2.2 per age-year with composite ≥ 60 at 25-30).
  - Recent vMLB top picks lost 13-17 potential points since entry (hitters 1-5: 69 -> 56; 6-15: 72 -> 55).
  - Both engines agree, so neither closure shape is the issue.
- **FV definition: unchanged for now.** No definition reaches 65 for Griffin while his potential is projected to 58.5.
- **Realized star-by-27 rates by draft slot** (§3jj) join the star check and the stationarity test as stated top-end guardrails: checked, never fitted.
- The row-engine commit and the FV definition stay held until this round.

### League-evidence amendment (Thomas, §3kk; applies to every step below)

- **Decisions and the Step 6 synthesis rest on vMLB and PPL only.** eMLB is reported in every evidence table in its own column and is excluded from every reading, rule and conclusion: CCP boosts and re-grades make its development unreliable as evidence.
- A finding supported only by eMLB is labelled **"eMLB only"** and treated as unconfirmed.
- **§3jj's draft-slot ratios are downgraded to supporting evidence.** Their model side leans on eMLB, and the vMLB slot 1-5 cell holds 3 picks. They stay a checked guardrail, but no decision rests on them. The core top-end evidence is:
  - the vMLB / PPL stationarity test (§3ii Step 3);
  - the 65+ potential-band revisions (§3ii Step 2: vMLB and PPL cut 10-13% of the gap a year);
  - the vMLB top-pick potential drops (§3jj: 13-17 points for slots 1-15).
- **eMLB and the revision rows.** eMLB runs on the vMLB + PPL prior by design (D1; it has no usable hitter cycle of its own). Its one window (scorecard window 2033-11-09 -> 2034-07-03) shows high potentials barely cut: 65+ band revision share **-.002 [-.019, +.011]** against -.10 to -.13 in the primary leagues (§3ii Step 2). Applying the vanilla (vMLB + PPL) revision rows to eMLB is therefore a **stated choice**, kept until eMLB has a clean season of its own. Griffin's 58.5 projected potential is a product of that choice.
- Step 1 (eMLB coverage) is still in scope: it tests for a bug in a league Thomas uses, not development evidence.
- Step 5 is read on vMLB first and PPL second; eMLB is reference only.

### Step 1: eMLB evaluation coverage (not a bug; research-script fix)

Probe on the frozen HEAD copies:

| league | draft | drafted (all `draft_year` rows) | drafted by primary-league organizations | of those evaluated | drafted by co-resident leagues (evaluated) |
|---|---|---|---|---|---|
| eMLB | 2033 | 1,119 | 677 | **677** | 442 (7) |
| eMLB | 2034 | 81 | 0 | - | 81 (0) |
| vMLB | 2033 / 2034 | 588 / 584 | 588 / 584 | 588 / 583 | 0 |
| PPL | 1953 / 1954 / 1955 | 400 / 697 / 500 | 379 / 601 / 400 | 360 / 596 / 400 | 21 / 96 / 100 |

- **The "missing" eMLB rows are other leagues' drafts.** Cuban, Mexican and South African leagues (league ids 119-170: Ciego de Avila, Unión Laguna, Tabasco, Monterrey, Clocolan, Butterworth) co-reside in the eMLB universe and run their own drafts with their own pick 1, as NPB (league 228: Chunichi, Nankai) does in PPL.
  - Their players sit at level 8 (international / foreign) or in those leagues' own minors. The evaluation skips them by design (`evaluation_run`: levels 7 / 8; their organizations are outside the primary league).
  - Every primary-league top-5 pick of 2033 is evaluated (5 of 5).
- **The remaining primary-league gaps are intended:**
  - 18 + 3 PPL draftees left unsigned (level 0, free agent, no team; the free-agent skip, not draft-pool amateurs);
  - one vMLB 2034 draftee and three PPL draftees with no current ratings row.
- **Research bug fixed (not a model bug).** §3jj's slot cohorts counted every `draft_year` row, so a foreign league's pick 1 sat beside eMLB's pick 1. `star_trace.League` now flags draftees whose drafting team belongs to a primary-league organization (`primary_orgs`), and `cohort()` / `star_slots.recent_picks` keep only those.
  - The rerun (`startrace/primary_draft/`) barely moves anything: the historical cohorts already needed primary-league MLB lines, and the model view only ever held evaluated players. Examples:
    - eMLB hitters, slots 6-15: star rate 16.5% -> 17.8%; slots 1-5: 34.6% -> 35.4%.
    - PPL hitters, slots 16-30: 3.3% unchanged.
    - Model-view ratios unchanged to the first decimal.
  - §3jj's conclusions stand. Its "8 of 10 top-5 picks have no evaluation" note was these foreign picks.

### Step 2: scale drift (frame test; `potential_study/drift.md`)

Established MLB players aged 26-31 at the cycle start with ≥ 400 PA (hitters) / ≥ 100 IP (pitchers) in both seasons; one-year cycles; mean-tool points (20-80) and the type's unit; 90% CI by player bootstrap. Engine-switch pairs are excluded as in D3: vMLB 2034-11-04 -> 2034-12-09, PPL 1953-05-04 -> 1954-02-08, eMLB 2033-09-05 -> 2033-11-09.

One-year cycles, ages 26-31 (current / potential change a year):

| measure | vMLB | PPL | eMLB (ref; excluded from the reading) |
|---|---|---|---|
| hitters, mean-tool points | -0.56 to -0.58 / -0.58 to -0.62 (CI excludes 0) | -0.70 to -1.30 / -0.81 to -1.39 | no clean one-year cycle; adjacent-pair chain 26-28: +0.0 to +0.3 / -0.0 to -0.7 per tool |
| hitters, bat unit x 1000 | -5.7 to -5.8 / -5.7 to -6.0 | -3.6 to -8.9 / -4.9 to -9.2 | chain 26-28: +0.4 / -1.7 |
| pitchers, mean-tool points | -0.50 to -0.70 / -0.70 to -0.78 | +0.18 to -0.92 / -0.28 to -0.77 | chain 26-28: +0.1 / -0.5 (unit) |

**Aging expectation and the gradient (decisive).** The aging tables (`AGING_HITTER` / `AGING_PITCHER`) are flat through 28, so the expectation at 26-28 is 0, and the CI excludes 0 in vMLB and PPL. By age at the cycle start, the decline grows steadily (hitters, mean-tool current per year):

| age | vMLB | PPL | eMLB (ref) |
|---|---|---|---|
| 24 | +0.03 | +0.56 | no qualified cycle |
| 25 | -0.25 | -0.14 | - |
| 26 | -0.43 | -0.80 | - |
| 27 | -0.56 | -1.14 | - |
| 28 | -0.76 | -1.20 | - |
| 29 | -0.83 | -1.10 | - |
| 30 | -0.94 | -1.33 | - |

- A scale drift moves every age alike; this gradient is **ratings aging, starting at 25-26**.
- The fixed-age prospect cross-section does not drift between engine switches either. vMLB mean potential at 18 is 46.0 (2033-07-29) -> 45.9 (2034-11-04), at 22 44.1 -> 43.6; PPL at 18 is 47.7 -> 46.7 over 2.5 years.
- The engine switches themselves lower every age by 1.4-3.6 points (vMLB 2034-11 -> 12: 45.9 -> 43.2 at 18). They are one-time rescales, already excluded from the rows.

**Reading: no scale drift in vMLB or PPL.** The pre-declared frame re-measurement was run anyway:

| measure (as measured / framed) | vMLB | PPL | eMLB (ref) |
|---|---|---|---|
| 65+ band revision share | -.125 / -.085 | -.104 / -.074 | no learned hitter seasons (runs on the prior) |
| all 17-21 revision share | -.079 / -.010 | -.065 / -.023 | - |
| Griffin's potential composite at 27, chained on that league's rates | 58.4 / 69.6 | 58.7 / 68.3 | - |

It is **not a valid correction**: the frame it subtracts is aging, not a rescale, so it would credit every prospect with growth that aging takes back. Nothing is wired in.

**Side finding (its own item):** established hitters' ratings decline from 25-26 (vMLB -0.4 to -0.8 points a year at 26-28; PPL -0.8 to -1.2), while the WAR aging tables hold WAR flat through 28.

### Step 3: age profile of high potentials (`potential_study/profile.md`)

Mean-tool points; the universe is every rated player at the snapshot except those now in a co-resident league's organization (history keeps no team).

**Players with potential ≥ 60 by age, hitters, latest snapshot:**

| age | vMLB (2035-04-06) | PPL (1955-11-19) | eMLB (ref; 2034-07-03) |
|---|---|---|---|
| 18 | 4 | 24 | 27 |
| 19 | 5 | 9 | 13 |
| 20 | 3 | 15 | 14 |
| 21 | 3 | 19 | 21 |
| 22 | 2 | 13 | 19 |
| 23 | 4 | 7 | 17 |
| 24 | 4 | 5 | 11 |
| 25 | 1 | 2 | 4 |

- **On the tool potentials, high potentials do not rise between 21 and 25** at a fixed snapshot: flat in vMLB, falling in PPL (eMLB, reference: also falling).
- The composite-scale contrast at the latest vMLB snapshot (`ceiling_score` ≥ 60: 0-2 a year at 18-22 vs 13 / 11 / 9 at 23-25) is largely an artifact. `ceiling_score` is the age-blended projected score (`ceiling.compute_ceiling`: potential × w(age) + current × (1 − w), w = 0.95 at 16 to 0.30 at 30+). At equal tool potentials it reads 17-21-year-olds 3-5 points below 25-30-year-olds (vMLB -3.8 to -4.4; PPL about -4.5; high-potential prospects -4 to -8; eMLB reference -2 to -3.4). This is a property of the formula, so it holds in every league.
  - The engines develop toward the unblended true ceiling (`player_evaluation.ceiling`, e.g. Griffin 73 vs `ceiling_score` 70), so FV and the §3ii stationarity bound are unaffected.
  - §3ii's potential bands (Step 2) used `ceiling_score`, so its 65+ band is the blended one.
- **Where today's 23-25 high potentials came from** (state at the earliest snapshot):

Each cell: aged 23-25 now / already ≥ T then / present but lower then, i.e. raised (mean then) / absent then (later entrants).

| type, T | vMLB | PPL | eMLB (ref) |
|---|---|---|---|
| hitters, 60 | 9 / 4 / 5 (58.5) / 0 | 14 / 8 / 3 (57.9) / 3 | 32 / 20 / 10 (58.6) / 2 |
| hitters, 65 | 3 / 2 / 1 (62.5) / 0 | 6 / 2 / 2 (61.9) / 2 | 9 / 7 / 1 (64.0) / 1 |
| pitchers, 60 | 18 / 9 / 9 (55.7) / 0 | 12 / 6 / 5 (56.0) / 1 | 29 / 16 / 13 (58.2) / 0 |
| pitchers, 65 | 3 / 3 / 0 / 0 | 3 / 0 / 3 (58.3) / 0 | 7 / 4 / 3 (60.8) / 0 |

About half of today's high potentials at 23-25 in vMLB and PPL were raised from just below the line (exception: vMLB's three 65+ pitchers were all there already). Late entrants matter only in PPL.

### Step 4: raises conditioned on growth (`potential_study/raises.md`)

Clean one-year cycles, prospects 18-25, mean-tool points. P(potential raised ≥ 3) / mean potential change by one-year current change (all gaps):

| type, growth band | vMLB | PPL | eMLB (ref) |
|---|---|---|---|
| hitters, ≤ 0 | 0.2% / -1.12 | 0.1% / -1.60 | no clean one-year cycle |
| hitters, 0-3 | 0.9% / -0.62 | 1.4% / -1.09 | - |
| hitters, 3-6 | 3.1% / -0.46 | 3.1% / -0.83 | - |
| hitters, ≥ 6 | 8.3% / +0.34 | 14.8% / +0.17 | - |
| hitters, correlation (growth, revision) | +0.23 (n 8,416) | +0.19 | - |
| pitchers, ≤ 0 | 2.7% / -0.83 | 2.6% / -1.60 | - |
| pitchers, 0-3 | 7.2% / -0.19 | 8.4% / -0.44 | - |
| pitchers, 3-6 | 11.6% / +0.29 | 21.6% / +0.61 | - |
| pitchers, ≥ 6 | 21.6% / +1.05 | 60.2% / +3.27 | - |
| pitchers, correlation | +0.25 | +0.41 | - |

Within a growth band, a small starting gap means more raises (vMLB hitters growing 3-6 with gap < 5: 13.5% raised, mean +1.72; gap ≥ 10: 1.7%, -0.96).

**Cross-year (PPL, adjacent windows of ≥ 180 days):** year-1 growth predicts year-2 revision.
- Hitters, year-2 mean potential change by year-1 growth band: -1.14 (≤ 0), -0.80 (0-3), -0.31 (3-6), +1.17 (≥ 6; n 16); correlation +0.12.
- Pitchers: -0.55, -0.20, +0.34, +0.40; correlation +0.15.

**Reading.** Revisions are not independent of growth. Within a year the rows already pair them: hitters draw (g, r) from one player-year, pitchers draw triples. Across years, the rows draw each year independently (D4), so the measured persistence (fast developers keep being raised) is missing.

### Step 5: the draft boundary (`potential_study/boundary.md`)

Primary-league draftees of the last two drafts with a pre-draft snapshot; mean-tool potential per adjacent step against age-matched undrafted prospects at the same step.

Read in order: vMLB first, PPL second; eMLB reference only. Each cell: total excess change over all steps (draftees - undrafted); largest excess step (share of the total).

| type | vMLB (2034 draft) | PPL (1954 / 1955 drafts) | eMLB (ref; 2033 draft) |
|---|---|---|---|
| hitters | -0.12; 2034-07-13 -> 08-04 -0.37 (no net excess) | -1.71 / -1.63; Jul -> Nov 1954 -0.68 (40%) / Aug -> Oct 1955 -0.89 (55%) | +0.80; none (draftees gain against undrafted) |
| pitchers | +0.21; none | -2.15 / -2.31; Jul -> Nov 1954 -0.69 (32%) / Dec 1954 -> Feb 1955 -0.77 (33%) | +1.42; none |

- **Post-step yearly revision**, gap-weighted unit share against the chained rate at the same age:
  - vMLB: the post-step window runs through the excluded engine switch (-1.4 to -1.8 points for everyone), so only the excess column is meaningful.
  - PPL hitters 1954: -.168 (slots 1-30) / -.195 (31-100) / -.113 (101+) vs -.09 to -.094.
  - PPL pitchers 1954: -.186 / -.100 / -.062 vs -.04.
  - eMLB (ref) hitters 2033: +.08 to +.09 vs -.088.
- **Reading (vMLB and PPL).**
  - vMLB, the first read, has no draftee-specific loss for hitters or pitchers.
  - In PPL, draftees lose 1.6-2.3 points more than undrafted prospects over two seasons; the draft step holds 32-55% of it and the rest is spread over the following year.
  - A one-time boundary step is therefore not supported as a general rule, and nothing in the primary leagues calls for one for undrafted pool players like Griffin.
  - eMLB (reference, eMLB only, unconfirmed): draftees gain against undrafted prospects.

### Step 6: synthesis

Verdicts and evidence are vMLB and PPL only; the eMLB column is reference and carries no weight.

| explanation | supported? (vMLB + PPL) | evidence (vMLB + PPL) | eMLB (ref) | minimal change (estimated, not built) | expected effect | what would falsify it |
|---|---|---|---|---|---|---|
| (a) scale drift in 2033-35 | **No** | The established decline has a monotone age gradient from 25 (aging); fixed-age prospect means are stable between switches; switches are one-time rescales already excluded | no qualified cycle | none (the framed rows would remove real aging) | - | a flat-by-age established decline in a later vMLB or PPL season, or the age-18 mean falling outside a switch |
| (b) raises created during development that the rows miss | **Partly** | About half of today's 23-25 high potentials were raised from just below the line; raises rise steeply with growth (correlation +0.19 to +0.41); the within-year link is in the rows, the cross-year persistence (PPL +0.12 / +0.15) is not | no clean cycle | year-to-year rank persistence in the path draws (a measured correlation between a path's growth rank in year t and its row in year t + 1), marginals unchanged | mean closure unchanged, so FV moves little (Griffin about 0 to +1 through the floored mean); the upper tail widens (Star % and P75 up); the stationarity gap narrows, but only partly, because the potentials at 21 already bound the top (§3ii) | the persistence disappears in vMLB's second season, or two-year coverage is already calibrated without it |
| (c) a one-time draft-boundary re-scout compounded as yearly cuts | **No as a general rule (PPL only)** | vMLB (first read) has no excess; PPL's excess is split between the draft step and the year after | draftees gain (eMLB only) | none, or a per-league measured step for PPL | lowers PPL top picks further; nothing changes in vMLB, or for Griffin | a vMLB draft class showing a PPL-sized excess |
| (d) other | **Open** | On true ceilings, today's 21-year-olds bound the top below today's 25-30 composite currents (§3ii: 3 vs 2.2 a year at ≥ 60 in vMLB), while on tool potentials vMLB's 18-22 cohorts hold as many high potentials as 23-25 | - | decompose the 25-30 composite current against the young true ceilings by facet (bat / fielding / baserunning) to find which facet's potential is under-read | - | the facets reconcile (then the gap is cohort quality) |

**The measured yearly cuts of high potentials are real** in vMLB and PPL (not drift, not a boundary artifact). Griffin's projected potential of about 58.5 stands under the current evidence, with one stated condition: it comes from applying the vMLB + PPL revision rows to eMLB, whose own single window barely cuts high potentials (-.002; eMLB only, unconfirmed). Only (b) and the open facet question (d) can still move the top tail in the primary leagues.

### Decisions needed (Thomas)

1. Whether to measure year-to-year persistence and prototype a persistence-aware path draw (b) on copies.
2. Whether to run the facet decomposition (d) before anything else.
3. Whether ratings aging from 25-26 against the WAR aging tables becomes its own item.
4. Whether a PPL-only draft-boundary step is wanted (c), given that vMLB has none.
5. Whether the stated choice of vanilla revision rows for eMLB stays as is until eMLB has a clean season of its own (the default recorded above).

## 3ll. Defensive development (not measurable from the frozen copies), facet breakdown, persistence, unblended-ceiling bands (Session 122; report only; scripts `scripts/research/defense_development.py` and `scripts/research/persistence_study.py` (new); reports in `data/baselines/defense_dev/{provenance,facets}.md` and `data/baselines/persistence/{persist,spread,bands}.md`)

### Decisions recorded (Thomas, §3ll)

- Scale drift and a draft-boundary re-scout are ruled out (vMLB, PPL). The yearly cuts of high potentials are real. No PPL-only draft step. eMLB stays on the vMLB + PPL rows (the stated choice of §3kk).
- New lead (planning session): OOTP fielding ratings have no potentials, and the development paths hold defense flat at the current rating. The cross-section of the frozen copies shows mean fielding ratings rising about 8-12 points from 17-18 to 25-27 at SS, CF and C in vMLB and PPL. If that is development, every up-the-middle prospect's ceiling and path omit about 1 WAR. Cross-sections mix development with selection; a longitudinal test decides.
- Ratings aging from 25-26 against the WAR aging tables (flat through 28) becomes a new Phase 4 item, reported later.
- Persistence (§3kk (b)): measured in this round, prototyped later, after defense.
- Research scripts use the unblended ceiling the engines use (`true_ceiling`), not the age-blended `ceiling_score`; the §3ii 65+ band is re-read on it (correction note under §3ii Step 2).
- League evidence as in §3kk: readings rest on vMLB and PPL; eMLB in its own column, excluded.

### Step 1: defensive development, longitudinal (`provenance.md`): NOT MEASURABLE from the frozen copies

| measure | vMLB | PPL | eMLB (ref) |
|---|---|---|---|
| as-of copy: ratings date / its last game | 2033-09-16 / 2035-04-12 | 1953-04-10 / 1955-10-05 | 2033-11-09 / 2034-07-09 |
| later copy (baseline-s112): ratings date | 2035-04-13 | 1955-11-19 | 2034-07-10 |
| players rated in both | 12,960 | 5,157 | 14,977 |
| all ten fielding tools identical at both dates | **12,960 (100.0%)** | **5,157 (100.0%)** | 14,977 (100.0%) |
| four hitting tools identical | 4,170 (32.2%) | 1,581 (30.7%) | 4,171 (27.8%) |
| listed position changed | 0 of 70,095 | 0 of 32,084 | 0 of 45,537 |
| fielding columns in `ratings_history` | none | none | none |

- **The as-of copies are rebuilds, not snapshots.** Each holds games through the later date, and its hitting tools differ from the later copy's (they match `ratings_history` at the as-of date), so its ratings row was evidently rebuilt from `ratings_history`. `ratings_history` stores the hitting and pitching tools but no fielding tool, so the rebuild carried the later copy's fielding (and listed position) into the as-of date. Every as-of fielding rating is the later one; the identity is exact for every player in every league.
- **Consequence:** the frozen copies hold one fielding observation per player. No longitudinal change can be measured, so the per-tool / per-age table, the dependence on the starting rating, the released-as-stalled variant and the engine-switch check on fielding (all as briefed) cannot be computed. Development and selection cannot be separated with these data. Nothing was fitted or substituted.
- **Side finding (the scorecard):** every as-of prospect evaluation (the checkpoint scorecard and the Phase 4 guardrail runs, `scorecard/*asof`, `new*`) used the later fielding ratings and listed positions, so its fielding facet and positional bucket carry information from 1.5-2.6 seasons later. Size unknown until a second fielding observation exists; if OOTP's fielding ratings do change with age, the scorecard's prospect sections are optimistic for up-the-middle prospects.
- **Where a second observation can come from:** (a) store the ten fielding tools in `ratings_history` from the next refresh (a schema and refresh change; one season of history gives the first one-year measurement); (b) a third frozen date taken from the live leagues now, if their game dates have moved past the baseline-s112 dates (reading live data needs Thomas's permission; not done); (c) an indirect, noisy test: the same MLB players' observed fielding runs (ZR, framing per inning) by age in `fielding_stats`.

### Step 2: facet breakdown (`facets.md`; closure-Beta copies `golden-pos-H2`)

Runs per facet (600-PA basis) from the chain's facet functions; the recomputed composite matches the stored one within 1 point for 70-90% of players (mean differences ≤ +0.25, mean absolute difference 0.4-1.1). Universe: rostered players of the primary league's organizations.

| measure | vMLB | PPL | eMLB (ref) |
|---|---|---|---|
| today: tool composite ≥ 60, ages 25-30: n; bat / baserunning / fielding / positional | 13; +17.1 / +0.2 / **+8.7** / +0.7 | 18; +20.2 / +0.2 / **+14.3** / +4.0 | 52; +25.8 / +0.1 / +8.9 / +2.9 |
| cohorts 18-21, ceiling ≥ 60 (full realization) | 13; +28.9 / +0.3 / **+2.2** / -3.6 | 16; +39.2 / +0.1 / **+2.6** / -1.3 | 32; +25.1 / -0.3 / +2.0 / +1.7 |
| difference (today - young) | -11.8 / -0.0 / **+6.5** / **+4.4** | -18.9 / +0.1 / **+11.7** / **+5.3** | +0.7 / +0.4 / +6.9 / +1.1 |
| buckets, today ≥ 60 | 2B 2, C 1, CF 4, COF 4, SS 2 | 2B 4, 3B 2, COF 1, SS 11 | 1B 2, 2B 5, 3B 3, C 11, CF 11, COF 4, SS 16 |
| buckets, young ceiling ≥ 60 | 1B 4, 2B 2, 3B 1, CF 1, COF 5 | 1B 2, 2B 3, 3B 2, COF 6, SS 3 | 1B 2, 2B 7, C 8, CF 2, COF 7, SS 6 |

- **§3kk (d) answered in vMLB and PPL:** today's 60+ hitters are glove-and-position players (fielding +6.5 / +11.7 runs and positional +4.4 / +5.3 runs above the young top group); the young cohorts' 60+ ceilings are bat-first corner and first-base profiles with 12-19 more bat runs. Few young up-the-middle players reach a 60 ceiling (vMLB: 2B 2, CF 1 of 13): with fielding held flat at today's lower ratings, their bat potentials do not carry them there.

**Cross-sectional fielding rise, 17-18 -> 25-27 (bucket; selection and development mixed):**

| bucket, tools | vMLB | PPL | eMLB (ref) |
|---|---|---|---|
| SS: ifr / ifa / ife | +9.6 / +10.8 / +5.3 | +12.9 / +11.3 / +14.4 | +9.5 / +8.7 / +16.3 |
| CF: ofr / ofa / ofe | +28.0 / +12.4 / +22.8 | +15.0 / -1.4 / +9.6 | -1.1 / +4.4 / +9.8 |
| C: c_frm / c_blk / c_arm | +15.2 / +10.3 / +7.8 | +7.3 / +4.4 / +6.2 | +11.5 / +9.4 / +8.8 |

**Upper bound (not a measurement): the whole cross-sectional rise taken as development to 27,** added to each young player's fielding and, for the projection, to every path (closure-Beta distributions as stored). Ratio = projected count at 27 / today per age-year.

| cohort | measure | vMLB | PPL | eMLB (ref) |
|---|---|---|---|---|
| 18-21 | composite points gained at the ceiling: cohort mean / up-the-middle (C, SS, 2B, CF) | +1.0 to +2.3 / +2.2 to +4.6 | +0.9 to +1.7 / +1.3 to +2.9 | +0.6 to +1.7 / +0.9 to +2.9 |
| 19 | ratio ≥ 60: before -> after | .12 -> .21 | .02 -> .14 | .03 -> .09 |
| 20 | ratio ≥ 60 | .01 -> .48 | .01 -> .07 | .04 -> .14 |
| **21** | **ratio ≥ 60** | **.02 -> .07** | **.06 -> .07** | .05 -> .07 |
| **21** | **ratio ≥ 65** | **.00 -> .01** | **.01 -> .02** | .01 -> .02 |

Named prospects (bound, closure-Beta rebuilt; the rebuild reproduces the stored fv_continuous): vMLB Joe Read (SS, 22) 54.2 -> 58.6 (Star % 0 -> 7.1), Chad Nance (C, 20) 53.2 -> 55.6 (13.7 -> 22.0), Noel Rosner (CF, 22) 55.5 -> 57.2, Rusty Davis (C, 24) 55.8 -> 56.7; eMLB (ref) Konnor Griffin (SS, 18) 52.3 -> 55.4 (20.7 -> 33.7).

**Reading.** At its upper bound, defensive development adds 1-3 composite points to the average young ceiling (2-5 for up-the-middle) and closes little of the stationarity gap at cohort 21 (≥ 60: +.05 in vMLB, +.01 in PPL; ≥ 65: +.01). It does not explain the top-end shortfall on its own; the gap stays upstream, in the young up-the-middle players' bat potentials (the §3kk cuts). It would still move individual up-the-middle prospects by 2-4 FV points, which matters for ranking even if not for stationarity.

### Step 3: persistence (`persist.md`, `spread.md`; report only)

Spearman rank correlation of a player's share in one window with the next (hitters' bat unit; prospects 17-25 with a positive gap). PPL: windows ≥ 180 days (1954-02-08 -> 1954-11-08, then 1954-11-08 -> 1955-06-06 adjacent, or 1954-12-05 -> 1955-06-06 separated). vMLB: one half-year chain before its engine switch (2033-07-29 -> 2034-03-17 -> 2034-10-07), adjacent only (no separated pair). Adjacent windows share the middle snapshot, whose scouting noise biases the growth correlation down.

| measure | PPL (primary): separated [90%] (adjacent) | vMLB (support): adjacent [90%] | eMLB (ref) |
|---|---|---|---|
| hitters, growth t vs t+1, all 17-25 | **+.12 [+.09, +.15]** (+.11), n 3,063 | -.04 [-.06, -.01], n 4,836 | no window pair |
| by age 17-19 / 20-22 / 23-25 | +.16 / +.08 / -.04 | +.02 / -.07 / -.21 | - |
| hitters, revision t vs t+1, all | **+.13 [+.09, +.16]** (+.12) | -.11 [-.13, -.09] | - |
| by age 17-19 / 20-22 / 23-25 | +.13 / +.20 / +.03 | -.06 / -.09 / -.18 | - |
| growth, by unblended potential < 50 / 50-59 / 60-64 / 65+ | +.10 / +.11 / +.20 / -.05 (n 56; CI ±.25) | -.04 / -.04 / +.06 / -.03 (n 26) | - |
| revision, by potential band | +.12 / +.14 / +.33 / +.25 | -.10 / -.16 / -.33 / +.44 | - |
| pitchers, growth / revision (all) | +.07 / +.19 | -.08 / -.06 | - |

- **PPL persistence is small and positive** (+.12 growth, +.13 revision), concentrated at 17-22, gone by 23-25. vMLB's only chain reads negative; it shares its middle snapshot (a preseason snapshot at 2034-03-17), and vMLB has no separated pair before its engine switch, so vMLB cannot confirm or refute until it has a second season. No clear difference by potential band (the 60+ cells hold 26-85 players).

**What a persistence-aware draw would change** (paths from the clean one-year rows with the growth rank carried at rho = +.12, marginals unchanged; not built). For a 65+ prospect at the band's mean current / ceiling:

| start age | measure | PPL (own rho) | vMLB (PPL's rho; support) |
|---|---|---|---|
| 18 | SD of F: rho 0 -> .12 | .278 -> .303 | .331 -> .377 |
| 18 | P(composite ≥ 60 at 27) / P(≥ 65) | 5.5% -> 6.3% / 2.2% -> 2.5% | 21.7% -> 22.3% / 8.2% -> 8.6% |
| 21 | P(≥ 60) / P(≥ 65) | 12.1% -> 13.0% / 4.0% -> 4.6% | 19.0% -> 19.3% / 10.8% -> 11.2% |
| 18-21 | mean F | -.01 (the cap at 1 binds more often) | -.02 |

At the measured rho, the top tail of a 65+ prospect grows by about 5-15% relative (under 1 point of probability); the stationarity ratio would move from .07 to about .08. Persistence is real in PPL but small.

### Step 4: defensive-development prototype: NOT RUN

The prototype's input, the Step 1 measured fielding development per age, does not exist in the frozen copies (Step 1). Building it from the cross-section would put a selection-confounded number into the evaluation path, and the brief makes the longitudinal test the decider. No wip branch, golden copy or as-of copy was made. The Step 2 upper bound gives the largest effect the change could have on the stationarity ratios and on Griffin and the named list (closure-Beta). The row engine, coverage, guardrail, slot-ratio and established-player checks wait for a measured input; the as-of guardrail would in any case score against copies that carry the later fielding (Step 1 side finding).

### Decisions needed (Thomas)

1. The source of a second fielding observation: (a) store the fielding tools in `ratings_history` from the next refresh (code change; first measurement after one season); (b) freeze the live leagues now as a third date (needs permission to read live data); (c) the indirect test on MLB fielding runs by age.
2. Whether to run the defense prototype now on the cross-sectional upper bound as a labelled sensitivity, or hold it for a measurement.
3. How to treat the scorecard's prospect sections given the as-of copies' later fielding and positions (a caveat now; a rebuild needs a real earlier fielding snapshot).
4. Persistence: the PPL rho (+.12) moves the 65+ tail by 5-15% relative. Prototype it next as planned, or deprioritize it.
5. With defense blocked, the next item: the persistence prototype, the new ratings-aging item, or the held row-engine commit.

## 3mm. Live snapshot copies, defensive development measured (not supported by the rule), scorecard caveat, ratings aging against WAR aging (Session 122; report only; scripts `scripts/research/defense_longitudinal.py` and `scripts/research/aging_study.py` (new), `scorecard_score.py` (caveat); reports in `data/baselines/defense_dev/long3mm/{switch,long}.md` and `data/baselines/aging/aging.md`)

### Decisions recorded (Thomas, §3mm)

- Second fielding observation: read-only snapshot copies of the live leagues (Thomas's main checkout at `39e03c9` stores fielding in `ratings_history`), paired with the frozen baseline-s112 latest ratings.
- The defense prototype waits for that measurement; no upper-bound candidate.
- Scorecard caveat added now (Step 3).
- Persistence (§3ll): measured and small (PPL +.12, gone by 23-25, top-tail lift 5-15%); deprioritised, revisit when vMLB has a second season. Not built.
- Next independent item: ratings aging against WAR aging (Step 4).

### Step 1: live snapshot copies (read-only)

| league | source | copy | copied at | ratings / fielding snapshot |
|---|---|---|---|---|
| vMLB | `data/vmlb/league.db` + `config/` | `data/baselines/live-2035-07/vmlb` | 2026-12-09T16:16:43 | 2035-07-20 (fielding in `ratings_history` for 15,246 players at that date only) |
| PPL | `data/ppl/league.db` + `config/` | `data/baselines/live-1956-05/ppl` | 2026-12-09T16:16:43 | 1956-05-21 (10,632 players, that date only) |
| eMLB | - | not copied | - | no fielding in history yet |

The live databases were opened only as `file:...?mode=ro` and copied with sqlite3's online backup API (`scorecard/jobs/live_copy.py`); config files with `shutil.copy2`. No `init_schema`, calibrate, refresh or app ran against them or against the copies.

### Step 2: defensive development, longitudinal (`long3mm/switch.md`, `long3mm/long.md`)

**Switch check (D3 rule, hitting and fielding over the same pair):**

| measure | vMLB 2035-04-13 -> 2035-07-20 (98 days) | PPL 1955-11-19 -> 1956-05-21 (184 days) | eMLB (ref) |
|---|---|---|---|
| D3 on the later copy's history (snapshots inside the window) | 04-06, 05-04, 06-01, 07-20: no switch, no exclusion | 11-19, 02-08, 04-30, 05-21: no switch, no exclusion | no pair |
| median change on the pair, every fielding and hitting tool (current and potential), all players and established 28-33 | 0 raw points everywhere (means -0.6 to +0.3) | 0 everywhere (means -1.1 to +0.5) | - |
| verdict | no switch | no switch. The fielding pair is 184 days, 4 days over the 180-day rule (hitting snapshots inside it are 21-82 days apart): **an explicit exception** (Thomas, §3mm) | - |

**Longitudinal change, mean 20-80 points a year** (window change x 365.25 / window days; 3- and 6-month windows, vMLB in season, PPL offseason into spring, so possibly seasonal; ratings move in display steps of 5, so a cell is mostly the share of players moving one step). Population (D) = same listed position at both dates, released dropped; (A) = all hitters, released carried as stalled. Full tables (populations A-D, all ten tools, ages to 31) in `long3mm/long.md`.

| tool (position) | vMLB (D) 17-18 / 19-20 / 21-22 [90%] | PPL (D) 17-18 / 19-20 / 21-22 | vMLB (A) 19-20 / 21-22 | PPL (A) 19-20 / 21-22 |
|---|---|---|---|---|
| ifr (SS) | -1.72 [-3.15, -0.29] / +1.55 [+0.31, +3.11] / +0.00 [-0.54, +0.54] | +0.47 [+0.16, +0.95] / +0.70 [+0.28, +1.12] / +0.24 [-0.48, +0.97] | +0.81 / +0.25 | +0.27 / +0.14 |
| ifa (SS) | -0.86 / +0.93 / -0.27 (CIs span 0) | +0.32 [+0.00, +0.79] / -0.14 / -0.24 | +0.22 / +0.08 | -0.02 / +0.10 |
| ife (SS) | +0.29 / +0.93 / +2.16 [+1.08, +3.51] | +0.16 / +0.56 / +0.24 (CIs reach 0) | +0.20 / +0.29 | +0.05 / +0.17 |
| ofr (CF) | +0.00 / +0.76 / +1.14 [+0.00, +2.47] | +0.11 / +0.52 [+0.13, +0.90] / +0.16 | +0.34 / +0.52 | +0.32 / +0.24 |
| c_frm (C) | +0.00 / +1.12 [+0.16, +2.25] / +0.75 [+0.00, +1.51] | +0.39 / +0.37 / +0.46 [+0.15, +0.92] | +0.03 / -0.02 | -0.02 / +0.05 |
| c_blk (C) | -1.18 / +0.32 / +0.00 | +0.26 / +0.00 / +0.76 [+0.31, +1.37] | -0.28 / -0.17 | +0.00 / +0.10 |
| n per (D) cell | 53-173 | 41-92 | 666 / 961 | 435 / 415 |

- **Older ages decline.** Fielding ratings fall from 25: vMLB (A) 25-27 -0.79 to -1.40 a year (ifr, ifa, ife, ofr), 28-31 -0.35 to -1.28; PPL (A) 25-27 -0.19 to -0.39. Fielding ages like the hitting tools (§3kk), in vMLB within one season.
- **Released players** change little: 144 (vMLB) and 106 (PPL) released; (A) and (B) differ by ≤ .05 a year in every young cell.
- **Dependence on the starting rating:** positive within age band, strong in vMLB (D: ifr +0.27, ife +0.21, ofr +0.17 a year per point of gap to the age-27 mean), weak in PPL (+0.01 to +0.05). Part of this is regression to the mean from scouting noise in the first rating.

**Development against selection** (cross-sectional rise per year between adjacent age bands at the first date, listed position, against the longitudinal (D) rate in the lower band; share = development):

| position, tool | vMLB: 17-18 -> 19-20 / 19-20 -> 21-22 / 21-22 -> 23-24 | PPL | eMLB (ref) |
|---|---|---|---|
| SS ifr | cs +1.40, long -1.72 / cs +1.86, long +1.55 (83%) / cs +2.03, long +0.00 (0%) | cs -0.24 / cs +2.60, long +0.70 (27%) / cs +0.39, long +0.24 (62%) | no pair |
| SS ife | 54% / 464% / 71% (cs +0.53 / +0.20 / +3.03) | 12% / 23% / - | - |
| CF ofr | 0% / 39% / 43% (cs +0.21 / +1.94 / +2.68) | 8% / 53% / 28% (cs +1.44 / +0.98 / +0.57) | - |
| C c_frm | 0% / 42% / 58% (cs +0.90 / +2.65 / +1.31) | 67% / 25% / 40% (cs +0.57 / +1.48 / +1.15) | - |
| C c_blk | - / 12% / 0% | 42% / 0% / 40% | - |

**Reading.** Fielding ratings do develop at 17-22 (most young cells positive, a few with CIs above 0), and they decline from 25. The development is small: where positive, about +0.2 to +2.2 points a year at the position (most cells under +1) against a cross-sectional rise of +1 to +3, so development carries roughly a quarter to a half of the cross-sectional rise where the cross-section rises at all, and selection the rest. The per-cell precision is low (one 3- or 6-month window, 40-170 players per cell, 5-point display steps).

**Gate (pre-declared: in BOTH vMLB and PPL, population (D)'s 90% CI excludes 0 at 17-18, 19-20 and 21-22 for SS ifr / ifa / ife, CF ofr, C c_frm / c_blk): NOT SUPPORTED.** Passes: vMLB 3 of 18 cells (ifr 19-20, ife 21-22, c_frm 19-20), PPL 5 of 18 (ifr 17-18 and 19-20, ofr 19-20, c_frm 21-22, c_blk 21-22). No prototype was run, as briefed.

### Step 3: scorecard caveat (docs)

Added where the as-of prospect results are read:
- `data/baselines/scorecard/report.md` (the checkpoint scorecard report): under the title and at the top of section 2.
- `scripts/research/scorecard_score.py` (`ASOF_CAVEAT`): every future scorecard and guardrail report prints it under the title and in section 2.
- STATUS §3a (the scorecard's entry) and `docs/tools_reference.md` (the scorecard scripts' entry).

Text: the as-of prospect evaluations used fielding ratings and listed positions from 1.5-2.6 seasons later (the as-of copies were rebuilt from `ratings_history`, which held no fielding then); the hitter prospect results (sections 2, C, A) carry this bias; a clean rebuild needs a real earlier fielding snapshot, which `ratings_history` stores from 2035-07-20 (vMLB) / 1956-05-21 (PPL) on.

### Step 4: ratings aging against WAR aging (`aging/aging.md`; report only)

Within-player realized MLB WAR rate (hitters per 600 PA, ≥ 200 PA a season; pitchers blended WAR per 180 IP SP / 65 IP RP) at age a over the player's own 25-26 rate (≥ 400 PA / 100 IP SP / 40 IP RP over those two seasons), ratio of means, complete seasons (vMLB 2018-2034, PPL 1938-1955). Survivorship handled three ways, which bracket the truth:
- **(S) survivors only**: a player counts at an age only with a counting season (biased high: those who decline leave);
- **(R) drop-outs at replacement**: after 26, a based player with no counting season in a complete season counts at 0 (biased low: some leave for other reasons or play less but well);
- **(D) delta method**: the same player's change between adjacent ages, chained (no base-season selection, but survivors only and regression to the mean from the selected year t).

The model rebased to 25-26 = 1: `AGING_HITTER` / `AGING_PITCHER` (flat through 28) and the hitter facet curves the value path uses (established hitters age by the run-weighted blend of `AGING_BAT` / `AGING_DEFENSE` / `AGING_BASERUNNING`). Chain = the established hitters' (≥ 400 PA both seasons) yearly bat-rating change by age through the tool -> wOBA fit and the run spine, cumulated onto the mean base.

**Hitters:**

| age | vMLB R(S) / R(R) / delta | vMLB chain (bat ratings) | PPL R(S) / R(R) / delta | PPL chain | model blend (established hitter) | AGING_BAT | AGING_HITTER | eMLB (ref) R(S) / R(R) / delta |
|---|---|---|---|---|---|---|---|---|
| 24 | 1.16 / 1.16 / 1.20 | 1.11 | 1.07 / 1.07 / 1.09 | 0.95 | 1.00 | 0.95 | 1.00 | 1.11 / 1.11 / 1.16 |
| 26 | 0.92 / 0.92 / 0.91 | 0.94 | 0.97 / 0.97 / 0.96 | 0.99 | 1.00 | 1.02 | 1.00 | 0.95 / 0.95 / 0.95 |
| 27 | 0.82 / 0.73 / 0.78 | 0.81 | 0.90 / 0.62 / 0.93 | 0.90 | 0.97-0.98 | 1.03 | 1.00 | 0.78 / 0.69 / 0.75 |
| 28 | 0.77 / 0.64 / 0.57 | 0.69 | 0.79 / 0.52 / 0.84 | 0.81 | 0.94 | 1.03 | 1.00 | 0.77 / 0.59 / 0.58 |
| 29 | 0.65 / 0.49 / 0.29 | 0.50 | 0.69 / 0.40 / 0.70 | 0.74 | 0.89-0.90 | 1.01 | 0.97 | 0.71 / 0.48 / 0.44 |
| 30 | 0.73 / 0.49 / 0.19 | 0.50 | 0.65 / 0.32 / 0.57 | 0.67 | 0.83-0.84 | 0.96 | 0.92 | 0.61 / 0.35 / 0.19 |
| 31 | 0.57 / 0.37 / -0.11 | 0.22 | 0.63 / 0.26 / 0.44 | 0.46 | 0.76-0.77 | 0.91 | 0.84 | 0.51 / 0.26 / 0.01 |
| 33 | 0.49 / 0.25 / - | 0.22 | 0.49 / 0.16 / - | 0.44 | 0.60-0.62 | 0.78 | 0.68 | 0.47 / 0.17 / - |

Bases: vMLB 604 hitters (mean 2.00 WAR / 600), PPL 336 (3.14). The chain's vMLB inputs past 28 rest on 8-18 hitters a year; eMLB has no clean cycle (no chain).

**Pitchers (SP; RP in `aging.md`, noisier):** vMLB R(S) / R(R) / delta at 28: 0.62 / 0.50 / 0.67, at 30: 0.51 / 0.33 / 0.32; PPL at 28: 0.74 / 0.50 / 0.82, at 30: 0.58 / 0.26 / 0.65; `AGING_PITCHER` 1.00 and 0.93.

**Reading (vMLB and PPL).**
- Realized WAR declines from 26-27 in every estimate, in both leagues, for hitters and pitchers. At 28 the bracket is 0.57-0.77 (vMLB) and 0.52-0.84 (PPL) against the model's 0.94 (blend) to 1.03 (`AGING_BAT`); at 30 it is 0.19-0.73 and 0.32-0.65 against 0.84-0.96.
- The rating decline through the chain (vMLB 0.81 / 0.69 / 0.50 at 27 / 28 / 30; PPL 0.90 / 0.81 / 0.67) lies inside the realized bracket, close to the survivors-only line, in both leagues. The ratings and the realized WAR tell the same story; the model's WAR aging tables do not.
- **The value path should follow the ratings' aging** (the measured decline from 25-26), not the flat-through-28 tables. A rating-based curve can be measured per league from the D3 cycles and needs no survivorship choice.
- The realized curves also peak earlier (R above 1 at 24-25), but that part mixes selection (only good players play at 24) and is not a finding.

**Size if the tables followed the measured curve** (estimated, not built: each established player's stored path re-shaped from its first year by R(a) / R(a0) instead of M(a) / M(a0), at the stored value per WAR; salaries unchanged; before the yearly floor at 0):

| measure | vMLB hitters (n 451; path 2,535 WAR, $27.1B) | vMLB pitchers (n 468; 1,297 WAR, $14.2B) | PPL hitters (n 252; 1,196 WAR) | PPL pitchers (n 195; 635 WAR) | eMLB (ref) hitters / pitchers |
|---|---|---|---|---|---|
| R(S) | -235 WAR (-9%), -$2.3B (-$5.1M each) | -107 WAR (-8%), -$1.1B | -53 WAR (-4%) | -32 WAR (-5%) | -256 / -81 WAR |
| R(R) | -427 WAR (-17%), -$4.2B (-$9.3M each) | -254 WAR (-20%), -$2.5B | -199 WAR (-17%) | -116 WAR (-18%) | -732 / -199 WAR |
| delta | -867 WAR (-34%), -$8.5B | -468 WAR (-36%), -$4.7B | -111 WAR (-9%) | -104 WAR (-16%) | -1,534 / -345 WAR |
| where (R(S), $) | first-path age ≤ 27: -$2.25B of -$2.32B | ≤ 27: -$1.35B; 28+: +$0.29B | ≤ 27 most of it | - | - |

PPL's dollar figures are near 0 because its money scale is small (path value $24M for hitters); the WAR columns carry the size. The change falls almost entirely on established players aged ≤ 27 at the path start (the years 27-30 the tables hold flat); 31+ is nearly unchanged, since the tables already decline there.

### Decisions needed (Thomas)

1. Defense: development is real but small, and the gate failed. Options: (a) hold the prototype and re-measure on a full season of fielding history (the live leagues store it from now on); (b) relax the gate to pooled 17-22 per tool (one cell per tool and league), which needs a new pre-declared rule; (c) drop defensive development (selection explains most of the cross-section).
2. Aging: whether the established value path should follow a ratings-based aging curve (measured per league from the D3 cycles, by facet), replacing the flat-through-28 tables. This is a model change for established players' surplus (vMLB hitters about -9% to -17% of path WAR on the survivor and replacement bounds). If yes, as its own scoped step with the anchor and arbitration checks.
3. Which realized estimate is the reference for that step (S, R, delta, or the ratings chain itself, which needs no survivorship choice).
4. Fielding ratings decline from 25 as well (vMLB -0.8 to -1.4 a year at 25-27): include fielding and baserunning in the ratings aging chain, or bat only.

## 3nn. Aging curves measured from ratings; aging prototype on copies (rule FAILED) (Session 122; scripts `scripts/research/aging_curves.py`, `scripts/research/aging_gate.py` (new); prototype code on `wip/aging-curves` (worktree `statsplusplus-wt-aging`); reports `data/baselines/aging3nn/{aging_curves,gate}.md`, curves `aging3nn/curves{,_loo}/<league>.json`)

### Decisions recorded (Thomas, §3nn)

- **Defensive development: NOT added.** The gate is not loosened after the result. Measured bound (§3mm): development carries about a quarter to a half of the cross-sectional rise, +0.3 to +2 points a year at 17-22 where positive; at most about +1 FV for Griffin. Re-measure on a full season of fielding history (storage is on main). Persistence stays deprioritised.
- **Aging: approved as a scoped model step,** prototype on copies first. Reference curve = the ratings decline per facet (bat, baserunning, fielding; pitcher spine tools), measured within player, pooled vMLB + PPL with the D1 shrink (w = S / (S + 2)) toward the pooled curve, eMLB on the pooled curve; monotone non-increasing from the measured peak age; ages ≤ 24 unchanged unless the measurement says otherwise.
- The row-engine commit and the FV definition stay held; the FV definition comes to Thomas with this result.

### Step 1: aging curves from ratings (`aging_curves.md`)

Population: players established in MLB at the window start (≥ 130 PA / 30 IP in that season or the one before), 24-34. A player with no rating row at the window end counts as stalled (change 0, R-C1); since leaving MLB usually follows decline, this understates it. Windows: hitting, speed and pitching tools over the clean one-year cycles (D3; vMLB 2 cycles in 2033-34, PPL 4 in 1954-55); fielding over the §3mm pair (3-6 months, annualised). eMLB has no clean cycle and no fielding pair. Runs per 600 PA through the chain: bat = tool -> wOBA fit, baserunning = speed curve (steal held), fielding = `fielding_runs` at the stored bucket; pitchers in 20-80 points a year per tool, into WAR through the spine.

**Mean yearly change, pooled vMLB + PPL [90% CI] (per league in the report):**

| age | bat (runs / 600) | baserunning | fielding (3mm pair) | SP / RP tools: stuff / movement / control (points) | eMLB (ref) |
|---|---|---|---|---|---|
| 24 | -0.50 [-1.09, +0.04] (n 206) | +0.05 | +1.31 [+0.50, +2.34] (69) | -0.20 / +0.37 / +0.22 (175) | not measurable |
| 25 | -1.44 [-1.81, -0.99] (282) | +0.02 | +0.08 (93) | -0.16 / +0.11 / -0.54 | - |
| 26 | -2.08 [-2.47, -1.72] (313) | +0.00 | -0.06 (75) | +0.02 / +0.07 / -0.27 | - |
| 27 | -2.21 [-2.53, -1.86] (273) | +0.01 | -0.09 (97) | -0.31 / -0.79 / -0.28 | - |
| 28 | -2.20 [-2.64, -1.72] (168) | +0.00 | -0.14 (70) | -0.36 / -0.47 / -0.65 | - |
| 29 | -3.01 [-3.60, -2.48] (105) | +0.01 | -0.25 (51) | -0.34 / -0.91 / -0.51 | - |
| 30 | -2.75 [-3.65, -1.89] (76) | -0.01 | -0.10 (27) | -0.59 / -0.90 / -0.48 | - |
| 32 | -3.16 [-3.95, -2.46] (63) | -0.03 | n 11 | -0.58 / -0.64 / -1.03 | - |
| 34 | -3.34 [-4.19, -2.53] (49) | -0.09 | n 6 | -0.86 / -1.11 / -0.34 | - |

- vMLB declines faster than PPL at 24-28 (bat: vMLB -1.40 / -2.83 / -4.32 at 24 / 26 / 28, PPL +0.78 / -1.36 / -1.37).
- **Measured peak ages** (D1-blended): bat vMLB 24 / PPL 25; baserunning 27 / 30 (speed ratings barely move before 32); fielding 26 / 27; SP 25 / 25; RP 25 / 25.

**Multipliers (1 = the value at the peak age):**

| age | whole hitter: vMLB / PPL | current facet blend (reference shares) | AGING_HITTER | SP: vMLB / PPL | RP: vMLB / PPL | AGING_PITCHER | eMLB (ref) hitter / SP |
|---|---|---|---|---|---|---|---|
| 26 | 0.89 / 0.96 | 0.97 | 1.00 | 0.99 / 0.96 | 0.98 / 0.92 | 1.00 | 0.93 / 0.99 |
| 28 | 0.69 / 0.83 | 0.93 | 1.00 | 0.94 / 0.89 | 0.86 / 0.76 | 1.00 | 0.76 / 0.93 |
| 30 | 0.40 / 0.67 | 0.83-0.84 | 0.92 | 0.80 / 0.77 | 0.54 / 0.51 | 0.93 | 0.55 / 0.80 |
| 32 | 0.13 / 0.49 | 0.69-0.70 | 0.76 | 0.65 / 0.67 | 0.20 / 0.27 | 0.76 | 0.33 / 0.68 |
| 33 | 0.05 (floor) / 0.39 | 0.61-0.62 | 0.68 | 0.56 / 0.61 | 0.05 / 0.13 | 0.66 | 0.20 / 0.61 |

- Beside them, the §3mm realized-WAR brackets (survivors / drop-outs at replacement / delta): hitters at 28, vMLB 0.57-0.77 and PPL 0.52-0.84; at 30, 0.19-0.73 and 0.32-0.65. The measured whole-hitter curve lies inside them through 30 and below them after (vMLB reaches the 0.05 floor at 33).
- **The per-facet form does not carry the measurement.** The measured change is additive in runs (a rating point costs every player the same runs). A multiplier on a facet's share is exact only at the reference shares (established hitters 26-28, ≥ 400 PA: vMLB bat / baserunning / fielding 0.41 / 0.17 / 0.42 of positive runs, mean peak_war 2.34; PPL 0.42 / 0.13 / 0.46, 3.06), and would age a bat-only hitter about 2.4x too fast (the bat facet alone reaches 0.05 by 29 in vMLB). The prototype therefore applies one whole-hitter curve, 1 + sum of the facets' cumulative run change / (W_ref x runs per win), per league. Pitchers: spine WAR of the reference tools plus the cumulative change, per role.

### Step 2: prototype (`wip/aging-curves`, off `c93d45d`; `gate.md`)

**Code on the wip branch:** `EvaluationContext.aging_curves` (read from `config/aging_curves.json` by `load_evaluation_context`; one source, absent = HEAD); `war.curve_aging_mult` (the whole-hitter curve or the pitcher role curve; for an established player, stat confidence ≥ 0.5, whose path starts at 25 or later, aging from his current age, M(a) / M(a0), because the curve measures change from the current ratings; others read M(a)); `compute_player_value(aging_curves=)`; `evaluation_run._value_pass` passes it. Development, the FV ladder, the anchor and usage are untouched.

**Arms** (golden copies from baseline-s112, real pipeline init_schema -> calibrate -> engine -> fv_calc; as-of copies through `scorecard_build.py`, leave-one-out curves): H = HEAD; C = the current tables applied from the current age (isolates the application); A = the measured curves applied from the current age.

**Consumers of aging and whether they move (A vs H):**

| consumer | reads | moves? |
|---|---|---|
| value path (`compute_player_value`), stored path WAR / war_rate | the multiplier per path year | yes (wired) |
| surplus (MLB and prospects) | the path | yes: vMLB MLB -$2,766M (-11%), prospects -$3,790M (-14%); PPL +$0.0M / -$3.3M; eMLB (ref) -$1,350M / -$823M |
| FV / fv_continuous | outcome distribution, FV ladder | no: 0 of 14,099 (vMLB), 8,379 (PPL), 11,051 (eMLB) changed |
| arbitration fit and awards | `peak_war x u` (no aging) | no in vMLB / eMLB (0 of 11,293 / 8,734 pre-arb and arb paths differ); PPL is perpetual-arbitration, its salaries follow the yearly WAR, 1,305 of 6,752 paths differ (thousandths of $M) |
| depth chart | stored `war_rate` | yes (reads the path) |
| trade calculator / trade tab | stored surplus | yes |
| team projection, spring builder | `peak_war x service.aging_multiplier`, `slot_facets.facet_aging_mult` | not wired in the prototype (would move with the same curve) |
| FA recommended contract | `finance_settings.recommended_contract` (`aging_mult` via weights) | not wired (would move) |

**Pre-declared rule: FAIL** (a fail, b fail, c fail, d pass).

Held-out next-season WAR (as-of copies; vMLB scores path year 1, PPL year 0, because PPL's scored season is the as-of season; §3a caveat: the as-of copies carry the later fielding and positions). R² / bias (actual - projected), H -> C -> A:

| league, role | 24-26 | 27-29 | 30-32 | 33+ | all |
|---|---|---|---|---|---|
| vMLB H | .404 / .393 / .416; -0.55 / -0.59 / -0.54 (n 58) | -.613 / -.686 / -.402; -1.11 / -1.26 / -1.02 (28) | .651 / .495 / .638; -0.26 / -0.72 / -0.25 (9) | **-.350 / -2.761 / -5.035**; -0.51 / -1.31 / -1.62 (15) | .354 / .269 / .259; -0.45 / -0.60 / -0.54 (152) |
| vMLB SP | .330 / .330 / .264; +0.54 / +0.54 / +0.72 (19) | .221 / .225 / .242; -0.22 / -0.26 / -0.13 (18) | n 6 | -.002 / -.886 / -.969; -0.18 / -1.14 / -1.18 (11) | .455 / .392 / .376; +0.02 / -0.17 / -0.09 (69) |
| vMLB RP | .061 / .061 / .054 (34) | .091 / .093 / .114; -0.14 / -0.15 / +0.01 (22) | .352 / .396 / .146; +0.10 / +0.04 / +0.29 (15) | n 7 | .135 / .131 / .086 (90) |
| PPL H | .348 / .355 / .355; +0.04 / -0.01 / +0.00 (75) | .503 / .519 / .519; +0.26 / +0.07 / +0.07 (40) | .418 / .468 / .468; **+0.26 / -0.57 / -0.57** (13) | n 5 | .418 / .436 / .437 (139) |
| PPL SP | .437 (all arms; 32) | .593 / .602 / .604; **-0.53 / -0.58 / -0.58** (12) | n 6 | n 1 | .471 / .492 / .493 (56) |
| PPL RP | -.175 (22) | -.066 / -.066 / -.054 (12) | n 4 | n 1 | .101 / .097 / .103 (42) |
| eMLB (ref) H | .249 / .239 / .259 | .664 / .661 / .645 | .312 / .205 / .281 | .207 / -.363 / -.692 | .494 / .456 / .454 |

- (a) |bias| shrinks for vMLB H 27-29 (1.11 -> 1.02), H 30-32 (0.26 -> 0.25), SP 27-29 (0.22 -> 0.13), PPL H 27-29 (0.26 -> 0.07); it does not for PPL H 30-32 (0.26 -> 0.57) or PPL SP 27-29 (0.53 -> 0.58); SP 30-32 has under 8 players in both leagues.
- (b) R² worse by more than .02: vMLB H 33+ (-.350 -> -5.035) and all (.354 -> .259), SP 24-26, 33+ and all (.455 -> .376), RP 30-32 and all.
- (c) crossing zero beyond its magnitude: PPL H 30-32 (+0.26 -> -0.57), vMLB SP all (+0.02 -> -0.09).
- (d) FV unchanged: 0 changes in every league.

**Why it fails (diagnosis, not a fix):**
1. **Applying aging from the current age is the larger part, and it hurts.** Arm C (current tables, applied from the current age) already moves the old bands the wrong way: vMLB H 33+ bias -0.51 -> -1.31, SP 33+ -0.18 -> -1.14, PPL H 30-32 +0.26 -> -0.57. HEAD multiplies a player's current-tool WAR by the absolute M(current age), which counts past decline a second time; that double count offsets an overprojection of old players' current tool WAR. Removing it exposes the overprojection.
2. **The measured hitter curve floors in vMLB.** It reaches 0.05 at 33, so the ratio M(a + 1) / M(a) is 1 from 33 on and the 33+ hitters get no decline at all (the R² collapse). This is an artifact of a multiplier carrying an additive decline: 2-3 runs a year against a 22-run reference player.
3. **PPL cannot see the curve.** Its scored season is path year 0, where both relative arms give M(a0) / M(a0) = 1. C and A are identical in PPL; every PPL difference is the application.
4. Where the curve itself acts (vMLB year 1, A against C), it helps the 24-32 bands (H 27-29 bias -1.26 -> -1.02, R² -.686 -> -.402; H 30-32 -0.72 -> -0.25; SP 27-29 -0.26 -> -0.13).

**Effects (A vs H):**
- Surplus: see the consumer table. The 20 largest MLB moves are young established hitters (vMLB Eric Elwood SS 25: $276M -> $146M, Josh See COF 25: $112M -> $17M, Kris Williamson 3B 27: $132M -> $61M); prospects lose their late control years (vMLB Yutaro Nakamura 3B 30: $83M -> $2M, Brad Hilliard SS 26: $83M -> $31M).
- Mean team WAR (first projected season, MLB-level players): vMLB 36.9 -> 39.6 (C 39.7), PPL 47.7 -> 52.2 (C 52.3), eMLB (ref) 36.2 -> 40.1: the application raises year-1 WAR for players past 27.
- Named list (vMLB; fv_continuous and peak_war unchanged): surplus Chad Nance $93.4M -> $92.1M, Joe Read $116.4M -> $108.8M, Noel Rosner $124.7M -> $113.6M, Rusty Davis $128.6M -> $95.6M, Kevin Mead $65.8M -> $43.0M, Victor Vallejos $64.1M -> $63.3M, Jim Musser $10.6M -> $6.7M; eMLB (ref) Konnor Griffin $51.8M -> $49.6M.
- Arbitration awards: unchanged (above).

**Commits:** none proposed (the rule failed). The prototype code is committed on `wip/aging-curves` only.

### Decisions needed (Thomas)

1. **Form of the aging change.** (a) An additive form: the year's WAR = the current WAR plus the facets' cumulative measured run change from the current age / runs per win (no floor, no reference player, the same runs for every player, the way a rating decline works); prototype it next. (b) Keep HEAD's absolute application and only swap the table values (the measured curve then also counts past decline twice). (c) Hold aging.
2. **The current-age application.** Arm C shows HEAD's double count is offsetting an overprojection of old players' current tool WAR (vMLB H 33+, SP 33+, PPL H 30-32). Whether to look at that overprojection directly (tool WAR against next-season WAR by age, a separate item) before choosing 1.
3. **Prospects' late control years.** They read the absolute curve (development path first, then aging); the measured curve cuts vMLB prospect surplus by 14%. Keep that, or age prospects from their arrival only.
4. The row-engine commit and the FV definition stay held; the FV definition is unaffected by aging (0 FV changes).

## 3oo. Established-player over-projection diagnosed; additive aging prototype (rule FAILED) (Session 122; scripts `scripts/research/overprojection.py` (new), `aging_gate.py` (n < 15 cells not read; arbitration over every controlled path); prototype on `wip/aging-curves` (additive arm, `"mode": "additive"`); reports `data/baselines/aging3nn/{overprojection,gate_additive}.md`; copies `golden-agD`, `scorecard/agD`)

### Decisions recorded (Thomas, §3oo)

- **HEAD bug confirmed:** the value path multiplies current tool WAR by the full aging multiplier for the current age, counting past decline twice. It is NOT fixed alone: removing it (arm C) worsens the older bands, so tool WAR itself over-projects established players (vMLB hitters 27-29 bias -1.11, R² -.61 at HEAD) and the double count partly hid it. The fix and the cause ship together, gated.
- **Aging form: ADDITIVE** (each facet's measured run change since the current age added to the current run total; no multiplier, no floor, no reference player). The 0.05-floor artifact goes with it.
- **Prospects' late control years read the measured curve** (a rating means the same at any level).
- The FV definition goes to Thomas separately (aging does not touch FV).

### Step 1: established-player over-projection (`overprojection.md`)

As-of copies (§3a caveat: later fielding and listed positions carried in; fielding is held at that value in every ratings line). Scored season = vMLB path year 1 (2034), PPL path year 0 (1953), eMLB year 1 (2034, partial, rescaled). Bias = actual - projected; cells with n < 15 are reported, not read.

**Next-season bias / R² by projection (hitters and SP):**

| league, role, band (n) | (i) HEAD path WAR | (ii) tool_war | (iii) stat_war | (iv) blend (peak_war) | (v) arm C |
|---|---|---|---|---|---|
| vMLB H 24-26 (58) | -0.55 / .40 | -0.69 / .27 | -0.15 / .50 | -0.56 / .39 | -0.59 / .39 |
| vMLB H 27-29 (28) | -1.11 / -.61 | -1.25 / -.97 | -0.76 / .02 | -1.11 / -.61 | -1.26 / -.69 |
| vMLB H 33+ (15) | -0.51 / -.35 | -0.60 / -.43 | -0.46 / -.23 | -0.56 / -.35 | -1.31 / -2.76 |
| vMLB H all (152) | -0.45 / .35 | -0.59 / .26 | +0.04 / .32 | -0.46 / .35 | -0.60 / .27 |
| vMLB SP 24-26 (19) | +0.54 / .33 | +0.61 / .37 | +0.50 / -.29 | +0.54 / .33 | +0.54 / .33 |
| vMLB SP 27-29 (18) | -0.22 / .22 | -0.10 / .28 | -0.48 / -.16 | -0.22 / .22 | -0.26 / .22 |
| vMLB SP all (69) | +0.02 / .46 | +0.11 / .45 | -0.07 / .21 | +0.02 / .46 | -0.17 / .39 |
| PPL H 24-26 (75) | +0.04 / .35 | -0.17 / .32 | +0.96 / .20 | +0.04 / .35 | -0.01 / .35 |
| PPL H 27-29 (40) | +0.26 / .50 | -0.01 / .46 | +0.99 / .36 | +0.26 / .50 | +0.07 / .52 |
| PPL H all (139) | +0.14 / .42 | -0.08 / .37 | +0.92 / .32 | +0.14 / .42 | -0.07 / .44 |
| PPL SP 24-26 (32) | +0.17 / .44 | +0.22 / .36 | +0.02 / .42 | +0.17 / .44 | +0.17 / .44 |
| PPL SP all (56) | -0.02 / .47 | +0.02 / .39 | -0.07 / .52 | -0.02 / .47 | -0.16 / .49 |
| not read (n < 15) | vMLB H 30-32 (9) -0.26, SP 30-32 (6) -0.29, SP 33+ (11) -0.18; PPL H 30-32 (13) +0.26, H 33+ (5) +0.91, SP 27-29 (12) -0.53 | | | | |
| eMLB (ref) H 27-29 / 30-32 / 33+ | -0.16 / -0.70 / -0.58 | -0.30 / -0.91 / -0.69 | +0.16 / -0.43 / -0.32 | -0.17 / -0.76 / -0.58 | -0.33 / -1.13 / -1.65 |

- **The over-projection is a vMLB hitter finding, not a general one.** PPL hitters are under-projected (+0.14 overall, +0.26 at 27-29). Pitchers are near 0 in both leagues.
- In vMLB it is not specific to age: hitters 24-26 are over-projected about as much (-0.55) as the league (-0.45), and tool_war over-projects more than stat_war at every age.

**Decomposition of HEAD's mean miss** (bias = usage + rate; within rate, the realized ratings change from the as-of date to the midseason snapshot and HEAD's built-in aging change, both x the realized share):

| league, role, band (n) | bias | usage | rate | share / u | realized ratings change | HEAD built-in | other league's expected change | rate left after the ratings change |
|---|---|---|---|---|---|---|---|---|
| vMLB H 24-26 (58) | -0.55 | +0.04 | -0.59 | 0.85 / 0.90 | -0.08 | -0.07 | -0.05 | -0.51 |
| vMLB H 27-29 (28) | -1.11 | **-0.54** | -0.57 | 0.67 / 0.91 | -0.17 | -0.18 | -0.14 | -0.39 |
| vMLB H 30-32 (9, not read) | -0.26 | -0.01 | -0.25 | 0.77 / 0.91 | -0.38 | -0.64 | -0.21 | +0.13 |
| vMLB H 33+ (15) | -0.51 | -0.11 | -0.39 | 0.70 / 0.92 | -0.35 | **-1.05** | -0.38 | -0.05 |
| vMLB H all (152) | -0.45 | -0.03 | -0.42 | 0.82 / 0.90 | -0.12 | -0.23 | -0.10 | -0.30 |
| vMLB SP 24-26 (19) | +0.54 | +0.39 | +0.15 | 1.12 / 1.00 | +0.21 | -0.02 | -0.09 | -0.06 |
| vMLB SP 27-29 (18) | -0.22 | +0.12 | -0.34 | 1.04 / 1.00 | -0.30 | -0.14 | -0.12 | -0.04 |
| PPL H 27-29 (40) | +0.26 | +0.09 | +0.17 | 0.85 / 0.88 | not measurable | -0.19 | - | - |
| PPL H all (139) | +0.14 | -0.01 | +0.16 | 0.78 / 0.83 | not measurable | -0.21 | - | - |
| eMLB (ref) H all (222) | -0.43 | +0.14 | -0.58 | 1.00 / 0.94 | -0.09 | -0.39 | -0.17 | -0.49 |

PPL's scored season (1953) has no midseason ratings snapshot (1953-04-10 and 05-04, then the excluded gap to 1954-02-08), so its ratings change is not measurable.

**Causes, each measured and held out vMLB <-> PPL:**

| cause | measured | held out | verdict |
|---|---|---|---|
| (a) ratings lag | vMLB: the realized midseason ratings decline explains the 30+ rate miss (30-32: -0.38 of -0.25; 33+: -0.35 of -0.39) and about 30% at 27-29 (-0.17 of -0.57); almost none at 24-26 (-0.08 of -0.59). HEAD's built-in change at 30+ is 2-3x the realized decline (-0.64 / -1.05 against -0.38 / -0.35): the double count | the PPL-measured decline against vMLB's realized decline: 24-26 -0.05 / -0.08, 27-29 -0.14 / -0.17, 30-32 -0.21 / -0.38, 33+ -0.38 / -0.35, all -0.10 / -0.12. One direction only: PPL has no midseason snapshot | **measured in vMLB, held out in one direction.** It is the additive arm itself (Step 2), not a separate switch |
| (b) stat weight for 27+ | best w per band: vMLB hitters 0.9 (24-26), 1.0 (27-29); PPL 0.35 / 0.35. SP: vMLB 0.0, PPL 0.55 | PPL with vMLB's w: loss 2.32 -> 2.97 (27-29), bias +0.27 -> +0.99; vMLB with PPL's w: 3.86 -> 3.68, bias -1.11 -> -1.08 | **fails** (the leagues want opposite weights) |
| (c) usage by age | mean share / u: vMLB hitters 27-29 0.73, PPL 0.96; SP vMLB 1.04-1.12, PPL 0.93 | PPL with vMLB's factor: 27-29 bias +0.26 -> +0.97, R² .50 -> .23; vMLB with PPL's factor: -1.11 -> -1.03 | **fails** (the vMLB 27-29 playing-time shortfall does not hold in PPL) |

**Unexplained remainder (vMLB hitters):** a rate over-projection of about -0.3 to -0.5 WAR at every age (24-26 -0.51, 27-29 -0.39, all -0.30 after the ratings change), larger for tool_war than stat_war, and present in eMLB (ref, -0.49). It is a level miss of the vMLB hitters' tool -> WAR mapping, not aging. The vMLB 27-29 cell also carries a -0.54 usage shortfall (n 28) that PPL does not show. No A+X arm: no cause other than (a) passes its hold-out, and (a) is the additive arm.

### Step 2: additive aging prototype (`wip/aging-curves`; `gate_additive.md`)

**Code (wip only):** `war.additive_aging(curves, anchor, bucket=, pitcher=)` returns f(start age, age, WAR). Hitters: the facets' measured run change from the start age (bat, baserunning, fielding; runs per 600 PA, the same for every player; 0 before each facet's peak age, the measured change floored at 0 after it, ages past 34 repeat 34) is added to the run total behind the WAR through the anchor; the change is taken through the saturation at the player's point (a stat-blended WAR above the cap is read at the nearest point inside, so year 0 is never re-saturated). Pitchers: the tools' measured change on the spine, the WAR difference added. `compute_player_value(aging_fn=)` replaces the multiplicative `AGING_*` application when given (so the double count goes); established players (stat confidence ≥ 0.5) age from their current age, prospects from the end of development (max(arrival age, the development end age); the path holds their change before it). `evaluation_run` builds it per player when `aging_curves.json` has `"mode": "additive"`. Arms: H = HEAD (`golden-agH`, `agH`), C = current tables from the current age (§3nn), A = additive (`golden-agD`, `agD`; as-of copies on the leave-one-out curves).

**Held-out next-season WAR, bias (R²), H -> C -> A:**

| league, role | < 24 | 24-26 | 27-29 | 30-32 | 33+ | all |
|---|---|---|---|---|---|---|
| vMLB H | +0.12 / +0.12 / +0.02 (42) | -0.55 / -0.59 / -0.56 (.404 / .393 / .411; 58) | -1.11 / -1.26 / -1.11 (-.613 / -.686 / -.502; 28) | -0.26 / -0.72 / -0.63 (9, not read) | -0.51 / -1.31 / -1.26 (**-.350 / -2.761 / -2.768**; 15) | -0.45 / -0.60 / -0.58 (**.354 / .269 / .304**; 152) |
| vMLB SP | -0.08 (15) | +0.54 / +0.54 / +0.65 (**.330 / .330 / .291**; 19) | -0.22 / -0.26 / -0.20 (.221 / .225 / .256; 18) | 6, not read | -0.18 / -1.14 / -1.51 (11, not read) | **+0.02 / -0.17 / -0.19** (**.455 / .392 / .338**; 69) |
| vMLB RP | +0.77 (12) | +0.39 / +0.39 / +0.41 (34) | -0.14 / -0.15 / -0.11 (22) | +0.10 / +0.04 / +0.04 (.352 / .396 / .427; 15) | 7 | +0.20 / +0.17 / +0.19 (.135 / .131 / .134; 90) |
| PPL H | 6 | +0.04 / -0.01 / -0.03 (75) | +0.26 / +0.07 / +0.07 (.503 / .519 / .519; 40) | +0.26 / -0.57 / -0.57 (13, not read) | 5 | +0.14 / -0.07 / -0.08 (.418 / .436 / .436; 139) |
| PPL SP | 5 | +0.17 (all arms; 32) | -0.53 / -0.58 / -0.58 (12, not read) | 6 | 1 | -0.02 / -0.16 / -0.16 (.471 / .492 / .492; 56) |
| eMLB (ref) H | -0.26 / -0.26 / -0.33 | -0.53 / -0.57 / -0.46 | -0.16 / -0.33 / -0.23 | -0.70 / -1.13 / -1.06 | -0.58 / -1.65 / -1.54 | -0.43 / -0.68 / -0.59 (.494 / .456 / .475) |

**Rule: FAIL.**
- (a) passes on the readable cells, barely: vMLB H 27-29 1.11 -> 1.11 (unchanged to two decimals), vMLB SP 27-29 0.22 -> 0.20, PPL H 27-29 0.26 -> 0.07. Every 30-32 cell and PPL SP 27-29 have n < 15 (not read).
- (b) fails: vMLB H 33+ R² -.350 -> -2.768 and all .354 -> .304; SP 24-26 .330 -> .291 and all .455 -> .338.
- (c) fails: vMLB SP all +0.02 -> -0.19.
- (d) passes: 0 FV / fv_continuous changes in every league.

**Reading.**
- Removing the double count is what moves the older cells: vMLB hitters 33+ go -0.51 -> -1.31 under C and -1.26 under A; SP overall +0.02 -> -0.17 under C. The additive decline itself is small over one season (vMLB hitters about -0.2 WAR a year at 27-29, -0.3 to -0.4 at 33+) and cannot offset the level over-projection that the double count was hiding (33+ hitters: rate miss -1.0 WAR once the built-in -1.05 is gone, against a realized ratings decline of -0.35).
- PPL cannot see the aging at all in the held-out check: its scored season is path year 0, where any aging from the current age is 0. C and A are identical there; every PPL change is the double-count removal.
- So the over-projection the fix exposes is a level miss of established hitters' current tool WAR in vMLB (and eMLB, ref), largest at 33+. It is not aging, and Step 1 found no measured cause for it that holds out.

**Effects (A vs H, golden copies):**
- FV: unchanged (0 of 14,099 vMLB, 8,379 PPL, 11,051 eMLB).
- Surplus: vMLB MLB -$1,013M (-4%; C was +$902M), prospects -$4,303M (-16%); PPL MLB +$0.8M, prospects -$4.0M; eMLB (ref) in the report.
- Largest MLB moves (vMLB): young established hitters lose their late years (Danny Stanley 2B 25 $120M -> $77M, Josh See COF 25 $112M -> $77M, Sean Reynolds 2B 24 $96M -> $63M); older players gain from the double-count removal (Kiyoshi Hino SP 30 $43M -> $87M, Luke Leto SS 32 $19M -> $62M, Aeverson Arteaga 2B 32 $17M -> $48M, Manny Veras SP 27 $158M -> $184M).
- Largest prospect moves (vMLB): 25-26-year-old prospects lose their control years past 27 (Jeff Smith COF 26 $56M -> $28M, Joe Turner 2B 25 $97M -> $71M, Kevin Mead SS 25 $66M -> $45M).
- Named list (vMLB, surplus; FV and peak_war unchanged): Chad Nance $93.4M -> $96.6M, Joe Read $116.4M -> $114.4M, Noel Rosner $124.7M -> $121.2M, Rusty Davis $128.6M -> $110.0M, Kevin Mead $65.8M -> $44.9M, Victor Vallejos $64.1M -> $65.8M, Jim Musser $10.6M -> $2.4M.
- Arbitration: 0 of 11,293 vMLB controlled paths change a projected salary (awards price off peak_war x u); PPL (perpetual arbitration) 1,119 of 6,752 change, by thousandths of $M.
- Team projection (mean first-season team WAR, MLB-level players): vMLB 36.9 -> 40.0, PPL 47.7 -> 52.7 (year-1 effect of the double-count removal; C alone gives 39.7 / 52.3).

**Commits:** none proposed (the rule failed). The additive arm is committed on `wip/aging-curves` only.

### Decisions needed (Thomas)

1. **The level over-projection of established hitters' current tool WAR (vMLB, eMLB ref; not PPL).** It is what the double count hid and what makes both fixes fail. A scoped diagnosis next: tool WAR against next-season WAR by tool profile, position and composite (the mapping, not aging), held out vMLB <-> PPL. Or accept it as a league difference.
2. **Whether the double-count removal and additive aging wait for 1**, or ship with an explicit re-baseline of the vMLB hitter level (that is a calibration change of its own).
3. **A second held-out test for aging:** PPL's held-out season is path year 0 and cannot see aging. Score path year 1 for PPL (its 1954 season against the 1953-04-10 as-of copy), or a two-year horizon in vMLB.
4. **Prospects' late control years:** with the additive curve, 25-26-year-old prospects lose 16% of vMLB prospect surplus from the years past 27. Keep (as decided), or revisit once 1 is settled.

## 3pp. Item 1 (established hitters' tool WAR on the anchor chain) with additive aging; held out over PPL years 0-2 (rule FAILED for R and RA) (Session 122; scripts `scripts/research/aging_gate2.py` (new), `overprojection.py` (`--ppl-year`); prototype on `wip/aging-curves` (`"tool_chain"` switch, arms R / RA); reports `data/baselines/aging3nn/{gate_pp,overproj_H_<y>,overproj_RA_<y>}.md`; copies `golden-agR`, `golden-agRA`, `scorecard/agR`, `scorecard/agRA`)

### Decisions recorded (Thomas, §3pp)

- The vMLB hitter level miss (-0.3 to -0.5 WAR at every age) is held item 1: established hitters' tool_war still reads `peak_war_from_score(composite)` -> the survivor-fitted `COMPOSITE_TO_WAR` table (§3o traced +0.44-0.94 WAR to it). Consistent signs: tool WAR over-projects more than stat WAR; vMLB wanted stat weight 0.9-1.0 against PPL's 0.35; PPL under-projected; eMLB -0.49. Item 1 is re-tested on the current build.
- The double-count fix and additive aging ship ONLY together with item 1 (gated as one unit, committed in separate steps).
- Aging becomes visible on PPL path years 1-2: PPL scored 1953 / 1954 / 1955 from the 1953-04 as-of copy. vMLB stays at its first scored season (2034) until a second full season exists.
- Prospects' late control years keep the measured curve.

### Step 1: arms (`wip/aging-curves`)

- **H** = HEAD. **R** = item 1: an established hitter's tool WAR = `outcome_dist.score_to_war(tool_only)` (composite_to_runs -> runs_to_war -> saturate_war, the mapping FV and the outcome points use), then the existing stat blend (`stat_war_weight`, cap 0.30); the year path's development projection reads the same chain. HEAD aging kept. Switch: `aging_curves.json` `{"tool_chain": true, "aging": "none"}`. **RA** = R + the §3oo additive aging (double count removed). **RA+**: not built (the stat-weight test below does not pass its adoption condition), so RA+ = RA.
- **Readers of `COMPOSITE_TO_WAR` / `peak_war_from_score` after R:** `calibrate.py` still fits and writes `COMPOSITE_TO_WAR` to `model_weights.json` (report output; for one release if R ships); `ModelWeights.composite_to_war` reads it; `war.peak_war_from_score` reads it, and `compute_player_value` still calls it for (i) a league without the run-space calibration (fallback), (ii) pitchers without a calibrated spine (no SP / RP tables exist since step 8, so this is the OVR fallback), (iii) callers that do not pass the switch. `surplus.py` re-exports the name. No web or CLI reader. Research scripts (7) and tests (`test_evaluation`, `test_outcome_point_war`, `test_player_value`, `test_evaluation_pipeline`, `test_player_utils`) read it.
- The chain is below the table at every composite in both leagues (SS at 55: vMLB 2.63 against 3.05, PPL 3.08 against 3.67; COF at 50: vMLB 1.40 against 2.19, PPL 1.84 against 3.20).

### Step 2: report

**Held out** (as-of engine runs scored on the following seasons; projection = the captured per-year WAR, the control period extended to three years so short contracts do not drop players; population = MLB-level at the as-of date in every arm, a qualifying line in the scored season, so later horizons hold survivors; §3a caveat: the as-of copies carry the later fielding and listed positions). Bias (actual - projected) H / R / RA; R² H / R / RA; cells with n < 15 reported, not read.

| horizon, role, band (n) | bias H / R / RA | R² H / R / RA |
|---|---|---|
| vMLB 2034 H 24-26 (120) | -0.57 / -0.02 / -0.00 | .257 / .423 / .423 |
| vMLB 2034 H 27-29 (43) | -0.89 / -0.16 / -0.09 | -.525 / .161 / .220 |
| vMLB 2034 H 30-32 (17) | -0.39 / +0.00 / -0.13 | .316 / .621 / .689 |
| vMLB 2034 H 33+ (21) | -0.38 / +0.00 / -0.22 | .280 / .326 / .381 |
| vMLB 2034 H all (267) | **-0.49 / +0.03 / +0.00** | **.277 / .474 / .492** |
| vMLB 2034 SP 24-26 (33) | +0.61 / +0.61 / +0.70 | .186 / .186 / **.126** |
| vMLB 2034 SP 27-29 (31) | -0.55 / -0.55 / -0.52 | .227 / .227 / .257 |
| vMLB 2034 SP 33+ (19) | +0.25 / +0.25 / **-1.01** | -.039 / -.039 / **-.618** |
| vMLB 2034 SP all (114) | +0.00 / +0.00 / -0.20 | .374 / .374 / **.312** |
| vMLB 2034 RP 33+ (17) / all (150) | +0.12 / +0.12 / -0.07; +0.25 / +0.25 / +0.24 | .005 / .005 / **-.334**; .120 / .120 / .100 |
| PPL 1953 (year 0) H 24-26 (64) | +0.03 / +0.45 / +0.39 | .361 / .336 / .356 |
| PPL 1953 H 27-29 (40) | +0.26 / +0.62 / +0.46 | .503 / .444 / .478 |
| PPL 1953 H all (125) | **+0.13 / +0.54 / +0.35** | **.427 / .305 / .358** |
| PPL 1953 SP all (52) | -0.00 / -0.00 / -0.15 | .467 / .467 / .489 |
| PPL 1954 (year 1) H 24-26 (59) | -0.33 / +0.08 / +0.18 | .370 / .532 / .530 |
| PPL 1954 H 27-29 (35) | -0.16 / +0.13 / +0.13 | .523 / .494 / .485 |
| PPL 1954 H all (117) | **-0.21 / +0.18 / +0.14** | .389 / .439 / .452 |
| PPL 1954 SP 24-26 (27) / all (45) | -0.12 / -0.12 / -0.09; -0.35 / -0.35 / -0.50 | .657 (all arms); .570 / .570 / .533 |
| PPL 1955 (year 2) H 24-26 (56) | -0.28 / +0.01 / +0.28 | .139 / .340 / .325 |
| PPL 1955 H 27-29 (34) | -0.28 / -0.02 / +0.18 | .506 / .495 / .475 |
| PPL 1955 H all (110) | **-0.23 / +0.05 / +0.17** | .290 / .352 / .329 |
| PPL 1955 SP 24-26 (29) / all (48) | -0.04 / -0.04 / +0.06; -0.15 / -0.15 / -0.28 | .485 / .485 / .487; .428 / .428 / .453 |
| not read (n < 15): PPL H 30-32 (11-14), H 33+ (5-6), SP 27-29 (10-12), SP 30-32 (5-6); vMLB SP 30-32 (10) | PPL H 30-32 1954: -0.07 / +0.52 / +0.04 | |
| eMLB (ref) 2034 H 24-26 / 27-29 / 30-32 / 33+ | -0.61 / -0.03 / +0.06; -0.16 / +0.39 / +0.43; -0.64 / -0.18 / -0.30; -0.64 / -0.22 / -0.51 | .211 / .391 / .390; .573 / .594 / .606; .245 / .331 / .358; .135 / .138 / .131 |

**Reading.**
- **Item 1 removes the vMLB hitter level miss:** all-ages bias -0.49 -> +0.03 and R² .277 -> .474, every age band near 0. In PPL it also fixes years 1 and 2 (bias -0.21 -> +0.18, -0.23 -> +0.05; R² up), but moves year 0 the wrong way (+0.13 -> +0.54, R² .427 -> .305). PPL's year 0 is the season that starts at the as-of date (1953-04-10), so its realized WAR is closer to the stat-blended composite than to the tools.
- **Additive aging on top (RA) helps the hitters further where aging is visible:** vMLB 27-29 R² .161 -> .220, 30-32 .621 -> .689, 33+ .326 -> .381, all .474 -> .492; PPL year 0 all-ages bias +0.54 -> +0.35. In PPL years 1-2 the 24-29 hitters move from slightly under to slightly over (1955 24-26 +0.01 -> +0.28).
- **The pitcher aging hurts:** vMLB SP 33+ bias +0.25 -> -1.01 and R² -.039 -> -.618, SP all .374 -> .312, RP 33+ .005 -> -.334. R leaves pitchers unchanged by construction.

**Decomposition (§3oo table; scored seasons with a stored path year, so PPL 1954 / 1955 hold contract survivors only):**

| cell (n) | arm | bias | usage | rate | realized ratings change | built-in | rate left |
|---|---|---|---|---|---|---|---|
| vMLB H 24-26 (58) | H / RA | -0.55 / -0.01 | +0.04 / +0.04 | -0.59 / -0.05 | -0.08 | -0.07 / -0.06 | -0.51 / +0.03 |
| vMLB H 27-29 (28) | H / RA | -1.11 / -0.23 | -0.54 / -0.24 | -0.57 / +0.01 | -0.17 | -0.18 / -0.18 | -0.39 / +0.18 |
| vMLB H 33+ (15) | H / RA | -0.51 / -0.28 | -0.11 / -0.01 | -0.39 / -0.27 | -0.35 | -1.05 / -0.40 | -0.05 / +0.08 |
| vMLB H all (152) | H / RA | -0.45 / +0.03 | -0.03 / +0.04 | -0.42 / -0.01 | -0.12 | -0.23 / -0.11 | -0.30 / +0.10 |
| vMLB SP 33+ (11) | H / RA | -0.18 / -1.51 | -0.19 / -0.46 | +0.01 / -1.06 | -0.18 | -1.23 / -0.16 | +0.18 / -0.88 |
| vMLB SP all (69) | H / RA | +0.02 / -0.19 | +0.12 / +0.07 | -0.10 / -0.26 | -0.01 | -0.30 / -0.14 | -0.09 / -0.25 |
| PPL 1953 H all (139) | H / RA | +0.14 / +0.33 | -0.01 / -0.01 | +0.16 / +0.34 | not measurable | -0.21 / -0.00 | - |
| PPL 1954 H all (69) | H / RA | -0.41 / -0.13 | -0.07 / -0.03 | -0.34 / -0.11 | -0.02 | -0.18 / -0.17 | -0.32 / -0.09 |
| PPL 1955 H all (49) | H / RA | -0.44 / -0.16 | -0.28 / -0.22 | -0.16 / +0.07 | -0.03 | -0.16 / -0.31 | -0.13 / +0.10 |
| PPL 1954 SP all (26) | H / RA | -0.38 / -0.39 | -0.28 / -0.30 | -0.10 / -0.09 | +0.24 | -0.13 / -0.14 | -0.34 / -0.33 |

- After RA the vMLB hitter rate miss is gone at every age (rate left -0.30 -> +0.10 overall; the 27-29 usage shortfall halves to -0.24). The remaining vMLB SP 33+ miss under RA is the aging: rate -1.06 with a realized ratings decline of -0.18 (n 11; the pitcher curve over-ages the oldest starters on the spine).

**RA+ (stat weight re-tested under RA, held out both ways):**

| role, band | best w: vMLB | best w: PPL 1953 / 1954 / 1955 | vMLB loss: RA -> PPL's w (1954) | PPL 1954 loss: RA -> vMLB's w |
|---|---|---|---|---|
| H 24-26 | 0.55 | 0.40 / 0.20 / 0.05 | 1.25 -> 1.31 | 1.66 -> 1.86 |
| H 27-29 | 0.40 | 0.50 / n < 15 / n < 15 | - | 1.94 -> 1.77 (n 14) |
| H all | 0.20 | 0.65 / 0.30 / 0.20 | 1.41 -> 1.44 | 1.87 -> 1.84 |
| SP all | 0.00 | 0.65 / 0.50 / 0.90 | 2.32 -> 2.53 | 4.18 -> 4.68 |

- Under RA the hitter weights now agree: all-ages vMLB 0.20, PPL 0.20-0.30 in years 1-2, both at or just under the current cap of 0.30 (§3oo: vMLB 0.6-1.0 against PPL 0.35 at HEAD). The bias that pushed vMLB toward its stat line is gone with item 1. Cross-applied, no band improves held-out loss both ways. **Not adopted; RA+ = RA, and the stat weight stays.**

**Golden effects (H / R / RA; `gate_pp.md`):**
- FV / fv_continuous: 0 changes in every league (14,099 vMLB, 8,379 PPL, 11,051 eMLB) for RA; R does not read FV either.
- Surplus totals: vMLB MLB $24,922M / $23,110M / $21,847M (RA -12%), prospects $26,450M / $26,450M / $22,146M (RA -16%; R leaves prospects unchanged since they price on the distribution); PPL MLB $20.3M / $18.1M / $18.7M, prospects $91.0M / $91.0M / $87.0M.
- Largest MLB moves (vMLB, R then RA): bat-first young corner hitters fall, mostly at R (Josh See COF 25 $112M -> $50M -> $4M, Tim Hutto COF 25 $125M -> $41M -> $26M, Chris Christensen COF 24 $142M -> $63M -> $46M, Kris Williamson 3B 27 $132M -> $69M -> $47M, Xavier Belmontes COF 28 $70M -> $0); a few rise (Tim Moore C 28 $42M -> $74M -> $92M, Chris Bischoff CF 20 $92M -> $137M -> $141M). The pattern: the table credited bat-first corner composites more than the chain does, glove-and-position profiles less.
- Largest prospect moves: RA only (aging of control years past 27), as §3oo (Jeff Smith COF 26 $56M -> $28M, Joe Turner 2B 25 $97M -> $71M).
- Named list (vMLB surplus H -> RA; FV and peak_war unchanged): Chad Nance $93.4M -> $96.6M, Joe Read $116.4M -> $114.4M, Noel Rosner $124.7M -> $121.2M, Rusty Davis $128.6M -> $110.0M, Kevin Mead $65.8M -> $44.9M, Victor Vallejos $64.1M -> $65.8M, Jim Musser $10.6M -> $2.4M; eMLB (ref) Konnor Griffin $51.8M -> $52.0M.
- Arbitration (R moves established hitters' peak_war, which the hitter fit prices): vMLB 223 of 11,293 controlled paths change; top-20 awards mostly unchanged, the hitters among them fall (Pat Dunn $19.4M -> $15.9M, Mike White $17.6M -> $13.9M, Ben Ford $16.4M -> $12.7M); PPL (perpetual) 1,118 of 6,752 by thousandths of $M; eMLB (ref) 249 of 8,734 (Alec Burleson $14.2M -> $3.5M, Oze Bones $11.7M -> $21.7M).
- Team projection (mean first-season team WAR, MLB-level players): vMLB 36.9 / 34.0 / 36.7, PPL 47.7 / 43.8 / 48.4 (R lowers year 1 by 3-4 WAR a team; the double-count removal in RA restores it).
- V-5 (hitter : pitcher prospect surplus at equal FV 45, org prospects): vMLB 0.82 / 0.82 / 0.64, PPL 0.96 / 0.96 / 0.91 (FV 50 / 55 cells have too few pitchers in vMLB; PPL FV 50 0.75 / 0.75 / 0.70, FV 55 0.67 / 0.67 / 0.68). RA lowers hitter prospects (late control years aged) and pitchers less.

**Rule** (vMLB 2034 and PPL 1954 / 1955 for (a); every readable cell for (b) and (c); (e) every PPL horizon):

| part | R | RA |
|---|---|---|
| (a) \|bias\| shrinks, H and SP 27-29 / 30-32 | **fail**: hitters shrink everywhere readable (vMLB 0.89 -> 0.16, 0.39 -> 0.00; PPL 1954 0.16 -> 0.13; 1955 0.28 -> 0.02); vMLB SP 27-29 unchanged (0.55; R does not touch pitchers, "shrinks" is strict) | pass (vMLB H 0.89 -> 0.09, 0.39 -> 0.13; SP 0.55 -> 0.52; PPL 1954 H 0.16 -> 0.13; 1955 0.28 -> 0.18) |
| (b) R² not worse by more than .02 | **fail**: PPL 1953 H 24-26, 27-29, all (.427 -> .305); PPL 1954 H 27-29 (.523 -> .494) | **fail**: vMLB SP 24-26, 33+, all; RP 33+, all; PPL 1953 H 27-29, all; PPL 1954 H 27-29, SP all; PPL 1955 H 27-29 |
| (c) no bias crossing zero beyond its magnitude | pass | **fail**: vMLB SP 33+ (+0.25 -> -1.01), SP all (+0.00 -> -0.20), PPL 1955 SP 24-26 (-0.04 -> +0.06) |
| (d) FV unchanged | pass | pass |
| (e) all-ages hitter bias toward 0 | **fail** on PPL 1953 (+0.13 -> +0.54); passes vMLB (-0.49 -> +0.03), PPL 1954 (-0.21 -> +0.18), 1955 (-0.23 -> +0.05) | **fail** on PPL 1953 (+0.13 -> +0.35); passes vMLB (-0.49 -> 0.00), PPL 1954 (-0.21 -> +0.14), 1955 (-0.23 -> +0.17) |
| **result** | **FAIL** | **FAIL** |

**What fails, in two places:**
1. **Pitcher aging.** Every RA failure in vMLB is a pitcher cell (SP 24-26, 33+, all; RP 33+, all). R does not touch pitchers, so these are the spine-tool aging curve; the oldest starters are over-aged (SP 33+ rate -1.06 against a realized ratings decline of -0.18).
2. **PPL year 0.** Item 1 under-projects PPL's current-season hitters (all-ages +0.54 under R, +0.35 under RA; R² .427 -> .305 / .358) while it fixes PPL years 1-2 and every vMLB band. The 1953 season starts at the as-of date: its WAR is the realized season in progress, which the stat-blended composite (the table's input) tracks better than the current tools. The remaining PPL 1954 H 27-29 R² drop (.523 -> .494 / .485; n 35) is the one hitter cell outside year 0.

**Commits:** none proposed (both arms fail the rule as declared). The prototype is committed on `wip/aging-curves` only.

### Decisions needed (Thomas)

1. **Pitcher aging out of the unit.** A hitter-only arm (R + additive aging for hitters, pitchers on HEAD aging) would remove every vMLB failure on this evidence; it needs its own pre-declared run. Or measure the pitcher spine aging again (the SP 33+ over-aging) before any pitcher change.
2. **PPL year 0 in the rule.** Year 0 is the season already under way at the as-of date. Keep it as a readable horizon for (b) and (e) (then item 1 cannot pass), or read it as report-only like the vMLB second season, since the rule's (a) already names PPL years 1-2 as the aging horizon.
3. **The year-0 gap itself:** whether the current season should keep part of the stat-blended composite (an in-season horizon term) or stay tool-based (ratings-first principle); a separate item either way.
4. Item 1 alone also moves arbitration for established hitters (vMLB top-20 hitter awards -$3.5M to -$3.7M) and lowers team year-1 WAR by 3-4 a team; with the double-count removal team WAR returns to HEAD's level.

## 3qq. PPL 1953 diagnosed under item 1; arm RH (item 1 + hitter-only additive aging; rule FAILED) (Session 122; scripts `scripts/research/prior_pa_diag.py` (new), `aging_gate2.py` (`--rule qq`, pitcher byte-identity); prototype on `wip/aging-curves` (`"hitters_only"`, arm RH); reports `data/baselines/aging3nn/{prior_pa,overproj_R_1953,gate_qq}.md`; copies `golden-agRH`, `scorecard/agRH`)

### Decisions recorded (Thomas, §3qq)

- **Correction to §3pp:** PPL 1953 is NOT a season in progress. The PPL as-of copy's ratings are 1953-04-10 and its MLB batting stops at 1952 (checked read-only; vMLB's as-of copy holds 2033 to 2033-09-16 only), so 1953 is a full next season with no survivorship and no leakage: PPL's equivalent of vMLB 2034 and its cleanest cell. It stays read under (b) and (e). The §3pp reading "the season already under way" is withdrawn.
- **Rule flaw corrected:** under §3pp (a), a pitcher cell left unchanged by an arm that does not touch pitchers counted as "does not shrink". It now counts as passing. On that reading R failed §3pp only on PPL hitters (1953 all: bias +0.13 -> +0.54, R² .427 -> .305; 1954 H 27-29 R² .523 -> .494).
- **Pitcher aging:** pitchers keep HEAD aging; re-measuring the spine aging becomes its own item. This round's aging arm is hitters only.
- **No year-0 in-season term** (its premise was wrong).
- Item 1's arbitration and team-WAR side effects are accepted if the rule passes.

### Step 1: PPL 1953 under item 1 (`prior_pa.md`; as-of copies, §3a caveat)

Hitters MLB-level at the as-of date with ≥ 130 PA in the scored season; projection = the captured per-year WAR; u = the league's usage factor (vMLB 0.91, PPL 0.88); bias = usage + rate. Prior PA = the as-of copy's last season (vMLB 2033 scaled to a full season by the 2032 / 2033 league PA ratio; PPL 1952).

| cell | arm | n | bias | usage | rate | share / u | per-600 rate realized / projected | season WAR realized / projected |
|---|---|---|---|---|---|---|---|---|
| vMLB 2034 all | H / R | 267 | -0.49 / +0.03 | -0.04 / +0.01 | -0.46 / +0.02 | 0.83 / 0.91 | 1.84 / 2.48 -> 1.91 | 1.77 / 2.27 -> 1.74 |
| vMLB prior PA < 300 | H / R | 36 | -0.33 / -0.02 | -0.28 / -0.18 | -0.05 / +0.16 | 0.64 / 0.91 | 1.33 / 1.66 -> 1.32 | 1.19 / 1.52 -> 1.21 |
| vMLB prior PA 300-449 | H / R | 50 | -0.50 / -0.04 | -0.19 / -0.10 | -0.31 / +0.06 | 0.72 / 0.91 | 1.46 / 2.00 -> 1.50 | 1.33 / 1.83 -> 1.37 |
| vMLB prior PA 450+ | H / R | 181 | -0.53 / +0.06 | +0.06 / +0.07 | -0.58 / -0.01 | 0.90 / 0.91 | 2.04 / 2.78 -> 2.14 | 2.01 / 2.54 -> 1.95 |
| PPL 1953 all | H / R | 125 | +0.13 / **+0.54** | -0.05 / -0.03 | +0.18 / +0.57 | 0.80 / 0.88 | 3.07 / 2.98 -> 2.52 | 2.77 / 2.63 -> 2.23 |
| PPL prior PA < 300 | H / R | 37 | -0.64 / -0.40 | -0.59 / -0.53 | -0.05 / +0.13 | 0.58 / 0.88 | 1.93 / 2.13 -> 1.85 | 1.24 / 1.88 -> 1.64 |
| PPL prior PA 300-449 | H / R | 21 | -0.64 / -0.10 | -0.57 / -0.41 | -0.08 / +0.31 | 0.65 / 0.88 | 2.42 / 2.75 -> 2.14 | 1.79 / 2.43 -> 1.89 |
| PPL prior PA 450+ | H / R | 67 | +0.80 / **+1.26** | +0.41 / +0.37 | +0.40 / **+0.89** | 0.97 / 0.88 | **3.89** / 3.52 -> **3.01** | 3.92 / 3.11 -> 2.66 |
| PPL 1953 24-26 / 27-29 | R | 64 / 40 | +0.45 / +0.62 | -0.02 / +0.10 | +0.47 / +0.52 | 0.79 / 0.85 vs 0.88 | 3.07 / 2.61; 3.06 / 2.58 | |
| eMLB (ref) all | H / R | 337 | -0.43 / +0.11 | +0.12 / +0.09 | -0.55 / +0.02 | 1.00 / 0.95 | 1.82 / 2.37 -> 1.80 | |

- **The PPL 1953 miss is PPL's full-time regulars.** Players with 450+ PA the season before produce 3.89 WAR per 600 PA against the chain's 3.01 at their current tools, and play 97% of a season against u = 0.88. vMLB's regulars match the chain (2.04 / 2.14) and their u (0.90 / 0.91). Part-time players are close under R in both leagues.
- HEAD's table credited PPL's regulars more (3.52), which is why §3u found it fit PPL regulars; it is still short by 0.37 there.
- The ratings change over 1953 cannot be measured (the later copy's history jumps from 1953-05-04 to 1954-02-08). For vMLB under R (§3oo decomposition, `overproj_R_1953.md`): all-ages rate +0.03 after a realized ratings decline of -0.12 and a built-in aging of -0.15 (the remaining +0.15 is HEAD's double count, removed in RH).

**Candidates under R, held out vMLB 2034 <-> PPL 1953 both ways** (a candidate passes when the two leagues' estimates agree within their 90% CIs AND held-out loss improves both ways; read at the all-ages level, the band cells being too small to stand alone):

| candidate | vMLB estimate [90%] | PPL estimate [90%] | agree | vMLB loss -> PPL's value | PPL loss -> vMLB's value | verdict |
|---|---|---|---|---|---|---|
| (a) stat weight, all ages | 0.35 [0.20, 0.45] | 0.65 [0.45, 0.90] | yes (overlap at 0.45) | 1.61 -> 1.76 | 3.23 -> 3.12 | **fails** (worse in vMLB) |
| (a) 24-26 / 27-29 | 0.55 [0.45, 0.70] / 0.25 [0.00, 0.75] | 0.40 [0.15, 0.65] / 0.45 [0.10, 0.80] | yes / yes | 1.51 -> 1.44 / 1.90 -> 1.94 | 2.93 -> 2.89 / 2.58 -> 2.59 | 24-26 alone improves both ways; not adopted as a band rule (one band of four, 27-29 fails) |
| (b) prior-season PA slope (per-600 residual per 100 PA), all ages | -0.033 [-0.137, +0.065] | +0.185 [+0.037, +0.319] | yes (barely) | 1.61 -> 1.66 | 3.26 -> 3.35 | **fails** |
| (b) 2-season mean PA, all ages | -0.071 [-0.155, +0.000] | +0.148 [+0.009, +0.291] | no | 1.61 -> 1.68 | 3.26 -> 3.44 | **fails** |
| (c) usage factor by prior-PA tier (< 300 / 300-449 / 450+) | 0.70 / 0.79 / **0.98 [0.95, 1.01]** | 0.66 / 0.74 / **1.09 [1.05, 1.14]** | no (450+) | 1.61 -> 1.72 | 3.26 -> 3.23 | **fails** |

- (c) agrees for part-time players (< 450 prior PA: 0.70 vs 0.66, 0.79 vs 0.74) but not for regulars, and the regulars carry the PPL miss.
- **Unexplained remainder:** PPL's established regulars out-produce the anchor chain at their current tools by about +0.9 WAR per 600 PA (and out-play u by 0.09 of a season); vMLB's do not. No measured candidate transfers. It is a league-level difference in what the chain says a regular-grade tool set is worth (the run-space anchor / saturation at the top of PPL's composite range), not playing time, aging or the stat weight.

### Step 2: arm RH (`wip/aging-curves`; `gate_qq.md`)

**Code (wip only):** `aging_curves.json` `"hitters_only": true` (with `"aging": "none"`) passes the additive aging function to hitters only; pitchers take neither the additive nor the relative curve and run HEAD's code path. RH = item 1 (`"tool_chain": true`) + hitter-only additive aging (double count removed for hitters). No RH+X arm: no Step 1 candidate passed.

**Held out (§3a caveat; PPL 1954-55 hold survivors only; cells with n < 15 reported, not read):**

| horizon, hitters (n) | bias H / R / RH | R² H / R / RH |
|---|---|---|
| vMLB 2034 24-26 (120) | -0.57 / -0.02 / -0.00 | .257 / .423 / .423 |
| vMLB 2034 27-29 (43) | -0.89 / -0.16 / -0.09 | -.525 / .161 / .220 |
| vMLB 2034 30-32 (17) | -0.39 / +0.00 / -0.13 | .316 / .621 / .689 |
| vMLB 2034 33+ (21) | -0.38 / +0.00 / -0.22 | .280 / .326 / .381 |
| vMLB 2034 all (267) | **-0.49 / +0.03 / +0.00** | **.277 / .474 / .492** |
| PPL 1953 24-26 (64) | +0.03 / +0.45 / +0.39 | .361 / .336 / .356 |
| PPL 1953 27-29 (40) | +0.26 / +0.62 / +0.46 | .503 / .444 / **.478** |
| PPL 1953 all (125) | **+0.13 / +0.54 / +0.35** | **.427 / .305 / .358** |
| PPL 1954 24-26 (59) | -0.33 / +0.08 / +0.18 | .370 / .532 / .530 |
| PPL 1954 27-29 (35) | -0.16 / +0.13 / +0.13 | .523 / .494 / **.485** |
| PPL 1954 all (117) | -0.21 / +0.18 / +0.14 | .389 / .439 / .452 |
| PPL 1955 24-26 (56) | -0.28 / +0.01 / +0.28 | .139 / .340 / .325 |
| PPL 1955 27-29 (34) | -0.28 / -0.02 / +0.18 | .506 / .495 / **.475** |
| PPL 1955 all (110) | -0.23 / +0.05 / +0.17 | .290 / .352 / .329 |
| not read: PPL 30-32 (11-14), 33+ (5-6) | PPL 1954 30-32: -0.07 / +0.52 / +0.04 | |
| eMLB (ref) 2034 all (337) | -0.43 / +0.11 / ... (in `gate_qq.md`) | |

**Pitchers: byte-identical.** Golden: 0 of 15,351 pitchers differ in any stored evaluation column or value-path year (all three leagues, R and RH). Held out: every pitcher projection identical (max difference 0.000000); every SP and RP cell equals H.

**Golden effects (H / R / RH):**
- FV / fv_continuous: 0 changes (14,099 vMLB, 8,379 PPL, 11,051 eMLB).
- Surplus: vMLB MLB $24,922M / $23,110M / $21,881M (RH -12%), prospects $26,450M / $26,450M / $22,418M (RH -15%; the hitter prospects' control years past 27); PPL MLB $20.3M / $18.1M / $18.8M, prospects $91.0M / $91.0M / $87.8M; eMLB (ref) MLB $10,805M / $8,180M / $7,728M.
- Largest MLB moves (vMLB): bat-first young corner hitters, nearly all at item 1 (Josh See COF 25 $112M -> $50M -> $4M, Tim Hutto COF 25 $125M -> $41M -> $26M, Chris Christensen COF 24 $142M -> $63M -> $46M, Kris Williamson 3B 27 $132M -> $69M -> $47M, Xavier Belmontes COF 28 $70M -> $0). Largest prospect moves: RH only (Jeff Smith COF 26 $56M -> $28M, Joe Turner 2B 25 $97M -> $71M, Nate Gray COF 25 $78M -> $51M).
- Named list (vMLB, surplus H -> RH; FV and peak_war unchanged): Chad Nance $93.4M -> $96.6M, Joe Read $116.4M -> $114.4M, Noel Rosner $124.7M -> $121.2M, Rusty Davis $128.6M -> $110.0M, Kevin Mead $65.8M -> $44.9M, Victor Vallejos $64.1M -> $65.8M, Jim Musser $10.6M -> $2.4M; eMLB (ref) Konnor Griffin $51.8M -> $52.0M.
- Arbitration: vMLB 223 of 11,293 controlled paths change (all hitters); top-20 hitter awards fall (Pat Dunn $19.4M -> $15.9M, Mike White $17.6M -> $13.9M, Ben Ford $16.4M -> $12.7M), pitcher awards unchanged; PPL (perpetual) 854 of 6,752 by thousandths of $M.
- Team projection (mean first-season team WAR, MLB-level players): vMLB 36.9 / 34.0 / 35.6, PPL 47.7 / 43.8 / 47.6, eMLB (ref) 36.2 / 30.6 / 32.6.
- V-5 (hitter : pitcher prospect surplus at FV 45): vMLB 0.82 / 0.82 / 0.60; PPL 0.96 / 0.96 / 0.86 (FV 50 0.75 / 0.75 / 0.69, FV 55 0.67 / 0.67 / 0.67); eMLB (ref) 0.97 / 0.97 / 0.82. Pitcher prospect surplus unchanged.

**Rule (STATUS 3qq):**

| part | R | RH |
|---|---|---|
| (a) hitter \|bias\| shrinks at 27-29 / 30-32, vMLB 2034 and PPL 1954-55 (readable) | pass (0.89 -> 0.16, 0.39 -> 0.00; 0.16 -> 0.13; 0.28 -> 0.02) | pass (0.89 -> 0.09, 0.39 -> 0.13; 0.16 -> 0.13; 0.28 -> 0.18) |
| (b) hitter R² not worse by more than .02 (readable, PPL 1953 included) | **fail**: PPL 1953 24-26 (.361 -> .336), 27-29 (.503 -> .444), all (.427 -> .305); PPL 1954 27-29 (.523 -> .494) | **fail**: PPL 1953 27-29 (.503 -> .478), all (.427 -> .358); PPL 1954 27-29 (.523 -> .485); PPL 1955 27-29 (.506 -> .475) |
| (c) no bias crossing zero beyond its magnitude | pass | pass |
| (d) FV unchanged | pass | pass |
| (e) all-ages hitter bias toward 0, vMLB 2034 and PPL 1953 | **fail**: vMLB -0.49 -> +0.03; PPL 1953 +0.13 -> +0.54 | **fail**: vMLB -0.49 -> 0.00; PPL 1953 +0.13 -> +0.35 |
| (f) pitchers byte-identical | pass | pass |
| **result** | **FAIL** | **FAIL** |

**Reading.** Everything fails in one place: PPL hitters, and through one mechanism. The chain values PPL's established regulars about 0.9 WAR per 600 PA below what they produce (Step 1), so moving PPL's hitters onto the chain under-projects its best players in every PPL horizon at 27-29 and overall in 1953. In vMLB the same change removes the over-projection at every age and the additive aging adds R² in every band. The hitter aging is not the problem: RH improves on R in PPL 1953 (+0.54 -> +0.35, R² .305 -> .358) and the vMLB bands, and moves PPL 1955 24-29 from about 0 to +0.2.

**Commits:** none proposed (neither arm passes).

### Decisions needed (Thomas)

1. **The PPL chain level for regulars** (the unexplained remainder): a scoped measurement of what PPL's anchor chain gives a regular-grade tool set against realized WAR (the run-space anchor and saturation at the top of PPL's composite range), held out across PPL seasons, before item 1 can pass. Item 1 and the hitter aging stay on `wip/aging-curves` until then.
2. **Or a per-league chain recalibration** as the fix (a calibration change of its own, re-baselined against both leagues).
3. **Pitcher spine aging re-measure** is recorded as a new item; it waits for 1 or 2.
4. The 24-26 stat-weight cell (the only candidate cell improving both ways) is not adopted as a band rule; whether to look at it again once 1 is settled.

## 3rr. Real-life archetypes: advancement and elite tools as conditioning signals for development rows (Session 122; report only: no advancement or elite-tool signal holds, the gap holds; scripts `scripts/research/archetype_signals.py` (model branch), `archetype_grid.py` (wip/archetype-rows `d3f8606`); reports `data/baselines/archetypes/{step1,step2}.md`)

Setup (this section is edited only by the archetype session):
- Prototype worktree `/home/thomas/projects/statsplusplus-wt-archetype`, branch `wip/archetype-rows`, created from `0fcf314` (the row engine). The shared worktrees are never switched.
- Outputs `data/baselines/archetypes/`; build copies and helpers `data/baselines/scorecard/jobs/archetypes/` (tags `golden-ar*`).
- Frozen copies only; eMLB in its own column, excluded from readings; real-life grades are structure to test as hypotheses, never targets.

### Decisions recorded (Thomas, §3rr)
- Raw young prospects grade low and very advanced ones much higher, because early advancement signals continued advancement. Tested as hypotheses on OOTP data. FV stays the mean (confirmed separately).
- Addition (real-life list as structure, never a target): in that list the gap from FV to "Upper tail" grows with risk (Low/Medium +5, High +10, Very High +10 to +15, Extreme +15). Our golden-hp5 gap (If it works P75 - FV) is 0.3-5 and does not grow with Bust % (vMLB 30 %+ bust: FV 41.7, gap 3.0). Added to the Step 2 and Step 3 reports, report only, not part of the rule, nothing fitted to it:
  - per archetype cell and per Bust % band (< 1, 1-10, 10-20, 20-30, 30+): mean and p90 of (P75 - FV) and (P90 - FV), HEAD vs prototype;
  - for prospects with no development gap: P90 - FV with the §3z talent residual (0.6-0.7 WAR SD, mean zero) added to their distribution, and the effect on their surplus (research reconstruction only).


### Correction recorded (Thomas, 2026-12-10; recorded here in §3rr, the archetype section)
- The FV definition stays SETTLED as the mean. The upside DISPLAY is NOT settled: If it works stays P75 floored at fv_continuous for now; whether the shown "upper tail" is P75 or P90, and whether a risk label derived from the distribution sits beside FV, is decided after this round. tasks.md keeps "Decide the If it works definition (R-C3)" open with that pointer. The FV-definition hold in the Phase 4 order block is left for the aging session to close (that block is not edited here).

### Step 1 result: no signal holds (`data/baselines/archetypes/step1.md`; script `scripts/research/archetype_signals.py`)
Golden copy `golden-hp5` (ratings history is engine-independent); one-year windows of prospects 17-22 with a gap, D3 exclusions; eMLB has no clean one-year window (empty column, not read). Level-for-age was not measured: the history holds no level per snapshot. Signals are measured on the bat unit (hitters) and mean stuff / movement / control (pitchers), tools only.
- **Advancement** (percentile among same-age players): hitters' growth rises a little with advancement in vMLB (17-19: +.05 -> +.08, 20-22: +.16 -> +.24) but not in PPL (17-19 90+: +.02; 20-22: +.16 -> +.14). Revision runs the OTHER way: advanced prospects are cut more as a share of the gap (vMLB 90+: -.17 / -.19, PPL 90+: -.10 / -.12, against -.06 / -.04 and -.05 / -.06 below 50). The two leagues' 90+ estimates do not agree within their CIs (vMLB -.17 [-.19, -.15] vs PPL -.10 [-.11, -.09] at 17-19). Advanced players have the smallest gaps, so a share of the gap is the noisiest here.
- **Elite tool** (max potential >= 70) inside a ceiling band: elite hitters grow less and are cut more in both leagues (< 55: growth +.09 vs +.14 vMLB, +.08 vs +.10 PPL), but the cells disagree between leagues (65+ elite revision -.28 vMLB, -.14 PPL) and the non-elite cells at 60+ hold 1 to 28 players. Pitchers' ceiling-band cells are too thin (491 and 18,931 rows fell back to the age row), so unreadable.
- **Hold-out** (pinball P10 / P50 / P90, fit -> score; lower is better; growth / revision):

| hitters | vMLB -> PPL | PPL -> vMLB |
|---|---|---|
| age only (HEAD) | .0354 / .0413 | .0540 / .0576 |
| gap tercile (3hh arm) | **.0342 / .0406** | **.0525 / .0559** |
| advancement | .0356 / .0411 | .0542 / .0565 |
| elite tool x ceiling | .0353 / .0413 | .0538 / .0570 |
| gap + advancement | .0345 / .0405 | .0534 / .0559 |

| pitchers | vMLB -> PPL | PPL -> vMLB |
|---|---|---|
| age only (HEAD) | .0412 / .0556 | .0441 / .0526 |
| gap tercile | **.0397 / .0542** | **.0432 / .0511** |
| advancement | .0416 / .0552 | .0445 / .0533 |
| gap + advancement | .0404 / .0537 | .0428 / .0512 |

- **Reading (rule: better both ways AND estimates agree within CIs):** advancement fails for growth (worse both ways, hitters and pitchers) and for pitcher revision (worse PPL -> vMLB); hitter revision improves both ways by under 1% and 2% but the leagues' estimates disagree and the direction is opposite to the hypothesis (more cuts). Elite tool improves hitter growth by under 1% both ways with the cells disagreeing; pitchers worse. Advancement adds nothing over the gap (gap + advancement is no better than the gap tercile alone for growth in either league, equal for revision). **The gap is the signal that holds**, already measured in §3hh/§3kk (the 3hh arm). No Step 3 prototype is built (no signal held).
- **Definition note:** by the brief's definition (current tool score percentile among same-age players) Teeple (PPL, 17, 28 / 77) is at the 99th percentile for his age, not raw: most 17-year-olds grade lower. Thomas's "raw" is a large gap (28 against 77), which is the gap tercile, not advancement. The RAW cell (advancement < 50, ceiling 65+) holds 0 vMLB hitters and 1-2 PPL hitters (and 7 PPL pitchers).

### Step 2 result: archetype grid and upper-tail gap (`data/baselines/archetypes/step2.md`; script `archetype_grid.py` on `wip/archetype-rows`; HEAD = `golden-pos-H2`, rows = `golden-hp5`)
- Grid per league and type (age 17-18 / 19-20 / 21-22 x advancement x ceiling band): count, mean FV, fv_continuous, If it works, Star %, Bust %, both engines side by side, RAW and ADVANCED cells marked. ADVANCED cells (advancement 90+, ceiling 60+) hold 4-30 hitters per league and 2-17 pitchers per age band; RAW cells are nearly empty (above).
- **Gap by Bust % band** (P75 - fv_continuous, floored; vMLB hitters, HEAD / rows): < 1: 1.20 / 0.54 (n 51 / 18); 1-10: 3.00 / 2.14 (n 2 / 22); 10-20: 2.26 / 3.07 (n 6 / 29); 20-30: 4.09 / 3.51 (n 28 / 35); 30+: 0.41 / 0.30 (n 3,538 / 3,521). P90 - FV mean: 2.45 / 1.08, 5.50 / 4.28, 3.98 / 6.09, 6.69 / 6.90, 0.93 / 0.91. The gap rises with Bust % up to 30 % and falls back in the 30+ band, where most prospects are low-ceiling and the floor at fv_continuous binds (83 to 93 % of prospects bind at P75, §3gg). The row engine widens the gap in the 10-30 % bands and narrows it below 10 %. Per-archetype rows and PPL / pitcher tables are in `step2.md`. Report only; nothing fitted.
- **No-gap prospects with the §3z talent residual** (vMLB hitters, 166, both engines identical): P90 - FV 0.03 now -> 1.23 / 1.42 / 1.63 at SD 0.60 / 0.65 / 0.70 WAR; change in expected floored peak WAR +0.030 / +0.036 / +0.043, about +$0.35M / +0.43M / +0.51M per prospect (one control year at the league $/WAR; a research reconstruction, not the surplus model). The residual has mean zero, so FV moves only through the replacement floor.
- Named (HEAD / rows): Curry (vMLB, 19, 99th percentile, ceiling 76) FV 55, fv_continuous 56.8 / 56.8, Star % 31 / 19; Teeple (PPL, 17, ceiling 77) 52.1 / 51.3, P90 - FV 11.2 / 9.6; Nance 53.2 / 53.5; Rosner 55.5 / 55.5. Griffin and every other 70+ ceiling prospect aged <= 22 are in the `named players` blocks (Griffin is not in the table: outside the 17-22 prospect set in the frozen eMLB copy).

### Decisions needed (Thomas)
1. **Close the signal question as measured:** the gap holds (the 3hh arm, better both ways for hitters and pitchers); advancement and the elite-tool flag do not. Leave the archetype spread to the gap arm, or define "advanced" differently (for example level-for-age, which needs a level per snapshot; not stored).
2. **Gap-conditioned rows:** the 3hh arm is the only conditioning that holds on both leagues. Bring it forward with the row-engine commit decision, or keep it held.
3. **Upper-tail display and risk:** the gap by Bust % band above, and the no-gap residual (P90 - FV 0.03 -> about 1.4), are the inputs for the P75 / P90 and risk-label decision (R-C3).

## 3ss. Arm G: development rows conditioned on age band x gap tercile (growth AND revision) (Session 122; Step 1 done, rule PASSED; scripts `scripts/research/archetype_signals.py` (model branch), `gap_revision_prepare.py` (growth cells), `arg_asof.py` (wip/archetype-rows); prototype on `wip/archetype-rows` (worktree `statsplusplus-wt-archetype`, from `0fcf314`); copies `golden-arG`, `scorecard/arGasof`; reports `data/baselines/archetypes/`)

### Decisions recorded (Thomas, §3ss)
- Advancement and elite-tool signals: closed as NOT SUPPORTED in OOTP data (advanced prospects are cut MORE; the leagues disagree). Thomas's "raw" archetype is a large gap in OOTP terms (Teeple's 28 at 17 is the 99th age percentile).
- The gap holds (the tercile beats age-only in both directions, hitters and pitchers). It comes into the row engine as a gated arm G.
- Arm G: BOTH growth and revision rows by age band x gap tercile (the §3rr bands), hitters and pitchers through the same code path, D1-blended toward the pooled vMLB + PPL rows; cells under 40 players fall back to the age-only row; yearly mean floor as in §3hh.
- Rule (pre-declared): (a) coverage of growth and potential holds or improves in vMLB AND PPL for both types (within 6-14 % at both tails); (b) the guardrail rank correlation does not fall by more than .02 in vMLB or PPL; (c) pitchers' FV moves of one tier or more are listed and explained. Nothing is committed to `model/outcome-distribution` apart from research scripts and docs.
- Full suite on the model branch before committing `archetype_signals.py`: 1570 passed, 1 skipped, both orders; mypy and `check_docs --strict` clean. The `0fcf314` architecture failure (`potential_coverage.py`, `development_rates.json`) is a wip-base issue and does not apply to the model branch.

### Arm G build (`wip/archetype-rows`)
- `development_paths.build_gap_path_table` gains `growth_q`: each year's growth share is drawn from the cell at the drawn row's growth rank (the revision draw is unchanged); a replaced revision is raised to `g - 1` where needed. `pitcher_dist.gap_revision_tables` reads `growth_cells` from the arm node and adds the hitters' yearly mean-floor shift per age (`mean_floor_rows`) to the drawn cell values; pitchers have no yearly floor. `DEVELOPMENT_GAP_REVISION_ARM` is True on the branch (the node carries both cell sets).
- Gap bands: the existing arm's units (hitters: composite gap, ceiling minus composite at the cycle start; pitchers: each tool's own gap), tertiles of the pooled vMLB + PPL starting gaps, age bands 17-19 / 20-22 / 23-24 / 25-26. The §3rr hold-out used the bat unit's gap with age bands 17-19 / 20-22; the units differ, the tercile idea is the same.
- As-of copies for the guardrail (`arg_asof.py`): `hp5asof` copied, cells measured on the OTHER primary leagues only (leave-one-out), fv_calc re-run.

### Step 1 result: arm G passes the pre-declared rule (reports `data/baselines/archetypes/arG/{coverage,grid,score_G,score_row_engine,star,station,arm_compare,ceiling_ablation,hitter_report}.md`; golden `golden-arG`)
**Held-out one-year coverage** (> p90 / < p10 / mean PIT; row engine -> G; potential = revision; in-band = both tails within 6-14 %):

| league | type | growth | potential revision |
|---|---|---|---|
| vMLB | hitters | 17.8 / 18.0 / .490 -> 14.1 / 14.0 / .482 | 11.8 / 17.1 / .479 -> 10.3 / 13.9 / .475 |
| vMLB | pitchers | 15.1 / 5.6 / .522 -> 14.2 / 13.3 / .499 | 12.7 / 10.5 / .541 -> 11.1 / 12.1 / .509 |
| PPL | hitters | 7.2 / 10.3 / .444 -> 11.9 / 10.5 / .466 | 9.8 / 9.0 / .495 -> 11.7 / 11.7 / .492 |
| PPL | pitchers | 11.1 / 11.6 / .509 -> 10.7 / 12.6 / .504 | 13.3 / 11.3 / .511 -> 10.9 / 10.1 / .503 |

- Every G tail is inside 6-14 % (vMLB hitters' growth 14.1 / 14.0 is on the edge), and every mean PIT is within .05 of .5. Against the row engine's own tail and PIT miss, G improves 11 of 16 reads (held out and as run); the five that are worse are PPL hitters (growth as run .062 -> .077, potential held out .017 -> .042 and as run .032 -> .041) plus PPL pitchers' growth held out (.036 -> .037, flat). The row engine's PPL hitter growth was already off (> p90 7.2 %), which G moves toward 10 %.
- **Guardrail** (scorecard section 2, `hp5asof` row engine -> `arGasof` G, FV rank correlation; floor-only unchanged): vMLB org hitters: tool grade change .077 -> .087, share of gap closed .096 -> .113, MLB arrival .229 -> .229; vMLB org pitchers: .097 -> .095, .120 -> .117, .249 -> .247; PPL org arrival hitters .220 -> .222, pitchers .181 -> .180; vMLB amateur gap closed hitters -.033 -> -.029, pitchers -.046 -> -.061 (-.015); eMLB (ref) hitters gap closed .174 -> .182. No cell falls by more than .02 (largest: vMLB amateur pitchers tool grade -.006 -> -.020, -.014).
- **FV moves** (all graded prospects, row engine -> G): pitchers' rounded FV moved a tier or more: vMLB 25 (14 up, 11 down), PPL 156 (127 up, 29 down), eMLB (ref) 102 (87 up, 15 down). Ups are 15-19-year-old large-gap pitchers (the large-gap cells' growth and raises); downs are 21-23-year-olds with large gaps (their cells grow less and are cut more). Lists with current / potential, fv_continuous, Star % and Bust % in `arm_compare.md`; the 17-22 subset in `grid.md`. Hitter prospects: mean fv_continuous change -0.04 to -0.10 (vMLB), -0.13 to -0.39 (PPL) by age band, FV 50+ hitters 17-22: vMLB 26 -> 25, PPL 47 -> 35; FV 50+ full-tier drops vs HEAD: vMLB hitters 2 -> 3 of 89, PPL hitters 19 -> 31 of 95, PPL pitchers 0 -> 7 of 76 (pitchers' FV 60+ 17-22: PPL 0 -> 1).
- **Archetype cells** (17-22, ceiling 65+, large gap; mean FV HEAD / row engine / G): vMLB hitters (6) 50.8 / 50.8 / 50.0, PPL hitters (36) 48.9 / 49.0 / 47.8; vMLB pitchers (9) 43.9 / 43.9 / 45.0, PPL pitchers (44) 45.1 / 45.1 / 46.0. Small-gap cells with ceiling 60+ are empty: a gap under 6 at ceiling 60+ means a current grade of 54+.
- **Named** (fv_continuous / FV / P75 / P90 / Star % / Bust %, row engine -> G): Curry 56.8 / 55 / 59.2 / 61.7 / 19 / 1 -> 56.3 / 55 / 58.5 / 60.6 / 14 / 0; Nance 53.5 / 55 / 56.9 / 59.9 / 10 / 6 -> 52.8 / 55 / 55.8 / 58.2 / 4 / 3; Rosner 55.5 / 55 / 56.8 / 58.3 -> 55.6 / 55 / 56.7 / 57.8; Teeple 51.3 / 50 / 56.4 / 60.9 / 14 / 17 -> 50.6 / 50 / 55.9 / 59.8 / 9 / 16; Cohen (PPL SP, 17, 80) 57.4 / 55 / 65.1 / 69.6 -> 59.1 / 60 / 66.5 / 71.3 (Star % 41 -> 46). Every 70+ ceiling prospect with HEAD / row engine / G is in `grid.md` (the named block of each league). Griffin is outside the 17-22 set.
- **Upside gaps by Bust % band** (P75 - fv_continuous, mean; hitters 17-22, HEAD / row engine / G): vMLB < 1: 1.20 / 0.54 / 0.91, 1-10: 3.00 / 2.14 / 2.41, 10-20: 2.26 / 3.07 / 2.76, 20-30: 4.09 / 3.51 / 3.13, 30+: 0.41 / 0.30 / 0.26; PPL < 1: 2.33 / 0.33 / 0.88, 1-10: 3.38 / 3.17 / 3.50, 10-20: 2.82 / 5.91 / 5.28, 20-30: 6.65 / 5.32 / 4.55, 30+: 1.81 / 1.22 / 1.09. P90 - FV roughly doubles these (PPL 20-30 band: 9.95 / 9.54 / 8.20). The gap rises with Bust % to the 20-30 band and falls back in the 30+ band (most prospects there; the floor binds). Per-archetype and pitcher tables are in `grid.md`. Report only.
- **Star gate** (hitters vs T_sub, K = 3 / 4 / 5): vMLB row engine .02 / .02 / .03 -> G .00 / .00 / .01; PPL .10 / .17 / .15 -> .02 / .04 / .04. Starters (PPL) .21 / .27 / .26 -> .11 / .16 / .17 (vs `hp5g`; `star.md`).
- **Stationarity** (hitters, cohort 21, >= 65; ratio projected / today): vMLB row engine .11 -> G .01, PPL .05 -> .00 (HEAD .00 / .01). The reading stays "top tail too thin" on both engines; G thins it further. Guardrail only; nothing is tuned to it.

**Rule: PASS.** (a) all G tails are within 6-14 % and the means within .05 of .5 in vMLB and PPL for both types (strictly against the row engine's own miss, PPL hitters read worse in three of four reads); (b) no guardrail cell falls by more than .02; (c) every one-tier pitcher move is listed and explained above. **What G does:** it moves FV toward the measured gap structure: large-gap young hitters with high ceilings lose 0.8 to 1.2 FV points (PPL 50+ hitters 17-22: 47 -> 35) and large-gap young pitchers gain about 1; the cost is the thinner top tail (stationarity, star gate) and 12 more PPL hitters falling a full tier from HEAD.

### Decisions needed (Thomas)
1. **Commit arm G** (the rule passed), or hold it with the row-engine commit.
2. **PPL hitters:** G's PPL hitter coverage reads worse than the row engine's in three of four reads (within the 6-14 % band) and the PPL FV 50+ hitter count falls 47 -> 35. Accept, or look at the hitter gap bands (the composite gap tertiles come from the pooled vMLB + PPL gaps).
3. **Top tail:** the stationarity ratio at >= 65 falls to .01 / .00 (guardrail, never a target). Whether that belongs with the §3jj upstream question (where stars' potentials come from) before the row-engine commit.
4. **R-C3:** the upside-gap table above is ready as input for the P75 / P90 and risk-label decision.

## 3tt. PPL regulars' mechanism and the stat weight within league (Session 122; report only; Step 2 rule FAILED, Step 3 not run; script `scripts/research/stat_weight_within.py` (new); report `data/baselines/aging3nn/stat_weight_R.md` (+ `.json`); as-of run `scorecard/agR`)

### Decisions recorded (Thomas, §3tt)
- Item 1 + hitter aging stay held on one question: PPL regulars (450+ prior PA) out-produce the chain by +0.89 WAR/600 under R (vMLB regulars match).
- The cross-league hold-out is the wrong test for a parameter that can legitimately differ by league (the ratings are a team's scouted view, so the weight on stats depends on scouting accuracy). The stat weight is tested within league, across seasons.
- Pitcher spine aging re-measure stays queued behind this.
- §3rr / §3ss belong to the archetype session; this section is §3tt.

### Step 1: mechanism check (arm R, as-of copies; regulars = prior-season PA >= 450; 90% bootstrap CIs)
- **Acc.** MLB hitters at the as-of date are mostly VH / H in both leagues (vMLB 36 / 60 / 3 / 0 % VH / H / A / L, n 414; PPL 71 / 20 / 7 / 2 %, n 311); scored PPL 1953 regulars are 85% VH. The PPL residual sits in the VH band (VH +1.02 [+0.67, +1.36] per 600, n 57; H n 6, A n 3, not read). vMLB runs the other way (VH -0.48 [-0.86, -0.10], n 37; H +0.01, n 143). Scouting accuracy does not explain the miss: the best-scouted PPL regulars carry it.
- **Prior-season line.** In PPL 1953 the residual rises with the prior line: OPS+ terciles +0.67 / +0.81 / +1.17, stat - tool WAR terciles +0.48 / +0.68 / +1.48 (CIs overlap between adjacent terciles). It does not in vMLB 2034 (OPS+ +0.09 / -0.15 / -0.23; stat - tool -0.19 / -0.21 / +0.10, all CIs include 0), nor in PPL 1954 (all regulars +0.14 [-0.16, +0.46]) or 1955 (+0.24 [-0.12, +0.60]), whose terciles are flat within their CIs. Even the lowest stat - tool tercile carries +0.48 in PPL 1953, so most of the miss is a level, not a slope.
- **A higher stat weight does not remove the level.** PPL 1953 regulars' bias is +1.26 at c = 0.30 and +1.27 / +1.29 at c = 0.48 / 0.80 (the regulars' mean stat - tool WAR is about 0; the weight reorders, it does not lift).
- **The 1953 season.** PPL league batting WAR per 600 PA: 1948-51 1.75-1.87, 1952 2.10, **1953 2.50**, 1954 2.03, 1955 2.04 (batting WAR 282 -> 357 -> 303 -> 313; pitching WAR 272 -> 236 -> 243 -> 266). 450+ PA hitters' realized rate 1953 3.70 against 3.07-3.47 in 1952 / 1954 / 1955. vMLB 2033 -> 2034 is flat (2.06 -> 2.02). PPL 1953 is a season in which the hitters' share of WAR rose by about a fifth league-wide; scaling the regulars' realized 3.89 by 1952's level (x 2.10 / 2.50) leaves about +0.26 per 600 over the chain (3.01), the same size as 1954 / 1955 (+0.14 / +0.24). Reading only; nothing is normalised in the rule.

### Step 2: stat weight within league (the cap c of `stat_war_weight`, ramp kept; c = 0.30 now)
- Pairs used: vMLB 2033-09-16 -> 2034; PPL 1953-04-10 -> 1953 / 1954 / 1955 (one ratings snapshot, three scored seasons; the same players recur, so the pairs are not independent); eMLB 2034 reference. Not built: PPL season-start pairs from 1954 / 1955 ratings (no as-of copy at those dates; the as-of copies are rebuilds, and `ratings_history` holds neither Acc nor fielding); vMLB 2035 (the live 2035-07 copy is mid-season). The stored peak reproduces at c = 0.30 for 100% of rows in every pair (projection at c = path WAR x blended peak / stored peak; the actual path is measured only by an engine arm).
- Fitted c (all ages, in-sample): vMLB 2034 0.40 [0.30, 0.55]; PPL 1953 0.80 [0.55, 1.00], 1954 0.35 [0.05, 0.60], 1955 0.35 [0.10, 0.55]; eMLB (ref) 0.55 [0.35, 0.75]. In-sample loss gains are small outside PPL 1953 (vMLB 1.612 -> 1.600; PPL 1954 2.182 -> 2.180; 1955 2.787 -> 2.785; PPL 1953 3.257 -> 2.945).
- PPL across seasons (shrunk, S = 1 in the fit, pooled = vMLB + fit season): fit 1953 -> score 1954 2.182 -> 2.290 and -> 1955 2.787 -> 2.905 (worse); fit 1954 or 1955 (c 0.38 shrunk) -> 1953 3.257 -> 3.158 (better), -> 1955 / 1954 equal to three decimals.
- vMLB (one season: 5-fold over players, 20 repeats): 1.610 at 0.30, 1.609 own (median fold c 0.40), 1.607 shrunk: not worse.
- Per-league weight from all pairs (D1, w = S / (S + 2)): vMLB 0.40 own, 0.45 pooled, 0.43 shrunk (S = 1); PPL 0.50 [0.35, 0.70] own, 0.48 shrunk (S = 3).
- **Rule: NOT ADOPTED.** PPL fails (fit on 1953 worsens 1954 and 1955); vMLB passes (not worse). The per-league weight is not stated as a calibrate step. Reading: the PPL 1953 preference for a high weight is the 1953 season, and the weight does not move the regulars' level.

### Step 3: not run
- R+W and RH+W need an adopted weight. The §3qq table (H / R / RH, `gate_qq.md`) stands: hitter all-ages bias vMLB 2034 -0.49 / +0.03 / +0.00, PPL 1953 +0.13 / +0.54 / +0.35, PPL 1954 -0.21 / +0.18 / +0.14, PPL 1955 -0.23 / +0.05 / +0.17; R² vMLB .277 / .474 / .492, PPL 1953 .427 / .305 / .358, 1954 .389 / .439 / .452, 1955 .290 / .352 / .329. Both fail (e) on PPL 1953; (b) fails for R at PPL 1953 24-26 / 27-29 / all and PPL 1954 27-29 (.523 -> .494), for RH at PPL 1953 27-29 / all, PPL 1954 27-29 (.523 -> .485) and PPL 1955 27-29 (.506 -> .475) (§3qq). No commits proposed.

### Decisions needed (Thomas)
1. Whether PPL 1953 stays a readable horizon for rules (b) and (e) now that it is measured as a season-level shift of WAR toward hitters (+19% league batting WAR per 600 over 1952, +23% over 1954 / 1955), or is read relative to its season's league level, or is replaced by PPL 1954 / 1955 for (e). Under the current reading R and RH both fail on that season alone.
2. Even with PPL 1953 set aside, both arms still fail (b) at PPL 1954 27-29 (R .523 -> .494; RH -> .485), and RH also at PPL 1955 27-29 (.506 -> .475): n 35 / 34, the cells nearest the .02 line. Whether those cells decide the unit is the second question.
3. The stat weight stays at 0.30 (not adopted within league). A season-start PPL pair (1954-04 ratings) would need a new as-of builder; build it only if the weight is to be re-tested.
4. Pitcher spine aging re-measure: still queued.

## 3vv. Arm G eye-test package and the pitcher-move explanation (Session 122; report only; scripts `archetype_eye_test.py`, `pitcher_moves.py` on `wip/archetype-rows` (`502758a`); reports `data/baselines/archetypes/arG/{eye_test,pitcher_moves_ppl}.md`; copies `golden-arG` vs `golden-pos-H2`)

### Decisions recorded (Thomas, §3vv)
- Arm G (growth and revision rows by age band x gap tercile, one code path for hitters and pitchers, D1-blended, yearly mean floor for hitters) is the candidate for commit together with the row engine, pending Thomas's eye test.
- Upside display decided: "Upper tail" = the P90 ladder grade floored at fv_continuous, plus a risk label from our own distribution (the aging session records it in tasks.md).
- The thinner top tail under G (stationarity, cohort 21 at >= 65: vMLB .11 -> .01, PPL .05 -> .00) does not block G. The §3ii potential bound shows the top-tail gap is upstream (potentials), not in the development rows. **Open upstream item:** where today's stars' potentials come from (the §3jj trace-back), not a development-row change.
- Full suite on the model branch before this commit: 1570 passed, 1 skipped in both orders; mypy and `check_docs --strict` clean.

### Step 1: eye-test package (`eye_test.md`)
- Per league (vMLB team 57, PPL team 9, eMLB team 44 as the reference): the organization's top 10 hitter and top 10 pitcher prospects, the named players (Nance, Davis, Rosner, Read, Mead, Vallejos, Musser, Curry, Teeple, Cohen), the top 20 hitter and pitcher prospects (old and new rank), every tier mover, the 10 largest risers and fallers per type, and the potential 70+ prospects. Columns: age, level, position, current / potential, gap band, FV, fv_continuous, Upper tail (P90), Star %, Bust %, a provisional risk label, peak_war, surplus; cells are HEAD -> G.
- **Risk label (PROVISIONAL, not the final definition):** from Bust %: Low < 5, Medium 5-15, High 15-30, Very High 30-50, Extreme >= 50.
- **Upper-tail check:** Upper tail < fv_continuous in **0** rows in every league (vMLB 10,218 prospects with a distribution, PPL 6,017, eMLB 7,442). The floor decides the value for 80 % (vMLB), 39 % (PPL) and 59 % (eMLB) of them.
- **Tier movers** (hitters FV 50+, pitchers FV 45+, old or new; up / down): vMLB hitters 4 / 3, pitchers 6 / 1; PPL hitters 2 / 31, pitchers 54 / 12; eMLB hitters 2 / 1, pitchers 10 / 5. The PPL hitter fallers are large-gap draftees aged 16-21 with potential 64-70 (FV 50 -> 45, Star % about 9 -> 3, Bust % about 30 -> 24).
- **Named** (fv_continuous, HEAD -> G): Curry 56.8 -> 56.3 (FV 55, Upper tail 62.8 -> 60.6, Star % 30.7 -> 13.5); Teeple 52.1 -> 50.6 (FV 50, Upper tail 63.3 -> 59.8, Star % 21.6 -> 9.2, Bust % 27.4 -> 16.0, High); Cohen 57.4 -> 59.1 (FV 55 -> 60, Upper tail 69.6 -> 71.3, Star % 41.2 -> 46.5); Rosner 55.5 -> 55.6; Read 54.2 -> 54.3; Vallejos 48.9 -> 48.1.

### Step 2: pitcher moves (PPL; `pitcher_moves_ppl.md`)
The 20 largest fv_continuous risers and fallers among the league's 2,335 pitcher prospects (fv_continuous changed for 1,660):

| | n | ages | gap band (majority of the three tools) | what the cells do |
|---|---|---|---|---|
| risers | 20 | 15 (3), 16 (11), 17 (6); all draftees, level Draft | 20 large-gap (all three tools in the top tercile, or two of three) | growth cell means above the age-only row's (stuff +.08 vs +.03, movement +.02 vs .00, control +.03 vs -.01); the revision cells are cut somewhat more (stuff -.05 vs -.03) but growth dominates; P50 peak WAR +0.3 to +0.65 (grade +2 to +4.5), P90 +0.3 to +0.6 |
| fallers | 20 | 21 (6), 22 (8), 23 (5), 24 (1) | 16 large-gap, 3 mid-gap, 1 small-gap | the movement-tool (hra) top-tercile cell is cut harder (revision -.13 vs -.07 for the age-only row) and grows less (+.07 vs +.08 to +.11); P50 peak WAR -0.1 to -0.6 (grade -0.5 to -3.5), P90 -0.3 to -0.95 |

- **Confirmed for the risers:** large-gap 15-19-year-olds (here 15-17). **For the fallers:** large-gap 20-23-year-olds for 15 of 20 (19 of 20 are aged 21-23; one is 24), plus 3 mid-gap and 1 small-gap pitchers whose stuff or control cell is the low tercile with a smaller cut (Holder: stuff low cell revision +.18 vs -.04 does not offset the movement cell). The fallers' drop comes mostly from the high-gap movement (hra) cell.
- Per-pitcher rows (gap per tool, the cell drawn, cell vs row means, P50 / P90 at 27 in WAR and ladder grade, HEAD -> G) are in `pitcher_moves_ppl.md`.

### Decisions needed (Thomas)
1. The eye test of `eye_test.md` (the PPL large-gap hitter fallers and the vMLB / PPL named players are the first rows to read).
2. The provisional risk-label bands (Low < 5 ... Extreme >= 50 % Bust) or a different banding, before the label ships with the Upper tail.
3. The open upstream item (where today's stars' potentials come from) as the next model investigation, after the row-engine + arm G commit decision.

## 3uu. Season-level scoring of H / R / RH; pitcher spine aging re-measured (Session 122; report only; R and RH FAIL under the new scoring, every failing cell's R² difference CI includes -.02; scripts `scripts/research/aging_gate2.py` (`--rule uu`), `scripts/research/pitcher_aging_spine.py` (new); reports `data/baselines/aging3nn/{gate_uu,pitcher_aging}.md`; stored predictions of `scorecard/agH`, `agR`, `agRH` and `golden-agH`, `golden-agR`, `golden-agRH` reused, nothing rebuilt)

### Decisions recorded (Thomas, §3uu)
- **R-C3 CLOSED.** The shown upside is "Upper tail" = the ladder grade of the outcome distribution's P90 peak WAR, floored at fv_continuous, plus a risk label derived from our own distribution (bands defined and documented when the display is built, never fitted to any real-life list). It ships with the row-engine commit: `fv_if_works` moves from P75 to P90 and displays rename it "Upper tail".
- **Season-level scoring.** PPL 1953 is a league-season shift (league batting WAR per 600 PA 2.10 -> 2.50 -> 2.03). The rule is scored on realized WAR relative to the season's league level, for every arm, league, season and role. This is the scoring side of the Phase 4 league-season term; the model side stays open.
- The stat weight stays at 0.30. No season-start PPL as-of builder (`ratings_history` lacks Acc and fielding).

### Scoring formula (stated before the rerun)
- realized' = realized WAR x L(ref) / L(s), s = the scored season, ref = the as-of copy's state year - 1 (the as-of season's prior full season: vMLB 2032, PPL 1952, eMLB 2032).
- L for hitters = 600 x sum of batting WAR / sum of PA over every MLB batting line (split 1) of the season; for pitchers = 9 x sum of blended pitching WAR ((war + ra9war) / 2) / sum of IP. Both from the later frozen copy (baseline-s112).
- Factors, hitters / pitchers: vMLB 2034 0.972 / 0.973; PPL 1953 0.839 / 1.176, 1954 1.034 / 1.145, 1955 1.032 / 1.136; eMLB (ref) 2034 1.059 / 1.022.
- Projections are the stored ones; the §3qq report reproduces byte for byte from the same script (`--rule qq`).

### Step 1: rescored table (hitters; bias H / R / RH, R² H / R / RH)
| cell (n) | bias | R² |
|---|---|---|
| vMLB 2034 24-26 (120) | -0.62 / -0.07 / -0.05 | .223 / .423 / .423 |
| vMLB 2034 27-29 (43) | -0.92 / -0.19 / -0.12 | -.590 / .152 / .214 |
| vMLB 2034 30-32 (17) | -0.41 / -0.02 / -0.16 | .296 / .629 / .688 |
| vMLB 2034 33+ (21) | -0.39 / -0.01 / -0.23 | .275 / .332 / .377 |
| vMLB 2034 all (267) | -0.54 / -0.02 / -0.05 | .252 / .477 / .493 |
| PPL 1953 24-26 (64) | -0.41 / +0.00 / -0.06 | .316 / .391 / .397 |
| PPL 1953 27-29 (40) | -0.21 / +0.15 / -0.01 | .528 / .538 / .534 |
| PPL 1953 all (125) | -0.31 / +0.09 / -0.10 | .420 / .370 / .382 |
| PPL 1954 24-26 (59) | -0.25 / +0.16 / +0.26 | .381 / .521 / .515 |
| PPL 1954 27-29 (35) | -0.08 / +0.22 / +0.21 | .522 / .483 / .477 |
| PPL 1954 all (117) | -0.13 / +0.26 / +0.22 | .393 / .427 / .443 |
| PPL 1955 24-26 (56) | -0.20 / +0.09 / +0.35 | .151 / .337 / .315 |
| PPL 1955 27-29 (34) | -0.21 / +0.05 / +0.25 | .509 / .490 / .468 |
| PPL 1955 all (110) | -0.16 / +0.12 / +0.24 | .296 / .348 / .323 |
| eMLB (ref) 2034 all (337) | -0.32 / +0.22 / +0.21 | .433 / .492 / .503 |

Pitchers are unchanged by both arms (golden 0 of 15,351 differ; held-out maximum difference 0). PPL 30-32 / 33+ hitter cells hold 5-14 (not read).

- **R: FAIL** ((a) fail, (b) fail, (c) fail; (d), (e), (f) pass). (e) now passes: vMLB -0.54 -> -0.02, PPL 1953 -0.31 -> +0.09.
- **RH: FAIL** ((a), (b), (c) fail; (d), (e), (f) pass). (e): vMLB -0.54 -> -0.05, PPL 1953 -0.31 -> -0.10.

Failing cells (90% CI of R² arm - R² H, paired bootstrap over players, 1000 draws; bias CIs from the same draws):

| arm | condition | cell | n | bias H -> arm | R² H -> arm | R² difference [90%] | CI includes -.02 |
|---|---|---|---|---|---|---|---|
| R | (a), (b), (c) | PPL 1954 27-29 | 35 | -0.08 -> +0.22 | .522 -> .483 | -.039 [-.158, +.053] | yes |
| R | (b) | PPL 1953 all | 125 | -0.31 -> +0.09 | .420 -> .370 | -.050 [-.156, +.049] | yes |
| R | (c) | PPL 1954 all | 117 | -0.13 -> +0.26 | .393 -> .427 | +.034 [-.038, +.104] | yes |
| RH | (a), (b), (c) | PPL 1954 27-29 | 35 | -0.08 -> +0.21 | .522 -> .477 | -.045 [-.192, +.054] | yes |
| RH | (a), (b), (c) | PPL 1955 27-29 | 34 | -0.21 -> +0.25 | .509 -> .468 | -.040 [-.199, +.123] | yes |
| RH | (b) | PPL 1953 all | 125 | -0.31 -> -0.10 | .420 -> .382 | -.038 [-.153, +.064] | yes |
| RH | (c) | PPL 1954 24-26 | 59 | -0.25 -> +0.26 | .381 -> .515 | +.134 [+.002, +.249] | no |
| RH | (c) | PPL 1954 all | 117 | -0.13 -> +0.22 | .393 -> .443 | +.050 [-.036, +.122] | yes |
| RH | (c) | PPL 1955 24-26 | 56 | -0.20 -> +0.35 | .151 -> .315 | +.164 [+.017, +.353] | no |
| RH | (c) | PPL 1955 all | 110 | -0.16 -> +0.24 | .296 -> .323 | +.027 [-.073, +.127] | yes |

Bias CIs for R's bias failures: PPL 1954 27-29 H -0.08 [-0.51, +0.28] -> R +0.22 [-0.23, +0.61], |R| - |H| +0.14 [-0.33, +0.39]; PPL 1954 all H -0.13 [-0.38, +0.10] -> R +0.26 [+0.03, +0.48], |R| - |H| +0.14 [-0.34, +0.41].

### Step 2: R's failures are all cells whose R² difference CI includes -.02 (STOP)
1. PPL 1954 27-29 (n 35): (a) |bias| 0.08 -> 0.22, (b) R² .522 -> .483, (c) -0.08 -> +0.22; R² difference -.039 [-.158, +.053]; |bias| change +0.14 [-0.33, +0.39].
2. PPL 1953 all (n 125): (b) R² .420 -> .370; R² difference -.050 [-.156, +.049]. Its bias improves (-0.31 -> +0.09).
3. PPL 1954 all (n 117): (c) -0.13 -> +0.26 (crosses zero by more than its magnitude); R² improves (.393 -> .427, +.034 [-.038, +.104]); the R bias +0.26 [+0.03, +0.48] excludes 0.
- Three of the five rule entries are bias conditions ((a) and (c)); the R² CI is the requested measure for every one, and the bias CIs are given beside it. RH has two (c) cells whose R² CI excludes -.02 (PPL 1954 / 1955 24-26, both R² gains; bias crosses zero) and is not on the Step 2 list.
- No commit. Thomas decides whether item 1 ships alone (R, with HEAD aging).

### Step 3: pitcher spine aging re-measured (`pitcher_aging.md`, golden-agH ratings history, clean one-year cycles; stalled = 0)
Per year, SP, WAR per role season (180 IP; RP 65 IP); [90% CI]:

| league, SP band | n (stalled) | stuff / movement / control (points) | spine WAR | applied additive curve: golden / as-of | survivors | realized WAR change | gap (realized - spine) |
|---|---|---|---|---|---|---|---|
| vMLB 24-26 | 97 (0) | +0.26 / +0.47 / -0.31 | +0.06 | +0.00 / +0.01 | 83 | -0.33 [-0.61, -0.08] | -0.42 [-0.70, -0.07] |
| vMLB 27-29 | 83 (0) | -0.54 / -0.73 / -0.85 | -0.23 | -0.17 / -0.18 | 73 | -1.11 [-1.46, -0.77] | -0.86 [-1.17, -0.54] |
| vMLB 30-32 | 31 (0) | -0.33 / -0.65 / -1.14 | -0.22 | -0.21 / -0.16 | 23 | -0.62 [-1.31, +0.02] | -0.44 [-1.11, +0.19] |
| vMLB 33-34 | 32 (0) | -0.63 / -1.73 / -0.32 | -0.33 [-0.48, -0.19] | -0.29 / -0.23 | 18 | -1.34 [-1.81, -0.80] | -1.06 [-1.53, -0.54] |
| PPL 24-26 | 146 (2) | -0.07 / -0.27 / -0.21 | -0.06 | +0.00 / +0.01 | 116 | -0.17 [-0.46, +0.08] | -0.11 [-0.37, +0.20] |
| PPL 27-29 | 100 (0) | +0.29 / -0.99 / -0.30 | -0.12 | -0.15 / -0.12 | 86 | -0.53 [-0.90, -0.13] | -0.44 [-0.77, -0.07] |
| PPL 30-32 | 55 (2) | +0.18 / -0.81 / -1.27 | -0.21 | -0.16 / -0.18 | 47 | -0.45 [-1.01, +0.24] | -0.22 [-0.76, +0.37] |
| PPL 33-34 | 6 (2, not read) | - | -0.26 | -0.20 / -0.25 | 4 | - | - |

- RP: realized change tracks the spine in both leagues (vMLB gap -0.05 to +0.10 by band, all -0.02 [-0.10, +0.07]; PPL all +0.11 [-0.05, +0.25]); no RP gap to explain.
- Spine residual of SP survivors (realized - spine, WAR per 180 IP), season before -> season after: vMLB 24-26 +0.45 -> +0.04, 27-29 +0.23 -> -0.62, 30-32 -0.22 -> -0.66, 33-34 -0.05 -> -1.10; PPL 24-26 -0.03 -> -0.14, 27-29 -0.11 -> -0.54, 30-32 -0.07 -> -0.30.

**Why §3pp's additive pitcher aging and the realized season differ.**
1. **Record corrected.** §3pp wrote that the additive curve "over-ages" old starters. It did the opposite: vMLB SP 33+ bias went +0.25 (H) -> -1.01 (RA), i.e. RA projected about 1.3 WAR more than H. The §3oo decomposition reads: HEAD's built-in aging -1.23, RA's -0.16, the realized midseason ratings change -0.18, RA's rate miss -1.06 (n 11). The "-1.06" is the realized rate falling below RA's projection, not a projected decline.
2. **The additive curve reproduces the ratings.** Its per-year spine change at vMLB 33-34 is -0.29 (golden) / -0.23 (as-of, leave-one-out), against the re-measured -0.33 [-0.48, -0.19]. At 27-29 / 30-32 it is -0.17 / -0.21 against -0.23 / -0.22.
3. **Surviving starters lose realized WAR faster than their ratings.** vMLB 33-34 -1.34 a year against -0.28 on the spine for the same survivors (gap -1.06 [-1.53, -0.54]). The gap is not an old-age effect only. It is -0.42 already at 24-26, where survivors' season before ran +0.45 over the spine (regression of a good prior season), and -0.86 at 27-29. In PPL it is -0.11 / -0.44 / -0.22 at 24-26 / 27-29 / 30-32. Relievers show none.
4. **HEAD's tables land near the realized decline for the wrong reason.** `AGING_PITCHER` multiplies the peak built from current (already aged) ratings by the age's table value (0.54 at 34). That is the double count removed by the additive mode. It takes about 1.2 WAR from a 33+ starter, close to the realized fall. Removing it exposes the realized-over-ratings gap, which is not an aging term on the tools.
- Reading: a pitcher aging change on the tools alone (the additive curve) is already measured correctly. The open quantity is the SP realized decline beyond the spine at 27+ (vMLB -0.4 to -1.1, PPL -0.2 to -0.4 per 180 IP a year, wide CIs), partly a regression of the prior season. Measuring it needs its own scoped step (a starter-only residual by age, held out between leagues and seasons) before any pitcher aging change.

### Decisions needed (Thomas)
1. Whether item 1 ships alone (R, HEAD aging for everyone), given its only failures are the Step 2 list (all R² CIs include -.02; PPL 1954 all's bias +0.26 [+0.03, +0.48] excludes 0).
2. Whether RH (hitter additive aging) is retired or re-tested later; it fails more cells, two with R² CIs excluding -.02 on the gain side (bias crossing zero at PPL 1954 / 1955 24-26).
3. Pitcher aging: keep HEAD aging for pitchers; scope the SP realized-beyond-spine decline (above) as its own item, or close the pitcher aging item as measured.

## 3xx. Arm G2: pitchers on the yearly mean floor (rule FAILED on coverage; the pitcher inflation is not the per-path floor) (Session 122; report only; prototype `wip/archetype-rows` (`cefde28`); scripts `pitcher_mean_floor_check.py`, `g_vs_g2.py`, `gap_coverage.py --pitcher-floor`, `archetype_eye_test.py` (spread risk label, raw-archetype section); reports `data/baselines/archetypes/arG2/`; copies `golden-arG2`, `scorecard/arG2asof`)

### Decisions recorded (Thomas, §3xx)
- Arm G for HITTERS reads right on the eye test (PPL large-gap draftees 50 -> 45; vMLB stable; named players hold).
- Arm G for PITCHERS does not: PPL Mark Hall (16, 34 / 80) FV 60 with Bust 1.0 %, Cohen (17, 27 / 80) FV 60. The hypothesis, already measured for hitters (§3hh): pitchers keep the PER-PATH floor, which drops every path's negative draws and inflates closure for large gaps. Pitchers move to the YEARLY MEAN floor (one engine for both types).
- The risk label is NOT derived from Bust % (a prospect already above the FV-40 line can hardly bust: Curry / Nance 0 %, Hall 1 %). It is derived from the spread Upper tail (P90) - fv_continuous, with bands stated before the run: Low < 3, Medium 3-6, High 6-10, Very High 10-14, Extreme >= 14 grade points. Not fitted to any list.
- No test suite was run this round (the aging session was running its own; the model branch carries this STATUS section only).

### Step 1: G2 and the closure check (`closure_pitchers.md`)
- G2 = G with `PITCHER_YEARLY_MEAN_FLOOR`: each pitcher tool's rows get the mean-growth floor `max(0, growth)` and mean-revision floor `min(0, revision)` of that tool's closure chain (`mean_floor_rows_tools`, `service.pitcher_tool_ages`), the path builder has no per-path floor, and the same shifts are added to the drawn gap cells. Hitters are unchanged.
- **Shifts** are small at 17-22 (growth +.001 to +.007) and larger at 23-26 (vMLB stuff +.016 / +.015 / +.006 at 24 / 25 / 26; vMLB movement +.009 / +.017 / +.033).
- **Closure check** (mean share of the gap closed by 27, row engine (ii) minus chain (i), within the 90 % interval of the own-observation bootstrap (ii') - (i'); pass requires n >= 40): **FAIL in 6 cells**: vMLB movement at start ages 18 and 19 ((ii) - (i) -.029 against [-.133, -.036] and [-.137, -.042]); PPL stuff at 17 (-.075 against [-.054, +.036]) and 19 (-.089 against [-.078, +.021]); PPL movement (hra) at 17 (-.048 against [-.038, +.098]) and 18 (-.078 against [-.026, +.080]). Every other start age passes in vMLB and PPL for stuff, movement and control. The row engine closes LESS than the chain at the young ages (vMLB stuff 17: .545 against .621), so the pitcher rows are not inflated relative to the chain.
- **Decline shares** (paths ending below the start vs the measured one-year share of observations falling, vMLB stuff): 16-18 5.9 % vs 6.6 %; 19-20 6.9 % vs 2.4 %; 21-22 11.1 % vs 2.0 %; 23-25 22.4 % vs 4.3 %. Other tools and PPL in `closure_pitchers.md`.

### Step 2: G against G2 (`g_vs_g2.md`, `coverage.md`, `coverage_atom.md`, `score_G2.md`, `star.md`)
| | vMLB | PPL |
|---|---|---|
| Hitters byte-identical G vs G2 | 0 of 7,349 differ | 0 of 5,100 differ |
| Pitcher prospects FV 45+ / 50+ / 55+ / 60+: HEAD | 35 / 7 / 3 / 0 | 222 / 76 / 20 / 2 |
| G | 36 / 11 / 3 / 0 | 250 / 87 / 21 / 4 |
| G2 | 34 / 11 / 3 / 0 | 255 / 89 / 21 / 4 |
| Tier moves vs HEAD (up / down): G | 25 (14 / 11) | 156 (127 / 29) |
| G2 | 29 (17 / 12) | 192 (169 / 23) |
| G -> G2 | 8 (5 / 3) | 70 (59 / 11) |

- **Pitcher growth coverage fails rule (a)** (held out, > p90 / < p10 / mean PIT; row engine with floored rows -> G2 cells): vMLB 14.3 / 12.5 / .448 -> 12.5 / **26.9** / .423; PPL 10.5 / 17.2 -> 9.5 / **25.7**. As run: vMLB 13.2 / 17.2 -> 11.2 / **29.9**; PPL 11.2 / 18.8 -> 9.3 / **30.1**. Pitcher potential coverage: vMLB held out 12.2 / 11.8 -> 10.5 / **17.8**, as run 12.2 / 11.7 -> 10.4 / 13.5; PPL held out 13.2 / 11.4 -> 10.7 / 10.3, as run 12.8 / 10.6 -> 10.4 / 10.8. Hitter coverage is unchanged from G.
- **Why growth coverage breaks:** the pitchers' one-year growth has an atom at no change (about -0.002, inside the 0.005 tie). The mean floor shifts every row, the atom included, by the age's shift; where the shift exceeds the tie (ages 20-26) the predicted atom sits above the realized no-change cases, which then count as < p10. The share below p10 for G2 by age band (vMLB growth held out): 15-19 17.8 %, 20-22 22.1 %, 23-26 **63.2 %** (the floored row engine alone: 7.0 / 15.7 / 18.9 %); PPL 18.2 / 33.9 / 50.8 %. This is a feature of a one-constant shift on a distribution with a point mass at zero, not a finding about closure.
- **Guardrail** (scorecard section 2, `arGasof` -> `arG2asof`, FV rank correlation): no cell moves by more than .001 (vMLB org pitchers gap closed .117 -> .118, arrival .247 -> .247; PPL org pitchers arrival .180 -> .179; hitters unchanged).
- **Star gate** (starters' prospects vs T_sub, K = 3 / 4 / 5): vMLB G .00 / .02 / .03 -> G2 .00 / .03 / .04; PPL G .15 / .20 / .20 -> G2 .16 / .21 / .22; hitters unchanged. Stationarity (cohort 21, >= 65): unchanged (vMLB .01, PPL .00).
- **The G2 hypothesis does not explain Hall and Cohen.** G2 raises pitcher prospects slightly, not lowers them (the mean floor adds upward shifts and removes the per-path clamp): Hall fv_continuous HEAD 56.2 (FV 55, Star 53.3 %, Bust 1.2 %), G 57.73 (FV 60, Star 60.9 %, Bust 1.0 %), G2 57.64 (FV 60, Star 61.7 %, Bust 4.1 %); Cohen 57.4 -> 59.06 -> 59.22 (FV 60 in both); Williams 57.5 -> 59.2 -> 59.4. Hall's FV 60 is 57.64 rounded across the 57.5 line. Under HEAD Hall already has Star % 53; G adds growth for the large-gap young cells (stuff +.08 vs +.03, control +.03 vs -.01 against the age-only rows), which is what the held-out coverage supports (G held-out growth tails 13.3 / 14.2 in vMLB). The 20 largest PPL pitcher risers (HEAD -> G2) are nearly the same arms as under G, each +0.4 to +0.8 higher under G2 (`g_vs_g2.md`).
- **Rule: FAIL.** (a) pitcher growth coverage tails are outside 6-14 % (< p10 25.7 to 30.1 %), potential coverage vMLB held out < p10 17.8 %; (b) guardrail passes (largest change .001); (c) hitters byte-identical passes.

### Step 3: eye test (`eye_test.md`, G2 against HEAD)
Same sections as arG, with the spread-based risk label (Upper tail (P90) - fv_continuous: Low < 3, Medium 3-6, High 6-10, Very High 10-14, Extreme >= 14) and a raw-archetype section (age <= 18, current <= 35, potential >= 65; hitters and pitchers, sorted by FV): vMLB 14 prospects, PPL 104, eMLB 24 (reference). Upper tail < fv_continuous in 0 rows in every league. Named (PPL, HEAD -> G2): Williams FV 60, 57.5 -> 59.4, Upper tail 71.6, Star 50.0 %, Very High; Cohen FV 55 -> 60, 57.4 -> 59.2, Very High; Hall FV 55 -> 60, 56.2 -> 57.6, Upper tail 73.4, Star 61.7 %, Bust 4.1 %, Extreme.

### Decisions needed (Thomas)
1. **G2 fails and does not address Hall / Cohen.** Keep arm G as the candidate with pitchers on the per-path floor (G), or go after the pitcher side where the measurement points: the pitcher outcome and Star % definition for 80-potential arms (HEAD already has Hall at Star % 53 and FV 55) and the large-gap young pitcher cells (stuff +.08 against +.03).
2. **A floor that spares the no-change atom** (shift only the rows with growth above the tie) as a variant of G2, or leave pitchers on the per-path floor.
3. **Risk label bands** on the spread (Low < 3 ... Extreme >= 14) read against the eye test; the Extreme label lands on the large-gap 80-potential pitchers (Hall) and Medium-to-Very High on large-gap hitters.

## 3ww. Item 1 committed: established hitters' tool WAR on the anchor chain (Session 122; commit `3498f19`; effects `data/baselines/aging3nn/item1_effects.md`; copies `golden-ww-pre` (code `08785e3`), `golden-ww-head` (code `3498f19`))

### Decisions recorded (Thomas, §3ww)
- **Item 1 accepted, ships alone with HEAD aging.** Established hitters' tool WAR comes from their current tool ratings through the anchor chain; `COMPOSITE_TO_WAR` is off the valuation path. Under season-level scoring (§3uu) every remaining PPL failure has an R² CI that includes -.02. PPL 1954 all-ages ends +0.26 under-projected with R² improving (accepted). vMLB hitter R² .252 -> .477.
- **Hitter additive aging (RH) RETIRED for this release.** Two of its (c) cells have R² CIs excluding the noise band. HEAD aging stays for everyone. The double count (the `AGING_*` tables multiply a peak built from current, already aged ratings) is recorded as a known issue with the §3oo-§3uu evidence; the measured additive curve (`data/baselines/aging3nn/curves{,_loo}`, `wip/aging-curves`) is kept for a later release.
- **Pitcher aging CLOSED as measured.** HEAD tables stay: they land near the realized starter decline through the double count (§3uu). Open item: surviving starters decline faster than the spine at 27+ (partly regression of the prior season), scoped later.

### The commit (`3498f19`)
- `evaluation_run.chain_score_war(ctx, bucket)`: the hitter's score -> WAR on the league's anchor chain (`outcome_dist.score_to_war` with the run-space `comp_mapping` and `anchor`), None without the run-space calibration. The value pass passes it with the player's tool-only score to `compute_player_value(score_war=, tool_score=)` for every hitter bucket. This is the `wip/aging-curves` `tool_chain` switch (arm R) as the default, with no switch left.
- `compute_player_value`: a hitter's composite tool WAR = the chain at `tool_score` (or the composite when no tool score); his development projection grows the composite on the same chain. Without the chain (pitchers, a league without run-space calibration) the fallback is `peak_war_from_score(..., composite_table=False)`: the OVR -> WAR table or the default table. `COMPOSITE_TO_WAR` is not read on the valuation path. Calibrate still writes it to `model_weights.json` for one release as report output; `war.peak_war_from_score` keeps reading it by default for research tools.
- Pitchers are unchanged. FV is unchanged (0 changes in every league, below).
- Tests (`tests/evaluation/test_hitter_tool_chain.py`, 9): the established-hitter tool WAR equals the chain at the current tool ratings, and the composite does not enter it; `chain_score_war` is the chain and None without run space; with a 99-WAR `COMPOSITE_TO_WAR` table, tool WAR, peak WAR, the year path and surplus are identical (with and without the chain); the no-run-space fallback is the OVR table; a grep test that only `constants.py`, `war.py` and `calibrate.py` touch the table outside the research tier, and that every `peak_war_from_score` call in `player_value.py` passes `composite_table=False`. `test_outcome_point_war.py`: the single-path case now asserts the table does not move the years.
- Docs in the same commit: `evaluation_system_overview.md`, `valuation_model.md`, `system_overview.md`, `tools_reference.md`, `changelog.md` (consumer-facing; values update on the next refresh), verified lines on the five owning living docs and the registry.
- Checks: full suite forward and reverse 1579 passed, 1 skipped (1570 + 9 new); mypy clean; `check_docs --strict` clean; architecture allow-list 0.

### eval_baseline (pre `08785e3` vs head `3498f19`, both built from `baseline-s112` frozen data: refresh pipeline + one more fv_calc)
| league | rows changed (pitchers) | FV / fv_continuous changed | MLB surplus | prospect surplus | arbitration-year salaries changed |
|---|---|---|---|---|---|
| vMLB | 1,686 (0) | 0 / 0 | $29,378.3M -> $27,565.7M | $21,993.4M -> $21,993.4M | 223 paths |
| PPL | 1,083 (0) | 0 / 0 | $27.2M -> $25.1M | $84.1M -> $84.1M | 51 paths |
| eMLB (ref) | 1,471 (0) | 0 / 0 | $11,423.6M -> $8,798.3M | $10,497.8M -> $10,497.8M | 249 paths |

(MLB = level MLB; prospects = non-MLB with an FV.) 20 largest MLB movers and 20 largest arbitration-salary changes per league in `item1_effects.md`. vMLB examples: Tim Hutto COF 25 $125.3M -> $40.6M (tool WAR 3.07 -> 0.72), Kyle Miller COF 26 $171.0M -> $96.6M, Mike Wolski 2B 24 $134.7M -> $194.2M (tool WAR 3.25 -> 4.61), Josh Hunt CF 26 $4.2M -> $52.4M; arbitration Pat Dunn 2040 $19.43M -> $15.87M, Mike White $17.61M -> $13.93M, Ben Ford $16.40M -> $12.66M, Jim Dunn $9.12M -> $11.68M.

### Reproduction
- `golden-ww-head` (built from the committed source) against `golden-agR` (arm R on `wip/aging-curves`): **0 rows differ** in every table of all three leagues, and `model_weights.json`, `tool_weights.json`, `league_averages.json`, `development_rates.json` are identical.
- `golden-ww-pre` (code `08785e3`) against `golden-agH`: 0 rows differ (the pre copy is the §3pp-§3uu H arm).

## 3yy. Development package committed: row engine + arm G + Upper tail (P90) with the spread-based risk label (Session 122; commits `6bc2303`, `f092236`, `0d82699`, `d4e14c4`; effects `data/baselines/aging3nn/pkg_effects.md`; copies `golden-pkg` (reference, `wip/dev-package` from `1d09cfd`), `golden-c1` / `golden-c2` / `golden-c3` (per commit), `golden-final` (code `d4e14c4`))

### Decisions recorded (Thomas, §3yy)
- **G2 (pitcher yearly mean floor) REJECTED.** It breaks pitcher growth coverage (a point mass at no change) and does not lower Hall / Cohen; the floored pitcher rows close less than the chain at young ages, so the per-path floor is not inflating pitchers. Pitchers keep the per-path floor; hitters keep the yearly mean floor. Recorded as a measured difference between the two player types within one engine.
- **PPL's high grades for 80-potential young starters stand.** HEAD already had them (Hall Star 53 %), G's pitcher coverage passes held out, and PPL's own pitcher star check (§3w unmatched) is near its target in a 1950s high-innings league. Real-life modern lists are not the yardstick for PPL.
- **Risk label bands approved as set:** Low < 3, Medium 3-6, High 6-10, Very High 10-14, Extreme >= 14 grade points of Upper tail (P90) - fv_continuous.
- **Upper tail** = ladder grade of the P90 peak WAR, floored at fv_continuous (R-C3, §3uu).

### Step 0
`/home/thomas/projects/statsplusplus-wt-ww-pre` removed (no uncommitted work). The `golden-ww-pre` data copy is kept.

### Step 1: reference build (`wip/dev-package` from `1d09cfd`, tag `golden-pkg`)
Ported the row engine (`0fcf314`), arm G (`7b8da11`, not `cefde28`'s G2) and `fv_if_works` -> P90. Against `golden-arG`:
- Differing rows are only (a) established hitters (vMLB 564 / PPL 316 / eMLB 672) and (b) prospects with sc < 0.5 and no distribution (1,122 / 767 / 799). Every one of them equals `golden-agR`: the item-1 pair, columns `tool_war`, `peak_war`, `surplus`, `surplus_yr1`.
- Plus `fv_if_works` (P75 -> P90) on distribution prospects and pitchers.
- `development_rates.json` differs only by the extra `gap_revision` keys (`fingerprint`, `prior_version`, `source`); the cells are identical to arG's (`cells_check.py`).
- No other difference.

### Step 2: the commits (each: full suite forward and reverse, mypy clean, `check_docs --strict` clean, architecture allow-list 0)
1. **`6bc2303` shared machinery, pitchers byte-identical.** `development_rates.joint_rows(*ratings)`, `tool_rates_from_obs(tools_list=, joint_defs=)`, `_pitcher_joint_defs`; `development_tools.rating_rates` / `rating_ages` / `pitcher_slots`, left-fold `_key`, k-generic `correlations`; `development_paths.build_path_table(path_floor=)`; `pitcher_dist.rows_by_age_of`, `tables_from_rows`, `table_for` reads `.k`. Test `tests/evaluation/test_shared_rows.py`. `golden-c1` vs `golden-ww-head`: 0 rows differ. Suite 1582 passed.
2. **`f092236` hitters on the measured rows with the yearly mean floor; closure-Beta path removed.** Adds `HITTER_ROW_TOOL`, `development_prior_hitters.py` (+ `scripts/research/hitter_row_prior.py`), `hitter_rows`, `service.hitter_row_rates` / `_hitter_row_rates_from` / `hitter_path_tables` / `hitter_path_tables_with_shifts` / `hitter_tables_from` / `default_hitter_path_tables` (memoized per `EvaluationContext.memo`), `pitcher_dist._mean_shift` / `mean_floor_rows`, `outcome_dist.hitter_path_outcome` / `hitter_outcome` (one builder; `OutcomeContext.closure` -> `hitter_paths`), `outcome_validation._ensure_hitter_rows` / `ensure_development_caches` (called at the end of calibrate and in `write_development_rates`, so the first refresh grades on the caches). **Removed:** `outcome_distribution`, `bust_probability`, `_level_key` / `_LEVEL_ALIASES`, `OutcomeContext.closure`, the closure-table branch of ceiling-anchored FV. Tests: new `test_hitter_rows.py`; rewrote `test_outcome_dist.py`, `test_fv_distribution.py`, `test_outcomes_adapter.py`. `golden-c2` vs `golden-c1`: only prospect sc < 0.5 distribution rows change. Suite 1580 passed.
3. **`0d82699` arm G for both types, D1-blended, 40-player fallback.** Production gap cells: `data/gap_cells.py` measures, pure `evaluation/gap_cells.py` builds; prior `GAP_CELL_PRIOR` in `evaluation/development_prior_cells.py` (packed exact observations per source league, leave-one-out by source; generated by `scripts/research/gap_cell_prior.py --from golden-hp5 --write`); cells stored in `development_rates.json` under `gap_revision`. `GAP_CELL_N_Q = 64`, `GAP_CELL_TRIM = 0.01`; `pitcher_dist.GapTables`, `gap_revision_tables`, `_gap_band`, `table_for(tables, age, gaps)`; `development_paths.build_gap_path_table`; `service._gap_cells` / `_gap_revision_arm`; `_ensure_gap_cells`. The research `gap_revision_prepare.py` injection and the `DEVELOPMENT_GAP_REVISION_ARM` flag are gone. Test `tests/evaluation/test_gap_cells.py` (large vs small gap draw different cells; a sub-40 cell falls back). `golden-c3` vs `golden-pkg0` (P75 + item 1 + G): only `fv_if_works` differs. Suite 1586 passed.
4. **`d4e14c4` Upper tail P90 floored at fv_continuous; risk label in the presentation adapter.** `FV_IF_WORKS_QUANTILE = 0.90`; `presentation.upside_risk(upper_tail, fv_continuous)` with `UPSIDE_RISK_BANDS`; `RISK_COLORS` gains "Very High". No stored label; the stored column keeps the name `fv_if_works`; displays renamed "Upper tail" / "UT" (`_prospect_macros.html`, `player.html`, `league.html`, `prospect_query.py`, `prospect_value.py`, `trade_calculator.py`, `player_queries.py`, `queries.py`). The old stored risk column is left for the Phase 5 consumer audit. Test `tests/evaluation/test_upper_tail.py` (UT >= fv_c; a point distribution gives UT = FV and label Low; band edges). Suite 1615 passed.

Docs in each commit: `evaluation_system_overview.md`, `valuation_model.md`, `system_overview.md`, `tools_reference.md`, `changelog.md`, verified lines on the owning living docs and the registry ("Session 122 (3yy: development package, Upper tail)").

### Reproduction
`golden-final` (built from `d4e14c4`) vs `golden-pkg`: **0 rows differ** in every table of all three leagues; `model_weights.json`, `tool_weights.json`, `league_averages.json`, `development_rates.json` identical. `golden-pkgF` (from the reference tree) also 0.

### eval_baseline (pre `golden-ww-head` = `1d09cfd` source, head `golden-final` = `d4e14c4`; `pkg_effects.md`)
Allow-list size 0. FV counts 50+ / 55+ / 60+ (pre -> head):

| league | hitters | pitchers |
|---|---|---|
| vMLB | 62 -> 60 / 10 -> 11 / 0 -> 0 | 5 -> 9 / 2 -> 2 / 0 -> 0 |
| PPL | 103 -> 74 / 8 -> 7 / 0 -> 0 | 77 -> 88 / 17 -> 18 / 1 -> 3 |
| eMLB (ref) | 9 -> 8 / 4 -> 5 / 1 -> 1 | 15 -> 13 / 2 -> 3 / 0 -> 0 |

Prospect surplus ($M, pre -> head): vMLB hitters 18,789.6 -> 17,382.0, pitchers 3,203.8 -> 3,379.4; PPL 51.6 -> 42.6, 32.5 -> 35.4; eMLB (ref) 5,691.1 -> 4,748.7, 4,806.7 -> 5,304.4.

Named (fv_continuous pre -> head, Upper tail, label): Curry 56.8 -> 56.3, 60.6 Medium, Star 30.7 -> 13.5 %; Nance 53.2 -> 52.8, 58.2 Medium; Rosner 55.5 -> 55.6, 57.8 Low; Vallejos 48.9 -> 48.1, 54.9 High; Hall (PPL) FV 55 -> 60, 56.2 -> 57.7, 73.0 Extreme, Star 53.3 -> 60.9 %; Cohen FV 55 -> 60, 57.4 -> 59.1, 71.3 Very High; Teeple 52.1 -> 50.6, 59.8 High; Griffin (eMLB) 52.3 -> 50.9, 59.5 High. TB top 10 hitters and pitchers and the raw-archetype table (age <= 18, current <= 35, potential >= 65: vMLB 14, PPL 104, eMLB 24) in the report. Upper tail < fv_continuous in 0 rows. Label counts: vMLB Low 9,702 / Medium 739 / High 224 / Very High 18 / Extreme 0; PPL 3,860 / 1,346 / 809 / 304 / 102; eMLB 6,415 / 1,136 / 432 / 72 / 9.

### Remaining Phase 4
Phase 4 gate (V1 coverage + spot checks + display check on snapshot copies); team-page performance; the upstream top-tail item; starter decline beyond the spine at 27+ (scoped later); graduation cliff; the league-season term (model side; scoring side done §3uu). Then Phase 5 (including the old risk column consumer audit).

## 4a. Phase 4 gate on the committed development package (Session 122; report only; code `153d85f` (= `d4e14c4` + STATUS), built from a clean `git archive` in `data/baselines/gate4/root`; HEAD before the package = `1d09cfd` archive `gate4/root_head`, copy `golden-ww-head`; scripts `gate4_build.py`, `gate4_post.py`, `gate4_coverage.py`, `gate4_spot.py`, `gate4_snapshot.py`, `gate4_display.py`; reports `data/baselines/gate4/{v1/gate4_v1,scorecard,spot,display}.md`; as-of copy `scorecard/gate4asof`)

### Builds
- **As-of build of the final code** (`gate4_build.py` -> `scorecard/gate4asof`): `scorecard_build.py` plus leave-one-out swaps for the priors the package added: `HITTER_ROW_PRIOR` ages / marginals / joint from `leave_one_out[league]`, and `data.gap_cells.prior_source` pinned to the league so its gap cells come from the other primary league only. eMLB on the full priors.
- **Second pass** (`gate4_post.py`): an as-of copy has no `development_rates.json`, so the first pass graded on the common prior with no gap cells. The refresh's next step (`outcome_validation.run`: the league's own rates up to the as-of date (none usable: `no_usable_cycle` vMLB / `no_history` PPL), pitcher rows, hitter rows, gap cells) and a closing fv_calc were run, under the same leave-one-out priors. Every V1 and scorecard number below is on this second pass. Gap cell source recorded: vMLB `vMLB`, PPL `PPL` (others only), eMLB none.

### Step 1: V1 coverage, held out (`gate4/v1/gate4_v1.md`)
Population: the clean one-year cycles of `development_rates.collect` (D3 exclusions, 17-26, end month within one month), the same player-years for both engines (vMLB hitters 10,423, pitchers 6,160; PPL 13,929 / 8,539). Final: the first-year draws of the committed path tables of the as-of copy (`table_for` by age and the player's own gap-tercile combination). Before: the unmodified `1d09cfd` `dev_coverage.py` (closure-Beta X = r * F for hitters, age-only pitcher rows; leave-one-out priors), with the gap band carried per observation. Hitter potential has no "before" (the old engine predicted no one-year change). eMLB: no usable year-apart cycle.

All-ages cells (< p10 / > p90, %; mean PIT), final (before):

| | vMLB growth | vMLB potential | PPL growth | PPL potential |
|---|---|---|---|---|
| hitters | 9.3 / 15.3 / .508 (30.3 / 34.9 / .519) | 14.2 / 9.9 / .469 (-) | 10.4 / 12.0 / .470 (36.1 / 22.4 / .413) | 11.0 / 13.5 / .532 (-) |
| pitchers | 4.9 / 14.2 / .556 (5.1 / 15.2 / .559) | 7.3 / 11.1 / .521 (6.1 / 13.8 / .550) | 13.8 / 8.4 / .471 (13.4 / 8.6 / .477) | 14.2 / 10.9 / .498 (12.0 / 11.7 / .506) |

- **Rule (every primary cell with >= 40 players: all, age band, gap band; both tails in 6-14 %): FAIL, 50 readings outside** (list with n and 90 % intervals in the report). Most are 14-18 % or 4-6 %. The large ones: vMLB hitter potential at 24-25 (< p10 22.6 % [19.8, 25.3], 671 players) and 26 (37.8 % [32.2, 43.3], 224): cuts at 24+ are deeper than the rows draw; PPL pitcher potential at 20-21 (< p10 22.5 % [20.1, 25.0], 706); vMLB pitcher growth at 20-21 (< p10 2.4 % [1.7, 3.1], 1,082) and 24-25 (> p90 19.5 %, 125); PPL hitter growth at 20-21 (< p10 14.9 %) with <= 19 (< p10 6.0 %, > p90 15.3 %).
- **Against the build before the package:** hitter growth tails go from about 30 / 35 % (vMLB) and 36 / 22 % (PPL) to 9-15 % (the closure-Beta step had no yearly spread, §3cc). Pitcher growth and potential are close to the before build (the package changed pitchers only through the gap cells); pitcher potential's > p90 improves in vMLB (13.8 -> 11.1) and < p10 worsens in PPL (12.0 -> 14.2).
- This V1 uses one-year draws from the as-of path tables; §3ss's `gap_coverage.py` reads the cells directly by age band, so the cell numbers differ slightly (PPL hitter growth matches: 10.4 / 12.0 here vs 10.5 / 11.9 there; vMLB hitter growth 9.3 / 15.3 here vs 14.0 / 14.1 there).

### Step 2: checkpoint scorecard (`gate4/scorecard.md`; old = `main` `f38bd0c` as-of run `scorecard/old`, new = `gate4asof`; §3a fielding caveat printed in the report)
**Established players, next-season WAR** (R² old -> new; bias new):

| league | H | SP | RP |
|---|---|---|---|
| vMLB | .298 -> .564 (+0.06) | .387 -> .455 (+0.02) | -.360 -> .136 (+0.19) |
| PPL | **.407 -> .304** (+0.51) | .490 -> .472 (-0.02) | -3.09 -> .102 (+0.04) |
| eMLB (ref) | .503 -> .573 | .372 -> .385 | -.738 -> .091 |

PPL hitters' miss sits in the 0.95-1.00 stat-confidence band (bias old -0.02, new +0.69, n 108): the PPL 1953 regulars' season-level WAR shift (§3tt, §3uu), from item 1.

**Prospects** (Spearman, FV old -> new; floor-only new; org):

| | vMLB hitters | vMLB pitchers | PPL hitters | PPL pitchers |
|---|---|---|---|---|
| tool grade change | .102 -> .090 (floor -.021) | .109 -> .095 (-.023) | n/a | n/a |
| share of gap closed | .071 -> .115 (.159) | .176 -> .118 (.203) | n/a | n/a |
| MLB arrival | .203 -> .228 (.250) | .276 -> .247 (.288) | .185 -> .223 (.241) | .229 -> .180 (.246) |

Surplus: vMLB hitters .087 / .083 / .248, pitchers .036 / .081 / .287; PPL arrival hitters .203, pitchers .187. PPL has no progress outcome (snapshot gap of 280 days). Floor-only leads FV on every arrival and gap-closed cell in both engines.

**Calibration** (new engine; P10 / P50 / P90 within ±10 points): vMLB hitters and every vMLB pitcher tool pass (largest miss 5.5); PPL has no progress window; eMLB (ref) movement 18.0 and control 19.6 fail.

**Hitter : pitcher surplus at equal FV** (org prospects; FV 40 / 45 / 50): vMLB old 1.41 / 1.28 / 1.20 -> new 0.76 / 0.85 / 0.83; PPL 0.40 / 0.86 / 1.05 -> 0.58 / 0.79 / 0.88; eMLB (ref) 0.59 / 0.85 / 1.10 -> 1.33 / 0.95 / 0.93. Pitcher share of prospect surplus vMLB 34.4 -> 24.7 % (MLB WAR share 41.8 %), PPL 22.7 -> 34.3 % (55.4 %).

**Pass rule (checkpoint only): FAIL.** (1) established R² within .02 of the old engine in every league and role: fails PPL hitters (-.103); PPL SP -.018 passes. (2) prospect rank correlation better or equal in vMLB and PPL: fails for pitchers in both (vMLB tool change -.014, gap closed -.058, arrival -.029; PPL arrival -.049) and vMLB hitters' tool grade change (-.012); hitters improve on gap closed and arrival in both leagues. The pitcher prospect deficit predates the package (the §3ss checkpoint on `hp5asof` showed the same .097 / .120 / .249). (3) calibration within ±10: passes in vMLB; PPL not measurable.

### Step 3: spot checks (`gate4/spot.md`, `golden-final`; "(before)" = `golden-ww-head`)
- **TB (vMLB team 57) top 10 hitter prospects**, FV / Upper tail / label: Rosner 55 / 60 / Low; Read 55 / 55 / Low; Mead 50 / 50 / Low; Vallejos 50 / 55 / High (Bust 9.2 %); Sabree 45 / 50 / Medium; Jobe, Sutton, Jones 45 / 45 / Low; Sweeney and Coronado 45 / 50 / Medium. **Pitchers**: Serrano 45 / 50 / Medium; Mendez 40 / 45 / Low (Bust 48 %); Bloom 40 / 45 / Medium (Bust 73 %); the rest FV 35-40 with Bust 89-100 %.
- **Named**: Curry 55 / 60 Medium, Star 13.5 %, $132.5M; Nance 55 / 60 Medium; Rosner 55 / 60 Low; Read 55 / 55 Low; Davis 55 / 55 Low; Mead 50 / 50 Low; Vallejos 50 / 55 High; Musser 40 / 40 Low; Teeple 50 / 60 High, Bust 16 %; Hall 60 / 75 Extreme (UT raw 73.0), Bust 1.0 %, Star 60.9 %; Cohen 60 / 70 Very High; Griffin (eMLB) 50 / 60 High, Bust 14.1 %.
- **Raw archetype** (age <= 18, current <= 35, potential >= 65): vMLB 14 (4 hitters, 10 pitchers; top Ledon / Potvin FV 50 Very High), PPL 104 (33 / 71; top Williams, Cohen, Hall FV 60), eMLB 24 (11 / 13). 
- **Item-1 established hitters** (largest peak_war moves `golden-ww-pre` -> `golden-ww-head`; final = item 1 for every one): vMLB bat-first corner bats fall (Espanoza 4.24 -> 1.79, Belmontes 4.24 -> 2.15, Hutto 2.95 -> 1.03 with surplus $125.3M -> $40.6M, Kyle Miller 4.40 -> 2.64); PPL moves both ways (O'Brien SS 1.90 -> 3.70, Quaintance SS 0.41 -> 2.04; Harper COF 3.53 -> 1.76). The eMLB table came out empty (the script's level filter did not match eMLB's rows; reference league, not rerun).

### Step 3: display check (`gate4/display.md`; snapshot `gate4/root/data` = sqlite backups of `golden-final`; the archive's app through Flask's test client, no server, no live data)
- **Player page**: FV, "Upper tail N" and "(Label risk)" shown for all 15 named players (vMLB Curry, Nance, Rosner, Read, Vallejos; PPL Teeple, Hall, Cohen, Williams, Crockett; eMLB Griffin, Sampayo, Park, Clark, Becerra) and equal to the stored row with the label recomputed independently from the bands. One computation path (`presentation.upside_risk` on the stored `fv_if_works` / `fv_continuous`).
- **Prospect lists (/league)**: FV, the UT grade and Bust % shown; the risk label is NOT shown in the row (only in the UT tooltip); the column header still reads "Bust / Risk".
- **Team farm page (/team/<org>/minors)**: FV and "N% bust" shown; no Upper tail and no label.
- **Draft board**: the pool payload carries the OLD stored `risk` (Curry "High" while his upside label is Medium; Nance "Medium"), and the board shows it: `league.html` writes `p.risk.charAt(0)` into the notes of every row (~line 2931) and keeps the ☠ "Extreme bust risk" flag for rows without Bust %. No Upper tail on the board. Draftees (Teeple, Hall, Cohen, Griffin, Curry, Nance) appear only there.
- **"If it works"**: on no rendered page and in no template or web script.
- **Remaining readers of the stored risk column** (source scan): `web/queries.py` (draft pool, prospect lists, farm), `web/player_queries.py` (valuation fallback), `web/offseason_queries.py` (7: spring prospects, Rule 5, FA targets), `web/api_routes.py` (draft sim), `web/templates/{league,offseason,player,_prospect_macros}.html` (fallbacks when Bust % is missing, plus the draft-board notes), `scripts/draft_board.py` (4) and `scripts/trade_calculator.py` (1).

### Decisions needed (Thomas)
1. **V1 rule failed on cells, not on the aggregates' direction.** Accept the gate with the listed cells as known (the large misses are hitter potential cuts at 24+ in vMLB and PPL pitcher potential at 20-21), or scope a fix for the 24+ hitter potential cuts first.
2. **Scorecard pass rule failed** on PPL hitters' established R² (item 1, §3tt) and pitcher prospect ranking in vMLB and PPL (predates the package). Record both as release blockers for Phase 5, or as accepted with cause.
3. **Displays still on the old risk column:** the draft board notes and pool payload, the prospect-list header and the farm page (no Upper tail / label). Fix in Phase 5's consumer audit, or before.

## 3zz. Graduation cliff and team-page performance (Session 122; commits `32f8816` (cliff), `f915a6e` (team page); reports `data/baselines/aging3nn/cliff_3zz.md`, `data/baselines/scorecard/jobs/perf_{before,after3}_<lg>.json`; copies of `golden-final` only)

### Step 0: cleanup
Removed `statsplusplus-wt-aging`, `-wt-archetype`, `-wt-proto` (clean; branches kept). **Not removed: `statsplusplus-wt-devpkg`**: it holds 37 uncommitted changes (the §3yy reference tree). Every one of them is byte-identical to the file at `153d85f` (checked file by file), so nothing in it is unique, but per the rule it is reported, not removed. `-wt-outcome-dist-phase5` and `-wt-outcome-distribution` untouched. New this round: `-wt-cliff` (`wip/grad-cliff`), `-wt-perf` (`wip/team-perf`), `-wt-perf0` (detached at `32f8816`, the before-code copy for the page comparison); their `data/` dirs hold only snapshot copies of `golden-final` (marked) and a `baselines` link.

### Step 1: graduation cliff
**The switch.** `player_value.compute_player_value`, Step 5: `has_development_room` required `sc > 0.1` (stat confidence; 0.1 = about 77 PA or 23 IP), together with a gap left, an age before the end of development, a start WAR >= 60 % of peak WAR, and no distribution point. Below the switch every control year uses `year_war = peak_war` (ramp and aging only). Above it, `year_war = lerp(peak_war, projected_war, (1 - sc) * min(1, gap / 20))`, where `projected_war` grows the player toward his ceiling by the league's closure on the same chain or spine as his peak: hitters without a distribution on the anchor chain at the grown composite (item 1), hitter distribution points from the distribution's floor WAR toward the point's WAR on the chain, established pitchers on the run spine (`pitcher_war.at(age)`); pitcher distribution points never (`point_war`). Both sides therefore already read one chain; only the weight stepped from 0 to `(1 - sc) * min(1, gap / 20)`. `peak_war` and FV do not read the switch.

**Measured on golden-final copies** (four in-memory runs per league, no store: old step, development on everywhere, off everywhere, the new ramp; the old step reproduces the stored rows, 0 differ in each league). The jump at a player = surplus(on) - surplus(off) at his own stat confidence.

| league | within ±0.05 of 0.1 (prospects / no FV) | non-zero jumps | largest jump | peak_war jump |
|---|---|---|---|---|
| vMLB | 61 / 18 | 6 prospects, all negative; 0 no-FV | -$2.15M (COF, 23, MLB, sc .126) | 0 |
| PPL | 51 / 7 | 3 prospects (<= $0.01M on PPL's scale); 0 no-FV | -$0.01M | 0 |
| eMLB (ref) | 85 / 20 | 5 prospects, all negative; 0 no-FV | -$1.79M (CF, 23, MLB, sc .116) | 0 |

The cliff is real but small and rare: most players near 0.1 fail another condition (no gap, start WAR under 60 % of peak, or a pitcher distribution point). The jump is negative: the projection starts the early years from the current WAR, below the peak. Binned tables by stat confidence in `cliff_3zz.md`.

**The change** (window stated before the run): the development weight is multiplied by `development_room_weight(sc)`: 0 up to `DEVELOPMENT_ROOM_SC_LO`, 1 from `DEVELOPMENT_ROOM_SC_HI`, linear between. No fitted constant: the window opens where stat confidence first registers (the existing minimum-signal sample, 50 PA / 15 IP: `(50/400)^1.4 = 0.054`) and closes the same distance above the switch (0.146, about 105 PA / 32 IP), so it is centred on the old switch and outside it the weight equals the old step.

**Rule result: PASS.**

| league | outside the window: rows differing (surplus, peak_war, surplus_yr1, FV, fv_c, year path) | in the window / moved | moved by more than its jump | FV or fv_c changed | peak_war changed | surplus total $M |
|---|---|---|---|---|---|---|
| vMLB | 0 of 14,029 | 70 / 4 | 0 | 0 | 0 | 49,863.9 -> 49,864.3 |
| PPL | 0 of 8,326 | 53 / 3 | 0 | 0 | 0 | 105.4 -> 105.4 |
| eMLB (ref) | 0 of 10,952 | 99 / 5 | 0 | 0 | 0 | 19,435.4 -> 19,435.6 |

Movers (head -> new, jump): vMLB 64221 COF $55.80M -> $56.27M (-2.15), 62947 C $48.17M -> $47.72M (-1.85), 45866 C $87.60M -> $88.05M (-1.24), 64460 COF $94.68M -> $94.70M (-0.76); PPL three at <= $0.01M; eMLB 49971 CF $57.14M -> $57.72M (-1.79), 47261 SS $47.83M -> $47.66M (-1.62) and three under $0.4M. FV is unchanged because the switch sits in the year path only (FV reads the distribution / ladder, not the path).

**Commit `32f8816`**: `DEVELOPMENT_ROOM_SC`, `_LO`, `_HI` (`constants.py`), `player_value.development_room_weight`; docs `evaluation_system_overview.md` (the developing-point paragraph), changelog, verified lines on the five owning living docs. Tests `tests/evaluation/test_graduation_cliff.py` (5): the window comes from the stat-confidence constants and is centred on 0.1; the weight is a monotone ramp equal to the old step outside the window; on a fixture whose old step moves surplus by $2.24M between 77 and 78 PA, no one-PA step across the window (51-110 PA) moves it by more than 5 % of that; outside the window surplus and the year path equal the old step's; inside, surplus lies between the two sides. Checks: full suite forward and reverse 1620 passed, 1 skipped; mypy clean; `check_docs --strict` clean; allow-list 0.

**Seen, not changed** (other steps in surplus near graduation, not the 0.1 switch): stat confidence itself enters at 50 PA (0 -> 0.054, so every stat-confidence lerp steps there; +$0.29M on the fixture), and the arbitration grade's integer rounding (`int(peak_war / 0.19 + 50)`) steps salaries (+$1.05M on the fixture at 113 PA).

### Step 2: team-page performance
**Profile** (Flask test client against the snapshot copies; `render_template` replaced by a capture of its context, so HTML is not timed; code `32f8816`). The 6.3 s in tasks.md predates arm G; at `32f8816` the median page was vMLB 7.99 s, PPL 15.07 s, eMLB 7.71 s. vMLB (team 57, cProfile): 95 % in `get_depth_chart` -> `_role_war_at` -> `service.evaluate` per re-priced pitcher -> `_pitcher_prospect_dist` -> `service.pitcher_path_tables` -> `pitcher_dist.gap_revision_tables`, which built every gap-band path table on every request (pitchers 10 start ages x 27 band combinations, hitters 10 x 3 for the outcome context: 300 tables, about 4.7 M cell draws) while the page reads a few. PPL also spent 4.4 s in `get_payroll_summary` and 4.6 s in `get_org_overview`: 866 `service.projected_arb_salary` calls, each re-reading the player's stored evaluation and (perpetual arbitration) his career WAR (two SUM queries on the `mlb_*` views).

**Fix: computation within the request** (not a per-refresh precompute in fv_calc): (1) `GapTables` builds each table on first read (`_LazyCombos`); a table depends only on its own start age and band combination (the path seeds are per age and year), so the values are identical by construction, every other per-player `evaluate` caller (spring page, player-page what-ifs, trade calculator) gains too, and there is no new table, schema or refresh step; the batch builds every table it reads once, as before. (2) `projected_arb_salary` reads each player's stored evaluation and career WAR once per evaluation context (`ctx.memo`; a web request gets a fresh context). The depth chart still re-prices each pitcher in its chart role.

**Budget.** R-E2 is written for fv_calc (<= 2x its runtime); applied to the team page: <= 2x `main`'s 1.0 s = **2.0 s**.

| league | teams | payloads differing | median page before -> after | max after | depth chart median before -> after |
|---|---|---|---|---|---|
| vMLB | 30 | 0 | 7.99 s -> 1.38 s | 1.75 s | 7.11 s -> 0.68 s |
| PPL | 16 | 0 | 15.07 s -> 1.71 s | 1.97 s | 7.70 s -> 0.93 s |
| eMLB | 34 | 0 | 7.71 s -> 1.40 s | 1.71 s | 6.97 s -> 0.80 s |

Every team page in all three leagues is under 2.0 s and its data payload (the full template context, canonical JSON) is byte-identical to `32f8816`'s. fv_calc on the eMLB copy: 22.5 s -> 21.5 s with identical `player_evaluation`, `player_value_path`, `player_outcome_points` and `arb_fit` rows. **Finding:** fv_calc is over its own R-E2 budget (15.2 s = 2x ~7.6 s) at `32f8816` already; added to the remaining Phase 4 list.

**Commit `f915a6e`**: `pitcher_dist._LazyCombos` / `GapTables` (now a read-only mapping), `service.projected_arb_salary` memo, `EvaluationContext.memo` comment; docs `evaluation_system_overview.md` (arm G paragraph), changelog, verified lines. Tests: `test_cross_path_consistency.py::test_a_pitcher_re_priced_in_his_own_role_equals_the_stored_path` (each pitcher prospect and established pitcher of the synthetic league re-priced through `service.evaluate` with his stored bucket reproduces the stored year path exactly); `test_gap_cells.py::test_tables_built_on_first_read_equal_tables_built_directly_in_any_order`; `test_projected_arb_salary.py`'s fake context gains `memo` (one test clears it where it swaps the stored row). Checks (on `wip/team-perf` and again on `f915a6e` after the cherry-pick onto the gate commit `647caba`): full suite forward and reverse 1622 passed, 1 skipped; mypy clean; `check_docs --strict` clean; allow-list 0. (`tools_reference.md` was not touched: the gate session was editing it.)

**Process note.** The cliff change sat uncommitted in the model worktree for about a minute (about 15:21) while the gate session's `gate4_coverage.py --engine final` started; it was reverted and re-landed as `32f8816` once the gate processes were idle. That script runs its engine from a clean `git archive` root (`PYTHONPATH=<root>/src`), not the worktree's files, and the ramp touches only year paths (not the development draws coverage reads), so §4a is unaffected. The perf commit was cherry-picked onto the gate's `647caba` (no shared files) and re-checked there.

### Remaining Phase 4
Phase 4 gate (run, §4a `647caba`; awaiting Thomas on its two decisions); fv_calc runtime over R-E2 (21.5 s eMLB vs 15.2 s); the upstream top-tail item; starter decline beyond the spine at 27+ (scoped later); the league-season term (model side; scoring side done §3uu). Graduation cliff and team-page performance DONE. Then Phase 5 (including the old risk column consumer audit).

## 4b. Season-level checkpoint scorecard; pitcher development review (Session 122; report only; code `bd3df8a` (model-branch HEAD), clean `git archive` in `data/baselines/gate4/root_b`, as-of build `scorecard/gate4basof` (`gate4_build.py` + `gate4_post.py`); old engine `main` `f38bd0c` (`scorecard/old`); scripts `scripts/research/gate4b_score.py`, `gate4b_pitchers.py` (new); reports `data/baselines/gate4/{scorecard_4b,pitchers_4b}.md`)

### Step 1: checkpoint scorecard with season-level scoring (`scorecard_4b.md`)
Every realized WAR in the established-player section x L(ref) / L(scored season) (STATUS 3uu; ref = the as-of state year - 1). Factors hitters / pitchers: vMLB 2034 0.972 / 0.973, PPL 1953 0.839 / 1.176, eMLB 2034 1.059 / 1.022 (the §3uu factors). Prospect, calibration and consistency sections are unchanged by the scoring and equal the §4a ones (the graduation-cliff and team-page commits since `153d85f` do not move them).

| league | role | n | R² old | R² new | new - old [90 %, paired bootstrap] | point within .02 |
|---|---|---|---|---|---|---|
| vMLB | H | 152 | .266 | .570 | +.305 [+.194, +.439] | yes |
| vMLB | SP | 69 | .393 | .458 | +.065 [+.001, +.118] | yes |
| vMLB | RP | 90 | -.401 | .141 | +.542 [+.188, +.963] | yes |
| PPL | H | 139 | .310 | .360 | **+.050 [-.066, +.176]** | yes |
| PPL | SP | 56 | .462 | .411 | **-.051 [-.096, -.004]** | **NO** |
| PPL | RP | 42 | -2.01 | .091 | +2.10 [+.534, +5.09] | yes |
| eMLB (ref) | H / SP / RP | 222 / 87 / 114 | .507 / .360 / -.684 | .554 / .374 / .090 | +.048 / +.014 / +.774 | yes |

- **PPL hitters pass** under season-level scoring (+.050; bias old -0.54, new +0.08; at stat confidence .95+ old -0.50, new +0.20).
- **PPL starters now fail** (-.051, CI [-.096, -.004] excludes 0; n 56): the pitcher factor (1.176) raises every PPL 1953 starter's realized WAR, and the new engine already projected them higher (bias old +0.22, new +0.55 at .95+). The R² point is under the .02 line and the CI includes -.02.
- **Pass rule (checkpoint): FAIL.** (1) established R²: fails PPL SP only; (2) prospect rank correlation: fails for pitchers in vMLB (tool-grade change -.014, gap closed -.058, arrival -.029) and PPL (arrival -.049), and vMLB hitters' tool-grade change (-.012); (3) calibration within ±10: passes in vMLB, PPL not measurable.

### Step 2: pitcher development review (`pitchers_4b.md`; org pitcher prospects)
**A. The deficit, by role (new bucket) and age** (Spearman of the ranking key, new - old):

| league | outcome | all | SP all | SP <= 21 | SP 22-25 | RP all | RP <= 21 | RP 22-25 |
|---|---|---|---|---|---|---|---|---|
| vMLB | gap closed | -.058 | -.018 | +.006 | **-.030** | +.014 | +.032 | -.003 |
| vMLB | tool-grade change | -.014 | +.005 | -.002 | **-.035** | +.005 | -.002 | -.020 |
| vMLB | arrival | -.029 | +.003 | -.000 | +.008 | +.004 | +.005 | +.013 |
| PPL | arrival | -.049 | +.018 | -.000 | +.049 | -.007 | +.001 | +.023 |

Within each role the new engine is within .02 of the old (or better) in every vMLB and PPL cell except vMLB SP 22-25 (gap closed -.030, tool-grade change -.035; n 230). The pooled deficit is a between-role effect: the new FV is role-aware (relievers grade lower) while the outcomes are role-blind, so pooling SP and RP lowers the pooled rank correlation without either role ranking worse. eMLB (ref) is worse within roles too (SP <= 21 gap closed -.042; RP -.053), see (c).

**B. Where the rank is lost** (pitchers <= 25, org; Spearman with gap closed / tool-grade change / arrival):

| step | vMLB | PPL (arrival) |
|---|---|---|
| old: ranking key | .172 / .112 / .270 | .233 |
| old: composite (floor) | .205 / -.013 / .294 | .252 |
| old: ceiling | .102 / .141 / .238 | .185 |
| new: ranking key | .114 / .093 / .248 | .198 |
| new: peak_war | .105 / .045 / .253 | .203 |
| new: spine at current (distribution floor) | .092 / -.027 / .261 | .230 |
| new: spine at potential (distribution ceiling) | .059 / .110 / .196 | .144 |
| new: development expectation E | .100 / -.042 / .078 | .020 |
| new: stored ceiling grade | .104 / .142 / .240 | .185 |

- The loss sits in the pitcher spine WAR, not the development step. The spine at current ratings ranks gap closed .092 against the composite's .205 (new composite as floor-only: .203), and the spine at potential .059 against the ceiling grade's .104. Arrival keeps most of its information (spine floor .261 vs composite .294). Pooled over roles; the spine is role-aware (RP WAR lower), so B carries the same between-role mix as A.
- E (the development expectation) carries little rank on its own (.100 / -.042 / .078) and is not where the old engine's rank came from either.

**(a) Gap dependence** (realized gap slope high - low tercile with 90 % CI, against the other league's cell slope, i.e. what a held-out league draws). The two leagues' gap dependence differs in many cells: vMLB stuff 20-22 growth +.089 [+.060, +.124] vs PPL's -.076; PPL movement 20-22 growth -.207 [-.277, -.139] vs vMLB's +.031; PPL revision slopes are 2-3x vMLB's at 17-22 (movement 17-19 -.851 vs -.260; stuff 20-22 -.398 vs -.177); vMLB control 23-26 growth -.180 / -.195 vs PPL's -.028 / -.014. The age-only rows (no gap term) sit near the middle tercile. Production blends the league's own cells at w = S / (S + 2) (vMLB .33, PPL .50), so a league's own dependence is already partly in.

**(b) vMLB SP 22-25 by tool and level** (FV new - old vs each tool's gap closed): stuff -.058 (FV new .054, old .112, floor-only .095), movement -.006, control +.010. By level the stuff loss is in Rookie (n 31, -.183), A (109, -.052) and AA (49, -.061); AAA -.032. Floor-only beats the new FV on stuff in every level. eMLB (ref): new below old in most SP / RP tool-level cells (SP AAA stuff -.103, RP AA movement -.096).

**(c) eMLB revision upper tail (reference):** realized annual raises above the tie 41.9 % (stuff) / 42.8 % (movement) / 49.5 % (control) of eMLB pitchers 17-25 in the window, against 12.9 / 9.8 / 10.4 % in the pooled prior's rows; P90 +.359 / +.442 / +.387 vs +.324 / .000 / +.194. eMLB re-grades potentials up far more often than vMLB and PPL develop (CCP boosts), which is why the new engine's eMLB pitcher ranking collapses (gap closed -.016); not read.

**(d) Per-league gap term** (held-out pinball, the league's own other half vs the other league's cells): own-half cells are better in 23 of 24 readings (vMLB 12 / 12; PPL 11 / 12, the miss is control revision on one half, .0750 vs .0748). The split is within the same seasons (players by id parity), so it supports a per-league term within a league's measured seasons, not across seasons.

**S. Hitter : pitcher surplus at equal FV** (vMLB org prospects; hitters / pitchers):

| | FV 40 | FV 45 | FV 50 |
|---|---|---|---|
| surplus $M, old | 16.0 / 11.3 (1.41) | 45.7 / 35.7 (1.28) | 76.4 / 63.8 (1.20) |
| surplus $M, new | 8.3 / 10.9 (0.76) | 30.3 / 35.8 (0.85) | 63.0 / 75.9 (0.83) |
| peak_war, old | 1.36 / 1.12 (1.21) | 2.20 / 1.70 (1.29) | 2.91 / 2.07 (1.41) |
| peak_war, new | 0.43 / 0.49 (0.88) | 1.15 / 1.12 (1.03) | 1.92 / 1.83 (1.05) |
| years of control (both engines) | 6.0 / 6.0 | 6.0 / 6.0 | 6.0 / 6.0 |
| new: effective peak years (path WAR / peak) | 6.44 / 5.17 | 4.62 / 4.99 | 4.60 / 5.23 |
| new: aging (last path rate / peak) | 1.25 / 0.91 | 0.90 / 0.87 | 0.90 / 0.95 |
| new: value $M | 23.0 / 25.6 | 50.4 / 55.1 | 83.4 / 92.9 |
| new: salary / above-minimum (arb) $M | 14.0 / 14.2; 10.0 / 10.2 | 16.6 / 17.2; 12.6 / 13.2 | 20.1 / 21.8; 16.1 / 17.8 |

- **The swing from 1.20-1.41 to 0.76-0.85 is peak WAR at equal FV.** The old engine gave hitters 21-41 % more peak WAR than pitchers of the same FV; the new engine gives the same peak WAR within ±5 % at FV 45-50 (each type's FV is read off its own WAR ladder).
- **The remaining ratio below 1 at FV 45-50 is years near peak:** pitchers' paths keep 5.0-5.2 effective peak years, hitters' 4.6 (hitter aging from the current age with the known double count, §3oo, and the hitter row engine's later arrival). Arbitration and years of control are nearly equal (arb 16.1 vs 17.8 $M at FV 50; 6 years each).
- **FV 40 hitters** have path WAR above their peak_war (effective 6.44 years, last-year rate 1.25 x peak): a hitter's stored peak_war at FV 40 (0.43) sits below the WAR his own path reaches by its last year; the FV-40 peak_war comes from the outcome distribution, the path from the mean development.

### Supported fixes (estimated, not built) and what would falsify them
1. **None for the pitcher development rows from the deficit.** Within each role, vMLB and PPL rank as well as the old engine (A); the pooled deficit is role mix. Falsified if a role-blind outcome is replaced by a role-aware one (for example next-season WAR per role IP for those who arrive) and the new engine still ranks worse within SP and RP.
2. **The spine at current / potential as a rank signal** loses against the composite in B. A candidate is ordering pitcher prospects within a role by the composite where the spine WAR ties (an ordering change, not a value change). Expected effect: vMLB pitcher gap-closed rho toward the floor-only .20. Not proposed: the spine is the value model and the composite is a grade; this needs Thomas's call. Falsified if the gap persists within role at matched spine WAR.
3. **A per-league gap term** is supported within seasons (d: 23 of 24). The production D1 blend already gives the own cells weight .33 / .50. A larger own weight is the candidate; expected effect: vMLB and PPL pitcher coverage tails toward 10 % in the cells where the two leagues' slopes differ (a). Falsified if a second measured season's cells, scored on that season, do not beat the pooled cells.
4. **vMLB SP 22-25 stuff** is the one within-role cell where the new FV ranks worse (-.058, Rookie through AA). No mechanism identified; floor-only leads everywhere there. Falsified as a model issue if the cell's n (230) under a second season shows no gap.
5. **Hitter : pitcher ratio**: the peak-WAR convergence is by construction (one ladder per type); the years-near-peak part is the hitter aging double count (§3oo), retired for this release with the measured additive curve kept for later. Expected effect of the later aging fix: hitters' effective peak years toward the pitchers'. Falsified if, after that fix, the ratio at FV 45-50 stays below 0.9.

### Decisions needed (Thomas)
1. **PPL SP R² under season-level scoring** (-.051, CI [-.096, -.004]): accept as the season-shift side effect (the pitcher factor 1.176 for PPL 1953), or treat it as a release blocker.
2. **The pitcher prospect deficit is role mix**: accept the within-role reading for the release gate (rule (2) then read within role), or keep the pooled rule.
3. **Fix candidates 2 and 3** (composite tie-break within role; larger own-league weight in the gap cells): scope either, or leave for after the release.

## 4c. Hitter potential at 24-26 and fv_calc runtime (Session 122; commit `9c09bea`; reports `data/baselines/aging3nn/pot2426_4c.md`, profiles `data/baselines/scorecard/jobs/fvcalc_profile_{head,3}.txt`; copies of `golden-final` and the gate's as-of copies `scorecard/gate4asof` only)

### Decisions recorded (Thomas, §4c)
- Gate V1 misses are recorded as known, except vMLB hitter potential at 24-26 (< p10 22.6 % / 37.8 %), which got the targeted check below.
- The PPL hitter R² drop in the §4a scorecard is a scoring gap: the scorecard did not use the §3uu season-level scoring. The gate session fixes the scorecard (§4b); the release rule is unchanged.
- The pitcher-prospect ranking deficit (predates the package; §3ss) is the open Phase 4 "pitcher development review" item and must be investigated before release (gate session, §4b). It is back on the remaining list.
- Display fixes (draft board risk letter and missing Upper tail, the prospect-list header "Bust / Risk", the farm page) go to the Phase 5 consumer audit, draft board first.
- fv_calc over its R-E2 budget (21.5 s vs 15.2 s, eMLB) is a Phase 4 item (Step 2 below).

### Step 0: cleanup
Removed `-wt-devpkg` (re-checked: its 37 changed files are byte-identical to `153d85f`), `-wt-cliff`, `-wt-perf`, `-wt-perf0` (no tracked changes; their ignored `data/` held only marked snapshot copies). Branches kept. New: `-wt-fvperf` (`wip/fvcalc-perf`).

### Step 1: hitter potential at 24-26 (`pot2426.py`, `pot_tail.py`, report `pot2426_4c.md`)
Shares per player-year of the bat gap. Observed = the league's own clean one-year cycles (the V1 population). Rows = what V1 draws: the as-of copy's hitter rows (leave-one-out prior, i.e. the other primary league's measurement; the as-of copies have no usable own cycle). Chain = the blended rates the yearly mean floor mirrors (growth floored at `max(0, g)`, revision at `min(0, r)`).

| league | age | n (players) | observed growth / revision | rows raw growth / revision | chain growth / revision | floor shift growth / revision | rows after the floor |
|---|---|---|---|---|---|---|---|
| vMLB | 23 | 823 (467) | +.143 / -.129 | +.113 / -.100 | +.116 / -.094 | +.003 / +.006 | +.116 / -.094 |
| vMLB | 24 | 642 (366) | +.037 / -.182 | +.045 / -.115 | +.049 / -.111 | +.004 / +.004 | +.049 / -.111 |
| vMLB | 25 | 540 (332) | -.043 / -.329 | -.018 / -.291 | -.011 / -.284 | +.019 / +.007 | +.000 / -.284 |
| vMLB | 26 | 369 (224) | -.052 / -.439 | -.019 / -.287 | -.016 / -.280 | +.019 / +.007 | +.000 / -.280 |
| PPL | 23 | 1248 (577) | +.120 / -.099 | +.124 / -.116 | +.128 / -.114 | +.004 / +.002 | +.128 / -.114 |
| PPL | 24 | 1028 (501) | +.037 / -.141 | +.037 / -.141 | +.041 / -.141 | +.004 / +.000 | +.041 / -.141 |
| PPL | 25 | 854 (409) | -.017 / -.308 | -.029 / -.311 | -.029 / -.311 | +.030 / +.000 | +.000 / -.311 |
| PPL | 26 | 608 (297) | -.013 / -.279 | -.048 / -.439 | -.049 / -.438 | +.057 / +.002 | +.000 / -.438 |

Held-out potential coverage (< p10 / > p90 %), with the committed floor ("head"), without any floor at 24-26 ("off"), and the candidate (no revision floor from `development_end_age`, 25 in both as-of chains; growth floor kept):

| cell | vMLB head | vMLB off | vMLB candidate | PPL head | PPL off | PPL candidate |
|---|---|---|---|---|---|---|
| age 24-25 | 22.6 / 9.0 | 22.5 / 11.0 | 22.5 / 11.0 | 10.1 / 11.6 | 9.3 / 11.8 | 10.1 / 11.6 |
| age 26 | 37.8 / 6.5 | 37.3 / 10.7 | 37.3 / 10.7 | 11.0 / 9.7 | 7.7 / 9.7 | 11.0 / 9.7 |
| age 24-26 | 26.2 / 8.4 | 26.1 / 10.9 | 26.1 / 10.9 | 10.3 / 11.1 | 8.9 / 11.3 | 10.3 / 11.1 |

**The floor is not the cause.** Its revision shift at 24-26 is +.004 to +.007 (vMLB) and 0 to +.002 (PPL); removing it moves vMLB's lower tail by at most half a point (it only re-centres the upper tail). The candidate therefore fails its rule (24-26 stays at 26.1 % below p10, and vMLB potential at 25 > p90 moves 9.4 -> 14.0, more than 2 points further from 10 %). Not committed; no FV run.

**What is the cause: vMLB's potential-reset tail.** Share of player-years whose potential is cut by at least 95 % of the gap in the year (potential reset to current):

| league | age | observed | held-out rows (other league) | own production rows (golden-final) |
|---|---|---|---|---|
| vMLB | 23 | 8.5 % | 1.6 % | 2.3 % |
| vMLB | 24 | 14.0 % | 3.9 % | 5.5 % |
| vMLB | 25 | 16.1 % | 6.2 % | 7.0 % |
| vMLB | 26 | 24.7 % | 9.4 % | 12.5 % |
| PPL | 24 | 7.1 % | 7.8 % | 5.5 % |
| PPL | 25 | 10.2 % | 9.4 % | 7.8 % |
| PPL | 26 | 11.2 % | 19.5 % | 13.3 % |

vMLB resets a hitter's potential to his current rating about twice as often as PPL from 24 on, and its mean cut is deeper (-.18 / -.33 / -.44 at 24 / 25 / 26 against the rows' -.12 / -.29 / -.29). The held-out test draws vMLB from PPL's measurement, which cannot carry that; vMLB's own production rows carry part of it (the D1 blend gives the own seasons only part of the weight: 5.5-12.5 % against 14-25 % observed). Stopped here as the brief directs. A fix would act on the rows' reset tail (per-league weight or a reset mass at 24+), not on the floor; it is a decision for Thomas.

### Step 2: fv_calc runtime
**Profile** (eMLB copy, code `bd3df8a`, cProfile; shares of the profiled run): building the gap-band path tables about 35 % (234 tables; 3.9 M calls of the cell-draw closure, each formatting a cell key string, counting the gap band and looking the key up); the outcome-point expectation about 30 % (8,144 prospects x 9 points of `compute_player_value`; the pricing itself, about 22 %, unchanged); `EmpiricalOutcomeDist.quantile` linear scans about 8 % (325,000 calls); the FV ladder rebuilt (with a dict-key sort per rung) 159,000 times, about 8 %; the closure tables rebuilt per prospect (16,288 calls), about 5 %.

**Fix (no output change).** (1) The gap-cell draws: each (age, rating, band) cell's values with the age's shift added are computed once per table set (the same `float(q) + shift` per value), the band found by bisection on the sorted edges (the old count for unsorted edges or a NaN gap), and the path loop's per-year lookups hoisted (`h if h > x else x` for `max(x, h)`, same ties). (2) `quantile` bisects the running weights (the same sequential sums; the scan is kept when a weight is negative). (3) `_ladder_points` is kept per its full key (league floor and the contents of the two ladder constants; bucket and weights are not read). (4) `calc_fv_from_dict` builds the league's two closure tables once per evaluation context (`ctx.memo`) and copies them per call.

**Budget** R-E2: fv_calc <= 2x ~7.6 s = **15.2 s** (eMLB). Timings interleaved on the same machine (the machine's speed varied by up to 1.7x over the session, so before and after were always run back to back):

| league | before (`bd3df8a`) | after (`9c09bea`) |
|---|---|---|
| eMLB | 22.7 s, 22.4 s, 22.6 s | 13.6 s, 13.9 s, 14.0 s |
| vMLB | 29.4 s | 16.4 s |
| PPL | 20.7 s | 11.3 s |

**Byte-identical:** every table of the league DB after fv_calc (22 tables, including `player_evaluation`, `player_value_path`, `player_outcome_points`, `arb_fit`, `dev_speed`) has 0 rows differing in each of the three leagues.

**Commit `9c09bea`** (cherry-picked onto the gate's `804a46e`, no shared files): `pitcher_dist.gap_revision_tables` draw, `development_paths.build_gap_path_table` loop, `models.outcome.EmpiricalOutcomeDist.quantile` / `_cumulative`, `surplus._ladder_points`, `fv.calc_fv_from_dict`; docs `evaluation_system_overview.md`, `system_overview.md` (fv_calc runtime), changelog, verified lines. Tests `tests/evaluation/test_fvcalc_perf_invariants.py` (3: the bisected quantile equals the running scan on random and equal weights at 220 quantiles; a negative weight falls back to the scan; the kept ladder equals a fresh build at four floors and follows a changed table). Checks: full suite forward and reverse 1625 passed, 1 skipped (on `wip/fvcalc-perf` and again on `9c09bea`); mypy clean; `check_docs --strict` clean; allow-list 0.

### Remaining Phase 4
Pitcher development review (gate session §4b, awaiting Thomas's three decisions); vMLB hitter potential reset tail at 24-26 (open, a decision to scope); the upstream top-tail item; starter decline beyond the spine at 27+ (scoped later); the league-season term (model side). fv_calc runtime DONE. Then Phase 5 (consumer audit: old stored risk column readers, draft board first, the prospect-list header, the farm page).

## 4d. Phase 5 consumer audit: map and plan (Session 122; read-only, no code changes; read from model-branch `6bb8b84` via a clean `git archive` in `data/baselines/phase5/root`; full map `data/baselines/phase5/consumer_map.md`)

Classes: (i) correct as is; (ii) rename / display change; (iii) logic change (stop reading the stored `risk` column, read the upside label or Bust %); (iv) before / after report needed. "Stored risk" = the legacy dev-confidence label still written by `evaluation_run.py` into `player_evaluation.risk`; "upside label" = `presentation.upside_risk(fv_if_works, fv_continuous)`, display only.

### Map (summary; file and line in the full map)
- **(iii) stored risk still shown or carried:** draft board notes (`league.html:2931`, every row, distribution prospects included) and the ☠ "Extreme" flag (`:2484`); the draft-pool payload (`queries.get_draft_pool:1214,1228`), `/api/draft-sim` (`api_routes.py:743`) and `scripts/draft_board.py` (`EXTREME` flag and risk column, `:63,88,136,267`); the waiver wire and the depth-chart prospect tags select `risk` with no Bust % / Upper tail (`queries.py:1680,1747`; `team_queries.py:2064`); `scripts/trade_calculator.py:144,169` (JSON `risk` key) and `scripts/prospect_value.py:60`; the `elif risk` fallbacks in `_prospect_macros.risk_tag`, `league.html:1104,1135`, `player_queries.py:803-852`, `offseason.html:125,173,494,636` and every prospect query that still selects `pf.risk` beside Bust %; the writer itself (`fv.py`, `constants.py:221-223`). `scripts/draft_board.py:60` flags Bust % for hitters only.
- **(ii) display:** the compact `risk_tag` (team, farm, minors pages) shows Bust % but no Upper tail and no label; prospect lists' header "Bust / Risk" and the label only in the UT tooltip; the draft board has no Upper tail column; `league.html:1068` tooltip "Pitchers show a risk letter"; `prospect_query.py` has no label column; steering `draft-agent.md` (formula still lists `risk_penalty`, red flag "Extreme risk — EXTREME", data-source row "risk label").
- **(i) correct:** player page (§4a); trade cards and `trade_queries`; `team_minor.html:39` notables (UT + label + Bust %); `prospect_value.py` / `contract_value.py` paths; trade tools' surplus; every FV / fv_continuous reader goes through the stored row or `prospect_rank_key`; `COMPOSITE_TO_WAR` has no valuation, web or CLI reader (calibrate writes it as report output); **dev_speed already buckets pitchers by `pitcher_role`** (`fv_calc._compute_dev_speed_pass` takes the evaluation bucket, `player_inputs.py:190`), so the tasks.md item is stale; `draft_value` already has no risk term, no Acc=L and no RP discount (R7, pitcher step 4); `draft_settings.risk_scale` is a dead key; no outcome-summary history or E8 feed exists in code.
- **(iv) before / after reports:** `draft_value`'s ceiling bonus `(true_ceiling - 55) x 0.2` and the SP `pot_ctrl < 45` -3 now sit on a ceiling-anchored FV and a spine that prices control (possible double counts; decision 1); `_rule5_target_score` normalizes FV over 40-65 (reliever upside ~0); `scripts/free_agents.py:67-78` uses surplus / $/WAR as a WAR proxy (iii as well); the FA market board and cart (AAV from peak_war; the cart's stored AAV), arbitration and extension recommendations, spring and team projection (calibration anchored on stored WAR); `history/prospects.json` FV history (farm-report deltas, risers / fallers, beat-reporter inputs) across the release boundary.

### Commit plan (each: its test, a before / after report on snapshot copies under `data/baselines/phase5/`, full suite both orders, mypy, `check_docs --strict`)
1. **Draft board** (first, as decided): pool payload sends the upside label instead of the stored risk; notes and flags from Bust % (pitchers included) and the label; ☠ only from Bust %; Upper tail column; `/api/draft-sim` and `scripts/draft_board.py` likewise; `draft-agent.md` updated. Test: no `risk` in the payload; label = `upside_risk` of the stored row. Report: top 50 per league (the `draft_value` order does not change unless decision 1).
2. **Prospect lists and team pages:** header "Bust"; Upper tail and label per decision 2; the `risk_tag` fallback shows the refresh note, not the old label. Test: no template reads `.risk` for a prospect with a distribution. Report: rendered rows for 5 named players per league.
3. **Waiver wire, depth chart, offseason panels, trade calculator, prospect_value:** select Bust % / Upper tail, drop the stored-risk fallbacks; the trade calculator JSON drops `risk` and documents `fv_if_works` as the Upper tail. Report: panel row diffs.
4. **`free_agents.py`** reads peak_war instead of surplus / $/WAR. Report: the `--min-war` selection before / after.
5. **Rule 5 upside** per decision 3. Report: vMLB board against Thomas's named targets (Kieffer, Fruin, Toole, Alaimo, Nitz, Steve Brown) and the cut candidates.
6. **Reports only unless a defect shows:** FA board and cart (AAV moves; the cart re-prices stored targets on load or marks them "priced under the previous model"), arbitration and extension recommendations, spring / team projection after recalibration.
7. **History version stamp:** a `MODEL_EPOCH` constant (bumped on every model change; this release = 1) plus the package version, stored as a new nullable `model_epoch` column on `player_evaluation` and on every `prospects.json` / `roster_notes.json` history entry. Deltas (farm report, risers / fallers, dev timelines) compare only entries of one epoch; across a boundary they print "model change (epoch a -> b)" instead of a move. Unstamped entries are epoch 0. Test: a cross-epoch delta is never shown as a move. Report: the current `prospects.json` read under the rule.
8. **Stop writing the stored risk label** (last, once no reader is left): the column stays for older DBs and is NULL for new rows. Test: a grep-style architecture test that no web / CLI reader selects `risk`.

## 4e. Gate decisions recorded; league-season term (model side) prototyped and rejected; Phase 4 closed (Session 122; prototype `wip/league-season` `2c20b95`, not on the model branch; reports `data/baselines/aging3nn/{ls_coverage,ls_effects,ls_guardrail,ls_star_head,ls_star_cand}.md`, `data/baselines/scorecard/jobs/season_spread.json`; copies `golden-ls`, `scorecard/ls4easof`)

### Decisions recorded (Thomas, §4e)
- **PPL SP established R²** (-.051 [-.096, -.004]) accepted: the CI includes -.02 (the item-1 standard). Cause: the 1953 league-season factor on PPL aces who were already under-projected (+0.55), linked to the held innings-quality item.
- **Release-gate rule (2) is read within role.** A rule correction: the outcomes are role-blind while FV values role on one absolute ladder; the bar is unchanged. Known miss: vMLB SP 22-25 (stuff, -.030 / -.035), rechecked with a second season.
- **Composite tie-break inside role rejected** (it reintroduces a second ratings -> value mapping beside the spine). **Own-league cell weight not changed; D1 stays.** The §4b (d) split-half result and the vMLB 24-26 potential reset tail (14-25 % vs PPL 7-11 %, §4c) are recorded as the evidence for revisiting D1; vMLB's own weight rises to .50 automatically with its second season.
- **Upstream top tail and starter decline beyond the spine** are re-measure items triggered by vMLB's second complete season (data-limited, not deferred for speed); moved to tasks.md "Later" with the trigger and the evidence pointers.

### Step 0
Removed `-wt-fvperf` (clean; its commit is `9c09bea` on the model branch). Branches kept. New: `-wt-lseason` (`wip/league-season`).

### Step 1: league-season term (model side)
**Between-season spread** (`season_spread.py`; the V1 population: clean one-year cycles, golden-final copies). Windows starting within 62 days of each other cover the same league-season (the copies hold one-month-apart duplicate windows), so they are merged per player. vMLB's two windows (2033-10 and 2033-11 starts) are **one season: df 0**. PPL's four windows are **two seasons** (1954-02/03 starts and 1954-11/12 starts): **df 1**. eMLB: no usable cycle. Between-season SD = sqrt(max(0, variance of the season means - their sampling variance)).

| PPL | age | season means growth (n) | between SD growth | season means revision | between SD revision |
|---|---|---|---|---|---|
| hitters | all | .067 / .083 (3,318 / 3,761) | .011 | -.083 / -.117 | .024 |
| hitters | <= 19 | .043 / .052 | .006 | -.042 / -.070 | .020 |
| hitters | 20-21 | .118 / .159 | .028 | -.062 / -.095 | .023 |
| hitters | 22-23 | .103 / .162 | .041 | -.078 / -.114 | .022 |
| hitters | 24-25 | .023 / .007 | 0 | -.207 / -.240 | .014 |
| hitters | 26 | .016 / -.040 (157 / 182) | .031 | -.214 / -.356 | .095 |
| pitchers | all | .060 / .091 (2,039 / 2,337) | .022 | -.058 / -.050 | .003 |
| pitchers | <= 19 | .029 / .044 | .010 | -.051 / -.052 | 0 |
| pitchers | 20-21 | .095 / .129 | .023 | -.046 / -.061 | 0 |
| pitchers | 22-23 | .103 / .177 | .051 | -.033 / -.007 | .011 |
| pitchers | 24-25 | .081 / .140 | .037 | -.156 / -.086 | .041 |
| pitchers | 26 | .066 / .078 (22 / 29) | 0 | -.326 / -.253 | 0 |

Hitter shares are of the bat gap per year; pitcher shares are the three tools' changes over the three gaps. The 1955 season develops faster than 1954 in PPL for both types, and hitters' potential is cut deeper. With df 1 the SD is a single difference; this is the §3uu season-level observation seen on the development side.

**Candidate** (prototype, `2c20b95`): one shared standard-normal draw per league-season and path (`development_paths.season_draws`: the 512 normal quantiles in a deterministic order per season, separate orders for growth and revision), times the age band's SD, added to every rating's growth and revision share in that year of the path. The draw depends only on the path and the season from now, so every player in a league-season moves together; the revision is raised to `g - 1` where needed. SDs: `SEASON_SPREAD_PRIOR` (the PPL table above, the only league with df > 0), D1-blended with a league's own stored spread when it has one (`service.season_spread`; no league has one now, so every league reads the prior). Zero spread is byte-identical (tests).

**Rule result: FAIL on (a); (b) and (c) pass. Not committed.**

(a) Held-out V1 coverage (`gate4_coverage.py --engine final`, as-of copies `gate4basof`, HEAD code vs candidate code; every cell as §4a): tail readings outside 6-14 % fall from **50 to 44**, but one tail moves more than 2 points further from 10 %: **PPL hitters, potential, age 26, > p90: 9.7 -> 5.6 %** (608 player-years, 297 players; the age-26 revision SD .095 is the largest of the table and comes from two seasons of 157 / 182 players). Other moves: PPL pitchers growth all < p10 13.8 -> 11.5; PPL hitters potential all > p90 13.5 -> 11.9; PPL pitchers potential 24-25 > p90 11.6 -> 8.9; vMLB hitters potential 26 < p10 37.8 -> 35.3; PPL hitters growth all < p10 10.4 -> 8.4.

(b) FV (golden-final -> golden-ls, same frozen data): **fv_continuous within ±0.5 for 100 % of prospects in every league and type**; the largest moves are +0.45 (PPL pitcher Chris Kelly), +0.38 (vMLB pitcher Shlomi Gallegos), +0.36 (eMLB pitcher Ismael Herrera). FV tier changes: vMLB 8 hitters / 3 pitchers, PPL 3 / 21, eMLB 5 / 17. By HEAD Bust % band, the means move by at most +.19 fv_continuous, +0.7 Upper tail, ±0.3 Star % and -1.6 Bust % (the 25-75 % bands lose a little Bust %, as a wider symmetric draw lifts more paths above the bust line). Prospect surplus: vMLB hitters $17,382.0M -> $17,450.9M, pitchers $3,379.4M -> $3,459.6M; PPL $42.6M -> $42.9M, $35.4M -> $36.1M. Named: Curry Star 13.5 -> 14.3 %; Nance, Rosner, Vallejos unchanged FV (Vallejos Bust 9.2 -> 10.4 %); Hall Star 60.9 -> 61.7 %, Bust 1.0 -> 1.4 %; Cohen Star 46.5 -> 46.1 %; Teeple unchanged; Griffin (eMLB) Star 8.6 -> 7.4 %. TB top 10: FV unchanged for all twenty; one risk label moves (Donovan Low -> Medium).

(c) Guardrail (scorecard section 2 under season-level scoring, `gate4b_score.py`, as-of `gate4basof` -> `ls4easof`): the largest drop of the new FV's rank correlation is vMLB -.002, PPL .000 (eMLB -.003); floor-only unchanged.

Star gate (`star_check_gate.py`, definition (ii), prospects vs T_sub at K = 3 / 4 / 5; golden-final -> golden-ls): vMLB hitters 0.00 / 0.00 / 0.01 (unchanged), starters 0.00 / 0.02 / 0.03 -> 0.00 / 0.02 / 0.04; PPL hitters 0.02 / 0.04 / 0.04 -> 0.02 / 0.04 / 0.05, starters 0.15 / 0.20 / 0.20 -> 0.16 / 0.20 / 0.20. `star_check_gate.py` called the closure-Beta `outcome_distribution` removed in `f092236`; it is ported to the production `hitter_outcome` (mean pinned to peak_war, as for young MLB starters) and committed with this STATUS.

**Reasons for rejection:** the pre-declared rule (a) fails on one cell; the spread is measured on one league with df 1 (vMLB has no second season), so no SD would be defensible without a choice that tunes toward coverage. Re-measure with a second independent vMLB season or a third PPL season (tasks.md "Later" (e)). Comparators: golden-final (code `d4e14c4`, FV-identical to the model branch HEAD; the graduation-cliff change moves only the surplus of about a dozen players) and `gate4basof` (code `bd3df8a`).

### Step 2: Phase 4 closed
tasks.md "Order after §4e" holds every Phase 4 item with its final status and pointer (done, rejected, data-limited with a trigger, moved to Phase 5 or to Later). Items on the original Phase 4 checklist that were never on an order block since §3yy (accuracy as a rate modifier, the performance modifier D8, hitter selection growth, the cross-year reversal D4, the R-I2 diagnostics held-out test) are moved to Later as not built in this release; the R-E5 invariant tests move to Phase 5.

**Phase 5 order:** (1) consumer audit first, from the gate session's §4d reader map (draft board first: risk letter and missing Upper tail; then the prospect-list "Bust / Risk" header, the farm page and the old stored risk column readers); (2) the release-gate scorecard on the final code, rule (2) within role; (3) docs; (4) history fold (the survivor-anchor refit); (5) release.

## 5b. The four deferred development modifiers (Session 122; research only, no production code; code = clean `git archive` of model-branch `440d41b` in `data/baselines/phase5_model/root`, data = the frozen leagues of `golden-final`; script `scripts/research/phase5_modifiers.py` (new); report `data/baselines/phase5_model/modifiers.md`)

### Standard (pre-declared, Thomas)
A modifier ships only if it improves held-out loss in BOTH directions (fit on vMLB score PPL, and the reverse; pinball over P10 / P50 / P90 of the realized next-cycle shares), the two leagues' estimates agree within their CIs, and it is bounded and explainable (monotone where baseball says it should be). eMLB has no usable year-apart cycle (reported, never read). Implemented as: base = cell quantiles by age band (17-19 / 20-22 / 23-24 / 25-26) x gap band (hitters the composite gap 6 / 16, pitchers the pooled mean-tool gap terciles 8.3 / 15.0); modifier = the same cells split by the covariate's band (terciles of the fitting league, categories as they are); cells under 40 players fall back. Effect = stratified gap-weighted mean difference within base cells, 90 % CI by player bootstrap (200). For a categorical covariate the pass is on the whole model (every comparison's CIs overlap, the ordering baseball implies holds in both leagues). Observations: the D3 measurement's one-year cycles, ages 17-26 (vMLB hitters 10,423 / 5,351 players, pitchers 9,035; PPL 13,929 / 3,992, pitchers 10,012).

### Item 1: hitter performance modifier (D8)
D8 residual = level-relative MiLB OPS (minus the PA-weighted OPS of the player's MiLB league-season, most-PA league of the season before the cycle, >= 150 PA) minus its least-squares fit on the current bat unit within the league-season, faded by PA / (PA + 300). n 2,900 vMLB / 2,736 PPL.

| coordinate | top - bottom tercile, vMLB [90 %] | PPL [90 %] | CIs overlap | monotone | held-out vMLB->PPL base / +mod | PPL->vMLB | result |
|---|---|---|---|---|---|---|---|
| growth | +.082 [+.049, +.115] | +.073 [+.050, +.099] | yes | yes | .0558 / .0556 | .0870 / .0868 | **PASS** |
| revision | +.061 [+.023, +.094] | +.086 [+.052, +.120] | yes | yes | .0792 / .0785 | .0998 / .1007 | fail (PPL->vMLB worse) |

- **Growth passes, by a small margin** (held-out loss -0.4 % and -0.2 %). Revision has the same direction and agreeing estimates but loses held out one way.
- **One-sidedness:** in vMLB the growth effect is one-sided (middle - bottom +.080, top - middle +.005: underperformers grow less, overperformers no more than average); in PPL it is symmetric (+.038 / +.035). Revision is symmetric in both (+.029 / +.030 vMLB, +.053 / +.036 PPL). The FV effect of a growth modifier would therefore be mostly downward in vMLB and both ways in PPL.

### Item 2: accuracy as a measured modifier (Acc is the current `latest_ratings` value: no history is stored, a proxy)

| type | coordinate | L - A, vMLB [90 %] | PPL [90 %] | H - A / VH - A (vMLB; PPL) | held-out vMLB->PPL / PPL->vMLB (base / +mod) | result |
|---|---|---|---|---|---|---|
| hitters | growth | -.007 [-.028, +.017] | -.012 [-.028, +.003] | +.034 / -.003; +.013 / +.026 | .0424 / .0430; .0614 / .0614 | fail (worse held out; VH CIs do not overlap) |
| hitters | revision | -.002 [-.029, +.024] | -.007 [-.023, +.012] | +.010 / +.007; +.005 / +.014 | .0519 / .0521; .0666 / .0666 | fail |
| pitchers | growth | -.008 [-.022, +.008] | -.036 [-.052, -.020] | +.063 / +.024; +.011 / +.027 | .0454 / .0457; .0449 / .0453 | fail (H CIs do not overlap; worse held out) |
| pitchers | revision | +.011 [-.017, +.038] | -.018 [-.036, +.002] | -.005 / +.002; -.019 / -.022 | .0607 / .0607; .0534 / .0537 | fail |

- **Mean:** Acc = L development is not measurably slower than Acc = A for hitters in either league, or for pitchers in vMLB; PPL pitchers -.036. Implied FV points (difference x years to 27 x mean gap of the Acc = L players): hitters -0.9 (vMLB) / -1.7 (PPL), pitchers -1.3 / -5.4, against the flat -5.
- **Spread** (P90 - P10 within age x gap band): Acc = L is NOT wider. Hitters vMLB L .348 / A .530 / H .653 / VH .493 growth; PPL .347 / .315 / .381 / .429. Pitchers L narrowest in both leagues (vMLB .172 vs A .221; PPL .167 vs .184). Observed changes are on the scouted ratings, which move less often for low-accuracy reports.
- **Reading:** the measured effect belongs in neither the mean nor the spread. The flat Acc = L -5 is about 3-5 times the measured mean effect except for PPL pitchers. (The -5 may still be justified as a penalty for the uncertainty of the current reading itself, which this test does not measure; that is a separate question from development.)

### Item 3: hitter selection growth (report only)
Gap-weighted mean growth share per year; rows = the mean of the rows a held-out league draws (leave-one-out prior, yearly mean floor).

| league | age band | qualifying (>= 150 MiLB PA): n / realized | not qualifying: n / realized | rows | qualifying - rows [90 %] | qualifying - not, within gap band [90 %] |
|---|---|---|---|---|---|---|
| vMLB | 17-19 | 293 / +.142 | 3,207 / +.041 | +.075 | +.068 [+.051, +.084] | +.095 [+.077, +.114] |
| vMLB | 20-22 | 1,324 / +.229 | 3,225 / +.164 | +.146 | +.083 [+.069, +.099] | +.058 [+.042, +.073] |
| vMLB | 23-24 | 806 / +.118 | 659 / +.094 | +.091 | +.026 [+.003, +.056] | +.033 [-.009, +.081] |
| vMLB | 25-26 | 477 / -.011 | 432 / -.036 | .000 | -.011 [-.046, +.021] | +.024 [-.020, +.069] |
| vMLB | all | 2,900 / +.175 | 7,523 / +.084 | +.111 | **+.064 [+.055, +.075]** | +.045 [+.028, +.058] |
| PPL | 17-19 | 440 / +.136 | 5,433 / +.039 | +.094 | +.042 [+.031, +.052] | +.099 [+.087, +.109] |
| PPL | 20-22 | 1,059 / +.172 | 3,259 / +.124 | +.177 | -.006 [-.017, +.008] | +.047 [+.030, +.064] |
| PPL | 23-24 | 827 / +.119 | 1,449 / +.084 | +.094 | +.026 [+.006, +.047] | +.037 [+.008, +.061] |
| PPL | 25-26 | 410 / +.014 | 1,052 / -.010 | .000 | +.014 [-.013, +.038] | +.027 [-.004, +.059] |
| PPL | all | 2,736 / +.139 | 11,193 / +.060 | +.122 | **+.017 [+.009, +.025]** | +.066 [+.052, +.077] |

- **Yes for hitters, as for pitchers:** hitters with a qualifying MiLB line grow +.045 / +.066 of the gap a year more than non-qualifiers in the same gap band (both leagues), and more than the drawn rows' mean (+.064 vMLB, +.017 PPL). The excess is largest at 17-22 and gone by 25-26. The vMLB size (.06-.08 at 17-22) is in the range found for pitchers (.07-.16).
- Playing time (Item 4) measures the same thing continuously and fails the standard (below), so the selection effect is real but its size differs by league.

### Item 4: R-I2 diagnostics (each alone and added to age + gap band)

| type | covariate | coordinate | effect vMLB / PPL (main comparison) | CIs overlap | ordering | held-out (added): vMLB->PPL / PPL->vMLB | alone | result |
|---|---|---|---|---|---|---|---|---|
| hitters | work ethic (current, proxy) | growth | L - N -.025 / -.016; H - N +.000 / +.002 | yes | yes (L < N <= H) | .0424 / .0429; .0614 / .0616 | not both | fail (worse held out) |
| hitters | work ethic | revision | L - N +.017 / -.004 | yes | no | .0519 / .0522; .0666 / .0667 | not both | fail |
| hitters | prior-season PA (none / <= median / above) | growth | above - none +.099 / +.063 | **no** | yes | .0428 / .0428; .0611 / .0607 | better both | fail (CIs) |
| hitters | prior-season PA | revision | above - none -.076 / -.054 | yes | no | .0525 / .0523; .0681 / .0684 | not both | fail |
| hitters | age-for-level (terciles) | growth | top - bottom +.006 / +.022 | yes | no | .0542 / .0537; .0802 / .0801 | better both | fail (not monotone) |
| hitters | age-for-level | revision | top - bottom -.093 / -.046 | yes | no | .0723 / .0717; .0849 / .0863 | not both | fail |
| pitchers | work ethic | growth | L - N -.032 / -.018; H - N +.013 / -.004 | yes | **no** (PPL H < N) | .0454 / .0451; .0449 / .0447 | better both | fail (ordering) |
| pitchers | work ethic | revision | L - N +.006 / -.020 | yes | no | .0607 / .0609; .0534 / .0536 | not both | fail |
| pitchers | prior-season IP | growth | above - none +.146 / +.051 | **no** | yes | .0448 / .0466; .0453 / .0454 | not both | fail |
| pitchers | prior-season IP | revision | above - none -.013 / -.023 | yes | no | .0596 / .0598; .0541 / .0549 | not both | fail |
| pitchers | age-for-level | growth | top - bottom +.074 / +.008 | yes | no | .0552 / .0541; .0612 / .0618 | not both | fail |
| pitchers | age-for-level | revision | top - bottom +.000 / -.037 | yes | no | .0672 / .0681; .0657 / .0658 | not both | fail |
| pitchers | injury proneness (`ratings_history.prone`) | both | vMLB only: PPL stores no proneness | - | - | - | - | not testable |

- Intelligence (reference) fails everywhere (ordering and held-out). The post-hoc "work ethic L vs not L" variant for pitchers (information only, not under the standard) does not improve PPL -> vMLB (.0449 / .0449).
- Work ethic L slows growth by about .02-.03 of the gap a year in both leagues for both types, but adding it does not improve held-out loss (hitters) or breaks ordering (pitchers): too small against the cell noise.

### Items that pass and their proposed form (not built)
- **D8 growth (hitters) only.** Form: for a hitter prospect whose before-season MiLB line has >= 150 PA, the next cycle's drawn growth shares are shifted by beta x clamp(z, -1, 1), z = the faded residual over its league-season SD, beta from the pooled tercile spread (about +/-.04 of the gap a year; vMLB +.082 and PPL +.073 top - bottom), applied to the first path year only (persistence is weak: growth rho +.12, §3ll), stored per league with D1 blending toward the pooled value. Revision unchanged (fails held out). Estimated FV effect: a .04 shift on a 15-point composite gap moves a prospect about 0.6 composite points, under 1 FV point; downward-weighted in vMLB (the effect is one-sided there). Falsified if a second season's cycles do not reproduce a positive top - bottom spread in both leagues or the held-out gain turns negative in either direction.

### Decisions needed (Thomas)
1. **D8 growth:** build it (the gain is real but small: held-out -0.4 % / -0.2 %; FV effect under 1 point, one-sided in vMLB), or record it as measured and not worth the complexity for this release.
2. **Acc = L -5:** the measured development effect is about -1 to -2 FV points (PPL pitchers -5) and the spread is not wider. Keep the flat -5 (as a penalty on the reliability of the current reading, which this does not test), reduce it to the measured size, or remove it.
3. **Selection growth for hitters:** real in both leagues at 17-22 (+.05 to +.10 of the gap a year over non-qualifiers) but with league-dependent size; the continuous playing-time term fails the CI agreement. Leave it (the rows already contain these players), or scope a qualifying-line term with its own D1 blend.

## 5a. Phase 5 consumer audit, commits 1-7 (Session 122; worked on `wip/phase5`, cherry-picked onto the model branch after the gate session's `bd93fa8`; reports on snapshot copies under `data/baselines/phase5/`)

### Decisions (Thomas, by the §5a brief)
- **`draft_value`:** the SP `pot_ctrl < 45` -3 and the `(true_ceiling - 55) x 0.2` ceiling bonus are removed (the spine prices control; FV is ceiling-anchored; upside preference belongs to the outcome-presentation risk-appetite toggle). `ctl<45` stays as a CLI flag only. The `upside` slider and `ceiling_weight` param are removed; the stored `upside` / `risk_tolerance` settings are read and ignored. `.kiro/steering/draft-agent.md` follows the code.
- **Prospect lists:** Upper tail and the upside risk label as columns; the Bust % column header is "Bust". Team, farm and minors compact rows: mockup only (below), Thomas decides.
- **Rule 5 upside:** FV normalised within role (SP, RP, hitters by evaluation bucket; mid-rank percentile), not Star %.
- **History:** MODEL_EPOCH as designed in §4d.
- **Cross-year reversal (D4):** DONE with the §3dd horizon evidence. The other four "not built" items are run by the gate session before release (§5b), not Later.

### Step 0
`-wt-lseason` removed (clean, no unique uncommitted work); branch `wip/league-season` kept.

### Commits (model branch hash / wip hash)
1. **`c56ebe7` / `7e25a28` Draft board.** Pool payload carries `upside` = `presentation.upside_risk(fv_if_works, fv_continuous)` and the Upper tail, no `risk` key; notes and the bust flag from Bust % for both types; Upper tail column; `/api/draft-sim` and `scripts/draft_board.py` likewise; `draft_value` change; steering. Report `c1/board_top50.md`: top 50 changed rank in vMLB 38/50 (mean move 3.4, 3 in / 3 out), PPL 43/50 (5.0, 4), eMLB 47/50 (11.2, 9); pick-list slots differ 39 / 40 / 43 of 50. Cause: high-ceiling players lose the bonus (Curry -4.2 points, Griffin -3.6, both still top of board); SP with control < 45 gain 3 (Palencia 29 -> 11, Gilman 44 -> 16).
2. **`e46417a` / `6d5d675` Prospect lists.** New "Risk" column (upside label) between UT and Bust; "Bust / Risk" -> "Bust"; `fvBadge` takes no risk; fallback "Run a refresh to compute odds". Depth-chart prospect query now selects bust_pct, fv_if_works, fv_continuous (every depth-chart prospect showed the refresh note before). Report `c2/lists.md`: rows carrying `risk` 982 / 1,102 / 862 -> 0 (e.g. Rosner stored High -> label Low; Vallejos Medium -> High); /league, /team, /team/minors, /offseason render 200 with no `class="risk-"`. Mockup `data/vmlb/tmp/phase5_compact_rows_mockup.html` (vMLB team 57, 14 prospects; A today, B FV · UT label · Bust on one line, C range chip).
3. **`c69d21f` / `be8bf74` Stored-risk readers.** Waiver wire notes show Bust %; team and minors payloads, player page (prospect = `fv is not None`; risk is null exactly when fv is null in all three leagues, 0 mismatches), offseason panels, trade calculator JSON (risk dropped, `fv_if_works` documented as the Upper tail) and `prospect_value` stop reading `risk`; grep test that no web or CLI reader selects it. Report `c3/panels.md`: only `risk` removed and fv_continuous / bust_pct added; no row added or removed; Rule 5 risk removed on 317 / 329 / 187 rows.
4. **`118a3fe` / `6c941e0` `free_agents.py`.** `--min-war` filters on stored `peak_war` (via `store.get_evaluations`) instead of surplus / $/WAR; WAR column. Report `c4/fa.md`: `--min-war 2.0` selection vMLB 31 -> 69, PPL 32 -> 94, eMLB 12 -> 52; the proxy kept cheap long contracts (dropped e.g. Dusty Lawson, surplus $70M, 1.92 WAR) and missed real WAR (adds Vladimir Guerrero Jr. 4.14, PPL David King 7.06).
5. **`747ff19` / `e442cf5` Rule 5 within role.** `_rule5_fv_within_role`; weights unchanged. Report `c5/rule5.md`, `c5/rule5_named.md`: on this snapshot none of the named targets is in the pool (on the 40-man or below the FV 45 gate). Scored as if eligible, rank of 126 before -> after: Kieffer 104 -> 72, Fruin 103 -> 19, Toole 117 -> 120, Alaimo 105 -> 45, Nitz 15 -> 17, Steve Brown (54049) 114 -> 86, Alex Mendoza (64604) 32 -> 24. Pool by role RP 4, SP 14, H 108. Strip: Bradley and Valles in, Fowler and Butz out. Cut candidates unchanged (Reynolds, Hudson, Neely, Caudle, Kerwin, Shackleton).
6. **`3e14f2c` / `ab3af7b` Reports, one defect.** The FA cart re-prices every target not marked `edited` from the row's current estimate on load (rejected: marking entries as priced under the previous model). Report `c6/offseason.md`, old model vs new on the same code: vMLB FA AAV median -$6.74M (Renteria $22.4M -> $10.1M), arbitration Moening $8.29M -> $5.66M and Kerwin $9.86M -> $7.30M with every recommendation unchanged, extensions 18 -> 15, spring wins 78.7 -> 79.8; PPL 10 arbitration recommendation changes (small salaries), spring 94.5 -> 95.4 (pitcher WAR 20.4 -> 25.3); eMLB AAV median -$1.95M, Rockwell -> Tender, Grimaldo projected $3.89M -> $13.00M, spring 91.0 -> 92.3.
7. **`7bcdee5` / `1e2ef8c` MODEL_EPOCH.** `constants.MODEL_EPOCH = 1`; nullable `player_evaluation.model_epoch` (migration, fv_calc stamps every row); `evaluation_store.stored_model_epoch`; pure rules in `evaluation/history.py` behind `evaluation.service`; the farm report stamps each `prospects.json` entry with the stored epoch and compares FV only within one epoch ("[model change (epoch 0 -> 1): FV history not comparable, review summary]" otherwise; the dead `prospect_card` delta too); the roster scaffold flags a `roster_notes.json` note from another epoch for a rewrite; guides updated. Tests `tests/test_model_epoch.py` (a cross-epoch delta is never a move; both scaffolds end to end). Report `c7/epoch.md`: the live `prospects.json` files (eMLB 25 players / 40 entries, PPL 20 / 20, vMLB none; all unstamped) show 22 (eMLB) and 14 (PPL) FV moves under the old rule, almost all falls of 5-20, and 0 under the new rule. fv_calc on the vMLB copy: 14,099 rows epoch 1, 0 value changes against the base code.
   - Found: the golden-final vMLB copy differs from a fresh run of the 440d41b code on 4 players' surplus (about ±$0.45M each, under 1 %; no FV, Bust or WAR change). Same with commit 7; golden-final was written by slightly different code or state.
   - **Not stamped:** `ratings_history` composites (the player page's development timeline and snapshot deltas). The two newest points straddle the model change: |composite delta| >= 3 (the riser flag) on eMLB 7.6 % of players vs 1.0 % under the old model, vMLB 13.1 % vs 7.3 %, PPL 10.4 % vs 1.4 % (`p5_hist_delta.py`).

### Checks
Every wip commit and the final model-branch HEAD, full suite forward and reversed, mypy, `check_docs --strict`, architecture allow-list (`data/baselines/scorecard/jobs/suite_*`): 1 `7e25a28` 1,626 passed; 2 `6d5d675` 1,629; 3 `be8bf74` 1,630; 4 `6c941e0` 1,632; 5 `e442cf5` 1,633; 6 `ab3af7b` 1,634; 7 `1e2ef8c` 1,639; model HEAD `7bcdee5` 1,639 (1 skipped each, both orders); mypy clean, check_docs 0, allow-list 0 on all. Commit 7's first version failed 2 tests in `tests/test_evaluation_service.py` (`SELECT *` now includes `model_epoch`); fixed in the commit (the stored row = `to_row() + (MODEL_EPOCH,)`) before the cherry-pick was final. The model-branch commits 1-6 differ from the wip ones only by the gate session's `bd93fa8` underneath (STATUS, a research script, two doc labels; the verified-label conflicts in `docs/README.md` and `tools_reference.md` merged to "5a: ...; 5b: ...").

### Decisions needed (Thomas)
1. Compact rows: variant A, B or C from the mockup (or none).
2. `ratings_history` across the epoch: (a) stamp `ratings_history` with `model_epoch` and suppress composite / ceiling / component deltas across epochs on the player page (tool deltas stay); (b) re-score every stored month on the current model at release; (c) accept and state it in the release notes.
3. Rule 5: the named targets are not in the pool on this snapshot; confirm the within-role ranking on the next pool (or name current pool players to check).
4. Commit 8 (stop writing the stored risk): after §5b's decisions.

## 5d. FV-scale outcome view: real-data display mockup (Session 122; display only, no app code; code = clean `git archive` of model-branch `6d7e9fc` in `data/baselines/phase5d/root`, data = `golden-final` read-only; generator `data/vmlb/tmp/fv_outcome_mockup.py` (untracked); mockups `data/vmlb/tmp/fv_outcome_mockup.html`, `data/ppl/tmp/fv_outcome_mockup.html`, numbers beside them in `fv_outcome_mockup.json`)

Each prospect's stored distribution is the one the app reads: hitters are rebuilt by `prospect_valuation._stored_hitter_inputs`, and pitchers come from `player_outcome_points`. Each bucket probability is the difference of `p_at_least` at its two edges. Bucket edges (peak WAR / season, FV ladder, the same in both leagues because the 40+ ladder does not read `war_floor`): below 40 < 0.50 (FV 40 itself, so this bucket is the stored Bust %); 40: 0.50-0.85; 45: 0.85-1.60; 50: 1.60-2.45; 55: 2.45-3.55; 60: 3.55-4.85; 65+ >= 4.85. Above 40 the edges are ladder midpoints. A strict midpoint edge for the lowest bucket (FV 37.5) would no longer equal Bust %. Markers: FV = stored `fv_continuous`; likely range = ladder grades of P25-P75; best case = P90 floored at FV (= Upper tail); the most likely bucket is the tallest bar. Layouts: (A) the chart replaces the Career Outcome panel; (B) it sits beside the app's own panel, rendered from the archive's `outcome_panel` macro. A wording toggle switches between plain and percentile labels. A compact range chip C appears per card and in a list table.

| league | player | type | <40 | 40 | 45 | 50 | 55 | 60 | 65+ | FV (fvc) | most likely | likely range | best case |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| vMLB | Curry | 2B | 0 | 0 | 2.7 | 15.4 | 47.9 | 31.6 | 2.3 | 55 (56.3) | 55 | 53.7-58.4 | 60.6 |
| vMLB | Nance | C | 2.7 | 2.7 | 10.0 | 31.2 | 40.4 | 12.3 | 0.6 | 55 (52.8) | 55 | 49.6-55.8 | 58.2 |
| vMLB | Rosner | CF | 0 | 0 | 0 | 8.2 | 78.1 | 13.7 | 0 | 55 (55.6) | 55 | 54.2-56.7 | 57.8 |
| vMLB | Read | SS | 0 | 0 | 0.2 | 20.3 | 76.6 | 2.9 | 0 | 55 (54.3) | 55 | 52.8-55.5 | 56.6 |
| vMLB | Davis (finished) | C | 0 | 0 | 0 | 0 | 100 | 0 | 0 | 55 (55.8) | 55 | 55.8 | 55.8 |
| vMLB | Mead (finished) | SS | 0 | 0 | 0 | 100 | 0 | 0 | 0 | 50 (49.3) | 50 | 49.3 | 49.3 |
| vMLB | Vallejos | 1B | 9.2 | 9.0 | 28.5 | 34.6 | 17.4 | 1.4 | 0 | 50 (48.1) | 50 | 44.2-51.6 | 54.9 |
| vMLB | Musser | C | 0 | 100 | 0 | 0 | 0 | 0 | 0 | 40 (41.6) | 40 | 41.6 | 41.6 |
| vMLB | Serrano (TB P #1) | SP | 0 | 0 | 78.1 | 21.9 | 0 | 0 | 0 | 45 (45.5) | 45 | 42.9-46.2 | 49.2 |
| vMLB | Mendez (TB P #2) | RP | 48.4 | 32.8 | 18.8 | 0 | 0 | 0 | 0 | 40 (40.3) | **<40** | 37.6-41.8 | 43.0 |
| vMLB | Bloom (TB P #3) | SP | 73.4 | 12.5 | 12.5 | 1.6 | 0 | 0 | 0 | 40 (38.5) | **<40** | 34.9-40.1 | 43.4 |
| vMLB | Moore (established C) | C | - | - | - | - | - | - | 100 | none (peak grade 63.0) | 65+ | - | - |
| PPL | Teeple | 2B | 16.0 | 8.2 | 17.4 | 18.9 | 20.5 | 15.6 | 3.3 | 50 (50.6) | **55** | 42.7-55.9 | 59.8 |
| PPL | Hall | SP | 1.6 | 1.6 | 6.2 | 7.8 | 12.5 | 18.8 | 51.6 | 60 (57.7) | **65+** | 55.5-69.2 | 72.9 |
| PPL | Cohen | SP | 7.8 | 6.2 | 7.8 | 10.9 | 12.5 | 15.6 | 39.1 | 60 (59.1) | **65+** | 48.1-66.4 | 71.3 |
| PPL | Coyle (raw draftee) | SP | 32.8 | 6.2 | 10.9 | 9.4 | 12.5 | 12.5 | 15.6 | 50 (51.5) | **<40** | 36.1-58.8 | 65.8 |
| PPL | Hubbard (raw draftee) | COF | 23.8 | 8.2 | 18.8 | 19.3 | 19.7 | 8.2 | 2.0 | 50 (48.2) | **<40** | 40.3-53.5 | 57.6 |

Consistency checks (bold = the most likely bucket differs from the rounded FV; each such card states it):
- **Sum = 1**: holds to 1e-6 for every player.
- **Hitters**: Bust %, Upper tail and FV match the stored values to their rounding.
- **Pitchers**: small mismatches, because the 64 stored points stand in for the full path distribution:
  - Bust % is off by 0.1-0.6 points (Mendez 48.4 vs 48.0, Bloom 73.4 vs 72.9, Hall 1.6 vs 1.0, Cohen 7.8 vs 7.6, Coyle 32.8 vs 33.2). The stored points come in 1/64 = 1.56 % steps, and the app's outcome panel substitutes the stored Bust % for the same reason.
  - Upper tail is off by at most 0.11.
  - The mean grade is off by at most 0.05.
- **Hall (Acc=L)**: the FV marker is the mean grade 62.7 minus the documented -5 accuracy penalty (57.7), so for an Acc=L player the marker sits 5 points below the distribution's own mean. His card says so.
- **Moore**: an established player has no stored or rebuilt distribution and no app panel. He is drawn as one bucket at his stored peak WAR, labelled "peak grade", with no checks.

Decisions needed:
- Layout A or B.
- Plain or percentile wording.
- The lowest bucket edge: FV 40, which equals Bust % (as built), or the 37.5 midpoint.
- How the Acc=L penalty shows: the marker at the penalized FV (as built) or at the mean, with the penalty noted.
- Pitcher buckets: read from the 64 stored points (with the Bust % offset), or rescaled to the stored Bust %.
- B shows two "most likely" readings side by side: the existing panel's middle-half WAR range and the new tallest bar. One needs renaming.
- The chip for list rows.

## 5f. Smooth, measured outcome distributions: talent residual prototype (Session 122; prototype `wip/smooth-outcomes` `1c56c3a` from model-branch `23ee9d7`, not on the model branch; HEAD = clean `git archive` of `23ee9d7` in `data/baselines/phase5f/root_head`; copies `golden-5fhead` / `golden-5fsmooth` (`build_golden.py`), as-of `scorecard/5fheadasof` / `5fsmoothasof` (`gate4_build.py` + `gate4_post.py`); reports `data/baselines/phase5f/{shape_head,shape_smooth,residual,tails_head,tails_smooth,compare,scorecard_head,scorecard_smooth}.md`; scripts `outcome_shape.py`, `residual_5f.py`, `tail_calib_5f.py`, `smooth_compare_5f.py` (on the wip branch))

### Step 1: diagnostics (HEAD, `golden-5fhead`; distinct values / largest single-value probability / P10-P90 width / largest drop on the outcome panel's 0.125-WAR grid)

| league | type | n | distinct, median | top mass >= .25 | P10-P90 width, median WAR | width < .25 WAR | panel step, p90 |
|---|---|---|---|---|---|---|---|
| vMLB | hitters | 5,663 | 503 of 512 | 16 % | 0.26 | 49 % | .115 |
| vMLB | pitchers | 5,165 | 57 of 64 | 18 % | 0.18 | 65 % | .047 |
| PPL | hitters | 4,017 | 510 | 11 % | 0.87 | 15 % | .156 |
| PPL | pitchers | 2,522 | 64 | 11 % | 0.64 | 17 % | .188 |
| eMLB (ref) | hitters / pitchers | 4,258 / 3,886 | 510 / 62 | 10 / 11 % | 0.76 / 0.36 | 16 / 34 % | .057 / .172 |

- **Where the jaggedness sits.** Hitters 17-22 are not clustered (vMLB median 503-506 distinct values of 512, top mass .014-.020). The spikes are the point masses: every gap 0-2 hitter (vMLB 858, PPL 410) and every 27+ prospect is one value, and vMLB hitters 25-26 have a median top mass of 1.0. Older pitchers are the other cluster: vMLB 25-26 have a median of 12 distinct values, with 81 % having top mass >= .25.
- **Named examples** (10 jagged and 10 cliffs per league in `shape_head.md`):
  - Jagged: Phil Lawson (SP 26, 7 values, panel step .78), Steve Brown (SP 24, 8 values, top .56), Eric Somodi (3B 26, 43 values, step .64); PPL Billy Bennett and Kevin Hula (SP 25, 6 values, step .75-.77).
  - Cliffs: Davis, Mead, Polizzi, Mysliwiec, Nakamura (one value, step 1.0).
  - Rosner and Read are not cliffs: width 1.1 / 1.0 WAR, step .13 / .14.

### Step 2: talent residual on the current code (`residual.md`; the §3z method; hitters per 600 PA vs the chain, pitchers' realized WAR scaled to the role's expected IP vs the stored spine `tool_war`; season noise removed; 400-draw player bootstrap)

| type | cell | vMLB | PPL | vMLB + PPL | eMLB (ref) |
|---|---|---|---|---|---|
| hitters | all (seasons / players) | **0.73** [0.58, 0.86] (838 / 416) | **0.70** [0.39, 0.92] (382 / 191) | **0.73** [0.60, 0.86] | 0.66 [0.43, 0.82] |
| hitters | age <= 25 / 26+ | 0.67 [0.43, 0.84] / 0.81 [0.50, 1.03] | 1.22 [0.62, 1.58] / 0.56 [0.00, 0.83] | 0.79 / 0.70 | 0.30 / 0.80 |
| hitters | stat conf < .95 / >= .95 | n 18 / 0.70 | n 2 / 0.71 | - / 0.71 | - / 0.66 |
| hitters | start MLB / not | 0.63 / n 161 single-season | 0.72 / n 71 | 0.67 / - | 0.65 / - |
| pitchers | all | **0.46** [0.34, 0.57] (923 / 487) | **0.48** [0.00, 0.69] (332 / 183) | **0.48** [0.37, 0.57] | 0.35 [0.13, 0.46] |
| pitchers | age <= 25 / 26+ | 0.43 / 0.36 | 0.49 / 0.40 | 0.49 / 0.39 | 0.00 / 0.36 |
| pitchers | start MLB / not | 0.47 / 0.59 [0.00, 0.85] | 0.46 / n 83 | 0.49 / 0.74 | 0.44 / 0.33 |
| pitchers | SP / RP | 0.60 [0.41, 0.76] / 0.42 [0.28, 0.52] | 0.78 [0.45, 1.02] / 0.23 [0.00, 0.40] | 0.69 / 0.38 | 0.59 / 0.21 |

- **Split rule** (a split only where its CIs exclude each other in both vMLB and PPL): none passes. SP/RP excludes in PPL only. The stat-confidence and not-MLB cells are too small: almost every qualified season is at stat confidence >= .95, and players who started outside MLB have mostly one season, so the season noise cannot be removed. Used: one pooled SD per type, **hitters 0.73, pitchers 0.48** WAR.
- The vMLB and PPL estimates agree (hitters .73 / .70, pitchers .46 / .48), and §3z's hitter numbers reproduce (.72 / .70).

### Step 3: prototype
- **Form.** Each path / point carries 32 equal-weight normal offsets: the mid-quantiles of N(0, 1), rescaled to variance exactly 1 (±2.20 at the ends). They are deterministic and `OutcomeDist`'s interface is unchanged. Equal raw values are merged into bins of 0.125 x SD at their weighted mean before the offsets, for speed; the mean is exact.
- **Order:** the offsets are added in unbent WAR, then the saturation bend, then the FV grade's replacement floor (`mean_war_floored(0)`).
  - Hitters: each path's bent WAR is unbent (the exact inverse of `saturate_war`), offset and re-bent.
  - Pitchers: the offset goes on the linear spine WAR, before the role's bend.
  - Why this order: the bend maps talent onto the WAR scale's limits, so offsetting after it could place points past the caps it enforces. The floor is part of the FV definition, so it applies last.
- **Point masses** (gap 0-2) become 32 points.
- **Stored pitcher points:** `OUTCOME_POINTS_N` 64 -> 256, so the stored points resolve the convolved distribution. vMLB DB +17 MB.
- **Pitcher Bust % / Star %** come from the full convolved distribution, as before.
- **Outcome panel:** the axis and the Star "--" test read the distribution's top value instead of the ceiling, since the residual reaches past the ceiling's WAR.
- **SD = 0** reproduces HEAD exactly, through the same code path as before.

**Diagnostics after** (`shape_smooth.md`):

| league | type | top mass >= .25 | width < .25 WAR | median width | panel step p90 |
|---|---|---|---|---|---|
| vMLB | hitters / pitchers | 16 -> 0 % / 18 -> 0 % | 49 -> 22 % / 65 -> 32 % | 0.26 -> 0.64 / 0.18 -> 0.36 | .115 -> .073 / .047 -> .059 |
| PPL | hitters / pitchers | 11 -> 0 % / 11 -> 0 % | 15 -> 2 % / 17 -> 3 % | 0.87 -> 1.34 / 0.64 -> 1.01 | .156 -> .084 / .188 -> .109 |
| eMLB (ref) | hitters / pitchers | 10 -> 0 % / 11 -> 0 % | 16 -> 2 % / 34 -> 14 % | 0.76 -> 1.26 / 0.36 -> 0.64 | .057 -> .049 / .172 -> .141 |

- **Named.** Davis, Mead and Polizzi go from 1 value (step 1.0) to 32 (step .06-.09); Lawson goes from 7 values (step .78) to 64 (step .11). Rosner's and Read's P10-P90 width roughly doubles: 1.1 -> 2.0 WAR.
- **Remaining steps.** A former point mass still shows 3.1 % steps (32 offsets). On the 0.125-WAR grid its largest step is about 9 %.

**Calibration of the spread** (`tails_*.md`; established players on the as-of copies, season-level scoring; the app builds no established distribution, so "before" is the point prediction and "after" is that point convolved exactly as the prototype convolves a point mass). Shares are < P10 / > P90, and the expectation is about 10 % each.

| league | role | n | before | after (talent SD) | per-season SD (reported only) |
|---|---|---|---|---|---|
| vMLB | H | 152 | 50.0 / 50.0 | 24.3 / 23.0 | 3.9 / 3.9 |
| vMLB | SP | 69 | 49.3 / 50.7 | 40.6 / 31.9 | 18.8 / 18.8 |
| vMLB | RP | 90 | 44.4 / 55.6 | 20.0 / 24.4 | 5.6 / 13.3 |
| PPL | H | 139 | 51.1 / 48.9 | 23.0 / 24.5 | 8.6 / 9.4 |
| PPL | SP | 56 | 50.0 / 50.0 | 41.1 / 42.9 | 32.1 / 35.7 |
| PPL | RP | 42 | 54.8 / 45.2 | 26.2 / 28.6 | 9.5 / 11.9 |
| eMLB (ref) | H / SP / RP | 222 / 87 / 114 | 44.6 / 55.4; 41.4 / 58.6; 43.0 / 57.0 | 29.3 / 31.1; 24.1 / 46.0; 21.9 / 34.2 | 14.9 / 20.3; 11.5 / 36.8; 9.6 / 10.5 |

The talent residual excludes season noise by definition (§3z), while a realized season includes it. A talent-only spread therefore leaves 20-43 % in each tail. The last column uses the measured per-season SD (hitters 1.51, pitchers 1.01: talent plus season noise). It is reported, not fitted, and not part of the prototype. Starters miss even with it (18-36 %), because the starter next-season prediction error is larger than the residual's per-season spread.

**V1 rating coverage:** `gate4_coverage.py --engine final` gives byte-identical JSON on `5fheadasof` and `5fsmoothasof`. The residual is on WAR only.

**FV and the other columns** (`compare.md`):

| league | graded | FV grade changed | mean fvc change | moved down | surplus, prospects $M |
|---|---|---|---|---|---|
| vMLB | 10,828 | 259 (all up) | +0.18 | 36, largest -0.19 | 25,282.6 -> 27,904.5 (+10.4 %) |
| PPL | 6,539 | 318 (317 up) | +0.34 | 12, largest -0.10 | 85.1 -> 91.4 (+7.4 %) |
| eMLB (ref) | 8,144 | 248 (all up) | +0.25 | 8, largest -0.11 | 10,695.7 -> 12,702.0 (+18.8 %) |

| vMLB, by HEAD Bust band | n | mean fvc | floor-only | bend | Bust % | Star % | Upper tail |
|---|---|---|---|---|---|---|---|
| 0 % | 273 | +0.27 | +0.23 | +0.04 | +21.4 | +0.2 | +4.6 |
| 0-10 % | 83 | +0.19 | +0.13 | +0.06 | +10.3 | +0.2 | +2.8 |
| 10-30 % | 116 | +0.36 | +0.40 | -0.04 | +9.3 | +0.3 | +2.3 |
| 30-60 % | 262 | +0.48 | +0.64 | -0.16 | +1.1 | +0.1 | +2.0 |
| 60+ % | 10,094 | +0.17 | +0.47 | -0.30 | -1.7 | 0.0 | +0.5 |

(PPL has the same shape: Bust band 0 % Bust +13.5, 60+ % fvc +0.35, floor-only +0.85, bend -0.50.)

- **Largest moves:** the FV-35 depth players at the bottom of the ladder, e.g. vMLB Chris Jordan 35.0 -> 37.1 (floor-only +2.87, bend -0.81), with Bust % 100 -> 84 and Upper tail 35 -> 41.
- **Named** (fvc / Bust % / Star % / Upper tail / surplus $M):
  - Curry 56.3 -> 56.1, 0 -> 0.4, 13.5 -> 17.8, 60.6 -> 61.2, 132.5 -> 131.0
  - Nance 52.8 -> 52.8, 2.7 -> 4.4, 4.3 -> 6.6, 58.2 -> 59.1
  - Davis 55.8 -> 55.7, 0 -> 0, 0 -> 3.1, 55.8 -> 58.8, 128.6 -> 126.6
  - Mead 49.3 -> 49.3, 0 -> 3.1, UT 49.3 -> 54.4
  - Rosner 55.6 -> 55.5, Star 0 -> 6.3, UT 57.8 -> 59.3
  - Vallejos 48.1 -> 48.2, Bust 9.2 -> 14.6
  - Musser 41.6 -> 42.0, Bust 0 -> 34.4
  - TB hitters Jobe / Sutton / Jones / Bulger: Bust 0 -> 9-16 %, UT +5.5
  - TB pitchers Serrano 45.5 -> 45.6 (Bust 0 -> 5.6), Mendez 40.3 -> 40.6, Bloom 38.5 -> 38.9, Calhoun Bust 92 -> 73
  - Teeple 50.6 -> 50.7 (Bust 16.0 -> 18.9); Hall 57.7 -> 57.7; Cohen 59.1 -> 59.1; Griffin (eMLB) 50.9 -> 51.0

**Guardrail** (scorecard section 2, FV Spearman, `5fheadasof` -> `5fsmoothasof`; floor-only unchanged):
- vMLB org hitters: tool change .090 -> .089, gap closed .115 -> .119, arrival .228 -> .230.
- vMLB org pitchers: .095 -> .110, .118 -> .143, .247 -> .257.
- vMLB amateur hitters: .041 -> .040, -.026 -> -.028.
- PPL arrival: hitters .223 -> .224, pitchers .180 -> .191.
- Largest FV drop: .002. The surplus Spearman for vMLB org hitters drops .087 -> .067 (tool change) and .083 -> .064 (gap closed).

### Rule (pre-declared): FAIL on (a) and (c)

| part | result |
|---|---|
| (a) established next-season P10 / P90 tails each 6-14 % in vMLB and PPL, H and P | **FAIL**: 20-43 % per tail with the talent SD. The rule scores a talent spread against realized seasons, which include season noise. |
| (b) V1 rating coverage unchanged | pass (identical JSON) |
| (c) FV moves explained by the replacement floor only | **FAIL as worded**: the bend adds to the floor effect. 226 vMLB / 310 PPL players exceed the floor-only move by > 0.05. The largest excess is +0.21 (vMLB Eddie Butz) / +0.19 (PPL Rob Meek). The largest bend term is -1.26 (vMLB Lamers) / -1.20 (PPL Peacock), which moves the player less than the floor-only move. |
| (d) guardrail rank correlation drop <= .02 | pass on FV (largest drop .002); surplus Spearman drops by up to .020 |

### Wording correction (Thomas, for the re-rendered mockups)
"Best case" is wrong for P90, since 1 in 10 outcomes exceed it. The plain labels are:
- **Upside** (P90 = stored Upper tail): "1 in 10 chance he reaches this grade or better".
- **Likely range** (P25-P75): "Half of his outcomes fall in this range".
- **Most likely grade**: the tallest bar. The Career Outcome panel keeps its "most likely range".
- **FV**: "His expected grade, counting the chance he doesn't make it".

The plain variant uses no percentile, mean or sigma words. Chip C's tooltip uses the same labels. These labels are applied in `data/vmlb/tmp/fv_outcome_mockup_smooth.html` and `data/ppl/tmp/fv_outcome_mockup_smooth.html`: layout B, plain wording, now vs smoothed per player, with the app's Career Outcome panel rendered from the same data. The generator is `data/vmlb/tmp/fv_outcome_mockup_smooth.py`. Consistency on the smoothed side: buckets sum to 1, and Bust % / Upper tail / FV match the stored values within 0.1 (pitchers, 256 points) or exactly (hitters).

### Decisions needed (Thomas)
1. **Rule (a):** score established players against a predictive spread (talent plus season noise, measured: hitters 1.51, pitchers 1.01) instead of the talent spread, or keep the talent spread and re-declare (a). Starters fail either way.
2. **Rule (c):** whether a bend term (net -0.30 / -0.50 at Bust 60+, up to +0.21 for no-bust players) is acceptable, or the offsets should be applied after the bend (floor-only by construction, but points can then pass the caps).
3. **Display effects:** finished and no-bust players gain Bust % (vMLB band 0 %: +21 points; Musser 0 -> 34 %, Bobby Jones 0 -> 16 %), and prospect surplus rises +7-19 %. Accept these as the honest consequence of the residual, or apply it to the display distribution only.
4. Eye test of the two mockups.

## 5c. Decisions after §5a / §5b / §5d; Acc=L prototype; timeline epoch; stored risk retired (Session 122; worked on `wip/phase5c`, cherry-picked onto the model branch after the gate session's `35dd2f8`; reports under `data/baselines/phase5/`)

### Decisions (Thomas, by the §5c brief)
- **D8 growth modifier:** recorded as measured (passes by .0002 both ways), NOT built: negligible gain, and it would put MiLB stats into FV's development path (FV is a pure ratings projection). The revision half fails.
- **Selection growth** (hitters with a >= 150 PA MiLB line grow +.045 / +.066 of gap more): recorded, NOT built: a qualifying line is partly the outcome (promotion and playing time), as §3jj treated promotion speed.
- **Accuracy, work ethic, prior playing time, age-for-level:** closed as measured (fail).
- **Acc=L -5 FV penalty:** REMOVE (no measured effect on development mean or spread, either type, held out both ways). Gated: Step 1 prototype below waits for Thomas's eye test before the commit.
- **Player-page development timeline:** option (a): `ratings_history.model_epoch`; composite moves hidden across an epoch boundary; tool moves stay; unstamped = epoch 0.
- **Golden-final vs fresh-run surplus on 4 vMLB players (§5a):** the graduation-cliff commit `32f8816` landed after golden-final was built.
- **Display:** compact rows use chip C (range chip); the player page gets the FV-bucket chart in layout B (beside the Career Outcome panel), plain wording ("FV", "likely range", "best case", "most likely grade"; the panel keeps "most likely range"); bucket edges as §5d (FV 40 itself the lowest edge); an established player with no distribution shows one bar labelled "current grade". The build waits for the gate session's smoothing round (§5f).

### Step 1: Acc=L -5 removed (prototype, NOT committed)
Code: `fv.fv_penalty` without the accuracy term (one line; patch `data/baselines/phase5/accl_prototype.patch`, code root `data/baselines/p5c-accl-root`). That one function feeds FV and, through `_fv_penalty`, the surplus WAR shift (`penalty_war` / `pitcher_penalty_war`); the weak-platoon -5 and its shift are unchanged. Data: real pipeline on copies of `baseline-s112/frozen` at 23ee9d7 (`build_golden.py`, tag `p5c-head`), then one `fv_calc` with the prototype (`p5c-accl`). Calibrate and the engine do not read the penalty. Report `data/baselines/phase5/accl_eye_test.md`.

| | vMLB | PPL | eMLB |
|---|---|---|---|
| Non-Acc=L rows differing (evaluation, value path, outcome points) | 0 / 0 / 0 of 13,604 | 0 / 0 / 0 of 7,270 | 0 / 0 / 0 of 9,839 |
| Acc=L prospects (hitters / pitchers) | 433 (354 / 79) | 1,043 (705 / 338) | 1,087 (620 / 467) |
| Mean FV change | +5.00 (every one) | +5.00 | +5.00 |
| FV 50+ hitters / pitchers | 89 -> 90 / 11 -> 11 | 67 -> 84 / 87 -> 105 | 13 -> 13 / 13 -> 14 |
| FV 55+ hitters / pitchers | 16 -> 16 / 3 -> 3 | 6 -> 7 / 21 -> 26 | 6 -> 6 / 3 -> 3 |
| FV 60+ hitters / pitchers | 1 -> 1 / 0 -> 0 | 1 -> 1 / 4 -> 5 | 1 -> 1 / 0 -> 0 |
| Prospect surplus, hitters | +$155.3M (+0.8 %) | +$4.8M (+11.4 %, base $43M) | +$228.0M (+4.5 %) |
| Prospect surplus, pitchers | +$7.5M (+0.2 %) | +$3.0M (+8.3 %, base $36M) | +$198.5M (+3.8 %) |
| Upside label changes (Upper tail - continuous FV narrows by 5) | 54 | 690 | 463 |

- Bust % never carried the penalty (it is read from the distribution) and does not change; at HEAD an Acc=L player's FV sat 5 below his own distribution (the §5d Hall note). After the change FV, Bust % and the outcome chart agree.
- Named list: all 12 TB / §5d vMLB players (Curry, Nance, Rosner, Read, Davis, Mead, Vallejos, Musser, Serrano, Mendez, Bloom, Moore) are Acc H / VH: no change. PPL Hall (Acc=L) 60 -> 65 (continuous 57.7 -> 62.7; label Extreme -> Very High; Bust 1.0 % unchanged). Teeple, Cohen, Coyle, Hubbard (Acc A): no change.
- Largest grade crossings: vMLB Rob Howard (C, 23, AAA) 45 -> 50, surplus $47.7M -> $81.8M; PPL Dana Ernst (SP, 21, draft) 55 -> 60, six PPL draft-pool arms 50 -> 55; eMLB Jeff Janiak (SP, 17, draft) 45 -> 50. Most Acc=L prospects are draft-pool and low-level players (PPL's and eMLB's draft pools are mostly Acc=L).

### Step 2 commits (model branch / wip)
- **a. `e8b4a5e` / `e90ef03` Timeline epoch.** Nullable `ratings_history.model_epoch` (migration); the engine stamps the row whose composite / ceiling / components it rewrites. `compute_snapshot_deltas` returns zero composite / ceiling / component deltas, no riser or reduced-ceiling flag and `model_change = (a, b)` across an epoch (tool deltas stay). The player page's development table and chart show Comp / Ceil only for the newest point's epoch, with a note counting the hidden updates; tools show for every update. Tests `tests/test_timeline_epoch.py` (no composite riser across epochs 0 -> 1; page timeline hides the earlier-epoch composites; the engine stamps the row it rewrites; text columns).
  - **Defect found and fixed in the same commit:** `compute_snapshot_deltas` subtracted every shared column, including the text `prone` column, and raised; the page swallowed the error and showed no development deltas at all. vMLB stores `prone` on every row, so every vMLB player page showed neither the "since last update" line nor tool changes. Text columns are now skipped.
  - **Riser-flag share** (`data/baselines/phase5/c5c/riser.md`; flag = |composite| or |ceiling| change >= 3 between the two newest points; before = the 23ee9d7 pipeline on the frozen leagues, i.e. the release refresh on old-model history; after = the same with this commit):

| League | players | page before | rule before (without the prone defect) | after | hidden (model change) |
|---|---|---|---|---|---|
| eMLB | 16,734 | 3,134 (18.7 %) | 3,134 (18.7 %) | 74 (0.4 %) | 3,060 |
| vMLB | 17,194 | 0 (prone defect: no deltas shown) | 3,061 (17.8 %) | 760 (4.4 %) | 2,301 |
| PPL | 12,104 | 1,868 (15.4 %) | 1,868 (15.4 %) | 106 (0.9 %) | 1,762 |

    The flags left are pairs of two unstamped old-model points of players the engine no longer evaluates (newest point 2033 / 2034; 736 vMLB players last seen 2033-10-04): both on one model, so the rule keeps them.
  - **Not covered:** `dev_speed` (fv_calc) reads composite / offensive-grade history over its window across epochs. Its labels are z-scored against peers, so a model-wide shift mostly cancels: against the frozen old-model tables, 403 of 6,070 (vMLB), 238 of 3,708 (PPL) and 414 of 6,080 (eMLB) labels change on the release refresh, a mix of the model change and the code since then.
- **b. `a0224a1` / `e985d7b` Commit 8: the stored risk label is no longer written.** `player_evaluation.risk` stays as a column (an older database still opens), NULL for every new row. The no-reader grep test now covers every top-level `scripts/*.py`, `src/statsplusplus/{cli,web,draft}` and the web layer and templates, plus a fixture test that `fv_calc` writes no risk. Check (`data/baselines/phase5/c5c/commit8.md`, `fv_calc` on copies of `p5c-2a`): risk stored 10,828 / 6,539 / 8,144 -> 0 rows (vMLB / PPL / eMLB); every other column identical on every row.

### Checks
Full suite forward and reversed, mypy, `check_docs --strict`, architecture allow-list: `e90ef03` 1,643 passed; `e985d7b` 1,644; model-branch HEAD `a0224a1`: 1,644 passed, 1 skipped, both orders. mypy clean, check_docs 0, allow-list 0.

### Decisions needed (Thomas)
1. Acc=L removal: eye test of `data/baselines/phase5/accl_eye_test.md`; on approval it ships as one commit (the prototype line plus the docstring, tests and docs).
2. `dev_speed` across the epoch boundary: accept (z-scored, about 7 % of labels move on the release refresh) or restrict its window to one epoch (dev speed would then be unavailable for everyone until three same-epoch snapshots over 150 days exist).

## 5g. Mockup fixes, rule (a) with season noise, surplus decomposition, accuracy as spread (Session 122; report only; code = `wip/smooth-outcomes` `de20aad` (prototype `1c56c3a` + research scripts `tail_calib_5g.py`, `surplus_decomp_5f.py`, `acc_spread_5g.py`), data = `golden-5fhead` / `golden-5fsmooth` and `scorecard/5fheadasof` / `5fsmoothasof` read-only; reports `data/baselines/phase5f/{tails5g_head,tails5g_smooth,surplus_decomp,acc_spread,residual_5g}.md`)

### Findings from the §5f review (recorded)
- **Career Outcome panel label.** The highlighted rows are correct on every card: cumulative about 75 % -> about 25 %, the middle half. The label "Most likely" is wrong for a middle-half range.
- **FV-bucket "likely range" bar misleads.** The grey bar lays the P25-P75 grade linearly across 5-point buckets, so the bars under it hold far more than half. Curry's range 53.7-58.4 sits under 55 (48 %) and 60 (32 %).
- **Rule (a) as run in §5f** compared a talent distribution with realized seasons, which include season noise. The correct test adds season noise to the prediction for scoring only; the stored distribution stays talent-only.
- **Acc=L penalty (Thomas, this round).** The Acc=L -5 FV penalty is being removed (main session). The mockups drop every penalty / "FV below the distribution" note, and the FV marker is the distribution mean for everyone. Hall shows FV 65 (mean grade 62.7) instead of 57.7.

### Step 1: mockups re-rendered (`data/vmlb/tmp/fv_outcome_mockup_smooth.html`, `data/ppl/tmp/fv_outcome_mockup_smooth.html`; generator `data/vmlb/tmp/fv_outcome_mockup_smooth.py`)
- **Bucket chart.** The grey range bar is removed. The smallest run of adjacent buckets with a combined probability of at least 50 % is outlined (tie: the run containing the most likely bucket, then the larger share), with "Likely: a-b · N% of outcomes" giving the true share. A one-bucket player shows that bucket at its share. The FV diamond and the Upside tick stay.
- **Career Outcome panel.** "Middle half: x-y WAR" with the card line "Half of his outcomes fall in this range" (template text only, applied in the mockup render; the app template is unchanged).
- **Chip C** shows the same Likely run and share, and its tooltip uses the same labels.
- **Plain variant word check:** 0 occurrences of mean, sigma, percentile, P25/P75/P90, penalty, "best case" or "Most likely:".

| player | now: Likely | smoothed: Likely |
|---|---|---|
| Curry | 55-60 · 79 % | 55-60 · 72 % |
| Nance | 50-55 · 72 % | 50-55 · 59 % |
| Rosner | 55 · 78 % | 55-60 · 77 % |
| Read | 55 · 77 % | 50-55 · 76 % |
| Davis | 55 · 100 % | 55 · 56 % |
| Mead | 50 · 100 % | 45-50 · 72 % |
| Vallejos | 45-50 · 63 % | 45-50 · 51 % |
| Musser | 40 · 100 % | below 40-40 · 59 % |
| Serrano | 45 · 78 % | 45-50 · 73 % |
| Mendez | below 40-40 · 81 % | below 40-40 · 70 % |
| Bloom | below 40 · 73 % | below 40 · 71 % |
| Teeple | 45-55 · 57 % | 45-55 · 54 % |
| Hall | 65+ · 52 % | 65+ · 52 % |
| Cohen | 60-65+ · 55 % | 60-65+ · 54 % |
| Coyle | below 40-45 · 50 % | below 40-50 · 60 % |
| Hubbard | below 40-45 · 51 % | below 40-45 · 51 % |

### Step 2: rule (a) rescored with season noise (`tails5g_*.md`)
**Noise SD: re-measured on the current code** (`residual_5g.md`: the within-player season-noise SD, pooled vMLB + PPL) per type and role: hitters 1.30 (per 600 PA), starters 1.05, relievers 0.69 (per role IP). The 1.51 / 1.01 suggested for this round are the total per-season SDs, talent included, so adding them to the talent spread would count the talent residual twice.

Scoring only:
- HEAD = the point prediction + N(0, noise).
- Prototype = the prediction + the talent offsets (0.73 / 0.48) + N(0, noise).
- Season-level scoring (§3uu).

Shares are < P10 / > P90:

| league | role | n | HEAD | prototype | prototype 6-14 % |
|---|---|---|---|---|---|
| vMLB | H | 152 | 5.9 / 7.2 | 3.9 / 3.9 | FAIL (too wide) |
| vMLB | SP | 69 | 15.9 / 17.4 | 14.5 / 15.9 | FAIL |
| vMLB | RP | 90 | 10.0 / 16.7 | 5.6 / 13.3 | FAIL (< P10 too few) |
| PPL | H | 139 | 12.2 / 11.5 | 8.6 / 9.4 | pass |
| PPL | SP | 56 | 28.6 / 35.7 | 26.8 / 33.9 | FAIL |
| PPL | RP | 42 | 19.0 / 21.4 | 9.5 / 19.0 | FAIL |
| eMLB (ref) | H / SP / RP | 222 / 87 / 114 | 18.5 / 21.6; 11.5 / 33.3; 14.9 / 20.2 | 14.9 / 18.9; 11.5 / 31.0; 12.3 / 14.0 | - |

**Starter decomposition** (prototype; bias = mean actual - prediction; IP tier of the scored season):

| league | role | tier | n | bias | < P10 / > P90 |
|---|---|---|---|---|---|
| vMLB | SP | < 100 IP | 5 | -1.62 | 40.0 / 0.0 |
| vMLB | SP | 100-150 | 13 | -0.66 | 15.4 / 0.0 |
| vMLB | SP | 150+ | 51 | +0.27 | 11.8 / 21.6 |
| PPL | SP | < 100 IP | 9 | -2.16 | 66.7 / 0.0 |
| PPL | SP | 100-150 | 8 | -1.73 | 50.0 / 0.0 |
| PPL | SP | 150+ | 39 | +1.64 | 12.8 / 48.7 |
| vMLB | RP | < 50 / 50-70 / 70+ | 23 / 29 / 38 | -0.14 / +0.13 / +0.40 | 4.3 / 0.0; 6.9 / 17.2; 5.3 / 18.4 |
| PPL | RP | < 50 / 50-70 / 70+ | 12 / 9 / 21 | -0.20 / -0.33 / +0.52 | 16.7 / 8.3; 0.0 / 0.0; 9.5 / 33.3 |

- **The starters' miss is bias by innings, not spread.** A starter who threw under 150 innings is over-predicted (-0.7 to -2.2 WAR), and a 150+ inning starter is under-predicted (+0.27 vMLB, +1.64 PPL). The prediction carries the expected-IP volume, while realized WAR carries the realized volume. Removing the league x role mean bias leaves the tails as they were (vMLB SP 13.0 / 15.9, PPL SP 35.7 / 30.4) because the bias changes sign across tiers.
- **Link:** this is the held starter-innings item (the innings volume in the starter prediction; `sp_innings_quality.py`, Phase 4 "starter decline beyond the spine" scope). The spread is not changed for it.
- **Relievers** show a smaller version of the same pattern (70+ IP under-predicted, +0.40 / +0.52).
- **Hitters:** vMLB is too wide with talent plus noise (3.9 / 3.9; HEAD noise-only 5.9 / 7.2). PPL passes. Scoring vMLB's raw season WAR (130+ PA) against a per-600-PA noise SD overstates the noise for part-time seasons; not adjusted.

### Step 3: surplus effect by mechanism (`surplus_decomp.md`)
- **Method.** Seven in-memory batch evaluations of the prototype copy, which differ only in the distribution and the pricing: residual off; prototype; offsets after the bends; and each without the release floor (point surplus >= 0) and without the per-season replacement floor (a season's WAR floored at 0, market value held at the league minimum at or below 0 WAR).
- **Reproduction:** residual off = the HEAD copy's stored surplus in every prospect, and the prototype = the prototype copy's, in all three leagues.

| league | prospects $M | change | season replacement floor | release floor | bend | other |
|---|---|---|---|---|---|---|
| vMLB | 25,282.6 -> 27,904.5 | +2,622.0 | +3,948.6 | -161.4 | -1,317.3 | +152.1 |
| PPL | 85.1 -> 91.4 | +6.3 | +7.1 | -0.0 | -3.5 | +2.7 |
| eMLB (ref) | 10,695.7 -> 12,702.0 | +2,006.3 | +3,480.1 | -380.2 | -1,282.5 | +188.9 |

| vMLB HEAD Bust band | hitters: n, change (season floor / release / bend / other) | pitchers: n, change (same) |
|---|---|---|
| 0 % | 214, +123.7 (+92.6 / +51.4 / +5.6 / -25.8) | 59, +22.0 (+11.1 / +14.4 / +13.6 / -17.1) |
| 0-10 % | 81, +71.4 (+32.0 / +27.1 / +21.1 / -8.8) | 2, -1.7 |
| 10-30 % | 107, +223.3 (+224.8 / +49.0 / -34.7 / -15.8) | 9, +8.7 |
| 30-60 % | 218, +589.1 (+745.8 / +42.1 / -182.1 / -16.7) | 44, +51.1 (+77.6 / +9.8 / -31.5 / -4.8) |
| 60+ % | 5,043, +1,106.2 (+1,711.5 / -174.4 / -697.3 / +266.5) | 5,051, +428.0 (+1,046.7 / -185.7 / -411.0 / -22.0) |

- **The rise is the per-season replacement floor's option value.** A season at or below 0 WAR is priced at the league minimum against a minimum salary (zero surplus), so spreading the outcomes adds the upside seasons and loses nothing on the downside ones.
- The bend takes back about a third, mostly at the bottom, where the role / saturation bend compresses the lower offsets.
- The release floor nets about zero.
- **Where:** 59 % of the vMLB rise is in the 10,094 prospects with a Bust % of 60 % or more. Those are FV 35-40 depth arms and bats, each priced near $0-10M.
- **Largest movers:**
  - vMLB, all FV 35 -> 40 relievers with floor WAR -0.2 to 0.3 and Bust % 90-100 -> 69-79: Woodworth 5.2 -> 10.8 ($M; season floor +5.3), Rockhold 5.1 -> 10.7, Powell 2.2 -> 7.1, Anderson 2.7 -> 7.6, Vazquez 0.0 -> 4.8. The first non-reliever is Orbe (CF, 2.1 -> 6.8).
  - PPL: the same reliever profile on PPL's scale, Coker 4.4 -> 14.0 ($K), Henry 7.3 -> 16.4, Soto 6.5 -> 15.2.
  - The full lists of 20 per league are in the report.

### Step 4: accuracy as spread, measured on performance (`acc_spread.md`)
- **Prospects.** MiLB production around the ratings' prediction: hitters relative OPS, pitchers relative K-BB %, each relative to the league-season. The prediction is fitted per MiLB league on the season-end ratings plus age-band intercepts, so level and age band are held fixed. Talent SD uses the §3z within / between method. Acc is the current `latest_ratings.acc` (a proxy; no accuracy history is stored).

| league | type | Acc=L rows / players (2+ rows) | Acc=L SD per row; talent SD [90 %] | A/H/VH SD per row; talent SD [90 %] |
|---|---|---|---|---|
| vMLB | hitters | 19 / 19 (0) | .095; not measurable | .085; .029 [.020, .035] |
| vMLB | pitchers | 1 / 1 | - | .036; .018 [.015, .020] |
| PPL | hitters | 45 / 37 (7) | .105; .041 [.000, .087] | .087; .000 [.000, .019] |
| PPL | pitchers | 2 / 2 | - | .034; .012 [.004, .017] |

- **MLB:** no Acc=L cell reaches 30 players (vMLB hitters 1, pitchers 0; PPL hitters 1, pitchers 0).
- **Why so few:** Acc=L prospects are almost all amateurs (vMLB 259 of 448 graded Acc=L are HS / College, 118 Rookie; PPL 912 of 1,055 Draft), so few have a qualifying MiLB line. By band, the A/H/VH spreads are flat: vMLB hitters A .092 / H .092 / VH .083 per row.
- **Rule** (Acc=L talent SD above A/H/VH with CIs that exclude each other in both vMLB and PPL): **does not hold.** vMLB is not measurable, and PPL's CIs overlap (.041 [.000, .087] vs .000 [.000, .019]). No scaled-spread prototype was run. Accuracy has no measured effect on spread either, with the caveat that Acc=L players have almost no performance sample at all.

### Decisions needed (Thomas)
1. **Rule (a):** with season noise, hitters pass in PPL and run wide in vMLB, and starters fail in both leagues from innings-volume bias (sign flips across IP tiers). Accept (a) as passed for hitters and relievers and route the starter miss to the held starter-innings item, or hold the prototype until that item lands.
2. **Surplus:** the +7-19 % prospect surplus comes from the per-season replacement floor (zero-surplus downside seasons), concentrated in FV 35-40 depth arms with Bust % of 60+. Accept it as the honest option value of a talent spread, or apply the residual to the display / FV / Bust distribution only and keep surplus on the HEAD distribution.
3. **Mockups:** eye test of the "Likely" run (outlined buckets with their true share), "Middle half" on the Career Outcome panel, and the FV marker at the distribution mean (Hall 65).
4. **Accuracy:** with no measured mean effect (§5b) and no measured spread effect (here), confirm that Acc has no model role once the -5 is removed.

## 5h. Acc=L removal committed; the development-delta crash on main; release-note draft (Session 122; model branch; main fix on a local branch of main; reports under `data/baselines/phase5/`)

### Decisions (Thomas, by the §5h brief)
- **Acc=L -5 FV penalty removed** (eye test of §5c accepted): the prototype is committed.
- **Development speed reads composite history across the model change: accepted** (peer-relative; about 7 % of labels change on the release refresh). A release-note line says so (below).

### Step 1: the Acc=L removal (`0861286`, doc fixup `039f5bc`)
- Code: `fv.fv_penalty` keeps only the weak-platoon -5; the `accuracy` parameter of `fv_penalty`, `calc_fv_with_dist` and `prospect_valuation.ratings_penalty` is removed (it fed only the penalty), `calc_fv_from_dict` no longer reads `Acc`, and three research scripts follow the new signatures. The surplus WAR shift (`penalty_war` / `pitcher_penalty_war`) is unchanged and now carries only the platoon points.
- Tests: `tests/test_accl_removed.py` (fixture league through `fv_calc`: the same prospect at Acc=L and Acc=A stores identical FV, continuous FV, surplus, peak WAR and odds; a weak contact split still costs exactly 5 FV points with surplus <= unpenalized, and Acc=L adds nothing on top); the Acc=L cases in `test_player_utils.py`, `evaluation/test_evaluation.py` and `evaluation/test_fv_distribution.py` now test the weak-platoon penalty (and that Acc=L no longer moves a pitcher's grade); the penalized <= unpenalized surplus tests are unchanged.
- Docs: evaluation overview, valuation model, system overview, tools reference, draft-agent steering, changelog.
- **The doc fixup.** `check_docs --strict` dates a living doc by its last commit; `evaluation_model_findings.md` and `value_grade_research.md` own `evaluation/` and needed their verified line bumped (no content touched the penalty). The gate session's `5c1bf83` (STATUS §5g) landed on top before I could amend, so the bump is `fixup!` commit `039f5bc`: `0861286` alone fails `check_docs --strict` and passes with the fixup. It is added to the release fold list (tasks.md).
- **eval_baseline** (`scripts/research/eval_baseline.py snapshot --data-from baseline-s112`, tags `p5h-before` = the pre-commit code `e985d7b` (code-identical to `6971a19`) and `p5h-after` = `0861286`; row check `data/baselines/phase5/c5h_eval_baseline.txt`):

| League | rows | rows differing | non-Acc=L rows differing | Acc=L graded players | continuous-FV move |
|---|---|---|---|---|---|
| eMLB | 11,051 | 1,104 | 0 | 1,104 | +5.0 every one |
| vMLB | 14,099 | 448 | 0 | 448 | +5.0 every one |
| PPL | 8,379 | 1,055 | 0 | 1,055 | +5.0 every one |

  The counts are the eye-test counts (prospect view 1,087 / 433 / 1,043 plus the 17 / 15 / 12 Acc=L players with an FV outside the prospect view). Columns that move: fv, fv_str, fv_continuous, fv_if_works (only where it was floored at the penalized continuous FV), surplus, surplus_yr1, peak_war and tool_war (the surplus WAR shift no longer applies). Bust % and Star % do not move.

### Step 2: the development-delta crash on main
- **Main has it.** Local `main` HEAD `39e03c9` has the same `compute_snapshot_deltas` (it subtracts every shared column, text `prone` included) and the same page code that swallows the error. The crash predates the model branch (it is not from a branch commit).
- Reproduced on a snapshot copy (`baseline-s112/frozen/vmlb`, copied into an isolated main worktree `statsplusplus-wt-mainfix`; the app ran only against that copy; `data/baselines/scorecard/jobs/p5h_main_repro.py`): all 17,194 vMLB players with two history points carry text `prone` on both, and `compute_snapshot_deltas` raises on all 17,194. Of 5 rostered players with a composite move >= 3, the page shows the "Since last update" line on 0 at `39e03c9` and on 5 with the fix.
- **Fix: `a605d59`** on local branch `fix/snapshot-deltas-text` (parent `39e03c9`, not merged into `main`, not pushed): numeric columns only in the tool-delta loop, regression test `tests/test_snapshot_deltas_text.py`, changelog line. Suite on main: full suite forward and reversed 1,168 passed / 1 skipped, mypy clean, `check_docs --strict` 0 (main has no architecture test). Thomas fast-forwards `main` to it (`git merge --ff-only fix/snapshot-deltas-text`) and pushes.

### Step 3: release-note draft (docs only; not yet in user docs)
Consumer-facing changes since v-current, one sentence each:
- **Established hitters' value:** an established hitter's projected WAR now comes from his current tool ratings through the same chain as the prospects', so hitters with the same tools are valued the same way at every stage.
- **Development package:** prospect FV, Bust %, Star % and surplus now come from each league's own measured development (hitters and pitchers), blended with a common starting set until the league has enough seasons of its own.
- **Upper tail and upside label:** the "If it works" grade is now the Upper tail (the grade of a prospect's 90th-percentile outcome, never below his FV), and the risk label measures how far that tail sits above FV.
- **Low scouting accuracy:** prospects scouted at low accuracy no longer lose 5 FV points; measured on two leagues' history they develop like everyone else, so their FV, surplus and odds now agree.
- **Draft board:** rows show the Upper tail, the upside label and a bust flag for hitters and pitchers, and the draft value no longer adds a ceiling bonus or a control penalty for starters (FV already prices both).
- **Rule 5:** a target's upside is now his FV ranked against his own role (starters, relievers, hitters), so relievers are no longer scored near zero on a hitters' scale.
- **Free agents:** `free_agents.py --min-war` filters on projected WAR instead of a surplus-based estimate, and lists the WAR.
- **FA targets cart:** a target you have not edited takes the board's current price each time the page loads.
- **History across a model change:** stored grades and farm-report history record the model version they were computed under, and the farm and roster reports say "model change" instead of showing a rise or fall across it.
- **Development timeline:** the player page's development table, chart and "since last update" line no longer show a composite or ceiling move across the model change; tool ratings still show for every update, and leagues that store injury proneness see their development changes again.
- **Development speed:** the development-speed labels are compared against peers, so they mostly absorb the model change, but about 7 % of them change on the first refresh after the update.

Migration notes (true for every user):
- Grades, odds and surplus update on each league's next refresh (calibrate, then the evaluation); until then the pages show the previous values, and pitcher prospects show "Run a refresh to compute odds".
- Each league's development rates start from a common set and update once per completed season.
- Stored history (ratings history, farm-report history, roster notes) written before the update is marked as the earlier model; deltas start again from the first refresh after the update.

### Checks
`0861286`: full suite forward and reversed 1,646 passed / 1 skipped, mypy clean, allow-list 0, `check_docs --strict` fails alone (two verified lines; fixed by `039f5bc`). Model-branch HEAD `039f5bc`: full suite forward and reversed 1,646 passed / 1 skipped, mypy clean, `check_docs --strict` 0, allow-list 0.

## 5j. Steering, agent docs and README; fv_calc view defect (Session 122; model branch; CLI outputs from a snapshot copy, `statsplusplus-wt-p5c/data/vmlb` = copy of `p5c-2a` plus `fv_calc` at HEAD; outputs `data/baselines/phase5/c5j_cli.txt`, `c5j_cli2.txt`)

### Decision (Thomas, by the §5j brief)
- The main fix `a605d59` stays on local branch `fix/snapshot-deltas-text` and reaches `main` only through the release flow, with the other unpushed `main` commits (STATUS §6 updated).

### Defect found while checking the CLI tools: `3cc5722`
`prospect_query.py top|team`, `draft_board.py available|compare|board` stopped with "no such column: pf.peak_war" on the copy. Cause: `f4ecbcb` (one prospect ranking key) added `peak_war` to the `prospect_fv` view in `db.SCHEMA` but not to the copy of the view that `fv_calc._create_legacy_views` rebuilds after every evaluation. `init_schema` (app start, the start of a refresh) restores the full view, and `fv_calc` (the end of a refresh) drops it again, so after any refresh the draft board, the depth-chart prospect tags (`team_queries` reads `pf.peak_war`) and `prospect_query.py` fail until the app restarts. Fix: the column added to fv_calc's view, a docstring pointing at `db.SCHEMA`, and `tests/test_fv_calc_views.py` (fv_calc's view columns equal `init_schema`'s; fails on the old code). Suite: full suite forward and reversed 1,647 passed / 1 skipped, mypy clean, `check_docs --strict` 0, allow-list 0.

### Step 1: steering (`d8a4c42`, docs plus one stale code comment)
- **trade-analyst.md:** new "Reading the Model's Grades" (FV = the expected grade counting the chance he doesn't make it; Upside / UT = the 1-in-10 grade, never below FV; risk label from Upside − FV, display-only; Bust % and Star %; the stored risk column gone; established players priced on their WAR projection, `COMPOSITE_TO_WAR` report-only; pitchers on the same ladder; no Acc=L penalty; Rule 5 within role; epoch rule). Each tool's printed fields as run on the copy (`prospect_query`, `free_agents` with the stored peak WAR and `--min-war`, `trade_targets` flags and row layout, `contract_value`, `prospect_value`, `trade_assets`, `trade_calculator`).
- **draft-agent.md:** checked against the committed `draft_value` (continuous FV with the peak-WAR tie-break, Acc=VL −4, contact −2, SP arsenal, personality, needs; no ceiling bonus, no control −3, no risk, no Acc=L, no RP discount): no drift in the formula. Added the board columns and flags as printed, the Upper tail / label / Bust % in `compare`, and that `available` reads picks live from StatsPlus (needs the API token; without it the CLI warns and treats nobody as taken).
- **beat-reporter.md:** outcome vocabulary for prose (FV, Upside as a 1-in-10 outcome and never "best case", risk label as range width, Bust % / Star % rounded, "half or more of his outcomes" for the likely range, "most likely grade"), and the epoch rule (no "rose" / "fell" across a model change; the farm scaffold's `[model change ...]` flag).
- **Drift found and fixed:**
  - trade-analyst: `prospect_query.py team <abbr>` (the tool matches the team NAME; "TB" finds nothing) -> `team "<team name>"`; "filters by FV ≥ 35" (it reads the graded prospect view, age ≤ 25, stat confidence < 0.5; no FV default); "MiLB stats integrated into FV/surplus (Session 74)" (no evaluation reader since Session 122); `arb_model.estimate_service_time` (now `evaluation.service.service_time`, shown on `contract_value.py`'s Control line); "Acc=L players have unreliable grades" (no FV penalty now); the duplicate step number 4.
  - `tools_reference.md`: `prospect_query.py team ANA` -> `team "Anaheim"`.
  - `draft/board.py`: the comment still said the Acc=L −5 is inside FV.
- **Drift found, not fixed (decisions / display build):**
  - `trade_assets.py` `Status` reads the contract (`yrs_left <= 1` -> RENTAL), not team control, so a pre-arb player on a one-year minimum deal prints RENTAL (vMLB TB: Jim Dunn RENTAL while `contract_value.py` says pre-arb, 6 yr). Documented in the trade-analyst steering; fix decision needed.
  - UT rounding differs by tool: `trade_calculator.py` rounds the Upper tail to the 5-point grade (Polizzi "UT 60"), `prospect_value.py` and the draft board print it to the point ("Upper tail 58", "61 Med").
  - The draft-board CLI's UT + label column shifts by the label's length (cosmetic).
  - Naming: the app prints "UT" / "Upper tail"; the agreed plain wording and the README say "Upside" (rename in the display build).

### Step 2: README (`21f1c78`)
"How prospect grades work" replaces the stale "FV Grade, If It Works, and Bust %" section: one range of outcomes per prospect from the league's own development, the same for hitters and pitchers; FV as the expected grade counting the chance he doesn't make it, with the role ladder; Upside as a 1-in-10 outcome; the risk label as range width; Bust % / Star %; the FV outcome chart and the Career Outcome panel with `[[...]]` placeholders for the display build's final wording; accuracy and MiLB stats do not move FV; model updates and history marking. Also fixed: the feature and screenshot lines ("If it works" -> Upside, risk label), the pitcher-prospect surplus sentence (now the same distribution as hitters) and "Composite-to-WAR tables" in calibration. `whats_new` waits for the release step.

### Checks
`3cc5722`: full suite forward and reversed 1,647 passed / 1 skipped, mypy clean, `check_docs --strict` 0, allow-list 0. HEAD `21f1c78`: the same, 1,647 passed / 1 skipped both orders. Docs commits: `check_docs --strict` 0 after each.

### Decisions needed (Thomas)
1. `trade_assets.py` Status: show team control (pre-arb / arb / FA, as `free_agents.py` and `contract_value.py` do) instead of the contract-length RENTAL, or keep it and rely on the steering note.
2. One Upper-tail rounding for every tool (the 5-point grade, or to the point), to ship with the "Upside" rename.

## 5i. Smoothing v2: the talent residual as a rate, shrunk by the stat-WAR weight (Session 122; report only; prototype `wip/smooth-outcomes` `6fa5791` on `23ee9d7` (the comparison base for HEAD / v1 / v2; the Acc=L removal of `0861286` is not in it); copies `golden-5fv2`, `scorecard/5fv2asof`; HEAD = `golden-5fhead` / `5fheadasof`, v1 = `golden-5fsmooth` / `5fsmoothasof`; reports `data/baselines/phase5f/{residual_5i,tails5i,surplus_decomp_v2,three_way,scorecard_v2}.md`, `cov_v2.json`)

### Decisions recorded (Thomas, §5g review)
- **Rule (a) is NOT passed for v1.** vMLB hitters are too wide under the prototype (3.9 / 3.9 vs HEAD 5.9 / 7.2), PPL relievers are above P90 at 19.0 %, and starters fail on innings bias (the held starter-innings item).
- **Accuracy has no model role this release.** It is untestable: Acc=L players are almost all amateurs without performance samples, and vMLB has 19 qualifying Acc=L hitter seasons. It is recorded as a re-measure item, triggered when the Acc=L draft cohorts have 2+ MiLB seasons. No unmeasured spread multiplier is added.
- **Mockup wording:** the §5g fixes are accepted pending Thomas's eye test.
- **Mockup wording change (this round).** The highlighted run of adjacent FV bars stays and is relabelled to say what it is:
  - chart label "Half or more of his outcomes: <a>-<b> (<N>%)", or "Half or more of his outcomes: <a> (<N>%)" for a one-bar run;
  - card line "The outlined grades together hold at least half of his likely outcomes; the share shows how much.";
  - chip C's tooltip uses the same line;
  - "Likely" is removed from the run and stays only in the Career Outcome panel's "Middle half" line; "Most likely grade" (tallest bar) and "Upside" (P90 tick) are kept.

### Step 1: v2
**Rate SDs** (`residual_5i.md`, the §3z method on `golden-5fhead`; pooled vMLB + PPL; 90 % player bootstrap):

| type | rate | talent SD | season-noise SD | vMLB / PPL |
|---|---|---|---|---|
| hitters | WAR per 600 PA vs the chain | **0.726** [0.602, 0.855] | 1.305 | 0.732 / 0.700 |
| pitchers | WAR per 9 IP vs the spine at the role's expected IP | **0.050** [0.040, 0.059] | 0.083 | 0.052 / 0.042 |
| starters / relievers | per 9 IP | 0.036 [0.028, 0.043] / 0.049 [0.031, 0.060] | 0.058 / 0.099 | |

The SP / RP split rule does not hold (the CIs overlap in vMLB and in PPL), so one pitcher rate is used. Constants: hitters 0.73 per 600 PA, pitchers 0.050 per 9 IP.

**Application.**
- **Hitters:** the chain's peak WAR is on the 600-PA basis the rate is measured on, so the rate enters the distribution as is.
- **Pitchers:** the rate x the role's expected innings at current stamina / 9 (`pitcher_runs.expected_ip`, the volume the spine's season WAR already uses). That is about 1.0 WAR for a 180-inning starter and about 0.36 for a 65-inning reliever, against the single 0.48 in v1.
- **Each path year:** the value path then scales every year's WAR by its own playing time (ramp x usage), so the offsets follow each year's expected PA / IP.
- **Order, as in v1:** offsets in unbent WAR, then the saturation bend, then the replacement floor (FV's floored mean, the per-season WAR floor in the value path).

**Stat-blend shrink:** residual x (1 - `stat_war_weight(career PA, career IP)`), the weight the projection already gives the MLB record (hitters and starters capped at 0.30, relievers at 0.35); 1.0 with no record (`outcome_dist.residual_scale`).
- **Why it follows from the definition:** the residual is measured against the tool-only chain, so it is the tool-only prediction's error. The projection is (1 - w) x tool-only + w x stat-WAR, so only the (1 - w) tool-only share carries that error. The stat share's own error is the record's sampling noise, which the season-noise term already covers. Nothing is fitted; w is the existing hold-out-set weight.
- **Caveat:** a variance-weighted reading would give sqrt(1 - w).
- **Reach in the pipeline:** graded prospects have under 130 AB / 50 IP, so w <= 0.04 and the shrink barely moves them. Its main use is in the established-player scoring below.

**Pipeline:** the real pipeline (`build_golden.py`; as-of `gate4_build.py` + `gate4_post.py`) on the frozen copies, the same as v1.

### Step 2: HEAD / v1 / v2
**Rule (a) with season noise** (`tails5i.md`; season-level scoring; noise for scoring only, the §5g SDs 1.30 / 1.05 / 0.69 for every arm).
- v2 talent per row: the rate x the scored season's playing-time share (value path war / war_rate) x (1 - w at the as-of career). Mean talent SD v1 / v2: hitters 0.73 / 0.48 (vMLB), starters 0.48 / 0.65, relievers 0.48 / 0.25.
- Shares are < P10 / > P90:

| league | role | n | HEAD | v1 | v2 | v2 6-14 % | v2 after IP-tier bias removal (report only) |
|---|---|---|---|---|---|---|---|
| vMLB | H | 152 | 5.9 / 7.2 | 3.9 / 3.9 | 5.3 / 6.6 | FAIL (< P10 5.3) | - |
| vMLB | SP | 69 | 15.9 / 17.4 | 14.5 / 15.9 | 13.0 / 14.5 | (FAIL) | 11.6 / 10.1 |
| vMLB | RP | 90 | 10.0 / 16.7 | 5.6 / 13.3 | 7.8 / 15.6 | FAIL (> P90 15.6) | 17.8 / 13.3 |
| PPL | H | 139 | 12.2 / 11.5 | 8.6 / 9.4 | 8.6 / 10.8 | pass | - |
| PPL | SP | 56 | 28.6 / 35.7 | 26.8 / 33.9 | 26.8 / 33.9 | (FAIL) | 19.6 / 14.3 |
| PPL | RP | 42 | 19.0 / 21.4 | 9.5 / 19.0 | 16.7 / 21.4 | FAIL | 19.0 / 14.3 |
| eMLB (ref) | H / SP / RP | 222 / 87 / 114 | 18.5 / 21.6; 11.5 / 33.3; 14.9 / 20.2 | 14.9 / 18.9; 11.5 / 31.0; 12.3 / 14.0 | 17.1 / 21.2; 10.3 / 29.9; 14.0 / 16.7 | - | -; 12.6 / 17.2; 17.5 / 15.8 |

- **vMLB hitters:** v2 brings them from 3.9 / 3.9 to 5.3 / 6.6. Even the noise-only HEAD reads 5.9 / 7.2, so the §5g noise SD (per 600 PA, applied to raw season WAR of 130+ PA) is itself on the wide side there.
- **Relievers** narrow to 0.25 and miss on the upper tail in both leagues (vMLB 15.6, PPL 21.4).
- **Starters** after removing the per-IP-tier bias: vMLB 11.6 / 10.1, inside the band; PPL 19.6 / 14.3, not. That bias belongs to the innings item.

**Surplus** (`surplus_decomp_v2.md`; same seven in-memory evaluations as §5g, with the offsets-after-the-bend variant now using each player's own SD; reproduction exact in every league):

| league | prospects $M HEAD -> v1 -> v2 | v2 change | season replacement floor | release floor | bend | other |
|---|---|---|---|---|---|---|
| vMLB | 25,282.6 -> 27,904.5 -> 28,120.7 | +2,838.2 (+11.2 %) | +4,852.4 | -206.1 | -1,909.8 | +101.7 |
| PPL | 85.1 -> 91.4 -> 93.9 | +8.8 (+10.3 %) | +11.7 | -0.0 | -7.0 | +4.1 |
| eMLB (ref) | 10,695.7 -> 12,702.0 -> 13,416.5 | +2,720.8 (+25.4 %) | +5,184.2 | -394.1 | -2,353.6 | +284.3 |

- **Hitters vs pitchers:** the hitter part is unchanged from v1 (vMLB +2,112.1 vs +2,113.8). The pitcher part grows (vMLB +508 -> +726) because starters now carry about 1.0 WAR of residual.
- **The 20 largest v2 movers** are starters in every league, with no relievers in any list. vMLB: Campbell 7.0 -> 13.5 (season floor +10.1, bend -5.2), Jamie Smith 3.9 -> 10.1, Sterner 13.5 -> 19.4, Fleming 13.6 -> 19.5, Diemer 16.7 -> 22.5.
- **Relievers fall back:** Woodworth 5.2 -> 10.8 (v1) -> 8.2 (v2); Rockhold 5.1 -> 10.7 -> 8.3.

**FV, Bust %, Upside, label** (`three_way.md`; vs HEAD):

| league | arm | FV grade changed (up / down) | mean fvc | mean Bust % | mean Star % | mean Upside | label changes |
|---|---|---|---|---|---|---|---|
| vMLB | v1 / v2 | 259 / 291 (all up) | +0.18 / +0.19 | -0.83 / -0.84 | +0.01 / +0.01 | +0.70 / +0.74 | 1,307 / 1,380 (Low -> Medium 1,011, Medium -> High 339) |
| PPL | v1 / v2 | 318 / 449 (1 down) | +0.34 / +0.42 | -1.45 / -1.33 | +0.06 / +0.15 | +1.32 / +1.59 | 1,539 / 1,824 (Low -> Medium 929, Medium -> High 651) |
| eMLB (ref) | v1 / v2 | 248 / 398 (all up) | +0.25 / +0.33 | -1.71 / -2.19 | +0.01 / +0.02 | +0.85 / +1.08 | 1,128 / 1,435 |

**Named** (HEAD / v1 / v2; the full table with labels and surplus is in `three_way.md`):
- **TB hitters:**
  - Rosner fvc 55.6 / 55.5 / 55.5, Upside 57.8 / 59.3 / 59.3, label Low -> Medium.
  - Mead Bust 0 / 3.1 / 3.1, Upside 49.3 / 54.4 / 54.4.
  - Vallejos Bust 9.2 / 14.6 / 14.6.
  - Jobe, Sutton, Jones, Bulger: Bust 0 -> 9-16 %, Upside +5.5 (v1 = v2 for hitters).
- **TB pitchers:**
  - Serrano fvc 45.5 / 45.6 / 46.0, Bust 0 / 5.6 / 16.0, Upside 49.3 / 50.6 / 53.1, Medium -> High.
  - Mendez Bust 48.0 / 46.8 / 46.3.
  - Bloom Bust 72.9 / 71.4 / 66.4, surplus 11.2 / 12.5 / 16.7.
  - Calhoun Bust 92.0 / 72.6 / 65.8.
  - Phil Martin and Tarpey FV 35 / 35 / 40.
  - Relievers Reynolds and Cole: Bust 94.1 / 78.7 / 85.4 and 91.4 / 82.8 / 86.4 (v2 narrower than v1).
- **Others:**
  - Curry fvc 56.3 / 56.1 / 56.1, Bust 0 / 0.4 / 0.4, Upside 60.6 / 61.2 / 61.2.
  - Nance fvc 52.8 throughout, Bust 2.7 / 4.4 / 4.4.
  - Davis fvc 55.8 / 55.7 / 55.7, Upside 55.8 / 58.8 / 58.8.
  - Musser Bust 0 / 34.4 / 34.4.
  - Teeple fvc 50.6 / 50.7 / 50.7, Bust 16.0 / 18.9 / 18.9.
  - Hall fvc 57.7, Bust 1.0 / 1.5 / 2.7, Upside 73.0 / 73.0 / 73.4.
  - Cohen fvc 59.1, Bust 7.6 / 8.7 / 9.9.
  - Griffin (eMLB) fvc 50.9 / 51.0 / 51.0.
  - Woodworth surplus 5.2 / 10.8 / 8.2; Rockhold 5.1 / 10.7 / 8.3.

**V1 rating coverage:** byte-identical JSON on `5fheadasof` and `5fv2asof` (the residual is on WAR).

**Guardrail** (scorecard section 2, FV Spearman, HEAD -> v2):
- vMLB org hitters: tool change .090 -> .089, gap closed .115 -> .119, arrival .228 -> .230.
- vMLB org pitchers: .095 -> .100, .118 -> .128, .247 -> .249.
- PPL arrival: hitters .223 -> .223, pitchers .180 -> .177.
- Largest FV drop in vMLB / PPL: -.003 (PPL org all arrival). Largest surplus-Spearman drop: -.020 (vMLB org hitters, tool change), the same as v1.

### Rule (pre-declared, v2): FAIL on (a)

| part | result |
|---|---|
| (a) hitters and relievers within 6-14 % in vMLB and PPL (starters after bias removal, report only) | **FAIL**: vMLB H < P10 5.3; vMLB RP > P90 15.6; PPL RP 16.7 / 21.4. Pass: PPL H 8.6 / 10.8. Starters after IP-tier bias removal: vMLB 11.6 / 10.1, PPL 19.6 / 14.3 |
| (b) V1 unchanged | pass |
| (c) FV moves explained by the floor and bend mechanisms | pass: in every prospect the fv_continuous change equals the replacement-floor term (offsets after the bend vs HEAD) plus the bend term, with residual 0.000. Largest move +2.06 (vMLB Chris Jordan: floor +2.87, bend -0.81); PPL +1.83 (Marc Julious: +4.03 / -2.21); largest bend 2.59 (vMLB) / 2.72 (PPL) |
| (d) guardrail drop <= .02 | pass on FV (largest -.003); surplus Spearman -.020, at the limit |

### Mockups (from v2; `data/vmlb/tmp/fv_outcome_mockup_smooth.html`, `data/ppl/tmp/fv_outcome_mockup_smooth.html`)
- Layout B, plain wording, now (HEAD) vs smoothed (v2), with the app's Career Outcome panel from the same data ("Middle half").
- The outlined run carries the new label "Half or more of his outcomes: <a>-<b> (<N>%)" and its card line; chip C has the same line in its tooltip.
- "Likely" appears only inside "his likely outcomes" (the card line) and "Most likely grade". No mean / sigma / percentile / penalty words.
- The FV marker is the distribution mean for everyone (Hall 65).
- Consistency: buckets sum to 1, and Bust % / Upside / FV match the stored values exactly (hitters) or within 0.2 (pitchers, 256 points).

### Decisions needed (Thomas)
1. **Relievers:** the rate basis shrinks the reliever residual to about 0.25 WAR, and their upper tail misses in both leagues (more relievers beat P90). Two options: measure a reliever-only rate SD (the split rule does not support one now), or treat it as the reliever counterpart of the innings item (a 70+ IP reliever runs +0.40 / +0.52 above the prediction).
2. **vMLB hitters** miss only < P10 at 5.3 %, with HEAD's noise-only scoring at 5.9 %. Decide whether the per-600-PA noise SD is the right scale for part-time seasons in the scoring, or accept the miss as within the band's tolerance.
3. **Starters:** v2 gives a 180-inning starter about 1.0 WAR of residual, so starters now carry most of the surplus rise. Accept, or wait for the innings item.
4. **Surplus:** +10-11 % (vMLB / PPL), again from the per-season replacement floor. The §5g question (surplus on the smooth or the HEAD distribution) is still open.
5. Eye test of the v2 mockups and the new "Half or more" label.

## 5l. FV-bucket chart colour variants (Session 122; mockups only, no code changes; data = the smoothing v2 prototype's golden copy `golden-5fv2`, code `wip/smooth-outcomes` `6fa5791`, read-only)

**Files** (re-rendered, the same paths as §5i; generator `data/vmlb/tmp/fv_outcome_mockup_smooth.py`, untracked):
- `data/vmlb/tmp/fv_outcome_mockup_smooth.html`
- `data/ppl/tmp/fv_outcome_mockup_smooth.html`

**Layout.** Each card shows the v2 distribution three ways, side by side: Variant 1 (intensity), Variant 2 (four colours), and the app's Career Outcome panel rendered from the same data (layout B, plain wording, "Middle half"). Chip C sits in the card header and in the list table. The "now (HEAD)" rows of §5i are dropped from this file.

Both variants keep:
- the label "Half or more of his outcomes: <a>-<b> (<N>%)";
- the white FV diamond (`#ffffff`) and the gold Upside tick (`#d4ac0d`);
- the footer legend line "Brighter bars hold half or more of his outcomes.";
- no outline.

| element | Variant 1 (intensity) | Variant 2 (four colours) |
|---|---|---|
| Bust bar | red `#e94560` | red `#e94560` |
| "Half or more" run | bright green `#4ecca3` | blue `#5dade2` |
| Other grades | dim desaturated green `#4f7a6d` | dark green `#2e8b57` |
| Most likely bar | bright green `#4ecca3`, small bold "Most likely" label above it (`#e0e0e0`) | lavender `#c39bd3` |
| Key | the footer line only | the footer line plus four swatches: Bust, Other grades, Half or more of his outcomes, Most likely grade |
| Chip C | bust `#e94560`, run `#4ecca3`, other `#4f7a6d` | the same (Variant 1's treatment in both) |

**Contrast** (WCAG 2.x contrast ratio against the panel surface `#16213e` / page background `#1a1a2e`; the non-text target is 3:1):

| colour | vs `#16213e` | vs `#1a1a2e` |
|---|---|---|
| `#e94560` | 4.15 | 4.46 |
| `#4ecca3` | 7.94 | 8.52 |
| `#4f7a6d` | 3.28 | 3.52 |
| `#2e8b57` | 3.74 | 4.02 |
| `#5dade2` | 6.46 | 6.94 |
| `#c39bd3` | 6.77 | 7.27 |
| `#d4ac0d` (Upside) | 7.35 | 7.88 |
| `#ffffff` (FV) | 15.89 | 17.06 |
| `#e0e0e0` (labels) | 12.04 | 12.92 |

- **Contrast:** every colour clears 3:1 on both backgrounds. The dim green `#4f7a6d` is the closest at 3.28, which is deliberate: it is the dimmest that still passes.
- **Colour-vision caveat:** the red Bust bar and the greens rely partly on hue, which red-green colour-blind readers may not separate. Bust is also labelled "Bust" under its bar, and Variant 1 additionally separates the run from the other grades by brightness (7.94 vs 3.28).

## 5k. Smoothing v2 committed; trade_assets team control (Session 122; model branch; reports under `data/baselines/phase5/c5k/`; §5l merged from the gate session's `STATUS_gate.md`, now deleted)

### Decisions (Thomas, by the §5k brief)
- **Smoothing v2 approved** after the eye test, recorded as a rule decision made after seeing the data: v2 is better calibrated than HEAD in 5 of 6 established-player tail cells (the exception, vMLB hitters' low tail 5.9 -> 5.3, was already below band under HEAD). The remaining misses are playing-time variance (realized IP / PA are outcome-correlated; the by-realized-innings table is partly selection). **Open item:** "playing-time variance (starter innings, reliever usage, part-time hitters)", evidence §5g / §5i.
- **Surplus is priced on the smoothed distribution** (one distribution for FV, surplus and the panel). No reliever-only rate. Accuracy has no role this release (re-measure item).
- **trade_assets.py Status shows team control** (pre-arb / arb / FA year / option), as `free_agents.py` and `contract_value.py` do.
- **Upside rounding follows FV's rounding on each surface** (the 5-point grade where FV shows as a grade; to the point where `fv_continuous` is shown), applied in the display build with the "UT" / "Upper tail" -> "Upside" rename.
- **Display colouring: intensity** (Variant 1 of §5l); built in the next round.
- Note: `831598c` (the gate session's §5i commit) also carried one pending §5h line; it is intact.

### Step 1: trade_assets.py team control (`274796e`)
Status comes from the stored evaluation's `ctrl_type` / `years_control` (the line `contract_value.py` prints): `PRE-ARB ny`, `ARB ny`, `CONTRACT ny` for a multi-year deal, and in a contract's final year `OPTION`, `ARB` (fewer than six service years: another control year) or `FA YEAR`; `+EXT$xM` as before. Test `tests/test_trade_assets_control.py` (fixture: a pre-arb hitter on a one-year minimum deal reads `PRE-ARB {years_control}y`; a multi-year deal reads its contract years). Steering, `tools_reference.md`, changelog updated.

Before / after on the vMLB snapshot copy (`c5k/trade_assets.md`): 867 of 873 MLB rows change: RENTAL -> PRE-ARB 418, RENTAL -> ARB 225, CONTROLLED -> CONTRACT 168, RENTAL -> FA YEAR 51, CONTROLLED -> PRE-ARB 5 (multi-year minor deals of players the evaluation treats as pre-arb). TB (team 57): Jim Dunn RENTAL -> **PRE-ARB 6y** (stored pre-arb, 6 yr); Joe Read, Pat Showalter, Pat Wines, Steve Sewell PRE-ARB 6y; Wimberly / Viste PRE-ARB 4y; Cardenas CONTRACT 6y; Moore CONTRACT 5y; the final-year arb players (Owen, Otanez, Flores, Moening, Teschler, Kerwin...) read ARB. Ten others: Lewis CONTRACT 7y, Whitman PRE-ARB 5y, Woodard CONTRACT 3y, Cook PRE-ARB 4y, Jones PRE-ARB 5y, McKinney CONTRACT 3y, Parker ARB, Quantrill CONTRACT 2y, Havelka FA YEAR, Benshoof CONTRACT 7y.

### Step 2: smoothing v2 rebuilt on HEAD (`wip/smooth-port`, worktree `statsplusplus-wt-smoothport`)
`6fa5791`'s model code (`git diff 23ee9d7 6fa5791 -- src/`) applied cleanly on `274796e`; real pipeline on `baseline-s112/frozen` (`build_golden.py`) -> **`golden-smooth`**. Compared with the v2 prototype's copy (`c5k/rebuild_vs_5fv2.txt`). The brief named `golden-5fsmooth`, which is v1 (§5i); the v2 prototype's copy is `golden-5fv2`, so the comparison is against `golden-5fv2`.

| League | rows | differing (evaluation / value path / outcome points) | non-Acc=L | Acc=L continuous-FV move |
|---|---|---|---|---|
| vMLB | 14,099 | 448 / 445 / 0 | 0 | +5.0 every one |
| PPL | 8,379 | 1,055 / 750 / 0 | 0 | +5.0 every one |
| eMLB | 11,051 | 1,104 / 1,104 / 0 | 0 | +5.0 every one |

Exactly the Acc=L players (the +5 removal) and nothing else. Outside the compared columns, `risk` differs on every graded row (commit 8 writes it NULL) and `model_epoch` is 1 on both; both expected.

### Step 3: commits
- **`96850c8` Talent residual.** `OUTCOME_RESIDUAL_SD` (hitters 0.73 WAR / 600 PA, pitchers 0.050 WAR / 9 IP; pooled vMLB + PPL, starters with relievers, season noise excluded) in `constants.py` with the measurement pointer (§5f / §5i, `wip/smooth-outcomes` research scripts); 32 equal-weight normal offsets added in unbent WAR before the bend (`outcome_dist.convolve_residual`, `unsaturate_war`; pitchers scaled to the role's expected innings in `pitcher_dist.pitcher_outcome`); replacement floor last; shrunk by the stat-WAR weight (`outcome_dist.residual_scale`); `p_at_least` by bisect (same sum). Tests `tests/evaluation/test_talent_residual.py`: SD 0 reproduces the development-path distribution exactly; a point mass becomes a spread with the same pre-floor (unbent) mean; a reliever's WAR spread < a starter's at the same per-9 rate; an established player's residual shrinks by the stat weight. The development-path tests in `test_outcome_dist.py`, `test_outcomes_adapter.py`, `test_pitcher_dist.py` and `test_fv_distribution.py` now build with `residual_scale=0` (the prototype had left them failing).
- **`6cf46b1` 256 stored pitcher points + display axis.** `OUTCOME_POINTS_N` 64 -> 256 mid-quantiles of the full smoothed distribution; `hitter_outcome_probs` runs its WAR axis to the distribution's top and `star_capped` reads the whole distribution. Test `tests/evaluation/test_stored_pitcher_points.py`. **Deviation from the brief's test:** "Bust % from stored points equals the distribution's within 1e-6" cannot hold for equal-weight points (the share below a line moves in 1/256 steps). The test asserts the exact bound, within 0.5 / 256 for Bust, the role lines and the median; the panel shows the stored Bust / Star % themselves (`_stored_pitcher_display`), so the displayed values match the stored ones exactly.
- Suites: `274796e` 1,648, `96850c8` 1,652, `6cf46b1` 1,654 passed / 1 skipped, both orders; mypy clean, `check_docs --strict` 0, allow-list 0 on each.

**Reproduction:** a copy built from `6cf46b1` (`golden-smooth-repro`) reproduces `golden-smooth` exactly: 0 rows differ in evaluation, value path or outcome points, risk or epoch, in all three leagues (`c5k/repro.txt`).

**eval_baseline** (`p5k-before` = `274796e`, `p5k-after` = `6cf46b1`, data `baseline-s112`; `c5k/eval_baseline.md`):

| | vMLB | PPL | eMLB |
|---|---|---|---|
| Graded players | 10,828 | 6,539 | 8,144 |
| Grades up / down | 291 / 0 | 446 / 1 | 398 / 0 |
| Mean FV move, Bust 0-4 % / 50-79 % / 80-100 % | +0.31 / +0.74 / +0.16 | +0.39 / +0.71 / +0.36 | +0.47 / +0.77 / +0.29 |
| Mean Bust move, Bust 0-4 % / 80-100 % | +20.4 / -1.7 pts | +16.5 / -3.5 | +26.4 / -2.8 |
| Mean Upside move, Bust 0-4 % / 80-100 % | +4.71 / +0.50 | +4.73 / +1.12 | +4.80 / +0.87 |
| Risk label one step wider | 1,322 (+20 two steps) | 1,663 (+62) | 1,352 (+26) |
| FV 50+ / 55+ / 60+ | 111 -> 114, 23 -> 23, 1 -> 1 | 233 -> 252, 38 -> 39, 6 -> 5 | 28 -> 30, 9 -> 10, 1 -> 1 |
| Prospect surplus, hitters | $20.04B -> $22.05B (+10.0 %) | $48M -> $52M | $5.25B -> $6.66B (+26.7 %) |
| Prospect surplus, pitchers | $3.70B -> $4.32B (+16.7 %) | $39M -> $43M | $5.39B -> $6.62B (+22.9 %) |

- The low-Bust band gains Bust (a sure-thing prospect now has a real downside: +16 to +26 points) and Upside (+4.7 to +4.8); the high-Bust band loses a little Bust. No label narrows; labels widen by one or two steps for 12-26 % of graded players.
- FV rises slightly everywhere (the replacement floor applied after the spread adds value at the bottom); grades move up, never down, except one PPL player.
- Surplus rises, most in the deep tails of the draft-heavy eMLB pool: the residual adds upside that the convex pricing (per-year WAR floored at 0) keeps while the bottom is floored. This is the §5i surplus decomposition's direction; it is now the priced model.
- Named (FV, continuous, Bust %, Upside, label, surplus): Curry 55, 56.3 -> 56.2, 0.0 -> 0.4, 60.6 -> 61.2, Medium, $132.7M -> $131.1M; Nance 55, 52.9 -> 52.8, 2.7 -> 4.4, Medium -> High; Rosner 55, Low -> Medium, Upside 57.8 -> 59.3; Read 55, Low -> Medium; Davis 55, Upside 55.8 -> 58.8, Low -> Medium; Mead 50, Bust 0 -> 3.1, Low -> Medium; Vallejos 50, Bust 9.2 -> 14.5; **Musser 40, Bust 0.0 -> 34.4** (a finished FV-40 catcher now has a real chance of landing below the line), Upside 41.6 -> 47.2; Serrano 45, Bust 0 -> 16.2, Medium -> High; Mendez 40, Bust 48.2 -> 45.6; Bloom 40, 38.4 -> 39.7, Bust 73.2 -> 66.6; Moore (established) unchanged. PPL: Teeple 50, Bust 16.4 -> 19.0; Hall 65, 62.7 -> 62.6, Bust 2.3 -> 3.6, Very High; Cohen 60, Bust 10.0 -> 10.9; Coyle 50, Very High -> Extreme; Hubbard 50, Bust 24.0 -> 25.7.

### Decisions needed (Thomas)
1. The stored-points test bound (0.5 / 256 instead of 1e-6; the panel shows the stored values exactly).
2. Surplus totals rise 10-27 % with the smoothed distribution (deep tails of the draft pools); confirm this is the intended effect of pricing on one distribution before the scorecard.

## 5m. Display build: stored outcome view, FV outcome chart (layout B), chip C, Upside rename (Session 122; model branch; render check `data/baselines/phase5/display_render.md`; §5n / §5o merged below from the gate session's `STATUS_gate.md`, now deleted)

### Decisions (Thomas, by the §5m brief)
- **Accepted:** the stored-points test bound (half a 1/256 step, §5k decision 1) and the surplus rise (§5k decision 2), subject to the gate session's surplus-by-tier check (§5n Step 2: no flag).
- **Layout B:** the FV-bucket chart beside the Career Outcome panel, both read from the same stored distribution. Plain wording; no percentile, mean or sigma words.
- **Buckets:** Bust (below 40, = Bust %), 40, 45, 50, 55, 60, 65+. Edges as §5d: FV 40 itself is the lowest edge, ladder midpoints above. WAR edges (0.5, 0.85, 1.6, 2.45, 3.55, 4.85).
- **Intensity colouring:** Bust red `#e94560`, labelled "Bust" under the bar. The smallest run of adjacent buckets holding 50 % or more is bright green `#4ecca3`; other grades dim green `#4f7a6d`. The most likely bar keeps the run colour and carries a "Most likely" label (`#e0e0e0`) above it. Run tie-break: the run containing the most likely bucket, then the larger share, then the lower grades.
- **Text:** run label "Half or more of his outcomes: <a>-<b> (<N>%)" (one bar: "<a> (<N>%)"); card line "The brighter grades together hold at least half of his likely outcomes; the share shows how much."; footer "Brighter bars hold half or more of his outcomes."
- **Markers:** FV diamond `#ffffff` at `fv_continuous` ("FV: His expected grade, counting the chance he doesn't make it"); Upside tick `#d4ac0d` at P90 ("Upside: 1 in 10 chance he reaches this grade or better").
- **Career Outcome panel:** "Middle half: x-y WAR" with "Half of his outcomes fall in this range".
- **Established players with no distribution:** one bar at the stored peak grade, labelled "current grade".
- **Chip C** on prospect lists, team / farm / minors rows and the draft board: the same run and share, bright / dim / red segments, FV marker, Upside tick, and a tooltip with the same plain lines.
- **Rename:** "UT" / "Upper tail" -> "Upside" everywhere. Rounding follows FV's on each surface: the 5-point grade where FV shows as a grade (lists, CLI tools, chip C; `presentation.grade5`, `round(v/5)*5`), to the point where `fv_continuous` is shown (player page).

### Commits (`model/outcome-distribution`, after `4b42897`)

| commit | content | tests | suite (fwd / rev), mypy, `check_docs --strict`, allow-list |
|---|---|---|---|
| `cc09e74` | **Storage.** New table `player_outcome_view` written by fv_calc with `model_epoch`: `p_bust`, `p40`…`p65`, `run_first`, `run_last`, `run_share`, `most_likely`, `p25_war` / `p75_war` / `p90_war`, `upside` (= `fv_if_works`) and `panel` (the `hitter_outcome_probs` JSON). Pure `evaluation/outcome_view.py`; `OutcomeView` / `OUTCOME_BUCKETS` in `models/outcome.py`; `PlayerEvaluation.outcome_view`; typed readers `evaluation_store.get_outcome_view(s)`; `db.SCHEMA`; architecture `BASE_TABLES` += the table | `tests/test_outcome_view.py` (edges, probabilities sum to 1 with Bust = the distribution's Bust, a point distribution is one bucket, the run is minimal, adjacent and holds half, tie-break); batch test in `tests/test_cross_path_consistency.py` on the synthetic league (one view per stored distribution, pitchers included, `model_epoch` current, Bust = stored Bust %, Upside = stored `fv_if_works`, P25 <= P75 <= P90, panel middle half; the plain fixture league produces no distributions) | 1,665 / 1,665; clean; 0; 0 |
| `4c7610d` | **Player page.** `fv_chart_panel` macro (`player.html`, Outlook tab: chart left, panel right, MLB comps below); service `outcome_chart`, `current_grade_chart`, `outcome_chip`, `grade5`; `prospect_valuation` reads the stored view (no page-time distribution rebuild; `stored_outcome_display` returns the stored panel plus the `pos_avg_war` marker; `_stored_pitcher_display` removed); `odds_refresh_note` fires for any graded prospect without a stored view; panel reads "Middle half" | rendered-page checks in the cross-path test (chart run, bars, FV, Upside and the panel's middle half equal the stored view; the page HTML carries the run label, FV, Upside, middle half and footer); `test_chart_and_chip_payloads_carry_the_stored_values` | 1,666 / 1,666; clean; 0; 0 |
| `4f0103b` | **Chip C plus the rename.** `pm.chip` macro; `outcome_chips` (`web_league_context.py`) applied in the `queries.py` / `team_queries.py` builders; `chipHTML` / `upside5` in `league.html`; CSS `.chipc*`; "Upside" in templates and the CLI tools (`draft_board`, `prospect_query`, `prospect_value`, `trade_calculator`); draft-board CLI prints Upside (width 6) and the risk label (left, width 7) as separate columns; draft pool entries carry `fv_continuous` | grep tests in `tests/test_cli_smoke.py` (CLI output) and `tests/web/test_prospect_display_phase5.py` (templates and `scripts/`): no "Upper tail", "UT", "If it works" or "best case"; the chip macro renders the stored chip (run, tooltip lines, seven segments, zero segment) | 1,668 / 1,668; clean; 0; 0 |
| `af46177` | **Docs.** README "How prospect grades work" placeholders filled with the built wording; steering (trade-analyst, draft-agent, beat-reporter); `trade_analysis_guide.md`; changelog | - | 1,668 / 1,668; clean; 0; 0 |
| `3745daf` | **Render-check fix.** Chart bar heights scale to the tallest bucket (the printed percentages unchanged; a 35 % bar was a thin sliver at full-scale 100 %); bar tooltips; `system_overview.md` verified line | - | 1,668 / 1,668; clean; 0; 0 |
| `93397c7` | **Render-check fix (bug from `4f0103b`).** The draft-board Upside header tooltip "on FV's 5-point grade" sat in a single-quoted JS string; the apostrophe was a syntax error ("Unexpected identifier 's'") that stopped the whole league-page script, so the prospect lists rendered no visible chips. Escaped as `&#39;`; `system_overview.md` verified line (the first run of this commit failed `check_docs --strict` on the template change; the bump was amended into it before anything else was built on it) | `tests/web/test_template_js_syntax.py`: every inline `<script>` in `web/templates/*.html` parses under `node --check` (Jinja stripped; skipped without node). 18 blocks pass; the pre-fix `league.html` fails | 1,686 / 1,686; clean; 0 (after the amend); 0. This commit and the STATUS commit after it are re-run as a chain (`suite_c5m7`, `suite_c5m8`) |

Golden copy: `data/baselines/golden-5m` (vMLB, PPL, eMLB) built from `af46177` with `build_golden.py`; the later commits are template / test only, so its data is current. **The display build changes no model value:** every `player_evaluation` column of `golden-5m` equals the gate session's `golden-rgnew` (`6cf46b1`, the engine §5n / §5o scored) in all three leagues (0 of 14,099 / 8,379 / 11,051 rows differ), so the scorecard holds for the final code.

### Render check (`data/baselines/phase5/display_render.md`, code `93397c7`)
Headless Chromium against a werkzeug server that served only the snapshot copies of `golden-5m` in `statsplusplus-wt-p5c/data` (each carries `.snapshot_copy_of_golden_5m`; the script refuses any other league dir). Values were read from the rendered DOM and compared with the stored `player_outcome_view` / `player_evaluation` rows. Screenshots: `data/baselines/phase5/display_shots/` (one per player, plus `vmlb_league.png`, `vmlb_prospect_list.png`, `vmlb_team57_farm.png`).

| league | players | match | examples (run, share) |
|---|---|---|---|
| vMLB | 12 (11 prospects + Moore) | 12 | Curry 55-60 (72 %); Rosner 55-60 (77 %); Davis 55 (56 %, one bar); Musser Bust-40 (59 %); Bloom Bust (66 %); Moore one "current grade" bar at 65+ (stored peak WAR 4.97) |
| PPL | 5 | 5 | Hall 65+ (53 %); Cohen 60-65+ (54 %); Coyle Bust-50 (60 %) |
| eMLB | 5 | 5 | Griffin 45-55 (60 %); Sampayo 50-60 (59 %); Park 50-55 (50 %) |

- **Mismatches: 0 of 22.** Run, the seven bar percentages, FV (to the point, as stored `fv_continuous` rounds), Upside and the middle half agree on every player.
- **Chips:** vMLB TB team page 15 rendered, 15 visible on the Player Development tab; vMLB league page 3,009 rendered, 100 visible on the Prospects tab (Top 100), no page errors. Before `93397c7`: 0 visible.
- **Observation (not changed):** a Bust share that prints as 0 % but is above zero still draws a full red chip segment (vMLB Rosner on the Top 100: Bust 0 %, red segment; Polizzi, Bust exactly 0, grey). The chart prints "0" over a zero-height bar, so the two surfaces agree on the number; the chip shows presence, not size.

### Decisions needed (Thomas)
1. The chip's Bust segment for a share above 0 that rounds to 0 % (red as now, or dim / grey below 0.5 %).

## 5n. Release-gate head-to-head scorecard (Session 122; gate session, report only; merged from `STATUS_gate.md`)

### Sources
- **New engine:** a clean `git archive` of model-branch `6cf46b1` in `data/baselines/release_gate/root_new` (the display build does not change model values).
- **Old engine:** `main` `f38bd0c` (`scorecard/old`).
- **Before smoothing:** an archive of `a177dd1` (274796e's parent) in `root_before`.
- **Copies:**
  - `scorecard/rgnewasof` (`gate4_build.py` + `gate4_post.py`)
  - `golden-rgnew` and `golden-rgbefore` (`build_golden.py`)
- **Reports:** `data/baselines/release_gate/{scorecard_new,release_gate,tier_surplus}.md`.
- **Scripts:** `release_gate_5n.py`, `tier_surplus_5n.py` and `tail_calib_5i.py` on `wip/smooth-outcomes`, run from the archive root.

> **Caveat (STATUS 3ll / 3mm, the §3a fielding caveat):** the as-of prospect evaluations used fielding ratings and listed positions from 1.5-2.6 seasons later. The as-of copies were rebuilt from `ratings_history`, which held no fielding then. Every hitter prospect result below carries this bias.

All scoring is on the following season. It uses season-level scoring (§3uu): realized WAR x L(ref) / L(season), with factors vMLB 0.972 / 0.973, PPL 0.839 / 1.176 and eMLB 1.059 / 1.022. eMLB is reference only. The scorecard report's header still names "branch 1612901", but the engine scored is `6cf46b1`.

### Step 1a: established players, next-season WAR
Cells show R² old -> new and the difference new - old with its paired bootstrap 90 % CI (1,000 draws).

| league | H | SP | RP |
|---|---|---|---|
| vMLB | .266 -> .570, +.305 [+.195, +.439] | .393 -> .457, +.065 [+.001, +.117] | -.401 -> .141, +.542 [+.189, +.964] |
| PPL | .310 -> .361, +.051 [-.065, +.176] | **.462 -> .411, -.051 [-.096, -.005]** | -2.010 -> .091, +2.101 [+.533, +5.090] |
| eMLB (ref) | .507 -> .554, +.048 [+.013, +.091] | .360 -> .374, +.014 [-.049, +.066] | -.684 -> .089, +.773 [+.469, +1.206] |

**Bias by stat-confidence band.** Mean actual - projected at stat confidence .95-1.00, new engine (old in brackets):

| role | vMLB | PPL |
|---|---|---|
| H | -0.06 (-0.78) | +0.20 (-0.50) |
| SP | -0.02 (+0.03) | +0.60 (+0.23) |
| RP | +0.01 (-0.67) | +0.26 (-1.56) |

Low-confidence relievers (vMLB, stat confidence < .30) run +0.49 (n 12). The full table is in `scorecard_new.md`.

### Step 1b: prospects within role
Each cell is the Spearman correlation of FV with the outcome, old -> new, then FV new - old with a paired 90 % CI. Floor-only and surplus correlations are in `release_gate.md`.

| league | pop | role | rating change | share of gap closed | MLB arrival |
|---|---|---|---|---|---|
| vMLB | org | hitters | .102 -> .079, **-.022** [-.031, -.012] | .071 -> .111, +.040 | .203 -> .232, +.029 |
| vMLB | org | SP | .091 -> .052, **-.039** [-.061, -.015] | .169 -> .120, **-.049** [-.072, -.027] | .246 -> .248, +.003 |
| vMLB | org | SP 17-21 | .134 -> .085, **-.049** | .168 -> .137, **-.031** | .113 -> .113, .000 |
| vMLB | org | SP 22-25 (recorded miss) | .014 -> -.032, **-.046** | .093 -> .054, **-.039** | .332 -> .339, +.007 |
| vMLB | org | RP | .123 -> .133, +.011 | .179 -> .169, **-.010** [-.029, +.010] | .298 -> .306, +.008 |
| vMLB | org | pooled (ref) | - | .108 -> .095, -.013 | .232 -> .230, -.002 |
| vMLB | amateur | hitters / SP / RP | +.019 / +.026 / **-.049** | +.020 / +.032 / **-.034** | - |
| PPL | org | hitters / SP / RP | - | - | .185 -> .223 (+.038) / .239 -> .257 (+.018) / .215 -> .223 (+.008) |
| PPL | amateur | SP | - | - | .082 -> .084, +.002 |
| eMLB (ref) | org | hitters / SP / RP | +.001 / -.007 / +.006 | +.031 / -.030 / -.053 | +.049 / +.007 / +.003 |

- **PPL** has no progress window (a 280-day snapshot gap), so MLB arrival is its only outcome.
- **Surplus within role** (vMLB org, old -> new):

  | role | rating change | gap closed | arrival |
  |---|---|---|---|
  | hitters | .087 -> .066 | .054 -> .063 | .234 -> .247 |
  | SP | .006 -> .039 | .134 -> .112 | .286 -> .263 |
  | RP | .060 -> .072 | .131 -> .145 | .330 -> .389 |

- **Floor-only** (current ratings, no development) leads FV on gap closed and arrival in every vMLB and PPL cell, as it did in §4a. For example, vMLB org SP gap closed: floor .191 vs FV .120.

### Step 1c: calibration (new engine)
**Development distribution** (scorecard §3). Each cell gives the share of realized next-season rating outcomes at or below the predicted P10 / P50 / P90. It is a range where realized values tie at "no change". The share inside P10-P90 is the P90 share minus the P10 share.

| league | group | growth P10 / P50 / P90 | revision P10 / P50 / P90 | largest miss | within +-10 |
|---|---|---|---|---|---|
| vMLB | hitters: batting tools | 9-14 / 39-56 / 83-84 % | 14-15 / 47-49 / 86-90 % | 5.5 | yes |
| vMLB | pitchers: stuff | 4-63 / 4-68 / 88 % | 6 / 19-87 / 86-90 % | 3.5 | yes |
| vMLB | pitchers: movement | 3-16 / 3-76 / 89-91 % | 7-8 / 29-83 / 71-86 % | 4.2 | yes |
| vMLB | pitchers: control | 2-31 / 3-80 / 90 % | 11 / 27-87 / 65-91 % | 0.8 | yes |
| PPL | all | not measurable (no window) | | | - |
| eMLB (ref) | movement / control | | | 18.0 / 19.6 | NO |

The vMLB pitcher rows use the PPL-only prior.

**Established WAR tails with season noise** (as in §5i). Noise of 1.30 / 1.05 / 0.69 is added for scoring only. The new engine's spread is its talent residual plus that noise. Cells give the share below P10 / above P90.

| league | H | SP | RP | SP / RP after IP-tier bias removal (report only) |
|---|---|---|---|---|
| vMLB | 5.3 / 6.6 (FAIL, low tail) | 13.0 / 14.5 | 7.8 / 15.6 (FAIL) | 11.6 / 10.1; 17.8 / 13.3 |
| PPL | 8.6 / 10.8 (pass) | 26.8 / 33.9 | 16.7 / 21.4 (FAIL) | 19.6 / 14.3; 19.0 / 14.3 |
| eMLB (ref) | 17.1 / 21.2 | 10.3 / 29.9 | 14.0 / 16.7 | 12.6 / 17.2; 17.5 / 15.8 |

These are identical to §5i v2. `6cf46b1` reproduces the v2 prototype's values; the only difference is the Acc=L removal, which no established player carries.

### Step 1d: consistency
Org prospects; mean surplus in $M by FV, hitters / pitchers, with the ratio in brackets.

| league | engine | FV 40 | FV 45 | FV 50 | pitcher share of prospect surplus | pitcher share of last-season MLB WAR |
|---|---|---|---|---|---|---|
| vMLB | old | 16.0 / 11.3 (1.41) | 45.7 / 35.7 (1.28) | 76.4 / 63.8 (1.20) | 34.4 % | 41.8 % |
| vMLB | new | 7.1 / 10.2 (0.69) | 30.3 / 33.7 (0.90) | 63.3 / 74.4 (0.85) | 26.1 % | 41.8 % |
| PPL | old | (0.40) | (0.86) | (1.05) | 22.7 % | 55.4 % |
| PPL | new | (0.54) | (0.74) | (0.83) | 35.7 % | 55.4 % |
| eMLB (ref) | old / new | (0.59) / (1.28) | (0.85) / (0.95) | (1.10) / (1.04) | 36.3 % / 42.7 % | 35.3 % |

### Pass rule (pre-declared, tasks.md)

| part | result |
|---|---|
| Established R² no worse than old within .02 in any league and role (a miss whose CI includes -.02 is reported, not blocking) | **pass with one reported miss.** PPL SP is -.051 [-.096, -.005]; the CI includes -.02, so it is reported. The CI's upper bound is below 0. Every other vMLB / PPL cell improves, by +.051 to +2.1. |
| Prospect rank correlation better or equal within role, vMLB and PPL (vMLB SP 22-25 is a recorded miss) | **FAIL in vMLB, beyond the recorded cell.** Org SP is worse at all ages, not only 22-25 (rating change -.039, gap closed -.049). Org hitters' rating change is -.022 [-.031, -.012]. Org RP gap closed is -.010 (its CI includes 0). Amateur RP is -.049 / -.034. Arrival is better or equal in every vMLB and PPL role, and PPL (arrival only) passes in every role. |
| Calibration within +-10 points | **pass in vMLB** (largest miss 5.5). PPL is not measurable; eMLB (ref) fails movement and control. |

The vMLB pitcher rating-change and gap-closed deficits predate the package. §4a had org pitchers at .109 -> .095 and .176 -> .118 at `153d85f`, and smoothing moved them up (§5i). This gate reads them within role for the first time.

### Step 2: prospect surplus by tier
From `tier_surplus.md`: `golden-rgbefore` (`a177dd1`) -> `golden-rgnew` (`6cf46b1`). Bands use each side's own FV; values in $M.

| league | FV band | n before / after | surplus before -> after | share before -> after | same players (before band) |
|---|---|---|---|---|---|
| vMLB | <= 35 | 9,773 / 9,524 | 1,034.7 -> 1,115.8 | 4.1 -> 3.9 % | 1,034.7 -> 2,017.8 |
| vMLB | 40 | 671 / 883 | 6,879.9 -> 8,301.9 | 27.0 -> 29.3 % | 6,879.9 -> 8,343.5 |
| vMLB | 45 | 273 / 307 | 8,796.7 -> 9,982.4 | 34.6 -> 35.3 % | 8,796.7 -> 9,227.2 |
| vMLB | 50 | 88 / 91 | 6,247.2 -> 6,441.6 | 24.6 -> 22.8 % | 6,247.2 -> 6,253.2 |
| vMLB | 55+ | 23 / 23 | 2,487.2 -> 2,451.4 | 9.8 -> 8.7 % | 2,487.2 -> 2,451.4 |

**FV <= 40 share of total prospect surplus:**

| league | total $M before -> after | share before -> after | by type |
|---|---|---|---|
| vMLB | 25,445.7 -> 28,293.2 | **31.1 -> 33.3 % (+2.2 pp)** | hitters +2.2 pp, pitchers +1.1 pp |
| PPL | 92.9 -> 101.9 | **29.7 -> 29.6 % (-0.0 pp)** | hitters +0.7 pp, pitchers -0.9 pp |
| eMLB (ref) | 11,132.8 -> 13,917.9 | 58.5 -> 60.2 % (+1.7 pp) | hitters +4.9 pp |

PPL by own band (<= 35 / 40 / 45 / 50 / 55+): 3.4 / 24.2 / 35.0 / 22.1 / 8.3 -> 2.7 / 27.5 / 38.7 / 24.6 / 8.3.

- **By the before Bust band:**
  - vMLB hitters: 0 % +2 %, 30-60 % +13 %, 60+ % +56 % ($1,975.8M -> $3,090.9M).
  - vMLB pitchers: 60+ % +50 %.
  - PPL 60+ %: hitters +29 %, pitchers +27 %.
- **The 20 largest $ gainers** are starters with FV 35-40, floor WAR about 0 and Bust 60-90 %:

  | league | player | detail | surplus $M |
  |---|---|---|---|
  | vMLB | Campbell | SP 25, floor 0.26, Bust 76.8 -> 64.3 | 7.0 -> 13.5 |
  | vMLB | Jamie Smith | SP 26, FV 35 -> 40, Bust 88 -> 71 | 3.9 -> 10.1 |
  | vMLB | Sterner | SP | 13.5 -> 19.4 |
  | vMLB | Fleming | SP | 13.6 -> 19.5 |
  | PPL | Archuleta, Braxton, Kelly | SP 23-24, FV 45 | +0.01 each |

- **Flag** (FV <= 40 share rises by more than 5 pp in vMLB or PPL): **no flag.** vMLB +2.2 pp, PPL -0.0 pp. Holding the cohort fixed, the before-FV <= 35 group's surplus roughly doubles in vMLB ($1.03B -> $2.02B). Part of that group moves into the FV 40 band, so the own-band share barely changes.

### Step 3: drafts (not applied to the docs)

**Release notes (draft):**
- **Prospect outcomes are smoother and wider.** Every prospect's outcome distribution now carries the measured gap between what ratings predict and what players produce. That gap is 0.73 WAR per 600 PA for hitters and 0.050 WAR per 9 IP for pitchers, scaled to playing time and reduced once a player has an MLB record. Finished prospects no longer show a single spike, and outcome bars no longer drop from 100 % to 0 % in one step.
- **FV can move up slightly.** FV is the expected grade, counting the chance he doesn't make it, so a wider spread can raise it. The rise is at most about two points, for depth prospects. The FV-bucket chart and the Career Outcome panel read the same distribution.
- **Prospect surplus rises about 10 %** (vMLB / PPL). Most of the rise is the option value of seasons a player could still have above replacement, and it lands mainly on FV 35-40 starters. The share of surplus held by FV 40 and below changes by under 3 points.
- **Next-season WAR projections are more accurate.** The new projection beats the old one in every vMLB and PPL role except PPL starters (R² .462 -> .411).
- **No accuracy penalty.** Scouting accuracy (Acc=L) no longer lowers FV; it had no measured effect on development.

**`evaluation_model_findings.md`, replacing the Session 79 tables (draft):**

| measure | league | old engine (`f38bd0c`) | release (`6cf46b1`) |
|---|---|---|---|
| Next-season WAR R², hitters | vMLB / PPL | .266 / .310 | .570 / .361 |
| Next-season WAR R², starters | vMLB / PPL | .393 / .462 | .457 / .411 |
| Next-season WAR R², relievers | vMLB / PPL | -.401 / -2.010 | .141 / .091 |
| Prospect FV vs MLB arrival (Spearman), org hitters / SP / RP | vMLB | .203 / .246 / .298 | .232 / .248 / .306 |
| Prospect FV vs MLB arrival, org hitters / SP / RP | PPL | .185 / .239 / .215 | .223 / .257 / .223 |
| Prospect FV vs share of gap closed, org hitters / SP / RP | vMLB | .071 / .169 / .179 | .111 / .120 / .169 |
| Development calibration (largest miss, P10 / P50 / P90) | vMLB | - | 5.5 points |
| Pitcher share of prospect surplus (MLB WAR share) | vMLB / PPL | 34.4 / 22.7 % | 26.1 / 35.7 % (41.8 / 55.4 %) |

- Method: season-level scoring (the scored season's WAR scaled to the reference season's league level), as-of copies, paired bootstrap CIs, and the fielding caveat above.
- Floor-only (current ratings, no development) still out-ranks FV on gap closed and arrival; FV adds development on top of that floor.

### Decisions needed (Thomas)
1. **Prospect within-role rule.** It fails in vMLB beyond the recorded SP 22-25 cell:
   - org SP rating change and gap closed are worse at every age;
   - org hitters' rating change is -.022, and its CI excludes -.02 only at the upper end;
   - amateur RP is worse.

   Record these as known misses and release, or hold for the pitcher-prospect ranking work. The deficit predates smoothing.
2. **PPL SP established R²** is -.051 (CI [-.096, -.005], which includes -.02). Accept it as reported under the CI rule.
3. **Season-noise tails** (not in the pass rule): vMLB hitters' low tail and relievers' high tail miss, as in §5i. Keep them as release notes, not blockers.
4. **Surplus by tier:** no flag. Accept the roughly 10 % prospect surplus rise for the release.
5. **Drafts:** approve the release-note and findings drafts above, or edit them.

## 5o. Prospects scored on value, within role (Session 122; gate session, report only; merged from `STATUS_gate.md`)

**Setup.**
- **Builds:** the same as §5n: the new engine = clean archive of `6cf46b1` (`release_gate/root_new`), the old engine = `main` `f38bd0c` (`scorecard/old`), the as-of copy = `scorecard/rgnewasof`.
- **Report:** `data/baselines/release_gate/value_gate.md`.
- **Script:** `value_gate_5o.py` on `wip/smooth-outcomes`, run from the archive root.
- **Fielding caveat** (§3a / §3ll): it applies to every hitter row.
- **Population:** the scorecard's prospects (non-MLB, graded by both engines, stat confidence < .5).
- **Role:** the new engine's as-of bucket.
- **Ranking keys:** FV is the shared ranking key. Paired 90 % bootstrap CIs (400 draws) are given for FV new - old and surplus new - old.

**Outcomes.**
- (a) MLB arrival in the scored season.
- (b) Realized value in the scored season: MLB WAR if he reached MLB, else 0 (replacement).
- (c) Realized WAR rate for those with an MLB line (50+ PA per 600 PA; 15+ IP per role IP, 180 SP / 65 RP by usage).
- (d) The starters' split by role change and by as-of gap.

### Step 1: value outcomes, org prospects (Spearman)

| league | role | outcome | n (non-zero) | FV old | FV new | surplus old | surplus new | floor old / new | FV new - old [90 %] | surplus new - old [90 %] |
|---|---|---|---|---|---|---|---|---|---|---|
| vMLB | hitters | (a) arrival | 3,355 (93) | .203 | .232 | .234 | .247 | .251 / .250 | **+.029** [+.023, +.036] | +.013 [+.004, +.022] |
| vMLB | hitters | (b) value | 3,355 (93) | .101 | .110 | .121 | .123 | .107 / .108 | **+.009** [+.001, +.016] | +.002 [-.008, +.012] |
| vMLB | hitters | (c) rate | 79 | .502 | .550 | .514 | .542 | .540 / .556 | +.048 [-.020, +.115] | +.029 [-.024, +.090] |
| vMLB | SP | (a) arrival | 1,109 (27) | .246 | .248 | .286 | .263 | .264 / .262 | **+.003** [-.002, +.007] | -.023 [-.030, -.015] |
| vMLB | SP | (b) value | 1,109 (27) | .156 | .155 | .180 | .164 | .169 / .166 | **-.001** [-.006, +.004] | -.016 [-.023, -.007] |
| vMLB | SP | (c) rate | 23 | .272 | .200 | .331 | .295 | .137 / .052 | -.073 [-.297, +.154] | -.036 [-.268, +.205] |
| vMLB | RP | (a) arrival | 1,348 (51) | .298 | .306 | .330 | .389 | .316 / .308 | +.008 [+.002, +.014] | +.059 [+.035, +.085] |
| vMLB | RP | (b) value | 1,348 (51) | .103 | .105 | .131 | .155 | .101 / .098 | +.002 [-.003, +.008] | +.024 [-.001, +.051] |
| vMLB | RP | (c) rate | 45 | -.075 | -.094 | .154 | -.019 | -.115 / -.134 | -.019 [-.218, +.159] | -.173 [-.526, +.167] |
| PPL | hitters | (a) / (b) | 1,301 (48) | .185 / .041 | .223 / .025 | .159 / .063 | .201 / .044 | .235 / .022 | +.038 [+.024, +.053] / -.016 [-.031, -.001] | +.042 / -.019 |
| PPL | SP | (a) / (b) | 478 (12) | .239 / .050 | .257 / .047 | .237 / .051 | .229 / .052 | .261 / .051 | +.018 [+.002, +.033] / -.004 [-.020, +.014] | -.008 / +.001 |
| PPL | RP | (a) / (b) | 457 (12) | .215 / -.026 | .223 / -.030 | .206 / -.002 | .205 / -.031 | .232 / -.018 | +.008 / -.004 [-.020, +.011] | -.001 / -.029 |
| eMLB (ref) | hitters / SP / RP | (b) value | 3,576 / 1,744 / 1,303 | .042 / .070 / .030 | .044 / .072 / .033 | | | | +.003 / +.002 / +.003 | -.016 / -.013 / +.056 |

- **Amateurs** have 0-1 arrivals per league (no information). PPL rates have n of 21 or fewer.
- **The outcome is mostly arrival.** Value (b) has only 27 non-zero vMLB starters and 93 hitters.
- **(c) is too small to read:** n 23 starters, with a CI of ±.22.

**(d) Starters.**
- **Role change.** No later projected role is available for non-arrivals: the later copy labels 1,655 of 1,657 as-of SP prospects as starters (game role 11; its evaluation bucket says the same). Among those who reached MLB, 10 of 27 (vMLB) and 6 of 13 (PPL) were used in relief, too few to split.
- **By as-of gap,** value (b), FV old -> new:

| league | gap <= 6 | gap 6-16 | gap > 16 |
|---|---|---|---|
| vMLB | n 283 (20 arrivals): .232 -> .207, -.025 [-.056, +.003] | n 369 (6): .136 -> .137, +.001 | n 457 (1): .081 -> .081, .000 |
| PPL | n 97 (7): .094 -> .074, -.020 [-.106, +.066] | n 180 (3): .074 -> .075, +.001 | n 201 (2): .001 -> .002, +.001 |

  The value outcome lives almost entirely in the small-gap, near-ready starters. There the new FV is -.025, with a CI that includes 0 and -.02.

**Decomposition** (vMLB org starters, the new engine's stored distribution, Spearman with value (b) / arrival; reported for completeness, the flaw branch is not triggered):

| step | value (b) | arrival (a) |
|---|---|---|
| floor WAR (spine at current) | .159 | .250 |
| ceiling WAR (spine at potential) | .133 | .215 |
| distribution mean | .155 | .249 |
| median | .156 | .249 |
| FV new / FV old | .156 / .155 | .249 / .249 |
| floor-only composite | .166 | .262 |

PPL: floor .047, ceiling .041, mean .046, FV .047 (value). Each step ranks within .01 of the floor except the ceiling.

### Step 2: verdict (pre-declared)
- **Rule:** if FV new >= old - .02 within role on (a) and (b) in vMLB for starters and hitters, the rating-change miss is an outcome mismatch and the gate passes on value.
- **Starters:** (a) +.003, (b) -.001.
- **Hitters:** (a) +.029, (b) +.009.
- **Not triggered:** the flaw branch (new < old - .02 on (b) for starters, CI excluding -.02).
- **Verdict: outcome mismatch; the gate passes on value.** The §5n within-role rating-change miss (vMLB SP -.039, hitters -.022) and the SP gap-closed miss (-.049) are recorded as an outcome mismatch.

**Evidence:**
1. On value, the new FV ranks vMLB starters as the old FV does (-.001 [-.006, +.004]), and hitters better (+.009 [+.001, +.016]).
2. The one-year rating outcomes reward the raw gap, not value. The floor-only baseline is negative on rating change (vMLB org SP -.039 / -.031, hitters -.021, §5n) yet the best single predictor of value and arrival (SP .166 / .262).
3. Among the new distribution's steps, the ceiling (the term the old FV leaned on) is the weakest predictor of value: .133 vs floor .159. The new FV moves the ranking toward the measured value predictor, which costs it on gap-driven rating outcomes.
4. In PPL, every role passes on arrival. Value (b) is within -.02 for every role, with hitters at -.016 [-.031, -.001].

**Caveats (reported, not part of the verdict):**
- **Starter surplus** ranks worse on value than the old surplus: vMLB SP (b) -.016 [-.023, -.007], (a) -.023 [-.030, -.015]. eMLB shows the same direction. FV is the ranking key, and surplus adds the smoothing's option value on FV 35-40 starters (§5n Step 2). That likely reshuffles low-tier starters, and it is worth a look before surplus is used to rank pitcher prospects.
- **Sample size:** the value outcome has few non-zero values (27 vMLB starters reached MLB). The verdict rests on arrival-dominated ranking, and the realized-rate check (c) is too small to confirm it either way.

### Decisions needed (Thomas)
1. **Accept the verdict:** the vMLB within-role rating-change and gap-closed misses are an outcome mismatch, and the gate passes on value (FV within -.02 on arrival and value for starters and hitters).
2. **Starter surplus:** its ranking on value (vMLB -.016 / -.023 vs old) is a known release note, or a follow-up item to check the low-tier starter option value.
3. **Re-score (c) realized WAR rates** when a second post-as-of season is available, since the n is 23 starters today.

## 5r. Decisions after §5m / §5n / §5o; chip Bust fix, accuracy tables, history fold (Session 122; model branch, then the folded branch)

### Decisions (Thomas, by the §5r brief and its redirect)
- **§5n / §5o:** the verdict is accepted (the gate passes on value). The PPL SP established R² drop (-.051 [-.096, -.005]) is accepted as a known miss tied to the playing-time item. The season-noise tails, the starter surplus ranking on value (vMLB -.016 value / -.023 arrival) and the FV <= 35 surplus doubling are release notes, not blockers. The surplus rise is accepted.
- **Chip Bust segment (§5m decision 1):** the red segment is hidden (drawn dim, as an empty segment) when the Bust share is below 0.5 %, so it matches the printed 0 %.
- **Release notes:** the gate session's draft (`data/baselines/release_gate/release_notes_draft.md`, §5q; that STATUS text was written after `STATUS_gate.md` was merged and deleted, and is lost) gets two edits: the History bullet "Leagues that store injury proneness see development changes on the player page again." and quotes around the UI text "Run a refresh to compute odds" in the first After updating bullet. **Approval follows Thomas's local testing** (redirect): no merge into `main`, no `release.py prepare`, no version bump, no tag this round.
- **Findings tables:** rebuilt from §5n / §5o (the lost §5p / §5q text is not needed).

### Step 1: commits (`model/outcome-distribution`)

| commit | content | tests | suite (fwd / rev), mypy, `check_docs --strict`, allow-list |
|---|---|---|---|
| `5e47918` | Chip segments carry a `zero` flag (`outcome_view.chip`): the Bust segment is `zero` below 0.5 %, the others when empty; the macro and the league-page JS read it. `system_overview.md` macro row; changelog | `test_chip_bust_segment_is_dim_when_bust_prints_as_zero` (0, 0.4, 0.49 % dim; 0.5, 12 % red; other segments dim only when empty); the macro test fixture carries the flag | 1,691 / 1,691; clean; 0; 0 |
| `cf589a2` | `evaluation_model_findings.md` Model Accuracy replaced: the §5n established next-season WAR R² table (old `f38bd0c` vs new `6cf46b1`, paired 90 % CIs, the last-season-WAR no-model column from `release_gate/scorecard_new.md`) and the §5o within-role value table (FV old / new with CI, floor-only, surplus old / new with CI), each with its baseline commits and the fielding caveat; the Session 79 margin-of-error table kept, marked historical. Registry row; the re-validation task removed from `task_list.md`; changelog | - | 1,691 / 1,691; clean; 0; 0 |

### Step 2: history fold (`model/outcome-distribution-folded`, worktree `statsplusplus-wt-fold`)
Non-interactive rebase onto the branch base `ea6fc55` (`GIT_SEQUENCE_EDITOR` = `data/baselines/scorecard/jobs/p5r_fold_seq.py`), on the new branch only; `model/outcome-distribution` is untouched at `cf589a2`. 271 -> 268 commits. **`git diff model/outcome-distribution model/outcome-distribution-folded` is empty.** The two Step 1 commits keep their trees (`3391632` = `5e47918`, `3c9af53` = `cf589a2`).

| fold | result |
|---|---|
| `681c959` (all three saturation anchors on PA >= 500) into `a1324f4` (top only) | `c6a52c1`: `pick 681c959` + `fixup -C a1324f4` (a1324f4's message; no commit carries the all-three fit). One mechanical STATUS conflict: a1324f4's decision paragraph sits inside `97f2473`'s section. The combined commit keeps 681c959's STATUS; an `exec` right after `97f2473` sets STATUS to a1324f4's, and that commit's tree then equals the original a1324f4's (checked in the rebase, `git diff --quiet a1324f4`) |
| `01a5db5` into `31d5d39` | **Not as briefed (code conflict).** `01a5db5` patches the usage-factor block that `ff3b251` adds, and `ff3b251` lies between them; the architecture fix of `31d5d39` (`playing_time_report.py` no longer naming `tool_weights.json`) is in `ff3b251` and imports `data.usage_factor`, which `ff3b251` introduces. Folded instead into `ff3b251`, the commit it fixes (`724a92f`, adjacent, no conflict). `31d5d39` still fails the architecture test on its own (1 failed, 8 passed), as before the fold |
| `039f5bc` (`fixup!`) into `0861286` | `9dba6df`, no conflict |

Per-commit checks on the rewritten commits (scratch worktree `statsplusplus-wt-foldcheck`, `p5r_fold_checks.sh`):

| commit | mypy | `check_docs --strict` | architecture |
|---|---|---|---|
| `c6a52c1` (fold 1) | clean | 0 | 7 passed |
| `724a92f` (fold 2) | clean | 0 (see note) | 9 passed |
| `9dba6df` (fold 3) | clean | 0 (original `0861286`: 1) | 9 passed |

Note: the rebase gave every rewritten commit nearly the same committer date, so `check_docs` (which compares commit dates) cannot see "code newer than doc" between neighbouring commits on the folded branch; its pass on `724a92f` is not evidence (the original `ff3b251` flags six docs). The tip passes on content.

### Decisions needed (Thomas)
1. The `01a5db5` fold target (`ff3b251` instead of `31d5d39`), and `31d5d39` failing the architecture test on its own (fixing it in history means writing a new change into that commit).
2. Release-note approval after local testing.

## 5s. Candidate branch: main's fixes carried onto the model code; local-test setup (Session 122; `rc/outcome-distribution`)

### Decisions (Thomas, by the §5s brief)
- **Accepted:** `01a5db5` folded into `ff3b251` (not `31d5d39`). **`31d5d39` failing the architecture test on its own is a pre-existing state** (its fix lives in `ff3b251` and imports a module `ff3b251` adds); recorded, not rewritten.
- The `check_docs` date caveat on rewritten commits is noted; the tip check is what counts.
- Still no release: no `release.py`, no version bump, no tag, nothing pushed, `main` unmoved (`39e03c9`). Release-note approval follows local testing (§5r).
- **Authorization (this round):** after backups and a passing dry run on copies, the main checkout may be switched to `rc/outcome-distribution` and the live leagues refreshed with `--force`.

### Step 1: the merge (`1193fe7`, parents `49b8c18` = `main` + `fix/snapshot-deltas-text`, and `7c76e6d`)
Every conflict kept the branch's model code and re-applied the intent of main's fix (full list in the merge message):

| file | main fix | resolution |
|---|---|---|
| `web/player_queries.py` (3 hunks) | `408bf2e` fallback surplus | branch side (stored value path); intent re-applied: `_prospect_surplus_detail` (main's signature) over the batch model's `evaluate(..., Overrides)` (`_evaluate_unstored`, `_surplus_detail_of`; imports through `utils.positions` and the service facade); `get_player` values a minor leaguer with no stored evaluation on the fly, not stored |
| `web/queries.py` | `408bf2e` player-card NameError | branch side: buckets through `service.player_inputs`; no `assign_bucket` call left |
| `scripts/trade_calculator.py` | `12a8d76` what-if crash | branch side: `evaluate(..., Overrides)` |
| `web/api_routes.py` | `12a8d76` draft-detail bucket | branch side: `service.player_inputs` |
| `src/statsplusplus/utils/positions.py` | `12a8d76` | clean merge: `bucket_for_ratings_row` kept with its test |
| `tests/test_cli_smoke.py` | `12a8d76` what-if case | branch side (already carries main's case) |
| `src/statsplusplus/data/fv_calc.py` | `f38bd0c` named insert columns | branch side; intent re-applied in `_store_evaluations`: all four stored-row inserts name their columns; an older DB gets the new columns from `init_schema` |
| `src/statsplusplus/data/db.py` | `39e03c9` affiliate MLB views | branch side; **the branch already carries `39e03c9`** (each piece present once; `refresh.py` merged clean, equal to the branch) |
| 8 docs | verified lines, changelog | mechanical: branch side; one changelog bullet for main's Session 117 fixes as carried |

Tests: `tests/test_player_fallbacks.py` (main's two assertions with an `eval_league` fixture for the batch model's context, plus a page-level check that fails without the fallback), `tests/models/test_bucket_for_ratings_row.py` (main, unchanged), `tests/test_fv_calc_named_columns.py` (new: a table extended by another version and an older schema after `init_schema`; the first fails on the branch's positional inserts). The first merge commit (`3a395b8`) failed the architecture test (the new helper imported `data.player_inputs` from the web layer); fixed through `utils.positions` / the facade and amended into the unpushed merge, so no commit carries the failure.

### Step 2: checks on `1193fe7` (worktree `statsplusplus-wt-p5test`)
- Suite **1,701 passed / 1 skipped** in both orders; mypy clean; `check_docs --strict` 0; architecture allow-list 0.
- **Golden:** `golden-5s` built from the rc code on `golden-5m`'s inputs (`baseline-s112/frozen`); every column of `player_evaluation`, `player_outcome_view`, `player_value_path` and `player_outcome_points` against `golden-5m`: **0 rows differ, 0 unmatched**, all three leagues (`p5s_golden_diff.py`). Main's fixes change no model value.
- **Render** (`data/baselines/phase5/display_render_rc.md`, snapshot copies of `golden-5m`): 22 of 22 players match, 0 mismatches; TB farm chips 15 visible; Prospects tab 100 chips visible, no page errors.

### Step 3: backups (`data/baselines/pre_rc_backup/`, app running; sqlite3 online backup API, no sqlite3 CLI on the box)
`quick_check` ok and row counts equal to live: emlb players 45,884 / player_evaluation 11,318; ppl 32,730 / 9,081; vmlb 70,202 / 14,201; each league's `config/` and `app_config.json` copied. The live DBs were on `main`'s schema (no `model_epoch`). Rollback recipe: `data/baselines/pre_rc_backup/ROLLBACK.md`.

### Step 4: dry run on copies (`data/baselines/pre_rc_dryrun/`, rc code, no API calls)
`init_schema` -> calibrate -> engine -> fv_calc via `eval_baseline._run_pipeline` (league pinned to the copy): **pass** in all three. emlb 73 s, ppl 80 s, vmlb 108 s; migration ran on the live schema; every `player_evaluation` row at epoch 1; `player_outcome_view` rows = the graded-with-distribution count (8,280 / 7,055 / 10,709), epoch 1. The live DBs were unchanged afterwards (no `model_epoch` column).

### Step 5: switch and refresh
- App stopped: `.venv/bin/python3 web/app.py` (PID 1034, reloader child 1038; `app.run(debug=True, port=5001)`). The rc worktree was detached at `1193fe7` so the main checkout could take the branch; the main checkout's tree was clean.
- Refreshes (`python -m statsplusplus.data.refresh --force`, logs `pre_rc_backup/refresh_<league>.log`, `p5s_refresh_live.sh`): each exited 0 on the first attempt, no rate limit. Per league: epoch 1 on every row, `player_outcome_view` rows = the graded count, refresh lock released, `quick_check` ok.

| league | duration | player_evaluation | graded (outcome view) | game date |
|---|---|---|---|---|
| emlb | 4 m 13 s | 11,324 | 8,277 | 2034-08-25 -> 2034-08-28 |
| ppl | 4 m 7 s | 9,081 | 7,055 | 1956-05-28 (unchanged) |
| vmlb | 4 m 36 s | 14,201 | 10,709 | 2035-07-27 (unchanged) |

- Each log has one warning: the StatsPlus ratings CSV carries new columns (emlb `ArmSlot`, `FBType`, `G/F`, `GBType`, `PotVel`; ppl `G/F`; vmlb `G/F`, `Ovr`, `Pot`, `Prone`; counts 118 / 128 / 131 against the known 113 / 126 / 127). Columns are read by name; the newest snapshot's key columns (ovr, pot, contact, power, eye, stuff, movement, control, stamina, C / SS / CF) have the same means and null shares as the backup's (`p5s_ratings_sanity.py`), so nothing shifted. The client is the same on `main`. **Follow-up:** add the new formats to `_RATINGS_KNOWN_FORMATS`.
- `active_league` restored to `emlb`. The app was not restarted.

### Decisions needed (Thomas)
1. Local testing on `rc/outcome-distribution` (start: `.venv/bin/python3 web/app.py` from the main checkout), then release-note approval.
2. The ratings-CSV format follow-up (known formats), this release or later.

## 5v. Eye-test spot checks of the rc output (gate session, report only; merged from `STATUS_gate.md`)

**Data.** The three live league.db files (rc model, refreshed) were copied with the sqlite3 backup API to
`data/baselines/eyetest_rc/<lg>/league.db`, together with `config/`; all work used these copies. The old model is
`data/baselines/pre_rc_backup/<lg>/league.db`. vMLB (2035-07-27) and PPL (1956-05-28) have the same game date in old
and new, so for them the diff is a pure model diff. eMLB moved 3 days (2034-08-25 to 08-28), so it is reference only.
**Code.** rc `faa3830` (`rc/outcome-distribution`), unchanged. The research scripts are
`scripts/research/eyetest_{copy,5v,classify,pitchers,spotcheck}_5v.py` on `wip/smooth-outcomes`.

**Pre-declared cutoffs.** These were written in `data/baselines/eyetest_rc/README.md` and the `eyetest_5v.py` header
before any result was read:
- Young = age ≤ level median − 2; old = age ≥ level median.
- Tools are on the 20-80 scale. Below average < 45, strong ≥ 55, elite potential ≥ 70.
- RAW = 3 of 4 hitter tools, or 2 of 3 pitcher tools, below 45, with no 70 potential. Expected: FV 40-45 and
  Upside − FV ≥ 6.
- ELITE-RAW expected: Upside − FV ≥ 6.
- ADVANCED = 2 or more current tools ≥ 55. Expected: FV ≥ 50 and risk Low/Medium.
- NEAR-READY = old with a gap ≤ 4. Expected: |fvc − composite| ≤ 5 and risk Low.
- Flagged: an org top-10 FV-vs-surplus disagreement of 3 or more ranks; an MLB |projected WAR − last-3 (5/4/3)| of 2.0
  or more; a pre-arb star (peak_war ≥ 4.2) outside the top 30 surplus; an FA with surplus; an arb player priced at
  current salary only; a player aged 33+ whose path war_rate rises by more than 0.05 from year 0 to year 1.

**Honesty note.** The classification rules in the `eyetest_classify_5v.py` header were written after the data was
seen. Most of them turn a flag into EXPECTED. Each rule names its mechanism, and none changes a number. Read the
EXPECTED counts with that in mind.

**List shape (readings only).**
- vMLB Top 100: FV 45 34 / 50 50 / 55 16; 8 pitchers (1 RP); mostly AAA hitters aged 22-24.
- PPL: FV 50 80 / 55 19 / 60 1; 40 SP.
- eMLB: FV 45 69 / 50 25 / 55+ 6; 38 SP; 35 ELITE-RAW and 26 RAW (a young pool).
- vMLB fallers are relievers (Sergio Rodriguez rank 61→1276, Zinkan, Doar, Eastman). Cause: reliever WAR on the
  absolute ladder.
- vMLB risers are AAA hitters aged 23-25 with unchanged composite and ceiling (Al Wiles 761→88, Kaden Jackson,
  Kevin Mead). Cause: measured development paths, with the discount applied only to the remaining gap.

**Team check** (Spearman / r, summed projected MLB WAR vs win %):

| league | n | new | old |
|---|---|---|---|
| vMLB | 30 | .501 / .557 | .485 / .555 |
| PPL | 16 | .706 / .710 | .698 / .554 |
| eMLB | 34 | .847 / .867 | .809 / .838 |

The new model is equal or better in all three leagues.

**Flag counts by class.** No pre-arb-star, FA-surplus or 33+-improve flag fired. Surplus is stored floored at 0, so
the bottom 15 by surplus are zeros (for example Red Ditt, eMLB: 8.1 WAR on a $56.5M salary).

| league | archetype EXP / KNOWN | org order EXP / KNOWN | WAR gap EXP / KNOWN | UNEXPLAINED |
|---|---|---|---|---|
| vMLB | 65 / 5 | 12 / 28 | 7 / 6 | 32 |
| PPL | 18 / 0 | 6 / 6 | 4 / 21 | 6 |
| eMLB | 35 / 2 | 7 / 10 | 3 / 9 | 54 |

Each KNOWN flag names a recorded item:
- defense re-measure: RAW catchers, and RAW hitters with composite ≥ 50;
- surplus multiplier stack audit: ceiling-keyed scarcity table, m ≤ 0.6;
- low-tier starter option value (§5n/§5o): high surplus at FV ≤ 40, or Bust ≥ 30 %;
- playing-time variance: part-time players and starter innings;
- season-noise / upstream top tail: last-3 ≥ 8;
- pitcher path decision: offsets for pitcher NEAR-READY.

**UNEXPLAINED: one item, a candidate bug that predates rc.** An `ctrl_type='arb'` player gets a flat league-minimum
salary in every path year.
- Mechanism: `data/evaluation_run.py` (around lines 425-475) sets ctrl_type and years_ctrl but never passes
  `pre_arb_years`. `compute_player_value` therefore keeps its default of 3. With years_control ≤ 3, every year takes
  the `yr < pre_arb_years → min_sal` branch.
- The same pattern is on `main` (`fv_calc.py:663/672`), so rc did not introduce it.
- Size: the flagged sums are vMLB 32 players / $719M (84 arb players in total) and eMLB 54 / $740M. The largest case
  is Bobby Willison (DET SS, 23) at $112.4M. PPL has 6 players on a flat $7,000 via `arb_salary_perpetual`, with
  negligible impact ($0.2M).
- First diagnostics: (1) re-run Willison with `pre_arb_years=0` and compare the path salaries and surplus;
  (2) for PPL, compare `arb_salary_perpetual` with actual PPL arb salaries.

**Spot-check lists** (top 5 of the Top 100, named players, 2 per archetype, the 3 largest UNEXPLAINED, 2 KNOWN
multiplier-stack cases, the 2 largest WAR gaps, 2 risers, 2 fallers, the top 2 MLB by projected WAR):
`data/baselines/eyetest_rc/{vmlb,ppl,emlb}_spotcheck.md`, with 24 / 24 / 22 players.
- Rosner has graduated (MLB, composite 53, ceiling 62, 2.7 WAR, $108.2M).
- Musser is FV 40 (42.1) at age 26, so he is outside `prospect_fv`; surplus $13.5M.
- Hall (PPL) is in the draft pool: FV 60 (58.1), ceiling 80.

**Decisions needed (Thomas).** (1) The arb pre_arb_years bug: fix it before release, or record it as a known issue
that predates rc. (2) Whether to run the PPL perpetual-arb salary check now or later.

## 5v-b. PPL perpetual arb: why the 6 flagged players price at the minimum (gate session, report only; merged from `STATUS_gate.md`)

**Data and code.** Read-only on `data/baselines/eyetest_rc/ppl/` (game year 1956, $/WAR $19,783, minimum $7,000).
The script is `scripts/research/eyetest_perp_arb_5vb.py` (`wip/smooth-outcomes` `6fc5c72`), and its output is
`data/baselines/eyetest_rc/ppl_perp_arb_5vb.md`. rc is unchanged.

**Path.** In `compute_player_value`, the perpetual branch (`elif perpetual_arb`) comes before `yr < pre_arb_years`.
So the `pre_arb_years` default that breaks standard-arb players in 5v does not touch PPL. PPL years always go through
`arb_salary_perpetual`.

**Cause: the inputs. The function is not the problem.** `evaluation_run.py` calls `compute_player_value` with
`perpetual_arb=True` but drops two inputs:
1. It passes no `perp_model`, so the function runs on its default constants: k 2400, discount 7.0, ceiling_pct 0.35.
   The league's calibrated `ARB_SALARY_MODEL` in `model_weights.json` is never used: k 2561, discount 4.0,
   ceiling_pct 0.588, n 245, R² 0.61.
2. It passes no career-WAR start, so `career_war` is `cum_war`: the projected path WAR only, starting from 0.

The growth term pays nothing until career WAR clears the discount. With a 0 start and a 7.0 discount, a 2-3 year path
almost never clears it. Priced the pipeline's way (career WAR 0, default constants), all 184 actual PPL arb players
come out at the minimum (184 of 184). The web service path, `evaluation/service.py` (`_perp`), passes both inputs, so
the batch surplus and the player-page salary disagree. Main has the same pattern (`fv_calc.py:727`), so rc did not
introduce it.

**Actual PPL arb-year salaries** (3-5 completed service years, 1-year major deal above the minimum, n 184), compared
with the fully fed model D (calibrated model + actual career WAR):

| career WAR | n | actual (median) | D predicted | pipeline style | D at the minimum |
|---|---|---|---|---|---|
| < 0.5 | 97 | $10,000 | $7,000 | $7,000 | 97 |
| 0.5-4 | 32 | $11,500 | $7,000 | $7,000 | 32 |
| 4-10 | 32 | $15,232 | $10,403 | $7,000 | 11 |
| 10+ | 23 | $24,000 | $22,113 | $7,000 | 1 |

Caveat: many players in the < 0.5 band (pids 32xxx) have no MLB-view WAR, probably because their history sits in a
co-resident league that the `mlb_*` views exclude. Read that band as a lower bound.

**Model form (secondary, by design).** Even when fully fed, the model pays the minimum to anyone under about 4 career
WAR, while PPL pays them 1.4-1.6× the minimum. The growth term is zero below the discount, and the fit used career
WAR ≥ 0.5. This matters far less than the dropped inputs.

**The 6 flagged players** (path salary per year):

| player | career WAR | pipeline | D (calibrated + career) |
|---|---|---|---|
| Kost, Wilson, Parsons | 0.5-1.2 | $7,000 | $7,000 (correct under the model's form; the actual salaries are $7,500) |
| Dieckman | 2.3 | $7,000 | $7,000 / $7,402 |
| Santamaria | 5.0 | $7,000 | $12,133 / $14,093 |
| Munoz | 3.8 | $7,000 | $11,536 / $14,553 / $17,009 |

The surplus impact is small: about $5-25K per player, against a total PPL arb-flagged surplus of about $0.2M. The
paths are currently priced at $0.01M after rounding.

**First fix to try** (not applied). In `evaluation_run.py`, pass `perp_model=weights.get("ARB_SALARY_MODEL")` and a
career-WAR start (new `compute_player_value` parameter: `cum_war = career_war_start + path`, read with
`arb_fit.career_war` as `service.py` already does). Check: the path salaries of Santamaria and Munoz match D, and the
batch and player-page salaries agree. Second, separately: refit the perpetual model with an arb-year base above the
minimum, for the 0-4 career-WAR band. That changes model form, so it needs its own round.

**§5w** is on hold until the main session's §5x writes `data/baselines/eyetest_rc_v2/`. §5w will then run on the v2
copies.

## 5x. Control years and arbitration salaries (bug A), perpetual-arbitration inputs (bug B) (Session 122; `rc/outcome-distribution`; the gate's §5v / §5v-b merged above, `STATUS_gate.md` deleted)

### Decisions (Thomas, by the §5x brief)
- Fix both before release. Bug A: pass the pre-arb years the player actually has; a 1-year deal above the minimum before 6 service years keeps its known salary this year and adds the remaining arbitration years priced by the arbitration model. Super Two out of scope. Bug B: the batch uses the league's calibrated perpetual model and the player's career WAR, as the player page does; formula and fit unchanged (the low-WAR arbitration base is a later model-form item, in tasks.md).
- Step 4 (the live re-run, no API) approved by Thomas after Step 3 passed.

### Commits
| commit | content | tests |
|---|---|---|
| `439e641` | STATUS: the gate's §5v / §5v-b merged | - |
| `20b8f1e` | **Bug A.** `arb.pre_arb_years_left(service)` (3 − service, 0 once arbitration-eligible; `ARB_ELIGIBILITY_SERVICE_YEARS`), the rule `estimate_control` already used, now shared with the batch. `estimate_control` as a whole was not reused: its other branches (age 30+ on a minimum deal reads as a free agent, the salary-based service floor) would move control years beyond the bug. The batch passes `pre_arb_years`: under 130 AB / 50 IP stays 3 of 6; a 1-year minimum deal gives 6 − service years, `pre_arb_years_left` of them at the minimum; arbitration and the no-contract default 0. A 1-year deal above the minimum with service < 6 is `arb`, 6 − service years: its salary this year, then arbitration years (`pre_arb` 0: not renewed at the minimum, and on the fitted curve each later year is floored at the prior). `compute_player_value` estimates any year whose `salaries` entry is None | `tests/test_control_years.py` (7): the shared rule; arbitration player above the minimum from year 0; no-contract default; service-1 pre-arb 2 minimum years then arbitration; 1-year arbitration deal keeps its salary then raises; service-1 above-minimum deal never falls back to the minimum; service 6 stays a 1-year contract. 4 fail on the old code |
| `fbf8070` | **Bug B.** The batch passes `perp_model` = the league's `ARB_SALARY_MODEL` and the new `compute_player_value(career_war_start=...)` from `arb_fit.career_war_by_player` (one grouped read; same formula as `career_war`) | `tests/test_perpetual_arb_batch.py`: every path year equals the perpetual model on the calibrated model and career WAR to date (the player page's inputs) and is above the minimum (fails on the old code); `career_war_by_player` = `career_war` |

A first version of bug A gave a 1-year above-minimum deal with service < 3 `pre_arb_years_left(service)` minimum years after its known salary (13 vMLB / 14 eMLB paths fell back to the minimum, e.g. Howell $1.7M -> $670K). It was corrected to the brief's rule (`pre_arb` 0) and folded into `20b8f1e` before the checks below.

Suites: `20b8f1e` 1,718 / `fbf8070` 1,720 passed, 1 skipped, both orders; mypy clean; `check_docs --strict` 0; allow-list 0.

### Golden diff (`golden-5x` from `fbf8070` on `golden-5m`'s inputs; `data/baselines/phase5/golden_5x_diff.md`)
Only `surplus`, `surplus_yr1`, `years_control`, `ctrl_type` and the value path's salary / surplus / rows moved, only for players the fixes cover; `player_outcome_view` and `player_outcome_points` 0 rows differ. **Violations 0.**

| league | players moved (A / B) | control changes | stored surplus |
|---|---|---|---|
| vMLB | 632 (632 / 0) | contract 1 yr -> arb: 246 | $52,874.9M -> $53,076.0M (+$201.1M) |
| PPL | 3,185 (226 / 3,185) | contract 1 yr -> arb: 179 | $122.2M -> $120.4M (−$1.8M) |
| eMLB | 698 (698 / 0) | contract 1 yr -> arb: 206 | $22,657.8M -> $22,075.9M (−$581.9M) |

- Largest moves are case (3) up (a 1-year arbitration deal now carries its remaining arbitration years: vMLB Hay $33.1M -> $84.3M, Gehring $34.7M -> $84.8M) and arbitration / service 1-2 pre-arb players down (eMLB Neuman $99.6M -> $76.1M, Heo $64.4M -> $42.4M, Sewer $57.9M -> $36.8M; vMLB Weiss $125.5M -> $89.3M).
- Arbitration players flat at the minimum every year: vMLB 55 -> 0, eMLB 136 -> 0, PPL 47 -> 36 (the 36 are the low-career-WAR band the perpetual model's form pays at the minimum: the later model-form item).

### Live re-run (approved; no API: the refresh's calibrate -> engine -> fv_calc -> outcome validation under the lock, `p5x_rerun_live.sh`)
- App stopped first: `.venv/bin/python3 web/app.py`, PID 143388 (started 15:59:46 from Thomas's shell), reloader child 151416. Not restarted.
- emlb 54 s, ppl 51 s, vmlb 65 s; every step complete, no errors in `data/logs/statspp.log`; locks released; `active_league` restored to emlb.
- Every `player_evaluation` and `player_outcome_view` row at epoch 1; outcome-view rows unchanged (8,277 / 7,055 / 10,709); `quick_check` ok.
- Arbitration players flat at the minimum: vMLB 0 of 317, eMLB 0 of 343 (the gate's §5v: 32 / $719M and 54 / $740M); PPL 35 of 232 (model form). Bobby Willison: arb 3 yrs, $6.2M / $10.4M / $17.5M, surplus $112.4M -> $82.4M. Santamaria $12,027 / $13,923 (gate D $12,133 / $14,093), Munoz $11,367 / $14,284 / $16,657 (gate D $11,536 / $14,553 / $17,009); the gap is realized WAR against the full-season rate D used.
- Rollback stays `data/baselines/pre_rc_backup/` (`ROLLBACK.md`).
- Copies for the gate's §5w: `data/baselines/eyetest_rc_v2/{emlb,ppl,vmlb}/` (sqlite3 backup API + `config/`, marker `.snapshot_copy_of_live_5x`, row counts equal to live).

### Release notes (`data/baselines/release_gate/release_notes_draft.md`)
Added the arbitration bullet; the History timeline bullet names farm reports again ("…, and farm reports mark it as a model change"; farm reports do not dim, so the wording says what they do). Four bullets reworded shorter, no fact dropped. Body 3,722 characters, 3,797 with the title (cap 3,800). Previous draft: `release_notes_draft_5u.md`.

### Decisions needed (Thomas)
1. Restart the app to see the re-run (`.venv/bin/python3 web/app.py` from the main checkout).
2. The arbitration-year index for a player already in arbitration: year 0 is priced as arbitration year 1 (`pre_arb` 0), not his actual arbitration year (service − 3 + 1), as briefed. On the fitted curve that understates the first projected year for service 4-5 players a little. A follow-up if wanted.

## 5y. Arbitration years indexed by service (Session 122; `rc/outcome-distribution`)

**Decision (Thomas, §5y brief):** a player already in arbitration prices path year y as arbitration year (service − 3) + y + 1 (service 3-5; Super Two out of scope), in the arbitration branch and for years 1+ of a 1-year deal above the minimum; perpetual arbitration unchanged. Live re-run approved.

**Commit `95600bb`.** `arb.arb_year_offset(service)` = 3 − service, passed as `compute_player_value`'s `pre_arb_years` (negative = already in arbitration, so `arb_yr = y − pre_arb_years + 1`; the minimum-year branch never fires). The 1-year minimum deal with service 3-5 passes it; case (3) passes `min(0, offset)` (service < 3 still never back at the minimum). The no-contract default (no service read) starts at arbitration year 1. Tests: `test_arbitration_years_are_indexed_by_service` (fixture league, fitted curve: service 4's path = service 3's years 1-2, service 5's = year 2), `test_one_year_arbitration_deal_later_years_follow_service`, and in `tests/evaluation/test_hitter_arb.py` a service-4 player (`pre_arb_years = −1`) paid the fitted award for arbitration years 2 and 3; both batch tests fail without the change. Suite 1,722 passed / 1 skipped both orders; mypy clean; `check_docs --strict` 0; allow-list 0.

**Golden diff** (`golden-5x` -> `golden-5y`, `data/baselines/phase5/golden_5y_diff.md`): only surplus / `surplus_yr1` and path salary / surplus moved, only for arbitration players with 4-5 service years; **violations 0**. vMLB 76 players (of 122 service 4-5), −$125.6M; PPL 0 (perpetual); eMLB 101 (of 154), −$81.4M. Largest: case (3) at service 4 whose year 1 is now arbitration year 3 (vMLB Alpha Williams $54.3M -> $43.8M, year 1 $21.0M -> $32.0M; Womack, Yerkey) and service 4-5 minimum deals starting higher (eMLB Straits year 0 $1.79M -> $2.86M); the rest have surplus floored at $0.

**Live re-run** (no API, `p5x_rerun_live.sh`): the app was running again (PID 154259, started 17:42:08 from Thomas's shell, reloader 154455) and was stopped; not restarted. emlb 56 s, ppl 52 s, vmlb 67 s; no errors; locks released; `active_league` emlb; every row at epoch 1; outcome-view rows unchanged. Live against the pre-§5y v2 copies: vMLB 96 players moved (−$135.1M), PPL 0, eMLB 107 (−$88.0M), only service 4-5 arbitration players, plus one eMLB player outside the rule: Eli Cosme (Rookie COF, FV 35, surplus $0 in both runs), path WAR years 1-3 slightly different because his dev-speed row became unavailable after §5x (last composite 25 -> 24, below the reporting floor) and the value pass reads the previous run's dev speed (the known one-run lag on the development-pace input). Not this change; the next run reads the same dev-speed table, so it is settled.

**v2 copies refreshed:** `data/baselines/eyetest_rc_v2/{emlb,ppl,vmlb}/` replaced from live (sqlite3 backup API + `config/`; row counts and value / surplus sums equal to live). Release notes unchanged (the arbitration bullet still holds): 3,797 characters with the title.

## 6k. Rounds §6a-§6k: decisions and report paths (Session 122; `rc/outcome-distribution`)

Reports are under `data/baselines/`; the scratch branches (`scratch/pitcher-6h`, `scratch/proj-6j`) are not on rc.

| round | topic | decision | report |
|---|---|---|---|
| §6a, §6c, §6d, §6e | role mix, pitcher spine, top tail, concave pitcher response and regular-role mass | Research; the spine's concave response and the regular-role mass were prototypes only. Nothing from §6e went onto rc as built. | `role_mix_6a/`, `spine_6c/`, `toptail_6d/`, `pitcher_6e/` |
| §6b, §6f | negative surplus on guaranteed money | Built on rc (committed in §6f): established players owe guaranteed years at their real sign; prospects keep the $0 floor. | `neg_surplus_6b/` |
| §6g | hitter age 19 | Check only; the age-19 development row stays a follow-up. | `age19_6g/` |
| §6h | pitcher curve A' and "never a regular" mass B' | **A' shipped** (control and movement/HRA: linear to 60, 0.31 of the slope above; pooled vMLB + PPL; provisional). **B' not shipped** (it prices the whole prospect pool too low; the symmetric version breaks PPL): known limit, follow-up as a time-to-arrival model. Movement 55-59 stays under-predicted. | `pitcher_6h/pitcher_6h.md` |
| §6i | in-season pro-rating; $/WAR basis | Pro-rating built (7cc5fc5). $/WAR basis: Σ current-year salary / Σ expected full-season year-0 WAR over the same market set (option B), with the `salary_0` defect fixed. | `dpw_6i/dpw_6i.md` |
| §6j | projection level at the top end (C1 stat cap, C2 starter volume) | Neither adopted; $/WAR unaffected (moves 1-3%). Top-starter innings and the stat-weight re-measure are follow-ups. | `proj_6j/proj_6j.md` |
| §6k | implementation | Commits `b5f25fb` (A'), `c85e784` ($/WAR); docs, notes and task list in the §6k docs commit. Starter innings volume deferred. One combined live re-run after the checks. | this section |

**Built in §6k.**
- A': `respond` in `evaluation/pitcher_runs.py` (constants `PITCHER_RESPONSE_KNOT = 60`, `PITCHER_RESPONSE_SLOPE = 0.31`, `PITCHER_SPINE_VERSION` 3 so a stored spine refits on the next calibrate), applied in the fit's centring, `war9` / `linear_war` (established pitchers, `war_path`) and `pitcher_dist.pitcher_outcome` (prospects' paths). Hitters do not touch it.
- $/WAR: `data/market_contracts.py` (the set and the current-year salary; `current_year` is a 0-based index, one later after the regular season), `evaluation_run._market_priced` (market contracts valued first, rate, then everyone priced at it), `surplus.market_dollars_per_war` (pure), `fv_calc._store_market_rate` (writes `dollar_per_war` and the note). The refresh keeps a realized-WAR seed with current-year salary; a league with no market contract that has a projection keeps the stored rate (the seed, or the minimum-salary default for a new league).
- Release notes: `release_gate/release_notes_draft.md`, Discord body 4,050 characters (title 74 plus the 33 bullets joined by newlines).
