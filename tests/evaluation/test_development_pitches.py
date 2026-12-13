"""Pitch development rows and marks (finalization §6z5). Display only: pitches never feed WAR, FV or surplus."""
from __future__ import annotations

import pytest

from statsplusplus.evaluation import development_pitches as dp
from statsplusplus.evaluation import outcome_detail as od
from statsplusplus.evaluation.development_prior_pitches import PITCH_PRIOR


def _raw(fast_g: float, other_g: float, n_fast: int = 400, n_other: int = 400) -> dict:
    """A league's stored pitch rows: every band's fastball rows grow at ``fast_g`` a year, the others at ``other_g``."""
    def node(g: float, n: int) -> dict:
        return {"n": n, "rows": [[g * (0.5 + i / 50.0), 0.0] for i in range(50)]}
    band = {"n": n_fast + n_other, "fastball": node(fast_g, n_fast), "other": node(other_g, n_other)}
    return {"pitchers": {"pitches": {"version": 1, "bands": {dp.band_label(i): band for i in range(3)}}}}


def test_prior_has_both_kinds_in_every_band_and_fastballs_close_faster():
    for i in range(3):
        for kind in dp.PITCH_KINDS:
            n, rows = PITCH_PRIOR[dp.band_label(i)][kind]
            assert n > 100 and len(rows) == 80
    mean = lambda rows: sum(g for g, _ in rows) / len(rows)       # noqa: E731
    assert mean(PITCH_PRIOR["20-22"]["fastball"][1]) > mean(PITCH_PRIOR["20-22"]["other"][1])


def test_a_league_without_pitch_rows_reads_the_prior():
    sets = dp.row_sets({"pitchers": {}})
    for kind in dp.PITCH_KINDS:
        for i in range(3):
            (rows, w), = sets[kind][i]
            assert w == 1.0 and rows == tuple((float(g), float(r)) for g, r in PITCH_PRIOR[dp.band_label(i)][kind][1])


def test_a_thin_band_falls_back_to_the_prior_and_a_thin_set_is_shrunk_to_the_pooled_pitches():
    raw = _raw(0.4, 0.1)
    raw["pitchers"]["pitches"]["bands"]["17-19"] = {"n": 10, "fastball": {"n": 5, "rows": [[0.9, 0.0]]},
                                                    "other": {"n": 5, "rows": [[0.9, 0.0]]}}
    sets = dp.row_sets(raw)
    assert len(sets["fastball"][0]) == 1 and sets["fastball"][0][0][0][0] != 0.9      # the prior, not the thin league rows
    mix = sets["fastball"][1]
    assert len(mix) == 2 and mix[0][1] == pytest.approx(400 / 450) and mix[1][1] == pytest.approx(50 / 450)
    thin = _raw(0.4, 0.1, n_fast=10, n_other=500)
    mix = dp.row_sets(thin)["fastball"][1]
    assert mix[0][1] == pytest.approx(10 / 60)            # a thin fastball set weighs little against the pooled pitches


def test_fastball_and_other_pitches_are_simulated_on_their_own_rows():
    sets = dp.row_sets(_raw(0.30, 0.05))
    fast = dp.simulate_shares(sets["fastball"], 19, seed=1)
    other = dp.simulate_shares(sets["other"], 19, seed=1)
    # the own set is drawn with weight n / (n + N0), so the two kinds differ and the fastball closes more
    assert sum(fast) / len(fast) > sum(other) / len(other) + 0.05


def test_no_development_after_the_oldest_band_and_marks_are_monotone():
    sets = dp.row_sets(None)
    assert set(dp.simulate_shares(sets["fastball"], 26, seed=1)) == {0.0}
    for age in (17, 20, 23, 25):
        m = dp.marks(dp.simulate_shares(sets["other"], age, seed=3))
        assert m == sorted(m) and 0.0 <= m[0] and m[-1] <= 1.0


def test_pitch_detail_values_are_monotone_and_never_above_potential():
    sets = dp.row_sets(_raw(0.25, 0.15))
    cache: dict = {}
    pitches = {"fst": (45.0, 70.0), "sld": (40.0, 75.0), "chg": (20.0, 60.0), "crv": (35.0, 35.0), "cutt": (30.0, 38.0),
               "knbl": (30.0, 55.0)}
    out = od.pitch_detail(pitches, 20, sets, cache)
    assert set(out) == {"fst", "sld", "knbl"}          # learning (<= 25), no gap, and potential under 40 / gap under 3 have none
    for col, row in out.items():
        v75, v25, v10 = row["v"]
        assert row["cur"] <= v75 <= v25 <= v10 <= row["pot"] + 1e-9
        assert row["share"] == sorted(row["share"])
        assert row["share"][0] <= row["share50"] <= row["share"][1] and v75 <= row["v50"] <= v25   # 1 in 2 (§6z8 notch)
    assert out["sld"]["share"] == out["knbl"]["share"]      # the other pitches share one simulation per age
    assert out["fst"]["share"] != out["sld"]["share"]
