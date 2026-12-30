"""The mockup's "expected from his ratings" numbers for every player and panel stat, and the recipe's coverage check.

Mockup only: nothing here is wired into the app. ``build(lg)`` returns, per side and panel stat, a function
``(player_id, window) -> {expected, half, shown, reason}`` in the panel's own units (percent stats in points).

The recipe (this is what a production version would compute):
  expected = weighted least squares of the season rate on the season's ratings, fitted on the league's own players with at
             least MIN_PA plate appearances (MIN_BF batters faced); a player inside that pool gets his out-of-fold value
  half     = sqrt( v(expected) / (window * den_per_pa)  +  tau^2 )
             v(expected): the per-plate-appearance variance of the stat with each GAME's plate appearances as one draw
                          (a straight line in the expected value, fitted over the same pool)
             tau:         what is left of the players' spread after the ratings and the sampling are taken out
  shown    = out-of-sample R-squared of the map >= GATE_R2, a league-internal gate like the contact-quality one

usage (check):  expected_payload.py <snapshot_dir>   prints the recipe's coverage on held-out players.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from band import FEATURES, feats_for, prep, window_points
from xlib import FIELDS, League, corr, mean_w, predict, se2, stat_value, totals, wls

GATE_R2 = 0.40
MIN_PA, MIN_BF = 300, 200
PANEL = {"batter": {"woba": "woba", "xwoba": "xwoba", "ops": "ops", "k_pct": "k", "bb_pct": "bb"},
         "pitcher": {"woba": "woba", "xwoba": "xwoba", "fip": "fipc", "k_minus_bb": "kbb", "k_pct": "k", "bb_pct": "bb"}}
PERCENT = {"k", "bb", "kbb"}


class Model:
    def __init__(self, lg: League, side: str, stat: str, series, tools, sets, rat, pool):
        self.side, self.stat = side, stat
        feats = feats_for(sets, stat, side, tools)
        self.feats = feats
        self.rat = rat
        den_stat = stat in ("woba", "xwoba", "ops")
        ids, obs, n, vpa, dpp = [], {}, {}, {}, {}
        for p in pool:
            t = totals(series[p])
            v = stat_value(stat, t)
            if v is None:
                continue
            ids.append(p)
            obs[p] = v
            n[p] = t[FIELDS.index("den")] if den_stat else t[FIELDS.index("pa")]
            vpa[p] = se2(stat, series[p]) * n[p]
            dpp[p] = t[FIELDS.index("den")] / t[FIELDS.index("pa")] if den_stat else 1.0
        self.ids, self.obs, self.n = ids, obs, n
        x = lambda i: [rat[i][t] for t in feats]       # noqa: E731
        fold = folds_of(ids)
        self.cv = {}
        for k in range(5):
            tr = [i for i in ids if fold[i] != k]
            self.cv[k] = fit_map(x, tr, obs, n, vpa)
        self.fold = fold
        self.full = fit_map(x, ids, obs, n, vpa)
        self.x = x
        # out-of-sample R-squared against the league mean of the training folds
        sse = sst = 0.0
        for i in ids:
            m = self.cv[fold[i]]
            e = predict(m["beta"], x(i))
            sse += n[i] * (obs[i] - e) ** 2
            sst += n[i] * (obs[i] - m["mean"]) ** 2
        self.r2 = 1 - sse / sst
        self.vpa, self.dpp = vpa, dpp
        self.dpp_med = sorted(dpp.values())[len(dpp) // 2]

    def parts(self, pid: int):
        """(expected, v per unit, tau2) for a player: out-of-fold for a pool member, the full fit otherwise."""
        if pid in self.fold:
            m = self.cv[self.fold[pid]]
        else:
            m = self.full
        e = predict(m["beta"], self.x(pid))
        return e, m["va"] + m["vb"] * e, m["tau2"]

    def half(self, pid: int, window: int) -> tuple[float, float]:
        e, v, tau2 = self.parts(pid)
        return e, math.sqrt(max(v, 1e-9) / (window * self.dpp_med) + tau2)


def folds_of(ids):
    import random
    ks = sorted(ids)
    random.Random(145).shuffle(ks)
    return {p: i % 5 for i, p in enumerate(ks)}


def fit_map(x, tr, obs, n, vpa):
    w = [n[i] for i in tr]
    beta = wls([x(i) for i in tr], [obs[i] for i in tr], w)
    sev = {i: vpa[i] / n[i] for i in tr}
    for _ in range(2):
        res = [obs[i] - predict(beta, x(i)) for i in tr]
        tau2 = max(1e-9, sum(r * r for r in res) / len(res) - sum(sev.values()) / len(tr))
        beta = wls([x(i) for i in tr], [obs[i] for i in tr], [1.0 / (sev[i] + tau2) for i in tr])
    res = [obs[i] - predict(beta, x(i)) for i in tr]
    tau2 = max(1e-9, sum(r * r for r in res) / len(res) - sum(sev.values()) / len(tr))
    # the per-unit variance as a straight line in the expected value
    ex = [predict(beta, x(i)) for i in tr]
    vb_va = wls([[e] for e in ex], [vpa[i] for i in tr], [1.0] * len(tr))
    return {"beta": beta, "tau2": tau2, "va": vb_va[0], "vb": vb_va[1], "mean": mean_w([obs[i] for i in tr], w)}


def build(lg: League):
    out = {}
    for side, minn in (("batter", MIN_PA), ("pitcher", MIN_BF)):
        series, tools, sets, rat, pool = prep(lg, side, minn)
        models = {}
        for pk, st in PANEL[side].items():
            if st not in sets or not feats_for(sets, st, side, tools):
                continue
            models[pk] = Model(lg, side, st, series, tools, sets, rat, pool)
        out[side] = (models, series, rat)
    return out


def check(lg: League) -> None:
    res = build(lg)
    for side in ("batter", "pitcher"):
        models, series, rat = res[side]
        for pk, m in models.items():
            line = [f"{side:7s} {pk:10s} R2_oos={m.r2:.2f} {'shown' if m.r2 >= GATE_R2 else 'HIDDEN'}"]
            for w in (50, 100, 200):
                hit = tot = 0
                for i in m.ids:
                    rows = series[i]
                    if len(rows) < w + 30:
                        continue
                    e, h = m.half(i, w)
                    for _, v, _d in window_points(rows, w, m.stat, side == "pitcher"):
                        tot += 1
                        hit += abs(v - e) <= h
                line.append(f"w{w}: {hit / tot:.3f}")
            print("  ".join(line))


if __name__ == "__main__":
    check(League(Path(sys.argv[1])))
