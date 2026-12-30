# Player Evaluation Model — Findings & User Guide

> **Status:** Living · **Owns:** model accuracy, empirical WAR drivers (`src/statsplusplus/evaluation/`)
> **Writing standard:** prose · **Last verified against code:** Session 153 (optional `view`/`view_loaded` pass-through kwargs in `evaluation/service.{outcome_display,odds_refresh_note}`, `#142` slice 2d — display plumbing only, no accuracy change); Session 131 (scarcity calibration/smoothing and guaranteed-year scarcity exclusion, `#18`, review polish — surplus rankings updated; FV/WAR accuracy tables unchanged); Session 126 (PAP scale for thousands-denominated leagues in evaluation/service.py and named PAP constants in evaluation/surplus.py — display only, no accuracy change)
> **Scope note:** The **Model Accuracy** tables are the Session 122 release-gate measurement (old `f38bd0c` vs
> new `6cf46b1`, finalization STATUS §5n / §5o). The empirical WAR-driver findings, defense/aging insights and
> calibration architecture below date from Session 79 and remain broadly valid. For current pipeline
> mechanics, see `evaluation_system_overview.md`.

*Accuracy last validated: Session 122 (release gate). WAR-driver findings: Session 79 (2026-08-10).*
*Leagues tested: vMLB and PPL (gate), eMLB (reference); Session 79 findings: EMLB, VMLB*

---

## Model Accuracy

Measured at the release gate (Session 122, finalization STATUS §5n / §5o) on as-of copies: each league was
rebuilt at an earlier date, both engines evaluated it, and the next season scored them. **Old engine:** `main`
`f38bd0c`. **New engine:** `6cf46b1` (the display build after it changes no model value). Scoring is season-level:
the scored season's WAR is scaled to the reference season's league level (factors vMLB 0.972 / 0.973, PPL
0.839 / 1.176, eMLB 1.059 / 1.022). CIs are paired bootstrap 90 % intervals over players. eMLB is reference only
(a partial scored season).

> **Fielding caveat:** the as-of prospect evaluations used fielding ratings and listed positions from 1.5-2.6
> seasons later (the rebuild read `ratings_history`, which held no fielding then). Every hitter-prospect result
> carries this bias.

### Established players: next-season WAR (R²)

Projection = each engine's expected WAR for the scored season; actual = that season's WAR (pitchers blended
`war` / `ra9war`); hitters >= 130 PA, pitchers >= 30 IP. **Last-season WAR** is the no-model baseline (his
previous season's WAR as the projection; not rescaled, reference only). Baseline commits: old `f38bd0c`, new
`6cf46b1`.

| League | Role | n | Old R² | New R² | New - old [90 % CI] | Last-season WAR R² |
|---|---|---|---|---|---|---|
| vMLB | Hitters | 152 | .266 | .570 | +.305 [+.195, +.439] | .125 |
| vMLB | Starters | 69 | .393 | .457 | +.065 [+.001, +.117] | -.037 |
| vMLB | Relievers | 90 | -.401 | .141 | +.542 [+.189, +.964] | -.170 |
| PPL | Hitters | 139 | .310 | .361 | +.051 [-.065, +.176] | .188 |
| PPL | Starters | 56 | .462 | .411 | **-.051 [-.096, -.005]** | .529 |
| PPL | Relievers | 42 | -2.010 | .091 | +2.101 [+.533, +5.090] | -.071 |
| eMLB (ref) | Hitters | 222 | .507 | .554 | +.048 [+.013, +.091] | .508 |
| eMLB (ref) | Starters | 87 | .360 | .374 | +.014 [-.049, +.066] | .223 |
| eMLB (ref) | Relievers | 114 | -.684 | .089 | +.773 [+.469, +1.206] | -.516 |

- The new engine beats the old in every vMLB and PPL role except PPL starters. That miss is accepted as a known
  miss tied to playing-time variance (starter innings): its CI includes -.02.
- Last-season WAR beats both engines only for PPL starters (.529) and is close for eMLB hitters (.508 vs .554).
  Elsewhere it is far behind, and it is negative for every reliever group.
- Bias at full stat confidence (.95-1.00), mean actual - projected, new (old): vMLB hitters -0.06 (-0.78),
  starters -0.02 (+0.03), relievers +0.01 (-0.67); PPL hitters +0.20 (-0.50), starters +0.60 (+0.23),
  relievers +0.26 (-1.56).

### Prospects: ranking on value, within role (Spearman)

Org prospects (non-MLB, graded by both engines, stat confidence < .5), by the new engine's role. Outcomes in the
scored season: **arrival** (reached MLB) and **value** (MLB WAR if he arrived, else 0). FV and surplus are each
engine's stored values; **floor-only** ranks by current ratings with no development (the spine at current
ratings), the no-development baseline. Baseline commits: old `f38bd0c`, new `6cf46b1`.

