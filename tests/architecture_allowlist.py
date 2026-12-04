"""Today's architecture violations (ratchet, see tests/test_architecture.py). Only ever shrinks."""
from __future__ import annotations

ALLOWLIST: set[tuple[str, str, str]] = set()

ALLOWLIST_PIN = 0
TABLE_READS_PIN = 0
