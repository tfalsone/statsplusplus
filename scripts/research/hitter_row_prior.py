#!/usr/bin/env python3
"""Hitter development rows: the common prior on the pitchers' machinery (prototype; STATUS 3dd Step 3).

Measures the hitters' bat unit per player-year with the production measurement (``development_rates.hitter_rows``: the
unit's observations over the usable cycles, per-season rates and empirical marginals per age band and age, joint (g, r)
samples per band) on the frozen vMLB and PPL leagues of a baseline, pools them with equal weight per season and writes
``src/statsplusplus/evaluation/development_prior_hitters.py`` (``HITTER_ROW_PRIOR``, the same layout as
``PITCHER_TOOL_PRIOR``; ``leave_one_out`` holds the same built without one source league's seasons).

    python3 scripts/research/hitter_row_prior.py [--baseline baseline-s112] [--write]
"""
from __future__ import annotations

import argparse
import pprint
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.config.evaluation_context import load_evaluation_context  # noqa: E402
from statsplusplus.data import development_rates as dr  # noqa: E402
from statsplusplus.evaluation import constants as K  # noqa: E402
from statsplusplus.evaluation import development as dev  # noqa: E402
from statsplusplus.evaluation import development_tools as dt  # noqa: E402

BASE = ROOT / "data" / "baselines"
PRIMARY = ("vmlb", "ppl")
NAMES = {"vmlb": "vMLB", "ppl": "PPL"}
TOOL = dr.HITTER_ROW_TOOL
OUT = ROOT / "src" / "statsplusplus" / "evaluation" / "development_prior_hitters.py"


class Measured:
    def __init__(self, baseline: str, lg: str) -> None:
        fz = BASE / baseline / "frozen" / lg
        ctx = load_evaluation_context(fz)
        conn = sqlite3.connect(f"file:{fz / 'league.db'}?mode=ro", uri=True)
        fit = (ctx.run_space or {})["tool_woba_fit"]
        pairs = dr.league_switch_pairs(conn, scale=ctx.ratings_scale, woba_fit=fit)
        unit = dr.measure_type(conn, dr.HITTER, scale=ctx.ratings_scale, woba_fit=fit, switch_pairs=pairs, n_boot=0)
        assert unit.status == "learned", f"{lg}: {unit.status}"
        self.cycles = [(c.start, c.end) for c in unit.cycles]
        tools, self.joint = dr.hitter_rows(conn, scale=ctx.ratings_scale, woba_fit=fit, cycles=self.cycles, switch_pairs=pairs)
        self.tool = tools[TOOL]
        self.seasons = sorted(s.season for s in self.tool.seasons)

    def season_rates(self, y: int) -> dict[int, Any]:
        return next(s.ages for s in self.tool.seasons if s.season == y)


def _ages(pooled: dict[int, Any]) -> dict[int, dict[str, Any]]:
    out = {}
    for a, r in pooled.items():
        d = asdict(r)
        d.pop("age")
        d["growth_q"] = {k: round(v, 4) for k, v in d["growth_q"].items()}
        d["revision_q"] = {k: round(v, 4) for k, v in d["revision_q"].items()}
        d["growth"], d["revision"] = round(d["growth"], 4), round(d["revision"], 4)
        out[a] = d
    return out


