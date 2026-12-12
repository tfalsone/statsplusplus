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
    # Option slots: the last season (index years - 1) and the one before it (years - 2), with the team-option buyout.
    last_year_team_option: bool = False
    last_year_player_option: bool = False
    last_year_vesting_option: bool = False
    last_year_option_buyout: int = 0
    next_last_year_team_option: bool = False
    next_last_year_player_option: bool = False
    next_last_year_vesting_option: bool = False
    next_last_year_option_buyout: int = 0


@dataclass
class PlayerInputs:
    """Model inputs for one player."""

    player_id: int
    age: int
    level: int                      # players.level (1 = MLB)
    role: str                       # "starter" | "reliever" | "closer" | "position_player"
    pos: str                        # game position code as a string
    is_pitcher: bool
    bucket: str                     # evaluation bucket: assign_bucket for hitters, pitcher_role for pitchers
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
    # Pitcher inputs (pitcher evaluation step 4), on the league's stored scale; None for a hitter or a missing rating.
    usage_role: Optional[str] = None    # "SP" / "RP" from MLB usage in the current or prior season (pitcher_role)
    role_source: Optional[str] = None   # what decided a pitcher's bucket: usage / label / position / default
    stamina: Optional[float] = None     # current stamina
    pbabip: Optional[float] = None
    hra: Optional[float] = None
    pot_hra: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        """The legacy mutable dict ``calc_fv_from_dict`` and its helpers read."""
        p = dict(self.row)
        p["Ovr"] = self.fv_floor
        p["Pot"] = self.fv_ceiling
        p.update(self.extras)
        p["_role"] = self.role
        p["Pos"] = self.pos
        p["_is_pitcher"] = self.is_pitcher
        p["_bucket"] = self.bucket
        if self.level_key is not None and self.norm_age is not None:
            p["_level"] = self.level_key
            p["_norm_age"] = self.norm_age
        return p
