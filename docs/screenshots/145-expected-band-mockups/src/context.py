"""Q1/Q6/Q7: the project's own tool->wOBA fit against observed wOBA, and whether the residual of the ratings expectation
moves with park, batting hand, position, role or two-way use.

usage: context.py <snapshot_dir> <out.json>
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from band import cv_expectations, feats_for, prep
from xlib import FIELDS, League, corr, mean_w, se2, stat_value, totals


def main() -> None:
    lg = League(Path(sys.argv[1]))
    out: dict = {}
    series, tools, sets, rat, pool = prep(lg, "batter", 300)
    feats = feats_for(sets, "woba", "batter", tools)
    exp, obs, n, sev = cv_expectations(lg, "batter", "woba", series, rat, pool, feats)
    ids = sorted(exp)
    # 1. the project's own fit, applied as it stands to the same players (no refit)
    fit = lg.project_fit
    proj = {i: fit[0] + fit[1] * rat[i]["cntct"] + fit[2] * rat[i]["gap"] + fit[3] * rat[i]["pow"] + fit[4] * rat[i]["eye"] for i in ids}
    w = [n[i] for i in ids]
    y = [obs[i] for i in ids]
    mu = mean_w(y, w)
    sse = sum(wi * (a - proj[i]) ** 2 for wi, a, i in zip(w, y, ids))
    sst = sum(wi * (a - mu) ** 2 for wi, a in zip(w, y))
    sse_cv = sum(wi * (a - exp[i][0]) ** 2 for wi, a, i in zip(w, y, ids))
    out["project_fit_vs_observed"] = {"n": len(ids), "r": corr([proj[i] for i in ids], y), "r2_vs_floor": 1 - sse / sst,
                                      "bias_pred_minus_obs": mean_w([proj[i] for i in ids], w) - mu,
                                      "refit_cv_r2_vs_floor": 1 - sse_cv / sst, "refit_features": list(feats)}
    # 2. residuals by group (mean and SE), in wOBA points
    info = {r["player_id"]: dict(r) for r in lg.conn.execute("SELECT p.player_id, p.pos, p.role, r.bats FROM players p LEFT JOIN latest_ratings r USING(player_id)")}
    def group(keyf, label):
        g = defaultdict(list)
        for i in ids:
            g[keyf(i)].append(i)
        rows = {}
        for k, m in g.items():
            if len(m) < 8:
                continue
            res = [obs[i] - exp[i][0] for i in m]
            sd = math.sqrt(sum(sev[i] for i in m) / len(m) ** 2)      # SE of the mean residual from sampling alone
            rows[str(k)] = {"n": len(m), "mean_resid": sum(res) / len(m), "se": sd}
        out[label] = rows
    group(lambda i: info.get(i, {}).get("pos"), "by_position")
    group(lambda i: info.get(i, {}).get("bats"), "by_bats")
    # 3. park: residual of every PA in a park against that batter's expectation, per home team
    home = {r["game_id"] % 1000000: r["home_team"] for r in lg.conn.execute("SELECT game_id, home_team FROM games WHERE date >= ?", (lg.first_date,))}
    num, den = defaultdict(float), defaultdict(float)
    for i in ids:
        for r in series[i]:
            h = home.get(r[1])
            if h is None:
                continue
            d = r[2 + FIELDS.index("den")]
            num[h] += r[2 + FIELDS.index("wnum")] - exp[i][0] * d
            den[h] += d
    park = {h: num[h] / den[h] for h in den if den[h] > 3000}
    sd_park = math.sqrt(sum(v * v for v in park.values()) / len(park))
    se_park = 0.65 / math.sqrt(sum(den[h] for h in park) / len(park) / 1.0) * 1.3
    out["park"] = {"parks": len(park), "rms_park_residual": sd_park, "expected_rms_from_noise_alone": se_park,
                   "min": min(park.values()), "max": max(park.values())}
    # 4. two-way players
    bf = lg.pa_series("pitcher")
    both = [p for p in series if len(series[p]) >= 100 and len(bf.get(p, [])) >= 100]
    out["two_way_players_100pa_100bf"] = len(both)
    # 5. how many players have a rating on the coarse (multiples of 5) scale
    out["ratings_scale"] = lg.scale
    out["distinct_cntct_values"] = lg.conn.execute("SELECT count(distinct cntct) FROM latest_ratings").fetchone()[0]
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1)[:3500])


if __name__ == "__main__":
    main()
