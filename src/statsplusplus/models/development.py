"""Typed results of the development-rate measurement (ratings_history, per league).

Built by ``statsplusplus.data.development_rates`` from the pure pieces in
``statsplusplus.evaluation.development``; serialized to ``config/development_rates.json`` and
loaded through ``EvaluationContext.development_rates``. Nothing in the FV / surplus path reads
the rates yet (Phase 3 swaps them in); Phase 2 adds the per-season rates, the common prior and
the per-league blend.

Units: a *share* is a rating change divided by the player's gap at the start of the
cycle (potential minus current, in the player type's unit: batting-tool wOBA for
hitters, 20-80 points for pitchers). Rates are per year.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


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
class SeasonAgeRates:
    """One age's rates in one season (the observations of every usable cycle that holds that season)."""

    age: int
    n_obs: int
    n_players: int
    growth: float               # trimmed mean per year, share of gap
    revision: float
    growth_q: dict[str, float]  # quantiles (P05 ... P95) of the per-observation annual share
    revision_q: dict[str, float]


@dataclass(frozen=True)
class SeasonRates:
    """Rates of one season. Overlapping cycles that hold the same season (vMLB: two) count once."""

    season: int                 # the season whose games fall inside the cycles
    cycles: tuple[tuple[str, str], ...]
    n_obs: int
    ages: dict[int, SeasonAgeRates]


@dataclass(frozen=True)
class ToolRates:
    """Rates of one pitcher rating (stuff, movement, HRA or control) measured on its own gap (rates version 6).

    Same cycles, exclusions, released-as-stalled rule, noise correction and trim as the unit rates; a share is a
    change divided by the rating's own gap (potential minus current of that rating).
    """

    tool: str                          # "stuff" | "movement" | "hra" | "control"
    status: str                        # "learned" | "absent" (the league has no such rating)
    n_obs: int
    noise: NoiseModel
    ages: dict[int, AgeRates]          # pooled over the league's usable cycles (report)
    seasons: tuple[SeasonRates, ...]   # per season (the unit of evidence for the prior and the blend)
    marginals: tuple[ToolMarginal, ...] = ()   # per season, age band (7) and age with enough players (8)


@dataclass(frozen=True)
class ToolMarginal:
    """Empirical marginal of one tool's growth and revision shares in one season and age band (rates version 7), or one
    age of the band (``age`` set; rates version 8, only where the age has at least the per-age minimum of players).

    ``growth`` / ``revision`` are ``n`` evenly spaced values (cumulative weight ``(i + 0.5) / n``) of the annual shares of the
    full per-tool population of the band or age (the population of the stored per-tool rates: top 1 % of gainers per age
    trimmed), weighted by each observation's gap, so their mean is the band's (age's) gap-weighted rate.
    """

    season: int
    band: str
    n_obs: int
    growth: tuple[float, ...]
    revision: tuple[float, ...]
    age: Optional[int] = None          # None: the band's marginal


@dataclass(frozen=True)
class JointSeason:
    """Joint (stuff, movement, control) player-year sample of one season and age band."""

    season: int
    n_obs: int                         # player-years with all three tools' gaps at least the minimum
    points: tuple[tuple[float, ...], ...]   # (g_S, r_S, g_M, r_M, g_C, r_C): annual shares of each tool's own gap


@dataclass(frozen=True)
class JointBand:
    """The joint sample of one age band for one definition of the movement tool.

    Drawing a whole row keeps the correlation between the tools' growth and revision (decision P3). ``corr_*`` is
    the correlation over every player-year of the band (the target the drawn paths must reproduce, V-D2).
    """

    band: str                          # "17-19"
    movement_tool: str                 # "hra" | "movement"
    n_obs: int
    n_players: int
    corr_growth: dict[str, float]      # "stuff-movement", "stuff-control", "movement-control"
    corr_revision: dict[str, float]
    seasons: tuple[JointSeason, ...]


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
    seasons: tuple[SeasonRates, ...] = field(default_factory=tuple)   # Phase 2: per-season rates (S = len)
    tools: dict[str, ToolRates] = field(default_factory=dict)         # pitchers only: per-tool rates (rates version 6)
    joint: tuple[JointBand, ...] = field(default_factory=tuple)       # pitchers only: joint player-year samples
    performance: tuple["PerfSeason", ...] = field(default_factory=tuple)  # pitchers only: modifier fits (rates version 9)
    pitches: dict[str, Any] = field(default_factory=dict)             # pitchers only: pitch rows (``data.pitch_development``; display only)
    hitter_tools: dict[str, Any] = field(default_factory=dict)        # hitters only: per-tool split (rates version 10; display only)


