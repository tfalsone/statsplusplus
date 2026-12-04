"""Pitcher evaluation role: SP or RP (pure; design ``.kiro/specs/pitcher-evaluation/design.md`` §7.2, step 4).

The evaluation bucket of a pitcher is, in order:

1. usage: a pitcher with at least ``PITCHER_USAGE_MIN_IP`` MLB innings in the current or prior season is a starter iff
   his starts are at least ``PITCHER_USAGE_SP_SHARE`` of his games;
2. the game role label: starter = SP, reliever or closer = RP;
3. the arsenal (no label, no usage, e.g. a draft-pool arm without one): SP iff at least ``PITCHER_ARSENAL_MIN_PITCHES``
   pitches have a potential of at least ``PITCHER_ARSENAL_MIN_POT`` (20-80).

Stamina is never used (decision P2). The shared ``utils.positions.assign_bucket`` is unchanged; this function replaces
the evaluation bucket for pitchers only (option a), in the batch's inputs loader, the evaluation engine and calibrate.
"""

from __future__ import annotations

from typing import Iterable, Optional

from statsplusplus.evaluation.constants import (
    PITCHER_ARSENAL_MIN_PITCHES, PITCHER_ARSENAL_MIN_POT, PITCHER_USAGE_MIN_IP, PITCHER_USAGE_SP_SHARE,
)

LABEL_ROLE = {"starter": "SP", "reliever": "RP", "closer": "RP"}


def usage_role(games: float, starts: float, innings: float) -> Optional[str]:
    """SP / RP from one season's MLB usage, or None below the innings minimum."""
    if innings < PITCHER_USAGE_MIN_IP or games <= 0:
        return None
    return "SP" if starts >= PITCHER_USAGE_SP_SHARE * games else "RP"


def arsenal_role(pitch_potentials: Iterable[Optional[float]]) -> str:
    """SP iff enough pitches reach the potential minimum (20-80 values; None counts as no pitch)."""
    n = sum(1 for v in pitch_potentials if v is not None and v >= PITCHER_ARSENAL_MIN_POT)
    return "SP" if n >= PITCHER_ARSENAL_MIN_PITCHES else "RP"


def pitcher_role(label: Optional[str], usage: Optional[str], pitch_potentials: Iterable[Optional[float]] = ()) -> str:
    """The evaluation bucket of a pitcher: usage, else the label, else the arsenal.

    ``label`` is the role string of the game label (``starter`` / ``reliever`` / ``closer``; anything else is no label);
    ``usage`` is ``usage_role`` of his current or prior MLB season (None without one).
    """
    if usage in ("SP", "RP"):
        return usage
    if label in LABEL_ROLE:
        return LABEL_ROLE[label]
    return arsenal_role(pitch_potentials)
