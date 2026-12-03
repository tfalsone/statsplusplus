# Pitcher Outcome Distribution — Tasks

Pre-req: clean tree on `main`; Thomas has confirmed D1–D7 (`design.md` §3). Work in this
checkout, not a worktree (league data and baselines live in gitignored `data/`).
Baseline for comparisons: `data/baselines/final` (current hitter model, all leagues).

## Phase 0 — Measurement (read-only, go/no-go)
- [ ] Sub-40 mapping (D1): per league, the pitcher regression line, where it crosses 0 WAR, the extended table 20–80, and MLB RP/SP mean WAR by tool band below 45 as a check. Report; no code.
- [ ] Pitcher development (D4): `ratings_history` transitions for pitchers (current growth / potential erosion of stuff, movement, control, as a pitcher composite gap) per age band, clean spans (eMLB after 2033-11-09; vMLB to 2034-11-04; PPL full), vs the hitter numbers. Ratio → proposed pitcher bust bases.
- [ ] Check `gap_closure_pitcher` per league (PPL has none → default) against the measured closure.
- [ ] Prototype on frozen copies (scratch only): FV and surplus with D1–D6, report the §5 gate numbers. Thomas signs off before Phase 1.

## Phase 1 — Pitcher score→WAR floor + pure module (zero diff)
- [ ] Calibrate writes the extended pitcher table (D1); `peak_war_from_score` interpolates it. Not yet consumed by FV/surplus (guarded), so output is identical.
- [ ] `outcome_distribution` supports SP/RP (score→WAR via the pitcher mapping, pitcher prior, RP ladder thresholds for Contributor / Regular / Star).
- [ ] Pure tests: monotone and continuous at 40, floor = sat_bot, SP/RP distributions satisfy the hitter invariants.
- [ ] Snapshot: identical to `final`.

## Phase 2 — Pitcher FV (gate, approval)
- [ ] FV = role-ladder grade of the distribution mean (D2); penalties after (D5); retire per-league `FV_TO_PEAK_WAR_SP/RP`; populate `fv_if_works` / `bust_pct` / `star_pct` for pitchers.
- [ ] Surplus method unchanged in this phase (moves only through FV) — report it.
- [ ] Gate §5.

## Phase 3 — Pitcher surplus = expectation (gate, approval)
- [ ] Route pitchers through `prospect_valuation` (D6, RP discount kept); on-the-fly callers agree with stored.
- [ ] Gate §5, incl. hitter : pitcher ratio and Rookie/Draft pitcher surplus vs `final` and FanGraphs.

## Phase 4 — Displays (zero diff on stored values)
- [ ] Pitchers show FV · If it works · Bust % · Star % everywhere hitters do; drop the pitcher risk letter and the legacy pill logic; draft-board `risk_scale` slider removed or repurposed (it only moved pitchers); waiver wire / draft-sim off the risk label.
- [ ] NULL the `risk` column once nothing classifies on it.

## Phase 5 — Docs / release
- [ ] Docs per ownership map; release notes cover hitters (held notes) + pitchers; minor bump; Thomas approves the notes before any push.

## Deferred
- [ ] SP→RP conversion outcome branch; upside tail; injury-prone bust adjustment; pitcher run-space spine.
