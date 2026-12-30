# Player Evaluation System — High-Level Overview

> **Status:** Living · **Owns:** evaluation pipeline (`src/statsplusplus/evaluation/`, `src/statsplusplus/data/{evaluation_engine,fv_calc,calibrate}.py`)
> **Writing standard:** ASD-STE100 · **Last verified against code:** Session 153 (`evaluation_store.outcome_view_cols`, optional `cols` in `get_outcome_view`, and optional pre-fetched `view`/`view_loaded` kwargs in `prospect_valuation.{stored_outcome_display,odds_refresh_note}` and `evaluation/service.{outcome_display,odds_refresh_note}` — zero model math changes, `#142` slice 2d); Session 131 (affiliate-scoped age 24–32 empirical MLB-absorption scarcity calibration, smoothed `SCARCITY_MULT_DEFAULT`, wired `weights.scarcity_mult`, and scarcity excluded from guaranteed-year blocks, `#18`, review polish); Session 130 (final-year contract salary reads the current signed year and a contract with no year left reads as a minimum deal, `#134`); Session 129 (`data/surplus_validation.py` read-only report, `#29`); Session 126 (PAP scale in thousands leagues; PAP_DEFAULT_SCALE and PAP_BASELINE_DPW named in evaluation/surplus.py, `#67`; test hygiene, `#73`; read-only per-player surplus rows in evaluation_store, `#41`)

This document explains how the evaluation system works today. It is the single
entry point for the evaluation pipeline. It replaces the out-of-date
`archive/evaluation_model.md` and `archive/evaluation_engine_assessment.md`. See the
"Document Status" section at the end for which older documents are still accurate
and which are historical. The doc index and ownership map are in `docs/README.md`.

This document uses ASD-STE100 Simplified Technical English: short sentences, active
voice, present tense, and one idea per sentence. Each term has one meaning.

---

## 1. What The System Does

The system gives each player a value. It does not use the game's OVR and POT
ratings as the final answer. Instead it computes its own scores from the
individual tool ratings.

The system produces four numbers for every player:

| Output | Meaning | Scale |
|---|---|---|
| Composite | The player's current ability. | 20-80 |
| Ceiling | The player's peak ability if the tools develop. | 20-80 |
| FV (Future Value) | The expected peak outcome as a scouting grade. | 20-80, steps of 5 |
| Surplus | The dollar value above the player's salary cost. | US dollars |

For hitters, the FV grade comes with *Upside* (the ladder grade of the outcome distribution's P90 peak WAR, never below FV, stored as `fv_if_works`; with an upside risk label from the gap between them) and Bust % (the chance he peaks below an FV 40 role), both from the outcome distribution (section 5.4). Pitchers carry a risk label: Low, Medium, High, or Extreme.

---

## 2. The Core Idea: Value In Runs, Not Grades

The most important design change is how the system combines tools.

The old model combined tools in **grade space**. It took a weighted average of
20-80 grades. This method had a flaw. A "70" in one tool was treated as equal in
value to a "70" in a different tool. This is not true. A 70 power tool and a 70
fielding tool do not add the same number of wins.

The current model combines tools in **run space**. It converts each group of
tools into runs. Runs are the common unit of baseball value. The system adds the
runs together, then converts the total to wins (WAR), and then to a 20-80
composite.

This change is the foundation of the hitter model. It makes a weak bat show its
true cost. A glove-first player with a very poor bat now scores low, because a
bad bat produces negative runs that good defense cannot cover.

**Note on scope:** This facet spine is the hitters' run space. Pitchers have their own
run spine (`evaluation/pitcher_runs.py`: the ratings predict K, BB, HR and BABIP rates,
which become runs and then WAR; see Section 5.2). The grade-space pitcher composite is kept for the ranking, the display columns and the WAR fallback of a league without a spine.

---

## 3. The Four Stages

The system has four stages. Data flows from raw ratings to a dollar value.

```
   RAW TOOL RATINGS (from the game, 20-80 scale)
            │
            ▼
   ┌─────────────────────────┐
   │  STAGE 1: COMPOSITE      │   Current ability. Run-space for hitters.
   │  and CEILING             │   Ceiling = same math on potential tools.
   └─────────────────────────┘
            │
            ▼
   ┌─────────────────────────┐
   │  STAGE 2: FV GRADE       │   Project WAR from the ceiling.
   │  (hitters: WAR-anchored) │   Discount by the chance to develop.
   └─────────────────────────┘   Read the grade off the FV→WAR ladder.
            │
            ▼
   ┌─────────────────────────┐
   │  STAGE 3: WAR            │   Blend tool-WAR and stat-WAR.
   │  PROJECTION              │   Confidence grows with the MLB sample.
   └─────────────────────────┘
            │
            ▼
   ┌─────────────────────────┐
   │  STAGE 4: SURPLUS        │   WAR × $/WAR − salary, over team control.
   │  (dollars)               │   Apply discounts and scarcity.
   └─────────────────────────┘
```

The next sections explain each stage.

---

## 4. Stage 1 — Composite And Ceiling

### 4.1 The Composite (current ability)

The composite is the player's current ability on the 20-80 scale. The hitter
composite uses the run-space method.

```
   HITTER COMPOSITE (run space)

   contact, gap, power, eye ──► projected wOBA ──► bat runs
   speed, steal             ─────────────────────► baserunning runs
   def tools (by position)  ─────────────────────► fielding runs
   position                 ─────────────────────► positional runs
                                                      │
                                                      ▼
                                      total runs above average
                                                      │
                                   convert to WAR, then map to 20-80
                                                      │
                                                      ▼
                                               COMPOSITE (20-80)
```

The four facets are:

- **Bat runs.** The system projects the player's wOBA from the hitting tools. wOBA
  is a plate-production metric. The system then converts wOBA to runs above
  average (wRAA) over a 600 plate-appearance baseline. This projected wOBA is also
  stored directly on the player's latest ratings row (`ratings.proj_woba`, written
  by the evaluation engine via the pure `composite.project_woba_hitter` helper — the
  same value the composite uses internally) so it can be displayed without being
  re-estimated from OPS+.
- **Baserunning runs.** A calibrated curve maps speed and steal grades to runs.
- **Fielding runs.** A per-position curve maps the player's defensive tools to runs.
  Most positions use a **multi-tool blend** fit per league against the fullest
  observable run target: catcher = framing + blocking + arm (vs ZR + framing runs);
  infield = range + error + arm + DP (vs ZR + error runs; third base is error/arm-led,
  not range-led); outfield = range + error + arm (vs ZR + error + arm runs — the OF
  arm captures throwing value that range cannot). Per-tool weights come from each
  tool's run-per-rating-point slope, shrunk toward a cross-league positional prior.
  First base and designated hitter get zero fielding runs. Each curve is **centered
  on the population the engine actually scores at that position** (the `assign_bucket`
  bucket population), so a league-average fielder maps to ~0 runs — not on the game's
  listed-position roster (a more selective, lower-grade subset that shifted the whole
  scored population positive). The extrapolation **clamp** is likewise expressed in the
  centered frame (±15 grade points from center), so it bounds only true outliers rather
  than inheriting an error-dominated calibration sample's run distribution (which for
  third base clamped league-average gloves). (Note: defensive run VALUE
  is league-dependent — e.g. framing is worth far more in a modern run environment
  than in a deep retro league — which the per-league calibration reflects. How much
  range/arm a position DEMANDS to be playable is a separate axis, not this value model.)
- **Positional runs.** Each position gets a fixed run adjustment
  (`POSITIONAL_WAR_ADJUSTMENTS` x runs per win, per 600 PA). The values are measured
  from OOTP WAR, not taken from the real-baseball spectrum: realized season WAR is
  regressed on the observed bat, baserunning and fielding runs plus position terms,
  pooled over vMLB and PPL, and centred so the eight fielded positions sum to 0
  (C +0.71, SS +0.56, 2B +0.29, CF +0.16, 3B +0.09, COF -0.51, 1B -0.80, DH -1.05;
  finalization STATUS §3x, which also records why the Session 103 matched-composite
  test did not detect the steeper old table).

