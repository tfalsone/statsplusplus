"""Serve the app on a COPY of a league (STATSPP_DATA_DIR and STATSPP_LEAGUE set by the caller). Never point it at live data:
the app runs migrations on start."""
import sys
from pathlib import Path

from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "web"))
from statsplusplus.web.app import create_app  # noqa: E402

make_server("127.0.0.1", int(sys.argv[1]), create_app(), threaded=True).serve_forever()
