"""The FV outcome chart and chip from one outcome distribution (finalization §5d / §5m). Pure: no I/O, no DB.

Buckets on the documented FV ladder (``FV_TO_PEAK_WAR_DEFAULT``): Bust is a peak below the FV-40 WAR (the stored
Bust %), the 40 bucket starts at the FV-40 WAR itself, and every later edge is the midpoint between two ladder WARs;
"65+" holds the rest. The ladder is the same for every position and for pitchers (the 40+ ladder does not read the
league's WAR floor). Probabilities come from the full distribution (``p_at_least``), never from stored points.
"""

from __future__ import annotations

import math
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


def outcome_view(dist: Any, upside: float, panel: dict[str, Any],
                 detail: Optional[dict[str, Any]] = None) -> OutcomeView:
    """The stored view of one distribution: bucket probabilities, the likely run, the most likely bucket, the panel's
    middle half (P25 / P75 peak WAR), P90 and the Upside grade (``upside``, the stored ``fv_if_works``), and the player
    page's projection views (``detail``, ``evaluation.outcome_detail``)."""
    probs = bucket_probs(dist)
    first, last, share = likely_run(probs)
    return OutcomeView(probs=probs, run_first=first, run_last=last, run_share=share, most_likely=most_likely(probs),
                       p25_war=float(dist.quantile(0.25)), p75_war=float(dist.quantile(0.75)),
                       p90_war=float(dist.quantile(FV_IF_WORKS_QUANTILE)), upside=float(upside), panel=panel,
                       detail=detail)


def run_label(view: Optional[OutcomeView]) -> Optional[str]:
    """The run as the chart labels it after "Half or more of his outcomes: ": "45-55 (62%)", one bucket "50 (71%)";
    None without a view."""
    if view is None:
        return None
    a, b = OUTCOME_BUCKETS[view.run_first], OUTCOME_BUCKETS[view.run_last]
    share = f"{round(100 * view.run_share)}%"
    return f"{a} ({share})" if view.run_first == view.run_last else f"{a}-{b} ({share})"


# ---------------------------------------------------------------------------
# Display payloads (player-page chart, list chip): plain values only, built from the stored view
# ---------------------------------------------------------------------------

def grade_position(grade: float) -> float:
    """Horizontal position (0-1) of a grade on the seven equal-width bucket columns, at the same edges as the buckets
    (Bust below 40; 40 spans 40-42.5; 45 / 50 / 55 / 60 span 5 grade points around their grade; 65+ from 62.5)."""
    g = float(grade)
    if g < 40.0:
        col, frac = 0, (g - 35.0) / 5.0
    elif g < 42.5:
        col, frac = 1, (g - 40.0) / 2.5
    elif g < 62.5:
        col = 2 + int((g - 42.5) // 5.0)
        frac = (g - (42.5 + 5.0 * (col - 2))) / 5.0
    else:
        col, frac = 6, (g - 62.5) / 7.5
    return (col + min(1.0, max(0.0, frac))) / len(OUTCOME_BUCKETS)


def _bars(probs: tuple[float, ...], first: int, last: int, top: int) -> list[dict[str, Any]]:
    return [{"label": OUTCOME_BUCKETS[i], "prob": p, "pct": round(100 * p),
             "kind": "bust" if i == 0 else ("run" if first <= i <= last else "other"),
             "most_likely": i == top}
            for i, p in enumerate(probs)]


def chart(view: OutcomeView, fv_continuous: float) -> dict[str, Any]:
    """The player page's FV outcome chart: seven bars (Bust red, the half-or-more run bright, the rest dim, the most
    likely bar labelled), the run label, and the FV diamond / Upside tick, both to the point."""
    return {"bars": _bars(view.probs, view.run_first, view.run_last, view.most_likely), "run": run_label(view),
            "fv": round(float(fv_continuous)), "fv_x": grade_position(fv_continuous),
            "upside": round(view.upside), "upside_x": grade_position(view.upside), "current": False}


def current_grade_chart(peak_war: float) -> dict[str, Any]:
    """An established player without a distribution: one bar at his stored peak WAR's grade, "current grade"."""
    i = bucket_of_war(float(peak_war))
    probs = tuple(1.0 if k == i else 0.0 for k in range(len(OUTCOME_BUCKETS)))
    bars = _bars(probs, i, i, i)
    for b in bars:
        b["most_likely"] = False
    return {"bars": bars, "run": None, "fv": None, "fv_x": None, "upside": None, "upside_x": None, "current": True,
            "current_label": OUTCOME_BUCKETS[i]}


def grade5(value: float) -> int:
    """A continuous grade on the app's 5-point scale, half up (52.5 reads 55, as the page script's ``Math.round``). The one
    copy: ``presentation.grade5``, ``service.grade5`` and ``player_views.g5`` use it."""
    return int(math.floor(float(value) / 5.0 + 0.5) * 5)


def chip(view: OutcomeView, fv_continuous: float, fv_grade: int) -> dict[str, Any]:
    """The list chip (chip C): the seven segments (bust / run / other) as widths, the run label, the FV marker and the
    Upside tick on the grade axis. FV is the stored grade and Upside follows its 5-point rounding. A segment is
    ``zero`` (drawn dim) when it holds nothing; the Bust segment also when its share prints as 0 % (below 0.5 %), so
    the red segment matches the printed Bust %."""
    return {"segments": [{"label": b["label"], "kind": b["kind"], "pct": b["pct"], "prob": b["prob"],
                          "zero": b["prob"] < 0.005 if b["kind"] == "bust" else b["prob"] <= 0}
                         for b in _bars(view.probs, view.run_first, view.run_last, view.most_likely)],
            "run": run_label(view), "fv_x": grade_position(fv_continuous), "upside_x": grade_position(view.upside),
            "fv": int(fv_grade), "upside": grade5(view.upside),
            "most_likely": OUTCOME_BUCKETS[view.most_likely] if view.most_likely > 0 else None}
