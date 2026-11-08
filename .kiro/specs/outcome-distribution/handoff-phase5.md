# Handoff — Outcome distribution Phase 5 (consumers / displays)

Project: `/home/thomas/projects/statsplusplus`. Work in this checkout on `main` (league data and
baselines live in gitignored `data/`; a worktree will not have them). Read first:
`design.md` §0 (decisions 1-7, especially 7: one outcome vocabulary on the FV ladder),
§12 (FanGraphs reference); `tasks.md` Phase 4a/4b (done) and Phase 5; Tier 1 docs per the
dev-agent steering. Phase 5 changes displays and the draft-board ranking inputs only. It
must not change any stored FV, surplus or distribution number.

## State at handoff (Session 115)

| Commit | What |
|---|---|
| `0b62dea` (+ `8c08a16` docs) | Phase 4a: hitter-prospect FV = documented-ladder grade of the distribution MEAN, then the Acc=L / weak-platoon −5 penalties. Columns `fv_if_works`, `bust_pct`, `star_pct` on `player_evaluation` and the `prospect_fv` view. |
| `2bbac88` (+ `5b7e063` docs) | Phase 4b: hitter-prospect surplus = expectation over the distribution points (dev / certainty / option off), FV penalties as a WAR shift on every point, gap-closure caps for ages 23+ (`OUTCOME_PRIOR["closure_cap_by_age"]`, measured from the backtest). One pricing function `data/prospect_valuation.py`. |
| `wip/phase4-full` (`7c681e3`, not for main) | The first all-in-one attempt, including the deferred upside tail. Reference only. |

Not pushed, not released. **The release waits for Phase 5**, because the displays still
show the old outcome engine and risk labels next to the new FV and surplus.

Facts the next session needs:
- **`risk` is still populated for every hitter prospect** (0 NULLs on the gate snapshots).
  Phase 4a deliberately kept it. Phase 5 decides where Bust % replaces the risk label;
  set `risk` NULL for hitter prospects in `fv_calc` only in the same commit that switches
  the last display reading it (see the inventory below), or the UI shows blanks.
- **Distribution inputs** for any hitter with a stored distribution:
  `prospect_valuation.outcome_context(league_dir)` + `prospect_dist(ctx, tool_only_score,
  player_evaluation.ceiling, age, level, bucket, career_pa, career_ip)`. That reproduces
  the stored FV / surplus distribution (verified to the dollar for every hitter in all
  three leagues; it differs only if a stat-blended composite exceeds the PAC ceiling).
  Do not build a second path.
- Pitchers stay on the legacy FV, surplus, risk label and `outcomes.py` engine (decision 7:
  RP tiers 0.5 / 1.0 / 1.5 WAR) until a pitcher run-spine exists.
- Hitter thresholds come from `FV_TO_PEAK_WAR_DEFAULT`, never hard-coded:
  Contributor ≥ FV-40 WAR (0.5), Regular ≥ FV-50 (2.0), Star ≥ FV-60 (4.2),
  Bust = peak below FV-40. `OutcomeDist` already exposes `contributor_prob`,
  `regular_prob`, `star_prob`, `bust_prob`, `quantile`, `p_at_least`, `nonbust_median_war`.

## Scope

### 5.1 `outcomes.py` → adapter (do first; most consumers read it)
`evaluation/outcomes.py::career_outcome_probs` is the old 3-scenario engine fed OOTP
`ovr`/`pot` with `ceiling_fv = pot − 5`. Replace it **for hitters** with a thin adapter
over `OutcomeDist`, keeping the return shape (`tiers` list of `{war, prob, label, zone}`,
`thresholds`, `confidence`, `likely_range`, `pos_avg_war`, `bucket`), so templates do not
change in the first pass:
- `tiers[i].prob = dist.p_at_least(war)` on the same 0.125-WAR grid; labels on the FV-ladder
  thresholds; `thresholds` keys `Contributor` / `Regular` / `Star` (rename `All-Star` →
  `Star`, and update every reader in the same commit: `league.html` `profilePill`,
  `bustPct`, the draft-table sort map, trade cards, `eval_baseline.py`).
