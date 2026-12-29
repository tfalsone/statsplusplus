# #145 Recent form v2: selector mockups (no PR, no production code)

Branch: `wf/145-recent-form-v2` (worktree `/home/thomas/projects/statsplusplus-wt-145v2`, cut from origin/main 606fbc7). Local only, not pushed.
Mockups: `/tmp/mock145b/option-{1..5}.html` and `option-1-noxlabels.html`; copies and PNGs in `docs/screenshots/145-recent-form-v2/` on the branch (generator in `src/`).
PNGs per option: `option-N-{desktop,narrow}.png` (page states), `option-N-open-{desktop,narrow}.png` (menu open), `option-{1,4,5}-open2-*` (other control or submenu).

## Savant reference (as relayed by the owner, screenshot not seen by me)
Centred title "**100 PAs** Rolling xwOBA" (number bold, dotted teal underline, boxed list 50/100/250 under it). No chart frame, dashed light horizontal gridlines at each y tick, bare y numbers with a thin bracket axis, no x gridlines and no x labels. Line coloured by value (warm red high, grey low or near league). Dashed league line with right-edge "LG AVG". Hover: dot on the nearest point and a bordered box with "xwOBA: .347" and "Last PA: Sep 15th". Savant cannot switch stats; ours can, so both title values are controls (dotted teal underline plus caret) in every mockup.

