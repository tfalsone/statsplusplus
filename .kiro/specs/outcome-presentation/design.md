# Outcome Presentation — Showing the Range, Not Just the Grade

Status: DRAFT (Session 117). Depends on `evaluation-model-finalization` (Phase 4 shape, Phase R
architecture). Build after Phase 4; the storage half (§5) lands in Phase 4 so the data exists first.

## 1. Problem

The finalized model gives every prospect a distribution of outcomes: yearly growth and ceiling
change run forward to a range of peak values, priced year by year. The app collapses that to one
grade. Two prospects with the same FV can have nothing else in common (eMLB, live data, current
model):

| | Kurt Shanks | Salvatore Armenta |
|---|---|---|
| Profile | 22, AAA, 2B | 17, Rookie, 3B |
| Current / ceiling | 49 / 52 | 27 / 64 |
| FV / If it works | 49.1 / 49.3 | 50.8 / 61.2 |
| Bust / Star | 0% / 0% | 20% / 52% |

A GM choosing between them faces a real decision (certainty vs upside) that the list hides.
(Armenta's Star % comes from today's over-optimistic model; the contrast survives Phase 4, the
numbers will not.)

## 2. Goals

1. Wherever FV appears, the shape of the outcome range is visible at a glance.
2. Decision tools use the range: ranking by risk appetite, trade packages, farm pipeline.
3. Users can see why a range looks the way it does, how it changed, and whether past ranges were right.
4. Every surface reads the same stored data (architecture A1 / A2): no display recomputes the model.

## 3. Design rules (from Thomas's standing UI preferences)

- Convey visually and in baseball terms; no σ, "percentile", "mean" or "quantile" wording in GM-facing UI.
- One plain-language sentence per player beats a column of numbers.
- Shared context once as a legend (role ladder, profile labels), never repeated per row.
- Decision-first: the few things to act on lead; browse views stay sortable tables.
- Default view stays clean; extra lenses are one toggle away, and each toggle must produce a useful view.
- Real-data mockups (written to `data/<league>/tmp/`) before building; iterate on the rendered page.
- Show only odds that pass validation (V1 in the model spec); a display whose numbers are not
  validated is labelled or withheld.

## 4. Elements

### Tier 1 — the range wherever FV appears

| # | Element | Shows | Where | Data |
|---|---|---|---|---|
| E1 | **Outcome strip** | A small bar on the role ladder (Bust · Bench · Platoon · Regular · Above avg · All-Star), shaded by likelihood, tick at FV | Prospect lists, farm page, draft board, trade cards, player card | Outcome points (§5) |
| E2 | **Profile label** | One word from the shape: Safe · Steady riser · Boom/bust · Lottery ticket · Nearly finished, with a legend | Same surfaces, as a chip | Spread, floor share, gap (§5) |
| E3 | **One-sentence outlook** | e.g. "Most likely a platoon bat to an average regular. About 1 in 5 never sticks; about 1 in 4 becomes an All-Star." Fractions in words, rounded to a readable step | Player page, above the Career Outcome panel | Role-tier odds (§5) |

```
Role ladder:            Bust | Bench | Platoon | Regular | Above avg | All-Star
Shanks   2B 22 AAA FV 50      [        ░▓██▓░                        ]   Nearly finished
Armenta  3B 17 Rk  FV 50      [██     ░░▒▒▒▓▓▓▓▓▓▒▒▒░░                ]   Boom/bust
```

Profile thresholds are set from the population at build time (so labels split the league's
prospects into meaningful groups), documented in one place, and re-checked when the model changes.

### Tier 2 — decision tools that use the range

