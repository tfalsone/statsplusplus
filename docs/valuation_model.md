# Player Valuation Model

> **Status:** Living · **Owns:** surplus/valuation model (`src/statsplusplus/evaluation/{surplus,player_value}.py`)
> **Writing standard:** prose · **Last verified against code:** Session 131 (affiliate-scoped age 24–32 empirical MLB-absorption scarcity calibration, smoothed `SCARCITY_MULT_DEFAULT`, wired `weights.scarcity_mult`, and scarcity excluded from guaranteed-year blocks, `#18`, review polish); Session 126 (PAP scale constants named in evaluation/surplus.py — no model change, `#67`)

Plain-language explanation of how Stats++ values prospects and MLB players.
For the full pipeline, see `evaluation_system_overview.md`. For implementation
details, see `system_overview.md`. For constant tables, see `src/statsplusplus/evaluation/constants.py`.

---

## Design Principles (Session 51)

These decisions define the model's scope and are not subject to incremental tuning:

1. **Composite = pure tool value.** The composite score is a tool-weighted assessment on the 20-80 scale, identical in methodology for prospects and MLB players. It does not incorporate "proven-ness," track record, or stat performance. This provides a unified basis for comparing players across the prospect/MLB threshold.

2. **FV = projected value from the ceiling, risk-discounted.** FV answers "what
   does this player become if he develops?" — computed (hitters, Session 94) as a
   WAR projection off potential ratings, discounted by the probability of
   realizing it. Risk is BOTH that realization discount *inside* the grade AND a
   separate variance **label** ("how confident"). The discount must be in the
   grade (or every toolsy teenager is an FV 60); the residual uncertainty is the
   label.

3. **No "+" grades.** Clean 5-point FV tiers (40/45/50/55/60/65/70). The risk dimension is **Bust %** (with the *Upside* and its upside risk label) from the outcome distribution, for hitters and (since pitcher evaluation step 4) pitchers; the Low/Medium/High/Extreme label is still stored.

4. **MLB players get a performance-blended score** in addition to the pure tool composite. The blended score (`composite_score` in the DB) incorporates stat signal for MLB players; the pure tool score (`tool_only_score`) is always available for apples-to-apples comparison.

5. **Composite-OVR divergence is a feature.** Our composite runs +7-8 above the game's OVR for developing prospects. This gap IS the development upside — the difference between what the tools say and what the player has proven. The FV system handles this via ceiling-credit (less credit for players far from their ceiling).

6. **Sub-MLB floor penalty.** Tools below 35 (the MLB P5 threshold) impose a composite-level penalty. Empirically, MLB hitters with a sub-35 tool underperform their OVR by ~0.3-0.5 WAR/season. Rate: 0.25 composite points per point below 35.

7. **Development comes from measured, per-league rates.** Gap closure, the end of development and the growth of young established players all read one source: the league's development rates (the common vMLB + PPL prior blended with the league's own seasons, `development_rates.json`). Years-to-MLB is still calibrated per league from cross-sectional data.

8. **Durability and injury risk are out of scope** for the current model.

9. **Platoon exposure is a future investigation.** The composite uses overall ratings; the FV platoon penalty (-2/-3 for severe splits) partially addresses this. Full platoon modeling requires research into how to properly value platoon contributors.

---

## Core Concepts

## Core Concepts

Every player has a **surplus value** — the difference between what they're worth on
the field and what they cost in salary over their remaining team control. A player
earning $2M who produces $15M of value has $13M of surplus. Surplus is the currency
of trades: a fair trade has roughly equal surplus on both sides.

**$/WAR** is the market rate for one win above replacement, derived from actual
contracts in the league: what the league pays now for the wins the model expects those players to produce
(current-year salary over expected full-season WAR; §6k). This converts WAR into dollars, so a fair long-term deal
no longer shows as an overpay. Each evaluation run recomputes it.

---

## Prospect Valuation

### FV Grade (Future Value)

FV is a scouting-style grade on the standard 20-80 scale that estimates a prospect's
MLB value. It answers: *how good could this player become if he develops?*

