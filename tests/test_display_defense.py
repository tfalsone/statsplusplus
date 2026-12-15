"""A listed first baseman gets a display defense grade (finalization §6z): the stored defensive_value is NULL because
``DEFENSIVE_WEIGHTS`` has no 1B row; the page shows the engine's formula at the evaluation bucket, and at 1B / DH the
game's 1B positional rating. Display only: nothing stored changes (the per-facet aging weights read the stored value)."""
from __future__ import annotations

from statsplusplus.evaluation import service
from statsplusplus.evaluation.composite import compute_defensive_value
from statsplusplus.evaluation.constants import DEFENSIVE_WEIGHTS

ROW = {"ifr": 60, "ife": 50, "ifa": 55, "tdp": 45, "ofr": 40, "ofe": 50, "ofa": 60, "c_frm": None, "c_blk": None,
       "c_arm": None, "first_b": 65, "lf": None, "rf": None}


def test_listed_1b_evaluated_at_1b_shows_the_1b_rating():
    assert service.display_defensive_value(ROW, "1B", "20-80") == 65
    assert service.display_defensive_value(dict(ROW, first_b=None), "1B", "20-80") is None


def test_listed_1b_evaluated_elsewhere_uses_that_buckets_weights():
    tools = {"IFR": 60, "IFE": 50, "IFA": 55, "TDP": 45}
    assert service.display_defensive_value(ROW, "3B", "20-80") == compute_defensive_value(tools, DEFENSIVE_WEIGHTS["3B"])
    assert service.display_defensive_value(ROW, "SP", "20-80") is None


def test_scale_is_the_leagues():
    assert service.display_defensive_value(dict(ROW, first_b=100), "1B", "1-100") == 80