| # | Element | Shows | Where | Data |
|---|---|---|---|---|
| E4 | **Risk-appetite ranking** | Toggle Expected / Safest / Highest upside; each ranks by a different part of the range | Prospect lists, draft board (replaces the draft board's hand-tuned risk / ceiling terms, the spec's deferred percentile lever; also replaces the Risk Tolerance slider, removed in Phase R step R8 once risk moved inside FV, whose saved `risk_tolerance` setting is still read and kept) | Outcome points |
| E5 | **Trade package odds** | "Chance this package yields at least one regular", "chance it yields nothing", risk concentration; measured basis for the consolidation premium | Trade tab, `trade_calculator.py` | Outcome points per player, combined (independence assumed and stated) |
| E6 | **Farm pipeline forecast** | Expected internal regulars by year and position: "60% chance of an in-house starting SS by 2036"; "CF: no likely internal answer before 2038" | Team / farm page; feeds trade-target and surplus decisions | Outcome points + ETA from the value path |
| E7 | **Development path chart** | Projected rating by age as a likely range (low to high path), current marker, ceiling with its own drift band, likely arrival age | Player page | Per-year rating bands (§5) |

### Tier 3 — trust and change over time

| # | Element | Shows | Where | Data |
|---|---|---|---|---|
| E8 | **Outlook changed feed** | After each refresh, which prospects' ranges moved most and why ("ceiling cut", "outperforming his ratings", "promoted") | Dashboard / team page, user's org first | Stored outcome summaries by eval date (history) |
| E9 | **League development profile** | Learned rates vs the common rates, seasons of evidence, detected engine switches, cycles excluded and why | League or Settings page | `development_rates.json` |
| E10 | **Model report card** | Past predictions vs realized outcomes ("of prospects given ~50% regular odds, 47% became regulars"), per league, once ≥ 2–3 seasons of history | League page / docs | Stored outcome summaries by eval date + realized ratings / roles (V4) |
| E11 | **Why this range** | Plain-language drivers: age, gap size, scouting accuracy, results vs ratings (D8 modifier), league environment | Player page, expandable | Driver contributions (§5) |

## 5. Data and storage (lands in model Phase 4)

Principle: compute once in the batch, store, read (architecture A1 / A2). Displays never call the model.

| Table / column | Content | Written by |
|---|---|---|
| `player_outcome_points` (new) | per player: a fixed small set of weighted points along the peak-WAR range (e.g. 9), plus role-tier odds (Bust, Bench, Platoon, Regular, Above avg, All-Star) and the profile label | batch, from the same `evaluate` call as FV |
| `player_value_path` (extend) | per player-year: likely-low / likely-high rating and WAR alongside the expected values | batch |
| `player_outcome_drivers` (new, E11) | per player: contribution of each driver (age, gap, accuracy, performance modifier, league rates) to the shift from the common-rate expectation | batch |
| `player_evaluation` history | keep prior eval dates' outcome summaries (or a compact history table) for E8 / E10 | batch |
| `evaluation_store` readers | typed readers for all of the above | Phase R / R5 store |

Sizes: ~10 points × ~10–15k players per league; trivial. E5 package odds combine stored points at
request time (pure function in `evaluation/`, no model run).

## 6. Validation

- Displays inherit the model's validation: role-tier odds shown only for populations where V1
  coverage passed; pitchers shown on the new shape only once they move onto the distribution.
- E10 is itself the long-run validation; until enough history exists it shows "not enough history yet".
- Consistency test (architecture §7.3) extends to every element: the same player shows the same
  odds and label on every surface.
- Spot checks: TB (vMLB), CHC (PPL), ANA (eMLB) farms; Thomas signs off on labels and wording.

## 7. Open decisions

| # | Decision | Recommendation |
|---|---|---|
| P1 | Role ladder steps (which WAR cut-offs name Bench / Platoon / Regular / Above avg / All-Star) | Reuse the FV ladder (FV 40 / 45 / 50 / 55 / 60) so the strip and FV speak one language |
| P2 | Profile labels: fixed thresholds or population-relative | Population-relative per league, documented, re-checked each model change |
| P3 | Package odds independence assumption | **Superseded (Session 121):** players of one league are correlated within a season (V1 miss, PPL 1955 -> 1954, accepted as real variance); the package odds use the shared league-season term from the distribution and the UI says outcomes move together |
| P4 | Pitchers before the pitcher distribution exists | Show the strip only for hitters until pitchers move onto the distribution; pitchers keep current odds with a note |
| P5 | First build scope | Tier 1 (E1–E3) on the prospect list and player page, then E4 and E7 |
