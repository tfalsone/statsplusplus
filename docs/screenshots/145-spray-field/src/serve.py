"""Build a SYNTHETIC fixture league (made-up names, made-up locations) and serve this checkout's real app on it, for the zone field's screenshots (#145).

Usage: PORT=<port> python serve.py   (from any directory; it makes its own temporary data directory and never reads or writes real data)

Players: 100 a right-handed hitter who pulls (about 1,300 balls), 103 a left-handed hitter (about 130 balls), 200 a right-handed hitter trimmed to 25 balls (an
early season), 101 a right-handed pitcher. Locations are drawn from a made-up model: home runs in wedges, fly balls in the outfield blocks, ground balls in the
infield lanes and side cells, each with a pull or oppo lean by batting side. The real decode is in src/statsplusplus/hit_zones.py; the data here only has to look like a season.
"""
import json
import os
import random
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
DATA = tempfile.mkdtemp(prefix="zf-shots-")
os.environ["STATSPP_DATA_DIR"] = DATA
os.environ["STATSPP_LEAGUE"] = "_zf_shots"
for sub in ("src", "web", "scripts", "tests"):
    sys.path.insert(0, str(REPO / sub))

from _fixture_league import build_fixture  # noqa: E402
from statsplusplus import hit_zones as hz  # noqa: E402
from statsplusplus.data import batted_ball_aggregate as bba  # noqa: E402
from statsplusplus.data.db import get_connection  # noqa: E402
from test_advanced_batted_ball import W, rows_for, seed_pa  # noqa: E402

rng = random.Random(7)
BLOCK_CODES = {b: [c for s in hz._BLOCK_CODES[b].values() for c in s] for b in range(6)}


def pick(weights):
    return rng.choices(range(len(weights)), weights)[0]


def code_for(result, bats, lean):
    """A made-up location: `lean` is how strongly the batter pulls (1 = league-like). Pull is left for a right-handed batter."""
    pull_left = bats == "R"
    base = [0.17, 0.18, 0.15, 0.15, 0.18, 0.17]
    w = [b * (lean if ((i < 3) == pull_left) else 1 / lean) for i, b in enumerate(base)]
    if result == 9:
        wedge = pick([x * 1 for x in (w[0], w[0], w[1], w[2], w[3], w[4], w[5], w[5])])
        return 98 + wedge
    if result in (7, 8, 5):
        b = pick(w)
        depth = pick([0.2, 0.3, 0.3, 0.2] if result == 5 else [0.05, 0.2, 0.35, 0.4])
        codes = list(hz._BLOCK_CODES[b][depth + 1])
        return rng.choice(codes)
    left = 0.5 * lean if pull_left else 0.5 / lean
    lane_pick = pick([left * 0.55, left * 0.45, (1 - left) * 0.5, (1 - left) * 0.5])
    lane = hz.LANES[lane_pick]
    if result == 6 and rng.random() < 0.45:
        return rng.choice({"L": (28, 30, 32, 39, 41), "R": (12, 13, 14, 16, 23, 25)}["L" if lane_pick < 2 else "R"])
    return rng.choice({"3B": (29, 31, 36), "SS": (38, 40, 42, 43), "2B": (22, 24, 26, 27), "1B": (15, 20)}[lane])


def main():
    league = build_fixture("_zf_shots", with_ovr=True)
    (league / "config" / "tool_weights.json").write_text(json.dumps({"run_space": {"woba_scale": 1.25, "lg_woba": 0.331, "woba_weights": W}}))
    for year, n, seed in ((2033, 4000, 1), (2032, 4000, 2)):
        rows = rows_for(year, n, seed)
        seed_pa(league, rows)
    db = sqlite3.connect(league / "league.db")
    db.execute("DELETE FROM ratings WHERE player_id IN (100, 101, 102, 103, 200, 201)")
    for pid, bats, throws in ((100, "R", "R"), (103, "L", "R"), (200, "R", "R"), (101, "R", "R"), (102, "R", "L"), (201, "R", "R")):
        db.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (?, '2033-01-01', ?, ?)", (pid, bats, throws))
    for b in range(1000, 1030):                         # the league's other batters and pitchers, so the league reference is a whole league's
        db.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (?, '2033-01-01', ?, 'R')", (b, "R" if b % 2 else "L"))
    for q in range(2000, 2012):
        db.execute("INSERT INTO ratings (player_id, snapshot_date, bats, throws) VALUES (?, '2033-01-01', 'R', ?)", (q, "L" if q % 3 == 0 else "R"))
    bats_of = {100: "R", 103: "L", 200: "R"}
    lean_of = {100: 1.7, 103: 1.25, 200: 1.2}
    throws_of = {101: "R", 102: "L", 201: "R"}
    # an early season: batter 200 keeps his first 25 balls of 2033
    keep = [r[0] for r in db.execute("SELECT pa_id FROM plate_appearances WHERE batter_id = 200 AND year = 2033 ORDER BY date, pa_id LIMIT 25")]
    db.execute(f"DELETE FROM plate_appearances WHERE batter_id = 200 AND year = 2033 AND pa_id NOT IN ({','.join(map(str, keep))})")
    db.execute("UPDATE plate_appearances SET result = 5 WHERE result = 4 AND launch_angle >= 20")      # fixture rows only have ground outs, singles and homers
    db.execute("UPDATE plate_appearances SET result = 7 WHERE result = 6 AND launch_angle >= 16")
    for pa_id, batter, result in list(db.execute("SELECT pa_id, batter_id, result FROM plate_appearances")):
        bats = bats_of.get(batter, "R" if batter % 2 else "L")
        loc = code_for(result, bats, lean_of.get(batter, 1.0))
        db.execute("UPDATE plate_appearances SET hit_loc = ? WHERE pa_id = ?", (loc, pa_id))
    db.commit()
    db.close()
    conn = get_connection(league)
    bba.refresh(conn, league)
    conn.close()


if __name__ == "__main__":
    main()
    from statsplusplus.web.app import create_app
    from werkzeug.serving import make_server
    print(f"serving on {DATA}", flush=True)
    make_server("127.0.0.1", int(os.environ.get("PORT", "5058")), create_app(), threaded=True).serve_forever()
