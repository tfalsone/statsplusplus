"""Pitcher evaluation role: SP or RP (pure; design ``.kiro/specs/pitcher-evaluation/design.md`` §7.2, step 4).

The evaluation bucket of a pitcher is, in order:

1. usage: a pitcher with at least ``PITCHER_USAGE_MIN_IP`` MLB innings in the current or prior season is a starter iff
   his starts are at least ``PITCHER_USAGE_SP_SHARE`` of his games;
2. the game role label: starter = SP, reliever or closer = RP;
3. the game's listed position (no usage, no label): a listed pitcher is SP with the starter role code, else RP;
4. otherwise SP.

Stamina is never used (decision P2), and neither is the arsenal (step 4 review: three pitches of potential 45+ agreed
with only 43-53 % of labelled starters). The shared ``utils.positions.assign_bucket`` is unchanged; this function replaces
the evaluation bucket for pitchers only (option a), in the batch's inputs loader, the evaluation engine and calibrate.
"""

from __future__ import annotations

from typing import Any, Optional

from statsplusplus.evaluation.constants import PITCHER_USAGE_MIN_IP, PITCHER_USAGE_SP_SHARE

LABEL_ROLE = {"starter": "SP", "reliever": "RP", "closer": "RP"}
STARTER_ROLE_CODE = 11           # the game's role code of a starter
PITCHER_POSITIONS = ("1", "P")   # the game's listed position of a pitcher (stored as 1, or "P")


def usage_role(games: float, starts: float, innings: float) -> Optional[str]:
    """SP / RP from one season's MLB usage, or None below the innings minimum."""
    if innings < PITCHER_USAGE_MIN_IP or games <= 0:
        return None
    return "SP" if starts >= PITCHER_USAGE_SP_SHARE * games else "RP"


def pitcher_role_source(label: Optional[str], usage: Optional[str], position: Any = None,
                        role_code: Any = None) -> tuple[str, str]:
    """``(bucket, source)``: the evaluation bucket and what decided it (``usage``, ``label``, ``position`` or ``default``).

    ``label`` is the role string of the game label (``starter`` / ``reliever`` / ``closer``; anything else is no label);
    ``usage`` is ``usage_role`` of his current or prior MLB season (None without one); ``position`` and ``role_code`` are
    the game's listed position and role code.
    """
    if usage in ("SP", "RP"):
        return str(usage), "usage"
    if label in LABEL_ROLE:
        return LABEL_ROLE[str(label)], "label"
    if str(position) in PITCHER_POSITIONS:
        try:
            code = int(role_code)
        except (TypeError, ValueError):
            code = None
        return ("SP" if code == STARTER_ROLE_CODE else "RP"), "position"
    return "SP", "default"


def pitcher_role(label: Optional[str], usage: Optional[str], position: Any = None, role_code: Any = None) -> str:
    """The evaluation bucket of a pitcher: usage, else the label, else the listed position, else SP."""
    return pitcher_role_source(label, usage, position, role_code)[0]
