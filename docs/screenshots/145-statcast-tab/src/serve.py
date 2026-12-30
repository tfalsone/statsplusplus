"""Serve this checkout's real app on a SNAPSHOT copy of league data, for the Statcast tab's screenshots (#145). Never live data.

Usage: STATSPP_DATA_DIR=<snapshot data dir> STATSPP_LEAGUE=<league slug in it> PORT=<port> python serve.py

The snapshot is a sqlite backup of a league database with the saved /atbats sample ingested and the batted-ball aggregate built (it is
written to by startup migrations, so it must be a copy). Port 5061 is blocked by Chromium; use another.
"""
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for sub in ("src", "web", "scripts"):
    sys.path.insert(0, str(REPO / sub))
assert os.environ.get("STATSPP_DATA_DIR") and os.environ.get("STATSPP_LEAGUE"), "set STATSPP_DATA_DIR and STATSPP_LEAGUE to a snapshot copy"

from werkzeug.serving import make_server  # noqa: E402

from statsplusplus.web.app import create_app  # noqa: E402

if __name__ == "__main__":
    make_server("127.0.0.1", int(os.environ.get("PORT", "5058")), create_app(), threaded=True).serve_forever()
