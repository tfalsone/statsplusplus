"""Peak-WAR outcome distribution model.

A player's peak WAR is ``floor_war + F * (ceiling_war - floor_war)`` where F is the
realized share of the development gap: a point mass at 0 (the player stalls at the
floor) with probability ``bust_mass``, otherwise Beta(mean ``closure_mean``,
concentration ``kappa``). Built by ``statsplusplus.evaluation.outcome_dist``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from statsplusplus.utils.beta import beta_cdf, beta_ppf


@dataclass(frozen=True)
class OutcomeDist:
    """Distribution of a hitter's peak WAR per season.

    The ``war_*`` thresholds are the FV-ladder WARs for FV 40 / 50 / 60 and are
    supplied by the builder (read from the ladder constants, never hard-coded
    here). Contributor = FV 40+, Regular = FV 50+, Star = FV 60+, and Bust is
    peaking below the FV-40 WAR.
    """

    floor_war: float          # WAR of the pure tool grade (owned ability)
    ceiling_war: float        # WAR of the true ceiling; == floor_war for a point mass
    bust_mass: float          # probability the player stalls exactly at the floor
    closure_mean: float       # Beta mean of the realized gap share (non-bust)
    kappa: float              # Beta concentration of the realized gap share
    war_contributor: float    # FV-40 WAR
    war_regular: float        # FV-50 WAR
    war_star: float           # FV-60 WAR

    @property
    def _span(self) -> float:
        return self.ceiling_war - self.floor_war

    @property
    def _ab(self) -> tuple[float, float]:
        return self.closure_mean * self.kappa, (1.0 - self.closure_mean) * self.kappa

    @property
    def is_point_mass(self) -> bool:
        """True when the player has no development gap to realize."""
        return self._span <= 0.0

    @property
    def mean_war(self) -> float:
        """Expected peak WAR (the bust mass sits at the floor)."""
        if self.is_point_mass:
            return self.floor_war
        return self.floor_war + self._span * (1.0 - self.bust_mass) * self.closure_mean

    def p_at_least(self, war: float) -> float:
        """P(peak WAR >= ``war``). Monotone non-increasing in ``war``."""
        if war <= self.floor_war:
            return 1.0
        if self.is_point_mass or war > self.ceiling_war:
            return 0.0
        a, b = self._ab
        frac = (war - self.floor_war) / self._span
        return (1.0 - self.bust_mass) * (1.0 - beta_cdf(frac, a, b))

    def quantile(self, q: float) -> float:
        """Peak WAR at cumulative probability ``q`` (clamped to [0, 1])."""
        q = min(1.0, max(0.0, q))
        if self.is_point_mass or q <= self.bust_mass:
            return self.floor_war
        a, b = self._ab
        frac = beta_ppf((q - self.bust_mass) / (1.0 - self.bust_mass), a, b)
        return self.floor_war + self._span * frac

    @property
    def nonbust_median_war(self) -> float:
        """Median peak WAR given the player does not stall at the floor."""
        if self.is_point_mass:
            return self.floor_war
        a, b = self._ab
        return self.floor_war + self._span * beta_ppf(0.5, a, b)

    @property
    def contributor_prob(self) -> float:
        """P(peak >= FV-40 WAR)."""
        return self.p_at_least(self.war_contributor)

    @property
    def bust_prob(self) -> float:
        """P(peak < FV-40 WAR): never becomes a big-league part-timer."""
        return 1.0 - self.contributor_prob

    @property
    def regular_prob(self) -> float:
        """P(peak >= FV-50 WAR)."""
        return self.p_at_least(self.war_regular)

    @property
    def star_prob(self) -> float:
        """P(peak >= FV-60 WAR)."""
        return self.p_at_least(self.war_star)

    def points(self, n: int) -> list[tuple[float, float]]:
        """Discretize into ``(weight, war)`` pairs whose weights sum to 1.

        The bust mass (if any) is one point at the floor, then ``n`` equal-weight
        mid-quantiles of the non-bust Beta part. A point mass is a single point.
        """
        if self.is_point_mass:
            return [(1.0, self.floor_war)]
        a, b = self._ab
        pts: list[tuple[float, float]] = []
        if self.bust_mass > 0.0:
            pts.append((self.bust_mass, self.floor_war))
        w = (1.0 - self.bust_mass) / n
        for k in range(n):
            frac = beta_ppf((k + 0.5) / n, a, b)
            pts.append((w, self.floor_war + self._span * frac))
        return pts


@dataclass(frozen=True)
class OutcomeContext:
    """League inputs of the hitter outcome distribution (loaded per league)."""

    prior: dict[str, Any]     # ModelWeights.outcome_prior
    comp_mapping: dict[str, Any]  # tool_weights.json run_space.comp_mapping
    run_anchor: dict[str, float]  # tool_weights.json run_space.anchor
    closure: Optional[dict[int, float]]   # league effective closure by 27 per age (development rates); None = prior
    war_floor: Optional[float]    # run_anchor["sat_bot"]: WAR at FV 20
