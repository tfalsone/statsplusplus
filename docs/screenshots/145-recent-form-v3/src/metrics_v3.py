import sqlite3, sys
sys.path.insert(0, "/home/thomas/projects/statsplusplus-wt-145rb/src")
from pathlib import Path
from statsplusplus.data import recent_form as rf
d = Path("/tmp/mock145b/prodsnap/emlb"); c = sqlite3.connect(d / "league.db"); c.row_factory = sqlite3.Row
def mean_step(v): return sum(abs(b - a) for a, b in zip(v, v[1:])) / (len(v) - 1)
def ma(v, k=2): return [sum(v[max(0, i - k): i + k + 1]) / len(v[max(0, i - k): i + k + 1]) for i in range(len(v))]
def ema(v, a=0.4):
    out = [v[0]]
    for x in v[1:]: out.append(a * x + (1 - a) * out[-1])
    return out
print("player window points | mean step raw -> MA5 (smoother) | EMA a=.4 | peak raw/MA5 | NOW exact vs MA5 end vs EMA end | EMA lag (points to reach 90% of a step)")
for name, pid in (("Ronald Acuna Jr.", 232), ("Red Ditt", 45025)):
    for w in (25, 50, 100):
        j = rf.recent_form(c, d, pid, window=w, stat="woba")
        v = [p["v"] for p in j["points"]]
        if len(v) < 5: continue
        m, e = ma(v), ema(v)
        print(f"{name:17} {w:>3} {len(v):>4} | {mean_step(v):.4f} -> {mean_step(m):.4f} ({100*(1-mean_step(m)/mean_step(v)):.0f}%) | {mean_step(e):.4f} ({100*(1-mean_step(e)/mean_step(v)):.0f}%) | "
              f"{max(v):.3f}/{max(m):.3f} | {v[-1]:.3f} vs {m[-1]:.3f} vs {e[-1]:.3f}")
# a real swing: a hitter whose last 5 points jump by more than 0.04
print()
print("how much of a late real swing the 5-point average hides (hitters with >= 200 PA, window 50: last-point jump of the raw series, drawn end after smoothing):")
shown = 0
ids = [r[0] for r in c.execute("select batter_id from plate_appearances where game_type=0 group by batter_id having count(*) >= 200")]
rows = []
for pid in ids:
    j = rf.recent_form(c, d, pid, window=50, stat="woba")
    if not j.get("available") or j["role"] != "batter": continue
    v = [p["v"] for p in j["points"]]
    if len(v) < 20: continue
    m = ma(v)
    rows.append((abs(v[-1] - v[-6]), pid, v[-6], v[-1], m[-1], v[-1] - m[-1]))
rows.sort(reverse=True)
for r in rows[:5]:
    print(f"  pid {r[1]}: raw 5 points ago {r[2]:.3f} -> now {r[3]:.3f} (swing {r[0]:.3f}); the smoothed line ends at {r[4]:.3f}, {r[5]:+.3f} short of the true NOW")
allgap = sorted(abs(r[5]) for r in rows)
print(f"  across {len(rows)} hitters the drawn end is off the exact NOW by median {allgap[len(allgap)//2]:.4f}, p90 {allgap[int(len(allgap)*.9)]:.4f}, max {allgap[-1]:.4f}")