@dataclass(frozen=True)
class PerfSeason:
    """One season's fit of the pitcher performance modifier (pitcher-evaluation step 6): next-cycle growth and revision
    (shares of the mean gap of the three tools, per year) on the FIP residual, with age, gap, current rating and
    young-for-level as controls. ``season`` is the stats season; the cycle is the one that follows it."""

    season: int
    start: str
    end: str
    n: int
    beta_growth: float
    se_growth: float
    beta_revision: float
    se_revision: float
    resid_sd: float


@dataclass(frozen=True)
class Regime:
    """The league's development regime: the experimental OOTP development settings as entered.

    Settings are markers, never multipliers (D2). A change from one filled-in set to a different one
    restarts the learned history at ``since`` (the game date of the change); first entry or clearing
    is an annotation only.
    """

    settings: dict[str, Any]         # non-empty experimental values keyed by setting name
    since: Optional[str] = None      # cycles that start before this date are not used; None = from the start


@dataclass(frozen=True)
class DevelopmentRates:
    rates_version: int
    game_date: Optional[str]
    hitters: Optional[TypeRates]
    pitchers: Optional[TypeRates]
    regime: Regime = field(default_factory=lambda: Regime({}))
    blend: dict[str, "LeagueRates"] = field(default_factory=dict)   # kind -> the league's blended rates, as of this update
    warnings: tuple[str, ...] = field(default_factory=tuple)


# ---------------------------------------------------------------------------
# Common prior and per-league blend (Phase 2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PooledAge:
    """One age's rates pooled over seasons, every season weighted equally."""

    age: int
    growth: float
    revision: float
    growth_q: dict[str, float]      # weighted mean of the seasons' quantile values (an approximation)
    revision_q: dict[str, float]
    n_seasons: int
    n_obs: int
    n_players: int


@dataclass(frozen=True)
class AgeSpread:
    """Between-season standard deviation of the yearly mean rates in an age band (pooled over ages and leagues)."""

    band: str                       # "17-19"
    growth_sd: float
    revision_sd: float
    dof: int                        # sum over leagues and ages of (seasons - 1); 0 means no estimate


@dataclass(frozen=True)
class BlendedAge:
    age: int
    growth: float
    revision: float
    growth_q: dict[str, float]
    revision_q: dict[str, float]
    source: str                     # "prior" (no or too little own evidence at this age) | "blend"
    w: float                        # weight on the league's own observed rates at this age
    n_players: int                  # distinct-player observations of the league's own evidence


@dataclass(frozen=True)
class PitcherToolRates:
    """The pitcher rates a league runs on, by tool, with the blended joint samples of each age band (step 2).

    ``tools`` has the keys ``stuff``, ``movement`` (the league's own movement tool: ``movement_tool`` names which rating
    it is) and ``control``. ``joint[band]`` holds equal-weight rows ``(g_S, r_S, g_M, r_M, g_C, r_C)``; ``joint_source``
    says whether a band's rows come from the blend, the prior alone or the league alone.
    """

    movement_tool: str                  # "hra" | "movement"
    status: str                         # "blended" | "prior_only"
    tools: dict[str, "LeagueRates"]
    joint: dict[str, tuple[tuple[float, ...], ...]]       # rows mapped onto the blended per-tool marginals (what paths draw)
    joint_source: dict[str, str]
    notes: tuple[str, ...] = field(default_factory=tuple)
    joint_raw: dict[str, tuple[tuple[float, ...], ...]] = field(default_factory=dict)   # the blended rows before the mapping
    mapping_fallbacks: dict[str, int] = field(default_factory=dict)   # band -> coordinates left unmapped (no stored marginal)
    marginals: dict[str, tuple[tuple[float, ...], ...]] = field(default_factory=dict)   # band -> per coordinate, the blended marginal
    repaired: dict[str, bool] = field(default_factory=dict)          # band -> values re-paired (Pearson missed the target by > .05)
    # Rates version 8: the band's rows given each age's own blended marginal (an age with too few players uses the band's).
    joint_age: dict[int, tuple[tuple[float, ...], ...]] = field(default_factory=dict)   # age -> mapped rows (what paths draw)
    marginals_age: dict[int, tuple[tuple[float, ...], ...]] = field(default_factory=dict)
    repaired_age: dict[int, bool] = field(default_factory=dict)
    age_source: dict[int, str] = field(default_factory=dict)        # age -> "age" (own marginals at that age) | "band"


@dataclass(frozen=True)
class LeagueRates:
    """The rates a league runs on: the common prior blended with its own observed seasons (``w = S / (S + S0)``)."""

    kind: str                       # "hitter" | "pitcher"
    status: str                     # "blended" | "prior_only"
    seasons: int                    # S: distinct seasons of usable cycles
    w: float
    prior_version: int
    ages: dict[int, BlendedAge]
    spread: tuple[AgeSpread, ...]   # from the prior, never from the player bootstrap
    flags: tuple[str, ...] = field(default_factory=tuple)    # season breaks and similar (flag only, no automatic action)
    notes: tuple[str, ...] = field(default_factory=tuple)