**Runs to WAR (the anchor).** `calibrate._anchor_sample` takes one row per hitter-season of
the latest complete season with 300+ PA (a traded player's stints summed first), bucketed
by the stored evaluation bucket (the listed position when the league has no evaluation
yet). Each row's run total is the observed bat at 600 PA plus the tool baserunning,
fielding and positional runs; its WAR is the season WAR per 600 PA, so runs and WAR share
one basis. `facet_runs.solve_war_anchor` matches the spread: runs per win = SD(runs) /
SD(WAR per 600 PA), replacement runs from the means. `sat_bot` / `sat_mid` are the p02 /
median of the same WAR per 600 PA, and `sat_top` the p98 of WAR per 600 PA among full-time
seasons (500+ PA, stints summed) of the calibration years. The chain's WAR is therefore a
per-600-PA quantity (finalization STATUS §3bb).

**Runs to the 20-80 composite (hybrid map).** The system adds the four facets into
a total runs-above-average, then maps that total to the 20-80 scale with a
calibrated **hybrid** map (`facet_runs.runs_to_composite`, built by
`facet_runs.calibrate_hybrid_mapping`). The map has two parts:

- **A WAR-anchored slope.** One win of value is worth a fixed number of composite
  points (`COMPOSITE_PTS_PER_WAR`, default 4.0). The slope is
  `pts_per_war / runs_per_win`. This replaced an earlier map whose spread was taken
  from the *previous* composite distribution — a self-referential loop that kept
  re-freezing a compressed scale where a ~1 WAR gap read as only ~2 composite
  points. The new slope decompresses the scale so value differences are visible.
- **A global offensive center.** Every position shares one offensive zero — the
  population mean of non-positional runs (bat + baserunning + fielding) — and the
  position's value is then credited **exactly once** by its positional adjustment.
  So a given bat and glove map to the **same** composite regardless of position,
  and a catcher's advantage over a first baseman comes entirely from the explicit
  positional credit (catcher ~53, first base ~47 for a league-average player). This
  replaced an earlier *per-position* center that centered each position on its own
  population **total**-run mean (bat included) — which graded players *relative to
  their position* and so inflated weak-hitting catchers (a weak catcher bat read as
  "normal for a catcher") and deflated strong-hitting center fielders. Centering on
  offense globally makes the composite an absolute "how good is this player, period"
  measure; a position-relative view, if ever wanted, belongs in a display layer.

The top tail soft-saturates toward 80 (a hard clip would re-compress the handful of
true elites that overshoot). The bottom is a **display clamp** at 20: a large,
genuinely sub-replacement minor-league population falls below 20 in run terms, so
the internal value may be lower while the shown grade is floored.

For an MLB hitter with a track record, the system blends each facet with the
player's **observed** career runs. Each facet blends at its own speed, because each
statistic becomes reliable at a different sample size:

| Facet | Statistic | Becomes reliable at |
|---|---|---|
| Bat | wRAA | ~600 PA (slow) |
| Baserunning | UBR | ~250 PA (fast) |
| Fielding | ZR | ~900 IP (slowest) |

The observed runs use one row per season: the stints of a traded player and the
positions of a fielder are summed, and the rates are recomputed from the sums. A
season counts with its recency weight (3, 3, 2, 1 for bat and baserunning; 3, 3, 2
for fielding) times its volume (PA for bat and baserunning, IP for fielding). A
100-PA stint after a full season therefore cannot outweigh the full season. The
pitcher stat blend (`compute_composite_mlb`) weights each of its three seasons
(3, 2, 1) by that season's IP in the same way; the blend weight by season count is
unchanged.

For a minor-league hitter (a prospect), the composite is **tool-only**. The system
does NOT blend minor-league stats into a prospect's current-ability composite. The
tool ratings are the authoritative current-ability signal, and a minor-league stat
line is a lagging hint about where the ratings are headed (an upside question), not
evidence of present MLB-level ability. The prospect's minor-league performance
changes no grade today (Section 4.3) and never the current-ability composite.

**Pitcher composite.** The pitcher composite (the ranking and display score; pitcher
FV, surplus and WAR come from the pitcher run spine, Section 5.2) uses the older grade-space method. It
takes a weighted average of stuff, movement, and control (plus HRA and PBABIP when
the league supplies them). It adds a bonus for arsenal depth and starter stamina.
It subtracts penalties for a weak tool floor, tool imbalance, and poor platoon
balance.

### 4.2 The Ceiling (peak ability)

The ceiling uses the same math as the composite. The one difference is the input:
the ceiling uses the player's **potential** tool ratings, not the current ones.

The system then blends the ceiling toward the current composite by age. A young
player keeps most of the potential. An older player keeps less.

| Age | Weight on potential | Weight on current |
|---|---|---|
| 16-17 | 0.95 | 0.05 |
| 20 | 0.80 | 0.20 |
| 25 | 0.55 | 0.45 |
| 30+ | 0.30 | 0.70 |

The ceiling can never fall below the current composite.

### 4.3 Minor-league performance signals (prospects)

Minor-league stats change no grade today, for hitters or pitchers. The composite stays tool-only (Section 4.1; the
Session 92 blend into it was removed in Session 97).

- **Hitters.** The former performance-adjusted ceiling (PAC) and stat risk modifier read `MILB_LEVEL_DISCOUNTS`, a
  key no code writes, so they changed no prospect. Session 122 removed them after an `eval_baseline` check that every
  row of every league is byte-identical. Whether a hitter performance modifier belongs in the model stays open (D8); it
  is decided by the held-out pinball test, as for pitchers.
- **Pitchers.** PAC and the stat risk modifier were removed for pitchers at pitcher step 6. Their performance modifier
  (FIP residual on the spine, `data/pitcher_perf_data.py`) is measured each season and held: no evaluation applies it
  (Section 5.2).
- **Display.** The player page's MiLB panel (`service.milb_performance`) shows the prior-season line at the level
  played most against what the ratings predict, residualized over the league's population: FIP for pitchers
  (`pitcher_performance`), OPS for hitters (`hitter_performance`, `data/hitter_perf_data.py`, residual on the ratings'
  projected wOBA). One level and one season, so no discount table. Not in the grade.

---

## 5. Stage 2 — The FV Grade

The FV grade is a value grade for the player's expected peak outcome. The hitter
FV model changed in Session 115 (outcome-distribution Phase 4a). It is now the
grade of the **mean of an outcome distribution**.

### 5.1 How The Hitter FV Works

The FV reads the expected peak WAR of a distribution of outcomes, then converts it
with one documented role ladder. The steps are:

```
   HITTER FV (distribution mean)

   tool grade ──► floor_WAR      ceiling ──► ceiling_WAR
                      │                                        │
                      └──────────── outcome distribution ──────┘
                        512 development paths: each realizes a share F of
                        the gap, drawn year by year from the league's
                        measured rows (bat unit; yearly mean floor of the
                        closure chain); F may be below 0, at most 1
                                     │
                                     ▼
   mean_WAR = floor_WAR + mean(F) × (ceiling_WAR − floor_WAR)
                                     │
                 read the grade off the documented FV→WAR ladder
                                     │
                     subtract the weak-platoon penalty
                                     │
                                     ▼
                             FV GRADE (20-80)
```

Four points explain the design:

- **The WAR is tail-capped.** A raw projection from an elite ceiling gives an
  absurd WAR (13 to 18). The system compresses the tails toward the league's real
  WAR distribution. The top cap is the 98th percentile of real WAR; the bottom cap
  is the 2nd percentile.
- **The floor is the pure tool grade.** The player owns his current ability. The
  floor uses the **pure tool grade**, not the stat-blended composite: the FV grade
  is a ratings-based development projection, and the MLB stat blend is
  current-ability noise. A finished player (gap of 2 grade points or less) is a
  point mass at his floor.
- **The bust is a path, not a separate prior.** A bust is a development path that ends near or below the floor. The
  former bust prior (`OUTCOME_PRIOR` level base and age slope) and the closure Beta are retired with the closure-Beta
  path (finalization STATUS 3yy); `OUTCOME_PRIOR` still carries `gap_point_mass`. The validation report
  (`config/outcome_validation.json`) reads the same paths.
- **One ladder for every position.** `FV_TO_PEAK_WAR_DEFAULT` (40 = 0.5, 50 = 2.0,
  60 = 4.2 WAR …) plus the sub-40 ladder. The run-space WAR already includes
  positional value, so the per-position OVR-derived ladders are retired for hitters.
  The same distribution gives the *Upside* (`fv_if_works`, the P90 grade floored at FV), `bust_pct` and
  `star_pct` in `player_evaluation`. Invariant (tested):
  `fv_continuous = max(20, fv_from_peak_war(mean_WAR) − penalties)`.

**The share of the gap comes from the league's measured development rows** (finalization STATUS 3dd-3yy). The hitters'
bat unit (the wOBA of the four hitting tools through the league's tool -> wOBA fit) runs on the pitchers' row machinery:
per-year (growth, revision) rows per age band, the `HITTER_ROW_PRIOR` (vMLB + PPL, leave-one-out for the source leagues)
blended with the league's own measured rows (`service.hitter_row_rates`, `development_rates.hitter_rows`). The **yearly
mean floor** shifts each age's rows so that year's mean growth is at least the closure chain's `max(0, growth)` and its
mean revision at least `min(0, revision)` (`pitcher_dist.mean_floor_rows`, mirroring `development.effective_closure` on
the league's blended rates). There is no per-path floor: a single path may end below the current rating. Pitchers keep
the per-path floor (F bounded to [0, 1]); this is a measured difference between the two types within one engine
(finalization STATUS 3xx / 3yy: the yearly mean floor on pitchers, arm G2, broke their growth coverage). The path tables
(`service.hitter_path_tables`, built once per context in `ctx.memo`) serve the FV grade, surplus, the odds display, the
what-ifs and the validation report through one builder, `outcome_dist.hitter_outcome`. A caller without league tables
grades on the common prior's (`service.default_hitter_path_tables`). The closure-Beta hitter path is removed: functions
`outcome_dist.outcome_distribution`, `outcome_dist.bust_probability` and `_level_key`; `OutcomeContext.closure`. The
mean share closed by 27 equals `development_closure` at every start age when the rows sit at the floor (tested). The
league's hitter rows are stored in `development_rates.json` (`hitters.tools` / `hitters.joint`); the validation step and
calibrate store them for a file measured before the rows existed (`outcome_validation.ensure_development_caches`).

**Arm G: growth and revision drawn by age band x gap tercile** (finalization STATUS 3ss / 3yy, both player types). In
each year a path draws its growth and revision shares from the cell of its age band (`PITCHER_JOINT_BANDS`) and the
tercile of the gap it still has, at the drawn row's rank (`pitcher_dist.gap_revision_tables`,
`development_paths.build_gap_path_table`; a player's table is chosen by his starting gap, `table_for(tables, age, gaps)`).
Hitters band the bat unit by the composite gap (`ceiling_score - composite_score` at the cycle start); pitchers band each of
stuff, the movement tool and control by its own gap in rating points. The tercile edges and each band's representative gap
are fixed for every league (tertiles and medians of the pooled vMLB + PPL starting gaps). A cell is the gap-weighted
mixture of the league's own observations (weight `w = S / (S + 2)`, D1) and the stored observations of the prior's other
source leagues (`GAP_CELL_PRIOR`, `evaluation/development_prior_cells.py`, generated by
`scripts/research/gap_cell_prior.py`; a source league is left out of its own prior). A source with fewer than 40 distinct
players in a cell drops out; with neither, the cell is absent and the age-only row is drawn. Hitters' cells carry the
yearly mean floor's shift of their age. The cells are stored in `development_rates.json` (`gap_revision`, fingerprinted) by
the validation step and calibrate (`data/gap_cells.py`, `evaluation/gap_cells.py`). The gap conditioning is the one
archetype signal that held out on both leagues (STATUS 3rr / 3ss). Each table (one per start age and band
combination) is built when first read and then kept (`GapTables` / `_LazyCombos`, STATUS 3zz); the tables depend only
on their own age and combination, so a page that re-prices a few pitchers builds a few tables and gets the same values
as the batch, which builds every table it reads once. The cell draws (with the age's shift added) are computed once per
table set, and `EmpiricalOutcomeDist.quantile` bisects the running weights; both return exactly what the plain
computation returns (STATUS 4c, fv_calc runtime).

**Surplus reads the same distribution (Phase 4b).** A hitter prospect's surplus is
the expectation over the distribution points; the development, certainty and option
multipliers are off for these players (Stage 4). The FV penalties shift every
point down by their WAR equivalent, so a penalized FV also lowers surplus.
Each point is priced at its own chain WAR. The stat-confidence blend and the
near-maxed blend toward the composite -> WAR table do not apply to a point, and the
FV -> WAR round trip uses the league floor (`war_floor`). The stored `peak_war` is
therefore the distribution mean after the penalty shift (9-point quadrature).
A developing point (some stat evidence, gap left, before the end of development)
projects its year path on the chain too: from the distribution's floor WAR
(`floor_war`) toward the point's own WAR, by the league's closure. The stat
evidence is a ramp, not a switch (`player_value.development_room_weight`): the
development projection's weight is multiplied by 0 up to stat confidence 0.054
(the minimum-signal sample, 50 PA / 15 IP), by 1 from 0.146, and linearly between,
centred on the former 0.1 switch, so surplus does not jump there (the graduation
cliff, finalization STATUS 3zz). The window is derived from the stat-confidence
constants, not fitted. Players without
a distribution project on the chain at their current tool ratings (hitters, item 1)
or on the run spine (pitchers); the composite -> WAR table is no longer read.

- **The ladder goes below FV 40.** The industry role scale uses grades below 40 for
  bench, depth, and organizational players. The ladder now reaches 35, 30, 25, and
  20. Marginal players spread into these grades instead of piling up at 40.
  `surplus.peak_war_from_fv` reads the same ladder, so the grade-to-WAR and
  WAR-to-grade directions are exact inverses (sub-40 prospects no longer value as
  FV 40). The ladder is monotone at any league floor: FV 20 sits at the floor, and the
  FV 25 / 30 / 35 rungs (-1.2 / -0.6 / 0.0 WAR) are pushed up in order where the floor is
  above them (`surplus.sub40_rungs`), so it never runs backwards.
- **FV counts a bust as replacement.** FV is the ladder grade of the mean of max(peak WAR,
  0) over the outcomes (`REPLACEMENT_WAR`; `OutcomeDist.mean_war_floored`), as surplus
  already floors each point at $0. A prospect whose outcomes all sit at or below replacement
  grades 35; the documented penalties then move him below 35 through the ladder. Odds
  (Bust %, Star %, Upside) are unchanged. Every list that ranks prospects uses one key,
  `(fv_continuous, peak_war)` descending (`evaluation_store.prospect_rank_order` / `prospect_rank_key` /
  `prospect_rank_score`; the `prospect_fv` view carries `peak_war`). Prospects whose outcomes all sit at or below
  replacement tie at FV 35.0; `peak_war` is the plain expected peak WAR of the same outcomes, not floored, so for them
  it is negative and says how far below replacement the expected outcome sits (-0.6 is about an FV-30 role, -1.2 an
  FV-25 role). It orders those ties and changes nothing above them.

### 5.2 How The Pitcher FV Works

A pitcher prospect's FV is the ladder grade of the mean of his **peak-WAR distribution** (step 4 of
`.kiro/specs/pitcher-evaluation/`). The distribution carries his current and potential stuff, movement tool and control along
the league's development paths (`evaluation/development_paths.py`, per-age joint rows of the per-tool rates) to age 27, and
prices each path's ratings with fixed PBABIP through the pitcher run spine (below), both tails bent
(`evaluation/pitcher_dist.py`; the shrunk bottom anchor, decided at the step 4 gate; the league's own stays in the spine for reports). The ladder is the one absolute ladder of the hitters
(`FV_TO_PEAK_WAR_DEFAULT`, FV 50 = 2.0 WAR; sub-40 steps to FV 20 at the league's hitter `sat_bot`), for starters and
relievers alike: there is no reliever FV cap and no reliever potential discount. FV counts each path as max(peak WAR, 0) as for hitters and the ladder needs no clamp at the league floor (the pitcher FV-20 clamp is retired). The documented penalties
(the weak stuff split −5; the Acc=L −5 is removed, finalization §5h) come off the grade as for hitters. Bust %, Star % and the *Upside* come from the same
distribution. The legacy composite-anchored method stays only as the fallback for hitters in a league without run-space
calibration; a league with no pitcher in a season with enough pitchers has no spine and grades no pitcher prospect until its next calibrate (a league with one ratings snapshot gets the pooled spine: pooled slopes, rho, beta, delta_sp and saturation anchors, with each role's innings and the league's level taken from its own stats and current ratings). Pitcher
prospect surplus (step 5) is the expectation over the same distribution, as for hitters (`data/prospect_valuation.py`):
each point is priced at its own WAR (`compute_player_value(point_war=...)`, no FV ladder round trip), the development,
certainty and option multipliers are off, and the FV penalties are a WAR shift of every point (`pitcher_penalty_war`).
There is no reliever surplus discount (removed at the step 5 review for every pitcher, prospect or established: the
reliever's lower WAR already carries the role). An age or role what-if (the depth chart's starter-as-reliever re-price)
rebuilds the distribution on that role's spine. The mapped development rows are cached in `development_rates.json`
(`pitcher_rows`, fingerprinted; a stale cache is rebuilt, never read).

**Performance modifier (step 6, held).** A pitcher's minor-league results do not change his FV or surplus. PAC and the
stat risk modifier no longer apply (pitchers since step 6, hitters since Session 122). Their replacement, the
performance modifier, is measured but not applied, because it failed the held-out check (design §5.3 of the pitcher
spec). The measurement: perf = −(FIP − the level's environment FIP) at the level the pitcher pitched most in the prior
season (at least 40 innings). The residual is perf minus its least-squares fit on the spine's FIP from current ratings,
over every pitcher of the league with such a line (`data/pitcher_perf_data.py`). Its coefficient on next-cycle growth
and revision is fitted per season with the development rates (rates version 9, `pitchers.performance`,
`development_rates.measure_pitcher_performance`). `evaluation/pitcher_perf.py` holds the pure pieces (residual, `blend_beta`,
`perf_shift`). `scripts/research/pitcher_step6_report.py` re-checks the fit each season.

**Pitcher role.** The evaluation bucket of a pitcher is `evaluation/pitcher_role.pitcher_role`: MLB usage when he threw at
least 20 MLB innings in the current or prior season (starter = starts at least half his games), else the game label
(starter = SP, reliever or closer = RP), else the listed position (a listed pitcher is SP with the starter role code, else RP),
else SP; the batch logs how many pitchers took that fallback. Neither stamina nor the arsenal is
used. The inputs loader, the evaluation engine and calibrate use it; the shared `utils/positions.assign_bucket` is unchanged
(its few direct callers move in finalization Phase 5).

Calibration also writes the **pitcher run spine** (`pitcher_run_space` in `tool_weights.json`), the pitcher
counterpart of the hitter run-space. It rests on MLB pitcher-seasons joined to the ratings
snapshot at the end of the same season (the snapshot nearest the last game, on the pre-switch side of any engine switch):

1. Rate fits per league of K %, BB %, HR % and BABIP on stuff, the movement tool (HRA when the league has the rating, else
   movement), control and PBABIP, weights = batters faced, a fixed effect per season. A term stays only if its slope has
   the same sign in every season and its pooled |t| is above 2.
2. Runs per 9 (`xruns9`): FIP weights on the predicted rates (HBP a league constant counted as a walk) plus the BABIP term at
   half weight, because the app's pitcher WAR is the mean of `war` (FIP-based) and `ra9war` (RA9-based). Runs per hit on a
   ball in play is measured per league.
3. WAR per 9 IP = intercept - beta x `xruns9` + delta_SP for starters; innings = league role mean plus the measured slope on
   current stamina. Role is the usage role (GS at least half of G), never a stamina threshold.
   Control and the movement tool enter the rate fits through an effective rating (§6h, pooled vMLB + PPL): the rating
   itself up to 60 and 0.31 of the slope above 60 (`PITCHER_RESPONSE_KNOT`, `PITCHER_RESPONSE_SLOPE`; provisional, not refit
   per league). Stuff stays linear. Each league's `xruns_mean` is centred on the effective ratings. This applies to
   established pitchers and to prospects' paths (`pitcher_runs.respond`, `pitcher_dist.pitcher_outcome`).
4. The spine (linear in the effective ratings) is used for ranking and for floor and ceiling WAR. The value tails bend at both ends with the hitters'
   `saturate_war` and anchors per league and role (p02 / median / p98 of full-time pitcher WAR; the p98 is read from the full-time seasons of the calibration years, stats only; the p02 and median from the fitted seasons, with bootstrap ranges and a second, shrunk bottom anchor; pooled values below 40
   pitcher-seasons).

The pure code is `evaluation/pitcher_runs.py`; `data/pitcher_spine_data.py` loads the pitcher-seasons;
`scripts/research/pitcher_spine_report.py` prints the fit, the held-out check and the tails.

### 5.3 The Risk Label (pitchers)

Prospects graded from an outcome distribution (hitters, and pitchers since step 4) show Bust % and *Upside* with its **upside risk label** (section 5.4). The upside risk label is computed for display only (`presentation.upside_risk`, nothing stores it) from the grade points of Upside − fv_continuous: Low < 3, Medium 3-6, High 6-10, Very High 10-14, Extreme ≥ 14 (bands set by Thomas at the R-C3 close, finalization STATUS 3uu / 3yy, never fitted to any real-life list). The stored risk label below is still computed for every prospect (left for the Phase 5 consumer audit), and it is what hitters in a league that has not refreshed on the distribution model show. It is separate from the grade, but it uses the same inputs. The system
computes a development-confidence number from the age, the tool gap, the measured closure
(scaled by `RISK_CLOSURE_SCALE` to keep the label thresholds' meaning), and the character traits.

| Development confidence | Risk label |
|---|---|
| Gap is small, or confidence ≥ 0.40 | Low |
| Confidence ≥ 0.25 | Medium |
| Confidence ≥ 0.15 | High |
| Confidence < 0.15 | Extreme |

So risk appears twice: once as the development discount in the grade, and once as
the variance label for the user.

---

### 5.4 The Outcome Distribution

`evaluation/outcome_dist.py` builds a peak-WAR distribution for a hitter. **It is the
single source for hitter-prospect FV, surplus and the outcome displays** (spec:
`.kiro/specs/outcome-distribution/`). `fv_calc` builds it once per player; FV is the
ladder grade of its mean, surplus is the expectation over its points, and
`fv_if_works`, `bust_pct` and `star_pct` are stored with the FV. The displays read the
stored outcome view (`player_outcome_view`, below): `data/prospect_valuation.py` (`stored_outcome_display`) returns the
Career Outcome panel payload the batch computed with `evaluation/outcomes.py:hitter_outcome_probs` (hitters and
pitchers), plus the position-average marker; the player page's Outlook panel reads the same row. No page rebuilds a
distribution (finalization §5m). `prospect_valuation` is
the one pricing entry point, so the stored surplus, the player-page breakdown and the
trade calculator agree. The templates share `_prospect_macros.html`. Star % displays
`--` when the whole distribution stays below the FV-60 WAR (`star_capped`; with the talent residual a player can
reach past his ceiling's WAR, so the display axis runs to the distribution's top, finalization §5k).

- **Inputs:** the floor (`tool_only_score`), the ceiling (`true_ceiling`), age, bucket,
  the league run-space calibration, and the league's hitter path tables
  (`service.hitter_path_tables`, from `development_rates.json`).
- **Spine:** each score goes to WAR through `composite_to_runs`, `runs_to_war` and
  `saturate_war`. Peak WAR is the floor WAR plus a share F of the floor-to-ceiling WAR gap.
- **Shape:** one equal-weight point per development path (512), F = the path's progress of the
  bat unit, bounded above at 1 and not below (`EmpiricalOutcomeDist`).
- **Point mass:** a score gap of 2 or less, or a ceiling WAR at or below the floor
  WAR, gives a single development outcome at the floor (then spread by the talent residual).
- **Talent residual (finalization STATUS 5f / 5i / 5k):** the ratings do not pin a player's true talent. Every
  development outcome carries `OUTCOME_RESIDUAL_K` (32) equal-weight normal offsets of SD `OUTCOME_RESIDUAL_SD`
  (hitters 0.73 WAR per 600 PA, applied as is on the chain's 600-PA basis; pitchers 0.050 WAR per 9 IP, scaled to
  the role's expected innings), measured on established players' ratings -> WAR residual with the season noise removed,
  pooled vMLB + PPL and starters with relievers. The offsets are added in unbent WAR (`unsaturate_war`), then the
  saturation bend applies, and FV / surplus apply the replacement floor last (`mean_war_floored`). Outcomes are first
  merged into bins of `OUTCOME_RESIDUAL_BIN` x SD (the mean is exact). A player with an MLB record keeps the
  (1 - stat-WAR weight) share (`outcome_dist.residual_scale`), since the projection already gives his record that
  weight. FV, surplus and the odds display read this one distribution; `residual_scale=0` is the development-path
  distribution alone.
- **Thresholds:** Contributor, Regular and Star are the FV 40, 50 and 60 WAR on
  `FV_TO_PEAK_WAR_DEFAULT`. Bust is a peak below the FV 40 WAR.
- **Prior:** the rows' prior is `HITTER_ROW_PRIOR` (`evaluation/development_prior_hitters.py`, generated by
  `scripts/research/hitter_row_prior.py`); `OUTCOME_PRIOR` keeps `gap_point_mass`.
- **Pitchers:** not supported here (`hitter_path_outcome` raises `ValueError`); pitchers have their own path
  distribution (section 5.2), which carries the same talent residual in its linear WAR before the role's bend
  (`pitcher_dist.pitcher_outcome(residual_scale=...)`).

**Stored view (finalization §5m).** `fv_calc` also stores, per distribution (hitters and pitchers), what the
player page and the lists show (`player_outcome_view`, `evaluation/outcome_view.py`): the seven grade buckets (Bust
below the FV-40 WAR, then 40 / 45 / 50 / 55 / 60 / 65+ on the ladder midpoints) from `p_at_least` on the full
distribution, the smallest run of adjacent buckets holding half or more (tie: the run with the most likely bucket),
the most likely bucket, P25 / P75 (the Career Outcome panel's middle half), P90 and Upside (= `fv_if_works`), the
panel payload, and (finalization §6z) the player page's projection views (`detail`, `evaluation/outcome_detail.py`):
the distribution replayed year by year on the player's own path table (the last year must equal the stored
distribution, else no detail), giving peak-WAR quantiles and their composite per age, the gap-closure share at
3 in 4 / 1 in 2 / 1 in 4 / 1 in 10 with its survival curve (hitters the unit's share, and since §6z7 each bat tool's
own progress; pitchers each tool's own progress) and the potential odds and grade. Pages read it; they never rebuild a distribution
(`evaluation/player_views.py` turns it into the bell, tool rails, fan chart and Outlook panel; since §7b the rails and their hover sit on 5-point levels, display only).
A pitcher has no WAR-to-composite chain, so the bell counts his peer shares in WAR (against the stored peak WAR of
the pool) and draws each mark at the pool's composite of that share.

**Pitch marks (finalization §6z5, display only).** A pitcher's stored detail also holds `pitches`: for each pitch rated
above 25 with a scouted potential of 40 or more and a gap of 3 or more, the rating he reaches at 3 in 4, 1 in 4 and
1 in 10, and (§6z8) at 1 in 2, the median path, as `share50` / `v50` (`outcome_detail.pitch_detail`). Pitches are not model inputs: no pitch changes WAR, FV or surplus. The rows
come from the league's own history (`data/pitch_development.py`, stored in `development_rates.json` under
`pitchers.pitches`, measured with the tool rows' cycles, noise correction and exclusions): one growth share and one
revision share per pitch-year, by age band (17-19, 20-22, 23-25), in two sets, the fastball and all other pitches pooled
(`development_pitches`). A set with few pitch-years is drawn with weight n / (n + 50) against the pooled pitches; a band
where the league has fewer than 60 pitch-years reads the common prior (`development_prior_pitches`, from vMLB and PPL).
Each pitch is simulated from today's age to the end of age 25 with the engine rule (`F += g * keep`,
`keep *= 1 + r - g`); every pitch of one kind and age shares the simulation. A file measured before the pitch rows
counts as out of date (`development_rates.is_current`) and is measured again at the next calibrate.

**Hitter tool split (finalization §6z7, display only).** The path engine moves the bat unit with one share of the gap
per year. A hitter's stored detail also holds `tools`: for each of the five bat tools with a gap (contact, gap, power,
eye, avoid K) its own marks (3 in 4 / 1 in 2 / 1 in 4 / 1 in 10 as a share of the gap and as a rating), its survival
curve and `p_reach` (`outcome_detail.hitter_tool_detail`). Each tool takes the unit's drawn row plus a term of its own
(`evaluation/hitter_tool_split.py`): `g_t = g + shift_t + e_t - mean(e)`, with `e_t` normal (sigma), one more term shared
by contact and avoid K (sigma_block) and a zero-sum shift that makes power slower. The mean of the five tools' yearly
shares equals the unit's, so the unit distribution, FV, Bust, Upside and surplus do not move. `p_reach` is the chance the
rating shown on the league's rating grid (5 points on the 20-80 scale) ends within one point of potential: a tool with a
small gap needs one step and reaches it more often than a tool with a large gap. The Outlook panel's overall
"scouted potential" odds stay the unit's. The values come from the league's own history
(`data/hitter_tool_development.py`, stored in `development_rates.json` under `hitters.hitter_tools`; added to a current file without a re-measure, so the cached rows and gap cells keep their fingerprints):
player-years of the five tools' one-year changes over the usable cycles (PPL seasons pooled), sigma and sigma_block fitted
so the rounded simulation shows the observed cross-tool correlation, the power shift measured against the other four
tools (x `HITTER_TOOL_SHIFT_SHARE`), then pulled toward the common prior (`HITTER_TOOL_SPLIT_PRIOR`) by
n / (n + `HITTER_TOOL_SPLIT_N0`). A league with no usable cycle uses the prior. A detail stored before §6z7 or a rating with
no own development (BABIP) reads the unit's shared share. Known limit: the split passes its calibration check in vMLB and
misses slightly in the PPL forward check; re-measure as seasons accumulate.

**Pitcher tool split (finalization §7f, display only).** The same process for a pitcher's three tools (stuff, movement or
HRA, control). The path engine replays one joint row per path and year; the row holds a share and a revision for each tool.
A pitcher's stored detail `tools` entry for each tool with a gap takes the replayed row's share plus a term of its own
(`evaluation/pitcher_tool_split.py`): `g_t = g_row,t + shift_t + e_t - mean(e)` with `e_t` normal (sigma), one block term
shared by one pair of tools where the data show one, and a zero-sum shift; the share is limited above at `1 + r` of the
row. Marks, survival curve and `p_reach` are built as for the hitters' tools (`outcome_detail._tool_marks`): the curve is
bridged from the 1-in-10 point to the chance the rating on the league's grid ends within one point of potential. The mean
of the three tools' shares keeps the row's, and the rows, the WAR distribution, FV and surplus are not read from these
paths, so no stored value outside `detail` moves (a zero split reproduces `table.progress`). The values come from the
league's own history (`data/pitcher_tool_development.py`, stored under `pitchers.pitcher_tools`, added without a
rates-version bump; `rows_fingerprint` ignores the key): player-years of the three tools' one-year changes (pitchers aged
17-27 with a gap of 3 or more in all three), the shifts measured against the other two tools net of the same difference in
the drawn rows, sigma and one pair block fitted so the rounded simulation shows the observed cross-tool correlations, then
pulled toward the common prior (`PITCHER_TOOL_SPLIT_PRIOR`, the mean of the vMLB and PPL training-side measurements;
generator `scripts/research/make_pitcher_tool_prior.py`) by n / (n + `PITCHER_TOOL_SPLIT_N0`). A league with no usable
cycle (eMLB) uses the prior. Forward check (vMLB even to odd ids, PPL 1954 to 1955): the chance of a +5 step misses by
0.057 / 0.032 (vMLB / PPL) against 0.086 / 0.089 for the rows alone, and the per-level and within-one-of-potential checks
are no worse. The measured spreads are small and the two leagues disagree (vMLB: no own spread, PPL: 0.08 with a
stuff-control block), so the values lean on the prior; re-measure as seasons accumulate.

**Developing players without an FV (finalization §6z5, display only).** A player who is not a prospect (no FV: more than
130 AB or 50 IP, or a major leaguer) but has tools left to develop at an age the path tables cover gets the distribution
his tools and age imply (`evaluation_run._display_pass`) and the same stored detail and outcome view. The page reads it
for his tool rails, fan chart and bell. He gets no FV and no distribution columns, and his value path, surplus and
stored evaluation do not read it. He has no Outlook panel (§7l).

The validation report compares the distribution with population flow, FanGraphs
per-tier star odds and `ratings_history` transitions. It never fits a parameter.

## 6. Stage 3 — The WAR Projection

The surplus model needs a peak WAR for every player. The system uses one model for
all players, from a raw prospect to an established veteran. It blends two WAR
sources by a confidence number.

```
   WAR PROJECTION (one model for all players)

   tool-WAR  (from FV and composite)  ─┐
                                        ├──► blend ──► peak WAR
   stat-WAR  (from MLB stat history)  ─┘
```

Two distinct weights grow with the MLB sample (they are NOT the same number):

**stat_confidence** (0→1) controls how a player sheds *prospect* treatment: it
fades the development discount, the certainty and option-value multipliers, and
shifts the tool projection from FV-based toward composite-based (a player with no
FV uses the composite projection at every stat_confidence). A proven veteran
should shed all prospect treatment, so this still reaches 1.0.

| Career MLB sample | stat_confidence | Meaning |
|---|---|---|
| 0 PA / 0 IP | 0.00 | Pure prospect. Prospect discounts full. |
| ~150 PA / ~50 IP | ~0.25 | Discounts fading. |
| ~250 PA / ~80 IP | ~0.50 | Half-faded. |
| ~400 PA / ~120 IP | ~1.00 | Established. Prospect discounts gone. |

**stat_war_weight** controls only how much the noisy MLB WAR *sample* overrides
the tool-based WAR projection. It is **slow and CAPPED** — it never approaches
1.0, because a next-season-WAR hold-out (hitters AND pitchers, all three leagues)
showed the tool projection beats the WAR sample at every sample size. A third of
a season of unlucky results must not halve a good player's projection (the Jim
Dunn case: 333 PA was getting 0.77 weight; it now gets ~0.12), and a hot sample
must not inflate one into a fantasy (a stat-only 9-WAR ace projection off one
lucky season settles to a still-elite ~6).

| Career MLB sample | stat_war_weight | Meaning |
|---|---|---|
| < 50 PA / 15 IP | 0.00 | Noise ignored. |
| ~330 PA / ~100 IP | ~0.12 | Tools lead strongly. |
| ~600 PA / ~180 IP | ~0.25 | Tools still lead. |
| plateau | 0.30 | Hitters + starting pitchers cap. |

**Relievers** have their own cap, **0.35** (pitcher evaluation step 7 review).
With the reliever tool WAR from the run spine, a next-season hold-out per league
put the pooled vMLB + PPL best at 0.35, and each league loses at most .009 R²
there against its own best. Before the spine the cap was 0.15. (Because the WAR blend no longer lets stats dominate an established
RP, the RP tool-WAR cap — which keeps the composite blend from inflating RP
projections — now applies at all sample sizes, not just for prospects.)

**Established hitters on the anchor chain (finalization STATUS 3ww, item 1).** For a hitter without a prospect
distribution, the composite tool projection is the anchor chain at his current tool ratings: the tool-only score through
`outcome_dist.score_to_war` (composite_to_runs -> runs_to_war -> saturate_war at his bucket), the mapping FV and the
outcome points use (`evaluation_run.chain_score_war`, `compute_player_value(score_war=, tool_score=)`). His development
years grow the composite on the same chain. The survivor-fitted `COMPOSITE_TO_WAR` table is not read on the valuation
path: calibrate still writes it to `model_weights.json` as report output for one release, and only research tools read
it (`war.peak_war_from_score` with its default `composite_table=True`). A league without the run-space calibration uses
the OVR -> WAR table. Aging stays on the `AGING_*` tables for every player. The measured additive curve (finalization
STATUS 3nn-3uu) is kept for a later release, and the double count it removes is a known issue (the tables multiply a peak
built from current, already aged ratings). Held out under season-level scoring (STATUS 3uu), vMLB hitter R² goes from
.252 to .477.

**Established pitchers on the run spine (pitcher evaluation step 7).** For a pitcher without a prospect distribution
(MLB veterans, minor-league veterans), the tool projection is the pitcher run spine at his current ratings:
`pitcher_runs.war_path`, the saturated spine WAR in his role with fixed PBABIP, and no clamp. It replaces the composite
→ WAR table. His development years read the same path: each tool closes its own gap at the league's per-tool rates
(`service.pitcher_tool_ages`), instead of the composite growing toward the ceiling. The stat-WAR blend caps are set by
the step 7 review hold-out of next-season WAR (`scripts/research/pitcher_step7_holdout.py`). Relievers moved to 0.35, the
pooled best. Starters stay at 0.30, because the pooled best (0.60) costs vMLB .037 R² against its own best, over the .02
adoption rule. A composite what-if keeps the
composite projection, and a pitcher with a spine rating missing keeps it too. A pitcher's arbitration years (standard
arbitration) are priced with the league's contract fit (`data/arb_fit.py`, `compute_player_value(arb_fit=...)`). It is one
curve on WAR for starters and relievers, times Duan's smearing factor (the log fit's retransformation to the mean award;
per role only if the roles' residual variances differ). Hitters' arbitration years are priced the same way (`arb_fit.hitter_arb_fit`): `ln(salary / minimum) = a + b * record WAR + c * (arbitration year - 1)` fitted on the league's one-year contracts of hitters with 3-5 service years, shrunk toward the pooled `HITTER_ARB_PRIOR` by `n / (n + 40)`, times one Duan smearing factor, never a cut year over year. No position term (it fails the sign / |t| rule). Perpetual-arbitration leagues keep `arb_salary_perpetual`. The arbitration fit is priced on the stored peak WAR (talent), not on the usage-scaled WAR below. The batch stores both fits (`arb_fit` table); the arbitration board, the payroll projection and the roster-availability gate read them through `service.projected_arb_salary`, so no page prices an arbitration year itself.

This design removes the hard border between a "prospect" model and an "MLB"
model: a player moves smoothly from one to the other as the sample grows (via
`stat_confidence` fading his prospect discounts), while his WAR projection stays
tool-anchored (via the capped `stat_war_weight`).

The system also projects the WAR for each future year. It ages each facet on its
own curve. Baserunning declines first and fastest. The bat declines last. Defense
is in the middle. For a prospect, the system also projects growth toward the
ceiling along the bat development curve.

---

## 7. Stage 4 — The Surplus

The surplus is the dollar value of a player above the cost to employ him.

```
   For each year of team control:
       market value = WAR × $/WAR          (what the WAR is worth)
       salary       = pre-arb / arb / contract estimate
       surplus      = market value − salary
       discount for time value

   total surplus = sum of the yearly surplus
   total surplus × development discount × certainty × scarcity
```

For **hitter prospects** (Phase 4b) the system computes this total at each point of
the outcome distribution and takes the weighted average. It sets the development
discount, the certainty multiplier and the option value to 1.0 for these players,
because the distribution holds that risk. Scarcity, the time discount, salary, ramp
and aging stay. An FV penalty (the weak platoon split) is converted to a WAR shift
and subtracted from every point. `data/prospect_valuation.py` is the one function for
the stored value, the player-page breakdown and the trade calculator. Pitcher prospects
(pitcher evaluation step 5) use the same expectation over their own distribution.
Established players use the single-point formula above. No reliever surplus discount
applies to anyone (step 5 review). The two terms that still differ by role are the
scarcity ceiling shift (SP +2, RP −2) and the arbitration salary model.

Key rules:

- **$/WAR** is the league's open-market price for one win. Each evaluation run sets it
  (finalization §6k) as the sum of the current-year salaries of the league's market
  contracts divided by the sum of the model's expected full-season year-0 WAR of the
  same players (the WAR the value path multiplies, before the in-season share). The
  market contracts are the multi-year major-league contracts of players aged 28 and over
  whose first-year salary is above a threshold scaled to the league minimum (all
  major-league contracts above it when there are fewer than 30). A player's projected WAR
  does not depend on the rate, so the run values the market contracts first, computes the
  rate, then prices every player at it (`evaluation_run._market_priced`; `fv_calc` writes
  the rate and a note to `config/league_averages.json`, where every reader takes it). A
  league with no market contract that has a projection keeps the stored rate: the
  refresh's seed (current-year salary over the previous season's realized WAR), or the
  default scaled by the minimum salary for a brand-new league.