**As of Session 115 (hitters), FV is the role grade of the EXPECTED peak WAR of the
player's outcome distribution** (outcome-distribution spec Phase 4a). The
distribution spans the owned floor (pure tool grade) to the ceiling:

    floor_WAR    = WAR of the tool grade;  ceiling_WAR = WAR of the ceiling
                   (run-space spine, tail-saturated)
    F            = realized share of the gap on one of 512 development paths, drawn year by
                   year from the league's measured development rows (since finalization
                   STATUS 3yy; a path may end below the floor, never above the ceiling)
    mean_WAR     = floor_WAR + mean(F) × (ceiling_WAR − floor_WAR)
    FV           = documented FV→WAR ladder⁻¹(mean_WAR) − documented penalties

- **One ladder for every hitter position** — `FV_TO_PEAK_WAR_DEFAULT` (40 = 0.5,
  45 = 1.2, 50 = 2.0, 55 = 2.9, 60 = 4.2, 65 = 5.5, 70 = 7.0 WAR) plus the sub-40
  ladder (monotone at any league floor). FV grades the mean of max(peak WAR, 0): a bust counts as replacement, as surplus already floors it. The run-space WAR already includes positional value, so the old
  per-league, per-position OVR-derived ladders (`FV_TO_PEAK_WAR_BY_POS`, which let
  some FVs exceed the ceiling) are retired for hitters. `calibrate` no longer writes
  hitter FV tables, and since pitcher evaluation step 8 no SP / RP tables either (one ladder for pitchers too).
- **A bust is a development path** that ends near or below the floor. The former
  provisional bust prior and the closure Beta are retired (finalization STATUS 3yy).
  The ×1.1 `FV_CEILING_STRENGTH` upside knob is retired.
- **Penalties** (Scouting accuracy L: −5; weak platoon split: −5) apply after the
  distribution-mean grade, exactly as before.
- **Outcome columns** from the same distribution: the *Upside* (`fv_if_works`, ladder
  grade of the P90 peak WAR, floored at fv_continuous; R-C3, finalization STATUS 3uu / 3yy), `bust_pct` (P(peak below the FV-40 role)),
  `star_pct` (P(peak at the FV-60 role or above)). Displays show the *Upside* (with its upside risk label: Low < 3, Medium 3-6, High 6-10, Very High 10-14, Extreme ≥ 14 grade points above FV) and Bust %
  for hitters (pitchers store them too since step 4; their display panel moves at step 8); the risk label
  is still written for everyone and is the fallback before a league's first refresh on this model. Star % displays `--` when the whole distribution
  stays below the FV-60 WAR (`star_capped`, finalization §5k); the stored value is unchanged.
  The stored outcome view also carries the player page's projection views (finalization §6z: per-age bands, the
  gap-closure share at 3 in 4 / 1 in 2 / 1 in 4 / 1 in 10, potential odds), computed from the same distribution; no
  value, FV or surplus reads them.
- **Gap closure is the measured effective closure by age 27** (stall and potential cuts included); the former 23+ caps are retired. Ages after the end of development have closure 0.
- **Hitter-prospect surplus is an expectation over the same distribution** (Session
  115, Phase 4b): see Prospect Surplus below.
- **Role ladder below 40** (`FV_SUB40_WAR_LADDER`: 35 up/down AAAA, 30 org,
  25/20 fringe) lets below-replacement talent grade sub-40 per the industry role
  scale instead of flooring at 40. These are TALENT grades; a **prospect's surplus
  keeps its $0 floor** separately (he can be released at no cost). An established
  player on guaranteed money can be below $0 (see "Owed money" below). The same ladder prices
  sub-40 players in surplus, so a 30 or 25 no longer values as a 40.

**Pitchers** are graded from their own peak-WAR distribution (pitcher evaluation step 4): current and potential
stuff, movement tool and control carried along the league's development paths, priced through the pitcher run spine,
on the same absolute ladder as hitters. A reliever's FV carries the role through his lower WAR, so relievers mostly grade
40-45 (no FV 50 reliever on the frozen leagues), which matches how analysts grade relief prospects. A pitcher's
minor-league results do not move his FV: the performance-adjusted ceiling no longer applies to pitchers, and its
measured replacement is held because it did not predict better out of sample. Pitcher prospect
surplus (step 5) is the expectation over the same distribution, each point priced at its own WAR, with the development,
certainty and option multipliers off (the hitters' rule). The legacy composite-gap FV path
is now only the hitters' fallback when run-space calibration is unavailable.

**Risk label** (variance of the outcome; pitchers and the pre-refresh fallback only,
since hitter displays use Bust % from the distribution):
- Low: development confidence ≥ 0.40 (or near-maxed)
- Medium: ≥ 0.25
- High: ≥ 0.15
- Extreme: < 0.15

Development confidence combines the measured closure (per league), age-based
discount, gap normality for age, and character traits (work ethic, intelligence).

**Modifiers** (both FV paths): weak platoon split
(weaker-side contact / stuff ≤ 25 and a gap ≥ 10) −5. (The scouting-accuracy L −5 is removed, finalization §5h:
accuracy has no measured effect on the development mean or spread, §5b.) Work ethic and intelligence
move only the risk label.

**No reliever FV discount or cap** (since pitcher evaluation step 4): the former 85 % ceiling scale and the FV-55 cap
counted the role a second time on top of the reliever's lower WAR. **No reliever surplus discount either** (since the
step 5 review, for prospects and established relievers): the former 0.35-0.65 multiplier counted the role again on top
of the reliever's lower WAR.

