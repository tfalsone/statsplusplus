"""Today's architecture violations (ratchet, see tests/test_architecture.py). Only ever shrinks."""
from __future__ import annotations

ALLOWLIST: set[tuple[str, str, str]] = {
    ('eval-import', 'web/team_queries.py', 'statsplusplus.evaluation.war'),
    ('eval-import', 'web/team_queries.py', 'statsplusplus.evaluation.war.load_stat_history'),
    ('eval-import', 'web/team_queries.py', 'statsplusplus.evaluation.war.stat_peak_war'),
}

ALLOWLIST_PIN = 3
TABLE_READS_PIN = 0