These tables score prospects and next-season WAR. Established players' surplus has been signed since §6f (guaranteed money is owed); the tables were measured before that change and do not use it.

| League | Role | Outcome | n (non-zero) | FV old | FV new | FV new - old [90 % CI] | Floor-only (new) | Surplus old | Surplus new | Surplus new - old [90 % CI] |
|---|---|---|---|---|---|---|---|---|---|---|
| vMLB | Hitters | Arrival | 3,355 (93) | .203 | .232 | +.029 [+.023, +.036] | .250 | .234 | .247 | +.013 [+.004, +.022] |
| vMLB | Hitters | Value | 3,355 (93) | .101 | .110 | +.009 [+.001, +.016] | .108 | .121 | .123 | +.002 [-.008, +.012] |
| vMLB | Starters | Arrival | 1,109 (27) | .246 | .248 | +.003 [-.002, +.007] | .262 | .286 | .263 | -.023 [-.030, -.015] |
| vMLB | Starters | Value | 1,109 (27) | .156 | .155 | -.001 [-.006, +.004] | .166 | .180 | .164 | -.016 [-.023, -.007] |
| vMLB | Relievers | Arrival | 1,348 (51) | .298 | .306 | +.008 [+.002, +.014] | .308 | .330 | .389 | +.059 [+.035, +.085] |
| vMLB | Relievers | Value | 1,348 (51) | .103 | .105 | +.002 [-.003, +.008] | .098 | .131 | .155 | +.024 [-.001, +.051] |
| PPL | Hitters | Arrival | 1,301 (48) | .185 | .223 | +.038 [+.024, +.053] | .241 | .159 | .201 | +.042 [+.027, +.059] |
| PPL | Hitters | Value | 1,301 (48) | .041 | .025 | -.016 [-.031, -.001] | .018 | .063 | .044 | -.019 [-.037, -.000] |
| PPL | Starters | Arrival | 478 (12) | .239 | .257 | +.018 [+.002, +.033] | .261 | .237 | .229 | -.008 [-.019, +.003] |
| PPL | Starters | Value | 478 (12) | .050 | .047 | -.004 [-.020, +.014] | .050 | .051 | .052 | +.001 [-.009, +.011] |
| PPL | Relievers | Arrival | 457 (12) | .215 | .223 | +.008 [-.007, +.024] | .232 | .206 | .205 | -.001 [-.057, +.051] |
| PPL | Relievers | Value | 457 (12) | -.026 | -.030 | -.004 [-.020, +.011] | -.017 | -.002 | -.031 | -.029 [-.091, +.022] |

- The new FV is within -.02 of the old on arrival and value in every role, and better for vMLB hitters. The
  release gate passes on value.
- Floor-only (current ratings, no development) still out-ranks FV on arrival in every role: one season
  is mostly a near-ready player's outcome. FV adds development on top of that floor.
- The new starter surplus ranks vMLB starters worse than the old surplus (value -.016, arrival -.023). Smoothing
  adds option value to FV 35-40 starters, which reshuffles the low tier. Check this before ranking pitcher
  prospects by surplus.
- Samples are thin: 27 vMLB starters and 12 PPL starters reached MLB. Re-score with a second post-as-of season.

### Reading R²

R² is the share of the spread in next-season WAR that the projection explains. A negative R² means the
projection does worse than predicting the group's average for everyone (the old engine's relievers). The rest is
season noise (injuries, luck, role and playing-time changes) and what the ratings do not capture.

**Historical (Session 79, grade-space composite, pre-run-space):** the margin-of-error table below describes the
old composite scale. It is kept for reference; the player page's Outlook panel and fan chart show
each player's current range.

**Practical margin of error by composite tier:**

