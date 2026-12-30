"""Q3-Q4: how far does a rolling window wander by sampling noise alone, how often does it sit inside the proposed band on
held-out players, and does the expectation line need to step with the ratings?

usage: band.py <snapshot_dir> <out.json>

The expectation for a player is a weighted least squares map from his season-mean ratings to his season rate, fitted on the OTHER
four folds of players (so he is never in his own fit). The band is ``expected +/- k * sqrt(sampling^2(window) + tau^2)``:
``sampling`` is the delta-method spread of a window of that many PA (batters faced) from his own per-PA variance, ``tau`` the
residual SD of true talent left after the ratings (from the training folds). Coverage is counted on his own rolling values (one
per game day for a hitter, every 5th batter faced for a pitcher).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from predict_stats import HITTER_SETS, PITCHER_SETS, season_ratings
from xlib import (FIELDS, HITTER_TOOLS, PITCHER_TOOLS, League, corr, folds, mean_w, predict, se2, stat_value, totals, wls)

WINDOWS = (25, 50, 100, 200)
KS = (1.0, 1.2816, 1.6449)
FEATURES = {"batter": {"woba": "core5", "xwoba": "core5", "ops": "core5", "k": "core", "bb": "core", "hr": "core"},
            "pitcher": {"woba": "core", "xwoba": "core", "k": "core", "bb": "core", "hr": "core", "kbb": "core", "fipc": "core"}}


def window_points(rows, w, stat, every_pa: bool):
    """(game-day-end or every-5th) rolling values with their index: ``[(end_index, value)]`` via prefix sums."""
    n = len(rows)
    pref = [[0.0] * (n + 1) for _ in FIELDS]
    for i, r in enumerate(rows):
        for j in range(len(FIELDS)):
            pref[j][i + 1] = pref[j][i] + r[2 + j]
    out = []
    for hi in range(w, n + 1):
        if every_pa:
            if (hi - w) % 5:
                continue
        elif hi != n and rows[hi][0] == rows[hi - 1][0]:        # one point per game day: the last PA of the day
            continue
        t = [pref[j][hi] - pref[j][hi - w] for j in range(len(FIELDS))]
        v = stat_value(stat, t)
        if v is not None:
            out.append((hi, v, rows[hi - 1][0]))
    return out


def prep(lg: League, side: str, minn: int):
    series = lg.pa_series(side)
    tools = lg.available(HITTER_TOOLS if side == "batter" else PITCHER_TOOLS)
    sets = HITTER_SETS if side == "batter" else PITCHER_SETS
    rat = season_ratings(lg, tools, lg.first_date)
    pool = [p for p, rows in series.items() if len(rows) >= minn and p in rat and all(t in rat[p] for t in tools)]
    return series, tools, sets, rat, pool


def feats_for(sets, stat, side, tools):
    nm = FEATURES[side][stat]
    return tuple(t for t in sets[stat][nm] if t in tools)


def cv_expectations(lg, side, stat, series, rat, pool, feats):
    """player -> (expected, tau2_from_training) from 5-fold cross-fitting on season rates."""
    fold = folds(pool)
    obs, n, sev = {}, {}, {}
    for p in pool:
        t = totals(series[p])
        v = stat_value(stat, t)
        if v is None:
            continue
        obs[p] = v
        n[p] = t[FIELDS.index("den")] if stat in ("woba", "xwoba", "ops") else t[FIELDS.index("pa")]
        sev[p] = se2(stat, series[p])
    ids = sorted(obs)
    out = {}
    x = lambda i: [rat[i][t] for t in feats]            # noqa: E731
    for k in range(5):
        tr = [i for i in ids if fold[i] != k]
        w = [n[i] for i in tr]
        beta = wls([x(i) for i in tr], [obs[i] for i in tr], w)
        r1 = [obs[i] - predict(beta, x(i)) for i in tr]
        tau2 = max(1e-8, sum(r * r for r in r1) / len(r1) - sum(sev[i] for i in tr) / len(tr))
        w2 = [1.0 / (sev[i] + tau2) for i in tr]
        beta = wls([x(i) for i in tr], [obs[i] for i in tr], w2)
        r2 = [obs[i] - predict(beta, x(i)) for i in tr]
        tau2 = max(1e-8, sum(r * r for r in r2) / len(r2) - sum(sev[i] for i in tr) / len(tr))
        for i in ids:
            if fold[i] == k:
                out[i] = (predict(beta, x(i)), tau2, beta)
    return out, obs, n, sev


def run(lg: League, side: str, minn: int) -> dict:
    series, tools, sets, rat, pool = prep(lg, side, minn)
    res = {}
    for stat in FEATURES[side]:
        if stat not in sets:
            continue
        feats = feats_for(sets, stat, side, tools)
        if not feats:
            continue
        exp, obs, n, sev = cv_expectations(lg, side, stat, series, rat, pool, feats)
        ids = sorted(exp)
        # sampling SD of a typical player's window: per-PA delta-method variance, pooled
        vpa = {i: sev[i] * n[i] for i in ids}                     # variance per denominator unit
        entry = {"features": list(feats), "n_players": len(ids),
                 "sampling_sd_typical": {}, "tau_typical": math.sqrt(sum(exp[i][1] for i in ids) / len(ids)),
                 "vpa_spread": {"min": min(vpa.values()) ** 0.5, "median": sorted(vpa.values())[len(ids) // 2] ** 0.5,
                                "max": max(vpa.values()) ** 0.5},
                 "band_halfwidth_k1": {}, "coverage": {}, "coverage_sampling_only": {}, "dispersion": {}}
        med_vpa = sorted(vpa.values())[len(ids) // 2]
        # den per PA (wOBA's denominator is not PA): window of w PA has w * (den / pa) denominator units
        dpp = {i: (totals(series[i])[FIELDS.index("den")] / totals(series[i])[FIELDS.index("pa")]) if stat in ("woba", "xwoba", "ops") else 1.0 for i in ids}
        for w in WINDOWS:
            ss = math.sqrt(med_vpa / (w * sorted(dpp.values())[len(ids) // 2]))
            entry["sampling_sd_typical"][w] = ss
            entry["band_halfwidth_k1"][w] = math.sqrt(ss ** 2 + entry["tau_typical"] ** 2)
            cov = {k: [0, 0] for k in KS}
            cov0 = {k: [0, 0] for k in KS}
            per_player = {k: [] for k in KS}
            d_obs = []
            d_exp = []
            for i in ids:
                rows = series[i]
                if len(rows) < w + 30:
                    continue
                pts = window_points(rows, w, stat, side == "pitcher")
                if not pts:
                    continue
                sd_s = math.sqrt(vpa[i] / (w * dpp[i]))
                sd = math.sqrt(sd_s ** 2 + exp[i][1])
                hit = {k: 0 for k in KS}
                for _, v, _d in pts:
                    for k in KS:
                        cov[k][1] += 1
                        cov0[k][1] += 1
                        if abs(v - exp[i][0]) <= k * sd:
                            cov[k][0] += 1
                            hit[k] += 1
                        if abs(v - exp[i][0]) <= k * sd_s:
                            cov0[k][0] += 1
                for k in KS:
                    per_player[k].append(hit[k] / len(pts))
                # non-overlapping windows of the same player: observed spread of window values around his own season value
                vals = []
                for lo in range(0, len(rows) - w + 1, w):
                    vals.append(stat_value(stat, totals(rows, lo, lo + w)))
                vals = [v for v in vals if v is not None]
                if len(vals) >= 3:
                    m = sum(vals) / len(vals)
                    d_obs.append(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))
                    d_exp.append(sd_s ** 2)
            entry["coverage"][w] = {k: {"points": cov[k][1], "inside": cov[k][0] / cov[k][1] if cov[k][1] else None,
                                        "players_mean": sum(per_player[k]) / len(per_player[k]) if per_player[k] else None,
                                        "n_players": len(per_player[k])} for k in KS}
            entry["coverage_sampling_only"][w] = {k: (cov0[k][0] / cov0[k][1] if cov0[k][1] else None) for k in KS}
            entry["dispersion"][w] = (sum(d_obs) / sum(d_exp)) if d_exp else None   # ~1 if PAs are independent draws and talent is steady
        # tau by cohort: predicted tercile
        order = sorted(ids, key=lambda i: exp[i][0])
        terc = {}
        for ti in range(3):
            g = order[ti * len(order) // 3:(ti + 1) * len(order) // 3]
            r2 = [(obs[i] - exp[i][0]) ** 2 - sev[i] for i in g]
            terc[ti] = {"expected_mean": sum(exp[i][0] for i in g) / len(g), "tau": math.sqrt(max(0.0, sum(r2) / len(g)))}
        entry["tau_by_expected_tercile"] = terc
        if side == "pitcher":
            roles = lg.roles()
            for rname, rset in (("SP", {11}), ("RP/CL", {12, 13})):
                g = [i for i in ids if roles.get(i, {}).get("role") in rset]
                if len(g) > 10:
                    r2 = [(obs[i] - exp[i][0]) ** 2 - sev[i] for i in g]
                    entry.setdefault("tau_by_role", {})[rname] = {"n": len(g), "tau": math.sqrt(max(0.0, sum(r2) / len(g))),
                                                                  "mean_resid": sum(obs[i] - exp[i][0] for i in g) / len(g)}
        res[stat] = entry
    return res


def main() -> None:
    ldir, out = Path(sys.argv[1]), Path(sys.argv[2])
    lg = League(ldir)
    result = {"year": lg.year, "batter": run(lg, "batter", 300), "pitcher": run(lg, "pitcher", 200)}
    out.write_text(json.dumps(result, indent=1))
    for side in ("batter", "pitcher"):
        for stat, e in result[side].items():
            print(f"{side} {stat} n={e['n_players']} tau={e['tau_typical']:.4f} vpa sd {e['vpa_spread']['min']:.3f}/{e['vpa_spread']['median']:.3f}/{e['vpa_spread']['max']:.3f}")
            for w in WINDOWS:
                c = e["coverage"][w]
                print(f"   w={w:3d} sampling_sd={e['sampling_sd_typical'][w]:.4f} band_k1={e['band_halfwidth_k1'][w]:.4f} "
                      f"cov k1={c[1.0]['inside'] and round(c[1.0]['inside'], 3)} k1.28={c[1.2816]['inside'] and round(c[1.2816]['inside'], 3)} "
                      f"k1.64={c[1.6449]['inside'] and round(c[1.6449]['inside'], 3)} (sampling-only k1 {e['coverage_sampling_only'][w][1.0] and round(e['coverage_sampling_only'][w][1.0], 3)}) "
                      f"npl={c[1.0]['n_players']} disp={e['dispersion'][w] and round(e['dispersion'][w], 2)}")


if __name__ == "__main__":
    main()