## Shared by all five (identical chart, tooltip, y axis, league line)
Title `<N> PAs Rolling <Statistic>` (pitchers `BF`); one quiet summary line (`.425 now · .333 season · Running hot`, verdict rules unchanged, text from the route, full sentence plus note in the verdict's tooltip). Plain SVG/JS, no dependencies. Tooltip: `Results: .284 / Last PA: Jul 29th / PA 376-475`. Pointer hover snaps to nearest point; chart is `role="slider"` (arrows, Home/End, Esc hides, valuetext carries date, value, PA range); touch tap or drag pins, tap outside hides. Line colour is a subtle grey-to-red gradient by value relative to league, direction flipped when lower is better; never the only signal (value is in the tooltip and the summary verdict word). Season-average line omitted (cluttered; season value is in the summary). States on every page: pitcher, 70-PA short series, gate-failed league (no Contact quality in the menu), loading, error with working Try again. Hitter panel has a pinned tooltip.
`option-1-noxlabels` is option 1 without month labels (hover date carries it). Recommendation: keep light month ticks. They cost 16 px and orient the eye on a season-long line; Savant omits them because it has a fixed season. Drop them only on very narrow widths.

## The five styles
| # | Style | First-time user sees | Discoverability | A11y | Mobile | Cost |
|---|---|---|---|---|---|---|
| 1 | Rich cards (window: segmented strip; stat: cards with value and own sparkline, grouped) | Underlined number and name; a card grid that previews every stat | High, the preview answers "what will I get" | Popover `radiogroup`, roving tabindex, arrows, Esc returns focus to the control | Fits under the title (2-column cards at 390 px) | M |
| 2 | Slider for window, grouped list for stat | A compact slider with 25/50/100/200 marks; the line changes while dragging | Medium: slider is playful but 4 values do not need it | Native `input[type=range]` with aria-valuetext, free keyboard support; list is `menu`/`menuitemradio` | Thumb is easy to hit; popover covers the left of the line while dragging | S |
| 3 | Sentence picker (token becomes a type-ahead combobox with a description per option) | The title turns into an editable sentence; typing `k` finds K%, `bb` finds BB% | Medium: needs a click to learn it is typeable, but descriptions explain each stat | ARIA 1.2 combobox/listbox/option, `aria-activedescendant`, Enter/Esc/arrows | On-screen keyboard covers the chart; list is tall | M |
| 4 | Chip cloud (pills grouped Results / Contact quality / Discipline, hint line on hover/focus; bottom sheet at < 480 px) | Everything in one place, active pill filled | High, one surface for both controls | `dialog`, `aria-modal` on the sheet, Tab trap, Esc, `aria-pressed` pills, hint in a live region | Best: thumb-reachable bottom sheet with backdrop | M |
| 5 | Compare flavour (stat list plus optional "Compare with..." submenu; overlay with shaded gap) | The normal list; the extra row is quiet. Applying it shows a dashed second line and shaded gap | Low by design (optional) | `menu`/`menuitemradio` with a `menuitem` that opens a submenu in place; Esc steps back | Same as a list | L |

Compare is limited to same-scale pairs (Results vs Contact quality, K% vs BB%); OPS has none, so the row is absent there.

## Recommendation
Primary: **4 (chip cloud)** for both values: one surface, grouped, hint line, a real bottom sheet on phones, and the simplest focus model. Combine with **1's sparkline cards only if** the owner values previews (it is the costlier of the two). Slider (2) adds little over four fixed windows; if used, use it only for the window and keep the list or pills for the stat. Sentence picker (3) is the most distinctive but weakest on mobile. Compare (5) is an optional later addition on top of any primary choice; it needs its own spec (gap meaning, direction).

## Route payload
Today `GET /api/player/<pid>/recent-form` already returns per point `{pa, d, v}` (end PA index, date of the last PA in the window, value), thinned to at most 140 points with `pa` preserved. Nothing new is required for the mockups: the PA range is `pa - window + 1 .. pa`; "Last PA" is `d`. Suggested additions, none mandatory: (1) for style 1/4/5 a way to fetch several stats in one call (cards and compare each need other stats' series; mockups assumed all 20 window/stat combinations; either `stat=` accepting a list or a `series` summary with `current` per stat); (2) a short `form` label can be derived client-side (`hot/cold/steady`), `form_text` stays for null cases. The thinning keeps the last point so the "now" value equals the summary.

## Findings
- "Contact quality" as both group heading and the only item reads redundant (shown as briefed).
- The "?" note button is kept (title attributes do not work on touch); the stat tips containing standard names are only in tooltips and the note.
- #166 minors (refocus after failed retry, CSS contrast comment, test dates) not folded in; these are production changes.

## Verification run
Playwright (chromium, repo venv) on all six pages at 1240 and 390 px: zero console/page errors, no horizontal overflow. Behaviour checks on option 1: hover shows tooltip and leaving hides it; keyboard arrow shows the tooltip and sets valuetext; Esc hides; menu opens by keyboard, focus enters it and returns to the control after choosing; touch tap pins and tap outside hides; option 3 typing `bb` + Enter selects BB%.

## Audited Surface
Read: `/tmp/brief145-v2.md`, `/tmp/pickup145.md`, `src/statsplusplus/data/recent_form.py`, `web/templates/_recent_form.html`, `web/static/recent_form.js`, `web/static/recent_form.css`, `docs/frontend_guide.md` (headings/gate list). Data: backup copy of a league DB with the saved 240,011-row /atbats sample ingested (`/tmp/snap145`, copied to `/tmp/mock145b/snap`), read through `recent_form()` directly; no app started, no live `data/` touched, no config file printed. Written only under `/tmp/mock145b/` and `docs/screenshots/145-recent-form-v2/` in the worktree (one commit, directory staged as a whole because all 42 files are new).

## Not done / not checked:
- No axe-core run (no `axe.min.js` found locally); contrast and ARIA were reasoned, not machine-checked. Screen reader behaviour (slider, combobox, sheet) not tested with a real reader.
- Not tested on a real touch device or Safari/Firefox; touch checked with Playwright emulation only.
- No production code, tests, `scripts/ui_check.py`, full test suite, mypy or `check_docs.py` run (mockups only, no PR; branch not pushed).
- Mockups use all 20 window/stat series preloaded; the real route returns one series per request.
- The Savant screenshot was described to me, not viewed.
- #166 minors and the compare feature's real data semantics not addressed.