- **Salary** comes from the real contract when one exists. Otherwise the system
  estimates it: the league minimum for pre-arb years, then an arbitration model.
- **Scarcity** raises the value of hard-to-fill positions (shortstop, catcher,
  center field) and lowers easy ones (first base, corner outfield, reliever).
  `data/calibrate.py` calibrates `SCARCITY_MULT` mid-season (months 4–10) from
  empirical MLB absorption among MLB-ready rostered players (ages 24–32) across
  the primary league and its `affiliate_leagues` (excluding co-resident foreign
  leagues and NULL-level rows). Calibration uses `ceiling_score` exclusively when
  at least three 2-point bands have N ≥ 15 (supporting leagues with NULL `pot`),
  falling back to normalized `norm(pot)` before `evaluation_engine` populates
  `ceiling_score`, with 3-band interior smoothing `(0.25, 0.50, 0.25)` and
  degeneracy validation (`parse_scarcity_table` / `is_valid_scarcity_table`).
  `compute_player_value` reads the validated `weights.scarcity_mult` (falling
  back to the smoothed 40–60 `SCARCITY_MULT_DEFAULT` on missing, malformed, or
  degenerate tables); offseason runs preserve a valid stored curve and heal a
  degenerate one via `load_evaluation_context`.
- **A prospect's surplus floor is zero; an established player can go below it
  (finalization §6f).** A prospect can be released at no cost, so each outcome point
  counts at least $0. An established player is owed his guaranteed money, so each
  year of control counts by the option the team holds on it
  (`player_value.established_year_values`):
  - *Guaranteed years* (a signed contract year, the current season even when its
    option is undecided, any player-option year, because a released player is
    still paid the option) count at their real sign, value − salary. They are one
    block. A negative block total is not shrunk by the multipliers (a liability is
    certain). A positive block total takes only the non-scarcity multiplier
    (`guaranteed_mult = effective_dev_discount × effective_cert_mult × option_mult`,
    which equals `1.0×` at `stat_confidence = 1.0`), excluding `scar_mult` so
    positive and negative guaranteed blocks are priced symmetrically for
    established veterans (`#18`). Each year in the block takes the same factor,
    so the stored per-year path sums to the stored total when the block mixes signs.
  - *Team and vesting option years* count the full multiplier (including
    `scar_mult`) times value − salary when positive, else at worst minus the
    buyout (the team declines and pays it).
  - *Arbitration and pre-arb years* count the full multiplier (including
    `scar_mult`) times max(0, value − salary) (non-tender or release).
  - A prospect keeps the $0 floor and `scar_mult`, signed or not: an
    outcome-distribution point, or a player the app counts as a prospect (graded,
    stat confidence below 0.5, age 25 or less: the `prospect_fv` cut,
    `constants.PROSPECT_MAX_AGE`). Any other player is established when he has
    stat confidence of 0.5 or more or known salaries (a 29-year-old minor leaguer
    on a signed deal owes it).
    The path rows come from `evaluation_run.contract_option_years`
    (option flags and buyouts of the `contracts` table). Not modelled: no-trade
    clauses, incentives, and whether declining an option cancels later years.
