"""How alike are the rolling charts of wOBA and each other stat (window 100, hitters with >= 300 PA)?"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, "/home/thomas/projects/statsplusplus-wt-145rb/src")
sys.path.insert(0, "/tmp/mock145b")
from statsplusplus import rolling_stats as rs
from statsplusplus.data import plate_appearance_reader as reader

d = Path("/tmp/mock145b/prodsnap/emlb")
c = sqlite3.connect(d / "league.db")
weights = reader.load_league_woba(d)
ids = [r[0] for r in c.execute("SELECT batter_id FROM plate_appearances WHERE game_type = 0 GROUP BY batter_id HAVING COUNT(*) >= 300")]


def corr(a, b):
    n = len(a); ma, mb = sum(a) / n, sum(b) / n
    sa = sum((x - ma) ** 2 for x in a) ** .5; sb = sum((y - mb) ** 2 for y in b) ** .5
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


out = {}
for pid in ids:
    ser = reader.load_series(c, pid, side="batter")
    base = [p.value for p in rs.rolling_stat(ser, 100, "woba", weights=weights).points]
    for s in ("ops", "obp", "slg", "avg", "bb_pct", "k_pct"):
        v = [p.value for p in rs.rolling_stat(ser, 100, s, weights=weights).points]
        pairs = [(x, y) for x, y in zip(base, v) if x is not None and y is not None]
        if len(pairs) >= 40:
            out.setdefault(s, []).append(corr([p[0] for p in pairs], [p[1] for p in pairs]))
for s, v in out.items():
    v.sort()
    print(f"wOBA vs {s:7}: median r {v[len(v)//2]:.3f}  p10 {v[len(v)//10]:.3f}  min {v[0]:.3f}  (n={len(v)})")