| Composite | Expected WAR | Realistic Range | Confidence |
|---|---|---|---|
| 40-45 | 0.0-0.5 | -0.5 to 1.5 | Low (replacement level, volatile) |
| 45-50 | 0.5-1.5 | 0.0 to 2.5 | Moderate |
| 50-55 | 1.5-2.5 | 0.5 to 4.0 | Moderate |
| 55-60 | 2.5-4.0 | 1.5 to 5.5 | Good (clearly above average) |
| 60-65 | 4.0-5.5 | 2.5 to 7.0 | Good (star-level production likely) |
| 65-70 | 5.5-7.5 | 4.0 to 9.0 | High (elite, but exact level varies) |
| 70+ | 7.5+ | 5.5+ | High (MVP candidate) |

---

## How to Use Our Ratings vs OVR

### When Our Composite Is More Reliable

- **Pitchers** — Our model captures tool importance (especially movement/HRA
  dominance) better than OVR in most leagues
- **Prospects** — No stat history means tools are the only signal; our composite
  is purpose-built for tool evaluation
- **Defense-first players** — We properly weight infield defense (15% for SS/2B/CF);
  OVR may undervalue elite defenders
- **Identifying undervalued profiles** — Players whose tools are distributed in
  ways OVR doesn't reward but the sim engine does

### When OVR Is More Reliable

- **Established hitters with 2+ years of stats** — OVR has access to hidden
  attributes (clutch, consistency, groundball tendency) that affect hitter WAR
- **DH/1B/COF types** — Pure offense evaluation where OVR's hidden factors matter
- **Leagues with compressed tool distributions** (20-80 scale) — Less information
  in tool ratings means OVR's additional hidden data gives it an edge

### When They Disagree

| OVR vs Composite | What It Means | Action |
|---|---|---|
| OVR >> Composite | Player has strong hidden attributes or is a better "gamer" than tools suggest | Trust OVR for current production; our model may underrate |
| Composite >> OVR | Tools project better than OVR thinks; possibly defense-driven or movement-dominant pitcher | Potential buy-low candidate; investigate WHY |
| Both agree: high | Strong confidence in production | Safe bet |
| Both agree: low | Strong confidence player is limited | Don't overpay |

---

## What Drives WAR Production (Empirical Findings)

### Hitters

| Factor | EMLB correlation | VMLB correlation | Notes |
|---|---|---|---|
| Contact | r = +0.59 | r = +0.35 | Dominant predictor in both |
| Power | r = +0.44 | r = +0.15 | Important in EMLB, low-signal in VMLB |
| Eye | r = +0.42 | r = -0.03 | League-dependent (irrelevant in VMLB) |
| Gap | r = +0.21 | r = +0.20 | Consistent moderate signal |
| Speed | r = +0.19 | r = +0.17 | Underrated — speed×contact interaction real |
| Infield range | r = +0.28 | r = +0.16 | Major missing factor before recalibration |
| ISO (stat) | r = +0.25 residual | r = +0.24 residual | Extra-base production beyond tool prediction |

**Key interaction:** Speed × contact synergy (r=+0.18 with residual). Fast players
with good contact produce more WAR than the linear sum predicts (infield hits,
extra bases, defensive pressure).

**Contact composition:** Contact = BABIP + AvoidK internally. BABIP drives WAR
(r=0.42), AvoidK adds minimal value (r=0.06). However, the composite contact rating
is already an optimal blend — decomposing it produces noisier individual predictions.

### Pitchers

| Factor | EMLB correlation | VMLB correlation | Notes |
|---|---|---|---|
| Movement/HRA | r = +0.56 | r = +0.50 | Dominant predictor (HR prevention) |
| Stuff | r = +0.38 | r = +0.16 | Important in EMLB, compressed in VMLB |
| Control | r = +0.37 | r = +0.13 | Similar pattern to stuff |
| Stamina | r = +0.33 | r = +0.18 | Innings volume effect |

**Key finding:** Movement (or its component HRA) is the single most important
pitcher tool. It prevents home runs, which are the largest single-event run
producers. When HRA is available as a separate rating, it's a marginally cleaner
signal than the composite movement rating (r=0.927 correlation between them).