- **A season in progress counts only its unplayed share (finalization §6i).**
  `data.season_clock.SeasonClock` reads the league's phase and each team's games
  played from the `games` table. For a player at the MLB level whose path starts now,
  `compute_player_value(year0_share=...)` weights year 0 (value, salary, surplus, and
  the WAR shown) by the share of the regular season still to play. Spring is 1.0.
  Once the regular season is over (`clock.over`), `season_shift = 1`: the path starts
  at the next season (age and development one year on, no extra time discount), and
  the contract's signed years start at `current_year + 1`, because OOTP advances
  `current_year` when the new season begins. Service-time control (pre-arb and
  arbitration) already includes the finished season. A contract that ends with the
  finished season and a player with six years of service give `years_control = 0`.
  The schedule length is the median games per team in the latest earlier season with
  games; with none, nothing is pro-rated. `scripts/trade_targets.py` pro-rates only
  the salary it displays, from the same clock; the stored surplus is not scaled again.
- **Free agents have zero team control, hence zero controlled surplus.** An
  unsigned free agent (`team_id = 0`, `free_agent = 1`) is tagged `ctrl_type = "fa"`
  with `years_control = 0`, so his stored surplus is $0 and he gets no prospect FV
  grade — a controlled-asset valuation is meaningless for a player no team controls.
  His WAR projection is still computed; the offseason open-market board derives a
  value-based recommended contract from it separately.
