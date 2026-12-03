"""Typed per-player model inputs (one row of ``data.player_inputs``).

A ``PlayerInputs`` is what every evaluation caller needs about one player before
any model runs: the ratings row, role / position class, bucket, level key, norm
age and the floor / ceiling scores, plus career stats when the caller supplies
them. ``data.player_inputs`` is the only place that builds it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class ContractTerms:
    """A player's contract as stored: years, current year and the salary schedule."""

    years: int
    current_year: int
    salaries: tuple[Optional[int], ...]      # salary_0 .. salary_14


@dataclass
class PlayerInputs:
    """Model inputs for one player."""

    player_id: int
    age: int
    level: int                      # players.level (1 = MLB)
    role: str                       # "starter" | "reliever" | "closer" | "position_player"
    pos: str                        # game position code as a string
    is_pitcher: bool
    bucket: str                     # evaluation bucket (assign_bucket)
    level_key: Optional[str]        # LEVEL_NORM_AGE key (rookie-eligible MLB uses "aaa"); None if unmapped
    norm_age: Optional[int]         # expected age at ``level_key``
    composite: int                  # current-ability score the value pass reads
    ceiling: int                    # ceiling score the value pass reads
    fv_floor: int                   # "Ovr" as the FV grade reads it (primary/secondary combined)
    fv_ceiling: int                 # "Pot" as the FV grade reads it
    row: dict[str, Any]             # the unmodified query row (aliased column names)
    extras: dict[str, Any] = field(default_factory=dict)   # derived keys the FV dict adds
    career_ab: int = 0                  # MLB career, filled when loaded with history
    career_pa: int = 0
    career_ip: float = 0.0
    contract: Optional[ContractTerms] = None

    def to_dict(self, level_default: Optional[str] = None) -> dict[str, Any]:
        """The legacy mutable dict ``calc_fv_from_dict`` and its helpers read.

        ``level_default`` supplies the level key for a level that maps to none
        (the player-page fallback uses ``"a-short"``).
        """
        p = dict(self.row)
        p["Ovr"] = self.fv_floor
        p["Pot"] = self.fv_ceiling
        p.update(self.extras)
        p["_role"] = self.role
        p["Pos"] = self.pos
        p["_is_pitcher"] = self.is_pitcher
        p["_bucket"] = self.bucket
        key = self.level_key or level_default
        if key is not None:
            from statsplusplus.utils.positions import LEVEL_NORM_AGE
            p["_level"] = key
            p["_norm_age"] = self.norm_age if (self.level_key and self.norm_age is not None) \
                else LEVEL_NORM_AGE.get(key, 22)
        return p
