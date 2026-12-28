#!/usr/bin/env python3
"""Reproduce the contact-quality validation gate on a saved ``/atbats`` response (#145 slice 4). Read-only; no request.

    python scripts/research/contact_quality_gate.py SAMPLE.csv --weights-json WEIGHTS.json

``SAMPLE.csv`` is a full ``/atbats`` response saved to disk (one league, one season; not committed anywhere).
``WEIGHTS.json`` holds the league's wOBA linear weights (keys ubb, hbp, b1, b2, b3, hr), either at the top level or
under ``run_space.woba_weights`` / ``woba_weights``. Prints the gate (fit on the earlier part of the regular season by
date, test on the later part) with the fixed parameters of ``statsplusplus.contact_quality``, the league's wOBA on
contact, bin counts, and the sprint-speed check that left sprint speed out of the model. Nothing is swept or tuned.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from statsplusplus import contact_quality as cq  # noqa: E402

REGULAR_SEASON = "0"     # game_type of a regular-season game in the sample (docs/client_reference.md)


def load_weights(path: Path) -> dict[str, float]:
    data = json.loads(path.read_text())
    for block in (data, data.get("run_space", {}), data.get("woba_weights", {}), data.get("run_space", {}).get("woba_weights", {})):
        if all(k in block for k in ("ubb", "hbp", "b1", "b2", "b3", "hr")):
            return {k: float(block[k]) for k in ("ubb", "hbp", "b1", "b2", "b3", "hr")}
    raise SystemExit("no wOBA weights (ubb, hbp, b1, b2, b3, hr) found in " + str(path))


def load_rows(path: Path) -> list[dict[str, Any]]:
    rows = []
    for r in csv.DictReader(path.open()):
        if r["game_type"] != REGULAR_SEASON:
            continue
        ev = float(r["exit_velo"])
        rows.append({"date": r["date"], "result": int(r["result"]), "sac": int(r["sac"]),
                     "exit_velo": ev if ev > 0 else None, "launch_angle": int(r["launch_angle"]) if ev > 0 else None,
                     "sprint_speed": int(r["sprint_speed"])})
    return rows


def sprint_check(rows: list[dict[str, Any]], weights: dict[str, float]) -> str:
    """Slope and R-squared of the model's residual against sprint speed for ground balls on the later part."""
    train, test = cq.split_by_date([r for r in rows if cq.is_batted(r)])   # the same split as the gate: batted balls only
    model = cq.fit(train, weights)
    xs, ys = [], []
    for r in test:
        v = cq.woba_value(r, weights)
        if v is not None and r["launch_angle"] < 10:
            xs.append(r["sprint_speed"])
            ys.append(v - model.predict(r["exit_velo"], r["launch_angle"]))
    n = len(xs)
    if n < 3:
        return "too few ground balls to check sprint speed"
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx, vy = sum((x - mx) ** 2 for x in xs), sum((y - my) ** 2 for y in ys)
    if not vx or not vy:
        return "sprint speed or the residual is constant"
    return f"ground balls on the later part: n={n}, slope {cov / vx:.4f} wOBA per ft/s, R-squared {cov * cov / (vx * vy):.4f}"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("sample", type=Path, help="a saved /atbats CSV response")
    ap.add_argument("--weights-json", type=Path, required=True, help="JSON with the league's wOBA weights")
    args = ap.parse_args(argv)
    weights = load_weights(args.weights_json)
    rows = load_rows(args.sample)
    gate = cq.validate(rows, weights)
    model = cq.fit(rows, weights)
    print("gate:", gate)
    print(f"model: {model.n} regular-season batted balls, league wOBA on contact {model.league_mean:.4f}, "
          f"{len(model.cells)} bins, {sum(1 for c in model.cells.values() if c[0] < cq.K)} with fewer than {cq.K} balls")
    print("sprint speed:", sprint_check(rows, weights))


if __name__ == "__main__":
    main()
