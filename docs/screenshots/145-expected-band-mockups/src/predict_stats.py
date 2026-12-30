"""Q1-Q2: how well do a player's ratings predict his observed season rate, out of sample?

usage: predict_stats.py <snapshot_dir> <out.json> [--min-pa 300] [--min-bf 200]

For each side and stat: fit a weighted least squares map from ratings to the season rate on 4 of 5 folds of players,
predict the held-out fold, pool the held-out predictions. Reports out-of-sample R-squared against the floor (the league mean
from the training folds), correlation, calibration slope (observed on predicted, ideal 1), RMSE of model and floor, the
split-half reliability of the stat (the ceiling), bias by predicted decile, and the residual SD of true talent (tau).
"""
from __future__ import annotations

import json
import math
import sys

from xlib import (FIELDS, HITTER_TOOLS, PITCHER_ROLES, PITCHER_TOOLS, League, corr, folds, mean_w, predict, se2,
                  stat_value, totals, wls)
from pathlib import Path

HITTER_SETS = {
    "woba": {"core": ("cntct", "gap", "pow", "eye"), "core5": ("cntct", "gap", "pow", "eye", "ks"), "all": HITTER_TOOLS},
    "xwoba": {"core": ("cntct", "gap", "pow", "eye"), "core5": ("cntct", "gap", "pow", "eye", "ks"), "all": HITTER_TOOLS},
    "ops": {"core": ("cntct", "gap", "pow", "eye"), "core5": ("cntct", "gap", "pow", "eye", "ks"), "all": HITTER_TOOLS},
    "k": {"core": ("ks",), "all": HITTER_TOOLS},
    "bb": {"core": ("eye",), "all": HITTER_TOOLS},
    "hr": {"core": ("pow",), "all": HITTER_TOOLS},
    "babip": {"core": ("babip", "cntct", "speed"), "all": HITTER_TOOLS},
}
PITCHER_SETS = {
    "woba": {"core": ("stf", "mov", "ctrl"), "all": PITCHER_TOOLS},
    "xwoba": {"core": ("stf", "mov", "ctrl"), "all": PITCHER_TOOLS},
    "k": {"core": ("stf", "ctrl"), "all": PITCHER_TOOLS},
    "bb": {"core": ("ctrl",), "all": PITCHER_TOOLS},
    "hr": {"core": ("mov",), "all": PITCHER_TOOLS},
    "kbb": {"core": ("stf", "ctrl"), "all": PITCHER_TOOLS},
    "fipc": {"core": ("stf", "mov", "ctrl"), "all": PITCHER_TOOLS},
    "babip": {"core": ("pbabip",), "all": PITCHER_TOOLS},
}


def season_ratings(lg: League, tools, first_date: str) -> dict[int, dict[str, float]]:
    """Mean of the snapshots taken during the season (a stable single value per player and tool)."""
    out = {}
    for pid, by_tool in lg.ratings(tools).items():
        d = {}
        for t, series in by_tool.items():
            in_season = [v for dt, v in series if dt >= first_date]
            use = in_season or [v for _, v in series]
            d[t] = sum(use) / len(use)
        out[pid] = d
    return out


def sampling_var(stat: str, p: float, t) -> float:
    """Sampling variance of a season rate: binomial per PA, or the delta method for wOBA/OPS/BABIP-like ratios (see noise.py
    for the empirical per-PA value; here the binomial form is used for the rates and the per-PA wOBA variance for wOBA)."""
    return p * (1 - p)


def split_half(rows):
    """(stat value over odd games, over even games): a player's games alternate between the two halves."""
    games = []
    for r in rows:
        if not games or games[-1] != r[1]:
            games.append(r[1])
    odd = {g for i, g in enumerate(games) if i % 2 == 0}
    a = [r for r in rows if r[1] in odd]
    b = [r for r in rows if r[1] not in odd]
    return a, b


