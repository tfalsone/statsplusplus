"""Preview server for the mockups: this checkout's app on a SNAPSHOT copy of league data (never live data).

Usage: STATSPP_DATA_DIR=<snapshot data dir> STATSPP_LEAGUE=<league slug in it> PORT=<port> python serve_preview.py
The app's start-up migrations write to that copy, which is why it must be a copy.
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

make_server("127.0.0.1", int(os.environ.get("PORT", "5059")), create_app(), threaded=True).serve_forever()
