"""Rolling wOBA against rolling OPS on the saved /atbats sample (snapshot copy of a league DB, read only)."""
import math
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, "/home/thomas/projects/statsplusplus-wt-145rb/src")
from statsplusplus import rolling_stats as rs
from statsplusplus.data import plate_appearance_reader as reader

d = Path("/tmp/mock145b/prodsnap/emlb")
c = sqlite3.connect(d / "league.db")
c.row_factory = sqlite3.Row
weights = reader.load_league_woba(d)


def corr(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a)); sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else float("nan")


def series(pid, w, stat):
    ser = reader.load_series(c, pid, side="batter")
    r = rs.rolling_stat(ser, w, stat, weights=weights)
    return ser, [p.value for p in r.points]


ids = [r[0] for r in c.execute("SELECT batter_id FROM plate_appearances WHERE game_type = 0 GROUP BY batter_id HAVING COUNT(*) >= 300")]
print("hitters with >= 300 PA:", len(ids))
for w in (25, 50, 100, 200):
    levels, diffs, rows = [], [], []
    for pid in ids:
        ser, a = series(pid, w, "woba")
        _, b = series(pid, w, "ops")
        pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
        if len(pairs) < 40:
            continue
        a2, b2 = [p[0] for p in pairs], [p[1] for p in pairs]
        lv = corr(a2, b2)
        da = [y - x for x, y in zip(a2, a2[1:])]; db = [y - x for x, y in zip(b2, b2[1:])]
        df = corr(da, db)
        levels.append(lv); diffs.append(df)
        # the part of OPS not explained by wOBA: residual of a straight-line fit
        n = len(a2); ma, mb = sum(a2) / n, sum(b2) / n
        slope = sum((x - ma) * (y - mb) for x, y in zip(a2, b2)) / sum((x - ma) ** 2 for x in a2)
        resid = max(abs((y - mb) - slope * (x - ma)) for x, y in zip(a2, b2))
        rows.append((lv, df, pid, n, len(ser.rows), resid, (max(b2) - min(b2)) / (max(a2) - min(a2))))
    levels.sort(); diffs.sort()
    med = lambda v: v[len(v) // 2]
    print(f"window {w:>3}: n={len(levels)} corr of the series: median {med(levels):.3f}, min {levels[0]:.3f}, p10 {levels[len(levels)//10]:.3f}; "
          f"corr of first differences: median {med(diffs):.3f}, min {diffs[0]:.3f}, p10 {diffs[len(diffs)//10]:.3f}; "
          f"median range ratio OPS/wOBA {med(sorted(r[6] for r in rows)):.2f}")
    if w == 100:
        rows.sort()
        print("  lowest-correlation hitters at 100 PA (corr, diff-corr, pid, points, season PA, max OPS gap after a straight-line fit, OPS-range/wOBA-range):")
        for r in rows[:6]:
            print("   ", tuple(round(x, 3) if isinstance(x, float) else x for x in r))
        worst = rows[0][2]

# what separates the worst: walks, singles, home runs in his rows
print()
for pid in (worst,):
    ser = reader.load_series(c, pid, side="batter")
    rs_ = [r["result"] for r in ser.rows]
    n = len(rs_)
    print("worst-case hitter", pid, "PA", n, "walks", rs_.count(2), "singles", rs_.count(6), "HR", rs_.count(9), "K", rs_.count(1))

# the pooled league: how wOBA and OPS relate per PA outcome (weights against bases)
print()
print("league wOBA weights (per event):", weights.__dict__ if hasattr(weights, "__dict__") else weights)
