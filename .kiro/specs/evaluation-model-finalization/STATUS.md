# Evaluation Model Finalization — Program Status and Handoff

Living handoff for the planning session and every dev session. Read this first, then `design.md`
(model, decisions D1–D9), `architecture.md` (software design, A1–A5, rules 1–7) and `tasks.md`.
Last updated: Session 117 (planning session), before compaction.

## 1. Where the work lives

| What | Where |
|---|---|
| Branch | `model/outcome-distribution` (local only, never pushed), rebased on `main` after v1.25.1 |
| Worktree used by every dev session | `/home/thomas/projects/statsplusplus-wt-finalize` |
| Main checkout | `/home/thomas/projects/statsplusplus` on `main`. Thomas runs the web app from it with auto-reload: **never switch branches there** (a branch switch reloads the app, which migrates live league DBs). Edits to `.py` on `main` also reload it |
| Frozen data for all gates | `data/baselines/` (gitignored). Primary frozen copies: `baseline-s112/frozen/{emlb,vmlb,ppl}`. Phase snapshots: `p2-after`, `p3-after`, `r8-after`, … Only `data/baselines` is symlinked into the worktree; never open `data/<league>/` live DBs for writing |
| Gate tools (research tier) | `scripts/research/eval_baseline.py` (snapshot / compare), `scripts/research/page_golden.py` (page / API harness on frozen copies), `scripts/research/phase_compare.py` |
| Planning-session scratch research (gitignored) | `data/emlb/tmp/acc/`: `clean_leagues.py`, `closure_young.py`, `closure_by_tool.py`, `pertool_proto.py`, `crossing_check.py`, `perf_dev.py`, `perf_dev2.py`, `fv_options.py`; results in `data/baselines/*.json` |
| Dev session transcripts | Phase 1: `dashboard_chat-31-1796310180`; Phase R: `dashboard_chat-32-1796322952`; Phase 2–3: `dashboard_chat-34-1796351185`; Pitcher: `dashboard_chat-35-1796358949` |

## 2. Phase status

| Phase | Status | Key outcome |
|---|---|---|
| 0 Decisions | Done | D1–D7, then D8 (PAC → measured performance modifier), D9 (FV = expected peak WAR on the role ladder) |
| 1 Measurement | Done | `data/development_rates.py`; quiet-period cycles; engine-switch and >180-day-gap cycles excluded; released players kept as stalled; bootstrap ranges |
| R Unification refactor | Done | One `EvaluationContext`, one `PlayerInputs` loader, `evaluation.service.evaluate`, `player_value_path` (+ `war_rate`), `evaluation_store`, store-every-displayed-player, research tier, allow-list 0, cross-path consistency test (CI fixture + frozen copies) |
| 2 Prior + blend | Done | `DEVELOPMENT_PRIOR` (vMLB + PPL, per season), leave-one-out for source leagues, `w = S/(S+2)`, eMLB prior-only (no usable cycle) |
| 3 Mean fix | Done | Closure from league rates (hitters + pitcher legacy FV); one development source; carrying-tool bonus tested and removed; hitter FV fell (eMLB FV 60+ 13 → 1); eMLB hitter / pitcher prospect surplus ratio 1.67 → 0.60 |
| **Pitcher evaluation** | **In progress** (own session) — Phase A done; spec `45cd825` reviewed, 8 amendments sent (bottom-tail saturation, draft-board RP double count, eMLB movement prior, `assign_bucket` scope, `xruns9` spelled out + direct-fit cross-check, runtime budget, RP Bust % report, one distribution engine before release) | Release blocker (G7): pitchers must use the same evaluation and surplus model as hitters before Phase 4 |
| 4 Shape fix | Not started (after pitchers) | Distribution from yearly growth × revision for hitters AND pitchers; league-season term; performance modifier (D8); outcome-presentation storage. **Release blocker:** hitters move onto the pitcher session's `development_paths.py` here, so the release ships one distribution engine (the Beta hitter model and the path model must not both ship) |
| 5 Displays, audit, docs, release | Not started | One minor release with everything on the branch. **Release gate:** head-to-head scorecard, old engine vs new on as-of frozen data scored against the next season (tasks.md Phase 5) |
| outcome-presentation spec | Drafted (`.kiro/specs/outcome-presentation/`) | Build after Phase 4; its storage step is inside Phase 4 |