**Rate-level view (pitcher run spine, Session 121).** The correlations above are against season WAR, which mixes rates with
innings volume. Per batter faced, the ratings separate cleanly: stuff drives strikeouts (+.3 to +.45 pp of K % per point,
R-squared .66 to .71), control drives walks (-.23 to -.28 pp, R-squared .48 to .55), movement / HRA drives home runs (-.09 to
-.115 pp, R-squared .23 to .33), and PBABIP has a small, stable effect on BABIP (R-squared .03 to .04). Arsenal depth, velocity
and stamina add nothing to the rates. Below rating 30 the spine's run values hold within about 0.1 runs per 9 of the realized
ones in vMLB and eMLB; PPL's lowest band runs about 0.3 runs per 9 worse than the line. Starters get about +.05 WAR per 9 IP at equal runs from WAR accounting. See
`.kiro/specs/pitcher-evaluation/design.md` section 2 and `scripts/research/pitcher_spine_report.py`.

### Defense

Defense was severely underweighted in the original model. Residual analysis showed
infield range (IFR) had r=+0.36 with WAR AFTER accounting for composite — the
largest missing factor.

Fixed: SS/2B defense now 15% of composite (was 5%), 3B at 10% (was 0%), CF at 15%.

### Aging

Longitudinal analysis (tracking same players over time, avoiding survivorship bias)
shows league-specific aging curves that differ significantly from real-baseball
assumptions. Per-league curves are calibrated and stored in `model_weights.json`.

### Imbalance Penalties

Tested whether extreme tool profiles (one dominant tool + weak others) predict
underperformance. Results are league-specific:
- EMLB hitters: penalty HURTS prediction (removed, threshold=999)
- VMLB hitters: penalty helps slightly (kept)
- Pitchers: marginal positive effect in both leagues

Thresholds calibrated per-league via `model_regression.py --calibrate`.

---

## Structural Limitations (Cannot Be Improved With Current Data)

1. **Hidden attributes** — OOTP's OVR includes clutch, consistency, durability,
   groundball/flyball tendency, and other factors not visible in scouting reports.
   These account for most of the remaining gap on hitters (~6% R²).

2. **Batted ball type** — Whether a hitter is a flyball, line drive, or groundball
   hitter affects ISO and WAR production. Not captured in tool ratings. Partially
   captured by stat blending (OPS+ includes SLG).

3. **Year-to-year randomness** — Even a perfect model can't predict WAR perfectly.
   Injuries, role changes, hot/cold streaks introduce ~30% irreducible variance.

4. **Compressed tool distributions** — In 20-80 scale leagues (VMLB), pitcher tools
   (stuff SD=3.6, control SD=4.2) simply don't differentiate players enough.
   There's not enough information in the ratings to predict outcomes.

5. **Platoon splits** — Players with strong/weak platoon splits perform differently
   against LHP vs RHP. Our model uses overall ratings with L/R averaging but doesn't
   fully model the platoon deployment effect on total WAR.

---

## Calibration Architecture

All model parameters are derived automatically from each league's data:

```
calibrate.py runs on league setup/recalibration:
  → tool_weights.json (per-position offensive/defensive/baserunning weights)
  → model_weights.json (aging curves, WAR tables, imbalance thresholds)

model_regression.py --calibrate (supplemental):
  → Aging curves (longitudinal, survivorship-bias-free)
  → Imbalance penalty thresholds (per-league R² validation)
```

Key calibration principles:
- Peak-age players only (27-32) for stable ratings
- 2-year window for robust sample size
- WAR as regression target (not FIP)
- No min-weight floors — data determines tool importance
- High-level ratings only (no component multicollinearity)
- Adaptive age range for smaller leagues

---

## Future Improvement Opportunities

*For when we return to model tuning. Tracked in `docs/task_list.md` ("Findings
Surfaced By The Session 95 Doc Audit" for the weak-side-contact and ISO items).*

1. **Ratings history integration** — Use per-year rating snapshots in calibration
   instead of current ratings against historical stats (eliminates any remaining
   staleness). Requires `ratings_history` table.

2. **Weak-side contact bonus** — Identified r=+0.12 signal for balanced L/R splits.
   Not implemented yet.

3. **Stat blending for ISO** — ISO (SLG-AVG) has r=+0.25 with WAR residual.
   Current stat blending uses OPS+ which includes SLG, but a direct ISO component
   might add signal.

4. **VMLB pitcher improvement** — Compressed tool distributions limit us. Possible
   approaches: arsenal quality modeling, pitch-specific ratings integration.

5. **Platoon modeling** — L/R split ratings are available. A platoon-aware composite
   could add ~1-2% R² for hitters.
