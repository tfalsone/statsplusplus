"""Small extra checks for FINDINGS.md: hitters' window availability under today's rule, role coverage, OPS vs wOBA.

    python extras.py SNAPSHOT_LEAGUE_DIR
"""
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))
from statsplusplus.data import plate_appearance_reader as reader   # noqa: E402

LD = Path(sys.argv[1])
c = sqlite3.connect(f"file:{LD}/league.db?mode=ro", uri=True)
year = c.execute("SELECT MAX(year) FROM plate_appearances").fetchone()[0]
roles = dict(c.execute("SELECT player_id, role FROM players"))
by_b = defaultdict(list)
n_other = 0
n_total = 0
other_pitchers = set()
for b, p, d in c.execute("SELECT batter_id, pitcher_id, date FROM plate_appearances WHERE year=? AND game_type=?", (year, reader.REGULAR_SEASON)):
    by_b[b].append(d)
    n_total += 1
    if roles.get(p) not in (11, 12, 13):
        n_other += 1
        other_pitchers.add(p)
print("PAs where the pitcher's role is not 11/12/13:", n_other, "of", n_total, "pitchers:", len(other_pitchers),
      "roles:", sorted({roles.get(p) for p in other_pitchers}, key=str))
lst = [sorted(v) for v in by_b.values() if len(v) >= 25]
print("hitters with 25+ PA:", len(lst), "median PA", sorted(len(v) for v in lst)[len(lst) // 2])
for w in (25, 50, 100, 200):
    ok = 0
    for ds in lst:
        n = len(ds)
        if n < w:
            continue
        pts = sum(1 for i in range(w - 1, n) if i == n - 1 or ds[i + 1] != ds[i])
        ok += pts >= 30
    print("window", w, "offered today:", ok, "of", len(lst))
