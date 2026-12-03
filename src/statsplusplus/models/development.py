"""Typed results of the development-rate measurement (ratings_history, per league).

Built by ``statsplusplus.data.development_rates`` from the pure pieces in
``statsplusplus.evaluation.development``; serialized to ``config/development_rates.json``.
Report-only in Phase 1: nothing in the evaluation reads these yet.

Units: a *share* is a rating change divided by the player's gap at the start of the
cycle (potential minus current, in the player type's unit: batting-tool wOBA for
hitters, 20-80 points for pitchers). Rates are per year.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class DevObs:
    """One player over one measurement cycle (cycles holding an engine switch are never measured)."""

    pid: int
    age: int            # age at the start of the cycle
    gap: float          # potential - current at the start (> 0)
    grow: float         # change in current over the cycle, after scouting-noise correction
    cut: float          # change in potential over the cycle (negative = cut)
    years: float        # cycle length in years
    cycle: int          # index of the cycle this observation came from
    released: bool = False   # absent at the end of the cycle; carried as stalled at his last snapshot


@dataclass(frozen=True)
class MeasureSpec:
    """Switches of the measurement. The defaults are the D3 method; ``legacy`` is the Session 117 research method."""

    exclude_unobservable: bool = True   # drop cycles with an engine switch or a snapshot gap too long to check for one
    frame: bool = False           # subtract an MLB-regular median change (diagnostic only; off by default)
    frame_min_age: Optional[int] = None   # frame regulars aged at least / at most this at cycle start
    frame_max_age: Optional[int] = None
    keep_released: bool = True    # released players stay in as stalled (R-C1)
    noise: bool = True            # scouting-noise mean correction and spread floor (R-I1)
    trim_top: float = 0.01        # top share of gainers per age dropped from means
    min_age: int = 17
    max_age: int = 26
    min_n: int = 20               # observations needed for an age to get a rate
    annualize_quantiles: bool = True
    closure_last_age: int = 26    # last age whose rates are chained (closure is "by 27")

    @staticmethod
    def legacy() -> "MeasureSpec":
        """Session 117 research method: no cycle exclusions, no frame, released dropped, no noise, no trim, ages 17-25."""
        return MeasureSpec(exclude_unobservable=False, frame=False, keep_released=False, noise=False, trim_top=0.0,
                           max_age=25, annualize_quantiles=False, closure_last_age=25)


@dataclass(frozen=True)
class JointBin:
    """Potential revision among players whose growth fell in one bin (joint pairing of growth and revision)."""

    label: str                   # "stall" | "slow" | "fast"
    share_of_obs: float
    mean_revision: float         # mean annual revision share (negative = cut)
    revision_q: dict[str, float]  # P10 / P50 / P90


@dataclass(frozen=True)
class AgeRates:
    age: int
    n_obs: int
    n_players: int
    n_released: int
    n_trimmed: int
    growth: float                # trimmed mean growth per year, share of gap
    revision: float              # trimmed mean potential change per year, share of gap
    growth_lo: Optional[float]   # bootstrap 5th percentile
    growth_hi: Optional[float]
    revision_lo: Optional[float]
    revision_hi: Optional[float]
    growth_q: dict[str, float]   # quantiles of the per-observation share (P05 ... P95)
    revision_q: dict[str, float]
    growth_q_floor: dict[str, float]   # growth_q with the scouting-noise floor removed from the spread
    no_prog: float               # share with growth <= 0.02
    cut25: float                 # share whose potential fell by >= 25% of the gap in the window
    raise25: float               # share whose potential rose by >= 25% of the gap in the window
    joint: tuple[JointBin, ...]


@dataclass(frozen=True)
class ClosureRange:
    """Effective share of the gap closed by the end age, chaining the per-age rates (stall included)."""

    start_age: int
    with_cuts: float
    with_cuts_lo: Optional[float]
    with_cuts_hi: Optional[float]
    growth_only: float
    growth_only_lo: Optional[float]
    growth_only_hi: Optional[float]


@dataclass(frozen=True)
class NoiseModel:
    """Scouting-noise estimate from adjacent snapshot pairs with ~zero development (R-I1)."""

    edges: tuple[float, ...]            # gap band upper edges (unit of the player type)
    growth_share: tuple[float, ...]     # mean change in current as a share of the gap, per band
    revision_share: tuple[float, ...]   # same for potential (diagnostic, not applied)
    n_per_band: tuple[int, ...]
    growth_sd: float                    # sd of the per-observation share over those pairs
    revision_sd: float
    pairs: tuple[str, ...]              # "d0 -> d1" pairs used

    @staticmethod
    def none() -> "NoiseModel":
        return NoiseModel((), (), (), (), 0.0, 0.0, ())


@dataclass(frozen=True)
class SwitchInfo:
    """A league-wide rescale of the ratings between two snapshots (an OOTP engine switch), not development."""

    start: str
    end: str
    days: int
    shifts: dict[str, float]     # median change per rating group and side ("stuff_current", "hitting_potential", ...)
    unit_current: float          # median change of the player type's current unit (wOBA or points)
    unit_potential: float


@dataclass(frozen=True)
class ExcludedCycle:
    start: str
    end: str
    reason: str


@dataclass(frozen=True)
class CycleInfo:
    start: str
    end: str
    years: float
    closure: dict[int, float]   # effective closure by 27 (with cuts) of this cycle alone, every start age with a rate
    peak_frame_current: float   # diagnostic: median change of peak-age regulars over the cycle (unit of the type)
    peak_frame_potential: float
    n_peak_regulars: int
    n_obs: int
    n_released: int


@dataclass(frozen=True)
class ReversalRow:
    """Window-2 behaviour of players grouped by their window-1 potential change (design section 2.7)."""

    band: str
    n: int
    window1_revision: float     # mean share of the starting gap, window 1
    window2_revision: float     # window-2 potential change per year / starting gap (ratio of sums)
    window2_growth: float


@dataclass(frozen=True)
class TypeRates:
    """Development rates of one player type (hitter or pitcher) in one league."""

    unit: str                          # "bat_woba" | "pitch_points"
    min_gap: float
    years: float                       # union of the cycles' spans, in years
    status: str                        # "learned" | "no_usable_cycle" | "no_history"
    status_reason: str                 # why a league has no learned rates (it then runs on the common prior, R-E3)
    cycle_rule: str                    # "quiet_period" | "anniversary_fallback" | "explicit"
    cycles: tuple[CycleInfo, ...]
    excluded_cycles: tuple[ExcludedCycle, ...]     # cycles dropped as unmeasurable, with the reason
    switches: tuple[SwitchInfo, ...]
    noise: NoiseModel
    ages: dict[int, AgeRates]
    closure: tuple[ClosureRange, ...]
    reversal: tuple[ReversalRow, ...]
    reversal_baseline: float           # all-player window-2 potential change per year, share of gap
    n_boot: int
    notes: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class DevelopmentRates:
    rates_version: int
    game_date: Optional[str]
    hitters: Optional[TypeRates]
    pitchers: Optional[TypeRates]
