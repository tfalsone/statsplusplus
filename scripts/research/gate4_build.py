#!/usr/bin/env python3
"""As-of build of the final development package for the Phase 4 gate (research only; finalization STATUS 4a).

``scorecard_build.py`` with a leave-one-out extension for the priors the development package added. ``scorecard_build`` swaps
the development prior and the pitcher tool prior for the leave-one-out priors of the as-of league's source league; an as-of
copy has no learned rates, so without more the hitter row prior (``HITTER_ROW_PRIOR``) and the gap-cell prior
(``GAP_CELL_PRIOR``) would still contain the very seasons the scorecard scores against. This wrapper also swaps
``HITTER_ROW_PRIOR``'s tools / marginals / joint for ``leave_one_out[league]`` and makes ``data.gap_cells.prior_source`` name the
league, so its gap cells are built from the other primary league only. eMLB (no source league) runs on the full priors.

Run from a clean ``git archive`` root with that root's ``src`` first on PYTHONPATH:

    PYTHONPATH=<root>/src python3 scripts/research/gate4_build.py --asof data/baselines/asof/frozen --data <out>/data --root <root>
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_build as sb  # noqa: E402

_orig_loo = sb._leave_one_out
_orig_restore = sb._restore


def _loo(name: str) -> Any:
    from statsplusplus.data import gap_cells
    from statsplusplus.evaluation.development_prior_hitters import HITTER_ROW_PRIOR as H
    base = _orig_loo(name)
    saved_h = copy.deepcopy(H)
    loo = H["leave_one_out"][name]
    for tool, node in H["tools"].items():       # the spread stays the full prior's (as scorecard_build does for the pitcher prior)
        node["ages"] = loo["tools"][tool]["ages"]
    H["marginals"], H["joint"] = loo["marginals"], loo["joint"]
    saved_ps = gap_cells.prior_source
    gap_cells.prior_source = lambda raw, prior: name   # type: ignore[assignment]
    return base, saved_h, saved_ps


def _restore(saved: Any) -> None:
    from statsplusplus.data import gap_cells
    from statsplusplus.evaluation.development_prior_hitters import HITTER_ROW_PRIOR as H
    base, saved_h, saved_ps = saved
    _orig_restore(base)
    H.clear()
    H.update(saved_h)
    gap_cells.prior_source = saved_ps


sb._leave_one_out = _loo
sb._restore = _restore

if __name__ == "__main__":
    sb.main()
