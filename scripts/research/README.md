# scripts/research

The research tier: model studies, calibration checks, gate reports and the generators of the committed priors.

- **Not shipped.** The release zip excludes this directory (`.github/workflows/release.yml`), and nothing outside it
  imports it (`tests/test_architecture.py`).
- **Named-league studies on frozen copies.** Most scripts read evaluated copies under `data/baselines/<tag>/<league>/`
  (gitignored; built by `eval_baseline.py snapshot` or the gate scripts) and name the leagues, seasons and teams they
  studied. They are records of one study, not league-agnostic tools, and need those copies to run.
- **Live data is read only.** A script that opens a live `data/<league>/league.db` opens it `mode=ro`; every pipeline
  run happens on a copy.
- **Some `--write` modes regenerate `src/` modules.** `development_rates_report.py prior --write` (the
  `DEVELOPMENT_PRIOR` block of `constants.py`), `hitter_row_prior.py --write`, `gap_cell_prior.py --write`,
  `pitcher_tool_rates_report.py prior --write` and `make_pitch_prior.py --write` rewrite the generated prior modules
  under `src/statsplusplus/evaluation/`. Without `--write` they only report. Regenerating a prior is a model change.
