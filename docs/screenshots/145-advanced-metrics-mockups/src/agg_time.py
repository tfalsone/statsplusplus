"""Time and size the batted-ball aggregate on a snapshot copy with the saved 240k /atbats sample (never live data)."""
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, "/home/thomas/projects/statsplusplus-wt-145agg/src")
from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data.db import get_connection, init_schema

d = Path("/tmp/mock145b/aggsnap/emlb")
init_schema(d)                                   # the new tables are created on the snapshot copy
conn = get_connection(d)
print("plate_appearances rows:", conn.execute("SELECT COUNT(*) FROM plate_appearances").fetchone()[0],
      "regular season:", conn.execute("SELECT COUNT(*) FROM plate_appearances WHERE game_type = 0").fetchone()[0])
t0 = time.perf_counter()
built = bba.refresh(conn, d)
t1 = time.perf_counter()
print("refresh built seasons", built, "in %.2f s" % (t1 - t0))
t0 = time.perf_counter()
print("second refresh (nothing changed) built", bba.refresh(conn, d), "in %.3f s" % (time.perf_counter() - t0))
t0 = time.perf_counter()
bba.build_season(conn, d, 2034)
print("one season rebuilt in %.2f s" % (time.perf_counter() - t0))
conn.row_factory = sqlite3.Row
for r in conn.execute("SELECT * FROM batted_ball_league_season").fetchall():
    print({k: (round(r[k], 4) if isinstance(r[k], float) else r[k]) for k in r.keys()})
for side in ("batter", "pitcher"):
    print(side, "rows", conn.execute("SELECT COUNT(*) FROM batted_ball_season WHERE side = ?", (side,)).fetchone()[0])
size = conn.execute("SELECT name, SUM(pgsize) FROM dbstat WHERE name IN ('batted_ball_season','batted_ball_league_season','ix_batted_ball_season_player','sqlite_autoindex_batted_ball_season_1', 'plate_appearances') GROUP BY name").fetchall()
for name, b in size:
    print(f"  {name}: {b / 1024:.0f} KiB")
pa_total = conn.execute("SELECT SUM(pgsize) FROM dbstat WHERE name LIKE '%plate_appearances%'").fetchone()[0]
agg_total = conn.execute("SELECT SUM(pgsize) FROM dbstat WHERE name LIKE '%batted_ball%'").fetchone()[0]
print("raw plate_appearances + its indexes: %.1f MiB; aggregate tables + index: %.0f KiB (%.2f%% of the raw)" % (pa_total / 2**20, agg_total / 1024, 100 * agg_total / pa_total))
for r in conn.execute("SELECT b.player_id, p.name, b.pa, b.bip, round(b.sum_ev / b.bip, 1) AS ev, round(100.0 * b.hard_n / b.bip, 1) AS hard, "
                      "round(100.0 * b.sweet_n / b.bip, 1) AS sweet, round(100.0 * b.barrel_n / b.bip, 1) AS barrel, round(b.sum_xwoba / b.bip, 3) AS xw, "
                      "round(b.sum_woba / b.bip, 3) AS w, round(1.0 * b.sprint_sum / b.sprint_n, 1) AS sprint "
                      "FROM batted_ball_season b JOIN players p USING (player_id) WHERE side = 'batter' AND bip >= 250 ORDER BY b.hard_n * 1.0 / b.bip DESC LIMIT 5"):
    print(dict(r))
conn.close()
