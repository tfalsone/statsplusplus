"""Display readers on the chain WAR (finalization STATUS 3ff Step 2): the outcome panel's position-average marker and the
prospect comps' WAR read the run-space chain, not the composite -> WAR table."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from statsplusplus.evaluation.outcome_dist import score_to_war
from statsplusplus.evaluation.outcomes import hitter_outcome_probs
from statsplusplus.evaluation.service import chain_war_of_score, comp_war, position_average_war
from statsplusplus.models.outcome import EmpiricalOutcomeDist

from .test_outcome_dist import ANCHOR, MAPPING

CTX = SimpleNamespace(run_space={"comp_mapping": MAPPING, "anchor": ANCHOR}, tool_weights={})


def test_position_average_is_the_chain_at_52():
    for b in ("SS", "C", "COF"):
        assert position_average_war(CTX, b) == pytest.approx(score_to_war(52, b, MAPPING, ANCHOR))  # type: ignore[arg-type]


def test_no_chain_no_marker():
    bare = SimpleNamespace(run_space={}, tool_weights={})
    assert position_average_war(bare, "SS") is None  # type: ignore[arg-type]
    assert position_average_war(bare, "SP") is None  # type: ignore[arg-type]
    d = EmpiricalOutcomeDist(0.0, 2.0, (0.0, 1.0, 2.0), (1 / 3, 1 / 3, 1 / 3), 0.5, 2.0, 4.2)
    assert hitter_outcome_probs(d, "SS")["pos_avg_war"] is None
    assert hitter_outcome_probs(d, "SS", 1.94)["pos_avg_war"] == 1.9


def test_comp_war_reads_the_chain_for_hitters_and_the_stored_spine_for_pitchers():
    h = SimpleNamespace(composite=55, bucket="CF", tool_war=9.9)
    p = SimpleNamespace(composite=55, bucket="SP", tool_war=2.3)
    assert comp_war(CTX, h) == pytest.approx(chain_war_of_score(CTX, 55, "CF"))  # type: ignore[arg-type]
    assert comp_war(CTX, p) == 2.3  # type: ignore[arg-type]
