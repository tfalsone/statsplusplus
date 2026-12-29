"""What the on-demand data for the fingerprint costs, measured on a SNAPSHOT copy (never live data), each in a fresh process state.

Usage: SNAPSHOT_DB=<snapshot league.db> python cost.py <hitter id> <pitcher id> <year>
Prints: his balls (one indexed lookup), the league model cold (a rebuild from every batted ball of the season) and warm (the app's
own cache), the aggregate rows (one season_totals_by_player query per side) and the size of the fingerprint payload.
"""
import json
import os
import sys
import time
from pathlib import Path

import mock_data as md
from statsplusplus.data import plate_appearance_reader as reader

db = os.environ["SNAPSHOT_DB"]
hitter, pitcher, year = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
conn = md.connect(db)
league_dir = Path(db).resolve().parent
woba = reader.load_league_woba(league_dir)
n = conn.execute("SELECT COUNT(*) FROM plate_appearances WHERE year = ? AND game_type = 0", (year,)).fetchone()[0]
print("season rows:", n)
for who, pid, side in (("hitter", hitter, "batter"), ("pitcher", pitcher, "pitcher")):
    t = time.perf_counter()
    balls = md.player_balls(conn, pid, side, year)
    print(f"{who}: his {len(balls)} balls, {1000 * (time.perf_counter() - t):.2f} ms")
reader.clear_contact_cache()
t = time.perf_counter()
lc = reader.league_contact_model(conn, woba, year)
cold = 1000 * (time.perf_counter() - t)
t = time.perf_counter()
reader.league_contact_model(conn, woba, year)
warm = 1000 * (time.perf_counter() - t)
print(f"league model: cold {cold:.0f} ms, warm {warm:.2f} ms ({len(lc.model.cells)} cells)")
t = time.perf_counter()
fp = md.fingerprint(conn, league_dir, hitter, "batter", year)
print(f"fingerprint() warm incl. his balls: {1000 * (time.perf_counter() - t):.1f} ms")
payload = {"balls": [[round(e, 1), round(a)] for e, a in fp["balls"]], "cells": [[e, j, n_, round(v, 3)] for (e, j), (n_, v) in fp["cells"].items()]}
print("payload bytes (his balls + the league's cells):", len(json.dumps(payload)), "; his balls", len(fp["balls"]), "; league cells", len(fp["cells"]))
t = time.perf_counter()
md.profile(conn, hitter, "batter", year)
print(f"aggregate profile (cohort ranks): {1000 * (time.perf_counter() - t):.1f} ms")