**FV grades use 5-point increments** (40, 45, 50, etc.) with no "+" modifier.
Bust % and the *Upside* provide the granularity that "+" was capturing.

### Prospect Surplus

Surplus converts the prospect's projection into a dollar value representing what
he is worth in a trade. It projects six years of team control (3 pre-arb + 3 arb)
and sums up the difference between market value and salary in each year.

**Hitter prospects (Session 115, outcome-distribution Phase 4b): expected value.**
Surplus is the probability-weighted average of the surplus at each point of the
player's outcome distribution (the bust point at the floor plus nine equal-weight
non-bust quantiles). Each point is priced by the steps below with its own peak WAR,
and the **development discount, certainty multiplier and option value are turned
off** — the distribution already holds that risk and upside. Scarcity, the time
discount, salary/arb, the ramp and aging still apply per point, and each point keeps
the $0 floor. Each point is priced at its own WAR, the one FV reads: no blend toward
the composite's WAR (stat confidence or near-maxed) and the league's FV-20 floor in
the FV-to-WAR step, so the stored peak WAR is the distribution's mean. A point still
developing (some MLB time, gap left) climbs year by year from the WAR of its current
ratings toward its own WAR on the same chain, not on the composite's WAR table. **The documented FV
penalties reach surplus too:** a weak-platoon penalty becomes a WAR shift
`mean_WAR − peak_war_from_fv(fv_from_peak_war(mean_WAR) − penalty)`, subtracted from
every point before pricing, so FV and surplus tell the same story. One function
(`data/prospect_valuation.py`) prices the stored surplus, the player-page breakdown
and `trade_calculator.py`, so they agree exactly.

**Both distributions carry the talent residual** (finalization §5k; `evaluation_system_overview.md` §5.4), so
surplus is priced on the same smoothed distribution as FV and the odds display. There is no reliever-only rate.

**Pitcher prospects (pitcher evaluation step 5): expected value** over the pitcher
distribution, with the same multipliers off. The points are equal-weight
mid-quantiles (`EXPECTATION_POINTS`) of the 512 development paths, and each is priced at its own
peak WAR directly (Step 1's ladder, the Step 2 blend and the reliever tool-WAR cap
are skipped, because the point already is a WAR). The FV penalty is a WAR shift on
the absolute ladder, never negative. Per-year WAR is floored at 0. Established
players keep the single-point model with the multipliers below. Two terms still
differ by role: scarcity's ceiling shift (SP +2, RP −2) and the arbitration salary
model, which projects a reliever's arbitration salaries at about a third to a half
of a starter's, so at equal WAR a reliever now carries more surplus than a starter.

**Step 1 — Peak WAR.** The FV grade maps to an expected peak WAR per season.
Hitters use the documented ladder at every position (`FV_TO_PEAK_WAR_DEFAULT`:
40 = 0.5, 45 = 1.2, 50 = 2.0, 55 = 2.9, 60 = 4.2, 65 = 5.5, 70 = 7.0), the exact
inverse of the FV grade. SP and RP keep their own tables, calibrated per league
from the Ovr→WAR regression via `calibrate.py` and stored in
`config/model_weights.json` (pitchers accumulate less WAR per grade).

**Step 2 — Realization blend.** For prospects who are nearly maxed out (Ovr close
to Pot), the model blends the FV-based peak WAR with the player's actual current
WAR output. A fully maxed player (Ovr = Pot) uses 100% current production; a
developing player (Ovr/Pot < 0.7) uses 100% FV projection. This prevents a
discontinuity where a AAA player's value would jump dramatically on the day they
get called up to MLB.

