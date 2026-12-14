"""§7h: every refresh stage logs how long it took, also when it raises."""

from __future__ import annotations

import logging

import pytest

from statsplusplus.data import refresh


def test_timed_logs_the_stage_and_passes_the_result_through(caplog):
    with caplog.at_level(logging.INFO):
        assert refresh._timed("demo", lambda a, b=0: a + b, 1, b=2) == 3
    assert any("stage demo took" in r.getMessage() for r in caplog.records)


def test_timed_logs_a_failing_stage_and_reraises(caplog):
    def boom():
        raise RuntimeError("x")
    with caplog.at_level(logging.INFO), pytest.raises(RuntimeError):
        refresh._timed("bad", boom)
    assert any("stage bad took" in r.getMessage() for r in caplog.records)
