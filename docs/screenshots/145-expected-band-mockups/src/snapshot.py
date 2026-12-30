"""Copy a league DB (sqlite backup API, source opened read-only) into a scratch dir and report what it holds.

usage: snapshot.py <league_db_path> <out_dir>
The copy is what every other script here reads. Never point scripts at the live data dir.
"""
import sqlite3
import sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
dst = out / "league.db"
a = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
b = sqlite3.connect(dst)
a.backup(b)
for (n,) in b.execute("select name from sqlite_master where type in ('table','view') order by 1"):
    try:
        c = b.execute(f'select count(*) from "{n}"').fetchone()[0]
    except Exception as e:  # noqa: BLE001
        c = repr(e)
    print(n, c)
print("PA by year:", b.execute("select year,count(*),min(date),max(date),count(distinct batter_id) from plate_appearances group by year").fetchall())

# The league's calibration files (wOBA weights, league averages, scale): public numbers only, never state.json (it holds the session cookie).
cfg_src = src.parent / "config"
(out / "config").mkdir(exist_ok=True)
for name in ("tool_weights.json", "league_settings.json", "league_averages.json"):
    if (cfg_src / name).exists():
        (out / "config" / name).write_bytes((cfg_src / name).read_bytes())
