"""The stored FV outcome view (finalization §5m): seven bucket probabilities, the likely run, the most likely bucket,
P25 / P75 / P90 and Upside, computed once by the batch from the full distribution."""
from __future__ import annotations

import itertools
import pytest

from statsplusplus.evaluation.constants import FV_TO_PEAK_WAR_DEFAULT as L  # noqa: E402
from statsplusplus.evaluation.outcome_view import (bucket_edges, bucket_of_war, bucket_probs, likely_run,  # noqa: E402
                                                   most_likely, run_label)
from statsplusplus.models.outcome import OUTCOME_BUCKETS, EmpiricalOutcomeDist  # noqa: E402


def _dist(values, weights=None):
    vals = tuple(sorted(values))
    w = weights or tuple([1.0 / len(vals)] * len(vals))
    return EmpiricalOutcomeDist(vals[0], vals[-1], vals, w, L[40], L[50], L[60])


def test_edges_are_the_ladder_midpoints_with_fv_40_itself_the_lowest():
    assert bucket_edges() == (0.5, 0.85, 1.6, 2.45, 3.55, 4.85)
    assert [bucket_of_war(w) for w in (0.49, 0.5, 0.84, 1.0, 2.0, 3.0, 4.0, 6.0)] == [0, 1, 1, 2, 3, 4, 5, 6]


def test_probabilities_sum_to_one_and_bust_is_the_distributions_bust():
    d = _dist([-0.5, 0.2, 0.6, 1.0, 1.7, 2.5, 3.6, 5.0, 2.0, 1.2])
    p = bucket_probs(d)
    assert len(p) == len(OUTCOME_BUCKETS) and sum(p) == pytest.approx(1.0, abs=1e-12)
    assert p[0] == pytest.approx(d.bust_prob, abs=1e-12)


def test_a_point_distribution_is_one_bucket_at_100_percent():
    p = bucket_probs(_dist([2.0]))
    assert p == (0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0)
    first, last, share = likely_run(p)
    assert (first, last, share) == (3, 3, 1.0) and most_likely(p) == 3
    from statsplusplus.models.outcome import OutcomeView
    v = OutcomeView(p, first, last, share, 3, 2.0, 2.0, 2.0, 50.0, {})
    assert run_label(v) == "50 (100%)"


@pytest.mark.parametrize("probs", [
    (0.1, 0.1, 0.2, 0.3, 0.2, 0.1, 0.0), (0.05, 0.05, 0.4, 0.1, 0.4, 0.0, 0.0), (0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5),
    (0.0, 0.0, 0.0, 0.0, 0.0, 0.49, 0.51), (0.2, 0.2, 0.2, 0.2, 0.1, 0.05, 0.05), (1 / 7,) * 7,
])
def test_the_run_is_minimal_adjacent_and_holds_half(probs):
    first, last, share = likely_run(probs)
    assert 0 <= first <= last < len(probs) and share == pytest.approx(sum(probs[first:last + 1]))
    assert share >= 0.5 - 1e-12
    shorter = [sum(probs[i:i + n]) for n in range(1, last - first + 1) for i in range(len(probs) - n + 1)]
    assert all(s < 0.5 - 1e-12 for s in shorter)                       # no shorter run reaches half
    same = [(i, i + last - first) for i in range(len(probs) - (last - first))
            if sum(probs[i:i + last - first + 1]) >= 0.5 - 1e-12]
    top = most_likely(probs)
    if any(a <= top <= b for a, b in same):
        assert first <= top <= last                                     # tie: the run with the most likely bucket


def test_tie_break_takes_the_run_with_the_most_likely_bucket():
    p = (0.0, 0.25, 0.25, 0.0, 0.3, 0.2, 0.0)
    assert most_likely(p) == 4 and likely_run(p)[:2] == (4, 5)
    assert list(itertools.accumulate(p))[-1] == pytest.approx(1.0)


def test_chart_and_chip_payloads_carry_the_stored_values():
    from statsplusplus.evaluation.outcome_view import chart, chip, current_grade_chart, grade_position
    from statsplusplus.models.outcome import OutcomeView
    p = (0.1, 0.1, 0.2, 0.35, 0.15, 0.1, 0.0)
    first, last, share = likely_run(p)
    v = OutcomeView(p, first, last, share, most_likely(p), 1.0, 2.5, 3.4, 57.6, {})
    c = chart(v, 51.3)
    assert c["run"] == run_label(v) and [b["pct"] for b in c["bars"]] == [10, 10, 20, 35, 15, 10, 0]
    assert c["fv"] == 51 and c["upside"] == 58 and [b["kind"] for b in c["bars"]][0] == "bust"
    assert sum(b["most_likely"] for b in c["bars"]) == 1 and c["bars"][3]["most_likely"]
    k = chip(v, 51.3, 50)
    assert k["fv"] == 50 and k["upside"] == 60 and k["run"] == c["run"]
    assert 0.0 <= grade_position(30) < grade_position(40) < grade_position(51.3) < grade_position(70) <= 1.0
    e = current_grade_chart(2.0)
    assert e["current"] and [b["prob"] for b in e["bars"]] == [0, 0, 0, 1, 0, 0, 0] and e["current_label"] == "50"


@pytest.mark.parametrize("p_bust,dim", [(0.0, True), (0.004, True), (0.0049, True), (0.005, False), (0.12, False)])
def test_chip_bust_segment_is_dim_when_bust_prints_as_zero(p_bust, dim):
    """§5r: the red Bust segment is hidden (drawn dim) when the Bust share is below 0.5 %, so it matches the printed
    0 %; every other segment is dim only when it holds nothing."""
    from statsplusplus.evaluation.outcome_view import chip
    from statsplusplus.models.outcome import OutcomeView
    p = (p_bust, 0.0, 0.2, 0.35, 0.25 - p_bust, 0.2, 0.0)
    first, last, share = likely_run(p)
    segs = chip(OutcomeView(p, first, last, share, most_likely(p), 1.0, 2.5, 3.4, 57.6, {}), 51.3, 50)["segments"]
    assert segs[0]["kind"] == "bust" and segs[0]["zero"] is dim
    assert segs[0]["pct"] == round(100 * p_bust)
    assert [s["zero"] for s in segs[1:]] == [x <= 0 for x in p[1:]]
