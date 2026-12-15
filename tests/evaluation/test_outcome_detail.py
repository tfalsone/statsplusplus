"""The stored projection views of an outcome distribution (finalization §6z, ``evaluation.outcome_detail``).

The per-year replay must end on the stored distribution: the last age's 1-in-10 WAR is the Upside path (P90 of the
stored distribution) and its middle is the stored median. The gap-closure shares at the tool view's marks are the stored
quantiles mapped to the gap; the survival curve's end is the stored potential odds. Composite conversion follows the
model's own chain (full closure lands on the ceiling).
"""
from __future__ import annotations

import pytest

from statsplusplus.evaluation import outcome_detail as od
from statsplusplus.evaluation import pitcher_dist as pd
from statsplusplus.evaluation import pitcher_runs as pr
from statsplusplus.evaluation import pitcher_tool_split as pts
from statsplusplus.evaluation.constants import OUTCOME_RESIDUAL_SD
from statsplusplus.evaluation.facet_runs import runs_to_composite
from statsplusplus.evaluation.outcome_dist import hitter_outcome, score_to_war, unsaturate_war, war_to_score
from statsplusplus.evaluation.service import default_hitter_path_tables
from statsplusplus.models.development import PitcherToolRates
from tests.evaluation.test_outcome_dist import ANCHOR, MAPPING
from tests.evaluation.test_pitcher_dist import CUR, POT, _rows
from tests.evaluation.test_pitcher_runs import _league


def _hitter(floor=40.0, ceil=65.0, age=19, bucket="SS", scale=1.0):
    paths = default_hitter_path_tables()
    sd = OUTCOME_RESIDUAL_SD["hitter"] * scale
    dist = hitter_outcome(floor, ceil, age, bucket, paths, None, MAPPING, ANCHOR, scale)
    return dist, od.hitter_detail(dist, floor, ceil, age, bucket, paths, MAPPING, ANCHOR, sd)


def test_war_to_score_inverts_the_chain_and_rounds_to_the_models_composite():
    for bucket in ("SS", "1B", "COF"):
        for s in (30, 40, 50, 60, 69, 75):
            w = score_to_war(s, bucket, MAPPING, ANCHOR)
            runs = unsaturate_war(w, ANCHOR) * ANCHOR["runs_per_win"] - ANCHOR["replacement_runs"]
            assert round(war_to_score(w, bucket, MAPPING, ANCHOR)) == runs_to_composite(runs, MAPPING, bucket) == s


def test_hitter_replay_ends_on_the_stored_distribution():
    dist, d = _hitter()
    assert d is not None and d["kind"] == "hitter"
    last = d["years"][-1]
    assert d["peak_age"] == last["age"] and d["years"][0]["age"] == 20
    for war, q in zip(last["war"], od.QS):
        assert war == pytest.approx(dist.quantile(q), abs=1e-9)
    assert d["peak_war"][od.QS.index(0.9)] == pytest.approx(dist.quantile(0.9))      # the Upside path
    assert d["peak_war"][od.QS.index(0.5)] == pytest.approx(dist.quantile(0.5))      # the middle
    # bands nest at every age
    for y in d["years"]:
        assert y["war"] == sorted(y["war"])