- **Control years and salary follow service time.** A player with under 130 career
  AB and under 50 IP gets 6 control years: 3 at the league minimum, then arbitration.
  Otherwise the contract and the completed MLB service years decide (`data.service_time.service_time`).
  A 1-year deal at the minimum gives 6 minus service control years, the first
  `arb.pre_arb_years_left` (3 minus service, 0 once arbitration-eligible) at the
  minimum and the rest at the arbitration model's salary. A 1-year deal above the
  minimum before 6 service years is an arbitration year: its known salary, then the
  remaining arbitration years priced by the model. A longer deal uses its contract
  salaries. No contract at all is the arbitration default: 3 years, all priced by the
  arbitration model. A player already in arbitration is priced at his actual
  arbitration year: path year y is arbitration year (service − 3) + y + 1
  (`arb.arb_year_offset`, passed as a negative `pre_arb_years`); the no-contract
  default, with no service read, starts at arbitration year 1. Super Two is not
  modeled. In a perpetual-arbitration league each
  year is priced by the league's calibrated `ARB_SALARY_MODEL` on career WAR to date
  (`arb_fit.career_war` plus the projected path so far), the inputs the player page and
  arbitration board use. The model's salary ceiling is `ceiling_dpw x WAR`, where
  `ceiling_dpw` is the median of salary / prior-season WAR over established players on
  one-year deals (career WAR above 15, prior WAR above 2), measured by calibrate. It
  carries no market rate, so the `dollar_per_war` that `fv_calc` rewrites after calibrate
  cannot make it stale. A model fitted before this change has only `ceiling_pct` and
  prices the ceiling as `ceiling_pct x WAR x dollar_per_war` until the next calibrate.

