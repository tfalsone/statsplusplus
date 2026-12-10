"""Evaluation result and context models.

Types for the evaluation engine's inputs and outputs. The evaluation engine
operates on these types exclusively — no raw dicts, no DB rows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping, Optional

from statsplusplus.models.player import PositionalBucket

if TYPE_CHECKING:
    from statsplusplus.evaluation.constants import ModelWeights


@dataclass(slots=True)
class CompositeWeights:
    """Per-position tool weight configuration for composite scoring.

    Loaded from tool_weights.json (calibrated) or DEFAULT_TOOL_WEIGHTS (fallback).
    """

    contact: float = 0.0
    gap: float = 0.0
    power: float = 0.0
    eye: float = 0.0
    speed: float = 0.0
    steal: float = 0.0
    steal_rate: float = 0.0
    defense: float = 0.0
    # Pitcher weights
    stuff: float = 0.0
    movement: float = 0.0
    control: float = 0.0
    arsenal: float = 0.0


@dataclass(slots=True)
class RecombinationWeights:
    """Offense/defense/baserunning recombination weights for composite."""

    offense: float = 0.90
    defense: float = 0.05
    baserunning: float = 0.05


@dataclass(slots=True)
class StatSeason:
    """A single season of stat history for WAR projection."""

    year: int
    war: float
    season_pct: float = 1.0  # Fraction of season completed (0-1)
    incomplete: bool = False  # Mid-season trade (only partial with one team)
    is_sp: bool = False  # Pitcher: was this a starting role?
    ab: int = 0
    ip: float = 0.0
    gs: int = 0


@dataclass(slots=True)
class EvaluationResult:
    """Complete output from evaluating a single player.

    Replaces the existing EvaluationResult in evaluation_engine.py with
    a cleaner interface. The old one is preserved during migration.
    """

    player_id: int
    composite_score: int  # 20-80, current ability (stat-blended for MLB)
    ceiling_score: int  # 20-80, projected peak
    tool_only_score: int  # 20-80, pre-stat-blend composite

    # Component scores
    offensive_grade: Optional[int] = None
    baserunning_value: Optional[int] = None
    defensive_value: Optional[int] = None
    durability_score: Optional[int] = None

    # Component ceilings
    offensive_ceiling: Optional[int] = None
    baserunning_ceiling: Optional[int] = None
    defensive_ceiling: Optional[int] = None

    # Two-way
    secondary_composite: Optional[int] = None
    secondary_ceiling: Optional[int] = None
    is_two_way: bool = False
    combined_value: Optional[int] = None

    # Classification
    archetype: str = ""
    carrying_tools: list[str] = field(default_factory=list)
    red_flag_tools: list[str] = field(default_factory=list)

    # Metadata
    confidence: str = "full"  # "full" or "partial"
    divergence: Optional[dict[str, Any]] = None

    # Carrying tool context
    carrying_tool_bonus: float = 0.0
    carrying_tool_breakdown: list[dict[str, Any]] = field(default_factory=list)
    ceiling_carrying_tool_bonus: float = 0.0
    ceiling_carrying_tool_breakdown: list[dict[str, Any]] = field(default_factory=list)

    # Positional context
    positional_percentile: Optional[float] = None
    positional_median: Optional[int] = None


@dataclass(frozen=True)
class EvaluationContext:
    """Every league-level input to the evaluation model, loaded once.

    Built by ``config.evaluation_context.load_evaluation_context``; the only
    reader of ``model_weights.json``, ``tool_weights.json`` and
    ``development_rates.json``. Passed explicitly, never mutated.
    """

    league_dir: Path
    weights: "ModelWeights"                      # model_weights.json
    tool_weights: Optional[Mapping[str, Any]]    # raw tool_weights.json (None: missing/unreadable)
    ratings_scale: str
    dollars_per_war: int
    league_minimum: int
    perpetual_arb: bool
    finance: Mapping[str, Any]                   # finance_settings.json (defaults when absent)
    development_rates: Optional[Mapping[str, Any]] = None  # development_rates.json (per-season rates, blend, regime)
    experimental_development: Mapping[str, Any] = field(default_factory=dict)   # hidden OOTP development settings (markers only)
    # Per-context memo of values derived from the fields above (the hitter development path tables; finalization STATUS
    # 3yy) and of per-player league facts read once per context (career WAR for perpetual arbitration, STATUS 3zz; a
    # web request gets a fresh context). Not an input: ``dataclasses.replace`` starts an empty one, so a derived value
    # never outlives its inputs.
    memo: dict[str, Any] = field(default_factory=dict, init=False, compare=False, repr=False)

    @property
    def run_space(self) -> Optional[Mapping[str, Any]]:
        """Run-space calibration block of ``tool_weights.json``, or None."""
        if not self.tool_weights:
            return None
        return self.tool_weights.get("run_space") or None
