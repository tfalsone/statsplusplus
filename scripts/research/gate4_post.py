#!/usr/bin/env python3
"""Second pass of the as-of build for the Phase 4 gate (research only; finalization STATUS 4a).

``gate4_build.py`` runs calibrate -> engine -> fv_calc on an as-of copy, which has no ``development_rates.json``: the engine
then grades on the common prior alone, with no gap cells. In production the rates file exists from the previous refresh. This
pass is the next step of the refresh: the outcome-validation step (``outcome_validation.run``: measures the league's own rates
from the ratings history up to the as-of date, stores the pitcher rows, hitter rows and gap cells) and a closing fv_calc that
grades every prospect from them. The development priors are the leave-one-out priors of the as-of league's source league
(``gate4_build._loo``), as in the first pass; eMLB runs on the full priors.

    PYTHONPATH=<root>/src python3 scripts/research/gate4_post.py --data data/baselines/scorecard/gate4asof/root/data
"""
from __future__ import annotations

import argparse
import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_baseline as eb  # noqa: E402
import gate4_build as g4  # noqa: E402

NAMES = {"vmlb": "vMLB", "ppl": "PPL"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--leagues", nargs="+", default=["vmlb", "ppl", "emlb"])
    a = ap.parse_args()
    from statsplusplus.data import fv_calc, outcome_validation
    for lg in a.leagues:
        d = a.data / lg
        saved = g4._loo(NAMES[lg]) if lg in NAMES else None
        try:
            with eb._pinned_league(d), contextlib.redirect_stdout(io.StringIO()):
                outcome_validation.run(d)
                fv_calc.run(d)
        finally:
            if saved is not None:
                g4._restore(saved)
        print(f"[{lg}] validation + closing fv_calc done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
