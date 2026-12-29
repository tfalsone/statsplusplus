import sqlite3, sys
sys.path.insert(0, "/home/thomas/projects/statsplusplus-wt-145rb/src")
from pathlib import Path
from statsplusplus.data import recent_form as rf
d = Path("/tmp/mock145b/prodsnap/emlb"); c = sqlite3.connect(d / "league.db"); c.row_factory = sqlite3.Row
def step(v): return sum(abs(b - a) for a, b in zip(v, v[1:])) / (len(v) - 1)
print("player window | points -> one per day | mean step before -> after (smoother) | distinct dates | max points sharing a date")
for name, pid in (("Ronald Acuna Jr.", 232), ("Red Ditt", 45025)):
    for w in (25, 50, 100):
        j = rf.recent_form(c, d, pid, window=w, stat="woba")
        pts = j["points"]
        if len(pts) < 5: continue
        daily = [p for i, p in enumerate(pts) if i == len(pts) - 1 or pts[i + 1]["d"] != p["d"]]
        from collections import Counter
        cnt = Counter(p["d"] for p in pts)
        v, dv = [p["v"] for p in pts], [p["v"] for p in daily]
        print(f"{name:17} {w:>3} | {len(pts):>3} -> {len(daily):>3} | {step(v):.4f} -> {step(dv):.4f} ({100*(1-step(dv)/step(v)):.0f}%) | {len(cnt)} | {max(cnt.values())}")
        assert daily[-1]["v"] == pts[-1]["v"]
