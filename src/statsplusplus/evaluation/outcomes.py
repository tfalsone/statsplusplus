"""Career outcome probability distribution for prospects.

Pure computation — no DB access. Used by player page and prospect list
displays to show probability of reaching various WAR/season tiers.

Public API:
    hitter_outcome_probs(dist, bucket) -> dict   (hitters: adapter over the shared
        EmpiricalOutcomeDist, thresholds on the FV ladder: Contributor / Regular / Star, Bust)
    pitcher_outcome_probs(dist, bucket) -> dict  (pitchers: the same adapter over the stored
        development-path distribution)

The legacy 3-scenario engine (``career_outcome_probs``) was retired at pitcher evaluation step 8.
"""

from __future__ import annotations

from math import ceil
from typing import Any, Optional

from statsplusplus.models.outcome import EmpiricalOutcomeDist



def pitcher_outcome_probs(dist: Any, bucket: str, pos_avg_war: Optional[float] = None) -> dict[str, Any]:
    """Display payload for a pitcher prospect from his development-path distribution (``EmpiricalOutcomeDist``).

    The same shape and definitions as ``hitter_outcome_probs`` (design §8): Bust = P(peak < FV-40 WAR), Star =
    P(peak >= FV-60 WAR) on the one absolute ladder, for starters and relievers alike (a reliever's Bust % is against the
    absolute WAR floor, not the role).
    """
    return hitter_outcome_probs(dist, bucket, pos_avg_war)


def hitter_outcome_probs(dist: EmpiricalOutcomeDist, bucket: str, pos_avg_war: Optional[float] = None) -> dict[str, Any]:
    """Display payload for a hitter prospect from the shared outcome distribution.

    Templates read:
    ``tiers`` (cumulative P(peak WAR >= x) on a 0.125 grid), ``thresholds``
    (Contributor / Regular / Star on the FV ladder), ``confidence``,
    ``likely_range`` (middle 50%), ``pos_avg_war``, ``bucket``. ``bust`` is the
    probability of peaking below the FV-40 role.

    Confidence is 1 minus the 10th-90th percentile spread over 6 WAR, so the
    meter narrows exactly when the bars do (a point mass reads 100%).
    """
    lo, hi = dist.quantile(0.25), dist.quantile(0.75)
    top = max(dist.ceiling_war, dist.quantile(1.0))   # the talent residual (STATUS 5f) can reach past the ceiling's WAR
    max_war = max(5.0, 0.125 * ceil(top / 0.125))
    tiers: list[dict[str, Any]] = []
    for k in range(1, int(round(max_war / 0.125)) + 1):
        w = round(k * 0.125, 3)
        label = ("Contributor" if w <= dist.war_contributor else
                 "Regular" if w <= dist.war_regular else
                 "Star" if w <= dist.war_star else "")
        zone = "mid" if lo - 1e-9 <= w <= hi + 1e-9 else "tail"
        tiers.append({"war": w, "prob": round(dist.p_at_least(w), 3), "label": label, "zone": zone})
    spread = dist.quantile(0.9) - dist.quantile(0.1)
    return {
        "tiers": tiers,
        "thresholds": {
            "Contributor": round(dist.contributor_prob, 3),
            "Regular": round(dist.regular_prob, 3),
            "Star": round(dist.star_prob, 3),
        },
        "bust": round(dist.bust_prob, 3),
        # Display only: the ceiling cannot reach the FV-60 WAR (the upside tail is not modeled),
        # so a Star percentage would read as a real zero. Stored star_pct is unchanged.
        "star_capped": top < dist.war_star,
        "confidence": round(min(1.0, max(0.05, 1.0 - spread / 6.0)), 2),
        "likely_range": (round(lo, 1) + 0.0, round(hi, 1) + 0.0),   # + 0.0 turns -0.0 into 0.0
        # The position-average marker: the chain WAR of an average (52) player at the position, from the caller
        # (``service.position_average_war``); None draws no marker.
        "pos_avg_war": round(pos_avg_war, 1) if pos_avg_war is not None else None,
        "bucket": bucket,
    }
