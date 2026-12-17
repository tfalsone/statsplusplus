# Glossary

Canonical domain and documentation vocabulary for `statsplusplus`. Keep terms consistent across code, UI labels, specs, and docs.

## Domain Terms

| Term | Definition |
|---|---|
| **Active league** | The currently selected OOTP league whose SQLite database (`data/<league>/league.db`) and config (`data/<league>/config/`) are resolved by `statsplusplus.config.league_context` (per-browser Flask session override or global default in `data/app_config.json`). |
| **FV (Future Value)** | A prospect's expected peak grade on the 20–80 scouting ladder, counting the chance they never reach the majors (risk-adjusted mean of the stored outcome distribution). Displayed on the 5-point scale via `presentation.grade5`. |
| **Upside** (`fv_if_works`) | The 1-in-10 outcome (90th percentile of the outcome distribution, floored at continuous FV), rounded to the 5-point scale wherever FV is shown. Not the expected case or best-case ceiling. |
| **Risk label** | Display-only spread band measuring how far Upside sits above continuous FV (`presentation.upside_risk`): **Low** (< 3), **Medium** (3–6), **High** (6–10), **Very High** (10–14), **Extreme** (≥ 14). Measures outcome variance, not injury or makeup risk. |
| **Surplus** | Expected dollar value generated over a player's remaining years of team control minus projected/guaranteed salary, priced at the league's $/WAR. Prospects carry a $0 floor; established players on guaranteed contracts can carry negative surplus. |

## Documentation Classes

Defined in `docs/README.md` §1:

| Class | Meaning & Maintenance Rule |
|---|---|
| **Living doc** | Describes a system that evolves with the codebase. Owned by code paths in `docs/README.md` §2 and `scripts/check_docs.py`; verify against code and bump `Last verified against code` whenever owned code changes. |
| **Guide doc** | Documents a repeatable workflow, methodology, or standard (e.g., `docs/frontend_guide.md`, `docs/farm_analysis_guide.md`). Changes rarely; verify when the process or standard changes, not on routine code edits. |
| **Historical doc** | Frozen design doc, research trail, or point-in-time snapshot moved to `docs/archive/`. Never updated; carries a deprecation banner pointing to its living replacement. |
