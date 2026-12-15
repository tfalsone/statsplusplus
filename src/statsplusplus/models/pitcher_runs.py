"""Typed results and inputs of the pitcher run spine (``evaluation.pitcher_runs``).

``PitcherSeason`` is one MLB pitcher-season: his 20-80 ratings at the end-of-season snapshot and the
season's summed MLB stats. ``PitcherRunSpace`` is what ``calibrate`` writes to ``tool_weights.json`` under
``pitcher_run_space``: the per-league rate fits, the league constants, the WAR map, IP volume per role and the
saturation anchors per role. Design: ``.kiro/specs/pitcher-evaluation/design.md`` section 4.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class PitcherSeason:
    """One MLB pitcher-season (ratings on the 20-80 scale, stats summed over stints)."""

    pid: int
    season: int
    sp: bool                      # usage role: GS >= 50 % of G
    stuff: float
    movement: float               # the league's movement tool (HRA when the league has it)
    control: float
    pbabip: Optional[float]       # None when the league has no PBABIP rating
    stamina: Optional[float]
    bf: float
    ip: float
    k: float
    bb: float
    hbp: float
    hr: float
    hits: float                   # hits allowed, home runs included
    ab: float
    sf: float
    runs: float
    gs: float
    g: float
    war: float                    # app pitcher WAR of the season: mean of war and ra9war

    @property
    def bip(self) -> float:
        """Balls in play: AB - K - HR + SF."""
        return self.ab - self.k - self.hr + self.sf


@dataclass(frozen=True)
class TermFit:
    """One retained term of a rate fit."""

    feature: str                  # "stuff" | "movement" | "control" | "pbabip"
    coef: float                   # change of the rate (a share, not percent) per rating point
    se: float
    t: float
    season_coefs: tuple[float, ...]   # the same slope fitted on each season alone (sign check)


@dataclass(frozen=True)
class RateFit:
    """``rate = intercept + sum(coef * rating)`` with the sign / |t| rule applied to every candidate term."""

    target: str                   # "K" | "BB" | "HR" | "BABIP"
    intercept: float
    terms: tuple[TermFit, ...]
    dropped: tuple[str, ...]      # candidate terms that failed the rule
    n: int
    r2: float
    means: dict[str, float]       # weighted mean rating of each retained term (a missing rating counts as the mean)


@dataclass(frozen=True)
class RoleIP:
    """Innings volume of one role: league mean and the measured slope on current stamina."""

    mean_ip: float
    stamina_slope: float          # IP per stamina point (shrunk toward the pooled value)
    stamina_slope_se: float
    mean_stamina: float
    n: int


@dataclass(frozen=True)
class Saturation:
    """Anchors of ``facet_runs.saturate_war`` for one role (p02 / median / p98 of full-time WAR).

    ``sat_bot`` is the league's own p02; ``sat_bot_shrunk`` is the same shrunk toward the pooled value with weight
    ``sat_bot_w = n / (n + k)``. Both are kept so step 4 can report FV and surplus with each; ``anchor_of`` picks one.
    The ranges are bootstrap 5-95 % intervals over the role's full-time pitcher-seasons (None when the role fell back
    to the pooled prior).
    """

    sat_bot: float
    sat_mid: float
    sat_top: float
    n: int
    source: str                   # "league" | "prior"
    sat_bot_shrunk: float
    sat_bot_w: float
    sat_bot_pooled: float
    bot_range: Optional[tuple[float, float]] = None
    mid_range: Optional[tuple[float, float]] = None
    top_range: Optional[tuple[float, float]] = None


@dataclass(frozen=True)
class PitcherRunSpace:
    """The calibrated pitcher run spine of one league."""

    version: int
    movement_tool: str            # "hra" | "movement"
    has_pbabip: bool
    seasons: tuple[int, ...]      # league-seasons the fit rests on
    n_seasons_pitchers: int       # pitcher-seasons fitted
    rates: dict[str, RateFit]
    hbp_rate: float               # HBP / BF, a league constant
    bf_per_ip: float              # x9
    bip_per_ip: float             # q
    babip_lg: float
    rho: float                    # runs per hit on a ball in play (shrunk)
    rho_se: float
    xruns_mean: float             # league mean of the raw predicted runs per 9, subtracted in xruns9
    beta: float                   # WAR per 9 IP per run per 9 (positive; war9 = c - beta * xruns9 + delta * SP)
    beta_se: float
    delta_sp: float
    delta_sp_se: float
    intercept: float              # c
    ip: dict[str, RoleIP]
    sat: dict[str, Saturation]
    notes: tuple[str, ...] = field(default_factory=tuple)
    pooled: bool = False          # no season matched a ratings snapshot: pooled slopes, league re-centred on current ratings


@dataclass(frozen=True)
class PitcherWarPath:
    """An established pitcher's spine WAR by age (pitcher evaluation step 7): ``now`` at his current ratings, ``by_age``
    with each tool's gap closed by the league's per-tool rates up to that age, ``gap`` the mean potential - current gap
    of the three tools (20-80 points). Read by ``compute_player_value(pitcher_war=...)``."""

    start_age: int
    now: float
    gap: float
    by_age: dict[int, float]

    def at(self, age: float) -> float:
        """WAR at ``age`` (integer part; before the start age ``now``, past the table its last value)."""
        a = int(age)
        if a <= self.start_age or not self.by_age:
            return self.now
        return self.by_age.get(a, self.by_age[max(self.by_age)])