- `likely_range` = (P25, P75) from `dist.quantile`; the panel's middle-50% band.
- `confidence`: decide (keep the level/realization meter, or 1 − normalized spread).
  Flag it in the gate.
- Signature: take the distribution inputs (tool grade, ceiling, age, level, bucket,
  career PA/IP, league context), not OOTP `ovr`/`pot`. Pitchers keep the existing code path.
- Callers (all must switch): `web/player_queries.py` (~1613, ~1626, ~1647 fallback for
  players without a `player_evaluation` row), `web/queries.py` (~860 prospect lists,
  ~1309 draft pool), `web/trade_queries.py` (~149), `scripts/eval_baseline.py` (~131),
  `scripts/prospect_value.py` (re-export; see 4c below).

### 5.2 Prospect lists
Team farm (`web/team_queries.py` ~669, ~2044, ~2307 / ~2436 / ~2568), league top-100
(`web/queries.py` ~111, ~517, ~1572 / ~1584, `api_routes.py` ~742), offseason boards
(`offseason_queries.py` + `offseason.html` 125 / 173 / 494 / 636), `scripts/prospect_query.py`,
`scripts/farm_analysis.py`, `scripts/trade_assets.py`:
- Sort by FV tier, then `fv_continuous`.
- Columns FV · If it works (`fv_if_works`, one decimal or 5-grade, decide) · Bust %.
  Optionally Star %.
- Drop the risk letter for hitters (`team.html` 577 / 873, `team_minor.html` 38 / 128 / 171,
  `team_minors_all.html` 95 / 143, `league.html` 323 and `fvBadge` 1128). Pitchers keep it.

### 5.3 Player page
`player.html` 591 (FV + risk), 414-460 (Career Outcome panel), Outlook tab 1049 / 1307:
- Header: FV, If it works, Bust % (hitters); risk label for pitchers.
- Career Outcome panel reads the adapter (5.1). Thomas's preferred format is this panel
  (stacked P(at least X) bars with Contributor / Regular / Star tiers and the most-likely
  range); he rejected gradient / expected-landing mockups. No µ/σ jargon on the page.
- The surplus breakdown already reads `prospect_valuation` (4b). Its note reads "expected
  over outcome range".
- The fallback branch (~1631-1690, affiliated minor leaguer with no `prospect_fv` row)
  calls `calc_fv_from_dict` + the old outcomes engine; switch it to the adapter.

### 5.4 Draft board
- `scripts/draft_board.py::draft_value` (~273-290): drop the hand risk penalty
  (Extreme −3 / High −1) **for hitters**; risk is inside FV now. Keep the Acc penalty
  decision explicit: FV already carries −5 for Acc=L, so the board's extra −2 / −4 is a
  second count for hitters. Propose removing it for hitters and show the effect. Keep the
  other terms (RP, ctrl, thin arsenal, contact floor, needs). `draft_settings.py`
  `risk_scale` then applies to pitchers only (the slider label/tooltip in `league.html`
  1847-1849 must say so).
- `league.html` draft table (2316-2339): columns C% / R% / Star% / Bust% from the adapter
  (Bust% bar drops from 1.0 to 0.5 WAR, Star bar rises from 3.0 to 4.2 WAR, so both fall).
- **Re-tune `profilePill`** (1699-1720: Safe Star / Boom/Bust / Upside+ / Projectn / Safe /
  Likely / Lottery / Upside / Steady) against the new numbers. Gate requirement: pill
  counts per league before and after, plus a 20-player spot list per league. Cutoffs are
  25 / 35 / 40 / 50 / 70 % today. Do not tune them toward a target distribution of pills;
  set each cutoff from what the label claims (e.g. "Lottery" = most likely outcome is a
  bust) and report the counts.
- The ☠ "Extreme bust risk" flag (2457) reads `risk`: switch hitters to a Bust % cutoff,
  stated in the tooltip.
