"""Mockup-only: add a LAYOUT-ONLY stand-in season to a SNAPSHOT copy of a league database (never live data).

The sample holds one real season of plate appearances, and the aggregate (built by the app) holds that season plus any earlier
stand-in. To show what the block looks like for a season whose contact model failed its gate, this copies one season's aggregate
rows into another year and blanks the model columns the way the builder does when the gate fails
(barrel, expected wOBA and their league figures NULL, ``gate_passed`` 0). The numbers are not real data for that year.

Usage: python prep_snapshot.py <snapshot league.db> <from year> <to year>   (every player's rows are copied)
"""
import sqlite3
import sys

db, src, dst = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
conn = sqlite3.connect(db)
conn.execute("DELETE FROM batted_ball_season WHERE year = ?", (dst,))
conn.execute("DELETE FROM batted_ball_league_season WHERE year = ?", (dst,))
cols = [r[1] for r in conn.execute("PRAGMA table_info(batted_ball_season)")]
sel = ", ".join("? " if c == "year" else c for c in cols)
conn.execute(f"INSERT INTO batted_ball_season ({', '.join(cols)}) SELECT {sel} FROM batted_ball_season WHERE year = ?",
             (dst, src))
conn.execute("UPDATE batted_ball_season SET barrel_n = NULL, sum_xwoba = NULL WHERE year = ?", (dst,))
lcols = [r[1] for r in conn.execute("PRAGMA table_info(batted_ball_league_season)")]
lsel = ", ".join("? " if c == "year" else c for c in lcols)
conn.execute(f"INSERT INTO batted_ball_league_season ({', '.join(lcols)}) SELECT {lsel} FROM batted_ball_league_season WHERE year = ?", (dst, src))
conn.execute("UPDATE batted_ball_league_season SET gate_passed = 0, gate_reason = 'too few batted balls (stand-in)', barrel_value_cut = NULL, "
             "barrel_share = NULL, lg_barrel = NULL, lg_xwoba_con = NULL, source_sig = 'stand-in' WHERE year = ?", (dst,))
conn.commit()
print("stand-in season", dst, [tuple(r) for r in conn.execute("SELECT COUNT(*) FROM batted_ball_season WHERE year = ?", (dst,))])