## 3. Pitcher session: Phase A decisions (approved by Thomas; the pitcher spec must record them)

1. Spine: stuff, movement (HRA where the league has it), control, PBABIP. PBABIP treated as fixed (no development).
   Leagues without HRA / PBABIP drop those terms per league. Linear spine is valid below 40 (MiLB slopes match MLB).
2. Role: assigned bucket from role label / usage (GS ≥ 50% of G, never a stamina threshold); one rate spine for SP
   and RP; role sets IP volume and the +0.055 WAR/9 starter offset; no relief stuff boost (none measured);
   SP→RP conversion deferred.
3. Development: per-tool rates (stuff develops faster than movement / control), drawn JOINTLY per player-year
   (empirical triples). Per-pitch rates add nothing for runs; pitches stay display / arsenal inputs. Changeups develop
   markedly slower (growth +.007 at 17–19, +.070 at 20–22 vs fastball +.106 / +.186) — display item for outcome-presentation.
4. Performance modifier (D8) for pitchers: linear, symmetric, ~+.04 growth / +.04 potential per run of FIP, shrunk,
   IP-weighted; no age shaping. **Held at pitcher step 6 review:** built, measured each season (rates version 9), but
   not applied. It failed V-D1 held out by league (pinball loss worse in both directions), and vMLB's own coefficient is
   +.011 (se .011). PAC and the stat risk modifier are removed for pitchers. Pitcher spec design §5.3.
5. IP volume: league role mean + stamina slope; no quality-dependent IP; current stamina only (no potential stamina stored).
6. Evidence limits carried into the spec (velocity / platoon / hold in latest snapshot only; PPL MLB K slope differs
   from MiLB; eMLB lacks HRA / PBABIP and has no usable cycle; ~3 league-seasons of ratings).
7. One absolute FV ladder for hitters and pitchers (D9), replacing per-role SP/RP FV tables and the RP cap of 55;
   relievers grade lower naturally; value grades for relievers stay position-relative (Session 95).

Spec written and committed (`45cd825`, `.kiro/specs/pitcher-evaluation/`). Planning review: approved with 8
amendments (see the pitcher-evaluation row in §2); next in that session: apply them to design.md / tasks.md, commit,
stop, then Phase C step 1.

## 4. Decisions made in the planning session (short index; full text in design.md §5 / architecture.md §7)

- D1 per-league learning once per season, `w = S/(S+2)`, S = distinct seasons; D2 no OOTP settings by default
  (experimental collapsed fields, markers only); D3 (revised twice) every league learns, engine-switch cycles and
  >180-day gaps excluded, no frame, prior from vMLB + PPL; D4 ceiling cuts are real erosion; D5 Phase 1 fix released
  alone (v1.25.1), the rest ships together; D6 spot checks TB (vMLB), CHC (PPL), ANA (eMLB) + 10 biggest movers;
  D7 17+ caps stash reviewed and dropped in Phase 3; D8 PAC → measured symmetric performance modifier; D9 FV = expected
  peak WAR on the role ladder (median and realized-value ladder tested and rejected).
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

## 6. `main` state (released code)

- v1.25.1 released (Phase 1 sub-40 fix). `main` has **4 unpushed fix commits** after it, intended for the next release
  (Thomas chose "patch on main, ship with the next release"): `408bf2e` player card NameError + fallback surplus,
  `5f4557c` docs, `12a8d76` trade-calculator what-if crash + draft-detail bucket (`utils.positions.bucket_for_ratings_row`),
  `58031ea` docs. Optional: ship as v1.25.2 before the model release.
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