def test_intermediate_years_are_the_model_chain_on_that_years_progress():
    from statsplusplus.evaluation.development_paths import PathTable
    from statsplusplus.evaluation.outcome_dist import hitter_path_outcome
    from statsplusplus.evaluation.pitcher_dist import table_for
    dist, d = _hitter()
    table = table_for(default_hitter_path_tables(), 19, (25.0,))
    cache: dict = {}
    prog = od.year_progress(table, floor=False, cache=cache)
    assert od.year_progress(table, floor=False, cache=cache) is prog          # shared across players on the table
    for y in (0, len(prog) // 2):
        sub = PathTable(table.start_age, table.last_age, 1, (), (), tuple(prog[y]), ())
        e = hitter_path_outcome(40.0, 65.0, "SS", sub, None, MAPPING, ANCHOR, 1.0)
        assert d["years"][y]["war"] == pytest.approx([e.quantile(q) for q in od.QS], abs=1e-9)


def test_hitter_shares_are_the_distributions_quantiles_on_the_gap_and_the_curve_ends_at_the_potential_odds():
    dist, d = _hitter()
    w0, w1 = d["w0"], d["w1"]
    for f, c in zip(d["share_at"], od.CHANCES):
        assert f == pytest.approx(max(0.0, min(1.0, (dist.quantile(1 - c) - w0) / (w1 - w0))))
    assert d["share_at"] == sorted(d["share_at"])
    assert d["pot_odds"] == pytest.approx(dist.p_at_least(w1 - 0.25))
    assert d["share_curve"][-1] == [1.0, pytest.approx(d["pot_odds"], abs=1e-5)]
    assert d["share_curve"][0][1] == pytest.approx(1.0, abs=0.01)
    vals = [p[1] for p in d["share_curve"]]
    assert all(a >= b - 1e-9 for a, b in zip(vals, vals[1:]))
    # full closure lands on the ceiling, today on the floor (the model's chain, rounded as the composite is)
    assert round(d["pot_comp"]) == 65 and round(d["now_comp"]) == 40


def test_point_mass_has_no_detail():
    dist, d = _hitter(floor=60.0, ceil=60.0, age=27)
    assert d is None


def test_pitcher_detail_per_tool_progress_and_replay():
    space = pr.fit_pitcher_run_space(_league(), movement_tool="hra", has_pbabip=True)
    assert space is not None
    rates = PitcherToolRates("hra", "prior_only", {}, {"17-19": _rows(3, seed=1), "20-22": _rows(3, seed=2),
                                                         "23-24": _rows(3, seed=3), "25-26": _rows(3, seed=4)}, {})
    table = pd.table_for(pd.path_tables(rates, n_paths=256), 20)
    dist = pd.pitcher_outcome(space, table, sp=True, stamina=55.0, cur=CUR, pot=POT, pbabip=50.0)
    d = od.pitcher_detail(space, table, sp=True, stamina=55.0, cur=CUR, pot=POT, pbabip=50.0, residual_scale=1.0,
                          now_comp=40.0, pot_comp=60.0, age=20, dist=dist)
    assert d is not None and d["kind"] == "pitcher"
    for war, q in zip(d["peak_war"], od.QS):
        assert war == pytest.approx(dist.quantile(q))
    assert d["peak_comp"][0] <= d["peak_comp"][-1]
    n = table.n
    zero = od.pitcher_detail(space, table, sp=True, stamina=55.0, cur=CUR, pot=POT, pbabip=50.0, residual_scale=1.0,
                             now_comp=40.0, pot_comp=60.0, age=20, dist=dist, split=pts.zero_split())
    assert zero is not None
    for k, t in enumerate(pd.TOOLS):
        col = sorted(p[k] for p in table.progress)
        tl = zero["tools"][t]            # a zero split is the rows' own progress (the replay of the table)
        assert tl["share_at"] == [col[min(n - 1, int(n * (1 - c)))] for c in od.CHANCES]
        assert tl["share_curve"][-1][1] == pytest.approx(tl["p_reach"], abs=1e-5)
        own = d["tools"][t]              # the prior split: each tool its own term, the unit mean kept
        assert own["share_curve"][-1][1] == pytest.approx(own["p_reach"], abs=1e-5)
        assert set(own) == set(tl)
    assert d["tools"]["stuff"]["share_at"] != zero["tools"]["stuff"]["share_at"]
    assert zero["peak_war"] == d["peak_war"]                 # the valuation distribution is untouched


# ---------------------------------------------------------------- per-tool hitter development (§6z7)

TOOLS_6Z7 = {"contact": (45.0, 70.0), "gap": (50.0, 55.0), "power": (40.0, 65.0), "eye": (45.0, 55.0), "avoidk": (45.0, 70.0)}


def _hitter_tools(**kw):
    paths = default_hitter_path_tables()
    sd = OUTCOME_RESIDUAL_SD["hitter"]
    dist = hitter_outcome(45.0, 68.0, 19, "SS", paths, None, MAPPING, ANCHOR, 1.0)
    plain = od.hitter_detail(dist, 45.0, 68.0, 19, "SS", paths, MAPPING, ANCHOR, sd)
    return plain, od.hitter_detail(dist, 45.0, 68.0, 19, "SS", paths, MAPPING, ANCHOR, sd, tools=TOOLS_6Z7, **kw)


def test_tool_detail_leaves_the_unit_view_unchanged():
    plain, with_tools = _hitter_tools()
    assert {k: v for k, v in with_tools.items() if k != "tools"} == plain
    assert set(with_tools["tools"]) == set(TOOLS_6Z7)


def test_tool_marks_differ_by_gap_and_power_is_slower():
    _, d = _hitter_tools()
    t = d["tools"]
    for row in t.values():
        assert row["share_at"] == sorted(row["share_at"])
        assert row["v"] == [pytest.approx(row["cur"] + s * (row["pot"] - row["cur"]), abs=0.01) for s in row["share_at"]]
        assert row["share_curve"][-1] == [1.0, pytest.approx(row["p_reach"], abs=1e-5)]
    assert t["power"]["share_at"][1] < t["gap"]["share_at"][1]            # power closes its gap slower
    assert t["contact"]["share_at"] != t["gap"]["share_at"]


def test_smaller_gap_tool_reaches_potential_more_often():
    _, d = _hitter_tools()
    t = d["tools"]
    assert t["gap"]["p_reach"] > t["eye"]["p_reach"] > t["contact"]["p_reach"]   # gaps 5, 10, 25 on the 5-point grid


def test_shared_cache_gives_the_same_tool_marks_and_never_shares_a_curve():
    """The sorted column, survival curve and reach chance are kept per table in the run's cache: a second player on the same
    table reads the same marks as without a cache, and bridging one player's curve does not change the next one's."""
    paths = default_hitter_path_tables()
    sd = OUTCOME_RESIDUAL_SD["hitter"]
    dist = hitter_outcome(45.0, 68.0, 19, "SS", paths, None, MAPPING, ANCHOR, 1.0)

    def detail(tools, cache):
        return od.hitter_detail(dist, 45.0, 68.0, 19, "SS", paths, MAPPING, ANCHOR, sd, tools=tools, cache=cache)
    other = dict(TOOLS_6Z7, power=(40.0, 60.0))
    cache: dict = {}
    first = detail(TOOLS_6Z7, cache)
    first["tools"]["contact"]["share_curve"][3][1] = -1.0         # a caller changing its copy
    again = detail(TOOLS_6Z7, cache)
    assert again["tools"] == detail(TOOLS_6Z7, None)["tools"]
    assert detail(other, cache)["tools"] == detail(other, None)["tools"]
