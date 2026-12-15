"""Typed result of evaluating one player (Phase R, step R3).

``PlayerEvaluation`` is one row of ``player_evaluation`` plus the per-year value
path stored in ``player_value_path``. ``Overrides`` carries what-if inputs for
``evaluation.service.evaluate``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class YearValue:
    """One projected season of a player's value path."""

    year_index: int        # 0-based position in the path
    season: int            # calendar season (evaluation year + years to MLB + year_index)
    age: float
    war: float
    salary: float          # undiscounted salary
    value: float           # market value of the WAR, time-discounted
    surplus: float         # this year's share of ``PlayerEvaluation.surplus`` (sums to it; prospects floored at 0, established players signed)
    war_rate: float = 0.0  # full-season talent WAR (development + aging, no playing-time ramp)


@dataclass
class PlayerEvaluation:
    """Everything the model says about one player at one evaluation date."""

    player_id: int
    eval_date: str
    name: str
    bucket: str
    age: int
    level: str                       # display label ("MLB", "AAA", ...)
    team_id: Optional[int]
    parent_team_id: Optional[int]
    composite: int
    ceiling: int
    fv: Optional[int]
    fv_str: Optional[str]
    fv_continuous: float
    risk: Optional[str]
    tool_war: float
    stat_war: Optional[float]
    stat_confidence: float
    peak_war: float
    surplus: int
    surplus_yr1: int
    years_control: int
    ctrl_type: str
    fv_if_works: Optional[float]
    bust_pct: Optional[float]
    star_pct: Optional[float]
    path: list[YearValue] = field(default_factory=list)
    # Pitcher prospects (pitcher evaluation step 8): the outcome distribution's floor, ceiling and OUTCOME_POINTS_N
    # equal-weight mid-quantiles of peak WAR, stored so the outcome panel never rebuilds the distribution live.
    outcome_points: Optional[tuple[float, float, tuple[float, ...]]] = None
    # Every player graded from a distribution (finalization §5m): the FV chart / chip / Career Outcome panel view,
    # computed once from the full distribution and stored in ``player_outcome_view``.
    outcome_view: Optional[Any] = None

    def to_row(self) -> tuple[Any, ...]:
        """The ``player_evaluation`` insert tuple (column order of the table)."""
        return (
            self.player_id, self.eval_date, self.name, self.bucket, self.age, self.level,
            self.team_id, self.parent_team_id, self.composite, self.ceiling,
            self.fv, self.fv_str, self.fv_continuous, self.risk,
            self.tool_war, self.stat_war, self.stat_confidence, self.peak_war,
            self.surplus, self.surplus_yr1, self.years_control, self.ctrl_type,
            self.fv_if_works, self.bust_pct, self.star_pct,
        )

    def outcome_row(self) -> Optional[tuple[Any, ...]]:
        """``player_outcome_points`` insert tuple, or None (no stored distribution)."""
        if self.outcome_points is None:
            return None
        import json
        floor, ceiling, q = self.outcome_points
        return (self.player_id, self.eval_date, floor, ceiling, json.dumps([round(v, 4) for v in q]))

    def outcome_view_row(self, model_epoch: int) -> Optional[tuple[Any, ...]]:
        """``player_outcome_view`` insert tuple, or None (no distribution)."""
        v = self.outcome_view
        if v is None:
            return None
        import json
        return (self.player_id, self.eval_date, model_epoch, *[float(p) for p in v.probs], v.run_first, v.run_last,
                float(v.run_share), v.most_likely, float(v.p25_war), float(v.p75_war), float(v.p90_war), float(v.upside),
                json.dumps(v.panel), json.dumps(v.detail) if v.detail is not None else None)

    def path_rows(self) -> list[tuple[Any, ...]]:
        """``player_value_path`` insert tuples."""
        return [(self.player_id, self.eval_date, y.year_index, y.season, y.age, y.war, y.salary, y.value, y.surplus,
                 y.war_rate)
                for y in self.path]


@dataclass(frozen=True)
class Overrides:
    """What-if inputs for ``evaluate``; None leaves the stored input alone.

    Applied to the value pass only (the FV grade is always the player's own).
    Results computed with overrides are never stored.
    """

    composite: Optional[int] = None
    ceiling: Optional[int] = None
    age: Optional[int] = None
    level: Optional[str] = None            # display label ("MLB", "AAA", ...)
    bucket: Optional[str] = None
    years_control: Optional[int] = None
    salaries: Optional[tuple[int, ...]] = None    # () = no known schedule (salaries estimated)
    salary_retention: float = 0.0                 # share of the salary schedule paid by someone else (trades)
    fv_continuous: Optional[float] = None         # price this one FV (single point, no outcome distribution)
    stat_war: Optional[float] = None              # replaces the stat-history peak WAR
    career_pa: Optional[int] = None               # replaces career MLB PA (stat confidence)
    career_ip: Optional[float] = None             # replaces career MLB IP (stat confidence)
    # Scenario: price as an established MLB player from ``stat_war`` — FV 0, level MLB, whole-player
    # aging (no per-facet split), no development pace, a single point (no outcome distribution).
    established: bool = False


@dataclass(frozen=True)
class ProspectRow:
    """One row of the ``prospect_fv`` view (stored evaluation of a prospect)."""

    player_id: int
    eval_date: str
    fv: Optional[int]
    fv_str: Optional[str]
    level: str
    bucket: str
    prospect_surplus: Optional[int]
    risk: Optional[str]
    fv_continuous: Optional[float]
    fv_if_works: Optional[float]
    bust_pct: Optional[float]
    star_pct: Optional[float]


@dataclass(frozen=True)
class SurplusRow:
    """One row of the ``player_surplus`` view (stored evaluation of an MLB player)."""

    player_id: int
    eval_date: str
    name: str
    bucket: str
    age: int
    ovr: Optional[int]               # the composite
    fv: Optional[int]
    fv_str: Optional[str]
    surplus: Optional[int]
    surplus_yr1: Optional[int]
    level: str
    team_id: Optional[int]
    parent_team_id: Optional[int]
