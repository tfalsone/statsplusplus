# Outcome Presentation — Tasks

Design: `design.md`. Starts after `evaluation-model-finalization` Phase 4 (the storage step lands
inside Phase 4). Each step: real-data mockup first (written to `data/<league>/tmp/`), Thomas reacts,
then build; render checks only on frozen / snapshot copies, never live league data.

## Step 0 — Decisions
- [ ] Thomas decides P1–P5 (`design.md` §7).

## Step 1 — Storage (inside model Phase 4)
- [ ] `player_outcome_points` (weighted points, role-tier odds, profile label) written by the batch from the same `evaluate` call as FV.
- [ ] `player_value_path`: likely-low / likely-high rating and WAR per year.
- [ ] `player_outcome_drivers` (E11) and outcome-summary history by eval date (E8, E10).
- [ ] Typed `evaluation_store` readers; consistency test covers the new fields.

## Step 2 — Tier 1 (E1–E3)
- [ ] Mockups on TB / CHC / ANA prospects: outcome strip, profile labels with legend, one-sentence outlook.
- [ ] Profile thresholds set from the population (P2), documented in one place.
- [ ] Build on the prospect list and player page; then farm page, draft board, trade cards, player card.
- [ ] **No two prospects look identical when they aren't** (Thomas, Griffin vs French case: both shown as "FV 50 / Medium risk" although FV is 52.5 vs 50.0, Star 22 % vs 0 %, Bust 24 % vs 0 %). Everywhere FV appears (prospect lists, farm page, draft board, trade cards and calculator, player card), show beside it the If it works grade and Bust % / Star %, and mark an FV within one point of the next grade (e.g. "50+", or the unrounded value on hover). Mockups on the Griffin / French pair and TB / CHC / ANA prospects first. The risk label is not shown where the odds are (it retires in model Phase 5).

## Step 3 — Tier 2 (E4–E7)
- [ ] **If it works is never below FV.** Today it is the median of the non-bust outcomes, so a two-humped distribution with a stall hump reads below its own FV (vMLB Jose Serrano: FV 47.2, If it works 44.7). Redefine it as the grade of an upper outcome (e.g. P75 of peak WAR, or the mean of outcomes above the median), never below FV, and so that it shows real upside (vMLB Chad Nance: about 3.8–4.2 WAR, grade 58–60, against today's 56.2). Decided before Step 2 mockups; the same definition for hitters and pitchers (model Phase 4 R-C3).
- [ ] E4 risk-appetite ranking toggle (lists, draft board); retire the draft board's hand-tuned risk / ceiling terms. Thomas's case for it (Davis vs Nance): real front offices rank a 20-year-old 50 / 70 catcher above a finished 24-year-old 58 / 58 one, because concentrated talent is worth more than linear WAR (roster spots, contention). The model values WAR linearly and the leagues' contracts show no star premium, so the toggle is where that preference lives: expected value (default) vs upside-weighted ranking (e.g. on If it works or Star %). FV and surplus stay neutral. It is the replacement for the Risk Tolerance slider (removed in Phase R step R8; the saved `risk_tolerance` setting is still read, validated and kept in `draft_settings.json`).
- [ ] E7 development path chart (player page); for pitchers, show per-pitch development context (changeups develop markedly slower: growth +.007 at 17-19, +.070 at 20-22 vs fastball +.106 / +.186; pitcher Phase A).
- [ ] E5 trade package odds: players of one league are **not independent within a season** (a league-season shifts every prospect's development together; `evaluation-model-finalization` design 4.5). The combination function carries the shared league-season term from the distribution (P3 no longer assumes independence), and the UI says so. (pure combination function in `evaluation/`; trade tab + `trade_calculator.py`); replace the trade-analyst steering's hand-set consolidation premium with the measured odds.
- [ ] E6 farm pipeline forecast (team / farm page).

## Step 4 — Tier 3 (E8–E11)
- [ ] E9 league development profile (learned vs common rates, seasons, switches, exclusions).
- [ ] E8 outlook-changed feed (user's org first).
- [ ] E11 why-this-range drivers (player page, expandable).
- [ ] E10 model report card, enabled once ≥ 2–3 seasons of stored history exist.

## Candidate (from evaluation-model-finalization STATUS §3z Step 3 / §3aa)
- [ ] **Outcome distribution for established players.** The app builds none today (`evaluation_run` sets `dist = None` for an established player; no Star %, no outcome panel). Candidate: development (the existing floor-to-ceiling distribution, centred on `peak_war`) plus the measured ratings -> WAR residual as an independent term at peak (talent residual SD, season noise removed: hitters about .7 WAR per 600 PA, starters .45-.66 per season, §3z). Must move only the distribution, never FV, `peak_war` or surplus. Scope and wording with Thomas first.

## Step 5 — Docs and release
- [ ] User docs and steering (`.kiro/steering/trade-analyst.md`, `draft-agent.md`) describe the new views and the risk lever.
- [ ] Ship with or after the model release; release notes explain the range, not just the grade.
