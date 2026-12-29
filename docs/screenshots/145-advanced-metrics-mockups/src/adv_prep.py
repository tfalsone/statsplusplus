"""Mockup-only: a snapshot copy with a SECOND season stand-in (the first half of the 2034 sample relabelled 2033) so a season
selector has something to select. The real sample has one season. Never live data."""
import sys
sys.path.insert(0, "/home/thomas/projects/statsplusplus-wt-145agg/src")
from pathlib import Path
from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data.db import get_connection, init_schema

d = Path("/tmp/mock145b/advsnap/emlb")
init_schema(d)
conn = get_connection(d)
conn.execute("""INSERT INTO plate_appearances (pa_id, year, date, time, game_id, game_type, batter_id, pitcher_id, team_id, inning, outs,
    result, sac, hit_loc, hit_xy, exit_velo, launch_angle, sprint_speed)
    SELECT pa_id + 50000000, 2033, replace(date, '2034-', '2033-'), time, game_id + 50000000, game_type, batter_id, pitcher_id, team_id, inning,
    outs, result, sac, hit_loc, hit_xy, exit_velo, launch_angle, sprint_speed FROM plate_appearances WHERE game_type = 0 AND date < '2034-06-30'""")
conn.commit()
print("built", bba.refresh(conn, d))
for r in conn.execute("SELECT year, bip, round(hard_ev_cut,1), round(lg_ev,1) FROM batted_ball_league_season"):
    print(tuple(r))
conn.close()