This is a deliberate split: the WAR can be negative for the FV grade, but it is
floored at zero for the dollar value.

---

## 8. How The Pipeline Runs

All of the above runs in a batch during the data refresh. The order matters,
because later stages read the output of earlier stages.

```
   refresh (pull data from the StatsPlus API)
       │
       ▼
   calibrate
       Derive per-league tool weights, run-space parameters, OVR_TO_WAR, PAP_SCALE
       (reading latest stored player_surplus eval_date), and COMPOSITE_TO_WAR (reading
       latest_ratings or falling back to newest scored ratings_history snapshot on a
       new game date; report output only since item 1 — the value path does not read it).
       Write tool_weights.json and model_weights.json.
       │
       ▼
   evaluation_engine.run()
       Compute composite, ceiling, and component scores for every player.
       Write to the ratings table and ratings_history.
       │
       ▼
   fv_calc.run()
       Compute the dev_speed metric first (from canonical PlayerInputs buckets, inside an outer
       transaction so dev_speed and player_evaluation stay atomic) and reload dev_pace_map.
       Compute FV and surplus for every player, through evaluation.service.evaluate
       (the risk column stays and is written NULL; displays read Bust %, Upside and the upside label)
       (implementation: data/evaluation_run.py).
       Write player_evaluation and player_value_path (and the prospect_fv / player_surplus views).
       The path has two WAR figures per year: war (with the playing-time ramp; surplus uses it)
       and war_rate (full-season talent WAR, no ramp; the depth chart and spring use it).
   The realized year WAR is also multiplied by the league's usage factor `u` (`data/usage_factor.py`, weights key `USAGE_FACTOR`): the expected usage of an ex-ante regular, zero seasons included, over the basis the WAR is priced at (hitters: the PA >= 300 hitters of the runs-to-WAR anchor; pitchers: starters with 10+ GS, relievers with 20+ IP), capped at 1, one value per role, flat in age. Calibrate measures it for all three roles over the last 8 complete seasons and shrinks it toward the pooled `USAGE_PRIOR` by `n / (n + 300)`, but the value path applies it to hitters only (`USAGE_APPLIED`): the pitchers' basis already averages pitchers who pitched, so their u is stored as evidence and used as 1. A hitter's arbitration fit is priced on `peak_war x u` (the fit is trained on record WAR, which includes lost time). `war_rate`, `peak_war`, FV and fv_continuous do not use it; a league without the key has `u = 1` until its next calibration.
       │
       ▼
   outcome_validation.run(rates=False)   (report only, never changes a value)
       Write config/outcome_validation.json. A failure is logged and ignored.
```