- `web/queries.py` ~1331-1345 "raw (ceiling scenario) surplus" uses `ceiling_fv(pot)` and
  the legacy point model. Replace it with the If-it-works point price
  (`compute_player_value(..., neutralize_prospect_risk=True)` at `fv_if_works`) or drop it.
  Decide and state which.

### 5.5 Trade cards
`web/trade_queries.py` (prospect rows ~75-160) and `scripts/trade_calculator.py` output:
show FV · If it works · Bust % on hitter-prospect rows; surplus already flows through.

### 5.6 Phase 4c (separate small commit; do before or after Phase 5, not inside it)
`surplus.prospect_surplus` is still referenced only by the dead player-page `_pv` branch
history and by `scripts/prospect_value.py`'s own legacy copy. Remove the dead path and make
`prospect_value.py` a thin CLI over `prospect_valuation` (the `wip/phase4-full` branch has
a draft). Update `tests/test_prospect_value.py` and `tests/evaluation/test_evaluation.py`
(`TestProspectSurplus`).

## Gate (report before each commit; do not commit Phase 5 without approval)
Phase 5 must not change stored evaluation numbers:
```
.venv/bin/python scripts/eval_baseline.py snapshot --tag phase5 --data-from baseline-s112 --force
.venv/bin/python scripts/eval_baseline.py compare phase4b2 phase5
```
- `player_evaluation` FV / `fv_continuous` / surplus / `fv_if_works` / `bust_pct` / `star_pct`
  identical to `phase4b2` for every row (the `risk` column may change only if you NULL it
  for hitters, and only in the commit that removes its last hitter reader).
- Adapter vs stored: for every hitter prospect, adapter `Bust` / `Star` = stored
  `bust_pct` / `star_pct` (the same distribution, same thresholds).
- Draft board: `draft_value` before/after for the top 100 of each league's pool, the pill
  counts and spot lists, the Acc-penalty decision.
- ANA farm (eMLB team 44: Del Vecchio, Palmeiro, Marshall, Kiefer, Josh Smith 56307, Wood)
  as the user sees it on the player page, farm list and draft/trade cards.
- Web smoke tests plus a rendered check of the player page, farm list and draft board.
  **Do not start the app against live `data/<league>`** (its startup migration writes the
  schema). Render against a frozen copy (`data/baselines/baseline-s112/frozen/<lg>`) with
  the league context pinned to it, as `eval_baseline._pinned_league` does.
- Full non-live suite + mypy; docs checklist; `check_docs.py --strict`.

## Release (after Phase 5 is approved)
Minor bump. Notes: hitter-prospect FV is now the expected role grade with If it works /
Bust % / Star %; hitter-prospect surplus is an expectation over the same outcome range;
pitchers unchanged. Migration note: each league's numbers update on its next refresh
(`fv_calc` must run); until then the new columns are NULL and displays must fall back to
the stored risk label. Follow dev-agent steps 11-12 (Discord notes, `release.py prepare`,
push only with approved notes).

## Watch items carried forward (not Phase 5 work)
- Rookie-level hitter surplus ×1.26 / ×1.55 / ×1.31 of the Phase 2-3 model (outcome-prior
  Rookie bust base .225 vs the old 0.45 discount). Not tuned; revisit with history.
- Deferred (tasks.md): upside tail and bust-prior tuning (needs 3-4 seasons of history),
  re-measure the 23+ closure caps, Acc=L as wider uncertainty instead of a mean shift,
  the accuracy backtest as a permanent `scripts/` tool. The backtest cannot judge
  development (current tools alone win every cohort); use it only as a guardrail with the
  floor-only row reported, and never tune toward it.
- Scratch harness (gitignored): `data/emlb/tmp/acc/` (`build_asof.py`, `acc_report.py`,
  `closure23*.py`, gate scripts); baselines `data/baselines/{asof,acc-*,phase4a,phase4b,phase4b2}`.
