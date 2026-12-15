"""Outcome-distribution models: the pitcher/hitter ``EmpiricalOutcomeDist`` (weighted peak-WAR points from the development
paths, built by ``statsplusplus.evaluation.outcome_dist`` / ``pitcher_dist``), the league context it needs and the stored view."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from functools import cached_property
from itertools import accumulate
from typing import Any, Optional


@dataclass(frozen=True)
class OutcomeContext:
    """League inputs of the hitter outcome distribution (loaded per league)."""

    prior: dict[str, Any]     # ModelWeights.outcome_prior
    comp_mapping: dict[str, Any]  # tool_weights.json run_space.comp_mapping
    run_anchor: dict[str, float]  # tool_weights.json run_space.anchor
    hitter_paths: Any             # the league's hitter development path tables (``service.hitter_path_tables``)
    war_floor: Optional[float]    # run_anchor["sat_bot"]: WAR at FV 20


@dataclass(frozen=True)
class EmpiricalOutcomeDist:
    """Peak-WAR distribution of a prospect: weighted points from the development paths.

    Peak-WAR distribution of a prospect (hitter or pitcher). Consumers read ``mean_war``, ``p_at_least``, ``quantile``, ``points``, the
    FV-ladder thresholds and the probabilities built on them: surplus pricing and the odds adapters all take this one class.
    ``values`` are the paths' season WAR after both tails are bent, ascending; ``weights`` sum to 1. There is no stall
    mass: a bust is a path that ends near the floor. ``floor_war`` / ``ceiling_war`` are the WAR of the current and the
    potential ratings (never stat-affected).
    """

    floor_war: float
    ceiling_war: float
    values: tuple[float, ...]
    weights: tuple[float, ...]
    war_contributor: float    # FV-40 WAR
    war_regular: float        # FV-50 WAR
    war_star: float           # FV-60 WAR

    @property
    def is_point_mass(self) -> bool:
        return not self.values or self.values[0] == self.values[-1]

    @property
    def mean_war(self) -> float:
        return sum(w * v for w, v in zip(self.weights, self.values))

    def mean_war_floored(self, floor: float = 0.0) -> float:
        """Expected value of max(peak WAR, ``floor``): the mean the FV grades."""
        return sum(w * max(v, floor) for w, v in zip(self.weights, self.values))

    def p_at_least(self, war: float) -> float:
        """P(peak WAR >= ``war``). Monotone non-increasing in ``war``. ``values`` are ascending, so the tail starts at the
        first value >= ``war`` (bisect); summed in the same order as before, so the result is unchanged."""
        return sum(self.weights[bisect_left(self.values, war):])

    @cached_property
    def _cumulative(self) -> Optional[tuple[float, ...]]:
        """The running sums of ``weights`` in order (the same additions ``quantile`` made one by one), or None when a
        negative weight makes them non-monotone (``quantile`` then scans)."""
        out = tuple(accumulate(self.weights, initial=0.0))[1:]       # the same additions, in the same order, in C
        return out if all(w >= 0.0 for w in self.weights) else None

    def quantile(self, q: float) -> float:
        """Peak WAR at cumulative probability ``q`` (clamped to [0, 1]): the first value whose running weight reaches
        ``q``. Bisects the running sums (fv_calc reads about 40 quantiles per pitcher prospect; finalization STATUS 4c)."""
        q = min(1.0, max(0.0, q))
        cum = self._cumulative
        if cum is not None:
            i = bisect_left(cum, q - 1e-12)
            return self.values[i] if i < len(cum) else self.values[-1]
        acc = 0.0
        for w, v in zip(self.weights, self.values):
            acc += w
            if acc >= q - 1e-12:
                return v
        return self.values[-1]

    @property
    def nonbust_median_war(self) -> float:
        """Median of the outcomes at or above the FV-40 WAR ("if it works", design.md R1); the floor if none reach it."""
        sel = [(w, v) for w, v in zip(self.weights, self.values) if v >= self.war_contributor]
        if not sel:
            return self.floor_war
        half, acc = sum(w for w, _ in sel) / 2.0, 0.0
        for w, v in sel:
            acc += w
            if acc >= half - 1e-12:
                return v
        return sel[-1][1]

    @property
    def contributor_prob(self) -> float:
        return self.p_at_least(self.war_contributor)

    @property
    def bust_prob(self) -> float:
        return 1.0 - self.contributor_prob

    @property
    def regular_prob(self) -> float:
        return self.p_at_least(self.war_regular)

    @property
    def star_prob(self) -> float:
        return self.p_at_least(self.war_star)

    def points(self, n: int) -> list[tuple[float, float]]:
        """``n`` equal-weight mid-quantile points ``(weight, war)``; weights sum to 1 (a point mass is one point)."""
        if self.is_point_mass:
            return [(1.0, self.values[0] if self.values else self.floor_war)]
        return [(1.0 / n, self.quantile((k + 0.5) / n)) for k in range(n)]


# Grade buckets of the FV outcome chart (finalization §5d / §5m): Bust (peak below the FV-40 role), then one bucket per
# ladder grade; "65+" holds everything at or above the 60/65 midpoint.
OUTCOME_BUCKETS: tuple[str, ...] = ("Bust", "40", "45", "50", "55", "60", "65+")


@dataclass(frozen=True)
class OutcomeView:
    """What the player page and the list chips show of one stored outcome distribution, computed once by the batch.

    ``probs`` are the seven ``OUTCOME_BUCKETS`` probabilities (sum 1); ``run_first`` / ``run_last`` index the smallest run
    of adjacent buckets holding at least half (tie: the run containing ``most_likely``, then the larger share) and
    ``run_share`` its probability; ``most_likely`` indexes the tallest bucket. ``p25_war`` / ``p75_war`` are the Career
    Outcome panel's middle half, ``p90_war`` the 90th-percentile peak WAR and ``upside`` its ladder grade (the stored
    Upside, floored at FV). ``panel`` is the Career Outcome panel payload (``outcomes.hitter_outcome_probs`` without the
    position-average marker, which the page adds from the league context)."""

    probs: tuple[float, ...]
    run_first: int
    run_last: int
    run_share: float
    most_likely: int
    p25_war: float
    p75_war: float
    p90_war: float
    upside: float
    panel: dict[str, Any]
    # The projection views of the player page (``evaluation.outcome_detail``: per-age bands, peak composite, gap-closure
    # shares and survival curves, per-tool progress for pitchers), or None (no replay, or a row stored before §6z).
    detail: Optional[dict[str, Any]] = None
