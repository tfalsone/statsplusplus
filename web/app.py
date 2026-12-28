"""Backward-compatible launcher shim for Stats++ web app.

Delegates to the canonical application factory ``statsplusplus.web.app.create_app``.
Exposes ``app`` lazily via PEP 562 module ``__getattr__`` so bare ``import app``
performs zero side effects while ``from app import app`` continues to work.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# Ensure imports resolve even when the package isn't pip-installed:
#   - src/          → `import statsplusplus...` (src/ layout, incl. the API client)
#   - project root  → legacy web-module imports
# `pip install -e .` normally handles src/, but this makes the app robust if the
# editable install didn't take (e.g. a locked-down environment).
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
_SRC = str(Path(__file__).resolve().parent.parent / "src")
for _p in (_SRC, _PROJECT_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from statsplusplus.web.app import create_app, log  # noqa: E402

_app: Any = None


def __getattr__(name: str) -> Any:
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


if __name__ == "__main__":
    create_app().run(debug=True, port=5001)