The development rates are measured once per refresh between the engine and `fv_calc`
(`outcome_validation.write_development_rates`; `refresh.py:_run_calibrate` passes
`--skip-dev-caches` so `calibrate.py` does not duplicate tool-split fits before
`write_development_rates` runs): `config/development_rates.json` is
updated once per completed season (per-season rates, the blend with the common prior,
the regime, the cached pitcher and hitter rows, hitter/pitcher tool splits, and gap cells),
and `fv_calc` reads it in the same refresh. A failed measurement is logged at ERROR and the refresh goes on with the
stored file (or the prior). The refresh records the game date as complete
(`state.json` `refreshed_game_date`) only after the model stages finish, so a refresh
whose `fv_calc` failed runs again on the next plain refresh.

**Rule:** `fv_calc` is the only writer of the final value tables. Every other
script and the whole web layer read these tables. They never recompute value.

**Model epoch:** every `player_evaluation` row carries `model_epoch`, the value of
`constants.MODEL_EPOCH` it was computed under (NULL = epoch 0, before the stamp; read with
`evaluation_store.stored_model_epoch`). Bump the constant on every model change that moves stored
grades. Stored history (`history/prospects.json` entries, `history/roster_notes.json` notes) is
stamped with it, and a delta compares entries of one epoch only (`evaluation/history.py`). The engine stamps
the `ratings_history` row whose scores it rewrites, so the player page's development timeline,
snapshot deltas, riser flag, and `fv_calc._compute_dev_speed_pass` never read a composite move across a
model change (tool moves are game ratings and stay).

**Pitcher `true_ceiling`:** `evaluation_engine._run_impl` passes current `arsenal` (not `potential_arsenal`)
to `compute_true_ceiling` for pitchers and two-way pitchers, matching `compute_ceiling` and
`compute_component_ceilings`. A pitcher whose core tools are already at potential has
`true_ceiling == composite_score` even when individual pitches have a potential gap.

**Pending contract extensions:** `player_inputs._fill_history` merges signed `contract_extensions` rows
onto each player's `ContractTerms` (appending extension years, salary schedule, and option flags) so
`player_evaluation` and `player_value_path` reflect extended control and salaries.

### The Code Map

