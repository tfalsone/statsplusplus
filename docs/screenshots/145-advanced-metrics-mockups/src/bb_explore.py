"""Explore the saved /atbats sample for the batted-ball thresholds (snapshot copy, read only)."""
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, "/home/thomas/projects/statsplusplus-wt-145agg/src")
from statsplusplus import contact_quality as cq
from statsplusplus.data import plate_appearance_reader as reader

d = Path("/tmp/mock145b/prodsnap/emlb")
c = sqlite3.connect(f"file:{d / 'league.db'}?mode=ro", uri=True)
c.row_factory = sqlite3.Row
w = reader.load_league_woba(d)
rows = [dict(r) for r in c.execute("SELECT batter_id, pitcher_id, date, result, sac, exit_velo, launch_angle, sprint_speed FROM plate_appearances WHERE game_type = 0 AND year = (SELECT MAX(year) FROM plate_appearances)")]
print("regular-season PA rows", len(rows))
batted = [r for r in rows if cq.is_batted(r)]
print("batted balls", len(batted), "share of PA %.3f" % (len(batted) / len(rows)))
ev = sorted(r["exit_velo"] for r in batted)
pct = lambda q: ev[int(q * (len(ev) - 1))]
print("EV mean %.1f" % (sum(ev) / len(ev)), {q: round(pct(q), 1) for q in (0.1, 0.25, 0.5, 0.65, 0.75, 0.9, 0.95)})
print("share >= 95 mph: %.3f; >= 100: %.3f" % (sum(1 for e in ev if e >= 95) / len(ev), sum(1 for e in ev if e >= 100) / len(ev)))
la = [r["launch_angle"] for r in batted]
print("LA mean %.1f" % (sum(la) / len(la)), "share 8..32: %.3f; <10: %.3f; 10-25: %.3f; 25-50: %.3f; >50: %.3f" % (
    sum(8 <= a <= 32 for a in la) / len(la), sum(a < 10 for a in la) / len(la), sum(10 <= a < 25 for a in la) / len(la),
    sum(25 <= a < 50 for a in la) / len(la), sum(a >= 50 for a in la) / len(la)))
# mean wOBA value by launch angle band (the league's own result-by-angle curve)
by = defaultdict(lambda: [0, 0.0])
for r in batted:
    v = cq.woba_value(r, w.weights)
    b = int(r["launch_angle"] // 4) * 4
    by[b][0] += 1; by[b][1] += v
mean_all = sum(cq.woba_value(r, w.weights) for r in batted) / len(batted)
print("league mean wOBA value on contact %.3f" % mean_all)
print("LA band: n, mean wOBA value")
for b in sorted(by):
    if -20 <= b <= 60:
        print(f"  {b:>4}..{b+3:<4} n={by[b][0]:>6} mean={by[b][1] / by[b][0]:.3f}")
inband = [cq.woba_value(r, w.weights) for r in batted if 8 <= r["launch_angle"] <= 32]
out = [cq.woba_value(r, w.weights) for r in batted if not 8 <= r["launch_angle"] <= 32]
print("mean wOBA value in 8..32: %.3f (n=%d), outside: %.3f (n=%d)" % (sum(inband) / len(inband), len(inband), sum(out) / len(out), len(out)))
# barrel by model value
model = cq.fit(batted, w.weights)
pred = sorted(model.predict(r["exit_velo"], r["launch_angle"]) for r in batted)
for q in (0.85, 0.9, 0.93, 0.95):
    print("model value at p%d: %.3f" % (q * 100, pred[int(q * (len(pred) - 1))]))
spr = [r["sprint_speed"] for r in rows if r["sprint_speed"]]
print("sprint rows", len(spr), "min/max/mean", min(spr), max(spr), sum(spr) / len(spr))
print("sprint speed only on batted balls?", sum(1 for r in batted if r["sprint_speed"]), "of", len(batted), "; on non-batted", sum(1 for r in rows if r["sprint_speed"] and not cq.is_batted(r)))
g = cq.validate(batted, w.weights)
print("gate", g.passed, g.reason, "r2", g.r2)