**Step 3 — Year-by-year projection.** For each of the six control years:

- WAR is adjusted for aging (peaks at 27-28, declines ~5-10%/yr from 29+, steeper for pitchers)
- Early years are ramped (60% of peak in year 1, 80% in year 2, 100% after). The ramp is a playing-time
  assumption: the stored value path keeps the ramped WAR (`war`, used for surplus) and the full-season
  talent WAR without it (`war_rate`, used by the depth chart and spring, which allocate playing time)
- Market value = WAR × $/WAR, time-discounted at 5% per year
- Salary = league minimum for pre-arb years, then arb percentages (21%/18%/34% of market value).
  Pitchers (since the pitcher evaluation step 7 review) and hitters (finalization Phase 4) in leagues with standard
  arbitration instead use the league's own arbitration contracts: one curve on WAR and arbitration year per player type
  (starters and relievers share one, so a reliever is not paid less than a starter at the same WAR). Perpetual arbitration
  keeps its own model (growth on career WAR, capped at a measured dollars-per-WAR ceiling that does not move with the market rate)
- Surplus = market value minus salary
- Each year's WAR is the talent WAR times the league's usage factor: a regular is expected to play a little less than the season the WAR is priced at (injuries, minor-league time, benching), so hitters are scaled by about .92-.96, measured per league (`data/usage_factor.py`); pitchers are not scaled, because their priced basis already averages pitchers who pitched. A hitter's projected arbitration salary uses the same scaled WAR. Only the dollars move; FV and the peak WAR do not.

**Step 4 — Adjustments** (single-point model only; distribution-priced prospects keep only scarcity).
The raw surplus total is multiplied by three factors:

- **Development discount** (0.15 to 0.95): probability the player actually reaches
  their projected FV. Higher levels = higher probability. Flattened curve (Session 33):
  AAA 0.88, AA 0.78, A 0.68, Rookie 0.45, Intl 0.35. Adjusted for age at 4%/yr —
  younger players at a given level get a bonus, older players get a penalty.

- **Certainty multiplier** (0.85 to 1.0): how much of the ceiling is already
  realized. A player at 30% of their Pot gets a penalty (-15%). Capped at 1.0 —
  no bonus for maxed prospects (proximity already rewarded by dev discount and
  time-value discount).

- **Scarcity multiplier** (0.0 to 1.0): based on ceiling score (or normalized
  Pot), not FV. Low-ceiling players (40–44) are freely available on waivers and
  minor league free agency, so their theoretical surplus has little real trade
  value. Calibrated mid-season from empirical MLB absorption among MLB-ready
  rostered players (ages 24–32) across the primary league and affiliate minor
  leagues (`ceiling_score` primary with `norm(pot)` fallback, 3-band interior
  smoothing, degeneracy-checked via `parse_scarcity_table` /
  `is_valid_scarcity_table`). `compute_player_value` reads the validated
  `weights.scarcity_mult` and falls back to the smoothed 40–60
  `SCARCITY_MULT_DEFAULT` when absent, malformed, or degenerate.
  Position-adjusted: premium positions get a ceiling shift before scarcity lookup
  (SS: +4, CF: +2, SP: +2, C/2B/3B: +1, COF/RP: -2, 1B: -3). For defense-dependent
  positions (CF/SS/C/2B/3B), the shift scales with defensive potential rating
  (full at 70+, linear 50-70, zero below 50).

**Step 5 — Option value** (single-point model only; no prospect in a league evaluated on the distribution model uses it). The model computes upside scenarios: what if the player
develops beyond their current FV? It blends base, mid-ceiling, and full-ceiling
outcomes weighted by probability. Probabilities scale with two factors: youth
(+5%/yr under 20) and the Pot-FV gap (wider gap = more development runway). A
Pot 80 / FV 50 player gets ~30% base / 45% mid / 25% ceiling; a Pot 52 / FV 50
player gets ~60% base / 30% mid / 10% ceiling. The final surplus is the higher
of the base and the option-weighted value.

---

## MLB Player Valuation

### Contract Surplus

For MLB players, surplus is the difference between projected on-field value and
actual contract cost over remaining team control.

