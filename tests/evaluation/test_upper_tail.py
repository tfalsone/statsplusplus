"""Upper tail (stored as fv_if_works; R-C3 closed) and the upside risk label (finalization STATUS 3uu / 3yy, commit 4)."""

from __future__ import annotations

import pytest

from statsplusplus.data.evaluation_run import _dist_cols
from statsplusplus.evaluation.constants import FV_IF_WORKS_QUANTILE, FV_TO_PEAK_WAR_DEFAULT as L
from statsplusplus.evaluation.surplus import fv_from_peak_war
from statsplusplus.models.outcome import EmpiricalOutcomeDist
from statsplusplus.presentation import upside_risk

FLOOR = -1.44


def _dist(values: tuple[float, ...]) -> EmpiricalOutcomeDist:
    v = tuple(sorted(values))
    return EmpiricalOutcomeDist(v[0], v[-1], v, tuple([1.0 / len(v)] * len(v)), L[40], L[50], L[60])


DISTS = (_dist((0.0, 0.5, 1.0, 2.0, 4.0)), _dist(tuple(-1.0 + 0.05 * i for i in range(100))),
         _dist((-1.2, -1.2, -1.2, 6.0)), _dist((2.5,)))


def test_upper_tail_is_the_p90_grade():
    assert FV_IF_WORKS_QUANTILE == 0.90
    d = DISTS[1]
    iiw = _dist_cols(d, "SS", FLOOR, fv_from_peak_war, -99.0)["fv_if_works"]
    assert iiw == pytest.approx(round(fv_from_peak_war(d.quantile(0.9), "SS", None, war_floor=FLOOR), 2))


@pytest.mark.parametrize("fv_c", (20.0, 35.0, 50.0, 70.0))
@pytest.mark.parametrize("i", range(len(DISTS)))
def test_upper_tail_never_reads_below_fv(i, fv_c):
    assert _dist_cols(DISTS[i], "SS", FLOOR, fv_from_peak_war, fv_c)["fv_if_works"] >= round(fv_c, 2)


def test_a_point_distribution_gives_upper_tail_equal_to_fv_and_label_low():
    d = _dist((2.5,))
    fv_c = fv_from_peak_war(d.mean_war_floored(0.0), "SS", None, war_floor=FLOOR)
    iiw = _dist_cols(d, "SS", FLOOR, fv_from_peak_war, fv_c)["fv_if_works"]
    assert iiw == pytest.approx(round(fv_c, 2))
    assert upside_risk(iiw, fv_c) == "Low"


@pytest.mark.parametrize("gap,label", [(0.0, "Low"), (2.999, "Low"), (3.0, "Medium"), (5.999, "Medium"), (6.0, "High"),
                                       (9.999, "High"), (10.0, "Very High"), (13.999, "Very High"), (14.0, "Extreme"),
                                       (30.0, "Extreme")])
def test_risk_band_edges(gap, label):
    assert upside_risk(45.0 + gap, 45.0) == label


def test_no_label_without_a_distribution():
    assert upside_risk(None, 45.0) is None and upside_risk(50.0, None) is None
    assert _dist_cols(None, "SS", FLOOR, fv_from_peak_war, 45.0) == {"fv_if_works": None, "bust_pct": None,
                                                                     "star_pct": None}
