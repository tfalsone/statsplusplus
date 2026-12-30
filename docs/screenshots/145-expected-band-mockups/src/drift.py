"""Q3: do ratings move during the season enough to matter, and should the expectation line step with them?

usage: drift.py <snapshot_dir> <out.json>

For each side and stat the map from ratings to the season rate is fitted once on the whole pool (the same map for every
variant, so only the ratings fed to it differ). Each rolling value (window 100, one per game day / every 5th batter faced) is
then compared with the expectation from: the season-mean ratings (flat), the first in-season snapshot (flat), the last
snapshot (flat, "current ratings"), and the snapshot in force at the window's end (step). Lower mean squared distance is a
better line. Also reports how far the expectation moves between the first and last snapshot of the season.
"""
from __future__ import annotations

import bisect
import json
import math
import sys
from pathlib import Path

from band import FEATURES, feats_for, prep, window_points
from xlib import FIELDS, League, mean_w, predict, se2, stat_value, totals, wls

W = 100
STATS = {"batter": ("woba", "k", "bb", "hr"), "pitcher": ("woba", "k", "bb")}


def run(lg: League, side: str, minn: int) -> dict:
    series, tools, sets, rat, pool = prep(lg, side, minn)
    hist = lg.ratings(tools)
    names = {r["player_id"]: r["name"] for r in lg.conn.execute("SELECT player_id, name FROM players")}
    out = {}
    for stat in STATS[side]:
        feats = feats_for(sets, stat, side, tools)
        ids, obs, n = [], {}, {}
        for p in pool:
            t = totals(series[p])
            v = stat_value(stat, t)
            if v is not None:
                ids.append(p)
                obs[p] = v
                n[p] = t[FIELDS.index("den")] if stat in ("woba", "xwoba", "ops") else t[FIELDS.index("pa")]
        beta = wls([[rat[i][t] for t in feats] for i in ids], [obs[i] for i in ids], [n[i] for i in ids])
        snaps = {}
        for i in ids:
            dates = sorted({d for t in feats for d, _ in hist[i][t]})
            dates = [d for d in dates if d >= lg.conn.execute("SELECT date(?, '-40 day')", (lg.first_date,)).fetchone()[0]]
            rows = []
            for d in dates:
                vals = []
                for t in feats:
                    m = {dd: v for dd, v in hist[i][t]}
                    vals.append(m.get(d))
                if None not in vals:
                    rows.append((d, predict(beta, vals)))
            snaps[i] = rows
        deltas, moved, sampling = [], 0, []
        sq = {"flat_season_mean": 0.0, "flat_first": 0.0, "flat_last": 0.0, "step": 0.0}
        cnt = 0
        movers = []
        for i in ids:
            s = snaps[i]
            if len(s) < 2:
                continue
            exp_season = predict(beta, [rat[i][t] for t in feats])
            first, last = s[0][1], s[-1][1]
            deltas.append(last - first)
            movers.append((abs(last - first), i, first, last, s[0][0], s[-1][0]))
            dates = [d for d, _ in s]
            vpa = se2(stat, series[i]) * n[i]
            sd_w = math.sqrt(vpa / W)
            sampling.append(sd_w)
            for hi, v, d in window_points(series[i], W, stat, side == "pitcher"):
                k = bisect.bisect_right(dates, d) - 1
                e_step = s[max(k, 0)][1]
                for key, e in (("flat_season_mean", exp_season), ("flat_first", first), ("flat_last", last), ("step", e_step)):
                    sq[key] += (v - e) ** 2
                cnt += 1
        movers.sort(reverse=True)
        sd_delta = math.sqrt(sum(d * d for d in deltas) / len(deltas))
        out[stat] = {
            "features": list(feats), "players": len(deltas),
            "rms_change_first_to_last": sd_delta,
            "share_move_over_0.25_window_sd": sum(1 for d, s_ in zip(deltas, sampling) if abs(d) > 0.25 * s_) / len(deltas),
            "share_move_over_0.5_window_sd": sum(1 for d, s_ in zip(deltas, sampling) if abs(d) > 0.5 * s_) / len(deltas),
            "median_window_sd": sorted(sampling)[len(sampling) // 2],
            "msd": {k: v / cnt for k, v in sq.items()}, "points": cnt,
            "top_movers": [{"player_id": i, "name": names.get(i), "first": f, "last": l, "from": a, "to": b}
                           for _, i, f, l, a, b in movers[:5]],
        }
    return out


def main() -> None:
    lg = League(Path(sys.argv[1]))
    res = {"batter": run(lg, "batter", 300), "pitcher": run(lg, "pitcher", 200)}
    Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
    for side, d in res.items():
        for stat, e in d.items():
            m = e["msd"]
            print(f"{side} {stat} players={e['players']} rms change first->last {e['rms_change_first_to_last']:.4f} "
                  f"(window-{W} sd {e['median_window_sd']:.4f}) >0.25sd {e['share_move_over_0.25_window_sd']:.2f} >0.5sd {e['share_move_over_0.5_window_sd']:.2f}")
            print("   msd: " + "  ".join(f"{k}={v:.6f}" for k, v in m.items()))
            print("   movers: " + "; ".join(f"{x['name']} {x['first']:.3f}->{x['last']:.3f}" for x in e["top_movers"][:3]))


if __name__ == "__main__":
    main()