**Owed money.** Guaranteed money is owed, so surplus can be negative ("owed more
than he is worth"). Each remaining year counts by the option the team holds:

| Year | Counts |
|---|---|
| Guaranteed: a signed year, the current season, a player-option year | value − salary, its real sign. Positive guaranteed blocks exclude `scar_mult` (priced at `1.0×` for `sc = 1.0` established players, symmetric with negative guaranteed blocks; lower-`sc` signed players keep non-scarcity multipliers). Negative block totals are unscaled (`1.0×`). |
| Team or vesting option | `mult` (including `scar_mult`) × (value − salary) when positive, else at worst minus the buyout (the team declines) |
| Arbitration or pre-arb | `mult` (including `scar_mult`) × max(0, value − salary): the team can non-tender or release |

**Season in progress (§6i).** Year 0 of a player already in the majors is the current
season, so only the part still to be played counts: the stored year 0 value, salary
and surplus are the full-season figures times the share of the regular season still to
play (his team's games played against the league's full schedule), and the WAR shown
is the expected remaining WAR. Later years count in full. Spring counts year 0 in full.
Once the regular season is over the finished season counts for nothing: the path
starts at the next season, with every control year kept (service time already
includes the finished season; a contract's `current_year` still indexes it, so the
signed years start one later). The schedule length is the median games per team in
the latest earlier season with games; a league with no earlier season is not
pro-rated. The shared reader is `statsplusplus.data.season_clock`.

A prospect (an outcome point, or a graded player under stat confidence 0.5 aged 25 or
less, signed or not) keeps the $0 floor and `scar_mult`, because he can be released at
no cost. Any other player with a signed contract owes it; positive guaranteed-year
blocks exclude `scar_mult` while team-option and arbitration/pre-arb years retain it
(`#18`). Trade scenarios (0.85 / 1.00 / 1.15) scale only a positive surplus; a negative
one is the same in every scenario. Not modelled: no-trade clauses, incentives, and
whether declining an option cancels later years.

**WAR projection** uses a blend of two approaches:

- **Stat-based WAR**: recent performance, weighted toward the most recent season
  (3yr weighted average with 60/30/10 splits). Pitcher WAR blends standard WAR
  with RA9-WAR for stability.
- **Ratings-based WAR**: **hitters** (since item 1, finalization STATUS 3ww) take
  their current tool ratings through the league's anchor chain: the tool-only score
  to runs above average at the bucket, runs to WAR, and the saturation at both tails.
  This is the same mapping the FV grade and the outcome points use. The older
  position-specific composite -> WAR regression (`COMPOSITE_TO_WAR`) was fitted on
  surviving regulars and over-projected established hitters (vMLB next-season
  bias −0.54 WAR; held-out R² .252, now .477). `calibrate.py` still writes it as
  report output for one release, but valuation does not read it. A league without the
  run-space calibration falls back to the OVR -> WAR table. **Pitchers** (since pitcher evaluation step 7) use the
  pitcher run spine instead: their current stuff, movement and control go through the
  league's rate fits to runs and WAR in their role. A young pitcher's later years grow
  each tool toward its potential at the league's measured per-tool rates.

**For hitters, the ratings-based projection leads; the MLB stat sample is a
capped adjustment.** A next-season hold-out showed ratings predict future WAR
better than a player's own recent WAR at every sample size, so the stat sample
is blended in at a slow, capped weight that never exceeds ~0.30 (≈0.12 at a third
of a season, ≈0.25 at a full season). This stops an unlucky part-season from
halving a good hitter's projection — and symmetrically stops a lucky part-season
from inflating a weak one. (This is separate from "prospect vs established"
treatment, which still fully fades the prospect discounts once a player has a real
track record.) **Pitchers** work the same way — the ratings projection leads and
the WAR sample is a capped adjustment: starters cap at ~0.30 like hitters;
relievers at ~0.35, set by a next-season hold-out on the pitcher run spine at the
pitcher evaluation step 7 review: the spine's reliever projection predicts next
season weakly, so the record earns a little more weight than for starters. Pitchers who convert between SP and RP use their prior role's
stats scaled by IP ratio (SP→RP × 0.46, RP→SP × 2.15) rather than being treated
as unproven.

**Salary** comes from the actual contract if one exists. For pre-arb players, the
model estimates remaining control years from games-based fractional service time —
each year's games played is converted to a service fraction using role-adjusted
denominators (hitters: g/162, SP: gs/32, RP: g/65), then summed across career.
Pre-arb players use floor(svc); arb players use ceil(svc) to account for
unobservable roster days. Arb salaries are projected using an Ovr-based exponential
model calibrated to actual league arb outcomes. If projected arb salary exceeds
market value, the player is assumed to be non-tendered (control truncated).

**Aging curve** projects WAR decline year by year, calibrated from league data (Session 37).
OOTP aging is more aggressive than IRL. Hitters decline ~5%/yr at 29-30, ~10%/yr 31-32,
~12%/yr 33-35. Pitchers decline slightly faster from 31+ due to injury and velocity risk.
Known issue (finalization STATUS 3oo-3uu): the tables multiply a peak that is already
built from current (aged) ratings, so part of the decline is counted twice. A measured
additive curve that removes the double count was tested and is held for a later
release. For starters, the tables land near the realized decline: surviving starters
lose WAR faster than their ratings imply.

**Scarcity premium** adjusts market value by position. Premium positions (SS +10%, CF/SP +6%,
C/2B/3B +3%) are harder to replace on the open market, so their WAR is worth more.
Abundant positions (COF/RP −6%, 1B −9%) are discounted. This makes the contract model
consistent with the prospect model's scarcity adjustment.

---

## How FV and Surplus Relate

FV and surplus measure different things:

- **FV** is a scouting grade — it tells you how good the player projects to be,
  adjusted for position (RPs are discounted). It's useful for comparing prospects
  within a position and for quick-glance rankings.

- **Surplus** is a trade value — it tells you what the player is worth in a deal.
  It factors in everything FV doesn't: age, level, development risk, years of
  control, salary, scarcity, and positional WAR differences.

Two players with the same FV can have very different surplus values. A 20-year-old
FV 45 SP in AA is worth more than a 25-year-old FV 45 SP in AAA because the younger
player has more development runway and more cheap control years ahead.

FV and surplus rankings should generally agree on the top tier (the best prospects
are the best prospects). Where they diverge is informative:

- **FV higher than surplus rank**: the player grades well but has risk factors
  (old for level, high bust probability, low scarcity ceiling)
- **Surplus higher than FV rank**: the player's grade is modest but the economics
  are favorable (young, cheap, high-scarcity position)

---

## Key Constants

All valuation constants live in `src/statsplusplus/evaluation/constants.py`, with calibrated overrides
loaded from `config/model_weights.json` when present:

- `FV_TO_PEAK_WAR_DEFAULT` — the documented FV→peak WAR ladder, used for every hitter
  position and for pitchers (no longer calibrated per league; `FV_TO_PEAK_WAR_BY_POS` retired for hitters, the
  `FV_TO_PEAK_WAR_SP` / `_RP` tables, their composite variants and the SP / RP `COMPOSITE_TO_WAR` tables at pitcher
  evaluation step 8; an older file that still carries them is ignored)
- `PITCHER_*` — the pitcher run spine's shrinkage targets and filters (beta, starter offset, runs per hit on a ball in play,
  innings volume priors, pooled saturation anchors by role and the shrinkage constant `PITCHER_SAT_SHRINK_K` for each
  league's bottom anchor); the spine is calibrated per league and prices every pitcher (pitcher evaluation steps 4-7)
- `OUTCOME_PRIOR` — outcome-distribution settings (`gap_point_mass`; the bust and Beta keys are no longer read)
- `SCARCITY_MULT` — scarcity curve by 2-point ceiling band (empirical MLB absorption, ages 24–32, smoothed and degeneracy-guarded)
- `OVR_TO_WAR` / `OVR_TO_WAR_CALIBRATED` — Ovr to WAR mapping (position-specific when calibrated)
- `DEVELOPMENT_DISCOUNT` — bust probability by level (AAA 0.88, AA 0.78, A 0.68, Rookie 0.45, Intl 0.35)
- `YEARS_TO_MLB` — estimated years until debut by level
- `PROSPECT_DISCOUNT_RATE` — annual time-value discount (5%)
- `ARB_PCT` — arb salary as percentage of market value by arb year
- `AGING_HITTER` / `AGING_PITCHER` — aging curve multipliers

Calibration runs automatically during refresh via `calibrate.py`, deriving tables
from the league's own data (position-specific Ovr→WAR regression, empirical MLB
absorption scarcity, arb salary outcomes). Falls back to hardcoded
defaults for new leagues or when data is insufficient.

---

*Last updated: Session 33 (2033-06-23 game date)*