def run(lg: League, side: str, minn: int, sets, extra_dummy: bool) -> dict:
    series = lg.pa_series(side)
    tools = lg.available(HITTER_TOOLS if side == "batter" else PITCHER_TOOLS)
    sets = {st: {nm: tuple(t for t in fs if t in tools) for nm, fs in d.items()} for st, d in sets.items()}
    sets = {st: d for st, d in sets.items() if all(d.values())}          # a stat whose core tool is missing is skipped
    rat = season_ratings(lg, tools, lg.first_date)
    roles = lg.roles()
    res = {}
    pool = [pid for pid, rows in series.items() if len(rows) >= minn and pid in rat and all(t in rat[pid] for t in tools)]
    fold = folds(pool)
    for stat, fs in sets.items():
        # observed value and sample size per player
        obs, n = {}, {}
        for pid in pool:
            t = totals(series[pid])
            v = stat_value(stat, t)
            if v is None:
                continue
            obs[pid] = v
            n[pid] = t[FIELDS.index("den")] if stat in ("woba", "xwoba", "ops") else t[FIELDS.index("pa")]
        ids = sorted(obs)
        sev = {i: se2(stat, series[i]) for i in ids}
        # reliability from game-parity halves
        ha, hb = [], []
        for pid in ids:
            a, b = split_half(series[pid])
            va, vb = stat_value(stat, totals(a)), stat_value(stat, totals(b))
            if va is not None and vb is not None:
                ha.append(va)
                hb.append(vb)
        r_half = corr(ha, hb)
        rel = 2 * r_half / (1 + r_half)
        stat_res = {"n_players": len(ids), "mean": mean_w([obs[i] for i in ids], [n[i] for i in ids]),
                    "sd_between": math.sqrt(mean_w([(obs[i] - mean_w([obs[j] for j in ids], [n[j] for j in ids])) ** 2 for i in ids],
                                                   [n[i] for i in ids])),
                    "split_half_r": r_half, "reliability_season": rel, "sets": {}}
        for name, feats in fs.items():
            def feat(pid, feats=feats):
                x = [rat[pid][t] for t in feats]
                if extra_dummy and name == "all":
                    x.append(1.0 if roles.get(pid, {}).get("role") == 11 else 0.0)
                return x
            preds = {}
            for k in range(5):
                tr = [i for i in ids if fold[i] != k]
                te = [i for i in ids if fold[i] == k]
                w = [n[i] for i in tr]
                beta = wls([feat(i) for i in tr], [obs[i] for i in tr], w)
                # second pass: weights 1 / (sampling var + tau^2), tau^2 by method of moments
                res1 = [obs[i] - predict(beta, feat(i)) for i in tr]
                sv = [sev[i] for i in tr]
                tau2 = max(1e-8, mean_w([r * r for r in res1], [1.0] * len(tr)) - sum(sv) / len(sv))
                w2 = [1.0 / (s + tau2) for s in sv]
                beta = wls([feat(i) for i in tr], [obs[i] for i in tr], w2)
                base = mean_w([obs[i] for i in tr], [n[i] for i in tr])
                for i in te:
                    preds[i] = (predict(beta, feat(i)), base)
            y = [obs[i] for i in ids]
            p = [preds[i][0] for i in ids]
            b = [preds[i][1] for i in ids]
            w = [n[i] for i in ids]
            sse_m = sum(wi * (a - c) ** 2 for wi, a, c in zip(w, y, p))
            sse_b = sum(wi * (a - c) ** 2 for wi, a, c in zip(w, y, b))
            # slope of observed on predicted (weighted)
            beta_cal = wls([[x] for x in p], y, w)
            deciles = []
            order = sorted(range(len(ids)), key=lambda j: p[j])
            for d in range(10):
                sl = order[d * len(order) // 10:(d + 1) * len(order) // 10]
                deciles.append({"pred": mean_w([p[j] for j in sl], [w[j] for j in sl]),
                                "obs": mean_w([y[j] for j in sl], [w[j] for j in sl]), "n": len(sl)})
            resid = [a - c for a, c in zip(y, p)]
            tau2 = max(0.0, mean_w([r * r for r in resid], [1.0] * len(resid))
                       - sum(sev[i] for i in ids) / len(ids))
            stat_res["sets"][name] = {
                "features": list(feats) + (["sp"] if extra_dummy and name == "all" else []),
                "r2_oos": 1 - sse_m / sse_b, "r": corr(p, y), "slope": beta_cal[1],
                "rmse_model": math.sqrt(sse_m / sum(w)), "rmse_floor": math.sqrt(sse_b / sum(w)),
                "tau": math.sqrt(tau2), "deciles": deciles,
            }
        res[stat] = stat_res
    return res


def main() -> None:
    ldir, out = Path(sys.argv[1]), Path(sys.argv[2])
    min_pa = int(sys.argv[sys.argv.index("--min-pa") + 1]) if "--min-pa" in sys.argv else 300
    min_bf = int(sys.argv[sys.argv.index("--min-bf") + 1]) if "--min-bf" in sys.argv else 200
    lg = League(ldir)
    result = {"year": lg.year, "scale": lg.scale, "batter": run(lg, "batter", min_pa, HITTER_SETS, False),
              "pitcher": run(lg, "pitcher", min_bf, PITCHER_SETS, True)}
    # the project's own tool -> wOBA fit applied as it stands (no refit), against the same players
    out.write_text(json.dumps(result, indent=1))
    for side in ("batter", "pitcher"):
        for stat, d in result[side].items():
            print(f"{side:7s} {stat:6s} n={d['n_players']:4d} mean={d['mean']:.4f} sd_between={d['sd_between']:.4f} "
                  f"rel={d['reliability_season']:.2f}")
            for name, s in d["sets"].items():
                print(f"    {name:5s} R2={s['r2_oos']:.3f} r={s['r']:.3f} slope={s['slope']:.2f} rmse {s['rmse_model']:.4f} vs floor {s['rmse_floor']:.4f} tau={s['tau']:.4f}")


if __name__ == "__main__":
    main()
