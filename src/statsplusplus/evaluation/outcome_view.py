"""The FV outcome chart and chip from one outcome distribution (finalization §5d / §5m). Pure: no I/O, no DB.

Buckets on the documented FV ladder (``FV_TO_PEAK_WAR_DEFAULT``): Bust is a peak below the FV-40 WAR (the stored
Bust %), the 40 bucket starts at the FV-40 WAR itself, and every later edge is the midpoint between two ladder WARs;
"65+" holds the rest. The ladder is the same for every position and for pitchers (the 40+ ladder does not read the
league's WAR floor). Probabilities come from the full distribution (``p_at_least``), never from stored points.
"""

from __future__ import annotations

from typing import Any, Optional

from statsplusplus.evaluation.constants import FV_IF_WORKS_QUANTILE, FV_TO_PEAK_WAR_DEFAULT as L
from statsplusplus.models.outcome import OUTCOME_BUCKETS, OutcomeView


def bucket_edges() -> tuple[float, ...]:
    """Lower peak-WAR edge of buckets 40, 45, 50, 55, 60 and 65+ (Bust has no lower edge)."""
    return (L[40], *((L[a] + L[b]) / 2.0 for a, b in ((40, 45), (45, 50), (50, 55), (55, 60), (60, 65))))


def bucket_probs(dist: Any) -> tuple[float, ...]:
    """The seven bucket probabilities of ``dist`` (sum 1): differences of ``p_at_least`` at the edges."""
    at = [1.0] + [dist.p_at_least(e) for e in bucket_edges()] + [0.0]
    return tuple(max(0.0, at[i] - at[i + 1]) for i in range(len(OUTCOME_BUCKETS)))


def bucket_of_war(war: float) -> int:
    """Index of the bucket a single peak WAR falls in (an established player's one bar, "current grade")."""
    return sum(1 for e in bucket_edges() if war >= e)


def most_likely(probs: tuple[float, ...]) -> int:
    """The tallest bucket (the first of equal ones)."""
    return max(range(len(probs)), key=lambda i: (probs[i], -i))


def likely_run(probs: tuple[float, ...]) -> tuple[int, int, float]:
    """The smallest run of adjacent buckets holding at least half ``(first, last, share)``. Ties among runs of the
    smallest length: the run containing the most likely bucket, then the larger share, then the lower grades."""
    top = most_likely(probs)
    n = len(probs)
    for length in range(1, n + 1):
        runs = [(i, i + length - 1, sum(probs[i:i + length])) for i in range(n - length + 1)]
        ok = [r for r in runs if r[2] >= 0.5 - 1e-12]
        if ok:
            return min(ok, key=lambda r: (not (r[0] <= top <= r[1]), -r[2], r[0]))
    return 0, n - 1, sum(probs)


def outcome_view(dist: Any, upside: float, panel: dict[str, Any]) -> OutcomeView:
    """The stored view of one distribution: bucket probabilities, the likely run, the most likely bucket, the panel's
    middle half (P25 / P75 peak WAR), P90 and the Upside grade (``upside``, the stored ``fv_if_works``)."""
    probs = bucket_probs(dist)
    first, last, share = likely_run(probs)
    return OutcomeView(probs=probs, run_first=first, run_last=last, run_share=share, most_likely=most_likely(probs),
                       p25_war=float(dist.quantile(0.25)), p75_war=float(dist.quantile(0.75)),
                       p90_war=float(dist.quantile(FV_IF_WORKS_QUANTILE)), upside=float(upside), panel=panel)


def run_label(view: Optional[OutcomeView]) -> Optional[str]:
    """The run as the chart labels it after "Half or more of his outcomes: ": "45-55 (62%)", one bucket "50 (71%)";
    None without a view."""
    if view is None:
        return None
    a, b = OUTCOME_BUCKETS[view.run_first], OUTCOME_BUCKETS[view.run_last]
    share = f"{round(100 * view.run_share)}%"
    return f"{a} ({share})" if view.run_first == view.run_last else f"{a}-{b} ({share})"
