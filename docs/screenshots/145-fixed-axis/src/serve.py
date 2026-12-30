"""Serve the app on a COPY of a league (STATSPP_DATA_DIR and STATSPP_LEAGUE set by the caller). Never point it at live data:
the app runs migrations on start.

    python serve.py PORT [BAND_Z]

BAND_Z (default: the shipped value) patches ``expected_form.BAND_Z`` in this throwaway process only, for the mockup of a
narrower band. The product is not changed by it."""
import sys
from pathlib import Path

from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "web"))
from statsplusplus.data import expected_form  # noqa: E402
from statsplusplus.web.app import create_app  # noqa: E402

if len(sys.argv) > 2:
    expected_form.BAND_Z = float(sys.argv[2])
make_server("127.0.0.1", int(sys.argv[1]), create_app(), threaded=True).serve_forever()
