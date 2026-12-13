"""Generator of ``evaluation.constants.PITCHER_TOOL_SPLIT_PRIOR`` (finalization §7f) and the forward calibration of the
pitcher-tool odds (§7e / §7f), on frozen copies of two leagues. Read-only: databases opened ``mode=ro``; prints the numbers.

    python3 scripts/research/make_pitcher_tool_prior.py prior  <base> [--json out.json]
    python3 scripts/research/make_pitcher_tool_prior.py check  <base> [--json out.json]

``<base>`` holds ``vmlb/`` and ``ppl/`` copies (``league.db``, ``config/``). ``prior``: the training-side measurement of each
league (vMLB even player ids; PPL 1954 cycles) with no prior (shrink off), and the mean of the two = the common prior.
``check``: forward calibration of the displayed odds (vMLB fitted on even ids, scored on odd ids; PPL fitted on 1954, scored
on 1955; 300 draws per (age, tool, gap) cell, top 1% trimmed; metrics: +5 decile miss, per-level "ends at" decile miss,
within-1-of-potential predicted vs observed) as built (zero split) and with the split fitted on the training side and shrunk
to the prior in ``constants``. A league's own training measurement is used for it; nothing is tuned to the metrics.
"""
import argparse
import json
import math
import random
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from statsplusplus.data import development_rates as dr
from statsplusplus.data import pitcher_tool_development as ptd
from statsplusplus.evaluation import hitter_tool_split as hts
from statsplusplus.evaluation import pitcher_tool_split as pts
from statsplusplus.evaluation import service
from statsplusplus.evaluation.constants import PITCHER_TOOL_SPLIT_PRIOR
from statsplusplus.evaluation.pitcher_dist import rows_by_age_of

STEP = 5.0
LEAGUES = ("vmlb", "ppl")


def load(base, lg):
    raw = json.load(open(f"{base}/{lg}/config/development_rates.json"))
    tw = json.load(open(f"{base}/{lg}/config/tool_weights.json"))
    conn = sqlite3.connect(f"file:{base}/{lg}/league.db?mode=ro", uri=True)
    ctx = SimpleNamespace(development_rates=raw, tool_weights=tw)
    mt = service._pitcher_movement_tool(ctx)
    cyc = [(c["start"], c["end"]) for c in raw["pitchers"]["cycles"]]
    seasons = [dr.cycle_season(conn, *c) for c in cyc]
    rows = {a: [tuple(float(v) for v in r) for r in rs] for a, rs in rows_by_age_of(service.pitcher_drawn_rates(ctx)).items()}
    return conn, mt, cyc, seasons, rows


def split_units(conn, mt, cyc, seasons, lg):
    allu = ptd.player_years(conn, scale="20-80", movement_tool=mt, cycles=cyc, seasons=seasons)
    if lg == "vmlb":
        return [u for u in allu if u[0] % 2 == 0], [u for u in allu if u[0] % 2 == 1]
    pick = lambda s: ([c for c, x in zip(cyc, seasons) if x == s], [x for x in seasons if x == s])   # noqa: E731
    (c4, s4), (c5, s5) = pick(1954), pick(1955)
    return (ptd.player_years(conn, scale="20-80", movement_tool=mt, cycles=c4, seasons=s4),
            ptd.player_years(conn, scale="20-80", movement_tool=mt, cycles=c5, seasons=s5))


def decile_table(pts_, k=10):
    pts_ = sorted(pts_)
    n = len(pts_)
    rows = [(sum(p for p, _ in pts_[i * n // k:(i + 1) * n // k]) / len(pts_[i * n // k:(i + 1) * n // k]),
             sum(y for _, y in pts_[i * n // k:(i + 1) * n // k]) / len(pts_[i * n // k:(i + 1) * n // k])) for i in range(k)]
    return sum(abs(a - b) for a, b in rows) / k


def dist_of(draws, gap, step):
    kmax = int(math.ceil(gap / step))
    d = [0] * (kmax + 1)
    for x in draws:
        d[min(kmax, int(round(x / step)))] += 1
    return d


def calibrate(test, rows, split, nd=300, seed=11):
    rng = random.Random(seed)
    cells, p5, p1, lvl = {}, [], [], []
    for _, age, rs in test:
        for t, gap, dl in rs:
            key = (age, t, min(30, int(round(gap))))
            if key not in cells:
                ds = []
                for _ in range(nd):
                    gt = pts.tool_shares(pts._pick(rows, age, rng), split, rng)[t]
                    ds.append(STEP * math.floor(rng.random() + max(0.0, min(1.0, gt)) * key[2] / STEP))
                cells[key] = (dist_of(ds, key[2], STEP), sum(d >= STEP - 1e-9 for d in ds) / nd,
                              sum(d >= key[2] - 1.0 for d in ds) / nd)
            dist, a, b = cells[key]
            p5.append((a, 1.0 if dl >= STEP - 1e-9 else 0.0))
            p1.append((b, 1.0 if dl >= key[2] - 1.0 else 0.0))
            tot, kmax = float(sum(dist)), len(dist) - 1
            ko = max(0, min(kmax, int(round(dl / STEP))))
            lvl += [(dist[k] / tot, 1.0 if k == ko else 0.0) for k in range(kmax + 1)]
    pred1, obs1 = sum(p for p, _ in p1) / len(p1), sum(y for _, y in p1) / len(p1)
    return {"n": len(p5), "miss5": decile_table(p5), "miss_levels": decile_table(lvl), "pred1": pred1, "obs1": obs1,
            "diff1": abs(pred1 - obs1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("prior", "check"))
    ap.add_argument("base")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = {}
    data = {lg: load(a.base, lg) for lg in LEAGUES}
    train = {}
    for lg in LEAGUES:
        conn, mt, cyc, seasons, rows = data[lg]
        tr, te = split_units(conn, mt, cyc, seasons, lg)
        train[lg] = (tr, te)
    if a.mode == "prior":
        meas = {lg: pts.measure(train[lg][0], data[lg][4], STEP) for lg in LEAGUES}
        mean = {k: round(sum(meas[lg]["measured"][k] for lg in LEAGUES) / 2.0, 5) for k in PITCHER_TOOL_SPLIT_PRIOR}
        out = {"training_measured": {lg: meas[lg]["measured"] for lg in LEAGUES}, "n": {lg: meas[lg]["n"] for lg in LEAGUES},
               "prior": mean}
    else:
        for lg in LEAGUES:
            conn, mt, cyc, seasons, rows = data[lg]
            tr, te = train[lg]
            m = pts.measure(tr, rows, STEP)
            te = hts.trim_units(te)
            out[lg] = {"split": {k: m[k] for k in PITCHER_TOOL_SPLIT_PRIOR}, "measured": m["measured"], "n_train": m["n"],
                       "as_built": calibrate(te, rows, pts.zero_split()), "built": calibrate(te, rows, {k: m[k] for k in PITCHER_TOOL_SPLIT_PRIOR})}
    print(json.dumps(out, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