| Concept | File |
|---|---|
| Run-space facet spine (hitters) | `evaluation/facet_runs.py` |
| wOBA from tools | `evaluation/woba.py` |
| Composite and ceiling math | `evaluation/composite.py`, `evaluation/ceiling.py` |
| FV grade and risk | `evaluation/fv.py` |
| Surplus, FV↔WAR ladder | `evaluation/surplus.py` |
| Peak-WAR outcome distribution (hitters: FV, surplus, displays) | `evaluation/outcome_dist.py`, `models/outcome.py` (`EmpiricalOutcomeDist`; the earlier Beta form is in `scripts/research/beta_outcome.py`) |
| Hitter outcome display adapter, single pricing entry point | `evaluation/outcomes.py`, `data/prospect_valuation.py` |
| Outcome validation report | `data/outcome_validation.py` |
| Surplus validation report (read-only pass / warn / fail / skip checks on stored surplus: prospect rank, cross-position, age at fixed FV; reports and never tunes) | `data/surplus_validation.py` |
| Development paths (generic engine, shared by both player types since finalization STATUS 3yy: the row reader `development_tools.rating_rates`, the table builder `pitcher_dist.tables_from_rows`) and the pitcher outcome distribution (pitcher FV and odds since step 4) | `evaluation/development_paths.py`, `evaluation/pitcher_dist.py`, `EmpiricalOutcomeDist` in `models/outcome.py`, `evaluation.service.pitcher_outcome` / `pitcher_outcome_probs`; graded in `data/evaluation_run._fv_pass` |
| Pitcher evaluation role (usage, else label, else listed position) | `evaluation/pitcher_role.py`; usage loaded by `data.player_inputs.load_pitcher_usage` |
| Pitcher development by tool: joint (stuff, movement, control) player-year samples, the prior by tool with both movement definitions, the per-league reader (step 2 of the pitcher-evaluation spec; the pitcher distribution reads it) | `evaluation/development_tools.py`, `evaluation/development_prior_tools.py` (generated), `PitcherToolRates` in `models/development.py`, `evaluation.service.pitcher_tool_rates`; measurement in `data/development_rates.py` |
| Development-rate measurement, common prior and per-league blend (the hitter and pitcher outcome distributions read them) | `data/development_rates.py`, `evaluation/development.py`, `models/development.py`, `DEVELOPMENT_PRIOR` in `evaluation/constants.py`. Cycles are quiet-period (one spring update each); cycles with an engine switch or a snapshot gap over 180 days are excluded (a league with none runs on the prior). Rates are per season; the prior pools vMLB and PPL seasons with equal weight per season; a league blends with it at `w = S / (S + 2)`; read through `evaluation.service.development_rates`. See `tools_reference.md`. |
| WAR projection and blend | `evaluation/player_value.py`, `evaluation/war.py` |
| All model constants | `evaluation/constants.py` |
| Model-epoch rules for stored history (`MODEL_EPOCH` in `constants.py`) | `evaluation/history.py`, `evaluation.service.history_same_epoch` |
| Per-player model inputs (ratings row, role class, bucket, level key, norm age, floor / ceiling scores) | `data/player_inputs.py`, `models/player_inputs.py` (`PlayerInputs`) |
| League inputs to the model (weights, run-space calibration, $/WAR, minimum salary, arbitration rules, development rates and the hidden development settings), loaded once | `config/evaluation_context.py`, `models/evaluation.py` (`EvaluationContext`) |
| Per-league calibration | `data/calibrate.py` |
| Pitcher run spine (calibrated; prices every pitcher: prospect FV, odds and surplus, established WAR, role re-prices): rate fits, runs per 9, WAR per 9 IP, innings, saturation anchors | `evaluation/pitcher_runs.py`, `data/pitcher_spine_data.py`, `models/pitcher_runs.py`, `PITCHER_*` in `evaluation/constants.py` |
| Batch composite/ceiling | `data/evaluation_engine.py` |
| Typed readers of the stored evaluation tables | `data/evaluation_store.py` |
| Evaluate players (FV pass, value pass, per-year value path); the single entry point | `evaluation/service.py` (`evaluate`), `data/evaluation_run.py` |
| Facade for everything else web / CLI use (contract projection, outcome odds from the stored distribution, pitcher performance residual, point prices, roster what-ifs, ratings analysis, batch trigger) | `evaluation/service.py`; spring slot facets in `evaluation/slot_facets.py` |
| Batch run and storage of the evaluations | `data/fv_calc.py` |

All files in `evaluation/` are pure. They have no database access and no global
state. The files in `data/` do the input and output.

League inputs reach the model through one object. `load_evaluation_context(league_dir)`
reads `model_weights.json`, `tool_weights.json`, `development_rates.json`, the league
settings and the finance settings, and returns an immutable `EvaluationContext`. No other
module opens those three weight files; `tests/test_architecture.py` fails the build if one
does. The web layer loads the context once per request, and each batch step loads it on
entry (`calibrate` rewrites the weights between steps). The software design for the rest of
this unification is in `.kiro/specs/evaluation-model-finalization/architecture.md`.

---

## 9. What Depends On This System

Many features read the value tables. A change to the model changes all of them.
This is the source of the "opaqueness" concern.

```
                         player_evaluation
                (fv, surplus, peak_war, bust_pct, fv_if_works)
                                 │
     ┌───────────────┬──────────┼──────────┬────────────────┐
     ▼               ▼          ▼          ▼                ▼
  Web player     Trade       Draft      Farm /          Offseason
  and team      tools       board      prospect        page (FA, arb,
  pages        (targets,   (value,    reports          options, Rule 5)
               assets,     merge)
               calculator)
```

Every box above trusts the value tables. None of them recomputes the model. So
the model is the single point of truth, and also the single point of risk.

---

## 10. Known Limits And Open Questions

These are the main areas that are not yet clean. The project backlog has the full
detail.

1. **The pitcher composite is still grade-space.** Pitcher FV, surplus and WAR come
   from the pitcher run spine (Section 5.2); the grade-space composite remains for
   the ranking and display columns. The facet spine and the pitcher spine are two
   separate run models.

2. **The composite-WAR fit differs by league.** The hitter composite tracks real
   WAR well in one league (correlation 0.62) but less well in two others (~0.47).
   The gap comes mostly from compressed source ratings, not a model fault. The
   same-year number is near a data ceiling. The next-year projection is strong.

3. **One league (PPL) runs hot on the FV grade.** The league assigns high ceiling
   scores. This is an upstream calibration difference, not an FV-logic fault.

4. **The dev_speed metric requires at least three snapshots in the current `model_epoch`.**
   `fv_calc._compute_dev_speed_pass` restricts each player's history to rows matching their latest
   snapshot's `model_epoch` (`evaluation/history.same_epoch`), so model-basis changes never emit
   phantom development or regression. Players stay unrated for `dev_speed` until three same-epoch
   snapshots accumulate.

5. **The composite and the stat projection can tell different stories.** For some
   proven MLB players, the ranking (composite) and the production (projection) do
   not agree. A plan exists to converge them, driven by data.

6. **Several older research documents are now historical.** They describe prototype
   stages, not the shipped model. See the next section.

---

## 11. Document Status

The authoritative registry is `docs/README.md`. This table is a quick reference
for the evaluation-related docs specifically.

| Document | Status | Note |
|---|---|---|
| `evaluation_system_overview.md` (this file) | **Living — current** | Single entry point for the pipeline. |
| `system_overview.md` — Key Design Decisions | **Living — current** | Reflects Sessions 92-94. Detailed and accurate. |
| `valuation_model.md` | **Living — current** | Updated Session 115 for the distribution-mean hitter FV. |
| `evaluation_model_findings.md` | **Living** | Current, but the accuracy tables are a Session 79 baseline (pre-run-space). |
| `archive/fv_war_pipeline_diagnosis.md` | **Historical** | Research trail for the Session 94 FV reframe. Final section matches shipped code; earlier sections are superseded prototypes. |
| `archive/evaluation_model.md` | **Historical** | Pre-run-space grade blend and old composite-anchored FV. |
| `archive/evaluation_engine_assessment.md` | **Historical** | Session 48 snapshot; predates the run-space work. |
| `archive/unified_evaluation_design.md` | **Historical** | The stat_confidence blend (Stage 3) shipped; the FV section is superseded. |

---

## 12. Where To Start A Simplification Review

The system is sound but has grown in layers. These are good places to look for
simplification, in order of likely value. All of these are tracked in
`docs/task_list.md` under "Findings Surfaced By The Session 95 Doc Audit".

1. **Retire or merge the stale documents** (Section 11). This alone removes most of
   the confusion. (Done Session 95 — docs classified and archived.)
2. **The pitcher path.** Decided: the pitcher run spine was built (pitcher evaluation
   steps 1-9). What is left is the grade-space pitcher composite used for ranking and
   display.
3. **Review the surplus multipliers.** Stage 4 applies several multipliers
   (development discount, certainty, scarcity, option value). Since Session 115
   hitter prospects, and since pitcher evaluation step 5 pitcher prospects, price risk
   through the outcome distribution and skip the development, certainty and option
   multipliers. The RP discount was removed at the step 5 review.
4. **Review the near-maxed blend in `player_value.py`.** The research trail shows it
   was once over-firing. Since Session 122 it does not apply to an outcome-distribution
   point (finalization item 6). It applies only on the single-path call (a prospect
   without a distribution, or an FV what-if). Confirm it is still needed there.
5. **Confirm the composite's role.** The composite now feeds the ranking and the
   WAR floor, but the hitter FV no longer reads off it. Make sure every remaining
   use of the composite is intentional.