def _marginals(m: dict[str, Measured], leagues: tuple[str, ...]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for lo, hi in K.PITCHER_JOINT_BANDS:
        band = dt.band_label(lo, hi)
        seas = [mg for lg in leagues for mg in m[lg].tool.marginals if mg.band == band and mg.age is None]
        if not seas:
            continue
        out[band] = {"n_obs": sum(mg.n_obs for mg in seas), "n_seasons": len(seas),
                     "growth": dt.mix_marginals([(1.0, mg.growth) for mg in seas]),
                     "revision": dt.mix_marginals([(1.0, mg.revision) for mg in seas])}
        for a in range(lo, hi + 1):
            parts, n_obs, n_own = [], 0, 0
            for lg in leagues:
                for season in sorted({mg.season for mg in m[lg].tool.marginals if mg.band == band}):
                    sm = {mg.age: mg for mg in m[lg].tool.marginals if mg.band == band and mg.season == season}
                    pick = sm.get(a) or sm.get(None)
                    if pick is None:
                        continue
                    parts.append(pick)
                    if pick.age == a:
                        n_own += 1
                        n_obs += pick.n_obs
            if not n_own:
                continue
            out[str(a)] = {"n_obs": n_obs, "n_seasons": len(parts), "n_age_seasons": n_own,
                           "growth": dt.mix_marginals([(1.0, mg.growth) for mg in parts]),
                           "revision": dt.mix_marginals([(1.0, mg.revision) for mg in parts])}
    return {TOOL: out}


def _joint(m: dict[str, Measured], leagues: tuple[str, ...]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for lo, hi in K.PITCHER_JOINT_BANDS:
        band = dt.band_label(lo, hi)
        parts, n_obs = [], 0
        for lg in leagues:
            for j in m[lg].joint:
                if j.movement_tool == TOOL and j.band == band:
                    for s in j.seasons:
                        parts.append((1.0, s.points))
                        n_obs += s.n_obs
        if parts:
            out[band] = {"n_obs": n_obs, "points": dt.mix_joint(parts, K.PITCHER_JOINT_N)}
    return {TOOL: out}


def build(baseline: str) -> dict[str, Any]:
    m = {lg: Measured(baseline, lg) for lg in PRIMARY}
    seasons = [m[lg].season_rates(y) for lg in PRIMARY for y in m[lg].seasons]
    spread = dev.between_season_spread([[m[lg].season_rates(y) for y in m[lg].seasons] for lg in PRIMARY],
                                       K.DEVELOPMENT_AGE_BANDS)
    prior: dict[str, Any] = {
        "version": 1,
        "method": "Hitters' bat unit (wOBA of the four hitting tools through the league's tool -> wOBA fit) per player-year over "
                  "the usable cycles of the unit measurement (development_rates.hitter_rows), equal weight per season: per-age "
                  "rates and between-season spread, empirical marginals per age band and age, joint (g, r) samples per band.",
        "sources": K.DEVELOPMENT_PRIOR["sources"],
        "tools": {TOOL: {"ages": _ages(dev.pool_seasons(seasons)),
                         "spread": {sp.band: {"growth_sd": round(sp.growth_sd, 4), "revision_sd": round(sp.revision_sd, 4),
                                              "dof": sp.dof} for sp in spread}}},
        "marginals": _marginals(m, PRIMARY),
        "joint": _joint(m, PRIMARY),
        "leave_one_out": {},
    }
    for lg in PRIMARY:
        others = tuple(x for x in PRIMARY if x != lg)
        prior["leave_one_out"][NAMES[lg]] = {
            "tools": {TOOL: {"ages": _ages(dev.pool_seasons([m[o].season_rates(y) for o in others for y in m[o].seasons]))}},
            "marginals": _marginals(m, others), "joint": _joint(m, others)}
    return prior


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--baseline", default="baseline-s112")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    prior = build(args.baseline)
    text = ('"""The hitter development-row prior (generated by ``scripts/research/hitter_row_prior.py --write``; do not edit).\n\n'
            "Prototype (finalization STATUS 3dd Step 3): the hitters' bat unit on the pitchers' row machinery, read by\n"
            "``evaluation.development_tools.rating_rates`` through ``service.hitter_row_rates``.\n"
            '"""\n\nfrom __future__ import annotations\n\nfrom typing import Any\n\n# fmt: off\n'
            "HITTER_ROW_PRIOR: dict[str, Any] = " + pprint.pformat(prior, width=118, sort_dicts=False) + "\n# fmt: on\n")
    for b, j in prior["joint"][TOOL].items():
        print(f"band {b}: n_obs {j['n_obs']}, rows {len(j['points'])}")
    if args.write:
        OUT.write_text(text)
        print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
