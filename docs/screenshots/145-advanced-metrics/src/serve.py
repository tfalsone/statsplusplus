"""Preview server for the Slice B wiring: the worktree's code on a SNAPSHOT COPY of the data (never live data), port 5059."""
import os
import sys

os.environ["STATSPP_DATA_DIR"] = "/tmp/adv145w/data"
os.environ["STATSPP_LEAGUE"] = "emlb"
WT = "/home/thomas/projects/statsplusplus-wt-145adv"
sys.path.insert(0, WT + "/src")
sys.path.insert(0, WT + "/web")
sys.path.insert(0, WT + "/scripts")
from pathlib import Path

from statsplusplus.data import batted_ball_aggregate as bba
from statsplusplus.data.db import get_connection

league = Path("/tmp/adv145w/data/emlb")
conn = get_connection(league)
print("aggregate refresh:", bba.refresh(conn, league), flush=True)
conn.close()
from werkzeug.serving import make_server

from statsplusplus.web.app import create_app

app = create_app()
make_server("127.0.0.1", int(os.environ.get("PORT", "5059")), app, threaded=True).serve_forever()
