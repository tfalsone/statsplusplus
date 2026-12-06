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
- [ ] E4 risk-appetite ranking toggle (lists, draft board); retire the draft board's hand-tuned risk / ceiling terms. It is the replacement for the Risk Tolerance slider (removed in Phase R step R8; the saved `risk_tolerance` setting is still read, validated and kept in `draft_settings.json`).
- [ ] E7 development path chart (player page); for pitchers, show per-pitch development context (changeups develop markedly slower: growth +.007 at 17-19, +.070 at 20-22 vs fastball +.106 / +.186; pitcher Phase A).
- [ ] E5 trade package odds: players of one league are **not independent within a season** (a league-season shifts every prospect's development together; `evaluation-model-finalization` design 4.5). The combination function carries the shared league-season term from the distribution (P3 no longer assumes independence), and the UI says so. (pure combination function in `evaluation/`; trade tab + `trade_calculator.py`); replace the trade-analyst steering's hand-set consolidation premium with the measured odds.
- [ ] E6 farm pipeline forecast (team / farm page).

## Step 4 — Tier 3 (E8–E11)
- [ ] E9 league development profile (learned vs common rates, seasons, switches, exclusions).
- [ ] E8 outlook-changed feed (user's org first).
- [ ] E11 why-this-range drivers (player page, expandable).
- [ ] E10 model report card, enabled once ≥ 2–3 seasons of stored history exist.

## Step 5 — Docs and release
- [ ] User docs and steering (`.kiro/steering/trade-analyst.md`, `draft-agent.md`) describe the new views and the risk lever.
- [ ] Ship with or after the model release; release notes explain the range, not just the grade.
