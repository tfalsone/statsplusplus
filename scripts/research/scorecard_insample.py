"""In-sample consistency check of the scorecard's calibration (report only, read-only).

vMLB's own measured rates, scored on the season they were measured from, should calibrate by construction. The scorecard's
calibration section did not (growth below P50 stayed at 36-42 %). This script rebuilds the outcome the way the rates measure
it and changes one difference at a time back toward the scorecard's, for hitters (batting tools) and the three pitcher tools:

    predictors   blend   = the rates the as-of engine runs on with vMLB's own measured seasons blended in (w = S / (S + 2))
                 prior   = the leave-one-out prior alone (PPL seasons only)
                 pure    = the per-age quantiles measured from the very observations scored (calibrated by construction)
    outcomes     as-run  = the scorecard's window 2033-09-16 -> 2034-10-07, hitters without noise correction, pitchers with it
                 measured= the two cycles the rates hold for 2034 (2033-10-04 -> 2034-10-07, 2033-11-13 -> 2034-11-04), default spec
                 then, from measured: first cycle only; first cycle from the as-of date; noise correction off; released dropped

    python3 scripts/research/scorecard_insample.py [--out data/baselines/scorecard/insample.md]
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scorecard_build as sb  # noqa: E402
import scorecard_score as ss  # noqa: E402
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.evaluation import development as dev  # noqa: E402
from statsplusplus.evaluation import service  # noqa: E402
from statsplusplus.models.development import MeasureSpec  # noqa: E402

CYC1, CYC2 = ("2033-10-04", "2034-10-07"), ("2033-11-13", "2034-11-04")
WINDOW = ("2033-09-16", "2034-10-07")


def cov(obs: list[Any], rates: dict[int, Any], spec: MeasureSpec) -> Optional[tuple[int, list[str], float]]:
    c = dev.quantile_coverage(obs, rates, [(17, 26)], spec).get("all")
    if not c:
        return None
    cells, worst = ss.cov_cells(c)
    return c["n"], cells, worst


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ss.SC / "insample.md")
    a = ap.parse_args()
    L = ss.League("vmlb")
    ctx = load_evaluation_context(ss.SC / ss.NEW / "root" / "data" / "vmlb")
    ctx_out = load_evaluation_context(ss.OUT / "vmlb")
    scale = ctx_out.ratings_scale
    fit = (ctx_out.run_space or {}).get("tool_woba_fit")
    own = load_evaluation_context(ss.BASE / "golden-pe14n" / "vmlb").development_rates
    pairs = dr.league_switch_pairs(L.out, scale=scale, woba_fit=fit)
    base = MeasureSpec()
    noiseless = replace(base, noise=False)
    dropped = replace(base, keep_released=False)

    # predictors (under the leave-one-out prior, as the build ran)
    saved = sb._leave_one_out("vMLB")
    try:
        pred: dict[str, dict[str, dict[int, Any]]] = {"blend": {}, "prior": {}}
        for name, cx in (("blend", replace(ctx, development_rates=own)), ("prior", replace(ctx, development_rates=None))):
            pred[name]["hitters"] = dict(service.development_rates(cx, "hitter").ages)
            for lab, _, rates in ss._pitcher_groups(L, cx, scale, pairs, [CYC1], base, ""):
                pred[name][lab.replace("pitchers: ", "").replace(" (HRA)", "")] = rates
    finally:
        sb._restore(saved)
    mt = "hra" if ctx_out.tool_weights and (ctx_out.tool_weights.get("pitcher_run_space") or {}).get("movement_tool") == "hra" else "movement"
    tools = {"stuff": "stuff", "movement": mt, "control": "control"}

    def outcome(group: str, cycles: list[tuple[str, str]], spec: MeasureSpec) -> list[Any]:
        if group == "hitters":
            return list(dr.collect(L.out, dr.HITTER, scale=scale, woba_fit=fit, spec=spec, cycles=cycles, switch_pairs=pairs).obs)
        return dr.collect_tool(L.out, tools[group], scale=scale, cycles=cycles, switch_pairs=pairs, spec=spec)[0]

    out = ["# vMLB in-sample calibration check\n",
           "Cells: share of realized values at or below the predicted quantile, as a range (ties at 'no change'); the level is met when "
           "it lies inside the range; 'largest miss' = worst level's distance from its range, pass within 10 points. Predictors: **blend** = the rates the as-of engine runs on with vMLB's own season "
           "blended in (own weight S / (S + 2); vMLB holds one learned season, so 1/3), **prior** = leave-one-out prior alone, "
           "**pure** = the per-age quantiles of the scored observations themselves.\n",
           "| group | outcome | predictor | n | growth P10 | growth P50 | growth P90 | revision P10 | revision P50 | revision P90 | largest miss |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    variants = [("as-run (window 09-16 -> 10-07; hitters noise off, pitchers noise on)", [WINDOW], noiseless),
                ("measured (both 2034 cycles, default spec)", [CYC1, CYC2], base),
                ("measured, first cycle only", [CYC1], base),
                ("measured, first cycle from the as-of date (window 1.06 y)", [WINDOW], base),
                ("measured, noise correction off", [CYC1, CYC2], noiseless),
                ("measured, released players dropped", [CYC1, CYC2], dropped)]
    for group in ("hitters", "stuff", "movement", "control"):
        for lab, cycles, spec in variants:
            if lab.startswith("as-run") and group != "hitters":
                spec = base
            obs = outcome(group, cycles, spec)
            rows = [(p, pred[p][group]) for p in ("blend", "prior")]
            if lab.startswith("measured (both") or lab.startswith("measured, first cycle only"):
                noise = dr._ToolHistory(L.out, tools[group], scale, pairs).noise_model(spec) if group != "hitters" else None
                rows.append(("pure", dev.rates_by_age(obs, spec, noise)))
            for pname, rates in rows:
                c = cov(obs, rates, spec)
                if c:
                    out.append(f"| {group} | {lab} | {pname} | {c[0]} | " + " | ".join(c[1]) + f" | {c[2]:.1%} |")
    a.out.write_text("\n".join(out) + "\n")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
